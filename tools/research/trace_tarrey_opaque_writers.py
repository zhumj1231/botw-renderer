"""Trace final opaque HDR writers on Tarrey right-road pixels via RenderDoc PixelHistory.

Run through tools/research/run_renderdoc_replay.ps1 with:
  BOTW_VIEWER_RDC       Path to the viewer RenderDoc .rdc capture (required)
  BOTW_REPORT_OUT       Path to write the fresh JSON report (required)
  BOTW_VIEWER_OPAQUE    Optional *.opaque-hdr.rgba16f-d32.bin for exact D32/HDR check
  BOTW_VIEWER_GBUFFER   Optional *.gbuffer.rt0-rt1-rt3.bin for viewer class 0/4 selection
  BOTW_NATIVE_CLASS     Optional native class.bin (1280x720 RG8) to gate native class 4
  BOTW_NATIVE_DEPTH     Optional native depth.bin (1280x720 D32F) for 5cm depth-match gate
  BOTW_POINTS_JSON      Optional JSON list of {"x": int, "y": int, ...} pixels to trace
  BOTW_CROP             Optional "x0,y0,x1,y1" crop (default: "864,384,960,480")
  BOTW_OPAQUE_EID       Optional explicit opaque boundary eventId
"""
import hashlib
import json
import os
import struct
import sys
import traceback
from pathlib import Path

import renderdoc as rd

WIDTH = 1280
HEIGHT = 720
SUB = rd.Subresource(0, 0, 0)
HDR_PITCH = ((WIDTH * 8 + 255) // 256) * 256
DEPTH_PITCH = ((WIDTH * 4 + 255) // 256) * 256
RT0_PITCH = ((WIDTH * 2 + 255) // 256) * 256
HDR_BYTES = HDR_PITCH * HEIGHT


def walk_with_markers(actions, sf, stack=()):
    for action in actions:
        name = action.customName or action.GetName(sf) or ""
        is_marker = bool(
            action.flags & (rd.ActionFlags.PushMarker | rd.ActionFlags.SetMarker | rd.ActionFlags.BeginPass)
        )
        next_stack = stack + (name,) if (is_marker and name) else stack
        yield action, next_stack
        if action.children:
            yield from walk_with_markers(action.children, sf, next_stack)


def find_opaque_boundary(replay, flat_actions, explicit_eid):
    """Locate the opaque HDR boundary event and its main RGBA16F/D32 textures."""
    tex_by_id = {t.resourceId: t for t in replay.GetTextures()}
    hdr_copies = []
    for action, markers in flat_actions:
        if action.flags & rd.ActionFlags.Copy and action.copySource != rd.ResourceId.Null():
            desc = tex_by_id.get(action.copySource)
            if (
                desc
                and desc.width == WIDTH
                and desc.height == HEIGHT
                and "R16G16B16A16_FLOAT" in desc.format.Name().upper()
            ):
                hdr_copies.append((action.eventId, action.copySource, markers))

    if explicit_eid is not None:
        boundary_eid = int(explicit_eid)
        hdr_id = rd.ResourceId.Null()
    elif hdr_copies:
        # The first 1280x720 RGBA16F copy-to-buffer is copy_opaque_hdr (right after main_opaque_pass_3d).
        copy_eid, hdr_id, _ = hdr_copies[0]
        boundary_eid = copy_eid - 1
        print(f"Found {len(hdr_copies)} 1280x720 RGBA16F copy events; using first copy EID {copy_eid} (boundary {boundary_eid})")
    else:
        last_opaque_draw = None
        first_transparent = None
        for action, markers in flat_actions:
            joined = " / ".join(markers).lower()
            is_draw = bool(action.flags & rd.ActionFlags.Drawcall)
            if "transparent" in joined and first_transparent is None:
                first_transparent = action.eventId
            if is_draw and "opaque" in joined:
                last_opaque_draw = action.eventId
        if last_opaque_draw is not None:
            boundary_eid = last_opaque_draw
        elif first_transparent is not None:
            boundary_eid = first_transparent - 1
        else:
            sample_markers = sorted({m for _, ms in flat_actions for m in ms})[:40]
            raise RuntimeError(
                f"Could not locate opaque HDR boundary; sample markers: {sample_markers}"
            )
        hdr_id = rd.ResourceId.Null()

    replay.SetFrameEvent(boundary_eid, True)
    pipe = replay.GetPipelineState()
    color_targets = [
        o for o in pipe.GetOutputTargets() if o.resource != rd.ResourceId.Null()
    ]
    depth_target = pipe.GetDepthTarget()

    if hdr_id == rd.ResourceId.Null():
        for out in color_targets:
            desc = tex_by_id.get(out.resource)
            if desc and desc.width == WIDTH and desc.height == HEIGHT:
                hdr_id = out.resource
                break
    if hdr_id == rd.ResourceId.Null():
        for tid, desc in tex_by_id.items():
            if (
                desc.width == WIDTH
                and desc.height == HEIGHT
                and "R16G16B16A16_FLOAT" in desc.format.Name().upper()
            ):
                hdr_id = tid
                break
    if hdr_id == rd.ResourceId.Null():
        raise RuntimeError(f"Could not resolve 1280x720 RGBA16F HDR target at EID {boundary_eid}")

    depth_id = rd.ResourceId.Null()
    if depth_target.resource != rd.ResourceId.Null():
        depth_id = depth_target.resource
    else:
        # Look for the paired D32 copy right after copy_opaque_hdr.
        for action, _ in flat_actions:
            if (
                boundary_eid < action.eventId <= boundary_eid + 6
                and action.flags & rd.ActionFlags.Copy
                and action.copySource != rd.ResourceId.Null()
            ):
                desc = tex_by_id.get(action.copySource)
                if desc and desc.width == WIDTH and desc.height == HEIGHT and "D32" in desc.format.Name().upper():
                    depth_id = action.copySource
                    break
    return boundary_eid, hdr_id, depth_id, tex_by_id.get(hdr_id), tex_by_id.get(depth_id)


def load_viewer_opaque(path):
    data = Path(path).read_bytes()
    expected = HDR_BYTES + DEPTH_PITCH * HEIGHT
    if len(data) != expected:
        raise ValueError(f"{path}: expected {expected} bytes, got {len(data)}")
    return data


def read_opaque_pixel(data, x, y):
    hdr_off = y * HDR_PITCH + x * 8
    r, g, b, a = struct.unpack_from("<4e", data, hdr_off)
    d_off = HDR_BYTES + y * DEPTH_PITCH + x * 4
    (depth,) = struct.unpack_from("<f", data, d_off)
    return (float(r), float(g), float(b), float(a)), float(depth)


def load_viewer_rt0_class(path):
    data = Path(path).read_bytes()
    min_bytes = RT0_PITCH * HEIGHT
    if len(data) < min_bytes:
        raise ValueError(f"{path}: expected at least {min_bytes} bytes, got {len(data)}")
    return data[:min_bytes]


def read_rt0_class(rt0_bytes, x, y):
    return rt0_bytes[y * RT0_PITCH + x * 2]


def select_points(crop, rt0_bytes, opaque_bytes, native_class_bytes, native_depth_bytes, points_json_path):
    if points_json_path:
        raw = json.loads(Path(points_json_path).read_text(encoding="utf-8"))
        pts = []
        for item in raw:
            x, y = int(item["x"]), int(item["y"])
            cls = read_rt0_class(rt0_bytes, x, y) if rt0_bytes is not None else None
            pts.append({"x": x, "y": y, "cohort": item.get("cohort", "explicit"), "viewer_class": cls})
        return pts

    x0, y0, x1, y1 = crop
    if rt0_bytes is None:
        pts = []
        for gy in range(4):
            for gx in range(4):
                x = x0 + int((gx + 0.5) * (x1 - x0) / 4.0)
                y = y0 + int((gy + 0.5) * (y1 - y0) / 4.0)
                pts.append({"x": x, "y": y, "cohort": "grid", "viewer_class": None})
        return pts

    class0 = []
    class4 = []
    for y in range(y0, y1):
        for x in range(x0, x1):
            if native_class_bytes is not None:
                if native_class_bytes[(y * WIDTH + x) * 2] != 4:
                    continue
            if native_depth_bytes is not None and opaque_bytes is not None:
                (nz,) = struct.unpack_from("<f", native_depth_bytes, (y * WIDTH + x) * 4)
                if not (0.0 < nz < 1.0):
                    continue
                _, oz = read_opaque_pixel(opaque_bytes, x, y)
                if oz <= 0.0:
                    continue
                n_eye = 25000.0 / (25000.0 - 24999.0 * nz)
                if abs(1.0 / oz - n_eye) > 0.05:
                    continue
            c = read_rt0_class(rt0_bytes, x, y) & 15
            if c == 0:
                class0.append((x, y))
            elif c == 4:
                class4.append((x, y))

    def pick_stratified(coords, count, label, cls_val):
        if not coords:
            return []
        step = max(1, len(coords) // count)
        chosen = [coords[min(len(coords) - 1, i * step + step // 2)] for i in range(min(count, len(coords)))]
        return [{"x": x, "y": y, "cohort": label, "viewer_class": cls_val} for x, y in chosen]

    return (
        pick_stratified(class0, 16, "matched_native4_viewer_class0", 0)
        + pick_stratified(class4, 4, "matched_native4_viewer_class4_control", 4)
    )


def describe_event(replay, action_map, eid):
    replay.SetFrameEvent(eid, True)
    pipe = replay.GetPipelineState()
    action, markers = action_map.get(eid, (None, ()))

    def shader_info(stage):
        refl = pipe.GetShaderReflection(stage)
        if refl is None:
            return None
        raw = bytes(refl.rawBytes) if hasattr(refl, "rawBytes") else b""
        return {
            "id": str(pipe.GetShader(stage)),
            "entry": refl.entryPoint,
            "sha256": hashlib.sha256(raw).hexdigest() if raw else None,
            "bytes": len(raw),
        }

    return {
        "eventId": eid,
        "markers": list(markers),
        "flags": str(action.flags) if action else None,
        "numIndices": int(action.numIndices) if action else None,
        "numInstances": int(action.numInstances) if action else None,
        "indexOffset": int(action.indexOffset) if action else None,
        "vertexOffset": int(action.vertexOffset) if action else None,
        "vs": shader_info(rd.ShaderStage.Vertex),
        "fs": shader_info(rd.ShaderStage.Pixel),
    }


def mod_rgba(val):
    if val is None or not hasattr(val, "col"):
        return None
    f = val.col.floatValue
    return [float(f[0]), float(f[1]), float(f[2]), float(f[3])]


def run(replay):
    crop_str = os.environ.get("BOTW_CROP", "864,384,960,480")
    crop = tuple(int(v.strip()) for v in crop_str.split(","))
    if len(crop) != 4:
        raise ValueError(f"Invalid BOTW_CROP: {crop_str}")

    opaque_path = os.environ.get("BOTW_VIEWER_OPAQUE")
    gbuffer_path = os.environ.get("BOTW_VIEWER_GBUFFER")
    native_class_path = os.environ.get("BOTW_NATIVE_CLASS")
    native_depth_path = os.environ.get("BOTW_NATIVE_DEPTH")
    points_path = os.environ.get("BOTW_POINTS_JSON")
    explicit_eid = os.environ.get("BOTW_OPAQUE_EID")

    opaque_bytes = load_viewer_opaque(opaque_path) if opaque_path else None
    rt0_bytes = load_viewer_rt0_class(gbuffer_path) if gbuffer_path else None
    native_class_bytes = Path(native_class_path).read_bytes() if native_class_path else None
    native_depth_bytes = Path(native_depth_path).read_bytes() if native_depth_path else None

    sf = replay.GetStructuredFile()
    flat_actions = list(walk_with_markers(replay.GetRootActions(), sf))
    action_map = {a.eventId: (a, m) for a, m in flat_actions}

    boundary_eid, hdr_id, depth_id, hdr_desc, depth_desc = find_opaque_boundary(
        replay, flat_actions, explicit_eid
    )
    points = select_points(
        crop, rt0_bytes, opaque_bytes, native_class_bytes, native_depth_bytes, points_path
    )

    replay.SetFrameEvent(boundary_eid, True)
    unique_writers = {}
    samples = []
    history_supported = False

    for pt in points:
        x, y = pt["x"], pt["y"]
        replay.SetFrameEvent(boundary_eid, True)
        picked_hdr = replay.PickPixel(hdr_id, x, y, SUB, rd.CompType.Typeless)
        picked_hdr_rgba = [float(picked_hdr.floatValue[i]) for i in range(4)]

        picked_depth = None
        if depth_id != rd.ResourceId.Null():
            dval = replay.PickPixel(depth_id, x, y, SUB, rd.CompType.Typeless)
            picked_depth = float(dval.floatValue[0])

        readback_hdr, readback_depth = (
            read_opaque_pixel(opaque_bytes, x, y) if opaque_bytes is not None else (None, None)
        )
        depth_exact = (
            (picked_depth == readback_depth)
            if (picked_depth is not None and readback_depth is not None)
            else None
        )

        history_error = None
        passing = []
        try:
            mods = replay.PixelHistory(hdr_id, x, y, SUB, rd.CompType.Typeless)
            if mods:
                history_supported = True
            for m in mods:
                if m.eventId > boundary_eid:
                    continue
                if m.Passed():
                    passing.append({
                        "eventId": int(m.eventId),
                        "primitiveID": int(m.primitiveID),
                        "preMod_rgba": mod_rgba(m.preMod),
                        "postMod_rgba": mod_rgba(m.postMod),
                        "preMod_depth": float(m.preMod.depth) if hasattr(m.preMod, "depth") else None,
                        "postMod_depth": float(m.postMod.depth) if hasattr(m.postMod, "depth") else None,
                    })
        except Exception as exc:
            history_error = repr(exc)

        final_eid = passing[-1]["eventId"] if passing else None
        for entry in passing[-4:]:
            eid = entry["eventId"]
            if eid not in unique_writers:
                unique_writers[eid] = describe_event(replay, action_map, eid)

        samples.append({
            "x": x,
            "y": y,
            "cohort": pt["cohort"],
            "viewer_class": pt["viewer_class"],
            "replay_hdr_rgba": picked_hdr_rgba,
            "replay_depth": picked_depth,
            "readback_hdr_rgba": list(readback_hdr) if readback_hdr else None,
            "readback_depth": readback_depth,
            "depth_exact": depth_exact,
            "final_writer_eid": final_eid,
            "passing_writers_tail": passing[-4:],
            "history_error": history_error,
        })

    summary_by_cohort = {}
    for s in samples:
        cohort = s["cohort"]
        eid_key = str(s["final_writer_eid"])
        summary_by_cohort.setdefault(cohort, {})
        summary_by_cohort[cohort][eid_key] = summary_by_cohort[cohort].get(eid_key, 0) + 1

    return {
        "rdc": os.environ["BOTW_VIEWER_RDC"],
        "crop": list(crop),
        "boundary_eid": boundary_eid,
        "hdr_texture": {
            "id": str(hdr_id),
            "format": hdr_desc.format.Name() if hdr_desc else None,
            "size": [hdr_desc.width, hdr_desc.height] if hdr_desc else None,
        },
        "depth_texture": {
            "id": str(depth_id),
            "format": depth_desc.format.Name() if depth_desc else None,
            "size": [depth_desc.width, depth_desc.height] if depth_desc else None,
        },
        "pixel_history_supported": history_supported,
        "summary_by_cohort": summary_by_cohort,
        "writers": {str(k): v for k, v in sorted(unique_writers.items())},
        "samples": samples,
    }


def main():
    report_path = Path(os.environ["BOTW_REPORT_OUT"])
    log_path = report_path.with_suffix(".log")
    with log_path.open("w", encoding="utf-8", buffering=1) as log:
        sys.stdout = sys.stderr = log
        cap = rd.OpenCaptureFile()
        replay = None
        try:
            rdc_path = os.environ["BOTW_VIEWER_RDC"]
            res = cap.OpenFile(rdc_path, "", None)
            if res != rd.ResultCode.Succeeded:
                raise RuntimeError(f"OpenFile({rdc_path}) failed: {res}")
            status, replay = cap.OpenCapture(rd.ReplayOptions(), None)
            if status != rd.ResultCode.Succeeded:
                raise RuntimeError(f"OpenCapture({rdc_path}) failed: {status}")
            report = run(replay)
            report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
            print(f"Wrote {report_path} ({len(report['samples'])} samples, {len(report['writers'])} writers)")
        except Exception:
            traceback.print_exc()
            sys.exit(1)
        finally:
            if replay is not None:
                replay.Shutdown()
            cap.Shutdown()


if __name__ == "__main__":
    main()

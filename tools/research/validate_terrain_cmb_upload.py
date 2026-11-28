"""Check the MaterialCmb array through bake and GPU upload.

Run with qrenderdoc --python. BOTW_CMB_NATIVE and BOTW_CMB_VIEWER
point to local captures, BOTW_CMB_KTX2 to the viewer's normals.ktx2.
BOTW_CMB_VIEWER_EVENT optionally selects a known terrain draw.
BOTW_FOG_OUT holds the report. Compressed game asset bytes remain local.
"""

import hashlib
import json
import os
import struct
import sys
import traceback
from pathlib import Path

import renderdoc as rd


def ktx_slices(path):
    data = path.read_bytes()
    assert data[:12] == b"\xabKTX 20\xbb\r\n\x1a\n"
    fmt, _, w, h, d, layers, faces, levels, scheme = struct.unpack_from("<9I", data, 12)
    assert (fmt, w, h, d, layers, faces, levels, scheme) == (133, 512, 512, 0, 83, 1, 10, 0)
    result = {}
    for mip in range(levels):
        offset, length, _ = struct.unpack_from("<3Q", data, 80 + 24 * mip)
        extent = max(1, w >> mip)
        stride = ((extent + 3) // 4) ** 2 * 8
        assert length == stride * layers and offset + length <= len(data)
        for layer in (0, 8, 34, 49, 82):
            first = offset + layer * stride
            result[mip, layer] = digest(data[first:first + stride])
    return result


def digest(data):
    return hashlib.sha256(bytes(data)).hexdigest()


def draw_actions(actions):
    for action in actions:
        if action.numIndices > 3 and action.flags & rd.ActionFlags.Drawcall:
            yield action
        yield from draw_actions(action.children)


def find_binding(replay, textures, event):
    if event is None:
        events = [a.eventId for a in draw_actions(replay.GetRootActions())
                  if a.outputs and a.outputs[0] in textures
                  and textures[a.outputs[0]].format.Name() == "R8G8_UNORM"]
    else:
        events = [event]
    candidates = set()
    for eid in reversed(events):
        replay.SetFrameEvent(eid, False)
        pipe = replay.GetPipelineState()
        for item in pipe.GetReadOnlyResources(rd.ShaderStage.Pixel):
            tex = textures.get(item.descriptor.resource)
            if tex and tex.arraysize >= 20:
                candidates.add((tex.width, tex.height, tex.arraysize, tex.mips, tex.format.Name()))
                if ((tex.width, tex.height, tex.arraysize, tex.mips) == (512, 512, 83, 10)
                        and tex.format.Name() in ("BC1_UNORM", "BC1_SRGB")):
                    return eid, item, tex
    raise ValueError("MaterialCmb binding not found at {}. Array shapes: {}".format(
        event, sorted(candidates)))


def replay_slices(path, event, slices):
    capture = rd.OpenCaptureFile()
    replay = None
    try:
        assert capture.OpenFile(str(path), "", None) == rd.ResultCode.Succeeded
        status, replay = capture.OpenCapture(rd.ReplayOptions(), None)
        assert status == rd.ResultCode.Succeeded, status
        textures = {tex.resourceId: tex for tex in replay.GetTextures()}
        event, binding, tex = find_binding(replay, textures, event)
        replay.SetFrameEvent(event, True)
        pipe = replay.GetPipelineState()
        reflection = pipe.GetShaderReflection(rd.ShaderStage.Pixel)
        samples = {}
        for mip, layer in slices:
            data = replay.GetTextureData(tex.resourceId, rd.Subresource(mip, layer, 0))
            samples[mip, layer] = digest(data)
        return {"event": event, "resource": str(tex.resourceId),
                "format": tex.format.Name(),
                "reflection": reflection.readOnlyResources[binding.access.index].name}, samples
    finally:
        if replay:
            replay.Shutdown()
        capture.Shutdown()


out = Path(os.environ["BOTW_FOG_OUT"])
with (out / "terrain-cmb-upload.log").open("w", encoding="utf-8") as log:
    try:
        baked = ktx_slices(Path(os.environ["BOTW_CMB_KTX2"]))
        native, n = replay_slices(Path(os.environ["BOTW_CMB_NATIVE"]), 5681, baked)
        viewer_event = os.environ.get("BOTW_CMB_VIEWER_EVENT")
        viewer, v = replay_slices(Path(os.environ["BOTW_CMB_VIEWER"]),
                                  int(viewer_event) if viewer_event else None, baked)
        rows = [{"mip": mip, "layer": layer, "native_matches_bake": n[mip, layer] == sha,
                 "viewer_matches_bake": v[mip, layer] == sha}
                for (mip, layer), sha in baked.items()]
        report = {"native": native, "viewer": viewer, "samples": rows}
        (out / "terrain-cmb-upload.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print("Compared {} sampled subresources".format(len(rows)), file=log)
    except Exception:
        traceback.print_exc(file=log)
        sys.exit(1)
    sys.exit(0)

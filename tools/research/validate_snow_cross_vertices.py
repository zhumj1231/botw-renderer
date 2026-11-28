"""Compare matching GPU vertices from the first DrawCross tile in frame 142924.

Run via qrenderdoc --python with BOTW_WEATHER_ROOT and BOTW_FOG_OUT.
BOTW_SNOW_CROSS_VIEWER optionally selects another capture of the same camera.
"""

import json
import math
import os
import statistics
import struct
import sys
import traceback
from pathlib import Path

import renderdoc as rd

OUT = Path(os.environ["BOTW_FOG_OUT"])
NATIVE = next(Path(os.environ["BOTW_WEATHER_ROOT"]).glob("*frame142924.rdc"))
VIEWER = OUT / os.environ.get("BOTW_SNOW_CROSS_VIEWER", "renderer-snow-turf-cross-142924_capture.rdc")
NATIVE_EVENT = 4467
FIRST_TILE_CARDS, ALL_CARDS = 576, 4446
EYE = (-3672.244873047, 253.989334106, -2806.903564453)
YAW, PITCH = map(math.radians, (122.885527918, -22.417156889))


def draw_actions(actions):
    for action in actions:
        if action.flags & rd.ActionFlags.Drawcall:
            yield action
        yield from draw_actions(action.children)


def find_viewer_draw(replay):
    for action in draw_actions(replay.GetRootActions()):
        if action.numIndices != ALL_CARDS * 6:
            continue
        replay.SetFrameEvent(action.eventId, False)
        shader = replay.GetPipelineState().GetShaderReflection(rd.ShaderStage.Pixel)
        if shader and shader.entryPoint == "gbuffer_fragment":
            return action.eventId
    raise ValueError("DrawCross G-buffer batch not found")


def world_direction(x, y, z):
    sy, cy = math.sin(YAW), math.cos(YAW)
    sp, cp = math.sin(PITCH), math.cos(PITCH)
    return (x * cy + y * sy * sp + z * sy * cp,
            y * cp - z * sp,
            -x * sy + y * cy * sp + z * cy * cp)


def height_source(replay, pipe):
    stage = rd.ShaderStage.Vertex
    reflection = pipe.GetShaderReflection(stage)
    binding, = (binding.descriptor for binding in pipe.GetReadOnlyResources(stage)
                if reflection.readOnlyResources[binding.access.index].name == "textureUnitVS1")
    resource = binding.resource
    texture = next(t for t in replay.GetTextures() if t.resourceId == resource)
    width, height = texture.width, texture.height
    assert (width, height, texture.format.Name()) == (160, 160, "R16G16B16A16_UNORM")
    data = bytes(replay.GetTextureData(resource, rd.Subresource(0, 0, 0)))
    assert len(data) == width * height * 8
    block = pipe.GetConstantBlocks(stage)[0].descriptor
    uniforms = replay.GetBufferData(block.resource, block.byteOffset + 16, 32)
    sx, sz, ox, oz, us, vs, uo, vo = struct.unpack("<8f", uniforms)
    assert (sx, sz, ox, oz) == (10.0, 10.0, -3680.0, -2810.0)

    def sample(x, z):
        u = ((x - ox) / sx * us + uo) * width - 0.5
        v = ((z - oz) / sz * vs + vo) * height - 0.5
        i, j = math.floor(u), math.floor(v)
        fu, fv = u - i, v - j

        def value(x, z):
            pixel = (z % height) * width + x % width
            return struct.unpack_from("<H", data, pixel * 8 + 4)[0]

        row0 = (1 - fu) * value(i, j) + fu * value(i + 1, j)
        row1 = (1 - fu) * value(i, j + 1) + fu * value(i + 1, j + 1)
        return ((1 - fv) * row0 + fv * row1) * 800.0 / 65535.0

    return sample


def read(replay, event):
    replay.SetFrameEvent(event, True)
    pipe = replay.GetPipelineState()
    viewport = pipe.GetViewport(0)
    mesh = replay.GetPostVSData(0, 0, rd.MeshDataStage.VSOut)
    assert mesh.numIndices >= FIRST_TILE_CARDS * 6
    if event == NATIVE_EVENT:
        assert mesh.numIndices == FIRST_TILE_CARDS * 6
    index_format = {2: "<H", 4: "<I"}[mesh.indexByteStride]
    byte_count = FIRST_TILE_CARDS * 6 * mesh.indexByteStride
    data = replay.GetBufferData(mesh.indexResourceId, mesh.indexByteOffset, byte_count)
    indices = [index for index, in struct.iter_unpack(index_format, data)]
    assert len(indices) == FIRST_TILE_CARDS * 6
    vertices = replay.GetBufferData(mesh.vertexResourceId, mesh.vertexByteOffset,
                                    (max(indices) + 1) * mesh.vertexByteStride)
    scale_y = 1.0 / math.tan(math.radians(25))
    scale_x = scale_y * abs(viewport.height) / viewport.width
    native_height = height_source(replay, pipe) if event == NATIVE_EVENT else None

    def read_vertex(index):
        stride = mesh.vertexByteStride
        record = struct.unpack_from("<{}f".format(stride // 4), vertices, index * stride)
        x, y, _, w = record[:4]
        view_y = -math.copysign(1, viewport.height) * y / scale_y
        pixel = (viewport.x + (x / w + 1) * viewport.width / 2,
                 viewport.y + (y / w + 1) * viewport.height / 2)
        xyz = tuple(eye + offset for eye, offset in
                    zip(EYE, world_direction(x / scale_x, view_y, -w)))
        result = {"xyz": xyz, "pixel": pixel, "w": w, "varyings": record[4:]}
        if native_height:
            result["native_summary_height"] = native_height(xyz[0], xyz[2])
        return result

    cards = []
    for offset in range(0, len(indices), 6):
        a, b, c, b2, c2, d = indices[offset:offset + 6]
        assert b == b2 and c == c2
        cards.append([read_vertex(index) for index in (a, b, c, d)])
    reflection = pipe.GetShaderReflection(rd.ShaderStage.Vertex)
    signature = [[parameter.varName, parameter.compCount]
                 for parameter in reflection.outputSignature]
    return cards, {"event": event, "varyings": signature}


def capture(path, event=None):
    file = rd.OpenCaptureFile()
    replay = None
    try:
        assert file.OpenFile(str(path), "", None) == rd.ResultCode.Succeeded
        status, replay = file.OpenCapture(rd.ReplayOptions(), None)
        assert status == rd.ResultCode.Succeeded, status
        return read(replay, event or find_viewer_draw(replay))
    finally:
        if replay:
            replay.Shutdown()
        file.Shutdown()


def delta(a, b):
    return [target - source for source, target in zip(a, b)]


def extent(vertices, key, corner):
    return [statistics.mean(vertex[key][axis] for vertex in vertices[corner:corner + 2])
            for axis in range(len(vertices[0][key]))]


def summarize(pairs, corner):
    errors = [delta(extent(a, "xyz", corner), extent(b, "xyz", corner)) for a, b in pairs]
    pixel_errors = [delta(extent(a, "pixel", corner), extent(b, "pixel", corner)) for a, b in pairs]
    return {
        "mean_signed_xyz_error_m": [statistics.mean(axis) for axis in zip(*errors)],
        "mae_xyz_m": [statistics.mean(map(abs, axis)) for axis in zip(*errors)],
        "mae_screen_xy_px": [statistics.mean(map(abs, axis)) for axis in zip(*pixel_errors)],
    }


def varying_errors(pairs):
    angles, du, dv = [], [], []
    for native, viewer in pairs:
        for a, b in zip(native, viewer):
            a, b = a["varyings"], b["varyings"]
            # Native Sem3 contains view-space normal and V. In the viewer,
            # output0 is world normal and output2 is UV. The replay stride
            # pads each to four floats.
            n = world_direction(*a[12:15])
            m = b[4:7]
            cosine = sum(x * y for x, y in zip(n, m)) / math.sqrt(
                sum(x * x for x in n) * sum(x * x for x in m))
            angles.append(math.degrees(math.acos(max(-1.0, min(1.0, cosine)))))
            du.append(abs(a[10] - b[12]))
            dv.append(abs(a[15] - b[13]))
    return {"normal_angle_median_deg": statistics.median(angles),
            "atlas_uv_mae": [statistics.mean(du), statistics.mean(dv)]}


def compare():
    native, native_info = capture(NATIVE, NATIVE_EVENT)
    viewer, viewer_info = capture(VIEWER)
    # E4467 is the full first tile. The snow exporter inserts it first and
    # the independent draw preserves its template order.
    region = []
    for i, (a, b) in enumerate(zip(native, viewer)):
        center = extent(a, "pixel", 2)
        if all(vertex["w"] > 0 for vertex in a) and 140 <= center[0] < 545 and 470 <= center[1] < 685:
            region.append((i, a, b))
    assert region, "no first-tile cards in the foreground rectangle"
    sample, a, b = min(region, key=lambda row: sum(
        (v - target) ** 2 for v, target in zip(extent(row[1], "pixel", 2), (354, 576))))
    pairs = [(a, b) for _, a, b in region]
    native_y_errors = [vertex["xyz"][1] - vertex["native_summary_height"]
                       for a, _ in pairs for vertex in a[2:]]
    return {"native": native_info, "viewer": viewer_info, "submitted_cards_in_roi": len(pairs),
            "roots": summarize(pairs, 2), "tips": summarize(pairs, 0),
            "varying_errors": varying_errors(pairs),
            "native_root_minus_summary_m": {
                "mean_signed": statistics.mean(native_y_errors),
                "mae": statistics.mean(map(abs, native_y_errors)),
            },
            "representative": {"card": sample, "native_vertices": a, "viewer_vertices": b}}


if __name__ == "__main__":
    with (OUT / "snow-cross-vertices.log").open("w", buffering=1) as log:
        sys.stdout = sys.stderr = log
        try:
            result = compare()
            (OUT / "snow-cross-vertices.json").write_text(json.dumps(result, indent=2))
            print(json.dumps(result, indent=2))
        except Exception:
            traceback.print_exc()
            sys.exit(1)
        sys.exit(0)

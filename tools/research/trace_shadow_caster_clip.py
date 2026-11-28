"""Read native shadow caster clip bounds and actual depth footprints.

Run via qrenderdoc --python with BOTW_SHADOW_CAPTURE, BOTW_SHADOW_DRAWS
(predecessor:draw pairs), and BOTW_SHADOW_REPORT. An optional
BOTW_SHADOW_POINT=x,y records the depth code at a selected texel.
"""

import json
import os
from pathlib import Path
import struct
import sys
import traceback

import renderdoc as rd


def inspect(replay, draws, point):
    textures = {texture.resourceId: texture for texture in replay.GetTextures()}
    rows = []
    for previous, event in draws:
        replay.SetFrameEvent(event, True)
        pipe = replay.GetPipelineState()
        target = pipe.GetDepthTarget()
        texture = textures[target.resource]
        viewport = pipe.GetViewport(0)
        mesh = replay.GetPostVSData(0, 0, rd.MeshDataStage.VSOut)
        encoding = {2: "<H", 4: "<I"}[mesh.indexByteStride]
        indices = set(item[0] for item in struct.iter_unpack(
            encoding, replay.GetBufferData(mesh.indexResourceId, mesh.indexByteOffset,
                                           mesh.numIndices * mesh.indexByteStride)
        ))
        vertices = replay.GetBufferData(mesh.vertexResourceId, mesh.vertexByteOffset,
                                        (max(indices) + 1) * mesh.vertexByteStride)
        bounds = []
        outside = [0] * 3
        behind = 0
        for index in indices:
            x, y, z, w = struct.unpack_from("<4f", vertices, index * mesh.vertexByteStride)
            if w <= 0:
                behind += 1
                continue
            nx, ny, nz = x / w, y / w, z / w
            pixel = (viewport.x + (nx + 1) * viewport.width / 2,
                     viewport.y + (ny + 1) * viewport.height / 2, nz)
            bounds.append(pixel)
            outside[0] += abs(nx) > 1 + 1e-4
            outside[1] += abs(ny) > 1 + 1e-4
            outside[2] += not -1e-4 <= nz <= 1 + 1e-4

        sub = rd.Subresource(target.firstMip, target.firstSlice, 0)
        after = bytes(replay.GetTextureData(target.resource, sub))
        replay.SetFrameEvent(previous, True)
        before = bytes(replay.GetTextureData(target.resource, sub))
        compare_format = {"D16": "<H", "D32": "<I"}[texture.format.Name()]
        assert len(before) == len(after) == texture.width * texture.height * struct.calcsize(compare_format)
        changed = [(i % texture.width, i // texture.width)
                   for i, (a, b) in enumerate(zip(struct.iter_unpack(compare_format, after),
                                                    struct.iter_unpack(compare_format, before)))
                   if a != b]
        row = {
            "draw": event, "image": str(target.resource), "layer": target.firstSlice,
            "size": [texture.width, texture.height], "indices": mesh.numIndices,
            "viewport": [viewport.x, viewport.y, viewport.width, viewport.height],
            "unique_vertices": len(indices), "behind_projection": behind,
            "vertex_bounds_px_px_z": [[min(v), max(v)] for v in zip(*bounds)],
            "vertex_outside_xyz": outside, "changed_depth_texels": len(changed),
            "depth_bounds_px": [[min(v), max(v)] for v in zip(*changed)],
        }
        if point is not None:
            x, y = point
            assert 0 <= x < texture.width and 0 <= y < texture.height
            offset = (y * texture.width + x) * struct.calcsize(compare_format)
            row["point_xy"] = [x, y]
            row["point_depth_codes_before_after"] = [
                struct.unpack_from(compare_format, data, offset)[0] for data in (before, after)
            ]
        rows.append(row)
    return rows


report = Path(os.environ["BOTW_SHADOW_REPORT"])
capture = rd.OpenCaptureFile()
replay = None
try:
    assert capture.OpenFile(os.environ["BOTW_SHADOW_CAPTURE"], "", None) == rd.ResultCode.Succeeded
    result, replay = capture.OpenCapture(rd.ReplayOptions(), None)
    assert result == rd.ResultCode.Succeeded, result
    pairs = [tuple(map(int, pair.split(":"))) for pair in os.environ["BOTW_SHADOW_DRAWS"].split(",")]
    point = os.environ.get("BOTW_SHADOW_POINT")
    point = tuple(map(int, point.split(","))) if point else None
    report.write_text(json.dumps(inspect(replay, pairs, point), indent=2), encoding="utf-8")
except Exception:
    report.with_suffix(".error.txt").write_text(traceback.format_exc(), encoding="utf-8")
    sys.exit(1)
finally:
    if replay:
        replay.Shutdown()
    capture.Shutdown()
sys.exit(0)

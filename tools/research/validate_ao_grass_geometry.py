"""Check actual projected grass-card coverage at the paired AO blocker."""
import json
import math
import os
import struct
import sys
import traceback
from pathlib import Path

import renderdoc as rd

OUT = Path(os.environ["BOTW_FOG_OUT"])
NATIVE = next(Path(os.environ["BOTW_DAY_NIGHT_DIR"]).glob("*frame4188.rdc"))
HOST = OUT / "renderer-paired-4188-grass-depth-tufts_capture.rdc"
NATIVE_EID, HOST_EID = 4621, 18836
PIXEL = (492.5, 442.5)
PS = rd.ShaderStage.Pixel


def actions(items):
    for action in items:
        yield action
        yield from actions(action.children)


def projection(replay, action):
    replay.SetFrameEvent(action.eventId, True)
    viewport = replay.GetPipelineState().GetViewport(0)
    mesh = replay.GetPostVSData(0, 0, rd.MeshDataStage.VSOut)
    assert mesh.vertexResourceId != rd.ResourceId.Null()
    assert mesh.indexResourceId != rd.ResourceId.Null()
    code = {2: "<H", 4: "<I"}[mesh.indexByteStride]
    raw = replay.GetBufferData(mesh.indexResourceId, mesh.indexByteOffset,
                               mesh.numIndices * mesh.indexByteStride)
    indices = [i for i, in struct.iter_unpack(code, bytes(raw))]
    assert len(indices) == action.numIndices and len(indices) % 3 == 0
    # The replay remaps indices relative to the extracted vertex stream.
    if getattr(mesh, "baseVertex", 0):
        indices = [index + mesh.baseVertex for index in indices]
    assert min(indices) >= 0
    vertex_bytes = bytes(replay.GetBufferData(mesh.vertexResourceId, mesh.vertexByteOffset,
                                               (1 + max(indices)) * mesh.vertexByteStride))

    def project(index):
        clip = struct.unpack_from("<4f", vertex_bytes, index * mesh.vertexByteStride)
        x, y, z, w = clip
        if w <= 0:
            return None
        return (viewport.x + (x / w + 1) * viewport.width / 2,
                viewport.y + (y / w + 1) * viewport.height / 2, z / w)

    return [project(i) for i in range(1 + max(indices))], indices


def weights(points, x, y):
    (ax, ay, _), (bx, by, _), (cx, cy, _) = points
    determinant = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
    if abs(determinant) < 1e-10:
        return None
    u = ((by - cy) * (x - cx) + (cx - bx) * (y - cy)) / determinant
    v = ((cy - ay) * (x - cx) + (ax - cx) * (y - cy)) / determinant
    return (u, v, 1 - u - v)


def coverage(points, indices, native):
    hits, close = [], []
    x, y = PIXEL
    for i in range(0, len(indices), 3):
        tri = [points[j] for j in indices[i:i + 3]]
        if any(p is None for p in tri):
            continue
        if not (min(p[0] for p in tri) - 8 <= x <= max(p[0] for p in tri) + 8
                and min(p[1] for p in tri) - 8 <= y <= max(p[1] for p in tri) + 8):
            continue
        bary = weights(tri, x, y)
        if bary is None:
            continue
        depth = sum(w * p[2] for w, p in zip(bary, tri))
        if min(bary) >= 0 and 0 <= depth <= 1:
            z_m = 1 / (1 - depth * (1 - 1 / 25000)) if native else 1 / max(depth, 1 / 25000)
            hits.append({"primitive": i // 3, "depth_m": z_m, "triangle": tri})
        else:
            # Screen-space distance from the pixel to the triangle edges.
            def edge(a, b):
                dx, dy = (b[j] - a[j] for j in range(2))
                denom = dx * dx + dy * dy
                t = min(1, max(0, ((x - a[0]) * dx + (y - a[1]) * dy) / denom)) if denom else 0
                return math.hypot(a[0] + t * dx - x, a[1] + t * dy - y)
            distance = min(edge(tri[j - 1], tri[j]) for j in range(3))
            close.append({"primitive": i // 3, "edge_distance_px": distance, "triangle": tri})
    return hits, close


def native(replay, draws):
    points, indices = projection(replay, draws[NATIVE_EID])
    hits, _ = coverage(points, indices, True)
    winner = next(hit for hit in hits if hit["primitive"] == 10)
    assert abs(winner["depth_m"] - 19.4434) < 0.003, winner
    return {"draw": NATIVE_EID, "covering_primitives": hits, "pixel_history_winner": winner}


def host(replay, draws):
    replay.SetFrameEvent(HOST_EID, True)
    pipe = replay.GetPipelineState()
    shader = pipe.GetShader(PS)
    texture = pipe.GetReadOnlyResources(PS)[0].descriptor.resource
    events = sorted({use.eventId for use in replay.GetUsage(texture)
                     if use.eventId in draws and draws[use.eventId].numIndices
                     and 16817 < use.eventId < 19118})
    hits, nearest, used = [], None, []
    for eid in events:
        replay.SetFrameEvent(eid, False)
        if replay.GetPipelineState().GetShader(PS) != shader:
            continue
        action = draws[eid]
        assert action.numInstances == 1, (eid, action.numInstances)
        points, indices = projection(replay, action)
        on_pixel, nearby = coverage(points, indices, False)
        used.append(eid)
        hits.extend(dict(hit, event=eid) for hit in on_pixel)
        if nearby:
            candidate = min(nearby, key=lambda item: item["edge_distance_px"])
            if nearest is None or candidate["edge_distance_px"] < nearest["edge_distance_px"]:
                nearest = dict(candidate, event=eid)
    assert HOST_EID in used
    return {"tuft_prepass_draws": len(used), "covering_primitives": hits,
            "nearest_noncovering_triangle": nearest}


def run(path, report):
    capture = rd.OpenCaptureFile()
    replay = None
    try:
        assert capture.OpenFile(str(path), "", None) == rd.ResultCode.Succeeded
        status, replay = capture.OpenCapture(rd.ReplayOptions(), None)
        assert status == rd.ResultCode.Succeeded
        return report(replay, {a.eventId: a for a in actions(replay.GetRootActions())})
    finally:
        if replay:
            replay.Shutdown()
        capture.Shutdown()


with (OUT / "ao-grass-geometry.log").open("w", buffering=1) as log:
    sys.stdout = sys.stderr = log
    try:
        results = {"native": run(NATIVE, native), "renderer": run(HOST, host)}
        (OUT / "ao-grass-geometry.json").write_text(json.dumps(results, indent=2))
        for version, report in results.items():
            print(version, report)
    except Exception:
        traceback.print_exc()
        sys.exit(1)
    sys.exit(0)

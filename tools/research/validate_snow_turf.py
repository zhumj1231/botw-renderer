"""Isolate the 3 m turf draw group in the JP v208 snow-day baseline.

Run with qrenderdoc --python. BOTW_WEATHER_ROOT points to the native
frame 142924 and BOTW_FOG_OUT holds the local readback and optional image.
"""

import json
import os
import struct
import sys
import traceback
from collections import Counter, defaultdict
from pathlib import Path

import renderdoc as rd

OUT = Path(os.environ["BOTW_FOG_OUT"])
NATIVE = next(Path(os.environ["BOTW_WEATHER_ROOT"]).glob("*frame142924.rdc"))
PS, VS = rd.ShaderStage.Pixel, rd.ShaderStage.Vertex
SUB = rd.Subresource(0, 0, 0)
FIRST, LAST, CHECKPOINT = 5107, 5329, 5158
ROI = (140, 470, 545, 685)
TRIANGLES_PER_TEMPLATE = 6400
TRIANGLE_BYTES = 3 * 8


def actions(items):
    for item in items:
        yield item
        yield from actions(item.children)


def morton_bin(triangle):
    x, z = (min(3, max(0, (position - 64) // 32)) for position in triangle[:2])
    return (x & 1) | ((z & 1) << 1) | ((x & 2) << 1) | ((z & 2) << 2)


def verify_bins(replay, vertex, rows):
    """Verify the two Morton-sorted regions up to the last submitted triangle."""
    size = TRIANGLES_PER_TEMPLATE * TRIANGLE_BYTES
    last = max(base + first + count for _, base, first, count in rows)
    raw = bytes(replay.GetBufferData(vertex.resourceId, vertex.byteOffset, last * 8))
    catalogs = []
    for start in (0, size):
        original = [raw[i:i + TRIANGLE_BYTES] for i in range(start, start + size, TRIANGLE_BYTES)]
        sorted_triangles = sorted(original, key=morton_bin)
        offset = start + 2 * size
        # RenderDoc copies the GPU-referenced extent. The final bucket
        # can be partial in the capture even though its source is intact.
        portion = raw[offset:offset + size]
        assert b"".join(sorted_triangles).startswith(portion)
        sizes = Counter(map(morton_bin, original))
        first_triangle = TRIANGLES_PER_TEMPLATE
        bins = {}
        for bucket in range(16):
            count = sizes[bucket]
            if count:
                bins[first_triangle] = (bucket, count)
                first_triangle += count
        catalogs.append(bins)

    intervals = defaultdict(lambda: (0.0, 1.0))
    checkpoint = None
    for tile, base, first, count in rows:
        template = base // (6 * TRIANGLES_PER_TEMPLATE)
        bucket, total = catalogs[template][first // 3]
        size = count // 3
        lo, hi = intervals[tile]
        intervals[tile] = (max(lo, size / total), min(hi, (size + 1) / total))
        if tile == (-3675.0, -2805.0) and bucket == 3:
            checkpoint = {"tile_xz": tile, "bucket": bucket, "submitted": size,
                          "available": total, "ratio_interval": None}
    assert all(lo < hi for lo, hi in intervals.values())
    assert checkpoint is not None
    checkpoint["ratio_interval"] = intervals[checkpoint["tile_xz"]]
    return checkpoint


def inspect(replay):
    draws = list(actions(replay.GetRootActions()))
    present = next(a for a in reversed(draws) if a.flags & rd.ActionFlags.Present)
    replay.SetFrameEvent(CHECKPOINT, True)
    pipe = replay.GetPipelineState()
    pipeline, fragment = pipe.GetGraphicsPipelineObject(), pipe.GetShader(PS)
    assert not pipe.GetReadOnlyResources(PS)
    vertex = pipe.GetVBuffers()[0]
    assert vertex.byteStride == 8
    albedo = pipe.GetOutputTargets()[1].resource
    depth = pipe.GetDepthTarget().resource

    tiles, rows, triangles = set(), [], 0
    for a in draws:
        if not FIRST <= a.eventId <= LAST or not a.numIndices:
            continue
        replay.SetFrameEvent(a.eventId, False)
        if replay.GetPipelineState().GetGraphicsPipelineObject() != pipeline:
            continue
        replay.SetFrameEvent(a.eventId, True)
        p = replay.GetPipelineState()
        vs = p.GetShaderReflection(VS)
        block, = (b.descriptor for b in p.GetConstantBlocks(VS)
                  if vs.constantBlocks[b.access.index].name == "ufBlock_var")
        tile = struct.unpack("<4f", bytes(replay.GetBufferData(
            block.resource, block.byteOffset + 16, 16)))
        assert tile[:2] == (3.0, 3.0) and a.numIndices % 3 == 0
        tiles.add(tile[2:])
        indices = p.GetIBuffer()
        assert indices.byteStride == 2
        index_data = bytes(replay.GetBufferData(indices.resourceId,
            indices.byteOffset + 2 * a.indexOffset, 2 * a.numIndices))
        values = struct.unpack("<{}H".format(a.numIndices), index_data)
        first = values[0]
        assert values == tuple(range(first, first + a.numIndices))
        rows.append((tile[2:], a.baseVertex, first, a.numIndices))
        triangles += a.numIndices // 3
    checkpoint = verify_bins(replay, vertex, rows)

    def read(event, resource):
        replay.SetFrameEvent(event, True)
        return bytes(replay.GetTextureData(resource, SUB))

    first_depth = read(FIRST - 1, depth)
    last_depth = read(LAST, depth)
    last_albedo = read(LAST, albedo)
    backbuffer = present.copyDestination
    display = read(present.eventId, backbuffer)
    assert all(len(data) == 1280 * 720 * 4
               for data in (first_depth, last_depth, last_albedo, display))
    suppress, message = replay.BuildTargetShader(
        "main", rd.ShaderEncoding.GLSL, b"#version 450\nvoid main() { discard; }\n",
        rd.ShaderCompileFlags(), PS)
    assert suppress != rd.ResourceId.Null(), message
    replay.ReplaceResource(fragment, suppress)
    try:
        assert read(FIRST - 1, depth) == first_depth
        no_turf_depth = read(LAST, depth)
        no_turf_albedo = read(LAST, albedo)
        no_turf_display = read(present.eventId, backbuffer)
        if os.environ.get("BOTW_SNOW_TURF_SAVE_IMAGE") == "1":
            save = rd.TextureSave()
            save.resourceId = backbuffer
            save.destType = rd.FileType.PNG
            save.mip = 0
            save.slice.sliceIndex = 0
            save.alpha = rd.AlphaMapping.Discard
            result = replay.SaveTexture(save, str(OUT / "snow-142924-without-turf.png"))
            assert result == rd.ResultCode.Succeeded, result
    finally:
        replay.RemoveReplacement(fragment)
        replay.FreeTargetResource(suppress)

    def changed(before, after, region, rgb_only=False):
        x0, y0, x1, y1 = region
        width = 3 if rgb_only else 4
        offsets = (4 * (y * 1280 + x) for y in range(y0, y1) for x in range(x0, x1))
        return sum(before[i:i + width] != after[i:i + width] for i in offsets)

    return {"first_event": FIRST, "last_event": LAST, "draws": len(rows),
            "tiles": len(tiles), "triangles": triangles, "foreground_rect": ROI,
            "checkpoint_bin": checkpoint,
            "depth_pixels_changed": changed(last_depth, no_turf_depth, (0, 0, 1280, 720)),
            "foreground_depth_pixels_changed": changed(last_depth, no_turf_depth, ROI),
            "foreground_albedo_rgb_pixels_changed": changed(last_albedo, no_turf_albedo, ROI, True),
            "foreground_display_rgb_pixels_changed": changed(display, no_turf_display, ROI, True)}


with (OUT / "snow-turf-ab.log").open("w", buffering=1) as log:
    sys.stdout = sys.stderr = log
    capture = rd.OpenCaptureFile()
    replay = None
    try:
        assert capture.OpenFile(str(NATIVE), "", None) == rd.ResultCode.Succeeded
        status, replay = capture.OpenCapture(rd.ReplayOptions(), None)
        assert status == rd.ResultCode.Succeeded, status
        result = inspect(replay)
        (OUT / "snow-turf-ab.json").write_text(json.dumps(result, indent=2))
        print(json.dumps(result, indent=2))
    except Exception:
        traceback.print_exc()
        sys.exit(1)
    finally:
        if replay:
            replay.Shutdown()
        capture.Shutdown()
    sys.exit(0)

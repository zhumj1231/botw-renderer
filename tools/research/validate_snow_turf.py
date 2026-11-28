"""Isolate the 3 m turf draw group in the JP v208 snow-day baseline.

Run with qrenderdoc --python. BOTW_WEATHER_ROOT points to the native
frame 142924 and BOTW_FOG_OUT holds the local readback and optional image.
"""

import json
import math
import os
import statistics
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
VERTEX_BYTES = 8
TRIANGLE_BYTES = 3 * VERTEX_BYTES
SHARED_BYTES = 6
SIGNED_CORNERS = ((-127, 0), (127, 0), (0, 127))


def actions(items):
    for item in items:
        yield item
        yield from actions(item.children)


def morton_bin(triangle):
    x, z = (min(3, max(0, (position - 64) // 32)) for position in triangle[:2])
    return (x & 1) | ((z & 1) << 1) | ((x & 2) << 1) | ((z & 2) << 2)


def audit_template(triangles):
    """Check the shared payload and signed corner on every unsorted triangle."""
    assert len(triangles) == TRIANGLES_PER_TEMPLATE
    shared_max_lean_sq = 0
    length_codes = Counter()
    for triangle in triangles:
        vertices = [triangle[i:i + VERTEX_BYTES]
                    for i in range(0, TRIANGLE_BYTES, VERTEX_BYTES)]
        shared = vertices[0][:SHARED_BYTES]
        assert all(vertex[:SHARED_BYTES] == shared for vertex in vertices)
        assert tuple(struct.unpack_from("bb", vertex, SHARED_BYTES)
                     for vertex in vertices) == SIGNED_CORNERS
        length_codes[shared[3]] += 1
        lean_x, lean_z = struct.unpack_from("bb", shared, 4)
        shared_max_lean_sq = max(shared_max_lean_sq, lean_x ** 2 + lean_z ** 2)
    return {"triangles": len(triangles), "shared_bytes_per_triangle": SHARED_BYTES,
            "signed_corners": SIGNED_CORNERS,
            "byte_3_range": [min(length_codes), max(length_codes)],
            "byte_3_distinct": len(length_codes),
            "max_quantized_lean_xz_length": shared_max_lean_sq ** 0.5 / 127}


def verify_bins(replay, vertex, rows):
    """Verify the two Morton-sorted regions up to the last submitted triangle."""
    size = TRIANGLES_PER_TEMPLATE * TRIANGLE_BYTES
    last = max(base + first + count for _, base, first, count in rows)
    raw = bytes(replay.GetBufferData(vertex.resourceId, vertex.byteOffset, last * VERTEX_BYTES))
    catalogs, templates = [], []
    for start in (0, size):
        original = [raw[i:i + TRIANGLE_BYTES] for i in range(start, start + size, TRIANGLE_BYTES)]
        templates.append(audit_template(original))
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
    return checkpoint, templates


def inspect_vertex_stage(replay, pipe):
    reflection = pipe.GetShaderReflection(VS)
    textures = {texture.resourceId: texture for texture in replay.GetTextures()}
    inputs = {}
    for binding in pipe.GetReadOnlyResources(VS):
        name = reflection.readOnlyResources[binding.access.index].name
        texture = textures[binding.descriptor.resource]
        inputs[name] = [texture.width, texture.height, texture.format.Name()]
    assert {name: values[:2] for name, values in inputs.items()} == {
        "textureUnitVS0": [256, 256], "textureUnitVS1": [512, 512],
        "textureUnitVS2": [128, 128], "textureUnitVS3": [320, 64],
    }

    block, = (b.descriptor for b in pipe.GetConstantBlocks(VS)
              if reflection.constantBlocks[b.access.index].name == "ufBlock_var")
    projection = struct.unpack("<16f", bytes(replay.GetBufferData(
        block.resource, block.byteOffset + 15 * 16, 64)))
    assert projection[:8] == (projection[0], 0, 0, 0, 0, projection[5], 0, 0)
    assert projection[12:] == (0, 0, -1, 0)
    scale_x, scale_y = projection[0], projection[5]
    assert scale_x > 0 and scale_y > 0

    mesh = replay.GetPostVSData(0, 0, rd.MeshDataStage.VSOut)
    index_format = {2: "<H", 4: "<I"}[mesh.indexByteStride]
    index_bytes = replay.GetBufferData(mesh.indexResourceId, mesh.indexByteOffset,
                                      mesh.numIndices * mesh.indexByteStride)
    indices = [index for index, in struct.iter_unpack(index_format, index_bytes)]
    assert len(indices) == 87
    vertices = replay.GetBufferData(mesh.vertexResourceId, mesh.vertexByteOffset,
                                    (max(indices) + 1) * mesh.vertexByteStride)

    def view_position(index):
        x, y, _, w = struct.unpack_from("<4f", vertices, index * mesh.vertexByteStride)
        # Clip w is -view.z. An image-space Y flip leaves distances unchanged.
        return x / scale_x, y / scale_y, -w

    def distance(a, b):
        return math.sqrt(sum((u - v) ** 2 for u, v in zip(a, b)))

    widths, tip_distances = [], []
    for i in range(0, len(indices), 3):
        left, right, tip = map(view_position, indices[i:i + 3])
        middle = [(a + b) * 0.5 for a, b in zip(left, right)]
        widths.append(distance(left, right))
        tip_distances.append(distance(middle, tip))

    def bounds(values):
        assert all(math.isfinite(value) for value in values)
        return [min(values), statistics.median(values), max(values)]

    return {"textures": inputs, "post_vs_triangles": len(widths),
            "base_width_m_min_median_max": bounds(widths),
            "midpoint_to_tip_m_min_median_max": bounds(tip_distances)}


def inspect(replay):
    draws = list(actions(replay.GetRootActions()))
    present = next(a for a in reversed(draws) if a.flags & rd.ActionFlags.Present)
    replay.SetFrameEvent(CHECKPOINT, True)
    pipe = replay.GetPipelineState()
    pipeline, fragment = pipe.GetGraphicsPipelineObject(), pipe.GetShader(PS)
    assert not pipe.GetReadOnlyResources(PS)
    vertex = pipe.GetVBuffers()[0]
    assert vertex.byteStride == VERTEX_BYTES
    checkpoint_vs = inspect_vertex_stage(replay, pipe)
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
    checkpoint, templates = verify_bins(replay, vertex, rows)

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
            "checkpoint_bin": checkpoint, "packed_vertex_templates": templates,
            "checkpoint_vertex_stage": checkpoint_vs,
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

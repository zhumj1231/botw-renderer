"""Isolate the 3 m turf draw group in the JP v208 snow-day baseline.

Run with qrenderdoc --python. BOTW_WEATHER_ROOT points to the native
frame 142924 and BOTW_FOG_OUT holds the local readback and optional image.
Set BOTW_SNOW_TURF_EXPORT_FIXTURE=1 to export tiles and triangle counts.
Set BOTW_SNOW_TURF_VIEWER to the filename of the matching viewer capture.
Set BOTW_SNOW_SHORT_SCATTER=1 to isolate the two earlier scatter groups.
Set BOTW_SNOW_CROSS_ALPHA_AB=1 to compare DrawCross depth without alpha
discard on both sides of the short-scatter comparison.
"""

import hashlib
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
WIDTH, HEIGHT = 1280, 720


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
    submitted = defaultdict(lambda: [0] * 16)
    checkpoint = None
    for tile, base, first, count in rows:
        template = base // (6 * TRIANGLES_PER_TEMPLATE)
        bucket, total = catalogs[template][first // 3]
        size = count // 3
        submitted[tile][bucket] += size
        lo, hi = intervals[tile]
        intervals[tile] = (max(lo, size / total), min(hi, (size + 1) / total))
        if tile == (-3675.0, -2805.0) and bucket == 3:
            checkpoint = {"tile_xz": tile, "bucket": bucket, "submitted": size,
                          "available": total, "ratio_interval": None}
    assert all(lo < hi for lo, hi in intervals.values())
    assert checkpoint is not None
    checkpoint["ratio_interval"] = intervals[checkpoint["tile_xz"]]
    return checkpoint, templates, submitted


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

    basis = list(struct.iter_unpack("<4f", replay.GetBufferData(
        block.resource, block.byteOffset + 12 * 16, 48)))
    widths, tip_distances, lean, world = vertex_distances(replay, scale_x, scale_y, basis)
    assert len(widths) == 29
    return {"textures": inputs, **vertex_summary(widths, tip_distances, lean),
            "median_world_xz_over_y": [statistics.median(axis) for axis in zip(*world)]}


def vertex_distances(replay, scale_x, scale_y, basis=None):
    mesh = replay.GetPostVSData(0, 0, rd.MeshDataStage.VSOut)
    if mesh.indexByteStride:
        index_format = {2: "<H", 4: "<I"}[mesh.indexByteStride]
        index_bytes = replay.GetBufferData(mesh.indexResourceId, mesh.indexByteOffset,
                                           mesh.numIndices * mesh.indexByteStride)
        indices = [index for index, in struct.iter_unpack(index_format, index_bytes)]
    else:
        indices = list(range(mesh.numIndices))
    assert indices and len(indices) % 3 == 0
    vertices = replay.GetBufferData(mesh.vertexResourceId, mesh.vertexByteOffset,
                                    (max(indices) + 1) * mesh.vertexByteStride)

    viewport = replay.GetPipelineState().GetViewport(0)

    def positions(index):
        x, y, _, w = struct.unpack_from("<4f", vertices, index * mesh.vertexByteStride)
        # Clip w is -view.z. An image-space Y flip leaves distances unchanged.
        view = (x / scale_x, -math.copysign(1, viewport.height) * y / scale_y, -w)
        screen = (x / w * viewport.width * 0.5, y / w * viewport.height * 0.5) if w else None
        return view, screen

    def distance(a, b):
        return math.sqrt(sum((u - v) ** 2 for u, v in zip(a, b)))

    widths, tip_distances, lean, world_tilt = [], [], [], []
    for i in range(0, len(indices), 3):
        (left, screen_left), (right, screen_right), (tip, screen_tip) = map(
            positions, indices[i:i + 3])
        middle = [(a + b) * 0.5 for a, b in zip(left, right)]
        widths.append(distance(left, right))
        tip_distances.append(distance(middle, tip))
        if basis:
            delta = [a - b for a, b in zip(tip, middle)]
            x, y, z = [sum(delta[row] * basis[row][axis] for row in range(3))
                       for axis in range(3)]
            if y > 1e-6:
                world_tilt.append((x / y, z / y))
        if None not in (screen_left, screen_right, screen_tip) and max(left[2], right[2], tip[2]) < 0:
            dx = screen_tip[0] - (screen_left[0] + screen_right[0]) * 0.5
            dy = (screen_left[1] + screen_right[1]) * 0.5 - screen_tip[1]
            lean.append(math.degrees(math.atan2(dx, dy)))

    return widths, tip_distances, lean, world_tilt


def vertex_summary(widths, tip_distances, lean):
    def bounds(values):
        assert all(math.isfinite(value) for value in values)
        return [min(values), statistics.median(values), max(values)]

    return {"post_vs_triangles": len(widths),
            "base_width_m_min_median_max": bounds(widths),
            "midpoint_to_tip_m_min_median_max": bounds(tip_distances),
            "screen_lean_deg_median": statistics.median(lean) if lean else None}


def read(replay, event, resource):
    replay.SetFrameEvent(event, True)
    return bytes(replay.GetTextureData(resource, SUB))


def turf_surface(depth_after, depth_before, albedo):
    assert all(len(data) == WIDTH * HEIGHT * 4 for data in (depth_after, depth_before, albedo))
    x0, y0, x1, y1 = ROI
    return {
        (x, y): (struct.unpack_from("<f", depth_after, i)[0], tuple(albedo[i:i + 3]))
        for y in range(y0, y1)
        for x in range(x0, x1)
        for i in (4 * (y * WIDTH + x),)
        if depth_after[i:i + 4] != depth_before[i:i + 4]
    }


def inspect_short_scatter(replay, depth, albedo, backbuffer, present):
    groups = (4467, 4967)
    figures, main_surface = [], {}
    full_roi = (0, 0, WIDTH, HEIGHT)
    before = 4466
    before_depth = read(replay, before, depth)
    final_depth = read(replay, LAST, depth)
    final_albedo = read(replay, LAST, albedo)
    display = read(replay, present, backbuffer)
    textures = {texture.resourceId: texture for texture in replay.GetTextures()}
    suppress, error = replay.BuildTargetShader(
        "main", rd.ShaderEncoding.GLSL, b"#version 450\nvoid main() { discard; }\n",
        rd.ShaderCompileFlags(), PS)
    assert suppress != rd.ResourceId.Null(), error
    try:
        for event in groups:
            replay.SetFrameEvent(event, True)
            pipe = replay.GetPipelineState()
            assert pipe.GetDepthTarget().resource == depth
            assert pipe.GetOutputTargets()[1].resource == albedo
            binding, = pipe.GetReadOnlyResources(PS)
            texture = textures[binding.descriptor.resource]
            mip0 = bytes(replay.GetTextureData(texture.resourceId, SUB))
            shader = pipe.GetShader(PS)
            replay.ReplaceResource(shader, suppress)
            try:
                assert read(replay, before, depth) == before_depth
                without_depth = read(replay, LAST, depth)
                without_albedo = read(replay, LAST, albedo)
                without_display = read(replay, present, backbuffer)
                if event == groups[0]:
                    main_surface["cutout"] = turf_surface(final_depth, without_depth, final_albedo)
                figures.append({
                    "draw": event,
                    "atlas": [texture.width, texture.height, texture.format.Name()],
                    "atlas_mip0_sha256": hashlib.sha256(mip0).hexdigest(),
                    "depth_pixels": changed(final_depth, without_depth, full_roi),
                    "foreground_depth_pixels": changed(final_depth, without_depth, ROI),
                    "foreground_albedo_pixels": changed(final_albedo, without_albedo, ROI, True),
                    "foreground_display_pixels": changed(display, without_display, ROI, True),
                })
            finally:
                replay.RemoveReplacement(shader)
            if event == groups[0] and os.environ.get("BOTW_SNOW_CROSS_ALPHA_AB") == "1":
                opaque_depth = depth_with_fragment(replay, event, LAST, depth, "")
                main_surface["opaque"] = turf_surface(opaque_depth, without_depth, final_albedo)
    finally:
        replay.FreeTargetResource(suppress)
    return figures, main_surface


def changed(before, after, region, rgb_only=False):
    x0, y0, x1, y1 = region
    width = 3 if rgb_only else 4
    offsets = (4 * (y * WIDTH + x) for y in range(y0, y1) for x in range(x0, x1))
    return sum(before[i:i + width] != after[i:i + width] for i in offsets)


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

    tiles, rows, triangles = Counter(), [], 0
    measure_all = bool(os.environ.get("BOTW_SNOW_TURF_VIEWER"))
    widths, tips, angles = [], [], []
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
        tiles[tile[2:]] += a.numIndices // 3
        indices = p.GetIBuffer()
        assert indices.byteStride == 2
        index_data = bytes(replay.GetBufferData(indices.resourceId,
            indices.byteOffset + 2 * a.indexOffset, 2 * a.numIndices))
        values = struct.unpack("<{}H".format(a.numIndices), index_data)
        first = values[0]
        assert values == tuple(range(first, first + a.numIndices))
        rows.append((tile[2:], a.baseVertex, first, a.numIndices))
        triangles += a.numIndices // 3
        if measure_all:
            fov_y = 1.0 / math.tan(math.radians(25.0))
            width, tip, angle, _ = vertex_distances(replay, fov_y * HEIGHT / WIDTH, fov_y)
            widths.extend(width)
            tips.extend(tip)
            angles.extend(angle)
    checkpoint, templates, submitted = verify_bins(replay, vertex, rows)

    if os.environ.get("BOTW_SNOW_TURF_EXPORT_FIXTURE") == "1":
        fixture = {
            "lean_xz": checkpoint_vs["median_world_xz_over_y"],
            "tiles": [{"origin": tile, "triangles": count, "bins": submitted[tile]}
                      for tile, count in tiles.items()],
        }
        (OUT / "snow-turf-fixture.json").write_text(json.dumps(fixture, indent=2))

    first_depth = read(replay, FIRST - 1, depth)
    last_depth = read(replay, LAST, depth)
    last_albedo = read(replay, LAST, albedo)
    backbuffer = present.copyDestination
    display = read(replay, present.eventId, backbuffer)
    assert all(len(data) == 1280 * 720 * 4
               for data in (first_depth, last_depth, last_albedo, display))
    suppress, message = replay.BuildTargetShader(
        "main", rd.ShaderEncoding.GLSL, b"#version 450\nvoid main() { discard; }\n",
        rd.ShaderCompileFlags(), PS)
    assert suppress != rd.ResourceId.Null(), message
    replay.ReplaceResource(fragment, suppress)
    try:
        assert read(replay, FIRST - 1, depth) == first_depth
        no_turf_depth = read(replay, LAST, depth)
        no_turf_albedo = read(replay, LAST, albedo)
        no_turf_display = read(replay, present.eventId, backbuffer)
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

    result = {"first_event": FIRST, "last_event": LAST, "draws": len(rows),
            "tiles": len(tiles), "triangles": triangles, "foreground_rect": ROI,
            "checkpoint_bin": checkpoint, "packed_vertex_templates": templates,
            "checkpoint_vertex_stage": checkpoint_vs,
            "depth_pixels_changed": changed(last_depth, no_turf_depth, (0, 0, 1280, 720)),
            "foreground_depth_pixels_changed": changed(last_depth, no_turf_depth, ROI),
            "foreground_albedo_rgb_pixels_changed": changed(last_albedo, no_turf_albedo, ROI, True),
            "foreground_display_rgb_pixels_changed": changed(display, no_turf_display, ROI, True)}
    if measure_all:
        assert len(widths) == triangles
        result["native_turf_vertex_stage"] = vertex_summary(widths, tips, angles)
    cross_surface = None
    if os.environ.get("BOTW_SNOW_SHORT_SCATTER") == "1":
        result["short_scatter"], cross_surface = inspect_short_scatter(
            replay, depth, albedo, backbuffer, present.eventId)
    return result, turf_surface(last_depth, no_turf_depth, last_albedo), cross_surface


def compare_viewer(replay, native, expected_triangles, native_cross):
    formats = {texture.resourceId: texture.format.Name() for texture in replay.GetTextures()}
    draws, cross, field_tail = [], None, None
    for action in actions(replay.GetRootActions()):
        if (not action.flags & rd.ActionFlags.Drawcall or not action.outputs
                or formats.get(action.outputs[0]) != "R8G8_UNORM"):
            continue
        replay.SetFrameEvent(action.eventId, False)
        pipe = replay.GetPipelineState()
        vertex = pipe.GetShaderReflection(VS)
        if not vertex or vertex.entryPoint != "gbuffer_vertex":
            continue
        field_tail = action
        # The other field G-buffer writers in this baseline bind textures.
        pixel_resources = pipe.GetReadOnlyResources(PS)
        if not pixel_resources and not pipe.GetReadOnlyResources(VS):
            draws.append(action)
        if len(pixel_resources) == 1 and action.numIndices == 4446 * 6:
            cross = action
    assert draws, "viewer capture has no procedural turf draws"
    replay.SetFrameEvent(draws[-1].eventId, True)
    pipe = replay.GetPipelineState()
    albedo = pipe.GetOutputTargets()[1].resource
    depth = pipe.GetDepthTarget().resource
    end = field_tail.eventId
    depth_after = read(replay, end, depth)
    albedo_after = read(replay, end, albedo)
    if cross:
        depth_before = depth_without_draw(replay, draws[0].eventId, end, depth)
    else:
        depth_before = read(replay, draws[0].eventId - 1, depth)
    viewer = turf_surface(depth_after, depth_before, albedo_after)
    assert viewer, "procedural turf did not write visible camera depth"

    scale_y = 1.0 / math.tan(math.radians(25.0))
    scale_x = scale_y * HEIGHT / WIDTH
    widths, tips, angles = [], [], []
    for action in draws:
        replay.SetFrameEvent(action.eventId, True)
        width, tip, lean, _ = vertex_distances(replay, scale_x, scale_y)
        widths.extend(width)
        tips.extend(tip)
        angles.extend(lean)
    assert len(widths) == expected_triangles, "unexpected procedural turf triangle count"

    result = {
        "draws": len(draws), "first_event": draws[0].eventId, "last_event": draws[-1].eventId,
        **vertex_summary(widths, tips, angles), **compare_surfaces(native, viewer),
    }
    if cross and native_cross:
        without_cross = depth_without_draw(replay, cross.eventId, end, depth)
        cross_surface = turf_surface(depth_after, without_cross, albedo_after)
        assert cross_surface, "DrawCross did not write visible camera depth"
        result["short_scatter"] = {
            "viewer_event": cross.eventId, "submitted_cards": cross.numIndices // 6,
            **compare_surfaces(native_cross["cutout"], cross_surface),
        }
        if "opaque" in native_cross:
            native_opaque = native_cross["opaque"]
            opaque_depth = depth_with_fragment(replay, cross.eventId, end, depth, "")
            viewer_opaque = turf_surface(opaque_depth, without_cross, albedo_after)
            result["short_scatter"]["without_alpha_test"] = {
                "native_foreground_pixels": len(native_opaque),
                "viewer_foreground_pixels": len(viewer_opaque),
                "foreground_overlap_pixels": len(native_opaque.keys() & viewer_opaque.keys()),
                "foreground_16px_cell_count_mae": cell_error(native_opaque, viewer_opaque),
            }
    return result


def depth_without_draw(replay, draw, event, depth):
    return depth_with_fragment(replay, draw, event, depth, "discard;")


def depth_with_fragment(replay, draw, event, depth, body):
    replay.SetFrameEvent(draw, True)
    fragment = replay.GetPipelineState().GetShader(PS)
    shader, error = replay.BuildTargetShader(
        "main", rd.ShaderEncoding.GLSL,
        ("#version 450\nvoid main() { " + body + " }\n").encode("ascii"),
        rd.ShaderCompileFlags(), PS)
    assert shader != rd.ResourceId.Null(), error
    replay.ReplaceResource(fragment, shader)
    try:
        return read(replay, event, depth)
    finally:
        replay.RemoveReplacement(fragment)
        replay.FreeTargetResource(shader)


def compare_surfaces(native, viewer):
    joint = native.keys() & viewer.keys()
    assert joint, "native and viewer vegetation have no depth coverage in common"
    # Both were captured with the 1 m near plane. The native projection is
    # finite with a 25 km far plane and the viewer uses infinite reverse Z.
    native_metres = lambda value: 25000.0 / (25000.0 - 24999.0 * value)
    viewer_metres = lambda value: 1.0 / value
    z_errors = [abs(native_metres(native[p][0]) - viewer_metres(viewer[p][0]))
                for p in joint]
    rgb_errors = [abs(a - b) for p in joint for a, b in zip(native[p][1], viewer[p][1])]
    return {
        "foreground_native_pixels": len(native), "foreground_viewer_pixels": len(viewer),
        "foreground_overlap_pixels": len(joint),
        "foreground_16px_cell_count_mae": cell_error(native, viewer),
        "foreground_depth_mae_m_on_overlap": statistics.mean(z_errors),
        "foreground_albedo_mae_srgb8_on_overlap": statistics.mean(rgb_errors),
        "foreground_native_rgb_median_on_overlap": [statistics.median(native[p][1][i] for p in joint)
                                                    for i in range(3)],
        "foreground_viewer_rgb_median_on_overlap": [statistics.median(viewer[p][1][i] for p in joint)
                                                    for i in range(3)],
    }


def cell_error(native, viewer):
    def coverage(surface):
        return Counter((x // 16, y // 16) for x, y in surface)

    a, b = coverage(native), coverage(viewer)
    x0, y0, x1, y1 = ROI
    cells = ((x, y) for y in range(y0 // 16, (y1 - 1) // 16 + 1)
             for x in range(x0 // 16, (x1 - 1) // 16 + 1))
    return statistics.mean(abs(a[cell] - b[cell]) for cell in cells)


def replay_capture(path, inspect):
    capture = rd.OpenCaptureFile()
    replay = None
    try:
        assert capture.OpenFile(str(path), "", None) == rd.ResultCode.Succeeded
        status, replay = capture.OpenCapture(rd.ReplayOptions(), None)
        assert status == rd.ResultCode.Succeeded, status
        return inspect(replay)
    finally:
        if replay:
            replay.Shutdown()
        capture.Shutdown()


with (OUT / "snow-turf-ab.log").open("w", buffering=1) as log:
    sys.stdout = sys.stderr = log
    try:
        result, native_surface, cross_surface = replay_capture(NATIVE, inspect)
        print("Native turf readback complete, {} foreground pixels".format(len(native_surface)))
        viewer = os.environ.get("BOTW_SNOW_TURF_VIEWER")
        if viewer:
            result["viewer_comparison"] = replay_capture(
                OUT / viewer, lambda replay: compare_viewer(replay, native_surface,
                                                            result["triangles"], cross_surface))
        (OUT / "snow-turf-ab.json").write_text(json.dumps(result, indent=2))
        print(json.dumps(result, indent=2))
    except Exception:
        traceback.print_exc()
        sys.exit(1)
    sys.exit(0)

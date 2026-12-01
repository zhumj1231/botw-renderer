"""Isolate the 3 m turf draw group in the JP v208 snow-day baseline.

Run with qrenderdoc --python. BOTW_WEATHER_ROOT points to the native
frame 142924 and BOTW_FOG_OUT holds the local readback and optional image.
Set BOTW_SNOW_TURF_EXPORT_FIXTURE=1 to export tiles and triangle counts.
Set BOTW_SNOW_TURF_VIEWER to the filename of the matching viewer capture.
Set BOTW_SNOW_TURF_INDEPENDENT=1 for the baked-material probe.
Set BOTW_SNOW_SHORT_SCATTER=1 to isolate the two earlier scatter groups.
Set BOTW_SNOW_CROSS_ALPHA_AB=1 to compare DrawCross depth without alpha
discard on both sides of the short-scatter comparison.
Set BOTW_SNOW_WARM_AB=1 to measure display warmth with each grass pass disabled.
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
WARM_AB = os.environ.get("BOTW_SNOW_WARM_AB") == "1"
GLINT_PROBES = ((342, 514), (439, 509), (409, 502))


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
                if WARM_AB:
                    figures[-1]["display_warmth"] = compare_warmth(
                        display, without_display, textures[backbuffer].format.Name())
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


def compare_warmth(with_grass, without_grass, fmt):
    half_float = fmt == "R16G16B16A16_FLOAT"
    stride = 8 if half_float else 4
    assert len(with_grass) == len(without_grass) == WIDTH * HEIGHT * stride
    assert half_float or fmt.startswith(("R8G8B8A8_", "B8G8R8A8_")), fmt
    channels = (2, 1, 0) if fmt.startswith("B") else (0, 1, 2)

    def display_code(value):
        value = min(1.0, max(0.0, value))
        return round(255 * (12.92 * value if value <= 0.0031308
                            else 1.055 * value ** (1.0 / 2.4) - 0.055))

    deltas = []
    strong = [0, 0]
    x0, y0, x1, y1 = ROI
    for y in range(y0, y1):
        for x in range(x0, x1):
            i = stride * (y * WIDTH + x)
            warmth = []
            for image, data in enumerate((with_grass, without_grass)):
                if half_float:
                    r, g, b = map(display_code, struct.unpack_from("<3e", data, i))
                else:
                    r, g, b = (data[i + index] for index in channels)
                warmth.append(max(0, (r + g) * 0.5 - b))
                strong[image] += r >= 125 and r - b >= 15 and r - g >= 4
            deltas.append(warmth[0] - warmth[1])
    return {"increase_over_8_codes": sum(v > 8 for v in deltas),
            "decrease_over_8_codes": sum(v < -8 for v in deltas),
            "mean_signed_codes": statistics.mean(deltas),
            "strong_warm_pixels_with_without_grass": strong}


def viewer_screen_event(replay, entry, instance=None):
    for action in reversed(list(actions(replay.GetRootActions()))):
        if action.numIndices != 3 or not action.flags & rd.ActionFlags.Drawcall:
            continue
        if instance is not None and action.instanceOffset != instance:
            continue
        replay.SetFrameEvent(action.eventId, False)
        shader = replay.GetPipelineState().GetShaderReflection(PS)
        if shader and shader.entryPoint == entry:
            return action.eventId
    raise ValueError("DrawCross viewer pass not found: " + entry)


def trace_glint_inputs(replay, field_event, hdr_event, native, coverage, depth):
    replay.SetFrameEvent(field_event, True)
    outputs = replay.GetPipelineState().GetOutputTargets()
    buffers = {name: read(replay, field_event, outputs[index].resource)
               for name, index in (("class", 0), ("albedo", 1), ("normal_gloss", 3))}
    control = {}
    for y in range(192, 704, 2):
        for x in range(160, 1120, 2):
            pixel = y * WIDTH + x
            if buffers["class"][pixel * 2] != 4 or not buffers["normal_gloss"][pixel * 4 + 3] & 1:
                continue
            raw_depth, = struct.unpack_from("<f", depth, pixel * 4)
            if 0 < raw_depth < 1:
                control[x, y] = (raw_depth, tuple(buffers["albedo"][pixel * 4:pixel * 4 + 3]))
    samples = dict(control)
    samples.update(coverage)
    replay.SetFrameEvent(hdr_event, True)
    pipe = replay.GetPipelineState()
    ref = pipe.GetShaderReflection(PS)
    textures = {texture.resourceId: texture for texture in replay.GetTextures()}
    for binding in pipe.GetReadOnlyResources(PS):
        if native and ref.readOnlyResources[binding.access.index].name != "textureUnitPS1":
            continue
        desc = binding.descriptor
        tex = textures.get(desc.resource)
        if tex and (tex.width, tex.height) == (WIDTH, HEIGHT) and tex.format.Name() in (
                "R11G11B10_FLOAT", "R16G16B16A16_FLOAT"):
            hdr = bytes(replay.GetTextureData(desc.resource,
                                             rd.Subresource(desc.firstMip, desc.firstSlice, 0)))
            break
    else:
        raise ValueError("DrawCross viewer display HDR input not found")
    result = []
    for x, y in GLINT_PROBES:
        pixel = y * WIDTH + x
        sample = {"xy": [x, y], "cross_writes_depth": (x, y) in coverage,
                  "hdr_rgb": hdr_rgb(hdr, pixel, tex.format.Name())}
        for name, data in buffers.items():
            stride = len(data) // (WIDTH * HEIGHT)
            sample[name] = list(data[pixel * stride:(pixel + 1) * stride])
        result.append(sample)
    captured = {"control": control,
                "hdr": {xy: hdr_rgb(hdr, xy[1] * WIDTH + xy[0], tex.format.Name())
                        for xy in samples}}
    pre_event = 11337 if native else viewer_screen_event(replay, "preshade", instance=4)
    replay.SetFrameEvent(pre_event, True)
    targets = replay.GetPipelineState().GetOutputTargets()
    half_index = {p: (p[1] // 2) * (WIDTH // 2) + p[0] // 2 for p in samples}
    shadow = read(replay, pre_event, targets[0].resource)
    captured["shadow_red"] = {p: shadow[i * 4] for p, i in half_index.items()}
    for index, key in ((1, "fog"), (2, "diffuse")):
        resource = targets[index].resource
        data = read(replay, pre_event, resource)
        fmt = textures[resource].format.Name()
        captured[key] = {p: hdr_rgb(data, i, fmt) for p, i in half_index.items()}
    if not native:
        captured["viewer_resolve"] = trace_viewer_resolve(replay, textures, targets, buffers, samples)
    return {"field_event": field_event, "hdr_event": hdr_event, "points": result}, captured


def trace_viewer_resolve(replay, textures, pre_targets, buffers, coverage):
    """Replay the viewer's footprint over the buffers bound to compose."""
    event = viewer_screen_event(replay, "compose", instance=4)
    replay.SetFrameEvent(event, True)
    pipe = replay.GetPipelineState()
    inputs = {b.descriptor.resource for b in pipe.GetReadOnlyResources(PS)}
    data = {}
    for index, key in ((4, "half_guides"), (2, "half_diffuse"),
                       (1, "half_fog"), (0, "half_shadow")):
        resource = pre_targets[index].resource
        tex = textures[resource]
        assert resource in inputs and (tex.width, tex.height) == (WIDTH // 2, HEIGHT // 2), key
        data[key] = read(replay, event, resource), tex.format.Name()
    guides, fmt = data["half_guides"]
    assert fmt == "R32G32_FLOAT", fmt
    normals = buffers["normal_gloss"]
    assert len(normals) == WIDTH * HEIGHT * 4
    clip_scale = 1.0 / math.tan(math.radians(25.0))
    result = {}
    for (x, y), (raw_depth, _) in coverage.items():
        fx, fy = (x + 0.5) * 0.5 - 0.5, (y + 0.5) * 0.5 - 0.5
        bx, by = math.floor(fx), math.floor(fy)
        taps = [(min(WIDTH // 2 - 1, max(0, bx + dx)),
                 min(HEIGHT // 2 - 1, max(0, by + dy)))
                for dx, dy in ((0, 0), (1, 0), (0, 1), (1, 1))]
        indices = [ty * (WIDTH // 2) + tx for tx, ty in taps]
        rows = [struct.unpack_from("<2f", guides, index * 8) for index in indices]
        normal_offset = (y * WIDTH + x) * 4
        normal_guide = sum(normals[normal_offset:normal_offset + 3]) / (3 * 255)
        z = 1.0 / raw_depth
        valid = [i for i, (depth, _) in enumerate(rows) if depth > 0]
        if not valid:
            result[x, y] = {"path": "fallback"}
            continue
        fully_valid = len(valid) == 4
        depth_scale = 2 * clip_scale / z if fully_valid else 2 / max(z, 0.3)
        cost = [abs(depth - z) * depth_scale + 4 * abs(normal - normal_guide)
                for depth, normal in rows]
        if fully_valid:
            d0, d1 = cost[0] - cost[3], cost[2] - cost[1]
            u = min(1.0, max(0.0, fx - bx + d0 + d1))
            v = min(1.0, max(0.0, fy - by + d0 - d1))
            weights = ((1 - u) * (1 - v), u * (1 - v), (1 - u) * v, u * v)
        else:
            best = min(valid, key=lambda i: (cost[i], (taps[i][0] - fx) ** 2
                                              + (taps[i][1] - fy) ** 2))
            weights = tuple(float(i == best) for i in range(4))
        sample = {"path": "weighted" if fully_valid else "single"}
        for key in ("half_diffuse", "half_fog"):
            image, fmt = data[key]
            colors = [hdr_rgb(image, index, fmt) for index in indices]
            sample[key] = [sum(weight * color[c] for weight, color in zip(weights, colors))
                           for c in range(3)]
        sample["shadow_red"] = sum(weight * data["half_shadow"][0][4 * index]
                                   for weight, index in zip(weights, indices))
        result[x, y] = sample
    return result


def hdr_rgb(data, pixel, fmt):
    if fmt == "R16G16B16A16_FLOAT":
        return struct.unpack_from("<3e", data, pixel * 8)
    assert fmt == "R11G11B10_FLOAT", fmt
    word, = struct.unpack_from("<I", data, pixel * 4)

    def decode(value, bits):
        exponent = value >> bits
        fraction = (value & ((1 << bits) - 1)) / (1 << bits)
        return math.ldexp(fraction if exponent == 0 else 1 + fraction,
                          -14 if exponent == 0 else exponent - 15)

    return decode(word & 2047, 6), decode((word >> 11) & 2047, 6), decode(word >> 22, 5)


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
    if WARM_AB:
        backbuffer_format = next(t.format.Name() for t in replay.GetTextures()
                                 if t.resourceId == backbuffer)
        result["turf_display_warmth"] = compare_warmth(display, no_turf_display, backbuffer_format)
    cross_surface = None
    if os.environ.get("BOTW_SNOW_SHORT_SCATTER") == "1":
        result["short_scatter"], cross_surface = inspect_short_scatter(
            replay, depth, albedo, backbuffer, present.eventId)
        if WARM_AB:
            result["glint_inputs"], cross_surface["hdr"] = trace_glint_inputs(
                replay, LAST, 13537, True, cross_surface["cutout"], last_depth)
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
    assert draws or (cross and native_cross), "viewer capture has no comparable ground-cover draws"
    reference_draw = draws[-1] if draws else cross
    replay.SetFrameEvent(reference_draw.eventId, True)
    pipe = replay.GetPipelineState()
    albedo = pipe.GetOutputTargets()[1].resource
    depth = pipe.GetDepthTarget().resource
    end = field_tail.eventId
    depth_after = read(replay, end, depth)
    albedo_after = read(replay, end, albedo)
    result = {}
    if draws:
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
        if os.environ.get("BOTW_SNOW_TURF_INDEPENDENT") == "1":
            assert 0 < len(widths) <= 197 * 64, "baked turf exceeds its work budget"
        else:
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
        if WARM_AB:
            display_event = viewer_screen_event(replay, "hdr_compose")
            replay.SetFrameEvent(display_event, True)
            target = replay.GetPipelineState().GetOutputTargets()[0].resource
            display = read(replay, display_event, target)
            warm_draws = [("cross_display_warmth", cross.eventId)]
            if draws:
                warm_draws.append(("turf_display_warmth", draws[0].eventId))
            for key, event in warm_draws:
                suppressed = depth_without_draw(replay, event, display_event, target)
                result[key] = compare_warmth(display, suppressed, formats[target])
            result["glint_inputs"], viewer_hdr = trace_glint_inputs(
                replay, end, display_event, False, cross_surface, depth_after)
            result["matched_cross_hdr"] = compare_field_hdr(
                native_cross["cutout"], cross_surface, native_cross["hdr"], viewer_hdr)
            result["matched_flagged_field_hdr"] = compare_field_hdr(
                native_cross["hdr"]["control"], viewer_hdr["control"],
                native_cross["hdr"], viewer_hdr)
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


def compare_field_hdr(native, viewer, native_stages, viewer_stages):
    joint = native.keys() & viewer.keys()
    # Match the near-1 m finite native and infinite reverse-Z viewer projections.
    depth_match = [p for p in joint
                   if abs(25000.0 / (25000.0 - 24999.0 * native[p][0])
                          - 1.0 / viewer[p][0]) <= 0.02]
    same_albedo = [p for p in depth_match
                   if max(abs(a - b) for a, b in zip(native[p][1], viewer[p][1])) <= 2]

    def warm(rgb):
        r, g, b = rgb
        return r > g and r - b >= 0.1 * max(rgb)

    def summarize(points):
        original = native_stages["hdr"]
        rendered = viewer_stages["hdr"]
        median = lambda src: ([statistics.median(src[p][i] for p in points)
                               for i in range(3)] if points else None)
        resolved = [viewer_stages["viewer_resolve"][p] for p in points]
        filtered = [sample for sample in resolved if sample["path"] != "fallback"]
        return {"samples": len(points),
                "warm_native": sum(warm(original[p]) for p in points),
                "median_native_rgb": median(original),
                "warm_viewer": sum(warm(rendered[p]) for p in points),
                "median_viewer_rgb": median(rendered),
                "viewer_resolve": {"paths": dict(Counter(p["path"] for p in resolved)),
                                   "diffuse_rgb_median": [
                                       statistics.median(p["half_diffuse"][i] for p in filtered)
                                       for i in range(3)] if filtered else None,
                                   "fog_rgb_median": [
                                       statistics.median(p["half_fog"][i] for p in filtered)
                                       for i in range(3)] if filtered else None,
                                   "shadow_red_median": statistics.median(
                                       p["shadow_red"] for p in filtered) if filtered else None},
                "nearest_half_texel": {
                    side: {"diffuse_rgb_median": median(stages["diffuse"]),
                           "fog_rgb_median": median(stages["fog"]),
                           "shadow_red_median": statistics.median(stages["shadow_red"][p]
                                                                 for p in points) if points else None}
                    for side, stages in (("native", native_stages), ("viewer", viewer_stages))}}

    return {"depth_within_2cm": summarize(depth_match),
            "depth_and_albedo_within_2_codes": summarize(same_albedo)}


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
    z_errors = {p: abs(native_metres(native[p][0]) - viewer_metres(viewer[p][0]))
                for p in joint}
    matched_depth = [p for p in joint if z_errors[p] <= 0.02]
    rgb_errors = [abs(a - b) for p in joint for a, b in zip(native[p][1], viewer[p][1])]
    depth_matched_rgb_errors = [abs(a - b) for p in matched_depth
                                for a, b in zip(native[p][1], viewer[p][1])]
    return {
        "foreground_native_pixels": len(native), "foreground_viewer_pixels": len(viewer),
        "foreground_overlap_pixels": len(joint),
        "foreground_16px_cell_count_mae": cell_error(native, viewer),
        "foreground_depth_mae_m_on_overlap": statistics.mean(z_errors.values()),
        "foreground_coverage_iou": len(joint) / len(native.keys() | viewer.keys()),
        "foreground_overlap_depth_within_2cm": len(matched_depth),
        "foreground_albedo_mae_srgb8_on_overlap": statistics.mean(rgb_errors),
        "foreground_albedo_mae_srgb8_depth_within_2cm": (
            statistics.mean(depth_matched_rgb_errors) if depth_matched_rgb_errors else None),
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

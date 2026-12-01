"""Compare captured DrawCross height texels against baked terrain by source LOD.

Run via qrenderdoc --python. BOTW_FOG_OUT is the result directory.
BOTW_SUMMARY_SCENES is a JSON list of {name, capture, event, assets} records.
Omit event to locate the first DrawCross consumer automatically.
BOTW_ZSTD_DLL points to a local libzstd shared library matching RenderDoc.
BOTW_SUMMARY_DEBUG_WRITERS=1 traces the two R16 height samples in live pixel shaders.
BOTW_SUMMARY_HASH_ATLAS=1 fingerprints the height texture subresources bound per draw.
BOTW_SUMMARY_EXPORT_HEIGHT=1 writes raw 160x160 little-endian B codes locally.
BOTW_SUMMARY_EXPORT_RGBA16=1 writes the original RGBA16 texels locally.
BOTW_SUMMARY_RASTER_BOUNDS=1 checks the submitted writer instances.
BOTW_SUMMARY_EXPORT_ATLAS=1 writes resident height atlas mips 1 and 2 locally.
BOTW_SUMMARY_ATLAS_MIPS overrides the exported mips as comma-separated integers.
BOTW_SUMMARY_EXPORT_LIFETIME=1 exports only writer bounds and readbacks.
Use frame numbers as scene names for the consecutive-frame comparison.
"""

import ctypes
import hashlib
import json
import math
import os
import statistics
import struct
import sys
import traceback
from collections import defaultdict
from pathlib import Path

import renderdoc as rd

OUT = Path(os.environ["BOTW_FOG_OUT"])
WORLD_SIZE, MAX_LOD, SIDE = 16000, 8, 256
HEIGHT_PER_CODE = 800.0 / 65535
PATCH_METRES = 64
MODELS = {
    "255": (255, 0, 0),
    "255_half_x": (255, 0.5, 0),
    "255_minus_half_x": (255, -0.5, 0),
    "255_half_z": (255, 0, 0.5),
    "255_half_xz": (255, 0.5, 0.5),
    "256": (256, 0, 0),
    "256_texel_centres": (256, -0.5, -0.5),
}


def morton(x, z):
    return sum(((x >> i) & 1) << (2 * i) | ((z >> i) & 1) << (2 * i + 1)
               for i in range(MAX_LOD))


class Terrain:
    def __init__(self, assets, decompress):
        self.folder = Path(assets) / "terrain" / "tiles"
        self.decompress = decompress
        self.cache = {}

    def covering(self, x, z, max_lod=MAX_LOD):
        for lod in range(max_lod, -1, -1):
            size = WORLD_SIZE / (1 << lod)
            gx, gz = [math.floor((axis + WORLD_SIZE / 2) / size) for axis in (x, z)]
            key = (lod, gx, gz)
            if key not in self.cache:
                path = self.folder / "5{}{:08X}.tile".format(lod, morton(gx, gz))
                self.cache[key] = self.read(path) if path.is_file() else None
            data = self.cache[key]
            if data is not None:
                return lod, ((x + WORLD_SIZE / 2) / size - gx,
                             (z + WORLD_SIZE / 2) / size - gz), data
        return None

    def read(self, path):
        compressed = path.read_bytes()
        buffer = ctypes.create_string_buffer(1024 * 1024)
        size = self.decompress(buffer, len(buffer), compressed, len(compressed))
        assert 20 + 2 * SIDE * SIDE <= size <= len(buffer), path
        data = buffer.raw
        assert data[:4] == b"HTIL" and data[12:16] == b"HGHT", path
        return struct.unpack_from("<{}H".format(SIDE * SIDE), data, 20)


def height(data, uv, model):
    scale, dx, dz = model
    u, v = uv[0] * scale + dx, uv[1] * scale + dz
    x, z = math.floor(u), math.floor(v)
    fx, fz = u - x, v - z
    i = z * SIDE + x
    a, b = data[i], data[i + 1]
    c, d = data[i + SIDE], data[i + SIDE + 1]
    return ((a + (b - a) * fx) * (1 - fz) + (c + (d - c) * fx) * fz) * HEIGHT_PER_CODE


def inspect_writers(replay, updates, label):
    textures = {texture.resourceId: texture for texture in replay.GetTextures()}
    audit_bounds = (os.environ.get("BOTW_SUMMARY_RASTER_BOUNDS") == "1"
                    or os.environ.get("BOTW_SUMMARY_DEBUG_WRITERS") == "1")
    actions = {}
    if audit_bounds:
        actions = {action.eventId: action for action in all_draws(replay.GetRootActions())}
    writers = []
    atlases = {}
    for update in updates:
        event = update["event"]
        if update["usage"] != "ResourceUsage.ColorTarget":
            continue
        replay.SetFrameEvent(event, True)
        pipe = replay.GetPipelineState()
        view = pipe.GetViewport(0)
        scissor = pipe.GetScissor(0)
        stages = {}
        height_image = None
        for stage in (rd.ShaderStage.Vertex, rd.ShaderStage.Pixel):
            refl = pipe.GetShaderReflection(stage)
            if refl is None:
                continue
            stage_name = str(stage).split(".")[-1]
            if os.environ.get("BOTW_SUMMARY_EXPORT_WRITERS") == "1":
                path = OUT / "{}-{}-{}.spv".format(label, event, stage_name)
                path.write_bytes(bytes(refl.rawBytes))
            uniforms, inputs = [], []
            for binding in pipe.GetConstantBlocks(stage):
                descriptor = binding.descriptor
                block = refl.constantBlocks[binding.access.index].name
                limit = 96 if stage == rd.ShaderStage.Vertex else 256
                size = min(limit, descriptor.byteSize) // 16 * 16
                raw = replay.GetBufferData(descriptor.resource, descriptor.byteOffset, size)
                uniforms.append([block, list(struct.iter_unpack("<4f", raw))])
            for binding in pipe.GetReadOnlyResources(stage):
                texture = textures.get(binding.descriptor.resource)
                if texture:
                    name = refl.readOnlyResources[binding.access.index].name
                    inputs.append([name, texture.width, texture.height, texture.format.Name(),
                                   texture.arraysize, texture.mips])
                    if stage == rd.ShaderStage.Pixel and name == "textureUnitPS1":
                        height_image = binding.descriptor.resource
                        atlases[height_image] = texture
                        access = binding.access
                        descriptor_range = rd.DescriptorRange()
                        descriptor_range.offset = access.byteOffset
                        descriptor_range.count = 1
                        descriptor_range.descriptorSize = access.byteSize
                        sampler, = replay.GetSamplerDescriptors(access.descriptorStore,
                                                                 [descriptor_range])
                        stages["height_sampler"] = {
                            "address": [str(sampler.addressU), str(sampler.addressV)],
                            "filter": [str(sampler.filter.minify), str(sampler.filter.magnify),
                                       str(sampler.filter.mip)],
                        }
            stages[stage_name] = {"inputs": inputs, "uniform_prefix": uniforms}
        if height_image is not None and os.environ.get("BOTW_SUMMARY_HASH_ATLAS") == "1":
            u = stages["Pixel"]["uniform_prefix"][0][1]
            sources = {(round(u[i][0]), round(u[i][1])) for i in (1, 5)}
            stages["height_subresources"] = {}
            for layer, mip in sorted(sources):
                data = replay.GetTextureData(height_image, rd.Subresource(mip, layer, 0))
                stages["height_subresources"]["{}:{}".format(layer, mip)] = (
                    hashlib.sha256(bytes(data)).hexdigest())
        writer = {"event": event,
                  "viewport": [view.x, view.y, view.width, view.height],
                  "scissor": [scissor.x, scissor.y, scissor.width, scissor.height],
                  "stages": stages}
        if audit_bounds:
            writer["instance_bounds"] = [
                projected_writer_bounds(replay, writer["viewport"], instance)
                for instance in range(actions[event].numInstances)]
        writers.append(writer)
    return writers, list(atlases.values())


def all_draws(actions):
    for action in actions:
        if action.flags & rd.ActionFlags.Drawcall:
            yield action
        yield from all_draws(action.children)


def trace_height_samples(replay, event, x, y):
    replay.SetFrameEvent(event, True)
    pipe = replay.GetPipelineState()
    refl = pipe.GetShaderReflection(rd.ShaderStage.Pixel)
    words = [word for word, in struct.iter_unpack("<I", refl.rawBytes)]
    samples = {}
    offset = 5
    while offset < len(words):
        length, op = divmod(words[offset], 65536)
        assert length
        if op == 88 and length == 7 and words[offset + 5] == 2:
            result, uv, lod = [words[offset + i] for i in (2, 4, 6)]
            samples["_{}".format(result)] = ("_{}".format(uv), "_{}".format(lod))
        offset += length
    assert len(samples) == 2, (event, samples)
    options = rd.DebugPixelInputs()
    trace = replay.DebugPixel(x, y, options)
    try:
        assert trace.debugger, (event, x, y)
        collected, values = [], {}
        while True:
            states = replay.ContinueDebug(trace.debugger)
            if not states:
                break
            for state in states:
                for change in state.changes:
                    variable = change.after
                    if variable.name:
                        values[variable.name] = list(variable.value.f32v)[:variable.columns]
                    if variable.name in samples:
                        uv, lod = samples[variable.name]
                        collected.append({"uv_layer": values[uv], "lod": values[lod][0],
                                          "sample_r_unorm": values[variable.name][0]})
        assert collected, (event, x, y)
        interpolated = trace.inputs[0]
        return list(interpolated.value.f32v)[:2], collected
    finally:
        replay.FreeTrace(trace)


def debug_writers(replay, resource, writers):
    def image(event):
        replay.SetFrameEvent(event, True)
        return bytes(replay.GetTextureData(resource, rd.Subresource(0, 0, 0)))

    probes = []
    for writer in writers:
        event = writer["event"]
        before, after = image(event - 1), image(event)
        changed = [i for i in range(160 * 160)
                   if before[i * 8 + 4:i * 8 + 6] != after[i * 8 + 4:i * 8 + 6]]
        for x, y in writer_probe_points(writer["instance_bounds"]):
            i = y * 160 + x
            height_code, = struct.unpack_from("<H", after, i * 8 + 4)
            sem0, samples = trace_height_samples(replay, event, x, y)
            u = writer["stages"]["Pixel"]["uniform_prefix"][0][1]
            local = uv_transform(sem0, u[0])
            weight = max(0, min(1, max(abs(a - 0.5) for a in local) * u[4][2] + u[4][3]))
            expected = [(uv_transform(local, u[2]), round(u[1][0]), u[1][1])]
            if weight > 0.01:
                parent_local = uv_transform(local, u[3])
                expected.append((uv_transform(parent_local, u[6]), round(u[5][0]), u[5][1]))
            assert len(samples) == len(expected), (event, (x, y), samples, expected)
            for sample, (uv, layer, lod) in zip(samples, expected):
                actual = sample["uv_layer"]
                assert max(abs(a - b) for a, b in zip(uv, actual)) < 2e-5
                assert (actual[2], sample["lod"]) == (layer, lod)
            a, b = samples[0]["sample_r_unorm"], samples[-1]["sample_r_unorm"]
            prediction = (a + (b - a) * weight) * 65535
            probes.append({"event": event, "height_pixels_changed": len(changed),
                           "at_summary_xy": [x, y], "summary_writer_input_xy": sem0,
                           "primary_tile_local": local, "samples": samples,
                           "secondary_weight": weight,
                           "output_height_code": height_code,
                           "predicted_height_code": prediction,
                           "height_error_codes": prediction - height_code})
    return probes


def uv_transform(point, control):
    return [p * scale + shift for p, scale, shift in zip(point, control[:2], control[2:])]


def writer_probe_points(instance_bounds):
    points = set()
    for bounds in instance_bounds:
        if bounds is None:
            continue
        left, top, right, bottom = bounds
        points.update({((left + right) // 2, (top + bottom) // 2),
                       (left, top), (left, bottom), (right, top), (right, bottom)})
    return sorted(points)


def projected_writer_bounds(replay, viewport, instance):
    mesh = replay.GetPostVSData(instance, 0, rd.MeshDataStage.VSOut)
    if not mesh.numIndices:
        return None
    if mesh.indexByteStride:
        fmt = {2: "<H", 4: "<I"}[mesh.indexByteStride]
        raw = replay.GetBufferData(mesh.indexResourceId, mesh.indexByteOffset,
                                   mesh.numIndices * mesh.indexByteStride)
        count = max(index for index, in struct.iter_unpack(fmt, raw)) + 1
    else:
        count = mesh.numIndices
    raw = replay.GetBufferData(mesh.vertexResourceId, mesh.vertexByteOffset,
                               count * mesh.vertexByteStride)
    x0, y0, w, h = viewport
    positions = []
    for i in range(count):
        x, y, _, z = struct.unpack_from("<4f", raw, i * mesh.vertexByteStride)
        if z:
            positions.append((x0 + (x / z + 1) * 0.5 * w, y0 + (y / z + 1) * 0.5 * h))
    if not positions:
        return None
    left, top = [max(0, math.ceil(min(axis) - 0.5)) for axis in zip(*positions)]
    right, bottom = [min(159, math.ceil(max(axis) - 0.5) - 1) for axis in zip(*positions)]
    if right < left or bottom < top:
        return None
    return [left, top, right, bottom]


def capture_inputs(scene):
    file = rd.OpenCaptureFile()
    replay = None
    try:
        assert file.OpenFile(scene["capture"], "", None) == rd.ResultCode.Succeeded
        status, replay = file.OpenCapture(rd.ReplayOptions(), None)
        assert status == rd.ResultCode.Succeeded, status
        event = scene.get("event") or find_draw_cross(replay)
        replay.SetFrameEvent(event, True)
        pipe = replay.GetPipelineState()
        stage = rd.ShaderStage.Vertex
        reflection = pipe.GetShaderReflection(stage)
        binding, = (b.descriptor for b in pipe.GetReadOnlyResources(stage)
                    if reflection.readOnlyResources[b.access.index].name == "textureUnitVS1")
        tex = next(t for t in replay.GetTextures() if t.resourceId == binding.resource)
        assert (tex.width, tex.height, tex.format.Name()) == (160, 160, "R16G16B16A16_UNORM")
        block = pipe.GetConstantBlocks(stage)[0].descriptor
        data = replay.GetBufferData(block.resource, block.byteOffset, 7 * 16)
        rows = list(struct.iter_unpack("<4f", data))
        surface = bytes(replay.GetTextureData(tex.resourceId, rd.Subresource(0, 0, 0)))
        usage = replay.GetUsage(tex.resourceId)
        updates = [{"event": update.eventId, "usage": str(update.usage)}
                   for update in usage if update.eventId < event
                   and not str(update.usage).endswith("_Resource")]
        writers, atlases = inspect_writers(replay, updates, scene["name"])
        if os.environ.get("BOTW_SUMMARY_EXPORT_ATLAS") == "1":
            mips = sorted(set(map(int, os.environ.get("BOTW_SUMMARY_ATLAS_MIPS", "1,2").split(","))))
            if not mips or mips[0] < 0:
                raise ValueError("height atlas mip indices must be non-negative")
            replay.SetFrameEvent(event, True)
            for index, atlas in enumerate(atlases):
                assert atlas.format.Name() == "R16_UNORM"
                for mip in mips:
                    if mip >= atlas.mips:
                        continue
                    for layer in range(atlas.arraysize):
                        name = "{}-atlas{}-L{}-M{}.bin".format(
                            scene["name"], index, layer, mip)
                        data = replay.GetTextureData(atlas.resourceId, rd.Subresource(mip, layer, 0))
                        (OUT / name).write_bytes(bytes(data))
        probes = []
        if os.environ.get("BOTW_SUMMARY_DEBUG_WRITERS") == "1":
            probes = debug_writers(replay, tex.resourceId, writers)
        return event, rows[1], rows[2], rows[6], surface, updates, writers, probes
    finally:
        if replay:
            replay.Shutdown()
        file.Shutdown()


def find_draw_cross(replay):
    textures = {texture.resourceId: texture for texture in replay.GetTextures()}
    for resource, texture in textures.items():
        if (texture.width, texture.height, texture.format.Name()) != (
                160, 160, "R16G16B16A16_UNORM"):
            continue
        for usage in replay.GetUsage(resource):
            if str(usage.usage) != "ResourceUsage.VS_Resource":
                continue
            replay.SetFrameEvent(usage.eventId, False)
            pipe = replay.GetPipelineState()
            bindings = pipe.GetReadOnlyResources(rd.ShaderStage.Pixel)
            if len(bindings) != 1:
                continue
            atlas = textures.get(bindings[0].descriptor.resource)
            if atlas and (atlas.width, atlas.height, atlas.format.Name()) == (256, 128, "BC3_SRGB"):
                return usage.eventId
    raise ValueError("No DrawCross consumer found")


def errors_for_scene(scene, decompress):
    event, tile, mapping, eye, surface, updates, writers, probes = capture_inputs(scene)
    if os.environ.get("BOTW_SUMMARY_EXPORT_RGBA16") == "1":
        (OUT / "{}-summary-rgba16.bin".format(scene["name"])).write_bytes(surface)
    height_codes = bytearray(160 * 160 * 2)
    height_codes[0::2] = surface[4::8]
    height_codes[1::2] = surface[5::8]
    if os.environ.get("BOTW_SUMMARY_EXPORT_HEIGHT") == "1":
        (OUT / "{}-height-r16.bin".format(scene["name"])).write_bytes(height_codes)
    scale_x, scale_z, origin_x, origin_z = tile
    sx, sz, ox, oz = mapping
    assert abs(sx / scale_x * 160 - 1) < 1e-5
    assert abs(sz / scale_z * 160 - 1) < 1e-5
    terrain = Terrain(scene["assets"], decompress)
    for probe in probes:
        x, y = probe["at_summary_xy"]
        world = [(pixel + 0.5 - offset * 160) * span / (160 * scale) + origin
                 for pixel, offset, span, scale, origin in
                 ((x, ox, scale_x, sx, origin_x), (y, oz, scale_z, sz, origin_z))]
        # The summary repeats. Choose the copy nearest to the captured eye.
        world = [value + 160 * round((center - value) / 160)
                 for value, center in zip(world, (eye[0], eye[2]))]
        entry = terrain.covering(*world)
        probe["world_texel_center_xz"] = world
        probe["finest_bake_lod"] = entry[0] if entry else None
    for writer in writers:
        samples = [probe for probe in probes if probe["event"] == writer["event"]]
        span = []
        for axis in range(2):
            ordered = sorted(samples, key=lambda p: p["at_summary_xy"][axis])
            if not ordered:
                continue
            first, last = ordered[0], ordered[-1]
            pixels = last["at_summary_xy"][axis] - first["at_summary_xy"][axis]
            relative = last["primary_tile_local"][axis] - first["primary_tile_local"][axis]
            if pixels and relative:
                span.append(abs(pixels / relative))
        if span:
            writer["primary_source_span_m"] = span
            attach_bake_probe(terrain, samples, span)
        secondary = [probe for probe in samples if len(probe["samples"]) > 1]
        secondary_span = sample_world_span(secondary, 1)
        if secondary_span:
            writer["secondary_source_span_m"] = secondary_span
            attach_bake_probe(terrain, secondary, secondary_span, 1)
    errors = defaultdict(lambda: defaultdict(list))
    parent_errors = defaultdict(lambda: defaultdict(list))
    boundary = 0
    half = PATCH_METRES // 2
    for iz in range(math.floor(eye[2]) - half, math.floor(eye[2]) + half):
        for ix in range(math.floor(eye[0]) - half, math.floor(eye[0]) + half):
            x, z = ix + 0.5, iz + 0.5
            u = ((x - origin_x) / scale_x * sx + ox) * 160 - 0.5
            v = ((z - origin_z) / scale_z * sz + oz) * 160 - 0.5
            assert max(abs(u - round(u)), abs(v - round(v))) < 0.002
            i = int(round(v)) % 160 * 160 + int(round(u)) % 160
            original = struct.unpack_from("<H", surface, i * 8 + 4)[0] * HEIGHT_PER_CODE
            if not 0 < original < 800 or abs(original - eye[1]) > 120:
                continue
            entry = terrain.covering(x, z)
            if entry is None:
                continue
            lod, uv, values = entry
            if min(*uv, 1 - uv[0], 1 - uv[1]) * SIDE < 2:
                boundary += 1
                continue
            for name, model in MODELS.items():
                errors[lod][name].append(height(values, uv, model) - original)
            parent = terrain.covering(x, z, lod - 1)
            if parent is not None:
                parent_lod, parent_uv, parent_values = parent
                if min(*parent_uv, 1 - parent_uv[0], 1 - parent_uv[1]) * SIDE >= 2:
                    for name, model in MODELS.items():
                        parent_errors[lod, parent_lod]["finest_" + name].append(
                            height(values, uv, model) - original)
                        parent_errors[lod, parent_lod]["parent_" + name].append(
                            height(parent_values, parent_uv, model) - original)
    assert errors, scene["name"]
    world_phase = [(offset - origin * scale / span) % 1.0
                   for offset, origin, scale, span in
                   ((ox, origin_x, sx, scale_x), (oz, origin_z, sz, scale_z))]
    return {"event": event, "summary_transform": mapping,
            "consumer_tile_xz": tile, "summary_world_uv_phase": world_phase,
            "summary_height_sha256": hashlib.sha256(height_codes).hexdigest(),
            "camera_eye": eye[:3],
            "patch_metres": PATCH_METRES, "excluded_near_bake_boundaries": boundary,
            "non_shader_read_events": updates, "writers": writers,
            "writer_pixel_probes": probes,
            "source_lods": {lod: summarize(models) for lod, models in sorted(errors.items())},
            "parent_control": {"{}:{}".format(*levels): summarize(models)
                               for levels, models in sorted(parent_errors.items())}}


def summarize(models):
    return {name: {"samples": len(values), "signed_bias_m": statistics.mean(values),
                   "mae_m": statistics.mean(map(abs, values))}
            for name, values in models.items()}


def sample_world_span(probes, source_index):
    spans = []
    for axis in range(2):
        ordered = sorted(probes, key=lambda probe: probe["world_texel_center_xz"][axis])
        if len(ordered) < 2:
            continue
        first, last = ordered[0], ordered[-1]
        distance = last["world_texel_center_xz"][axis] - first["world_texel_center_xz"][axis]
        uv_distance = (last["samples"][source_index]["uv_layer"][axis]
                       - first["samples"][source_index]["uv_layer"][axis])
        if distance and uv_distance:
            spans.append(abs(distance / uv_distance))
    return spans


def attach_bake_probe(terrain, probes, span, source_index=0):
    lod = round(math.log2(WORLD_SIZE / statistics.mean(span)))
    for probe in probes:
        tile = terrain.covering(*probe["world_texel_center_xz"], max_lod=lod)
        if tile is None or tile[0] != lod:
            continue
        source = probe["samples"][source_index]
        if source["lod"] != 2.0:
            # The compared bake grid is 256², the size of atlas mip 2.
            continue
        uv = [axis % 1.0 for axis in source["uv_layer"][:2]]
        if min(*uv, 1 - uv[0], 1 - uv[1]) * SIDE < 2:
            continue
        from_bake = height(tile[2], uv, MODELS["256_texel_centres"])
        key = "matched_span_bake" if source_index == 0 else "matched_secondary_span_bake"
        size = WORLD_SIZE / (1 << lod)
        grid = [math.floor((axis + WORLD_SIZE / 2) / size)
                for axis in probe["world_texel_center_xz"]]
        probe[key] = {"lod": lod, "tile": "5{}{:08X}".format(lod, morton(*grid)),
                      "phase_uv": uv, "world_uv": tile[1],
                      "height_error_m": from_bake - 800 * source["sample_r_unorm"]}


def export_lifetime(scenes):
    os.environ["BOTW_SUMMARY_RASTER_BOUNDS"] = "1"
    results = {}
    for scene in scenes:
        frame = str(int(scene["name"]))
        event, tile, mapping, eye, surface, updates, writers, _ = capture_inputs(scene)
        (OUT / f"{frame}-summary.rgba16").write_bytes(surface)
        results[frame] = {
            "event": event, "tile": tile, "mapping": mapping, "eye": eye, "updates": updates,
            "writers": [{"event": writer["event"], "instance_bounds": writer["instance_bounds"]}
                        for writer in writers],
        }
    (OUT / "summary-lifetime-readbacks.json").write_text(json.dumps(results, indent=2))


def main():
    with (OUT / "grass-summary-origins.log").open("w", buffering=1) as log:
        try:
            scenes = json.loads(os.environ["BOTW_SUMMARY_SCENES"])
            if os.environ.get("BOTW_SUMMARY_EXPORT_LIFETIME") == "1":
                export_lifetime(scenes)
                return 0
            zstd = ctypes.CDLL(os.environ["BOTW_ZSTD_DLL"]).ZSTD_decompress
            zstd.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_char_p, ctypes.c_size_t]
            zstd.restype = ctypes.c_size_t
            results = {}
            for scene in scenes:
                results[scene["name"]] = errors_for_scene(scene, zstd)
                print(scene["name"], results[scene["name"]], file=log)
            (OUT / "grass-summary-origins.json").write_text(json.dumps(results, indent=2))
        except Exception:
            traceback.print_exc(file=log)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

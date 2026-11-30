"""Read both Diffuse layers across the selected Tarrey additive draw."""
import json
import math
import os
import re
import struct
import subprocess
import traceback
from pathlib import Path

import renderdoc as rd


def component(bits, mantissa):
    exponent, fraction = divmod(bits, 1 << mantissa)
    return (bool(exponent) + fraction / (1 << mantissa)) * 2.0 ** (max(exponent, 1) - 15)


def rgb(value):
    return (component(value & 2047, 6), component((value >> 11) & 2047, 6),
            component(value >> 22, 5))


def compare(before, after, width, height, material=None):
    changed = []
    negative = 0
    for index, ((left,), (right,)) in enumerate(zip(struct.iter_unpack("<I", before),
                                                    struct.iter_unpack("<I", after))):
        if left == right:
            continue
        x, y = index % width, index // width
        if y >= height:
            break
        if material is not None and material[2 * index] != 4:
            continue
        a, b = rgb(left), rgb(right)
        delta = tuple(v - u for u, v in zip(a, b))
        negative += min(delta) < 0
        changed.append((x, y, delta))
    result = {"changed_active_texels": len(changed), "negative_delta_texels": negative}
    if changed:
        result["bounds_xyxy"] = [axis(row[i] for row in changed)
                                  for axis in (min, max) for i in (0, 1)]
        result["peak_xy_and_rgb_delta"] = max(changed, key=lambda row: max(row[2]))
        result["max_abs_rgb_delta"] = max(abs(value) for row in changed for value in row[2])
    return result


def snapshot(replay, event, resource, layers):
    replay.SetFrameEvent(event, True)
    return [bytes(replay.GetTextureData(resource, rd.Subresource(0, layer, 0))) for layer in layers]


def indexed_actions(replay):
    stack = list(replay.GetRootActions())
    actions = {}
    while stack:
        action = stack.pop()
        actions[action.eventId] = action
        stack.extend(action.children)
    return actions


def locate_light_targets(replay):
    """Find the half-resolution packed array by attachments and blend state."""
    targets = {}
    packed = {tex.resourceId for tex in replay.GetTextures()
              if tex.width == 640 and tex.height >= 360 and tex.arraysize >= 2
              and tex.format.Name() == "R11G11B10_FLOAT"}
    for event, action in indexed_actions(replay).items():
        if not (action.flags & rd.ActionFlags.Drawcall) or action.numIndices not in (864, 1056):
            continue
        if not action.outputs or action.outputs[0] not in packed:
            continue
        replay.SetFrameEvent(event, True)
        pipe = replay.GetPipelineState()
        attachments = pipe.GetOutputTargets()[:2]
        if len(attachments) != 2:
            continue
        first, second = attachments
        if first.resource != second.resource or (first.firstSlice, second.firstSlice) != (0, 1):
            continue
        blends = pipe.GetColorBlends()[:2]
        if all(blend.enabled and blend.colorBlend.source == blend.colorBlend.destination
               == rd.BlendMultiplier.One and blend.colorBlend.operation == rd.BlendOperation.Add
               for blend in blends):
            targets[first.resource] = (event, pipe.GetShader(rd.ShaderStage.Pixel))
    assert len(targets) == 1, [(str(key), val[0]) for key, val in targets.items()]
    return next(iter(targets))


def inventory(replay, resource, layers):
    """Measure original writes and identify the views bound by downstream readers."""
    stage = rd.ShaderStage.Pixel
    names = {item.resourceId: item.name for item in replay.GetResources()}
    actions = indexed_actions(replay)
    writes = []
    previous_event = None
    usages = sorted({(usage.eventId, usage.usage) for usage in replay.GetUsage(resource)},
                    key=lambda usage: usage[0])
    for event, use in usages:
        if use in (rd.ResourceUsage.ColorTarget, rd.ResourceUsage.Clear):
            replay.SetFrameEvent(event, True)
            pipe = replay.GetPipelineState()
            targets = pipe.GetOutputTargets()[:2]
            both_bound = len(targets) == 2 and all(
                target.resource == resource and target.firstSlice == layer
                for target, layer in zip(targets, layers)
            )
            if both_bound and previous_event is not None and use == rd.ResourceUsage.ColorTarget:
                action = actions[event]
                vs = pipe.GetShader(rd.ShaderStage.Vertex)
                ps = pipe.GetShader(stage)
                blend = [[str(slot.colorBlend.source), str(slot.colorBlend.operation),
                          str(slot.colorBlend.destination)] if slot.enabled else None
                         for slot in pipe.GetColorBlends()[:2]]
                before = snapshot(replay, previous_event, resource, layers)
                after = snapshot(replay, event, resource, layers)
                writes.append({
                    "event": event, "before": previous_event, "index_count": action.numIndices,
                    "vs": str(vs), "vs_name": names.get(vs),
                    "ps": str(ps), "ps_name": names.get(ps), "blend": blend,
                    "layers": [compare(a, b, 640, 360) for a, b in zip(before, after)],
                })
            previous_event = event
    assert writes
    readers = {}
    copies = []
    # Cemu may copy the color image into a separate shader-readable image.
    # A copy only establishes whole-array provenance here. Record the
    # consumer view; do not infer which array index a shader samples.
    pending = [(resource, writes[-1]["event"])]
    seen = set()
    while pending:
        current, start_event = pending.pop()
        if (current, start_event) in seen:
            continue
        seen.add((current, start_event))
        uses = sorted({(entry.eventId, entry.usage) for entry in replay.GetUsage(current)},
                      key=lambda entry: entry[0])
        for event, use in uses:
            if event <= start_event:
                continue
            action = actions.get(event)
            if (action is not None and action.copySource == current
                    and action.copyDestination != current
                    and action.copyDestination != rd.ResourceId.Null()):
                pending.append((action.copyDestination, event))
                copies.append({"event": event, "from": str(current),
                               "to": str(action.copyDestination), "usage": str(use)})
            if use != rd.ResourceUsage.PS_Resource:
                continue
            replay.SetFrameEvent(event, True)
            pipe = replay.GetPipelineState()
            shader = pipe.GetShader(stage)
            reflection = pipe.GetShaderReflection(stage)
            if reflection is None:
                continue
            for binding in pipe.GetReadOnlyResources(stage):
                desc = binding.descriptor
                if desc.resource != current:
                    continue
                slot = reflection.readOnlyResources[binding.access.index].name
                key = (current, shader, slot, desc.firstSlice, desc.numSlices)
                row = readers.setdefault(key, {
                    "image": str(current), "ps": str(shader), "ps_name": names.get(shader), "slot": slot,
                    "first_slice": desc.firstSlice, "slice_count": desc.numSlices, "events": [],
                })
                if event not in row["events"]:
                    row["events"].append(event)
    return {"two_layer_draws": writes, "copies_after_last_write": copies,
            "pixel_shader_readers": list(readers.values())}


def frame_inventory(replay, frame):
    diffuse = locate_light_targets(replay)
    result = inventory(replay, diffuse, (0, 1))
    # The offset mapping comes from this Cemu translation of variant 102.
    # Do not decode other shaders against its remapped block.
    variant = [row for row in result["two_layer_draws"]
               if row["ps_name"] == "shader_ab0a485b9ae1bb1e_00000000000ff259"]
    if variant:
        replay.SetFrameEvent(variant[0]["event"], True)
        shader = replay.GetPipelineState().GetShader(rd.ShaderStage.Pixel)
        result["variant_102_light_records"] = light_uniforms(
            replay, (row["event"] for row in variant), shader)
    result["frame"] = frame
    return result


def small_sampler_stats(replay, descriptor, texture):
    fmt = texture.format.Name()
    if (texture.width, texture.height, fmt) not in ((3, 3, "R8_UNORM"), (64, 64, "R16_FLOAT")):
        return None
    slices = []
    for index in range(descriptor.firstSlice, min(texture.arraysize, descriptor.firstSlice + descriptor.numSlices)):
        raw = bytes(replay.GetTextureData(texture.resourceId, rd.Subresource(descriptor.firstMip, index, 0)))
        values = list(raw) if fmt == "R8_UNORM" else [value for value, in struct.iter_unpack("<e", raw)]
        assert len(values) == texture.width * texture.height and all(math.isfinite(v) for v in values)
        center = texture.height // 2 * texture.width + texture.width // 2
        slices.append({"slice": index, "min": min(values), "max": max(values),
                       "unique": len(set(values)), "corner": values[0], "center": values[center]})
    return slices


def light_uniforms(replay, events, shader):
    rows = []
    stage = rd.ShaderStage.Pixel
    for event in events:
        replay.SetFrameEvent(event, True)
        pipe = replay.GetPipelineState()
        if pipe.GetShader(stage) != shader:
            continue
        ref = pipe.GetShaderReflection(stage)
        index = next(i for i, block in enumerate(ref.constantBlocks) if block.byteSize >= 13 * 16)
        binding = pipe.GetConstantBlock(stage, index, 0).descriptor
        assert binding.byteSize >= 13 * 16
        data = bytes(replay.GetBufferData(binding.resource, binding.byteOffset, 13 * 16))
        vectors = list(struct.iter_unpack("<4f", data))
        position_view = vectors[3][:3]
        # Native bank 1 entries 7–9 are cContext_VMtxInv's affine rows.
        position_world = [sum(x * y for x, y in zip(vectors[i], (*position_view, 1.0)))
                          for i in (4, 6, 7)]
        lower, upper = vectors[11][:3], vectors[12][:3]
        rows.append({
            "event": event, "remapped_rgb_5": vectors[5][:3],
            "light_position_view": position_view,
            "light_position_world": position_world,
            "aabb_world": [lower, upper],
            "position_inside_aabb": all(lo <= p <= hi for lo, p, hi in zip(lower, position_world, upper)),
            "all_remapped_words": [list(v) for v in struct.iter_unpack("<4I", data)],
        })
    return rows


def export_fixture(replay, out, inputs, record, frame):
    """Save the measured inputs locally for the independent shader harness."""
    slots = {
        "textureUnitPS2": ("ray_check_cube_r8.bin", (3, 3, 6), "R8_UNORM", 1),
        "textureUnitPS3": ("sphere_light_r16f.bin", (64, 64, 1), "R16_FLOAT", 2),
    }
    out.mkdir(parents=True, exist_ok=True)
    textures = {}
    for key, (name, shape, format_name, bytes_per_sample) in slots.items():
        descriptor, texture = inputs[key]
        assert (texture.width, texture.height, descriptor.numSlices) == shape
        assert texture.format.Name() == format_name
        subresources = [
            bytes(replay.GetTextureData(texture.resourceId, rd.Subresource(
                descriptor.firstMip, descriptor.firstSlice + face, 0)))
            for face in range(shape[2])
        ]
        assert all(len(data) == shape[0] * shape[1] * bytes_per_sample
                   for data in subresources)
        (out / name).write_bytes(b"".join(subresources))
        textures[key] = {"file": name, "extent": shape, "format": format_name}
    samplers = []
    for item in replay.GetDescriptorAccess():
        if (item.stage != rd.ShaderStage.Pixel or item.type != rd.DescriptorType.ImageSampler
                or item.index not in (2, 3)):
            continue
        desc_range = rd.DescriptorRange()
        desc_range.offset = item.byteOffset
        desc_range.descriptorSize = item.byteSize
        desc_range.count = 1
        state, = replay.GetSamplerDescriptors(item.descriptorStore, [desc_range])
        samplers.append({
            "index": item.index,
            "filter": [str(state.filter.minify), str(state.filter.magnify), str(state.filter.mip)],
            "address": [str(state.addressU), str(state.addressV), str(state.addressW)],
        })
    assert {sampler["index"] for sampler in samplers} == {2, 3}
    vectors = [struct.unpack("<4f", struct.pack("<4I", *row))
               for row in record["all_remapped_words"]]
    export = {
        "native_frame": frame, "native_draw": record["event"],
        "point_light": {str(native): vectors[remapped]
                        for native, remapped in ((0, 9), (1, 11), (2, 12), (3, 5), (5, 3), (6, 0))},
        "context": {str(native): vectors[remapped]
                    for native, remapped in ((7, 4), (8, 6), (9, 7), (10, 8), (11, 10))},
        "textures": textures,
        "samplers": samplers,
    }
    (out / "lightprepass-fixture.json").write_text(json.dumps(export, indent=2), encoding="utf-8")


# Before, selected, sample coordinate and neighboring draws of the same family.
DRAW_CASES = {
    4188: (12704, 12706, (429, 223), range(12702, 12711, 2)),
    12902: (11038, 11040, (430, 223), range(11036, 11045, 2)),
}

def draw_case(frame):
    event = os.environ.get("BOTW_LIGHTPREPASS_DRAW_EVENT")
    if (frame, event) == (12902, "11050"):
        return 11048, 11050, (393, 214), (11050,)
    if event is not None and event != str(DRAW_CASES[frame][1]):
        raise ValueError("Unregistered light draw for this frame")
    return DRAW_CASES[frame]


def report(replay, out, frame):
    previous, event, probe, neighbors = draw_case(frame)
    replay.SetFrameEvent(event, True)
    pipe = replay.GetPipelineState()
    color = pipe.GetOutputTargets()
    assert color[0].resource == color[1].resource
    layers = [color[i].firstSlice for i in (0, 1)]
    assert layers == [0, 1]
    textures = {t.resourceId: t for t in replay.GetTextures()}
    tex = textures[color[0].resource]
    assert tex.width == 640 and tex.height >= 360 and tex.format.Name() == "R11G11B10_FLOAT"
    blends = pipe.GetColorBlends()
    blend_rgb = [[str(blends[i].colorBlend.source), str(blends[i].colorBlend.operation),
                  str(blends[i].colorBlend.destination)] for i in (0, 1)]
    assert all(blends[i].enabled for i in (0, 1))
    stage = rd.ShaderStage.Pixel
    ref = pipe.GetShaderReflection(stage)
    bindings = []
    fixture_inputs = {}
    small_samplers = {}
    for item in pipe.GetReadOnlyResources(stage):
        image = textures.get(item.descriptor.resource)
        if image:
            name = ref.readOnlyResources[item.access.index].name
            fixture_inputs[name] = item.descriptor, image
            bindings.append([name, image.width, image.height, image.arraysize, image.format.Name()])
            stats = small_sampler_stats(replay, item.descriptor, image)
            if stats is not None:
                small_samplers[name] = stats
    shader = pipe.GetShader(stage)
    resource_names = {item.resourceId: item.name for item in replay.GetResources()}
    shader_name = resource_names.get(shader)
    vertex_shader_name = resource_names.get(pipe.GetShader(rd.ShaderStage.Vertex))
    assert shader_name == "shader_ab0a485b9ae1bb1e_00000000000ff259", shader_name
    shader_bytes = bytes(ref.rawBytes)
    if shader_bytes:
        (out / f"lightprepass-e{event}-local.spv").write_bytes(shader_bytes)

    before = snapshot(replay, previous, tex.resourceId, layers)
    after = snapshot(replay, event, tex.resourceId, layers)
    offset = (probe[1] * tex.width + probe[0]) * 4
    stats = {str(i): {**compare(a, b, tex.width, 360),
                      "probe_xy": probe,
                      "probe_rgb_before_after": [rgb(struct.unpack_from("<I", data, offset)[0])
                                                 for data in (a, b)]}
             for i, (a, b) in enumerate(zip(before, after))}
    output = {"frame": frame, "events": [previous, event], "blend_rgb": blend_rgb,
              "pixel_shader": str(shader), "pixel_shader_name": shader_name,
              "vertex_shader_name": vertex_shader_name,
              "pixel_shader_inputs": bindings, "layers": stats}
    output["small_samplers"] = small_samplers
    output["same_shader_uniforms"] = light_uniforms(replay, neighbors, shader)
    record = next(row for row in output["same_shader_uniforms"] if row["event"] == event)
    fixture_directory = os.environ.get("BOTW_LIGHTPREPASS_FIXTURE_OUT")
    if fixture_directory:
        # The replay must be at the only draw whose resources we intend to export.
        replay.SetFrameEvent(event, True)
        export_fixture(replay, Path(fixture_directory), fixture_inputs, record, frame)
    if frame != 4188 and any(os.environ.get(flag) == "1" for flag in (
            "BOTW_LIGHTPREPASS_AB", "BOTW_LIGHTPREPASS_SAMPLER_AB", "BOTW_LIGHTPREPASS_SECONDARY_AB")):
        raise ValueError("Shader substitution controls are registered for frame 4188.")
    if os.environ.get("BOTW_LIGHTPREPASS_AB") == "1":
        output["shader_variant_ab"] = variant_ab(replay, shader, tex.resourceId, layers)
    if os.environ.get("BOTW_LIGHTPREPASS_SAMPLER_AB") == "1":
        output["sampler_ab"] = sampler_ab(
            replay, shader, shader_bytes, tex.resourceId, layers, record)
    if os.environ.get("BOTW_LIGHTPREPASS_INVENTORY") == "1":
        output["inventory"] = inventory(replay, tex.resourceId, layers)
    if os.environ.get("BOTW_LIGHTPREPASS_SECONDARY_AB") == "1":
        for event in (12902, 12907, 12911):
            replay.SetFrameEvent(event, True)
            reflection = replay.GetPipelineState().GetShaderReflection(stage)
            (out / f"lightprepass-field-compose-{event}-local.spv").write_bytes(bytes(reflection.rawBytes))
        output["secondary_consumer_ab"] = secondary_consumer_ab(
            replay, shader, shader_bytes, tex.resourceId, layers, record, "passPixelColor1")
    return output


def secondary_consumer_ab(replay, original, shader_bytes, diffuse, layers, record, output_name):
    hdr_event = 12911
    stage = rd.ShaderStage.Pixel
    source = subprocess.check_output(
        [os.environ.get("BOTW_SPIRV_CROSS", "spirv-cross"), "-", "--vulkan-semantics"],
        input=shader_bytes).decode("utf-8")
    block = re.search(r"(_\d+)\.uf_remappedPS\[8\]\.x", source)[1]
    position = ", ".join(str(word) + "u" for word in record["all_remapped_words"][3][:3])
    guard = f"all(equal(uvec3({block}.uf_remappedPS[3].xyz), uvec3({position})))"
    source, count = re.subn(
        rf"(\b{output_name}\s*=\s*)([^;]+)(;)",
        rf"\g<1>{guard} ? vec4(0.0) : (\g<2>)\g<3>", source)
    assert count == 1, count
    replay.SetFrameEvent(hdr_event, True)
    hdr = replay.GetPipelineState().GetOutputTargets()[0].resource
    replay.SetFrameEvent(6008, True)
    rt0 = replay.GetPipelineState().GetOutputTargets()[0].resource
    material, = snapshot(replay, 10326, rt0, [0])
    assert len(material) == 1280 * 720 * 2
    prefix = snapshot(replay, 12704, diffuse, layers)
    post = snapshot(replay, 12706, diffuse, layers)
    composed, = snapshot(replay, hdr_event, hdr, [0])
    replacement, errors = replay.BuildTargetShader(
        "main", rd.ShaderEncoding.GLSL, source.encode("utf-8"), rd.ShaderCompileFlags(), stage)
    assert replacement != rd.ResourceId.Null(), errors
    replay.ReplaceResource(original, replacement)
    try:
        zero_prefix = snapshot(replay, 12704, diffuse, layers)
        zero_post = snapshot(replay, 12706, diffuse, layers)
        zero_hdr, = snapshot(replay, hdr_event, hdr, [0])
    finally:
        replay.RemoveReplacement(original)
        replay.FreeTargetResource(replacement)
    restored, = snapshot(replay, hdr_event, hdr, [0])
    active_size = 640 * 360 * 4
    same = lambda a, b: a[:active_size] == b[:active_size]
    control = {
        "preceding_both_layers_unchanged": all(same(a, b) for a, b in zip(prefix, zero_prefix)),
        "primary_unchanged_at_draw": same(post[0], zero_post[0]),
        "secondary_reverts_to_preceding": same(prefix[1], zero_post[1]),
        "class4_hdr_restored": compare(composed, restored, 1280, 720, material)["changed_active_texels"] == 0,
    }
    return {"events": [12704, 12706, hdr_event], "controls": control,
            "class4_hdr_stock_minus_zero": compare(zero_hdr, composed, 1280, 720, material)
            if all(control.values()) else None}


def sampler_ab(replay, original, shader_bytes, diffuse, layers, record):
    source = subprocess.check_output(
        [os.environ.get("BOTW_SPIRV_CROSS", "spirv-cross"), "-", "--vulkan-semantics"],
        input=shader_bytes).decode("utf-8")
    stock = snapshot(replay, 12706, diffuse, layers)
    results = {}
    translated_prefix = None
    cases = [
        ("unmodified_glsl", None, None),
        ("textureUnitPS2", r"(R0i\.w = )floatBitsToInt\(texture\(textureUnitPS2, [^;]+;",
         r"\g<1>floatBitsToInt(1.0);"),
        ("textureUnitPS3", r"(R0i\.y = )floatBitsToInt\(texture\(textureUnitPS3, [^;]+;",
         r"\g<1>floatBitsToInt(1.0);"),
        ("light_record_0_w_zero", r"intBitsToFloat\(_\d+\.uf_remappedPS\[9\]\.w\)", "0.0"),
        ("sphere_lut_reconstructed_uv",
         r"R0i\.y = floatBitsToInt\(texture\(textureUnitPS3, intBitsToFloat\(R2i.xy\)\)\.x\);",
         None),
        ("raycheck_aabb_reconstructed", None, None),
        ("cube_direction_reconstructed", None, None),
        ("primary_lobe_reconstructed",
         r"R0i\.y = floatBitsToInt\(texture\(textureUnitPS3, intBitsToFloat\(R2i.xy\)\)\.x\);",
         None),
        ("both_lobes_reconstructed",
         r"R0i\.y = floatBitsToInt\(texture\(textureUnitPS3, intBitsToFloat\(R2i.xy\)\)\.x\);",
         None),
    ]
    # The translated shader is shared by several draws. Gate these probes on
    # the selected light position and confirm the preceding outputs match.
    position = ", ".join(str(word) + "u" for word in record["all_remapped_words"][3][:3])
    for channel in ("y", "z"):
        pattern = r"intBitsToFloat\((_\d+)\.uf_remappedPS\[9\]\." + channel + r"\)"
        def zero_this_light(match):
            block = match[1]
            return ("all(equal(uvec3(" + block + ".uf_remappedPS[3].xyz), uvec3("
                    + position + "))) ? 0.0 : " + match[0])
        cases.append(("light_record_0_" + channel + "_zero", pattern, zero_this_light))

    for name, assignment, replacement_text in cases:
        patched = source
        if name == "sphere_lut_reconstructed_uv":
            patched = reconstruct_sphere_lut_uv(source, assignment, position)
        elif name == "raycheck_aabb_reconstructed":
            patched = reconstruct_raycheck_aabb(source, position)
        elif name == "cube_direction_reconstructed":
            patched = reconstruct_cube_direction(source, position)
        elif name == "primary_lobe_reconstructed":
            patched = reconstruct_primary_lobe(source, assignment, position)
        elif name == "both_lobes_reconstructed":
            patched = reconstruct_secondary_lobe(
                reconstruct_primary_lobe(source, assignment, position))
        elif assignment is not None:
            patched, count = re.subn(assignment, replacement_text, source)
            assert count == 1, name
        replacement, errors = replay.BuildTargetShader(
            "main", rd.ShaderEncoding.GLSL, patched.encode("utf-8"), rd.ShaderCompileFlags(),
            rd.ShaderStage.Pixel)
        assert replacement != rd.ResourceId.Null(), errors
        replay.ReplaceResource(original, replacement)
        try:
            replaced_prefix = snapshot(replay, 12704, diffuse, layers)
            if translated_prefix is None:
                translated_prefix = replaced_prefix
            prefix_delta = [
                compare(a, b, 640, 360) for a, b in zip(translated_prefix, replaced_prefix)
            ]
            isolated = all(item["changed_active_texels"] == 0 for item in prefix_delta)
            overridden = snapshot(replay, 12706, diffuse, layers)
        finally:
            replay.RemoveReplacement(original)
            replay.FreeTargetResource(replacement)
        restored = snapshot(replay, 12706, diffuse, layers)
        control = [compare(a, b, 640, 360) for a, b in zip(stock, restored)]
        validated = all(item["changed_active_texels"] == 0 for item in control)
        delta = [compare(a, b, 640, 360) for a, b in zip(stock, overridden)]
        if name == "unmodified_glsl":
            validated = validated and all(item["changed_active_texels"] == 0 for item in delta)
        else:
            validated = validated and results["unmodified_glsl"]["validated"]
        if callable(replacement_text) or name in (
            "sphere_lut_reconstructed_uv", "raycheck_aabb_reconstructed", "cube_direction_reconstructed",
            "primary_lobe_reconstructed", "both_lobes_reconstructed"
        ):
            validated = validated and isolated
        results[name] = {
            "validated": validated, "restoration": control,
            "preceding_diffuse_unchanged": isolated,
            "preceding_diffuse_delta": prefix_delta,
            "overridden_minus_stock": delta if validated else None,
        }
    return results


def reconstruct_sphere_lut_uv(source, assignment, position):
    # Compiler-local temporaries at the stock PS3 sample site.
    block = re.search(r"(_\d+)\.uf_remappedPS\[8\]\.x", source)[1]
    equivalent = """
    vec3 receiver_delta = intBitsToFloat(ivec3(R5i.x, R3i.y, R2i.z));
    vec3 receiver_normal = intBitsToFloat(ivec3(R7i.x, R5i.y, R4i.z));
    vec4 lookup_transform = intBitsToFloat(BLOCK.uf_remappedPS[8]);
    float inv_distance = 1.0 / sqrt(max(dot(receiver_delta, receiver_delta), 0.001));
    float radius = intBitsToFloat(BLOCK.uf_remappedPS[5].w);
    float u = lookup_transform.x / min(radius * inv_distance, 1.0) + lookup_transform.y;
    float cosine = clamp(dot(receiver_normal, -receiver_delta * inv_distance), -1.0, 1.0);
    float mapped = cosine * lookup_transform.z + lookup_transform.w;
    float v = R125i.x == 0 ? mapped : max(mapped, 0.0) * mapped * mapped;
    bool sphere_probe = all(equal(uvec3(BLOCK.uf_remappedPS[3].xyz), uvec3(POSITION)));
    vec2 lookup_uv = sphere_probe ? vec2(u, v) : intBitsToFloat(R2i.xy);
    R0i.y = floatBitsToInt(texture(textureUnitPS3, lookup_uv).x);
    float sphere_sample = intBitsToFloat(R0i.y);
    float surface_roughness = intBitsToFloat(R3i.x);
""".replace("BLOCK", block).replace("POSITION", position)
    patched, count = re.subn(assignment, equivalent, source)
    assert count == 1
    return patched


def reconstruct_primary_lobe(source, assignment, position):
    source = reconstruct_sphere_lut_uv(source, assignment, position)
    source = reconstruct_raycheck_aabb(source, position)
    block = re.search(r"(_\d+)\.uf_remappedPS\[8\]\.x", source)[1]
    equivalent = """
    if (sphere_probe) {
        vec4 lookup_tail = intBitsToFloat(BLOCK.uf_remappedPS[10]);
        float radius_ratio = min(radius * inv_distance, 1.0);
        float radial = clamp(max(dot(receiver_delta, receiver_delta), 0.001) *
                             gate_parameters.y, 0.0, 1.0);
        float fade = 1.0 - radial * radial;
        fade *= fade;
        float lut_weight = sphere_sample;
        if (lookup_uv.x > lookup_tail.x) {
            lut_weight *= (radius_ratio * radius_ratio) * lookup_tail.y;
        }
        vec3 primary = intBitsToFloat(BLOCK.uf_remappedPS[5].rgb) * lut_weight;
        primary = gate * (fade * (primary * 0.31830987334251404));
        R0i.xyz = floatBitsToInt(min(primary, vec3(32.0)));
    }
""".replace("BLOCK", block)
    anchor = "    passPixelColor0 = "
    assert source.count(anchor) == 1
    return source.replace(anchor, equivalent + anchor)


def reconstruct_secondary_lobe(source):
    block = re.search(r"(_\d+)\.uf_remappedPS\[8\]\.x", source)[1]
    equivalent = """
    if (sphere_probe) {
        vec3 N = receiver_normal;
        vec3 eye_ray = passParameterSem0.xyz;
        vec3 V = eye_ray / sqrt(dot(eye_ray.xy, eye_ray.xy) + 1.0);
        vec3 reflected_view = 2.0 * dot(N, V) * N - V;
        vec3 sphere_offset = receiver_delta - dot(receiver_delta, reflected_view) * reflected_view;
        vec3 L = normalize(min(radius / length(sphere_offset), 1.0) * sphere_offset - receiver_delta);
        vec3 H = normalize(V + L);
        float nv = clamp(dot(N, V), 0.0, 1.0);
        float nl = clamp(dot(N, L), 0.0, 1.0);
        float nh = clamp(dot(N, H), 0.0, 1.0);
        float vh = clamp(dot(V, H), 0.0, 1.0);
        float ratio = min(radius * inv_distance, 1.0);
        float rough = surface_roughness;
        float redistributed = rough / clamp(rough + ratio / 3.0, 0.0, 1.0);
        float k = 0.5 * (0.5 + 0.5 * rough) * (0.5 + 0.5 * rough);
        float visibility_v = 1.0 / (nv * (1.0 - k) + k);
        float visibility_l = 1.0 / (nl * (1.0 - k) + k);
        float alpha = clamp(rough * rough + 0.05, 0.0, 1.0);
        float alpha2 = alpha * alpha;
        float denominator = 1.0 + (alpha2 - 1.0) * (nh * nh);
        float distribution = (alpha2 * 0.31830987334251404) / (denominator * denominator);
        float fresnel = 0.04 + 0.96 * pow(1.0 - vh, 5.0);
        vec3 screen_parameters = intBitsToFloat(BLOCK.uf_remappedPS[0].xyz);
        vec2 delta_on_ray = eye_ray.xy - screen_parameters.xy;
        float screen_fade = clamp(1.0 - screen_parameters.z * dot(delta_on_ray, delta_on_ray), 0.0, 1.0);
        float radial = clamp(max(dot(receiver_delta, receiver_delta), 0.001) *
                             gate_parameters.y, 0.0, 1.0);
        float fade = 1.0 - radial * radial;
        fade *= fade;
        float vertical = fade + clamp(receiver_delta.z * inv_distance, 0.0, 1.0) * (1.0 - fade);
        float lobe = (redistributed * redistributed) * (ratio * ratio) * nl *
                     0.25 * (visibility_v * visibility_l) * distribution * fresnel *
                     screen_fade * vertical * gate;
        vec3 secondary = intBitsToFloat(BLOCK.uf_remappedPS[5].rgb) * lobe;
        R1i.xyz = floatBitsToInt(min(secondary, vec3(32.0)));
    }
""".replace("BLOCK", block)
    anchor = "    passPixelColor1 = "
    assert source.count(anchor) == 1
    return source.replace(anchor, equivalent + anchor)


def reconstruct_raycheck_aabb(source, position):
    block = re.search(r"(_\d+)\.uf_remappedPS\[8\]\.x", source)[1]
    register_anchor = "    R126i.x = _1433;"
    recovered_inputs = """
    vec4 receiver = intBitsToFloat(ivec4(R3i.w, R1i.y, R4i.w, R6i.x));
    vec3 world_receiver = vec3(
        dot(receiver, intBitsToFloat(BLOCK.uf_remappedPS[4])),
        dot(receiver, intBitsToFloat(BLOCK.uf_remappedPS[6])),
        dot(receiver, intBitsToFloat(BLOCK.uf_remappedPS[7])));
    vec3 lower = intBitsToFloat(BLOCK.uf_remappedPS[11].xyz);
    vec3 upper = intBitsToFloat(BLOCK.uf_remappedPS[12].xyz);
    vec3 light_bounds = vec3(1.0) - max(
        clamp(lower - world_receiver, vec3(0.0), vec3(1.0)),
        clamp(world_receiver - upper, vec3(0.0), vec3(1.0)));
    vec4 gate_parameters = intBitsToFloat(BLOCK.uf_remappedPS[9]);
    float cube_sample = intBitsToFloat(R0i.w);
    float raycheck = cube_sample > 0.98 ? 100.0 : cube_sample;
    float ray_gate = clamp((gate_parameters.z * raycheck + 4.0) * 0.5
                           - intBitsToFloat(R1i.x), 0.0, 1.0);
    float gate = 1.0 + gate_parameters.w *
        (((ray_gate * light_bounds.x) * light_bounds.y) * light_bounds.z - 1.0);
    bool probe_light = all(equal(uvec3(BLOCK.uf_remappedPS[3].xyz), uvec3(POSITION)));
""".replace("BLOCK", block).replace("POSITION", position)
    final_anchor = "R126i.w = floatBitsToInt(mul_nonIEEE(param_166, param_167) + 1.0);"
    assert source.count(register_anchor) == source.count(final_anchor) == 1
    source = source.replace(register_anchor, register_anchor + recovered_inputs)
    return source.replace(final_anchor, final_anchor + "\n    if (probe_light) R126i.w = floatBitsToInt(gate);")


def reconstruct_cube_direction(source, position):
    block = re.search(r"(_\d+)\.uf_remappedPS\[8\]\.x", source)[1]
    equivalent = """
    vec3 delta = intBitsToFloat(ivec3(R5i.x, R3i.y, R2i.z));
    vec3 cube_dir = vec3(
        dot(delta, intBitsToFloat(BLOCK.uf_remappedPS[4].xyz)),
        dot(delta, intBitsToFloat(BLOCK.uf_remappedPS[6].xyz)),
        dot(delta, intBitsToFloat(BLOCK.uf_remappedPS[7].xyz)));
    bool cube_probe = all(equal(uvec3(BLOCK.uf_remappedPS[3].xyz), uvec3(POSITION)));
    vec3 raycheck_dir = cube_probe ? cube_dir : _1369;
    R0i.w = floatBitsToInt(texture(textureUnitPS2, vec4(raycheck_dir, cubeMapArrayIndex2)).x);
""".replace("BLOCK", block).replace("POSITION", position)
    anchor = "    R0i.w = floatBitsToInt(texture(textureUnitPS2, vec4(_1369, cubeMapArrayIndex2)).x);"
    assert source.count(anchor) == 1
    return source.replace(anchor, equivalent)


def variant_ab(replay, original, diffuse, layers):
    # Replace every use of this shader resource in offline replay.
    source = b"""#version 450
    layout(location=0) out vec4 layer0;
    layout(location=1) out vec4 layer1;
    void main() { layer0 = vec4(0.0); layer1 = vec4(0.0); }
    """
    replay.SetFrameEvent(12911, True)
    scene = replay.GetPipelineState().GetOutputTargets()[0].resource
    replay.SetFrameEvent(6008, True)
    rt0 = replay.GetPipelineState().GetOutputTargets()[0].resource
    material, = snapshot(replay, 10326, rt0, [0])
    assert len(material) == 1280 * 720 * 2
    before = snapshot(replay, 12704, diffuse, layers)
    stock_draw = snapshot(replay, 12706, diffuse, layers)
    stock_hdr, = snapshot(replay, 12911, scene, [0])
    replacement, errors = replay.BuildTargetShader(
        "main", rd.ShaderEncoding.GLSL, source, rd.ShaderCompileFlags(), rd.ShaderStage.Pixel)
    assert replacement != rd.ResourceId.Null(), errors
    replay.ReplaceResource(original, replacement)
    try:
        zero_draw = snapshot(replay, 12706, diffuse, layers)
        zero_hdr, = snapshot(replay, 12911, scene, [0])
    finally:
        replay.RemoveReplacement(original)
        replay.FreeTargetResource(replacement)
    restored = snapshot(replay, 12706, diffuse, layers)
    restored_hdr, = snapshot(replay, 12911, scene, [0])
    extent = 640 * 360 * 4
    restored_diffuse = [a[:extent] == b[:extent] for a, b in zip(restored, stock_draw)]
    restored_class4 = compare(stock_hdr, restored_hdr, 1280, 720, material)
    validated = all(restored_diffuse) and restored_class4["changed_active_texels"] == 0
    return {
        "validated": validated,
        "active_replay_round_trip_diffuse": restored_diffuse,
        "zero_variant_draw_matches_stock_before": [a[:extent] == b[:extent] for a, b in zip(zero_draw, before)],
        "class4_hdr_stock_minus_zero": compare(zero_hdr, stock_hdr, 1280, 720, material)
        if validated else None,
        "class4_hdr_round_trip_diff": restored_class4,
        "hdr_event": 12911,
    }


out = Path(os.environ["BOTW_FOG_OUT"])
inventory_frame = os.environ.get("BOTW_LIGHTPREPASS_INVENTORY_FRAME")
frame = int(inventory_frame or os.environ.get("BOTW_LIGHTPREPASS_DRAW_FRAME", "4188"))
stem = f"lightprepass-frame-{frame}" if inventory_frame else f"lightprepass-e{draw_case(frame)[1]}"
with (out / (stem + ".log")).open("w", encoding="utf-8") as log:
    capture = rd.OpenCaptureFile()
    replay = None
    try:
        path = next(Path(os.environ["BOTW_DAY_NIGHT_DIR"]).glob(f"*frame{frame}.rdc"))
        assert capture.OpenFile(str(path), "", None) == rd.ResultCode.Succeeded
        status, replay = capture.OpenCapture(rd.ReplayOptions(), None)
        assert status == rd.ResultCode.Succeeded, status
        result = frame_inventory(replay, frame) if inventory_frame else report(replay, out, frame)
        (out / (stem + ".json")).write_text(json.dumps(result, indent=2), encoding="utf-8")
        print("Compared both Diffuse layers", file=log)
    except Exception:
        traceback.print_exc(file=log)
    finally:
        if replay:
            replay.Shutdown()
        capture.Shutdown()

"""Compare fixed native and viewer captures across the field and display stages.

BOTW_STAGE_MATCH_FIELD=1 adds a full-resolution terrain material cohort.
BOTW_STAGE_FIELD_LIGHTING=1 also audits the terrain composition inputs.
BOTW_STAGE_FIELD_ROI=x0,y0,x1,y1 restricts that cohort to an image rectangle.
BOTW_STAGE_FIELD_STRIDE=1 audits every pixel in the field rectangle.
BOTW_STAGE_PAIRS can specify a JSON map of frame IDs to viewer capture paths.
BOTW_STAGE_NATIVE_BINDINGS_ONLY=1 exports native Pre-Shading uniforms without
opening a paired viewer capture.
BOTW_STAGE_SCATTER_FOG_AB=1 compares measured scatter and ad hoc inputs in 78333.
BOTW_STAGE_SNAPSHOT=original or renderer exports stage images for one side.
Run with BOTW_STAGE_SNAPSHOT=compare to compare those images without GPU replay.
Use the same frame selection, options, and fresh BOTW_FOG_OUT for all three runs.
BOTW_STAGE_CONTROL_SNAPSHOT adds a second renderer snapshot for a common cohort.
"""
import base64
import json, math, os, re, struct, subprocess, sys, traceback
import statistics
from pathlib import Path
if os.environ.get("BOTW_STAGE_SNAPSHOT") != "compare":
    import renderdoc as rd
from collections import Counter

out = Path(os.environ["BOTW_FOG_OUT"])
reference = Path(os.environ["BOTW_DAY_NIGHT_DIR"])
stage = rd.ShaderStage.Pixel if os.environ.get("BOTW_STAGE_SNAPSHOT") != "compare" else None
check_ao = os.environ.get("BOTW_COMPARE_EXPAND_INPUTS") == "1"
match_field = os.environ.get("BOTW_STAGE_MATCH_FIELD") == "1"
field_lighting = match_field and os.environ.get("BOTW_STAGE_FIELD_LIGHTING") == "1"
capture_preshading_bindings = os.environ.get("BOTW_STAGE_PRESHADING_BINDINGS") == "1"
native_bindings_only = os.environ.get("BOTW_STAGE_NATIVE_BINDINGS_ONLY") == "1"
adhoc_ab = os.environ.get("BOTW_STAGE_ADHOC_AB") == "1"
scatter_ab = os.environ.get("BOTW_STAGE_SCATTER_FOG_AB") == "1"
height_ab = os.environ.get("BOTW_STAGE_HEIGHT_FOG_AB") == "1"
height_off = os.environ.get("BOTW_STAGE_HEIGHT_FOG_OFF") == "1"
wetness_ab = os.environ.get("BOTW_STAGE_WETNESS_AB") == "1"
report_name = os.environ.get("BOTW_STAGE_REPORT", "day-night-stage-validation")
check_overlay = os.environ.get("BOTW_STAGE_SKIP_SKY_OVERLAY") != "1"
match_corner = tuple(int(value) for value in os.environ.get("BOTW_STAGE_MATCH_CORNER", "1,1").split(","))
original_events = {
    4188: (10327,11389,11296,13867),
    12902: (8677,9763,9670,12258),
    78333: (11585,12655,None,16458),
    85916: (9273,10343,None,14200),
    133790: (11007,11964,None,14172),
    142924: (10404,11337,None,13537),
}

def walk(nodes):
    for node in nodes:
        yield node
        yield from walk(node.children)

def native_cascade_projection(replay, state):
    def vectors(block, first, count):
        buf = state.GetConstantBlock(stage, block, 0).descriptor
        data = replay.GetBufferData(buf.resource, buf.byteOffset + first * 16, count * 16)
        return list(struct.iter_unpack("<4f", bytes(data)))

    def dot(a, b):
        return sum(x * y for x, y in zip(a, b))

    def unit(v):
        n = math.sqrt(dot(v, v))
        return tuple(x / n for x in v)

    def clip_from_uv_depth(rows):
        # GX2 sample coordinates are homogeneous UV and forward depth.
        # Bevy's rasterizer expects clip XY with Y up and reverse Z.
        u, v, z, w = rows
        return (
            tuple(2.0 * a - b for a, b in zip(u, w)),
            tuple(b - 2.0 * a for a, b in zip(v, w)),
            tuple(b - a for a, b in zip(z, w)),
            w,
        )

    light = unit(vectors(1, 4, 1)[0][:3])
    forward = (0.0, 0.0, -1.0)
    project = unit(tuple(x - dot(forward, light) * y for x, y in zip(forward, light)))
    matrices = vectors(0, 42, 12)
    cascades = []
    for index in range(3):
        rows = matrices[4 * index:4 * index + 4]
        w = rows[3]
        clip = clip_from_uv_depth(rows)
        max_error = 0.0
        for point in ((0.0, 0.0, -4.0, 1.0), (1.0, -1.0, -15.0, 1.0), (8.0, 4.0, -60.0, 1.0)):
            uvz = tuple(dot(row, point) / dot(w, point) for row in rows[:3])
            ndc = tuple(dot(row, point) / dot(w, point) for row in clip[:3])
            recovered = (ndc[0] * 0.5 + 0.5, 0.5 - ndc[1] * 0.5, 1.0 - ndc[2])
            max_error = max(max_error, *(abs(a - b) for a, b in zip(uvz, recovered)))
        assert max_error < 1e-12, (index, max_error)
        cascades.append({
            "gx2_uv_forward_depth_rows": rows,
            "reverse_z_clip_from_view_rows": clip,
            "max_uv_forward_depth_round_trip_error": max_error,
            "w_row": w,
            "projected_forward_component_error": max(abs(a - b) for a, b in zip(w[:3], project)),
            "uv_derivative_along_light_before_divide": [dot(row[:3], light) for row in rows[:2]],
            "w_derivative_along_light": dot(w[:3], light),
        })
    return {"projection": cascades, "split_m": vectors(0, 58, 1)[0][:3],
            "light_direction_view": light, "camera_forward_view": forward}


def ao_input(replay, state, native):
    textures = {tex.resourceId: tex for tex in replay.GetTextures()}
    def texture(predicate):
        for access in state.GetReadOnlyResources(rd.ShaderStage.Pixel):
            descriptor = access.descriptor
            tex = textures.get(descriptor.resource)
            if tex and predicate(tex):
                data = replay.GetTextureData(
                    tex.resourceId, rd.Subresource(descriptor.firstMip, descriptor.firstSlice, 0)
                )
                return bytes(data)
        raise ValueError("Expected depth or rotation input is absent")

    noise = texture(lambda tex: (tex.width, tex.height) == (4, 4) and tex.format.Name() == "R8G8_UNORM")
    w, h, fmt = (640, 360, "R32_FLOAT") if native else (1280, 720, "D32")
    depth = texture(lambda tex: (tex.width, tex.height, tex.format.Name()) == (w, h, fmt))
    return noise, tuple(value for value, in struct.iter_unpack("<f", depth))


def clamp(value):
    return min(1.0, max(0.0, value))


def pair(biased, plus, minus, gain):
    p, m = biased - plus, biased - minus
    tp, tm = clamp(gain * p + 0.5), clamp(gain * m + 0.5)
    fp, fm = clamp(1.0 - p / 1.2), clamp(1.0 - m / 1.2)
    up, um = 0.5 + fp * (0.5 - tp), 0.5 + fm * (0.5 - tm)
    return um + (tp - um) * fp + up + (tm - up) * fm


def offsets_for_noise(noise):
    # Both UV axes become offsets in pixels using the active viewport height.
    offsets = []
    for i in range(0, len(noise), 2):
        r, s = (channel * (2.0 / 255.0) - 1.0 for channel in noise[i:i+2])
        offsets.append(tuple(
            (360 * (r * x - s * y), 360 * (s * x + r * y))
            for x, y in ((-0.0036606, 0.0364835), (0.0199001, 0.0019967))
        ))
    return offsets


def compare_ao(original, renderer, points):
    native_noise, native_depth = original["ao_inputs"]
    host_noise, host_depth = renderer["ao_inputs"]
    assert native_noise == host_noise, "Rotation textures differ"
    offsets = offsets_for_noise(native_noise)

    def half_index(x, y):
        return min(359, max(0, int(y))) * 640 + min(639, max(0, int(x)))

    def ao(depth, index, taps, cutoff):
        z = depth[index]
        if z >= cutoff:
            return 255
        bias = 0.995 * z + 0.005
        a = pair(bias, depth[taps[0]], depth[taps[1]], 14.70871)
        b = pair(bias, depth[taps[2]], depth[taps[3]], 10.9109)
        return round(255 * (1.0 - clamp(6.0 * (0.17764 * a + 0.254544 * b - 0.4321855))))

    native = tuple(1.0 + 24999.0 * depth for depth in native_depth)
    host = {}
    for sy in range(2):
        for sx in range(2):
            depths = host_depth[sy * 1280 + sx:]
            host[sx, sy] = tuple(
                1.0 / d if d > 0.0 else math.inf
                for y in range(360)
                for d in depths[y * 2560:y * 2560 + 1280:2]
            )
    current = host[renderer["ao_corner"]]
    # The matching pair uses native 120 m AO reach and the host's selected
    # cascade range. Compare baseline and split-override captures separately.
    tasks = {
        "native_inputs_vs_native": (native, 120.0, original),
        "renderer_inputs_vs_renderer": (current, renderer["ao_reach"], renderer),
    }
    for (sx, sy), depth in host.items():
        tasks["renderer_corner_%d_%d_vs_native" % (sx, sy)] = (depth, 120.0, original)
    counts = {key: [0, 0, 0] for key in tasks}
    native_only_occluders = Counter()
    severe = []
    for x, y in points:
        i = y * 640 + x
        taps = []
        for dx, dy in offsets[(y % 4) * 4 + x % 4]:
            taps.extend((half_index(x + 0.5 + dx, y + 0.5 + dy),
                         half_index(x + 0.5 - dx, y + 0.5 - dy)))
        for key, (depth, cutoff, capture) in tasks.items():
            captured = capture["expand"][3][4 * i + 2]
            modeled = ao(depth, i, taps, cutoff)
            err = abs(modeled - captured)
            counts[key][0] += err
            counts[key][1] += err > 1
            counts[key][2] += modeled < 255
        n = original["expand"][3][4 * i + 2]
        h = renderer["expand"][3][4 * i + 2]
        if n >= 250 or h < 250:
            continue
        for q in taps:
            if native[q] >= native[i] - 0.05 or current[q] <= native[q] + 0.05:
                continue
            pair_key = tuple(struct.unpack_from("<H", image["class"][3], 2 * q)[0] for image in (original, renderer))
            native_only_occluders[pair_key] += 1
            if n == 0 and h == 255 and pair_key == (1028, 1028):
                # Retain a small set of receiver and blocker points for raster history.
                severe.append((current[q] - native[q], [x, y], [q % 640, q // 640], native[i], current[i], native[q], current[q]))
    return {
        "matched_points": len(points),
        "noise_bytes_match": True,
        "replays": {key: {"mean_abs_codes": total / len(points), "over_one_code": errors, "active_pixels": active}
                    for key, (total, errors, active) in counts.items()},
        "native_only_nearer_taps_by_class": native_only_occluders.most_common(),
        "same_class_pixel_history_candidates": sorted(severe, reverse=True)[:4],
    }


def read_replay(c, frame, native):
    result = {}
    textures = {t.resourceId:t for t in c.GetTextures()}
    def read(binding):
        t = textures[binding.resource]
        data = bytes(c.GetTextureData(t.resourceId,rd.Subresource(binding.firstMip,binding.firstSlice,0)))
        return (t.width,t.height,t.format.Name(),data)
    def selected(nid, entry, before=100000, instance=None, fmt=None):
        if native:
            event = nid
        else:
            for a in reversed(actions):
                if a.eventId>=before or a.numIndices!=3 or not a.flags&rd.ActionFlags.Drawcall:
                    continue
                if instance is not None and a.instanceOffset!=instance:
                    continue
                target=textures.get(a.outputs[0]) if a.outputs else None
                if fmt and (not target or target.format.Name()!=fmt):
                    continue
                c.SetFrameEvent(a.eventId,False)
                s=c.GetPipelineState().GetShaderReflection(stage)
                if s and s.entryPoint==entry:
                    event=a.eventId
                    break
            else:
                raise AssertionError(entry)
        c.SetFrameEvent(event,True)
        return event,c.GetPipelineState()
    def matching_input(pipe,predicate):
        accesses=pipe.GetReadOnlyResources(stage)
        return next(a.descriptor for a in accesses if a.descriptor.resource in textures and predicate(textures[a.descriptor.resource]))
    actions=list(walk(c.GetRootActions()))
    ex,pr,an,ds=original_events[frame]
    e,p=selected(ex,"expand",instance=4)
    result["expand"]=read(p.GetOutputTargets()[5 if native else 0])
    result["class"]=read(p.GetDepthTarget())
    if not native:
        result["depth"]=read(matching_input(p,lambda t:t.width==1280 and t.height==720 and t.format.Name()=="D32"))
    result["expand_event"]=e
    if match_field:
        result["field"] = field_inputs(c, actions, textures, e)
    if check_ao:
        result["ao_inputs"] = ao_input(c, p, native)
        if native:
            result["shadow_projection"] = native_cascade_projection(c, p)
        else:
            result["ao_reach"] = float(os.environ.get("BOTW_RENDERER_AO_REACH", "200"))
            result["ao_corner"] = tuple(int(value) for value in os.environ.get(
                "BOTW_RENDERER_AO_CORNER", "1,1"
            ).split(","))

    e,p=selected(pr,"preshade",instance=4)
    if native:
        ref=p.GetShaderReflection(stage)
        binding=next(a.descriptor for a in p.GetReadOnlyResources(stage)
                     if ref.readOnlyResources[a.access.index].name=="textureUnitPS6")
        result["depth"]=read(binding)
    for index,key in enumerate(("shadow","fog","diffuse")):
        result[key]=read(p.GetOutputTargets()[index])
    if field_lighting:
        pre_targets = {key: p.GetOutputTargets()[index]
                       for index, key in enumerate(("shadow", "fog", "diffuse"))}
        pre_targets["guide"] = p.GetOutputTargets()[4]
    result["pre_event"]=e
    if capture_preshading_bindings:
        result["preshading_bindings"] = preshading_bindings(c, p, frame, native)
    if scatter_ab and not native:
        assert frame == 78333, "Scatter-fog A/B uses the measured clear hillside record"
        result["adhoc_ab"] = scatter_fog_inputs_ab(c, p, e, read, result)
    elif (adhoc_ab or height_ab) and not native:
        result["adhoc_ab"] = preshading_adhoc_ab(c, p, frame, e, read, result)
    if height_off:
        result["height_off"] = height_fog_off(c, p, e, read, result, native)
        if native:
            result["height_noise"] = height_noise_stats(p, read)
    if wetness_ab and not native:
        assert frame == 85916, "Wetness A/B uses the registered 85916 inputs"
        result["wetness_ab"] = wetness_inputs_ab(c, p, e, read, result)
    e,p=selected(ds,"hdr_compose")
    if native:
        ref=p.GetShaderReflection(stage)
        b=next(a.descriptor for a in p.GetReadOnlyResources(stage)
               if ref.readOnlyResources[a.access.index].name=="textureUnitPS1")
    else:
        b=matching_input(p,lambda t:t.width==1280 and t.height==720 and t.format.Name()=="R16G16B16A16_FLOAT")
    result["hdr"]=read(b)
    result["hdr_event"]=e
    if field_lighting:
        result["composition"] = field_composition(c, actions, textures, result["pre_event"],
                                                  e, pre_targets, read, native)
    if check_overlay:
        result["sky_overlay"] = sky_overlay(c, actions, textures, e, native)
    return result


def height_noise_stats(pipe, read):
    reflection = pipe.GetShaderReflection(stage)
    binding = next(item.descriptor for item in pipe.GetReadOnlyResources(stage)
                   if reflection.readOnlyResources[item.access.index].name == "textureUnitPS0")
    width, height, fmt, data = read(binding)
    result = {"width": width, "height": height, "format": fmt}
    if fmt != "BC4_UNORM":
        return result
    values = []
    for left, right, selection in struct.iter_unpack("<BB6s", data):
        if left > right:
            lut = [left, right] + [((7 - i) * left + i * right) / 7 for i in range(1, 7)]
        else:
            lut = [left, right] + [((5 - i) * left + i * right) / 5 for i in range(1, 5)] + [0, 255]
        selectors = int.from_bytes(selection, "little")
        values.extend(lut[(selectors >> (3 * i)) & 7] for i in range(16))
    result["approx_mean_code"] = statistics.mean(values)
    result["code_min_max"] = [min(values), max(values)]
    return result


def height_fog_off(replay, pipe, event, read, stock, native):
    """Isolate the height-fog contribution on each side while retaining the other layers."""
    source = preshading_glsl(pipe)
    if native:
        pattern = r"intBitsToFloat\(_\d+\.uf_remappedPS\[31\]\.w\)"
        substitution = "0.0"
    else:
        pattern = r"(\b(_\d+\._m3)\[(_\d+)\] = texelFetch\(_\d+, ivec2\(12 \+ \3, 0\), 0\);)"
        substitution = r"\g<1> if (\g<3> == 0) \g<2>[0].w = 0.0;"
    patched, count = re.subn(pattern, substitution, source)
    assert count == 1, (event, count)
    return preshading_replacements(replay, pipe, event, read, stock, source,
                                   {"off": patched}, ("shadow", "fog"))["off"]


def preshading_glsl(pipe):
    shader = pipe.GetShaderReflection(stage)
    return subprocess.check_output(
        [os.environ.get("BOTW_SPIRV_CROSS", "spirv-cross"), "-", "--vulkan-semantics"],
        input=bytes(shader.rawBytes)).decode("utf-8")


def scatter_fog_inputs_ab(replay, pipe, event, read, stock):
    source = preshading_glsl(pipe)
    # Native 78333 e26/e27 and e28/e29/e30. Convert metre-based t to km:
    # z * k - bias = (z * .001 - start_km) * (1000 * k).
    a_amplitude = (0, "[0].w = 0.8500000238418579;")
    a_range = (1, "[1].xy = vec2(0.03325567740830593, -0.0700550276980689);")
    a_power = (1, "[1].z = 42.03302001953125;")
    b_strength = (0, "[0].w = 0.08682098984718323;")
    b_phase = ((1, "[1].xyz = vec3(3.3333334140479565, 0.0, 4.0);"),
               (2, "[2].xy = vec2(0.5, 0.699999988079071);"))

    def patch(text, offset, edits):
        anchor = rf"(\b(_\d+\._m\d+)\[(_\d+)\] = texelFetch\(_\d+, ivec2\({offset} \+ \3, 0\), 0\);)"
        def add(match):
            line, field, index = match.groups()
            return line + "".join(f"\n    if ({index} == {slot}) {field}{code}" for slot, code in edits)
        changed, count = re.subn(anchor, add, text)
        assert count == 1, (event, offset, count)
        return changed

    a_all = patch(source, 4, (a_amplitude, a_range, a_power))
    variants = {
        "a_range": patch(source, 4, (a_range,)),
        "a_power": patch(source, 4, (a_power,)),
        "a_all": a_all,
        "b_strength": patch(source, 16, (b_strength,)),
        "b_phase": patch(source, 16, b_phase),
        "b_all": patch(source, 16, (b_strength,) + b_phase),
        "a_and_b": patch(a_all, 16, (b_strength,) + b_phase),
    }
    return preshading_replacements(replay, pipe, event, read, stock, source, variants, ("shadow", "fog"))


def wetness_inputs_ab(replay, pipe, event, read, stock):
    source = preshading_glsl(pipe)
    phase = (23.3900909423828 * 0.125) % 1.0
    # Split the measured corner (3090, -1746) as in Look[8].
    edits = ((24, f"[0].z = {phase:.9f};"), (8, "[0] = vec4(3088.0, 2.0, -1748.0, 2.0);"))

    def patch(code, offset, value):
        pattern = rf"(\b(_\d+\._m\d+)\[(_\d+)\] = texelFetch\(_\d+, ivec2\({offset} \+ \3, 0\), 0\);)"
        code, count = re.subn(pattern, rf"\g<1> if (\g<3> == 0) \g<2>{value}", code)
        assert count == 1, (event, offset, count)
        return code

    phase_source, cover_source = (patch(source, *edit) for edit in edits)
    variants = {"native_phase": phase_source, "native_cover_corner": cover_source,
                "both": patch(phase_source, *edits[1])}
    return preshading_replacements(replay, pipe, event, read, stock, source, variants, ("shadow",))


def preshading_replacements(replay, pipe, event, read, stock, source, variants, keys):
    targets = dict(zip(keys, pipe.GetOutputTargets()[:len(keys)]))
    original = pipe.GetShader(stage)

    def snapshot(source_bytes):
        replacement, errors = replay.BuildTargetShader(
            "main", rd.ShaderEncoding.GLSL, source_bytes.encode("utf-8"),
            rd.ShaderCompileFlags(), stage)
        assert replacement != rd.ResourceId.Null(), errors
        replay.ReplaceResource(original, replacement)
        try:
            replay.SetFrameEvent(event, True)
            return {key: read(target) for key, target in targets.items()}
        finally:
            replay.RemoveReplacement(original)
            replay.FreeTargetResource(replacement)
            replay.SetFrameEvent(event, True)
            assert all(read(target) == stock[key] for key, target in targets.items())

    round_trip = snapshot(source)
    assert all(round_trip[key] == stock[key] for key in targets)
    return {label: snapshot(patched) for label, patched in variants.items()}


def preshading_bindings(replay, pipe, frame, native):
    reflection = pipe.GetShaderReflection(stage)
    shader = pipe.GetShader(stage)
    name = next((item.name for item in replay.GetResources() if item.resourceId == shader), None)
    side = "native" if native else "viewer"
    stem = "preshading-{}-{}".format(frame, side)
    (out / (stem + ".spv")).write_bytes(bytes(reflection.rawBytes))
    blocks = []
    for index, block in enumerate(reflection.constantBlocks):
        binding = pipe.GetConstantBlock(stage, index, 0).descriptor
        if binding.resource == rd.ResourceId.Null() or block.byteSize == 0:
            continue
        length = min(block.byteSize, binding.byteSize)
        words = bytes(replay.GetBufferData(binding.resource, binding.byteOffset, length))
        blocks.append({"name": block.name, "bytes": length, "words_le_hex": words.hex()})
    result = {"shader": name, "constant_blocks": blocks}
    if not native:
        textures = {tex.resourceId: tex for tex in replay.GetTextures()}
        for item in pipe.GetReadOnlyResources(stage):
            binding = item.descriptor
            tex = textures.get(binding.resource)
            if not tex or (tex.width, tex.height, tex.format.Name()) != (512, 705, "R16G16B16A16_FLOAT"):
                continue
            data = replay.GetTextureData(
                tex.resourceId, rd.Subresource(binding.firstMip, binding.firstSlice, 0))
            result["look_header"] = list(struct.iter_unpack("<4e", bytes(data)[:32 * 8]))
            break
    return result


def preshading_adhoc_ab(replay, pipe, frame, event, read, stock):
    """Patch captured coefficients in the viewer's pre-shading reads."""
    source = preshading_glsl(pipe)
    original = pipe.GetShader(stage)
    targets = {key: pipe.GetOutputTargets()[index] for index, key in enumerate(("shadow", "fog"))}
    pattern = r"(\b(_\d+\._m4)\[(_\d+)\] = texelFetch\(_\d+, ivec2\(16 \+ \3, 0\), 0\);)"
    if height_ab:
        pattern = r"(\b(_\d+\._m3)\[(_\d+)\] = texelFetch\(_\d+, ivec2\(12 \+ \3, 0\), 0\);)"
        height = {
            78333: (0.509078, 1.089541, 0.663298, 0.460440),
            133790: (0.0832901597, 0.2181591392, 0.1880617142, 0.4051044285),
        }[frame]
        cases = (("round_trip", None, None), ("height_alpha_only", height[3], None),
                 ("height_rgba", height[3], height), ("height_range_only", None, (20.0, 160.0)))
    else:
        amplitude, exponent = {
            4188: (0.1620297, 0.7777424),
            12902: (0.2815956, 1.351659),
            133790: (0.800000011920929, 3.8400001525878906),
        }[frame]
        cases = (("round_trip", None, None), ("amplitude_only", amplitude, None),
                 ("both", amplitude, exponent))

    def sample():
        replay.SetFrameEvent(event, True)
        return {key: read(binding) for key, binding in targets.items()}

    results = {}
    for label, amp, exp in cases:
        shader_source = source
        if amp is not None or label == "height_range_only":
            def substitute(match):
                assignment, field, index = match.groups()
                if label == "height_range_only":
                    start, end = exp
                    return assignment + "\n        if ({0} == 1) {1}[1].xy = vec2({2}, {3});".format(
                        index, field, 1.0 / (end - start), start)
                changes = "\n        if ({0} == 0) {1}[0].w = {2};".format(index, field, amp)
                if height_ab and exp is not None:
                    rgb = ", ".join(str(value) for value in exp[:3])
                    changes += "\n        if ({0} == 0) {1}[0].xyz = vec3({2});".format(index, field, rgb)
                elif exp is not None:
                    changes += "\n        if ({0} == 2) {1}[2].x = {2};".format(index, field, exp)
                return assignment + changes
            shader_source, count = re.subn(pattern, substitute, source)
            assert count == 1, "Expected one Look fog load"
        replacement, errors = replay.BuildTargetShader(
            "main", rd.ShaderEncoding.GLSL, shader_source.encode("utf-8"),
            rd.ShaderCompileFlags(), stage)
        assert replacement != rd.ResourceId.Null(), errors
        replay.ReplaceResource(original, replacement)
        try:
            results[label] = sample()
        finally:
            replay.RemoveReplacement(original)
            replay.FreeTargetResource(replacement)
        restored = sample()
        assert all(restored[key][3] == stock[key][3] for key in targets), "Pre-Shading restoration mismatch"
    assert all(results["round_trip"][key][3] == stock[key][3] for key in targets), "GLSL round-trip mismatch"
    return results


def field_composition(replay, actions, textures, pre_event, display_event, targets, read, native):
    """Read the attachments bound by the full-resolution field composition shader."""
    fmt = "R11G11B10_FLOAT" if native else "R16G16B16A16_FLOAT"
    # Cemu materializes fresh Vulkan resources for the later shader views.
    native_slots = {"depth": 6, "guide": 7, "diffuse": 10, "shadow": 11, "fog": 13}
    for action in reversed(actions) if native else actions:
        if (not pre_event < action.eventId < display_event
                or not action.flags & rd.ActionFlags.Drawcall
                or action.numIndices not in (3, 4, 6)
                or not native and action.instanceOffset != 4):
            continue
        target = textures.get(action.outputs[0]) if action.outputs else None
        if not target or (target.width, target.height, target.format.Name()) != (1280, 720, fmt):
            continue
        replay.SetFrameEvent(action.eventId, False)
        pipe = replay.GetPipelineState()
        resources = pipe.GetReadOnlyResources(stage)
        if native:
            reflection = pipe.GetShaderReflection(stage)
            bound = {reflection.readOnlyResources[item.access.index].name: item.descriptor
                     for item in resources if reflection and item.descriptor.resource in textures
                     and textures[item.descriptor.resource].width == 640}
            expected = {"depth": "R32_FLOAT", "guide": "R8_UNORM", "shadow": "R8G8B8A8_UNORM",
                        "diffuse": "R11G11B10_FLOAT", "fog": "R11G11B10_FLOAT"}
            bindings = {key: bound.get("textureUnitPS{}".format(slot)) for key, slot in native_slots.items()}
            if any(not desc or textures[desc.resource].format.Name() != expected[key]
                   for key, desc in bindings.items()):
                continue
        else:
            bound = {item.descriptor.resource: item.descriptor for item in resources}
            if not all(desc.resource in bound for desc in targets.values()):
                continue
            bindings = {key: bound[desc.resource] for key, desc in targets.items()}
        replay.SetFrameEvent(action.eventId, True)
        result = {key: read(binding) for key, binding in bindings.items()}
        result["hdr"] = read(pipe.GetOutputTargets()[0])
        result["event"] = action.eventId
        if native:
            source = targets["diffuse"]
            usage = replay.GetUsage(source.resource)
            writes = sorted({use.eventId for use in usage if pre_event < use.eventId < action.eventId
                             and use.usage == rd.ResourceUsage.ColorTarget})
            groups = []
            for event in writes:
                if not groups or event > groups[-1][-1] + 12:
                    groups.append([])
                groups[-1].append(event)
            result["diffuse_checkpoints"] = []
            actions_by_event = {draw.eventId: draw for draw in actions}
            for group in groups:
                # Isolate the first two draws in a long cluster from the accumulated result.
                checkpoints = (group[0], group[1], group[-1]) if len(group) > 8 else (group[-1],)
                for event in checkpoints:
                    replay.SetFrameEvent(event, True)
                    state = replay.GetPipelineState()
                    draw = actions_by_event[event]
                    outputs = state.GetOutputTargets()
                    blends = state.GetColorBlends()
                    attachments = []
                    for index, output in enumerate(outputs):
                        if output.resource == source.resource and index < len(blends):
                            blend = blends[index]
                            attachments.append({
                                "slot": index, "layer": output.firstSlice, "enabled": blend.enabled,
                                "rgb": [str(blend.colorBlend.source), str(blend.colorBlend.operation),
                                        str(blend.colorBlend.destination)],
                            })
                    signature = {"indices": draw.numIndices, "instances": draw.numInstances,
                                 "pixel_shader": str(state.GetShader(stage)), "attachments": attachments}
                    result["diffuse_checkpoints"].append((group[0], event, read(source), signature))
        return result
    raise ValueError("Field composition not found (native={})".format(native))


def field_inputs(replay, actions, textures, before):
    """Identify the full-resolution field MRTs and read them before Expand."""
    def matches(action):
        if action.eventId >= before or len(action.outputs) < 4 or not action.flags & rd.ActionFlags.Drawcall:
            return False
        t = textures.get(action.outputs[0])
        return (t and (t.width, t.height, t.format.Name()) == (1280, 720, "R8G8_UNORM")
                and action.outputs[1] in textures and action.outputs[3] in textures
                and action.depthOut in textures)

    draw = next(a for a in reversed(actions) if matches(a))
    replay.SetFrameEvent(before - 1, True)
    maps = []
    for resource in [draw.outputs[i] for i in (0, 1, 3)] + [draw.depthOut]:
        t = textures[resource]
        data = bytes(replay.GetTextureData(resource, rd.Subresource(0, 0, 0)))
        maps.append((t.width, t.height, t.format.Name(), data))
    assert [(m[0], m[1], len(m[3])) for m in maps] == [
        (1280, 720, 1280 * 720 * stride) for stride in (2, 4, 4, 4)]
    replay.SetFrameEvent(before, True)
    return {"event": draw.eventId, "maps": maps}


def compare_composition(a, b, cohort):
    """Estimate upstream value and guide-weight deltas on common four-tap terrain."""
    sides = (a, b)
    inputs = ("shadow", "fog", "diffuse")
    by_stage = {key: [] for key in ("shadow", "fog", "diffuse", "compose_hdr")}
    before_composition = {key: [] for key in inputs}
    checkpoints = {end: [] for _, end, _, _ in a["composition"]["diffuse_checkpoints"]}
    diffuse_probes = []
    diffuse_by_sun = {"lit_on_both": [], "visibility_within_two_codes": [], "visibility_differs": []}
    for x, y in cohort:
        hx, hy = x / 2 - 0.25, y / 2 - 0.25
        tx, ty = math.floor(hx), math.floor(hy)
        taps = ((tx, ty), (tx + 1, ty), (tx, ty + 1), (tx + 1, ty + 1))
        if any(pixel(side["class"], u, v) != 1028 for side in sides for u, v in taps):
            continue
        weights = []
        for native, side in zip((True, False), sides):
            maps = side["field"]["maps"]
            composition = side["composition"]
            depth = pixel(maps[3], x, y)
            z = 25000 / (25000 - 24999 * depth) if native else 1 / depth
            i = (1280 * y + x) * 4
            normal = sum(maps[2][3][i:i+3]) / 765
            scale = 2 / (z * math.tan(math.radians(25)))
            guides = []
            for u, v in taps:
                guide = pixel(composition["guide"], u, v)
                if native:
                    guide = (1 + 24999 * pixel(composition["depth"], u, v), guide)
                guides.append(guide)
            if not all(d > 0 for d, _ in guides):
                break
            tl, tr, bl, br = (abs(d - z) * scale + 4 * abs(n - normal) for d, n in guides)
            dx, dy = tl - br, bl - tr
            fx, fy = clamp(hx - tx + dx + dy), clamp(hy - ty + dx - dy)
            weights.append(((1-fx)*(1-fy), fx*(1-fy), (1-fx)*fy, fx*fy))
        if len(weights) != 2:
            continue

        def sample(image, w):
            values = [pixel(image, u, v) for u, v in taps]
            return tuple(sum(value * weight for value, weight in zip(axis, w)) for axis in zip(*values))

        for key in inputs:
            native = sample(a["composition"][key], weights[0])
            shared = sample(b["composition"][key], weights[0])
            viewer = sample(b["composition"][key], weights[1])
            by_stage[key].append((native, shared, viewer))
            before_composition[key].append((sample(a[key], weights[0]), native,
                                            sample(b[key], weights[1]), viewer,
                                            sample(b[key], weights[0])))
        native_sun, viewer_sun, _ = by_stage["shadow"][-1]
        diffuse = before_composition["diffuse"][-1]
        row = (diffuse[0], diffuse[4])
        if abs(native_sun[0] - viewer_sun[0]) <= 2:
            diffuse_by_sun["visibility_within_two_codes"].append(row)
        else:
            diffuse_by_sun["visibility_differs"].append(row)
        if min(native_sun[0], viewer_sun[0]) >= 254:
            diffuse_by_sun["lit_on_both"].append(row)
        previous = sample(a["diffuse"], weights[0])
        increment = [v - u for u, v in zip(previous, by_stage["diffuse"][-1][0])]
        diffuse_probes.append((max(increment), (x, y), increment))
        for _, end, image, _ in a["composition"]["diffuse_checkpoints"]:
            value = sample(image, weights[0])
            checkpoints[end].append((previous, value))
            previous = value
        by_stage["compose_hdr"].append(tuple(pixel(side["composition"]["hdr"], x, y)[:3] for side in sides))

    def differences(rows, lhs, rhs):
        delta = [[v - u for u, v in zip(row[lhs], row[rhs])] for row in rows]
        return {"signed_median": [statistics.median(axis) for axis in zip(*delta)],
                "mae": [statistics.mean(abs(v) for v in axis) for axis in zip(*delta)]}

    return {"samples": len(by_stage["compose_hdr"]),
            "receiver_samples": len(cohort),
            "diffuse_preshading_by_sun_visibility": {
                name: {"samples": len(rows), **differences(rows, 0, 1)}
                for name, rows in diffuse_by_sun.items() if rows
            },
            "events": [side["composition"]["event"] for side in sides],
            "native_diffuse_increase_probes": [
                {"xy": xy, "increment": rgb}
                for score, xy, rgb in sorted(diffuse_probes, reverse=True)[:4] if score > 0],
            "native_diffuse_write_groups": [
                {"group_first_event": first, "checkpoint_event": end, "draw": signature,
                 **differences(checkpoints[end], 0, 1)}
                for first, end, _, signature in a["composition"]["diffuse_checkpoints"]],
            "guide_layouts": [side["composition"]["guide"][:3] for side in sides],
            **{k: {"total": differences(by_stage[k], 0, 2),
                   "value_delta_at_native_weights": differences(by_stage[k], 0, 1),
                   "weight_delta_on_viewer_values": differences(by_stage[k], 1, 2),
                   "preshading_delta_at_native_weights": differences(before_composition[k], 0, 4),
                   "native_preshading_to_bound": differences(before_composition[k], 0, 1),
                   "viewer_preshading_to_bound": differences(before_composition[k], 2, 3)} for k in inputs},
            "compose_hdr": differences(by_stage["compose_hdr"], 0, 1)}


def compare_field_material(a, b):
    native = [image[3] for image in a["field"]["maps"]]
    viewer = [image[3] for image in b["field"]["maps"]]
    cohorts = {"same_depth": [], "same_depth_and_albedo": [], "same_gbuffer": []}
    material_errors = []
    x0, y0, x1, y1 = map(int, os.environ.get("BOTW_STAGE_FIELD_ROI", "120,100,1160,660").split(","))
    stride = int(os.environ.get("BOTW_STAGE_FIELD_STRIDE", "2"))
    if not (2 <= x0 < x1 <= 1278 and 2 <= y0 < y1 <= 718):
        raise ValueError("Field ROI must leave room for the four half-resolution guide taps")
    if stride < 1:
        raise ValueError("Field stride must be positive")
    for y in range(y0, y1, stride):
        for x in range(x0, x1, stride):
            index = 1280 * y + x
            if any(m[0][index * 2] != 4 or not m[2][index * 4 + 3] & 1 for m in (native, viewer)):
                continue
            offset = index * 4
            na, = struct.unpack_from("<f", native[3], offset)
            nb, = struct.unpack_from("<f", viewer[3], offset)
            if not (0 < na < 1 and 0 < nb < 1):
                continue
            za, zb = 25000.0 / (25000.0 - 24999.0 * na), 1.0 / nb
            if abs(za - zb) > 0.02:
                continue
            entry = (x, y)
            cohorts["same_depth"].append(entry)
            if max(abs(u-v) for u, v in zip(native[1][offset:offset+3], viewer[1][offset:offset+3])) > 2:
                continue
            cohorts["same_depth_and_albedo"].append(entry)
            normal = max(abs(u - v) for u, v in zip(native[2][offset:offset+3], viewer[2][offset:offset+3]))
            gloss = abs((native[2][offset+3] >> 2) - (viewer[2][offset+3] >> 2))
            metal = abs((native[1][offset+3] >> 2) - (viewer[1][offset+3] >> 2))
            flags_match = (native[1][offset+3] & 3) == (viewer[1][offset+3] & 3)
            material_errors.append((normal, gloss, metal, flags_match))
            if normal <= 3 and gloss <= 1 and metal == 0 and flags_match:
                cohorts["same_gbuffer"].append(entry)

    def summarize(points):
        if not points:
            return {"samples": 0}
        sa, sb = [[pixel(result["hdr"], x, y)[:3] for x, y in points] for result in (a, b)]
        delta = [[v-u for u, v in zip(ca, cb)] for ca, cb in zip(sa, sb)]
        axis_stat = lambda rows: [statistics.median(c) for c in zip(*rows)]
        # RGB red-blue contrast normalized by maximum channel. This responds
        # to chromatic changes while a pure exposure change leaves it fixed.
        def warmth(rgb):
            return (rgb[0] - rgb[2]) / max(1e-6, max(rgb))
        return {"samples": len(points),
                "native_hdr_median": axis_stat(sa),
                "viewer_hdr_median": axis_stat(sb),
                "signed_hdr_median": axis_stat(delta),
                "mae_hdr": [statistics.mean(abs(v) for v in axis) for axis in zip(*delta)],
                "signed_warmth_median": statistics.median(
                    warmth(cb) - warmth(ca) for ca, cb in zip(sa, sb))}

    errors = {
        "normal_max_channel_median_codes": statistics.median(s[0] for s in material_errors),
        "gloss_median_codes": statistics.median(s[1] for s in material_errors),
        "metal_median_codes": statistics.median(s[2] for s in material_errors),
        "normal_within_3": sum(s[0] <= 3 for s in material_errors),
        "gloss_within_1": sum(s[1] <= 1 for s in material_errors),
        "metal_exact": sum(s[2] == 0 for s in material_errors),
        "albedo_flags_exact": sum(s[3] for s in material_errors),
    } if material_errors else {}
    report = {"roi_xyxy": [x0, y0, x1, y1], "pixel_stride": stride,
            "events": [a["field"]["event"], b["field"]["event"]],
            "layouts": [[image[2] for image in result["field"]["maps"]] for result in (a, b)],
            "normal_gloss_examples": [
                {"xy": [x, y], "raw_bytes": [
                    list(m[2][(1280 * y + x) * 4:(1280 * y + x + 1) * 4])
                    for m in (native, viewer)]}
                for x, y in cohorts["same_depth_and_albedo"][::max(
                    1, len(cohorts["same_depth_and_albedo"]) // 8)][:8]],
            "depth_albedo_cohort_material_errors": errors,
            **{name: summarize(points) for name, points in cohorts.items()}}
    if field_lighting:
        report["composition"] = compare_composition(a, b, cohorts["same_gbuffer"])
    return report


def sky_overlay(replay, actions, textures, display_event, native):
    """Identify the pre-display depth-guided overlay and isolate one sky sample."""
    candidates = set()
    if not native:
        for tex in textures.values():
            if (tex.width, tex.height, tex.format.Name()) != (640, 360, "R16G16B16A16_FLOAT"):
                continue
            candidates.update(usage.eventId for usage in replay.GetUsage(tex.resourceId)
                              if usage.usage == rd.ResourceUsage.PS_Resource)
    for action in reversed(actions):
        if not native and action.eventId not in candidates:
            continue
        if (action.eventId >= display_event or (native and action.numIndices != 3)
                or not action.flags & rd.ActionFlags.Drawcall or not action.outputs):
            continue
        target = textures.get(action.outputs[0])
        if not target or (target.width, target.height) != (1280, 720):
            continue
        replay.SetFrameEvent(action.eventId, False)
        pipe = replay.GetPipelineState()
        shader = pipe.GetShaderReflection(stage)
        if not shader:
            continue
        inputs = {
            shader.readOnlyResources[r.access.index].name: textures[r.descriptor.resource]
            for r in pipe.GetReadOnlyResources(stage) if r.descriptor.resource in textures
        }
        if native:
            expected = {
                "textureUnitPS0": "R16G16B16A16_FLOAT",
                "textureUnitPS1": "R16_FLOAT",
                "textureUnitPS2": "R32_FLOAT",
            }
            if any(name not in inputs or inputs[name].format.Name() != fmt for name, fmt in expected.items()):
                continue
            blend = pipe.GetColorBlends()[0].colorBlend
            if (str(blend.source), str(blend.destination)) != ("BlendMultiplier.One", "BlendMultiplier.SrcAlpha"):
                continue
            source = target
        elif shader.entryPoint == "composite_overlay":
            source = next(t for t in inputs.values()
                          if t.width == 1280 and t.format.Name() == "R16G16B16A16_FLOAT")
        else:
            sizes = {(t.width, t.height, t.format.Name()) for t in inputs.values()}
            expected = {(640, 360, "R16G16B16A16_FLOAT"), (640, 360, "R32_FLOAT"),
                        (1280, 720, "R16_FLOAT")}
            if not expected.issubset(sizes):
                continue
            blend = pipe.GetColorBlends()[0].colorBlend
            if (str(blend.source), str(blend.destination)) != ("BlendMultiplier.One", "BlendMultiplier.SrcAlpha"):
                continue
            replay.SetFrameEvent(action.eventId, True)
            history = replay.PixelHistory(target.resourceId, 640, 45, rd.Subresource(0, 0, 0),
                                          rd.CompType.Typeless)
            mod = next(m for m in history if m.eventId == action.eventId and m.Passed())
            return {"event": action.eventId, "before": list(mod.preMod.col.floatValue)[:3],
                    "after": list(mod.postMod.col.floatValue)[:3]}

        def color(event, tex):
            replay.SetFrameEvent(event, True)
            data = bytes(replay.GetTextureData(tex.resourceId, rd.Subresource(0, 0, 0)))
            return pixel((tex.width, tex.height, tex.format.Name(), data), 640, 45)[:3]

        return {"event": action.eventId,
                "before": color(action.eventId - 1, source), "after": color(action.eventId, target)}
    raise RuntimeError("Depth-guided overlay draw not found")

def component(v,bits):
    e=v>>bits
    fraction = (v & ((1<<bits)-1)) / (1<<bits)
    return math.ldexp(fraction if e==0 else 1+fraction,-14 if e==0 else e-15)

def pixel(image,x,y):
    w,h,fmt,data=image
    stride=len(data)//(w*h)
    offset=(y*w+x)*stride
    if fmt=="R11G11B10_FLOAT":
        v=struct.unpack_from("<I",data,offset)[0]
        return (component(v&2047,6),component((v>>11)&2047,6),component(v>>22,5))
    if fmt=="R16G16B16A16_FLOAT":
        return struct.unpack_from("<4e",data,offset)
    if fmt in ("R32_FLOAT","D32"):
        return struct.unpack_from("<f",data,offset)[0]
    if fmt=="D16":
        return struct.unpack_from("<H",data,offset)[0]
    if fmt=="R8G8B8A8_UNORM":
        return tuple(data[offset:offset+4])
    if fmt=="R8_UNORM":
        return data[offset] / 255
    if fmt=="R32G32_FLOAT":
        return struct.unpack_from("<2f", data, offset)
    raise ValueError(fmt)

def compare(a,b,control=None):
    errors=[0.]*7
    adhoc_errors = {label: [0.0] * 2 for label in b.get("adhoc_ab", {})}
    adhoc_far_errors = {label: [0.0] * 4 for label in adhoc_errors}
    wetness_cases = {label: [0, 0, 0] for label in b.get("wetness_ab", {})}
    height_totals = [0.0] * 8
    wet_native = wet_renderer = wet_error = wet_active_union = wet_error_active = 0
    severe_shadow_tiles = Counter()
    severe_shadow_pixels = {}
    shadow_ranges={label:[0,0,0,0,0] for label in ("under_20m","20_to_120m","over_120m")}
    atmosphere_ranges = {label: [0.0] * 9 for label in shadow_ranges}
    ao_active=[0,0,0,0,0]
    common = {key: [0] * 8 for key in ("matched", "within_2cm")}
    common_far = [0.0] * 9
    classes = {"native_terrain":0,"both_terrain":0,"depth_matched":0}
    depth_points=((272,237),(236,188),(493,154))
    sample=[]
    matched_points=[]
    def safe_depth(x,y):
        if pixel(a["class"],x,y)!=1028 or pixel(b["class"],x,y)!=1028:
            return None
        z=1+24999*pixel(a["depth"],x,y)
        rev=pixel(b["depth"],2*x+match_corner[0],2*y+match_corner[1])
        if rev<=0:
            return None
        return z,1/rev
    for y in range(20,340):
        for x in range(20,620):
            if pixel(a["class"],x,y)!=1028:
                continue
            classes["native_terrain"]+=1
            if pixel(b["class"],x,y)!=1028:
                continue
            classes["both_terrain"]+=1
            z=safe_depth(x,y)
            if not z or abs(z[0]-z[1])>max(0.5,0.02*z[0]):
                continue
            classes["depth_matched"]+=1
            if check_ao:
                matched_points.append((x,y))
            ax,bx=pixel(a["expand"],x,y),pixel(b["expand"],x,y)
            shadow_delta=bx[0]-ax[0]
            if z[0] < 20.0 and abs(shadow_delta) >= 192:
                # Select candidates with close center depth in both corners.
                reverse_depth = pixel(b["depth"], 2*x, 2*y)
                even_depth_error = abs(1.0 / reverse_depth - z[0]) if reverse_depth > 0.0 else math.inf
                if even_depth_error < 0.2:
                    key = (x // 16, y // 16, "renderer_brighter" if shadow_delta > 0 else "renderer_darker")
                    severe_shadow_tiles[key] += 1
                    score = (abs(shadow_delta), -even_depth_error)
                    previous = severe_shadow_pixels.get(key)
                    if previous is None or score > previous[0]:
                        severe_shadow_pixels[key] = (score, [x, y, z[0], ax[0], bx[0]])
            distance_band = "under_20m" if z[0] < 20 else ("20_to_120m" if z[0] < 120 else "over_120m")
            bucket = shadow_ranges[distance_band]
            for j,v in enumerate((1,shadow_delta,abs(shadow_delta),ax[0],bx[0])):
                bucket[j]+=v
            if min(ax[2],bx[2])<255:
                for j,v in enumerate((1,abs(ax[2]-bx[2]),ax[2]<255,bx[2]<255,bx[2]-ax[2])):
                    ao_active[j]+=v
            as_,bs=pixel(a["shadow"],x,y),pixel(b["shadow"],x,y)
            if control and pixel(control["class"], x, y) == 1028:
                depth = pixel(control["depth"], 2*x + match_corner[0], 2*y + match_corner[1])
                control_dz = abs(1.0 / depth - z[0]) if depth > 0.0 else math.inf
                if control_dz <= max(0.5, 0.02*z[0]):
                    wet = pixel(control["shadow"], x, y)[1]
                    ao = pixel(control["expand"], x, y)[2]
                    tight = max(control_dz, abs(z[1] - z[0])) < 0.02
                    values = (1, abs(wet-as_[1]), abs(bs[1]-as_[1]), abs(ao-ax[2]),
                              abs(bx[2]-ax[2]), as_[1]>0, wet>0, bs[1]>0)
                    for i, value in enumerate(values):
                        common["matched"][i] += value
                        if tight:
                            common["within_2cm"][i] += value
                    if distance_band == "over_120m":
                        stock_tx = pixel(control["shadow"], x, y)[2]
                        fog = pixel(a["fog"], x, y)[:3]
                        stock_fog = pixel(control["fog"], x, y)[:3]
                        current_fog = pixel(b["fog"], x, y)[:3]
                        far_values = (1, abs(stock_tx - as_[2]), abs(bs[2] - as_[2]),
                                      *(abs(p - q) for p, q in zip(fog, stock_fog)),
                                      *(abs(p - q) for p, q in zip(fog, current_fog)))
                        for i, value in enumerate(far_values):
                            common_far[i] += value
            tx = bs[2] - as_[2]
            fog_signed = [v - u for u, v in zip(pixel(a["fog"], x, y)[:3], pixel(b["fog"], x, y)[:3])]
            if height_off:
                off_a, off_b = a["height_off"], b["height_off"]
                height_a = pixel(off_a["shadow"], x, y)[2] - as_[2]
                height_b = pixel(off_b["shadow"], x, y)[2] - bs[2]
                fog_a = pixel(a["fog"], x, y)[:3]
                fog_b = pixel(b["fog"], x, y)[:3]
                fog_clear_a = pixel(off_a["fog"], x, y)[:3]
                fog_clear_b = pixel(off_b["fog"], x, y)[:3]
                delta_a = [v - u for v, u in zip(fog_a, fog_clear_a)]
                delta_b = [v - u for v, u in zip(fog_b, fog_clear_b)]
                values = (height_a > 0, height_b > 0, height_a, height_b, abs(height_a - height_b),
                          sum(delta_a) / 3, sum(delta_b) / 3,
                          sum(abs(v - u) for v, u in zip(delta_a, delta_b)) / 3)
                for i, value in enumerate(values):
                    height_totals[i] += value
            for label, images in b.get("adhoc_ab", {}).items():
                trans_error = abs(pixel(images["shadow"], x, y)[2] - as_[2])
                original_fog = pixel(a["fog"], x, y)[:3]
                fog_error = [abs(v - u) for u, v in
                             zip(original_fog, pixel(images["fog"], x, y)[:3])]
                adhoc_errors[label][0] += trans_error
                adhoc_errors[label][1] += sum(fog_error) / 3
                if distance_band == "over_120m":
                    for k, value in enumerate((trans_error, *fog_error)):
                        adhoc_far_errors[label][k] += value
            for j, value in enumerate((1, tx, abs(tx), *fog_signed, *map(abs, fog_signed))):
                atmosphere_ranges[distance_band][j] += value
            wet_native += as_[1] > 0
            wet_renderer += bs[1] > 0
            wet_error += abs(as_[1]-bs[1])
            for label, images in b.get("wetness_ab", {}).items():
                candidate = pixel(images["shadow"], x, y)[1]
                case = wetness_cases[label]
                case[0] += candidate > 0
                case[1] += max(as_[1], candidate) > 0
                case[2] += abs(candidate - as_[1])
            if max(as_[1], bs[1]) > 0:
                wet_active_union += 1
                wet_error_active += abs(as_[1]-bs[1])
            samples=[abs(ax[0]-bx[0]),abs(ax[2]-bx[2]),abs(as_[0]-bs[0]),abs(as_[2]-bs[2])]
            for stage in ("fog","diffuse","hdr"):
                nx,ny=(2*x+1,2*y+1) if stage=="hdr" else (x,y)
                samples.append(sum(abs(v-w) for v,w in zip(pixel(a[stage],nx,ny)[:3],pixel(b[stage],nx,ny)[:3]))/3)
            for i,value in enumerate(samples):
                errors[i]+=value
    for x,y in depth_points:
        sample.append({"xy":[x,y],"depth":safe_depth(x,y),"native_fog":pixel(a["fog"],x,y),"host_fog":pixel(b["fog"],x,y)})
    keys=("expand_red_codes","ao_blue_codes","preshade_shadow_red_codes","transmission_codes","fog_rgb","diffuse_rgb","display_input_hdr_rgb")
    n=classes["depth_matched"]
    assert n>0,classes
    report = {"events":{side:{k:v for k,v in data.items() if k.endswith("_event")} for side,data in (("original",a),("renderer",b))},
            "layouts": {side:{k:v[:3] for k,v in data.items() if isinstance(v, tuple) and len(v) == 4} for side,data in (("original",a),("renderer",b))},
            "coverage":classes,"mean_abs":dict(zip(keys,[v/n for v in errors])),
            "shadow_by_distance":{k:{"samples":n,"signed_codes":sg/n,"mean_abs_codes":ma/n,"original_mean":oa/n,"renderer_mean":ob/n} for k,(n,sg,ma,oa,ob) in shadow_ranges.items() if n},
            "atmosphere_by_distance": {
                key: {"samples": int(values[0]), "transmittance_signed_codes": values[1] / values[0],
                      "transmittance_mae_codes": values[2] / values[0],
                      "fog_signed_rgb": [v / values[0] for v in values[3:6]],
                      "fog_mae_rgb": [v / values[0] for v in values[6:9]]}
                for key, values in atmosphere_ranges.items() if values[0]
            },
            "ao_active_union":{"samples":ao_active[0],"mean_abs_codes":ao_active[1]/max(1,ao_active[0]),"original_active":ao_active[2],"renderer_active":ao_active[3],"signed_codes":ao_active[4]/max(1,ao_active[0])},
            "fog_points":sample,
            "sky_hdr_at_640_45":[pixel(a["hdr"],640,45),pixel(b["hdr"],640,45)],
            "sky_overlay": {"original": a.get("sky_overlay"), "renderer": b.get("sky_overlay")},
            "wetness": {"active_native": wet_native, "active_renderer": wet_renderer,
                        "mean_abs_codes": wet_error/n, "active_union": wet_active_union,
                        "active_union_mean_abs_codes": wet_error_active/max(1, wet_active_union)}}

    report["severe_near_shadow"] = {
        "samples": sum(severe_shadow_tiles.values()),
        "top_tiles": [
            {"half_tile_origin": [tx * 16, ty * 16], "direction": direction,
             "samples": count, "checkpoint_xy_z_native_renderer": severe_shadow_pixels[tx, ty, direction][1]}
            for (tx, ty, direction), count in severe_shadow_tiles.most_common(6)
        ],
    }
    if check_ao:
        report["ao_depth_replay"] = compare_ao(a, b, matched_points)
        report["native_shadow_projection"] = a["shadow_projection"]
    if match_field:
        report["full_resolution_field_material"] = compare_field_material(a, b)
    if control:
        report["common_depth_cohort"] = {}
        for cohort, values in common.items():
            count, wet_control, wet_current, ao_control, ao_current, active_native, active_control, active_current = values
            if count:
                report["common_depth_cohort"][cohort] = {
                    "samples": count,
                    "wetness_mae_codes": {"control": wet_control / count, "current": wet_current / count},
                    "ao_mae_codes": {"control": ao_control / count, "current": ao_current / count},
                    "wet_pixels": {"original": active_native, "control": active_control, "current": active_current},
                }
        count = common_far[0]
        if count:
            report["common_atmosphere_over_120m"] = {
                "samples": int(count),
                "transmittance_mae_codes": {"control": common_far[1] / count,
                                            "current": common_far[2] / count},
                "fog_rgb_mae": {"control": [v / count for v in common_far[3:6]],
                                "current": [v / count for v in common_far[6:9]]},
            }
    if capture_preshading_bindings:
        report["preshading_bindings"] = {
            "original": a["preshading_bindings"], "renderer": b["preshading_bindings"]}
    if adhoc_errors:
        report["adhoc_ab"] = {label: {"transmittance_mae_codes": tx / n, "fog_rgb_mae": fog / n}
                              for label, (tx, fog) in adhoc_errors.items()}
        far_count = shadow_ranges["over_120m"][0]
        if far_count:
            report["adhoc_ab_over_120m"] = {
                label: {"samples": far_count, "transmittance_mae_codes": tx / far_count,
                        "fog_rgb_mae": [value / far_count for value in rgb]}
                for label, (tx, *rgb) in adhoc_far_errors.items()
            }
    if wetness_cases:
        report["wetness_ab"] = {
            label: {"active_native": wet_native, "active_renderer": active,
                    "active_union": union, "mean_abs_codes": error / n}
            for label, (active, union, error) in wetness_cases.items()
        }
    if height_off:
        keys = ("native_active", "viewer_active", "native_transmission_loss", "viewer_transmission_loss",
                "transmission_loss_mae", "native_fog_mean", "viewer_fog_mean", "fog_rgb_mae")
        report["height_component"] = dict(zip(
            keys, height_totals[:2] + [value / n for value in height_totals[2:]]))
        report["height_component"]["native_noise_binding"] = a["height_noise"]
    return report


def encode_snapshot(data):
    if isinstance(data, bytes):
        return {"bytes": base64.b64encode(data).decode("ascii")}
    if isinstance(data, tuple):
        return {"tuple": [encode_snapshot(value) for value in data]}
    if isinstance(data, dict):
        return {key: encode_snapshot(value) for key, value in data.items()}
    if isinstance(data, list):
        return [encode_snapshot(value) for value in data]
    return data


def decode_snapshot(data):
    if isinstance(data, dict):
        if list(data) == ["bytes"]:
            return base64.b64decode(data["bytes"], validate=True)
        if list(data) == ["tuple"]:
            return tuple(decode_snapshot(value) for value in data["tuple"])
        return {key: decode_snapshot(value) for key, value in data.items()}
    if isinstance(data, list):
        return [decode_snapshot(value) for value in data]
    return data


with (out/(report_name+".log")).open("w",encoding="utf-8",buffering=1) as log:
    sys.stdout=sys.stderr=log
    try:
        report={}
        capture_pattern = os.environ.get("BOTW_RENDERER_CAPTURE_PATTERN", "renderer-paired-%d_capture.rdc")
        paths = json.loads(os.environ.get("BOTW_STAGE_PAIRS", "{}"))
        frames = tuple(int(value) for value in os.environ.get("BOTW_DAY_NIGHT_FRAMES", "4188,12902").split(","))
        snapshot = os.environ.get("BOTW_STAGE_SNAPSHOT")
        control_path = os.environ.get("BOTW_STAGE_CONTROL_SNAPSHOT")
        assert snapshot in (None, "original", "renderer", "compare"), snapshot
        assert not (snapshot and native_bindings_only), "snapshot excludes native-bindings-only mode"
        assert not control_path or (snapshot == "compare" and len(frames) == 1)
        for frame in frames:
            snapshot_paths = {side: out / f"stage-{frame}-{side}.json" for side in ("original", "renderer")}
            if snapshot == "compare":
                data = [decode_snapshot(json.loads(path.read_text(encoding="utf-8")))
                        for path in snapshot_paths.values()]
                control = (decode_snapshot(json.loads(Path(control_path).read_text(encoding="utf-8")))
                           if control_path else None)
                report[frame] = compare(*data, control=control)
                print(frame, json.dumps(report[frame]))
                continue
            data = []
            inputs = []
            if snapshot != "renderer":
                inputs.append((True, next(reference.glob("*frame%d.rdc" % frame))))
            if not native_bindings_only and snapshot != "original":
                inputs.append((False, out / paths.get(str(frame), capture_pattern % frame)))
            for native,path in inputs:
                cap=rd.OpenCaptureFile()
                c=None
                try:
                    assert cap.OpenFile(str(path),"",None)==rd.ResultCode.Succeeded
                    status,c=cap.OpenCapture(rd.ReplayOptions(),None)
                    assert status==rd.ResultCode.Succeeded,status
                    if native_bindings_only:
                        c.SetFrameEvent(original_events[frame][1], True)
                        data.append(preshading_bindings(c, c.GetPipelineState(), frame, native))
                    else:
                        data.append(read_replay(c,frame,native))
                    print(frame,path.name,"exported")
                finally:
                    if c: c.Shutdown()
                    cap.Shutdown()
            if snapshot:
                snapshot_paths[snapshot].write_text(json.dumps(encode_snapshot(data[0])), encoding="utf-8")
                continue
            report[frame] = data[0] if native_bindings_only else compare(*data)
            print(frame,json.dumps(report[frame]))
        if report:
            (out/(report_name+".json")).write_text(json.dumps(report,indent=2),encoding="utf-8")
    except Exception:
        traceback.print_exc()
        sys.exit(1)
    sys.exit(0)

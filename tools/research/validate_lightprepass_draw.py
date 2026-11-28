"""Read frame 4188's two Diffuse layers across the selected additive draw."""
import json
import os
import struct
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
    return result


def snapshot(replay, event, resource, layers):
    replay.SetFrameEvent(event, True)
    return [bytes(replay.GetTextureData(resource, rd.Subresource(0, layer, 0))) for layer in layers]


def report(replay, out):
    replay.SetFrameEvent(12706, True)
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
    for item in pipe.GetReadOnlyResources(stage):
        image = textures.get(item.descriptor.resource)
        if image:
            bindings.append([ref.readOnlyResources[item.access.index].name, image.width,
                             image.height, image.arraysize, image.format.Name()])
    shader = pipe.GetShader(stage)
    shader_bytes = bytes(ref.rawBytes)
    if shader_bytes:
        (out / "lightprepass-e12706-local.spv").write_bytes(shader_bytes)

    before = snapshot(replay, 12704, tex.resourceId, layers)
    after = snapshot(replay, 12706, tex.resourceId, layers)
    offset = (223 * tex.width + 429) * 4
    stats = {str(i): {**compare(a, b, tex.width, 360),
                      "probe_xy": [429, 223],
                      "probe_rgb_before_after": [rgb(struct.unpack_from("<I", data, offset)[0])
                                                 for data in (a, b)]}
             for i, (a, b) in enumerate(zip(before, after))}
    output = {"frame": 4188, "events": [12704, 12706], "blend_rgb": blend_rgb,
              "pixel_shader": str(shader), "pixel_shader_inputs": bindings, "layers": stats}
    if os.environ.get("BOTW_LIGHTPREPASS_AB") == "1":
        output["shader_variant_ab"] = variant_ab(replay, shader, tex.resourceId, layers)
    return output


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
with (out / "lightprepass-e12706.log").open("w", encoding="utf-8") as log:
    capture = rd.OpenCaptureFile()
    replay = None
    try:
        path = next(Path(os.environ["BOTW_DAY_NIGHT_DIR"]).glob("*frame4188.rdc"))
        assert capture.OpenFile(str(path), "", None) == rd.ResultCode.Succeeded
        status, replay = capture.OpenCapture(rd.ReplayOptions(), None)
        assert status == rd.ResultCode.Succeeded, status
        result = report(replay, out)
        (out / "lightprepass-e12706.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        print("Compared both Diffuse layers", file=log)
    except Exception:
        traceback.print_exc(file=log)
    finally:
        if replay:
            replay.Shutdown()
        capture.Shutdown()

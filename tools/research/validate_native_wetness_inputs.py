"""Run in qrenderdoc with BOTW_WEATHER_ROOT or BOTW_WETNESS_CAPTURE.

Writes binding metadata, local mip bytes and optional class-4 A/B to BOTW_FOG_OUT.
Set BOTW_WETNESS_BINDINGS_ONLY=1 to skip shader replacement.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import traceback

import renderdoc as rd


OUT = Path(os.environ["BOTW_FOG_OUT"])
FRAME = 85916
EXPAND = 9273
PRESHADE = 10343
PS = rd.ShaderStage.Pixel
STOCK_SHA = "b3d503f01fd0f3f7a40393b3098b3f68c56d308c80376a1e3b10bd603924d970"
SAMPLE_DSQ = (
    "R5i.z = floatBitsToInt(textureLod(textureUnitPS12, intBitsToFloat(R5i.xz), 0.0).x);"
)
SAMPLE_MASK = (
    "ivec2 _356 = floatBitsToInt(texture(textureUnitPS15, intBitsToFloat(R0i.xy)).xy);"
)
WET_MASK = "float param_304 = -intBitsToFloat(R21i.y);"


def binding_data(replay, binding):
    return bytes(replay.GetTextureData(
        binding.resource, rd.Subresource(binding.firstMip, binding.firstSlice, 0)
    ))


def sampler_info(replay, item):
    access = item.access
    region = rd.DescriptorRange()
    region.offset, region.count, region.descriptorSize = access.byteOffset, 1, access.byteSize
    sample, = replay.GetSamplerDescriptors(access.descriptorStore, [region])
    fields = ("addressU", "addressV", "minLOD", "maxLOD", "mipBias", "lodBias")
    return {"address_lod": {
        field: str(getattr(sample, field)) for field in fields if hasattr(sample, field)
    }, "filter": {
        field: str(getattr(sample.filter, field)) for field in ("minify", "magnify", "mip")
    }}


def summarize(values):
    if not values:
        return {"count": 0}
    return {
        "count": len(values),
        "nonzero": sum(x != 0 for x in values),
        "min": min(values),
        "max": max(values),
        "mean": sum(values) / len(values),
    }


def direct_stats(raw, format_name, extent):
    codecs = {
        "R8_UNORM": ("B", 1, 255),
        "R8G8_UNORM": ("B", 2, 255),
        "R8G8B8A8_UNORM": ("B", 4, 255),
        "R16_UNORM": ("H", 1, 65535),
        "R16_FLOAT": ("e", 1, 1),
        "R32_FLOAT": ("f", 1, 1),
        "D16": ("H", 1, 65535),
        "D32": ("f", 1, 1),
    }
    if format_name not in codecs:
        return None
    code, count, normalization = codecs[format_name]
    codec = struct.Struct("<" + code * count)
    if len(raw) != extent[0] * extent[1] * codec.size:
        return None
    channels = list(zip(*codec.iter_unpack(raw)))
    return [summarize([v / normalization for v in channel]) for channel in channels]


def inspect_binding(replay, pipe, reflection, textures, name):
    item = next(x for x in pipe.GetReadOnlyResources(PS)
                if reflection.readOnlyResources[x.access.index].name == name)
    desc = item.descriptor
    tex = textures[desc.resource]
    raw = binding_data(replay, desc)
    extent = (max(1, tex.width >> desc.firstMip), max(1, tex.height >> desc.firstMip))
    (OUT / (name + ".bin")).write_bytes(raw)
    metadata = {
        "resource": str(desc.resource),
        "extent": extent,
        "format": desc.format.Name() if hasattr(desc, "format") else tex.format.Name(),
        "storage_format": tex.format.Name(),
        "first_mip": desc.firstMip,
        "mip_count": tex.mips,
        "first_slice": desc.firstSlice,
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "raw_channels": direct_stats(raw, tex.format.Name(), extent),
    }
    if name == "textureUnitPS0":
        metadata["mip_readbacks"] = []
        for mip in range(desc.firstMip, tex.mips):
            level = bytes(replay.GetTextureData(
                desc.resource, rd.Subresource(mip, desc.firstSlice, 0),
            ))
            (OUT / f"{name}-mip{mip}.bin").write_bytes(level)
            metadata["mip_readbacks"].append({
                "level": mip,
                "extent": [max(1, tex.width >> mip), max(1, tex.height >> mip)],
                "bytes": len(level),
                "sha256": hashlib.sha256(level).hexdigest(),
            })
    for field in dir(desc):
        if "swizzle" in field.lower():
            value = getattr(desc, field)
            try:
                metadata[field] = [str(component) for component in value]
            except TypeError:
                continue
    try:
        sampler = next((x for x in pipe.GetSamplers(PS)
                        if reflection.samplers[x.access.index].name == name), item)
        metadata["sampler"] = sampler_info(replay, sampler)
    except Exception as error:
        metadata["sampler_query_error"] = str(error)
    return metadata


def replace_once(code, old, new):
    assert code.count(old) == 1, old
    return code.replace(old, new, 1)


def compare(replay, pipe, reflection, target, cohort, stock):
    raw_code = bytes(reflection.rawBytes)
    assert hashlib.sha256(raw_code).hexdigest() == STOCK_SHA, "unexpected native PS variant"
    source = subprocess.check_output(
        [os.environ.get("BOTW_SPIRV_CROSS", "spirv-cross"), "-", "--vulkan-semantics"],
        input=raw_code,
    ).decode("utf-8")
    original = pipe.GetShader(PS)

    def snapshot(code):
        shader, errors = replay.BuildTargetShader(
            "main", rd.ShaderEncoding.GLSL, code.encode("utf-8"),
            rd.ShaderCompileFlags(), PS,
        )
        assert shader != rd.ResourceId.Null(), errors
        replay.ReplaceResource(original, shader)
        try:
            replay.SetFrameEvent(PRESHADE, True)
            return binding_data(replay, target)
        finally:
            replay.RemoveReplacement(original)
            replay.FreeTargetResource(shader)
            replay.SetFrameEvent(PRESHADE, True)
            assert binding_data(replay, target) == stock, "restoration differs from stock"

    assert snapshot(source) == stock, "translated shader round trip differs from stock"
    no_inner = snapshot(replace_once(source, WET_MASK, "float param_304 = 0.0;"))
    probe = replace_once(source, SAMPLE_MASK, SAMPLE_MASK +
                         "\n    float wetAuditInner = intBitsToFloat(_356.y);")
    probe = replace_once(probe, SAMPLE_DSQ, SAMPLE_DSQ +
                         "\n    float wetAuditDsq = intBitsToFloat(R5i.z);")
    output = re.findall(r"\bpassPixelColor0 = vec4\([^\n]*\);", probe)
    assert len(output) == 1
    probe = replace_once(probe, output[0], """
    uint wetAuditPacked = uint(round(clamp(wetAuditDsq, 0.0, 1.0) * 65535.0));
    passPixelColor0 = vec4(
        float(wetAuditPacked >> 8u) / 255.0,
        clamp(wetAuditInner, 0.0, 1.0),
        float(wetAuditPacked & 255u) / 255.0,
        197.0 / 255.0);
""")
    inputs = snapshot(probe)
    # Keep only fragments actually written by the PS.
    total_class4 = len(cohort)
    cohort = [i for i in cohort if inputs[i + 3] == 197]
    assert cohort, "the probe did not write any classified class-4 fragments"
    (OUT / "85916-class4-probe.rgba8").write_bytes(inputs)
    (OUT / "85916-shadow-stock.rgba8").write_bytes(stock)
    (OUT / "85916-shadow-no-inner.rgba8").write_bytes(no_inner)
    delta = [no_inner[i + 1] - stock[i + 1] for i in cohort]
    pulse_sample = ("R16i.y = floatBitsToInt(texture(textureUnitPS0, "
                    "intBitsToFloat(R17i.xz), intBitsToFloat(R17i.w)).x);")
    noise = replace_once(source, pulse_sample, pulse_sample + """
    vec2 wetAuditUv = intBitsToFloat(R17i.xz);
    vec4 wetAuditNoise = vec4(
        textureLod(textureUnitPS0, wetAuditUv, 0.0).r,
        textureLod(textureUnitPS0, wetAuditUv, 1.0).r,
        textureLod(textureUnitPS0, wetAuditUv, 2.0).r,
        intBitsToFloat(R16i.y));
""")
    noise = replace_once(noise, output[0], "passPixelColor0 = wetAuditNoise;")
    noise_samples = snapshot(noise)
    (OUT / "85916-wetness-noise-samples.rgba8").write_bytes(noise_samples)
    noise_pairs = {"lod0_lod1": (0, 1), "lod1_lod2": (1, 2), "implicit_lod1": (3, 1)}
    coarse_noise = replace_once(noise, "passPixelColor0 = wetAuditNoise;", """
    passPixelColor0 = vec4(
        textureLod(textureUnitPS0, wetAuditUv, 3.0).r,
        textureLod(textureUnitPS0, wetAuditUv, 4.0).r,
        textureLod(textureUnitPS0, wetAuditUv, 5.0).r,
        textureLod(textureUnitPS0, wetAuditUv, 6.0).r);
""")
    coarse_samples = snapshot(coarse_noise)
    (OUT / "85916-wetness-noise-coarse.rgba8").write_bytes(coarse_samples)
    noise_diffs = {
        name: summarize([abs(noise_samples[i + a] - noise_samples[i + b]) for i in cohort])
        for name, (a, b) in noise_pairs.items()
    }
    noise_diffs["implicit_lod2"] = summarize(
        [abs(noise_samples[i + 3] - noise_samples[i + 2]) for i in cohort])
    noise_diffs.update({
        f"implicit_lod{lod}": summarize([
            abs(noise_samples[i + 3] - coarse_samples[i + channel]) for i in cohort
        ])
        for channel, lod in enumerate(range(3, 7))
    })
    gate_sample = "R9i.w = floatBitsToInt(mul_nonIEEE(param_66, param_67) + intBitsToFloat(PV1i.w));"
    gate = replace_once(source, gate_sample, gate_sample + """
    float wetAuditWorldY = intBitsToFloat(R11i.y);
    float wetAuditNormal = intBitsToFloat(R126i.y) * 0.5 + 0.5;
    float wetAuditFlag = intBitsToFloat(R126i.z);
    float wetAuditW = clamp(intBitsToFloat(R9i.w), 0.0, 1.0);
""")
    gate = replace_once(gate, output[0], """
    uint wetAuditPackedY = uint(round(clamp((wetAuditWorldY - 256.0) / 128.0, 0.0, 1.0) * 65535.0));
    passPixelColor0 = vec4(float(wetAuditPackedY >> 8u) / 255.0,
                          float(wetAuditPackedY & 255u) / 255.0,
                          wetAuditNormal, wetAuditFlag);
""")
    (OUT / "85916-wetness-gate-receiver.rgba8").write_bytes(snapshot(gate))
    gate_output = re.findall(r"passPixelColor0 = vec4\(float\(wetAuditPackedY.*?;", gate, re.S)
    assert len(gate_output) == 1
    gate = replace_once(gate, gate_output[0], "passPixelColor0 = vec4(wetAuditW, 0.0, 0.0, 1.0);")
    (OUT / "85916-wetness-gate-w.rgba8").write_bytes(snapshot(gate))
    return {
        "classified_pixels": total_class4,
        "sampled_class4_pixels": len(cohort),
        "sampled_indoor_u8": summarize([inputs[i + 1] for i in cohort]),
        "sampled_dsq_u16": summarize([inputs[i] * 256 + inputs[i + 2] for i in cohort]),
        "stock_shadow_g": summarize([stock[i + 1] for i in cohort]),
        "no_inner_shadow_g": summarize([no_inner[i + 1] for i in cohort]),
        "no_inner_shadow_g_delta": summarize(delta),
        "noise_sample_absolute_differences_u8": noise_diffs,
        "newly_wet": sum(stock[i + 1] == 0 and no_inner[i + 1] != 0 for i in cohort),
        "non_green_channel_changes": sum(
            any(stock[i + c] != no_inner[i + c] for c in (0, 2, 3)) for i in cohort
        ),
    }


def inspect(replay):
    textures = {t.resourceId: t for t in replay.GetTextures()}
    replay.SetFrameEvent(EXPAND, True)
    classification = replay.GetPipelineState().GetDepthTarget()
    classes = binding_data(replay, classification)
    class_tex = textures[classification.resource]
    assert class_tex.format.Name() == "D16"
    replay.SetFrameEvent(PRESHADE, True)
    pipe = replay.GetPipelineState()
    reflection = pipe.GetShaderReflection(PS)
    report = {
        "frame": FRAME,
        "event": PRESHADE,
        "bindings": {name: inspect_binding(replay, pipe, reflection, textures, name)
                     for name in ("textureUnitPS0", "textureUnitPS12", "textureUnitPS15")},
    }
    (OUT / "85916-native-wetness.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    if os.environ.get("BOTW_WETNESS_BINDINGS_ONLY") != "1":
        target = pipe.GetOutputTargets()[0]
        texture = textures[target.resource]
        assert texture.format.Name() == "R8G8B8A8_UNORM"
        assert texture.width == class_tex.width == 640 and texture.height >= 360
        assert len(classes) >= 640 * 360 * 2
        cohort = [4 * i for i, (code,) in enumerate(struct.iter_unpack("<H", classes[:640*360*2]))
                  if code == 1028]
        assert cohort
        stock = binding_data(replay, target)
        report["ab"] = compare(replay, pipe, reflection, target, cohort, stock)
    return report


def run():
    override = os.environ.get("BOTW_WETNESS_CAPTURE")
    path = Path(override) if override else next(
        Path(os.environ["BOTW_WEATHER_ROOT"]).glob("*frame85916.rdc"))
    file = rd.OpenCaptureFile()
    replay = None
    try:
        assert file.OpenFile(str(path), "", None) == rd.ResultCode.Succeeded
        status, replay = file.OpenCapture(rd.ReplayOptions(), None)
        assert status == rd.ResultCode.Succeeded, status
        return inspect(replay)
    finally:
        if replay:
            replay.Shutdown()
        file.Shutdown()


if __name__ == "__main__":
    with (OUT / "85916-native-wetness.log").open("w", encoding="utf-8", buffering=1) as log:
        sys.stdout = sys.stderr = log
        try:
            report = run()
            (OUT / "85916-native-wetness.json").write_text(
                json.dumps(report, indent=2), encoding="utf-8")
            print(json.dumps(report, indent=2))
        except Exception:
            traceback.print_exc()
            sys.exit(1)
        sys.exit(0)

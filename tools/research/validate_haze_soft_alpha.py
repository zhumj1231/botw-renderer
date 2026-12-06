"""Separate native haze material opacity and soft depth fade on a fixed fragment set.

Set BOTW_HAZE_RDC to the local 85916 capture and BOTW_HAZE_DIAG_ROOT
to an output directory containing field-haze-ps302.glsl, disassembled
from the byte-verified Cemu fragment module using SPIRV-Cross.
Set BOTW_FIELD_HAZE_NATIVE_EVENT to use another draw of the same module.
Set BOTW_FIELD_HAZE_EXPORT_COUNT=1 to export surviving fragment counts.
Set BOTW_FIELD_HAZE_EXPORT_FACTORS=1 to export the two opacity factors
and their product for surviving fragments.
Set BOTW_FIELD_HAZE_EXPORT_MATERIAL=1 to split the material factor into
color alpha and sampled texture alpha.
Set BOTW_FIELD_HAZE_EXPORT_UV_RAMPS=1 to export wrapped U/V ramps and
the individual alpha read for each slot after unchanged stock discard.
"""

from pathlib import Path
import hashlib, json, os, subprocess, sys, traceback
import renderdoc as rd

root = Path(os.environ["BOTW_HAZE_DIAG_ROOT"])
report = root / "native-soft-alpha-components.json"
eid = int(os.environ.get("BOTW_FIELD_HAZE_NATIVE_EVENT", "13504"))
cap = rd.OpenCaptureFile()
replay = None
try:
    assert cap.OpenFile(os.environ["BOTW_HAZE_RDC"], "", None) == rd.ResultCode.Succeeded
    status, replay = cap.OpenCapture(rd.ReplayOptions(), None)
    assert status == rd.ResultCode.Succeeded, status
    replay.SetFrameEvent(eid, True)
    pipe = replay.GetPipelineState()
    render_target = pipe.GetOutputTargets()[0].resource
    target = next(t for t in replay.GetTextures() if t.resourceId == render_target)
    assert target.format.Name() == "R16G16B16A16_FLOAT", target.format.Name()
    blend = pipe.GetColorBlends()[0]
    assert (str(blend.colorBlend.source), str(blend.colorBlend.destination)) == (
        "BlendMultiplier.SrcAlpha", "BlendMultiplier.One")
    src_shader = pipe.GetShader(rd.ShaderStage.Pixel)
    reflection = pipe.GetShaderReflection(rd.ShaderStage.Pixel)
    claimed = hashlib.sha256(bytes(reflection.rawBytes)).hexdigest()
    assert claimed == "feef994b4a450ef8af9e2759ed522f75891960008e1a7629a811e24848e1ff4f"
    source_path = root / "field-haze-ps302.glsl"
    if not source_path.is_file() and os.environ.get("BOTW_SPIRV_CROSS"):
        source = subprocess.check_output([os.environ["BOTW_SPIRV_CROSS"], "-", "--version", "450", "--vulkan-semantics"],
                                         input=bytes(reflection.rawBytes)).decode("utf-8").replace("\r\n", "\n")
        source_path.write_text(source, encoding="utf-8")
    else:
        source = source_path.read_text(encoding="utf-8")
    assignment = "passPixelColor0 = vec4(R4f.x, R4f.y, R4f.z, R4f.w);"
    assert source.count(assignment) == 1

    def read():
        replay.SetFrameEvent(eid, True)
        data = bytes(replay.GetTextureData(render_target, rd.Subresource(0, 0, 0)))
        assert len(data) == target.width * target.height * 8
        return data

    def replace(s):
        shader, log = replay.BuildTargetShader(
            "main", rd.ShaderEncoding.GLSL, s.encode(), rd.ShaderCompileFlags(), rd.ShaderStage.Pixel)
        assert shader != rd.ResourceId.Null(), log
        replay.ReplaceResource(src_shader, shader)
        try:
            return read()
        finally:
            replay.RemoveReplacement(src_shader)
            replay.FreeTargetResource(shader)

    stock = read()
    assert stock == replace(source)
    values = {
        "dropout": "#version 450\nvoid main() { discard; }",
        "full_alpha": source.replace(assignment, "passPixelColor0 = vec4(vec3(1.0), R4f.w);"),
        "texture_alpha": source.replace(assignment, "passPixelColor0 = vec4(vec3(1.0), R3f.x * R1f.w);"),
    }
    if os.environ.get("BOTW_FIELD_HAZE_EXPORT_COUNT") == "1":
        values = {"dropout": values["dropout"],
                  "fragment_count": source.replace(assignment, "passPixelColor0 = vec4(1.0);")}
    elif os.environ.get("BOTW_FIELD_HAZE_EXPORT_FACTORS") == "1":
        values = {"dropout": values["dropout"], "factors": source.replace(
            assignment, "passPixelColor0 = vec4(R3f.x, R1f.w, R3f.x * R1f.w, 1.0);")}
    elif os.environ.get("BOTW_FIELD_HAZE_EXPORT_MATERIAL") == "1":
        values = {"dropout": values["dropout"], "material": source.replace(
            assignment, "passPixelColor0 = vec4(passParameterSem0.w * passParameterSem1.w, R127f.y, R1f.w, 1.0);")}
    elif os.environ.get("BOTW_FIELD_HAZE_EXPORT_UV_RAMPS") == "1":
        first_sample = "R3f.w = texture(textureUnitPS0, R5f.xy).w;"
        second_sample = "R5f.z = texture(textureUnitPS1, R5f.zw).w;"
        sample_pair = first_sample + "\n    " + second_sample
        assert source.count(sample_pair) == 1
        diagnostic = source.replace(
            sample_pair,
            "vec4 diag_uv = R5f;\n    " + sample_pair +
            "\n    vec2 diag_alpha = vec2(R3f.w, R5f.z);",
        )
        values = {"dropout": values["dropout"]}
        for name, components, alpha in (("uv_slot0", "xy", "x"), ("uv_slot1", "zw", "y")):
            values[name] = diagnostic.replace(assignment,
                f"passPixelColor0 = vec4(fract(diag_uv.{components}), diag_alpha.{alpha}, 1.0);")
    hashes = {}
    for name, shader in values.items():
        data = replace(shader)
        (root / f"native-soft-{name}.rgba16f").write_bytes(data)
        hashes[name] = hashlib.sha256(data).hexdigest()
    assert read() == stock
    report.write_text(json.dumps({"event": eid, "native_sha256": claimed,
                                  "stock_sha256": hashlib.sha256(stock).hexdigest(), "hashes": hashes,
                                  "roundtrip_and_restore": True, "size": [target.width, target.height], "outputs": list(values)}, indent=2))
except Exception:
    report.with_suffix(".log").write_text(traceback.format_exc())
    import sys
    sys.exit(1)
finally:
    if replay:
        replay.Shutdown()
    cap.Shutdown()

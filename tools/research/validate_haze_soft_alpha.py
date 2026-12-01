"""Separate native haze material opacity and soft depth fade on a fixed fragment set.

Set BOTW_HAZE_RDC to the local 85916 capture and BOTW_HAZE_DIAG_ROOT
to an output directory containing field-haze-ps302.glsl, disassembled
from the byte-verified Cemu fragment module using SPIRV-Cross.
Set BOTW_FIELD_HAZE_NATIVE_EVENT to use another draw of the same module.
"""

from pathlib import Path
import hashlib, json, os, sys, traceback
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
    src_shader = pipe.GetShader(rd.ShaderStage.Pixel)
    reflection = pipe.GetShaderReflection(rd.ShaderStage.Pixel)
    claimed = hashlib.sha256(bytes(reflection.rawBytes)).hexdigest()
    assert claimed == "feef994b4a450ef8af9e2759ed522f75891960008e1a7629a811e24848e1ff4f"
    source = (root / "field-haze-ps302.glsl").read_text()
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
    for name, shader in values.items():
        (root / f"native-soft-{name}.rgba16f").write_bytes(replace(shader))
    assert read() == stock
    report.write_text(json.dumps({"event": eid, "native_sha256": claimed,
                                  "roundtrip_and_restore": True, "size": [target.width, target.height], "outputs": list(values)}, indent=2))
except Exception:
    report.with_suffix(".log").write_text(traceback.format_exc())
    import sys
    sys.exit(1)
finally:
    if replay:
        replay.Shutdown()
    cap.Shutdown()

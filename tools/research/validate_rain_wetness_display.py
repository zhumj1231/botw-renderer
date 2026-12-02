"""Measure final display sensitivity to Shadow.G in the 85916 registration.

Run in qrenderdoc with BOTW_WET_AB_CAPTURE, BOTW_WET_AB_OUT and
BOTW_SPIRV_CROSS. The output directory must already exist. Set
BOTW_WET_AB_NATIVE=1 for the original Wii U capture. Otherwise the script
finds the independent renderer's half-resolution preshade shader.

The default runs dry and saturated controls. For the viewer crop
substitution, set BOTW_WET_AB_NATIVE_G to the original E10343 full
640x368 RGBA8 Shadow readback from validate_native_wetness_inputs.py.
All buffer readbacks and reports remain in the specified local directory.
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


out = Path(os.environ["BOTW_WET_AB_OUT"])
report = out / "report.json"
native = os.environ.get("BOTW_WET_AB_NATIVE") == "1"
pixel = rd.ShaderStage.Pixel


def actions(nodes):
    for node in nodes:
        yield node
        yield from actions(node.children)


def audit(replay):
    textures = {tex.resourceId: tex for tex in replay.GetTextures()}
    draws = [a for a in actions(replay.GetRootActions()) if a.flags & rd.ActionFlags.Drawcall]
    fmt = ("B8G8R8A8_SRGB", "R8G8B8A8_SRGB", "B8G8R8A8_UNORM", "R8G8B8A8_UNORM")
    finals = [(a.eventId, tex) for a in draws for bound in a.outputs for tex in [textures.get(bound)]
              if tex and (tex.width,tex.height)==(1280,720) and tex.format.Name() in fmt]
    event, destination = finals[-1]
    matches = []
    for a in draws:
        if native and a.eventId != 10343:
            continue
        if not native:
            if len(a.outputs) < 2 or a.numIndices != 3:
                continue
            tex = textures.get(a.outputs[0])
            if not tex or (tex.width,tex.height,tex.format.Name()) != (640,360,"R8G8B8A8_UNORM"):
                continue
        replay.SetFrameEvent(a.eventId, False)
        pipeline = replay.GetPipelineState()
        ref = pipeline.GetShaderReflection(pixel)
        if ref is None or (not native and ref.entryPoint != "preshade"):
            continue
        matches.append((a, ref))
    assert matches, "No terrain pre-shading draw"
    writer, ref = matches[0]
    assert all(item.resourceId == ref.resourceId for _,item in matches)
    output = textures.get(writer.outputs[0])
    assert output and output.format.Name() == "R8G8B8A8_UNORM"
    def decompile(shader):
        return subprocess.check_output([os.environ["BOTW_SPIRV_CROSS"], "-", "--vulkan-semantics"],
                                       input=bytes(shader.rawBytes)).decode("utf8")

    def grab(label):
        replay.SetFrameEvent(event,True)
        raw = bytes(replay.GetTextureData(destination.resourceId,rd.Subresource()))
        assert len(raw)==1280*720*4
        if label:
            (out/f"{label}.bin").write_bytes(raw)
        return hashlib.sha256(raw).hexdigest()

    stock = grab("stock")
    results = {}
    glsl = decompile(ref)
    output_name, = re.findall(r"layout\(location\s*=\s*0\) out vec4 (\w+);",glsl)
    assert glsl.rstrip().endswith("}"), "Expected main at the end of SPIRV-Cross output"
    body = glsl.rstrip()[:-1]
    source = [("roundtrip",ref,glsl)]
    wet_bin = os.environ.get("BOTW_WET_AB_NATIVE_G")
    if wet_bin:
        raw = Path(wet_bin).read_bytes()
        assert len(raw) == 640*368*4
        crop = bytes(raw[4*(640*y+x)+1] for y in range(270,315) for x in range(240,400))
        values = ",".join(f"0x{word:08x}u" for word, in struct.iter_unpack("<I",crop))
        code = body + f"""
    ivec2 p = ivec2(gl_FragCoord.xy) - ivec2(240,270);
    if (all(greaterThanEqual(p,ivec2(0))) && all(lessThan(p,ivec2(160,45)))) {{
        const uint wet[1800] = uint[1800]({{VALUES}});
        int i = p.y * 160 + p.x;
        {output_name}.g = float((wet[i >> 2] >> uint(8*(i & 3))) & 255u) / 255.0;
    }}
}}
""".replace("{VALUES}",values)
        source.append(("native-wetness",ref,code))
    else:
        for name, wetness in (("dry","0.0"),("saturated","1.0")):
            source.append((name,ref,body+f"    {output_name}.g = {wetness};\n}}\n"))
    if native:
        replay.SetFrameEvent(13565,False)
        haze = replay.GetPipelineState().GetShaderReflection(pixel)
        haze_glsl = decompile(haze)
        main, = re.findall(r"\bvoid\s+main\s*\([^)]*\)\s*\{",haze_glsl)
        source += [("haze-roundtrip",haze,haze_glsl),
                   ("no-camera-haze",haze,haze_glsl.replace(main,main+"\n    discard;"))]
    for key,shader,code in source:
        replacement,err = replay.BuildTargetShader("main",rd.ShaderEncoding.GLSL,
                                                    code.encode("utf8"),rd.ShaderCompileFlags(),pixel)
        assert replacement!=rd.ResourceId.Null(),err
        replay.ReplaceResource(shader.resourceId,replacement)
        try:
            results[key] = grab(key)
        finally:
            replay.RemoveReplacement(shader.resourceId)
            replay.FreeTargetResource(replacement)
    assert grab(None)==stock==results["roundtrip"]
    if native:
        assert stock==results["haze-roundtrip"]
    return dict(preshade=[a.eventId for a,_ in matches], displayed=event,
                display_format=destination.format.Name(), stock=stock, variants=results,
                candidate_presented_draws=[idy for idy,_ in finals[-12:]], restored=True)


capture = rd.OpenCaptureFile()
replay = None
try:
    assert capture.OpenFile(os.environ["BOTW_WET_AB_CAPTURE"],"",None)==rd.ResultCode.Succeeded
    status,replay = capture.OpenCapture(rd.ReplayOptions(),None)
    assert status==rd.ResultCode.Succeeded,status
    report.write_text(json.dumps(audit(replay),indent=2),encoding="utf8")
except Exception:
    report.with_suffix(".log").write_text(traceback.format_exc(),encoding="utf8")
    sys.exit(1)
finally:
    if replay:
        replay.Shutdown()
    capture.Shutdown()

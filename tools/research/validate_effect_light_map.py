"""Validate the Wii U Effect_Flat light-map generation in three fixed frames.

Run under qrenderdoc --python. Set BOTW_NATIVE_BASELINES to the directory
containing the original RDCs, and BOTW_EFFECT_CUBE_REPORT to a local JSON path.
The output contains measurements only and does not export texture data.
"""
import json
import math
import os
from pathlib import Path
import struct
import sys
import traceback

import renderdoc as rd


FRAMES = (
    # frame, first light-map draw, Pre-Shading draw, env5 remap
    (142924, 197, 11337, 32),
    (133790, 167, 11964, 32),
    (85916, 197, 10343, 33),
)
PIXEL = rd.ShaderStage.Pixel


def truncate_ufloat(value, mantissa_bits):
    if not math.isfinite(value) or not 0.0 <= value < 65536.0:
        raise ValueError(f"Out-of-range light-map channel: {value}")
    mantissa, exponent = math.frexp(value)
    if exponent <= -14:
        return int(math.ldexp(value, 14 + mantissa_bits))
    return ((exponent + 14) << mantissa_bits) | int((mantissa * 2 - 1) * (1 << mantissa_bits))


def packed_rgb(rgb):
    r, g, b = (truncate_ufloat(value, bits) for value, bits in zip(rgb, (6, 6, 5)))
    return r | (g << 11) | (b << 22)


def constants(replay, event, count):
    replay.SetFrameEvent(event, True)
    pipe = replay.GetPipelineState()
    desc = pipe.GetConstantBlock(PIXEL, 0, 0).descriptor
    assert desc.byteSize >= count * 16, (event, desc.byteSize)
    raw = bytes(replay.GetBufferData(desc.resource, desc.byteOffset, count * 16))
    return pipe, list(struct.iter_unpack("<4f", raw))


def validate_draw(replay, textures, event, size, main_color):
    pipe, params = constants(replay, event, 8)
    shader = pipe.GetShaderReflection(PIXEL)
    inputs = {
        shader.readOnlyResources[b.access.index].name: b.descriptor
        for b in pipe.GetReadOnlyResources(PIXEL)
        if b.descriptor.resource in textures
    }
    lut = inputs["textureUnitPS0"]
    lut_texture = textures[lut.resource]
    assert (lut_texture.width, lut_texture.height, lut_texture.format.Name()) == (128, 32, "R8_UNORM")
    data = bytes(replay.GetTextureData(lut.resource, rd.Subresource(lut.firstMip, lut.firstSlice, 0)))
    assert len(data) == 128 * 32
    rows = [int(params[i][0] * 32) for i in (1, 2)]
    assert rows == [10, 10] and all(params[i][0] == 10.5 / 32 for i in (1, 2))
    assert set(data[10 * 128:11 * 128]) == {255}
    # With both rows equal to one, the two high endpoints sum and the low endpoints cancel.
    lit = tuple(a + b for a, b in zip(params[4][:3], params[6][:3]))
    max_error = max(abs(a - b * 0.8) for a, b in zip(lit, main_color))
    assert max_error < 1e-6, (event, lit, main_color)
    expected = packed_rgb(lit)
    viewport = pipe.GetViewport(0)
    assert (viewport.x, viewport.y, viewport.width, viewport.height) == (0, size, size, -size)
    attachments = [b for b in pipe.GetOutputTargets() if b.resource in textures]
    assert len(attachments) == 6
    matching = 0
    for b in attachments:
        t = textures[b.resource]
        width, height = t.width >> b.firstMip, t.height >> b.firstMip
        assert width >= size and height >= size and t.format.Name() == "R11G11B10_FLOAT"
        data = bytes(replay.GetTextureData(b.resource, rd.Subresource(b.firstMip, b.firstSlice, 0)))
        assert len(data) == width * height * 4
        for row in range(size):
            words = struct.unpack_from(f"<{size}I", data, row * width * 4)
            matching += sum(word == expected for word in words)
    total = size * size * len(attachments)
    assert matching == total, (event, matching, total)
    return {"event": event, "rows": rows, "lit_rgb": lit, "max_abs_error_vs_env5_times_0_8": max_error,
            "packed_rgb": f"{expected:08x}", "texels": total, "matching": matching}


def validate_frame(path, draw, pre_event, env5):
    capture = rd.OpenCaptureFile()
    replay = None
    try:
        assert capture.OpenFile(str(path), "", None) == rd.ResultCode.Succeeded, path
        status, replay = capture.OpenCapture(rd.ReplayOptions(), None)
        assert status == rd.ResultCode.Succeeded, status
        textures = {tex.resourceId: tex for tex in replay.GetTextures()}
        _, params = constants(replay, pre_event, env5 + 1)
        main_color = params[env5][:3]
        return {"preshading_event": pre_event, "env5_rgb": main_color,
                "mip0": validate_draw(replay, textures, draw, 16, main_color),
                "mip1": validate_draw(replay, textures, draw + 7, 8, main_color)}
    finally:
        if replay:
            replay.Shutdown()
        capture.Shutdown()


def main():
    baseline_dir = Path(os.environ["BOTW_NATIVE_BASELINES"])
    report = Path(os.environ["BOTW_EFFECT_CUBE_REPORT"])
    result = {}
    for frame, draw, pre_event, remap in FRAMES:
        captures = list(baseline_dir.glob(f"*frame{frame}.rdc"))
        assert len(captures) == 1, (frame, captures)
        result[frame] = validate_frame(captures[0], draw, pre_event, remap)
    report.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

if __name__ == "__main__":
    try:
        main()
    except Exception:
        Path(os.environ["BOTW_EFFECT_CUBE_REPORT"]).with_suffix(".log").write_text(
            traceback.format_exc(), encoding="utf-8")
        sys.exit(1)
    sys.exit(0)

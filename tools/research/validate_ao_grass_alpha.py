"""Isolate raster coverage and alpha rejection of the native grass depth writer."""
import json
import os
import struct
import subprocess
import sys
import traceback
from pathlib import Path

import renderdoc as rd

OUT = Path(os.environ["BOTW_FOG_OUT"])
NATIVE = next(Path(os.environ["BOTW_DAY_NIGHT_DIR"]).glob("*frame4188.rdc"))
STAGE = rd.ShaderStage.Pixel
SUB = rd.Subresource(0, 0, 0)
X, Y = 492, 442


def find(actions, eid):
    for action in actions:
        if action.eventId == eid:
            return action
        hit = find(action.children, eid)
        if hit is not None:
            return hit


def sample(replay, scene, ao):
    captures = {}
    for event in (4620, 4621, 6049):
        replay.SetFrameEvent(event, True)
        depth = bytes(replay.GetTextureData(scene, SUB))
        patch = [1 / (1 - struct.unpack_from("<f", depth, 4 * (1280 * y + x))[0]
                      * (1 - 1 / 25000))
                 for y in range(Y - 6, Y + 7) for x in range(X - 6, X + 7)]
        captures[str(event)] = {
            "center_m": patch[84],
            "sub20": sum(d < 20 for d in patch),
            "patch_m": patch,
        }
    replay.SetFrameEvent(10327, True)
    texture = next(t for t in replay.GetTextures() if t.resourceId == ao)
    expand = bytes(replay.GetTextureData(ao, SUB))
    def blue(x, y):
        return expand[4 * (texture.width * y + x) + 2]

    captures["ao_receiver_239_222"] = blue(239, 222)
    captures["ao_patch_blue"] = [blue(x, y) for y in range(215, 229) for x in range(231, 254)]
    return captures


def pixel_source(replay, event):
    replay.SetFrameEvent(event, True)
    pipe = replay.GetPipelineState()
    source = subprocess.check_output(
        ["spirv-cross", "-", "--vulkan-semantics"],
        input=bytes(pipe.GetShaderReflection(STAGE).rawBytes),
    ).decode()
    return pipe, source


def ab(replay, shader_id, sample_capture, modes):
    results = {"stock": sample_capture()}
    for name, glsl in modes.items():
        replacement, errors = replay.BuildTargetShader(
            "main", rd.ShaderEncoding.GLSL, glsl.encode(), rd.ShaderCompileFlags(), STAGE,
        )
        assert replacement != rd.ResourceId.Null(), errors
        replay.ReplaceResource(shader_id, replacement)
        try:
            results[name] = sample_capture()
        finally:
            replay.RemoveReplacement(shader_id)
            replay.FreeTargetResource(replacement)
    assert results["stock"] == results["round_trip"]
    return results


def run(replay):
    pipe, source = pixel_source(replay, 4621)
    scene = pipe.GetDepthTarget().resource
    ao = find(replay.GetRootActions(), 10327).outputs[5]
    bias = "R0f.w + intBitsToFloat(1045220557)"
    discard = "        discard;"
    assert source.count(bias) == source.count(discard) == 1
    modes = {
        "round_trip": source,
        "bias_zero": source.replace(bias, "R0f.w"),
        "force_coverage": source.replace(discard, ""),
    }
    return ab(replay, pipe.GetShader(STAGE), lambda: sample(replay, scene, ao), modes)


def host(replay):
    pipe, source = pixel_source(replay, 18836)
    shader_id = pipe.GetShader(STAGE)
    sample_alpha = "return (_30 * _31) < 0.5;"
    assert source.count(sample_alpha) == 1 and source.count("        discard;") == 1
    eid = 19657
    ao = find(replay.GetRootActions(), eid).outputs[0]
    replay.SetFrameEvent(eid, True)
    textures = {texture.resourceId: texture for texture in replay.GetTextures()}
    scene = next(access.descriptor.resource for access in replay.GetPipelineState().GetReadOnlyResources(STAGE)
                 if access.descriptor.resource in textures
                 and (textures[access.descriptor.resource].width,
                      textures[access.descriptor.resource].format.Name()) == (1280, "D32"))
    stock_depth = bytes(replay.GetTextureData(scene, SUB))

    def read_host():
        replay.SetFrameEvent(eid, True)
        depth = bytes(replay.GetTextureData(scene, SUB))
        patch = [1 / max(struct.unpack_from("<f", depth, 4 * (1280 * y + x))[0], 1 / 25000)
                 for y in range(Y - 6, Y + 7) for x in range(X - 6, X + 7)]
        rgba = bytes(replay.GetTextureData(ao, SUB))
        return {"center_m": patch[84], "sub20": sum(d < 20 for d in patch),
                "ao_receiver_239_222": rgba[4 * (640 * 222 + 239) + 2],
                "changed_full_depth_pixels": sum(a != b for a, b in zip(
                    struct.iter_unpack("<I", depth), struct.iter_unpack("<I", stock_depth))),
                "patch_m": patch}

    modes = {
        "round_trip": source,
        "bias_added": source.replace(sample_alpha, "return ((_30 + 0.2) * _31) < 0.5;"),
        "force_coverage": source.replace("        discard;", ""),
    }
    return ab(replay, shader_id, read_host, modes)


def replay_capture(path, experiment):
    cap = rd.OpenCaptureFile()
    replay = None
    try:
        assert cap.OpenFile(str(path), "", None) == rd.ResultCode.Succeeded
        status, replay = cap.OpenCapture(rd.ReplayOptions(), None)
        assert status == rd.ResultCode.Succeeded, status
        return experiment(replay)
    finally:
        if replay:
            replay.Shutdown()
        cap.Shutdown()


with (OUT / "ao-grass-alpha-ab.log").open("w", buffering=1) as log:
    sys.stdout = sys.stderr = log
    try:
        report = replay_capture(NATIVE, run)
        (OUT / "ao-grass-alpha-ab.json").write_text(json.dumps(report, indent=2))
        for name, result in report.items():
            print(name, {event: (row["center_m"], row["sub20"])
                         for event, row in result.items() if event.isdigit()},
                  "AO at (239,222)", result["ao_receiver_239_222"],
                  "AO non-neutral", sum(value < 255 for value in result["ao_patch_blue"]))
        host_report = replay_capture(OUT / "renderer-paired-4188-grass-depth-tufts_capture.rdc", host)
        (OUT / "ao-grass-alpha-host-ab.json").write_text(json.dumps(host_report, indent=2))
        for name, result in host_report.items():
            print("renderer", name, {key: value for key, value in result.items() if key != "patch_m"})
    except Exception:
        traceback.print_exc()
        sys.exit(1)
    sys.exit(0)

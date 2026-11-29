"""Verify the independent renderer's opt-in local-light attachment test.

Run with qrenderdoc --python. BOTW_VIEWER_LIGHT_CAPTURE is a local RDC,
BOTW_VIEWER_LIGHT_EVENTS is before:additive:compose, and
BOTW_VIEWER_LIGHT_REPORT is the JSON report path. Omit the event override
for automatic discovery of the recorded-input fixture passes.
Set BOTW_VIEWER_LIGHT_MODE=primary or both for a recorded-input fixture.
"""

import json
import math
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import traceback

import renderdoc as rd


def locate_fixture_events(replay):
    stack = list(reversed(replay.GetRootActions()))
    preshade = additive = None
    while stack:
        action = stack.pop()
        stack.extend(reversed(action.children))
        if not action.flags & rd.ActionFlags.Drawcall or action.numIndices != 3:
            continue
        if not action.outputs or action.outputs[0] == rd.ResourceId.Null():
            continue
        replay.SetFrameEvent(action.eventId, False)
        shader = replay.GetPipelineState().GetShaderReflection(rd.ShaderStage.Pixel)
        if shader is None:
            continue
        if shader.entryPoint == "preshade" and additive is None:
            # Pre-Shading runs for both terrain and object stencil classes.
            preshade = action.eventId
        elif shader.entryPoint == "local_light_fixture" and preshade is not None:
            additive = action.eventId
        elif shader.entryPoint == "compose" and additive is not None:
            return preshade, additive, action.eventId
    raise ValueError("Could not locate fixture Pre-Shading, LightPrePass and compose draws.")


def inspect(replay, before_event, additive_event, compose_event, mode):
    pixel = rd.ShaderStage.Pixel
    textures = {texture.resourceId: texture for texture in replay.GetTextures()}
    replay.SetFrameEvent(additive_event, True)
    pipe = replay.GetPipelineState()
    shader = pipe.GetShader(pixel)
    raw_shader = bytes(pipe.GetShaderReflection(pixel).rawBytes) if mode == "composed" else None
    outputs = pipe.GetOutputTargets()[:2]
    assert all(textures[out.resource].format.Name() == "R16G16B16A16_FLOAT" for out in outputs)
    assert outputs[0].resource != outputs[1].resource
    for blend in pipe.GetColorBlends()[:2]:
        assert blend.enabled
        assert blend.colorBlend.source == blend.colorBlend.destination == rd.BlendMultiplier.One
        assert blend.colorBlend.operation == rd.BlendOperation.Add

    def read(target):
        sub = rd.Subresource(target.firstMip, target.firstSlice, 0)
        return bytes(replay.GetTextureData(target.resource, sub))

    after = [read(out) for out in outputs]
    replay.SetFrameEvent(before_event, True)
    assert replay.GetPipelineState().GetOutputTargets()[2].resource == outputs[0].resource
    before = read(outputs[0])
    expected_1 = (0.0, 0.125, 0.25)
    increment_0 = (0.125, 0.0625, 0.03125)
    assert len(before) == len(after[0]) == len(after[1]) and len(before) > 0
    hits, wrong0, wrong1, outside_modified = 0, 0, 0, 0
    changed = 0
    secondary_nonzero = 0
    max_delta = 0.0
    secondary_max = 0.0
    for old, primary, secondary in zip(*[
        struct.iter_unpack("<4e", data) for data in (before, after[0], after[1])
    ]):
        delta = [new - previous for new, previous in zip(primary[:3], old[:3])]
        changed += any(delta)
        max_delta = max(max_delta, *delta)
        if mode != "constant":
            wrong0 += (min(delta) < 0.0 or old[3] != primary[3] or
                       not all(map(math.isfinite, primary)))
            secondary_nonzero += any(secondary[:3])
            secondary_max = max(secondary_max, *secondary[:3])
            wrong1 += (secondary[3] != 0.0 or min(secondary) < 0.0 or
                       not all(map(math.isfinite, secondary)))
            continue
        if secondary[:3] == (0.0, 0.0, 0.0):
            outside_modified += old != primary
            continue
        hits += 1
        wrong1 += secondary[:3] != expected_1
        expected_0 = tuple(struct.unpack("<e", struct.pack("<e", x + y))[0]
                           for x, y in zip(old, increment_0))
        wrong0 += primary[:3] != expected_0

    replay.SetFrameEvent(compose_event, True)
    pipe = replay.GetPipelineState()
    hdr = pipe.GetOutputTargets()[0]
    reads_primary = any(binding.descriptor.resource == outputs[0].resource
                        for binding in pipe.GetReadOnlyResources(pixel))
    reads_secondary = any(binding.descriptor.resource == outputs[1].resource
                          for binding in pipe.GetReadOnlyResources(pixel))
    composed = read(hdr)
    zero_source = b"""#version 450
layout(location=0) out vec4 first_layer;
layout(location=1) out vec4 second_layer;
void main() { first_layer = vec4(0.0); second_layer = vec4(0.0); }
"""
    replacement, messages = replay.BuildTargetShader(
        "main", rd.ShaderEncoding.GLSL, zero_source, rd.ShaderCompileFlags(), pixel
    )
    assert replacement != rd.ResourceId.Null(), messages
    replay.ReplaceResource(shader, replacement)
    try:
        replay.SetFrameEvent(additive_event, True)
        zero_restores_diffuse = read(outputs[0]) == before
        zero_clears_secondary = not any(read(outputs[1]))
        replay.SetFrameEvent(compose_event, True)
        zero_hdr = read(hdr)
    finally:
        replay.RemoveReplacement(shader)
        replay.FreeTargetResource(replacement)
    replay.SetFrameEvent(compose_event, True)
    restore_hdr = read(hdr) == composed
    hdr_format = textures[hdr.resource].format.Name()
    pixel_format = {"R16G16B16A16_FLOAT": "<Q", "R11G11B10_FLOAT": "<I"}[hdr_format]
    pixels = sum(a != b for a, b in zip(struct.iter_unpack(pixel_format, composed),
                                       struct.iter_unpack(pixel_format, zero_hdr)))
    secondary_control = None
    if mode == "composed":
        source = subprocess.check_output(
            [os.environ.get("BOTW_SPIRV_CROSS", "spirv-cross"), "-", "--vulkan-semantics"],
            input=raw_shader).decode("utf-8")
        secondary_name = re.search(r"layout\s*\(location\s*=\s*1\) out vec4 (\w+);", source)[1]
        source, count = re.subn(rf"\b{secondary_name}\s*=\s*[^;]+;",
                                f"{secondary_name} = vec4(0.0);", source)
        assert count >= 1
        replacement, messages = replay.BuildTargetShader(
            "main", rd.ShaderEncoding.GLSL, source.encode("utf-8"), rd.ShaderCompileFlags(), pixel)
        assert replacement != rd.ResourceId.Null(), messages
        replay.ReplaceResource(shader, replacement)
        try:
            replay.SetFrameEvent(additive_event, True)
            secondary_control = {"primary_unchanged": read(outputs[0]) == after[0],
                                 "secondary_cleared": not any(read(outputs[1]))}
            replay.SetFrameEvent(compose_event, True)
            zero_secondary_hdr = read(hdr)
        finally:
            replay.RemoveReplacement(shader)
            replay.FreeTargetResource(replacement)
        replay.SetFrameEvent(compose_event, True)
        secondary_control["hdr_restored"] = read(hdr) == composed
        secondary_control["hdr_changed_pixels"] = sum(
            a != b for a, b in zip(struct.iter_unpack(pixel_format, composed),
                                  struct.iter_unpack(pixel_format, zero_secondary_hdr)))
    return {
        "events": [before_event, additive_event, compose_event],
        "mode": mode,
        "primary_and_secondary_pixels_expected_to_change": hits if mode == "constant" else None,
        "primary_changed_pixels": changed, "primary_max_delta": max_delta,
        "secondary_nonzero_pixels": secondary_nonzero, "secondary_max": secondary_max,
        "primary_mismatches": wrong0, "secondary_mismatches": wrong1,
        "outside_draw_mask_modified": outside_modified,
        "compose_reads_primary": reads_primary, "compose_reads_secondary": reads_secondary,
        "hdr_changed_by_addition": pixels, "secondary_only_control": secondary_control,
        "zero_restores_diffuse": zero_restores_diffuse,
        "zero_clears_secondary": zero_clears_secondary, "stock_hdr_restored": restore_hdr,
        "passed": ((changed > 0 if mode != "constant" else hits > 0)
                   and (mode != "primary" or secondary_nonzero == 0)
                   and (mode not in ("both", "composed") or secondary_nonzero > 0)
                   and (mode != "composed" or (reads_secondary and all(secondary_control.values())))
                   and wrong0 == wrong1 == outside_modified == 0
                   and reads_primary and pixels > 0 and restore_hdr
                   and zero_restores_diffuse and zero_clears_secondary),
    }


report = Path(os.environ["BOTW_VIEWER_LIGHT_REPORT"])
capture = rd.OpenCaptureFile()
replay = None
try:
    assert capture.OpenFile(os.environ["BOTW_VIEWER_LIGHT_CAPTURE"], "", None) == rd.ResultCode.Succeeded
    result, replay = capture.OpenCapture(rd.ReplayOptions(), None)
    assert result == rd.ResultCode.Succeeded, result
    explicit_events = os.environ.get("BOTW_VIEWER_LIGHT_EVENTS")
    events = (list(map(int, explicit_events.split(":"))) if explicit_events
              else locate_fixture_events(replay))
    mode = os.environ.get("BOTW_VIEWER_LIGHT_MODE", "constant")
    assert mode in ("constant", "primary", "both", "composed")
    results = inspect(replay, *events, mode=mode)
    report.write_text(json.dumps(results, indent=2), encoding="utf-8")
    if not results["passed"]:
        sys.exit(1)
except Exception:
    report.with_suffix(".error.txt").write_text(traceback.format_exc(), encoding="utf-8")
    sys.exit(1)
finally:
    if replay:
        replay.Shutdown()
    capture.Shutdown()
sys.exit(0)

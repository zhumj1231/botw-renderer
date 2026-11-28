"""Check the viewer's persistent cubemap publication in a local RenderDoc capture.

Set BOTW_CUBE_CAPTURE, BOTW_CUBE_DEST_REPORT, BOTW_CUBE_PRE_EVENT,
BOTW_CUBE_CONSUMER_EVENT, and BOTW_CUBE_PUBLISH_EVENTS (comma-separated).
Run with qrenderdoc --python.
"""
import json
import math
import os
from pathlib import Path
import struct
import sys
import traceback

import renderdoc as rd


def inspect(replay, events, before_event, consumer_event):
    stage = rd.ShaderStage.Pixel
    destinations = set()
    shaders = set()
    for event in events:
        replay.SetFrameEvent(event, False)
        pipe = replay.GetPipelineState()
        destination = pipe.GetOutputTargets()[0]
        bindings = pipe.GetReadOnlyResources(stage)
        shaders.add(pipe.GetShader(stage))
        assert len(bindings) == 1, event
        source = bindings[0].descriptor
        assert (source.firstMip, source.firstSlice) == (destination.firstMip, destination.firstSlice)
        assert source.resource != destination.resource
        destinations.add((source.resource, destination.resource, destination.firstSlice,
                          destination.firstMip))
    assert len(destinations) == len(events)
    assert len(shaders) == 1
    assert len({(a, b) for a, b, _, _ in destinations}) == 1
    source, output, _, _ = next(iter(destinations))
    texture = next(t for t in replay.GetTextures() if t.resourceId == output)
    assert texture.format.Name() == "R16G16B16A16_FLOAT"
    selected = {(face, mip) for _, _, face, mip in destinations}
    active_faces = sorted({face for face, _ in selected})
    mips = range(texture.mips)
    assert texture.arraysize == 6 and len(active_faces) == 2
    assert selected == {(face, mip) for face in active_faces for mip in mips}
    assert before_event < min(events) < max(events) < consumer_event

    def read(resource, key):
        face, mip = key
        return bytes(replay.GetTextureData(resource, rd.Subresource(mip, face, 0)))

    all_keys = [(face, mip) for face in range(6) for mip in mips]
    replay.SetFrameEvent(before_event, True)
    previous = {key: read(output, key) for key in all_keys}
    replay.SetFrameEvent(max(events), True)
    after = {key: read(output, key) for key in all_keys}
    sources = {key: read(source, key) for key in selected}
    unchanged = sum(previous[key] == after[key] for key in all_keys if key not in selected)

    def compare(result, source_pixels):
        max_error = 0.0
        errors = 0
        changed = 0
        compared = 0
        for key in selected:
            before, actual, incoming = previous[key], result[key], source_pixels[key]
            assert len(before) == len(actual) == len(incoming)
            for (old,), (new,), (sample,) in zip(*[
                struct.iter_unpack("<e", data) for data in (before, actual, incoming)
            ]):
                expected = 0.8 * old + 0.2 * sample
                error = abs(new - expected)
                assert math.isfinite(error)
                max_error = max(max_error, error)
                errors += error > max(abs(expected) * 2**-10, 2**-24)
                changed += new != old
                compared += 1
        return {"changed_components": changed, "compared_components": compared,
                "max_abs_blend_error": max_error, "outside_float16_tolerance": errors}

    stock = compare(after, sources)
    replacement_source = b"""#version 450
layout(location=0) out vec4 color;
void main() { color = vec4(4, 2, 1, 1); }
"""
    replacement, messages = replay.BuildTargetShader(
        "main", rd.ShaderEncoding.GLSL, replacement_source, rd.ShaderCompileFlags(), stage
    )
    assert replacement != rd.ResourceId.Null(), messages
    original = next(iter(shaders))
    replay.ReplaceResource(original, replacement)
    try:
        replay.SetFrameEvent(max(events), True)
        overridden = {key: read(output, key) for key in all_keys}
    finally:
        replay.RemoveReplacement(original)
        replay.FreeTargetResource(replacement)
    replay.SetFrameEvent(max(events), True)
    restored = all(after[key] == read(output, key) for key in all_keys)
    pattern = struct.pack("<4e", 4, 2, 1, 1)
    constant = {key: pattern * (len(previous[key]) // len(pattern)) for key in selected}
    override = compare(overridden, constant)
    override["unselected_subresources_unchanged"] = sum(
        previous[key] == overridden[key] for key in all_keys if key not in selected
    )

    replay.SetFrameEvent(consumer_event, False)
    pipe = replay.GetPipelineState()
    consumer_target = pipe.GetOutputTargets()[0].resource
    consumer_texture = next(t for t in replay.GetTextures() if t.resourceId == consumer_target)
    mean_reads_published = (
        consumer_texture.width == consumer_texture.height == 1
        and any(binding.descriptor.resource == output for binding in pipe.GetReadOnlyResources(stage))
    )
    return {
        "active_faces": active_faces, "publish_draws": len(events),
        "unselected_subresources_unchanged": unchanged,
        "unselected_subresources": len(all_keys) - len(selected),
        "stock": stock, "constant_source": override, "stock_restored": restored,
        "cube_mean_reads_published": mean_reads_published,
    }


report = Path(os.environ["BOTW_CUBE_DEST_REPORT"])
capture = rd.OpenCaptureFile()
replay = None
try:
    assert capture.OpenFile(os.environ["BOTW_CUBE_CAPTURE"], "", None) == rd.ResultCode.Succeeded
    result, replay = capture.OpenCapture(rd.ReplayOptions(), None)
    assert result == rd.ResultCode.Succeeded, result
    output = inspect(
        replay, [int(event) for event in os.environ["BOTW_CUBE_PUBLISH_EVENTS"].split(",")],
        int(os.environ["BOTW_CUBE_PRE_EVENT"]), int(os.environ["BOTW_CUBE_CONSUMER_EVENT"]),
    )
    total = output["unselected_subresources"]
    stock, override = output["stock"], output["constant_source"]
    output["passed"] = (
        output["cube_mean_reads_published"] and output["stock_restored"]
        and output["unselected_subresources_unchanged"] == total
        and override["unselected_subresources_unchanged"] == total
        and not stock["outside_float16_tolerance"]
        and not override["outside_float16_tolerance"]
        and override["changed_components"] > 0
    )
    report.write_text(json.dumps(output, indent=2), encoding="utf-8")
    if not output["passed"]:
        sys.exit(1)
except Exception:
    report.with_suffix(".error.txt").write_text(traceback.format_exc(), encoding="utf-8")
    sys.exit(1)
finally:
    if replay:
        replay.Shutdown()
    capture.Shutdown()
sys.exit(0)

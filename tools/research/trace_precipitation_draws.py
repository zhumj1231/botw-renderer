"""Inspect late translucent draws in a rainy field capture.

Run with qrenderdoc --python. Set BOTW_RAIN_CAPTURE, BOTW_RAIN_DRAWS
(comma-separated predecessor:draw event pairs), and BOTW_RAIN_REPORT.
Alternatively, set BOTW_RAIN_CANDIDATES to a comma-separated event list
to trace shader identities and output bindings without color readback.
"""
import json
import os
from pathlib import Path
import struct
import sys
import traceback

import renderdoc as rd


def inspect(replay, pairs):
    names = {resource.resourceId: resource.name for resource in replay.GetResources()}
    stage = rd.ShaderStage.Pixel
    subresource = rd.Subresource(0, 0, 0)
    rows = []
    for previous, event in pairs:
        replay.SetFrameEvent(event, True)
        pipe = replay.GetPipelineState()
        shader = pipe.GetShaderReflection(stage)
        target = pipe.GetOutputTargets()[0].resource
        assert names[target] == "tex_f5c7b800_fmt0816", event
        blend = pipe.GetColorBlends()[0]
        depth = replay.GetVulkanPipelineState().depthStencil
        inputs = [
            [shader.readOnlyResources[item.access.index].name,
             names.get(item.descriptor.resource)]
            for item in pipe.GetReadOnlyResources(stage)
        ]
        after = bytes(replay.GetTextureData(target, subresource))
        replay.SetFrameEvent(previous, True)
        before = bytes(replay.GetTextureData(target, subresource))
        assert len(before) == len(after) == 1280 * 720 * 4
        changed = [
            (i % 1280, i // 1280)
            for i, (left, right) in enumerate(zip(struct.iter_unpack("<I", before),
                                                 struct.iter_unpack("<I", after)))
            if left != right
        ]
        bands = [0] * 6
        for _, y in changed:
            bands[y // 120] += 1
        bounds = [extreme(p[axis] for p in changed) for extreme in (min, max)
                  for axis in (0, 1)] if changed else None
        rows.append({
            "previous": previous, "event": event, "changed": len(changed),
            "bounds_xyxy": bounds, "bands_of_120_rows": bands,
            "ps": names.get(shader.resourceId),
            "blend": [blend.enabled, str(blend.colorBlend.source),
                      str(blend.colorBlend.operation), str(blend.colorBlend.destination)],
            "depth": [depth.depthTestEnable, depth.depthWriteEnable],
            "inputs": inputs,
        })
    return rows


def identify(replay, events):
    names = {resource.resourceId: resource.name for resource in replay.GetResources()}
    rows = []
    for event in events:
        replay.SetFrameEvent(event, False)
        pipe = replay.GetPipelineState()
        vs = pipe.GetShader(rd.ShaderStage.Vertex)
        ps = pipe.GetShader(rd.ShaderStage.Pixel)
        rows.append({
            "event": event,
            "vs": names.get(vs),
            "ps": names.get(ps),
            "color": [names.get(target.resource) for target in pipe.GetOutputTargets()],
            "depth": names.get(pipe.GetDepthTarget().resource),
        })
    return rows


report = Path(os.environ["BOTW_RAIN_REPORT"])
capture = rd.OpenCaptureFile()
replay = None
try:
    assert capture.OpenFile(os.environ["BOTW_RAIN_CAPTURE"], "", None) == rd.ResultCode.Succeeded
    result, replay = capture.OpenCapture(rd.ReplayOptions(), None)
    assert result == rd.ResultCode.Succeeded, result
    if "BOTW_RAIN_CANDIDATES" in os.environ:
        rows = identify(replay, map(int, os.environ["BOTW_RAIN_CANDIDATES"].split(",")))
    else:
        pairs = [tuple(map(int, pair.split(":")))
                 for pair in os.environ["BOTW_RAIN_DRAWS"].split(",")]
        rows = inspect(replay, pairs)
    report.write_text(json.dumps(rows, indent=2), encoding="utf-8")
except Exception:
    report.with_suffix(".error.txt").write_text(traceback.format_exc(), encoding="utf-8")
    sys.exit(1)
finally:
    if replay:
        replay.Shutdown()
    capture.Shutdown()
sys.exit(0)

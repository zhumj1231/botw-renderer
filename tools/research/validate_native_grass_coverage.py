"""Isolate blade, cross, and cover writes in Wii U fixed-camera frame 78333.

Run in RenderDoc Python. Set BOTW_GRASS_COVERAGE_NATIVE to the local
capture and BOTW_GRASS_COVERAGE_OUT to a fresh output directory.
The event IDs and 1280x720 attachments are specific to this baseline.
"""

import json
import os
import traceback
from pathlib import Path

import renderdoc as rd

root = Path(os.environ["BOTW_GRASS_COVERAGE_OUT"])
capture = rd.OpenCaptureFile()
replay = None

def actions(nodes):
    for node in nodes:
        yield node
        yield from actions(node.children)

try:
    assert capture.OpenFile(os.environ["BOTW_GRASS_COVERAGE_NATIVE"], "", None) == rd.ResultCode.Succeeded
    result, replay = capture.OpenCapture(rd.ReplayOptions(), None)
    assert result == rd.ResultCode.Succeeded
    replay.SetFrameEvent(6925, True)
    pipeline = replay.GetPipelineState()
    outputs = pipeline.GetOutputTargets()
    targets = {"class": outputs[0].resource, "albedo": outputs[1].resource,
               "normal": outputs[3].resource, "depth": pipeline.GetDepthTarget().resource}
    names = {r.resourceId: r.name for r in replay.GetResources()}
    action_list = list(actions(replay.GetRootActions()))
    variants = dict(blade="6ba4f2eacc2b28f0", cross="e42ea266ae42732c", cover="27505edff052f96b")
    matches = {}
    pixel = rd.ShaderStage.Pixel
    for action in action_list:
        if action.eventId >= 11585 or not action.flags & rd.ActionFlags.Drawcall:
            continue
        if not action.outputs or action.outputs[0] != targets["class"]:
            continue
        replay.SetFrameEvent(action.eventId, False)
        ps = replay.GetPipelineState().GetShader(pixel)
        matches.setdefault(ps, []).append(action.eventId)
    counts = {names.get(key, str(key)): events for key, events in matches.items()}
    (root / "native-grass-writer-events.json").write_text(json.dumps(counts, indent=2))
    variant_resources = {kind: [key for key in matches if tag in names.get(key, "")]
                         for kind, tag in variants.items()}
    assert all(variant_resources.values()), "One or more documented grass shaders did not match"
    replay.SetFrameEvent(16458, True)
    targets["present"] = replay.GetPipelineState().GetOutputTargets()[0].resource
    replacement, errors = replay.BuildTargetShader(
        "main", rd.ShaderEncoding.GLSL, b"#version 450\nvoid main(){ discard; }",
        rd.ShaderCompileFlags(), pixel)
    assert replacement != rd.ResourceId.Null(), errors

    def read(label):
        replay.SetFrameEvent(11584, True)
        blobs = {key: bytes(replay.GetTextureData(value, rd.Subresource(0, 0, 0)))
                 for key, value in targets.items() if key != "present"}
        replay.SetFrameEvent(16458, True)
        blobs["present"] = bytes(replay.GetTextureData(targets["present"], rd.Subresource(0, 0, 0)))
        for key, data in blobs.items():
            (root / f"native-grass-{label}-{key}.bin").write_bytes(data)
        return blobs

    stock = read("stock")
    for label, resources in [*variant_resources.items(),
                             ("all", [key for value in variant_resources.values() for key in value])]:
        if not resources:
            continue
        for resource in resources:
            replay.ReplaceResource(resource, replacement)
        try:
            read(label)
        finally:
            for resource in resources:
                replay.RemoveReplacement(resource)
    restored = read("restored")
    summary = {"variants": {key: [names[item] for item in value]
                             for key, value in variant_resources.items()},
               "stock_restore_equal": {key: stock[key] == restored[key] for key in stock},
               "target_formats": {key: t.format.Name() for key, value in targets.items()
                                  for t in replay.GetTextures() if t.resourceId == value}}
    replay.FreeTargetResource(replacement)
    assert all(summary["stock_restore_equal"].values()), "Restored readbacks differ from stock"
    (root / "native-grass-coverage-complete.json").write_text(json.dumps(summary, indent=2))
except Exception:
    (root / "native-grass-coverage-complete.log").write_text(traceback.format_exc())
finally:
    if replay:
        replay.Shutdown()
    capture.Shutdown()
raise SystemExit(0)

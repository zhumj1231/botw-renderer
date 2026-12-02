"""Read Tarrey deferred lighting intermediates from a single RenderDoc capture.

Set BOTW_TARREY_RDC, BOTW_TARREY_STAGE_OUT, and BOTW_TARREY_FRAME.
Set BOTW_TARREY_VIEWER=1 for an independent renderer capture.
"""

import json
import os
from pathlib import Path
import traceback

import renderdoc as rd


stage = rd.ShaderStage.Pixel
root = Path(os.environ["BOTW_TARREY_STAGE_OUT"])
report = root / "stage-map.json"
frame = int(os.environ["BOTW_TARREY_FRAME"])
viewer = os.environ.get("BOTW_TARREY_VIEWER") == "1"

native_events = {
    4188: (11389, 12911, 13867),
    12902: (9763, 11236, 12258),
}


def walk(items):
    for item in items:
        yield item
        yield from walk(item.children)


def trace(replay):
    actions = list(walk(replay.GetRootActions()))
    textures = {t.resourceId: t for t in replay.GetTextures()}
    exports = {}

    def set_event(event):
        replay.SetFrameEvent(event, True)
        return replay.GetPipelineState()

    def inputs(pipe):
        reflection = pipe.GetShaderReflection(stage)
        return {
            reflection.readOnlyResources[a.access.index].name: a.descriptor
            for a in pipe.GetReadOnlyResources(stage)
            if a.descriptor.resource in textures
        }

    def save(name, binding, event, layer=0):
        tex = textures[binding.resource]
        data = bytes(replay.GetTextureData(
            binding.resource,
            rd.Subresource(binding.firstMip, binding.firstSlice + layer, 0),
        ))
        (root / f"{name}.bin").write_bytes(data)
        exports[name] = {
            "event": event,
            "resource": str(binding.resource),
            "format": tex.format.Name(),
            "size": [tex.width, tex.height],
            "mip": binding.firstMip,
            "slice": binding.firstSlice + layer,
        }

    def record_event(name, event, pipe):
        vp = pipe.GetViewport(0)
        reflection = pipe.GetShaderReflection(stage)
        exports[name] = {
            "event": event,
            "viewport": [vp.x, vp.y, vp.width, vp.height],
            "shader": str(reflection.resourceId),
            "entry": reflection.entryPoint,
        }

    if viewer:
        wanted = {"expand", "preshade", "compose", "hdr_compose"}
        found = {}
        for action in reversed(actions):
            if action.numIndices != 3 or not action.flags & rd.ActionFlags.Drawcall:
                continue
            replay.SetFrameEvent(action.eventId, False)
            ref = replay.GetPipelineState().GetShaderReflection(stage)
            name = ref.entryPoint if ref else ""
            if name in wanted - found.keys():
                if name in {"expand", "preshade", "compose"} and action.instanceOffset != 4:
                    continue
                found[name] = action.eventId
                if wanted == found.keys():
                    break
        assert wanted == found.keys(), found
        expand = found["expand"]
        pipe = set_event(expand)
        record_event("expand", expand, pipe)
        resources = inputs(pipe)
        for name, binding in resources.items():
            tex = textures[binding.resource]
            if (tex.width, tex.height) == (1280, 720):
                save("expand-" + name, binding, expand)
        pre, compose, display = (found[k] for k in ("preshade", "compose", "hdr_compose"))
    else:
        pre, compose, display = native_events[frame]

    pipe = set_event(pre)
    record_event("preshade", pre, pipe)
    for i, name in enumerate(("shadow", "fog", "diffuse")):
        save("pre-" + name, pipe.GetOutputTargets()[i], pre)

    pipe = set_event(compose)
    record_event("compose", compose, pipe)
    resources = inputs(pipe)
    if viewer:
        class_target = pipe.GetDepthTarget()
        tex = textures[class_target.resource]
        assert (tex.width, tex.height, tex.format.Name()) == (1280, 720, "D16")
        save("class", class_target, compose)
        shared = {exports["pre-" + name]["resource"]: name
                  for name in ("shadow", "fog", "diffuse")}
        for name, binding in resources.items():
            tex = textures[binding.resource]
            if tex.width == 640 and tex.height in (360, 368):
                key = shared.get(str(binding.resource))
                if key is None and tex.format.Name() in {"R11G11B10_FLOAT", "R16G16B16A16_FLOAT"}:
                    key = "diffuse-secondary"
                save("consumer-" + (key or name), binding, compose)
        assert all("consumer-" + label in exports for label in shared.values())
    else:
        wanted = {
            6: ("depth", "R32_FLOAT"),
            7: ("guide", "R8_UNORM"),
            10: ("diffuse", "R11G11B10_FLOAT"),
            11: ("shadow", "R8G8B8A8_UNORM"),
            13: ("fog", "R11G11B10_FLOAT"),
        }
        for slot, (name, fmt) in wanted.items():
            binding = resources[f"textureUnitPS{slot}"]
            tex = textures[binding.resource]
            assert (tex.width, tex.height, tex.format.Name()) == (640, 360, fmt), name
            assert binding.firstMip == 0, name
            save("consumer-" + name, binding, compose)
            if name == "diffuse" and binding.numSlices == 2:
                save("consumer-diffuse-secondary", binding, compose, 1)
            exports["consumer-" + name]["usage"] = [
                [u.eventId, str(u.usage)] for u in replay.GetUsage(binding.resource)
                if pre < u.eventId <= compose
            ]
    save("compose-hdr", pipe.GetOutputTargets()[0], compose)
    if os.environ.get("BOTW_TARREY_LATE_STAGES") == "1":
        target = pipe.GetOutputTargets()[0]
        candidates = (
            draw for draw in actions
            if compose < draw.eventId < display and draw.numIndices in (3, 4, 6)
            and draw.flags & rd.ActionFlags.Drawcall and target.resource in draw.outputs
        )
        for draw in candidates:
            event = draw.eventId
            replay.SetFrameEvent(event - 1, True)
            save(f"late-{event}-before", target, event - 1)
            late = set_event(event)
            record_event(f"late-{event}", event, late)
            save(f"late-{event}-after", target, event)
            exports[f"late-{event}"]["inputs"] = {
                name: [str(binding.resource), textures[binding.resource].format.Name(),
                       textures[binding.resource].width, textures[binding.resource].height]
                for name, binding in inputs(late).items()
            }

    pipe = set_event(display)
    record_event("display", display, pipe)
    resources = inputs(pipe)
    if viewer:
        binding = next(b for b in resources.values()
                       if (textures[b.resource].width, textures[b.resource].height,
                           textures[b.resource].format.Name()) == (1280, 720, "R16G16B16A16_FLOAT"))
    else:
        binding = resources["textureUnitPS1"]
    save("display-hdr", binding, display)
    return exports


capture = rd.OpenCaptureFile()
replay = None
try:
    root.mkdir(parents=True, exist_ok=True)
    path = os.environ["BOTW_TARREY_RDC"]
    assert capture.OpenFile(path, "", None) == rd.ResultCode.Succeeded
    status, replay = capture.OpenCapture(rd.ReplayOptions(), None)
    assert status == rd.ResultCode.Succeeded, status
    report.write_text(json.dumps(trace(replay), indent=2), encoding="utf8")
except Exception:
    report.with_suffix(".log").write_text(traceback.format_exc(), encoding="utf8")
    raise
finally:
    if replay:
        replay.Shutdown()
    capture.Shutdown()

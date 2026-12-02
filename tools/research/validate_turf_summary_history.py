"""Read the native DrawTurf summary's source and history at three snow pixels."""

import json
import os
import sys
import traceback
from pathlib import Path

import renderdoc as rd


PROBES = ((95, 96, 40), (104, 80, 40), (107, 16, 88))
CONSUMER = 5158
SUBRESOURCE = rd.Subresource(0, 0, 0)


def unorm16_codes(value):
    return [round(component * 65535) for component in value.col.floatValue]


def inspect(replay):
    states = {}
    target = None
    for event, _, _ in PROBES:
        replay.SetFrameEvent(event, True)
        pipe = replay.GetPipelineState()
        destination = pipe.GetOutputTargets()[0].resource
        if target is None:
            target = destination
        assert target == destination, (event, destination)
        attachment = pipe.GetColorBlends()[0]
        rgb = attachment.colorBlend
        assert attachment.enabled and int(attachment.writeMask) == 15
        assert rgb.source == rd.BlendMultiplier.FactorAlpha
        assert rgb.destination == rd.BlendMultiplier.InvFactorAlpha
        assert rgb.operation == rd.BlendOperation.Add
        factor = replay.GetVulkanPipelineState().colorBlend.blendFactor[3]
        viewport = pipe.GetViewport(0)
        scissor = pipe.GetScissor(0)
        states[event] = {
            "constant_alpha": factor,
            "viewport": [viewport.x, viewport.y, viewport.width, viewport.height],
            "scissor": [scissor.x, scissor.y, scissor.width, scissor.height],
        }

    description = next(texture for texture in replay.GetTextures() if texture.resourceId == target)
    assert description.format.Name() == "R16G16B16A16_UNORM"
    assert description.width == description.height == 128
    replay.SetFrameEvent(CONSUMER, True)
    probes = []
    for event, x, y in PROBES:
        history = replay.PixelHistory(target, x, y, SUBRESOURCE, rd.CompType.Typeless)
        (fragment,) = [entry for entry in history if entry.eventId == event and entry.Passed()]
        before = unorm16_codes(fragment.preMod)
        source = unorm16_codes(fragment.shaderOut)
        after = unorm16_codes(fragment.postMod)
        alpha = states[event]["constant_alpha"]
        predicted = [round(a * (1 - alpha) + b * alpha) for a, b in zip(before[:3], source[:3])]
        assert predicted == after[:3], (event, predicted, after)
        probes.append({
            "event": event, "pixel": [x, y], "before": before,
            "source": source, "after": after, "rgb_prediction": predicted,
        })
    assert any(probe["source"][2] != probe["after"][2] for probe in probes)
    return {"target": str(target), "states": states, "probes": probes}


def main():
    out = Path(os.environ["BOTW_TURF_WRITERS_OUT"])
    report = out / "turf-summary-history-validation.json"
    capture = rd.OpenCaptureFile()
    replay = None
    try:
        assert capture.OpenFile(os.environ["BOTW_TURF_WRITERS_CAPTURE"], "", None) == rd.ResultCode.Succeeded
        status, replay = capture.OpenCapture(rd.ReplayOptions(), None)
        assert status == rd.ResultCode.Succeeded
        result = inspect(replay)
        report.write_text(json.dumps(result, indent=2), encoding="utf-8")
        return 0
    except Exception:
        report.with_suffix(".log").write_text(traceback.format_exc(), encoding="utf-8")
        return 1
    finally:
        if replay is not None:
            replay.Shutdown()
        capture.Shutdown()


sys.exit(main())

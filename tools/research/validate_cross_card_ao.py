"""Check the frame 4188 DrawCross fixture's effect on the camera depth and AO.

Run with qrenderdoc --python. BOTW_DAY_NIGHT_DIR holds the native frame.
BOTW_FOG_OUT holds renderer-cross-4188-{control,combined}_capture.rdc.
BOTW_CROSS_CAPTURE can override the experiment filename within that directory.
"""

import json
import os
import struct
import sys
import traceback
from pathlib import Path

import renderdoc as rd

OUT = Path(os.environ["BOTW_FOG_OUT"])
NATIVE = next(Path(os.environ["BOTW_DAY_NIGHT_DIR"]).glob("*frame4188.rdc"))
CONTROL = OUT / "renderer-cross-4188-control_capture.rdc"
EXPERIMENT = OUT / os.environ.get("BOTW_CROSS_CAPTURE", "renderer-cross-4188-combined_capture.rdc")
PS = rd.ShaderStage.Pixel
SUB = rd.Subresource(0, 0, 0)
BLOCKER = (492, 442)
RECEIVER = (239, 222)
BLOCKER_HALF = (246, 221)


def actions(items):
    for item in items:
        yield item
        yield from actions(item.children)


def depth_texture(pipe, textures):
    return next(textures[a.descriptor.resource] for a in pipe.GetReadOnlyResources(PS)
                if a.descriptor.resource in textures and textures[a.descriptor.resource].width == 1280
                and textures[a.descriptor.resource].format.Name() == "D32")


def depth(data, point, native=False):
    x, y = point
    value, = struct.unpack_from("<f", data, 4 * (1280 * y + x))
    return 1.0 / max(1 / 25000.0, 1.0 - value * (1.0 - 1 / 25000.0) if native else value)


def ao(data, point):
    x, y = point
    return data[4 * (640 * y + x) + 2]


def field_class(data, point):
    x, y = point
    return round(struct.unpack_from("<H", data, 2 * (640 * y + x))[0] / 257)


def inspect(replay, native=False, experiment=False):
    draws = list(actions(replay.GetRootActions()))
    textures = {texture.resourceId: texture for texture in replay.GetTextures()}
    if native:
        pre, expand = 6049, 10327
    else:
        for draw in reversed(draws):
            if draw.numIndices != 3 or draw.instanceOffset != 4:
                continue
            replay.SetFrameEvent(draw.eventId, False)
            shader = replay.GetPipelineState().GetShaderReflection(PS)
            if shader and shader.entryPoint == "expand":
                pre = expand = draw.eventId
                break
        else:
            raise ValueError("Main-view Expand draw missing")
    replay.SetFrameEvent(pre, True)
    tex = depth_texture(replay.GetPipelineState(), textures)
    field = bytes(replay.GetTextureData(tex.resourceId, SUB))
    replay.SetFrameEvent(expand, True)
    pipeline = replay.GetPipelineState()
    target = pipeline.GetOutputTargets()[5 if native else 0]
    packed = bytes(replay.GetTextureData(target.resource, SUB))
    class_data = bytes(replay.GetTextureData(pipeline.GetDepthTarget().resource, SUB))
    x, y = BLOCKER
    patch = [depth(field, (cx, cy), native)
             for cy in range(y - 6, y + 7) for cx in range(x - 6, x + 7)]
    result = {"expand": expand, "depth_reader": pre, "blocker_m": depth(field, BLOCKER, native),
              "receiver_ao_blue": ao(packed, RECEIVER), "blocker_ao_blue": ao(packed, BLOCKER_HALF),
              "receiver_class": field_class(class_data, RECEIVER),
              "blocker_half_class": field_class(class_data, BLOCKER_HALF),
              "patch_sub_20m": sum(v < 20.0 for v in patch)}
    if experiment:
        copied = {usage.eventId for usage in replay.GetUsage(tex.resourceId)
                  if usage.eventId < pre and usage.usage == rd.ResourceUsage.CopyDst}
        source = next((draw.copySource for draw in reversed(draws) if draw.eventId in copied),
                      tex.resourceId)
        # 4,768 generated cards at the recorded pose, six indices per card.
        candidates = []
        for draw in draws:
            if draw.eventId >= pre or draw.numIndices != 4768 * 6:
                continue
            replay.SetFrameEvent(draw.eventId, True)
            actual = replay.GetPipelineState().GetDepthTarget().resource
            candidates.append((draw.eventId, str(actual)))
            if actual != source:
                continue
            after = bytes(replay.GetTextureData(source, SUB))
            replay.SetFrameEvent(draw.eventId - 1, True)
            before = bytes(replay.GetTextureData(source, SUB))
            near = sum(value_a < value_b for (value_a,), (value_b,) in zip(
                struct.iter_unpack("<f", before), struct.iter_unpack("<f", after)))
            result["fixture_draw"] = {"event": draw.eventId, "cards": draw.numIndices // 6,
                                      "nearer_pixels": near,
                                      "before_at_blocker_m": depth(before, BLOCKER),
                                      "after_at_blocker_m": depth(after, BLOCKER)}
            break
        else:
            raise ValueError("Fixture depth draw missing from Expand's D32 input ({}, {})"
                             .format(source, candidates))
        for draw in draws:
            if not result["fixture_draw"]["event"] <= draw.eventId < pre:
                continue
            if draw.numIndices != 4768 * 6:
                continue
            replay.SetFrameEvent(draw.eventId, True)
            pipe = replay.GetPipelineState()
            shader = pipe.GetShaderReflection(PS)
            if shader is None or shader.entryPoint != "gbuffer_fragment":
                continue
            targets = pipe.GetOutputTargets()
            formats = {slot: textures[targets[slot].resource].format.Name() for slot in (0, 1, 3)}
            result["fixture_gbuffer_draw"] = {"event": draw.eventId, "formats": formats}
            break
    rx, ry = RECEIVER
    receiver_blue = [ao(packed, (cx, cy)) for cy in range(ry - 6, ry + 7)
                     for cx in range(rx - 6, rx + 7)]
    classes = [field_class(class_data, (cx, cy))
               for cy in range(ry - 6, ry + 7) for cx in range(rx - 6, rx + 7)]
    result["receiver_patch_zero_class"] = classes.count(0)
    result["receiver_patch_zero_class_and_blue"] = sum(
        kind == 0 and blue == 0 for kind, blue in zip(classes, receiver_blue))
    return result, patch, receiver_blue, classes


def replay(path, native=False, experiment=False):
    capture = rd.OpenCaptureFile()
    controller = None
    try:
        assert capture.OpenFile(str(path), "", None) == rd.ResultCode.Succeeded, path
        status, controller = capture.OpenCapture(rd.ReplayOptions(), None)
        assert status == rd.ResultCode.Succeeded, status
        return inspect(controller, native, experiment)
    finally:
        if controller:
            controller.Shutdown()
        capture.Shutdown()


stamp = EXPERIMENT.stem
with (OUT / (stamp + "-ao.log")).open("w", buffering=1) as log:
    sys.stdout = sys.stderr = log
    try:
        native, a, ao_native, class_native = replay(NATIVE, native=True)
        control, b, ao_control, _ = replay(CONTROL)
        experiment, c, ao_experiment, class_experiment = replay(EXPERIMENT, experiment=True)
        matched = [abs(ao_native[i] - ao_experiment[i])
                   for i, (n, e) in enumerate(zip(class_native, class_experiment)) if n == e == 4]
        result = {"native": native, "control": control, "experiment": experiment,
                  "patch": {"full_pixel": BLOCKER, "sample_count": len(a),
                            "control_depth_mae_m": sum(abs(x-y) for x,y in zip(a,b))/len(a),
                            "experiment_depth_mae_m": sum(abs(x-y) for x,y in zip(a,c))/len(a),
                            "nearer_than_20m_only_native": sum(x < 20.0 <= y for x,y in zip(a,c)),
                            "nearer_than_20m_only_experiment": sum(y < 20.0 <= x for x,y in zip(a,c))},
                  "receiver_patch": {"half_pixel": RECEIVER, "sample_count": len(ao_native),
                                     "both_class4": len(matched),
                                     "both_class4_blue_mae_codes": sum(matched)/len(matched) if matched else None,
                                     "control_blue_mae_codes": sum(abs(x-y) for x,y in zip(
                                         ao_native, ao_control))/len(ao_native),
                                     "experiment_blue_mae_codes": sum(abs(x-y) for x,y in zip(
                                         ao_native, ao_experiment))/len(ao_native)}}
        (OUT / (stamp + "-ao.json")).write_text(json.dumps(result, indent=2))
        print(json.dumps(result, indent=2))
    except Exception:
        traceback.print_exc()
        sys.exit(1)
    sys.exit(0)

"""Regenerate a local CloudCaptureState JSON from a Wii U v208 reference.

Run inside qrenderdoc with BOTW_CLOUD_CAPTURE, BOTW_CLOUD_FRAME, and
BOTW_CLOUD_STATE_OUT set. Only the listed fixed-camera captures are supported.
Set BOTW_CLOUD_ROUTE=cube to read the cube-face draws instead of the main view.
"""

import json
import math
import os
import struct
import sys
import traceback
from pathlib import Path

import renderdoc as rd


EVENTS = {
    4188: (13054, 13058),
    12902: (11416, 11420),
    78333: (15291, 15295),
    85916: (13005, 13009),
}
CUBE_EVENTS = {78333: (1533, 1537)}
ROW_COUNT = 19
INDEX_COUNT = 1656


def actions_below(nodes):
    for node in nodes:
        yield node
        yield from actions_below(node.children)


def constant_rows(replay, state, stage):
    shader = state.GetShaderReflection(stage)
    block, = (
        item.descriptor for item in state.GetConstantBlocks(stage)
        if shader.constantBlocks[item.access.index].name == "ufBlock_var"
    )
    size = ROW_COUNT * 16
    if block.byteSize < size:
        raise ValueError(f"short {stage} constant block: {block.byteSize} bytes")
    raw = replay.GetBufferData(block.resource, block.byteOffset, size)
    rows = list(struct.iter_unpack("<4f", raw))
    if len(rows) != ROW_COUNT or not all(math.isfinite(v) for row in rows for v in row):
        raise ValueError(f"invalid {stage} constant rows")
    return rows


def layer_state(replay, event):
    replay.SetFrameEvent(event, True)
    state = replay.GetPipelineState()
    vertex = constant_rows(replay, state, rd.ShaderStage.Vertex)
    pixel = constant_rows(replay, state, rd.ShaderStage.Pixel)
    texture_count = len(state.GetReadOnlyResources(rd.ShaderStage.Pixel))
    if texture_count not in (2, 4):
        raise ValueError(f"E{event} has {texture_count} cloud textures")

    alpha = pixel[12 if texture_count == 4 else 10]
    threshold = alpha[2]
    blend = vertex[18][0]
    if not (0.0 <= threshold <= 1.0 and 0.0 <= blend <= 1.0):
        raise ValueError(f"E{event} has an invalid alpha threshold or texture blend")
    return {
        "height_m": vertex[13][1],
        "density": pixel[8][2],
        "alpha_mul": alpha[1] if threshold == 1.0 else alpha[1] * (1.0 - threshold),
        "alpha_threshold": threshold,
        "base_tex_scale": vertex[17][3],
        "distortion": pixel[8][1],
        "scroll": vertex[0][:2],
        # PS 449: pixel[8][3] = mNoiseSpeed1X, pixel[7][:3] = (1Y, 2X, 2Y).
        "noise_offset": (pixel[8][3], *pixel[7][:3]),
        "texture_blend": blend,
        "density_spot": vertex[1],
    }


def export(capture_path, events):
    capture = rd.OpenCaptureFile()
    replay = None
    try:
        status = capture.OpenFile(capture_path, "", None)
        if status != rd.ResultCode.Succeeded:
            raise ValueError(f"cannot open the capture: {status}")
        status, replay = capture.OpenCapture(rd.ReplayOptions(), None)
        if status != rd.ResultCode.Succeeded:
            raise ValueError(f"cannot replay the capture: {status}")

        actions = {action.eventId: action for action in actions_below(replay.GetRootActions())}
        result = {}
        for name, event in zip(("upper", "lower"), events):
            action = actions.get(event)
            if not action or action.numIndices != INDEX_COUNT:
                raise ValueError(f"expected a {INDEX_COUNT}-index cloud draw at E{event}")
            result[name] = layer_state(replay, event)
        return result
    finally:
        if replay:
            replay.Shutdown()
        capture.Shutdown()


def main():
    capture = os.environ["BOTW_CLOUD_CAPTURE"]
    frame = int(os.environ["BOTW_CLOUD_FRAME"])
    output = Path(os.environ["BOTW_CLOUD_STATE_OUT"])
    route = os.environ.get("BOTW_CLOUD_ROUTE", "main")
    if route not in ("main", "cube"):
        raise ValueError(f"unknown cloud route: {route}")
    events = (CUBE_EVENTS if route == "cube" else EVENTS).get(frame)
    if events is None:
        raise ValueError(f"unsupported fixed-camera frame for the {route} route: {frame}")
    if output.exists():
        raise ValueError(f"cloud state already exists: {output}")
    result = export(capture, events)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        output = Path(os.environ["BOTW_CLOUD_STATE_OUT"])
        output.parent.mkdir(parents=True, exist_ok=True)
        output.with_suffix(".log").write_text(traceback.format_exc(), encoding="utf-8")
        sys.exit(1)
    sys.exit(0)

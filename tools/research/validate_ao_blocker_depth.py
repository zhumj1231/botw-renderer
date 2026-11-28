"""Reproduce the frame 4188 ambient-occlusion blocker depth comparison.

Run with qrenderdoc --python. Set BOTW_DAY_NIGHT_DIR to the native capture
directory and BOTW_FOG_OUT to the directory with the final-field capture.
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
RENDERER = OUT / "renderer-paired-4188-final-field_capture.rdc"
SUBRESOURCE = rd.Subresource(0, 0, 0)
POINT = (492, 442)
ORIGINAL_HALF_DEPTH = 6049
HOST_DEPTH_RESET = 18156


def actions(items):
    for item in items:
        yield item
        yield from actions(item.children)


def report_depth(replay, reader_event, native):
    stage = rd.ShaderStage.Pixel
    replay.SetFrameEvent(reader_event, True)
    pipeline = replay.GetPipelineState()
    textures = {texture.resourceId: texture for texture in replay.GetTextures()}
    depth = next(
        access.descriptor.resource
        for access in pipeline.GetReadOnlyResources(stage)
        if access.descriptor.resource in textures
        and textures[access.descriptor.resource].width == 1280
        and textures[access.descriptor.resource].format.Name() == "D32"
    )

    def read():
        return bytes(replay.GetTextureData(depth, SUBRESOURCE))

    def code(data, x, y):
        return struct.unpack_from("<f", data, 4 * (y * 1280 + x))[0]

    def metres(value):
        if native:
            return 1.0 / (1.0 - value * (1.0 - 1.0 / 25000.0))
        return 1.0 / value if value > 0.0 else 25000.0

    x, y = POINT
    field = read()
    sampled = code(field, x, y)
    patch = [
        [metres(code(field, col, row)) for col in range(x - 6, x + 7)]
        for row in range(y - 6, y + 7)
    ]
    events = {draw.eventId: draw for draw in actions(replay.GetRootActions())}
    copies = [
        use.eventId for use in replay.GetUsage(depth)
        if use.eventId < reader_event and use.usage == rd.ResourceUsage.CopyDst
    ]
    source_event = max(copies, default=reader_event)
    if copies:
        depth = events[source_event].copySource
    if native:
        replay.SetFrameEvent(source_event - 1, True)
        history = replay.PixelHistory(depth, x, y, SUBRESOURCE, rd.CompType.Typeless)
        hits = [
            (change.eventId, change.primitiveID, change.postMod.depth)
            for change in history
            if change.Passed() and change.preMod.depth != change.postMod.depth
        ]
        event, primitive, terminal = hits[-1]
        assert abs(terminal - sampled) < 1e-7, (terminal, sampled)
    else:
        # PixelHistory misses the later write in this indirect group. Probe the
        # D32 attachment after each relevant replay event instead. Depth is
        # monotonic in reverse Z here after the only clear in the interval.
        candidates = sorted({
            use.eventId for use in replay.GetUsage(depth)
            if HOST_DEPTH_RESET < use.eventId < source_event
            and use.usage == rd.ResourceUsage.DepthStencilTarget
        })

        def at(candidate):
            replay.SetFrameEvent(candidate, True)
            return code(read(), x, y)

        lo, hi = 0, len(candidates) - 1
        assert at(candidates[lo]) < sampled == at(candidates[hi])
        while lo < hi:
            pivot = (lo + hi) // 2
            if at(candidates[pivot]) >= sampled:
                hi = pivot
            else:
                lo = pivot + 1
        event = candidates[lo]
        assert at(candidates[lo - 1]) < sampled == at(event)
        primitive = None
    return {
        "reader_event": reader_event,
        "depth_writer_event": event,
        "writer_index_count": events[event].numIndices,
        "primitive": primitive,
        "depth_metres": metres(sampled),
        "patch_metres": patch,
    }


def replay(path, event, native):
    capture = rd.OpenCaptureFile()
    controller = None
    try:
        assert capture.OpenFile(str(path), "", None) == rd.ResultCode.Succeeded
        status, controller = capture.OpenCapture(rd.ReplayOptions(), None)
        assert status == rd.ResultCode.Succeeded, status
        return report_depth(controller, event, native)
    finally:
        if controller:
            controller.Shutdown()
        capture.Shutdown()


with (OUT / "ao-blocker-validation.log").open("w", buffering=1) as log:
    sys.stdout = sys.stderr = log
    try:
        host_event = int(os.environ["BOTW_HOST_EXPAND_EVENT"])
        native = replay(NATIVE, ORIGINAL_HALF_DEPTH, True)
        host = replay(RENDERER, host_event, False)
        pairs = [
            (a, b)
            for left, right in zip(native["patch_metres"], host["patch_metres"])
            for a, b in zip(left, right)
        ]
        result = {
            "full_pixel": POINT,
            "native": native,
            "renderer": host,
            "sub_20m_counts": {
                "native": sum(a < 20.0 for a, _ in pairs),
                "renderer": sum(b < 20.0 for _, b in pairs),
                "native_only": sum(a < 20.0 <= b for a, b in pairs),
            },
        }
        (OUT / "ao-blocker-validation.json").write_text(json.dumps(result, indent=2))
        print({key: value for key, value in result.items() if key not in ("native", "renderer")})
        for side in ("native", "renderer"):
            print(side, {key: value for key, value in result[side].items() if key != "patch_metres"})
    except Exception:
        traceback.print_exc()
        sys.exit(1)
    sys.exit(0)

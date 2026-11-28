"""Trace native D16 shadow writers at the largest night residual hotspots."""
import json
import math
import os
import sys
import traceback
from pathlib import Path

import renderdoc as rd

OUT = Path(os.environ["BOTW_FOG_OUT"])
NATIVE = next(Path(os.environ["BOTW_DAY_NIGHT_DIR"]).glob("*frame12902.rdc"))
SUB = rd.Subresource(0, 0, 0)
COPY = 8657
CLEAR = 5543
VS = rd.ShaderStage.Vertex
MASK = os.environ.get("BOTW_SHADOW_RESIDUAL_MASK", "5599")
REPORT = "night-shadow-residual-writers" if MASK == "5599" else f"night-shadow-residual-writers-{MASK}"


def walk(items):
    for item in items:
        yield item
        yield from walk(item.children)


def run(replay, rows, screen_bounds):
    actions = {item.eventId: item for item in walk(replay.GetRootActions())}
    source = actions[COPY].copySource
    hot = json.loads((OUT / f"shadow-caster-contribution-{MASK}.json").read_text())["residual_hotspots"]
    result = []
    bounds = {}
    for item in hot:
        x, y = item["example"]["near_map_center"]
        replay.SetFrameEvent(COPY - 1, True)
        history = replay.PixelHistory(source, x, y, SUB, rd.CompType.Typeless)
        rx, ry = item["example"]["half_xy"]
        z = item["example"]["depth_m"]
        f = math.tan(math.radians(25))
        point = ((2*(rx+0.5)/640-1)*z*f*1280/720, (1-2*(ry+0.5)/360)*z*f, -z, 1)
        h = [sum(i*j for i, j in zip(point, row)) for row in rows]
        receiver = h[2]/h[3] + 0.002
        writers = [mod for mod in history if CLEAR < mod.eventId < COPY and mod.Passed()
                   and mod.postMod.depth != mod.preMod.depth and mod.eventId in actions
                   and actions[mod.eventId].numIndices]
        if not writers:
            result.append(dict(item, writers=[]))
            continue
        frames = []
        first = next((mod for mod in writers
                      if 1-mod.preMod.depth <= receiver < 1-mod.postMod.depth), None)
        for mod in writers[-3:]:
            replay.SetFrameEvent(mod.eventId, True)
            p = replay.GetPipelineState()
            frames.append({
                "event": mod.eventId, "primitive": mod.primitiveID,
                "before": mod.preMod.depth, "after": mod.postMod.depth,
                "indices": actions[mod.eventId].numIndices, "vs": str(p.GetShader(VS)),
                "attributes": [[a.name, a.format.Name()] for a in p.GetVertexInputs() if a.used],
            })
        selected = {writers[-1].eventId}
        if first:
            selected.add(first.eventId)
        for event in selected:
            if event not in bounds:
                bounds[event] = screen_bounds(replay, actions[event])
        result.append(dict(item, writers=frames, first_possible_occluder=first.eventId if first else None,
                           selected_caster_main_view={event: bounds[event] for event in sorted(selected)}))
    return result


with (OUT / (REPORT + ".log")).open("w", buffering=1) as log:
    sys.stdout = sys.stderr = log
    cap = rd.OpenCaptureFile()
    replay = None
    try:
        sys.path.insert(0, os.environ["BOTW_RESEARCH_TOOLS"])
        from validate_shadow_caster_contribution import rows, screen_bounds

        assert cap.OpenFile(str(NATIVE), "", None) == rd.ResultCode.Succeeded
        status, replay = cap.OpenCapture(rd.ReplayOptions(), None)
        assert status == rd.ResultCode.Succeeded
        results = run(replay, rows, screen_bounds)
        (OUT / (REPORT + ".json")).write_text(json.dumps(results, indent=2))
        for row in results:
            print(row)
    except Exception:
        traceback.print_exc()
        sys.exit(1)
    finally:
        if replay:
            replay.Shutdown()
        cap.Shutdown()
    sys.exit(0)

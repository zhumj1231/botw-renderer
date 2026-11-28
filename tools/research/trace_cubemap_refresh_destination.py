"""Compare the refresh blend destination to the previously published mip.

Run with qrenderdoc --python. Set BOTW_CUBE_CAPTURE, BOTW_CUBE_EVENTS
(comma-separated event:mip:face triples), and BOTW_CUBE_DEST_REPORT (JSON output).
"""

import json
import os
from pathlib import Path
import sys
import traceback

import renderdoc as rd


def action_events(actions):
    for action in actions:
        yield action.eventId
        yield from action_events(action.children)


def inspect(replay, events):
    textures = {str(tex.resourceId): tex for tex in replay.GetTextures()}
    names = {str(resource.resourceId): resource.name for resource in replay.GetResources()}
    published = next(tex for tex in textures.values()
                     if names[str(tex.resourceId)] == "tex_3d1ee800_fmt0816")
    previous = sorted(action_events(replay.GetRootActions()))

    def read(resource, mip, layer):
        return bytes(replay.GetTextureData(resource, rd.Subresource(mip, layer, 0)))

    rows = []
    for event, mip, face in events:
        replay.SetFrameEvent(event, True)
        target = replay.GetPipelineState().GetOutputTargets()[0]
        destination = textures[str(target.resource)]
        if target.firstSlice != face or destination.width >> target.firstMip != published.width >> mip:
            raise ValueError("Target extent or face mismatch at E{}".format(event))
        if destination.resourceId == published.resourceId and (mip, face) != (
            target.firstMip, target.firstSlice
        ):
            raise ValueError("Published mip or face mismatch at E{}".format(event))
        prefix = max(item for item in previous if item < event)
        after = read(destination.resourceId, target.firstMip, target.firstSlice)
        replay.SetFrameEvent(prefix, True)
        before = read(destination.resourceId, target.firstMip, target.firstSlice)
        old = read(published.resourceId, mip, face)
        if not before or len(before) != len(old) or len(after) != len(old):
            raise ValueError("Target size mismatch at E{}".format(event))
        rows.append({
            "event": event,
            "prefix": prefix,
            "target": names[str(destination.resourceId)],
            "mip": mip,
            "face": face,
            "pre_draw_matches_previous_published": before == old,
            "pre_draw_all_zero": not any(before),
            "draw_changed_destination": before != after,
            "earlier_uses": [
                [use.eventId, str(use.usage)] for use in replay.GetUsage(destination.resourceId)
                if use.eventId < event
            ][-20:],
        })
    return rows


def main():
    report = Path(os.environ["BOTW_CUBE_DEST_REPORT"])
    capture = rd.OpenCaptureFile()
    replay = None
    try:
        result = capture.OpenFile(os.environ["BOTW_CUBE_CAPTURE"], "", None)
        if result != rd.ResultCode.Succeeded:
            raise RuntimeError(str(result))
        result, replay = capture.OpenCapture(rd.ReplayOptions(), None)
        if result != rd.ResultCode.Succeeded:
            raise RuntimeError(str(result))
        events = [tuple(map(int, item.split(":")))
                  for item in os.environ["BOTW_CUBE_EVENTS"].split(",")]
        report.write_text(json.dumps(inspect(replay, events), indent=2), encoding="utf-8")
    except Exception:
        report.with_suffix(".error.txt").write_text(traceback.format_exc(), encoding="utf-8")
        raise
    finally:
        if replay:
            replay.Shutdown()
        capture.Shutdown()


main()
sys.exit(0)

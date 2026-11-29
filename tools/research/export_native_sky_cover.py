"""Export the full and quarter R16 sky-cover textures from a local Wii U capture.

Run with qrenderdoc --python and set BOTW_RAIN_CAPTURE, BOTW_RAIN_REPORT
and BOTW_RAIN_COVER_EVENT. Only 96x96 and 192x192 R16_UNORM candidates are
exported. Use shader resource usage in the report to identify each surface.
"""

import json
import os
import traceback
from pathlib import Path
import renderdoc as rd

out = Path(os.environ["BOTW_RAIN_REPORT"])
capture = rd.OpenCaptureFile()
replay = None
try:
    assert capture.OpenFile(os.environ["BOTW_RAIN_CAPTURE"], "", None) == rd.ResultCode.Succeeded
    status, replay = capture.OpenCapture(rd.ReplayOptions(), None)
    assert status == rd.ResultCode.Succeeded, str(status)
    replay.SetFrameEvent(int(os.environ["BOTW_RAIN_COVER_EVENT"]), True)
    names = {resource.resourceId: resource.name for resource in replay.GetResources()}
    records = []
    for t in replay.GetTextures():
        if t.width != t.height or t.width not in (96, 192) or t.format.Name() != "R16_UNORM":
            continue
        values = bytes(replay.GetTextureData(t.resourceId, rd.Subresource(0, 0, 0)))
        assert len(values) == 2 * t.width * t.height, len(values)
        name = names[t.resourceId]
        (out.parent / (name + ".r16")).write_bytes(values)
        records.append({
            "name": name,
            "width": t.width,
            "usage": [[a.eventId, str(a.usage)] for a in replay.GetUsage(t.resourceId)],
        })
    out.write_text(json.dumps({"textures": records}, indent=2), encoding="utf-8")
except Exception:
    out.write_text(json.dumps({"error": traceback.format_exc()}), encoding="utf-8")
finally:
    if replay:
        replay.Shutdown()
    capture.Shutdown()

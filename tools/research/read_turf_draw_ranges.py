"""Extract DrawTurf tile submissions via RenderDoc.

Set BOTW_TURF_RDC and BOTW_TURF_LIST_REPORT. The defaults audit the
78333 hillside cohort. Override BOTW_TURF_ANCHOR and BOTW_TURF_RANGE
(inclusive event IDs, comma-separated) for other captures.
"""

import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import traceback

import renderdoc as rd


def walk(actions):
    for action in actions:
        yield action
        yield from walk(action.children)


def extract(controller, anchor, first_event, last_event):
    vertex = rd.ShaderStage.Vertex
    actions = {a.eventId: a for a in walk(controller.GetRootActions()) if a.numIndices}
    controller.SetFrameEvent(anchor, True)
    pipe = controller.GetPipelineState()
    template_buffer, = pipe.GetVBuffers()
    shader = pipe.GetShader(vertex)
    block_size = 6400 * 3 * 8
    packed = bytes(controller.GetBufferData(
        template_buffer.resourceId, template_buffer.byteOffset, 4 * block_size))
    assert len(packed) == 4 * block_size
    digests = [hashlib.sha256(packed[i:i + block_size]).hexdigest()
               for i in range(0, len(packed), block_size)]

    tiles = []
    for usage in controller.GetUsage(template_buffer.resourceId):
        if (usage.usage != rd.ResourceUsage.VertexBuffer
                or usage.eventId not in actions
                or not first_event <= usage.eventId <= last_event):
            continue
        action = actions[usage.eventId]
        controller.SetFrameEvent(action.eventId, False)
        pipe = controller.GetPipelineState()
        if pipe.GetShader(vertex) != shader:
            continue
        reflection = pipe.GetShaderReflection(vertex)
        block, = (b.descriptor for b in pipe.GetConstantBlocks(vertex)
                  if reflection.constantBlocks[b.access.index].name == "ufBlock_var")
        values = struct.unpack("<76f", controller.GetBufferData(block.resource, block.byteOffset, 304))
        index = pipe.GetIBuffer()
        offset = index.byteOffset + index.byteStride * action.indexOffset
        fmt = {2: "<H", 4: "<I"}[index.byteStride]
        first, = struct.unpack(fmt, controller.GetBufferData(index.resourceId, offset, index.byteStride))
        assert action.numIndices % 3 == 0
        tiles.append({
            "eid": action.eventId,
            "origin": values[6:8],
            "size": values[4:6],
            "triangles": action.numIndices // 3,
            "first_vertex": first + action.baseVertex,
            "instance_count": action.numInstances,
            "length_focus_uv": values[26:28],
        })
    assert any(t["eid"] == anchor for t in tiles)
    return {"digests": digests, "tiles": tiles}


report = Path(os.environ["BOTW_TURF_LIST_REPORT"])
capture = rd.OpenCaptureFile()
controller = None
try:
    assert capture.OpenFile(os.environ["BOTW_TURF_RDC"], "", None) == rd.ResultCode.Succeeded
    code, controller = capture.OpenCapture(rd.ReplayOptions(), None)
    assert code == rd.ResultCode.Succeeded, code
    anchor = int(os.environ.get("BOTW_TURF_ANCHOR", "6069"))
    first_event, last_event = map(int, os.environ.get("BOTW_TURF_RANGE", "5800,6300").split(","))
    result = extract(controller, anchor, first_event, last_event)
    report.write_text(json.dumps(result, indent=2), encoding="utf-8")
except Exception:
    report.with_suffix(".log").write_text(traceback.format_exc(), encoding="utf-8")
    sys.exit(1)
finally:
    if controller:
        controller.Shutdown()
    capture.Shutdown()
sys.exit(0)

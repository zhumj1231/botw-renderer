"""Export 85916 rain billboard post-VS vertices for native/viewer comparisons.

Run under qrenderdoc --python with BOTW_RAIN_CAPTURE, BOTW_RAIN_REPORT
and BOTW_RAIN_EVENTS (comma-separated draw event IDs) set. Capture and
reports stay local. Use a fresh directory for each capture. Each record
contains four packed VS records
in ascending original index order.
"""

import json
import os
from pathlib import Path
import struct
import traceback

import renderdoc as rd


def export_billboards(replay, action, directory):
    """Read the unique vertices of each six-index billboard in draw order."""
    event = action.eventId
    replay.SetFrameEvent(event, True)
    pipe = replay.GetPipelineState()
    view = pipe.GetViewport(0)
    signature = pipe.GetShaderReflection(rd.ShaderStage.Vertex).outputSignature
    output = directory / ("billboards-e{}.bin".format(event))
    stride = None
    billboard_count = 0
    missing_instances = 0
    with output.open("xb") as target:
        for instance in range(action.numInstances):
            mesh = replay.GetPostVSData(instance, 0, rd.MeshDataStage.VSOut)
            if mesh.numIndices == 0:
                missing_instances += 1
                continue
            if stride is None:
                stride = mesh.vertexByteStride
            assert stride == mesh.vertexByteStride and stride % 4 == 0
            assert mesh.numIndices % 6 == 0 and mesh.indexByteStride in (2, 4)
            fmt = "<H" if mesh.indexByteStride == 2 else "<I"
            raw = replay.GetBufferData(mesh.indexResourceId, mesh.indexByteOffset,
                                       mesh.numIndices * mesh.indexByteStride)
            indices = [index for index, in struct.iter_unpack(fmt, raw)]
            assert len(indices) == mesh.numIndices
            vertices = replay.GetBufferData(mesh.vertexResourceId, mesh.vertexByteOffset,
                                            (max(indices) + 1) * stride)
            assert len(vertices) == (max(indices) + 1) * stride
            for i in range(0, len(indices), 6):
                quad = sorted(set(indices[i:i + 6]))
                assert len(quad) == 4, (event, instance, i, quad)
                for index in quad:
                    target.write(vertices[index * stride:(index + 1) * stride])
                billboard_count += 1
    return {
        "event": event, "submitted_instances": action.numInstances,
        "billboards": billboard_count, "missing_instances": missing_instances,
        "stride": stride, "file": output.name,
        "viewport": [view.x, view.y, view.width, view.height],
        "signature": [[s.varName, s.compCount, str(s.systemValue)] for s in signature],
    }


if __name__ == "__main__":
    report = Path(os.environ["BOTW_RAIN_REPORT"])
    capture = rd.OpenCaptureFile()
    replay = None
    try:
        status = capture.OpenFile(os.environ["BOTW_RAIN_CAPTURE"], "", None)
        assert status == rd.ResultCode.Succeeded, str(status)
        status, replay = capture.OpenCapture(rd.ReplayOptions(), None)
        assert status == rd.ResultCode.Succeeded, str(status)
        pending = list(replay.GetRootActions())
        actions = {}
        while pending:
            action = pending.pop()
            actions[action.eventId] = action
            pending.extend(action.children)
        events = map(int, os.environ["BOTW_RAIN_EVENTS"].split(","))
        result = [export_billboards(replay, actions[event], report.parent) for event in events]
        report.write_text(json.dumps({"draws": result}, indent=2), encoding="utf-8")
    except Exception:
        report.write_text(json.dumps({"error": traceback.format_exc()}), encoding="utf-8")
    finally:
        if replay:
            replay.Shutdown()
        capture.Shutdown()

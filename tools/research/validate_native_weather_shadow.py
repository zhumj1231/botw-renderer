"""Check whether native field visibility and the analyzer use the same weather ratio."""
import hashlib
import json
import os
import struct
import sys
import traceback
from pathlib import Path

import renderdoc as rd

OUT = Path(os.environ["BOTW_FOG_OUT"])
ROOT = Path(os.environ["BOTW_WEATHER_ROOT"])
TABLE = ((78333, 11585, 12655), (85916, 9273, 10343),
         (133790, 11007, 11964), (142924, 10404, 11337))
PS = rd.ShaderStage.Pixel


def walk(items):
    for item in items:
        yield item
        yield from walk(item.children)


def read_constant(replay, pipeline, name, vector):
    shader = pipeline.GetShaderReflection(PS)
    descriptor = next(access.descriptor for access in pipeline.GetConstantBlocks(PS)
                      if shader.constantBlocks[access.access.index].name == name)
    offset = descriptor.byteOffset + 16 * vector
    return struct.unpack("<4f", bytes(replay.GetBufferData(descriptor.resource, offset, 16)))


def inspect(replay, expand, preshade):
    replay.SetFrameEvent(expand, True)
    p = replay.GetPipelineState()
    depth_off = read_constant(replay, p, "uniformBlockPS10_var", 1)[1]
    world_off = read_constant(replay, p, "uniformBlockPS10_var", 2)[2]
    scale = read_constant(replay, p, "uniformBlockPS10_var", 3)[2]
    candidates = []
    textures = {texture.resourceId: texture for texture in replay.GetTextures()}
    for action in walk(replay.GetRootActions()):
        if not expand < action.eventId < preshade or not action.outputs or not action.numIndices:
            continue
        target = textures.get(action.outputs[0])
        if not target or target.format.Name() != "R16_FLOAT":
            continue
        replay.SetFrameEvent(action.eventId, False)
        p = replay.GetPipelineState()
        vp = p.GetViewport(0)
        if (abs(vp.width), abs(vp.height)) != (2, 2):
            continue
        shader = p.GetShaderReflection(PS)
        if not shader or not p.GetConstantBlocks(PS):
            continue
        replay.SetFrameEvent(action.eventId, True)
        v = read_constant(replay, replay.GetPipelineState(), "ufBlock_var", 0)[0]
        digest = hashlib.sha256(bytes(shader.rawBytes)).hexdigest()
        candidates.append({"eid": action.eventId, "force_shadow_ratio": v, "shader_sha256": digest})
    assert len(candidates) == 1, candidates
    return {"expand_eid": expand, "depth_shadow_scale": scale, "depth_shadow_off": depth_off,
            "world_shadow_off": world_off, "analyzer": candidates[0]}


def run():
    results = {}
    for frame, expand, preshade in TABLE:
        cap = rd.OpenCaptureFile()
        replay = None
        path = next(ROOT.glob(f"*frame{frame}.rdc"))
        try:
            assert cap.OpenFile(str(path), "", None) == rd.ResultCode.Succeeded
            status, replay = cap.OpenCapture(rd.ReplayOptions(), None)
            assert status == rd.ResultCode.Succeeded, status
            results[frame] = inspect(replay, expand, preshade)
        finally:
            if replay:
                replay.Shutdown()
            cap.Shutdown()
    return results


with (OUT / "weather-shadow-ratio.log").open("w", buffering=1) as log:
    sys.stdout = sys.stderr = log
    try:
        data = run()
        (OUT / "weather-shadow-ratio.json").write_text(json.dumps(data, indent=2))
        for frame, values in data.items():
            print(frame, values)
    except Exception:
        traceback.print_exc()
        sys.exit(1)
    sys.exit(0)

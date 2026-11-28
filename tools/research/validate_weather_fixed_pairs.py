"""Audit camera and stable geometry for the fixed weather baseline pairs."""

import hashlib
import json
import math
import os
import struct
import sys
import traceback
from pathlib import Path

import renderdoc as rd

ROOT = Path(os.environ["BOTW_WEATHER_ROOT"])
OUT = Path(os.environ["BOTW_FOG_OUT"])
PAIRS = {
    "clear_rain": ((78333, 11585), (85916, 9273)),
    "snow_night_day": ((133790, 11007), (142924, 10404)),
}
PS = rd.ShaderStage.Pixel
SUB = rd.Subresource(0, 0, 0)


def inspect(frame, eid):
    capture = rd.OpenCaptureFile()
    replay = None
    path = next(ROOT.glob(f"*frame{frame}.rdc"))
    try:
        assert capture.OpenFile(str(path), "", None) == rd.ResultCode.Succeeded
        status, replay = capture.OpenCapture(rd.ReplayOptions(), None)
        assert status == rd.ResultCode.Succeeded
        replay.SetFrameEvent(eid, True)
        pipeline = replay.GetPipelineState()
        shader = pipeline.GetShaderReflection(PS)
        textures = {texture.resourceId: texture for texture in replay.GetTextures()}
        depth = next(access.descriptor.resource for access in pipeline.GetReadOnlyResources(PS)
                     if access.descriptor.resource in textures
                     and (textures[access.descriptor.resource].width,
                          textures[access.descriptor.resource].height,
                          textures[access.descriptor.resource].format.Name()) == (640, 360, "R32_FLOAT"))
        ctx = next(access.descriptor for access in pipeline.GetConstantBlocks(PS)
                   if shader.constantBlocks[access.access.index].name.replace("_var", "") == "uniformBlockPS1")
        data = bytes(replay.GetBufferData(ctx.resource, ctx.byteOffset, 15 * 16))
        constants = list(struct.iter_unpack("<4f", data))
        view = constants[11:14]
        direction = [-row[2] for row in view]
        return {
            "frame": frame,
            "expand_eid": eid,
            "shader_sha256": hashlib.sha256(bytes(shader.rawBytes)).hexdigest(),
            "xyz_m": [row[3] for row in view],
            "basis": [row[:3] for row in view],
            "yaw_deg": math.degrees(math.atan2(-direction[0], -direction[2])),
            "pitch_deg": math.degrees(math.asin(direction[1])),
            "fovy_deg": math.degrees(2 * math.atan(1 / constants[8][1])),
            "clip_m": list(constants[14][:2]),
            "depth": bytes(replay.GetTextureData(depth, SUB)),
            "classes": bytes(replay.GetTextureData(pipeline.GetDepthTarget().resource, SUB)),
        }
    finally:
        if replay:
            replay.Shutdown()
        capture.Shutdown()


def pair(first, second):
    a, b = first, second
    assert a["clip_m"] == b["clip_m"] and a["shader_sha256"] == b["shader_sha256"]
    assert a["fovy_deg"] == b["fovy_deg"]
    x = a.pop("depth")
    y = b.pop("depth")
    c = a.pop("classes")
    d = b.pop("classes")
    common = near = 0
    metres = a["clip_m"][1] - a["clip_m"][0]
    for i, ((m,), (n,)) in enumerate(zip(struct.iter_unpack("<f", x), struct.iter_unpack("<f", y))):
        if struct.unpack_from("<H", c, 2*i)[0] == struct.unpack_from("<H", d, 2*i)[0] == 1028:
            common += 1
            near += abs(m - n) * metres <= 0.02
    distance = math.sqrt(sum((i - j) ** 2 for i, j in zip(a["xyz_m"], b["xyz_m"])))
    return {"frames": [a, b], "camera_distance_m": distance,
            "max_basis_delta": max(abs(i - j) for A, B in zip(a["basis"], b["basis"])
                                   for i, j in zip(A, B)),
            "common_field_half_pixels": common,
            "common_field_depth_within_2cm": near}


with (OUT / "weather-fixed-pairs.log").open("w", buffering=1) as log:
    sys.stdout = sys.stderr = log
    try:
        report = {name: pair(*(inspect(frame, eid) for frame, eid in frames))
                  for name, frames in PAIRS.items()}
        (OUT / "weather-fixed-pairs.json").write_text(json.dumps(report, indent=2))
        for name, values in report.items():
            print(name, values)
    except Exception:
        traceback.print_exc()
        sys.exit(1)
    sys.exit(0)

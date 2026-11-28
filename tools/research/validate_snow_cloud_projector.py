"""Audit the cloud projector in the JP v208 snow-day fixed-camera baseline.

Run with qrenderdoc --python. BOTW_WEATHER_ROOT contains the original capture.
BOTW_FOG_OUT is the output directory. If the cloud-offset viewer capture is
present there, compare its bound texture with the original at all mip levels.
BOTW_SNOW_VIEWER_CAPTURE can select a different viewer capture in that folder.
"""

import hashlib
import json
import os
import struct
import sys
import traceback
from pathlib import Path

import renderdoc as rd

OUT = Path(os.environ["BOTW_FOG_OUT"])
NATIVE = next(Path(os.environ["BOTW_WEATHER_ROOT"]).glob("*frame142924.rdc"))
VIEWER = OUT / os.environ.get(
    "BOTW_SNOW_VIEWER_CAPTURE", "renderer-weather-cloud-offset-142924_capture.rdc")
PS = rd.ShaderStage.Pixel


def actions(items):
    for item in items:
        yield item
        yield from actions(item.children)


def inspect(replay, native):
    textures = {texture.resourceId: texture for texture in replay.GetTextures()}
    if native:
        event = 11337
    else:
        for draw in reversed(list(actions(replay.GetRootActions()))):
            if draw.numIndices != 3 or draw.instanceOffset != 4:
                continue
            replay.SetFrameEvent(draw.eventId, False)
            shader = replay.GetPipelineState().GetShaderReflection(PS)
            if shader and shader.entryPoint == "preshade":
                event = draw.eventId
                break
        else:
            raise ValueError("Main-view field pre-shading draw missing")
    replay.SetFrameEvent(event, True)
    pipeline = replay.GetPipelineState()
    shader = pipeline.GetShaderReflection(PS)
    resource, = (a.descriptor.resource for a in pipeline.GetReadOnlyResources(PS)
                 if a.descriptor.resource in textures
                 and textures[a.descriptor.resource].format.Name() == "BC4_UNORM"
                 and textures[a.descriptor.resource].width == 1024)
    texture = textures[resource]
    assert texture.height == 1024 and texture.mips == 11
    hashes = [hashlib.sha256(bytes(replay.GetTextureData(
        resource, rd.Subresource(mip, 0, 0)))).hexdigest() for mip in range(texture.mips)]
    result = {"preshade_eid": event, "projector_mask_sha256_by_mip": hashes}
    if native:
        block, = (a.descriptor for a in pipeline.GetConstantBlocks(PS)
                  if shader.constantBlocks[a.access.index].name == "ufBlock_var")
        rows = struct.unpack("<12f", bytes(replay.GetBufferData(
            block.resource, block.byteOffset + 22 * 16, 48)))
        w, u, v = rows[:4], rows[4:8], rows[8:]
        assert w[3] == 8000.0 and w[1] == -1.0
        result["projector_rows_uv_w"] = [u, v, w]
        # The projector is centered directly above (0, 0, 0). Its
        # unshifted projected UV at that point is (0.5, 0.5).
        result["cloud_shadow_offset"] = [u[3] / w[3] - 0.5, v[3] / w[3] - 0.5]
        result["proj_shadow_off"], = struct.unpack("<f", bytes(replay.GetBufferData(
            block.resource, block.byteOffset + 27 * 16 + 2 * 4, 4)))
    else:
        look, = (a.descriptor.resource for a in pipeline.GetReadOnlyResources(PS)
                 if a.descriptor.resource in textures
                 and textures[a.descriptor.resource].format.Name() == "R16G16B16A16_FLOAT"
                 and textures[a.descriptor.resource].width == 512)
        data = bytes(replay.GetTextureData(look, rd.Subresource(0, 0, 0)))
        result["surface_fog_rgba"] = struct.unpack_from("<4e", data, 16 * 8)
    return result


def read(path, native):
    capture = rd.OpenCaptureFile()
    controller = None
    try:
        assert capture.OpenFile(str(path), "", None) == rd.ResultCode.Succeeded, path
        status, controller = capture.OpenCapture(rd.ReplayOptions(), None)
        assert status == rd.ResultCode.Succeeded, status
        return inspect(controller, native)
    finally:
        if controller:
            controller.Shutdown()
        capture.Shutdown()


with (OUT / "snow-cloud-projector.log").open("w", buffering=1) as log:
    sys.stdout = sys.stderr = log
    try:
        original = read(NATIVE, native=True)
        details = {"original": original}
        if VIEWER.exists():
            viewer = read(VIEWER, native=False)
            details["viewer"] = viewer
            details["identical_mask_mips"] = sum(
                a == b for a, b in zip(original["projector_mask_sha256_by_mip"],
                                       viewer["projector_mask_sha256_by_mip"]))
        (OUT / "snow-cloud-projector.json").write_text(json.dumps(details, indent=2))
        print(json.dumps(details, indent=2))
    except Exception:
        traceback.print_exc()
        sys.exit(1)
    sys.exit(0)

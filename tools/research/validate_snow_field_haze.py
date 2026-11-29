"""Attribute the 133790 low haze with isolated shader-group dropout.

Run with RenderDoc's Python using BOTW_NATIVE_FX_CAPTURE (original
Wii U frame 133790) and BOTW_NATIVE_FX_REPORT (a new JSON path in an
existing output directory). The display images stay next to the report.
Use BOTW_NATIVE_FX_EFFECTS to optionally verify the baked KTX2 payloads
and index template against the original GPU resources.
"""

import hashlib
import json
import os
from pathlib import Path
import re
import struct
import sys
import traceback

import renderdoc as rd

PIXEL = rd.ShaderStage.Pixel
CANDIDATES = (13818, 13832, 13841, 13855)
HDR_EVENT = 14172
PARTICLES_END = 13855
PREFIX = 13500


def read(replay, event, resource):
    replay.SetFrameEvent(event, True)
    return bytes(replay.GetTextureData(resource, rd.Subresource(0, 0, 0)))


def diff(before, after, width, height, word, roi=None):
    assert len(before) == len(after) and len(before) >= width * height * struct.calcsize(word)
    bounds = [width, height, -1, -1]
    count = 0
    roi_count = 0
    for i, ((a,), (b,)) in enumerate(zip(struct.iter_unpack(word, before), struct.iter_unpack(word, after))):
        x, y = i % width, i // width
        if y >= height:
            break
        if a == b:
            continue
        count += 1
        if roi and roi[0] <= x < roi[2] and roi[1] <= y < roi[3]:
            roi_count += 1
        bounds = [min(bounds[0], x), min(bounds[1], y), max(bounds[2], x), max(bounds[3], y)]
    return {"changing_pixels": count, "roi_changing_pixels": roi_count, "bounds": bounds if count else None}

def asset_fingerprints(replay, actions, root):
    """Compare authored assets without exporting texture data or geometry."""
    event = 13818
    replay.SetFrameEvent(event, True)
    draw = actions[event]
    pipe = replay.GetPipelineState()
    index = pipe.GetIBuffer()
    offset = index.byteOffset + draw.indexOffset * index.byteStride
    raw = replay.GetBufferData(index.resourceId, offset, draw.numIndices * index.byteStride)
    indices = [word[0] for word in struct.iter_unpack({2: "<H", 4: "<I"}[index.byteStride], raw)]
    resident = (root / "GameResident.ron").read_text(encoding="utf-8")
    template = re.search(r"\bid: 1646662213,\s+positions:.*?indices: \[([^\]]*)\]", resident, re.S)
    assert template is not None
    expected = [int(word) for word in re.findall(r"\d+", template[1])]
    assert indices == expected, (indices, expected)

    ref = pipe.GetShaderReflection(PIXEL)
    resources = {ref.readOnlyResources[entry.access.index].name: entry.descriptor.resource
                 for entry in pipe.GetReadOnlyResources(PIXEL)}
    digests = {}
    for slot, name in (("textureUnitPS0", "948d72d1"), ("textureUnitPS1", "25b8d8c1")):
        ktx = (root / "GameResident" / (name + ".ktx2")).read_bytes()
        assert ktx[:12] == b"\xabKTX 20\xbb\r\n\x1a\n"
        offset, length, _ = struct.unpack_from("<QQQ", ktx, 80)
        assert offset + length <= len(ktx)
        gpu = bytes(replay.GetTextureData(resources[slot], rd.Subresource(0, 0, 0)))
        assert gpu == ktx[offset:offset + length], (slot, name)
        digests[slot] = {"texture": name, "sha256": hashlib.sha256(gpu).hexdigest()}
    return {"event": event, "primitive": 1646662213, "index_count": len(indices), "texture_mip_0": digests}


def flatten(actions):
    for action in actions:
        yield action
        yield from flatten(action.children)


def inspect(replay):
    replay.SetFrameEvent(HDR_EVENT, True)
    pipe = replay.GetPipelineState()
    ref = pipe.GetShaderReflection(PIXEL)
    resource = next(i.descriptor.resource for i in pipe.GetReadOnlyResources(PIXEL)
                    if ref.readOnlyResources[i.access.index].name == "textureUnitPS1")
    replay.SetFrameEvent(PARTICLES_END, True)
    half = replay.GetPipelineState().GetOutputTargets()[0].resource
    textures = {t.resourceId: t for t in replay.GetTextures()}
    assert textures[resource].format.Name() == "R11G11B10_FLOAT"
    assert textures[half].format.Name() == "R16G16B16A16_FLOAT"
    stock = read(replay, HDR_EVENT, resource)
    stock_half = read(replay, PARTICLES_END, half)
    prefix = read(replay, PREFIX, resource)
    names = {item.resourceId: item.name for item in replay.GetResources()}
    shader, errors = replay.BuildTargetShader(
        "main", rd.ShaderEncoding.GLSL, b"#version 450\nvoid main(){ discard; }",
        rd.ShaderCompileFlags(), PIXEL)
    assert shader != rd.ResourceId.Null(), errors
    presents = [act for act in replay.GetRootActions() if act.flags & rd.ActionFlags.Present]
    assert len(presents) == 1, presents
    present = presents[0]
    def save_display(stem):
        replay.SetFrameEvent(present.eventId, True)
        save = rd.TextureSave()
        save.resourceId = present.copyDestination
        save.destType = rd.FileType.PNG
        save.mip = 0
        save.slice.sliceIndex = 0
        save.alpha = rd.AlphaMapping.Discard
        result = replay.SaveTexture(save, str(report.with_name(stem + ".png")))
        assert result == rd.ResultCode.Succeeded, result
    save_display("native-133790-snow-stock")
    rows = []
    try:
        for event in CANDIDATES:
            replay.SetFrameEvent(event, True)
            original = replay.GetPipelineState().GetShader(PIXEL)
            replay.ReplaceResource(original, shader)
            try:
                save_display('native-133790-without-' + str(event))
                effect = read(replay, HDR_EVENT, resource)
                half_effect = read(replay, PARTICLES_END, half)
                prefix_unchanged = read(replay, PREFIX, resource) == prefix
            finally:
                replay.RemoveReplacement(original)
            rows.append({
                "event": event, "ps": names.get(original), "preceding_hdr_unchanged": prefix_unchanged,
                "full_hdr": diff(stock, effect, 1280, 720, "<I", (350, 330, 1050, 610)),
                "half_hdr": diff(stock_half, half_effect, 640, 360, "<Q", (175, 165, 525, 305)),
                "restoration": read(replay, HDR_EVENT, resource) == stock
                               and read(replay, PARTICLES_END, half) == stock_half,
            })
    finally:
        replay.FreeTargetResource(shader)
    return rows

file = Path(os.environ["BOTW_NATIVE_FX_CAPTURE"])
report = Path(os.environ["BOTW_NATIVE_FX_REPORT"])
with report.with_suffix(".log").open("w", encoding="utf-8") as log:
    cap = rd.OpenCaptureFile()
    replay = None
    try:
        status = cap.OpenFile(str(file), "", None)
        assert status == rd.ResultCode.Succeeded, status
        status, replay = cap.OpenCapture(rd.ReplayOptions(), None)
        assert status == rd.ResultCode.Succeeded, status
        result = inspect(replay)
        assert all(row["preceding_hdr_unchanged"] and row["restoration"] for row in result), result
        output = {"shader_groups": result}
        path = os.environ.get("BOTW_NATIVE_FX_EFFECTS")
        if path:
            actions = {event.eventId: event for event in flatten(replay.GetRootActions())}
            output["asset_fingerprints"] = asset_fingerprints(replay, actions, Path(path))
        report.write_text(json.dumps(output, indent=2), encoding="utf-8")
        print(len(result), "shader groups", file=log)
    except Exception:
        traceback.print_exc(file=log)
    finally:
        if replay:
            replay.Shutdown()
        cap.Shutdown()
sys.exit(0 if report.is_file() else 1)

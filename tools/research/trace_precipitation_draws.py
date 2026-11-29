"""Inspect late translucent draws in a rainy field capture.

Run with qrenderdoc --python. Set BOTW_RAIN_CAPTURE, BOTW_RAIN_DRAWS
(comma-separated predecessor:draw event pairs), and BOTW_RAIN_REPORT.
Alternatively, set BOTW_RAIN_CANDIDATES to a comma-separated event list
to trace shader identities and output bindings without color readback.
BOTW_RAIN_DRAW_STATE=1 also captures bound-state and uniform digests.
BOTW_RAIN_UNIFORM_VALUES=1 additionally records the EP04 and CSDP vertex words.
BOTW_RAIN_VIEWER=1 accepts the viewer's R16G16B16A16_FLOAT HDR target.
"""
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import traceback

import renderdoc as rd


def packed_hdr_rgb(word):
    # R11G11B10F shares FP16's exponent, with fewer mantissa bits.
    return struct.unpack("<3e", struct.pack("<3H", (word & 0x7FF) << 4,
                                           ((word >> 11) & 0x7FF) << 4,
                                           ((word >> 22) & 0x3FF) << 5))


def inspect(replay, pairs):
    viewer = os.environ.get("BOTW_RAIN_VIEWER") == "1"
    names = {resource.resourceId: resource.name for resource in replay.GetResources()}
    textures = {texture.resourceId: texture for texture in replay.GetTextures()}
    stage = rd.ShaderStage.Pixel
    subresource = rd.Subresource(0, 0, 0)
    rows = []
    for previous, event in pairs:
        replay.SetFrameEvent(event, True)
        pipe = replay.GetPipelineState()
        shader = pipe.GetShaderReflection(stage)
        vertex = pipe.GetShader(rd.ShaderStage.Vertex)
        target = pipe.GetOutputTargets()[0].resource
        texture = textures[target]
        expected_format = "R16G16B16A16_FLOAT" if viewer else "R11G11B10_FLOAT"
        assert (texture.width, texture.height) == (1280, 720), event
        assert texture.format.Name() == expected_format, event
        if not viewer:
            assert names[target] == "tex_f5c7b800_fmt0816", event
        blend = pipe.GetColorBlends()[0]
        depth = replay.GetVulkanPipelineState().depthStencil
        inputs = [
            [shader.readOnlyResources[item.access.index].name,
             names.get(item.descriptor.resource)]
            for item in pipe.GetReadOnlyResources(stage)
        ]
        after = bytes(replay.GetTextureData(target, subresource))
        replay.SetFrameEvent(previous, True)
        before = bytes(replay.GetTextureData(target, subresource))
        pixel = struct.Struct("<4e" if viewer else "<I")
        assert len(before) == len(after) == 1280 * 720 * pixel.size
        changed = []
        bands = [0] * 6
        significant = [0] * 6
        for i, (left, right) in enumerate(zip(pixel.iter_unpack(before), pixel.iter_unpack(after))):
            if viewer:
                left, right = left[:3], right[:3]
                if left == right:
                    continue
            else:
                if left == right:
                    continue
                left, right = packed_hdr_rgb(left[0]), packed_hdr_rgb(right[0])
            x, y = i % 1280, i // 1280
            changed.append((x, y))
            bands[y // 120] += 1
            if max(abs(a - b) for a, b in zip(left, right)) >= 1.0 / 256.0:
                significant[y // 120] += 1
        bounds = [extreme(p[axis] for p in changed) for extreme in (min, max)
                  for axis in (0, 1)] if changed else None
        rows.append({
            "previous": previous, "event": event, "changed": len(changed),
            "bounds_xyxy": bounds, "bands_of_120_rows": bands,
            "rgb_delta_ge_1_256_bands": significant,
            "vs": names.get(vertex),
            "ps": names.get(shader.resourceId),
            "blend": [blend.enabled, str(blend.colorBlend.source),
                      str(blend.colorBlend.operation), str(blend.colorBlend.destination)],
            "depth": [depth.depthTestEnable, depth.depthWriteEnable],
            "inputs": inputs,
        })
    return rows


def identify(replay, events):
    names = {resource.resourceId: resource.name for resource in replay.GetResources()}
    detailed = os.environ.get("BOTW_RAIN_DRAW_STATE") == "1"
    include_uniform_values = os.environ.get("BOTW_RAIN_UNIFORM_VALUES") == "1"
    vertex_blocks = {
        "uniformBlockVS10_var": ("sysEmitterPluginUniformBlock", 0xc0),
        "uniformBlockVS11_var": ("sysCustomShaderReservedUniformBlockParam", 0x64),
    }
    rows = []
    for event in events:
        replay.SetFrameEvent(event, detailed)
        pipe = replay.GetPipelineState()
        vs = pipe.GetShader(rd.ShaderStage.Vertex)
        ps = pipe.GetShader(rd.ShaderStage.Pixel)
        row = {
            "event": event,
            "vs": names.get(vs),
            "ps": names.get(ps),
            "color": [names.get(target.resource) for target in pipe.GetOutputTargets()],
            "depth": names.get(pipe.GetDepthTarget().resource),
        }
        if detailed:
            row["pipeline"] = str(pipe.GetGraphicsPipelineObject())
            row["vertex_buffers"] = [
                (str(buffer.resourceId), buffer.byteOffset, buffer.byteStride)
                for buffer in pipe.GetVBuffers() if buffer.resourceId != rd.ResourceId.Null()
            ]
            viewport, scissor = pipe.GetViewport(0), pipe.GetScissor(0)
            row["viewport"] = [viewport.x, viewport.y, viewport.width, viewport.height]
            row["scissor"] = [scissor.x, scissor.y, scissor.width, scissor.height]
            row["uniforms"] = {}
            if include_uniform_values:
                row["vertex_uniform_words"] = {}
            for stage in (rd.ShaderStage.Vertex, rd.ShaderStage.Pixel):
                reflection = pipe.GetShaderReflection(stage)
                block_bytes = {}
                for binding in pipe.GetConstantBlocks(stage):
                    descriptor = binding.descriptor
                    if descriptor.resource == rd.ResourceId.Null():
                        continue
                    name = reflection.constantBlocks[binding.access.index].name
                    data = replay.GetBufferData(descriptor.resource, descriptor.byteOffset,
                                                descriptor.byteSize)
                    block_bytes[name] = hashlib.sha256(bytes(data)).hexdigest()
                    if (include_uniform_values and stage == rd.ShaderStage.Vertex
                            and name in vertex_blocks):
                        block_name, size = vertex_blocks[name]
                        assert len(data) >= size, (event, name, len(data), size)
                        row["vertex_uniform_words"][block_name] = [
                            f"{value:08x}" for value, in struct.iter_unpack("<I", data[:size])
                        ]
                row["uniforms"][str(stage)] = block_bytes
            if include_uniform_values:
                assert len(row["vertex_uniform_words"]) == len(vertex_blocks), event
        rows.append(row)
    return rows


report = Path(os.environ["BOTW_RAIN_REPORT"])
capture = rd.OpenCaptureFile()
replay = None
try:
    assert capture.OpenFile(os.environ["BOTW_RAIN_CAPTURE"], "", None) == rd.ResultCode.Succeeded
    result, replay = capture.OpenCapture(rd.ReplayOptions(), None)
    assert result == rd.ResultCode.Succeeded, result
    if "BOTW_RAIN_CANDIDATES" in os.environ:
        rows = identify(replay, map(int, os.environ["BOTW_RAIN_CANDIDATES"].split(",")))
    else:
        pairs = [tuple(map(int, pair.split(":")))
                 for pair in os.environ["BOTW_RAIN_DRAWS"].split(",")]
        rows = inspect(replay, pairs)
    report.write_text(json.dumps(rows, indent=2), encoding="utf-8")
except Exception:
    report.with_suffix(".error.txt").write_text(traceback.format_exc(), encoding="utf-8")
    sys.exit(1)
finally:
    if replay:
        replay.Shutdown()
    capture.Shutdown()
sys.exit(0)

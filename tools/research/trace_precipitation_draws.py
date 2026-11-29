"""Inspect late translucent draws in a rainy field capture.

Run with qrenderdoc --python. Set BOTW_RAIN_CAPTURE, BOTW_RAIN_DRAWS
(comma-separated predecessor:draw event pairs), and BOTW_RAIN_REPORT.
Alternatively, set BOTW_RAIN_CANDIDATES to a comma-separated event list
to trace shader identities and output bindings without color readback.
BOTW_RAIN_DRAW_STATE=1 also captures bound-state and uniform digests.
BOTW_RAIN_UNIFORM_VALUES=1 additionally records the EP04 and CSDP vertex words.
BOTW_RAIN_VIEWER=1 accepts the viewer's R16G16B16A16_FLOAT HDR target.
BOTW_RAIN_PARTICLE_INPUTS=1 records the pre-VS cohort for near-rain draws.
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


def rain_particle_inputs(replay, pipe, action, viewer):
    stage = rd.ShaderStage.Vertex
    if viewer:
        lengths = {buffer.resourceId: buffer.length for buffer in replay.GetBuffers()}
        buffers = [binding.descriptor for binding in pipe.GetReadWriteResources(stage)]

        def read(size):
            buffer, = [b for b in buffers if lengths.get(b.resource) == size]
            return replay.GetBufferData(buffer.resource, buffer.byteOffset, size)

        dynamic = read(528)
        frame, = struct.unpack_from("<f", dynamic, 0x20)
        count, capacity, copies = struct.unpack_from("<3I", dynamic, 0xc0)
        assert count <= capacity and copies > 0
        rows = list(struct.iter_unpack("<56f", read(capacity * 224)))[:count]
        return {
            "frame": frame, "capacity": capacity, "copies": copies,
            "step": struct.unpack_from("<4f", dynamic, 0x150),
            "box": struct.unpack_from("<32f", dynamic, 0xd0),
            "particles": [
                {"slot": i, "position": row[:3], "velocity": row[4:7],
                 "life": row[3], "age": frame - row[7], "random": row[16:20],
                 "birth_matrix": row[32:44]}
                for i, row in enumerate(rows)
            ],
        }

    attributes = {a.name: a for a in pipe.GetVertexInputs() if a.used and a.perInstance}
    buffers = pipe.GetVBuffers()
    reflection = pipe.GetShaderReflection(stage)
    dynamic, = [
        binding.descriptor for binding in pipe.GetConstantBlocks(stage)
        if reflection.constantBlocks[binding.access.index].name == "uniformBlockVS8_var"
    ]
    frame, = struct.unpack("<f", replay.GetBufferData(dynamic.resource, dynamic.byteOffset + 0x20, 4))
    count = action.numInstances

    # Near rain uses Sem5/6 for life/birth. Cemu's GPU stream-out Sem3/4
    # is little-endian, while the Wii U CPU-written attributes are big-endian.
    def read(semantic):
        attr = attributes[f"attrDataSem{semantic}"]
        buffer = buffers[attr.vertexBuffer]
        assert attr.format.compCount == 4
        start = buffer.byteOffset + attr.byteOffset + action.instanceOffset * buffer.byteStride
        data = replay.GetBufferData(buffer.resourceId, start, (count - 1) * buffer.byteStride + 16)
        fmt = "<4f" if semantic in (3, 4) else ">4f"
        return [struct.unpack_from(fmt, data, i * buffer.byteStride) for i in range(count)]

    basis = list(zip(*(read(axis) for axis in range(3))))
    pos, velocity, life, birth = map(read, (3, 4, 5, 6))
    return {
        "frame": frame, "submitted": count,
        "particles": [
            {"slot": i, "position": pos[i][:3], "velocity": velocity[i][:3],
             "life": life[i][3], "age": frame - birth[i][3],
             "birth_matrix": [value for row in basis[i] for value in row]}
            for i in range(count)
        ],
    }


def draw_actions(actions):
    for action in actions:
        if action.flags & rd.ActionFlags.Drawcall:
            yield action
        yield from draw_actions(action.children)


def identify(replay, events):
    names = {resource.resourceId: resource.name for resource in replay.GetResources()}
    detailed = os.environ.get("BOTW_RAIN_DRAW_STATE") == "1"
    include_particles = os.environ.get("BOTW_RAIN_PARTICLE_INPUTS") == "1"
    include_uniform_values = os.environ.get("BOTW_RAIN_UNIFORM_VALUES") == "1"
    viewer = os.environ.get("BOTW_RAIN_VIEWER") == "1"
    actions = {a.eventId: a for a in draw_actions(replay.GetRootActions())} if include_particles else {}
    vertex_blocks = {
        "uniformBlockVS10_var": ("sysEmitterPluginUniformBlock", 0xc0),
        "uniformBlockVS11_var": ("sysCustomShaderReservedUniformBlockParam", 0x64),
    }
    rows = []
    for event in events:
        replay.SetFrameEvent(event, detailed or include_particles)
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
        if include_particles:
            row["particle_inputs"] = rain_particle_inputs(replay, pipe, actions[event], viewer)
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

"""Isolate FieldHaze_Plus on the final display target in a local capture.

Set BOTW_NATIVE_FX_CAPTURE and BOTW_NATIVE_FX_REPORT. By default this uses
the 85916 original Wii U capture. For the frozen viewer probe set
BOTW_FIELD_HAZE_VIEWER=1 and provide BOTW_SPIRV_CROSS. All output stays local.
For another native capture set BOTW_FIELD_HAZE_NATIVE_EVENT to its haze draw.
Set BOTW_FIELD_HAZE_PARTICLES=1 to include the live per-particle inputs.
Set BOTW_FIELD_HAZE_HDR=1 to save the draw's RGBA16F attachment for the A/B.
Set BOTW_FIELD_HAZE_ALPHA=1 with BOTW_FIELD_HAZE_HDR=1 to export summed alpha.
Set BOTW_FIELD_HAZE_MESH_CLIP=1 to export indexed primitives in clip space.
"""

import hashlib
import json
import os
from pathlib import Path
import re
import statistics
import struct
import subprocess
import traceback

import renderdoc as rd


PIXEL = rd.ShaderStage.Pixel
MESH_INDICES = 66
PARTICLE_STRIDE = 224
EMITTER_BYTES = 528
WIDTH, HEIGHT = 1280, 720
DISCARD = "#version 450\nvoid main() { discard; }"


def flatten(actions):
    for action in actions:
        yield action
        yield from flatten(action.children)


def select_targets(replay, is_viewer):
    textures = {r.resourceId: r for r in replay.GetTextures()}
    actions = list(flatten(replay.GetRootActions()))
    if not is_viewer:
        event = int(os.environ.get("BOTW_FIELD_HAZE_NATIVE_EVENT", "13504"))
        present, = [a for a in actions if a.flags & rd.ActionFlags.Present]
        haze, = [a for a in actions if a.eventId == event and a.numIndices == MESH_INDICES]
        return haze, present.eventId, present.copyDestination

    candidates = []
    display = []
    for action in actions:
        if not (action.flags & rd.ActionFlags.Drawcall):
            continue
        for resource in action.outputs:
            target = textures.get(resource)
            if target and (target.width, target.height) == (WIDTH, HEIGHT):
                if target.format.Name() == "R8G8B8A8_SRGB":
                    display.append((action.eventId, resource))
        capacity, remainder = divmod(action.numIndices, MESH_INDICES)
        if remainder or capacity < 16 or capacity & (capacity - 1):
            continue
        candidates.append(action)
    # Check the reduced target first. Live weather can share mesh counts
    # and textures, and replaying every candidate is expensive.
    reduced = [
        action for action in candidates
        if any((target.width, target.height) == (640, 360)
               and target.format.Name() == "R16G16B16A16_FLOAT"
               for target in map(textures.get, action.outputs) if target)
    ]
    haze = []
    for group in (reduced, candidates):
        for action in group:
            replay.SetFrameEvent(action.eventId, True)
            pipe = replay.GetPipelineState()
            bound = [textures.get(b.descriptor.resource) for b in pipe.GetReadOnlyResources(PIXEL)]
            if any(t and (t.width, t.height) == (200, 200) for t in bound):
                haze.append(action)
        if haze:
            break
    assert len(haze) == 1, [action.eventId for action in haze]
    assert display, "did not find the screenshot target"
    last, resource = display[-1]
    return haze[0], last, resource


def live_ages(replay, pipe, include_particles=False):
    lengths = {b.resourceId: b.length for b in replay.GetBuffers()}
    descriptors = [b.descriptor for b in pipe.GetReadWriteResources(rd.ShaderStage.Vertex)]

    def read_by_size(size):
        desc, = [d for d in descriptors if lengths.get(d.resource) == size]
        return replay.GetBufferData(desc.resource, desc.byteOffset, size)

    dynamic = read_by_size(EMITTER_BYTES)
    count, capacity = struct.unpack_from("<2I", dynamic, 192)
    assert 0 <= count <= capacity and capacity >= 16 and not (capacity & (capacity - 1))
    particles = read_by_size(capacity * PARTICLE_STRIDE)
    frame, = struct.unpack_from("<f", dynamic, 32)
    records = list(struct.iter_unpack("<56f", particles))[:count]
    age = lambda row: frame - row[7]
    ordered = sorted(enumerate(records), key=lambda pair: age(pair[1]))
    live = [(slot, row) for slot, row in ordered if 0 <= age(row) < int(row[3])]
    result = {"frame": frame, "uploaded_count": count, "capacity": capacity,
              "ages": [age(row) for _, row in ordered], "accepted_by_age": len(live)}
    if include_particles:
        # DrawDynamic.cut.yz follow the area-loop cut height.
        result["wind_uv"] = struct.unpack_from("<2f", dynamic, 388)
        result["live_particles"] = [
            {"slot": slot, "age": age(row), "life": row[3],
             "position": row[:3], "velocity": row[4:7],
             "scale": row[12:16], "random": row[16:20], "birth_matrix": row[32:44]}
            for slot, row in live
        ]
    return result


def native_particles(replay, pipe, action):
    stage = rd.ShaderStage.Vertex
    attributes = {a.name: a for a in pipe.GetVertexInputs() if a.used and a.perInstance}
    buffers = pipe.GetVBuffers()
    block = pipe.GetConstantBlocks(stage)[0].descriptor
    frame, = struct.unpack("<f", replay.GetBufferData(block.resource, block.byteOffset, 4))
    count = action.numInstances

    def read(semantic, endianness):
        attr = attributes[f"attrDataSem{semantic}"]
        bound = buffers[attr.vertexBuffer]
        assert attr.format.compCount == 4
        start = bound.byteOffset + attr.byteOffset + action.instanceOffset * bound.byteStride
        data = replay.GetBufferData(bound.resourceId, start, (count - 1) * bound.byteStride + 16)
        return [struct.unpack_from(endianness + "4f", data, i * bound.byteStride) for i in range(count)]

    # Cemu retains CPU-written attribute byte order and translates the GPU's
    # stream-out writes into Vulkan's native endianness.
    matrices = list(zip(*(read(semantic, ">") for semantic in (0, 1, 2))))
    birth_pos, birth_vec = read(6, ">"), read(7, ">")
    positions, velocities = read(3, "<"), read(4, "<")
    scale, random = read(11, ">"), read(10, ">")
    live = []
    for i in range(count):
        life = birth_pos[i][3]
        age = frame - birth_vec[i][3]
        if 0 <= age < life:
            live.append({
                "slot": i, "age": age, "life": life,
                "position": positions[i][:3], "velocity": velocities[i][:3],
                "birth_position": birth_pos[i][:3], "birth_velocity": birth_vec[i][:3],
                "scale": scale[i], "random": random[i],
                "birth_matrix": [value for row in matrices[i] for value in row],
            })
    live.sort(key=lambda row: row["age"])
    return {"frame": frame, "uploaded_count": count, "accepted_by_age": len(live),
            "ages": [row["age"] for row in live], "live_particles": live}


def projected_meshes(replay, pipe, action, include_clip=False):
    viewport = pipe.GetViewport(0)
    crop = (300, 420, 1000, 600)
    hotspot = (547, 464, 557, 473)
    crop_depths = []
    hotspot_count = 0
    clip_primitives = []

    for instance in range(action.numInstances):
        mesh = replay.GetPostVSData(instance, 0, rd.MeshDataStage.VSOut)
        index_word = {2: "<H", 4: "<I"}[mesh.indexByteStride]
        raw = replay.GetBufferData(mesh.indexResourceId, mesh.indexByteOffset,
                                   mesh.numIndices * mesh.indexByteStride)
        indices = [index for index, in struct.iter_unpack(index_word, raw)]
        assert len(indices) == mesh.numIndices and len(indices) % 66 == 0
        records = replay.GetBufferData(mesh.vertexResourceId, mesh.vertexByteOffset,
                                       (max(indices) + 1) * mesh.vertexByteStride)
        for offset in range(0, len(indices), 66):
            group = indices[offset:offset + 66]
            vertices = set(group)
            if include_clip:
                clips = {index: struct.unpack_from("<4f", records, index * mesh.vertexByteStride)
                         for index in sorted(vertices)}
                clip_primitives.append({"instance": instance, "group": offset // 66,
                                        "indices": group, "vertices": clips})
            positions = []
            for index in vertices:
                x, y, z, w = struct.unpack_from("<4f", records, index * mesh.vertexByteStride)
                if w > 0 and 0 <= z <= w:
                    px = viewport.x + (x / w + 1) * viewport.width / 2
                    py = viewport.y + (y / w + 1) * viewport.height / 2
                    positions.append((px * WIDTH / abs(viewport.width),
                                      py * HEIGHT / abs(viewport.height), w))
            if not positions:
                continue
            xs, ys, depths = zip(*positions)
            bounds = (min(xs), min(ys), max(xs), max(ys))
            if intersects(bounds, crop):
                crop_depths.append(statistics.mean(depths))
            hotspot_count += intersects(bounds, hotspot)
    result = {"crop_mesh_bounds": len(crop_depths), "hotspot_mesh_bounds": hotspot_count,
              "crop_clip_w_median": statistics.median(crop_depths) if crop_depths else None}
    if include_clip:
        result["viewport"] = [viewport.x, viewport.y, viewport.width, viewport.height]
        result["clip_primitives"] = clip_primitives
    return result


def intersects(a, b):
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


def inspect(replay, report, is_viewer):
    action, final_event, target = select_targets(replay, is_viewer)
    event = action.eventId
    replay.SetFrameEvent(event, True)
    pipe = replay.GetPipelineState()
    original = pipe.GetShader(PIXEL)
    reflection = pipe.GetShaderReflection(PIXEL)
    priority_target = pipe.GetOutputTargets()[0].resource
    target_info = next(t for t in replay.GetTextures() if t.resourceId == priority_target)
    blend = pipe.GetColorBlends()[0]
    target_state = {
        "dimensions": [target_info.width, target_info.height],
        "format": target_info.format.Name(),
        "color_blend": [str(blend.colorBlend.source), str(blend.colorBlend.destination)],
        "alpha_blend": [str(blend.alphaBlend.source), str(blend.alphaBlend.destination)],
    }
    include_hdr = os.environ.get("BOTW_FIELD_HAZE_HDR") == "1"
    include_alpha = os.environ.get("BOTW_FIELD_HAZE_ALPHA") == "1"
    if include_hdr:
        assert target_info.format.Name() == "R16G16B16A16_FLOAT"
    if include_alpha:
        assert include_hdr and target_state["color_blend"] == [
            "BlendMultiplier.SrcAlpha", "BlendMultiplier.One",
        ]
    include_particles = os.environ.get("BOTW_FIELD_HAZE_PARTICLES") == "1"
    ages = None
    if is_viewer:
        ages = live_ages(replay, pipe, include_particles)
    elif include_particles:
        ages = native_particles(replay, pipe, action)
    meshes = projected_meshes(replay, pipe, action,
                              os.environ.get("BOTW_FIELD_HAZE_MESH_CLIP") == "1")

    def save_hdr(stem):
        replay.SetFrameEvent(event, True)
        raw = replay.GetTextureData(priority_target, rd.Subresource(0, 0, 0))
        assert len(raw) == target_info.width * target_info.height * 8
        report.with_name(stem + ".rgba16f").write_bytes(bytes(raw))

    def read(stem=None):
        replay.SetFrameEvent(final_event, True)
        data = bytes(replay.GetTextureData(target, rd.Subresource(0, 0, 0)))
        assert len(data) == WIDTH * HEIGHT * 4
        if stem:
            tex = rd.TextureSave()
            tex.resourceId = target
            tex.destType = rd.FileType.PNG
            tex.mip = 0
            tex.slice.sliceIndex = 0
            tex.alpha = rd.AlphaMapping.Discard
            status = replay.SaveTexture(tex, str(report.with_name(stem + ".png")))
            assert status == rd.ResultCode.Succeeded, status
        return hashlib.sha256(data).hexdigest()

    def run_variant(source, stem=None, *, hdr_only=False):
        replacement, errors = replay.BuildTargetShader(
            "main", rd.ShaderEncoding.GLSL, source.encode(), rd.ShaderCompileFlags(), PIXEL)
        assert replacement != rd.ResourceId.Null(), errors
        replay.ReplaceResource(original, replacement)
        try:
            if stem and include_hdr:
                save_hdr(stem)
            if hdr_only:
                return None
            return read(stem)
        finally:
            replay.RemoveReplacement(original)
            replay.FreeTargetResource(replacement)

    if include_hdr:
        save_hdr("field-haze-stock")
    stock = read("field-haze-stock")
    round_trip = None
    off = DISCARD
    if is_viewer or include_alpha:
        glsl = subprocess.check_output(
            [os.environ["BOTW_SPIRV_CROSS"], "-", "--version", "450", "--vulkan-semantics"],
            input=bytes(reflection.rawBytes)).decode("utf-8").replace("\r\n", "\n")
        main = "void main()\n{"
        assert glsl.count(main) == 1
        condition = "true"
        if is_viewer:
            # ParticleMaterial DrawParams, sixth UBO member (swizzles).
            uniform = re.search(
                r"layout\(set = 3, binding = 3[^)]*\) uniform [^{]+\{[^}]*?\}\s*(\w+)\s*;", glsl)
            assert uniform, "ParticleMaterial DrawParams block layout differs"
            condition = uniform[1] + "._m0._m5.w == 2u"
            off = glsl.replace(main, main + f"\n    if ({condition}) discard;")
        round_trip = run_variant(glsl)
        assert round_trip == stock, (round_trip, stock)
        if include_alpha:
            output = re.search(r"layout\(location = 0\) out vec4 (\w+);", glsl)
            assert output, "the effect has no vec4 location-zero output"
            isolated = glsl.replace(main, "void original_main()\n{")
            isolated += f"\nvoid main() {{ original_main(); if ({condition}) {output[1]}.rgb = vec3(1); }}\n"
            run_variant(isolated, "field-haze-alpha", hdr_only=True)
    dropout = run_variant(off, "field-haze-off")
    restored = read()
    assert restored == stock
    if not is_viewer:
        assert dropout != stock, "the original haze control should change the image"
    return {"event": event, "display_event": final_event, "stock_sha": stock,
            "round_trip_sha": round_trip, "dropout_sha": dropout,
            "dropout_changes_display": dropout != stock,
            "restored_sha": restored, "particle_ages": ages, "projected_meshes": meshes,
            "particle_target": target_state}


if __name__ == "__main__":
    report = Path(os.environ["BOTW_NATIVE_FX_REPORT"])
    cap = rd.OpenCaptureFile()
    replay = None
    try:
        status = cap.OpenFile(os.environ["BOTW_NATIVE_FX_CAPTURE"], "", None)
        assert status == rd.ResultCode.Succeeded, status
        status, replay = cap.OpenCapture(rd.ReplayOptions(), None)
        assert status == rd.ResultCode.Succeeded, status
        result = inspect(replay, report, os.environ.get("BOTW_FIELD_HAZE_VIEWER") == "1")
        report.write_text(json.dumps(result, indent=2), encoding="utf-8")
    except Exception:
        report.write_text(json.dumps({"error": traceback.format_exc()}, indent=2), encoding="utf-8")
    finally:
        if replay:
            replay.Shutdown()
        cap.Shutdown()

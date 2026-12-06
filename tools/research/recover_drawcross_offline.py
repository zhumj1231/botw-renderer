"""Reconstruct DrawCross fixtures from local RenderDoc zip.xml exports."""
import argparse
from collections import Counter
from dataclasses import dataclass
from importlib import import_module
import json
import math
from pathlib import Path
import struct
import xml.etree.ElementTree as ET
from zipfile import ZipFile

common = import_module("recover_cloud_state_offline")
verify, val = common.verify, common.value
VBO = "682"
UBO = "613"
VERTEX_BYTES = 576 * 16 * 4


@dataclass(frozen=True)
class Bindings:
    index_buffer: str
    index_memory: str
    vertex_offset: int
    pipeline: str
    uniform_set: str
    vertex_shader: str
    pixel_shader: str
    draws: int
    tiles: int
    partial_tiles: int

    def memory(self):
        return {VBO: "683", self.index_buffer: self.index_memory, UBO: "614"}


TARREY = Bindings("9028", "9029", 10429120, "29026", "29027", "1320", "1321", 189, 22, 19)
HILLSIDE = Bindings("9093", "9094", 3674816, "47755", "47756", "1321", "1320", 189, 23, 20)
SNOW = Bindings("9093", "9094", 9386688, "47755", "1494557", "1321", "1320", 166, 20, 18)


@dataclass(frozen=True)
class Frame:
    command: str
    first: int
    full: int | None
    last: int
    submit: int
    shader_pipeline: int
    descriptor: int
    bindings: Bindings = TARREY


FRAMES = {
    4188: Frame("285", 14997, 15039, 15561, 17648, 4242, 10188),
    12902: Frame("249", 12690, 12732, 13254, 14363, 3856, 8663),
    78333: Frame("389", 15189, None, 15752, 16121, 2955, 9544, HILLSIDE),
    85916: Frame("429", 12708, None, 13271, 15999, 2573, 8760, HILLSIDE),
    133790: Frame("337", 12200, 12200, 12695, 19323, 2183, 6797, SNOW),
    142924: Frame("273", 11459, 11459, 11954, 18519, 2108, 6634, SNOW),
}


@dataclass(frozen=True)
class Write:
    chunk: int
    offset: int
    size: int
    member: int


def optional(element, name):
    return element.findtext(f"./*[@name='{name}']")


def scan(xml, frame):
    expected = frame.bindings
    data_buffers = expected.memory()
    chunks = {}
    writes = {memory: [] for memory in data_buffers.values()}
    binds = {}
    usages = {}
    draws = []
    active_pipeline = None
    index_buffer = None
    index_offset = None
    vertex_offset = None
    uniform_offset = None
    vertex_transfers = []
    for _, chunk in ET.iterparse(xml, events=("end",)):
        if chunk.tag != "chunk":
            continue
        idx = int(chunk.get("chunkIndex"))
        name = chunk.get("name")
        if idx > frame.submit:
            break
        cmd = optional(chunk, "commandBuffer")
        if name == "vkCreateBuffer" and optional(chunk, "Buffer") in data_buffers:
            usages[val(chunk, "Buffer")] = int(val(common.named(chunk, "CreateInfo"), "usage"))
        if name == "vkBindBufferMemory" or name.startswith("vkBindBufferMemory2"):
            for node in chunk.iter():
                if optional(node, "memory") in writes:
                    buffer = val(node, "buffer")
                    verify(buffer not in binds, "Unexpected memory rebinding")
                    binds[buffer] = (val(node, "memory"), int(val(node, "memoryOffset")))
        if name == "Internal::Initial Contents" and optional(chunk, "id") in writes:
            payload = common.named(chunk, "Contents")
            writes[val(chunk, "id")].append(Write(idx, 0, int(payload.get("byteLength")), int(payload.text)))
        if name in {"Internal::Coherent Mapped Memory Write", "vkFlushMappedMemoryRanges"}:
            for region in chunk.iter("struct"):
                if optional(region, "memory") in writes:
                    payload = common.named(chunk, "MapData")
                    writes[val(region, "memory")].append(Write(
                        idx, int(val(region, "offset")), int(payload.get("byteLength")), int(payload.text)))
        if name.startswith(("vkCmdCopyBuffer", "vkCmdUpdateBuffer", "vkCmdFillBuffer")):
            for node in chunk.iter():
                for field in ("dstBuffer", "destBuffer"):
                    resource = optional(node, field)
                    if resource in data_buffers:
                        verify(resource == VBO, "Unexpected GPU write to index or uniform buffer")
                        regions = [transfer for transfer in node.iter()
                                   if optional(transfer, "dstOffset") is not None
                                   and optional(transfer, "size") is not None]
                        verify(bool(regions), "Cannot bound GPU transfer to vertex buffer")
                        vertex_transfers.extend((idx, int(val(region, "dstOffset")), int(val(region, "size")))
                                                for region in regions)
        if idx in {frame.shader_pipeline, frame.descriptor, frame.submit} or (
            name == "vkCreateShaderModule" and optional(chunk, "ShaderModule") == expected.vertex_shader
        ):
            chunks[idx] = ET.fromstring(ET.tostring(chunk))
        if name == "vkUpdateDescriptorSets":
            verify(not any(resource.text == expected.uniform_set for resource in chunk.iter("ResourceId")),
                   "Unexpected update to DrawCross descriptors")
        if cmd == frame.command:
            if name == "vkCmdBindPipeline":
                active_pipeline = val(chunk, "pipeline")
            elif name == "vkCmdBindIndexBuffer":
                index_buffer = (val(chunk, "buffer"), val(chunk, "indexType"))
                index_offset = int(val(chunk, "offset"))
            elif name == "vkCmdBindVertexBuffers":
                vbos = [item.text for item in common.named(chunk, "pBuffers")]
                offsets = [int(item.text) for item in common.named(chunk, "pOffsets")]
                vertex_offset = offsets[0] if vbos and vbos[0] == VBO and val(chunk, "firstBinding") == "0" else None
            elif name == "vkCmdBindDescriptorSets":
                sets = [item.text for item in common.named(chunk, "pDescriptorSets")]
                offsets = [int(item.text) for item in common.named(chunk, "pDynamicOffsets")]
                uniform_offset = offsets[0] if sets and sets[0] == expected.uniform_set and val(chunk, "firstSet") == "0" else None
            elif name == "vkCmdDrawIndexed" and active_pipeline == expected.pipeline:
                verify(index_buffer == (expected.index_buffer, "0") and vertex_offset == expected.vertex_offset
                       and uniform_offset is not None,
                       f"Unexpected binding on draw chunk {idx}")
                draws.append((idx, int(val(chunk, "indexCount")), int(val(chunk, "firstIndex")),
                              int(val(chunk, "vertexOffset")), index_offset, uniform_offset))
        chunk.clear()
    verify(binds == {key: (memory, 0) for key, memory in data_buffers.items()}, "Unexpected buffer memory mapping")
    verify(usages == {VBO: 147, expected.index_buffer: 64, UBO: 16}, "Unexpected DrawCross buffer usages")
    verify(len(draws) == expected.draws and (draws[0][0], draws[-1][0]) == (frame.first, frame.last),
           "Unexpected draw interval")
    expected_full = [] if frame.full is None else [frame.full]
    verify([draw[0] for draw in draws if draw[1] == 3456] == expected_full, "Unexpected full-template anchor")
    verify(any(item.text == frame.command for item in chunks[frame.submit].iter("ResourceId")),
           "Command buffer is not present in expected submission")
    verify(not any(start < expected.vertex_offset + VERTEX_BYTES and start + size > expected.vertex_offset
                   for _, start, size in vertex_transfers), "Recorded transfer changes the template range")
    return chunks, writes, draws


def read_slice(archive, writes, memory, start, size):
    end = start + size
    covering = [w for w in writes[memory] if w.offset < end and w.offset + w.size > start]
    last = max(covering, key=lambda w: w.chunk)
    verify(last.offset <= start and last.offset + last.size >= end,
           f"Partial overwrite of memory {memory} at offset {start}")
    with archive.open(f"{last.member:06}") as stream:
        stream.seek(start - last.offset)
        payload = stream.read(size)
    verify(len(payload) == size, "Truncated blob interval")
    return payload


def morton(card):
    x, z = [min(3, max(0, (byte - 64) // 32)) for byte in card[:2]]
    return (x & 1) | ((z & 1) << 1) | ((x & 2) << 1) | ((z & 2) << 2)


def template_bins(raw):
    cards = [raw[start:start + 16] for start in range(0, len(raw), 16)]
    results = []
    for layout in (0, 1):
        unsorted = cards[layout * 576:(layout + 1) * 576]
        ordered = sorted(unsorted, key=morton)
        start = (layout + 2) * 576
        verify(cards[start:start + 576] == ordered, "Packed vertex Morton order did not match")
        counts = Counter(map(morton, ordered))
        results.append([counts[i] for i in range(16)])
    return results


def recover(archive, frame, chunks, writes, draws):
    expected = frame.bindings
    memory = expected.memory()
    pipeline = common.named(chunks[frame.shader_pipeline], "CreateInfo")
    stages = {val(shader, "stage"): val(shader, "module") for shader in common.named(pipeline, "pStages")}
    verify(stages == {"1": expected.vertex_shader, "16": expected.pixel_shader}, "Unexpected DrawCross shaders")
    common.verify_shader(archive, chunks, stages["1"], "1", 0, 3)
    uniform, = [slot for slot in common.named(chunks[frame.descriptor], "Bindings") if val(slot, "type") == "8"]
    verify((val(uniform, "resource"), val(uniform, "offset"), val(uniform, "range")) == (UBO, "0", "400"),
           "Unexpected DrawCross vertex uniform descriptor")
    bins = template_bins(read_slice(archive, writes, memory[VBO], expected.vertex_offset, VERTEX_BYTES))
    tiles = {}
    wind = near_fade = None
    partial = {}
    full = 0
    for chunk, count, first_index, base_vertex, index_offset, uniform_offset in draws:
        block = read_slice(archive, writes, memory[UBO], uniform_offset, 400)
        u = list(struct.iter_unpack("<4f", block))
        verify(all(math.isfinite(v) for row in u for v in row), f"Nonfinite UBO at chunk {chunk}")
        key, density = u[1], u[7][2]
        verify(key[:2] == (10.0, 10.0) and 0 < density <= 1, f"Unexpected tile at chunk {chunk}")
        current_wind = {"power": u[0][0], "phase": u[0][3],
                        "directions": [u[0][1:3], u[3][1:3]],
                        "weighted_directions": [u[17][:2], u[17][2:4]]}
        if wind is None:
            wind, near_fade = current_wind, u[9][3:1:-1]
        verify(wind == current_wind and near_fade == u[9][3:1:-1], "Unexpected change in common uniforms")
        raw = read_slice(archive, writes, expected.index_memory, index_offset + first_index * 2, count * 2)
        indices = struct.unpack(f"<{count}H", raw)
        verify(count % 6 == 0 and indices[0] % 4 == 0, "Unexpected quad index range")
        kind, start = divmod((base_vertex + indices[0]) // 4, 576)
        cards = count // 6
        verify(indices == tuple(indices[0] + 4 * card + j for card in range(cards)
                                for j in (0, 1, 2, 1, 2, 3)), "Unexpected quad topology")
        mask = None if kind < 2 else 0
        tile = {"origin": key[2:], "clustered": bool(kind & 1), "bin_mask": mask, "density": density,
                "size": u[7][:2], "corner_heights": u[4], "center_height": u[7][3],
                "top_colors": [u[i][:3] for i in (8, 10, 11, 13)],
                "bottom_colors": [u[i][:3] for i in (12, 14, 15, 16)]}
        state = tiles.setdefault(key, tile)
        verify(all(state[name] == value for name, value in tile.items() if name != "bin_mask"),
               f"Contradictory tile constants at chunk {chunk}")
        if density < 1:
            code = (46.0 - 35.0 * density) * (0.46631 * abs(u[22][1])) * 65535.0 / 1000.0
            verify(abs(code - round(code)) < 0.001, f"Unexpected distance quantization at chunk {chunk}")
            partial[key] = round(code)
        if kind < 2:
            verify(start == 0 and cards == 576 and density == 1.0 and state["bin_mask"] is None,
                   "Invalid full-template draw")
            full += 1
            continue
        verify(kind in (2, 3) and state["bin_mask"] is not None, "Invalid Morton template kind")
        offset = 0
        for bucket, cardinality in enumerate(bins[kind - 2]):
            if cardinality and offset == start:
                verify(cards == int(cardinality * density), f"Invalid bin count at chunk {chunk}")
                verify(not state["bin_mask"] & (1 << bucket), f"Reissued Morton bin at chunk {chunk}")
                state["bin_mask"] |= 1 << bucket
                break
            offset += cardinality
        else:
            raise ValueError(f"No matching Morton bin at draw {chunk}")
    verify((full, len(tiles), len(partial)) == (int(frame.full is not None), expected.tiles, expected.partial_tiles),
           "Unexpected full/total/partial tile counts")
    return {"wind": wind, "near_fade": near_fade, "tiles": list(tiles.values())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frame", type=int, choices=FRAMES)
    parser.add_argument("xml", type=Path)
    parser.add_argument("output", type=Path, nargs="?")
    args = parser.parse_args()
    frame = FRAMES[args.frame]
    chunks, writes, draws = scan(args.xml, frame)
    with ZipFile(args.xml.with_suffix("")) as archive:
        result = recover(archive, frame, chunks, writes, draws)
    payload = json.dumps(result, indent=2, allow_nan=False) + "\n"
    if args.output:
        with args.output.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(payload)
    print(payload, end="")


if __name__ == "__main__":
    main()

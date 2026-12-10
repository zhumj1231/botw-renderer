"""Recover main-view cloud state from a structured fixed-camera RDC export."""
import argparse
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import struct
import xml.etree.ElementTree as ET
from zipfile import ZipFile

BUFFER = "613"
MEMORY = "614"
ROWS_SIZE = 304


@dataclass(frozen=True)
class Layer:
    event: int | None
    draw: int
    textures: int
    pipeline: int
    layout: int
    descriptors: tuple[int, int]
    allocations: tuple[int, int]
    set_layouts: tuple[int, int]
    expected_blend: float | None = None


@dataclass(frozen=True)
class Frame:
    command_buffer: str
    buffer_create: int
    memory_bind: int
    writer: int
    submit: int
    all_cloud_draws: tuple[int, ...]
    layers: tuple[Layer, Layer]
    camera_xz: tuple[float, float] = (3190.1506, -1652.3335)


FRAMES = {
    4188: Frame("295", 55, 57, 24319, 24322, (11696, 11700, 23489, 23493), (
        Layer(13054, 23489, 4, 2306, 2305, (9574, 10423), (2307, 3794), (2303, 2304), 0.21458),
        Layer(13058, 23493, 2, 2300, 2299, (9769, 10474), (2301, 8677), (2297, 2298), 1.0),
    ), camera_xz=(3945.1428, -1615.5306)),
    12902: Frame("259", 43, 45, 21546, 21549, (20673, 20677), (
        Layer(11416, 20673, 2, 2111, 2110, (9163, 8575), (2112, 3465), (2108, 2109), 0.0),
        Layer(11420, 20677, 4, 2117, 2116, (9164, 8574), (2118, 3460), (2114, 2115), 0.88929),
    ), camera_xz=(3945.1428, -1615.5306)),
    85916: Frame("439", 40, 42, 23546, 23549, (22316, 22320), (
        Layer(13005, 22316, 4, 1582, 1581, (8577, 8690), (1583, 2245), (1579, 1580)),
        Layer(13009, 22320, 2, 1576, 1575, (8576, 8945), (1577, 3806), (1573, 1574)),
    )),
    78333: Frame("399", 43, 45, 26884, 26887, (11965, 11969, 25698, 25702), (
        Layer(15291, 25698, 4, 1792, 1791, (10199, 9464), (1793, 2589), (1789, 1790)),
        Layer(15295, 25702, 2, 1786, 1785, (10194, 9465), (1787, 2594), (1783, 1784)),
    )),
    133790: Frame("347", 43, 45, 21386, 21389, (
        7636, 8220, 8224, 11844, 11846, 11848, 11850, 11852, 11858,
        11860, 11862, 11864, 11874, 11876, 11878, 20661, 20665,
    ), (
        Layer(None, 20661, 4, 1472, 1471, (6997, 6837), (1473, 3780), (1469, 1470), 0.24310839),
        Layer(None, 20665, 2, 1466, 1465, (6995, 6834), (1467, 3777), (1463, 1464), 1.0),
    ), camera_xz=(-3672.244873047, -2806.903564453)),
    142924: Frame("283", 49, 51, 20574, 20577, (
        11084, 11086, 11088, 11090, 11092, 11098, 11100, 11102, 11104,
        11114, 11116, 11118, 19873, 19877,
    ), (
        Layer(None, 19873, 2, 1460, 1459, (6823, 6666), (1461, 3612), (1457, 1458), 1.0),
        Layer(None, 19877, 4, 1466, 1465, (6826, 6671), (1467, 3615), (1463, 1464), 0.65716147),
    ), camera_xz=(-3672.244873047, -2806.903564453)),
}


def named(element, name):
    child = element.find(f"./*[@name='{name}']")
    if child is None:
        raise ValueError(f"{element.get('name')}: missing {name}")
    return child


def value(element, name):
    return named(element, name).text


def verify(condition, message):
    if not condition:
        raise ValueError(message)


def collect(xml, frame):
    relevant = {}
    cloud_draws = []
    host_writes = []
    descriptor_changes = set()
    indices = {frame.buffer_create, frame.memory_bind, frame.submit}
    for layer in frame.layers:
        indices.update((layer.draw, layer.draw - 1, layer.draw - 3, layer.pipeline, layer.layout,
                        *layer.descriptors, *layer.allocations, *layer.set_layouts))
    for _, chunk in ET.iterparse(xml, events=("end",)):
        if chunk.tag != "chunk":
            continue
        index = int(chunk.get("chunkIndex"))
        name = chunk.get("name")
        if name == "vkCmdDrawIndexed" and value(chunk, "indexCount") == "1656":
            cloud_draws.append(index)
        if name in ("Internal::Coherent Mapped Memory Write", "vkFlushMappedMemoryRanges"):
            for region in chunk.iter("struct"):
                memory = region.find("./*[@name='memory']")
                if memory is not None and memory.text == MEMORY:
                    data = named(chunk, "MapData")
                    host_writes.append((index, int(value(region, "offset")), int(data.get("byteLength")), int(data.text)))
        if name.startswith(("vkCmdCopyBuffer", "vkCmdUpdateBuffer", "vkCmdFillBuffer")):
            verify(not any(resource.text == BUFFER for resource in chunk.iter("ResourceId")), "Unexpected GPU transfer referencing the UBO")
        if name == "vkBindBufferMemory" or name.startswith("vkBindBufferMemory2"):
            if any(resource.text == MEMORY for resource in chunk.iter("ResourceId")):
                verify(index == frame.memory_bind, f"Unexpected backing memory alias at chunk {index}")
        if name == "vkUpdateDescriptorSets" and index < frame.submit:
            descriptor_changes.update(resource.text for resource in chunk.iter("ResourceId")
                                      if resource.get("typename") == "VkDescriptorSet")
        if index in indices or name == "vkCreateShaderModule":
            relevant[index] = ET.fromstring(ET.tostring(chunk))
        chunk.clear()

    verify(tuple(cloud_draws) == frame.all_cloud_draws, f"Unexpected cloud draw candidates {cloud_draws}")
    bound = relevant[frame.memory_bind]
    verify(value(bound, "buffer") == BUFFER and value(bound, "memory") == MEMORY
           and value(bound, "memoryOffset") == "0", "Unexpected buffer backing")
    info = named(relevant[frame.buffer_create], "CreateInfo")
    verify(value(info, "size") == "16777216" and value(info, "usage") == "16",
           "Expected an exclusively uniform buffer")
    submit_refs = [item.text for item in relevant[frame.submit].iter("ResourceId")]
    verify(submit_refs.count(frame.command_buffer) == 1, "Expected command buffer in submit")
    for layer in frame.layers:
        sets = {value(relevant[index], "id") for index in layer.descriptors}
        verify(not sets & descriptor_changes, "Unexpected cloud descriptor update")
    return relevant, host_writes


def verify_shader(archive, chunks, module_id, stage, set_index, binding):
    module, = [chunk for chunk in chunks.values()
               if chunk.get("name") == "vkCreateShaderModule"
               and value(chunk, "ShaderModule") == module_id]
    code = module.find(".//buffer[@name='pCode']")
    bytecode = archive.read(f"{int(code.text):06}")
    verify(len(bytecode) == int(code.get("byteLength")), "Unexpected shader byte length")
    words = struct.unpack(f"<{len(bytecode) // 4}I", bytecode)
    verify(words[0] == 0x07230203, "Invalid SPIR-V")
    names = {}
    decorations = {}
    variables = {}
    pointers = {}
    models = []
    cursor = 5
    while cursor < len(words):
        count, opcode = divmod(words[cursor], 65536)
        verify(1 <= count <= len(words) - cursor, "Invalid SPIR-V instruction")
        operands = words[cursor + 1:cursor + count]
        if opcode == 5:  # OpName
            names[operands[0]] = struct.pack(f"<{len(operands) - 1}I", *operands[1:]).split(b"\0")[0]
        elif opcode == 15:  # OpEntryPoint
            models.append(operands[0])
        elif opcode == 32:  # OpTypePointer
            pointers[operands[0]] = operands[2]
        elif opcode == 59 and operands[2] == 2:  # OpVariable, Uniform storage
            variables[operands[1]] = operands[0]
        elif opcode == 71 and operands[1] in (33, 34):  # OpDecorate, Binding or DescriptorSet
            decorations.setdefault(operands[0], {})[operands[1]] = operands[2]
        cursor += count
    verify(models == [0 if stage == "1" else 4], "Unexpected shader stage")
    uniforms = [variable for variable, pointer in variables.items()
                if names.get(pointers.get(pointer)) == b"ufBlock"]
    verify(len(uniforms) == 1 and decorations.get(uniforms[0]) == {33: binding, 34: set_index},
           "Unexpected SPIR-V ufBlock binding")


def uniforms(archive, chunks, host_writes, frame, layer):
    draw = layer.draw
    textures = layer.textures
    draw_call, bind, pipe = (chunks[draw], chunks[draw - 1], chunks[draw - 3])
    verify(all(value(c, "commandBuffer") == frame.command_buffer for c in (draw_call, bind, pipe)),
           "Unexpected command buffer")
    verify(value(pipe, "pipeline") == value(chunks[layer.pipeline], "Pipeline"), "Unexpected graphics pipeline")
    pipeline_info = named(chunks[layer.pipeline], "CreateInfo")
    modules = {value(stage, "stage"): value(stage, "module") for stage in named(pipeline_info, "pStages")}
    verify_shader(archive, chunks, modules["1"], "1", 0, 1)
    verify_shader(archive, chunks, modules["16"], "16", 1, textures)
    pipeline_layout = value(pipeline_info, "layout")
    verify(value(bind, "layout") == pipeline_layout == value(chunks[layer.layout], "PipelineLayout"),
           "Unexpected pipeline layout")
    actual = [item.text for item in named(named(chunks[layer.layout], "CreateInfo"), "pSetLayouts")]
    expected = [value(chunks[i], "SetLayout") for i in layer.set_layouts]
    verify(actual == expected, "Unexpected descriptor set layout order")
    verify(value(bind, "firstSet") == "0", "Unexpected first bound descriptor set")
    sets = [item.text for item in named(bind, "pDescriptorSets")]
    offsets = [int(item.text) for item in named(bind, "pDynamicOffsets")]
    verify(len(sets) == len(offsets) == 2, "Expected two sets and one dynamic offset per set")
    result = []
    for set_id, offset, descriptor, allocate, set_layout, stage, texture_count in zip(
        sets, offsets, layer.descriptors, layer.allocations, layer.set_layouts,
        ("1", "16"), (1, textures), strict=True
    ):
        snapshot = chunks[descriptor]
        verify(value(snapshot, "id") == set_id == value(chunks[allocate], "DescriptorSet"),
               "Unexpected descriptor set id")
        layout_id, = [item.text for item in named(named(chunks[allocate], "AllocateInfo"), "pSetLayouts")]
        verify(layout_id == value(chunks[set_layout], "SetLayout"), "Unexpected allocation layout")
        slots = list(named(snapshot, "Bindings"))
        layouts = list(named(named(chunks[set_layout], "CreateInfo"), "pBindings"))
        verify(len(slots) == len(layouts) == texture_count + 1, "Unexpected texture count")
        verify([value(row, "type") for row in slots] == ["1"] * texture_count + ["8"],
               "Unexpected set descriptor types")
        verify(all(value(row, "stageFlags") == stage for row in layouts)
               and value(layouts[-1], "binding") == str(texture_count)
               and value(layouts[-1], "descriptorType") == "8", "Unexpected UBO stage layout")
        block = slots[-1]
        verify(value(block, "resource") == BUFFER and value(block, "range") == str(ROWS_SIZE),
               "Unexpected UBO resource or range")
        start = offset + int(value(block, "offset"))
        overlapping = [w for w in host_writes if w[0] < frame.submit
                       and w[1] < start + ROWS_SIZE and w[1] + w[2] > start]
        writer, base, size, member = max(overlapping)
        verify(writer == frame.writer and base <= start and start + ROWS_SIZE <= base + size,
               f"Expected a complete last write before queue submit at offset {start}")
        with archive.open(f"{member:06}") as stream:
            stream.seek(start - base)
            data = stream.read(ROWS_SIZE)
        print(f"  stage={stage} UBO offset={start} writer={writer} member={member:06} sha256={hashlib.sha256(data).hexdigest()}")
        rows = list(struct.iter_unpack("<4f", data))
        verify(len(rows) == 19 and all(math.isfinite(v) for row in rows for v in row),
               "Invalid 19-row UBO")
        result.append(rows)
    return result


def layer_state(vertex, pixel, frame, layer):
    x, z = frame.camera_xz
    verify(abs(vertex[12][3] - x) < 0.001 and abs(vertex[14][3] - z) < 0.001,
           "Vertex footprint does not match the fixed camera")
    verify(pixel[18] == (1.0, 1.0, 640.0, 360.0), "Pixel viewport does not match reduced cloud target")
    alpha = pixel[12 if layer.textures == 4 else 10]
    threshold = alpha[2]
    blend = vertex[18][0]
    verify(0 <= threshold <= 1 and 0 <= blend <= 1, "Invalid cloud alpha threshold or blend")
    if layer.expected_blend is not None:
        verify(math.isclose(blend, layer.expected_blend, rel_tol=0, abs_tol=0.000005),
               f"Expected documented blend {layer.expected_blend}, read {blend}")
    return {
        "height_m": vertex[13][1],
        "density": pixel[8][2],
        "alpha_mul": alpha[1] if threshold == 1.0 else alpha[1] * (1.0 - threshold),
        "alpha_threshold": threshold,
        "base_tex_scale": vertex[17][3],
        "distortion": pixel[8][1],
        "scroll": vertex[0][:2],
        # PS 449: pixel[8][3] = mNoiseSpeed1X, pixel[7][:3] = (1Y, 2X, 2Y).
        "noise_offset": (pixel[8][3], *pixel[7][:3]),
        "texture_blend": blend,
        "density_spot": vertex[1],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xml", type=Path, help="Capture exported as zip.xml")
    parser.add_argument("output", type=Path, nargs="?", help="Exclusive output JSON path")
    parser.add_argument("--frame", type=int, choices=FRAMES, default=85916)
    args = parser.parse_args()
    frame = FRAMES[args.frame]
    chunks, host_writes = collect(args.xml, frame)
    result = {}
    with ZipFile(args.xml.with_suffix("")) as archive:
        for name, layer in zip(("upper", "lower"), frame.layers, strict=True):
            event = f" E{layer.event}" if layer.event is not None else ""
            print(f"{name}{event} (chunk {layer.draw})")
            vertex, pixel = uniforms(archive, chunks, host_writes, frame, layer)
            result[name] = layer_state(vertex, pixel, frame, layer)
    verify(result["upper"]["height_m"] > result["lower"]["height_m"] > 0,
           "Unexpected cloud layer ordering")
    payload = json.dumps(result, indent=2, allow_nan=False) + "\n"
    if args.output:
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(payload)
    print(payload, end="")


if __name__ == "__main__":
    main()

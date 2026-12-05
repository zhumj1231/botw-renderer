"""Recover paired DrawTurf ranges and uniforms from structured captures."""
import argparse
from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import struct
import xml.etree.ElementTree as ET
from zipfile import ZipFile

import numpy as np

from make_turf_range_fixture import make_fixture
from verify_turf_templates import audit_prefixes, generate, verify


@dataclass(frozen=True)
class Scene:
    frames: dict[int, tuple[str, int, int]]
    vertex_base: int
    eye_xz: tuple[float, float]
    draws: int
    tiles: int
    triangles: int


SCENES = {
    "snow": Scene({133790: ("337", 12847, 13069), 142924: ("273", 12099, 12321)},
                  10820800, (-3672.244873047, -2806.903564453), 75, 18, 2860),
    "hillside": Scene({78333: ("391", 16435, 16483), 85916: ("429", 13939, 13987)},
                      22537408, (3190.150634765625, -1652.33349609375), 17, 7, 3903),
}
PIPELINE = "47817"
TEMPLATE_SIZE = 6400 * 3 * 8
BUFFER_MEMORIES = {"613": "614", "682": "683", "9093": "9094"}


def node(root, name):
    return root.find("./*[@name='%s']" % name)


def val(root, name):
    return node(root, name).text


def read_member(archive, member, offset=0, size=None):
    with archive.open(f"{member:06}") as file:
        file.seek(offset)
        blob = file.read() if size is None else file.read(size)
    if size is not None:
        assert len(blob) == size
    return blob


def read_frame(xml, scene, command, first_draw, last_draw):
    initial = {}
    host = defaultdict(list)
    buffers = {}
    usage = {}
    transfers = []
    sets = {}
    edits = set()
    draws = []
    modules = {}
    shader_ids = None
    submit = None
    active = None
    index = None
    vertex = None
    descriptors = None

    for _, c in ET.iterparse(xml, events=["end"]):
        if c.tag != "chunk":
            continue
        i = int(c.get("chunkIndex"))
        n = c.get("name")
        command_node = node(c, "commandBuffer")
        cb = command_node.text if command_node is not None else None
        if n == "vkCreateBuffer" and (ident := val(c, "Buffer")) in BUFFER_MEMORIES:
            usage[ident] = int(val(node(c, "CreateInfo"), "usage"))
        if n == "vkBindBufferMemory" and (mem := val(c, "memory")) in BUFFER_MEMORIES.values():
            assert mem not in buffers, (i, mem)
            buffers[mem] = (val(c, "buffer"), int(val(c, "memoryOffset")))
        if n == "Internal::Initial Contents":
            ident = val(c, "id")
            if val(c, "type") == "5" and ident in BUFFER_MEMORIES.values():
                assert val(c, "IsSparse") == "false"
                contents = node(c, "Contents")
                initial[ident] = (int(contents.text), int(contents.get("byteLength")))
            if val(c, "type") == "19":
                bindings = list(node(c, "Bindings"))
                sets[ident] = [[val(row, "type")] + (
                    [val(row, "resource"), val(row, "offset"), val(row, "range")]
                    if val(row, "type") == "8" else [val(row, "resource")]
                ) for row in bindings if val(row, "type") in ("1", "8")]
        if n in ("Internal::Coherent Mapped Memory Write", "vkFlushMappedMemoryRanges"):
            for region in c.iter("struct"):
                memory = node(region, "memory")
                if memory is not None and memory.text in BUFFER_MEMORIES.values():
                    data = node(c, "MapData")
                    host[memory.text].append((i, int(val(region, "offset")), int(data.get("byteLength")), int(data.text)))
        if n == "vkCmdCopyBuffer" and val(c, "destBuffer") == "682":
            transfers.extend((int(val(r, "dstOffset")), int(val(r, "size"))) for r in node(c, "pRegions"))
        if n.startswith(("vkCmdCopyBuffer2", "vkCmdUpdateBuffer", "vkCmdFillBuffer")):
            assert not any(x.text in BUFFER_MEMORIES for x in c.iter("ResourceId")), (n, i)
        if n == "vkUpdateDescriptorSets":
            edits.update(x.text for x in c.iter("ResourceId") if x.get("typename") == "VkDescriptorSet")
        if n == "vkCreateShaderModule":
            code = c.find(".//buffer[@name='pCode']")
            modules[val(c, "ShaderModule")] = (int(code.text), int(code.get("byteLength")))
        if n == "vkCreateGraphicsPipelines" and val(c, "Pipeline") == PIPELINE:
            state = node(c, "CreateInfo")
            assert val(state, "layout") == "47816"
            vi = node(state, "pVertexInputState")
            assert [val(b, "stride") for b in node(vi, "pVertexBindingDescriptions")] == ["8"]
            assert [(val(a, "format"), val(a, "offset")) for a in node(vi, "pVertexAttributeDescriptions")] == [("41", "0"), ("41", "4")]
            shader_ids = {val(s, "stage"): val(s, "module") for s in node(state, "pStages")}
        if cb == command:
            if n == "vkCmdBindPipeline" and val(c, "pipelineBindPoint") == "0":
                active = val(c, "pipeline")
            if n == "vkCmdBindIndexBuffer":
                index = (val(c, "buffer"), int(val(c, "offset")), val(c, "indexType"))
            if n == "vkCmdBindVertexBuffers" and val(c, "firstBinding") == "0":
                vertex = (node(c, "pBuffers")[0].text, int(node(c, "pOffsets")[0].text))
            if n == "vkCmdBindDescriptorSets" and val(c, "pipelineBindPoint") == "0":
                descriptors = (val(c, "layout"), val(c, "firstSet"),
                               [x.text for x in node(c, "pDescriptorSets")],
                               [int(x.text) for x in node(c, "pDynamicOffsets")])
            if n == "vkCmdDrawIndexed" and active == PIPELINE:
                assert index[0] == "9093" and index[2] == "0"
                assert vertex == ("682", scene.vertex_base)
                assert descriptors[:2] == ("47816", "0")
                draws.append((i, index[1], descriptors[2], descriptors[3],
                              int(val(c, "indexCount")), int(val(c, "firstIndex")),
                              int(val(c, "vertexOffset")), int(val(c, "instanceCount"))))
        if n == "vkQueueSubmit" and command in {
            cb.text for values in c.findall(".//array[@name='pCommandBuffers']") for cb in values
        }:
            assert submit is None
            submit = i
        c.clear()

    assert usage == {"613": 16, "682": 147, "9093": 64}, usage
    assert buffers == {mem: (buf, 0) for buf, mem in BUFFER_MEMORIES.items()}
    assert set(initial) == set(BUFFER_MEMORIES.values())
    assert not host["683"]
    assert not any(start < scene.vertex_base + 4*TEMPLATE_SIZE and start+size > scene.vertex_base
                   for start, size in transfers)
    assert submit and shader_ids and len(draws) == scene.draws
    assert (draws[0][0], draws[-1][0]) == (first_draw, last_draw)

    with ZipFile(xml.with_suffix("")) as archive:
        def overlay(memory):
            member, length = initial[memory]
            data = bytearray(read_member(archive, member, size=length))
            writers = []
            for event, offset, size, member in host[memory]:
                if event < submit:
                    data[offset:offset+size] = read_member(archive, member, size=size)
                    writers.append((event, offset, size, member))
            return data, writers

        generated, consumed = generate()
        verify(generated, consumed)
        digests = []
        full_block_matches = []
        block_bytes = []
        for block in range(4):
            pos = scene.vertex_base + block * TEMPLATE_SIZE
            native = read_member(archive, initial["683"][0], pos, TEMPLATE_SIZE)
            expected = generated[block % 2]
            if block >= 2:
                x, z = np.clip((expected[:,0,:2].astype(int) - 64) // 32, 0, 3).T
                bins = (x & 1) | ((z & 1) << 1) | ((x & 2) << 1) | ((z & 2) << 2)
                expected = expected[np.argsort(bins, kind="stable")]
            expected_bytes = expected.tobytes()
            full_block_matches.append(native == expected_bytes)
            block_bytes.append((native, expected_bytes))
            digests.append(sha256(native).hexdigest())

        uniform_mem, uniform_writers = overlay("614")
        index_mem, index_writers = overlay("9094")
        tiles = []
        ubo_sig = sha256()
        index_sig = sha256()
        for chunk, base_index, descriptor_ids, offsets, count, first, base_vertex, instances in draws:
            assert not (set(descriptor_ids) & edits)
            vs_set, ps_set = [sets[ident] for ident in descriptor_ids]
            assert [row[0] for row in vs_set] == ["1", "1", "1", "1", "8"]
            assert vs_set[-1] == ["8", "613", "0", "304"]
            assert ps_set == [["8", "613", "0", "32"]]
            offset = offsets[0]
            assert any(start <= offset < offset+304 <= start+size for _, start, size, _ in uniform_writers)
            vertex_rows = uniform_mem[offset:offset+304]
            values = struct.unpack("<76f", vertex_rows)
            start = base_index + first*2
            index_bytes = index_mem[start:start+count*2]
            assert any(start < end+size and start+count*2 > end for _, end, size, _ in index_writers)
            integers = struct.unpack(f"<{count}H", index_bytes)
            assert instances == 1 and count % 3 == 0
            assert integers == tuple(range(integers[0], integers[0]+count)), (chunk, integers[:9])
            assert integers[0]+base_vertex+count <= 6400*3*4
            assert all(abs(a - b) < 0.001 for a, b in zip((values[36], values[38]), scene.eye_xz))
            tiles.append({
                "eid": chunk, "origin": list(values[6:8]), "size": list(values[4:6]),
                "triangles": count//3, "first_vertex": integers[0]+base_vertex,
                "instance_count": instances, "length_focus_uv": list(values[26:28]),
                "uniforms": [list(values[i:i+4]) for i in range(0, len(values), 4)],
            })
            ubo_sig.update(vertex_rows)
            index_sig.update(index_bytes)
        referenced_blocks = {tile["first_vertex"] // (6400*3) for tile in tiles}
        for tile in tiles:
            block, first_vertex = divmod(tile["first_vertex"], 6400*3)
            start = first_vertex * 8
            end = start + tile["triangles"] * 3 * 8
            native, expected = block_bytes[block]
            assert native[start:end] == expected[start:end], (tile["eid"], block, start, end)
        report = {"digests": digests, "tiles": tiles, "full_template_block_matches": full_block_matches,
                  "referenced_template_blocks": sorted(referenced_blocks)}
        audit = audit_prefixes(generated, report)
        assert len({tuple(tile["origin"]) for tile in tiles}) == scene.tiles
        assert sum(tile["triangles"] for tile in tiles) == scene.triangles
        shaders = {stage: sha256(read_member(archive, member, size=size)).hexdigest()
                   for stage, ident in shader_ids.items() for member,size in [modules[ident]]}
    report.update({"event_ids_are_xml_chunks": True, "pipeline": PIPELINE,
                   "shader_sha256": shaders, "submit_chunk": submit,
                   "uniform_writer_chunks": [x[0] for x in uniform_writers],
                   "index_writer_chunks": [x[0] for x in index_writers],
                   "uniform_sha256": ubo_sig.hexdigest(), "index_sha256": index_sig.hexdigest(),
                   "prefix_audit": audit})
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene", choices=SCENES, default="snow")
    parser.add_argument("first_xml", type=Path, help="Structured export for Snow night or Hillside clear")
    parser.add_argument("second_xml", type=Path, help="Structured export for Snow day or Hillside rain")
    parser.add_argument("output", type=Path, help="Directory for the audit JSON and fixture for each frame")
    args = parser.parse_args()
    scene = SCENES[args.scene]
    reports = {frame: read_frame(xml, scene, *draw_range)
               for (frame, draw_range), xml in zip(scene.frames.items(), (args.first_xml, args.second_xml))}
    first, second = reports.values()
    assert first["shader_sha256"] == second["shader_sha256"]
    assert first["index_sha256"] == second["index_sha256"]

    args.output.mkdir(parents=True, exist_ok=True)
    for frame, report in reports.items():
        fixture = make_fixture(report["tiles"], legacy_style=False)
        report_path = args.output / f"wiiu-drawturf-ranges-{frame}.json"
        fixture_path = args.output / f"wiiu-turf-fixture-{frame}.json"
        for file, data in ((report_path, report), (fixture_path, fixture)):
            with file.open("x", encoding="utf-8") as stream:
                stream.write(json.dumps(data, indent=2, allow_nan=False) + "\n")
            print(file, sha256(file.read_bytes()).hexdigest())
        print(f"{frame}: submit XML chunk {report['submit_chunk']}; "
              f"{len(report['tiles'])} draws, {sum(t['triangles'] for t in report['tiles'])} triangles")


if __name__ == "__main__":
    main()

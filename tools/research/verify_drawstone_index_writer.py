"""Verify the JP v208 DrawStone index writer with optional raw replay readbacks."""

import argparse
import json
import struct
from pathlib import Path

from verify_grass_scatter_rpx import parse_sections, read_at


def stone_indices(base):
    for i in range(5):
        yield from (base, base + 1 + i, base + 1 + (i + 1) % 5)
    for i in range(5):
        yield from (base + 1 + (i + 1) % 5, base + 1 + i, base + 6 + i)
    for i in range(5):
        yield from (base + 6 + i, base + 6 + (i + 1) % 5, base + 1 + (i + 1) % 5)
    for i in range(5):
        yield from (base + 6 + (i + 1) % 5, base + 6 + i, base + 11)


def audit(rpx, readbacks):
    sections = parse_sections(rpx.read_bytes())

    def at(fmt, addr):
        return read_at(sections, ">" + fmt, addr)

    assert at("16s", 0x10337EBC)[0] == b"DrawStone__Stone"
    assert at("3I", 0x03911124) == (0x3C601033, 0x38637EBC, 0x4E800020)
    assert at("2I", 0x03911148) == (0x38600004, 0x4E800020)
    table = 0x103387C0
    assert at("I", table + 0xEC)[0] == 0x03911148
    assert at("3I", table + 0x104)[::2] == (0x0390DD44, 0x0390E2C8)
    seed, capacity, stride, topology = at("4I", 0x10337F54 + 4 * 0x1C)
    vertices, triangles = at("2H", topology)
    assert (seed, capacity, stride, vertices, triangles) == (0x41234567, 256, 12, 12, 20)
    assert at("2H", topology + 4) == (vertices, triangles)

    checked = {}
    for path in readbacks:
        raw = path.read_bytes()
        block_size = triangles * 3 * 2
        blocks, remainder = divmod(len(raw), block_size)
        if remainder or not 0 < blocks <= capacity:
            raise ValueError(f"{path}: unexpected DrawStone index readback size")
        expected = [
            index
            for block in range(blocks)
            for index in stone_indices(block * vertices)
        ]
        actual = [item[0] for item in struct.iter_unpack("<H", raw)]
        if actual != expected:
            first = next(i for i, (a, b) in enumerate(zip(actual, expected)) if a != b)
            raise ValueError(f"{path}: index {first} is {actual[first]}, expected {expected[first]}")
        checked[path.name] = {"blocks": blocks, "indices": len(actual)}

    return {
        "rpxtype": 4,
        "template_seed": hex(seed),
        "template_capacity": capacity,
        "vertex_stride": stride,
        "vertices_per_block": vertices,
        "triangles_per_block": triangles,
        "vertex_writer": "0x0390dd44",
        "index_writer": "0x0390e2c8",
        "readbacks": checked,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rpx", type=Path, help="local updated Wii U JP v208 U-King.rpx")
    parser.add_argument("index_readbacks", type=Path, nargs="*", help="little-endian u16 replay bytes")
    args = parser.parse_args()
    print(json.dumps(audit(args.rpx, args.index_readbacks), indent=2))

"""Verify the JP v208 DrawStone template with optional raw replay readbacks."""

import argparse
import json
import math
import struct
from pathlib import Path

from verify_grass_scatter_rpx import parse_sections, read_at
from verify_turf_templates import random_words


def stone_indices(base):
    for i in range(5):
        yield from (base, base + 1 + i, base + 1 + (i + 1) % 5)
    for i in range(5):
        yield from (base + 1 + (i + 1) % 5, base + 1 + i, base + 6 + i)
    for i in range(5):
        yield from (base + 6 + i, base + 6 + (i + 1) % 5, base + 1 + (i + 1) % 5)
    for i in range(5):
        yield from (base + 6 + (i + 1) % 5, base + 6 + i, base + 11)


def packed_root(radius_word, angle_word):
    radius = (radius_word >> 9) / (1 << 23) or 0.5
    angle = (angle_word >> 9) / (1 << 23) or 0.5
    offset = math.sqrt(-2 * math.log(radius)) * math.sin(math.tau * angle)
    return int(255 * min(max(0.5 + offset / 6, 0.0), 1.0))


def packed_stones(seed, blocks):
    # The executable fills the vertex writer's normal table at runtime.
    # These signed axes are the observed fixed icosahedron ordering.
    minor, major = 41, 66
    axes = (
        (minor, major, 0), (-minor, major, 0), (0, minor, major),
        (major, 0, minor), (major, 0, -minor), (0, minor, -major),
        (-major, 0, minor), (0, -minor, major), (minor, -major, 0),
        (0, -minor, -major), (-major, 0, -minor), (-minor, -major, 0),
    )
    normals = [struct.pack("4b", *axis, 0) for axis in axes]
    # The shared writer rejects roots already occupied on the wrapped 128² grid.
    # Rejected candidates still consume their full RNG sequence.
    random = random_words(seed, 25 * 4096)
    claimed = set()
    packed = bytearray()
    for attempt in range(4096):
        words = [next(random) for _ in range(25)]
        x = packed_root(words[1], words[2])
        z = packed_root(words[3], words[4])
        key = (x & 127, z & 127)
        if key in claimed:
            continue
        claimed.add(key)
        common = bytes(word * 255 >> 32 for word in words[8:12])
        radius = 63 + (words[7] * 192 >> 32)
        for i, normal in enumerate(normals):
            varied = words[13 + i] * 255 >> 32
            packed.extend(bytes((x, z, radius, common[0], varied)) + common[1:] + normal)
        if len(claimed) == blocks:
            return packed, attempt + 1
    raise ValueError("insufficient unique stone roots")


def audit_submission(at, table):
    # The Stone constructor installs its type-4 vtable in registry slot 0x84.
    # The selector-11 branch loads that object and passes helper case 2.
    assert at("I", 0x036DF5F8)[0] == 0x3FC01034
    assert at("I", 0x036DF634)[0] == 0x3BDE87C0
    assert at("I", 0x036E00AC)[0] == 0x93D10020
    assert at("4I", 0x036E015C) == (0x3A730001, 0x92390000, 0x358CFFFF, 0x3B390004)
    assert at("I", 0x03906D34)[0] == 0x48000110
    assert at("6I", 0x03906E60) == (0x3BC00084, 0x91810034, 0x39800002,
                                    0x2C1D0009, 0x3BE0000E, 0x91810038)
    # The short-cell loop applies the density helper before the virtual draw.
    assert at("2I", 0x03908474) == (0x4BCA74A9, 0xEF9C0072)
    assert at("I", table + 0xF4)[0] == 0x0390934C
    assert at("2I", 0x03908AC8) == (0x800A00F4, 0xFC20E090)
    assert at("3I", 0x03908AE4) == (0x38C0FFFF, 0x7FA8EB78, 0x4E800421)
    # The no-bin path truncates capacity * ratio, then scales by 3 * triangles.
    assert at("2I", 0x039094E4) == (0xECC007F2, 0xFD20301E)
    assert at("4I", 0x0390991C) == (0xA1880002, 0x7C09FA2E, 0x7D4A61D6, 0x1CCA0003)
    assert at("I", 0x03909940)[0] == 0x4802008D
    assert at("3I", 0x035AF9F0) == (0x889B0036, 0x7C840774, 0x48017035)
    assert at("3I", 0x035AFA14) == (0x895B0026, 0xC0C3015C, 0xC103016C)
    assert at("3I", 0x035B0140) == (0xC1A83F04, 0xC0083F00, 0xED6A0378)


def audit(rpx, readbacks, packed_readbacks):
    sections = parse_sections(rpx.read_bytes())

    def at(fmt, addr):
        return read_at(sections, ">" + fmt, addr)

    assert at("16s", 0x10337EBC)[0] == b"DrawStone__Stone"
    assert at("3I", 0x03911124) == (0x3C601033, 0x38637EBC, 0x4E800020)
    assert at("2I", 0x03911148) == (0x38600004, 0x4E800020)
    table = 0x103387C0
    assert at("I", table + 0xEC)[0] == 0x03911148
    assert at("3I", table + 0x104)[::2] == (0x0390DD44, 0x0390E2C8)
    audit_submission(at, table)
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

    packed_checked = {}
    for path in packed_readbacks:
        raw = path.read_bytes()
        blocks, remainder = divmod(len(raw), vertices * stride)
        if remainder or not 0 < blocks <= capacity:
            raise ValueError(f"{path}: unexpected DrawStone vertex readback size")
        expected, candidates = packed_stones(seed, blocks)
        if raw != expected:
            first = next(i for i, (a, b) in enumerate(zip(raw, expected)) if a != b)
            raise ValueError(f"{path}: vertex byte {first} is {raw[first]}, expected {expected[first]}")
        packed_checked[path.name] = {"blocks": blocks, "candidates": candidates, "bytes": len(raw)}

    return {
        "rpxtype": 4,
        "template_seed": hex(seed),
        "template_capacity": capacity,
        "vertex_stride": stride,
        "vertices_per_block": vertices,
        "triangles_per_block": triangles,
        "vertex_writer": "0x0390dd44",
        "index_writer": "0x0390e2c8",
        "draw_method": "0x0390934c",
        "whole_template_draw_call": "0x03909940",
        "density_helper": "0x035af91c",
        "density_helper_case": 2,
        "field_draw_selector": 11,
        "readbacks": checked,
        "packed_readbacks": packed_checked,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rpx", type=Path, help="local updated Wii U JP v208 U-King.rpx")
    parser.add_argument("index_readbacks", type=Path, nargs="*", help="little-endian u16 replay bytes")
    parser.add_argument("--packed", nargs="+", type=Path, default=[], help="packed vertex replay bytes")
    args = parser.parse_args()
    print(json.dumps(audit(args.rpx, args.index_readbacks, args.packed), indent=2))

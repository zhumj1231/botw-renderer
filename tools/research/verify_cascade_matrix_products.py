"""Verify the final two cascade matrix products in a local JP v208 RPX."""

import argparse
import json
from pathlib import Path

from verify_grass_scatter_rpx import parse_sections, read_at


AFFINE = (
    (10, -11, -12, -12),
    (0, 4, -8, 6),
    (-5, 0, -1, -12),
    (0, 0, 0, 1),
)
PROJECTION = (
    (-5, -8, -6, 11),
    (7, 10, 5, 7),
    (-1, 2, -9, 6),
    (-1, 2, 11, 6),
)
CLIP_TO_UV = (
    (0.5, 0.0, 0.0, 0.5),
    (0.0, -0.5, 0.0, 0.5),
    (0.0, 0.0, 0.5, 0.5),
    (0.0, 0.0, 0.0, 1.0),
)


def pair_memory(base, matrix):
    return {
        base + 16 * row + 8 * pair: values[2 * pair:2 * pair + 2]
        for row, values in enumerate(matrix)
        for pair in (0, 1)
    }


def multiply(left, right):
    return tuple(
        tuple(sum(a * b for a, b in zip(row, column)) for column in zip(*right))
        for row in left
    )


def run_paired_block(sections, start, end, pointer_registers, memory, pairs, address_setup=()):
    for pc in range(start, end, 4):
        if pc in address_setup:
            continue
        word, = read_at(sections, ">I", pc)
        opcode = word >> 26
        rt, ra, rb, rc = ((word >> shift) & 31 for shift in (21, 16, 11, 6))
        if opcode in (56, 60):
            # Both blocks use paired float loads and stores with GQR0.
            assert word & 0xF800 == 0, hex(pc)
            address = pointer_registers[ra] + (word & 0x7FF)
            if opcode == 56:
                pairs[rt] = memory[address]
            else:
                memory[address] = pairs[rt]
            continue
        operation = (word >> 1) & 31
        assert opcode == 4 and operation in (12, 13, 14, 15), hex(pc)
        lane = pairs[rc][operation & 1]
        accumulated = pairs[rb] if operation in (14, 15) else (0, 0)
        pairs[rt] = tuple(value * lane + acc for value, acc in zip(pairs[ra], accumulated))


def matrix_at(memory, base):
    return tuple(
        memory[base + 16 * row] + memory[base + 16 * row + 8]
        for row in range(4)
    )


def read_uv_constructor(sections):
    values = {
        11: read_at(sections, ">f", 0x10370708)[0],
        13: read_at(sections, ">f", 0x1037070C)[0],
        12: read_at(sections, ">f", 0x10370864)[0],
        0: read_at(sections, ">f", 0x10370890)[0],
    }
    lanes = []
    for i in range(16):
        word, = read_at(sections, ">I", 0x03B1103C + 4 * i)
        assert (word >> 16) & 31 == 11
        assert (word >> 26, word & 0xFFFF) == (
            (53, 0x7A3C) if i == 0 else (52, 4 * i)
        )
        lanes.append(values[(word >> 21) & 31])
    return tuple(tuple(lanes[i:i + 4]) for i in range(0, 16, 4))


def verify(sections):
    memory = pair_memory(0xF4, AFFINE[:3]) | pair_memory(0x244, PROJECTION)
    implicit_affine_pair = read_at(sections, ">2f", 0x10370718)
    assert implicit_affine_pair == (0, 1)
    run_paired_block(
        sections, 0x03B0FE6C, 0x03B0FF44, {29: 0}, memory, {29: implicit_affine_pair},
        address_setup=(0x03B0FF18, 0x03B0FF24, 0x03B0FF30, 0x03B0FF3C),
    )
    intermediate = matrix_at(memory, 0x284)
    assert intermediate == multiply(PROJECTION, AFFINE)
    assert intermediate != multiply(AFFINE, PROJECTION)

    conversion = read_uv_constructor(sections)
    assert conversion == CLIP_TO_UV
    memory.update(pair_memory(0xF00, conversion))
    run_paired_block(sections, 0x03C6FA90, 0x03C6FB90, {3: 0xF00, 4: 0x284, 5: 0x284}, memory, {})
    result = matrix_at(memory, 0x284)
    assert result == multiply(conversion, intermediate)
    assert result != multiply(intermediate, conversion)
    return {"product_order": ["clip_to_uv", "projection_0x244", "affine_0xf4"],
            "clip_to_uv": conversion}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rpx", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(parse_sections(args.rpx.read_bytes())), indent=2))

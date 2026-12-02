"""Verify the observed Wii U JP v208 VFog property reader and one writer."""
import argparse
import json
from pathlib import Path

from verify_grass_scatter_rpx import parse_sections, read_at


def verify(sections):
    instructions = {
        0x0383B77C: 0x3F801048,  # lis r28,0x1048
        0x0383B784: 0x3B9CC210,  # addi r28,r28,-0x3df0
        0x0383C2D0: 0x80DC0000,  # lwz r6,0(r28)
        0x0383C2DC: 0x3FC00001,  # lis r30,1
        0x0383C2E0: 0x3BDE3508,  # addi r30,r30,0x3508
        0x0383C2E8: 0x7C26F42E,  # lfsx f1,r6,r30
        0x0383C2EC: 0x3880000E,  # li r4,14
        0x0383C2F0: 0x4BFFE02D,  # bl 0x0383a31c
        0x031FD2F0: 0x3FE01048,  # lis r31,0x1048
        0x031FD2F4: 0x847FC210,  # lwzu r3,-0x3df0(r31)
        0x031FD304: 0x807F0000,  # lwz r3,0(r31)
        0x031FD310: 0x48588BA5,  # bl 0x03785eb4
        0x03785F3C: 0x7C7E1B78,  # mr r30,r3
        0x03785F54: 0x3FE00001,  # lis r31,1
        0x03785F60: 0x3BFF3508,  # addi r31,r31,0x3508
        0x03785F88: 0x3D201032,  # lis r9,0x1032
        0x03785F8C: 0xC3E98ED8,  # lfs f31,-0x7128(r9)
        0x03785F90: 0x7FBEFA14,  # add r29,r30,r31
        0x037860A4: 0xD3FD0000,  # stfs f31,0(r29)
    }
    for address, expected in instructions.items():
        word, = read_at(sections, ">I", address)
        if word != expected:
            raise ValueError(f"{address:#010x}: expected {expected:#010x}, got {word:#010x}")
    value, = read_at(sections, ">f", 0x10318ED8)
    if value != 1.0:
        raise ValueError(f"Unexpected branch value {value}")
    return {
        "global_pointer": "0x1047c210",
        "field_offset": "0x13508",
        "reader": "0x0383c2e8",
        "property_slot": 14,
        "conditional_writer": "0x037860a4",
        "writer_call": "0x031fd310",
        "conditional_value": value,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rpx", type=Path, help="U-King.rpx from the local JP v208 update")
    args = parser.parse_args()
    print(json.dumps(verify(parse_sections(args.rpx.read_bytes())), indent=2))

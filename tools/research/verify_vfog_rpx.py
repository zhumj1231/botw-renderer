"""Verify the observed Wii U JP v208 VFog reader and sampled update paths."""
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
        0x03785FA4: 0x4BFFE489,  # bl 0x0378442c
        0x03784478: 0x7C7E1B78,  # mr r30,r3
        0x037845D0: 0xC3AB8F44,  # lfs f29,-0x70bc(r11)
        0x037849A8: 0xC126914C,  # lfs f9,-0x6eb4(r6)
        0x037849AC: 0xFC1B4800,  # fcmpu f27,f9
        0x037849B0: 0x408200FC,  # bne 0x03784aac
        0x037849B4: 0xC121004C,  # lfs f9,0x4c(r1)
        0x037849B8: 0xC1610050,  # lfs f11,0x50(r1)
        0x037849C0: 0xC0C10054,  # lfs f6,0x54(r1)
        0x037849C8: 0xC0E10058,  # lfs f7,0x58(r1)
        0x037849D0: 0xFC000000,  # fcmpu f0,f0
        0x037849D4: 0x41820034,  # beq 0x03784a08
        0x03784A08: 0x80FE754C,  # lwz r7,0x754c(r30)
        0x03784A0C: 0x2C070002,  # cmpwi r7,2
        0x03784A20: 0x40810074,  # ble 0x03784a94
        0x03784A3C: 0xEDAB333A,  # fmadds f13,f11,f12,f6
        0x03784A40: 0xD1BD0000,  # stfs f13,0(r29)
        0x03784A48: 0x2C070001,  # cmpwi r7,1
        0x03784A54: 0x40810040,  # ble 0x03784a94
        0x03784A68: 0xEDAB333A,  # fmadds f13,f11,f12,f6
        0x03784A6C: 0xD1BD0000,  # stfs f13,0(r29)
        0x03784A74: 0x2C070000,  # cmpwi r7,0
        0x03784A78: 0x4082001C,  # bne 0x03784a94
        0x03784A88: 0x4081000C,  # ble 0x03784a94
        0x03784AA4: 0xEDAB333A,  # fmadds f13,f11,f12,f6
        0x03784AA8: 0xD1BD0000,  # stfs f13,0(r29)
    }
    for address, expected in instructions.items():
        word, = read_at(sections, ">I", address)
        if word != expected:
            raise ValueError(f"{address:#010x}: expected {expected:#010x}, got {word:#010x}")
    value, = read_at(sections, ">f", 0x10318ED8)
    if value != 1.0:
        raise ValueError(f"Unexpected branch value {value}")
    constant_words = {
        0x1031901C: 0x3ECCCCCD,  # 0.4
        0x10318F44: 0x3F000000,  # 0.5
        0x10319198: 0x3F19999A,  # 0.6
        0x1031919C: 0x3DCCCCCD,  # 0.1
        0x1031914C: 0x40800000,  # 4.0
    }
    for address, expected in constant_words.items():
        word, = read_at(sections, ">I", address)
        if word != expected:
            raise ValueError(f"{address:#010x}: expected {expected:#010x}, got {word:#010x}")
    return {
        "smoothing_writer": {
            "method": "0x0378442c",
            "store_addresses": ["0x03784a40", "0x03784a6c", "0x03784aa8"],
            "mode_offset": "0x754c",
            "target_caps": {"0": 0.4, "1": 0.5, "2": 0.6},
            "blend_weight": 0.1,
            "stack_samples": ["0x4c", "0x50", "0x54", "0x58"],
        },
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

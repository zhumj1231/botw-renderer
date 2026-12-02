"""Confirm the JP v208 CPU DrawCross and DrawTurf writer inputs."""
from __future__ import print_function

import argparse
import json
import struct
import zlib


def parse_sections(blob):
    assert blob[:6] == b"\x7fELF\x01\x02", "expected a 32-bit big-endian RPX"
    header_start = struct.unpack_from(">I", blob, 32)[0]
    entry_size, count = struct.unpack_from(">HH", blob, 46)
    sections = []
    for i in range(count):
        header = struct.unpack_from(">10I", blob, header_start + i * entry_size)
        _, kind, flags, base, offset, length, _, _, _, _ = header
        if not length or kind == 8:
            sections.append((header, b""))
            continue
        data = blob[offset:offset + length]
        if flags & 0x08000000:
            data = zlib.decompress(data[4:])
        sections.append((header, data))
    return sections


def read_at(sections, fmt, address):
    for header, data in sections:
        base = header[3]
        if base and base <= address and address + struct.calcsize(fmt) <= base + len(data):
            return struct.unpack_from(fmt, data, address - base)
    raise ValueError("address {:#x} outside loaded sections".format(address))


def audit(sections):
    def at(fmt, address):
        return read_at(sections, fmt, address)

    u = at(">4f", 0x1047CFE0)
    v = at(">4f", 0x1047CFF8)
    coords = list(zip(u, v))
    uv_bytes = [[int(a * 255), int(b * 255)] for a, b in coords]
    assert uv_bytes == [[51, 0], [140, 0], [51, 255], [140, 255]]
    gaussian = at(">2f", 0x10338084)
    center_scale = at(">f", 0x103380A8)[0]
    half_width = at(">f", 0x103380AC)[0]
    assert gaussian[0] == -2 and abs(gaussian[1] - 6.2831853) < 1e-5
    assert center_scale == 0.1875 and abs(half_width - 0.06) < 1e-7
    seed, count, stride, _, flags, clusters, sigma = at(">6If", 0x10338018)
    assert (seed, count, stride, flags, clusters) == (0x61234567, 576, 4, 0x01010000, 8)
    assert abs(sigma - 0.2) < 1e-7

    # A known constructor case stores r27 to the object's virtual-table field.
    assert at(">I", 0x036E070C)[0] == 0x93710020
    # Paired-single center scale, followed by addition of (0.5, 0.5).
    assert at(">I", 0x0390BBEC)[0] == 0x11200298
    assert at(">I", 0x0390BC2C)[0] == 0x10E9402A
    # Draw count is truncated after multiplying by the tile ratio.
    assert at(">2I", 0x03909668) == (0xEC0B07F2, 0xFD00001E)
    # The 10 m tile path reads the distance halfword and template-selector byte.
    assert at(">I", 0x03923394)[0] == 0xA1450010
    assert at(">I", 0x03923444)[0] == 0x896B0015
    assert at(">f", 0x103394A4)[0] == 65535.0
    assert at(">4f", 0x1047D044) == (1.5, 12.0, 46.0, 35.0)

    functions = {}
    for header, data in sections:
        if header[1] != 4:
            continue
        symtab = sections[header[6]][1]
        for offset in range(0, len(data), 12):
            address, info, addend = struct.unpack_from(">IIi", data, offset)
            if address not in (0x10338424, 0x1033842C) or info & 255 != 1:
                continue
            value = struct.unpack_from(">I", symtab, 16 * (info >> 8) + 4)[0]
            functions[address] = value + addend
    assert functions == {0x10338424: 0x0390B8F8, 0x1033842C: 0x0390BE94}
    return {"vertices_uv_bytes": uv_bytes,
            "clustered_template": {"seed": hex(seed), "cards": count, "stride": stride,
                                   "clusters": clusters, "sigma": sigma},
            "gaussian_scale_and_angle": gaussian,
            "center_packing_scale": center_scale,
            "card_packing_half_width": half_width,
            "distance_ramp": {"far_at_reference_fov_m": 46.0, "span_m": 35.0},
            "predicted_width_m_at_10m_tile": 10 * 4 * half_width * (u[1] - u[0]),
            "virtual_methods": {hex(slot): hex(target) for slot, target in functions.items()},
            "tile_writer": audit_cross_record_writer(sections)}


def audit_cross_record_writer(sections):
    def words(address, count):
        return read_at(sections, ">{}I".format(count), address)

    # The writer uses a scratch flag byte initialized to 0x18.
    assert words(0x0391DC2C, 4) == (0x38A00018, 0x895B000E, 0x3AA90001, 0x98A90001)
    # lhz loads the first halfword. rlwinm. rotates source bit 1 into
    # the least significant bit and clears every other bit before beq.
    for address in (0x0391DEC0, 0x0391DECC, 0x0391DED8, 0x0391DEE4):
        load, extract, branch = words(address - 8, 3)
        assert load >> 26 == 40 and load & 0xFFFF == 0
        assert extract >> 26 == 21 and extract & 0xFFFF == 0xFFFF
        assert branch & 0xFFFF0000 == 0x41820000
    assert words(0x0391DEEC, 2) == (0x38800002, 0x48006061)
    # 0x392386c tests a nonempty intersection, 0x3923880 requires all bits.
    assert words(0x0392386C, 4) == (0x88030000, 0x7C002038, 0x3180FFFF, 0x7C6C0110)
    assert words(0x03923880, 5) == (0x89830000, 0x7D802038, 0x7C002278, 0x7C0C0034, 0x5583D97E)
    assert words(0x0391E0E8, 7) == (
        0x38800012, 0x48005795, 0x2C030000, 0x41820010, 0x893B000F, 0x39290001, 0x993B000F,
    )
    # Distance uses X, Y and Z. The writer quantizes it to metres / 1000 in a u16.
    assert words(0x03923868, 1) == (0x4834C4DC,)
    assert words(0x03C6FD44, 7) == (
        0xE0430004, 0xE0640004, 0x10C21828, 0xE0830000, 0xE0A40000, 0x10C601B2, 0x10E42828,
    )
    assert words(0x03C6FD78, 3) == (0x102731FA, 0xEDAB5828, 0x10213194)
    assert words(0x0391E1BC, 1) == (0xB13B0010,)
    distance_range = read_at(sections, ">f", 0x10339488)[0]
    assert distance_range == 1000.0
    return {
        "scratch_byte_initial": "0x18",
        "corner_word_tested_bit": "0x02",
        "cross_required_mask": "0x12",
        "excluded_mask": "0x20",
        "eligibility_counter_offset": "0x0f",
        "distance_offset": "0x10",
        "distance_components": "xyz",
        "distance_quantization_range_m": distance_range,
    }


def audit_turf(sections):
    def words(address, count):
        return read_at(sections, ">{}I".format(count), address)

    # The three virtual slots identify the type query, packed writer and index writer.
    table = 0x103381F8
    assert words(table + 0xEC, 1) == (0x03910B14,)
    assert words(table + 0x104, 3)[::2] == (0x0390B01C, 0x0390B630)
    assert words(0x03910B14, 2) == (0x38600000, 0x4E800020)  # li r3,0; blr
    seed, triangles, stride = words(0x10337F54, 3)
    assert (seed, triangles, stride) == (0x01234567, 6400, 8)
    # Type selects a 28-byte record. The unset object seed falls back to its first word.
    assert words(0x03909C1C, 5) == (0x1C03001C, 0x809E0060, 0x3D801033, 0x398C7F54, 0x2C040000)
    assert words(0x03909C38, 4) == (0x809F0000, 0x909E0060, 0x38610084, 0x4B7BAC99)
    # Same RNG in the pre-call draw and in the writer's r8 argument.
    assert words(0x0390A19C, 3) == (0x38610084, 0x3AE40100, 0x4B7BA7F9)
    assert words(0x0390A1C0, 3) == (0x80170004, 0x7C0903A6, 0x39010084)
    assert words(0x0390A1E0, 1) == (0x4E800421,)
    # Paired XZ packing uses separate multiplies/adds and truncates toward zero.
    assert words(0x0390B320, 2) == (0x11A90298, 0x114D582A)
    assert words(0x0390B510, 1) == (0xEDAA02F2,)
    assert words(0x0390B524, 1) == (0xED8002F2,)
    assert words(0x0390B584, 2) == (0x9CBE0008, 0x995E0001)
    bias = read_at(sections, ">f", 0x10338080)[0]
    scale = read_at(sections, ">f", 0x10338094)[0]
    quantization = read_at(sections, ">f", 0x1033809C)[0]
    assert (bias, scale, quantization) == (0.5, 0.1666666716337204, 255.0)
    return {
        "default_seed": hex(seed),
        "type": 0,
        "triangles_per_template": triangles,
        "vertex_stride_bytes": stride,
        "rng_init_call": "0x03909c44",
        "rng_pre_writer_draw": "0x0390a1a4",
        "virtual_writer_call": "0x0390a1e0",
        "vertex_writer": "0x0390b01c",
        "root_packing": {"scale": scale, "bias": bias, "quantization": quantization},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rpx", help="Wii U JP v208 U-King.rpx from the local update dump")
    parser.add_argument("--turf", action="store_true", help="verify the DrawTurf constructor and default seed")
    args = parser.parse_args()
    audit_writer = audit_turf if args.turf else audit
    with open(args.rpx, "rb") as stream:
        print(json.dumps(audit_writer(parse_sections(stream.read())), indent=2))

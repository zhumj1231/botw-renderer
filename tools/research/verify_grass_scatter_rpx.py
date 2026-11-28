"""Confirm the JP v208 CPU grass-card writer and its four-vertex constants."""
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


def audit(sections):
    def at(fmt, address):
        for header, data in sections:
            base = header[3]
            if base and base <= address and address + struct.calcsize(fmt) <= base + len(data):
                return struct.unpack_from(fmt, data, address - base)
        raise ValueError("address {:#x} outside loaded sections".format(address))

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
            "virtual_methods": {hex(slot): hex(target) for slot, target in functions.items()}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rpx", help="Wii U JP v208 U-King.rpx from the local update dump")
    with open(parser.parse_args().rpx, "rb") as stream:
        print(json.dumps(audit(parse_sections(stream.read())), indent=2))

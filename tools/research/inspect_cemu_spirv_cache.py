"""Inventory a local Cemu V3 SPIR-V cache or extract one indexed variant."""

import argparse
from collections import Counter
import hashlib
import json
import os
import struct
import zlib


HEADER = struct.Struct("<IIQQI")
ENTRY = struct.Struct("<QQQIB3x")
STAGES = {0: "vertex", 3: "geometry", 4: "fragment", 5: "compute"}


def records(stream):
    magic, _, base, offset, size = HEADER.unpack(stream.read(HEADER.size))
    end = os.fstat(stream.fileno()).st_size
    if magic != 0x8371B696 or not size or size % ENTRY.size or base + offset + size > end:
        raise ValueError("invalid Cemu V3 FileCache header")
    stream.seek(base + offset)
    table = stream.read(size)
    for h1, h2, location, length, flags in ENTRY.iter_unpack(table):
        if not length or (h1, h2) == (0xEFEFEFEFEFEFEFEF, 0xFEFEFEFEFEFEFEFE):
            continue
        if base + location + length > end or flags & ~1:
            raise ValueError("invalid cache entry for {:016x}:{:016x}".format(h1, h2))
        yield h1, h2, base + location, length, flags


def read_module(stream, offset, length, flags):
    stream.seek(offset)
    blob = stream.read(length)
    if flags & 1:
        size, = struct.unpack_from(">I", blob)
        blob = zlib.decompress(blob[4:])
        if len(blob) != size:
            raise ValueError("cache payload does not match its decompressed length")
    if len(blob) < 20 or len(blob) % 4 or blob[:4] != b"\x03\x02\x23\x07":
        raise ValueError("cache entry does not contain a SPIR-V module")
    return blob


def execution_stage(blob):
    offset = 20
    while offset < len(blob):
        opcode, words = struct.unpack_from("<HH", blob, offset)
        if not words or offset + words * 4 > len(blob):
            raise ValueError("invalid SPIR-V instruction")
        if opcode == 15 and words >= 4:  # OpEntryPoint
            model, = struct.unpack_from("<I", blob, offset + 4)
            return STAGES.get(model, str(model))
        offset += words * 4
    raise ValueError("SPIR-V module has no entry point")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", help="local shaderCache/precompiled/*_spirv.bin")
    parser.add_argument("--base-hash", type=lambda value: int(value, 16))
    parser.add_argument("--cache-key", type=lambda value: int(value, 16),
                        help="optional second cache key for a specific variant")
    parser.add_argument("--sha256", help="optional digest from RenderDoc shader reflection")
    parser.add_argument("--output", help="optional output for one matched SPIR-V module")
    args = parser.parse_args()
    if args.cache_key is not None and args.base_hash is None:
        parser.error("--cache-key requires --base-hash")
    if args.output and args.base_hash is None and not args.sha256:
        parser.error("--output requires --base-hash or --sha256")
    if args.sha256 and (len(args.sha256) != 64 or any(
            character not in "0123456789abcdefABCDEF" for character in args.sha256)):
        parser.error("--sha256 needs 64 hexadecimal digits")
    report = {"modules": 0, "stages": Counter()}
    matches = []
    lookup = args.base_hash is not None or args.sha256 is not None
    with open(args.cache, "rb") as stream:
        for h1, h2, offset, length, flags in records(stream):
            if args.base_hash is not None and h1 != args.base_hash:
                continue
            if args.cache_key is not None and h2 != args.cache_key:
                continue
            blob = read_module(stream, offset, length, flags)
            digest = hashlib.sha256(blob).hexdigest() if lookup else None
            if args.sha256 and digest != args.sha256.lower():
                continue
            stage = execution_stage(blob)
            report["modules"] += 1
            report["stages"][stage] += 1
            if lookup:
                matches.append(({"base_hash": "{:016x}".format(h1),
                                 "cache_key": "{:016x}".format(h2),
                                 "stage": stage, "bytes": len(blob),
                                 "sha256": digest}, offset, length, flags))
        if args.output:
            if len(matches) != 1:
                parser.error("--output requires exactly one matching variant")
            blob = read_module(stream, *matches[0][1:])
            with open(args.output, "xb") as output:
                output.write(blob)
    if lookup:
        report["matches"] = [entry[0] for entry in matches]
    print(json.dumps(report, sort_keys=True, indent=2))
    return int(lookup and not matches)


if __name__ == "__main__":
    raise SystemExit(main())

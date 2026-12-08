"""Decode opt-in BOTW_OPAQUE_WRITER_MARKER opaque HDR readbacks and verify exact D32.

Compares a marker capture's *.opaque-hdr.rgba16f-d32.bin against the unmodified stock
capture's *.opaque-hdr.rgba16f-d32.bin and *.gbuffer.rt0-rt1-rt3.bin, verifies bit-exact
D32 (and optional RT0 class), and summarizes final opaque HDR writers for both the
Tarrey right-road crop [864,384,960,480) and the full 1280x720 environment mask.
"""
import argparse
import hashlib
import json
import math
import struct
from collections import Counter
from pathlib import Path

WIDTH = 1280
HEIGHT = 720
HDR_PITCH = ((WIDTH * 8 + 255) // 256) * 256
DEPTH_PITCH = ((WIDTH * 4 + 255) // 256) * 256
RT0_PITCH = ((WIDTH * 2 + 255) // 256) * 256
HDR_BYTES = HDR_PITCH * HEIGHT
OPAQUE_BYTES = HDR_BYTES + DEPTH_PITCH * HEIGHT

# Fixed environment-mask exclusions from docs/research/README.md (half-open).
EXCLUDED_RECTS = (
    (0, 0, 160, 360),
    (0, 27, 360, 74),
    (960, 540, 1280, 720),
    (480, 260, 800, 720),
)

WRITER_NAMES = {
    1: "ObjectMaterial",
    2: "GrassMaterial",
    3: "GrassCardMaterial",
    4: "TerrainMaterial_fallback",
    5: "FarTreeMaterial",
    6: "CharacterMaterial",
    7: "SkyHazeMaterial",
    8: "WaterOrLavaMaterial",
    10: "DeferredFieldCompose",
}

OBJECT_FLAG_BITS = (
    (0, "leaf"),
    (1, "terrain_albedo_blend"),
    (2, "terrain_normal_blend"),
    (3, "dual_uv"),
    (4, "alpha_mask"),
    (5, "gloss_map"),
    (6, "material_cmb_gloss"),
    (7, "wind"),
    (8, "shared_preshading"),
)

OBJECT_EXTRA_BITS = (
    (0, "emissive"),
    (1, "leaf_translucent"),
)


def in_env_mask(x, y):
    for x0, y0, x1, y1 in EXCLUDED_RECTS:
        if x0 <= x < x1 and y0 <= y < y1:
            return False
    return True


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def decode_marker(r, g, b):
    if not (math.isfinite(r) and math.isfinite(g) and math.isfinite(b)):
        return "non_finite"
    ri = int(round(r))
    if abs(r - ri) > 1e-3 or ri not in WRITER_NAMES:
        return f"unmarked({r:.3f},{g:.3f},{b:.3f})"
    name = WRITER_NAMES[ri]
    if ri != 1:
        return name
    gi = int(round(g))
    bi = int(round(b))
    flags = [label for bit, label in OBJECT_FLAG_BITS if (gi & (1 << bit))]
    extra = [label for bit, label in OBJECT_EXTRA_BITS if (bi & (1 << bit))]
    all_tags = flags + extra
    return f"{name}[{','.join(all_tags) if all_tags else 'plain'}]"


def load_opaque(path):
    raw = Path(path).read_bytes()
    if len(raw) != OPAQUE_BYTES:
        raise ValueError(f"{path}: expected {OPAQUE_BYTES} bytes, got {len(raw)}")
    return raw[:HDR_BYTES], raw[HDR_BYTES:]


def load_rt0(path):
    raw = Path(path).read_bytes()
    need = RT0_PITCH * HEIGHT
    if len(raw) < need:
        raise ValueError(f"{path}: expected at least {need} bytes, got {len(raw)}")
    return raw[:need]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--marker-opaque", required=True)
    parser.add_argument("--stock-opaque", required=True)
    parser.add_argument("--gbuffer", required=True)
    parser.add_argument("--marker-gbuffer")
    parser.add_argument("--crop", default="864,384,960,480")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    crop = tuple(int(v.strip()) for v in args.crop.split(","))
    if len(crop) != 4:
        raise ValueError(f"Invalid --crop: {args.crop}")
    cx0, cy0, cx1, cy1 = crop

    m_hdr, m_d32 = load_opaque(args.marker_opaque)
    _, s_d32 = load_opaque(args.stock_opaque)
    rt0 = load_rt0(args.gbuffer)

    d32_exact = m_d32 == s_d32
    d32_mismatch = 0
    if not d32_exact:
        for y in range(HEIGHT):
            row_off = y * DEPTH_PITCH
            for x in range(WIDTH):
                off = row_off + x * 4
                if m_d32[off : off + 4] != s_d32[off : off + 4]:
                    d32_mismatch += 1

    rt0_exact = None
    if args.marker_gbuffer:
        m_rt0 = load_rt0(args.marker_gbuffer)
        rt0_exact = m_rt0 == rt0

    crop_counts = {"class0": Counter(), "class4": Counter(), "other_class": Counter()}
    env_counts = {"class0": Counter(), "class4": Counter(), "other_class": Counter()}

    for y in range(HEIGHT):
        hdr_row = y * HDR_PITCH
        rt0_row = y * RT0_PITCH
        in_cy = cy0 <= y < cy1
        for x in range(WIDTH):
            in_crop = in_cy and (cx0 <= x < cx1)
            in_env = in_env_mask(x, y)
            if not (in_crop or in_env):
                continue
            cls = rt0[rt0_row + x * 2]
            bucket = "class0" if cls == 0 else ("class4" if cls == 4 else "other_class")
            r, g, b, _ = struct.unpack_from("<4e", m_hdr, hdr_row + x * 8)
            tag = decode_marker(float(r), float(g), float(b))
            if in_crop:
                crop_counts[bucket][tag] += 1
            if in_env:
                env_counts[bucket][tag] += 1

    report = {
        "marker_opaque": args.marker_opaque,
        "stock_opaque": args.stock_opaque,
        "gbuffer": args.gbuffer,
        "d32_sha256_marker": sha256_bytes(m_d32),
        "d32_sha256_stock": sha256_bytes(s_d32),
        "d32_exact": d32_exact,
        "d32_mismatch_pixels": d32_mismatch,
        "rt0_exact": rt0_exact,
        "crop": list(crop),
        "crop_writers": {k: dict(v.most_common()) for k, v in crop_counts.items()},
        "env_writers": {k: dict(v.most_common()) for k, v in env_counts.items()},
    }
    Path(args.output).write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Wrote {args.output} (d32_exact={d32_exact}, d32_mismatch={d32_mismatch})")


if __name__ == "__main__":
    main()

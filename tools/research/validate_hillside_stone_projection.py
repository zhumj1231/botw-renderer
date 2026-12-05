"""Attribute the archived Hillside 85916 stone mask using native Post-VS data."""

import argparse
from collections import Counter
import json
import statistics
import struct
from zipfile import ZipFile


EVIDENCE = "evidence/hillside"
FRAME = 85916
WIDTH, HEIGHT = 1280, 720
CROP_X, CROP_Y, CROP_SIZE = 384, 480, 96
TOLERANCE_METRES = 0.001


def eye_depth(depth):
    return 25000 / (25000 - 24999 * depth)


def native_stone_depths(archive):
    def load_depth(kind):
        raw = archive.read(f"{EVIDENCE}/{FRAME}-{kind}-depth.bin")
        return struct.unpack(f"<{CROP_SIZE**2}f", raw)

    return {
        (CROP_X + i % CROP_SIZE + 0.5, CROP_Y + i // CROP_SIZE + 0.5): eye_depth(stock)
        for i, (stock, no_stone) in enumerate(zip(load_depth("stock"), load_depth("no-stone")))
        if eye_depth(no_stone) - eye_depth(stock) > TOLERANCE_METRES
    }


def project_draw(archive, directory, draw, y_sign):
    prefix = f"{directory}/e{draw['event']}"
    layout = draw["postvs"]
    raw_vertices = archive.read(f"{prefix}-vsout.bin")
    raw_indices = archive.read(f"{prefix}-vsindices.bin")
    if len(raw_vertices) != layout["vertices"] * layout["stride"]:
        raise ValueError(f"{prefix} vertex buffer size disagrees with metadata")
    if len(raw_indices) != layout["indices"] * layout["index_stride"]:
        raise ValueError(f"{prefix} index buffer size disagrees with metadata")
    positions = []
    for offset in range(0, len(raw_vertices), layout["stride"]):
        x, y, z, w = struct.unpack_from("<4f", raw_vertices, offset)
        point = ((1 + x / w) * WIDTH / 2, (1 + y_sign * y / w) * HEIGHT / 2, z / w) if w > 0 else None
        positions.append(point)
    index_format = {2: "H", 4: "I"}[layout["index_stride"]]
    for a, b, c in struct.iter_unpack(f"<3{index_format}", raw_indices):
        yield positions[a], positions[b], positions[c]


def collect_hits(archive, directory, draws, pixels, y_sign):
    hits = {point: [] for point in pixels}
    skipped_triangles = 0
    for draw in draws:
        for a, b, c in project_draw(archive, directory, draw, y_sign):
            if a is None or b is None or c is None:
                skipped_triangles += 1
                continue
            x_min, x_max = min(a[0], b[0], c[0]), max(a[0], b[0], c[0])
            y_min, y_max = min(a[1], b[1], c[1]), max(a[1], b[1], c[1])
            divisor = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
            if divisor == 0:
                continue
            if x_max < CROP_X or x_min > CROP_X + CROP_SIZE:
                continue
            if y_max < CROP_Y or y_min > CROP_Y + CROP_SIZE:
                continue
            for point in pixels:
                x, y = point
                if not (x_min <= x <= x_max and y_min <= y <= y_max):
                    continue
                u = ((b[1] - c[1]) * (x - c[0]) + (c[0] - b[0]) * (y - c[1])) / divisor
                v = ((c[1] - a[1]) * (x - c[0]) + (a[0] - c[0]) * (y - c[1])) / divisor
                t = 1 - u - v
                if min(u, v, t) < -1e-8:
                    continue
                depth = u * a[2] + v * b[2] + t * c[2]
                if 0 <= depth <= 1:
                    hits[point].append((depth, draw["event"], divisor > 0))
    return hits, skipped_triangles


def summarize(pixels, hits, winding):
    errors = []
    owners = Counter()
    for point, candidates in hits.items():
        relevant = [hit for hit in candidates if winding is None or hit[2] == winding]
        if not relevant:
            continue
        depth, event, _ = min(relevant)
        error = abs(eye_depth(depth) - pixels[point])
        errors.append(error)
        if error < TOLERANCE_METRES:
            owners[event] += 1
    return {
        "covered_pixels": len(errors),
        "matched_pixels": sum(owners.values()),
        "median_eye_error_metres": statistics.median(errors) if errors else None,
        "max_eye_error_metres": max(errors) if errors else None,
        "matched_owner_pixels": dict(sorted(owners.items())),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("handoff_zip", help="ZIP containing the native Hillside evidence")
    args = parser.parse_args()
    directory = f"{EVIDENCE}/stone-projected"
    with ZipFile(args.handoff_zip) as archive:
        metadata = json.loads(archive.read(f"{directory}/native-{FRAME}.json"))
        pixels = native_stone_depths(archive)
        report = {
            "frame": FRAME,
            "native_stone_pixels": len(pixels),
            "native_draws": len(metadata["draws"]),
            "tolerance_metres": TOLERANCE_METRES,
            "projection_controls": {},
        }
        for y_sign in (-1, 1):
            hits, skipped = collect_hits(archive, directory, metadata["draws"], pixels, y_sign)
            report["projection_controls"][y_sign] = {
                "triangles_with_nonpositive_w_skipped": skipped,
                "both_windings": summarize(pixels, hits, None),
                "negative_determinant": summarize(pixels, hits, False),
                "positive_determinant": summarize(pixels, hits, True),
            }
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

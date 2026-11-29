"""Compare native and viewer normal readbacks on corresponding projected triangles.

The input manifest names raw depth/normal attachments and ordered triangles.
Each triangle vertex is four little-endian floats (screen X/Y, NDC Z, clip W).
Each attachment is tightly packed in row order. Requires NumPy.
"""
import argparse
import json
from pathlib import Path

import numpy as np


def raster(triangles, width, height, reverse, winding):
    depth = np.full((height, width), -1.0 if reverse else 2.0)
    primitive = np.full(depth.shape, -1, dtype=np.int32)
    interior = np.zeros(depth.shape)
    for index, triangle in enumerate(triangles):
        if not np.isfinite(triangle).all() or (triangle[:, 3] <= 0).any():
            continue
        points = triangle[:, :2]
        a, b, c = points
        wx, wy = b - a
        vx, vy = c - a
        determinant = wx * vy - wy * vx
        if determinant * winding <= 1e-10:
            continue
        x0, y0 = np.maximum(np.floor(points.min(axis=0)).astype(int), [0, 0])
        x1, y1 = np.minimum(np.ceil(points.max(axis=0)).astype(int), [width, height])
        if x0 >= x1 or y0 >= y1:
            continue

        yy, xx = np.ogrid[y0:y1, x0:x1]
        x, y = xx + 0.5 - a[0], yy + 0.5 - a[1]
        b1 = (x * vy - y * vx) / determinant
        b2 = (wx * y - wy * x) / determinant
        b0 = 1 - b1 - b2
        margin = np.minimum(np.minimum(b0, b1), b2)
        ndc_z = b0 * triangle[0, 2] + b1 * triangle[1, 2] + b2 * triangle[2, 2]
        rect = np.s_[y0:y1, x0:x1]
        current = depth[rect]
        closer = ndc_z > current if reverse else ndc_z < current
        replace = (margin >= 0) & closer
        current[replace] = ndc_z[replace]
        primitive[rect][replace] = index
        interior[rect][replace] = margin[replace]
    return depth, primitive, interior


def decode(values, bits):
    mask = (1 << bits) - 1
    return np.stack(
        [((values >> (channel * bits)) & mask) for channel in range(3)], axis=-1
    ) * (2.0 / mask) - 1.0


def error_percentiles(angles):
    if not angles.size:
        return {}
    return dict(zip(("p50", "p90", "p99"), np.quantile(angles, [0.5, 0.9, 0.99])))


def compare(manifest):
    config = json.loads(manifest.read_text(encoding="utf-8"))
    width, height = config["size"]
    epsilon = config["ndc_epsilon"]
    native, viewer = config["native"], config["viewer"]

    def read(filename, dtype, shape):
        return np.fromfile(manifest.parent / filename, dtype=dtype).reshape(shape)

    def triangles(side):
        return read(side["triangles"], "<f4", (-1, 3, 4)).astype(np.float64)

    def attachment(side, key, dtype):
        return read(side[key], dtype, (height, width))

    a, b = triangles(native), triangles(viewer)
    if a.shape != b.shape:
        raise ValueError("Triangle streams must have corresponding primitive IDs")
    seed = config["front_face_primitive"]
    xy = a[seed, :, :2]
    v, w = xy[1:] - xy[0]
    winding = np.sign(v[0] * w[1] - v[1] * w[0])
    if winding == 0:
        raise ValueError("Front-face reference primitive is degenerate")

    az, aid, am = raster(a, width, height, False, winding)
    bz, bid, bm = raster(b, width, height, True, winding)
    interior_min = config["min_barycentric"]
    region = (aid >= 0) & (aid == bid) & (am > interior_min) & (bm > interior_min)
    na = attachment(native, "normal_after", "<u4")
    nb = attachment(viewer, "normal_after", "<u4")
    za0 = attachment(native, "depth_before", "<f4")
    za1 = attachment(native, "depth_after", "<f4")
    zb0 = attachment(viewer, "depth_before", "<f4")
    zb1 = attachment(viewer, "depth_after", "<f4")

    visible_a = region & (np.abs(az - za1) < epsilon) & (za0 != za1)
    visible_a &= np.abs(az - attachment(native, "depth_end", "<f4")) < epsilon
    visible_a &= na == attachment(native, "normal_end", "<u4")
    visible_b = region & (np.abs(bz - zb1) < epsilon) & (zb0 != zb1)
    common = visible_a & visible_b

    angles = np.empty(0)
    if common.any():
        n = decode(na[common], native["normal_bits"])
        v = decode(nb[common], viewer["normal_bits"])
        basis = np.asarray(config["viewer_normal_to_native"])
        v = v @ basis.T
        cosine = (n * v).sum(axis=-1) / np.linalg.norm(n, axis=-1) / np.linalg.norm(v, axis=-1)
        angles = np.degrees(np.arccos(np.clip(cosine, -1, 1)))

    return {
        "projected_common": int(region.sum()),
        "native_write_persists": int(visible_a.sum()),
        "viewer_matching_depth_writes": int(visible_b.sum()),
        "common_writes": int(common.sum()),
        "normal_angle_error_degrees": error_percentiles(angles),
    }, common, angles


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--against", type=Path, help="Same-camera control manifest")
    args = parser.parse_args()
    report, mask, angles = compare(args.manifest)
    if args.against:
        control, control_mask, control_angles = compare(args.against)
        report["control"] = control
        report["paired"] = {
            "common_writes": int((mask & control_mask).sum()),
            "variant_angle_error_degrees": error_percentiles(angles[control_mask[mask]]),
            "control_angle_error_degrees": error_percentiles(control_angles[mask[control_mask]]),
        }
    print(json.dumps(report, indent=2))

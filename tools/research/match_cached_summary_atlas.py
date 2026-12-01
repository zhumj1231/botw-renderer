"""Test which captured height atlas region explains a cached DrawCross patch."""

import argparse
import json
import math
from pathlib import Path

import numpy as np


SUMMARY_SIDE = 160
TRAIN_SIZE = 24
TEST_SIZE = 64
ATLAS_UV_SCALE = 1023 / 1024


def sample_repeat(image, x, y):
    height, width = image.shape
    ix, iy = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = x - ix, y - iy
    x0, x1 = ix % width, (ix + 1) % width
    y0, y1 = iy % height, (iy + 1) % height
    top = image[np.ix_(y0, x0)] * (1 - fx) + image[np.ix_(y0, x1)] * fx
    bottom = image[np.ix_(y1, x0)] * (1 - fx) + image[np.ix_(y1, x1)] * fx
    return top * (1 - fy[:, None]) + bottom * fy[:, None]


def best_offsets(image, reference, span):
    side = image.shape[0]
    grid_size = round(span)
    metres = np.arange(grid_size) * side / grid_size
    meter_grid = sample_repeat(image, metres, metres)
    padded = np.zeros_like(meter_grid)
    mask = np.zeros_like(meter_grid)
    padded[:TRAIN_SIZE, :TRAIN_SIZE] = reference
    mask[:TRAIN_SIZE, :TRAIN_SIZE] = 1

    def correlate(a, b):
        return np.fft.ifft2(np.fft.fft2(a) * np.fft.fft2(b).conj()).real

    coarse = correlate(meter_grid**2, mask) - 2 * correlate(meter_grid, padded)
    first = np.argpartition(coarse.ravel(), 4)[:4]
    step = side / span * ATLAS_UV_SCALE
    positions = np.arange(TRAIN_SIZE) * step
    best = (float("inf"), None, None)
    for offset in first:
        y, x = np.unravel_index(offset, coarse.shape)
        candidate = (float("inf"), metres[x], metres[y])
        for shifts in (np.arange(-2, 2.01, 0.5), np.arange(-0.5, 0.51, 0.125)):
            _, cx, cy = candidate
            for dx in shifts:
                for dy in shifts:
                    ox, oy = cx + dx, cy + dy
                    diff = sample_repeat(image, ox + positions, oy + positions) - reference
                    error = np.sqrt(np.square(diff).mean())
                    if error < candidate[0]:
                        candidate = (float(error), float(ox), float(oy))
        best = min(best, candidate)
    return best


def evaluate(atlas, train, holdout, holdout_mask, extra_band, span):
    codes = np.fromfile(atlas, "<u2")
    side = math.isqrt(codes.size)
    if side not in (256, 512) or side * side != codes.size:
        raise ValueError(f"{atlas} is not a 256 or 512 square R16 mip")
    image = codes.reshape(side, side).astype(float)
    error, x, y = best_offsets(image, train, span)
    delta = (np.arange(TEST_SIZE) - (TEST_SIZE - TRAIN_SIZE) // 2)
    step = side / span * ATLAS_UV_SCALE
    delta = delta * step
    predicted = sample_repeat(image, x + delta, y + delta)
    residual = np.abs(predicted - holdout)[holdout_mask]
    band, band_x, band_z = extra_band
    band_residual = np.abs(sample_repeat(image, x + band_x * step, y + band_z * step) - band)
    return {"atlas": atlas.name, "span_m": span, "address_texels": [x, y],
            "training_rms_codes": error, "holdout_texels": int(residual.size),
            "holdout_mae_codes": float(residual.mean()),
            "extra_holdout_texels": int(band_residual.size),
            "extra_holdout_mae_codes": float(band_residual.mean())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("summary", type=Path, help="160×160 RGBA16 summary export")
    parser.add_argument("atlases", nargs="+", type=Path)
    parser.add_argument("--train-origin", type=float, nargs=2, required=True, metavar=("X", "Z"),
                        help="world X/Z of the first training texel center")
    args = parser.parse_args()
    if any((origin - 0.5) % 1 for origin in args.train_origin):
        parser.error("the training origin must lie on the half-metre texel-center lattice")
    height = np.fromfile(args.summary, "<u2").reshape(SUMMARY_SIDE, SUMMARY_SIDE, 4)[:, :, 2]
    margin = (TEST_SIZE - TRAIN_SIZE) // 2
    delta = np.arange(TEST_SIZE) - margin
    # The tested summary phase puts each world texel at (world + 80) modulo 160.
    origin_x, origin_z = [math.floor(axis) + SUMMARY_SIDE // 2 for axis in args.train_origin]
    x, z = (origin_x + delta) % SUMMARY_SIDE, (origin_z + delta) % SUMMARY_SIDE
    test = height[np.ix_(z, x)].astype(float)
    train = test[margin:margin + TRAIN_SIZE, margin:margin + TRAIN_SIZE]
    mask = np.ones_like(test, dtype=bool)
    mask[margin:margin + TRAIN_SIZE, margin:margin + TRAIN_SIZE] = False
    # This strip is disjoint from the fitted patch and the original 64 m window.
    band_x, band_z = np.arange(-margin - 8, -margin), np.arange(-12, 36)
    band = height[np.ix_((origin_z + band_z) % SUMMARY_SIDE, (origin_x + band_x) % SUMMARY_SIDE)]
    results = [evaluate(atlas, train, test, mask, (band, band_x, band_z), span)
               for atlas in args.atlases for span in (62.5, 125, 250, 500)]
    results.sort(key=lambda result: result["training_rms_codes"])
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()

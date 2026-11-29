"""Compare two separable filters on local Wii U sky-cover readbacks."""

import argparse

import numpy as np


def read_depth(path, side):
    depth = np.fromfile(path, dtype="<u2")
    if depth.size != side * side:
        raise ValueError(f"{path} must hold {side} by {side} R16_UNORM texels")
    return depth.reshape(side, side).astype(np.float64)


def blur(image, kernel):
    radius = len(kernel) // 2
    for axis in (1, 0):
        padded = np.apply_along_axis(
            lambda row: np.pad(row, (radius, radius), mode="edge"), axis, image
        )
        image = np.apply_along_axis(
            lambda row: np.convolve(row, kernel, mode="valid"), axis, padded
        )
    return image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("full_r16")
    parser.add_argument("quarter_r16")
    args = parser.parse_args()
    full = read_depth(args.full_r16, 192)
    quarter = read_depth(args.quarter_r16, 96)
    reduced = full.reshape(96, 2, 96, 2).mean(axis=(1, 3))
    binomial = np.array([1, 4, 6, 4, 1]) / 16
    gaussian = np.exp(-0.5 * (np.arange(-4, 5) / 1.75) ** 2)
    gaussian /= gaussian.sum()
    for name, kernel in (("binomial5", binomial), ("gaussian9", gaussian)):
        diff = np.abs(blur(reduced, kernel) - quarter)
        interior = diff[10:-10, 10:-10]
        print(f"{name}: R16 MAE {diff.mean():.4f}, interior {interior.mean():.4f}, max {diff.max():.4f}")


if __name__ == "__main__":
    main()

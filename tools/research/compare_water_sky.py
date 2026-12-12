"""Compare tightly packed, little-endian RenderDoc texture exports (NumPy)."""

import argparse
from pathlib import Path

import numpy as np


def unpack(raw):
    """R11G11B10_FLOAT uses the binary16 exponent with fewer mantissa bits."""
    def channel(shift, bits):
        value = (raw >> shift) & ((1 << (5 + bits)) - 1)
        return (value << (10 - bits)).astype("<u2").view("<f2")

    return np.stack([channel(0, 6), channel(11, 6), channel(22, 5)], -1).astype(float)


def rgba(path, shape):
    return np.fromfile(path, "<f2").reshape(*shape, 4)[..., :3].astype(float)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lut", nargs=2, type=Path, metavar=("NATIVE256", "LOOK512x705"))
    parser.add_argument("--cube", nargs=3, action="append", metavar=("SIZE", "R11G11B10", "RGBA16F"))
    args = parser.parse_args()
    if not (args.lut or args.cube):
        parser.error("provide --lut or --cube")
    if args.lut:
        a = rgba(args.lut[0], (256, 256))[128:]
        b = rgba(args.lut[1], (705, 512))[65 + 128:65 + 256, :256]
        error = abs(a - b)
        ratio = error.sum() / a.sum() if a.sum() else float("nan")
        print(f"upper LUT MAE {error.mean():.7f} relative {ratio:.4%}")
    for size, native, viewer in args.cube or []:
        n = int(size)
        if n < 2 or n % 2:
            parser.error("expected an even face size")
        ref = unpack(np.fromfile(native, "<u4").reshape(6, n, n))
        test = rgba(viewer, (6, n, n))
        for i, axis in enumerate(("+X", "-X", "+Y", "-Y", "-Z", "+Z")):
            a, b = ref[i, :n // 2], test[i, :n // 2]
            print(n, axis, a.mean((0, 1)).round(3), b.mean((0, 1)).round(3),
                  f"MAE {abs(a - b).mean():.5f}")


if __name__ == "__main__":
    main()

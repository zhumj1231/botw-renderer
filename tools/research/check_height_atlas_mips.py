"""Check adjacent R16 height atlas mips against an integer 2×2 box filter."""

import argparse
import json
import math
from pathlib import Path

import numpy as np


def check(base_path, reduced_path):
    base = np.fromfile(base_path, "<u2").astype(np.uint32)
    reduced = np.fromfile(reduced_path, "<u2").astype(np.int32)
    size = math.isqrt(reduced.size)
    if not size or size * size != reduced.size or base.size != 4 * reduced.size:
        raise ValueError(f"incompatible square R16 mip sizes: {base_path}, {reduced_path}")
    expected = (base.reshape(size, 2, size, 2).sum(axis=(1, 3)) + 2) // 4
    residual = expected.astype(np.int32).ravel() - reduced
    return {"source": base_path.name, "output": reduced_path.name,
            "texels": int(reduced.size), "equal": int(np.count_nonzero(residual == 0)),
            "max_error_codes": int(np.abs(residual).max())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--prefix", default="atlas", help="filename prefix before -L<number>-M<number>.bin")
    args = parser.parse_args()
    reports = []
    for path in sorted(args.directory.glob(args.prefix + "-L*-M*.bin")):
        layer, mip = path.stem.rsplit("-M", 1)
        reduced = path.with_name(f"{layer}-M{int(mip) + 1}.bin")
        if reduced.is_file():
            reports.append(check(path, reduced))
    if not reports:
        parser.error("no adjacent R16 mips found")
    print(json.dumps({"pairs": reports,
                      "texels": sum(pair["texels"] for pair in reports),
                      "equal": sum(pair["equal"] for pair in reports)}, indent=2))
    return int(any(pair["max_error_codes"] for pair in reports))


if __name__ == "__main__":
    raise SystemExit(main())

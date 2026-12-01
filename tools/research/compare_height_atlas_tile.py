"""Compare raw R16 atlas texels against one game HGHT tile on a world lattice.

Derive the atlas anchor and UV slope from a terrain draw's vertex uniforms.
The reference tile supplies raw little-endian uint16 samples, without a header.
The fitted model is local to the training square. Keep it fixed outside it.
"""

import argparse
import json
import math
from pathlib import Path

import numpy as np


def read_square(path):
    codes = np.fromfile(path, dtype="<u2")
    side = math.isqrt(len(codes))
    if side == 0 or side * side != len(codes):
        raise ValueError(f"Expected a square little-endian R16 image: {path}")
    return codes.reshape(side, side).astype(float)


def bilinear(tile, texels):
    texels = np.clip(texels, 0, tile.shape[0] - 1)
    origin = np.floor(texels).astype(int)
    x, z = origin.T
    s, t = (texels - origin).T
    x1, z1 = np.minimum(origin + 1, tile.shape[0] - 1).T
    top = tile[z, x] * (1 - s) + tile[z, x1] * s
    bottom = tile[z1, x] * (1 - s) + tile[z1, x1] * s
    return top * (1 - t) + bottom * t


def scores(error):
    return {
        "texels": len(error),
        "mae_codes": float(np.mean(abs(error))),
        "median_signed_codes": float(np.median(error)),
        "p90_abs_codes": float(np.quantile(abs(error), 0.9)),
    }


def compare(args):
    atlas = read_square(args.atlas)
    tile = read_square(args.hght)
    if tile.shape != (256, 256):
        raise ValueError("The source is expected to have 256² HGHT samples")
    anchor = np.array(args.anchor_world)
    anchor_uv = np.array(args.anchor_uv)
    gradient = np.array(args.uv_gradient)
    side = atlas.shape[0]
    half_extent = np.ceil(args.radius * side * gradient).astype(int)
    center = np.floor(anchor_uv * side).astype(int)
    x, z = [np.arange(c - h, c + h + 1, args.stride) for c, h in zip(center, half_extent)]
    texels = np.stack(np.meshgrid(x, z), axis=-1).reshape(-1, 2)
    world = anchor + ((texels + 0.5) / side - anchor_uv) / gradient
    radius = abs(world - anchor).max(axis=1)
    tile_uv = (world - args.tile_origin) / args.tile_span
    valid = ((0 <= tile_uv) & (tile_uv < 1)).all(axis=1) & (radius < args.radius)
    tile_uv = tile_uv[valid]
    radius = radius[valid]
    x, z = texels[valid].T
    target = atlas[z % side, x % side]
    train = radius < args.train_radius
    if not train.any() or train.all():
        raise ValueError("Training and holdout need valid texels inside the same source tile")

    # Fit only the origin of a 255-interval sampler. The other models have
    # fixed origins, so they can be evaluated unchanged in another scene.
    interval = np.arange(-1.0, 1.01, 0.125)
    train_texels = tile_uv[train] * 255
    phase = min(
        (float(np.mean(abs(target[train] - bilinear(tile, train_texels + (dx, dz))))), dx, dz)
        for dx in interval for dz in interval
    )[1:]
    models = {
        "edge": (255, (0, 0)),
        "centered": (256, (-0.5, -0.5)),
        "fitted": (255, phase),
    }
    if args.frozen_phase is not None:
        models["frozen"] = (255, args.frozen_phase)
    splits = {
        "train": train,
        "near_holdout": (~train) & (radius < 2 * args.train_radius + 2),
        "mid_holdout": (radius >= 2 * args.train_radius + 2) & (radius < 27),
        "far_holdout": radius >= 27,
    }
    output = {}
    for name, (scale, offset) in models.items():
        error = target - bilinear(tile, tile_uv * scale + offset)
        output[name] = {"scale": scale, "offset_source_texels": offset,
                        "regions": {key: scores(error[mask]) for key, mask in splits.items() if mask.any()}}
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("atlas", type=Path)
    parser.add_argument("hght", type=Path)
    parser.add_argument("--anchor-world", required=True, type=float, nargs=2)
    parser.add_argument("--anchor-uv", required=True, type=float, nargs=2)
    parser.add_argument("--uv-gradient", required=True, type=float, nargs=2)
    parser.add_argument("--tile-origin", required=True, type=float, nargs=2)
    parser.add_argument("--tile-span", required=True, type=float)
    parser.add_argument("--radius", type=float, default=50)
    parser.add_argument("--train-radius", type=float, default=5)
    parser.add_argument("--stride", type=int, default=3)
    parser.add_argument("--frozen-phase", type=float, nargs=2, metavar=("DX", "DZ"),
                        help="Also test a 255-interval phase fitted to a different scene")
    args = parser.parse_args()
    if not (0 < args.train_radius < args.radius and args.stride > 0
            and args.tile_span > 0 and min(args.uv_gradient) > 0):
        parser.error("expected positive spans, stride and UV gradients with a smaller training radius")
    print(json.dumps(compare(args), indent=2))

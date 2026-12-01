"""Test 2× clipmap parent resampling on two raw little-endian R16 layers."""

import argparse
import json
from pathlib import Path

import numpy as np

from compare_height_atlas_tile import read_square


def parent_mapping(window_world_min, child_span, window_uv, side):
    """Convert the observed render window to a parent offset and child seams."""
    first_tile = np.floor((np.array(window_world_min) + 8000.0) / child_span).astype(int)
    offset = ((first_tile + 1) % 2) * (side // 2)
    seams = np.floor(np.array(window_uv) * side).astype(int) % side
    return tuple(offset.tolist()), tuple(seams.tolist())


def advance_window_from_seed(window_world_min, window_uv, child_span, focus_xz):
    """Predict the layer-7 window in the recorded Wii U movement control."""
    origin = np.array(window_world_min)
    # The 125 m window has 63 intervals on the observed update lattice.
    step_metres = child_span / 63.0
    steps = np.rint((np.array(focus_xz) - (origin + child_span / 2)) / step_metres)
    return origin + steps * step_metres, np.array(window_uv) + steps / 63.0


def window_from_eye(focus_xz, child_span, side):
    """Predict the window on the shared MainField lattice from eye XZ."""
    step_metres = child_span / 63.0
    # The near 125 m window places its origin a quarter-step off the grid.
    # The same absolute displacement appears in the 250 and 500 m windows.
    field_origin = -8000.0 - 125.0 / (4 * 63)
    index = np.rint((np.array(focus_xz) - child_span / 2 - field_origin) / step_metres)
    origin = field_origin + index * step_metres
    uv = (origin + 8000.0) / child_span + 0.5 / side
    return origin, uv


def upsample_parent(parent, offset, wrap_at=None):
    """Sample at half output UV, shifted by an integer parent-texel offset."""
    side = parent.shape[0]
    parent = parent.astype(np.int32)
    coord = np.arange(side)
    x, z = (coord - 1) // 2 + offset[0], (coord - 1) // 2 + offset[1]
    if wrap_at is not None:
        x += (coord >= wrap_at[0]) * (side // 2)
        z += (coord >= wrap_at[1]) * (side // 2)
    fraction = 3 - 2 * (coord % 2)
    x0, x1 = x % side, (x + 1) % side
    z0, z1 = z % side, (z + 1) % side
    top = parent[np.ix_(z0, x0)] * (4 - fraction) + parent[np.ix_(z0, x1)] * fraction
    bottom = parent[np.ix_(z1, x0)] * (4 - fraction) + parent[np.ix_(z1, x1)] * fraction
    total = top * (4 - fraction[:, None]) + bottom * fraction[:, None]
    return ((total + 8) // 16).astype(np.uint16)


def compare(child, predicted):
    delta = np.abs(child.astype(np.int32) - predicted.astype(np.int32))
    return {
        "texels": int(delta.size),
        "exact": int(np.count_nonzero(delta == 0)),
        "within_one_code": int(np.count_nonzero(delta <= 1)),
        "mae_codes": float(delta.mean()),
        "max_codes": int(delta.max()),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parent", type=Path)
    parser.add_argument("child", type=Path)
    address = parser.add_mutually_exclusive_group(required=True)
    address.add_argument("--source-offset", type=int, nargs=2, metavar=("X", "Z"),
                        help="Parent texel offset at the child's top-left corner")
    address.add_argument("--window-uv", type=float, nargs=2, metavar=("U", "V"),
                         help="Full child window's UV offset from terrain draw uniforms")
    address.add_argument("--infer-from-eye", type=float, nargs=2, metavar=("X", "Z"),
                         help="Predict the child window on the MainField lattice")
    parser.add_argument("--window-origin", type=float, nargs=2, metavar=("X", "Z"))
    parser.add_argument("--child-span", type=float)
    parser.add_argument("--predict-for-eye", type=float, nargs=2, metavar=("X", "Z"),
                        help="Advance a seed L7 window to the new eye XZ before comparing")
    parser.add_argument("--wrap-at", type=int, nargs=2, metavar=("X", "Z"),
                        help="Child seam coordinates where each parent axis advances half a layer")
    parser.add_argument("--region", type=int, nargs=4, metavar=("X0", "Z0", "X1", "Z1"))
    args = parser.parse_args()
    parent, child = read_square(args.parent), read_square(args.child)
    if child.shape != parent.shape:
        parser.error("parent and child atlas layers must use the same dimensions")
    side = len(child)
    offset, wrap_at = args.source_offset, args.wrap_at
    predicted_window = None
    if args.window_uv is not None:
        if (wrap_at is not None or args.window_origin is None or args.child_span is None
                or args.child_span <= 0 or not np.isfinite(
                    [args.child_span, *args.window_origin, *args.window_uv]).all()):
            parser.error("--window-uv requires a finite --window-origin and positive --child-span")
        origin, uv = args.window_origin, args.window_uv
        if args.predict_for_eye is not None:
            if side != 1024 or args.child_span != 125 or not np.isfinite(args.predict_for_eye).all():
                parser.error("eye prediction requires a 1024² L7 atlas, span 125 m and a finite eye")
            origin, uv = advance_window_from_seed(origin, uv, args.child_span, args.predict_for_eye)
            predicted_window = {"origin_xz": origin.tolist(), "uv": uv.tolist()}
        offset, wrap_at = parent_mapping(origin, args.child_span, uv, side)
    elif args.infer_from_eye is not None:
        if (wrap_at is not None or args.window_origin is not None or args.predict_for_eye is not None
                or side != 1024 or args.child_span not in (125, 250, 500)
                or not np.isfinite(args.infer_from_eye).all()):
            parser.error("eye inference requires a 1024² atlas, span 125, 250 or 500 m and a finite eye")
        origin, uv = window_from_eye(args.infer_from_eye, args.child_span, side)
        predicted_window = {"origin_xz": origin.tolist(), "uv": uv.tolist()}
        offset, wrap_at = parent_mapping(origin, args.child_span, uv, side)
    elif args.window_origin is not None or args.child_span is not None or args.predict_for_eye is not None:
        parser.error("--window-origin, --child-span and --predict-for-eye require --window-uv")
    if wrap_at is not None and (side % 2 or not all(0 <= pos <= side for pos in wrap_at)):
        parser.error("wrapping requires an even atlas side and interior or edge seam coordinates")
    prediction = upsample_parent(parent, offset, wrap_at)
    report = {"source_offset_texels": offset, "full": compare(child, prediction)}
    if wrap_at is not None:
        report["wrap_at_child_texels"] = wrap_at
    if predicted_window is not None:
        report["predicted_window"] = predicted_window
    if args.region is not None:
        x0, z0, x1, z1 = args.region
        if not (0 <= x0 < x1 <= side and 0 <= z0 < z1 <= side):
            parser.error("region must be a nonempty rectangle in child texels")
        region = np.s_[z0:z1, x0:x1]
        report["region"] = {"xz_bounds": args.region, **compare(child[region], prediction[region])}
    print(json.dumps(report, indent=2))

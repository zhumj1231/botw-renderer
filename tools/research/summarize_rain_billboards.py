"""Summarize packed rain billboard VS output saved by capture_rain_billboards.py."""

import argparse
import json
from pathlib import Path

import numpy as np


def summarize(vertices, draw, viewer):
    x, y, z, w = vertices[:, :, :4].transpose(2, 0, 1)
    alpha = vertices[:, :, 24 if viewer else 12].max(axis=1)
    x0, y0, width, height = draw["viewport"]

    def bounds(channel, size, offset):
        ndc = np.divide(channel, w, where=w != 0, out=np.zeros_like(channel))
        pixel = offset + (ndc + 1.0) * size * 0.5
        return pixel.min(axis=1), pixel.max(axis=1)

    left, right = bounds(x, width, x0)
    top, bottom = bounds(y, height, y0)
    # Screen bounds only. No texture alpha or scene depth has been applied.
    screen = ((alpha > 1e-6) & (w.min(axis=1) > 0)
              & (z.max(axis=1) >= 0) & np.any(z <= w, axis=1)
              & (left < 1280) & (right > 0) & (top < 720) & (bottom > 0))
    band = np.clip(((top[screen] + bottom[screen]) / 240).astype(int), 0, 5)

    def quantiles(values):
        return np.quantile(values, [0.1, 0.5, 0.9]).round(4).tolist() if values.size else []

    return {
        "nonzero_vertex_alpha": int((alpha > 1e-6).sum()),
        "onscreen": int(screen.sum()),
        "centre_rows_120px": np.bincount(band, minlength=6).tolist(),
        "clip_w_p10_p50_p90": quantiles(w[screen].mean(axis=1)),
        "clip_w_max": float(w[screen].max()) if screen.any() else None,
        "vertex_alpha_p10_p50_p90": quantiles(alpha[screen]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--viewer", action="store_true")
    args = parser.parse_args()
    draws = json.loads(args.report.read_text(encoding="utf-8"))["draws"]
    report = []
    for draw in draws:
        stride = draw["stride"] // 4
        assert stride == (40 if args.viewer else 32), draw["signature"]
        names = [s[0] for s in draw["signature"]]
        assert names[6 if args.viewer else 3] == ("_output4" if args.viewer else "passParameterSem4")
        source = args.report.parent / draw["file"]
        vertices = np.fromfile(source, dtype="<f4").reshape(-1, 4, stride)
        for copy, group in enumerate(np.split(vertices, 3) if args.viewer else [vertices]):
            row = {"event": draw["event"], "copy": copy,
                   **summarize(group, draw, args.viewer)}
            if not args.viewer:
                x, y, z, w = group[:, :, :4].transpose(2, 0, 1)
                expired = np.all((x == 0) & (y == 0) & (w == 0) & (z > 0), axis=1)
                row["lifetime_rejected"] = np.flatnonzero(expired).tolist()
            report.append(row)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

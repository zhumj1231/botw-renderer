"""Measure a generated spherical diffuse-area-light LUT against a local capture."""

import argparse
import json
from pathlib import Path

import numpy as np


def integrate_spherical_cap(radius_over_distance, normal_cosine, order):
    nodes, weights = np.polynomial.legendre.leggauss(order)
    polar_cosine_min = np.sqrt(1.0 - radius_over_distance ** 2)[..., None]
    polar_cosine = polar_cosine_min + (1.0 - polar_cosine_min) * (nodes + 1.0) / 2.0
    axial = normal_cosine[..., None] * polar_cosine
    radial = np.sqrt(1.0 - normal_cosine ** 2)[..., None] * np.sqrt(1.0 - polar_cosine ** 2)
    boundary = np.divide(-axial, radial, where=radial > 1e-12, out=np.sign(-axial))
    azimuth = np.arccos(np.clip(boundary, -1.0, 1.0))
    return ((axial * azimuth + radial * np.sin(azimuth)) @ weights) * (
        (1.0 - polar_cosine_min[..., 0]) / np.pi
    )


def evaluate(fixture_path, report_path):
    reference = np.fromfile(fixture_path, dtype="<f2").reshape(64, 64).astype(np.float64)
    columns, rows = np.meshgrid(np.arange(64.0), np.arange(64.0))
    cosine = 2.0 * rows / 63.0 - 1.0
    radius_over_distance = 10.0 / (columns + 10.0)
    # Fit only the axial samples in the far half. Keep the other rows as holdouts.
    axial = radius_over_distance[-1, 32:] ** 2
    gain = float(axial @ reference[-1, 32:] / (axial @ axial))
    predicted = gain * integrate_spherical_cap(radius_over_distance, cosine, 256)
    fp16 = predicted.astype("<f2")
    q_min = 0.001
    radius = 0.01
    u_min = 0.15625 / (radius / np.sqrt(q_min)) - 0.1640625
    first_reachable_column = int(np.floor(u_min * 64.0 - 0.5))
    error = fp16.astype(np.float64) - reference
    regions = {
        "all": np.ones((64, 64), dtype=bool),
        "reachable": columns >= first_reachable_column,
        "reachable_holdout": (columns >= first_reachable_column) & (rows != 63),
    }
    report = {
        "fit_gain": gain,
        "first_reachable_column": first_reachable_column,
        "regions": {},
    }
    for key, mask in regions.items():
        values = error[mask]
        report["regions"][key] = {
            "texels": int(mask.sum()),
            "mae": float(np.mean(np.abs(values))),
            "peak": float(np.max(np.abs(values))),
            "bit_equal": int(np.count_nonzero(values == 0.0)),
        }
    fp16.tofile(report_path.with_suffix(".r16f"))
    report_path.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    evaluate(args.reference, args.report)

"""Compare registered Wii U presented images with independent renderer screenshots."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


FRAMES = (4188, 12902, 78333, 85916, 133790, 142924)
PREVIEW_WIDTH, PREVIEW_HEIGHT = 384, 216
LABEL_HEIGHT = 22


def read_rgb(path):
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB"), dtype=np.int16)


def scene_pixels(height, width):
    valid = np.ones((height, width), dtype=bool)
    valid[:360, :160] = False
    # The second column of cells still contains the two rows of hearts.
    valid[27:74, :360] = False
    valid[540:, 960:] = False
    return valid


def largest_cells(delta, valid):
    height, width, _ = delta.shape
    rows = []
    for y in range(0, height, 90):
        for x in range(0, width, 160):
            bounds = np.s_[y:y + 90, x:x + 160]
            pixels = valid[bounds]
            if not pixels.any():
                continue
            cell = delta[bounds][pixels]
            rows.append({
                "origin_xy": [x, y],
                "scene_pixels": int(pixels.sum()),
                "mae_rgb8": float(np.abs(cell).mean()),
                "signed_rgb8": cell.mean(axis=0).tolist(),
            })
    return sorted(rows, key=lambda row: row["mae_rgb8"], reverse=True)[:6]


def compare(native_dir, viewer_dir, candidate_prefix):
    panel = Image.new("RGB", (PREVIEW_WIDTH * 3, (PREVIEW_HEIGHT + LABEL_HEIGHT) * len(FRAMES)),
                      (23, 26, 29))
    labels = ImageDraw.Draw(panel)
    report = {}
    for row, frame in enumerate(FRAMES):
        matches = sorted(native_dir.rglob(f"*frame{frame}.presented.png"))
        if len(matches) != 1:
            raise ValueError(f"Expected one original frame {frame}, found {len(matches)}")
        reference = read_rgb(matches[0])
        candidate = read_rgb(viewer_dir / f"{candidate_prefix}-{frame}.png")
        if reference.shape != (720, 1280, 3) or candidate.shape != reference.shape:
            raise ValueError(f"Unexpected reference or candidate shape for frame {frame}")
        delta = candidate - reference
        error = np.abs(delta).mean(axis=2)
        valid = scene_pixels(*error.shape)
        heat = np.stack((4 * error, 2 * error, np.zeros_like(error)), axis=2)
        report[frame] = {
            "mae_rgb8": float(error.mean()),
            "p90_rgb8": float(np.percentile(error, 90)),
            "hud_excluded_mae_rgb8": float(error[valid].mean()),
            "largest_cells": largest_cells(delta, valid),
        }
        y = row * (PREVIEW_HEIGHT + LABEL_HEIGHT)
        for col, (title, array) in enumerate((
            ("Wii U", reference), ("Independent viewer", candidate), ("Absolute RGB8 error", heat),
        )):
            x = col * PREVIEW_WIDTH
            labels.text((x + 5, y + 3), f"{frame}   {title}", fill=(235, 238, 242))
            thumbnail = Image.fromarray(np.clip(array, 0, 255).astype(np.uint8)).resize(
                (PREVIEW_WIDTH, PREVIEW_HEIGHT), Image.Resampling.BOX)
            panel.paste(thumbnail, (x, y + LABEL_HEIGHT))
    return panel, report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native_directory", type=Path)
    parser.add_argument("viewer_directory", type=Path)
    parser.add_argument("--candidate-prefix", default="renderer-registered-moisture")
    args = parser.parse_args()
    panel, report = compare(args.native_directory, args.viewer_directory, args.candidate_prefix)
    panel.save(args.viewer_directory / "baseline-residuals.png")
    (args.viewer_directory / "baseline-residuals.json").write_text(json.dumps(report, indent=2))

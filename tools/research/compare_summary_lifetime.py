"""Compare consecutive DrawCross summary readbacks with their update rectangles."""

import argparse
import json
from pathlib import Path

import numpy as np


SIDE = 160


def updated_texels(writers):
    covered = np.zeros((SIDE, SIDE), dtype=bool)
    for writer in writers:
        for bounds in writer["instance_bounds"]:
            if bounds is None:
                continue
            left, top, right, bottom = bounds
            if not (0 <= left <= right < SIDE and 0 <= top <= bottom < SIDE):
                raise ValueError(f"Invalid viewport-clipped writer bounds {bounds}")
            covered[top:bottom + 1, left:right + 1] = True
    return covered


def compare(directory):
    metadata = json.loads((directory / "summary-lifetime-readbacks.json").read_text())
    result = {}
    previous_frame, previous_image, previous_coverage, previous_eye = None, None, None, None
    for frame_text in sorted(metadata, key=int):
        frame = int(frame_text)
        state = metadata[frame_text]
        image = np.fromfile(directory / f"{frame}-summary.rgba16", "<u2").reshape(SIDE, SIDE, 4)
        coverage = updated_texels(state["writers"])
        eye = np.asarray(state["eye"])
        row = {"updated_texels": int(coverage.sum())}
        if coverage.any():
            texel_centers = np.argwhere(coverage)[:, ::-1] + 0.5
            eye_xz = eye[[0, 2]]
            # The measured consumer phase maps world zero to the summary midpoint.
            nearest_delta = (texel_centers - eye_xz) % SIDE - SIDE / 2
            row["nearest_update_chebyshev_m"] = float(np.abs(nearest_delta).max(axis=1).min())
        if previous_frame is not None and frame == previous_frame + 1:
            changed = image != previous_image
            row.update({
                "eye_delta_m": float(np.linalg.norm(eye - previous_eye)),
                "changed_rgba": changed.sum(axis=(0, 1)).tolist(),
                "changed_outside_update_rgba": changed[~coverage].sum(axis=0).tolist(),
                "prior_update_overlap_texels": int((coverage & previous_coverage).sum()),
            })
        result[frame_text] = row
        previous_frame, previous_image, previous_coverage, previous_eye = frame, image, coverage, eye
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="readback directory with writer metadata and RGBA16 buffers")
    print(json.dumps(compare(parser.parse_args().directory), indent=2))

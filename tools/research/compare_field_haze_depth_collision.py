"""Replay the registered 85916 FCSF collision gate on frozen depth inputs.

This diagnostic uses the fitted constant wind and the independent
collision-off warmup positions. Its scene-depth normal reconstruction
and constant depth history are approximations.
"""
import argparse
import base64
import json
from pathlib import Path

import numpy as np

from compare_field_haze_particles import particles

# Equivalent historical wind for the registered 85916 control.
WIND_SPEED = 2.537589
WIND_DIR = np.array([0.999932, 0, 0.011660])
GRAVITY, DRAG = -0.0006, 0.97
Y_RESPONSE, VELOCITY_RESPONSE = 0.01, 0.0005

class SceneDepth:
    def __init__(self, path, size, encoding, projection):
        width, height = size
        if encoding == "reverse_snapshot":
            w, h, fmt, data = json.loads(path.read_text())["depth"]["tuple"]
            assert (w, h, fmt) == (width, height, "D32")
            raw = np.frombuffer(base64.b64decode(data["bytes"]), "<f4").reshape(height, width)
            self.depth = np.divide(
                1, raw, out=np.full(raw.shape, 25000.0), where=raw > 0, dtype=np.float64
            )
        else:
            raw = np.fromfile(path, dtype="<f4").reshape(height, width).astype(np.float64)
            self.depth = 25000 / (25000 - 24999 * raw) if encoding == "hardware" else 1 + 24999 * raw
        self.width, self.height = width, height
        self.projection = projection
        self.inverse = np.linalg.inv(projection[:, :3])
        self.translation = projection[:, 3]

    def surface(self, x, y):
        depth = self.depth[y, x]
        ndc_x = 2 * ((x + 0.5) / self.width) - 1
        ndc_y = 1 - 2 * ((y + 0.5) / self.height)
        return self.inverse @ (np.array([ndc_x * depth, ndc_y * depth, depth]) - self.translation)

    def sample(self, world):
        x, y, depth = self.projection @ np.r_[world, 1]
        if depth < 1 or not (abs(x) < depth and abs(y) < depth):
            return None
        col = int((x / depth + 1) * 0.5 * self.width)
        row = int((1 - y / depth) * 0.5 * self.height)
        scene = self.depth[row, col]
        if not 0 < depth - scene < 1:
            return None
        if col == 0 or row == 0 or col == self.width - 1 or row == self.height - 1:
            return None
        center = self.surface(col, row)
        # Screen-depth discontinuities should not contribute the opposite surface.
        dc = self.depth[row]
        tx = (center - self.surface(col-1, row) if abs(dc[col-1]-scene) < abs(dc[col+1]-scene)
              else self.surface(col+1, row) - center)
        dc = self.depth[:, col]
        ty = (center - self.surface(col, row-1) if abs(dc[row-1]-scene) < abs(dc[row+1]-scene)
              else self.surface(col, row+1) - center)
        normal = np.cross(ty, tx)
        length = np.linalg.norm(normal)
        if not length > 0:
            return None
        return normal / length

def integrate(record, scene):
    age = int(record["age"])
    matrix = np.asarray(record["birth_matrix"]).reshape(3, 4)
    basis = matrix[:, :3]
    end = np.asarray(record["position"])
    amp = 0.125 * WIND_SPEED * min((WIND_SPEED / 8) ** 1.5, 1.0)
    amp *= (1.0 - 0.05 * record["random"][0]) / np.linalg.norm(basis[:, 1])
    local_wind = amp * (basis.T @ WIND_DIR)

    # Wind and gravity linear components commute with the birth translation.
    # Invert the independent collision-off end position to reuse its birth.
    ramp = np.minimum(np.arange(age) / 16, 1)
    free_y = 0.0
    velocity = 0.0
    for _ in range(age):
        free_y += velocity
        velocity = velocity * DRAG + GRAVITY
    position = end - local_wind * ramp.sum() - (0, free_y, 0)
    velocity = 0.0
    hits = 0

    for grow in ramp:
        position += local_wind * grow
        position[1] += velocity
        velocity = velocity * DRAG + GRAVITY
        if scene is None:
            continue
        normal = scene.sample(basis @ position + matrix[:, 3])
        if normal is not None:
            # FCSF estimates its basis from depth. The static replay uses
            # the outward-facing finite-difference normal as an approximation.
            local_normal = basis.T @ normal
            position[1] += Y_RESPONSE * local_normal[1]
            velocity += VELOCITY_RESPONSE * local_normal[1]
            hits += 1
    return position[1], velocity, hits

def run(args):
    original = particles(args.native)
    viewer = particles(args.viewer)
    assert original and len(original) == len(viewer)
    assert [r["age"] for r in original] == [r["age"] for r in viewer]
    projection = np.fromfile(args.constants, dtype="<f4").reshape(-1, 4)[[34, 33, 31]].astype(np.float64)
    scene = {
        "off": None,
        "native_1280x720": SceneDepth(args.native_depth, (1280, 720), "hardware", projection),
        "viewer_640x360": SceneDepth(args.viewer_depth, (640, 360), "linear", projection),
        "viewer_1280x720": SceneDepth(args.viewer_full_depth, (1280, 720), "reverse_snapshot", projection),
    }
    native_y = np.array([r["position"][1] for r in original])
    native_velocity = np.array([r["velocity"][1] for r in original])
    end_y = np.array([r["position"][1] for r in viewer])
    results = {}
    for label, depth in scene.items():
        y, velocity, hits = np.array([integrate(row, depth) for row in viewer]).T
        stats = {
            "mean_y_mae_m": float(abs(y-native_y).mean()),
            "median_y_mae_m": float(np.median(abs(y-native_y))),
            "mean_y_velocity_error": float(abs(velocity-native_velocity).mean()),
            "particles_with_collision": int((hits > 0).sum()),
            "collision_steps": int(hits.sum()),
            "particles_moved_by_over_15_cm": int((abs(y-end_y) > 0.15).sum()),
        }
        if label == "off":
            assert np.max(abs(y-end_y)) < 1e-8
        results[label] = stats
    return results

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("native", "viewer", "constants", "native_depth", "viewer_depth", "viewer_full_depth"):
        parser.add_argument(key, type=Path)
    print(json.dumps(run(parser.parse_args()), indent=2))

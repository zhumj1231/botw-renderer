"""Recompute the 85916 FCSF update from the exported native stream-out inputs."""

import argparse
import json
from pathlib import Path

import numpy as np


SIZE = np.array((1280, 720))
GATHER_CENTERS = np.array(((0, 0), (-3, 0), (3, 0), (0, 3), (0, -3))) / SIZE
GATHER_LANES = np.array(((0, 1), (1, 0), (0, 0)))
POINT_OFFSETS = 2 * GATHER_LANES / SIZE


def unit(vector):
    return vector / np.linalg.norm(vector, axis=-1, keepdims=True)


class CollisionDepth:
    def __init__(self, depth, uniforms):
        self.depth = depth
        self.projection = uniforms[31:35]
        self.far, self.near_times_far, self.depth_range = uniforms[35, 1:]
        self.view_to_world = uniforms[[36, 37, 40], :3]
        self.view_scale = uniforms[38, :2]
        self.view_offset = uniforms[39, :2]

    def linear(self, depth):
        return self.near_times_far / (self.far - self.depth_range * depth)

    def texel(self, coords):
        clamped = np.clip(coords, 0, SIZE - 1)
        return self.depth[clamped[..., 1], clamped[..., 0]]

    def normal_at(self, world):
        w, clip_z, clip_y, clip_x = self.projection @ np.append(world, 1.0)
        uv = np.array(((clip_x / w + 1.0) * 0.5, (1.0 - clip_y / w) * 0.5))
        center = np.floor(uv * SIZE).astype(int)
        difference = self.linear((clip_z / w + 1.0) * 0.5) - self.linear(self.texel(center))
        if not 0.0 < difference < 1.0:
            return None

        footprint = np.floor((uv + GATHER_CENTERS + 0.0001) * SIZE - 0.5).astype(int)
        depth = self.linear(self.texel(footprint[:, None, :] + GATHER_LANES))
        # The fetches shift by three pixels. All reconstructed triangles
        # use the center UV with the same two-pixel point offsets.
        xy = -(uv + POINT_OFFSETS) * self.view_scale - self.view_offset
        rays = np.column_stack((xy, np.ones(3)))
        points = depth[..., None] * rays
        edge_y = points[:, 0] - points[:, 2]
        edge_x = points[:, 1] - points[:, 2]
        normals = unit(np.cross(edge_y, edge_x))
        combined = unit(normals.sum(axis=0) * (-1.0, 1.0, -1.0))
        return unit(combined @ self.view_to_world)


def read_attribute(out, records, index, endian):
    entry = next(record for record in records if record["name"] == f"attrDataSem{index}")
    buffer = (out / entry["file"]).read_bytes()
    stride = entry["stride"]
    count = (len(buffer) - 16) // stride + 1
    return np.ndarray((count, 4), dtype=f"{endian}f4", buffer=buffer, strides=(stride, 4))


def compare(report_path):
    out = report_path.parent
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["event"] == 12526
    assert report["sampler"] == ["AddressMode.ClampEdge"] * 2 + ["FilterMode.Point"] * 3
    uniforms_raw = np.fromfile(out / "e12526-ubo-0.bin", dtype="<f4").reshape(-1, 4)
    assert tuple(uniforms_raw[1].view("<u4")) == (0x09, 0x800, 0, 0x2F)
    uniforms = uniforms_raw.astype(float)
    depth = np.fromfile(out / "e12526-depth.bin", dtype="<f4").reshape(SIZE[1], SIZE[0])
    depth_source = CollisionDepth(depth, uniforms)
    records = report["attr"]
    attr = lambda index, endian: read_attribute(out, records, index, endian)
    current, velocity = (attr(i, "<").astype(float) for i in (6, 7))
    birth, initial_velocity, random = (attr(i, ">").astype(float) for i in (8, 9, 10))
    matrix = np.stack([attr(i, ">") for i in (0, 1, 2)], axis=1).astype(float)
    rotation = np.stack([attr(i, ">")[:, :3] for i in (3, 4, 5)], axis=1).astype(float)
    capture_pos, capture_vel = (
        np.fromfile(out / row["file"], dtype="<f4").reshape(-1, 4)
        for row in sorted(report["copies"], key=lambda row: row["event"])
    )
    time, step = uniforms[0, :2]
    ages = time - initial_velocity[:, 3]
    alive = np.flatnonzero((ages >= 0) & (ages < birth[:, 3]))
    speed = uniforms[28, 2]  # cus1[0x018], selected by FCSF bit 0x8.
    wind_gain = uniforms[29, 0] * speed * 0.5 * min((speed / 8.0) ** 1.5, 1.0)
    gravity = uniforms[5, :3] * uniforms[5, 3]
    drag = uniforms[6, 0] ** step
    vertical_position, vertical_velocity = uniforms[29, 3], uniforms[26, 0]
    position_errors, velocity_errors, hits = [], [], []
    without_collision_y = []
    for index in alive:
        age = ages[index]
        p, v = (
            (current[index, :3], velocity[index, :3]) if age > 0.001
            else (birth[index, :3], initial_velocity[index, :3])
        )
        p = p + v * step
        v = v * drag + (rotation[index].T @ gravity) * step
        basis, origin = matrix[index, :, :3], matrix[index, :, 3]
        wind = rotation[index].T @ uniforms[27, :3] / np.linalg.norm(basis[:, 1])
        grow = min(age / (uniforms[26, 1] + 1.0), 1.0)
        gain = wind_gain * grow * (1.0 - random[index, 0] * uniforms[29, 2])
        p += wind * gain * step

        without_collision_y.append(abs(p[1] - capture_pos[index, 1]))
        normal = depth_source.normal_at(basis @ p + origin)
        if normal is not None:
            local_y = unit(rotation[index].T @ normal)[1]
            p[1] += vertical_position * local_y
            v[1] += vertical_velocity * local_y
            hits.append(dict(slot=int(index), age=float(age), local_normal_y=float(local_y)))
        position_errors.append(np.abs(p - capture_pos[index, :3]))
        velocity_errors.append(np.abs(v - capture_vel[index, :3]))
    return {
        "active_slots": len(alive),
        "collision_count": len(hits),
        "position_mae_m": np.mean(position_errors, axis=0).tolist(),
        "position_max_m": float(np.max(position_errors)),
        "velocity_mae_m_per_tick": np.mean(velocity_errors, axis=0).tolist(),
        "collision_off_y_mae_m": float(np.mean(without_collision_y)),
        "hits": hits,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, help="native-e12526-verified-copy.json")
    args = parser.parse_args()
    result = compare(args.report)
    print(json.dumps(result, indent=2))
    if result["active_slots"] != 40 or result["collision_count"] != 7 or result["position_max_m"] > 2e-6:
        parser.exit(1, "Native stream-out comparison exceeded the registered tolerance.\n")

"""Reconstruct the three snow-conifer draws using local Wii U replay readbacks.

Usage: verify_conifer_wind.py <readback directory> <baked models directory>.
The capture, mesh assets and binary readbacks are supplied locally.
"""

import json
import struct
import sys
from pathlib import Path

import numpy as np

root, models = map(Path, sys.argv[1:])
draws = json.loads((root / "tree-clip-export.json").read_text())
asset = models / "Obj_TreeConiferousSnow_A" / "Obj_TreeConiferous_A_Snow_01.glb"
data = asset.read_bytes()
header = struct.unpack_from("<I", data, 12)[0]
doc = json.loads(data[20:20+header])
binary = memoryview(data)[28+header:]
scale_y = 1 / np.tan(np.deg2rad(25))
scale_x = scale_y * 720 / 1280


def accessor(index, components):
    item = doc["accessors"][index]
    view = doc["bufferViews"][item["bufferView"]]
    offset = view.get("byteOffset", 0) + item.get("byteOffset", 0)
    dt = np.dtype({5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}[item["componentType"]])
    stride = view.get("byteStride", dt.itemsize * components)
    return np.ndarray((item["count"], components), dtype=dt, buffer=binary,
                      offset=offset, strides=(stride, dt.itemsize))


def body_positions(draw, instance):
    xyzw = np.fromfile(root / instance["clip"], dtype="<f4").reshape(-1, 4).astype(float)
    return np.stack((xyzw[:,0] / scale_x, -np.sign(draw["viewport"][3]) * xyzw[:,1] / scale_y, -xyzw[:,3]), axis=1)


def mean_delta(a, b):
    return float(np.linalg.norm(a-b, axis=1).mean())


def local_to_view(local, constants):
    model = constants[[0, 5, 3], :]
    world = local @ model[:, :3].T + model[:, 3]
    view = constants[6:9, :]
    return world @ view[:, :3].T + view[:, 3]


def fractional(a):
    return a - np.floor(a)


def swell(u, v):
    array = np.fromfile(root / "conifer-swell.bin", dtype="<f2").reshape(64, 320).astype(float)
    uv = np.stack((u, np.broadcast_to(v, u.shape)), axis=1)
    pixels = uv * [320, 64] - 0.5
    lo = np.floor(pixels).astype(int)
    frac = np.rint((pixels - lo) * 256) / 256
    result = np.zeros(len(u))
    for dx, dy in ((0, 0), (0, 1), (1, 0), (1, 1)):
        ix = (lo[:, 0] + dx) % 320
        jy = (lo[:, 1] + dy) % 128
        iy = np.minimum(jy, 127 - jy)
        result += array[iy, ix] * (frac[:, 0] if dx else 1-frac[:, 0]) * (frac[:, 1] if dy else 1-frac[:, 1])
    return result


def conifer_deformation(local, u, alpha):
    state, second = u[1], u[2]
    strength, direction1, phase = state[0], state[1:3], state[3]
    mix, direction2 = second[0], second[1:3]
    # One float32 rounding after the multiply-add, before fract.
    phase_seed = fractional(np.float32(u[0, 0] + u[0, 3] * 0.4142135679721832))
    model = u[[0, 5, 3], :]
    world = local @ model[:, :3].T + model[:, 3]
    xz = world[:, [0, 2]]
    time_shift = phase * 403.6779479980469 + phase_seed * 0.22426553070545197
    sample = [(time_shift - xz @ direction) * 0.02229500003159046 for direction in (direction1, direction2)]
    weight = 1 - alpha
    noise_phase = (phase + weight * 0.5) * 100 * 3.1414999961853027
    clock = (phase + phase_seed) * 3
    local_strength = strength * (np.abs(fractional(clock) - 0.5) + 0.5)
    wave_phase = clock * 157.0796356201172
    low = 0.019999999552965164 * np.clip(2 * np.minimum(local_strength, 1-local_strength), 0, 1) * np.sin(wave_phase)
    high = 0.05714399740099907 * np.clip(local_strength - 0.30000001192092896, 0, 1) * np.sin(wave_phase * 4)
    gust = 0.05000000074505806 * np.sin(noise_phase * 5) * np.sin(noise_phase * 7) * np.sin(noise_phase * 3)
    amplitude = 20 * weight * (u[4, 0] + gust * np.clip(strength - 0.5, 0, 1))
    swells = [swell(s, strength) for s in sample]
    shift1 = (low + high + swells[0])[:, None] * direction1
    shift2 = (low + high + swells[1])[:, None] * direction2
    shift = ((1-mix) * shift1 + mix * shift2) * amplitude[:, None]
    world[:, 0] += shift[:, 0]
    bend = (low + high + (1-mix) * swells[0] + mix * swells[1]) * amplitude
    world[:, 1] -= np.maximum(0.1599999964237213 * bend ** 3, 0)
    world[:, 2] += shift[:, 1]
    view = u[6:9, :]
    parts = np.column_stack((*swells, low + high + np.zeros(len(local)), amplitude))
    return world @ view[:, :3].T + view[:, 3], parts


report = {}
for event, native in draws["native"].items():
    expected = np.fromfile(root / f"{event}-native-indices.bin", dtype="<u2")
    source = next(p for m in doc["meshes"] for p in m["primitives"]
                  if np.array_equal(accessor(p["indices"],1)[:,0], expected))
    local = accessor(source["attributes"]["POSITION"],3)[expected].astype(float)
    constants = np.fromfile(root / f"native-e{event}-ufBlock_var.bin", dtype="<f4").reshape(-1,4).astype(float)
    rest = local_to_view(local, constants)
    deformed = body_positions(native, native["instances"][0])
    alpha = np.fromfile(root / f"native-e{event}-vertex-color.bin", dtype=np.uint8).reshape(-1,4)[:, 3] / 255
    ranks = []
    for viewer_id, viewer in draws["viewer"].items():
        if viewer["indices"] != len(expected):
            continue
        for instance in viewer["instances"]:
            position = body_positions(viewer, instance)
            ranks.append({"event": int(viewer_id), "instance": instance["instance"],
                          "rest_viewer_m": mean_delta(rest, position),
                          "native_viewer_m": mean_delta(deformed, position)})
    reconstructed, parts = conifer_deformation(local, constants, alpha)
    reconstruction_error = mean_delta(deformed, reconstructed)
    assert reconstruction_error < 0.0004, (event, reconstruction_error)
    report[event] = {"native_deformation_m": mean_delta(deformed, rest),
                     "best_rest_matches": sorted(ranks, key=lambda row:row["rest_viewer_m"])[:3],
                     "has_vertex_color": "COLOR_0" in source["attributes"],
                     "native_alpha_min_max": [float(alpha.min()), float(alpha.max())],
                     "reconstructed_native_error_m": reconstruction_error}
    part_readback = root / "wind-parts-per-index.bin"
    if event == "4260" and part_readback.exists():
        actual = np.fromfile(part_readback, dtype="<f4").reshape(len(local), -1)[:, 8:12]
        report[event]["wind_parts_mae"] = np.abs(actual - parts).mean(axis=0).tolist()

(root / "tree-rest-pose.json").write_text(json.dumps(report, indent=2))
print(json.dumps(report, indent=2))

"""Score a shared terrain cohort through Tarrey day/night deferred passes.

Usage: score_tarrey_lighting_stages.py EXPORT_ROOT NATIVE_GBUFFER_DIR NATIVE_CAPTURE_DIR.
See export_tarrey_lighting_stages.py for the replay exports.
"""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image


FRAMES = (4188, 12902)
ARMS = ("off", "scene-occlusion")
SHAPE = (720, 1280)
REGIONS = {
    "right_path": (720, 420, 960, 480),
    "right_path_holdout": (745, 480, 950, 565),
}


def pixels(path, dtype, height, width, channels=1):
    shape = (height, width) if channels == 1 else (height, width, channels)
    return np.fromfile(path, dtype=dtype).reshape(shape)


def decode_r11(bits):
    rgb = []
    for shift, mantissa in ((0, 6), (11, 6), (22, 5)):
        mask = (1 << (mantissa + 5)) - 1
        exponent, fraction = np.divmod((bits >> shift) & mask, 1 << mantissa)
        rgb.append(((exponent != 0) + fraction / (1 << mantissa))
                   * np.exp2(np.maximum(1, exponent).astype(float) - 15))
    return np.stack(rgb, axis=-1)


def unit_normal(raw):
    normal = raw[..., :3].astype(float) / 127.5 - 1.0
    return normal / np.maximum(np.linalg.norm(normal, axis=-1, keepdims=True), 1e-8)


def read_native_surface(root, frame):
    h, w = SHAPE
    depth = pixels(root / f"{frame}-depth.bin", "<f4", h, w).astype(float)
    return {
        "depth": 25000 / (25000 - 24999 * depth),
        "class": pixels(root / f"{frame}-class.bin", "u1", h, w, 2)[..., 0],
        "albedo": pixels(root / f"{frame}-albedo.bin", "u1", h, w, 4)[..., :3].astype("i2"),
        "normal": unit_normal(pixels(root / f"{frame}-normal.bin", "u1", h, w, 4)),
    }


class StageReadback:
    def __init__(self, root):
        self.root = root
        self.map = json.loads((root / "stage-map.json").read_text(encoding="utf8"))

    def read(self, key):
        spec = self.map[key]
        path = self.root / f"{key}.bin"
        w, h = spec["size"]
        fmt = spec["format"]
        if fmt in {"D16", "R16_UNORM"}:
            return pixels(path, "<u2", h, w)
        if fmt == "D32":
            return pixels(path, "<f4", h, w)
        if fmt in {"R8G8B8A8_UNORM", "R8G8B8A8_SRGB"}:
            return pixels(path, "u1", h, w, 4)
        if fmt == "R11G11B10_FLOAT":
            return decode_r11(pixels(path, "<u4", h, w))
        if fmt == "R16G16B16A16_FLOAT":
            return pixels(path, "<f2", h, w, 4).astype(float)
        raise ValueError(f"Unexpected format {fmt} for {key}")

    def surface(self):
        depth = self.read("expand-res98").astype(float)
        return {
            "depth": 1.0 / np.maximum(depth, 1e-10),
            "class": self.read("class") & 15,
            "albedo": self.read("expand-res102")[..., :3].astype("i2"),
            "normal": unit_normal(self.read("expand-res104")),
        }

    def sample(self, key, y, x):
        value = self.read(key)
        if value.shape[1] == 640:
            selected = value[y // 2, x // 2]
            return (selected[..., :3] if key.endswith("diffuse") or key.endswith("secondary")
                    else selected).astype(float)
        assert value.shape[1] == 1280, key
        return value[y, x, :3].astype(float)


def read_rgb(path, y, x):
    return np.asarray(Image.open(path).convert("RGB"))[y, x].astype(float)


def stats(data):
    return {
        "median": np.median(data, axis=0).tolist(),
        "mae": np.abs(data).mean(axis=0).tolist(),
        "p90_abs": np.percentile(np.abs(data), 90, axis=0).tolist(),
    }


def score(root, native_gbuffer, originals):
    native = {f: StageReadback(root / f"native-{f}") for f in FRAMES}
    viewer = {(f, arm): StageReadback(root / f"view-{f}" / arm)
              for f in FRAMES for arm in ARMS}
    native_surface = {f: read_native_surface(native_gbuffer, f) for f in FRAMES}
    shared = native_surface[FRAMES[0]]
    include = np.full(SHAPE, True)
    # Match each viewer to its same-time original, then intersect with the
    # native day/night match. This holds the camera ray's surface fixed.
    for f in FRAMES:
        ref = native_surface[f]
        for match in (shared, *(viewer[f, arm].surface() for arm in ARMS)):
            include &= (ref["class"] == 4) & (match["class"] == 4)
            include &= np.abs(ref["depth"] - match["depth"]) <= 0.005
            include &= np.abs(ref["albedo"] - match["albedo"]).max(axis=2) <= 4
            include &= (ref["normal"] * match["normal"]).sum(axis=2) >= np.cos(np.deg2rad(4.0))
    result = {}
    for name, (x0, y0, x1, y1) in REGIONS.items():
        y, x = np.where(include[y0:y1, x0:x1])
        x += x0
        y += y0
        if len(x) == 0:
            raise ValueError(f"Empty shared terrain cohort in {name}")
        cases = {}
        for f in FRAMES:
            n = native[f]
            p = next(originals.glob(f"*frame{f}.presented.png"))
            cases[f, "native"] = {k: n.sample(k, y, x)
                                  for k in ("pre-diffuse", "consumer-diffuse",
                                            "consumer-diffuse-secondary", "pre-shadow", "pre-fog",
                                            "compose-hdr", "display-hdr")}
            cases[f, "native"]["presented-rgb8"] = read_rgb(p, y, x)
            for arm in ARMS:
                v = viewer[f, arm]
                cases[f, arm] = {key: v.sample(key, y, x) for key in
                                 ("pre-diffuse", "pre-shadow", "pre-fog", "compose-hdr", "display-hdr")}
                cases[f, arm]["presented-rgb8"] = read_rgb(root / f"view-{f}" / f"{arm}-{f}.png", y, x)
                for key in ("consumer-diffuse", "consumer-diffuse-secondary"):
                    if key in v.map:
                        cases[f, arm][key] = v.sample(key, y, x)
        for case in cases.values():
            case["compose-to-display"] = case["display-hdr"] - case["compose-hdr"]
            if "consumer-diffuse" in case:
                case["light-accumulation"] = case["consumer-diffuse"] - case["pre-diffuse"]

        def difference(a, b):
            return {key: stats(a[key] - b[key]) for key in a if key in b}

        day, night = FRAMES
        native_late_writes = {}
        overlay_controls = {}
        for f in FRAMES:
            native_late_writes[f] = {}
            for key, data in native[f].map.items():
                if key.startswith("late-") and key.endswith("-after"):
                    change = native[f].sample(key, y, x) - native[f].sample(key[:-5] + "before", y, x)
                    if np.any(change):
                        native_late_writes[f][data["event"]] = stats(change)
            reference = cases[f, "native"]["presented-rgb8"]
            stock = cases[f, "scene-occlusion"]["presented-rgb8"]
            overlay_controls[f] = {"stock_minus_native": stats(stock - reference)}
            for arm in ("overlay", "phase"):
                image = root / f"{arm}-{f}" / f"scene-occlusion-{f}.png"
                if image.is_file():
                    alternate = read_rgb(image, y, x)
                    overlay_controls[f][arm + "_minus_native"] = stats(alternate - reference)
                    overlay_controls[f][arm + "_minus_stock"] = stats(alternate - stock)
        result[name] = {
            "samples": len(x),
            "rect_xyxy": [x0, y0, x1, y1],
            "native_late_writes": native_late_writes,
            "overlay_controls": overlay_controls,
            "stages": {f"{f}-{arm}": {key: stats(value) for key, value in values.items()}
                       for (f, arm), values in cases.items()},
            "viewer_on_minus_off": {
                str(f): difference(cases[f, "scene-occlusion"], cases[f, "off"]) for f in FRAMES
            },
            "viewer_minus_native": {
                f"{f}-{arm}": difference(cases[f, arm], cases[f, "native"])
                for f in FRAMES for arm in ARMS
            },
            "response_error": {
                arm: {
                    key: stats((cases[night, arm][key] - cases[day, arm][key])
                               - (cases[night, "native"][key] - cases[day, "native"][key]))
                    for key in cases[night, arm]
                    if all(key in cases[f, side] for f in FRAMES for side in (arm, "native"))
                }
                for arm in ARMS
            },
        }
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("native_gbuffer", type=Path)
    parser.add_argument("native_capture_dir", type=Path)
    args = parser.parse_args()
    print(json.dumps(score(args.root, args.native_gbuffer, args.native_capture_dir), indent=2))

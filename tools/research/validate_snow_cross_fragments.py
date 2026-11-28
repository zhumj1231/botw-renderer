"""Separate projected coverage and cutout differences in the first snow DrawCross tile.

Run via qrenderdoc --python from the repository root with BOTW_WEATHER_ROOT,
BOTW_FOG_OUT and BOTW_SNOW_CROSS_VIEWER pointing to the shifted capture.
"""

import json
import math
import os
import struct
import sys
import traceback
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

import renderdoc as rd

sys.path.insert(0, str(Path(os.getcwd()) / "tools" / "research"))
import validate_snow_cross_vertices as source

PS = rd.ShaderStage.Pixel
ROI = (140, 470, 545, 685)
CORNERS = ((0, 1, 2), (1, 2, 3))
VIEWER = source.OUT / os.environ.get("BOTW_SNOW_CROSS_VIEWER",
                                     "renderer-snow-cross-shift-142924_capture.rdc")


@contextmanager
def open_capture(path):
    file = rd.OpenCaptureFile()
    replay = None
    try:
        assert file.OpenFile(str(path), "", None) == rd.ResultCode.Succeeded
        status, replay = file.OpenCapture(rd.ReplayOptions(), None)
        assert status == rd.ResultCode.Succeeded, status
        yield replay
    finally:
        if replay:
            replay.Shutdown()
        file.Shutdown()


def atlas(replay, event):
    replay.SetFrameEvent(event, True)
    pipe = replay.GetPipelineState()
    binding, = pipe.GetReadOnlyResources(PS)
    samplers = pipe.GetSamplers(PS)
    if samplers:
        sampler, = samplers
        access = sampler.access
    else:
        access = binding.access
    region = rd.DescriptorRange()
    region.offset = access.byteOffset
    region.count = 1
    region.descriptorSize = access.byteSize
    s, = replay.GetSamplerDescriptors(access.descriptorStore, [region])
    assert all(getattr(s.filter, field) == rd.FilterMode.Linear
               for field in ("minify", "magnify"))
    assert s.filter.mip == rd.FilterMode.Point
    assert s.addressU == s.addressV == rd.AddressMode.Wrap
    resource = binding.descriptor.resource
    t = next(t for t in replay.GetTextures() if t.resourceId == resource)
    assert (t.width, t.height, t.format.Name(), t.mips) == (256, 128, "BC3_SRGB", 9)
    mips = [bytes(replay.GetTextureData(resource, rd.Subresource(level, 0, 0)))
            for level in range(t.mips)]
    settings = {key: getattr(s, key) for key in ("minLOD", "maxLOD", "mipBias", "lodBias")
                if hasattr(s, key)}
    return mips, settings


def alpha_texel(raw, width, x, y):
    block = ((y // 4) * ((width + 3) // 4) + x // 4) * 16
    a, b = struct.unpack_from("BB", raw, block)
    codes = int.from_bytes(raw[block + 2:block + 8], "little")
    selector = (codes >> (3 * (4 * (y % 4) + x % 4))) & 7
    if selector < 2:
        return (a, b)[selector] / 255.0
    if a > b:
        return ((8 - selector) * a + (selector - 1) * b) / (7 * 255.0)
    if selector < 6:
        return ((6 - selector) * a + (selector - 1) * b) / (5 * 255.0)
    return float(selector - 6)


def sample_alpha(mips, level, uv):
    width, height = max(1, 256 >> level), max(1, 128 >> level)
    x, y = uv[0] * width - 0.5, uv[1] * height - 0.5
    i, j = math.floor(x), math.floor(y)
    u, v = x - i, y - j

    def texel(x, y):
        return alpha_texel(mips[level], width, x % width, y % height)

    top = (1 - u) * texel(i, j) + u * texel(i + 1, j)
    bottom = (1 - u) * texel(i, j + 1) + u * texel(i + 1, j + 1)
    return (1 - v) * top + v * bottom


class Triangle:
    def __init__(self, geometry, varyings, native):
        self.xy = [vertex["pixel"] for vertex in geometry]
        self.inverse_w = [1.0 / vertex["w"] for vertex in geometry]
        rows = [vertex["varyings"] for vertex in varyings]
        self.uvs = [[row[10], row[15]] if native else row[12:14] for row in rows]
        self.slope = [row[0] if native else row[11] for row in rows]
        (x0, y0), (x1, y1), (x2, y2) = self.xy
        self.area = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)

    def barycentric(self, x, y):
        (x0, y0), (x1, y1), (x2, y2) = self.xy
        u = ((x - x0) * (y2 - y0) - (y - y0) * (x2 - x0)) / self.area
        v = ((x1 - x0) * (y - y0) - (y1 - y0) * (x - x0)) / self.area
        return (1.0 - u - v, u, v)

    def covered(self, x, y):
        return abs(self.area) > 1e-6 and min(self.barycentric(x + 0.5, y + 0.5)) > 1e-6

    def vary(self, x, y):
        weights = [a * b for a, b in zip(self.inverse_w, self.barycentric(x, y))]
        total = sum(weights)
        uv = [sum(w * a for w, a in zip(weights, axis)) / total for axis in zip(*self.uvs)]
        slope = sum(w * a for w, a in zip(weights, self.slope)) / total
        return uv, slope

    def fragment(self, x, y, mips):
        uv, slope = self.vary(x + 0.5, y + 0.5)
        qx, qy = (x & ~1) + 0.5, (y & ~1) + 0.5
        left, _ = self.vary(qx, y + 0.5)
        right, _ = self.vary(qx + 1, y + 0.5)
        top, _ = self.vary(x + 0.5, qy)
        bottom, _ = self.vary(x + 0.5, qy + 1)
        dx = math.hypot((right[0] - left[0]) * 256, (right[1] - left[1]) * 128)
        dy = math.hypot((bottom[0] - top[0]) * 256, (bottom[1] - top[1]) * 128)
        lod = math.log2(max(dx, dy, 1e-8))
        mip = max(0, min(len(mips) - 1, math.floor(lod + 0.5)))
        alpha = sample_alpha(mips, mip, uv)
        return {"uv": uv, "slope": slope, "lod_estimate": lod, "mip_estimate": mip,
                "alpha_estimate": alpha, "cutout_value": (alpha + 0.2) * slope}


def footprints(a, b):
    xs, ys = zip(*(a.xy + b.xy))
    x0, y0, x1, y1 = ROI
    for y in range(max(y0, math.floor(min(ys))), min(y1, math.ceil(max(ys)))):
        for x in range(max(x0, math.floor(min(xs))), min(x1, math.ceil(max(xs)))):
            yield x, y


def survey(native, viewer, mips):
    counts, examples, mip_pairs = Counter(), {}, Counter()
    for card, (n, v) in enumerate(zip(native, viewer)):
        if not all(vertex["w"] > 1.0 for vertex in n + v):
            continue
        for triangle, corners in enumerate(CORNERS):
            a, b = [[side[index] for index in corners] for side in (n, v)]
            original = Triangle(a, a, True)
            shifted = Triangle(b, b, False)
            geometry_only = Triangle(b, a, True)
            varying_only = Triangle(a, b, False)
            for x, y in footprints(original, shifted):
                native_cover, viewer_cover = original.covered(x, y), shifted.covered(x, y)
                if not (native_cover or viewer_cover):
                    continue
                n_frag = original.fragment(x, y, mips) if native_cover else None
                v_frag = shifted.fragment(x, y, mips) if viewer_cover else None
                n_pass = n_frag is not None and n_frag["cutout_value"] >= 0.5
                v_pass = v_frag is not None and v_frag["cutout_value"] >= 0.5
                if n_pass == v_pass:
                    counts["both_pass" if n_pass else "neither_pass"] += 1
                    continue
                if not (native_cover and viewer_cover):
                    counts["missing_projected_coverage"] += 1
                    continue
                g = geometry_only.fragment(x, y, mips)
                varying = varying_only.fragment(x, y, mips)
                changes = ((g["cutout_value"] >= 0.5) != n_pass,
                           (varying["cutout_value"] >= 0.5) != n_pass)
                category = {(True, False): "projection_alone",
                            (False, True): "vertex_varyings_alone",
                            (True, True): "either_change_alone",
                            (False, False): "both_changes_required"}[changes]
                counts[category] += 1
                mip_key = "{}:{}".format(n_frag["mip_estimate"], v_frag["mip_estimate"])
                mip_pairs[mip_key] += 1
                margin = min(abs(f["cutout_value"] - 0.5)
                             for f in (n_frag, v_frag, g, varying))
                direction = "native_pass" if n_pass else "viewer_pass"
                key = "{}:{}:{}".format(category, direction, mip_key)
                if margin > examples.get(key, {}).get("margin", 0.0):
                    examples[key] = {
                        "card": card, "primitive": 2 * card + triangle, "pixel": [x, y],
                        "margin": margin, "native": n_frag, "viewer": v_frag,
                        "viewer_projection_native_varyings": g,
                        "native_projection_viewer_varyings": varying,
                    }
    return counts, mip_pairs, examples


def gpu_readback(replay, event, candidate, native, mips):
    replay.SetFrameEvent(event, True)
    pipe = replay.GetPipelineState()
    reflection = pipe.GetShaderReflection(PS)
    words = list(struct.iter_unpack("<I", reflection.rawBytes))
    offset, samples = 5, []
    while offset < len(words):
        length, op = divmod(words[offset][0], 65536)
        assert length > 0
        if op == 87:  # OpImageSampleImplicitLod
            samples.append("_{}".format(words[offset + 2][0]))
        offset += length
    sample, = samples
    options = rd.DebugPixelInputs()
    options.primitive = candidate["primitive"]
    x, y = candidate["pixel"]
    trace = replay.DebugPixel(x, y, options)
    try:
        assert trace.debugger, (event, x, y, options.primitive)
        values = [list(variable.value.f32v)[:variable.columns] for variable in trace.inputs]
        uv = values[2][2:4] if native else values[-1][:2]
        slope = values[0][0] if native else values[-2][3]
        alpha = None
        while True:
            states = replay.ContinueDebug(trace.debugger)
            if not states:
                break
            for step in states:
                for change in step.changes:
                    if change.after.name == sample:
                        alpha = change.after.value.f32v[3]
        assert alpha is not None, (event, sample)
        errors = [abs(sample_alpha(mips, i, uv) - alpha) for i in range(len(mips))]
        closest = min(range(len(mips)), key=errors.__getitem__)
        estimate = candidate["native" if native else "viewer"]
        result = {"uv": uv, "slope": slope, "alpha": alpha,
                  "cutout_value": (alpha + 0.2) * slope, "closest_mip": closest,
                  "closest_mip_alpha_error": errors[closest],
                  "estimated_mip_alpha_error": errors[estimate["mip_estimate"]],
                  "mips_compatible_with_alpha": [i for i, error in enumerate(errors)
                                                 if error < 0.005]}
    finally:
        replay.FreeTrace(trace)
    depth = pipe.GetDepthTarget().resource
    history = replay.PixelHistory(depth, x, y, rd.Subresource(0, 0, 0), rd.CompType.Typeless)
    result["pixel_history"] = [{"passed": item.Passed(), "discarded": item.shaderDiscarded,
                                "depth_failed": item.depthTestFailed}
                               for item in history if item.eventId == event
                               and item.primitiveID == candidate["primitive"]]
    return result


def run(log):
    with open_capture(source.NATIVE) as original, open_capture(VIEWER) as viewer:
        n, _ = source.read(original, source.NATIVE_EVENT)
        mips, original_sampler = atlas(original, source.NATIVE_EVENT)
        event = source.find_viewer_draw(viewer)
        v, _ = source.read(viewer, event)
        viewer_mips, viewer_sampler = atlas(viewer, event)
        assert mips == viewer_mips
        counts, mip_pairs, examples = survey(n, v, mips)
        print("CPU candidate counts", dict(counts), file=log)
        for key in sorted(examples):
            candidate = examples[key]
            if not key.startswith("projection_alone:") or candidate["margin"] < 0.02:
                continue
            candidate["gpu_native"] = gpu_readback(original, source.NATIVE_EVENT, candidate, True, mips)
            candidate["gpu_viewer"] = gpu_readback(viewer, event, candidate, False, mips)
        return {"native_event": source.NATIVE_EVENT, "viewer_event": event,
                "roi": ROI, "fragment_counts": counts,
                "sampler_lod": {"native": original_sampler, "viewer": viewer_sampler},
                "estimated_mip_pairs_on_common_cutout_disagreements": mip_pairs,
                "examples": examples}


with (source.OUT / "snow-cross-fragments.log").open("w", buffering=1) as log:
    try:
        result = run(log)
        (source.OUT / "snow-cross-fragments.json").write_text(json.dumps(result, indent=2))
        print(json.dumps(result, indent=2), file=log)
    except Exception:
        traceback.print_exc(file=log)
        sys.exit(1)
    sys.exit(0)

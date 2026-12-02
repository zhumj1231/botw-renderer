"""Identify the grass draw that owns the AO blocker in Wii U frame 4188.

Run in RenderDoc Python with BOTW_DAY_NIGHT_DIR and BOTW_FOG_OUT.
The comparison directory must contain active-flags-assets/grass/tuft.ktx2.
If cross-card.ktx2 is present alongside it, compare every authored BC3 mip.
Set BOTW_CROSS_CARD_SCENE=snow and point BOTW_DAY_NIGHT_DIR at the
142924 capture to audit the shorter snow scatter and export its tile state.
Set BOTW_CROSS_CARD_SCENE=night for the paired Tarrey 12902 capture.
"""

import json
import math
import os
import struct
import sys
import traceback
from collections import Counter
from pathlib import Path

import renderdoc as rd

OUT = Path(os.environ["BOTW_FOG_OUT"])
SCENES = {
    "day": (4188, 4588, 4621, (4241, 6048), "ao-native-grass-input"),
    "night": (12902, 3440, 3440, (3398, 3962), "night-native-cross-input"),
    "snow": (142924, 4467, 4467, (4467, 4962), "snow-native-cross-input"),
}
FRAME, TEMPLATE_EVENT, REFERENCE_EVENT, REGION, STEM = SCENES.get(
    os.environ.get("BOTW_CROSS_CARD_SCENE"), SCENES["day"]
)
NATIVE = next(Path(os.environ["BOTW_DAY_NIGHT_DIR"]).glob("*frame{}.rdc".format(FRAME)))


def find_draw(actions, event):
    for action in actions:
        if action.eventId == event:
            return action
        found = find_draw(action.children, event)
        if found is not None:
            return found


def texture_match(bc3, ktx):
    # The baked GrassCrossAlb is RGBA8. Compare its top-mip alpha against
    # native BC3 independently of the RGB swizzle and sRGB conversion.
    width, height = struct.unpack_from("<II", ktx, 20)
    offset, size, _ = struct.unpack_from("<QQQ", ktx, 80)
    assert (width, height, size) == (256, 128, 256 * 128 * 4)
    reference = ktx[offset + 3 : offset + size : 4]
    assert len(bc3) == width * height
    exact = within_one = 0
    for block, start in enumerate(range(0, len(bc3), 16)):
        a, b = bc3[start:start + 2]
        if a > b:
            palette = [a, b] + [((7 - j) * a + j * b) // 7 for j in range(1, 7)]
        else:
            palette = [a, b] + [((5 - j) * a + j * b) // 5 for j in range(1, 5)] + [0, 255]
        selectors = int.from_bytes(bc3[start + 2:start + 8], "little")
        x, y = (block % (width // 4)) * 4, (block // (width // 4)) * 4
        for i in range(16):
            texel = (y + i // 4) * width + x + i % 4
            native = palette[(selectors >> (3 * i)) & 7]
            difference = abs(native - reference[texel])
            exact += difference == 0
            within_one += difference <= 1
    return {"texels": len(reference), "alpha_exact": exact, "alpha_within_one": within_one}


class ScatterRandom:
    """sead::Random, used by the native grass buffer builder."""

    def __init__(self, seed):
        self.state = []
        for i in range(1, 5):
            seed = (0x6C078965 * (seed ^ (seed >> 30)) + i) & 0xFFFFFFFF
            self.state.append(seed)

    def next(self):
        x, y, z, w = self.state
        t = (x ^ (x << 11)) & 0xFFFFFFFF
        result = w ^ (w >> 19) ^ t ^ (t >> 8)
        self.state = [y, z, w, result]
        return result

    def unit(self):
        return (self.next() >> 9) / 8388608

    def normal(self):
        a, b = self.unit() or 0.5, self.unit() or 0.5
        return math.sqrt(-2 * math.log(a)) * math.sin(2 * math.pi * b)


def generated_cross_cards():
    """Evaluate the DrawCross layout traced in the JP v208 RPX."""
    random = ScatterRandom(0x61234567)
    cluster_random = ScatterRandom(0x98765432)
    for clustered in (False, True):
        centers = [(0.8 * cluster_random.normal(), 0.8 * cluster_random.normal())
                   for _ in range(8)] if clustered else [(0.0, 0.0)]
        sigma = 0.2 if clustered else 1.0
        occupied = set()
        packed = []
        while len(packed) < 576:
            cluster = (random.next() * len(centers)) >> 32
            center = [0.5 + 0.1875 * min(2, max(-2, c + sigma * random.normal()))
                      for c in centers[cluster]]
            angle = 2 * math.pi * random.unit()
            axis = (math.cos(angle), math.sin(angle))
            card = bytearray()
            for u, v in ((0.2, 0), (0.55, 0), (0.2, 1), (0.55, 1)):
                card.extend(int(255 * (c + 0.06 * a * (1 - 2 * u)))
                            for c, a in zip(center, axis))
                card.extend((int(255 * u), 255 * v))
            key = (card[0] % 128, card[1] % 128)
            if key in occupied:
                continue
            occupied.add(key)
            packed.append(bytes(card))
        yield packed


def morton_bin(card):
    x, z = (min(3, max(0, (byte - 64) // 32)) for byte in card[:2])
    return (x & 1) | ((z & 1) << 1) | ((x & 2) << 1) | ((z & 2) << 2)


def verify_templates(replay):
    replay.SetFrameEvent(TEMPLATE_EVENT, True)
    pipeline = replay.GetPipelineState()
    attr, = (attribute for attribute in pipeline.GetVertexInputs() if attribute.used)
    buffer = pipeline.GetVBuffers()[attr.vertexBuffer]
    assert buffer.byteStride == 4 and attr.byteOffset == 0
    raw = bytes(replay.GetBufferData(buffer.resourceId, buffer.byteOffset, 576 * 16 * 4))
    exact, reordered, bin_counts = [], [], []
    for i, cards in enumerate(generated_cross_cards()):
        start = i * 576 * 16
        native = (raw[offset:offset + 16] for offset in range(start, start + 576 * 16, 16))
        exact.append(sum(a == b for a, b in zip(cards, native)))
        start += 2 * 576 * 16
        native = (raw[offset:offset + 16] for offset in range(start, start + 576 * 16, 16))
        ordered = sorted(cards, key=morton_bin)
        reordered.append(sum(a == b for a, b in zip(ordered, native)))
        counts = Counter(map(morton_bin, ordered))
        bin_counts.append([counts[i] for i in range(16)])
    assert exact == reordered == [576, 576], (exact, reordered)
    return {"in_order_matches": exact, "reordered_template_matches": reordered,
            "morton_bin_counts": bin_counts, "bytes_compared_in_order": 576 * 16 * 2}


def draws_in_range(actions, first, last):
    for action in actions:
        if first <= action.eventId <= last and action.numIndices:
            yield action
        yield from draws_in_range(action.children, first, last)


def verify_index_prefixes(replay, bin_counts):
    """Check the sorted and full-template paths for the selected scene."""
    replay.SetFrameEvent(REFERENCE_EVENT, True)
    key = replay.GetPipelineState().GetGraphicsPipelineObject()
    matched, full, tiles = 0, 0, {}
    wind, near_fade, distance_codes = None, None, {}
    for draw in draws_in_range(replay.GetRootActions(), *REGION):
        replay.SetFrameEvent(draw.eventId, False)
        if replay.GetPipelineState().GetGraphicsPipelineObject() != key:
            continue
        replay.SetFrameEvent(draw.eventId, True)
        pipeline = replay.GetPipelineState()
        vertex_uniform = pipeline.GetConstantBlocks(rd.ShaderStage.Vertex)[0].descriptor
        block = bytes(replay.GetBufferData(vertex_uniform.resource, vertex_uniform.byteOffset, 25 * 16))
        u = list(struct.iter_unpack("<4f", block))
        tile, density = u[1], u[7][2]
        current_wind = {"power": u[0][0], "phase": u[0][3],
                        "directions": [u[0][1:3], u[3][1:3]],
                        "weighted_directions": [u[17][:2], u[17][2:4]]}
        if wind is None:
            wind, near_fade = current_wind, u[9][3:1:-1]
        assert wind == current_wind and near_fade == u[9][3:1:-1]
        index = pipeline.GetIBuffer()
        raw = replay.GetBufferData(index.resourceId, index.byteOffset + draw.indexOffset * 2,
                                   draw.numIndices * 2)
        indices = tuple(value for value, in struct.iter_unpack("<H", bytes(raw)))
        assert len(indices) % 6 == 0 and indices[0] % 4 == 0, draw.eventId
        first = (draw.baseVertex + indices[0]) // 4
        kind, start = divmod(first, 576)
        cards = len(indices) // 6
        assert indices == tuple(indices[0] + 4 * i + j for i in range(cards)
                                for j in (0, 1, 2, 1, 2, 3)), draw.eventId
        state = tiles.setdefault(tile, {"origin": tile[2:4], "clustered": bool(kind & 1),
                                        "bin_mask": None if kind < 2 else 0, "density": density,
                                        "size": u[7][:2], "corner_heights": u[4],
                                        "center_height": u[7][3],
                                        "top_colors": [u[i][:3] for i in (8, 10, 11, 13)],
                                        "bottom_colors": [u[i][:3] for i in (12, 14, 15, 16)]})
        assert state["clustered"] == bool(kind & 1) and state["density"] == density
        assert tile[:2] == (10.0, 10.0)
        if 0.0 < density < 1.0:
            # RPX distance is quantized before the FOV-scaled density ramp.
            scale = 0.46631 * abs(u[22][1])
            distance_code = (46.0 - 35.0 * density) * scale * 65535.0 / 1000.0
            integer = round(distance_code)
            assert abs(distance_code - integer) < 0.001, (draw.eventId, distance_code)
            distance_codes[tile] = integer
        if kind < 2:
            assert start == 0 and cards == 576 and density == 1.0, draw.eventId
            full += 1
            continue
        bin_start = 0
        for bucket, count in enumerate(bin_counts[kind - 2]):
            if count and bin_start == start:
                assert cards == int(count * density), (draw.eventId, cards, count, density)
                assert state["bin_mask"] & (1 << bucket) == 0
                state["bin_mask"] |= 1 << bucket
                break
            bin_start += count
        else:
            raise AssertionError((draw.eventId, start, bin_start))
        matched += 1
    expected = (1, 165, 20, 18) if FRAME == 142924 else (1, 188, 22, 19)
    assert (full, matched, len(tiles), len(distance_codes)) == expected
    fixture = os.environ.get("BOTW_CROSS_CARD_FIXTURE")
    if fixture:
        Path(fixture).write_text(json.dumps(
            {"wind": wind, "near_fade": near_fade, "tiles": list(tiles.values())}, indent=2))
    return {"full_template_draws": full, "density_scaled_bin_draws": matched, "tiles": len(tiles),
            "partial_density_distance_codes": [
                {"origin": tile[2:4], "distance_code": value}
                for tile, value in distance_codes.items()]}


def report(replay, event, baked):
    draw = find_draw(replay.GetRootActions(), event)
    replay.SetFrameEvent(event, True)
    pipeline = replay.GetPipelineState()
    attribute, = (attribute for attribute in pipeline.GetVertexInputs() if attribute.used)
    vertex = pipeline.GetVBuffers()[attribute.vertexBuffer]
    index = pipeline.GetIBuffer()
    assert vertex.byteStride == 4 and index.byteStride == 2
    indices = replay.GetBufferData(index.resourceId, index.byteOffset + draw.indexOffset * 2,
                                   draw.numIndices * 2)
    indices = struct.unpack(f"<{draw.numIndices}H", bytes(indices))
    first, last = min(indices), max(indices)
    packed = replay.GetBufferData(vertex.resourceId,
                                  vertex.byteOffset + (draw.baseVertex + first) * 4
                                  + attribute.byteOffset, (last - first + 1) * 4)
    stage = rd.ShaderStage.Pixel
    surface, = pipeline.GetReadOnlyResources(stage)
    texture = next(t for t in replay.GetTextures() if t.resourceId == surface.descriptor.resource)
    assert (texture.width, texture.height, texture.format.Name()) == (256, 128, "BC3_SRGB")
    native = bytes(replay.GetTextureData(texture.resourceId, rd.Subresource(0, 0, 0)))
    vs = pipeline.GetConstantBlocks(rd.ShaderStage.Vertex)[0].descriptor
    ps = pipeline.GetConstantBlocks(stage)[0].descriptor
    tile = struct.unpack("<4f", bytes(replay.GetBufferData(vs.resource, vs.byteOffset + 16, 16)))
    alpha, = struct.unpack("<f", bytes(replay.GetBufferData(ps.resource, ps.byteOffset + 16, 4)))
    assert len(indices) % 6 == 0
    quads = sum(tuple(v - group[0] for v in group) == (0, 1, 2, 1, 2, 3)
                for group in (indices[i:i + 6] for i in range(0, len(indices), 6)))
    card_stats = None
    if 6 * quads == len(indices):
        packed = bytes(packed)
        base_xz = lambda ix: struct.unpack_from("2B", packed, 4 * (ix - first))
        widths = []
        centres = []
        uv_types = Counter()
        for start in range(0, len(indices), 6):
            i = indices[start]
            a, b = base_xz(i), base_xz(i + 1)
            widths.append(math.hypot(2 * (b[0] - a[0]) / 255 * tile[0],
                                     2 * (b[1] - a[1]) / 255 * tile[1]))
            centres.append(((a[0] + b[0]) / 255 - 0.5, (a[1] + b[1]) / 255 - 0.5))
            uv_types[tuple(struct.unpack_from("2B", packed, 4 * (i + v - first) + 2)
                           for v in range(4))] += 1
        occupants = Counter((math.floor(x*24), math.floor(z*24)) for x, z in centres)
        card_stats = {
            "xz_normalized_bounds": [[min(axis), max(axis)] for axis in zip(*centres)],
            "occupied_24_grid_cells": len(occupants),
            "outside_24_grid": sum(n for (x, z), n in occupants.items() if not 0 <= x < 24 or not 0 <= z < 24),
            "24_grid_cell_occupancy": dict(Counter(occupants.values())),
            "median_card_width_m": sorted(widths)[len(widths)//2],
            "min_max_card_width_m": [min(widths), max(widths)],
            "uv_patterns": [{"uv": uv, "cards": count} for uv, count in uv_types.most_common()],
        }
    return {"event": event, "pipeline": str(pipeline.GetGraphicsPipelineObject()),
            "index_count": len(indices), "vertices": len(set(indices)),
            "base_vertex": draw.baseVertex,
            "index_range": [first, last],
            "buffer_vertex_range": [draw.baseVertex + first, draw.baseVertex + last],
            "four_vertex_quads": quads, "tile_scale_xz_origin_xz": tile, "alpha_ref": alpha,
            "first_quad_packed_xz_uv": list(struct.iter_unpack("4B", bytes(packed[:16]))),
            "texture_alpha_comparison": texture_match(native, baked), "card_stats": card_stats}


def verify_authored_atlas(replay, baked):
    replay.SetFrameEvent(REFERENCE_EVENT, True)
    surface, = replay.GetPipelineState().GetReadOnlyResources(rd.ShaderStage.Pixel)
    resource = surface.descriptor.resource
    texture = next(t for t in replay.GetTextures() if t.resourceId == resource)
    width, height = struct.unpack_from("<II", baked, 20)
    count, compression = struct.unpack_from("<II", baked, 40)
    assert (width, height, count, compression) == (256, 128, texture.mips, 0)
    sizes = []
    for level in range(count):
        offset, length, _ = struct.unpack_from("<QQQ", baked, 80 + 24 * level)
        native = bytes(replay.GetTextureData(resource, rd.Subresource(level, 0, 0)))
        assert native == baked[offset:offset + length], (level, len(native), length)
        sizes.append(length)
    return {"identical_mips": count, "bytes_per_mip": sizes}


with (OUT / (STEM + ".log")).open("w", buffering=1) as log:
    sys.stdout = sys.stderr = log
    capture = rd.OpenCaptureFile()
    replay = None
    try:
        assert capture.OpenFile(str(NATIVE), "", None) == rd.ResultCode.Succeeded
        status, replay = capture.OpenCapture(rd.ReplayOptions(), None)
        assert status == rd.ResultCode.Succeeded
        layout = verify_templates(replay)
        result = {"cpu_layout": layout,
                  "index_prefixes": verify_index_prefixes(replay, layout["morton_bin_counts"])}
        assets = Path(os.environ.get("BOTW_CROSS_CARD_ASSETS", str(OUT / "active-flags-assets")))
        if FRAME == 4188:
            baked = (assets / "grass/tuft.ktx2").read_bytes()
            blocker = report(replay, 4621, baked)
            neighbor = report(replay, 4588, baked)
            assert blocker["pipeline"] == neighbor["pipeline"]
            result.update(blocker_draw=blocker, neighbor_single_draw=neighbor)
        atlas = assets / "grass/cross-card.ktx2"
        if atlas.exists():
            result["authored_atlas"] = verify_authored_atlas(replay, atlas.read_bytes())
        (OUT / (STEM + ".json")).write_text(json.dumps(result, indent=2))
        print(result)
    except Exception:
        traceback.print_exc()
        sys.exit(1)
    finally:
        if replay:
            replay.Shutdown()
        capture.Shutdown()
    sys.exit(0)

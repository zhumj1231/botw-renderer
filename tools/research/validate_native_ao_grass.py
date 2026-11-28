"""Identify the grass draw that owns the AO blocker in Wii U frame 4188.

Run in RenderDoc Python with BOTW_DAY_NIGHT_DIR and BOTW_FOG_OUT.
The comparison directory must contain active-flags-assets/grass/tuft.ktx2.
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
NATIVE = next(Path(os.environ["BOTW_DAY_NIGHT_DIR"]).glob("*frame4188.rdc"))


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
            "four_vertex_quads": quads, "tile_scale_xz_origin_xz": tile, "alpha_ref": alpha,
            "first_quad_packed_xz_uv": list(struct.iter_unpack("4B", bytes(packed[:16]))),
            "texture_alpha_comparison": texture_match(native, baked), "card_stats": card_stats}


with (OUT / "ao-native-grass-input.log").open("w", buffering=1) as log:
    sys.stdout = sys.stderr = log
    capture = rd.OpenCaptureFile()
    replay = None
    try:
        assert capture.OpenFile(str(NATIVE), "", None) == rd.ResultCode.Succeeded
        status, replay = capture.OpenCapture(rd.ReplayOptions(), None)
        assert status == rd.ResultCode.Succeeded
        baked = (OUT / "active-flags-assets/grass/tuft.ktx2").read_bytes()
        blocker = report(replay, 4621, baked)
        neighbor = report(replay, 4588, baked)
        assert blocker["pipeline"] == neighbor["pipeline"]
        result = {"blocker_draw": blocker, "neighbor_single_draw": neighbor}
        (OUT / "ao-native-grass-input.json").write_text(json.dumps(result, indent=2))
        print(result)
    except Exception:
        traceback.print_exc()
        sys.exit(1)
    finally:
        if replay:
            replay.Shutdown()
        capture.Shutdown()
    sys.exit(0)

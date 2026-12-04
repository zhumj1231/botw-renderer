"""Verify the JP v208 CPU chain for the cubemap reference point."""

import argparse
import json
from pathlib import Path

from verify_grass_scatter_rpx import parse_sections, read_at


def audit(sections):
    checkpoints = {
        0x03407484: 0x484A0CB5,  # construct the per-view reference wrapper
        0x03407488: 0x907D0434,  # store it at KSys + 0x434
        0x038A8598: 0x483C7759,  # measure the active LookAtCamera segment
        0x038A85A8: 0x483C78B5,  # copy its view matrix
        0x038A85B4: 0x483C79C1,  # invert into the adjacent matrix
        0x038A8608: 0x483C7A65,  # build a local-Z translation
        0x038A8618: 0x483C7879,  # apply it to the inverse view
        0x038A8650: 0xD01E0060,
        0x038A8658: 0xD1BE0064,
        0x038A8660: 0xD19E0068,  # write the reference XYZ
        0x033FF5F0: 0x817E0434,
        0x033FF5F4: 0x814B0008,  # load the first view record
        0x033FF614: 0xED29582A,  # add the configurable Y offset
        0x033FF698: 0x482976AD,  # optional ground-height query
        0x033FF6C4: 0xD161000C,  # store the raised Y if the query passes
        0x033FF780: 0x484C3165,  # dispatch the cube capture update
        0x038C2A70: 0x481C7C6D,
        0x038C2A80: 0x481C7C5D,  # reseed both cube buffers on the reset path
    }
    for address, expected in checkpoints.items():
        actual, = read_at(sections, ">I", address)
        if actual != expected:
            raise ValueError(f"{address:#010x}: expected {expected:#010x}, got {actual:#010x}")

    constants = {
        "translation_xy": (0x10330510, 0.0),
        "ground_clearance_metres": (0x102BFD10, 0.5),
        "default_y_offset_metres": (0x102BFD24, 0.0),
        "restart_weight": (0x10332214, 3.0),
        "snap_weight_threshold": (0x103321FC, 1.0),
    }
    values = {}
    for key, (address, expected) in constants.items():
        actual, = read_at(sections, ">f", address)
        if actual != expected:
            raise ValueError(f"{address:#010x}: expected {expected}, got {actual}")
        values[key] = actual

    return {"checked_instructions": len(checkpoints), "constants": values}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rpx", type=Path, help="U-King.rpx from the local JP v208 update")
    args = parser.parse_args()
    print(json.dumps(audit(parse_sections(args.rpx.read_bytes())), indent=2))

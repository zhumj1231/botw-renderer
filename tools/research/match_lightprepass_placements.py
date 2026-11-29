"""Match decoded LightPrePass centers to local baked actor placements.

Pass a report from validate_lightprepass_draw.py and the RON map cell.
The map-cell match is in XZ so the Y difference can be checked against
the model's authored locator transform. Alternatively use --live-locators
to compare the complete streamed model-to-world locators in XYZ.
"""
from __future__ import print_function

import argparse
import io
import json
import math
import re
import struct


def read_actors(path, name_filter):
    with io.open(path, encoding="utf-8") as source:
        names_section, actors_section = source.read().split("actors: [", 1)
    names = [json.loads(name) for name in re.findall(r'"(?:[^"\\]|\\.)*"', names_section)]
    fields = re.compile(
        r"name:\s*(\d+),\s*hash_id:\s*(\d+),"
        r"\s*translate:\s*\(([^)]*)\),\s*rotate:\s*\(([^)]*)\),"
        r"\s*scale:\s*\(([^)]*)\),"
    )
    for index, hash_id, xyz, _, scale in fields.findall(actors_section):
        name = names[int(index)]
        if not name_filter or name_filter in name:
            yield {"name": name, "hash_id": int(hash_id),
                   "translation": [float(value) for value in xyz.split(",")],
                   "scale": [float(value) for value in scale.split(",")]}


def match(records, actors, max_xz):
    for record in records:
        x, y, z = record["light_position_world"]
        nearby = []
        for actor in actors:
            ax, ay, az = actor["translation"]
            distance = math.hypot(x - ax, z - az)
            if distance <= max_xz:
                nearby.append((distance, abs(y - ay), actor["hash_id"], actor))
        if not nearby:
            continue
        distance, _, _, actor = min(nearby)
        scale = actor["scale"][1]
        delta_y = y - actor["translation"][1]
        yield {"event": record["event"], "actor": actor["name"], "hash_id": actor["hash_id"],
               "xz_error_m": distance, "y_offset_m": delta_y,
               "unscaled_y_offset_m": delta_y / scale if scale else None}


def match_live(records, audit, limit, name_filter):
    locators = [
        (index, entry) for index, entry in enumerate(audit["locators"])
        if entry["profile_match"]["status"] == "matched"
        and (not name_filter or name_filter in entry["actor"])
    ]
    if not locators:
        return
    for record in records:
        centre = record["light_position_world"]
        error, index = min(
            (math.sqrt(sum((a - b) ** 2 for a, b in zip(
                centre, entry["world_from_locator"][12:15]))), index)
            for index, entry in locators
        )
        if error > limit:
            continue
        locator = audit["locators"][index]
        remapped = record["all_remapped_words"]
        # Slots exported from the audited variant-102 shader capture.
        point_range, inverse_radius_sq, distance_cap, _ = struct.unpack(
            "<4f", struct.pack("<4I", *remapped[9]))
        rgb_radius = struct.unpack("<4f", struct.pack("<4I", *remapped[5]))
        luma = sum(weight * color for weight, color in zip(
            (0.298912, 0.586611, 0.114478), rgb_radius))
        radial_cutoff = 1.0 / math.sqrt(inverse_radius_sq)
        yield {
            "event": record["event"],
            "locator_index": index,
            "actor": locator["actor"],
            "model": locator["model"],
            "locator": locator["locator"],
            "xyz_error_m": error,
            "authored_intensity": locator["profile_match"]["profile"]["authored"]["intensity"],
            "range_m": point_range,
            "radial_cutoff_m": radial_cutoff,
            "distance_cap_m": distance_cap,
            "rgb_radius": rgb_radius,
            "luminance_times_inverse_range_sq": luma * inverse_radius_sq,
            "capped_range_error_m": abs(point_range - min(radial_cutoff, distance_cap)),
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report")
    parser.add_argument("cell", nargs="?")
    parser.add_argument("--actor-name-contains")
    parser.add_argument("--max-xz-m", type=float, default=0.001)
    parser.add_argument("--live-locators")
    parser.add_argument("--max-xyz-m", type=float, default=0.001)
    args = parser.parse_args()
    if bool(args.cell) == bool(args.live_locators):
        parser.error("supply a map cell or --live-locators")
    with io.open(args.report, encoding="utf-8") as source:
        report = json.load(source)
    key = "variant_102_light_records" if "variant_102_light_records" in report else "same_shader_uniforms"
    if args.live_locators:
        if key != "variant_102_light_records":
            parser.error("--live-locators requires a variant-102 inventory")
        with io.open(args.live_locators, encoding="utf-8") as source:
            audit = json.load(source)
        results = list(match_live(report[key], audit, args.max_xyz_m, args.actor_name_contains))
        unique = len({row["locator_index"] for row in results})
        print(json.dumps({"records": len(report[key]), "unique_live_locators": unique,
                          "matches": results}, indent=2))
    else:
        actors = list(read_actors(args.cell, args.actor_name_contains))
        results = list(match(report[key], actors, args.max_xz_m))
        print(json.dumps({"records": len(report[key]), "matches": results}, indent=2))

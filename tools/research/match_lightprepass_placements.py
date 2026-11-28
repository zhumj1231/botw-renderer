"""Match decoded LightPrePass centers to local baked actor placements.

Pass a report from validate_lightprepass_draw.py and the RON map cell.
The match is in XZ so the Y difference can be checked against the
model's authored locator transform.
"""
from __future__ import print_function

import argparse
import io
import json
import math
import re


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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report")
    parser.add_argument("cell")
    parser.add_argument("--actor-name-contains")
    parser.add_argument("--max-xz-m", type=float, default=0.001)
    args = parser.parse_args()
    with io.open(args.report, encoding="utf-8") as source:
        report = json.load(source)
    key = "variant_102_light_records" if "variant_102_light_records" in report else "same_shader_uniforms"
    actors = list(read_actors(args.cell, args.actor_name_contains))
    results = list(match(report[key], actors, args.max_xz_m))
    print(json.dumps({"records": len(report[key]), "matches": results}, indent=2))

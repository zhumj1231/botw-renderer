"""Bake per-locator 3×3 point-light ray cubes from local Wii U scene collision."""

import argparse
from functools import lru_cache
import json
from pathlib import Path
import re

import numpy as np

from validate_terrain_collision_rays import StaticCompound, TerrainCollision, cube_directions, dot, sub


CAP = 20.0
DIRECTIONS = np.asarray(list(cube_directions()), dtype=np.float64)
PLACEMENT_ID = re.compile(r"^\s*hash_id:\s*(\d+),", re.MULTILINE)


def cells_hashes(paths):
    hashes = set()
    for path in paths:
        found = {int(value) for value in PLACEMENT_ID.findall(path.read_text(encoding="utf-8"))}
        if not found:
            raise ValueError("no placement hashes in {}".format(path))
        hashes.update(found)
    return hashes


@lru_cache(maxsize=16)
def terrain_mesh(path):
    return TerrainCollision(path.read_bytes())


def local_terrain(triangle_root, center):
    # Wii U MainField collision meshes are 250 m XZ tiles from (-5000,-4000).
    corner = np.asarray(center)[[0, 2]]
    first = np.floor((corner - CAP + (5000, 4000)) / 250).astype(int)
    last = np.floor((corner + CAP + (5000, 4000)) / 250).astype(int)
    for z in range(first[1], last[1] + 1):
        for x in range(first[0], last[0] + 1):
            mesh = terrain_mesh(triangle_root / "{}-{}.shktmrb".format(x, z))
            expected_origin = (-5000.0 + 250.0 * x, -4000.0 + 250.0 * z)
            if (mesh.translation[0], mesh.translation[2]) != expected_origin:
                raise ValueError("unexpected terrain collision tile origin")
            axes = np.asarray(mesh.axes)
            probe = tuple(dot(axis, sub(center, mesh.translation)) for axis in mesh.axes)
            triangles = np.asarray(list(mesh.nearby_triangles(probe, CAP)), dtype=np.float64)
            if triangles.size:
                yield triangles @ axes + np.asarray(mesh.translation)


def trace_distances(center, triangles, front_only, distances):
    if not len(triangles):
        return
    a, b, c = np.moveaxis(triangles, 1, 0)
    edge1, edge2 = b - a, c - a
    shift = np.asarray(center) - a
    along = np.cross(shift, edge1)
    t_numerator = np.einsum("ij,ij->i", edge2, along)
    for index, direction in enumerate(DIRECTIONS):
        across = np.cross(direction, edge2)
        denominator = np.einsum("ij,ij->i", edge1, across)
        valid = (denominator > 1e-9) if front_only else (np.abs(denominator) >= 1e-9)
        denominator = np.where(valid, denominator, 1.0)
        u = np.einsum("ij,ij->i", shift, across) / denominator
        v = (along[:, 0] * direction[0] + along[:, 1] * direction[1] + along[:, 2] * direction[2]) / denominator
        t = t_numerator / denominator
        hits = valid & (u >= 0) & (v >= 0) & ((1 - u - v) >= 0) & (t >= .02) & (t <= distances[index])
        if hits.any():
            distances[index] = t[hits].min()


def bake(args):
    before = cells_hashes(args.before_story_cell)
    active = cells_hashes(args.active_story_cell)
    if not active <= before:
        raise ValueError("the active cell set must be a story-filtered subset of the unfiltered input")
    excluded = frozenset(before - active)
    audit = json.loads(args.audit.read_text(encoding="utf-8"))
    compounds = [StaticCompound(path.read_bytes()) for path in args.compound]
    lights = []
    keys = set()
    for locator in audit["locators"]:
        hash_id = locator["actor_hash"]
        match = locator["profile_match"]
        if hash_id not in active or match["status"] != "matched":
            continue
        rig = match["profile"]["authored"]
        if rig["light_type"] != 0 or rig["inner_radius"] > 0.01 or rig["intensity"] <= 0:
            continue
        names = ("actor_hash", "model_folder", "model", "locator")
        key = tuple(locator[name] for name in names)
        if key in keys:
            raise ValueError("duplicate audit locator {}".format(key))
        keys.add(key)
        center = locator["world_from_locator"][12:15]
        distances = np.full(54, CAP)
        for triangles in local_terrain(args.terrain_directory, center):
            trace_distances(center, triangles, False, distances)
        for compound in compounds:
            triangles = [triangle for triangle, _ in compound.nearby_triangles(center, CAP, excluded)]
            trace_distances(center, np.asarray(triangles, dtype=np.float64), True, distances)
        endpoints = np.vstack((center, np.asarray(center) + distances[:, None] * DIRECTIONS))
        lights.append(dict(
            zip(names, key),
            center=center,
            bounds_min=endpoints.min(axis=0).tolist(),
            bounds_max=endpoints.max(axis=0).tolist(),
            codes=np.floor(distances * 255 / CAP).astype(int).tolist(),
        ))
    if not lights:
        raise ValueError("no supported live sphere-light locators match the active cells")
    return {"version": 1, "cap": CAP, "excluded_actor_hashes": sorted(excluded), "lights": lights}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit", type=Path, help="renderer --locational-light-audit output")
    parser.add_argument("output", type=Path)
    parser.add_argument("--terrain-directory", type=Path, required=True)
    parser.add_argument("--compound", type=Path, action="append", required=True)
    parser.add_argument("--before-story-cell", type=Path, action="append", required=True)
    parser.add_argument("--active-story-cell", type=Path, action="append", required=True)
    args = parser.parse_args()
    if len(args.before_story_cell) != len(args.active_story_cell):
        parser.error("pass the same cell set from each scene state")
    if [path.name for path in args.before_story_cell] != [path.name for path in args.active_story_cell]:
        parser.error("pair each before-story cell with the corresponding active-story cell")
    if args.output.exists():
        parser.error("use a fresh output path")
    result = bake(args)
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print("baked {} probes with {} excluded placements".format(
        len(result["lights"]), len(result["excluded_actor_hashes"])))


if __name__ == "__main__":
    main()

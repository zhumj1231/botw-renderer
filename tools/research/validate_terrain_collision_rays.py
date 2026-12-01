#!/usr/bin/env python
"""Probe Wii U MainField terrain-collision meshes with a 3x3 ray cubemap."""

from __future__ import print_function

import argparse
import json
import math
import struct


def decompress_yaz0(data):
    if data[:4] != b"Yaz0":
        return data
    size = struct.unpack_from(">I", data, 4)[0]
    data = bytearray(data)
    out = bytearray()
    pos = 16
    while len(out) < size:
        flags = data[pos]
        pos += 1
        for shift in range(7, -1, -1):
            if flags & (1 << shift):
                out.append(data[pos])
                pos += 1
            else:
                a, b = data[pos:pos + 2]
                pos += 2
                count = a >> 4
                if count:
                    count += 2
                else:
                    count = data[pos] + 18
                    pos += 1
                source = len(out) - (((a & 15) << 8) | b) - 1
                if source < 0 or len(out) + count > size:
                    raise ValueError("invalid Yaz0 back reference")
                for i in range(count):
                    out.append(out[source + i])
            if len(out) == size:
                break
    return bytes(out)


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


class TerrainCollision(object):
    """Read only the Wii U terrain packfile layout and compressed triangle primitives."""

    def __init__(self, data):
        self.data = decompress_yaz0(data)
        if (self.data[:8] != b"\x57\xe0\xe0\x57\x10\xc0\xc0\x10"
                or self.data[16:20] != b"\x04\x00\x00\x01"
                or self.data[40:54] != b"hk_2014.2.0-r1"
                or self.uints(12, 1) != (11,)
                or self.uints(20, 1) != (3,)):
            raise ValueError("expected Wii U hk_2014.2.0-r1 packfile version 11")
        classes, _, base = [self.uints(0x50 + 0x40 * n + 20, 1)[0]
                            for n in range(3)]
        _, local, global_, virtual, exports, _, end = self.uints(0xd0 + 20, 7)
        if not (local <= global_ <= virtual <= exports <= end <= len(self.data) - base):
            raise ValueError("invalid Havok section bounds")
        fixups = {}
        for offset in range(base + local, base + global_ - 7, 8):
            source, target = self.uints(offset, 2)
            if source != 0xffffffff:
                fixups[base + source] = base + target
        objects = {}
        for offset in range(base + virtual, base + exports - 11, 12):
            source, section, name = self.uints(offset, 3)
            if source == 0xffffffff:
                break
            if section != 0:
                raise ValueError("virtual fixup points outside the class section")
            name_at = classes + name
            key = self.data[name_at:self.data.index(b"\0", name_at)]
            if key in objects:
                raise ValueError("expected a single terrain object of class %r" % key)
            objects[key] = base + source
        body = objects[b"hkpRigidBody"]
        shape = objects[b"hkpBvCompressedMeshShape"]
        self.axes = [self.floats(body + 0xf0 + 16 * axis, 3) for axis in range(3)]
        self.translation = self.floats(body + 0x120, 3)
        self.init_mesh(shape, fixups)

    def init_mesh(self, shape, fixups):
        self.domain_min = self.floats(shape + 0x60, 3)
        self.domain_span = sub(self.floats(shape + 0x70, 3), self.domain_min)
        self.sections = fixups[shape + 0x8c]
        self.section_count = self.uints(shape + 0x90, 1)[0]
        self.primitives = fixups[shape + 0x98]
        self.shared_indices = fixups.get(shape + 0xa4)
        self.packed_vertices = fixups.get(shape + 0xb0)
        self.shared_vertices = fixups.get(shape + 0xbc)

    def uints(self, at, count):
        return struct.unpack_from(">%dI" % count, self.data, at)

    def floats(self, at, count):
        return struct.unpack_from(">%df" % count, self.data, at)

    def vertex(self, index, num_packed, first_packed, first_shared, codec):
        if index < num_packed:
            packed = self.uints(self.packed_vertices + 4 * (first_packed + index), 1)[0]
            codes = (packed & 0x7ff, (packed >> 11) & 0x7ff, packed >> 22)
            return tuple(o + s * code for o, s, code in zip(codec[:3], codec[3:], codes))
        index_at = self.shared_indices + 2 * (first_shared + index - num_packed)
        shared_index = struct.unpack_from(">H", self.data, index_at)[0]
        shared = struct.unpack_from(">Q", self.data, self.shared_vertices + 8 * shared_index)[0]
        fractions = ((shared & 0x1fffff) / 2097151.0,
                     ((shared >> 21) & 0x1fffff) / 2097151.0,
                     (shared >> 42) / 4194303.0)
        return tuple(lo + span * value for lo, span, value in
                     zip(self.domain_min, self.domain_span, fractions))

    def nearby_triangles(self, local_center, cap):
        for section_index in range(self.section_count):
            section = self.sections + section_index * 0x60
            lower = self.floats(section + 0x10, 3)
            upper = self.floats(section + 0x20, 3)
            if any(lo > c + cap or hi < c - cap for lo, hi, c in
                   zip(lower, upper, local_center)):
                continue
            codec = self.floats(section + 0x30, 6)
            first_packed, shared, primitives = self.uints(section + 0x48, 3)
            num_packed = shared & 255
            num_shared = (self.uints(section + 0x58, 1)[0] >> 16) & 255
            first_primitive = primitives >> 8
            for primitive in range(first_primitive, first_primitive + (primitives & 255)):
                ids = struct.unpack_from(">4B", self.data, self.primitives + 4 * primitive)
                # Terrain triangles repeat their final index. Custom primitive
                # encodings are outside the terrain triangle probe.
                if len(set(ids)) < 3 or max(ids) >= num_packed + num_shared:
                    continue
                a, b, c, d = [self.vertex(i, num_packed, first_packed, shared >> 8, codec)
                              for i in ids]
                yield a, b, c
                if c != d:
                    yield a, c, d



def add(a, b):
    return tuple(x + y for x, y in zip(a, b))


def scale(v, s):
    return tuple(x * s for x in v)


def rotate(v, q):
    t = scale(cross(q[:3], v), 2)
    return add(add(v, scale(t, q[3])), cross(q[:3], t))


class StaticCompound(object):
    """Read the placed Ground and GroundSmooth compressed mesh instances."""

    def __init__(self, data):
        self.data = decompress_yaz0(data)
        first_data, local, global_ = self.uints(0xc0 + 20, 3)
        first_fixups = self.local_fixups(first_data, local, global_)
        self.actor_start = first_data + first_fixups[4]
        self.shape_start = first_data + first_fixups[0x10]
        self.shape_count = self.uints(first_data + 0x14, 1)[0]
        body_pack = self.uints(first_data, 1)[0]
        class_offset = body_pack + self.uints(body_pack + 0x64, 1)[0]
        section, local, global_, virtual, exports = self.uints(body_pack + 0xe4, 5)
        self.base = body_pack + section
        self.local = self.local_fixups(self.base, local, global_)
        self.global_ = {}
        for at in range(self.base + global_, self.base + virtual - 11, 12):
            source, section, target = self.uints(at, 3)
            if source != 0xffffffff and section == 2:
                self.global_[source] = target
        self.objects = {}
        for at in range(self.base + virtual, self.base + exports - 11, 12):
            source, section, name = self.uints(at, 3)
            if source != 0xffffffff and section == 0:
                at = class_offset + name
                self.objects[source] = self.data[at:self.data.index(b"\0", at)]

    def local_fixups(self, base, local, global_):
        result = {}
        for at in range(base + local, base + global_ - 7, 8):
            source, target = self.uints(at, 2)
            if source != 0xffffffff:
                result[source] = target
        return result

    def uints(self, at, count):
        return struct.unpack_from(">%dI" % count, self.data, at)

    def floats(self, at, count):
        return struct.unpack_from(">%df" % count, self.data, self.base + at)

    def nearby_triangles(self, center, cap, excluded_actors=()):
        for body, body_type in sorted(self.objects.items()):
            if body_type != b"hkpRigidBody":
                continue
            group = self.global_.get(body + 0x10)
            if self.objects.get(group) != b"hkpStaticCompoundShape":
                continue
            axes = [self.floats(body + 0xf0 + 16 * axis, 3) for axis in range(3)]
            origin = self.floats(body + 0x120, 3)
            body_center = tuple(dot(axis, sub(center, origin)) for axis in axes)
            lower = self.floats(group + 0x50, 3)
            upper = self.floats(group + 0x60, 3)
            if not overlaps(lower, upper, body_center, cap):
                continue
            instance_start = self.local[group + 0x20]
            count = self.uints(self.base + group + 0x24, 1)[0]
            for instance in range(count):
                at = instance_start + 0x40 * instance
                shape_info = self.uints(self.base + at + 0x3c, 1)[0]
                if shape_info >= self.shape_count:
                    continue
                actor, instance_id, layer = self.uints(self.shape_start + 12 * shape_info, 3)
                # BodyLayerType Ground/Smooth are 0/1, distinct from contact layer 8/9.
                if instance_id != instance or layer >> 16 not in (0, 1):
                    continue
                shape = self.global_.get(at + 0x30)
                if self.objects.get(shape) != b"hkpBvCompressedMeshShape":
                    continue
                translate = self.floats(at, 3)
                quat = self.floats(at + 0x10, 4)
                scales = self.floats(at + 0x20, 3)
                min_scale = min(abs(s) for s in scales)
                if min_scale == 0:
                    continue
                inverse_quat = tuple(-x for x in quat[:3]) + (quat[3],)
                local_center = tuple(v / s for v, s in
                                     zip(rotate(sub(body_center, translate), inverse_quat), scales))
                local_cap = cap / min_scale
                lower = self.floats(shape + 0x60, 3)
                upper = self.floats(shape + 0x70, 3)
                if not overlaps(lower, upper, local_center, local_cap):
                    continue
                hash_id = self.uints(self.actor_start + 16 * actor, 1)[0]
                if hash_id in excluded_actors:
                    continue
                absolute_fixups = {self.base + shape + field: self.base + target
                                   for field in (0x8c, 0x98, 0xa4, 0xb0, 0xbc)
                                   for target in [self.local.get(shape + field)]
                                   if target is not None}
                mesh = TerrainCollision.__new__(TerrainCollision)
                mesh.data = self.data
                mesh.init_mesh(self.base + shape, absolute_fixups)
                owner = {"actor_hash": hash_id, "instance": instance, "body_layer": layer >> 16}
                for tri in mesh.nearby_triangles(local_center, local_cap):
                    posed = []
                    for point in tri:
                        point = rotate(tuple(x * s for x, s in zip(point, scales)), quat)
                        point = add(point, translate)
                        world = origin
                        for axis, weight in zip(axes, point):
                            world = add(world, scale(axis, weight))
                        posed.append(world)
                    yield posed, owner


def overlaps(lower, upper, center, cap):
    return all(lo <= c + cap and hi >= c - cap for lo, hi, c in zip(lower, upper, center))


def ray_distance(center, direction, triangle, bias, cap, front_only=False):
    a, b, c = triangle
    edge1, edge2 = sub(b, a), sub(c, a)
    across = cross(direction, edge2)
    den = dot(edge1, across)
    if abs(den) < 1e-9 or (front_only and den <= 0):
        return None
    offset = sub(center, a)
    u = dot(offset, across) / den
    along = cross(offset, edge1)
    v = dot(direction, along) / den
    if min(u, v, 1 - u - v) < 0:
        return None
    dist = dot(edge2, along) / den
    return dist if bias <= dist <= cap else None


def cube_directions():
    for face in range(6):
        for t in (-2.0 / 3, 0.0, 2.0 / 3):
            for s in (-2.0 / 3, 0.0, 2.0 / 3):
                direction = ((1, -t, -s), (-1, -t, s), (s, 1, t),
                             (s, -1, -t), (s, -t, 1), (-s, -t, -1))[face]
                length = math.sqrt(dot(direction, direction))
                yield tuple(x / length for x in direction)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("terrain", help="local Wii U .shktmrb file")
    parser.add_argument("--center", type=float, nargs=3, required=True,
                        metavar=("X", "Y", "Z"))
    parser.add_argument("--compound", action="append", default=[],
                        help="optional local Wii U .shksc static compound")
    parser.add_argument("--exclude-actor-hash", action="append", type=int, default=[],
                        help="authored actor hash whose conditional Delete link is active")
    parser.add_argument("--reference-cube", help="optional 54-byte reference R8 cube")
    parser.add_argument("--cap", type=float, default=20.0)
    parser.add_argument("--bias", type=float, default=0.02,
                        help="distance from center where the collision ray starts")
    parser.add_argument("--expected-down", type=float,
                        help="optional vertical-hit regression distance in meters")
    parser.add_argument("--tolerance", type=float, default=0.002)
    args = parser.parse_args()
    if not 0 <= args.bias < args.cap or not args.tolerance >= 0:
        parser.error("expected 0 <= bias < cap and nonnegative tolerance")
    with open(args.terrain, "rb") as source:
        mesh = TerrainCollision(source.read())
    center = tuple(dot(axis, sub(args.center, mesh.translation)) for axis in mesh.axes)
    triangles = list(mesh.nearby_triangles(center, args.cap))
    static_triangles = []
    for path in args.compound:
        with open(path, "rb") as source:
            compound = StaticCompound(source.read())
        static_triangles.extend(compound.nearby_triangles(
            args.center, args.cap, frozenset(args.exclude_actor_hash),
        ))
    distances, owners = [], []
    for world_direction in cube_directions():
        direction = tuple(dot(axis, world_direction) for axis in mesh.axes)
        hits = (ray_distance(center, direction, triangle, args.bias, args.cap)
                for triangle in triangles)
        nearest = min([dist for dist in hits if dist is not None] or [args.cap])
        owner = None
        for tri, source in static_triangles:
            distance = ray_distance(args.center, world_direction, tri, args.bias, nearest,
                                    front_only=True)
            if distance is not None and distance < nearest:
                nearest, owner = distance, source
        distances.append(nearest)
        owners.append(owner)
    down = distances[31]  # -Y face, middle texel
    codes = [int(255 * dist / args.cap) for dist in distances]
    endpoints = [add(args.center, scale(direction, distance))
                 for direction, distance in zip(cube_directions(), distances)]
    result = {
        "candidate_triangles": len(triangles),
        "hits": sum(dist < args.cap for dist in distances),
        "down_distance": down,
        "codes": codes,
        "static_triangles": len(static_triangles),
        "static_hit_sources": owners,
        "distances": distances,
        "bounds_min": [min(axis) for axis in zip(args.center, *endpoints)],
        "bounds_max": [max(axis) for axis in zip(args.center, *endpoints)],
    }
    if args.reference_cube:
        with open(args.reference_cube, "rb") as source:
            reference = bytearray(source.read())
        if len(reference) != len(codes):
            parser.error("--reference-cube must contain exactly 54 bytes")
        result["residuals"] = [
            {"ray": ray, "code": code, "reference": expected, "static_source": owners[ray]}
            for ray, (code, expected) in enumerate(zip(codes, reference)) if code != expected
        ]
    print(json.dumps(result, indent=2))
    if args.expected_down is not None and abs(down - args.expected_down) > args.tolerance:
        parser.exit(1, "vertical hit exceeds tolerance\n")


if __name__ == "__main__":
    main()

"""Compare the two fixed-pose FieldHaze_Plus particle reports by age."""

import argparse
import json
import math
import statistics
import struct
from pathlib import Path


MODULUS = 1 << 32
MULTIPLIER = 0x41C64E6D
INCREMENT = 0x3039
INVERSE = 0xEEB9EB65


def step(state):
    return (state * MULTIPLIER + INCREMENT) % MODULUS


def unit(state):
    return struct.unpack("<f", struct.pack("<f", state / MODULUS))[0]


def recover(random):
    center = round(random[0] * MODULUS)
    candidates = []
    # One float32 ULP over the [0, 1] conversion spans at most 256 u32s.
    for state in range(max(0, center - 256), min(MODULUS, center + 257)):
        s = state
        for value in random:
            if unit(s) != value:
                break
            s = step(s)
        else:
            candidates.append(state)
    state, = candidates
    return state


def rewind(state, count):
    for _ in range(count):
        state = ((state - INCREMENT) * INVERSE) % MODULUS
    return state


def particles(path):
    return sorted(json.loads(path.read_text())["particle_ages"]["live_particles"],
                  key=lambda row: row["age"], reverse=True)


def stats(values):
    return {"mean": statistics.mean(values), "median": statistics.median(values), "max": max(values)}


def xz(v):
    return v[0], v[2]


def compare(native, viewer):
    assert native and [r["age"] for r in native] == [r["age"] for r in viewer], "age cohorts differ"
    a, b = ([recover(r["random"]) for r in rows] for rows in (native, viewer))
    angle = [2 * math.pi * unit(rewind(s, 6)) - math.pi for s in a]
    radius = [15 * math.sqrt(unit(rewind(s, 5))) for s in a]
    reconstructed = [(r * math.sin(t), r * math.cos(t)) for r, t in zip(radius, angle)]
    pairs = list(zip(native, viewer, strict=True))
    return {
        "live_particles": len(a),
        "oldest_native_lcg": hex(a[0]),
        "oldest_viewer_lcg": hex(b[0]),
        "exact_lcg_matches": sum(x == y for x, y in zip(a, b)),
        "native_14_step_transitions": sum(x == rewind(y, 14) for x, y in zip(a, a[1:])),
        "viewer_14_step_transitions": sum(x == rewind(y, 14) for x, y in zip(b, b[1:])),
        "native_reconstructed_birth_xz_error_m": stats([
            math.dist(xz(row["birth_position"]), pred) for row, pred in zip(native, reconstructed)
        ]),
        "native_birth_to_current_xz_displacement_m": stats([
            math.dist(xz(row["birth_position"]), xz(row["position"])) for row in native
        ]),
        "birth_matrix_max_abs_error": max(
            abs(x - y) for n, v in pairs for x, y in zip(n["birth_matrix"], v["birth_matrix"])
        ),
        "scale_max_abs_error": max(abs(x - y) for n, v in pairs for x, y in zip(n["scale"], v["scale"])),
        "current_position_error_m": stats([math.dist(n["position"], v["position"]) for n, v in pairs]),
        "current_xz_error_m": stats([math.dist(xz(n["position"]), xz(v["position"])) for n, v in pairs]),
        "current_y_error_m": stats([abs(n["position"][1] - v["position"][1]) for n, v in pairs]),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native", type=Path)
    parser.add_argument("viewer", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(particles(args.native), particles(args.viewer)), indent=2))

"""Convert a DrawTurf range report into a diagnostic renderer fixture.

The fixture references regenerated templates and baked terrain. It contains
native submission ranges and vertex uniforms, with no captured mesh data.
"""

import argparse
import json
from pathlib import Path


def make_fixture(draws, legacy_style):
    if not draws:
        raise ValueError("No DrawTurf submissions in the selected event range")

    tiles = []
    template = None
    summary_origin = None
    uniforms = draws[0]["uniforms"]
    for draw in draws:
        u = draw["uniforms"]
        block, first_vertex = divmod(draw["first_vertex"], 6400 * 3)
        if draw["size"] != [3.0, 3.0] or block not in range(4) or first_vertex % 3:
            raise ValueError("Invalid DrawTurf range at event {}".format(draw["eid"]))
        current_template = block % 2
        # The small summary covers 48 m at 0.375 m per texel.
        origin = [
            round((position - 48 * offset) / 0.375) * 0.375
            for position, offset in zip(draw["origin"], u[2][2:])
        ]
        if template is None:
            template = current_template
            summary_origin = origin
        if current_template != template or origin != summary_origin:
            raise ValueError("Fixture requires one template variant and summary origin")
        if any(u[i] != uniforms[i] for i in (0, 4, 7, 9)):
            raise ValueError("Fixture requires one camera and wind state")

        native_draw = {
            "first_triangle": first_vertex // 3,
            "morton_order": block >= 2,
            "length_focus_uv": u[6][2:],
        }
        if not legacy_style:
            native_draw["blade_dimensions"] = u[6][:2]
            native_draw["blade_colors"] = [u[11][:3], u[8][:3]]
        tiles.append({
            "origin": draw["origin"],
            "triangles": draw["triangles"],
            "native_draw": native_draw,
        })

    return {
        "tiles": tiles,
        "lean_xz": [0, 0],
        "native": {
            "template": template,
            "eye": uniforms[9][:3],
            "summary_origin": summary_origin,
            "length_focus_uv": uniforms[6][2:],
            "wind_strength": uniforms[0][0],
            "wind_phase": uniforms[0][3],
            "sample_directions_xz": [uniforms[0][1:3], uniforms[4][1:3]],
            "wind_basis": [uniforms[7][:2], uniforms[7][2:]],
            "base_color": uniforms[11][:3],
            "tip_color": uniforms[8][:3],
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--events", type=int, nargs=2, metavar=("FIRST", "LAST"), required=True)
    parser.add_argument("--legacy-style", action="store_true")
    args = parser.parse_args()
    first, last = args.events
    report = json.loads(args.report.read_text(encoding="utf-8"))
    draws = {draw["eid"]: draw for draw in report["tiles"] if first <= draw["eid"] <= last}
    fixture = make_fixture([draws[eid] for eid in sorted(draws)], args.legacy_style)
    args.output.write_text(json.dumps(fixture, indent=2) + "\n", encoding="utf-8")

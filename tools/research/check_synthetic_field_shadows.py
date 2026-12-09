from math import floor, isclose

MAP_SIZE = 64
WARP = (0.0, 1.0 / 256.0, 1.0 / 160.0)
BAKED_RGB = (0.5, 0.75, 1.0)


def saturate(value):
    return max(0.0, min(1.0, value))


def lerp(a, b, weight):
    return a + weight * (b - a)


def cascade_index(view_depth, first, second):
    return int(view_depth > first) + int(view_depth > second)


def project(world_position, warp):
    x, y, z = world_position
    w = 1.0 + warp * z
    return 0.5 + x / (8.0 * w), z / (160.0 * w), 0.5 - y / (8.0 * w)


def caster_depth(u, v, warp):
    denominator = 1.0 - 160.0 * warp * v
    if denominator <= 0.0:
        return 1.0
    z = 160.0 * v / denominator
    x = (u - 0.5) * 8.0 * (1.0 + warp * z)
    if -2.0 <= x < 0.0 and 5.0 <= z <= 130.0:
        return project((x, 2.0, z), warp)[2]
    return 1.0


def build_shadow_map(warp):
    return [
        [caster_depth((x + 0.5) / MAP_SIZE, (y + 0.5) / MAP_SIZE, warp)
         for x in range(MAP_SIZE)]
        for y in range(MAP_SIZE)
    ]


def compare_sample(depth_map, u, v, reference):
    x = u * MAP_SIZE - 0.5
    y = v * MAP_SIZE - 0.5
    x0, y0 = floor(x), floor(y)

    def compare(ix, iy):
        ix = max(0, min(MAP_SIZE - 1, ix))
        iy = max(0, min(MAP_SIZE - 1, iy))
        return float(reference <= depth_map[iy][ix])

    top = lerp(compare(x0, y0), compare(x0 + 1, y0), x - x0)
    bottom = lerp(compare(x0, y0 + 1), compare(x0 + 1, y0 + 1), x - x0)
    return lerp(top, bottom, y - y0)


def map_sample(shadow_maps, cascade, position, offsets):
    u, v, depth = project(position, WARP[cascade])
    reference = saturate(depth - 0.002 - 0.0005 * cascade)
    return sum(compare_sample(shadow_maps[cascade], u + du, v + dv, reference)
               for du, dv in offsets) / len(offsets)


def clock_weights(hour):
    if 5.5 <= hour < 19.5:
        center, width = 12.5, 7.0
    elif 19.5 <= hour < 22.085 or 2.0 <= hour < 3.085:
        return 0.0, 0.0, 1.0
    elif hour >= 22.085 or hour < 2.0:
        if hour < 2.0:
            hour += 24.0
        center, width = 24.042499542236328, 1.9575004577636719
    else:
        return 1.0, 0.0, 0.0

    red = saturate((center - hour) / width)
    blue = saturate((hour - center) / width)
    return red, 1.0 - (red + blue), blue


def baked_visibility(rgb, weights):
    irradiance = sum(channel * weight for channel, weight in zip(rgb, weights, strict=True))
    return irradiance ** 4


def field_visibility(shadow_maps, position, splits, baked, scale=1.0, depth_offset=0.0,
                     world_offset=0.0):
    _, _, z = position
    first, second, outer = splits
    cascade = cascade_index(z, first, second)
    dynamic_fade = saturate((z - (outer - 20.0)) / 20.0)
    raw = filtered = None
    dynamic = 1.0
    if dynamic_fade < 1.0:
        half_texel = 0.5 / MAP_SIZE
        taps = [(du, dv) for du in (-half_texel, half_texel)
                for dv in (-half_texel, half_texel)]
        raw = filtered = map_sample(shadow_maps, cascade, position, taps)
        if cascade > 0 and raw < 1.0:
            filtered *= map_sample(shadow_maps, cascade - 1, position, ((0.0, 0.0),))
        dynamic = lerp(filtered, 1.0, dynamic_fade)
    baked_fade = saturate((z - (outer - 40.0)) / 20.0)
    dynamic_mix = saturate(1.0 + world_offset - baked_fade)
    result = saturate(lerp(baked, dynamic, dynamic_mix) * scale + depth_offset)
    return cascade, raw, filtered, dynamic, result


def main():
    first, outer = 10.0, 120.0
    second = lerp(first, outer, 0.15)
    assert cascade_index(first, first, second) == 0
    assert cascade_index(first + 0.001, first, second) == 1
    assert cascade_index(second, first, second) == 1
    assert cascade_index(second + 0.001, first, second) == 2

    shadow_maps = [build_shadow_map(warp) for warp in WARP]
    baked = baked_visibility(BAKED_RGB, clock_weights(12.5))
    assert baked == 0.31640625
    assert baked_visibility(BAKED_RGB, clock_weights(16.0)) == 0.586181640625

    cases = (
        ("near shadow", (-1.0, 0.0, 10.0), 1.0, (0, 0.0, 0.0, 0.0, 0.0)),
        ("near lit", (1.0, 0.0, 10.0), 1.0, (0, 1.0, 1.0, 1.0, 1.0)),
        ("near edge", (0.0, 0.0, 10.0), 1.0, (0, 0.5, 0.5, 0.5, 0.5)),
        ("middle edge", (0.0, 0.0, 20.0), 1.0, (1, 0.5, 0.25, 0.25, 0.25)),
        ("baked transition", (-1.0, 0.0, 90.0), 1.0, (2, 0.0, 0.0, 0.0, 0.158203125)),
        ("dynamic fade", (-1.0, 0.0, 110.0), 1.0, (2, 0.0, 0.0, 0.5, 0.31640625)),
        ("beyond range", (-1.0, 0.0, 120.0), 1.0, (2, None, None, 1.0, 0.31640625)),
        ("scale after blend", (-1.0, 0.0, 90.0), 0.2, (2, 0.0, 0.0, 0.0, 0.031640625)),
    )
    print("case                 cascade  four taps  with previous  dynamic  final")
    for label, position, scale, expected in cases:
        values = field_visibility(shadow_maps, position, (first, second, outer), baked, scale)
        assert all(actual == target if target is None else
                   isclose(actual, target, rel_tol=0.0, abs_tol=1e-12)
                   for actual, target in zip(values, expected, strict=True)), (label, values, expected)
        i, raw, filtered, dynamic, result = values
        raw_label = "skip" if raw is None else f"{raw:.3f}"
        filtered_label = "skip" if filtered is None else f"{filtered:.3f}"
        print(f"{label:<21}{i:>7}{raw_label:>11}{filtered_label:>15}{dynamic:>9.3f}  {result:.9f}")


if __name__ == "__main__":
    main()

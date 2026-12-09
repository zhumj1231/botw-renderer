(() => {
  "use strict";

  const MAP_SIZE = 64;
  const WARP = [0, 1 / 256, 1 / 160];
  const BAKED_RGB = [0.5, 0.75, 1];
  const CASTER = { xMin: -2, xMax: 0, y: 2, zMin: 5, zMax: 130 };
  const SPLITS = [10, 26.5, 120];
  const CASES = [
    { key: "near-shadow", label: "Near shadow", x: -1, z: 10, scale: 1, expected: 0 },
    { key: "near-lit", label: "Near lit", x: 1, z: 10, scale: 1, expected: 1 },
    { key: "near-edge", label: "Near edge", x: 0, z: 10, scale: 1, expected: 0.5 },
    { key: "middle-edge", label: "Middle edge", x: 0, z: 20, scale: 1, expected: 0.25 },
    { key: "baked-transition", label: "Baked transition", x: -1, z: 90, scale: 1, expected: 0.158203125 },
    { key: "dynamic-fade", label: "Dynamic fade", x: -1, z: 110, scale: 1, expected: 0.31640625 },
    { key: "beyond-range", label: "Beyond range", x: -1, z: 120, scale: 1, expected: 0.31640625 },
    { key: "scale-after-blend", label: "Scale after blend", x: -1, z: 90, scale: 0.2, expected: 0.031640625 },
  ];
  const HALF_TEXEL = 0.5 / MAP_SIZE;
  const TAPS = [-HALF_TEXEL, HALF_TEXEL].flatMap(du =>
    [-HALF_TEXEL, HALF_TEXEL].map(dv => [du, dv]));

  const sat = value => Math.max(0, Math.min(1, value));
  const lerp = (a, b, w) => a + (b - a) * w;
  const cascadeIndex = z => Number(z > SPLITS[0]) + Number(z > SPLITS[1]);

  function project(x, y, z, cascade) {
    const w = 1 + WARP[cascade] * z;
    return [0.5 + x / (8 * w), z / (160 * w), 0.5 - y / (8 * w)];
  }

  function buildShadowMap(cascade) {
    return Float64Array.from({ length: MAP_SIZE ** 2 }, (_, index) => {
      const u = (index % MAP_SIZE + 0.5) / MAP_SIZE;
      const v = (Math.floor(index / MAP_SIZE) + 0.5) / MAP_SIZE;
      const denominator = 1 - 160 * WARP[cascade] * v;
      if (denominator <= 0) return 1;
      const z = 160 * v / denominator;
      const x = (u - 0.5) * 8 * (1 + WARP[cascade] * z);
      if (x < CASTER.xMin || x >= CASTER.xMax || z < CASTER.zMin || z > CASTER.zMax) return 1;
      return project(x, CASTER.y, z, cascade)[2];
    });
  }

  const depthMaps = WARP.map((_, index) => buildShadowMap(index));
  const emptyDepthMap = new Float64Array(MAP_SIZE ** 2).fill(1);
  const clampIndex = index => Math.max(0, Math.min(MAP_SIZE - 1, index));

  function compareSample(map, u, v, reference) {
    const x = u * MAP_SIZE - 0.5;
    const y = v * MAP_SIZE - 0.5;
    const x0 = Math.floor(x);
    const y0 = Math.floor(y);
    const compare = (ix, iy) => Number(reference <= map[clampIndex(iy) * MAP_SIZE + clampIndex(ix)]);
    const top = lerp(compare(x0, y0), compare(x0 + 1, y0), x - x0);
    const bottom = lerp(compare(x0, y0 + 1), compare(x0 + 1, y0 + 1), x - x0);
    return lerp(top, bottom, y - y0);
  }

  function compareProjected(cascade, uvDepth, du, dv, casterEnabled) {
    const [u, v, depth] = uvDepth;
    const reference = sat(depth - 0.002 - 0.0005 * cascade);
    const map = casterEnabled ? depthMaps[cascade] : emptyDepthMap;
    return compareSample(map, u + du, v + dv, reference);
  }

  function clockWeights(hour) {
    let center;
    let width;
    if (5.5 <= hour && hour < 19.5) {
      [center, width] = [12.5, 7];
    } else if ((19.5 <= hour && hour < 22.085) || (2 <= hour && hour < 3.085)) {
      return [0, 0, 1];
    } else if (hour >= 22.085 || hour < 2) {
      if (hour < 2) hour += 24;
      [center, width] = [24.042499542236328, 1.9575004577636719];
    } else {
      return [1, 0, 0];
    }
    const red = sat((center - hour) / width);
    const blue = sat((hour - center) / width);
    return [red, 1 - (red + blue), blue];
  }

  function bakedAt(hour) {
    return clockWeights(hour).reduce((sum, weight, i) => sum + weight * BAKED_RGB[i], 0) ** 4;
  }

  function evaluate(x, z, { baked, scale, previousEnabled, bakedEnabled, casterEnabled = true }) {
    const cascade = cascadeIndex(z);
    const uvDepth = project(x, 0, z, cascade);
    const dynamicFade = sat((z - (SPLITS[2] - 20)) / 20);
    const bakedFade = sat((z - (SPLITS[2] - 40)) / 20);
    let raw = null;
    let previous = null;
    let filtered = null;
    let taps = [];
    let dynamic = 1;

    if (dynamicFade < 1) {
      taps = TAPS.map(([du, dv]) => compareProjected(cascade, uvDepth, du, dv, casterEnabled));
      raw = taps.reduce((sum, tap) => sum + tap, 0) / taps.length;
      if (previousEnabled && cascade > 0 && raw < 1) {
        previous = compareProjected(cascade - 1, project(x, 0, z, cascade - 1), 0, 0, casterEnabled);
      }
      filtered = raw * (previous ?? 1);
      dynamic = lerp(filtered, 1, dynamicFade);
    }

    const mixed = bakedEnabled ? lerp(dynamic, baked, bakedFade) : dynamic;
    return { cascade, uvDepth, raw, previous, filtered, dynamic, taps, bakedFade, final: sat(mixed * scale) };
  }

  const model = { MAP_SIZE, SPLITS, CASTER, TAPS, CASES, bakedAt, cascadeIndex, depthMaps, emptyDepthMap, evaluate };
  if (typeof module !== "undefined") module.exports = model;
  else window.FieldShadows = model;
})();

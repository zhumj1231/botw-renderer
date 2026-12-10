"use strict";

const LabMath = (() => {
  const clamp = (x, low = 0, high = 1) => Math.max(low, Math.min(high, x));
  const lerp = (a, b, t) => a + (b - a) * t;
  const mix = (a, b, t) => a.map((value, i) => lerp(value, b[i], t));
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const sub = (a, b) => a.map((x, i) => x - b[i]);
  const scale = (a, s) => a.map(x => x * s);
  const add = (a, b) => a.map((x, i) => x + b[i]);
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const norm = v => scale(v, 1 / (Math.hypot(...v) || 1));
  const srgb = n => { n = clamp(n); return n <= .0031308 ? n * 12.92 : 1.055 * n ** (1 / 2.4) - .055; };
  const fromSrgb = n => n <= .04045 ? n / 12.92 : ((n + .055) / 1.055) ** 2.4;
  const colors = new Map();
  function rgb(hex) {
    if (!colors.has(hex)) {
      const packed = Number.parseInt(hex, 16);
      colors.set(hex, [16, 8, 0].map(s => fromSrgb(((packed >> s) & 255) / 255)));
    }
    return colors.get(hex);
  }
  const css = color => "rgb(" + color.map(n => Math.round(srgb(n) * 255)).join(",") + ")";

  function morphWeight(u, v, grid) {
    return clamp((Math.max(Math.abs(u - .5), Math.abs(v - .5)) - (.5 - 16.5 / grid)) / (15 / grid));
  }

  function terrainHeight(child, parent, u, v, grid) {
    const w = morphWeight(u, v, grid);
    return w > .01 ? lerp(child, parent, w) : child;
  }

  function aoPair(q, plus, minus, gain) {
    const p = q - plus, m = q - minus;
    const tp = clamp(gain * p + .5), tm = clamp(gain * m + .5);
    const fp = clamp(1 - p / 1.2), fm = clamp(1 - m / 1.2);
    const up = .5 + fp * (.5 - tp), um = .5 + fm * (.5 - tm);
    return lerp(um, tp, fp) + lerp(up, tm, fm);
  }

  function terrainAo(z, near, range, taps) {
    if (z >= range) return 1;
    const q = .995 * z + .005 * near;
    const a = aoPair(q, taps[0], taps[1], 14.70871);
    const b = aoPair(q, taps[2], taps[3], 10.91090);
    return 1 - clamp(6 * (.17764 * a + .254544 * b - .4321855));
  }

  function aoTapPixels(x, y, height, angle) {
    const cos = Math.cos(angle), sin = Math.sin(angle);
    return [[-.0036606, .0364835], [.0199001, .0019967]].flatMap(([u, v]) => {
      const dx = (u * cos - v * sin) * height, dy = (u * sin + v * cos) * height;
      return [[Math.floor(x + .5 + dx), Math.floor(y + .5 + dy)],
        [Math.floor(x + .5 - dx), Math.floor(y + .5 - dy)]];
    });
  }

  function bilinear(data, w, h, u, v) {
    const x = u * w - .5, y = v * h - .5;
    const ix = Math.floor(x), iy = Math.floor(y);
    const at = (a, b) => data[clamp(b, 0, h - 1) * w + clamp(a, 0, w - 1)];
    return lerp(lerp(at(ix, iy), at(ix + 1, iy), x - ix),
      lerp(at(ix, iy + 1), at(ix + 1, iy + 1), x - ix), y - iy);
  }

  function floatStep(value, fractionBits) {
    return 2 ** (Math.max(-14, Math.floor(Math.log2(value))) - fractionBits);
  }

  function roundHalf(value) {
    if (value === 0) return 0;
    const step = floatStep(value, 10);
    const units = value / step;
    const lower = Math.floor(units);
    const fraction = units - lower;
    return (fraction > .5 || (fraction === .5 && lower % 2) ? lower + 1 : lower) * step;
  }

  function truncateCubeChannel(value, fractionBits) {
    if (value <= 0) return 0;
    const step = floatStep(value, fractionBits);
    return Math.floor(value / step) * step;
  }

  function reduceVisibility(data, width, height, forcedShadow, mainLight, crop = .8) {
    let w = Math.floor(width * .8 * .25), h = Math.floor(height * .25);
    if (w < 2) w = 3;
    if (h < 2) h = 3;
    const levels = [];
    let source = data, sourceW = width, sourceH = height;
    do {
      w = Math.max(2, Math.ceil(w / 2));
      h = Math.max(2, Math.ceil(h / 2));
      const dst = new Float64Array(w * h);
      for (let y = 0; y < h; y++) {
        for (let x = 0; x < w; x++) {
          const u = (x + .5) / w;
          dst[y * w + x] = roundHalf(bilinear(source, sourceW, sourceH,
            levels.length ? u : .5 + (u - .5) * crop, (y + .5) / h) * (w === 2 && h === 2 ? forcedShadow : 1));
        }
      }
      levels.push({ width: w, height: h, data: dst });
      source = dst; sourceW = w; sourceH = h;
    } while (w > 2 || h > 2);
    const exposure = bilinear(source, 2, 2, .5, .5);
    return { levels, exposure, control: (exposure * mainLight) ** 3 };
  }

  function updateCube(faces, incoming, frame) {
    const first = (frame % 3) * 2;
    return faces.map((face, i) => i === first || i === first + 1
      ? mix(face, incoming[i], .2).map((value, channel) => truncateCubeChannel(value, channel === 2 ? 5 : 6))
      : face);
  }

  function fogLayers(a, b, h, d, colors) {
    const t = (1 - a) * (1 - b);
    const weights = [a * (1 - b), b, h * t, d * t * (1 - h)];
    return { transmission: t * (1 - h) * (1 - d),
      inscattering: colors[0].map((_, i) => weights.reduce((sum, w, j) => sum + w * colors[j][i], 0)) };
  }

  function composeFog(surface, fog) {
    return add(scale(surface, fog.transmission), fog.inscattering);
  }

  function wetness(rainRatio, cover, inner, depth, pulse) {
    return rainRatio * (1 - clamp(cover) ** 3) * (1 - inner) *
      (1 - clamp(depth / 120 - 2 / 3)) * (.5 + .5 * pulse);
  }

  function wetSurface(gloss, normal, cameraRay, rainfall, wet, flag) {
    const weight = clamp(2 * wet - 1) * rainfall * (.1 + .4 * flag);
    return { gloss: lerp(gloss, .75, clamp(2 * wet)), normal: norm(add(normal, scale(cameraRay, weight))), weight };
  }

  function fieldDirect(n, toEye, toLight, albedo, metallic, gloss, light, visibility, cloudRatio, r4) {
    const h = norm(add(toEye, toLight));
    const nl = clamp(dot(n, toLight)), nv = clamp(dot(n, toEye));
    const alpha = clamp((1 - gloss) ** 2 + .01), k = (2 - gloss) ** 2 / 8;
    const distribution = alpha ** 2 / (dot(n, h) ** 2 * (alpha ** 2 - 1) + 1) ** 2;
    const geometry = 1 / ((k + nv * (1 - k)) * (k + nl * (1 - k)));
    const schlick = (1 - clamp(dot(toLight, h))) ** 5;
    const f0 = mix([.04, .04, .04], albedo, metallic);
    const fresnel = f0.map(c => lerp(c, 1, schlick));
    return {
      diffuse: albedo.map((c, i) => c * light[i] * visibility * nl * (1 - metallic)),
      specular: fresnel.map((c, i) => c * light[i] * distribution * geometry * r4 * .25 * cloudRatio * visibility * nl),
      f0, fresnel, nl, alpha, distribution,
    };
  }

  function overlapWeight(oldDepth, terrainDepth, coefficient, oldFlags) {
    return clamp(clamp((oldDepth - terrainDepth) * coefficient) + (oldFlags & 2));
  }

  // Native uking_terrain PS (program 9, groups 31-35): MaterialCmb.b height-modulated
  // 2-material splat blend (0.05 + 0.95 * cmb.b).
  function materialSplatWeight(w0, gloss0, gloss1) {
    const h0 = 0.05 + 0.95 * gloss0;
    const h1 = 0.05 + 0.95 * gloss1;
    return (w0 * h1) / ((1 - w0) * h0 + w0 * h1);
  }

  // Native field_water PS 24 (groups 66-67): fog + s*surface + s^2*L*(1-a),
  // subtracting one opaque haze layer when transmitted already carries `fog`.
  function waterCompose(fog, s, surface, transmitted, transmittedWeight) {
    return fog.map((f, i) => {
      const unfogged = Math.max(transmitted[i] - f * transmittedWeight, 0);
      return f + s * (surface[i] + unfogged);
    });
  }

  function guideWeights(fx, fy, z, normal, adjacent, guided, fovTan) {
    if (guided) {
      const depthScale = 2 / (z * fovTan);
      const [tl, tr, bl, br] = adjacent.map(([d, n]) => Math.abs(d - z) * depthScale + 4 * Math.abs(n - normal));
      const dx = tl - br, dy = bl - tr;
      fx = clamp(fx + dx + dy); fy = clamp(fy + dx - dy);
    }
    return [(1 - fx) * (1 - fy), fx * (1 - fy), (1 - fx) * fy, fx * fy];
  }

  const bitFloat = word => new Float32Array(new Uint32Array([word]).buffer)[0];
  const LUMA = [0x3e99096c, 0x3f162b6b, 0x3dea4a8c].map(bitFloat);
  const EXP = bitFloat(0x3fb8aa3b), SAT_MEAN = bitFloat(0x3f2aaaab);
  function displayMap(rgb, bloom, x, y) {
    const c = add(rgb, bloom);
    const l = dot(c, LUMA);
    if (l <= 0) return [0, 0, 0];
    const a = 1 - 2 ** (-EXP * l);
    const q = c.map(v => clamp(lerp(v * a / l, 1 - 2 ** (-EXP * v), a * a)));
    const d = SAT_MEAN * (q[0] + q[1] + q[2]) - 1;
    const s = x + (1 - d * d) * y;
    const m = Math.max(...q);
    return q.map(v => lerp(m, v, s));
  }

  return { clamp, lerp, mix, dot, sub, add, scale, cross, norm, srgb, fromSrgb, rgb, css, displayMap, guideWeights, overlapWeight,
    materialSplatWeight, waterCompose,
    morphWeight, terrainHeight, terrainAo, aoTapPixels, bilinear, reduceVisibility, updateCube,
    fogLayers, composeFog, wetness, wetSurface, fieldDirect };
})();
if (typeof module !== "undefined") module.exports = LabMath;

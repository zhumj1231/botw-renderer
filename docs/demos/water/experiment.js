"use strict";
{
  const M = LabMath, f = Lab.number;
  const mix3 = (a, b, t) => [M.lerp(a[0], b[0], t), M.lerp(a[1], b[1], t), M.lerp(a[2], b[2], t)];
  const mul3 = (a, b) => [a[0] * b[0], a[1] * b[1], a[2] * b[2]];
  const nr = 64;
  const hash = n => { const a = Math.sin(n * 12.9898 + 4.17) * 43758.5453; return a - Math.floor(a); };
  const noise = Float64Array.from({ length: nr * nr }, (_, i) => hash(i));
  const wrap = i => ((i % nr) + nr) % nr;
  function sampleNoise(u, v) {
    const x = u * nr - .5, y = v * nr - .5, ix = Math.floor(x), iy = Math.floor(y);
    const fx = x - ix, fy = y - iy;
    const at = (a, b) => noise[wrap(b) * nr + wrap(a)];
    return M.lerp(M.lerp(at(ix, iy), at(ix + 1, iy), fx),
      M.lerp(at(ix, iy + 1), at(ix + 1, iy + 1), fx), fy);
  }

  // Smooth 3-layer scrolling wave normal (mirrors TeraWater_auto 3500-frame SRT layers)
  function waveNormal(wx, wz, phase) {
    const t = phase * Math.PI * 2;
    const u1 = wx * .22 + wz * .08 + phase * 2.4;
    const v1 = wz * .24 - wx * .06 - phase * 1.6;
    const u2 = wx * .52 - wz * .31 - phase * 3.2;
    const v2 = wz * .48 + wx * .29 + phase * 2.1;
    const u3 = wx * .09 + wz * .07 + phase * .8;
    const v3 = wz * .11 - wx * .05 + phase * .6;

    const dx1 = Math.cos(u1 * 2.3 + Math.sin(v1 * 1.7)) * .052 + (sampleNoise(u1 * .18, v1 * .18) - .5) * .045;
    const dz1 = Math.sin(v1 * 2.1 + Math.cos(u1 * 1.4)) * .055 + (sampleNoise(u1 * .18 + .37, v1 * .18 + .19) - .5) * .045;
    const dx2 = Math.cos(u2 * 3.1 - t * .5) * .036 + Math.sin((u2 + v2) * 2.4) * .026;
    const dz2 = Math.sin(v2 * 3.3 + t * .5) * .038 + Math.cos((u2 - v2) * 2.2) * .026;
    const dx3 = Math.cos(u3 * 1.9) * .028;
    const dz3 = Math.sin(v3 * 2.0) * .030;

    return M.norm([-(dx1 + dx2 + dx3), 1.0, -(dz1 + dz2 + dz3)]);
  }

  // PS 141 cloud_noise mip-1 rain wetness pulse (mean ~0.48, no mip-0 zero rows)
  function waterWetness(wx, wz, z, phase, rain) {
    if (rain <= 1e-4) return 0;
    const n = sampleNoise(wx * .045, wz * .045);
    const q = sampleNoise(.19 * (wx + n * 2.0) + phase * .6, .19 * (wz + n * 2.0) - phase * .4);
    const p = 0.28 + 0.72 * sampleNoise(phase * 14.0 + q * 2.8, q * 1.9 + 0.35);
    const fade = M.clamp((z - 80) / 120);
    return M.clamp(rain * (1 - fade) * (0.5 + 0.5 * p));
  }

  // Analytic sky/horizon cubemap matching clear dusk vs storm overcast
  function sampleCube(dir, lod, sunDir, sunCol, rain) {
    const dy = dir[1];
    const clearSkyTop = [0.24, 0.44, 0.62];
    const clearHoriz = [0.76, 0.68, 0.50];
    const stormTop = [0.10, 0.14, 0.12];
    const stormHoriz = [0.22, 0.27, 0.23];
    const skyTop = mix3(clearSkyTop, stormTop, rain * .88);
    const horiz = mix3(clearHoriz, stormHoriz, rain * .88);
    const gndCol = mix3([0.16, 0.21, 0.09], [0.06, 0.09, 0.06], rain * .8);

    if (dy >= 0) {
      const t = Math.pow(M.clamp(dy), 0.52);
      let c = mix3(horiz, skyTop, t);
      const sd = Math.max(0, M.dot(dir, sunDir));
      const glow = Math.pow(sd, Math.max(3, 14 - lod * 3)) * (1 - rain * .85) * (0.55 - lod * .08);
      c = M.add(c, M.scale(sunCol, glow));
      return c;
    }
    const gt = M.clamp(-dy * 2.5);
    return mix3(horiz, gndCol, Math.sqrt(gt));
  }

  // Exact BotW field_water (PS 24 / PS 25) evaluation for a water sample
  function shadeWater(wx, wz, z, vToEye, n0, sunDir, sunCol, rain, leanOn, gloss, phase) {
    const fovY = 50 * Math.PI / 180;
    const tanHalf = Math.tan(fovY * .5);

    // PS 141 wetness -> PS 25 rain normal steepening (keeps n0 for diffuse LOD 3)
    const wetness = waterWetness(wx, wz, z, phase, rain);
    const wetN = M.clamp(2 * wetness - 1);
    const nRain = M.norm([n0[0], n0[1] - n0[1] * 1.6 * rain * wetN, n0[2]]);

    // Distance normal lean: 0.5 + 0.5 * sat(25 / (z * tan(fovy/2)))
    const lean = leanOn ? (0.5 + 0.5 * M.clamp(25 / Math.max(.5, z * tanHalf))) : 1.0;
    const leaned = M.norm([nRain[0], nRain[1] * lean, nRain[2]]);

    // GGX glint & Fresnel (F0 = 0.02, no N.L on water sun diffuse)
    const h = M.norm(M.add(sunDir, vToEye));
    const nDotL = M.clamp(M.dot(leaned, sunDir));
    const nDotV = M.clamp(M.dot(leaned, vToEye));
    const nDotH = M.clamp(M.dot(leaned, h));
    const lDotH = M.clamp(M.dot(sunDir, h));

    const rough = 1 - gloss;
    const alpha = M.clamp(rough * rough + 0.01);
    const a2 = alpha * alpha;
    const k = (0.5 + 0.5 * rough) ** 2 * 0.5;
    const dn = nDotH * nDotH * (a2 - 1) + 1;
    const D = a2 / (dn * dn);
    const G = 1 / ((k + nDotV * (1 - k)) * (k + nDotL * (1 - k)));
    const fLH = Math.pow(1 - lDotH, 5);
    const fresLH = fLH + 0.02 * (1 - fLH);

    const cloudRatio = M.clamp(1 - rain * .92);
    const vis = 1.0;
    const sunDiff = M.scale(sunCol, M.clamp(vis + 0.25) * (1 - fLH) * 0.42);
    const glint = M.scale(sunCol, vis * fresLH * 0.25 * G * nDotL * D * cloudRatio * 0.65);

    const f = Math.pow(1 - nDotV, 5) * M.clamp(0.8 + vis);
    const fresnel = f + 0.02 * (1 - f);

    // Water body diffuse uses pre-rain n0 at LOD 3; mirror uses nRain at LOD 3 - 3*gloss
    const waterAlbedo = mix3([0.045, 0.115, 0.105], [0.035, 0.070, 0.065], rain * .7);
    const envDiff = sampleCube(n0, 3.0, sunDir, sunCol, rain);
    const diffuse = mul3(waterAlbedo, M.add(sunDiff, M.scale(envDiff, 1 - f)));

    const refl = M.norm([
      -vToEye[0] + 2 * M.dot(vToEye, nRain) * nRain[0],
      -vToEye[1] + 2 * M.dot(vToEye, nRain) * nRain[1],
      -vToEye[2] + 2 * M.dot(vToEye, nRain) * nRain[2],
    ]);
    const mirror = sampleCube(refl, 3 - 3 * gloss, sunDir, sunCol, rain);

    // Shallow-shore seabed refraction (Layer 1 unfogged behind water)
    const shoreDist = Math.max(0, (wz - 4.0) * 0.35 + (wx + 12.0) * 0.18);
    const waterDepth = Math.max(0.05, Math.min(8.0, shoreDist * 0.95));
    const opacity = M.clamp(1 - Math.exp(-waterDepth * 0.55));
    const sandBase = mix3([0.29, 0.26, 0.14], [0.11, 0.14, 0.09], M.clamp(waterDepth / 4.0));
    const bedLit = mul3(sandBase, M.add(M.scale(sunCol, 0.55 * (1 - rain * .65)), M.scale(envDiff, 0.55)));
    const transmitted = M.scale(bedLit, 1 - opacity);

    // Single-layer haze: fog + s * surface + s^2 * behind * (1 - a)
    const fogStrength = M.clamp((1 - Math.exp(-z * (0.0045 + rain * 0.0085))) * 0.72);
    const s = 1 - fogStrength;
    const fogCol = mix3([0.48, 0.49, 0.42], [0.15, 0.20, 0.17], rain * .85);
    const surface = M.add(M.add(diffuse, M.scale(mirror, fresnel)), glint);
    const hdr = M.add(M.scale(fogCol, fogStrength), M.add(M.scale(surface, s), M.scale(transmitted, s * s)));

    return {
      hdr, waterDepth, opacity, lean, wetness, wetN, n0, nRain, fresnel,
      diffuse, mirror: M.scale(mirror, fresnel), glint, transmitted: M.scale(transmitted, s * s),
      fog: M.scale(fogCol, fogStrength),
    };
  }

  function tonemap(c) {
    // Analytic BotW-like display curve
    const m = x => {
      const v = Math.max(0, x);
      const t = (v * (2.51 * v + 0.03)) / (v * (2.43 * v + 0.59) + 0.14);
      return Math.pow(M.clamp(t), 1 / 2.2);
    };
    return [m(c[0]), m(c[1]), m(c[2])];
  }

  Lab.mount({
    controls: [
      { key: "phase", label: "Wave & rain phase", min: 0, max: 1, value: .35 },
      { key: "sunElev", label: "Sun elevation", min: 8, max: 45, step: 1, value: 22, format: n => f(n, 0) + "°" },
      { key: "rain", label: "Rainfall (PS 25)", min: 0, max: 1, value: 0 },
      { key: "leanOn", label: "Distance lean", min: 0, max: 1, step: 1, value: 1, format: n => n ? "On" : "Off" },
      { key: "gloss", label: "Water gloss", min: .70, max: .99, step: .004, value: .988, format: n => f(n, 3) },
    ],
    presets: [
      { label: "Clear dusk (17:01 · Water 1)", values: { sunElev: 22, rain: 0, leanOn: 1, gloss: .988 } },
      { label: "ThunderRain ripples (16:00 · PS 25)", values: { sunElev: 28, rain: .85, leanOn: 1, gloss: .988 } },
      { label: "No distance lean (narrow glint)", values: { sunElev: 22, rain: 0, leanOn: 0, gloss: .988 } },
      { label: "Low sunset grazing (18:41 · Water 2)", values: { sunElev: 10, rain: 0, leanOn: 1, gloss: .988 } },
    ],
    play: { key: "phase", label: "Animate waves", from: 0, to: 1 },
    pick: true,
    caption: "Click anywhere on the lake—shallow left shore, sun glint band, or deep water—to inspect PS 24/25 normal lean, rain steepening, Fresnel, and single-layer haze.",
    render(canvas, v, probe) {
      const W = canvas.width, H = canvas.height;
      const ctx = canvas.getContext("2d");
      const img = ctx.createImageData(W, H);
      const data = img.data;

      const elevRad = v.sunElev * Math.PI / 180;
      const sunAz = 0.24; // slightly right of center, like Water 1 9648/10525
      const sunDir = M.norm([Math.sin(sunAz) * Math.cos(elevRad), Math.sin(elevRad), Math.cos(sunAz) * Math.cos(elevRad)]);
      const warmth = M.clamp(1 - (v.sunElev - 8) / 30);
      const sunCol = mix3(
        mix3([1.35, 1.24, 1.04], [1.65, 1.05, 0.58], warmth),
        [0.42, 0.48, 0.44],
        v.rain * 0.82
      );

      // Camera looking across lake from grassy bank (pitch ~-18 deg)
      const camY = 5.2;
      const pitch = -0.26;
      const cp = Math.cos(pitch), sp = Math.sin(pitch);
      const fovY = 50 * Math.PI / 180;
      const tanY = Math.tan(fovY * .5);
      const tanX = tanY * (W / H);

      const pxProbe = probe ? Math.max(0, Math.min(W - 1, Math.round(probe.x * W))) : Math.round(W * 0.56);
      const pyProbe = probe ? Math.max(0, Math.min(H - 1, Math.round(probe.y * H))) : Math.round(H * 0.56);
      let picked = null;

      for (let py = 0; py < H; py++) {
        const ndcY = 1 - (py + .5) / H * 2;
        const ry0 = ndcY * tanY;
        const dirY = ry0 * cp + sp;
        const dirZ0 = cp - ry0 * sp;

        // Foreground grassy bank silhouette at bottom
        for (let px = 0; px < W; px++) {
          const ndcX = (px + .5) / W * 2 - 1;
          const dir = M.norm([ndcX * tanX, dirY, dirZ0]);

          // Far hill silhouette near horizon
          const hillH = 0.045 + 0.032 * Math.sin(dir[0] * 4.2 + 0.7) + 0.018 * Math.cos(dir[0] * 9.5 - 0.4);
          // Grass bank in bottom-left/bottom foreground
          const bankLine = 0.80 + 0.08 * Math.sin(ndcX * 1.9 + 0.9) + 0.05 * ndcX;
          const pyNorm = (py + .5) / H;

          let hdr;
          if (pyNorm > bankLine) {
            // Foreground grassy bank
            const gx = ndcX * 6 + 3, gz = (pyNorm - bankLine) * 18;
            const gNoise = sampleNoise(gx * .25, gz * .25);
            const gBase = mix3([0.16, 0.24, 0.06], [0.24, 0.29, 0.08], gNoise);
            const gN = M.norm([0, 1, -0.25]);
            const nl = M.clamp(M.dot(gN, sunDir));
            const env = sampleCube(gN, 3.0, sunDir, sunCol, v.rain);
            hdr = mul3(gBase, M.add(M.scale(sunCol, nl * (1 - v.rain * .75) * 0.75), M.scale(env, 0.65)));
          } else if (dir[1] > hillH) {
            // Sky dome
            hdr = sampleCube(dir, 0.0, sunDir, sunCol, v.rain);
          } else if (dir[1] >= 0) {
            // Distant hillside across the lake
            const tH = M.clamp(dir[1] / Math.max(0.001, hillH));
            const hBase = mix3([0.15, 0.19, 0.09], [0.26, 0.21, 0.11], tH);
            const fog = mix3([0.52, 0.51, 0.43], [0.16, 0.21, 0.18], v.rain * .85);
            hdr = mix3(mul3(hBase, M.scale(sunCol, 0.55)), fog, 0.58 + v.rain * 0.22);
          } else {
            // Water plane intersection at y = 0
            const tHit = -camY / dir[1];
            const wx = dir[0] * tHit;
            const wz = dir[2] * tHit;
            const vToEye = M.scale(dir, -1);
            const n0 = waveNormal(wx, wz, v.phase);
            const res = shadeWater(wx, wz, tHit, vToEye, n0, sunDir, sunCol, v.rain, Boolean(v.leanOn), v.gloss, v.phase);
            hdr = res.hdr;
            if (px === pxProbe && py === pyProbe) {
              picked = { kind: "water", wx, wz, z: tHit, ...res };
            }
          }

          // Subtle rain streaks overlay when raining
          if (v.rain > 0.15) {
            const sx = ((px * 0.7 + py * 0.06) % 29) / 29;
            const sy = ((py * 0.14 - v.phase * 18 + Math.floor(px / 29) * 3.7) % 1 + 1) % 1;
            if (sx < 0.045 && sy < 0.14) {
              const boost = 0.08 * v.rain;
              hdr = [hdr[0] + boost, hdr[1] + boost * 1.05, hdr[2] + boost * 1.1];
            }
          }

          const srgb = tonemap(hdr);
          const idx = (py * W + px) * 4;
          data[idx] = Math.round(srgb[0] * 255);
          data[idx + 1] = Math.round(srgb[1] * 255);
          data[idx + 2] = Math.round(srgb[2] * 255);
          data[idx + 3] = 255;
        }
      }
      ctx.putImageData(img, 0, 0);

      // Draw probe crosshair
      ctx.save();
      ctx.strokeStyle = "rgba(255,244,210,0.92)";
      ctx.lineWidth = Math.max(1.5, W / 540);
      const r = Math.max(6, W / 100);
      ctx.beginPath();
      ctx.arc(pxProbe + .5, pyProbe + .5, r, 0, Math.PI * 2);
      ctx.moveTo(pxProbe - r * 1.6, pyProbe + .5); ctx.lineTo(pxProbe - r * .6, pyProbe + .5);
      ctx.moveTo(pxProbe + r * .6, pyProbe + .5); ctx.lineTo(pxProbe + r * 1.6, pyProbe + .5);
      ctx.moveTo(pxProbe + .5, pyProbe - r * 1.6); ctx.lineTo(pxProbe + .5, pyProbe - r * .6);
      ctx.moveTo(pxProbe + .5, pyProbe + r * .6); ctx.lineTo(pxProbe + .5, pyProbe + r * 1.6);
      ctx.stroke();
      ctx.restore();

      if (!picked) {
        // Fallback sample on lake center if user clicked sky/bank
        const dir = M.norm([0.08, -0.22, 0.97]);
        const tHit = -camY / dir[1];
        const wx = dir[0] * tHit, wz = dir[2] * tHit;
        const n0 = waveNormal(wx, wz, v.phase);
        picked = { kind: "fallback", wx, wz, z: tHit, ...shadeWater(wx, wz, tHit, M.scale(dir, -1), n0, sunDir, sunCol, v.rain, Boolean(v.leanOn), v.gloss, v.phase) };
      }

      const outSrgb = tonemap(picked.hdr);
      const rgbStr = c => `${f(c[0], 3)}, ${f(c[1], 3)}, ${f(c[2], 3)}`;
      return {
        metrics: [
          ["Depth & Distance", `${f(picked.waterDepth, 2)} m`, `view z = ${f(picked.z, 1)} m · opacity ${f(picked.opacity, 2)}`],
          ["Lean & PS 25 Rain", `${f(picked.lean, 3)} / ${f(picked.wetN, 2)}`, `n0.y ${f(picked.n0[1], 3)} → n_rain.y ${f(picked.nRain[1], 3)}`],
          ["Fresnel & Mirror", f(picked.fresnel, 3), `mirror·F (${rgbStr(picked.mirror)})`],
          ["GGX Sun Glint", f(picked.glint[0], 3), `HDR RGB (${rgbStr(picked.glint)})`],
          ["Final sRGB", `${Math.round(outSrgb[0]*255)}, ${Math.round(outSrgb[1]*255)}, ${Math.round(outSrgb[2]*255)}`, `HDR (${rgbStr(picked.hdr)})`],
        ],
        details: [
          `sample      = (${f(picked.wx, 2)} m, 0.00 m, ${f(picked.wz, 2)} m), z = ${f(picked.z, 2)} m`,
          `water_depth = ${f(picked.waterDepth, 3)} m -> opacity = ${f(picked.opacity, 3)}`,
          `PS 141 wet  = ${f(picked.wetness, 3)} -> wet_n = sat(2*wet - 1) = ${f(picked.wetN, 3)}`,
          `n0          = (${rgbStr(picked.n0)})`,
          `n_rain      = (${rgbStr(picked.nRain)})   [PS 25: n0 - up*n0.y*1.6*rain*wet_n]`,
          `lean        = ${f(picked.lean, 4)}   [0.5 + 0.5*sat(25 / (z*tan(fovy/2)))]`,
          `transmitted = (${rgbStr(picked.transmitted)})   [s^2 * behind * (1 - opacity)]`,
          `diffuse     = (${rgbStr(picked.diffuse)})   [albedo * (sun*(1-F_LH) + cube(n0,3)*(1-f))]`,
          `mirror * F  = (${rgbStr(picked.mirror)})   [F = ${f(picked.fresnel, 4)}]`,
          `sun glint   = (${rgbStr(picked.glint)})`,
          `fog         = (${rgbStr(picked.fog)})   [single-layer haze]`,
          `final HDR   = (${rgbStr(picked.hdr)})`,
        ].join("\n"),
      };
    },
  });
}

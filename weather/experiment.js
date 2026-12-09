"use strict";
{
  const M = LabMath, T = Toy, f = Lab.number;
  const nr = 64;
  const random = n => { const a = Math.sin(n * 12.9898 + 4.17) * 43758.5453; return a - Math.floor(a); };
  const noise = Float64Array.from({length: nr ** 2}, (_, i) => random(i));
  const wrapped = i => ((i % nr) + nr) % nr;
  function t0(u, v) {
    const x = u * nr - .5, y = v * nr - .5, ix = Math.floor(x), iy = Math.floor(y);
    const at = (a, b) => noise[wrapped(b) * nr + wrapped(a)];
    return M.lerp(M.lerp(at(ix, iy), at(ix + 1, iy), x - ix),
      M.lerp(at(ix, iy + 1), at(ix + 1, iy + 1), x - ix), y - iy);
  }
  const flakeColor = M.rgb("dbf0ff");
  const light = M.norm([-.53, .48, -1]);

  Lab.mount({
    controls: [{ key: "phase", label: "Weather phase", min: 0, max: 1, value: .28 },
      { key: "amount", label: "Intensity", min: 0, max: 1, value: .9 },
      { key: "distance", label: "View depth offset", min: 0, max: 210, step: 1, value: 12, format: n => f(n, 0) + " m" },
      { key: "mode", label: "Weather", min: 0, max: 1, step: 1, value: 0, format: n => n ? "Snow" : "Rain" }],
    presets: [{ label: "Wet pavement", values: {} }, { label: "Dry pavement", values: { amount: 0 } },
      { label: "Beyond wetness range", values: { distance: 210 } }, { label: "Snow depth test", values: { mode: 1 } }],
    play: { key: "phase", label: "Animate weather", from: 0, to: 1 },
    pick: true,
    caption: "Click a tile beneath the shelter or in the open to compare surface wetness.",
    render(canvas, v, probe) {
      const snowy = Boolean(v.mode);
      const objects = [
        T.box([-3.4, -.39, -2.26], [3.4, 0, 2.26], snowy ? "9ebac3" : "9b9684", "road"),
        T.box([-1.5, 1.42, -1.01], [.15, 1.55, .8], "cf8a59", "shelter"),
        T.box([-1.46, 0, -.95], [-1.36, 1.44, -.84], "9d7863", "post"),
        T.box([0, 0, .65], [.10, 1.44, .75], "9d7863", "post"),
      ];
      const lit = M.rgb("f1d9bb");
      function state(hit) {
        const [x, y, z] = hit.point, depth = hit.depth + v.distance;
        const sheltered = x > -1.5 && x < .15 && z > -1.01 && z < .8;
        const cover = M.clamp((sheltered ? 1 : 0) - y + 1.3 - (2 * hit.normal[1] - 1));
        const n = t0(x / 2, z / 2), k = 4 + .03 / (Math.max(.1, depth) * Math.tan(Math.PI / 7));
        const q = t0(k * (x + n), k * (z + n));
        const pulse = t0(v.phase * 120 * .125 + 4 * (y + .5 * q), 0);
        const wet = M.wetness(v.amount, cover, 0, depth, pulse);
        return { wet, cover, depth, ...M.wetSurface(.32, hit.normal, hit.dir, v.amount, wet, 1) };
      }
      let added, accepted = 0, blocked = 0;
      const stage = T.view(canvas, {
        eye: [2.9, 4.4, 7.7], focus: [0, .21, 0], span: 8.6, objects,
        shade(hit) {
          if (hit.shape.id !== "road" || hit.normal[1] < .9) return T.paint(hit);
          if (snowy) return T.paint(hit, T.tiled(hit, "c6d9e0", "a9bdce"));
          const output = state(hit);
          const base = T.tiled(hit, "8c938e", "788c88");
          const pbr = M.fieldDirect(output.normal, M.scale(hit.dir, -1), light, base, 0, output.gloss,
            lit, 1, 1, 1);
          return M.add(M.scale(base, .28), M.add(pbr.diffuse, pbr.specular));
        },
        prepare(frame) {
          if (!snowy) return;
          added = new Float32Array(frame.width * frame.height);
          for (let i = 0; i < Math.floor(v.amount * 125); i++) {
            const x = (random(i * 7 + 2) - .5) * 7.6, z = (random(i * 7 + 3) - .5) * 6;
            const y = 3.7 * ((random(i * 7 + 4) + 1 - v.phase) % 1);
            const p = [x, y, z], [sx, sy] = frame.project(p);
            const depth = M.dot(M.sub(p, frame.eye), frame.dir);
            const radius = 1 + 2.1 * random(i * 7 + 6);
            let visible = false, occluded = false;
            for (let row = Math.max(0, Math.floor(sy - radius)); row < Math.min(frame.height, sy + radius); row++) {
              for (let col = Math.max(0, Math.floor(sx - radius)); col < Math.min(frame.width, sx + radius); col++) {
                const weight = M.clamp(1 - Math.hypot(col - sx, row - sy) / radius) * .8;
                if (weight === 0) continue;
                const index = row * frame.width + col;
                if (depth <= frame.depth[index]) { added[index] += weight; visible = true; }
                else occluded = true;
              }
            }
            if (visible) accepted++;
            else if (occluded) blocked++;
          }
        },
        post(color, x, y, frame) {
          return added ? M.add(color, M.scale(flakeColor, added[y * frame.width + x])) : color;
        },
      });
      if (snowy) {
        T.label(stage.ctx, 11, 11, "Snow · additive blending");
        return { caption: "Flakes in front of the shelter add light. Flakes behind it fail the same scene-depth test.", metrics: [
          ["Visible flakes", String(accepted), "at least one passing fragment"], ["Fully occluded", String(blocked), "all covered fragments failed depth"],
          ["Depth comparison", "≤", "forward depth · no depth writes"], ["Blend", "Additive", "dst + src RGB × src alpha"],
        ], details: "The toy uses synthetic flake sprites and a fixed noise seed. The LessEqual depth test with depth writes disabled and the additive RGB operation correspond to the documented original snowfall draw." };
      }
      const p = probe || stage.project([1.42, 0, .68]).map(Math.floor);
      const hit = stage.at(...p);
      const sample = hit?.shape.id === "road" && hit.normal[1] > .9 ? state(hit) : null;
      T.marker(stage.ctx, ...p);
      T.label(stage.ctx, p[0] + 10, p[1] + 8, sample ? "wetness " + f(sample.wet) : "pick the pavement");
      return { metrics: [
        ["Top-down cover", sample ? f(sample.cover) : "—", "wetness receives 1 − cover³"],
        ["Surface wetness", sample ? f(sample.wet) : "—", "terrain pre-shading · Shadow.G"],
        ["Wet gloss", sample ? f(sample.gloss) : "—", "interpolates toward 0.75"],
        ["Normal tilt weight", sample ? f(sample.weight) : "—", "begins above wetness 0.5"],
      ], details: "Rain uses the documented PS113/PS33 terrain wetness terms; the noise texture and sheltered area are synthetic, with a single noise level in place of the original mip chain. Both rain uniforms are driven by one toy intensity slider. Distance attenuates wetness from 80 m to 200 m." };
    },
  });
}

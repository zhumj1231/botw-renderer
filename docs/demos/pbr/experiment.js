"use strict";
{
  const M = LabMath, T = Toy, f = Lab.number;
  const light = [2.45, 2.13, 1.67], bloom = [.045, .025, .012];
  const metals = [M.rgb("b86e4f"), M.rgb("bc9b56"), M.rgb("7d9fae")];
  const colors = [M.rgb("ece1ae"), M.rgb("486abb"), M.rgb("3e5064")];
  const guideObjects = [
    T.box([-3.32, -.35, -1.7], [3.32, 0, 1.7], "788aa2", "floor"),
    T.box([-3.1, 0, -1.45], [.01, .48, 1.45], "e5c57d", "warm"),
    T.box([.01, 0, -1.45], [3.1, .09, 1.45], "5779b5", "cold"),
  ];
  const rgbText = c => c.map(x => f(x, 2)).join(" / ");
  const normalMean = n => (n[0] + n[1] + n[2] + 3) / 6;
  const modes = ["Direct BRDF", "No-LUT display", "Guided resolve"];

  Lab.mount({
    controls: [{ key: "gloss", label: "Center specimen gloss", min: 0, max: .92, value: .53 },
      { key: "metal", label: "Center specimen metalness", min: 0, max: 1, value: .76 },
      { key: "light", label: "Light azimuth", min: 0, max: 1, value: .6, format: n => f(140 * n - 70, 0) + "°" },
      { key: "mode", label: "Shading stage", min: 0, max: 2, step: 1, value: 0, format: n => modes[n] },
      { key: "guide", label: "Depth/normal guides", min: 0, max: 1, step: 1, value: 1, format: n => n ? "On" : "Off" }],
    presets: [{ label: "Three material specimens", values: {} }, { label: "Broad dielectric highlight", values: { metal: 0, gloss: .27 } },
      { label: "No-LUT HDR display", values: { mode: 1 } }, { label: "Guided light at a tile edge", values: { mode: 2 } },
      { label: "Bilinear edge comparison", values: { mode: 2, guide: 0 } }],
    play: { key: "light", label: "Sweep the light", from: .08, to: .92 },
    pick: true,
    caption: "Click a sphere to inspect direct diffuse and specular lighting. Sweep the light to compare highlight size and shape.",
    render(canvas, v, probe) {
      if (v.mode === 2) return renderGuides(canvas, v, probe);
      const angle = (v.light - .5) * Math.PI * .78;
      const toLight = M.norm([Math.sin(angle), .65, Math.cos(angle)]);
      const objects = [T.box([-3.6, -.42, -1.76], [3.6, 0, 1.76], "8a9092", "base")];
      for (let i = 0; i < 3; i++) {
        const x = -2.2 + i * 2.2;
        objects.push(T.box([x - .88, 0, -.92], [x + .88, .16, .92], "928c7e", "stand"),
          T.sphere([x, .97, 0], .82, "ffffff", String(i)));
      }
      function lighting(hit) {
        const i = /^[0-2]$/.test(hit.shape.id) ? Number(hit.shape.id) : -1;
        if (i < 0) return null;
        return M.fieldDirect(hit.normal, M.scale(hit.dir, -1), toLight, metals[i],
          i === 1 ? v.metal : i ? .95 : 0, i === 1 ? v.gloss : i ? .80 : .26, light, 1, 1, 1);
      }
      const stage = T.view(canvas, {
        eye: [1.0, 4.4, 9.5], focus: [0, .7, 0], span: 8.55, objects,
        shade(hit) {
          const terms = lighting(hit);
          if (!terms) return T.paint(hit);
          return M.add(M.scale(metals[Number(hit.shape.id)], .13), M.add(terms.diffuse, terms.specular));
        },
        display: color => v.mode ? M.displayMap(color, bloom, .99, .18) : color.map(c => c / (1 + c)),
      });
      for (let i = 0; i < 3; i++) {
        const p = stage.project([-2.2 + i * 2.2, .08, 1.14]);
        T.label(stage.ctx, p[0] - 30, p[1] + 7, ["Dielectric", "Adjustable", "Metallic"][i]);
      }
      const p = probe || stage.project([0, 1.31, .7]).map(Math.floor);
      const hit = stage.at(...p), terms = hit && lighting(hit);
      T.marker(stage.ctx, ...p);
      const hdr = terms ? M.add(M.scale(metals[Number(hit.shape.id)], .13), M.add(terms.diffuse, terms.specular)) : null;
      return { metrics: [
        ["Direct diffuse RGB", terms ? rgbText(terms.diffuse) : "—", "Lambert · N·L · 1 − metallic"],
        ["Direct specular RGB", terms ? rgbText(terms.specular) : "—", "GGX distribution and Schlick Fresnel"],
        ["F₀ RGB", terms ? rgbText(terms.f0) : "—", "reflectance at normal incidence"],
        [v.mode ? "Display RGB" : "Scene HDR RGB", hdr ? rgbText(v.mode ? M.displayMap(hdr, bloom, .99, .18) : hdr) : "—",
          v.mode ? "no-LUT curve · includes synthetic bloom" : "probe color before presentation mapping"],
      ], details: "The material scene isolates the recovered PS32 direct diffuse and direct specular terms, with synthetic reflectance and a constant fill for readability. The second mode applies the documented no-LUT display curve with synthetic bloom and cParam=(0.99, 0.18). The first mode uses a simple preview curve; its readout remains linear HDR." };
    },
  });

  function renderGuides(canvas, v, probe) {
    function sample(stage, x, y) {
      const hit = stage.at(x, y);
      if (!hit) return null;
      const hx = x / 2 - .25, hy = y / 2 - .25, ax = Math.floor(hx), ay = Math.floor(hy);
      const coords = [[ax, ay], [ax + 1, ay], [ax, ay + 1], [ax + 1, ay + 1]];
      const taps = coords.map(([u, w]) => stage.at(u * 2, w * 2));
      if (taps.some(tap => !tap)) return null;
      const weights = M.guideWeights(hx - ax, hy - ay, hit.depth, normalMean(hit.normal),
        taps.map(tap => [tap.depth, normalMean(tap.normal)]), Boolean(v.guide), Math.tan(Math.PI / 7.2));
      const toColor = s => s.shape.id === "warm" ? colors[0] : s.shape.id === "cold" ? colors[1] : colors[2];
      const value = weights.reduce((sum, w, i) => M.add(sum, M.scale(toColor(taps[i]), w)), [0, 0, 0]);
      return { coords, weights, color: value };
    }

    const stage = T.view(canvas, {
      eye: [2.6, 4.5, 7.6], focus: [0, .25, 0], span: 8.6, objects: guideObjects,
      shade(hit, x, y, frame) {
        if (hit.shape.id === "floor") return T.paint(hit);
        const result = sample(frame, x, y);
        return result ? T.paint(hit, result.color) : T.paint(hit);
      },
    });
    const p = probe || stage.project([.01, .48, .23]).map(Math.floor);
    const value = sample(stage, ...p);
    T.marker(stage.ctx, ...p);
    T.label(stage.ctx, p[0] + 10, p[1] + 10, v.guide ? "guided resolve" : "bilinear resolve");
    T.label(stage.ctx, 11, 11, "Two light colors · different surface depths");
    return { caption: "Click the seam and switch depth/normal guides off to compare the four half-resolution weights against bilinear sampling.",
      metrics: [["Top-left", value ? f(value.weights[0]) : "—", "half-grid weight"],
        ["Top-right", value ? f(value.weights[1]) : "—", "half-grid weight"],
        ["Bottom-left", value ? f(value.weights[2]) : "—", "half-grid weight"],
        ["Bottom-right", value ? f(value.weights[3]) : "—", "half-grid weight"]],
      details: "Four half-grid depths and encoded normal means shift the full-resolution lookup coordinate before bilinear sampling. The two light colors are synthetic input to that resolve. This fixture compares guided and unshifted weights." };
  }
}

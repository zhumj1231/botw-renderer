"use strict";
{
  const M = LabMath, T = Toy, f = Lab.number;
  const palette = {
    ground: ["bea982", "7e899c"].map(M.rgb),
    sky: ["8ebdd2", "182a49"].map(M.rgb),
    scatter: ["b7d9df", "536b95"].map(M.rgb),
    haze: ["e4d7bc", "596787"].map(M.rgb),
    height: ["bdd2bf", "708297"].map(M.rgb),
    light: ["ffe2a8", "a3b7e4"].map(M.rgb),
  };
  const sceneObjects = [T.box([-5, -.5, -28], [5, 0, 5.4], "ab9f82", "ground")];
  for (const [x, z, h, color] of [[-2.4, 2.5, 1, "d79267"], [1.3, -.7, .75, "b9aa76"],
    [-.8, -5.5, 1.3, "8da58d"], [2.6, -11.5, 1.8, "c5a287"],
    [-2.25, -17, 2.35, "8ca38d"], [.65, -23, 2.8, "c08e79"]]) {
    sceneObjects.push(T.box([x - .85, 0, z - .65], [x + .85, h, z + .65], color, "building"));
    const a = [x - .98, h, z - .80], b = [x + .98, h, z - .80];
    const c = [x + .98, h, z + .80], d = [x - .98, h, z + .80];
    const e = [x, h + .62, z - .80], g = [x, h + .62, z + .80];
    sceneObjects.push(T.triangle(a, b, e, "7a5b53"), T.triangle(c, d, g, "895d55"),
      T.triangle(a, e, d, "9f7265"), T.triangle(d, e, g, "9f7265"),
      T.triangle(b, c, e, "986a5f"), T.triangle(c, g, e, "986a5f"));
  }

  Lab.mount({
    controls: [{ key: "night", label: "Palette transition", min: 0, max: 1, value: .15, format: n => f(n * 100, 0) + "% night" },
      { key: "fog", label: "Scatter density", min: 0, max: .92, value: .60 },
      { key: "haze", label: "Ad hoc density", min: 0, max: .72, value: .22 },
      { key: "height", label: "Ground fog", min: 0, max: .55, value: .18 }],
    presets: [{ label: "Clear daylight", values: {} }, { label: "Blue night", values: { night: 1, fog: .38, haze: .34 } },
      { label: "Low fog", values: { fog: .45, haze: .15, height: .5 } },
      { label: "No fog", values: { fog: 0, haze: 0, height: 0 } }],
    play: { key: "night", label: "Fade from day to night", from: 0, to: 1 },
    pick: true,
    caption: "The toy houses occupy different view-space depths. Click one to inspect the air's added color and the light that survives.",
    render(canvas, v, probe) {
      const sky = M.mix(...palette.sky, v.night), colors = ["scatter", "haze", "height"].map(key => M.mix(...palette[key], v.night));
      colors.push([0, 0, 0]);
      const light = M.mix(...palette.light, v.night);
      function result(hit) {
        const z = hit.depth * 12;
        const a = v.fog * (1 - (1 - M.clamp((z - 84) / 295)) ** 1.3);
        const b = v.haze * (1 - (1 - M.clamp((z - 95) / 300)) ** 1.45);
        const h = M.clamp((1.9 - hit.point[1]) / 2.15) * v.height;
        const components = M.fogLayers(a, b, h, 0, colors);
        const surface = T.paint(hit).map((c, i) => c * M.lerp(1, .28, v.night) * (.28 + light[i]));
        return { ...components, z, rgb: M.composeFog(surface, components) };
      }
      const stage = T.view(canvas, {
        eye: [4, 5.8, 14], focus: [0, .6, -8], span: 18.5, objects: sceneObjects,
        sky: [M.scale(sky, .65), sky], shade: hit => result(hit).rgb,
      });
      const initial = stage.project([-.8, 1.0, -4.85]).map(Math.floor);
      const [x, y] = probe || initial;
      const hit = stage.at(x, y), sensed = hit && result(hit);
      T.marker(stage.ctx, x, y);
      T.label(stage.ctx, x + 9, y + 8, sensed ? "T " + f(sensed.transmission) : "sky");
      T.label(stage.ctx, 14, 13, v.night >= .5 ? "Night palette · synthetic" : "Day palette · synthetic");
      const rgbText = c => c ? c.map(x => f(x, 2)).join(" / ") : "—";
      return { metrics: [
        ["View-space depth", sensed ? f(sensed.z, 1) + " m" : "—", "scaled miniature depth"],
        ["Fog RGB", rgbText(sensed?.inscattering), "linear inscattering"],
        ["Transmittance", sensed ? f(sensed.transmission) : "—", "remaining surface signal"],
        ["Scene HDR", rgbText(sensed?.rgb), "fog RGB + transmittance × surface light"],
      ], details: "Layer combination follows the recovered PS108/112/140 fog equations. The miniature uses synthetic day/night colors and layer strengths. Indoor fog is disabled. The day/night slider blends authored toy inputs; it does not run the original weather or sky LUT generator." };
    },
  });
}

"use strict";
{
  const M = LabMath, T = Toy, f = Lab.number;
  const grid = 128;
  const grass = M.rgb("87ac67"), clay = M.rgb("cf9970");
  const parent = (x, z) => .35 + .12 * x + .12 * Math.cos(z * .85);
  const child = (x, z) => parent(x, z) + .53 + .22 * Math.sin((x + 2.3) * 1.5) * Math.cos(z * 1.5);

  function patch(x0, x1, detail, geomorph) {
    const verts = [0, .12, .5, .88, 1].map(v =>
      [0, .12, .5, .88, 1].map(u => {
        const x = M.lerp(x0, x1, u), z = M.lerp(-2.1, 2.1, v);
        const height = detail ? M.terrainHeight(child(x, z), parent(x, z), u, v, grid) : parent(x, z);
        return [x, detail ? M.lerp(child(x, z), height, geomorph) : height, z];
      }));
    const result = [];
    for (let r = 0; r < 4; r++) {
      for (let c = 0; c < 4; c++) {
        const a = verts[r][c], b = verts[r][c + 1], d = verts[r + 1][c], e = verts[r + 1][c + 1];
        result.push(T.triangle(a, d, b, detail ? "91b876" : "99ad70", detail ? "fine" : "parent"),
          T.triangle(b, d, e, detail ? "91b876" : "99ad70", detail ? "fine" : "parent"));
      }
    }
    return { result, verts };
  }

  Lab.mount({
    controls: [{ key: "morph", label: "Geomorph", min: 0, max: 1, value: 1 },
      { key: "gap", label: "Previous surface depth gap", min: 0, max: .6, step: .01, value: .15, format: n => f(n, 2) + " m" },
      { key: "probe", label: "Probe U", min: .05, max: 1, value: .91 }],
    presets: [{ label: "Joined tiles", values: { morph: 1 } },
      { label: "Unmatched seam", values: { morph: 0, probe: 1 } },
      { label: "Retain previous material", values: { gap: 0, morph: 1 } }],
    play: { key: "morph", label: "Join the tiles", from: 0, to: 1 },
    caption: "The raised tile uses a fine height field. Its edge can join the neighboring parent tile while the middle keeps its detail.",
    render(canvas, v) {
      const fine = patch(-3.6, 0, true, v.morph), coarse = patch(0, 3.6, false, v.morph);
      const coefficient = 1.66666662693, weight = M.overlapWeight(v.gap, 0, coefficient, 0);
      const ground = T.box([-3.87, -.4, -2.3], [3.87, -.13, 2.3], "88909b", "base");
      const stage = T.view(canvas, {
        eye: [2.8, 5.6, 8], focus: [0, .35, 0], span: 9.15, objects: [ground, ...fine.result, ...coarse.result],
        shade(hit) {
          if (hit.shape.id !== "fine") return T.paint(hit);
          const oldPatch = Math.abs(hit.point[2]) < .57 && hit.point[0] > -1.7;
          return T.paint(hit, oldPatch ? M.mix(clay, grass, weight) : grass);
        },
      });
      for (const { verts } of [fine, coarse]) {
        for (let i = 0; i < 5; i++) {
          for (let j = 1; j < 5; j++) {
            for (const [a, b] of [[verts[i][j - 1], verts[i][j]], [verts[j - 1][i], verts[j][i]]]) {
              T.line(stage.ctx, stage.project(a), stage.project(b), "#32493a95");
            }
          }
        }
      }
      const x = M.lerp(-3.6, 0, v.probe), z = 0, nativeW = M.morphWeight(v.probe, .5, grid);
      const height = M.lerp(child(x, z), M.terrainHeight(child(x, z), parent(x, z), v.probe, .5, grid), v.morph);
      const p = stage.project([x, height + .045, z]);
      T.marker(stage.ctx, ...p);
      T.label(stage.ctx, p[0] - 52, p[1] + 10, "height probe");
      const left = stage.project([-2.65, .8, -1.35]), right = stage.project([2.2, .45, 1.35]);
      T.label(stage.ctx, ...left, "Child · fine height");
      T.label(stage.ctx, ...right, "Parent · coarse height");
      return {metrics: [
        ["Edge weight", f(nativeW), "128-cell synthetic tile"],
        ["Probe height", f(height, 2) + " m", "fine to parent interpolation"],
        ["Material blend", f(weight), "fresh terrain contribution"],
        ["Seam height gap", f((child(0, 0) - parent(0, 0)) * (1 - v.morph), 2) + " m", "same world point on both tiles"],
      ], details: "w = sat((max(abs(u-.5), abs(v-.5)) - (.5 - 16.5/N)) / (15/N))\nheight = lerp(fine, parent, w), with the second slice selected for w > .01\nOverlap example uses the measured saturated s = 1 case with q = 1, k = 1.66666662693 and no previous normal flag. The clay patch stands for previous G-buffer content."};
    },
  });
}

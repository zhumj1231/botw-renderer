"use strict";
{
  const M = LabMath, T = Toy, f = Lab.number;
  const incoming = ["f2a452", "4eaff0", "f3e4ae", "4d6759", "72d5ac", "b56f9b"].map(M.rgb);
  const neutral = ["647682", "647682", "647682", "647682", "647682", "647682"].map(M.rgb);
  const faceNames = ["+X", "−X", "+Y", "−Y", "+Z", "−Z"];
  const reducedW = 640, reducedH = 360;
  const visibility = new Float64Array(reducedW * reducedH);
  let lastShadow = -1;
  const axes = [[1,0,0],[-1,0,0],[0,1,0],[0,-1,0],[0,0,1],[0,0,-1]];
  // Diffuse-like filtered lookup: every face contributes by cos^2 towards it (the game reads mip 3, 8x8).
  const smoothLookup = (cube, n) => {
    let w = 0, c = [0, 0, 0];
    axes.forEach((a, i) => { const k = Math.max(0, M.dot(n, a)) ** 2; w += k; c = M.add(c, M.scale(cube[i], k)); });
    return M.scale(c, 1 / w);
  };
  const magnitude = n => (Math.abs(n[0]) >= Math.abs(n[1]) && Math.abs(n[0]) >= Math.abs(n[2])) ? (n[0] >= 0 ? 0 : 1) :
    (Math.abs(n[1]) >= Math.abs(n[2])) ? (n[1] >= 0 ? 2 : 3) : (n[2] >= 0 ? 4 : 5);

  Lab.mount({
    controls: [{ key: "frame", label: "Published frames", min: 0, max: 18, step: 1, value: 4, format: n => f(n, 0) },
      { key: "shadow", label: "Occluded field width", min: 0, max: .9, value: .55, format: n => f(n * 100, 0) + "%" },
      { key: "force", label: "Forced-shadow ratio", min: 0, max: 1, value: 1 },
      { key: "smooth", label: "Probe filtering (0 = raw faces, 1 = filtered)", min: 0, max: 1, value: 1, format: n => f(n * 100, 0) + "%" },
      { key: "crop", label: "First-pass crop", min: .8, max: 1, step: .2, value: .8, format: n => f(n * 100, 0) + "%" }],
    presets: [{ label: "Partial refresh", values: {} }, { label: "Raw face lookup (see the six faces)", values: { smooth: 0 } }, { label: "Before updates", values: { frame: 0, shadow: 0 } },
      { label: "After eighteen updates", values: { frame: 18 } }, { label: "Cloud-scale reduction", values: { force: .6 } }],
    play: { key: "frame", label: "Publish six cycles", from: 0, to: 18, duration: 4200 },
    caption: "The sphere is only a preview of the probe: each surface point reads the cubemap towards its normal. Six labelled swatches are the cubemap faces (white outline = refreshed this frame). The analyzer reads a separate visibility image.",
    render(canvas, v) {
      let cube = neutral;
      for (let i = 0; i < v.frame; i++) cube = M.updateCube(cube, incoming, (i + 1));
      const pair = v.frame ? (v.frame % 3) * 2 : -1;
      if (lastShadow !== v.shadow) {
        lastShadow = v.shadow;
        for (let y = 0; y < reducedH; y++) {
          for (let x = 0; x < reducedW; x++) {
            const inside = y > reducedH * .19 && y < reducedH * .81;
            visibility[y * reducedW + x] = inside && Math.abs(x / reducedW - .5) < v.shadow / 2 ? .16 : 1;
          }
        }
      }
      const reduced = M.reduceVisibility(visibility, reducedW, reducedH, v.force, 1, v.crop);
      const stage = T.view(canvas, {
        eye: [4.5, 4.1, 8.1], focus: [0, .65, 0], span: 8.4,
        objects: [T.box([-3.15, -.4, -2.2], [3.15, 0, 2.2], "a99579", "floor"),
          T.sphere([0, 1.04, 0], .91, "ffffff", "probe"),
          T.box([-1.12, 0, -1.1], [1.12, .15, 1.1], "748993", "stand")],
        shade(hit) {
          if (hit.shape.id === "probe") {
            const color = M.mix(cube[magnitude(hit.normal)], smoothLookup(cube, hit.normal), v.smooth);
            return M.scale(color, .63 + .35 * Math.max(0, M.dot(hit.normal, M.norm([.3, 1, 1]))));
          }
          return T.paint(hit, hit.shape.id === "floor" && hit.normal[1] > .9 ? T.tiled(hit, "c9b994", "ac997b") : hit.shape.color);
        },
      });
      const ctx = stage.ctx, y = 221;
      const center = stage.project([0, 1.04, 0]);
      const anchors = [[3.9, 1.0, 0], [-3.9, 1.0, 0], [0, 3.7, 0], [0, -1.0, 0], [0, .9, 3.6], [0, 1.2, -3.2]];
      anchors.forEach((p, i) => {
        const [sx, sy] = stage.project(p), active = pair >= 0 && (i === pair || i === pair + 1);
        T.line(ctx, center, [sx, sy], active ? "#ecffee" : "#5d7a86");
        ctx.fillStyle = M.css(cube[i]); ctx.fillRect(sx - 17, sy - 8, 34, 16);
        ctx.strokeStyle = active ? "#ecffee" : "#13212c"; ctx.lineWidth = active ? 1.8 : 1; ctx.strokeRect(sx - 17, sy - 8, 34, 16);
        T.label(ctx, sx - 8, sy + 9, faceNames[i]);
      });
      for (let i = 0; i < 6; i++) {
        const x = 35 + 75 * i;
        ctx.fillStyle = M.css(cube[i]); ctx.fillRect(x, y, 60, 19);
        const active = pair >= 0 && (i === pair || i === pair + 1);
        ctx.strokeStyle = active ? "#ecffee" : "#4e6771";
        ctx.lineWidth = active ? 1.6 : .7;
        ctx.strokeRect(x, y, 60, 19);
        T.label(ctx, x + 13, y + 23, faceNames[i]);
      }
      const grid = reduced.levels.at(-1).data;
      return { metrics: [
        ["Faces refreshed", pair < 0 ? "—" : faceNames.slice(pair, pair + 2).join(" / "), "observed two-face cadence"],
        ["History weight", "0.80", "remaining weight · fresh 0.20"],
        ["2×2 center sample", f(reduced.exposure), "after forced-shadow ratio"],
        ["Analyzer control", f(reduced.control), "center sample cubed · main-light factor 1"],
      ], details: "First-pass sizes: " + reduced.levels.map(x => x.width + "×" + x.height).join(" → ") +
        "\n2×2 samples: " + Array.from(grid, n => f(n, 4)).join(", ") +
        "\nSynthetic RGB face inputs. 20/80 mix truncates to packed R11G11B10 precision. The visibility reduction rounds each level to R16F. 80% is the native horizontal crop; 100% is a comparison setting." };
    },
  });
}

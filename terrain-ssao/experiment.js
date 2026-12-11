"use strict";
{
  const M = LabMath, T = Toy, f = Lab.number;
  const angleTile = [0, 9, 3, 13, 7, 14, 10, 1, 12, 5, 15, 6, 2, 11, 4, 8];
  const range = 120;
  const points = (x, y, h) => M.aoTapPixels(x, y, h, angleTile[(y % 4) * 4 + x % 4] * Math.PI / 8);
  const cameraDepth = (raw, base) => raw >= 1e3 ? 1e3 : Math.max(1, raw + base - 10);

  Lab.mount({
    controls: [{ key: "wall", label: "Wall height", min: 0, max: 2.1, step: .01, value: 1.25, format: n => f(n, 2) + " m" },
      { key: "depth", label: "Reference depth", min: 8, max: 130, step: 1, value: 18, format: n => f(n, 0) + " m" },
      { key: "enable", label: "SSAO", min: 0, max: 1, step: 1, value: 1, format: n => n ? "On" : "Off" }],
    presets: [{ label: "Contact near a wall", values: {} }, { label: "Open floor", values: { wall: 0 } },
      { label: "Beyond cascade range", values: { depth: 130 } }, { label: "SSAO disabled", values: { enable: 0 } }],
    play: { key: "wall", label: "Raise the wall", from: 0, to: 1.25 },
    pick: true,
    caption: "Click a floor tile near the wall. The four dots show which half-resolution depth cells the receiver reads.",
    render(canvas, v, probe) {
      const platform = T.box([-3.25, -.42, -2.36], [3.25, 0, 2.36], "bfaa87", "floor");
      const objects = [platform];
      if (v.wall > 0) objects.push(
        T.box([-.85, 0, -.55], [1.58, v.wall, -.18], "d58c69", "wall"),
        T.box([-.85, 0, -.18], [-.52, v.wall, .9], "c77f60", "wall"));
      let darkest = 1, suggested = [T.WIDTH >> 1, T.HEIGHT >> 1];
      function sample(frame, x, y) {
        const z = cameraDepth(frame.getDepth(x, y), v.depth);
        const taps = points(x, y, frame.height);
        const samples = taps.map(([a, b]) => cameraDepth(frame.getDepth(a, b), v.depth));
        return { z, taps, samples, ao: M.terrainAo(z, 1, range, samples) };
      }
      const frame = T.view(canvas, {
        eye: [1.2, 4.2, 7.4], focus: [0, .25, 0], span: 8.35, objects,
        shade(hit, x, y, stage) {
          if (hit.shape.id !== "floor" || hit.normal[1] < .9) return T.paint(hit);
          const { ao } = sample(stage, x, y);
          if (ao < darkest && x > 35 && x < stage.width - 35) {
            darkest = ao; suggested = [Math.round(x * T.WIDTH / stage.width), Math.round(y * T.HEIGHT / stage.height)];
          }
          const factor = v.enable ? 1 - .8 * (1 - ao) : 1;
          return M.scale(T.paint(hit, T.tiled(hit, "ddccb0", "c4ae8e")), factor);
        },
      });
      const fallback = frame.project([0, 0, .38]).map(Math.floor);
      const [x, y] = probe || (darkest < 1 ? suggested : fallback);
      const receiver = frame.at(x, y);
      const active = receiver?.shape.id === "floor" && receiver.normal[1] > .9;
      const { z, taps, samples, ao } = sample(frame, x, y);
      const shown = v.enable && active ? ao : 1;
      if (active) for (const [i, [a, b]] of taps.entries()) {
        T.line(frame.ctx, [x, y], [a, b], "#85ead695");
        T.marker(frame.ctx, a, b, i < 2 ? "#ffd58e" : "#9dc7ff", 3.2);
      }
      T.marker(frame.ctx, x, y);
      T.label(frame.ctx, x + 9, y + 9, active ? "receiver · " + f(shown) : "pick a floor tile");
      return { metrics: [
        ["Receiver Z", receiver ? f(z, 2) + " m" : "—", "positive view-space depth"],
        ["A taps", active ? samples.slice(0, 2).map(d => f(d, 2)).join(" / ") : "—", "two opposing depth reads, metres"],
        ["B taps", active ? samples.slice(2).map(d => f(d, 2)).join(" / ") : "—", "second rotated axis, metres"],
        ["Ambient visibility", f(shown), Math.round(shown * 255) + " / 255 · UNORM8"],
      ], details: "PS 128 four depth taps with a fixed synthetic 4×4 rotation tile. Linear depths come from the toy camera and wall.\nOnly the floor receives AO here. Any visible geometry can write a depth tap. At Z ≥ 120 m the shader returns 1." };
    },
  });
}

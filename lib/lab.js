"use strict";

const Lab = (() => {
  const $ = id => document.getElementById(id);
  const { clamp } = LabMath;
  const number = (x, digits = 3) => x.toFixed(digits);

  function mount(spec) {
    const canvas = $("stage");
    function sizeCanvas() {
      const dpr = Math.min(window.devicePixelRatio || 1, 3);
      const cssW = canvas.clientWidth || 1080;
      const scale = Math.max(2, Math.min(4, (cssW / Toy.WIDTH) * dpr));
      const w = Math.round(Toy.WIDTH * scale);
      const h = Math.round(Toy.HEIGHT * scale);
      if (canvas.width !== w || canvas.height !== h) {
        canvas.width = w;
        canvas.height = h;
        return true;
      }
      return false;
    }
    sizeCanvas();
    const form = $("controls");
    const values = {};
    const inputs = {};
    let probe = null;
    let pending = 0;
    let frame = 0;
    let startedAt = 0;

    const presetLabel = document.createElement("label");
    const presets = document.createElement("select");
    presets.id = "preset";
    presetLabel.htmlFor = presets.id;
    presetLabel.append("Preset", presets);
    presets.add(new Option("Custom", ""));
    spec.presets.forEach(({ label }, index) => presets.add(new Option(label, String(index))));
    form.append(presetLabel);

    for (const control of spec.controls) {
      const label = document.createElement("label");
      const input = document.createElement("input");
      const value = document.createElement("output");
      input.type = "range";
      input.id = control.key;
      input.min = control.min;
      input.max = control.max;
      input.step = control.step || .01;
      label.htmlFor = input.id;
      value.htmlFor = input.id;
      label.append(control.label, value, input);
      form.append(label);
      inputs[control.key] = { input, value, control };
      values[control.key] = control.value;
      input.addEventListener("input", () => {
        stop();
        values[control.key] = Number(input.value);
        presets.value = "";
        refresh();
      });
    }

    function render() {
      pending = 0;
      sizeCanvas();
      for (const [key, { input, value, control }] of Object.entries(inputs)) {
        input.value = values[key];
        value.textContent = control.format ? control.format(values[key]) : number(values[key], 2);
      }
      const result = spec.render(canvas, values, probe);
      $("readout").replaceChildren(...result.metrics.map(([title, display, detail], i) => {
        const card = document.createElement("div");
        card.className = "metric panel" + (i === result.metrics.length - 1 ? " final" : "");
        const name = document.createElement("span");
        name.textContent = title;
        const output = document.createElement("strong");
        output.textContent = display;
        const detailText = document.createElement("small");
        detailText.textContent = detail;
        card.append(name, output, detailText);
        return card;
      }));
      $("scene-caption").textContent = result.caption || spec.caption;
      if (result.details) $("debug").textContent = result.details;
    }

    function refresh() {
      if (!pending) pending = requestAnimationFrame(render);
    }

    function apply(index) {
      stop();
      const preset = spec.presets[index];
      if (!preset) return;
      presets.value = String(index);
      probe = null;
      for (const control of spec.controls) values[control.key] = preset.values[control.key] ?? control.value;
      refresh();
    }

    const action = $("play");
    function stop() {
      if (frame) cancelAnimationFrame(frame);
      frame = 0;
      action.textContent = spec.play.label;
      action.setAttribute("aria-pressed", "false");
    }

    action.textContent = spec.play.label;
    action.addEventListener("click", () => {
      if (frame) { stop(); return; }
      presets.value = "";
      const sweep = spec.play;
      action.textContent = "Pause";
      action.setAttribute("aria-pressed", "true");
      startedAt = performance.now();
      let last = -Infinity;
      function tick(now) {
        const time = clamp((now - startedAt) / (sweep.duration || 3200));
        if (now - last >= 65 || time === 1) {
          const cfg = inputs[sweep.key].control;
          const step = cfg.step || .01;
          const value = sweep.from + (sweep.to - sweep.from) * time;
          values[sweep.key] = clamp(Math.round(value / step) * step, cfg.min, cfg.max);
          last = now;
          refresh();
        }
        if (time < 1) frame = requestAnimationFrame(tick);
        else stop();
      }
      frame = requestAnimationFrame(tick);
    });

    if (spec.pick) {
      let dragging = false;
      function pickAt(event) {
        const bounds = canvas.getBoundingClientRect();
        probe = [clamp(Math.floor((event.clientX - bounds.left) * Toy.WIDTH / bounds.width), 0, Toy.WIDTH - 1),
          clamp(Math.floor((event.clientY - bounds.top) * Toy.HEIGHT / bounds.height), 0, Toy.HEIGHT - 1)];
        refresh();
      }
      canvas.addEventListener("pointerdown", event => {
        dragging = true;
        canvas.setPointerCapture(event.pointerId);
        pickAt(event);
      });
      canvas.addEventListener("pointermove", event => {
        if (dragging) pickAt(event);
      });
      canvas.addEventListener("pointerup", event => {
        dragging = false;
        if (canvas.hasPointerCapture(event.pointerId)) canvas.releasePointerCapture(event.pointerId);
      });
    }
    window.addEventListener("resize", () => { if (sizeCanvas()) refresh(); });
    presets.addEventListener("change", () => { if (presets.value) apply(Number(presets.value)); });
    apply(spec.start || 0);
  }

  return { mount, number };
})();

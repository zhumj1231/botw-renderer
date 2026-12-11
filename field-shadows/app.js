"use strict";

const model = window.FieldShadows;
const byId = id => document.getElementById(id);
const inputs = {
  preset: byId("preset"),
  x: byId("receiver-x"),
  z: byId("receiver-z"),
  time: byId("time"),
  scale: byId("scale"),
  previous: byId("previous"),
  baked: byId("baked"),
  caster: byId("caster"),
};

const dpr = Math.max(1, Math.min(window.devicePixelRatio || 1, 3));
const canvas = byId("ground");
const groundW = canvas.width;
const groundH = canvas.height;
if (dpr > 1) {
  canvas.width = Math.round(groundW * dpr);
  canvas.height = Math.round(groundH * dpr);
}
const ground = canvas.getContext("2d");
const zoomCanvas = byId("zoom");
const zoomW = zoomCanvas.width;
const zoomH = zoomCanvas.height;
if (dpr > 1) {
  zoomCanvas.width = Math.round(zoomW * dpr);
  zoomCanvas.height = Math.round(zoomH * dpr);
}
const zoom = zoomCanvas.getContext("2d");
const heat = document.createElement("canvas");
heat.width = 420;
heat.height = 116;
const heatContext = heat.getContext("2d");
const sceneTexture = document.createElement("canvas");
sceneTexture.width = heat.width;
sceneTexture.height = heat.height;
const sceneContext = sceneTexture.getContext("2d");
const sceneCanvas = byId("scene");
const sceneW = sceneCanvas.width;
const sceneH = sceneCanvas.height;
const scene = window.createFieldScene(sceneCanvas, sceneTexture, model.CASTER);
const sweep = byId("sweep");
let sweepFrame = 0;
const chart = { left: 62, top: 42, width: 808, height: 284 };
const depthLimit = 140;
const xLimit = 4;
const names = ["Near", "Middle", "Far"];
const visibilityColor = [242, 193, 110];
const shadowColor = [24, 40, 65];
const shadedFloor = [54, 69, 85];
const litFloor = [218, 197, 149];
let heatKey = "";

function chartX(z) { return chart.left + chart.width * z / depthLimit; }
function chartY(x) { return chart.top + chart.height * (x + xLimit) / (2 * xLimit); }
function clamp(value, lo, hi) { return Math.max(lo, Math.min(hi, value)); }
function fmt(value) { return value === null ? "—" : value.toFixed(3); }

function text(id, value) {
  byId(id).textContent = value;
}

function renderHeat(settings) {
  const key = JSON.stringify(settings);
  if (key === heatKey) return;
  heatKey = key;
  const frame = heatContext.createImageData(heat.width, heat.height);
  const floor = sceneContext.createImageData(heat.width, heat.height);
  let index = 0;
  for (let y = 0; y < heat.height; y += 1) {
    const x = (y + 0.5) / heat.height * 2 * xLimit - xLimit;
    for (let column = 0; column < heat.width; column += 1) {
      const z = (column + 0.5) / heat.width * depthLimit;
      const v = model.evaluate(x, z, settings).final;
      for (let channel = 0; channel < 3; channel += 1) {
        frame.data[index] = shadowColor[channel] + (visibilityColor[channel] - shadowColor[channel]) * v;
        floor.data[index] = shadedFloor[channel] + (litFloor[channel] - shadedFloor[channel]) * v;
        index += 1;
      }
      frame.data[index] = floor.data[index] = 255;
      index += 1;
    }
  }
  heatContext.putImageData(frame, 0, 0);
  sceneContext.putImageData(floor, 0, 0);
}

function drawGround(x, z) {
  const { left, top, width, height } = chart;
  ground.setTransform(dpr, 0, 0, dpr, 0, 0);
  ground.clearRect(0, 0, groundW, groundH);
  ground.imageSmoothingEnabled = false;
  ground.drawImage(heat, left, top, width, height);
  ground.lineWidth = 1;
  ground.strokeStyle = "#465b72";
  ground.strokeRect(left, top, width, height);
  ground.font = "14px ui-monospace, Consolas, monospace";
  ground.textBaseline = "middle";
  ground.textAlign = "right";
  ground.fillStyle = "#a8bacd";
  for (const tick of [-4, -2, 0, 2, 4]) {
    const y = chartY(tick);
    ground.fillText(String(tick), left - 12, y);
    ground.strokeStyle = "#0c11184d";
    ground.beginPath();
    ground.moveTo(left, y);
    ground.lineTo(left + width, y);
    ground.stroke();
  }
  ground.textAlign = "center";
  for (let tick = 0; tick <= depthLimit; tick += 20) {
    const px = chartX(tick);
    ground.fillText(String(tick), px, top + height + 15);
  }
  ground.fillText("View-space depth (m)", left + width / 2, top + height + 37);
  ground.save();
  ground.translate(13, top + height / 2);
  ground.rotate(-Math.PI / 2);
  ground.fillText("Receiver X (m)", 0, 0);
  ground.restore();

  for (const [from, to, label] of [[0, 10, "Near"], [10, 26.5, "Middle"],
    [26.5, 80, "Far"], [80, 100, "Blend"], [100, 140, "Baked"]]) {
    ground.fillStyle = "#152435";
    ground.fillRect(chartX(from) + 1, 12, chartX(to) - chartX(from) - 2, 22);
    ground.fillStyle = "#b8cde0";
    ground.fillText(label, chartX((from + to) / 2), 23);
  }

  ground.strokeStyle = "#13202d";
  ground.setLineDash([4, 4]);
  for (const boundary of [10, 26.5, 80, 100, 120]) {
    ground.beginPath();
    ground.moveTo(chartX(boundary), top);
    ground.lineTo(chartX(boundary), top + height);
    ground.stroke();
  }
  ground.strokeStyle = "#eaf3facc";
  ground.strokeRect(chartX(5), chartY(-2), chartX(130) - chartX(5), chartY(0) - chartY(-2));
  ground.setLineDash([]);

  const px = chartX(z);
  const py = chartY(x);
  ground.fillStyle = "#0c1118";
  ground.strokeStyle = "#78ddce";
  ground.lineWidth = 3;
  ground.beginPath();
  ground.arc(px, py, 8, 0, Math.PI * 2);
  ground.fill();
  ground.stroke();
  ground.fillStyle = "#78ddce";
  ground.fillRect(px - 2, py - 2, 4, 4);
}

function drawZoom(reading, casterEnabled) {
  zoom.setTransform(dpr, 0, 0, dpr, 0, 0);
  zoom.clearRect(0, 0, zoomW, zoomH);
  const size = model.MAP_SIZE;
  const [u, v] = reading.uvDepth;
  const ix = Math.floor(u * size) - 3;
  const iy = Math.floor(v * size) - 2;
  const left = 38;
  const top = 13;
  const unit = 32;
  const depthMap = casterEnabled ? model.depthMaps[reading.cascade] : model.emptyDepthMap;
  for (let y = 0; y < 5; y += 1) {
    for (let x = 0; x < 7; x += 1) {
      const column = clamp(ix + x, 0, size - 1);
      const row = clamp(iy + y, 0, size - 1);
      const value = depthMap[row * size + column];
      zoom.fillStyle = value === 1 ? "#d0a969" : "#24394f";
      zoom.fillRect(left + x * unit, top + y * unit, unit - 1, unit - 1);
    }
  }
  zoom.textAlign = "center";
  zoom.textBaseline = "middle";
  zoom.font = "12px ui-monospace, Consolas, monospace";
  reading.taps.forEach((tap, i) => {
    const [du, dv] = model.TAPS[i];
    const x = left + ((u + du) * size - ix) * unit;
    const y = top + ((v + dv) * size - iy) * unit;
    zoom.beginPath();
    zoom.arc(x, y, 10, 0, Math.PI * 2);
    zoom.fillStyle = "#101925";
    zoom.fill();
    zoom.lineWidth = 1.5;
    zoom.strokeStyle = tap > 0.5 ? "#78ddce" : "#f0bd7c";
    zoom.stroke();
    zoom.fillStyle = "#f1f5f9";
    zoom.fillText(String(i + 1), x, y + 0.5);
  });
  zoom.fillStyle = "#a8bacd";
  zoom.fillText("Receiver neighborhood in UV", 150, 188);
}

function render(keepFocus = false) {
  const x = Number(inputs.x.value);
  const z = Number(inputs.z.value);
  const minute = Number(inputs.time.value);
  const scale = Number(inputs.scale.value);
  const settings = {
    baked: model.bakedAt(minute / 60),
    scale,
    previousEnabled: inputs.previous.checked,
    bakedEnabled: inputs.baked.checked,
    casterEnabled: inputs.caster.checked,
  };
  const reading = model.evaluate(x, z, settings);
  const preset = model.CASES.find(c => c.key === inputs.preset.value);

  text("z-value", z.toFixed(1) + " m");
  text("x-value", x.toFixed(2) + " m");
  text("time-value", String(Math.floor(minute / 60)).padStart(2, "0") + ":" + String(minute % 60).padStart(2, "0"));
  text("scale-value", scale.toFixed(2));
  text("cascade", reading.raw === null ? "Dynamic sampling skipped" : names[reading.cascade] + " cascade");
  text("raw", fmt(reading.raw));
  text("filtered", fmt(reading.filtered));
  text("dynamic", fmt(reading.dynamic));
  text("final", fmt(reading.final));
  text("raw-detail", reading.raw === null ? "Receiver is beyond the dynamic range" : "Mean of four comparison samples");
  text("previous-detail", reading.previous === null ? "Previous cascade not sampled" : "× " + fmt(reading.previous) + " from previous cascade");
  text("baked-detail", settings.bakedEnabled
    ? "Blend weight " + reading.bakedFade.toFixed(2) + " · baked " + fmt(settings.baked)
    : "Baked shadow blend disabled");
  text("expected", preset ? "Reference " + fmt(preset.expected) : "After baked blend and depth shadow scale");
  text("map-caption", reading.raw === null
    ? "No shadow-map comparisons at this receiver depth."
    : "Each numbered tap compares a biased receiver depth against the shadow map.");
  const taps = reading.taps.map((tap, i) => {
    const item = document.createElement("li");
    const value = document.createElement("b");
    value.textContent = fmt(tap);
    item.append((i + 1) + " · ", value);
    return item;
  });
  byId("taps").replaceChildren(...taps);
  renderHeat(settings);
  scene.draw(x, z, reading.final, settings.casterEnabled, keepFocus);
  drawGround(x, z);
  drawZoom(reading, settings.casterEnabled);
}

function setPreset(value) {
  stopSweep();
  const preset = model.CASES.find(c => c.key === value);
  if (preset) {
    inputs.x.value = preset.x;
    inputs.z.value = preset.z;
    inputs.scale.value = preset.scale;
    inputs.time.value = 750;
    inputs.previous.checked = true;
    inputs.baked.checked = true;
    inputs.caster.checked = true;
  }
  render();
}

for (const preset of model.CASES) {
  inputs.preset.add(new Option(preset.label, preset.key));
}
inputs.preset.value = "middle-edge";
inputs.preset.addEventListener("change", () => setPreset(inputs.preset.value));
for (const [key, input] of Object.entries(inputs)) {
  if (key === "preset") continue;
  input.addEventListener("input", () => {
    stopSweep();
    inputs.preset.value = "";
    render();
  });
}
canvas.addEventListener("click", event => {
  const rect = canvas.getBoundingClientRect();
  const localX = (event.clientX - rect.left) * groundW / rect.width;
  const localY = (event.clientY - rect.top) * groundH / rect.height;
  if (localX < chart.left || localX > chart.left + chart.width ||
      localY < chart.top || localY > chart.top + chart.height) return;
  moveReceiver(((localY - chart.top) / chart.height * 2 - 1) * xLimit,
    (localX - chart.left) / chart.width * depthLimit);
});

function pickScene(event) {
  const rect = sceneCanvas.getBoundingClientRect();
  return scene.receiverAt((event.clientX - rect.left) * sceneW / rect.width,
    (event.clientY - rect.top) * sceneH / rect.height);
}

let draggingScene = false;
sceneCanvas.addEventListener("pointerdown", event => {
  const picked = pickScene(event);
  if (!picked) return;
  draggingScene = true;
  sceneCanvas.setPointerCapture(event.pointerId);
  sceneCanvas.style.cursor = "grabbing";
  scene.setHover(null);
  moveReceiver(picked.x, picked.depth, true);
});
sceneCanvas.addEventListener("pointermove", event => {
  const picked = pickScene(event);
  if (draggingScene) {
    if (picked) moveReceiver(picked.x, picked.depth, true);
    return;
  }
  sceneCanvas.style.cursor = picked ? "grab" : "default";
  scene.setHover(picked);
  render(true);
});
sceneCanvas.addEventListener("pointerup", event => {
  if (!draggingScene) return;
  draggingScene = false;
  if (sceneCanvas.hasPointerCapture(event.pointerId)) sceneCanvas.releasePointerCapture(event.pointerId);
  const picked = pickScene(event);
  sceneCanvas.style.cursor = picked ? "grab" : "default";
  scene.setHover(picked);
  render(true);
});
sceneCanvas.addEventListener("pointerleave", () => {
  if (draggingScene) return;
  scene.setHover(null);
  sceneCanvas.style.cursor = "default";
  render(true);
});

function updateZoom(next) {
  const z = scene.setZoom(next);
  text("zoom-reset", Math.round(z * 100) + "%");
  render(true);
}
sceneCanvas.addEventListener("wheel", event => {
  event.preventDefault();
  const factor = event.deltaY < 0 ? 1.12 : 1 / 1.12;
  updateZoom(scene.getZoom() * factor);
}, { passive: false });
byId("zoom-in").addEventListener("click", () => updateZoom(scene.getZoom() * 1.2));
byId("zoom-out").addEventListener("click", () => updateZoom(scene.getZoom() / 1.2));
byId("zoom-reset").addEventListener("click", () => updateZoom(1));

function moveReceiver(x, z, keepFocus = false) {
  stopSweep();
  inputs.x.value = Math.round(x * 20) / 20;
  inputs.z.value = Math.round(z * 10) / 10;
  inputs.preset.value = "";
  render(keepFocus);
}

function stopSweep() {
  if (sweepFrame) cancelAnimationFrame(sweepFrame);
  sweepFrame = 0;
  sweep.textContent = "Sweep receiver";
  sweep.setAttribute("aria-pressed", "false");
}

sweep.addEventListener("click", () => {
  if (sweepFrame) {
    stopSweep();
    return;
  }

  inputs.preset.value = "";
  sweep.textContent = "Stop sweep";
  sweep.setAttribute("aria-pressed", "true");
  const start = performance.now();
  function advance(now) {
    const progress = clamp((now - start) / 3200, 0, 1);
    inputs.x.value = Math.round((-1.5 + 3 * progress) * 20) / 20;
    render();
    if (progress < 1) sweepFrame = requestAnimationFrame(advance);
    else stopSweep();
  }
  sweepFrame = requestAnimationFrame(advance);
});

setPreset(inputs.preset.value);

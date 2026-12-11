"use strict";

const Toy = (() => {
  const { add, clamp, cross, dot, norm, rgb, scale, srgb, sub } = LabMath;
  const WIDTH = 520, HEIGHT = 272;
  const RAY_SCALE = 2;
  let bufferCanvas = null, bufferCtx = null, bufferImage = null;
  const unitLight = norm([-.65, 1, .55]);
  const box = (min, max, color, id = "") => ({ type: "box", min, max, color: rgb(color), id });
  const sphere = (center, radius, color, id = "") => ({ type: "sphere", center, radius, color: rgb(color), id });
  const triangle = (a, b, c, color, id = "") => {
    const edgeA = sub(b, a), edgeB = sub(c, a);
    let n = norm(cross(edgeA, edgeB));
    if (n[1] < 0) n = scale(n, -1);
    return { type: "triangle", a, edgeA, edgeB, n, color: rgb(color), id };
  };

  function intersectBox(origin, inv, shape) {
    let near = -Infinity, far = Infinity, face = 0;
    for (let axis = 0; axis < 3; axis++) {
      if (!Number.isFinite(inv[axis])) {
        if (origin[axis] < shape.min[axis] || origin[axis] > shape.max[axis]) return null;
        continue;
      }
      const a = (shape.min[axis] - origin[axis]) * inv[axis];
      const b = (shape.max[axis] - origin[axis]) * inv[axis];
      if (Math.min(a, b) > near) {
        near = Math.min(a, b);
        face = axis;
      }
      far = Math.min(far, Math.max(a, b));
      if (near > far) return null;
    }
    if (near < 0) return null;
    const normal = [0, 0, 0];
    normal[face] = inv[face] < 0 ? 1 : -1;
    return { t: near, normal };
  }

  function intersectSphere(origin, dir, shape) {
    const rel = sub(origin, shape.center);
    const b = dot(rel, dir), radius2 = shape.radius ** 2;
    const discriminant = b * b - (dot(rel, rel) - radius2);
    if (discriminant < 0) return null;
    const t = -b - Math.sqrt(discriminant);
    if (t < 0) return null;
    return { t, normal: scale(add(rel, scale(dir, t)), 1 / shape.radius) };
  }

  function prepareTriangle(dir, shape) {
    const p = cross(dir, shape.edgeB);
    return { ...shape, p, invDet: 1 / dot(shape.edgeA, p) };
  }

  function intersectTriangle(origin, dir, shape) {
    if (!Number.isFinite(shape.invDet)) return null;
    const relative = sub(origin, shape.a);
    const u = dot(relative, shape.p) * shape.invDet;
    if (u < 0 || u > 1) return null;
    const q = cross(relative, shape.edgeA);
    const v = dot(dir, q) * shape.invDet;
    if (v < 0 || u + v > 1) return null;
    const t = dot(shape.edgeB, q) * shape.invDet;
    return t >= 0 ? { t, normal: shape.n } : null;
  }

  function paint(hit, base = hit.shape.color, ambient = .24) {
    const exposure = ambient + .72 * Math.max(0, dot(hit.normal, unitLight));
    return scale(base, exposure);
  }

  function tiled(hit, light = "d8c798", dark = "b7a77f", size = .72) {
    const x = hit.point[0] / size, z = hit.point[2] / size;
    const ix = Math.floor(x), iz = Math.floor(z);
    if (Math.min(x - ix, z - iz) < .026) return scale(rgb(dark), .62);
    return (ix + iz) % 2 ? rgb(light) : rgb(dark);
  }

  function view(canvas, scene) {
    const rw = WIDTH * RAY_SCALE, rh = HEIGHT * RAY_SCALE;
    const eye = scene.eye || [8, 6, 10], focus = scene.focus || [0, .3, 0];
    const dir = norm(sub(focus, eye)), inv = dir.map(x => 1 / x);
    const right = norm(cross(dir, [0, 1, 0])), up = cross(right, dir);
    const span = scene.span || 9;
    const step = span / rw;
    const left = add(eye, add(scale(right, -span / 2), scale(up, step * rh / 2)));
    const objects = scene.objects.map(o => o.type === "triangle" ? prepareTriangle(dir, o) : o);
    const hits = new Array(rw * rh), depth = new Float64Array(hits.length).fill(1e3);
    for (let y = 0; y < rh; y++) {
      const row = add(left, scale(up, -(y + .5) * step));
      for (let x = 0; x < rw; x++) {
        const origin = add(row, scale(right, (x + .5) * step));
        let t = 1e3, surface, normal;
        for (const shape of objects) {
          const sample = shape.type === "box" ? intersectBox(origin, inv, shape) :
            shape.type === "sphere" ? intersectSphere(origin, dir, shape) : intersectTriangle(origin, dir, shape);
          if (sample && sample.t < t) {
            t = sample.t; surface = shape; normal = sample.normal;
          }
        }
        const index = y * rw + x;
        if (!surface) continue;
        depth[index] = t;
        hits[index] = { point: add(origin, scale(dir, t)), depth: t, normal, shape: surface, dir };
      }
    }
    const background = scene.sky || [rgb("233641"), rgb("11202c")];
    if (!bufferCanvas || bufferCanvas.width !== rw || bufferCanvas.height !== rh) {
      bufferCanvas = document.createElement("canvas");
      bufferCanvas.width = rw;
      bufferCanvas.height = rh;
      bufferCtx = bufferCanvas.getContext("2d");
      bufferImage = bufferCtx.createImageData(rw, rh);
    }
    const image = bufferImage;
    const renderFrame = {
      hits, depth, width: rw, height: rh, dir, eye,
      at: (x, y) => hits[clamp(Math.round(y), 0, rh - 1) * rw + clamp(Math.round(x), 0, rw - 1)],
      getDepth: (x, y) => depth[clamp(Math.round(y), 0, rh - 1) * rw + clamp(Math.round(x), 0, rw - 1)],
      project(p) {
        const v = sub(p, eye);
        return [(dot(v, right) / span + .5) * rw, rh / 2 - dot(v, up) / step];
      },
    };
    if (scene.prepare) scene.prepare(renderFrame);
    for (let y = 0; y < rh; y++) {
      const shade = y / (rh - 1);
      const sky = LabMath.mix(background[0], background[1], shade);
      for (let x = 0; x < rw; x++) {
        const i = y * rw + x, hit = hits[i];
        let color = hit ? scene.shade(hit, x, y, renderFrame) : sky;
        if (scene.post) color = scene.post(color, x, y, renderFrame);
        if (scene.display) color = scene.display(color);
        for (let c = 0; c < 3; c++) image.data[i * 4 + c] = Math.round(srgb(color[c]) * 255);
        image.data[i * 4 + 3] = 255;
      }
    }
    bufferCtx.putImageData(image, 0, 0);
    const ctx = canvas.getContext("2d");
    ctx.setTransform(canvas.width / WIDTH, 0, 0, canvas.height / HEIGHT, 0, 0);
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(bufferCanvas, 0, 0, WIDTH, HEIGHT);
    const logicalStep = span / WIDTH;
    const frame = {
      hits, depth, width: WIDTH, height: HEIGHT, dir, eye,
      at: (x, y) => hits[clamp(Math.round(y * RAY_SCALE), 0, rh - 1) * rw + clamp(Math.round(x * RAY_SCALE), 0, rw - 1)],
      getDepth: (x, y) => depth[clamp(Math.round(y * RAY_SCALE), 0, rh - 1) * rw + clamp(Math.round(x * RAY_SCALE), 0, rw - 1)],
      project(p) {
        const v = sub(p, eye);
        return [(dot(v, right) / span + .5) * WIDTH, HEIGHT / 2 - dot(v, up) / logicalStep];
      },
    };
    return { ctx, ...frame };
  }

  function marker(ctx, x, y, color = "#85ead6", radius = 5.5) {
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, Math.PI * 2);
    ctx.lineWidth = 3;
    ctx.strokeStyle = "#101923";
    ctx.stroke();
    ctx.lineWidth = 1.5;
    ctx.strokeStyle = color;
    ctx.stroke();
  }

  function label(ctx, x, y, value, tone = "#d7e8ed") {
    ctx.font = "10px Consolas, monospace";
    const width = ctx.measureText(value).width + 12;
    x = clamp(x, 6, WIDTH - width - 6);
    y = clamp(y, 6, HEIGHT - 20);
    ctx.fillStyle = "#13212ce8";
    ctx.fillRect(x, y, width, 15);
    ctx.fillStyle = tone;
    ctx.fillText(value, x + 6, y + 10.5);
  }

  function line(ctx, a, b, color = "#85ead6") {
    ctx.beginPath(); ctx.moveTo(...a); ctx.lineTo(...b);
    ctx.strokeStyle = color; ctx.lineWidth = 1;
    ctx.stroke();
  }

  return { WIDTH, HEIGHT, box, sphere, triangle, view, paint, tiled, marker, line, label };
})();

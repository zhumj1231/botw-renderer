"use strict";

window.createFieldScene = function createFieldScene(canvas, groundTexture, caster) {
  const ctx = canvas.getContext("2d");
  const logicalW = canvas.width;
  const logicalH = canvas.height;
  const dpr = Math.max(1, Math.min(window.devicePixelRatio || 1, 3));
  if (dpr > 1) {
    canvas.width = Math.round(logicalW * dpr);
    canvas.height = Math.round(logicalH * dpr);
  }
  const angle = Math.PI / 8;
  const rise = Math.sin(Math.PI / 4.1);
  const heightScale = Math.cos(Math.PI / 4.1);
  const cos = Math.cos(angle);
  const sin = Math.sin(angle);
  const baseScale = 34;
  let zoomLevel = 1;
  let scale = baseScale;
  const xLimit = 4;
  const zLimit = 140;
  const halfDepth = 16;
  const originX = logicalW / 2;
  const originY = logicalH / 2 + 12;
  let focusDepth = 20;
  let hoverPoint = null;

  function project(x, y, z) {
    const d = z - focusDepth;
    return [
      originX + scale * (cos * d + sin * x),
      originY + scale * (rise * (cos * x - sin * d) - heightScale * y),
    ];
  }

  function polygon(points, fill, stroke) {
    ctx.beginPath();
    points.forEach(([x, y], index) => index === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y));
    ctx.closePath();
    if (fill) {
      ctx.fillStyle = fill;
      ctx.fill();
    }
    if (stroke) {
      ctx.strokeStyle = stroke;
      ctx.stroke();
    }
  }

  function line(a, b, color, width = 1) {
    ctx.beginPath();
    ctx.moveTo(...a);
    ctx.lineTo(...b);
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.stroke();
  }

  function block(x0, x1, y0, y1, z0, z1, colors) {
    const p = project(x0, y1, z0);
    const q = project(x1, y1, z0);
    const r = project(x1, y1, z1);
    const s = project(x0, y1, z1);
    ctx.lineWidth = 1;
    polygon([p, q, project(x1, y0, z0), project(x0, y0, z0)], colors.end, colors.edge);
    polygon([q, r, project(x1, y0, z1), project(x1, y0, z0)], colors.side, colors.edge);
    polygon([p, q, r, s], colors.top, colors.edge);
  }

  function drawGround(start, end) {
    block(-xLimit, xLimit, -0.58, 0, start, end, {
      side: "#5b5447", end: "#77705e", top: "#b4a68b", edge: "#202a31",
    });
    const [left, top] = project(-xLimit, 0, start);
    ctx.save();
    ctx.setTransform(scale * cos, -scale * rise * sin, scale * sin, scale * rise * cos, left, top);
    ctx.imageSmoothingEnabled = true;
    ctx.drawImage(groundTexture,
      groundTexture.width * start / zLimit, 0, groundTexture.width * (end - start) / zLimit, groundTexture.height,
      0, 0, end - start, 2 * xLimit);
    ctx.restore();

    for (let x = -xLimit; x <= xLimit; x += 1) {
      line(project(x, 0, start), project(x, 0, end), "#17253646");
    }
    for (let z = Math.ceil(start); z <= end; z += 1) {
      const seam = z % 5 === 0 ? "#17253670" : "#17253646";
      line(project(-xLimit, 0, z), project(xLimit, 0, z), seam);
    }
    const border = "#dfd3bab0";
    line(project(-xLimit, 0, start), project(xLimit, 0, start), border);
    line(project(xLimit, 0, start), project(xLimit, 0, end), border);
  }

  function drawCanopy(start, end) {
    const z0 = Math.max(caster.zMin, start);
    const z1 = Math.min(caster.zMax, end);
    if (z1 <= z0) return;
    const high = caster.y + 0.2;
    block(caster.xMin, caster.xMax, caster.y, high, z0, z1, {
      side: "#a25c43", end: "#c27750", top: "#ecab73", edge: "#432d2c",
    });
    line(project(caster.xMax, high, z0), project(caster.xMax, high, z1), "#ffe0a9");
    for (let z = Math.ceil(z0 / 2) * 2; z < z1; z += 2) {
      line(project(caster.xMin, high, z), project(caster.xMax, high, z), "#7b464071");
    }
    if (caster.zMax > end) {
      ctx.save();
      ctx.setLineDash([3, 4]);
      line(project(caster.xMin, high, z1), project(caster.xMax, high, z1), "#ffe0a9");
      ctx.restore();
    }
  }

  function drawHover(point) {
    if (!point) return;
    const [hx, hy] = project(point.x, 0, point.depth);
    ctx.save();
    ctx.beginPath();
    ctx.ellipse(hx, hy, 14 * zoomLevel, 7.5 * zoomLevel, -0.17, 0, Math.PI * 2);
    ctx.setLineDash([4, 3]);
    ctx.lineWidth = 1.6;
    ctx.strokeStyle = "#83f3dcaa";
    ctx.stroke();
    ctx.restore();
  }

  function drawReceiver(x, z, visibility) {
    const [px, py] = project(x, 0, z);
    const [tx, ty] = project(x, 1.56, z);
    ctx.beginPath();
    ctx.ellipse(px, py, 16 * zoomLevel, 8.5 * zoomLevel, -0.17, 0, Math.PI * 2);
    ctx.fillStyle = "#172630c8";
    ctx.fill();
    ctx.lineWidth = 2.2;
    ctx.strokeStyle = "#83f3dc";
    ctx.stroke();
    const brightness = 0.50 + 0.50 * visibility;
    const tint = (red, green, blue) =>
      "rgb(" + [red, green, blue].map(channel => Math.round(brightness * channel)).join(",") + ")";
    block(x - 0.38, x + 0.38, 0.06, 1.18, z - 0.35, z + 0.35, {
      side: tint(72, 177, 161), end: tint(92, 201, 181), top: tint(139, 234, 213), edge: "#173540",
    });
    const headR = Math.max(8, 9.5 * zoomLevel);
    ctx.beginPath();
    ctx.arc(tx, ty, headR, 0, Math.PI * 2);
    const head = ctx.createRadialGradient(tx - headR * 0.28, ty - headR * 0.35, 0, tx, ty, headR * 1.1);
    head.addColorStop(0, tint(207, 255, 226));
    head.addColorStop(1, tint(54, 142, 138));
    ctx.fillStyle = head;
    ctx.fill();
    ctx.strokeStyle = "#193843";
    ctx.stroke();
    const label = "Receiver  " + visibility.toFixed(3);
    const labelWidth = 152;
    const lx = Math.min(logicalW - labelWidth - 10, Math.max(10, tx + headR + 12));
    const ly = Math.min(logicalH - 36, Math.max(10, ty - 8));
    ctx.fillStyle = "#172735e8";
    ctx.fillRect(lx, ly, labelWidth, 27);
    ctx.strokeStyle = "#83f3dc99";
    ctx.lineWidth = 1.2;
    ctx.strokeRect(lx, ly, labelWidth, 27);
    ctx.fillStyle = "#d9faf0";
    ctx.font = "14px ui-monospace, Consolas, monospace";
    ctx.textBaseline = "middle";
    ctx.fillText(label, lx + 10, ly + 13);
  }

  return {
    draw(x, z, visibility, casterEnabled, keepFocus = false) {
      if (keepFocus) {
        const margin = 2.5;
        if (z < focusDepth - halfDepth + margin) focusDepth = Math.max(halfDepth, z + halfDepth - margin);
        if (z > focusDepth + halfDepth - margin) focusDepth = Math.min(zLimit - halfDepth, z - halfDepth + margin);
      } else {
        focusDepth = Math.max(halfDepth, Math.min(zLimit - halfDepth, z));
      }
      const start = focusDepth - halfDepth;
      const end = focusDepth + halfDepth;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, logicalW, logicalH);

      const backdrop = ctx.createRadialGradient(600, 210, 100, 600, 210, 640);
      backdrop.addColorStop(0, "#28414c");
      backdrop.addColorStop(1, "#14202c");
      ctx.fillStyle = backdrop;
      ctx.fillRect(0, 0, logicalW, logicalH);

      drawGround(start, end);
      drawHover(hoverPoint);
      if (casterEnabled) drawCanopy(start, end);
      drawReceiver(x, z, visibility);
    },
    setZoom(next) {
      zoomLevel = Math.max(0.7, Math.min(2.2, next));
      scale = baseScale * zoomLevel;
      return zoomLevel;
    },
    getZoom() { return zoomLevel; },
    setHover(point) { hoverPoint = point; },
    receiverAt(screenX, screenY) {
      const horizontal = (screenX - originX) / scale;
      const vertical = (screenY - originY) / (scale * rise);
      const x = sin * horizontal + cos * vertical;
      const depth = focusDepth + cos * horizontal - sin * vertical;
      if (x < -xLimit || x > xLimit ||
          depth < focusDepth - halfDepth || depth > focusDepth + halfDepth) return null;
      return { x, depth };
    },
  };
};

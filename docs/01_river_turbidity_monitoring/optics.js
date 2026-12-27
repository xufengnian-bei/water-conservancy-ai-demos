"use strict";

// sRGB → 线性 RGB → CIE XYZ (D65)。Lab 逐像素计算，FUI 使用区域平均 sRGB。
function linear(x) {
  x /= 255;
  return x <= .04045 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4;
}

const linearTable = Array.from({length: 256}, (_, i) => linear(i));
const clamp = x => Math.max(0, Math.min(1, x));
const labAxis = x => x > (6 / 29) ** 3 ? Math.cbrt(x) : x * 841 / 108 + 4 / 29;

function forelUle(red, green, blue, boundaries) {
  const r = linear(red), g = linear(green), b = linear(blue);
  const x = .4124*r + .3576*g + .1805*b;
  const y = .2126*r + .7152*g + .0722*b;
  const z = .0193*r + .1192*g + .9505*b;
  const sum = x + y + z;
  const hue = (Math.atan2(y / sum - 1/3, x / sum - 1/3) * 180 / Math.PI + 360) % 360;
  return 1 + boundaries.filter(boundary => hue <= boundary).length;
}

function analyzeOptics(image, box, config) {
  const pixels = image.data;
  const heat = new ImageData(new Uint8ClampedArray(pixels), image.width, image.height);
  const palette = config.grades.map(g => g.color.match(/[a-f\d]{2}/gi).map(x => parseInt(x, 16)));
  let count = 0, glare = 0, response = 0;
  let sumR = 0, sumG = 0, sumB = 0, sumL = 0, sumA = 0, sumLabB = 0;
  let sumRB = 0, sumRG = 0, sumNDSI = 0;
  for (let y = box.top; y < box.bottom; ++y) {
    for (let x = box.left; x < box.right; ++x) {
      const i = 4 * (y * image.width + x);
      const r = pixels[i], g = pixels[i+1], b = pixels[i+2];
      const v = Math.max(r, g, b);
      if (pixels[i+3] < 128 || v < 15) continue;
      if (v >= 235 && Math.round((v - Math.min(r, g, b)) * 255 / v) <= 45) {
        glare++;
        continue;
      }
      const R = linearTable[r], G = linearTable[g], B = linearTable[b];
      const fx = labAxis((.4124564*R + .3575761*G + .1804375*B) / .95047);
      const fy = labAxis(.2126729*R + .7151522*G + .072175*B);
      const fz = labAxis((.0193339*R + .119192*G + .9503041*B) / 1.08883);
      const labB = 200 * (fy - fz);
      const rb = r / Math.max(b, 1), rg = r / Math.max(g, 1);
      const ndsi = (r - b) / (r + b + 1e-6);
      const score = 42 * clamp((ndsi + .37) / .83) + 36 * clamp((labB + 10) / 53)
        + 14 * clamp((rg - .48) / .92) + 8 * clamp((rb - .48) / 1.82);
      sumL += 116 * fy - 16;
      sumA += 500 * (fx - fy);
      sumLabB += labB;
      sumR += r; sumG += g; sumB += b;
      sumRB += rb; sumRG += rg; sumNDSI += ndsi;
      count++;
      response += score;
      const t = Math.max(0, Math.min(4, (score - 10) / 20));
      const j = Math.min(Math.floor(t), 3);
      for (let c = 0; c < 3; c++) {
        const color = palette[j][c] + (t - j) * (palette[j+1][c] - palette[j][c]);
        heat.data[i+c] = .32 * pixels[i+c] + .68 * color;
      }
    }
  }
  const area = (box.right - box.left) * (box.bottom - box.top);
  if (count < Math.max(16, area * .02)) return {heat, report: null};
  const score = Math.round(response / count * 100) / 100;
  const grade = config.grades[Math.min(4, Math.floor(score / 20))];
  const report = {
    turbidity_score: score, grade: grade.number, level: grade.label, name: grade.name,
    alert: grade.alert, ntu: grade.ntu + " NTU",
    area: area / (image.width * image.height), valid: count / area, glare: glare / area,
    features: {
      "L*": sumL / count, "a*": sumA / count, "b*": sumLabB / count,
      red_blue: sumRB / count, red_green: sumRG / count, ndsi: sumNDSI / count,
      fui: forelUle(sumR/count, sumG/count, sumB/count, config.fu_boundaries)
    }
  };
  return {heat, report};
}

function initOptics(config, showResult) {
  const get = id => document.getElementById(id);
  const canvas = get("water"), file = get("file"), drop = get("drop");
  const ctx = canvas.getContext("2d", {willReadFrequently: true});
  const toggles = get("canvas-mode").querySelectorAll("button");
  let photo, heat, box, start, pointerId, generation = 0, view = "original";

  function draw(region = box) {
    ctx.putImageData(view === "heat" ? heat : photo, 0, 0);
    const w = region.right - region.left, h = region.bottom - region.top;
    ctx.lineWidth = Math.max(1, canvas.width / 400);
    ctx.strokeStyle = "#003845";
    ctx.strokeRect(region.left, region.top, w, h);
    ctx.setLineDash([8, 5]);
    ctx.strokeStyle = "#fff";
    ctx.strokeRect(region.left, region.top, w, h);
    ctx.setLineDash([]);
    toggles.forEach(btn => btn.setAttribute("aria-pressed", btn.dataset.view === view));
  }

  function compute() {
    const result = analyzeOptics(photo, box, config);
    heat = result.heat;
    get("error").textContent = "";
    if (result.report) showResult(result.report);
    else get("estimate").textContent = "有效像素不足，无法判定。请重新框选水面或检查曝光。";
    draw();
  }

  function reset() {
    box = {left: Math.floor(canvas.width * .2), right: Math.ceil(canvas.width * .8),
      top: Math.floor(canvas.height * .5), bottom: Math.ceil(canvas.height * .85)};
    compute();
  }

  async function loadFile(input) {
    if (!input) return;
    const request = ++generation;
    get("error").textContent = "";
    if (!["image/jpeg", "image/png", "image/webp"].includes(input.type)) {
      get("error").textContent = "请选择 JPG、PNG 或 WebP 图片。";
      return;
    }
    const url = URL.createObjectURL(input);
    try {
      const image = new Image();
      image.src = url;
      await image.decode();
      if (request !== generation) return;
      const ratio = Math.min(1, 1280 / Math.max(image.naturalWidth, image.naturalHeight));
      canvas.width = Math.max(1, Math.round(image.naturalWidth * ratio));
      canvas.height = Math.max(1, Math.round(image.naturalHeight * ratio));
      ctx.drawImage(image, 0, 0, canvas.width, canvas.height);
      photo = ctx.getImageData(0, 0, canvas.width, canvas.height);
      view = "original";
      start = null;
      get("drawing").hidden = false;
      drop.hidden = true;
      reset();
    } catch {
      if (request === generation) get("error").textContent = "无法读取图片，请检查文件并重新选择。";
    } finally {
      URL.revokeObjectURL(url);
    }
  }

  function point(event) {
    const rect = canvas.getBoundingClientRect();
    return {
      x: Math.round(clamp((event.clientX - rect.left) / rect.width) * canvas.width),
      y: Math.round(clamp((event.clientY - rect.top) / rect.height) * canvas.height)
    };
  }
  function selection(event) {
    const end = point(event);
    return {left: Math.min(start.x, end.x), right: Math.max(start.x, end.x),
      top: Math.min(start.y, end.y), bottom: Math.max(start.y, end.y)};
  }
  canvas.onpointerdown = e => {
    if (e.button !== 0 || start) return;
    pointerId = e.pointerId;
    canvas.setPointerCapture(pointerId);
    start = point(e);
  };
  canvas.onpointermove = e => {
    if (start && pointerId === e.pointerId) draw(selection(e));
  };
  canvas.onpointerup = e => {
    if (!start || pointerId !== e.pointerId) return;
    const next = selection(e);
    start = null;
    if (next.right - next.left < 4 || next.bottom - next.top < 4) return draw();
    box = next;
    compute();
  };
  canvas.onpointercancel = () => { start = null; draw(); };
  toggles.forEach(btn => btn.onclick = () => { view = btn.dataset.view; draw(); });
  get("reset").onclick = reset;
  drop.onclick = get("replace").onclick = () => file.click();
  file.onchange = () => { loadFile(file.files[0]); file.value = ""; };
  const trial = get("trial");
  trial.ondragover = e => { e.preventDefault(); trial.classList.add("drag"); };
  trial.ondragleave = () => trial.classList.remove("drag");
  trial.ondrop = e => {
    e.preventDefault();
    trial.classList.remove("drag");
    loadFile(e.dataTransfer.files[0]);
  };
}

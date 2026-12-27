"use strict";
const $ = (id) => document.getElementById(id);
const data = JSON.parse($("dataset").textContent);
const { report, clips, grades, edges, rapid } = data;
const { records, events, duty_log, duration_s: duration, interval_s: interval } = report;
const video = $("video"),
  ctx = $("layer").getContext("2d");
const fixed = (n) => n.toFixed(2);
const sign = (n) => (n > 0 ? "+" : "") + fixed(n);
const clock = (t) => fixed(t) + " s";
const names = ["0", "I", "II", "III"];
const level = (g) => names[g] + " 级 · " + grades[g].name;
const badge = (g) =>
  '<span class="badge" style="--grade:' + grades[g].color + '">' + grades[g].alert_level + "</span>";
const tabs = [...document.querySelectorAll(".nav a")];
const views = [...$("views").children];
const peak = records.reduce((a, b) => (a.inundation_ratio >= b.inundation_ratio ? a : b));
let mode = 0,
  index = -1,
  animation,
  sample = -1;
const layers = new Map();

// file: 下浏览器可能会直接打开文件，使用与构建产物逐字节一致的内嵌报告。
if (location.protocol === "file:") {
  for (const a of document.querySelectorAll("a[download]")) {
    const filename = a.getAttribute("href");
    a.download = filename;
    a.href = URL.createObjectURL(new Blob([data.downloads[filename]], { type: "application/octet-stream" }));
  }
}

// 对不支持 Range 的静态服务器也允许精确拖动，本地文件直接播放。
async function initVideo() {
  const src = video.dataset.src;
  if (location.protocol === "file:") {
    video.src = src;
    return;
  }
  try {
    const response = await fetch(src);
    if (!response.ok) throw Error();
    video.src = URL.createObjectURL(await response.blob());
  } catch {
    video.src = src;
  }
}
const ready = initVideo();
$("play").disabled = true;
video.onloadedmetadata = () => {
  $("play").disabled = false;
};

function route() {
  const active = tabs.find((a) => a.hash === location.hash) || tabs[0];
  tabs.forEach((a) => {
    $(a.hash.slice(1)).hidden = a !== active;
    if (a === active) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  document.querySelectorAll("section[hidden] video").forEach((v) => v.pause());
  if (active === tabs[0]) drawChart();
  window.scrollTo(0, 0);
}
window.addEventListener("hashchange", route);

function loadLayer(i, j) {
  const name = i + "-" + j;
  if (!layers.has(name)) {
    const img = new Image();
    img.onload = () => {
      if (i === index && mode > j) paint();
    };
    img.src = "layers/" + name + ".webp";
    layers.set(name, img);
    if (layers.size > 24) layers.delete(layers.keys().next().value);
  }
  return layers.get(name);
}
function paint() {
  ctx.clearRect(0, 0, 768, 432);
  for (let j = 0; j < mode; j++) {
    const img = loadLayer(index, j);
    if (img.naturalWidth) ctx.drawImage(img, 0, 0);
    for (let next = index + 1; next <= index + 3 && next < records.length; next++) loadLayer(next, j);
  }
}
views.forEach(
  (button, j) =>
    (button.onclick = () => {
      mode = j;
      views.forEach((b, k) => b.setAttribute("aria-pressed", j === k));
      $("legend").hidden = !mode;
      $("legend").textContent = mode === 1 ? "蓝色 · 分割水体" : "蓝色 · 已有水体　橙色 · 较前窗新增";
      paint();
    }),
);

async function seek(t) {
  await ready;
  video.currentTime = Math.min(duration, Math.max(0, t));
  sync();
}
function jump(t) {
  video.pause();
  if ($("monitor").hidden) location.hash = "monitor";
  seek(t);
}
async function toggle() {
  await ready;
  if (video.paused)
    video.play().catch(() => {
      $("elapsed").textContent = "无法播放";
    });
  else video.pause();
}
function tick() {
  sync();
  if (!video.paused) animation = requestAnimationFrame(tick);
}
function controls() {
  const paused = video.paused;
  $("play").setAttribute("aria-label", paused ? "播放" : "暂停");
  $("play")
    .querySelector("path")
    .setAttribute("d", paused ? "M6 4v16L20 12Z" : "M6 4h4v16H6ZM15 4h4v16h-4Z");
  cancelAnimationFrame(animation);
  tick();
}
$("play").onclick = $("layer").onclick = toggle;
$("replay").onclick = () => {
  seek(0);
  if (video.paused) toggle();
};
$("seek").max = duration;
$("seek").oninput = (e) => seek(Number(e.target.value));
$("peak").onclick = () => jump(peak.time_s);
video.onplay = video.onpause = controls;
video.onseeked = video.ontimeupdate = sync;
$("interval").textContent = interval + " s / 窗";
const stages = [0, 1, 2, 3, 2, 1, 0];
const stageLabels = ["通道", "浅水", "漫水", "淹没", "回落", "浅水", "恢复"];
stages.forEach((n, i) => {
  const b = document.createElement("button");
  b.innerHTML =
    '<img src="' +
    clips[n].file.replace(".mp4", ".jpg") +
    '" alt=""><span>' +
    stageLabels[i] +
    " · " +
    ((i + 0.5) * duration) / stages.length +
    " s</span>";
  b.title = clips[n].title;
  b.onclick = () => jump(((i + 0.5) * duration) / stages.length);
  $("stages").append(b);
});
const tones = [
  ["#ECFDF3", "#ABEFC6"],
  ["#EFF6FF", "#BFDBFE"],
  ["#FFFBEB", "#FDE68A"],
  ["#FEF2F2", "#FECACA"],
];
function sync() {
  const t = video.currentTime;
  $("seek").value = t;
  $("elapsed").textContent = fixed(t) + " / " + duration + " s";
  const i = Math.min(records.length - 1, Math.floor(t / interval));
  if (i === index) return;
  index = i;
  const r = records[i],
    g = r.grade;
  const k = Math.floor((i * stages.length) / records.length);
  if (k !== sample) {
    sample = k;
    [...$("stages").children].forEach((b, j) => b.setAttribute("aria-pressed", j === k));
  }
  $("stamp").textContent = "采样 " + clock(r.time_s);
  $("area").textContent = fixed(r.inundation_ratio);
  $("meter").firstChild.style.width = r.inundation_ratio + "%";
  $("grade").textContent = level(g);
  $("alert").textContent = r.alert_level;
  const style = $("alert").closest("aside").style;
  style.setProperty("--grade", r.color);
  style.setProperty("--tint", tones[g][0]);
  style.setProperty("--edge", tones[g][1]);
  $("water").innerHTML = fixed(r.water_ratio) + "<small> %</small>";
  $("rate").innerHTML = sign(r.expansion_rate) + "<small> %/s</small>";
  $("clip").innerHTML = fixed(r.semantic_score) + "<small> 分</small>";
  $("score").innerHTML = fixed(r.flood_score) + "<small> 分</small>";
  $("response").textContent =
    r.expansion_rate >= rapid ? "防汛联动 · 淹没范围快速扩张" : "防汛联动 · " + r.alert_level;
  $("advice").textContent = r.advice;
  const e = events.filter((e) => e.confirmed_time_s <= t).at(-1);
  const closed = e && e.cleared_time_s != null && t >= e.cleared_time_s;
  const end = closed ? e.end_time_s : r.time_s;
  const status = closed ? "已解除" : e ? (g ? "持续中" : "退水待确认") : g ? "待确认" : "未发生";
  $("event").innerHTML =
    "<div>当前状态<code>" +
    status +
    "</code></div><div>发生时间<code>" +
    (e ? clock(e.onset_time_s) : "—") +
    "</code></div><div>持续时长<code>" +
    (e ? clock(end - e.onset_time_s) : "—") +
    "</code></div>";
  paint();
  drawChart();
}

const chart = $("chart"),
  left = 34,
  right = 22;
function drawChart() {
  if (!chart.clientWidth || index < 0) return;
  const w = chart.clientWidth,
    h = chart.clientHeight,
    dpr = window.devicePixelRatio || 1;
  chart.width = w * dpr;
  chart.height = h * dpr;
  const c = chart.getContext("2d");
  c.scale(dpr, dpr);
  const x = (t) => left + ((w - left - right) * t) / duration,
    y = (v) => 10 + ((100 - v) * (h - 36)) / 100;
  c.font = "12px monospace";
  c.textAlign = "right";
  c.fillStyle = "#4B5B6E";
  for (let v = 0; v <= 100; v += 25) {
    c.fillText(v, left - 9, y(v) + 4);
    c.strokeStyle = "#E8EDF3";
    c.beginPath();
    c.moveTo(left, y(v));
    c.lineTo(w - right, y(v));
    c.stroke();
  }
  c.textAlign = "center";
  const count = w < 500 ? 4 : 7;
  for (let i = 0; i <= count; i++) {
    const t = (duration * i) / count;
    c.fillText(t + " s", x(t), h - 5);
  }
  const selected = records[index];
  c.strokeStyle = "#728196";
  c.beginPath();
  c.moveTo(x(selected.time_s), 6);
  c.lineTo(x(selected.time_s), y(0));
  c.stroke();
  for (const [field, color] of [
    ["inundation_ratio", "#155EEF"],
    ["flood_score", "#B45309"],
  ]) {
    c.beginPath();
    records.forEach((r) => c.lineTo(x(r.time_s), y(r[field])));
    c.lineTo(x(duration), y(records.at(-1)[field]));
    c.strokeStyle = color;
    c.lineWidth = 2;
    c.stroke();
    c.beginPath();
    c.arc(x(selected.time_s), y(selected[field]), 4, 0, Math.PI * 2);
    c.fillStyle = color;
    c.fill();
  }
}
function chartSeek(e) {
  const t =
    (duration * (e.clientX - chart.getBoundingClientRect().left - left)) / (chart.clientWidth - left - right);
  jump(Math.round(t / interval) * interval);
}
chart.onpointerdown = (e) => {
  chart.setPointerCapture(e.pointerId);
  chartSeek(e);
};
chart.onpointermove = (e) => {
  if (chart.hasPointerCapture(e.pointerId)) chartSeek(e);
};
window.addEventListener("resize", drawChart);

function addRow(id, time, cells) {
  const row = $(id).insertRow();
  cells.forEach((value, i) => (row.insertCell().innerHTML = i ? value : "<button>" + value + "</button>"));
  row.onclick = () => jump(time);
}
for (const e of events)
  addRow("events", e.onset_time_s, [
    e.event_id,
    fixed(e.onset_time_s),
    e.end_time_s == null ? "未解除" : fixed(e.end_time_s),
    fixed(e.duration_s),
    fixed(e.peak_inundation_ratio),
    fixed(e.peak_time_s),
    fixed(e.max_expansion_rate),
    level(e.peak_grade),
    badge(e.peak_grade),
  ]);
for (const r of records)
  addRow("rows", r.time_s, [
    fixed(r.time_s),
    fixed(r.inundation_ratio),
    fixed(r.water_ratio),
    sign(r.expansion_rate),
    fixed(r.semantic_score),
    fixed(r.flood_score),
    r.name,
  ]);
$("rapid").textContent = fixed(rapid) + " %/s";
for (const l of duty_log) {
  const b = document.createElement("button");
  b.className = "log";
  b.innerHTML =
    "<time>" +
    clock(l.time_s) +
    "</time><b>" +
    l.message +
    "</b>" +
    badge(l.grade) +
    "<code>" +
    sign(l.expansion_rate) +
    " %/s</code><small>" +
    l.advice +
    "</small>";
  b.onclick = () => jump(l.time_s);
  $("logs").append(b);
}
grades.forEach((g, i) => {
  $("rules").innerHTML +=
    '<div style="--grade:' +
    g.color +
    '">' +
    level(i) +
    "<code>" +
    [0, ...edges][i] +
    "–" +
    [...edges, 100][i] +
    " 分</code></div>";
});
for (const c of clips) {
  const frame = c.file.replace(".mp4", ".jpg");
  const item = document.createElement("article");
  item.className = "panel";
  item.innerHTML =
    '<div class="between"><h2>' +
    c.title +
    "</h2>" +
    badge(c.grade) +
    '</div><video controls muted playsinline preload="none" poster="' +
    frame +
    '" src="' +
    c.file +
    '"></video><div class="features">' +
    [
      ["低洼区占比", c.inundation_ratio, "%"],
      ["全图占比", c.water_ratio, "%"],
      ["CLIP 语义", c.semantic_score, " 分"],
      ["综合指数", c.flood_score, " 分"],
    ]
      .map(([k, v, u]) => "<div>" + k + "<strong>" + fixed(v) + u + "</strong></div>")
      .join("") +
    '</div><div class="frame-stats"><a href="' +
    c.url +
    '">' +
    c.author +
    '</a><a href="' +
    c.license_url +
    '">' +
    c.license +
    " ↗</a></div>";
  $("clips").append(item);
  $("credits").innerHTML +=
    '<p><a href="' +
    c.url +
    '">' +
    c.work +
    "</a> · " +
    c.author +
    ' · <a href="' +
    c.license_url +
    '">' +
    c.license +
    "</a></p>";
}

const photo = $("photo"),
  pen = photo.getContext("2d", { willReadFrequently: true });
let original;
function estimate() {
  const sensitivity = Number($("sensitivity").value);
  $("svalue").textContent = sensitivity + "%";
  if (!original) return;
  const { data: p, width: w, height: h } = original;
  const result = new ImageData(new Uint8ClampedArray(p), w, h);
  let count = 0;
  const top = Math.floor(0.4 * h);
  for (let y = top; y < h; y++)
    for (let x = 0; x < w; x++) {
      const i = (y * w + x) * 4,
        r = p[i],
        g = p[i + 1],
        b = p[i + 2];
      const bright = Math.max(r, g, b),
        sat = bright - Math.min(r, g, b);
      const delta =
        Math.abs(g - p[i - 4 * Math.min(x, 3) + 1]) + Math.abs(g - p[i - 4 * Math.min(y, 3) * w + 1]);
      if (
        bright > 40 &&
        bright < 247 &&
        delta < 5 + sensitivity * 0.4 &&
        sat < 12 + sensitivity * 0.5 + Math.max(0, b - r) * 0.75
      ) {
        count++;
        if ($("paint").checked) {
          result.data[i] = (r + 21) / 2;
          result.data[i + 1] = (g + 94) / 2;
          result.data[i + 2] = (b + 239) / 2;
        }
      }
    }
  pen.putImageData(result, 0, 0);
  $("estimate").textContent = fixed((count * 100) / ((h - top) * w)) + " %";
}
async function upload(file) {
  if (!file) return;
  $("error").textContent = "";
  try {
    if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) throw Error();
    const image = await createImageBitmap(file);
    const scale = Math.min(1, 1280 / Math.max(image.width, image.height));
    photo.width = Math.max(1, Math.round(image.width * scale));
    photo.height = Math.max(1, Math.round(image.height * scale));
    pen.drawImage(image, 0, 0, photo.width, photo.height);
    image.close();
    original = pen.getImageData(0, 0, photo.width, photo.height);
    $("drop").hidden = true;
    photo.hidden = false;
    estimate();
  } catch {
    $("error").textContent = "无法读取图片，请选择有效的 JPG、PNG 或 WebP 文件。";
  }
}
$("file").onchange = (e) => upload(e.target.files[0]);
$("drop").onclick = $("choose").onclick = () => $("file").click();
$("zone").ondragover = (e) => e.preventDefault();
$("zone").ondrop = (e) => {
  e.preventDefault();
  upload(e.dataTransfer.files[0]);
};
$("paint").onchange = $("sensitivity").oninput = estimate;
estimate();
sync();
route();

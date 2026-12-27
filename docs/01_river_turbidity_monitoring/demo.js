"use strict";

const data = JSON.parse(document.getElementById("dataset").textContent);
data.grades.forEach((g,i) => g.color = ["#15803D","#1D4ED8","#B45309","#C2410C","#B91C1C"][i]);
const byId = id => document.getElementById(id);
const fixed = (x, digits = 2) => x.toFixed(digits);
const percent = x => fixed(100 * x) + "%";
const icon = id => `<svg aria-hidden="true"><use href="#${id}"/></svg>`;
const esc = value => String(value).replaceAll("&", "&amp;").replaceAll("<", "&lt;")
  .replaceAll(">", "&gt;").replaceAll('"', "&quot;");
const link = (url, name) =>
  `<a target="_blank" rel="noopener noreferrer" href="${esc(url)}">${esc(name)}</a>`;
const viewLabels = {original: "原始画面", mask: "水体掩膜", heat: "浑浊度热力图"};
const selected = {real: 0, gradient: 0, video: data.video.peak_index - 1};
const views = {real: "original", gradient: "original", video: "original"};
let mode;
let pendingSeek = null;

// Chrome 对 file:// 链接可能忽略 download，离线时改用同一份内嵌记录。
function offlineDownload(anchor, report) {
  if (location.protocol !== "file:") return;
  anchor.download = anchor.getAttribute("href").split("/").pop();
  anchor.href = "data:application/json;charset=utf-8," + encodeURIComponent(JSON.stringify(report, null, 2));
}

function withoutImages({images, ...record}) {
  return record;
}

function numbers(values) {
  return Object.entries(values).map(([label, value]) =>
    `<div>${label}<strong>${value}</strong></div>`).join("");
}

function features(f) {
  return `<h3>水色光学特征</h3><div class="features">${numbers({
    "L*": fixed(f["L*"]), "a*": fixed(f["a*"]), "b*": fixed(f["b*"]), "FUI": f.fui,
    "R/B": fixed(f.red_blue, 3), "R/G": fixed(f.red_green, 3), "NDSI": fixed(f.ndsi, 3)
  })}</div>`;
}

function meter(r) {
  const color = data.grades[r.grade - 1].color;
  return `<div class="between reading" style="--grade:${color}">
    <div class="score">${fixed(r.turbidity_score)}<small> / 100</small></div>
    <div class="designation"><b>${r.level} 级 · ${r.name}</b><span class="badge">${r.alert}</span></div>
  </div>
  <div class="spectrum" aria-hidden="true">
    ${data.grades.map(g => `<i style="background:${g.color}"></i>`).join("")}
    <b style="left:${r.turbidity_score}%"></b>
  </div>
  <div class="ticks">${[0,20,40,60,80,100].map(t => `<span>${t}</span>`).join("")}</div>
  <div class="reference">参考浊度 <strong>${esc(r.ntu)}</strong></div>`;
}

function contributions(r) {
  return [
    ["水色光学", r.optical_score, 1 - r.semantic_weight, "#155eef"],
    ["CLIP 语义", r.semantic_score, r.semantic_weight, "#617594"]
  ].map(([name, score, weight, color]) =>
    `<div class="component"><span>${name} <small>${Math.round(weight * 100)}%</small></span>
    <div><i style="background:${color};width:${score}%"></i></div><b>${fixed(score)}</b></div>`
  ).join("");
}

function region(r) {
  return `<div class="metrics">${numbers({
    "水体占比": percent(r.water_ratio), "有效采样": percent(r.sample_ratio),
    "强反光": percent(r.glare_ratio)
  })}</div>${r.fallback ? `<p class="warning">${esc(r.note)}</p>` : ""}`;
}

function resultPanel(r) {
  byId("result").innerHTML = `
    <div class="between"><h2>综合浑浊度指数</h2>
      <a class="action" download href="${r.download}">${icon("download")}下载报告 JSON</a>
    </div>
    ${meter(r)}${contributions(r)}
    ${region(r)}${features(r.features)}`;
  const {download, ...report} = withoutImages(r);
  offlineDownload(byId("result").querySelector("a"), {...report, runtime: data.runtime});
}

function viewer(id, r, title, detail) {
  const panel = byId(id);
  panel.innerHTML = `
    <div class="between viewer-head"><h2>${esc(title)}</h2><small></small>
      <div class="switch" aria-label="画面类型">
        ${Object.entries(viewLabels).map(([view, label]) =>
          `<button type="button" data-view="${view}">${label}</button>`).join("")}
      </div>
    </div>
    <figure><img class="preview"><figcaption></figcaption></figure>
    ${detail}`;
  const preview = panel.querySelector("img");
  preview.onload = () => panel.querySelector(".viewer-head small").textContent = preview.naturalWidth + " × " + preview.naturalHeight + " px";
  const buttons = panel.querySelectorAll("[data-view]");
  const caption = panel.querySelector("figcaption");
  function update(view) {
    views[mode] = view;
    preview.src = r.images[view];
    preview.alt = title + " · " + viewLabels[view];
    buttons.forEach(btn => btn.setAttribute("aria-pressed", btn.dataset.view === view));
    caption.hidden = view === "original";
    caption.innerHTML = view === "mask"
      ? '<i class="aqua"></i> 有效采样区' : '光学响应　低 <i class="ramp"></i> 高';
  }
  buttons.forEach(btn => btn.onclick = () => update(btn.dataset.view));
  update(views[mode]);
}

function showSample(index) {
  selected[mode] = index;
  const r = data[mode][index], p = r.photo;
  [...byId("samples").children].forEach((btn, i) => btn.setAttribute("aria-pressed", index === i));
  const title = p ? p.title : "梯度 " + r.target + " 级";
  const detail = p
    ? `<p class="location">${icon("pin")}${esc(p.location)}　·　${esc(p.scene)}</p>
       <div class="credit">${link(p.url, "Wikimedia Commons ↗")} · ${esc(p.author)}
         · ${link(p.license_url, p.license)} · 缩放及分析叠图</div>`
    : '<p class="location">固定机位 · 受控泥沙梯度</p><p class="credit">使用虚构河道底图合成，仅用于比较同一场景下的泥沙变化。</p>';
  viewer("still", r, title, detail);
  resultPanel(r);
}

function gallery() {
  const real = mode === "real";
  byId("group-name").textContent = real ? "实拍样本" : "五级泥沙梯度";
  byId("group-note").textContent = real ? "6 个河道场景 · 点击切换样本" : "同一机位模拟 · 点击切换梯度";
  byId("limitations").textContent = real
    ? "实拍没有同期浊度计读数。浅滩河床、岸景倒影与急流泡沫均会影响估算，例如梓川可见河床，水色特征仍可能抬高分数。"
    : "缩略图标题为目标梯度，分数与判定等级为模型根据画面独立计算的结果。";
  const strip = byId("samples");
  strip.style.setProperty("--count", data[mode].length);
  strip.innerHTML = data[mode].map(r => `
    <button type="button">
      <img src="${r.images.thumb}" alt="">
      <span class="check" aria-hidden="true">✓</span>
      <span class="sample-label"><b>${r.photo ? esc(r.photo.title) : r.target + " 级 · " + data.grades[r.index - 1].name.split("/")[0]}</b>
      <span style="--grade:${data.grades[r.grade - 1].color}">${fixed(r.turbidity_score)}</span></span>
    </button>`).join("");
  [...strip.children].forEach((btn, i) => btn.onclick = () => showSample(i));
  showSample(selected[mode]);
}

function showFrame(i, seek = true) {
  selected.video = i;
  const r = data.video.records[i];
  if (seek) {
    const player = byId("movie");
    player.pause();
    if (player.readyState >= 1) player.currentTime = r.time_s;
    else pendingSeek = r.time_s;
  }
  [...byId("rows").children].forEach((row, j) => {
    row.classList.toggle("chosen", i === j);
    row.querySelector("button").setAttribute("aria-pressed", i === j);
  });
  const title = `第 ${r.time_s} 秒${r.index === data.video.peak_index ? " · 峰值" : ""}`;
  viewer("frame", r, title, `
    <div class="frame-stats"><b>${fixed(r.turbidity_score)} 分 · ${r.level} 级</b>
      <span>${r.name} · ${r.alert}</span><span>参考 ${esc(r.ntu)}</span></div>
    ${region(r)}
    <details><summary>分项得分与光学特征</summary>${contributions(r)}${features(r.features)}</details>`);
  if (seek && matchMedia("(max-width:800px)").matches) {
    byId("frame").scrollIntoView({block: "start"});
  }
}

async function loadMovie(player, video) {
  player.poster = video.records[0].images.original;
  player.preload = "metadata";
  player.onloadedmetadata = () => {
    if (pendingSeek !== null) player.currentTime = pendingSeek;
    pendingSeek = null;
  };
  let src = video.src;
  if (location.protocol !== "file:") {
    // 未提供字节范围请求的静态服务器无法在 Chrome 定位时间。只为这种情况缓存短片。
    try {
      const head = await fetch(src, {method: "HEAD"});
      if (head.ok && head.headers.get("Accept-Ranges") !== "bytes") {
        const response = await fetch(src);
        if (response.ok) src = URL.createObjectURL(await response.blob());
      }
    } catch {
      // 静态托管禁用 HEAD 或 fetch 时仍允许浏览器原生播放。
    }
  }
  player.src = src;
}

function playback() {
  const video = data.video, peak = video.records[video.peak_index - 1];
  const player = byId("movie");
  if (!player.poster) loadMovie(player, video);
  byId("chart").src = video.trend;
  byId("chart-link").href = video.trend;
  byId("video-download").href = video.download;
  const {src, trend, download, records, ...summary} = video;
  offlineDownload(byId("video-download"), {...summary, records: records.map(withoutImages)});
  byId("peak").innerHTML = numbers({"峰值指数": fixed(video.max_score),
    "峰值时刻": peak.time_s + " 秒", "最高状态": peak.level + " 级 · " + video.highest_alert});
  const rows = byId("rows");
  rows.innerHTML = video.records.map(r => `
    <tr><td><button type="button" aria-label="查看第 ${r.time_s} 秒">${r.time_s} 秒</button></td>
    <td>${fixed(r.turbidity_score)}</td><td><span class="dot" style="--grade:${data.grades[r.grade - 1].color}">${r.level}</span></td>
    <td>${percent(r.water_ratio)}</td><td>${r.alert}</td></tr>`).join("");
  [...rows.children].forEach((row, i) => row.onclick = () => showFrame(i));
  byId("jump").onclick = () => showFrame(video.peak_index - 1);
  showFrame(selected.video, false);
}

function navigate() {
  const hash = location.hash.slice(1);
  mode = ["real", "gradient", "video", "upload"].includes(hash) ? hash : "real";
  for (const a of document.querySelectorAll(".nav a")) {
    if (a.hash === "#" + mode) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  }
  byId("gallery").hidden = mode !== "real" && mode !== "gradient";
  byId("playback").hidden = mode !== "video";
  byId("trial").hidden = mode !== "upload";
  byId("device").textContent = mode === "upload"
    ? "浏览器本地计算" : "SegFormer + CLIP · " + data.runtime.hardware.replace("NVIDIA GeForce ", "") + " 预计算";
  if (mode !== "video") byId("movie").pause();
  if (!byId("gallery").hidden) gallery();
  if (mode === "video") playback();
}

byId("credits").innerHTML = data.real.map(({photo:p}) =>
  `<p>${link(p.url,p.title)} · ${esc(p.author)} · ${link(p.license_url,p.license)}</p>`).join("");
byId("scale").innerHTML = data.grades.map((g, i) =>
  `<div style="border-color:${g.color}"><b>${g.label} 级 · ${g.name}</b>
    <span>${i * 20} ≤ 分数 ${i === 4 ? "≤" : "&lt;"} ${g.number * 20}</span>
    <span>${esc(g.ntu)} NTU · ${g.alert}</span></div>`).join("");
window.addEventListener("hashchange", navigate);
offlineDownload(document.querySelector("footer a"), data);
navigate();
initOptics(data, report => {
  byId("estimate").innerHTML = `
    <div class="between"><h2>光学估算指数</h2><span class="local">仅光学</span></div>
    ${meter(report)}
    <div class="metrics">${numbers({"选区占比": percent(report.area),
      "选区内有效": percent(report.valid), "选区内反光": percent(report.glare)})}</div>
    ${features(report.features)}
    <p class="hint">框选区由用户确认，未运行水体分割或 CLIP。热力图仅覆盖选区内有效像素，绿色至红色表示光学响应由低至高。</p>`;
});

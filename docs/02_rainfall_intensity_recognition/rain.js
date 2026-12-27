"use strict";
const $ = id => document.getElementById(id);
const {report, clips, levels, colors, edges, csv} = JSON.parse($("dataset").textContent);
const {records, duration_s: duration} = report;
const video = $("video"), seek = $("seek");
const sec = t => t.toFixed(1) + " s";
const mm = amount => amount.toFixed(4) + " mm";
const rate = value => value.toFixed(2) + " mm/h";
const esc = s => s.replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll('"',"&quot;");
const link = (url, name) => `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(name)} ↗</a>`;
const table = (target, items, cells) => {
  const labels = [...$(target).closest("table").querySelectorAll("th")].map(th => th.textContent);
  $(target).innerHTML = items.map((item,i) => "<tr>" + cells(item,i).map(
    (x,j) => `<td data-label="${labels[j]}">${x}</td>`).join("") + "</tr>").join("");
};
const at = t => Math.min(records.length-1, Math.floor(t/report.interval_s));
let view = 0, last = -1, pendingTime = 0;

async function loadVideo() {
  let src = "rainfall_duty_demo.mp4";
  // 简单 HTTP 服务器可能不支持 Range，短片转为 Blob 以支持随机定位。
  if (location.protocol !== "file:") {
    try {
      const response = await fetch(src, {method:"HEAD"});
      if (response.ok && response.headers.get("Accept-Ranges") !== "bytes") {
        const full = await fetch(src);
        if (full.ok) src = URL.createObjectURL(await full.blob());
      }
    } catch { /* 浏览器原生加载 */ }
  }
  video.src = src;
}
function jump(t, scroll=false) {
  video.pause();
  pendingTime = t;
  if (video.readyState) video.currentTime = t;
  update(t);
  if (scroll) $("monitor").scrollIntoView();
}
function toggle() { if (video.paused) video.play(); else video.pause(); }
video.onloadedmetadata = () => { video.currentTime = pendingTime; };
video.ontimeupdate = video.onseeked = () => update(video.currentTime);
let playbackFrame;
function refresh() {
  update(video.currentTime);
  if (!video.paused) playbackFrame = requestAnimationFrame(refresh);
}
video.onplay = video.onpause = () => {
  cancelAnimationFrame(playbackFrame);
  if (!video.paused) refresh();
  $("play").setAttribute("aria-label",video.paused ? "播放" : "暂停");
  $("play").querySelector("path").setAttribute("d",video.paused ?
    "M6 4l13 8-13 8Z" : "M6 4h3v16H6zM15 4h3v16h-3z");
};
$("screen").onclick = $("play").onclick = toggle;
seek.max = duration;
seek.oninput = () => jump(Number(seek.value));
$("size").textContent = report.resolution.join(" × ") + " px · " + report.interval_s + " s/窗";
const views = [...$("views").children];
views.forEach((button,i) => button.onclick = () => {
  view = i;
  last = -1;
  views.forEach((b,k) => b.setAttribute("aria-pressed",i === k));
  $("legend").hidden = $("overlay").hidden = !i;
  $("legend").textContent = i === 1 ? "黄色 · 瞬态雨丝" : "密度 · 蓝低红高";
  update(video.readyState ? video.currentTime : pendingTime);
});
$("meter").innerHTML = colors.map((c,i) =>
  `<i style="background:${c};flex:${edges[i+1]-edges[i]}"></i>`).join("") + "<b></b>";
const runs = [];
records.forEach((r,i) => {
  if (!i || r.grade !== records[i-1].grade) runs.push({grade:r.grade, start:i});
  runs.at(-1).end = i;
});
levels.forEach((name,g) => {
  const longest = runs.filter(r => r.grade === g).sort((a,b) => (b.end-b.start)-(a.end-a.start))[0];
  const button = document.createElement("button");
  button.textContent = name;
  button.style.setProperty("--grade",colors[g]);
  button.disabled = !longest;
  if (longest) button.onclick = () => jump(records[Math.floor((longest.start+longest.end)/2)].time_s);
  $("nodes").append(button);
});
const e = report.events[0];
$("summary").innerHTML = e ? [
  ["起雨",sec(e.start_time_s)],["停雨",e.end_time_s == null ? "未结束" : sec(e.end_time_s)],
  ["持续",sec(e.duration_s)],["峰值",rate(e.max_mm_h)]
].map(([k,v]) => `<div>${k}<b>${v}</b></div>`).join("") : "无已确认降雨";
function update(t) {
  seek.value = t;
  $("clock").textContent = sec(t) + " / " + sec(duration);
  $("cursor").style.left = 100*t/duration+"%";
  const i = at(t);
  if (i === last) return;
  last = i;
  const r = records[i], g = r.grade;
  document.body.style.setProperty("--grade", colors[g]);
  $("cursor").style.setProperty("--y", (4-g)*25+"px");
  if (view) $("overlay").src = `frames/${i}-${view}.webp`;
  $("frameTime").textContent = "采样窗 " + sec(r.time_s) + " – " + sec(r.until_s);
  $("level").textContent = ["0","I","II","III","IV"][g] + " 级 · " + r.level;
  $("alert").textContent = r.alert_level;
  $("rate").textContent = r.mm_per_hour.toFixed(2);
  $("meter").lastElementChild.style.left = r.rain_score+"%";
  [...$("nodes").children].forEach((b,k) => b.setAttribute("aria-pressed",g === k));
  $("values").innerHTML = [
    ["综合指数",r.rain_score.toFixed(1)+" 分"],["窗末累计",mm(r.cumulative_mm)],
    ["雨丝密度",r.streak_density.toFixed(3)+"%"],["物理评分",r.physical_score.toFixed(1)+" 分"],
    ["CLIP 语义",r.semantic_score.toFixed(1)+" 分"],["雾化指数",(100*r.visibility_haze).toFixed(1)+"%"]
  ].map(([k,v]) => `<div>${k}<strong>${v}</strong></div>`).join("");
  [...$("rows").children].forEach((tr,k) => tr.classList.toggle("chosen",i === k));
}
function drawChart() {
  $("axis").innerHTML = levels.map((l,i) => `<b style="color:${colors[i]}">${l}</b>`).join("");
  const lines = levels.map((_,i) => `<path d="M0 ${25*i}h1000" stroke="#d7dfe8"/>`);
  records.forEach((r,i) => {
    const x = r.time_s*1000/duration, x2 = r.until_s*1000/duration, y = (4-r.grade)*25;
    const prev = i ? (4-records[i-1].grade)*25 : y;
    lines.push(`<rect stroke="none" x="${x}" y="${y}" width="${x2-x}" height="${100-y}" fill="${colors[r.grade]}" opacity=".08"/>
      <path d="M${x} ${prev}V${y}H${x2}" stroke="${colors[r.grade]}" vector-effect="non-scaling-stroke" stroke-width="2.5"/>`);
  });
  $("chart").innerHTML = `<svg viewBox="0 0 1000 100" preserveAspectRatio="none">${lines.join("")}</svg><i id="cursor"></i>`;
  $("times").innerHTML = Array.from({length:8},(_,i) => `<span>${+(i*duration/7).toFixed(1)}s</span>`).join("");
  $("chart").onclick = ev => {
    const box = $("chart").getBoundingClientRect();
    jump(Math.max(0, Math.min(duration,(ev.clientX-box.left)/box.width*duration)));
  };
}
table("events",report.events,r => [`<button>EV-${r.event_id}</button>`,sec(r.start_time_s),
  r.end_time_s == null ? "未结束" : sec(r.end_time_s),sec(r.duration_s),levels[r.peak_grade],
  rate(r.max_mm_h),mm(r.estimated_total_mm),r.alert_level]);
table("rows",records,r => [`<button>${sec(r.time_s)}</button>`,r.level,r.streak_density.toFixed(3)+"%",
  r.semantic_score.toFixed(2),r.rain_score.toFixed(2),rate(r.mm_per_hour),mm(r.cumulative_mm)]);
for (const [id,data] of [["events",report.events],["rows",records]]) {
  [...$(id).children].forEach((tr,i) => tr.onclick = () => jump(data[i].time_s ?? data[i].start_time_s,true));
}
report.duty_log.forEach(log => {
  const button = document.createElement("button");
  button.innerHTML = `<time>${sec(log.time_s)}</time>${esc(log.message)}`;
  button.onclick = () => jump(log.time_s,true);
  $("logs").append(button);
});
table("clips",clips,c => [
  `<video controls playsinline preload="none" poster="${c.file}.jpg" src="${c.file}" aria-label="${esc(c.title)}"></video>`,
  link(c.url,c.title),c.streak_density.toFixed(3)+"%",c.semantic_score.toFixed(2),c.rain_score.toFixed(2),
  `<b style="color:${colors[c.grade]}">${levels[c.grade]}</b>`,esc(c.author)+link(c.license_url,c.license)
]);
if (location.protocol === "file:") {
  $("json").href = URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:"application/json"}));
  $("csv").href = URL.createObjectURL(new Blob([csv],{type:"text/csv"}));
}
function nav() {
  document.querySelectorAll("nav a").forEach(a => {
    if (a.hash === (location.hash || "#monitor")) a.setAttribute("aria-current","page");
    else a.removeAttribute("aria-current");
  });
}
window.onhashchange = nav;
nav();
drawChart();
views[0].click();
loadVideo();

// 单帧局部方向对比度，不能替代多帧雨丝残差。
const canvas = $("canvas"), local = $("localVideo");
function estimate(source) {
  const w = source.videoWidth || source.naturalWidth, h = source.videoHeight || source.naturalHeight;
  if (!w || !h) return;
  const scale = Math.min(1,900/Math.max(w,h));
  const W = canvas.width = Math.round(w*scale), H = canvas.height = Math.round(h*scale);
  if (W < 9 || H < 9) { $("estimate").textContent = "画面尺寸过小，请换一张图片。"; return; }
  const ctx = canvas.getContext("2d",{willReadFrequently:true});
  ctx.drawImage(source,0,0,W,H);
  const img = ctx.getImageData(0,0,W,H), p = img.data;
  const gray = new Float32Array(W*H);
  let count = 0, haze = 0;
  for(let i=0;i<gray.length;i++) {
    const j=4*i;
    gray[i] = .299*p[j]+.587*p[j+1]+.114*p[j+2];
  }
  for(let y=3;y<H-3;y++) for(let x=3;x<W-3;x++) {
    const i = y*W+x;
    let response = 0, dark = 255;
    for(let j=i-3*W;j<=i+3*W;j+=W) {
      response += gray[j]-(gray[j-2]+gray[j+2])/2;
      dark = Math.min(dark,gray[j],gray[j-2],gray[j+2]);
    }
    haze += dark/255;
    if (response/7>14 && gray[i]>(gray[i-2]+gray[i+2])/2+10) {
      count++;
      p.set([255,213,55],4*i);
    }
  }
  const n = (W-6)*(H-6);
  ctx.putImageData(img,0,0);
  canvas.hidden = false;
  $("estimate").textContent = `近垂直亮纹覆盖 ${(100*count/n).toFixed(3)}% · 局部雾化代理 ${(100*haze/n).toFixed(1)}% （越高表示暗部越亮，能见度可能越低）`;
}
let localUrl;
$("file").onchange = ev => {
  const file = ev.target.files[0];
  if (!file) return;
  local.pause();
  local.hidden = canvas.hidden = true;
  if (localUrl) URL.revokeObjectURL(localUrl);
  localUrl = URL.createObjectURL(file);
  const isMovie = file.type.startsWith("video/");
  const source = isMovie ? local : new Image();
  source.onerror = () => $("estimate").textContent = "无法解码，请选择浏览器支持的图片或视频。";
  if (isMovie) {
    local.hidden = false;
    local.onloadeddata = local.onseeked = local.ontimeupdate = () => estimate(local);
  } else source.onload = () => estimate(source);
  source.src = localUrl;
};

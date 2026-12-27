"use strict";
const $ = id => document.getElementById(id);
const frames = report.frames;
const labels = ["水葫芦", "水生植物", "塑料垃圾"];
const orders = report.orders;
const done = new Set();
let current = frames[0], mode = "roi", dimension = "basin";
const pct = n => n == null ? "—" : n + "%";
const layer = (frame, view) => frame.id + "-" + view + ".webp";
const orderOf = f => orders.find(o => o.抓拍 === f.id + ".jpg");

function pressed(id, key, selected) {
  for (const button of $(id).querySelectorAll("button")) {
    button.setAttribute("aria-pressed", button.dataset[key] === selected);
  }
}

function showView(view) {
  mode = view;
  $("picture").src = layer(current, mode);
  $("picture").alt = current.name + " · " + {roi:"水域与目标框", raw:"原图", heat:"覆盖密度图"}[mode];
  $("legend").textContent = {
    raw: "Wikimedia Commons 实拍",
    roi: "蓝线 水面边界　黄框 漂浮物",
    heat: "局部覆盖密度　低 蓝 → 红 高"
  }[mode];
  pressed("views","mode", mode);
}

function selectFrame(f) {
  current = f;
  showView(mode);
  pressed("samples","id",f.id);
  $("resolution").textContent = f.width + " × " + f.height + " px";
  $("location").textContent = f.location;
  $("credit").textContent = f.author + " · " + f.license + " ↗";
  $("credit").href = f.source;
  const n = f.detections.length;
  $("badge").textContent = n ? "关注 · 待复核" : "正常";
  $("badge").style.setProperty("--grade", n ? "#1D4ED8" : "#15803D");
  $("coverage").innerHTML = f.coverage_pct.toFixed(3) + " <small>%</small>";
  $("category").textContent = n ? orderOf(f).类别 : "未检出漂浮物";
  $("count").textContent = "检出 " + n + " 个目标";
  const limit = Math.max(20, Math.ceil(f.coverage_pct / 20)*20);
  $("level").style.width = f.coverage_pct / limit * 100 + "%";
  $("ticks").innerHTML = [0,1,2,3,4].map(i => "<span>" + pct(i*limit/4) + "</span>").join("");
  $("metrics").innerHTML = [["单帧推理",f.elapsed_ms.toFixed(2)+" ms"],
    ["小目标",f.small_count+" 个"],["水域占画面",pct((100*f.roi_pixels/f.width/f.height).toFixed(1))]]
    .map(([name,v]) => "<div>"+name+"<strong>"+v+"</strong></div>").join("");
  $("classes").textContent = labels.map(label => label+" "+f.detections.filter(d=>d.label===label).length+" 个").join("　");
  $("boxes").innerHTML = f.detections.map((d,i) =>
    `<tr><td>${String(i+1).padStart(2,"0")}</td><td>${d.label}</td><td>${d.bbox.slice(2).join(" × ")}</td><td>${(100*d.confidence).toFixed(1)}%</td></tr>`
  ).join("") || '<tr><td colspan="4">未发现符合条件的漂浮物</td></tr>';
  $("boxes").closest(".targets").scrollTop=0;
  $("segment").textContent = "示范责任段 · " + f.segment;
  $("issue").disabled = !n;
  $("issue").textContent = n ? "生成巡河工单 ↓" : "无需派单";
  for (const row of $("orders").rows) row.classList.toggle("chosen",row.dataset.id===f.id);
}

function labelRows(body) {
  const headers=body.closest("table").querySelectorAll("th");
  for(const row of body.rows) for(const cell of row.cells) {
    cell.dataset.label=headers[cell.cellIndex].textContent.replace("(%)","（%） ");
  }
}

function showStats(key) {
  dimension = key;
  pressed("groups","key",key);
  $("dimension").textContent = key === "basin" ? "流域" : "行政区划";
  const rows = report[key];
  $("summary").textContent = `共 ${frames.length} 张实拍，按 ${report.targets} 个检出目标计算分布占比。流域与行政区划为示范映射，未标注小目标的分组以「—」表示。`;
  $("bars").innerHTML = rows.map(r =>
    `<div class="bar"><span>${r.name}</span><div><i style="width:${r.share_pct}%"></i></div><code>${r.share_pct.toFixed(2)}%</code></div>`
  ).join("");
  $("stats").innerHTML = rows.map(r => {
    const count = frames.filter(f=> f[key]===r.name && done.has(f.id)).length;
    const parts = labels.map(l => r.composition_pct[l]).join(" / ");
    return `<tr><td>${r.name}</td><td>${r.targets} 个</td><td>${parts}</td><td>${r.alerts} 次</td>
      <td>${pct(r.small_recall_pct)}</td><td>${r.alerts ? pct(+(100*count/r.alerts).toFixed(1)) : "—"}</td></tr>`;
  }).join("");
  labelRows($("stats"));
}

function showOrders() {
  $("dispatch").textContent = `共 ${orders.length} 张工单，已清理 ${done.size} 张。点击抓拍行回看检测框，清理登记仅保留至本页刷新，导出包含当前状态。`;
  $("orders").innerHTML = "";
  for (const f of frames.filter(f=>f.detections.length)) {
    const o = orderOf(f), cleared=done.has(f.id);
    const row = $("orders").insertRow();
    row.dataset.id=f.id;
    row.classList.toggle("chosen",f===current);
    row.innerHTML = `<td><button><img src="${layer(f,"roi")}" alt="回看${f.name}"></button></td>
      <td>${f.segment}</td><td>${f.district}</td><td>${f.basin}</td><td>${o.类别}</td>
      <td>${f.coverage_pct.toFixed(3)}%</td><td class="${cleared?"done":""}">${o.状态}</td>
      <td><button class="toggle">${cleared?"撤销登记":"登记清理"}</button></td>`;
    row.onclick=()=>{mode="roi";selectFrame(f);location.hash="monitor";$("monitor").scrollIntoView();};
    row.querySelector(".toggle").onclick=event=>{
      event.stopPropagation();
      if (cleared) done.delete(f.id); else done.add(f.id);
      o.状态=cleared?"待复核":"已清理";
      showOrders();
      showStats(dimension);
    };
  }
  labelRows($("orders"));
}

function download(items,format) {
  const quote = value => '"' + String(typeof value==="object"?JSON.stringify(value):value).replaceAll('"','""') + '"';
  const keys=Object.keys(items[0]);
  const csv=[keys,...items.map(o=>keys.map(k=>o[k]))].map(row=>row.map(quote).join(",")).join("\r\n");
  const data = format==="csv"?"\uFEFF"+csv:JSON.stringify(items,null,2);
  const blob = new Blob([data],{type:format==="csv"?"text/csv;charset=utf-8":"application/json"});
  const a = document.createElement("a");
  a.href=URL.createObjectURL(blob);
  a.download=(items.length===1?items[0].工单号:"ALG07-巡河工单")+"."+format;
  a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),1000);
}

$("gpu").textContent = report.device.replace("NVIDIA GeForce ","");
$("recall").textContent = pct(report.small_recall_pct);
$("benchmark").textContent = `实拍集 · 标注水葫芦 ${report.small_hits}/${report.small_total} 个命中，宽高各 48–96 px`;
$("method").textContent = report.timing + `。平均 ${report.mean_ms} ms，最长 ${report.max_ms} ms。`;
$("criteria").textContent = report.small_metric + `。全样本共输出 ${report.small_predictions} 个小框，检出率仅针对上述 ${report.small_total} 处标注，不能推断其他场景的准确率。`;
$("samples").innerHTML=frames.map(f=>
  `<button data-id="${f.id}"><img src="${layer(f,"raw")}" alt=""><span class="sample-label">${f.name}</span></button>`).join("");
$("sources").innerHTML=frames.map(f=>
  `<tr><td><a href="${f.source}">${f.name}</a></td><td>${f.location}</td><td>${f.author}</td><td><a href="${f.license_url}">${f.license}</a></td></tr>`).join("");
labelRows($("sources"));
for(const b of $("samples").children) b.onclick=()=>selectFrame(frames.find(f=>f.id===b.dataset.id));
for(const b of $("views").children) b.onclick=()=>showView(b.dataset.mode);
for(const b of $("groups").children) b.onclick=()=>showStats(b.dataset.key);
for(const fmt of ["csv","json"]) $(fmt).onclick=()=>download(orders,fmt);
$("issue").onclick=()=>download([orderOf(current)],"json");
showOrders();
selectFrame(current);
showStats(dimension);

function updateNav(){
  const active = location.hash || "#monitor";
  for (const link of document.querySelectorAll(".nav a")) {
    if (link.hash === active) link.setAttribute("aria-current","page");
    else link.removeAttribute("aria-current");
  }
}
addEventListener("hashchange",updateNav);
updateNav();


// 本地试算仅作像素筛查，独立于模型结果、分布统计和工单。
const canvas=$("canvas"), ctx=canvas.getContext("2d");
let original,marked;
$("choose").onclick=()=>$("file").click();
$("show").onchange=()=>{
  if(original) ctx.putImageData($("show").checked?marked:original,0,0);
};
$("file").onchange=async event=>{
  const file=event.target.files[0];
  if(!file) return;
  $("trial").hidden=false;
  $("message").textContent="正在读取本地影像…";
  canvas.hidden=true;
  try {
    const image=await createImageBitmap(file);
    const ratio=Math.min(1,1280/Math.max(image.width,image.height));
    const w=canvas.width=Math.max(1,Math.round(image.width*ratio));
    const h=canvas.height=Math.max(1,Math.round(image.height*ratio));
    ctx.drawImage(image,0,0,w,h);
    image.close();
    original=ctx.getImageData(0,0,w,h);
    marked=ctx.getImageData(0,0,w,h);
    const src=original.data, dst=marked.data;
    let hits=0;
    for(let y=0;y<h;y++) for(let x=0;x<w;x++){
      const i=(y*w+x)*4, r=src[i],g=src[i+1],b=src[i+2];
      const j=(y*w+Math.max(0,x-12))*4;
      const k=(Math.min(h-1,y+12)*w+x)*4;
      const diff=Math.abs(g-src[j])+Math.abs(g-src[k]);
      if ((2*g-r-b>36 && g>b+12 && diff>15) ||
          ((Math.max(r,b)-g>52 || r+g+b>570) && diff>60)) {
        hits++;
        dst[i]=255;dst[i+1]=158;dst[i+2]=30;
      }
    }
    $("message").textContent=`浏览器估算 · ${w} × ${h} px · 疑似像素占全图 ${(100*hits/w/h).toFixed(2)}%`;
    canvas.hidden=false;
    $("show").checked=true;
    $("show").onchange();
  } catch {
    $("message").textContent="无法读取图片，请选择 JPEG、PNG 或 WebP 文件。";
  }
  event.target.value="";
};

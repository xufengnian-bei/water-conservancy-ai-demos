"use strict";
const $ = id => document.getElementById(id);
const frames = validation.frames;
const percent = v => (100*v).toFixed(1)+"%";
const pad = n => String(n).padStart(2,"0");
const field = (id,value) => $(id).textContent=value;
const names = {thermal:"红外",visible:"可见光"};
const active = (el,on) => el.setAttribute("aria-pressed",String(on));
let current = 0, selected = 0, view = 2, drawToken = 0;

function draw() {
  const token = ++drawToken;
  const canvas = $("screen");
  const ctx = canvas.getContext("2d");
  const frame = frames[current], m = frame.mission;
  const image = new Image();
  image.onload = () => {
    if (token !== drawToken) return;
    canvas.width=1600;
    canvas.height=900;
    const scale = Math.min(1600/m.width,900/m.height);
    const dx=(1600-m.width*scale)/2, dy=(900-m.height*scale)/2;
    ctx.drawImage(image,dx,dy,m.width*scale,m.height*scale);
    if (!view) return;
    for (const [i,t] of m.targets.entries()) {
      let [x,y,w,h] = t.bbox.map(n=>n*scale);
      x+=dx; y+=dy;
      const color=i===selected?"#ffca48":"white";
      ctx.strokeStyle="#0b1220";
      ctx.lineWidth=8;
      ctx.strokeRect(x,y,w,h);
      ctx.lineWidth=4;
      ctx.strokeStyle=color;
      ctx.strokeRect(x,y,w,h);
      const left=Math.min(x,1504), top=y>54?y-48:y+4;
      ctx.fillStyle=color;
      ctx.fillRect(left,top,86,46);
      ctx.fillStyle="#0b1220";
      ctx.font="bold 34px monospace";
      ctx.fillText(pad(i+1),left+22,top+35);
    }
    // 热像远景同时提供放大窗口，始终从同一实拍图层裁出。
    const target=m.targets[selected];
    if (frame.mode==="thermal" && target && target.width_px < m.width*.4 && canvas.clientWidth>450) {
      const [x,y,w,h] = target.bbox;
      const zoom=2*scale;
      const left=x<m.width/2?1600-w*zoom-35:35;
      const top=y<m.height/2?900-h*zoom-35:75;
      ctx.drawImage(image,x,y,w,h,left,top,w*zoom,h*zoom);
      ctx.lineWidth=3;
      ctx.strokeStyle="white";
      ctx.strokeRect(left,top,w*zoom,h*zoom);
      ctx.fillStyle="#0f1e2e";
      ctx.fillRect(left,top-44,200,44);
      ctx.fillStyle="white";
      ctx.font="28px monospace";
      ctx.fillText("目标局部 ×2",left+15,top-12);
    }
  };
  image.onerror=()=>field("scene","图像加载失败，请重新选择样本");
  image.src=frame.id+(view===2?"-layer":"")+".webp";
}

function detail(index) {
  selected=index;
  const m=frames[current].mission, t=m.targets[index];
  Array.from($("rows").rows).forEach((r,i)=>r.classList.toggle("selected",i===index));
  $("badge").style.setProperty("--grade",t.meets_height?"#15803D":"#B45309");
  field("badge",t.meets_height?"高度达标":"高度不足");
  field("label",t.label+" · 目标高度");
  field("height",t.height_px);
  const end = Math.max(100, Math.ceil(t.height_px/100)*100);
  $("ruler").children[0].style.width=percent(t.height_px/end);
  $("ruler").children[1].style.left=percent(20/end);
  $("ticks").innerHTML=Array.from({length:6},(_,i)=>`<span>${i*end/5}${i===5?" px":""}</span>`).join("");
  const metrics=m.mode==="thermal"
    ? [["检测置信度",percent(t.confidence)],["CLIP 船只",percent(t.clip_boat)],["热源峰值",t.heat_peak+" / 255"]]
    : [["检测置信度",percent(t.confidence)],["目标宽度",t.width_px+" px"],["邻近水域",t.near_water?"检出":"待核实"]];
  $("metrics").innerHTML=metrics.map(([k,v])=>`<div>${k}<strong>${v}</strong></div>`).join("");
  field("advice",t.advice);
  draw();
}
function render() {
  const f=frames[current], m=f.mission;
  field("scene",f.title);
  field("view",f.view+"实拍");
  field("size",m.width+" × "+m.height+" px");
  field("layer",m.mode==="thermal"?"热源叠图":"水域叠图");
  field("wp",m.waypoint+" · "+m.status);
  field("gps",`模拟航点　${m.longitude.toFixed(5)}°E　${m.latitude.toFixed(5)}°N`);
  field("hint",`${m.targets.length} 个目标 · 点击行定位`);
  Array.from($("samples").children).forEach((b,i)=>active(b,i===current));
  Array.from($("log").rows).forEach((r,i)=>r.classList.toggle("selected",i===current));
  $("rows").innerHTML=m.targets.map((t,i)=>`<tr><td><button aria-label="查看目标 ${i+1}">${pad(i+1)}</button></td><td>${t.label}</td><td>${t.height_px} px</td><td>${percent(t.confidence)}</td><td>${t.meets_height?"是":"否"}</td></tr>`).join("");
  Array.from($("rows").rows).forEach((r,i)=>r.onclick=()=>detail(i));
  detail(0);
}

function route() {
  const mode=location.hash.slice(1)||"thermal";
  const upload=mode==="upload";
  $("monitor").hidden=upload;
  $("trial").hidden=!upload;
  if (mode==="sources") $("sources").open=true;
  if (names[mode] && frames[current].mode!==mode) current=frames.findIndex(f=>f.mode===mode);
  document.querySelectorAll("nav a").forEach(a=>a.toggleAttribute("aria-current",a.hash==="#"+(upload?mode:frames[current].mode)));
  if (!upload) render();
}
function select(i,scroll) {
  current=i;
  history.replaceState(null,"","#"+frames[i].mode);
  route();
  if (scroll) window.scrollTo({top:0});
}
function setView(i) {
  view=i;
  Array.from($("views").children).forEach((b,j)=>active(b,i===j));
  draw();
}

function download(format) {
  const m=frames[current].mission;
  let data=JSON.stringify(m,null,2);
  if (format==="csv") {
    const {targets,...base}=m;
    const fields=[...Object.keys(base),"id","label","bbox","width_px","height_px","meets_height","confidence","clip_boat","heat_peak","near_water","advice"];
    const quote=value=>'"'+String(Array.isArray(value)?JSON.stringify(value):value??"").replaceAll('"','""')+'"';
    data="\ufeff"+[fields,...targets.map(t=>fields.map(k=>quote(({...base,...t})[k])))].map(r=>r.join(",")).join("\r\n");
  }
  const link=document.createElement("a");
  link.href=URL.createObjectURL(new Blob([data],{type:format==="csv"?"text/csv;charset=utf-8":"application/json"}));
  link.download=m.waypoint+"."+format;
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),1000);
}
for (const [i,f] of frames.entries()) {
  const m=f.mission, hs=m.targets.map(t=>t.height_px);
  const btn=document.createElement("button");
  btn.innerHTML=`<img src="${f.id}.webp" alt=""><div class="sample-label"><code>${m.waypoint}</code>${f.title.split(" · ")[1]}</div><b class="check">✓</b>`;
  btn.onclick=()=>select(i,false);
  $("samples").append(btn);
  const row=$("log").insertRow();
  const range=hs.length>1?Math.min(...hs)+"–"+Math.max(...hs):hs[0];
  row.innerHTML=`<td><button>${m.waypoint}</button></td><td>${f.title}</td><td>${names[m.mode]}</td><td>${hs.length} 个</td><td>${range} px</td><td>${m.targets.filter(t=>t.meets_height).length} 个</td><td>${m.elapsed_ms.toFixed(2)} ms</td><td>${m.status}</td>`;
  row.onclick=()=>select(i,true);
  $("credits").insertRow().innerHTML=`<td><a href="${f.source}">${f.title}</a></td><td>${f.author}</td><td><a href="${f.license_url}">${f.license}</a></td>`;
}
field("summary",`${frames.length} 组实拍 · ${validation.targets} 个目标 · 平均 ${validation.mean_ms} ms / 帧`);
field("evaluation",`本组参与调参，人工重点框匹配 ${validation.hits} / ${validation.references}（同类 IoU ≥ 0.5），非全量标注。密集船只存在漏检，未验证真实非法采砂案件。计时包含预处理、推理和后处理，未计模型加载、读写和绘制。`);
for (const format of ["json","csv"]) $(format).onclick=()=>download(format);
Array.from($("views").children).forEach((b,i)=>b.onclick=()=>setView(i));
window.addEventListener("hashchange",route);
window.addEventListener("resize",draw);
active($("layer"),true);
route();

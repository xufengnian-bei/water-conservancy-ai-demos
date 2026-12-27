"use strict";
const $ = id => document.getElementById(id);
const rows = report.series, cases = report.cases;
const sources = [
  ["camera_m","前端球机","cam","#08796f"],
  ["ai_m","中心 AI","ai","#155eef"],
  ["rtu_m","RTU 水位计","rtu","#b45309"]
];
const fmt = (n,d=2) => n.toFixed(d);
const signed = n => (n>0?"+":"")+fmt(n);
const score = (n,u="m") => fmt(n,u==="m"?3:2)+"<small> "+u+"</small>";
const metrics = pairs => pairs.map(([name,val])=>`<div>${name}<strong>${val}</strong></div>`).join("");
const badge = (id,pass,label) => {
  $(id).className = "badge "+(pass?"ok":"bad");
  $(id).textContent = label;
};
const press = (id,index) => [...$(id).children].forEach((b,i)=>b.setAttribute("aria-pressed",i===index));
let hour = rows.reduce((i,r,j)=>r.max_diff_cm>rows[i].max_diff_cm?j:i,0);
let view=1;
const chart=$("curve");
let step,offset;
function draw(){
  const w=chart.clientWidth,h=chart.clientHeight,ratio=window.devicePixelRatio;
  if (!w) return;
  chart.width=Math.round(w*ratio);
  chart.height=Math.round(h*ratio);
  const c=chart.getContext("2d");
  c.scale(ratio,ratio);
  const mobile=w<600;
  offset=mobile?37:48;
  step=(w-offset-(mobile?16:24))/23;
  const x=i=>offset+step*i;
  const floor=Math.floor(Math.min(...rows.map(r=>Math.min(r.rtu_m,r.camera_m,r.ai_m-.02)))*20)/20;
  const ceil=Math.ceil(Math.max(...rows.map(r=>Math.max(r.rtu_m,r.camera_m,r.ai_m+.02)))*20)/20;
  const y=v=>10+(ceil-v)/(ceil-floor)*(h-40);
  c.font=(mobile?10:12)+"px Consolas,monospace";
  c.textAlign="right";
  c.fillStyle="#fef2f2";
  rows.forEach((r,i)=>{if(r.max_diff_cm>2)c.fillRect(x(i-.5),10,step,h-40)});
  for(let i=0;i<=Math.round((ceil-floor)*20);i++){
    let v=floor+i/20;
    c.fillStyle="#4b5b6e"; c.fillText(fmt(v),offset-9,y(v)+4);
    c.fillStyle="#dce3ec";c.fillRect(offset,y(v),23*step,1);
  }
  c.beginPath();
  rows.forEach((r,i)=>c.lineTo(x(i),y(r.ai_m+.02)));
  for(let i=23;i>=0;i--) c.lineTo(x(i),y(rows[i].ai_m-.02));
  c.fillStyle="#155eef20"; c.fill();
  c.setLineDash([4,4]); c.strokeStyle="#617184";
  c.beginPath(); c.moveTo(x(hour),8); c.lineTo(x(hour),h-28); c.stroke();
  c.setLineDash([]);
  for (const [key,,cls,color] of sources) {
    c.beginPath(); c.strokeStyle=color; c.lineWidth=cls==="ai"?2.4:1.8;
    rows.forEach((r,i)=>c.lineTo(x(i),y(r[key])));
    c.stroke();
    rows.forEach((r,i)=>{
      if(mobile && hour!==i && r.max_diff_cm<=2)return;
      c.beginPath(); c.arc(x(i),y(r[key]),i===hour?4.6:2.5,0,Math.PI*2);
      c.fillStyle="#fff"; c.fill();c.stroke();
    });
  }
  c.textAlign="center";
  rows.forEach((r,i)=>{
    if(i!==hour && (i%(mobile?4:w<950?2:1)!==0 || Math.abs(i-hour)*step<(mobile?32:41)))return;
    c.fillStyle="#4b5b6e";
    if(hour===i){
      c.fillStyle="#0f1e2e";c.fillRect(x(i)-(mobile?16:21),h-22,mobile?32:42,21);c.fillStyle="white";
    }
    c.fillText(mobile&&hour!==i?r.time.slice(0,2)+"时":r.time,x(i),h-7);
  });
}
new ResizeObserver(draw).observe(chart);
chart.onclick=e=>select(Math.round((e.offsetX-offset)/step));
chart.onkeydown=e=>{
  if(["ArrowLeft","ArrowRight"].includes(e.key)){
    e.preventDefault(); select(hour+(e.key==="ArrowLeft"?-1:1));
  }
};
function marks(r,cal,grid=false){
 const y=r.waterline_y, x=cal.right+32;
 let out=`<g stroke="white" stroke-width="2" fill="white" font-size="33">
 <path d="M${cal.left} 0V1080M${cal.right} 0V1080" stroke-dasharray="10 12" opacity=".7"/>`;
 for(let cm=-Math.floor((1080-cal.ref_y)/cal.px_per_cm);cm<=cal.ref_y/cal.px_per_cm;cm++){
   const top=cal.ref_y-cm*cal.px_per_cm;
   const major=cm%5===0;
   if(!major && cal.px_per_cm<12)continue;
   if(grid && major) out+=`<path d="M0 ${top}h1920" opacity=".38"/>`;
   out+=`<path d="M${x} ${top}h${major?44:23}"/>`;
   if(major && top>24 && top<1056 && (cal.px_per_cm>12||cm%10===0))out+=`<text x="${x+57}" y="${top+10}" stroke="#0f1e2e" stroke-width="5" paint-order="stroke">${fmt(cal.ref_m+cm/100)} m</text>`;
 }
 out+="</g>";
 const labelX = r.ai_m ? 36 : 1610;
 const center=(cal.left+cal.right)/2, labelY=Math.max(10,y-93);
 return out+`<path stroke="#0b1220" stroke-width="8" opacity=".55" d="M0 ${y}h1920"/><path stroke="#ffdb54" stroke-width="4" d="M0 ${y}h1920"/>
 <circle cx="${center}" cy="${y}" r="12" fill="#ffdb54" stroke="#0b1220" stroke-width="4"/>
 <rect x="${labelX}" y="${labelY}" width="263" height="76" rx="6" fill="#0f1e2e" opacity=".95"/>
 <text x="${labelX+31}" y="${labelY+53}" fill="#ffdb54" font-size="46">${fmt(r.ai_m??r.level_m,3)} m</text>`;
}
function select(index){
 hour=Math.max(0,Math.min(23,index));
 const r=rows[hour], ok=r.max_diff_cm<=2;
 $("photo").src="h"+hour+(r.enhanced&&view?"-enhanced":"")+".webp";
 $("overlay").innerHTML=view?marks(r,cases.day.cal,view===2):"";
 $("hour").textContent=r.time;
 $("light").textContent=r.enhanced?(view?"低照度增强":"低照度"):"日间";
 $("count").textContent=String(hour+1).padStart(2,"0")+" / 24";
 $("seek").value=hour;
 press("views",view);
 badge("state",ok,r.status);
 $("level").innerHTML=score(r.ai_m);
 $("diff").innerHTML=score(r.max_diff_cm,"cm");
 $("diff").style.color=ok?"#15803d":"#b91c1c";
 $("needle").style.left=Math.min(100,r.max_diff_cm/6*100)+"%";
 $("advice").textContent="阈值 ±2.0 cm　·　"+r.reason;
 $("values").innerHTML=sources.map(([key,name,cls])=>`<tr><td><span class="series-name ${cls}">${name}</span></td><td>${fmt(r[key],3)}</td><td>${key==="ai_m"?"基准":signed(100*(r[key]-r.ai_m))}</td></tr>`).join("");
 $("metrics").innerHTML=metrics([["水线坐标",r.waterline_y+" px"],["E 字高度",r.e_unit_px+" px"],["单帧耗时",fmt(r.elapsed_ms,1)+" ms"]]);
 [...$("rows").children].forEach((tr,i)=>tr.classList.toggle("chosen",i===hour));
 chart.setAttribute("aria-valuenow",hour);
 chart.setAttribute("aria-valuetext",r.time+" "+r.status);
 draw();
}
$("jump").textContent="超差 "+report.stats.alarms+" 时段 ›";
$("jump").onclick=()=>select((hour+1+rows.slice(hour+1).concat(rows).findIndex(r=>r.max_diff_cm>2))%24);
$("prev").onclick=()=>select((hour+23)%24);
$("next").onclick=()=>select((hour+1)%24);
$("seek").oninput=e=>select(+e.target.value);
[...$("views").children].forEach((b,i)=>b.onclick=()=>{view=i;select(hour)});
rows.forEach((r,i)=>{
 const tr=$("rows").insertRow();
 tr.innerHTML=`<td><button>${r.time}</button></td>`+
 sources.map(([key])=>"<td>"+fmt(r[key],3)+"</td>").join("")+
 [r.camera_ai_cm,r.ai_rtu_cm,r.camera_rtu_cm,r.max_diff_cm].map(n=>"<td>"+fmt(n)+"</td>").join("")+
 `<td><span class="${r.max_diff_cm>2?"bad":"ok"}">${r.status}</span></td><td>${r.reason}</td>`;
 tr.onclick=()=>{select(i);location.hash="monitor";window.scrollTo(0,0)};
});
for(const ext of ["csv","json"]){
 const headers=Object.keys(rows[0]);
 const data=ext==="json"?JSON.stringify(rows,null,2):"\ufeff"+[headers.join(","),...rows.map(r=>headers.map(k=>JSON.stringify(r[k])).join(","))].join("\r\n");
 const url=URL.createObjectURL(new Blob([data],{type:ext==="csv"?"text/csv;charset=utf-8":"application/json"}));
 document.querySelectorAll(".downloads").forEach(el=>el.insertAdjacentHTML("beforeend",`<a class="action" download="ALG05-24h.${ext}" href="${url}">${ext.toUpperCase()}</a>`));
}
const hints={
 day:"Kollau 黑白 E 字尺。对尺面各列的末端取中值，减轻斜向浪面影响。通过刻度周期估计 5 cm 单元高度。",
 splash:"Mulde 洪水实拍。黄黑交替尺以水平投影中值和色度突变抑制白色浪花。原图说明约 4.40 m，局部浪面与描述有差异。",
 night:"实拍日间图降至 18% 亮度并加噪。自动启用双边降噪、Gamma 和 CLAHE，再进行水体分割。",
 virtual:"从 Mulde 实拍图裁出无尺墙面，沿用同一墙面基准并换算缩放比例。通过色度和分割响应定位水线。",
 blue:"Giessen 蓝白条尺实拍。结合水体区域和狭窄反光线定位水面，降低尺面污损干扰。"
};
function compare(){
 const v=$("wipe").value;
 $("divider").style.left=v+"%";
 $("before").style.clipPath="inset(0 "+(100-v)+"% 0 0)";
}
$("wipe").oninput=compare;
function showCase(key){
 const r=cases[key];
 press("samples",Object.keys(cases).indexOf(key));
 $("before").src=key+".webp";
 $("after").src=key+(r.enhanced?"-enhanced":"")+".webp";
 $("caseMark").innerHTML=marks(r,r.cal);
 $("caseTitle").textContent=r.label;
 const pass=Math.abs(r.error_cm)<=2;
 badge("pass",pass,pass?"误差达标":"误差超限");
 $("caseLevel").innerHTML=score(r.level_m);
 $("caseStats").innerHTML=metrics([["标注高程",fmt(r.reference_m,3)+" m"],["读数误差",signed(r.error_cm)+" cm"],["单帧耗时",fmt(r.elapsed_ms,1)+" ms"]]);
 $("calInfo").innerHTML=[["人工标线",r.ref_waterline_y+" px"],["AI 水线",r.waterline_y+" px"],["像素比例",fmt(r.cal.px_per_cm)+" px/cm"],[r.cal.mode==="staff"?"E 字高度":"5 cm 等效高度",r.e_unit_px?r.e_unit_px+" px":"无实体尺"]].map(([a,b])=>`<tr><td>${a}</td><td>${b}</td></tr>`).join("");
 $("explainer").textContent=hints[key];
 $("wipe").value=36;compare();
}
Object.entries(cases).forEach(([key,r])=>{
 const b=document.createElement("button");
 b.innerHTML=`<img alt="" src="${key}.webp"><span class="sample-label">${r.label}<code>${signed(r.error_cm)} cm</code></span>`;
 b.onclick=()=>showCase(key);
 $("samples").appendChild(b);
});
const local=$("local");
let points=[],target=0,photo,sourceWidth,sourceHeight;
["上基准 A","下基准 B","水线 C"].forEach((name,i)=>{
 const box=document.createElement("div");box.className="point";
 box.innerHTML=`<button class="action">${name}</button><code id="pos${i}"></code>`+(i===2?"<small>自动换算</small>":`<label><input id="z${i}" aria-label="${name}高程" type="number" step="0.01" value="${i?"6.30":"6.40"}"> m</label>`);
 box.firstChild.onclick=()=>{target=i;paint()};
 $("points").appendChild(box);
});
function paint(){
 if(!photo)return;
 const c=local.getContext("2d"),w=local.width,h=local.height;
 c.drawImage(photo,0,0,w,h);
 const unit=Math.max(w/650,h/540);
 for(let i=0;i<3;i++){
  $("points").children[i].firstChild.setAttribute("aria-pressed",target===i);
  const point=points[i];
  $("pos"+i).textContent=point?"y = "+Math.round(point.y)+" px":"待定位";
  if(!point)continue;
  const x=point.x*w/sourceWidth, y=point.y*h/sourceHeight;
  c.fillStyle=c.strokeStyle=i===2?"#ffdb54":"#155eef";
  c.lineWidth=2*unit;
  c.beginPath();c.moveTo(0,y);c.lineTo(w,y);c.stroke();
  c.beginPath();c.arc(x,y,6*unit,0,Math.PI*2);c.fill();
  c.fillRect(0,y-12*unit,24*unit,24*unit);
  c.fillStyle=i===2?"#142030":"white";
  c.font="bold "+16*unit+"px monospace";c.fillText("ABC"[i],7*unit,y+6*unit);
 }
 $("trial").textContent="—"; $("ratio").textContent="";$("error").textContent="";
 const [a,b,line]=points,z0=$("z0").valueAsNumber,z1=$("z1").valueAsNumber;
 if(!a||!b)return;
 if(!(b.y>a.y && z0>z1)){
  $("error").textContent="上基准应在下基准上方，且高程更大。请重新定位或修改高程。";return;
 }
 const ratio=(b.y-a.y)/(100*(z0-z1));
 $("ratio").textContent=fmt(ratio,3)+" px/cm";
 if(line) $("trial").innerHTML=score(z0+(a.y-line.y)/ratio/100);
}
function clearPoints(){points=[];target=0;paint()}
function loadImage(url,example){
 const img=new Image();
 img.onload=()=>{
  photo=img;
  sourceWidth=example?1920:img.naturalWidth;sourceHeight=example?1080:img.naturalHeight;
  const scale=Math.min(1,2400/Math.max(sourceWidth,sourceHeight));
  local.width=Math.max(1,Math.round(sourceWidth*scale));
  local.height=Math.max(1,Math.round(sourceHeight*scale));
  local.style.aspectRatio=local.width+" / "+local.height;
  $("size").textContent=(example?"Kollau 标定样本":"本地图片")+" · "+sourceWidth+" × "+sourceHeight+" px";
  if(example){$("z0").value="6.40";$("z1").value="6.30"}
  else URL.revokeObjectURL(url);
  clearPoints();
 };
 img.onerror=()=>{$("error").textContent="图片无法解码，请更换文件";URL.revokeObjectURL(url)};
 img.src=url;
}
local.onclick=e=>{
 if(!photo)return;
 const rect=local.getBoundingClientRect();
 const k=Math.min(rect.width/local.width,rect.height/local.height);
 const x=(e.clientX-rect.left-rect.width/2)/(k*local.width)+.5;
 const y=(e.clientY-rect.top-rect.height/2)/(k*local.height)+.5;
 if(x<0||x>1||y<0||y>1)return;
 points[target]={x:x*sourceWidth,y:y*sourceHeight};
 target=[0,1,2].find(i=>!points[i])??2;
 paint();
};
$("file").onchange=e=>{
 const file=e.target.files[0];
 if(file)loadImage(URL.createObjectURL(file),false);
 e.target.value="";
};
$("clear").onclick=clearPoints;
$("upload").onclick=()=>$("file").click();
$("example").onclick=()=>loadImage("day.webp",true);
$("z0").oninput=$("z1").oninput=paint;
$("credits").innerHTML=[
 ["Pegelstandsmesser_in_der_Kollau_in_Hamburg.jpg","Karbohut","by-sa/4.0"],
 ["Eilenburg_2011_Januarhochwasser_Pegelstand2.jpg","Joeb07","by/3.0"],
 ["Rijkspeilschaal.JPG","S.J. de Waard","by/3.0"]
].map(([name,author,license])=>`<a href="https://commons.wikimedia.org/wiki/File:${name}">${name.replaceAll("_"," ")}</a> · ${author} · <a href="https://creativecommons.org/licenses/${license}/">CC ${license.toUpperCase().replace("/"," ")}</a>`).join("<br>")+"<br>来自 Wikimedia Commons。裁切、缩放、降照加噪、水面位移和标线等派生图沿用所列许可。";
function navigate(){
 const pages=["monitor","cases","calibrate","ledger"];
 const key=pages.includes(location.hash.slice(1))?location.hash.slice(1):"monitor";
 pages.forEach(k=>$(k).hidden=k!==key);
 document.querySelectorAll("nav a").forEach(a=>{
  if(a.hash==="#"+key)a.setAttribute("aria-current","page");
  else a.removeAttribute("aria-current");
 });
 window.scrollTo(0,0);
 if(key==="monitor")draw();
}
window.addEventListener("hashchange",navigate);
showCase("splash");loadImage("day.webp",true);select(hour);navigate();

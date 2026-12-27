'use strict';
const $ = id => document.getElementById(id);
const text = (id, value) => $(id).textContent = value;
const pressed = (button, yes) => button.setAttribute('aria-pressed', String(yes));
const colors = ['#15803D','#C2410C','#B91C1C'];
const names = ['正常','泄洪','溢洪'];
const time = r => r.timestamp.slice(0,5);
const percent = n => (n*100).toFixed(2)+'%';
const signed = n => (n>0?'+':'') + n.toFixed(2)+' m';
const num = n => n.toLocaleString('zh-CN');
const size = r => r.boxes.length ? r.boxes[0].slice(2).join('×')+' px' : '—';
const {frames,profiles,sources} = report;
const alerts = frames.filter(r=>r.grade).sort((a,b)=>b.timestamp.localeCompare(a.timestamp));
let selected, sequence, overlay=true, filter=0, xPoints=[];
const subset=()=>alerts.filter(r=>!filter || r.grade===filter);

function view() {
  const r=selected;
  $('scene').src=(overlay && r.capture) || r.raw;
  $('scene').alt=r.name+' '+r.state;
  pressed($('det'),overlay);
  pressed($('raw'),!overlay);
  text('caption',r.camera+'  /  '+r.timestamp);
  text('resolution',r.width+' × '+r.height+' px');
}
function render(r) {
  selected=r;
  const code=r.station, s=profiles[code];
  sequence=frames.filter(f=>f.station===code);
  $('station').value=code;
  text('meta',code+'  /  '+s.camera+'  ·  '+s.gates+' 孔  ·  总库容 '+num(s.total)+' 万 m³');
  view();
  $('frames').replaceChildren();
  $('points').replaceChildren();
  for (const f of sequence) {
    const b=document.createElement('button');
    b.style.setProperty('--grade',colors[f.grade]);
    pressed(b,f===r);
    b.title=f.name+' '+f.timestamp+' '+f.state;
    b.onclick=()=>render(f);
    b.innerHTML=`<img src="${f.raw}" alt=""><span class="sample-label"><span>${time(f)}</span>${names[f.grade]}</span><i class="check">✓</i>`;
    $('frames').append(b);
    const point=b.cloneNode(false);
    point.onclick=b.onclick;
    point.innerHTML=time(f)+'<span>'+names[f.grade]+'</span>';
    $('points').append(point);
  }
  text('state',r.state);
  $('state').style.setProperty('--grade',colors[r.grade]);
  $('foam').innerHTML=(100*r.foam_ratio).toFixed(2)+'<small>%</small>';
  text('cost',r.ms.toFixed(2)+' ms');
  $('scaleBar').innerHTML=`<i style="width:${percent(r.foam_ratio)}"></i><b style="left:${percent(r.foam_ratio)}"></b>`;
  text('count',r.boxes.length+' 个');
  text('size',size(r));
  text('coverage',percent(r.box_ratio));
  $('level').innerHTML=r.level_m.toFixed(2)+'<small>m</small>';
  text('delta',signed(r.delta_m));
  $('delta').style.color=r.delta_m>0?'#C2410C':'#142030';
  text('vol',num(r.storage)+' / '+num(s.total)+' 万 m³');
  document.querySelector('.track i').style.width=percent(r.storage/s.total);
  text('limit',s.limit_m+' m');
  text('design',s.design_m+' m');
  text('gates',s.gates+' 孔');
  draw();
  list();
}
function list() {
  [...$('filters').children].forEach((btn,i)=>{
    pressed(btn,i===filter);
    btn.textContent=['全部','橙色泄洪','红色溢洪'][i]+' '+alerts.filter(r=>!i||i===r.grade).length;
    btn.onclick=()=>{filter=i;list()};
  });
  const box=$('list');
  const scroll=box.scrollTop;
  box.replaceChildren();
  for(const r of subset()) {
    const b=document.createElement('button');
    b.className='event';
    pressed(b,r===selected);
    b.style.setProperty('--grade',colors[r.grade]);
    b.innerHTML=`<img alt="" src="${r.capture}"><span><b>${r.state}</b><small>${r.name} · <time>${time(r)}</time></small></span><em>${r.level_m.toFixed(2)} m<br>${size(r)}</em>`;
    b.onclick=()=>{render(r);$('viewer').scrollIntoView({block:'nearest'})};
    box.append(b);
  }
  box.scrollTop=scroll;
}
function draw() {
  const c=$('trend'), w=c.clientWidth, h=c.clientHeight, d=window.devicePixelRatio;
  c.width=w*d; c.height=h*d;
  const g=c.getContext('2d');
  g.scale(d,d);
  const edge=w<460 ? 46 : 62;
  const levels=sequence.map(r=>r.level_m), amounts=sequence.map(r=>r.storage);
  const limit=profiles[selected.station].limit_m;
  const range=(values,margin=.1)=>{
    const min=Math.min(...values),max=Math.max(...values),pad=Math.max(.1,(max-min)*margin);
    const a=min-pad,b=max+pad;
    return {at:n=>12+(b-n)/(b-a)*(h-24),label:i=>a+(b-a)*i/4};
  };
  const L=range([...levels,limit]), V=range(amounts,.48);
  const x=i=>edge+i*(w-2*edge)/(sequence.length-1);
  xPoints=sequence.map((_,i)=>x(i));
  function path(points,color,width,dash=[]) {
    g.beginPath();g.strokeStyle=color;g.lineWidth=width;g.setLineDash(dash);
    points.forEach(([a,b],i)=>i?g.lineTo(a,b):g.moveTo(a,b));
    g.stroke();g.setLineDash([]);
  }
  g.font='11px Consolas,monospace';g.textBaseline='middle';
  for(let i=0;i<=4;i++){
    const y=L.at(L.label(i));
    path([[edge,y],[w-edge,y]],'#E8EDF3',1);
    g.textAlign='right';g.fillStyle='#155EEF';g.fillText(L.label(i).toFixed(1),edge-5,y);
    g.textAlign='left';g.fillStyle='#4B5B6E';g.fillText(Math.round(V.label(i)),w-edge+5,y);
  }
  const focus=sequence.indexOf(selected);
  path([[x(focus),6],[x(focus),h-6]],'#8DA6C7',1,[3,3]);
  path([[edge,L.at(limit)],[w-edge,L.at(limit)]],'#C2410C',1.4,[6,4]);
  for(const [values,scale,color,dash] of [[amounts,V,'#586977',[3,3]],[levels,L,'#155EEF',[]]]) {
    const points=values.map((v,i)=>[x(i),scale.at(v)]);
    path(points,color,2,dash);
    points.forEach(([a,b],i)=>{
      g.beginPath();g.arc(a,b,i===focus?5:3,0,Math.PI*2);
      g.fillStyle=i===focus?color:'#fff';g.fill();g.strokeStyle=color;g.stroke();
    });
  }
  $('points').style.paddingInline=(edge-$('points').firstChild.offsetWidth/2)+'px';
}
$('trend').onclick=e=>{
  const pos=e.clientX-$('trend').getBoundingClientRect().left;
  render(sequence[xPoints.indexOf(xPoints.reduce((a,b)=>Math.abs(a-pos)<Math.abs(b-pos)?a:b))]);
};
function download(type){
  const rows=subset();
  const json=type==='json';
  const quote=v=>'"'+String(Array.isArray(v)?JSON.stringify(v):v).replaceAll('"','""')+'"';
  const content=json?JSON.stringify(rows,null,2):'\ufeff'+[report.fields.join(','),...rows.map(r=>report.fields.map(k=>quote(r[k])).join(','))].join('\r\n');
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([content],{type:json?'application/json':'text/csv;charset=utf-8'}));
  a.download='ALG06-'+['全部','泄洪','溢洪'][filter]+'告警.'+type;
  a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
}
for(const t of ['json','csv']) $(t).onclick=()=>download(t);
$('raw').onclick=()=>{overlay=false;view()};
$('det').onclick=()=>{overlay=true;view()};
for(const [k,s] of Object.entries(profiles)) $('station').add(new Option(s.name,k));
$('station').onchange=()=>{
  const rows=frames.filter(r=>r.station===$('station').value);
  filter=0;render(rows[Math.floor(rows.length/2)]);
};
text('gpu',report.device.replace('NVIDIA GeForce ',''));
text('method',report.models.join(' + ')+'。以水域语义、白沫纹理和多组文本提示词进行联合判定，保留宽高均不小于 48 px 的目标。白沫占比为目标内白沫像素占全图的比例，框选占比按矩形并集计算。'+report.timing+'。');
$('credits').innerHTML=sources.map(s=>`<p><a href="${s.url}">${s.title}</a> · ${s.author} · <a href="${s.license_url}">${s.license}</a></p>`).join('');
render(frames.filter(r=>r.station===$('station').value)[2]);
new ResizeObserver(draw).observe($('trend'));

// 本地预览按 8 px 网格寻找亮色纹理连通区域，不接入预计算台账。
$('upload').onclick=()=>$('local').showModal();
$('close').onclick=()=>$('local').close();
$('file').onchange=async e=>{
  const file=e.target.files[0], c=$('trial');
  if(!file) return;
  c.hidden=true;
  try {
    const img=await createImageBitmap(file);
    const ratio=Math.min(1,1280/Math.max(img.width,img.height));
    const w=c.width=Math.max(1,Math.round(img.width*ratio)),h=c.height=Math.max(1,Math.round(img.height*ratio));
    const g=c.getContext('2d');
    g.drawImage(img,0,0,w,h);img.close();
    const pixels=g.getImageData(0,0,w,h).data;
    const cols=Math.floor(w/8),rows=Math.floor(h/8),cells=new Uint8Array(cols*rows);
    for(let i=0;i<cells.length;i++) {
      const x=i%cols*8,y=Math.floor(i/cols)*8;
      let n=0,min=255,max=0;
      for(let a=y;a<y+8;a++)for(let b=x;b<x+8;b++){
        const k=4*(a*w+b),r=pixels[k],v=pixels[k+1],blue=pixels[k+2];
        const avg=(r+v+blue)/3;
        min=Math.min(min,avg);max=Math.max(max,avg);
        if(avg>165 && Math.max(r,v,blue)-Math.min(r,v,blue)<56)n++;
      }
      if(n>=18 && max-min>10)cells[i]=1;
    }
    let count=0;
    for(let i=0;i<cells.length;i++)if(cells[i]){
      const queue=[i];cells[i]=0;
      let left=cols,right=0,top=rows,bottom=0;
      for(let j=0;j<queue.length;j++){
        const k=queue[j],x=k%cols,y=Math.floor(k/cols);
        left=Math.min(left,x);right=Math.max(right,x);top=Math.min(top,y);bottom=Math.max(bottom,y);
        for(const t of [k-cols,k+cols,x?k-1:-1,x<cols-1?k+1:-1])if(cells[t]){
          cells[t]=0;queue.push(t);
        }
      }
      const bw=(right-left+1)*8,bh=(bottom-top+1)*8;
      if(Math.min(bw,bh)<48 || queue.length*64<bw*bh*.12)continue;
      count++;g.fillStyle='rgba(21,94,239,.27)';
      for(const t of queue)g.fillRect(t%cols*8,Math.floor(t/cols)*8,8,8);
      g.strokeStyle='#155eef';g.lineWidth=3;g.strokeRect(left*8,top*8,bw,bh);
    }
    c.hidden=false;
    text('message',`预览 ${w} × ${h} px · 检出 ${count} 个候选区域（宽高均 ≥ 48 px）。反光、天空及坝面可能被选中。`);
  }catch{ text('message','无法解码该图片，请重新选择 JPG 或 PNG 文件。') }
};

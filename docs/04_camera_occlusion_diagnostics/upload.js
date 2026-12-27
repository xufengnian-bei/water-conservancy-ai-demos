'use strict';
// Canvas 初筛仅处理本地像素，不沿用样本推理值。
(() => {
  const canvas = $('canvas'), ctx = canvas.getContext('2d',{willReadFrequently:true});
  let original, boxes, marked;
  function draw() {
    ctx.putImageData(original,0,0);
    if (marked) {
      ctx.fillStyle = 'rgba(194,65,12,.35)';
      ctx.strokeStyle = '#FDBA74';
      for (const box of boxes) {
        ctx.fillRect(...box);
        ctx.strokeRect(...box);
      }
    }
    $('toggle').textContent = marked ? '显示原图' : '显示疑似遮挡区域';
  }
  function analyze() {
    const {width:w,height:h,data} = original;
    const n=w*h, gray=new Float32Array(n), channels=[0,0,0];
    let sum=0, dark=0, lap=0, saturated=0;
    for(let i=0;i<n;i++) {
      const r=data[i*4], g=data[i*4+1], b=data[i*4+2];
      channels[0]+=r; channels[1]+=g; channels[2]+=b;
      gray[i]=.299*r+.587*g+.114*b;
      sum+=gray[i];
      dark+=gray[i]<16;
      saturated+=Math.max(r,g,b)>80 && Math.min(r,g,b)<.08*Math.max(r,g,b);
    }
    const span = (Math.max(...channels)-Math.min(...channels))/n;
    const step = Math.max(12,Math.ceil(w/24));
    const cells=[];
    for (let y=1;y<h-1;y+=step) for(let x=1;x<w-1;x+=step) {
      const dx=Math.min(step,w-1-x), dy=Math.min(step,h-1-y);
      let light=0, energy=0, signed=0;
      for(let yy=y;yy<y+dy;yy++) for(let xx=x;xx<x+dx;xx++) {
        const i=yy*w+xx;
        light+=gray[i];
        const d=gray[i-1]+gray[i+1]+gray[i-w]+gray[i+w]-4*gray[i];
        energy+=d*d;
        signed+=d;
      }
      const area=dx*dy, variance=Math.max(0,energy/area-(signed/area)**2);
      lap+=variance*area;
      cells.push({box:[x,y,dx,dy],mean:light/area,v:variance});
    }
    lap/=(w-2)*(h-2);
    const black=dark/n>.94 && sum/n<12;
    const cast=span>85 || saturated/n>.55;
    const blur=lap<15;
    boxes=black || blur ? [] : cells.filter(c=>
      (c.v<8 && c.mean<.7*sum/n) || c.v>Math.max(140,2.8*lap)).map(c=>c.box);
    const ratio=boxes.reduce((s,b)=>s+b[2]*b[3],0)/n;
    const issues=black ? ['黑屏'] : [cast && '偏色',blur && '模糊',ratio>.02 && '疑似局部遮挡'].filter(Boolean);
    $('localResult').innerHTML = `<h3>${issues.join(' · ') || '未见明显异常'}</h3>
      <div class="readings">${metric('平均亮度',(sum/n).toFixed(1),'灰阶')}
      ${metric('通道均值差',span.toFixed(1),'灰阶')}${metric('清晰度',lap.toFixed(1),'灰阶²')}
      ${metric('暗像素',(dark/n*100).toFixed(1),'%')}${metric('极端饱和',(saturated/n*100).toFixed(1),'%')}
      ${metric('候选面积',(ratio*100).toFixed(1),'%')}</div>`;
    marked=true;
    draw();
    $('toggle').hidden=!boxes.length;
  }
  async function inspect(file) {
    if (!file) return;
    $('error').textContent='';
    try {
      if(!['image/jpeg','image/png','image/webp'].includes(file.type)) throw Error();
      const image=await createImageBitmap(file);
      const scale=Math.min(1,800/Math.max(image.width,image.height));
      canvas.width=Math.round(image.width*scale);
      canvas.height=Math.round(image.height*scale);
      ctx.drawImage(image,0,0,canvas.width,canvas.height);
      image.close();
      if(Math.min(canvas.width,canvas.height)<3) throw Error();
      original=ctx.getImageData(0,0,canvas.width,canvas.height);
      analyze();
      $('drop').hidden=true;
      canvas.hidden=$('replace').hidden=false;
    } catch {
      $('drop').hidden=false;
      canvas.hidden=$('replace').hidden=$('toggle').hidden=true;
      $('localResult').textContent='';
      $('error').textContent='图片过小或无法解码，请重新选择 JPEG、PNG 或 WebP 图片。';
    }
  }
  $('toggle').onclick=()=>{marked=!marked;draw()};
  $('drop').onclick=$('replace').onclick=()=>$('file').click();
  $('file').onchange=e=>{inspect(e.target.files[0]);e.target.value=''};
  $('upload').ondragover=e=>{e.preventDefault();$('upload').classList.add('drag')};
  $('upload').ondragleave=()=>$('upload').classList.remove('drag');
  $('upload').ondrop=e=>{e.preventDefault();$('upload').classList.remove('drag');inspect(e.dataTransfer.files[0])};
})();

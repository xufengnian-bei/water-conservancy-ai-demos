"use strict";
(() => {
  const canvas=$("local"), ctx=canvas.getContext("2d",{willReadFrequently:true});
  let image, thermal=true, request=0;
  const cell=5;

  // 按小块聚合亮度或色差，再用四邻域合并超过分位线的候选。
  function estimate() {
    field("cutValue",$("cut").value+"%");
    field("method",thermal?"提取高亮热源，适用于白热或亮度随温度升高的热像。":"以相邻像素色差提取显著边缘，水纹和植被也可能入选。");
    if (!image) return;
    const scale=Math.min(1,1280/Math.max(image.width,image.height));
    const w=canvas.width=Math.max(1,Math.round(image.width*scale));
    const h=canvas.height=Math.max(1,Math.round(image.height*scale));
    ctx.drawImage(image,0,0,w,h);
    const pixels=ctx.getImageData(0,0,w,h).data;
    const cols=Math.ceil(w/cell), rows=Math.ceil(h/cell);
    const score=new Float32Array(cols*rows);
    for(let y=0;y<h;y++) for(let x=0;x<w;x++) {
      const p=(y*w+x)*4, left=x?p-4:p, above=y?p-4*w:p;
      let v=0;
      if(thermal) v=(pixels[p]*.299+pixels[p+1]*.587+pixels[p+2]*.114);
      else for(let c=0;c<3;c++) v+=Math.abs(pixels[p+c]-pixels[left+c])+Math.abs(pixels[p+c]-pixels[above+c]);
      score[Math.floor(y/cell)*cols+Math.floor(x/cell)]+=v/(cell*cell);
    }
    const cut=score.slice().sort()[Math.floor(score.length*Number($("cut").value)/100)];
    const found=[];
    for(let i=0;i<score.length;i++) {
      if(score[i]<=cut) continue;
      const q=[i];
      score[i]=0;
      let l=w,r=0,t=h,b=0;
      for(let k=0;k<q.length;k++) {
        const j=q[k], x=j%cols, y=Math.floor(j/cols);
        l=Math.min(l,x*cell); r=Math.max(r,(x+1)*cell);
        t=Math.min(t,y*cell); b=Math.max(b,(y+1)*cell);
        for(const n of [x?j-1:-1,x+1<cols?j+1:-1,j-cols,j+cols]) {
          if(score[n]>cut) {q.push(n);score[n]=0;}
        }
      }
      if(q.length>=4) found.push({l,t,width:Math.min(w,r)-l,height:Math.min(h,b)-t,count:q.length});
    }
    const boxes=found.sort((a,b)=>b.count-a.count).slice(0,20);
    field("amount",boxes.length);
    ctx.lineWidth=Math.max(2,w/500);
    ctx.font="bold "+Math.max(12,w/55)+"px monospace";
    $("estimates").innerHTML=boxes.map(({l,t,width,height},i)=>{
      const ph=Math.round(height*image.height/h), pw=Math.round(width*image.width/w);
      ctx.fillStyle=ctx.strokeStyle=ph>=20?"#155eef":"#c2410c";
      ctx.strokeRect(l,t,width,height);
      ctx.fillText(pad(i+1),l,Math.max(18,t-3));
      return `<tr><td>${pad(i+1)}</td><td>${pw} px</td><td>${ph} px</td><td>${ph>=20?"达标":"不足"}</td></tr>`;
    }).join("");
  }
  async function load(file) {
    if(!file) return;
    const token=++request;
    field("error","");
    const url=URL.createObjectURL(file);
    try {
      if(!["image/png","image/jpeg","image/webp"].includes(file.type)) throw new Error();
      const next=new Image();
      next.src=url;
      await next.decode();
      if(token!==request) return;
      image=next;
      $("pick").hidden=true;
      canvas.hidden=$("replace").hidden=false;
      field("filename",file.name+" · "+image.width+" × "+image.height+" px");
      estimate();
    } catch {
      if(token===request) field("error","无法解码该文件，请选择 JPEG、PNG 或 WebP 图片。");
    } finally { URL.revokeObjectURL(url); }
  }
  $("replace").onclick=$("pick").onclick=()=>$("file").click();
  $("file").onchange=e=>{load(e.target.files[0]);e.target.value="";};
  for(const node of [$("pick"),canvas]) {
    node.ondragover=e=>e.preventDefault();
    node.ondrop=e=>{e.preventDefault();load(e.dataTransfer.files[0]);};
  }
  $("cut").oninput=estimate;
  Array.from($("inputMode").children).forEach((button,i)=>button.onclick=()=>{
    thermal=i===0;
    Array.from($("inputMode").children).forEach(b=>active(b,b===button));
    estimate();
  });
  estimate();
})();

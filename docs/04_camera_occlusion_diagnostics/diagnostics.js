'use strict';
const $ = id => document.getElementById(id);
const entries = report.results;
const orders = entries.map(r => r.order).filter(Boolean);
const shortTime = iso => iso.slice(0,19).replace('T',' ');
const level = row => row.order?.level || '正常';
const color = row => report.colors[level(row)];
let selected = 1;
let overlay = false;
$('device').textContent = 'CLIP ViT-B/32 · ' + report.hardware.replace('NVIDIA GeForce ', '') + ' 实测预计算';
$('time').innerHTML = '批次时间　<time>' + shortTime(report.validated_at) + '</time>';
$('sources').innerHTML = report.sources.map(s =>
  `<li>${s.scene} · <a href="${s.page}">${s.work}</a> · ${s.author} · <a href="${s.license_url}">${s.license}</a></li>`).join('');
$('samples').innerHTML = entries.map((r,i) => `
  <button data-index="${i}" style="--grade:${color(r)}" title="${r.station} · ${r.point}">
    <img src="media/${r.key}-thumb.webp" alt="">
    <span class="check">✓</span><span class="sample-label"><span>${r.fault}</span></span>
  </button>`).join('');
function metric(name, value, unit='') {
  return `<div>${name}<strong>${value} <small>${unit}</small></strong></div>`;
}
function renderView() {
  const r = entries[selected];
  $('timeline').hidden = !r.metrics.static_run_s || $('monitor').hidden;
  const playback = r.metrics.frames > 1 && !overlay;
  $('photo').hidden = playback;
  $('video').hidden = !playback;
  if (!playback) $('video').pause();
  $('photo').src = 'media/' + r.key + (overlay ? '-overlay' : '') + '.webp';
  $('photo').alt = r.point + (overlay ? '异常定位叠图' : '原始画面');
  $('legend').hidden = !overlay;
  $('legend').textContent = r.metrics.occlusion_pct ? '橙色 · 疑似遮挡区域' : r.order ? '红框 · 整帧异常' : '未检出遮挡';
  [...$('views').children].forEach((b,i) => b.setAttribute('aria-pressed', i === Number(overlay)));
}
function renderOrder() {
  const order = entries[selected].order;
  $('orderId').textContent = order?.id || '';
  $('orderInfo').hidden = !order;
  $('noOrder').hidden = !!order;
  if (!order) return;
  $('trigger').innerHTML = `触发 <time>${shortTime(order.triggered_at).slice(5)}</time>`;
  $('sla').innerHTML = `SLA <b>${order.sla_h} h</b> · 截止 <time>${order.due_at.slice(5,16).replace('T',' ')}</time>`;
  $('advice').textContent = order.advice;
  const n = report.states.indexOf(order.status);
  $('workflow').innerHTML = report.states.map((s,i) => {
    const done = i < n || n === 3;
    return `<li data-step="${done?'✓':i+1}" class="${done?'done':i===n?'active':''}"
       title="${order.history[i]?.at || ''}">${s}</li>`;
  }).join('');
  $('advance').textContent = ['模拟派单','接单处理','现场复核通过','已复核归档'][n];
  $('advance').disabled = n === 3;
}
function renderLedger() {
  const open = orders.filter(o => o.status !== report.states.at(-1)).length;
  $('summary').textContent = `全省模拟点位 ${entries.length} 处 · 待闭环 ${open} 单`;
  $('rows').innerHTML = entries.map((r,i) => `
    <tr data-index="${i}" class="${selected===i?'chosen':''}">
      <td><button>${r.station}</button></td><td>${r.point}</td><td>${r.fault}</td>
      <td><span class="dot" style="--grade:${color(r)}">${level(r)}</span></td>
      <td>${r.metrics.occlusion_pct.toFixed(2)}%</td>
      <td>${r.metrics.fps ? r.metrics.freeze_s.toFixed(2)+' s' : '—'}</td>
      <td>${r.order ? r.order.sla_h+' h' : '—'}</td><td>${r.order?.status || '—'}</td>
      <td><button>查看详情</button></td>
    </tr>`).join('');
}
function trend(m) {
  if (!m.static_run_s) return;
  const values = m.static_run_s;
  const seconds = values.length/m.fps;
  const points = values.map((v,i)=>[(i+1)*600/values.length,75-v/seconds*72].join(','));
  const y = 75 - 2/seconds*72;
  $('duration').textContent = values.length+' 帧 · '+m.fps+' 帧/s · 阈值 2 s';
  $('trace').innerHTML = `<path d="M0 75H600" stroke="#D7DFE8"/>
    <path d="M0 ${y}H600" stroke="#B45309" stroke-dasharray="5 4"/>
    <polyline points="0,75 ${points.join(' ')}" stroke="#155EEF" stroke-width="2"/>`;
  $('axis').innerHTML = [0,.25,.5,.75,1].map(t=>`<span>${seconds*t} s</span>`).join('');
}
function select(i) {
  selected = i;
  const r = entries[i], m = r.metrics;
  [...$('samples').children].forEach((b,j) => b.setAttribute('aria-pressed', j === i));
  $('resolution').textContent = `${r.width} × ${r.height} px`;
  $('point').innerHTML = `<code>${r.station}</code>　${r.point}`;
  const source = report.sources.find(s=>s.key===r.key) || report.sources[0];
  $('origin').innerHTML = `${r.origin} · <a href="${source.page}">Wikimedia Commons</a>`;
  $('monitor').style.setProperty('--grade', color(r));
  $('alert').textContent = level(r);
  $('fault').textContent = r.fault;
  $('reason').textContent = r.reason;
  const frozen = m.freeze_s > 0;
  const ratio = frozen ? 100*m.freeze_s*m.fps/m.frames : m.occlusion_pct;
  $('unit').textContent = frozen ? '冻结时长' : '遮挡占比';
  $('value').innerHTML = (frozen ? m.freeze_s : ratio).toFixed(2) + (frozen ? '<small> s</small>' : '<small> %</small>');
  $('bar').style.width = ratio + '%';
  $('ticks').innerHTML = [0,25,50,75,100].map(v=>`<span>${frozen?v*m.frames/m.fps/100+' s':v+'%'}</span>`).join('');
  $('metrics').innerHTML = metric('平均亮度',m.brightness.toFixed(1),'灰阶') +
    metric('色偏距离',m.color_shift.toFixed(1),'Lab') +
    metric('清晰度',m.sharpness.toFixed(1),'灰阶²') +
    metric('帧间 MAE',m.mae?.toFixed(3) ?? '—',m.fps?'灰阶':'') +
    metric('帧间 SSIM',m.ssim?.toFixed(4) ?? '—') +
    (frozen ? metric('遮挡占比',m.occlusion_pct.toFixed(2),'%') : metric('有效像素',m.valid_pct.toFixed(1),'%'));
  $('evidence').innerHTML = `<span>CLIP 语义 · ${r.clip_label}</span><b>${m.clip_pct.toFixed(2)} %</b>`;
  trend(m);
  renderView();
  renderOrder();
  renderLedger();
}
$('advance').onclick = () => {
  const order = entries[selected].order;
  const next = report.states[report.states.indexOf(order.status)+1];
  if (!next) return;
  order.status = next;
  order.history.push({status:next,at:new Date().toISOString()});
  renderOrder();
  renderLedger();
};
function download(button) {
  const all = !!button.closest('#ledger');
  const list = all ? orders : [entries[selected].order];
  const format = button.dataset.format;
  const keys = Object.keys(list[0]);
  const quote = v => '"' + (typeof v === 'object' ? JSON.stringify(v) : String(v)).replaceAll('"','""') + '"';
  const text = format==='json' ? JSON.stringify(list,null,2) :
    '\uFEFF' + [keys.join(','), ...list.map(o=>keys.map(k=>quote(o[k])).join(','))].join('\r\n');
  const url = URL.createObjectURL(new Blob([text],{type:format==='json'?'application/json':'text/csv;charset=utf-8'}));
  const link = document.createElement('a');
  link.href = url;
  link.download = (all ? 'orders' : list[0].id) + '.' + format;
  link.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
}
document.querySelectorAll('[data-format]').forEach(b=>b.onclick=()=>download(b));
[...$('views').children].forEach((b,i)=>b.onclick=()=>{overlay=!!i;renderView()});
function navigate() {
  const page = ['#ledger','#upload'].includes(location.hash) ? location.hash : '#monitor';
  $('monitor').hidden = page!=='#monitor';
  $('timeline').hidden = $('monitor').hidden || !entries[selected].metrics.static_run_s;
  $('ledger').hidden = page==='#upload';
  $('upload').hidden = page!=='#upload';
  if ($('monitor').hidden) $('video').pause();
  document.querySelectorAll('nav a').forEach(a=>a.toggleAttribute('aria-current',a.hash===page));
  window.scrollTo(0,0);
}
function go(hash) {
  if(location.hash!==hash) history.pushState(null,'',hash);
  navigate();
}
document.querySelectorAll('nav a').forEach(a=>a.onclick=e=>{e.preventDefault();go(a.hash)});
window.addEventListener('popstate',navigate);
for(const el of [$('samples'),$('rows')]) el.onclick = e => {
  const target = e.target.closest('[data-index]');
  if (!target) return;
  select(Number(target.dataset.index));
  if(el===$('rows')) go('#monitor');
};
select(selected);
navigate();

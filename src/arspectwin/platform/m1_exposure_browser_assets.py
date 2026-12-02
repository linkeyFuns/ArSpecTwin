"""Bilingual exposure browser assets. Charts only connect saved native pixel counts."""
# ruff: noqa: E501 -- embedded HTML/CSS/JS assets, not Python statement lines

HTML = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ArSpecTwin · Exposure tasks</title><link rel="stylesheet" href="/app.css">
<script src="/app.js" defer></script></head><body><main>
<header><div><p class="eyebrow">ArSpecTwin / M1</p><h1 id="title"></h1></div>
<nav><button id="lang" type="button">English</button><button id="refresh" type="button"></button></nav></header>
<p id="intro" class="intro"></p><p id="message" role="status" class="message"></p>
<div id="metrics" class="metrics"></div>
<section class="panel"><h2 id="list-title"></h2><div class="table-scroll"><table>
<thead><tr id="headings"></tr></thead><tbody id="rows"></tbody></table></div></section>
<section class="panel"><div class="detail-heading"><h2 id="detail-title"></h2><button id="run" type="button" disabled></button></div>
<p id="detail"></p><div id="legend" class="legend"></div><div id="plots" hidden>
<div class="plot"><h3 id="wide-title"></h3><canvas id="wide" width="900" height="360"></canvas></div>
<div class="plot"><h3 id="focus-title"></h3><canvas id="focus" width="900" height="360"></canvas></div></div>
<div id="downloads" class="downloads"></div><p id="limitation" class="note"></p></section>
<section class="panel"><h2 id="runs-title"></h2><div id="runs"></div></section>
<footer id="footer"></footer></main></body></html>"""

CSS = """*{box-sizing:border-box}body{margin:0;background:#f3f6fa;color:#172b43;font:15px/1.6 system-ui,'Microsoft YaHei',sans-serif}
main{max-width:1440px;margin:28px auto;padding:0 28px}header,.detail-heading{display:flex;align-items:center;justify-content:space-between;gap:16px}
h1{font-size:30px;margin:0}h2{font-size:20px;margin:0 0 16px}h3{font-size:15px;margin:12px 0}p{margin:10px 0}
.eyebrow{letter-spacing:2px;font-size:12px;color:#47647e;margin:0}nav{display:flex;gap:10px}.intro,.note,footer{color:#566b80}
button,a{font:inherit}button{border:1px solid #b9c9db;border-radius:6px;background:white;color:#153b5c;padding:7px 14px;cursor:pointer}
button:hover{background:#e8f1fa}button:disabled{opacity:.48;cursor:not-allowed}#run{background:#175884;color:white;white-space:nowrap}
.panel{background:white;border:1px solid #dae2ec;border-radius:9px;padding:22px;margin:18px 0}.metrics{display:flex;flex-wrap:wrap;gap:12px}
.metric{background:white;border:1px solid #dae2ec;border-radius:7px;padding:12px 20px;flex:1;min-width:145px}.metric strong{display:block;font-size:24px}
.message{padding:10px 14px;background:#e9f0f7;border-left:3px solid #3b739c;min-height:42px}.message.error{background:#fff0ef;border-color:#b9473c;color:#9d2923}
.table-scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px}th,td{padding:11px 12px;text-align:left;border-bottom:1px solid #e6ebf2;vertical-align:middle}
th{background:#f5f8fc;white-space:nowrap}tr.selected{background:#eaf3fb}.badge{display:inline-block;padding:2px 9px;border-radius:4px;background:#edf0f4}
.completed{color:#1d674d;background:#e6f4ec}.queued{color:#315c83;background:#eaf0f8}.running{color:#875500;background:#fff3d8}.failed,.plan_blocked,.failed_catalog{color:#a6372b;background:#fcecea}
.policy{font-family:ui-monospace,monospace;font-size:12px}.legend{display:flex;gap:20px;flex-wrap:wrap;font-size:13px}#plots{display:grid;grid-template-columns:1.4fr 1fr;gap:24px}#plots[hidden]{display:none}
canvas{width:100%;height:auto;background:#fff;border:1px solid #e3e9f0;border-radius:5px}.downloads{display:flex;gap:10px;flex-wrap:wrap;margin:16px 0}
.downloads a{border:1px solid #ccd9e7;padding:4px 10px;border-radius:5px;color:#245b86;text-decoration:none;font-size:13px}
.trace-0{color:#244f83}.trace-1{color:#cf6b2e}.trace-2{color:#238b80}
.note{font-size:13px}footer{font-size:12px;padding:8px 0 30px}#runs p{font-size:13px;font-family:ui-monospace,monospace;overflow-wrap:anywhere}
@media(max-width:850px){main{padding:0 14px}header{align-items:flex-start}h1{font-size:23px}.panel{padding:16px}#plots{grid-template-columns:1fr}nav{flex-direction:column}}"""

JS = r"""'use strict';
let language = location.pathname.includes('.en.') ? 'en' : 'zh';
let catalog = null, selected = null, detail = null, capability = null, posting = false;
let uncertain = null, timer = null, generation = 0, refreshing = false;
const $ = id => document.getElementById(id);
const text = (zh,en) => language === 'zh' ? zh : en;
const colors = ['#244f83','#cf6b2e','#238b80'];
const states = {completed:['已完成','Completed'],queued:['待运行','Queued'],running:['运行中','Running'],failed:['失败（保留）','Failed (retained)'],plan_blocked:['规划受阻','Plan blocked'],submit_failed:['准备失败','Preparation failed'],failed_catalog:['结果校验失败','Invalid result']};
const reasons = {infeasible_interval:['曝光上下限冲突','Conflicting exposure bounds'],target_not_reached:['目标计数不足','Count target not reached'],headroom_exceeded:['探测器裕量不足','Detector headroom exceeded']};
const label = (map,key) => map[key] ? map[key][language === 'zh' ? 0 : 1] : key;
function element(tag,value,className) {const e=document.createElement(tag);e.textContent=value;if(className)e.className=className;return e;}
function message(value,error=false){$('message').textContent=value;$('message').className=error?'message error':'message';}
function clearDetail(){detail=null;$('detail').textContent='';$('downloads').replaceChildren();$('legend').replaceChildren();$('plots').hidden=true;$('run').disabled=true;}
function labels(){document.documentElement.lang=language==='zh'?'zh-CN':'en';
  $('title').textContent=text('曝光规划与模拟任务','Exposure plans and simulation tasks');
  $('intro').textContent=text('读取已保存的 CPU 正演均值；选择曝光后显式执行探测器抽样。浏览和切换语言不运行任务。','Saved CPU forward means; explicit detector sampling at the planned exposure. Browsing and language changes do not execute tasks.');
  $('lang').textContent=language==='zh'?'English':'中文';$('refresh').textContent=text('刷新状态','Refresh status');
  $('list-title').textContent=text('规划记录与实时状态','Plans and live child status');$('detail-title').textContent=text('选中任务与保存光谱','Selected task and saved spectrum');
  $('run').textContent=text('显式运行选中任务','Run selected task explicitly');$('wide-title').textContent=text('原生像素谱 · 650–950 nm','Native pixel spectrum · 650–950 nm');
  $('focus-title').textContent=text('811 nm 附近 · 原生像素','Near 811 nm · native pixels');$('runs-title').textContent=text('本次服务的显式请求日志','Explicit request log for this session');
  $('limitation').textContent=text('连线仅帮助查看原生像素，不是连续高分辨率谱形。off 为理想均值消融；保存的 sigma 为固定开发权重，不代表 off 的真实标准差。3σ 工程裕量不是严格饱和概率。','Lines connect native pixels for display, not a continuous high-resolution profile. off is an ideal-mean ablation; saved sigma is fixed development weighting, not the true SD of off. The 3σ engineering margin is not an exact saturation probability.');
  $('footer').textContent=text('M1 假设域模拟；曝光规划不等于反演精度验收。本页未增加新物理过程，激发温度不等同于电子温度。','M1 assumption-domain simulation; exposure planning is not inverse-precision validation. No new physical process; excitation temperature is not electron temperature.');
  $('headings').replaceChildren(...[text('记录 / 工况','Row / point'),text('策略','Policy'),text('曝光区间 / 选择 (s)','Bounds / selected (s)'),text('实时状态','Live status'),text('规划说明','Planning reason'),text('查看','View')].map(v=>element('th',v)));
}
function renderCatalog(){if(!catalog)return;
  $('metrics').replaceChildren(...[['completed',text('已完成','Completed')],['queued',text('待运行','Queued')],['running',text('运行中','Running')],['plan_blocked',text('规划受阻','Plan blocked')]].map(([key,name])=>{const e=element('div',name,'metric');e.append(element('strong',String(catalog.rows.filter(r=>r.status===key).length)));return e;}));
  $('rows').replaceChildren(...catalog.rows.map(row=>{const tr=document.createElement('tr');if(row.job_key===selected)tr.className='selected';const p=row.plan;
    const interval=p?`${p.minimum_exposure_s?.toFixed(3)} – ${p.maximum_exposure_s?.toFixed(3)} / ${p.selected_exposure_s===null?'—':p.selected_exposure_s}`:'—';
    tr.append(element('td',`${row.job_key} / ${row.point_index}`),element('td',row.policy_id,'policy'),element('td',interval));
    const status=element('td','');status.append(element('span',label(states,row.status),`badge ${row.status}`));tr.append(status);
    tr.append(element('td',row.plan_status==='ready'?`${row.policy.minimum_peak_net_expected_counts} ${text('净峰值目标；工程裕量','net-peak target; engineering margin')}`:label(reasons,row.plan_status)));
    const td=element('td',''),button=element('button',text('查看','View'));button.onclick=()=>select(row.job_key);td.append(button);tr.append(td);return tr;
  }));
  $('runs').replaceChildren(...(catalog.runs.length?catalog.runs.map(r=>element('p',`${r.job_key} · ${label(states,r.status)} · ${r.request_key}${r.error?' · '+r.error.message:''}`)):[element('p',text('尚无显式请求；打开页面不会计算。','No explicit requests; opening the page does not compute.'))]));
  $('run').disabled=posting||!!uncertain||!detail||!catalog.rows.find(r=>r.job_key===selected)?.can_run;
}
function draw(id,bounds){const canvas=$(id),ctx=canvas.getContext('2d');ctx.clearRect(0,0,canvas.width,canvas.height);
  const x=detail.wavelength_m, traces=detail.traces, lo=bounds[0],hi=bounds[1];let peak=1;
  for(const t of traces)for(let i=0;i<x.length;i++)if(x[i]>=lo&&x[i]<=hi&&Number.isFinite(t.counts[i]))peak=Math.max(peak,t.counts[i]);
  const left=80,right=canvas.width-24,top=24,bottom=canvas.height-58,ymax=peak*1.1;
  ctx.font='15px system-ui';ctx.lineWidth=1;ctx.strokeStyle='#dfe7ef';ctx.fillStyle='#566b80';
  for(let j=0;j<=4;j++){let y=bottom-j*(bottom-top)/4;ctx.beginPath();ctx.moveTo(left,y);ctx.lineTo(right,y);ctx.stroke();ctx.fillText(Math.round(ymax*j/4).toLocaleString(),5,y+5);}
  for(let j=0;j<=4;j++){const value=lo+(hi-lo)*j/4;ctx.fillText((value*1e9).toFixed(hi-lo<1e-8?2:0),left+j*(right-left)/4-20,bottom+25);}
  ctx.fillText(text('计数 (counts)','Counts'),left,18);ctx.fillText(`${detail.wavelength_medium} · λ (nm)`,(left+right)/2-65,canvas.height-10);
  traces.forEach((trace,k)=>{ctx.strokeStyle=colors[k%colors.length];ctx.lineWidth=k===0?1.7:1.2;ctx.beginPath();let active=false;
    for(let i=0;i<x.length;i++){const v=trace.counts[i];if(x[i]<lo||x[i]>hi||!Number.isFinite(v)){active=false;continue;}const px=left+(x[i]-lo)/(hi-lo)*(right-left),py=bottom-v/ymax*(bottom-top);if(!active)ctx.moveTo(px,py);else ctx.lineTo(px,py);active=true;}ctx.stroke();});
}
function renderDetail(){if(!detail)return;
  const p=detail.plan;const summary=detail.summary;
  $('detail').textContent=`${detail.job_key} · ${label(states,detail.status)}${p?' · '+text('选择曝光','Selected exposure')+': '+(p.selected_exposure_s??'—')+' s':''}${summary?' · '+text('均值峰值','Mean peak')+': '+summary.peak_expected_counts.toFixed(3)+' counts · '+summary.sample_count+' '+text('条观测','observations'):''}${detail.error?' · '+detail.error.message:''}`;
  $('legend').replaceChildren(...detail.traces.map((t,k)=>element('span',`━ draw ${t.draw_index} / ${t.noise_mode} / ${t.status}`,`trace-${k%3}`)));
  $('downloads').replaceChildren(...detail.downloads.map(name=>{const a=element('a',name);a.href=`/download/${detail.job_key}/${name}`;a.download=name.split('/').pop();return a;}));
  $('plots').hidden=!detail.traces.length;if(detail.traces.length){draw('wide',detail.plot_bounds_m);draw('focus',detail.focus_bounds_m);}renderCatalog();
}
async function read(path){const r=await fetch(path,{cache:'no-store'});const body=await r.json();if(!r.ok)throw new Error(body.error||`HTTP ${r.status}`);return body;}
async function select(key){selected=key;const current=++generation;clearDetail();renderCatalog();try{const value=await read(`/api/jobs/${key}`);if(current!==generation)return false;detail=value;renderDetail();return true;}catch(e){if(current===generation){clearDetail();message(String(e),true);}return false;}}
async function refresh(){if(refreshing)return;refreshing=true;if(timer!==null){clearTimeout(timer);timer=null;}
  try{const value=await read('/api/catalog');catalog=value;capability=value.capability;
    if(uncertain&&catalog.runs.some(r=>r.request_key===uncertain))uncertain=null;
    if(!selected&&catalog.rows.length)selected=catalog.rows[0].job_key;
    renderCatalog();if(selected&&!await select(selected))return;
    if(uncertain)message(text('提交结果不确定；仅刷新查询，不会自动重发。停止该服务前查看请求日志。','Submission outcome uncertain; refresh reads only, with no automatic re-POST. Check the request log before stopping the service.'),true);
    else message(text('已读取实时状态；浏览未触发计算。','Live status read; browsing did not execute tasks.'));
    if(catalog.busy||catalog.rows.some(r=>r.status==='running'))timer=setTimeout(refresh,1800);
  }catch(e){catalog=null;capability=null;++generation;clearDetail();$('rows').replaceChildren();$('metrics').replaceChildren();$('runs').replaceChildren();message(String(e),true);}
  finally{refreshing=false;}}
async function run(){const row=catalog?.rows.find(r=>r.job_key===selected);if(posting||uncertain||!row?.can_run)return;
  if(!confirm(text(`确认只运行 ${selected} 一次？将生成新的探测器噪声观测，不做拟合。`,`Run ${selected} once? This generates detector-noise observations, not fits.`)))return;
  posting=true;const key=crypto.randomUUID();const job=selected;renderCatalog();
  try{const r=await fetch('/api/runs',{method:'POST',headers:{'Content-Type':'application/json','X-ArSpec-Exposure':capability},body:JSON.stringify({request_key:key,job_key:job})});const body=await r.json();if(!r.ok)throw new Error(body.error||`HTTP ${r.status}`);}
  catch(e){uncertain=key;message(String(e),true);}finally{posting=false;await refresh();}}
$('lang').onclick=()=>{language=language==='zh'?'en':'zh';labels();renderCatalog();renderDetail();};
$('refresh').onclick=refresh;$('run').onclick=run;labels();refresh();
"""

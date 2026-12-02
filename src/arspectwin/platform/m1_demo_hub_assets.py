"""Repository-native demo shell and saved-count plots, without execution controls."""

# ruff: noqa: E501 -- embedded HTML/CSS/JS
from arspectwin.platform.m1_recovery_results_browser_assets import CSS as BASE_CSS

NAV = """<nav class="demo-nav" aria-label="Demo navigation"><a href="/index.zh.html">总览 / Overview</a><a href="/simulation/index.zh.html">模拟谱 / Saved spectra</a><a href="/exposures/index.zh.html">曝光状态 / Exposure states</a><a href="/recovery/index.zh.html">反演结果 / Recovery results</a><span>只读 / Read-only</span></nav>"""
NAV_CSS = """.demo-nav{display:flex;gap:14px;flex-wrap:wrap;align-items:center;margin-bottom:24px;padding:12px 16px;background:#e8eff7;border:1px solid #d3deeb;border-radius:7px;font-size:13px}.demo-nav a{color:#245b86;text-decoration:none}.demo-nav span{margin-left:auto;color:#566b80}"""
HTML = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ArSpecTwin · Local demo</title><link rel="stylesheet" href="/app.css"><script src="/app.js" defer></script></head>
<body><main><div id="navigation"></div><header><div><p class="eyebrow">ArSpecTwin / M1 / LOCAL DEMO</p><h1 id="title"></h1></div>
<nav><button id="lang" type="button">English</button><button id="refresh" type="button"></button></nav></header>
<p id="intro" class="intro"></p><p id="message" class="message" role="status"></p><div id="metrics" class="metrics"></div>
<section id="overview-panel" class="panel" hidden><h2 id="overview-title"></h2><div id="cards" class="demo-cards"></div><p id="chain" class="note"></p></section>
<section id="simulation-panel" class="panel" hidden><h2 id="simulation-title"></h2><div id="choices" class="choices"></div><p id="selection"></p>
<div id="plots" hidden><div><h3 id="wide-title"></h3><canvas id="wide" width="960" height="360"></canvas></div>
<div><h3 id="focus-title"></h3><canvas id="focus" width="960" height="360"></canvas></div></div><p id="simulation-note" class="note"></p></section>
<section id="exposure-panel" class="panel" hidden><h2 id="exposure-title"></h2><div class="scroll"><table><thead><tr id="exposure-head"></tr></thead><tbody id="rows"></tbody></table></div><p id="exposure-note" class="note"></p></section>
<section class="panel"><h2 id="scope-title"></h2><p id="scope"></p><p id="workflow" class="note"></p></section><footer id="footer"></footer></main></body></html>"""
CSS = (
    BASE_CSS
    + NAV_CSS
    + """.demo-cards{display:grid;grid-template-columns:repeat(3,1fr);gap:16px}.demo-card{padding:18px;border:1px solid #dae2ec;border-radius:7px;background:#f8fafc}.demo-card h3{font-size:18px;margin:0 0 10px}.demo-card a{display:inline-block;margin-top:10px;color:#245b86}.choices{display:flex;gap:10px;flex-wrap:wrap}.choices .selected{background:#eaf3fb;border-color:#3b739c}@media(max-width:850px){.demo-cards{grid-template-columns:1fr}}"""
)
JS = r"""'use strict';
const page=location.pathname.startsWith('/simulation/')?'simulation':location.pathname.startsWith('/exposures/')?'exposures':'overview';
let language=location.pathname.includes('.en.')?'en':'zh', meta=null, spectrum=null, selected=null, generation=0, loading=false;
const $=id=>document.getElementById(id), text=(zh,en)=>language==='zh'?zh:en;
const number=v=>v===null||v===undefined||!Number.isFinite(v)?'—':v.toFixed(6).replace(/\.?0+$/,'');
const names={completed:['已完成','Completed'],queued:['待运行（只读）','Queued (read-only)'],plan_blocked:['无解规划（保留）','Blocked plan (retained)'],failed:['失败（保留）','Failed (retained)'],failed_catalog:['来源检查失败（保留）','Source check failed (retained)'],ready:['可用','Ready']};
const state=v=>names[v]?names[v][language==='zh'?0:1]:v;
function el(tag,value,cls){const e=document.createElement(tag);e.textContent=value;if(cls)e.className=cls;return e;}
function message(value,error=false){$('message').textContent=value;$('message').className=error?'message error':'message';}
function clearSpectrum(){spectrum=null;$('plots').hidden=true;$('selection').textContent='';}
function fail(error){++generation;meta=null;selected=null;clearSpectrum();for(const id of ['navigation','metrics','cards','choices','rows'])$(id).replaceChildren();message(String(error),true);}
function labels(){document.documentElement.lang=language==='zh'?'zh-CN':'en';
  $('title').textContent=page==='simulation'?text('保存模拟谱','Saved simulated spectra'):page==='exposures'?text('曝光任务状态','Exposure task states'):text('M1 本地演示总览','M1 local demo overview');
  $('lang').textContent=language==='zh'?'English':'中文';$('refresh').textContent=text('刷新并核对来源','Refresh and verify sources');
  $('intro').textContent=text('一个本地地址连接模拟谱、曝光状态和反演结果。此演示入口全部只读，不运行任务、拟合或训练。','One local address joins saved spectra, exposure states and recovery results. This demo is read-only: no task execution, fitting or training.');
  for(const [id,zh,en] of [['overview-title','从这里开始','Start here'],['simulation-title','选择保存的理想均值','Select a saved ideal mean'],['wide-title','名义全波段 · 原生计数阶梯','Nominal full band · native count steps'],['focus-title','811 nm 附近 · 原生像素','Near 811 nm · native pixels'],['exposure-title','完整规划与当前子任务状态','All plans and current child-task states'],['scope-title','本入口的范围','Scope of this entry point']])$(id).textContent=text(zh,en);
  $('simulation-note').textContent=text('off 为保存理想均值，不是新CPU正演；阶梯按原生像素边界显示。谱中只含已声明谱线和背景，不代表波段内全部物种。','off is a saved ideal mean, not a new CPU transport. Steps follow native pixel edges. Only declared lines and background are included, not all species within the band.');
  $('exposure-note').textContent=text('原规划清单保留准备时的queued快照；此表读取当前子任务状态。无解、失败和受阻行不删除。此入口没有执行按钮。','The original plan bundle retains its prepared queued snapshot; this table reads current child states. Blocked and failed rows remain visible. This entry has no execution buttons.');
  $('scope').textContent=text('名义仪器下的M1合成模拟闭环。激发温度不是电子温度，视线速度标准差不是平均流速。恢复结果为局部拟合，样本SD不是置信区间。','M1 synthetic loop under a nominal instrument. Excitation temperature is not electron temperature; line-of-sight velocity sigma is not mean flow speed. Recovery is local; sample SD is not a confidence interval.');
  $('workflow').textContent=text('新科学计算仍需显式使用原工作流；本页选择、语言切换、刷新和下载只读取保存结果。','New scientific work requires an explicit original workflow. Selection, language changes, refresh and downloads here only read saved results.');
  $('chain').textContent=text('正演 → 曝光规划 → 三任务 → 原生观测 → 双模型恢复 → 三点结果。此页是导航层，不是又一次研究计算。','Forward → exposure planning → three tasks → native observations → paired recovery → three-point results. This page is navigation, not another research computation.');
  $('footer').textContent=text('只监听127.0.0.1；端口由操作系统分配。关闭浏览器不会停止服务；在启动终端按Ctrl+C退出。','127.0.0.1 only; the OS assigns the port. Closing the browser does not stop the service; press Ctrl+C in the launching terminal.');
  $('exposure-head').replaceChildren(...[text('任务','Task'),text('源点','Point'),text('策略','Policy'),text('当前状态','Current state'),text('曝光 / s','Exposure / s'),text('原因','Reason')].map(v=>el('th',v)));
  $('overview-panel').hidden=page!=='overview';$('simulation-panel').hidden=page!=='simulation';$('exposure-panel').hidden=page!=='exposures';
}
function renderMeta(){if(!meta)return;
  const navigation=el('nav','','demo-nav');for(const [prefix,zh,en] of [['','总览','Overview'],['/simulation','模拟谱','Saved spectra'],['/exposures','曝光状态','Exposure states'],['/recovery','反演结果','Recovery results']]){const a=el('a',text(zh,en));a.href=`${prefix}/index.${language}.html`;navigation.append(a);}navigation.append(el('span',text('只读','Read-only')));$('navigation').replaceChildren(navigation);
  $('metrics').replaceChildren(...[[meta.counts.completed_tasks,text('完成曝光任务','Completed exposure tasks')],[meta.counts.observations,text('保存观测','Saved observations')],[meta.counts.branches,text('模型分支','Model branches')],[meta.counts.retained_plan_blocks,text('保留无解规划','Retained plan blocks')]].map(([v,name])=>{const e=el('div',name,'metric');e.append(el('strong',String(v)));return e;}));
  $('cards').replaceChildren(...[['simulation','查看模拟谱','Inspect saved spectra','三个源点的保存理想计数与原生像素局部图。','Saved ideal counts and native-pixel detail for three source points.'],['exposures','查看曝光状态','Inspect exposure states','全部规划记录与当前任务状态，包括无解行。','All planning records and current task states, including blocked rows.'],['recovery','查看反演结果','Inspect recovery results','双模型拟合、SI参数、残差、起点和12类下载。','Paired fits, SI parameters, residuals, starts and12 original downloads.']].map(([prefix,zh,en,zhNote,enNote])=>{const e=el('div','','demo-card'),a=el('a',text('打开页面 →','Open page →'));a.href=`/${prefix}/index.${language}.html`;e.append(el('h3',text(zh,en)),el('p',text(zhNote,enNote)),a);return e;}));
  $('choices').replaceChildren(...meta.ideal_observations.map(o=>{const b=el('button',`${o.job_key} / ${o.observation_key} · ${state(o.status)}`,o.observation_key===selected?'selected':'');b.onclick=()=>select(o.observation_key);return b;}));
  $('rows').replaceChildren(...meta.exposure_rows.map(r=>{const tr=el('tr','');for(const v of [r.job_key,String(r.point_index),r.policy_id,state(r.status),number(r.plan?.selected_exposure_s),r.error?.message||'—'])tr.append(el('td',v));return tr;}));
}
function draw(id,bounds){const canvas=$(id),ctx=canvas.getContext('2d'),x=spectrum.wavelength_m,edges=spectrum.pixel_edges_m,y=spectrum.observed_counts;
  ctx.clearRect(0,0,canvas.width,canvas.height);const lo=bounds[0],hi=bounds[1];let max=1;for(let i=0;i<x.length;i++)if(x[i]>=lo&&x[i]<hi&&Number.isFinite(y[i]))max=Math.max(max,y[i]);max*=1.1;
  const left=82,right=canvas.width-24,top=30,bottom=canvas.height-54,px=v=>left+(v-lo)/(hi-lo)*(right-left),py=v=>bottom-v/max*(bottom-top);
  ctx.font='15px system-ui';ctx.fillStyle='#566b80';ctx.strokeStyle='#dfe7ef';ctx.lineWidth=1;
  for(let j=0;j<=4;j++){const v=max*j/4;ctx.beginPath();ctx.moveTo(left,py(v));ctx.lineTo(right,py(v));ctx.stroke();ctx.fillText(Math.round(v).toLocaleString(),5,py(v)+5);const wavelength=lo+(hi-lo)*j/4;ctx.fillText((wavelength*1e9).toFixed(hi-lo<1e-8?2:0),px(wavelength)-20,bottom+25);}
  ctx.fillText(text('保存理想计数','Saved ideal counts'),left,18);ctx.fillText(`${spectrum.wavelength_medium} · λ / nm`,(left+right)/2-65,canvas.height-8);
  ctx.strokeStyle='#244f83';ctx.lineWidth=1.3;ctx.beginPath();let active=false;
  for(let i=0;i<x.length;i++){if(x[i]<lo||x[i]>=hi||!Number.isFinite(y[i])){active=false;continue;}const a=Math.max(lo,edges[i]),b=Math.min(hi,edges[i+1]);if(active)ctx.lineTo(px(a),py(y[i]));else ctx.moveTo(px(a),py(y[i]));ctx.lineTo(px(b),py(y[i]));active=true;}ctx.stroke();
}
function renderSpectrum(){if(!spectrum)return;const o=spectrum.observation;$('selection').textContent=`${o.job_key} / ${o.observation_key} · off · ${o.exposure_s??'—'} s · ${spectrum.wavelength_m.length} ${text('原生像素','native pixels')} · ${state(o.status)}`;
  $('plots').hidden=false;draw('wide',[spectrum.pixel_edges_m[0],spectrum.pixel_edges_m.at(-1)]);draw('focus',spectrum.focus_wavelength_bounds_m);}
async function read(path){const response=await fetch(path,{cache:'no-store'}),body=await response.json();if(!response.ok)throw new Error(body.error||`HTTP ${response.status}`);return body;}
async function select(key){selected=key;const current=++generation;clearSpectrum();renderMeta();try{const value=await read(`/api/simulation/${key}`);if(current!==generation)return false;spectrum=value;renderSpectrum();return true;}catch(e){if(current===generation)fail(e);return false;}}
async function refresh(){if(loading)return;loading=true;try{meta=await read('/api/overview');renderMeta();if(page==='simulation'&&meta.ideal_observations.length){if(!selected)selected=meta.ideal_observations[0].observation_key;if(!await select(selected))return;}message(text('来源已核对；本入口新增科学调用为0。','Sources verified; new scientific calls by this entry:0.'));}catch(e){fail(e);}finally{loading=false;}}
$('lang').onclick=()=>{language=language==='zh'?'en':'zh';labels();renderMeta();renderSpectrum();if(meta)message(text('来源已核对；本入口新增科学调用为0。','Sources verified; new scientific calls by this entry:0.'));};$('refresh').onclick=refresh;
labels();message(text('正在读取并核对保存来源…','Reading and verifying saved sources…'));refresh();
"""

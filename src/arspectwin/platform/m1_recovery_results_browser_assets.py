"""Bilingual saved-recovery UI; native counts/residuals only, no execution controls."""
# ruff: noqa: E501 -- embedded repository-native HTML/CSS/JS assets

HTML = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ArSpecTwin · Recovery results</title><link rel="stylesheet" href="/app.css">
<script src="/app.js" defer></script></head><body><main>
<header><div><p class="eyebrow">ArSpecTwin / M1 / SAVED RESULTS</p><h1 id="title"></h1></div>
<nav><button id="lang" type="button">English</button><button id="refresh" type="button"></button></nav></header>
<p id="intro" class="intro"></p><p id="message" class="message" role="status"></p>
<div id="metrics" class="metrics"></div>
<section class="panel"><h2 id="observations-title"></h2><div class="scroll"><table>
<thead><tr id="observation-head"></tr></thead><tbody id="observations"></tbody></table></div></section>
<section class="panel"><h2 id="detail-title"></h2><p id="detail"></p><div id="legend" class="legend"></div>
<div id="plots" hidden><div><h3 id="wide-title"></h3><canvas id="wide" width="960" height="360"></canvas></div>
<div><h3 id="focus-title"></h3><canvas id="focus" width="960" height="360"></canvas></div>
<div class="residual-panel"><h3 id="residual-title"></h3><canvas id="residual" width="1440" height="340"></canvas></div></div>
<p id="interpretation" class="note"></p><h3 id="parameters-title"></h3><div class="scroll"><table>
<thead><tr id="parameter-head"></tr></thead><tbody id="parameters"></tbody></table></div>
<h3 id="branches-title"></h3><div id="branches" class="branch-cards"></div>
<details><summary id="attempts-title"></summary><div class="scroll"><table><thead><tr id="attempt-head"></tr></thead><tbody id="attempts"></tbody></table></div></details></section>
<section class="panel"><h2 id="groups-title"></h2><p id="group-note" class="note"></p><div class="scroll"><table>
<thead><tr id="group-head"></tr></thead><tbody id="groups"></tbody></table></div></section>
<section class="panel"><h2 id="plans-title"></h2><div class="scroll"><table><thead><tr id="plan-head"></tr></thead><tbody id="plans"></tbody></table></div></section>
<section class="panel"><h2 id="downloads-title"></h2><div id="downloads" class="downloads"></div><p id="download-note" class="note"></p></section>
<footer id="footer"></footer></main></body></html>"""

CSS = """*{box-sizing:border-box}body{margin:0;background:#f3f6fa;color:#172b43;font:15px/1.6 system-ui,'Microsoft YaHei',sans-serif}
main{max-width:1440px;margin:28px auto;padding:0 28px}header{display:flex;align-items:center;justify-content:space-between;gap:18px}h1{font-size:30px;margin:0}h2{font-size:20px;margin:0 0 14px}h3{font-size:15px;margin:18px 0 10px}p{margin:10px 0}.eyebrow{letter-spacing:2px;font-size:12px;color:#47647e;margin:0}nav{display:flex;gap:10px}
button,a{font:inherit}button{border:1px solid #b9c9db;border-radius:6px;background:white;color:#153b5c;padding:6px 14px;cursor:pointer}button:hover{background:#e8f1fa}.panel{background:white;border:1px solid #dae2ec;border-radius:9px;padding:22px;margin:18px 0}.intro,.note,footer{color:#566b80}.note{font-size:13px}.message{padding:10px 14px;background:#e9f0f7;border-left:3px solid #3b739c;min-height:42px}.message.error{background:#fff0ef;border-color:#b9473c;color:#9d2923}
.metrics{display:flex;gap:12px;flex-wrap:wrap}.metric{background:white;border:1px solid #dae2ec;border-radius:7px;padding:12px 20px;flex:1;min-width:145px}.metric strong{display:block;font-size:24px}.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:13px}th,td{padding:9px 12px;text-align:left;border-bottom:1px solid #e6ebf2;vertical-align:middle}th{background:#f5f8fc;white-space:nowrap}tr.selected{background:#eaf3fb}.mono{font-family:ui-monospace,monospace;font-size:12px}.badge{display:inline-block;padding:2px 8px;border-radius:4px;background:#edf0f4}.converged,.ready,.completed,.within_tolerance{color:#1d674d;background:#e6f4ec}.source_blocked,.plan_blocked,.failed,.slot_failed,.boundary_limited,.forward_budget_exhausted{color:#a6372b;background:#fcecea}
#plots{display:grid;grid-template-columns:1fr 1fr;gap:20px}#plots[hidden]{display:none}.residual-panel{grid-column:1/-1}canvas{width:100%;height:auto;background:white;border:1px solid #e3e9f0;border-radius:5px}.legend{display:flex;gap:20px;flex-wrap:wrap;font-size:13px}.observed{color:#26313d}.wavelength{color:#244f83}.velocity{color:#cf6b2e}.branch-cards{display:grid;grid-template-columns:1fr 1fr;gap:16px}.branch-card{padding:12px 16px;border:1px solid #dae2ec;border-radius:6px;font-size:13px}.downloads{display:flex;gap:10px;flex-wrap:wrap}.downloads a{border:1px solid #ccd9e7;padding:4px 10px;border-radius:5px;color:#245b86;text-decoration:none;font-size:13px}summary{cursor:pointer;color:#245b86;padding:12px 0}footer{font-size:12px;padding:8px 0 30px}details{margin-top:12px}
@media(max-width:850px){main{padding:0 14px}header{align-items:flex-start}nav{flex-direction:column}h1{font-size:23px}.panel{padding:16px}#plots,.branch-cards{grid-template-columns:1fr}}"""

JS = r"""'use strict';
let language=location.pathname.includes('.en.')?'en':'zh';
let catalog=null, detail=null, selected=null, generation=0, refreshing=false;
const $=id=>document.getElementById(id), text=(zh,en)=>language==='zh'?zh:en;
const states={converged:['内点收敛','Interior converged'],ready:['可用','Ready'],completed:['已完成','Completed'],plan_blocked:['无解规划（保留）','Blocked plan (retained)'],source_blocked:['观测受阻（保留）','Source blocked (retained)'],boundary_limited:['触边解','Boundary limited'],forward_budget_exhausted:['前向预算耗尽','Forward budget exhausted'],slot_failed:['分支失败（保留）','Branch failed (retained)'],within_tolerance:['CPU 对照通过','CPU within tolerance'],not_independently_checked:['未独立 CPU 核对','Not independently CPU-checked']};
const law=mode=>mode==='constant_velocity'?text('恒定速度宽度','Constant velocity width'):text('恒定波长宽度','Constant wavelength width');
const label=key=>states[key]?states[key][language==='zh'?0:1]:key;
const number=value=>value===null||value===undefined||!Number.isFinite(value)?'—':Math.abs(value)>=1e7||(Math.abs(value)>0&&Math.abs(value)<1e-3)?value.toExponential(6):value.toFixed(6).replace(/\.?0+$/,'');
const names={excitation_temperature_K:['激发温度','Excitation temperature'],total_upper_column_density_m2:['上能级柱密度','Upper-level column density'],intrinsic_gaussian_sigma_m:['波长标准差','Wavelength sigma'],velocity_sigma_m_s:['视线速度标准差','Velocity sigma'],source_background_amplitude_W_m2_sr_m:['源背景幅度','Source background amplitude'],response_tilt_fraction:['响应倾斜','Response tilt'],background_slope_fraction:['背景斜率','Background slope']};
names.line_of_sight_velocity_sigma_m_s=names.velocity_sigma_m_s;
const parameter=name=>names[name]?names[name][language==='zh'?0:1]:name;
function element(tag,value,className){const e=document.createElement(tag);e.textContent=value;if(className)e.className=className;return e;}
function heads(id,values){$(id).replaceChildren(...values.map(v=>element('th',v)));}
function message(value,error=false){$('message').textContent=value;$('message').className=error?'message error':'message';}
function clearDetail(){detail=null;$('detail').textContent='';$('legend').replaceChildren();$('plots').hidden=true;for(const id of ['parameters','branches','attempts'])$(id).replaceChildren();}
function fail(error){catalog=null;selected=null;++generation;clearDetail();for(const id of ['observations','groups','plans','downloads','metrics'])$(id).replaceChildren();message(String(error),true);}
function labels(){document.documentElement.lang=language==='zh'?'zh-CN':'en';
  $('title').textContent=text('三点光谱反演结果','Three-point spectral recovery results');
  $('intro').textContent=text('只读已保存观测与拟合。选择、刷新、语言切换和下载均不生成新光谱，不运行反演。','Read-only saved observations and fits. Selection, refresh, language changes and downloads do not generate spectra or run recovery.');
  $('lang').textContent=language==='zh'?'English':'中文';$('refresh').textContent=text('刷新并核对来源','Refresh and verify sources');
  for(const [id,zh,en] of [['observations-title','保存观测 · 理想与含噪分列','Saved observations · ideal and noisy rows'],['detail-title','选中观测与双模型拟合','Selected observation and paired fits'],['wide-title','原生计数 · 拟合波段','Native counts · fit band'],['focus-title','811 nm 附近 · 原生像素阶梯','Near 811 nm · native pixel steps'],['residual-title','保存加权残差 · 不重算拟合','Saved weighted residuals · no refitting'],['parameters-title','恢复参数 · SI 单位','Recovered parameters · SI units'],['branches-title','分支状态与 CPU 核对范围','Branch statuses and CPU-check scope'],['attempts-title','展开全部起点记录','Expand all start records'],['groups-title','保存的描述性汇总','Saved descriptive summaries'],['plans-title','完整规划记录与保留的无解行','All planning records and retained blocks'],['downloads-title','已校验结果下载','Verified saved-result downloads']])$(id).textContent=text(zh,en);
  $('interpretation').textContent=text('计数阶梯是原生像素显示，不是连续本征谱。off 为理想均值，保存 sigma 是固定开发权重，不是 off 的实际标准差。误差评分在拟合后进行；激发温度不是电子温度。','Count steps display native pixels, not intrinsic continuous spectra. off is an ideal mean; saved sigma is fixed development weighting, not the actual SD of off. Error scoring is post-fit; excitation temperature is not electron temperature.');
  $('group-note').textContent=text('理想行与含噪组分开；每个含噪组只有两次抽样。样本 SD 不是置信区间，也不能证明无偏或总体精度。','Ideal and noisy groups are separate; each noisy group has two draws. Sample SD is not a confidence interval or proof of unbiasedness or population precision.');
  $('download-note').textContent=text('NPZ 是合并诊断归档，包含保存预测；不是六字段观测输入包。CPU 通过数是历史保存记录，不是本页新增计算。','NPZ is a merged diagnostic archive containing saved predictions, not a six-field observation-input packet. CPU passes are historical saved records, not new calculations by this page.');
  $('footer').textContent=text('固定名义仪器下的 M1 合成结果；局部拟合、无置信区间，不代表实验准确度。只提供本地同源读取，无执行按钮。','M1 synthetic results under a fixed nominal instrument; local fits, no confidence intervals or experimental-accuracy claim. Local same-origin reads only; no execution controls.');
  heads('observation-head',[text('观测 / 任务','Observation / task'),text('模式 / draw','Mode / draw'),'t / s',text('观测状态','Source status'),text('两模型状态','Paired statuses'),text('查看','View')]);
  heads('parameter-head',[text('模型','Law'),text('参数','Parameter'),text('估计值 (SI)','Estimate (SI)'),text('单位','Unit')]);
  heads('attempt-head',[text('模型','Law'),text('起点分数','Start fraction'),text('状态','Status'),'χ²',text('前向调用','Forward calls')]);
  heads('group-head',[text('任务','Task'),text('模式','Mode'),text('观测数 / 有限恢复数','Rows / finite fits'),text('速度均值 (m/s)','Velocity mean (m/s)'),text('样本 SD (m/s)','Sample SD (m/s)')]);
  heads('plan-head',[text('规划行','Plan row'),text('源点','Source point'),text('策略','Policy'),text('保存状态','Saved status'),text('原因','Reason')]);
}
function renderCatalog(){if(!catalog)return;
  $('metrics').replaceChildren(...[[catalog.observations.length,text('保存观测','Saved observations')],[Object.values(catalog.branch_status_counts).reduce((a,b)=>a+b,0),text('模型分支','Model branches')],[catalog.CPU_passing_records,text('已核对 CPU 终点','Saved CPU passes')],[catalog.plans.filter(p=>p.status==='plan_blocked').length,text('保留无解规划','Retained plan blocks')]].map(([v,name])=>{const e=element('div',name,'metric');e.append(element('strong',String(v)));return e;}));
  $('observations').replaceChildren(...catalog.observations.map(o=>{const tr=element('tr','',o.observation_key===selected?'selected':'');
    tr.append(element('td',`${o.observation_key} / ${o.job_key}`,'mono'),element('td',`${o.noise_mode} / ${o.draw_index}`),element('td',number(o.exposure_s)),element('td',label(o.status)));
    tr.append(element('td',o.branch_statuses.map(s=>`${law(s.mode)}: ${label(s.status)}`).join(' · ')));
    const td=element('td',''),button=element('button',text('查看','View'));button.onclick=()=>select(o.observation_key);td.append(button);tr.append(td);return tr;}));
  $('groups').replaceChildren(...catalog.summary.groups.map(g=>{const v=g.constant_velocity,tr=element('tr','');
    for(const value of [g.job_key,g.noise_mode,`${g.declared_observations} / ${v.finite_estimates}`,number(v.velocity_mean_m_s),number(v.velocity_sample_sd_m_s)])tr.append(element('td',value));return tr;}));
  $('plans').replaceChildren(...catalog.plans.map(p=>{const tr=element('tr','');for(const value of [p.job_key,String(p.point_index),p.policy_id,label(p.status),p.error?.message||'—'])tr.append(element('td',value));return tr;}));
  $('downloads').replaceChildren(...catalog.downloads.map(name=>{const a=element('a',name);a.href=`/download/${name}`;a.download=name;return a;}));
}
function draw(id,bounds,residual=false){const canvas=$(id),ctx=canvas.getContext('2d');ctx.clearRect(0,0,canvas.width,canvas.height);
  const x=detail.wavelength_m,edges=detail.pixel_edges_m,lo=bounds[0],hi=bounds[1];
  const traces=residual?detail.branches.map(b=>({values:b.weighted_residuals,color:b.mode==='constant_velocity'?'#cf6b2e':'#244f83'})):[{values:detail.observed_counts,color:'#26313d'},...detail.branches.map(b=>({values:b.fitted_counts,color:b.mode==='constant_velocity'?'#cf6b2e':'#244f83'}))];
  let low=0,high=1;for(const t of traces)for(let i=0;i<x.length;i++)if(x[i]>=lo&&x[i]<hi&&Number.isFinite(t.values[i])){low=Math.min(low,t.values[i]);high=Math.max(high,t.values[i]);}
  const span=high-low;if(residual){low-=span*.08;high+=span*.08;}else high*=1.1;
  const left=82,right=canvas.width-24,top=30,bottom=canvas.height-54;
  const px=v=>left+(v-lo)/(hi-lo)*(right-left),py=v=>bottom-(v-low)/(high-low)*(bottom-top);
  ctx.font='15px system-ui';ctx.lineWidth=1;ctx.strokeStyle='#dfe7ef';ctx.fillStyle='#566b80';
  for(let j=0;j<=4;j++){const v=low+(high-low)*j/4,y=py(v);ctx.beginPath();ctx.moveTo(left,y);ctx.lineTo(right,y);ctx.stroke();ctx.fillText(residual?v.toFixed(1):Math.round(v).toLocaleString(),5,y+5);}
  for(let j=0;j<=4;j++){const v=lo+(hi-lo)*j/4;ctx.fillText((v*1e9).toFixed(hi-lo<1e-8?2:0),px(v)-20,bottom+25);}
  ctx.fillText(residual?text('加权残差','Weighted residual'):text('原生计数','Native counts'),left,18);
  ctx.fillText(`${detail.wavelength_medium} · λ / nm`,(left+right)/2-65,canvas.height-8);
  if(residual){ctx.strokeStyle='#808991';ctx.beginPath();ctx.moveTo(left,py(0));ctx.lineTo(right,py(0));ctx.stroke();}
  traces.forEach(t=>{ctx.strokeStyle=t.color;ctx.lineWidth=1.15;ctx.beginPath();let active=false;
    for(let i=0;i<x.length;i++){const v=t.values[i];if(x[i]<lo||x[i]>=hi||!Number.isFinite(v)||(residual&&!detail.usable_mask[i])){active=false;continue;}
      if(residual){if(active)ctx.lineTo(px(x[i]),py(v));else ctx.moveTo(px(x[i]),py(v));}
      else{const a=Math.max(lo,edges[i]),b=Math.min(hi,edges[i+1]);if(active)ctx.lineTo(px(a),py(v));else ctx.moveTo(px(a),py(v));ctx.lineTo(px(b),py(v));}active=true;}ctx.stroke();});
}
function renderDetail(){if(!detail)return;const o=detail.observation;
  $('detail').textContent=`${o.observation_key} / ${o.job_key} · draw ${o.draw_index} · ${o.noise_mode} · ${o.exposure_s} s · ${detail.usable_pixels} ${text('有效像素','usable pixels')} · Δχ² ${number(detail.paired_cost.wavelength_minus_velocity_chi_square)}`;
  $('legend').replaceChildren(element('span',text('━ 保存观测','━ Saved observation'),'observed'),element('span',text('━ 恒定波长宽度','━ Constant wavelength width'),'wavelength'),element('span',text('━ 恒定速度宽度','━ Constant velocity width'),'velocity'));
  $('plots').hidden=false;draw('wide',detail.fit_wavelength_bounds_m);draw('focus',detail.focus_wavelength_bounds_m);draw('residual',detail.fit_wavelength_bounds_m,true);
  const rows=[],attempts=[];
  for(const b of detail.branches){b.parameter_names.forEach((name,j)=>{const tr=element('tr','');for(const value of [law(b.mode),parameter(name),number(b.parameters_SI?.[j]),b.parameter_units_SI[j]])tr.append(element('td',value));rows.push(tr);});
    for(const a of b.attempts){const tr=element('tr','');for(const value of [law(b.mode),number(a.initial_support_fraction),label(a.status),number(a.chi_square),String(a.forward_calls??'—')])tr.append(element('td',value));attempts.push(tr);}}
  $('parameters').replaceChildren(...rows);$('attempts').replaceChildren(...attempts);
  $('branches').replaceChildren(...detail.branches.map(b=>{const e=element('div','', 'branch-card');e.append(element('strong',law(b.mode)),element('p',`${label(b.status)} · χ² ${number(b.chi_square)} · ${label(b.endpoint_CPU_status)}`));
    if(b.endpoint_CPU_relative_l2!==undefined)e.append(element('p',`CPU L2 ${number(b.endpoint_CPU_relative_l2)} · max ${number(b.endpoint_CPU_active_max_relative)}`));
    if(b.synthetic_score)e.append(element('p',`${text('事后激发温度误差','Post-fit excitation-temperature error')}: ${number(b.synthetic_score.common_absolute_errors_SI[0])} K · ${text('800 nm 等效宽度误差','Equivalent width error at 800 nm')}: ${number(b.synthetic_score.common_absolute_errors_SI[2])} m`));
    if(b.error)e.append(element('p',JSON.stringify(b.error)));return e;}));
}
async function read(path){const r=await fetch(path,{cache:'no-store'});const body=await r.json();if(!r.ok)throw new Error(body.error||`HTTP ${r.status}`);return body;}
async function select(key){selected=key;const current=++generation;clearDetail();renderCatalog();try{const value=await read(`/api/observations/${key}`);if(current!==generation)return false;detail=value;renderDetail();return true;}catch(e){if(current===generation)fail(e);return false;}}
async function refresh(){if(refreshing)return;refreshing=true;try{const value=await read('/api/catalog');catalog=value;if(!selected&&value.observations.length)selected=value.observations[0].observation_key;renderCatalog();if(selected&&!await select(selected))return;message(text('来源与结果已核对；本页科学调用为 0。','Sources and saved results verified; scientific calls by this page: 0.'));}catch(e){fail(e);}finally{refreshing=false;}}
$('lang').onclick=()=>{language=language==='zh'?'en':'zh';labels();renderCatalog();renderDetail();};$('refresh').onclick=refresh;
labels();refresh();
"""

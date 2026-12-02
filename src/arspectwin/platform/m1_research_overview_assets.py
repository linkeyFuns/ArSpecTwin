"""Bilingual research overview: text-safe DOM, same-origin GETs, no polling."""

# ruff: noqa: E501 -- Embedded bilingual JS/CSS sentences stay readable as literals.

from __future__ import annotations


def html(language: str) -> str:
    return f"""<!doctype html>
<html lang="{language}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ArSpecTwin · Research overview</title><link rel="stylesheet" href="/app.css">
<script src="/app.js" defer></script></head><body>
<header><div><span class="eyebrow">ArSpecTwin / M1</span><h1 id="title"></h1>
<p id="subtitle"></p></div><div class="actions"><button id="lang" type="button"></button>
<button id="refresh" type="button"></button></div></header>
<main><p id="message" role="status" aria-live="polite"></p>
<section id="metrics" class="metrics" aria-label="Overview"></section>
<p id="scope" class="scope"></p><div class="workspace">
<aside><h2 id="navigation-title"></h2><nav id="navigation" aria-label="Studies"></nav>
<p id="lineage" class="muted"></p></aside><article id="study"></article></div>
<footer id="snapshot"></footer></main></body></html>"""


CSS = """
:root{font-family:'Microsoft YaHei','Segoe UI',sans-serif;color:#213549;background:#f3f5f7;
font-synthesis:none;line-height:1.6}*{box-sizing:border-box}body{margin:0}header{display:flex;
justify-content:space-between;gap:24px;padding:28px max(24px,calc((100vw - 1440px)/2));
background:#16334d;color:#fff;border-bottom:4px solid #b6ced9}h1{font-size:27px;margin:3px 0}
header p{margin:0;color:#d1e0e9}.eyebrow{font-size:12px;letter-spacing:2px}.actions{display:flex;
align-items:center;gap:10px}button,.download{font:inherit;border:1px solid #b3c4d1;background:#fff;
color:#174d70;border-radius:5px;padding:7px 13px;cursor:pointer}button:disabled{opacity:.5;
cursor:wait}button:focus-visible,a:focus-visible,summary:focus-visible{outline:3px solid #cb7434;
outline-offset:3px}main{max-width:1440px;margin:auto;padding:18px 24px}#message{margin:0 0 14px;
font-size:14px;color:#355d4a}#message.error{color:#9f302d}.metrics{display:grid;
grid-template-columns:repeat(4,1fr);gap:12px}.metric{background:white;border:1px solid #d8e1e8;
border-radius:6px;padding:12px 18px}.metric strong{font-size:25px;display:block}.metric span{
font-size:13px;color:#5b6e7b}.scope{border-left:3px solid #a17640;background:#fff9ee;padding:12px 16px;
font-size:14px}.workspace{display:grid;grid-template-columns:235px minmax(0,1fr);gap:24px}
aside h2{font-size:16px}nav{display:grid;gap:8px}nav button{text-align:left;padding:12px;
color:#254358}nav button.active{background:#163b59;color:white;border-color:#163b59}nav small{
display:block;opacity:.78}.muted{color:#627787;font-size:13px}article{background:white;
border:1px solid #d8e1e8;border-radius:6px;padding:24px;min-width:0}article:empty{display:none}
h2{margin:0 0 10px;font-size:22px}h3{font-size:17px;margin:25px 0 10px}.tag{display:inline-block;
font-size:12px;border:1px solid #cbdce5;color:#2d6479;border-radius:3px;padding:2px 7px;margin:0 6px 6px 0}
.note{font-size:14px;border-left:3px solid #67899f;padding:10px 14px;background:#f4f8fb}
.scroll{overflow-x:auto}table{border-collapse:collapse;font-size:13px;width:100%}th,td{
text-align:left;border-bottom:1px solid #dae3e9;padding:8px;vertical-align:top}th{background:#f0f5f8;
font-weight:600;white-space:normal;min-width:85px}td{max-width:230px;overflow-wrap:anywhere}
figure{margin:18px 0;border:1px solid #dfe7ec;padding:12px;background:white}figure img{
display:block;width:100%;height:auto}figcaption{font-size:13px;color:#536c7d;margin-top:8px;
display:flex;justify-content:space-between;gap:12px}.links{display:flex;flex-wrap:wrap;gap:8px}
a{color:#205d85;text-decoration:underline;text-underline-offset:3px}.download{font-size:13px;
text-decoration:none;display:inline-block}details{margin-top:16px}summary{cursor:pointer;
color:#205d85}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:14px/1.7 Consolas,
'Microsoft YaHei',monospace;background:#f6f8fa;padding:16px;max-height:620px;overflow:auto}
footer{font-size:12px;color:#607687;margin-top:20px;overflow-wrap:anywhere}
@media(max-width:850px){header{flex-direction:column;padding:20px}.workspace{grid-template-columns:1fr}
nav{grid-template-columns:repeat(2,1fr)}article{padding:16px}.metrics{grid-template-columns:repeat(2,1fr)}
main{padding:16px}h1{font-size:24px}.actions{flex-wrap:wrap}}
"""

# No innerHTML, mutation endpoints, timers, automatic retries or scientific imports.
JS = r"""
'use strict';
const $=id=>document.getElementById(id);
let lang=location.pathname==='/index.en.html'?'en':'zh', catalog=null, selected=null, epoch=0;
const words={
zh:{title:'研究成果只读总览',subtitle:'第 138–142 步 · 封存结果、方法诊断与约束对照',
refresh:'手动核对并刷新',loading:'正在核对封存来源与文件；没有启动科学计算。',
ready:'来源核对通过；展示与下载均来自原始字节快照。',failed:'核对或交付失败，旧结果与链接已清空。请修复来源后手动刷新。',
nav:'研究步骤',reports:'研究报告',figures:'图组（PNG + SVG）',files:'原始文件',science:'本总览科学调用',
scope:'这些成果共享同一套合成观测与受控模型，不是五套独立实验。T 是激发温度，不等同于电子温度；SD、RMSE、谱代价及中心差均不能直接当作实验精度、置信区间或模型概率。',
lineage:'主线：含噪稳健性 → 局部参数耦合 → 有限约束 → 中心偏错 → 精度放宽。此入口仅展示；旧模拟/任务平台保留。',
saved:'保存的研究状态',creation:'封存时状态（不是实时审阅状态）',newfits:'该研究当时新增拟合',
source:'报告来源绑定',inventory:'报告文件数',table:'保存标量摘要',counters:'历史计算次数 / 原预算上限',
plots:'保存图表',downloads:'原始文件下载',report:'在页面读取原始中文报告',reportEn:'在页面读取原始英文报告',
text:'原始 Markdown 正文（不执行其中的 HTML）',loadingText:'读取中…',raw:'原始文件：',
snapshot:'快照身份',verified:'最近核对（UTC）',unique:'去重来源文件',
policy:'仅启动与手动刷新重新核对磁盘来源；图表和下载提供最近成功核对的原字节快照，不是后台实时监控。封存清单的 pending_visual_review 是创建时记录，后续审阅另有凭据，未改写清单。'},
en:{title:'Read-only research overview',subtitle:'Steps 138–142 · Sealed results, diagnostics and constraint comparisons',
refresh:'Verify and refresh',loading:'Checking sealed sources and files; no scientific computation started.',
ready:'Sources verified; display and downloads use original-byte snapshots.',failed:'Verification or delivery failed; stale results and links cleared. Repair sources, then refresh manually.',
nav:'Research steps',reports:'Research reports',figures:'Figure sets (PNG + SVG)',files:'Original files',science:'Overview scientific calls',
scope:'These studies share synthetic observations and controlled models, not five independent experiments. T denotes excitation temperature, not electron temperature. SD, RMSE, spectral costs and center contrasts are not experimental precision, confidence intervals or model probabilities.',
lineage:'Sequence: noisy robustness → local coupling → finite constraints → biased centers → relaxed precision. Display only; the existing simulation/task platform remains separate.',
saved:'Saved study status',creation:'Status at sealing (not live review status)',newfits:'New fits in that historical study',
source:'Report source bindings',inventory:'Report file count',table:'Saved scalar summary',counters:'Historical calls / original budget ceilings',
plots:'Saved figures',downloads:'Original file downloads',report:'Read original Chinese report here',reportEn:'Read original English report here',
text:'Original Markdown text (embedded HTML is not executed)',loadingText:'Loading…',raw:'Original: ',
snapshot:'Snapshot identity',verified:'Last verification (UTC)',unique:'Deduplicated source files',
policy:'Disk sources are rechecked only at startup and manual refresh. Figures/downloads use the latest verified original-byte snapshot, not background live monitoring. pending_visual_review records the sealing stage; later visual review has separate receipts, not a rewritten manifest.'}
};
const descriptions={
robustness:{zh:['含噪恢复稳健性','六个源点 × 八次重复，两种线宽模型。保留失败与边界；速度线宽单位 m/s，恒波长线宽单位 m，不混为同一个参数。'],en:['Noisy recovery robustness','Six source points × eight draws, two width models. Limits/failures retained; velocity widths use m/s, constant-wavelength widths use m, not interchangeable parameters.']},
diagnostics:{zh:['源点局部可辨识性','源点上的局部雅可比与联合补偿方向；支持坐标秩/条件数依赖缩放。投影能量不是温度误差条或真实约束收益。'],en:['Local source-point identifiability','Source-local Jacobians and joint compensation directions. Support-coordinate rank/conditioning depend on scaling. Projected energy is neither temperature error bars nor measured constraint benefit.']},
constraint:{zh:['有限精度响应约束','同一保存观测，r=0.04、标准差 0.01 是声明的合成 oracle，不是实测标定。r 仍参加拟合；三种代价分列。'],en:['Finite-precision response constraint','Same saved observations; r=0.04, SD 0.01 is declared synthetic oracle information, not measured calibration. r remains fitted; three objective components stay separate.']},
center:{zh:['响应约束中心偏移','中心 0.02 / 0.06、标准差同为 0.01；复用无约束与 0.04。边界解除或相近谱代价不证明温度准确性。'],en:['Response-constraint center offsets','Centers 0.02 / 0.06, both SD 0.01; unconstrained and 0.04 cases reused. Released bounds or similar spectral costs do not establish temperature accuracy.']},
precision:{zh:['偏错响应约束精度消融','固定两偏移中心，标准差 0.01 → 0.03。同精度中心均差缩小 37.56% 不代表精度提高 37.56%；两组平均绝对温度误差反而增加，未更改默认精度。'],en:['Biased-response precision ablation','Fixed biased centers, SD 0.01 → 0.03. A 37.56% smaller same-precision mean center contrast is not a 37.56% accuracy gain; mean absolute T errors increase in both arms. Defaults are unchanged.']}
};
const labels={zh:{scenario:'情景',center:'约束中心 / 1',standard_deviation:'约束标准差 / 1',reused:'旧保存复用',declared_fits:'拟合数',finite_fits:'有限估计数',mean_absolute_T_error_K:'平均绝对 T 误差 / K',mean_signed_T_error_K:'平均有符号 T 误差 / K',status_counts:'状态计数',point_index:'源点序号',status:'状态',numerical_rank:'数值秩',condition_number:'支持坐标条件数',mode:'线宽模型',source_temperature_K:'源激发温度 / K',source_velocity_sigma_m_s:'源速度标准差 / (m/s)',temperature_error_K:'保存温度误差统计 / K',declared_pairs:'声明配对数',finite_pairs:'有限配对数',mean_temperature_shift_K:'相对 0.04 平均 T 位移 / K',mean_absolute_T_error_change_K:'平均绝对 T 误差变化 / K',lower_absolute_T_error:'误差降低',higher_absolute_T_error:'误差增加',tied_absolute_T_error:'误差持平',abs_error_improved_pairs:'误差降低',abs_error_worsened_pairs:'误差增加',abs_error_unchanged_pairs:'误差持平',mean_paired_abs_error_change_K:'平均绝对 T 误差变化 / K',constrained_status_counts:'约束后状态计数'},en:{}};
function el(tag,text='',cls=''){const n=document.createElement(tag);n.textContent=text;n.className=cls;return n;}
function value(v){if(v===null||v===undefined)return '—';if(typeof v==='number')return Number.isInteger(v)?String(v):v.toFixed(3);if(typeof v==='object')return JSON.stringify(v);return String(v);}
function safeURL(url){if(!catalog||!/^\/saved-research\/[a-f0-9]{64}\/[a-z][a-z0-9-]*\/[A-Za-z0-9_.-]+$/.test(url)||!url.startsWith('/saved-research/'+catalog.snapshot_id+'/'))throw Error('unregistered URL');return url;}
function link(name,url,download=false){const a=el('a',name,download?'download':'');a.href=safeURL(url);if(download)a.download=name;return a;}
function clear(){catalog=null;$('study').replaceChildren();$('navigation').replaceChildren();$('metrics').replaceChildren();$('snapshot').textContent='';}
function invalidate(){epoch++;clear();$('message').className='error';$('message').textContent=words[lang].failed;}
function table(columns,rows){const container=el('div','','scroll'),t=el('table'),head=el('thead'),tr=el('tr');for(const c of columns){const h=el('th',labels[lang][c]||c);h.scope='col';tr.append(h);}head.append(tr);t.append(head);const body=el('tbody');for(const row of rows){const r=el('tr');for(const v of row)r.append(el('td',value(v)));body.append(r);}t.append(body);container.append(t);return container;}
function renderStudy(){
 if(!catalog)return;const r=catalog.reports.find(r=>r.key===selected),w=words[lang],a=$('study');
 const identity=epoch,desc=descriptions[r.family][lang];a.replaceChildren();a.append(el('span','STEP '+r.step,'tag'),el('span','READ ONLY','tag'),el('h2',desc[0]),el('p',desc[1],'note'));
 a.append(table(['Field','Value'],[[w.saved,r.study_status],[w.creation,r.creation_status],[w.newfits,r.historical_new_fits],[w.source,r.source_bindings],[w.inventory,r.file_count]]));
 a.append(el('h3',w.table),table(r.table.columns,r.table.rows));
 const c=r.historical_counters||{},b=r.historical_budget||{};a.append(el('h3',w.counters),table(['Counter','Actual','Ceiling'],Object.keys(c).map(k=>[k,c[k],b[k+'_upper_bound']])));
 a.append(el('h3',w.plots));
 for(const f of r.figures){const figure=el('figure'),img=el('img');img.alt=desc[0]+' / '+f.name;img.src=safeURL(f.png);img.onerror=()=>{if(identity===epoch)invalidate();};const caption=el('figcaption');caption.append(el('span',f.name),link('SVG',f.svg,true));figure.append(img,caption);a.append(figure);}
 a.append(el('h3',w.downloads));const links=el('div','','links');
 for(const langCode of [lang,lang==='zh'?'en':'zh'])links.append(link('results.'+langCode+'.md',r.documents[langCode],true));
 const read=el('button',lang==='zh'?w.report:w.reportEn),text=el('pre'),details=el('details'),heading=el('summary',w.text);details.append(heading,text);details.hidden=true;
 read.onclick=async()=>{read.disabled=true;text.textContent=w.loadingText;details.hidden=false;details.open=true;try{const res=await fetch(safeURL(r.documents[lang]),{cache:'no-store'});if(!res.ok)throw Error('report delivery');const body=await res.text();if(identity===epoch&&selected===r.key)text.textContent=body;}catch{if(identity===epoch)invalidate();}finally{read.disabled=false;}};
 links.append(read);a.append(links,details);const all=el('details'),summary=el('summary',w.raw+r.file_count);all.append(summary);const allLinks=el('div','','links');for(const d of r.downloads)allLinks.append(link(d.name,d.url,true));all.append(allLinks);a.append(all,el('p',w.policy,'muted'));
}
function render(){
 const w=words[lang];document.documentElement.lang=lang;document.title='ArSpecTwin · '+w.title;
 $('title').textContent=w.title;$('subtitle').textContent=w.subtitle;$('refresh').textContent=w.refresh;$('lang').textContent=lang==='zh'?'English':'中文';$('scope').textContent=w.scope;$('lineage').textContent=w.lineage;$('navigation-title').textContent=w.nav;
 if(!catalog){if($('message').className==='error')$('message').textContent=w.failed;else if($('refresh').disabled)$('message').textContent=w.loading;return;}
 $('message').className='';$('message').textContent=w.ready;$('metrics').replaceChildren();
 const counts=[catalog.reports.length,catalog.reports.reduce((s,r)=>s+r.figures.length,0),catalog.reports.reduce((s,r)=>s+r.file_count,0),catalog.scientific_calls];
 [w.reports,w.figures,w.files,w.science].forEach((label,i)=>{const box=el('div','','metric');box.append(el('strong',counts[i]),el('span',label));$('metrics').append(box);});
 $('navigation').replaceChildren();for(const r of catalog.reports){const button=el('button',descriptions[r.family][lang][0],r.key===selected?'active':'');button.type='button';button.setAttribute('aria-pressed',String(r.key===selected));button.append(el('small','STEP '+r.step));button.onclick=()=>{epoch++;selected=r.key;render();};$('navigation').append(button);}
 $('snapshot').textContent=w.snapshot+': '+catalog.snapshot_id+' · '+w.verified+': '+catalog.verified_at+' · '+w.unique+': '+catalog.unique_source_files;renderStudy();
}
async function refresh(){
 const current=++epoch;clear();render();$('refresh').disabled=true;$('message').className='';$('message').textContent=words[lang].loading;
 try{const res=await fetch('/api/catalog',{cache:'no-store'});if(!res.ok)throw Error('catalog delivery');const next=await res.json();if(current!==epoch)return;
 if(next.schema_version!=='1.0.0'||next.scientific_calls!==0||next.array_decodes!==0||next.report_regenerations!==0||!next.reports.length)throw Error('read-only contract');
 catalog=next;if(!catalog.reports.some(r=>r.key===selected))selected=catalog.reports.at(-1).key;render();
 }catch{if(current===epoch)invalidate();}finally{$('refresh').disabled=false;}
}
$('lang').onclick=()=>{if(catalog)epoch++;lang=lang==='zh'?'en':'zh';render();};
$('refresh').onclick=refresh;render();refresh();
"""

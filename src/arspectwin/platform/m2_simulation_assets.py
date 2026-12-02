"""Offline bilingual M2 form and saved-result presentation."""

HTML = """<!doctype html>
<html lang="zh"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ArSpecTwin · M2</title><link rel="stylesheet" href="/m2/app.css">
<main><header><a href="/" id="back">平台首页</a>
<button id="language" type="button">English</button></header>
<h1 id="title">M2 光谱模拟</h1><p id="intro"></p>
<p id="status" role="status" aria-live="polite"></p>
<form id="form"><fieldset id="fields"><legend id="parameters">模拟参数</legend>
<div class="grid"><label><span id="teLabel">Te / eV</span>
<select name="temperature_eV" id="temperature_eV">
<option>1</option><option>2</option><option selected>3</option>
<option>4</option><option>5</option></select></label>
<label><span>ne / m⁻³</span><input name="electron_density_m3" id="electron_density_m3"
 type="number" min="1e15" max="1e17" step="any" required></label>
<label><span>β (1s4)</span><input name="beta_1s4" id="beta_1s4"
 type="number" min="0" max="1" step="any" required></label>
<label><span>β (1s2)</span><input name="beta_1s2" id="beta_1s2"
 type="number" min="0" max="1" step="any" required></label>
<label><span id="policyLabel">阈值处理</span><select id="onset_policy">
<option value="clipped_table">clipped_table</option>
<option value="zero_onset">zero_onset</option></select></label>
<label><span id="timeLabel">曝光 / s（逗号分隔）</span>
<input id="exposures_s" type="text" required></label>
<label><span id="seedLabel">噪声种子</span><input id="noise_seed"
 type="number" min="0" step="1" required></label></div>
<p id="scope" class="note"></p><button id="submit" type="submit">运行模拟</button>
</fieldset></form><section><div class="toolbar"><h2 id="resultsTitle">任务与结果</h2>
<button id="refresh" type="button">刷新状态</button></div>
<label><span id="jobLabel">本次会话任务</span><select id="jobs"></select></label>
<pre id="details"></pre><div id="downloads" class="downloads"></div>
<img id="plot" alt="M2 simulated intrinsic and detector spectra" hidden>
</section></main><script src="/m2/app.js"></script></html>"""

CSS = """*{box-sizing:border-box}body{margin:0;background:#f3f6fa;color:#203044;
font:16px/1.6 "Segoe UI","Microsoft YaHei",sans-serif}
main{max-width:1180px;margin:auto;padding:28px}header,.toolbar{display:flex;
align-items:center;justify-content:space-between;gap:16px}h1{font-size:30px}
fieldset,section{background:white;border:1px solid #d4dde7;border-radius:8px;
padding:22px;margin:20px 0;min-width:0}legend{font-weight:600;padding:0 8px}
.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:18px}
label{display:flex;flex-direction:column;gap:6px}input,select,button{font:inherit;
padding:8px 12px;border:1px solid #91a4b8;border-radius:5px;max-width:100%}
button{background:#244c71;color:white;cursor:pointer}button:disabled{opacity:.5;
cursor:default}a{color:#185b8d;text-underline-offset:3px}.note{color:#52677b;
border-left:3px solid #91a4b8;padding-left:12px}pre{white-space:pre-wrap;
overflow-wrap:anywhere;font:14px/1.6 Consolas,monospace}img{width:100%;height:auto}
.downloads{display:flex;gap:14px;flex-wrap:wrap;margin:16px 0}#status{min-height:26px}
:focus-visible{outline:3px solid #648eb8;outline-offset:3px}
@media(max-width:750px){.grid{grid-template-columns:1fr}main{padding:16px}}
"""

JS = """"use strict";
const el=id=>document.getElementById(id);
let lang=location.pathname.endsWith("en.html")?"en":"zh";
let catalog=null,job=null,timer=null,initialized=false;
const texts={zh:{title:"M2 · 氩等离子体光谱模拟",back:"平台首页",
intro:"设置电子温度、电子密度和逃逸因子，生成本征谱与仪器像素谱。",
parameters:"模拟参数",policyLabel:"截面阈值处理",timeLabel:"曝光 / s（逗号分隔，最多8项）",
seedLabel:"噪声种子",resultsTitle:"任务与结果",refresh:"刷新状态",jobLabel:"本次会话任务",
submit:"运行模拟",ready:"就绪。点击运行后开始计算。",empty:"本次会话尚无任务。",
scope:"通用仪器：650–1100 nm，8192像素。Te仅支持已有节点。β为指定逃逸因子。",
failed:"读取或提交失败：",running:"任务运行中；可浏览已保存任务。",
queued:"排队",completed:"已完成",failedState:"失败",seconds:"曝光 / s",
peak:"期望峰值 / counts",saturated:"期望饱和像素",pending:"等待任务结果。"},
en:{title:"M2 · Argon plasma spectrum simulation",back:"Platform home",
intro:"Set electron temperature, density and escape factors to generate source and pixel spectra.",
parameters:"Simulation parameters",policyLabel:"Cross-section onset policy",
timeLabel:"Exposure / s (comma-separated, up to 8)",seedLabel:"Noise seed",
resultsTitle:"Jobs and results",refresh:"Refresh status",jobLabel:"Jobs in this session",
submit:"Run simulation",ready:"Ready. Run explicitly starts the calculation.",
empty:"No jobs in this session yet.",
scope:"Generic instrument: 650–1100 nm, 8192 pixels. "+
"Existing Te nodes only; specified escape factors.",
failed:"Read or submission failed: ",running:"Job active; saved jobs remain browsable.",
queued:"Queued",completed:"Completed",failedState:"Failed",seconds:"Exposure / s",
peak:"Mean peak / counts",saturated:"Nominal saturated pixels",pending:"Waiting for results."}};
function clearResult(){el("plot").hidden=true;el("plot").removeAttribute("src");
el("downloads").replaceChildren();el("details").textContent="";}
function render(){const t=texts[lang];document.documentElement.lang=lang;
for(const id of ["title","back","intro","parameters","policyLabel","timeLabel",
"seedLabel","resultsTitle","refresh","jobLabel","submit","scope"])
el(id).textContent=t[id];el("language").textContent=lang==="zh"?"English":"中文";
el("fields").disabled=!catalog||catalog.busy;
clearResult();if(!catalog)return;
el("status").textContent=catalog.busy?t.running:t.ready;
if(!job){el("details").textContent=t.empty;return;}
const label=job.status==="failed"?t.failedState:(t[job.status]||job.status);
el("details").textContent=job.job_id+" · "+label+"\\n"+
JSON.stringify(job.config,null,2)+(job.error?"\\n"+job.error.message:"");
if(job.status!=="completed")return;
for(const frame of job.frames)el("details").textContent+="\\n"+t.seconds+": "+
frame.exposure_s+" · "+t.peak+": "+Number(frame.expected_peak_counts).toPrecision(6)+
" · "+t.saturated+": "+frame.nominal_saturated_pixels;
const prefix="/api/m2/jobs/"+encodeURIComponent(job.job_id)+"/artifacts/";
el("plot").src=prefix+"simulation.png";el("plot").hidden=false;
for(const name of job.artifacts){const a=document.createElement("a");
a.textContent=name;a.href=prefix+encodeURIComponent(name);a.download=name;
el("downloads").append(a);}}
async function get(url,options){const response=await fetch(url,{cache:"no-store",...options});
if(!response.ok)throw new Error(await response.text());return response.json();}
async function show(){job=el("jobs").value?
await get("/api/m2/jobs/"+encodeURIComponent(el("jobs").value)):null;render();}
async function refresh(){if(timer)clearTimeout(timer);timer=null;
try{catalog=await get("/api/m2/catalog");if(!initialized){const d=catalog.defaults;
for(const key of ["temperature_eV","electron_density_m3","beta_1s4","beta_1s2",
"onset_policy","noise_seed"])el(key).value=d[key];
el("exposures_s").value=d.exposures_s.join(", ");initialized=true;}
const selected=el("jobs").value;el("jobs").replaceChildren();
for(const row of catalog.runs){const option=document.createElement("option");
option.value=row.job_id;option.textContent=row.job_id+" · "+row.status;el("jobs").append(option);}
if(catalog.runs.length)el("jobs").value=catalog.runs.some(r=>r.job_id===selected)?
selected:catalog.runs.at(-1).job_id;await show();
if(catalog.busy)timer=setTimeout(refresh,1500);
}catch(error){catalog=null;job=null;render();el("status").textContent=texts[lang].failed+error.message;}}
el("form").onsubmit=async event=>{event.preventDefault();if(!catalog||catalog.busy)return;
el("fields").disabled=true;clearResult();
const values={schema_version:"1.0.0",onset_policy:el("onset_policy").value,
exposures_s:el("exposures_s").value.split(",").map(v=>Number(v.trim()))};
for(const key of ["temperature_eV","electron_density_m3","beta_1s4","beta_1s2",
"noise_seed"])values[key]=Number(el(key).value);
try{const submitted=await get("/api/m2/jobs",{method:"POST",
headers:{"Content-Type":"application/json",
"X-ArSpec-M2":catalog.capability},body:JSON.stringify(values)});
await refresh();el("jobs").value=submitted.job_id;await show();
}catch(error){el("status").textContent=texts[lang].failed+error.message;
el("fields").disabled=true;}};
el("jobs").onchange=()=>show().catch(error=>{clearResult();
el("status").textContent=texts[lang].failed+error.message;});
el("language").onclick=()=>{lang=lang==="zh"?"en":"zh";render();};
el("refresh").onclick=refresh;render();refresh();
"""

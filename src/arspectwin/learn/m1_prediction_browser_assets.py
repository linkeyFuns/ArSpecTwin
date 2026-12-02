"""Dependency-free bilingual latest-model browser assets, shipped as Python data."""

# Embedded HTML/CSS/JS lines are governed by their own frontend checks.
# ruff: noqa: E501

HTML = """<!doctype html><html lang="zh"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ArSpecTwin · Frozen prediction browser</title><link rel="stylesheet" href="/app.css">
<script src="/app.js" defer></script></head><body><main>
<header><div><p class="eyebrow">ARSPECTWIN / M1</p><h1 id="title"></h1></div>
<button id="language" type="button">English</button></header>
<p id="scope" class="notice"></p><p id="error" class="error" role="alert" hidden></p>
<section class="panel"><h2 id="select-title"></h2><div class="selectors">
<label><span id="split-label"></span><select id="split"></select></label>
<label><span id="profile-label"></span><select id="profile"></select></label>
<label><span id="observation-label"></span><select id="observation"></select></label>
<label><span id="model-label"></span><select id="model"></select></label></div>
<p id="identity" class="mono"></p><p id="status"></p></section>
<section class="panel"><h2 id="spectrum-title"></h2>
<canvas id="spectrum" width="1150" height="310" aria-label="Native saved spectrum"></canvas>
<p id="spectrum-caption"></p></section>
<section class="panel"><div class="result-header"><h2 id="result-title"></h2>
<div><button id="predict" type="button" disabled></button>
<button id="download" type="button" disabled></button></div></div>
<p id="result-status"></p><div class="table-wrap"><table><thead><tr>
<th id="parameter-header"></th><th id="si-header"></th><th id="unit-header"></th>
<th id="display-header"></th></tr></thead><tbody id="parameters"></tbody></table></div>
<p id="warnings"></p><details><summary id="contract-title"></summary><pre id="contract"></pre></details>
<p id="physics-note" class="notice"></p></section><footer id="footer"></footer>
</main></body></html>"""

CSS = """*{box-sizing:border-box}body{margin:0;background:#f3f6fa;color:#1d3049;
font:15px/1.6 "Segoe UI","Microsoft YaHei",sans-serif}main{max-width:1240px;margin:auto;padding:28px}
header,.result-header{display:flex;justify-content:space-between;align-items:center;gap:20px}
h1{font-size:28px;margin:0}h2{font-size:19px;margin:0 0 15px}.eyebrow{font-size:12px;
letter-spacing:2px;color:#4d698c;margin:0}.panel{background:white;border:1px solid #d9e2ed;
border-radius:8px;margin:18px 0;padding:22px}.notice{border-left:3px solid #486c97;
padding:10px 14px;background:#eaf0f8;font-size:14px}.selectors{display:grid;grid-template-columns:
1fr 1fr 2fr 2fr;gap:14px}label span{display:block;font-size:13px;margin-bottom:5px}
select,button{font:inherit;border:1px solid #bbcadd;border-radius:5px;padding:8px;background:white;
color:#173a65;max-width:100%}select{width:100%}button{cursor:pointer;margin-left:5px}
button:disabled,select:disabled{opacity:.5;cursor:default}#predict{background:#244c7e;color:white}
.mono,pre{font:12px/1.6 Consolas,monospace;overflow-wrap:anywhere}pre{white-space:pre-wrap;
max-height:240px;overflow:auto;background:#f3f6fa;padding:14px}canvas{width:100%;height:auto;
display:block}table{width:100%;border-collapse:collapse}th,td{text-align:left;border-bottom:
1px solid #e2e8f0;padding:9px 12px}th{font-size:13px;color:#536a87}td:not(:first-child){font-family:
Consolas,monospace}.table-wrap{overflow:auto}#status,#result-status{color:#345b82}
.error{color:#912b34;border:1px solid #d39a9f;background:#fff0f0;padding:14px}footer{font-size:
12px;color:#647895}@media(max-width:800px){main{padding:14px}.selectors{grid-template-columns:
1fr 1fr}.result-header{display:block}h1{font-size:23px}.panel{padding:14px}}"""

JS = """"use strict";
(() => {
const $=id=>document.getElementById(id);
const text={zh:{title:"冻结模型预测与光谱浏览",scope:"仅使用已保存的模拟观测与冻结模型。浏览不计算；点击单条预测才执行模型。不是电子温度诊断，不提供实验精度或后验区间。",
select:"选择保存观测与模型",split:"数据划分",profile:"仪器",observation:"观测",model:"冻结模型",all:"全部",
spectrum:"原生像素光谱",result:"六参数输出",predict:"执行单条预测",download:"下载当前 JSON",parameter:"参数",
si:"SI 数值",unit:"SI 单位",display:"辅助显示",contract:"特征输入契约",note:"激发温度 ≠ 电子温度；上能级柱密度 ≠ 电子密度。计数包含响应、背景与暗计数；固定协议适配后才能输入新光谱。",
footer:"原始谱轴和掩码不变；无噪参考、重复及失败槽保留。训练／验证／测试是模拟开发划分。",
loading:"正在读取…",saved:"保存结果（不重新预测）",fresh:"本次单条预测",eligible:"具有预测资格",excluded:"无预测资格",
empty:"没有匹配观测",reason:"原因",warn:"提示",none:"无",pixels:"像素",usable:"可用",exposure:"曝光",medium:"波长介质"},
en:{title:"Frozen-model predictions & spectra",scope:"Saved simulation observations and frozen models only. Browsing computes nothing; Predict runs one model. No electron-temperature diagnosis, experimental accuracy or posterior intervals.",
select:"Choose observation and model",split:"Partition",profile:"Instrument",observation:"Observation",model:"Frozen model",all:"All",
spectrum:"Native pixel spectrum",result:"Six-parameter output",predict:"Predict one observation",download:"Download current JSON",parameter:"Parameter",
si:"SI value",unit:"SI unit",display:"Display",contract:"Feature input contract",note:"Excitation temperature is not electron temperature; upper-state column density is not electron density. Counts include response, background and dark counts. New spectra require the exact projection adapter.",
footer:"Original axes and masks preserved; noise-off, duplicate and failed slots retained. Train/validation/test are simulation development splits.",
loading:"Loading…",saved:"Saved result (no new prediction)",fresh:"New single-observation prediction",eligible:"Eligible",excluded:"Ineligible",
empty:"No matching observations",reason:"Reason",warn:"Warnings",none:"None",pixels:"pixels",usable:"usable",exposure:"exposure",medium:"medium"}};
const names={excitation_temperature_K:["激发温度","Excitation temperature"],total_upper_column_density_m2:["上能级总柱密度","Total upper-state column density"],intrinsic_gaussian_sigma_m:["本征高斯标准差","Intrinsic Gaussian sigma"],source_background_amplitude_W_m2_sr_m:["源背景幅度","Source background amplitude"],response_tilt_fraction:["响应倾斜","Response tilt"],background_slope_fraction:["背景斜率","Background slope"]};
let lang=new URLSearchParams(location.search).get("lang")==="en"?"en":"zh",catalog=null,view=null,result=null,serial=0;
const T=()=>text[lang],number=v=>v===null||v===undefined?"—":Number(v).toExponential(6);
function options(id,rows){const e=$(id);e.replaceChildren(...rows.map(([value,label])=>new Option(label,String(value))));}
function clear(){view=null;result=null;$("parameters").replaceChildren();$("predict").disabled=true;$("download").disabled=true;$("identity").textContent="";$("status").textContent="";$("result-status").textContent="";$("warnings").textContent="";$("contract").textContent="";$("spectrum-caption").textContent="";$("spectrum").getContext("2d").clearRect(0,0,1150,310);}
function fail(error){serial++;clear();$("error").hidden=false;$("error").textContent=String(error.message||error);for(const id of ["split","profile","observation","model"])$(id).disabled=true;}
async function request(url,options){const r=await fetch(url,options);const p=await r.json();if(!r.ok)throw new Error(p.error||`HTTP ${r.status}`);return p;}
function labels(){document.documentElement.lang=lang;const t=T();for(const [id,key] of [["title","title"],["scope","scope"],["select-title","select"],["split-label","split"],["profile-label","profile"],["observation-label","observation"],["model-label","model"],["spectrum-title","spectrum"],["result-title","result"],["predict","predict"],["download","download"],["parameter-header","parameter"],["si-header","si"],["unit-header","unit"],["display-header","display"],["contract-title","contract"],["physics-note","note"],["footer","footer"]])$(id).textContent=t[key];$("language").textContent=lang==="zh"?"English":"中文";}
function render(){if(!view||!result)return;const t=T(),r=view.observation;$("identity").textContent=`#${r.global_sample_index} · ${r.profile_id} · ${r.frozen_split} · ${r.exposure_s} s · ${r.source_physical_group}`;$("status").textContent=`${r.local_eligible_for_model?t.eligible:t.excluded} · ${t.reason}: ${r.local_eligibility_reason} · ${r.status}`;
$("result-status").textContent=`${result.result_kind==="stage107_saved_prediction"?t.saved:t.fresh} · ${result.status}${result.receipt_id?" · "+result.receipt_id:""}`;
$("parameters").replaceChildren(...result.parameters.map(p=>{const tr=document.createElement("tr");for(const value of [names[p.name]?.[lang==="zh"?0:1]||p.name,number(p.value_SI),p.unit_SI,`${number(p.display_value)} ${p.display_unit}`]){const td=document.createElement("td");td.textContent=value;tr.append(td);}return tr;}));
$("warnings").textContent=`${t.warn}: ${(result.warnings||[]).join("; ")||t.none}${result.error?" · "+result.error.message:""}`;$("contract").textContent=JSON.stringify(view.contract,null,2);$("predict").disabled=!r.local_eligible_for_model||!view.model_available;$("download").disabled=false;plot(view.spectrum);}
function plot(s){const c=$("spectrum"),ctx=c.getContext("2d"),W=c.width,H=c.height,L=75,R=22,U=16,B=43;ctx.clearRect(0,0,W,H);const x=s.pixel_centers_m.map(v=>v*1e9),y=s.observed_counts,valid=s.usable_mask;const finite=y.filter(v=>v!==null&&Number.isFinite(v));const min=finite.length?Math.min(0,...finite):0,max=finite.length?Math.max(1,...finite):1;const sx=v=>L+(v-x[0])/(x[x.length-1]-x[0])*(W-L-R),sy=v=>H-B-(v-min)/(max-min)*(H-U-B);ctx.font="12px Segoe UI";ctx.lineWidth=1;ctx.strokeStyle="#d9e2ed";ctx.fillStyle="#49627e";for(let i=0;i<5;i++){const v=min+(max-min)*i/4,py=sy(v);ctx.beginPath();ctx.moveTo(L,py);ctx.lineTo(W-R,py);ctx.stroke();ctx.fillText(v.toExponential(1),6,py+4);}for(let i=0;i<6;i++){const v=x[0]+(x[x.length-1]-x[0])*i/5;ctx.fillText(v.toFixed(0),sx(v)-12,H-18);}ctx.fillText("counts",5,12);ctx.fillText(`nm (${s.wavelength_medium})`,W/2-30,H-2);ctx.strokeStyle="#244c7e";ctx.lineWidth=1.2;ctx.beginPath();let active=false;for(let i=0;i<x.length;i++){if(!valid[i]||y[i]===null){active=false;continue;}if(active)ctx.lineTo(sx(x[i]),sy(y[i]));else ctx.moveTo(sx(x[i]),sy(y[i]));active=true;}ctx.stroke();$("spectrum-caption").textContent=`${x.length} ${T().pixels} · ${valid.filter(Boolean).length} ${T().usable} · ${T().exposure} ${s.exposure_s} s · ${T().medium} ${s.wavelength_medium}`;}
async function select(){const current=++serial;clear();if(!$("observation").value){$("status").textContent=T().empty;return;}$("result-status").textContent=T().loading;try{const p=await request(`/api/observation?index=${encodeURIComponent($("observation").value)}&model=${encodeURIComponent($("model").value)}`);if(current!==serial)return;view=p;result=p.saved_result;render();}catch(e){if(current===serial)fail(e);}}
function filter(){const previous=$("observation").value;const rows=catalog.observations.filter(r=>($("split").value==="all"||r.frozen_split===$("split").value)&&($("profile").value==="all"||r.profile_id===$("profile").value));options("observation",rows.map(r=>[r.global_sample_index,`#${r.global_sample_index} · ${r.profile_id} · ${r.frozen_split} · ${r.noise_mode}`]));if(rows.some(r=>String(r.global_sample_index)===previous))$("observation").value=previous;else{const first=rows.find(r=>r.local_eligible_for_model);if(first)$("observation").value=String(first.global_sample_index);}select();}
async function predict(){if(!view)return;const current=++serial,index=view.observation.global_sample_index,model=$("model").value;$("predict").disabled=true;$("download").disabled=true;$("result-status").textContent=T().loading;try{const p=await request("/api/predict",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({row_index:index,model_id:model})});if(current!==serial)return;result=p;render();}catch(e){if(current===serial)fail(e);}}
$("split").addEventListener("change",filter);$("profile").addEventListener("change",filter);$("observation").addEventListener("change",select);$("model").addEventListener("change",select);$("predict").addEventListener("click",predict);
$("download").addEventListener("click",()=>{if(!result||!view)return;const blob=new Blob([JSON.stringify({observation:view.observation,result},null,2)],{type:"application/json"});const url=URL.createObjectURL(blob),a=document.createElement("a");a.href=url;a.download=`prediction-${view.observation.global_sample_index}-${result.model_id}.json`;a.click();URL.revokeObjectURL(url);});
$("language").addEventListener("click",()=>{lang=lang==="zh"?"en":"zh";labels();if(view)render();});
labels();request("/api/catalog").then(p=>{catalog=p;options("split",[["all",T().all],...p.partitions.map(v=>[v,v])]);options("profile",[["all",T().all],...p.profiles.map(v=>[v,v])]);options("model",p.models.map(m=>[m.model_id,`${m.model_id} · α=${m.alpha??"—"}`]));filter();}).catch(fail);
})();"""

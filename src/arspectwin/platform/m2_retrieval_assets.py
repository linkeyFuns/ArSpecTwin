"""Bilingual controls for explicit retrieval of saved simulation observations."""

from arspectwin.platform.m2_simulation_assets import CSS

CARD = (
    "<section><h2>M2 · 模拟结果检索 / Simulation retrieval</h2>"
    "<p>已完成模拟 → 温度排序、参数和残差 / Completed simulation to rankings and residuals</p>"
    '<a href="/retrieval/index.zh.html">中文检索</a> · '
    '<a href="/retrieval/index.en.html">English retrieval</a></section>'
)

TEXT = {
    "zh": dict(
        title="模拟光谱检索",
        home="平台首页",
        simulation="光谱模拟",
        language="English",
        other="en",
        intro="选择已完成的模拟任务，联合各曝光检索已有1080点候选库。",
        source="模拟任务",
        submit="运行检索",
        refresh="刷新任务",
        jobs="检索任务",
        parameters="所选参数",
        ranking="各温度最低加权SSE",
        downloads="下载结果",
        note="这是有限候选库的合成检索。温度首位一致不代表密度与β唯一恢复。"
        "SSE不是概率或置信度；仅十线窗口参与评分。原光谱不重新计算。",
        alt="两曝光观测、所选模板和十线窗口标准化残差",
        captions="左：全像素观测与所选模板。右：仅评分窗口内的标准化残差。",
        status="正在加载任务…",
    ),
    "en": dict(
        title="Simulated-spectrum retrieval",
        home="Platform home",
        simulation="Spectrum simulation",
        language="中文",
        other="zh",
        intro="Select a completed simulation to jointly retrieve "
        "its exposures against the existing 1080-template library.",
        source="Simulation task",
        submit="Run retrieval",
        refresh="Refresh tasks",
        jobs="Retrieval task",
        parameters="Selected parameters",
        ranking="Minimum weighted SSE per temperature",
        downloads="Download results",
        note="Finite-library synthetic retrieval. A matching top temperature does not establish "
        "unique density/beta recovery. SSE is not probability or confidence; only ten-line "
        "windows are scored. The source spectrum is not recomputed.",
        alt="Observed exposures, selected template and ten-line standardized residuals",
        captions="Left: full pixel counts and selected template. Right: standardized residuals "
        "within scored windows only.",
        status="Loading tasks…",
    ),
}


def render(lang: str) -> str:
    t = TEXT[lang]
    return f'''<!doctype html>
<html lang="{lang}"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ArSpecTwin · {t["title"]}</title><link rel="stylesheet" href="/retrieval/app.css">
<main><header><nav><a href="/">{t["home"]}</a> ·
<a href="/m2/index.{lang}.html">{t["simulation"]}</a></nav>
<a href="/retrieval/index.{t["other"]}.html">{t["language"]}</a></header>
<h1>{t["title"]}</h1><p>{t["intro"]}</p><p class="note">{t["note"]}</p>
<p id="status" role="status" aria-live="polite">{t["status"]}</p>
<p id="error" role="alert" hidden></p>
<form id="retrieval-form"><label for="source">{t["source"]}</label>
<select id="source" required></select><button id="run" type="submit" disabled>{t["submit"]}</button>
<button id="refresh" type="button">{t["refresh"]}</button></form>
<section><label for="retrieval-jobs">{t["jobs"]}</label><select id="retrieval-jobs"></select>
<pre id="job-details"></pre></section>
<section id="results" hidden><h2>{t["parameters"]}</h2><dl id="parameters"></dl>
<h2>{t["ranking"]}</h2><div class="table-scroll"><table><thead><tr>
<th>Te / eV</th><th>SSE</th><th>ne / m⁻³</th><th>β1s4</th><th>β1s2</th></tr></thead>
<tbody id="ranking"></tbody></table></div>
<figure><img id="retrieval-plot" alt="{t["alt"]}" hidden>
<figcaption>{t["captions"]}</figcaption></figure>
<h2>{t["downloads"]}</h2><div id="retrieval-downloads" class="downloads"></div></section>
</main><script src="/retrieval/app.js"></script></html>'''


STYLE = (
    CSS
    + """
nav{display:inline-block}#retrieval-form{display:flex;gap:.7rem;align-items:center;flex-wrap:wrap}
#retrieval-form select{min-width:13rem}
dl{display:grid;grid-template-columns:max-content 1fr;gap:.4rem 1rem}
dt{font-weight:600}dd{margin:0}.table-scroll{overflow-x:auto}table{border-collapse:collapse;width:100%}
th,td{text-align:left;border-bottom:1px solid #cbd5e1;padding:.6rem}
figure{margin:1.5rem 0}figure img{max-width:100%;height:auto}figcaption{color:#475569}
#error{color:#991b1b;background:#fef2f2;padding:1rem}a:focus-visible,button:focus-visible,
select:focus-visible{outline:3px solid #2563eb;outline-offset:3px}
"""
)

JS = r""""use strict";
const $=id=>document.getElementById(id), zh=document.documentElement.lang==="zh";
const labels=zh?{loading:"正在核验来源…",ready:"选择已完成任务后运行检索。",failed:"操作失败：",
queued:"排队中",running:"检索中",completed:"已完成",failedJob:"失败",busy:"平台忙，暂不可提交。"}:
{loading:"Verifying sources…",ready:"Select a completed task to run retrieval.",
failed:"Request failed: ",queued:"Queued",running:"Retrieving",completed:"Completed",
failedJob:"Failed",busy:"Platform busy."};
let catalog=null,timer=null,pending=false;
async function api(path,options={}){
 const response=await fetch(path,{cache:"no-store",...options});
 const value=await response.json();if(!response.ok)throw Error(value.error||response.status);
 return value;
}
function clearResult(){ $("results").hidden=true;$("retrieval-plot").hidden=true;
 $("retrieval-plot").removeAttribute("src");$("ranking").replaceChildren();
 $("parameters").replaceChildren();$("retrieval-downloads").replaceChildren(); }
function fail(error){clearTimeout(timer);clearResult();$("error").hidden=false;
 $("error").textContent=labels.failed+error.message;$("status").textContent="";$("run").disabled=true;}
function options(id,rows,key,label){const select=$(id),previous=select.value;
 select.replaceChildren();
 for(const row of rows){const opt=document.createElement("option");opt.value=row[key];
 opt.textContent=label(row);select.append(opt);}if(rows.some(r=>r[key]===previous))select.value=previous;}
function enabled(){const source=catalog?.sources.find(r=>r.source_id===$("source").value);
 $("run").disabled=pending||!source||source.status!=="completed"||catalog.busy||
 catalog.platform_busy||catalog.stopping;}
function stateLabel(value){return value==="failed"?labels.failedJob:(labels[value]||value);}
function showResults(view){const p=view.selected;
 for(const [name,value] of [["Te / eV",p.temperature_eV],["ne / m⁻³",p.density_m3],
 ["β1s4",p.beta_1s4],["β1s2",p.beta_1s2],["Brightness",p.brightness_scale],
 ["Weighted SSE",p.weighted_sse],[zh?"有效测量 / 独立像素":"Measurements / unique pixels",
 `${view.usable_measurements} / ${view.unique_usable_pixels}`]]){
 const dt=document.createElement("dt"),dd=document.createElement("dd");dt.textContent=name;
 dd.textContent=String(value);$("parameters").append(dt,dd);}
 for(const row of view.temperature_ranking){const tr=document.createElement("tr");
 for(const key of ["temperature_eV","weighted_sse","density_m3","beta_1s4","beta_1s2"]){
 const td=document.createElement("td");td.textContent=String(row[key]);tr.append(td);}
 $("ranking").append(tr);}
 const prefix=`/api/retrieval/jobs/${encodeURIComponent(view.job_id)}/artifacts/`;
 for(const name of view.artifacts){const a=document.createElement("a");a.textContent=name;
 a.href=prefix+encodeURIComponent(name);a.download=name;$("retrieval-downloads").append(a);}
 $("retrieval-plot").src=prefix+"retrieval.png";$("retrieval-plot").hidden=false;$("results").hidden=false;
}
async function show(){clearTimeout(timer);clearResult();$("error").hidden=true;
 const id=$("retrieval-jobs").value;if(!id){$("job-details").textContent="";return;}
 const view=await api(`/api/retrieval/jobs/${encodeURIComponent(id)}`);
 if(id!==$("retrieval-jobs").value)return;
 const selectedOption=$("retrieval-jobs").selectedOptions[0];
 selectedOption.textContent=`${view.job_id} · ${stateLabel(view.status)}`;
 $("job-details").textContent=`${view.job_id}\n${view.source_id}\n${stateLabel(view.status)}`;
 $("status").textContent=stateLabel(view.status);
 if(view.status==="completed")showResults(view);
 if(view.status==="failed")throw Error(view.error?.message||"retrieval failed");
 if(view.status==="queued"||view.status==="running"){
 $("run").disabled=true;timer=setTimeout(()=>show().catch(fail),2500);
 }else{catalog=await api("/api/retrieval/catalog");enabled();}
}
async function refresh(){pending=true;$("run").disabled=true;$("error").hidden=true;
 $("status").textContent=labels.loading;
 try{catalog=await api("/api/retrieval/catalog");
 options("source",catalog.sources,"source_id",r=>`${r.source_id} · ${stateLabel(r.status)}`);
 options("retrieval-jobs",catalog.runs,"job_id",r=>`${r.job_id} · ${stateLabel(r.status)}`);
 if(!$("retrieval-jobs").value&&catalog.runs.length)$("retrieval-jobs").value=catalog.runs.at(-1).job_id;
 $("status").textContent=catalog.platform_busy?labels.busy:labels.ready;await show();
 }finally{pending=false;if(!$("error").hidden)$("run").disabled=true;else if(catalog)enabled();}}
$("retrieval-form").onsubmit=async event=>{event.preventDefault();if($("run").disabled)return;
 pending=true;$("run").disabled=true;clearResult();$("error").hidden=true;
 try{const job=await api("/api/retrieval/jobs",{method:"POST",
 headers:{"Content-Type":"application/json",
 "X-ArSpec-Retrieval":catalog.capability},body:JSON.stringify({source_id:$("source").value})});
 catalog.runs.push(job);catalog.busy=true;catalog.platform_busy=true;
 options("retrieval-jobs",catalog.runs,"job_id",r=>`${r.job_id} · ${stateLabel(r.status)}`);
 $("retrieval-jobs").value=job.job_id;await show();}catch(error){fail(error);}
 finally{pending=false;if($("error").hidden&&catalog)enabled();}};
$("source").onchange=enabled;$("retrieval-jobs").onchange=()=>show().catch(fail);
$("refresh").onclick=()=>refresh().catch(fail);refresh().catch(fail);
"""

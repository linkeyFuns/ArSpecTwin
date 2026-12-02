"""Small bilingual form for one explicit configured forward, without automatic submission."""

from html import escape

CSS = """body{font:16px system-ui;margin:2rem auto;padding:0 1rem;max-width:1050px;color:#193047}
nav,form,section{margin:1.4rem 0}
form{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:1rem}
label{display:flex;flex-direction:column;gap:.4rem}input,select,button{font:inherit;padding:.5rem}
button{align-self:end;background:#193f60;color:white;border:0;cursor:pointer}button:disabled{opacity:.5}
img{width:100%;height:auto}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#edf2f6;padding:1rem}
li{margin:.4rem}a{color:#145c88}:focus-visible{outline:3px solid #ad5a00}#status{min-height:2rem}
"""


def page(lang: str) -> str:
    zh = lang == "zh"
    title = "非整数温度参数化正演" if zh else "Configured noninteger-temperature forward"
    labels = (
        ("电子温度 / eV", "电子密度 / m⁻³", "计算一组光谱", "计算结果", "任务记录")
        if zh
        else (
            "Electron temperature / eV",
            "Electron density / m⁻³",
            "Calculate spectrum",
            "Results",
            "Jobs",
        )
    )
    note = (
        "仅使用已保存的2.25、2.5、2.75 eV精确速率。密度1e15–1e17 m⁻³，β为0–1。"
        "通用仪器650–1100 nm、8192像素、曝光0.1 s；图示为期望计数。点击后才计算，不自动重试。"
        if zh
        else "Exact saved rates at 2.25, 2.5 and 2.75 eV only. Density 1e15–1e17 m⁻³; beta 0–1. "
        "Generic instrument: 650–1100 nm, 8192 pixels, 0.1 s; expected counts. "
        "Explicit submit; no automatic retry."
    )
    return f"""<!doctype html><html lang="{lang}"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(title)}</title>
<link rel="stylesheet" href="/configured/app.css"><main><h1>{escape(title)}</h1>
<nav><a href="/configured/index.zh.html">中文</a> ·
<a href="/configured/index.en.html">English</a> ·
<a href="/nodes/2.5/zero_onset/index.{lang}.html">
{"保存基线" if zh else "Saved reference"}</a></nav>
<p>{escape(note)}</p><form id="parameters">
<label>{labels[0]}<select name="temperature_eV">
<option>2.25</option><option selected>2.5</option>
<option>2.75</option>
</select></label>
<label>{labels[1]}<input name="electron_density_m3"
 type="number" min="1e15" max="1e17" step="any" value="1e16" required></label>
<label>β 1s4<input name="beta_1s4"
 type="number" min="0" max="1" step="any" value="0.01" required></label>
<label>β 1s2<input name="beta_1s2"
 type="number" min="0" max="1" step="any" value="0.1" required></label>
<label>{"阈值政策" if zh else "Onset policy"}
<select name="onset_policy"><option>zero_onset</option><option>clipped_table</option>
</select></label>
<button type="submit" disabled>{labels[2]}</button></form>
<p id="status" role="status" aria-live="polite"></p>
<section><h2>{labels[3]}</h2><div id="result"></div></section>
<section><h2>{labels[4]}</h2><ul id="jobs"></ul></section>
</main><script src="/configured/app.js" defer></script></html>"""


JS = r"""'use strict';

const form=document.querySelector('#parameters'), button=form.querySelector('button');

const status=document.querySelector('#status'), result=document.querySelector('#result'),
 jobs=document.querySelector('#jobs');

const zh=document.documentElement.lang==='zh';

let token=null, polling=false;

async function api(path, options){
  const response=await fetch('/api/configured/'+path, options), data=await response.json();

  if(!response.ok) throw new Error(data.error||String(response.status));
 return data;

}
function show(state){
  status.textContent=state.job_id+' · '+state.status;

  result.replaceChildren();

  const details=document.createElement('pre');

  details.textContent=JSON.stringify({config:state.config,diagnostics:state.diagnostics,error:state.error},null,2);

  result.append(details);

  if(state.status==='completed'){
    const image=document.createElement('img');
 image.alt=zh?'配置光谱与保存基线':'Configured spectrum and saved reference';

    image.src='/api/configured/jobs/'+state.job_id+'/artifacts/simulation.png';
result.append(image);

    const list=document.createElement('ul');

    for(const name of state.artifacts){
const li=document.createElement('li'),a=document.createElement('a');

      a.textContent=name;
 a.href='/api/configured/jobs/'+state.job_id+'/artifacts/'+encodeURIComponent(name);
li.append(a);
list.append(li);
}
    result.append(list);

  }
}
async function watch(id){
  polling=true;
button.disabled=true;

  try{
    while(true){const state=await api('jobs/'+id);
show(state);

      if(!['queued','running'].includes(state.status))break;

      await new Promise(resolve=>setTimeout(resolve,2000));

    }
    await catalog();

  }catch(error){status.textContent=String(error);
}
  finally{polling=false;
button.disabled=!token;
}
}
async function catalog(){
  const data=await api('catalog');
token=data.capability;
button.disabled=data.busy||polling;
jobs.replaceChildren();

  for(const run of data.runs){
const li=document.createElement('li'),b=document.createElement('button');

    b.type='button';
b.textContent=run.job_id+' · '+run.status;
b.onclick=()=>{if(!polling)watch(run.job_id);
};
li.append(b);
jobs.append(li);
}
  const active=data.runs.find(run=>['queued','running'].includes(run.status));

  if(active&&!polling)watch(active.job_id);

}
form.addEventListener('submit',async event=>{
  event.preventDefault();
if(polling||!token)return;
button.disabled=true;

  const data=Object.fromEntries(new FormData(form));

  for(const key of ['temperature_eV','electron_density_m3','beta_1s4','beta_1s2'])
  data[key]=Number(data[key]);

  data.schema_version='1.0.0';

  try{const job=await api('jobs',{method:'POST',
headers:{'Content-Type':'application/json','X-ArSpec-M2':token},body:JSON.stringify(data)});

    await watch(job.job_id);

  }catch(error){status.textContent=String(error);
button.disabled=false;
}
});

catalog().catch(error=>{status.textContent=String(error);
});

"""

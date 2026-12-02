"""Offline presentation of saved, single-coordinate spectrum examples."""

import json
from typing import Any

import numpy as np
from numpy.typing import ArrayLike

from arspectwin.identifiability.single_factor_response import signal_response
from arspectwin.simulate.noninteger_node import NonintegerNodeConfig

CHANGED_FIELD = {
    "base": None,
    "te_low": "temperature_eV",
    "te_high": "temperature_eV",
    "ne_x2": "electron_density_m3",
    "beta4_x2": "beta_1s4",
    "beta2_x2": "beta_1s2",
}


def make_case(
    key: str,
    config: dict[str, Any],
    baseline: dict[str, Any],
    axis: ArrayLike,
    baseline_axis: ArrayLike,
    counts: ArrayLike,
    reference: ArrayLike,
    *,
    dark: float,
    lines: list[dict[str, Any]],
    provenance: dict[str, Any],
) -> dict[str, Any]:
    config = NonintegerNodeConfig.model_validate(config).model_dump(mode="json")
    baseline = NonintegerNodeConfig.model_validate(baseline).model_dump(mode="json")
    if key not in CHANGED_FIELD:
        raise ValueError("registered example key required")
    changed = {name for name in config if config[name] != baseline[name]}
    expected = set() if key == "base" else {CHANGED_FIELD[key]}
    if changed != expected:
        raise ValueError("same-policy reference and exactly the named coordinate required")
    x, bx = np.asarray(axis, dtype=float), np.asarray(baseline_axis, dtype=float)
    c, q = np.asarray(counts, dtype=float), np.asarray(reference, dtype=float)
    if (
        x.ndim != 1
        or x.size < 2
        or not np.isfinite(x).all()
        or not (np.diff(x) > 0).all()
        or not np.array_equal(x, bx)
        or x.shape != c.shape
        or q.shape != c.shape
    ):
        raise ValueError("identical finite increasing pixel axes required")
    if len(lines) != 29 or len({r["transition_id"] for r in lines}) != 29:
        raise ValueError("29 unique saved branches required")
    for line in lines:
        if not np.isfinite([line["wavelength_nm"], line["radiance_W_m2_sr"]]).all() or (
            line["wavelength_nm"] <= 0 or line["radiance_W_m2_sr"] < 0
        ):
            raise ValueError("finite positive wavelength and nonnegative radiance required")
    metrics = signal_response(q, c, dark=dark)
    return dict(
        key=key,
        case_id=key + "__" + config["onset_policy"],
        config=config,
        baseline_id="base__" + config["onset_policy"],
        counts=c.tolist(),
        metrics=metrics,
        lines=lines,
        provenance=provenance,
    )


CSS = """body{font:16px system-ui;max-width:1150px;margin:2rem auto;padding:0 1rem;color:#193047}
nav,section{margin:1.3rem 0}
label{display:inline-flex;flex-direction:column;margin:0 1rem 1rem 0;gap:.4rem}
select,button{font:inherit;padding:.5rem}button{cursor:pointer}a{color:#175a84}
svg{display:block;width:100%;height:auto;background:#f5f7fa;margin:.8rem 0}
pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#edf2f6;padding:1rem}
table{border-collapse:collapse;width:100%}
th,td{border-bottom:1px solid #ccd6df;text-align:left;padding:.5rem}
:focus-visible{outline:3px solid #ad5a00}.muted{color:#526679}
"""


def render(data: dict[str, Any], language: str) -> str:
    if language not in ("zh", "en"):
        raise ValueError("supported language required")
    zh = language == "zh"
    title = "光谱模拟典型案例" if zh else "Representative spectrum examples"
    explanation = (
        "选择一个案例，与相同阈值政策下的Te=2.5 eV基线比较。只读取保存结果，选择不会计算。"
        "各对照仅改变一个参数；谱形差异不代表参数可唯一恢复。"
        if zh
        else "Compare one case against the same-policy Te=2.5 eV reference. Saved results only; "
        "selection performs no simulation. One coordinate changes per contrast; "
        "shape differences do not establish unique recovery."
    )
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    payload = payload.replace("<", "\\u003c")
    return f"""<!doctype html><html lang="{language}"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>
<style>{CSS}</style><main><h1>{title}</h1>
<nav><a href="index.zh.html">中文</a> · <a href="index.en.html">English</a> ·
<a href="cases.json" download>{"全部像素与案例" if zh else "All pixels and cases"}</a> ·
<a href="case-summary.csv" download>{"汇总表" if zh else "Summary CSV"}</a> ·
<a href="case-lines.csv" download>{"谱线表" if zh else "Line CSV"}</a></nav>
<p>{explanation}</p>
<p class="muted">650–1100 nm · 8192 pixels · 0.1 s ·
{
        "期望计数；已知暗计数扣除后按总信号归一化"
        if zh
        else "Expected counts; normalization uses total signal after subtracting known dark"
    }</p>
<label>{"阈值政策" if zh else "Onset policy"}<select id="policy">
<option>zero_onset</option><option>clipped_table</option></select></label>
<label>{"案例" if zh else "Case"}<select id="case"></select></label>
<label>{"绘图区间" if zh else "Plot interval"}<select id="window">
<option value="full">650–1100 nm</option><option value="zoom">745–825 nm</option></select></label>
<p id="status" role="status" aria-live="polite"></p>
<section><h2>{"光谱与谱形" if zh else "Spectrum and normalized shape"}</h2>
<p>{
        "蓝线：基线；橙线：所选案例。使用全部区间内像素，不做降采样。"
        if zh
        else "Blue: reference; orange: selected case. All pixels within the interval; "
        "no downsampling."
    }</p>
<svg id="raw" viewBox="0 0 1000 285" role="img"></svg>
<svg id="shape" viewBox="0 0 1000 285" role="img"></svg></section>
<section><h2>{"条件与指标" if zh else "Conditions and metrics"}</h2>
<table><tbody id="metrics"></tbody></table>
<button id="request" type="button">
{"下载所选计算配置" if zh else "Download selected request"}</button>
<button id="selected" type="button">
{"下载所选完整像素" if zh else "Download selected pixels"}</button>
<details><summary>{"参数与来源" if zh else "Coordinates and provenance"}</summary>
<pre id="details"></pre></details>
</section></main><script id="catalog" type="application/json">{payload}</script>
<script>{JS}</script></html>"""


JS = r"""'use strict';
const data=JSON.parse(document.querySelector('#catalog').textContent);
const zh=document.documentElement.lang==='zh';
const policy=document.querySelector('#policy'), selector=document.querySelector('#case');
const interval=document.querySelector('#window');
const labels=zh?
 {base:'基线：Te=2.5 eV',te_low:'温度：2.25 eV',te_high:'温度：2.75 eV',
  ne_x2:'密度 ×2',beta4_x2:'β1s4 ×2',beta2_x2:'β1s2 ×2'}:
 {base:'Reference: Te=2.5 eV',te_low:'Temperature: 2.25 eV',te_high:'Temperature: 2.75 eV',
  ne_x2:'Density ×2',beta4_x2:'Beta1s4 ×2',beta2_x2:'Beta1s2 ×2'};
function active(){return data.cases.find(c=>c.case_id===selector.value);}
function element(tag,attrs,text){
 const e=document.createElementNS('http://www.w3.org/2000/svg',tag);
 for(const [name,value] of Object.entries(attrs))e.setAttribute(name,String(value));
 if(text!==undefined)e.textContent=text;
 return e;
}
function plot(id,reference,candidate,normalized){
 const svg=document.querySelector('#'+id);svg.replaceChildren();
 const dark=data.dark_counts;
 function values(c){
  if(!normalized)return c.counts;
  const signal=c.counts.map(v=>v-dark),sum=signal.reduce((a,b)=>a+b,0);
  return signal.map(v=>v/sum);
 }
 const q=values(reference),c=values(candidate);
 const low=interval.value==='zoom'?745:650,high=interval.value==='zoom'?825:1100;
 const indices=data.wavelength_nm.map((x,i)=>i).filter(i=>{
  const x=data.wavelength_nm[i];return x>=low&&x<=high;
 });
 let ymax=0;for(const i of indices)ymax=Math.max(ymax,q[i],c[i]);
 ymax=ymax>0?ymax*1.05:1;
 const title=normalized?(zh?'暗计数扣除、总信号归一化':'Dark-subtracted, sum-normalized shape'):
  (zh?'期望计数 / pixel':'Expected counts / pixel');
 svg.setAttribute('aria-label',title);
 svg.append(element('title',{},title));
 svg.append(element('path',{d:'M75 35V235H980',stroke:'#64748b',fill:'none'}));
 for(let tick=0;tick<=4;tick++){
  const y=235-tick*50,value=ymax*tick/4;
  svg.append(element('text',{x:68,y:y+4,'text-anchor':'end','font-size':12},
   value===0?'0':value.toPrecision(3)));
  const wavelength=low+(high-low)*tick/4;
  svg.append(element('text',{x:75+905*tick/4,y:255,'text-anchor':'middle','font-size':12},
   wavelength.toFixed(1)));
 }
 svg.append(element('text',{x:75,y:20,'font-size':14},title));
 svg.append(element('text',{x:980,y:277,'text-anchor':'end','font-size':12},
  zh?'空气波长 / nm':'Air wavelength / nm'));
 for(const [values,color] of [[q,'#235b8a'],[c,'#c16a27']]){
  const d=indices.map((i,k)=>(k?'L':'M')+
   (75+905*(data.wavelength_nm[i]-low)/(high-low)).toFixed(4)+' '+
   (235-200*values[i]/ymax).toFixed(4)).join(' ');
  svg.append(element('path',{d,stroke:color,fill:'none','stroke-width':1.2,
   'data-points':indices.length}));
 }
}
function update(){
 const c=active(),q=data.cases.find(v=>v.case_id===c.baseline_id);
 plot('raw',q,c,false);plot('shape',q,c,true);
 document.querySelector('#status').textContent=(zh?'已读取保存案例：':'Saved case: ')+c.case_id;
 const rows=[['Te / eV',c.config.temperature_eV],['ne / m⁻³',c.config.electron_density_m3],
  ['β1s4',c.config.beta_1s4],['β1s2',c.config.beta_1s2],
  [zh?'总信号比':'Total signal ratio',c.metrics.total_signal_ratio.toPrecision(9)],
  [zh?'归一化谱形相对L2差 / %':'Normalized-shape relative L2 / %',
   (100*c.metrics.normalized_shape_relative_l2).toPrecision(9)]];
 const body=document.querySelector('#metrics');body.replaceChildren();
 for(const [name,value] of rows){
  const row=document.createElement('tr'),label=document.createElement('th');
  const cell=document.createElement('td');label.scope='row';label.textContent=name;
  cell.textContent=String(value);row.append(label,cell);body.append(row);
 }
 document.querySelector('#details').textContent=JSON.stringify({
  config:c.config,reference:q.config,provenance:c.provenance,reference_provenance:q.provenance
 },null,2);
}
function populate(){
 const key=active()?.key||'ne_x2';selector.replaceChildren();
 for(const c of data.cases.filter(c=>c.config.onset_policy===policy.value)){
  const option=document.createElement('option');option.value=c.case_id;
  option.textContent=labels[c.key];option.selected=c.key===key;selector.append(option);
 }
 update();
}
function download(name,value){
 const url=URL.createObjectURL(new Blob([JSON.stringify(value,null,2)],{type:'application/json'}));
 const a=document.createElement('a');a.href=url;a.download=name;document.body.append(a);a.click();
 a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
document.querySelector('#request').onclick=()=>download(active().case_id+'-request.json',active().config);
document.querySelector('#selected').onclick=()=>download(active().case_id+'-pixels.json',{
 wavelength_medium:'air',wavelength_nm:data.wavelength_nm,dark_counts:data.dark_counts,...active()
});
policy.onchange=populate;selector.onchange=update;interval.onchange=update;populate();
"""

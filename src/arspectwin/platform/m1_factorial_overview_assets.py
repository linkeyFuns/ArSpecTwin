"""Additive bilingual views over saved tables; filtering does not compute statistics."""

# ruff: noqa: E501 -- Embedded bilingual sentences and JS stay readable as literals.
from __future__ import annotations

from arspectwin.platform import m1_research_overview_assets as legacy

html = legacy.html
CSS = (
    legacy.CSS
    + "\n.point-filter{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin:18px 0}select{font:inherit;padding:7px;border:1px solid #b3c4d1;background:white;color:#213549;max-width:100%}.section-count{color:#627787;font-size:13px}\n"
)


def replace_once(source: str, old: str, new: str) -> str:
    if source.count(old) != 1:
        raise ValueError("sealed legacy asset anchor changed")
    return source.replace(old, new, 1)


JS = (
    legacy.JS.replace("138–142", "138–144")
    .replace("不是五套独立实验", "不是六套独立实验")
    .replace("not five independent experiments", "not six independent experiments")
)
JS = replace_once(JS, "精度放宽。此入口仅展示", "完整中心—精度对照。此入口仅展示")
JS = replace_once(
    JS,
    "biased centers → relaxed precision. Display only",
    "biased centers → complete center/precision grid. Display only",
)
JS = replace_once(
    JS,
    "const labels=",
    r"""
descriptions.factorial={zh:['响应中心—精度完整对照','七组共享48条保存观测，只有0.04 / sigma0.03的48拟合是第144步新增。固定中心比较精度，固定精度比较中心；交互差是有限非线性解之差，不是导数或准确度提高率。'],en:['Complete center/precision comparison','Seven cases share 48 saved observations. Only the 48 center-0.04 / sigma-0.03 fits are new in step 144. Compare precision at fixed center and center at fixed precision; interactions are finite nonlinear contrasts, not derivatives or accuracy gains.']};
const sectionWords={
zh:{filter:'按源点筛选',all:'全部六个源点',cohort:'同48条保存观测 · 本研究新增48拟合 · 复用288拟合 · 展示336拟合；不是336独立观测。筛选只改变以下源点表格，不改变七组总体比较。',
'point-statistics':['按源点的七组保存统计','bias是有符号温度误差均值；SD使用ddof=1，不是置信区间。边界计入有限描述并保留状态。'],precision:['同中心精度比较：弱减强','三个对比均保持约束中心不变，标准差0.03减0.01；参考列明确保留。'],center:['同精度中心比较：偏移减源对齐','四个对比分别保持精度不变，以同精度中心0.04为参考；不能拿强参考解释弱组的纯中心效应。'],interaction:['按源点的中心—精度交互差','(偏移弱−对齐弱)−(偏移强−对齐强)。均值来自保存报告，不是现场重算；更小中心依赖不保证温度更准。'],rows:'显示保存行数'},
en:{filter:'Filter by source point',all:'All six source points',cohort:'Same 48 saved observations · 48 new fits in this study · 288 reused fits · 336 displayed fits, not 336 independent observations. Filtering changes only the pointwise tables below, not pooled case comparisons.',
'point-statistics':['Saved seven-case source-point statistics','Bias is mean signed T error. SD uses ddof=1, not a confidence interval. Finite boundaries remain included and labeled.'],precision:['Fixed-center precision: weak minus strong','Three contrasts hold center fixed, sigma0.03 minus sigma0.01; references remain explicit.'],center:['Fixed-precision center: offset minus aligned','Four contrasts hold precision fixed and use the same-precision center0.04 reference. A strong reference cannot isolate the weak-case center effect.'],interaction:['Source-point center/precision interactions','(offset weak−aligned weak)−(offset strong−aligned strong). Means are saved, not recomputed here; smaller center dependence does not guarantee better T accuracy.'],rows:'Saved rows displayed'}
};
const labels=""",
)
JS = replace_once(
    JS,
    "function el(tag",
    r"""
Object.assign(labels.zh,{reference:'参照情景',mean_T_shift_K:'目标减参照平均T位移 / K',finite_count:'有限数',bias:'温度偏差 / K',sample_sd:'样本SD / K',rmse:'温度RMSE / K',mean_strong_center_T_shift_K:'强约束中心均差 / K',mean_weak_center_T_shift_K:'弱约束中心均差 / K',mean_interaction_T_K:'弱减强交互均差 / K'});
Object.assign(labels.en,{point_index:'Source index (zero-based)',scenario:'Case',reference:'Reference case',center:'Center / 1',standard_deviation:'Constraint SD / 1',reused:'Reused in step 144',source_temperature_K:'Source excitation T / K',source_velocity_sigma_m_s:'Source velocity SD / (m/s)',mean_absolute_T_error_K:'Mean absolute T error / K',mean_signed_T_error_K:'Mean signed T error / K',mean_T_shift_K:'Target minus reference mean T / K',finite_count:'Finite count',bias:'T bias / K',sample_sd:'Sample SD / K',rmse:'T RMSE / K',mean_strong_center_T_shift_K:'Strong center mean shift / K',mean_weak_center_T_shift_K:'Weak center mean shift / K',mean_interaction_T_K:'Weak minus strong interaction / K'});
labels.en.reused='Reused in this saved study';
function factorialSections(r){
 const container=el('section'),w=sectionWords[lang],filter=el('div','','point-filter'),label=el('label',w.filter),select=el('select'),body=el('div');
 select.id='point-filter';label.htmlFor=select.id;const all=el('option',w.all);all.value='all';select.append(all);
 for(const p of r.source_points){const option=el('option','P'+(p.point_index+1)+' · T='+p.temperature_K+' K · sigma_v='+p.velocity_sigma_m_s+' m/s');option.value=String(p.point_index);select.append(option);}
 filter.append(label,select);container.append(el('p',w.cohort,'note'),filter,body);
 const draw=()=>{body.replaceChildren();for(const section of r.sections){
  const rows=section.point_filtered&&select.value!=='all'?section.rows.filter(row=>String(row[section.columns.indexOf('point_index')])===select.value):section.rows;
  const box=el('section');box.id='saved-'+section.key;box.append(el('h3',w[section.key][0]),el('p',w[section.key][1],'muted'),el('p',w.rows+': '+rows.length+' / '+section.rows.length,'section-count'),table(section.columns,rows));body.append(box);
 }};select.value='all';select.onchange=draw;draw();return container;
}
function el(tag""",
)
JS = replace_once(
    JS,
    "a.append(el('h3',w.table),table(r.table.columns,r.table.rows));",
    "a.append(el('h3',w.table),table(r.table.columns,r.table.rows));\n if(r.family==='factorial')a.append(factorialSections(r));",
)

"use strict";
const lang = document.documentElement.lang;
const texts = {
  zh: {
    title:"局部灵敏度与有限扰动分析",subtitle:"三仪器 · 两种拟合方案 · 九个声明步长 / 保存结果联动查看",workbench:"观测工作台（独立服务）",
    readonly:"只读分析",scope:"页面不执行正演、拟合或噪声抽样；所有曲线来自已保存的原生像素结果。",
    instrument:"仪器配置",arm:"拟合方案",step:"弱方向步长 t",window:"显示波段",fitWindow:"拟合像素范围",fullWindow:"完整原生波段",
    statusTitle:"状态与有限变化",spectrum:"原生预测光谱",nativeExport:"当前点原生 CSV",spectrumNote:"横轴仅将 m 换算为 nm；按原生像素边界绘制阶梯，不重采样。越界点仅保留基准，不绘制候选预测。",
    weighted:"实际变化与线性近似",remainder:"有符号余项：实际变化 − 线性变化",weightedNote:"δ = (μₜ − μ₀) / σ；线性变化 = tJv。只在原拟合掩码内显示，完整波段下的空白不是零。",
    parameters:"参数变化与原边界（SI）",parameterNote:"q 为原声明支持区间内的坐标，不是 SI 参数；越界 q 不裁剪。候选 SI 值与改变量不可用时留空。激发温度不等于电子温度。",
    allSteps:"全部声明点",stepsNote:"点击步长联动查看；越界、失败和基准槽均保留。5% 规则只判断这一局部路径的线性近似误差，不表示参数准确率。",
    sensitivity:"保存的局部灵敏度",cosines:"导数列余弦矩阵",cosineNote:"仅为加权导数列的夹角余弦，不是参数相关系数或置信区间。",
    sensitivityNote:"弱方向在支持坐标中定义，方向符号任意；数值秩与条件数依赖声明坐标和阈值。固定形状方案使用自己的原拟合点，不等同于联合点的同点四列消融。",
    exports:"导出与来源",exportNote:"SI 参数 CSV 保留六条路径 × 九个点 × 六个参数；原生 CSV 保留全部像素及掩码。下列源文件按原字节下载。",
    provenance:"来源身份与只读边界",footer:"M1 仿真开发分析 · 非实验精度认证 · 非剖面似然 · 非仪器准确度排名",
    metricNote:"t = 0 的相对线性误差未定义，显示“未评估”；Δχ² 保留符号，不裁剪为零。拟合、灵敏度和路径状态相互独立。",
    loading:"正在读取并检查绑定文件…",fatal:"读取失败；旧曲线与下载已禁用。请检查来源文件，恢复一致版本后重启服务：",empty:"无可用候选变化（保留状态，不填零）",
    baseline:"原拟合基准",trial:"候选预测",actual:"实际加权变化",linear:"线性加权变化 tJv",signed:"有符号余项",observed:"保存观测",
    pathCount:"保存路径",pointCount:"候选点（含不可行）",infeasibleCount:"不可行点",newRuns:"本页新增正演 / 拟合",
    joint_shapes:"六参数联合拟合",fixed_shapes:"固定响应 / 背景形状",computed:"已计算",baseline_reused:"复用基准",infeasible:"原边界不可行",failed:"数值失败",source_unavailable:"来源不可用",completed:"路径已完成",converged:"拟合收敛",boundary_limited:"拟合受边界限制",accepted:"灵敏度已接受",unavailable:"不可用",
    within_declared_limit:"满足 5% 规则",outside_declared_limit:"超出 5% 规则",not_assessed:"未评估",none:"—",fitStatus:"原拟合",sensitivityStatus:"灵敏度",pathStatus:"路径",pointStatus:"当前点",
    feasibleMessage:"候选位于原边界内；显示保存的模型变化。",baselineMessage:"零步长复用原基准；相对线性误差未评估。",infeasibleMessage:"候选超出原支持区间，未计算光谱；越界参数：",unavailableMessage:"当前点无可用预测；保留原始错误与槽位。",
    actualL2:"实际变化 L₂",relativeError:"相对线性误差",actualChi:"实际 Δχ²",linearChi:"线性 Δχ²",rule:"线性状态",name:"参数",unit:"单位",base:"基准",candidate:"候选",delta:"改变量",q:"候选 q",bounds:"SI 原边界",fixed:"固定",yes:"是",no:"否",status:"状态",t:"步长 t",view:"查看",axis:"自由参数",direction:"弱方向分量",columnNorm:"加权列范数",retained:"补偿后范数比例",singular:"奇异值",rank:"数值秩",condition:"条件数",boundInterval:"边界内步长区间",native:"原生像素",fitPixels:"拟合像素",exportParams:"全部参数 CSV（SI）",
    parameterLabels:["激发温度 T_exc","上能级总柱密度 N_u","本征高斯宽度 σ","源背景幅值 B₀","响应倾斜 r","背景斜率 s"],
    profileLabels:{"resolution-2048":"分辨率方案 · 2048 像素","sampling-4096":"采样方案 · 4096 像素","narrow-8192":"窄波段方案 · 8192 像素"}
  },
  en: {
    title:"Local sensitivity & finite paths",subtitle:"Three instruments · Two fit arms · Nine declared steps / Linked saved-result views",workbench:"Observation workbench (separate service)",
    readonly:"Read-only analysis",scope:"No forward calculation, fitting or noise sampling. Curves use saved native-pixel results only.",
    instrument:"Instrument profile",arm:"Fit arm",step:"Weak-direction step t",window:"Display window",fitWindow:"Fit-pixel window",fullWindow:"Full native window",
    statusTitle:"Status & finite changes",spectrum:"Native predicted spectrum",nativeExport:"Current native CSV",spectrumNote:"Display converts m to nm only. Steps follow native pixel edges without resampling. Infeasible candidates show baseline only, never a trial prediction.",
    weighted:"Actual change & linear approximation",remainder:"Signed remainder: actual − linear",weightedNote:"δ = (μₜ − μ₀) / σ; linear change = tJv. Values exist only inside the saved fit mask; blank regions are not zeros.",
    parameters:"Parameter changes & original bounds (SI)",parameterNote:"q is a coordinate in the original declared support, not an SI parameter. Out-of-support q is not clipped. Unavailable trial SI values and changes remain blank. Excitation temperature is not electron temperature.",
    allSteps:"All declared points",stepsNote:"Click a step to inspect it. Infeasible, failed and baseline slots are retained. The 5% rule assesses local path linearity, not parameter accuracy.",
    sensitivity:"Saved local sensitivity",cosines:"Derivative-column cosine matrix",cosineNote:"Cosines of weighted derivative columns only; not parameter correlations or confidence intervals.",
    sensitivityNote:"The weak direction uses support coordinates and has arbitrary sign. Rank and conditioning depend on declared coordinates and thresholds. The fixed-shape arm uses its own saved fit point, not the joint-point four-column ablation.",
    exports:"Exports & provenance",exportNote:"SI parameter CSV retains six paths × nine points × six parameters. Native CSV retains every pixel and mask. Frozen artifacts below download byte-for-byte.",
    provenance:"Source identity & read-only boundary",footer:"M1 simulation-development analysis · Not experimental accuracy certification · Not profile likelihood · Not instrument accuracy ranking",
    metricNote:"Relative linearity error is undefined at t = 0 and shown as “not assessed”. Signed Δχ² is not clipped. Fit, sensitivity and path statuses are independent.",
    loading:"Reading and checking bound files…",fatal:"Read failed; previous curves and downloads disabled. Check source files and restart after restoring a consistent version: ",empty:"No available candidate change (status retained, not zero-filled)",
    baseline:"Saved fit baseline",trial:"Trial prediction",actual:"Actual weighted change",linear:"Linear weighted change tJv",signed:"Signed remainder",observed:"Saved observation",
    pathCount:"Saved paths",pointCount:"Declared points (incl. infeasible)",infeasibleCount:"Infeasible points",newRuns:"New forward / fit runs in this page",
    joint_shapes:"Joint six-parameter fit",fixed_shapes:"Fixed response / background shapes",computed:"Computed",baseline_reused:"Baseline reused",infeasible:"Outside original bounds",failed:"Numerical failure",source_unavailable:"Source unavailable",completed:"Path completed",converged:"Fit converged",boundary_limited:"Fit boundary limited",accepted:"Sensitivity accepted",unavailable:"Unavailable",
    within_declared_limit:"Within 5% rule",outside_declared_limit:"Outside 5% rule",not_assessed:"Not assessed",none:"—",fitStatus:"Saved fit",sensitivityStatus:"Sensitivity",pathStatus:"Path",pointStatus:"Current point",
    feasibleMessage:"Candidate is within original bounds. Saved model changes are displayed.",baselineMessage:"Zero step reuses the baseline; relative linearity error is not assessed.",infeasibleMessage:"Candidate lies outside original support; no trial spectrum computed. Violated parameters: ",unavailableMessage:"No available prediction for this point. Original error and slot retained.",
    actualL2:"Actual change L₂",relativeError:"Relative linearity error",actualChi:"Actual Δχ²",linearChi:"Linear Δχ²",rule:"Linearity status",name:"Parameter",unit:"Unit",base:"Baseline",candidate:"Trial",delta:"Change",q:"Candidate q",bounds:"Original SI bounds",fixed:"Fixed",yes:"Yes",no:"No",status:"Status",t:"Step t",view:"Inspect",axis:"Free parameter",direction:"Weak-direction component",columnNorm:"Weighted column norm",retained:"Compensated norm fraction",singular:"Singular values",rank:"Numerical rank",condition:"Condition number",boundInterval:"Bound-feasible step interval",native:"Native pixels",fitPixels:"Fit pixels",exportParams:"All parameters CSV (SI)",
    parameterLabels:["Excitation temperature T_exc","Total upper column N_u","Intrinsic Gaussian width σ","Source background B₀","Response tilt r","Background slope s"],
    profileLabels:{"resolution-2048":"Resolution · 2048 pixels","sampling-4096":"Sampling · 4096 pixels","narrow-8192":"Narrow band · 8192 pixels"}
  }
};
const T = texts[lang] || texts.en;
const $ = id => document.getElementById(id);
T.roundoffNote = lang === "zh" ? "固定参数重映射可能出现浮点舍入级差值，表与 CSV 保留原始差值，不将其解释为物理改动。" : "Fixed-parameter remapping may produce floating-point roundoff differences. Tables and CSV retain raw differences; these are not physical changes.";
Object.assign(T, lang === "zh" ? {numerical_failed:"数值预测失败",completed_with_failures:"路径完成（含失败）",sensitivity_unavailable:"灵敏度不可用",backend_or_input_unavailable:"基底或输入不可用",native_edges:"原生边界",edges_unavailable:"边界不可用"} : {numerical_failed:"Numerical prediction failed",completed_with_failures:"Path completed with failures",sensitivity_unavailable:"Sensitivity unavailable",backend_or_input_unavailable:"Backend or input unavailable",native_edges:"Native edges",edges_unavailable:"Edges unavailable"});
const tr = key => T[key] || key;
document.querySelectorAll("[data-i18n]").forEach(e => { e.textContent = tr(e.dataset.i18n); });
document.title = `ArSpecTwin · ${T.title}`;
$("language").textContent = lang === "zh" ? "English" : "中文";
const reason = value => typeof value === "string" ? value : value ? JSON.stringify(value) : "";
const fmt = value => value === null || value === undefined || !Number.isFinite(value) ? T.none : value === 0 ? "0" : Math.abs(value) >= 1e5 || Math.abs(value) < 1e-3 ? value.toExponential(6) : Number(value.toPrecision(7)).toString();
const pct = value => value === null || value === undefined ? T.not_assessed : `${fmt(value * 100)}%`;
const label = (name, i) => T.parameterLabels[i] || name;
const elem = (tag, text, cls) => { const e = document.createElement(tag); if (text !== undefined) e.textContent = text; if (cls) e.className = cls; return e; };
let meta, pathData, pointData, controller, sequence = 0;
const saved = new URLSearchParams(location.hash.slice(1));
function linkState() {
  const state = new URLSearchParams({profile:$("profile").value, arm:$("arm").value, point:$("point").value, window:$("window").value});
  history.replaceState(null, "", `#${state}`);
  $("language").href = `/index.${lang === "zh" ? "en" : "zh"}.html#${state}`;
}
function table(id, headers, rows, classes = []) {
  const t = $(id); t.tHead.replaceChildren(); t.tBodies[0].replaceChildren();
  const header = elem("tr"); headers.forEach(h => header.append(elem("th", h))); t.tHead.append(header);
  rows.forEach((row, i) => { const r = elem("tr", undefined, classes[i]); row.forEach(v => {const c = elem("td"); c.append(v instanceof Node ? v : document.createTextNode(String(v))); r.append(c);}); t.tBodies[0].append(r); });
}
function legend(id, values) { $(id).replaceChildren(...values.map(([text, cls]) => elem("span", text, cls))); }
function disableExports(disabled) {
  document.querySelectorAll(".download,.downloads a").forEach(a => {a.classList.toggle("disabled", disabled); a.setAttribute("aria-disabled", String(disabled)); if (disabled) a.removeAttribute("href"); else a.href = a.dataset.href;});
}
async function get(route, signal) {
  const response = await fetch(route, {cache:"no-store", signal});
  const data = await response.json();
  if (!response.ok) throw new Error(`${response.status}: ${data.error || response.statusText}`);
  return data;
}
function clearResults() { pointData = null; pathData = null; $("results").hidden = true; disableExports(true); }
function error(err) { clearResults(); $("loading").textContent = ""; $("error").textContent = T.fatal + err.message; $("error").hidden = false; }
function profiles() {
  $("profile").replaceChildren(...[...new Set(meta.paths.map(p => p.profile_id))].map(p => new Option(T.profileLabels[p] || p, p)));
  if ([...$("profile").options].some(o => o.value === saved.get("profile"))) $("profile").value = saved.get("profile");
  arms(saved.get("arm"));
}
function arms(preferred) {
  const values = meta.paths.filter(p => p.profile_id === $("profile").value).map(p => p.arm);
  $("arm").replaceChildren(...values.map(v => new Option(tr(v), v)));
  if (values.includes(preferred)) $("arm").value = preferred;
}
async function loadSelection() {
  const current = ++sequence;
  if (controller) controller.abort(); controller = new AbortController();
  clearResults(); $("error").hidden = true; $("loading").textContent = T.loading; linkState();
  const profile = $("profile").value, arm = $("arm").value, index = $("point").value;
  const base = `/api/profiles/${encodeURIComponent(profile)}/arms/${encodeURIComponent(arm)}`;
  try {
    const [p, s] = await Promise.all([get(base, controller.signal), get(`${base}/points/${index}`, controller.signal)]);
    if (current !== sequence) return;
    pathData = p; pointData = s;
    $("nativeExport").dataset.href = `/exports/${encodeURIComponent(profile)}/${encodeURIComponent(arm)}/points/${index}.csv`;
    $("loading").textContent = ""; $("results").hidden = false; disableExports(false); render();
  } catch (err) { if (current === sequence && err.name !== "AbortError") error(err); }
}
function badge(title, status) {
  const good = ["converged","accepted","completed","computed","baseline_reused"];
  const cls = good.includes(status) ? "good" : status === "boundary_limited" ? "warn" : "bad";
  return elem("span", `${title}: ${tr(status)}`, `badge ${cls}`);
}
function render() {
  const s = pointData, p = pathData, source = p.sensitivity, m = s.point.metrics || {};
  $("statuses").replaceChildren(badge(T.fitStatus, source.source_fit_record.status), badge(T.sensitivityStatus, source.status), badge(T.pathStatus, p.path_status), badge(T.pointStatus, s.point.status));
  $("pointMessage").textContent = s.point.status === "infeasible" ? T.infeasibleMessage + s.point.violated_indices.map(i => label(s.target_names[i], i) + ` (q=${fmt(s.candidate_coordinates[i])})`).join("; ") : s.point.status === "baseline_reused" ? T.baselineMessage : s.point.status === "computed" ? T.feasibleMessage : T.unavailableMessage + " " + reason(s.point.error || p.upstream_error);
  const metrics = [[T.actualL2,fmt(m.weighted_prediction_change_l2)],[T.relativeError,m.relative_linearity_error === undefined ? T.none : pct(m.relative_linearity_error)],[T.actualChi,fmt(m.data_chi_square_change)],[T.linearChi,fmt(m.linear_residual_chi_square_change)],[T.rule,m.linearity_status ? tr(m.linearity_status) : T.none]];
  $("metrics").replaceChildren(...metrics.map(([title,value]) => {const e=elem("div",undefined,"metric");e.append(elem("span",title),elem("b",value));return e;}));
  const profile = meta.paths.find(v => v.profile_id === s.profile_id && v.arm === s.arm);
  $("gridNote").textContent = `${T.native}: ${s.pixel_centers_m.length} · ${T.fitPixels}: ${profile.fit_pixel_count} · ${tr(s.grid_status)}`;
  legend("spectrumLegend", [[T.baseline,""],[T.trial,"purple"]]);
  legend("changeLegend", [[T.actual,""],[T.linear,"purple"]]);
  table("parameters",[T.name,T.unit,T.base,T.candidate,T.delta,T.q,T.bounds,T.fixed],s.target_names.map((name,i)=>[label(name,i),s.target_units[i],fmt(s.baseline_parameters_SI[i]),fmt(s.trial_parameters_SI[i]),fmt(s.parameter_changes_SI[i]),fmt(s.candidate_coordinates[i]),`[${fmt(s.lower_parameters_SI[i])}, ${fmt(s.upper_parameters_SI[i])}]`,s.parameter_is_fixed[i]?T.yes:T.no]),s.target_names.map((_,i)=>s.point.violated_indices.includes(i)?"violated":""));
  table("steps",[T.t,T.status,T.actualL2,T.relativeError,T.actualChi,T.linearChi,T.rule],p.points.map((v,i)=>{const button=elem("button",fmt(v.support_step));button.type="button";button.addEventListener("click",()=>{$("point").value=String(i);loadSelection();});return[button,tr(v.status),fmt(v.metrics?.weighted_prediction_change_l2),v.metrics?pct(v.metrics.relative_linearity_error):T.none,fmt(v.metrics?.data_chi_square_change),fmt(v.metrics?.linear_residual_chi_square_change),v.metrics?tr(v.metrics.linearity_status):T.none];}),p.points.map((v,i)=>i===s.point_index?"selected":v.status==="infeasible"?"violated":""));
  const sm = source.metrics || {};
  $("sensitivitySummary").textContent = `${T.rank}: ${fmt(sm.numerical_rank)} · ${T.condition}: ${fmt(sm.condition_number)} · ${T.singular}: ${(sm.singular_values||[]).map(fmt).join(", ")} · ${T.boundInterval}: ${(source.weak_direction_bound_step_interval||[]).map(fmt).join(" … ") || T.none}`;
  table("directions",[T.axis,T.direction,T.columnNorm,T.retained],source.free_indices.map((axis,j)=>[label(s.target_names[axis],axis),fmt(sm.weak_direction?.[j]),fmt(sm.column_norms?.[j]),fmt(sm.retained_norm_fractions?.[j])]));
  table("cosines",[T.axis,...source.free_indices.map(i=>label(s.target_names[i],i))],source.free_indices.map((axis,j)=>[label(s.target_names[axis],axis),...source.free_indices.map((_,k)=>fmt(sm.column_cosines?.[j]?.[k]))]));
  drawAll();
}
function draw(id, series, yLabel) {
  const canvas=$(id), ctx=canvas.getContext("2d"), width=canvas.clientWidth, height=canvas.clientHeight, dpr=window.devicePixelRatio||1;
  canvas.width=Math.round(width*dpr);canvas.height=Math.round(height*dpr);ctx.scale(dpr,dpr);ctx.clearRect(0,0,width,height);
  ctx.font="12px Segoe UI, Microsoft YaHei, sans-serif";ctx.fillStyle="#617187";
  const s=pointData, edges=s?.pixel_edges_m;
  if (!edges) {ctx.fillText(T.empty,24,50);return;}
  const indices=s.pixel_centers_m.map((_,i)=>i).filter(i=>$("window").value==="full"||s.fit_mask[i]);
  if (!indices.length) {ctx.fillText(T.empty,24,50);return;}
  const left=70,right=width-18,top=32,bottom=height-44;
  const xmin=edges[indices[0]]*1e9,xmax=edges[indices[indices.length-1]+1]*1e9;
  let ymin=Infinity,ymax=-Infinity;
  for(const line of series)for(const i of indices){const v=line.values[i];if(v!==null&&Number.isFinite(v)){ymin=Math.min(ymin,v);ymax=Math.max(ymax,v);}}
  if(!Number.isFinite(ymin)){ctx.fillText(T.empty,24,50);return;}
  if(ymin===ymax){const pad=Math.max(Math.abs(ymin)*.05,1e-6);ymin-=pad;ymax+=pad;}else{const pad=(ymax-ymin)*.08;ymin-=pad;ymax+=pad;}
  const x=v=>left+(v-xmin)/(xmax-xmin)*(right-left),y=v=>bottom-(v-ymin)/(ymax-ymin)*(bottom-top);
  ctx.textAlign="right";
  for(let j=0;j<=4;j++){const value=ymin+(ymax-ymin)*j/4,py=y(value);ctx.strokeStyle="#e7edf5";ctx.beginPath();ctx.moveTo(left,py);ctx.lineTo(right,py);ctx.stroke();ctx.fillStyle="#617187";ctx.fillText(Number(value.toPrecision(3)).toString(),left-8,py+4);}
  ctx.textAlign="center";
  for(let j=0;j<=5;j++){const value=xmin+(xmax-xmin)*j/5;ctx.fillText(Number(value.toPrecision(5)).toString(),x(value),bottom+20);}
  ctx.fillText(lang==="zh"?"波长 / nm":"Wavelength / nm",(left+right)/2,height-5);ctx.textAlign="left";ctx.fillText(yLabel,left,16);
  for(const line of series){ctx.strokeStyle=line.color;ctx.lineWidth=1.3;ctx.setLineDash(line.dashed?[5,3]:[]);ctx.beginPath();let previous=-2;for(const i of indices){const v=line.values[i];if(v===null||!Number.isFinite(v)){previous=-2;continue;}const xa=x(edges[i]*1e9),xb=x(edges[i+1]*1e9),py=y(v);if(i===previous+1)ctx.lineTo(xa,py);else ctx.moveTo(xa,py);ctx.lineTo(xb,py);previous=i;}ctx.stroke();}
  ctx.setLineDash([]);
}
function drawAll(){if(!pointData)return;draw("spectrum",[{values:pointData.baseline_counts,color:"#215db1"},{values:pointData.predicted_counts,color:"#8152a1",dashed:true}],"counts");draw("change",[{values:pointData.weighted_actual_changes,color:"#215db1"},{values:pointData.weighted_linear_changes,color:"#8152a1",dashed:true}],"δ / 1");draw("remainder",[{values:pointData.weighted_signed_remainder,color:"#bd650a"}],"δ − tJv / 1");}
async function init(){
  $("loading").textContent=T.loading;
  try{
    meta=await get("/api/meta");
    const threshold = `${fmt(meta.maximum_relative_linearity_error * 100)}%`;
    Object.keys(T).forEach(key=>{if(typeof T[key] === "string")T[key]=T[key].replaceAll("5%",threshold);});
    document.querySelectorAll("[data-i18n]").forEach(e=>{e.textContent=tr(e.dataset.i18n);});
    $("spectrum").setAttribute("aria-label",T.spectrum);$("change").setAttribute("aria-label",T.weighted);$("remainder").setAttribute("aria-label",T.remainder);
    $("inventory").replaceChildren(...[[meta.path_count,T.pathCount],[meta.point_count,T.pointCount],[meta.point_status_counts.infeasible||0,T.infeasibleCount],[`${meta.new_forward_evaluation_count} / ${meta.new_optimizer_execution_count}`,T.newRuns]].map(([value,title])=>{const e=elem("div");e.append(elem("b",String(value)),elem("span",title));return e;}));
    profiles();
    $("point").replaceChildren(...meta.support_steps.map((step,i)=>new Option(`t = ${fmt(step)}`,String(i))));
    if([...$("point").options].some(o=>o.value===saved.get("point")))$("point").value=saved.get("point");
    if(["fit","full"].includes(saved.get("window")))$("window").value=saved.get("window");
    const links=[[T.exportParams,"/exports/parameters.csv"],...meta.downloads.map(name=>[name,`/downloads/${encodeURIComponent(name)}`])];
    $("downloads").replaceChildren(...links.map(([title,href])=>{const a=elem("a",title,"disabled");a.dataset.href=href;return a;}));
    $("provenance").textContent=JSON.stringify({browser_identity:meta.browser_identity,manifest_sha256:meta.manifest_sha256,binding_count:meta.binding_count,upstream_source_binding_count:meta.source_binding_count,source_physical_group:meta.source_physical_group,source_split:meta.source_split,upstream_fit_status_counts:meta.upstream_fit_status_counts,sensitivity_status_counts:meta.sensitivity_status_counts,path_status_counts:meta.path_status_counts,point_status_counts:meta.point_status_counts,linearity_status_counts:meta.linearity_status_counts,new_forward_evaluation_count:meta.new_forward_evaluation_count,new_cpu_propagation_count:meta.new_cpu_propagation_count,new_optimizer_execution_count:meta.new_optimizer_execution_count,new_noise_draw_count:meta.new_noise_draw_count},null,2);
    if(meta.observation_workbench_url){$("workbench").href=meta.observation_workbench_url.replace(".zh.html",`.${lang}.html`);$("workbench").hidden=false;}
    $("profile").addEventListener("change",()=>{const previous=$("arm").value;arms(previous);loadSelection();});
    $("arm").addEventListener("change",loadSelection);$("point").addEventListener("change",loadSelection);
    $("window").addEventListener("change",()=>{linkState();drawAll();});window.addEventListener("resize",drawAll);
    await loadSelection();
  }catch(err){error(err);}
}
init();

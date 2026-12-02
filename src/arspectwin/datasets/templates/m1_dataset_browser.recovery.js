"use strict";
const language = document.documentElement.lang === "en" ? "en" : "zh";
const words = {
 zh: {
  title:"原生光谱 · 物理恢复结果",subtitle:"冻结结果浏览 / 原生像素 / 双方案对照 / SI 导出",
  workbench:"模拟工作台",datasets:"观测数据浏览",notice:"这是开发模拟结果，不是实验诊断或盲测基准。页面不重新模拟、不重新拟合；固定形状方案的后两个参数是设定值，不是恢复值。",
  loading:"正在核对来源并读取冻结结果…",run:"结果批次",profile:"仪器",filter:"槽位视图",requested:"已请求拟合",all:"全部保留槽位",quality:"触边／初值分歧",sample:"观测（全局索引）",window:"波长范围",fitWindow:"拟合域 650–950 nm",fullWindow:"全部原生波段",lineWindow:"局部 750–753 nm",quantity:"纵轴",counts:"计数 / counts",rate:"计数率 / counts s⁻¹",
  spectrum:"观测与拟合谱",observed:"模拟观测",joint:"联合六参数",fixed:"固定形状／四参数",maskLegend:"灰底：拟合域外或特征掩码排除",nativeCaption:"以原生像素边界画阶梯线，不重采样。全波段预测可以显示，但优化只使用拟合域与原始特征掩码的交集；未拟合曲线缺失，不补零。",
  residual:"加权残差 (预测 − 观测) / σ",residualCaption:"只在拟合掩码内且观测、预测、正 σ 有效的像素显示。域外和缺失位置保留为空；计数率切换不改变无量纲残差。",
  spectrumExport:"导出当前观测原生像素 CSV",qualityTitle:"质量状态与拟合记录",qualityCaption:"状态、触边与初值分歧独立显示。χ² 是带保存 σ 的条件 WLS 目标值；收敛不等于参数准确，边界解不能被当作无约束诊断。",
  parameters:"参数与模拟真值（SI）",parameterCaption:"T_exc 为激发温度，不是电子温度；N_upper 是有效上能级柱密度，不是电子密度；本征宽度是 Gaussian σ，不是 FWHM。固定形状的最后两项必须按“固定”解释。",
  attempts:"保存的多初值记录",attemptCaption:"初值只由声明边界生成。展开可查看原始日志；前四个优化坐标是 SI 量的自然对数，温度坐标为 log(T_exc / 1 K)，不是 log(eV)。此页不会启动优化。",
  aggregate:"冻结开发对照",metricScope:"汇总范围",allScope:"全部请求观测（按物理组等权）",metricCaption:"分数 = 六目标 RMSE / 训练组加权标准差的均值，越小越好，不是准确率。此批只含 3 个已查看测试物理组；原生拟合使用更多像素及声明参数支持，因此不是纯算法公平比较。未成功请求不从分母中删除；固定形状两项不是估计量。",
  figures:"查看两张冻结误差图",downloads:"来源绑定产物与导出",parameterExport:"导出所有方案／槽位／参数的 SI CSV",footer:"只读本机服务；原生输入、掩码、预测、失败／未选择状态和来源哈希均保留。后续实验接口无需模拟真值作为拟合输入。",
  slots:"观测槽位",armSlots:"方案槽位",fitted:"请求观测",attemptCount:"保存初值记录",exposure:"曝光 / s",fitPixels:"拟合像素",status:"状态",boundary:"触边",disagreement:"初值分歧",yes:"是",no:"否",na:"未执行／缺失",chi:"保存 χ²",replayChi:"残差 χ²",starts:"成功初值",separation:"最大缩放分离",true:"模拟真值",estimated:"估计",fixedTag:"固定",parameter:"参数",unit:"单位",method:"方法",coverage:"有限预测 / 请求",score:"归一化分数",Terror:"T_exc RMSE / K",widthError:"本征 σ RMSE / pm",noRows:"此筛选下没有观测，可切换到全部保留槽位。",language:"English",group:"物理组",source:"来源批／原索引",split:"冻结划分",identity:"冻结 manifest 哈希",attemptLabel:"初值",errorPrefix:"读取已停止：",
  converged:"收敛",boundary_limited:"触边限制",inconsistent_solutions:"初值解分歧",not_selected_for_recovery:"未选择拟合",excluded_noise_off_reference:"排除：无噪声槽位",backend_not_admitted:"后端未获准",insufficient_fit_pixels:"拟合像素不足"
 },
 en: {
  title:"Native spectra · Physical recovery",subtitle:"Frozen results / native pixels / paired arms / SI exports",
  workbench:"Simulation workbench",datasets:"Observation browser",notice:"Development simulation, not experimental diagnosis or a blind benchmark. No simulation or fitting is run here. The last two fixed-shape parameters are declared constants, not recovered quantities.",
  loading:"Checking sources and reading frozen results…",run:"Recovery run",profile:"Instrument",filter:"Slot view",requested:"Requested fits",all:"All retained slots",quality:"Boundary / start disagreement",sample:"Observation (global index)",window:"Wavelength range",fitWindow:"Fit domain 650–950 nm",fullWindow:"Full native range",lineWindow:"Local 750–753 nm",quantity:"Y quantity",counts:"Counts",rate:"Count rate / counts s⁻¹",
  spectrum:"Observed and fitted spectra",observed:"Simulated observation",joint:"Joint six parameters",fixed:"Fixed shapes / four parameters",maskLegend:"Grey: outside fit domain or feature mask",nativeCaption:"Steps follow native pixel edges without resampling. Full-range predictions may be shown, but fitting only used geometry ∩ original feature mask. Missing predictions are not zero-filled.",
  residual:"Weighted residual (prediction − observation) / σ",residualCaption:"Only fit-mask pixels with finite observation/prediction and positive finite σ are displayed. Out-of-domain and missing values remain absent; count-rate display does not change this dimensionless residual.",
  spectrumExport:"Export selected native pixels CSV",qualityTitle:"Quality and fit records",qualityCaption:"Status, boundary flag and start disagreement are separate. χ² is the conditional WLS objective with saved σ. Convergence does not imply accuracy; a boundary solution is not unconstrained diagnosis.",
  parameters:"Parameters and simulated targets (SI)",parameterCaption:"T_exc is excitation, not electron temperature. N_upper is an effective upper-level column, not electron density. Intrinsic width is Gaussian σ, not FWHM. The final two fixed-shape entries are fixed constants.",
  attempts:"Saved multistart attempts",attemptCaption:"Starts came only from declared bounds. Expand for original logs: the first four optimizer coordinates are natural logs of SI quantities, with log(T_exc / 1 K), not log(eV). This page never starts an optimizer.",
  aggregate:"Frozen development comparison",metricScope:"Aggregation scope",allScope:"All requested (equal physical-group weight)",metricCaption:"Score = mean of six target RMSE / training-group weighted SD; lower is better, not accuracy. Only 3 viewed test groups are present. Native fits use more pixels and declared parameter support, so this is not a purely algorithmic comparison. Failed requested slots stay in denominators; two fixed-shape targets are not estimates.",
  figures:"Show frozen error figures",downloads:"Bound artifacts and exports",parameterExport:"Export SI CSV for every arm / slot / target",footer:"Read-only loopback service; native inputs, masks, predictions, failure/nonselected statuses and source hashes retained. Later observation adapters do not need simulated targets as fit inputs.",
  slots:"Observation slots",armSlots:"Arm slots",fitted:"Requested observations",attemptCount:"Saved starts",exposure:"Exposure / s",fitPixels:"Fit pixels",status:"Status",boundary:"Boundary",disagreement:"Start disagreement",yes:"Yes",no:"No",na:"Not executed / missing",chi:"Saved χ²",replayChi:"Residual χ²",starts:"Successful starts",separation:"Max scaled separation",true:"Simulated target",estimated:"Estimated",fixedTag:"Fixed",parameter:"Parameter",unit:"Unit",method:"Method",coverage:"Finite / requested",score:"Normalized score",Terror:"T_exc RMSE / K",widthError:"Intrinsic σ RMSE / pm",noRows:"No observation in this filter; switch to all retained slots.",language:"中文",group:"Physical group",source:"Source batch / original index",split:"Frozen split",identity:"Frozen manifest hash",attemptLabel:"Start",errorPrefix:"Read stopped: ",
  converged:"Converged",boundary_limited:"Boundary limited",inconsistent_solutions:"Start disagreement",not_selected_for_recovery:"Not selected",excluded_noise_off_reference:"Excluded: noise-off slot",backend_not_admitted:"Backend not admitted",insufficient_fit_pixels:"Insufficient fit pixels"
 }
};
const t = key => words[language][key] || key;
const $ = id => document.getElementById(id);
document.querySelectorAll("[data-i18n]").forEach(e => { e.textContent = t(e.dataset.i18n); });
$("language").textContent = t("language"); $("language").href = `/index.${language === "en" ? "zh" : "en"}.html`;
let run = null, selected = null, alias = null, requestId = 0;
const armTitle = arm => t(arm === "joint_shapes" ? "joint" : "fixed");
const armEntries = sample => run.arms.map(arm => [arm, sample.arms[arm]]);
const num = value => value === null || value === undefined || !Number.isFinite(value) ? "—" : value === 0 ? "0" : Math.abs(value) >= 1e5 || Math.abs(value) < 1e-3 ? value.toExponential(5) : value.toPrecision(7);
const flag = value => value === null || value === undefined ? "—" : t(value ? "yes" : "no");
const option = (value, label) => { const el = document.createElement("option"); el.value = value; el.textContent = label; return el; };
function table(id, headers, rows) {
 const el = $(id); el.replaceChildren(); const head = document.createElement("thead"), hr = document.createElement("tr");
 headers.forEach(s => { const th = document.createElement("th"); th.textContent = s; hr.append(th); }); head.append(hr); el.append(head);
 const body = document.createElement("tbody"); rows.forEach(values => { const tr = document.createElement("tr"); values.forEach(value => { const td = document.createElement("td"); if(value instanceof Node) td.append(value); else td.textContent = String(value); tr.append(td); }); body.append(tr); }); el.append(body);
}
function status(record) { const span = document.createElement("span"); span.textContent = t(record.status); span.className = record.best_on_boundary || record.inconsistent_solutions ? "flag" : record.status === "converged" ? "good" : ""; return span; }
function fail(error) { $("error").hidden = false; $("error").textContent = t("errorPrefix") + error.message; $("loading").hidden = true; $("details").hidden = true; $("aggregate").hidden = true; $("artifacts").hidden = true; selected = null; }
async function fetchJSON(path) { const response = await fetch(path, {cache:"no-store"}); const value = await response.json(); if(!response.ok) throw new Error(value.error || `HTTP ${response.status}`); return value; }
function metricTable() {
 if(!run) return; const scope = $("metricScope").value;
 const rows = Object.entries(run.comparison_metrics).map(([name, record]) => {
  const m = scope === "all" ? record.all_requested : record.by_profile[scope];
  const label = name.startsWith("physical_") ? armTitle(name.slice(9)) : name;
  return [label, `${record.finite_prediction_count} / ${record.requested_count}`, `${m.sample_count} / ${m.group_count}`, num(m.score), num(m.rmse_SI?.[0]), num(m.rmse_SI?.[2] === null ? null : m.rmse_SI?.[2] * 1e12)];
 });
 table("metrics", [t("method"), t("coverage") + " (all)", t("fitted") + " / " + t("group"), t("score"), t("Terror"), t("widthError")], rows);
}
async function loadRun() {
 try {
  const token = ++requestId; selected = null; $("details").hidden = true; $("error").hidden = true; $("loading").hidden = false;
  const name = $("run").value, next = await fetchJSON(`/api/runs/${encodeURIComponent(name)}`); if(token !== requestId) return; run = next; alias = name;
  $("summary").textContent = `${t("slots")}: ${run.observation_slot_count} · ${t("armSlots")}: ${run.arm_slot_count} · ${t("fitted")}: ${run.requested_observation_count} · ${t("attemptCount")}: ${run.optimizer_attempt_count}`;
  $("profile").replaceChildren(...run.profiles.map(p => option(p.profile_id, `${p.profile_id} · ${p.pixel_count} pixels`)));
  $("metricScope").replaceChildren(option("all", t("allScope")), ...run.profiles.map(p => option(p.profile_id, p.profile_id)));
  $("aggregate").hidden = false; $("artifacts").hidden = false; metricTable();
  $("parameterExport").href = `/exports/${encodeURIComponent(alias)}/parameters.csv`;
  $("downloads").replaceChildren(...run.downloads.map(path => { const li = document.createElement("li"), link = document.createElement("a"); link.textContent = path; link.href = `/downloads/${encodeURIComponent(alias)}/${path.split("/").map(encodeURIComponent).join("/")}`; li.append(link); return li; }));
  $("hash").textContent = `${t("identity")}: ${run.manifest_sha256}`;
  $("comparisonFigure").src = `/figures/${encodeURIComponent(alias)}/target-comparison.png`; $("parityFigure").src = `/figures/${encodeURIComponent(alias)}/physical-parity.png`;
  await filterSamples();
 } catch(error) { fail(error); }
}
async function filterSamples() {
 if(!run) return;
 const rows = run.observations.filter(r => r.profile_id === $("profile").value && ($("filter").value === "all" || ($("filter").value === "quality" ? r.best_on_boundary || r.inconsistent_solutions || Object.values(r.arm_statuses).some(s => s === "boundary_limited" || s === "inconsistent_solutions") : r.recovery_requested)));
 $("sample").replaceChildren(...rows.map(r => option(String(r.global_sample_index), `#${r.global_sample_index} · ${r.case_id} · ${Object.entries(r.arm_statuses).map(([arm,s]) => `${armTitle(arm)}: ${t(s)}`).join(" / ")}`)));
 if(!rows.length) { ++requestId; selected = null; $("details").hidden = true; $("loading").textContent = t("noRows"); $("loading").hidden = false; return; }
 await loadSample();
}
async function loadSample() {
 try {
  const token = ++requestId; selected = null; $("details").hidden = true; $("loading").textContent = t("loading"); $("loading").hidden = false; $("error").hidden = true;
  const profile = $("profile").value, index = $("sample").value;
  const next = await fetchJSON(`/api/runs/${encodeURIComponent(alias)}/profiles/${encodeURIComponent(profile)}/samples/${index}`); if(token !== requestId) return;
  selected = next; $("details").hidden = false; $("loading").hidden = true; $("spectrumExport").href = `/exports/runs/${encodeURIComponent(alias)}/profiles/${encodeURIComponent(profile)}/samples/${index}.csv`;
  const r = selected.record;
  $("identity").textContent = `#${r.global_sample_index} · ${r.profile_id} · ${t("source")}: ${r.source_dataset_index} / ${r.source_sample_index} · ${t("split")}: ${r.frozen_split} · ${t("exposure")}: ${num(selected.exposure_s)} · ${t("group")}: ${r.source_physical_group} · duplicate: ${r.cross_source_duplicate_of_global_index ?? r.duplicate_of_sample_index ?? "—"}`;
 table("quality", [t("method"), t("status"), t("fitPixels"), t("chi"), t("replayChi"), t("starts"), t("boundary"), t("disagreement"), t("separation")], armEntries(selected).map(([arm,a]) => [armTitle(arm), status(a.record), a.record.fit_pixel_count ?? "—", num(a.record.data_chi_square), num(a.displayed_data_chi_square), `${a.record.successful_attempts ?? 0} / ${a.attempts.length}`, flag(a.record.best_on_boundary), flag(a.record.inconsistent_solutions), num(a.record.maximum_scaled_solution_separation)]));
  table("parameters", [t("parameter"), t("unit"), t("true"), ...run.arms.map(armTitle), language === "zh" ? "声明下界" : "Declared lower bound", language === "zh" ? "声明上界" : "Declared upper bound"], selected.target_names.map((name,i) => [name, selected.target_units[i], num(selected.targets_SI[i]), ...armEntries(selected).map(([,a]) => {
   const best = a.attempts.find(x => x.attempt_index === a.record.best_attempt_index), active = best?.active_bounds?.[i];
   const boundTag = active === -1 ? (language === "zh" ? "下界" : "lower bound") : active === 1 ? (language === "zh" ? "上界" : "upper bound") : "";
   return `${num(a.record.estimated_physical?.[i])}${a.parameter_is_fixed[i] ? ` (${t("fixedTag")})` : boundTag ? ` (${boundTag})` : ""}`;
  }), num(run.config.lower_parameters_SI[i]), num(run.config.upper_parameters_SI[i])]));
  $("attempts").replaceChildren(...Object.entries(selected.arms).map(([arm,a]) => { const container = document.createElement("div"), label = document.createElement("p"); label.textContent = armTitle(arm); container.append(label); if(!a.attempts.length) { const p = document.createElement("p"); p.textContent = t("na"); container.append(p); } a.attempts.forEach(attempt => { const detail = document.createElement("details"), summary = document.createElement("summary"), pre = document.createElement("pre"); summary.textContent = `${t("attemptLabel")} ${attempt.attempt_index} · ${attempt.status} · χ² ${num(attempt.data_chi_square)}${attempt.attempt_index === a.record.best_attempt_index ? " · best" : ""}`; pre.textContent = JSON.stringify(attempt, null, 2); detail.append(summary, pre); container.append(detail); }); return container; }));
  draw();
 } catch(error) { fail(error); }
}
function plot(id, series, residual) {
 const canvas = $(id), rect = canvas.getBoundingClientRect(), dpr = window.devicePixelRatio || 1; if(rect.width < 1) return;
 canvas.width = Math.round(rect.width * dpr); canvas.height = Math.round(rect.height * dpr); const ctx = canvas.getContext("2d"); ctx.scale(dpr,dpr);
 const W = rect.width, H = rect.height, left = 76, right = 18, top = 28, bottom = 42, edges = selected.pixel_edges_m.map(x => x * 1e9);
 let lo = edges[0], hi = edges[edges.length-1]; if($("window").value === "fit") {lo=650;hi=950;} if($("window").value === "line") {lo=750;hi=753;}
 lo = Math.max(lo, edges[0]); hi = Math.min(hi, edges[edges.length-1]);
 const indices = selected.pixel_centers_m.map((_,i) => i).filter(i => edges[i+1] > lo && edges[i] < hi);
 const values = series.flatMap(s => indices.map(i => s.values[i]).filter(v => v !== null && Number.isFinite(v)));
 let low = values.length ? Math.min(...values) : -1, high = values.length ? Math.max(...values) : 1;
 if(residual) { const peak=Math.max(Math.abs(low),Math.abs(high),1); low=-peak;high=peak; } if(low===high) {low-=1;high+=1;}
 const pad = (high-low)*.06; low-=pad;high+=pad;
 const X = x => left+(x-lo)/(hi-lo)*(W-left-right), Y = y => H-bottom-(y-low)/(high-low)*(H-top-bottom);
 ctx.fillStyle = "white";ctx.fillRect(0,0,W,H);
 ctx.fillStyle="#edf0f5"; indices.forEach(i => { if(!selected.fit_mask[i]) ctx.fillRect(X(Math.max(edges[i],lo)),top,Math.max(1,X(Math.min(edges[i+1],hi))-X(Math.max(edges[i],lo))),H-top-bottom); });
 ctx.font='12px "Segoe UI","Microsoft YaHei",sans-serif';ctx.lineWidth=1;
 for(let k=0;k<=4;k++) {const value=low+(high-low)*k/4,y=Y(value);ctx.strokeStyle="#e1e7ef";ctx.beginPath();ctx.moveTo(left,y);ctx.lineTo(W-right,y);ctx.stroke();ctx.fillStyle="#536479";ctx.textAlign="right";ctx.fillText(Math.abs(value)>=1e4?value.toExponential(1):value.toPrecision(3),left-8,y+4);}
 for(let k=0;k<=5;k++) {const x=lo+(hi-lo)*k/5;ctx.fillStyle="#536479";ctx.textAlign="center";ctx.fillText(x.toFixed(hi-lo<5?2:0),X(x),H-22);}
 ctx.fillStyle="#35465e";ctx.textAlign="left";ctx.fillText(residual?"(fit − obs) / σ [1]":$("quantity").value === "rate"?"counts s⁻¹":"counts",left,16);ctx.textAlign="center";ctx.fillText("Wavelength / nm",(left+W-right)/2,H-4);
 ctx.save();ctx.beginPath();ctx.rect(left,top,W-left-right,H-top-bottom);ctx.clip();
 if(residual) {ctx.strokeStyle="#a5b1c1";ctx.beginPath();ctx.moveTo(left,Y(0));ctx.lineTo(W-right,Y(0));ctx.stroke();}
 series.forEach(s => {ctx.strokeStyle=s.color;ctx.lineWidth=s.width || 1;ctx.setLineDash(s.dash || []);ctx.beginPath();let previous=null;indices.forEach(i => {const v=s.values[i];if(v===null || !Number.isFinite(v)) {previous=null;return;} const a=Math.max(edges[i],lo),b=Math.min(edges[i+1],hi); if(previous===i-1)ctx.lineTo(X(a),Y(v));else ctx.moveTo(X(a),Y(v));ctx.lineTo(X(b),Y(v));previous=i;});ctx.stroke();});
 ctx.setLineDash([]);ctx.fillStyle="#b24933";if(!residual) indices.forEach(i=>{const v=series[0].values[i];if(!selected.feature_mask[i] && v!==null && Number.isFinite(v)){ctx.fillRect(X((edges[i]+edges[i+1])/2)-2,Y(v)-2,4,4);}});
 ctx.restore();ctx.strokeStyle="#aebbcf";ctx.strokeRect(left,top,W-left-right,H-top-bottom);
}
function draw() {
 if(!selected) return;
 const scale = $("quantity").value === "rate" ? 1 / selected.exposure_s : 1;
 const scaled = values => values.map(v => v === null ? null : v * scale);
 const colors = {joint_shapes:"#215db1",fixed_shapes:"#8152a1"};
 plot("spectrum", [{values:scaled(selected.spectra_counts),color:"#637287",width:1},...Object.entries(selected.arms).map(([arm,a])=>({values:scaled(a.predicted_counts),color:colors[arm],width:1.5,dash:arm==="fixed_shapes"?[5,3]:[]}))],false);
 plot("residual", Object.entries(selected.arms).map(([arm,a])=>({values:a.weighted_residual,color:colors[arm],dash:arm==="fixed_shapes"?[5,3]:[]})),true);
}
$("run").addEventListener("change",loadRun);$("profile").addEventListener("change",filterSamples);$("filter").addEventListener("change",filterSamples);$("sample").addEventListener("change",loadSample);$("metricScope").addEventListener("change",metricTable);$("window").addEventListener("change",draw);$("quantity").addEventListener("change",draw);window.addEventListener("resize",draw);
(async()=>{try {const meta=await fetchJSON("/api/meta"); $("run").replaceChildren(...meta.runs.map(r=>option(r.alias,r.run_id))); if(meta.workbench_base_url)$("workbench").href=meta.workbench_base_url; if(meta.dataset_browser_base_url)$("datasets").href=meta.dataset_browser_base_url;await loadRun();}catch(error){fail(error);}})();

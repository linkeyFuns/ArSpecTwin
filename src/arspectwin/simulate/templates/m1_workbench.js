"use strict";
const en = document.documentElement.lang === "en";
const words = {
  "instrument-select":["模拟仪器配置","Simulation instrument profile"],
  "four-axis-link":["四轴模拟对照","Four-axis comparison"],
  title:["M1 本机模拟任务工作台","M1 local simulation workbench"],
  intro:["配置 → 后台 CPU 正演 → 状态与光谱报告","Configure → background CPU forward model → status and spectral report"],
  library:["保存结果库（200 条）","Saved result library (200 rows)"],
  configure:["提交模拟任务","Submit a simulation job"],
  relative:["倍数相对于来源绑定的 control 基准；每次同时保留基准与请求工况。形状参数留空沿用基准。","Factors are relative to the source-bound control. Each job retains both reference and requested case. Blank shape fields inherit the reference."],
  submit:["提交并运行 CPU 模拟","Submit and run CPU simulation"],
  bounds:["范围是本机接口的模拟操作限制，不是实验分布。温度为激发温度，非电子温度。","Bounds are interface operating limits, not experimental distributions. Temperature is excitation temperature, not electron temperature."],
  jobs:["任务记录","Job records"],refresh:["刷新","Refresh"],state:["任务状态与质量","Job status and quality"],
  queued:["已排队","Queued"],running:["CPU 运行中","CPU running"],terminal:["完成／失败","Completed / failed"],
  completed:["执行完成","Execution completed"],failed:["执行失败，记录保留","Execution failed; record retained"],
  inspection_failed:["记录完整性检查失败","Record integrity check failed"],
  nojob:["选择任务或提交新请求","Select a job or submit a request"],
  spectrum:["已保存像素光谱","Saved pixel spectra"],
  saved:["直接读取任务 NPZ。连线只连接相邻原像素，不进行拟合、插值或归一化。","Read directly from the job NPZ. Lines connect adjacent original pixels only; no fitting, interpolation or normalization."],
  case:["工况","Case"],observation:["观测","Observation"],window:["显示波段","Display window"],
  overview:["650–950 nm 总览","650–950 nm overview"],focus:["749.5–752.5 nm 局部","749.5–752.5 nm detail"],
  ideal:["蓝线：CPU 理想计数","Blue: CPU ideal counts"],observed:["棕点：保存观测","Brown: saved observation"],
  masked:["红叉：不可用像素","Red ×: unusable pixels"],waiting:["任务完成后载入光谱","Spectra load after job completion"],
  scope:["仅限本机访问 · 单个 CPU 执行器 · 不自动重跑历史任务 · 工况 QC 与任务完成分开记录 · 本步不训练模型","Loopback only · One CPU worker · No automatic historical reruns · Case QC is separate from workflow completion · No model training"],
  busy:["当前 CPU 任务尚未结束，请等待；状态查询仍可用。","The CPU worker is busy. Status inspection remains available."],
  ready:["接口就绪，任务在后台执行。","Ready; jobs execute in the background."],
  submitting:["正在冻结请求与来源…","Freezing request and sources…"],
  off:["噪声关闭","Noise off"],noise:["含噪重复","Noisy draw"],reference:["固定基准","Fixed reference"],requested:["请求工况","Requested case"],
  report:["光谱报告","Spectrum report"],npz:["计数 NPZ","Counts NPZ"],request:["冻结请求","Frozen request"],record:["状态记录","State record"],
  empty:["尚无本机页面任务。","No workbench jobs yet."],
  prediction:["保存模型预测与六参数对照","Frozen-model inference and six-parameter comparison"],
  predict:["运行保存模型预测（不训练）","Run saved-model inference (no training)"],
  "prediction-note":["复用任务计数、曝光与掩码；首次加载会检查六个模型及其来源。预测独立保存，不改变模拟任务。","Reuse job counts, exposure and masks. Initial loading checks all six models and their sources. Predictions are stored independently without changing the simulation job."],
  "prediction-idle":["尚未请求预测。任务完成后可运行一次。","Inference not requested. Run once after simulation completion."],
  "prediction-running":["预测执行中：加载并检查冻结模型，再计算估计。","Inference running: check/load frozen models, then compute estimates."],
  "prediction-completed":["预测完成：可切换模型、工况与观测查看。","Inference completed: switch model, case and observation."],
  model:["保存模型","Saved model"],parameter:["参数","Parameter"],unit:["SI 单位","SI unit"],
  configured:["配置真值","Configured truth"],estimate:["模型估计","Model estimate"],difference:["估计 − 真值","Estimate − truth"],
  "parameter-scope":["真值只用于预测后的展示。激发温度不等于电子温度；柱密度为模型上能级有效尺度，不是总气体密度；高斯宽度不直接等同气体温度。QC 不是误差条，单任务对照不用于选模。","Truth is displayed only after inference. Excitation temperature is not electron temperature; the column is an effective upper-level model scale, not total gas density. Gaussian width is not automatically gas temperature. QC is not uncertainty; a single job does not select a model."],
  predicted:["已预测","Predicted"],predicted_with_warnings:["已预测，含告警","Predicted with warnings"],
  predicted_nonphysical:["估计违反物理约束，未截断","Nonphysical estimate retained without clipping"],
  excluded_source:["保留但不预测","Retained, excluded from inference"],
  "batch-plan":["批次计划","Batch plan"],
  "batch-note":["复制当前工况加入批次，最多 6 个；固定基准自动加入。种子与含噪重复数采用提交时表单值，作用于整批。加入后修改表单不会修改已加入工况。","Copy the current case into a batch, up to six; a fixed reference is added automatically. Seed and noisy repeats at submission apply to the whole batch. Later form edits do not change queued draft cases."],
  "add-case":["将当前工况加入批次","Add current case to batch"],
  "submit-batch":["提交整个批次","Submit whole batch"],"clear-batch":["清空草稿","Clear draft"],remove:["移除草稿工况","Remove draft case"],
  "batch-empty":["批次草稿为空。","Batch draft is empty."],
  "batch-duplicate":["该工况已在草稿中，请调整参数后再加入。","This case is already in the draft; change its parameters before adding."],
  "batch-summary":["逐工况质量与偏差汇总","Per-case quality and error summary"],
  "summary-waiting":["批次完成后载入独立汇总；单工况历史任务没有自动汇总。","Independent summaries load after a batch completes; historical single-case jobs are not automatically summarized."],
  "summary-note":["偏差按上方保存模型及此处参数显示，使用 SI 单位。失败、排除与非物理槽位保留，但不进入偏差统计；n=1 时 RMSE 只是一次绝对偏差，不是误差条。","Errors use the saved model above and target selected here, in SI units. Failed, excluded and nonphysical slots are retained but not averaged; for n=1, RMSE is a single absolute error, not uncertainty."],
  "summary-target":["汇总参数","Summary target"],"exposure-s":["曝光 / s","Exposure / s"],
  "recorded-planned":["记录 / 计划槽位","Recorded / planned slots"],"metric-n":["偏差样本数 n","Metric rows n"],
  "mean-error":["平均估计 − 真值","Mean estimate − truth"],warnings:["告警行数","Warning rows"],
  "scan-plan":["单参数扫描预设","One-factor scan presets"],
  "scan-note":["单独扫描一个参数，其余倍数固定为 1，形状沿用基准；不采用下方手动工况或批次草稿。只采用表单的种子与重复数。","Scan one factor; all others stay at 1 and shape inherits the reference. Manual cases and batch drafts are not used; only the form seed and repeat count apply."],
  "scan-axis":["扫描参数","Scan axis"],"submit-scan":["提交预设扫描","Submit preset scan"],
  "scan-comparison":["多工况理想光谱与谱线窗口响应","Ideal spectra and line-window response across cases"],
  "scan-compare-note":["叠加所有工况的保存 CPU 理想像素；显示波段沿用上方选择。每秒计数只除以各自曝光。窗口求和含背景与暗计数，不是孤立谱线辐亮度；不扣背景、不拟合。","Overlay saved ideal native pixels for every case, using the display window above. Counts/s divides only by each exposure. Window sums include background and dark; they are not isolated line radiance. No background subtraction or fitting."],
  "scan-scale":["纵轴","Vertical scale"],"scan-counts":["原始计数","Raw counts"],"scan-rate":["每秒计数","Counts per second"],
  "scan-line":["谱线窗口中心","Line-window center"],"scan-waiting":["预设扫描完成后载入窗口统计；历史任务不自动补算。","Window diagnostics load after preset scans; historical jobs are not recomputed."],
  "window-counts":["窗口计数和","Window sum / counts"],"window-rate":["窗口计数率 / s⁻¹","Window rate / counts s⁻¹"],"reference-ratio":["相对基准计数率","Rate / ideal reference"],
  "components-title":["源谱线、背景与暗计数分解","Source-line, continuum and dark decomposition"],
  "components-note":["显式复算选定谱线总贡献与源背景，通过同一 CPU 仪器链路，再加一次暗计数。工况与波段沿用上方选择；分解不随含噪观测切换。仅针对饱和、噪声和 ADC 前的线性期望，不从观测拟合或扣背景。","Explicit CPU replay of aggregate selected lines and source continuum, adding dark once. Case/window follow the selectors above; noisy-observation selection does not change components. Linear expectation before saturation/noise/ADC only; no observation background fit or subtraction."],
  decompose:["计算源贡献分解（不拟合）","Compute source components (no fitting)"],
  "components-idle":["尚未请求分解；完成的模拟任务可计算一次。","Not requested; a completed simulation may be decomposed once."],
  "components-running":["CPU 分量传播与闭合检查进行中…","CPU component propagation and closure checks running…"],
  "components-view":["显示分量","Component view"],"components-all":["总谱与全部分量","Total and all components"],"components-background":["仅背景与暗计数（放大）","Continuum and dark only (zoom)"],
  "components-center":["窗口中心 / nm","Window center / nm"],"components-line-rate":["选定谱线 / s⁻¹","Selected lines / counts s⁻¹"],"components-bg-rate":["源背景 / s⁻¹","Continuum / counts s⁻¹"],"components-dark-rate":["暗计数 / s⁻¹","Dark / counts s⁻¹"],"components-fraction":["选定谱线份额","Selected-line fraction"],
  "width-title":["本征线宽与仪器分辨对照","Intrinsic width and instrument-resolution response"],
  "width-note":["只分析完成的纯线宽预设扫描及已保存谱线分量，不再传播或拟合。名义卷积 FWHM 是像素积分前的高斯预算，不是从像素测得的宽度。表格沿用上方谱线窗口中心。","Only completed pure-width preset scans with saved line components; no new propagation or fit. Nominal convolution FWHM is a pre-pixel Gaussian budget, not a pixel-measured width. Tables follow the line-window center above."],
  "analyze-width":["生成线宽分辨对照（不拟合）","Build width response (no fitting)"],
  "width-idle":["尚未请求；须先完成纯线宽扫描及源贡献分解。","Not requested; complete a pure-width scan and source decomposition first."],
  "width-running":["读取保存分量并生成线宽分辨报告…","Reading saved components and building width response…"],
  "width-budget":["名义高斯宽度预算（nm）","Nominal Gaussian width budget (nm)"],
  "width-metrics":["源积分、原生峰值与窗口响应（相对基准）","Source integral, native peak and window response (relative to reference)"],
  "width-sigma":["本征 σ / nm","Intrinsic sigma / nm"],"width-intrinsic":["本征 FWHM / nm","Intrinsic FWHM / nm"],
  "width-ilsf":["假设 ILSF / nm","Assumed ILSF / nm"],"width-nominal":["名义卷积 FWHM / nm","Nominal convolution FWHM / nm"],"width-sampling":["FWHM / 像素宽","FWHM / pixel width"],
  "width-source-ratio":["源谱线积分","Source-line integral"],"width-detector-ratio":["全探测器谱线计数率","Whole-detector line rate"],"width-peak-ratio":["窗口峰值像素率","Window peak-pixel rate"],"width-window-ratio":["窗口谱线计数率","Window line-sum rate"],
  "width-figure-note":["下图固定展示约 751.4652 nm 窗口及全探测器对照；上方表格随选线变化。名义线宽不包含像素积分，也不等于观测 FWHM。","Figure keeps the approximately 751.4652 nm window and whole-detector comparison; tables follow line selection. Nominal width excludes pixel integration and is not observed FWHM."],
};
const scanLabels={temperature:["激发温度","Excitation temperature"],column_density:["上能级柱密度尺度","Upper-column scale"],width:["本征高斯宽度","Intrinsic Gaussian width"],exposure:["曝光","Exposure"]};
const parameterLabels=[["激发温度","Excitation temperature"],["上能级有效柱密度尺度","Effective upper-column scale"],["本征高斯标准差","Intrinsic Gaussian sigma"],["源背景幅度","Source background amplitude"],["响应倾斜","Response tilt"],["背景斜率","Background slope"]];
const labels={temperature_factor:["激发温度倍数 ×","Excitation temperature ×"],column_density_factor:["上能级柱密度尺度 ×","Upper-column scale ×"],width_factor:["本征高斯宽度 ×","Intrinsic Gaussian width ×"],background_amplitude_factor:["源背景幅度 ×","Source background amplitude ×"],exposure_factor:["曝光倍数 ×","Exposure ×"],response_tilt_fraction:["响应倾斜（无量纲）","Response tilt (dimensionless)"],background_slope_fraction:["背景斜率（无量纲）","Background slope (dimensionless)"],noisy_replicates:["每工况含噪重复数","Noisy draws per case"],random_seed:["随机种子","Random seed"]};
const t=key=>(words[key]||[key,key])[en?1:0];
const $=id=>document.getElementById(id);
document.querySelectorAll("[data-text]").forEach(node=>{node.textContent=t(node.dataset.text);});
document.title=t("title")+" | ArSpecTwin";
$("language-link").textContent=en?"中文":"English";
const token=document.querySelector('meta[name="arspec-token"]').content;
const prefix=document.querySelector('meta[name="arspec-prefix"]').content;
let metadata, selected=null, spectra=null, spectrumJob=null, submitting=false, busy=false, timer=null;
let predictions=null, predictionJob=null, selectedState=null, predicting=false;
let draftCases=[], savedSummary=null, summaryKey=null;
let scanResponse=null, scanJob=null;
let componentData=null, componentJob=null, decomposing=false;
let widthData=null, widthJob=null, analyzingWidth=false;
function languageLink(){ $("language-link").href=`${prefix}/index.${en?"zh":"en"}.html${selected?"#"+selected:""}`; }
languageLink();
async function api(path,options={}) {
  const response=await fetch(prefix+path,{cache:"no-store",...options});
  const data=await response.json();
  if(!response.ok)throw new Error(data.error||`HTTP ${response.status}`);
  return data;
}
function admission(message,error=false){$("admission").textContent=message;$("admission").className=error?"error":"";}
function updateButton(){
  $("submit").disabled=!metadata||submitting||busy;
  $("add-case").disabled=!metadata||submitting||busy||draftCases.length>=metadata.batch_max_requested_cases;
  $("submit-batch").disabled=!metadata||submitting||busy||!draftCases.length;
  $("clear-batch").disabled=submitting||busy||!draftCases.length;
  $("submit-scan").disabled=!metadata||metadata.scan_available===false||submitting||busy;
  $("instrument-select").disabled=!metadata||submitting;
  $("predict").disabled=!metadata?.prediction_available||busy||predicting||selectedState?.status!=="completed"||selectedState?.prediction.status!=="not_requested";
  $("decompose").disabled=!metadata?.component_decomposition_available||busy||decomposing||selectedState?.status!=="completed"||selectedState?.components.status!=="not_requested";
  $("analyze-width").disabled=!metadata?.width_response_available||busy||analyzingWidth||selectedState?.status!=="completed"||selectedState?.components.status!=="completed"||selectedState?.web_submission.scan_request?.axis!=="width"||selectedState?.width_response.status!=="not_requested";
}
function fieldForm(){
  const properties=metadata.parameter_schema.properties;
  for(const [name,label] of Object.entries(labels)){
    const wrapper=document.createElement("label"), text=document.createElement("span"), input=document.createElement("input");
    text.textContent=label[en?1:0]; input.id=name;input.name=name;input.type="number";
    const property=properties[name], spec=property.anyOf?property.anyOf.find(p=>p.type!=="null"):property;
    if(spec.minimum!==undefined)input.min=spec.minimum;
    if(spec.maximum!==undefined)input.max=spec.maximum;
    input.step=spec.type==="integer"?"1":"any";
    input.value=metadata.defaults[name]===null?"":metadata.defaults[name];
    input.required=!property.anyOf;
    if(property.anyOf)input.placeholder=en?"inherit reference":"沿用基准";
    wrapper.append(text,input);$("fields").append(wrapper);
  }
}
async function refreshJobs(){
  metadata=await api("/api/meta"); busy=metadata.busy;updateButton();
  $("instrument-select").replaceChildren();
  for(const choice of metadata.instrument_profiles||[]){const option=document.createElement("option");option.value=choice.prefix;option.textContent=choice[en?"label_en":"label_zh"];option.selected=choice.profile_id===metadata.profile_id;$("instrument-select").append(option);}
  const instrument=metadata.instrument;
  $("instrument-context").textContent=instrument?`${instrument.wavelength_bounds_m.map(v=>(v*1e9).toFixed(1)).join("–")} nm · ${instrument.pixel_count} ${en?"pixels":"像素"} · ${en?"pixel width":"像素宽"} ${(instrument.pixel_width_m*1e9).toFixed(5)} nm · ILSF FWHM ${instrument.ilsf_fwhm_m.map(v=>(v*1e9).toFixed(2)).join(" / ")} nm · ${instrument.wavelength_medium}`:(en?"Original source-bound instrument; saved library and models remain in this domain.":"来源绑定的原始仪器；结果库与保存模型仍限定在此配置下。");
  $("instrument-capabilities").textContent=metadata.profile_id!=="reference"?(en?"Declared simulation assumptions, not calibration. Single/batch spectra and four-axis preset scans are enabled. Window ratios use the same instrument's CPU reference; effective pixel edges are recorded. Components and cross-instrument inference are not enabled. Switching clears drafts/selection, not history.":"声明的模拟假设，非标定。可运行单工况／批次及四轴预设扫描。窗口比值采用同一仪器 CPU 基准，记录实际像素边界；分量分解与跨仪器反演尚未接入。切换清空草稿和选择，不改变历史。"):"";
  $("comparison-link").hidden=metadata.scan_comparison?.status!=="completed";
  $("comparison-link").href=`${prefix}/scan-comparison/index.${en?"en":"zh"}.html`;
  $("library-link").hidden=!metadata.library_available;
  $("library-link").href=`${prefix}/library/index.${en?"en":"zh"}.html`;
  const rows=await api("/api/jobs");$("job-list").replaceChildren();
  if(!rows.length)$("job-list").textContent=t("empty");
  for(const row of rows){
    const button=document.createElement("button");button.type="button";
    button.className=row.job_id===selected?"active":"";
    button.textContent=`${row.job_id}\n${t(row.status)}`;
    button.addEventListener("click",()=>selectJob(row.job_id));$("job-list").append(button);
  }
  if(!submitting)admission(t(busy?"busy":"ready"));
}
function download(job,name,text){
  const link=document.createElement("a");link.href=`${prefix}/jobs/${job}/${name}`;link.textContent=text;
  $("downloads").append(link);
}
async function updateSelected(){
  if(!selected)return;
  const job=selected, state=await api(`/api/jobs/${job}`);
  if(selected!==job)return;
  selectedState=state;
  $("job-state").textContent=t(state.status)+(state.duration_s===null?"":` · ${state.duration_s.toFixed(2)} s`);
  $("job-id").textContent=job;
  $("error").textContent=state.error?`${state.error.type||"Error"}: ${state.error.message}`:(state.dispatch_error||"");
  $("qc").textContent=state.result?JSON.stringify({case_status_counts:state.result.case_status_counts,sample_status_counts:state.result.sample_status_counts,case_count:state.result.case_count,sample_count:state.result.sample_count,all_cases_ready:state.result.all_cases_ready},null,2):
    state.history.map(event=>`${event.timestamp_utc}  ${event.status}`).join("\n");
  $("downloads").replaceChildren();$("downloads").hidden=false;
  download(job,"request.yaml",t("request"));download(job,"job.state.json",t("record"));
  if(state.status==="completed"){
    download(job,`outputs/index.${en?"en":"zh"}.html`,t("report"));download(job,"outputs/m1-operating-sweep.npz",t("npz"));
    if(spectrumJob!==job){
      const loaded=await api(`/api/jobs/${job}/spectra`);
      if(selected!==job)return;
      spectra=loaded;spectrumJob=job;fillCases();
    }
  }else{spectra=null;spectrumJob=null;$("case").disabled=true;$("observation").disabled=true;draw();}
  const predictionState=state.prediction;
  $("prediction-state").textContent=predictionState.status==="not_requested"?t("prediction-idle"):
    predictionState.status==="completed"?t("prediction-completed"):
    ["queued","running"].includes(predictionState.status)?t("prediction-running"):
    `${t("failed")} · ${predictionState.error?.message||predictionState.dispatch_error||""}`;
  if(predictionState.status==="completed"){
    download(job,"predictions.v0.1.0/predictions.csv","Prediction CSV");
    download(job,`predictions.v0.1.0/job-predictions.${en?"en":"zh"}.md`,en?"Prediction report":"预测报告");
    download(job,"predictions.v0.1.0/job-predictions.npz","Prediction NPZ");
    if(predictionJob!==job){
      const loaded=await api(`/api/jobs/${job}/predictions`);if(selected!==job)return;
      predictions=loaded;predictionJob=job;$("model").replaceChildren();
      predictions.model_order.forEach(name=>{const option=document.createElement("option");option.value=name;option.textContent=`${name} · ${predictions.resolved_arms[name]||"ridge"}`;$("model").append(option);});
      if(predictions.model_order.includes("old_branch"))$("model").value="old_branch";
      $("model").disabled=false;
    }
  }else{predictions=null;predictionJob=null;$("model").disabled=true;}
  drawPrediction();
  const summaryStates=state.summaries;
  const phase=summaryStates.prediction.status==="completed"?"prediction":summaryStates.simulation.status==="completed"?"simulation":null;
  if(phase){
    const key=job+":"+phase;
    if(summaryKey!==key){const loaded=await api(`/api/jobs/${job}/summary`);if(selected!==job)return;savedSummary=loaded;summaryKey=key;}
    $("summary-status").textContent=`${en?"Saved summary":"已保存汇总"}: ${savedSummary.summary_phase} · ${savedSummary.case_count} ${en?"cases":"工况"} · ${savedSummary.recorded_sample_count} / ${savedSummary.expected_sample_count} ${en?"slots":"槽位"} · prediction: ${savedSummary.prediction_status}`;
    const directory=savedSummary.summary_directory;
    download(job,`${directory}/cases.csv`,en?"Case summary CSV":"工况汇总 CSV");
    download(job,`${directory}/metrics.csv`,en?"Error metrics CSV":"偏差统计 CSV");
    download(job,`${directory}/job-summary.${en?"en":"zh"}.md`,en?"Batch report":"批次报告");
  }else{savedSummary=null;summaryKey=null;$("summary-status").textContent=t("summary-waiting");}
  for(const [phase,record] of Object.entries(summaryStates)){
    if(record.status==="failed")$("summary-status").textContent+=` · ${phase} summary failed: ${record.error?.message||""}`;
  }
  drawSummary();
  const responseState=state.scan_response;
  if(responseState.status==="completed"){
    if(scanJob!==job){
      const loaded=await api(`/api/jobs/${job}/scan-response`);if(selected!==job)return;
      scanResponse=loaded;scanJob=job;$("scan-line").replaceChildren();
      scanResponse.records.filter(r=>r.kind==="cpu_ideal"&&r.case_id==="reference").forEach(r=>{
        const option=document.createElement("option");option.value=r.line_index;option.textContent=`${(r.wavelength_m*1e9).toFixed(4)} nm (${scanResponse.wavelength_medium})`;$("scan-line").append(option);
      });
      const focus=scanResponse.records.find(r=>r.kind==="cpu_ideal"&&r.case_id==="reference"&&r.wavelength_m>751e-9&&r.wavelength_m<752e-9);if(focus)$("scan-line").value=focus.line_index;
    }
    download(job,"scan-response.v0.1.0/line-windows.csv",en?"Line windows CSV":"谱线窗口 CSV");
    download(job,"scan-response.v0.1.0/scan-comparison.png",en?"Scan comparison figure":"扫描对照图");
    download(job,`scan-response.v0.1.0/scan-response.${en?"en":"zh"}.md`,en?"Scan report":"扫描说明");
  }else{scanResponse=null;scanJob=null;$("scan-line").replaceChildren();}
  $("scan-status").textContent=responseState.status==="completed"?`${scanResponse.line_count} ${en?"line windows; half-width":"个谱线窗口；半宽"} ${(scanResponse.core_half_width_m*1e9).toFixed(2)} nm · ${scanResponse.records.length} ${en?"retained slots":"个保留槽位"}`:
    responseState.status==="failed"?`${t("failed")} · ${responseState.error?.message||""}`:t("scan-waiting");
  drawComparison();drawScanRows();
  const componentState=state.components;
  $("components-state").textContent=componentState.status==="not_requested"?t("components-idle"):
    ["queued","running"].includes(componentState.status)?t("components-running"):
    componentState.status==="completed"?`${t("completed")} · ${componentState.duration_s.toFixed(2)} s · ${JSON.stringify(componentState.result.case_status_counts)}`:
    `${t("failed")} · ${componentState.error?.message||componentState.dispatch_error||""}`;
  if(componentState.status==="completed"){
    if(componentJob!==job){const loaded=await api(`/api/jobs/${job}/components`);if(selected!==job)return;componentData=loaded;componentJob=job;}
    download(job,"source-components.v0.1.0/component-windows.csv",en?"Component windows CSV":"分量窗口 CSV");
    download(job,"source-components.v0.1.0/component-cases.csv",en?"Component QC CSV":"分量 QC CSV");
    download(job,"source-components.v0.1.0/components.npz",en?"Component arrays NPZ":"分量数组 NPZ");
    download(job,`source-components.v0.1.0/components.${en?"en":"zh"}.md`,en?"Component report":"分量报告");
    if(componentState.artifacts["source-components.png"])download(job,"source-components.v0.1.0/source-components.png",en?"Component figure":"分量图");
  }else{componentData=null;componentJob=null;}
  drawComponents();
  const widthState=state.width_response;
  $("width-state").textContent=widthState.status==="not_requested"?t("width-idle"):
    ["queued","running"].includes(widthState.status)?t("width-running"):
    widthState.status==="completed"?`${t("completed")} · ${widthState.duration_s.toFixed(2)} s · ${JSON.stringify(widthState.result.case_status_counts)}`:
    `${t("failed")} · ${widthState.error?.message||widthState.dispatch_error||""}`;
  $("width-figure").hidden=true;
  if(widthState.status==="completed"){
    if(widthJob!==job){const loaded=await api(`/api/jobs/${job}/width-response`);if(selected!==job)return;widthData=loaded;widthJob=job;}
    for(const [name,label] of [["width-cases.csv",en?"Width cases CSV":"线宽工况 CSV"],["width-windows.csv",en?"Width windows CSV":"线宽窗口 CSV"],[`width-response.${en?"en":"zh"}.md`,en?"Width response report":"线宽分辨报告"]])download(job,`width-response.v0.1.0/${name}`,label);
    if(widthState.artifacts["width-response.png"]){$("width-figure").src=`${prefix}/jobs/${job}/width-response.v0.1.0/width-response.png`;$("width-figure").hidden=false;download(job,"width-response.v0.1.0/width-response.png",en?"Width response figure":"线宽分辨图");}
  }else{widthData=null;widthJob=null;}
  drawWidthRows();
  await refreshJobs();
  clearTimeout(timer);
  if(selected===job&&(state.worker_active||["queued","running"].includes(state.status)||["queued","running"].includes(predictionState.status)||["queued","running"].includes(componentState.status)||["queued","running"].includes(widthState.status)))timer=setTimeout(()=>updateSelected().catch(showError),2000);
}
function showError(error){admission(error.message,true);$("error").textContent=error.message;}
async function selectJob(job){
  if(!/^web-[0-9a-f]{20}$/.test(job))return;
  clearTimeout(timer);selected=job;location.hash=job;languageLink();
  try{await updateSelected();}catch(error){showError(error);}
}
function fillCases(){
  $("case").replaceChildren();
  spectra.case_records.forEach((row,index)=>{const option=document.createElement("option");option.value=index;option.textContent=`${t(row.case_id)} · ${row.status}`;$("case").append(option);});
  $("case").value="1";$("case").disabled=false;fillObservations();
}
function fillObservations(){
  $("observation").replaceChildren();const ci=Number($("case").value);
  spectra.sample_records.forEach((row,index)=>{if(row.case_index!==ci)return;
    const option=document.createElement("option");option.value=index;
    option.textContent=`${row.noise_mode==="off"?t("off"):t("noise")+" "+row.draw_index} · ${row.status}`;$("observation").append(option);
  });
  if($("observation").options.length>1)$("observation").selectedIndex=1;
  $("observation").disabled=false;draw();drawPrediction();drawComponents();
}
function drawPrediction(){
  $("parameter-rows").replaceChildren();$("prediction-qc").textContent="";
  if(!predictions||predictionJob!==selected||!spectra)return;
  const i=Number($("observation").value),name=$("model").value,j=predictions.model_order.indexOf(name);
  if(j<0||!predictions.configured_truth_SI[i])return;
  const record=predictions.records[name][i],truth=predictions.configured_truth_SI[i],estimate=predictions.predictions_SI[i][j];
  $("prediction-qc").textContent=`${record.sample_id} · ${t(record.status)} · upstream: ${record.upstream_status} · ${record.exclusion_reason||""} ${record.warnings.join("; ")}`;
  const format=value=>typeof value==="number"&&Number.isFinite(value)?value.toPrecision(6):"—";
  truth.forEach((value,k)=>{
    const row=document.createElement("tr"),estimated=estimate[k];
    const delta=typeof value==="number"&&typeof estimated==="number"?estimated-value:null;
    for(const content of [parameterLabels[k][en?1:0],predictions.target_units[k],format(value),format(estimated),format(delta)]){const cell=document.createElement("td");cell.textContent=content;row.append(cell);}
    $("parameter-rows").append(row);
  });
}
function drawSummary(){
  $("summary-rows").replaceChildren();$("summary-target").disabled=!savedSummary;
  if(!savedSummary)return;
  Array.from($("summary-target").options).forEach((option,k)=>{option.textContent=`${parameterLabels[k][en?1:0]} / ${savedSummary.target_units[k]}`;});
  const target=Number($("summary-target").value),name=$("model").value;
  const format=value=>typeof value==="number"&&Number.isFinite(value)?value.toPrecision(6):"—";
  for(const record of savedSummary.case_records){
    const metrics=record.predictions[name],row=document.createElement("tr");
    row.title=JSON.stringify({samples:record.sample_status_counts,predictions:metrics?.status_counts||{}});
    for(const content of [record.case_id,record.status,format(record.exposure_s),`${record.recorded_sample_count} / ${record.expected_sample_count}`,metrics?metrics.metric_row_count:"—",format(metrics?.mean_error_SI[target]),format(metrics?.rmse_SI[target]),metrics?metrics.warning_row_count:"—"]){const cell=document.createElement("td");cell.textContent=content;row.append(cell);}
    $("summary-rows").append(row);
  }
}
function formPayload(){
  const payload={};for(const name of Object.keys(labels)){const value=$(name).value.trim();payload[name]=value===""?null:Number(value);}return payload;
}
function drawDraft(){
  $("batch-cases").replaceChildren();
  if(!draftCases.length)$("batch-cases").textContent=t("batch-empty");
  draftCases.forEach((record,index)=>{
    const item=document.createElement("details"),heading=document.createElement("summary"),values=document.createElement("p"),remove=document.createElement("button");
    heading.textContent=`case_${String(index+1).padStart(3,"0")} · T_exc × ${record.temperature_factor} · ${en?"exposure":"曝光"} × ${record.exposure_factor}`;
    values.className="case-values";values.textContent=Object.entries(record).map(([name,value])=>`${labels[name][en?1:0]}: ${value===null?(en?"inherit":"沿用基准"):value}`).join("\n");
    remove.type="button";remove.className="secondary";remove.textContent=t("remove");remove.disabled=submitting||busy;
    remove.addEventListener("click",()=>{draftCases.splice(index,1);drawDraft();});item.append(heading,values,remove);$("batch-cases").append(item);
  });updateButton();
}
function scanPreview(){
  const axis=$("scan-axis").value,preset=metadata.scan_presets[axis];
  $("scan-preview").textContent=`${scanLabels[axis][en?1:0]} × ${preset.values.join(", ")} + ${en?"fixed reference × 1":"固定基准 × 1"}`;
}
function drawScanRows(){
  $("scan-rows").replaceChildren();$("scan-line").disabled=!scanResponse;
  $("scan-context").textContent=scanResponse?.instrument_profile?`${scanResponse.profile_id} · ${scanLabels[scanResponse.axis][en?1:0]} · ${scanResponse.instrument_profile.pixel_count} ${en?"native pixels; requested half-window":"原生像素；请求窗口半宽"} ${(scanResponse.core_half_width_m*1e9).toFixed(2)} nm · ${en?"Hover rows for actual pixel edges. Window sums include background/dark.":"悬停表格行查看实际像素边界。窗口求和含背景与暗计数。"}`:"";
  if(!scanResponse)return;
  const line=Number($("scan-line").value),format=value=>typeof value==="number"&&Number.isFinite(value)?value.toPrecision(7):"—";
  for(const record of scanResponse.records.filter(r=>r.line_index===line)){
    const row=document.createElement("tr");
    const mode=record.kind==="cpu_ideal"?"CPU ideal":`${record.noise_mode} #${record.draw_index}`;
    for(const content of [record.case_id,mode,record.status,format(record.sum_counts),format(record.rate_counts_s),format(record.reference_rate_ratio)]){const cell=document.createElement("td");cell.textContent=content;row.append(cell);}
    const native=record.native_lower_m!==undefined&&record.native_lower_m!==null?` · native ${(record.native_lower_m*1e9).toFixed(6)}–${(record.native_upper_m*1e9).toFixed(6)} nm · ratio: ${record.ratio_status}`:"";
    row.title=`${record.upstream_status} · ${record.usable_pixel_count}/${record.pixel_count} pixels · ${record.exposure_s} s${native}`;$("scan-rows").append(row);
  }
}
function drawComparison(){
  const canvas=$("scan-spectrum"),ratio=window.devicePixelRatio||1,width=canvas.clientWidth,height=350;
  canvas.width=Math.round(width*ratio);canvas.height=height*ratio;const ctx=canvas.getContext("2d");ctx.scale(ratio,ratio);ctx.fillStyle="white";ctx.fillRect(0,0,width,height);$("scan-legend").replaceChildren();
  if(!spectra)return;
  const colors=["#203244","#14678a","#ad792e","#6c5593","#438067","#b23d4c","#697681"],x=spectra.pixel_centers_m,rate=$("scan-scale").value==="rate";
  const bounds=spectra[$("window").value==="focus"?"focus_wavelength_bounds_m":"plot_wavelength_bounds_m"];
  const indices=x.map((v,i)=>v>=bounds[0]&&v<=bounds[1]?i:-1).filter(i=>i>=0);
  const finite=value=>typeof value==="number"&&Number.isFinite(value);
  let maximum=1,minimum=0;
  const curves=spectra.case_records.map((record,ci)=>{
    const seconds=record.exposure_s,divisor=rate?(finite(seconds)&&seconds>0?seconds:null):1;
    const values=spectra.cpu_expected_counts[ci].map(v=>finite(v)&&divisor!==null?v/divisor:null);
    for(const i of indices){if(finite(values[i])){maximum=Math.max(maximum,values[i]);minimum=Math.min(minimum,values[i]);}}
    const legend=document.createElement("span");legend.style.color=colors[ci];legend.textContent=`${record.case_id} · ${finite(seconds)?Number(seconds.toPrecision(6)):"—"} s · ${record.status}`;$("scan-legend").append(legend);
    return values;
  });maximum*=1.1;
  const left=76,right=16,top=18,bottom=50,pw=width-left-right,ph=height-top-bottom;
  const xp=i=>left+(x[i]-bounds[0])/(bounds[1]-bounds[0])*pw,yp=v=>top+ph*(maximum-v)/(maximum-minimum);
  ctx.font="11px system-ui";ctx.lineWidth=1;ctx.fillStyle="#526879";
  for(let k=0;k<=4;k++){const value=minimum+(maximum-minimum)*k/4,y=yp(value);ctx.strokeStyle="#e3e9ee";ctx.beginPath();ctx.moveTo(left,y);ctx.lineTo(width-right,y);ctx.stroke();ctx.textAlign="right";ctx.fillText(value.toFixed(0),left-7,y+4);const px=left+pw*k/4;ctx.textAlign="center";ctx.fillText(((bounds[0]+(bounds[1]-bounds[0])*k/4)*1e9).toFixed(1),px,height-28);}
  ctx.fillText(en?"Wavelength / nm":"波长 / nm",left+pw/2,height-7);ctx.save();ctx.translate(15,top+ph/2);ctx.rotate(-Math.PI/2);ctx.fillText(rate?(en?"Counts / s":"每秒计数 / s⁻¹"):(en?"Detector counts":"像素计数"),0,0);ctx.restore();
  curves.forEach((values,ci)=>{ctx.strokeStyle=colors[ci];ctx.lineWidth=1.5;ctx.setLineDash(ci===0?[]:ci===1?[7,3]:[2,3]);ctx.beginPath();let previous=-2;for(const i of indices){if(!finite(values[i])){previous=-2;continue;}if(i===previous+1)ctx.lineTo(xp(i),yp(values[i]));else ctx.moveTo(xp(i),yp(values[i]));previous=i;}ctx.stroke();});ctx.setLineDash([]);
}
function drawComponents(){
  $("components-rows").replaceChildren();$("components-legend").replaceChildren();$("components-qc").textContent="";
  const canvas=$("components-spectrum"),ratio=window.devicePixelRatio||1,width=canvas.clientWidth,height=350;
  canvas.width=Math.round(width*ratio);canvas.height=height*ratio;const ctx=canvas.getContext("2d");ctx.scale(ratio,ratio);ctx.fillStyle="white";ctx.fillRect(0,0,width,height);
  if(!componentData||componentJob!==selected||!spectra)return;
  const ci=Number($("case").value),record=componentData.case_records[ci],format=value=>typeof value==="number"&&Number.isFinite(value)?value.toPrecision(6):"—";
  if(!record)return;
  $("components-qc").textContent=`${record.case_id} · ${record.status} · fine closure relative L2: ${format(record.fine_closure?.relative_l2)} · max |Δ|: ${format(record.fine_closure?.maximum_absolute_error_counts)} counts · coarse: ${record.coarse_closure?.passed??"—"} · ${record.error?.message||""}`;
  for(const row of componentData.window_records.filter(r=>r.case_index===ci)){
    const tr=document.createElement("tr");for(const text of [(row.wavelength_m*1e9).toFixed(4),row.status,format(row.line_counts_per_s),format(row.source_background_counts_per_s),format(row.dark_counts_per_s),format(row.selected_lines_fraction)]){const cell=document.createElement("td");cell.textContent=text;tr.append(cell);}$("components-rows").append(tr);
  }
  if(record.status!=="ready")return;
  const a=componentData.arrays,x=a.pixel_centers_m,bounds=componentData[$("window").value==="focus"?"focus_wavelength_bounds_m":"plot_wavelength_bounds_m"],rate=$("components-scale").value==="rate",divisor=rate?record.exposure_s:1;
  const specs=$("components-view").value==="background"?[["source_background_counts","#ad792e",en?"Source continuum":"源背景",[]],["dark_counts","#438067",en?"Dark":"暗计数",[2,3]]]:[["saved_expected_counts","#203244",en?"Saved CPU total":"保存 CPU 总谱",[]],["line_counts","#14678a",en?"All selected lines":"全部选定谱线",[7,3]],["source_background_counts","#ad792e",en?"Source continuum":"源背景",[]],["dark_counts","#438067",en?"Dark":"暗计数",[2,3]]];
  const indices=x.map((v,i)=>v>=bounds[0]&&v<=bounds[1]?i:-1).filter(i=>i>=0),finite=v=>typeof v==="number"&&Number.isFinite(v);
  let maximum=0;for(const [name,color,label] of specs){for(const i of indices){if(finite(a[name][ci][i]))maximum=Math.max(maximum,a[name][ci][i]/divisor);}const legend=document.createElement("span");legend.style.color=color;legend.textContent=label;$("components-legend").append(legend);}maximum=Math.max(maximum*1.12,1e-12);
  const left=76,right=16,top=18,bottom=50,pw=width-left-right,ph=height-top-bottom,xp=i=>left+(x[i]-bounds[0])/(bounds[1]-bounds[0])*pw,yp=v=>top+ph*(1-v/maximum);
  ctx.font="11px system-ui";ctx.lineWidth=1;ctx.fillStyle="#526879";
  for(let k=0;k<=4;k++){const value=maximum*k/4,y=yp(value);ctx.strokeStyle="#e3e9ee";ctx.beginPath();ctx.moveTo(left,y);ctx.lineTo(width-right,y);ctx.stroke();ctx.textAlign="right";ctx.fillText(maximum>=10?value.toFixed(0):value.toPrecision(3),left-7,y+4);ctx.textAlign="center";ctx.fillText(((bounds[0]+(bounds[1]-bounds[0])*k/4)*1e9).toFixed(1),left+pw*k/4,height-28);}
  ctx.fillText(en?"Wavelength / nm":"波长 / nm",left+pw/2,height-7);ctx.save();ctx.translate(15,top+ph/2);ctx.rotate(-Math.PI/2);ctx.fillText(rate?(en?"Counts / s":"每秒计数 / s⁻¹"):(en?"Linear counts":"线性期望计数"),0,0);ctx.restore();
  for(const [name,color,,dash] of specs){ctx.strokeStyle=color;ctx.lineWidth=1.5;ctx.setLineDash(dash);ctx.beginPath();let previous=-2;for(const i of indices){const v=a[name][ci][i];if(!finite(v)){previous=-2;continue;}if(i===previous+1)ctx.lineTo(xp(i),yp(v/divisor));else ctx.moveTo(xp(i),yp(v/divisor));previous=i;}ctx.stroke();}ctx.setLineDash([]);
}
function drawWidthRows(){
  for(const id of ["width-budget-rows","width-metric-rows"])$(id).replaceChildren();
  $("width-context").textContent="";$("width-warning").textContent="";
  if(!widthData||widthJob!==selected)return;
  const line=Number($("scan-line").value),rows=widthData.window_records.filter(r=>r.line_index===line);
  const finite=v=>typeof v==="number"&&Number.isFinite(v),format=v=>finite(v)?v.toPrecision(6):"—",nm=v=>finite(v)?format(v*1e9):"—";
  if(!rows.length)return;
  $("width-context").textContent=`${selected} · ${(rows[0].wavelength_m*1e9).toFixed(4)} nm (${widthData.wavelength_medium}) · ${rows[0].pixel_count} ${en?"native window pixels":"个窗口原生像素"} · ${JSON.stringify(widthData.window_status_counts)}`;
  const append=(id,contents)=>{const tr=document.createElement("tr");for(const content of contents){const td=document.createElement("td");td.textContent=content;tr.append(td);}$(id).append(tr);};
  for(const row of rows){
    const b=row.width_budget,c=widthData.case_records[row.case_index];
    append("width-budget-rows",[row.case_id,nm(b.intrinsic_sigma_m),nm(b.intrinsic_fwhm_m),nm(b.ilsf_fwhm_m),nm(b.nominal_convolved_fwhm_m),format(b.nominal_fwhm_per_pixel)]);
    append("width-metric-rows",[row.case_id,`${c.status} / ${row.status}`,format(c.source_radiance_reference_ratio),format(c.whole_detector_reference_ratio),format(row.peak_reference_ratio),format(row.window_reference_ratio)]);
  }
  const sensitivity=rows.map(r=>r.width_budget.intrinsic_log_width_sensitivity).filter(finite);
  $("width-warning").textContent=rows.some(r=>r.width_budget.warnings.includes("nominal_fwhm_lt_two_pixels"))?
    (en?"Sampling warning: nominal FWHM spans fewer than 2 pixels. This display guard is not an identifiability criterion; no intrinsic width is recovered.":"采样告警：名义 FWHM 不足 2 个像素宽。此展示保护不是可辨识性判据；本报告不恢复本征宽度。"):
    rows.some(r=>r.width_budget.status!=="ready")?(en?"Stationary Gaussian budget is not applicable.":"平移不变高斯预算不适用。"):(en?"No two-pixel display warning; this does not establish recoverability.":"未触发两像素展示告警，也不代表参数可恢复。");
  if(sensitivity.length)$("width-warning").textContent+=` · ${en?"Fixed-ILSF log-width sensitivity":"固定 ILSF 对数线宽响应系数"}: ${format(Math.min(...sensitivity))}–${format(Math.max(...sensitivity))}`;
}
function draw(){
  const canvas=$("spectrum"), ratio=window.devicePixelRatio||1, width=canvas.clientWidth, height=350;
  canvas.width=Math.round(width*ratio);canvas.height=height*ratio;const ctx=canvas.getContext("2d");ctx.scale(ratio,ratio);ctx.fillStyle="white";ctx.fillRect(0,0,width,height);
  if(!spectra){$("spectrum-status").textContent=t("waiting");return;}
  const ci=Number($("case").value), si=Number($("observation").value), x=spectra.pixel_centers_m;
  const ideal=spectra.cpu_expected_counts[ci], counts=spectra.sampled_counts[si], usable=spectra.usable_mask[si];
  const bounds=spectra[$("window").value==="focus"?"focus_wavelength_bounds_m":"plot_wavelength_bounds_m"];
  const indices=x.map((value,index)=>value>=bounds[0]&&value<=bounds[1]?index:-1).filter(index=>index>=0);
  const finite=value=>typeof value==="number"&&Number.isFinite(value);let ymax=1;
  for(const index of indices){if(finite(ideal[index]))ymax=Math.max(ymax,ideal[index]);if(finite(counts[index]))ymax=Math.max(ymax,counts[index]);}ymax*=1.12;
  const left=72,right=16,top=16,bottom=49,pw=width-left-right,ph=height-top-bottom;
  const xp=index=>left+(x[index]-bounds[0])/(bounds[1]-bounds[0])*pw, yp=value=>top+ph*(1-value/ymax);
  ctx.font="11px system-ui";ctx.lineWidth=1;
  for(let tick=0;tick<=4;tick++){const value=ymax*tick/4,y=yp(value);ctx.strokeStyle="#e3e9ee";ctx.beginPath();ctx.moveTo(left,y);ctx.lineTo(width-right,y);ctx.stroke();ctx.fillStyle="#526879";ctx.textAlign="right";ctx.fillText(value.toFixed(0),left-7,y+4);}
  for(let tick=0;tick<=4;tick++){const px=left+pw*tick/4,value=(bounds[0]+(bounds[1]-bounds[0])*tick/4)*1e9;ctx.textAlign="center";ctx.fillText(value.toFixed(1),px,height-28);}
  ctx.fillText(en?"Wavelength / nm":"波长 / nm",left+pw/2,height-7);
  ctx.save();ctx.translate(15,top+ph/2);ctx.rotate(-Math.PI/2);ctx.fillText(en?"Detector counts":"像素计数",0,0);ctx.restore();
  ctx.strokeStyle="#14678a";ctx.lineWidth=1.6;ctx.beginPath();let previous=-2;
  for(const index of indices){if(!finite(ideal[index])){previous=-2;continue;}if(index===previous+1)ctx.lineTo(xp(index),yp(ideal[index]));else ctx.moveTo(xp(index),yp(ideal[index]));previous=index;}ctx.stroke();
  for(const index of indices){if(!finite(counts[index]))continue;const px=xp(index),py=yp(counts[index]);
    if(usable[index]){ctx.fillStyle="#ad792e";ctx.beginPath();ctx.arc(px,py,1.5,0,Math.PI*2);ctx.fill();}
    else{ctx.strokeStyle="#b23d4c";ctx.beginPath();ctx.moveTo(px-2,py-2);ctx.lineTo(px+2,py+2);ctx.moveTo(px-2,py+2);ctx.lineTo(px+2,py-2);ctx.stroke();}
  }
  const record=spectra.sample_records[si], visibleUsable=indices.filter(i=>usable[i]&&finite(counts[i])).length;
  $("spectrum-status").textContent=`${spectra.case_records[ci].case_id} · ${record.noise_mode} · ${record.status} · ${indices.length} ${en?"original pixels; usable":"个原像素；可用"} ${visibleUsable}`;
}
$("job-form").addEventListener("submit",async event=>{
  event.preventDefault();if(submitting||busy)return;submitting=true;updateButton();admission(t("submitting"));
  const payload=formPayload();
  try{const accepted=await api("/api/jobs",{method:"POST",headers:{"Content-Type":"application/json","X-ArSpec-Token":token},body:JSON.stringify(payload)});await selectJob(accepted.job_id);}
  catch(error){showError(error);}finally{submitting=false;updateButton();}
});
$("refresh").addEventListener("click",async()=>{try{await refreshJobs();await updateSelected();}catch(error){showError(error);}});
$("instrument-select").addEventListener("change",()=>{location.href=`${$("instrument-select").value}/index.${en?"en":"zh"}.html`;});
$("add-case").addEventListener("click",()=>{
  if(!$("job-form").reportValidity())return;
  const record=formPayload();delete record.random_seed;delete record.noisy_replicates;
  if(draftCases.some(c=>JSON.stringify(c)===JSON.stringify(record))){admission(t("batch-duplicate"),true);return;}
  draftCases.push(record);drawDraft();
});
$("clear-batch").addEventListener("click",()=>{draftCases=[];drawDraft();});
$("submit-batch").addEventListener("click",async()=>{
  if(submitting||busy||!draftCases.length||!$("job-form").reportValidity())return;
  submitting=true;updateButton();admission(t("submitting"));
  const current=formPayload(),payload={cases:draftCases.map(c=>({...c})),random_seed:current.random_seed,noisy_replicates:current.noisy_replicates};
  try{const accepted=await api("/api/batches",{method:"POST",headers:{"Content-Type":"application/json","X-ArSpec-Token":token},body:JSON.stringify(payload)});draftCases=[];drawDraft();await selectJob(accepted.job_id);}
  catch(error){showError(error);}finally{submitting=false;updateButton();}
});
$("scan-axis").addEventListener("change",scanPreview);
$("submit-scan").addEventListener("click",async()=>{
  if(submitting||busy||!$("random_seed").reportValidity()||!$("noisy_replicates").reportValidity())return;
  submitting=true;updateButton();admission(t("submitting"));
  const payload={axis:$("scan-axis").value,random_seed:Number($("random_seed").value),noisy_replicates:Number($("noisy_replicates").value)};
  try{const accepted=await api("/api/scans",{method:"POST",headers:{"Content-Type":"application/json","X-ArSpec-Token":token},body:JSON.stringify(payload)});await selectJob(accepted.job_id);}
  catch(error){showError(error);}finally{submitting=false;updateButton();}
});
$("scan-scale").addEventListener("change",drawComparison);$("scan-line").addEventListener("change",()=>{drawScanRows();drawWidthRows();});
$("predict").addEventListener("click",async()=>{
  if(!selected||busy||predicting)return;predicting=true;updateButton();
  try{await api(`/api/jobs/${selected}/predict`,{method:"POST",headers:{"Content-Type":"application/json","X-ArSpec-Token":token},body:"{}"});await updateSelected();}
  catch(error){showError(error);}finally{predicting=false;updateButton();}
});
$("decompose").addEventListener("click",async()=>{
  if(!selected||busy||decomposing)return;decomposing=true;updateButton();
  try{await api(`/api/jobs/${selected}/components`,{method:"POST",headers:{"Content-Type":"application/json","X-ArSpec-Token":token},body:"{}"});await updateSelected();}
  catch(error){showError(error);}finally{decomposing=false;updateButton();}
});
$("components-view").addEventListener("change",drawComponents);$("components-scale").addEventListener("change",drawComponents);
$("analyze-width").addEventListener("click",async()=>{
  if(!selected||busy||analyzingWidth)return;analyzingWidth=true;updateButton();
  try{await api(`/api/jobs/${selected}/width-response`,{method:"POST",headers:{"Content-Type":"application/json","X-ArSpec-Token":token},body:"{}"});await updateSelected();}
  catch(error){showError(error);}finally{analyzingWidth=false;updateButton();}
});
$("model").addEventListener("change",()=>{drawPrediction();drawSummary();});
$("summary-target").addEventListener("change",drawSummary);
$("case").addEventListener("change",fillObservations);$("observation").addEventListener("change",()=>{draw();drawPrediction();});$("window").addEventListener("change",()=>{draw();drawComparison();drawComponents();});window.addEventListener("resize",()=>{draw();drawComparison();drawComponents();});
(async()=>{try{await refreshJobs();fieldForm();drawDraft();for(const axis of Object.keys(metadata.scan_presets)){const option=document.createElement("option");option.value=axis;option.textContent=scanLabels[axis][en?1:0];$("scan-axis").append(option);}scanPreview();parameterLabels.forEach((label,k)=>{const option=document.createElement("option");option.value=k;option.textContent=label[en?1:0];$("summary-target").append(option);});draw();drawComparison();if(/^#web-[0-9a-f]{20}$/.test(location.hash))await selectJob(location.hash.slice(1));}catch(error){showError(error);}})();

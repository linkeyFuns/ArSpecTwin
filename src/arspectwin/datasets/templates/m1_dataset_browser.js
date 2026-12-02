"use strict";

const lang = document.documentElement.lang === "en" ? "en" : "zh";
const strings = {
  zh: {
    title: "多仪器模拟数据集", intro: "只读浏览已保存光谱 · 保留原生像素 · 不重新模拟或训练",
    workbench: "返回模拟工作台", dataset: "注册数据集", instrument: "仪器配置", view: "记录视图",
    all: "全部记录（含参考、重复和失败）", eligible: "仅模型可用记录", spectrum: "保存的原生像素光谱",
    sample: "观测记录", scale: "纵轴", counts: "像素计数 / counts", rate: "像素计数率 / counts s⁻¹",
    window: "显示波段", overview: "全探测器波段", argon: "680–880 nm", local: "750–753 nm",
    observed: "原始保存计数", expected: "保存的 CPU 期望", masked: "不可用像素（不隐藏原值）",
    truth: "配置真值（SI，非拟合结果）", parameter: "参数", value: "数值", unit: "单位",
    identity: "观测身份与质量", download: "数据文件下载", provenance: "来源与审核状态",
    inventory: "当前仪器记录索引", row: "全局行号", case: "工况", noise: "噪声模式", exposure: "曝光 / s",
    status: "状态", reason: "资格原因", duplicate: "重复首行", group: "物理组",
    development: "本批为开发数据，不是独立测试集。物理真值相同的跨仪器／跨曝光观测属于同一组；模型可用不等于已训练或已验证泛化。",
    "plot-policy": "按保存像素边界绘制阶梯，不插值、不扣背景、不裁剪负计数。计数率仅除以曝光，不作跨仪器响应校正。",
    "download-note": "下载原保存文件，内容按哈希核对；NPZ 仪器域不混合，清单与索引保留全部记录。",
    footer: "只读数据层 · 不提交任务、不调用旧模型、不自动修复文件 · 温度为激发温度，不是电子温度",
    noRows: "当前筛选没有记录。全部记录仍保存在数据集中。", noCounts: "此槽位没有有限光谱计数；状态与计划真值仍保留。",
    blocked: "读取被阻止，请检查文件状态后重启入口／刷新页面。", loading: "读取保存数据…",
    job: "来源任务", qualification: "模型资格", usable: "可用特征像素", yes: "可用", no: "不可用",
    wavelength: "空气波长 / nm", planned: "仅计划槽位", errors: "上游错误", assumptions: "通用模拟假设，非标定仪器",
    sampled: "已保存", source_failed: "上游失败", sample_failed: "观测失败", saturation_limited: "饱和受限",
    eligibleReason: "可用", noise_off_reference: "无噪参考", duplicate_observation: "确定性重复",
    insufficient_usable_pixels: "可用像素不足", off: "无噪参考", shot_read: "散粒＋读出噪声",
    "excitation_temperature_K": "激发温度（不是电子温度）",
    "total_upper_column_density_m2": "总上能级有效柱密度",
    "intrinsic_gaussian_sigma_m": "本征高斯标准差（不是 FWHM）",
    "source_background_amplitude_W_m2_sr_m": "源背景谱辐亮度幅度",
    "response_tilt_fraction": "响应倾斜", "background_slope_fraction": "背景斜率",
  },
  en: {
    title: "Native instrument datasets", intro: "Read saved spectra · Retain native pixels · No simulation or training",
    workbench: "Simulation workbench", dataset: "Registered dataset", instrument: "Instrument profile", view: "Record view",
    all: "All records (references, duplicates, failures)", eligible: "Model-eligible only", spectrum: "Saved native-pixel spectrum",
    sample: "Observation", scale: "Vertical axis", counts: "Pixel counts / counts", rate: "Pixel rate / counts s⁻¹",
    window: "Display band", overview: "Full detector band", argon: "680–880 nm", local: "750–753 nm",
    observed: "Raw saved counts", expected: "Saved CPU expectation", masked: "Unusable pixels (raw values retained)",
    truth: "Configured SI truth, not fitted estimates", parameter: "Parameter", value: "Value", unit: "Unit",
    identity: "Observation identity and quality", download: "Data downloads", provenance: "Provenance and review",
    inventory: "Current instrument record index", row: "Global row", case: "Case", noise: "Noise mode", exposure: "Exposure / s",
    status: "Status", reason: "Eligibility reason", duplicate: "First duplicate row", group: "Physical group",
    development: "Development data, not an independent test set. Equal physical truth across instruments/exposures shares a group; eligibility does not imply training or validated generalization.",
    "plot-policy": "Steps follow saved pixel edges. No interpolation, background subtraction or clipping of negative counts. Rate divides by exposure only, not cross-instrument response correction.",
    "download-note": "Original saved files, hash-checked. NPZ domains stay separate; manifest and index retain every record.",
    footer: "Read-only data layer · No submissions, old models or automatic repairs · Excitation temperature is not electron temperature",
    noRows: "No records in this view. All slots remain stored in the dataset.", noCounts: "No finite spectral counts in this slot; status and planned truth remain visible.",
    blocked: "Read blocked. Check files, then restart the entry / reload the page.", loading: "Reading saved data…",
    job: "Source job", qualification: "Model eligibility", usable: "Usable feature pixels", yes: "Eligible", no: "Ineligible",
    wavelength: "Air wavelength / nm", planned: "Planned slot only", errors: "Upstream error", assumptions: "Generic simulation assumption, not calibration",
    sampled: "Sampled", source_failed: "Upstream failure", sample_failed: "Observation failure", saturation_limited: "Saturation limited",
    eligibleReason: "Eligible", noise_off_reference: "Noise-off reference", duplicate_observation: "Exact duplicate",
    insufficient_usable_pixels: "Insufficient usable pixels", off: "Noise-off reference", shot_read: "Shot + read noise",
    "excitation_temperature_K": "Excitation temperature (not electron temperature)",
    "total_upper_column_density_m2": "Effective total upper-state column",
    "intrinsic_gaussian_sigma_m": "Intrinsic Gaussian sigma (not FWHM)",
    "source_background_amplitude_W_m2_sr_m": "Source background spectral-radiance amplitude",
    "response_tilt_fraction": "Response tilt", "background_slope_fraction": "Background slope",
  },
};
const t = key => strings[lang][key] || key;
const el = id => document.getElementById(id);
const put = (id, value) => { el(id).textContent = value; };
const fmt = value => value === null || value === undefined ? "—" : Number(value).toPrecision(7);
const reason = value => t(value === "eligible" ? "eligibleReason" : value);
let seq = 0, meta = null, sample = null, rows = [];
const selectedAlias = () => el("dataset-select").value;
const base = () => "/api/datasets/" + encodeURIComponent(selectedAlias());

document.querySelectorAll("[data-text]").forEach(node => { node.textContent = t(node.dataset.text); });
document.title = "ArSpecTwin — " + t("title");
el("language-link").href = "/index." + (lang === "zh" ? "en" : "zh") + ".html";
el("language-link").textContent = lang === "zh" ? "English" : "中文";

function option(select, value, text) {
  const node = document.createElement("option"); node.value = value; node.textContent = text; select.append(node);
}
function cell(tr, text, title) {
  const node = document.createElement("td"); node.textContent = text;
  if (title) node.title = title; tr.append(node); return node;
}
async function get(url) {
  const response = await fetch(url, {cache: "no-store", credentials: "same-origin"});
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || String(response.status));
  return payload;
}
function clearSample() {
  sample = null; el("truth-rows").replaceChildren(); el("sample-details").replaceChildren();
  put("plot-note", ""); draw();
}
function fail(error) {
  meta = null; clearSample(); el("inventory-rows").replaceChildren(); el("downloads").replaceChildren();
  el("provenance").replaceChildren(); put("instrument-context", ""); put("inventory-note", "");
  put("summary", t("blocked")); put("error", error.message);
  for (const id of ["dataset-select", "profile-select", "sample-select"]) el(id).disabled = true;
}
function draw() {
  const canvas = el("spectrum"), ratio = window.devicePixelRatio || 1;
  const width = Math.max(300, canvas.clientWidth), height = 360;
  canvas.width = Math.round(width * ratio); canvas.height = height * ratio;
  const ctx = canvas.getContext("2d"); ctx.scale(ratio, ratio); ctx.clearRect(0, 0, width, height);
  ctx.font = '12px system-ui,"Microsoft YaHei",sans-serif'; ctx.fillStyle = "#596c7d";
  if (!sample) return;
  const edges = sample.pixel_edges_m.map(v => v * 1e9);
  let lower = edges[0], upper = edges[edges.length - 1];
  if (el("window-select").value === "argon") { lower = Math.max(lower, 680); upper = Math.min(upper, 880); }
  if (el("window-select").value === "local") { lower = Math.max(lower, 750); upper = Math.min(upper, 753); }
  const divisor = el("scale-select").value === "rate" ? sample.exposure_s : 1;
  const finite = v => typeof v === "number" && Number.isFinite(v);
  const indices = [], values = [];
  for (let i = 0; i < sample.spectra_counts.length; i++) {
    if (edges[i + 1] > lower && edges[i] < upper) {
      indices.push(i);
      for (const array of [sample.spectra_counts, sample.cpu_expected_counts]) if (finite(array[i])) values.push(array[i] / divisor);
    }
  }
  if (!values.length || upper <= lower) { ctx.fillText(t("noCounts"), 20, 45); return; }
  let minimum = 0, maximum = 0;
  for (const value of values) { minimum = Math.min(minimum, value); maximum = Math.max(maximum, value); }
  const span = Math.max(maximum - minimum, Math.abs(maximum) * 0.05, 1);
  minimum -= span * 0.04; maximum += span * 0.08;
  const left = 78, right = width - 20, top = 20, bottom = height - 55;
  const x = value => left + (value - lower) / (upper - lower) * (right - left);
  const y = value => bottom - (value - minimum) / (maximum - minimum) * (bottom - top);
  ctx.strokeStyle = "#d6dfe7"; ctx.fillStyle = "#596c7d";
  for (let tick = 0; tick <= 4; tick++) {
    const value = minimum + (maximum - minimum) * tick / 4, cy = y(value);
    ctx.beginPath(); ctx.moveTo(left, cy); ctx.lineTo(right, cy); ctx.stroke();
    ctx.textAlign = "right"; ctx.fillText(value.toExponential(1), left - 8, cy + 4);
    const wavelength = lower + (upper - lower) * tick / 4;
    ctx.textAlign = "center"; ctx.fillText(wavelength.toFixed(upper - lower < 10 ? 2 : 0), x(wavelength), bottom + 22);
  }
  ctx.textAlign = "center"; ctx.fillText(t("wavelength"), (left + right) / 2, height - 8);
  ctx.save(); ctx.beginPath(); ctx.rect(left, top, right - left, bottom - top); ctx.clip();
  function steps(array, color, dash) {
    ctx.strokeStyle = color; ctx.lineWidth = 1.1; ctx.setLineDash(dash); ctx.beginPath(); let connected = false;
    for (const i of indices) {
      if (!finite(array[i])) { connected = false; continue; }
      const cy = y(array[i] / divisor), start = x(edges[i]), end = x(edges[i + 1]);
      if (connected) ctx.lineTo(start, cy); else ctx.moveTo(start, cy);
      ctx.lineTo(end, cy); connected = true;
    }
    ctx.stroke(); ctx.setLineDash([]);
  }
  steps(sample.cpu_expected_counts, "#14678a", [5, 3]); steps(sample.spectra_counts, "#ad792e", []);
  ctx.fillStyle = "#b23d4c";
  for (const i of indices) if (!sample.feature_mask[i] && finite(sample.spectra_counts[i])) {
    ctx.beginPath(); ctx.arc(x((edges[i] + edges[i + 1]) / 2), y(sample.spectra_counts[i] / divisor), 2.5, 0, Math.PI * 2); ctx.fill();
  }
  ctx.restore();
}
function detail(key, value, mono = false) {
  const dt = document.createElement("dt"), dd = document.createElement("dd");
  dt.textContent = t(key); dd.textContent = value;
  if (mono) dd.className = "mono"; el("sample-details").append(dt, dd);
}
function renderSample() {
  const r = sample.record;
  el("truth-rows").replaceChildren(); el("sample-details").replaceChildren();
  sample.targets_SI.forEach((value, i) => {
    const tr = document.createElement("tr"); cell(tr, t(sample.target_names[i])); cell(tr, fmt(value)); cell(tr, sample.target_units[i]); el("truth-rows").append(tr);
  });
  detail("row", r.sample_index); detail("job", r.job_id, true); detail("case", r.case_id);
  detail("noise", t(r.noise_mode)); detail("exposure", fmt(sample.exposure_s)); detail("status", t(r.status));
  detail("qualification", t(r.eligible_for_model ? "yes" : "no")); detail("reason", reason(r.eligibility_reason));
  detail("usable", r.usable_feature_count); detail("duplicate", r.duplicate_of_sample_index ?? "—");
  detail("group", r.source_physical_group, true);
  if (r.planned_only) detail("planned", "true");
  const errors = [r.error_message, sample.case.error_message].filter(Boolean);
  if (errors.length) detail("errors", [...new Set(errors)].join("; "));
  put("plot-note", `${t("row")} ${r.sample_index} · ${sample.pixel_centers_m.length} pixels · ${t("status")}: ${t(r.status)} · ${r.usable_feature_count} usable`);
  for (const tr of el("inventory-rows").children) tr.classList.toggle("selected", tr.dataset.index === String(r.sample_index));
  draw();
}
async function loadSample() {
  const ticket = ++seq; clearSample(); put("error", "");
  if (!el("sample-select").value || !meta) { put("plot-note", t("noRows")); return; }
  try {
    const result = await get(base() + "/profiles/" + encodeURIComponent(el("profile-select").value) + "/samples/" + el("sample-select").value);
    if (ticket !== seq) return; sample = result; renderSample();
  } catch (error) { if (ticket === seq) fail(error); }
}
function chooseProfile() {
  if (!meta) return;
  const id = el("profile-select").value, domain = meta.domains.find(d => d.profile_id === id);
  const instrument = domain.instrument, bounds = instrument.wavelength_bounds_m.map(v => fmt(v * 1e9));
  put("instrument-context", `${id} · ${bounds.join("–")} nm · ${instrument.pixel_count} pixels · ${fmt(instrument.pixel_width_m * 1e9)} nm/pixel · ${t("assumptions")}`);
  rows = meta.sample_records.filter(r => r.profile_id === id && (el("eligibility-select").value !== "eligible" || r.eligible_for_model));
  el("sample-select").replaceChildren(); el("inventory-rows").replaceChildren();
  for (const r of rows) {
    option(el("sample-select"), r.sample_index, `#${r.sample_index} · ${r.case_id} · ${t(r.noise_mode)} · ${reason(r.eligibility_reason)}`);
    const tr = document.createElement("tr"); tr.dataset.index = r.sample_index;
    const td = cell(tr, ""), button = document.createElement("button"); button.className = "row-button"; button.type = "button"; button.textContent = r.sample_index;
    button.addEventListener("click", () => { el("sample-select").value = String(r.sample_index); loadSample(); }); td.append(button);
    cell(tr, r.case_id); cell(tr, t(r.noise_mode)); cell(tr, fmt(r.exposure_s)); cell(tr, t(r.status));
    cell(tr, reason(r.eligibility_reason)); cell(tr, r.duplicate_of_sample_index ?? "—");
    cell(tr, r.source_physical_group.slice(0, 18) + "…", r.source_physical_group); el("inventory-rows").append(tr);
  }
  el("sample-select").disabled = rows.length === 0;
  put("inventory-note", `${rows.length} / ${domain.sample_count} ${lang === "zh" ? "条记录显示；筛选不删除存储行。" : "records shown; filtering does not delete stored rows."}`);
  loadSample();
}
function renderMetadata() {
  const summary = lang === "zh"
    ? `${meta.case_count} 个工况 · ${meta.sample_count} 条观测 · ${meta.physical_group_count} 个物理组 · ${meta.eligible_row_count} 条模型可用 · ${meta.duplicate_row_count} 条重复`
    : `${meta.case_count} cases · ${meta.sample_count} observations · ${meta.physical_group_count} physical groups · ${meta.eligible_row_count} eligible · ${meta.duplicate_row_count} duplicates`;
  put("summary", summary); el("profile-select").replaceChildren(); el("downloads").replaceChildren(); el("provenance").replaceChildren();
  for (const domain of meta.domains) option(el("profile-select"), domain.profile_id, domain.profile_id);
  for (const name of meta.downloads) {
    const a = document.createElement("a"); a.href = "/downloads/" + encodeURIComponent(selectedAlias()) + "/" + name.split("/").map(encodeURIComponent).join("/");
    a.textContent = name; a.setAttribute("download", name.split("/").pop()); el("downloads").append(a);
  }
  const sources = new Map();
  for (const job of meta.jobs) for (const source of job.atomic_sources) sources.set(source.source_id, {source, review: job.selection_review_status});
  for (const {source, review} of sources.values()) {
    const p = document.createElement("p"); p.textContent = `${source.source_id} · v${source.source_version} · ${source.access_date}`; el("provenance").append(p);
    const status = document.createElement("p"); status.textContent = `license: ${source.license_status} · ${review}`; el("provenance").append(status);
    const hash = document.createElement("p"); hash.className = "mono"; hash.textContent = source.source_hash; el("provenance").append(hash);
  }
  el("profile-select").disabled = false; chooseProfile();
}
async function loadDataset() {
  const ticket = ++seq; meta = null; clearSample(); put("error", ""); put("summary", t("loading"));
  el("profile-select").disabled = true; el("sample-select").disabled = true;
  el("downloads").replaceChildren(); el("provenance").replaceChildren(); el("inventory-rows").replaceChildren();
  try { const result = await get(base()); if (ticket !== seq) return; meta = result; renderMetadata(); }
  catch (error) { if (ticket === seq) fail(error); }
}
el("dataset-select").addEventListener("change", loadDataset);
el("profile-select").addEventListener("change", chooseProfile);
el("eligibility-select").addEventListener("change", chooseProfile);
el("sample-select").addEventListener("change", loadSample);
el("scale-select").addEventListener("change", loadSample);
el("window-select").addEventListener("change", loadSample);
window.addEventListener("resize", draw);
(async () => {
  try {
    const app = await get("/api/meta");
    for (const dataset of app.datasets) option(el("dataset-select"), dataset.alias, dataset.dataset_id);
    el("dataset-select").disabled = false;
    if (app.workbench_base_url) { el("workbench-link").href = app.workbench_base_url + "/index." + lang + ".html"; el("workbench-link").hidden = false; }
    put("browser-identity", `${app.browser_identity} · ${app.binding_count} file bindings`);
    await loadDataset();
  } catch (error) { fail(error); }
})();

"use strict";
(() => {
  const data = window.AR_SPEC_DATA;
  const zh = document.documentElement.lang === "zh";
  const tr = (cn, en) => zh ? cn : en;
  const el = id => document.getElementById(id);
  document.title = tr("ArSpecTwin · 模拟光谱与模型对照", "ArSpecTwin · Spectra and model comparison");
  if (!data || !data.rows.length) {
    el("row-meta").textContent = tr("没有可显示的保存观测。", "No saved observations available.");
    return;
  }
  const fmt = value => value === null || !Number.isFinite(value) ? "—" :
    (Math.abs(value) !== 0 && (Math.abs(value) < 0.001 || Math.abs(value) >= 1e6)
      ? value.toExponential(5) : value.toPrecision(6));
  const title = [
    tr("激发温度", "Excitation T"), tr("上能级柱密度尺度", "Upper-column scale"),
    tr("本征 Gaussian σ", "Intrinsic Gaussian σ"), tr("源背景幅度", "Source background"),
    tr("响应倾斜", "Response tilt"), tr("背景斜率", "Background slope")
  ];
  const modelNames = {
    old_pixel: tr("旧像素", "Old pixel"), new_pixel: tr("新像素", "New pixel"),
    old_summary: tr("旧摘要", "Old summary"), new_summary: tr("新摘要", "New summary"),
    old_branch: tr("旧联合 / branch_background", "Old selected / branch_background"),
    new_branch: tr("新所选 / base（同新摘要）", "New selected / base (same as new summary)")
  };
  function option(select, value, text) {
    const o = document.createElement("option"); o.value = String(value); o.textContent = text;
    select.append(o);
  }
  function refillCases() {
    el("case").replaceChildren();
    const cases = [...new Set(data.rows.filter(r => r.parent_index === Number(el("batch").value))
      .map(r => r.case_id))];
    for (const c of cases) {
      const row = data.rows.find(r => r.case_id === c);
      option(el("case"), c, `${row.parent_case_id} · ${row.split}`);
    }
    // Start on a novel case when available; reference remains selectable.
    el("case").value = cases.find(c => !data.rows.find(r => r.case_id === c).parent_case_id
      .includes("reference")) || cases[0];
    refillObservations();
  }
  function refillObservations() {
    el("observation").replaceChildren();
    const rows = data.rows.filter(r => r.case_id === el("case").value);
    for (const r of rows) option(el("observation"), r.sample_index,
      r.noise_mode === "off" ? tr("理想参考（排除）", "Ideal reference (excluded)") :
        `${tr("含噪观测", "Noisy observation")} ${r.draw_index}`);
    el("observation").value = String((rows.find(r => r.noise_mode !== "off") || rows[0]).sample_index);
    update();
  }
  function parameterTable(row) {
    const head = document.createElement("tr");
    for (const s of [tr("来源", "Source"), ...title.map((s,i) => `${s} [${data.target_units[i]}]`),
      tr("状态 / 告警", "Status / warnings")]) {
      const th = document.createElement("th"); th.textContent = s; head.append(th);
    }
    el("parameters").tHead.replaceChildren(head);
    const body = el("parameters").tBodies[0]; body.replaceChildren();
    const add = (name, values, status, warnings, truth) => {
      const line = document.createElement("tr"); if (truth) line.className = "truth";
      for (const text of [name, ...values.map(fmt), [status, ...warnings].join(" · ")]) {
        const td = document.createElement("td"); td.textContent = text; line.append(td);
      }
      if (status.startsWith("failed")) line.classList.add("status-failed");
      else if (warnings.length || status === "predicted_nonphysical") line.classList.add("status-warning");
      body.append(line);
    };
    add(tr("模拟配置真值", "Configured simulation truth"), row.truth_SI,
      tr("非实验真值", "Not experimental truth"), [], true);
    data.model_order.forEach((n,j) => add(modelNames[n] || n, row.predictions_SI[j],
      row.statuses[j], row.warnings[j], false));
  }
  function draw(row) {
    const canvas = el("spectrum"), ctx = canvas.getContext("2d");
    const W = canvas.width, H = canvas.height, L = 100, R = 30, T = 26, B = 65;
    const bounds = el("range").value === "focus" ? data.focus_bounds_m : [650e-9,950e-9];
    const selected = data.wavelength_m.map((w,i) => i).filter(i =>
      data.wavelength_m[i] >= bounds[0] && data.wavelength_m[i] <= bounds[1]);
    const finite = selected.filter(i => row.counts[i] !== null && Number.isFinite(row.counts[i]));
    ctx.clearRect(0,0,W,H); ctx.fillStyle = "#fff"; ctx.fillRect(0,0,W,H);
    let low = finite.length ? Math.min(0,...finite.map(i => row.counts[i])) : 0;
    let high = finite.length ? Math.max(0,...finite.map(i => row.counts[i])) : 1;
    if (high === low) high = low + 1;
    const pad = (high-low)*0.07; low -= pad; high += pad;
    const x = i => L + (data.wavelength_m[i]-bounds[0])/(bounds[1]-bounds[0])*(W-L-R);
    const y = v => T + (high-v)/(high-low)*(H-T-B);
    ctx.font = "17px system-ui"; ctx.lineWidth = 1;
    for (let j=0;j<=4;j++) {
      const py = T+j*(H-T-B)/4, value = high-j*(high-low)/4;
      ctx.strokeStyle = "#e1e8ed"; ctx.beginPath(); ctx.moveTo(L,py); ctx.lineTo(W-R,py); ctx.stroke();
      ctx.fillStyle = "#405c6f"; ctx.textAlign = "right";
      ctx.fillText(value.toPrecision(3),L-12,py+6);
      const px=L+j*(W-L-R)/4;
      ctx.textAlign="center";ctx.fillText(((bounds[0]+j*(bounds[1]-bounds[0])/4)*1e9).toFixed(2),px,H-B+28);
    }
    ctx.fillStyle="#243c4f"; ctx.textAlign="center";
    ctx.fillText(tr("波长 / nm（显示换算）", "Wavelength / nm (display conversion)"),W/2,H-12);
    ctx.save();ctx.translate(22,H/2);ctx.rotate(-Math.PI/2);
    ctx.fillText(tr("像素积分计数", "Pixel-integrated counts"),0,0);ctx.restore();
    let previous = null;
    for (const i of finite) {
      const usable = row.feature_mask[i], color = row.saturated_mask[i] ? "#b84540" :
        usable ? "#245575" : "#ab792e";
      ctx.strokeStyle=color;ctx.fillStyle=color;ctx.lineWidth=1.8;
      if (usable && previous !== null && row.feature_mask[previous] &&
          data.pixel_indices[i] === data.pixel_indices[previous]+1) {
        ctx.beginPath();ctx.moveTo(x(previous),y(row.counts[previous]));ctx.lineTo(x(i),y(row.counts[i]));ctx.stroke();
      }
      ctx.beginPath();ctx.arc(x(i),y(row.counts[i]),usable ? 2.1 : 3.1,0,2*Math.PI);ctx.fill();
      previous = i;
    }
    const missing = selected.length-finite.length;
    if (!finite.length) {ctx.fillStyle="#875b26";ctx.fillText(tr("当前范围没有有限计数", "No finite counts in this range"),W/2,H/2);}
    el("plot-note").textContent = tr(
      `当前范围：${selected.length} 个保存像素，${missing} 个非有限计数；相隔的像素窗不连线。`,
      `This range: ${selected.length} saved pixels, ${missing} nonfinite counts; separate pixel windows are not connected.`);
    canvas.setAttribute("aria-label", `${row.case_id}, ${row.noise_mode}, ${finite.length} finite saved pixels`);
  }
  function update() {
    const row = data.rows.find(r => r.sample_index === Number(el("observation").value));
    el("row-meta").textContent = `#${row.sample_index} · ${row.case_id} · ${row.split} · `+
      `${tr("曝光", "Exposure")} ${fmt(row.exposure_s)} s · ${row.sample_status} · `+
      `${row.eligibility_reason} · ${tr("可用像素", "Usable pixels")} ${row.feature_mask.filter(Boolean).length}`;
    parameterTable(row);draw(row);
  }
  for (const b of [...new Set(data.rows.map(r => r.parent_index))])
    option(el("batch"),b,b===0 ? tr("原开发批次", "Original development") : tr(`扩充批次 ${b}`, `Expansion batch ${b}`));
  el("batch").value=String(Math.max(...data.rows.map(r => r.parent_index)));
  el("batch").addEventListener("change",refillCases);
  el("case").addEventListener("change",refillObservations);
  el("observation").addEventListener("change",update);
  el("range").addEventListener("change",update);
  refillCases();
})();

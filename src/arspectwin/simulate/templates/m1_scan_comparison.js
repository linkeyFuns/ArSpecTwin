"use strict";
const en=document.documentElement.lang==="en",lang=en?"en":"zh",$=id=>document.getElementById(id);
const words={
  title:["四轴模拟对照：已保存结果","Four-axis simulation comparison: saved results"],
  intro:["同一基准、同一仪器；比较曝光、激发温度、柱密度与线宽的不同响应。","Same reference and instrument; compare exposure, excitation temperature, column scale and width."],
  workbench:["返回模拟工作台","Simulation workbench"],loading:["读取冻结对照…","Loading frozen comparison…"],
  line:["谱线窗口中心","Line-window center"],scale:["光谱纵轴","Spectrum scale"],rate:["每秒计数","Counts per second"],counts:["原始计数","Raw counts"],
  window:["光谱显示波段","Spectral display window"],focus:["749.5–752.5 nm 局部","749.5–752.5 nm detail"],overview:["650–950 nm 总览","650–950 nm overview"],
  meaning:["曲线连接原生像素，不插值、不拟合。表格的总窗口计数含源背景与暗计数；谱线分量与峰值另列，空值不等于零。","Curves connect native pixels without interpolation or fits. Total windows include continuum/dark; line components and peaks are separate. Missing values are not zeros."],
  figure:["四轴响应图","Four-axis response figure"],csv:["全部窗口 CSV","All-window CSV"],report:["执行说明","Execution note"],manifest:["来源与哈希清单","Sources and hashes"],
  "limits-title":["结果的解释边界","Interpretation limits"],
  limits:["这些是当前 M1 模型与假设仪器的模拟响应，不是实验诊断。激发温度不等于电子温度；上能级有效柱密度尺度不是总气体密度。不同扫描的倍率范围不同，不能据此直接排列参数敏感性。","Responses belong to the current M1 model and assumed instrument, not experimental diagnostics. Excitation temperature is not electron temperature; the effective upper-column scale is not total gas density. Factor ranges differ, so these plots do not directly rank parameter sensitivity."],
  "width-limits":["线宽页的名义 FWHM 是像素积分前的高斯预算，不是测宽结果。采样告警保留，本页不反演本征宽度。没有保存的分量不会自动复算。","Nominal width is a pre-pixel Gaussian budget, not measured FWHM. Sampling warnings remain; no intrinsic width inversion. Missing components are not automatically recomputed."],
  footer:["只读保存结果 · 新正演／抽样／拟合 = 0／0／0 · 失败与 QC 保留","Saved results only · New propagation/draws/fits = 0/0/0 · Failures and QC retained"],
};
const descriptions={
  exposure:["曝光","Exposure","改变积分时间；源谱、仪器响应与形状保持不变。线性期望计数随曝光变化，计数率可作对照；不是含噪样本或饱和观测的普遍不变量。","Changes integration time; source, instrument response and shape fixed. Linear expected counts scale with exposure; compare rates. Not a universal invariant of noisy/saturated observations."],
  temperature:["激发温度","Excitation temperature","改变既有 M1 布居权重；柱密度、线宽、背景与曝光固定。各上能级权重的变化不同，谱线响应不必同向或同比。","Changes existing M1 population weights; column, width, continuum and exposure fixed. Upper-level weights change differently; line responses need not share sign or scale."],
  column_density:["上能级柱密度尺度","Effective upper-column scale","改变选定谱线的有效柱密度尺度；温度、线形、背景与曝光固定。谱线分量随尺度变化，含背景总窗口一般不同比。","Changes selected-line effective column scale; temperature, shape, continuum and exposure fixed. Line contribution scales; background-containing total windows generally do not."],
  width:["本征高斯线宽","Intrinsic Gaussian width","改变归一化源线形宽度；源积分、温度、柱密度与曝光固定。原生峰值可下降而积分不下降，窗口截尾与采样相位仍可能影响有限窗口和。","Changes normalized source width; source integral, temperature, column and exposure fixed. Native peak can fall without loss of integral; truncation and pixel phase can affect finite-window sums."],
};
const t=k=>words[k][en?1:0],finite=v=>typeof v==="number"&&Number.isFinite(v),format=v=>finite(v)?v.toPrecision(6):"—";
const usableCase=c=>["ready","saturation_limited"].includes(c.status);
document.querySelectorAll("[data-text]").forEach(n=>n.textContent=t(n.dataset.text));document.title=t("title")+" | ArSpecTwin";
$("language-link").textContent=en?"中文":"English";$("language-link").href=`index.${en?"zh":"en"}.html`;
$("workbench-link").href=`/index.${lang}.html`;$("report-link").href=`comparison.${lang}.md`;
let data=null;
function drawSpectrum(canvas,s){
  const ratio=window.devicePixelRatio||1,width=canvas.clientWidth,height=220;canvas.width=Math.round(width*ratio);canvas.height=height*ratio;
  const ctx=canvas.getContext("2d");ctx.scale(ratio,ratio);ctx.fillStyle="white";ctx.fillRect(0,0,width,height);
  const x=data.pixel_centers_m,bounds=data.context[$("window").value==="focus"?"focus_wavelength_bounds_m":"plot_wavelength_bounds_m"],rate=$("scale").value==="rate";
  const indices=x.map((v,i)=>v>=bounds[0]&&v<=bounds[1]?i:-1).filter(i=>i>=0);let ymax=1;
  for(let ci=0;ci<3;ci++)if(usableCase(s.case_records[ci]))for(const i of indices){const v=s.cpu_expected_counts[ci][i],seconds=s.case_records[ci].exposure_s;if(finite(v)&&(!rate||finite(seconds)&&seconds>0))ymax=Math.max(ymax,v/(rate?seconds:1));}ymax*=1.1;
  const left=68,right=15,top=14,bottom=42,pw=width-left-right,ph=height-top-bottom,xp=i=>left+(x[i]-bounds[0])/(bounds[1]-bounds[0])*pw,yp=v=>top+ph*(1-v/ymax);
  ctx.font="10px system-ui";ctx.fillStyle="#596c7d";ctx.lineWidth=1;
  for(let tick=0;tick<=3;tick++){const v=ymax*tick/3,y=yp(v);ctx.strokeStyle="#e3e9ee";ctx.beginPath();ctx.moveTo(left,y);ctx.lineTo(width-right,y);ctx.stroke();ctx.textAlign="right";ctx.fillText(v.toFixed(0),left-6,y+4);}
  for(let tick=0;tick<=3;tick++){ctx.textAlign="center";ctx.fillText(((bounds[0]+(bounds[1]-bounds[0])*tick/3)*1e9).toFixed(1),left+pw*tick/3,height-22);}
  ctx.fillText(en?"Wavelength / nm":"波长 / nm",left+pw/2,height-5);ctx.save();ctx.translate(14,top+ph/2);ctx.rotate(-Math.PI/2);ctx.fillText(rate?"counts / s":"counts",0,0);ctx.restore();
  for(let ci=0;ci<3;ci++){
    if(!usableCase(s.case_records[ci]))continue;const seconds=s.case_records[ci].exposure_s;if(rate&&(!finite(seconds)||seconds<=0))continue;
    ctx.strokeStyle=["#203244","#14678a","#ad792e"][ci];ctx.lineWidth=ci===0?1.3:1.7;ctx.setLineDash(ci===0?[4,3]:[]);ctx.beginPath();let previous=-2;
    for(const i of indices){const v=s.cpu_expected_counts[ci][i];if(!finite(v)||data.bad_pixel_mask[i]){previous=-2;continue;}const xx=xp(i),yy=yp(v/(rate?seconds:1));if(i===previous+1)ctx.lineTo(xx,yy);else ctx.moveTo(xx,yy);previous=i;}ctx.stroke();
  }ctx.setLineDash([]);
}
function render(){
  if(!data)return;$("cards").replaceChildren();const li=Number($("line").value);
  for(const s of data.scans){
    const card=document.createElement("section"),h=document.createElement("h2"),desc=document.createElement("p"),job=document.createElement("a"),legend=document.createElement("p"),canvas=document.createElement("canvas");
    h.textContent=descriptions[s.axis][en?1:0];desc.textContent=descriptions[s.axis][en?3:2];desc.className="conditions";
    job.textContent=s.job_id;job.className="mono";job.href=`/index.${lang}.html#${s.job_id}`;
    legend.className="legend";s.case_records.forEach((c,i)=>{const span=document.createElement("span");span.style.color=["#203244","#14678a","#ad792e"][i];span.textContent=`${c.case_id} × ${c.factor} · ${c.exposure_s} s · ${c.status}`;legend.append(span);});
    canvas.setAttribute("role","img");canvas.setAttribute("aria-label",h.textContent+(en?" saved native spectra":"保存的原生光谱"));
    card.append(h,desc,job,legend,canvas);
    const wrapper=document.createElement("div"),table=document.createElement("table"),head=document.createElement("thead"),hr=document.createElement("tr"),body=document.createElement("tbody");wrapper.className="table-scroll";
    const headers=en?["Case / QC","Total window rate / s⁻¹","Total / reference","Line component / reference","Native line peak / reference"]:["工况 / QC","总窗口计数率 / s⁻¹","总窗口 / 基准","谱线分量 / 基准","原生谱线峰值 / 基准"];
    for(const text of headers){const th=document.createElement("th");th.textContent=text;hr.append(th);}head.append(hr);
    const rows=s.records.filter(r=>r.kind==="cpu_ideal"&&r.line_index===li);
    for(const r of rows){const tr=document.createElement("tr");for(const text of [`${r.case_id} / ${s.case_records[r.case_index].status} / ${r.status}`,format(r.rate_counts_s),format(r.reference_rate_ratio),format(r.component_line_reference_ratio),format(r.line_peak_reference_ratio)]){const td=document.createElement("td");td.textContent=text;tr.append(td);}body.append(tr);}
    table.append(head,body);wrapper.append(table);card.append(wrapper);
    const detail=document.createElement("p");detail.className="detail";
    detail.textContent=`${en?"Components":"分量"}: ${s.components_status} · ${en?"Width report":"线宽报告"}: ${s.width_status} · ${en?"Saved observations":"保存观测"}: ${s.recorded_sample_count}`;
    if(rows.some(r=>r.sampling_warnings.length))detail.textContent+=en?" · Sampling warning: nominal FWHM < 2 pixels; not a recoverability test.":" · 采样告警：名义 FWHM < 2 像素宽，不是可恢复性判据。";
    card.append(detail);$("cards").append(card);drawSpectrum(canvas,s);
  }
}
for(const id of ["line","scale","window"])$(id).addEventListener("change",render);window.addEventListener("resize",render);
(async()=>{try{
  const response=await fetch("comparison-data.json",{cache:"no-store"});if(!response.ok)throw new Error(`HTTP ${response.status}`);data=await response.json();
  $("status").textContent=`${en?"Frozen comparison":"冻结对照"} · ${data.case_count} ${en?"cases":"工况"} · ${data.recorded_sample_count} ${en?"saved observations":"条保存观测"} · ${data.window_count} ${en?"retained window slots":"个保留窗口槽位"} · QC ${JSON.stringify(data.case_status_counts)}`;
  $("context").textContent=`${en?"Shared reference":"共同基准"}: ${data.reference_comparison.status} · ${data.context.wavelength_medium} · ${en?"Window half-width":"窗口半宽"}: ${(data.context.core_half_width_m*1e9).toFixed(2)} nm`;
  for(const r of data.context.lines){const option=document.createElement("option");option.value=r.line_index;option.textContent=`${(r.wavelength_m*1e9).toFixed(4)} nm (${data.context.wavelength_medium})`;$("line").append(option);}
  const chosen=data.context.lines.find(r=>Math.abs(r.wavelength_m*1e9-751.4652)<.001)||data.context.lines[0];$("line").value=chosen.line_index;$("line").disabled=false;render();
}catch(error){$("error").textContent=(en?"Unable to load saved comparison: ":"无法读取保存对照：")+error.message;}})();

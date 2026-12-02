# ruff: noqa: E501 -- Embedded frontend text follows the existing asset-module pattern.
"""Bilingual task entry. Browsing is GET-only; execution requires confirmation."""

HTML = """<!doctype html><html lang="zh"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ArSpecTwin · Scenario tasks</title><link rel="stylesheet" href="/app.css">
<script src="/app.js" defer></script></head><body><main>
<header><div><p class="eyebrow">ARSPECTWIN / M1 / SCENARIO TASKS</p><h1 id="title">新场景模拟任务</h1></div>
<div class="actions"><button id="lang" type="button">English</button><button id="refresh" type="button">刷新状态</button></div></header>
<p id="scope" class="scope"></p><p id="message" role="status" aria-live="polite">正在核对来源…</p>
<section><h2 id="comparison-title"></h2><p id="comparison-note"></p><div id="comparisons" class="cards"></div></section>
<section><h2 id="recipe-title"></h2><div class="actions"><select id="recipes" aria-label="Scenario recipe"></select>
<button id="prepare" type="button" disabled>准备新任务</button></div><p id="prepare-note"></p>
<div id="metrics" class="metrics"></div><div class="columns"><div><h3 id="config-title"></h3><div id="configuration"></div></div>
<div><h3 id="budget-title"></h3><div id="budget"></div></div></div></section>
<section><h2 id="tasks-title"></h2><p id="task-note"></p><div id="tasks" class="cards"></div></section>
<section><h2 id="archive-title"></h2><p id="archive-note"></p><div id="archives" class="cards"></div></section>
<footer id="footer"></footer></main></body></html>"""

CSS = """body{margin:0;background:#f3f6fa;color:#26313d;font:15px/1.65 system-ui,"Microsoft YaHei",sans-serif}
main{max-width:1220px;margin:30px auto;padding:0 24px}header{display:flex;justify-content:space-between;gap:20px;align-items:center}
h1{font-size:30px;margin:0}h2{font-size:21px;margin-top:0}h3{font-size:16px}.eyebrow,footer{font-size:12px;color:#617387}
section{background:white;border:1px solid #d8e0e9;border-radius:6px;padding:22px;margin:20px 0}.scope{max-width:1050px}
button,select{font:inherit;padding:8px 14px;border:1px solid #9eb2c9;border-radius:4px;background:#fff;color:#244f83}
button{cursor:pointer}button:disabled{cursor:default;color:#6a7682;background:#edf1f5;border-color:#d8e0e9}
.actions{display:flex;gap:10px;flex-wrap:wrap;align-items:center}.metrics{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:18px 0}
.metric{background:#edf2f8;padding:12px;border-radius:4px}.metric strong{display:block;font-size:25px;color:#244f83}
.columns{display:grid;grid-template-columns:1fr 1fr;gap:28px}.cards{display:grid;gap:14px}.card{border:1px solid #d8e0e9;padding:16px;border-left:4px solid #567da6;border-radius:4px}
.card p{margin:5px 0;overflow-wrap:anywhere}.links{display:flex;gap:16px;flex-wrap:wrap;margin-top:10px}a{color:#244f83}
.figures{display:grid;grid-template-columns:1fr 1fr;gap:20px;margin-top:18px}figure{margin:0}figure img{display:block;width:100%;height:auto;border:1px solid #d8e0e9}figcaption{font-size:13px;margin-top:6px;color:#617387}
table{width:100%;border-collapse:collapse;font-size:13px}td{padding:8px;border-bottom:1px solid #e4e9ef;overflow-wrap:anywhere}
td:first-child{width:62%}th{padding:8px;text-align:left;border-bottom:1px solid #d8e0e9}.result-table td:first-child{width:auto}.table-wrap{overflow-x:auto}details{margin:12px 0}summary{cursor:pointer;color:#244f83}#message{color:#244f83}#message.error{color:#993d32}.muted{color:#617387;font-size:13px}
@media(max-width:760px){header{align-items:flex-start;flex-direction:column}.columns,.figures{grid-template-columns:1fr}.metrics{grid-template-columns:repeat(2,1fr)}}"""

JS = r""""use strict";
(() => {
  const $=id=>document.getElementById(id);
  let lang=location.pathname.includes('.en.')?'en':'zh', data=null, selected=null, working=false, epoch=0, pending=null;
  const words={zh:{title:'新场景模拟任务',refresh:'刷新状态',recipe:'配置与计算预算',prepare:'准备新任务',
    config:'显式源参数（SI）',budget:'最坏计算次数上限',tasks:'本次会话任务',archive:'已保存结果（只读）',
    prepNote:'准备只冻结输入、槽位和预算，不生成光谱；运行是独立按钮。配置由带哈希的文件注册，本页不任意改参。',
    taskNote:'一次只运行一个任务。手动刷新查看检查点；没有自动轮询、重试或恢复。关闭服务会等待已接收的计算结束。',
    archiveNote:'已有结果经过来源与文件完整性核对后开放。报告、图与表保持原文件字节；浏览不重新计算。',
    scope:'M1 名义通用仪器与已选 Ar I 谱线、背景模型；名义显示波段 200–1100 nm，并非全元素连续谱数据库。激发温度不是电子温度；速度标准差不是平均流速或气体温度。',
    footer:'保存的结果不等于所有含噪终点都通过 CPU 检查，也不证明全局最优、置信区间或实验准确度。',
    loading:'正在核对来源…',ready:'来源核对完成；浏览与刷新未启动科学计算。',empty:'尚无任务。先检查预算，再准备。',
    run:'显式运行一次',confirm:'即将执行完整模拟、曝光规划、抽样、双模型反演和报告。确认本次计算？',
    status:'状态',checkpoint:'最近检查点',report:'结果报告',parameters:'SI 参数表',starts:'起点记录',plans:'规划表',manifest:'最终清单',
    savedConfig:'本次保存的源参数（SI）',actualBudget:'实际计算次数 / 预算上限',actual:'实际',ceiling:'上限',item:'项目',duration:'本次运行耗时 / s',
    comparison:'温度 × 速度展宽批量对照（只读）',comparisonNote:'本区读取封存的批量成果；表、图与下载不重新运行模拟或反演。下面的计算次数是原批量实际记录，不是本次浏览新增计算。',
    noComparison:'尚未登记比较报告。',verifiedComparison:'已核对的保存报告',temperature:'源激发温度 / K',velocity:'源速度标准差 / m s⁻¹',
    recoveredT:'无噪声匹配恢复温度 / K',recoveredV:'无噪声匹配恢复速度 / m s⁻¹',draw:'抽样编号',noise:'噪声模式',fitStatus:'拟合状态',
    fitErrors:'匹配速度模型恢复诊断（无噪声与含噪分开）',temperatureError:'温度误差 / K',velocityError:'速度相对误差 / %',endpoint:'终点 CPU 状态',
    pairDetails:'逐观测双模型代价差',costDifference:'χ²（固定波长宽度）− χ²（固定速度宽度）',reference:'图中共同参考曝光 / s',
    comparisonCaveat:'有限含噪抽样。合成误差不是实验准确度；正负代价差不是模型概率。预选off终点CPU核对不涵盖所有含噪终点；T_exc ≠ T_e。',
    figureLabels:['共同曝光原生光谱','匹配恢复误差（区分无噪声/含噪）','双模型代价差（保留负值）','相对参考温度的谱形变化'],
    pointTable:'源点保存结果',control:'对照策略状态（保留）',allFits:'全部模型恢复表 CSV',md:'说明 Markdown',json:'保存汇总 JSON',childReports:'子任务报告',
    savedStates:{ready:'可执行',infeasible_interval:'无解区间',converged:'内点收敛',within_tolerance:'通过既定门限',not_selected:'未预选核对'},
    outcome:'观测就绪 / 声明',branches:'模型分支',cpuChecks:'预选 CPU 终点通过 / 预选总数',cpuNote:'这里只统计预选终点，不代表所有含噪终点均经独立 CPU 核对。',
    savedPlans:'本次保存的曝光状态',point:'源点',policy:'策略',exposure:'选择曝光 / s',planStatus:'规划状态',execution:'执行策略',yes:'是',no:'否',
    unknown:'请求结果未知；请手动刷新。再次点击同一操作将复用请求标识，不自动重试。',
    metrics:['源点','观测槽位','双模型分支','优化起点'],
    fields:{excitation_temperature_K:'激发温度 / K',total_upper_column_density_m2:'上能级总柱密度 / m⁻²',
      source_background_amplitude_W_m2_sr_m:'源背景幅度 / W m⁻² sr⁻¹ m⁻¹',response_tilt_fraction:'响应倾斜 / 无量纲',
      background_slope_fraction:'背景斜率 / 无量纲',velocity_sigmas_m_s:'速度标准差 / m s⁻¹',reference_exposure_s:'参考曝光 / s',
      noisy_replicates:'每点含噪重复数',noise_mode:'噪声模式',execution_policy_id:'唯一执行策略',random_seed:'随机种子'},
    budgets:['后端构建','源端 CPU 输运','源端快速预测','期望值缩放','噪声抽样','优化起点','迭代正演','终点 CPU 输运'],
    states:{prepared:'已准备（未计算）',running:'运行中',completed:'已完成',completed_with_retained_blocks_or_limits:'已完成（保留阻断或限额）',
      failed:'失败（记录保留）',failed_integrity:'完整性核对失败',preparation_failed:'准备失败（记录保留）',execution_failed:'执行入口失败（记录保留）'}},
    en:{title:'New-scenario tasks',refresh:'Refresh status',recipe:'Configuration and computation budget',prepare:'Prepare new task',
      config:'Explicit source parameters (SI)',budget:'Worst-case call ceilings',tasks:'This session’s tasks',archive:'Saved results (read-only)',
      prepNote:'Preparation freezes inputs, slots and budgets without generating spectra. Run is a separate action. Recipes are hash-registered files, not arbitrary page inputs.',
      taskNote:'One active task at a time. Refresh manually for checkpoints; no polling, retry or resume. Service shutdown waits for admitted work to finish.',
      archiveNote:'Source and file-integrity checks gate saved reports. Original report, figure and table bytes are unchanged; browsing never recomputes.',
      scope:'M1 nominal general spectrometer with selected Ar I lines and background; nominal display 200–1100 nm, not an all-species continuum database. Excitation temperature is not electron temperature; velocity sigma is not mean flow or gas temperature.',
      footer:'Saved results do not mean every noisy endpoint passed a CPU check, nor establish a global optimum, confidence interval or experimental accuracy.',
      loading:'Checking sources…',ready:'Sources verified; browsing and refresh did not start scientific work.',empty:'No tasks yet. Check the budget before preparation.',
      run:'Run once explicitly',confirm:'Execute simulation, exposure planning, sampling, paired recovery and reports now?',
      status:'Status',checkpoint:'Last checkpoint',report:'Results report',parameters:'SI parameters',starts:'Start records',plans:'Planning table',manifest:'Final manifest',
      savedConfig:'Saved source parameters (SI)',actualBudget:'Actual computation / budget ceilings',actual:'Actual',ceiling:'Ceiling',item:'Item',duration:'Run duration / s',
      comparison:'Temperature × velocity-width batch comparison (read-only)',comparisonNote:'Sealed batch outputs only. Tables, figures and downloads do not rerun simulation or recovery. Counters below belong to the original batch, not this browsing session.',
      noComparison:'No registered comparison report.',verifiedComparison:'Verified saved report',temperature:'Source excitation temperature / K',velocity:'Source velocity sigma / m s⁻¹',
      recoveredT:'Noise-off matched temperature / K',recoveredV:'Noise-off matched velocity / m s⁻¹',draw:'Draw index',noise:'Noise mode',fitStatus:'Fit status',
      fitErrors:'Matched velocity-model diagnostics (noise-off and noisy separated)',temperatureError:'Temperature error / K',velocityError:'Velocity relative error / %',endpoint:'Endpoint CPU status',
      pairDetails:'Per-observation paired model cost differences',costDifference:'χ² (constant wavelength width) − χ² (constant velocity width)',reference:'Common reference exposure in figures / s',
      comparisonCaveat:'Finite noisy sampling. Synthetic errors are not experimental accuracy; signed cost differences are not model probabilities. Selected off-endpoint CPU checks do not cover every noisy endpoint; T_exc ≠ T_e.',
      figureLabels:['Common-exposure native spectra','Matched recovery errors (off/noisy separate)','Paired model costs (negative values retained)','Spectral response relative to reference temperature'],
      pointTable:'Saved source-point results',control:'Control outcomes (retained)',allFits:'All-model recovery CSV',md:'Notes Markdown',json:'Saved summary JSON',childReports:'Child reports',
      savedStates:{ready:'Ready',infeasible_interval:'Infeasible interval',converged:'Interior converged',within_tolerance:'Within declared tolerance',not_selected:'Not selected for check'},
      outcome:'Ready / declared observations',branches:'Model branches',cpuChecks:'Passed / selected CPU endpoints',cpuNote:'Only preselected endpoints are counted; not every noisy endpoint received an independent CPU check.',
      savedPlans:'Saved exposure outcomes',point:'Point',policy:'Policy',exposure:'Selected exposure / s',planStatus:'Plan status',execution:'Execution policy',yes:'Yes',no:'No',
      unknown:'Request outcome unknown; refresh manually. Repeating the same action reuses its request key; no automatic retry.',
      metrics:['Source points','Observation slots','Paired branches','Optimizer starts'],
      fields:{excitation_temperature_K:'Excitation temperature / K',total_upper_column_density_m2:'Total upper column / m⁻²',
        source_background_amplitude_W_m2_sr_m:'Source background / W m⁻² sr⁻¹ m⁻¹',response_tilt_fraction:'Response tilt / dimensionless',
        background_slope_fraction:'Background slope / dimensionless',velocity_sigmas_m_s:'Velocity sigma / m s⁻¹',reference_exposure_s:'Reference exposure / s',
        noisy_replicates:'Noisy draws per point',noise_mode:'Noise mode',execution_policy_id:'Only executed policy',random_seed:'Random seed'},
      budgets:['Backend builds','Source CPU transports','Source fast predictions','Mean scalings','Noise draws','Optimizer starts','Iterative forwards','Endpoint CPU transports'],
      states:{prepared:'Prepared (not executed)',running:'Running',completed:'Completed',completed_with_retained_blocks_or_limits:'Completed with retained blocks/limits',
        failed:'Failed (retained)',failed_integrity:'Integrity check failed',preparation_failed:'Preparation failed (retained)',execution_failed:'Execution entry failed (retained)'}}};
  const budgetKeys=['backend_builds','generation_cpu_propagations','generation_fast_predictions','scaled_mean_rows','noise_draws','optimizer_attempts','optimization_forward_calls','endpoint_cpu_propagations'];
  function node(tag,text){const e=document.createElement(tag);if(text!==undefined)e.textContent=String(text);return e;}
  function clear(){for(const id of ['recipes','configuration','budget','metrics','tasks','archives','comparisons'])$(id).replaceChildren();$('prepare').disabled=true;}
  function table(rows){const t=node('table');for(const row of rows){const tr=node('tr');tr.append(...row.map(v=>node('td',v)));t.append(tr);}return t;}
  function resultTable(headers,rows){const wrap=node('div');wrap.className='table-wrap';const t=node('table');t.className='result-table';
    const head=node('tr');head.append(...headers.map(v=>node('th',v)));t.append(head);for(const row of rows){const tr=node('tr');tr.append(...row.map(v=>node('td',v)));t.append(tr);}wrap.append(t);return wrap;}
  function savedDetails(card,r){const w=words[lang];
    if(r.source_config){const d=node('details'),c=r.source_config;d.append(node('summary',w.savedConfig));
      const fields={...c.source_state,velocity_sigmas_m_s:c.velocity_sigmas_m_s,reference_exposure_s:c.reference_exposure_s,noisy_replicates:c.noisy_replicates,noise_mode:c.noise_mode,execution_policy_id:c.execution_policy_id,random_seed:c.random_seed};
      d.append(table(Object.entries(fields).map(([k,v])=>[w.fields[k]||k,Array.isArray(v)?v.join(', '):v])));card.append(d);}
    if(r.duration_s!==null&&r.duration_s!==undefined)card.append(node('p',w.duration+': '+Number(r.duration_s).toFixed(3)));
    const o=r.outcome_summary;if(o){card.append(node('p',w.outcome+': '+o.ready_observations+' / '+o.declared_observations+' · '+w.branches+': '+o.declared_branches));
      card.append(node('p',w.cpuChecks+': '+o.selected_CPU_passes+' / '+o.selected_CPU_endpoints));const note=node('p',w.cpuNote);note.className='muted';card.append(note);
      const d=node('details');d.append(node('summary',w.savedPlans));const planStates=lang==='zh'?{ready:'可执行',infeasible_interval:'无解区间'}:{ready:'Ready',infeasible_interval:'Infeasible interval'};
      d.append(resultTable([w.point,w.policy,w.planStatus,w.exposure,w.execution],o.exposure_plans.map(p=>[p.point_index,p.policy_id,planStates[p.status]||p.status,p.selected_exposure_s??'—',p.execution_selected?w.yes:w.no])));card.append(d);}
    if(Object.keys(r.counters||{}).length){card.append(node('h4',w.actualBudget));card.append(resultTable([w.item,w.actual,w.ceiling],budgetKeys.map((k,i)=>[w.budgets[i],r.counters[k]??'—',r.budget?.[k+'_upper_bound']??'—'])));}
  }
  function showPreview(){const w=words[lang],r=data?.recipes.find(x=>x.recipe_key===selected);$('configuration').replaceChildren();$('budget').replaceChildren();$('metrics').replaceChildren();
    $('prepare').disabled=working||!r?.can_prepare||(pending!==null&&pending.action!=='prepare');if(!r)return;
    const p=r.preview,c=p.config;const fields={...c.source_state,velocity_sigmas_m_s:c.velocity_sigmas_m_s,reference_exposure_s:c.reference_exposure_s,
      noisy_replicates:c.noisy_replicates,noise_mode:c.noise_mode,execution_policy_id:c.execution_policy_id,random_seed:c.random_seed};
    $('configuration').append(table(Object.entries(fields).map(([k,v])=>[w.fields[k]||k,Array.isArray(v)?v.join(', '):v])));
    $('budget').append(table(budgetKeys.map((k,i)=>[w.budgets[i],p.budget[k+'_upper_bound']])));
    [p.source_points,p.observation_slots,p.branch_slots,p.budget.optimizer_attempts_upper_bound].forEach((v,i)=>{const e=node('div',w.metrics[i]);e.className='metric';e.append(node('strong',v));$('metrics').append(e);});
  }
  function cards(id,rows){const w=words[lang];$(id).replaceChildren();if(!rows.length){$(id).append(node('p',w.empty));return;}
    for(const r of rows){const card=node('article');card.className='card';card.append(node('h3',r.task_key),node('p',w.status+': '+(w.states[r.status]||r.status)));
      if(r.checkpoint_status)card.append(node('p',w.checkpoint+': '+(w.states[r.checkpoint_status]||r.checkpoint_status)+' · '+r.phase));
      if(r.error)card.append(node('p',r.error.message||JSON.stringify(r.error)));
      if(!r.archive){const b=node('button',w.run);b.disabled=working||!r.can_run||(pending!==null&&(pending.action!=='run'||pending.payload.task_key!==r.task_key));
        b.onclick=async()=>{if(!confirm(w.confirm+'\n'+JSON.stringify(r.budget)))return;await mutate('run',{task_key:r.task_key});};card.append(b);}
      const links=node('div');links.className='links';for(const [name,label] of [[`review/index.${lang}.html`,w.report],['parameters-SI.csv',w.parameters],['attempts.csv',w.starts],['planning.csv',w.plans],['scenario-pipeline.manifest.json',w.manifest]]){
        if(!r.reports?.includes(name))continue;const a=node('a',label);a.href='/reports/'+encodeURIComponent(r.task_key)+'/'+name;links.append(a);}
      savedDetails(card,r);card.append(links);$(id).append(card);
    }
  }
  const figureNames=['reference-spectra','matched-recovery-errors','paired-cost-differences','temperature-response'];
  const number=(value,digits=3)=>value===null||value===undefined?'—':Number(value).toFixed(digits);
  function comparisonCards(rows){const w=words[lang],container=$('comparisons');container.replaceChildren();
    if(!rows.length){container.append(node('p',w.noComparison));return;}
    for(const r of rows){const card=node('article');card.className='card';card.append(node('h3',r.batch_id),node('p',w.verifiedComparison));
      card.append(node('p',w.metrics[0]+': '+r.source_points+' · '+w.metrics[1]+': '+r.observation_slots+' · '+w.branches+': '+r.branch_slots+' · '+w.metrics[3]+': '+r.counters.optimizer_attempts));
      card.append(node('p',w.reference+': '+r.reference_exposure_s+' · '+w.fields.noisy_replicates+': '+r.noisy_replicates),node('p',w.comparisonCaveat));
      const links=node('div');links.className='links';for(const [name,label] of [[`index.${lang}.html`,w.report],[`results.${lang}.md`,w.md],['point-summary.csv',w.pointTable+' · CSV'],['recovery-rows.csv',w.allFits],['paired-costs.csv',w.pairDetails+' · CSV'],['temperature-response.csv',w.figureLabels[3]+' · CSV'],['comparison-summary.json',w.json],['batch-comparison.manifest.json',w.manifest]]){
        if(r.reports[name]){const a=node('a',label);a.href=r.reports[name];links.append(a);}}
      card.append(links,node('h4',w.pointTable));card.append(resultTable([w.temperature,w.velocity,w.planStatus,w.exposure,w.control,w.recoveredT,w.recoveredV,w.cpuChecks],r.points.map(p=>[p.excitation_temperature_K,p.velocity_sigma_m_s,w.savedStates[p.execution_plan_status]||p.execution_plan_status,number(p.selected_exposure_s),Object.entries(p.control_status_counts||{}).map(([k,v])=>(w.savedStates[k]||k)+': '+v).join('; ')||'—',number(p.off_matched_temperature_estimate_K),number(p.off_matched_velocity_estimate_m_s),p.passed_selected_CPU_endpoints+' / '+p.declared_CPU_endpoints])));
      const figures=node('div');figures.className='figures';figureNames.forEach((name,i)=>{if(!r.reports[name+'.png'])return;const f=node('figure'),a=node('a'),img=node('img');
        a.href=r.reports[name+'.png'];img.src=a.href;img.alt=w.figureLabels[i];img.loading='lazy';a.append(img);f.append(a,node('figcaption',w.figureLabels[i]));
        const downloads=node('div');downloads.className='links';for(const suffix of ['png','svg']){if(r.reports[name+'.'+suffix]){const link=node('a',suffix.toUpperCase());link.href=r.reports[name+'.'+suffix];downloads.append(link);}}f.append(downloads);figures.append(f);});card.append(figures);
      const fits=node('details');fits.append(node('summary',w.fitErrors));for(const mode of ['off','shot_read']){const matching=r.fits.filter(f=>f.mode==='constant_velocity'&&f.noise_mode===mode);
        fits.append(node('h4',w.noise+': '+mode+' · '+matching.length),resultTable([w.temperature,w.velocity,w.draw,w.fitStatus,w.temperatureError,w.velocityError,w.endpoint],matching.map(f=>[f.excitation_temperature_K,f.velocity_sigma_m_s,f.draw_index,w.savedStates[f.status]||f.status,number(f.temperature_error_K),number(f.velocity_relative_error==null?null:100*f.velocity_relative_error),w.savedStates[f.endpoint_CPU_status]||f.endpoint_CPU_status])));}card.append(fits);
      const pairs=node('details');pairs.append(node('summary',w.pairDetails),resultTable([w.temperature,w.velocity,w.noise,w.draw,w.status,w.costDifference],r.pairs.map(p=>[p.excitation_temperature_K,p.velocity_sigma_m_s,p.noise_mode,p.draw_index,p.status,number(p.wavelength_minus_velocity_chi_square)])));card.append(pairs);
      const counts=node('details');counts.append(node('summary',w.actualBudget));savedDetails(counts,{counters:r.counters,budget:r.budget});card.append(counts);
      const children=node('div');children.className='links';children.append(node('span',w.childReports+':'));for(const key of r.archive_keys){const a=node('a',key);a.href='/reports/'+encodeURIComponent(key)+`/review/index.${lang}.html`;children.append(a);}card.append(children);container.append(card);
    }
  }
  function render(){const w=words[lang];document.documentElement.lang=lang;document.title='ArSpecTwin · '+w.title;
    for(const [id,key] of [['title','title'],['refresh','refresh'],['recipe-title','recipe'],['prepare','prepare'],['config-title','config'],['budget-title','budget'],['tasks-title','tasks'],['archive-title','archive'],['comparison-title','comparison'],['comparison-note','comparisonNote'],['prepare-note','prepNote'],['task-note','taskNote'],['archive-note','archiveNote'],['scope','scope'],['footer','footer']])$(id).textContent=w[key];
    $('lang').textContent=lang==='zh'?'English':'中文';$('recipes').replaceChildren();if(!data){clear();return;}
    for(const r of data.recipes){const option=node('option',r.recipe_key);option.value=r.recipe_key;option.selected=r.recipe_key===selected;$('recipes').append(option);}
    showPreview();cards('tasks',data.tasks);cards('archives',data.archives);comparisonCards(data.comparisons||[]);$('recipes').disabled=working||pending!==null;
  }
  async function refresh(){const ticket=++epoch;$('message').className='';$('message').textContent=words[lang].loading;
    try{const response=await fetch('/api/catalog',{cache:'no-store'});const result=await response.json();if(!response.ok)throw Error(result.error||'catalog rejected');if(ticket!==epoch)return;
      data=result;if(!data.recipes.some(r=>r.recipe_key===selected))selected=data.recipes[0]?.recipe_key;render();$('message').textContent=pending?words[lang].unknown:words[lang].ready;
    }catch(error){if(ticket!==epoch)return;data=null;clear();$('message').className='error';$('message').textContent=String(error);}
  }
  async function mutate(action,payload){if(working||!data)return;working=true;
    if(!pending)pending={action,payload:{request_key:'web-'+crypto.randomUUID(),...payload}};
    if(pending.action!==action){working=false;return;}render();
    try{const response=await fetch('/api/'+action,{method:'POST',cache:'no-store',headers:{'Content-Type':'application/json','X-ArSpec-Scenario':data.capability},body:JSON.stringify(pending.payload)});
      const result=await response.json();if(!response.ok){pending=null;throw Error(result.error||'request rejected');}pending=null;working=false;await refresh();
    }catch(error){working=false;data=null;clear();$('message').className='error';$('message').textContent=String(error)+' '+words[lang].unknown;}
  }
  $('recipes').onchange=()=>{selected=$('recipes').value;showPreview();};
  $('prepare').onclick=()=>mutate('prepare',{recipe_key:selected});$('refresh').onclick=refresh;
  $('lang').onclick=()=>{lang=lang==='zh'?'en':'zh';render();
    if($('message').className!=='error')$('message').textContent=pending?words[lang].unknown:
      (working||!data?words[lang].loading:words[lang].ready);};render();refresh();
})();"""

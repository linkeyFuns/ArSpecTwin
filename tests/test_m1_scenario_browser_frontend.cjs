// DOM/network fixtures only; not scientific data or a live scientific run.
const assert=require('node:assert/strict'),test=require('node:test'),vm=require('node:vm');
const {spawnSync}=require('node:child_process');
const source=spawnSync('.venv/Scripts/python.exe',['-X','utf8','-c','from arspectwin.platform.m1_scenario_browser_assets import JS; print(JS)'],{encoding:'utf8'});
assert.equal(source.status,0,source.stderr);
const settle=()=>new Promise(resolve=>setImmediate(resolve));
function boot(){
  const elements=new Map(),calls=[];let fail=false,postFail=false,accept=true,sequence=0;
  function el(){return {textContent:'',children:[],disabled:false,className:'',value:'',replaceChildren(...v){this.children=v;},append(...v){this.children.push(...v);}};}
  const budget={backend_builds_upper_bound:1,generation_cpu_propagations_upper_bound:2,generation_fast_predictions_upper_bound:2,scaled_mean_rows_upper_bound:2,noise_draws_upper_bound:4,optimizer_attempts_upper_bound:36,optimization_forward_calls_upper_bound:14400,endpoint_cpu_propagations_upper_bound:4};
  const preview={config:{source_state:{excitation_temperature_K:15500},velocity_sigmas_m_s:[8500,10500],reference_exposure_s:.1,noisy_replicates:2,noise_mode:'shot_read',execution_policy_id:'<script>toy</script>',random_seed:129},source_points:2,observation_slots:6,branch_slots:12,budget};
  const meta={capability:'software-token',recipes:[{recipe_key:'recipe-one',can_prepare:true,preview}],tasks:[],archives:[{task_key:'saved-one',archive:true,status:'completed',reports:['review/index.zh.html','review/index.en.html','parameters-SI.csv'],counters:{}}]};
  const context={location:{pathname:'/index.zh.html'},document:{documentElement:{},getElementById(id){if(!elements.has(id))elements.set(id,el());return elements.get(id);},createElement:el},
    crypto:{randomUUID(){return 'software-key-'+(++sequence);}},confirm(){return accept;},
    async fetch(path,request){calls.push({path,request});if(fail)throw Error('software source failure');
      if(request.method==='POST'){if(postFail)throw Error('software transport failure');const payload=JSON.parse(request.body);
        if(path==='/api/prepare')meta.tasks.push({task_key:'task-one',status:'prepared',can_run:true,archive:false,reports:[],budget,counters:{}});
        else {meta.tasks[0].status='running';meta.tasks[0].can_run=false;meta.tasks[0].checkpoint_status='prepared';meta.tasks[0].phase='prepared';}
        return {ok:true,json:async()=>({task_key:payload.task_key||'task-one'})};}
      return {ok:true,json:async()=>meta};}};
  vm.createContext(context);vm.runInContext(source.stdout,context);
  return {elements,calls,meta,fail(){fail=true;},postFail(value){postFail=value;},confirm(value){accept=value;}};
}
function runButton(b){return b.elements.get('tasks').children[0].children.find(e=>e.textContent==='显式运行一次');}
test('startup and refresh are GET-only, with budget and explicit SI labels',async()=>{
  const b=boot();await settle();await b.elements.get('refresh').onclick();
  assert.equal(b.calls.length,2);assert.ok(b.calls.every(c=>!c.request.method));
  assert.equal(b.elements.get('metrics').children[3].children[0].textContent,'36');
  assert.equal(b.elements.get('configuration').children[0].children[0].children[0].textContent,'激发温度 / K');
  assert.match(b.elements.get('scope').textContent,/不是电子温度/);
});
test('prepare creates metadata only; never automatically posts run',async()=>{
  const b=boot();await settle();await b.elements.get('prepare').onclick();
  assert.deepEqual(b.calls.filter(c=>c.request.method==='POST').map(c=>c.path),['/api/prepare']);
  const post=b.calls[1];assert.equal(post.request.headers['X-ArSpec-Scenario'],'software-token');
  assert.equal(JSON.parse(post.request.body).recipe_key,'recipe-one');assert.equal(runButton(b).disabled,false);
});
test('run confirmation is mandatory and sends exactly one explicit request',async()=>{
  const b=boot();await settle();await b.elements.get('prepare').onclick();b.confirm(false);await runButton(b).onclick();
  assert.equal(b.calls.filter(c=>c.path==='/api/run').length,0);b.confirm(true);await runButton(b).onclick();
  assert.equal(b.calls.filter(c=>c.path==='/api/run').length,1);assert.equal(runButton(b).disabled,true);
});
test('archive has links but no run button; language switch does not fetch',async()=>{
  const b=boot();await settle();const card=b.elements.get('archives').children[0];assert.equal(card.children.filter(c=>c.textContent==='显式运行一次').length,0);
  assert.equal(card.children.at(-1).children[0].href,'/reports/saved-one/review/index.zh.html');
  const count=b.calls.length;b.elements.get('lang').onclick();assert.equal(b.calls.length,count);
  assert.equal(b.elements.get('archives').children[0].children.at(-1).children[0].href,'/reports/saved-one/review/index.en.html');
  assert.equal(b.elements.get('title').textContent,'New-scenario tasks');
  assert.equal(b.elements.get('message').textContent,'Sources verified; browsing and refresh did not start scientific work.');
});
test('source error clears stale cards, report links, budget and controls',async()=>{
  const b=boot();await settle();b.fail();await b.elements.get('refresh').onclick();
  for(const id of ['archives','tasks','configuration','budget','metrics','comparisons'])assert.equal(b.elements.get(id).children.length,0,id);
  assert.equal(b.elements.get('prepare').disabled,true);b.elements.get('lang').onclick();assert.equal(b.elements.get('archives').children.length,0);
});
test('network-ambiguous prepare never auto retries and explicit retry uses same key',async()=>{
  const b=boot();await settle();b.postFail(true);await b.elements.get('prepare').onclick();
  assert.equal(b.calls.filter(c=>c.request.method==='POST').length,1);assert.equal(b.elements.get('archives').children.length,0);
  const first=JSON.parse(b.calls[1].request.body).request_key;b.postFail(false);await b.elements.get('refresh').onclick();await b.elements.get('prepare').onclick();
  const posts=b.calls.filter(c=>c.request.method==='POST');assert.equal(posts.length,2);assert.equal(JSON.parse(posts[1].request.body).request_key,first);
});
test('failed retained records remain literal text and have no report link or runnable control',async()=>{
  const b=boot();await settle();b.meta.tasks=[{task_key:'failed-one',archive:false,status:'preparation_failed',can_run:false,error:{message:'<script>software error</script>'},reports:[],counters:{}}];
  await b.elements.get('refresh').onclick();const card=b.elements.get('tasks').children[0];assert.ok(card.children.some(e=>e.textContent==='<script>software error</script>'));
  assert.equal(card.children.find(e=>e.textContent==='显式运行一次').disabled,true);assert.equal(card.children.at(-1).children.length,0);
});

function allText(element){return [element.textContent,...element.children.flatMap(allText)];}
test('saved source, actual ceilings and retained plans render without scientific POST',async()=>{
  const b=boot();await settle();const r=b.meta.archives[0];r.source_config=b.meta.recipes[0].preview.config;
  r.duration_s=167.475;r.budget=b.meta.recipes[0].preview.budget;r.counters={optimization_forward_calls:1912};
  r.outcome_summary={ready_observations:6,declared_observations:6,declared_branches:12,selected_CPU_passes:3,selected_CPU_endpoints:4,
    exposure_plans:[{point_index:0,policy_id:'control',status:'infeasible_interval',selected_exposure_s:null,execution_selected:false}]};
  await b.elements.get('refresh').onclick();const values=allText(b.elements.get('archives'));
  assert.ok(values.includes('本次保存的源参数（SI）'));assert.ok(values.includes('1912'));assert.ok(values.includes('14400'));
  assert.ok(values.includes('预选 CPU 终点通过 / 预选总数: 3 / 4'));assert.ok(values.includes('无解区间'));
  assert.ok(values.includes('—'));assert.ok(values.includes('激发温度 / K'));assert.equal(b.calls.filter(c=>c.request.method==='POST').length,0);
  b.elements.get('lang').onclick();const english=allText(b.elements.get('archives'));
  assert.ok(english.includes('Actual computation / budget ceilings'));assert.ok(english.includes('Infeasible interval'));
  assert.ok(english.includes('Passed / selected CPU endpoints: 3 / 4'));
});

test('integrity failure drops saved metadata and actual tables',async()=>{
  const b=boot();await settle();b.meta.archives=[{task_key:'broken',archive:true,status:'failed_integrity',can_run:false,reports:[],counters:{}}];
  await b.elements.get('refresh').onclick();const values=allText(b.elements.get('archives'));
  assert.equal(values.includes('本次保存的源参数（SI）'),false);assert.equal(values.includes('实际计算次数 / 预算上限'),false);
  assert.equal(b.calls.filter(c=>c.request.method==='POST').length,0);
});

function allNodes(element){return [element,...element.children.flatMap(allNodes)];}
test('saved comparison renders figures, separated noise rows, signed costs and original counters',async()=>{
  const b=boot();await settle();const names=['reference-spectra','matched-recovery-errors','paired-cost-differences','temperature-response'];
  const reports=Object.fromEntries(['index.zh.html','index.en.html','recovery-rows.csv',...names.flatMap(n=>[n+'.png',n+'.svg'])].map(n=>[n,'/saved-reports/software/'+n]));
  b.meta.comparisons=[{batch_id:'software-batch',source_points:1,observation_slots:3,branch_slots:6,reference_exposure_s:.1,
    counters:{optimizer_attempts:18,optimization_forward_calls:42},budget:{optimization_forward_calls_upper_bound:7200},reports,archive_keys:['saved-one'],
    points:[{excitation_temperature_K:15000,velocity_sigma_m_s:9000,execution_plan_status:'ready',selected_exposure_s:.4,off_matched_temperature_estimate_K:15000,off_matched_velocity_estimate_m_s:9000,passed_selected_CPU_endpoints:2,declared_CPU_endpoints:2}],
    fits:[{mode:'constant_velocity',noise_mode:'off',temperature_error_K:0,velocity_relative_error:0,endpoint_CPU_status:'within_tolerance'},
      {mode:'constant_velocity',noise_mode:'shot_read',temperature_error_K:120,velocity_relative_error:.015,endpoint_CPU_status:'not_selected'}],
    pairs:[{noise_mode:'shot_read',draw_index:1,status:'finite_pair',wavelength_minus_velocity_chi_square:-4.967}]}];
  await b.elements.get('refresh').onclick();const card=b.elements.get('comparisons'),text=allText(card),nodes=allNodes(card);
  assert.ok(text.includes('噪声模式: off · 1'));assert.ok(text.includes('噪声模式: shot_read · 1'));assert.ok(text.includes('1.500'));assert.ok(text.includes('-4.967'));
  assert.ok(text.includes('42'));assert.ok(text.includes('7200'));assert.ok(text.some(t=>t.includes('不是实验准确度')));
  assert.equal(nodes.filter(n=>n.src&&n.loading==='lazy').length,4);assert.equal(nodes.filter(n=>n.onclick).length,0);
  assert.ok(nodes.some(n=>n.href==='/saved-reports/software/index.zh.html'));
  const count=b.calls.length;b.elements.get('lang').onclick();assert.equal(b.calls.length,count);
  assert.ok(allNodes(card).some(n=>n.href==='/saved-reports/software/index.en.html'));
  assert.ok(allText(card).some(t=>t.includes('not model probabilities')));assert.equal(b.calls.filter(c=>c.request.method==='POST').length,0);
});

test('source failure removes all comparison images and download links',async()=>{
  const b=boot();await settle();b.fail();await b.elements.get('refresh').onclick();
  assert.equal(b.elements.get('comparisons').children.length,0);b.elements.get('lang').onclick();
  assert.equal(b.elements.get('comparisons').children.length,0);
});

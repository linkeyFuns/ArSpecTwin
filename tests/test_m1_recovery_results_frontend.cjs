// Software DOM fixtures only. Toy counts/parameters are not physical data.
const assert = require('node:assert/strict');
const test = require('node:test');
const vm = require('node:vm');
const {spawnSync} = require('node:child_process');
const source = spawnSync('.venv/Scripts/python.exe', ['-X', 'utf8', '-c',
  'from arspectwin.platform.m1_recovery_results_browser_assets import JS; print(JS)'], {encoding:'utf8'});
assert.equal(source.status, 0, source.stderr);
const settle = () => new Promise(resolve => setImmediate(resolve));
function boot() {
  const elements = new Map(), calls = [], paths = [];
  function element() {return {textContent:'', className:'', hidden:false, children:[], width:960, height:360,
    replaceChildren(...v){this.children=v;}, append(...v){this.children.push(...v);},
    getContext(){return new Proxy({}, {get:(_,name)=> (...args)=> paths.push([name,...args])});}};}
  const observations = [0,1].map(i => ({observation_key:`obs-00${i}`,job_key:`row-00${i}`,
    noise_mode:i?'shot_read':'off',draw_index:0,exposure_s:0.4,status:'ready',
    branch_statuses:[{mode:'constant_velocity',status:'converged'}]}));
  const catalog = {observations, branch_status_counts:{converged:4},CPU_passing_records:2,
    plans:[{job_key:'row-003',point_index:0,policy_id:'<script>toy</script>',status:'plan_blocked',error:{message:'toy block'}}],
    downloads:['parameters-SI.csv'],summary:{groups:[{job_key:'row-000',noise_mode:'off',declared_observations:1,
      constant_velocity:{finite_estimates:1,velocity_mean_m_s:1,velocity_sample_sd_m_s:null}}]}};
  function detail(key) {return {observation:observations.find(o=>o.observation_key===key), usable_pixels:2,
    paired_cost:{wavelength_minus_velocity_chi_square:1},wavelength_medium:'air',
    wavelength_m:[811e-9,811.2e-9,811.4e-9],pixel_edges_m:[810.9e-9,811.1e-9,811.3e-9,811.5e-9],
    fit_wavelength_bounds_m:[650e-9,950e-9],focus_wavelength_bounds_m:[810.2e-9,812.8e-9],
    observed_counts:[0,2,1],usable_mask:[true,false,true],
    branches:['constant_wavelength','constant_velocity'].map(mode=>({mode,status:'converged',chi_square:1,
      endpoint_CPU_status:'not_independently_checked',parameter_names:['excitation_temperature_K',
        'total_upper_column_density_m2',mode==='constant_velocity'?'line_of_sight_velocity_sigma_m_s':'intrinsic_gaussian_sigma_m',
        'source_background_amplitude_W_m2_sr_m','response_tilt_fraction','background_slope_fraction'],
      parameter_units_SI:['K','m^-2',mode==='constant_velocity'?'m s^-1':'m','W m^-2 sr^-1 m^-1','1','1'],
      parameters_SI:[1,1,1,1,0,0],fitted_counts:[0,2,1],weighted_residuals:[0,null,1],
      attempts:[{initial_support_fraction:0.5,status:'optimizer_converged',chi_square:1,forward_calls:1}]}))};}
  let sourceFailure=false, artifactFailure=false, pending=null;
  const context={location:{pathname:'/index.zh.html'}, document:{documentElement:{},
    getElementById(id){if(!elements.has(id))elements.set(id,element());return elements.get(id);},createElement:element},
    async fetch(path,request){calls.push({path,request});if(sourceFailure)throw Error('toy source failure');
      if(path==='/api/catalog')return {ok:true,json:async()=>catalog};
      if(artifactFailure)throw Error('toy artifact failure');
      if(pending)return await pending(path);return {ok:true,json:async()=>detail(path.split('/').at(-1))};}};
  vm.createContext(context);vm.runInContext(source.stdout,context);
  return {elements,calls,paths,catalog,detail,failSource(){sourceFailure=true;},failArtifact(){artifactFailure=true;},
    defer(fn){pending=fn;}};
}
const view=(b,i)=>b.elements.get('observations').children[i].children[5].children[0].onclick();
test('initial load, language, refresh and selection are GET-only without timers',async()=>{
  const b=boot();await settle();assert.equal(b.elements.get('plots').hidden,false);
  const count=b.calls.length;b.elements.get('lang').onclick();assert.equal(b.calls.length,count);
  assert.equal(b.elements.get('title').textContent,'Three-point spectral recovery results');
  await b.elements.get('refresh').onclick();await view(b,1);
  assert.ok(b.calls.every(c=>!c.request.method));assert.ok(b.calls.every(c=>c.request.cache==='no-store'));
  assert.equal(b.elements.get('downloads').children[0].href,'/download/parameters-SI.csv');
});
test('source failure clears all stale result tables, plots and links',async()=>{
  const b=boot();await settle();b.failSource();await b.elements.get('refresh').onclick();
  for(const id of ['observations','parameters','branches','attempts','groups','plans','downloads','metrics'])
    assert.equal(b.elements.get(id).children.length,0,id);
  assert.equal(b.elements.get('plots').hidden,true);assert.match(b.elements.get('message').textContent,/source failure/);
});
test('failed observation read remains visible after changing language',async()=>{
  const b=boot();await settle();b.failArtifact();await view(b,1);b.elements.get('lang').onclick();
  assert.equal(b.elements.get('plots').hidden,true);assert.equal(b.elements.get('downloads').children.length,0);
  assert.match(b.elements.get('message').textContent,/artifact failure/);
});
test('late old response cannot overwrite the current selected observation',async()=>{
  const b=boot();await settle();let resolveOld;
  b.defer(path=>path.endsWith('obs-000')?new Promise(resolve=>{resolveOld=resolve;}):
    Promise.resolve({ok:true,json:async()=>b.detail('obs-001')}));
  const old=view(b,0);await settle();await view(b,1);
  resolveOld({ok:true,json:async()=>b.detail('obs-000')});await old;
  assert.match(b.elements.get('detail').textContent,/obs-001/);
});
test('SI parameter labels preserve separate wavelength and velocity units',async()=>{
  const b=boot();await settle();const rows=b.elements.get('parameters').children;
  assert.equal(rows.length,12);assert.equal(rows[2].children[3].textContent,'m');
  assert.equal(rows[8].children[3].textContent,'m s^-1');
  assert.equal(rows[8].children[1].textContent,'视线速度标准差');
  assert.equal(b.elements.get('groups').children[0].children[4].textContent,'—');
  assert.match(b.elements.get('interpretation').textContent,/激发温度不是电子温度/);
});
test('retained failures keep branch slots and missing estimates as dashes',async()=>{
  const b=boot();await settle();const d=b.detail('obs-001');
  d.branches[1].status='slot_failed';d.branches[1].parameters_SI=null;
  d.branches[1].error={message:'toy failure'};
  b.defer(()=>Promise.resolve({ok:true,json:async()=>d}));await view(b,1);
  assert.equal(b.elements.get('parameters').children.length,12);
  assert.equal(b.elements.get('parameters').children[8].children[2].textContent,'—');
  assert.match(b.elements.get('branches').children[1].children.at(-1).textContent,/toy failure/);
});
test('unsafe source text remains literal text; native steps and residual gaps draw finitely',async()=>{
  const b=boot();await settle();assert.equal(b.elements.get('plans').children[0].children[2].textContent,'<script>toy</script>');
  assert.ok(b.paths.some(p=>p[0]==='lineTo'));assert.ok(b.paths.some(p=>p[0]==='moveTo'));
  assert.ok(b.paths.every(p=>p.slice(1).filter(v=>typeof v==='number').every(Number.isFinite)));
});

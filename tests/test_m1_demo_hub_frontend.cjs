// DOM/network fixtures only: toy values are not physical data.
const assert=require('node:assert/strict'),test=require('node:test'),vm=require('node:vm');
const {spawnSync}=require('node:child_process');
const source=spawnSync('.venv/Scripts/python.exe',['-X','utf8','-c',
  'from arspectwin.platform.m1_demo_hub_assets import JS; print(JS)'],{encoding:'utf8'});
assert.equal(source.status,0,source.stderr);
const settle=()=>new Promise(resolve=>setImmediate(resolve));
function boot(page='simulation'){
  const elements=new Map(),calls=[],draws=[];
  function el(){return {textContent:'',className:'',hidden:false,children:[],width:960,height:360,
    replaceChildren(...v){this.children=v;},append(...v){this.children.push(...v);},
    getContext(){return new Proxy({}, {get:(_,name)=>(...args)=>draws.push([name,...args])});}};}
  const observations=[0,3].map(i=>({observation_key:`obs-00${i}`,job_key:`row-00${i}`,noise_mode:'off',status:'ready',exposure_s:0.4}));
  const meta={counts:{completed_tasks:1,observations:2,branches:4,retained_plan_blocks:1},ideal_observations:observations,
    exposure_rows:[{job_key:'row-000',point_index:0,policy_id:'toy-policy',status:'queued',plan:{selected_exposure_s:0.4},error:null},
      {job_key:'row-003',point_index:1,policy_id:'<script>toy</script>',status:'plan_blocked',plan:null,error:{message:'toy block'}}]};
  function spectrum(key){return {observation:observations.find(o=>o.observation_key===key),wavelength_m:[811e-9,811.2e-9,811.4e-9],
    pixel_edges_m:[810.9e-9,811.1e-9,811.3e-9,811.5e-9],observed_counts:[0,2,1],usable_mask:[true,false,true],
    focus_wavelength_bounds_m:[810.2e-9,812.8e-9],wavelength_medium:'air'};}
  let sourceFailure=false,detailFailure=false,pending=null;
  const context={location:{pathname:`/${page}/index.zh.html`},document:{documentElement:{},
    getElementById(id){if(!elements.has(id))elements.set(id,el());return elements.get(id);},createElement:el},
    async fetch(path,request){calls.push({path,request});if(sourceFailure)throw Error('toy source failure');
      if(path==='/api/overview')return {ok:true,json:async()=>meta};
      if(detailFailure)throw Error('toy spectrum failure');if(pending)return pending(path);
      return {ok:true,json:async()=>spectrum(path.split('/').at(-1))};}};
  vm.createContext(context);vm.runInContext(source.stdout,context);
  return {elements,calls,draws,meta,spectrum,failSource(){sourceFailure=true;},failDetail(){detailFailure=true;},defer(fn){pending=fn;}};
}
test('overview has four same-origin navigation links and never loads spectral arrays',async()=>{
  const b=boot('overview');await settle();const links=b.elements.get('navigation').children[0].children.slice(0,4);
  assert.deepEqual(links.map(a=>a.href),['/index.zh.html','/simulation/index.zh.html','/exposures/index.zh.html','/recovery/index.zh.html']);
  assert.equal(b.calls.length,1);assert.equal(b.calls[0].path,'/api/overview');assert.equal(b.elements.get('cards').children.length,3);
});
test('simulation selection, refresh and language are GET-only without timers or retries',async()=>{
  const b=boot();await settle();assert.equal(b.elements.get('plots').hidden,false);
  const count=b.calls.length;b.elements.get('lang').onclick();assert.equal(b.calls.length,count);
  assert.equal(b.elements.get('title').textContent,'Saved simulated spectra');
  assert.equal(b.elements.get('navigation').children[0].children[3].href,'/recovery/index.en.html');
  await b.elements.get('choices').children[1].onclick();await b.elements.get('refresh').onclick();
  assert.ok(b.calls.every(c=>!c.request.method&&c.request.cache==='no-store'));
  assert.match(b.elements.get('selection').textContent,/obs-003/);
});
test('source failure clears old plots, choices, tables and navigation',async()=>{
  const b=boot();await settle();b.failSource();await b.elements.get('refresh').onclick();
  for(const id of ['navigation','metrics','cards','choices','rows'])assert.equal(b.elements.get(id).children.length,0,id);
  assert.equal(b.elements.get('plots').hidden,true);assert.match(b.elements.get('message').textContent,/source failure/);
});
test('failed spectrum stays visible after language change without reviving results',async()=>{
  const b=boot();await settle();b.failDetail();await b.elements.get('choices').children[1].onclick();b.elements.get('lang').onclick();
  assert.equal(b.elements.get('navigation').children.length,0);assert.equal(b.elements.get('plots').hidden,true);
  assert.match(b.elements.get('message').textContent,/spectrum failure/);
});
test('late old spectral response cannot overwrite the selected point',async()=>{
  const b=boot();await settle();let resolveOld;
  b.defer(path=>path.endsWith('obs-000')?new Promise(resolve=>{resolveOld=resolve;}):
    Promise.resolve({ok:true,json:async()=>b.spectrum('obs-003')}));
  const old=b.elements.get('choices').children[0].onclick();await settle();await b.elements.get('choices').children[1].onclick();
  resolveOld({ok:true,json:async()=>b.spectrum('obs-000')});await old;
  assert.match(b.elements.get('selection').textContent,/obs-003/);
});
test('queued and blocked rows remain literal metadata, with no execution controls',async()=>{
  const b=boot('exposures');await settle();const rows=b.elements.get('rows').children;
  assert.equal(rows.length,2);assert.equal(rows[0].children[3].textContent,'待运行（只读）');
  assert.equal(rows[1].children[2].textContent,'<script>toy</script>');assert.equal(rows[1].children[4].textContent,'—');
  assert.equal(b.calls.length,1);assert.match(b.elements.get('exposure-note').textContent,/没有执行按钮/);
});
test('native steps remain finite including zero counts and retain physical scope caveats',async()=>{
  const b=boot();await settle();assert.ok(b.draws.some(p=>p[0]==='lineTo'));
  assert.ok(b.draws.every(p=>p.slice(1).filter(v=>typeof v==='number').every(Number.isFinite)));
  assert.match(b.elements.get('simulation-note').textContent,/不是新CPU正演/);
  assert.match(b.elements.get('scope').textContent,/激发温度不是电子温度/);
});

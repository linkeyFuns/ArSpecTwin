// DOM/network fixtures only: no scientific calls or real task execution.
const assert = require('node:assert/strict');
const test = require('node:test');
const vm = require('node:vm');
const {spawnSync} = require('node:child_process');
const code = spawnSync('.venv/Scripts/python.exe',['-X','utf8','-c',
  'from arspectwin.platform.m1_exposure_browser_assets import JS; print(JS)'],{encoding:'utf8'});
assert.equal(code.status,0,code.stderr);
function boot(options={}) {
  const elements=new Map(), calls=[], timers=[];
  function e(){return {textContent:'',className:'',disabled:false,hidden:false,children:[],width:900,height:360,
    replaceChildren(...v){this.children=v;},append(...v){this.children.push(...v);},getContext(){return new Proxy({}, {get:()=>()=>{}});}};}
  const row={job_key:'row-000',point_index:0,policy_id:'software-policy',policy:{minimum_peak_net_expected_counts:40000},
    status:'queued',can_run:true,plan_status:'ready',plan:{minimum_exposure_s:0.3,maximum_exposure_s:0.5,selected_exposure_s:0.4}};
  const catalog={rows:[row],runs:[],capability:'software-capability',busy:false};
  const detail={...row,summary:null,traces:[],downloads:[],error:null};
  let failure=false, detailFailure=false;
  const context={location:{pathname:'/index.zh.html'},document:{documentElement:{},getElementById(id){if(!elements.has(id))elements.set(id,e());return elements.get(id);},createElement:e},
    confirm:()=>options.confirm!==false,crypto:{randomUUID:()=> 'software-request-key'},
    setTimeout(fn){timers.push(fn);return timers.length;},clearTimeout(){},
    async fetch(path,request){calls.push({path,request});if(failure)throw Error('software source failure');
      if(path==='/api/runs'){if(options.uncertain)throw Error('uncertain POST response');catalog.runs=[{job_key:'row-000',request_key:'software-request-key',status:'running',error:null}];catalog.busy=true;row.status='running';row.can_run=false;return {ok:true,json:async()=>({run_id:'software-run'})};}
      if(path==='/api/catalog')return {ok:true,json:async()=>catalog};
      if(detailFailure)throw Error('software artifact failure');return {ok:true,json:async()=>detail};},console};
  vm.createContext(context);vm.runInContext(code.stdout,context);
  return {context,elements,calls,timers,catalog,detail,fail:()=>{failure=true;},failDetail:()=>{detailFailure=true;}};
}
const settle=()=>new Promise(resolve=>setImmediate(resolve));
test('load, language, refresh and selection never POST',async()=>{
  const b=boot();await settle();b.elements.get('lang').onclick();await b.elements.get('refresh').onclick();
  await b.elements.get('rows').children[0].children[5].children[0].onclick();await settle();
  assert.equal(b.calls.filter(c=>c.request?.method==='POST').length,0);assert.equal(b.timers.length,0);
});
test('explicit confirmed click sends one same-origin capability request',async()=>{
  const b=boot();await settle();assert.equal(b.elements.get('run').disabled,false);
  await b.elements.get('run').onclick();const posts=b.calls.filter(c=>c.request?.method==='POST');
  assert.equal(posts.length,1);assert.equal(posts[0].request.headers['X-ArSpec-Exposure'],'software-capability');
  assert.deepEqual(JSON.parse(posts[0].request.body),{request_key:'software-request-key',job_key:'row-000'});
  assert.equal(b.elements.get('run').disabled,true);assert.ok(b.timers.length>0);
});
test('cancel confirmation produces no POST',async()=>{
  const b=boot({confirm:false});await settle();await b.elements.get('run').onclick();assert.equal(b.calls.filter(c=>c.request?.method==='POST').length,0);
});
test('uncertain POST is not retried; refresh recovers durable request key',async()=>{
  const b=boot({uncertain:true});await settle();await b.elements.get('run').onclick();await b.elements.get('run').onclick();
  assert.equal(b.calls.filter(c=>c.request?.method==='POST').length,1);assert.equal(b.elements.get('run').disabled,true);
  b.catalog.runs=[{job_key:'row-000',request_key:'software-request-key',status:'failed',error:null}];b.catalog.rows[0].can_run=false;
  await b.elements.get('refresh').onclick();assert.equal(b.calls.filter(c=>c.request?.method==='POST').length,1);
});
test('source failure clears stale plots, rows and downloads and disables execution',async()=>{
  const b=boot();await settle();b.elements.get('downloads').append({href:'stale'});b.fail();await b.elements.get('refresh').onclick();
  assert.equal(b.elements.get('rows').children.length,0);assert.equal(b.elements.get('downloads').children.length,0);
  assert.equal(b.elements.get('plots').hidden,true);assert.equal(b.elements.get('run').disabled,true);
  assert.match(b.elements.get('message').textContent,/source failure/);
});
test('artifact failure stays visible and language change cannot re-enable stale run',async()=>{
  const b=boot();await settle();b.failDetail();await b.elements.get('refresh').onclick();b.elements.get('lang').onclick();
  assert.equal(b.elements.get('run').disabled,true);assert.match(b.elements.get('message').textContent,/artifact failure/);
});

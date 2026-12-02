// DOM/network software contracts only; not browser or scientific evidence.
const assert=require('node:assert/strict'),test=require('node:test'),vm=require('node:vm');
const {spawnSync}=require('node:child_process');
const code=spawnSync('.venv/Scripts/python.exe',['-X','utf8','-c',
 'from arspectwin.platform.m1_research_overview_assets import JS; print(JS)'],{encoding:'utf8'});
assert.equal(code.status,0,code.stderr);
const settle=()=>new Promise(resolve=>setImmediate(resolve));
function boot({deferred=false}={}){
 const elements=new Map(),calls=[];let fail=false,resolvePending;
 function el(){return {textContent:'',children:[],className:'',disabled:false,hidden:false,
  replaceChildren(...v){this.children=v;},append(...v){this.children.push(...v);},
  setAttribute(k,v){this[k]=v;}};}
 const id='a'.repeat(64),prefix='/saved-research/'+id+'/precision/';
 const meta={schema_version:'1.0.0',snapshot_id:id,verified_at:'2026-10-08T00:00:00Z',
  unique_source_files:1,scientific_calls:0,array_decodes:0,report_regenerations:0,reports:[{
  key:'precision',family:'precision',step:142,study_status:'completed_with_retained_blocks_or_limits',
  creation_status:'rendered_pending_visual_review',historical_new_fits:96,source_bindings:1,
  file_count:16,historical_counters:{optimizer_attempts:288},historical_budget:{optimizer_attempts_upper_bound:288},
  table:{columns:['scenario','mean_absolute_T_error_K','status_counts'],rows:[['<script>toy</script>',437.756,{boundary_limited:1}]]},
  figures:['first','second','third'].map(name=>({name,png:prefix+name+'.png',svg:prefix+name+'.svg'})),
  documents:{zh:prefix+'results.zh.md',en:prefix+'results.en.md'},
  downloads:[{name:'center-contrasts.csv',url:prefix+'center-contrasts.csv'}]}]};
 const context={location:{pathname:'/index.zh.html'},document:{documentElement:{},title:'',
 getElementById(id){if(!elements.has(id))elements.set(id,el());return elements.get(id);},createElement:el},
 async fetch(url,options){calls.push({url,options});if(fail)throw Error('fixture failure');
 if(deferred&&url==='/api/catalog')await new Promise(resolve=>{resolvePending=resolve;});
 return {ok:true,json:async()=>meta,text:async()=>'<script>original report text</script>'};}};
 vm.createContext(context);vm.runInContext(code.stdout,context);
 return {elements,calls,meta,context,fail(){fail=true;},release(){resolvePending();}};
}
function nodes(n){return [n,...n.children.flatMap(nodes)];}
function texts(b,id){return nodes(b.elements.get(id)).map(n=>n.textContent);}
test('GET-only startup, 0 science, retained statuses, safe literal saved scalars',async()=>{
 const b=boot();await settle();assert.equal(b.calls.length,1);assert.equal(b.calls[0].url,'/api/catalog');
 assert.equal(b.calls[0].options.method,undefined);assert.equal(b.elements.get('metrics').children[3].children[0].textContent,0);
 assert.ok(texts(b,'study').includes('<script>toy</script>'));
 assert.ok(texts(b,'study').includes('completed_with_retained_blocks_or_limits'));
 assert.ok(texts(b,'study').includes('rendered_pending_visual_review'));
 assert.equal(nodes(b.elements.get('study')).filter(n=>n.src).length,3);
 assert.match(b.elements.get('scope').textContent,/不是五套独立实验/);
});
test('language switch changes report links without catalog reads or scientific POST',async()=>{
 const b=boot();await settle();b.elements.get('lang').onclick();assert.equal(b.calls.length,1);
 assert.equal(b.elements.get('title').textContent,'Read-only research overview');
 const first=nodes(b.elements.get('study')).find(n=>n.download==='results.en.md');
 assert.ok(first.href.endsWith('/results.en.md'));
 assert.match(texts(b,'study').join(' '),/not a 37.56% accuracy gain/);
 const read=nodes(b.elements.get('study')).find(n=>n.textContent==='Read original English report here');
 await read.onclick();assert.equal(b.calls.length,2);assert.ok(b.calls[1].url.endsWith('/results.en.md'));
 assert.ok(texts(b,'study').includes('<script>original report text</script>'));
});
test('source failure clears stale tables, figures, report links; no automatic retry',async()=>{
 const b=boot();await settle();b.fail();await b.elements.get('refresh').onclick();
 for(const id of ['metrics','study','navigation'])assert.equal(b.elements.get(id).children.length,0);
 assert.equal(b.elements.get('snapshot').textContent,'');assert.equal(b.calls.length,2);
 b.elements.get('lang').onclick();assert.equal(b.calls.length,2);
 assert.equal(b.elements.get('study').children.length,0);assert.match(b.elements.get('message').textContent,/stale/);
});
test('image delivery failure drops all links without retry',async()=>{
 const b=boot();await settle();const img=nodes(b.elements.get('study')).find(n=>n.src);img.onerror();
 assert.equal(b.elements.get('study').children.length,0);assert.equal(b.calls.length,1);
});
test('language switch during pending refresh does not discard successful response',async()=>{
 const b=boot({deferred:true});await settle();b.elements.get('lang').onclick();b.release();await settle();
 assert.equal(b.elements.get('title').textContent,'Read-only research overview');
 assert.equal(b.elements.get('navigation').children.length,1);assert.equal(b.calls.length,1);
});
test('untrusted URL cannot become a download link',async()=>{
 const b=boot();await settle();b.meta.reports[0].figures[0].png='https://untrusted.test/p.png';
 await b.elements.get('refresh').onclick();assert.equal(b.elements.get('study').children.length,0);
 assert.match(b.elements.get('message').textContent,/失败/);
});

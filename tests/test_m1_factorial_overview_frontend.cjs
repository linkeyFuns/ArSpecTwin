// Saved-display contracts; not browser or physics evidence.
const assert=require('node:assert/strict'),test=require('node:test'),vm=require('node:vm');
const {spawnSync}=require('node:child_process');
const code=spawnSync('.venv/Scripts/python.exe',['-X','utf8','-c',
 'from arspectwin.platform.m1_factorial_overview_assets import JS; print(JS)'],{encoding:'utf8'});
assert.equal(code.status,0,code.stderr);
const settle=()=>new Promise(resolve=>setImmediate(resolve));
function boot(){
 const elements=new Map(),calls=[];let fail=false;
 function el(tag=''){return {tag,textContent:'',children:[],className:'',disabled:false,hidden:false,
  replaceChildren(...v){this.children=v;},append(...v){this.children.push(...v);},setAttribute(k,v){this[k]=v;}};}
 const id='a'.repeat(64),prefix='/saved-research/'+id+'/factorial/';
 const columns=['point_index','scenario','sample_sd','status_counts'];
 const groups=Array.from({length:42},(_,i)=>[Math.floor(i/7),'case-'+i,i===0?null:3,{boundary_limited:1}]);
 const sections=[{key:'point-statistics',point_filtered:true,columns,rows:groups},
  ...['precision','center'].map((key,i)=>({key,point_filtered:false,columns:['scenario','reference','mean_T_shift_K'],
   rows:Array.from({length:i?4:3},()=>['weak-case','same-precision-aligned',5])})),
  {key:'interaction',point_filtered:true,columns:['point_index','mean_interaction_T_K'],
   rows:Array.from({length:12},(_,i)=>[Math.floor(i/2),5])}];
 const meta={schema_version:'1.0.0',snapshot_id:id,verified_at:'2026-10-08T00:00:00Z',
  unique_source_files:1,scientific_calls:0,array_decodes:0,report_regenerations:0,reports:[{
  key:'factorial',family:'factorial',step:144,study_status:'completed_with_retained_blocks_or_limits',
  creation_status:'rendered_pending_visual_review',historical_new_fits:48,source_bindings:1,file_count:18,
  historical_counters:{optimizer_attempts:144},historical_budget:{optimizer_attempts_upper_bound:144},
  table:{columns:['scenario','reused'],rows:[['<script>saved literal</script>',false]]},sections,
  source_points:Array.from({length:6},(_,i)=>({point_index:i,temperature_K:14500,velocity_sigma_m_s:9000})),
  figures:['first','second','third'].map(name=>({name,png:prefix+name+'.png',svg:prefix+name+'.svg'})),
  documents:{zh:prefix+'results.zh.md',en:prefix+'results.en.md'},
  downloads:[{name:'point-interactions.csv',url:prefix+'point-interactions.csv'}]}]};
 const context={location:{pathname:'/index.zh.html'},document:{documentElement:{},title:'',
  getElementById(id){if(!elements.has(id))elements.set(id,el());return elements.get(id);},createElement:el},
  async fetch(url,options){calls.push({url,options});if(fail)throw Error('fixture failure');
   return {ok:true,json:async()=>meta,text:async()=>'<script>original report text</script>'};}};
 vm.createContext(context);vm.runInContext(code.stdout,context);
 return {elements,calls,meta,context,fail(){fail=true;}};
}
function nodes(n){return [n,...n.children.flatMap(nodes)];}
function find(b,id){return nodes(b.elements.get('study')).find(n=>n.id===id);}
function texts(b,id='study'){return nodes(b.elements.get(id)).map(n=>n.textContent);}
function rowCount(b,key){return nodes(find(b,'saved-'+key)).find(n=>n.tag==='tbody').children.length;}

test('four saved sections and seven source-filter options, startup GET only',async()=>{
 const b=boot();await settle();assert.equal(b.calls.length,1);
 assert.deepEqual(['point-statistics','precision','center','interaction'].map(k=>rowCount(b,k)),[42,3,4,12]);
 assert.equal(find(b,'point-filter').children.length,7);
 assert.ok(texts(b).includes('<script>saved literal</script>'));
 assert.match(texts(b,'scope').join(' '),/不是六套独立实验/);
 assert.ok(texts(b).includes('—')); // Null remains visible, not removed.
});
test('point filtering changes only saved point tables; no network or statistics call',async()=>{
 const b=boot();await settle();const select=find(b,'point-filter');select.value='1';select.onchange();
 assert.deepEqual(['point-statistics','precision','center','interaction'].map(k=>rowCount(b,k)),[7,3,4,2]);
 assert.equal(b.calls.length,1);select.value='all';select.onchange();assert.equal(rowCount(b,'point-statistics'),42);
});
test('English switch and report reader keep explicit references and safe raw text',async()=>{
 const b=boot();await settle();b.elements.get('lang').onclick();
 assert.equal(b.calls.length,1);assert.equal(b.elements.get('title').textContent,'Read-only research overview');
 assert.match(texts(b).join(' '),/Fixed-center precision/);assert.match(texts(b).join(' '),/Fixed-precision center/);
 assert.ok(texts(b).includes('same-precision-aligned'));
 const read=nodes(b.elements.get('study')).find(n=>n.textContent==='Read original English report here');
 await read.onclick();assert.equal(b.calls.length,2);assert.ok(b.calls[1].url.endsWith('results.en.md'));
 assert.ok(texts(b).includes('<script>original report text</script>'));
});
test('failed manual verification clears tables, filters, images and links without retries',async()=>{
 const b=boot();await settle();b.fail();await b.elements.get('refresh').onclick();
 assert.equal(b.calls.length,2);
 for(const id of ['study','navigation','metrics'])assert.equal(b.elements.get(id).children.length,0);
 assert.equal(b.elements.get('snapshot').textContent,'');
});
test('image delivery failure invalidates all saved sections',async()=>{
 const b=boot();await settle();nodes(b.elements.get('study')).find(n=>n.src).onerror();
 assert.equal(b.elements.get('study').children.length,0);assert.equal(b.calls.length,1);
});
test('unregistered URL never becomes a link or image',async()=>{
 const b=boot();await settle();b.meta.reports[0].figures[0].png='https://untrusted.test/a.png';
 await b.elements.get('refresh').onclick();assert.equal(b.elements.get('study').children.length,0);
 assert.match(b.elements.get('message').textContent,/失败/);
});

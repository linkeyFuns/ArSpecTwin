// Software DOM fixtures only; no atomic/experimental data or actual browser claims.
const assert=require('node:assert/strict'),{test}=require('node:test'),{spawnSync}=require('node:child_process'),vm=require('node:vm');
const source=spawnSync('.venv/Scripts/python.exe',['-X','utf8','-c','from arspectwin.platform.m1_archive_assets import JS; print(JS)'],{encoding:'utf8'});
assert.equal(source.status,0,source.stderr);
function fixture(){
 const elements=new Map(),calls=[];let fail=false;
 const ctx={clearRect(){},fillText(){},beginPath(){},moveTo(){},lineTo(){},stroke(){}};
 const element=()=>({children:[],textContent:'',value:'',disabled:false,width:1100,height:330,replaceChildren(){this.children=[];this.value='';},append(v){this.children.push(v);},getContext:()=>ctx});
 const document={documentElement:{lang:'zh'},getElementById(id){if(!elements.has(id))elements.set(id,element());return elements.get(id);},createElement:element};
 const entry={entry_key:'archive-software',kind:'recovery_run',directory:'software-only/run',saved_status:'paired',registration_status:'verified_at_registration',error:null};
 const catalog={archive_id:'software-only',created_utc:'software timestamp',entries:[entry],relations:[],source_validation:'on_selection_not_catalog'};
 const view={entry,state:{status:'paired'},verified_outputs:true,observations:[{observation_id:'software:0'},{observation_id:'software:1'}],parameters:[{observation_id:'software:0',method_id:'software-arm',name:'software-value',unit_SI:'1',value_SI:-1,is_fixed:true,status:'retained',warnings:[]},{observation_id:'software:1',method_id:'software-arm',name:'software-value',unit_SI:'1',value_SI:null,is_fixed:false,status:'blocked',warnings:[]}],curve_observation_ids:['software:0'],downloads:{'result.csv':'result.csv'}};
 const curve={observation_id:'software:0',fit_wavelength_bounds_m:[1,3],pixel_edges_m:[1,2,3],observed_counts:[1,-1],predicted_counts:{joint_shapes:[1,null]},weighted_residual:{joint_shapes:[0,null]}};
 const context={document,location:{pathname:'/archive/index.zh.html'},fetch:async(url,options)=>{calls.push([url,options]);return {ok:!fail,text:async()=> 'software-only drift',json:async()=>url.endsWith('/catalog')?catalog:url.includes('/curve/')?curve:view};}};
 vm.createContext(context);vm.runInContext(source.stdout,context);
 return {elements,calls,click:id=>elements.get(id).onclick(),change:(id,value)=>{elements.get(id).value=value;return elements.get(id).onchange();},drift:()=>fail=true};
}
const settle=()=>new Promise(resolve=>setImmediate(resolve));
test('history browsing, language and filters only send GET and never poll',async()=>{const f=fixture();await settle();await f.click('language');await f.change('kind','recovery');await f.click('refresh');assert.ok(f.calls.every(c=>c[1]?.method!== 'POST'));assert.match(f.elements.get('title').textContent,/read-only/);assert.equal(f.elements.get('parameters').children[0].children[3].textContent,'-1.000000e+0');assert.match(f.elements.get('parameters').children[0].children[4].textContent,/Fixed/);});
test('observation selection preserves nulls and does not fabricate missing curves',async()=>{const f=fixture();await settle();const before=f.calls.filter(c=>c[0].includes('/curve/')).length;await f.change('observation','software:1');assert.equal(f.elements.get('parameters').children[0].children[3].textContent,'—');assert.equal(f.calls.filter(c=>c[0].includes('/curve/')).length,before);assert.match(f.elements.get('curveStatus').textContent,/没有/);});
test('source read failure clears stale parameters, plots, previews and downloads',async()=>{const f=fixture();await settle();assert.equal(f.elements.get('downloads').children.length,1);f.drift();await f.click('refresh');for(const id of ['parameters','downloads','previews'])assert.equal(f.elements.get(id).children.length,0);assert.equal(f.elements.get('entry').disabled,true);assert.match(f.elements.get('status').textContent,/旧结果/);});

// Software-only DOM fixtures; never substitutes for actual GUI confirmation.
const assert=require("node:assert/strict"),{spawnSync}=require("node:child_process"),{test}=require("node:test"),vm=require("node:vm");
const source=spawnSync(".venv/Scripts/python.exe",["-X","utf8","-c","from arspectwin.platform.m1_native_status_assets import JS; print(JS)"],{encoding:"utf8"});
assert.equal(source.status,0,source.stderr);
function fixture(status="completed") {
 const elements=new Map(),calls=[],timers=[];let active=true;
 function element(){return {children:[],textContent:"",value:"",disabled:false,replaceChildren(){this.children=[];this.value="";},append(v){this.children.push(v);}};}
 const document={documentElement:{lang:"zh"},getElementById(id){if(!elements.has(id))elements.set(id,element());return elements.get(id);},createElement:element};
 const state={run_id:"a".repeat(32),status,counts:{},error:null};
 const context={document,location:{pathname:"/native/index.zh.html"},confirm:()=>false,crypto:{randomUUID:()=>"software-key"},
   setTimeout:fn=>{timers.push(fn);return timers.length;},clearTimeout:()=>{},
   fetch:async(url,opts)=>{calls.push([url,opts]);return {ok:true,json:async()=>url.endsWith("catalog")?
     {busy:active,model_ids:[],jobs:[{job_key:"software",job_id:"software",available:true,status:"completed"}]}:
     url==="/api/native/runs"?{runs:[state]}:{state,observations:[],predictions:[],downloads:[]}};}};
 vm.createContext(context);vm.runInContext(source.stdout,context);
 return {elements,calls,timers,changeLanguage:()=>elements.get("language").onclick(),complete:()=>{state.status="completed";active=false;return elements.get("refresh").onclick();}};
}
const settle=()=>new Promise(resolve=>setImmediate(resolve));
test("completion beats stale busy catalog and language switch updates the top notice",async()=>{
 const f=fixture();await settle();assert.match(f.elements.get("status").textContent,/批次已结束/);
 assert.equal(f.elements.get("predict").disabled,false);f.changeLanguage();
 assert.match(f.elements.get("status").textContent,/batch finished/);assert.equal(f.timers.length,0);
 assert.equal(f.calls.filter(c=>c[1]?.method==="POST").length,0);
});
test("running to terminal refresh changes the notice without another prediction",async()=>{
 const f=fixture("running");await settle();assert.match(f.elements.get("status").textContent,/后台运行/);
 assert.equal(f.elements.get("predict").disabled,true);assert.equal(f.timers.length,1);
 await f.complete();assert.match(f.elements.get("status").textContent,/批次已结束/);
 assert.equal(f.elements.get("predict").disabled,false);assert.equal(f.calls.filter(c=>c[1]?.method==="POST").length,0);
});

// Software-only DOM fixtures; navigation never submits scientific work.
const assert = require("node:assert/strict");
const {spawnSync} = require("node:child_process");
const {test} = require("node:test");
const vm = require("node:vm");
const source = spawnSync(".venv/Scripts/python.exe", ["-X", "utf8", "-c",
  "from arspectwin.platform.m1_portal_assets import JS; print(JS)"], {encoding:"utf8"});
assert.equal(source.status, 0, source.stderr);
function fixture(){
  const elements=new Map(),calls=[];
  function element(){return {children:[],textContent:"",disabled:false,replaceChildren(){this.children=[];},append(v){this.children.push(v);},removeAttribute(name){delete this[name];}};}
  const document={documentElement:{lang:"zh"},getElementById(id){if(!elements.has(id))elements.set(id,element());return elements.get(id);},createElement:element};
  const metadata={registry:{learning:{models:[{model_id:"software-only",alpha:1,feature_count:3,sha256:"software-hash"}],run_id:"software-run",observation_count:4,eligible_observation_count:3,physical_group_count:3,manifest_sha256:"software-manifest"},source_binding_count:5},runtime:{urls:{simulation:"http://127.0.0.1:1",prediction:"http://127.0.0.1:2"},output_directory:"software-session"},stop_token:"software-stop"};
  let fail=false;
  const context={document,location:{pathname:"/index.zh.html"},confirm:()=>true,fetch:async(url,opts)=>{calls.push([url,opts]);return {ok:!fail,json:async()=>metadata,text:async()=>"software drift"};}};
  vm.createContext(context);vm.runInContext(source.stdout,context);
  return {elements,calls,click:id=>elements.get(id).onclick(),drift(){fail=true;}};
}
const settle=()=>new Promise(resolve=>setImmediate(resolve));
test("navigation and language changes never submit predictions or jobs",async()=>{
  const f=fixture();await settle();assert.equal(f.calls.length,1);assert.equal(f.calls[0][0],"/api/meta");
  assert.equal(f.elements.get("simulation").href,"http://127.0.0.1:1/index.zh.html");
  await f.click("language");assert.equal(f.elements.get("simulation").href,"http://127.0.0.1:1/index.en.html");
  assert.equal(f.elements.get("prediction").href,"http://127.0.0.1:2/?lang=en");
  assert.equal(f.calls.length,1);assert.match(f.elements.get("simText").textContent,/NOT the latest/);
});
test("source drift disables links and clears cached version table",async()=>{
  const f=fixture();await settle();f.drift();await f.click("refresh");
  assert.equal(f.elements.get("prediction").href,undefined);assert.equal(f.elements.get("models").children.length,0);
  assert.equal(f.elements.get("stop").disabled,true);assert.match(f.elements.get("status").textContent,/software drift/);
});
test("only explicit owned-stop action sends bounded capability POST",async()=>{
  const f=fixture();await settle();await f.click("stop");
  const post=f.calls.find(c=>c[1]?.method==="POST");assert.equal(post[0],"/api/session/stop");
  assert.equal(post[1].headers["X-ArSpec-Stop"],"software-stop");assert.equal(post[1].body,"{}");
  assert.equal(f.elements.get("stop").disabled,true);
});

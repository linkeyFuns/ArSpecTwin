// Software-only DOM fixtures. No physical data or scientific calculation.
const assert = require("node:assert/strict");
const {spawnSync} = require("node:child_process");
const {test} = require("node:test");
const vm = require("node:vm");
const source = spawnSync(".venv/Scripts/python.exe", ["-X", "utf8", "-c",
  "from arspectwin.learn.m1_prediction_browser_assets import JS; print(JS)"], {encoding:"utf8"});
assert.equal(source.status, 0, source.stderr);
const names = ["excitation_temperature_K", "total_upper_column_density_m2", "intrinsic_gaussian_sigma_m",
  "source_background_amplitude_W_m2_sr_m", "response_tilt_fraction", "background_slope_fraction"];
function fixture({delay=false}={}) {
  const elements=new Map(), calls=[], waiting=[];
  function element(){return {value:"",disabled:false,hidden:false,children:[],listeners:{},textContent:"",
    width:1150,height:310,replaceChildren(...v){this.children=v;this.value=v[0]?.value||"";},
    append(...v){this.children.push(...v);},addEventListener(n,f){this.listeners[n]=f;},click(){},
    getContext(){return {clearRect(){},fillText(){},beginPath(){},moveTo(){},lineTo(){},stroke(){}};}};}
  const document={documentElement:{lang:"zh"},getElementById(id){if(!elements.has(id))elements.set(id,element());return elements.get(id);},createElement:element};
  const rows=[0,1].map(i=>({global_sample_index:i,profile_id:"software-profile",frozen_split:"test",exposure_s:.1,
    source_physical_group:"software-group",noise_mode:i?"on":"off",status:"sampled",local_eligible_for_model:!!i,
    local_eligibility_reason:i?"eligible":"noise_off_reference"}));
  function output(i,model){return {model_id:model,status:i?"predicted":"excluded",result_kind:"stage107_saved_prediction",
    parameters:names.map((name,j)=>({name,unit_SI:j===2?"m":"1",value_SI:i?j+1:null,
      display_value:i?j+1:null,display_unit:j===2?"pm":"1"}))};}
  const catalogue={observations:rows,partitions:["test"],profiles:["software-profile"],models:[{model_id:"software-a",alpha:1},{model_id:"software-b",alpha:2}]};
  function view(i,model){return {observation:rows[i],model_available:true,contract:{feature_unit:"counts/s"},saved_result:output(i,model),
    spectrum:{pixel_centers_m:[1e-9,2e-9,3e-9],observed_counts:[1,2,3],usable_mask:[true,false,true],exposure_s:.1,wavelength_medium:"air"}};}
  let fail=false;
  const context={document,location:{search:""},URLSearchParams,Option:function(text,value){return {text,value};},
    fetch:async(url,options)=>{calls.push([url,options]);if(url==="/api/catalog")return {ok:true,json:async()=>catalogue};
      if(fail)return {ok:false,status:409,json:async()=>({error:"software source drift"})};
      if(url==="/api/predict"){const r=JSON.parse(options.body);return {ok:true,json:async()=>({...output(r.row_index,r.model_id),result_kind:"single_frozen_prediction",receipt_id:"software-receipt"})};}
      const q=new URLSearchParams(url.split("?")[1]),data=view(Number(q.get("index")),q.get("model"));
      if(delay)await new Promise(resolve=>waiting.push(resolve));return {ok:true,json:async()=>data};},
    Blob:class{},URL:{createObjectURL(){return "software-blob";},revokeObjectURL(){}},console};
  vm.createContext(context);vm.runInContext(source.stdout,context);
  return {elements,calls,change(id,value){elements.get(id).value=value;return elements.get(id).listeners.change();},
    release(){waiting.shift()?.();},drift(){fail=true;},click(id){return elements.get(id).listeners.click();}};
}
const settle=()=>new Promise(resolve=>setImmediate(resolve));
test("browse is read-only, excluded row survives, selected prediction is explicit",async()=>{
  const f=fixture();await settle();assert.equal(f.elements.get("parameters").children.length,6);
  await f.change("observation","0");assert.equal(f.elements.get("predict").disabled,true);assert.equal(f.calls.filter(c=>c[1]?.method==="POST").length,0);
  await f.change("observation","1");assert.equal(f.elements.get("predict").disabled,false);
  await f.click("predict");assert.equal(f.calls.filter(c=>c[1]?.method==="POST").length,1);
  assert.match(f.elements.get("result-status").textContent,/software-receipt/);
  assert.match(f.elements.get("parameters").children[2].children[3].textContent,/pm/);
  await f.click("language");assert.equal(f.elements.get("title").textContent,"Frozen-model predictions & spectra");
});
test("late observation response cannot replace current selection",async()=>{
  const f=fixture({delay:true});await settle();f.change("observation","0");await settle();
  f.release();await settle();assert.equal(f.elements.get("parameters").children.length,0);
  f.release();await settle();assert.match(f.elements.get("identity").textContent,/#0/);
});
test("source drift clears stale spectrum/results and disables use",async()=>{
  const f=fixture();await settle();await f.change("observation","1");f.drift();await f.change("model","software-b");
  assert.equal(f.elements.get("parameters").children.length,0);assert.equal(f.elements.get("download").disabled,true);
  assert.equal(f.elements.get("model").disabled,true);assert.equal(f.elements.get("error").hidden,false);
  assert.match(f.elements.get("error").textContent,/source drift/);
});

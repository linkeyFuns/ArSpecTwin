"use strict";
// Pure DOM/HTTP stubs; this test never controls a browser or runs a physical model.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
const source = fs.readFileSync(path.join(__dirname, "../src/arspectwin/datasets/templates/m1_dataset_browser.observation.js"), "utf8");
const nodes = new Map();
const node = id => {
  if (!nodes.has(id)) nodes.set(id, {textContent:"", value:"", selectedOptions:[], append(){}, replaceChildren(){}});
  return nodes.get(id);
};
node("task").value = "web-01234567890123456789";
node("task").selectedOptions = [{value:node("task").value, textContent:"old submitted label"}];
let unavailable = true;
const context = vm.createContext({document:{documentElement:{lang:"en"}, querySelector(){return {content:"fixture"};}, querySelectorAll(){return [];}, getElementById:node, createElement(){return {append(){}};}}, fetch:async()=>({ok:!unavailable, status:unavailable?409:200, json:async()=>unavailable?{error:"checkpoint transition"}:{status:"running", phase:"backend_build", read_only:false, execution_started:true, history:[], runner_error:null, observation_count:1, cpu_count_complete:true, new_cpu_propagation_count:0, optimizer_attempt_count:0, new_noise_draw_count:0, duration_s:null}})});
vm.runInContext(source.slice(0, source.indexOf('$("register").addEventListener')), context);
(async()=>{
  await vm.runInContext("refresh()", context);
  assert.match(node("message").textContent, /checkpoint transition/);
  assert.equal(node("run").disabled, true);
  unavailable = false;
  await vm.runInContext("refresh()", context);
  assert.equal(node("message").textContent, "");
  assert.match(node("task").selectedOptions[0].textContent, /Running/);
  await vm.runInContext('action(async()=>{throw new Error("mutation rejected");})', context);
  assert.match(node("message").textContent, /mutation rejected/);
  await vm.runInContext("refresh()", context);
  assert.match(node("message").textContent, /mutation rejected/);
  console.log("PASS: transient checkpoint warning clears; task label follows state; real operation errors remain");
})().catch(error=>{console.error(error);process.exitCode=1;});

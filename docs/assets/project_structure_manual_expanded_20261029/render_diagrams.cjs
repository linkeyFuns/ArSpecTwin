// Local rendering of the expanded manual only. No document uploads or platform startup.
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),crypto=require('node:crypto');
const {chromium}=require('C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1025-760-0_26.1025.760.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules/playwright');
const out=__dirname,root=path.resolve(out,'../../..');
async function main(){
  const library=path.join(os.tmpdir(),'arspectwin-manual-mermaid-10.9.3.js');
  const url='https://cdn.jsdelivr.net/npm/mermaid@10.9.3/dist/mermaid.min.js';
  if(!fs.existsSync(library)){
    const response=await fetch(url,{signal:AbortSignal.timeout(30000)});
    if(!response.ok)throw new Error(`Mermaid HTTP ${response.status}`);
    fs.writeFileSync(library,Buffer.from(await response.arrayBuffer()));
  }
  const browser=await chromium.launch({channel:'msedge',headless:true,chromiumSandbox:true});
  const checks=[];
  const priorPath=path.join(out,'diagram_checks.json');
  const prior=fs.existsSync(priorPath)?JSON.parse(fs.readFileSync(priorPath,'utf8')):{checks:[]};
  try{
    const page=await browser.newPage({viewport:{width:1800,height:1200}});
    await page.setContent('<!doctype html><html><body style="margin:8px;background:white"></body></html>');
    await page.addScriptTag({path:library});
    await page.evaluate(()=>mermaid.initialize({startOnLoad:false,securityLevel:'strict',theme:'base',
      themeVariables:{primaryColor:'#e8f0f7',primaryTextColor:'#172b3a',primaryBorderColor:'#35566e',
        lineColor:'#35566e',fontFamily:'Arial, Microsoft YaHei, sans-serif'},flowchart:{htmlLabels:false}}));
    for(const lang of ['zh','en']){
      const source=fs.readFileSync(path.join(root,`docs/project_structure_manual_expanded_20261029.${lang}.md`),'utf8').replace(/\r\n/g,'\n');
      const definitions=[...source.matchAll(/```mermaid\n([\s\S]*?)```/g)].map(m=>m[1]);
      if(definitions.length!==21)throw new Error(`Expected 21 diagrams for ${lang}, found ${definitions.length}`);
      for(let i=0;i<definitions.length;i++){
        const id=`diagram-${lang}-${String(i+1).padStart(2,'0')}`,definition=definitions[i];
        const definitionHash=crypto.createHash('sha256').update(definition).digest('hex');
        const earlier=(prior.checks||[]).find(r=>r.id===id&&r.definition_sha256===definitionHash&&r.parsed&&r.rendered);
        if(earlier&&['.svg','.png','.mmd'].every(ext=>fs.existsSync(path.join(out,id+ext)))){
          checks.push({...earlier,reused_unchanged_render:true});continue;
        }
        const result=await page.evaluate(async({definition,id})=>{
          await mermaid.parse(definition);
          const rendered=await mermaid.render(id,definition);
          document.body.innerHTML=rendered.svg;
          const svg=document.querySelector('svg');
          return {svg:rendered.svg,viewBox:svg.getAttribute('viewBox'),texts:svg.querySelectorAll('text').length};
        },{definition,id});
        fs.writeFileSync(path.join(out,id+'.mmd'),definition);
        fs.writeFileSync(path.join(out,id+'.svg'),result.svg);
        await page.locator('svg').screenshot({path:path.join(out,id+'.png')});
        checks.push({id,parsed:true,rendered:true,viewBox:result.viewBox,texts:result.texts,
          definition_sha256:definitionHash});
      }
    }
    fs.writeFileSync(path.join(out,'diagram_checks.json'),JSON.stringify({status:'passed',library:url,
      library_sha256:crypto.createHash('sha256').update(fs.readFileSync(library)).digest('hex'),
      engine:'local Edge via bundled Playwright',document_upload:false,checks},null,2));
    console.log(JSON.stringify({status:'passed',diagrams:checks.length}));
  }finally{await browser.close();}
}
main().catch(error=>{fs.writeFileSync(path.join(out,'diagram_checks.json'),JSON.stringify({status:'failed',error:String(error)},null,2));console.error(error);process.exitCode=1;});

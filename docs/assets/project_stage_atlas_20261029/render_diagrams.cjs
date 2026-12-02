// Render new stage diagrams; reuse prior diagrams only by exact definition and library identity.
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),crypto=require('node:crypto');
const {chromium}=require('C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1025-760-0_26.1025.760.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules/playwright');
const out=__dirname,root=path.resolve(out,'../../..');
async function main(){
  const previous=path.join(root,'docs/assets/project_structure_manual_expanded_20261029');
  const old=JSON.parse(fs.readFileSync(path.join(previous,'diagram_checks.json'),'utf8'));
  const library=path.join(os.tmpdir(),'arspectwin-manual-mermaid-10.9.3.js');
  if(!fs.existsSync(library)){
    const r=await fetch(old.library,{signal:AbortSignal.timeout(30000)});
    if(!r.ok)throw new Error(`MermaidHTTP${r.status}`);
    fs.writeFileSync(library,Buffer.from(await r.arrayBuffer()));
  }
  const libraryHash=crypto.createHash('sha256').update(fs.readFileSync(library)).digest('hex');
  if(old.status!=='passed'||libraryHash!==old.library_sha256)throw new Error('Verified matching Mermaid library required');
  const browser=await chromium.launch({channel:'msedge',headless:true,chromiumSandbox:true});
  const checks=[];
  try{
    const page=await browser.newPage({viewport:{width:1800,height:1200}});
    await page.setContent('<!doctype html><html><body style="margin:8px;background:white"></body></html>');
    await page.addScriptTag({path:library});
    await page.evaluate(()=>mermaid.initialize({startOnLoad:false,securityLevel:'strict',theme:'base',
      themeVariables:{primaryColor:'#e8f0f7',primaryTextColor:'#172b3a',primaryBorderColor:'#35566e',
        lineColor:'#35566e',fontFamily:'Arial, Microsoft YaHei, sans-serif'},flowchart:{htmlLabels:false}}));
    for(const lang of ['zh','en']){
      const text=fs.readFileSync(path.join(root,`docs/project_stage_atlas_20261029.${lang}.md`),'utf8').replace(/\r\n/g,'\n');
      const definitions=[...text.matchAll(/```mermaid\n([\s\S]*?)```/g)].map(m=>m[1]);
      if(definitions.length!==38)throw new Error(`Expected38for${lang},found${definitions.length}`);
      for(let i=0;i<definitions.length;i++){
        const definition=definitions[i],id=`diagram-${lang}-${String(i+1).padStart(2,'0')}`;
        const hash=crypto.createHash('sha256').update(definition).digest('hex');
        const same=old.checks.find(r=>r.id.startsWith(`diagram-${lang}-`)&&r.definition_sha256===hash&&r.parsed&&r.rendered);
        fs.writeFileSync(path.join(out,id+'.mmd'),definition);
        if(same){
          for(const ext of ['.svg','.png'])fs.copyFileSync(path.join(previous,same.id+ext),path.join(out,id+ext));
          checks.push({...same,id,reused_from:same.id,new_render:false});
          continue;
        }
        const result=await page.evaluate(async({definition,id})=>{
          await mermaid.parse(definition);
          const r=await mermaid.render(id,definition);
          document.body.innerHTML=r.svg;
          const svg=document.querySelector('svg');
          return {svg:r.svg,viewBox:svg.getAttribute('viewBox'),texts:svg.querySelectorAll('text').length};
        },{definition,id});
        fs.writeFileSync(path.join(out,id+'.svg'),result.svg);
        await page.locator('svg').screenshot({path:path.join(out,id+'.png')});
        checks.push({id,parsed:true,rendered:true,new_render:true,viewBox:result.viewBox,texts:result.texts,definition_sha256:hash});
      }
    }
    const result={status:'passed',library:old.library,library_sha256:libraryHash,document_upload:false,
      new_renders:checks.filter(r=>r.new_render).length,reused_renders:checks.filter(r=>!r.new_render).length,checks};
    fs.writeFileSync(path.join(out,'diagram_checks.json'),JSON.stringify(result,null,2));
    console.log(JSON.stringify({status:result.status,new_renders:result.new_renders,reused_renders:result.reused_renders}));
  }finally{await browser.close();}
}
main().catch(e=>{fs.writeFileSync(path.join(out,'diagram_checks.json'),JSON.stringify({status:'failed',error:String(e)},null,2));console.error(e);process.exitCode=1;});

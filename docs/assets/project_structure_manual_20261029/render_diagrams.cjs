// Validate local Mermaid definitions and export SVGs. No project data is sent to a service.
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const crypto = require('node:crypto');
const { chromium } = require('C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1025-760-0_26.1025.760.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules/playwright');
const out = __dirname;
const root = path.resolve(out, '../../..');
async function main() {
  const url = 'https://cdn.jsdelivr.net/npm/mermaid@10.9.3/dist/mermaid.min.js';
  const response = await fetch(url, {signal: AbortSignal.timeout(30000)});
  if (!response.ok) throw new Error(`Mermaid download HTTP ${response.status}`);
  const bytes = Buffer.from(await response.arrayBuffer());
  const library = path.join(os.tmpdir(), 'arspectwin-manual-mermaid-10.9.3.js');
  fs.writeFileSync(library, bytes);
  const browser = await chromium.launch({channel:'msedge', headless:true, chromiumSandbox:true});
  const checks = [];
  try {
    const page = await browser.newPage({viewport:{width:1800,height:1000}});
    await page.setContent('<!doctype html><html><body style="background:white"></body></html>');
    await page.addScriptTag({path:library});
    await page.evaluate(() => mermaid.initialize({startOnLoad:false,securityLevel:'strict',theme:'base',
      themeVariables:{primaryColor:'#e8f0f7',primaryTextColor:'#172b3a',primaryBorderColor:'#35566e',
        lineColor:'#35566e',fontFamily:'Arial, Microsoft YaHei, sans-serif'},
      flowchart:{htmlLabels:false}}));
    for (const lang of ['zh','en']) {
      const content = fs.readFileSync(path.join(root,`docs/project_structure_manual_20261029.${lang}.md`),'utf8');
      const diagrams = [...content.matchAll(/```mermaid\n([\s\S]*?)```/g)].map(m=>m[1]);
      for (let i=0;i<diagrams.length;i++) {
        const id=`diagram-${lang}-${String(i+1).padStart(2,'0')}`;
        const result = await page.evaluate(async ({definition,id}) => {
          await mermaid.parse(definition);
          const rendered=await mermaid.render(id,definition);
          document.body.innerHTML=rendered.svg;
          const svg=document.querySelector('svg');
          return {svg:rendered.svg,viewBox:svg.getAttribute('viewBox'),text:svg.textContent,
            textElements:svg.querySelectorAll('text').length};
        },{definition:diagrams[i],id});
        fs.writeFileSync(path.join(out,id+'.mmd'),diagrams[i]);
        fs.writeFileSync(path.join(out,id+'.svg'),result.svg);
        if (i===0) await page.screenshot({path:path.join(out,`overview-${lang}.png`),fullPage:true});
        checks.push({id,parsed:true,rendered:true,viewBox:result.viewBox,textElements:result.textElements});
      }
    }
    fs.writeFileSync(path.join(out,'diagram_checks.json'),JSON.stringify({status:'passed',library:url,
      library_sha256:crypto.createHash('sha256').update(bytes).digest('hex'),engine:'installed Edge via bundled Playwright',
      document_upload:false,diagrams:checks,visual_inspection:'overview screenshots available; see delivery limitations'},null,2));
    console.log(JSON.stringify({status:'passed',diagrams:checks.length}));
  } finally {await browser.close();}
}
main().catch(error=>{fs.writeFileSync(path.join(out,'diagram_checks.json'),JSON.stringify({status:'failed',error:String(error)},null,2));console.error(error);process.exitCode=1;});

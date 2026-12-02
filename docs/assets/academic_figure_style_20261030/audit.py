"""Unchanged installed PDF audits plus explicit project-v2 typography checks."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import json
import subprocess
import hashlib
from xml.etree import ElementTree as ET
import pymupdf
from PIL import Image,ImageDraw

HERE=Path(__file__).resolve().parent
PY='C:/Users/15418/.workbuddy/binaries/python/envs/default/Scripts/python.exe'
SKILLS=Path('C:/Users/15418/.workbuddy/skills')
STATION=Path('C:/Users/15418/WorkBuddy/AI for plasmas/figures/workstation')
spec=importlib.util.spec_from_file_location('project_figure_renderer',HERE/'render.py')
renderer=importlib.util.module_from_spec(spec);spec.loader.exec_module(renderer)

def audit(svg):
    identifier=svg.stem
    own=renderer.preflight(svg)
    if own['errors']:raise ValueError(own)
    records={}
    for name,script,args in [
        ('svg',SKILLS/'nature-figure/scripts/audit_svg_schematic.py',[str(svg),'--json']),
        ('pdf_text',SKILLS/'nature-figure/scripts/audit_pdf_text.py',[str(svg.with_suffix('.pdf')),'--json']),
        ('raw_collisions',SKILLS/'nature-figure/scripts/audit_figure_collisions.py',[str(svg.with_suffix('.pdf')),'--json']),
        ('line_trace_collisions',STATION/'audit_pdf_lines.py',[str(svg.with_suffix('.pdf')),'--json'])]:
        p=subprocess.run([PY,'-X','utf8',str(script),*args],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=90)
        records[name]={'exit_code':p.returncode,'output':p.stdout,'stderr':p.stderr}
    pdf=pymupdf.open(svg.with_suffix('.pdf'))
    spans=[s for b in pdf[0].get_text('dict')['blocks'] if 'lines' in b for l in b['lines'] for s in l['spans']]
    sizes=sorted({round(s['size'],2) for s in spans})
    fonts=[{'name':f[3],'embedded_bytes':len(pdf.extract_font(f[0])[3])} for f in pdf[0].get_fonts(full=True)]
    typography_errors=[]
    if not set(sizes)<={7.,8.,9.,10.}:typography_errors.append('unexpected final-size font')
    if any(f['embedded_bytes']==0 for f in fonts):typography_errors.append('unembedded font')
    if any('\ufffd' in s['text'] for s in spans):typography_errors.append('replacement glyph')
    if abs(pdf[0].rect.width-425.1968504)>.01:typography_errors.append('incorrect 150mm width')
    result={'file':identifier,'preflight':own,'pdf_sizes_pt':sizes,'fonts':fonts,'typography_errors':typography_errors,'installed_audits':records}
    (HERE/'qa').mkdir(exist_ok=True)
    (HERE/'qa'/f'{identifier}.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Checked',identifier,flush=True)
    return result

if __name__=='__main__':
    with ThreadPoolExecutor(max_workers=4) as pool:records=list(pool.map(audit,sorted((HERE/'figures').glob('*.svg'))))
    errors=[(r['file'],k) for r in records for k,v in r['installed_audits'].items() if v['exit_code'] and k!='raw_collisions']
    errors += [(r['file'],e) for r in records for e in r['typography_errors']]
    # A broken script-size or italic rule must be rejected, independent of geometry.
    baseline=HERE/'figures/principle-03-en.svg'
    bad=ET.parse(baseline)
    for element in bad.getroot().iter():
        if element.get('data-style-role')=='roman-script':element.set('font-size','10');break
    badfile=HERE/'negative-typography.svg';bad.write(badfile,encoding='utf-8',xml_declaration=True)
    negative=renderer.preflight(badfile)
    if negative['status']!='failed':errors.append(('negative','full-size script accepted'))
    protected=json.loads((HERE/'protected.json').read_text(encoding='utf-8'))
    root=HERE.parents[2]
    old_changes=[p for p,h in protected.items() if hashlib.sha256((root/p).read_bytes()).hexdigest()!=h]
    if old_changes:errors.append(('history','old figures changed'))
    result={'status':'passed' if not errors else 'failed','errors':errors,'figures':len(records),'negative_typography_rejected':negative['status']=='failed','old_files_unchanged':len(protected),'old_changes':old_changes,'records':records,'notes':'Raw collision outputs retained; baseline-split geometry used where raw Cairo records combine baselines. Not universal journal certification.'}
    (HERE/'audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    for lang in ['zh','en']:
        sheet=Image.new('RGB',(1400,1640),'white');d=ImageDraw.Draw(sheet)
        for i,p in enumerate(sorted((HERE/'figures').glob(f'*-{lang}.png'))):
            pic=Image.open(p).convert('RGB');pic.thumbnail((680,365))
            x=(i%2)*700+(700-pic.width)//2;y=(i//2)*410+28+(365-pic.height)//2
            sheet.paste(pic,(x,y));d.text(((i%2)*700+12,(i//2)*410+8),p.stem,fill='black')
        sheet.save(HERE/f'contact-{lang}.png')
    print(json.dumps({'status':result['status'],'errors':errors,'figures':len(records),'old_files_unchanged':len(protected)}))
    raise SystemExit(0 if not errors else 1)

"""Run existing workstation audits and create a review sheet from exported PNGs."""
from pathlib import Path
import json
import sys
import subprocess
from PIL import Image, ImageOps, ImageDraw
OUT=Path(__file__).resolve().parent
sys.path.insert(0,'C:/Users/15418/WorkBuddy/AI for plasmas/figures/workstation')
import workstation

records=[]
for svg in sorted((OUT/'figures').glob('*.svg')):
    qa=workstation.audit(svg,OUT/'qa'/svg.stem)
    record={'file':svg.name,'checks':{k:{'exit_code':v['exit_code'],'output':v['stdout']} for k,v in qa.items()}}
    records.append(record)
    print('Audited',svg.name,flush=True)
(OUT/'figure_qa.json').write_text(json.dumps({'records':records,'note':'Raw WARN/KNOWN states retained; not a journal-submission certification.'},ensure_ascii=False,indent=2),encoding='utf-8')
for lang in ('zh','en'):
    sheet=Image.new('RGB',(1200,1760),'white');d=ImageDraw.Draw(sheet)
    for i,p in enumerate(sorted((OUT/'figures').glob(f'*-{lang}.png'))):
        pic=Image.open(p).convert('RGB');pic.thumbnail((580,410))
        x=(i%2)*600+(600-pic.width)//2;y=(i//2)*440+24
        sheet.paste(pic,(x,y));d.text(((i%2)*600+12,(i//2)*440+5),p.stem,fill='black')
    sheet.save(OUT/f'contact-{lang}.png')

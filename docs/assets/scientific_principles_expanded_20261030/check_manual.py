"""Bounded documentation checks, not a new research or software-quality gate."""
from pathlib import Path
from urllib.parse import urlsplit, unquote
import hashlib
import json
import math
import re
import csv

ROOT=Path(__file__).resolve().parents[3]
OUT=Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    result={'status':'checking','scope':'documentation; no new scientific solves','checks':{},'errors':[]}
    target=OUT/'checks.json'
    target.write_text(json.dumps(result),encoding='utf-8')
    eqs={}
    for lang in ('zh','en'):
        p=ROOT/'docs'/f'scientific_principles_expanded_20261030.{lang}.md'
        s=p.read_text(encoding='utf-8')
        links=[]
        for href in re.findall(r'!?\[[^\]\n]*\]\(([^)\n]+)\)',s):
            u=urlsplit(href)
            if u.scheme:continue
            dest=(p.parent/unquote(u.path)).resolve() if u.path else p
            if not dest.exists():result['errors'].append('Missing '+href)
            elif u.fragment and f'id="{u.fragment}"' not in dest.read_text(encoding='utf-8'):result['errors'].append('Missing anchor '+href)
            links.append(href)
        anchors=re.findall(r'<a id="([^"]+)"',s)
        if anchors!=[f'p{i}' for i in range(1,17)]:result['errors'].append('Chapter anchors '+lang)
        eqs[lang]=[re.sub(r'\s+','',q) for q in re.findall(r'\$\$([\s\S]*?)\$\$',s)]
        result['checks'][lang]={'lines':len(s.splitlines()),'characters':len(s),'equations':len(eqs[lang]),'chapters':len(anchors),'figures':len(re.findall(r'!\[',s)),'local_links':len(links),'sha256':sha(p)}
        for svg in sorted((OUT/'figures').glob(f'*-{lang}.svg')):
            data=svg.read_text(encoding='utf-8')
            if not ('data-style-profile="academic-compact-color"' in data):result['errors'].append('Style missing '+svg.name)
            visible=''.join(re.findall(r'>([^<>]+)<',data))
            if re.search(r'\\(?:frac|beta|sigma)|[A-Za-z]_[A-Za-z]|\*\*',visible):result['errors'].append('Machine notation '+svg.name)
    if eqs['zh']!=eqs['en'] or len(eqs['zh'])!=37:result['errors'].append('Bilingual equations differ')
    values=json.loads((ROOT/'docs/assets/project_structure_manual_expanded_20261029/learning_values.json').read_text(encoding='utf-8'))
    for p,h in values['source_files'].items():
        if sha(ROOT/p)!=h:result['errors'].append('Saved example source changed '+p)
    line=values['line_example']
    reconstructed=1e21*.01*line['upper_fraction']*line['transition']['einstein_a_s']*(line['upper']['energy_eV']-line['lower']['energy_eV'])*1.602176634e-19/(4*math.pi)
    if reconstructed!=line['saved_radiance_W_m2_sr']:result['errors'].append('751 radiance reconstruction differs')
    protected=json.loads((OUT/'protected.json').read_text(encoding='utf-8'))
    changes=json.loads((OUT/'authorized_log_prefixes.json').read_text(encoding='utf-8')) if (OUT/'authorized_log_prefixes.json').exists() else {}
    changed=[];authorized=[]
    for p,h in protected.items():
        f=ROOT/p
        if f.is_file() and sha(f)==h:continue
        # Explicitly authorized progress additions must preserve the entire old history.
        c=changes.get(p)
        if c and c['original_sha256']==h and f.is_file() and hashlib.sha256(f.read_bytes()[c['prefix_bytes']:]).hexdigest()==h:
            authorized.append(p)
        else:changed.append(p)
    result['checks'].update(protected_files=len(protected),protected_changes=changed,line_example_radiance=reconstructed,scientific_solves=0,full_suite_run=False)
    result['checks']['authorized_progress_additions']=authorized
    result['checks']['unchanged_files']=len(protected)-len(authorized)-len(changed)
    if changed:result['errors'].append('Protected files changed')
    if (OUT/'figure_qa.json').exists():
        qa=json.loads((OUT/'figure_qa.json').read_text(encoding='utf-8'))
        failed=[(r['file'],k) for r in qa['records'] for k,v in r['checks'].items() if v['exit_code'] and k!='pdf_collisions']
        result['checks']['figure_audits']={'figures':len(qa['records']),'blocking_checks_failed':failed,'raw_pdf_collision_records_retained':True,'line_trace_adapter_used':True}
        if failed or len(qa['records'])!=16:result['errors'].append('Figure QA failed/incomplete')
    else:result['errors'].append('Figure QA pending')
    result['status']='passed' if not result['errors'] else 'failed'
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0 if not result['errors'] else 1
if __name__=='__main__':raise SystemExit(main())

"""Read stage evidence and preserve prior editions; no scientific computation."""
from pathlib import Path
from collections import Counter
import csv
import hashlib
import json
import re

ROOT=Path(__file__).resolve().parents[3]
OUT=Path(__file__).resolve().parent


def load(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    protected=load(ROOT/'docs/assets/project_structure_manual_expanded_20261029/protected_files.json')
    for p in (ROOT/'docs').glob('project_structure_manual_expanded_20261029.*.md'):
        protected[p.relative_to(ROOT).as_posix()]=sha(p)
    for p in (ROOT/'docs/assets/project_structure_manual_expanded_20261029').rglob('*'):
        if p.is_file():
            protected[p.relative_to(ROOT).as_posix()]=sha(p)
    changed=[p for p,h in protected.items() if sha(ROOT/p)!=h]
    if changed:
        raise ValueError(f'Prior evidence changed: {changed}')
    stages=load(OUT/'stages.json')
    sources={}
    for s in stages:
        for rel in [*s['refs'],s['code'],*([s['figure']] if s.get('figure') else [])]:
            p=ROOT/rel
            if not p.exists():
                raise ValueError(f"{s['id']}: missing {rel}")
            if p.is_file():
                sources[rel]=sha(p)
                protected[rel]=sha(p)
        if s.get('figure'):
            s['figure_sha256']=sha(ROOT/s['figure'])
    headers=[]
    for number,line in enumerate((ROOT/'docs/progress.md').read_text(encoding='utf-8').splitlines(),1):
        if line.startswith('## '):
            headers.append({'line':number,'title':line[3:],'evidence_kind':'historical_progress_heading_not_new_execution'})
    with (OUT/'history_index.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=['line','title','evidence_kind'])
        writer.writeheader();writer.writerows(headers)
    facts={}
    p=ROOT/'reports/pre_experiment_ar_i_m1_ridge_baseline_v0.1.0/m1-ridge.manifest.json'
    m=load(p)
    statuses=m['sample_records']
    # Read schema keys without guessing alternate physical targets.
    facts['initial_m1_model']={'target_names':m['target_names'],'selected_alpha':m['selected_alpha'],
                               'selection_uses_test':m['selection_uses_test'],
                               'row_status_count':len(statuses),
                               'eligible_by_split':dict(Counter(r['split'] for r in statuses if r['status']=='predicted')),
                               'excluded':sum(r['status']!='predicted' for r in statuses)}
    sources[p.relative_to(ROOT).as_posix()]=sha(p)
    p=ROOT/'reports/m2_continuous_refinement_20261023_v0.1.0/cases.csv'
    with p.open(encoding='utf-8',newline='') as f:
        rows=list(csv.DictReader(f))
    noisy=[r for r in rows if r['input_kind']=='noisy']
    facts['refinement']={'cases':len(rows),'noisy':len(noisy),
      'noisy_selected_on_boundary':sum(r['selected_on_boundary']=='True' for r in noisy)}
    sources[p.relative_to(ROOT).as_posix()]=sha(p)
    p=ROOT/'reports/m2_joint_condition_20261028_v0.1.1/summary.json'
    facts['joint_summary']=load(p)
    sources[p.relative_to(ROOT).as_posix()]=sha(p)
    result=dict(date='2026-10-29',stages=stages,stage_count=len(stages),sources=sources,
      history_headings=len(headers),facts=facts,
      scope='file identities and selected saved values; not all-parent provenance revalidation',
      new_rate_averages=0,new_cr_solves=0,new_spectrum_forwards=0,new_fits=0)
    (OUT/'source_checks.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    (OUT/'protected_files.json').write_text(json.dumps(protected,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'stages':len(stages),'sources':len(sources),'history_headings':len(headers),'facts':facts},ensure_ascii=False,indent=2))


if __name__=='__main__':main()

"""Check the stage atlas and bilingual technical inheritance without running project science."""
from pathlib import Path
from collections import Counter
import csv
import hashlib
import json
import re
import sys
from urllib.parse import unquote,urlsplit

ROOT=Path(__file__).resolve().parents[3]
OUT=Path(__file__).resolve().parent


def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    result_path=OUT/'delivery_checks.json'
    if not result_path.exists():result_path.write_text('{"status":"checking"}',encoding='utf-8')
    sources=load(OUT/'source_checks.json')
    protected=load(OUT/'protected_files.json')
    diagrams=load(OUT/'diagram_checks.json')
    errors=[];details={};equations={};images={};defs={}
    for lang in ('zh','en'):
        p=ROOT/'docs'/f'project_stage_atlas_20261029.{lang}.md'
        text=p.read_text(encoding='utf-8')
        no_code=re.sub(r'```[^\n]*\n[\s\S]*?```','',text)
        local=0
        for href in re.findall(r'!?\[[^\]\n]*\]\(([^\)\n]+)\)',no_code):
            url=urlsplit(href)
            if url.scheme or href.startswith('//'):continue
            local+=1
            target=(p.parent/unquote(url.path)).resolve() if url.path else p
            if not target.exists():errors.append(f'{lang}: missing {href}')
            elif url.fragment and f'id="{unquote(url.fragment)}"' not in target.read_text(encoding='utf-8'):
                errors.append(f'{lang}: missing anchor {href}')
        defs[lang]=re.findall(r'```mermaid\n([\s\S]*?)```',text)
        for i,d in enumerate(defs[lang],1):
            identifier=f'diagram-{lang}-{i:02}'
            record=next((r for r in diagrams['checks'] if r['id']==identifier),None)
            exported=OUT/(identifier+'.mmd')
            if not record or not exported.exists() or exported.read_text(encoding='utf-8')!=d:
                errors.append(f'{lang}: diagram mismatch {i}')
            elif hashlib.sha256(d.encode()).hexdigest()!=record['definition_sha256']:
                errors.append(f'{lang}: definition hash mismatch {i}')
        equations[lang]=[re.sub(r'\s+','',e) for e in re.findall(r'\$\$([\s\S]*?)\$\$',text)]
        images[lang]=re.findall(r'!\[[^\]]*\]\(([^\)]+)\)',text)
        # Contents inherit previous equations exactly; phase text introduces no new formula claims.
        prior=(ROOT/'docs'/f'project_structure_manual_expanded_20261029.{lang}.md').read_text(encoding='utf-8')
        oldeq=[re.sub(r'\s+','',e) for e in re.findall(r'\$\$([\s\S]*?)\$\$',prior)]
        if oldeq!=equations[lang]:errors.append(f'{lang}: prior equations changed')
        anchors=re.findall(r'<a id="([^"]+)"',text)
        if len(anchors)!=len(set(anchors)):errors.append(f'{lang}: duplicate anchors')
        details[lang]=dict(lines=len(text.splitlines()),characters=len(text),local_links=local,
            stage_sections=re.findall(r'^## (R\d+) · ',text,re.M),
            diagrams=len(defs[lang]),scientific_image_placements=len(images[lang]),unique_scientific_images=len(set(images[lang])),
            formulas=len(equations[lang]),anchors=anchors,sha256=sha(p))
        if len(re.findall(r'^```',text,re.M))%2:errors.append(f'{lang}: fences unbalanced')
    for key in ('stage_sections','diagrams','scientific_image_placements','unique_scientific_images','formulas','anchors'):
        if details['zh'][key]!=details['en'][key]:errors.append(f'bilingual mismatch {key}')
    if equations['zh']!=equations['en'] or images['zh']!=images['en']:errors.append('bilingual formulas or image order differ')
    if details['zh']['stage_sections']!=[f'R{i:02}' for i in range(1,15)]:errors.append('fourteen stage sections required')
    if (details['zh']['diagrams'],details['zh']['scientific_image_placements'],details['zh']['unique_scientific_images'])!=(38,15,14):
        errors.append('announced figure counts differ')
    for stage in sources['stages']:
        for lang in ('zh','en'):
            for field in ('goal','method','outcome','meaning','limit','handoff','status'):
                if not stage.get(field+'_'+lang):errors.append(f"{stage['id']}: absent {field}/{lang}")
    changed=[p for p,h in protected.items() if not (ROOT/p).exists() or sha(ROOT/p)!=h]
    source_changes=[p for p,h in sources['sources'].items() if sha(ROOT/p)!=h]
    if changed or source_changes:errors.append('old files or evidence changed')
    with (OUT/'history_index.csv').open(encoding='utf-8-sig',newline='') as f:history=list(csv.DictReader(f))
    if len(history)!=168:errors.append('historical index count differs')
    facts=sources['facts']
    model=facts['initial_m1_model']
    if model['row_status_count']!=132 or model['eligible_by_split']!={'train':75,'validation':12,'test':12} or model['excluded']!=33:
        errors.append('M1 qualification counts differ')
    if facts['refinement']!={'cases':80,'noisy':40,'noisy_selected_on_boundary':31}:errors.append('refinement counts differ')
    if diagrams.get('status')!='passed' or diagrams['new_renders']!=34 or diagrams['reused_renders']!=42:
        errors.append('new/reused rendering not confirmed')
    result=dict(status='passed' if not errors else 'failed',date='2026-10-29',timezone='Asia/Shanghai',cwd=str(ROOT),
      errors=errors,documents=details,stage_count=14,source_files=len(sources['sources']),
      history_headings=len(history),protected_files=len(protected),changed=changed,source_changes=source_changes,
      new_diagram_renders=34,verified_unchanged_render_reuse=42,
      visual_review='visual_review.json',
      saved_metrics_read=facts,all_ancestor_provenance_revalidated=False,
      new_rate_averages=0,new_cr_solves=0,new_forwards=0,new_fits=0,
      not_run=['pytest','full suite','CI','installed-wheel acceptance','project platform startup','new scientific batches'],
      commands=['python -B -X utf8 docs/assets/project_stage_atlas_20261029/prepare.py',
                'python -B -X utf8 docs/assets/project_stage_atlas_20261029/build_atlas.py',
                'node docs/assets/project_stage_atlas_20261029/render_diagrams.cjs',
                'python -B -X utf8 docs/assets/project_stage_atlas_20261029/check_atlas.py'],
      review=dict(correctness='stage claims tied to actual source documents and selected artifact values',
                  readability='stage question, method, outcome, meaning, limits and handoff with diagrams',
                  architecture='no product-code changes; prior manuals preserved',
                  security='no restricted cross-section arrays published',
                  performance='no scientific reruns; exact diagram definitions reused'),
      commit_push=False)
    result_path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:result[k] for k in ('status','errors','documents','stage_count','source_files','history_headings','protected_files','changed')},ensure_ascii=False,indent=2))
    return 1 if errors else 0


if __name__=='__main__':sys.exit(main())

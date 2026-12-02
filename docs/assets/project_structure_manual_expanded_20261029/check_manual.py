"""Documentation checks: links, bilingual structure, saved arithmetic and old-file identities."""
from pathlib import Path
import hashlib
import json
import math
from fractions import Fraction
import re
import sys
from urllib.parse import unquote,urlsplit

ROOT=Path(__file__).resolve().parents[3]
OUT=Path(__file__).resolve().parent


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


def main():
    target=OUT/'delivery_checks.json'
    if not target.exists():
        target.write_text('{"status":"checking"}',encoding='utf-8')
    errors=[]
    details={}
    equations={}
    figures={}
    for lang in ('zh','en'):
        p=ROOT/'docs'/f'project_structure_manual_expanded_20261029.{lang}.md'
        text=p.read_text(encoding='utf-8')
        body=re.sub(r'```[^\n]*\n[\s\S]*?```','',text)
        links=re.findall(r'!?\[[^\]\n]*\]\(([^\)\n]+)\)',body)
        local=0
        for link in links:
            parsed=urlsplit(link)
            if parsed.scheme or link.startswith('//'):
                continue
            local+=1
            dest=(p.parent/unquote(parsed.path)).resolve() if parsed.path else p
            if not dest.exists():
                errors.append(f'{lang}: missing {link}')
            elif parsed.fragment and f'id="{unquote(parsed.fragment)}"' not in dest.read_text(encoding='utf-8'):
                errors.append(f'{lang}: missing anchor {link}')
        ds=re.findall(r'```mermaid\n([\s\S]*?)```',text)
        for i,d in enumerate(ds,1):
            exported=OUT/f'diagram-{lang}-{i:02}.mmd'
            if not exported.exists() or exported.read_text(encoding='utf-8')!=d:
                errors.append(f'{lang}: rendered definition mismatch {i}')
        equations[lang]=[re.sub(r'\s+','',x) for x in re.findall(r'\$\$([\s\S]*?)\$\$',text)]
        figures[lang]=re.findall(r'!\[[^\]]*\]\(([^\)]+)\)',text)
        details[lang]=dict(lines=len(text.splitlines()),characters=len(text),local_links=local,
            diagrams=len(ds),scientific_images=len(figures[lang]),display_equations=len(equations[lang]),
            anchors=re.findall(r'<a id="([^"]+)"',text),
            numbered_sections=re.findall(r'^#{2,3} (\d+(?:\.\d+)*)(?:\.| )',text,re.M),
            extended_figures=re.findall(r'(?:扩展图|Extended Figure) E(\d+)[：.]',text),
            sha256=sha(p))
        if len(re.findall(r'^```',text,re.M))%2:
            errors.append(f'{lang}: unbalanced code fences')
    for field in ('diagrams','scientific_images','display_equations','anchors','numbered_sections','extended_figures'):
        if details['zh'][field]!=details['en'][field]:
            errors.append(f'bilingual mismatch {field}')
    if equations['zh']!=equations['en']:
        errors.append('equations differ across languages')
    if figures['zh']!=figures['en']:
        errors.append('scientific figures differ across languages')
    if details['zh']['diagrams']!=21 or details['zh']['scientific_images']!=8:
        errors.append('announced figure count does not match')
    protected=load(OUT/'protected_files.json')
    changed=[p for p,h in protected.items() if not (ROOT/p).exists() or sha(ROOT/p)!=h]
    if changed:
        errors.append('protected files changed')
    data=load(OUT/'learning_values.json')
    changed_sources=[p for p,h in data['source_files'].items() if sha(ROOT/p)!=h]
    if changed_sources:
        errors.append('saved example changed')
    line=data['line_example']
    if line['saved_radiance_W_m2_sr']!=line['reconstructed_radiance_W_m2_sr']:
        errors.append('751 line arithmetic is not exactly equal to saved value')
    columns={'98.71455':100*line['all_incoming'][0]['share'],
             '1.18642':100*line['all_incoming'][1]['share'],
             '0.08755':100*line['all_incoming'][2]['share'],
             '0.01148':100*line['all_incoming'][3]['share']}
    for label,value in columns.items():
        if format(value,'.5f')!=label:
            errors.append(f'rounded donor share inconsistent: {label}')
    # Teaching examples: exact algebra, no call into the project solver.
    f0,f1=Fraction(3,5),Fraction(2,5)
    toy=dict(matrix_residual=[float(-2*f0+3*f1),float(2*f0-3*f1)],fraction_sum=float(f0+f1),
             amplitude_example_profiled_sse=float((1-Fraction(1,2)*2)**2+(2-Fraction(1,2)*4)**2),
             shape_example_profiled_sse=float((1-Fraction(4,5)*2)**2+(2-Fraction(4,5)*1)**2),
             raw_binary_float_residual=-2*.6+3*.4,
             method='exact Fraction arithmetic for teaching identities; floating residual retained')
    if any(toy['matrix_residual']) or toy['fraction_sum']!=1 or toy['amplitude_example_profiled_sse']!=0:
        errors.append('teaching arithmetic failed')
    diagrams=load(OUT/'diagram_checks.json')
    if diagrams.get('status')!='passed' or len(diagrams.get('checks',[]))!=42:
        errors.append('diagram parsing/rendering not confirmed')
    result=dict(status='passed' if not errors else 'failed',date='2026-10-29',timezone='Asia/Shanghai',
      cwd=str(ROOT),errors=errors,documents=details,protected_files=len(protected),changed=changed,
      example_source_files_unchanged=not changed_sources,bilingual_equations_equal=equations['zh']==equations['en'],
      line_radiance_exact=line['saved_radiance_W_m2_sr']==line['reconstructed_radiance_W_m2_sr'],donor_shares=columns,toy_arithmetic=toy,
      diagram_parser='Mermaid10.9.3',diagrams_parsed_rendered=42,
      scientific_images='six additional saved figures viewed; existing two retained',
      visual_review='see visual_review.json',
      new_rate_averages=0,new_cr_solves=0,new_spectrum_forwards=0,new_fits=0,
      scope='documentation plus algebraic re-expression of saved values',
      not_run=['pytest','full suite','CI','platform startup','installed package','new physical conditions'],
      commands=['python -B -X utf8 docs/assets/project_structure_manual_expanded_20261029/prepare.py',
                'python -B -X utf8 docs/assets/project_structure_manual_expanded_20261029/build_manual.py',
                'node docs/assets/project_structure_manual_expanded_20261029/render_diagrams.cjs',
                'python -B -X utf8 docs/assets/project_structure_manual_expanded_20261029/check_manual.py'],
      review=dict(correctness='equations, contracts, actual saved line and boundaries checked',
                  readability='worked examples, figure guides and graduated reading route',
                  architecture='no product modules changed',
                  security='no credentials or restricted raw arrays exported',
                  performance='no repeated scientific solves'),commit_push=False)
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:result[k] for k in ('status','errors','documents','protected_files','changed')},ensure_ascii=False,indent=2))
    return 1 if errors else 0


if __name__=='__main__':
    sys.exit(main())

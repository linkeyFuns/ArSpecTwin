"""Editable scientific schematics using the complete local academic style profile."""
from pathlib import Path
import json
import re
import subprocess
import sys
import hashlib
from xml.etree import ElementTree as E

OUT=Path(__file__).resolve().parent
FIG=OUT/'figures'
FIG.mkdir(exist_ok=True)
PROFILE=Path('C:/Users/15418/WorkBuddy/AI for plasmas/figures/profiles/academic-compact-color.json')
p=json.loads(PROFILE.read_text(encoding='utf-8'))
PY='C:/Users/15418/.workbuddy/binaries/python/envs/default/Scripts/python.exe'
STATION='C:/Users/15418/WorkBuddy/AI for plasmas/figures/workstation/workstation.py'
E.register_namespace('', 'http://www.w3.org/2000/svg')
NS='{http://www.w3.org/2000/svg}'

def el(parent,tag,role=None,**attrs):
    attrs={k.replace('_','-'):str(v) for k,v in attrs.items()}
    if role:
        attrs.update({k:str(v) for k,v in p['roles'][role].items()})
        attrs['data-style-role']=role
    return E.SubElement(parent,NS+tag,attrs)

def label(root,x,y,value,role='body',anchor='middle'):
    t=el(root,'text',role,x=x,y=y,text_anchor=anchor)
    # Real SVG text spans, not LaTeX strings or underscore identifiers.
    tokens=re.split(r'(<sub>.*?</sub>|<sup>.*?</sup>)',value)
    t.text=tokens[0]
    for token in tokens[1:]:
        if token.startswith('<sub>') or token.startswith('<sup>'):
            span=el(t,'tspan',baseline_shift='sub' if token.startswith('<sub>') else 'super')
            span.text=token[5:-6]
        else:
            span=el(t,'tspan');span.text=token
    return t

def arrow(root,x1,y1,x2,y2,dashed=False):
    el(root,'path','secondary-edge' if dashed else 'edge',d=f'M {x1} {y1} L {x2} {y2}',marker_end='url(#arrow)')

def canvas(title,desc):
    root=E.Element(NS+'svg',{'width':'150mm','height':'112.5mm','viewBox':'0 0 600 450','data-style-profile':p['id'],'font-family':p['typography']['font_family']})
    el(root,'title').text=title
    el(root,'desc').text=desc
    el(root,'rect','canvas',x=0,y=0,width=600,height=450)
    defs=el(root,'defs')
    marker=el(defs,'marker',id='arrow',viewBox='0 0 10 10',refX=9,refY=5,markerWidth=7,markerHeight=7,orient='auto-start-reverse')
    el(marker,'path','arrowhead',d='M 0 0 L 10 5 L 0 10 Z')
    label(root,300,32,title,'heading')
    return root

def flow(title,nodes,notes):
    root=canvas(title,'Conceptual diagram; arrows show the direction of calculation, not quantitative magnitudes.')
    # A short vertical spine keeps captions readable and avoids crossing arrows.
    y=58
    for i,lines in enumerate(nodes):
        h=58 if len(lines)>1 else 46
        el(root,'rect','focal-node' if i==2 else 'node',x=95,y=y,width=410,height=h)
        for j,line in enumerate(lines):label(root,300,y+20+26*j,line)
        if i<len(nodes)-1:arrow(root,300,y+h+1,300,y+h+16)
        y+=h+18
    for i,note in enumerate(notes):label(root,300,405+21*i,note,'note')
    return root

titles=[
('P1 从电子到观测','P1 From electrons to observations'),
('P2 激发路径与辐射支路','P2 Excitation and radiative pathways'),
('P3 从截面到粒子通量','P3 From cross section to population flow'),
('P4 布居平衡与归一化','P4 Population balance and normalization'),
('P5 密度与共振损失补偿','P5 Density and resonance-loss compensation'),
('P6 751.4652 nm 辐射量的单位链','P6 Units for the 751.4652 nm branch'),
('P7 本征辐射到像素计数','P7 From emission to pixel counts'),
('P8 敏感性不等于唯一恢复','P8 Sensitivity does not imply unique recovery')]
records=[]
for lang in ('zh','en'):
    z=lang=='zh'
    for i,titlepair in enumerate(titles,1):
        title=titlepair[0 if z else 1]
        if i==2:
            root=canvas(title,'Schematic energy groups, not to energy scale. Ar I ground, 4s donors and 4p upper states.')
            for y,text in [(115,'4p：10个上态' if z else '4p: ten upper states'),(235,'4s：4个供体态' if z else '4s: four donor states'),(355,'基态' if z else 'Ground state')]:
                el(root,'path','edge',d=f'M 120 {y} L 465 {y}')
                label(root,300,260 if y==235 else y-18,text)
            arrow(root,150,350,150,122); label(root,90,165,'基态激发' if z else 'Ground',anchor='middle');label(root,90,185,'' if z else 'excitation')
            arrow(root,270,230,270,122);label(root,225,165,'逐级激发' if z else 'Stepwise',anchor='middle');label(root,225,185,'' if z else 'excitation')
            arrow(root,400,120,400,228);label(root,480,165,'光学辐射' if z else 'Optical',anchor='middle');label(root,480,185,'' if z else 'emission')
            label(root,300,402,'示意图：不按能量比例绘制' if z else 'Schematic: not to energy scale','note')
            label(root,300,425,'4s态间另有电子混合与逆过程' if z else '4s mixing and inverse collisions also contribute','note')
        else:
            if i==1:
                nodes=[['电子分布与条件' if z else 'Electron distribution and conditions','T<sub>e</sub>，n<sub>e</sub>'],['碰撞与布居' if z else 'Collisions and populations'],['各支路辐亮度' if z else 'Branch radiances'],['仪器与像素' if z else 'Instrument and pixels'],['期望计数与随机观测' if z else 'Expectation and random observations']]
                notes=['完整空间辐射输运未求解' if z else 'Full spatial radiation transport is not solved']
            elif i==3:
                nodes=[['碰撞截面' if z else 'Cross section','σ(E)    m<sup>2</sup>'],['分布平均' if z else 'Average over the energy distribution','k    m<sup>3</sup> s<sup>−1</sup>'],['乘电子密度' if z else 'Multiply by electron density','r = n<sub>e</sub>k    s<sup>−1</sup>'],['乘供体密度' if z else 'Multiply by donor density','Φ = n<sub>i</sub>r    m<sup>−3</sup> s<sup>−1</sup>']]
                notes=['大系数不一定有大入流' if z else 'A large coefficient need not mean a large inflow']
            elif i==4:
                nodes=[['来自其他态的入流' if z else 'Inflow from other states','Σ n<sub>j</sub>r<sub>ji</sub>'],['与本态出流平衡' if z else 'Balance against outflow','n<sub>i</sub>Σ r<sub>ij</sub>'],['稳态方程' if z else 'Steady-state system','M f = 0'],['布居归一化' if z else 'Population normalization','Σ f<sub>i</sub> = 1']]
                notes=['闭合中性网络守恒；不等于热平衡' if z else 'Closed-neutral conservation is not thermal equilibrium']
            elif i==5:
                nodes=[['电子密度与逃逸因子同时增大' if z else 'Increase density and escape together','n<sub>e</sub> → c n<sub>e</sub>，β → cβ'],['供给与部分损失同时增大' if z else 'Supply and selected loss both increase'],['共振供体布居可近似不变' if z else 'Resonance donors may remain similar'],['亮度改变，谱形可近似相同' if z else 'Brightness changes; shape may stay similar']]
                notes=['教学极限：非全域精确不变性' if z else 'Teaching limit, not exact global invariance']
            elif i==6:
                nodes=[['上态柱密度' if z else 'Upper-state column','1.753 × 10<sup>10</sup> m<sup>−2</sup>'],['乘自发跃迁概率' if z else 'Multiply by spontaneous probability','4 × 10<sup>7</sup> s<sup>−1</sup>'],['乘光子能量' if z else 'Multiply by photon energy','2.643 × 10<sup>−19</sup> J'],['各向同性辐射：除以4π' if z else 'Isotropic emission: divide by 4π','0.01475 W m<sup>−2</sup> sr<sup>−1</sup>']]
                notes=['已有联合工况；舍入值用于解释' if z else 'Saved joint condition; rounded for explanation']
            elif i==7:
                nodes=[['整线辐亮度与本征线形' if z else 'Integrated radiance and intrinsic shape'],['真实波长处的响应' if z else 'Response at the true wavelength','R(λ′)'],['仪器展宽' if z else 'Instrument broadening','K(λ | λ′)'],['像素边界积分' if z else 'Integrate over pixel boundaries'],['曝光、转换和暗信号' if z else 'Exposure, conversion and dark signal']]
                notes=['面积、峰高、像素计数不是同一物理量' if z else 'Area, peak height and counts are different quantities']
            else:
                nodes=[['改变一个参数，光谱变化' if z else 'A parameter change alters the spectrum'],['其他参数或亮度能否补偿？' if z else 'Can other parameters or scale compensate?'],['比较原始评分与参数剖面' if z else 'Inspect raw scores and parameter profiles'],['结合噪声、边界与独立观测' if z else 'Account for noise, bounds and independent data']]
                notes=['局部最优不等于全局唯一' if z else 'A local optimum is not a globally unique solution']
            root=flow(title,nodes,notes)
        file=FIG/f'principle-{i:02}-{lang}.svg'
        previous=file.read_bytes() if file.exists() else None
        E.ElementTree(root).write(file,encoding='utf-8',xml_declaration=True)
        if previous==file.read_bytes() and file.with_suffix('.pdf').exists() and file.with_suffix('.png').exists():
            records.append({'id':f'{i:02}-{lang}','export_reused_identical_svg':True,'academic_text':True})
            continue
        command=[PY,'-X','utf8',STATION,'export',str(file),'--out',str(FIG)]
        run=subprocess.run(command,capture_output=True,text=True,encoding='utf-8',errors='replace')
        (OUT/f'export-{i:02}-{lang}.json').write_text(run.stdout or json.dumps({'stderr':run.stderr}),encoding='utf-8')
        if run.returncode:raise RuntimeError(run.stdout+run.stderr)
        records.append({'id':f'{i:02}-{lang}','export_exit_code':run.returncode,'academic_text':True})
        print('Exported',i,lang,flush=True)
(OUT/'figure_exports.json').write_text(json.dumps(records,indent=2),encoding='utf-8')

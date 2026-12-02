"""Project-local academic artwork: semantic typography and content-specific layouts."""
from pathlib import Path
from xml.etree import ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
import argparse
import hashlib
import json
import math
import subprocess
import sys

HERE=Path(__file__).resolve().parent
PROFILE=json.loads((HERE/'profile.json').read_text(encoding='utf-8'))
OUT=HERE/'figures';OUT.mkdir(exist_ok=True)
STATION=Path('C:/Users/15418/WorkBuddy/AI for plasmas/figures/workstation')
INK='C:/Users/15418/AppData/Local/Programs/Inkscape/PFiles64/Inkscape/bin/inkscape.com'
NS='http://www.w3.org/2000/svg'
ET.register_namespace('',NS)

def node(root,tag,role=None,**attrs):
    attrs={k.replace('_','-'):str(v) for k,v in attrs.items()}
    if role:attrs.update({k:str(v) for k,v in PROFILE['roles'][role].items()},**{'data-style-role':role})
    return ET.SubElement(root,'{'+NS+'}'+tag,attrs)

def canvas(height):
    width=PROFILE['layout']['viewbox_width_pt']
    root=ET.Element('{'+NS+'}svg',{'width':'150mm','height':f'{height*25.4/72}mm','viewBox':f'0 0 {width} {height}','data-style-profile':PROFILE['id']})
    node(root,'rect','canvas',x=0,y=0,width=width,height=height)
    defs=node(root,'defs')
    for name,role in [('arrow','arrowhead'),('secondary-arrow','secondary-arrowhead')]:
        marker=node(defs,'marker',id=name,viewBox='0 0 8 8',refX=7,refY=4,markerWidth=5,markerHeight=5,orient='auto')
        node(marker,'path',role,d='M 0 0 L 8 4 L 0 8 Z')
    return root

def text(root,x,y,string,role='body',anchor='middle'):
    t=node(root,'text',role,x=x,y=y,text_anchor=anchor);t.text=string;return t

# Each fragment has explicit semantic role and baseline offset. No Unicode fake scripts.
def v(s):return (s,'math',0)
def r(s):return (s,'roman',0)
def sub(s,variable=False):return(s,'math-script' if variable else 'roman-script',2.5)
def sup(s):return(s,'roman-script',-4)
def formula(root,x,y,fragments):
    t=node(root,'text','roman',x=x,y=y,text_anchor='middle')
    previous=0
    for string,role,offset in fragments:
        span=node(t,'tspan',role,dy=offset-previous);span.text=string.replace(' ', '\u00a0');previous=offset
    if previous:node(t,'tspan','roman',dy=-previous)
    return t

def arrow(root,x1,y1,x2,y2,secondary=False):
    node(root,'path','secondary-edge' if secondary else 'edge',d=f'M {x1} {y1} L {x2} {y2}',marker_end='url(#secondary-arrow)' if secondary else 'url(#arrow)')

def line(root,x1,y1,x2,y2,role='axis'):
    node(root,'path',role,d=f'M {x1} {y1} L {x2} {y2}')

def labels(root,x,y,zh,en,z):
    values=zh if z else en
    if isinstance(values,str):values=[values]
    for j,value in enumerate(values):text(root,x,y+j*12,value)

def make(i,z):
    if i==1:
        root=canvas(126);xs=[57,161,265,369]
        for x,zh,en in zip(xs,['电子分布','布居平衡','支路辐射','仪器观测'],['Electrons','Populations','Emission','Detection']):
            text(root,x,24,zh if z else en)
            line(root,x-34,33,x+34,33)
        formula(root,xs[0],60,[v('T'),sub('e'),r(', '),v('n'),sub('e')])
        formula(root,xs[1],60,[v('f'),sub('i',True)])
        formula(root,xs[2],60,[v('I'),sub('ul',True)])
        formula(root,xs[3],60,[v('μ'),sub('p',True)])
        for j in range(3):arrow(root,xs[j]+30,56,xs[j+1]-30,56)
        for x,zh,en in zip(xs,['指定分布','CR稳态解','能级差与A','响应与像素'],[['Prescribed','distribution'],['Steady CR'],['Level gaps','and A values'],['Response','and pixels']]):
            labels(root,x,84,zh,en,z)
    elif i==2:
        root=canvas(205)
        for y in [36,105,174]:line(root,65,y,323,y)
        text(root,334,39,'4p（10态）' if z else '4p (10)',anchor='start')
        text(root,334,108,'4s（4态）' if z else '4s (4)',anchor='start')
        text(root,334,177,'基态' if z else 'Ground',anchor='start')
        arrow(root,92,168,92,42);arrow(root,188,99,188,42);arrow(root,282,42,282,99,True)
        labels(root,40,62,['基态','激发'],['Ground','excitation'],z)
        labels(root,224,59,['逐级','激发'],['Stepwise','excitation'],z)
        labels(root,282,128,'辐射衰变',['Radiative','decay'],z)
        text(root,210,198,'能级组示意，不按能量比例' if z else 'Level groups; not to energy scale','note')
    elif i==3:
        root=canvas(138);xs=[55,160,265,370]
        for x,zh,en in zip(xs,['截面','速率系数','跃迁频率','体积转移率'],['Cross section','Rate coefficient','Frequency','Volume rate']):text(root,x,21,zh if z else en)
        formulas=[[v('σ'),r('('),v('E'),r(')')],[v('k'),sub('ij',True)],[v('r'),sub('ij',True)],[v('Φ'),sub('ij',True)]]
        units=[[r('m'),sup('2')],[r('m'),sup('3'),r(' s'),sup('−1')],[r('s'),sup('−1')],[r('m'),sup('−3'),r(' s'),sup('−1')]]
        for x,f,u in zip(xs,formulas,units):formula(root,x,53,f);formula(root,x,78,u)
        for j in range(3):arrow(root,xs[j]+24,49,xs[j+1]-24,49)
        formula(root,133,117,[v('r'),sub('ij',True),r(' = '),v('n'),sub('e'),v('k'),sub('ij',True)])
        formula(root,294,117,[v('Φ'),sub('ij',True),r(' = '),v('n'),sub('i',True),v('r'),sub('ij',True)])
    elif i==4:
        root=canvas(160)
        for x in [110,315]:node(root,'circle','node',cx=x,cy=46,r=20)
        formula(root,110,49,[v('f'),sub('0')]);formula(root,315,49,[v('f'),sub('1')])
        arrow(root,137,36,288,36);formula(root,212,23,[v('a')])
        arrow(root,288,57,137,57,True);formula(root,212,77,[v('b')])
        formula(root,213,111,[v('f'),sub('0'),r(' = '),v('b'),r('/('),v('a'),r(' + '),v('b'),r('),    '),v('f'),sub('1'),r(' = '),v('a'),r('/('),v('a'),r(' + '),v('b'),r(')')])
        formula(root,213,144,[v('f'),sub('0'),r(' + '),v('f'),sub('1'),r(' = 1')])
    elif i==5:
        root=canvas(150)
        labels(root,105,20,'同步缩放',['Joint scaling'],z);labels(root,325,20,'近似响应',['Approximate response'],z)
        formula(root,105,53,[v('n'),sub('e'),r(' → '),v('c n'),sub('e')])
        formula(root,105,82,[v('β'),r(' → '),v('cβ')])
        arrow(root,167,65,242,65)
        formula(root,325,53,[v('n'),sub('s',True),r(' ≈ const')])
        formula(root,325,82,[v('n'),sub('u',True),r(' ∝ '),v('c')])
        text(root,213,124,'亮度可改变，归一化谱形可接近' if z else 'Brightness can change while normalized shape stays similar')
        text(root,213,143,'教学极限；不是全域精确不变性' if z else 'Teaching limit, not exact global invariance','note')
    elif i==6:
        root=canvas(147);xs=[65,213,361]
        names=[('上态柱密度','Upper column'),('柱光子发射率','Column photon rate'),('整线辐亮度','Line radiance')]
        values=[[r('1.753 × 10'),sup('10')],[r('7.012 × 10'),sup('17')],[r('0.01475')]]
        units=[[r('m'),sup('−2')],[r('m'),sup('−2'),r(' s'),sup('−1')],[r('W m'),sup('−2'),r(' sr'),sup('−1')]]
        for x,name,value,unit in zip(xs,names,values,units):
            text(root,x,23,name[0 if z else 1]);formula(root,x,53,value);formula(root,x,76,unit)
        for j in range(2):arrow(root,xs[j]+42,50,xs[j+1]-42,50)
        formula(root,139,39,[r('× '),v('A'),sub('ul',True)])
        formula(root,287,39,[r('× Δ'),v('E'),r('/(4π)')])
        formula(root,213,110,[r('Δ'),v('E'),r(' = 2.643 × 10'),sup('−19'),r(' J')])
        text(root,213,137,'751.4652 nm支路；已存结果的舍入值' if z else '751.4652 nm branch; rounded saved values','note')
    elif i==7:
        root=canvas(147)
        xs=[56,160,265,369]
        for x,zh,en in zip(xs,['源端谱密度','光谱响应','仪器展宽','像素积分'],['Source spectrum','Response','Line spread','Pixel integral']):text(root,x,24,zh if z else en)
        for x,expr in zip(xs,[[v('I'),sub('λ',True)],[v('R'),r('('),v('λ'),r('′)')],[v('K'),r('('),v('λ'),r(' | '),v('λ'),r('′)')],[v('μ'),sub('p',True)]]):formula(root,x,59,expr)
        for j in range(3):arrow(root,xs[j]+27,55,xs[j+1]-27,55)
        text(root,213,104,'再计入曝光、转换和暗信号' if z else 'Include exposure, conversion and dark signal')
        text(root,213,129,'有限像素积分不同于中心点采样' if z else 'Finite pixel integration differs from centre sampling','note')
    else:
        root=canvas(183)
        line(root,75,136,295,136);line(root,75,136,75,22)
        formula(root,311,140,[v('δμ'),sub('1')]);formula(root,75,14,[v('δμ'),sub('2')])
        arrow(root,75,136,264,51);arrow(root,75,136,249,70,True)
        formula(root,279,43,[v('J'),sub('1')]);formula(root,264,81,[v('J'),sub('2')])
        text(root,213,163,'响应方向近共线 → 参数可相互补偿' if z else 'Nearly collinear responses allow parameter compensation')
        text(root,213,179,'局部信息几何示意，不是计算数据' if z else 'Local information schematic, not computed data','note')
    return root

def preflight(svg):
    root=ET.parse(svg).getroot();errors=[];text_count=0;scripts=0
    for e in root.iter():
        tag=e.tag.split('}')[-1];role=e.get('data-style-role')
        if role:
            for key,value in PROFILE['roles'][role].items():
                if e.get(key)!=str(value):errors.append(f'{role}:{key}')
        if tag in ['text','tspan']:
            text_count+=1
            if role not in PROFILE['roles']:errors.append('missing text role')
            if float(e.get('font-size',0))<5:errors.append('font below retained 5pt floor')
            if role in ['math-script','roman-script']:
                scripts+=1
                if float(e.get('font-size'))/PROFILE['sizes_pt']['equation']!=PROFILE['script_ratio']:errors.append('script ratio')
        if tag in ['style','foreignObject','image']:errors.append('unresolved/raster style')
    if not text_count:errors.append('no editable text')
    return {'status':'passed' if not errors else 'failed','errors':errors,'text_objects':text_count,'script_runs':scripts}

def export(pair):
    i,lang=pair;svg=OUT/f'principle-{i:02}-{lang}.svg'
    ET.ElementTree(make(i,lang=='zh')).write(svg,encoding='utf-8',xml_declaration=True)
    check=preflight(svg)
    if check['errors']:raise ValueError(check)
    logs=[]
    for ext in ['pdf','png']:
        command=[INK,str(svg),'--export-area-page',f'--export-type={ext}',f'--export-filename={svg.with_suffix("."+ext)}']
        if ext=='png':command+=['--export-dpi=300']
        p=subprocess.run(command,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=90)
        logs.append({'command':command,'exit_code':p.returncode,'stderr':p.stderr})
        if p.returncode or not svg.with_suffix('.'+ext).is_file():raise RuntimeError(logs)
    (HERE/f'export-{i:02}-{lang}.json').write_text(json.dumps({'preflight':check,'logs':logs},ensure_ascii=False,indent=2),encoding='utf-8')
    print('Exported',i,lang,flush=True)
    return {'figure':i,'language':lang,**check}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--sample',action='store_true');p.add_argument('--remaining',action='store_true');a=p.parse_args()
    indices=[2,3] if a.sample else ([1,4,5,6,7,8] if a.remaining else list(range(1,9)))
    with ThreadPoolExecutor(max_workers=4) as pool:checks=list(pool.map(export,[(i,l) for i in indices for l in ['zh','en']]))
    (HERE/('sample-exports.json' if a.sample else 'remaining-exports.json')).write_text(json.dumps(checks,indent=2),encoding='utf-8')

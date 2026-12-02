"""Integrate learning additions into a separate bilingual manual; preserve base edition."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
SECTIONS = [
    ('model','<a id="s2"></a>'),('rates', '### 2.3 '),('matrix','### 2.6 '),
    ('units','### 2.8 '),('sampling','### 2.9 '),('data','### 3.3 '),
    ('contracts','### 4.2 '),('queue','### 4.4 '),('line','### 5.4 '),
    ('distance','### 6.2 '),('profiles','### 6.3 '),('windows','<a id="s7"></a>'),
    ('operation','### 7.4 '),('tests','### 8.3 '),('management','<a id="s10"></a>'),
    ('learning','### 11.2 ')]


def build():
    for lang in ('zh','en'):
        base = ROOT/'docs'/f'project_structure_manual_20261029.{lang}.md'
        text = base.read_text(encoding='utf-8')
        # Expanded-edition layout only: put process labels in separate boxes to avoid crossings.
        old_network = re.search(r'```mermaid\nflowchart BT\n([\s\S]*?)```',text)
        if not old_network:
            raise ValueError('Base level-network diagram not found')
        if lang=='zh':
            network='''```mermaid
flowchart TB
  G["基态：1态"] --> GS["基态与4s：4对正逆碰撞"] --> S["4s：4态"]
  G --> GP["基态与4p：10对正逆碰撞"] --> P["4p：10态"]
  S --> C["逐级碰撞：34对正逆"] --> P
  P --> R["光学辐射：29条支路"] --> S
  S --> B["共振返回：2个 beta A 过程"] --> G
  S --- M["4s内部：6对混合"]
```'''
        else:
            network='''```mermaid
flowchart TB
  G["Ground: 1 state"] --> GS["Ground-4s: 4 forward/reverse pairs"] --> S["4s: 4 states"]
  G --> GP["Ground-4p: 10 forward/reverse pairs"] --> P["4p: 10 states"]
  S --> C["Stepwise: 34 forward/reverse pairs"] --> P
  P --> R["Optical radiation: 29 branches"] --> S
  S --> B["Resonance return: 2 beta A processes"] --> G
  S --- M["Within 4s: 6 mixing pairs"]
```'''
        text=text[:old_network.start()]+network+text[old_network.end():]
        additions = dict((key, body.strip()) for key,body in re.findall(
            r'<!-- insert:(\w+) -->\n([\s\S]*?)(?=<!-- insert:|\Z)',
            (OUT/f'additions.{lang}.md').read_text(encoding='utf-8')))
        for key,marker in SECTIONS:
            if text.count(marker)!=1:
                raise ValueError(f'Unique insertion location required: {lang}/{marker}')
            position=text.index(marker)
            text=text[:position]+additions[key]+'\n\n'+text[position:]
        # The newly inserted learning section keeps 11.2; move the original navigation to 11.3.
        old = '### 11.2 关键文件阅读顺序' if lang=='zh' else '### 11.2 Source-reading order'
        text=text.replace(old, old.replace('11.2','11.3'))
        text=text.replace(f'(project_structure_manual_20261029.{"en" if lang=="zh" else "zh"}.md)',
                          f'(project_structure_manual_expanded_20261029.{"en" if lang=="zh" else "zh"}.md)')
        if lang=='zh':
            text=text.replace('# ArSpecTwin 整体结构与实现说明书', '# ArSpecTwin 整体结构与实现说明书：扩充图解版',1)
            text=text.replace('文档版本 1.0','扩充版 2.0',1)
            prefix='''
<a id="expanded"></a>
## 扩充版使用说明

本版在完整保留基础说明内容的前提下，增加手算、对象合同、真实支路算例和逐图阅读指导，可独立阅读。[基础版](project_structure_manual_20261029.zh.md)与其证据保留。正文原有“本次核查”指2026-10-29基础版核查；“扩充图/扩充核查”指本版新增内容，不将旧测试改写为新执行。

新增内容按章节插入：1.2–1.3问题与模块化；2.2.1速率核、2.5.1–2.5.2手算矩阵、2.7.1单位、2.8.1–2.8.2采样；3.2.1复用；4.1.1对象、4.3.1任务；5.3.1真实751线；6.1.1谱距、6.2.1图解、6.5–6.6归因；7.3.1操作；8.2.1验证；9.1–9.2管理；11.2分轮学习。

本版配有 **21幅Mermaid解释图与8幅保存科研图**；基础图仍用图1–10，新配图用E1–E19，避免把教学示意和实际结果混用。每张保存科研图注明工况与读图边界。新增解释图全部提供独立SVG，见文末[扩充核查与图索引](#expanded-evidence)。

扩充范围：读取保存数组并核对一条线的代数与供体流量，进行文档链接/公式/图示/数值检查；没有新增截面平均、CR求解、光谱传播、参数扫描或平台功能。相关文件见[学习算例数据](assets/project_structure_manual_expanded_20261029/learning_values.json)与[扩充交付核查](assets/project_structure_manual_expanded_20261029/delivery_checks.json)。
'''
            appendix='''
<a id="expanded-evidence"></a>
## 附录 D：扩充版核查与完整图示索引

本版继承基础版代码核查结论，并再次检查基础版保护文件的字节身份。新增751线算例由已保存联合条件的CSV/NPZ及原子快照代数计算，未重新求布居。来源、重算值、六幅新增引用图的文件身份见 [learning_values.json](assets/project_structure_manual_expanded_20261029/learning_values.json)；完整检查命令与未运行项见 [delivery_checks.json](assets/project_structure_manual_expanded_20261029/delivery_checks.json)。

本版检查命令在项目根目录执行：

```powershell
& .\\.venv-engineering-20261023\\Scripts\\python.exe -B -X utf8 docs/assets/project_structure_manual_expanded_20261029/prepare.py
& .\\.venv-engineering-20261023\\Scripts\\python.exe -B -X utf8 docs/assets/project_structure_manual_expanded_20261029/build_manual.py
# 使用已有Node与本机浏览器，仅渲染本文图示，不启动项目平台
node docs/assets/project_structure_manual_expanded_20261029/render_diagrams.cjs
& .\\.venv-engineering-20261023\\Scripts\\python.exe -B -X utf8 docs/assets/project_structure_manual_expanded_20261029/check_manual.py
```

历史测试、全平台启动、安装包与科学精度未在扩充中重新验收。第8章原有命令为基础版执行记录，不应在冻结证据目录中无检查地重跑。图示的语法/渲染与视觉检查范围另行记录；不能把渲染通过写成全部科学关系已经批准。

扩充核查中保留两次检查器问题：[首次图块识别](assets/project_structure_manual_expanded_20261029/diagram_attempt1.json)因Windows换行未匹配而计数为0，随后修正读取并强制核对21图/语言；[首次手算检查](assets/project_structure_manual_expanded_20261029/delivery_attempt1.json)将二进制小数残差误要求精确为0，随后用有理数检验教学恒等式，同时保留浮点舍入余项。两者均未作为通过证据，未改项目科学容差。目视发现的旧能级图标签相交仅在新版调整为过程框；长链改为竖排，便于正文阅读。视觉检查记录见 [visual_review.json](assets/project_structure_manual_expanded_20261029/visual_review.json)。

下表按本文出现顺序提供全部解释图的SVG，即使阅读器不支持Mermaid也可放大查看：

| 顺序 | 源图类型 | SVG |
|---:|---|---|
'''
        else:
            text=text.replace('# ArSpecTwin: Project Structure and Implementation Manual','# ArSpecTwin: Expanded Illustrated Structure and Implementation Manual',1)
            text=text.replace('Document version 1.0','Expanded edition 2.0',1)
            prefix='''
<a id="expanded"></a>
## Using the expanded edition

This standalone edition retains the base manual and adds worked examples, object contracts, an actual line calculation and figure-reading guidance. The [base edition](project_structure_manual_20261029.en.md) and evidence remain unchanged. Original references to “this inspection” mean the base inspection on 2026-10-29; extended figures/checks belong to this edition. Historical tests are not relabelled as new executions.

Additions are inserted by topic: 1.2–1.3 questions/modularity; 2.2.1 rate kernel, 2.5.1–2.5.2 matrix example, 2.7.1 units, 2.8.1–2.8.2 sampling; 3.2.1 reuse; 4.1.1 objects, 4.3.1 jobs; 5.3.1 actual751 branch; 6.1.1 distances, 6.2.1 figures, 6.5–6.6 attribution; 7.3.1 operation; 8.2.1 validation; 9.1–9.2 management; 11.2 learning rounds.

There are **21 Mermaid explanatory diagrams and eight saved scientific figures**. Base figures retain 1–10; additions use E1–E19 so teaching schematics are distinguished from results. Each saved figure states its conditions and interpretation limits. All explanatory diagrams have standalone SVG exports in the [extended evidence/index](#expanded-evidence).

Expansion reads saved arrays, checks algebra and donor flows for one line, and verifies documentation links/equations/figures/values. No new rate averages, CR solves, spectral propagation, parameter scans or platform functions were added. See [learning values](assets/project_structure_manual_expanded_20261029/learning_values.json) and [delivery checks](assets/project_structure_manual_expanded_20261029/delivery_checks.json).
'''
            appendix='''
<a id="expanded-evidence"></a>
## Appendix D. Extended checks and complete diagram index

This edition inherits the base implementation inspection and rechecks protected-file identities. The new751 example derives algebraically from saved joint-condition CSV/NPZ and the atomic snapshot, without solving populations again. Sources, reconstructed values and identities of six newly referenced figures are in [learning_values.json](assets/project_structure_manual_expanded_20261029/learning_values.json); commands and unrun checks are in [delivery_checks.json](assets/project_structure_manual_expanded_20261029/delivery_checks.json).

Expansion commands run from the project root:

```powershell
& .\\.venv-engineering-20261023\\Scripts\\python.exe -B -X utf8 docs/assets/project_structure_manual_expanded_20261029/prepare.py
& .\\.venv-engineering-20261023\\Scripts\\python.exe -B -X utf8 docs/assets/project_structure_manual_expanded_20261029/build_manual.py
# Existing Node and local browser: document rendering only, no project platform
node docs/assets/project_structure_manual_expanded_20261029/render_diagrams.cjs
& .\\.venv-engineering-20261023\\Scripts\\python.exe -B -X utf8 docs/assets/project_structure_manual_expanded_20261029/check_manual.py
```

Historical tests, platform startup, installed packages and scientific accuracy were not reaccepted during expansion. Chapter8 commands record the base inspection; do not blindly rerun scripts in frozen evidence directories. Diagram parsing/rendering and visual-inspection scope are recorded separately from scientific approval.

Two checker issues are retained: [initial diagram matching](assets/project_structure_manual_expanded_20261029/diagram_attempt1.json) found zero because Windows line endings were not handled; normalization and an explicit21-diagram/language assertion corrected it. [Initial teaching check](assets/project_structure_manual_expanded_20261029/delivery_attempt1.json) incorrectly demanded exactly zero binary-float residual; exact rational arithmetic now verifies the teaching identity while retaining floating roundoff. Neither initial result counts as acceptance and no project scientific tolerance changed. Overlapping labels in the inherited level diagram were replaced with process boxes only in this edition; long chains use vertical layouts. See [visual_review.json](assets/project_structure_manual_expanded_20261029/visual_review.json).

All explanatory diagrams appear below in document order as scalable SVGs for readers without Mermaid support:

| Order | Source type | SVG |
|---:|---|---|
'''
        first_heading = '## 阅读导航' if lang=='zh' else '## Reading guide'
        text=text.replace(first_heading,prefix+'\n'+first_heading,1)
        # Keep long explanatory chains readable in a document column.
        def orient(match):
            block=match.group(0)
            if block.count('-->')>=5 and 'flowchart LR' in block:
                block=block.replace('flowchart LR','flowchart TB',1)
            return block
        text=re.sub(r'```mermaid\n[\s\S]*?```',orient,text)
        diagrams=re.findall(r'```mermaid\n([\s\S]*?)```',text)
        for i,d in enumerate(diagrams,1):
            kind=d.splitlines()[0]
            appendix+=f'| {i} | `{kind}` | [SVG](assets/project_structure_manual_expanded_20261029/diagram-{lang}-{i:02}.svg) |\n'
        text+='\n'+appendix
        dest=ROOT/'docs'/f'project_structure_manual_expanded_20261029.{lang}.md'
        dest.write_text(text,encoding='utf-8')
        print(lang,len(text.splitlines()),'lines',len(diagrams),'diagrams')


if __name__=='__main__':
    build()

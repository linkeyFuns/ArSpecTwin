"""Generate a third standalone bilingual edition with a fourteen-stage outcome atlas."""
from pathlib import Path
import json
import re

ROOT=Path(__file__).resolve().parents[3]
OUT=Path(__file__).resolve().parent


def localized(relative,lang):
    if lang=='en' and '.zh.md' in relative:
        alternative=relative.replace('.zh.md','.en.md')
        if (ROOT/alternative).exists():return alternative
    return relative


def link(relative,lang,label=None):
    p=localized(relative,lang)
    return f'[{label or p}](../{p})'


def main():
    stages=json.loads((OUT/'stages.json').read_text(encoding='utf-8'))
    checks=json.loads((OUT/'source_checks.json').read_text(encoding='utf-8'))
    for lang in ('zh','en'):
        zh=lang=='zh'
        if zh:
            text='''# ArSpecTwin 项目说明书：阶段成果总览与详细图解

**第三版 · 2026-10-29 · Asia/Shanghai · 阶段成果图册 + 完整技术说明**

[English](project_stage_atlas_20261029.en.md) · [上一扩充版](project_structure_manual_expanded_20261029.zh.md) · [本版来源核对](assets/project_stage_atlas_20261029/source_checks.json) · [本版交付检查](assets/project_stage_atlas_20261029/delivery_checks.json)

这一版首先回答“项目每一阶段究竟做成了什么，怎样证明，与下一阶段是什么关系”，再保留上一版完整的物理、软件和学习内容。不是仅把执行日志换成流程图。阶段图与总结按14个能力里程碑组织；工程、实验接口与物理数据审查有交叉，**不是14个互不重叠的时间段，也不是14/14代表项目全部完成**。

原年度规划的M1–M12表示月份，M0/M1/M2表示物理模型，本版R01–R14是成果阅读编号。未来版本和全年节点仍是原规划目标，不能从模型名称或软件文件存在推断已经达标。没有生成新的科研批次、拟合、神经网络训练、项目服务或质量门槛。

## 如何阅读本版

1. 先读第一部分的总图和阶段表，定位当前研究主线。
2. 按R01–R14查看各阶段的目标、方法、具体成果、证据、含义、局限与交接。
3. 需要方程、单位、对象和运行细节时转到[第二部分](#technical-manual)，那里完整保留上一扩充版的技术讲解。
4. 需要追到原执行细节时使用[历史章节索引](assets/project_stage_atlas_20261029/history_index.csv)。索引包含168个原进度章节，保留原顺序和行号；一个章节不等于一次独立实验，重复总结不累计样本量。

本版对14阶段的引用路径、代码定位和保存图做了存在及字节身份核对，并读取代表说明与保存值。首个M1模型132记录的资格分区、M2精修80/40/31和当前联合结果另从原产物读取。**没有重新校验每个历史产物的全部祖先来源，也没有重跑所有历史测试。**蓝色框表示已有实现或保存记录，黄色提示条件限制，灰色表示后续；颜色不代表人工物理批准。

<a id="stage-overview"></a>
## 第一部分：阶段成果图册

### A. 项目能力怎样累积

```mermaid
flowchart TB
  F["R01-R04：合同 / 辐射 / 仪器 / 数据"] --> M["R05-R06：M1拟合与学习基线"]
  F --> C["R08-R09：CR软件到有来源条件模型"]
  C --> I["R10：五温度库与参数剖面"]
  I --> D["R11：局部节点与机制解释"]
  D --> J["R14：可用平台与联合工况"]
  E["R07：观测和审查接口"] -.-> I
  S["R12：物理覆盖和候选隔离"] --> D
  Q["R13：工程 / 迁移 / 恢复支撑"] --> F
  Q --> J
  J -.-> N["既定下一步：匹配clipped_table联合条件"]
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  classDef partial fill:#fff3df,stroke:#946928,color:#453315;
  classDef planned fill:#f2f2f2,stroke:#6b7280,color:#333;
  class F,M,C,I,D,J,Q done;
  class E,S partial;
  class N planned;
```

阶段图 G1：能力依赖与成果承接，不按箭头推断发生日期。R13跨阶段提供支持；R07中已有接口不表示正式观测评价已经完成。

### B. 阶段总表与跳转

| 阶段 | 成果主题 | 当前状态 |
|---|---|---|
'''
        else:
            text='''# ArSpecTwin: Stage Outcomes and Detailed Illustrated Project Manual

**Third edition · 2026-10-29 · Asia/Shanghai · Stage atlas + complete technical manual**

[中文](project_stage_atlas_20261029.zh.md) · [Previous expanded edition](project_structure_manual_expanded_20261029.en.md) · [Source inspection](assets/project_stage_atlas_20261029/source_checks.json) · [Delivery checks](assets/project_stage_atlas_20261029/delivery_checks.json)

This edition first explains what each stage achieved, its evidence and its handoff, then retains the complete physical/software/learning manual. It is more than a redrawn execution log. Fourteen capability milestones organize the account. Engineering, observation interfaces and source review overlap: **these are not14disjoint calendar periods, and14/14does not mean overall project completion**.

The annual plan uses M1–M12for months; M0/M1/M2are physical models; R01–R14are reading identifiers. Planned versions and annual milestones remain targets rather than acceptance inferred from names or file existence. No new scientific batches, fits, neural training, project services or quality gates are introduced.

## How to read this edition

1. Read the PartI map/table to locate the research mainline.
2. FollowR01–R14for goals, methods, outcomes, evidence, meaning, limitations and handoffs.
3. Use [PartII](#technical-manual) for equations, units, objects and operation; it retains the previous expanded technical account.
4. Use the [historical heading index](assets/project_stage_atlas_20261029/history_index.csv) for execution detail. It preserves168original progress headings with their order/line numbers. A heading is not an independent experiment; repeated summaries do not add samples.

Stage references, implementation locations and saved figures were checked for existence and byte identity, with representative documents/values read. Eligibility for the first132-rowM1model, M2refinement80/40/31and the joint summary were additionally read from original artifacts. **All ancestry and historical tests were not rerun.** Blue indicates implementation or saved records, amber conditional limits and grey future work, not human physical approval.

<a id="stage-overview"></a>
## Part I. Stage-outcome atlas

### A. How capabilities accumulate

```mermaid
flowchart TB
  F["R01-R04: contracts / radiation / instrument / data"] --> M["R05-R06: M1 fits and learning baselines"]
  F --> C["R08-R09: CR software to sourced model"]
  C --> I["R10: fiveTe library and profiles"]
  I --> D["R11: local nodes and mechanisms"]
  D --> J["R14: usable platform and joint conditions"]
  E["R07: observation and review interfaces"] -.-> I
  S["R12: coverage and candidate isolation"] --> D
  Q["R13: engineering / migration / recovery"] --> F
  Q --> J
  J -.-> N["Existing next: matched clipped_table joint"]
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  classDef partial fill:#fff3df,stroke:#946928,color:#453315;
  classDef planned fill:#f2f2f2,stroke:#6b7280,color:#333;
  class F,M,C,I,D,J,Q done;
  class E,S partial;
  class N planned;
```

Stage Figure G1. Capability dependencies/handoffs, not dates inferred from arrows. R13supports multiple stages. R07interfaces do not establish completed measured evaluation.

### B. Stage table and navigation

| Stage | Outcome theme | Current state |
|---|---|---|
'''
        for s in stages:
            text+=f"| [{s['id']}](#{s['id'].lower()}) | {s['title_'+lang]} | {s['status_'+lang]} |\n"
        for s in stages:
            text+=f"\n<a id=\"{s['id'].lower()}\"></a>\n## {s['id']} · {s['title_'+lang]}\n\n"
            text+=f"**{'当前状态' if zh else 'Current state'}：{s['status_'+lang]}\n\n"
            text+=f"**{'本阶段要解决的问题' if zh else 'Question addressed'}.** {s['goal_'+lang]}\n\n"
            nodes=s['nodes_'+lang]
            text+='```mermaid\nflowchart TB\n'
            for i,label in enumerate(nodes):
                text+=f'  {chr(65+i)}["{label}"]\n'
            text+='  A --> B --> C --> D\n'
            text+='  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;\n  class A,B,C,D done;\n```\n\n'
            text+=f"{'阶段图' if zh else 'Stage Figure'} {s['id']}：{s['outcome_'+lang]}\n\n"
            for key,zhead,ehead in [('method','怎样构建','Construction'),('meaning','成果的研究意义','Research meaning'),
                                  ('limit','尚不能据此宣称什么','Limits'),('handoff','交给下一阶段什么','Handoff')]:
                text+=f"**{zhead if zh else ehead}.** {s[key+'_'+lang]}\n\n"
            text+=f"**{'关键实现或说明' if zh else 'Implementation or guide'}.** "+link(s['code'],lang)+"\n\n"
            text+=f"**{'证据入口' if zh else 'Evidence entries'}.** "+' · '.join(link(p,lang) for p in s['refs'])+'\n\n'
            text+=('这些入口指向实际实现/历史记录；本版未逐项重跑该阶段科学与测试。\n\n' if zh else
                   'These point to implementations/historical records; their science/tests were not individually rerun here.\n\n')
            if s.get('figure'):
                text+=f"![{s['id']} {'保存成果' if zh else 'saved outcome'}](../{s['figure']})\n\n"
                text+=f"{'阶段成果图' if zh else 'Saved outcome figure'} {s['id']}：{s['caption_'+lang]}\n\n"
        if zh:
            text+='''
<a id="stage-synthesis"></a>
## C. 怎样综合判断整体进度

### C.1 成果的四层证据不能互相替代

```mermaid
flowchart TB
  A["实现存在：能调用模块"] --> B["数值/运行证据：给定输入算对"]
  B --> C["条件研究：在明确网络中得到规律"]
  C -.-> D["适用性审查与独立观测评价"]
  D -.-> E["可推广的诊断与研究结论"]
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  classDef partial fill:#fff3df,stroke:#946928,color:#453315;
  classDef planned fill:#f2f2f2,stroke:#6b7280,color:#333;
  class A,B,C done;
  class D partial;
  class E planned;
```

阶段图 G2：证据逐级增加，虚线处仍有独立工作。M1合成恢复与M2条件对照已提供方法证据，但不能跳过适用性和独立评价。

### C.2 与原一年规划对照

| 原规划节点（月份） | 当前实际对应成果 | 仍需保留的判断 |
|---|---|---|
| M1–M3：合同、M0/M1与仪器 | R01–R06已有大量实现及受控研究 | 规划软件版本未作为实际发布；设备标定另审 |
| M4–M5：最小CR | R08软件与R09有来源条件链 | 正式物理批准和完整闭合不能由过程数推断 |
| M6：批量与阶段门 | R04合成数据、R10有限库 | 原full规模及正式G2未据此宣布达标 |
| M7–M8：可辨识性 | R05/R10/R11局部及有限研究 | 不能泛化为全部参数域或全局唯一 |
| M9：不确定度 | 有观测权重、nuisance和剖面工具 | 未发现足以称全链后验/coverage/SBC完成的证据 |
| M10–M11：冻结和盲测 | 已有冻结模拟分组和独立模拟批次 | 不是跨日期真实盲测完成记录 |
| M12：论文与复现包 | 多份图文和来源/运行证据 | 文档数量不等于论文或第三方复现验收完成 |

该对照不修改原计划，也不新增退出门槛。本项目在部分模拟与平台能力上深入，在正式物理批准、独立观测和最终研究评价上仍有不同性质的未完项；不能用单一百分比诚实表达。

### C.3 当前主线与后续分叉

```mermaid
flowchart TB
  A["当前：可用条件模拟与联合补偿实例"] --> B["先做既定同坐标clipped_table联合例"]
  B --> C["比较政策依赖并报告有限结论"]
  C -.-> D["若问题明确再扩温度或参数域"]
  E["新的兼容物理依据"] -.-> F["独立审查与版本化单通道对照"]
  F -.-> C
  G["真实观测最后接入"] -.-> H["按既有合同与独立评价计划执行"]
  H -.-> I["评价模型差异与参数可恢复性"]
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  classDef planned fill:#f2f2f2,stroke:#6b7280,color:#333;
  class A done;
  class B,C,D,E,F,G,H,I planned;
```

阶段图 G3：本版没有执行这些后续任务。科学对照推荐Sol高推理；明确范围的文案与索引可用Luna。不要为额度、文件数或图数而制造新的研究批次。

### C.4 新增核查与历史证据分开

本版新执行的是：14阶段资料读取/定位、71依据文件的字节清单、首个M1模型和M2精修/联合结果的保存值读取、阶段图渲染、图文链接/双语/旧文件保护检查。没有pytest、全库、CI、安装包、项目平台启动或新科学计算。

完整历史章节见[CSV索引](assets/project_stage_atlas_20261029/history_index.csv)；阶段资料见[结构化阶段记录](assets/project_stage_atlas_20261029/stages.json)；本轮结论见[交付检查](assets/project_stage_atlas_20261029/delivery_checks.json)。CSV保留168项，不声称它们覆盖没有写入progress的每次对话。R14最新状态另依据顶部记录及当前专门说明。

<a id="technical-manual"></a>
## 第二部分：完整物理、软件与学习说明

以下完整保留第二版技术内容、原公式与图解。原文中的“本次核查”属于基础/扩充版本的记录；第三版新增阶段整理的范围与证据见第一部分，不将历史测试重命名为第三版重跑。

---

'''
        else:
            text+='''
<a id="stage-synthesis"></a>
## C. Assessing overall progress

### C.1 Four evidence levels are not interchangeable

```mermaid
flowchart TB
  A["Implementation: callable modules"] --> B["Numerical/runtime evidence for given inputs"]
  B --> C["Conditional research within explicit networks"]
  C -.-> D["Applicability review and independent observations"]
  D -.-> E["Generalizable diagnostic/research conclusions"]
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  classDef partial fill:#fff3df,stroke:#946928,color:#453315;
  classDef planned fill:#f2f2f2,stroke:#6b7280,color:#333;
  class A,B,C done;
  class D partial;
  class E planned;
```

Stage Figure G2. Dashed transitions require independent work. M1synthetic recovery and M2contrasts support methods without replacing applicability/evaluation.

### C.2 Comparison with the original annual plan

| Planned months | Actual corresponding outcomes | Remaining distinction |
|---|---|---|
| M1–M3contracts/M0/M1/instrument | SubstantialR01–R06implementation/studies | Planned versions are not releases; calibration separate |
| M4–M5minimalCR | R08software andR09sourced conditional chain | Process count does not prove approval/full closure |
| M6batches/gate | R04synthetic data,R10finite library | Planned full scale/formalG2not declared satisfied |
| M7–M8identifiability | R05/R10/R11local/finite studies | Not all-domain/global uniqueness |
| M9uncertainty | Weights,nuisance and profile tools | No evidence sufficient for complete posterior/coverage/SBC |
| M10–M11freeze/blind evaluation | Frozen synthetic groups/independent batches | Not completed real cross-date blind evaluation |
| M12paper/reproduction package | Numerous reports and provenance/execution evidence | File count is not paper/third-party acceptance |

This comparison changes neither the plan nor its gates. Simulation/platform capabilities are advanced while approval, independent observations and final evaluation have different remaining requirements; a single completion percentage would obscure them.

### C.3 Current mainline and later branches

```mermaid
flowchart TB
  A["Current usable modelling and joint compensation"] --> B["Existing next: matched clipped_table joint"]
  B --> C["Compare policy dependence within scope"]
  C -.-> D["ExtendTe/domain only for a clear question"]
  E["New compatible physical evidence"] -.-> F["Review and versioned single-channel contrast"]
  F -.-> C
  G["Measured observations supplied later"] -.-> H["Existing contracts and independent plan"]
  H -.-> I["Model discrepancy and recoverability evaluation"]
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  classDef planned fill:#f2f2f2,stroke:#6b7280,color:#333;
  class A done;
  class B,C,D,E,F,G,H,I planned;
```

Stage Figure G3. These next steps were not executed here. Sol high is recommended for physical contrasts; Luna can suit bounded editing/indexing. Quota, files and figures are not reasons to invent research batches.

### C.4 New inspection versus historical evidence

New work read/located14stage accounts, recorded71source-file byte identities, read original M1/refinement/joint values, rendered stage diagrams, and checked links/bilingual correspondence/preservation. No pytest, full suite,CI,package acceptance,project startup or scientific calculation was run.

See the [heading index](assets/project_stage_atlas_20261029/history_index.csv), [structured stages](assets/project_stage_atlas_20261029/stages.json) and [delivery checks](assets/project_stage_atlas_20261029/delivery_checks.json). The168index entries are not every conversation step absent from progress. R14also relies on current top records and dedicated guides.

<a id="technical-manual"></a>
## Part II. Complete physical, software and learning manual

The second-edition technical content, equations and diagrams are retained below. Original “this inspection” statements refer to their base/expanded records. Third-edition stage inspection is scoped in PartI; historical tests are not relabelled as new runs.

---

'''
        original=(ROOT/'docs'/f'project_structure_manual_expanded_20261029.{lang}.md').read_text(encoding='utf-8')
        original=original[original.index('\n')+1:]
        original=original.replace(f'(project_structure_manual_expanded_20261029.{"en" if zh else "zh"}.md)',
                                  f'(project_stage_atlas_20261029.{"en" if zh else "zh"}.md)')
        text+=original
        total=len(re.findall(r'```mermaid\n',text))
        tail='\n<a id="atlas-diagrams"></a>\n'+('## 第三版完整解释图索引\n\n' if zh else '## Third-edition explanatory diagram index\n\n')
        tail+=('共38幅解释图。按本文出现顺序：1为G1，2–15为R01–R14，16–17为G2/G3，18–38为技术分册原21图。保存科研图共15次引用、14个不同文件，重复引用不代表新增独立结果。所有SVG可单独放大阅读。\n\n' if zh else
               'There are38explanatory diagrams:1isG1,2–15areR01–R14,16–17areG2/G3,and18–38are the retained21technical diagrams. Saved scientific images have15placements/14unique files; repeated references are not independent results. SVGs are scalable.\n\n')
        tail+='| # | SVG |\n|---:|---|\n'
        for i in range(1,total+1):
            tail+=f'| {i} | [SVG](assets/project_stage_atlas_20261029/diagram-{lang}-{i:02}.svg) |\n'
        text+=tail
        dest=ROOT/'docs'/f'project_stage_atlas_20261029.{lang}.md'
        dest.write_text(text,encoding='utf-8')
        print(lang,len(text.splitlines()),'lines',total,'diagrams')


if __name__=='__main__':main()

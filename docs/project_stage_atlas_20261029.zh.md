# ArSpecTwin 项目说明书：阶段成果总览与详细图解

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
| [R01](#r01) | 研究范围、工程骨架与数据合同 | 合同与基础设施已实现；正式版本基线未完成 |
| [R02](#r02) | 原子辐射、M0与M1本征谱 | 辐射与M1参考链已实现；物理解释范围有限 |
| [R03](#r03) | 通用仪器、计数和数值传播 | 通用测量链已实现；具体仪器标定仍独立 |
| [R04](#r04) | 批量设计、数据集与学习输入 | 合成数据合同和多批次接入已有；不等于实测数据集完成 |
| [R05](#r05) | M1物理拟合、仪器失配与可辨识性 | M1多类受控研究已完成；不外推为M2实测结论 |
| [R06](#r06) | 学习基线、冻结预测与同观测比较 | 学习基线和预测/重放路径已实现；泛化范围受限 |
| [R07](#r07) | 实验、标定和人工审查接口 | 接口与审查边界已实现；正式实验评价不据此宣称完成 |
| [R08](#r08) | M2拓扑、外部速率和合成软件消融 | CR软件框架与合成检查已有；外部运行/正式准入分开 |
| [R09](#r09) | 有来源Maxwell速率与139过程模型 | 有来源条件研究链已接通；不是完整放电闭合 |
| [R10](#r10) | 五温度库、有限检索与参数剖面 | 有限库/局部诊断已完成；全局恢复结论未建立 |
| [R11](#r11) | 非整数温度、残差与机制干预 | 有限节点和机制研究已有；响应限于所述条件 |
| [R12](#r12) | 物理覆盖、缺项候选与来源审查 | 覆盖与隔离决定明确；候选缺项尚未补齐 |
| [R13](#r13) | 工程整改、迁移与证据恢复支撑线 | 多项定向整改完成；当前全面验收与版本基线仍未建立 |
| [R14](#r14) | 可用平台、单因素与联合工况收束 | 可用链与zero_onset联合例完成；匹配政策联合例待做 |

<a id="r01"></a>
## R01 · 研究范围、工程骨架与数据合同

**当前状态：合同与基础设施已实现；正式版本基线未完成

**本阶段要解决的问题.** 先明确软件接收什么、输出什么，防止物理量、数据来源和研究目标在开发中混用。这个阶段的成果是后续模块可共同遵守的合同，而不是已经解决了温度诊断。

```mermaid
flowchart TB
  A["范围与单位约定"]
  B["schema / 稳定ID / 来源"]
  C["包结构与检查配置"]
  D["各计算链共同合同"]
  A --> B --> C --> D
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class A,B,C,D done;
```

阶段图 R01：现有包、schema、配置和决策记录已支撑后续多条计算链。新增一项物理输入时可以先判断字段、单位、状态和来源是否一致，而不用每个工作流自行猜测数据含义。

**怎样构建.** 采用src包结构、Pydantic严格模型、带单位的配置、稳定原子状态ID、来源及权利字段，并建立pytest、Ruff、mypy和CI声明。原年度规划把M0/M1/M2分成物理模型层级，又按月列M1–M12时间节点；本图册使用R编号避免混淆。

**成果的研究意义.** 把隐含约定转为可检查对象，是可复现研究的起点。合同校验成功只证明所给结构满足约束，不证明参数值或物理来源正确。

**尚不能据此宣称什么.** 项目包仍标0.1.0，Git无提交基线；CI文件存在不等于当前全库在CI已通过。原规划提出的后续版本号是目标，不能当作实际发布历史。

**交给下一阶段什么.** 向R02–R14交付共同数据语言；还需独立建立可审查版本基线，不能用文档版本号替代Git历史。

**关键实现或说明.** [src/arspectwin/schemas.py](../src/arspectwin/schemas.py)

**证据入口.** [ArSpecTwin_Codex编程实施规划.md](./history/ArSpecTwin_Codex编程实施规划.md) · [pyproject.toml](../pyproject.toml) · [src/arspectwin/schemas.py](../src/arspectwin/schemas.py) · [.github/workflows/ci.yml](../.github/workflows/ci.yml)

这些入口指向实际实现/历史记录；本版未逐项重跑该阶段科学与测试。


<a id="r02"></a>
## R02 · 原子辐射、M0与M1本征谱

**当前状态：辐射与M1参考链已实现；物理解释范围有限

**本阶段要解决的问题.** 先建立从上能级粒子数到谱线的可信数值通路，再研究粒子数如何形成。这样可以把辐射和仪器错误与动力学问题分开。

```mermaid
flowchart TB
  A["能级 / A / 给定柱密度"]
  B["M0或M1上态分配"]
  C["整线辐亮度与Voigt"]
  D["可检查的源谱与积分"]
  A --> B --> C --> D
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class A,B,C,D done;
```

阶段图 R02：已有柱密度到辐亮度、有限集合布居、本征线形、分支共享上态和像素积分实现。该路径提供可控输入，使面积、单位、线宽、选线和噪声研究有明确基准。

**怎样构建.** M0直接给定上能级柱密度；M1在选定不同上能级集合内按有效Boltzmann因子分配柱密度。使用A值和光子能量计算整线辐亮度，叠加归一化Voigt并积分至像素。早期示例选12条ArI线，不把NIST相对强度当作装置预测。

**成果的研究意义.** 它回答给定发光粒子时应当看到什么，不负责证明这些粒子在实际放电中有多少。后续M2改变的是布居来源，后半段辐射和测量思想仍可复用。

**尚不能据此宣称什么.** M1有效激发温度不等于电子温度；所选上态总柱密度不等于全部氩柱密度。当前M2已有29支路，不能把12线示例说成全项目统一线表。

**交给下一阶段什么.** 给R03仪器和R05反演提供可解释的源谱；给R09的CR到发射映射提供单位和线形参照。

**关键实现或说明.** [src/arspectwin/spectra/atomic.py](../src/arspectwin/spectra/atomic.py)

**证据入口.** [src/arspectwin/spectra/lines.py](../src/arspectwin/spectra/lines.py) · [src/arspectwin/spectra/atomic.py](../src/arspectwin/spectra/atomic.py) · [docs/forward_physics_model.zh.md](../docs/forward_physics_model.zh.md) · [docs/project_stage_report_2026-10-01.zh.md](../docs/project_stage_report_2026-10-01.zh.md)

这些入口指向实际实现/历史记录；本版未逐项重跑该阶段科学与测试。


<a id="r03"></a>
## R03 · 通用仪器、计数和数值传播

**当前状态：通用测量链已实现；具体仪器标定仍独立

**本阶段要解决的问题.** 把理想发射转成可与光谱仪对应的像素观测，并判断源线宽、仪器展宽、像素和电子学分别造成什么影响。

```mermaid
flowchart TB
  A["本征谱与仪器合同"]
  B["响应 / ILSF / 像素积分"]
  C["曝光 / 噪声 / 电子学"]
  D["期望与采样计数分开保存"]
  A --> B --> C --> D
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class A,B,C,D done;
```

阶段图 R03：已有源谱到期望计数与电子学输出、吞吐量审计、像素相位/密度及分辨率对照。当前代表M2配置为650–1100nm、8192像素，通用配置也存在200–1100nm几何示例。

**怎样构建.** 按响应加权、波长依赖ILSF、像素边界积分、曝光与计数转换、暗信号的顺序传播；支持噪声、满阱、ADC、非线性和掩码。另有受限解析/逐线后端，用CPU参考及适用域约束检查加速，不能因更快就扩大模型范围。

**成果的研究意义.** 同一发射在不同仪器上可能有不同峰高和可区分性。该阶段让后续拟合可以明确处理仪器，而不是把所有差异都归于等离子体。

**尚不能据此宣称什么.** 通用响应和计数转换是模拟假设，非真实设备标定。无rng的期望不含随机抽样，expected与ADC后的counts也不能混称。几何波段不等于已覆盖所有发射物种和谱线。

**交给下一阶段什么.** 把可重复、带掩码和曝光身份的观测交给R04数据与R05/R06推断。

**关键实现或说明.** [src/arspectwin/instrument/general.py](../src/arspectwin/instrument/general.py)

**证据入口.** [src/arspectwin/instrument/general.py](../src/arspectwin/instrument/general.py) · [src/arspectwin/instrument/throughput.py](../src/arspectwin/instrument/throughput.py) · [docs/pixel_integration_local_quadrature.zh.md](../docs/pixel_integration_local_quadrature.zh.md) · [docs/m1_instrument_profiles.zh.md](../docs/m1_instrument_profiles.zh.md)

这些入口指向实际实现/历史记录；本版未逐项重跑该阶段科学与测试。


<a id="r04"></a>
## R04 · 批量设计、数据集与学习输入

**当前状态：合成数据合同和多批次接入已有；不等于实测数据集完成

**本阶段要解决的问题.** 从单条漂亮谱转为可审查的样本集，同时避免随机种子、物理分组、真值和失败样本在流转中丢失。

```mermaid
flowchart TB
  A["参数域与确定性种子"]
  B["批量模拟 / QC / 失败保留"]
  C["计数 / 掩码 / 真值 / 分组"]
  D["冻结学习与评价输入"]
  A --> B --> C --> D
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class A,B,C,D done;
```

阶段图 R04：早期首个M1学习基线输入132条记录、804候选像素；其中75训练、12验证、12测试，其余33理想参考默认排除。该数字描述特定历史批次，不是全项目总样本量。后续有扩充模拟集和增量接入。

**怎样构建.** 实现参数域与批次合同、确定性子种子、逐案例QC和失败保留；把计数、有效掩码、曝光、真值和物理组连接起来。随后增加原生仪器网格、共同波段和局部线特征，跨仪器处理不通过随意重采样伪装一致。

**成果的研究意义.** 样本资格和物理分组使训练成绩可解释；重复曝光不能冒充独立工况，新增数据不能在看到测试结果后悄悄改变分区。

**尚不能据此宣称什么.** 数据量和文件数不是独立实验数量。模拟真值由生成器提供，不能自动转成真实观测标签；原年度规划中full规模只是目标，不以规划数字宣称完成。

**交给下一阶段什么.** 向R06交付冻结分组与特征输入，向R05提供同观测的物理恢复对象。

**关键实现或说明.** [src/arspectwin/datasets/m1_learning.py](../src/arspectwin/datasets/m1_learning.py)

**证据入口.** [src/arspectwin/simulate/batch.py](../src/arspectwin/simulate/batch.py) · [docs/m1_learning_dataset.zh.md](../docs/m1_learning_dataset.zh.md) · [docs/m1_joint_learning_dataset.zh.md](../docs/m1_joint_learning_dataset.zh.md) · [docs/m1_ridge_baseline.zh.md](../docs/m1_ridge_baseline.zh.md)

这些入口指向实际实现/历史记录；本版未逐项重跑该阶段科学与测试。


<a id="r05"></a>
## R05 · M1物理拟合、仪器失配与可辨识性

**当前状态：M1多类受控研究已完成；不外推为M2实测结论

**本阶段要解决的问题.** 在可控M1模拟域中理解为什么参数能或不能恢复，尤其区分噪声、响应偏错、背景与线宽补偿。

```mermaid
flowchart TB
  A["相同保存观测"]
  B["多初值拟合与受控约束"]
  C["响应 / 宽度 / 背景补偿"]
  D["成功与失败边界报告"]
  A --> B --> C --> D
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class A,B,C,D done;
```

阶段图 R05：第138–142步形成五类保存研究；第144步补齐响应中心三档×精度两档并加无约束参考。相同48条含噪观测的七组共336个拟合，其中新增48、复用288。可展示约束偏错与约束强弱分别怎样影响恢复。

**怎样构建.** 采用有界/多初值拟合、观测权重、响应约束、局部Jacobian/SVD和有限路径；进一步比较已知仪器宽度与同时拟合双宽度、不同曝光、响应约束中心和精度。对照尽量使用相同保存观测，避免改变多个因素却只归因于一个。

**成果的研究意义.** 该成果把拟合好坏变成可以追查的误差来源，而不是只报告一个最优温度。较强先验若中心错误，可能更稳定地把参数推偏；更小形式误差不一定更准确。

**尚不能据此宣称什么.** 结果属于M1有效参数与模拟仪器，不是M2电子温度实测精度。336个拟合不是336个独立实验；局部几何和有限噪声例不自动给总体置信度。

**交给下一阶段什么.** 为R06学习—物理对照建立参照，也为R10的M2参数补偿研究提供方法经验。

**关键实现或说明.** [src/arspectwin/infer/m1_response_factorial_completion.py](../src/arspectwin/infer/m1_response_factorial_completion.py)

**证据入口.** [docs/m1_response_factorial_completion.zh.md](../docs/m1_response_factorial_completion.zh.md) · [docs/m1_research_overview.zh.md](../docs/m1_research_overview.zh.md) · [src/arspectwin/identifiability/m1_width_profile.py](../src/arspectwin/identifiability/m1_width_profile.py)

这些入口指向实际实现/历史记录；本版未逐项重跑该阶段科学与测试。

![R05 保存成果](../reports/m1_response_factorial_report_20261008_v0.1.0/seven-case-point-statistics.png)

阶段成果图 R05：七组响应约束对照。按源点、约束组和指标分别读取温度偏差、离散程度与RMSE；图中源真值用于事后合成评分，不是优化输入。不同统计量不可因放在同图就混称精度。


<a id="r06"></a>
## R06 · 学习基线、冻结预测与同观测比较

**当前状态：学习基线和预测/重放路径已实现；泛化范围受限

**本阶段要解决的问题.** 检验模拟域中简单学习模型能提供什么，同时把训练、模型选择、独立评价和后续预测分开，避免训练成绩替代研究结论。

```mermaid
flowchart TB
  A["冻结物理组与合格样本"]
  B["训练预处理 / 验证选模型"]
  C["保存参数与来源"]
  D["新观测预测及分组评价"]
  A --> B --> C --> D
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class A,B,C,D done;
```

阶段图 R06：可以读取保存模型直接预测，保存逐样本结果、分组误差和非物理状态，不必重训。六目标包含M1激发温度、选定柱密度、线宽、背景及响应形状量；变换与评价的分区规则可检查。

**怎样构建.** 首个ridge模型对计数率做训练集决定的变换、掩码和曝光拼接，验证集选择正则化，再保存参数与来源。后续增加摘要、共同波段、局部线等输入，建立原生任务到冻结模型的桥接、学习与物理恢复的同观测诊断，以及版本化确定性重放。

**成果的研究意义.** 成果是一个有对照、可重放的推断基线。它使速度与误差可以比较，也能识别模型在哪些模拟域失效，而不是凭神经网络复杂度判断先进性。

**尚不能据此宣称什么.** ridge不是神经网络；M1六目标不等于同时恢复Te、ne和两β。没有证据把模型推广至未评价仪器、真实观测或不同物理生成器；非物理预测不能静默截断后只报好结果。

**交给下一阶段什么.** 与R05形成同观测学习/物理基线；实验评价和M2推断仍走各自合同。

**关键实现或说明.** [src/arspectwin/learn/m1_ridge.py](../src/arspectwin/learn/m1_ridge.py)

**证据入口.** [docs/m1_ridge_baseline.zh.md](../docs/m1_ridge_baseline.zh.md) · [docs/m1_summary_ridge.zh.md](../docs/m1_summary_ridge.zh.md) · [docs/m1_native_job_bridge.zh.md](../docs/m1_native_job_bridge.zh.md) · [src/arspectwin/learn/m1_ridge.py](../src/arspectwin/learn/m1_ridge.py)

这些入口指向实际实现/历史记录；本版未逐项重跑该阶段科学与测试。

![R06 保存成果](../reports/pre_experiment_ar_i_m1_ridge_baseline_v0.1.0/prediction-parity.png)

阶段成果图 R06：首个六目标模型的保存预测对照。先确认目标单位与训练/验证/测试分区，再读对角线附近散点；各目标轴尺度不同，不能仅凭点云视觉宽度比较性能。该图只代表对应历史批次。


<a id="r07"></a>
## R07 · 实验、标定和人工审查接口

**当前状态：接口与审查边界已实现；正式实验评价不据此宣称完成

**本阶段要解决的问题.** 为后续真实数据接入保留明确入口，提前约束单位、波长介质、标定关系、掩码和评价分区，而不拿占位数据冒充实验。

```mermaid
flowchart TB
  A["实验与标定文件需求"]
  B["接入审计 / 单位 / 来源"]
  C["观测与仪器上下文"]
  D["独立评价接口；批准另记"]
  A --> B --> C --> D
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class A,B,C,D done;
```

阶段图 R07：存在从接入审计到观测、预处理、实验仪器上下文、目标函数和试验账本的合同。早期校准采集请求准备了五类空表和待采字段；空表是需求清单，不是已采标定值。

**怎样构建.** 实现EXP-AR输入清单、文件角色/摘要、只读受限路径、SI表格和交叉引用；观测适配器保留原计数、暗计数、波长、响应/ILSF、不确定度与掩码。人工审核决定与机器检查分离，物理输入包绑定准确对象和哈希。

**成果的研究意义.** 模块化已使模拟和未来观测可以在明确边界连接；真实数据最后加入时，无需把物理核心改成一个任意CSV读取器。

**尚不能据此宣称什么.** 输入合同存在不等于实验准确性已验证。未识别的人机批准、未知使用权或未标定响应不能由字段齐全替代；本阶段不据此阻断已授权的条件模拟。

**交给下一阶段什么.** 保留用于未来统一接入、独立评价和正式阶段门的接口，当前模拟继续沿R09–R14推进。

**关键实现或说明.** [src/arspectwin/experiment/observation.py](../src/arspectwin/experiment/observation.py)

**证据入口.** [docs/experimental_data_intake.md](../docs/experimental_data_intake.md) · [src/arspectwin/experiment/observation.py](../src/arspectwin/experiment/observation.py) · [docs/decisions/ADR-0007-physical-input-human-review-boundary.md](../docs/decisions/ADR-0007-physical-input-human-review-boundary.md) · [docs/decisions/ADR-0014-experimental-likelihood-boundary.md](../docs/decisions/ADR-0014-experimental-likelihood-boundary.md)

这些入口指向实际实现/历史记录；本版未逐项重跑该阶段科学与测试。


<a id="r08"></a>
## R08 · M2拓扑、外部速率和合成软件消融

**当前状态：CR软件框架与合成检查已有；外部运行/正式准入分开

**本阶段要解决的问题.** 先把CR求解和全链保存行为做成可测试的软件，再逐步接入真正适用的物理输入。这个阶段必须标明哪些图只是软件夹具。

```mermaid
flowchart TB
  A["15态拓扑与假设测试率"]
  B["矩阵 / 归一化 / 开关"]
  C["54尝试形成27对照"]
  D["软件消融通过；物理批准分离"]
  A --> B --> C --> D
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class A,B,C,D done;
```

阶段图 R08：已有54尝试/27配对条件的test-only全网格消融总览，以及更细速率组/像素软件分析。BOLSIG+请求可准备，但prepared_not_executed不是实际外部求解；正式M2/G2就绪审计可正确给出blocked。

**怎样构建.** 建立15态拓扑、过程开关、E/N速率导入与无外推插值、来源绑定的有效4s弛豫合同、列布居矩阵和归一化求解。使用假设速率合成配置检查消融、失败、饱和和零基线保留，不补造外部求解结果。

**成果的研究意义.** 验证的是开关、矩阵、保存和错误合同能工作；后来的有来源Maxwell链是在这一基础上增加物理数据路径，不应把两阶段的图当同等证据。

**尚不能据此宣称什么.** 合成例包含极端测试密度及固定假设率；各E/N面板相同是夹具设定，不是氩对电场不敏感的结论。测试解成功不代表正式物理准入通过。

**交给下一阶段什么.** 向R09交付通用矩阵与辐射接口，同时保留正式外部输入和人工准入路径。

**关键实现或说明.** [src/arspectwin/kinetics/system.py](../src/arspectwin/kinetics/system.py)

**证据入口.** [docs/m2_forward_ablation_overview.zh.md](../docs/m2_forward_ablation_overview.zh.md) · [src/arspectwin/kinetics/reduced.py](../src/arspectwin/kinetics/reduced.py) · [src/arspectwin/kinetics/bolsig.py](../src/arspectwin/kinetics/bolsig.py) · [docs/decisions/ADR-0006-m2-g2-readiness-gate.md](../docs/decisions/ADR-0006-m2-g2-readiness-gate.md)

这些入口指向实际实现/历史记录；本版未逐项重跑该阶段科学与测试。

![R08 保存成果](../reports/synthetic_m2_forward_overview_v0.1.1/m2-ablation-overview.png)

阶段成果图 R08：仅用于软件测试的全网格消融图。不是实际氩预测；E/N面板和极端密度来自测试设定。保留此图是为了说明项目怎样从软件可测走到有来源物理研究，而不是把它并入真实温度结果。


<a id="r09"></a>
## R09 · 有来源Maxwell速率与139过程模型

**当前状态：有来源条件研究链已接通；不是完整放电闭合

**本阶段要解决的问题.** 从假设速率的软件演示推进到能说明每个碰撞、辐射项来源的中性氩条件模型。

```mermaid
flowchart TB
  A["Puech / NGFSRDW / NIST"]
  B["Maxwell平均与详细平衡"]
  C["15态 / 139过程 / 两政策"]
  D["29线与像素参考谱"]
  A --> B --> C --> D
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class A,B,C,D done;
```

阶段图 R09：当前代表网络15态、139登记过程：28基态电子、29光学辐射、2共振返回、68逐级电子、12混合电子。可由稳态分数生成29线辐亮度及8192像素参考谱。

**怎样构建.** 映射Puech基态激发和NGFSRDW激发态截面，按明确Maxwell分布平均，详细平衡构造逆率；加入29光学分支、两共振βA、34逐级正逆和6混合正逆，检查重复点与阈值政策。

**成果的研究意义.** 开始能够解释谱形对特定过程与供体的依赖，而不是仅给定一个上态分配。来源与单位可追溯使结果能被核查，但没有把数据标签自动改为科学批准。

**尚不能据此宣称什么.** 34不等于40逐级对完整覆盖；登记139也不等于所有边界条件下139项均非零。该模型不自洽求电场、离子、壁面和完整辐射输运；β由外部指定。

**交给下一阶段什么.** 向R10交付可扩温度的条件模型，向R11/R12交付过程级机制和缺项账本基础。

**关键实现或说明.** [src/arspectwin/kinetics/temperature_node.py](../src/arspectwin/kinetics/temperature_node.py)

**证据入口.** [docs/m2_physics_coverage_20261025.zh.md](../docs/m2_physics_coverage_20261025.zh.md) · [src/arspectwin/kinetics/temperature_node.py](../src/arspectwin/kinetics/temperature_node.py) · [src/arspectwin/simulate/m2_population_spectrum_checked.py](../src/arspectwin/simulate/m2_population_spectrum_checked.py) · [docs/project_structure_manual_expanded_20261029.zh.md](../docs/project_structure_manual_expanded_20261029.zh.md)

这些入口指向实际实现/历史记录；本版未逐项重跑该阶段科学与测试。


<a id="r10"></a>
## R10 · 五温度库、有限检索与参数剖面

**当前状态：有限库/局部诊断已完成；全局恢复结论未建立

**本阶段要解决的问题.** 温度点变密后，检验原先易分的谱形是否会混淆，并区分温度排序能力和ne/β参数恢复能力。

```mermaid
flowchart TB
  A["648旧点与432新增点"]
  B["1080布居 / 29线条件库"]
  C["观测检索与800局部尝试"]
  D["剖面显示补偿与贴边"]
  A --> B --> C --> D
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class A,B,C,D done;
```

阶段图 R10：库含Te1/2/3/4/5、3密度、两政策和独立6×6β网格，共1080条件的布居与29线积分。精修保存80组观测和800次尝试；含噪40解中31个所选参数贴边。剖面保存8组、456节点、1824尝试。

**怎样构建.** 复用Te1/3/5的648组，新增Te2/4的432组CR；新温度平均仅对需要的新逐级/混合记录进行，共160次，28条精确基态系数复用。之后构造多线比较、曝光/亮度检索、固定Te局部精修、原始SSE剖面和理想已知β对照。

**成果的研究意义.** 已经能对参数补偿作数值诊断，揭示低SSE或温度排第一并不等于全部参数准确。多个谱线往往提供比少数线更多形状信息，但仍须限定具体库和规则。

**尚不能据此宣称什么.** 1080是布居/线积分库条件数，不是本阶段新生成1080条全仪器像素谱。有限库选择不是连续Te估计；局部剖面不是全局最小或置信区间；真值β只用于理想对照。

**交给下一阶段什么.** 向R11提出非整数温度留出问题，向R14提供单条件参数域和补偿研究依据。

**关键实现或说明.** [src/arspectwin/infer/m2_continuous_refinement.py](../src/arspectwin/infer/m2_continuous_refinement.py)

**证据入口.** [docs/m2_temperature_population_grid.zh.md](../docs/m2_temperature_population_grid.zh.md) · [tasks/plan.md](../tasks/plan.md) · [reports/m2_continuous_refinement_20261023_v0.1.0/results.zh.md](../reports/m2_continuous_refinement_20261023_v0.1.0/results.zh.md) · [reports/m2_parameter_profiles_20261024_v0.1.0/](../reports/m2_parameter_profiles_20261024_v0.1.0/) · [reports/m2_fixed_beta_control_20261024_v0.1.0/results.zh.md](../reports/m2_fixed_beta_control_20261024_v0.1.0/results.zh.md)

这些入口指向实际实现/历史记录；本版未逐项重跑该阶段科学与测试。

![R10 保存成果](../reports/m2_parameter_profiles_20261024_v0.1.0/residual-heldout-18.png)

阶段成果图 R10：另一组heldout剖面，读各排标题中的Te、输入与曝光模式，再看原始加权SSE和坐标范围。与heldout-10不是同一观测，不用图形相似就推断相同误差或统计置信度。


<a id="r11"></a>
## R11 · 非整数温度、残差与机制干预

**当前状态：有限节点和机制研究已有；响应限于所述条件

**本阶段要解决的问题.** 不再只在离散整数库上挑最近谱，而是计算新温度的实际正演，再追查剩余误差由哪些波段、能级与供体产生。

```mermaid
flowchart TB
  A["2.25 / 2.5 / 2.75精确速率"]
  B["六个保存温度政策视图"]
  C["残差 / 上态 / 供体账本"]
  D["24混合干预与排序对照"]
  A --> B --> C --> D
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class A,B,C,D done;
```

阶段图 R11：Te2.5相对旧五节点固定亮度偏向2eV，自由亮度偏向3eV；加入邻节点后固定偏向2.25，自由偏向2.75。已有24组混合扰动，Te2.5时811线约+10.42%至+12.00%或−8.63%至−10.04%，750/751绝对变化≤0.277%。

**怎样构建.** 显式平均Te2.5及2.25/2.75的新激发态系数，复用精确基态记录；固定原模型与仪器生成六个政策/温度保存视图。再做亮度留出对照、像素残差/窗口归账、上态和4s供体账本，最后成对缩放混合率并重新求稳态。

**成果的研究意义.** 谱差现在能沿像素—谱线—上态—供体追溯，并通过干预研究耦合响应。这是从生成曲线到解释机制的重要推进。

**尚不能据此宣称什么.** 混合倍率0.8/1.25是受控扰动，不是截面误差条。流量占比不是因果弹性；窗口贡献不是某条跃迁独占。非整数节点仍为有限精确节点，不是任意连续Te库。

**交给下一阶段什么.** 向R12指明数据缺口和优先级；向R14提供可配置的直接正演与机制展示。

**关键实现或说明.** [src/arspectwin/kinetics/population_flux_budget.py](../src/arspectwin/kinetics/population_flux_budget.py)

**证据入口.** [docs/m2_te2p5_forward.zh.md](../docs/m2_te2p5_forward.zh.md) · [docs/m2_local_temperature_nodes.zh.md](../docs/m2_local_temperature_nodes.zh.md) · [docs/m2_feature_windows.zh.md](../docs/m2_feature_windows.zh.md) · [docs/m2_mixing_perturbation_results.zh.md](../docs/m2_mixing_perturbation_results.zh.md)

这些入口指向实际实现/历史记录；本版未逐项重跑该阶段科学与测试。

![R11 保存成果](../reports/m2_mixing_analysis_20261027_v0.1.0/spectra.png)

阶段成果图 R11：混合率倍率0.8/1/1.25的保存期望谱。两政策与两种干预范围分面，保持绝对幅度；变化反映整个网络重新稳态后的响应，不只改了一条谱线高度。


<a id="r12"></a>
## R12 · 物理覆盖、缺项候选与来源审查

**当前状态：覆盖与隔离决定明确；候选缺项尚未补齐

**本阶段要解决的问题.** 明确哪些物理对已接入、哪些真正缺失、哪些仅有候选，防止把能下载的数据直接等同于适用输入。

```mermaid
flowchart TB
  A["40对库存与来源证据"]
  B["34已接入 / 6缺口"]
  C["候选隔离与能量一致性核对"]
  D["可用基线继续；未批准不晋升"]
  A --> B --> C --> D
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class A,B,C,D done;
```

阶段图 R12：当前34逐级对与6缺口明确，另有一项弱辐射候选。BSR62339已取得211点，但名义阈值1.772eV与本地能隙1.64944538eV仍差0.12255462eV；能量约定追溯后仍未把它接入默认139过程。

**怎样构建.** 建立40逐级配对和40辐射配对覆盖矩阵；区分未列出、缺阈值、未批准A值与已覆盖表。查原始论文/数据库，保存失败获取与能量对照；对弱支路作隔离条件研究，BSR候选单独保存，不平移原能量轴来强行一致。

**成果的研究意义.** 本阶段的重要成果包含有依据地拒绝过早接入，而不只是增加一个通道。缺项保持未知，后续对照才不会被未经说明的补零或能量平移污染。

**尚不能据此宣称什么.** 科研用途条款同意不等于物理批准；有覆盖区间的部分积分不等于总率；弱支路候选A=1000s⁻¹的条件敏感性不等于已确定A值。此来源核查已收束，不应反复下载阻滞现有模拟。

**交给下一阶段什么.** 新兼容依据或明确人工决定到位后，再增量承接单通道对照；当前条件模型继续可用。

**关键实现或说明.** [src/arspectwin/kinetics/ngfsrdw_stepwise.py](../src/arspectwin/kinetics/ngfsrdw_stepwise.py)

**证据入口.** [docs/m2_physical_scope_20261027.zh.md](../docs/m2_physical_scope_20261027.zh.md) · [docs/m2_bsr_acquisition.zh.md](../docs/m2_bsr_acquisition.zh.md) · [docs/m2_bsr_energy_alignment.zh.md](../docs/m2_bsr_energy_alignment.zh.md) · [docs/m2_751_compatibility.zh.md](../docs/m2_751_compatibility.zh.md)

这些入口指向实际实现/历史记录；本版未逐项重跑该阶段科学与测试。

![R12 保存成果](../reports/m2_physical_scope_20261027_v0.1.0/stepwise-coverage.png)

阶段成果图 R12：4s到4p的覆盖矩阵。色块表达该配对的资料与模型状态，不表示速率大小或跃迁强弱。表中未接入不能读成物理为零；状态应与候选说明一起核查。


<a id="r13"></a>
## R13 · 工程整改、迁移与证据恢复支撑线

**当前状态：多项定向整改完成；当前全面验收与版本基线仍未建立

**本阶段要解决的问题.** 修复实际阻碍运行、重放和维护的问题，同时避免把工程支撑无限扩展成脱离科研目标的第二项目。该线跨越多个科研阶段，并非在R12之后才发生。

```mermaid
flowchart TB
  A["可复现的实际工程故障"]
  B["隔离修复与版本化承接"]
  C["定向安装 / 重放 / HTTP证据"]
  D["保留旧史与明确未验范围"]
  A --> B --> C --> D
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class A,B,C,D done;
```

阶段图 R13：R1环境修复、R2部分冻结重放完成；历史第二版普通wheel的72项安装态定向回归通过，313源文件mypy曾通过。当前源文件已增至371，这些旧成绩不能套成当前全库通过。文档已指出入口、多层继承和无Git基线等维护成本。

**怎样构建.** 检查环境元数据、CI、HTTP夹具、序列化顺序和来源身份；新建隔离环境，版本化承接冻结重放，保存失败历史与新凭据。迁移和完整平台按真实启动、接口、下载、停止验证，保留旧启动器，不重签失效历史来制造通过。

**成果的研究意义.** 成果是可恢复性和可解释的运行证据，而不是工程步骤越多越好。最有价值的收缩是保留来源与失败合同，停止为每个分析新建运行时层，并用唯一当前导航承接历史。

**尚不能据此宣称什么.** 旧全库2293用例有30失败和1错误，后续定向修复不等于已全面关闭。依赖范围/本机constraints不是跨平台锁；Git仍无提交。没有自动commit、push或清理冻结产物。

**交给下一阶段什么.** 按明确科研/交付风险维护，不自行增加无关质量门槛或长期整治支线。

**关键实现或说明.** [docs/engineering_environment_20261023.zh.md](../docs/engineering_environment_20261023.zh.md)

**证据入口.** [docs/engineering_audit_20261023.zh.md](../docs/engineering_audit_20261023.zh.md) · [docs/engineering_environment_20261023.zh.md](../docs/engineering_environment_20261023.zh.md) · [docs/workspace_migration.zh.md](../docs/workspace_migration.zh.md) · [docs/project_structure_manual_expanded_20261029.zh.md](../docs/project_structure_manual_expanded_20261029.zh.md)

这些入口指向实际实现/历史记录；本版未逐项重跑该阶段科学与测试。


<a id="r14"></a>
## R14 · 可用平台、单因素与联合工况收束

**当前状态：可用链与zero_onset联合例完成；匹配政策联合例待做

**本阶段要解决的问题.** 让负责人能在实验前实际看到模拟结果、配置有限节点，并用小而明确的对照回答ne/β如何共同影响谱形，而不继续堆积框架。

```mermaid
flowchart TB
  A["精确节点网页与12保存案例"]
  B["两政策单因素对照"]
  C["zero_onset联合CR条件"]
  D["近2倍亮度 / 极近谱形；下一政策"]
  A --> B --> C --> D
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class A,B,C,D done;
```

阶段图 R14：完整入口有历史三服务、13页面/资源、9拒绝、11下载和正常停止证据；典型案例两政策共12例。联合ne=2e16、β=(0.02,0.2)相对基线总信号比1.999587693，归一化谱形差0.00687450%；29线乘法参考相对差0.764229%。

**怎样构建.** 复用直接节点正演接入网页任务，W4按原命名空间修复令牌和响应覆盖；新增典型案例静态页。先分别翻倍ne、β4、β2并比较两政策，再在Te2.5/zero_onset下同时翻倍三者。联合结果用真实CR与单因素每线倍率乘积对照，并保持两者物理地位不同。

**成果的研究意义.** 项目已能操作、取数并解释一次明确的参数补偿：幅度近翻倍但形状极近，说明仅依赖归一化谱可能丢掉重要信息。当前任务主线应回到实际有限物理对照。

**尚不能据此宣称什么.** 这是单一Te和政策下的联合例，不是全局不可辨识性定理。浏览器完整结果展示、PowerShell交互停止和当前全平台存活仍有未验项；本图册不重新启动服务。v0.1.0旧外层来源失效，最终v0.1.1仅复用有效子结果。

**交给下一阶段什么.** 既定下一步是相同联合坐标补clipped_table，核对政策依赖。未执行，不扩大到新参数扫描，不自动改变质量门槛。

**关键实现或说明.** [workflows/build_m2_joint_condition.py](../workflows/build_m2_joint_condition.py)

**证据入口.** [docs/configured_startup.zh.md](../docs/configured_startup.zh.md) · [docs/example_gallery.zh.md](../docs/example_gallery.zh.md) · [docs/one_factor_controls.zh.md](../docs/one_factor_controls.zh.md) · [docs/onset_policy_controls.zh.md](../docs/onset_policy_controls.zh.md) · [docs/joint_condition.zh.md](../docs/joint_condition.zh.md)

这些入口指向实际实现/历史记录；本版未逐项重跑该阶段科学与测试。

![R14 保存成果](../reports/m2_joint_condition_20261028_v0.1.1/coupling.png)

阶段成果图 R14：联合结果与单因素乘法参考及已有双因素条件的比较。上面是线域相对误差，下面是布居变化，二者单位、基准和问题不同；乘法参考不替代CR，布居变化不是误差。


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


**项目负责人学习与核查版 · 2026-10-29 · Asia/Shanghai · 扩充版 2.0**  
[English](project_stage_atlas_20261029.en.md) · [本次核查数据](assets/project_structure_manual_20261029/artifact_checks.json) · [文件身份清单](assets/project_structure_manual_20261029/inventory.json)

本项目已经能够从指定的中性氩动力学模型生成有来源记录的光谱，并研究温度、电子密度和共振逃逸因子如何影响亮度与谱形。它目前是**条件明确的科研原型**：计算链与数据管理已有较完整实现，但不能据此称为完整放电模型、任意条件的温度诊断器或已获得实测精度认证的软件。

阅读时请始终区分四件事：**实现存在、计算或测试证据存在、物理适用性成立、人工批准完成**。例如，一个来源哈希全部正确的截面文件，仍可能具有不适用的能量约定；一个数值残差极小的 CR 解，仍可能缺少对目标放电重要的过程。


<a id="expanded"></a>
## 扩充版使用说明

本版在完整保留基础说明内容的前提下，增加手算、对象合同、真实支路算例和逐图阅读指导，可独立阅读。[基础版](project_structure_manual_20261029.zh.md)与其证据保留。正文原有“本次核查”指2026-10-29基础版核查；“扩充图/扩充核查”指本版新增内容，不将旧测试改写为新执行。

新增内容按章节插入：1.2–1.3问题与模块化；2.2.1速率核、2.5.1–2.5.2手算矩阵、2.7.1单位、2.8.1–2.8.2采样；3.2.1复用；4.1.1对象、4.3.1任务；5.3.1真实751线；6.1.1谱距、6.2.1图解、6.5–6.6归因；7.3.1操作；8.2.1验证；9.1–9.2管理；11.2分轮学习。

本版配有 **21幅Mermaid解释图与8幅保存科研图**；基础图仍用图1–10，新配图用E1–E19，避免把教学示意和实际结果混用。每张保存科研图注明工况与读图边界。新增解释图全部提供独立SVG，见文末[扩充核查与图索引](#expanded-evidence)。

扩充范围：读取保存数组并核对一条线的代数与供体流量，进行文档链接/公式/图示/数值检查；没有新增截面平均、CR求解、光谱传播、参数扫描或平台功能。相关文件见[学习算例数据](assets/project_structure_manual_expanded_20261029/learning_values.json)与[扩充交付核查](assets/project_structure_manual_expanded_20261029/delivery_checks.json)。

## 阅读导航

1. [项目目标与全局地图](#s1)
2. [物理模型及适用范围](#s2)
3. [数据来源、处理与可信度](#s3)
4. [软件目录与模块结构](#s4)
5. [跟踪一次真实计算](#s5)
6. [已有研究分析与结果解读](#s6)
7. [安装、运行与使用](#s7)
8. [测试、调试与科研验证](#s8)
9. [版本、结果与项目管理](#s9)
10. [当前进度、问题与后续路线](#s10)
11. [检查清单与学习路线](#s11)
12. [附录：符号、术语、证据与参考资料](#appendix)

建议第一次读第 1、2、5、6 章，建立“物理量怎样成为光谱”的认识；第二次读第 4、7、8、9 章，对照源码和文件操作；项目检查时重点读第 3、10、11 章。

### 核查范围与快照

- 本次读取全局工程协作指令、[中英文工程计划](../tasks/engineering_audit_20261023.md)、[英文计划](../tasks/engineering_audit_20261023.en.md)、[进度](progress.md)、[中文日志](execution_log.zh.md)、[英文日志](execution_log.en.md)、当前入口、代表性实现及测试。仓库内其他测试夹具中的 `AGENTS.md` 不作为本项目根指令。
- 包元数据为 `arspectwin 0.1.0`，Python 要求 `>=3.12,<3.14`。[pyproject.toml](../pyproject.toml)
- 本次 `git rev-parse --verify HEAD` 未得到提交；`git ls-files` 为 0。**没有可引用的 Git 提交号**，本说明使用日期及文件 SHA-256 清单定位工作区；不能用“工作区干净”描述它。
- 文件清点为 `src` 中 371 个 Python 文件、`workflows` 中 172 个、`tests` 中 309 个。这是文件数，不是测试用例数，也不是全部逐行审查数量。
- 深入核查范围为现行非整数温度正演链、相关谱距和参数分析、参数化平台接入、两个保存产物的来源及一个 CR 矩阵重建。M1、学习算法和实验接口以代表性模块及历史证据为界。
- 本次未新增截面平均、CR 求解、光谱传播或参数拟合，未启动完整平台，未运行全库测试、CI 或安装包验收。新检查与历史测试在第 8 章分别列出。

<a id="s1"></a>
## 1. 项目目标与全局地图

本章回答：项目究竟要解决什么问题，为什么不仅要画一条光谱。

OES（optical emission spectroscopy，光学发射光谱）直接测量的是经过仪器影响后的光信号。电子温度、电子密度和激发态布居是对光信号进行物理解释时涉及的量，不能直接把峰高当作温度。ArSpecTwin 把这一解释过程分成三个层次：

| 层次 | 核心问题 | 当前可观察产物 |
|---|---|---|
| 正演 | 给定模型和参数，预计观测到什么？ | 布居、谱线辐亮度、本征谱、像素期望计数 |
| 分析与反演 | 不同参数是否产生可区分的观测？ | 库检索排序、局部拟合、SSE 剖面、谱形差和机制账本 |
| 平台与证据 | 如何操作、复现并查明来源？ | 配置表单、任务记录、注册下载、清单、双语报告 |

```mermaid
flowchart TB
  D["原子与碰撞来源"] --> K["速率与 CR 布居"]
  K --> S["谱线与本征谱"] --> I["仪器与像素计数"]
  I --> A["参数比较与反演研究"] --> E["结果解释与证据"]
  U["用户配置和平台"] --> K
  E --> U
  X["后续独立观测评价"] -.-> A
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  classDef partial fill:#fff3df,stroke:#946928,color:#453315;
  classDef planned fill:#f2f2f2,stroke:#6b7280,color:#333;
  class D,K,S,I,U,E done;
  class A partial;
  class X planned;
```

图 1：实线表示当前数据或调用关系；虚线表示后续连接。蓝色为已有实现，黄色为已有部分研究证据但能力仍有限，灰色为计划内容。以下流程图沿用同一色义；颜色不代表科学批准。

**使用情景。**你希望知道“把电子密度提高一倍，光谱是否也简单提高一倍”。先固定 Te、两个 β 和仪器，比较单因素条件；再允许 β 同时变化，检查它们是否补偿密度的影响。平台负责操作和取数，CR 模型负责求布居，谱距负责量化差异。只有单因素、联合条件和仪器定义都清楚，这个问题才有可解释的答案。

### 1.1 M0、M1 与 M2 不应混为一套模型

| 路径 | 布居从哪里来 | 参数的含义 | 适合用途 |
|---|---|---|---|
| M0 | 直接给上能级柱密度 | 发光粒子沿视线积分 | 辐射公式、单位和面积基准 |
| M1 | 选定上能级集合内的有效 Boltzmann 分配 | 有效激发温度、总选定上能级柱密度 | 仪器/拟合/学习算法的可控基线 |
| M2 早期外部速率路径 | 外部速率表和约化拓扑 | E/N、ne、外部有效弛豫 | 外部数据导入与接口研究 |
| M2 当前 Maxwell 路径 | 指定 Te 的碰撞速率与约化 CR | Maxwell 能量尺度 Te、ne、两 β | 当前温度/密度/补偿与机制主线 |

M1 的 `excitation_temperature_eV` **不是** M2 的电子温度。M1 的上能级集合归一化也不是全部中性氩的配分函数。对应实现：[atomic_m1_line_radiance](../src/arspectwin/spectra/atomic.py)。

具体地，选定不同上能级的集合 S 后，M1 使用

$$p_u=\frac{g_u e^{-E_u/\Theta_{\rm exc}}}{\sum_{j\in S}g_j e^{-E_j/\Theta_{\rm exc}}},\qquad N_u=N_Sp_u.$$

Θexc 为以 eV 输入的有效激发能量尺度，NS 是选定集合的总柱密度（m⁻²）。同一上能级的不同支路共享 Nu；改变选线集合会改变 NS 的定义。M0 直接提供 Nu，省去这一步；M2 则由速率网络求 f，再用 nArL 转为柱密度。

### 1.2 把项目问题分为四类，再决定读哪一层

读代码前先写下自己想问的问题。若问题是“为什么 751 nm 变强”，应查看速率、供体与布居；若是“为何仪器上两个峰合在一起”，应查看线宽与像素；若是“两个参数为什么拟合一样好”，应查看目标函数和剖面；若是“这份结果能否复现”，则应查看请求与来源身份。四类问题不能只靠同一张拟合图回答。

```mermaid
flowchart TD
  Q["我要判断什么？"] --> P["物理：为何发光"]
  Q --> M["测量：如何观测"]
  Q --> I["推断：能否区分参数"]
  Q --> E["证据：结果从哪来"]
  P --> K["速率 / 布居 / 通量"]
  M --> D["响应 / 线宽 / 像素"]
  I --> S["SSE / 补偿 / 剖面"]
  E --> H["请求 / 哈希 / 日志"]
```

扩展图 E1：按问题选择代码层。箭头是阅读关系，不表示各层能够互相证明正确。

**检查练习。**拿到一张光谱后，先回答五个问题：纵轴是辐亮度还是计数？是否扣暗？是否归一化或拟合过亮度？哪些参数被固定？它来自哪个请求？如果这些信息未知，先查记录，再解释峰强。

### 1.3 “模块化”在本项目中应该带来什么

模块化的可观察价值是替换某一层时能够说清影响范围。例如改仪器响应应保留同一份布居和整线辐亮度；改变 ne 则应重新计算布居，不能只把全部像素乘一个数。当前源码虽有许多模块，仍存在通用来源工具借居具体功能目录、平台继承层较深等耦合。检查模块化程度应看数据合同和依赖是否明确，而不只看文件是否拆得足够细。

本说明把一个模块的接口写成“对象—约束—输出—失败行为”。这比只给函数名更有用：函数名可能承袭历史，而调用方传入的单位、模型与来源才决定它这次实际在算什么。

<a id="s2"></a>
## 2. 物理模型及其适用范围

本章回答：每一步采用什么方程，代码中的数字分别是什么物理量。

### 2.1 能级、标识与过程清单

当前代表性 Maxwell 网络有 1 个基态、4 个 4s 态、10 个 4p 态，共 15 态。`1s2`、`1s4` 等为氩光谱的 Paschen 标记，不能按字面解释为主量子数为 1 的电子轨道。程序内部使用稳定 `level_id`，展示名称通过映射关联，避免只凭波长或近似能量连接不同数据表。

```mermaid
flowchart TB
  G["基态：1态"] --> GS["基态与4s：4对正逆碰撞"] --> S["4s：4态"]
  G --> GP["基态与4p：10对正逆碰撞"] --> P["4p：10态"]
  S --> C["逐级碰撞：34对正逆"] --> P
  P --> R["光学辐射：29条支路"] --> S
  S --> B["共振返回：2个 beta A 过程"] --> G
  S --- M["4s内部：6对混合"]
```

图 2：网络示意，不按能量比例绘制。注明“激发/退激发”的箭头表示成对过程；图没有逐条画出 139 条边。4s 中包含两个亚稳态和两个共振态；两 β 只作用于共振态返回基态的指定辐射率。

从代表算例 `processes.csv` 本次计数得到：

| 过程 | 有向过程数 | 构造方式 |
|---|---:|---|
| 基态 ↔ 4s | 8 | 4 个上行平均率及详细平衡逆率 |
| 基态 ↔ 4p | 20 | 10 个上行平均率及详细平衡逆率 |
| 4p → 4s 光学辐射 | 29 | 原子 A 值 |
| 共振 4s → 基态 | 2 | 外部指定 β × A |
| 4s ↔ 4p 逐级碰撞 | 68 | 34 对正逆率 |
| 4s 内混合 | 12 | 6 对正逆率 |
| **合计** | **139** | 108 个电子碰撞过程和 31 个辐射相关过程 |

4×10=40 是可能的 4s–4p 配对数，当前使用 34 个上行通道，不是完整 40 对。29 条光学线与 34 对碰撞通道也不是一一对应的计数。核对入口：[assemble_temperature_node](../src/arspectwin/kinetics/temperature_node.py)、[本次计数](assets/project_structure_manual_20261029/artifact_checks.json)。

### 2.2 从电子能量分布到速率系数

令电子能量 E 和温度能量尺度 Te 均以 eV 表示。当前 Maxwell 能量概率密度为

$$
P(E;T_e)=\frac{2}{\sqrt{\pi}}\frac{\sqrt E}{T_e^{3/2}}e^{-E/T_e},\qquad
\int_0^\infty P(E;T_e)\,dE=1.
$$

P 的单位为 eV⁻¹；Te 不是 K，也不是由 E/N 自动换算的量。若改用 K，指数和能量尺度必须含 Boltzmann 常数。平均电子能量在这个指定分布下为 3Te/2，不能把表中的“平均能量”直接当作 Te。

给定激发截面 σ(E)，平均速率系数为

$$
k_{ij}(T_e)=\int_{E_{\rm th}}^\infty \sigma_{ij}(E)
\sqrt{\frac{2eE}{m_e}}P(E;T_e)\,dE.
$$

e 是每 eV 对应的焦耳换算因子，mₑ 为电子质量。量纲为 m²×m/s×eV⁻¹×eV=m³/s。实际代码只积分有数据覆盖的能量区间，不能把公式上限 ∞ 当成已知无限能量截面。

- 基态路径：[maxwellian_reference / average_excitation_rate](../src/arspectwin/kinetics/electron_average.py)。分布不因有限上限而偷偷重新归一化；截面与分布按插值区间积分，采用变量替换及四点 Gauss–Legendre 求积。
- 激发态路径：[average_ngfsrdw_maxwellian](../src/arspectwin/kinetics/ngfsrdw_stepwise.py)。对分段线性截面逐段积分，先缩放截面，防止极小 m² 数值被绝对积分容差吞没。
- 缺少阈值至首样本区间时拒绝全速率计算；高能未覆盖概率检查不是“漏失速率误差已小于相同数值”的证明。
- [BOLSIG+ 官方说明](https://www.bolsig.laplace.univ-tlse.fr/)描述的是通过电子 Boltzmann 方程由碰撞数据得到 EEDF 和速率的另一条路线。本项目当前配置式节点直接选用指定 Maxwell Te 的速率，没有在提交时调用该外部求解器。

### 2.2.1 为什么平均的是 σv，而不是只平均截面

截面 σ 表示碰撞作用面积；电子速度 v 决定单位时间扫过多少体积。两者乘积才有体积/时间的量纲，再乘电子密度才得到单个靶粒子的跃迁频率。把同一张截面表的平均值直接当作 k，会少掉速度和分布权重。

将 Maxwell 分布代入速率积分后，可把核写为

$$k(T_e)=\frac{2}{\sqrt{\pi}}\sqrt{\frac{2e}{m_e}}T_e^{-3/2}\int_{E_{\rm th}}^\infty \sigma(E)E e^{-E/T_e}\,dE.$$

这个式子来自 σ×√E×√E，而不是另一个经验拟合。它也说明：近阈值某一小段的影响取决于 σ(E) 与 E exp(−E/Te) 的共同权重，不能只比较截面峰值。

```mermaid
flowchart TB
  A["能量表 E 与截面 sigma"] --> B["状态 / 单位 / 阈值检查"]
  B --> C["明确 onset 政策"] --> D["分段积分 sigma v P"]
  D --> F["保存 k 与积分诊断"]
  B --> G["缺阈值区间：拒绝总率"]
  F --> H["详细平衡逆率"] --> J["ne k 进入矩阵"]
```

扩展图 E2：截面至一阶过程率。图中的拒绝分支与当前实现一致；不能用插值或零填充绕过它。

**截面插值与温度插值是两件事。**数值积分会在同一条 σ(E) 表内进行有界插值；当前非整数节点入口仍要求精确保存的 Te 系数，不会因为截面插值存在就允许 2.6 eV 自动生成。需要新 Te 时，应沿受控速率准备流程生成新节点并保存来源。

**积分误差也有不同层次。**求积误差描述给定插值函数被积分得多准确；采样/插值误差描述表格能否代表真实截面；数据误差描述原计算或测量的不确定性；模型误差还包括假定 Maxwell 分布是否合适。前一项很小，不会自动消除后三项。

### 2.3 阈值政策为何能改变光谱

`zero_onset`：去掉阈值及以下样本，在阈值插入 σ=0，再连接以上样本。  
`clipped_table`：保留原表在阈值处的插值值，对阈值及以上部分积分。

两者都不允许填补一个本来缺失的阈值区间，也不自动校正不同数据库之间的能量零点。低 Te 下，Maxwell 权重对低能段较敏感，因此近阈值表示差异会传到 k、布居和谱形。政策对照是在考察一项建模选择，不是把两条结果包成可信区间。

**一个审查问题：**若只有高能截面，是否可以补零后算出总速率？当前主链的回答是否定的；可以单独报告有覆盖区间的贡献，但总速率应保持未知，除非补全方案获得物理依据。

### 2.4 详细平衡、电子密度与一阶率

在指定 Maxwell 分布和匹配能级统计权重下，逆向系数采用

$$
k_{ji}=k_{ij}\frac{g_i}{g_j}\exp\left(\frac{E_j-E_i}{T_e}\right).
$$

g 是统计权重；这是由假设推得的成对逆率，不是独立测量。代码使用对数形式减少溢出风险，并拒绝非正或非有限结果。[maxwellian_deexcitation_coefficient](../src/arspectwin/kinetics/maxwellian_network.py)

CR 矩阵使用的是一阶率：

$$r_{ij}=n_e k_{ij}\quad[\mathrm{s}^{-1}].$$

例如 k=10⁻¹⁴ m³/s、ne=10¹⁶ m⁻³ 时，r=100 s⁻¹。这个例子用于量纲说明，不是本项目某条实际过程的数据。供体通量为 rᵢⱼ fᵢ（归一化体系）或 rᵢⱼ nᵢ（密度体系）；不能在已乘 ne 的 r 上再乘一次 ne。

### 2.5 CR 矩阵怎样求稳态

碰撞—辐射模型（collisional-radiative model, CR）把各状态之间的输入、输出相加。代码约定布居是列向量：

$$\frac{d\boldsymbol n}{dt}=M\boldsymbol n+\boldsymbol s.$$

对 i→j，Mⱼᵢ 加 r，Mᵢᵢ 减 r；闭合中性网络列和应为零。当前代表性研究用零外部源并求归一化分数：

$$M\boldsymbol f=0,\qquad\sum_i f_i=1,\qquad f_i\ge0.$$

核心实现的两行是：

```python
matrix[source_index, source_index] -= process.rate_s
matrix[target_index, source_index] += process.rate_s
```

[assemble_rate_matrix / solve_population](../src/arspectwin/kinetics/system.py)检查状态、过程 ID、非负有限速率和秩。加一个归一化约束要求原矩阵秩为 N−1；通过 QR 选出依赖方程后替换，做行尺度平衡，再用线性求解器求解。显著负布居拒绝，容差内的微小负值裁到零；它不是无条件修补任意坏解。

一个容易误读的命名：`PopulationSolution.population_m3` 是通用求解器字段，但本链传入 `PopulationConstraint(1.0)`，因此返回数值在本链中被解释为**无量纲分数**。真正 nᵢ=nAr fᵢ 在谱线缩放阶段得到。阅读函数时必须同时看调用方，而不能仅凭字段后缀判断单位。

### 2.5.1 从两能级手算理解 15 态矩阵

下面是纯教学模型，**不是把真实氩约化为两个态后的新科研结果**。设状态 0→1 的总一阶率为 a，1→0 为 b，均大于零，则

$$M=\begin{pmatrix}-a&b\\a&-b\end{pmatrix},\qquad -af_0+bf_1=0,\qquad f_0+f_1=1.$$

所以

$$f_0=\frac{b}{a+b},\qquad f_1=\frac{a}{a+b}.$$

取 a=2 s⁻¹、b=3 s⁻¹，得到 f₀=0.6、f₁=0.4。检查第一行：−2×0.6+3×0.4=0；两列各自求和也为零。这解释了“流入=流出”和“归一化”是两个不同约束。

```mermaid
flowchart LR
  A["状态 0：f0"] -->|"a = 2 每秒"| B["状态 1：f1"]
  B -->|"b = 3 每秒"| A
  A --- C["第 0 列：负 a / 正 a"]
  B --- D["第 1 列：正 b / 负 b"]
```

扩展图 E3：每条过程改变“供体所在列”，不是把率随意填在矩阵的某个对称位置。a、b 来自教学设定，不是实际截面平均。

真实 15 态系统只是把相同规则应用到更多边：同一 i→j 可以有多种过程，矩阵元素累加它们；过程表仍应分开，才能解释谁贡献了流量。多个来源态共同供给一个上能级时，仅看一个矩阵元素或一条辐射线不能还原全部机制。

### 2.5.2 为什么残差小仍不能说明参数唯一

两态例中，同时把 a、b 乘相同正数，f₀、f₁不变：稳态只约束它们的比值。由此可以理解“方程已解好”和“反演参数唯一”是两个问题。它不是现行 139 过程模型存在相同精确对称性的证明；真实模型还有固定 A 值和不同碰撞支路，需要通过实际对照与剖面判断。

理论上，改变总速率还会改变趋于稳态的时间尺度；当前主入口求稳态，不输出时间演化。不能把求解耗时或矩阵条件数解释为等离子体物理弛豫时间。

### 2.6 两个 β 代表什么

β₁ₛ₄、β₁ₛ₂ 是外部指定的无量纲逃逸因子，代码以 βA 改写对应共振返回过程。[add_resonance_losses](../src/arspectwin/kinetics/resonance_4s.py)

β 降低会减慢这一条返回通道，并可能通过布居耦合影响其他谱线。β 不在这里由压力、容器尺寸或光学深度自动计算；代码也没有求解吸收—发射的空间辐射输运。两 β 的可调性因此是一项条件建模自由度，不代表它们都能从光谱独立恢复。β=0 在直接节点接口允许，是单独的数学边界；采用 log₁₀β 的优化路径不能取零。

### 2.7 从布居到谱线与本征谱

对光学薄、均匀、各向同性的观察支路，当前实现为

$$
I_{ul}=\frac{n_{\rm Ar}L f_u A_{ul}\Delta E_{ul}}{4\pi},\qquad
\Delta E_{ul}=(E_u-E_l)e.
$$

I 是整线辐亮度，单位 W m⁻² sr⁻¹；nAr 为模型中性氩密度，L 为视线长度。NIST 给出的光学薄均匀源关系为这一映射提供依据，但不证明本项目所选放电满足其条件。[NIST 发射强度](https://physics.nist.gov/Pubs/AtSpec/node17.html)

当前 [M2 谱线适配器](../src/arspectwin/simulate/m2_population_spectrum.py)用能级差计算光子能量，线中心坐标则保留原子快照的空气或真空约定。空气波长不能未经折射率处理直接当真空波长代入 hc/λ；该适配器要求原子与仪器介质一致，**不自动转换不匹配的数据**。早期 M1 经 `line_radiance` 使用波长计算光子能量，若以后做跨路径高精度对照，应单独核对这一实现差异，不能默认两者完全同构。

本征谱是归一化线形的叠加：

$$I_\lambda(\lambda)=\sum_{ul}I_{ul}V(\lambda-\lambda_{ul};\sigma,\gamma).$$

σ 为高斯标准差，γ 为洛伦兹半高半宽；V 的积分为 1，单位 m⁻¹，因此 Iλ 的单位多出 m⁻¹。Voigt 是高斯与洛伦兹线形卷积，定义见 [SciPy 官方文档](https://docs.scipy.org/doc/scipy/reference/generated/scipy.special.voigt_profile.html)。本项目的本征线宽为显式输入，当前代表例 σ=0.02 nm、γ=0；没有据此自动计算气体温度或 Stark 电子密度。[NIST 线宽背景](https://physics.nist.gov/Pubs/AtSpec/node20.html)

[checked 适配器](../src/arspectwin/simulate/m2_population_spectrum_checked.py)逐条检查有限网格上的面积，连零布居分支也检查，避免正负误差在总谱内抵消。面积检查通过不等于整条线形的误差均已受控。

### 2.7.1 把单位沿计算链逐步追踪

```mermaid
flowchart TB
  F["f_u：无量纲"] --> N["乘 nAr：每立方米"]
  N --> C["乘 L：每平方米"]
  C --> R["乘 A 与光子能量 / 4pi"]
  R --> I["整线辐亮度"] --> S["乘归一化线形：每米谱密度"]
  S --> P["响应 / 展宽 / 像素积分"] --> K["曝光和换算：计数"]
```

扩展图 E4：最容易漏掉的两步是体密度到柱密度，以及每米谱密度到像素积分。nAr 与 L 各乘一次；像素边界积分已经包含波长宽度，之后不能再重复乘像素宽。

对均匀源，Nu=nAr L fu，单位 m⁻²；Nu A ΔE 是每平方米发出的功率，除以 4π 得单位立体角辐亮度。光谱线形 V 的单位是 m⁻¹，把线面积展开成谱密度，积分后才返回原面积。

若将同一条谱从“每米”改画为“每纳米”，纵轴应乘 10⁻⁹，同时横轴数值乘 10⁹，面积不变。只把横轴标签 m 改成 nm 而不换数据，会造成十亿倍的误读。当前内部数组的波长为 m，展示函数常乘 10⁹转 nm；应连同谱密度的单位一起核对。

**面积与峰高的区别。**相同整线辐亮度在更宽线形中会摊到更多波长位置，峰值下降但总面积不变。真实代码还存在有限源窗、仪器核支持范围和探测器窗口，跨边界的能量会丢失；不能要求截断后的探测器总和与全源谱面积总是相同。

### 2.8 仪器如何把谱密度变成计数

```mermaid
flowchart TB
  A["整线辐亮度"] --> B["归一化本征线形"] --> C["乘响应 R"]
  C --> D["仪器线扩散 K"] --> E["像素边界积分"]
  E --> F["曝光与换算加暗信号"] --> G["线性期望计数"]
  G --> H["可选随机采样与电子学"]
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class A,B,C,D,E,F,G,H done;
```

图 3：仪器顺序与 [simulate_general_spectrometer](../src/arspectwin/instrument/general.py)一致。当前研究保存 G；H 的实现存在，但不能因此声称每个保存例都抽取了随机噪声。

$$
\mu_p=tC\int_{\lambda_{p,-}}^{\lambda_{p,+}}
\int K(\lambda\mid\lambda')R(\lambda')I_\lambda(\lambda')\,d\lambda' d\lambda+tD.
$$

R 为相对响应，K 为按输入波长变化的伪 Voigt 仪器线扩散函数（ILSF），C 为有效计数换算系数，t 为曝光，D 为暗计数率。代码先乘响应再展宽；像素通过边界积分，不是只取中心点的谱密度。详见 [general.py](../src/arspectwin/instrument/general.py) 中的 `variable_pseudo_voigt_ilsf` 和 [lines.py](../src/arspectwin/spectra/lines.py) 中的 `integrate_pixels`。

通用层支持 Poisson 计数噪声、Gaussian 读出噪声、宇宙线事件、满阱饱和、非线性、ADC 量化和坏像素。无 `rng` 时不抽随机噪声，但 `counts` 仍可经过确定性电子学；`expected_linear_counts` 则是这些电子学变换前的线性期望。当前配置式结果保存后者，不能把它称为 ADC 输出。

### 2.8.1 三种宽度和两种网格

```mermaid
flowchart TD
  A["原子发射线中心与面积"] --> B["本征宽度：sigma / gamma"]
  B --> C["细源网格：0.002 nm"]
  C --> D["仪器宽度：FWHM 0.1 nm"]
  D --> E["像素边界：约 0.05493 nm"]
  E --> F["8192 个像素积分值"]
```

扩展图 E5：源步长用于数值表示，仪器 FWHM 描述线扩散，像素宽决定采样。这三项相互影响，但不是一个量。

对 Gaussian，FWHM=2√(2ln2)σ。本例本征 σ=0.02 nm，对应 FWHM≈0.0470964 nm。在无限连续网格、两者均为 Gaussian 且忽略像素积分的理想条件下，卷积后的 FWHM≈√(0.0470964²+0.1²)=0.1105354 nm。实际像素宽为 450/8192≈0.05493164 nm。

这些数值是由现有配置得到的教学算术，不是对保存离散峰重新拟合的结果，更不能据“两像素左右”就认证仪器的有效分辨本领。判断采样质量应看源网格、像素相位、积分以及已有网格检查，不只套一个像素数口诀。

![基线源谱、探测器、支路与布居](../reports/m2_te2p5_forward_20261025_v0.1.1/te2p5.png)

扩展图 E6：保存的 Te=2.5 eV 基线，ne=10¹⁶ m⁻³、β=(0.01,0.1)，两阈值政策。依次读左上源谱密度、右上像素期望、左下各支路面积占比、右下布居分数。左上单位为每 nm，内部源数组则为每 m；右下纵轴为对数，折线仅连接保存的状态顺序，不是能量轴。它与第 5 章联合条件的 ne/β不同，不能把峰值差全归因于绘图方式。

### 2.8.2 期望、一次含噪样本和重复观测

期望谱 μ 表示同条件大量重复测量的平均趋势；一次噪声抽样是其中一个随机实现。Poisson 模型的方差随均值变化，读出噪声还会叠加另一项；因此弱线的相对波动往往更大。代码有抽样组件，当前配置节点却没有传 rng，所保存的期望谱不会每次随机变化。

若以后比较不同曝光，理想未饱和的光信号随 t 缩放，但读出噪声、量化、饱和、掩码和有效像素选择不一定同样缩放。因此“长短曝光联合”和“把短曝光乘倍数”也不能直接视为同一测量问题。已有双/单曝光研究应按其各自合同读取。

### 2.9 明确未闭合的物理

当前代表链没有自洽求解电场/EEDF、离子电荷平衡、完整电离复合、空间输运、壁损、全部重粒子猝灭、分子带或连续辐射。通用数值结构可表达源和损失，不等于这些物理机制已经接入当前 139 过程。观察线按薄光学条件合成，两共振返回率用 β 表示，不能据此宣称完成全谱自吸收模型。

<a id="s3"></a>
## 3. 数据来源、处理与可信度

本章回答：输入数字来自哪里，哪些检查能支持使用，哪些还需科学判断。

```mermaid
flowchart TB
  R["原始文件和使用记录"] --> M["状态映射 / 单位 / 阈值"]
  M --> K["已保存平均速率"] --> C["条件 CR 与光谱"]
  C --> P["分析与展示"]
  M --> Q["隔离候选及缺项"]
  Q -.-> H["独立物理审查"]
  H -.-> K
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  classDef partial fill:#fff3df,stroke:#946928,color:#453315;
  class R,M,K,C,P done;
  class Q,H partial;
```

图 4：候选数据不能绕过映射与审查直接进入默认链。当前条件研究的 `unreviewed` 标签需要保留，机器核验不会把它改成 approved。

| 数据项 | 来源与本地定位 | 单位与处理 | 使用位置 / 状态 / 限制 |
|---|---|---|---|
| 能级、光学跃迁、A | NIST 原始导出；[29 线候选快照](../reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml) | eV、nm、s⁻¹；稳定 ID、上下能级绑定 | 原子加载与谱线生成；候选快照不等于正式科学批准 |
| 共振返回 A | 本地 NIST 原始导出，经 `extract_resonance_snapshot` 选取 | s⁻¹，关联两个共振态 | `resonance_4s.py`；β 另行指定 |
| 基态激发截面与平均率 | [电子参考产物目录](../reports/m2_electron_reference_20261021_v0.1.0/)的来源记录 | 截面 m²、能量 eV、k 为 m³/s | 14 个上行通道；精确 Te 复用，不在配置运行时重平均 |
| 逐级与混合率 | NGFSRDW/LXCat 来源映射，经 [速率记录选择](../src/arspectwin/kinetics/temperature_rate_bundle.py) | 34+6 个上行记录，每政策对应逆向率 | 来源和政策必须匹配；不是全 40 个逐级通道 |
| Te=2.5 速率 | [rates.json](../reports/m2_te2p5_forward_20261025_v0.1.1/rates.json) | 94 条成对记录，14 共享基态 + 两政策各 40 | 精确节点保存，不是插值生成的新 Te |
| Te=2.25/2.75 速率 | [rates.json](../reports/m2_local_temperature_nodes_20261026_v0.1.1/rates.json) | 188 条记录 | 与中心产物分开登记；状态 ID 从已验证中心记录取 |
| 仪器、nAr、L | [代表请求快照](../reports/m2_joint_condition_20261028_v0.1.1/joint/request.snapshot.json) | SI 与显式 nm 配置 | `simulation_assumption_only=true`，不是装置标定 |
| BSR 62339 候选 | [取得记录](m2_bsr_acquisition.zh.md)、[能量核对](m2_bsr_energy_alignment.zh.md) | 原始表能量/截面，本地隔离 | 与本地能隙存在差异，未进入当前 139 过程 |
| 观测与标定接口 | [ExperimentalObservation](../src/arspectwin/experiment/observation.py) | 原计数、暗计数、波长、ILSF、响应及掩码 | 数据合同已实现，本次不评价具体实验数据 |

### 3.1 数据层不能混用

`data/raw` 保存原始来源，`configs` 保存明确假设，`reports` 保存版本化计算与核验，`docs` 解释结果。原始截面不是速率表；速率表不是 CR 布居；谱线辐亮度不是像素计数。每次转换均应保留前一层的身份和所用选择。

**未知 ≠ 0。**未知 A 值或完整 k 不得被空值转零掩盖；“文献称很弱”不等于精确零。`zero_onset` 中阈值端点的零是一项明示政策，不是允许把缺失整段截面填零的通行规则。

### 3.2 复用已完成计算的条件

复用要同时核对：完成状态、错误字段、清单内容摘要、输出文件集合及字节摘要、来源绑定、请求坐标、能级/谱线顺序、仪器合同和阈值政策。相同目录名或相同 Te 都不足以证明是同一条件。

[SavedTemperatureNodes](../src/arspectwin/platform/m2_saved_nodes.py)登记中心与邻节点；[verified_result](../src/arspectwin/platform/m2_configured_jobs.py)检查配置式结果；[checked_parent](../workflows/build_m2_te2p5_holdout.py)检查父产物及来源。来源 SHA-256 只能证明所引用字节一致，不能证明截面准确、模型完整或使用权充分。

### 3.2.1 精确坐标命中与“看起来很像”的区别

```mermaid
flowchart TD
  A["拟复用一个结果"] --> B{"Te / ne / beta / 政策一致？"}
  B -->|"否"| C["不能称为同一工况"]
  B -->|"是"| D{"仪器 / 状态顺序一致？"}
  D -->|"否"| E["先区分合同或重做映射"]
  D -->|"是"| F{"清单 / 输出 / 来源有效？"}
  F -->|"否"| G["保留异常并调查漂移"]
  F -->|"是"| H["可显式登记复用"]
```

扩展图 E7：复用判定。像素数同为 8192 仍可能有不同波长边界；同为 `zero_onset` 仍可能引用不同截面版本。形状接近不构成身份相同。

**两种摘要。**磁盘文件 SHA-256 对原始字节计算，换行或序列化顺序也可能改变它；manifest 的内容身份通常对规范化内容计算，并排除身份字段本身。两者算法输入不同，不能拿一个字符串去对比另一个概念。具体规范要读 `digest`，不能凭“都是 SHA”推断。

**来源绑定不是备份。**记录一个外部文件路径与摘要，并没有把原始文件复制进产物。迁移后该路径不存在，仍会影响重放；这与磁盘损坏、许可证限制和归档策略有关。旧路径失效应使用既有迁移方案承接，而不是放宽来源校验。

### 3.3 科研许可与人工审批

[ADR-0007](decisions/ADR-0007-physical-input-human-review-boundary.md)把机器检查与人工物理批准分离。当前条件研究产物中 `human_review_granted=false`、`default_promoted=false` 与“能生成光谱”不矛盾。早期 ADR 中关于缺失逐级来源的描述属于当时正式准入路径；后来引入 34 通道的条件研究不能反推早期门槛已自动通过。

用户曾同意仅科研用途接受 LXCat 下载条款；这不构成能量平移或默认物理数据批准。本次条款页面抓取超时，未重新确认其当前内容。按本地记录继续不再分发贡献者原始数组，引用数据集及原作者；详见[已有取得说明](m2_bsr_acquisition.zh.md)和[条款入口](https://us.lxcat.net/instructions/how_reference.php)。

<a id="s4"></a>
## 4. 软件目录与模块结构

本章回答：从哪里开始读代码，哪些文件是通用能力，哪些是一次研究的编排。

```text
项目根目录/
├─ pyproject.toml                 包、依赖与检查配置
├─ Start-ArSpecTwin-Configured.ps1 当前参数化平台入口
├─ src/arspectwin/
│  ├─ schemas.py / atomic/        数据合同与原子快照
│  ├─ kinetics/                  速率、网络与布居求解
│  ├─ spectra/ / instrument/      辐射线形与探测器
│  ├─ simulate/                  正演合同、组合与保存
│  ├─ infer/ / identifiability/   拟合、谱距与诊断
│  ├─ learn/ / datasets/          学习基线和数据划分
│  ├─ experiment/ / review/       观测与人工审查
│  ├─ gates/                     既有就绪性检查
│  └─ platform/                  本机服务、页面和任务
├─ workflows/                    可复现研究与服务编排入口
├─ configs/                      模型、仪器、研究条件
├─ tests/                        软件与来源集成测试
├─ data/raw/                     受约束的本地原始数据
├─ reports/ / outputs/           历史产物、结果和证据
├─ migrations/                   迁移记录和归档
├─ tasks/                        原研究计划与后续工程记录
└─ docs/                         使用、物理、决策与日志
```

```mermaid
flowchart TD
  U["入口 / 工作流"] --> V["配置与来源准入"]
  V --> K["kinetics"] --> S["simulate + spectra"] --> I["instrument"]
  I --> R["结果文件"] --> A["infer + identifiability"]
  R --> P["platform 读取与下载"]
  P --> J["任务队列"] --> U
  D["atomic + schemas"] --> K
  D --> S
  R --> L["datasets + learn"]
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  class U,V,K,S,I,R,A,P,J,D,L done;
```

图 5：概念依赖图，箭头表示调用或数据交付，不是声称所有目录都严格单向依赖。例如保存节点读取器位于 platform，却被当前正演工作流用作科学产物准入；此位置耦合值得认识，但本次不移动它。

### 4.1 关键模块的输入—处理—输出

| 模块 / 关键标识 | 输入 → 处理 → 输出 | 上下游及限制 |
|---|---|---|
| [schemas.py](../src/arspectwin/schemas.py) / `StrictModel` | 字典 → Pydantic 字段/额外项校验 → 类型化对象 | 原子、配置与记录共同合同；类型正确不是物理正确 |
| [atomic/io.py](../src/arspectwin/atomic/io.py) / `load_atomic_snapshot` | YAML → 快照与来源加载 → 原子对象 | 给动力学和谱线层使用 |
| [temperature_rate_bundle.py](../src/arspectwin/kinetics/temperature_rate_bundle.py) / `select_rate_records` | 记录、精确 Te、政策 → 检查选择 → 14/34/6 组率 | 没有任意 Te 插值承诺 |
| [temperature_node.py](../src/arspectwin/kinetics/temperature_node.py) / `assemble_temperature_node` | 原子、率、ne、β → 组合网络 → 139 过程与矩阵 | 此层不重新平均、不求布居 |
| [system.py](../src/arspectwin/kinetics/system.py) / `solve_population` | 矩阵、源、约束 → 稳态线性求解 → 布居与诊断 | 通用求解器；本例由调用方解释为分数 |
| [m2_population_spectrum_checked.py](../src/arspectwin/simulate/m2_population_spectrum_checked.py) | 布居与谱配置 → 各支路面积检查、调用原适配器 → 谱与观测 | 承接冻结版本，不改旧源码 |
| [general.py](../src/arspectwin/instrument/general.py) / `simulate_general_spectrometer` | 源谱与仪器 → 响应/ILSF/像素/电子学 → 观测对象 | 通用仪器结构；实例参数是条件假设 |
| [noninteger_node.py](../src/arspectwin/simulate/noninteger_node.py) | 六字段请求 → 参数域与精确温度检查 → 配置式网络 | 仅 2.25/2.5/2.75 eV |
| [run_m2_noninteger_node.py](../workflows/run_m2_noninteger_node.py) / `run` | 配置文件、新目录 → 准入/一次求解/正演/保存 → 10 文件加清单 | 面向项目工作区，不是独立可分发求解 API |
| [deterministic_spectrum_distance.py](../src/arspectwin/identifiability/deterministic_spectrum_distance.py) | 两条保存谱 → 扣暗、可选亮度投影 → SSE 与相对距 | 不拟合物理参数，不插值 |
| [m2_continuous_refinement.py](../src/arspectwin/infer/m2_continuous_refinement.py) | 固定 Te、观测与起点 → 有界局部优化 → 最佳访问点、状态 | 保留优化失败；无全局保证 |
| [m2_configured_jobs.py](../src/arspectwin/platform/m2_configured_jobs.py) | 网页请求 → 单工作线程、子进程、来源检查 → 状态和注册下载 | 不自动重试；重启不自动导入旧任务列表 |
| [m2_configured_integration.py](../src/arspectwin/platform/m2_configured_integration.py) | 原始路由 → 明确校验/响应归属 → 完整平台处理器 | 修复层，必须保留原命名空间 |

### 4.1.1 三个接口对象怎样接起来

```mermaid
flowchart TB
  A["NonintegerNodeConfig：请求坐标"] --> B["TemperatureRateSelection：精确率集"]
  B --> C["RateSystem：M / source / state_ids"]
  C --> D["PopulationSolution：数值解与诊断"]
  D --> F["PopulationSpectrumResult：源谱 / 线强 / 观测"]
  E["PopulationSpectrumRequest：发射与仪器假设"] --> F
```

扩展图 E8：主要 Python 对象的合同关系。`PopulationSpectrumRequest` 并不由布居“算出”，而是与布居共同输入谱适配器；箭头表示经过该适配器的调用/数据关系，E 节点是外部假设汇入点。

| 对象 | 主要成员 | 读代码时的检查点 |
|---|---|---|
| `NonintegerNodeConfig` | Te、ne、两 β、onset、schema | 这些是用户可改坐标；不含任意仪器配置 |
| `TemperatureRateSelection` | 精确 Te、政策、ground/stepwise/mixing | 14/34/6 数量与状态映射同时满足 |
| `RateSystem` | state_ids、matrix_s、source_m3_s | 索引顺序与数组形状一致，不能只比矩阵尺寸 |
| `PopulationSolution` | population_m3、residual、rank、condition_number | 本调用值为分数；诊断字段不是物理置信度 |
| `PopulationSpectrumRequest` | nAr、L、源窗/步长、宽度、仪器 | 假设从父记录继承；不是由 ne 唯一决定 |
| `PopulationSpectrumResult` | 线强、光子能量、源谱、observation、diagnostics | 区分源域/像素域与期望/电子学输出 |

**Python 的三个阅读抓手。**Pydantic 模型处理外部字典的合同；dataclass 主要组织内部结果；NumPy 数组承载数值运算。`frozen=True` 限制属性重新赋值，不必然阻止属性中的数组被原地修改；数组 shape 正确也不保证状态 ID 顺序正确。这些是审查数据流时需要额外核对的语义。

代码中的 `Path` 是路径对象，不是文件内容；`read_json` 才读内容；`pin` 记录身份；`model_validate` 检查合同；`solve_population` 才求布居。把这几个动作区分开，可以迅速看懂工作流的大部分控制逻辑。

### 4.2 通用代码与研究编排的分界

`solve_population`、线形与仪器运算是可复用核心；`build_m2_joint_condition.py` 是固定研究问题的编排器，登记父产物、运行或复用一个条件，再形成对照。`reports/.../verify.py` 通常是当时一次核验的脚本，不宜无检查直接重跑：某些脚本会写回自己的证据文件。

当前工作流从 `learn.m1_frozen_predictor` 导入 `digest`、`pin`、`merge_sources`，从 `platform.m1_native_jobs` 导入 JSON 保存工具。这能避免复制，但使通用来源工具借居于具体 M1 功能文件；后续若真需整理，应按职责迁移到明确的新版本，并保留旧快照，而不是继续增加包装层。

### 4.3 平台结构与历史入口

当前推荐 [Start-ArSpecTwin-Configured.ps1](../Start-ArSpecTwin-Configured.ps1) → [serve_m2_configured_integrated](../workflows/serve_m2_configured_integrated.py) → `IntegratedConfiguredRuntime`。它保留 Hub、模拟、预测三个本机服务，叠加保存节点、比较、残差、机制、混合与配置任务页面。

运行时继承跨越 `M2PlatformRuntime → Compatible → Parallel → Comparison → Inversion → Retrieval → History → Mechanism → Mixing → Node → NodeComparison → PixelResidual → Configured → IntegratedConfigured`。这是从源码 AST 读取的类关系简称，不表示每一层都是独立进程。各层具体文件列于[清点记录](assets/project_structure_manual_20261029/inventory.json)。

这种按功能逐层承接可以保护冻结结果，但增加方法名覆盖风险。W4 已出现旧令牌被新 `m2_allowed` 拦截及 `m2_reply` 遮挡旧响应的问题；新集成层按原始请求命名空间路由解决。旧 `serve_m2_configured`、Research-Demo 及其他启动器保留历史用途，不应全部当成同等推荐入口。[集成说明](configured_startup.zh.md)

### 4.3.1 一次网页任务的生命周期

```mermaid
stateDiagram-v2
  [*] --> queued: 请求准入并保存配置
  queued --> running: 单工作线程执行
  running --> completed: 结果和来源核验成功
  running --> failed: 执行或核验异常
  completed --> [*]: 注册结果可查看
  failed --> [*]: 保留错误记录
```

扩展图 E9：状态名与当前任务记录对应。请求在准入前失败时不会凭空产生一个 completed 作业；关闭或忙碌队列拒绝新提交。图未加入实际不存在的自动重试或取消状态。

这里有三种并行概念：HTTP 可以处理不同读请求；来源核验可以并行检查文件；科学队列仍只有一个 worker。不能因为用了线程池就认为会同时运行许多 CR 参数任务。单任务策略减少资源竞争，但不等于完整的持久调度系统。

网页任务调用子进程运行已有工作流，使终端运行与网页运行共享同一科学入口。父队列保存 `config.json`、请求摘要和 `job.state.json`；子目录保存科学结果和 manifest。只有执行成功还不够，返回后还要核验输出清单、来源和请求一致性，才能标 completed。失败记录不自动重试，重启也不自动导回旧任务列表。

**锁为什么重要。**锁保护提交、状态更新和停止之间的一致性。HTTP 响应已写出，不代表处理器已经释放锁；W4 的历史测试曾在这一时间差中误判停止行为。此例说明调试并发问题应核对真实事件顺序，不能只看前端收到响应的时间。

### 4.4 学习模型与实验接口的位置

`learn` 中已有 M1 ridge（岭回归）基线、特征、冻结预测与重放。其 `RidgeModel.features` 包含计数率变换、缺失填充、掩码和曝光信息，变换参数由训练集确定。不能把文件名中的 learn 理解为“神经网络已经完成”，也不能把 M1 合成目标的回归误差解释为 M2 电子温度精度。[m1_ridge.py](../src/arspectwin/learn/m1_ridge.py)

`fit_ridge` 对中心化、缩放后的训练特征 X 和目标 Y 求系数 Z：

$$\min_Z\ \|XZ-Y\|_F^2+\alpha\|Z\|_F^2.$$

α 是正则化强度；居中处理得到的截距不受惩罚。实现使用较小的对偶矩阵求解，不需要深度学习框架。训练集决定预处理，验证集选择 α，冻结分组与独立评价防止同一物理条件的信息跨集合泄漏；具体划分仍要检查对应数据集清单。这与 M2 的有限物理库检索、局部 CR 拟合是不同推断路径。

`ExperimentalObservation` 明确保存 counts、dark_counts、wavelength、响应、ILSF、不确定度和掩码，以及人工审查与文件身份；它不是只收一列波长和一列强度的无约束 CSV 接口。本次只核查合同，不进行新观测导入。

<a id="s5"></a>
## 5. 跟踪一次真实计算

本章回答：怎样把目录里的配置、函数和结果连接成一条可读的链。

### 5.1 选择哪个算例

使用 [联合工况 v0.1.1](../reports/m2_joint_condition_20261028_v0.1.1/results.zh.md)。它引用有效 `joint/` 子结果；本次重新检查外层 426 个来源绑定、20 个输出，以及案例库的 402 个来源、5 个输出。不是重新计算这些光谱。

```json
{
  "schema_version": "1.0.0",
  "temperature_eV": 2.5,
  "electron_density_m3": 2e16,
  "beta_1s4": 0.02,
  "beta_1s2": 0.2,
  "onset_policy": "zero_onset"
}
```

| 固定条件 | 实际值 | 解释 |
|---|---:|---|
| nAr / L | 10²¹ m⁻³ / 0.01 m | 柱密度缩放假设 |
| 源谱 | 640–1200 nm，步长 0.002 nm | 280001 点，包含探测窗外支路 |
| 探测器 | 空气波长 650–1100 nm，8192 像素 | 像素宽约 0.05493 nm |
| 本征线宽 | σ=0.02 nm，γ=0 | 输入宽度，未推导气体温度 |
| 仪器 | Gaussian FWHM=0.1 nm，平坦响应 1 | 与本征 σ 不是同一个宽度 |
| 曝光 / 暗率 | 0.1 s / 0.2 counts/s | 共同暗期望约 0.02 counts/pixel |
| 换算 / 电子学 | C=10⁶ counts·m²·sr/J；满阱 65535；16 bit | 条件尺度，不是绝对标定 |
| 读出噪声 | 参数为 3 counts，但没有 rng | 本例未抽取随机读出噪声 |

### 5.2 从请求到文件

```mermaid
sequenceDiagram
  participant U as 请求
  participant W as run_m2_noninteger_node
  participant N as SavedTemperatureNodes
  participant K as kinetics
  participant S as spectrum+instrument
  participant F as 新产物目录
  U->>W: 配置 JSON / 新输出目录
  W->>N: 核验父产物、来源与精确 Te
  N-->>W: 已有率与谱配置
  W->>K: 组装 139 过程
  K-->>W: 15x15 矩阵
  W->>K: 归一化稳态求解
  K-->>W: 15 个布居分数
  W->>S: 布居、29 线与仪器合同
  S-->>W: 本征谱 / 8192 像素期望
  W->>F: CSV、NPZ、诊断、图与双语结果
  W->>N: 再核对来源
  W->>F: completed 或 failed 清单
```

图 6：普通配置式运行的时序。JC 最终版通过已验证子结果复制恢复，因此“最终外层构建”不再执行中间求解步骤；全阶段仍曾执行一次真实 CR 和一次正演。

| 步骤 | 实际代码 | 数据及失败边界 |
|---|---|---|
| 1 请求验证 | `NonintegerNodeConfig.model_validate` | 限定温度节点、ne∈[10¹⁵,10¹⁷]、β∈[0,1]，拒绝额外/非有限项 |
| 2 来源准入 | `SavedTemperatureNodes` | 选中心或邻节点；来源漂移拒绝，不降级继续 |
| 3 精确选率 | `select_rate_records` | 选 14/34/6；缺失或政策不符拒绝 |
| 4 组装 | `assemble_configured_node` | 传 ne 与两个稳定共振 ID 的 β，不重复积分 |
| 5 求解 | `solve_population(..., PopulationConstraint(1.0))` | 输出分数和残差；奇异性、负值按既有规则检查 |
| 6 发射 | checked → 原谱适配器 | 29 个 Iul，要求覆盖全部线中心；1148.8109 nm 支路在源谱中但窗外 |
| 7 仪器 | `simulate_general_spectrometer` | 280001 源点转 8192 像素，不生成随机抽样 |
| 8 保存 | `run` 的 CSV/NPZ/图/JSON | 新目录，拒绝覆盖及进入冻结父目录；保存运行状态和错误 |
| 9 分析 | `build_m2_joint_condition` | 与同条件基线、单因素和双因素结果比较，非第二套物理求解器 |

### 5.3 输出文件怎样看

| 文件 | 内容和维度 | 适合检查什么 |
|---|---|---|
| `request.snapshot.json` | 配置、父产物、共振 ID、完整谱合同 | 是否真的只改了目标参数 |
| `processes.csv` | 139 行有向过程及 s⁻¹ 率 | 有没有漏乘/重复乘 ne，哪条 β 返回改变 |
| `population.csv` | 15 行分数 | 非负、总和、主供体如何变化 |
| `lines.csv` | 29 行波长与 W m⁻² sr⁻¹ | 支路/上能级对应，而非只看峰高 |
| `spectra.npz` | M(15,15)、f(15)、I(29)、源谱(280001)、像素(8192) | 从数组独立核对矩阵和图 |
| `diagnostics.json` | 残差、列守恒、支路面积、峰值 | 数值自洽性，不是物理误差条 |
| `simulation.png/svg` | 保存基线与配置谱 | 快速查看变化，不能替代原始数组 |
| `results.zh.md/en.md` | 简要说明 | 研究记录阅读入口 |
| `configured-node.manifest.json` | 状态、来源、输出摘要、执行计数 | 结果是否完整且来源仍匹配 |

外层额外保存 `metrics.csv`、`line-comparison.csv`、`population-comparison.csv`、`summary.json` 和耦合图。文件名中的两份 results 语言不同，不代表两次求解。

![已保存联合条件光谱](../reports/m2_joint_condition_20261028_v0.1.1/joint/simulation.png)

图 7：原产物复用，未重新作图或求解。纵轴为线性期望计数；平坦响应和收光换算均为假设。

### 5.3.1 用实际 751.4652 nm 支路把数字串起来

本节直接读取已保存联合条件，不新增 CR 或正演。完整提取与算术见 [learning_values.json](assets/project_structure_manual_expanded_20261029/learning_values.json)。

| 项目 | 保存值 |
|---|---:|
| 跃迁 ID | `ar-i-transition-0c28293ac979` |
| 上态 ID | `ar-i-level-cb6d4c21a2b3` |
| 下态 ID（1s4） | `ar-i-level-f4ac4537279e` |
| 上 / 下能量 | 13.2730381 / 11.62359272 eV |
| 能隙 | 1.64944538 eV |
| A | 4.0×10⁷ s⁻¹ |
| 上态分数 fu | 1.7529608672×10⁻⁹ |
| nAr L fu | 1.7529608672×10¹⁰ m⁻² |
| 重算整线辐亮度 | 0.0147458795110 W m⁻² sr⁻¹ |

按 nAr=10²¹、L=0.01、fu、A、ΔE 代入第 2 章公式，可重新得到保存 `lines.csv` 的值。这里的“重算”只是一个已保存支路的代数核对，不是重新求布居，也不表示原子 A 值已获新的人工批准。

在该坐标下，保存网络中供给这个上态的入流如下；流量定义为 r×f供体，单位 s⁻¹（归一化体系）：

| 供体 | r / s⁻¹ | 供体分数 | 入流 / s⁻¹ | 已建模入流占比 |
|---|---:|---:|---:|---:|
| 基态 | 0.0692274 | 0.9999707744 | 0.06922538 | 98.71455% |
| 1s5 | 31.5304 | 2.6387279×10⁻⁵ | 0.0008320013 | 1.18642% |
| 1s3 | 24.3308 | 2.5233398×10⁻⁶ | 0.0000613950 | 0.08755% |
| 1s2 | 825.4971 | 9.7509056×10⁻⁹ | 0.0000080493 | 0.01148% |

最下面一行 r 最大，入流却最小，因为它的供体分数很小。这是为什么不能只比较速率系数、A 或峰高来判断机制。占比的分母是当前网络已建模的总入流；没有列入网络的 1s4→该上态通道仍是缺项，不得由本表推断它精确为零。这张表限于联合条件，不能替代基线或所有温度的供体结论。

### 5.4 本次独立检查的结果

本次从 139 行过程逐项累加，重建矩阵与保存数组逐元素完全一致；布居和为 1.0000000000000002，最小分数约 9.81582×10⁻¹⁰，峰值 1588.3248398666 counts/pixel。[核验 JSON](assets/project_structure_manual_20261029/artifact_checks.json)

保存诊断记录相对布居残差 3.57267×10⁻²⁴、相对列守恒残差 3.49898×10⁻¹⁷、最大支路面积差 1.33227×10⁻¹⁵。本次读取并报告这些历史诊断，没有重跑求解器来产生新的同类诊断。很小的浮点残差说明该方程组被良好求解，不说明方程组已经包含所有重要物理。

<a id="s6"></a>
## 6. 已有研究分析与结果解读

本章回答：比较光谱到底在比较什么，结果支持哪些判断。

### 6.1 三种指标不要混用

设扣暗后参考为 y，候选为 x：

$$B=\frac{\sum_p x_p}{\sum_p y_p},\qquad
D_{\rm fixed}=\frac{\|x-y\|_2}{\|y\|_2},\qquad
D_{\rm shape}=\frac{\|x/\sum x-y/\sum y\|_2}{\|y/\sum y\|_2}.$$

B 是总信号比；Dfixed 同时包含亮度与形状差；Dshape 先按像素总和归一化，去除了总幅度。Dshape 小不代表原始计数接近，也不等于下面最小二乘亮度补偿后的相对残差。[signal_response](../src/arspectwin/identifiability/single_factor_response.py)

保存谱比较的自由亮度系数为

$$a_* = \max(0,\frac{x^Ty}{x^Tx}),\quad
\mathrm{SSE}_{\rm fixed}=\sum_p(y_p-x_p)^2,\quad
\mathrm{SSE}_{\rm profiled}=\sum_p(y_p-a_*x_p)^2.$$

暗信号不乘 a。像素未加权 SSE 的单位为 counts²；其相对 L2 为 √SSE/‖y‖。若采用谱线辐亮度数组，SSE 单位与比较域均不同，不可直接和像素 SSE 混在同一排名。[compare_saved_spectra](../src/arspectwin/identifiability/deterministic_spectrum_distance.py)

连续精修另外使用方差加权：Σ(y−ax)²/v，并受探测器 headroom 的亮度上限约束；其 a 不一定等于上面的无约束未加权投影。优化器为数值停止而缩放残差，但保存评分仍为原始加权 SSE。[refine_profiled_counts](../src/arspectwin/infer/m2_continuous_refinement.py)

### 6.1.1 用两个像素理解“只差亮度”和“真的差谱形”

教学向量取 y=(1,2)，已经扣暗，不是实测或正式模拟观测。若 x=(2,4)，总信号比为 2，固定相对 L2=1，归一化谱形差=0；自由亮度 a=0.5 后 SSE=0。也就是说原始幅度差很大，但形状完全相同。

若 x=(2,1)，两者总和相同，B=1，但固定 SSE=2，相对 L2=√(2/5)≈0.63246。自由亮度 a=0.8 后 SSE=1.8，仍不为零，说明一个标量无法修复形状改变。这也展示“按总和归一化”与“最小二乘拟合亮度”并非同一步操作。

```mermaid
flowchart TD
  A["同一观测与候选"] --> B["保留绝对亮度"]
  A --> C["总和归一化"]
  A --> D["最小二乘消去亮度"]
  B --> E["幅度与形状共同计入"]
  C --> F["比较单位总和的形状"]
  D --> G["在指定权重下最小残差"]
```

扩展图 E10：三条比较路径，必须分别命名。加权拟合还依赖 v，饱和限制还会截住 a；不能把所有“归一化误差”写成一个指标。

一个残差向量中正负值说明候选在哪些像素偏高或偏低；平方后符号消失，才得到 SSE。因而残差曲线适合定位误差位置，SSE 适合累计误差；SSE 最小的候选未必在每个波段都最好。

### 6.2 温度排序、剖面和参数恢复

五温度库覆盖 Te=1/2/3/4/5 eV，共 1080 组条件；库内最近项是有限候选中的选择。非整数 2.5 eV 留出例在旧库中固定亮度偏向 2 eV，自由亮度偏向 3 eV，均不等于恢复出真正的连续 2.5 eV。[留出说明](m2_te2p5_holdout.zh.md)

固定 Te 的连续精修针对 log₁₀ne、log₁₀β₁ₛ₄、log₁₀β₁ₛ₂；已有 80 组观测、800 次尝试，其中历史记录 40 个含噪解有 31 个所选参数贴边。贴边说明应检查约束、补偿或信息不足，不能只根据优化状态显示 success 就认可参数值。

参数剖面是在一个参数固定时优化其他参数。保存 P 阶段包含 8 组观测、456 个节点、1824 次尝试。线性 ΔSSE 应相对实际采用的候选最小值或明示基准计算，**必须标明基准**，不能把对数坐标上两点距离叫作 ΔSSE。其平坦部分提示有限范围内的可区分性弱，但有限起点局部最小值不保证全局剖面。[剖面产物](../reports/m2_parameter_profiles_20261024_v0.1.0/)

β 已知/自由的密度对照复用 8 组观测。真值 β 仅在“理想已知 β”对照中固定，用来研究额外信息能否缓解补偿；这不是盲反演成绩。[条件对照](../reports/m2_fixed_beta_control_20261024_v0.1.0/results.zh.md)

### 6.2.1 读懂已有温度对照、剖面和条件对照图

![固定与自由亮度的五温度对照](../reports/m2_te2p5_holdout_20261026_v0.1.0/distances.png)

扩展图 E11：查询真值 Te=2.5 eV，横轴是有限候选温度 1/2/3/4/5 eV，纵轴为相对残差的对数刻度。上下两排是线域和像素域，两列是政策；fixed 与 profiled 使用不同亮度处理。连线仅用于引导读数，不是已计算连续 Te 曲线。先读候选集合，再读哪个离散点更低，不能把曲线谷底手工插成一个温度估计。

![原始加权SSE的局部参数剖面](../reports/m2_parameter_profiles_20261024_v0.1.0/residual-heldout-10.png)

扩展图 E12：heldout-10 的保存剖面。三列依次固定 log ne、log β4、log β2；其他参数在有限起点下局部优化。四排分别为均值/含噪和双/单曝光条件，各排选定 Te 见标题，不能一概当成同一温度。纵轴为原始加权 SSE 的对数刻度；含噪行的刻度范围可能很窄，看似陡峭的曲线仍可能只有很小的绝对差。虚线为已保存比较基准或真值坐标，不是置信界。

![剖面扫描中的参数补偿路径](../reports/m2_parameter_profiles_20261024_v0.1.0/compensation-heldout-10.png)

扩展图 E13：与上图配套。横轴固定某参数，纵轴显示其他参数怎样调整；密度有的面板使用 log10(ne/10¹⁶)，β 使用 log10β，读图时先看图例。折点或贴边可能来自边界或局部解切换，不是等离子体存在相变的证据。应把这幅图与 SSE 剖面配对读：参数改了很多而评分很接近，才显示该条件下明显补偿。

![β自由与已知的密度条件对照](../reports/m2_fixed_beta_control_20261024_v0.1.0/density-control-heldout-10.png)

扩展图 E14：左列允许 β 调整，右列将真值 β 作为理想额外信息固定，纵轴分别减去各自采样最小值，且不同面板线性尺度不同。不能比较两列画面中的“曲线高低”来判定绝对拟合优劣；先读科学计数法尺度。含噪案例即使 β 已知，也不必在真值密度达到最低，尤其所固定的 Te 本身可能是离散选择的错误节点。该图证明的是条件信息改变了剖面，不是 β 已知便可保证准确反演。

```mermaid
flowchart TB
  A["先读固定 Te / 曝光 / 政策"] --> B["原始 SSE：是否真有差别"]
  B --> C["减最小值：差别在哪里"]
  C --> D["看补偿参数与边界"]
  D --> E["判断有限范围可区分性"]
  E --> F["不直接推置信区间或全局唯一"]
```

扩展图 E15：参数剖面阅读顺序。没有经论证的统计模型与全局搜索条件，不能直接借用一个 ΔSSE 数字画“置信区间”。

### 6.3 联合工况的具体含义

| 比较（Te=2.5，zero_onset） | 总信号比 | Dshape / % |
|---|---:|---:|
| ne、β₁ₛ₄、β₁ₛ₂ 同时翻倍 / 原基线 | 1.999587693 | 0.00687450 |
| 同一联合条件 / 已有 ne 与 β₁ₛ₄ 翻倍条件 | 0.999335029 | 0.05423154 |

第一行说明幅度约翻倍而归一化形状很接近。若分析时允许任意亮度缩放，幅度信息被移除，便可能难以区分这两个条件。这是选定坐标处的补偿实例，不是所有 ne、β 都存在精确不变关系的证明。

将三个单因素的每线倍率相乘构造参考：

$$I_{\rm product}=I_0\prod_{q\in\{n_e,\beta_4,\beta_2\}}\frac{I_q}{I_0}.$$

[multiplicative_line_reference](../src/arspectwin/identifiability/factor_interaction.py)要求各线基线为正，不用小常数替代零分母。联合 CR 与这个参考在 29 个源支路上的相对 L2 差为 0.764229%，最大单线相对差为 1.937898%。这量化有限变化的非乘法性；它不是预测模型精度、实验误差或置信限。源支路包含探测窗外线，因此也不是像素误差。

![已保存联合条件耦合图](../reports/m2_joint_condition_20261028_v0.1.1/coupling.png)

图 8：来自相同有效产物；读取图时把亮度、归一化形状和线乘法参考三个概念分开。

### 6.4 机制解释不等于因果证明

项目已有残差到谱线、上能级、4s 供体的账本，以及 4s 混合受控缩放。账本 rᵢⱼ fᵢ 告诉我们当前稳态下流量从哪里来；改变 k 并重新求稳态才考察干预后的整体反应。因为 f 同时改变，某过程流量占比大不意味着把其率加倍会使谱线按相同比例增加。

已有 750/751/811 nm 窗口及补集的 SSE 归账，帮助说明不同波段为什么偏好不同候选温度。[窗口分析](m2_feature_windows.zh.md)；[供体账本](m2_donor_budget.zh.md)；[混合扰动](m2_mixing_perturbation_results.zh.md)。

### 6.5 从局部像素误差回到机制时，怎样避免跳步

![不同窗口对相邻温度排序的贡献](../reports/m2_feature_windows_20261028_v0.1.0/ranking-contributions.png)

扩展图 E16：横轴为 SSE(2.25)−SSE(2.75)，正值偏向 2.75，负值偏向 2.25。左列固定亮度，右列消去亮度；政策分两排。原图各子图尺度不同。自由亮度下 811 窗口与 750 窗口推动方向相反，总排序由它们和余项加和决定。`other` 覆盖所有剩余像素，不能因为没有单独命名就忽略。

严格的解释链是：像素残差指出观察差异位置；窗口平方和量化对评分的贡献；逐线传播或已有归因确认相关支路；上能级流量账本解释当前供给；受控改变某过程并重新求稳态才研究干预响应。每一步回答不同问题，不能从“811 窗口贡献大”直接跳到“某一个截面错误”。

### 6.6 可辨识性、敏感性与准确性的区别

- **敏感性**：改某参数时，输出是否变化；变化可能主要是可被自由亮度消掉的幅度。
- **可辨识性**：不同参数组合是否仍可被观测区分；需要同时考虑参数补偿、测量噪声、范围和约束。
- **准确性**：输出或恢复参数与独立真值是否接近；需要说明真值来源及评价条件。

一个参数很敏感，仍可能因另一个参数反向补偿而不可独立恢复；一个不够准确的模型也可能在自身合成数据中表现出漂亮的参数恢复。因此“有敏感曲线”“有合成恢复”“有实测准确性”是三种不同证据。

<a id="s7"></a>
## 7. 安装、运行和使用

本章回答：现在怎样看谱、怎样运行一个条件，怎样避免把历史目录覆盖掉。

### 7.1 环境与迁移边界

准备好的开发环境为 `.venv-engineering-20261023`，不需要先激活才能调用。依赖包括 NumPy、SciPy、Matplotlib、Pydantic、PyYAML、Typer；开发检查使用 pytest、Ruff、mypy。[环境历史说明](engineering_environment_20261023.zh.md)

对一个**新建环境**，常规包安装步骤如下，属于根据当前元数据给出的说明，**本次没有执行安装，也未认证干净机器可运行全部平台**：

```powershell
py -3.13 -m venv .venv-new
& .\.venv-new\Scripts\python.exe -m pip install -e '.[dev]'
```

现有启动器固定寻找准备好的解释器；仅创建 `.venv-new` 不会自动切换它。项目中一些来源记录含绝对路径，且本地原始数据没有全部分发。复制文件夹和安装包成功不等于跨机器来源重放成功；需依据既有迁移/身份工具另行验收，不能修改旧清单中的路径后当成原产物。

### 7.2 最短阅读路径：先看保存结果

无需启动服务即可在 Markdown 阅读器查看第 5 章的保存 PNG、CSV 和 JSON。也可使用 [中文案例库](../reports/m2_example_gallery_20261028_v0.1.0/index.zh.html)或[英文案例库](../reports/m2_example_gallery_20261028_v0.1.0/index.en.html)理解两政策各六案例。内置浏览器此前拒绝 `file://`，因此不保证此链接在所有阅读器中可直接交互；此前受限 localhost 预览通过，当前并未运行该预览服务。[案例库说明](example_gallery.zh.md)

### 7.3 完整平台入口

在项目根目录执行：

```powershell
.\Start-ArSpecTwin-Configured.ps1 -CheckOnly
.\Start-ArSpecTwin-Configured.ps1
```

第一条只给出启动计划，不建会话、不启动服务、不算光谱。本次只重新执行这一预检；第二条有历史 W4 完整运行时证据，本次未运行。完整启动需检查大量历史来源，历史一次启动用时约 263 s，不是响应时间承诺。

实际服务地址以终端为准，默认 Hub 为 `http://127.0.0.1:8770/`。当前推荐页面：

| 地址后缀 | 用途 |
|---|---|
| `/configured/index.zh.html` | 提交精确非整数节点的 ne/β 条件 |
| `/configured/index.en.html` | 同一合同的英文表单 |
| `/nodes/2.5/zero_onset/index.zh.html` | 保存的节点、比较与残差 |
| `/m2/index.zh.html` | 原整数温度模拟入口 |

任务结束后可通过 Hub 会话控制停止；运行中任务与停止互斥。失败保留状态和 `run.log`，不自动重试。不要删除旧会话以腾出同名输出，也不要杀不明端口进程。实际 PowerShell 长驻子进程和交互式 Ctrl+C 的完整验收在历史记录中仍有限，HTTP 停止与 Python 运行时关闭则已有证据。

### 7.3.1 第一次自己操作时的检查顺序

| 顺序 | 动作 | 预期观察 | 偏离时先查 |
|---|---|---|---|
| 1 | 打开保存图和请求 | 确认这是已有结果 | 路径与结果版本 |
| 2 | 运行 CheckOnly | `planned_only`、不提交科学计算 | 解释器、兼容清单 |
| 3 | 真正需要时启动推荐入口 | 等待实际打印服务地址 | 会话状态，不抢占未知端口 |
| 4 | 先看保存节点 | 参数、像素和来源可对应 | 旧入口与当前路由 |
| 5 | 另存新配置再提交一次 | 请求被保存，状态从 queued 转 running | 输入边界与忙碌保护 |
| 6 | 查看 completed 结果 | 请求一致、诊断与11项下载 | run.log、清单和来源 |
| 7 | 完成后正常停止 | 所属会话关闭，记录仍保留 | 活跃任务及锁 |

本表是操作学习路径，不表示本次扩充重新执行了 3–7 步。仅浏览保存结果通常不需要重新计算；真正试算前应确认输出目录独立，并知道哪项参数改变、预计检验哪个问题。

### 7.4 单条件命令行

下列命令**会新增一次科学计算**，本次说明书工作没有执行它。例子复用已有配置文件，输出必须是未存在的新目录：

```powershell
$env:PYTHONPATH = (Get-Location).Path
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 `
  -m workflows.run_m2_noninteger_node `
  configs/simulate/ar_i_joint_condition_v0.1.0.json `
  reports/my_new_joint_condition
```

若想改变参数，先另存新的配置，勿编辑被历史产物绑定的旧文件。该入口只接受 Te=2.25/2.5/2.75 eV；输入 2.6 不会插值，而是拒绝。仪器合同从已准入父产物继承，六字段表单并没有开放任意仪器参数。

读取 NPZ 时明确禁用 pickle：

```python
from pathlib import Path
import numpy as np
path = Path("reports/m2_joint_condition_20261028_v0.1.1/joint/spectra.npz")
with np.load(path, allow_pickle=False) as z:
    wavelength_nm = z["pixel_centers_m"] * 1e9
    expected_counts = z["expected_linear_counts"]
```

这仅是取数，不进行科学批准或来源准入；正式复用应先调用已有验证入口。

<a id="s8"></a>
## 8. 测试、调试与科研验证

本章回答：哪些“通过”可信，遇到失败时如何找原因。

### 8.1 不同检查分别证明什么

| 检查 | 能支持的结论 | 不能替代的工作 |
|---|---|---|
| 单元测试 | 数学函数、输入拒绝、基本行为符合断言 | 完整数据链、模型适用性 |
| 工作流/来源集成测试 | 真实合同、输出和拒绝路径正确组合 | 所有环境和所有配置 |
| HTTP/浏览器 | 页面、提交、下载和关闭在该次会话可用 | 当前服务存活、任意浏览器支持 |
| 守恒/矩阵重建/独立公式 | 实现与记录的方程或数组一致 | 缺失过程不重要 |
| Ruff / mypy | 部分代码问题和类型使用受检查 | 运行行为、科学结果正确 |
| 人工科学审查 | 明确数据与假设在指定范围适用 | 自动赋予未审查输入相同地位 |
| 独立观测评价 | 指定装置/条件下与实际观测的符合程度 | 全参数域、全部放电类型 |

### 8.2 本次检查与历史测试分列

本次新检查的命令在项目根目录运行，完整状态另见[交付检查](assets/project_structure_manual_20261029/delivery_checks.json)：

```powershell
$env:PYTHONPATH = (Get-Location).Path
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 `
  docs/assets/project_structure_manual_20261029/inspect_project.py
.\Start-ArSpecTwin-Configured.ps1 -CheckOnly
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 `
  docs/assets/project_structure_manual_20261029/check_manual.py
```

本次产物核验为：联合外层 426 来源/20 输出与案例库 402 来源/5 输出准入成功，139 过程矩阵重建一致。其余文档链接、图示、双语结构及文件保护结果见交付检查。**本次未运行 pytest 全库或任何新的科研工作流。**

两种语言的 16 幅 Mermaid 图均已用 Mermaid 10.9.3 解析并在本机 Edge 渲染，保存 SVG；中英文概览图已目视检查。首次受限环境启动浏览器失败的记录保留在 [diagram_attempt1.json](assets/project_structure_manual_20261029/diagram_attempt1.json)，经平台审批后的实际渲染通过。本次没有逐个页面验证所有阅读器的排版兼容性。

以下是本次读取既有 JUnit XML 得到的历史结果，不是当前重跑：

| 历史记录 | 用例 | 失败 / 错误 | XML time / s | 范围 |
|---|---:|---:|---:|---|
| [JC](../reports/m2_joint_condition_evidence_20261028_v0.1.0/tests.xml) | 24 | 0 / 0 | 4.077 | 联合参考与配置节点 |
| [EX](../reports/m2_example_gallery_evidence_20261028_v0.1.0/tests.final.xml) | 28 | 0 / 0 | 5.040 | 案例库及相关数据比较 |
| [W4](../reports/m2_configured_startup_evidence_20261028_v0.1.0/tests.final.xml) | 45 | 0 / 0 | 47.559 | 完整入口与相关接口 |
| [旧全库](../reports/m2_temperature_rates_evidence_20261022_v0.1.0/project-suite.xml) | 2293 | 30 / 1 | 4666.094 | 历史全库，不能作为当前验收 |

旧报告中的 5.41/6.36/49.60 s 与 XML `time` 的统计口径不同，本说明不把它们当成相同测量。旧全库并非全部通过；后续有定向修复证据，也不能因此推定所有历史失败均关闭。

定向测试命令示例（历史用过，本次未运行）：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest `
  tests/test_factor_interaction.py tests/test_noninteger_node.py -q --tb=short
```

CI 配置还运行 `ruff check .`、`mypy src` 和带覆盖率的 pytest。冻结 reports/migrations 中的历史源码会影响全库静态检查；不能一键格式化历史产物，也不能仅通过排除它们就声称原质量问题都已解决。[CI](../.github/workflows/ci.yml)

### 8.2.1 为何不能只看“测试很多”

```mermaid
flowchart BT
  A["函数数学与拒绝测试"] --> B["模块组合与真实合同"]
  B --> C["HTTP / 浏览器 / 停止"]
  D["独立矩阵与公式核验"] --> B
  E["来源适用性与人工决定"] --> F["科学结论的适用范围"]
  C --> G["软件行为的已验证范围"]
  G --> F
```

扩展图 E17：软件证据与科学适用性汇合后才支撑具体结论；函数测试并不能越级证明完整模型适用。

一个有意义的测试应能抓住某类真实错误。例如将矩阵供体列写成目标列，守恒或独立重建应失败；把暗信号也乘亮度，带非零 dark 的谱距测试应失败；更换输入来源字节，准入应拒绝。只把同一函数算出的值再与自身比较，独立证据很弱。

调试时先固定四个对象：输入文件身份、执行入口、运行环境、完整错误。先做最小复现，再判断是数据、数值、并发还是接口问题。不要一遇结果不合预期就换优化器、加容差或重算全部历史。对文档任务，链接/公式/图示/文件保护是合适检查；重跑数十分钟的物理或全库测试通常不能帮助确认一句解释是否准确。

### 8.3 故障排查表

| 现象 | 可能原因 | 检查位置 | 处理方式 |
|---|---|---|---|
| 来源检查拒绝 | 文件被改、迁移路径不匹配、选错版本 | manifest 与 source_bindings | 查明差异；不重签旧摘要掩盖变化 |
| 配置温度被拒绝 | 输入不是三个精确节点 | `NonintegerNodeConfig` | 使用已有节点；新温度按独立研究计划生成 |
| 矩阵秩不合要求 | 网络断开、约束不适用 | 过程表、矩阵、`solve_population` | 查通道与状态，不能随意加对角项求解 |
| 支路面积不合格 | 源窗截断或采样太粗 | checked 谱适配器 | 为新配置调整网格并重验，不偷偷归一化旧谱 |
| 光谱幅度相差巨大 | nAr/L/C/t 或单位不同 | request.snapshot | 先匹配观测合同，再比较物理参数 |
| 形状接近但参数不同 | 亮度被消除、ne/β 补偿 | 原始谱、归一化谱、剖面 | 同时报告幅度与谱形，不只报一个误差 |
| 有效令牌却 403 | 旧集成入口或命名空间归属问题 | W4 集成修复 | 使用推荐 integrated 入口；不关闭校验 |
| 启动长时间等待 | 大量来源核验、文件系统延迟 | 会话状态及日志 | 等待实际状态，勿把历史耗时当固定超时 |
| 任务失败/停止被拒绝 | 工作仍活跃或子进程异常 | job 状态、run.log | 保留失败；确认结束后停止所属会话 |

### 8.4 真实恢复案例：为何 v0.1.1 可以复用

JC 首次批处理在 Ruff 发现长行后仍继续运行；科学子计算完成。随后修正新编排脚本，导致 v0.1.0 外层清单绑定的编排源码不再匹配。但 `joint/` 子清单没有绑定这个外层脚本，来源仍有效。

正确恢复方式是：保留首版外层和失败原因；校验子清单、坐标与完整文件；在新目录 v0.1.1 逐字节复用子结果并生成新的外层来源记录。恢复阶段 0 次 CR/正演；全阶段仍为 1 次。不能说首版外层“现已验证”，也不能删除被有效子结果仍引用的首版请求文件。[恢复证据](../reports/m2_joint_condition_evidence_20261028_v0.1.0/recovery.json)

PowerShell 中多个命令依次书写不必然遇外部程序非零就停止；在检查与科学计算之间应明确检查 `$LASTEXITCODE`。这是已有问题的操作教训，本次未改业务脚本。

<a id="s9"></a>
## 9. 版本、结果与项目管理

本章回答：为什么有这么多版本，怎样判断应使用哪个结果。

```mermaid
flowchart TD
  A["计划与研究问题"] --> B["代码和请求快照"]
  D["原始来源身份"] --> B
  B --> C["运行清单"]
  C --> R["数组 / 表 / 图"]
  C --> F["失败与恢复记录"]
  R --> V["核验与测试证据"] --> G["双语解释与简明日志"]
  F --> G
  H["人工科学决定"] -.-> D
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  classDef partial fill:#fff3df,stroke:#946928,color:#453315;
  class A,B,D,C,R,F,V,G done;
  class H partial;
```

图 9：计划说明要回答什么，清单说明实际运行了什么，测试说明查过什么，报告解释能得出什么；四者不可互相替代。

| 情况 | 可否直接作为当前有效父产物 | 处理 |
|---|---|---|
| completed，所有身份和来源仍匹配 | 在坐标/合同也匹配时可用 | 保留原文件，显式登记复用 |
| failed 或未完成 | 不可 | 保留错误，另建恢复步骤 |
| 内容摘要正确，但来源文件变化 | 不可直接当当前来源有效 | 分析漂移；不改签历史清单 |
| 外层失效、独立子清单有效 | 仅可按已验证子合同复用 | 新版本承接，明确层次 |
| 机器检查通过、人工未审查 | 可作明示的条件研究输入 | 不推广为正式批准的默认数据 |

必要的管理包括原始数据身份、单位、请求、错误、输出与来源绑定。当前额外成本主要来自：冻结代码与执行代码共处、重复全链来源核验、许多相近报告、逐层平台扩展以及多个旧入口。管理机制不是越多越好；应优先减少读者必须同时记住的入口和概念，保留能回答“这一结果由什么产生”的证据。

当前 Git 无提交基线尤其需要区分：manifest 的内容哈希帮助辨认一个结果，但不能提供 Git 级别的协作差异、提交回退和分支历史。是否建立首个提交需用户另行明确授权，本次未执行。

### 9.1 如何判断一项结果的证据强度

```mermaid
flowchart TD
  A["发现一个图或CSV"] --> B["对应请求与运行清单"]
  B --> C["执行状态与错误"] --> D["完整输出和来源身份"]
  D --> E["数值与独立核验"] --> F["适用条件和人工审查"]
  F --> G["可陈述的具体结论"]
```

扩展图 E18：从结果文件逐步走向可陈述结论。每一步可能增加证据，也可能揭示限制，不能靠文件数量替代这条链。

建议在读报告时手写一句话：“在【坐标、政策、仪器】下，以【数据来源和模型范围】，实际执行了【计算】，通过【检查】，得到【观察】，尚不能推出【外推结论】。”若无法填写其中一项，就到对应记录寻找，而不是补一句笼统的“已验证”。

### 9.2 哪些复杂性值得保留，哪些应收缩

| 值得保留 | 原因 | 可以收缩的做法 |
|---|---|---|
| 原始来源、单位和稳定状态ID | 直接影响物理计算是否可比 | 不把同一份说明在多处反复改写 |
| 请求快照和失败记录 | 知道实际算过什么 | 用一个当前导航串联历史版本 |
| 新目录与覆盖拒绝 | 防止破坏科研证据 | 不为每张新图增加平台运行时层 |
| 与风险相称的拒绝/恢复测试 | 防止静默生成错误结果 | 不因测试数显得少而重复已有验证 |
| 中英文合同和结论一致 | 便于合作且避免两套事实 | 共用结构与数值来源，减少手抄 |

“减少复杂性”应减少实际需要记住的对象和操作，不只是把一个长文件拆成多个必须同时打开的文件。本次扩充新增的是学习材料和图解，不扩大产品功能。

<a id="s10"></a>
## 10. 当前进度、问题与后续路线

本章回答：整体到哪一步，什么值得继续，什么不宜再扩展。

### 10.1 基于证据的进度表

| 工作项 | 当前实现与证据 | 剩余工作 / 依赖 |
|---|---|---|
| 原子/碰撞数据链 | 稳定 ID、原始记录、映射与速率保存 | 候选适用性与人工批准；缺项不能补零 |
| 当前 M2 正演 | 15 态/139 过程/29 线，精确非整数节点可调 ne/β | 更广温度域需新的有效速率，不是表单开放即可 |
| 仪器正演 | 响应、ILSF、像素、计数及电子学组件 | 装置参数标定与假设评估分开 |
| 有限库与局部反演 | 五温度库、含噪检索、局部 ne/β 精修、剖面 | 参数唯一性与独立评价未确立 |
| 机制解释 | 残差、谱线/供体账本、混合干预与窗口 SSE | 只覆盖已研究通道与条件 |
| 单因素/联合条件 | 两政策单因素；zero_onset 联合例完成 | 既定下一步为同坐标 clipped_table 联合例 |
| 平台 | 参数化提交、保存节点、比较/下载；W4 证据 | 当前不启动；历史浏览器完整结果页仍有未验项 |
| 学习与实验合同 | M1 ridge/冻结评估、观测标定合同存在 | 不等于 M2 智能反演或实测性能已经完成 |
| 工程管理 | 隔离环境与若干版本化重放完成 | 无 Git 基线；未有新的全库全面通过证据 |

### 10.2 本次发现的问题与建议

以下优先级用于阅读和处理排序，不是新增质量门槛，也不是安全漏洞评级。

| ID | 观察事实与证据 | 影响 | 建议 |
|---|---|---|---|
| F1，高 | Git 跟踪文件 0，无 HEAD；见 inventory | 只能靠工作区和产物身份回溯代码，协作脆弱 | 经用户授权另建可审查版本基线；不让文档版本代替 Git |
| F2，高 | 旧物理/知识手册仍写早期 E/N 和 12 线；project_status 顶部 JC，后部仍写下一步接网页 | 易误判当前默认模型与进度 | 本说明提供日期化入口；后续整理一个唯一当前索引，旧文档标为历史而不改冻结内容 |
| F3，中 | CLI 4340 行；platform 69 个 Python 文件；深继承链且 W4 有覆盖故障证据 | 新功能影响旧行为的范围不直观 | 暂停新运行时层；必要时按路由归属整理测试和明确分派，保持来源合同 |
| F4，中 | 通用哈希/JSON 工具借居 M1 learn/platform；准入读取器与平台目录耦合 | 读代码需要理解无关命名，复用边界模糊 | 真正需要修改时小范围收敛职责，不为改名建迁移工程 |
| F5，中 | 元数据为依赖范围；工程环境有本机 constraints，但不是跨平台锁；Ruff target py311 与最低 Python3.12 不一致 | 重建环境与检查目标不够明确 | 后续针对发布/协作需求提出具体环境方案，先不新增门槛 |
| F6，中 | 历史全库有 30 failure + 1 error，后续多为定向通过 | 不能称全项目已验收 | 保留范围化证据；到明确交付节点再做稳定源码下全量验收 |
| F7，中 | 通用字段 population_m3 在本链承载分数；早期 M1 与当前 M2 光子能量实现不同 | 跨模块读数/比较易发生单位或约定误读 | 在调用合同中标明单位；精密跨路径比较前做专门核对 |
| F8，中 | 历史来源含绝对路径，完整入口依赖保存报告与本地 raw | 不能仅凭 wheel 可安装声称完整可迁移 | 迁移按来源身份与数据使用限制独立验收 |

本次没有发现足以据此删除整个来源管理体系的理由。更合理的收缩是：保留科研核心、单一推荐入口和必要来源记录，停止为了每个分析结果增加新服务层；优先做能直接回答物理问题的有限对照。文件规模只提供审查线索，不能独自证明每个模块都冗余。

### 10.3 既有下一步与新增建议分开

```mermaid
flowchart LR
  A["已有光谱与温度库"] --> B["已有局部诊断与单因素"]
  B --> C["已有 zero_onset 联合例"]
  C -.-> D["既定：同坐标 clipped_table"]
  D -.-> E["按结果决定是否扩参数域"]
  S["候选物理数据隔离"] -.-> R["兼容依据与人工审查"]
  R -.-> E
  M["本说明的管理建议"] -.-> U["另行决定版本基线和入口整理"]
  classDef done fill:#e8f0f7,stroke:#35566e,color:#172b3a;
  classDef partial fill:#fff3df,stroke:#946928,color:#453315;
  classDef planned fill:#f2f2f2,stroke:#6b7280,color:#333;
  class A,B,C done;
  class S partial;
  class D,E,R,M,U planned;
```

图 10：实线为已完成链，虚线为尚未执行的后续。**既有计划**是固定 Te=2.5、ne=2×10¹⁶、β=(0.02,0.2)，补 clipped_table 联合条件，复用有效单因素基线，核对政策依赖；本次没有执行。**本说明新增建议**是优先澄清入口和版本基线，不自动启动新整改批次。

科学侧推荐下一步 Sol 高推理；单纯双语排版或已明确的索引整理可用 Luna。这里是任务适配建议，不是性能基准或自动模型切换。

<a id="s11"></a>
## 11. 检查清单与学习路线

本章把前文转为可以亲自核查的问题。逐项检查后，填写自己的判断，而不是因文档存在就全勾选。

| 检查什么 | 到哪里看 | 怎样判断 |
|---|---|---|
| 本次算的是哪条模型链？ | 请求、入口、`temperature_node` | Maxwell Te 与早期 E/N、M1 温度分开 |
| 能级对应是否稳定？ | candidate-atomic、rates、过程表 | ID、上下态、能隙、统计权重一致 |
| ne 是否只乘一次？ | 组网与 processes.csv | k 为 m³/s，r 为 s⁻¹，通量另乘供体 |
| 未知是否被补零？ | 缺项和候选报告 | NULL/未知保留；端点政策不填缺失区间 |
| 过程覆盖如何计算？ | 139 行过程与 group | 28+29+2+68+12；区分 34 与 40 |
| f 和 n 是否混淆？ | 约束与谱线缩放 | 先 Σf=1，再 nAr f，不重复缩放 |
| 波长、光子能量、线宽一致？ | snapshot、谱请求、适配器 | 介质一致，ΔE 转 J，σ/FWHM/γ 分开 |
| 图上是什么计数？ | NPZ 键、rng、电子学 | expected 与 sampled/ADC 分开 |
| 只改一个因素了吗？ | 两份 request.snapshot | Te/政策/仪器等其余条件相同 |
| 参数可恢复性成立吗？ | 原始 SSE、剖面、贴边和多起点 | 不只看最小残差；承认局部与有限范围 |
| 复用结果是否有效？ | 清单、来源、输出与请求 | 所有身份和合同匹配，不只文件存在 |
| 推荐入口是否唯一清楚？ | 本说明第 7 章、configured_startup | 使用 integrated；历史入口用途单列 |
| 验证是否真的运行？ | JUnit、命令与交付检查 | 本次与历史分开，不以静态替代运行 |
| 科学批准是否存在？ | 独立 review decision | 不能由机器 checked/completed 推断 approved |
| 有无无效复杂性？ | 继承关系、入口、重复报告 | 新结构是否减少实际问题，而非只转移复杂度 |

### 11.1 六次学习活动

1. **先读图和配置。**读第 1–2 章，再打开代表请求；能够指出 Te、ne、nAr、L、两 β、线宽分别在哪层作用。
2. **手算一个过程。**读 `RateProcess` 和矩阵装配，用两个状态画一条 i→j；能够解释为什么列和守恒、为什么只给 M 还需归一化。
3. **读一条发射链。**从 `solve_population` 返回值追到 `radiance=column*a_values*energy/(4*pi)`；能够解释分数、密度、柱密度和整线辐亮度的关系。
4. **看仪器前后。**查看现有源谱与像素图，阅读 `simulate_general_spectrometer`；能够区分本征 σ、仪器 FWHM、像素宽和噪声。
5. **解释补偿。**比较联合例与单因素例，读 `signal_response`、`compare_saved_spectra`；能够解释“光谱拟合很好，参数却不唯一”的原因。
6. **检查一个结果身份。**读清单与 JC 恢复案例，执行仅预检命令；能够判断旧外层失效和有效子结果复用为什么不矛盾，以及哪些动作会触发新计算。

### 11.2 以四次阅读完成从使用者到维护者的过渡

```mermaid
flowchart LR
  A["第一次：图与问题"] --> B["第二次：公式与单位"]
  B --> C["第三次：对象与调用"]
  C --> D["第四次：证据与故障"]
  D --> E["能解释 / 能运行 / 能核查"]
```

扩展图 E19：学习顺序，不是按天数承诺完成。每次只拿一个算例，避免同时追全部历史目录。

| 阅读轮次 | 读什么 | 做一个动作 | 达到什么理解 |
|---|---|---|---|
| 1 | 全景、扩展图E1、现有光谱图 | 给每条纵轴写单位 | 知道项目输出什么 |
| 2 | 速率积分、两态矩阵、751算例 | 手算一个矩阵列与线辐亮度 | 知道数字怎样产生 |
| 3 | 对象合同、run工作流、任务状态 | 沿一个字段查输入和输出 | 知道如何阅读和修改局部代码 |
| 4 | 剖面、错误表、复用与恢复 | 判断一个结果能否成为有效父产物 | 知道证据边界和维护方法 |

完成后应能用自己的话回答：为什么 Te 不等于激发温度？为什么 r 要乘供体布居？为什么两条归一化谱接近不代表参数相同？为什么文件哈希正确仍可能不适用？为什么一项测试通过不表示整个平台或物理模型已全面验证？

如果某一问题仍不清楚，回到对应图与代表算例，而不必先阅读全部 Python 语法或全部研究脚本。当前最短源码链仍见下节。

### 11.3 关键文件阅读顺序

[noninteger_node.py](../src/arspectwin/simulate/noninteger_node.py) → [temperature_node.py](../src/arspectwin/kinetics/temperature_node.py) → [system.py](../src/arspectwin/kinetics/system.py) → [m2_population_spectrum.py](../src/arspectwin/simulate/m2_population_spectrum.py) → [checked 适配器](../src/arspectwin/simulate/m2_population_spectrum_checked.py) → [general.py](../src/arspectwin/instrument/general.py) → [run 工作流](../workflows/run_m2_noninteger_node.py) → [比较指标](../src/arspectwin/identifiability/deterministic_spectrum_distance.py) → [配置任务](../src/arspectwin/platform/m2_configured_jobs.py)。

先读这些短链，再阅读 4340 行 CLI；不要从全部历史工作流按文件名逐个读起。

<a id="appendix"></a>
## 附录 A：物理符号与软件术语

| 符号 / 术语 | 含义 | 单位或注意点 |
|---|---|---|
| Te | Maxwell 电子温度能量尺度 | eV；不同于 M1 激发温度 |
| E/N | 约化电场 | Td；当前节点不由其求 EEDF |
| ne / nAr | 电子 / 模型中性氩数密度 | m⁻³，不是同一密度 |
| σ(E) / k / r | 截面 / 二体率系数 / 一阶率 | m² / m³·s⁻¹ / s⁻¹ |
| f / n / N | 布居分数 / 体密度 / 柱密度 | 1 / m⁻³ / m⁻² |
| A / β | 自发率 / 指定逃逸因子 | s⁻¹ / 1 |
| Iul / Iλ | 整线 / 每波长辐亮度 | W·m⁻²·sr⁻¹ / 再乘 m⁻¹ |
| σ / γ / FWHM | 高斯标准差 / 洛伦兹半宽 / 全半高宽 | σ 也用于截面符号，需按上下文区分 |
| SSE / ΔSSE | 残差平方和 / 对明示基准的差 | 未加权 counts²；方差加权无量纲 |
| EEDF / CR / ILSF | 电子能量分布 / 碰撞辐射 / 仪器线扩散 | 分属输入、动力学、测量层 |
| schema / manifest | 数据合同 / 运行清单 | 前者限制结构，后者记录身份与执行 |
| source binding / hash | 来源绑定 / 字节摘要 | 不等于物理准确性或许可证 |
| frozen / replay | 冻结 / 重放 | 不改旧对象；复核与再运行要区分 |
| fixture / regression | 测试夹具 / 回归测试 | 准备受控输入 / 防止旧行为退化 |
| ADR | 架构决策记录 | 解释为何采用某边界及其历史语境 |
| local optimum | 局部最优 | 不保证全局最优和参数唯一 |

## 附录 B：证据、版本与检查限制

本次独立说明书及资源位于 `docs/project_structure_manual_20261029.*.md` 与 `docs/assets/project_structure_manual_20261029/`。历史说明书、原 plan/todo、物理源码及冻结报告没有因本次文档任务而改写。

关键结果身份：联合 v0.1.1 内容摘要 `sha256:f0fd8b7273df087f68bfbe22ad7518c8204abf507f07c60b4f3d10e55e1f41b3`；案例库摘要 `sha256:e367473b994299e7ebc146ba03c4f25bb5addc3ce20325728d206b7e2732df43`。这些是清单内容身份，不能与磁盘文件 SHA 混为一个算法输入。

本次新增证据：[检查计划](assets/project_structure_manual_20261029/plan.md)、[检查脚本](assets/project_structure_manual_20261029/inspect_project.py)、[文件清点](assets/project_structure_manual_20261029/inventory.json)、[科学产物检查](assets/project_structure_manual_20261029/artifact_checks.json)、[交付检查](assets/project_structure_manual_20261029/delivery_checks.json)。完整执行目录均为项目根目录；脚本不新增求解，写入本次新证据目录。

若 Markdown 阅读器不支持 Mermaid，可单独打开以下矢量图并缩放；它们对应正文中的图示，不另增模型内容：

| 正文图 | 可独立阅读的 SVG |
|---|---|
| 图 1，项目全景 | [SVG](assets/project_structure_manual_20261029/diagram-zh-01.svg) |
| 图 2，能级网络 | [SVG](assets/project_structure_manual_20261029/diagram-zh-02.svg) |
| 图 3，仪器计算链 | [SVG](assets/project_structure_manual_20261029/diagram-zh-03.svg) |
| 图 4，数据流 | [SVG](assets/project_structure_manual_20261029/diagram-zh-04.svg) |
| 图 5，模块依赖 | [SVG](assets/project_structure_manual_20261029/diagram-zh-05.svg) |
| 图 6，执行时序 | [SVG](assets/project_structure_manual_20261029/diagram-zh-06.svg) |
| 图 9，证据与版本 | [SVG](assets/project_structure_manual_20261029/diagram-zh-07.svg) |
| 图 10，进度路线 | [SVG](assets/project_structure_manual_20261029/diagram-zh-08.svg) |

当前未确认项：全库当前通过状态、完整干净安装/迁移、全部页面实时行为、交互停止路径、所有候选物理输入适用性以及普遍参数可恢复性。本说明是有范围的项目核查与学习材料，不是逐行安全审计，也不是新的科研认证。

## 附录 C：外部依据与旧文档阅读边界

本次于 2026-10-29 读取以下官方页面；它们分别支撑相关定义，不表示网页中的数据已导入本地：

1. [NIST：Spectral Lines](https://physics.nist.gov/Pubs/AtSpec/node17.html)：自发跃迁率、光学薄均匀源的发射辐亮度关系。
2. [NIST：Spectral Line Shapes](https://physics.nist.gov/Pubs/AtSpec/node20.html)：物理展宽与仪器分辨率的区分。
3. [BOLSIG+ 官方说明](https://www.bolsig.laplace.univ-tlse.fr/)：由电子 Boltzmann 方程计算分布和反应率的路径；用于区分当前 Maxwell 假设。
4. [SciPy：voigt_profile](https://docs.scipy.org/doc/scipy/reference/generated/scipy.special.voigt_profile.html)：σ、γ 及 Voigt 数学定义。在线页版本不自动代表本地安装版本。
5. [LXCat 使用与引用入口](https://us.lxcat.net/instructions/how_reference.php)：本次抓取超时；使用边界依据本地已保存记录，未声称完成在线复核。

[旧正演物理说明](forward_physics_model.zh.md)及[旧知识手册](project_knowledge_handbook.zh.md)有价值，但记录时间为 2026-09-22，不能用其中的阶段状态替代现行 Maxwell 139 过程链。这里保留其历史原文，新的解释以本说明中的代码与产物定位为依据。


<a id="expanded-evidence"></a>
## 附录 D：扩充版核查与完整图示索引

本版继承基础版代码核查结论，并再次检查基础版保护文件的字节身份。新增751线算例由已保存联合条件的CSV/NPZ及原子快照代数计算，未重新求布居。来源、重算值、六幅新增引用图的文件身份见 [learning_values.json](assets/project_structure_manual_expanded_20261029/learning_values.json)；完整检查命令与未运行项见 [delivery_checks.json](assets/project_structure_manual_expanded_20261029/delivery_checks.json)。

本版检查命令在项目根目录执行：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 docs/assets/project_structure_manual_expanded_20261029/prepare.py
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 docs/assets/project_structure_manual_expanded_20261029/build_manual.py
# 使用已有Node与本机浏览器，仅渲染本文图示，不启动项目平台
node docs/assets/project_structure_manual_expanded_20261029/render_diagrams.cjs
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 docs/assets/project_structure_manual_expanded_20261029/check_manual.py
```

历史测试、全平台启动、安装包与科学精度未在扩充中重新验收。第8章原有命令为基础版执行记录，不应在冻结证据目录中无检查地重跑。图示的语法/渲染与视觉检查范围另行记录；不能把渲染通过写成全部科学关系已经批准。

扩充核查中保留两次检查器问题：[首次图块识别](assets/project_structure_manual_expanded_20261029/diagram_attempt1.json)因Windows换行未匹配而计数为0，随后修正读取并强制核对21图/语言；[首次手算检查](assets/project_structure_manual_expanded_20261029/delivery_attempt1.json)将二进制小数残差误要求精确为0，随后用有理数检验教学恒等式，同时保留浮点舍入余项。两者均未作为通过证据，未改项目科学容差。目视发现的旧能级图标签相交仅在新版调整为过程框；长链改为竖排，便于正文阅读。视觉检查记录见 [visual_review.json](assets/project_structure_manual_expanded_20261029/visual_review.json)。

下表按本文出现顺序提供全部解释图的SVG，即使阅读器不支持Mermaid也可放大查看：

| 顺序 | 源图类型 | SVG |
|---:|---|---|
| 1 | `flowchart TB` | [SVG](assets/project_structure_manual_expanded_20261029/diagram-zh-01.svg) |
| 2 | `flowchart TD` | [SVG](assets/project_structure_manual_expanded_20261029/diagram-zh-02.svg) |
| 3 | `flowchart TB` | [SVG](assets/project_structure_manual_expanded_20261029/diagram-zh-03.svg) |
| 4 | `flowchart TB` | [SVG](assets/project_structure_manual_expanded_20261029/diagram-zh-04.svg) |
| 5 | `flowchart LR` | [SVG](assets/project_structure_manual_expanded_20261029/diagram-zh-05.svg) |
| 6 | `flowchart TB` | [SVG](assets/project_structure_manual_expanded_20261029/diagram-zh-06.svg) |
| 7 | `flowchart TB` | [SVG](assets/project_structure_manual_expanded_20261029/diagram-zh-07.svg) |
| 8 | `flowchart TD` | [SVG](assets/project_structure_manual_expanded_20261029/diagram-zh-08.svg) |
| 9 | `flowchart TB` | [SVG](assets/project_structure_manual_expanded_20261029/diagram-zh-09.svg) |
| 10 | `flowchart TD` | [SVG](assets/project_structure_manual_expanded_20261029/diagram-zh-10.svg) |
| 11 | `flowchart TD` | [SVG](assets/project_structure_manual_expanded_20261029/diagram-zh-11.svg) |
| 12 | `flowchart TB` | [SVG](assets/project_structure_manual_expanded_20261029/diagram-zh-12.svg) |
| 13 | `stateDiagram-v2` | [SVG](assets/project_structure_manual_expanded_20261029/diagram-zh-13.svg) |
| 14 | `sequenceDiagram` | [SVG](assets/project_structure_manual_expanded_20261029/diagram-zh-14.svg) |
| 15 | `flowchart TD` | [SVG](assets/project_structure_manual_expanded_20261029/diagram-zh-15.svg) |
| 16 | `flowchart TB` | [SVG](assets/project_structure_manual_expanded_20261029/diagram-zh-16.svg) |
| 17 | `flowchart BT` | [SVG](assets/project_structure_manual_expanded_20261029/diagram-zh-17.svg) |
| 18 | `flowchart TD` | [SVG](assets/project_structure_manual_expanded_20261029/diagram-zh-18.svg) |
| 19 | `flowchart TD` | [SVG](assets/project_structure_manual_expanded_20261029/diagram-zh-19.svg) |
| 20 | `flowchart LR` | [SVG](assets/project_structure_manual_expanded_20261029/diagram-zh-20.svg) |
| 21 | `flowchart LR` | [SVG](assets/project_structure_manual_expanded_20261029/diagram-zh-21.svg) |

<a id="atlas-diagrams"></a>
## 第三版完整解释图索引

共38幅解释图。按本文出现顺序：1为G1，2–15为R01–R14，16–17为G2/G3，18–38为技术分册原21图。保存科研图共15次引用、14个不同文件，重复引用不代表新增独立结果。所有SVG可单独放大阅读。

| # | SVG |
|---:|---|
| 1 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-01.svg) |
| 2 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-02.svg) |
| 3 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-03.svg) |
| 4 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-04.svg) |
| 5 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-05.svg) |
| 6 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-06.svg) |
| 7 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-07.svg) |
| 8 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-08.svg) |
| 9 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-09.svg) |
| 10 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-10.svg) |
| 11 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-11.svg) |
| 12 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-12.svg) |
| 13 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-13.svg) |
| 14 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-14.svg) |
| 15 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-15.svg) |
| 16 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-16.svg) |
| 17 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-17.svg) |
| 18 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-18.svg) |
| 19 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-19.svg) |
| 20 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-20.svg) |
| 21 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-21.svg) |
| 22 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-22.svg) |
| 23 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-23.svg) |
| 24 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-24.svg) |
| 25 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-25.svg) |
| 26 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-26.svg) |
| 27 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-27.svg) |
| 28 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-28.svg) |
| 29 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-29.svg) |
| 30 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-30.svg) |
| 31 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-31.svg) |
| 32 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-32.svg) |
| 33 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-33.svg) |
| 34 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-34.svg) |
| 35 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-35.svg) |
| 36 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-36.svg) |
| 37 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-37.svg) |
| 38 | [SVG](assets/project_stage_atlas_20261029/diagram-zh-38.svg) |

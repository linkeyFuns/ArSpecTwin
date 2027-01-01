# R4.9 Ar I / Ar II 研究闭环复核

基准为 PR #91 `7ac660b` 和 PR #92 `98f1d7a`。本轮登记 `crv13_mcelroy45_r491_ar1_ar2_candidate`，含 585 能级、262,978 条动力学过程、87,519 条辐射跃迁。数据集 SHA-256 为 `038a2e426da0e2d2ad1aa53d567177023ac4092a4b9e7fdcd213dc6c202fac61`。该候选适用于光学薄、均匀、稳态的探索性正演。数值接受、适用域、生产准入和实验验证分别记录。

## R4.9.1 原子数据与证据整改

对照定义和软件复跑分别核查。独立只读会话在两个 PR 固定提交上发现了波段聚合、硬编码截断归因、映射、阈值、产物复用及统计解释问题。R4.8 修正汇总同时取可见与近红外最大值（CE-only 对 Top-25 为 63.45%），按当前结果计算主导段，并把计数拆成节点和全条件两种口径。[R4.8 更正后报告](R4_8_ATOMIC_KINETICS_CLOSURE.zh.md)

- 12 个原 FAC 态对的碰撞电离（Collisional Ionization，CI）、反向三体复合（Three-body Recombination，TBR）、辐射复合（Radiative Recombination，RR）均通过源能级口径检查。源口径详细平衡最大相对残差为 1.0×10⁻⁷。历史候选映射后的能隙比原 FAC CI 阈值高 0.463–0.888 eV，源速率因此全部由新的审计结果取代。
- 计算中性 Ar I 4p→4s 的电偶极（Electric Dipole，E1）跃迁表，通过跨运行能级表对齐，再用组态、宇称、简并度、能量偏差、E1 分支余弦和 A 值总和的双向唯一性筛选。沿用研究身份中的 1.30 eV、0.85 和 A 值比 0.50–2.00 作为本轮筛选值。结果为 FAC 18→T07、23→T11、25→T14。原 FAC 36→T15 的能量偏差为 3.73 eV，超出电离限。
- 对三条可用态对逐态校准 FAC 结构后重算。RR 182/182 块通过积分质量门禁，两处重叠差为 0。三组 CI/TBR/RR 在 15 个节点通过质量、能隙、重复通道和详细平衡校验。TBR 相对误差最大 4.75×10⁻⁸。T11 的身份通过，但原计算无正速率态对。

| 中性 Ar I | Ar II | 校准后候选能隙（eV） | 新增过程 |
| --- | --- | ---: | --- |
| T07 | L046 | 23.8109221 | CI、TBR、RR |
| T14 | L046 | 23.5587807 | CI、TBR、RR |
| T07 | L047 | 23.8269632 | CI、TBR、RR |

每条新过程记录 FAC 来源身份；候选 manifest 逐对记录 36 条历史过程的检查及 9 条新速率的准入。数据集和 manifest 只允许独占写入或核对相同内容后复用。回放索引检查数据集 SHA-256、快照 ID、结果摘要、条件网格和逐策略通过数。原历史产物可用固定提交及其记录复现。[R4.9 历史报告](R4_9_AR1_AR2_CLOSURE.zh.md)

六个标准工况三模型 18/18 数值接受，新增过程相对 R4.7 候选引起的两线最大相对变化为 4.13×10⁻⁹。三个高温固定密度敏感性点中，最大布居相对变化为 4.82×10⁻⁶。当前高贡献数据优先级由物理响应决定，L017 和其他缺失通道保留缺口。

## R4.9.2 过程级光谱与价态解释

使用固定电子密度下的守恒稳态方程，求取单个速率对谱线的对数灵敏度（Logarithmic Sensitivity），同时记录逐通道布居流入和 Ar I/Ar II 正反净通量。原子过程灵敏度和通量值分开排序，测试使用两能级解析导数核验符号。三工况比较统一用 Top-25 为参照。

| 真空谱线 | Top-25 / ADF15 | 新候选 / ADF15 | 过程证据 |
| --- | ---: | ---: | --- |
| 811.75 nm | 12.22–16.77 | 5.23–5.97 | 基态→3d F021 的激发在三工况均为第一碰撞项，灵敏度 0.31–0.39。F015、F020 的辐射分支以及 4s→4p 逐步激发仍有显著贡献。 |
| 750.59 nm | 0.84–1.22 | 0.59–0.68 | 基态→T15 直接激发灵敏度 0.57–0.63。F026→T15 及 F032→T15 为关键级联，两者的基态激发被校准后，布居补给降低。F026→基态与通往 T15 的分支竞争。 |

以上比值用 CR 总光子率除以电子密度及总中性氩布居，对照 ADF15 的 EXCIT 光子发射系数（Photon Emissivity Coefficient，PEC）。改用基态布居归一化后，比值变化不足 0.01%，无法解释两条谱线的剩余偏差。完整 CR 同时包含复合、逐步碰撞和级联，ADF15 的 EXCIT 为外部参考中的激发分量。模型结构及原子率的剩余偏差尚未完全拆分，本轮没有按 ADF15 调参。

Ar I/Ar II 净通量及 Ar II 份额灵敏度三工况均优先指向 Ar I T01↔Ar II T01，净通量方向随工况改变。对谱线而言，在 1 eV、10¹⁸ m⁻³ 下，Ar I T07↔Ar II T01 和 Ar I T15↔Ar II T02 分别是 811.75 nm 和 750.59 nm 最高跨价态灵敏度的态对。过程记录同时包含出发态布居和各方向通量。

## R4.9.3 高态截断

分两套口径记录结果。24 条件的原有截断回放保持既有判据及 300–900 nm 统计；新增 10 个固定电子密度工况分别统计 450–650 nm 与 700–950 nm 两个波段。C10→E15 增加 130 个 n=11–15 高态，第二套实验在 E15 上分别减半四组率，从同一基线复算，辐射消融同时修正被减半跃迁的出光。

- 候选实际完成 72/72 次数值接受。物理截断判据为节点 0/12，两种离网格策略各 0/6，300–900 nm 最大差为 C10→E15 47.24%、E15→E20 18.85%。
- 同源 Top-25 通过 2/12，CE-only 为 0/12，RR-only 为 3/12，Ar II↔Ar III-only 为 2/12，CE+RR 与三因素组合均为 0/12。CE 单独已能复现节点通过数变差；加入 RR 后的 C10→E15 最大差为 47.24%，与完整 R4.7 组合在报告精度下一致。这个结论限于本轮速率和同条件回放。
- 1 eV、10¹⁶ m⁻³ 下，C10→E15 的 450–650 nm 积分增长 94.59%。分别减半激发流入、复合流入、辐射级联和碰撞回流，E15 可见带变化 −24.29%、−0.14%、+0.69%、+2.02%。
- 1 eV、10¹⁸ m⁻³ 下，四组对可见带的变化分别为 −17.36%、−3.51%、−14.90%、+8.51%。辐射级联和碰撞回流在高密度的作用增大。
- 3–4.5 eV、10¹⁶ m⁻³ 下，两次截断的两个分带积分变化均低于 0.4%，关键线仍可变化 8.36%。同一温度区间内升到 10¹⁸ m⁻³，关键线变化可达 16.42%。模型规模须按目标谱线和工况评估，宽带积分收敛不足以确立整模可信域。

## R4.9.4 本地工作台与批量复算

在默认“氩 CR 模拟”工作区，从“显式研究候选”选 **R4.9.1 Ar I / Ar II research candidate**。原生温度为 1–4.5 eV 的 15 个表节点，支持固定电子密度和准中性；可同时计算理论源谱与虚拟仪器期望计数。在“粒子分数与关键线”可展开 9 条新通道的有向事件通量。在“质量、来源与适用域”可检查来源、哈希和当前无可信域的状态。

```powershell
$candidate = 'crv13_mcelroy45_r491_ar1_ar2_candidate'
$env:OPENBLAS_NUM_THREADS = '1'
.venv/Scripts/arspec.exe cr-research --model-id $candidate --te 1.5 --ne 1e17 --observe --out outputs/r4-9-1/result-new.json
.venv/Scripts/python.exe -m arspectwin.web --port 8000
```

工作台“参数扫描与模型对照”提供 Te/ne 扫描、同工况光谱叠加和 JSON 导出。“保存到结果”把输入、完整谱线、布居、仪器、通量及质量证据归档，可在“数据与结果”独立复算。Chromium 已实测选择、理论与仪器谱、与 CLI 数值一致、下载、保存、复算、两点扫描及与 Top-25 模型叠加。后端持久归档 `6e4f4877613b` 的身份、数值、质量与来源均匹配。现有批处理从同一注册表和显式资产根运行三点，3/3 生成并在再次执行时按各自 SHA 复用。

本地模型包位于 `outputs/r4-9-1/bundle/<model_id>/`。从包恢复到独立资产根后再次求解，归档的身份、数值与质量逐值匹配，溯源字段记录了从本地注册资产到显式资产根的解析方式变化。固定提交 `9dd9637` 的独立只读复审为 Critical 0、Required 0。独立复审从原 FAC 文件重建的数据集与登记 SHA-256 相同，并以中心差分复核两线的四个关键过程响应。

```powershell
.venv/Scripts/arspec.exe cr-restore --model-id $candidate --asset-root outputs/r4-9-1/asset-root-new
.venv/Scripts/python.exe -m scripts.r4_forward_batch --config outputs/r4-9-1/batch-requests.json --asset-root outputs/r4-9-1/asset-root-new --out outputs/r4-9-1/batch-new
```

## 复算身份与限制

所有大型科研产物位于本地 `outputs/r4-9-1/`。关键文件为 `qualified/<model_id>/dataset.json` 及同目录的 `manifest.json`、`process-diagnostics.json`、`candidate-truncation-replay.json`、`archive-verification.json`。已存数值证据采用 Python 3.13.17 和 OpenBLAS 单线程。同口径复核本地归档时，启动 API 前使用上面的线程设置。跨数值环境的末位浮点差异由现有严格复算比较显式报告。

| 本地产物 | SHA-256 |
| --- | --- |
| `process-diagnostics.json` | `bfd5c36e35a0cd1afb30728b3f1600614d48090bc07f0dcde004989f31cbefc7` |
| `candidate-truncation-replay.json` | `34b473aa80a37ce4d8e549c0a49740afb248a7d62cc6d9640a852cb5efe7b284` |
| `truncation-ablation-verified.json` | `adcda29e7ace261c2c1cd00924abe83261410e850cd4d7af878ddd123c4fde86` |
| `qualified-convergence.json` | `da9bd52fb6e310bba1e81d632803a02ad24ba9ddbff9eb10f38ded10f2a43ff8` |
| `r48-truncation-source-analysis.json` | `885eae3f7fabdc4b70f0e5174be975179014e47acf4288dbf007f8f583d475dd` |
| `archive-verification.json` | `48795d9f5e3d787782caba4cbbeaa51577a9b64396fc2fcbf3f0477d410e87cf` |

复算阶段按以下顺序使用新目录。FAC 1.1.5 的输出表包含会话时间，独立重算比较物理表和数值；注册表资产恢复使用原始证据包的字节哈希。

1. 用 `scripts/fac_inputs/r49_mixed_charge_expanded.py --mode tr-neutral` 在同一基组上计算中性支路。
2. 用 `python -m scripts.r491_atomic_identity` 从中性 TR、原 CI 能级表及父数据集生成 `fac-calibration.json`。
3. 用同一 FAC 输入脚本指定 `--calibration` 重算 `--mode ci`，以及 `--mode rr --bound-groups n4p --window` 的三个窗口（0–2）。用 `python -m scripts.r49_candidate_assembly --help` 所列输入组装候选并复算。
4. 运行 `python -m scripts.r49_process_diagnostics`（输入 Top-25、候选和本地 ADF15）、`python -m scripts.r49_truncation_ablation`（输入 Top-25、R4.7 及其回放）、`python -m scripts.r47_truncation_replay`（输入本候选）。

科学证据覆盖研究身份和数值对照（E2）及可复算的软件使用链路。当前 Ar I/Ar II 仍缺少高贡献态的完整电离、复合及双电子复合覆盖，两条关键谱线的外部差异仍存在。正式物理冻结及实验准入尚未达到条件。

## R4.9.5 工程验收结果

| 检查 | 本地结果 |
| --- | --- |
| R4.2–R4.9、原子数据中心和 CR 归档定向测试 | 108 通过 |
| Python Ruff、mypy、架构及 OpenAPI 检查 | Ruff 通过，mypy 572 个源文件通过，架构 19 项通过，前后端类型一致 |
| 前端测试 | 单元 45 通过；Chromium 两次运行合计覆盖 24 个独立用例，全部通过 |
| Python 测试，仓库 CI 的 marker 选择 | 4,167 通过、1 失败、38 跳过、429 筛除。单线程下失败的旧 CR v1 参考用例以默认线程设置重跑通过，参考容差未调整。 |
| Python 测试，无 marker 过滤 | 4,453 通过、82 失败、62 错误、38 跳过。主要阻塞包括历史原始文件与登记 SHA-256 不符，以及 M1/M2 冻结报告缺失。 |

CI 选项的本地原始测试记录位于 `outputs/r4-9-1/pytest-ci.xml`。例如三份历史 4s 混合源文件的内容与 12 月本地快照相同，均不匹配 [原登记](../data/manifests/ar_i_4s_mixing_stage158_v0.1.0.yaml)。历史输入与科学阈值保持只读。当前工作满足研究候选及其复用链路验收，R4.9.5 的全量通过和正式科学冻结受阻。

# R4.9.3 原子数据一致性审查整改

分支 `codex/r4-9-ar1-ar2-closure`，起点 `722b4d1`。同一远端提交的 PR #92 CI `52973867950` 已通过 `frontend`、`quality (3.12)` 和 `quality (3.13)`，`full` 跳过。本轮在 `outputs/r4-9-3/` 生成独立研究证据，对照 R4.9.2 固定产物。已登记的工作台模型继续使用各自的数据资产和原有适用域。

## 高态身份、阈值与详细平衡

关联 R4.9.2 的 FAC（Flexible Atomic Code）能级表、校准映射与候选数据集后，检查 507 个索引的双射、组态、宇称、角动量和目标能量。`462 → ArI:CRV13_20p_tj0_r0` 保留报告中的历史标识别名，物理 FAC 组态为 `3p5.19p1`。辐射跃迁（TR）检查源表和候选能隙。碰撞电离（CI）按中性态和具体离子态索引核验温度轴、速率和阈值。重复过程、错误离子末态和阈值不一致会阻断组装。

| 证据 | 结果 |
| --- | --- |
| R4.9.2 FAC 源表 | 500 条 CI 中 497 条超出候选能隙容差 `1e-5 eV`，最大偏差 `0.010597919 eV` |
| 同源 FAC 1.1.5 校准重算 | 500/500 条 CI 通过，源能隙和目标能隙均匹配。20 条历史弱通道的留用仍单列 |
| 校准 TR 表 | 60,560 条正辐射记录的最小候选能隙为 `1.60e-6 eV`，最大能隙差为 `5.00e-6 eV` |
| 三体复合（TBR）逆平衡 | 500 对 CI/TBR、15 个温度节点，独立 Saha 平衡残差最大 `4.125e-14` |

其中 TR 重算使用相同的逐主量子数（`per-n`）结构和径向网格。FAC 原始未校准表含候选能量顺序倒置的跃迁。校准表的能隙检查通过。完整构型相互作用（Configuration Interaction）基组收敛仍需独立对照。

## 4s 和 4p 逐步激发（Stepwise excitation）

FAC 按 4s、4p 两组和每两个主量子数分块运行，共十块。完成 1,040 条 4s 和 2,600 条 4p 到高态的碰撞激发（CE），逐块校验原子身份、阈值和温度轴。每组包含 260 个高态、每条有 15 个温度节点。加入基态通道后，变体共替换 3,900 条 CE 和 3,900 条反向去激发。新变体 `r493_rydberg_4s4p_calibrated` 有 585 态、262,978 条动力学过程及 82,655 条辐射跃迁，数据集 SHA-256 为 `de3b8cfe759ed529f0270e7bdacfec163562c66176dc2d0bb6faae6413c325a4`。

以仅加校准 TR/CI/TBR 和基态 CE 的 `r493_v3_rydberg_full` 为基线，两变体均使用同一 R4.9.1 父数据。补入 4s/4p 通道后，两条主线在三个固定密度工况的 PEC 最大相对变化为 `0.0733%`。逐步激发变体的 811.75 nm 与 750.59 nm 对 ADF15 分别为 `4.944–5.581` 和 `0.547–0.638` 倍。18 点 ADF11 最大价态份额差从 `0.547559` 变为 `0.547208`。低密度 1.0 eV、10¹⁶ m⁻³ 的 Ar II 份额从 `0.23677%` 变为 `0.23693%`，ADF11 为 `3.08904%`。两变体用于隔离高态过程，R4.9.2 的 Puech 主候选另列为独立对照。

`outputs/r4-9-3/stepwise-external-comparison.json` SHA-256 为 `768371b9e8eca227eb07af754133271b93599f0ccb9f6e0758a71e6d9d0ada08`。高激发态间碰撞转移、完整基组收敛及激发态 DR 数据仍待专项验证。

### 同源截断回放

两个变体各完成 72 次求解，全部通过数值验收。表中光谱截断差取可见至近红外的最大绝对相对变化，两个变体的最差点均为 1.125 eV、准中性、离网格对数温度插值。

| 变体 | 节点物理判据 | 两种离网格判据 | C10→E15 | E15→E20 |
| --- | ---: | ---: | ---: | ---: |
| 校准 TR/CI/TBR + 基态 CE | 2/12 | 0/6、0/6 | 13.98% | 15.68% |
| 再加入 4s/4p 逐步 CE | 2/12 | 0/6、0/6 | 14.07% | 15.76% |

4s/4p 校准补齐了态间速率，但在测得的工况上没有改善最坏截断误差。C10→E15 增加约 `0.082` 个百分点，主要物理门禁仍未闭合。两组回放的资产哈希、快照、工况及结果摘要已重新校验。

| `outputs/r4-9-3/` 证据 | SHA-256 |
| --- | --- |
| `rydberg-audit.json` | `55b24a0352b9666b353b819f7f44bc212ea2debd00d095bd20c68648f31ef316` |
| `truncation-replay-v3.json` | `869959b36fa0da6072c276de6b3db613aca4119522ce8c89334604b296dcc5f8` |
| `stepwise-audit.json` | `facc5a6874ac67f8504f051eed4ef611e4d41b6a677854a22026f540e1c22df9` |
| `stepwise-truncation.json` | `8a13be880984e600ab51f6a450281133c580a9a96ed3cd0b54fc0b96893491f0` |

## NIST 来源和谱线物理对照

对历史报告的 57 条差异逐条附上本地 NIST ASD 真空表行号、上下能级及原始波长、Einstein A 系数、精度码、参考、模型和 NIST 已匹配分支占比。57 条均属于冻结资产中的 4,219 条 `fac82_rad:` 记录。这些 FAC 概率由 [FAC 过程生成器](../scripts/run_akd82_high_rydberg_network.py) 生成，随后被 [通用数据集导出器](../scripts/run_akd19_23_cr_full_research.py) 一律标为 `nist-radiative`。57 条中有 13 条上能级 E1 分支指纹置信度不足。已匹配分支占比的分母限于有 A 值且成功映射的 NIST 低态分支。

例如 F060→T05 对应 NIST ASD 第 57 行（`T5223`），模型和参考真空波长分别为 `396.24500 nm` 和 `426.05607 nm`，A 系数相差 `29.03` 倍，上能级指纹余弦为 `0.9966`。来源标签、能量和 A 值需一并复核。冻结辐射数据保留原有身份，后续修订需认可独立模型中的谱学映射和来源。

由电子碰撞基态激发注入、自发辐射沿能量降序级联，得到独立日冕极限（coronal limit）的光子发射系数（PEC）。终止于无辐射出路的能级，归一化为每电子、每中性基态原子。保留全 CR 结果的总中性密度归一化，供分开解读。固定 R4.9.2 主候选的三点对照如下。

| 工况（eV，m⁻³） | 811.75 nm 日冕 PEC / ADF15 | 750.59 nm 日冕 PEC / ADF15 | 750.59 nm Puech 直达 PEC / ADF15 |
| --- | ---: | ---: | ---: |
| 1.0，10¹⁶ | 2.6084 | 0.4796 | 0.4276 |
| 1.0，10¹⁸ | 2.5037 | 0.4888 | 0.4358 |
| 1.5，10¹⁷ | 2.5165 | 0.4122 | 0.3536 |

750.59 nm 直达项使用 Puech 的 T15 碰撞激发率乘模型辐射分支 `0.9947829163`。新增日冕对照表明，在当前辐射网络与外部参考口径下，单靠基态激发和级联，两条线仍分别偏高和偏低。逐步激发、原子数据来源及 ADF15 的粒子归一化差异仍需分别核查。

锁定输入后完成 ADF11 的 4 组模型、每组 18 个工况复算。R4.9.2 主候选的价态份额最大差为 `0.541596`。1.0 eV、10¹⁶ m⁻³ 下 Ar II 为 `0.2430%`，ADF11 为 `3.0890%`。L017 仍低于既有总 A 比门槛，L046 和 L047 通过身份判据。激发态双电子复合（Dielectronic Recombination，DR）缺口仍在。

## 本地工程验收

- 定向 Python `49 passed`，覆盖纯辐射级联解析网络、FAC 身份与能隙负例、重复 CI 和误配 TBR 的拒绝行为、NIST 来源、既有原子动力学、架构及工程配置。Ruff、mypy（572 文件）、导入边界及教材检查通过。
- `python -m arspectwin.verify` 通过，包含 48 项后端测试和前端 lint、生产构建。Vite 仍报告产物体积提示。
- 用未校准的历史 CI 表启动受控组装，命令在写入前拒绝 497 条超差通道。两个高态校准变体均通过共享谱生成入口的两工况冒烟，每次返回 82,655 条线。归档对未知模型 ID 明确拒绝。按注册模型运行的 CLI、Web 实测与归档仍待新候选准入。
- 无过滤全量测试及浏览器端到端用例本轮未重跑。历史全量缺少冻结报告，且部分原始输入哈希不符。最新远端 CI 通过对应其固定提交 `722b4d1`。

## 本地复核入口

- 高态原始与校准表在 `outputs/r4-9-2/fac-rydberg-converged/` 和 `outputs/r4-9-3/fac-threshold-check/`。脚本 [r492_rydberg_truncation_repair.py](../scripts/r492_rydberg_truncation_repair.py) 核验候选、能级映射、FAC 表及回放哈希、快照身份、工况网格、逐行判据与结果摘要。
- 脚本 [r492_keyline_puech_audit.py](../scripts/r492_keyline_puech_audit.py) 核验 Puech、NIST、ADF15 和两份输入候选的固定哈希。逐条原表复核及纯日冕产物为 `outputs/r4-9-3/nist-and-coronal-recheck.json`，SHA-256 `ecdc07b9265fda43ad1b3d1efdca1175d8163b8f8762939f92c5cfbc3a413272`。
- 脚本 [r492_cross_charge_and_l017.py](../scripts/r492_cross_charge_and_l017.py) 使用锁定的两个 ADF11 文件、各输入候选及 L017 历史探针。`outputs/r4-9-3/cross-charge-and-l017.json` SHA-256 为 `962a20a0050b673fd7b2bd6aebc003d458d619f34a801b42eee93c9c671730ad`。

在仓库根目录以本地 3.13 解释器运行，复现逐步激发变体并执行完整截断回放。命令使用已核验的输入哈希，报告和回放应使用独立的输出路径。

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
$env:PYTHONPATH = ''
$fac = 'outputs/r4-9-3/fac-threshold-check'
./.venv/Scripts/python.exe -m scripts.r492_rydberg_truncation_repair `
  --calibrated-tr-ci-prefix "$fac/ci/ryd" `
  --calibrated-lev-sha256 06f62c9418b4fa1e2a597e59c1b921a3c173a25fee85a52ba6badcf69821651c `
  --calibrated-tr-sha256 eb64109ae5dd153d773d37ecf6b73f83d28a737fa01855099b71095aaf298432 `
  --calibrated-cir-sha256 ec86e9d43c7aeebe906103e41d4c4f482b612c3d994162193ca5bb558565a082 `
  --stepwise-manifest "$fac/stepwise-manifest.json" `
  --stepwise-manifest-sha256 976f37fb280fa1949c605c475ef328a7b6d79ec40342f02e99b9ec6a4512e7e9 `
  --variant-root outputs/r4-9-3/recheck/variants `
  --v3-replay-out outputs/r4-9-3/recheck/stepwise-truncation.json `
  --out outputs/r4-9-3/recheck/stepwise-audit.json
```

# ATM-12：独立科学基准与公开参考数据核对报告

日期：2026-12-23。分支：`codex/atm08-atm13-research-convergence`。权威本地 run：`a12e12e12e12`（`outputs/paper01-atm08-atm13/atm12-runs/a12e12e12e12/`，不入库）。本阶段不修改生产物理/门禁/冻结契约；未伪造实验数据、动力学参数、不确定度或文献引用。

## 1. 本地公开来源与许可核验

| 来源 | 本地原始文件 | SHA-256 | 审查状态 | 权利/使用约束 | 解析规模 |
|---|---|---|---:|---|---|
| NIST ASD 5.12 Ar I vacuum | `data/raw/nist_asd_ArI_vacuum_20261211.tsv` | 通过 | `machine_parsed_pending_human_review` | 再分发/商用前需审查 | 461 行，428 完整跃迁，144 能级 |
| NIST ASD 5.12 Ar II vacuum | `data/raw/nist_asd_ArII_vacuum_20261211.tsv` | 通过 | `machine_parsed_pending_human_review` | 再分发/商用前需审查 | 2858 行，307 完整跃迁，83 能级 |
| LXCat Puech Ar | `data/raw/lxcat_puech_ar_complete_20260911.txt` | 通过 | `downloaded_parsed_mapping_pending_human_review` | 不可再分发/商用 | 42 过程（40 激发、1 弹性、1 电离） |
| LXCat NGFSRDW | 4 个本地导出文件 | 通过 | `unreviewed` | 不可再分发/商用 | 4 文件 |
| LXCat 4s mixing | 3 个本地导出文件 | 通过 | `unreviewed` | 不可再分发/商用 | 3 文件 |

- 清单引用：Puech 及 Torchin (1986)；NGFSRDW 相关理论截面引用 Srivastava 等 (2006)、Gangwar 等 (2012)。这些仅为本地清单登记来源，不作为实验测量或独立实验验证。
- 所有原始数据仅本地读取，不纳入仓库/发布；本核对全部通过现有 `M2PublicSourceRepository` 和 NIST 解析器做哈希校验、解析与单位/能级映射。

## 2. NIST ASD 对照：原子结构/谱线位置

- **Ar I**：对齐模型 15/15 个 Ar I 能级在 0.02 eV 内匹配本地 NIST ASD Ar I 能级；31/31 条 Ar I 跃迁（29 条 650–950 nm 代理线 + 2 条 104.82/106.67 nm 共振逃逸跃迁）在 0.05 nm 内匹配 NIST 真空波长，最大绝对偏差约 2.47e-4 nm。
- **Ar II**：8 个 Ar II 代表性能级中 6/8 在 0.02 eV 内接近 NIST 能级；6 条 Ar II 跃迁中仅 2 条在 0.05 nm 内匹配（91.976 vs 91.978 nm，差 0.0017 nm；74.510 vs 74.532 nm，差 0.0225 nm）。3 条可见 Ar II 候选线（476.487/480.602/487.986 nm）相对本地 NIST 真空最近线（476.620/480.736/488.123 nm）存在 0.1327/0.1344/0.1366 nm 的系统偏移，量级与空气/真空波长约定差异（或空气波长标注为真空）一致；1 条真空紫外跃迁 74.420 vs 74.532 nm 差 0.112 nm 未匹配。
- 结论：Ar I 原子/真空谱线位置与 NIST 本地导出一致；Ar II 的可见线真空谱坐标与代表性能级存在未闭合的约定/来源疑点，不能把 Ar II 动力学/位置视为已独立验证，需人工 NIST 审查及后续审批。

## 3. 单过程数值对照（理论/公开截面 vs 对齐参数化速率）

- **基态激发速率（Puech 公开 Ar 截面 Maxwellian 平均 vs 对齐参数化速率）**：Te=2/3/4 eV ×14 能级 =42 组比较；Puech/对齐比值范围 0.0745–1.331，中位数 0.184；仅 11.9% 在因子 2 内，92.9% 在因子 10 内。说明对齐模型的基态激发参数化假设系统性高于公开 Puech 数据约 5 倍（中位），部分能级相差超过一个数量级。
- **4s→4p / 4s→4s 激发速率（NGFSRDW 理论截面 Maxwellian 平均，`zero_onset` 策略 vs 对齐参数化速率）**：Te=2/3 eV × (34 stepwise + 6 mixing)=80 组比较，0 例数值失败；NGFSRDW/对齐比值范围 0.372–1126，中位数 33.7。公开理论截面平均速率明显高于对齐参数化速率（中位约 34 倍），且离散度极大，说明对齐模型中步进/混合速率仍是未经验证的理论假设，不能将先前合成闭环结果外推为真实氩动力学预测。
- 上述 Puech/NGFSRDW 数值为理论或汇总截面在 Maxwellian 与声明 onset 策略下的积分结果，不是实验测量；速率差既包含参数化假设，也包含阈值/截面形状和 onset 策略差异，禁止据此声称真实反应速率已被标定。

## 4. 独立 M2 公开 15 态模型对照

在参考条件（Te=2.0 eV、ne=1e17 m^-3、总氩=1e18 m^-3、光程=0.05 m、beta_1s4=0.01、beta_1s2=0.1、`zero_onset`）运行现有 `calculate_m2_source` 与 M2 公开 NIST+LXCat 输入，并与对齐 23 态模型比较：

- M2 15 态 CR 求解满秩 15、相对残差 9.4e-24、条件数 2982；无求解失败。
- 14 个 Ar I 激发态布居分数比值 M2/对齐跨度约 0.0014–0.582（例如 4s1 0.0053、4s3 0.0014、4s4 0.582），表明不同速率/态模型对亚稳与激发态布居分配影响巨大。
- 29 条可见 Ar I 线辐射率：M2/对齐比值范围 0.0761–0.359，中位数 0.161（M2 绝对强度约为对齐模型的 1/6）；对数辐射率相关系数 0.980，说明相对线强排序大体一致但绝对标定与动力学强度差异显著。两模型谱线坐标约定也不同（M2 原子快照波长列为空气约定，而对齐模型使用真空坐标），比较前按跃迁 ID 映射。
- 该比较属于独立理论模型对照（E2/E3），不是实验验证；差异同时来自 15 态 vs 23 态拓扑、公开 Puech/NGFSRDW 速率、对齐合成 Ar II/复合/电荷过程及辐射逃逸参数。

## 5. 证据边界与未闭合缺口

- 证据级别：来源哈希/解析 E1/E2；单过程数值对照 E2；独立模型比较 E2/E3；无 E4 仪器标定、无 E5 独立实验、无 E6 跨条件实验复现。
- **未获得本地合法公开实验 OES 光谱/实验线比数据集**，因此不能做实际观测验证 E5/E6；本阶段没有编造任何实验数据、参数、不确定度或引用。
- NIST 与 LXCat 本地导出均有再分发限制且部分为 `unreviewed`/待人工审查；本报告只记录本地读取和数值对照。
- Ar II 可见线存在约 0.13 nm NIST 真空坐标偏移疑点，需在人工审查与后续 Ar II 数据审批中解决；Ar I 速率参数化与公开 Puech/NGFSRDW 的大幅差异进一步支持保留 E3 边界、不得将合成闭环包装为实验结论。

## 6. 产物与校验

- 脚本：`scripts/run_atm12_independent_benchmark.py`；测试：`tests/test_atm12_independent_benchmark.py`。
- 本地 run 产物：`atm12_source_audit.csv`、`atm12_nist_line_match.csv`、`atm12_nist_level_match.csv`、`atm12_puech_ground_rate_comparison.csv`、`atm12_ngfsrdw_rate_comparison.csv`、`atm12_m2_population_comparison.csv`、`atm12_m2_line_comparison.csv`、`summary.json` 以及 4 幅 150 mm v2 图稿（图 12.1–12.4）。
- 运行耗时约 4.2 s；未修改生产代码、数据契约、速率或默认配置。

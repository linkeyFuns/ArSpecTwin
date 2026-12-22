# ATM-02R：Ar 理论物理模型融合与数值校核报告

日期：2026-12-22。基线：`main`（ATM-01 PR #51 合并后），任务分支：`codex/atm02-eedf-time-resolved`（PR #52 更新）。本轮以已有 ATM-01/ATM-02 理论计算成果为基础，暂缓实验验证、外部数据申请和非 Ar 物种开发；所有结果保持参数化理论假设/公开数据参考的 E2/E3 合成计算边界，不宣称 E4–E6、真实 EEDF 或生产模型批准。冻结 `contract_v2.py` blob 与既有科学门禁保持不变。

## 1. ATM-01 整改与合并

- **默认工作台自适应源谱网格**：`build_atm01_experiment_spec` 改为复用 `build_broadband_source_grid` 同时解析 Gaussian σ=0.04 nm、Lorentz HWHM=0.01 nm 与仪器线型；默认网格 33323 点（最小步长 9.30e-6 nm、最大 0.02167 nm）。源谱积分与解析带内谱线辐亮度相对误差 `9.66e-5`；逐像素源谱重建相对 L1 `5.67e-5`、最大/峰值 `7.11e-5`；与 36139 点加密网格相比仪器期望计数相对 L1 `8.96e-5`、最大/峰值 `1.04e-4`（旧版 0.5 nm 均匀网格欠采样已修复）。
- **Ar III 开放损失通量账本**：按实际施加的分支权重 `0.65*loss_frequency*n_g1 + 0.35*loss_frequency*n_g2` 计算损失通量；与稳态补给通量 `1e17 m^-3 s^-1` 的最大相对闭合误差 `5.25e-13`（旧版重复使用完整频率导致通量不闭合已修复）。
- **独立运行目录**：ATM-01 与 ATM-02 计算脚本改为每次运行签发 12 位 `run_id` 并写入 `<base>/runs/<run_id>/`，拒绝覆盖既有目录，失败运行保留原因；本轮修正产物分别位于 `reports/atm01-ar-coupled-theory-20261222/runs/13154693a704/` 与 `reports/atm02-eedf-time-resolved-20261222/runs/17480a40bb7b/`。
- **合并状态**：PR #51 修复提交已推送并通过 CI 后合并到 `main`；PR #52 已同步 `main` 并在此基础上继续本轮融合。

## 2. ATM-02 测试修复与纯合成数值测试

- 公开数据依赖的两个 EEDF 测试添加 `local_reports` 与 `local_raw_data` marker，CI 非本地数据测试集不再因缺少未入库 `reports/.../candidate-atomic.yaml` 与 `data/raw/` 文件报错；本地全量测试仍运行这两个用例。
- 新增纯合成截面解析测试：线性阈值合成截面与均匀 EEDF 的速率与解析积分一致（相对误差 < 2e-12）；在同一合成截面上验证等平均能量尾部排序 Druyvesteyn < Maxwellian < bi-Maxwellian；覆盖 `tail_rate_error_bounded=false` 语义。
- 修正 ATM-02 瞬态摘要中的亚稳态分数：改为按真正亚稳态 ID 求和，不再使用四个 4s 态列合计；修正后 Maxwellian 脉冲结束亚稳态分数为 `7.18e-6`、bi-Maxwellian 为 `5.20e-5`。

## 3. 15 态中性 CR 与 23 态耦合 CR 对齐

- 23 态预设中性部分改为与公开 M2 15 态快照完全一致的态空间与辐射分支：Ar I 15 态（基态 + 4×4s + 10×4p），29 条 4p→4s 辐射分支使用 NIST ASD 5.12 能量与 Einstein A 参考值（原始空气波长作为来源注记保留，模型使用真空 Ritz 能量差坐标），并保留 2 条逃逸因子加权的共振态衰变（`beta_1s4=0.01`、`beta_1s2=0.1` 作用于 NIST 共振 A）。
- 中性碰撞拓扑对齐为 14 条基态通道、34 条逐级 4s→4p 通道与 6 条 4s 混合通道（共 108 条正逆过程，54 对），共 152 条动力学过程与 37 条辐射跃迁；Ar II 8 态/缺失动力学继续为显式参数化假设；15 态中性子网包含 15 态、31 条辐射分支、108 条过程。
- NIST 原子参数来源记录为 `nist-asd-5.12-Ar-I-2026-09-11`（`license_status=unknown`，仅作公开原子参数参考，不作为动力学准入数据集）；全部速率仍为显式理论假设。

## 4. 电离与 TBR 配对、分支、量纲与模式区分

- 电离通道 10 条（Ar I 基态与 4 个 4s 态 × Ar II g1/g2，分支 `0.65/0.35`）；TBR 反向通道扩展为一一对应的 10 条 `m^6/s` 三体复合通道（旧版仅 2 条代表性通道）。
- **严格详细平衡模式**（默认 `tbr_mode=detailed_balance`）：TBR 使用对应电离通道的 `alpha_ion`、`k0_ion`、分支和电荷耦合倍率，以及 `g_ArI/(2*g_ArII) * (2*pi*m_e*e*T/h^2)^(-3/2)` 退化因子；严格禁止独立 `tbr_scale != 1`。全部 10 通道在 2 eV 处反向重建电离速率的详细平衡相对残差最大值见 `verification.json`。
- **独立倍率敏感性模式**（显式 `tbr_mode=independent_scale`）：TBR 使用名义 `k0_ion` 乘 `tbr_scale`，与 `ionization_scale` 解耦，仅用于敏感性扫描，报告中不作为详细平衡结果解释。两种模式在 `fusion_tbr_modes.csv` 中并列输出，证明修改电离倍率时严格模式 TBR 同步变化、独立模式保持不变。
- RR/DR 明确标注为独立复合假设（未与光电离或双电子激发配对）；报告公式已更新为两套 TBR 公式。

## 5. 数值收敛与可信范围标记

### 5.1 稳态逐状态/逐谱线校核

对统一后的 23 态模型在 `Te = 1, 2, 3, 4 eV × ne = 1e17, 1e18, 1e19, 1e20 m^-3` 共 16 个工况执行独立列平衡线性代数参考解（带迭代改进）与规范求解器对照（`fusion_numerical_steady_states.csv`、`fusion_numerical_steady_lines.csv`）。

- 共 368 条逐状态记录（308 可信、60 不可判定）、592 条逐谱线记录（513 可信、79 不可判定）；独立参考解最大相对残差 `8.48e-19`；全部记录的最大缩放相对误差 `6.47e-9`。
- 可信范围策略显式声明：规范求解器负值裁剪容差 `1e-12 * max(n)`，可信布居下限 `1e-10 * max(n)`，谱线辐亮度下限为同工况最大线辐亮度的 `1e-12`，相对误差容差 `1e-2`。
- 基准工况（2 eV、1e17 m^-3）可信布居下限 `9.28e7 m^-3`、裁剪下限 `9.28e5 m^-3`。低布居 Ar II 4p1/4p2/4p3 规范值分别为 `208.2 / 48.18 / 51.51 m^-3`，与独立参考解的缩放相对误差仅 `6.59e-15 / 7.33e-15 / 7.76e-15`，但均低于裁剪下限，全部标记为 `undecidable`（`canonical_at_or_below_solver_clip_floor`），不再报告其谱线比值或绝对强度为可信数值。
- 不可判定状态集中在 Ar II 4p2（12 行）、4p3（12 行）、4p1（11 行）、Ar II 4s2/4s3（各 5 行）、4s1（4 行）及低密度/低 Te 下部分 Ar I 高激发态；不可判定谱线 71 行因上态低于可信布居下限，8 行同时低于线辐亮度下限与上态可信下限。

### 5.2 余辉极弱发射瞬态校核

对 ATM-02 同一 EEDF 脉冲/余辉配置（脉冲 `1 ms`、余辉 `20 ms`），以 `Radau rtol=1e-9` 为参考，比较 `Radau 1e-5`、`Radau 1e-7`、`BDF 1e-7` 三种设置，并分别在脉冲结束与余辉结束时刻输出逐状态/逐谱线证据（`fusion_numerical_transient_states.csv`、`fusion_numerical_transient_lines.csv`）：

- 脉冲结束（1 ms，MM）：45 条状态与 87 条谱线记录全部可信；同一时刻的方法/容差相对误差在 `1e-16–1e-8` 量级。
- 余辉结束（21 ms，MM Maxwellian 余辉）：45 条状态中仅 9 条可信（含基态与主要亚稳态），87 条谱线全部不可判定；谱线上态布居已低于 `1e-10 * n_total = 1e11 m^-3` 的可信下限。
- 余辉结束（21 ms，MD Druyvesteyn 余辉）：45 条状态中仅 3 条可信（含基态），87 条谱线全部不可判定，同时触发峰值相对线辐亮度下限 `1e-12`（峰值 `9.27e-2 W m^-2 sr^-1`，下限 `9.27e-14`）；MD 末态基态/4s1 布居量级分别为 `1e21 / 2.05e2 m^-3`，其余 14 态均标记为不可判定。全部瞬态参考解最大守恒误差 `1.05e-15`（MM）与 `9.18e-16`（MD），BDF 在 MD 出现最小原始布居 `-2.72e3 m^-3`，虽在声明的容差门禁内，但其末态弱发射同样按可信范围标为不可判定。

## 6. 三层受控物理比较

### 6.1 中性退化极限

将电离产生及与其配对的 TBR 电荷耦合倍率从 `1` 扫至 `1e-4`，与同原子/同辐射分支/同中性碰撞拓扑构造的 15 态中性子网稳态逐态、逐谱线对照（`fusion_neutral_degeneration.csv`）：

| 电荷耦合倍率 | Ar II 分数 | Ar I 逐态最大相对差 | Ar I 关键谱线最大相对差 |
| --- | --- | --- | --- |
| 1 | 0.069816 | 7.24e-2 | 7.11e-2 |
| 0.1 | 0.007458 | 7.74e-3 | 7.59e-3 |
| 0.01 | 7.509e-4 | 7.79e-4 | 7.65e-4 |
| 0.001 | 7.514e-5 | 7.79e-5 | 7.65e-5 |
| 0.0001 | 7.515e-6 | 7.80e-6 | 7.65e-6 |

Ar I 逐态与关键谱线差异随电荷耦合倍率线性收敛至零，验证中性退化极限与 15 态子网拓扑/辐射分支一致；全部工况稳态相对残差 `<= 3.91e-20`。

### 6.2 开启电荷耦合

完整 23 态模型（电荷耦合开启）相对中性 15 态子网：Ar II 分数 `0.069816`；Ar I 各态布居约下降 `7.0%–7.2%`（基态 `-6.98%`、4s1 `-7.24%`、4p1 `-7.11%`）；全部 15 个 Ar I 态对比见 `fusion_charge_coupling_comparison.csv`。与公开 15 态 M2 模型比较（`fusion_m2_alignment.csv`）：态空间与 29 条辐射分支拓扑逐一对应，归一化态分数相关系数 `0.999999`、最大绝对分数差 `2.07e-3`；速率差异来自公开截面 vs 显式参数化假设，未将二者混同为同一动力学数据。

### 6.3 EEDF 形状变化

复用 ATM-02 公开 Ar I 15 态截面结果（`fusion_eedf_shape_comparison.csv`）：等平均能量 3.0 eV 下，Maxwellian / Druyvesteyn / bi-Maxwellian 的亚稳态 4s 分数为 `7.18e-6 / 5.09e-8 / 5.20e-5`，总积分线辐亮度为 `9.27e-2 / 2.51e-4 / 1.077 W m^-2 sr^-1`，相对 Maxwellian 倍率 `1 / 2.70e-3 / 11.61`。所有通道未覆盖概率 `<= 2.69e-7` 且 `tail_rate_error_bounded=false`。**边界**：Ar II 与电离过程尚无电子碰撞截面，当前 23 态 Ar II/电离/TBR 速率保持 Maxwellian 参考假设，不把其 Maxwellian 速率解释为任意 EEDF 对应速率；EEDF 形状层比较仅对公开截面覆盖的 Ar I 15 态成立。

## 7. 工作台预设选择、状态与结果展示

- 后端 `GET /api/scene-lab/virtual/coupled-cr/status` 的 `capability.preset_options` 返回预设标签、状态数与证据标签；`simulate`、`scan`、`sensitivity` 响应和归档 manifest 保留 `preset` 字段。
- 前端既有 `CoupledCRWorkbench` 新增“计算预设”选择（Ar I/Ar II 23 态耦合理论预设 vs 三能级测试夹具），显示当前预设身份/状态数/证据边界、运行结果预设标签与后端返回的末态布居原始表；三能级夹具保留用于软件测试，联合反演仅支持三能级夹具并显式禁用提示；未新增平行工作台或引擎。

## 8. 修正前后科学差异与边界

修正前后基准工况（`Te=2 eV, ne=1e17 m^-3, n_Ar=1e18 m^-3`）关键差异（`fusion_before_after_baseline.csv`）：

| 指标 | 修正前（ATM-01 v1） | 修正后（ATM-02R 对齐 v2） | 相对变化 |
| --- | --- | --- | --- |
| 动力学过程 / 辐射跃迁 | 64 / 27 | 152 / 37 | +137.5% / +37.0% |
| Ar I / Ar II 分数 | 0.87718 / 0.12282 | 0.93018 / 0.069816 | +6.04% / -43.15% |
| Ar I 811.75 nm 线辐亮度 | 4.233e-4 | 5.870e-4 | +38.7% |
| Ar I 912.55 nm 线辐亮度 | 5.121e-4 | 4.919e-4 | -3.95% |
| Ar I 763.72 nm 线辐亮度 | 4.288e-4 | 4.236e-4 | -1.24% |
| Ar I 750.59 nm 线辐亮度 | 1.738e-8 | 6.020e-4 | +3.46e4 倍 |
| Ar II 476.49 nm 线辐亮度 | 6.075e-11 | 3.454e-11 | -43.15% |
| Ar III 损失通量闭合误差 | 未闭合（旧账本错误） | 3.45e-13 | 已闭合 |
| 默认工作台网格 | 0.5 nm 均匀（欠采样） | 34229 点自适应 | 计数 L1 1.03e-4 对最细网格 |

修正后 ATM-01 全量重跑（`reports/atm01-ar-coupled-theory-20261222/runs/238c8392a9bb/`）：48 工况最大残差 `4.51e-18`、独立稠密差 `2.00e-9`、瞬态长时间极限差 `2.88e-9`、光谱积分误差 `3.38e-15`；工作台源谱积分误差 `1.39e-4`、谱重建 L1 `6.67e-5`、仪器计数 L1 `8.77e-5`、最大/峰值 `7.99e-5`；Ar III 通量闭合误差 `3.45e-13`；Ar III 截断 Ar II 保留分数由 `0.06982`（k=0）降至 `0.05893 / 0.02451 / 0.003586`（k=1e-18/1e-17/1e-16）。

边界：Ar I 原子能级/辐射分支引用公开 NIST ASD 5.12/M2 拓扑参考参数，但全部碰撞/复合速率、Ar II 结构及 EEDF 形状仍为明确理论假设；未进行 E4–E6 实验验证、未授予生产物理模型批准，`EXP-AR-v1.0.0`、层 D、`m2_eedf` 与冻结 `contract_v2.py` 状态不变。

## 9. 复现与验收

```powershell
.venv/Scripts/python.exe scripts/run_atm01_coupled_theory.py
.venv/Scripts/python.exe scripts/run_atm02_eedf_time_resolved.py
.venv/Scripts/python.exe scripts/run_atm02r_model_fusion.py
.venv/Scripts/python.exe -m pytest tests/test_atm01_ar_coupled_theory.py tests/test_atm02_eedf_theory.py tests/test_atm02r_fusion.py tests/test_v013a_coupled_cr_workbench.py -q
.venv/Scripts/python.exe -m ruff check .
.venv/Scripts/python.exe -m mypy src backend
.venv/Scripts/python.exe docs/textbook/verify_textbook.py
```

本轮融合产物：`reports/atm02r-ar-model-fusion-20261222/runs/4855ddb3f2f3/`（配置、对齐数据集、修正布居/光谱、TBR 配对与模式表、中性退化/电荷耦合/M2 对齐/EEDF 对照、逐状态/逐谱线数值可信度 CSV、校验摘要与 5 组 PNG/PDF/SVG 图谱）。

本轮完成后直接进入 ATM-03 理论光谱批量数据集与合成参数反演阶段，不再继续扩大工程收口范围。

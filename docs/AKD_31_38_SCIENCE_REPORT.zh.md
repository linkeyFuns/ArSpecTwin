# AKD-31—AKD-38 Ar CR-Full v1.0 科学收敛与诊断能力验证报告

> **阶段目标修订（当前）**：本阶段收敛目标收束为 **Ar I（中性原子）与 Ar II（一价离子）** 的能级集、布居、可见/近红外诊断线和绝对辐射可信度。Ar III 不再作为独立收敛目标，仅作为 Ar II 电离的上边界/闭合边界与适用域限制保留；Ar IV 及以上电荷态不纳入本阶段收敛工作，仅保留已完成的情景边界检查作为限制证据。

日期：2026-12-24。分支：`codex/ar-cr-full-v1-research`，基线提交 `cae60f9`（PR #59 head）。本阶段权威本地运行：`3846f97df43f`（`outputs/akd01-akd07/runs/akd38-3846f97df43f/`，不入库）；基线 AKD-24—30 结果仍保留在 `69d6a7cb38a7`，未覆盖旧结果。跟踪摘要：[AKD_31_38_SCIENCE_SUMMARY.json](AKD_31_38_SCIENCE_SUMMARY.json)。全部为 E2/E3 理论/合成研究，`research_only=true`、`production_admission=false`；未修改生产物理公式、门禁、冻结契约；无 E4–E6 或实验标定声明；本阶段改动尚未完成独立只读科学审查。

## 1. AKD-31 绝对辐射积分与数值守恒（P0）

**问题定位**：旧 AKD-29 的 `0.001804 W m^-2 sr^-1` 不是谱线辐亮度定义错误，而是把自然宽度仅约 `1e-14 m` 的本征窄线直接采样到 `0.05 nm` 粗网格后丢失了绝大部分峰面积；单线解析核对于 434.93 nm 为 `0.002393 W m^-2 sr^-1`，98 条可见/近红外线解析积分总和为 `0.0119400127408 W m^-2 sr^-1`，并非矛盾。

**核对结果**：
- 逐线核对 `n_u`、`A_ul`、光子能量 `h c / lambda`、光程 `0.05 m` 与 `4 pi` 立体角，重算的 98 条线积分能量辐亮度与旧线表最大相对差为 `0.0`；解析总能量辐亮度 `0.0119400127408 W m^-2 sr^-1`，解析总光子辐亮度 `2.7850e16 photons m^-2 sr^-1 s^-1`。
- 旧粗网格 `0.05 nm` 积分相对解析总和误差 `84.89%`（`0.001804 / 0.011940`），并且卷积前后复核面积守恒只相对粗网格自身守恒，掩盖了本征峰面积遗漏。
- 将物理展宽（Doppler + 碰撞/Stark + 自然展宽）与 Gaussian 仪器线形（FWHM `0.1 nm`）解析合成 Voigt 后，在 `0.01 nm` 细网格上离散积分：能量相对误差 `1.03e-8`，光子相对误差 `7.93e-9`，`0.05 nm` 修正网格误差 `4.77e-7`，均满足理想合成目标 `<= 1e-6`。
- 理想 Voigt 混合线合成案例在 `0.01 nm` 网格最大相对误差 `4.37e-7`；仪器卷积单线 `1.27e-7`；粗网格 `0.05 nm` 对窄本征线相对误差 `99.94%`，定量展示粗网格失效原因。
- 波长区间截断：可见/近红外 300–900 nm 之外的本征线未计入该波段；核心对照见 `akd31_visible_line_radiance_audit.csv`、`akd31_integration_convergence.csv`、`akd31_ideal_conservation_cases.csv` 与图 [fig_akd31_integration_convergence.png](../../outputs/akd01-akd07/runs/akd38-3846f97df43f/figures/fig_akd31_integration_convergence.png)、[fig_akd31_spectrum_before_after.png](../../outputs/akd01-akd07/runs/akd38-3846f97df43f/figures/fig_akd31_spectrum_before_after.png)。

**结论**：AKD-31 数值守恒通过；旧绝对积分不可引用，修正后的绝对积分可进入后续条件性诊断研究，但必须同时携带原子数据误差预算（见 AKD-35）。

## 2. AKD-32 原子动力学数据自洽性

- 53 个目标态的 `2J+1` 简并度与 J 解析全部一致；能级排序、过程方向、电荷变化、有限非负性与网格长度检查全部通过。
- 对 552 对激发/退激发率反演能隙，所有温度点上能隙标准差最大 `1.37e-14 eV`，表明正逆速率详细平衡自洽；ADF04 与 NIST 能隙差中位 `0.3592 eV`，LXCat 与 NIST 能隙差中位 `4.23e-15 eV`。这证明转换公式与详细平衡数值一致，但 ADF04 态映射能隙仍与 NIST 目标态有系统差异，必须保留为映射不确定度。
- 129 条电离通道与 129 条 TBR 通道全部一一配对；122 条 NIST 辐射过程 A 值正值；40 对 ADF04 能量次序冲突与 40 对 NIST 无 A 跃迁均显式列出且未补零。
- 来源一致性：Puech 与 ADF07 `dere07` 基态电离全曲线比值中位 `0.829`（范围 `0.459–0.953`，`REVIEW` 保留为系统误差）；ADF07 `dere07/ca09` 中位比 `0.138`；ADF11 `scd89/acd89` 仅作为有效系数上下文，不混入态分辨 CR；无经核验的 Arnold 拟合文件，未导入或编造。
- 交付：`akd32_data_consistency_checks.csv`、`akd32_detailed_balance_audit.csv`、`akd32_process_uncertainty_matrix.csv`。

## 3. AKD-33 高影响缺失数据理论补全与排序

- 过程通量排序（2 eV 参考，`W` 前 5 组）：Ar II ADF04 激发 `3.43e21`、Ar II ADF04 退激发 `3.41e21`、Ar III ADF04 激发 `7.74e19`、Ar III ADF04 退激发 `7.74e19`、Ar II 辐射 `1.50e19 m^-3 s^-1`，说明 ADF04 电子碰撞转换是当前模型通量最大来源。
- 块灵敏度（±20%/±50% 块扰动）：Ar II ADF04 激发/退激发使 top-8 线最大变化 `20.1%`、关键线 `20.0%`；Ar I ADF07 基态电离变化使 Ar III 分数在低半值下从 `0.0418` 降至 `0.0385`、更高值升至 `0.0444`；RR/DR 使关键线最大变化 `32.8%`，Ar III 分数变化范围约 `0.0328–0.0555`；Ar II 4D/4F ADF07 电离主要影响 Ar III 分数而非 top-8 线。
- **FAC 激发态电离补算**：使用本地 WSL FAC 1.1.5/pfac 对 Ar I、Ar II 重新生成含全部初态组态的 `.cir` 表（`outputs/akd01-akd07/fac/akd33/`，deck [akd33_pfac_excited_ion.py](../../scripts/fac_inputs/akd33_pfac_excited_ion.py)）。Ar I 基态、4s 四个目标态与 Ar II 基态可按 config+2J/core 映射；比较归一化温度形状（FAC 列绝对单位未核验，不能直接并入）：Ar I 基态归一化比值范围 `0.457–1.267`，Ar I 4s 态 `0.746–1.273`（T02）、`0.755–1.248`（T03）、`0.785–1.163`（T04）、`0.753–1.250`（T05）；Ar II 基态 T01/T02 范围 `0.576–5.466`，在低 Te 近阈值差异较大。FAC 计算显示 Ar I 4s 态温度形状差异约 ±25%，但绝对单位/态映射未批准，未将其升格为可信数据，保留为 C 级范围。
- **RR/DR 与 ADF11**：本地无 ADF08/ADF09 低电荷态分辨表；ADF11 ACD/SCD 仅做上下文（Te=2 eV、ne=1e11 cm^-3 附近 ACD stage1 `6.75e-14 cm^3 s^-1`、stage2 `4.45e-13`；SCD stage1 `1.33e-11`、stage2 `1.64e-14`），明确未混入态分辨 CR，避免重复计数。
- 缺失 A 与 40 对能量次序冲突仍为最高影响目录缺口；未有可靠本地 A 源，继续保留情景误差预算，不伪造系数。

## 4. AKD-34 模型空间与电荷态收敛

- 嵌套 ArII 能量截断面模型（ArI/ArIII 完整）：23/27/30/32/36/53 态对应关键线最大相对变化分别为 `1.0`（存在缺失线）、`1.148`、`1.163`、`1.0`、`1.0`、`0.0`（完整 53 态）；关键 ArII 线比（480.74/434.93）在截断模型中相对完整模型变化达 `1.0`，即使保留全部 top-8 线（32 态）仍未收敛到 5% 目标。**当前 53 态上限下关键谱线尚未达到能级集收敛**，继续扩展需要人工批准的新状态身份与额外数据。
- Ar III 封闭上边界与 Ar IV 边界情景：所有总氩密度下，Ar III 分数 `>=10%` 起始 Te 为 `2.25 eV`，`>=50%` 起始 `2.5 eV`；`<10%` 的适用上限为 `Te <= 2.0 eV`。新增情景使用 OPEN-ADAS ADF07 `dere07/ca09` selection-3（Ar III→Ar IV）全曲线与 ADF11 `acd89` stage-3 有效复合系数构造单个集总 Ar IV 基态边界（仅情景、绝对单位/阶段约定未批准、未混入基线以避免重复计数；不额外加入 TBR）：
  - `Te <= 2.25 eV`：Ar IV 分数数值上为 0（与封闭边界结果一致）；
  - `Te = 3.0 eV`：`dere07` Ar IV 分数 `0.45%`，Ar III 分数相对变化 `0.45%`；
  - `Te = 4.0 eV`：`dere07/ca09` Ar IV 分数 `4.73%/10.50%`，关键 Ar III 线变化约 `4.7%/10.5%`；
  - `Te = 4.5 eV`：`dere07/ca09` Ar IV 分数 `9.63%/16.37%`，关键 Ar III 线变化约 `9.6%/16.4%`。
  该情景定量支持 `Te <= 2.0–2.5 eV` 为当前 Ar III 封闭边界的保守适用域；高 Te 必须引入 Ar IV 态/复合数据后再解释。
- 两能级解析对照：解析稳态解与仓库 `assemble_rate_matrix`/`solve_population` 数值解在 `ne=1e12–1e23 m^-3` 的相对差最大 `2.2e-16`；低密度趋近电晕极限，高密度趋近 LTE 极限；明确给定 Te 下粒子平衡不等于完整能量平衡。
- 交付：`akd34_level_convergence.csv`、`akd34_charge_fraction_phase.csv`、`akd34_analytic_limit_checks.csv` 与 [fig_akd34_level_convergence_phase.png](../../outputs/akd01-akd07/runs/akd38-3846f97df43f/figures/fig_akd34_level_convergence_phase.png)。

## 5. AKD-35 基准与不确定性传播

- 80 次相关抽样（源块共享因子 + 保持详细平衡的激发/退激发对级因子 + 电离与其配对 TBR 同因子 + 辐射 A 因子）：2 eV Ar I/II/III 分数区间分别为 `0.158–0.562`、`0.405–0.751`、`0.0168–0.128`；关键 ArII 线比 480.74/434.93 基线 `0.5564`，95% 区间 `0.4557–0.6819`（相对半宽 22.5%）；ArI 811.75/750.59 基线 `1.5457`，区间 `1.1389–2.4475`（58.3%）。
- 误差贡献排序：Ar III 分数受 RR/DR C 级假设（相对变化可达 130% 低值/62% 高值）与 Ar II ADF07 电离（76%/40%）主导；线比主要受对级激发/退激发相对不确定度控制，说明绝对辐射和诊断线比的数据置信度必须分开报告。
- 基准边界：Ar I 仅能核对 NIST 真空波长与模型趋势，无合法本地实验绝对强度；Ar II 480.74 nm 与 NIST 观测 `480.73635 nm` 一致，487.99 nm 不在当前选中态集合，不能假装完成该线基准；Ar III 仅与电离/辐射积分理论内部对照；全部 E3。
- 交付：`akd35_uncertainty_samples.csv`、`akd35_uncertainty_summary.csv`、`akd35_uncertainty_tornado.csv` 与 [fig_akd35_uncertainty_tornado.png](../../outputs/akd01-akd07/runs/akd38-3846f97df43f/figures/fig_akd35_uncertainty_tornado.png)。

## 6. AKD-36 仪器感知光谱正演

- 统一链路复用现有 Voigt/物理展宽与 `voigt_profile` 接口，从修正后的能级布居到本征线表、仪器响应和探测器采样；所有仪器参数明确为理论/模拟假设，不称为实验校准。
- **理想参考**：0.01 nm 网格，能量/光子积分相对解析总和误差 `1.03e-8` / `7.93e-9`。
- **虚拟阵列光谱仪**：1024 像素、400–900 nm、像素宽 `0.488 nm`、Gaussian ILSF FWHM `0.25 nm`、线性 throughput `0.8–0.6`、Poisson 噪声、理论归一化总信号 20000 counts，积分能量与带内 throughput 参考差 `3.70e-6`；采样总计数 19893。
- **扫描单色仪**：400–900 nm、步长 `0.01 nm`、狭缝 FWHM `0.08 nm`、dwell `0.1 s`、throughput `0.6`，积分谱与带内解析参考差 `2.74e-8`；明确 0.01 nm 步长已解析 0.08 nm 线形。
- **HiPIMS 时间门控能力**：复用分段 CR 瞬态传播（含投影前误差记录），在 `1e-6 / 1e-3 / 1.0 s` 门时刻 Ar I 分数为 `0.9999995 / 0.99951 / 0.6567`，线表随门时刻输出；仅为理论时间门能力，不涉及真实 HiPIMS 仪器触发/标定。
- 交付：`akd36_array_spectrometer_pixels.csv`、`akd36_scanning_monochromator.csv`、`akd36_hipims_time_gate_lines.csv`。

## 7. AKD-37 可辨识性与诊断极限

- 参数网格：7 个 Te（1.0–4.0 eV） × 5 个 ne（1e16–1e18 m^-3），固定总氩 `1e18 m^-3`；13 条可见/近红外 ArI/ArII 诊断线；阵列观测 1024 像素、FWHM 0.25 nm、总信号 10000 counts、Poisson+背景+读出噪声。绝对光谱含幅度 nuisance 参数，归一化光谱与线比消除幅度。
- **能力图**：35 点中 `25` 个可辨识、`10` 个弱可辨识（3.5–4.0 eV Ar III 主导区）、`0` 个基线不可辨识；2 eV/1e17 归一化谱 Fisher 相对 `1 sigma`：`sigma(lnTe)=3.59e-3`、`sigma(lnNe)=4.22e-2`。绝对光谱因幅度-电子密度简并，`sigma(lnNe)` 可达 `93` 量级，说明绝对强度单独反演不能区分增益与 ne；归一化/线比可显著解除该简并。
- **仪器与模型误差竞争**：35 点中 `20` 个为模型误差主导、`15` 个为仪器误差主导；加入 AKD-35 传播的原子数据模型误差底后，2 eV 的 `sigma(lnTe)` 由 `0.00359` 退化为 `0.0116`，`sigma(lnNe)` 由 `0.0422` 退化为 `0.1145`（约 2.7–3.2 倍）。仪器参数扫描（FWHM 0.05–0.5 nm、总计数 100–1e5）显示分辨率影响较小，低计数是主要限制：`100 counts` 时 2 eV 已不可辨识，3.5 eV、`100/1000 counts` 为不可辨识；18 个仪器变体为 `13` 可辨识、`5` 弱、`3` 不可辨识。
- **观测方案对照**：归一化全谱在 2 eV 的 Fisher `sigma(lnTe/lnNe)=0.00359/0.0422`；绝对光谱因强度增益-密度简并，`sigma(lnNe)` 可达 `93` 量级；仅使用最强线为参考的线比方案（5% 相对噪声）在 2 eV 给出 `sigma(lnTe)=0.00154`，但 `sigma(lnNe)=12.77`，表明单纯线比不能独立约束 ne。多时间窗方案（1 s 瞬态门 + 稳态门两组 13 线观测量）35 个网格点全部可辨识，中位 `sigma(lnTe)=0.00148`、`sigma(lnNe)=0.0174`，相对单稳态归一化谱进一步改善约 2–3 倍，但仍是模型误差主导的条件能力。
- **线组合**：贪心选择前 8 条线：ArI 811.75、ArII 484.92（T26->T09）、ArI 751.67、ArI 810.59、ArI 842.70、ArI 750.59、ArI 763.72、ArII 493.46；多线优于单一比值，但前 8 条仍以 Ar I 为主，说明在 Ar II 弱辐射区增加 Ar II 线可改善对高 Te 的约束。
- **剖面似然与非线性反演（模型失配）**：用扰动后的原子速率模型生成真实谱（非基线模型）再用基线模型反演，2 eV 处 `ln(Te)` 剖面似然最小在 ΔlnTe≈0，偏移 ±0.05 时 Δχ²≈0.31/0.94，±0.2 时 7.57/9.25；18 次非线性反演全部收敛，平均绝对偏差 `lnTe=0.0067`、`lnNe=0.145`，95% 线性化区间覆盖率 `Te=0.611`、`Ne=0.056`，明显欠覆盖，表明**原子数据模型失配会主导误差并破坏基于 Fisher 的置信区间**。
- 交付：`akd37_parameter_grid_lines.csv`、`akd37_diagnostic_capability_map.csv`、`akd37_instrument_variants.csv`、`akd37_line_ratio_summary.csv`、`akd37_line_combinations.csv`、`akd37_nonlinear_inversion.csv`、`akd37_profile_likelihood.csv` 与 [fig_akd37_diagnostic_capability_map.png](../../outputs/akd01-akd07/runs/akd38-3846f97df43f/figures/fig_akd37_diagnostic_capability_map.png)、[fig_akd37_profile_likelihood.png](../../outputs/akd01-akd07/runs/akd38-3846f97df43f/figures/fig_akd37_profile_likelihood.png)。

## 8. AKD-38 汇报、测试与未解决问题

### 8.1 回答本阶段核心问题

1. **绝对强度可核算**：旧 AKD-29 积分不一致已定位为窄线粗网格欠采样；解析线表总和、细网格离散积分与仪器卷积误差均闭合到 `<=1e-6` 理想目标（真实模型 `1.03e-8`）。但绝对强度的物理可信度受原子数据误差强烈限制。
2. **能级扩展稳定性不足（当前目标 Ar I/Ar II）**：在 53 态上限下 Ar I/Ar II 关键线与关键线比尚未收敛；Ar III 仅作为 Ar II 电离上边界，其分数在 `Te >= 2.25 eV` 起超过 10%，因此 Ar III 高 Te 仅作边界/适用域限制，不纳入高价态收敛目标。
3. **主要原子数据误差**：RR/DR C 级假设、Ar II ADF07 电离与 ADF04 激发/退激发相对通道不确定度主导 Ar III 分数和关键线比；Puech/ADF07/ ca09 差异与缺失 A 仍是主要系统误差。
4. **条件性诊断能力**：在给定 53 态、固定总密度、13 条线、10000 总计数阵列观测下，2 eV 附近 Te/ne 可辨识，且模型误差主导；低信号或高 Te Ar III 主导区不可辨识；非线性模型失配反演显示线性 Fisher 区间严重欠覆盖，不能给出普适诊断极限。
5. **未验证假设**：Ar I/Ar II 态映射与 A 值、Ar II→Ar III 上边界/Ar III 闭合、C 级电离/复合、ADF/NIST 能隙差、缺失 A 与次序冲突、FAC 绝对单位、无实验 E4–E6 等仍是约束结论的前提；高价 Ar IV 仅在情景边界中作为限制说明。

### 8.2 数字与可复现证据

- 计算脚本：[akd31_radiative_integration.py](../../scripts/akd31_radiative_integration.py)、[run_akd31_38_science_convergence.py](../../scripts/run_akd31_38_science_convergence.py)、[akd33_pfac_excited_ion.py](../../scripts/fac_inputs/akd33_pfac_excited_ion.py)。
- 跟踪摘要与图表目录：[AKD_31_38_SCIENCE_SUMMARY.json](AKD_31_38_SCIENCE_SUMMARY.json)；本地完整输出 `outputs/akd01-akd07/runs/akd38-3846f97df43f/`；6 幅 v2 风格图（SVG/PDF/PNG）均在 `figures/` 并记录哈希。
- 测试：`tests/test_akd31_radiative_integration.py`、`tests/test_akd31_38_science.py` 与 AKD-24..30 回归共 12 passed；Ruff 全库通过；mypy 506 文件无问题；`arspectwin.verify` 通过（后端 43 passed、前端 lint 0 警告/0 错误并 build 成功）；教材/GFM 检查 PASSED；冻结 `contract_v2.py` blob 保持 `7a450905fba892d1a7f920458a69256384c46160`。
- 旧结果保留：AKD-24—30 的 `akd23-69d6a7cb38a7` 与旧 `akd29_synthetic_spectrum.csv` 未被覆盖；新旧光谱对照见 AKD-31 图与差异分析。

### 8.3 下一阶段剩余问题清单（阶段目标：Ar I + Ar II 收敛）

- **Ar I（中性原子）收敛**：为 Ar I 15 态（特别是亚稳态/4s/4p 态）补齐经批准的状态分辨电离、逐级激发/退激发与电子淬灭数据；核对 Puech/NGFSRDW 与 ADF07/Puech 基态电离差异，确定 Ar I 可见/近红外线（如 811.75、750.59、763.72、842.70 nm 等）的波长、A 值、级联和临界布居不确定度。
- **Ar II（一价离子）收敛**：为 Ar II 33 个候选态补齐激发/退激发、4D/4F 等激发态电离与 Ar II→Ar I 辐射/双电子复合/级联数据；用 FAC 与独立理论/文献交叉核对 Ar II 主要可见/近红外诊断线（434.93、480.74、442.72、473.72 nm 等）及 480.60/487.99 nm 经典线的目标态映射、A 值与能量差。
- **Ar II 上边界（Ar III）处理**：Ar III 仅作为 Ar II 电离的闭合边界/损失项和适用域限制，不作为独立收敛目标；在当前 53 态模型下对 Ar III 分数 `>=10%` 的 `Te > 2.0 eV` 只给条件性结论。Ar IV 及以上不再投入收敛工作，仅保留 4.0–4.5 eV 情景检查作为高 Te 失效边界说明。
- **Ar I/Ar II 能级集收敛**：在 Ar I 和 Ar II 内部（不扩展高价态）构造嵌套能级集，逐层检查关键 Ar I/Ar II 可见/近红外线比、绝对辐射与布居收敛；当前 53 态上限未收敛，需补齐影响最大的 Ar I/II 高激发态与亚稳态数据后再判定。
- **数据缺口与误差预算**：优先补齐影响 Ar I/Ar II 主导布居与诊断线的 40 对无 A 跃迁和 NIST/ADF 能量次序冲突；对 Ar I/Ar II 关键通道开展 FAC/独立理论交叉并以相关抽样传播到 Ar I/II 离子分数和 Ar I/II 诊断线比，明确模型误差主导区。
- **诊断与实验验证**：围绕 Ar I/Ar II 可见/近红外诊断线建立绝对/归一化/线比/多时间窗观测方案的能力图与模型失配反演；在 `Te <= 2.0 eV`（Ar III 影响受控）范围内优先推进，取得 E4–E6 实验仪器/放电验证前不做普适诊断极限或生产化声明。
- 完成固定提交的全新只读独立科学审查，审查报告须绑定实际 commit 与 run ID；本轮脚本不自动将审查状态标为完成。

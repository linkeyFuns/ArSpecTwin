# AKD-47—AKD-56 Ar I / Ar II CR 物理闭环专项报告

日期：2026-12-24。分支：`codex/ar-cr-full-v1-research`。权威本地运行：`183e3132f734`（`outputs/akd01-akd07/runs/akd47-183e3132f734/`，不入库）。跟踪摘要：[AKD_47_56_UNIFIED_CLOSURE_SUMMARY.json](AKD_47_56_UNIFIED_CLOSURE_SUMMARY.json)。统一模型模块：[ar_i_ii_cr_model.py](../scripts/ar_i_ii_cr_model.py)。全部为 E2/E3 研究模型，`production_admission=false`；未改生产/冻结契约；独立审查 pending；无 E4–E6 实验宣称。

## 1. Ar I / Ar II 完整动力学机制（AKD-47）

机制图：[fig_akd47_mechanism_diagram.png](../../outputs/akd01-akd07/runs/akd47-183e3132f734/figures/fig_akd47_mechanism_diagram.png)（SVG/PDF 同目录）。

- 主体为 Ar I（15 态：基态、4s 四态、4p 十态）与 Ar II（33 个研究候选态），Ar III（5 态）仅作为 Ar II 电离损失与逆向复合的闭合边界。
- 过程覆盖按参考工况 2 eV 通量排序，而非按条目数：Ar II ADF04 激发/退激发（488+488 条，各占通量约 48.9%/48.6%，C 级）、Ar III 边界 ADF04 激发/退激发（各 10 条，各约 1.10%，C 级）、Ar II 辐射（82 条，B 级，0.21%）、Ar I LXCat 激发/退激发（108 条，B 级）、Ar I 辐射（31 条）、Ar I 基态 ADF07 电离（2 条），以及 C 级 Ar I/Ar II 激发态电离、配对 TBR、RR/DR 与 40+40 显式缺失/冲突项。
- 过程覆盖矩阵：`akd47_process_coverage_matrix.csv`（含每类过程数、等级、参考通量/份额、温区、单位、优先级与未解决状态）。高优先级不确定性已明确：Ar II→Ar I 复合阻断项、Ar II 4D/4F 电离 82.4% 通量、Ar I 4s/4p 激发态电离 C 级/候选。

## 2. 原子数据补全前后的质量变化（AKD-48/49/50）

### 2.1 Ar II→Ar I 复合双轨（AKD-48）

- 有效系数参考路线：3 阶段（Ar I/Ar II/ArIII）ADF11 SCD/ACD 有效系数模型（stage1/2）；显式态分辨路线：统一 53 态模型（ATM-01 候选基线与 ADF11 Te 校准候选）。
- 同口径 2 eV、ne=1e17、总氩=1e18 对比：
  - ADF11 有效阶段路线：Ar I/II/III = `0.00464 / 0.95312 / 0.04224`；
  - 显式 ATM-01 候选：`0.34709 / 0.61111 / 0.04180`；
  - 显式 ADF11 Te 校准候选：`0.01132 / 0.82047 / 0.16821`（保持 TBR 配对，仅整体缩放 C 级 RR/DR；非真实态分辨 DR 数据）。
- 结论：两条路线仍未一致，不能通过倍率拟合宣称复合已验证；ADF11 有效系数不能拆为逐态；低电荷态分辨 RR/DR/级联仍是数据闭环首要缺口。
- 交付：`akd48_dual_route_comparison.csv`。

### 2.2 电离数据核验（AKD-49）

- Ar II 基态电离 / SCD stage2 = `0.758`；布居加权总有效 / SCD stage2 = `4.63`，其中 ADF07 4D/4F 占通量 82.4%；FAC 标定/ADF07 在 2 eV 比 0.569–0.611、1–4.5 eV 形状比 0.265–1.743（独立理论支持大量级但不支持现有精确形状）。
- Ar I 4s/亚稳态：FAC 以 ADF07 基态标定后比 profile C 高约 66–146 倍；参考 2 eV 下基线亚稳态电离通量占 Ar I 总电离约 `7.2e-5`，FAC 校准后约 `6.1e-3`；若亚稳态布居升高 10/100/1000 倍，FAC 通量份额升至 `5.7% / 37.9% / 85.9%`，说明高亚稳态工况必须更新该通道。
- 交付：`akd49_ionization_audit.csv`。

### 2.3 能级与辐射网络（AKD-50）

- Ar II 480.60 nm air ↔ 真空 480.7364 nm ↔ `ArII:T24->T08`（NIST A=7.80e7）闭合。
- Ar II 487.99 nm air ↔ 真空 488.1226 nm，A=8.23e7；ADF04 重复 4p 2D*5/2 候选 index35（A=8.79e7、Upsilon≈34.4）与 index49（A=4.26e5）经 E1 证据仲裁选择 index35 为研究候选 `ArII:T34`，拒绝 index49；54 态情景给出 2 eV 488.12/480.74=`0.409`、488.12 nm 辐亮度 `5.14e-4 W m^-2 sr^-1`，待人工批准，不写入基线。
- 40 对无 A NIST 对与 40 对 ADF/NIST 能量排序冲突保留为显式缺失/情景，不补零、不伪造。
- 交付：`akd50_structure_network_audit.csv`。

## 3. 方程自洽、边界工作域与不确定性（AKD-51/52/53）

- **AKD-51 自洽**：4 个 Te 稳态固定 ne 残差最大 `<3.4e-19`、总密度误差 `<1e-15`、布居非负；552 对详细平衡反演能隙标准差 ≤`1.37e-14 eV`（ADF/NIST 能隙中位差 0.359 eV 保留为系统不确定度）；独立两能级 Boltzmann 检查 ne=1e26 相对误差 `5.3e-5`（有限辐射衰减修正），独立合成 Saha 检查相对误差 `2.0e-9`；辐射 A 扰动同时作用于速率矩阵与发射线表（双倍 A 测试精确 1:1）。
- **AKD-52 工作域**：旧固定 `Te≤2 eV` 边界随复合情景改变；在当前扫描（ne=1e17、总氩=1e18）下 ArIII<10% 的最大 Te：基线显式 `2.0 eV`、ADF11 校准复合 `1.75 eV`、FAC 4D/4F `2.0 eV`。因此未来应报告 `Te/ne/总氩/复合与电离数据情景` 共同条件，而非沿袭单一 Te 边界；ArIII 分数在 ADF11 校准 2 eV 达 16.8%，不能在旧边界下宣称可忽略。图：[fig_akd52_working_domain.png](../../outputs/akd01-akd07/runs/akd47-183e3132f734/figures/fig_akd52_working_domain.png)。
- **AKD-53 修复后不确定性**：恢复共享源块 + 逐跃迁对扰动；逐线辐射 A 因子同时作用于速率和发射；电离/TBR 成对；RR/DR 按不同电荷/机制使用独立因子；4D4F 因子以配对同随机数与旧模型比较（4D4F 区间 `[0.5689,1.0]`，2 eV）。
  - 2 eV 修正区间：Ar I 分数 `[0.1538,0.5458]`（半宽 `0.573`，AKD-35 `0.618`）；Ar II `[0.4249,0.7870]`（`0.305`，原 `0.337`）；Ar III `[0.0141,0.0907]`（`1.170`，原 `2.067`）；
  - Ar II 线比 480.74/434.93 `[0.4648,0.6802]`（半宽 `0.223`，原 `0.225`）；Ar I 811.75/750.59 `[1.1317,2.0729]`（`0.341`，原 `0.583`）；
  - 配对 4D/4F 宽度比（含/不含）ArI/ArII/ArIII 约 `1.014/0.988/0.672`，说明局部 4D/4F 因子本身不放大全局区间；ADF11/NIFS/FAC 等结构性情景仍远大于局部区间。区间为情景区间，不是实验置信区间。
- 交付：`akd51_self_consistency.csv`、`akd52_working_domain.csv`、`akd53_uncertainty_samples.csv`、`akd53_uncertainty_summary.csv`、`akd53_paired_4d4f_effect.csv`。

## 4. 能级集/时间/空间收敛（AKD-54）

- 多工况嵌套层集（Te=1.5/2.0/2.5 eV × ne=1e16/1e17）：`ArI_ground+4s_only` 43 态缺 3/6 条必需 Ar I/II 可见线，最大变化判失败；`ArII_52state_layer7`（缺 ArII:T33）在全部测试工况 6/6 关键线变化最大 `0.48%–0.50%`（低于 5% 预算）；完整 53 态变化 0。结论：关键线在当前选中态拓扑下需要 ArI 15 态与 ArII 4p 层；52/53 态差异 0.125% 仅适用于这 6 条线与固定数据，不代表完整原子模型收敛（更高激发态/2D*/2P* 仍待批准）。
- 瞬态步长收敛（2 eV、100 s）：100/200/400 步与稳态 ArI 分数相对差均 `3.0e-7`；投影前单步质量误差分别 `7.6e-8/5.0e-8/2.9e-8`，投影后守恒误差 `~1e-16`；稳态极限与预投影漂移均已显式记录。
- 交付：`akd54_level_convergence.csv`、`akd54_transient_convergence.csv`。

## 5. 统一 Ar I / Ar II CR 研究模型（AKD-55）

- 交付可独立调用模块 [ar_i_ii_cr_model.py](../scripts/ar_i_ii_cr_model.py)，类 `ArIArIICRModel` 提供：
  - `solve_steady(te_eV, ne_m3=..., total_ar_m3=..., mode="fixed_ne"|"quasineutral", ionization_scenario=..., recombination_scenario=...)`；
  - `solve_transient(te_eV, ne_m3, times_s, ...)`（分段 `expm` + 每步总量投影 + 投影前误差记录）；
  - `line_products(...)`（能量辐亮度 W m^-2 sr^-1 与光子辐亮度 photons m^-2 sr^-1 s^-1，留出统一 LOS）；
  - `spectrum_on_grid(...)`（物理展宽 + Gaussian 仪器线形卷积的连续谱，带能量/光子谱密度）；
  - 场景显式分离：`explicit_atm01_candidate`、`adf11_te_calibrated_candidate`、`baseline_fac_candidate`、`fac_4d4f_candidate`；候选数据与基线不混算。
- 参考演示（2 eV、ne=1e17、总氩=1e18，见 `akd55_unified_model_demo.json`）：
  - 固定 ne 显式候选：`0.34709/0.61111/0.04180`；
  - 固定 ne ADF11 复合校准候选：`0.01132/0.82047/0.16821`；
  - 固定 ne FAC 4D/4F：`0.35104/0.61807/0.03088`；
  - 自洽准中性：`0.34692/0.61082/0.04227`，ne=`6.9535e17 m^-3`；
  - 300–900 nm 合成谱（12001 点、0.1 nm FWHM）：98 条可见/近红外线，积分能量辐亮度 `0.011940007` vs 解析线和 `0.011940013 W m^-2 sr^-1`（相对差 `4.77e-7`）。
- 统一模型不把缺失数据静默替换；候选状态（如 `ArII:T34`）与 CAP 数据不在默认基线中，需显式人工批准或情景选择。

## 6. 独立验证矩阵与闭环状态（AKD-56）

- `akd56_validation_matrix.csv` 共 14 项：7 项 PASS（Boltzmann/Saha 独立解析、稳态残差/守恒、详细平衡、绝对光谱积分、辐射 A 一致性、瞬态步长、等等），1 项 FAIL/CONDITIONAL（嵌套层集：截断层缺线，完整模型收敛不宣称），其余为 OPEN_DISAGREEMENT（ADF11 有效路线 vs 显式复合路线）、PARTIAL_THEORY（4D/4F FAC 与 ADF07）、CONDITIONAL（工作域/物理可信度）、OPEN（E4–E6）与 OPEN_PENDING（独立审查）。
- 闭环状态严格分层：
  - **数学/数值闭环：CLOSED**（统一模型稳态/QN/瞬态/光谱接口与解析极限、守恒、残差、步长收敛在测试范围通过）；
  - **数据闭环：NOT CLOSED**（缺低电荷态分辨 Ar II→Ar I RR/DR/级联与完整 Ar I 4s/4p、ArII 4D/4F 电离绝对数据；ADF11 有效路线与显式路线不一致）；
  - **物理可信度：CONDITIONAL**（适用域依赖 Te/ne/总氩与复合/电离数据情景；绝对布居/绝对强度由复合尺度与 4D/4F 不确定度主导；ArII 480.74/434.93 等共享下态线比相对稳健）；
  - **实验验证：OPEN**（无合法 E4–E6 实验数据）；
  - **独立审查：OPEN_PENDING**（须绑定实际 commit/run ID，脚本不自动标记 reviewed）。

## 7. 仍未完成的物理过程、影响与补全路径

1. **Ar II→Ar I 低电荷 RR/DR/级联**（最高影响）：缺失态分辨数据；当前 C 级 RR/DR 比 ADF11/NIFS 高约 40–140 倍；需取得/计算 ADF08/ADF09/理论复合数据或经批准的双轨有效系数模型；禁止将 ADF11 拆成逐态或把残差称作真实 DR。
2. **Ar II 4D/4F 电离绝对率与温度形状**：占 ArII 电离通量 82.4%；FAC 与 ADF07 2 eV 差约 40%、形状数倍；需 FAC 绝对单位核验、更大组态与独立理论比较。
3. **Ar I 4s/4p 与高亚稳态工况**：FAC 校准/profile C 差 66–146 倍；高亚稳态布居下贡献可升至 5.7%–85.9%；需绝对电离数据与亚稳态输运/淬灭模型。
4. **ArII 4p 2D*/2P* 与经典 487.99 nm 线**：ADF04 重复身份需人工批准；T34 54 态情景已证明 488.12/480.74≈0.41 的诊断可见度；批准后纳入完整碰撞/A/映射。
5. **40 对无 A 与 40 对能量次序冲突**：保留显式缺失/情景；需按 Ar I/Ar II 谱线影响逐项人工仲裁。
6. **实验验证与生产准入**：无 E4–E6；所有结果仅研究模型；后续需合法独立实验/仪器标定并完成固定提交独立只读审查。

## 8. 交付物清单

- `akd47_process_coverage_matrix.csv`、`akd48_dual_route_comparison.csv`、`akd49_ionization_audit.csv`、`akd50_structure_network_audit.csv`
- `akd51_self_consistency.csv`、`akd52_working_domain.csv`、`akd53_uncertainty_samples.csv`、`akd53_uncertainty_summary.csv`、`akd53_paired_4d4f_effect.csv`
- `akd54_level_convergence.csv`、`akd54_transient_convergence.csv`、`akd55_unified_model_demo.json`、`akd56_validation_matrix.csv`
- 图：`fig_akd47_mechanism_diagram.*`、`fig_akd52_working_domain.*`
- 代码：`scripts/ar_i_ii_cr_model.py`、`scripts/run_akd47_56_unified_closure.py`

# ATM-03 盲测反演、参数/噪声扰动与新增异模型失配报告

日期：2026-12-22。分支：`codex/atm03-pilot-dataset`（基线 `main@580c15b`，前序提交 `b1488ee`）。本报告基于完整 144 工况 E3 理论光谱数据集的盲测划分开展，全部为合成/理论计算，不宣称 E4–E6、真实 EEDF 或生产模型批准；冻结 `contract_v2.py` blob 保持 `7a450905fba892d1a7f920458a69256384c46160`，`EXP-AR-v1.0.0` 保持 `PAUSED_BLOCKED`，层 D `BLOCKED`，`m2_eedf` `unreviewed`。P1-00 复核更正：EEDF 组为含中性氩密度、15/23 态拓扑、能隙与 EEDF 形状的联合失配；电荷层统计分母已修正，详见 `docs/P1_BASELINE_AND_IDENTIFIABILITY_REPORT.zh.md`。

## 1. 输入数据与运行配置

- 输入数据集：`outputs/atm03-aligned-theory-full-v0.1.0/runs/5df7a0ef05d8/`（144 工况，盲测划分 26 例：core 8、charge 9、EEDF 9；配置哈希 `b9e46062...`）。
- 研究脚本：`scripts/run_atm03_blind_robustness.py`；本地输出：`outputs/atm03-blind-robustness-v0.1.0/runs/b5c6d7e8f9a0/`（`blind_robustness_results.csv`、`blind_robustness_summary.json`、`config.snapshot.json`）。
- 实际运行命令：

```powershell
.venv/Scripts/python.exe scripts/run_atm03_blind_robustness.py --dataset-run outputs/atm03-aligned-theory-full-v0.1.0/runs/5df7a0ef05d8 --run-id b5c6d7e8f9a0 --workers 3
```

- 统一设置：自由参数为 Te 与 ne，对数变换；参数边界严格限定在动力学声明的适用域 Te `[1.0, 4.5] eV`、ne `[1.0e15, 1.0e22] m^-3`；统一初始猜测 Te=2.0 eV、ne=`1.0e18 m^-3`；`relative_solution_tolerance=1e-3`；盲测与新增异模型算例最大求值 160 次，噪声扰动 200 次；3 进程并行，35 算例总耗时 `884.05 s`。
- 观测口径：盲测 26 例使用数据集期望计数（无随机噪声）以隔离模型/反演误差；噪声扰动使用数据集合成 Poisson 采样计数种子 101/102；异模型失配使用确定性期望计数。
- 追溯说明：首轮脚本曾误用超适用域参数箱（Te 下限 0.5 eV）并在参数扰动阶段触发适用域拒绝，该失败运行本地保留为 `outputs/atm03-blind-robustness-v0.1.0/runs/a4b5c6d7e8f9/`，不计入本报告结论；本报告全部结果来自修正后的 run `b5c6d7e8f9a0`。

## 2. 盲测划分反演（全部 26 例）

### 2.1 核心对齐 23 态同模型盲测（8 例，`blind_core_same_model`）

- 3/8 收敛（`blind-core-0020/0023/0036`），收敛算例 Te/ne 相对误差最大分别 `1.09e-6` 与 `1.01e-6`，均局部满秩（有效秩 2，条件数 45–497），但引擎可靠性均为 `caution_elevated_residuals`（`clustered_residual_signs`），`engine_accepted=false`。
- 5/8 在 160 次求值预算内 `fit_budget_exhausted` 阻塞（`0000/0005/0017/0024/0042`）；其中 `0000`（Te=1 eV、ne=`1e16 m^-3`，期望总计数约 26 且暗计数约 25.6）几乎没有可辨识信号，其余为盲初值/预算路径阻塞。阻塞案例同样给出局部秩 2，但未估计参数。
- 结论：在固定盲初值（2 eV、`1e18 m^-3`）与 160 次预算下，同模型盲测仅 3/8 完成精确恢复；低信号与宽动态范围案例需要更合适的盲初值/预算策略，不能将阻塞案例当作恢复成功。

### 2.2 电荷速率敏感性盲测（9 例，`blind_charge_rate_mismatch`）

- 使用名义对齐 23 态模型拟合独立 TBR/电离倍率真值观测，属于受控跨模型盲目评估；观测绑定校验在脚本中显式绕过并标注 `cross_model_blind_rate_mismatch`。
- 7/9 收敛，2/9 阻塞（`blind-charge-0009/0026`，均 `fit_budget_exhausted`）；9/9 局部满秩（有效秩 2）。
- 全部 9 例中 7 例收敛、2 例阻塞；7 个收敛算例中 5 个的 Te/ne 相对误差均不超过 5%，2 个超出 5%：`blind-charge-0035`（Te=2.5 eV、ne=`1e18 m^-3`，ionization_scale=3、tbr_scale=10）Te 误差 `0.93%`、ne 误差 `22.29%`（低估）；`blind-charge-0016`（Te=2 eV、ne=`1e17 m^-3`，ionization_scale=3、tbr_scale=1）Te 误差 `3.1e-5`、ne 误差 `6.75%`（低估）。收敛算例最大误差为 `0.93%`（Te）与 `22.29%`（ne），中位误差为 `1.70e-7` 与 `0.40%`。
- 可靠性：7 个收敛案例均为 `caution_elevated_residuals`（残差符号聚簇），`engine_accepted=false`；2 个阻塞案例 `rejected_unreliable_diagnostic`。该层名义模型未含真值速率倍率，ne 的系统性偏差体现模型失配影响。

### 2.3 EEDF/联合失配盲测（9 例，历史分组名 `blind_eedf_shape_mismatch`）

- 使用名义对齐 23 态 Maxwellian 模型拟合公开 Ar I 15 态 EEDF 观测（包含 Maxwellian、Druyvesteyn、bi-Maxwellian 形状及双能隙口径、`1e20/1e21 m^-3` 中性氩密度），显式绕过绑定并标注 `cross_model_blind_eedf_mismatch`。该组 9 例包含 3 个 `maxwellian_reference` 样本，且真值中性氩密度 `1e20/1e21` 与拟合 `total_argon=1e18`、15/23 态拓扑/速率同时不同，属于联合失配而非单一 EEDF 形状失配。
- 9/9 收敛且局部满秩（有效秩 2），但 9/9 被可靠性审计拒绝为 `rejected_unreliable_diagnostic`，无一满足 5% 参数恢复。Te 相对误差中位数 `50%`、最大 `50%`；ne 相对误差中位数 `4.56e4`、最大 `4.16e5`；多数收敛到 Te 下边界 `1.0 eV` 或高 ne 区域。
- 拒绝原因包含 `solution_on_parameter_boundary`、`chi2_model_mismatch_exceeds_noise`、`coherent_residual_structure_mismatch`、`localized_outlier_or_unknown_blend`；`reduced_statistic` 范围约 `9.06e-6` 至 `8.16e4`（低信号案例 `0017` 统计量虽小仍因边界解被拒绝）。该结果显示公开 15 态/密度/拓扑/能隙/EEDF 联合失配下，用名义 23 态模型拟合会严重偏置参数并被失配诊断捕获，不能单一归因于 EEDF 形状。

## 3. 参数与噪声扰动

### 3.1 初始参数扰动（4 起点，`parameter_start_perturbation`）

- 代表案例 `atm03-full-core_aligned_23state-0020`（真值 Te=2.0 eV、ne=`1.9307e18 m^-3`），使用期望计数观测，四个盲初值起点：`center=(2.0 eV, 1.0e18 m^-3)`、`low-low=(1.2 eV, 1.0e17 m^-3)`、`high-high=(3.0 eV, 3.0e18 m^-3)`、`low-high=(1.2 eV, 3.0e18 m^-3)`。
- 4/4 收敛且局部满秩（有效秩 2，条件数约 497），Te/ne 相对误差最大分别 `5.06e-10` 与 `4.27e-9`，全部满足 5% 恢复；可靠性均为 `caution_elevated_residuals`（`clustered_residual_signs`），`engine_accepted=false`。说明该高信号无噪算例对初值扰动稳健，但仍受引擎严格可靠性 caution 判定约束。

### 3.2 观测噪声实现扰动（2 种子，`noise_realization_perturbation`）

- 同一代表案例使用数据集固定种子 `101` 与 `102` 的合成 Poisson 采样计数观测，初始值与盲测协议一致（2.0 eV、`1.0e18 m^-3`）。
- 种子 101：69 次求值收敛，Te/ne 相对误差 `8.30e-8` / `3.09e-4`，可靠性 `reliable_under_model_assumptions`（`engine_accepted=true`，`reduced_statistic=0.4741`），满足 5% 恢复。
- 种子 102：108 次求值收敛，Te/ne 相对误差 `1.94%` / `9.42%`，可靠性同为 `reliable_under_model_assumptions`（`engine_accepted=true`，`reduced_statistic=0.4738`），但不满足 5% 恢复。
- 结论：即使引擎在模型假设内判定可靠，不同噪声实现仍可造成约 9.4% 的 ne 偏差；残差型可靠性不等于 5% 参数精度保证，噪声实现扰动需在盲测评估中单独报告。

## 4. 新增异模型失配评估（3 例，`cross_model_extra_mismatch`）

| 算例 | 真值模型（公开 Ar I 15 态 EEDF，参考 Te=2.0 eV、ne=`1e17 m^-3`、中性氩 `1e21 m^-3`） | 估计 Te / ne | Te / ne 相对误差 | 引擎判定与拒绝原因 |
| --- | --- | --- | --- | --- |
| `cross-15state-maxwellian` | Maxwellian，`atomic_gap` | 1.0 eV / `4.5609e21` | `0.50` / `4.56e4` | `rejected_unreliable_diagnostic`；边界解、卡方失配、相干残差结构、局部异常 |
| `cross-15state-bimaxwellian` | bi-Maxwellian 等平均能量，`atomic_gap` | 1.5816 eV / `7.2955e19` | `0.2092` / `728.55` | `rejected_unreliable_diagnostic`；卡方失配、局部异常 |
| `cross-15state-gap-nominal` | Maxwellian，`nominal_threshold` | 1.0 eV / `4.5608e21` | `0.50` / `4.56e4` | `rejected_unreliable_diagnostic`；边界解、卡方失配、相干残差结构、局部异常 |

- 3/3 收敛且局部满秩，3/3 被可靠性拒绝且无一满足 5% 恢复；`reduced_statistic` 分别为 `4318.7`、`81630.0`、`4318.7`。
- 对比上一轮速率倍率失配案例（残差可靠性仍通过但 ne 低估 11.94%）可见：公开 15 态/密度/拓扑/能隙/EEDF 联合失配在残差上表现更强，能被现有可靠性诊断捕获；但 `cross-15state-maxwellian` 与 `cross-15state-gap-nominal` 收敛到 Te 下边界并造成极大 ne 偏置，不能将引擎拒绝以外的输出解释为可用参数。

## 5. 产物与边界

- 产物（本地、不入库）：`outputs/atm03-blind-robustness-v0.1.0/runs/b5c6d7e8f9a0/`；失败首轮目录 `outputs/atm03-blind-robustness-v0.1.0/runs/a4b5c6d7e8f9/` 保留作为边界修正记录。
- 全部观测/模型为 E3 合成/理论内容；盲测为 inverse-crime 或受控跨模型合成评估；公开 Ar I 15 态 EEDF 仅覆盖 Ar I，未将 Ar II Maxwellian 速率外推为任意 EEDF；未宣称 E4–E6、真实 EEDF 或生产模型批准。
- 下一步：对阻塞的 core/charge 盲测案例引入更系统的多初值/预算策略并评估收敛覆盖率；进一步比较不同中性氩密度/能隙口径的 15 态与 23 态失配；保持公开 Ar I 覆盖域与全部科学门禁不变。

# ATM-03 完整理论光谱数据集与合成参数反演报告（144 工况）

日期：2026-12-22。分支：`codex/atm03-pilot-dataset`（基线 `main@580c15b`）。本报告覆盖 E3 理论/合成完整批次与同模型/异模型合成参数反演；不宣称 E4–E6、真实 EEDF、实验标定或生产模型批准。冻结 `contract_v2.py` blob 保持 `7a450905fba892d1a7f920458a69256384c46160`，`EXP-AR-v1.0.0` 保持 `PAUSED_BLOCKED`，层 D `BLOCKED`，`m2_eedf` `unreviewed`。P1-00 复核更正：速率失配 ne 为低估约 11.94%；EEDF 对照为联合失配；模型身份记录限制见 `docs/P1_BASELINE_AND_IDENTIFIABILITY_REPORT.zh.md`。

## 1. 完整数据集配置与生成

- 配置文件：`configs/datasets/atm03_aligned_theory_full_v0.1.0.yaml`。
- 配置哈希（`verification.json`）：`sha256:b9e46062d8eba27257150deb312a453800ecd4643dba0566ca4e7991c2b1a781`。
- 生成脚本：复用 `scripts/run_atm03_pilot_dataset.py`（`load_pilot_config` 支持 `atm03-aligned-theory-*` 数据集标识）。
- 实际运行命令：

```powershell
.venv/Scripts/python.exe scripts/run_atm03_pilot_dataset.py --config configs/datasets/atm03_aligned_theory_full_v0.1.0.yaml
```

- 运行身份：`run_id=5df7a0ef05d8`；输出目录（本地、不入库）：`outputs/atm03-aligned-theory-full-v0.1.0/runs/5df7a0ef05d8/`；144 工况耗时 `142.88 s`，产物约 `71 MB`。
- EEDF 层继续限定公开 Ar I 覆盖域 `[1.5, 2.0] eV`，未放宽 `max_uncovered_probability=1e-6` 等任何覆盖阈值。

### 1.1 样本组成（144 工况）

| 层 | 工况数 | 参数网格 | 模型 |
| --- | --- | --- | --- |
| `core_aligned_23state` | 48 | Te 6 点（1–4 eV）× ne 8 点（`1e16`–`1e20 m^-3`） | 对齐 23 态 Maxwellian 参数化模型，detailed-balance TBR |
| `charge_rate_sensitivity_independent_tbr` | 48 | Te 4 点 × ne 2 点 × `ionization_scale` 3 点 × 独立 `tbr_scale` 2 点 | 对齐 23 态，显式 `tbr_mode=independent_scale` |
| `eedf_shape_public_ar1` | 48 | 3 种 EEDF 形状 × 参考 Te 2 点（1.5/2.0 eV）× ne 2 点 × 能隙口径 2 点 × 中性氩密度 2 点（`1e20/1e21 m^-3`） | 公开 Ar I 15 态 EEDF（仅 Ar I） |

- 确定性 60/20/20 随机哈希划分：`train=96`、`validation=22`、`blind=26`，互不交叠并覆盖全部 144 个唯一 `sample_id`。
- 所有样本共享统一仪器配置：128 像素、300–950 nm、ILSF FWHM 0.15 nm、曝光 1 s；合成 Poisson 噪声种子 101 与 102。

### 1.2 数值可信度与统计

`verification.json` 实测：

- 状态记录 `2928` 行：可信 `2299`、不可判定 `629`；谱线记录 `4944` 行：可信 `3907`、不可判定 `1037`；全部不可判定行保留并标记 `label_mask=false`，不进入监督目标。
- 各层工况数 `48/48/48`；72→144 扩展未改变可信过滤、掩码、划分与门禁规则。
- 最大稳态相对残差 `4.53e-18`，最大守恒相对误差 `7.68e-16`；可信标签与掩码一致性、样本 ID 唯一性、划分不交叠完整性检查均通过。
- 对齐 23 态数据集身份 `sha256:f688f76a195ba25e717cb1af068e251f5ca8a9b41de218e25c0038affc9cf3c3`（仅首个 aligned 样本/基线假设下记录的完整模型身份；电荷敏感性层因倍率改变具有不同身份，见 P1 基线审计报告）；EEDF 层记录 12 个公开 Ar I 源绑定。
- 证据边界：`evidence_level=E3`、`experimental_validation=false`、`production_model_release=not_released`、`partial_run=false`。

### 1.3 产物结构

`sample_index.csv` · `populations.csv` · `line_radiances.csv` · `credibility_mask.csv` · `spectra.npz`（68 MB，aligned 96×对应混合/Ar I/Ar II 光谱与 EEDF 48 条光谱）· `instrument_observations.npz` · `config.snapshot.json` · `verification.json` · `summary.json`。

## 2. 同模型/异模型合成参数反演

- 脚本：`scripts/run_atm03_inversion_study.py`。
- 实际运行命令：

```powershell
.venv/Scripts/python.exe scripts/run_atm03_inversion_study.py --dataset-run outputs/atm03-aligned-theory-full-v0.1.0/runs/5df7a0ef05d8 --run-id f3a4b5c6d7e8
```

- 运行身份：`run_id=f3a4b5c6d7e8`；本地输出目录：`outputs/atm03-inversion-study-v0.1.0/runs/f3a4b5c6d7e8/`；产物 `inversion_results.csv`、`inversion_summary.json`、`config.snapshot.json`。
- 统一设置：自由参数 `electron_temperature_eV` 与 `electron_density_m3`，均使用对数变换；边界 Te `[1.5, 4.0] eV`、ne `[5e16, 1e18] m^-3`；最大求值 `120`；`relative_solution_tolerance=1e-3`；全部观测为 E3 合成期望计数（Poisson 方差），未加入随机观测噪声。

### 2.1 同模型恢复（4 工况，inverse-crime 合成闭环）

同模型路径复用 `solve_coupled_cr_inversion`，强制观测 provenance 与拟合模型/仪器身份绑定；验证范围仅 `same_model_synthetic_cycle`。

| 算例 | 真值 Te / ne | 初始 Te / ne | 状态 / 求值 | 估计 Te / ne | Te / ne 相对误差 | 局部秩 / 条件数 | 引擎可靠性 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `same-te2-neLow` | 2.0 eV / `1.3895e17` | 1.7 eV / `9.7265e16` | converged / 44 | 2.00000000018 / `1.38949999897e17` | `8.97e-11` / `7.45e-10` | 2 / 612.76 | `caution_elevated_residuals` |
| `same-te2-neHigh` | 2.0 eV / `5.1795e17` | 1.7 eV / `3.62565e17` | converged / 66 | 2.00000000009 / `5.17949999802e17` | `4.36e-11` / `3.81e-10` | 2 / 585.20 | `caution_elevated_residuals` |
| `same-te3-neLow` | 3.0 eV / `1.3895e17` | 2.55 eV / `9.7265e16` | converged / 47 | 2.99999999242 / `1.38950000333e17` | `2.53e-09` / `2.40e-09` | 2 / 50.01 | `caution_elevated_residuals` |
| `same-te3-neHigh` | 3.0 eV / `5.1795e17` | 2.55 eV / `3.62565e17` | converged / 33 | 3.00000000121 / `5.17949999802e17` | `4.04e-10` / `3.82e-10` | 2 / 49.20 | `caution_elevated_residuals` |

- 四个算例均在预算内收敛且局部满秩（数据有效秩 2），最大 Te/ne 相对误差分别为 `2.53e-9` 与 `2.40e-9`；但引擎的 `accepted` 均为 `false`，因为可靠性审计给出 `caution_elevated_residuals`，具体 caution 为 `clustered_residual_signs`（`reduced_statistic` 介于 `1.19e-19` 与 `1.08e-15`，无 rejection 原因）。报告保留该严格判定，不将精确恢复表述为引擎已接受或真实实验验证。
- 该路径为同模型 inverse-crime 合成闭环，只能说明优化器/实现与合成数据自洽，不构成独立验证。

### 2.2 异模型合成失配（2 工况）

异模型路径明确绕过 `validate_coupled_cr_observation_binding`，采用 `make_coupled_cr_inference_problem`、`BoundInferenceProblem` 与 `solve_inference_problem` 组合，并在结果中标记 `validation_scope=cross_model_synthetic_mismatch`；仅用于受控合成失配诊断，不冒充同模型闭环或观测绑定验证。

| 算例 | 真值模型 → 拟合模型 | 真值 Te / ne | 状态 / 求值 | 估计 Te / ne | Te / ne 相对误差 | 局部秩 / 条件数 | 可靠性判定 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `cross-rate-independent-tbr` | 对齐 23 态（`ionization_scale=3.0`、`stepwise_ionization_scale=3.0`、`independent_scale`、`tbr_scale=10.0`）→ 对齐 23 态名义模型 | 2.0 eV / `1.3895e17` | converged / 34 | 1.997557 / `1.223656e17` | `1.22e-3` / `0.11936` | 2 / 466.01 | `reliable_under_model_assumptions`（`accepted=true`） |
| `cross-eedf-druyvesteyn` | 公开 Ar I 15 态 Druyvesteyn 等平均能量 EEDF → 对齐 23 态 Maxwellian 名义模型 | 2.0 eV / `1.0e17` | converged / 63 | 1.500000 / `2.946778e17` | `0.25` / `1.94678` | 2 / 1607.20 | `rejected_unreliable_diagnostic`；rejection：`solution_on_parameter_boundary`、`chi2_model_mismatch_exceeds_noise`、`localized_outlier_or_unknown_blend` |

- 速率假设失配：拟合在名义模型下收敛，Te 偏差约 `0.12%`，但 ne 被系统性低估约 `11.94%`（真值 `1.3895e17`、估计 `1.223656e17`）；由于残差统计量仍很小（`reduced_statistic=5.20e-7`），基于模型内残差的可靠性审计仍判定 `reliable_under_model_assumptions`。这说明残差型可靠性不能检测未建模的速率假设偏差，不能据此宣称物理参数无偏。
- 公开 15 态 EEDF 对照（联合失配）：拟合收敛到 Te 下边界 `1.5 eV`（真值 2.0 eV，偏差 `25%`）和 ne 高估约 `194.7%`，并被可靠性审计以边界解、卡方模型失配超噪声与局部异常三项拒绝；`reduced_statistic=9.055`。该算例同时改变公开 15 态/参数化 23 态拓扑与速率、中性氩密度（真值 `1e21` 对拟合 `total_argon=1e18`）及 EEDF 形状，属于联合失配，不能单一归因于 EEDF 形状；详见 P1 基线审计报告。
- 预算敏感性：同一 EEDF 失配算例在 `max_evaluations=60` 的早先运行（本地 run `e2f3a4b5c6d7`）以 `fit_budget_exhausted` 阻塞；提高至 `120` 后收敛到上述被拒绝的边界偏置解。该对比表明失配问题的优化预算会改变“未收敛/边界偏置”的表现，不改变模型失配本身。

### 2.3 反演边界

- 全部观测、模型与输入均为 E3 合成/理论内容；同模型恢复是 inverse-crime 闭环，异模型仅为受控合成失配；均无真实放电测量、设备标定或 E4–E6 证据。
- 异模型使用公开 Ar I 15 态 EEDF 真值仅覆盖 Ar I，不将 Ar II Maxwellian 速率外推为任意 EEDF；拟合模型仍为显式参数化的对齐 23 态假设。
- `scripts/run_atm03_inversion_study.py` 不修改既有物理公式、常数、容差或科学门禁，仅复用现有统一反演/可辨识性/可靠性栈。

## 3. 产物清单与下一步

- 完整数据集（本地）：`outputs/atm03-aligned-theory-full-v0.1.0/runs/5df7a0ef05d8/`。
- 反演研究（本地）：`outputs/atm03-inversion-study-v0.1.0/runs/f3a4b5c6d7e8/`（另保留预算 60 的本地诊断 run `outputs/atm03-inversion-study-v0.1.0/runs/e2f3a4b5c6d7/`）。
- 下一步：基于完整 144 工况开展盲测集反演、参数与观测噪声扰动、更多异模型失配（Maxwellian EEDF 对 Druyvesteyn/bi-Maxwellian、15 态对 23 态）以及失配鲁棒性评估；继续限定公开数据覆盖域，不宣称 E4–E6 或生产模型批准。

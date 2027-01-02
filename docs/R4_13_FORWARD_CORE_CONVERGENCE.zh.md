# R4.13 纯氩光谱正演核心收敛报告

日期：2027-01-02 · 分支：`codex/r4-13-forward-core-convergence`（起点 `main@8ace34b`） · 里程碑定位：**Milestone M1（ArSpecTwin V1.0 · 纯氩磁控溅射光谱模拟器）第 1 轮**

> **前置闭合说明**：R4.12 合并阻塞（干净 CI 合成夹具隔离）与堆叠 PR 整理已在 `main@8ace34b` 完成——PR #93（ `6be4da9` ，R4.10）、PR #94（ `c877f13` ，R4.11）、PR #95（ `8ace34b` ，R4.12）已按序合入 `main`，本地工作树干净且已清理 8 个已合并分支。本轮不改动任何冻结模型、默认 `crv12_306state`、`configs/models/*`、`data/manifests/*`、`.gitattributes` 或 `EXP-AR-v1.0.0`。

## 1. 摘要

R4.13 面向纯氩直流磁控溅射（Direct Current Magnetron Sputtering, DCMS）理论光谱模拟，完成了正演核心收敛的四项关键工程与科学契约收口：

1. **双模式统一等离子体状态输入契约**：明确分离 **指定粒子状态正演（ `specified_state` ）** 与 **耦合碰撞–辐射正演（ `coupled_cr` ，含既有 `fixed_ne` 与 `quasineutral` ）**。
   - `specified_state` 由外部直接指定 $(T_{\mathrm{e}}, n_{\mathrm{e}}, n_{\mathrm{Ar\,I}}, n_{\mathrm{Ar\,II}}[, n_{\mathrm{Ar\,III}}])$ ，显式解耦全部跨价态过程（585 态候选解耦 **3,438 条** 跨价态电离/复合过程），按物种分块独立求解内部能级分布并逐块校验归一化残差 `<= 1e-8` 与守恒误差 `<= 1e-10`。
   - `coupled_cr` 保持既有跨价态求解与总氩核守恒，新增顶层 `charge_balance` 与 `state_constraint` 诊断；当 `fixed_ne` 不满足准中性（ $\lvert n_{\mathrm{i}}/n_{\mathrm{e}} - 1 \rvert > 10^{-6}$ ）时显式标记 `non_quasineutral_coupled_cr` 并追加警告，避免非准中性算例被误判为真实放电条件。
2. **Ar I、Ar II、Ar III 分物种与混合光谱三层物理量分离**：在 `CRForwardSpectrum` 中通过 `quantity_semantics` 显式区分 **本征体发射系数**（ `emissivity_W_m3_sr_nm`， $\mathrm{W\,m^{-3}\,sr^{-1}\,nm^{-1}}$ ，光学薄本征量，与光程 $L$ 无关）、**出射辐亮度**（ `theory_radiance_W_m2_sr_nm`， $\mathrm{W\,m^{-2}\,sr^{-1}\,nm^{-1}}$ ，随传输模式标明 `optically_thin` / `uniform_slab_isolated_v1` / `uniform_slab_grid_v1` ）与 **虚拟仪器期望计数**（ `instrument_expected_counts` 与新增 `species_instrument_expected_counts` ）。全部三层在 585 态实测中严格满足线性叠加恒等式 $\sum_s X_s = X_{\mathrm{total}}$ 。
3. **单状态布居–光谱一致性修复**：`run_cr_research_spectrum` 新增经严格身份/边界/密度核验的 `precomputed_state: PrecomputedCRState`；`dcms_global.py` 的 `_node` 与 `_package_solution` 直接传递已求解态（含 `classical_collisional_v1` 的动量转移速率与精确逃逸因子），彻底消除重复求解漂移与多余的 Picard 迭代。585 态实测 `max_species_density_rel_diff = 0.0`。
4. **跨入口同步与历史归档兼容**：CLI 新增 `--mode specified_state --n-ar1/--n-ar2/--n-ar3`；后端归档 `compare_results(..., replay_archive=True)` 对预 R4.13 历史归档保持向后兼容，对 R4.13+ 新归档执行严格逐字节核验；OpenAPI TypeScript 类型与 React 工作台（模式选择、价态筛选、三层口径、电荷平衡警示与 CSV 分物种导出）同步完成。

## 2. 架构与接口变更清单

| 层级 | 文件 | 主要变更 |
| --- | --- | --- |
| L1 动力学 | [specified_species_solver.py](../src/arspectwin/kinetics/specified_species_solver.py) | 新增 L1 物种分块内部 CR 求解器；显式解耦跨价态过程；支持 Ar I 内部 4s 壁淬灭、显式/自洽辐射陷获及双麦克斯韦 EEDF；禁止 `ion_loss_mode != "none"`。 |
| L1 动力学 | [atomic_dataset_solver.py](../src/arspectwin/kinetics/atomic_dataset_solver.py) | `require_solution_acceptance` 支持 `mode="specified_state"`（保留既有 `fixed_ne`/`quasineutral` 行为不变）。 |
| L6 指标 | [cr_metrics.py](../src/arspectwin/simulate/cr_metrics.py) | `specified_state` 下跳过已解耦跨价态过程通量与 RR 级联存活计算；修复全零可见光时的 `main_lines` 守卫。 |
| L6 正演服务 | [cr_research.py](../src/arspectwin/simulate/cr_research.py) | 新增 `CRChargeBalanceDiagnostics`、`CRStateConstraintSummary`、`CRSpeciesSpectralSummary`、`CRQuantitySemantics`、`PrecomputedCRState`；`CRResearchRequest` 扩展 `mode="specified_state"` 与 `species_densities_m3`；`CRResearchModelInfo` 新增 `supports_specified_state`（保持注册表 `supported_modes` 不变）；三条观测分支全部补齐 `species_instrument_expected_counts`。 |
| L6 全局模型 | [dcms_global.py](../src/arspectwin/simulate/dcms_global.py) | `_node` 与 `_package_solution` 通过 `PrecomputedCRState` 直接移交已求解态，消除 `classical_collisional_v1` 重复求解漂移。 |
| CLI | [core.py](../src/arspectwin/cli_commands/core.py) | `cr-research` 新增 `--n-ar1`、`--n-ar2`、`--n-ar3`。 |
| 后端归档 | [cr_research_archive.py](../backend/cr_research_archive.py) | 放行 `full_coupled_cr` 且支持 `fixed_ne` 的 `specified_state` 归档与复算；`replay_archive=True` 兼容预 R4.13 缺失新字段及新非准中性警告的历史归档，新归档严格比对。 |
| OpenAPI / 前端 | [api.generated.ts](../frontend/src/api/generated/api.generated.ts)、[crResearch.ts](../frontend/src/types/crResearch.ts)、[crResearch.ts](../frontend/src/utils/crResearch.ts)、[crWorkflow.ts](../frontend/src/utils/crWorkflow.ts)、[controllers/crResearch.ts](../frontend/src/controllers/crResearch.ts)、[crExport.ts](../frontend/src/utils/crExport.ts)、[CRSimulationWorkspace.tsx](../frontend/src/workspaces/cr-simulation/CRSimulationWorkspace.tsx)、[CRResultPanels.tsx](../frontend/src/workspaces/cr-simulation/CRResultPanels.tsx) | 同步 OpenAPI；支持 `specified_state` 输入、`all/mixed/ArI/ArII/ArIII` 分谱切换、分物种虚拟仪器期望计数曲线与 CSV 导出、非准中性徽章、`charge_balance`、`state_constraint`、`quantity_semantics` 与 `species_summary` 展示。 |
| 测试与验证 | [test_r413_forward_core.py](../tests/test_r413_forward_core.py)、[r413_forward_core_verify.py](../scripts/r413_forward_core_verify.py)、[crResearch.test.ts](../frontend/tests/crResearch.test.ts) | 覆盖两物种解析解耦、负例守卫、三层线性叠加、光程不变性、`dcms_global` 单状态一致性、CLI/REST/归档一致与预 R4.13 回放兼容。 |

## 3. 统一状态契约与物理约束

### 3.1 双正演模式对照

| 维度 | 指定粒子状态正演（ `specified_state` ） | 耦合 CR 正演（ `fixed_ne` / `quasineutral` ） |
| --- | --- | --- |
| 外部输入 | $(T_{\mathrm{e}}, n_{\mathrm{e}}, n_{\mathrm{Ar\,I}}, n_{\mathrm{Ar\,II}}[, n_{\mathrm{Ar\,III}}])$ | $(T_{\mathrm{e}}, n_{\mathrm{e}} \text{ 或准中性求解}, n_{\mathrm{Ar,tot}} \text{ 或 } p/T_{\mathrm{g}}, \text{可选 } \text{boundary})$ |
| 跨价态过程 | **显式解耦**（电离/复合不改变外部指定密度） | **活跃耦合**（求解各价态分数与内部能级） |
| 粒子数约束 | 每个非零价态各自严格守恒 | 总氩核数守恒（开放边界为核守恒壁回流） |
| 气压 / 离子壁损失 | 明确拒绝 `pressure_Pa` 与 `ion_loss_mode != "none"` | 支持 `heavy_ideal_gas` / `two_temperature_ideal_gas` 与壁损失 |
| 电荷平衡报告 | 必报 `charge_balance`（允许非准中性但显式标记） | 必报 `charge_balance`；非准中性 `fixed_ne` 强制告警 |
| 适用域状态 | `SPECIFIED_STATE_INTERNAL_CR_FORWARD` | 既有闭合/连续温度/开放边界状态标签 |

### 3.2 三层物理量语义（ `quantity_semantics` ）

| 层级 | 字段 | 物理单位 | 传输与光程性质 |
| --- | --- | --- | --- |
| 本征体发射系数 | `emissivity_W_m3_sr_nm` 与 `species_emissivity_W_m3_sr_nm` | $\mathrm{W\,m^{-3}\,sr^{-1}\,nm^{-1}}$ | 光学薄本征量，不依赖光程 $L$ |
| 出射光谱辐亮度 | `theory_radiance_W_m2_sr_nm` 与 `species_radiance_W_m2_sr_nm` | $\mathrm{W\,m^{-2}\,sr^{-1}\,nm^{-1}}$ | 按 `emergent_radiance_transfer` 标明光学薄或均匀平板传输 |
| 虚拟仪器期望计数 | `instrument_expected_counts` 与 `species_instrument_expected_counts` | 未标定线性期望计数 | 经平响应高斯 ILSF 卷积并积分至像素，满足 $\sum_s C_s = C_{\mathrm{total}}$ |

离散谱线表（ `lines`、`key_lines` ）通过 `discrete_line_radiance_basis` 明确区分 `emergent_isolated_line`（ `uniform_slab_isolated_v1` ）与 `optically_thin`（光学薄或 `uniform_slab_grid_v1` ）。

## 4. 真实 585 态验证结果

使用 `outputs/r4-9-4/asset-root` 下的 `crv13_mcelroy45_r494_integrated_research_candidate`（585 能级、262,978 动力学过程、82,655 辐射跃迁，数据集 SHA-256 `eb1943c1e99e89e3f7a9c807347347ea2f3a4f3453e690d6c70be93673deaff5` ）实测结果位于本地未入库目录 `outputs/r4-13/run-b04d4831/`：

| 工况标签 | 模式 / 传输 | 归一化残差 | 守恒误差 | `charge_balance` 状态（ $n_{\mathrm{i}}/n_{\mathrm{e}}$ ） | 峰值波长 | 三层叠加最大相对误差（发射 / 辐亮度 / 计数） |
| --- | --- | --- | --- | --- | --- | --- |
| `specified_pure_ar1` | `specified_state` / 光学薄（2.0 eV） | `1.22e-25` | `4.94e-16` | `non_quasineutral_specified_state`（ `0.0` ） | `811.75 nm`（Ar I） | `0.0` / `0.0` / `0.0` |
| `specified_pure_ar2` | `specified_state` / 光学薄（3.0 eV） | `6.44e-23` | `3.20e-16` | `quasineutral_satisfied`（ `1.0` ） | `434.925 nm`（Ar II） | `0.0` / `0.0` / `0.0` |
| `specified_mixed_dcms_2p5eV` | `specified_state` / 隔离平板（2.5 eV） | `1.56e-22` | `1.65e-16` | `quasineutral_satisfied`（ `1.0` ） | `811.75 nm`（Ar I 99.98%） | `2.23e-17` / `3.39e-17` / `4.21e-17` |
| `specified_mixed_dcms_2p35eV_continuous` | `specified_state` / 连续 log-Te（2.35 eV） | `1.03e-22` | `6.58e-16` | `quasineutral_satisfied`（ `1.0` ） | `811.75 nm`（Ar I 99.98%） | `3.28e-17` / `4.71e-17` / `5.85e-17` |
| `coupled_open_dcms_2p0eV` | `fixed_ne` 开放边界 / 隔离平板（2.0 eV） | `5.68e-26` | `3.29e-16` | `non_quasineutral_coupled_cr`（ `0.01535` ） | `811.75 nm`（Ar I 99.9999%） | `4.80e-17` / `3.15e-17` / `3.91e-17` |
| `specified_grid_slab_810_813nm` | `specified_state` / Voigt 网格平板（810–813 nm） | `1.56e-22` | `1.65e-16` | `quasineutral_satisfied`（ `1.0` ） | `811.754 nm`（Ar I） | `1.79e-16` / `1.48e-16` / `1.59e-15` |

补充核验：

- **光程不变性**：`specified_mixed_dcms_2p5eV` 在 $L = 0.02\ \mathrm{m}$ 与 $L = 0.05\ \mathrm{m}$ 下本征体发射系数最大相对差为 **`2.67e-16`**。
- **跨价态解耦统计**：全部 4 组 `specified_state` 工况均显式报告 `excluded_cross_charge_process_count = 3,438`。
- **归档闭环**：`coupled_open_dcms_2p0eV` 归档 `b9eeaf7908d6` 回读复算五项全 `true`（ `result_content_sha256 = 393af6f3cce14c8e25a3cf530ca240d1c85cf41de21bbd29aaeddcc229f799c6` ）。
- **单状态一致性**：`dcms_global_single_state_classical`（ `dcms-global/2`、`cylinder_bohm_magnetized_v1`、`classical_collisional_v1`、`lxcat_puech_local_v1`、Voigt 陷获 16 次迭代）中，账本与内嵌光谱的三价态密度最大相对差 **`max_species_density_rel_diff = 0.0`**，发射与辐亮度叠加误差分别为 `4.75e-17`、`4.91e-17`。

## 5. 本地产物清单与复算命令（未入库）

| 文件路径 | 大小（字节） | SHA-256 |
| --- | --- | --- |
| `outputs/r4-13/run-b04d4831/summary.json` | 30,602 | `6beb5f6e3d3e57d815a30ea70b6e89d00684facf84c6a1cbeb74880895c35e81` |
| `outputs/r4-13/run-b04d4831/specified_mixed_2p5eV_source.csv` | 9,433,842 | `0a75318ec59481e9e843c0826462b125d60a1723833e3ea77b0b1f9e47a76746` |
| `outputs/r4-13/run-b04d4831/coupled_open_2p0eV_source.csv` | 9,468,602 | `f88f6291da2359e6842acfd84f57ac2e56035c7c33c790c5ce173da840cd8b32` |

复算命令（Windows PowerShell 5.1）：

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
$env:PYTHONPATH = ''
.venv\Scripts\python.exe -m scripts.r413_forward_core_verify
```

CLI 指定粒子状态示例：

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
$env:PYTHONPATH = ''
.venv\Scripts\python.exe -m arspectwin.cli cr-research `
  --model-id crv13_mcelroy45_r494_integrated_research_candidate `
  --asset-root outputs/r4-9-4/asset-root `
  --mode specified_state --te 2.5 --ne 5e16 `
  --n-ar1 9.95e19 --n-ar2 5e16 --n-ar3 0 `
  --gas-temp-k 400 --los-m 0.05 --min-nm 200 --max-nm 1100 `
  --transfer uniform_slab_isolated_v1 --observe `
  --out outputs/r4-13/cli-specified-mixed.json
```

## 6. 科学边界与后续路线（M1）

- **仍未宣称**：本轮收敛纯氩正演软件契约与数值一致性，不代表原子数据定量收敛、DCMS 典型域（ `0.2–1.0 Pa`, `1.0–4.5 eV`, `10¹⁶–10¹⁸ m⁻³` ）适用性验证或实验标定（全部输出保持 `research_only=True`、`production_admission=False`、`experimental_validation=False` ）。
- **下一步**：R4.14（Milestone M1 第 2 轮）——NIST 精化候选核查准入、Ar II 高贡献能级动力学补缺、NIST/OPEN-ADAS/ColRadPy 独立对照与 $\ge 100$ 组典型磁控溅射状态正演验收；其后进入 R4.15 产品交付与 V1.0 验收。

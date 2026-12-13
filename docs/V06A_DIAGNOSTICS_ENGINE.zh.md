# ArSpecTwin V0.6-A 统一动力学正演与科学诊断引擎

开发基线为 PR #18 合并提交 `0445dad3ec1367939f1c5bbc7fd784c808c664b7`（`main`），合并后主线常规
[CI 通过](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/49069580430)。
V0.6 为研发阶段，软件包元数据版本保持 `0.2.0`；历史 V05-06 映射为 V06-02 至 V06-07，V05-07 映射为 V06-08 至 V06-09。
所有新增模拟与反演结果继续按实际科学证据等级登记，不宣称真实实验标定或实测参数验证。

## 1. 核心架构与共享数据流

```mermaid
flowchart LR
    SRC["原子快照 / LXCat 截面 / EEDF"] --> SYN["simulate.scene.synthesize_scene"]
    SYN --> SPEC["SceneSpectrum (不可变 SpectrumV2)"]
    SPEC --> OBS["simulate.scene.observe_scene"]
    OBS --> ARR["ArraySceneObservation (阵列像素)"]
    OBS --> SR["SR430SceneObservation (扫描时间箱)"]
    ARR --> DOBS["DiagnosticObservation"]
    SR --> DOBS
    DOBS --> PROB["BoundInferenceProblem"]
    PROB --> SOLVE["solve_inference_problem (WLS / MAP / Poisson)"]
    PROB --> IDENT["analyze_local_identifiability (Jacobian / SVD / Fisher)"]
    IDENT --> UQ["build_uncertainty_budget / 线性传播 / Monte Carlo"]
    IDENT --> DES["compare_virtual_experiment_designs"]
```

新增诊断功能全部位于核心计算层（`src/arspectwin/simulate/`、`src/arspectwin/infer/`、`src/arspectwin/identifiability/`），
未向 `backend/scene_lab.py` 堆入科学计算逻辑（仅补充 4 行泛型类型收窄）；静态依赖守卫维持 `122` 条包边，未引入新包环或反向依赖。

## 2. 工作包交付摘要（V06-00 至 V06-07）

| 工作包 | 模块与入口 | 复用组件 | 核心能力与科学约束 |
|---|---|---|---|
| V06-00 | `TASKS.md`、`tasks/plan.md`、状态文档 | V0.5 基准、冻结 `contract_v2.py` | 核验 PR #17 (`84ffde6`)、PR #18 (`0445dad`) 与最新 `main` CI (`49069580430`)；同步状态并映射 V05-06/V05-07 |
| V06-01 | `simulate/m2_forward.py`、`simulate/scene.py` | `kinetics/eedf_network.py`、`spectra/cr.py`、`SpectrumV2`、`SceneSpectrum` | Maxwellian M2 与非 Maxwellian EEDF 15 态 CR 源谱与仪器观测解耦；同一出射谱分别进入阵列与 SR430；保留双能隙口径与 `unreviewed`；拒绝平板吸收与多物种 |
| V06-02 | `infer/unified_problem.py` | `infer/bounded_fit.py`、`infer/multistart.py`、`infer/map.py`、`infer/m1_counts.py` | 区分 `ForwardModelIdentity`、`DiagnosticObservation`、`InferenceProblem`、`InferenceResult` 与 `ScientificValidationClaim`；强制保留 SR430 时间箱语义与似然统计门禁 |
| V06-03 | `infer/line_identification.py` | `atomic/nist.py`、`spectra/coordinates.py`、`spectra/photon_energy.py` | 峰检（非均匀网格 3 点拉格朗日顶点、积分、FWHM）、跨介质与 Observed/Ritz 匹配、区分 3319 源行与 735 条可计算线、缺 A 线仅作识别候选、显式混叠与分支比 |
| V06-04 | `infer/scene_recovery.py` | `synthesize_scene`、`observe_scene`、`solve_inference_problem` | 光学薄真空 Ar I 与 Maxwellian M2 CR 合成反演闭环；无噪/含噪对照、多初值、坏点/饱和掩码、SR430 低计数 Poisson MLE 及 $(n_\mathrm{Ar}, L)$ 不可辨识案例 |
| V06-05 | `identifiability/scene_identifiability.py` | `identifiability/local.py` | 边界安全有限差分 Jacobian、数据专用 vs MAP 后验 Fisher/SVD 分离、欠定系统真零空间方向、分辨率与波段敏感性对比，明示局部性警示 |
| V06-06 | `infer/uncertainty.py` | `scene_identifiability.py`、`solve_inference_problem` | 六类可分离不确定度账本；精确 GLS 线性误差传播（含相关协方差）与播种 Monte Carlo 交叉核对；缺失误差项强制标 `unknown` 且禁止虚构百分比 |
| V06-07 | `identifiability/experiment_design.py` | `scene_recovery.py`、`line_identification.py`、`scene_identifiability.py` | 同一合成等离子体下比较波段、分辨率、曝光/饱和、混线与 SR430 扫描的 Fisher D-最优性，明确标为合成设计而非真实仪器操作建议 |

## 3. 关键科学边界与数值守卫

1. **M2 与 EEDF 源谱解耦（V06-01）**：`calculate_m2_source` 与 `calculate_m2_eedf_source` 不调用任何仪器算子，在目标波长介质（`AIR` 或 `VACUUM`）上按目标介质线心构建自适应网格。EEDF 必须显式指定 `energy_gap_convention`（`"atomic_gap"` 或 `"nominal_threshold"`），结果保留 `review_status="unreviewed"` 与 `simulation_assumption_only=True`。共振逃逸因子 $\beta _ {\mathrm{1s4}}, \beta _ {\mathrm{1s2}}$ 属于动力学速率修正，不冒充均匀平板光学厚度 $\tau$ ，因此 `transfer="uniform_slab"` 在 M2/EEDF 场景下被明确拒绝。
2. **统计似然与观测语义（V06-02 / V06-04）**：`poisson_mle` 与 `poisson_map` 严格限定原始计数（`data_semantics="raw_counts"`），拒绝暗扣或归一化数据；`gaussian_wls` 与 `gaussian_map` 要求有效通道正方差或正定协方差；`experimental_validation=True` 要求同时满足 `data_origin="experimental_approved"` 与 `forward_model.review_status="approved"`，合成数据永远标记 `synthetic_recovery_only`。
3. **局部可辨识性与先验隔离（V06-05 / V06-06）**：对于 MAP 问题，数据专用 Fisher 秩（`data_effective_rank`）与含先验后验秩分离报告；当数据 Fisher 秩亏时（例如光学薄条件下同时拟合 $n_\mathrm{Ar}$ 与 $L$ ，数据秩为 1、最弱奇异方向沿 $\Delta \ln n_\mathrm{Ar} + \Delta \ln L = 0$ ），`observation_statistical_noise` 强制标记 `status="unknown"`，避免先验正则化掩盖数据不可辨识性。
4. **不确定度分离（V06-06）**：六类来源（观测统计噪声、仪器标定误差、原子数据不确定度、数值离散误差、模型近似误差、参数相关性）独立登记；当前网格收敛报告仅提供数值离散证据，不替代完整科学不确定度。
5. **保留科学阻塞**：Ar II 态分辨速率、Ar I/Ar II 自洽电离复合、EEDF 近阈值物理、真实 SR430 标定与 PMT 计数链、独立真实放电观测、HiPIMS 瞬态实验、冻结产物身份迁移及许可证冲突均保持独立门禁。

## 4. 验证与独立审查结果

- **冻结契约与历史基准**：`src/arspectwin/spectra/contract_v2.py` Git blob 保持
  `7a450905fba892d1a7f920458a69256384c46160`；`scripts.check_forward_replay` 五组历史正演精确匹配。
- **静态检查与架构守卫**：`ruff check .` 0 错；`mypy src backend` 覆盖 472 个源文件 0 问题；
  `scripts/audit_package_imports.py --check` 通过（`modules=472`、`package_edges=122`，0 新增包边与包环）。
- **独立只读代码审查**：首轮检出 3 Critical（相关协方差 GLS 线性误差传播、未审正演模型验证声明门禁、MAP 先验精度与数据专用 Fisher 秩隔离）与 11 Required，全部整改并补写回归测试后复审收敛至 **Critical 0、Required 0、Suggestion 3**（3 项非阻断建议记录于 `tasks/todo.md`）。
- **定向测试**：6 份 V0.6 新增专项测试与 8 份 V0.5-B/EEDF/SR430/冻结契约/真空目录回归测试全部通过（含 3319 源行 / 735 可计算跃迁与真实 NIST/LXCat M2+EEDF 场景验证）；详细计数见 [逐轮记录](../tasks/todo.md)。

## 5. Python API 快速复现示例

```powershell
# 运行 V0.6-A 全套诊断引擎与兼容性回归测试
.\.venv\Scripts\python.exe -m pytest -q `
  tests/test_v06_m2_eedf_scenes.py `
  tests/test_v06_unified_inference_contract.py `
  tests/test_v06_line_identification.py `
  tests/test_v06_synthetic_recovery.py `
  tests/test_v06_identifiability_uncertainty.py `
  tests/test_v06_experiment_design.py

# 复验五组历史正演基准与包依赖边界
.\.venv\Scripts\python.exe -m scripts.check_forward_replay --compare reports/v03-forward-reference-620757d.json
.\.venv\Scripts\python.exe scripts/audit_package_imports.py --check
```

## 6. V0.6-B 扩展交付（V06-08 至 V06-11）

核心反演与诊断闭环完成后，同分支已接续交付 V06-08 至 V06-11：

- **V06-08 / V06-09**：`src/arspectwin/datasets/synthetic_sweep.py`（多条件扫描、按 `physical_group_id` 单次合成、保留原生阵列/SR430 坐标与规范小端字节哈希防篡改）与 `src/arspectwin/datasets/leakage_audit.py`（跨切分组重叠、出射谱重叠、近重复参数、观测数组内容重叠及外推留出审计）。
- **V06-10**：`backend/diagnostics_engine.py`、`backend/routers/diagnostics.py` 与 `frontend/src/components/DiagnosticsWorkbench.tsx` 将谱线识别、合成反演闭环、局部 Fisher/SVD 相关性矩阵、六类不确定度账本与虚拟实验设计接入统一离线工作台（附 `receipt.json` + `manifest.json` 完整性校验）。
- **V06-11**：`src/arspectwin/kinetics/relaxation_timescales.py` 与 [HiPIMS 瞬态动力学预研](V06B_HIPIMS_TRANSIENT_PRESTUDY.zh.md) 定量区分稳态 SR430 时间分箱与真实时间分辨 HiPIMS 等离子体谱，明确隐式刚性求解器与门控卷积需求。

# V0.11-D 批量虚拟实验与灵敏度分析

基线 `main @ 5cf7627`，任务分支 `codex/v011bcd-v012a-cr-platform`。复用既有正演、`infer`、`identifiability.local`、`scene_identifiability`、`infer.uncertainty` 与 `ParameterSpec`/`DiagnosticObservation` 契约，不重复实现 V0.6 通用数学/诊断组件。全部为原创合成实验；证据等级 E2/E3，未接入真实数据或生产放行。

## 交付内容

- `src/arspectwin/simulate/coupled_cr_experiment.py`：统一的参数化合成实验契约 `CoupledCRExperimentSpec`（稳态或时间门控模式、时段、初始布居、闭/开边界、坐标与仪器、曝光窗口），支持显式参数变换：`electron_temperature_eV`、`electron_density_m3`（保持零密度余辉分段）、`initial_population_scale`、`pulse_duration_s`、`instrument_exposure_s`（仅稳态；瞬态曝光时长由 `CoupledCRExposureWindow` 定义，瞬态传入 `instrument_exposure_s` 明确拒绝而非静默忽略）、`instrument_conversion_counts_m2_sr_per_joule`、`instrument_ilsf_fwhm_m`；提供确定性期望计数/采样计数、统一 `DiagnosticObservation` 构造以及 `InferenceProblem`/`BoundInferenceProblem` 适配（`ForwardModelIdentity` 显式声明合成假设）。
- `src/arspectwin/simulate/coupled_cr_sensitivity.py`：
  - `run_coupled_cr_virtual_experiment_scan`：笛卡尔参数扫描（温度、密度、初始布居、脉冲时长、仪器参数），每工况域预检与 `ValueError` 失败记录（保留失败原因、成功掩码），稳定 `dataset_id`（配置+结果摘要）、血缘（状态基/仪器模型/过程通道/基线/种子）与耗时；同种子可复现、不同种子采样变化而期望不变。
  - `analyze_coupled_cr_sensitivity`：直接调用 `identifiability.local`/`scene_identifiability` 的局部标准化 Jacobian、Fisher、SVD、数值秩与参数相关性；行列有效通道与物理尺度校验；边界采用已有单侧差分；输出特征谱线窗口灵敏度矩阵与分波段灵敏度矩阵；复用 `infer.uncertainty.build_uncertainty_budget` 六类不确定度预算。未提供观测噪声时显式标记 `unknown_unit_weight` 并将观测统计不确定度记为 `unknown`；支持合成不确定度来源覆盖并区分类别；秩亏时不伪造协方差。

## 验收与边界

- 新增 `tests/test_v011d_virtual_experiments_sensitivity.py` 5 项：温度/仪器曝光扫描、瞬态初始布居/脉冲时长扫描，失败工况记录、稳定数据集身份与种子可复现；局部 Jacobian/Fisher/SVD/相关性、谱线/波段灵敏度、步长稳健、边界单侧差分、未知噪声与合成来源覆盖；常数速率模型秩亏检测与协方差禁用；瞬态 `instrument_exposure_s` 明确拒绝与曝光窗口改变计数响应；统一观测契约与参数校验负例。
- 全部输入为 synthetic；未下载/导入受限数据；新方法均复用既有组件、未新增科学审批外公式；层 D `BLOCKED`、`m2_eedf` `unreviewed`、`EXP-AR-v1.0.0` `PAUSED / BLOCKED`。

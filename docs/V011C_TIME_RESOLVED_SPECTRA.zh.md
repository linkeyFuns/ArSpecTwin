# V0.11-C 时间分辨光谱正演

基线 `main @ 5cf7627`，任务分支 `codex/v011bcd-v012a-cr-platform`。本阶段构建在既有分段常数矩阵指数求解器上的统一时序工况能力，并复用 `atomic_cr_spectrum`、`SpectrumV2`、`forward_spectrum`、通用仪器孪生和已审批的节点感知 Gauss–Legendre 门控积分。全部为原创合成脉冲/关断/余辉验证，不描述为真实 HiPIMS 实验；证据等级 E2/E3。

## 交付内容

- `src/arspectwin/kinetics/coupled_cr.py` 新增 `evolve_coupled_cr_at_times`：与 `evolve_coupled_cr` 相同的增广矩阵指数与分段身份校验，输出任意严格递增采样时刻的“时刻×状态”布居矩阵，逐步检查非负、有限与封闭元素守恒；不替换权威求解器。
- `src/arspectwin/simulate/coupled_cr_timeline.py`：
  - 时段契约复用 `CoupledCRPeriod`（时长必须为正、`electron_temperature_eV`/`electron_density_m3`/源损失规则不变）；初始化、边界与时段身份规则一致；采样时刻与曝光窗口严格校验。
  - 瞬时结果：采样时刻布居、时间分辨谱密度立方（样本×波长）、特征谱线时间序列；均通过 `atomic_cr_spectrum` 生成，明确为光学薄瞬时光谱。
  - 曝光积分结果：`CoupledCRExposureWindow(start_s, end_s)` 下使用 `integrate_transient_gate`（自适应 Gauss–Legendre，按驱动拐点切分）积分布居；得到积分布居、平均布居、平均谱、平均线辐射率×曝光时间；噪声仅在曝光积分观测上单次采样，曝光 `index` 的实际子种子由 `SeedSequence([seed, exposure_index]).generate_state(1, uint32)` 派生并记录，等效仪器模型曝光设为窗口长度，不对各时刻重复加噪后求和。
  - 清单与校验：`write_coupled_cr_timeline_artifact` / `validate_coupled_cr_timeline_artifact` 写入并核对坐标/单位/动力学与光学厚度身份、完整仪器模型参数与哈希、逐曝光有效仪器模型/窗口/积分误差/实际派生种子、随机性与重放范围、数组形状/曝光积分语义/非负/有限与 SHA-256；不覆盖已有目录，拒绝外部数据携带测试专用标记、策略或派生种子篡改及仪器模型不一致。
- 科学决策提案：[ADR-0030](decisions/ADR-0030-coupled-cr-timeline-solver-boundaries.md)，登记稀疏刚性求解器、连续时间驱动与电子自洽反馈作为待审批的后续扩展，批准前不替换现行分段常数矩阵指数求解器。

## 验收与边界

- 新增 `tests/test_v011c_time_resolved_spectra.py` 5 项：二能级脉冲/关断/余辉解析解（稳态与瞬态解析指数）；分段传播与 `evolve_coupled_cr` 端点一致；曝光积分解析基准（脉冲突发与余辉积分）、曝光结果不等于末时刻快照、计数平衡 <10⁻¹²；采样收敛、同种子/不同种子可复现性、时间线归档与实际派生种子记录；归档验证器拒绝身份/随机性/种子/仪器模型篡改与数组摘要篡改；非法采样/窗口/时段拒绝。
- 定向：C 5 passed，B+C+D+A 定向 18 passed；Ruff、mypy、导入边界通过；`contract_v2.py` blob 不变。
- 全部测试为 `synthetic` 夹具；未下载/导入受限数据；层 D `BLOCKED`、`m2_eedf` `unreviewed`、`EXP-AR-v1.0.0` `PAUSED / BLOCKED`。

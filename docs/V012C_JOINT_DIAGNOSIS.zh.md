# V0.12-C 多时域联合光谱诊断

基线 `main @ dd68c31`，任务分支 `codex/v012bcd-v013ab-cr-platform`。在既有时间分辨正演与统一反演契约上新增多曝光窗口/多波段联合观测集合、共享与局部参数显式绑定、联合反演及单窗口对照；全部证据为原创合成 E3，不宣称真实实验诊断有效。

## 交付内容

- `src/arspectwin/simulate/coupled_cr_joint.py`：
  - `JointObservationMember` / `CoupledCRJointObservationCollection`：保留每个成员完整 `DiagnosticObservation`、成员/波段标签、曝光窗口、像素坐标与边界、有效掩码、仪器配置哈希及噪声身份（方差/协方差、噪声模型、种子、摘要）；拒绝重复观测 ID/载荷、混合波长介质与未显式允许的重叠曝光窗口；允许重叠时记录 `temporal_overlap_pairs` 与“不自动视为独立观测”的警示。
  - `JointParameterBinding`：显式列出参数目标与适用成员，支持共享参数（多成员）与局部参数（单成员或别名目标）；校验未知目标、重复目标、单位/模式/取值及成员覆盖，拒绝静默忽略。
  - 联合拟合桥接：将各成员有效像素通道映射为透明的通道索引内部观测，保留成员偏移与噪声协方差块（对角或块对角），复用 `InferenceProblem`/`BoundInferenceProblem`/`solve_inference_problem`、`analyze_local_identifiability`、`assess_diagnostic_reliability` 与 `build_uncertainty_budget`，输出 `CoupledCRJointInversionReport`（inverse-crime 警示、E3 边界、1σ 局部 Fisher 区间、拒诊原因）。
  - `compare_joint_and_single_diagnosis`：并排比较联合与各单成员恢复结果、局部 Fisher 有效秩、条件数、强相关与接受状态，输出 `rank_summary`/`recovery_summary`/改善标志。
- `tests/test_v012c_joint_diagnosis.py` 4 项：多波段联合改善参数辨识（单波段强相关且拒诊、联合恢复真值且条件数显著降低）；脉冲/余辉多窗口共享与局部参数绑定、重叠窗口默认拒绝与显式允许警示、重复观测拒绝；无改善案例（单观测已可辨识，联合不改变接受/满秩结论）；模型失配导致拒诊。

## 验收与边界

- 定向：`pytest tests/test_v012c_joint_diagnosis.py -q` → 4 passed；Ruff、mypy 通过；相关回归与架构守卫见任务记录。
- 全部输入为 synthetic；不下载/导入受限数据；不修改冻结 `contract_v2.py` 或权威求解器；层 D `BLOCKED`、`m2_eedf` `unreviewed`、`EXP-AR-v1.0.0` `PAUSED / BLOCKED` 不变；未宣称真实等离子体诊断能力。

# V0.12-A 耦合 CR 合成参数反演

基线 `main @ 5cf7627`，任务分支 `codex/v011bcd-v012a-cr-platform`。通过既有 `infer.unified_problem`、`infer.bounded_fit`/多初值优化、`identifiability.scene_identifiability`、`infer.mismatch_diagnostics` 与 `infer.uncertainty` 将合成耦合 CR 正演接入统一诊断引擎；不新增生产工作台、平行 API 或前端科学计算。证据等级：合成软件验证 E3，真实实验验证 E4–E6 未执行，生产模型未放行。

## 交付内容

- `src/arspectwin/simulate/coupled_cr_inversion.py`（离线应用/工作流入口）：
  - `solve_coupled_cr_inversion`：限定 `data_origin="synthetic_simulation"`、E3 观测，禁止借用实验证据声明；构建 `InferenceProblem`/`BoundInferenceProblem`（计数域 raw_counts、Gaussian WLS、有界多初值优化、固定/自由参数、变换与尺度），调用 `solve_inference_problem` 得到既有 `InferenceResult`；随后调用 `analyze_local_identifiability`、`assess_diagnostic_reliability`、`build_uncertainty_budget`，输出 1σ 局部数据 Fisher 置信区间（仅在全秩、可靠收敛且无边界/多初值不一致时给出），并保留残差、白化残差、约化统计量、残差结构/失配拒诊原因。
  - 合成闭环与独立工况范围显式区分：`validation_scope="same_model_synthetic_cycle"` 附带反演循环论证（inverse crime）警示；`"independent_condition_test"` 记录独立配置来源但仍仅 E3，不宣称真实等离子体诊断。
  - 完整保存不可变输入/观测/结果/诊断证据：`write_coupled_cr_inversion_artifact` / `validate_coupled_cr_inversion_artifact` 写入 `problem`（含 forward model identity/source hashes）、`observation`（含 provenance/digest/坐标边缘）、`result`（多初值 attempts、残差、validation_claim 等）、可辨识性、可靠性、六类不确定度预算、盲区声明与数组 SHA-256；强制 `status=synthetic_recovery_only`、`evidence_level=E3`、`claim_scope=synthetic_recovery_only`，拒绝覆盖与 E5/哈希篡改。拒诊结果同样可归档：非有限条件数按 JSON 显式记录为 `"inf"` 并附 `condition_number_finite=false`，验证器回读 `rejection_reasons`、`is_data_locally_full_rank`、`data_effective_rank` 与有限性标记。
- 复用 V0.11-C/D 的实验模型（稳态/时间门控曝光），支持稳态光谱单/多参数反演与时间分辨（时间门控曝光积分）光谱反演、无噪声/有噪声、多初值、模型失配与不可辨识拒诊。
- 接入方式为离线 Python 应用工作流模块（未改 CLI/HTTP 接口或前端；如未来展示须由后端权威结果提供并遵守层 D 门禁）。

## 验收与边界

- 新增 `tests/test_v012a_coupled_cr_inversion.py` 5 项：稳态单参数与多参数无噪声恢复（含 3 初值、可信区间、归档/篡改/覆盖/E5 拒绝）；稳态有噪恢复（综合方差、残差诊断、局部异常点触发模型失配拒诊）；时间门控曝光积分反演及同模型/独立工况范围区分；常数速率秩亏拒诊与非合成观测拒绝；秩亏拒诊归档往返（写入不含非标准 JSON 常量，回读拒诊原因与秩亏/条件数证据）。
- 全部观测为原创 synthetic 夹具；未下载/导入受限数据；不编造真实 Ar 速率/误差/实验；层 D `BLOCKED`、`m2_eedf` `unreviewed`、`EXP-AR-v1.0.0` `PAUSED / BLOCKED`，`contract_v2.py` blob 不变。

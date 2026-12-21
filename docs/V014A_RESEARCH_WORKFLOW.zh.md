# V0.14-A 科研工作流整合

基线 `main @ dd68c31`，任务分支 `codex/v012bcd-v013ab-cr-platform`。本轮形成规范化只读科研工作流编排层，复用既有预处理、比较与诊断契约，不在 ArSpecTwin 重复建设采集或标准化系统。

## 1. 三软件职责边界

| 软件 | 职责 | 本轮接口方式 |
|---|---|---|
| spectro-acq | 实验仪器控制与原始光谱采集 | ArSpecTwin 只消费其规范化只读文件，不实现仪器采集控制 |
| spectra-platform | 光谱标准化与数据后处理 | 通过规范化研究准备包（原始光谱、波长标定、相对响应、可选 ILSF、元数据与哈希）交接 |
| ArSpecTwin | 科学模拟、仪器孪生与参数诊断 | 只读校验、标定映射、响应修正、理论/观测比较、可选权威诊断回调与证据归档 |

职责常量由 `research_workflow.SOFTWARE_RESPONSIBILITIES` 统一导出。

## 2. 工作流阶段

`src/arspectwin/simulate/research_workflow.py::run_research_workflow` 按以下阶段执行并逐阶段记录状态：

1. 原始光谱读取与元数据校验（复用 `load_research_preparation_package`，原始文件哈希只读校验）；
2. 仪器标定与标准化（分别保留观测/相对响应/ILSF 网格、介质、单位、不确定度与适用域，禁止隐式外推）；
3. 理论模拟与观测比较（严格网格与介质一致，理论来源标签与观测分离，不隐式重采样）；
4. 参数诊断（通过传入的权威诊断回调执行；未配置时明确 `not_configured`，阻塞时不伪造结果）；
5. 科研证据归档（`write_research_workflow_archive` / `validate_research_workflow_archive`）。

任一步骤缺少条件时返回明确阻塞原因（如 `blocked_missing_calibration`、`blocked_missing_authorization`、`theory_observation_comparison_not_ready`），不生成伪造的标准化数据或诊断结论。

## 3. 边界保证

- 原始实验数据只读，归档仅保存哈希与追溯元数据，不复制原始文件；
- 标定介质的显式声明、有限网格覆盖、不确定度与适用范围在准备接口中保留；
- 理论与实验数据严格区分：理论来源标签、理论介质、残差定义和观测哈希分别记录；
- 合成夹具报告 E3 且 `synthetic_test_only=true`；实验接口路径为 E0，始终 `experimental_validation=false`、`scientific_validation=not_validated`；
- 未下载或使用受限数据，未修改 `EXP-AR-v1.0.0` 冻结边界，层 D `BLOCKED`、`m2_eedf` `unreviewed`、`AR_COUPLED_CR_READINESS=blocked` 均保持不变。

## 4. 测试与证据

- `tests/test_v014a_research_workflow.py` 2 项：合成准备包完成全阶段、归档与原始文件只读；缺失标定/未验证批准/网格不匹配/未提供理论时的明确阻塞。
- 全部夹具为原创合成文件；科学证据为 E3 接口验证与 E0 实验接口路径，不替代 E4–E6。

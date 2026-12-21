# V0.13-A 统一科研工作台整合（合成耦合 CR）

基线 `main @ dd68c31`，任务分支 `codex/v012bcd-v013ab-cr-platform`。在既有 React、FastAPI 与 L0–L6 架构内，将 V0.12 的合成耦合 CR 能力接入单一权威工作台入口；不新建平行 API 或重复工作台，不放行层 D/真实动力学模型。

## 交付内容

- `src/arspectwin/simulate/capability_registry.py` + `coupled_cr_synthetic.py`：显式隔离的合成三能级/双谱线夹具、仪器/波段构建器、实验规范构建器；能力注册/参数消费元数据统一登记在 `capability_registry.py`，由 `COUPLED_CR_PARAMETER_CONTRACT` 生成（仅 synthetic E3；`real_kinetics_data_admitted=false`），合成模块仅重导出。
- `backend/coupled_cr_workbench.py`：`CoupledCRWorkbenchService` 统一服务，复用 `evaluate_coupled_cr_experiment`、`run_coupled_cr_timeline`、`run_coupled_cr_virtual_experiment_scan`、`analyze_coupled_cr_sensitivity` 与 `compare_joint_and_single_diagnosis`：
  - 稳态与时间门控曝光积分模拟；时间工况/脉冲/余辉/曝光窗口/噪声种子配置；
  - 温度/密度/脉冲参数扫描（失败工况保留）；
  - 灵敏度/可辨识性/参数相关性/谱线覆盖/六类不确定度来源与未知项；
  - 多窗口/多波段联合诊断与单窗口对照、拒诊原因；
  - 归档查询（12 位十六进制运行 ID、路径/符号链接/文件类型逐文件校验、严格 JSON 拒绝 NaN/Infinity、请求/结果摘要）与确定性重放；版本化 `synthetic_workbench_only`/E3 清单（1.1.0 含能力与身份字段）；扫描归档摘要归一化排除运行耗时 `elapsed_s`，同时只读兼容旧版含耗时摘要的扫描归档。旧版 1.0.0 归档可读取，但因身份 schema 升级，逐字节重放匹配需以 1.1.0 归档为准。
- `backend/routers/scene_lab.py` + `backend/workbench_operations.py` + `backend/workbench_cli.py` + `src/arspectwin/simulate/task_registry.py`：新增任务 `coupled_cr_synthetic_workbench`，同一用例绑定 REST（`/api/scene-lab/virtual/coupled-cr/{status,simulate,scan,sensitivity,joint,runs,runs/{id},runs/{id}/replay}`）与 CLI（`coupled-cr-simulate/scan/sensitivity/joint/replay`）；OpenAPI 类型同步生成。
- 前端：`frontend/src/api/services/coupledCr.ts` 与 `CoupledCRWorkbench.tsx` 作为「虚拟实验」工作区内新子页「合成耦合 CR」，仅展示后端返回结果，不重算科学量；支持请求取消、过期结果、错误提示、归档刷新与重放校验。
- 测试：`tests/test_v013a_coupled_cr_workbench.py` 3 项（状态/稳态与瞬态模拟/校验；扫描/灵敏度/联合；归档查询/重放/CLI/篡改拒绝）；`frontend/e2e/workbench.spec.ts` 新增浏览器 E2E 覆盖取消、过期、失败与归档重放。

## 验收与边界

- 后端/治理回归 27 passed；前端 lint 0 warnings/0 errors、unit 23 passed、build 通过、Playwright 8 passed；19 项架构守卫 failed: 0；OpenAPI 类型一致；`contract_v2.py` blob 保持 `7a450905fba892d1a7f920458a69256384c46160`。
- 仅合成耦合 CR 能力进入工作台；层 D `BLOCKED`、`m2_eedf` `unreviewed`、`EXP-AR-v1.0.0` `PAUSED / BLOCKED`；真实动力学数据未准入；全部证据 E3，不宣称真实等离子体诊断能力。

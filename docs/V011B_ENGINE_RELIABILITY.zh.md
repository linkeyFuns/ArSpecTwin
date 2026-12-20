# V0.11-B 计算引擎可靠性完善

基线 `main @ 5cf7627`，任务分支 `codex/v011bcd-v012a-cr-platform`。本阶段仅完善合成正演服务与归档可靠性，不新增物理公式、前端入口或生产放行。证据等级：工程实现 E1，合成数学/软件验证 E2/E3；真实 Ar 数据与 E4–E6 未执行。

## 交付内容

| 项 | 实现 | 验收 |
|---|---|---|
| B01 身份传播 | `run_coupled_cr_forward` 联合检查动力学来源与光学厚度来源；外部已准入动力学与 `synthetic_test_only` 光学厚度组合明确拒绝；合成结果与归档记录 `synthetic_test_only_inputs`、光学厚度来源类型和测试标记；验证器拒绝外部归档夹带测试专用输入 | `tests/test_v011b_engine_reliability.py::test_b01_*`（含 `AdmittedKinetics`、`load_optical_depth_json` 合法外部路径） |
| B02 科学坐标与契约 | 清单升级 `schema_version=1.1.0`，写入 `wavelength_medium`、`photon_energy_convention`、`spectral_density_unit`、`spectral_radiance_unit`、`wavelength_unit`、`time_unit`、`population_unit`、完整仪器模型参数与数组摘要、`instrument_model_id`/`instrument_model_sha256`、运行参数（光程/展宽/边界/时段数）、逐数组 `array_sha256`；验证器检查坐标/单位、仪器模型摘要、数组摘要与数组形状一致 | 契约字段断言、单位/数组篡改负例、缺失数组文件负例；旧 `1.0.0` 归档按显式 legacy 视图只读验证且不补写未知字段 |
| B03 随机噪声与重放 | `run_coupled_cr_forward(seed=...)` 使用单一 `numpy.random.default_rng(seed)` 流并透传现有仪器噪声模型；确定性模式（`seed=None`）无随机抽样，期望计数与数字化计数稳定；清单记录 `seed`、`rng_policy`、确定性/随机采样标志及重放范围 | 同种子复现、不同种子变化、确定性稳定；种子进入清单与验证器检查 |
| B04 归档与数值重放 | `replay_coupled_cr_forward_artifact` 分离文件完整性、数据契约验证与基于原始输入的重新计算；尝试覆盖拒绝、写入失败清理目录、错误来源/坐标/数组摘要/仪器模型/时间条件/数据集身份负例 | 正常重放误差 0；错误种子、不同仪器、不同时段、不同数据集被拒绝；失败写入不残留目录 |
| B05 数值稳定性 | 不改变权威求解器与既有容差；覆盖极端速率/时间尺度、零与近零电子密度、频率下溢、积分溢出、非有限输入、封闭/开放边界、不连通网络失败原因与守恒/非负性 | 极端速率解析稳态与瞬态守恒；下溢/溢出/非有限/不连通网络明确报错；不连通瞬态保持恒等 |

## 验证与边界

- 新增测试：`tests/test_v011b_engine_reliability.py` 5 项；V0.11-A+B 定向 26 passed。
- 相关回归（既有正演、准入加固、元数据等）：77 passed / 1 skipped（Windows 符号链接权限）；Ruff、mypy 491 文件、导入边界（491 模块/127 包边/L0–L6）通过；`contract_v2.py` blob 仍 `7a450905fba892d1a7f920458a69256384c46160`。
- 说明：旧 `1.0.0` 清单验证返回 `legacy_archive=True / contract_verified=False`，不声称其具备新坐标契约；未知物理信息不补写、不改写冻结产物。
- 边界：全部数据为 `synthetic` 夹具；未下载/导入受限真实数据；层 D 仍 `BLOCKED`，`m2_eedf` `unreviewed`，`EXP-AR-v1.0.0` `PAUSED / BLOCKED`；归档不代表真实实验或经标定仪器。

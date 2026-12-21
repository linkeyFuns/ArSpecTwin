# V0.12-B 科学契约与工程可靠性

基线 `main @ dd68c31`，任务分支 `codex/v012bcd-v013ab-cr-platform`。本阶段加固 `CoupledCRExperimentSpec`、统一观测/反演绑定、科学运行身份、参数消费、波段外灵敏度标记、归档兼容与 Windows 平台 HTTP/共享文件稳定性；不新增物理公式、默认假设或权威求解器替换，全部验证为原创 synthetic E2/E3。

## 交付内容

- `src/arspectwin/simulate/coupled_cr_experiment.py`：
  - 新增实验规范预检：波长网格有限正且严格递增（≥3）、介质匹配、仪器像素边界与曝光正值、光子能量约定、时段/边界/初始布居/库存、稳态/瞬态曝光窗口与瞬态 `instrument_exposure_s` 拒绝。
  - 新增 `CoupledCRExperimentIdentity` / `coupled_cr_experiment_identity`：内容摘要覆盖完整动力学数据集与速率表、准入清单（`AdmittedKinetics`）、状态基、过程/跃迁选择、时段/源损失/初始/库存、谱坐标、光程/展宽、光学厚度来源与数值摘要、基准与有效仪器配置、实际参数；输入变化触发身份变化。
  - 新增 `validate_coupled_cr_observation_binding`：观测必须为 `array_pixels`/`raw_counts`/synthetic E3，坐标与像素边界、介质、模式/曝光 provenance、基准/有效仪器哈希与规范一致；固定仪器参数按固定值核对有效仪器哈希，存在自由仪器参数时不误要求基准与观测哈希相同。
  - `make_coupled_cr_inference_problem` 根据真实光学厚度设置 `transfer_mode`（非零显式 τ 为 `uniform_slab`，零/缺省为 `optically_thin`），`source_hashes` 纳入实验身份、动力学数据/速率表/准入、光学厚度、参数规格及基准/有效仪器；瞬态有效仪器采用曝光窗口长度以与时间线观测哈希一致。
  - 参数单位、支持模式、未知参数和静默忽略检查；外部动力学必须经 `AdmittedKinetics`，合成观测入口拒绝将外部数据标为 `synthetic_simulation`。
- `src/arspectwin/simulate/coupled_cr_sensitivity.py`：谱线窗口无覆盖时不再回退最近像素；输出 `line_coverage_status`（`covered` / `insufficient_coverage` / `not_computable`）与 `line_valid_channel_counts`，未覆盖行记为 NaN；血缘加入完整实验身份与仪器/光学厚度摘要。
- `src/arspectwin/simulate/coupled_cr_inversion.py`：清单 schema 升至 `1.1.0`，只读兼容 `1.0.0`；严格拒绝非标准 JSON 常量；`_json_value` 支持 0 维数组并显式序列化非有限值；验证器交叉核对 problem/result 身份、接受标志与 verdict/status/满秩、条件数有限性，并允许无效通道上的非有限观测值。
- `src/arspectwin/platform/m1_http.py` 及平台 HTTP/原子 IO 辅助：Windows 共享文件读取重试（`read_json`、`file_sha256`）、曝光浏览器运行状态读写锁串行化、拒绝请求时非阻塞有界排空正文（`select` + `read1`）避免未读正文导致 `WinError 10053`/RST；不删除或放宽既有测试。

## 验收与边界

- 新增 `tests/test_v012b_scientific_contract.py` 6 项：坐标/介质/像素边界/观测类型/provenance 绑定负例；运行身份随速率/时段/网格/τ 变化与问题源哈希；固定与自由仪器参数绑定语义；单位/模式/消费与瞬态曝光拒绝；波段外与覆盖不足谱线标记；归档 schema 兼容/严格 JSON/AdmittedKinetics 边界。
- 定向 B/C/D/A + 平台 HTTP/归档/恢复/配置集成测试 74 passed；平台 HTTP 关键拒绝与并发用例连续 5 轮通过；Ruff、mypy 496 文件、19 项架构守卫 failed: 0、导入边界 modules=496 package_edges=127；`contract_v2.py` blob 保持 `7a450905fba892d1a7f920458a69256384c46160`。
- 全部为 synthetic 夹具；未下载/导入受限数据；未改冻结产物/真实模型门禁；层 D `BLOCKED`、`m2_eedf` `unreviewed`、`EXP-AR-v1.0.0` `PAUSED / BLOCKED`。

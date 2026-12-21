# 全栈后端状态码与可观测性约定

更新：2026-12-06（暂无对应 `.en.md` 版本）

本说明统一记录 ArSpecTwin 全栈后端（`backend/`）的 HTTP 状态码语义、`/status` 缺失清单字段、路径脱敏规则与产物校验边界。

## 1. HTTP 状态码语义表

| HTTP 状态码 | 适用场景 | 典型端点 | 约定 |
|---|---|---|---|
| `200 OK` | 正常返回、健康检查、以及**资源可用性探针** | `GET /api/health`、全部 `GET /api/.../status`、正常计算/查询端点 | 缺本地科研产物或公开数据库时，`/status` **必须返回 200** 且 `available=false`，绝不伪造 `available=true` |
| `400 Bad Request` | 门户启动请求的未知门户名或缺少必填 CLI 参数 | `POST /api/portals/{name}/launch` | 仅用于白名单外门户名或 CLI 参数构造失败（如以 `-` 开头的 flag 注入、负整数） |
| `404 Not Found` | 未知路由、未知已保存报告种类、未知产物文件名或不存在的 `run_id` 目录 | `GET /api/m2/saved/{kind}/*`、`GET /api/m{1,2}/simulator/runs/{run_id}/artifacts/{name}`、`GET /api/broadband/ar-i/runs/{run_id}/artifacts/{name}`、`POST /api/broadband/ar-i/runs/{run_id}/validate` | 仅白名单内的产物文件名可下载，目录外或未登记名称一律 404 |
| `409 Conflict` | **本地数据/产物边界阻塞**或产物哈希校验失败 | 全部 13 个历史只读页的 `catalog/metadata/views/download`、`/api/m{1,2}/simulator/{catalog,run}`、`/api/broadband/ar-i/{catalog,run}`（含缺本地 Ar II 导出却请求 `include_ar_ii=true`）、`/api/m1/recovery-sim/run`、`/api/experiment/inspect-intake`（清单或数据根缺失）、篡改后 `/validate` | 表示当前机器缺少必需本地产物、或产物自检失败；绝不返回零数组或空曲线冒充数据 |
| `422 Unprocessable Entity` | 请求体 Pydantic 校验失败、参数越界、非法 `run_id`、路径穿越、模型前提不满足、门户子进程启动失败 | `POST /api/run/*`、`POST /api/m{1,2}/simulator/*`、`POST /api/broadband/ar-i/*`、`POST /api/m1/recovery-sim/run`、`POST /api/experiment/inspect-intake`、`POST /api/portals/{name}/launch` | 例如 `run_id` 非 12 位十六进制、`../` 路径穿越、显示波段超出仪器覆盖、非纯 Gaussian ILSF 传入解析算子 |
| `503 Service Unavailable` | 前端静态构建缺失或半成品（缺 `frontend/dist/index.html` 或 `assets/`） | `GET /`（生产托管模式） | 不在启动时崩溃，返回 `{"status": "frontend_not_built", "message": ...}` |

## 2. `/status` 可观测性载荷约定

全部 13 个历史报告只读页及新增公开库模拟器（`broadband/ar-i`、`m1/simulator`、`m2/simulator`、`m1/recovery-sim`）的 `GET .../status` 统一遵守以下规则：

- `available: bool`：仅当必需本地产物或公开数据库全部存在且校验通过时为 `true`。
- `message: str | None`：可用时为 `null`；阻塞时给出脱敏后的错误说明。
- `missing: list[str]`：可用时为 `[]`；因缺失本地文件/目录阻塞时，以**仓库相对 POSIX 路径**列出缺失项（例如 `reports/m1_exposure_jobs_20261007_v0.1.0/exposure-jobs.manifest.json`），便于跨机排查。
- **相对路径硬约束**：`config`、`reports_root`、`missing`、`message` 以及 `run` 服务的 `archive`/`receipt`/`restored` 均只输出仓库相对路径（经 `backend.runs.display_path` / `sanitize_paths` 处理），**不得回显本机绝对路径**（如 `C:\Users\...`）。

## 3. 常见 `reason_code` 与边界说明

- `run_id_invalid` / `run_path_invalid`：`run_id` 非 `execute` 签发的 12 位小写十六进制，或解析路径逃逸 `runs/`（含 Windows 目录联接 junction）。
- `run_config_hash_mismatch` / `run_result_invalid`：D6 合成运行配置哈希不匹配或输出数组未通过语义契约重算。
- `reports_root_missing`：运行规格指定的 `reports_root` 不存在。
- `tau_derivation_requires_calibrated_density`：真实光学厚度 $\tau$ 推导保持显式阻塞，直到提供经审核的标定数密度与截面。

`POST /api/m2/simulator/eedf-rates` 在原子或截面来源缺失、哈希漂移或通道不全时返回 `409`，在分布结构、归一化或未覆盖概率不合格时返回 `422`。请求和响应字段见 [M2 电子能量分布速率诊断](m2/m2_eedf_rates.zh.md)。

V0.9.3 的 `GET /api/scene-lab/virtual/runs/{run_id}/configuration` 在归档缺少结构化科研输入或完整性校验失败时返回 `409`。不存在的运行返回 `404`。`POST /api/scene-lab/virtual/spec/sweep-axes` 对请求结构无效返回 `422`，对结构有效但固定配置超出算子适用域返回 `200` 及空轴列表。真空 Ar 宽波段连续谱的唯一阻塞为电子数密度为零时，仍提供严格正值的电子数密度轴。`POST /api/scene-lab/virtual/sweep` 对模型不消费的扫描轴和越界工况返回 `422`。`POST /api/scene-lab/virtual/adapt-instrument-window` 在提供的 `source_wavelength_medium` 与仪器介质不同时返回 `422`。

### D6 产物校验的信任边界（O1）

`validate_run_artifact`（以及 M1/M2 模拟产物的独立 `/validate`）校验包内 `manifest`、`receipt`、配置快照与 NPZ 数值数组的**内部自洽性与意外损坏/单文件篡改**；该机制不包含外部非对称密码签名，因此**不抗有意同时全量重写整包 manifest、receipt 与数组文件的恶意伪造**。科研发布或跨机构交接仍须依赖独立留存的顶层哈希与人工复核。

## 前端同步接口补充（2026-12-21，V0.16）

- `POST /api/diagnostics/species-recovery`：422 用于非法/缺失物种、非 `boltzmann_upper_column` 组分、非通用物种模型、数组/边界/NaN/Infinity 请求；成功返回 200 及 `evidence_level`（E3/E2）、`synthetic_test_only`、`simulation_assumption_only=true`、`experimental_validation=false`、`scientific_validation=not_validated`；拒诊以 200 `status=blocked` 与 `blocking_reasons`/`reason_code` 表达，不伪造拟合值。
- `GET /api/experiment/research-preparation/status`：只读接口边界状态；`offline_adf_parsers_exposed=false`，`experimental_validation=false`。
- `POST /api/experiment/research-preparation/inspect`：路径逃逸/符号链接或 junction/非法相对路径 422；缺失清单/数据根目录/文件、哈希不匹配或准备数据损坏 409；缺标定/缺授权等科学准备阻塞以 200 `report.status=blocked_*` 与 `missing_reasons` 返回，且不返回宿主机绝对路径。
- `POST /api/run/research-workflow/report`：请求结构/理论数组配对/路径非法 422；缺失或损坏文件 409；未提供诊断回调时返回 200 `status=blocked`、`blocked_reason=authoritative_diagnosis_provider_not_configured` 与 `parameter_diagnosis=not_configured`；原理比较/网格阻塞逐阶段如实返回，不隐式重采样。
- `POST /api/run/research-workflow/validate-archive`：路径非法 422；缺失/篡改/哈希不匹配/非严格 JSON（含 NaN/Infinity）409；成功仅返回脱敏摘要与阶段证据，不修改归档。
- 全局请求校验错误处理器对含 `NaN`/`Infinity` 的输入稳定返回 422 严格 JSON，不再因错误响应序列化失败。

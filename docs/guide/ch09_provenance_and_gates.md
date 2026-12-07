# 第 9 章｜可追溯性、防静默错误与实验门禁

> [← 上一章：CLI 与 Python API 自动化指南](./ch08_cli_and_python_api.md) · [返回总目录](./README.md) · [下一章：软件架构扩展与二次开发指南 →](./ch10_architecture_and_extension.md)

![F5 可追溯性与实验门禁](../assets/project_overview_16x9_20261206/figures/f5_provenance_experiment_gate_zh.png)

## 9.1 防静默错误的三道工程闸门

科研计算软件最危险的故障不是程序崩溃，而是**程序正常退出并画出了漂亮曲线，但背后的数据、哈希或边界条件已经悄然失真**。ArSpecTwin 在全栈链路中设置了三道硬闸门：

### 闸门 1：原始数据清单强校验与行尾冻结

- **清单绑定**：所有外部原子与截面文件在 `data/manifests/*.yaml` 中登记来源、版本、访问日期、许可与 `sha256`；运行前由 `src/arspectwin/atomic/manifest.py` 逐字节复算，缺失或失配直接拒绝执行。
- **行尾字节冻结**：仓库 `.gitattributes` 首行固定 `* -text` 并设置 `core.autocrlf=false`。由于多处文本报告、清单与配置快照直接参与 SHA-256 计算，任何自动 CRLF/LF 转换都会改变字节并破坏内容哈希；禁止批量转行尾或 `git add --renormalize`。

### 闸门 2：运行产物落盘、独立 `/validate` 与路径安全

- **受限 `run_id` 与目录断言**：全栈执行端点签发 12 位十六进制 `run_id`，服务层（`backend/runs.py`）通过 `resolve()` 强断言目标路径严格落在 `runs/` 根目录内，防范路径穿越与目录联接（junction）逃逸。
- **独立 `/validate` 篡改拒绝**：每个运行目录保存完整产物与 SHA-256 清单；`/validate` 端点不信任缓存状态，而是逐文件重算磁盘哈希，即便对 NPZ 或 CSV 追加 1 字节也会立刻判定篡改并拒绝。
- **宿主机路径脱敏**：所有 `/status`、错误响应及 `/api/runs/{backup,restore}` 载荷均经过 `sanitize_paths` 脱敏，仅返回仓库内相对 POSIX 路径，不泄露宿主机绝对路径。

### 闸门 3：缺失即阻断与零伪造契约

- 缺本地科研产物或公开数据库时，`GET /status` 返回 HTTP `200` 且 `available = false`（附脱敏摘要与仓库相对路径 `missing` 清单）；
- `catalog` / `metadata` / `views` / `run` / `download` 等数据端点统一返回 HTTP `409`；非法物理参数（如非正温度、非法波段、不兼容 ILSF）返回 HTTP `422`；
- **硬红线**：任何路径都绝不返回零数组、空曲线或默认占位数值冒充有效科学结果。完整状态码契约见 [docs/backend_error_codes.zh.md](../backend_error_codes.zh.md)。

## 9.2 `EXP-AR` 真实实验接口与人机分离门禁

真实实验数据的接入与模拟链路在代码与审批上彻底隔离（核心位于 `src/arspectwin/experiment/`、`gates/`、`review/` 与 `backend/experiment_interface.py`）：

1. **六类 SI 标定表契约（`EXP-AR-v1.0.0`）**：明确定义波长定标、相对光谱响应、仪器线型函数（ILSF）、暗场、探测器线性度与杂散光六类 SI 表结构，所有表均须带来源版本、访问日期、单位与 SHA-256。
2. **只读接收与干跑校验**：`inspect_experiment_intake` 仅在限定仓库相对路径内只读扫描采集清单与原始 CSV，将每个失败文件保留在审计报告中，永不修改源文件，也不在缺标定时用通用仪器模板顶替。
3. **人机分离审批门禁（Human–Machine Sign-Off）**：
   - 机器只负责生成不可变的核查包（状态为 `ready_for_human_review` 或 `pending_human_review`）；
   - 物理输入批准、实验验证结论与阶段门晋级必须由人工另建签署文件并绑定核查包哈希；
   - `gates` 与 `review` 层严禁任何代码自动将候选截面数据或模拟结果晋级为“已验证”。

---

> [← 上一章：CLI 与 Python API 自动化指南](./ch08_cli_and_python_api.md) · [返回总目录](./README.md) · [下一章：软件架构扩展与二次开发指南 →](./ch10_architecture_and_extension.md)

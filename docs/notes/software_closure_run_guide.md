# 软件闭环统一运行与便携恢复指南

时间：2026-12-03 17:55:42 +08:00

## 1. 范围与边界

D6 新增统一 `RunSpec`、synthetic 执行、产物完整性验证、便携 ZIP 备份与恢复。它复用 D2 谱契约、D3 forward 管线、D4 合成扫描和 D5 拟合边界，不替换任何旧 CLI、旧函数签名或旧默认数值路径。

本指南中的所有 synthetic 谱线、τ、仪器响应和计数均为软件测试数据，不是原子数据、设备标定、真实光学厚度、实验协方差或科学验证。

| 项目 | 本实现的行为 |
|---|---|
| L2 旧默认 | 保持不变 |
| 缺 `reports_root` | `blocked/reports_root_missing` |
| 配置哈希不符 | `blocked/run_config_hash_mismatch` |
| 输出目录已存在 | 拒绝，不覆盖 |
| 非 synthetic 配置 | 拒绝 |
| 真实 τ 推导 | 继续由 D3 显式 blocked |
| 真实硬件采集 | 继续由 D4 显式 blocked |
| 真实实验拟合 | 继续受 D5 审批、provider 与预算门禁约束 |
| 恢复已完成 run | 验证身份后恢复，不自动续算 |

## 2. RunSpec

`RunSpec` 包含四个核心字段：

```json
{
  "schema_version": "1.0.0",
  "config": "C:/path/to/synthetic_run_config.json",
  "output": "C:/path/to/new-output-directory",
  "reports_root": "C:/path/to/existing-reports",
  "expected_sha256": "sha256:<64 lowercase hex>"
}
```

- `config` 必须是显式 `synthetic_test_only: true` 的配置。
- `expected_sha256` 推荐填写；填写后按文件字节严格校验。
- `reports_root` 必须已经存在，防止在错误项目根下静默运行。
- `output` 必须不存在；执行失败会保留带 `blocked` receipt 的部分目录，便于审计。
- 产物 manifest 只保存相对 POSIX 路径，不保存机器绝对路径。

仓库内示例配置：`tests/fixtures/synthetic_run_config.json`。

## 3. CLI

```powershell
arspec run validate C:/path/to/run.json
arspec run synthetic C:/path/to/run.json
arspec run validate-artifact C:/path/to/output
arspec run backup C:/path/to/output C:/path/to/run.zip
arspec run validate-portable C:/path/to/run.zip.receipt.json C:/path/to/run.zip
arspec run restore C:/path/to/run.zip C:/path/to/restored-output
```

成功时输出 JSON 摘要；验证失败、缺输入或身份不符时输出错误并非零退出。

## 4. 产物与身份

一次完成的 synthetic run 包含：

| 文件 | 内容 |
|---|---|
| `run.input.json` | 配置快照、原始 UTF-8 配置字节、配置哈希、绝对路径省略声明 |
| `result.npz` | forward、仪器像素、扫描中心/时间轴、计数与期望计数 |
| `result.json` | synthetic 标记、数组名/dtype、守恒审计、扫描形状 |
| `manifest.json` | 上述产物的相对路径、字节数和 SHA-256 |
| `receipt.json` | 状态、起止时间、输入/manifest 哈希、产物数量、内容哈希 |

`validate-artifact` 会重建 receipt 内容哈希、核对 manifest 哈希、输入快照哈希、完整产物清单和每个产物 SHA-256；同时从保存的原始配置字节重算哈希并解析，要求解析结果与 synthetic 配置快照完全一致。任何数组篡改、额外未列出文件、嵌套同名控制文件或 receipt 修改都会拒绝。

## 5. 便携备份与恢复

备份生成 `run.zip` 与 `run.zip.receipt.json`。ZIP 内只包含运行产物、manifest 和 receipt；sidecar 绑定 ZIP 字节哈希、manifest 身份和原 run receipt 身份。

恢复执行以下顺序：

1. 要求恢复目标和 sidecar 均不存在。
2. 拒绝绝对路径、`..`、反斜杠、盘符、重复条目和符号链接。
3. 限制条目数量和声明总字节数。
4. 先完整读取并逐项核对 manifest 中的大小与 SHA-256。
5. 拒绝未列入 manifest 的额外条目。
6. 全部验证通过后才创建恢复目录并写入文件。
7. 再次调用 `validate-artifact`，生成独立恢复 receipt。

恢复先写入同目录下的独立 staging 目录，验证通过后才原子改名为目标；恢复 receipt 也先写临时文件再改名，若最终改名失败会把目标回退到 staging。失败时不会留下名为最终目标的残缺目录，但会保留 staging/临时 receipt 路径供审计，不自动删除。

恢复不修改原 run，不自动续算，不把 synthetic 结果提升为科学验证。

## 6. 验收命令

```powershell
.venv/Scripts/python.exe -m pytest tests/test_unified_run.py -q
.venv/Scripts/python.exe -m pytest tests/test_unified_run.py tests/test_bounded_fit.py tests/test_multistart.py tests/test_forward_pipeline.py tests/test_scan_acquisition.py tests/test_spectral_contract_v2.py tests/test_experimental_likelihood.py tests/test_experimental_instrument_context.py -q
.venv/Scripts/python.exe -m ruff check .
$env:MYPYPATH = "src"; .venv/Scripts/python.exe -m mypy src
arspec run --help
```

D6 定向测试覆盖正负门禁、synthetic 执行、receipt/manifest/数组篡改、ZIP 路径穿越、额外条目、便携往返和 CLI 帮助。最终全量测试结果记录在 `docs/software_closure_delivery_20261203.md`。

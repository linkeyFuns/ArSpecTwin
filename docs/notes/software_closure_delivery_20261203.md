# ArSpecTwin 软件闭环交付记录

时间：2026-12-03 18:29:11 +08:00

## 1. 交付结论

D1–D6 软件闭环已全部实现并集成到 `feat/software-closure`。L2 旧默认、旧函数签名、旧 CLI 和旧数值路径保持不变。真实 τ 推导、真实设备标定、真实硬件采集和真实实验协方差/授权不足处继续显式 `blocked`，未伪造数据或实验验证。

本交付未推送远程、未合并 `main`、未执行正式高级模型审查。

## 2. 提交清单

| 阶段 | 提交 | 内容 |
|---|---|---|
| D1 | `5e25811` | EEDF 泛化与温度速率工作流补强 |
| D2 | `eca83d8` | 显式谱契约 v2、Jacobian、守恒门禁与合成金样本 |
| D3 | `21065a1` | 来源/哈希绑定 τ 与版本化 forward 管线 |
| D4 | `9389f10` | 通用扫描采集契约与 synthetic 回放 |
| D5 | `885e8b1` | 有界 WLS/multistart/实验拟合适配与门禁 |
| D6 | `822d04c` | 统一 RunSpec、CLI、产物身份与便携恢复 |
| 映射记录 | `e2da9b6` | D2–D5 集成分支 SHA 映射 |

阶段 0 的 12 个原 SHA → 新 SHA 映射见 `docs/software_closure_sha_map.md`。回退指针：

```text
backup/pre-closure-20261203 -> 7a03e5bd885e157ef94aa6c7745f6b75798e7665
```

## 3. 主要交付物

| 类型 | 文件 |
|---|---|
| D2 契约 | `src/arspectwin/spectra/contract_v2.py` |
| D2 金样本 | `tests/fixtures/spectral_v2_golden.json` |
| D3 τ/forward | `src/arspectwin/spectra/tau.py`、`src/arspectwin/spectra/forward.py` |
| D4 扫描 | `src/arspectwin/instrument/acquisition.py` |
| D5 拟合 | `src/arspectwin/infer/bounded_fit.py` |
| D6 运行 | `src/arspectwin/run.py` |
| D6 便携恢复 | `src/arspectwin/portable.py` |
| D6 示例配置 | `tests/fixtures/synthetic_run_config.json` |
| D6 测试 | `tests/test_unified_run.py` |
| 使用指南 | `docs/software_closure_run_guide.md` |
| 任务记录 | `TASKS.md`、`tasks/todo.md` |

## 4. 验收结果

### 定向与交叉回归

| 范围 | 结果 |
|---|---|
| D1 | 27 passed |
| D2 | 50 passed |
| D3 | 29 passed |
| D4 | 25 passed |
| D5 | 67 passed |
| D6 | 23 passed |
| 阶段 0 交叉回归 | 161 passed, 1 skipped |

### 静态与 CLI 门禁

- `ruff check .`：通过。
- `mypy src`：400 个源文件无问题。
- `git diff --check`：通过。
- `arspec run --help`：通过，包含 `validate`、`synthetic`、`validate-artifact`、`backup`、`restore`、`validate-portable`。

### 最终 CI 等价全量

命令：

```powershell
.venv/Scripts/python.exe -m pytest -q -m "not local_reports and not local_raw_data and not local_processed_data and not requires_pwsh and not requires_prepared_venv"
```

实际结果：

```text
3169 passed, 37 skipped, 334 deselected, 5 warnings, 0 failed
duration: 1103.59s (18m23s)
```

5 个警告均为既有 Matplotlib 警告：`set_bad` 弃用与无标签图例警告。37 个跳过项主要为本机未分发的 source-bound 数据/模型，以及当前账户无符号链接权限。

该结果是 CI 等价过滤全集，不等同于依赖本机科研产物的未过滤全集、Linux 全量、真实实验验证或正式高级模型审查。

## 5. D6 身份与安全边界

- 配置一次读取为字节快照；哈希校验、解析、执行与记录使用同一份字节。
- 产物验证重建 receipt/manifest/输入/数组 SHA-256，并解析原始配置字节核对 synthetic 语义。
- 嵌套同名控制文件也进入清单，不允许隐藏额外产物。
- ZIP 拒绝绝对路径、`..`、反斜杠、盘符、符号链接、重复条目、大小写别名、文件/目录冲突和未列出文件。
- 备份目标不得位于源 run 内。
- 恢复先写 sibling staging，验证后改名；sidecar 改名失败时回退目标，不自动删除审计残留。
- synthetic receipt、manifest、input、result 和 portable sidecar 均不得宣称已执行科学验证。

## 6. 保留的科学边界

| 项目 | 状态 |
|---|---|
| L2 旧默认 | 保持 |
| 真实 τ 推导 | `blocked/tau_derivation_requires_calibrated_density` |
| 真实扫描缺标定 | `blocked/scan_calibration_missing` |
| 真实硬件采集 | `blocked/scan_real_hardware_not_authorized` |
| 实验拟合授权/协方差/预算 | 显式门禁，不自动放行 |
| synthetic/test-only | 仅用于软件验收 |

## 7. 后续动作

软件闭环开发已结束。远程推送、`main` 合并、正式高级模型审查和真实资料接入均留给用户决定；本交付不自动执行。

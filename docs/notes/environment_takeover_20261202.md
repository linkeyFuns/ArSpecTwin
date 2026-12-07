# 开发环境与跨平台基线（2026-12-02）

本文记录 ArSpecTwin 在第二台开发机接管后的实际环境、依赖版本和已验证范围。
项目仍以 `pyproject.toml` 的版本范围为准；下表是本次实测，不代表永久冻结。

## 1. 主机与解释器

| 项 | Windows 开发机 | Linux 验证环境 |
|---|---|---|
| 系统 | Windows 11 10.0.26300 | WSL2 Ubuntu 26.04（glibc 2.43） |
| Python | 3.13.17 | 3.13.18（uv 独立安装） |
| 环境目录 | 项目内 `.venv` | 项目内 `.venv-linux`（被 `.gitignore` 忽略） |
| 安装方式 | `py -3.13 -m venv .venv` + `pip install -e ".[dev]"` | `uv venv --python 3.13` + `uv pip install -e ".[dev]"` |

Windows 上另按 `docs/BASELINE_20261202.md` §5.4 建立了被 Git 忽略的目录联接
`.venv-engineering-20261023 → .venv`，供仍硬编码该路径的历史工作流使用。

## 2. 关键依赖实测版本

两套环境的主要版本一致：

| 包 | 版本 |
|---|---|
| numpy | 2.5.5 |
| scipy | 1.18.1 |
| pydantic | 2.14.4 |
| pytest | 8.4.2 |
| matplotlib | 3.11.2 |
| typer | 0.29.3 |
| PyYAML | 6.0.4 |
| PySide6（desktop extra） | 6.12.1 |
| ruff | 0.17.6 |
| mypy | 1.20.2 |
| hypothesis | 6.170.27 |

完整 Windows 列表由 `pip freeze --all` 生成；其中 `arspectwin` 为可编辑安装，
不把本地路径写入仓库。依赖仍只有下限/上限，没有项目级锁文件；跨机精确复现需
按本表对齐或另行引入锁文件（待决定）。

## 3. 已验证命令与结果

通用冒烟（两平台均无本地产物依赖）：

```bash
python -m pytest tests/test_simulate_m1.py tests/test_m2_forward_replay.py -q
```

- Windows：`8 passed`。
- Linux：`8 passed`（与上条同组运行，整体结果见下）。

Linux 定向验证：

```bash
.venv-linux/bin/python -m pytest tests/test_simulate_m1.py tests/test_m2_forward_replay.py \
  tests/test_test_isolation.py tests/test_engineering_configuration.py \
  tests/test_4s_mixing.py tests/test_ngfsrdw_comparison.py -q \
  --basetemp=/tmp/pt-linux-stage1
```

结果：`17 passed, 16 skipped`。跳过项为缺 `reports/` 与 `data/raw/` 的标记用例，
说明 `tests/conftest.py` 在 Linux 上同样生效。另在 Linux 运行
`tests/test_atomic_io.py` 与 `tests/test_replace_with_retry.py`：`4 passed`。

CI 等价过滤命令：

```bash
python -m pytest -m "not local_reports and not local_raw_data and not local_processed_data and not requires_pwsh and not requires_prepared_venv"
```

Windows 本轮最终结果：**2788 passed / 2 failed / 39 skipped / 330 deselected**
（16 分 16 秒）。两个失败见 §4，单独复跑均通过；该计数不包含缺 `reports/`/`data/`
而被 marker 排除的用例，也不代表历史科研产物已复现。该命令要求从项目根目录执行，
因为 `pyproject.toml` 的 `--basetemp` 是相对路径。

## 4. Windows 文件锁偶发项

本机 CI 等价全量运行中曾出现两个间歇失败：

- `test_m1_common_band_dataset.py::test_file_export_preserves_every_slot_truth_group_split_and_covariance`
- `test_m1_exposure_browser.py::test_concurrent_same_key_runs_once`

两者均在 `os.replace`/`Path.replace` 处报 `PermissionError: [WinError 5]`，路径位于
项目外的 pytest 临时目录。单独运行均通过（文件导出用例另做 5 轮重复），同一用例在
不同轮次有时通过、有时失败。

**根因已由独立探针确认**：在 Windows 上，目标文件仍被 Python 默认 `open` 持有时，
`os.replace` 抛 `PermissionError`（WinError 5）；关闭句柄后同一替换立即成功。并发读取
`run.state.json`/设计状态即可触发，Linux rename 不受打开读者影响。

处置：新增 `src/arspectwin/atomic_io.py::replace_with_retry`（默认 50 次、每次 20 ms，
只重试 `PermissionError`，预算耗尽后原样抛出），接入 `platform/m1_native_jobs.py::atomic_json`、
`simulate/m1_shared_design.py::_write_state`，以及 `datasets/`、`infer/`、`learn/`、`simulate/`
中其余裸 `os.replace` 状态写入点，共 10 处（另有 8 处 `Path.replace` 未统一改造）。
新增 `tests/test_replace_with_retry.py` 覆盖
“两次失败后成功”“预算耗尽重抛”“非法预算”。这不是放宽验证：持续锁仍会失败。

最终全量仍出现两类 Windows 并发残余，未通过重跑掩盖，单独运行均通过：

- `test_m1_exposure_browser.py::test_concurrent_same_key_runs_once`：4 线程并发提交时，
  读侧 `open(run.state.json)` 报 `PermissionError: [Errno 13]`。写入重试只保护替换，
  不能保护并发读；本轮未改读侧语义。
- `test_m2_platform.py::test_source_drift_and_platform_busy_reject_submission`：
  本地 HTTP 连接被中止（`ConnectionAbortedError: WinError 10053`），属套接字时序竞争。

## 5. 未验证边界

- 本机只恢复了 Puech 截面与 NIST Ar I 原始导出，以及由后者重建的原子快照；
  没有完整历史 `reports/`、NGFSRDW 截面或真实实验数据，不能复现全部历史报告。
- 当前 `reports/` 是 10-08 子集加本轮 `stage2_*` 新运行，**不是完整历史数据**；
  不要用当前全库通过率作为科研回归基线。
- GitHub Actions 尚未实际运行；`workflow_dispatch` 手动全集任务同理。
- Linux 仅验证了合成冒烟、隔离逻辑和标记跳过，未跑 Linux 全量，也未验证历史工作流。
- 本记录不构成物理模型、仪器标定或实验精度验证。

## 6. 阶段2本机最小复现（2026-12-02）

数据来自 `D:\DesktopCleanup_Backup\20261202_1633\Desktop_Local\等离子体模拟平台搭建`
的 Git 对象（两个 302 MB 快照 ZIP，blob `72c6117…`、`e469f12…`），仅恢复：

- `data/raw/lxcat_puech_ar_complete_20260911.txt`
  sha256 `8d46eb21c505edba1c30010cd5bfe99f8d456b94f589d57d59effd9b38bec918`
- `data/raw/nist_asd_ArI_nist_export_20260911.txt`
  sha256 `a98efe5112c01c55deb85c2e3583f5e0e8989b8233f5276480338e49d0c03cb5`

用 `arspec data import-nist-asd ... --access-date 2026-09-11` 重建
`data/processed/ar_i_4p4s_650_950_nist_asd_5.12_20260911.yaml`，sha256
`5a1c04be…`，与 `ar_i_m1_forward_recipe_v0.1.0.yaml` 锁定的快照哈希完全一致。

运行结果：

- `run-m1-forward-recipe`：2/2 步完成，预览 2048 像素/12 线，三场景均 success；
  `validate-m1-forward-recipe-run` 通过。
- `run-m1-detector-source-recipe`：30/30 阶段完成；
  `validate-m1-detector-source-recipe-run` 通过。
- `run-m1-detector-pipeline`：8/8 试筛步骤完成，含像素/电子学配对反演；
  `validate-m1-detector-pipeline` 通过。像素档 4096/8192 为 `pilot_pass`，
  2048 为 `interior_only`；电子学基线/转换系数档 pass，读噪 30 counts 档 `pilot_fail`、
  满阱 10000 counts 档出现饱和。失败与饱和均保留，属模拟筛选，不是实测仪器性能。
- 篡改拒绝：把配方中的快照 hash 改为全零后，运行在创建输出目录前报
  `input hash mismatch`；向 `spectrum-preview.npz` 追加字节后，
  `validate-m1-forward-recipe-run` 返回非零并报文件哈希不同；恢复原文件后重新通过。

**B5 未消失**：forward 清单 `steps[].files[].path` 与 detector 顶层
`source_run_path` 仍是 `C:\Users\15418\...` 绝对路径；复制报告到其他机器会失去
可验证性。本机的跨机复现路径是“从原始输入重跑”，不是搬运 `reports/`。
历史报告路径重绑定仍需按 `TASKS.md` B5 获批后才能改证据语义。数据许可仍按
`docs/provenance/DATA_LICENSES.md`：NIST/LXCat 来源未获再分发或商用授权。

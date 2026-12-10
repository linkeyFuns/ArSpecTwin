# 接入第二台开发机

本文说明如何让另一台机器（Windows 笔记本 / Ubuntu 主机 / 云服务器）上的编程智能体
接管本项目并继续开发。目标不是"把环境配好"，而是**让那台机器上的智能体能独立判断
"我改坏了没有"**。

## 1. 一次性准备（人在那台机器上做）

### 1.1 授予仓库访问权（私有仓库必须）

在目标机器上生成密钥（已有可跳过）：

```bash
ssh-keygen -t ed25519 -C "arspec-<机器名>"
cat ~/.ssh/id_ed25519.pub
```

把公钥内容加到 GitHub → **Settings → SSH and GPG keys → New SSH key**。
需要推送就选账号级 SSH key；只读则可用仓库的 Deploy key（不勾 write access）。

验证：

```bash
ssh -T git@github.com
# 期望输出：Hi <用户名>! You've successfully authenticated...
```

### 1.2 克隆

```bash
git clone git@github.com:linkeyFuns/ArSpecTwin.git
cd ArSpecTwin
```

首次 clone 约 15 MB 打包对象、工作区合计约 48 MB / 2690 个文件，通常 1 分钟内完成。

## 2. 环境（可以让智能体自己做）

### Windows

```powershell
# 确认 python 指向 3.12 或 3.13，再创建项目环境。
python --version
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

### Ubuntu / Debian

```bash
sudo apt install -y python3.13 python3.13-venv   # 22.04 需 deadsnakes，24.04 自带 3.12
python3.13 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
```

项目要求 `>=3.12,<3.14`，3.12 与 3.13 都验证过（CI 双矩阵）。

### 验证环境可用

```bash
.venv/bin/python -c "import arspectwin; print(arspectwin.__name__)"
.venv/bin/python -m arspectwin.cli --help 2>/dev/null || .venv/bin/arspec --help
.venv/bin/python -m pytest tests/test_simulate_m1.py tests/test_m2_forward_replay.py -q
```

最后一条应输出 `8 passed`：这两个文件使用合成输入，不依赖 `reports/` 或 `data/`。
**不要**用 `tests/test_4s_mixing.py` 作为新机器冒烟测试——它需要 `data/raw/` 和
`reports/` 中的本地产物，干净克隆上会被 marker 跳过（见 `tests/conftest.py`）。
**不要**在这一步跑全库，它会显示几十个本地产物相关跳过或历史失败，不是环境问题。

## 3. 那台机器上"能做什么、不能做什么"

这是接入时最容易误判的部分。

| 能力 | 可行 | 说明 |
|---|---|---|
| 读代码、改代码、跑单元测试 | ✅ | 不依赖产物的测试全部可跑 |
| 独立计算、生成新产物 | ✅ | 但产物只在那台机器上，不入库 |
| 与历史结果逐位比对 | ❌ | 缺 `reports/`，且清单内嵌 Windows 绝对路径 |
| 启动工作台 | 可启动 | 安装项目与前端依赖后可启动 FastAPI，缺数据的页面会报 blocked。特定旧门户需要历史报告与准备环境 |
| 跑 CI 等价测试 | ✅（过滤后） | 已用 marker 排除缺本地产物的用例；通过不代表历史产物已复现，见 [B3 历史记录](../tasks/todo.md) |

**关键**：把 `reports/`（1.1 GB）复制过去也**解决不了**问题。清单里存的是
`C:\Users\15418\OneDrive\...` 这样的绝对路径，换了机器路径不匹配，校验仍然失败。
这是 `TASKS.md` B5 记录的设计缺陷，需要改校验口径才能根治。

因此那台机器上的判断标准是：

> 改动前先在该机器跑一次目标文件，记录基线；改动后再跑一次，比较差异。
> 不要用"全库通过率"作为判据。

## 4. 交接给智能体的提示词

在那台机器上打开智能体，粘贴：

```
接管 D:\Projects\ArSpecTwin（或 ~/ArSpecTwin）的 ArSpecTwin 项目。
这是持续开发的科研软件，不是新项目。

先读根目录 AGENTS.md，按 §1 执行接管流程：
README.md → docs/project_status.zh.md → docs/PHYSICS_MODELS.md → docs/ARCHITECTURE.md → tasks/todo.md，
然后检查 git log --oneline -10 与 git status。

本轮只做接管审计，不改代码。输出：
1. 当前分支与最近改动
2. 四条主干数据流在本机的可用性
3. 本机跑不了的测试及原因（对照 AGENTS.md §7 和历史 B3 记录）
4. 你打算接手的任务（从 TASKS.md 选），以及为什么选它

注意：本机没有 reports/ 与 data/raw/，相关用例会被 marker 跳过；仍可能有少量历史失败。
不要为了全绿而删除用例或放宽断言，也不要把它当成你的改动造成的。详见
`docs/environment_takeover_20261202.md`。
```

## 5. 两台机器同时开发的纪律

见 [CONTRIBUTING.md](../CONTRIBUTING.md) §并行开发。三条硬规则：

1. **各自分支，不直接推 main**。推送前先 `git pull --rebase origin main`。
2. **不同时改同一批文件**。按包分工（`kinetics` / `platform` / `infer` …），不要按"前端后端"分。
3. **改动必须能在一台机器上完整验证**。跨机器的结论（"在我这边能过"）不算证据。
4. **切换前完成交接闸门**：提交并推送代码分支，确认 `git status` 干净，追加任务六项记录，
   单独备份 `reports/`、`migrations/`、`outputs/`、`data/raw/`、`data/processed/`、
   `data/calibration/` 并记录来源、版本、SHA-256 和恢复位置。
5. **记录实际模型身份**：Step5 是开发策略名；PR 和任务记录必须写平台、实际模型 ID/版本，
   宿主未暴露时明确写“未暴露”，不得猜测。
6. **接收端先核对再开发**：commit SHA、模型 ID、测试基线、产物备份和未决审查必须齐全；
   不得只传递对话摘要，不得把计算节点作为唯一副本。

## 6. 若要做常驻计算节点

需要 24 小时批量计算时，额外考虑：

- 磁盘：单次全库模拟的产物可达 GB 级，按 `reports/` 当前 1.1 GB 估算。
- 端口：本地平台服务默认 8780 段，多实例需显式指定不同端口。
- 依赖版本必须与主开发机一致，否则产物哈希对不上——用 `pip freeze` 对齐。
- 该节点**不应**成为唯一副本：代码以 GitHub 为准，产物以主开发机为准。

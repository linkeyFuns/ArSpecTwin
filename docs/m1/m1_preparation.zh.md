# M1 模拟准备版：启动、结果清单与交付说明

执行日期：2026-10-03–2026-10-04；执行日志第 77 步。[English guide](m1_preparation.en.md)。

## 1. 先启动，再看结果

在项目根目录的 PowerShell 中执行：

```powershell
./Start-ArSpecTwin.ps1
```

打开 [中文工作台](http://127.0.0.1:8769/index.zh.html) 或
[四轴模拟对照](http://127.0.0.1:8769/scan-comparison/index.zh.html)。
英文入口分别为 `/index.en.html` 和 `/scan-comparison/index.en.html`。
脚本使用自身所在目录定位已有 `.venv` 和配置，因此从其他工作目录用绝对路径调用也可以。
它不下载依赖、不修改执行策略、不打开外部网络端口、不恢复旧任务。

如果 PowerShell 策略不允许执行脚本，不要降低策略；在项目根目录使用等价命令：

```powershell
.venv/Scripts/python -X utf8 -m arspectwin.cli simulate prepare-m1 configs/simulate/ar_i_m1_preparation_v0.1.0.yaml
```

首次启动在当前终端运行服务，保持终端开启。`Ctrl+C` 停止新任务准入，并等待当前 CPU 工作结束。
如果相同配置和入口代码的服务已经运行，命令复用它并返回；不会启动第二个服务。
匹配的服务即使正在计算也不被打断。未知服务占用端口时，命令报错，不结束进程或换端口。
这是一条命令启动，不是已制作的 Windows 桌面安装器。

## 2. 启动器检查什么

```mermaid
flowchart TD
    A[已有项目环境与配置] --> B[只读准备检查]
    B -->|缺文件／来源漂移| C[记录 blocked 原因，不补造数据]
    B -->|ready_to_start| D[独占绑定检查＋本机服务身份]
    D -->|端口空闲| E[既有前台工作台服务]
    D -->|身份一致| F[复用服务，不打断任务]
    D -->|身份无法确认| G[停止启动，不结束其他进程]
    E --> H[查看保存结果／显式提交新模拟]
    F --> H
```

八项检查包括运行环境、严格配置、来源演示、入口实现、页面资源、结果库、模型文件和保存对照。
文件树检查只核对记录的字节哈希，不重新传播光谱、加载数组做物理验收、拟合或训练。
模型文件齐全不等于已经在本步重放了模型预测；真正预测仍沿用原入口的独立检查。

服务身份包括工作台配置、请求模板，以及有序入口模块／页面资源的内容摘要。
身份来自服务启动时冻结的字节，不随当前文件修改而冒充已重启。
探测只向配置内的 `127.0.0.1` 端点发送受限 `GET /api/meta`，不发送写请求或任务令牌。
Windows 空端口可能先连接超时，因此先尝试独占绑定，再识别已有 HTTP 服务。
探测与最终服务绑定之间若有其他程序抢占，正常绑定失败；不会强行夺取端口。

只检查、不启动：

```powershell
./Start-ArSpecTwin.ps1 -CheckOnly
./Start-ArSpecTwin.ps1 -CheckOnly -ReportPath reports/my_preparation_check_v0.1.0.json
```

报告目标必须是新文件，且不能位于科学输入、来源演示、任务、结果库或模型目录内部。
检查失败也保留原因；保存前再次核对来源。报告是检查时刻的本机快照，不保证未来文件永远可用。
历史失败和损坏任务留在清单中；非必需历史任务的失败不阻止查看其他结果，也不会自动重跑。

## 3. 当前文件与结果清单

以下路径均相对于项目根目录；服务的访问白名单不等于整个仓库的文件浏览器。

| 内容 | 路径／入口 | 用途 |
|---|---|---|
| 一条命令启动 | `Start-ArSpecTwin.ps1` | 调用已有项目 Python，不创建另一套运行环境 |
| 准备配置 | `configs/simulate/ar_i_m1_preparation_v0.1.0.yaml` | 绑定工作台，要求已有四轴结果 |
| 工作台配置 | `configs/simulate/ar_i_m1_workbench_v0.1.0.yaml` | 固定回环端口、来源、任务目录、结果库和模型注册表 |
| 来源演示 | `reports/pre_experiment_ar_i_m1_simulation_demo_v0.1.0/` | 已有 M1 来源和仪器假设；不是实验标定 |
| 历史／新任务 | `reports/pre_experiment_ar_i_m1_workbench_jobs_v0.1.0/web-…/` | 冻结请求、持久状态、完整像素计数与独立报告 |
| 四轴对照 | 任务根目录下 `scan-comparison.v0.1.0/` | 12 工况、24 条记录、432 窗口；[详细说明](m1_scan_comparison.zh.md) |
| 扩展结果库 | `reports/pre_experiment_ar_i_m1_expanded_portal_v0.1.0/` | 已保存 200 条观测的只读页面 |
| 模型注册表 | `configs/learn/ar_i_m1_job_models_v0.1.0.yaml` | 三类模型、旧／新版本共六个实例；不自动选模或训练 |
| 完整执行历史 | `docs/progress.md`、`docs/execution_log.zh.md` | 每步的实际工作与证据，不把旧检查当新成果 |
| 本步证据 | `reports/m1_preparation_delivery_20261003_v0.1.2/` | 准备报告、代码 wheel、独立安装检查；旧试运行证据保留 |

当前准备报告：八项检查均为 ready，绑定 331 个输入文件；六个历史任务为 completed。
任务 completed 是流程终态，不能替代工况 QC。四轴的实际计数与物理解释见其原报告。

## 4. 如何新增一批模拟，而不是重复旧任务

日常使用：启动后，在工作台显式选择单参数预设或批量工况，设置种子和重复数，再提交。
启动本身只查看结果，提交按钮才触发新 CPU 工作。其他参数与各预设的固定项见
[扫描说明](m1_parameter_scan.zh.md) 和 [批量说明](m1_workbench_batch.zh.md)。

文件式排练可使用已有任务配置，但必须给出尚不存在的新输出目录：

```powershell
.venv/Scripts/arspec simulate submit-m1-job configs/simulate/ar_i_m1_simulation_job_v0.1.0.yaml reports/my_m1_reproduction_v0.1.0
.venv/Scripts/arspec simulate inspect-m1-job reports/my_m1_reproduction_v0.1.0
.venv/Scripts/arspec simulate run-m1-job reports/my_m1_reproduction_v0.1.0
```

这是供用户后续执行的明确复现例，本步没有执行这三个生成命令。
提交冻结配置和来源，执行只运行一次；终态不重新执行，相同随机种子不算新的独立统计证据。
失败样本与部分产物保留。不要为“重跑”删除旧目录或改写来源文件；修订配置并使用新目录。
物理核心仍以 SI 为准，页面的 nm 是显示单位。激发温度不是电子温度。

## 5. 代码安装包与环境边界

`workflows/build_local_code_wheel.py` 用已有 setuptools≥75／wheel 在新的 staging 目录构建代码包，
不下载工具，不把 `.venv`、报告、原子快照、模型权重或实验数据复制进去。
它要求包内代码和九份 HTML／CSS／JS 与源文件逐字节一致，拒绝多余、缺失、变更或重复成员。
失败状态和 staging 保留，不覆盖现有构建目录。

本次已实际构建 `arspectwin-0.1.0-py3-none-any.whl`，包含 164 个 Python 文件、9 个页面文件和
5 个标准分发元数据成员。构建环境为 Python 3.12.14、setuptools 84.0.0、wheel 0.48.0。
最终 wheel SHA-256：`f33c93bb743a840c43bc08969939a4319e84cae2d19582fd46d89d370eac2c27`。
用项目 Python 3.13.12 离线安装到独立 `--target` 目录，并验证从该目录加载 CLI 和模板，
不是误用原 editable 源码。安装检查仍借用当前环境已经具备的第三方依赖；没有证明一个无依赖的
全新电脑可以离线运行。

构建方式（需要该 Python 已安装构建工具，输出必须是新目录）：

```powershell
<有 setuptools 和 wheel 的 Python> workflows/build_local_code_wheel.py <新构建目录>
```

代码 wheel 不包含根目录启动脚本、配置和科学结果；独立使用时需要单独准备这些输入。
已有物理／模型清单包含来源的绝对绑定路径，不可把目录随意搬动后宣称仍可复现。
当前交付是本机项目准备版和内部代码安装快照，不是可移植数据发行包，不是正式科学发布批准。
外部数据许可与选线审核状态没有升级；没有将通用模拟仪器当作标定。
构建中保留了一项旧许可证元数据写法的弃用告警；本步未擅自改变许可证文本或权利声明。

## 6. 后续实验数据接入点

实验输入与模拟结果分开管理。现有接口无需重写模拟算法：

| 层次 | 已有模块／文件 | 输入与边界 |
|---|---|---|
| 文件准入 | `experiment/intake.py`；`configs/experiments/README.md` | 原始谱、匹配暗谱、掩码和标定 CSV，逐文件来源／版本／日期／哈希／许可；人工审核独立 |
| 空白 CSV 表头 | `configs/experiments/templates/` | 只有列名，没有虚构测量值；波长用 m、曝光用 s |
| 观测和预处理 | `experiment/observation.py`、`experiment/preprocess.py` | 完整像素轴、掩码、暗处理和负计数保留；不擅自补方差 |
| 标定仪器上下文 | `instrument/experimental.py` | 实测波长、ILSF、响应和电子学身份；不回退到通用模拟标定 |
| 正演／比较接口 | `infer/experimental_m1.py`、`infer/experimental.py` | 显式参数与来源绑定，返回完整像素预测和 reason-coded 状态 |

具体字段以 [原有准入协议](../notes/experimental_data_intake.md) 和严格 schema 为准，当前准备版不添加默认测量值。
接口入口示例（占位路径需换成将来实际文件，本步没有执行）：

```powershell
.venv/Scripts/arspec experiment validate-intake <manifest.yaml> <data-root> --report-path <new-intake-report.json>
.venv/Scripts/arspec experiment inspect-observations <manifest.yaml> <intake-report.json> <data-root>
```

机器核对通过不等于人工 approved；模拟模型的保存预测也不自动变成实验参数诊断。

## 7. 本步检查与下一节点

76 项定向测试通过：27 项新增准备／打包行为测试及 49 项相关测试。
覆盖只读检查、来源漂移、失败清单、报告拒绝覆盖、端口身份、Windows 空端口、
只读探测、九份资源声明及 wheel 的精确成员／字节约束。定向 Ruff 和核心 Mypy 通过。
实际前台启动与已有服务复用、独立代码安装和 CLI 检查均完成；没有全仓库或公网安全认证。

总体进度：M1 已从算法和多个报告，收拢为可启动、可查看、可追溯、可安装检查的模拟准备版。
下一节点：在平台接入模块化模拟仪器配置选择，使波段、像素数和分辨率可配置，
按仪器身份隔离结果及模型，扩大使用能力，而不是继续重放同一批光谱。

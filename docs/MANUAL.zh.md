# ArSpecTwin 项目说明书

> [English Manual](./MANUAL.en.md) · [系统实践指南（10 章全书）](./guide/README.md) · [快速首页](../README.md) · [文档总索引](./README.md) · [16:9 图集目录](./assets/project_overview_16x9_20261206/README.md)
>
> 本说明书面向**科研人员、实验合作者与新加入开发者**，以六幅 16:9 核心架构图（F1–F6）为骨架，系统说明 ArSpecTwin 的科学定位、软件边界、物理正演、参数反演、可追溯契约与使用方法。历史阶段记录见 [project_status.zh.md](./project_status.zh.md) 与 [progress_log.md](./progress_log.md)；编程智能体协作规约见 [AGENTS.md](../AGENTS.md)。

---

## 目录

1. [系统全景：ArSpecTwin 解决什么问题（F1）](#1-系统全景arspectwin-解决什么问题f1)
2. [软件架构：代码如何组织与解耦（F2）](#2-软件架构代码如何组织与解耦f2)
3. [物理正演：从原子数据到光谱仪计数（F3）](#3-物理正演从原子数据到光谱仪计数f3)
4. [反演与可辨识性：不只求拟合值（F4）](#4-反演与可辨识性不只求拟合值f4)
5. [可追溯性与实验门禁：防静默错误（F5）](#5-可追溯性与实验门禁防静默错误f5)
6. [多层次建模体系与方法论边界（F6）](#6-多层次建模体系与方法论边界f6)
7. [五分钟快速上手与常用入口](#7-五分钟快速上手与常用入口)
8. [核心术语速查](#8-核心术语速查)

---

## 1. 系统全景：ArSpecTwin 解决什么问题（F1）

![F1 系统全景](./assets/project_overview_16x9_20261206/figures/f1_system_overview_zh.png)

**ArSpecTwin** 是面向低温氩等离子体发射光谱（Optical Emission Spectroscopy, **OES**）的可追溯正演与反演科研软件。它回答三个核心问题：

1. **谱线从哪里来**：在明确物理假设和有来源的原子/截面数据下，给定等离子体参数能产生怎样的发射光谱；
2. **仪器会怎么改变它**：光谱经过相对响应、仪器线型函数（Instrument Line Shape Function, **ILSF**）、像素分箱、散粒/读出噪声与模数转换（ADC）饱和后，实际可观测计数是什么样；
3. **参数到底能不能反演出来**：给定含噪观测计数，哪些参数可稳定恢复、哪些参数存在补偿耦合、局部不确定度下界有多大。

整个系统按**左–中–右三域**组织：

- **可追溯输入**：公开原子光谱库（NIST ASD 中性 Ar I）、公开电子碰撞截面（LXCat Puech 与 NGFSRDW）以及版本化仪器配置 YAML，全部原始输入通过清单与 SHA-256 哈希强绑定；第三方原始截面文件留在本地，不随代码再分发。
- **核心物理与诊断引擎**：覆盖多层次正演模拟、仪器数字孪生、有界参数反演与 Fisher 可辨识性诊断、统一运行规格（RunSpec）与防篡改校验。
- **离线工作台与访问入口**：提供单端口离线 Web 工作台（FastAPI + React，无外部 CDN）、命令行工具（`arspec`）与一键质量门（`arspec-verify`），并独立保留面向真实实验的 `EXP-AR` 只读数据接口。

> **核心原则**：物理模型、数据来源、仪器响应与实验验证严格分离——所有公开库与通用仪器模板生成的模拟结果均标为受控模型假设，不替代真实光谱仪标定或实测验证。

---

## 2. 软件架构：代码如何组织与解耦（F2）

![F2 软件架构](./assets/project_overview_16x9_20261206/figures/f2_software_architecture_zh.png)

仓库采用**“小计算核 + 完整验证与离线工作台脚手架”**的单仓结构，同时兼顾科研人员阅览与编程智能体协作：

| 目录 | 定位与职责 | 硬约束 |
|---|---|---|
| `src/arspectwin/` | 核心计算库与科研工作流（L0–L6 + `gates` / `review`） | `atomic`（L0）与 `spectra`（L2/L3）为干净叶子层；`gates` / `review` 只向下依赖、禁止自动晋级；未经明确批准不改已验证物理公式 |
| `backend/` | FastAPI 薄适配层，同源托管前端静态产物 | **不重算科学量**，原样委托核心库；所有接口声明严格响应模型，路径一律脱敏为仓库相对路径 |
| `frontend/` | React + TypeScript + Vite 离线工作台 | **无外部 CDN**，离线可构建运行；**不对后端已给数组做二次科学聚合** |
| `workflows/` | 遗留只读/交互门户与专项工作流脚本 | 仅允许白名单无 shell 启动，通过 loopback CSP iframe 嵌入工作台，保留历史复现能力 |
| `configs/` | 版本化仪器、模型、实验与门禁配置（YAML） | 关键配方与数据快照哈希绑定 |
| `data/` | 清单（`manifests/`）与小型夹具 | `data/raw/`、`data/processed/`、`data/calibration/` 不入库，本地只读 |
| `tests/` | 物理、契约、端到端与后端专项测试 | 依赖本地科研产物的用例通过 marker 与 CI 隔离 |
| `docs/` | 说明书、物理模型、架构、ADR 与专题文档 | 中文为主、核心文档中英成对 |

---

## 3. 物理正演：从原子数据到光谱仪计数（F3）

![F3 物理正演链](./assets/project_overview_16x9_20261206/figures/f3_forward_physics_chains_zh.png)

ArSpecTwin 提供**三条并行物理正演路径**，分别服务不同物理复杂度与波段需求，右侧统一汇聚到源谱介质契约、可选传输原语与通用光谱仪数字孪生：

1. **M1 窄波段玻尔兹曼路径（650–950 nm，12 线）**
   - 基于 NIST ASD 中性 Ar I $4p \to 4s$ 静态快照，以上能级玻尔兹曼分布 $N_u \propto g_u \exp(-E_u / k_{\mathrm{B}} T_{\mathrm{exc}})$ 计算薄极限整线辐亮度 $I_{ul} = N_u A_{ul} \Delta E / (4\pi)$ 。
   - 适合快速预览、基准对照与含噪反演消融实验。
2. **宽波段 Ar I 全光谱路径（200–1100 nm，332 线 / 123 能级）**
   - 直接解析经 SHA-256 校验的 NIST ASD 原始导出，通过基态参考截断配分函数 $Z_{\mathrm{trunc}}(T_{\mathrm{exc}})$ 将中性密度 $n_{\mathrm{Ar}}$ 与光程 $L$ 映射为上能级柱密度，并按气体温度 $T_{\mathrm{g}}$ 计算逐线热多普勒展宽 $\sigma_{\mathrm{D}}(\lambda_0) = \lambda_0 \sqrt{k_{\mathrm{B}} T_{\mathrm{g}} / (m_{\mathrm{Ar}} c^2)}$ （可叠加 Lorentz 翼 $\gamma_{\mathrm{L}}$ ）。
   - 采用自适应非均匀源网格，同时解析窄多普勒核心与宽翼部。
3. **M2 约化碰撞–辐射（CR）路径（15 态，139 过程，29 线）**
   - 结合 NIST 能级与 LXCat Puech / NGFSRDW 电子碰撞截面，在指定电子温度 $T_{\mathrm{e}}$ 下对麦克斯韦电子能量分布求速率系数 $k_{ij}(T_{\mathrm{e}}) = \int \sigma_{ij}(E) v(E) f_{\mathrm{e}}(E)\,\mathrm{d}E$ ，并按详细平衡构造逆过程。
   - 求解闭合稳态方程 $M f = 0, \sum f_i = 1$ （覆盖基态、4 个 $4s$ 态与 10 个 $4p$ 态，含共振逃逸因子 $\beta_{\mathrm{1s4}}, \beta_{\mathrm{1s2}}$ 与两类阈值政策）。

**传输与通用光谱仪数字孪生（L3–L4）**：
- 默认薄极限直通（ $\tau = 0$ ），同时显式声明真空/空气介质（Peck–Reeder 色散）与能量/光子约定；L3 均匀平板传输原语要求外部显式传入光学厚度 $\tau$ ，**拒绝缺省值，且不把逃逸因子 $\beta$ 冒充为 $\tau$**。
- 源谱依次经过相对光谱响应 $R(\lambda)$ 、Gaussian/Voigt ILSF 卷积、探测器像素分箱积分 $\mu_p$ ，以及曝光时间、暗计数、散粒/读出噪声与 ADC 满阱饱和；源谱、像素积分、期望计数与含噪样本分别落盘并附 SHA-256 清单。

详细方程、单位与近似假设见 [docs/PHYSICS_MODELS.md](./PHYSICS_MODELS.md)。

---

## 4. 反演与可辨识性：不只求拟合值（F4）

![F4 反演与可辨识性](./assets/project_overview_16x9_20261206/figures/f4_inversion_identifiability_zh.png)

在发射光谱诊断中，“拟合曲线看着像”并不等于“物理参数测得准”。ArSpecTwin 将**参数恢复**与**可辨识性诊断**设计为同一闭环：

1. **计数域有界反演流程**：
   - 由含噪计数谱构建**有效拟合掩膜**（剔除饱和与无效像素，绘图按掩膜断线，不补假值），按像素计数方差加权；
   - 通过纯 Gaussian ILSF 解析计数前向算子执行有界加权最小二乘（WLS）或多起点优化，支持全参数拟合与固定线宽消融对照，并保留全部失败尝试与边界命中记录。
2. **诊断翼 A · 残差与物理机制归账**：
   - 输出真值/恢复参数对照与逐像素有符号残差；
   - 在 M2 路径中进一步按特征窗口（如 750 / 811 nm）将谱形残差逐级归账至具体谱线、上能级与供体通道，区分通量占比与因果干预效应。
3. **诊断翼 B · Fisher 局部可辨识性与参数补偿**：
   - 计算局部 Fisher 信息矩阵 $F = J^{\mathrm{T}} \Sigma^{-1} J$ ，报告数值秩 $\mathrm{rank}(F)$ 、条件数 $\kappa(F)$ 、激发温度不确定度下界 $\sigma[\ln T_{\mathrm{exc}}]$ （Cramér–Rao 下界）与参数相关矩阵 $\mathrm{corr}(\theta_i, \theta_j)$ ；
   - 显式暴露亮度–温度、 $n_{\mathrm{e}}$–$\beta$ 等补偿耦合方向，并将结论反馈回波段、分辨率、线集与曝光时间设计。

> 局部 Fisher 分析是仿真与实验设计工具，**满秩不等于测得准**，局部可辨识性也不构成全局唯一解的证明。

---

## 5. 可追溯性与实验门禁：防静默错误（F5）

![F5 可追溯性与实验门禁](./assets/project_overview_16x9_20261206/figures/f5_provenance_experiment_gate_zh.png)

为避免科研计算中常见的“悄无声息用错数据、改坏结果或拿空曲线充数”，ArSpecTwin 建立了**三道防静默错误闸门**与独立的**真实实验隔离区**：

- **闸门 1 · 原始数据与行尾哈希绑定**：所有原始原子/截面文件与 `data/manifests/` 清单做 SHA-256 强校验；仓库通过 `.gitattributes`（`* -text`）冻结行尾转换，防止 CRLF/LF 改动破坏内容哈希；缺文件或失配在计算启动前直接拒绝。
- **闸门 2 · 产物复验与路径防护**：每次运行在受限运行目录落盘完整数组、CSV、配置快照与清单；独立 `/validate` 端点逐文件重算哈希，追加单字节即报篡改拒绝；API 与备份恢复载荷仅返回仓库内脱敏相对路径。
- **闸门 3 · 缺失即阻断，零伪造契约**：缺本地报告或公开库时，状态端点返回 `200`（`available = false` 与相对路径缺失清单），数据/运行/下载端点统一返回 `409`，非法物理参数返回 `422`；**任何路径都绝不返回零数组或空曲线冒充科学结果**。详细错误码见 [docs/backend_error_codes.zh.md](./backend_error_codes.zh.md)。
- **真实实验隔离区（`EXP-AR`）**：定义 6 类 SI 标定表（波长、相对响应、ILSF、暗场、线性度、杂散光），提供限定仓库相对路径的只读接收干跑校验与人机分离审批门禁——机器只产出核查包，物理批准必须人工签署，模拟结果永不自动标为“实测验证”。

---

## 6. 多层次建模体系与方法论边界（F6）

![F6 多层次建模体系](./assets/project_overview_16x9_20261206/figures/f6_modeling_hierarchy_zh.png)

ArSpecTwin 将低温氩光谱建模划分为**由简到繁的五个层次**，各层共享统一的数据契约、通用仪器模型与哈希验证体系：

1. **层次 1 · 窄波段基准（M1 玻尔兹曼 4p–4s）**：650–950 nm 12 条主线，用于解析算子、基准对照与反演消融。
2. **层次 2 · 宽波段全谱（中性 Ar I 多谱线）**：200–1100 nm 332 线，截断配分函数、热多普勒展宽与自适应非均匀网格。
3. **层次 3 · 约化动力学（M2 15 态 139 过程 CR）**：电子截面麦克斯韦平均、详细平衡稳态求解与供体机制归账。
4. **层次 4 · 扩展物理（多物种与辐射输运）**：Ar II 离子线与电离度、压致/斯塔克展宽、连续谱及自吸收光学厚度 $\tau$ 。
5. **层次 5 · 实验闭环（实测标定与独立评价）**：真实光谱仪 6 类 SI 标定表接入、`EXP-AR` 只读审核与模型–实测独立对账。

每层均显式遵守四项工程原则（来源可追溯、数值不妥协、公式显式化、分层独立评价）与四项物理边界（玻尔兹曼权重不证明 LTE/Saha、约化 CR 不含完整电离/壁面输运、局部 Fisher 不保证全局唯一解、候选外部截面须人工兼容审查后方可晋级）。

---

## 7. 五分钟快速上手与常用入口

### 7.1 环境准备（Windows PowerShell / Linux）

```powershell
# 1. 创建并安装项目内虚拟环境（不污染全局 Python）
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev,web]"
```

### R4.1 氩 CR 光谱正演

在“氩 CR 模拟”中选择模型和标准工况，或输入电子温度、固定电子密度（准中性模式由求解器推得）、总氩数密度、光程、真空波段和本征高斯宽度。选择“计算理论光谱”后，可查看绝对源谱、相对源谱、各价态分量和棒谱。相对强度以当前波段内采样总谱的峰值为基准。仪器模拟可在“仪器模拟与输出选项”中开启，并设置线宽、像素数、曝光和换算系数。源谱可保留并与下一次同网格结果叠加。

当前按均匀稳态、光学薄线发射计算。输出包括数密度、价态分数、逐线积分体发射系数（W m⁻³ sr⁻¹）、逐线积分辐亮度（W m⁻² sr⁻¹）与真空波长谱密度（W m⁻² sr⁻¹ nm⁻¹）。源谱沿用登记的光子能量约定和高斯线型。目录波长随原始介质报告，棒谱使用当前真空窗口内换算后的线心。窗口积分给出解析高斯积分和采样积分，窗口外辐亮度按目录全线积分扣减。当前范围覆盖光学薄线发射，连续谱、自吸收、其余本征展宽机制和绝对仪器标定仍待单独验收。

输出分别记录模型与物理条件、源谱采样和可选仪器身份。对仅含源谱的 R4.1 结果，原有 `observation_identity` 字段用于兼容归档索引，值等于 `forward.source_identity`，`forward.instrument_identity` 为空。省略 `forward` 的历史请求复用旧网格和旧身份算法。工作台可保存完整运行、下载 JSON/CSV，并在“数据与结果”恢复或复算。

```powershell
$assets = 'D:/path/to/verified-cr-assets'
.venv/Scripts/arspec.exe cr-research --source-only --model-id crv13_mcelroy45_explicit_560 --asset-root $assets --te 1 --ne 1e18 --min-nm 200 --max-nm 1100 --out source.json
.venv/Scripts/python.exe -m scripts.r4_forward_batch --config configs/models/cr_forward_standard_cases.json --asset-root $assets --out reports/r41-standard
.venv/Scripts/arspec-web.exe
```

再次执行批量命令会复用请求、模型与文件哈希匹配的结果。每个目录由一个批处理进程写入。失败工况保留错误记录，可在恢复数据后重试。也可把批量配置中任一 `request` 对象存为 JSON，使用 `cr-research --request-file` 或提交至 `POST /api/scene-lab/virtual/coupled-cr/research`。Web 服务通过 `ARSPECTWIN_CR_ASSET_ROOT` 指定资产根。

```python
from pathlib import Path

from arspectwin.simulate.cr_research import run_cr_research_spectrum, standard_cr_cases

case = next(case for case in standard_cr_cases() if case.case_id == "strict-fixed")
result = run_cr_research_spectrum(case.request, asset_root=Path("D:/path/to/verified-cr-assets"))
Path("source.json").write_text(result.model_dump_json(), encoding="utf-8")
```

### R4.2 连续电子温度候选、物理展宽、体发射系数与气压状态契约

在保持默认 `frozen_default` 冻结节点与 `thin_gaussian_v1` 固定高斯完全不变的前提下，R4.2 新增以下显式可选参数（Python、CLI、FastAPI 与“氩 CR 模拟”工作区统一贯通）：

- **连续电子温度候选**：`--temperature-policy continuous_upsilon_logte_v1`（或 `continuous_upsilon_te_v1`）。离网格时自动标为研究候选且不继承冻结节点有限适用域。
- **波长分辨体发射系数**：所有启用 `forward` 的结果均同时返回与光程无关的 `forward.emissivity_W_m3_sr_nm` 与 `forward.species_emissivity_W_m3_sr_nm`（ $\mathrm{W\,m^{-3}\,sr^{-1}\,nm^{-1}}$ ），工作台提供独立“体发射系数”标签页与 CSV 导出列。
- **物理本征展宽**：`--line-policy physical_voigt_v1 --gas-temp-k 600`（默认含热多普勒 + 全模型总辐射寿命自然线宽 + Ar–Ar 范德瓦尔斯，可传 `--no-natural` / `--no-vdw` / `--include-stark`）。因室温热多普勒极窄，网格超过 300,000 区间时会明确拒绝并提示缩小波段。
- **气压与气体温度换算**：`--pressure-pa 10 --gas-temp-k 600 --pressure-eos heavy_ideal_gas`（或 `two_temperature_ideal_gas`，仅用于初始总氩密度换算，不含压力相关动力学）。

```powershell
$assets = 'D:/path/to/verified-cr-assets'
.venv/Scripts/arspec.exe cr-research --model-id crv13_mcelroy45_explicit_560 --asset-root $assets `
  --te 1.35 --ne 1e17 --temperature-policy continuous_upsilon_logte_v1 `
  --pressure-pa 10 --gas-temp-k 600 --pressure-eos heavy_ideal_gas `
  --line-policy physical_voigt_v1 --min-nm 750 --max-nm 752 --out r42_source.json
```

### 7.2 启动离线全栈工作台（推荐日常入口）

```powershell
# 方式 A：一键脚本（默认仅检查完整 frontend/dist；首次初始化请传 -Setup，重新构建传 -Rebuild）
.\Start-ArSpecTwin-Fullstack.ps1

# 方式 B：直接通过 Python 模块启动（默认 127.0.0.1:8000）
.venv\Scripts\python.exe -m arspectwin.web --port 8000
```

浏览器打开 `http://127.0.0.1:8000` 即可使用四个分组：
- **合成与分析**：Ar I 宽波段全光谱模拟、M1 公开库模拟、M2 CR 公开库模拟、模拟反演与可辨识性、正演预览 / D6 合成运行 / 扫描热力图 / 谱线拟合。
- **M1 / M2**：历史只读诊断与机制浏览器（缺本地科研产物时明确显示 blocked）。
- **接入与运维**：`EXP-AR` 实验数据接口只读面板、遗留门户统一启动、产物验证与便携备份。

### 7.3 一键质量门禁与常用 CLI

```powershell
# 全栈一键验证（ruff + mypy strict + 后端测试 + 前端 lint/build）
.venv\Scripts\python.exe -m arspectwin.verify
# 或：.\Verify-ArSpecTwin-Fullstack.cmd

# 查看 CLI 信息与子命令
.venv\Scripts\arspec info
.venv\Scripts\arspec --help

# CI 等价过滤测试（排除依赖本地 reports/data 的用例）
.venv\Scripts\python.exe -m pytest -m "not local_reports and not local_raw_data and not local_processed_data and not requires_pwsh and not requires_prepared_venv" -q
```

全部启动脚本清单见 [docs/launch_scripts.zh.md](./launch_scripts.zh.md)；换机接管指南见 [docs/ADD_A_HOST.md](./ADD_A_HOST.md)。

---

## 8. 核心术语速查

| 术语 / 符号 | 英文原词 | 简要含义 |
|---|---|---|
| **OES** | Optical Emission Spectroscopy | 发射光谱诊断 |
| **CR 模型** | Collisional–Radiative Model | 碰撞–辐射动力学模型（联立电子碰撞与自发辐射求布居） |
| **ILSF** | Instrument Line Shape Function | 仪器线型函数（狭缝/光栅决定的仪器展宽核） |
| $T_{\mathrm{exc}}$ / $T_{\mathrm{e}}$ / $T_{\mathrm{g}}$ | Excitation / Electron / Gas Temperature | 激发温度 / 电子温度 / 气体温度（三者物理含义不同，不可混用） |
| $\sigma_{\mathrm{D}}$ / $\gamma_{\mathrm{L}}$ | Doppler std. dev. / Lorentz HWHM | 热多普勒高斯标准差 / 洛伦兹半高半宽 |
| $\beta_{\mathrm{1s4}}, \beta_{\mathrm{1s2}}$ | Resonance Escape Factors | 共振辐射有效逃逸因子（不可直接替代均匀平板光学厚度 $\tau$ ） |
| **Fisher 矩阵** $F$ | Fisher Information Matrix | 局部参数敏感度与观测方差加权矩阵，用于评估 Cramér–Rao 不确定度下界 |
| **RunSpec** | Unified Run Specification | D6 统一运行规格与哈希可重放契约 |
| **EXP-AR** | Experimental Argon Intake Contract | 真实氩光谱与六类 SI 标定表的只读接收与人机分离审批契约 |


### 可选光学诊断

在氩 CR 模拟的「仪器模拟与输出选项」中勾选连续谱诊断或有符号线中心光学厚度。连续谱按已求解的各价态密度、离子电荷和光程估算自由–自由发射与近似自由–束缚发射。诊断谱使用源谱真空网格，可在工作台查看，随源谱 CSV 和完整 JSON 导出。

光学厚度需要物理 Voigt 和气体温度。结果提供每条入窗谱线的有符号线中心光学厚度。超过 0.1 时提示检查光学薄近似，负值表示对应跃迁发生布居反转。该诊断只计算孤立线中心，谱线掺混、吸收与增益传播需要单独的传输验证。理论线谱和仪器期望计数仍按光学薄线发射计算。

Python、`arspec cr-research --request-file`、REST 和批处理都接受同一个可选对象。

```json
"optical_diagnostics": {"continuum": true, "signed_line_depth": true}
```

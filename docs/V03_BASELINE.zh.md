# V0.3 接管基线

2026-12-10，Windows 本机，基准 `620757d3095b4b0423e1f4792628d409cbba319f`。以下量测采用修改运行时代码之前的工作树。

## 仓库与环境

| 项目 | 核对结果 |
|---|---|
| Git | `codex/renew` 起点干净，领先本地 `origin/main`（`814002c`）19 个提交，落后 0 个。未配置此分支上游。 |
| 依赖 | 项目内 Python 3.13.17，`pip check` 通过。包 0.2.0，NumPy 2.5.5、SciPy 1.18.1、Pydantic 2.14.4、FastAPI 0.165.2、Uvicorn 0.55.0、pytest 8.4.2、mypy 1.20.2、Ruff 0.17.6。PATH 默认是 Python 3.15，项目命令使用现有 3.13 venv。Node 26.13.0 / npm 11.20.0，前端 React 19.3.1、Vite 8.4.1、TypeScript 7.0.2、Tailwind 4.3.5、Oxlint 1.96.0，dist 已存在。历史同名 venv 目录也存在。 |
| 规模 | 包内 407 个 Python 文件、后端 41、工作流 220、测试文件 393 个（收集 3721 项）、配置 235 份 YAML、来源目录 27 个受跟踪文件。计数用于重跑定向检查与追踪范围。 |
| 本地产物 | `reports/` 180 个文件、`data/raw/` 18 个、`data/processed/` 2 个、`runs/` 1336 个。标定目录只有占位文件。目录有文件仅代表可见性，各入口仍执行自己的来源验证。 |
| 入口 | `arspec` CLI、`arspec-web` 同源工作台、`arspec-verify`、PowerShell 包装、旧 `workflows/serve_*.py` 和可选 Qt GUI。编辑安装的 API 后端位于仓库根目录 `backend/`。 |
| CI | [ci.yml](../.github/workflows/ci.yml) 定义 Ubuntu 3.12/3.13 质量矩阵、Node 22 前端和手动全量任务。GitHub 仓库读接口返回 `public`。按基准 HEAD 查询 push runs 返回空。可核实的历史 CI #36（`d61a6ff`，run `48034874237`）为 success，当前工作树以本机结果为据。 |
| 本地回归 | 定向后端、谱契约、原子谱、仪器、实验、EEDF 及相关测试 `314 passed, 1 skipped, 0 failed/error`。Windows junction 创建权限导致 1 跳过；Starlette/httpx 1 条弃用警告。全库只收集，未运行全库。 |

## 实际依赖与职责

执行 `.venv/Scripts/python.exe scripts/audit_package_imports.py` 生成模块和包的边及文件位置。脚本解析显式 import，包含延时和类型导入，动态 import 及解释器隐式加载的父包不纳入。结果有 115 条包间边，旧九包环增加 `spectra` 后成为十包强连通分量（Strongly Connected Component，SCC）。`spectra/forward.py` 导入 `instrument.general`，`instrument/acquisition.py` 反向导入 `spectra.contract_v2` 与 `spectra.coordinates`。文件级有六个显式 SCC，例如 `kinetics.closure ↔ kinetics.reduced`、`infer.m1_planned_exposure_atlas ↔ infer.m1_planned_exposure_atlas_figures`；文件级环含函数内部 import，需分别核对导入时序。

```mermaid
flowchart LR
    UI["React 工作台、CLI、旧门户"] --> APP["FastAPI 适配、RunSpec、科研工作流"]
    APP --> MOD["M1 薄极限、M2 约化 CR、宽波段 Ar I/II"]
    MOD --> SPEC["本征谱、连续谱与可选平板传输"]
    SPEC --> DET["阵列仪器响应与采样"]
    DET --> OUT["谱、像素计数、清单与诊断"]
    INTAKE["EXP-AR 只读接入"] --> CAL["观测适配、预处理和校准契约"]
    CAL --> INF["实验评价与审查门禁"]
```

| 领域 | 代码与实际能力 |
|---|---|
| L0/L1 | `schemas.py`、`atomic/{io,nist,lxcat}.py` 提供带来源的 Ar 数据与谱轴声明，`kinetics/system.py` 求稳态。M2 的 EEDF 前向诊断及显式双能隙口径正逆 CR 路径已接入 `backend/m2_simulator.py::solve_eedf_cr`，输出保持模拟、未审查。 |
| L2/L3 | `spectra/{atomic,cr,contract_v2,broadening,self_absorption,continuum,transfer}.py` 提供薄线谱、带介质的不可变谱约定、可选展宽和均匀板。宽波段及 D6 均调用生产传输路径。 |
| L4 | `instrument/general.py::simulate_general_spectrometer` 负责阵列线路与噪声。 `instrument/acquisition.py` 已有扫描、触发、重复和时间箱合成；`instrument/experimental.py` 绑定校准观测。真实设备标定另行验收。 |
| L5 | `infer/multistart.py`、`identifiability/` 和 `learn/m1_frozen_predictor.py` 支持拟合、Fisher/局部可辨识性、冻结分组 Ridge。适用域由各项合成研究声明。 |
| L6 | `run.py::RunSpec` 运行 D6 合成试验，`simulate/preview.py` 运行 M1，`platform/` 及 `workflows/` 编排历史研究和只读取证。 `backend/routers/` 和 `frontend/` 构成工作台。 |

## 三条生产调用链

| 链 | 布居与谱的约定 | 仪器、输出和边界 |
|---|---|---|
| M1 | `M1SimulatorService.run` → `build_m1_simulation_preview` → 选中上态的有效 Boltzmann 柱密度 → `atomic_m1_spectrum`。表列中心能量约定，谱坐标介质随线表及仪器声明，Gaussian σ / Lorentz HWHM 输入。 | 薄极限，网格可做收敛审核，通用阵列期望计数。保存 preview NPZ、清单与图。12 线选择只覆盖对应 Ar I 研究窗口。 |
| M2 | `M2SimulatorService.run` → LXCat Puech、NGFSRDW 率平均 → `assemble_temperature_node` → `solve_population` → `atomic_cr_spectrum`。15 态中性体密度乘光程，按输入阈值策略、逃逸因子、固定内禀宽度与媒质合谱。 | 29 线薄谱与期望计数，保存布居、谱、诊断和清单。固定约化网络。另有 EEDF 速率和布居诊断入口，与此 Maxwellian 正演并行。 |
| Broadband | `BroadbandArISimulatorService.run` → NIST Ar I / Ar II 哈希校验 → 截断配分布居或指定上态柱密度 → 自适应空气波长网格 → `atomic_m1_spectrum`，可显式选用能级差能量。 | 可选 Doppler/自然/范德瓦尔斯/半经验 Stark、连续谱和板传输，阵列可按固定种子随机采样。独立保存像素、线账本、NPZ 和清单。332+296 线是本地导出的覆盖量。 |

三条链共用阵列响应核心，M1 与宽波段共用原子发射。D6 的 `SpectrumV2` 与 `forward_spectrum` 对坐标、显式光学厚度和守恒有独立校验。将既有三链直接改用 D6 会改变处理路径，适合后续分支逐项对照。

## 优先级

- P0 发布与证据声明。README 和 LICENSE 标为 MIT，pyproject 声明专有原型。2026-12-10 GitHub 元数据为公开。负责人确认授权后再统一法律文字、打包元数据与第三方通知。版本 0.2.0 保持至正式发布决策。
- P1 依赖治理。`kinetics/stepwise_input.py` 借学习/门户工具，`instrument/line_tail_comparison.py` 借反演阈值。`simulate` 和 `infer` 通过 `m1_counts`、`m1_response_tilt_mismatch` 及历史恢复流程相连。实验校准请求依赖 `instrument.config`，仪器实验适配依赖 `experiment.preprocess`。先迁移不改变语义的低层工具。
- P1 正演编排与重复逻辑。后端宽波段约 2000 行，`run` 横跨物理、账本、序列化和验证；M2 有直接率平均与布居编排，CLI 汇集大量历史命令。M2/宽波段共享 M1 的仪器参数适配，`run.py` 和冻结预测各实现规范 JSON。按既有契约与字节规则逐项整合。
- P1 科学边界。宽波段 Ar II 比例的解释随布居模式变化，4s 覆盖用于吸收侧，电荷平衡与电离复合自洽性需要独立研究。真实仪器响应、标定、盲测均缺证据，G2/EXP-AR 原门禁保留。
- P2 路径与重放。旧配置和清单仍含宿主路径，见 [迁移基线](notes/BASELINE_20261202.md)。冻结产物原位保留，新的相对路径或逻辑 ID 使用版本化迁移。历史 PowerShell 入口仍有准备环境依赖。

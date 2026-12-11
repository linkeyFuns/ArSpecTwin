# 第 7 章｜离线全栈工作台功能参考

> [← 上一章：Fisher 信息矩阵与实验设计](./ch06_fisher_and_design.md) · [返回总目录](./README.md) · [下一章：CLI 与 Python API 自动化指南 →](./ch08_cli_and_python_api.md)

## 7.1 启动与离线运行架构

ArSpecTwin 提供单端口同源托管的离线 Web 工作台（FastAPI 后端 + React/TypeScript/Vite 前端，零外部 CDN）：

```powershell
# 一键启动（缺 node_modules 或 frontend/dist 时自动安装并构建）
.\Start-ArSpecTwin-Fullstack.ps1

# 等价模块入口（默认监听 127.0.0.1:8000）
.venv\Scripts\python.exe -m arspectwin.web --port 8000
```

所有页面均采用**状态先检**模式：缺本地原始数据库或历史报告产物时，`/status` 返回 `200` 与 `available = false`（附脱敏相对路径缺失清单），页面明确显示 blocked 提示，不返回零数组或空曲线。

## 7.2 工作台四分组功能速查

| 导航分组 | 页面名称 | 后端路由前缀 | 依赖与核心功能 |
|---|---|---|---|
| **合成与分析** | Ar 放电光谱模拟 | `/api/broadband/ar-i/*` | 依赖本地 NIST 导出；DCMS 和 HiPIMS 峰值混合工况覆盖 200–1100 nm 的 332 条 Ar I 线和 296 条 Ar II 线，支持波段选择、含噪模拟、像素与谱线导出及独立 `/validate` |
| | M1 公开库模拟 | `/api/m1/simulator/*` | 依赖 `data/processed` 原子快照；12 线玻尔兹曼正演、通用光谱仪参数覆盖、产物下载与 `/validate` |
| | M2 CR 公开库模拟 | `/api/m2/simulator/*` | 依赖 `data/raw` NIST + Puech + NGFSRDW；15 态 139 过程 CR 正演、两类阈值政策、29 线与 15 态表及 `/validate` |
| | 模拟反演与可辨识性 | `/api/m1/recovery-sim/*` | 依赖 `data/processed` 原子快照；含噪计数模拟 → 有界 WLS 3 参数/固定线宽 2 参数反演 → Fisher 秩/条件数/ $\sigma[\ln T_{\mathrm{exc}}]$ 与相关矩阵 |
| | 正演预览 / 合成运行 / 谱线拟合 | `/api/forward/*`, `/api/runs/*`, `/api/fit/*` | 无外部数据依赖；D6 合成运行、扫描热力图与单线有界拟合 |
| **M1** | Demo Hub / 研究总览 / 曝光 / 冻结预测 / 恢复结果 | `/api/m1/{demo,research,exposure,prediction,recovery}/*` | 依赖 `reports/` 对应历史 M1 产物；纯只读诊断浏览，不提供重算或单行推理 |
| **M2** | 检索 / 机制 / 混合 / 节点 / 五温度比较 / 反演 / 节点对比 / 像素残差 | `/api/m2/{retrieval,mechanism,mixing,nodes,saved}/*` | 依赖 `reports/` 对应历史 M2 产物；只读浏览残差、供体账本、4s 混合干预与留出检索 |
| **接入与运维** | 实验数据接口（`EXP-AR`） | `/api/experiment/*` | 展示 `EXP-AR-v1.0.0` 六类 SI 标定契约、`data/calibration/` 就绪态与只读干跑校验 `inspect-intake` |
| | 接入总览与遗留门户 | `/api/portals/*` | 统一发现并白名单无 shell 启动 `workflows/serve_*.py` 遗留门户，支持 loopback iframe 嵌入 |
| | 产物验证与便携备份 | `/api/runs/{validate,backup,restore}` | 校验运行产物哈希，导出/恢复便携备份包（仅返回仓库相对路径） |

## 7.3 公开库模拟器的关键参数与产物说明

使用「Ar 放电光谱模拟」「M1 公开库模拟」「M2 CR 公开库模拟」时，需重点关注三类控制项：

1. **物理输入模式**：宽波段支持 `boltzmann_neutral_gas`（给定 $T_{\mathrm{exc}}, n_{\mathrm{Ar}}, L$ 经 $Z_{\mathrm{trunc}}$ 推导柱密度）与 `boltzmann_upper_column` 双模式；展宽支持 `doppler_gas_temperature`（按 $T_{\mathrm{g}}$ 逐线计算 $\sigma_{\mathrm{D}}$ ，叠加可选 $\gamma_{\mathrm{L}}$ ）与 `manual` 双模式。
2. **仪器模板覆盖**：可在通用硅基 OES 模板之上临时覆盖波段起止、像素数、ILSF 宽度、曝光时间、暗计数、读出噪声与满阱上限；若启用随机噪声，建议固定 `seed` 保证结果可复现。
3. **落盘产物与独立 `/validate`**：每次运行签发 12 位十六进制 `run_id`，落盘至 `runs/<service>/<run_id>/`，包含完整数组 NPZ、像素 CSV、谱线 CSV、仪器 YAML、请求 JSON 与 SHA-256 清单；点击页面「校验产物」即调用独立 `/validate` 端点逐文件重算哈希，验证产物未被篡改。

## 7.4 批量重放 Ar 放电混合谱

在工作台选择「Ar 放电光谱模拟」，选中 DCMS 或 HiPIMS 峰值工况后点击「生成宽波段全光谱」。
线账本可按 Ar I 和 Ar II 筛选。当 Ar II 源表未就绪时，两个混合工况会提示数据依赖。

也可从项目根目录运行下列命令。每次使用新输出目录。

```powershell
.\.venv\Scripts\python.exe -m scripts.run_ar_discharge dcms_typical reports/dcms-mixed --exposure-s 0.000217
.\.venv\Scripts\python.exe -m scripts.run_ar_discharge hipims_peak reports/hipims-mixed --exposure-s 0.00000177
```

这两个短曝光设置用于通用探测器的无饱和合成算例。省略 `--exposure-s` 即用仪器预设
曝光。入口复用工作台的放电参数，并校验 NPZ、像素 CSV、按物种标记的谱线账本、输入与
配置。查看输出目录中的 `argon-discharge.json` 可定位每个产物。

计算基于给定工况下的有效布居和视线光谱正演。HiPIMS 峰值工况表示一个给定状态的快照。
真实数据可继续通过「接入与运维」中的「实验数据接口」接入。

## 7.5 导出 Ar I / Ar II 源表与薄谱线积分

本地命令读取来源清单登记的两份 NIST ASD 导出，先核对原始字节的 SHA-256，再处理导出内的全部数据行。
命令保留观测与 Ritz 波长，优先使用观测值，并保留每行的空气或真空介质。缺波长或跃迁字段时，
账本记录原因，积分辐亮度留空。有足够字段的跃迁复用截断玻尔兹曼布居（truncated Boltzmann
population），按能级差计算光子能量，输出光学薄（optically thin）线积分辐亮度。

```powershell
.\.venv\Scripts\python.exe -m scripts.run_ar_line_catalog reports/ar-line-catalog --excitation-temperature-ev 0.9 --neutral-argon-density-m3 1e20 --ar-ii-density-m3 1e17 --line-of-sight-m 0.05
```

| 本地文件 | 用途 |
|---|---|
| `line-catalog.csv` | 用物种、源表行号与 JSON 中的源文件哈希回查原始记录。逐线给出介质、状态、缺失字段、跃迁 ID 和线积分辐亮度，单位为 W m⁻² sr⁻¹ |
| `line-catalog.json` | 记录来源版本、清单及原始文件哈希、分物种和介质的覆盖、合成输入及 CSV 哈希 |

兼容入口默认读取早期工作台源表。原 Ar I 导出含 461 个线位，其中 428 条可计算，96 条处于原
工作台 200–1100 nm 数值范围之外。
空气线位范围为 320.037–1842.776 nm，真空线位范围为 80.2859–2397.306 nm。
原 Ar II 导出含 1934 个空气线位，范围为 200.3325–1098.2383 nm，其中 296 条可计算。
此算例提供给定激发温度和粒子密度下的线积分，展宽、传输及仪器像素计数仍通过各自的正演入口使用。

使用 `--full-vacuum` 选择锁定的 NIST ASD 5.12 Ar I 和 Ar II 全真空导出。源文件留在
`data/raw/`。换机时按清单的 `source.url` 取回字节，校验 `raw_artifact.sha256` 后保存到
清单指定路径。若需要另一版本，使用 `--ar-i-manifest`、`--ar-ii-manifest` 选择新清单，
并以 `--source-root` 指定本地数据根。
[Ar I 清单](../../data/manifests/ar_i_nist_asd_5.12_full_vacuum_20261211.yaml) ·
[Ar II 清单](../../data/manifests/ar_ii_nist_asd_5.12_full_vacuum_20261211.yaml)

## 7.6 预测扩展波段的真空谱与像素计数

同一命令可追加 `--vacuum-instrument` 和 `--gas-temperature-k`，以显式真空仪器 YAML
指定探测器波段、仪器线型（ILSF）和响应。模型选择中心位于仪器波段内的线，采用热多普勒
展宽（thermal Doppler broadening）和确定性像素计数。窗口边缘保留谱翼损失，过宽而不能
解析仪器线型的配置需拆为多个窗口。

```powershell
.\.venv\Scripts\python.exe -m scripts.run_ar_line_catalog reports/ar-full-vacuum --full-vacuum --excitation-temperature-ev 0.9 --neutral-argon-density-m3 1e20 --ar-ii-density-m3 1e17 --line-of-sight-m 0.05 --gas-temperature-k 300 --vacuum-instrument configs/simulate/synthetic_ar_vacuum_45_7000nm_v0.1.0.yaml
```

两份全真空导出已与馆藏统计对账。波段计数按真空波长比较。

| 物种 | 源表行数 | 线位范围（nm） | 可计算 | < 200 nm | 200–1100 nm | > 1100 nm |
|---|---:|---:|---:|---:|---:|---:|
| Ar I | 461 | 80.2859–2397.306 | 428 | 6 | 332 | 90 |
| Ar II | 2858 | 46.108–6985.274 | 307 | 10 | 296 | 1 |

最后三列统计可计算线。45–7000 nm 合成算例包含全部 735 条线，4096 个像素无饱和。
6980–6990 nm 的独立窗口复验了 6985.274 nm Ar II 线。仍可用 `--native-vacuum-only`
运行混合介质的旧源表中的原生真空线，此模式会记录排除的空气线位。
[NIST 氩谱线馆藏统计](https://physics.nist.gov/cgi-bin/ASD/lines_hold.pl?el=Ar)

运行追加 `vacuum-spectrum.npz` 和原字节的 `instrument.yaml`。NPZ 包含本征谱密度、像素中心、
期望线性计数、经探测器读出模型得到的计数、饱和及坏点标记。JSON 记录高斯线型的解析入窗积分、
谱网格积分误差、仪器各阶段积分及两份新增产物的 SHA-256。配置及响应均为合成算例。

---

> [← 上一章：Fisher 信息矩阵与实验设计](./ch06_fisher_and_design.md) · [返回总目录](./README.md) · [下一章：CLI 与 Python API 自动化指南 →](./ch08_cli_and_python_api.md)

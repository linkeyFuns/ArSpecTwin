# ArSpecTwin V0.5 统一正演交付

开发基线为 PR #16 合并后的 `005ce27ee641beec95f1dcb49e740c573f89ce46`。主线推送触发的
CI 在该提交上通过 Python 3.12、3.13 和前端作业，`full` 仅在手动触发时执行。V0.5 为开发阶段，
软件包版本见仓库元数据。[主线 CI](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/48798476427)

## 可运行的场景

![三条光学薄路径共享场景和阵列观测契约](assets/v05_forward_architecture.svg)

图示覆盖三个兼容入口的光学薄路径。第四种输入可在真空坐标上组合宽波段物理展宽、连续谱、均匀
平板传输和阵列响应。受控平板模型有吸收时，场景分开返回本征谱和出射谱。

`execute_scene(spec, inputs)` 接收带运行身份、源摘要、波长介质、传输方式与采集方式的
`SceneSpec`。已有类型负责模型状态、参数及单位。M2 输入登记原子态、速率、电子条件、光程和
线宽。外部 Ar II 输入使用原有哈希绑定、部分布居和粒子账目，显式给定源网格和线宽。目录输入
登记带哈希的物种账本和气体温度。真空等离子体输入复用宽波段参数及原子快照，在探测器有效域
内按线中心选线，所声明的计算窗口必须覆盖该域。工作台由后端签发运行 ID。批处理沿用各自运行目录和
来源清单。受控场景的期望计数为确定性计算，模型中可用的随机设置仍由对应原入口管理。
真空等离子体场景的选线窗口沿用宽波段参数约束（190–1150 nm 内的允许窗口）。

| 入口 | 布居与层级 | 发射、展宽和传输 | 仪器与产物 |
|---|---|---|---|
| M2 工作台 `/api/m2/simulator/run` | Maxwellian 碰撞辐射（CR），15 态约化域 | Ar I 薄谱，原有 Voigt 线型及均匀采样 | 阵列响应，旧运行清单和下载契约 |
| 外部 Ar II 批处理 | 已绑定的部分布居，显式粒子和电荷约束 | 指定上态分支，Gaussian 薄谱，能级差光子能 | 阵列响应，原 JSON 输入与 JSON、NPZ 结果 |
| 全真空目录批处理 | Ar I / Ar II 截断玻尔兹曼，已选上态分数和柱密度 | 能级差光子能、热多普勒，入窗积分审计 | 阵列模拟配置，逐行账本、JSON 和 NPZ |
| 真空等离子体 `BroadbandForwardInput` | 探索性截断布居，吸收另登记表列能级 | 热多普勒、自然与受控碰撞展宽，选用连续谱和平板传输 | 在有效域内的确定性阵列期望计数 |
| 兼容入口 | M1、宽波段空气、EEDF 保留各自布居与来源声明 | M1、空气宽波段、EEDF 使用各自的线上展宽和数值配置 | 原阵列工作台及旧产物；SR430 仍使用扫描坐标和时间分箱 |

数据流为来源清单及原子快照 → 模型布居 → 辐亮度谱 → 传输 → 仪器观测 → 现有调用方落盘。
原子布居生成由相应模型处理。线积分与谱线累积复用 `spectra.atomic`、`spectra.cr` 与
`spectra.lines`。宽波段空气和原生真空复用展宽、连续谱与均匀平板计算。四类统一入口均使用
`GeneralSpectrometerModel` 的响应、线型、像素积分和计数链。场景输出用 `SpectrumV2` 明确
波长介质、每米谱密度和光子能量约定，`observation` 提供权威期望计数，`native` 保留原结果。
统一编排位于应用层，落盘由业务脚本或后端承担，D6 继续使用原 `RunSpec`。
场景校验已绑定的模型来源摘要，包括 M2 原子表、Ar II 布居文件、真空目录清单和等离子体原子快照。

这些场景的完整布居仅限缩减网络声明的态空间。已选上态和外部部分布居各自保留范围。真空
平板模型以同一截断配分函数得到发射与吸收侧布居，保留反转跃迁截断计数。探索性 Ar I 与
Ar II 密度和电子密度可独立给定，连续谱按已声明模型确定离子密度。早期空气路径的 4s 覆盖
沿用原有语义。真空等离子体场景拒绝 4s 覆盖、介质冲突、采集方式冲突和缺失的有效输入。
非 Maxwellian EEDF 使用既有专用入口。真实校准、绝对实测计数和瞬态采集仍有独立验收要求。

## 使用与重放

```powershell
# 五组历史正演及其数组和 CSV 摘要
.venv/Scripts/python.exe -m scripts.check_forward_replay --compare reports/v03-forward-reference-620757d.json

# 全真空目录和阵列预测，使用一个新的本地输出目录
.venv/Scripts/python.exe -m scripts.run_ar_line_catalog reports/v05-vacuum-demo --full-vacuum --excitation-temperature-ev 0.9 --neutral-argon-density-m3 1e20 --ar-ii-density-m3 1e17 --line-of-sight-m 0.05 --gas-temperature-k 300 --vacuum-instrument configs/simulate/synthetic_ar_vacuum_45_7000nm_v0.1.0.yaml

# 数值基准，输出 JSON 至新文件
.venv/Scripts/python.exe -m scripts.benchmark_spectral_grid configs/simulate/spectral_grid_benchmark_v0.5.json reports/v05-grid-demo.json
```

脚本执行前可按工作台参考准备本地原始表。外部布居和旧正演操作见既有使用说明。
[全真空批处理](guide/ch07_workbench_reference.md#76-预测扩展波段的真空谱与像素计数) ·
[外部 Ar II 布居](AR_II_PROJECT.zh.md#v04-外部布居与候选态映射)

全谱审计保留 3319 个源行、735 条完整定量跃迁和 2584 个缺少定量字段的线位。目录逐行记录
波长、Einstein A、缺失字段和身份，仅给已计算跃迁登记辐亮度。仪器选择另列实际落入窗口的
已计算线数。旧源表的 332 条 Ar I 与 296 条 Ar II 的跃迁 ID 分别与空气工作台匹配。
真空导出使用原生真空线坐标和能级差光子能，空气到真空的密度变换沿用 `SpectrumV2` 的
Jacobian 与适用域门禁。全谱 45–7000 nm、45–200 nm 短窗、6980–6990 nm 长窗分别选中
735、16、1 条。响应来自合成模板。

## 验证与接管

代码复审固定在 `207ab843fe9abbd7f188a4837019d833e3ea1cef`。独立只读复审结果为
Critical 0、Required 0、Suggestion 1。定向组 56 项通过，Ruff、mypy（含三个批处理
脚本共 466 个源文件）、依赖守卫和教材校验通过。四类场景的摘要错配分别拒绝，真空路径
拒绝错物种、跨快照重复能级、窗口覆盖不足及极窄线失真。

冻结谱契约的 Git blob 与 `005ce27` 一致，原夹具通过源码哈希校验。五组历史正演精确匹配。
用独立主线归档比较全、短、长三个真空窗口，12 份输出的 SHA-256 全部匹配。独立复跑收敛矩阵
得到相同数值字段，时间和内存只作各自机器实测。复审建议给单线、线比及像素增加独立精度门槛。
历史首轮草稿 [PR #17](https://github.com/linkeyFuns/ArSpecTwin/pull/17) CI 在
`7fdd8bca3ac4a597a4e8569db3ffcdd6db18cd0f` 上通过 Python 3.12、3.13 和前端，
`full` 按手动触发规则跳过。[分支 CI](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/48978721863)
PR #17 现已以 `84ffde6` 合并至 `main`，合并后主线 [CI #47](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/49064291794) 通过。
本地筛选回归与 GitHub 筛选结果见 [逐轮记录](../tasks/todo.md)。

## 后续工作与负责人决策

数值结果、收敛条件和窗口边界见 [收敛报告](V05_GRID_BENCHMARK.zh.md)。真实 811 nm
波长、仪器线型、暗计数和响应标定，独立放电观测、E4/E5、EEDF 近阈值、Ar II 态分辨
速率与自洽电离复合、历史产物身份迁移及许可证仍按项目原门禁处理。
V05-04 至 V05-08 的验收顺序见 [工作包](../tasks/plan.md)。

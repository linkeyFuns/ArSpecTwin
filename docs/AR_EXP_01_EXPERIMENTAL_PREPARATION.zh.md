# AR-EXP-01 纯氩实验对照准备方案

日期：2026-12-21。协议：`EXP-AR-v1.0.0`（保持 `PAUSED / BLOCKED`）。本方案定义纯氩实验光谱与 ArSpecTwin 现有纯 Ar 模型的最小对照路径；不创建编造数据，不修改原始文件，不宣称 E4–E6 或自洽电离平衡。

## 1. 当前状态与本地缺口

- 本地 `data/raw/`、`data/processed/`、`data/calibration/` 未发现可合法使用的纯氩实验光谱数据（`reports/ar-application-readiness-20261222/experiment-preparation.json` 中 `status=BLOCKED_MISSING_EXPERIMENTAL_DATA`，候选路径为空）。
- `EXP-AR-v1.0.0` 接口保持 `PAUSED / BLOCKED`，不是实验通过状态。
- 本轮已完成的是现有模型的可复现数值验证、数据就绪核验与合成图集；未伪造实验光谱、仪器标定或实验误差报告。
- 已选定的预备实验波段：745–815 nm（Ar I 4p–4s 孤立特征线，与 AR-01/AR-07/AR-LINE-01 对应；实际数据提供后按真实波段替换）；比较指标为波长残差、相对强度、孤立线强度比与理论-观测残差。
- 可运行准备流程入口：`research_preparation.load_research_preparation_package`、`research_workflow.run_research_workflow`，以及主分支实际存在的只读接口 `GET /api/experiment/status`、`POST /api/experiment/inspect-intake`（无本地真实数据时返回显式阻塞，不生成虚假结果）。

## 2. 优先复用现有成果

1. **spectro-acq**：保留原始纯氩实验光谱采集及原始元数据（仪器、光栅、狭缝、曝光/时间窗、暗背景、触发/门控、日期、操作与文件哈希）；不把处理后的数组冒充原始数据。
2. **spectra-platform**：完成标准化只读处理、波长/响应标定与来源清单，输出可追溯的标准化光谱与元数据；不在 ArSpecTwin 重建成套采集/处理平台。
3. **ArSpecTwin 研究准备与工作流**：
   - `arspectwin.simulate.research_preparation.load_research_preparation_package` 校验准备包、原始文件只读与 SHA-256 绑定；
   - `arspectwin.simulate.research_workflow.run_research_workflow` 执行只读六阶段流程（原始光谱→元数据/标定→标准化→理论-观测比较→参数诊断→证据归档）；
   - 复用现有只读接口（实验状态/摄入检查）时保持路径与严格 JSON 边界；研究准备/工作流核心以现有 Python 模块调用。

## 3. 必需输入清单

- 纯氩放电的原始光谱数据（至少覆盖计划 745–815 nm 对照波段；若同时比较宽波段/CR/DCMS 工况则扩展至相应 200–1100 nm 或 650–950 nm 区间）及原始文件 SHA-256；
- 波长标定（系数、协方差/不确定度、像素原点与坐标定义）；
- 相对响应/仪器线型（ILSF）以及适用域与不确定度；
- 暗背景、曝光/积分窗口与探测器计数模型；
- 放电条件记录（气体、压强、功率/脉冲、时间窗、几何/视线长度等可获得项）；
- 数据许可/使用范围确认与来源元数据；
- 任何缺失字段必须在准备包中显式阻塞，不得用默认值或零值填补。

## 4. 最小对照流程（数据到位后执行）

1. 由负责人确认数据许可与使用范围；将原始文件放入本地受管目录，记录相对路径与 SHA-256，保持只读。
2. 编写准备包清单（原始文件哈希、标定/响应/ILSF 引用、介质、单位、时间窗、适用域与许可/审查状态）。
3. 调用 `load_research_preparation_package` 进行只读检查；缺失标定/许可时返回显式阻塞原因，不产出伪造比较结果。
4. 运行 `run_research_workflow` 生成阶段报告；在未配置权威参数诊断提供者时，参数诊断阶段显式 `not_configured / blocked`。
5. 与 AR-01（Ar I 宽波段）、AR-02（Ar I + Ar II 独立叠加）、AR-06/AR-09（自吸收与 DCMS/HiPIMS 模拟假设）、AR-07（阵列/扫描仪器响应）进行理论-观测比较；记录残差、波长/强度单位、误差来源与模型适用域。
6. 将比较结果与工作流归档置于本地受管输出目录，仅作为 E0/E2/E3 或经审查的实验对照证据登记，不自动升级证据等级；任何 E4–E6 声明需独立标定/实验审查与负责人批准。

## 5. 验收与退出条件

- 存在合法、可追溯、只读的纯氩实验光谱与标定/响应元数据；
- 准备包检查通过且无隐式外推、介质换算或缺失项填充；
- 工作流报告逐阶段给出状态、残差与阻塞原因；
- 与既有 Ar 模型对比结果可复现，原始文件字节未被修改；
- 数据审查状态明确记录，未审查前不宣称科学批准；
- 真实 Ar I/Ar II 耦合 CR 继续独立受层 D 数据许可与科学门禁约束。

在数据到位前，AR-EXP-01 保持 `BLOCKED_MISSING_EXPERIMENTAL_DATA`；本轮只完成方案、现有模型验证与可复用的合成接口证据，不伪造实验结果。

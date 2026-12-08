> [← 附录 B：配套实验指引](./appendix_b_labs_guide.md) · [返回总目录](./README.md) · [附录 D：双语术语表与参考文献 →](./appendix_d_glossary_and_references.md)

# 附录 C｜科研图稿排印规范与本教材可复现配图说明

科研图稿不仅是“把曲线画出来”，更是物理量定义、符号语义与实验证据边界的视觉承载。本附录完整沉淀 ArSpecTwin 的科研图稿排印规范 v2（锚定 [科研图稿规范 v2](../scientific_figure_style_20261030.zh.md) 与机器可读样式配置 [profile.json](../assets/academic_figure_style_20261030/profile.json)），并给出本教材 12 幅可复现配图的代码生成方法与核验清单。

---

## C.1 官方依据与期刊规范差异辨析

在科研写作中，常见误区是将某一期刊的版面要求泛化为“全学界统一规范”。ArSpecTwin 明确区分不同出版体系的官方指南与本项目自身的排版选择，**绝不宣称所有期刊采用同一套字号或字体标准**：

| 官方参考来源 | 核实的核心要求 | 本项目（ArSpecTwin v2）的采用边界 |
|---|---|---|
| **IOP 图稿指南**（IOP Publishing，等离子体物理与光谱学核心期刊群，如 *PSST*, *J. Phys. D*） | 最终成品尺寸下文字建议 $8\text{–}12\ \mathrm{pt}$ ；单栏常见宽 $85\ \mathrm{mm}$ 、双栏/大图常见宽 $150\ \mathrm{mm}$ ；使用标准字体；图注置于正文；除颜色外须同时配合线型或符号编码以兼顾灰度打印与色觉障碍 | **本项目主要尺度参照**：以等离子体物理论文常用双栏宽 $150\ \mathrm{mm}$ 为默认基线，正文标签 $9\ \mathrm{pt}$ ；需要单栏 $85\ \mathrm{mm}$ 图时必须**重新排版**，严禁把 $150\ \mathrm{mm}$ 成品强行等比缩小后仍宣称字号达标 |
| **Nature 官方图稿指南**（Nature Portfolio） | 偏好 Arial / Helvetica 无衬线体；正文图文字 $5\text{–}7\ \mathrm{pt}$ 、面板标记（a, b, c）为 $8\ \mathrm{pt}$ 粗正体；保留可编辑矢量文字，去除多余装饰框与渐变 | 仅借鉴其简洁性、保留可编辑文字与无障碍配色理念；**不把 Nature 的 $5\text{–}7\ \mathrm{pt}$ 小字号与 IOP 规范混为一谈**，也不宣称本样式为 Nature 专属合规模板（见 `profile.json` 的 `basis` 字段声明） |
| **NIST SP 811 第 10 章**（SI 符号与数值排印规则） | 物理量符号斜体；单位、数值、运算符与化学物种正体；上下标严格按语义区分正斜体（描述性下标正体，运行索引/变量下标斜体） | 全面采用，在样式表与绘图脚本中为变量、描述标签、索引与单位分别分配独立文字角色，杜绝整条公式一律斜体或一律正体 |

---

## C.2 ArSpecTwin 科研图稿规范 v2（`arspectwin-physics-20261030`）

以下参数全部与仓库内唯一权威样式配置 [profile.json](../assets/academic_figure_style_20261030/profile.json)（`id: "arspectwin-physics-20261030"`, `version: "2.0"`）一一对应。

### C.2.1 画布尺寸、字体与字号层级

| 维度 | 规范值 | 说明与硬性约束 |
|---|---|---|
| **画布基准宽** | $150\ \mathrm{mm}$ （SVG `viewBox` 宽 $425.1968504\ \mathrm{pt}$ ，默认参考高 $205\ \mathrm{pt}$ ） | 按最终印刷/阅读尺寸直接排版；高度由信息密度决定，避免大面积无意义留白 |
| **中英文标签字体** | 英文 `Arial`、中文 `Microsoft YaHei`（`Arial, Microsoft YaHei, sans-serif`） | 同一图内所有说明角色保持一致，不依赖系统随机字体回退 |
| **数学与物理符号字体** | `Times New Roman, serif`（区分真实 `italic` 与 `normal` 字形） | 数学字体与标签字体有意分工，增强公式与坐标说明的视觉层次 |
| **正文标签字号（`body`）** | $9\ \mathrm{pt}$ | 坐标轴标题、图例、主节点标签 |
| **次级说明字号（`note`）** | $8\ \mathrm{pt}$ | 刻度标签、补充注释、工况参数标注 |
| **独立数学式字号（`equation`）** | $10\ \mathrm{pt}$ | `math`（斜体）与 `roman`（正体）主字号 |
| **数学上下标字号（`script`）** | $7\ \mathrm{pt}$ （即主字号的 $70\%$ ，`script_ratio: 0.7`） | **$70\%$ 为本项目固定选择**（并非期刊强制通用比例）。上下标必须真正缩小字号并调整基线，严禁仅移动基线而沿用主字号 |

### C.2.2 语义色彩与线宽编码

严禁使用大面积蓝色标题栏、立体阴影、背景渐变或纯装饰性图标；所有颜色均承载明确物理或逻辑语义：

| 颜色 / 样式角色 | 色值 / 线型 | 线宽 | 语义用途 |
|---|---|---|---|
| 主文字（`text`） | `#202020`（近黑色） | — | 全部正文、数学符号、刻度文字 |
| 主过程 / 主曲线（`blue` / `edge`） | `#275D7F`（深青蓝，实线） | $0.8\ \mathrm{pt}$ | 主物理过程、正向流、基准模型曲线、主箭头（`arrowhead`） |
| 次级 / 对照 / 扰动过程（`orange` / `secondary-edge`） | `#A75425`（暖赭橙，虚线 `3 2`） | $0.8\ \mathrm{pt}$ | 竞争过程、逆向反馈、对照模型或扰动分支（双编码：颜色 + 虚线） |
| 坐标轴与节点边框（`gray` / `axis` / `node`） | `#686868`（中灰） | $0.65\ \mathrm{pt}$ | 坐标轴脊线、网格辅助线、示意图节点边框 |
| 纸面与浅底（`paper` / `light`） | `#FFFFFF` / `#F3F6F8` | — | 默认纯白画布；节点填充仅用极浅冷灰 `#F3F6F8` |

### C.2.3 物理符号排印正误对照表（NIST SP 811 落地）

| 物理对象 | 规范排印 | 典型错误（禁止） | 判别规则 |
|---|---|---|---|
| 电子温度、电子密度 | $T_{\mathrm{e}}$, $n_{\mathrm{e}}$ | $T_e$, $n_e$, `T_e`, `n_e` | $T, n$ 为物理量（斜体）；下标 $\mathrm{e}$ 表“电子”属性（正体小下标） |
| 气体温度、中性氩密度 | $T_{\mathrm{g}}$, $n_{\mathrm{Ar}}$ | $T_g$, $n_{Ar}$ | $\mathrm{g}$ （gas）、 $\mathrm{Ar}$ （元素）均为描述性下标，正体 |
| 速率系数、转移频率 | $k_{ij}$, $r_{ij}$ | $k_{\mathrm{ij}}$, `k_ij` | $i, j$ 为运行状态索引，斜体小下标 |
| 逃逸因子（特定态） | $\beta_{\mathrm{1s4}}$, $A_{ul}$ | $\beta_{1s4}$, `beta_1s4` | `1s4` 为固定态名称（正体）； $u, l$ 为通配上下能级索引（斜体） |
| SI 复合单位 | $\mathrm{W\,m^{-2}\,sr^{-1}\,m^{-1}}$, $\mathrm{m^3\,s^{-1}}$ | `W/m^2/sr/m`, $W m^{-2}$ | 单位一律正体，指数为真实小上标，因子间留窄空格 |
| 科学计数法与数值 | $2\times 10^{16}\ \mathrm{m^{-3}}$ | `2e16 m^-3`, `2*10^16` | 数值正体，乘号使用 $\times$ ，数值与单位间留空格 |
| 数学运算符与微分 | $\exp$, $\ln$, $\mathrm{d}\lambda$ | $exp$, $d\lambda$ | 函数名与微分算子 $\mathrm{d}$ 正体；自变量 $\lambda$ 斜体 |
| 原子光谱项与物种 | $\mathrm{Ar\ I}$, $\mathrm{Ar\ II}$, $3p^6\,{}^1\mathrm{S} _ 0$ | *Ar I*, `Ar_I` | 物种符号正体；绝不把机器字段名、Python `**` 或裸 LaTeX 命令放进图内 |

---

## C.3 三格式交付物与交付前人工/机器双重检查清单

本教材及 ArSpecTwin 项目的每一幅规范配图均同步交付三种格式，分别位于 `docs/textbook/figures/` 下的三个子目录：

1. **SVG（`docs/textbook/figures/svg/*.svg`）**：主源文件格式，保留全部可编辑矢量文字（`svg.fonttype = 'none'`，禁止将文字转为不可检索的轮廓路径），便于后续期刊投稿微调或中英文版本切换。
2. **PDF（`docs/textbook/figures/pdf/*.pdf`）**：出版级矢量交付格式（`pdf.fonttype = 42` TrueType 嵌入），适用于 LaTeX / Pandoc / Quarto 排版与矢量印刷检查。
3. **PNG（`docs/textbook/figures/png/*.png`）**： $300\ \mathrm{dpi}$ 光栅预览图，用于 Markdown 文档、GitHub 渲染与组会幻灯片直接嵌入。需明确说明： $300\ \mathrm{dpi}$ 为项目文档预览输出标准，向特定期刊正式投稿时应核对该刊对线稿（常要求 $600\text{–}1200\ \mathrm{dpi}$ 或矢量 PDF/EPS）的具体规定。

**交付前必检六步（机器检查不可替代目视审查）**：
1. 核对画布宽是否按 $150\ \mathrm{mm}$ 成品尺寸排版，检查有无大面积留白或拥挤重叠；
2. 核对物理量斜体、单位/物种/描述性下标正体，确认图中无机器字段名（如 `electron_density_m3`）或 `1e22` 编程记号；
3. 放大 $200\%$ 目视检查关键上下标（如 $T_{\mathrm{e}}, n_{\mathrm{e}}, \gamma_{\mathrm{vdW}}, \mathrm{W\,m^{-2}\,sr^{-1}}$ ）是否真实缩小至约 $70\%$ 且基线定位准确；
4. 核对主/次过程是否同时具备色彩（`#275D7F` / `#A75425`）与线型（实线 / 虚线）双编码；
5. 核对 SVG/PDF 文字未被转为轮廓路径，且中英文标点与字体渲染无缺失方块；
6. 核对图内保持精炼短标签，完整物理假设（含 `simulation_assumption_only` 边界）、工况参数与数据来源写在正文图注中。

---

## C.4 一键复现本教材全部 12 幅规范配图

本教材全部 12 幅图均由确定性 Python 脚本 [generate_textbook_figures.py](./figures/generate_textbook_figures.py) 直接读取 [profile.json](../assets/academic_figure_style_20261030/profile.json) 并调用 `src/arspectwin/` 真实计算函数现场生成，确保**图中每一条曲线、每一个条件数与每条谱线位置均与代码逐位一致**（详见 [配图目录说明](./figures/README.md)）。

```powershell
# Windows PowerShell（仓库根目录执行）：重新生成全部 12 幅图的 SVG / PDF / 300 dpi PNG
.venv\Scripts\python.exe docs\textbook\figures\generate_textbook_figures.py
```

```bash
# Linux / macOS（仓库根目录执行）
.venv/bin/python docs/textbook/figures/generate_textbook_figures.py
```

---

## C.5 本教材 12 幅可复现配图总目录

| 图号 | 文件基名（位于 `docs/textbook/figures/{svg,pdf,png}/`） | 对应章节 | 图型分类 | 核心科学/工程信息 | 交付链接 |
|---:|---|---|---|---|---|
| TB-01 | `tb01_triple_coupling_pipeline` | [第 1 章](./ch01_oes_and_digital_twin.md) | 机理架构图 | 展示“等离子体动力学 → 辐射传输 → 阵列光谱仪”三重耦合正演链与反演/门禁闭环 | [SVG](./figures/svg/tb01_triple_coupling_pipeline.svg) · [PDF](./figures/pdf/tb01_triple_coupling_pipeline.pdf) · [PNG](./figures/png/tb01_triple_coupling_pipeline.png) |
| TB-02 | `tb02_air_vacuum_dispersion_jacobian` | [第 2 章](./ch02_atomic_data_and_coordinates.md) | 双面板科研曲线 | 展示 $185\text{–}1700\ \mathrm{nm}$ 内 Peck–Reeder 空气折射率 $(n-1)$ 、 $\lambda_{\mathrm{vac}}-\lambda_{\mathrm{air}}$ 及色散导数对谱密度 Jacobian 的修正量 | [SVG](./figures/svg/tb02_air_vacuum_dispersion_jacobian.svg) · [PDF](./figures/pdf/tb02_air_vacuum_dispersion_jacobian.pdf) · [PNG](./figures/png/tb02_air_vacuum_dispersion_jacobian.png) |
| TB-03 | `tb03_eedf_and_quadrature` | [第 3 章](./ch03_eedf_and_rate_integration.md) | 双面板数值对比 | 展示不同 $T_{\mathrm{e}}$ 的麦克斯韦 EEDF 与阈值截面重叠区间，及 $u=\sqrt{E}$ 4 点 Gauss–Legendre 相对梯形法的收敛优势 | [SVG](./figures/svg/tb03_eedf_and_quadrature.svg) · [PDF](./figures/pdf/tb03_eedf_and_quadrature.pdf) · [PNG](./figures/png/tb03_eedf_and_quadrature.png) |
| TB-04 | `tb04_ar_4s4p_cr_topology` | [第 4 章](./ch04_boltzmann_to_reduced_cr.md) | 能级拓扑示意 | 展示 Ar I 基态、4s 亚稳态（ $1\mathrm{s} _ 5, 1\mathrm{s} _ 3$ ）/ 共振态（ $1\mathrm{s} _ 4, 1\mathrm{s} _ 2$ ）与 4p 能级群之间的激发、混合、逐级与辐射逃逸通道 | [SVG](./figures/svg/tb04_ar_4s4p_cr_topology.svg) · [PDF](./figures/pdf/tb04_ar_4s4p_cr_topology.pdf) · [PNG](./figures/png/tb04_ar_4s4p_cr_topology.png) |
| TB-05 | `tb05_rate_matrix_equilibration` | [第 5 章](./ch05_rate_matrix_and_flux_budget.md) | 数值诊断对比 | 展示 15 态 CR 速率矩阵跨数量级元素分布及行范数平衡前后的条件数压缩与稳态残差收敛对比 | [SVG](./figures/svg/tb05_rate_matrix_equilibration.svg) · [PDF](./figures/pdf/tb05_rate_matrix_equilibration.pdf) · [PNG](./figures/png/tb05_rate_matrix_equilibration.png) |
| TB-06 | `tb06_broadening_regimes` | [第 6 章](./ch06_emission_and_line_broadening.md) | 参数区间标度图 | 展示 DCMS 与 HiPIMS 参数域下多普勒、自然、范德瓦尔斯与半经验斯塔克线宽贡献的交叉与主导区间 | [SVG](./figures/svg/tb06_broadening_regimes.svg) · [PDF](./figures/pdf/tb06_broadening_regimes.pdf) · [PNG](./figures/png/tb06_broadening_regimes.png) |
| TB-07 | `tb07_self_absorption_continuum` | [第 7 章](./ch07_self_absorption_and_continuum.md) | 双面板物理谱图 | 左 panel 展示 4s 亚稳态自吸收随 $\tau_0$ 增大引起的线芯压低与线型扁平化；右 panel 展示自由–自由与 Biberman 自由–束缚连续谱分工 | [SVG](./figures/svg/tb07_self_absorption_continuum.svg) · [PDF](./figures/pdf/tb07_self_absorption_continuum.pdf) · [PNG](./figures/png/tb07_self_absorption_continuum.png) |
| TB-08 | `tb08_adaptive_vs_uniform_grid` | [第 8 章](./ch08_multiscale_scientific_computing.md) | 数值精度–开销对比 | 展示 $200\text{–}1100\ \mathrm{nm}$ 宽波段下均匀网格漏峰失真与自适应非均匀源网格在窄线芯局部加密的节点分布与积分精度 | [SVG](./figures/svg/tb08_adaptive_vs_uniform_grid.svg) · [PDF](./figures/pdf/tb08_adaptive_vs_uniform_grid.pdf) · [PNG](./figures/png/tb08_adaptive_vs_uniform_grid.png) |
| TB-09 | `tb09_instrument_noise_regimes` | [第 9 章](./ch09_spectrometer_digital_twin.md) | 仪器性能诊断图 | 展示伪 Voigt ILSF 截断翼损失、读出噪声主导区 → 散粒噪声主导区 → 满阱饱和截断区的信噪比动态范围 | [SVG](./figures/svg/tb09_instrument_noise_regimes.svg) · [PDF](./figures/pdf/tb09_instrument_noise_regimes.pdf) · [PNG](./figures/png/tb09_instrument_noise_regimes.png) |
| TB-10 | `tb10_fisher_identifiability` | [第 12 章](./ch12_fisher_and_identifiability.md) | SVD 与置信椭圆 | 展示标准化灵敏度奇异值谱衰减、Fisher 信息矩阵 Cramér–Rao 置信椭圆倾斜及参数亮度补偿弱方向 | [SVG](./figures/svg/tb10_fisher_identifiability.svg) · [PDF](./figures/pdf/tb10_fisher_identifiability.pdf) · [PNG](./figures/png/tb10_fisher_identifiability.png) |
| TB-11 | `tb11_architecture_and_ci_pipeline` | [第 14 章](./ch14_scientific_software_architecture.md) & [第 16 章](./ch16_ci_cd_deep_dive.md) | 分层架构与流水线图 | 展示 `src/arspectwin` 内核、双契约层、FastAPI/React 离线全栈与 GitHub Actions 洁净室 CI 门禁协同结构 | [SVG](./figures/svg/tb11_architecture_and_ci_pipeline.svg) · [PDF](./figures/pdf/tb11_architecture_and_ci_pipeline.pdf) · [PNG](./figures/png/tb11_architecture_and_ci_pipeline.png) |
| TB-12 | `tb12_multi_agent_review_loop` | [第 17 章](./ch17_agentic_engineering_governance.md) & [第 18 章](./ch18_multi_agent_review_and_case_study.md) | 治理与审查闭环图 | 展示 `AGENTS.md` 约束下“实现智能体 → 确定性工具校验 → 独立只读审查智能体 → 人类最终签署”的四级闭环 | [SVG](./figures/svg/tb12_multi_agent_review_loop.svg) · [PDF](./figures/pdf/tb12_multi_agent_review_loop.pdf) · [PNG](./figures/png/tb12_multi_agent_review_loop.png) |

---

> [← 附录 B：配套实验指引](./appendix_b_labs_guide.md) · [返回总目录](./README.md) · [附录 D：双语术语表与参考文献 →](./appendix_d_glossary_and_references.md)

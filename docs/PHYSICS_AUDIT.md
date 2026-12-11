# 物理架构与代码审查

> 历史审查，现行仓库与模型调用见 [V0.3 接管基线](V03_BASELINE.zh.md)。

审查日期 2026-12-01。范围包括本地工作树、版本元数据、主要物理/仪器/反演入口、测试和保存产物清单。当前平台已是可运行的 Ar I 科研原型，P1 的合成闭环已经具备主要部件。P0 尚在进行，优先补齐跨层物理语义、仪器分流和可复核的验证基线。较新的 15 态约化 CR、29 跃迁、五温度有限库及局部留出、谱形混淆与像素采样对照，见实际进度和清单。 [当前进度](progress.md) · [English](PHYSICS_AUDIT.en.md)

## 仓库和运行环境

采用 src 布局的 Python 模块化单体。包元数据为 0.1.0，声明 Python 3.12–3.13，主依赖为 NumPy、SciPy、Pydantic、Typer、PyYAML、Matplotlib。当前 Windows 开发环境实读 Python 3.13.15、NumPy 2.5.3、SciPy 1.18.1、Pydantic 2.13.5、Typer 0.27.2、pytest 8.4.2。配置和来源记录分布于 `configs`、`data/manifests`，算例与冻结结果在 `reports`，组合工作流在 `workflows`，CLI 与本地平台复用包。CI 定义 Ubuntu/Python 3.12、3.13 的 Ruff、mypy、pytest 覆盖率任务。依赖采用版本范围，仓库和已保存产物依赖部分本机路径，包安装与科学重放需分别验证。 `git log` 显示当前 master 尚无提交，存在 Codex 内部检查点引用。版本沿革可从 CHANGELOG、执行日志和哈希清单追溯，无法用分支提交推断变更历史。 [依赖配置](../pyproject.toml) · [CI](../.github/workflows/ci.yml) · [工程审计](../tasks/engineering_audit_20261023.md)

## 科学差距

| 层 | 当前实现及证据 | 差距与优先级 |
|---|---|---|
| L0 原子与单位 | Ar I 数据包含能级、简并度、跃迁、A 值、相对强度字段、air/vacuum 与 observed/Ritz 标记、来源哈希和部分准确度。非同介质在部分正演入口已拒绝。 | P0 核对逐源许可、缺失精度和输入覆盖。量纲字段同时使用 eV、nm 与 SI 内部数组。缺少一条统一的波长/频率/角频率/波数密度转换契约及积分测试。 |
| L1 布居与动力学 | M0 可给上能级柱密度，M1 在选中能级集合内归一化 Boltzmann 权重，M2 支持保存布居和约化稳态 CR。电子能量概率密度积分和 Maxwell 参考是独立入口，另有外部 BOLSIG+ 速率导入。 | P0 明确外给电子密度、逃逸因子、损失及 34/40 逐级激发覆盖。区分电子温度、激发温度与气体温度。P2 统一瞬态、外部布居和非 Maxwell 输入，按数据成熟度实现 LTE/PLTE、日冕及分子闭合。 |
| L2 谱线与展宽 | 线面积由上态布居、A 和光子能量决定，观测相对强度保留为选择/元数据。Voigt 实现使用 Gaussian σ、Lorentz HWHM，仪器伪 Voigt 使用 FWHM。带单位的积分辐亮度与谱密度分开，像素沿边界积分。 | P0 已确认旧 M1 和约化 CR 路径把谱线中心传给 `hc/λ`，空气中心进入时会得到偏高能量。较新的布居到光谱接口已使用能级差。不能据此判定最新像素采样结果存在该偏差。版本化统一旧入口和分支比检查。物理线宽仍以外给为主，经验背景与物理连续谱需明确区分。 |
| L3 传输 | 主线谱采用各向同性、视线积分和光学薄条件，部分 CR 速率使用外给逃逸因子。 | P0 增量为独立均匀介质发射–吸收解析算子，显式给定光学厚度。CR 速率中的逃逸因子和视线吸收使用不同物理语义，未有依据时不叠加。 |
| L4 仪器 | 通用阵列模型支持波长依赖响应、仪器线型、像素积分、曝光、暗计数、Poisson/读噪声、饱和与 ADC。实验侧已有校准上下文和计数适配。 | P0 优先区分阵列计数与单色仪–PMT–SR430 脉冲计数。未找到可验收的 SR430 专用链路或项目实际单色仪、PMT 与触发标定记录。 |
| L5 反演与学习 | 已有有限库、非负亮度拟合、多起点 WLS/MAP、局部 Jacobian/SVD/Fisher、谱线归因和物理分组留出 Ridge 评估。 | P1 添加已知参数、不可辨识和多解的同一闭环验收。分数低只是拟合证据。置信区间需先明确统计模型、边界、噪声和校准条件。P3 优先真实分组防泄漏与域外测试。 |
| L6 验证与应用 | 有 CLI、本地页面、实验入库和只读输出、模型和来源审查、历史清单。 | P0 记录实际执行验证和未验证范围。样机仪器标定、实验盲测、发布许可和可移植重放仍需单独证据。 |

关键实现依据见 [旧 M1](../src/arspectwin/spectra/atomic.py)、[旧 CR 谱](../src/arspectwin/spectra/cr.py)、[布居到光谱](../src/arspectwin/simulate/m2_population_spectrum.py)、[线型和分箱](../src/arspectwin/spectra/lines.py)、[EEDF 及速率平均](../src/arspectwin/kinetics/electron_average.py)、[实验输入](../src/arspectwin/experiment/observation.py)、[学习评估](../src/arspectwin/learn/m1_evaluation_protocol.py)。

只读复核 NIST 650–950 nm 本地快照的 24 条空气波长。计算 `(hc/λ_air)/(ΔE×e)−1`，得到 +0.0274158% 至 +0.0275971%。该差量含表格能级与波长精度的影响，用于量化旧路径的能量约定差异，未据此改写任何原子数据或历史产物。 [对应快照清单](../data/manifests/ar_i_4p4s_650_950_v0.1.0.yaml)

本轮另复现了冻结 Ridge 报告重放失败。JSON 指标键的读取顺序与 Markdown 表格及章节的原顺序不同。只在内存按 train/validation/test 排序后，中英文报告均逐字重现。pytest 共收集 3,143 项，定向物理组 110 通过，独立历史学习组 4 通过、1 失败。 [测试证据](VALIDATION.md)

## 整改顺序

1. 本轮先补 L3 的可测试均匀介质算子。它接收已有等单位的薄极限谱辐亮度与显式光学厚度，保留既有冻结入口与默认工作流，验收使用零厚度、纯吸收、薄极限和厚极限。
2. 下一片对仍用空气中心计算能量的旧入口做逐分支量化和版本化迁移。沿用新布居接口的能级差约定之前，先检查低精度或不一致能级，明确与实测/真空 Ritz 波长的取舍，保留旧基准。**2026-12-02 已完成量化与可选迁移**（默认未切换），见 [光子能量约定审计](notes/photon_energy_convention_20261202.zh.md)。
3. 并行准备设备资料和权限清单。以实际单色仪、PMT 和 SR430 的观测方式建立数据契约及物理接口，再开始 P1 实验闭环。 [模型和公式](PHYSICS_MODELS.md) · [架构](ARCHITECTURE.md) · [验证](VALIDATION.md) · [路线与验收](ROADMAP.md) · [数据许可](provenance/DATA_LICENSES.md)

Ochkin 2009 的版本与第 2 章主题已核对。当前可访问的出版社页面不足以逐式核对（2.65）及（2.66）–（2.68）的页码、记号和归一化，公式的实现依据分别采用可核对的 NIST 辐亮度关系与均匀介质传输解析解。 [Ochkin 出版信息](https://www.wiley-vch.de/de/fachgebiete/naturwissenschaften/physik-11ph/atom-u-molekuelphysik-11ph9/spectroscopy-of-low-temperature-plasma-978-3-527-40778-1) · [NIST 辐射强度](https://www.nist.gov/pml/atomic-spectroscopy-compendium-basic-ideas-notation-data-and-formulas/atomic-spectroscopy) · [Rybicki & Lightman，第 1 章](https://crossfield.ku.edu/8901_2019A/readings/RybickiLightman_chap1.pdf#page=7)

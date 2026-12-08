> [← 附录 A：物理公式与源码索引](./appendix_a_formula_and_code_index.md) · [返回总目录](./README.md) · [附录 C：科研图稿排印规范 →](./appendix_c_scientific_figures_guide.md)

# 附录 B｜教学实验环境搭建与 18 个配套实验指引

本教材为第 1–18 章各配套了 1 个独立可运行的 Python 实验脚本，集中存放于 [docs/textbook/labs/](./labs/README.md)。全部 18 个实验遵循三项硬性教学工程原则：

1. **零私有数据依赖**：所有脚本均**不依赖**未入库的 `reports/`、`data/raw/`、`data/processed/` 或受版权约束的原始 LXCat 文件；在任何全新克隆的仓库中仅安装项目内 `.venv` 即可完整复现并通过全部断言。
2. **直接调用生产物理与工程内核**：脚本不是与项目割裂的玩具示例，而是直接导入 `src/arspectwin/` 与 `backend/` 中的真实模块，演示公式数值验证、奇异矩阵求解、误差边界审计与契约门禁。
3. **自包含断言与退出码契约**：每个脚本末尾均包含明确的数值容差或契约断言；验证通过时返回退出码 `0`，任何守恒违背或契约回归立即报错并退出非零状态码。

> **科学边界提醒**：全部配套实验均采用公开物理参数或合成算例运行，结果仅用于教学理解与代码契约验证（`simulation_assumption_only`），不构成真实光谱仪标定或实测放电精度验证。

---

## B.1 项目内虚拟环境（`.venv`）搭建步骤

ArSpecTwin 要求 **Python $\ge 3.12, < 3.14$**（详见 [pyproject.toml](../../pyproject.toml)），并强制使用仓库根目录下的项目内 `.venv`，严禁污染全局 Python 环境（见 [AGENTS.md](../../AGENTS.md) §4、§7）。以下命令均在仓库根目录 `ArSpecTwin/` 下执行。

### B.1.1 Windows PowerShell（Windows 10 / 11）

```powershell
# 1. 创建项目内虚拟环境（推荐 Python 3.12 或 3.13）
py -3.13 -m venv .venv

# 2. 升级 pip 并以可编辑模式安装核心依赖、开发测试工具与 Web 后端依赖
#    注：lab15（后端 API 契约实验）需要 .[web] 中的 fastapi 与 .[dev] 中的 httpx
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -e ".[dev,web]"

# 3. 核验核心包与依赖可正常导入
.venv\Scripts\python.exe -c "import arspectwin, numpy, scipy, pydantic, matplotlib, fastapi, httpx; print('ENV OK:', arspectwin.__file__)"
```

> **Windows 环境说明**：
> - 本项目 `pyproject.toml` 与 `tests/conftest.py` 已针对 Windows 临时目录权限问题配置了仓库外同级进程隔离目录，运行 `pytest` 时切勿改回默认系统 `%TEMP%`。
> - Windows PowerShell 5.1 不支持 `&&` 链式执行命令；请逐行执行或使用 `;` 分隔并检查 `$LASTEXITCODE`。

### B.1.2 Linux / macOS（bash / zsh）

```bash
# 1. 创建项目内虚拟环境（Python 3.12 或 3.13）
python3.13 -m venv .venv

# 2. 以可编辑模式安装核心、开发与 Web 后端依赖
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e ".[dev,web]"

# 3. 核验核心包导入
.venv/bin/python -c "import arspectwin, numpy, scipy, pydantic, matplotlib, fastapi, httpx; print('ENV OK:', arspectwin.__file__)"
```

### B.1.3 可选依赖组合速查

| 安装命令 | 包含核心包 | 适用教学与开发场景 |
|---|---|---|
| `pip install -e .` | `numpy`, `scipy`, `matplotlib`, `pydantic`, `PyYAML`, `typer` | 运行第 1–14 章纯物理/科学计算实验及重新生成 12 张规范配图 |
| `pip install -e ".[dev,web]"`（**推荐**） | 上述 + `pytest`, `ruff`, `mypy`, `hypothesis`, `httpx`, `fastapi`, `uvicorn` | 完整运行全部 18 个实验、教材完整性校验器与本地质量门禁 |
| `pip install -e ".[desktop]"` | 额外安装 `PySide6` | 仅体验既有桌面客户端时选装；全部教材实验不依赖 Qt |

---

## B.2 单实验执行与一键全量验证

### B.2.1 运行单个实验脚本

在仓库根目录直接调用项目 `.venv` 解释器运行对应脚本：

```powershell
# Windows PowerShell 示例
.venv\Scripts\python.exe docs\textbook\labs\lab01_first_spectrum.py
.venv\Scripts\python.exe docs\textbook\labs\lab05_singular_rate_matrix.py
.venv\Scripts\python.exe docs\textbook\labs\lab12_fisher_and_degeneracy.py
```

```bash
# Linux / macOS 示例
.venv/bin/python docs/textbook/labs/lab01_first_spectrum.py
.venv/bin/python docs/textbook/labs/lab05_singular_rate_matrix.py
.venv/bin/python docs/textbook/labs/lab12_fisher_and_degeneracy.py
```

### B.2.2 批量校验整本教材与全部 18 个实验

教材配套了自动化校验脚本 [verify_textbook.py](./verify_textbook.py)，同时执行静态完整性检查与实验批量运行：

- **静态文档审计**：检查全部 23 篇核心 Markdown 文档（`README.md` + 18 章 + 4 附录）与子目录 `README.md` 是否齐全；校验围栏代码块闭合、块级数学公式 `$$` 成对、全部相对链接可达、全部反引号仓库源码锚点真实存在；检查 18 个实验脚本命名唯一且齐全。
- **动态实验回归（`--run-labs`）**：在仓库根目录下使用当前 Python 解释器按序执行全部 18 个脚本（单脚本超时 120 s），要求每一个脚本退出码严格为 `0`。

```powershell
# 仅执行文档与锚点静态校验（通常 < 2 s）
.venv\Scripts\python.exe docs\textbook\verify_textbook.py

# 执行静态校验 + 顺序跑通全部 18 个配套实验（约 20–90 s）
.venv\Scripts\python.exe docs\textbook\verify_textbook.py --run-labs
```

```bash
# Linux / macOS 批量校验命令
.venv/bin/python docs/textbook/verify_textbook.py --run-labs
```

全部通过时终端将打印：

```text
Textbook verification PASSED: 23 core markdown files, 18 labs (executed=True), 0 broken links, 0 missing repo anchors.
```

> **进阶验证**：若同时希望核验整个 ArSpecTwin 软件仓库的静态类型、代码风格与核心测试集，可运行 `arspec-verify`（入口见 `src/arspectwin/verify.py`）或分别执行 `ruff check src tests`、`mypy src` 与洁净室 `pytest`（详见[第 16 章](./ch16_ci_cd_deep_dive.md)）。

---

## B.3 18 个配套实验总目录与验收标准

全部 18 个实验均已确认**零私有数据依赖**（无需 `reports/`、`data/raw/` 或 `data/processed/`）。各实验与教材章节、教学目标、预估耗时及核心断言标准如下：

| 序号 | 实验脚本 | 对应章节 | 核心学习目标 | 预计耗时 | 私有数据依赖 | 核心验证判据（退出码 0 条件） |
|---:|---|---|---|:---:|:---:|---|
| 01 | [`lab01_first_spectrum.py`](./labs/lab01_first_spectrum.py) | [第 1 章](./ch01_oes_and_digital_twin.md) | 贯通“原子跃迁 → 玻尔兹曼薄谱 → 阵列光谱仪数字孪生”三重耦合闭环，直观区分源谱密度与像素观测计数 | 1–3 s | 无 | 源谱非负有限、像素积分能量守恒、期望计数与含噪实现分离且标记 `simulation_assumption_only` |
| 02 | [`lab02_coordinates_and_jacobian.py`](./labs/lab02_coordinates_and_jacobian.py) | [第 2 章](./ch02_atomic_data_and_coordinates.md) | 验证 Peck–Reeder 空气/真空波长互逆转换、色散导数 Jacobian、 $\lambda/\nu/\omega/\tilde{\sigma}$ 坐标积分守恒及双光子能量约定差异 | 1–2 s | 无 | 往返波长误差 $< 10^{-14}\ \mathrm{m}$ 、各坐标积分为同一物理辐亮度、 $185\text{–}1700\ \mathrm{nm}$ 外越界准确抛错 |
| 03 | [`lab03_eedf_gauss_legendre.py`](./labs/lab03_eedf_gauss_legendre.py) | [第 3 章](./ch03_eedf_and_rate_integration.md) | 对比梯形法与 $u=\sqrt{E}$ 4 点 Gauss–Legendre 求积精度，演示尾概率检查不等于速率误差界及电子碰撞详细平衡 | 1–2 s | 无 | 分段线性截面下求积与解析参考高度一致、非法归一化 EEDF 拒绝静默重归一化、超弹性逆速率满足详细平衡 |
| 04 | [`lab04_cr_topology_and_coverage.py`](./labs/lab04_cr_topology_and_coverage.py) | [第 4 章](./ch04_boltzmann_to_reduced_cr.md) | 比较 M1 玻尔兹曼近似与约化碰撞–辐射（CR）拓扑布居差异，演示逃逸因子 $\beta$ 对 4s 共振态与辐射覆盖率的影响 | 1–3 s | 无 | 截断配分函数与 CR 布居非负守恒、 $\beta \in (0, 1]$ 改变共振态有效寿命并单调影响 4p 级联/逐级路径 |
| 05 | [`lab05_singular_rate_matrix.py`](./labs/lab05_singular_rate_matrix.py) | [第 5 章](./ch05_rate_matrix_and_flux_budget.md) | 构造跨 10+ 数量级刚性奇异速率矩阵 $\mathbf{M}$ ，验证列主元 QR 替换与行范数平衡求解、供体通量账本与 4s 混合扰动 | 1–3 s | 无 | 列守恒 $\lVert\mathbf{1}^\top\mathbf{M}\rVert_\infty \approx 0$ 、稳态残差极小、粒子数总和精确守恒、通量收支闭合 |
| 06 | [`lab06_broadening_regimes.py`](./labs/lab06_broadening_regimes.py) | [第 6 章](./ch06_emission_and_line_broadening.md) | 对比 DCMS 与 HiPIMS 工况下热多普勒、自然、Lindholm–Foley 范德瓦尔斯与半经验斯塔克四大展宽机制及 Voigt 面积守恒 | 1–3 s | 无 | 宽域 Voigt 积分归一化为 $1$ 、各展宽随 $T_{\mathrm{g}}/n_{\mathrm{Ar}}/n_{\mathrm{e}}$ 呈现正确标度律、斯塔克标注 `semi_empirical_scaling` |
| 07 | [`lab07_self_absorption_and_continuum.py`](./labs/lab07_self_absorption_and_continuum.py) | [第 7 章](./ch07_self_absorption_and_continuum.md) | 验证 4s 亚稳态自吸收 $\tau(\lambda)$ 线芯压低效应、`-expm1(-tau)/tau` 数值稳定性、显式 $\tau$ 门禁阻断及轫致/Biberman 连续谱 | 1–3 s | 无 | $\tau \to 0$ 无浮点相消、`optical_depth=None` 触发显式拒止、强 4s 线压低大于弱线、连续谱分项求和一致 |
| 08 | [`lab08_adaptive_grid_benchmark.py`](./labs/lab08_adaptive_grid_benchmark.py) | [第 8 章](./ch08_multiscale_scientific_computing.md) | 基准对比 $200\text{–}1100\ \mathrm{nm}$ 均匀粗网格与自适应非均匀源网格在窄线芯下的峰值与面积精度及内存/点数开销 | 1–4 s | 无 | 均匀粗网格出现显著漏峰或面积失真，自适应网格以少量节点保持线芯解析度与 `integrate_pixels` 能量守恒 |
| 09 | [`lab09_spectrometer_noise_and_saturation.py`](./labs/lab09_spectrometer_noise_and_saturation.py) | [第 9 章](./ch09_spectrometer_digital_twin.md) | 剖析波长依赖伪 Voigt ILSF 边界能量不重归一化契约、截断尾质量分数审计、散粒/读出噪声统计与满阱饱和掩膜 | 1–3 s | 无 | 边缘线能量按物理预期截断流失、截断质量限自动扩宽支集、高曝光准确触发饱和掩膜且不影响期望计数记录 |
| 10 | [`lab10_scan_acquisition_and_intake.py`](./labs/lab10_scan_acquisition_and_intake.py) | [第 10 章](./ch10_scan_acquisition_and_calibration.md) | 演示单色仪–PMT–SR430 时间分箱扫描正演、未标定请求阻断机制与 `EXP-AR-v1.0.0` 六类标定清单审验流程 | 1–3 s | 无 | 缺标定身份准确抛出 `ScanAcquisitionBlockedError`、合法合成扫描时间分箱与触发累积线性一致、标定请求包字段完整 |
| 11 | [`lab11_noisy_wls_multistart.py`](./labs/lab11_noisy_wls_multistart.py) | [第 11 章](./ch11_count_domain_inversion.md) | 在含泊松与读出噪声的合成计数谱上执行有界 WLS / MAP 与多起点优化，验证饱和像素掩膜剔除与多解一致性诊断 | 2–6 s | 无 | 多起点收敛至一致全局最优点、反演参数落入真值置信区间、MAP 先验正确约束弱方向并记录 `active_bounds` |
| 12 | [`lab12_fisher_and_degeneracy.py`](./labs/lab12_fisher_and_degeneracy.py) | [第 12 章](./ch12_fisher_and_identifiability.md) | 计算中心差分 Jacobian、标准化灵敏度、SVD 条件数与 Fisher 信息矩阵 / CRLB，揭示亮度补偿弱方向与波段残差归账 | 1–4 s | 无 | 满秩算例给出正定协方差矩阵，退化/强相关算例显式暴露大条件数与弱奇异方向且秩亏时返回 `covariance=None` |
| 13 | [`lab13_g2_gate_and_review.py`](./labs/lab13_g2_gate_and_review.py) | [第 13 章](./ch13_experimental_epistemology_gates.md) | 演练预注册冻结评估计划、`m2_g2` 门禁缺失输入阻断、人机分离签署状态机与分组岭回归旁路防泄露划分 | 1–3 s | 无 | 缺失必要输入时门禁严格报 `blocked`、机器检查通过但缺人工签署时不得放行、训练/验证/测试分组零重叠 |
| 14 | [`lab14_strict_contracts_and_atomic_io.py`](./labs/lab14_strict_contracts_and_atomic_io.py) | [第 14 章](./ch14_scientific_software_architecture.md) | 检验 `StrictModel` 拒绝未知字段与隐式类型强转、SHA-256 清单字节校验及临时文件 + `os.replace` 原子写入防半截文件 | 1–2 s | 无 | 未知键或非法类型被 Pydantic 严格拒收、单字节篡改立即触发哈希不匹配、原子写入在异常中断时保护原文件完好 |
| 15 | [`lab15_backend_api_contract.py`](./labs/lab15_backend_api_contract.py) | [第 15 章](./ch15_offline_fullstack_workbench.md) | 通过 FastAPI `TestClient`（离线内存调用，不占端口）验证 `/status`（200）、缺数据端点（409）、路径脱敏与回环 CSP 守卫 | 2–5 s | 无 | 缺失历史报告时返回明确 `available=false` 与 `409` 而非伪造零数组、响应载荷不含宿主机绝对路径 |
| 16 | [`lab16_ci_audit_walkthrough.py`](./labs/lab16_ci_audit_walkthrough.py) | [第 16 章](./ch16_ci_cd_deep_dive.md) | 程序化解析 `.github/workflows/ci.yml` 与 `pyproject.toml`，审计 Python 矩阵、marker 隔离配置与关键质量门禁是否齐全 | 1–2 s | 无 | CI 配置包含 ruff、mypy、洁净室 pytest 与前端构建阶段，自定义 marker 与 `pyproject.toml` 严格对齐 |
| 17 | [`lab17_agent_guardrails_checklist.py`](./labs/lab17_agent_guardrails_checklist.py) | [第 17 章](./ch17_agentic_engineering_governance.md) | 自动化审计 `AGENTS.md`、`.gitattributes`（`* -text`）与核心物理约束红线，模拟检测“放宽容差/行尾破坏”违规提交 | 1–2 s | 无 | 确认 `.gitattributes` 首行保留 `* -text`、`AGENTS.md` 单一事实源存在、模拟违规检测器准确拦截高危模式 |
| 18 | [`lab18_review_audit_simulation.py`](./labs/lab18_review_audit_simulation.py) | [第 18 章](./ch18_multi_agent_review_and_case_study.md) | 复现多智能体独立只读审查的五大典型防线（路径穿越、`-` 开头子进程参数注入、前端二次聚合、静默零数组与宽限放行） | 1–3 s | 无 | 全部五类构造的缺陷样本均被确定性校验规则捕获并返回明确拒绝原因 |

---

## B.4 常见问题排查（FAQ）

1. **报错 `ModuleNotFoundError: No module named 'arspectwin'`**：
   确认使用的是项目内 `.venv` 解释器，且已在仓库根目录执行过 `pip install -e ".[dev,web]"`，不要直接调用系统全局 `python`。
2. **`lab15_backend_api_contract.py` 报错缺少 `fastapi` 或 `httpx`**：
   执行 `.venv/Scripts/python.exe -m pip install -e ".[dev,web]"`（Linux/macOS 用 `.venv/bin/python`）补齐 Web 与测试依赖。
3. **跨机运行全库 `pytest` 时看到部分历史用例失败，是否代表实验环境损坏？**
   不是。全新克隆的仓库不包含本地生成的 `reports/`、`data/raw/` 与 `data/processed/`，对应依赖本地产物的测试由 `pyproject.toml` 中的 `local_reports` / `local_raw_data` / `local_processed_data` marker 标识；本教材全部 18 个实验均不依赖这些私有产物，可在任何洁净克隆环境中 100% 通过。
4. **Windows 上生成或查看配图时中文字体告警**：
   Windows 自带 `Microsoft YaHei`（微软雅黑）与 `Arial` / `Times New Roman`；若在精简版 Linux 容器中运行配图脚本且缺少微软雅黑，可安装 Noto Sans CJK / Liberation 字体族，或以 SVG 矢量文字在排版端渲染（详见[附录 C](./appendix_c_scientific_figures_guide.md)）。

---

> [← 附录 A：物理公式与源码索引](./appendix_a_formula_and_code_index.md) · [返回总目录](./README.md) · [附录 C：科研图稿排印规范 →](./appendix_c_scientific_figures_guide.md)

# 教材配套可运行教学实验（`docs/textbook/labs/`）

本目录包含与《ArSpecTwin 跨学科教材》第 1–18 章一一对应的 **18 个独立可运行 Python 实验脚本**。

## 设计原则
1. **零私有数据依赖**：全部实验仅调用 `src/arspectwin/`、`backend/` 核心 API、仓库内受版本控制的公开配置/夹具或显式合成算例，在任何新克隆的机器上均可直接运行，不依赖本地忽略的 `reports/` 或 `data/raw/`；
2. **模拟边界透明**：涉及光谱正演与反演的实验均显式打印 `simulation_assumption_only` 提示，不将模拟自洽表述为实测验证；
3. **自带数值断言**：每个脚本不仅打印教学观测数据，还内置关键守恒/容差/拒绝路径断言，退出码为 `0` 表示实验验证通过；
4. **代码风格合规**：全部实验脚本均纳入仓库 `ruff check .` 检查范围。

## 运行方式

```powershell
# 运行单个实验（需在仓库根目录使用项目 .venv）
.venv\Scripts\python.exe docs/textbook/labs/lab01_first_spectrum.py

# 一键运行全部 18 个实验并校核教材完整性
.venv\Scripts\python.exe docs/textbook/verify_textbook.py --run-labs
```

## 实验清单

| 实验脚本 | 对应章节 | 核心验证内容 |
|---|---|---|
| `lab01_first_spectrum.py` | 第 1 章 | 最小 Ar I 四线正演到通用硅基光谱仪像素计数闭环 |
| `lab02_coordinates_and_jacobian.py` | 第 2 章 | Peck–Reeder 空气↔真空往返精度、谱密度 Jacobian 与光子能量双约定对比 |
| `lab03_eedf_gauss_legendre.py` | 第 3 章 | $u=\sqrt{E}$ 四点 Gauss–Legendre 精确求积、截断尾审计与 `quad` 交叉核验 |
| `lab04_cr_topology_and_coverage.py` | 第 4 章 | 15 态约化 CR 拓扑与 `coverage_mode`（`strict` vs. `report_missing`）校验 |
| `lab05_singular_rate_matrix.py` | 第 5 章 | 奇异速率矩阵 QR 选行 + 行平衡缩放条件数对比与稳态残差验证 |
| `lab06_broadening_regimes.py` | 第 6 章 | DCMS vs. HiPIMS 工况下热多普勒/自然/范德瓦尔斯/斯塔克与 Voigt 线型对比 |
| `lab07_self_absorption_and_continuum.py` | 第 7 章 | `-expm1(-τ)/τ` 数值稳定性、4s 亚稳态自吸收与电子–离子连续谱计算 |
| `lab08_adaptive_grid_benchmark.py` | 第 8 章 | 自适应非均匀源网格 vs. 均匀网格积分精度与 `integrate_pixels` 守恒基准 |
| `lab09_spectrometer_noise_and_saturation.py` | 第 9 章 | 读噪/散粒/饱和三区 SNR、伪 Voigt 截断尾审计与解析后端契约拒绝 |
| `lab10_scan_acquisition_and_intake.py` | 第 10 章 | 合成时间分箱扫描回放、未标定硬件阻断与 `EXP-AR` 清单校验 |
| `lab11_noisy_wls_multistart.py` | 第 11 章 | 含噪模拟观测计数域 WLS/MAP 多起点拟合与解一致性诊断 |
| `lab12_fisher_and_degeneracy.py` | 第 12 章 | 中心差分 Jacobian、SVD 奇异值秩亏拒绝与 Fisher Cramér–Rao 下界 |
| `lab13_g2_gate_and_review.py` | 第 13 章 | `G2EvaluationPlan` 预注册冻结校验与人机分离签署契约 |
| `lab14_strict_contracts_and_atomic_io.py` | 第 14 章 | Pydantic `StrictModel` 严禁多余字段与 `atomic_io` 原子替换写入验证 |
| `lab15_backend_api_contract.py` | 第 15 章 | FastAPI `TestClient` 实测 `/api/experiment/status`、`run_id` 白名单拦截与脱敏 |
| `lab16_ci_audit_walkthrough.py` | 第 16 章 | YAML 1.1 `'on'` 陷阱复现、`.github/workflows/ci.yml` 审计与 `marker` 载荷检测 |
| `lab17_agent_guardrails_checklist.py` | 第 17 章 | 自动化检验 `AGENTS.md`、`.gitattributes * -text` 与仓库关键防线 |
| `lab18_review_audit_simulation.py` | 第 18 章 | 模拟独立只读审查核查：CSP 回环守卫、CR 介质能量不变性与脱敏路径 |

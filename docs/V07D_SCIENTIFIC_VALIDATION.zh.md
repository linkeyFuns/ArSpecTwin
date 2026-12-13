# ArSpecTwin V0.7-D：科学验证、瞬态精度与多物种系统收敛报告

> **基线与版本边界**：本阶段基于 `main` 提交 `041e35f646b395c0331959ebf97041bd7e8b639e`（PR #19 `9adcb7c` 与 PR #20 `041e35f` 均已合并，常规 [CI #49095240460](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/49095240460) 通过）在任务分支 `arspectwin_v07d_scientific_convergence` 交付。软件包正式版本元数据保持 `0.2.0`；冻结契约 `src/arspectwin/spectra/contract_v2.py`（blob `7a450905fba892d1a7f920458a69256384c46160`）与五组历史正演基线保持逐字节/逐数组兼容。

## 1. V07-D01：六类验证层级严格分离

本仓库严格区分以下六类独立状态，**不得将软件实现完成或合成闭环通过表述为真实实验验证**：

| 层级 | 定义 | 当前 V0.7-D 实际状态 |
|---|---|---|
| 1. 软件实现完成 | API、契约、CLI、后端与前端代码可运行并通过静态与单元测试 | DONE（V06、V07-B/C、V07-D01–D08） |
| 2. 数值验证完成（E2） | 解析解、矩阵指数 `expm`、Wigner 3-j 求和守恒、独立细网格/双求解器收敛对照 | DONE（含瞬态 CR、`Radau`/`BDF`、N₂ $^3\Pi$ 精确哈密顿量） |
| 3. 合成反演完成（E3） | 同模型与跨模型合成参数恢复、Fisher 局部可辨识性与不确定度传播 | DONE（含 Ar I、M2、N₂ $T _ {\mathrm{rot}}$ 及八轴失配） |
| 4. 科学模型适用性验证 | 量化物理近似边界、失配残差与不可靠诊断拒绝域 | DONE（Hund (b) 分辨率适用域、瞬态门控与八轴模型失配） |
| 5. 真实仪器标定（E4） | Andor 单色仪 + PMT + SR430 同配置波长/ILSF/暗计数/响应/线性域/时间响应实测标定 | **BLOCKED（见第 9 节 V07-A）** |
| 6. 独立放电实验验证（E5–E6） | 独立留出放电实测与盲测评估，绑定冻结评价协议与人工审批文件 | **BLOCKED（门禁硬阻断，E4 不可自动晋升 E5）** |

历史任务表 [TASKS.md](../TASKS.md) 中原标注 `DEFERRED` 的 `V05-08` 已正式映射为 `V07-C` 与 `V07-D04 / V07-D05`。

---

## 2. V07-D02：实验验证声明硬门禁

新增核心模块 [validation_gate.py](../src/arspectwin/infer/validation_gate.py) 并接入 [unified_problem.py](../src/arspectwin/infer/unified_problem.py)（0 新增包边、0 新增模块环）：

- **直接复用 EXP-AR 既有契约**：审批记录 `ExperimentalApprovalRecord` 直接复用 `arspectwin.experiment.intake.HumanReviewRecord`（审稿人、带时区 `reviewed_at`、全部 4 项人工核对清单）与 `arspectwin.schemas.DatasetRole`，不建立第二套重复审批系统。
- **拒绝裸字符串声明**：仅填写 `ForwardModelIdentity.review_status="approved"` 与 `DiagnosticObservation.approval_record_id="..."` 时，`_validation_claim_for` 永远只返回 `claim_scope="experimental_unapproved_diagnostic"` 且 `experimental_validation=False`；启用 `strict_validation_gate=True` 时直接抛出 `ExperimentalValidationGateError("missing_approval_binding")`。
- **十二项强校验**：要求磁盘审批 JSON 文件实际存在（拒绝符号链接与根目录逃逸）、文件 SHA-256 与规范内容 `content_sha256` 双一致、评价协议 `evaluation_protocol_frozen_before_eval=True`、模型 ID/来源哈希/精确 `code_version` 全一致、观测 ID/规范 `observation.digest()`/标定配置哈希全一致，且实测波长、介质及可选 SR430 峰值计数率全部落在已审批标定域内。
- **严格隔离 E4 与 E5–E6**：已验证的 E4 标定绑定仅返回 `claim_scope="device_calibration_validated"`、`calibration_validated=True`、**`experimental_validation=False`**；E5/E6 必须同时具备 `independent_holdout_observation=True` 且 `dataset_role` 为 `validation` 或 `blind_test`。

---

## 3. V07-D03：瞬态 CR 与有限门控 SR430 精度治理

升级 [transient_cr.py](../src/arspectwin/kinetics/transient_cr.py) 与 [transient_sr430.py](../src/arspectwin/simulate/transient_sr430.py)，并在 [test_v07d_transient_precision.py](../tests/test_v07d_transient_precision.py) 建立独立收敛与边界验证：

- **双求解器与多工况收敛基准**：在短脉宽（ $5\ \mu\mathrm{s}$ ， $n _ {\mathrm{e}} = 10^{16}\ \mathrm{m}^{-3}$ ）与长脉宽强密（ $40\ \mu\mathrm{s}$ ， $n _ {\mathrm{e}} = 10^{18}\ \mathrm{m}^{-3}$ ）HiPIMS 驱动下，`Radau`（ `rtol=1e-11` ）与 `BDF`（ `rtol=1e-9` ）激发态峰值相对偏差 $< 10^{-5}$ ，粒子守恒相对误差 $< 10^{-11}$ 。
- **修复有限节点瞬时峰值漏检与节点间窄峰积分**：`TransientCRSolution` 暴露只读驱动拐点 `drive_knots_s` 与内部自适应 ODE 步点 `ode_step_times_s`。`observe_transient_sr430` 对每个 `(bin, jitter_shift)` 区间先按内部 $C^0$ 拐点切分，再按最大绝对误差优先执行自适应 Gauss–Legendre 细分，并在包含端点、驱动拐点、ODE 步点与加密探针的候选集上结合 `scipy.optimize.minimize_scalar`（有界连续寻峰）求真峰值。在单箱 `20 us` 内构造落于 GL-3 节点（ `2.25 us` 与 `10.0 us` ）死区正中的 `1.2 us` 窄峰（ `6.1 us` ），即便关闭自适应积分，连续寻峰仍精准触发 `sr430_linear_rate_exceeded` 拦截；开启自适应细分后单箱积分相对 200 箱精细参考误差 $< 5 \times 10^{-4}$ 。
- **高斯触发抖动尾截断与全协方差定律（Law of Total Covariance）**：暴露 `jitter_support_sigma_halfwidth`（ $\sqrt{2} x _ {\max}$ ）与双侧尾概率 `jitter_tail_probability_outside_nodes`（ $\mathrm{erfc}(x _ {\max})$ ；5 阶约 $4.28 \times 10^{-3}$ ，9 阶降至 $< 10^{-5}$ ）。针对 $W _ s$ 次独立触发扫频的逐触发随机抖动 $\delta t^{(w)} \sim \mathcal{N}(0, \sigma _ {\mathrm{jit}}^2)$ ，计算超 Poisson 额外方差与箱间协方差：

$$
\mathrm{Cov}(C _ {s,a}, C _ {s,b}) = \delta _ {ab}\,\mathbb{E}[C _ {s,a}] + W _ s\,\mathrm{Cov} _ {\delta t}\bigl(\lambda _ {s,a}(\delta t),\,\lambda _ {s,b}(\delta t)\bigr)
$$

- **模型边界声明不变**：当前仍为闭合 15 态 Ar I 约化 CR，不含壁面扩散淬灭、Ar I/Ar II 电离复合、溅射金属冷却与气体稀薄化，不得宣称完整自洽 HiPIMS 放电模拟。

---

## 4. V07-D04：N₂ 第二正系分子光谱科学验证与适用域修正

### 4.1 文献常数与离心畸变核查

已对 [n2_sps_v0_minimal_v0.1.0.yaml](../configs/models/n2_sps_v0_minimal_v0.1.0.yaml) 补全逐项来源、表号与不确定性备注（未编造任何 $v' \ge 1$ 跃迁概率）：

| 常数项 | 上态 $C\,^3\Pi _ {\mathrm{u}}$ | 下态 $B\,^3\Pi _ {\mathrm{g}}$ | 原文献表号 / 页码 / 审计说明 |
|---|---|---|---|
| $T _ {\mathrm{e}}, \omega _ {\mathrm{e}}, \omega _ {\mathrm{e}} x _ {\mathrm{e}}, B _ {\mathrm{e}}, \alpha _ {\mathrm{e}}$ | `89136.88`, `2047.18`, `28.445`, `1.82473`, `0.01868` $\mathrm{cm}^{-1}$ | `59619.35`, `1733.39`, `14.122`, `1.63745`, `0.01791` $\mathrm{cm}^{-1}$ | Huber & Herzberg (1979) / NIST Chemistry WebBook `C7727379` 公开汇编（单位 $\mathrm{cm}^{-1}$ ） |
| 离心畸变 $D _ {\mathrm{e}}$ | `6.6e-6` $\mathrm{cm}^{-1}$ （有效 $v=0$ 文献值） | `[5.9]e-6` $\mathrm{cm}^{-1}$ （近似/带方括号值） | Huber & Herzberg 简表对 $C\,^3\Pi _ {\mathrm{u}}$ 留空（`—`），对 $B\,^3\Pi _ {\mathrm{g}}$ 记为 `[5.9]e-6`；Kratzer 估算 $4 B _ {\mathrm{e}}^3 / \omega _ {\mathrm{e}}^2$ 分别为 `5.80e-6` 与 `5.84e-6`，高分辨 FTIR（Roux et al. 1993）受微扰呈 `5.7–6.6e-6` 区间，已显式标注高 $N$ 离心不确定性 |
| 自旋–轨道常数 $A _ 0$ | `39.1` $\mathrm{cm}^{-1}$ （ $Y \approx 21.5$ ） | `42.2` $\mathrm{cm}^{-1}$ （ $Y \approx 25.9$ ） | Lofthus & Krupenie (1977) *JPCRD* 6(1), 113–307；Roux, Michaud & Vervloet (1993) *JMS* 158, 270–277；Hund (b) 最小模型忽略此项，已由独立三重态参考定量评估 |
| $v'=0$ 爱因斯坦 $A$ | `(0,0) 1.31e7`, `(0,1) 8.84e6`, `(0,2) 3.56e6` $\mathrm{s}^{-1}$ | — | Gilmore, Laher & Espy (1992) *JPCRD* 21(5), p. 1062 Table 9 直接积分列（3 位有效数字）；未直接核验前不补造 $v' \ge 1$ |

### 4.2 独立 $^3\Pi _ {\mathrm{u}} \to {}^3\Pi _ {\mathrm{g}}$ 精确中间耦合参考谱与分辨率适用域

新增 [molecular_n2_reference.py](../src/arspectwin/spectra/molecular_n2_reference.py) 直接对角化 $1 \times 1$ （ $J=0$ ）、 $2 \times 2$ （ $J=1$ ）与 $3 \times 3$ （ $J \ge 2$ ）Hund (a) 转动–自旋轨道哈密顿量，并用本征矢变换精确 Wigner 3-j 偶极矩得到全部 9 条主支与 18 条伴支：

- **第一性原理核验**：任意 $(A', A'')$ 下所有上态严格满足 $\sum _ {J'', i''} S(J', i'; J'', i'') = 2 J' + 1$ （精度 $< 10^{-12}$ ）；当 $A' = A'' = 0$ 时配分函数精确为 $3 Q _ {\mathrm{rot,case(b)}}$ ，全谱相对 $L _ 2$ 差异 $< 10^{-4}$ 。
- **多分辨率跨模型 $T _ {\mathrm{rot}}$ 反演偏差实测**（真值由独立精确 $^3\Pi$ 三重态模型在 $T _ {\mathrm{rot}} = 650\ \mathrm{K}$ 生成，以 Hund case (b) 最小模型在 1% 相对噪声尺度下反演 `(0,0)` 谱带）：

| 仪器线型 FWHM (nm) | 三重态 vs Hund (b) 谱形相对 $L _ 2$ | 反演 $\hat{T} _ {\mathrm{rot}}$ (K) | 系统偏差 (K / %) | 约化统计量 $\chi^2 _ \nu$ | 科学适用域结论 |
|---:|---:|---:|---:|---:|---|
| 0.02 | 0.6660 | 728.65 | +78.65 (+12.10%) | 46.266 | **不可用**（三重态精细结构清晰分辨） |
| 0.05 | 0.2835 | 818.01 | +168.01 (+25.85%) | 13.985 | **不可用**（自旋分裂被误拟合为高转动温度） |
| 0.10 | 0.0992 | 741.31 | +91.31 (+14.05%) | 2.290 | **不推荐**（此前粗估的 0.10 nm 仍有 +14% 显著正偏） |
| 0.25 | 0.0248 | 675.68 | +25.68 (+3.95%) | 0.336 | **可用**（跨模型系统偏差 $< 5\%$ ） |
| 0.50 | 0.0074 | 658.70 | +8.70 (+1.34%) | 0.056 | **可用**（跨模型系统偏差 $< 1.5\%$ ） |

据此已将目录配置 `applicability_and_limitations` 中 Hund case (b) 最小模型的适用域正式收紧至 **ILSF FWHM ≥ 0.25 nm**；高于此分辨率的谱图应使用精确 $^3\Pi$ 三重态模型。同时验证了窄窗下 Lorentz 长谱翼截断损失（捕获率 $< 97\%$ ）及空气/真空积分守恒（相对偏差 $< 5 \times 10^{-4}$ ）。

---

## 5. V07-D05：受控光学薄 Ar I + N₂ SPS 多物种场景

新增 [multispecies_scene.py](../src/arspectwin/simulate/multispecies_scene.py) 与 [test_v07d_multispecies_ar_n2.py](../tests/test_v07d_multispecies_ar_n2.py)：

- 复用 `atomic_cr_spectrum`、`synthesize_n2_sps_spectrum` / `synthesize_n2_sps_triplet_reference`、`SpectrumV2` 与 `observe_exit_spectrum`，强制两物种共享同一波长网格、同一介质、同一光子能量约定（ `LEVEL_ENERGY_DIFFERENCE` ）与同一 `PER_METRE` 辐亮度单位。
- 严格标注 `coupling_regime="independent_prescribed_populations_superposition"`，显式拒绝未实现的 `coupled_ar_n2_kinetics` 与 `uniform_slab` 自吸收组合，绝不宣称自洽 Ar–N₂ 化学动力学。
- 验证了出射谱、阵列预期计数与 SR430 预期计数三层的精确线性加和性（相对误差 $< 10^{-12}$ ），并通过混线审计自动检出 Ar I 357.66 nm 与 N₂ SPS `(0,1)` 357.69 nm 谱带头的严重混叠，同时排除孤立线 Ar I 360.65 nm。

---

## 6. V07-D06：瞬态与分子光谱工作台及浏览器实跑验收

新增薄后端服务 [transient_molecular_workbench.py](../backend/transient_molecular_workbench.py)、路由 [transient_molecular.py](../backend/routers/transient_molecular.py)（`/api/workbench-v07/*`）与模块化前端面板 [TransientMolecularWorkbench.tsx](../frontend/src/components/TransientMolecularWorkbench.tsx)（前端零科学重算）：

- 覆盖 N₂ 分子带模拟（Hund (b) 与独立 $^3\Pi$ 参考叠加）及 $T _ {\mathrm{rot}}$ 跨模型诊断、Ar I + N₂ 混合谱叠加与混线审计表、HiPIMS 驱动波形 $T _ {\mathrm{e}}(t)$ / 瞬态 4p vs QSS 布居 / 波长–时间二维 SR430 门控热图与抖动额外方差曲线，以及未审核非 Maxwellian EEDF 瞬态请求拦截（HTTP 422）。
- 已于本地回环 `http://127.0.0.1:8017` 启动同源生产服务并由浏览器实跑完成全部 4 项端到端交互操作：零未捕获控制台/JS 报错，界面显式呈现合成状态、适用域警告与缺失物理清单。

---

## 7. V07-D07：诊断鲁棒性与八轴模型失配拒绝基准

新增核心诊断可靠性评估器 [mismatch_diagnostics.py](../src/arspectwin/infer/mismatch_diagnostics.py) 与八轴失配验证套件 [test_v07d_model_mismatch.py](../tests/test_v07d_model_mismatch.py)：

- `assess_diagnostic_reliability` 综合检验收敛状态、参数贴边、多初值不一致、局部秩亏、卡方上尾 $p$ 值、白化残差滞后一阶自相关 $\rho _ 1$ 、符号游程 $z$ 值与局部最大白化残差，输出 `reliable_under_model_assumptions` / `caution_elevated_residuals` / `rejected_unreliable_diagnostic` 三态判定与结构化拒绝原因码。
- 八类独立失配实测结论：
  1. **不同网格**（9 点像素平均 vs 点采样）：离散误差远小于噪声，保持可靠恢复（偏差 $< 5\%$ ）。
  2. **不同线型**（Voigt vs Gaussian）：触发 `chi2_model_mismatch_exceeds_noise` → **拒绝**。
  3. **波长偏移**（ `+0.035 nm` ）：导数型反对称残差触发 `coherent_residual_structure_mismatch` → **拒绝**。
  4. **响应倾斜**（ `+12%/nm` ）：局部 $3\sigma$ Fisher 区间覆盖率失效；当上能级 $E _ u$ 与波长近线性共线时呈现“隐匿型偏差（stealth mismatch）”，证明仅靠残差不能替代真实标定与不确定度传播。
  5. **未知混线**（ `752.12 nm` 注入）：触发 `localized_outlier_or_unknown_blend` → **拒绝**。
  6. **原子数据扰动**（单线 $A _ {ul}$ 扰动 `+25%` ）：三线不自洽触发 `chi2_model_mismatch_exceeds_noise` → **拒绝**。
  7. **N₂ 精细结构近似**（ `0.04 nm` 三重态真值用 Hund (b) 反演）：触发 `chi2_model_mismatch_exceeds_noise` → **拒绝**。
  8. **瞬态源误用稳态 CR**（HiPIMS 早期余辉 4p 相对布居由 4s 滞后主导）：稳态模型反演 $T _ {\mathrm{e}}$ 严重偏离或被可靠性门禁拒绝。

---

## 8. V07-D08：工程复杂度审计与定点治理

对五个重点模块执行实际职责、重复逻辑与依赖方向审计（不机械按行数拆分）：

- `infer/unified_problem.py`（1163 行）：已抽离纯职责的 `infer/validation_gate.py`（零模块环、零新增包边）并消除 `gaussian_wls` 与 `gaussian_map` 间的 Cholesky 白化重复代码。
- `infer/line_identification.py`：清理 V0.6-A 历史非阻断审查建议，将 3 点 Lagrange 抛物线插值顶点改为以 $x _ 1$ 为原点的中心化差分公式，消除大波长坐标下的浮点相消误差。
- `backend/diagnostics_engine.py`（867 行）与 `frontend/src/components/DiagnosticsWorkbench.tsx`（766 行）：未继续堆叠 V0.7-D 瞬态/分子职责，改为独立薄服务 `backend/transient_molecular_workbench.py` 与独立组件 `TransientMolecularWorkbench.tsx`，保持全库依赖 `package_edges=123` 与零新增循环。
- `datasets/synthetic_sweep.py`（878 行）与 `kinetics/transient_cr.py`（841 行）：职责清晰、预算门禁与数组只读不变量完备，无需无依据重构。

---

## 9. V07-A 并行真实实验主线（Andor + PMT + SR430，`BLOCKED`）

本机无同配置实采标定与独立放电观测数据，**保持 `BLOCKED` 状态**。已交付可执行方案契约与分析程序 [v07a_sr430_protocol.py](../src/arspectwin/experiment/v07a_sr430_protocol.py)（含 `V07AExperimentProtocolManifest`、`default_blocked_andor_sr430_manifest`、`evaluate_v07a_readiness`、死时间线性计数域分析 `analyze_linear_count_rate_domain` 与光脉冲触发延迟/抖动分析 `analyze_temporal_pulse_response`），并与 EXP-AR 及 V07-D02（`infer/validation_gate.py`）对齐，明确实测接入所需八项可执行清单：

1. **波长标定**：同光栅/狭缝下的低气压 Ar/Hg 标灯细扫描，记录介质（空气/真空）、多项式残差与逐点标准不确定度 $\sigma _ \lambda$ 。
2. **仪器线型（ILSF）**：孤立窄标灯线实测 Voigt FWHM 与 Lorentz 分数随波长变化，覆盖待测波段两端。
3. **暗计数**：关闭光路、同 PMT 高压与甄别电平、同门控宽度与扫频次数下的匹配暗测（覆盖目标波段全长，修补历史 700 nm 截断缺口）。
4. **光谱相对响应**：可溯源辐射标准灯在同光路集光几何下的相对效率曲线及相对不确定度。
5. **线性计数域**：中性密度滤光片衰减梯度实测 PMT + SR430 死时间/非线性拐点，锁定 `calibration_max_linear_rate_counts_s`。
6. **触发延迟**：示波器与光电二极管同步标定 HiPIMS 触发脉冲至 SR430 `time_zero_s` 的固定延迟 `trigger_delay_s`。
7. **时间响应与抖动**：纳秒 LED/激光脉冲实测 SR430 门控边沿响应与逐触发抖动标准差 `trigger_jitter_std_s`。
8. **独立留出观测**：按物理工况分组预留 `DatasetRole.VALIDATION` / `DatasetRole.BLIND_TEST` 放电实测，冻结评价协议并经人工签署 `ExperimentalApprovalRecord` 后方可解锁 E5。

---

## 10. V0.8 物理约束机器学习基准准备（不开展无约束训练）

本轮不训练黑箱大规模反演模型，已交付可执行八项准入基准契约与评估器 [v08_ml_benchmark.py](../src/arspectwin/datasets/v08_ml_benchmark.py)（`V08TrainingProvenance`、`V08SlicePredictionRecord`、`evaluate_v08_ml_benchmark`），确立进入 V0.8 必须超越的八项准入基准：

1. **传统反演参考基线**：以 V0.6/V0.7 `solve_inference_problem`（WLS/MAP/Poisson MLE）为同条件对照基准。
2. **物理条件严格分组留出**：强制通过 `datasets/leakage_audit.py` 零泄漏审计（组 ID、出射谱摘要、参数近重复、数组内容零重叠）。
3. **域外（OOD）泛化测试**：在训练网格外的 $(T _ {\mathrm{e}}, n _ {\mathrm{e}}, T _ {\mathrm{rot}})$ 边界外推区评估误差放大，禁止仅凭训练集插值精度宣称可用。
4. **仪器变化鲁棒性**：跨 ILSF FWHM、响应倾斜、曝光与 SR430/阵列切换测试。
5. **模型失配基准**：直接复用 V07-D07 八轴失配测试集评估物理偏移下的失效表现。
6. **校准不确定度**：要求输出预测区间实测覆盖率与 Fisher/Monte Carlo 参照一致。
7. **拒绝诊断能力**：在域外、低信噪比或高失配样本上必须能主动拒诊（复用 `assess_diagnostic_reliability`）。
8. **训练数据可溯源**：全部样本绑定 `dataset_id`、源表 SHA-256、物理假设与缺失物理清单，严格标注合成 E3 来源。

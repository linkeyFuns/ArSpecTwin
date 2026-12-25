# R1.1 架构收口报告：可迁移数据、统一单位与全矩阵求解检查

日期：2026-12-25｜分支：`codex/akd93-104-closure`｜状态：`PASS_RESEARCH_CANDIDATE`（research_only=true，production_admission=false）｜证据：[R11_ARCHITECTURE_CLOSURE_SUMMARY.json](./R11_ARCHITECTURE_CLOSURE_SUMMARY.json)

## 1. 数据清单、恢复机制与独立目录复现

- 模型注册表 `configs/models/cr_model_registry_v1.0.0.json` 已移除全部 `dataset_path` 隐式指向，改由 `asset_id` 绑定新增的可迁移清单 `configs/models/cr_data_manifest_v1.0.0.json`（schema `cr-model-data-manifest/1`）。清单登记 53 态历史参考、164 态历史对照、306 态当前候选、300 态 C_n10 与 303 态 A_n15 敏感性变体，逐项记录数据集/来源证明哈希、层级与大小、重建命令与本地复制恢复方式；306 态候选及其派生变体记录 FAC 版本、输入哈希与 RR 来源，164 态记录历史 FAC/公开来源记录列表，53 态记录其公开/跨电荷研究来源且明确标注 `not_applicable` 于新 FAC 计算。
- 解析规则：若显式给出 `--asset-root` 或 `ARSPECTWIN_CR_ASSET_ROOT`，只从该根的 `canonical_relpath` 读取，不回退到仓库 `outputs/`；否则按清单声明的本地开发源读取。缺失数据集或不匹配哈希给出含 `model_id/asset_id/路径` 的明确错误。
- 独立复现实验：`scripts/run_r11_architecture_closure.py` 将 5 个模型资产恢复到系统临时隔离目录（系统临时目录下的隔离资产根（`<SYSTEM_TEMP>/arspectwin-r11-575335cb09d4-fc4vhtf6`）），经 `scripts/crv1_run.py` 以隔离工作目录为 cwd、`ARSPECTWIN_CR_ASSET_ROOT` 指向该目录、参考工况 $T_e=2$ eV、$n_e=10^{17}\,\mathrm{m}^{-3}$、总氩密度 $10^{18}\,\mathrm{m}^{-3}$ 运行；5 个模型的分数、可见 300–900 nm 辐亮度、标记级联存活率与本地基线最大相对差均为 `0.0`，且解析模式全部为 `explicit_asset_root`。
- 三类可复现性明确区分：
  - **代码可复现**：脚本、核心模块、清单与配置均纳入 Git。
  - **数据可恢复**：数据为本地受限/研究派生资产，按清单哈希与重建命令显式本地复制恢复；不自动下载，不宣称可远程获取。
  - **结果可重现**：已在隔离目录通过统一 CLI 对 5 个模型参考工况复现（差值 0.0）。

## 2. 统一速率单位与适用域

- 新增 L1 `src/arspectwin/kinetics/rate_evaluation.py`，作为唯一运行时规范化求值入口：`cm3/s`、`cm6/s` 经 `values_si()` 单次转换为 `m3/s`、`m6/s`；`frecomb` 机制/三体表决定密度幂次（0/1/2），从根上避免重复乘电子密度；有效系数表仍被拒绝混入逐态求解器。
- 温度插值严格限定在速率表网格与 `KineticApplicability` 温度域交集内；默认超域抛错，只有显式 `allow_extrapolation=True` 才允许线性外推，且结果带有 `extrapolation_used` 标记。数据接入层的固定温度点（FAC CI/CE）到求解器温度网格采用 `interpolate_rate_curve_loglog`，超域同样抛错。
- SI/CGS 等价测试（306 态全量克隆为 cm 单位）：速率矩阵相对差 `2.02e-18`，布居 L2 相对差 `3.06e-10`，电荷分数绝对差 `2.47e-10`，通道流量最大相对差 `8.94e-10`，可见谱线积分相对差 `2.97e-10`；已在阈值（矩阵 1e-12、布居/流量 1e-8）内一致。超出 1–4.5 eV 温度域时显式报错，不静默外推。

## 3. 原始完整速率矩阵、守恒与标记粒子

- `atomic_dataset_solver.py` 不再对丢弃行残差手动归零；固定 ne 与准中性兜底均重新用原始完整速率矩阵计算 `M n` 残差，报告 `full_matrix_max_abs_residual_m-3_s-1`、`full_matrix_normalized_residual`、丢弃行残差、秩、条件数及 `solution_acceptance`（全矩阵残差、非负、粒子数守恒、准中性）。直接约束行兜底会在全矩阵归一化残差 > 1e-8 时拒绝该行并继续尝试。
- 306 态 12 工况全部通过：全矩阵归一化残差 `<=1e-8`、逐态非负、总粒子数相对误差 `<=1e-10`；3 个准中性工况电荷相对误差 `<=1e-6`。准中性 `Te=1` 仍走约束行兜底，但完整矩阵归一化残差为 `6.05e-26`、丢弃行残差绝对值 222（相对于矩阵×布居尺度可忽略），不再掩盖。
- 标记 RR 级联响应显式输出存活概率、电离损失概率、其他损耗概率、吸收概率（`1 - survival`）、总汇概率与平衡残差，并补充 `status`/`linear_solve_method`；标记通量平衡残差为 0。
- 缺失谱线/未定义比值不再用零替代：`key_line_radiances_checked` 返回缺失键线与原因；`compute_cr_metrics` 和 `compare_cr_metrics` 将缺失关键线、零分母比值、缺失主线与零基准显式列入 `metric_status.undefined_metrics`/`undefined_relative_changes`，对应判据直接失败。

## 4. 306 态基线冻结对照

- 数据集 SHA-256 保持 `9666e6d2de63515e00a23f889b7272249f52afe8916d794775ea1bf2885e72dd` 未变；12 工况严格适用域保持 **6/12**，受限 6 工况与历史一致。
- 参考工况 $T_e=2$ eV、$n_e=10^{17}\,\mathrm{m}^{-3}$ 分数与“CR v1.1 参考指标 + 已披露 v1.1→v1.2 基线变化”的差为 `0.0`；12 工况标记 RR 级联存活概率与冻结 CRV12 摘要差 `<=1e-10`。
- 阶段边界：R1.1 不改 306 态物理数据；CR v1.3 高激发态定向计算作为独立候选阶段进行，是否注册候选取决于原判据下的实际对比结果。

## 5. 仍未闭合

- 所有模型数据集为本地受限/研究派生资产；换机恢复必须显式复制清单列出的文件并校验哈希，不存在自动下载。
- FAC 派生速率均为理论计算研究候选，不构成实验验证。
- 低能 Ar+ 精细结构 DR、AKD99 11/12 歧义、缺失 A 与高密度剩余物理阻塞仍在后续阶段/并行缺口清单跟踪。

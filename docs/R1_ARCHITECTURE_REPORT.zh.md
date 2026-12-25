# R1 全仓库架构收敛与科研基准整理报告

日期：2026-12-25｜分支：`codex/akd93-104-closure`｜基线：`main@207dbd0`（提交栈计数以盘点 JSON 的生成时点为准）｜状态：`PASS_RESEARCH_CANDIDATE`（research_only=true，production_admission=false，独立只读复审已执行，见任务记录）

## 1. 范围与原则

本轮不增加物理模型功能，不替换生产默认、不降低严格科研门禁、不改冻结 `SpectrumV2` 契约（blob `7a450905fba892d1a7f920458a69256384c46160`）、不上传受限原始/派生数据、不删除历史记录。目标是让当前研究 CR 模型只有一条权威执行路径，修复 R1-02 的 306 态高态分类遗漏，并统一模型/证据/适用域身份。

## 2. R1-01 全仓库盘点

完整机器可读盘点见 [R1_ARCHITECTURE_INVENTORY.json](./R1_ARCHITECTURE_INVENTORY.json)，由 `python -m scripts.audit_r1_inventory` 生成。

- 纳入 R1 新文件后的工作树口径（文件数与行数明细以 `docs/R1_ARCHITECTURE_INVENTORY.json` 生成时点为准）：共 3603 个文件；`src` 531、`scripts` 185（153 个 Python 脚本）、`tests` 516、`docs` 1724、`configs` 277、`backend` 25、`frontend` 53、`workflows` 223、`tasks` 10、`data`（跟踪清单/夹具）40。
- `main` 基线：3445 个跟踪文件、86 个脚本、497 个核心 Python 文件。
- 脚本分类：权威活跃科研入口 3 个（`scripts/crv1_run.py`、`scripts/run_crv12_convergence.py`、`scripts/run_crv12_release.py`）；共享能力 2 个（`scripts/akd_common.py`、`scripts/check_architecture_compliance.py`）；可复现历史实验 90 个；支持/历史 58 个。
- 101 个脚本存在脚本间依赖，共 301 条依赖边；跨脚本私有符号导入 64 个脚本（60 个可复现历史实验、4 个支持/历史，均为非活跃历史脚本，保留原状用于复现，不代表活跃路径依赖）；活跃入口及 5 个核心模块对历史脚本、历史私有函数依赖为 0。
- 本地产物引用：39 个脚本直接提及 `outputs/` 或本机路径；`outputs/` 本地存在 327 个运行目录，均不跟踪、不上传。受限数据与备份继续仅本地管理。
- PR 堆叠链实测（`gh pr list --state open`）：PR #60（base `main`）→ #61（base #60）→ #62（base #61）→ #63（base #62），当前均为 `OPEN / MERGEABLE`。本轮不自动合并、不强推或重写远端历史，合并顺序由负责人确认。

## 3. R1-02 306 态高态分类纠错与统一求解

- 根因：历史 306 态收敛脚本仅把 `ArI:AKD82_F*` 等显式高态计入高态，遗漏 144 个显式 `ArI:CRV11_*` f_g 态，导致高态通量、标记 RR 级联响应、再电离损失与高态布居分数被低估；旧的 6/12 仅作历史结果保留。
- 修复：新增 L0 `arspectwin.atomic.state_roles` 显式角色（低态/显式高态/高态超能级），互斥覆盖全部 Ar I 能级；当前 306 态为低态 15、显式高态 230（含 144 个显式 `ArI:CRV11_*`）、s/p/d 超能级 11。`arspectwin.simulate.cr_metrics` 完全按角色统计真实 RR/DR/TBR/碰撞/辐射通量与标记级联线性响应，不再按 ID 前缀判断科学语义；合成小网络测试证明重命名高态标签（`ArI:CRV11_*` ↔ 任意标签）不改变通量/存活概率/布居指标。
- 统一求解：`arspectwin.kinetics.atomic_dataset_solver.solve_cr_condition` 为唯一核心入口，支持固定 ne 与准中性；准中性使用扩展对数扫描 + `brentq`，低 ne 秩亏时使用约束行替换直接求解兜底并记录归一化残差、正性与电荷平衡。CLI `scripts/crv1_run.py` 与 12 工况验收共用同一求解/指标实现。
- 重新计算 306 态 12 工况（阈值不变）：严格适用域仍为 **6/12**（`fixed_Te1_ne1e16`、`fixed_Te1_ne1e18`、`fixed_Te1.5_ne1e16`、`fixed_Te2_ne1e16`、`fixed_Te2_ne1e17`、`quasineutral_Te1`），6 个受限工况及失败判据与历史一致；修正改变高态通量/标记存活/净高态率等指标，但不扩大适用域。修正证据见 [CRV12_CONVERGENCE_SUMMARY.json](./CRV12_CONVERGENCE_SUMMARY.json)。

## 4. R1-03 L0–L6 能力下沉与去重

| 层级 | 模块 | 唯一职责 |
|---|---|---|
| L0 `atomic` | `state_roles.py` | 显式状态角色校验、互斥与全 Ar I 覆盖、角色映射 |
| L1 `kinetics` | `atomic_dataset_solver.py` | 唯一速率矩阵装配、固定 ne/准中性稳态求解与残差/非负/守恒记录 |
| L2 `spectra` | `cr_observables.py` | 精确键线身份注册表、薄线辐亮度、波段积分、物种校验 |
| L6 `simulate` | `cr_model_registry.py` | 权威 CR 模型清单、数据集哈希校验、结构化工况匹配、变体证据隔离 |
| L6 `simulate` | `cr_metrics.py` | 唯一通道通量、标记级联存活、布居/谱线指标与收敛预算比较 |

活跃入口（`scripts/crv1_run.py`、`scripts/run_crv12_convergence.py`、`scripts/run_crv12_release.py`）只负责阶段编排、参数与报告输出，不再导入历史研究脚本私有函数（仅复用 `scripts.akd_common` 的目录/JSON/CSV 共享工具）。L1 不再反向导入 L2，模型注册与验收指标位于 L6。历史 AKD/ADH/CRV 脚本保留在原位与 Git 历史中，不盲删/盲移。

## 5. R1-04 模型/产物注册与适用域

- 注册表：`configs/models/cr_model_registry_v1.0.0.json`（schema `cr-model-registry/1`），显式登记 53 态历史参考、164 态历史对照、306 态当前研究候选、300 态 C_n10 与 303 态 A_n15 敏感性变体；记录科学含义、研究角色、数据集路径/SHA-256、来源摘要、证据摘要、显式状态角色列表。
- 306 态候选数据集 SHA-256 保持 `9666e6d2de63515e00a23f889b7272249f52afe8916d794775ea1bf2885e72dd`；证据指向修正后的 `docs/CRV12_CONVERGENCE_SUMMARY.json`。发布版本哈希更新为 `e384313722a50f5ce2f0159f4f21b229845abfeb4025f32c4d0803c3a8e6d4e3`（替代历史版本 `e33182f1…15d1`；历史版本与旧基线变化在发布摘要中单独保留披露）。
- 结构化工况匹配：模式、Te、ne（固定模式）、总氩密度与模型身份；不依赖格式化工况标签或四舍五入。变体没有自身证据时返回 `VARIANT_OR_MODEL_HAS_NO_DOMAIN_EVIDENCE`，不继承推荐模型适用域。
- 统一 CLI：`python -m scripts.crv1_run --te 2 --ne 1e17 --mode fixed_ne`，默认固定模型 `crv12_306state`，不再依赖 `--manifest` 的存在或隐式切换；域外返回 `OUT_OF_SCANNED_DOMAIN_NOT_CONVERGED`，受限工况输出完整误差字段。
- 历史对照与当前入口分离：164 态/53 态只能通过显式 `--model-id` 运行，仅用于历史对照；默认入口始终固定为当前研究候选。

## 6. R1-05 文档与架构守卫

- 已更新 `README.md`、`docs/ARCHITECTURE.md`、`docs/project_status.zh.md`、`TASKS.md`、`tasks/todo.md`、`tasks/plan.md`、`docs/README.md` 与本报告/盘点；历史 AKD/ADH/CRV 专项保留原记录与 Git 历史，不合并成新的全能脚本。
- 现有 19 项架构守卫增强（不改变守卫数量）：第 13 项增加活跃科研入口反向依赖、核心科研模块导入历史脚本、活跃入口导入历史私有符号检查；第 14 项增加模型注册表引用完整性、状态角色互斥/覆盖、数据集身份、修正后证据绑定与 12/6 适用域一致性检查。
- 新增合成物理/架构基准 `tests/test_r1_architecture.py`：角色标签不变性、角色缺失/重复/未知拒绝、结构化匹配、变体不继承、注册表/摘要哈希身份、CLI 固定默认、固定/准中性不变量与修正前后指标对照。历史摘要检查与真实数据本地重放分离（本地数据缺失时显式跳过）。

## 7. R1-06 验证与固定契约

- 重构前后数值等价：164 态参考工况的分数与标记级联存活概率在 `test_crv1_closure.py` 中以 `rel=1e-10` 复现历史参考指标；306 态固定 ne 求解与发布摘要一致性由 R1 测试覆盖。R1-02 纠错仅改变高态分类相关通量/存活/净高态率指标，不改变电荷分数、可见/全波段谱线与总布居；变化在 `docs/CRV12_MODEL_SUMMARY.json` 的 `historical_baseline_shift_before_r1_correction` 与修正后 `baseline_shift_from_CRv11` 中分开记录。
- 固定契约：`contract_v2.py` blob 未变，生产默认与严格门禁未改，研究候选仍 `research_only=true / production_admission=false`，未宣称实验验证，未自动标记 reviewed，未发布受限数据。
- 全量 CI 等价过滤测试在 902f773 上实际执行：3888 passed / 38 skipped / 420 deselected / 6 warnings（1351.65 s）；本地数据与主机能力受限用例按既有 marker/显式 skip 隔离，无失败。首次独立只读复审在 3c0e5d9 上为 `PASS_WITH_ISSUES`，4 项 Required 已修复于 902f773；最终固定提交复审记录见 `tasks/todo.md`，PR #60→#61→#62→#63 的合并顺序由负责人确认，不自动合并。

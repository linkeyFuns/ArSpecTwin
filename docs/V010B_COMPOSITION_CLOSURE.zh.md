# V0.10-B 受控总氩/电荷账本约束（层次 C）与独立布居显式化

基线：`feat/v010a-science-boundary @ a1e8332`（V0.10-A 交付分支，PR #33 尚未合并）→ 本任务分支 `feat/v010b-composition-closure`。
依据：[V0.10 科学模型扩展方案](V010_MODEL_EXTENSION_PLAN.zh.md) §7 推荐（层次 A 完善 + B 显式化 + 受控层次 C；D 保持 `BLOCKED`），负责人“开始 V0.10-B”指令。

**结论**：在既有 Ar I + Ar II 独立玻尔兹曼宽波段路径上新增**可选、受控的代数总氩/电荷账本一致性约束**，把层 C 从设计变为可执行能力；同时显式化层 B 的独立布居身份，保持层 A 既有行为与序列化完全兼容。未新增任何物理公式、截面、速率或科学验证等级；层 D 继续 `BLOCKED`。

## 1. 范围

| 层次 | 本轮内容 |
|---|---|
| C（核心） | `BoltzmannNeutralGasPopulationSpec` 新增 `charge_balance_mode`（默认 `independent`）与可选 `total_argon_density_m3`；新增代数账本评估与残差报告；预检与执行对不一致给出明确拒绝与残差；响应透出 `composition_inventory` |
| B（显式化） | `composition_inventory` 明确记录 `population_model="independent_species_boltzmann"`、Ar II 丰度参数化（`density_ratio` / `single_ionization_fraction` / `none`）与 `ar_ii_excitation_temperature_eV`；能力注册表说明同步 |
| A（保持） | 既有给定布居正演、数值路径、默认配置序列化/摘要与旧归档兼容；新增缺省字段不落盘 |
| D（不实施） | 含电离/复合的耦合 CR 继续 `BLOCKED`，未新增速率/数据 |

## 2. 模型定义（层次 C：代数账本，非电离动力学）

对象：仅含 Ar、Ar⁺ 与电子的均匀体系（显式粒子清单）。给定中性氩密度 `n_Ar = neutral_argon_density_m3` 与显式丰度参数：

- 密度比 `r = ar_ii_to_ar_i_density_ratio = n_Ar+ / n_Ar`，或
- 单电离分数 `x = single_ionization_fraction = n_Ar+ / (n_Ar + n_Ar+)`，`r = x / (1 − x)`（复用既有 `ion_density_ratio_from_ionization_fraction`）。

定义：

- `n_Ar+ = r · n_Ar`
- `n_total = n_Ar + n_Ar+`
- 电荷账本要求值：`n_e,required = n_Ar+`
- 若声明 `total_argon_density_m3`：`argon_nuclei_residual_m3 = n_total − declared_total`
- 若给出电子密度：`charge_number_residual_m3 = n_Ar+ − n_e,input`（沿用 `ArIIInventory` 符号约定）
- 容差：相对 `1e-9`：`abs(a − b) ≤ 1e-9 · max(|a|, |b|)`

两种模式（`charge_balance_mode`）：

1. `independent`（默认）：保持 V0.10-A 及更早的独立输入行为与校验规则（不强制准中性）；若输入电子密度（且被连续谱/Stark 消费），仅如实报告电荷残差；若声明 `total_argon_density_m3`，仍在两种模式下校验并在不一致时拒绝。
2. `require_quasineutral_argon_only`：受控强制约束，要求：
   - 物种组成严格为 Ar I + Ar II（`species=('Ar I','Ar II')`）；
   - 显式提供 `radiation_structure.electron_density_m3`；
   - `n_e,input` 与 `n_Ar+` 在容差内一致；`total_argon_density_m3`（若声明）与 `n_Ar + n_Ar+` 在容差内一致。
   任何不满足在预检返回 `compatible=false` 及含残差的理由，执行返回 422 同理由；结构性缺失（缺电子密度、非 Ar I+Ar II 组成）在参数校验阶段即拒绝。

### 边界声明（必须随结果解释）

- 准中性**不是**完整的电离动力学方程：本账本不求解 `dn_Ar+/dt`，不推断电离/复合速率。
- 独立布居参数化（`r` 或 `x`、独立 `T_exc,II`）仍是受控输入假设，不因该约束自动变成自洽模型。
- 不假设 LTE 或 Saha 平衡。
- 电荷收支闭合**不等于**能量收支闭合。
- 不得将 Ar II 相对谱线强度直接解释为电离率。
- 仅覆盖 Ar I/Ar II/电子；不含 Ar²⁺、壁损失或输运。

## 3. 字段与拒绝规则

| 字段（`BoltzmannNeutralGasPopulationSpec`） | 类型/默认 | 语义 |
|---|---|---|
| `charge_balance_mode` | `Literal["independent", "require_quasineutral_argon_only"] = "independent"`，缺省不序列化 | 选择独立模式或准中性账本强制模式 |
| `total_argon_density_m3` | `float > 0, ≤ 1e28`，可选，缺省不序列化 | 声明的总氩密度；提供时两种模式均校验 `n_Ar + n_Ar+`，不一致即拒绝 |

- **结构校验（422）**：`require_quasineutral_argon_only` 且组成非 Ar I+Ar II → `charge_balance_mode='require_quasineutral_argon_only' requires species=('Ar I', 'Ar II')`；缺显式 `electron_density_m3` → `... requires explicit radiation_structure.electron_density_m3`；`total_argon_density_m3 ≤ 0` 拒绝。
- **预检/执行残差拒绝**：
  - 总氩不符（两种模式均拒绝）：`总氩账本不一致：n_Ar + n_Ar+ = <total> m^-3 与声明 total_argon_density_m3 = <declared> m^-3 残差 <residual> m^-3`；
  - 准中性不符：`准中性账本不一致：Ar+ 密度 n_Ar+ = <n_ion> m^-3 与输入 n_e = <input> m^-3 残差 <residual> m^-3`；
  - 强制模式缺 Ar II 组成/电子密度：明确原因。
- **参数消费**：`ar_boltzmann_broadband` 消费矩阵新增 `population_model.charge_balance_mode`、`population_model.total_argon_density_m3` 两项；`charge_balance_mode` 强制模式未启用连续谱/斯塔克展宽时允许显式 `electron_density_m3`（用于账本），但仍拒绝未消费的 `electron_temperature_eV`。
- **响应**：`VirtualSynthesizeResponse` 与 `VirtualObserveResponse` 新增可选 `composition_inventory`（`ArgonChargeInventorySummary`），字段包括：
  `population_model`（固定 `independent_species_boltzmann`）、`ar_ii_abundance_parameterization`、`ar_ii_excitation_temperature_eV`、`charge_balance_mode`、`quasineutral_enforced`、`argon_density_m3`、`ion_density_m3`、`total_argon_density_m3`、`declared_total_argon_density_m3`、`required_electron_density_m3`、`input_electron_density_m3`、`argon_nuclei_residual_m3`、`charge_number_residual_m3`、`nuclei_consistent`、`quasineutral_consistent`、`consistent`、`assumption_note`（明确不是电离动力学、不是 LTE/Saha、不闭合能量）。
  `boltzmann_upper_column` 与其它算子的 `composition_inventory` 为 `null`（上态柱密度无法定义总氩/电荷账本）。

## 4. 架构登记与复用

| 既有要素 | 本轮登记 |
|---|---|
| `ScientificModelSpec` | `BoltzmannNeutralGasPopulationSpec` 扩展上述可选字段；`exclude_if` 保证缺省不进入序列化/摘要，旧配置与归档兼容 |
| `ScientificTaskDispatcher` / 注册表 | 仍在既有 `ar_boltzmann_broadband` 算子内执行，无新入口或平行工作区；REST/CLI/批次同源不变 |
| `OperatorParameterConsumption` | 新增两项消费登记；电子密度消费规则按闭包模式细化 |
| `CapabilityRegistry` | `evaluate_scientific_compatibility` 汇总账本违规原因；`ar_i_ar_ii_boltzmann_vacuum` 能力说明同步（可选代数账本≠电离动力学） |
| `SpectrumV2` / 仪器 | 不涉及；未改谱与仪器算法 |
| `UnifiedRunManifest` / 归档 | 规范 `ScientificModelSpec` 序列化包含非默认闭包字段；旧归档无字段仍按默认 `independent` 验证 |
| OpenAPI / 前端 | 重新生成 `frontend/src/api/generated/api.generated.ts`；前端不承担科学计算、不新建工作台 |

`src/arspectwin/simulate/composition_closure.py` 为新 L6 编排层纯代数助手（只依赖 `scientific_spec`），未引入新依赖环（依赖边界 485 模块/127 包边通过）。

## 5. 测试与验证

新增 `tests/test_v010b_composition_closure.py`（合成夹具，非真实实验/标定）：

| 覆盖 | 测试 |
|---|---|
| 一致闭包（密度比 / 单电离分数） | 残差为 0、`required_electron_density_m3` 正确、`population_model` 标签 |
| 电子密度不一致 | 残差数值、`准中性账本不一致` 理由、`consistent=false` |
| 声明总氩不一致 | `argon_nuclei_residual_m3`、`总氩账本不一致` 理由 |
| `independent` 模式 | 电子密度不一致允许并如实报告残差；未给电子时残差为 `None`；声明总氩不一致在两种模式均拒绝 |
| 强制模式缺电子/缺 Ar II | 明确拒绝理由 |
| 单电离分数 spec 路径 | `single_ionization_fraction` 构造 spec → 预检与 `inventory_for_population`（参数化标签与 required_e） |
| 零电离边界 | `r=0, n_e=0` 通过；`r=0, n_e>0` 拒绝 |
| 无效输入 | 非预期 `charge_balance_mode`、NaN/Inf 密度显式 `ValueError` |
| 归档 | 合成 `result.json` 与响应均含 `composition_inventory`（`local_raw_data`） |
| 容差边界 | 相对 1e-10 通过、1e-6 拒绝 |
| 缺省序列化兼容 | 默认字段不落盘；旧 `ScientificModelSpec` 预检仍通过 |
| Schema 校验 | 缺电子密度/纯 Ar I 强制模式/非正总氩被 `ValidationError` 拒绝 |
| 预检 | 一致兼容、不一致与总氩不符 `compatible=false` 含残差；未消费 `electron_temperature_eV` 仍拒绝 |
| 响应与 OpenAPI | `ArgonChargeInventorySummary`/`composition_inventory` 进入 schema；summary helper 正常与异常 |
| API | `/spec/check-compatibility`（200/422）、`/spec/synthesize`（不一致 422）；`local_raw_data` 标记的合成/观测透出 `composition_inventory`（本机无 `data/raw/` 时按 marker 跳过） |

本轮实测：`tests/test_v010b_composition_closure.py` 14 passed / 1 skipped（local raw data）；相关回归 11 文件 93 passed / 16 skipped；带覆盖率回归 216 passed / 52 skipped / 1 warning；19 项架构守卫 `failed: 0`；Ruff、mypy（485 文件）、依赖边界、OpenAPI 一致性、前端 lint 0/0、build、test 18、Chromium E2E 5、`verify_textbook.py` 与改动/新增 Markdown 校验均通过。**未运行**：五组历史正演回放及依赖 `data/raw/`、`reports/` 的 marker 用例（本机目录为空）。

## 6. 不包含与限制

- 层次 D（含电离/复合的耦合 CR）仍 `BLOCKED`；未导入新截面/速率；`m2_eedf` 仍 `unreviewed`，`EXP-AR-v1.0.0` 仍 `PAUSED / BLOCKED`。
- 无能量收支模型；无 Ar²⁺/多电荷态；无壁损失/输运。
- 总氩声明上界 `1e28` 覆盖 `density_ratio` 路径（r≤10，n_Ar≤1e26 → ≤1.1e27）；`single_ionization_fraction` 在 x→1 的极端值下理论总氩可超过该上界（既有字段域，本轮仅记录限制，未加比值上限）。
- 账本仅代数一致性；不构成电荷动力学或自洽布居证明。
- UI 未新增展示（可后续在结果面板展示 summary；不承担科学计算）。

- S6 与 S7 的收尾处置（S6 维持仅记录限制；S7 有数据环境复核清单）见 [V0.10-C 层次 C 收尾与补强](V010C_LAYER_C_CLOSURE.zh.md) §5。

## 7. 回滚

按本任务分支提交独立回滚；新字段缺省不序列化，回滚后既有配置与归档摘要不受影响；不改写任何冻结产物。

## 8. 独立复审记录

1. **第 1 轮（固定提交 `d5532ea`，全新只读会话，QoderCN Desktop、宿主未暴露模型 ID）**：结论 **Critical 0 / Required 4 / Suggestion 5**。Required：R1 强制模式缺 Ar II 组成时 `consistent` 与违规列表矛盾；R2 `independent` 下声明总氩密度的语义在文档/消费说明/测试间不一致；R3 归档 `result.json` 遗漏 `composition_inventory`；R4 新测试文件整体 CRLF。Suggestion：文档零宽字符（LTE 笔误）、总氩上界小于可达合计、边界测试偏薄（单电离分数 spec 路径、independent 总氩、一致性断言、归档断言）、物理量字典未登记 `total_argon_density_m3`、助手函数缺运行时枚举/有限性校验。
   处置：补修提交（代码/测试）`61b3445`：`consistent = not violations`；明确“声明总氩密度在两种模式均校验并拒绝，电荷账本仅在强制模式执行”并在实现、消费矩阵、文档与测试统一；synthesize/observe 归档 result 两处补 `composition_inventory`；新测试转 LF 并新增 2 项测试（单电离分数 spec 路径预检/清单、无效模式与非有限输入拒绝），补充 `consistent is False` 与 independent+总氩断言、归档 `result.json` 断言；`total_argon_density_m3` 上界提至 `1e28` 并登记 `PHYSICAL_QUANTITY_DICTIONARY`；清除零宽字符。
2. **第 2 轮（固定提交 `61b3445` + 文档同步 `968591a`，另一全新只读会话）**：结论 **Critical 0 / Required 0 / Suggestion 2（非阻塞）**。独立核实第一轮 Required 4 项与 Suggestion 5 项全部闭环；实测 14 passed / 1 skipped、相关回归 93 passed / 16 skipped、归档/重放定向 4 passed / 5 skipped、Ruff、mypy 485、依赖边界 485·127、OpenAPI 一致、前端 18 tests 与 lint 0/0、教材校验通过；行尾与零宽字符扫描合规；旧消费不变量与归档重放无回归；未改物理公式或冻结契约。残余建议（非阻塞）：S6 `single_ionization_fraction` 在 x→1 极端值下理论总氩可超过 `total_argon_density_m3` 字段上界（`density_ratio` 路径已覆盖；记录为适用域限制，后续可加比值上限）；S7 observe 归档 `result.json` 键由代码补齐，`local_raw_data` 测试在有数据机器复核。合并闸门在 CI 全绿前提下满足（最终提交 `6f2c474` 的 CI run 50473233776：frontend、quality 3.12、quality 3.13 均 pass，full 在 PR 上跳过）；是否合并待负责人授权。

## 9. 合并收口（2026-12-19）

经负责人授权，PR #33（V0.10-A，merge commit `25b0e4e`）合并后将 PR #34 base 改为 `main` 并合并（merge commit `17d8f7c`），随后 PR #35（V0.10-C）并入 `main`（`b0f79a6`）。合并后 `main @ b0f79a6` 的 push CI run 50493206936 全绿（frontend、quality 3.12、quality 3.13 success，full skipped）；未创建标签或发布。§8 中“是否合并待负责人授权”的状态由本节更新为已合并。

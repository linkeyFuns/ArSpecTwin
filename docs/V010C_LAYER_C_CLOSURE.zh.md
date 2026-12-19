# V0.10-C 层次 C 收尾与补强

基线：`feat/v010b-composition-closure @ 5280427`（PR #34 未合并，叠放在 `feat/v010a-science-boundary @ a1e8332` 之上）；本任务分支 `feat/v010c-layer-c-closure`。
依据：[V0.10 科学模型扩展方案](V010_MODEL_EXTENSION_PLAN.zh.md) 与 [V0.10-B 受控总氩/电荷账本约束](V010B_COMPOSITION_CLOSURE.zh.md)；负责人 2026-12-19 范围确认（仅范围 A）。

**结论**：本轮不新增物理公式、截面、速率或数值算法，不改变层次 C 既有字段定义域与默认值。完成四项收尾：归档负责人对层次 C 正式定义与证据等级的确认；在前端源谱结果与虚拟观测结果面板以只读方式展示后端返回的 `composition_inventory`（零科学计算）；S6 维持仅记录适用域限制；给出 S7 有数据环境的可复现复核清单。层 D 保持 `BLOCKED`，`EXP-AR-v1.0.0` 与 `m2_eedf` 状态不变；PR #33/#34 未合并、未打标签。

## 1. 范围与负责人确认

- 负责人确认 V0.10-C 仅执行 **A. 层次 C 收尾与补强**；不选 B（层次 D 前置/OPEN-ADAS ADF04）、C（Ar II 数据可用性推进）、D（Ar I 速率审查提升）。
- S6 处理：**维持仅记录限制**，不增加单电离分数/比值上限，不改变 `total_argon_density_m3` 或 `single_ionization_fraction` 字段定义域。
- 分支起点：基于 `feat/v010b-composition-closure @ 5280427` 堆叠新建 `feat/v010c-layer-c-closure`；PR #33/#34 暂不合并，本轮 PR base 暂为 `feat/v010b-composition-closure`。
- 本机 `data/raw/` 仅占位 `.gitkeep`、`reports/` 为空：raw/report 标记用例与五组历史正演回放仍不可运行；S7 以复核清单交付。

## 2. 层次 C 正式定义（负责人确认版，2026-12-19）

负责人经范围确认批准归档以下定义（与 V0.10-B 已实现行为一致，无代码变更）：

- **对象**：均匀、单光程体系，显式粒子清单仅含 Ar I、Ar II 与电子；激发态布居继承 Ar I/Ar II 独立玻尔兹曼宽波段路径。
- **组成参数**：`n_Ar = neutral_argon_density_m3`；Ar II 丰度参数化三选一：`ar_ii_to_ar_i_density_ratio`（ `r = n_Ar+ / n_Ar` ）、`single_ionization_fraction`（ `x = n_Ar+ / (n_Ar + n_Ar+)`，且 `r = x / (1 − x)` ），或未给出 Ar II 丰度（ `none`，不定义 Ar II）。
- **代数关系**： `n_Ar+ = r · n_Ar`； `n_total = n_Ar + n_Ar+`； `n_e,required = n_Ar+`；声明 `total_argon_density_m3` 时 `argon_nuclei_residual_m3 = n_total − declared_total`；给出电子密度时 `charge_number_residual_m3 = n_Ar+ − n_e,input`。
- **容差**：相对 `1e-9`，即 `abs(a − b) ≤ 1e-9 · max(|a|, |b|)`。
- **模式**：
  1. `independent`（默认，缺省不序列化）：保持独立输入行为，不强制准中性；若给出电子密度仅如实报告电荷残差；若声明 `total_argon_density_m3`，两种模式均校验并在不一致时拒绝。
  2. `require_quasineutral_argon_only`：要求物种组成严格为 `('Ar I', 'Ar II')` 且显式提供 `radiation_structure.electron_density_m3`；电荷与总氩账本均须在容差内一致，否则预检返回 `compatible=false` 含残差理由、执行返回 422 同理由；结构性缺失在参数校验阶段拒绝。
- **输出**：`composition_inventory`（ `ArgonChargeInventorySummary`，`population_model="independent_species_boltzmann"`、丰度参数化、 `T_exc,II`、模式、密度、残差、一致性标志与 `assumption_note`）透出 synthesize/observe 响应与归档 `result.json`；`boltzmann_upper_column` 等其它算子为 `null`。
- **边界声明**：该账本不是电离动力学，不求解 `dn_Ar+/dt`，不推断电离/复合速率；不假设 LTE 或 Saha 平衡；电荷收支闭合不等于能量收支闭合；不得由 Ar II/Ar I 相对谱线强度推断电离率；不含 Ar²⁺、壁损失或输运。

## 3. 证据身份与科学边界

- 结果身份维持 `simulation_assumption_only=True`、`experimental_validation=False`。
- 证据仅覆盖 E0（设计）、E1（实现）与 E3（合成夹具闭环：V0.10-B 单元/API 测试与本轮只读 UI 夹具）；无 E2 解析、独立数值基准或定向科学验证对照，无 E4–E6 设备标定、独立实验或跨条件复现。本轮不提升科学验证等级。
- 不改变 `contract_v2.py`（blob `7a450905fba892d1a7f920458a69256384c46160`）、既有已验证物理公式、默认假设、数值算法、常数与容差。

## 4. 前端只读展示

| 文件 | 作用 |
|---|---|
| `frontend/src/utils/compositionInventory.ts` | 纯标签/格式化助手：丰度参数化与闭包模式中文标签、一致性徽标、字段行映射；仅复用 `formatSci` 格式化，无物理换算或派生计算 |
| `frontend/src/components/shared/CompositionInventorySummary.tsx` | 只读面板：标题、一致性/模式徽标、字段网格与 `assumption_note`；`inventory` 为 `null`/缺省时不渲染 |
| `frontend/src/workspaces/simulation/SourceResultView.tsx` | 源谱结果面板接入（位于宽波段摘要之后） |
| `frontend/src/workspaces/virtual-experiments/VirtualExperimentsWorkspace.tsx` | 虚拟观测结果面板接入（位于瞬态热图与适用域提示之前） |

前端仅展示后端响应字段，不重算密度、残差或一致性，不新建工作台；后端响应与 OpenAPI 生成类型未改动。

## 5. S6 与 S7

- **S6（维持仅记录限制）**： `single_ionization_fraction` 在 `x → 1` 极端值下理论总氩可超过 `total_argon_density_m3` 字段上界 `1e28 m^-3`（ `density_ratio` 路径已覆盖）。本轮不加分数/比值上限、不改字段定义域，保留为适用域限制；仅在文档与本说明中重复声明。
- **S7（有数据环境复核清单）**：本机无法执行 raw marker 用例。在具备 `data/raw/`（Ar I/Ar II 源数据）与可写 `reports/` 的机器上运行：

```bash
.venv/Scripts/python.exe -m pytest -q tests/test_v010b_composition_closure.py
.venv/Scripts/python.exe -m pytest -q tests/test_v010b_composition_closure.py -m local_raw_data
```

复核项：
1. `test_closure_synthesis_and_observe_expose_inventory` 通过（不再 skipped）；
2. synthesize 响应、observe 响应与 synthesize 归档 `result.json` 均含 `composition_inventory`，`consistent=true`、`quasineutral_enforced=true`、`required_electron_density_m3≈1e18`、`argon_nuclei_residual_m3=0`、`charge_number_residual_m3≈0`；
3. observe 归档 `result.json` 含 `composition_inventory`：现有自动测试仅断言 synthesize 归档与 observe 响应，未断言 observe 归档，故需在数据机人工检查该运行归档文件（V0.10-B 已由代码补齐该键）；
4. 运行后不提交 `reports/`、`data/raw/` 产物，仓库工作树保持干净。

## 6. 测试与质量门禁

| 检查 | 命令 | 结果 |
|---|---|---|
| 前端单测 | `cd frontend && npm test` | 22 passed（新增 `frontend/tests/compositionInventory.test.ts` 4 项） |
| 前端 lint / build | `cd frontend && npm run lint && npm run build` | lint 0 warning / 0 error；build 通过 |
| Chromium E2E | `cd frontend && npm run test:e2e` | 6 passed（新增 1 项：N2 无 `composition_inventory` 时不显示；拦截响应注入合成 UI 夹具后源谱面板与观测面板只读展示） |
| Ruff | `.venv/Scripts/python.exe -m ruff check .` | All checks passed |
| mypy | `.venv/Scripts/python.exe -m mypy src backend` | 485 source files，无问题 |
| OpenAPI 类型一致 | `.venv/Scripts/python.exe -m scripts.generate_openapi_types --check` | match（本轮无 Schema 变化） |
| `arspectwin.verify` | `.venv/Scripts/python.exe -m arspectwin.verify` | Full-stack verification passed |
| 带覆盖率回归 | `pytest tests/test_v010a_ilsf_domain.py tests/test_v010b_composition_closure.py tests/test_v08_r*.py tests/test_v09*.py tests/test_v091_*.py tests/test_v092_*.py tests/test_v093_*.py tests/test_backend_*.py tests/test_engineering_configuration.py tests/test_eedf_network.py tests/test_v07_transient_cr_and_sr430.py --cov=arspectwin --cov=backend --cov-report=json:v010c-coverage.json -q` | 216 passed, 52 skipped, 1 warning |
| 19 项架构守卫 | `.venv/Scripts/python.exe -m scripts.check_architecture_compliance --coverage-json v010c-coverage.json` | `V0.9.3 architecture checks: 19; failed: 0`（实测后已还原受版本控制的 `docs/reports/` 文件并删除本地覆盖率 JSON） |
| 冻结契约 | `git hash-object src/arspectwin/spectra/contract_v2.py` | `7a450905fba892d1a7f920458a69256384c46160` |
| 教材与文档校验 | `python docs/textbook/verify_textbook.py` 与改动 Markdown 检查 | 通过 |

E2E 新增用例中的 `composition_inventory` 为**合成 UI 夹具**：仅注入拦截到的响应以验证前端只读渲染契约，不代表真实 Ar 合成或标定结果；真实 Ar 数据路径仍依赖 `data/raw/` 在有数据机器的复核（见 §5 S7）。

**未运行**：raw/report 标记用例（含 `test_closure_synthesis_and_observe_expose_inventory` 与 `tests/test_backend_virtual_lab.py` 的 report 标记用例）、五组历史正演回放（本机 `data/raw/`、`reports/` 为空）；PR 上 `full` 全量矩阵按 CI 配置跳过（未谎称已跑）。

## 7. 架构登记与文档同步

- `tasks/plan.md` 登记 V0.10-C 计划、验收、回滚与六要素交接建议；`TASKS.md` 登记阶段状态。
- 新增本说明并登记 `docs/README.md` 索引。
- 同步 `CHANGELOG.md`（Unreleased）、`docs/project_status.{zh,en}.md`（保留原有 CRLF 行尾）、`docs/V010_MODEL_EXTENSION_PLAN.zh.md` §6/§8（记录层次 C 正式定义与证据等级经负责人确认）、`docs/V010B_COMPOSITION_CLOSURE.zh.md`（链向本说明的 S6/S7 收尾）。
- 无新增后端模块、算子、配置字段或 OpenAPI 类型；依赖边界与 19 项架构守卫不变。

## 8. 不包含与限制

- 不包含 B/C/D 候选范围：不启动 OPEN-ADAS ADF04 许可/映射、不推进 Ar II 候选数据登记、不审查/提升 Ar I 约化 CR 速率。
- 层 D（含电离/复合的耦合 CR）仍 `BLOCKED`；未导入新截面/速率；`m2_eedf` 仍 `unreviewed`，`EXP-AR-v1.0.0` 仍 `PAUSED / BLOCKED`。
- 前端仅展示已返回字段，不提供账本编辑或自动求解；无新能量收支/Ar²⁺/输运模型。
- 本机无 `data/raw/`、`reports/`，S7 仅以清单交付，待有数据环境执行。

## 9. 回滚

按本分支提交独立回滚；改动仅为前端只读展示组件/助手、前端测试/E2E 与文档，不影响后端响应、字段定义域、旧配置/归档摘要与冻结产物。

## 10. 独立复审记录

1. **第 1 轮（固定提交 `b5c9cd6`，全新只读会话，QoderCN Desktop、宿主未暴露实际模型 ID 与推理档）**：结论 **Critical 0 / Required 0 / Suggestion 3（非阻塞）**。独立核实：范围为纯新增前端只读展示/测试与文档（`git diff --name-status 5280427..b5c9cd6` 16 个文件，0 删除，无后端/Schema/物理/字段域改动）；`compositionInventory.ts` 仅标签与 `formatSci` 格式化，无物理换算；17 个后端摘要字段无遗漏错位、`null`/缺省不渲染；E2E 合成夹具标注明确；`verify_textbook.py`、Ruff、mypy 485、OpenAPI 一致、`tests/test_v010b_composition_closure.py` 14 passed / 1 skipped、前端 22 tests / lint 0/0 / build / E2E 6 通过；行尾（`tasks/todo.md` 27 行 CRLF、`project_status` CRLF、其余 LF）与零宽字符合规；`contract_v2.py` 指纹未变。
   残余建议（非阻塞）及处置：S1 S7 复核项 3 因自动测试未断言 observe 归档，改为注明需在数据机人工检查归档文件；S2 文档证据等级措辞改为“无 E2 解析或数值对照”；S3 E2E 用例标题改为明确标注注入合成夹具。三项均已处置。
2. **第 2 轮（固定提交 `e5ced4c`，另一全新只读会话，QoderCN Desktop、宿主未暴露实际模型 ID 与推理档）**：结论 **Critical 0 / Required 0 / Suggestion 1（非阻塞）**。独立核实首轮三项 Suggestion 全部关闭；`b5c9cd6..e5ced4c` 仅 4 个文档/测试标题/任务记录文件（无 `src/`、`backend/`、Schema、物理/字段域改动，0 删除）；行尾（`tasks/todo.md` 27 行 CRLF、其余 LF）与零宽字符合规；只读复跑 `verify_textbook.py`、前端 22 tests / lint 0/0 / build / E2E 6、`contract_v2.py` 指纹未变。残余建议（非阻塞）：E2 措辞可进一步对齐 `docs/standards/README.md`（“解析、独立数值基准或定向科学验证”），已在本收口提交统一。两轮复审后无未闭环 Critical/Required；最终提交 `c73b00c` 的 CI run 50488388638 已全绿（frontend、quality 3.12、quality 3.13 pass，full 在 PR 上跳过），合并闸门满足；是否合并待负责人授权。

## 11. 合并收口（2026-12-19）

经负责人授权，PR #33（`25b0e4e`）→ PR #34（`17d8f7c`）→ PR #35（`b0f79a6`）按序合入 `main`；PR #35 base 在 PR #34 合并后改为 `main` 并合并，合并前为 `MERGEABLE / CLEAN` 且检查全绿。合并后 `main @ b0f79a6` 的 push CI run 50493206936 全绿（frontend、quality 3.12、quality 3.13 success，full skipped）。未创建标签或发布；未运行 `workflow_dispatch` 全量矩阵（`full`）。§10 中“是否合并待负责人授权”的状态由本节更新为已合并。

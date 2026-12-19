# V0.10-A 验收报告：科学计算边界修复与 Ar II 动力学模型开发准备

基线：`main @ 56befab860606e888d70684b40272fc68855e920`（2026-12-19）。
工作分支：`feat/v010a-science-boundary`。
相关文档：[Ar II 数据可用性审查](V010A_ARII_DATA_AUDIT.zh.md) ·
[V0.10 科学模型扩展方案](V010_MODEL_EXTENSION_PLAN.zh.md) ·
[开发计划](../tasks/plan.md)。

## 1. 交付清单与状态

| 交付 | 状态 | 证据 |
|---|---|---|
| P1 波长相关仪器线宽坐标问题修复 | 已完成（四轮独立只读复审通过，见 §11） | 新增 `ilsf_fwhm_domain_nm` 物理波长定义域；后端适配与前端编辑冻结原物理坐标；`tests/test_v010a_ilsf_domain.py`（15 项）与前端行为测试（18 项）通过 |
| P1 新增科学回归测试 | 已完成 | 固定/变化线宽、缩小/扩大窗口、同介质与介质切换拒绝、标定/用户假设参数、保存/恢复/观测/扫描、历史重放与数值一致性对照 |
| P1 Ar II 数据可用性审查 | 已完成 | [V0.10-A Ar II 数据可用性审查](V010A_ARII_DATA_AUDIT.zh.md)，含四态矩阵、缺口与解锁条件 |
| P1 V0.10 物理模型扩展方案 | 已完成 | [V0.10 科学模型扩展方案](V010_MODEL_EXTENSION_PLAN.zh.md)，层次 A–D 与审批事项 |
| 科学验证边界维持 | 维持 | `EXP-AR-v1.0.0`：`PAUSED / BLOCKED`；`m2_eedf`：`unreviewed`；E4–E6 门禁不变；未提升任何验证等级 |
| 工程测试与质量门禁 | 通过（见 §6） | Ruff、mypy、依赖边界、定向回归、19 项架构守卫、前端 lint/build/test、Chromium E2E、文档校验 |
| 固定提交独立只读复审 | 已完成（第 4 轮 Critical 0 / Required 0 / Suggestion 3） | 见 §11 与 PR #33 评论 |

## 2. P1：波长相关仪器线宽坐标修复

### 2.1 问题复现（合成夹具，非真实仪器标定）

使用 `tests/test_v010a_ilsf_domain.py` 中的合成配置：`mode="parametric"`、`kind="array_spectrometer"`、
真空介质、`ilsf_fwhm_nm=0.10 nm`、`ilsf_fwhm_end_nm=0.30 nm`（来源标为 `calibrated`，但 `source_ref`
明确写为 `synthetic fixture; not a real instrument calibration`），无 `ilsf_fwhm_domain_nm`。

修复前，在旧配置（未带定义域）上把观测波段改窄后，同一物理波长处的 ILSF FWHM 变为：

| 观测窗口 (nm) | FWHM@749 nm (nm) | FWHM@752 nm (nm) |
|---|---|---|
| 744–756（原窗口） | 0.183333 | 0.233333 |
| 748–752（改窄后，无定义域） | 0.150000 | 0.300000 |

即起/末线宽被重新绑定到了不同波长，有来源参数的物理含义被界面窗口改变。

### 2.2 修复语义

1. **定义域与窗口分离**：`VirtualInstrumentConfig` 新增可选字段 `ilsf_fwhm_domain_nm`
   （`tuple[float, float] | None`），表示 S′/末端宽度所在的物理（仪器介质）波长坐标；区间内线性插值、
   区间外钳制。`exclude_if=None` 使旧配置/旧归档序列化时**不输出该字段**，`config_sha256` 不变。
2. **有来源参数不随窗口改变**：
   - 后端 `VirtualInstrumentConfig.freeze_ilsf_domain()` / `with_observation_band()`：
     变化线宽且无定义域时，先把定义域固定为编辑前的物理坐标 `(band_min+offset, band_max+offset)`，
     再改窗口；来源、审核状态、不确定度、`valid_wavelength_nm`、`previous_evidence` 全部保留。
   - 后端 `AdaptInstrumentWindowRequest.resolve()`：仅在窗口实际改变时冻结定义域；窗口未变时返回等价配置
     （`config_sha256` 不变）；介质不一致继续拒绝（422）。
   - 前端 `frontend/src/utils/instrumentEvidence.ts`：`hasWavelengthDependentIlsf`、`physicalIlsfDomain`；`editInstrument` 在编辑 `band_min_nm` / `band_max_nm` / `wavelength_offset_nm` /
     `ilsf_fwhm_nm` / `ilsf_fwhm_end_nm` 时按同一规则冻结或锚定定义域，并保留原有「编辑解除 calibrated 模式」。
   - 新建变化线宽（如首次写入 `ilsf_fwhm_end_nm`）时，定义域锚定到当前窗口的物理坐标。
   - `editInstrument` 的定义域清理语义：仅当结果仍为变化线宽且起始宽度有数值时保留定义域；起始宽度失效（`value` 为空）、宽度编辑转为固定或 patch 同时给出无效起始宽度与定义域冲突时一律清除定义域（`null`），避免产生后端拒绝组合。显式 patch 定义域在结果仍满足前置条件时保留。
3. **数值算法**：`src/arspectwin/simulate/virtual_observation.py::_clamped_ilsf_curve_nm`
   - `ilsf_fwhm_domain_nm is None`：保留原「观测波段两端锚定」路径，节点与数值逐字节不变，旧配置/旧归档重放不受影响；
   - 有显式定义域：以定义域端点为新锚点构造同一 clamped-linear 函数（节点覆盖源网格与观测带），
     不改变卷积/插值算法本身。
4. **明确拒绝**：
   - 定义域须 `0 < min < max` 且依赖 `ilsf_fwhm_nm`；扫描单色仪 / PMT 配置拒绝定义域与变化线宽；
   - 窗口/波段超出 `ilsf_fwhm_*.valid_wavelength_nm` 或仪器 `valid_wavelength_nm` 时由既有
     `_validate_observation_domains` 校验函数拒绝（`ValueError`，经 API 路径时映射为 422；测试为校验函数级断言）；
   - 空气/真空介质不一致的窗口适配继续拒绝。
5. **旧归档**：不新增字段、不改写；历史归档重放匹配（见测试）。
6. **既有算法审批边界**：未改变既有物理公式、常数、卷积/插值算法；旧配置仍走原路径；新定义域只是把
   原本隐式的「以观测波段为锚点」显式化并冻结，修复属于坐标/证据边界处理。

### 2.3 修改前后行为对照

| 场景 | 修复前 | 修复后 |
|---|---|---|
| 变化线宽，把 744–756 nm 缩到 748–752 nm | 同一波长 749/752 nm 的 FWHM 变为 0.15/0.30 nm（重绑） | 定义域冻结为 (744, 756)，同一波长 FWHM 与旧窗口一致（相对差 ≤ 1e-12） |
| 变化线宽，扩大窗口到 740–760 nm | 同样重绑 | 定义域不变，同一波长 FWHM 一致 |
| 固定线宽改窗口 | 宽度不变（正常） | 宽度不变，且不写入定义域字段 |
| 窗口适配 `source=[745,755]` | mode 降级但仍用同一起末宽度重绑到 745.5–754.5 | 先冻结定义域 (744,756) 再改窗口；来源/审核状态不变 |
| 适配后窗口未实际变化 | 返回等价配置 | 返回等价配置，不新增定义域，`config_sha256` 不变 |
| 空气/真空介质不一致适配 | 拒绝 | 保持拒绝 |
| 旧配置/旧归档 | 序列化无新字段、原 SHA、原重放 | 相同（`ilsf_fwhm_domain_nm` 不落盘，`config_sha256` 不变，重放 `replay_matched=true`） |

### 2.4 修改源文件及理由

| 文件 | 变更 | 理由 |
|---|---|---|
| `src/arspectwin/instrument/virtual_twin.py` | 新增 `ilsf_fwhm_domain_nm` 字段与校验；新增 `has_wavelength_dependent_ilsf`、`freeze_ilsf_domain`、`with_observation_band` | 在 L4 仪器契约中显式区分线型定义域与观测窗口，保留来源/证据 |
| `src/arspectwin/simulate/virtual_observation.py` | `_clamped_ilsf_curve_nm` 支持显式定义域；无定义域路径保持不变 | 物理波长上的 ILSF 数值一致性；兼容旧配置 |
| `backend/virtual_lab.py` | `AdaptInstrumentWindowRequest.resolve` 先冻结定义域再改窗口 | 窗口适配入口不重绑有来源线宽 |
| `frontend/src/utils/instrumentEvidence.ts` | 新增定义域辅助函数；`editInstrument` 冻结/锚定定义域 | 覆盖窗口编辑、扫描仪器窗口同步、保存恢复等前端入口 |
| `frontend/src/api/generated/api.generated.ts` | 由 `scripts.generate_openapi_types` 重新生成 | 新字段进入 OpenAPI 生成类型（`--check` 通过） |
| `tests/test_v010a_ilsf_domain.py` | 新增 15 项回归测试（全部合成夹具） | 复现问题并锁定修复语义（含参数角色与扫描拒绝） |
| `frontend/tests/instrumentEvidence.test.ts` | 新增前端行为测试 | 前端同规则 |

### 2.5 新增测试覆盖对照（任务要求的测试矩阵）

| 要求 | 覆盖测试 |
|---|---|
| 固定线宽与变化线宽 | `test_fixed_width_ilsf_needs_no_domain_and_stays_constant_across_band_edits`；`test_frozen_domain_keeps_ilsf_consistent_across_window_edits` |
| 缩小和扩大观测窗口 | 参数化 `(746,754) / (748,752) / (740,760)` 同上测试 |
| 同介质窗口调整 | `test_adapt_instrument_window_freezes_domain_without_touching_evidence`（真空）；`test_air_medium_window_edit_keeps_domain_and_medium_mismatch_is_rejected`（空气） |
| 空气与真空介质切换 | 同上测试中的介质不一致适配拒绝；前端 `saved and calibrated wavelength coordinates survive a source medium change` |
| 已标定参数与用户假设参数 | 参数化 `source=["calibrated","user_defined"]`；`test_legacy_parameter_fixture_remains_user_assumption_safe`；前端 `varying-width ILSF keeps its physical coordinates...` |
| 保存、恢复、观测、扫描及历史重放 | `test_observe_sweep_and_archive_replay_with_domain_preserving_config`（observe 200、sweep 200、配置恢复含/不含定义域、旧归档 replay matched）；`test_domain_validation_guards_and_legacy_sha_stability` |
| 同一物理波长 ILSF 数值对照 | `np.testing.assert_allclose(..., rtol=1e-12)` 跨旧/新窗口；`test_legacy_band_anchored_curve_rebinds_widths_when_band_changes` 固化复现与修复对照 |
| 显式拒绝不可用配置 | 定义域反向/缺失起始宽度 `ValidationError`；扫描单色仪拒绝定义域 `ValidationError`；`test_domain_parameter_role_and_scanning_rejection`；`test_observation_domain_rejects_band_outside_declared_width_validity`；介质不一致 `ValueError` |

## 3. P2 有限工程维护记录

1. **扫描轴查询、预检及执行语义核对**：`/spec/sweep-axes` 由 `ScientificModelSpec` 与
   `OperatorParameterConsumption` 派生；`check-compatibility`、`observe`、`sweep` 共用同一科学配置/参数消费/
   适用域校验路径。既有 `test_v093_instrument_evidence.py` 的相关用例（`test_sweep_preflight_checks_...`、
   `test_sweep_axes_follow_continuum_and_stark_electron_consumption`、`test_vacuum_continuum_density_boundary_...`、
   `test_unsupported_molecular_broadening_advertises_no_sweep_axis`）在本轮回归中通过；新增
   `test_observe_sweep_and_archive_replay_with_domain_preserving_config` 覆盖定义域配置的扫描执行。未改动其语义。
2. **同步 V0.9.3 最终验收测试数量**：已在 [V093 工作台验收报告](V093_WORKBENCH_ACCEPTANCE.zh.md) 追加
   「最终 CI 与全量矩阵（2026-12-19 合并收口）」：固定提交 `b0eb845` 的 PR #31 检查（frontend 57s、
   quality 3.12 19m0s、quality 3.13 23m18s）与 `main @ ce43fb7` 的 `workflow_dispatch` run 50453336089
   （四项 success；`full` 任务 `3546 passed, 414 skipped, 16 warnings`）；本地最终计数为后端定向 52、前端 17、
   Chromium 5、带覆盖率回归 175 项、19 项架构守卫通过。
3. **已知 CI 弃用警告**：
   - GitHub Actions：`Node.js 20 is deprecated`（`actions/checkout@v4`、`actions/setup-node@v4`、
     `actions/setup-python@v5` 被强制运行于 Node 24），见 run 50453336089 注解 `frontend: .github#2`；
   - pytest：`StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead`
     （来源 `.venv/.../fastapi/testclient.py:1`），出现在所有使用 `fastapi.testclient` 的测试中；
   - `full` 任务 16 条警告来自既有依赖/测试，不降低测试标准，不作静默抑制。
4. **文档与实际架构一致性检查**：
   - [V08H 仪器契约](V08H_INSTRUMENT_CONTRACT.zh.md) 更新 `ilsf_fwhm_end_nm` / `ilsf_lorentz_fraction` /
     `ilsf_fwhm_domain_nm` 行，写明定义域语义、拒绝条件与旧配置 SHA 不变；
   - `docs/project_status.{zh,en}.md` 增加 2026-12-19 V0.10-A 条目；`docs/README.md` 登记三份新文档；
   - `tasks/plan.md` 登记 V0.10-A 计划、验收、回滚与接手建议；`TASKS.md` 增加 V0.10-A 阶段表；
     `CHANGELOG.md` 追加 `Unreleased` 条目；
   - 检查中确认既有文档中 `V0.9.3` 描述的版本元数据（`pyproject.toml` `0.9.3`、`__version__ 0.9.3`）与
     `EXP-AR` / `m2_eedf` / 冻结 `contract_v2.py` 指纹一致；未发现需修改的架构不一致。

## 4. Ar II 数据审查结论（摘要）

详见 [V0.10-A Ar II 数据可用性审查](V010A_ARII_DATA_AUDIT.zh.md)。要点：

- Ar II 仅有 NIST ASD 5.12 能级/跃迁数据（全真空 2858 行/307 完整跃迁；200–1100 nm 296 跃迁/80 能级），
  均为 `machine_parsed_pending_human_review`；且许可待审。
- 仓库**没有** Ar II（Ar⁺）电子碰撞激发/退激发截面、电离或复合速率数据；OPEN-ADAS ADF04 仅作为
  未导入的候选记录（项级不可拆分/细结构态映射不唯一）。
- Ar I 有未审查的 NGFSRDW v0.2.0 / LXCat Puech 碰撞截面与 15 态 139 过程约化 CR 装配（闭合中性模型，
  不含电离/复合）；`m2_eedf` 逆向速率维持 `unreviewed`。
- 现有 Ar II 能力仅为「给定布居/显式组成的薄谱正演」（外部布居契约 `ar-ii-external-population/1`
  已完成 E3 合成账本闭环）。`ARII-POP` 维持 `IN_PROGRESS`，`V04-W2`、`ARII-EXP` 维持 `BLOCKED`。

## 5. 推荐的下一步物理模型（摘要）

详见 [V0.10 科学模型扩展方案](V010_MODEL_EXTENSION_PLAN.zh.md)。推荐下一阶段（`V0.10-B`）实现
**层次 A 完善 + 层次 B 独立布居显式化 + 受控层次 C（给定组成的总氩/电荷账本一致性约束）**；
**层次 D（含电离/复合的耦合 CR）保持 `BLOCKED`**。方案明确：准中性不是电离动力学；独立布居参数化
不是自洽模型；不擅自假设 LTE/Saha；电荷收支闭合不等于能量收支闭合；不得把 Ar II 相对谱线强度直接
解释为电离率。新增公式/算子须负责人审批后另行实现。

## 6. 测试与 CI 结果（本机实测）

环境：Windows；项目 `.venv`：Python 3.13.17；Node v26.13.0 / npm 11.20.0；`data/raw/` 与 `reports/` 为空。

| 检查 | 实际命令 | 结果 |
|---|---|---|
| Ruff | `.venv/Scripts/python.exe -m ruff check .` | All checks passed! |
| mypy | `.venv/Scripts/python.exe -m mypy src backend` | Success: no issues found in 484 source files |
| 依赖边界 | `.venv/Scripts/python.exe -m scripts.audit_package_imports --check` | V0.3 dependency boundaries passed；L0-L6 architecture boundaries passed（484 模块/127 包边） |
| OpenAPI 类型同步 | `.venv/Scripts/python.exe -m scripts.generate_openapi_types --check` | match |
| 新增回归 | `.venv/Scripts/python.exe -m pytest tests/test_v010a_ilsf_domain.py -q` | 15 passed, 1 warning |
| 既有相关回归 | `.venv/Scripts/python.exe -m pytest tests/test_v010a_ilsf_domain.py tests/test_v08_virtual_instrument_twin.py tests/test_v093_instrument_evidence.py tests/test_v092_p0_contract_closure.py tests/test_v092_p1_governance_and_guards.py tests/test_backend_virtual_lab.py tests/test_backend_diagnostics.py tests/test_engineering_configuration.py -q` | 69 passed, 5 skipped, 1 warning（跳过均为 `data/raw/` 或 `reports/` 缺失的既有 marker 用例） |
| 覆盖率回归 | `.venv/Scripts/python.exe -m pytest tests/test_v010a_ilsf_domain.py tests/test_v08_r*.py tests/test_v09*.py tests/test_v091_*.py tests/test_v092_*.py tests/test_v093_*.py tests/test_backend_*.py tests/test_engineering_configuration.py tests/test_eedf_network.py tests/test_v07_transient_cr_and_sr430.py --cov=arspectwin --cov=backend --cov-report=json:v010a-coverage.json -q` | 202 passed, 51 skipped, 1 warning（跳过均为 `data/raw/` 或 `reports/` 缺失的既有 marker 用例） |
| 19 项架构守卫 | `.venv/Scripts/python.exe -m scripts.check_architecture_compliance --coverage-json v010a-coverage.json` | `V0.9.3 architecture checks: 19; failed: 0`（measured 模式，`coverage_source=v010a-coverage.json`；实测后已还原受版本控制的报告文件，未提交本地覆盖率产物） |
| 前端 lint | `npm run lint`（frontend，npm ci 后） | 0 warnings, 0 errors（37 files） |
| 前端构建 | `npm run build` | 通过（dist 生成） |
| 前端行为测试 | `npm test` | 18 passed / 0 failed |
| Chromium E2E | `npx playwright install --only-shell chromium && npm run test:e2e` | 5 passed（5 tests，1 worker） |
| 文档校验 | `.venv/Scripts/python.exe docs/textbook/verify_textbook.py` | PASSED（23 教材，0 断链） |
| Markdown 校验 | `check_markdown_file`（改动/新增文档） | 0 错（新增文档）／仅历史既有问题不变 |
| 冻结契约指纹 | `git rev-parse HEAD:src/arspectwin/spectra/contract_v2.py` | `7a450905fba892d1a7f920458a69256384c46160` |
| 五组历史正演 | `.venv/Scripts/python.exe -m scripts.check_forward_replay --compare reports/v03-forward-reference-620757d.json` | 未运行：`reports/` 本地为空（无冻结参考文件）；五组正演输入依赖 `data/raw`/`reports`，本机不可用 |

> 说明：`9e2fae8` 曾引入一处 101 字符断言行（Ruff E501），已由 `bb0fca1` 修复。`17dde18` 起上述 Ruff/mypy/测试/文档校验结果基于最新代码状态复跑通过；带覆盖率回归（202 passed / 51 skipped）与 19 项架构守卫（0 失败）在相同 Python 源码状态实测（Python 源码自 `c3d0739` 后未变，后续仅前端、测试与文档改动）。最新 CI quality 3.12/3.13 结果见 PR #33。

未运行项与原因：本地全量 pytest（依赖 `data/raw/`、`reports/` 的 marker 用例按项目约定跳过；CI 等价全集由
GitHub Actions 执行）；五组历史正演回放（缺 `reports/v03-forward-reference-620757d.json`）；`local_raw_data` /
`local_reports` / `requires_prepared_venv` 标记用例。CI 将在 PR 上运行 quality 3.12/3.13 与 frontend。

## 7. 未解决问题及风险

- 独立只读复审：已完成四轮全新只读复审（见 §11）；第 4 轮在固定提交 `17dde18` + 文档同步 `dcc0285` 上为 Critical 0 / Required 0 / Suggestion 3，第三轮 Required 全部闭环；合并以 PR #33 CI 全绿与负责人授权为准。
- 无 `data/raw/` 与 `reports/` 的机器上无法本地验证五组历史正演与原始数据测试；由有本地数据的开发机与 CI 复核。
- Ar II 动力学数据仍缺失；层次 D 维持 `BLOCKED`。`m2_eedf` 仍 `unreviewed`，`EXP-AR` 仍 `PAUSED / BLOCKED`。
- 既有 16 条 pytest 警告与 GitHub Actions Node 20 弃用通知未清除（记录在案，不作降标准处理）。
- ILSF 定义域字段尚未在 UI 中直接展示定义域值（仅由编辑逻辑冻结/序列化）；如需显式编辑入口属后续 UX 事项。

## 8. 需负责人决定的科学事项

1. 是否批准 `V0.10-B` 实现层次 C 的显式总氩/电荷一致性约束及其定义（硬约束或残差登记）、算子身份与证据等级。
2. 是否启动 OPEN-ADAS ADF04 候选数据的许可确认、母项/J/能量映射审查与本地登记（层次 D 前置）。
3. 层次 D 的过程闭合集合、是否纳入 Ar²⁺/更高电荷态、壁损失与能量平衡模型。
4. Ar I 未审查速率（NGFSRDW/Puech）是否需要提升审查状态（默认维持未审查）；`m2_eedf` 是否维持 `unreviewed`。
5. 任何新增物理公式、改变已验证模型假设/数值算法必须先审批后实现（本方案仅设计，不改公式）。

## 9. V0.10-B 开发准入条件

- 本阶段固定提交经独立只读复审无未闭环 Critical/Required；
- 工程门禁全部通过（Ruff、mypy、依赖边界、19 项架构守卫、定向/回归测试、前端 lint/build/test/E2E、文档校验）；
- 冻结 `contract_v2.py` 指纹与五组历史正演（数据可用时）保持不变；
- 负责人批准层次 C 的定义、字段/算子登记与证据等级；
- 新增能力接入既有 `ScientificModelSpec` / 任务注册表 / `SpectrumV2` / 参数消费矩阵 / 能力注册表 / 运行血缘，
  前端不承担科学计算、不新建独立工作台。

## 10. 固定提交、分支与 PR 信息

- 分支：`feat/v010a-science-boundary`（基线 `main @ 56befab`）。
- 固定提交（代码与测试）：`17dde18`（第三轮补修后固定提交）；提交序列：`4df3516`（主体）、`1ebd43d`（文档补记）、`c3d0739`（第一轮复审补修）、`9e2fae8`（第二轮复审补修，含被 CI 检出的 Ruff E501 断言行）、`df0cd13`（文档同步）、`bb0fca1`（修复该 E501）、`17dde18`（统一定义域清理语义，闭合第三轮 S1/S2）；其后 `docs:` 提交仅同步审查记录与计数，不改代码。
- PR：[PR #33](https://github.com/linkeyFuns/ArSpecTwin/pull/33)。独立只读复审记录见 §11 与 PR 评论。

## 11. 独立只读复审记录

1. **第一轮（固定提交 `4df3516`，全新只读会话，QoderCN Desktop、宿主未暴露模型 ID）**：结论
   **Critical 0 / Required 1 / Suggestion 4**。Required：`ilsf_fwhm_domain_nm` 参与 ILSF 求值但未登记
   参数角色账本，被标为 `inactive`。Suggestion 涉及计划锚点 slug、扫描拒绝测试/422 措辞、Ar I 拓扑默认启用组标注、
   前端辅助函数与归档重放断言。处置：`c3d0739` 将字段纳入 `_LINE_SHAPE_PARAMETERS` 与扫描 `difference_update`，
   新增角色与扫描拒绝测试、冻结配置 `replay_matched` 断言；移除未使用导出并收紧 `editInstrument`；修正文档。
2. **第二轮（固定提交 `c3d0739`，另一全新只读会话）**：结论 **Critical 0 / Required 2 / Suggestion 3**。
   Required：(R1) 前端对已有显式定义域的配置在执行宽度失效后遗留后端拒绝的组合
   （`ilsf_fwhm_nm` 为 `unknown` 仍保留定义域）；(R2) 验收报告/PR/todo 仍绑定旧提交与旧测试计数。
   Suggestion：审计文档字段名（`enabled_by_default`）、角色与分支测试补强、固定线宽时保留定义域的策略。
   处置：`9e2fae8` 在 `editInstrument` 中于起始宽度缺失或宽度编辑转为固定时清除定义域，补充变化→固定、
   显式 patch、失效派生带宽等前端断言，补齐扫描/PMT/ideal 角色断言；本报告与 `tasks/todo.md` 同步到
   `9e2fae8` 与最新计数（15 / 69 / 202）。
3. **第三轮（固定提交 `9e2fae8` + `df0cd13`，另一全新只读会话）**：结论 **Critical 0 / Required 2 / Suggestion 4**。
   Required：(R1) `9e2fae8` 在测试文件引入 101 字符断言行（Ruff E501），使 CI `quality (3.12)/(3.13)` 失败
   （随后因 pytest 被跳过、缺 `v09-coverage.json` 令 19 项守卫级联失败），而报告/todo/PR 声称 Ruff 通过；
   (R2) 分支头已推进到修复提交 `bb0fca1`，但报告 §10/§11、todo 与 PR 描述未同步新固定提交。
   Suggestion：`editInstrument` 在显式 patch 冲突组合下仍保留无效定义域；固定宽度+显式定义域策略不一致；
   报告 §2.2 未记录定义域清除语义；报告 EOF 多余空行与 todo 表述不精确。
   处置：`bb0fca1` 拆分断言行使 Ruff 通过；`17dde18` 统一定义域清理语义（结果不满足变化线宽/数值起始宽度的
   前置条件即清除，包括显式冲突 patch；补充断言），并同步本报告 §2.2/§7/§10/§11、todo 与 PR 记录。
4. **第四轮（固定提交 `17dde18` + 文档同步 `dcc0285`，另一全新只读会话）**：结论 **Critical 0 / Required 0 / Suggestion 3**。
   独立核实：第三轮 Required 2 项与 Suggestion 4 项全部闭环；`git diff --stat 17dde18..HEAD` 仅文档；Ruff 在 `17dde18` 通过、
   `9e2fae8` 的 E501 与 `bb0fca1` 修复可复核；42/15/69 项 Python 测试、15 项定向、前端 18 tests 与 lint、mypy 484、
   OpenAPI 一致、依赖边界、教材校验与冻结契约指纹均独立复跑通过；`editInstrument` 各分支实测与后端校验一致。
   3 条低风险 Suggestion：报告 §1/§7/§11 状态与第四轮结论同步（已在本轮文档提交落盘）、前端对显式反向定义域仅随后端拒绝
   （既有后端校验已覆盖，非本轮引入）、带覆盖率回归与 19 项守卫的实测状态说明（Python 源码自 `c3d0739` 后未变，
   本轮仅前端/测试/文档变化；CI quality 3.12/3.13 结果以 PR #33 为准）。合并闸门在 CI 全绿前提下满足。

## 12. 合并收口（2026-12-19）

经负责人授权，PR #33 合并至 `main`（merge commit `25b0e4e`），随后 PR #34（`17d8f7c`）与 PR #35（`b0f79a6`）依次合入；本报告 §11 中“合并以 PR #33 CI 全绿与负责人授权为准”的状态由本节更新为已合并。PR #33 合并前 CI run 50467245465 全绿（frontend、quality 3.12、quality 3.13 pass，full skipped）；合并后 `main @ b0f79a6` 的 push CI run 50493206936 全绿（frontend、quality 3.12、quality 3.13 success，full skipped）。未创建标签或发布；`workflow_dispatch` 全量矩阵未运行；`contract_v2.py` 指纹未变。

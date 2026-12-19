# ArSpecTwin V0.9.2 科学契约闭合与科研工作台验收整改报告

- **报告日期**：2026-12-17（Asia/Shanghai）
- **整改基线**：`main @ 4dce0cc`（PR #29「全库架构收敛、科研能力统一与历史实现退役」已合并）
- **工作分支**：`refactor/v092-contract-and-capability-closure`（P0 `c159fe7` + P1 `caf40ef` + 本 P2 收口提交）
- **软件包正式版本**：`0.2.0`（未更改版本元数据）
- **冻结核心契约**：`src/arspectwin/spectra/contract_v2.py` git blob 维持 `7a450905fba892d1a7f920458a69256384c46160`（零改动）
- **真实实验与未审核模型边界**：`EXP-AR-v1.0.0` 维持 `PAUSED / BLOCKED` 只读隔离；`m2_eedf` 逆向速率维持 `unreviewed`；不宣称 E4 真实仪器标定或 E5–E6 独立实验验证。

---

## 1. 整改背景与范围约束

PR #29（`4dce0cc`）完成了历史前端与旧后端服务的实质性退役，并确立了 `ScientificModelSpec` → `Validator` → `CapabilityResolver` → `Dispatcher`（7 类独立科学算子）及五大科研工作区的新主干架构。针对 2026-12-17《ArSpecTwin V0.9.1 全库架构收敛审查报告》指出的科学契约缺口与前端收敛能力缩水风险，V0.9.2 采取**保留既有架构、定点闭合验收缺口（C01–C11）**的策略：

1. **不做二次顶层重构，暂不新增物理模型模块**；
2. **所有已验证物理公式、常数、截面数据、拟合边界、容差与 v03 五组历史正演保持零漂移**；
3. 按 **P0（C01–C04 科学契约硬缺陷）→ P1（C05–C10 前端能力闭环、遗留接口治理、19 项守卫与真实浏览器 E2E）→ P2（C11 验收报告与准入门禁结论）** 分批落地与验收。

---

## 2. C01–C11 问题闭环总表

| 编号 | 优先级 | 对应审查问题 | 关键交付与落地位置 | 实测验证证据 | 状态 |
|---|---|---|---|---|---|
| C01 | P0 | 能力注册范围与执行器范围不一致（预检放行、执行越界崩溃） | `src/arspectwin/simulate/capability_registry.py` 拆分四级覆盖域（目录 / 可执行 / 核验 / 诊断）；Ar Boltzmann 可执行域严格收紧至 `190–1150 nm`（`source_min_nm < 1100`、`source_max_nm > 200`）；空气介质限制在 Peck–Reeder `185–1700 nm` | `test_v092_p0_contract_closure.py` + 守卫 `16_four_tier_coverage_domain_integrity` | **CLOSED** |
| C02 | P0 | 统一配置存在未消费参数或静默丢弃 | 新增 `src/arspectwin/simulate/parameter_consumption.py`（7 算子消费矩阵并透出至 `/api/scene-lab/virtual/capabilities`）；修复 M2 `wavelength_medium` / `photon_energy_convention` / `source_grid_points`、Ar/N₂ `lorentz_hwhm_m` / `max_rotational_quantum`、瞬态 CR `photon_energy_convention` 透传；未消费参数预检拒绝 | `test_v092_p0_contract_closure.py` + 守卫 `17_operator_parameter_consumption_matrix` | **CLOSED** |
| C03 | P0 | 前端状态机异步竞态与仪器修改缓存失效不彻底 | `frontend/src/hooks/workbenchState.ts` 引入 `specRevision` / `instrumentRevision` 与异步请求序列守卫，丢弃过期乱序响应；修改仪器、噪声或种子立即失效观测与兼容性结果且保留物理源谱缓存 | `frontend/tests/workbench.behavior.test.ts`（7/7 通过） | **CLOSED** |
| C04 | P0 | 观测 `parent_run_id` 血缘未核验归档完整性与参数一致性 | `backend/virtual_lab.py::_verify_parent_source_run` 强制核验 12 位 hex、存在性、纯物理源谱类型、磁盘 SHA-256（篡改返回 409）、源谱哈希与五元身份匹配（错配/非源谱返回 422） | `test_v092_p0_contract_closure.py` + 守卫 `18_parent_run_lineage_verification_guard` | **CLOSED** |
| C05 | P1 | 前端五大工作区收敛过程中部分科研编辑入口缩水 | `ModelSpecForm.tsx`、`SourceResultView.tsx`、`VirtualExperimentsWorkspace.tsx`、`AnalysisWorkspace.tsx`、`SystemWorkspace.tsx` 对齐 C02 矩阵补齐 7 算子全参数编辑、仪器精细参数与自定义配置保存/加载、多仪器扫描、共享光谱快速谱线识别及 7 算子矩阵展示 | `npm run lint / build / test`（7/7）+ C10 真实浏览器实跑 | **CLOSED** |
| C06 | P1 | 空气/真空介质切换及源谱/仪器窗口失配缺少同步治理 | `workbenchState.ts` 自动同步仪器介质并给出 `syncNotice`；模拟页与虚拟实验页显示窗口失配告警并提供一键 `adapt-instrument-window`（保留物理源谱缓存） | `frontend/tests/workbench.behavior.test.ts`（第 7 用例）+ C10 浏览器实跑 | **CLOSED** |
| C07 | P1 | `ModelSpecForm` 输入范围未动态对齐执行域且未区分四级覆盖 | `ModelSpecForm.tsx` 按 `capability.executable_coverage_nm` 动态约束波长输入并完整渲染四级覆盖条及超核验域/空气色散告警；`SystemWorkspace.tsx` 同步升级为四级覆盖列 | `npm test` + C10 浏览器核验（`45–7000` / `190–1150` / `200–1100` / `200–1100 nm`） | **CLOSED** |
| C08 | P1 | 平铺遗留接口 `/api/scene-lab/virtual/{check-compatibility,synthesize,observe}` 治理口径未锁定 | `backend/routers/scene_lab.py` 标记 OpenAPI `deprecated=True` 并附加 `Deprecation: true` / `X-ArSpecTwin-Deprecated-Endpoint` / `X-ArSpecTwin-Successor-Endpoint` / `X-ArSpecTwin-Sunset-Phase: V1.0.0` 响应头；`docs/v09_compatibility_registry.json` 登记日落计划且禁止新前端调用 | `test_v092_p1_governance_and_guards.py` + 守卫 `19_legacy_flat_endpoint_deprecation_governance` | **CLOSED** |
| C09 | P1 | 15 项架构守卫未覆盖 C01–C04 新增契约回归 | `scripts/check_architecture_compliance.py` 扩展至 19 项守卫（新增 16–19 号守卫）并登记 `test_v092_p0_*`、`test_v092_p1_*` 必选测试 | `scripts.check_architecture_compliance` 实测覆盖模式 `19/19 PASS` | **CLOSED** |
| C10 | P1 | 缺少真实浏览器全链路端到端验收 | 本地启动生产 `uvicorn backend.main:app` 托管 `frontend/dist`（`http://127.0.0.1:8192/`），逐一实跑五大工作区完整交互闭环 | 宿主机核验 `visited_origins` + Uvicorn 服务端 25/25 `200 OK` 日志 + 0 控制台/网络报错 | **CLOSED** |
| C11 | P2 | 输出 V0.9.2 验收整改报告与 $G _ {\mathrm{next}}$ 准入门禁结论 | 刷新 `docs/reports/{architecture-compliance,v091-architecture-compliance}.{json,md}`（19 项实测覆盖模式），交付本报告并同步 `docs/project_status.{zh,en}.md`、`docs/README.md`、`CHANGELOG.md`、`TASKS.md`、`tasks/todo.md` | 本报告与全量门禁复核通过 | **CLOSED** |

---

## 3. 科学契约闭合专题核查（C01–C04）

### 3.1 四级覆盖域包含链与域一致性（C01）

`ModelCapabilityRecord` 不再将数据库全谱线范围笼统声明为复杂宽波段模型的计算范围，而是显式拆分并由守卫 `16_four_tier_coverage_domain_integrity` 强制校验如下包含关系：

$$
\Omega _ {\mathrm{diagnostic}} \subseteq \Omega _ {\mathrm{validated}} \subseteq \Omega _ {\mathrm{executable}} \subseteq \Omega _ {\mathrm{catalog}}
$$

- **Ar I / Ar II Boltzmann 与 Ar 放电宽波段模型**：`catalog_coverage_nm = [45, 7000]`、`executable_coverage_nm = [190, 1150]`（同步约束 `source_min_nm < 1100` 且 `source_max_nm > 200`，与 `BroadbandForwardParameters` 完全一致）、`validated_coverage_nm = [200, 1100]`、`diagnostic_coverage_nm = [200, 1100]`。请求 `1200–1300 nm` 等超执行域区间在 `/api/scene-lab/virtual/spec/check-compatibility` 阶段即显式拒绝；处于可执行域但超出核验域（如 `190–200 nm` 或 `1100–1150 nm`）则给出明确告警。
- **空气波长色散有效域**：当 `wavelength_medium == "air"` 时，源谱与仪器窗口均受 Peck–Reeder（1972）公式有效域 `[185, 1700] nm` 硬门禁保护，杜绝空气转换越界。

### 3.2 七类科学算子参数消费矩阵与透传修复（C02）

新增 [parameter_consumption.py](../src/arspectwin/simulate/parameter_consumption.py) 为 `Dispatcher` 注册的全部 7 类独立算子建立结构化消费矩阵（区分 `consumed` / `ignored_default_only` / `rejected_if_non_default`），并通过 `/api/scene-lab/virtual/capabilities` 透出至前端与预检器：

1. **M2 CR（Maxwellian / 非 Maxwellian 查表 EEDF）**：修复 `wavelength_medium`、`photon_energy_convention`、`source_grid_points` 从 `ScientificModelSpec` 到 `m2_public_sources.py` 的完整透传；显式拒绝未实现的自吸收与背景连续谱请求。
2. **Ar/N₂ 独立布居叠加**：修复 `lorentz_hwhm_m` 与 `max_rotational_quantum` 向底层叠加场景的透传。
3. **瞬态刚性 Ar I CR**：移除 `virtual_observation.py` 对 `LEGACY_PHOTON_ENERGY_CONVENTION` 的硬编码，改为真正消费请求中的 `photon_energy_convention`；同时在预检阶段拒绝瞬态 CR 未消费的静默参数（如 `gaussian_sigma_m` 非默认覆盖）。

### 3.3 前端状态防竞态与血缘完整性（C03 / C04）

- **前端单调版本守卫（C03）**：`workbenchState.ts` 对物理配置（`specRevision`）与仪器配置（`instrumentRevision`）实行独立单调版本与请求序号校验；任意过时或乱序返回的异步响应（源谱、兼容性、观测、扫描、分析、归档）均被静默丢弃；更改仪器参数、开关、噪声或随机种子时立即清空 `observation.result` 与兼容性结论，但严格保留 `scientificModel.sourceResult` 缓存不重算动力学。
- **后端血缘防篡改门禁（C04）**：`VirtualLabService._verify_parent_source_run()` 在观测绑定 `parent_run_id` 时依次核验：① 12 位十六进制格式与目录归属；② 父归档存在且类型为纯物理源谱（非观测/非分析）；③ 磁盘上 `manifest.json` 登记产物的 SHA-256 完整性（篡改立即返回 HTTP `409 Conflict`）；④ 父归档源谱哈希及五元物理/数值身份与当前观测请求完全一致（错配返回 HTTP `422 Unprocessable Entity`）。

---

## 4. 五大工作区能力恢复、遗留端点治理与 19 项架构守卫（C05–C09）

- **五大科研工作区能力闭环（C05–C07）**：`科学模拟`、`光谱分析`、`虚拟实验`、`数据与结果`、`实验与系统` 五大工作区现均与后端能力注册表和参数消费矩阵保持单一真源对齐；补齐了 Ar Boltzmann、M2 CR/EEDF、N₂ SPS/三重态、Ar/N₂ 叠加、瞬态刚性 CR、仪器精细参数与自定义配置读写、多仪器双轴扫描及共享工作台光谱快速谱线识别。前端零物理换算、零阶段标签（M1/M2/D5/D6）、零旧 API 调用。
- **平铺遗留端点弃用治理（C08）**：保留 `/api/scene-lab/virtual/{check-compatibility,synthesize,observe}` 以兼容既有 4 个 V0.8-R 回归测试文件，统一标注 OpenAPI `deprecated=True`、附加标准弃用与继任端点响应头、锁定日落阶段为 `V1.0.0`，并通过守卫 `19_legacy_flat_endpoint_deprecation_governance` 强制禁止前端新增任何引用。
- **19 项自动化架构守卫（C09）**：[check_architecture_compliance.py](../scripts/check_architecture_compliance.py) 在原有 15 项守卫基础上新增 4 项 V0.9.2 专项守卫（`16_four_tier_coverage_domain_integrity`、`17_operator_parameter_consumption_matrix`、`18_parent_run_lineage_verification_guard`、`19_legacy_flat_endpoint_deprecation_governance`），并将 `tests/test_v092_p0_contract_closure.py` 与 `tests/test_v092_p1_governance_and_guards.py` 纳入必选回归列表。

---

## 5. 实测验证矩阵

### 5.1 工程质量、架构守卫与回归测试

| 验证类别 | 执行命令（均使用项目 `.venv`） | 实测结果 |
|---|---|---|
| 代码风格 | `.venv\Scripts\python.exe -m ruff check .` | `All checks passed!`（0 错） |
| 静态类型 | `.venv\Scripts\python.exe -m mypy src backend` | `Success: no issues found in 484 source files` |
| L0–L6 依赖守卫 | `.venv\Scripts\python.exe -m scripts.audit_package_imports --check` | `modules=484 package_edges=127`，V0.3 与 L0–L6 边界通过，0 新增循环 |
| v03 历史正演复现 | `.venv\Scripts\python.exe -m scripts.check_forward_replay --compare reports/v03-forward-reference-620757d.json` | **`5 cases matched exactly.`** |
| 冻结契约核验 | `git hash-object src/arspectwin/spectra/contract_v2.py` | `7a450905fba892d1a7f920458a69256384c46160` |
| V0.8-R / V0.9.x / Backend / CI 配置带覆盖率回归（21 文件） | `pytest --cov=arspectwin --cov=backend --cov-report=json:<scratch>\v092-coverage.json` | **`165 passed, 1 skipped, 0 failed`**（108.79s；唯一跳过为 Windows 沙盒 junction 权限 `tests/test_backend_run_paths.py:87`） |
| 19 项自动化架构守卫（实测覆盖模式） | `.venv\Scripts\python.exe -m scripts.check_architecture_compliance --coverage-json <scratch>\v092-coverage.json` | **`V0.9.2 architecture checks: 19; failed: 0`**（`coverage_mode=measured`，7 类任务算子与 11 条应用用例全部实测覆盖；详见 [架构合规报告](reports/architecture-compliance.md)） |
| 前端 lint / build / 行为测试 | `frontend/`：`npm run lint`、`npm run build`、`npm test` | `oxlint` 35 文件 0 warning / 0 error；`tsc -b && vite build` 41 模块通过；`node --test` **`7 passed, 0 failed`** |
| 教材与 GFM 数学公式检查 | `.venv\Scripts\python.exe docs/textbook/verify_textbook.py` + `check_markdown_file` | 23 篇教材 0 断链、0 缺失仓库路径；本轮新增/修改 Markdown 0 错 |

### 5.2 C10 本地生产服务真实浏览器五大工作区端到端验收

- **运行方式**：启动生产模式 `.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8192` 同源托管 `frontend/dist`（验收结束后已正常停止服务）。
- **宿主机与服务端实测核验**：`visited_origins: http://127.0.0.1:8192`，`blocked_origins: none`；Uvicorn 服务端访问日志确认全部 **25 条 HTTP 请求均返回 `200 OK`**，0 条 HTTP `>= 400` 错误，0 条浏览器控制台/页面异常，0 条已弃用平铺端点调用。
- **五大工作区实测链路**：
  1. **科学模拟**：四级覆盖条准确渲染（`45–7000` / `190–1150` / `200–1100` / `200–1100 nm`）；切换 M2 CR 预设并切回 Ar I Boltzmann 无异常；切换空气介质触发自动同步提示；预检通过后完成源谱合成并归档（`physics_cache_id: 0664c80b9148`，`run_id: 34a0d23a1bb6`）。
  2. **虚拟实验**：一键流转命中源谱缓存；展开「仪器精细参数」渲染完整；执行观测归档（`run_id: 7466c26bd62b`）复用缓存源谱（`kinetics_recomputed = false`）并正确绑定 `parent_run_id: 34a0d23a1bb6`；双轴参数扫描完成且泄漏审计为 `PASS`。
  3. **光谱分析**：共享工作台源谱快速谱线识别返回 10 峰；单线轮廓拟合 `fitted`；N₂ 分子转动温度诊断收敛（`T_rot = 692.8 K`）并正常渲染拟合曲线。
  4. **数据与结果**：运行索引完整展示源谱与观测运行及 4 项产物徽章；对 `34a0d23a1bb6` 执行冷重放校验返回 `确定性重放完全一致`；只读历史归档面板正常载入 45 条历史科研归档。
  5. **实验与系统**：`EXP-AR-v1.0.0` 明确显示 `PAUSED / BLOCKED` 只读隔离；能力注册表展示 4 列覆盖域；参数消费矩阵完整展示全部 7 类科学算子。

---

## 6. 明确保留的科学边界、已知限制与未运行项

遵循六类独立验证状态分离原则，本报告严格声明以下未变边界：

1. **真实实验标定与独立实测（E4–E6）**：`EXP-AR-v1.0.0` 与 `V07-A` Stage 1–3 维持 `PAUSED / BLOCKED`，本轮未触动 `data/raw/`、`reports/` 或任何实验标定门禁，不宣称 E4/E5/E6 实验验证。
2. **未审核与未实现物理**：`m2_eedf` 逆向速率维持 `unreviewed`（`EEDF-PHYS`）；Ar II 态分辨 CR、Saha/准中性自洽平衡、Ar–N₂ 耦合碰撞传能、N₂ SPS $v' \ge 1$ 与 FNS 仍显式登记在未实现能力清单中。
3. **平铺遗留端点过渡期**：`/api/scene-lab/virtual/{check-compatibility,synthesize,observe}` 已进入明确弃用治理，计划在 `V1.0.0` 连同遗留 V0.8-R 平铺用例一并移除。
4. **未运行的全库与远端项**：本轮未在本机重跑 25–30 分钟级别的 3500+ 项 CI 等价全量 pytest，也尚未触发远端 GitHub Actions（Python 3.12 / 3.13 + Node 22）矩阵（须经负责人授权推送并创建 PR 后由 CI 自动执行）；`tests/test_backend_run_paths.py:87` 在当前 Windows 沙盒下因目录联接权限跳过 1 项。

---

## 7. 下一阶段物理模块开发准入门禁结论（ $G _ {\mathrm{next}}$ ）

记 V0.9.2 整改验收门禁为：

- $G _ {\mathrm{C,contract}}$ ：C01–C04 四级覆盖域、7 算子参数消费矩阵、前端防竞态缓存失效与观测血缘完整性校验全部闭环并通过实测回归（**PASS**）；
- $G _ {\mathrm{C,workbench}}$ ：C05–C08 五大工作区科研参数编辑、介质/窗口同步、动态执行域约束与平铺遗留端点弃用治理全部闭环（**PASS**）；
- $G _ {\mathrm{C,guards}}$ ：C09–C10 19 项自动化架构守卫（`coverage_mode=measured` `19/19 PASS`）、v03 五组历史正演 `5/5` 精确复现与本地生产服务五大工作区真实浏览器 E2E 全部通过（**PASS**）；
- $G _ {\mathrm{C,remote}}$ ：经负责人授权推送分支、通过独立复审及远端 GitHub Actions（Python 3.12 / 3.13 + Node 22）全矩阵并合入 `main`（**PENDING — 待负责人授权推送与合并**）。

$$
G _ {\mathrm{next,local}} = G _ {\mathrm{C,contract}} \land G _ {\mathrm{C,workbench}} \land G _ {\mathrm{C,guards}} = \mathrm{TRUE}
$$

$$
G _ {\mathrm{next}} = G _ {\mathrm{next,local}} \land G _ {\mathrm{C,remote}} = \mathrm{PENDING\ (LOCAL\ READY)}
$$

**裁决建议**：

1. **本地工程与科学契约准入已全部达成**：V0.9.1 审查指出的 P0/P1 科学契约与工作台缺陷已彻底闭合，无需二次架构重构。
2. **合入 `main` 即可启动下一阶段新物理模块开发**：一旦在当前分支完成远端推送、PR 审查与 GitHub Actions 全矩阵变绿并合入 `main`，即满足 $G _ {\mathrm{next}} = \mathrm{TRUE}$ 。后续新增任意物理物种、碰撞–辐射过程或分子带系时，须继续遵守以下四条硬门槛：
   - 先在 `capability_registry.py` 登记四级覆盖域并在 `parameter_consumption.py` 登记消费矩阵；
   - 在 `task_registry.py` / `dispatcher.py` 注册独立科学算子并补齐正常/边界/极端/零贡献回归测试；
   - 保持 `scripts/audit_package_imports.py --check`（L0–L6 零新增违例）与 `scripts/check_architecture_compliance.py`（19 项守卫全通）；
   - 冻结契约 `contract_v2.py`、v03 五组历史正演与 `EXP-AR-v1.0.0` 实验审批门禁不可破坏。

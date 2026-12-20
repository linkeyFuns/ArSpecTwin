# V0.11-A 数据独立的耦合碰撞辐射计算引擎

基线 `main @ de75adc`，任务分支 `codex/v011a-coupled-cr-engine`。本轮目标是把已有的 `AtomicSnapshot`、`AtomicKineticDataset`、`KineticAdmissionManifest`、`RateSystem`、`CoupledCRSystem`、`atomic_cr_spectrum`、`forward_spectrum` 与通用仪器响应串成可复用的通用碰撞–辐射计算链，并用原创合成数据完成数学与软件闭环验证。**本轮不下载或导入受限真实数据，不将合成测试宣称为真实氩原子模型验证，也不放行生产模型。**

## 1. 工程能力与科学状态解耦

| 状态维度 | 本轮结论 | 证据 / 边界 |
|---|---|---|
| 工程实现状态 | 已完成通用 CR 引擎、解析转换接口、合成正演与归档链路的本地实现 | 本文第 2–5 节；`src/arspectwin/kinetics/coupled_cr.py`、`src/arspectwin/atomic/kinetic_adapters.py`、`src/arspectwin/simulate/coupled_cr_forward.py` |
| 数据可用状态 | 合成夹具与公开格式子集可用；真实 Ar I/Ar II 逐态速率、低电荷复合数据仍不完整 | 现有本地公开清单范围可用；真实 ADF 文件与作者数据未入库 |
| 数据授权状态 | 合成数据不受外部授权限制；OPEN-ADAS 书面许可与 2024 Ar II 作者数据仍按等待处理 | 不将待授权数据标记为批准，不写入仓库/CI/云端；`load_admitted_kinetics` 继续核对本地回执 |
| 数学验证状态 | 合成 E2（解析/数值对照）与 E3（合成闭环）通过 | 二能级解析、级联、双/三电荷态、23 态网络、稳态/瞬态一致性、多时段驱动、仪器计数平衡 |
| 真实科学验证状态 | 未执行（E4–E6 均未开展） | 无标定数据、无独立实验对照、无跨条件实验复现 |
| 生产模型放行状态 | 未放行 | 工作台能力注册表中真实耦合 CR 仍 `blocked`；层 D 保持 `BLOCKED`；`m2_eedf` 仍 `unreviewed`；`EXP-AR-v1.0.0` 仍 `PAUSED / BLOCKED` |

工程通过合成测试与生产模型放行严格分离：合成归档清单固定写入 `scientific_validation="not_validated"`、`production_model_release="not_released"`，`synthetic_test_only=true`，状态为 `synthetic_software_test_only`。

## 2. 解析器整改（R1/R2）与原始数据转换（R3）

### 2.1 R1：ADF07 单温度点

- `parse_adf07` 允许符合规范的 `NTE=1` 单点温度表；多于一个温度点时仍要求正值且严格递增。
- `adf07_ionization_process` 与 `adf07_processes_from_parsed` 接受单点表并将其转换为一个 `grid_eV=(T,)` 的 `maxwellian_rate` 过程。
- 下游 `build_coupled_cr_system` 对单点过程只在电子温度精确等于该点时取值；其他温度抛出 `outside process domain`，不进行无依据外推或常数填充。多点表仍只在闭区间内线性插值。

### 2.2 R2：固定列与分隔数值规则

- `src/arspectwin/atomic/adf_parsers.py` 明确区分两类规则：ADF04 头行/能级/控制行/跃迁索引列按公开固定列宽切片后解析；ADF07/ADF11 数值表与 ADF04 数值尾段按空白分隔的完整 Fortran 数值 token 解析。
- `_line_tokens` 不再用正则查找并静默拆分非法字符串；每个空白分隔字段必须整体匹配 Fortran `D/d/E/e` 或省略 `E` 的数值格式。`1.0+2.0`、`2.000+0`、`1.2.3`、粘连数值等直接报格式错误。
- `_fortran_float` 拒绝非有限溢出（如 `1.0D+999`）和非零数值下溢为零（如 `1.0D-999`）；零值本身保持合法。
- 新增负例覆盖 ADF07/ADF04/ADF11 的非法 token、溢出、下溢、缺失字段、截断固定列/结束标记和单点边界。

### 2.3 R3：原始解析结果到规范动力学数据

`src/arspectwin/atomic/kinetic_adapters.py` 新增明确转换入口；所有端点映射由调用者显式提供，转换器不推断能级或电荷态对应关系：

| 原始结果 | 转换接口 | 输出语义与独立核对 |
|---|---|---|
| `Adf04Dataset` | `adf04_processes_from_parsed` | 温度由 K 乘精确 SI 玻尔兹曼常数（`KELVIN_TO_EV`）转为 eV；每条跃迁按下态→上态生成 `kind=excitation`、`quantity=effective_collision_strength`、`unit="1"` 的过程；保留原始有效碰撞强度，不执行碰撞强度到热速率的物理换算；校验温度/数值长度与一一映射 |
| `Adf07Dataset` | `adf07_processes_from_parsed` | 温度保持 eV、速率保持 cm³/s；生成 `kind=ionization`、`quantity=maxwellian_rate`；`values_si()` 以 10⁻⁶ 转为 m³/s；单点表合法；校验每个 `ISEL` 的显式端点 |
| `Adf11UnresolvedDataset` | `adf11_processes_from_parsed` | log10 密度轴显式转为 m⁻³（×10⁶），log10 温度轴显式转为 eV；每块 log10 系数按 10^x 线性化为 cm³/s，按温度外层、密度内层行主序展平；保留 `quantity=effective_cr_rate`，复合标记 `recombination_mechanism=effective`；拒绝溢出/不可表示、行列数不符和缺失阶段映射；求解器将其作为非基元过程拒绝 |

`adf04_process`、`adf07_ionization_process`、`adf11_effective_process` 保留为既有合成表格入口，并支持传入结构化适用域与不确定度。ADF11 有效系数不能被送入逐态基元求解器（`build_coupled_cr_system` 抛出 `process requires an elementary thermal rate`），也不与逐态 RR/DR/TBR 重复相加。

## 3. 耦合碰撞辐射计算引擎

### 3.1 状态、通道与边界

- 状态空间直接取 `AtomicKineticDataset.snapshot.levels` 顺序；矩阵约定为

$$
\frac{\mathrm{d}\mathbf{n}}{\mathrm{d}t}=M\mathbf{n}+\mathbf{s}
$$

  每列由初态扣除速率并向上态累加；支持同一元素的多能级与多电荷态（例如 Ar I 15 态 + Ar II 8 态的 23 态合成网络）。
- 支持的基元通道：电子碰撞激发/退激发（`maxwellian_rate`，m³/s）、自发辐射（`AtomicSnapshot.transitions` 的 Einstein A）、二体电离/复合（`maxwellian_rate`）、三体复合（`maxwellian_three_body_rate`，m⁶/s 乘电子密度平方）。
- 边界：`closed` 按元素各自施加库存约束并在稳态/瞬态检查守恒；`open` 允许显式非负体源与一阶损失。封闭边界不接受外部源/损失；开放边界稳态不接受封闭库存约束。
- 电子条件：固定电子温度与电子密度 Maxwellian 电子浴；准中性仅由 `quasineutral_electron_density` 作为诊断输出，非线性电子反馈仍需独立求解器与科学审批。
- 稳态 `solve_coupled_cr_steady` 检查残差阈值与库存约束；瞬态 `evolve_coupled_cr` 以分段常数增广矩阵指数推进，支持多时段不同温度/密度，检查有限性、非负性与封闭元素守恒。单点温度过程仅精确匹配，不外推。

### 3.2 适用域与不确定度记录

- 装配前联合检查每条选中过程的温度/密度表网格、`KineticProcess.applicability` 与本地回执的 `conversion_assumptions.applicability`；超域直接拒绝。
- `CoupledCRSystem` 新增只读元数据：当前 `electron_temperature_eV`、`electron_density_m3`、`receipt_applicability` 以及 `process_records`。每条 `CoupledRateRecord` 保留通道（`kinetic`/`radiative`/`boundary`）、端点、物理量、单位、来源、适用域与不确定度（辐射记录携带 `einstein_a_relative_uncertainty` 对应的相对不确定度）。
- 构造令牌与不可变字节快照保持不变，直接构造或 `dataclasses.replace` 仍被拒绝。

## 4. 统一合成正向计算链与归档

`src/arspectwin/simulate/coupled_cr_forward.py` 在现有架构之上提供库级编排入口，不新增前端入口、历史工作台模式或生产 API：

1. **数据读取**：`load_synthetic_kinetic_dataset` 读取规范 JSON 并强制 `origin="synthetic"`；外部数据只能以现有本地准入对象 `AdmittedKinetics` 输入，禁止无回执外部数据进入引擎。
2. **数据转换**：采用 `atomic-kinetics/1` 的 `KineticProcess`（可由第 2.3 节适配器生成），要求显式选择 `process_ids` 与 `radiative_ids`；缺通道或未选中的辐射跃迁直接报错，不把缺失过程按零处理。
3. **反应网络**：`build_coupled_cr_system` 在每个时段条件下装配 `CoupledCRSystem` 与 `RateSystem`。
4. **能级布居**：稳态调用 `solve_coupled_cr_steady` 并记录相对残差与元素守恒误差；瞬态调用 `evolve_coupled_cr` 处理多时段驱动并记录守恒误差。
5. **辐射光谱**：复用 `atomic_cr_spectrum`（光学薄、给定体密度、分支线辐射率）生成选定跃迁的发射谱；光子能量约定显式传递。
6. **仪器响应**：复用 `spectrum_v2` + `forward_spectrum`（`forward_spectrum` 要求显式 `OpticalDepth`；合成数据默认使用带 `synthetic_test_only=True` 的零光学厚度，外部数据必须提供显式光学厚度）；复用 `GeneralSpectrometerModel` 得到期望计数、采样计数与饱和/坏点/宇宙线掩码。
7. **结果归档**：`write_coupled_cr_forward_artifact` 写入不可覆盖的 `coupled-cr-forward.npz` 与 `coupled-cr-forward.manifest.json`；清单包含状态身份、来源/准入摘要、所选过程与辐射通道、电子条件、过程适用域与不确定度记录、守恒/残差审计、仪器计数平衡和数组 SHA-256；`validate_coupled_cr_forward_artifact` 校验架构状态、哈希、形状、有限性与非负性。归档明确标记 `scientific_validation="not_validated"`、`production_model_release="not_released"`。

## 5. 合成数学验证

`tests/test_v011a_adf_intake.py`（13 项）与 `tests/test_v011a_coupled_cr_engine.py`（8 项）全部为原创合成夹具，覆盖：

| 验收项 | 合成验证内容 |
|---|---|
| R1 单温度点与下游范围 | ADF07 单点解析、适配器转换、精确温度接受、邻近温度拒绝不无依据外推 |
| R2 数值格式与边界 | 粘连/非法 token、溢出/下溢、缺失字段、截断固定列/结束标记、单点与多温度严格递增 |
| R3 转换单位/方向/形状 | ADF04 K→eV 与下→上激发方向；ADF07 eV 与 cm³/s→m³/s；ADF11 log10→线性、温外密内行主序、有效系数被基元求解器拒绝 |
| 二能级解析模型 | 稳态 [2.5, 7.5]、半衰期 [6.25, 3.75]、长时趋向稳态、过程/辐射元数据记录 |
| 多能级辐射级联 | 三能级解析指数解与旁观元素库存守恒 |
| 双/三电荷态网络 | 三电荷态链式二体/三体平衡 [4.8, 2.4, 1.8]、准中性诊断 6.0、瞬态守恒 |
| 23 态合成网络 | Ar I 15 态 + Ar II 8 态、激发/退激发/辐射/电离/复合/三体、稳态残差 < 10⁻⁹、瞬态长时一致、非负与元素守恒 |
| 多时段温密驱动 | 两时段不同温度/密度解析推进、与稳态长时间极限一致 |
| 完整闭环与归档 | JSON 读取→转换/网络→布居→谱线→仪器计数→NPZ/清单→校验；稳态与多时段瞬态；防覆盖与篡改检测；外部合成来源拒绝 |
| 开放边界与审查修复 | 开放边界管线稳态 [3, 3] 与源/损失清单记录；独立只读审查发现的小写 `d/e` 零值 token 误判已修复并补回归测试 |

局部验证命令与结果（代码提交 `b6b640c`；固定最终提交为本次验收记录提交）：

- `pytest tests/test_v011a_adf_intake.py tests/test_v011a_coupled_cr_engine.py -q`：**21 passed**。
- 相关回归（V0.10-F 解析/适配/元数据/准入、V0.10-E 原子动力学、既有正演管道）：**132 passed / 1 skipped / 1 warning**（Windows 符号链接权限跳过 1 项；本机含本地数据，raw/report 标记用例实际执行）。
- 带覆盖率回归：**404 passed / 1 skipped / 1 warning**；19 项架构守卫 **failed: 0**（已还原 `docs/reports/` 并删除临时 `v011a-coverage.json`）。
- `python -m mypy src backend`：**491 files** 通过；`ruff check .` 通过；`python -m scripts.audit_package_imports --check` 通过（491 模块、127 包边、L0–L6 边界通过）；OpenAPI 一致、教材通过、正演重放通过；前端 23 tests、lint 0/0、build、Chromium E2E 7 passed；全量 CI 等效本地测试（代码提交 `b6b640c`）：**3665 passed / 38 skipped / 378 deselected / 6 warnings**（17m24s）。PR #42 CI run 50646310994 全绿（frontend 46s、quality (3.12) 18m36s、quality (3.13) 15m42s；full 在 PR 跳过）；固定最终提交 `0099b2b` 合入 `main`（merge commit `0df10be`）；全新只读复审固定提交 `0099b2b` 无 Critical/Required。
- `contract_v2.py` blob 保持 `7a450905fba892d1a7f920458a69256384c46160`。
- 独立只读子代理审查（工作树 diff）发现 1 项 Required（小写 `d/e` 指数零值 token 被误判下溢）并已在 `b6b640c` 前修复；开放边界源/损失清单、缺失字段测试、ADF04 单点策略说明等建议已处置或记录；剩余真实数据/外部实验验证仍属后续范围。

## 6. 科学假设与待审批事项

1. **K→eV 单位换算**：ADF04 温度采用精确 SI 玻尔兹曼常数除以元电荷（`scipy.constants`，CODATA 派生值），仅作单位换算；必须由独立审查确认该约定与未来真实 ADF04 表格温度定义一致。
2. **有效碰撞强度保持原语义**：ADF04 的 `Upsilon` 仅作为 `effective_collision_strength` 保存；若需转换为 Maxwellian 热速率，须提交独立物理公式、详细平衡与验证方案，经负责人批准后再实现。
3. **ADF11 有效系数边界**：仅线性化 log10 表并保持 `effective_cr_rate`，用于独立电荷态对照；不得拆解为逐态过程或与逐态 RR/DR/TBR 相加。真实文件单位、版本、亚稳分组与文件尾注需许可后核对。
4. **求解器默认假设**：固定电子温度/密度 Maxwellian 浴；线性温度插值且不允许外推；无电子能量自洽反馈、辐射俘获、输运或壁过程；开放边界仅显式线性源/损失；三体复合按 m⁶/s 乘电子密度平方。任意新增物理公式/默认假设须按 `AGENTS.md` 先提交科学依据与独立验证方案。
5. **合成光谱与仪器**：谱线为光学薄发射，合成零光学厚度只表示软件测试默认，不表示真实吸收可忽略；通用硅阵列仪器模型是仿真假设，不是设备标定；不得据此宣称实验验证或生产放行。
6. **数据与授权**：待授权外部数据不得进入仓库、CI、云端或生产流水线；真实数据接入须走本地 `kinetic-admission/1` 回执、显式端点映射与科学复核；缺失必需通道保持阻塞，不置零通过。

## 7. V0.11-B 开发计划

- **B1 独立审查与固定提交验收**：对 V0.11-A 固定提交进行全新只读复审，修复 Critical/Required 后再授权推送、PR 与全量 CI。
- **B2 真实数据适配与转换验证**：在书面许可与本地回执到位后，按逐文件清单核对真实 ADF04/07/11 差异、单位/版本、亚稳分组、级联/末端通道与端点映射；扩展适配器并做独立数值对照（不改变本轮通用求解器契约）。
- **B3 求解器能力扩展（需科学审批）**：评估非 Maxwellian EEDF、电子密度/能量自洽准中性非线性反馈、辐射俘获/光学厚度生成、稀疏刚性求解器与自适应时间步；先提交方程、适用域与验证方案，再获批准实现。
- **B4 不确定度传播与灵敏度**：在保留过程级 `uncertainty`/`applicability` 元数据的基础上，评估蒙特卡洛/灵敏度分析及适用域边界审计。
- **B5 真实科学验证（E4–E6）**：标定仪器与绝对辐射响应、独立诊断/实验对照、跨条件复现；之后才讨论层 D 生产模型放行与前端/工作台入口接入。
- **B6 交接建议**：任务与起始提交｜V0.11-A 固定提交独立只读复审，起点本分支最终提交；智能体或平台｜Codex Desktop（备选 DeepSeek · `deepseek-v4-pro` · Thinking 或 Antigravity，账号可用性待核实）；模式与推理档｜独立只读审查（新会话）或授权工作站可写实施、`high`；理由｜格式/单位/物理边界与数据授权需与实现分离；交付与验收｜固定提交无未闭环 Critical/Required，全量 CI 通过，真实数据仍受许可与科学准入约束，层 D 保持 `BLOCKED`。

## 8. 合并收口（2026-12-21）

经负责人授权，[PR #42](https://github.com/linkeyFuns/ArSpecTwin/pull/42) 已合入 `main`（merge commit `0df10be`，包含代码提交 `b6b640c` 与验收记录 `0099b2b`；远端源分支已自动删除）。

- 合并前 CI run 50646310994 全绿：`frontend` pass（46s）、`quality (3.12)` pass（18m36s）、`quality (3.13)` pass（15m42s）；`full` 在 PR 事件跳过。
- 合并后 push CI run 50648392548：success（frontend、quality 3.12、quality 3.13 pass，full skipped）。
- 本地全量 CI 等效测试（`b6b640c`）：**3665 passed / 38 skipped / 378 deselected / 6 warnings**（17m24s）；新增测试 21 passed；相关回归 132 passed / 1 skipped；覆盖率回归 404 passed / 1 skipped；19 项架构守卫 failed: 0；Ruff、mypy 491、OpenAPI、导入边界、教材、正演重放、前端 23 tests/lint/build/E2E 7 通过。
- 全新只读复审固定提交 `0099b2b`：无 Critical/Required；非阻塞建议（归档附加字段校验、共享过程记录说明、既有 `adf11_effective_process` 直调溢出包装）留待后续。
- 冻结 `contract_v2.py` blob `7a450905fba892d1a7f920458a69256384c46160` 未变；未创建标签或发布；层 D 仍 `BLOCKED`、`m2_eedf` 仍 `unreviewed`、`EXP-AR-v1.0.0` 仍 `PAUSED / BLOCKED`、`AR_COUPLED_CR_READINESS` 仍 `blocked`。
- 回滚：按 PR #42 合并提交或 `b6b640c`/`0099b2b` 独立撤销。

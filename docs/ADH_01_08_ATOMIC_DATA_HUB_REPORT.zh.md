# Atomic Data Hub v1.0（ADH-01—08）实施与验收报告

日期：2026-12-24。分支：`codex/ar-cr-full-v1-research`。权威本地运行：`ca800225ad2b`（`outputs/akd01-akd07/runs/adh-ca800225ad2b/`，不入库）。跟踪摘要：[ADH_01_08_ATOMIC_DATA_HUB_SUMMARY.json](ADH_01_08_ATOMIC_DATA_HUB_SUMMARY.json)；跟踪目录快照：[ADH_ATOMIC_DATA_CATALOG_SNAPSHOT.json](ADH_ATOMIC_DATA_CATALOG_SNAPSHOT.json)。全部为研究级数据链路，`production_admission=false`；未修改生产/冻结契约，未移动或重命名既有冻结产物；独立审查 pending。

## 1. 目标与统一使用入口

本轮交付轻量 Atomic Data Hub v1.0，服务于 Ar I / Ar II CR 研究闭环：CR 数据需求 → 缺口识别 → 数据检索/FAC 理论计算 → 归一化 → 科学质量门 → 数据集装配 → CR 求解 → 新缺口识别。范围限定 Ar I / Ar II，Ar III 仅作闭电荷交换边界；未扩展到高价离子光谱、ML、反演或仪器模型；未引入并行求解器或第二个原子数据系统。

统一入口：

- 模块入口：`PYTHONPATH=. .venv/Scripts/python.exe -m arspectwin.atomic.data_hub <command>`（位于 [workbench.py](../src/arspectwin/atomic/data_hub/workbench.py) 与 [__main__.py](../src/arspectwin/atomic/data_hub/__main__.py)）。
- 验收运行器：[scripts/run_adh01_08_atomic_data_hub.py](../scripts/run_adh01_08_atomic_data_hub.py)。
- 本地可查询目录：`data/catalog/atomic_data_hub_catalog.json`（159 KB，仅元数据、路径、哈希、计数、单位与质量状态；本地运行产物，不是受限原始数据副本）。
- 跟踪元数据快照：[docs/ADH_ATOMIC_DATA_CATALOG_SNAPSHOT.json](ADH_ATOMIC_DATA_CATALOG_SNAPSHOT.json)（55 KB，仅元数据，无原始/受限数值）。

### 1.1 模块责任图（ADH-01）

| Hub 模块 | 文件 | 责任 | 复用的既有能力 |
|---|---|---|---|
| Source Registry | [registry.py](../src/arspectwin/atomic/data_hub/registry.py) | 注册 17 个既有资产 + FAC/派生/基线资产；校验文件身份与 SHA-256；按 species/process/source/quality/layer/category 查询；缺失/冲突显式报告 | `docs/AKD_LOCAL_DATA_INTAKE_INDEX.json`、`data/manifests/*.yaml` |
| Data Adapter / Models | [adapters.py](../src/arspectwin/atomic/data_hub/adapters.py)、[models.py](../src/arspectwin/atomic/data_hub/models.py) | 统一 Atomic Level、Radiative Transition、Cross Section、Collision Strength、Rate Coefficient、Recombination、Effective Coefficient 模型；保留源单位/换算/网格/映射状态；多候选不覆盖；ADF11 有效系数只标记 effective_only | `arspectwin.atomic.{nist,lxcat,adf_parsers}`、既有研究版 ADF04/ADF11 解析器、FAC ASCII 解析 |
| Atomic Catalog | [catalog.py](../src/arspectwin/atomic/data_hub/catalog.py) | JSON 元数据目录；按物种、过程、来源、质量状态、层级、类别查询；保存质量报告与适配器摘要 | 既有 AKD-12 派生表与元数据索引 |
| Compute Backend（FAC） | [fac_backend.py](../src/arspectwin/atomic/data_hub/fac_backend.py) | 受控任务配置与指纹、环境检查、模板化输入生成、相同配置复用/新配置新目录、真实 WSL FAC 执行、退出码/文件完整性/解析、状态/取消、existing_import 模式；不执行任意 shell 文本 | 外部 WSL2 `~/akd-fac` 的 FAC 1.1.5/pfac；既有 AKD-18/33 配置 |
| Quality Gate | [quality.py](../src/arspectwin/atomic/data_hub/quality.py) | 独立检查文件完整性/可溯源、单位与量纲、网格严格递增/有限/非负、过程方向/阈值、有效系数隔离、映射状态、适用域；质量状态与许可/再分发、生产准入分别记录 | 既有 A/B/C 证据等级、许可分类 |
| Gap Analyzer | [gaps.py](../src/arspectwin/atomic/data_hub/gaps.py) | 固定优先级 P0/P1 缺口矩阵、替代方案、影响指标、可重算性与受控 FAC 任务配置；不生成任意参数化速率；记录 DR 等不支持能力 | AKD-39—56 缺口与闭合证据 |
| Dataset Builder | [dataset_builder.py](../src/arspectwin/atomic/data_hub/dataset_builder.py) | strict / research_scenario 双模式装配；冻结资产版本与哈希；记录缺失/冲突/理由；复用 `AtomicKineticDataset`、`RateProcess`、`assemble_rate_matrix`、`solve_population` | AKD-23 53 态 `AtomicKineticDataset` 与 AKD-19 求解器契约 |
| Data Workbench | [workbench.py](../src/arspectwin/atomic/data_hub/workbench.py) | 轻量 Python/CLI 门面：inventory / catalog / quality / gaps / fac-env / fac-run / fac-status / fac-cancel | 上述模块 |

迁移策略：原文件位置与内容保持不变；Registry 只引用路径与哈希；原始/受限数据不复制进入目录或仓库；目录中不放受限数值；既有 53 态基线文件仍为 read-only 研究基线。本轮未改写任何既有物理结果或冻结契约。

## 2. 资产目录与质量门（ADH-02/03/05）

目录共 24 条记录：17 个既有 intake 资产 + 5 个既有 FAC/派生/CR 基线资产 + 2 个本轮新受控 FAC 候选（链 B、链 C）。全部 24 条文件存在检查通过（`missing_files=[]`）。分层：`raw_source=8`、`theory_raw=4`、`normalized_candidate=11`、`frozen_cr_dataset=1`。质量状态：`research_usable=7`、`pending_verification=16`、`rejected_conflict=1`。所有记录 `production_admission=false`；许可/再分发状态与科学准入分开记录。

查询示例结果（实际 catalog 查询）：`species=ArII` 20 条；`process=recombination` 5 条；`process=ionization` 13 条；`source=NIST` 5 条；`quality_state=research_usable` 7 条；`layer=frozen_cr_dataset` 1 条；`category=cross_section` 3 条；`category=effective_coefficient` 2 条。

适配器归一化覆盖：NIST ASD 3 个 TSV；LXCat Puech/NGFSRDW；ADF04 cllike/ssh42/ssh42_ar2（保留逐态 index、不推断 J 分裂或 NIST 映射）；ADF07 dere07/szd97/ca09（cm³/s→m³/s，因子 $10^{-6}$；温度原生 eV）；ADF11 SCD/ACD（log10 有效系数，`effective_only=true`，禁止拆为逐态过程）；NIFS 光吸收（Mb→m²，因子 $10^{-22}$）；已有 FAC ASCII；派生 JSON/CSV 摘要。

质量门显式发现：`lxcat_4s_mixing` 的 `lxcat_ngfsrdw_4s_mixing_1s3_20261203.txt` 能量网格非严格递增，被严格 LXCat 解析器拒绝，状态为 `rejected_conflict`；原始文件保留、未静默修复、未伪造替代值。其余已解析资产所有 error 级检查通过；映射/适用域以 warning 级提示，未自动提升为 formal admission。

## 3. 缺口矩阵（ADH-06）

固定优先级、影响指标与替代方案见 `adh06_gap_matrix.csv` / `adh06_gap_analysis.json`：

| 缺口 ID | 优先级 | 状态 | 核心问题 | 受控理论/替代路径 |
|---|---|---|---|---|
| GAP-P0-RECOMB-AR2-AR1 | P0 | OPEN_BLOCKER | 缺低电荷态分辨 Ar II→Ar I RR/DR/级联；ATM-01 C 级假设与 ADF11 ACD stage1 相差约 41 倍；双轨分数差一个量级 | FAC RR 试点；ADF11 有效双轨；NIFS Milne 代理；持续寻找态分辨数据；DR/级联显式记录为不支持 |
| GAP-P0-AR2-4D4F-IONIZATION | P0 | PARTIAL_OPEN | Ar II 4D/4F 占 Ar II 电离通量约 82.4%；FAC/ADF07 2 eV 比 0.569–0.611，1–4.5 eV 形状比 0.265–1.743；绝对单位/映射未批准 | 生成受控 FAC `excitation_ionization` 任务（链 B 已执行） |
| GAP-P0-AR1-4S4P-IONIZATION | P0 | PARTIAL_OPEN | FAC 校准与 profile C 相差约 66–146 倍；高亚稳态布居下贡献可升至 5.7%/37.9%/85.9% | 预生成受控 FAC Ar I 4s/4p 配置（本轮未执行，不伪造） |
| GAP-P1-AR2-487P99 | P1 | PARTIAL_PENDING_MANUAL_APPROVAL | 487.99 nm air↔488.1226 nm vacuum 需 4p 2D*5/2 候选 `ArII:T34`；ADF 重复 index35/49 需人工批准 | 保留 54 态情景（488.12/480.74≈0.409）；生成 FAC Ar II 4p 配置 |
| GAP-P1-NO-A-MAPPING-CONFLICTS | P1 | OPEN_EXPLICIT_MISSING | 40 对无 A、40 对 ADF/NIST 能量次序冲突 | 保留显式缺失/冲突；逐项人工仲裁；不零填充/不按最近能量猜测 |

缺口分析器明确不生成任意参数化速率；`unsupported_capabilities` 记录当前 FAC 运行环境没有 `DRTable`，因此 DR/级联未实现且不伪造输出。

## 4. 数据集装配与基线复现（ADH-07；链 A）

`strict` 模式对既有 53 态研究基线返回拒绝：原因是 NIST/LXCat 资产仍需验证、ADF04/ADF07 等为候选层、FAC 理论候选未批准，以及 5 项显式缺失/冲突（LXCat 非单调网格、40 对无 A、40 对能量次序冲突、复合阻断、4D/4F 理论离散）。`research_scenario` 模式按显式假设生成版本化清单，冻结 13 个选定资产的路径/SHA-256 与数据集校验和；清单与严格拒绝理由保存在 `adh07_chain_a_dataset_manifest.json` 与 `adh07_chain_a_strict_decision.json`。

基线复现使用既有 `AtomicKineticDataset` 构造器生成 53 态数据集：53 levels、122 radiative transitions、1368 kinetic processes（合计 1490，与原基线一致）；`effective_coefficients_mixed_with_explicit=false`。经 `arspectwin.kinetics.atomic_dataset_solver.solve_atomic_kinetic_dataset`（复用 `RateProcess`/`assemble_rate_matrix`/`solve_population`；避免 atomic 层向上依赖 kinetics）在参考条件（ $T_{\mathrm{e}}=2\ \mathrm{eV}$、 $n_{\mathrm{e}}=10^{17}\ \mathrm{m^{-3}}$、总氩 $10^{18}\ \mathrm{m^{-3}}$ ）求解，与旧 AKD-19 求解器逐态比较：

- 最大布居相对差 `5.61e-10`；最大离子分数差 `2.35e-11`；相对残差 `3.05e-20`；全部布居有限非负。
- 离子分数：Ar I `0.3470909321`、Ar II `0.6111119232`、Ar III `0.0417971447`（与旧模型及统一模型一致，统一模型最大分数差 `1.11e-16`）。
- 300–900 nm 可见线 98 条；Ar II 480.74/434.93 nm 线比 `0.55642`；0.1 nm FWHM 合成谱积分 `0.011940007` 对比解析线和 `0.011940013 W m^-2 sr^-1`，相对差 `4.77e-7`。
- 结论：物理输入未改变，基线稳态与合成谱可复现；数值差仅来自矩阵装配浮点舍入。

## 5. 受控 FAC 后端与链 B/链 C 实测

### 5.1 FAC 后端与环境核验（ADH-04）

- 外部 WSL 环境检查成功：FAC/pfac 版本 `1.1.5`，`has_RRTable=true`、`has_DRTable=false`。
- 后端只由白名单模板生成脚本；组名/配置/任务 ID 严格正则校验，拒绝 shell 注入字符；不接收来自目录/UI 的任意命令；工作目录由任务 ID 与配置指纹确定，相同配置复用、新配置新目录；失败/超时/取消/缺失输出均记录原因且不伪造文件。
- 解析核验：`.lev` 检查 index/config/2J/energy 有限且唯一；`.cir` 检查块阈值、网格行、有限/非负（列绝对单位仍未批准）；`.rr` 按 FAC `RR_RECORD` 与 `PrintRRTable` 列解析，截面列按 `AREA_AU20`（ $10^{-20}\ \mathrm{cm^2}=10^{-24}\ \mathrm{m^2}$ ）换算为 m²，并对温度网格做 Maxwell 平均，禁止低能外推。

### 5.2 链 B：Ar II 4D/4F 真实 FAC → 解析/映射 → 候选入库 → CR 情景

- 任务：`adh_gap_ar2_4d4f_ci`（Ar II 7 组 + Ar III 边界，8 个温度点 1.0–4.5 eV），真实 WSL FAC 执行，退出码 0，产物位于 `outputs/adh01-08/fac/adh_gap_ar2_4d4f_ci_51886a3b07ca/`（本轮强制重跑，`cached_reuse=false`）。
- 结构核验：121 levels，与既有 AKD-33 同配置输出结构完全一致（121/121 indices、configuration/2J/parity 一致，最大能量差 `1.0e-7 eV`）。
- 速率核验：504 个 `.cir` block 全部匹配既有 AKD-33 block；全部有限、非负；最大相对差 `1.96e-4`（来自 FAC 打印精度/优化细微差异），确认可重复生成；绝对 `.cir` 速率单位仍标记未批准。
- 状态映射：沿用 AKD-42 的 8 个 Ar II 4D/4F 态 config+2J 近能级交叉核验表（`adh_chain_b_state_mapping_verification.csv`），明确为“非身份批准”；未做静默最近能量映射。
- 候选入库：`fac_adh_chain_b_ar2_4d4f_ionization` 以 `theory_raw` 入库，质量状态 `pending_verification`、等级 `C_candidate`、`production_admission=false`；原始输出分段保留在本地，预览表与目录条目仅作研究候选。
- CR 情景比较：用新 `cir` 按 ADF07 基态校准并替换 4D/4F 总电离（配对 TBR 同步重建），2 eV 结果：Ar I/II/III 从基线 `0.34709/0.61111/0.04180` 变为 `0.35104/0.61807/0.03088`；与既有 AKD-43 FAC 4D/4F 情景最大分数差 `4.24e-9`；480.74/434.93 线比 `0.55642 → 0.55641`。说明新候选已实际进入统一 CR 方程并得到可复现情景结果，但绝对速率未被批准，基线保持不变。

### 5.3 链 C：Ar II→Ar I 复合缺口真实 FAC RR 试点与独立有效参考比较

- 任务：`adh_gap_ar2_rr_ar1`（Ar I 3p6 + 3p5 4s 束缚态，Ar II 3p5 复合离子，RRTable），真实 WSL 执行，退出码 0，产物位于 `outputs/adh01-08/fac/adh_gap_ar2_rr_ar1_c4cedc488d4c/`（`cached_reuse=false`）。
- 解析结果：8 个 RR block（Ar I 4s 6 条 + 3p6 基态 2 条），电子能量网格 0.19779–116.93 eV，全部有限非负；打印截面单位换算由 FAC 手册/`PrintRRTable`/`AREA_AU20` 核验。
- 2 eV Maxwell 平均 RR 系数：按 Ar II 上态精细简并度加权为 `2.1955e-19 m^3/s`；其中 Ar I 基态通道块和 `4.4007e-19`（两上态求和）、4s 通道块和 `4.6158e-22`。
- 独立有效参考：ADF11 ACD stage1 在 2 eV、 $10^{17}\ \mathrm{m^{-3}}$ 为 `6.7991e-20 m^3/s`；FAC RR 为其 `3.23×`；NIFS Milne 总通道代理区间 `[1.9594e-20, 3.9188e-20] m^3/s`，FAC RR 为其 `5.60–11.21×`。
- 失败/未闭合原因已显式记录：FAC 当前不支持 DR/级联（无 `DRTable`）；仅包含 Ar I 基态+4s，缺少更高束缚态与级联；FAC 结构基态通道阈值 `14.525/14.707 eV` 低于 NIST 电离阈值 `15.7596 eV`，绝对能量偏移/映射未批准；Maxwell 积分被截断在打印能量网格低端且不外推；ADF11/NIFS 参考定义与覆盖范围不同，不能据此宣称态分辨复合已验证。
- 候选入库：`fac_adh_chain_c_ar2_rr_ar1` 以 `theory_raw`、`pending_verification`、`C_candidate` 入库，`production_admission=false`；缺口状态保持 `OPEN_BLOCKER_REMAINS_PARTIAL_PILOT_ONLY`。本轮通过同一 Hub 完成了缺口、真实理论计算、证据、限制与失败原因的闭环记录。

## 6. 验收总结与未闭合风险

- **已通过**：统一入口/模块责任图；24 条可查询资产目录与跟踪元数据快照；统一归一化模型与适配器；严格/研究双模式数据集清单；53 态基线物理输入不变复现（稳态与光谱）；受控 FAC 任务后端与真实执行记录（链 B、链 C）；真实 FAC→解析/单位与映射核验→研究候选入库→CR 情景（链 B）；RR 试点→独立有效参考比较与明确失败原因（链 C）；质量门状态与许可分离。
- **未闭合**：数据闭环仍 NOT CLOSED——低电荷态分辨 Ar II→Ar I RR/DR/级联缺失，FAC RR 试点不完整；Ar II 4D/4F 与 Ar I 4s/4p 绝对电离数据未批准；ADF/NIST 无 A 与能级次序冲突仍需人工仲裁；无 E4–E6 实验验证；无生产准入。
- **独立审查**：OPEN_PENDING。脚本不会自动将资产或本轮工作标记为 reviewed；独立只读审查须绑定实际提交与运行 ID。

## 7. 复现命令

```bash
cd /d/Dev/Projects/ArSpecTwin
PYTHONPATH=. .venv/Scripts/python.exe scripts/run_adh01_08_atomic_data_hub.py --run-id <12位hex> [--force-fac]
PYTHONPATH=. .venv/Scripts/python.exe -m arspectwin.atomic.data_hub inventory
PYTHONPATH=. .venv/Scripts/python.exe -m arspectwin.atomic.data_hub catalog --action query --species ArII
PYTHONPATH=. .venv/Scripts/python.exe -m arspectwin.atomic.data_hub quality
PYTHONPATH=. .venv/Scripts/python.exe -m arspectwin.atomic.data_hub gaps
PYTHONPATH=. .venv/Scripts/python.exe -m arspectwin.atomic.data_hub fac-env
.venv/Scripts/python.exe -m pytest tests/test_adh_atomic_data_hub.py tests/test_akd47_56_unified_closure.py -q
.venv/Scripts/python.exe -m ruff check src/arspectwin/atomic/data_hub scripts/run_adh01_08_atomic_data_hub.py tests/test_adh_atomic_data_hub.py
.venv/Scripts/python.exe -m mypy src/arspectwin/atomic/data_hub
.venv/Scripts/python.exe docs/textbook/verify_textbook.py
```

本地运行数据与原始/理论大文件保留在 `outputs/adh01-08/fac/...` 与运行目录；仓库跟踪内容仅为代码、测试与小型元数据/结论摘要。

## 8. 后续 ADH-09：Ar I 4s/4p P0 缺口受控 FAC 跟验收

本轮在 ADH-01—08 完成后继续执行缺口矩阵中预生成但尚未运行的 Ar I 4s/4p 任务（run `2fa85ef3cacc`，`outputs/akd01-akd07/runs/adh09-2fa85ef3cacc/`；脚本 [run_adh09_ar1_4s4p_fac_followup.py](../scripts/run_adh09_ar1_4s4p_fac_followup.py)，跟踪摘要 [ADH_09_AR1_4S4P_FAC_FOLLOWUP_SUMMARY.json](ADH_09_AR1_4S4P_FAC_FOLLOWUP_SUMMARY.json)）。仍为研究级、`production_admission=false`，基线 53 态未改写。

- 任务 `adh_gap_ar1_4s4p_ci`（Ar I 7 组中仅 g/4s/4p + Ar II 离子边界，17 levels，8 个温度点 1.0–4.5 eV）真实 WSL FAC 执行，退出码 0、`cached_reuse=false`；产物位于 `outputs/adh01-08/fac/adh_gap_ar1_4s4p_ci_a667ef008b5a/`，17 levels、27 个 `.cir` rate blocks，全部有限非负。
- 状态映射：显式 config+2J/core 映射得到 Ar I 4s 四个目标态 `ArI:T02/T03/T04/T05`；Ar I 4p 目标映射仍未解决，仅保留在原始 FAC 候选文件中，不进入情景。
- 与既有 AKD-33 Ar I large 输出（55 levels）核对：17 个共同 level key，最大能量差 `0.1755 eV`；按态键匹配 27 个共同 rate blocks，速率相对差中位 `15.94%`、最大 `24.68`（较小组态空间的结构截断差异，未宣称逐字节复现；绝对 `.cir` 单位仍未批准）。
- 校准 Ar I 4s：沿用 AKD-39 的 ADF07 `dere07` 基态逐 Te 校准约定，新任务 FAC 校准/基线 profile C 速率比范围为 `56.85–132.02`（既有 AKD-39 larger 配置为 `65.9–146.5`）。
- CR 情景（替换 Ar I 4s 总电离并保持分支比例、同步重建配对 TBR）：2 eV 下 Ar I/II/III 分数由 `0.34709/0.61111/0.04180` 变为 `0.34592/0.61220/0.04187`，最大分数变化 `1.166e-3`；Ar II 480.74/434.93 线比不变（差 `<1e-10`，共享下态）；Ar I 811.75/750.59 线比 `1.54567 → 1.54349`（约 `-0.14%`）。1.0/1.5/2.5 eV 最大分数变化分别为 `9.71e-7`、`2.68e-4`、`1.53e-4`。结果与“参考 ne 下 4s 布居低、绝对影响小；高亚稳态工况才是主要风险”的既有判断一致。
- 候选入库：`fac_adh_ar1_4s4p_ionization` 以 `theory_raw`、`pending_verification`、`C_candidate` 入库；目录更新为 25 条（`docs/ADH_ATOMIC_DATA_CATALOG_SNAPSHOT.json` 同步）；`GAP-P0-AR1-4S4P-IONIZATION` 仍为 `PARTIAL_OPEN`，4p 映射、绝对单位/独立理论验证和亚稳态输运模型仍待补全。

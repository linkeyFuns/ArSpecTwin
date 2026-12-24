# AKD-01—AKD-07 原子动力学数据闭环专项报告

日期：2026-12-24。分支：`codex/akd01-akd07-atomic-data-closure`，起点 `main@5ee3493`。所有新增计算均为研究隔离，未修改生产求解器、物理公式、权威速率、统计门禁或冻结契约（`src/arspectwin/spectra/contract_v2.py` blob 保持 `7a450905fba892d1a7f920458a69256384c46160`）。

## 1. 结果摘要

本轮完成了从数据需求矩阵、全球公开来源检索、文献与作者数据请求草稿、独立 FAC 理论计算到新数据驱动 Ar I CR 候选模型实际计算与验收的闭环；**没有以文件数量或能级数量替代研究能力验收**。

- **已有 54 对公开 Ar I 碰撞通道核验结论**：本地 LXCat Puech（14 条基态激发）与 NGFSRDW/4s-mixing（34 条逐级 + 6 条 4s 混合）共 54 对、108 条正逆 Maxwellian 速率通道可依法用于**本地科研研究**；原始文件 SHA-256 已绑定，许可为禁止再分发/商用，NGFSRDW 仍为 `unreviewed`，人工科学复核未授予，故**不能**直接作为生产准入动力学，但可作为独立研究候选与论文补充证据。
- **OPEN-ADAS 个人科研本地下载已完成并登记**：按负责人明确授权，以个人科研使用条款本地下载 5 个 Ar II/Ar III 候选文件（ADF04 激发 2 个、ADF07 Ar II→Ar III 电离 1 个、ADF11 SCD/ACD 有效系数 2 个，合计 19,295,498 bytes），SHA-256 与授权范围记录于本地清单 `data/manifests/open_adas_personal_research_20261224.yaml` 和 `docs/AKD_OPEN_ADAS_PERSONAL_USE_RECORD.json`；原始文件仅留在已忽略的 `data/raw/open_adas/`，未入库、未再分发、未做生产准入。现有解析器可解析 ADF07 的 3 条初始电荷态反应；ADF04 高级/母项表头与 ADF11 resolved/metastable 格式尚不支持，均标为人工科学审查待办。
- **新数据驱动 Ar I 15 态 CR 候选模型已实际建立并计算**：使用现有 `AtomicSnapshot` / `AtomicKineticDataset` / `KineticProcess` / `KineticAdmissionManifest` 契约，生成 15 态、31 条辐射/逃逸跃迁、108 条 Maxwellian 碰撞过程（54 对）的研究数据集（外部来源、`admitted_for_production=false`），SHA-256 为 `d9a76b9c3aab777eb15b8ecf84a55ea65347a67c2f362bac07773f6668ef26ca`。
- **独立数值验证通过**：用现有 `RateProcess` / `assemble_rate_matrix` / `solve_population` 求解新数据集，在 Te=1.0–4.5 eV 与现有 M2 公开 15 态引擎逐温度比较，最大布居相对差 `4.80e-15`、最大谱线辐射率相对差 `4.69e-15`；表明规范化数据融合没有改变现有 M2 公共数据物理结果。
- **与原参数化 23 态基线对照**：数据驱动 15 态模型与原 23 态参数化模型均在 Te=1–4.5 eV 求解；29 条共同非逃逸 Ar I 跃迁辐射率比（数据驱动/原基线）中位随温度从 0.116 增至 1.905，表明绝对强度高度依赖速率来源和模型拓扑；原基线 Ar II 分数为 1.6e-5–0.925，但该 Ar II 部分仅来自参数化合成假设，新公开候选为中性 15 态，明确不支持 Ar II 可见线与电荷分布。
- **条件数与不确定度**：参考 Te=2 eV、ne=1e17 m^-3 时，29 条数据驱动非逃逸 Ar I 线的局部 log 线辐射率 Jacobian 秩 2、条件数 `119.7`；在完全相同的 29 条基线非逃逸跃迁集合上原 23 态参数化模型为 `628.2`（已校验两侧谱线集合一致）。局部条件数改善不代表跨模型偏差消失，仍需独立实验验证。
- **EEDF 扩展与瞬态**：使用现有 M2 54 通道公共数据截面计算 Druyvesteyn（同平均能量 3 eV）相对 Maxwellian（Te=2 eV）的谱线辐射率中位比为 `0.00262`（布居中位比 `0.00368`），与分布尾部变弱一致；仅在公共截面覆盖及 `zero_onset` 声明域内有效。新数据集在参考条件下用现有矩阵与 `expm` 做代表性瞬态弛豫，1 ms 时与稳态相对差 `9.16e-13`，无非负性问题。
- **仪器观测/合成反演**：使用现有通用 128 像素仪器模型（650–950 nm、FWHM 0.15 nm、1 s、暗计数 0.2 cps、读出噪声 2 counts、坏点 5/17）由新数据驱动模型生成合成像素观测；WLS 反演收敛（23 次评估），Te=2 eV→1.867 eV（相对误差 6.6%，通过 10% 目标），ne=1e17→1.433e17 m^-3（相对误差 43.3%，**未达到 25% 目标**），峰值预期 SNR 16.9。该结果只说明合成链路可运行，不构成真实仪器或实验验证。
- **FAC 独立理论计算已实际完成初始 Ar II 运行**：在独立 WSL2 环境中编译公开 FAC 1.1.5（GPL-3.0，独立执行、未链接项目核心），完成 Ar II 两套配置空间能级/跃迁/电子碰撞激发和 Ar II→Ar III 电离初始表；小配置 59 能级、大配置 116 能级；仅匹配 configuration+2J+FAC 母项 tail 均唯一的共同态（39 个，排除 9+13 个 duplicate state keys），能量差中位 0.076 eV、最大 0.747 eV（索引配对仅作非物理参照：中位 0.188 eV、最大 0.530 eV，不构成上界）；前 20 能级按 2J/宇称匹配且要求唯一未重复目标时，仅 3/20 在 0.05 eV、6/20 在 0.2 eV 内（6 行因最近目标重复不计唯一匹配），说明 FAC 结构与 NIST 仍存在较大配置/身份映射缺口；用户网格上的激发/电离表值有限非负。pfac 已生成 MaxwellRate 表（FAC 列：cs 积分与 rate 列，**cs 不等于有效碰撞强度 Υ**）；在唯一 (configuration, 2J, tail) 态匹配下 114 条中 74 条跃迁可唯一匹配（40 条因重复/未匹配态跳过）、592 点，rate 列相对差中位 24.21%、最大约 1303%，cs 积分相对差中位 19.39%、最大约 1556.5%，配置尚未收敛；速率绝对单位、独立能量网格收敛、近阈共振与详细平衡仍未完成，因此全部 FAC 数据只作为**未验证理论候选**，未用于生产模型。

## 2. 正式产物与权威运行

| 产物 | 本地路径 / run | 说明 |
|---|---|---|
| 需求/缺口矩阵与来源清单 | `outputs/akd01-akd07/runs/akd0103-f6a7b8c9d0e1/` | `atomic_data_gap_matrix.csv` 252 行（修正 Ar II/地面电离分类及 capability 前缀标注）、`source_catalog.json`、`state_mapping.csv`、`process_coverage.csv`（25 类、阻塞计数）、`data_quality_report.json`、`source_conflict_report.csv`、`model_applicability.yaml`、作者申请草稿 |
| 数据驱动候选与验证包 | `outputs/akd01-akd07/runs/akd0407-b8c9d0e1f2a3/` | 含全部上述验收文件、`akd05_data_driven_ar_i_15state.json`、schema-only 准入草稿、`benchmark_results/`、`summary.json`、`reproducible_calculation_manifest.json`、`artifact_verification.json`（写出后 23 个文件哈希全部一致） |
| FAC 输出与解析摘要 | `outputs/akd01-akd07/fac/` 与 `outputs/akd01-akd07/fac/pfac/` | FAC `.lev/.ce/.ci/.tr`、pfac `.cer/.cir` 本地原始计算输出、`fac_validation_summary.json`、`fac_level_nist_comparison.csv`、`pfac_rate_validation.json`；输入 deck 位于 `scripts/fac_inputs/` |
| Ar II 波长约定审计 | `outputs/akd01-akd07/runs/akd06-53a5772210c1/` | NIST Ar II 真空/标准空气转换与 6 条 Ar II 模型跃迁逐线比对 |
| OPEN-ADAS 本地下载登记 | `data/manifests/open_adas_personal_research_20261224.yaml`、`docs/AKD_OPEN_ADAS_PERSONAL_USE_RECORD.json` | 5 个本地 `.dat` 文件的来源 URL、字节数、SHA-256、个人科研授权范围、解析状态与限制；原始文件仅本地不入库 |
| 研究脚本 | `scripts/akd_common.py`、`scripts/run_akd01_03_audit.py`、`scripts/run_akd04_07_validation.py`、`scripts/run_akd04_fac_summary.py`、`scripts/run_akd06_ar_ii_wavelength_audit.py`、`scripts/run_akd08_key_data_curation.py`、`scripts/run_akd09_open_adas_record.py`、`scripts/fac_inputs/` | 研究实现，未改生产核心 |
| 测试 | `tests/test_akd01_07_atomic_data_closure.py` | 7 项契约、数据融合、FAC/pfac 解析、关键数据索引与 OPEN-ADAS 记录测试（缺少受限本地 LXCat 文件时核心构建测试会 skip） |

## 3. AKD-01 数据缺口与逐过程矩阵

- 矩阵共 252 行：原 23 态模型 152 条碰撞过程 + 37 条辐射/有效共振逃逸跃迁 + 54 条公开 EEDF 碰撞通道（14 ground + 34 stepwise + 6 mixing）+ 8 条缺失/能力阻塞过程（Ar I 光致电离、激发态光致电离、Ar II→Ar III 电离与光致电离、Ar III RR/DR/TBR、Ar II 精细结构激发数据验证、Ar III 激发）+ 1 条分子 Ar2+ 范围排除记录。
- 状态映射 26 行：23 个现有态（Ar I 15 + Ar II 8）+ 3 个 Ar III 边界占位符；Ar I 15 态与 M2 能量精确映射，Ar II 代表态明确标注为部分/非唯一映射待人工复核；无任何能量值编造。
- 现有 152 条过程在当前模型中的来源多为参数化理论假设；状态分层明确区分 `present_machine_parsed_pending_human_review`、`available_research_only_pending_review`、`present_parameterized_only_not_validated`、`missing_required_for_capability`。`process_coverage.csv` 给出 25 个过程类别的覆盖与阻塞汇总；Ar II 激发/退激发/电离与地面态电离已按 `process.kind` 和端点/ID 分开，不再落入泛化 `other_*` 类别。Ar II 代表跃迁在缺口矩阵中显式标为 synthetic representative，不再误标为 NIST/M2 机器快照。
- 54 对公开通道合法性与科学结论：文件哈希通过；许可禁止再分发/商用；NGFSRDW 为 `unreviewed`；映射为机器匹配、`human_review_granted=false`。结论为“研究隔离 EEDF/Maxwellian 积分可用，生产模型准入阻塞”，而非无条件接入。

## 4. AKD-02 全球来源检索与去重

实际使用公开检索/元数据查询（Web 搜索、Crossref、MDPI、Zenodo API、FAC GitHub 及本地清单核验），严格遵守“可访问网页不等于可再分发授权”，未绕过注册、订阅、许可或访问控制：

| 来源 | 访问与许可实际状态 | 本轮结果/后续路线 |
|---|---|---|
| NIST ASD 5.12 | 本地 Ar I/Ar II 真空导出 SHA-256 校验通过；清单 `machine_parsed_pending_human_review`，再分发/商用待审查 | 作为 Ar I 能级/波长/A 与 Ar II 线表核对基准；不将网页可访问等同于可再分发 |
| LXCat Puech/NGFSRDW/4s mixing | 本地文件哈希通过；`redistribution_allowed=false`、`commercial_use_allowed=false`；NGFSRDW `unreviewed` | 已本地用于研究候选；不下载/再分发受限原始数据；已记录贡献者元数据（Puech、NGFSRDW、IST-Lisbon/Biagi/BSR 等） |
| OPEN-ADAS | 公开目录元数据可查；在负责人明确授权“按个人科研条款本地下载”后，已本地获取 5 个候选文件并登记清单/哈希/记录（见第 11 节）；个人使用，商用/再分发需书面许可；V0.10-F 记录 2026-12-20 已提交申请 | **不重复发送申请**；原始 `.dat` 仅本地、不入库、不再分发；等待申请回执与人工科学审查 |
| IAEA AMDIS / NIFS / ALADDIN | 公开元数据检索可用；无自动绕过注册 | 确认 NIFS 含电子碰撞激发/电离/复合记录及 ALADDIN/CollisionDB 为优先评估来源；下一步按记录条目标识做定向查询/申请 |
| VAMDC / VALD / TOPbase | 公开节点/门户可查；每记录条款不同 | 用于后续 Ar I/Ar II 光致电离与振子强度/原子结构交叉核对；本轮未导入新受限表 |
| LANL | 公开检索未见明确可立即合法导入的 Ar 专用碰撞数据库条目 | 不盲下载；保留后续 LANL/OSTI 报告定向检索 |
| NASA NTRS / OSTI | 报告检索可用，条目不统一开放机器数据 | 发现相关报告/ADNDT 引文线索，但未找到明确可重用许可的 Ar 专用 CR 机器数据；继续作者/文献请求 |
| Zenodo / Figshare / Dryad | Zenodo API 查询执行；前 5 条多为 N2O/O2/液氩中微子等非目标记录 | 明确排除分子/液氩中微子误匹配；未找到可直接复用的 Ar 原子碰撞数据集；不把“有结果”当作“可下载” |
| FAC / pfac | GitHub 公开 GPL-3.0；已在独立 WSL2 环境编译并执行，输出仅数据交换 | 仅作为独立理论候选；未链接项目核心，未改变仓库许可结构 |
| 文献与作者数据 | Crossref/MDPI/出版社元数据已核查 | 生成 4 封作者/贡献者申请草稿，未发送；无编造邮箱或引用 |

`source_catalog.json` 同时记录 12 条检索式、物种精确区分规则（Ar I、Ar II/Ar+、Ar III/Ar2+、分子 Ar2+ 不混用）、去重/镜像身份规则与各来源许可条件。

## 5. AKD-03 文献与作者数值数据

- **Chung et al. 2021**：*Population Kinetics Modeling of Low-Temperature Argon Plasma*, Atoms 9(4), 100, DOI `10.3390/atoms9040100`，CC BY 4.0；公开页数据可用性声明为“Numerical data for cross sections can be obtained from the authors upon request.” 已生成请求数值截面/能级/A/适用域/许可的邮件草稿（未发送）。
- **McElroy et al. 2024**：*Atomic structure, electron-impact excitation and collisional-radiative modelling for Ar II*, JQSRT 325, 109080, DOI `10.1016/j.jqsrt.2024.109080`，作者 N.E. McElroy、C.A. Ramsbottom、C.P. Ballance、N.R. Badnell、M.G. O'Mullane、S.D. Loch、E.N. Williamson；论文为 CC BY 4.0，但机器数据可获取性仍需确认；已生成请求 Ar II 精细结构能级/跃迁/碰撞强度/有效碰撞强度/电离/复合/适用域/许可的草稿（未发送）。
- **Tayal & Henry 1996**：*Collision strengths for electron impact excitation of inelastic transitions in Ar II*, J. Phys. B 29, 3443, DOI `10.1088/0953-4075/29/15/017`；R-matrix 9/19 态 + Maxwellian 有效碰撞强度，IOP 页面显示当前机构无订阅；已生成作者表格请求草稿（未发送）。
- **LXCat 贡献者询问草稿**：仅确认本地研究使用边界，明确不是重复的 OPEN-ADAS 书面申请；未自动发送。
- 所有草稿位于最新验收运行 `outputs/akd01-akd07/runs/akd0407-b8c9d0e1f2a3/akd03_author_request_drafts.md`（跟踪副本 `docs/AKD_03_AUTHOR_REQUEST_DRAFTS.zh.md`）；没有编造作者邮箱，发送前须核实通讯地址并获负责人授权。

## 6. AKD-04 FAC 独立原子计算

- 独立环境：WSL2 Ubuntu-26.04，用户态 micromamba 安装 gfortran/gcc/make，克隆并构建公开 FAC 1.1.5（GPL-3.0）；独立可执行 `sfac` 放在用户目录，不修改仓库核心、不链接 FAC 代码。
- 计算配置：Ar II（17 电子）基态 `3s2 3p5`，小配置空间 A 加入 `3p4 4s`、`3p4 4p`、`3p4 3d`；大配置空间 B 再加入 `5s`、`5p`、`4d`；另加 Ar II→Ar III（`3s2 3p4`）电离结构。
- 结果：小配置 59 能级、大配置 116 能级；仅匹配 configuration+2J+FAC 母项 tail 均唯一的共同态 39 个（排除 9+13 个 duplicate state keys），能量差中位 0.076 eV、最大 0.747 eV（索引配对只作非物理参照：中位 0.188 eV、最大 0.530 eV，不是上界）；FAC 前 20 能级按 2J/宇称匹配且要求 NIST 目标唯一未重复时，仅 3/20 在 0.05 eV、6/20 在 0.2 eV 内（6 行重复目标不计唯一匹配）；生成 1545 条跃迁表；激发 `.ce` 小配置 114 个跃迁 ×6 用户能量网格（684 行用户数据）非负；电离 `.ci` 10 个跃迁 ×7 用户能量网格（70 行）非负。
- 验证检查状态：已完成按唯一 FAC 态身份的配置空间能级对照、NIST 能级对照（含 J/宇称/唯一目标检查）、阈值/能量网格记录与用户网格非负性检查；**已通过 pfac 生成 MaxwellRate 表**：激发表 114 个跃迁 ×8 个 Te 点（912 行）全部有限且非负，电离表 10 个跃迁 ×8 个 Te 点（80 行）全部有限且非负；FAC 表列语义按 `faclib/interpolation.c` 记录为 `temp, cs 积分, rate 列, cs1 积分, rate1 列`（`cs` 不是有效碰撞强度 Υ）；小 pfac 配置含 Ar III 电离组态共 64 能级，大配置 116 能级；唯一态键匹配 46/90、共同 39（重复态键 9/13）；唯一 (configuration,2J,tail) 态匹配下 114 条跃迁中 74 条可唯一匹配（40 条因重复/未匹配态跳过）、592 点，rate 列相对差中位 `24.21%`、最大约 `1303%`，cs 积分相对差中位 `19.39%`、最大约 `1556.5%`，最大阈值差 0.747 eV。配置空间尚未收敛；FAC 输出速率列绝对单位尚需按手册/已知基准核验；**尚未完成**独立加密能量网格积分收敛、完整详细平衡与逐态 NIST 唯一映射、Ar I/Ar III 结构计算；`.ce/.ci` 阈值/拟合辅助行含负系数，属于拟合元数据而非物理截面；FAC 低于近阈共振缺失，**未使用任何任意缩放系数掩盖**。
- Ar II 可见线波长约定复核：将本地 NIST Ar II 真空波长经 Peck–Reeder 标准空气色散转换后，3 条可见线 476.487/480.602/487.986 nm 与 NIST 标准空气波长差 ≤0.0006 nm（真空差约 0.133–0.137 nm），确认可见线数值是标准空气波长但介质标为真空；若按真空解释，其合成能级差需按同一约定明确重导，因此不将其表述为“完全非能级偏移”；研究审计保留，未静默修改冻结生产快照。
- 结论：FAC 初始输出仅作为独立理论候选，未混入新数据驱动候选模型，也未冒充 R-matrix/实验/权威评估数据。

## 7. AKD-05 数据融合与物理推导

- 复用现有 `AtomicSnapshot`、`AtomicKineticDataset`、`KineticProcess`、`KineticAdmissionManifest` schema 字段；未建立平行原子数据体系或平行求解器。新数据集构造为 `origin="external"`，显式 source IDs/版本/日期/哈希与许可状态；NGFSRDW/mixing 的 `SourceRecord.source_hash` 与草稿 raw artifact（manifest YAML）一致；4+3 个原始文件逐文件 SHA-256、manifest SHA-256 与聚合哈希记录在 summary.input_hashes 与草稿 wrapper `raw_file_hashes` 中。准入草稿为**仅 schema 校验的 schema-only draft**（`load_admitted_compatible=false`，`admitted_for_production=false`），其路径仍为仓库相对输出路径而非 `load_admitted_kinetics` 要求的 `raw/`+`processed/` 数据根布局，且缺 `authorization=approved_local_research` 权限引用、人工科学复核引用、唯一端点 `LevelMapping`，并存在 NIST `license_status=UNKNOWN` 被 loader 拒绝的阻塞；未调用 `load_admitted_kinetics` 绕过审批，也未宣称其满足完整 `AdmittedKinetics` 准入语义。
- 统一处理：能级唯一能量/组态/宇称/简并度；cm²→m²、cm³/s→m³/s、cm⁶/s→m⁶/s、K/eV 由既有转换函数/`values_si()` 处理；截面→Maxwellian 速率复用现有 `average_maxwellian_ground_rates` / `average_excited_rate`；逆速率复用现有 Maxwellian 详细平衡/Klein-Rosseland 约定；未改变既有物理公式。未用零值填充缺失速率，未把电荷态总速率任意分配到逐态，未把 Maxwellian 速率当作任意 EEDF 截面，未把光发射截面对等为基元碰撞激发截面；不同物理定义（碰撞强度/速率/截面/有效系数）保持分开。
- 源冲突报告 7 条：Ar II 可见线 NIST 真空偏移已由标准空气转换解释（模型值匹配 NIST 空气至 ≤0.0006 nm，元数据介质标错待人工审查）；Puech/NGFSRDW 与对齐参数化速率相差中位约 5/34 倍；M2 15 态与 23 态基线强度/布居差异；air/vacuum 坐标约定差异；Ar II 动力学来源缺失；Ar III 边界缺失。全部保留并标记等待人工审查，不静默修正。

## 8. AKD-06 科学计算验证

已实际执行并输出至 `benchmark_results/`：

| 检验 | 实际结果 | 能力解释 |
|---|---|---|
| 新数据集 vs 现有 M2 公共 15 态引擎 | 8 个 Te 点；最大布居相对差 `4.80e-15`，最大 29 线相对差 `4.69e-15` | 数据融合数值等价，未引入额外物理假设 |
| 数据驱动 vs 原参数化 23 态 | 29 条共同非逃逸 Ar I 线比值中位随 Te 从 0.116 到 1.905；原基线 Ar II 分数 1.6e-5–0.925 | 绝对线强/电荷分布是模型依赖；新模型为中性 15 态，不能给出 Ar II 分数 |
| Maxwellian 稳态 | 8 个 Te 点全部收敛，残差 < 1e-22 量级 | 中性 15 态 Maxwellian CR 可用（研究级） |
| 压力/气体温度关联 | Tg=300/600/1000 K × p=10/100/1000 Pa；输出理想气体总氩与 ne 比及基线 Ar II 分数 | 显式理想气体关联；无自洽准中性/放电反馈 |
| 代表性瞬态 | 初始纯基态，1e-9–1e-3 s；1 ms 相对稳态差 `9.16e-13` | 现有矩阵 + expm 演示，不代表脉冲放电/壁过程验证 |
| EEDF 扩展 | Druyvesteyn 同平均能量 vs Maxwellian：布居中位比 0.00368、线辐射率中位比 0.00262 | 仅公共 54 通道覆盖/声明阈值域内；`zero_onset` 与覆盖限制保留 |
| 条件数与合成反演 | 同 29 条非逃逸线：数据驱动 Jacobian 条件数 119.7 vs 基线 628.2（两侧集合一致）；128 像素合成 WLS：Te 误差 6.6%、ne 误差 43.3%，23 次评估 | Te 合成恢复可接受，ne 未达 25%；真实仪器/实验验证缺失 |
| Ar I/Ar II 发射比例 | 新中性模型只能给 Ar I；原基线 Ar II 合成线不可被公开数据支持 | Ar II 可见诊断仍阻塞 |

## 9. AKD-07 最终可用性验收

| 目标能力 | 验收状态 | 关键依据与限制 |
|---|---|---|
| Ar I 可见与近红外主要诊断谱线 | **研究候选通过** | 29 条 NIST/M2 跃迁（667.7–1148.8 nm），公共数据 15 态候选可计算；仅 E3，人工审查/许可待办 |
| Ar II 可见诊断谱线 | **阻塞** | 新公开候选为中性 Ar I；原 23 态 Ar II 仅代表性能级/合成速率；可见线坐标偏移已解释为 NIST 空气/真空标注约定（≤0.0006 nm），但 Ar II 动力学数据仍缺失 |
| Maxwellian CR 稳态 | **中性 Ar I 通过；耦合 Ar I/Ar II 阻塞** | 新数据集与 M2 引擎逐温度等价；Ar I 电离/复合及 Ar II/Ar III 动力学缺已验证公共数据 |
| 有依据的电离态分布及适用域 | **阻塞/部分边界** | Ar II/Ar III 有效电荷态分布仅可由原参数化模型给出，不能作为已验证预测；适用域 YAML 明示 |
| 合法覆盖域内 EEDF 积分 | **通过（研究域）** | 54 对本地公共截面在现有 M2 EEDF 引擎中运行；Puech/NGFSRDW 许可/审查与阈值覆盖限制明确 |
| 可追溯光谱正演 | **通过（研究级）** | 每个能级/跃迁/过程绑定 source hash 与数据集 SHA；正演输出至 `benchmark_results` |
| 参数敏感性及不确定度分析 | **部分通过** | 条件数、来源速率差异、EEDF/Maxwellian 差异、压力/温度关联；无完整实验不确定度分布 |
| 仪器观测和合成反演 | **有限演示** | 合成 128 像素观测 + WLS 反演 Te 6.6%/ne 43.3%；非实验 E4/E5，ne 仍不满足精度目标 |

- 已形成全部指定验收文件：`atomic_data_gap_matrix.csv`、`source_catalog.json`、`state_mapping.csv`、`process_coverage.csv`、`data_quality_report.json`、`source_conflict_report.csv`、`model_applicability.yaml`、`benchmark_results/`、`reproducible_calculation_manifest.json`、`artifact_verification.json`（位于权威运行 `outputs/akd01-akd07/runs/akd0407-b8c9d0e1f2a3/`；`benchmark_results` 内包含 M2 等价、基线对照、EEDF、瞬态、压力/温度、条件数、合成反演与 FAC/pfac 摘要、Ar II 波长审计副本；写出后已核对全部 required_artifacts 存在且 `artifact_verification.json` 23 个文件 SHA-256 与最终文件逐一一致）。
- 仍缺失/阻塞项与替代路线：
  1. Ar II 精细结构电子碰撞激发/电离/复合数据：OPEN-ADAS 候选已按个人科研条款本地下载并登记（外部许可申请仍不重复发送、等待回执，原始文件仅本地）；需人工确认 ADF04/ADF11 解析与态映射，并结合 McElroy 2024 / Tayal & Henry 1996 作者申请、IAEA/NIFS 定向查询及 FAC/pfac 后续速率积分与 R-matrix 对照。
  2. Ar I/Ar II 光致电离与 Ar III 边界：需要 NIST/TOPbase/VAMDC/OPEN-ADAS/FAC 数据与独立科学决策；当前不得用任意分配或零值补齐。
  3. 实验验证：无本地合法公开实验 OES 光谱及标定数据，E4–E6 未做；不以合成闭环冒充实验。
  4. 生产准入：所有新数据保持 `external` 研究候选，`admission` 草稿为 `authorization=awaiting` 且显式标记 `schema_only_draft=true`/`load_admitted_compatible=false`，未解除层 D/`m2_eedf`/`EXP-AR-v1.0.0` 阻塞，未修改生产门禁、公式或冻结契约。

## 10. 补充关键数据整理（AKD-08，run `d6e7f8a9b0c1`）

在不修改生产模型的前提下，将关键诊断线与缺口数据整理为可直接查阅、可追溯的研究数据包（`outputs/akd01-akd07/runs/akd08-d6e7f8a9b0c1/`，并生成机读索引 `docs/AKD_KEY_DATA_INDEX.json`）：

- **Ar III NIST 结构补充**：通过公开 NIST ASD 查询获取本地 Ar III 真空导出 `data/raw/nist_asd_ArIII_vacuum_20261224.tsv`（SHA-256 `1adad9f0d8f827315835a8da8915e14c4c48de42ecaf6ebed7f5bae2cd8333a6`，509 行），登记本地清单 `data/manifests/ar_iii_nist_asd_5.12_full_vacuum_20261224.yaml`（`machine_parsed_pending_human_review`，原始文件仅本地、不入库、再分发/商用待审查）。整理 `akd_ar_iii_nist_key_lines.csv` 105 行 300–950 nm 谱线记录（103 个唯一跃迁组；36 行带 A 值；4 行分属 2 个多极分量重复组并显式标记；记录真空/标准空气波长、上下组态/项/J/g/能量、A/强度、线参考），以及 `akd_ar_iii_boundary_states.csv` 62 个 NIST Ar III 边界态（含 3s2 3p4 基组态；仅基态 3P2 为 0 eV，其余使用 NIST 实际能量）。严格 `AtomicSnapshot` 解析器因重复跃迁 ID 拒绝该导出，故仅用人工行解析做研究整理，未生成生产快照，未宣称 Ar III 动力学已验证；该结构候选为独立 CSV，未改写 `state_mapping.csv` 中 Ar III 占位符。
- **Ar I/Ar II 关键诊断线**：`akd_ar_i_key_lines.csv` 29 条 Ar I 可见/近红外代理线（真空/空气坐标、A、上下能级、来源与审查状态）；`akd_ar_ii_nist_key_lines.csv` 从本地 NIST Ar II 真空导出 300–950 nm 中按 A 值整理 120 条候选线（实际范围 300.13–617.40 nm，含 UV/可见线；同时给出真空与标准空气坐标，避免 air/vacuum 混淆；来源哈希绑定，人工审查待办）。
- **关键缺口优先级**：`akd_key_gap_priorities.csv` 18 项（P0/P1）汇总 Ar II 激发/退激发/电离、Ar I 地面/逐级电离、RR/DR/TBR、Ar III 边界、Ar I/II 光致电离、Ar III RR/DR/TBR、54 通道审查与合成 Ar II 数据替换的下一步动作；仍保持“数据缺失不补零/不任意分配/不冒充实验”边界。
- **索引与明确缺口**：`akd_key_data_index.json` 记录上述文件路径、行数、SHA-256、NIST Ar I/II/III 来源清单路径与哈希/审查/许可状态、关联 run（audit `akd0103-f6a7b8c9d0e1`、validation `akd0407-b8c9d0e1f2a3`、wavelength `akd06-53a5772210c1`）与已知缺口；全部为 E2 数据整理/E3 模型引用，无 E4–E6。

## 11. OPEN-ADAS 个人科研本地下载与登记（2026-12-24）

- **授权与边界**：负责人明确指示“执行，先下载，按个人科研条款使用”。本记录仅登记负责人授权下的本地个人学术研究下载，不等同于 OPEN-ADAS 的书面再分发/商用许可；原始文件保存在已忽略的 `data/raw/open_adas/`，不提交、不上传、不再分发，不进入生产、不修改物理公式，不重复发送既有 OPEN-ADAS 申请。
- **文件清单与状态**（清单 `data/manifests/open_adas_personal_research_20261224.yaml`、记录 `docs/AKD_OPEN_ADAS_PERSONAL_USE_RECORD.json`）：

| 本地文件 | 类型/角色 | 字节 | SHA-256 | 现有解析器状态 |
|---|---|---:|---|---|
| `cllike_dcg07_ar1.dat` | ADF04 项分辨 Ar II 电子碰撞激发（不可拆分 J） | 74,351 | `76c15c98f6736d7d54545be12840432bde09ef2a46086ca07be61981a26b84b7` | 不支持：STRG1 高级/母项表头 |
| `ssh42_cs_ic_ar1.dat` | ADF04 精细结构 Ar II 电子碰撞激发候选（态映射未唯一） | 18,750,626 | `6c52a0ac0c45805f86a824d4df766623cb147aa5cec382ed805af1632ad98881` | 不支持：STRG1 高级/母项表头 |
| `szd97_ar_ar1.dat` | ADF07 Ar II→Ar III 电子碰撞电离 | 5,199 | `86830004e42c36bab2ebe625faaec1b5af3f214c696c066b85906b24a606412a` | 现有 `parse_adf07` 可解析，3 条初始电荷态反应，科学审查待办 |
| `scd89_ar.dat` | ADF11 SCD 有效电离系数（resolved/metastable） | 232,661 | `f7f1aa27fa869b138081da29917ed5af1d476aa08094c8d136c41cde4d79a615` | 不支持：resolved/metastable 格式；仅有效系数，不得拆为逐态速率 |
| `acd89_ar.dat` | ADF11 ACD 有效复合系数（resolved/metastable） | 232,661 | `49d7beffd97ef4518ab3cacf3c5f10388cc02b9fb211659ac85a9cb64afc085a` | 不支持：resolved/metastable 格式；仅有效系数，不得拆为逐态速率 |

- **限制**：ADF04 项分辨数据不得拆成单个 J 速率，`ssh42` 与 NIST Ar II 态/J 的映射尚未唯一；ADF11 SCD/ACD 只可作为独立有效系数交叉核对，不能分解为基元态速率或与基元过程重复计数；ADF07 为 Ar II→Ar III 通道，不能误用于 Ar I→Ar II 电离。所有文件审查状态均为 `locally_downloaded_pending_human_scientific_review`，`tracked_in_release=false`、`production_admission=false`；本轮证据级别为 E1/E2 本地获取与格式/来源审计，无新增物理公式或 E4–E6 验证。
- **复现**：`python -m scripts.run_akd09_open_adas_record` 仅校验本地文件存在并重算哈希、重写上述清单与记录（不下载文件）。
- **审查闭环**：对固定提交 `8c488d3` 完成独立只读审查，Critical 0 项、Required 1 项（AKD-09 任务记录缺六项结构与接手建议）；已补齐 `TASKS.md`/`tasks/todo.md`/`tasks/plan.md`，并补充测试模块说明、本地文件存在时的条件哈希校验及旧许可文档的日期化交叉引用。

## 12. 复现命令与工程边界

```text
.venv/Scripts/python.exe -m scripts.run_akd01_03_audit
.venv/Scripts/python.exe -m scripts.run_akd04_fac_summary
.venv/Scripts/python.exe -m scripts.run_akd06_ar_ii_wavelength_audit
.venv/Scripts/python.exe -m scripts.run_akd08_key_data_curation
.venv/Scripts/python.exe -m scripts.run_akd09_open_adas_record
.venv/Scripts/python.exe -m scripts.run_akd04_07_validation
```

FAC 独立环境构建（WSL2，仅研究机本地、不进入仓库/CI）：

```text
git clone --depth 1 https://github.com/flexible-atomic-code/fac.git ~/akd-fac/fac
# 用户态 micromamba 安装 gfortran/gcc/make 后：
cd ~/akd-fac/fac && ./configure --prefix=$HOME/akd-fac/install CC=.../gcc F77=.../gfortran FC=.../gfortran --enable-cpic=-fPIC --enable-fpic=-fPIC && make -j2
~/akd-fac/install/bin/sfac fac_ar2_small.sf   # 对应 scripts/fac_inputs/akd04_ar2_small.sf
```

- 原始/受限数据仅在本地 `data/raw/` 与用户目录使用，未上传 GitHub/CI/外部服务；tracked 仅包含脚本、FAC 输入 deck、报告、测试及小型元数据结论，未含受限原始数据。
- 所有结果保持研究隔离与 E2/E3 证据边界；生产计算引擎、仪器孪生、统一诊断架构未改。

# V0.10-E 后续：低电荷复合来源核对与 OPEN-ADAS 许可申请草稿

基线：`codex/v010e-argon-kinetics-admission @ 5f2d9d9`（main 基线 `4630e16`），前序报告 [V0.10-E 氩原子动力学数据审查与耦合模型准入](V010E_ARGON_KINETICS_ADMISSION.zh.md)。公开页面核对日期：2026-12-19（Asia/Shanghai）。

**结论**：

1. 初次核对 `60d2b41` 仅查阅 OPEN-ADAS 的公开目录、格式说明、使用条款和联系页。§6 记录后续文献筛查与合成测试，两轮均未下载或导入数据。
2. 低电荷缺口复核成立：OPEN-ADAS 氩元素目录（624 条）中**无 ADF08 条目**；**ADF09 仅覆盖 Ar4+ 与 Ar6+–Ar17+（77 条）**，**ADF48 仅覆盖 Ar4+–Ar18+（30 条）**；Ar1+（Ar II → Ar I）无 ADF08/ADF09/ADF48 条目。
3. 补充候选包括 ADF07 `dere07#ar.dat`（Ar 电离）、ADF11 `prb89_ar.dat`（PRB 辐射功率），以及旧版 `scd85_ar.dat`、`acd85_ar.dat`、`scd74_ar.dat`、`acd74_ar.dat`。已核对官方目录，文件内容与许可待审查。
4. 逐文件授权范围见 §2，剩余数据缺口见 §3，许可申请草稿见 §4；申请状态见下方时间戳说明。获得书面许可前不下载、不导入，层次 D 保持 `BLOCKED`。

**申请状态（2026-12-20）**：据项目负责人通报，已向 OPEN-ADAS 提交使用授权申请，并向 2024 年 Ar II 原子结构与碰撞辐射研究论文作者发送数据请求；截至本文件修订尚无书面许可或原始数据回传，仓库未保存发送回执。§2–§4 保留为提交依据与后续补件参考。

## 1. 只读核对记录（2026-12-19）

| 页面 | 核对结果 |
|---|---|
| [OPEN-ADAS 使用条款](https://open.adas.ac.uk/terms-and-conditions) | 下载文件仅限用户个人使用；未经 ADAS Project 事先书面许可，不得用于商业用途、嵌入网站或以任何形式再分发，包括插入受管数据库、随建模/分析代码分发、公开网站提供；非商业科研代码/系统集成许可按个案书面协议且“不会无理拒绝”；用户需对 University of Strathclyde 作出赔偿保证。版权标注 `© Copyright 1995-2026 The ADAS Project`。 |
| [关于 OPEN-ADAS](https://open.adas.ac.uk/about-open-adas) | 站点共列 ADF08 114 个文件（0.6 MB）、ADF09 2185 个（1245.3 MB）、ADF48 900 个（404.4 MB）等；说明 OPEN-ADAS 数据“may not be re-distributed without permission”。 |
| [ADF08 说明](https://open.adas.ac.uk/adf08) / [ADF09 说明](https://open.adas.ac.uk/adf09) | ADF08 为按初始母态和末态分辨的 Maxwell 平均辐射复合系数，ADF09 为态分辨双电子复合系数。ADF11 的 ACD 属派生有效粒子复合，可含 DR、三体复合、级联及再电离贡献。具体文件包含哪些过程须核查原始模型。 |
| [氩元素目录](https://open.adas.ac.uk/element/ar)（解析 624 条，与页面 “624 total results found” 一致） | 按数据类计数：ADF01 11、ADF04 322、ADF07 3、ADF09 77、ADF11 17、ADF12 9、ADF15 78、ADF21 2、ADF22 1、ADF38 26、ADF39 48、ADF48 30；**ADF08 0 条**。 |
| [OPEN-ADAS 联系页](https://open.adas.ac.uk/contact) | 仅提供网页联系表单（姓名、邮箱、留言、反垃圾字段 `notspam`），页面未显示邮箱地址或邮寄地址。 |
| [ADAS 官方联系页](https://www.adas.ac.uk/contact.php) | 邮寄信息显示为 `Martin O'Mullane, Department of Physics, University of Strathclyde, Glasgow, G4 0NG, United Kingdom`；邮箱在页面上以 `adas-at-adas.ac.uk` 形式混淆显示，链接文本相同，实际地址需以官方页面显示为准，本轮未向该地址发送任何邮件。 |

低电荷条目覆盖核对（来自上述氩元素目录解析）：

| 数据类 | 氩目录中电荷态覆盖 | 对 Ar II → Ar I 的意义 |
|---|---|---|
| ADF08（RR） | 无任何氩条目 | 缺口成立；不可用高电荷或其他元素替代 |
| ADF09（DR） | Ar4+（4 条）、Ar6+–Ar17+（73 条），共 77 条 | Ar1+（及 Ar0+/Ar2+/Ar3+）无条目，缺口成立 |
| ADF48（RR 速率系数） | Ar4+–Ar18+，共 30 条 | Ar1+ 无条目；不得借用高电荷数据 |
| ADF07（电子碰撞电离） | `dere07#ar.dat`（Ar）、`ca09_ar.dat`（Ar）、`szd97#ar_ar1.dat`（Ar1+） | 三条目录条目存在；`ca09_ar.dat` 的 ISEL 1 = Ar → Ar⁺ 为 V0.10-E 已登记内容，本轮未重复下载核对文件内数值 |
| [ADF11（有效粒子系数与辐射功率）](https://open.adas.ac.uk/adf11) | 17 条，含 `scd89_ar.dat`、`acd89_ar.dat`、`prb89_ar.dat` 及旧版 `scd85/acd85/scd74/acd74` 等 | SCD 和 ACD 分别用于有效电离、复合的电荷态对照，与逐态过程分开计算。PRB 用于辐射功率对照。 |
| ADF04（态分辨激发/辐射） | Ar1+ 共 16 条目录条目（含已登记的 `cllike_dcg07#ar1.dat`、`ssh42_cs_ic#ar1.dat`） | 仅目录确认；内容、版本与态映射需在许可后逐文件审查 |

不属于本轮核对范围或未验证的内容：各文件的版本号、温度/密度网格、内部数值与不确定度、哈希与完整性、态映射结果、高电荷条目内容、其他元素目录。目录条目名称与分类来自网页列表文本解析，未下载对应文件。

## 2. 逐文件授权范围（供负责人审定）

以下 `申请` 列表示拟向 ADAS Project 书面申请的范围；**当前所有 OPEN-ADAS 文件均无书面许可、无本地字节、无哈希记录**（此句保留 2026-12-20 历史核对状态；2026-12-24 负责人授权个人科研用途本地下载 5 个候选文件并登记哈希/边界，仍未获书面许可、原始文件不入库，详见 [OPEN-ADAS 个人科研下载记录](AKD_OPEN_ADAS_PERSONAL_USE_RECORD.json)）。负责人可勾选/删减文件与范围后再发送 §4 草稿。

| 目标文件（目录路径） | 电荷态 / 数据类 / 拟用途 | 需书面确认的授权事项（逐项同意/拒绝/条件） |
|---|---|---|
| `element/detail/adf04/copssh%5D%5B18/ssh42_cs_ic%5D%5Bar1.dat`（`ssh42_cs_ic#ar1.dat`） | Ar1+（Ar II），ADF04 细结构；态映射与电子碰撞激发/辐射优先候选 | 1) 下载与本地保存；2) 纳入非商业科研代码/数据流水线；3) 生成派生映射表与速率表；4) 内部运行归档；5) 论文/报告中发表汇总或派生对比结果；6) 未来开源发布时的处理方式；7) 署名与引用要求 |
| `element/detail/adf04/cllike/cllike_dcg07%5D%5Bar1.dat`（`cllike_dcg07#ar1.dat`） | Ar1+，ADF04 项分辨；项级参考与映射筛查 | 同上 1)–7) |
| `element/detail/adf07/cadw/ca09_ar.dat`（`ca09_ar.dat`） | Ar 电离（ISEL 1 为 Ar → Ar⁺，ISEL 2 为 Ar II → Ar III）；双电荷态正演及 Ar III 边界评估 | 同上 1)–7)；并确认文件版本与电荷索引 |
| `element/detail/adf07/szd97%5D%5Bar/szd97%5D%5Bar_ar1.dat`（`szd97#ar_ar1.dat`） | Ar1+ 三初态，Ar II → Ar III 电离；Ar III 损失评估 | 同上 1)–7) |
| `element/detail/adf07/dere/dere07%5D%5Bar.dat`（`dere07#ar.dat`） | Ar，ADF07 电离。目录列出 Ar 基态组态到 Ar⁺ 的 ²P 项，也列出 Ar⁺ 到 Ar²⁺。整个文件的温度标签为 0.863–86260 eV。 [官方文件条目](https://open.adas.ac.uk/element/detail/adf07/dere/dere07%5D%5Bar.dat) | 同上 1)–7)。作为 `ca09_ar.dat` 的正向电离交叉对照，许可后核对原网格、单位、两源适用域的交集及末态分辨率。 |
| `element/detail/adf11/scd89/scd89_ar.dat` 与 `element/detail/adf11/acd89/acd89_ar.dat` | Ar 元素电荷态有效电离/复合；独立有效模型对照 | 同上 1)–7)；确认与逐态过程重复计入的边界 |
| `element/detail/adf11/prb89/prb89_ar.dat` 及旧版 `scd85/acd85/scd74/acd74` | Ar，ADF11 PRB 用于复合和轫致辐射的功率对照。旧版 SCD/ACD 用于有效粒子系数的版本对照。 | 同上 1)–7)。按对照需求另行申请。 |
| （询问项，非文件申请） | Ar II → Ar I 低电荷 RR/DR（ADF08/ADF09/ADF48） | 询问公开目录未列的低电荷氩复合数据是否存在、是否可申请，或是否有推荐的可追溯替代来源 |

其他来源（不在 OPEN-ADAS 草稿收件范围内，需负责人另行决定）：

| 来源 | 当前边界（来自既有清单与许可登记） | 待负责人决定 |
|---|---|---|
| LXCat Puech Ar（`lxcat_puech_ar_complete_20260911`，42 过程） | 本机已有字节与哈希；清单关闭商业使用与再分发（`redistribution_allowed: false`、`commercial_use_allowed: false`） | 是否联系贡献者/权利方确认科研软件集成与发布范围 |
| LXCat NGFSRDW Ar v0.2.0（逐级与 4s 混合 7 文件） | 摘要通过；`review_status: unreviewed`；清单关闭再分发与商业使用 | 是否申请扩展许可并开展速率科学审查 |
| LXCat NGFSRDW Ar v0.1.0（历史四份原始文件） | 本机原文件摘要与旧清单不符，历史对比无法重放 | 是否恢复原字节（不改写旧清单）后复核 |
| NIST ASD 5.12 Ar I / Ar II 快照 | 本机摘要通过；清单标注再分发或商业使用前需审查 | 按具体发布产物核对 NIST 权利政策与引用 |

## 3. 剩余数据缺口与决定项（供负责人审定）

| 缺口 | 本轮核对现状 | 准入所需 | 负责人决定 |
|---|---|---|---|
| Ar II → Ar I 辐射复合（RR） | OPEN-ADAS 氩目录无 ADF08 条目 | 可追溯的低电荷 Ar II→Ar I RR 来源与许可；或书面批准在当前适用域内省略并说明影响 | 是否扩展检索并申请许可；是否批准省略/替代方案 |
| Ar II → Ar I 双电子复合（DR） | ADF09 仅 Ar4+ 与 Ar6+–Ar17+，Ar1+ 无条目 | 低电荷 Ar II→Ar I DR 来源与许可；不得借用高电荷数据 | 同上 |
| 三体复合与有效粒子复合路线 | ADF11 ACD（如 `acd89_ar.dat`）提供有效粒子复合候选，具体通道仍待核查。PRB 属复合及轫致辐射功率，不能作为粒子源汇。 [ADF11 定义](https://open.adas.ac.uk/adf11) | 逐态与有效模型分别验证。有效模型须独立批准，确认覆盖过程后才可用于粒子账本。三体项适用密度域待定。 | 选择并批准模型路线、适用域。 |
| Ar II 逐态电离映射 | `ca09_ar.dat` 仅确认电荷通道；Ar II 末态逐态绑定缺失 | 唯一态映射规则、容差审批与来源文件审查 | 批准映射容差规则与目标态集 |
| Ar II 目标上态映射 | ADF04 项合并/邻近细结构歧义（V0.10-E §2） | 批准容差与数据所有者复核；禁止仅按最近能量强配 | 确认目标 Ar II 上态与谱线集 |
| Ar III 边界与多电荷态 | ADF07 `szd97#ar_ar1.dat` 与 `ca09_ar.dat` ISEL 2 仅为候选 | 确定是否忽略 Ar III、依据过程与温度/密度域 | 决定模型粒子集与忽略条件 |
| 模型假设与适用域 | 两态合成对照已通过（V0.10-E）；真实参数无批准 | 温度、密度、EEDF、压力范围与外加电子浴假设书面确认 | 批准目标工况与 E0/E1/E3 证据边界 |
| OPEN-ADAS 书面许可 | 负责人通报已于 2026-12-20 提交申请；尚无书面回复、无许可、无本地字节（仓库无发送回执；2026-12-24 另有负责人授权个人科研本地下载 5 个候选文件的登记，见第 2 节注） | 归档书面回复；获准后登记清单与哈希；未获准前不下载 | 确认申请范围与后续补件，归档回复 |

## 4. 许可申请草稿

### 4.1 中文说明（供负责人审阅）

- 状态：据负责人通报已于 2026-12-20 提交申请；实际发送渠道、提交版本与回执以负责人记录为准。本节保留为提交依据与后续补件说明。
- 收件方：The ADAS Project / University of Strathclyde。建议通过 [OPEN-ADAS 联系表单](https://open.adas.ac.uk/contact) 提交，或按 [ADAS 官方联系页](https://www.adas.ac.uk/contact.php) 显示的邮寄地址寄送；页面显示的邮箱为混淆文本，请负责人从官方页面直接复制，不采用本文件中的任何推测地址。
- 发件方由负责人填写真实姓名、职务、机构和邮箱。项目源代码和文档位于[公开 GitHub 仓库](https://github.com/linkeyFuns/ArSpecTwin)。原始文件和受限派生数据按获准范围留在本地。
- 申请原则：明确非商业科研用途、逐文件列出、逐项询问允许的使用范围（本地保存、非商业代码集成、派生表、内部归档、论文汇总结果、未来开源/再分发、署名方式），并主动声明在获得书面许可前不下载、不再分发、不用于商业或公开网站。
- 发送前检查：确认 §2 勾选清单与收件地址；发送后保存回执与书面答复；获准后按答复把授权范围、版本、日期、获取方式写入 `data/manifests/` 与 `docs/provenance/`，并仅在授权范围内下载与校验哈希。

### 4.2 英文申请正文底稿（保留为提交与补件参考；发送状态以结论时间戳为准）

```text
To: The ADAS Project / University of Strathclyde
    (submitted via OPEN-ADAS contact form, or postal address shown on
     https://www.adas.ac.uk/contact.php)
Subject: Request for written permission to use specific OPEN-ADAS data in
         a non-commercial research software project (ArSpecTwin)

Dear ADAS Project,

I am [负责人姓名], [职务] at [机构], writing on behalf of ArSpecTwin, a research
prototype for low-temperature argon plasma optical emission spectroscopy.
Our code and documentation are hosted in a public GitHub repository
(https://github.com/linkeyFuns/ArSpecTwin). The workbench has a browser UI
served by a local loopback service. This request covers non-commercial
research use on approved local systems. We would keep original files and
restricted derived tables in approved local storage. The source repository,
software distributions, and web or API responses would carry no original
data files or restricted tables. My contact address is [负责人邮箱].

We have read the OPEN-ADAS Terms and Conditions
(https://open.adas.ac.uk/terms-and-conditions), which state that downloaded
OPEN-ADAS files are for personal use only and that commercial use, website
incorporation, and redistribution require express prior written permission
from the ADAS Project, with non-commercial code/system development permission
subject to written agreement on a case-by-case basis. We have not downloaded
any OPEN-ADAS data files. We are requesting written permission before doing so.

We request permission to use the following specific OPEN-ADAS files, for the
purposes and scope listed below:

  ADF04: adf04/copssh#18/ssh42_cs_ic#ar1.dat
    - Ar II fine-structure level mapping and excitation/radiative data review.
  ADF07: adf07/cadw/ca09_ar.dat and adf07/dere/dere07#ar.dat
    - Cross-checks of electron-impact ionization from neutral Ar to Ar+,
      and assessment of the Ar+ to Ar2+ boundary.
  ADF11: adf11/scd89/scd89_ar.dat and adf11/acd89/acd89_ar.dat
    - Independent charge-state effective ionization and recombination checks.

For each listed file, we ask you to confirm in writing which of the following
uses are permitted, and any conditions (attribution, version pinning,
security/access restrictions, reporting, duration, termination):

  1. Download and store the original file on access-controlled research
     workstations or approved local laboratory storage for the duration of
     the research.
  2. Read the original file at runtime from approved local storage in a
     non-commercial research pipeline and produce mapped or unit-converted
     tables for internal scientific use.
  3. Keep approved derived tables in access-controlled local run archives,
     cite the corresponding version in internal project documentation, and
     display permitted summary results in the local loopback UI.
  4. Publish aggregated or derived scientific results (for example,
     comparisons, plots, and derived rate tables) in academic papers and
     reports, without redistributing the original OPEN-ADAS files.
  5. Confirm whether we may publish interface code and source citations that
     refer to a separately authorized local data file. Please specify any
     conditions for those references and any separate permissions for later
     redistribution of derived tables.

We would also be grateful for guidance on:
  a) the correct citation and acknowledgement wording, and the exact file
     versions/dates to cite;
  b) whether any OPEN-ADAS or ADAS data exist for low-charge argon
     recombination (Ar II -> Ar I radiative recombination and dielectronic
     recombination, e.g. ADF08/ADF09/ADF48); we could not locate such entries
     in the public argon catalogue, and we do not wish to substitute data for
     other charge states or elements.

We will comply with the OPEN-ADAS Terms and Conditions, keep any approved
files access-controlled, record their source, version and integrity hashes,
not redistribute them without written permission, and report the resulting
scientific use. Please let us know if you need any further information or a
formal data-use agreement.

Yours sincerely,
[负责人姓名]
[职务 / 机构]
[邮箱 / 电话 / 邮寄地址]
[日期]
```

## 5. 边界、验证与后续

- 初次核对 `60d2b41` 访问公开网页（条款、关于、联系、ADF08/ADF09 说明、氩元素目录和 ADAS 官方联系页）。许可范围以 ADAS Project 书面答复为准；申请状态见上方时间戳说明，仓库未保存发送回执。
- 氩目录解析结果与页面标注的 624 条一致；目录覆盖与 ADF08/ADF09/ADF48 缺口结论由解析脚本复核（仅读出 624 条结果名称、数据类与电离/电荷标签，不包含文件内容）。
- 初次核对为文档工作。后续分段基准属于合成测试，层次 D 仍为 `BLOCKED`。
- 后续顺序：等待并归档书面答复 → 获准后登记许可、下载与哈希校验 → 按 V0.10-E §2–§3 进行逐文件态映射与速率独立核验 → 满足准入后另行实现层 D。

## 6. 目录之外的 Ar⁺ → Ar 来源筛查

| 文献 | 核对到的过程与条件 | 可用于本项目的审查范围 |
|---|---|---|
| [Vlček 1989](https://doi.org/10.1088/0022-3727/22/5/009)（[IOP 记录](https://iopscience.iop.org/article/10.1088/0022-3727/22/5/009)） | 从 Ar 中性态的光电离截面构造 RR，另列电子碰撞电离的逆三体过程。§3.3 对基态和 4s 组给出截面近似，较高有效能级包含多个实际态。本轮仅核对书目与 DOI，全文需订阅，§2 式 (9)–(10) 与 §3.3 的具体内容待原文复核。 | 优先筛查 RR。补查逆过程的起始离子母态、各有效组与 NIST 态的关系、阈值与能量零点、连续态简并度、截面单位和尾部敏感性。公开文献公式待独立复核及获准使用后再计算候选速率，不能直接当作逐态实测值。 |
| [Katsonis 等 2011](https://doi.org/10.1155/2011/896836) | ARC-JET 模型将 Ar⁺ 捕获到 3p、4s、4p 组，所核对的喷管喉部电子温度为 11200–11695 K，电子密度为 2.05×10²²–2.61×10²² m⁻³。图和正文给出工况下的体积产生率。出版商页面返回 403，表 3 与图 13 的具体数值未独立核实。 | 组级 RR 文献对照。体积产生率的单位为每体积每时间，不能作为二体速率系数。喉部工况不能直接推广到本项目的低温放电条件。 |
| [Kotrík 等 2011](https://journals.aps.org/pra/abstract/10.1103/PhysRevA.83.032720) | 氦缓冲流动余辉，在 77–180 K、电子密度 10¹⁴–10¹⁶ m⁻³ 下测量 Ar⁺ 与两个电子的三体 CR 复合。77 K 报告值换算为 (1.1 ± 0.4)×10⁻²⁹ m⁶ s⁻¹。 | 可作为低温三体对照候选。二体 RR 和二体原子 DR 的速率量纲为 m³ s⁻¹，不能从该三体系数抄取。氦缓冲和温区必须随证据保留。 |
| [Skrzypkowski 等 2004](https://doi.org/10.1016/j.chemphys.2003.09.032) 与 [Tsuji 等 2002](https://doi.org/10.1016/S0301-0104(02)00803-0) | 流动余辉中的三体 CR 复合。前者为流动余辉三体 CR 复合研究（具体氩线/亚稳态产率细节未由书目元数据核实），后者用选态与发射谱辨别中性产物态。 | 级联和态分配的外部对照线索。产物分支与实验光谱不补齐绝对逐态 RR 或 DR 系数。 |
| [Shull 与 Van Steenberg 1982，NASA 文献记录](https://ntrs.nasa.gov/citations/19820044283)（DOI `10.1086/190769`，待原文核对） | 包含氩在内的电荷态平衡及电离、RR、DR 拟合。当前核对到书目和摘要，目标低电荷行、原适用域、端点与不确定度均未核对。 | 待取得原表再判断能否作为分辨率一致的独立电荷态对照。当前缺少经核验的低电荷原子 DR 来源。 |

优先把 Vlček 的 RR 路径与 Kotrík 的三体数据分开审查。前者须确定光电离截面及逆过程的同一组碰撞端点，后者只在实测氦缓冲和温度、密度范围内对照。有效系数、二体 RR、二体 DR、三体 CR 复合和分子离子解离复合分别登记。对于未能独立确定的 DR，先记录缺口与对适用域的影响，再由负责人决定是否有理由在限定工况省略。候选审查不写入实际速率表。

第一批许可建议保留细结构 `ssh42_cs_ic#ar1.dat`、电离 `ca09_ar.dat` 和 `dere07#ar.dat`，以及独立电荷态对照 `scd89_ar.dat` 与 `acd89_ar.dat`。同时请求权利方确认是否有目录外的低电荷 RR/DR 来源。项级、旧版及发射功率条目可按后续对照需求追加。负责人通报已于 2026-12-20 提交申请；本清单保留为提交与补件参考，实际发送版本与回执以负责人记录为准。 [OPEN-ADAS 使用条款](https://open.adas.ac.uk/terms-and-conditions)

### 分段驱动合成验收

复用 [现有中性/离子储库测试](../tests/test_neutral_ion.py)，依次用正向占优、零驱动和返回占优三个段。解析离子分数为 0.475、0.475、0.30625。反序得到 0.49375，验证了分段顺序会影响瞬态。每段检查总粒子数、非负性，并比较整段和两个相同半段的传播结果。该对照使用合成频率，层次 D 的生产算子仍待许可、态映射与速率审查。

合并收口（2026-12-20）：本文随 [PR #38](https://github.com/linkeyFuns/ArSpecTwin/pull/38) 合入 `main @ 64b911e`（提交 `4af0fe5` 修正 Vlček 文献链接并标注全文待核对）；许可申请状态仍以负责人记录为准，层次 D 仍 `BLOCKED`。

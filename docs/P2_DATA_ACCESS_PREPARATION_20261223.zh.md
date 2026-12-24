# P2 数据接入准备：许可/注册跟进与接收清单（2026-12-23）

本文件为 **P2（Ar II 碰撞/电离数据）** 的许可与注册准备材料，不构成数据下载、许可澄清或科学批准。当前未下载任何 OPEN-ADAS 原始文件，未取得 2024 Ar II 作者数据，未注册 NIFS 账号，未导出 BSR/Biagi/IST-Lisbon 新文件。负责人须亲自核实并保存回执；本文件中的草稿含占位符，不得当成已发送记录。

## 1. 当前状态与前置条件

| 来源/事项 | 当前仓库记录（2026-12-23） | 下一步负责人动作 |
|---|---|---|
| OPEN-ADAS 书面许可 | 既有文档记录负责人通报 2026-12-20 已提交申请；仓库无发送回执、无书面回复、无原始字节 | 核实是否收到回复；归档邮件/协议原文；按书面答复范围列文件白名单；未明确前不下载 |
| 2024 Ar II 作者数据 | 既有文档记录已联系作者请求数据；仓库未记录该论文完整题名/DOI、未保存发送回执、无数据回传 | 补记论文题名/DOI/作者联系方式/发送日期与回执；再次催询时附明确数据清单与使用范围 |
| NIFS AMDIS（EXC/ION/REC） | 官方入口 `http://dbshino.nifs.ac.jp/nifsdb/` 要求注册并仅能访问已申请数据库；本机无账号 | 负责人以真实身份注册并按 NIFS 要求申请 Ar/Ar+ 相关库；保存使用条款、致谢与引用要求 |
| LXCat BSR / Biagi / IST-Lisbon（Ar） | 本地只有 Puech 与 NGFSRDW v0.2.0；其他数据库未下载 | 仅在需补缺口/交叉核对时按 LXCat 政策逐个确认贡献者引用、商用/发布边界；不将原始文件提交 Git/公开包 |
| 低电荷 Ar+ RR/DR | OPEN-ADAS 的 Ar1+ 无 ADF08/ADF09/ADF48；Arnold 等 2015 提供 Ar+ 基态双重态 DR 拟合系数（P3 线索） | P2 先解决激发/电离；RR/DR 由 P3 单独跟进，不借用高电荷数据 |

OPEN-ADAS 使用条款要点（以官方页面和书面回复为准）：下载文件仅限个人使用；商业使用、网站嵌入或任何形式再分发须事前沿 ADAS Project 书面许可；非商业科研代码/系统集成属于逐案书面协议；原始文件与受限派生表不得进入 Git、CI artifacts、公开包或云端 Agent。

## 2. P2 所需文件与接收目标（获准后按 V010F1 清单执行）

| 优先级 | 文件/数据 | P2 用途 | 目标映射与验收 |
|---|---|---|---|
| 1 | OPEN-ADAS ADF04 `ssh42_cs_ic#ar1.dat`（细结构） | Ar II 8 态电子碰撞激发/退激发 | 绑定 P0 已确认的 8 态 NIST 映射；区分碰撞强度/有效碰撞强度/速率；单位、温度网格、阈值、详细平衡、独立对照；项分辨文件不得拆分 J 速率 |
| 1 | OPEN-ADAS ADF04 `cllike_dcg07#ar1.dat`（项分辨） | 仅项级交叉参考与映射证据 | 不得拆分项速率；记录与细结构态差异 |
| 1 | OPEN-ADAS ADF07 `ca09_ar.dat`、`dere07#ar.dat` | Ar→Ar+ 电离对照/Ar II→Ar III 边界 | 电荷通道 ISEL、温度/单位、初末态分辨率；末态分配不足不得构造逐态边 |
| 1 | OPEN-ADAS ADF11 `scd89_ar.dat`、`acd89_ar.dat` | 独立有效电荷态对照 | 仅独立对照；ACD 不得拆入逐态网络；核对温密网格、电荷索引、单位与亚稳分组 |
| 2 | OPEN-ADAS ADF07 `szd97#ar_ar1.dat`（可选） | Ar II→Ar III 边界定量评估 | 三初态/温区/末态缺失标记；不单独宣称截断通过 |
| 2 | 2024 Ar II 作者数据 | Ar II 结构/碰撞候选、交叉核对 | 记录论文题名/DOI、作者、版本、许可范围；逐态映射与不确定度审查 |
| 2 | NIFS AMDIS EXC/ION/REC（Ar/Ar+） | 补充/交叉核对 Ar II 激发、电离、复合候选 | 保存条目书目、理论/实验方法、网格与单位；不直接推断本模型所需通道 |
| 3 | LXCat BSR / Biagi / IST-Lisbon（Ar） | P1 缺口/交叉核对（若需要） | 仅按 LXCat 政策与引用使用；记录版本、URL、检索日期；原始文件不入库 |

接收流程继续遵守 [V010F1 数据接入清单](V010F1_DATA_INTAKE_CHECKLIST.zh.md)：许可归档与本地原始字节 → SHA-256/版本记录 → 解析器兼容性核对（`parse_adf04`/`parse_adf07`/`parse_adf11` 先合成夹具再真实文件）→ 单位/网格/阈值转换 → 8 态唯一映射与 `review_reference` → `kinetic-admission/1` 回执 → 独立科学复核 → 负责人批准。任何未获许可文件保持在本地许可范围外，不标为已批准。

## 3. 待负责人填写的跟进草稿（占位符勿直接发送）

### 3.1 OPEN-ADAS 许可进度询问（可附原申请编号/日期）

主题：Follow-up on pending permission request for specific OPEN-ADAS argon data (non-commercial research)

```text
Dear ADAS Project,

I am [负责人姓名], [职务/机构], writing regarding the permission request
submitted on [原提交日期] for non-commercial research use of specific
OPEN-ADAS argon data in the ArSpecTwin research project. Our request covered
ADF04 Ar+ files (ssh42_cs_ic#ar1.dat, cllike_dcg07#ar1.dat), ADF07 files
(ca09_ar.dat, dere07#ar.dat), and ADF11 files (scd89_ar.dat, acd89_ar.dat).

Could you please confirm the status of our request and, if additional
information is needed, let us know what to provide? We have not downloaded
any OPEN-ADAS files and will not do so before written permission is granted.
We would also appreciate any guidance on whether any low-charge Ar+ -> Ar
radiative or dielectronic recombination data (e.g. ADF08/ADF09/ADF48)
exists outside the public argon catalogue, or whether the authors of
Arnold et al. (J. Phys. B 48, 175005, 2015) should be contacted for ADF09
files.

Thank you for your time.
[负责人姓名 / 邮箱 / 日期]
```

### 3.2 2024 Ar II 作者数据催询

主题：Follow-up: request for Ar II atomic structure / collisional-radiative data for non-commercial research

```text
Dear [作者姓名],

I am [负责人姓名] from [机构], working on a non-commercial research project
for low-temperature argon plasma optical emission diagnostics. On [原请求日期]
we requested the data associated with your 2024 work on Ar II atomic
structure and collisional-radiative modeling ([论文题名/DOI/期刊]).
We would like to confirm whether the relevant level/transition and
electron-impact excitation/ionization data are available, the data version
and citation to use, and the permitted scope for local academic research
(no redistribution or commercial use). We are especially interested in
fine-structure-resolved data for the 8 low-lying Ar II states (3p5 ground
doublet, selected 4s and 4p states) and any documented uncertainty or
validity domain.

Thank you for your help.
[负责人姓名 / 机构 / 邮箱 / 日期]
```

### 3.3 NIFS AMDIS 注册与库申请信息（由负责人本人提交）

- 入口：`http://dbshino.nifs.ac.jp/nifsdb/`（站点说明仅能访问注册时申请的数据库；请以页面最新要求为准）。
- 拟申请：AMDIS EXC（电子碰撞激发截面/速率）、AMDIS ION（电离）、AMDIS REC（复合），目标元素 Ar、离子电荷态 Ar⁺/Ar²⁺（以站点实际分类为准）。
- 用途说明：非商业低温氩等离子体碰撞–辐射模型 Ar II 低能态数据审查；仅本地科研分析与派生对照，不再分发原始数据；按 NIFS 要求致谢并通知发表。
- 负责人需保存：注册确认、批准库列表、使用条款、引用/致谢要求；未获注册前不访问受限数据页。

### 3.4 LXCat BSR / Biagi / IST-Lisbon（如决定申请）

- 先依据 `https://nl.lxcat.net/instructions/how_reference.php` 与再分发政策核对贡献者、引用和数据用途；不将原始文件入库/上传。
- 仅当 P1 缺口（6 条逐级）或交叉核对确有必要时，联系相应贡献者确认本地科研软件集成与发布范围；保存书面答复后再下载导出。

## 4. 收到数据后的验收门禁（P2）

1. 文件级许可与回执归档；原始文件只读保存在授权本地数据根，不入 Git；记录 SHA-256、版本/日期、下载来源。
2. 用既有派生解析器读取真实文件，先核对字段/单位/网格/电荷索引/分辨率；解析器不支持时先扩展并复审，不静默跳过。
3. 所有用于速率的端点必须与 P0 确认的 8 态 NIST 映射一致，并有同源 `unique` 映射与独立 `review_reference`；项级/歧义数据不得拆成单态速率。
4. 完整记录适用域（温度/密度/EEDF/亚稳分组）、不确定度、转换假设与详细平衡；与既有合成/公开参照独立对照。
5. 经独立科学审查与负责人批准后，才可进入新的模型版本或 `kinetic-admission/1` 生产接口；在此之前层 D 维持 `BLOCKED`，不改变 E3 证据边界。

## 5. 当前未完成项

- 未发送本文件中的任何草稿、未进行 NIFS 注册、未下载任何 OPEN-ADAS/BSR/Biagi/IST-Lisbon 文件、未取得 2024 作者数据。
- 2024 论文完整题名/DOI 与既有请求回执仍需负责人补记；仓库当前无法确认其具体文献。
- 本准备文件不改变任何既有 `docs/` 许可记录、数据清单、门禁或生产模型。

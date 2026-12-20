# V0.10-F1 个人科研数据下载与研究操作手册

本手册面向项目负责人在**本地个人科研环境**中独立研究 OPEN-ADAS 原始文件。它是**轨 A（个人科研数据研究）**的操作指南，不是 ArSpecTwin 生产数据接入授权，也不构成任何许可或科学批准。

## 1. 当前状态与下载前置条件

- 据负责人通报（2026-12-20），已向 OPEN-ADAS 提交使用授权申请，并向 2024 年 Ar II 原子结构与碰撞辐射论文作者发送数据请求；截至本手册日期**尚无书面许可或原始数据回传**，仓库无发送回执。
- OPEN-ADAS 条款：下载文件仅限个人使用；商业使用、网站集成或任何形式再分发需 ADAS Project 事先书面许可。项目负责人若已承诺“取得许可前不下载”，**在收到书面许可或权利方明确澄清前暂停下载**。
- 下载前必须复核：① 实际提交的申请内容、目标文件清单与用途范围；② 权利方书面回复（若已收到）允许的文件、用途与保存方式；③ 本手册与最新官方条款没有冲突。
- 即使负责人已获个人使用许可，也不得将文件或受限派生表放入 Git 仓库、云端 Agent、CI、GitHub、公开发布包或演示资源。

## 2. 目录结构（仓库完全分离）

建议本地根目录：`D:/Research/ArAtomicData/`（可换到项目仓库之外的磁盘路径）。

```text
D:/Research/ArAtomicData/
  raw/            # 只读保存的原始文件（未经许可不下载）
  processed/      # 本地分析中间表（仅个人研究目录内）
  receipts/       # 个人下载记录、许可/沟通记录（敏感，不入库）
  notes/          # 分析笔记、问题与书目（不复制原表）
  scripts/        # 负责人本地执行的个人分析脚本
  .venv/          # 可选：独立个人研究 Python 环境
```

- 该目录不得位于 ArSpecTwin 仓库内，不加入任何 Git 跟踪；不将文件复制进仓库 `data/`、`docs/`、`tests/` 或 `reports/`。
- 原始文件只读保存：下载后设为只读；后续分析写入 `processed/`，不覆盖原始字节。
- 不建立绕过项目 `kinetic-admission/1` 的生产数据接口；个人研究结果与 ArSpecTwin 生产准入分别记账。

## 3. 优先研究文件

官方目录：<https://open.adas.ac.uk/element/ar>

| 优先级 | 数据类 | 目录条目 | 拟核对内容 |
|---|---|---|---|
| 1 | ADF04 | `ssh42_cs_ic#ar1.dat`（`element/detail/adf04/copssh%5D%5B18/ssh42_cs_ic%5D%5Bar1.dat`） | Ar II 细结构能级索引、组态/项/J/简并度、自发辐射 A 值、有效碰撞强度、温度网格；与 NIST 态的候选映射 |
| 1 | ADF04 | `cllike_dcg07#ar1.dat`（`element/detail/adf04/cllike/cllike_dcg07%5D%5Bar1.dat`） | Ar II 项分辨数据：项级能级、谱线、有效碰撞强度；项与细结构分辨差异及不可拆分性 |
| 1 | ADF07 | `ca09_ar.dat`（`element/detail/adf07/cadw/ca09_ar.dat`） | Ar 电离系数（ISEL 1 = Ar→Ar⁺，ISEL 2 = Ar II→Ar III）、温度网格、I.P. 与初/末亚稳态索引 |
| 1 | ADF07 | `dere07#ar.dat`（`element/detail/adf07/dere/dere07%5D%5Bar.dat`） | Ar 电离（目录列出多电荷通道）、与 `ca09_ar.dat` 的通道/网格/单位交叉对照 |
| 1 | ADF11 | `scd89_ar.dat`、`acd89_ar.dat`（`element/detail/adf11/scd89/scd89_ar.dat`、`.../acd89/acd89_ar.dat`） | 氩元素有效电离/复合系数：温度/密度网格、电荷态索引、亚稳态分组、单位与独立对照适用域 |
| 可选 | ADF07/ADF11 | `szd97#ar_ar1.dat`、`prb89_ar.dat`、旧版 `scd85/acd85/scd74/acd74` | Ar II→Ar III 边界评估；PRB 辐射功率语义；版本差异 |

文件必须在书面许可覆盖范围内再下载；未列入批准范围的文件先向权利方澄清。

## 4. 下载记录模板（`receipts/`，不入库）

每个文件下载后立即记录（示例字段，值由负责人据实填写）：

```json
{
  "schema_version": "personal-research-receipt/1",
  "file_name": "<原文件名>",
  "catalog_url": "<官方 catalog 链接>",
  "downloaded_at": "<ISO 时间>",
  "downloaded_by": "<负责人>",
  "permission_status": "written_permission_recorded | clarification_pending | not_checked",
  "permission_reference": "<个人许可记录路径或邮件日期>",
  "sha256": "sha256:<原始字节哈希>",
  "bytes": 0,
  "purpose": "<个人研究问题>",
  "header_notes": "<原标题/ARGON/版本/日期>",
  "is_project_admission": false
}
```

- 计算哈希：`python -c "import hashlib,pathlib; p=pathlib.Path('raw/<file>'); print(hashlib.sha256(p.read_bytes()).hexdigest())"`。
- 该记录仅用于个人研究溯源，**不等于** ArSpecTwin `kinetic-admission/1` 回执；后者必须在正式许可归档后按 `V010F_DATA_INTAKE_PREP.zh.md` 与 `V010F1_DATA_INTAKE_CHECKLIST.zh.md` 建立。

## 5. 本地分析流程（个人脚本，不进入仓库）

1. 核对哈希与文件头：记录标题、ARGON、数据类、日期与单位线索；不修改原文件。
2. 用公开格式规范人工/脚本检查：ADF07 的 `NSEL`/`ISEL` 与温度/率表、ADF11 的未分辨/分辨布局与温密轴、ADF04 的能级与跃迁表；对照 `V010F1_ADF_FORMAT_REFERENCE.zh.md` 的字段与单位。
3. 记录观察事实与问题：原始网格方向、缺失值表示、尾部/阈值行为、单位字符串是否存在、项/细结构分辨、末态分配能力。发现与公开规范不一致的结构时保留原始证据，不强行解析。
4. 个人脚本放在 `D:/Research/ArAtomicData/scripts/`，只读 `raw/`，输出到 `processed/` 或 `notes/`；不导入或修改 ArSpecTwin 仓库文件，不调用生产准入接口绕过授权。
5. 不在个人目录之外复制原始数据或整表；笔记中引用数值时控制范围并标明来源与版本。

## 6. 禁止事项与向正式接入的交接

- **禁止**：绕过许可下载/共享；将文件、表格或受限派生数据上传云端、GitHub、Issue/PR、CI、Agent 对话或公开服务；在仓库中新增未授权原始文件；把个人研究结果标为项目已批准数据或用于生产模型；改动 `data/manifests/` 许可状态。
- **交接条件**：收到针对具体文件与用途的书面许可后，由负责人归档许可记录，再按 `V010F1_DATA_INTAKE_CHECKLIST.zh.md` 在授权本地数据根建立正式 `raw/`、`processed/` 与 `kinetic-admission/1` 回执，经科学复核后再进入接入；个人研究阶段的观察不自动升级为项目证据等级。
- 若权利方拒绝或范围不明确，保持暂停并记录决定，不推定许可。

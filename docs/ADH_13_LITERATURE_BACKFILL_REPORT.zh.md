# ADH-13 纸质/报告文献补齐轮次报告

日期：2026-12-24。分支：`codex/adh13-literature-backfill`。本地运行：`f755a78d31a2`（`outputs/akd01-akd07/runs/adh13-f755a78d31a2/`，不入库）。跟踪摘要：[ADH_13_LITERATURE_BACKFILL_SUMMARY.json](ADH_13_LITERATURE_BACKFILL_SUMMARY.json)。本轮为研究/文献补齐，`production_admission=false`；未改基线/生产/冻结契约；原始 PDF与纸质转录仅本地保留、未跟踪。

## 1. 本轮补齐内容

### 1.1 Ochkin 书 Table 5.3 Ar I 亚稳态跃迁纸质转录与 NIST 交叉核验

- 来源：Vladimir N. Ochkin, *Spectroscopy of Low Temperature Plasma*, Wiley-VCH 2009, Table 5.3 (continued), p.253；仅人工转录 Ar I 4s/4s' 亚稳态到 4p/5p/6p 的 13 行跃迁参数（λ、g_l、g_u、A_ul、f_lu）到本地 `data/raw/ochkin_20261224/ochkin_table5p3_ar1_metastable.csv`；未复制书页/图片/正文入库。
- 本地清单：`data/manifests/ochkin_table5p3_ar1_20261224.yaml`（SHA-256 `651d8699…`，local-only，不可再分发）。
- 与本地 NIST 选中跃迁表（AKD-17 identities，NIST 真空波长/当前 A 值）按上下项符号+J+近波长（1 nm 容差）匹配：
  - 13 行中 **11 行匹配**（ArI:T06->T02、T07->T02、T08->T02、T09->T02、T10->T02、T12->T02、T13->T02、T14->T02、T09->T04、T12->T04、T14->T04）；
  - **2 行未匹配**：`5p[5/2]3` 420.067 nm、`6p[3/2]2` 355.43 nm（上态在当前 Ar I 15 态拓扑之外，且所选 NIST 表中无 1 nm 内候选）；
  - 波长差（NIST 真空 − 书中印刷值）：`+0.192–0.250 nm`，包含空气/真空介质差异与印刷舍入；
  - A 值相对差（印刷/NIST）：中位 `3.23%`、最大 `28.6%`；说明纸质表可作来源参考，但属于较旧/舍入二级汇编，不能替代当前 NIST ASD。
- 数据质量与入库：新增源资产 `ochkin_table5p3_ar1_metastable` 通过适配器 `ochkin_print_table_csv` 归一化为 13 条 radiative transition 记录；质量状态 `pending_verification`、`production_admission=false`、不可再分发；目录条目 28→**29**；未写入 53 态基线。

### 1.2 NIFS-DATA 公开报告（纸质/扫描版）检索与登记

从 `https://www.nifs.ac.jp/report/nifsdata.html` 下载并本地保存 5 份公开 NIFS-DATA 报告（均仅本地、未跟踪）：

| 报告 | 标题 | 用途 | 状态 |
|---|---|---|---|
| NIFS-DATA-072 | Hayashi, *Bibliography of Electron and Photon Cross Sections … Argon* (2003) | Ar 电子/光子截面文献目录，用于追溯 Ar I/II 激发态电离与复合论文 | 扫描 PDF 无文本层，未解析 |
| NIFS-DATA-051 | Tawara & Kato, *Electron Impact Ionization Data for Atoms and Ions – updated in 1998* (1999) | 原子/离子电子碰撞电离数据报告，候选 Ar 电离交叉核验 | 扫描 PDF 无文本层，未解析 |
| NIFS-DATA-054 | Kato & Asano, *Comparison of Recombination Rate Coefficients Given by Empirical Formulas for Ions from H through Ni* (1999) | 复合速率经验公式对比，Ar II→Ar I 有效复合参考候选 | 扫描 PDF 无文本层，未解析 |
| NIFS-DATA-014 | Kato, Masai & Arnaud, *Comparison of Ionization Rate Coefficients of Ions from H through Ni* (1991) | 电离速率系数对比 | 扫描 PDF 无文本层，未解析 |
| NIFS-DATA-039 | Tawara (ed.), *Present Status on Atomic and Molecular Data Relevant to Fusion Plasma Diagnostics and Modeling* (1997) | 聚变原子分子数据背景综述 | 扫描 PDF 无文本层，未解析 |

- 说明：这些 PDF 为扫描图像（`pdftotext` 无文本层），不能程序化可靠抽取数值表；本轮只登记元数据、文件存在性与哈希，**未编造/未猜测任何数值表**。
- 下一轮如获 OCR/人工逐页核对条件，优先级：NIFS-DATA-072（找原始 Ar 文献）与 NIFS-DATA-054（有效复合公式对比）→ NIFS-DATA-051/014（电离交叉）。

### 1.3 外部链接与经典纸质资料登记

新增 LiteratureRegistry（11 个来源）与 CLI `literature`：

- HITRAN（`https://hitran.org/`，2026-12-24 可达；登录/引用政策适用；仅分子扩展候选，本轮不下载数值）；
- 莫斯科大学化学系门户（`https://www.chem.msu.ru/`，可达；书中 Table 5.5 分子常数更新来源；未给出深层路径）；
- Wiley 原 Appendix H 链接（当前跳转到 Wiley 商店首页，未直达附录；PDF 未含附录 H 正文；不登记为可用数值资产）；
- NSRDS-NBS-4 (Wiese/Smith/Glennon 1966)、NSRDS-NBS-22 (Wiese/Smith/Miles 1969) 纸质经典汇编登记；当前权威入口仍为 NIST ASD；
- Ochkin 书、5 个 NIFS-DATA 报告（local PDF 元数据）。

## 2. 本轮补齐结论与缺口状态

- **已补齐/可追溯**：Ochkin Table 5.3 Ar I 亚稳态跃迁纸质转录与 NIST 交叉核验（11/13 匹配，量化印刷源差异）；NIFS-DATA 报告与 HITRAN/MSU/Wiley/NSRDS 元数据登记；Data Hub 文献注册/查询/质量门/目录快照链路。
- **未补齐（仍需后续）**：
  - Ar II→Ar I 态分辨 RR/DR/级联：本轮未取得可用数值；NIFS-DATA-054 仅为扫描报告的有效公式对比候选，需 OCR/人工核对；
  - Ar II 4D/4F 与 Ar I 4s/4p 绝对激发态电离：Ochkin Table 5.3 是跃迁概率表，不是激发态电离率；NIFS-DATA-072 提供文献目录，尚需进一步查原文/数字化；
  - 40 对无 A 跃迁与 ADF/NIST 能序冲突：未用纸质数据静默填充，保持原状态；
  - Appendix H 光学常数：链接失效且 PDF 未含正文，仍不可用。
- **边界**：所有纸质转录/扫描报告仅本地保存，未入版本库；未上传/未复制版权页面；所有候选 `production_admission=false`，不自动改写基线。

## 3. 验证

```bash
cd /d/Dev/Projects/ArSpecTwin
PYTHONPATH=. .venv/Scripts/python.exe scripts/run_adh13_literature_backfill.py
PYTHONPATH=. .venv/Scripts/python.exe -m arspectwin.atomic.data_hub literature --kind report
PYTHONPATH=. .venv/Scripts/python.exe -m arspectwin.atomic.data_hub status
.venv/Scripts/python.exe -m pytest tests/test_adh13_literature_backfill.py tests/test_adh12_ionization_source_scenarios.py tests/test_adh11_nifs_data_retrieval.py tests/test_adh10_book_resources.py tests/test_adh_atomic_data_hub.py tests/test_akd47_56_unified_closure.py -q
```

验证结果：定向测试 **21 passed**；架构检查 19/19、依赖边界通过；Ruff、mypy data_hub、verify_textbook 通过。当前分支改动尚未提交/推送，独立审查 `OPEN_PENDING`。

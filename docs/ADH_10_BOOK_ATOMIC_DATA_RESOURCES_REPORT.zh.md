# ADH-10 书籍附录原子数据资源核查与轻量数据管理接入报告

日期：2026-12-24。分支：`codex/ar-cr-full-v1-research`。本地运行：`380a4a879fe9`（`outputs/akd01-akd07/runs/adh10-380a4a879fe9/`，不入库）。跟踪摘要：[ADH_10_BOOK_ATOMIC_DATA_RESOURCES_SUMMARY.json](ADH_10_BOOK_ATOMIC_DATA_RESOURCES_SUMMARY.json)；资源快照：[ADH_EXTERNAL_RESOURCES_SNAPSHOT.json](ADH_EXTERNAL_RESOURCES_SNAPSHOT.json)；资源清单：[adh10_book_atomic_data_resources_v1.0.0.yaml](../data/manifests/adh10_book_atomic_data_resources_v1.0.0.yaml)。本轮只增加公共资源目录与访问核验元数据，未下载/嵌入任何受限或受版权保护的内容，未改生产/冻结契约；`production_admission=false`。

## 1. 书籍与附录范围

- 书目：Hans-Joachim Kunze, *Introduction to Plasma Spectroscopy*, Springer Series on Atomic, Optical and Plasma Physics 56, Springer-Verlag Berlin Heidelberg, 2009；ISBN 978-3-642-02232-6，e-ISBN 978-3-642-02233-3，DOI `10.1007/978-3-642-02233-3`。
- 附录：B.1 Data Centers（pp. 211–212），共列出 9 个原子数据资源中心。正文使用 PDF 仅作本地阅读与公共资源清单提取；原书受版权保护，仓库未保存 PDF、正文摘录或图像。
- 核查日期：2026-12-24。核查方式：公开网页检索（WebSearch/WebFetch）与 HTTP 跳转/状态检查（curl）；记录的是该时点状态，部分站点可能随网络/维护变化。

## 2. 附录 B.1 九个资源逐项核查

| # | 书中资源 | 书中 URL | 当前入口/跳转 | 核查状态 | 与 ArSpecTwin 的接入状态与说明 |
|---|---|---|---|---|---|
| 1 | Weizmann Institute – Plasma Gate | `http://plasma-gate.weizmann.ac.il/DBfAPP.html` | 同 URL；根路径也返回 HTTP 502；HTTPS 连接失败 | `unavailable_at_check`（502） | 仅目录/超链接汇集；当前不可用，保留为遗留目录记录，不从中取数 |
| 2 | NIST – ASD | `http://physics.nist.gov/PhysRefData/contents-atomic.html` | `https://www.nist.gov/pml/atomic-spectra-database`（`https://physics.nist.gov/asd` 亦指向 NIST）；页面标注 ASD ver. 5.12，DOI `10.18434/T4W30F` | `reachable`（200） | **已有本地资产**：`nist_ar_i_vacuum`、`nist_ar_ii_vacuum`、`nist_ar_iii_vacuum`、`akd17_state_mapping_and_nist_transitions`；继续作为能级/波长/A 值主锚点 |
| 3 | NRL – CHIANTI | `http://wwwsolar.nrl.navy.mil/chianti.html` | `https://chiantidatabase.org/` | `reachable`（200） | 公开天体物理原子数据库；以高电离/天体等离子体为主，对低温 Ar I/Ar II 基线非主要来源；本轮不接入数值数据 |
| 4 | Paris Observatory – Stark-B | `http://stark-b.obspm.fr/index.php` | `https://stark-b.obspm.fr/` 302 跳转至 `https://wwwlerma-restricted.obspm.fr/`；页面提示“Access is restricted until January 4th 2027”，仅 obspm.fr 域可用 | `restricted`（302→受限） | 与 Ar I/Ar II 电子/离子 Stark 宽度与位移验证相关；受限期间不绕过、不抓取，记录为 2027-01-04 后或机构访问待复核项 |
| 5 | IAEA – AMDIS | `http://www-amdis.iaea.org` | `https://amdis.iaea.org/`（数据库页 `https://amdis.iaea.org/databases/`） | `access_blocked`（403） | 公开检索显示为 IAEA 原子分子数据门户，但本环境自动访问返回 403；需人工浏览器核查许可后，再评估 Ar II→Ar I 复合/电离数据接入；不绕过访问控制 |
| 6 | NIFS – 原子分子数据库 | `https://dbshino.nifs.ac.jp` | `https://dbshino.nifs.ac.jp/` | `reachable`（200） | **部分已有本地资产**：仅 `nifs_photoabsorption_ar`（Ar I 光吸收 Table III，Milne RR 代理来源）；碰撞截面/电离/复合表尚未接入，列为 P0 缺口优先检索对象 |
| 7 | Harvard-Smithsonian – ADS | `http://www.adsabs.harvard.edu` | `https://ui.adsabs.harvard.edu/` 跳转至 `https://scixplorer.org/?fromADS=true&ads_compat=1`；About ADS 说明向 SciX 扩展 | `reachable`（200） | 书目/引文服务，不是数值数据库；仅作文献与 DOI 溯源，不混入动力学数据集 |
| 8 | University of Strathclyde – ADAS / OPEN-ADAS | `http://www.adas.ac.uk`；开放子集 `http://open.adas.ac.uk` | `https://www.adas.ac.uk/` 与 `https://open.adas.ac.uk/` 均可访问 | `reachable`（200） | **已有本地资产**：8 个 OPEN-ADAS ADF04/ADF07/ADF11 资产（个人研究授权、不可再分发）；遵守现有许可范围与 ADF11 有效系数不可拆态约束；不重复提交 OPEN-ADAS 请求 |
| 9 | Institute for Spectroscopy, Troitsk – BIBL | `http://das101.isan.troitsk.ru/BIBL.HTM` | 同 URL，标题为“BIBL - Atomic Spectra Bibliography Database” | `reachable`（200） | 原子光谱书目数据库；仅作文献溯源，不接入数值速率 |

核查统计：9 项中 `reachable=6`、`restricted=1`、`access_blocked=1`、`unavailable_at_check=1`；已有本地数值资产关联 3 项（NIST、NIFS 部分、OPEN-ADAS），`catalog_only=6`；本轮新增数值数据 `0`。

## 3. 轻量数据管理建设

1. **外部资源清单**：在 `data/manifests/adh10_book_atomic_data_resources_v1.0.0.yaml` 登记书籍元数据与 9 项资源，字段包括书中顺序/描述、书中 URL、当前 URL/跳转、机构、类别、数据类型、访问状态、HTTP 状态、核验方法/说明、许可/访问边界、Ar I/Ar II 相关性、接入状态、关联本地资产 ID 与推荐动作。
2. **ResourceCatalog 模块**：新增 [resources.py](../src/arspectwin/atomic/data_hub/resources.py)，离线读取并校验清单（9 项、顺序连续、状态枚举合法、URL 非空），支持按 `access_status`、`integration_state`、`category` 查询，并把资源映射到 P0/P1 缺口候选。运行时不访问网络，避免不可复现抓取。
3. **Workbench/CLI 接入**：`DataWorkbench.external_resources(...)` 与 CLI 子命令 `resources` 可查询并标记关联本地资产是否存在；`gap_analysis` 新增 `external_resource_candidates`，将 NIST/NIFS/OPEN-ADAS/IAEA AMDIS/BIBL/ADS/SciX 映射至五个固定优先级缺口。`inventory` 记录书籍资源注册表位置。
4. **快照与测试**：生成跟踪摘要与外部资源元数据快照（均只含公开 URL/访问/许可元数据，不含书正文或受限数值）；新增 [test_adh10_book_resources.py](../tests/test_adh10_book_resources.py)，验证 9 项清单、查询计数、许可/访问边界、缺口候选与关联资产完整性。
5. **与既有质量门衔接**：外部资源条目不属于原子过程资产，不进入 CR 数据集；后续若从 NIFS/IAEA/OPEN-ADAS 获取实际数值，仍须经 Source Registry → Adapter → Quality Gate → 候选入库，保持“许可/再分发”“科学准入”“生产准入”分离。

## 4. 对后续缺口攻关的意义

- **P0 Ar II→Ar I 复合**：候选检索入口为 NIFS（REC/碰撞率系数）、IAEA AMDIS（人工浏览器核查后）与 OPEN-ADAS（检查是否已有 ADF08/ADF09 类数据，不重复申请）；在取得数据前仍保持双轨情景，不将 ADF11 有效系数拆为逐态，不做倍率拟合宣称验证。
- **P0 Ar II 4D/4F 与 Ar I 4s/4p 电离**：NIFS/IAEA AMDIS 可提供独立理论/评估交叉；现有受控 FAC 结果继续作为研究候选，绝对单位待批准。
- **Ar I/Ar II 谱线展宽**：Stark-B 是潜在 Ar I/Ar II 宽度/位移对照来源，但当前受限；仅在恢复公开或获得机构访问后核查，不绕过限制。
- **文献/书目**：ADS/SciX、BIBL 与 NIST 书目仅用于溯源与人工审查证据，不产生数值速率。

## 5. 复现命令与验证

```bash
cd /d/Dev/Projects/ArSpecTwin
PYTHONPATH=. .venv/Scripts/python.exe scripts/run_adh10_book_resource_audit.py
PYTHONPATH=. .venv/Scripts/python.exe -m arspectwin.atomic.data_hub resources
PYTHONPATH=. .venv/Scripts/python.exe -m arspectwin.atomic.data_hub resources --access-status restricted
PYTHONPATH=. .venv/Scripts/python.exe -m arspectwin.atomic.data_hub gaps
.venv/Scripts/python.exe -m pytest tests/test_adh10_book_resources.py tests/test_adh_atomic_data_hub.py tests/test_akd47_56_unified_closure.py -q
.venv/Scripts/python.exe -m ruff check src/arspectwin/atomic/data_hub scripts/run_adh10_book_resource_audit.py tests/test_adh10_book_resources.py
.venv/Scripts/python.exe -m mypy src/arspectwin/atomic/data_hub
.venv/Scripts/python.exe docs/textbook/verify_textbook.py
```

验证结果：ADH-10 及既有定向测试共 13 passed；Ruff、mypy（12 个 data_hub 源文件）、verify_textbook 通过。未改生产/冻结契约，未提交/未推送；独立审查仍为 OPEN_PENDING。

## 6. 已知限制

- 访问状态为 2026-12-24 单次检查结果；IAEA AMDIS 的 403 可能由网络/网关限制导致，需人工浏览器复核；Plasma Gate 502 为当时站点状态。
- 未对 9 个资源逐个下载或分析数据集内容；本轮仅完成资源入口、访问边界与接入路径核查，避免绕过许可或引入未授权原始数据。
- 书籍附录链接有历史过期情况（如 CHIANTI 旧 NRL URL、ADS 向 SciX 跳转），本报告同时保留书中 URL 与当前核实入口，供审计追溯。
- 外部资源清单不包含任何受限原始数值；后续数据接入须遵守各源许可、人工审查与质量门。

- **ADH-11 更新**：NIFS 已新增本地公开资产 `nifs_aladdin_ar_ionization`、`nifs_ieej_ar_cross_sections`，NIFS 关联本地资产为 3 个，外部资源关联 ID 总数更新为 15；详见 [ADH_11_NIFS_DATA_RETRIEVAL_REPORT.zh.md](ADH_11_NIFS_DATA_RETRIEVAL_REPORT.zh.md)。

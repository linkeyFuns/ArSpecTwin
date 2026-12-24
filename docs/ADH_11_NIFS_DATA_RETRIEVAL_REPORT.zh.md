# ADH-11 NIFS 公开 Ar 截面数据检索、接入与交叉核验报告

日期：2026-12-24。分支：`codex/ar-cr-full-v1-research`。本地运行：`532feb9ea812`（`outputs/akd01-akd07/runs/adh11-532feb9ea812/`，不入库）。跟踪摘要：[ADH_11_NIFS_DATA_RETRIEVAL_SUMMARY.json](ADH_11_NIFS_DATA_RETRIEVAL_SUMMARY.json)；目录快照：[ADH_ATOMIC_DATA_CATALOG_SNAPSHOT.json](ADH_ATOMIC_DATA_CATALOG_SNAPSHOT.json)。本轮只接入公开可访问的 NIFS ALADDIN / NIFS-IEEJ 数据，原始文件保持本地未跟踪；`production_admission=false`，未改生产/冻结契约，独立审查 pending。

## 1. 本轮检索结果

1. **NIFS ALADDIN（成功）**
   - 入口：`http://dpc.nifs.ac.jp/aladdin/`；Ar 电离检索：`http://dpc.nifs.ac.jp/cgi-bin/ala_srch2.cgi?PR=ION&ELEM=Ar`。
   - 收录 Ar+00 至 Ar+17 基态电离条目；本轮取与 Ar I / Ar II 直接相关的两个评估表：
     - Ar+00（Ar I 基态）电离：`ala_dispdata.cgi?20707+BELI`，50 点，15.8–1e6 eV，ACC=B，DOC=JPCRD-17/88（BELFAST 评估）；
     - Ar+01（Ar II 基态）电离：`ala_dispdata.cgi?20842+BELI`，47 点，27.4–1e6 eV，ACC=B，同一评估来源。
   - 页面明示截面单位 cm²、能量单位 eV；NIFS 要求引用/致谢数据库；原始 HTML 存于本地 `data/raw/nifs_aladdin_20261224/` 未入版本库。
2. **NIFS/IEEJ 推荐 Ar 碰撞截面集（成功）**
   - 入口：`http://dpc.nifs.ac.jp/DB/IEEJ/`，数据：`http://dpc.nifs.ac.jp/DB/IEEJ/datafiles/Ar/Ar.dat`。
   - 来源：IEEJ Technical Report #853（2001）；共 8 个过程：弹性动量转移、6 组电子激发、电离；能量 eV、截面单位 $10^{-16}\ \mathrm{cm}^2$；本地文件 5.6 KB，未跟踪。
   - 激发通道为 IEEJ 分组标签，不能作为态分辨映射；仅作独立交叉核验候选。
3. **NIFS 新 Rails AMDIS 数据库（未取得数据）**
   - `https://dbshino.nifs.ac.jp/nifsdb/` 可访问并列出 AMDIS ION/EXC/REC 等数据库；但简单检索表单为 JavaScript 画布交互，直接 POST `/nifsdb/amdis_rec/find` 返回“Found 0 Title(s) bad argument ... Data Not Found”，未取得 Ar 重组数据；未伪造数据、未绕过站点限制，需人工浏览器/按站点要求核查注册与检索。
4. **其他来源状态**：IAEA AMDIS 仍返回 HTTP 403；Stark-B 受限至 2027-01-04；Plasma Gate 仍 502；均未绕过。

## 2. Atomic Data Hub 接入

- 新增本地原始资产 2 个并注册 Source Registry：
  - `nifs_aladdin_ar_ionization`：raw_source，ArI/ArII 基态电离截面（HTML 表），adapter `nifs_aladdin_html`；单位换算 $\mathrm{cm}^2 \to \mathrm{m}^2$ 因子 $10^{-4}$；显式 ground-state 电荷映射（Ar+00→ArI:T01、Ar+01→ArII:T01），无激发态映射。
  - `nifs_ieej_ar_cross_sections`：raw_source，ArI 8 过程截面；adapter `nifs_ieej_ascii`；单位换算 $10^{-16}\ \mathrm{cm}^2 \to \mathrm{m}^2$ 因子 $10^{-20}$；分组激发标签不自动映射到 CR 态。
- 新增派生归一化候选 `derived_nifs_ar_ionization_rates`：由上述公开截面经 Maxwell 积分得到的 1.0–4.5 eV 电离速率候选表（本地运行 CSV）；质量状态 `pending_verification`、`B_reference_scope`、`production_admission=false`。
- 两个原始资产质量门均通过 error 级检查（文件存在、单位、网格严格递增、有限非负、阈值合法），但保持 `pending_verification`；许可字段为 `public_scientific_data_with_review`，再分发 `review_required`，许可与科学准入/生产准入分离。
- 目录由 25 条更新为 **28 条**（占位记录/派生候选/新原始资产）；`docs/ADH_EXTERNAL_RESOURCES_SNAPSHOT.json` 中 NIFS 关联本地资产由 1 个增至 3 个（photoabsorption、ALADDIN、IEEJ），外部资源关联总数 13→15。
- 原始数据与清单：`data/manifests/nifs_aladdin_ar_20261224.yaml`、`data/manifests/nifs_ieej_ar_20261224.yaml`；代码：[nifs_adapters.py](../src/arspectwin/atomic/data_hub/nifs_adapters.py)、[registry.py](../src/arspectwin/atomic/data_hub/registry.py)、[adapters.py](../src/arspectwin/atomic/data_hub/adapters.py)、运行器 [run_adh11_nifs_data_retrieval.py](../scripts/run_adh11_nifs_data_retrieval.py)。

## 3. Maxwell 速率交叉核验（地面态/分组通道，仅研究候选）

对截面采用从首个正截面点到 $\min(E_{\max},1000\ \mathrm{eV})$ 的 20000 点对数加密插值，再做 Maxwell 积分；不做低能外推。ADF07 对照为 `dere07` selection-1（Ar I 基态）与 `szd97` selection-1（Ar II 基态）。

| 项目 | 2 eV 速率（m³/s） | 与 ADF07 2 eV 比值 | 1.0–4.5 eV 比值范围 |
|---|---|---|---|
| ALADDIN Ar I 基态 | `1.7468e-17` | `3.546` | `1.512–4.328` |
| ADF07 Ar I 基态（dere07） | `4.9261e-18` | 1 | — |
| ALADDIN Ar II 基态 | `4.1742e-20` | `2.788` | `1.606–11.727` |
| ADF07 Ar II 基态（szd97） | `1.4970e-20` | 1 | — |
| IEEJ Ar I 电离 | `9.4372e-18` | `1.916` | `1.090–2.179` |
| IEEJ / ALADDIN Ar I | — | `0.540` | `0.396–0.734` |

结论与限制：

- 两个独立公开评估/编译源与 ADF07 基态率在 2 eV 相差约 2–4 倍，在低温端 Ar II 差异更大（阈值/形状差异），说明“基态电离速率”本身存在显著来源离散度；不能用来声称基态已闭合，也不应用倍率拟合强行统一。
- ALADDIN 仅含 Ar I/Ar II 基态；IEEJ 仅 Ar I 分组通道；两者均不能替代 Ar I 4s/4p、Ar II 4D/4F 激发态电离数据，也不能解决 Ar II→Ar I 复合缺口。
- 本轮将新来源作为研究候选与 ADF07 并列保留，不改动 53 态基线；后续若需纳入 CR 情景，须显式作为来源情景并完成人工审查。

## 4. 验证与复现

```bash
cd /d/Dev/Projects/ArSpecTwin
PYTHONPATH=. .venv/Scripts/python.exe scripts/run_adh11_nifs_data_retrieval.py
PYTHONPATH=. .venv/Scripts/python.exe scripts/run_adh10_book_resource_audit.py
PYTHONPATH=. .venv/Scripts/python.exe -m arspectwin.atomic.data_hub catalog --action query --process ionization
.venv/Scripts/python.exe -m pytest tests/test_adh11_nifs_data_retrieval.py tests/test_adh10_book_resources.py tests/test_adh_atomic_data_hub.py tests/test_akd47_56_unified_closure.py -q
.venv/Scripts/python.exe -m ruff check src/arspectwin/atomic/data_hub scripts/run_adh11_nifs_data_retrieval.py tests/test_adh11_nifs_data_retrieval.py
.venv/Scripts/python.exe -m mypy src/arspectwin/atomic/data_hub
.venv/Scripts/python.exe docs/textbook/verify_textbook.py
```

验证：ADH-11 及既有定向测试共 **15 passed**；Ruff、mypy（13 个 data_hub 源文件）、verify_textbook 通过；原始下载文件仅本地存在，未提交/未推送；独立审查仍为 `OPEN_PENDING`。

# R4.9.4 综合氩研究候选

`crv13_mcelroy45_r494_integrated_research_candidate` 是面向 Ar I/Ar II 的碰撞辐射（Collisional-Radiative，CR）研究候选。它包含 585 个能级、262,978 个动力学过程和 82,655 条辐射跃迁。数据集 SHA-256 为 `eb1943c1e99e89e3f7a9c807347347ea2f3a4f3453e690d6c70be93673deaff5`。可运行 1.0–4.5 eV 的 15 个输入节点，适用性仍由科学验证判据确定。

## 原子数据

- 4,219 条历史 FAC82 跃迁均与锁定的 FAC 原表和原始 AKD-82 数据集逐条匹配。综合候选以 `fac-akd82-network-tr-verified` 标识来源。A 值沿用原表。
- 57 条与 NIST 有差异的记录中，上能级能量差为 0.02937–0.21893 eV，13 条另有分支指纹置信度不足。采用 NIST 数值前需核定两端能级身份，并联动核对波长、能级能量和碰撞阈值。该数据集将其保留为来源已核对的 FAC 研究跃迁。
- 在 R4.9.3 高态校准的 TR/CI/TBR、基态和 4s/4p 激发基础上，从锁定的 R4.9.2 候选叠加 17 对 Puech 和 1,204 对 FAC 低态激发与去激发。组装核对两份父数据的能级、过程契约与重叠通道。两次组装产生相同字节。

## 同源物理验证

| 项目 | 结果 |
| --- | --- |
| 24 个工况 × 3 个截断层级 | 72/72 数值接受。物理判据为节点 1/12、两种离网格各 0/6。仅 1 eV 准中性节点通过。 |
| 可见至近红外最大截断变化 | C10→E15 为 15.12%，E15→E20 为 15.97%。最差工况均为 1.125 eV 准中性、对数温度插值。 |
| 截断主要失败项 | 净高态有效速率变化判据在 C10→E15 有 23/24 工况失败，在 E15→E20 有 12/24 工况失败。逐行判定见 `truncation.json`。 |
| ADF11，18 个固定电子密度点 | 最大价态份额差为 0.54778，位于 1.5 eV、10¹⁶ m⁻³。1.0 eV、10¹⁶ m⁻³ 的 Ar II 为 0.2365%，ADF11 为 3.0890%。 |
| ADF15，三个固定电子密度点 | 811.75 nm 为参考光子发射系数的 3.031–3.807 倍，750.59 nm 为 0.413–0.484 倍。按总中性 Ar I 密度和电子密度归一化。 |

低密度 1 eV 工况的净通量前两位为 Ar I 基态至 Ar II 的 T01/T02 电离。F019 回流在多个工况位居净通量前列，T07→Ar II T01 和 T15→Ar II T02 态对分别影响 811.75 nm 与 750.59 nm。`science-validation.json` 保存了同时按净通量、两条线和 Ar II 份额灵敏度排序的候选清单及现有机制。

上述激发态对已有碰撞电离、辐射复合和三体复合。现有双电子复合（Dielectronic Recombination，DR）采用 Arnold 2017 逐母态总率，终态集中在 Ar I 基态。在低密度 1 eV 工况，F019 从 Ar II T01 获得的辐射复合通量约为 7.62×10¹¹ m⁻³ s⁻¹，对应电离通量约为 7.21×10⁸ m⁻³ s⁻¹。补缺应首先核对这一量级差会否随新态分辨数据改变。Arnold 等公布了低价氩离子的 ADF09 计算和拟合系数。已查阅论文和 OPEN-ADAS 的氩目录，本轮未取得可核对这些中性终态、温度网格和输入身份的表。价态补缺维持待验收。 [本地母态总率验证](AKD_104_FOURTH_ROUND_REPORT.zh.md) · [Arnold 等，2015](https://doi.org/10.1088/0953-4075/48/17/175005) · [OPEN-ADAS 氩目录](https://open.adas.ac.uk/element/ar)

## 复算与交付

在项目根目录运行。归档的严格逐值复算使用单线程 OpenBLAS。

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
$model = 'crv13_mcelroy45_r494_integrated_research_candidate'
$root = 'outputs/r4-9-4'
./.venv/Scripts/python.exe -m scripts.r494_integrated_candidate
./.venv/Scripts/arspec.exe cr-restore --model-id $model --asset-root "$root/asset-root"
./.venv/Scripts/arspec.exe cr-research --model-id $model --asset-root "$root/asset-root" --te 1.5 --ne 1e17 --out "$root/cli-replay.json"
./.venv/Scripts/python.exe -m scripts.r47_truncation_replay --candidate-dataset "$root/integrated/dataset.json" --out "$root/truncation-replay.json"
./.venv/Scripts/python.exe -m scripts.r494_science_validation --dataset "$root/integrated/dataset.json" --sha256 eb1943c1e99e89e3f7a9c807347347ea2f3a4f3453e690d6c70be93673deaff5 --out "$root/science-replay.json"
```

| 本地证据 | SHA-256 |
| --- | --- |
| `integrated/manifest.json` | `8b044893a3fef0a2d4c76aa4c1cbbbc0103bd2d77ead0ba83a85a91696d01a07` |
| `integrated/radiative-audit.json` | `d4cf6e5535461d769a379605a8e7be2ce760aece95dc0941aae4965397859f40` |
| `truncation.json` | `1e060d47d03184f570eb4bf4359cd4bd79fc35fca17f7bf09b877b8f1a3fe4fd` |
| `science-validation.json` | `0282ec7547dea3aa831af36c3f71e19cb3f5d544edeff63618c443010bef5b8a` |
| `archive-replay.json` | `2999c3f74936fae52dc29f22f0e0f31726a0cf283dbde70fa82e9b91eb896eee` |
| `history-assets.json` | `091423f3e93b35a61e1d8c64fd672b1dd9e049d8ecd936b8dda897a56c0c3104` |

工作台通过 `ARSPECTWIN_CR_ASSET_ROOT` 解析显式资产根。在「氩 CR 模拟」选择 **R4.9.4 Ar I / Ar II integrated research candidate**。CLI 与真实浏览器均完成计算。浏览器保存、刷新后加载和复算通过。API 使用 CLI 结果创建归档 `41719354259c`，在新进程和第二个显式资产根逐项复算通过。批处理三个工况首次全部完成，第二次全部按哈希复用。

Python 定向测试 69 项通过，覆盖原子动力学、架构与归档。全栈验证的 48 项后端测试、前端 lint 和生产构建通过。Ruff、mypy、导入边界与教材验证通过。Chromium 对该候选的工作台及归档端到端用例通过。

在项目根目录设置显式资产根后，可复现选定候选的浏览器验收。

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
$env:ARSPECTWIN_CR_ASSET_ROOT = (Resolve-Path outputs/r4-9-4/asset-root).Path
$env:ARSPECTWIN_E2E_CR_MODEL = 'crv13_mcelroy45_r494_integrated_research_candidate'
npm --prefix frontend exec -- playwright test e2e/r3_1_cr_workflow.spec.ts --grep 'default CR workspace'
```

## 历史测试资产

历史 4s 混合测试因三个 NGFSRDW 文件当前哈希与登记不符而被源身份检查拦截。登记的三个 LXCat 导出地址均返回 HTTP 404，已搜索本地报告、输出和下载备份。M1 的 ridge、summary ridge 和 branch ablation 三个冻结报告目录也缺失。恢复须使用原始归档中匹配登记哈希的文件。原始文件和历史参考保持只读。

无过滤全量 pytest 完成，4,465 通过、81 失败、62 错误、38 跳过。按本仓库 CI 的五类标记回算，无这些本地依赖标记的用例为 4,179 通过、38 跳过，143 个失败或错误全部属于本地依赖用例。其中包括冻结报告缺失、原始数据哈希不符和既有 M10 源码哈希不符。`pytest.xml` 为完整结果，`test-classification.json` 记录逐项标记及失败原因，其 SHA-256 为 `597fda5c05c94f60c964c4ffca964ef88ad7d9cfbd66dccfa457004e7ee3f7e4`。

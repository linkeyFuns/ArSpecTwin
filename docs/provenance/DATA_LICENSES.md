# 数据、文献与依赖许可清单

核对日期 2026-12-01。记录本地用途和发布前的证据需求，许可证结论以具体来源、版本和使用方式为准。 [English](DATA_LICENSES.en.md)

| 来源 | 仓库证据与当前边界 |
|---|---|
| NIST ASD 5.12 | Ar I 快照的版本、访问日期、原始和处理哈希已登记，650–950 nm 选择来自本地过滤。仓库清单标明再分发或商业使用前需审查。保存的第三方参考与标准数据条款需按具体产物核对。 [本地清单](../../data/manifests/ar_i_4p4s_650_950_v0.1.0.yaml) · [NIST ASD](https://www.nist.gov/pml/atomic-spectra-database) · [NIST 权利政策](https://www.nist.gov/open/copyright-fair-use-and-licensing-statements-srd-data-software-and-technical-series-publications) |
| McElroy 2024 Ar II ADF04 ITYP=3（`ar_ii_correct_bp_3.dat`，DOI 10.1016/j.jqsrt.2024.109080） | 任务记录日期 2026-12-27 的作者授权声明允许商业及非商业使用、须引用 DOI（原通信日期未单独提供，依据已写入来源记录）；登记原始 ZIP/DAT 文件名、字节数 5,772,799、SHA-256 `2326a928c4cb42478844e59eafa69d3604003bc48b6b22d55472b086d6791100`、20 温度与预期计数。原始 DAT 仅本地保存、不入库；仅用于显式研究候选，不改变默认 `crv12_306state`。 [来源记录](../MCELROY_2024_AR2_SOURCE_RECORD.json) · [清单](../../data/manifests/mcelroy_ar2_2024.yaml) · [JQSRT DOI](https://doi.org/10.1016/j.jqsrt.2024.109080) |
| LXCat Puech Ar | 有本地下载哈希、贡献者和过程映射记录，现行项目清单关闭再分发和商业使用。 [Puech 清单](../../data/manifests/lxcat_puech_ar_complete_20260911.yaml) |
| LXCat NGFSRDW Ar | 清单保存各文件、日期、过程 ID、论文与未审查状态。近阈值策略影响速率，34/40 的已覆盖过程并不代表所有数据均已验证。现行项目清单关闭再分发和商业使用。 [NGFSRDW 清单](../../data/manifests/ar_i_ngfsrdw_stage157_v0.1.0.yaml) · [LXCat 再分发政策](https://nl.lxcat.net/instructions/redistribution.php) |
| OPEN-ADAS（ADF04/ADF07/ADF11 候选；ADF08/ADF09/ADF48 缺口） | 仅公开目录、条款与说明页只读核对（2026-12-19）；无本地数据文件、无字节与哈希记录、无书面许可（截至 2026-12-20 无书面回复）。下载文件仅限个人使用；商业使用、网站集成与再分发（含受管数据库、随代码分发、公开网站）需 ADAS Project 事先书面许可，非商业科研集成按个案书面协议。氩目录无低电荷 Ar II → Ar I ADF08/ADF09/ADF48 条目。负责人通报已于 2026-12-20 向 OPEN-ADAS 提交使用授权申请并向 2024 Ar II 论文作者请求数据，等待回复；仓库未保存发送回执。注（2026-12-24）：负责人授权按个人科研条款本地下载 5 个候选文件，已登记来源/哈希/授权范围与非生产边界；原始文件仅本地不入库，仍未获书面再分发/商用许可，详见 [OPEN-ADAS 个人科研下载记录](../AKD_OPEN_ADAS_PERSONAL_USE_RECORD.json)；本行前文保留 2026-12-19/20 核对时状态。 [V0.10-E 后续核对与许可草稿](../V010E_LOW_CHARGE_RECOMBINATION_LICENSE.zh.md) · [OPEN-ADAS 条款](https://open.adas.ac.uk/terms-and-conditions) · [ADAS 联系页](https://www.adas.ac.uk/contact.php) |
| BOLSIG+ 与派生速率 | 记录求解器版本、截面贡献者、输入/输出哈希和适用区间。发布工具及其生成物分别核对原数据和工具条款。 [项目策略](lxcat_adapter_policy.md) · [求解器来源](https://master.lxcat.net/solvers/BOLSIG%2B/index.php) |
| Ochkin 2009、SR430 手册 | 当前用于参考和链接。模型参数需区分厂家规格、用户标定与合成假设。 [Ochkin 出版说明](https://www.wiley-vch.de/de/fachgebiete/naturwissenschaften/physik-11ph/atom-u-molekuelphysik-11ph9/spectroscopy-of-low-temperature-plasma-978-3-527-40778-1) · [SR430 手册](https://www.thinksrs.com/downloads/pdfs/manuals/SR430m.pdf) |
| 用户实验与合成数据 | 实验数据保留所有者、授权范围、处理记录和校准来源。合成产物的发布范围还取决于上游输入。现有选择及原始数据仍按原清单处理。 |

软件源代码采用 MIT 许可（根目录 `LICENSE` 与 `pyproject.toml` 已统一，2026-12-29 R3.2 负责人决策 1A）。代码许可与本表所列第三方原子/文献/实验数据许可**完全独立**，不包含 `OPEN-ADAS`、`LXCat`、作者授权数据或其他受限数据的再分发权。开发环境元数据显示 Pydantic、PyYAML、Typer、pytest 为 MIT，NumPy 安装包提供组合许可证表达式，SciPy 和 Matplotlib 使用各自附带通知。发行前需从锁定环境收集全部直接、传递、打包依赖和嵌入资产的许可证文本，复核代码版权、数据与派生产物、文献/图稿和仪器说明书的分发范围。 [包配置](../../pyproject.toml) · [来源总表](references.yaml) · [当前数据策略](third_party_data.yaml)

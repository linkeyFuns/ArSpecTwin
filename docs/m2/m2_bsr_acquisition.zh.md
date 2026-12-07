# BSR原始截面获取与隔离核对

2026-10-27 · BSR1–3完成（获取及软件核对） · [English](m2_bsr_acquisition.en.md)

已按用户“同意，仅科研用途接受并继续下载”的授权接受当前LXCat条款，取得过程62339的原始TXT。原始字节保存、解析及独立核对完成；能量体系的物理兼容性尚未确认，数据保持隔离候选状态，没有纳入生产输入。

## 实际取得的数据

| 项目 | 原文件及核对结果 |
|---|---|
| 数据库/选择组 | BSR / BSR-500；数据库2、初态9049、过程62339 |
| 过程 | `Ar(4s[3/2]1) -> Ar(4p[1/2]0)` |
| 源更新时间 | 2016-05-29 13:48:12 |
| 本次取得 | 2026-10-27；准确UTC时间见retrieval.json |
| 原文件 | 11783字节、211个采样点 |
| 单位 | eV、m²，COLUMNS及格式说明一致 |
| 标称能量损失 | 1.772000 eV；原文件格式说明称其名义上为阈值 |
| 原始网格范围 | 1.771330–288.377 eV；首点截面为零 |
| 本地能级差 | 13.27303810−11.62359272＝1.64944538 eV |
| 标称损失−本地能级差 | 0.12255462 eV |
| 首点−本地能级差 | 0.12188462 eV |
| 标称损失−首点 | 0.000670 eV |

原数组只保存在[独立候选目录](../../data/raw/bsr_candidates_20261027_v0.1.0)，报告不复制表数组。[retrieval.json](../../data/raw/bsr_candidates_20261027_v0.1.0/retrieval.json)保存原文件SHA256、实际下载URL、HTTP状态和UTC时间。既有`data/raw/*`规则已忽略该目录，无需改变版本管理配置。

## 标识与物理适用性

候选初态为本地1s4：`ar-i-level-f4ac4537279e`，构型`3s2.3p5.(2P*<3/2>).4s`、项`2[3/2]*`、J=1；末态为2p5：`ar-i-level-cb6d4c21a2b3`，构型`3s2.3p5.(2P*<3/2>).4p`、项`2[1/2]`、J=0。按壳层、jK、J核对候选对应，源标签未带撇号，不与另一母项的`4p'[1/2]0`混同。这不等于数值能量匹配已经成立。

原始文件也给出1.772 eV，差异并非网页显示独有。导出文件没有解释该值与本地能级差不一致的原因，也没有提供转换至本地能量轴的明确规则。舍入、理论能级修正或标签错误均未证实，不能作为结论。

首点稍低于源标称损失，不代表覆盖了本地起始区间；相对于本地阈值，仍有0.12188462 eV未覆盖。末点以上亦无该原表样本。首点为零不能作为缺失区间为零的依据。本轮未平移能量轴、补零、外推或放宽匹配容差；未计算总Maxwell平均、反向系数、CR或光谱。

## 获取路径与权限

从[官方初态入口](https://us.lxcat.net/data/preselect.php?a=1&b=9049&d=2&t=cs)只选择62339。接受条款后返回已勾选过程页，再提交同一选择才到输出准备页；按页面实际刷新行为取得缓存页TXT链接。下载使用PowerShell默认TLS证书校验，未使用账号、关闭TLS或绕过人机验证。

[LXCat条款](https://us.lxcat.net/instructions/how_reference.php)要求正确引用，并限制第三方再分发与商业使用。用户授权仅覆盖本项目科研获取/使用，不是ADR-0007科学审查批准。[terms-consent.json](../../reports/m2_bsr_acquisition_20261027_v0.1.0/terms-consent.json)保留用户原话。旧pending-terms.json及旧checkpoint保留为接受前历史记录，最新结果见[acquisition-audit.json](../../reports/m2_bsr_acquisition_20261027_v0.1.0/acquisition-audit.json)。

原文件要求引用BSR database, www.lxcat.net, retrieved October 27, 2026；过程注释引用O. Zatsarinny、Y. Wang、K. Bartschat，Electron-impact excitation of argon at intermediate energies，Physical Review A 89, 022706 (2014)，[DOI](https://doi.org/10.1103/PhysRevA.89.022706)。数据库另要求引用2006年BSR代码论文和2013年方法综述，完整书目信息保留于本地原文件头。一般数据库精度说明不能证明本条目与本地能级一致。

## 实际验证与限制

执行目录为项目根目录，Python为`.venv-engineering-20261023/Scripts/python.exe`，`PYTHONPATH=src`。

| Python后参数 | 实际结果及覆盖 |
|---|---|
| `-B -X utf8 reports/m2_bsr_acquisition_20261027_v0.1.0/audit.py` | 成功：211行独立表区提取与现有解析器逐点一致；有限性/非负/严格递增、单位、唯一目标、J/构型/项及三原输入哈希通过；HTML数据伪页和反序网格均实际拒绝 |
| `-B -X utf8 -m pytest tests/test_lxcat_parser.py -q -p no:cacheprovider --basetemp=.pytest-bsr-acquisition-20261027` | 3 passed in 1.87s；既有合成格式、单位、映射/失配拒绝测试，不证明BSR物理准确性 |
| `-m ruff check reports/m2_bsr_acquisition_20261027_v0.1.0/audit.py` | All checks passed |
| `-m ruff format --check reports/m2_bsr_acquisition_20261027_v0.1.0/audit.py` | 1 file already formatted |

[交付检查点](../../reports/m2_bsr_acquisition_20261027_v0.1.0/completion-checkpoint.json)绑定实际文件及哈希。审计脚本独占创建结果，重核对时应使用新输出版本。自审确认未改生产解析器、科学输入、算法、质量门槛或复制数组到报告。未运行mypy、全库、CI或新物理计算，未commit/push。

下一步对照BSR原论文状态排序/能量定义与提供方元数据，解释62339的1.772 eV来源，判断是否存在有依据的能量对应方式；解释前保留候选。推荐Sol高推理。本轮完成数据取得及问题定位，尚未补齐完整速率或提升反演精度。

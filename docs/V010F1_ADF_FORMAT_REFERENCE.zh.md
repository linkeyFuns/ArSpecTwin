# V010F1 公开 ADF 格式技术说明（ADF04 / ADF07 / ADF11）

依据公开 ADAS 手册附录（访问日期 2026-12-20）：

- ADF04：<https://open.adas.ac.uk/man/appxa-04.pdf>（resolved specific ion data collections，17 Nov. 2002 文本）
- ADF07：<https://open.adas.ac.uk/man/appxa-07.pdf>（direct resolved electron impact ionisation data collections）
- ADF11：<https://open.adas.ac.uk/man/appxa-11.pdf>（iso-nuclear master files）

本说明明确区分**官方格式规范事实**、**本项目的实现子集假设**与**待真实文件确认的问题**。本轮未下载真实 OPEN-ADAS 数据文件；`src/arspectwin/atomic/adf_parsers.py` 只用原创合成夹具验证（部分结构与数值改编自公开手册示例，仅用于格式测试，不代表真实 Ar 数据），不宣称已验证真实 ADAS 文件兼容性。

## 1. ADF04：特定离子分辨数据集合

### 1.1 官方格式规范事实

- 用途：给定离子的低能级能量、辐射与电子碰撞数据；包含自由电子复合/电离/电荷交换数据块。数据行基本结构（Table B4c）：
  - 头行：`SYM, IZ, IZ0, IZ1, STRG1`，格式 `1a3,i2,2i10,1a75`；`SYM` 为 `##+` 形式元素符号，`IZ` 为离子电荷，`IZ0` 为核电荷，`IZ1` 为离子电荷 + 1（均按手册变量表原文）；`STRG1` 可给电离势（cm⁻¹）与可选母项列表。
  - 能级记录（直到 `IND=-1`）：`IND, CFG, IS, IL, C8, STRG2`，格式 `i5,1x,1a18,1x,i1,1x,i1,1a8,1a56`；`IND` 能级索引，`CFG` 组态，`IS` 多重度 `2S+1`，`IL` 总轨道角动量，`C8`/`(XJ)` 统计权重或 J 相关字段，`STRG2` 含 `WNO` 激发能（cm⁻¹，相对最低能级）及可选母项/分数亲缘（高级代码用；本实现只接受单个数值 `WNO`，母项/分数亲缘扩展显式拒绝）。`-1, STRG3` 结束能级表（裸 `-1` 亦接受），`STRG3` 可选轨道能（Ryd）。
  - 控制行：`ZEFF, ITYP, STRG4`，格式 `f5.1,i5,6x,1a112`；`ITYP=1` 为碰撞强度 Ω 随阈值参数 X，`ITYP=3` 为有效碰撞强度 Upsilon 随电子温度（**单位 K**，最多 `MAXT=14`），`ITYP=4` 保留给非 Maxwellian 速率。
  - 跃迁表：反复 `CCODE, INDU, INDL, STRG5`（`1a1,i3,i4,1a128`）；`CCODE` 区分激发（空、`1`、`2`、`3` 等）、复合/电荷交换/电离等类；`STRG5` 首值对激发为 Einstein A 值（s⁻¹），随后每个温度一个无量纲 Upsilon，可带可选 Bethe 高能极限 `BETL`（手册限定 ITYP=3 的空白/`1`/`2` 类；本实现对 `3` 类携带 `BETL` 报错）。结束标记为 `-1` 与 `-1 -1`。
  - 误差块位于注释区（`C+++ERROR specification start++++++` 至 end），提供跃迁类/能级范围/百分比误差；高级母项、Bethe 点、阈值参数等字段由复杂代码使用。
- 细结构与项分辨：`CFG`/`C8`/`(XJ)` 记录具体项或总 J；项分辨文件将多个精细结构态合并，不得用其速率直接拆分到单一精细结构上态。`ITYP=1` 的能量网格为阈值参数，`ITYP=3` 为电子温度（K），两者不可混用。

### 1.2 本项目实现子集（`parse_adf04`）

- 支持：基础固定列布局、`ITYP=3` 单温度表（1–14 个正值，严格递增）、空/`1`/`2`/`3` 激发类跃迁、`STRG1` 为空或仅数值、`STRG2` 仅单个数值（激发能 cm⁻¹）、A 值与 Upsilon 数量与温度数一致（可选 Bethe 极限，仅空白/`1`/`2` 类）。
- 显式拒绝（不猜测）：`ITYP≠3`、`STRG1` 母项列表或 `STRG2` 中字母/括号/多余数值、非激发跃迁类（`r/h/i/s/l/p`）、`CCODE=3` 携带 `BETL`、未知/重复能级索引、缺失结束标记、非注释尾随内容。
- 当前不解析：误差块内容（位于注释区，按注释跳过而不视为已解析）、高级母项/轨道能扩展语义、`ITYP=1/4`、电离/复合/电荷交换子块。
- 单位保持原样：温度 K、激发能 cm⁻¹、A 值 s⁻¹、Upsilon 无量纲；不做 cm⁻¹→eV、K→eV 或 Upsilon→速率换算。

### 1.3 待真实文件确认

实际 Ar II 候选文件的 `STRG2` 母项布局、`ITYP` 取值、系数类型、可选 `BETL`/Bethe 极限、`CCODE` 组合、注释/错误块与换行方式需在获得书面许可与原文件后逐项核对；本子集当前不声称兼容全部 ADF04 变体。

## 2. ADF07：直接分辨电子碰撞电离系数

### 2.1 官方格式规范事实

- 用途：电子碰撞电离速率系数，可选初/末亚稳态分辨。数据行：
  - `NSEL, TEXT`：`i5,4x,'/',1a38,'/'`，`NSEL` 为反应块数。
  - 每个 `ISEL`（1..NSEL）：
    - 头行：`SYMB, IZ, SYMB IZ1, NTE, BWNO, METI, METF, ISEL`；示例字段以 `/` 分隔：`BE+ 0/BE+ 1/ 24/I.P. = 75192.3/ICODE = 1/FCODE = 1/ISEL= 1`。
    - `TEV(IT)`：`NTE` 个电子温度（**eV**），最多 24 个，每行最多 6 个（`6e10.3`）。
    - `SZD(IT)`：对应零密度电离速率系数（**cm³ s⁻¹**）。
- 变量：`SYMB` 元素符号，`IZ` 初始离子电荷，`IZ1` 末态离子电荷，`NTE` 温度数，`BWNO` 有效电离势（cm⁻¹），`METI`/`ICODE` 初态亚稳态索引，`METF`/`FCODE` 末态亚稳态索引，`ISEL` 跃迁序号；示例文本以 `ICODE`/`FCODE` 标注。

### 2.2 本项目实现子集（`parse_adf07`）

- 要求 7 段 `/` 分隔头行；同时接受 `ICODE`/`METI` 与 `FCODE`/`METF` 两种标签写法（规范示例与变量表差异）。
- 校验：末态电荷 = 初态电荷 + 1；`NTE` 1..24；电离势正值；温度正值且严格递增；速率非负有限；`ISEL` 限于 1..NSEL、唯一且与块序一致；Fortran `D/d` 与省略 `E` 的指数格式（如 `1.000D+00`、`1.20+01`）可解析；尾随内容仅允许空行或 `C` 注释。
- 不解释亚稳态物理标签（只保留索引）；不做 cm³ s⁻¹→m³ s⁻¹ 或温度转换；不推断缺失速率。

### 2.3 待真实文件确认

真实文件头行的空白、标签拼写（`ICODE`/`METI` 等）、每行数字列数、是否存在前导注释或附加字段，以及 Ar 文件的实际 `ISEL` 与亚稳态索引等值，需以获准文件核对；当前仅证明符合公开基本结构的合成夹具（部分结构改编自公开手册示例，不代表真实 Ar/ADAS 数据）。

## 3. ADF11：等核主文件

### 3.1 官方格式规范事实

- 用途：有效碰撞–辐射系数（及派生数据）。文件分**分辨（resolved，含亚稳态分组）**与**未分辨（unresolved）**两类：
  - 头行：`IZMAX, IDMAXD, ITMAXD, IZ1MIN, IZ1MAX`（核电荷、密度点数、温度点数、最低离子电荷 + 1、最高离子电荷，按手册变量表原文），后接标题。
  - 分辨格式额外含 `NMETA(1..IZMAX+1)`，随后密度轴 `DDENSD(ID)=log10(n_e/cm⁻³)` 与温度轴 `DTEVD(IT)=log10(T_e/eV)`；每块头为 `IPRT, IGRD [, WVLEN], IZ1, DATE`，数据为每个温度的 `IDMAXD` 个 `DRCOFD = log10(有效系数)`，布局**温度外层、密度内层**。
  - 未分辨格式无 `NMETA`；每阶段 `Z1=1..IZMAX` 一个块，块头含 `[WVLEN,] IZ1, DATE`，数据为 `ITMAXD × IDMAXD` 的 log10 系数。
  - `DRCOFD` 为 log10 值，单位随数据类而定（ACD/SCD 为 cm³ s⁻¹，依据既有 ADAS 课程与项目核查；PRB 为辐射功率，见 V0.10-E 文档）。
- 用途边界：ACD/SCD 是消去中间态后的有效电荷态系数，不能拆给 15 态/23 态逐态网络，也不能与逐态 RR/DR/TBR 相加；PRB 是辐射功率而非粒子源汇。

### 3.2 本项目实现子集（`parse_adf11`）

- 支持未分辨 `1..IZMAX` 完整阶段表：读取 log10 密度（cm⁻³）与 log10 温度（eV）轴（均须严格递增）、按 `Z1` 顺序校验块头 `Z1=`/`DATE=`、读取每块 `ITMAXD × IDMAXD` 个 log10 系数（原始 log10 保留，不取幂）、接受并跳过手册示例中的纯虚线分隔行（仅 `-`）、允许尾随 `C` 注释。
- 显式拒绝：通过轴前数值令牌总数识别 `NMETA`（`IZMAX+1` 整数 + `IDMAXD` 密度 + `ITMAXD` 温度）或 `IPRT`/`IGRD` 块头时报告“resolved/metastable format is not supported”；未分辨整数网格（如 `1 2 3`）不会被误判为 `NMETA`；阶段不连续/顺序错误、轴非递增、数值缺失/多余、非注释尾随内容均报错。
- 不做：log10→线性转换、cm⁻³→m⁻³、cm³ s⁻¹→m³ s⁻¹、插值或数据类单位推断（文件尾注未必给单位）。

### 3.3 待真实文件确认

分辨文件布局、`NMETA`/亚稳块数、`WVLEN` 及 class 9 头格式、数值固定列宽（如 `6e10.3` 无空格）与行折行、含标签的其他分隔线样式、文件尾注和单位声明需授权后核对；未分辨目标文件（`acd89_ar.dat`、`scd89_ar.dat`）的实际行列数以原始文件为准。

## 4. 软件设计假设与验证边界

- 解析器只忠实提取：不执行物理公式（如碰撞强度→速率）、不猜能级映射、不拆分项分辨数据、不把缺失值置零。
- 固定列解析假设严格按上述公开字段宽度；`ITYP=3` 温度网格假定单独一行 1–14 个值；ADF11 未分辨/分辨判定使用轴前数值令牌计数与首行整数形态，允许整数或 log10 网格；纯虚线分隔行被跳过，混合或含标签的其他分隔线布局报错。
- 所有测试夹具为原创合成文本（结构与部分数值改编自公开手册示例；例如 `Ar+` 头配合成/近似能级串，`SYM`/IZ 组合沿用手册 Table B4c 示例写法，不代表真实 Ar 数据；`tests/test_v010f1_adf_parsers.py`），不复制真实受限数据；软件测试通过不等于真实 Ar 数据或物理模型验证通过。
- 需负责人或数据所有者在获准文件上完成：真实文件差异核对、单位与版本确认、源映射与独立数值对照，之后才能接入 `kinetic_adapters.py` 与 `kinetic-admission/1`。

## 5. 官方依据与项目交叉引用

- [V0.10-F 接入规范与数据矩阵](V010F_DATA_INTAKE_PREP.zh.md) · [V0.10-F Ar I/Ar II 科学准备](V010F_AR_CR_SCIENCE_PLAN.zh.md)
- [V0.10-E 原子动力学数据审查](V010E_ARGON_KINETICS_ADMISSION.zh.md) · [低电荷复合来源核对与许可记录](V010E_LOW_CHARGE_RECOMBINATION_LICENSE.zh.md)
- 既有 ADF11 离线核查记录（非当前轮数据）：[openadas_personal_review_20261103.zh.md](notes/openadas_personal_review_20261103.zh.md)

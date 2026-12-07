# OPEN-ADAS ACD/SCD个人离线核查

2026-11-03 · [English](openadas_personal_review_20261103.en.md)

已按用户在本线程的明确授权，仅作个人科研离线下载和核查。原表、解析脚本和数值结果全部保存在被Git忽略的本地目录；本页只记录来源、方法和结论边界，不复制原始数据表，不将数据接入平台或发行包。

## 使用范围与来源

[OPEN-ADAS条款](https://open.adas.ac.uk/terms-and-conditions)限定下载文件为个人使用；并入网站、管理数据库、代码分发或科研系统开发需要其相应书面许可。用户本次同意个人离线核查，不等于已取得平台集成许可。本轮没有对外询问、发布或修改网站。

文件为[acd89_ar.dat](https://open.adas.ac.uk/element/detail/adf11/acd89/acd89_ar.dat)及[scd89_ar.dat](https://open.adas.ac.uk/element/detail/adf11/scd89/scd89_ar.dat)，各232661字节。两表首行均注明ARGON、ABELS-VAN MAANEN1985、ADF11；分块注明02.07.98。文件名中的89不能直接解释为本表全部数据的计算/审查年份。哈希和下载路径见本地[下载记录](../../data/raw/openadas_personal_20261103_v0.1.0/acquisition.json)。

Web工具在读取原表时返回不支持`data/adf11`内容类型；用户授权后使用普通HTTP客户端下载到本地，再核对原字节。这不是绕过访问权限。

## 文件结构、单位和区块

每表核电荷18，18个Z1块，26密度点和48温度点。全部区块的IPRT/IGRD均为1，没有将多亚稳态分辨布局误读为同一数组。第一块SCD连接Ar⁰→Ar⁺，相应ACD连接Ar⁺→Ar⁰；后续块继续相邻电荷态，直到Ar¹⁸⁺。

[官方ADF11格式说明](https://open.adas.ac.uk/man/appxa-11.pdf)给出log₁₀密度（cm⁻³）、log₁₀温度（eV）和系数布局：温度在外层、密度在内层。ACD/SCD的cm³/s单位依据[ADAS官方课程说明](https://www.adas.ac.uk/adaseu_site/2013course/adas-eu13_demonstration_plasma_impurity.pdf)；本次原表尾注没有独立单位字符串，故没有冒称从文件尾注读到单位。

换算为SI时，n/m⁻³=10⁶×n/cm⁻³，k/m³s⁻¹=10⁻⁶×k/cm³s⁻¹。系数在log₁₀n、log₁₀T、log₁₀k空间作双线性插值，拒绝外推。该方法是本次离线选择，不宣称完整复刻ADAS自身的插值子程序。

## 电荷态对照方法

固定外给电子密度，以配套ACD/SCD定义相邻电荷态的电离与复合。先求两电荷态解析比例，再用全部18对系数计算19个电荷态的平衡：

$$\frac{f_{q+1}}{f_q}=\frac{S_q}{A_{q+1}},\qquad\sum_{q=0}^{18}f_q=1.$$

递推使用对数权重，随后归一化，避免小比例乘积下溢；逐对检查nₑS_qf_q=nₑA_{q+1}f_{q+1}。虽然nₑ在每对比值中代数抵消，系数本身随nₑ变化，不能说平衡结果与密度无关。

计算范围为Tₑ=1、2、2.5、3、4、5 eV，nₑ=10¹⁶、2×10¹⁶ m⁻³，共12条件。结果表明在所查部分条件下，高于Ar⁺的电荷态不能忽略，故不采用仅首块的两电荷态结果作为完整电荷态闭合。详细数值仅保存在个人离线[中文结果](../../data/processed/openadas_personal_20261103_v0.1.0/results.zh.md)、[English results](../../data/processed/openadas_personal_20261103_v0.1.0/results.en.md)与[JSON](../../data/processed/openadas_personal_20261103_v0.1.0/results.json)。

这是外给电子温度/密度、无空间输运、无壁面损失的有效电荷态平衡，不是4s/4p布居模型，也不是完整放电稳态或本项目实验电离度。没有气体总密度或自洽电荷约束，也不输出OES谱。不能把其ACD任意分配回现有15态，否则需要另审查状态消元、级联与重复计数。[ADF11有效系数说明](https://open.adas.ac.uk/adf11)

## 实际检查与留痕

个人离线脚本在`data/processed/openadas_personal_20261103_v0.1.0/analyze.py`，使用既有隔离解释器运行；该脚本和数值不进入`src/`、`workflows/`、网页、清单目录或发行资源。

检查包括：合成对数平面、轴顺序、SI转换、边界拒绝、重复区块/缺数据/非平凡亚稳态布局拒绝；两表全部44928个网格节点复算；12条件全部相邻平衡和归一化检查。脚本Ruff/format通过。未运行项目pytest或重新验证无改动的生产内核，未运行CI/网页/安装态/跨平台；没有谱线/实验验证。

Git忽略检查确认两个原表、离线脚本、结果JSON均被忽略。现有科研历史与生产源码没有变更，未新增质量门槛、commit/push或数据集成授权声明。

下一步优先补充不依赖该受限数表的壁面输运/回收输入合同，显式记录几何、离子通量和回收比例；同时保留态分辨体积复合的数据缺口。平台集成ADAS数据仍需另行取得相应书面许可，不由本次个人核查授权代替。推荐Sol高推理。

# 壁面离子损失与中性回收：显式通量接口

检查日期：2026-11-03。阶段：WR1–WR3。对应[英文版](m2_wall_recycling_20261103.en.md)、[当前进度](../progress.md)。本片只增加物理内核接口及测试，没有替换已有十五态光谱正演，也没有采用受限 ADAS 数表。

## 1. 本步解决的问题

此前可选中性—离子网络已能把电子碰撞电离记为中性态到聚合离子池的转移，但壁面损失和中性返回尚无可执行的通量换算接口。本片把明确给定的壁面面积、离子通量和返回比例转换为体平均粒子收支，并提供接入线性速率矩阵的适配器。

这里的“返回比例”指：到达壁面的离子中，有多少在当前模型时间尺度内以中性 Ar 返回**同一控制体**。它不是仅描述表面中和概率的系数。全部离子在表面中和，也不保证中性粒子立即全部返回计算体积。

本片按 WR1 通量与输入约定、WR2 矩阵接入与解析验证、WR3 双语说明与检查点保存完成。没有自动指定实验几何、Bohm 速度、扩散常数、返回比例或返回态分支。

## 2. 物理收支与单位

控制体体积为 $V$ ，单位 m³。第 $p$ 块壁面面积为 $A_p$ ，单位 m²； $\Gamma_p$ 是该实际面积上平均的、正向外的离子**数通量**，单位 m⁻² s⁻¹，不是电流密度。设返回比例为 $R_p\in[0,1]$ ，返回中性态 $j$ 的分支比例为 $w_{pj}$ ，各分支之和为 1。每个表示的粒子均含一个 Ar 核。

离子体积损失、逐态中性补给以及控制体的总核数密度变化率分别为：

$$L_{\mathrm{ion}}=\frac{1}{V}\sum_p A_p\Gamma_p,$$

$$S_j=\frac{1}{V}\sum_p R_p w_{pj} A_p\Gamma_p,$$

$$\left.\frac{\mathrm{d}n_{\mathrm{nuc}}}{\mathrm{d}t}\right|_{\mathrm{wall}}
=-\frac{1}{V}\sum_p (1-R_p) A_p\Gamma_p.$$

三者单位均为 m⁻³ s⁻¹。未返回部分是“在此时间尺度内未返回此控制体”，可能包含滞留或离开控制体，不自动等同于永久吸附。 $R_p=1$ 时壁面转移在核数账本上守恒，但不能由此推断电子、能量或逐态布居闭合。延迟返回、表面储库和分子产物未实现。

上述关系来自控制体通量积分，不需要先选定输运近似。原始氩放电流体研究将体内反应与边界通量分开处理，可参见 Lymberopoulos 与 Economou 的 [1993 年论文](https://www.chee.uh.edu/sites/chbe/files/faculty/economou/35_jap_metastables_93.pdf)，尤其印刷页 3670–3671。该论文没有替本项目确定 $R_p$ 或几何。[COMSOL 官方 GEC 示例](https://doc.comsol.com/6.3/doc/com.comsol.help.plasma/plasma_introduction.02.04.html)列有 Ar⁺ 到 Ar 的表面反应；其示例参数不作为本接口的通用默认值。

## 3. 软件接口及调用关系

实现：[wall_recycling.py](../../src/arspectwin/kinetics/wall_recycling.py)。

| 接口 | 输入与处理 | 输出与使用位置 | 边界 |
|---|---|---|---|
| `WallPatchFlux` | 面片标识、面积、外向离子通量、返回比例、中性态分支、来源说明 | 不可变面片记录，供下两函数使用 | 来源说明非空不等于来源已经科学审核 |
| `wall_flux_budget` | 正体积、唯一标识的非空面片集合；积分 $A\Gamma$ 并除以体积 | `WallFluxBudget`：到壁/返回/未返回粒子数率 s⁻¹，以及离子损失/中性源/核数变化 m⁻³ s⁻¹ | 给定通量的账本，不解空间输运 |
| `frozen_wall_processes` | 状态列表、聚合离子标识、正参考离子密度、体积、面片集合 | 与现有 `RateProcess` 相容的过程元组 | 冻结通量与离子密度之比的线性模型 |

面积必须正且有限；通量非负有限；比例在 [0,1]；分支态不重复，非零返回必须明确给分支。分支和采用 $10^{-12}$ 浮点容差，只检查输入归一性，不构成新的科研验收门槛，也不自动重归一。无效数值、未知目标态、重复面片和非有限结果均拒绝。精确零通量允许；缺失通量不能填零冒充已知输入。

线性适配器按指定参考密度 $n_{\mathrm{ion,ref}}>0$ 定义：

$$\nu_p=\frac{A_p\Gamma_p}{V n_{\mathrm{ion,ref}}},\qquad [\nu_p]=\mathrm{s}^{-1}.$$

随后建立离子到中性态 $j$ 的频率 $\nu_p R_p w_{pj}$ ，以及离子到网络外的频率 $\nu_p(1-R_p)$ 。两部分已完整包含离子损失，不能再额外添加一条全额壁面损失。

在参考密度处，矩阵给出的事件率与直接通量账本相同。离子密度变成 $n_{\mathrm{ion}}$ 后，适配器隐含的通量变为 $\Gamma_p n_{\mathrm{ion}}/n_{\mathrm{ion,ref}}$ ；它不再保持原来的绝对通量。若希望通量本身固定，或边缘与体平均密度关系改变，需采用相应源损失/输运模型，不能混用这两种解释。

接入顺序是：`assemble_neutral_ion_network` → 取 `network.system.state_ids` 和 `network.processes` → 追加壁面过程 → 用 `assemble_rate_matrix` 装配完整系统。输入面片及其来源须由调用方随配置保存；返回的通用 `RateProcess` 不自动携带完整来源文本。

部分返回产生外部损失时，使用 [particle_balance](../../src/arspectwin/kinetics/particle_balance.py) 检查全部收支，不把原本用于内部核守恒转移的 `neutral_ion_balance` 当作开放系统的完整账本。线性求解仍使用 [solve_population](../../src/arspectwin/kinetics/system.py)，本片没有新增第二套求解器。

## 4. 两项可手算的合成验证

### 4.1 圆柱表面积分

仅作测试的圆柱半径 0.1 m、长度 0.2 m，包含两个端面；因此 $A/V=2/r+2/l=30\ \mathrm{m}^{-1}$ 。给定通量 $2\times10^{18}$ m⁻² s⁻¹、返回比例 0.75、两个中性分支 0.8/0.2、参考离子密度 $10^{16}$ m⁻³：

| 量 | 解析期望，已由测试核对 |
|---|---:|
| 离子体积损失 | $6\times10^{19}$ m⁻³ s⁻¹ |
| 两个中性态源 | $3.6\times10^{19}$ 、 $9\times10^{18}$ m⁻³ s⁻¹ |
| 未返回导致的核数密度变化 | $-1.5\times10^{19}$ m⁻³ s⁻¹ |
| 总离子壁面损失频率 | 6000 s⁻¹ |

这些是单位与守恒夹具，不是实际装置参数推荐。

### 4.2 电离、壁面返回与外部补给的稳态

两态合成系统取电离频率 2 s⁻¹、冻结壁面频率 4 s⁻¹、返回比例 0.5、全部返回基态，并向基态添加 6 m⁻³ s⁻¹ 的显式源。方程为：

$$\frac{\mathrm{d}}{\mathrm{d}t}
\begin{bmatrix}n_g\\n_{\mathrm{ion}}\end{bmatrix}
=\begin{bmatrix}-2&2\\2&-4\end{bmatrix}
\begin{bmatrix}n_g\\n_{\mathrm{ion}}\end{bmatrix}
+\begin{bmatrix}6\\0\end{bmatrix}.$$

稳态解析解为 $n_g=6$ m⁻³、 $n_{\mathrm{ion}}=3$ m⁻³；源 6 与未返回损失 $2n_{\mathrm{ion}}=6$ m⁻³ s⁻¹ 平衡。矩阵满秩，直接求开放系统，不额外指定总密度归一化。测试同时核对矩阵、布居和粒子账本。夹具的参考离子密度为 1 m⁻³，所以求得的稳态通量是参考通量的三倍；这特意展示冻结比值与固定通量的差别。

## 5. 实际验证、失败记录与自审

执行目录为项目根目录，解释器为 `.venv-engineering-20261023/Scripts/python.exe`。最终命令如下；输出路径是本片新建的证据目录，本片并未覆盖历史科研产物。

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -X utf8 -m ruff check src/arspectwin/kinetics/wall_recycling.py tests/test_wall_recycling.py
& .\.venv-engineering-20261023\Scripts\python.exe -X utf8 -m ruff format --check src/arspectwin/kinetics/wall_recycling.py tests/test_wall_recycling.py
& .\.venv-engineering-20261023\Scripts\python.exe -X utf8 -m mypy src/arspectwin/kinetics/wall_recycling.py
& .\.venv-engineering-20261023\Scripts\python.exe -X utf8 -m pytest tests/test_wall_recycling.py tests/test_particle_balance.py tests/test_neutral_ion.py tests/test_kinetics.py -q --tb=short --basetemp .pytest-wall-recycling-20261103-v2 --junitxml reports/m2_wall_recycling_20261103_v0.1.0/tests.final.xml
```

最终 **47 项通过，2.18 秒**，其中 15 项为新增测试；覆盖解析几何、零/全返回、多个面片、重复计损防止、无效输入、溢出、与已有电离/矩阵/求解器及粒子账本的接入。两文件 Ruff 与格式检查通过，新增内核 mypy 通过。首批 14 项单独通过；增加集成测试后的首次相关测试为 46 通过/1 失败，原因是测试误用了网络字段，修正为 `network.system.state_ids`，并同步核对账本总源/损失字段。失败 XML 保留在 [tests.initial_failed.xml](../../reports/m2_wall_recycling_20261103_v0.1.0/tests.initial_failed.xml)，最终结果见 [tests.final.xml](../../reports/m2_wall_recycling_20261103_v0.1.0/tests.final.xml)。

五轴自审：核对损失分拆、单位和解析解；保持一个小模块，复用原矩阵与求解器；来源由调用者显式给出，无网络下载或受限表依赖；面片线性遍历、矩阵校验沿用现有小状态系统。已移除重复的矩阵有限性检查，由通用装配器负责。仅自审，未作独立人员审查。[核验记录](../../reports/m2_wall_recycling_20261103_v0.1.0/verification.json)记录源码哈希、命令和范围；哈希证明版本绑定，不证明输入物理正确。

## 6. 总体位置、未验证项与下一步

当前已形成：原十五态中性 CR—谱线—仪器像素链；基态电离平均；可选聚合离子网络；绝对粒子账本；显式三体逆系数公式；本片壁面通量/返回与开放系统接入接口。个人 ADAS 电荷态参考仍与平台隔离。

本片没有把三体或壁面返回率自动提升为生产默认值；没有新科研速率平均、科研稳态批次或光谱正演。测试中的两态稳态不计作科研结果。空间输运、自洽电子密度/能量、真实装置返回率、延迟表面动力学和完整电荷态模型尚未完成；全库、CI、网页、安装包、跨平台和实验验证未运行。既有十五态结果未改写；未新增质量门槛，未 commit/push。

下一建议：在现有可选十六态分支接入显式壁面配置，先开展规模受控的合成边界条件对照，分别记录核数约束、外部补给与电子密度假设，再决定如何生成有明确条件标签的光谱。避免把参考离子密度误当最终解，避免将外给电子密度解释为自洽电荷闭合。推荐 Sol，高推理；下一片尚未执行。

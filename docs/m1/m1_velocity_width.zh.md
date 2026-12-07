# 波长依赖本征高斯展宽：接口、数值实现与同状态对照

阶段117；2026-10-05。[English edition](m1_velocity_width.en.md)。本步扩展正演能力，不重拟合旧任务，不改变旧模型和冻结结果。

## 1. 本步解决的问题

原M1快速正演让所有谱线共用一个以米表示的高斯标准差。这个模型适合受控软件开发与消融，但不能表达“同一速度分布在长波谱线上产生更大的波长宽度”。已有`intrinsic_spectrum`和`atomic_m1_spectrum`支持逐线宽度；本步增加明确的宽度规律及对应的快速仪器算子，而不是重新实现源谱算法。

新增两个可切换方案：

| 开关 | 明确输入 | 每条线的本征标准差 | 用途 |
|---|---|---|---|
| `constant_wavelength` | `constant_sigma_m`，m | 所有线相同 | 关闭新规律的旧模型消融 |
| `constant_velocity` | `velocity_sigma_m_s`，m s^-1 | 随线心波长成比例 | 零均值视线高斯速度分布的一级多普勒近似 |

两种输入互斥，不能同时指定。输入的是标准差，不是FWHM，也不是某些文献使用的多普勒b参数。速度模式不引入整体线心漂移。

```mermaid
flowchart LR
    A[已绑定原子快照与12条Ar I谱线] --> B[原M1线强：激发温度与上能级柱密度]
    C{本征展宽开关} --> D[统一波长标准差]
    C --> E[视线速度标准差→逐线波长标准差]
    B --> F[逐线高斯源谱]
    D --> F
    E --> F
    F --> G[响应先相乘／固定高斯ILSF／原生像素积分]
    H[保存连续背景基底] --> I[线性计数：线谱＋背景＋一次暗计数]
    G --> I
    I --> J[同状态差谱与两级CPU参考]
```

## 2. 物理定义与适用范围

令发射粒子的视线速度分布为零均值高斯，标准差为σ_v。一级多普勒关系给出

\[
\delta\lambda\simeq\lambda_0 v/c,\qquad
\sigma_{\lambda,j}=\lambda_j\sigma_v/c,\qquad
\mathrm{FWHM}_{\lambda,j}=2\sqrt{2\ln2}\,\sigma_{\lambda,j}.
\]

单位面积本征线型为

\[
\phi_j(\lambda)=\frac{1}{\sqrt{2\pi}\sigma_{\lambda,j}}
\exp\!\left[-\frac{(\lambda-\lambda_j)^2}{2\sigma_{\lambda,j}^2}\right].
\]

改变宽度只重新分配已有线辐亮度，不改变其积分面积。关于麦克斯韦速度分布的高斯多普勒线型，参见[NIST原子光谱线型说明](https://physics.nist.gov/Pubs/AtSpec/node20.html)。代码使用已有`scipy.constants.c`；光速为SI定义的精确常数，来源参见[NIST米的定义说明](https://www.nist.gov/si-redefinition/meter)。运行输入记录SciPy版本、访问日期、实现文件哈希和常数内容哈希。

需要区分三件事：激发温度控制这里的有效上能级布居；速度标准差控制谱形；仅在已声明纯热运动、发射粒子质量与分布假设时，才可用σ_v²=k_B T_emitter/m讨论发射粒子的动力学温度。本步没有作该转换，速度宽度既不等于电子温度，也不由激发温度计算。

接口要求`σ_v/c≤10^-3`，这是本实现的一级近似适用域开关，不是实验得出的上限或统一精度证明。不处理相对论线型、非高斯速度分布、自然／碰撞／Stark洛伦兹展宽或自吸收。

本任务继承空气波长。代码必须显式指定`air_constant_index_approximation`，即在局部常折射率近似下使用相同比例关系，忽略空气折射率色散；不把空气波长伪装成真空波长。真空接口使用`vacuum`，与原子线和仪器的介质约定不一致时拒绝计算。原线强的波长约定沿用旧M1实现，没有暗中改变能量或线心数据。

## 3. 原生像素快速算子

固定高斯ILSF标准差σ_inst后，每条线各有合成标准差

\[
s_j^2=\sigma_{\lambda,j}^2+\sigma_{\rm inst}^2.
\]

新算子继承原算子的限制：ILSF必须为恒定高斯、响应必须为仿射函数、探测器必须线性。响应是在ILSF卷积前作用于源谱，不能改成对输出像素直接乘一个倾斜值。

令R(λ)=R_j+R′(λ−λ_j)，像素边界标准化坐标为z_lo、z_hi。单位线辐亮度的像素贡献为

\[
R_j[\Phi(z_{\rm hi})-\Phi(z_{\rm lo})]
+R'\frac{\sigma_{\lambda,j}^2}{s_j}
[\varphi(z_{\rm lo})-\varphi(z_{\rm hi})].
\]

第一项是高斯像素质量，第二项保留响应的源谱一阶矩。新模块把原标量宽度扩展为逐线向量；上尾用生存函数差避免两个接近1的CDF相减损失精度。线谱叠加之后只加一次暗计数。总预测继续加上原保存连续背景基底，不为新模式重新构建背景角点。

## 4. 对照设计：只改变宽度规律

输入仍是上一阶段的4096像素保存任务：200–1100 nm；12条选定Ar I线；650–950 nm拟合窗口；每条有效观测1365个像素；名义ILSF FWHM为100 pm。沿用旧激发温度、柱密度、背景、响应、曝光、原观测、标准差与掩码。

为公平比较，在800 nm处令新模型宽度等于各观测的旧保存宽度：`σ_v=c σ_saved/800 nm`。800 nm只是预先声明的匹配约定，不是新增谱线、测得的速度或拟合结果。

| 观测索引 | 原σ／恒定波长模式 | 匹配的速度标准差 | 速度模式下12条线的σ范围 | 加权模型变化L2 |
|---:|---:|---:|---:|---:|
| 1 | 21.7566 pm | 8153.082 m s^-1 | 18.9430–24.8106 pm | 1.594655 |
| 3 | 20 pm | 7494.811 m s^-1 | 17.4136–22.8074 pm | 1.498630 |

这些速度是为了和旧宽度匹配的模拟输入，不能作为冷等离子体中性粒子热速度的测量值。新模式在某些谱线上小于旧20 pm下界是逐线规律的结果；本步没有在旧参数域里做新反演，也没有拓宽旧拟合边界。

恒定模式以`rtol=10^-12、atol=10^-10 counts`复现原保存预测。速度模式相对原预测的最大单像素变化为1.1106／1.0198个原保存标准差。加权变化L2是全拟合窗口的向量范数，不是每个像素的RMS、置信度或检出显著性。

固定状态下χ²相对原解变化约−0.2803／−4.1890。本步没有重新优化参数，原观测又由旧模型链生成；这两个数值不构成模型优劣、真实速度可辨识或诊断准确率的证据。

![宽度规律与单位面积本征谱](../../reports/m1_velocity_width_comparison_20261005_v0.1.0/velocity-width-laws.png)

左图：蓝色为原恒定宽度，橙色为速度模式；两者在800 nm匹配。右图：同一条线面积保持1，变窄时峰值增大，变宽时峰值降低。两个原恒定宽度轮廓重合是预期结果。曲线之间连接只作阅读辅助，没有把未计算的探测器数据插值出来。

![原生像素计数对照](../../reports/m1_velocity_width_comparison_20261005_v0.1.0/velocity-width-native.png)

此图展示696.5431和912.2967 nm附近的原生像素阶梯。像素间距约219.727 pm，谱线峰形在计数图上十分接近，因此另给出下图的差值放大。灰线是旧保存带噪声观测，没有新增噪声。

![相对保存参考谱的加权变化](../../reports/m1_velocity_width_comparison_20261005_v0.1.0/velocity-width-differences.png)

这里绘制`(新预测−旧保存参考预测)/原标准差`，不是相对观测的拟合残差。只连接原像素中心，不重新采样。

## 5. CPU参考、测试与执行范围

运行前固定180001／360001两个源网格，步长5／2.5 pm；每个有效方案各做两次完整CPU线谱传播，共8次。比较的是含响应、ILSF、像素积分和暗计数的线谱预饱和期望计数；本步没有对带背景的全源谱重新做CPU传播，背景复用已有CPU来源绑定基底。

| 检查 | 实际最大值 | 预声明容差 |
|---|---:|---:|
| 快速线谱对细网格CPU，相对L2 | 8.0405×10^-5 | 10^-3 |
| 同上，有效像素最大相对差 | 2.1297×10^-3 | 7×10^-3 |
| 粗／细网格，相对L2 | 2.3942×10^-4 | 10^-3 |
| 粗／细网格，有效像素最大相对差 | 6.5747×10^-3 | 7×10^-3 |

有效像素阈值沿用`CPU线谱信号>max(1 count, 峰值×10^-3)`。ILSF尾部质量设置沿用10^-3。细网格源线谱面积相对误差至多2.22×10^-16；这是当前网格／参数的数值结果，不是通用误差界。粗／细网格最大相对差接近容差，因此不能声称任意更细像素、更窄线或新仪器都已通过入场检查。

实际8个声明方案中4个`compared`、4个`source_blocked`。4次快速线谱预测、1次保存基底构建、26次受限NPZ项读取；8次CPU传播和所有行状态均留存。守卫禁止28个拟合／噪声／学习／旧预测函数别名；19个CPU函数别名中只允许本对照模块的明确入口。禁止调用及真值数组读取均为零。10.289 s为这一次执行与绘图时间，不是性能基准。

49项新增测试及34项相关测试，共83项通过（16.58 s）；Ruff十文件、严格Mypy六源文件和CLI帮助通过。测试覆盖波长缩放、面积与方差、关闭开关、暗计数一次加入、仿射响应一阶矩、CPU几何探针、介质一致性、非法输入、来源漂移及失败留存。未运行全仓库测试。

测试先于实现。初次限定测试命令引用不存在的旧测试文件，退出4且未运行测试；已修正检查入口，保留[初次失败凭据](../../reports/m1_velocity_width_evidence_20261005_v0.1.0/software-checks-initial-command.json)，最终结果见[83项软件检查](../../reports/m1_velocity_width_evidence_20261005_v0.1.0/software-checks.json)。未发生失败后偷偷修改容差或重跑科学对照。

## 6. API、文件与后续接口

```python
from arspectwin.spectra.gaussian_width_law import GaussianWidthLaw

# 真空波长应用；若使用本任务空气波长，必须显式改用相应近似选项。
law = GaussianWidthLaw(
    mode="constant_velocity",
    velocity_sigma_m_s=1000.0,  # 明确的模拟输入，不是默认实验值。
    wavelength_coordinate="vacuum",
)
sigmas_m = law.line_sigmas_m(line_centers_m)
```

`M1WidthSourceState`使用具名SI字段；`predict_counts_SI(state, law, exposure_s)`明确分离源状态与宽度规律。它没有把旧参数数组第3项悄悄换成m s^-1。激发温度K仅在旧原子API边界转换成eV。算法位于包模块，工作流只作调度：

- [宽度规律](../../src/arspectwin/spectra/gaussian_width_law.py)、[逐线像素算子](../../src/arspectwin/instrument/linewise_gaussian.py)、[具名正演接口](../../src/arspectwin/infer/m1_width_law_forward.py)。
- [同状态对照](../../src/arspectwin/simulate/m1_velocity_width_comparison.py)、[保存结果绘图](../../src/arspectwin/simulate/m1_velocity_width_figures.py)、[声明配置](../../configs/simulate/ar_i_m1_velocity_width_comparison_v0.1.0.yaml)。

```powershell
.venv/Scripts/python.exe -X utf8 -m workflows.run_velocity_width_comparison run configs/simulate/ar_i_m1_velocity_width_comparison_v0.1.0.yaml reports/my_new_velocity_comparison
.venv/Scripts/python.exe -X utf8 -m workflows.run_velocity_width_comparison status reports/my_new_velocity_comparison
```

运行必须使用新目录，不覆盖、自动续算或修改旧任务。status只检查保存文件。方案数、源网格、CPU／快速调用预算和657条来源绑定先于科学计算冻结；异常行保留显式状态和已保存数值，未执行行保留空值。原子快照继续记录NIST ASD 5.12、2026-09-11访问日期和来源／内容哈希；机器解析待人工审查及许可证未知状态不被本步“通过”覆盖。本步是内部科研原型，不新增第三方代码或物理数据，不构成数据发布许可审核。

产物：[中文结果](../../reports/m1_velocity_width_comparison_20261005_v0.1.0/velocity-width.zh.md)／[English result](../../reports/m1_velocity_width_comparison_20261005_v0.1.0/velocity-width.en.md)，[48行逐线SI点表](../../reports/m1_velocity_width_comparison_20261005_v0.1.0/velocity-width-lines-SI.csv)，[执行凭据](../../reports/m1_velocity_width_evidence_20261005_v0.1.0/execution-receipt.json)。

## 7. 总体进度与下一步

平台主链保持不变；模拟正演现在有两种明确、可消融的本征宽度规律，并在本次四个有效状态上完成CPU入场检查。尚未把速度参数接入恢复入口，也未放开第二个仪器宽度；本步不是新反演器或温度诊断。

下一步把具名速度宽度接口接入独立参数恢复实验，在固定ILSF下比较两种宽度假设的恢复结果、残差和参数偏移。先明确速度参数的支持域与初值，采用受控模拟输入和失败保留，不沿用单位不匹配的旧波长宽度边界；继续提供中英文说明与图示。

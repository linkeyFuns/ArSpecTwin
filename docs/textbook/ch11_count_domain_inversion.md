# 第 11 章｜计数域参数反演与病态非线性优化

> [← 上一章：第 10 章 时间分辨扫描采集与真实实验标定接口](./ch10_scan_acquisition_and_calibration.md) · [返回总目录](./README.md) · [下一章：第 12 章 Fisher 信息矩阵、参数补偿与可辨识性诊断 →](./ch12_fisher_and_identifiability.md)

---

## 学习目标与学科坐标

- **学科定位**：实验物理与诊断（● 核心）、科学计算（● 核心）、软件工程与 CI（○ 支撑）。
- **核心问题**：给定一条含光子散粒噪声、读出噪声、坏像元与满阱饱和的阵列光谱仪实测或模拟计数谱，为什么不能简单“扣底、除响应、拟合单线面积再画玻尔兹曼图（Boltzmann Plot）”，而必须在计数域（Count Domain）构造有界、可审计的非线性反演系统？当优化器返回 `success=True` 时，为何依然可能掉入局部极小或触碰人为边界？
- **读完本章后，你应当能够**：
  1. 运用阿达马适定性（Hadamard Well-Posedness）三条件，剖析低温氩发射光谱（Optical Emission Spectroscopy, OES）正演良态与反演病态的物理与数学根源；
  2. 掌握计数域观测包（`ObservationPacket`）的防真值泄露契约（`truth_policy`）以及饱和像元、坏像元与宇宙线尖峰的显式掩膜构建方法；
  3. 推导六参数对数–线性混合重参数化编码（`PARAMETER_ORDER`、`encode_joint_parameters`）的数值几何意义，并阐明冻结参数顺序对上游模拟与下游数据集/学习/平台全链路的契约约束；
  4. 推导计数域加权最小二乘（Weighted Least Squares, WLS）与高斯先验最大后验（Maximum A Posteriori, MAP）估计的目标函数、逐像素方差权重、信赖域反射法（Trust Region Reflective, TRF）有界求解机制及硬预算阻断策略；
  5. 掌握多起点审计（`MultiStartResult`）、全失败尝试保留、边界激活诊断与多解分离度指标的设计原理，并借助固定线宽与自由线宽消融实验辨析数值收敛与物理准确性的本质区别。

---

## 11.1 正演良态与反演病态：从 Hadamard 适定性看 OES 光谱反演

在第 1 章至第 9 章中，我们完成了低温氩等离子体发射光谱数字孪生的**正演问题（Forward Problem）**：给定一组等离子体微观或有效宏观参数 $\boldsymbol{\theta}$ （例如有效激发温度 $T_{\mathrm{exc}}$ 、上能级总柱密度 $N_{\mathrm{tot}}$ 、本征高斯展宽 $\sigma_{\mathrm{int}}$ ，或在碰撞–辐射框架下的电子温度 $T_{\mathrm{e}}$ 、电子密度 $n_{\mathrm{e}}$ 与逃逸因子 $\beta_{1\mathrm{s} _ 4}, \beta_{1\mathrm{s} _ 2}$ ），经由原子跃迁数据、线型展宽、辐射传输与光谱仪光学–光电传递算子 $\mathcal{F}$ ，计算出每个探测器像元 $p$ 上的确定性期望计数向量：

$$
\boldsymbol{\mu}(\boldsymbol{\theta}) = \mathcal{F}(\boldsymbol{\theta}) \in \mathbb{R}^{N_{\mathrm{pix}}}
$$

- **公式来源**：ArSpecTwin 计数域正演抽象接口，源码见 `src/arspectwin/infer/wls.py::ForwardModel` 与 `src/arspectwin/infer/m1_counts.py::make_m1_log_expected_count_forward`；
- **SI 单位**： $\mu_p$ 单位为无量纲探测器计数 $\mathrm{counts}$ （对应光电子或数字量化后的等效计数）； $\boldsymbol{\theta}$ 各分量单位依模型而定；
- **适用条件与近似假设**：线性探测器响应区（未达到满阱饱和）、已知固定波长定标与仪器线型函数（Instrument Line Shape Function, ILSF）、观测时间窗口内等离子体处于稳态或时间平均等效状态。

在数学物理意义上，只要物理参数落在合法定义域内，上述正演映射 $\boldsymbol{\theta} \mapsto \boldsymbol{\mu}(\boldsymbol{\theta})$ 是**良态的（Well-Posed）**。法国数学家 Jacques Hadamard 于 1902 年给出了数学物理问题适定性（Hadamard Well-Posedness）的三项经典准则：

1. **存在性（Existence）**：对任意合法输入，至少存在一个解；
2. **唯一性（Uniqueness）**：该解是唯一的；
3. **稳定性（Stability）**：解连续依赖于输入数据，输入的微小扰动仅引起解的微小变化。

然而，光谱诊断真正面对的是与正演方向相反的**反演问题（Inverse Problem）**：从被随机噪声 $\boldsymbol{\varepsilon}$ 污染且受限于离散采样、有限动态范围与未知系统偏差的观测计数向量 $\mathbf{y} = \boldsymbol{\mu}(\boldsymbol{\theta}^\star) + \boldsymbol{\varepsilon}$ 中，反推隐藏的物理参数 $\boldsymbol{\theta}$ 。与正演截然不同，OES 计数域反演在物理与数学上几乎同时违背 Hadamard 适定性的全部三条准则：

- **存在性破缺（模型失配与观测噪声）**：真实观测 $\mathbf{y}$ 包含随机光子散粒噪声（Shot Noise）、探测器读出噪声（Readout Noise）、模数转换量化误差（ADC Quantization Error），以及物理模型尚未闭合的偏差（如相对光谱响应标定残留倾斜、未知连续谱本底、未建模的碰撞通道或自吸收效应）。因此，观测点 $\mathbf{y}$ 通常根本不落在正演流形 $\{\mathcal{F}(\boldsymbol{\theta}) : \boldsymbol{\theta} \in \Omega\}$ 上，严格满足 $\mathcal{F}(\boldsymbol{\theta}) = \mathbf{y}$ 的精确解并不存在，我们只能退而求其次寻找统计意义下的最优近似解（如极小化负对数似然或加权残差平方和）。
- **唯一性破缺（非线性补偿与多峰地形）**：激发温度 $T_{\mathrm{exc}}$ 通过玻尔兹曼指数因子 $\exp(-E_u / k_{\mathrm{B}} T_{\mathrm{exc}})$ 调控不同上能级谱线的相对强度，而仪器相对光谱响应的波长倾斜（Response Tilt）与连续谱背景斜率（Background Slope）同样会系统性地改变短波与长波端谱线的表观比值。当多条谱线的上能级能量 $E_u$ 与波长 $\lambda_{ul}$ 存在统计相关性时，两组截然不同的参数可能生成在噪声水平内几乎无法区分的期望谱；此外，非线性目标函数 $\chi^2(\boldsymbol{\theta})$ 在高维参数空间中常常呈现非凸、弯曲峡谷（Curved Valley）甚至多个局部极小（Local Minima）的地形，单起点局部优化器的收敛点无法保证全局唯一。
- **稳定性破缺（卷积平滑算子的紧性与高频信息衰减）**：仪器线型函数 $\mathrm{ILSF}(\lambda)$ 对本征发射谱的卷积本质上是一个第一类 Fredholm 积分算子。卷积属于平滑算子，会剧烈衰减高于仪器带宽的光谱频率分量。例如，当通用硅阵列光谱仪的仪器半高全宽 $\mathrm{FWHM} _ {\mathrm{ILSF}} \approx 0.1\,\mathrm{nm}$ （对应高斯标准差 $\sigma_{\mathrm{ILSF}} \approx 42.5\,\mathrm{pm}$ ），而低温氩热多普勒本征线宽仅为 $\sigma_{\mathrm{int}} \approx 20\,\mathrm{pm}$ 时，观测合成宽度 $\sigma_{\mathrm{tot}} = \sqrt{\sigma_{\mathrm{int}}^2 + \sigma_{\mathrm{ILSF}}^2}$ 的主导项已被仪器展宽锁死。试图从带噪观测中反卷积提取 $\sigma_{\mathrm{int}}$ 时，像元计数上的微小噪声起伏会被放大数倍乃至数十倍，导致反演参数剧烈震荡或直接撞向人为设定的搜索边界。

### 为什么坚持计数域直接反演，而不是传统“两步法”？

在许多传统实验光谱分析流程中，研究者习惯采用“两步法”处理光谱：第一步，先对原始谱图做多项式扣底、除以标定响应曲线、逐条谱线拟合独立高斯轮廓以提取积分面积 $I_{ul}$ ；第二步，将提取的线强取对数画成玻尔兹曼图 $\ln(I_{ul}\lambda_{ul}/g_u A_{ul})$ 对 $E_u$ 的散点图，再用线性回归求斜率 $-1/(k_{\mathrm{B}} T_{\mathrm{exc}})$ 。

从统计推断与仪器科学的角度审视，传统两步法存在四项难以修补的缺陷：

1. **破坏观测噪声的物理统计结构**：光电探测器的原始噪声（泊松散粒噪声 + 高斯读出噪声）天然定义在像元计数域中，各像元噪声近似相互独立。一旦先除以随波长剧烈变化的相对响应曲线 $R(\lambda)$ 再取对数，原始方差被非线性扭曲，且局部扣底引入的估计误差会在相邻像元及多条谱线间制造出复杂的隐式相关性，导致后续普通线性回归的误差棒严重失真；
2. **弱线与重叠线信息的不可逆丢失**：在窄带或中低分辨率光谱仪中，邻近谱线（例如氩原子近红外区的多条 $4\mathrm{p} \to 4\mathrm{s}$ 跃迁）翼部可能相互交叠，或者弱线淹没在起伏的连续谱背景中。单独拟合单线面积往往不得不手动截断积分窗口或直接剔除弱线，丢弃了本可用于约束参数的信息；
3. **饱和像元与坏像元的粗暴处理**：当强线线芯触发探测器满阱饱和时，单线积分面积直接失效；而在计数域正演反演中，只需通过逐像元掩膜精确屏蔽饱和线芯的少数几个像元，仍可利用未饱和的线翼与其余谱线协同约束模型（前提是仪器线型与本征线型已知且可靠）；
4. **系统误差无法联合耦合建模**：响应倾斜与背景斜率等仪器/本底冗余参数（Nuisance Parameters）在两步法中被当作“已完美扣除的固定常数”，其残余不确定度无法传递到温度估计中；而在计数域联合反演中，这些参数可以与物理参数同场进入前向算子，由数据本身及先验信息显式给出耦合效应。

> [!IMPORTANT]
> **科学边界声明（贯穿本章与第 12 章）**：本章所有基于公开原子数据库（NIST ASD）与通用光谱仪预设生成的含噪计数反演，均属于受控模拟基准测试（`simulation_assumption_only = True`，`experimental_validation = False`）。即使优化器在合成数据上以极低残差收敛并精确找回预设真值，也仅证明**给定正演与噪声模型自洽条件下数值求解器的闭环能力**，绝不构成真实光谱仪标定完成或实测测温精度的证明；单起点或有限多起点找到的局部极小值也不保证全局唯一性。

---

## 11.2 计数域观测包、防真值泄露与拟合掩膜

在科研软件工程中，反演模块最容易在不知不觉中犯下的一类“方法论污染”错误，就是把正演模拟阶段生成的全部中间数组（包括真值参数 $\boldsymbol{\theta}^\star$ 、无噪期望谱 $\boldsymbol{\mu}(\boldsymbol{\theta}^\star)$ 、甚至参考拟合初值）一股脑装进同一个字典或文件传给反演函数。哪怕反演核心逻辑没有故意作弊，只要输入容器里躺着真值，后续的预处理、尺度归一化、自适应初值构造或掩膜生成就极易在无意中依赖真值信息（Information Leakage），导致在模拟测试中表现出虚高的恢复精度，而一旦接入真实实验数据便立刻崩溃。

### 11.2.1 极简不可变观测包与 `truth_policy` 硬契约

ArSpecTwin 在 `src/arspectwin/infer/m1_observation_inputs.py` 中从数据结构源头彻底斩断了这种泄露路径。模块顶部的文档字符串直截了当地宣布了它的设计铁律：`"Minimal immutable native-count packets, deliberately without targets or predictions."`（极简不可变原生计数观测包，刻意不包含任何目标真值或预测结果）。

一份合法的观测包目录由严格受控的两个文件组成：清单文件 `observations.manifest.json`（由 Pydantic 严格模型 `ObservationPacketManifest` 校验）和二进制数组档案 `observations.npz`（加载时强制 `allow_pickle=False` 杜绝反序列化任意代码执行）。其核心数据结构定义如下：

1. **白名单数组键集合 `ARRAY_KEYS`**：
   仅精确允许且必须包含以下 6 个数组键，多一个或少一个都会在 `_check_arrays` 与 `load_observation_packet` 中直接抛出 `ValueError`：
   - `pixel_centers_m`（`float64`，形状 $(N_{\mathrm{pix}},)$ ，单位 $\mathrm{m}$ ）：像元中心波长，且代码用 `np.array_equal(x, 0.5 * (edges[:-1] + edges[1:]))` 断言它逐比特等于相邻像元边界的精确中点；
   - `pixel_edges_m`（`float64`，形状 $(N_{\mathrm{pix}}+1,)$ ，单位 $\mathrm{m}$ ）：像元边界波长，强制有限、正值、严格递增，且 $N_{\mathrm{pix}} \ge 7$ （确保观测维度至少大于六参数反演的待估自由度）；
   - `observed_counts`（`float64`，形状 $(N_{\mathrm{obs}}, N_{\mathrm{pix}})$ ，单位 $\mathrm{counts}$ ）：原始含噪观测计数；
   - `sigma_counts`（`float64`，形状 $(N_{\mathrm{obs}}, N_{\mathrm{pix}})$ ，单位 $\mathrm{counts}$ ）：每个像元的计数标准差估计；
   - `usable_mask`（`bool`，形状 $(N_{\mathrm{obs}}, N_{\mathrm{pix}})$ ）：显式布尔拟合掩膜；
   - `exposure_s`（`float64`，形状 $(N_{\mathrm{obs}},)$ ，单位 $\mathrm{s}$ ）：各条观测对应的曝光时间。
2. **防真值声明 `truth_policy`**：
   `ObservationPacketManifest` 强制要求字段 `truth_policy` 的字面取值必须精确等于 `"no_targets_expected_spectra_or_estimates_in_packet"`。配合 `ARRAY_KEYS` 的精确集合比对，任何试图塞入 `true_parameters`、`expected_counts` 或 `baseline_estimate` 的输入都会在加载阶段被拒之门外。
3. **溯源哈希与内存只读锁**：
   `ObservationPacketManifest` 通过 `array_sha256` 绑定 `observations.npz` 的 SHA-256 摘要，通过 `source_bindings`（`SourceBinding` 元组）绑定上游源文件的绝对路径与内容哈希，且 `check_sources` 拒绝任何符号链接（`is_symlink()`）以防路径劫持。数据读入后，代码立即对所有 NumPy 数组执行 `values.flags.writeable = False`，将其封装进冻结数据类 `ObservationPacket`（`@dataclass(frozen=True)`），确保任何下游反演算法都不可能原地修改观测数组或掩膜。
4. **显式保留坏账与阻断槽位**：
   每条观测记录 `ObservationRecord` 的状态仅允许 `"ready"` 或 `"blocked"`，且通过模型校验器强制 `(self.status == "blocked") == (self.error_message is not None)`——被阻断的观测必须给出明确错误原因，就绪的观测不得附带错误信息。更重要的是，`_check_arrays` 刻意允许非有限计数、负计数或无效标准差在加载阶段存活下来，注释明确指出：*“The task reports them per arm instead of silently cleaning inputs.”*（由下游各实验分支分别如实报告，绝不在加载器里静默清洗数据）。

### 11.2.2 探测器计数域拟合掩膜的构造与自由度门禁

并非光谱仪阵列上的每一个像元都能安全地进入加权最小二乘目标函数。一旦饱和削顶像元、死像元（Dead Pixels）、热像元（Hot Pixels）或宇宙线单帧尖峰（Cosmic Ray Spikes）混入 $\chi^2$ 求和，由于这些像元严重违背“线性期望计数 + 独立泊松–高斯噪声”的似然假设，其产生的巨大离群残差会把整条非线性拟合曲线拽离真实的物理极小值。

ArSpecTwin 在 `src/arspectwin/infer/m1_counts.py::detector_count_fit_mask` 中定义了确定性的逐像元掩膜筛选规则。记所有探测器像元集合为 $\mathcal{P} = \{0, 1, \dots, N_{\mathrm{pix}} - 1\}$ ，有效拟合掩膜集合 $\mathcal{M} \subseteq \mathcal{P}$ 由以下五重逻辑交集决定：

$$
p \in \mathcal{M} \iff \mathrm{isfinite}(y_p) \;\land\; \neg M_{\mathrm{sat}}(p) \;\land\; \neg M_{\mathrm{bad}}(p) \;\land\; \neg M_{\mathrm{cr}}(p)
$$

- **公式来源**：`src/arspectwin/infer/m1_counts.py::detector_count_fit_mask`；
- **符号与单位**： $y_p$ 为第 $p$ 个像元的观测计数（ $\mathrm{counts}$ ）； $M_{\mathrm{sat}}, M_{\mathrm{bad}}, M_{\mathrm{cr}}$ 分别为饱和、坏像元与宇宙线布尔标志；
- **工程细节与边界校验**：
  1. **饱和判据**：若调用方提供了显式 `saturated_mask`（例如来自 `simulate_general_spectrometer` 输出的 `obs.saturated_mask`），则直接剔除标记为 `True` 的像元；若未提供，则按阈值条件 $y_p < C_{\mathrm{FW}} - \Delta C_{\mathrm{margin}}$ 筛选，其中 $C_{\mathrm{FW}}$ 为探测器满阱容量 `model.full_well_counts`，安全余量 `saturation_margin_counts` 强制落在 $[0, C_{\mathrm{FW}})$ 区间内。在六参数联合反演入口 `src/arspectwin/infer/m1_joint_response_background.py::fit_joint_shape_observation` 中，更设有一道终极防线：若传入拟合窗口的观测数组中仍有任意像元满足 `observed >= full_well_counts`，则直接拒绝优化并返回 `status="saturated_fit_pixel"`，绝不拿截断数据硬凑拟合结果；
  2. **坏像元与宇宙线剔除**：若传入 `bad_pixel_mask` 则以其为准，否则自动回退到仪器模型中登记的静态坏像元索引列表 `model.bad_pixel_indices`；宇宙线掩膜 `cosmic_ray_mask` 若存在亦同步剔除；
  3. **自由度守门**：在 `make_m1_log_expected_count_forward` 中，掩膜 `fit_mask` 必须至少选中 1 个有效像元；而在六参数拟合 `fit_joint_shape_observation` 中，进一步要求有效像元数严格大于参数维数（`observed.size > 6`），以保证统计自由度 $\nu = |\mathcal{M}| - N_{\mathrm{param}} \ge 1$ 。

此外，在实际物理诊断中还需审慎权衡**低信噪比（Low-SNR）像元**的取舍。对于宽波段阵列光谱仪（例如 2048 或 8192 个像元），发射谱线往往仅占据几十到几百个像元，其余绝大多数像元均落在纯背景或暗电流区域。若背景模型正确，保留这些低信噪比基线像元反而有助于精确锁定连续谱振幅 $A_{\mathrm{bg}}$ 与背景斜率 $s_B$ ；但若观测计数极低（ $y_p \to 0$ ）甚至在实测扣暗场后出现负值，则泊松分布严重偏离高斯对称近似，此时直接套用代入方差 $\hat{\sigma} _ p^2 \approx y_p + \sigma_{\mathrm{read}}^2$ 会系统性低估低计数像元的真实方差（使其获得过高权重），或者在总像元数庞大时稀释核心谱线区域对总 $\chi^2_\nu$ 的贡献——这正是为何既要监控全谱 $\chi^2_\nu$ ，也要单独审视谱线窗口内的加权残差分布。

---

## 11.3 六参数混合重参数化与冻结参数顺序

一旦进入真实的光谱反演场景，仅仅拟合“理想无背景、完美平坦响应”下的 $(T_{\mathrm{exc}}, N_{\mathrm{tot}}, \sigma_{\mathrm{int}})$ 远远不够。任何真实或拟真光谱仪都不可避免地伴随着两个缓慢随波长变化的系统混淆因素：一是仪器相对光谱响应曲线的残留波长倾斜，二是来自等离子体连续谱或杂散光的宽带背景及其斜率。为了在 M1 基准模型中系统研究物理参数与仪器/背景系统误差之间的耦合与恢复极限，ArSpecTwin 在 `src/arspectwin/infer/m1_joint_response_background.py` 中确立了核心的六参数联合模型。

### 11.3.1 冻结的六参数向量 `PARAMETER_ORDER` 及其物理定义

源码第 53–60 行以不可变元组精确冻结了六参数的名称与先后顺序：

```python
PARAMETER_ORDER = (
    "excitation_temperature_eV",
    "total_upper_column_density_m2",
    "intrinsic_gaussian_sigma_m",
    "source_background_amplitude_W_m2_sr_m",
    "response_tilt_fraction",
    "background_slope_fraction",
)
```

这六个参数的物理意义、国际单位制（SI）单位、合法定义域以及在正演中的具体作用如下表所示：

| 索引 | 冻结字段名 | 物理符号 | SI 单位 | 数学定义域 | 典型量级 | 编码方式 | 物理/仪器角色 |
|:---:|---|---:|---|---|---:|---|---|
| 0 | `excitation_temperature_eV` | $T_{\mathrm{exc}}$ | $\mathrm{eV}$ | $(0, +\infty)$ | $0.5\text{–}5\,\mathrm{eV}$ | $\ln T_{\mathrm{exc}}$ | 有效激发温度（非 $T_{\mathrm{e}}$ ），决定玻尔兹曼上能级相对布居 |
| 1 | `total_upper_column_density_m2` | $N_{\mathrm{tot}}$ | $\mathrm{m}^{-2}$ | $(0, +\infty)$ | $10^{9}\text{–}10^{12}\,\mathrm{m}^{-2}$ | $\ln N_{\mathrm{tot}}$ | 选定上能级集合的总视线柱密度，控制谱线整体绝对幅值 |
| 2 | `intrinsic_gaussian_sigma_m` | $\sigma_{\mathrm{int}}$ | $\mathrm{m}$ | $(0, +\infty)$ | $10^{-11}\text{–}10^{-10}\,\mathrm{m}$ | $\ln \sigma_{\mathrm{int}}$ | 发射线本征高斯标准差（表征热多普勒等本征高斯展宽） |
| 3 | `source_background_amplitude_W_m2_sr_m` | $A_{\mathrm{bg}}$ | $\mathrm{W\,m^{-2}\,sr^{-1}\,m^{-1}}$ | $(0, +\infty)$ | $10^{3}\text{–}10^{7}$ | $\ln A_{\mathrm{bg}}$ | 源谱中点波长处的连续谱背景光谱辐亮度幅值 |
| 4 | `response_tilt_fraction` | $s_R$ | $1$ （无量纲） | $(-1, 1)$ | $-0.3\text{–}+0.3$ | 线性 $s_R$ | ILSF 卷积前的仿射相对响应倾斜分数 |
| 5 | `background_slope_fraction` | $s_B$ | $1$ （无量纲） | $(-1, 1)$ | $-0.5\text{–}+0.5$ | 线性 $s_B$ | 源谱连续谱背景的仿射线性斜率分数 |

其中，后两个无量纲有符号形状参数的精确数学定义分别锚定于仓库中的两个正演辅助函数：

1. **仿射相对响应倾斜**（`src/arspectwin/infer/m1_response_tilt_mismatch.py::response_tilt_model`）：
   在单位平坦响应基线 $[1, 1]$ 上，将响应网格左右两端点的相对灵敏度替换为线性仿射剖面：

$$
R(\lambda; s_R) = 1 + s_R\,\xi(\lambda), \qquad \xi(\lambda) = \frac{2\left(\lambda - \bar{\lambda}\right)}{\lambda_{\max} - \lambda_{\min}} \in [-1, 1], \qquad |s_R| < 1
$$

   其中 $\bar{\lambda} = \frac{1}{2}(\lambda_{\min} + \lambda_{\max})$ 为网格中点波长。在网格两端点 $\xi = \mp 1$ 处，相对灵敏度精确等于 $1 \mp s_R$ 。限制 $|s_R| < 1$ 保证了相对光谱响应在整个工作波段严格为正，且中点处归一化为 $1$ ，从而将响应的“整体增益标尺”与“波段倾斜形状”在几何上解耦。
2. **源谱连续谱背景形状**（`src/arspectwin/simulate/m1_source_continuum.py::_source_continuum_shape`）：
   采用完全同构的中点归一化无量纲线性坐标 $\xi(\lambda) \in [-1, 1]$ ，源端连续谱光谱辐亮度密度写作：

$$
L_{\lambda, \mathrm{bg}}(\lambda; A_{\mathrm{bg}}, s_B) = A_{\mathrm{bg}} \left[1 + s_B\,\xi(\lambda)\right], \qquad A_{\mathrm{bg}} > 0,\quad |s_B| < 1
$$

   - **公式来源**：`src/arspectwin/simulate/m1_source_continuum.py::_source_continuum_shape`；
   - **SI 单位**： $L_{\lambda, \mathrm{bg}}$ 与 $A_{\mathrm{bg}}$ 均为 $\mathrm{W\,m^{-2}\,sr^{-1}\,m^{-1}}$ ； $\xi(\lambda)$ 与 $s_B$ 无量纲；
   - **物理意义与适用假设**：该公式代表 ILSF 卷积之前在光源端叠加的一阶线性背景近似，在窄至中等波段内用于捕捉缓慢变化的连续谱或杂散光趋势；它不是物理轫致/复合连续谱公式（后者的完整第一性原理推导见第 7 章），在宽波段强非线性连续谱场景下仅作受控基准近似。

### 11.3.2 为什么前四个参数取自然对数、后两个保持线性？

观察上表中的“典型量级”一栏，你会立刻发现一个触目惊心的数值鸿沟：上能级总柱密度 $N_{\mathrm{tot}} \sim 10^{10}\,\mathrm{m}^{-2}$ ，而本征高斯线宽 $\sigma_{\mathrm{int}} \sim 2\times 10^{-11}\,\mathrm{m}$ ——两者在同一物理参数向量中的数值跨度高达 **$21$ 个数量级**！

如果直接在原始物理坐标 $\boldsymbol{\theta} _ {\mathrm{phys}} = (T_{\mathrm{exc}}, N_{\mathrm{tot}}, \sigma_{\mathrm{int}}, A_{\mathrm{bg}}, s_R, s_B)^\mathrm{T}$ 上调用基于欧氏球面信赖域的非线性最小二乘求解器，会发生三重数值灾难：
- **灾难一：Jacobian 列范数极端失衡**。 $\partial \boldsymbol{\mu} / \partial \sigma_{\mathrm{int}}$ 的数值比 $\partial \boldsymbol{\mu} / \partial N_{\mathrm{tot}}$ 大出约 $10^{21}$ 倍，正规方程矩阵 $J^\mathrm{T} J$ 的条件数直接冲破双精度浮点数的表示极限（ $\kappa \gg 10^{16}$ ），导致线性子问题数值奇异，步长计算完全失灵；
- **灾难二：正定性约束频繁越界**。信赖域试探步在物理线性空间中极易跨过 $0$ 点，产生 $T_{\mathrm{exc}} \le 0$ （导致玻尔兹曼因子溢出或无意义）或 $\sigma_{\mathrm{int}} \le 0$ （导致高斯线型除零）等非法物理态；
- **灾难三：有限差分步长失配**。统一绝对步长对 $\sigma_{\mathrm{int}}$ 而言大如山岳、对 $N_{\mathrm{tot}}$ 而言却小于机器舍入精度。

为此，`src/arspectwin/infer/m1_joint_response_background.py` 定义了严格可逆的混合重参数化映射 `encode_joint_parameters` 与 `decode_joint_parameters`：

$$
\boldsymbol{\eta} = \Phi(\boldsymbol{\theta}_{\mathrm{phys}}) = \begin{pmatrix} \ln T_{\mathrm{exc}} \\ \ln N_{\mathrm{tot}} \\ \ln \sigma_{\mathrm{int}} \\ \ln A_{\mathrm{bg}} \\ s_R \\ s_B \end{pmatrix}, \qquad \boldsymbol{\theta}_{\mathrm{phys}} = \Phi^{-1}(\boldsymbol{\eta}) = \begin{pmatrix} \mathrm{e}^{\eta_0} \\ \mathrm{e}^{\eta_1} \\ \mathrm{e}^{\eta_2} \\ \mathrm{e}^{\eta_3} \\ \eta_4 \\ \eta_5 \end{pmatrix}
$$

- **公式来源**：`src/arspectwin/infer/m1_joint_response_background.py::encode_joint_parameters` 与 `decode_joint_parameters`；
- **数学与数值分析优势**：
  1. **严格保正与自然无约束化**：对任意有限实数 $\eta_0, \eta_1, \eta_2, \eta_3 \in \mathbb{R}$ ，解码后的前四个物理参数 $\mathrm{e}^{\eta_i}$ 严格为正，彻底杜绝优化器试探出负温度、负密度或负线宽；
  2. **量纲消除与相对步长对齐**：由链式法则，前四列导数满足

     ```math
     \frac{\partial \boldsymbol{\mu}}{\partial \eta_i} = \frac{\partial \boldsymbol{\mu}}{\partial (\ln \theta_i)} = \theta_i \frac{\partial \boldsymbol{\mu}}{\partial \theta_i}, \qquad i \in \{0, 1, 2, 3\}
     ```

     其量纲与 $\boldsymbol{\mu}$ 完全一致（均为 $\mathrm{counts}$ ），不再依赖 $\theta_i$ 的国际单位制数量级！同时，在 $\eta$ 空间移动一步 $\Delta \eta_i = 0.01$ ，对四个正参数均统一对应约 $1\%$ 的相对物理变化，使多维等值面从极度扁平的“针状椭球”恢复为接近各向同性的良态几何；
  3. **有符号斜率保持线性的必然性**： $s_R$ 与 $s_B$ 本身已经是量级为 $O(1)$ 的无量纲有符号分数，且物理基准态恰恰位于 $s_R = 0, s_B = 0$ （平坦响应、水平背景）。对一个跨越零点且允许正负对称取值的参数取对数既无数学定义，也会人为撕裂零点两侧的连通性。因此，后两个参数保持线性编码，并在多起点分离度度量中使用其箱式区间宽度 `upper[4:] - lower[4:]` 作为特征尺度（见源码第 178 行 `parameter_scales=np.concatenate((np.ones(4), upper[4:] - lower[4:]))[:dimension]`），与前四维取 `1.0`（对应 $e^1$ 倍相对尺度）自然对齐。

### 11.3.3 为什么 `PARAMETER_ORDER` 改动会导致全链断裂？

在大型科研软件中，参数顺序绝不仅是一个局部变量约定，而是跨越数个子包、冻结二进制数组与已存历史报告的**结构性数据契约（Structural Schema Contract）**。在 ArSpecTwin 仓库中，我们可以直接追踪 `PARAMETER_ORDER` 引发的跨包依赖链：

1. **模拟层（`simulate`）**：`src/arspectwin/simulate/m1_operating_sweep.py` 与 `src/arspectwin/simulate/m1_joint_design.py` 直接导入 `PARAMETER_ORDER`，按此精确列序将模拟工况真值写入 $(N_{\mathrm{case}}, 6)$ 二维数组；
2. **数据集层（`datasets`）**：`src/arspectwin/datasets/m1_learning.py` 第 38–39 行基于它派生冻结目标名与单位元组：
   ```python
   TARGET_NAMES = ("excitation_temperature_K", *PARAMETER_ORDER[1:])
   TARGET_UNITS = ("K", "m^-2", "m", "W m^-2 sr^-1 m^-1", "1", "1")
   ```
   并且 `_truth_vector` 按切片 `truth[:3] <= 0`、`truth[3] < 0`、`np.abs(truth[4:]) >= 1` 硬编码校验各列的物理合法性；`src/arspectwin/datasets/m1_instrument.py` 同样导入 `PARAMETER_ORDER`、`TARGET_NAMES`、`TARGET_UNITS` 导出冻结仪器数据集；
3. **旁路学习层（`learn`）**：`src/arspectwin/learn/m1_ridge.py` 等预测模型与评估模块消费 `TARGET_NAMES` 和 6 列目标矩阵，依赖列索引 $0$ 为温度、列 $4, 5$ 为无量纲斜率进行分列误差统计与特征对比；
4. **平台展示层（`platform`）**：`src/arspectwin/platform/m1_recovery_view.py` 等只读视图读取已保存的反演结果数组并按冻结顺序渲染单位、误差表与诊断卡片。

一旦有人擅自调换 `PARAMETER_ORDER` 中任意两个元素的顺序，即便单文件语法无错，也会导致：切片校验 `values[:4] <= 0` 把有符号斜率误当作必须为正的对数参数拒绝、`TARGET_UNITS` 与列含义错位、历史保存的 `.npz` 矩阵列语义被静默污染，以及所有带内容哈希绑定的上游–下游契约校验瞬间全面失败。因此，在 ArSpecTwin 中，任何新增参数模型只能以**新版本契约**独立并存，严禁原地篡改已冻结的 `PARAMETER_ORDER`。

---

## 11.4 计数域加权最小二乘（WLS）与高斯先验最大后验（MAP）推导

确立了合法观测掩膜 $\mathcal{M}$ 与良态重参数化坐标 $\boldsymbol{\theta}$ （为书写简洁，本节以 $\boldsymbol{\theta}$ 泛指优化空间中的待估参数向量，例如对数–线性编码向量 $\boldsymbol{\eta}$ ）之后，我们需要构建统计意义严谨的目标函数，并选择兼顾精度、收敛性与箱式约束的数值优化器。

### 11.4.1 逐像素噪声方差权重与加权卡方目标函数

如第 9 章所推导，在阵列光谱仪的线性未饱和区，第 $p$ 个像元上观测到的总计数 $y_p$ 叠加了三项近似相互独立的随机噪声机制：

1. **光子与暗电流散粒噪声（Poisson Shot Noise）**：服从泊松分布 $\mathrm{Poisson}(\mu_p)$ ，其理论方差等于期望计数本身 $\mathrm{Var} _ {\mathrm{shot}}(y_p) = \max(\mu_p, 0)$ （其中 $\mu_p \ge 0$ 已包含曝光时间内的暗计数期望 $r_{\mathrm{dark}} t_{\mathrm{exp}}$ ）；
2. **探测器电子学读出噪声（Gaussian Readout Noise）**：零均值高斯分布，方差为 $\sigma_{\mathrm{read}}^2$ （单位 $\mathrm{counts}^2$ ）；
3. **模数转换量化噪声（ADC Quantization Noise）**：对于位宽为 $b$ bit（`adc_bits`）、满阱对应满量程 $C_{\mathrm{FW}}$ 的均匀线性量化器，单个量化台阶宽度为 $\Delta_q = C_{\mathrm{FW}} / (2^b - 1)$ ，在细量化假设下量化误差近似服从 $[-\Delta_q/2, +\Delta_q/2]$ 均匀分布，方差为 $\Delta_q^2 / 12$ 。

由此得到第 $p$ 个像元计数的理论总方差：

$$
\sigma_p^2(\boldsymbol{\theta}) = \max\left(\mu_p(\boldsymbol{\theta}),\; 0\right) + \sigma_{\mathrm{read}}^2 + \frac{\Delta_q^2}{12}, \qquad \Delta_q = \frac{C_{\mathrm{FW}}}{2^b - 1}
$$

- **公式来源**：标准光电探测器泊松–高斯–均匀量化三源独立噪声合成公式；代码实现见 `src/arspectwin/infer/m1_counts.py::detector_count_standard_deviation_counts`；
- **SI 单位**： $\sigma_p^2, \mu_p, \sigma_{\mathrm{read}}^2, \Delta_q^2$ 均以无量纲计数（或其平方 $\mathrm{counts}^2$ ）计量； $b$ 为正整数位宽；
- **适用条件与近似假设**：像元间噪声统计独立（忽略相邻像元电荷串扰与相关双采样之外的相关低频漂移）；各增益转换因子已统一折算至光电子/等效计数域；在高计数极限（ $\mu_p \gg 1$ ）或读出噪声不可忽略时，泊松–高斯混合分布可良好地由正态分布 $\mathcal{N}(\mu_p(\boldsymbol{\theta}), \sigma_p^2)$ 近似。

在实际计算中，若方差权重采用观测值代入估计（Plug-in Variance，即 Neyman 形式）：

$$
\hat{\sigma}_p^2 = y_p + \sigma_{\mathrm{read}}^2 + \frac{\Delta_q^2}{12}
$$

（对应 `detector_count_standard_deviation_counts` 第 71–77 行），则权重 $\hat{\sigma} _ p$ 在整个优化迭代过程中保持为正实常数（代码强制校验 `np.all(y >= 0)` 且 `sigma > 0`），避免权重随参数 $\boldsymbol{\theta}$ 变化而改变似然归一常数。需注意：在极低计数且无读出噪声的纯单光子极限下（例如 $y_p \in \{0, 1, 2\}$ 且 $\sigma_{\mathrm{read}} \approx 0$ ），高斯近似与 Neyman 代入方差都会失效，此时应改用精确泊松对数似然（Cash 统计量）；但在典型的 CCD/CMOS 阵列光谱仪场景中（ $\sigma_{\mathrm{read}} \ge 1\text{–}5\,\mathrm{counts}$ ）， $\hat{\sigma} _ p$ 处处严格有正下界，高斯近似与 WLS 具有良好的数值鲁棒性。

在独立高斯近似下，观测向量 $\mathbf{y} _ {\mathcal{M}}$ 的对数似然函数（Log-Likelihood）为：

$$
\ln p(\mathbf{y}_{\mathcal{M}} \mid \boldsymbol{\theta}) = -\frac{1}{2}\sum_{p \in \mathcal{M}} \ln\left(2\pi \sigma_p^2\right) - \frac{1}{2}\sum_{p \in \mathcal{M}} \left(\frac{y_p - \mu_p(\boldsymbol{\theta})}{\sigma_p}\right)^2
$$

当 $\sigma_p$ 视为已知固定权重时，最大化对数似然精确等价于极小化**加权卡方目标函数（Weighted Chi-Square Objective）**：

$$
\chi^2(\boldsymbol{\theta}) = \sum_{p \in \mathcal{M}} \left(\frac{\mu_p(\boldsymbol{\theta}) - y_p}{\sigma_p}\right)^2 = \mathbf{r}(\boldsymbol{\theta})^\mathrm{T} \mathbf{r}(\boldsymbol{\theta}) = \|\mathbf{r}(\boldsymbol{\theta})\|_2^2
$$

其中加权残差向量 $\mathbf{r}(\boldsymbol{\theta}) \in \mathbb{R}^{|\mathcal{M}|}$ 的第 $p$ 个分量为：

$$
r_p(\boldsymbol{\theta}) = \frac{\mu_p(\boldsymbol{\theta}) - y_p}{\sigma_p}, \qquad p \in \mathcal{M}
$$

对应的**约化卡方（Reduced Chi-Square）**定义为 $\chi^2_\nu = \chi^2(\hat{\boldsymbol{\theta}}) / \nu$ ，其中自由度 $\nu = |\mathcal{M}| - N_{\mathrm{param}}$ 。当且仅当正演模型完全正确且方差权重 $\sigma_p^2$ 准确无偏时，在真值处 $\chi^2$ 近似服从自由度为 $\nu$ 的卡方分布，其期望满足 $\mathbb{E}[\chi^2_\nu] \approx 1$ 、标准差为 $\sqrt{2/\nu}$ 。若 $\chi^2_\nu \gg 1$ ，提示存在未建模的物理或仪器系统偏差，或者噪声标准差被低估；若 $\chi^2_\nu \ll 1$ ，则往往意味着噪声被高估或模型过度参数化。

### 11.4.2 源码解剖：`fit_wls` 与有界信赖域反射法（TRF）

精读 `src/arspectwin/infer/wls.py::fit_wls`（第 29–80 行），我们可以看到一段极为干净、克制的参考实现：

1. **前置契约防御**：严格检查 `observation` 与 `standard_deviation` 为同形一维有限数组且 `sigma > 0`，`initial` 非空一维，并在每次回调 `residual(parameters)` 时校验正演预测 `predicted` 形状匹配且全为有限数（杜绝 `NaN`/`Inf` 静默混入优化器）；
2. **有界信赖域反射法求解**：调用 `scipy.optimize.least_squares(residual, initial_value, bounds=bounds)`。当存在有限箱式约束 $\mathbf{l} \le \boldsymbol{\theta} \le \mathbf{u}$ 时，SciPy 默认采用 Branch–Coleman–Li 提出的**信赖域反射法（Trust Region Reflective, TRF）**。与经典无约束 Levenberg–Marquardt 算法不同，TRF 在每一步迭代 $\boldsymbol{\theta}^{(k)}$ 处构造加权残差的局部线性化二次模型：

$$
\min_{\mathbf{p} \in \mathbb{R}^{N_{\mathrm{param}}}} \; m_k(\mathbf{p}) = \frac{1}{2}\left\|\mathbf{r}_k + J_k \mathbf{p}\right\|_2^2 \quad \text{s.t.}\quad \left\|D_k \mathbf{p}\right\|_2 \le \Delta_k, \quad \mathbf{l} \le \boldsymbol{\theta}^{(k)} + \mathbf{p} \le \mathbf{u}
$$

   - **公式来源**：Branch, Coleman & Li (1999) 信赖域反射子问题，对应 `scipy.optimize.least_squares(..., method="trf")`；
   - **核心机理**：对角仿射缩放矩阵 $D_k$ 依据当前迭代点距箱式边界的距离自适应构造（越接近某边界且负梯度指向该边界时，对应缩放权重越小，防止试探步直接撞死在边界上）；若二维子空间试探步越过可行域边界，算法沿边界做一次分段“反射（Reflection）”搜索，从而能够沿着复杂高维箱式边界平稳滑动；随后计算实际下降量与二次模型预测下降量之比 $\rho_k = \frac{\chi^2(\boldsymbol{\theta}^{(k)}) - \chi^2(\boldsymbol{\theta}^{(k)} + \mathbf{p})}{m_k(\mathbf{0}) - m_k(\mathbf{p})}$ ，动态放大或收缩信赖域半径 $\Delta_k$ 。
3. **局部协方差与边界激活记录**：收敛后，`fit_wls` 构造信息矩阵 $I = J^\mathrm{T} J$ ，仅当观测数不少于参数数且 `np.linalg.matrix_rank(information) == information.shape[0]`（严格满秩）时才求逆计算协方差，并在 $\nu > 0$ 时乘以 $\chi^2_\nu$ （`covariance *= reduced`，即经典频数派按经验残差方差重标定误差棒的做法）；若信息矩阵秩亏，则直接返回 `covariance=None` 拒绝伪造误差棒。同时，`FitResult.active_bounds` 完整保存 `optimized.active_mask`（每个分量取 `-1` 表示触下界、`0` 表示严格内点、`+1` 表示触上界）。

### 11.4.3 高斯先验最大后验（MAP）估计与增广残差技巧

在许多实际反演任务中，单纯的数据似然函数 $\chi^2_{\mathrm{data}}(\boldsymbol{\theta})$ 可能在某些参数方向上极其平坦（例如仅凭几条氩线难以同时独立区分激发温度 $T_{\mathrm{exc}}$ 与相对响应倾斜 $s_R$ ）。如果在物理或独立实验标定层面存在关于部分或全部参数的先验统计知识，即可在贝叶斯框架下引入独立高斯先验分布：

$$
p(\boldsymbol{\theta}) = \prod_{i} \frac{1}{\sqrt{2\pi}\,\sigma_{\mathrm{prior}, i}} \exp\!\left[-\frac{1}{2}\left(\frac{\theta_i - \mu_{\mathrm{prior}, i}}{\sigma_{\mathrm{prior}, i}}\right)^2\right]
$$

根据贝叶斯定理 $p(\boldsymbol{\theta} \mid \mathbf{y} _ {\mathcal{M}}) \propto p(\mathbf{y} _ {\mathcal{M}} \mid \boldsymbol{\theta})\,p(\boldsymbol{\theta})$ ，两边取负自然对数，**最大后验（Maximum A Posteriori, MAP）**估计等价于极小化去掉常数项后的负对数后验：

$$
-\ln p(\boldsymbol{\theta} \mid \mathbf{y}_{\mathcal{M}}) = \frac{1}{2}\underbrace{\sum_{p \in \mathcal{M}} \left(\frac{\mu_p(\boldsymbol{\theta}) - y_p}{\sigma_p}\right)^2}_{\chi^2_{\mathrm{data}}(\boldsymbol{\theta})} + \frac{1}{2}\underbrace{\sum_{i} \left(\frac{\theta_i - \mu_{\mathrm{prior}, i}}{\sigma_{\mathrm{prior}, i}}\right)^2}_{\chi^2_{\mathrm{prior}}(\boldsymbol{\theta})} + \mathrm{const}
$$

- **公式来源**：独立高斯似然与独立高斯先验共轭正则化推导；代码实现见 `src/arspectwin/infer/map.py::fit_map`；
- **统计与正则化意义**：从优化视角看， $\chi^2_{\mathrm{prior}}(\boldsymbol{\theta})$ 正是带物理量纲与不确定度权重的广义 Tikhonov 正则项（Ridge Penalty）。当某个参数方向的数据信息充裕（ $J_{\mathrm{data}}^\mathrm{T} J_{\mathrm{data}}$ 对应特征值远大于 $\sigma_{\mathrm{prior}, i}^{-2}$ ）时，数据主导后验峰值；当数据几乎不含该方向信息时，先验项平滑地将估计拉回先验均值 $\mu_{\mathrm{prior}, i}$ ，并把原本奇异的黑塞矩阵（Hessian）抬升为严格正定。

精读 `src/arspectwin/infer/map.py::fit_map`（第 45–94 行），可以学到一个极为精妙的数值工程技巧——**增广残差拼接（Augmented Residual Stacking）**。代码并没有改用一般无结构拟牛顿法去最小化标量目标，而是直接把数据加权残差与先验加权残差沿一维拼接：

```python
data_residual = (prediction - observed) / sigma
prior_residual = (parameters - prior.mean) / prior.standard_deviation
return np.asarray(np.concatenate((data_residual, prior_residual)), dtype=np.float64)
```

这样做的数学威力在于：增广残差向量 $\mathbf{r} _ {\mathrm{aug}}(\boldsymbol{\theta}) = [\mathbf{r} _ {\mathrm{data}}(\boldsymbol{\theta});\; \mathbf{r} _ {\mathrm{prior}}(\boldsymbol{\theta})]^\mathrm{T}$ 的二范数平方恰好等于 $\chi^2_{\mathrm{data}} + \chi^2_{\mathrm{prior}}$ ，因而可以直接复用高精度 Gauss–Newton / TRF 求解器 `scipy.optimize.least_squares`！更妙的是，增广 Jacobian $J_{\mathrm{aug}} = [J_{\mathrm{data}};\; \Sigma_{\mathrm{prior}}^{-1/2}]$ 的法矩阵自动满足：

$$
J_{\mathrm{aug}}^\mathrm{T} J_{\mathrm{aug}} = J_{\mathrm{data}}^\mathrm{T} J_{\mathrm{data}} + \Sigma_{\mathrm{prior}}^{-1}
$$

它正是拉普拉斯近似（Laplace Approximation）下的**后验精度矩阵（Posterior Precision Matrix）**！请注意 `fit_map` 与 `fit_wls` 在协方差计算上的一个极易被初学者忽略的本质差别：`fit_map` 第 78–83 行计算 `covariance = np.linalg.inv(information)` 后，**绝不**乘以约化卡方 $\chi^2_\nu$ 。原因在于贝叶斯后验方差是由已知数据似然精度与先验精度之和绝对定标的；乘以经验 $\chi^2_\nu$ 会混淆先验罚项与观测噪声，破坏贝叶斯后验的统计一致性。同时，`MapResult` 显式拆分记录了 `data_chi_square`、`prior_chi_square` 和 `negative_log_posterior_up_to_constant = 0.5 * (data_chi_square + prior_chi_square)`，方便研究者检查“拟合改善究竟是靠数据驱动，还是被过强先验强行拖拽”。

在六参数联合反演中，ArSpecTwin 还进一步展示了**选择性单参数先验**的科学克制设计：`src/arspectwin/infer/response_prior.py::ResponseTiltGaussianPrior` 仅对第 5 个参数 `response_tilt_fraction`（ $s_R$ ）施加高斯惩罚，明确声明不对温度、柱密度、线宽、背景幅值或背景斜率施加任何先验，并在文档字符串中写明：*“Constructing this object does not certify any calibration source. Pass None to the fit API to disable the penalty exactly.”* 在 `fit_joint_shape_observation` 中，当传入 `response_prior` 时，代码只需在正演输出末尾追加一个元素 `[values[4]]`、在观测与标准差数组末尾分别追加 `mean_fraction` 与 `standard_deviation_fraction`，即可在零侵入修改底层多起点优化器的前提下精确实现局部 MAP 约束。

### 11.4.4 硬计算预算与配置驱动有界拟合：`bounded_fit.py`

在交互式科研工作台或批量实验脚本中，病态优化最危险的工程事故是“失控的无限函数求值”或“静默返回未收敛的半成品”。`src/arspectwin/infer/bounded_fit.py` 为此构建了一套严格的配置驱动有界拟合封装层：

- **`BoundedParameter` 与 `BoundedFitSpec`**：借助 Pydantic 强校验保证所有参数下界严格小于上界（`lower < upper`）、主起点与所有附加起点均有限且严格落在 `[lower, upper]` 之内，并强制 `failure_policy: Literal["retain_all"] = "retain_all"` 与正整数求值预算 `max_evaluations > 0`；
- **硬预算包装器 `_BudgetedModel`**：在每次调用底层正演模型前累加计数器 `self.evaluations`；一旦达到上限 `self.maximum`，立即置位 `self.exceeded = True` 并抛出内部异常 `_BudgetExceeded`。无论是单起点 `fit_bounded_wls` 还是多起点 `fit_bounded_wls_multistart`，一旦预算耗尽，都不会返回“最后一个碰巧算出来的参数向量”，而是返回明确阻断结果 `BoundedFitResult(status="blocked", reason_code="fit_budget_exhausted", parameters=None, objective=None, ...)`，同时完整保留耗尽前的所有尝试记录 `attempts`；
- **真实实验门禁 `_experimental_gate`**：面向真实实验数据的 `fit_bounded_experimental` 在启动任何一次 `L-BFGS-B` 优化迭代之前，必须连续通过 6 道硬性授权门槛（仅允许 `software_debug_only` 调试态、数据与仪器经科学批准、存在合法计数方差提供者、存在标定协方差提供者、拒绝将静态协方差用于连续拟合、标定协方差经科学批准）。任意一关未过，立即返回对应 `reason_code` 阻断，零次调用目标函数。

---

## 11.5 多起点审计、防伪收敛与线宽消融实验

在非凸非线性反演中，单个初值点启动的局部优化器（无论是 TRF 还是 L-BFGS-B）只能保证单调下降到某个**驻点（Stationary Point）**或箱式边界上的受约束局部极小点。若只跑一个起点，研究者根本无法分辨以下四种截然不同的情形：

1. 目标函数在可行域内存在唯一尖锐全局极小，优化器可靠抵达内点解；
2. 目标函数呈细长平底峡谷，不同起点停在卡方几乎相同但物理参数相去甚远的不同位置；
3. 目标函数存在多个分离的局部极小，当前起点掉进了物理错误的次优谷底；
4. 优化器在某些起点因雅可比奇异、数值溢出或步长耗尽而崩溃，但代码只打印了幸存的某一次运行结果。

### 11.5.1 多起点审计架构与“全失败保留”原则

`src/arspectwin/infer/multistart.py` 为 WLS 和 MAP 提供了统一的多起点审计包装器 `fit_wls_multistart` 与 `fit_map_multistart`。其核心设计哲学可以概括为三条铁律：

#### 铁律一：绝不静默丢弃失败尝试

每一次起点运行都被封装为一个不可变的 `OptimizationAttempt` 记录，状态由三值枚举 `OptimizationAttemptStatus` 精确刻画：
- `SUCCESS`（`"success"`）：底层优化器返回 `result.success == True` 且目标函数值为有限实数；
- `OPTIMIZER_FAILED`（`"optimizer_failed"`）：优化器未报错但未满足收敛条件（如达到最大迭代次数或步长停滞），仍保留其终止时的 `parameters`、`objective`、`message`、`evaluations` 与 `active_bounds`；
- `EXCEPTION`（`"exception"`）：正演求值或优化器内部抛出异常（如预算耗尽或数值异常），显式捕获并记录 `error_type` 与 `error_message`，其余数值字段置 `None`。

为什么连 `OPTIMIZER_FAILED` 和 `EXCEPTION` 都必须原样保存在 `MultiStartResult.attempts` 元组中？假设你投了 16 个起点，其中 15 个全部发散或异常，仅有 1 个碰巧返回 `success=True`。如果软件像某些黑盒工具那样偷偷过滤掉失败记录、只展示“最优解”，研究者就会产生“模型稳健收敛”的严重错觉——这在统计学上称为**幸存者偏差（Survivorship Bias）**。保留全部尝试记录，使 `successful_attempts / len(attempts)` 成为衡量目标函数数值地形健康度的第一手审计证据。

#### 铁律二：显式边界激活诊断（`best_solution_on_boundary`）

在所有 `SUCCESS` 尝试中，`_run_multistart` 按最小目标值选出最佳尝试 `best`，并立即检查其边界激活掩膜：

$$
\texttt{best\_solution\_on\_boundary} = \exists i \in \{0, \dots, N_{\mathrm{param}}-1\},\; \texttt{active\_bounds}_i \neq 0
$$

一旦最优解有任何一个分量紧紧贴在人为设定的箱式下界（`-1`）或上界（`+1`）上，说明无约束局部极小点位于预设物理范围之外——这通常意味着：要么该参数在当前观测信噪比/分辨率下几乎不可辨识（噪声把解推向边界），要么物理模型存在显著系统误差（例如真实响应存在负倾斜但模型强行固定响应平坦，迫使温度或线宽撞界补偿），要么预设搜索区间本身设得过窄。在 `m1_joint_response_background.py` 第 217–223 行中，即使多起点成功运行完毕，只要 `best_solution_on_boundary` 为真，该样本的状态就会被直接降级标记为 `"boundary_limited"`，绝不标为 `"converged"`！

#### 铁律三：多解最大尺度分离度（`maximum_scaled_solution_separation`）

当存在多个 `SUCCESS` 尝试（记其收敛解集合为 $\{\hat{\boldsymbol{\theta}}^{(1)}, \dots, \hat{\boldsymbol{\theta}}^{(K)}\}$ ）时，`_run_multistart` 计算任意两个成功解之间在给定特征尺度 $\mathbf{s} = (s_0, \dots, s_{N_{\mathrm{param}}-1})^\mathrm{T}$ 下的无穷范数最大分离度：

$$
D_{\max} = \max_{1 \le a < b \le K} \; \max_{0 \le i < N_{\mathrm{param}}} \frac{\left|\hat{\theta}_i^{(a)} - \hat{\theta}_i^{(b)}\right|}{s_i}
$$

- **公式来源**：`src/arspectwin/infer/multistart.py::_run_multistart`（第 149–155 行）；
- **无量纲含义**： $D_{\max}$ 无量纲；对于对数编码参数（ $s_i = 1.0$ ）， $D_{\max} = 0.1$ 对应不同起点收敛解的绝对对数差达 $0.1$ （约 $10\%$ 的物理相对分歧）；
- **不一致判决**：若 $D_{\max} > \epsilon_{\mathrm{tol}}$ （`relative_solution_tolerance`，默认 `1e-4`，在六参数噪声研究中按需设为 `0.1`），则触发 `inconsistent_solutions = True`，在 `m1_joint_response_background.py` 中对应将样本状态降级为 `"inconsistent_solutions"`。

需要特别提醒读者的是 `fit_joint_shape_observation` 文档字符串里的一句科学格言：

> *"Optimizer convergence, boundaries and inter-start disagreement are separate diagnostics, not an accuracy claim."*（优化器收敛、边界激活与起点间分歧是彼此独立的数值诊断，绝不是物理准确性的宣称。）

即便 10 个起点全部以内点形式高度一致地收敛到同一点（`status="converged"`），如果正演模型本身存在未建模的响应倾斜或缺失跃迁通道，这 10 个起点依然可能众口一词地收敛到同一个**有偏的错误物理值**！验证这一区别正是多分支消融实验与第 12 章可辨识性诊断的使命。

### 11.5.2 案例剖析：固定线宽 vs. 自由线宽消融实验

在全栈工作台的模拟反演服务 `backend/m1_recovery_sim.py` 中，封装了一个极具教学价值的对照开关：`fix_intrinsic_width: bool`（默认 `False`）。它直接对应 `src/arspectwin/infer/m1_counts.py::make_m1_log_expected_count_forward` 中的分支设计：

- **对照臂 A（固定线宽，`fix_intrinsic_width=True`）**：仅反演 2 个对数参数 $(\ln T_{\mathrm{exc}}, \ln N_{\mathrm{tot}})$ ，本征高斯线宽 $\sigma_{\mathrm{int}}$ 锁定在已知真值（例如默认配置中的 $20\,\mathrm{pm} = 2\times 10^{-11}\,\mathrm{m}$ ）；
- **对照臂 B（自由线宽，`fix_intrinsic_width=False`）**：联合反演 3 个对数参数 $(\ln T_{\mathrm{exc}}, \ln N_{\mathrm{tot}}, \ln \sigma_{\mathrm{int}})$ ，让优化器从含噪计数谱中同时提取温度、柱密度与本征线宽。

让我们从第一性原理计算一下为何这两条分支在通用硅阵列光谱仪预设（`generic_silicon_oes_v1`，仪器分辨率典型 $\mathrm{FWHM} _ {\mathrm{ILSF}} \sim 0.1\text{–}0.3\,\mathrm{nm}$ ）下会呈现出截然不同的数值行为。对于高斯型本征轮廓与高斯型仪器线型的卷积，观测到的谱线总高斯标准差为：

$$
\sigma_{\mathrm{tot}} = \sqrt{\sigma_{\mathrm{int}}^2 + \sigma_{\mathrm{ILSF}}^2}
$$

对自然对数参数 $\ln \sigma_{\mathrm{int}}$ 求导，得观测线宽对本征线宽的对数灵敏度：

$$
\frac{\partial \ln \sigma_{\mathrm{tot}}}{\partial \ln \sigma_{\mathrm{int}}} = \frac{\sigma_{\mathrm{int}}^2}{\sigma_{\mathrm{int}}^2 + \sigma_{\mathrm{ILSF}}^2} = \frac{1}{1 + (\sigma_{\mathrm{ILSF}} / \sigma_{\mathrm{int}})^2}
$$

- **公式来源**：双高斯卷积方差可加性的一阶对数微分推导；
- **SI 单位**： $\sigma_{\mathrm{tot}}, \sigma_{\mathrm{int}}, \sigma_{\mathrm{ILSF}}$ 均为 $\mathrm{m}$ （常用皮米 $\mathrm{pm} = 10^{-12}\,\mathrm{m}$ 表达），对数灵敏度无量纲；
- **定量震撼**：代入 $\sigma_{\mathrm{int}} = 20\,\mathrm{pm}$ 与 $\mathrm{FWHM} _ {\mathrm{ILSF}} = 0.2\,\mathrm{nm}$ （对应 $\sigma_{\mathrm{ILSF}} = \mathrm{FWHM}/(2\sqrt{2\ln 2}) \approx 84.9\,\mathrm{pm}$ ），上式分母高达 $1 + (84.9/20)^2 \approx 19.0$ ！也就是说，本征线宽 $\sigma_{\mathrm{int}}$ 剧烈变化 **$50\%$**，在探测器像元上引发的总谱线宽度变化还不到 **$2.6\%$**！如果再叠加有限像素采样与光子散粒噪声，自由线宽分支呈现三大典型现象：
  1. **线宽恢复误差大幅放大或触碰箱式边界**： $\ln \sigma_{\mathrm{int}}$ 的相对误差与 Fisher 对数标准差 `fisher_log_std` 远高于 $\ln T_{\mathrm{exc}}$ 和 $\ln N_{\mathrm{tot}}$ ，在低信噪比或粗分辨率下极易触发 `hit_bound = True`（`backend/m1_recovery_sim.py` 第 363–367 行按距边界不超过区间跨度 $10^{-4}$ 判定）；
  2. **优化求值次数上升**：原本光滑迅速收敛的二维碗状地形，在引入弱约束的第三维 $\ln \sigma_{\mathrm{int}}$ 后变为狭长浅谷，需要更多次前向求值（`evaluations`）；
  3. **对温度与柱密度的间接泄漏**：当 $\sigma_{\mathrm{int}}$ 在噪声驱使下偏离真值时，线芯峰值高度与线翼面积的微小再分配会略微牵动 $\ln N_{\mathrm{tot}}$ 乃至 $\ln T_{\mathrm{exc}}$ 的估计，并在多参数相关矩阵中显现非零非对角项。

在 `backend/m1_recovery_sim.py` 的返回结构 `M1RecoverySimResponse` 中，除了输出所有逐参数误差表与局部 Fisher 摘要外，还强制携带三个不可关闭的科研声明字段：
- `simulation_assumption_only = True`
- `experimental_validation = False`
- `scientific_scope_note = "Synthetic noisy detector benchmark using configured instrument assumptions; T_exc is effective excitation temperature (not T_e); not experimental validation."`

此外，在生成前端绘图数据时（第 471–484 行），任何被 `fit_mask` 排除的不可用像元（饱和像元或坏像元）在 `observed_counts`、`expected_true_counts`、`fitted_counts` 与 `weighted_residuals` 中均显式输出为 `None`，使前端曲线自然断开，绝不用 `0.0` 填充冒充有效观测数据。这种“在物理公式、统计诊断与接口载荷三个层面同时守住诚实边界”的写法，正是科学软件区别于普通演示代码的分水岭。

---

## 11.6 动手实验：含噪计数域 WLS 反演与多起点审计

本节配套实验脚本位于 `[lab11_noisy_wls_multistart.py](./labs/lab11_noisy_wls_multistart.py)`，完全基于仓库内置公开原子快照与通用仪器预设，无私有数据依赖。请在项目根目录的 `.venv` 虚拟环境中运行：

```powershell
.venv/Scripts/python.exe docs/textbook/labs/lab11_noisy_wls_multistart.py
```

### 实验内容与观察引导

1. **含噪合成观测与掩膜审计**：实验使用公开 12 线 Ar I 选线清单和通用阵列光谱仪模板生成一条带泊松散粒噪声、读出噪声与 ADC 量化噪声的模拟计数谱，并调用 `detector_count_fit_mask` 与 `detector_count_standard_deviation_counts` 构造有效拟合像元掩膜与代入标准差权重；
2. **多起点有界 WLS 与全尝试保留**：从一组分散在物理参数空间不同象限的初始点（含刻意偏远的初值）出发，调用 `fit_wls_multistart` 在自然对数空间执行有界 TRF 反演，打印 `MultiStartResult` 中每一次 `OptimizationAttempt` 的状态、目标卡方值、求值次数、边界激活掩膜与 `maximum_scaled_solution_separation`；
3. **固定线宽 vs. 自由线宽对照**：对比锁定本征线宽（2 参数）与释放本征线宽（3 参数）时的参数恢复相对误差与边界激活行为，亲手验证 $\sigma_{\mathrm{int}} \ll \sigma_{\mathrm{ILSF}}$ 区域本征线宽反演的病态特征；
4. **选做拓展**：尝试将实验中的读出噪声提高 10 倍或人为将满阱容量降低以触发强线线芯饱和，观察 `detector_count_fit_mask` 剔除饱和像元前后，温度与柱密度反演偏差及 $\chi^2_\nu$ 的剧烈变化。

---

## 11.7 习题与思考题

1. **概念辨析（Hadamard 适定性与两步法）**：结合 11.1 节的推导，说明为什么传统“先除相对响应、扣连续谱本底、单线高斯积分，再做玻尔兹曼线性回归”的两步法在存在相近谱线重叠、弱线低信噪比或强线线芯饱和时会系统性劣于计数域直接联合反演。在什么理想极限下，两种方法会给出统计等价的激发温度估计？
2. **数学推导（对数–线性混合重参数化的 Jacobian 变换）**：设正演模型 $\boldsymbol{\mu}(\boldsymbol{\theta} _ {\mathrm{phys}})$ 对物理参数 $\boldsymbol{\theta} _ {\mathrm{phys}}$ 的 Jacobian 为 $J_{\mathrm{phys}}$ 。求经 `encode_joint_parameters` 变换后的编码空间 Jacobian $J_{\eta}$ 与 $J_{\mathrm{phys}}$ 之间的显式矩阵关系，并证明：对于任意全正对角矩阵 $D$ ，若仅做参数列线性缩放而不引入先验，无约束 WLS 的最优物理参数解 $\hat{\boldsymbol{\theta}} _ {\mathrm{phys}}$ 保持不变，但信赖域步长轨迹与信息矩阵条件数会发生显著改变。
3. **统计分析（Neyman vs. Pearson $\chi^2$ 与量化噪声）**：比较计数域中代入观测方差 $\hat{\sigma} _ p^2 = y_p + \sigma_{\mathrm{read}}^2 + \Delta_q^2/12$ （Neyman 权重）与模型期望方差 $\sigma_p^2(\boldsymbol{\theta}) = \mu_p(\boldsymbol{\theta}) + \sigma_{\mathrm{read}}^2 + \Delta_q^2/12$ （Pearson 权重）在低计数区（如 $y_p \sim 5$ 、 $\sigma_{\mathrm{read}} = 0.5$ ）对拟合幅度的系统偏置方向（提示：考虑向下涨落 $y_p < \mu_p$ 的像元在 Neyman 权重中获得了更大还是更小的权重？）。对于 16-bit ADC、满阱 $C_{\mathrm{FW}} = 65535\,\mathrm{counts}$ 、读出噪声 $\sigma_{\mathrm{read}} = 3\,\mathrm{counts}$ 的探测器，计算量化噪声项 $\Delta_q^2/12$ 占读出噪声方差的百分比。
4. **贝叶斯推导（MAP 增广残差与后验协方差）**：从高斯似然与独立高斯先验出发，证明 `src/arspectwin/infer/map.py::fit_map` 通过拼接残差向量 $\mathbf{r} _ {\mathrm{aug}} = [\mathbf{r} _ {\mathrm{data}};\; \mathbf{r} _ {\mathrm{prior}}]$ 所极小化的二范数平方严格等于 $2\times(-\ln p(\boldsymbol{\theta}\mid \mathbf{y}) - \mathrm{const})$ 。进一步分析：如果强行像 `fit_wls` 那样把 `fit_map` 的协方差乘以数据约化卡方 $\chi^2_\nu$ ，会在模型失配（ $\chi^2_\nu = 10$ ）时对先验约束产生何种荒谬的扭曲？
5. **数值诊断（多起点分离度与边界激活）**：在一次六参数 `fit_joint_shape_observation` 运行中，8 个起点全部返回 `OptimizationAttemptStatus.SUCCESS`，目标 $\chi^2$ 均落在 $[4120.1, 4120.4]$ 之间（自由度 $\nu = 4090$ ），但 `maximum_scaled_solution_separation = 0.42` 超过容差 `0.1`，且 `best_solution_on_boundary = False`。请解释为什么会出现“目标卡方几乎完全一致，但参数解明显不一致”的现象，并给出至少两种下一步的物理或数值诊断手段。
6. **编程实践（选择性先验消融）**：基于 `src/arspectwin/infer/wls.py`、`src/arspectwin/infer/map.py` 与 `src/arspectwin/infer/response_prior.py`，编写一个独立测试脚本：构造一条带未知响应倾斜 $s_R^\star = +0.15$ 的合成 M1 计数谱，对比 (a) 固定 $s_R = 0$ （模型失配）、(b) 自由估计 $s_R$ 无先验、(c) 对 $s_R$ 施加均值 $0.12$ 、标准差 $0.05$ 的 `ResponseTiltGaussianPrior` 三种情况下， $T_{\mathrm{exc}}$ 的恢复偏差与 `data_chi_square` / `prior_chi_square` 的变化规律。

---

## 11.8 参考文献

1. Hadamard, J. (1902). *Sur les problèmes aux dérivées partielles et leur signification physique*. Princeton University Bulletin, 13, 49–52.
2. Aster, R. C., Borchers, B., & Thurber, C. H. (2018). *Parameter Estimation and Inverse Problems* (3rd ed.). Elsevier.
3. Tarantola, A. (2005). *Inverse Problem Theory and Methods for Model Parameter Estimation*. SIAM.
4. Branch, M. A., Coleman, T. F., & Li, Y. (1999). A subspace, interior, and conjugate gradient method for large-scale bound-constrained minimization problems. *SIAM Journal on Scientific Computing*, 21(1), 1–23.
5. Nocedal, J., & Wright, S. J. (2006). *Numerical Optimization* (2nd ed.). Springer.
6. Press, W. H., Teukolsky, S. A., Vetterling, W. T., & Flannery, B. P. (2007). *Numerical Recipes: The Art of Scientific Computing* (3rd ed.). Cambridge University Press.（第 15 章：Modeling of Data）
7. Cash, W. (1979). Parameter estimation in astronomy through application of the likelihood ratio. *The Astrophysical Journal*, 228, 939–947.

---

> [← 上一章：第 10 章 时间分辨扫描采集与真实实验标定接口](./ch10_scan_acquisition_and_calibration.md) · [返回总目录](./README.md) · [下一章：第 12 章 Fisher 信息矩阵、参数补偿与可辨识性诊断 →](./ch12_fisher_and_identifiability.md)

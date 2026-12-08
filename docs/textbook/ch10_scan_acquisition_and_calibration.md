# 第 10 章｜时间分辨扫描采集与真实实验标定接口

> [← 上一章：第 9 章 阵列光谱仪的光学与光电探测数字孪生](./ch09_spectrometer_digital_twin.md) · [返回总目录](./README.md) · [下一章：第 11 章 计数域参数反演与病态非线性优化 →](./ch11_count_domain_inversion.md)

---

## 学习目标与学科坐标

- **学科定位**：仪器科学（● 核心）、实验物理与诊断（● 核心）、软件工程与 CI（● 核心）。
- **核心问题**：当诊断对象从稳态直流放电转向亚微秒脉冲等离子体，或当研究流程从纯软件模拟迈向真实实验室发射光谱（Optical Emission Spectroscopy, OES）接入时，采集物理模型、硬件非线性边界与数据标定契约如何协同防止“未标定结果冒充实测验证”？
- **读完本章后，你应当能够**：
  1. 阐明阵列光谱仪在脉冲等离子体时间分辨诊断中的物理瓶颈，以及“单色仪（Monochromator）+ 光电倍增管（Photomultiplier Tube, PMT）+ 多通道光子计数器（Multichannel Scaler / Photon Counter）”时间分箱扫描系统的工作机理；
  2. 推导时间分箱扫描采集的离散时间轴、期望计数分配、泊松抽样及重复累积统计特性，并解释死时间（Dead Time）、脉冲重叠（Pulse Pile-up）与忙时（Busy Time）如何构成不可硬编码的硬件非线性边界；
  3. 掌握真实实验 OES 六类基础标定文件（`ExperimentFileRole`）的物理意义、实验室定标方法与强制国际单位制（SI）表结构，定量评估相对光谱响应倾斜对电子温度测量的系统偏置；
  4. 剖析 ArSpecTwin 中 `EXP-AR-v1.0.0` 接收审计、只读观测组装、非破坏性预处理及 `CountVarianceProvider` 插件边界的完整代码实现，理解“契约先行”与人机分离门禁的科研工程哲学。

---

## 10.1 阵列光谱仪的局限与时间分辨扫描光谱系统

第 9 章构建了基于线阵或面阵硅探测器（CCD/CMOS）的阵列光谱仪数字孪生模型。此类仪器依托光栅将 $200\text{–}1100\,\mathrm{nm}$ 的宽波段一次性色散投影到数千个像元上，能在单次曝光内同步捕获多条谱线与连续谱背景，在稳态直流磁控溅射（Direct Current Magnetron Sputtering, DCMS）或射频容性耦合等离子体（CCP）的稳态诊断中具备显著的多通道并行优势（Multiplex Advantage）。

然而，一旦面对现代低温等离子体工业与前沿研究中的强瞬态脉冲放电——例如脉冲宽度 $20\text{–}200\,\mu\mathrm{s}$ 、峰值功率密度高达数 $\mathrm{kW\,cm^{-2}}$ 的高功率脉冲磁控溅射（High-Power Impulse Magnetron Sputtering, HiPIMS），或上升沿仅数纳秒至数十纳秒的纳秒脉冲介质阻挡放电（Nanosecond-Pulsed DBD）——传统阵列光谱仪立刻面临三重物理瓶颈：

1. **曝光时间与读出死区的毫秒级门槛**：普通背照式 CCD 或线阵 CMOS 的最短机械/电子快门时间通常在微秒至毫秒量级，且全帧读出与模数转换耗时往往达数毫秒，无法在单次微秒级脉冲内部按 $5\text{–}100\,\mathrm{ns}$ 步长连续切片追踪激发态布居的上升、自溅射转折与余辉（Afterglow）衰减动力学；
2. **弱信号信噪比受读出噪声压制**：即便借助微通道板像增强器构成门控增强型 CCD（Intensified CCD, ICCD）将光学快门压缩至纳秒量级，超短门宽下单次脉冲落入单个像元的光子数可能不足 10 个，若直接单帧读出极易被读出噪声、像增强器暗计数与荧光屏余辉淹没，且每次改变延迟时间都需重新触发与读出整幅帧图像，硬件成本与标定复杂度极高；
3. **有限的满阱动态范围**：如第 9 章所示，阵列探测器的单帧线性动态范围受限于满阱容量（典型 $10^4\text{–}10^5\,\mathrm{e^-}$ ）与 ADC 位宽（12–16 bit）。在脉冲放电中，主脉冲峰值与余辉晚期的线强可跨越 $4\text{–}6$ 个数量级，单次固定曝光极易在峰值处饱和溢出而在余辉处跌入本底噪声。

为突破上述局限，实验等离子体光谱学广泛采用**时间分辨单光子计数扫描系统（Time-Resolved Single-Photon Counting Scanning System）**，其经典硬件链路由三部分串联构成：

- **步进扫描单色仪（Scanning Monochromator）**：通常采用 Czerny–Turner 光路，由高精度步进电机或正弦杆机构驱动衍射光栅旋转，依次将选定的中心波长 $\lambda_c$ 成像至出射狭缝（Exit Slit）。与阵列光谱仪不同，单色仪在任一时刻仅允许中心波长附近一个窄通带（Bandpass，由线色散率与出入射狭缝宽度共同决定）的光通量通过。
- **光电倍增管（Photomultiplier Tube, PMT）**：紧接出射狭缝后方。入射单光子击中光电阴极（Photocathode）激发出光电子，经 8–12 级高电压打拿极（Dynode）串联二次电子发射，产生高达 $10^5\text{–}10^7$ 倍的雪崩电荷增益。阳极输出的纳秒级电流脉冲进入高速前置放大器与恒比/固定阈值脉冲甄别器（Discriminator），将单个有效光子事件转化为幅度和脉宽高度规整的逻辑脉冲（TTL/NIM）。由于每个光子在数字化前已完成高倍无噪声倍增，系统几乎消除了传统阵列探测器的高斯读出噪声，实现了真正的单光子计数灵敏度。
- **多通道光子计数器（Multichannel Scaler, MCS）**：以工业与科研界经典的 Stanford Research Systems **SR430** 为代表。计数器接收来自脉冲电源的同步触发信号（External Trigger），在触发到达后经过设定的时间零点偏移 $t_0$ ，将后续时间窗口均匀划分为 $N_t$ 个连续的时间箱（Time Bins），每个时间箱宽度为 $\Delta t$ （SR430 支持从 $5\,\mathrm{ns}$ 直至 $10.486\,\mathrm{ms}$ 的多档箱宽，单条记录最多可达 $16384$ 个时间箱）。每当逻辑脉冲到达时，计数器依据脉冲相对触发的延迟时间将其精准累加到对应时间箱的硬件寄存器中。固定光栅停留在波长 $\lambda_j$ 处，对周期性重复的等离子体脉冲累加 $N_{\mathrm{trig}}$ 次触发并可执行 $N_r$ 轮重复扫描（Repeat Scans），即可在单波长上以纳秒级分辨率测得完整的时间演化波形；随后光栅步进至下一波长 $\lambda_{j+1}$ ，循环往复，最终拼出高动态范围的时空–波长三维或四维光谱数据立方体。

下表系统对比了第 9 章阵列光谱仪与本章时间分辨扫描系统在核心仪器指标与物理建模边界上的差异：

| 对比维度 | 阵列光谱仪（CCD / CMOS，第 9 章） | 时间分辨扫描系统（单色仪 + PMT + 多通道计数器，第 10 章） |
|---|---|---|
| **波长采集方式** | 空间色散并行采集，单次曝光覆盖整个波段 | 光栅步进串行扫描，每次仅采样单个中心波长 $\lambda_j$ |
| **时间分辨率** | 典型 $\mathrm{ms}$ 级（门控 ICCD 可达 $\mathrm{ns}$ 级但逐延迟点重拍） | 硬件时间分箱直达 $5\,\mathrm{ns}$ 级，单次触发记录整段波形 |
| **主导探测噪声** | 光子散粒噪声 + 暗电流噪声 + 读出噪声 + 量化噪声 | 泊松光子计数噪声 + PMT 暗计数（无显著高斯读出噪声） |
| **高光强非线性机制** | 像元满阱饱和（Full-Well Saturation）、ADC 削顶、泛光（Blooming） | 探测器/甄别器**死时间（Dead Time）**、**脉冲重叠（Pulse Pile-up）**、计数器**忙时（Busy Time）**与寄存器溢出 |
| **放电稳定性要求** | 单帧即得整谱，允许单发或非重复瞬态放电 | 强烈依赖脉冲放电的周期可重复性（Shot-to-Shot Reproducibility） |
| **ArSpecTwin 源码入口** | `src/arspectwin/instrument/general.py` | `src/arspectwin/instrument/acquisition.py` |

需要特别指出：扫描采集虽然换取了极高的时间分辨率与单光子灵敏度，但也引入了新的实验系统误差源——如果长时程波长扫描期间等离子体工况发生漂移（如靶材刻蚀导致电压缓慢变化或腔室气压波动），不同波长的谱线实际上采集于不同的等离子体状态。因此，严格记录触发次数、时间零点、重复扫描轮次以及外接监控通道，是扫描光谱数据可追溯的前提。

---

## 10.2 时间分箱扫描采集的数学模型与数据结构

在 ArSpecTwin 仓库中，时间分箱扫描采集的数据契约、硬件授权门禁与纯软件合成回放集中实现于 `src/arspectwin/instrument/acquisition.py`，其配套自动化回归测试位于 `tests/test_scan_acquisition.py`。本节逐层解剖该模块从不可变数据结构到泊松计数生成的完整数学表达与工程边界。

### 10.2.1 显式不可变采集契约与离散时空网格

为了防止扫描轴、时间箱宽度、波长介质或累加方式在代码传递过程中发生隐式篡改，`src/arspectwin/instrument/acquisition.py` 采用 5 个冻结数据类（`@dataclass(frozen=True)`）将一次扫描采集的几何与统计参数拆解为互不混淆的原子契约：

1. **扫描波长轴 `ScanAxis`**：
   包含一维浮点数组 `center_wavelengths_m`（单位 $\mathrm{m}$ ）与强制显式声明的 `wavelength_medium`（`WavelengthMedium.AIR` 或 `WavelengthMedium.VACUUM`，定义于 `src/arspectwin/schemas.py`）。构造校验（`__post_init__`）强制要求波长数组非空、全为有限正数且**严格单调递增**（ $\lambda_{j+1} > \lambda_j$ ），杜绝重复波长点或乱序扫描列表混入插值与积分算子。
2. **时间分箱规格 `TimeBinSpec`**：
   由箱宽 `bin_width_s`（ $\Delta t > 0$ ，单位 $\mathrm{s}$ ）、箱数 `bin_count`（ $N_t \ge 1$ ，无量纲整数）与时间零点偏移 `time_zero_s`（ $t_0 \in \mathbb{R}$ ，默认 $0.0\,\mathrm{s}$ ）构成。
   根据该规格，第 $k$ 个时间箱（ $k \in \{0, 1, \dots, N_t - 1\}$ ）覆盖半开时间区间 $[t_0 + k\Delta t,\; t_0 + (k+1)\Delta t)$ ，其在 `ScanAcquisition.time_bins_s` 中定义的箱中心时刻为：

$$
t_k = t_0 + \left(k + \frac{1}{2}\right)\Delta t, \qquad k = 0, 1, \dots, N_t - 1
$$

   - **公式来源**：离散均匀直方图分箱的区间中点约定，源码见 `src/arspectwin/instrument/acquisition.py::ScanAcquisition.time_bins_s`；
   - **SI 单位**： $t_k, t_0, \Delta t$ 均为 $\mathrm{s}$ ， $k$ 无量纲；
   - **物理意义**：引入 $+0.5\,\Delta t$ 偏移可保证当信号随时间线性变化时，箱内积分均值精确对应箱中心时刻的瞬时值，避免将区间左端点误当采样时刻而引入 $\Delta t / 2$ 的系统相位超前误差。
3. **重复累积规格 `RepeatAccumulation`**：
   包含重复扫描轮次 `repeat_count`（ $N_r \ge 1$ ）与累积模式 `mode` $\in \{\texttt{"sum"}, \texttt{"mean"}\}$ 。
4. **扫描标定身份 `ScanCalibrationIdentity`**：
   面向真实硬件扫描的溯源契约，强制要求非空的 `monochromator_id`、`pmt_id`、`counter_id` 以及严格满足 `sha256:<64位小写十六进制>`（总长 71 字符）格式的 `calibration_file_sha256`。
5. **顶层采集规格 `ScanAcquisitionSpec`**：
   组合 `scan_id`、`axis: ScanAxis`、`time_bins: TimeBinSpec`、`trigger_count`（ $N_{\mathrm{trig}} \ge 1$ ）、`trigger_interval_s`（ $T_{\mathrm{trig}} > 0$ ，单位 $\mathrm{s}$ ）、`repeats: RepeatAccumulation` 以及最关键的安全布尔开关 `synthetic_test_only: bool = False`。
   第 $m$ 次触发（ $m \in \{0, 1, \dots, N_{\mathrm{trig}} - 1\}$ ）的离散触发时刻由 `ScanAcquisition.trigger_times_s` 给出：

$$
t_{\mathrm{trig}, m} = t_0 + m T_{\mathrm{trig}}, \qquad m = 0, 1, \dots, N_{\mathrm{trig}} - 1
$$

   此处触发序列假设相邻接受触发之间具有恒定名义周期 $T_{\mathrm{trig}}$ （例如重复频率 $f_{\mathrm{rep}} = 1/T_{\mathrm{trig}} = 1\,\mathrm{kHz}$ 对应 $T_{\mathrm{trig}} = 10^{-3}\,\mathrm{s}$ ）。

基于上述规格，采集结果容器 `ScanAcquisition` 严格封装三个多维数组，并在构造时执行自洽性硬校验：

- **原始计数张量 `counts`**：整数类型（`np.int64`），有限且非负，形状强制为四维：

$$
\mathrm{shape}(C) = (N_r,\; N_{\mathrm{trig}},\; N_t,\; N_\lambda)
$$

  其中四条轴依次对应重复扫描索引 $r$ 、触发索引 $m$ 、时间箱索引 $k$ 和扫描中心波长索引 $j$ 。保留未坍缩的四维结构，使后续诊断既能检查脉冲间抖动（沿 $m$ 轴），也能检验长时程扫描漂移（沿 $r$ 轴）。
- **期望计数张量 `expected_counts`**：浮点类型（`np.float64`），与 `counts` 形状完全一致，有限且非负。
- **沿重复轴累积后的计数张量 `accumulated_counts`**：浮点类型（`np.float64`），形状为 $(N_{\mathrm{trig}}, N_t, N_\lambda)$ 。`ScanAcquisition.__post_init__` 会实时重算 `np.sum(counts, axis=0)` 或 `np.mean(counts, axis=0)`，并用 `np.array_equal` 断言两者逐比特相等——这意味着任何外部脚本都不能在保留原始 `counts` 的同时悄悄对 `accumulated_counts` 做平滑、去尖峰或扣底而逃过校验。

### 10.2.2 合成扫描回放的期望计数、泊松抽样与累积统计

`src/arspectwin/instrument/acquisition.py::synthesize_scan_acquisition` 实现了从高分辨率物理光谱 `SpectrumV2` 到四维时间分箱计数张量的纯软件合成回放。其核心执行步骤与数学模型如下：

1. **介质与覆盖域硬检查**：
   首先调用 `validate_scan_request(spec)` 检查授权门禁（详见 §10.2.3）；接着断言源光谱 `spectrum.grid.wavelength_medium`、仪器模型 `model.wavelength_medium` 与扫描轴 `spec.axis.wavelength_medium` 三者完全一致（绝不隐式混用空气波长与真空波长），并确认扫描波长起止点严格位于源光谱网格内部：

$$
\lambda_{\mathrm{src},\min} \le \lambda_0 < \lambda_1 < \dots < \lambda_{N_\lambda - 1} \le \lambda_{\mathrm{src},\max}
$$

2. **统一谱密度坐标**：
   调用 `convert_spectral_density` 将源光谱统一换算至每米波长单位（`SpectralDensityUnit.PER_METRE`），记为 $L_\lambda(\lambda)$ ，单位 $\mathrm{W\,m^{-2}\,sr^{-1}\,m^{-1}}$ 。
3. **窄高斯探针与通量审计复用**：
   代码并未另起炉灶重写一套新的单色仪光学卷积引擎，而是复用第 9 章经过四套后端等价性审计的通用光谱仪模型 `GeneralSpectrometerModel` 与 `simulate_general_spectrometer`（`src/arspectwin/instrument/general.py`）。对每一个扫描中心波长 $\lambda_j$ ，程序先构造探针高斯标准差：

$$
\sigma_{\mathrm{probe}} = \min\!\left(0.05\,\mathrm{nm},\; \max\!\left(0.25\,\Delta\lambda_{\mathrm{scan},\min},\; 2\,\Delta\lambda_{\mathrm{grid}}\right)\right)
$$

   其中 $\Delta\lambda_{\mathrm{grid}} = \lambda_{\mathrm{src},1} - \lambda_{\mathrm{src},0}$ 为源网格间距， $\Delta\lambda_{\mathrm{scan},\min} = \min_j(\lambda_{j+1} - \lambda_j)$ 为最小扫描步距（单点扫描时默认取 $0.2\,\mathrm{nm}$ ）。随后在源网格上构造归一化的局域窄高斯探针谱密度：

$$
P_j(\lambda) = \frac{L_\lambda(\lambda_j)}{\sqrt{2\pi}\,\sigma_{\mathrm{probe}}} \exp\!\left[-\frac{(\lambda - \lambda_j)^2}{2\sigma_{\mathrm{probe}}^2}\right]
$$

   - **公式来源**：源码 `src/arspectwin/instrument/acquisition.py` 第 226–242 行；
   - **SI 单位与数值语义**：源谱密度 $L_\lambda(\lambda_j)$ 单位为 $\mathrm{W\,m^{-2}\,sr^{-1}\,m^{-1}}$ ， $\sigma_{\mathrm{probe}}$ 单位为 $\mathrm{m}$ ；高斯核 $(\sqrt{2\pi}\,\sigma_{\mathrm{probe}})^{-1}\exp[-(\lambda - \lambda_j)^2 / (2\sigma_{\mathrm{probe}}^2)]$ 满足单位波长积分归一化 $\int G_\sigma(\lambda - \lambda_j)\,\mathrm{d}\lambda = 1$ 。代码中直接将该窄带探针数组传入 `simulate_general_spectrometer`，并提取确定性通量审计结构体 `SpectralThroughputAudit`（`src/arspectwin/instrument/throughput.py`）中的预期信号计数总和：

$$
\mu_{\mathrm{sig}}(\lambda_j) = \texttt{observation.spectral\_throughput\_audit.expected\_signal\_counts\_sum}
$$

   - **适用条件与近似假设**：此构造明确声明为**软件探针回放模型（Software Replay Model）**。它验证了扫描中心遍历、仪器通带与响应加权以及通量审计链路的数值一致性，但假设源光谱在 $\lambda_j$ 附近可由单个线性插值幅值代表，且不包含真实单色仪的狭缝三角传递函数或光栅杂散光分布。
4. **时间分箱均匀分配与固定种子泊松抽样**：
   将单波长期望信号计数均摊到 $N_t$ 个时间箱，并沿重复轮次与触发轴广播形成四维期望张量：

$$
\mu_{r,m,k,j} = \frac{\mu_{\mathrm{sig}}(\lambda_j)}{N_t}, \qquad C_{r,m,k,j} \sim \mathrm{Poisson}(\mu_{r,m,k,j})
$$

   泊松随机抽样由显式传入的 NumPy 生成器 `rng: np.random.Generator` 执行（未传入时默认固定为 `np.random.default_rng(0)`），确保同一随机种子下四维计数张量与累积张量比特级可复现（如 `tests/test_scan_acquisition.py::test_scan_replay_is_deterministic_with_the_same_seed` 所示）。
5. **重复累积的统计特性与下游反演警示**：
   当沿重复轴 $r = 0, \dots, N_r - 1$ 执行累积时，由于各次重复的泊松抽样相互独立：
   - 在 **`sum` 模式**下：

$$
S_{m,k,j} = \sum_{r=0}^{N_r - 1} C_{r,m,k,j} \sim \mathrm{Poisson}\!\left(N_r \mu_{0,m,k,j}\right)
$$

     求和结果仍严格服从泊松分布，均值与方差均为 $N_r \mu$ ，信噪比 $\mathrm{SNR} = \sqrt{N_r \mu}$ 随 $\sqrt{N_r}$ 提升；
   - 在 **`mean` 模式**下：

$$
\bar{C}_{m,k,j} = \frac{1}{N_r}\sum_{r=0}^{N_r - 1} C_{r,m,k,j}, \qquad \mathbb{E}[\bar{C}] = \mu, \qquad \mathrm{Var}(\bar{C}) = \frac{\mu}{N_r}
$$

     虽然信噪比同样为 $\mu / \sqrt{\mu / N_r} = \sqrt{N_r \mu}$ ，但此时 $\bar{C}$ **不再满足泊松分布的“方差等于均值”恒等式**，其真实方差缩小了 $N_r$ 倍。在工程实践中，如果下游反演程序忽略了累积模式而直接套用 $\sigma^2 = \bar{C}$ 作为加权最小二乘权重，将把参数不确定度人为放大 $\sqrt{N_r}$ 倍并扭曲卡方检验自由度统计量。

### 10.2.3 真实 PMT/SR430 硬件非理想性物理边界与未标定硬阻断

读者可能会问：既然有了泊松计数模型，为什么不在 `src/arspectwin/instrument/acquisition.py` 里顺手加上 SR430 或典型 PMT 的死时间修正公式，让软件直接模拟或反演真实扫描数据？答案根植于单光子计数硬件的三类强非线性物理边界（公式来源：Knoll, *Radiation Detection and Measurement* 第 4 章）：

1. **死时间（Dead Time, $\tau_{\mathrm{d}}$ ）引起的非线性压缩与双值坍塌**：
   单光子脉冲经过 PMT 阳极电路、放大器与甄别器处理需要有限的最小分辨时间 $\tau_{\mathrm{d}}$ （单位 $\mathrm{s}$ ，典型值在数纳秒至数十纳秒之间）。按后续到达光子是否会延长死区，物理上分为两类理想极限模型：
   - **非瘫痪型（Non-paralyzable）模型**：处于死区期间到达的光子直接丢失，不延长当前死区。设真实光子到达率为 $R_{\mathrm{true}}$ （单位 $\mathrm{s^{-1}}$ ），观测计数率为 $R_{\mathrm{obs}}$ （单位 $\mathrm{s^{-1}}$ ），单位时间内系统处于死区的时间占比为 $R_{\mathrm{obs}}\tau_{\mathrm{d}}$ ，由此解得：

$$
R_{\mathrm{obs}} = \frac{R_{\mathrm{true}}}{1 + R_{\mathrm{true}}\tau_{\mathrm{d}}}
$$

     当 $R_{\mathrm{true}} \ll 1/\tau_{\mathrm{d}}$ 时退化为线性响应 $R_{\mathrm{obs}} \approx R_{\mathrm{true}}$ ；当 $R_{\mathrm{true}} \to \infty$ 时趋于渐近饱和上限 $R_{\max} = 1/\tau_{\mathrm{d}}$ 。
   - **瘫痪型（Paralyzable / Extendable）模型**：在死区尚未结束时到达的新光子虽然不被单独计数，却会重新触发电路并把死区再向后延长 $\tau_{\mathrm{d}}$ 。由于泊松过程中相邻两事件间隔大于 $\tau_{\mathrm{d}}$ 的概率为 $\exp(-R_{\mathrm{true}}\tau_{\mathrm{d}})$ ，观测计数率为：

$$
R_{\mathrm{obs}} = R_{\mathrm{true}} \exp\!\left(-R_{\mathrm{true}}\tau_{\mathrm{d}}\right)
$$

     该模型在 $R_{\mathrm{true}} = 1/\tau_{\mathrm{d}}$ 处达到极大值 $R_{\mathrm{obs},\max} = (e\,\tau_{\mathrm{d}})^{-1}$ ；若真实光强继续升高，观测计数率反而**单调下降**。对于扫描光谱诊断而言，这会产生极其隐蔽的物理灾难：一条极强 $\mathrm{Ar\ I}$ 共振线的线芯处因光通量过高反而计数暴跌，在记录光谱上形成“双峰凹陷”形态，极易被缺乏硬件标定的研究者误判为第 7 章讨论的光学厚自吸收反转（Self-Reversal）！
2. **脉冲重叠 / 脉冲堆积（Pulse Pile-up）**：
   真实 PMT 阳极输出脉冲具有有限的上升/下降时间与随机幅值分布（单光电子峰谱，Single Electron Response）。在 HiPIMS 等强瞬态脉冲峰值阶段，若两个或多个光子在数纳秒内同时到达，其模拟电流脉冲发生叠加：一方面，双光子重叠被甄别器合并计为 1 个脉冲导致高计数漏计；另一方面，原本低于甄别阈值的微弱噪声脉冲或后脉冲（Afterpulsing）可能因叠加越过阈值而引发误计。死时间模型仅是脉冲堆积的一阶几何抽象，无法脱离实际甄别阈值与高压偏置标定单独成立。
3. **多通道计数器的忙时（Busy Time）、触发丢弃与寄存器溢出**：
   对于 SR430 这类多通道光子计数器，每次完成 $N_t$ 个时间箱的扫描记录后，硬件还需要一段不可忽略的记录重置与内存累加忙时 $T_{\mathrm{busy}}$ （典型在数十微秒至数毫秒，取决于箱数与读取模式）。当等离子体脉冲重复频率满足 $T_{\mathrm{trig}} < N_t \Delta t + T_{\mathrm{busy}}$ 时，落在忙时内的外部触发将被硬件丢弃，导致“发出触发总数”与“实际接受触发数”不一致。此外，若某强线单箱累加计数超过硬件寄存器位宽上限（如 SR430 单箱 $2^{15} - 1$ 或 $2^{24}$ 级限制，视累积模式而定），将发生静默截断或回绕。

正因不同型号 PMT、不同高压电源、不同甄别阈值及不同计数器固件组合下的 $\tau_{\mathrm{d}}$ 、脉冲堆积曲线与忙时阈值存在量级差异，**任何在纯软件中凭空写死一个“典型死时间 $\tau_{\mathrm{d}} = 10\,\mathrm{ns}$ ”的做法，本质上都是在编造未经实测的仪器常数**，违反科研软件的科学诚实底线（参见 `AGENTS.md` §3）。

因此，`src/arspectwin/instrument/acquisition.py::validate_scan_request` 设立了两道不可绕过的硬阻断闸门（抛出 `ScanAcquisitionBlockedError`）：

```python
def validate_scan_request(
    spec: ScanAcquisitionSpec,
    calibration: ScanCalibrationIdentity | None = None,
) -> str:
    """Allow synthetic replay only; real hardware requires separate authorization."""
    if spec.synthetic_test_only:
        return "synthetic_test_only"
    if calibration is None:
        raise ScanAcquisitionBlockedError(
            "scan_calibration_missing",
            "real scans require monochromator, PMT, counter and calibration identities",
        )
    raise ScanAcquisitionBlockedError(
        "scan_real_hardware_not_authorized",
        "this software-only release does not authorize real hardware acquisition",
    )
```

这段仅有十余行的代码体现了清晰的分层拒阻逻辑：

- **第一道闸门（`scan_calibration_missing`）**：由于 `ScanAcquisitionSpec.synthetic_test_only` 默认为 `False`（默认安全策略，Fail-Closed），任何未显式声明自己为“仅限合成测试”的扫描请求，若缺失完整的 `ScanCalibrationIdentity`（单色仪、PMT、计数器身份与标定文件 SHA-256），会立刻被阻断；
- **第二道闸门（`scan_real_hardware_not_authorized`）**：即便调用者补齐了格式合法的 `ScanCalibrationIdentity`，当前纯软件发行版仍然显式拒绝执行，明确宣告“本软件版本不含已授权的真实硬件驱动与实测死时间/线性度标定模型”，彻底杜绝把合成探针回放包装成真实实验采集结果的风险。

---

## 10.3 真实实验 OES 的六大标定基本功与 `EXP-AR-v1.0.0` 数据契约

无论是阵列光谱仪还是未来接入的已标定扫描光谱系统，当真实实验室光谱数据准备进入 ArSpecTwin 进行定量反演与模型验证时，都必须跨越一道严格、非破坏性的标准化入口——**`EXP-AR-v1.0.0` 实验接收协议**。该协议的核心校验引擎实现于 `src/arspectwin/experiment/intake.py`，并通过 `backend/experiment_interface.py` 向全栈工作台暴露只读审计接口。

### 10.3.1 六类 `ExperimentFileRole` 的物理意义与强制 SI 表结构

在实验等离子体光谱诊断中，仅仅导出一条“波长–计数”曲线是远远不够的。未经完整仪器表征的原始计数谱混合了暗电流直流偏置、坏像元/宇宙射线污染、色散非线性偏移、仪器狭缝展宽以及光学链路随波长的巨大透过率起伏。`src/arspectwin/experiment/intake.py::ExperimentFileRole` 将一次合规实验观测所需的全部数据文件划分为 **6 类精确角色**，并在 `_REQUIRED_COLUMNS` 与 `_CANONICAL_UNITS` 中写死了各自的强制列名、SI 单位与数值物理域约束：

| `ExperimentFileRole` 枚举值 | 中文角色名 | 必备列（精确表头） | 强制单位（`_CANONICAL_UNITS`） | 数值物理域与单调性校验 |
|---|---|---|---|---|
| `sample_spectrum` | 样本谱 | `counts` 及（`pixel_index` 或 `wavelength_m`） | `counts: count`；`pixel_index: dimensionless` / `wavelength_m: m` | 计数 $\ge 0$ ；索引为严格递增非负整数，或波长 $>0$ 且严格递增 |
| `dark_spectrum` | 暗谱 | `counts` 及（`pixel_index` 或 `wavelength_m`） | 同上 | 同上；且必须与样本谱同曝光、同增益、同探测器温度采集 |
| `detector_mask` | 探测器掩膜 | `pixel_index`, `saturated`, `bad_pixel`, `cosmic_ray` | 全部 `dimensionless` | `pixel_index` 严格递增非负整数；三类掩膜仅允许严格二值 $\{0, 1\}$ |
| `wavelength_calibration` | 波长标定 | `pixel_index`, `wavelength_m`, `wavelength_standard_uncertainty_m` | `dimensionless`, `m`, `m` | `pixel_index`、`wavelength_m` 严格递增； $\lambda > 0$ ； $u(\lambda) \ge 0$ |
| `ilsf_calibration` | ILSF 标定 | `wavelength_m`, `ilsf_fwhm_m`, `ilsf_lorentz_fraction` | `m`, `m`, `dimensionless` | $\lambda > 0$ 严格递增； $\mathrm{FWHM} > 0$ ； $\eta \in [0, 1]$ |
| `relative_response_calibration` | 相对响应标定 | `wavelength_m`, `relative_response`, `relative_standard_uncertainty` | `m`, `dimensionless`, `dimensionless` | $\lambda > 0$ 严格递增； $R_{\mathrm{rel}} \ge 0$ ； $u_{\mathrm{rel}} \ge 0$ |

下面逐项说明六大标定基本功背后的实验物理含义及其对后续反演精度的定量制约：

1. **样本谱（`sample_spectrum`）与暗谱（`dark_spectrum`）**：
   样本谱记录等离子体发光在曝光时间 $t_{\mathrm{exp}}$ （`exposure_s`）内产生的总计数；暗谱在完全遮蔽入射光、但**保持曝光时间、探测器温度、读出增益与平均次数完全一致**的条件下采集，用于捕获 ADC 直流偏置与热暗电流基底。二者分离存储而非由仪器软件自动扣除后覆写，确保原始测量值永久可追溯，并允许后续做“扣暗底 vs. 不扣暗底”的消融验证。
2. **探测器掩膜（`detector_mask`）**：
   显式区分三类物理成因迥异的失效像元：满阱或 ADC 削顶引起的饱和（`saturated`）、传感器制造缺陷或热漏电引起的热/坏像元（`bad_pixel`），以及高能背景粒子击中硅衬底造成的瞬态单像元/邻域尖峰（`cosmic_ray`）。协议明确要求“标记而非删除行或插值修补”，因为相邻像元插值会破坏噪声独立性并在拟合中伪造虚假信息量。
3. **波长标定（`wavelength_calibration`）**：
   实验室通常使用低压汞–氩（Hg–Ar）、氖（Ne）或氪（Kr）铅笔灯的已知窄发射线，通过 2–4 阶多项式回归将像元索引 $i$ 映射到物理波长 $\lambda_i$ ，并依据残差分布与参考线不确定度合成每个像元的标准不确定度 $u(\lambda_i)$ （`wavelength_standard_uncertainty_m`，单位 $\mathrm{m}$ ）。关联的 `CalibrationBundleRecord` 还必须明确标注 `wavelength_medium`（`air` 或 `vacuum`），以防在 $750\,\mathrm{nm}$ 附近因空气–真空折射率差造成约 $0.20\,\mathrm{nm}$ 的系统波长错位（详见第 2 章 Peck–Reeder 色散公式）。
4. **仪器线型函数标定（`ilsf_calibration`）**：
   通过观测多条分布于整个波段内的窄发射线（要求其自然线宽与多普勒线宽远小于光谱仪分辨本领），用伪 Voigt 函数拟合提取随波长变化的半高全宽 $\mathrm{FWHM}(\lambda)$ （`ilsf_fwhm_m`）与洛伦兹翼部权重 $\eta(\lambda)$ （`ilsf_lorentz_fraction`）。在宽波段 Czerny–Turner 光谱仪中，由于慧差（Coma）与像散（Astigmatism）随焦面位置变化，边缘像元的 $\mathrm{FWHM}$ 往往比中心像元宽 $20\%\text{–}50\%$ ，若按常数狭缝宽度处理会直接污染斯塔克展宽或线翼重叠分解。
5. **相对光谱响应标定（`relative_response_calibration`）**：
   光栅闪耀效率（Blaze Efficiency）、石英光纤衰减、收集透镜色差与硅探测器的量子效率均随波长剧烈变化——例如在 $400\text{–}900\,\mathrm{nm}$ 区间，普通硅 CCD + 300 线/mm 光栅的综合相对响应可起伏 5–10 倍以上。实验室必须使用经国家计量基准（如 NIST 或中国计量科学研究院 NIM）溯源的标准钨带灯（覆盖可见–近红外）与标准氘灯（覆盖紫外），在**与等离子体诊断完全一致的收集光路几何下**测量标准灯谱，除以证书给出的标准光谱辐亮度，得到无量纲相对响应曲线 $R_{\mathrm{rel}}(\lambda)$ 及其相对标准不确定度 $u_{\mathrm{rel}}(R)$ （`relative_standard_uncertainty`）。

> **为什么相对响应标定对电子温度诊断具有“一票否决”权？**
> 考虑最简化的光学薄双线玻尔兹曼测温模型（第 4、6 章），两条 $\mathrm{Ar\ I}$ 谱线 1、2 的观测积分计数比与上能级能量差 $\Delta E = E_2 - E_1$ 满足：
>
> $$
> \frac{C_2}{C_1} = \frac{R_{\mathrm{rel}}(\lambda_2)}{R_{\mathrm{rel}}(\lambda_1)} \cdot \frac{\lambda_1 A_2 g_2}{\lambda_2 A_1 g_1} \exp\!\left(-\frac{E_2 - E_1}{k_{\mathrm{B}} T_{\mathrm{e}}}\right)
> $$
>
> 设标定或未标定引入的相对响应比系统偏差因子为 $\delta_R \equiv \left[\hat{R} _ {\mathrm{rel}}(\lambda_2)/\hat{R} _ {\mathrm{rel}}(\lambda_1)\right] / \left[R_{\mathrm{rel}}(\lambda_2)/R_{\mathrm{rel}}(\lambda_1)\right]$ （单位无量纲，无偏差时 $\delta_R = 1$ ）。两边取对数后可得表观反演电子温度 $T_{\mathrm{e}}^{\mathrm{app}}$ 与真实温度 $T_{\mathrm{e}}^{\mathrm{true}}$ 的精确偏差关系：
>
> $$
> \frac{1}{k_{\mathrm{B}} T_{\mathrm{e}}^{\mathrm{app}}} - \frac{1}{k_{\mathrm{B}} T_{\mathrm{e}}^{\mathrm{true}}} = \frac{\ln \delta_R}{E_2 - E_1}
> $$
>
> **数值算例**：若真实 $k_{\mathrm{B}} T_{\mathrm{e}}^{\mathrm{true}} = 2.0\,\mathrm{eV}$ ，两条诊断谱线的上能级差 $E_2 - E_1 = 1.0\,\mathrm{eV}$ （低温氩 $4\mathrm{p}\text{–}5\mathrm{p}$ 诊断线的典型跨度），哪怕相对响应比仅存在 $20\%$ 的未标定倾斜（ $\delta_R = 1.20$ ，对应 $\ln \delta_R \approx 0.1823$ ），代入上式得 $(k_{\mathrm{B}} T_{\mathrm{e}}^{\mathrm{app}})^{-1} \approx 0.500 + 0.1823 = 0.6823\,\mathrm{eV}^{-1}$ ，即 $k_{\mathrm{B}} T_{\mathrm{e}}^{\mathrm{app}} \approx 1.47\,\mathrm{eV}$ ——相对误差高达 **$-26.7\%$**！在碰撞–辐射（CR）多线全谱反演中，相对响应误差不仅扭曲电子温度，还会通过布居耦合被伪装成亚稳态逃逸因子或压强的虚假变化。

### 10.3.2 路径安全、SHA-256 哈希核对与人机分离门禁

`src/arspectwin/experiment/intake.py` 通过 Pydantic 严格模型（继承自 `StrictModel`，启用 `extra="forbid"` 与 `frozen=True`）与确定性审计流程，围绕 `ExperimentIntakeManifest` 构建了五层纵深防线：

1. **路径可移植性与沙箱防逃逸**：
   `ExperimentFileRecord.relative_path_is_portable_and_confined` 强制所有文件路径使用 POSIX 正斜杠（拒绝 `\`），禁止绝对路径以及 `..`、`.` 路径段；在真正读取磁盘前，`_resolved_data_file` 通过 `data_root.joinpath(*parts).resolve()` 解析真实路径，并用 `candidate.is_relative_to(data_root)` 阻断符号链接逃逸（Symlink Escape）。同样，Web 后端 `backend/experiment_interface.py::_resolve_repo_relative` 强制 API 传入的 `manifest_path` 与 `data_root` 必须严格停留在仓库根目录内，并在响应中经 `display_path` 脱敏，绝不向前端暴露宿主机绝对路径。
2. **字节级 SHA-256 哈希锁死与规范内容摘要**：
   清单中每个文件必须预先登记 `sha256:<64位小写十六进制>`；`inspect_experiment_intake` 逐一重算文件字节哈希，哪怕仅修改了 CSV 的换行符（CRLF $\leftrightarrow$ LF）或改动了一位尾数，都会立刻标记 `status = "failed"`、`error_type = "FileHashMismatch"`。
   生成的审计报告 `ExperimentIntakeReport` 由 `write_experiment_intake_report` 写入磁盘时，先将剔除摘要字段后的 JSON 按规范格式（`sort_keys=True, separators=(",", ":"), allow_nan=False`）序列化并计算 `content_sha256` 嵌入报告；若目标路径已存在文件，函数**直接抛出 `FileExistsError` 拒绝覆写**，杜绝事后覆盖失败审计留痕。下游读取报告时，`load_experiment_intake_report` 会独立重算该规范哈希，任何手改报告 JSON 的行为都会在加载阶段立刻暴露。
3. **列唯一性、单位全覆盖与严格数值内容检查**：
   清单层 `validate_columns_and_units` 断言列名无重复、`units` 键集合与 `columns` 严格一一对应且非空、规范列使用精确 SI 单位；文件读取层 `_read_numeric_csv` 要求 CSV 首行表头与清单 `columns` **逐列顺序完全一致**，拒绝空文件、缺列行、空白单元格、非数值字符串以及 `NaN`/`Inf`，并逐列强制执行单调递增、非负、正值及 $\{0, 1\}$ 掩膜校验。
4. **引用完整性与测量元数据强约束**：
   `ExperimentIntakeManifest.validate_references_and_review_scope` 校验全清单内 `file_id`、`relative_path`、`calibration_id`、`measurement_id`、`(condition_id, replicate_id)` 二元组及 `spectrum_file_id` 全部唯一；每个 `CalibrationBundleRecord` 引用的三类标定文件必须严格匹配对应 `ExperimentFileRole`；每个 `MeasurementRecord` 必须携带带时区偏移的 ISO-8601 采集时间 `acquired_at`、数据集划分角色 `DatasetRole`（`development`、`validation` 或 `blind_test`）、正气压 `pressure_Pa > 0` 与正曝光时间 `exposure_s > 0`。
5. **人机分离门禁与 `HumanReviewStatus` 四态流转**：
   这是 ArSpecTwin 科学认识论的核心工程实现之一。清单内嵌的 `HumanReviewRecord` 包含审核状态 `HumanReviewStatus`（`pending` / `approved` / `rejected`）、具名审核人 `reviewer`、带时区审核时间 `reviewed_at` 以及四项独立人工核查开关 `HumanReviewChecks`：
   - `line_selection_reviewed`（诊断谱线选择已审查）；
   - `calibration_provenance_reviewed`（标定溯源与不确定度已审查）；
   - `experimental_conditions_reviewed`（实验工况与仪器设置适用性已审查）；
   - `data_rights_reviewed`（数据版权与许可状态已审查）。

   模型验证器强制执行三条不可协商的规则：（a）`pending` 状态下禁止提前填写 `reviewer` 或 `reviewed_at`；（b）`approved` 或 `rejected` 状态下必须具名审核人及带时区时间戳；（c）若声明 `approved`，四项 `HumanReviewChecks` 必须全为 `True`，且**清单中任意文件的 `license_status` 都不能为 `LicenseStatus.UNKNOWN`**。

   最终，`inspect_experiment_intake` 依据文件级检查结果与人工审核记录，输出四态之一的全局状态 `IntakeStatus`：
   - 存在任意文件校验失败 $\implies$ `machine_validation_failed`（同时在每条测量记录上精确列出 `blocking_file_ids`，不因单个文件失败而丢弃其余测量记录的诊断信息）；
   - 全部文件校验通过且人工状态为 `pending` $\implies$ **`ready_for_human_review`**；
   - 全部文件校验通过且人工状态为 `rejected` $\implies$ `human_review_rejected`；
   - 全部文件校验通过且人工状态为 `approved` $\implies$ `approved`。

   换言之，自动化机器校验哪怕 100% 通过，**最高也只能把数据集推进到 `ready_for_human_review`，永远不能越权替代人类科学家签发 `approved`**。

---

## 10.4 观测组装与预处理兼容层

通过接收审计（Intake）并不意味着数据已经可以直接送入非线性优化器。从离散 CSV 文件集合到内存对齐的数值数组之间，还存在“审计报告与清单篡改风险”“暗谱与样本谱像元错位”“标定曲线外推陷阱”“负净计数截断偏置”以及“未知噪声方差”五大工程隐患。ArSpecTwin 将这一过渡拆分为两道只读、非破坏性的软件管线：`src/arspectwin/experiment/observation.py` 与 `src/arspectwin/experiment/preprocess.py`。

### 10.4.1 只读观测组装与对齐验证（`experiment/observation.py`）

`assemble_experimental_observations` 接收已加载的清单 `LoadedExperimentIntakeManifest` 与审计报告 `LoadedExperimentIntakeReport`，按以下顺序组装每条测量记录：

1. **清单–报告强绑定核查（`_validate_report_binding`）**：
   验证审计报告中的 `manifest_file_sha256`、`intake_id`、`instrument_id`、`experiment_protocol_id`、`data_root` 以及全部文件的 ID、角色与预期哈希均与当前传入清单严丝合缝，彻底堵死“拿旧报告冒充新清单审核通过”的漏洞。
2. **双策略审核门禁（`ObservationReviewPolicy`）**：
   默认策略为 `ObservationReviewPolicy.APPROVED_ONLY`：只有当报告总状态为 `approved` 时才放行加载，否则每条测量记录保留显式阻断条目 `ExperimentalObservationRecord(status="blocked", reason_code="human_review_not_approved")`。若人工审核已明确拒收，无论采用何种策略均一律阻断为 `human_review_rejected`。仅当开发者或审稿人在排障预演时显式指定 `MACHINE_VALID` 策略，才允许加载尚未签署但通过机器检验的记录，但产物对象上的 `approved_for_scientific_use` 标志仍硬性保持 `False`。
3. **二次哈希复核、像元严格对齐与禁止标定外推**：
   在 `_load_measurement` 读取 6 个关联 CSV 文件前，`_read_numeric_csv` 会**再次计算并比对每个文件的 SHA-256**，防止文件在完成接收审计后至观测组装前的空窗期内被意外修改（触发 `source_file_changed`）。同时检查 `calibration.wavelength_medium` 非空且测量已绑定 `detector_mask_file_id`（否则分别报 `missing_wavelength_medium`、`missing_detector_mask`）。
   随后，函数执行两项关键数值对齐守卫：
   - **逐像元完全一致**：断言 `dark_spectrum`、`detector_mask` 与 `wavelength_calibration` 的 `pixel_index` 数组与 `sample_spectrum` 逐元素相等（`np.array_equal`），拒绝任何错位或子集裁剪导致的静默广播错误（`pixel_alignment_error`）；
   - **标定波长全覆盖**：断言 `ilsf_calibration` 与 `relative_response_calibration` 的波长网格首尾完全包络实测光谱的波长区间 $[\lambda_{\min}, \lambda_{\max}]$ （`grid[0] <= wavelength[0]` 且 `grid[-1] >= wavelength[-1]`），**严禁对仪器线型或相对响应进行区间外推**（`calibration_coverage_error`）。
4. **三源掩膜逻辑合并与只读内存保护**：
   将三类独立布尔掩膜合并为像元级可用掩膜：

$$
M_{\mathrm{usable}}[i] = \neg\left(M_{\mathrm{sat}}[i] \lor M_{\mathrm{bad}}[i] \lor M_{\mathrm{cr}}[i]\right)
$$

   若全部像元均不可用，则阻断为 `no_usable_pixels`。组装完成的 `ExperimentalObservation` 数据类将全部 NumPy 数组设置为 `flags.writeable = False`，并附带只读映射 `file_sha256_by_role`（`MappingProxyType`）与三层哈希指纹（`manifest_file_sha256`、`intake_report_file_sha256`、`intake_report_content_sha256`），保证下游任何算法都不可能原地篡改原始实测数组。

### 10.4.2 非破坏性预处理、负计数保留原则与方差插件边界（`experiment/preprocess.py`）

`preprocess_experimental_observations` 以版本化 YAML 配置文件（仓库默认契约位于 `configs/experiments/generic_oes_preprocessing_interface_v0.1.0.yaml`）驱动预处理，并把配置文件自身的 SHA-256 写入输出产物 `PreparedExperimentalObservation`：

1. **暗底扣除与负净计数保留策略**：
   在满足 `dark_match_requirement: same_exposure_and_detector_settings` 的前提下，当 `dark_subtraction_enabled: true` 时执行逐像元净计数计算：

$$
C_{\mathrm{corr}}[i] = C_{\mathrm{sample}}[i] - C_{\mathrm{dark}}[i]
$$

   一个极易被初学实验物理者犯错的细节是：**当某些无谱线基底像元出现 $C_{\mathrm{corr}}[i] < 0$ 时，是否应当将其截断为 0（`np.maximum(C_corr, 0)`）或直接掩膜剔除？**
   答案是**绝不截断归零**。假设某无信号背景像元上，样本谱与暗谱具有相同的真实期望背景 $\mu_{\mathrm{bg}}$ 与独立零均值对称读出噪声（标准差 $\sigma_{\mathrm{r}}$ ），则差值 $C_{\mathrm{corr}} = C_{\mathrm{sample}} - C_{\mathrm{dark}}$ 服从均值为 $0$ 、方差为 $2\sigma_{\mathrm{r}}^2$ 的对称分布，约有 $50\%$ 的像元自然落入负半轴。若将其强行截断为 $0$ ，则截断后的随机变量 $C_{\mathrm{clip}} = \max(C_{\mathrm{corr}}, 0)$ 具有严格为正的数学期望（半正态分布均值）：

$$
\mathbb{E}\!\left[C_{\mathrm{clip}}\right] = \frac{\sqrt{2}\,\sigma_{\mathrm{r}}}{\sqrt{2\pi}} = \frac{\sigma_{\mathrm{r}}}{\sqrt{\pi}} \approx 0.564\,\sigma_{\mathrm{r}} > 0
$$

   这种**截断偏置（Truncation Bias）**会在后续全局拟合中系统抬高估计出的连续谱基底，进而系统低估弱发射线强度并扭曲残差正态性诊断。因此，默认配置强制设定 `negative_corrected_counts_policy: retain`——保留真实负值，仅在 `negative_corrected_counts_mask` 中显式标记其位置；只有当用户刻意进行敏感性对比时才允许切换为 `"mask"` 模式（把负值像元从 `usable_mask` 中剔除），且数据结构固定携带 `ablation_override={"dark_subtraction_enabled": False}`，方便标准消融评估。
2. **不确定度合成与 `CountVarianceProvider` 插件边界**：
   在计数域加权最小二乘或最大后验反演（第 11 章）中，每个可用像元都需要物理可信的净计数方差 $\sigma_{C,\mathrm{corr}}^2[i]$ （单位 $\mathrm{count}^2$ ）。在两帧独立采集的误差传播框架下，若样本谱与暗谱无帧间相关性，其方差满足可加性：

$$
\sigma_{C,\mathrm{corr}}^2[i] = \sigma_{C,\mathrm{sample}}^2[i] + \sigma_{C,\mathrm{dark}}^2[i]
$$

   对于理想线性硅探测器，单帧方差常近似写作 $\sigma_C^2 \approx G^{-1}\mu + \sigma_{\mathrm{read}}^2$ （ $G$ 为系统增益，单位 $\mathrm{count / e^-}$ ），但真实实验系统往往还叠加了光子转移曲线（PTC）非线性、固定模式噪声（FPN）及多帧平均相关项。在尚未获取并审查具体探测器的真实噪声模型前，如果软件自作主张地填入一个拍脑袋的 $\sigma^2 = \max(C_{\mathrm{corr}}, 1)$ ，就会让下游的卡方值 $\chi^2/\nu$ 与 Cramér–Rao 不确定度区间彻底失去统计含义。

   为此，`src/arspectwin/experiment/preprocess.py` 设立了 `CountVarianceProvider` 协议接口，并配合 `uncertainty_mode` 形成严格的双态隔离：
   - 当配置为 `uncertainty_mode: unavailable`（仓库当前默认状态）时，严禁传入任何方差提供器（否则立刻阻断为 `unexpected_uncertainty_provider`，绝不静默丢弃），输出 `variance_counts2 = None`；
   - 当配置为 `uncertainty_mode: provided` 时，必须传入具名 `provider_id` 的 `CountVarianceProvider` 实例（缺失则报 `uncertainty_provider_missing`），且返回的方差数组必须经 `_provided_variance` 校验：形状严格匹配 `corrected_counts`、全元素有限且非负、且在**所有 `usable_mask` 为 `True` 的像元上严格大于 $0$**（防止加权反演中除以零，否则报 `invalid_count_variance`）；
   - 最终，只有同时满足以下三个条件，`PreparedExperimentalObservation.ready_for_weighted_inference` 属性才返回 `True`：
     1. `input_observation.approved_for_scientific_use` 为 `True`（完成人机分离批准）；
     2. `variance_counts2 is not None`（具备经验证的计数方差模型）；
     3. `np.any(usable_mask)` 为 `True`（至少存在可用像元）。

### 10.4.3 `pixel_channel_sample_labels`：阵列与扫描双采集模式的统一抽象

观察 `ExperimentalObservation` 与 `PreparedExperimentalObservation` 可以发现，它们的核心光谱数组沿用了简洁的一维 `pixel_index` 轴。那么，当未来需要把第 10.2 节的多通道时间分辨扫描数据（包含扫描波长通道、触发索引与时间箱切片）接入同一套观测与预处理管线时，是否必须把所有历史阵列代码重写为四维张量？

ArSpecTwin 在 `src/arspectwin/experiment/observation.py::pixel_channel_sample_labels` 与 `src/arspectwin/experiment/preprocess.py::preprocessed_channel_sample_labels` 中给出了优雅的**正交标签兼容层**方案：

- 函数接收一维 `pixel_index` 以及可选的 `channel_ids`、`sample_ids` 序列，在不修改底层 `pixel_index` 数值数组的前提下，返回逐点绑定的显式二元组 `tuple[tuple[str, str], ...]`，并校验长度完全匹配且所有标签均非空白字符串；
- 对传统阵列光谱仪，省略可选参数时自动生成标准化默认标签 `("pixel-{idx}", "sample")`；
- 对时间分辨扫描采集模式，每个展开后的观测点可以显式赋予通道标签（例如单色仪中心波长 `"mono-750.39nm"` 或计数器通道 `"sr430-ch1"`）与样本切片标签（例如 `"rep0-trig12-bin048"`）。

这种设计既保护了全部既有阵列观测测试与哈希契约的向后兼容性，又在数据模型语义层面打通了“空间色散阵列（像元 $\leftrightarrow$ 通道）”与“时间分箱扫描（波长步进 $\leftrightarrow$ 通道，时间箱/触发 $\leftrightarrow$ 样本）”的统一接口抽象。

---

## 10.5 工程哲学：为什么在没有真实数据时就要先建好 `EXP-AR-v1.0.0` 与 `calibration_request.py`

在科研软件开发教学与实验室工程实践中，学生最常提出一个极具代表性的质疑：“我们手头目前只有公开原子库模拟数据，真实等离子体实验台的实测光谱和标准灯标定文件还没采集回来，为什么不等数据考进电脑后再写读取脚本，而是提前花这么多代码构建 `calibration_request.py`、`EXP-AR-v1.0.0` 和只读隔离面板？”

回答这个问题，需要回溯实验物理领域反复上演的**“事后胶水脚本反模式（Post-hoc Glue-Script Anti-pattern）”**：

1. **采集前缺乏契约导致不可逆的信息丢失**：如果实验员进实验室前没有一份明确的机器列规范与元数据清单，极易出现只存了“扣完暗底的谱”却丢了原始暗谱、未记录空气/真空波长基准、标准钨灯证书版本号遗失、或未保存饱和像元掩膜的情况——一旦放电实验结束、光路拆改，这些关键标定证据便永久无法补救；
2. **数据到来后的临时拼凑破坏可追溯链**：为了赶论文截稿日期，研究者往往在 Jupyter Notebook 中临时写几行 `pandas` 脚本——手工删掉几个看起来“太离谱”的宇宙射线点、凭感觉把空气波长平移 $0.2\,\mathrm{nm}$ 对齐模拟线、把默认模拟模板的平直响应曲线拿来充当仪器响应。结果代码跑出了看似漂亮的拟合图，但模拟假设与实测证据早已彻底混淆，审稿人追问不确定度传播与原始文件指纹时根本无法复现；
3. **无意识的“看结果调阈值”**：如果在看到实测残差后再去决定哪些像元该剔除、哪条标定曲线该接受，极易引入确认偏误（Confirmation Bias）。

ArSpecTwin 通过**契约先行（Contract-First）**架构，在零实测数据阶段就用两套确定性组件彻底封死了上述隐患：

### 1. 空表标定采集任务包（`src/arspectwin/experiment/calibration_request.py`）

该模块加载 `configs/experiments/generic_oes_calibration_acquisition_request_v0.1.0.yaml`，并通过精确的 SHA-256 哈希绑定到通用模拟仪器配置 `configs/instruments/generic_silicon_oes_v1.yaml`（若两者哈希不匹配则直接报错），调用 `build_calibration_acquisition_request` 与 `write_calibration_acquisition_request_bundle` 在新目录中生成不可覆写的三文件交接包：

- `request.json`：内嵌规范 `content_sha256` 的机器契约，可在交接后由 `validate_calibration_acquisition_request_bundle` 做逐文件字节一致性审计；
- `ACQUISITION_INSTRUCTIONS.md`：给实验室操作员的 6 步操作指南，明确要求先保留原始导出文件再转换、严禁静默插补平滑、并在生成清单后运行 `arspec experiment validate-intake`；
- `WORKBOOK_FIELD_GUIDE.md`：明确声明五张标定表全部从空表开始（“空白单元格表示缺失数据，绝非零值”），逐条列出 **17 项必备采集元数据**（`_METADATA_CONTRACT`，涵盖 `calibration_session_id`、`instrument_asset_id`、`acquired_at`、`operator_id`、`source_sha256`、`rights_status`、`wavelength_medium`、`slit_width_m`、`grating_id`、`optical_geometry_description`、`exposure_s`、`gain_setting`、`averaging_count`、`detector_temperature_K` 等）与 **7 项待人工验收核查项**（`_HUMAN_CHECKS`）。

尤为值得细品的是 `CalibrationAcquisitionRequest` 在 Python 类型注解层面（`Literal`）锁死的四条科研诚实守卫：

- `status: Literal["blocked_missing_calibration_measurements"]`
- `instrument.geometry_is_calibration: Literal[False] = False`（白纸黑字宣告 `generic-silicon-oes-v1` 仅提供模拟波段与像元数规划参考，其平直响应与 $0.5\,\mathrm{nm}$ ILSF **绝不是实测标定**）
- `calibration_values_present: Literal[False] = False`
- 每张 `CalibrationTableSpecification` 的 `measurement_row_count: Literal[0] = 0` 且 `status: Literal["missing"] = "missing"`。

同时，操作指南明确声明“本任务包不提前冻结任何数值验收阈值”，要求人类审稿人在实测标定到来后结合具体物理诊断目标记录验收判据及其物理依据。

### 2. 全栈工作台的只读隔离面板（`backend/experiment_interface.py` 与 `frontend/src/components/ExperimentInterface.tsx`）

在离线全栈工作台中，真实实验接口以专门的只读页面独立隔离，通过 `backend/routers/experiment.py` 暴露两个极简端点：

- **`GET /api/experiment/status`**（响应模型 `ExperimentInterfaceStatusResponse`）：实时扫描本地 `data/calibration` 目录（自动忽略 `.gitkeep` 占位符）。当目录为空时，明确返回 `experimental_data_present = false` 与 `readiness_status = "awaiting_experimental_data"`；即便检测到本地放入了文件，状态也仅切换为 `"local_files_detected_pending_intake"`，**绝不会静默将其载入模拟或反演引擎**。同时页面完整展示两份默认配置文件的仓库相对路径与 SHA-256、6 类 CSV 角色的 SI 列契约（`ROLE_SCHEMA_REQUIREMENTS`）以及 4 条不可逾越的人工审查门禁（`HUMAN_REVIEW_GATES`）。
- **`POST /api/experiment/inspect-intake`**（响应模型 `ExperimentIntakeInspectResponse`）：用户可输入仓库相对路径下的 `manifest_path` 与 `data_root` 触发非破坏性只读接收审计。若清单或目录缺失返回 HTTP `409 Conflict`（遵循全局缺数据契约），若路径逃逸或 YAML/CSV 契约非法返回 HTTP `422 Unprocessable Entity`，审计通过则逐文件、逐测量展示哈希与校验明细。

把这些接口、校验器、交接指南和 UI 隔离面板建在真实数据到来之前，本质上是在软件工程与实验物理之间架起了一座**标准化的“无菌缓冲舱”**：模拟研究可以在公开数据库与通用模板上高速推进，而当实验室真正完成标准灯定标与氩等离子体实测采集的那一天，数据只需按 `WORKBOOK_FIELD_GUIDE.md` 落盘并签发清单，即可在不改一行核心代码的前提下平滑接入整套可追溯管线。

---

## 10.6 动手实验

本章配套实验脚本位于 [lab10_scan_acquisition_and_intake.py](./labs/lab10_scan_acquisition_and_intake.py)，无需任何私有实验数据或历史大报告即可在项目虚拟环境中独立运行。

### 运行命令

请在仓库根目录（`d:\Dev\Projects\ArSpecTwin`）下执行：

```powershell
# Windows (PowerShell)
.venv/Scripts/python.exe docs/textbook/labs/lab10_scan_acquisition_and_intake.py
```

```bash
# Linux / macOS
.venv/bin/python docs/textbook/labs/lab10_scan_acquisition_and_intake.py
```

### 实验内容与核心观察点

本实验串联本章三大代码模块，引导你亲手验证以下四个关键现象：

1. **时间分箱合成扫描回放与重复累积统计检验**：
   构造包含 5 个扫描中心波长、4 个时间箱（ $t_0 = 2\,\mu\mathrm{s}$ 、 $\Delta t = 1\,\mathrm{ms}$ ）、3 次触发与 2 轮重复的 `ScanAcquisitionSpec(synthetic_test_only=True)`，调用 `synthesize_scan_acquisition` 生成四维张量 `(2, 3, 4, 5)`；验证 `time_bins_s` 的 $+0.5\,\Delta t$ 中心偏移，对比 `mode="sum"` 与 `mode="mean"` 的累积结果及同随机种子下的比特级确定性复现。
2. **未标定与未授权硬件扫描的双重阻断实验**：
   将 `synthetic_test_only` 切换为 `False`，首先在不传入 `ScanCalibrationIdentity` 时调用 `validate_scan_request`，观察捕获到的 `ScanAcquisitionBlockedError` 及其原因码 `scan_calibration_missing`；随后补齐格式合法的 `ScanCalibrationIdentity` 再次调用，验证第二道闸门精准抛出 `scan_real_hardware_not_authorized`。
3. **微型 `EXP-AR-v1.0.0` 六角色演练包全链路通关**：
   在系统临时目录中按严格 SI 列头生成 6 类合成演练 CSV（样本谱、同曝光暗谱、含饱和/坏像元/宇宙射线的掩膜表、波长标定、ILSF 标定、相对响应标定）及 YAML 接收清单，计算真实 SHA-256 写入清单，依次驱动：
   - `inspect_experiment_intake`：确认在 `human_review.status = pending` 时全局状态锁定为 `ready_for_human_review`；
   - `assemble_experimental_observations`：对比 `APPROVED_ONLY`（阻断为 `human_review_not_approved`）与 `MACHINE_VALID`（成功加载但 `approved_for_scientific_use=False`）的行为差异，检验三源掩膜合并后的 `usable_mask` 与数组只读属性；
   - `preprocess_experimental_observations`：验证暗底扣除后负净计数的 `retain` 策略，确认 `uncertainty_mode="unavailable"` 时 `ready_for_weighted_inference=False`，并调用 `preprocessed_channel_sample_labels` 演示阵列与扫描双模式标签绑定。
4. **对抗性篡改破坏测试**：
   故意修改单个 CSV 文件的一个字节，或在清单中注入 `../escape.csv` 路径，观察 `FileHashMismatch` 与路径校验异常如何阻断受污染数据流入下游，验证只读防线确实生效。

---

## 10.7 习题与思考题

1. **【物理推导：瘫痪型死时间与伪自吸收凹陷】**
   假设某单色仪–PMT–计数器扫描系统遵循瘫痪型死时间模型 $R_{\mathrm{obs}} = R_{\mathrm{true}}\exp(-R_{\mathrm{true}}\tau_{\mathrm{d}})$ ，实测死时间 $\tau_{\mathrm{d}} = 25\,\mathrm{ns}$ 。
   - （a）求系统可观测到的最大计数率 $R_{\mathrm{obs},\max}$ 及对应的临界真实光子到达率 $R_{\mathrm{crit}}$ ；
   - （b）设某条光学薄 $\mathrm{Ar\ I}$ 高斯发射线的真实光子到达率剖面为 $R_{\mathrm{true}}(\lambda) = R_0 \exp[-(\lambda - \lambda_0)^2 / (2\sigma^2)]$ 。证明当线芯峰值满足 $R_0 > 1/\tau_{\mathrm{d}}$ 时，观测谱线 $R_{\mathrm{obs}}(\lambda)$ 在 $\lambda = \lambda_0$ 处变为**局部极小值**，并求出两侧对称伪双峰的位置偏移 $|\lambda_{\mathrm{peak}} - \lambda_0|$ （用 $\sigma, R_0, \tau_{\mathrm{d}}$ 表示）。说明实验上应如何通过中性密度滤光片区分死时间坍塌与真实光学厚自吸收。

2. **【定量诊断：相对响应定标误差的测温传递】**
   某课题组在缺乏标准钨灯相对响应标定的情况下，直接用 `generic_silicon_oes_v1.yaml` 的平直假设（ $R_{\mathrm{rel}} \equiv 1$ ）对 $\mathrm{Ar\ I}$ 的 $415.86\,\mathrm{nm}$ （上能级 $E_2 = 14.529\,\mathrm{eV}$ ）与 $763.51\,\mathrm{nm}$ （上能级 $E_1 = 13.172\,\mathrm{eV}$ ）谱线做双线玻尔兹曼测温。若真实光学系统在 $415.86\,\mathrm{nm}$ 处的相对响应仅为 $763.51\,\mathrm{nm}$ 处的 $0.55$ 倍（即忽略标定时相当于引入 $\delta_R = 1 / 0.55$ ），且真实电子温度 $k_{\mathrm{B}} T_{\mathrm{e}}^{\mathrm{true}} = 1.50\,\mathrm{eV}$ ：
   - （a）计算由此得到的表观电子温度 $k_{\mathrm{B}} T_{\mathrm{e}}^{\mathrm{app}}$ 及其相对误差；
   - （b）若要求相对响应不确定度贡献的温度相对误差不超过 $5\%$ ，在 $k_{\mathrm{B}} T_{\mathrm{e}} = 1.50\,\mathrm{eV}$ 下，两条谱线相对响应比的相对标准不确定度 $u_{\mathrm{rel}}(R_2/R_1)$ 需控制在多少以内？

3. **【统计分析：`sum` 与 `mean` 重复累积的方差陷阱】**
   在 `src/arspectwin/instrument/acquisition.py` 中，对同一稳定泊松过程独立重复采集 $N_r = 25$ 轮，每轮单箱期望计数 $\mu = 40$ 。
   - （a）分别写出 `mode="sum"` 与 `mode="mean"` 下累积计数的数学期望、方差与信噪比；
   - （b）若下游最小二乘反演代码直接拿 `mode="mean"` 的输出 $\bar{C}$ 按 $\sigma_i^2 = \bar{C} _ i$ 构造权重并计算约化卡方 $\chi_\nu^2 = \frac{1}{\nu}\sum (r_i^2 / \sigma_i^2)$ ，当物理模型完全正确时， $\mathbb{E}[\chi_\nu^2]$ 会趋近于什么数值？这会如何误导研究者对模型拟合优度的判断？

4. **【数值推导：暗底扣除后负计数截断归零的偏置】**
   设背景区域有 $N = 1000$ 个独立像元，每个像元上样本谱与同曝光暗谱的读出噪声独立服从 $\mathcal{N}(0, \sigma_{\mathrm{r}}^2)$ （忽略极小暗电流散粒噪声，取 $\sigma_{\mathrm{r}} = 3.0\,\mathrm{count}$ ）。
   - （a）求暗底扣除后单个像元 $C_{\mathrm{corr}} = C_{\mathrm{sample}} - C_{\mathrm{dark}}$ 的方差；
   - （b）证明若将负净计数强行截断归零 $C_{\mathrm{clip}} = \max(C_{\mathrm{corr}}, 0)$ ，背景均值将产生 $\sigma_{\mathrm{r}} / \sqrt{\pi}$ 的系统正偏置，并计算该算例下的偏置具体数值与 $N = 1000$ 个像元累加后的虚假总信号计数；
   - （c）结合 `src/arspectwin/experiment/preprocess.py` 讨论为什么 `negative_corrected_counts_policy="retain"` 是无偏统计推断的必要条件，同时指出在何种特殊可视化场景（如对数坐标绘图）下才需仅在显示层处理负值而不改动数值数组。

5. **【架构审计：`EXP-AR-v1.0.0` 防御链路的对抗性思考】**
   精读 `src/arspectwin/experiment/intake.py` 与 `src/arspectwin/experiment/observation.py`，分析以下三种异常或恶意操作会在管线的哪一个具体函数、以何种异常或 `reason_code` 被拦截：
   - （a）实验员通过机器校验并获得 `approved` 报告后，发现 `dark_spectrum.csv` 中有一个坏点计数过高，于是手动打开 CSV 把该数值改小并保存，再直接调用 `assemble_experimental_observations`；
   - （b）某份清单中将一份未查明版权来源（`license_status: unknown`）的第三方标定表列入文件列表，同时把 `human_review.status` 设为 `approved` 且四项核查全勾选 `true`；
   - （c）标定报告中的 `relative_response_calibration` 波长范围为 $350\text{–}950\,\mathrm{nm}$ ，而实测 `wavelength_calibration` 覆盖 $300\text{–}1000\,\mathrm{nm}$ 。

6. **【开放工程设计：为时间分辨扫描设计 `CountVarianceProvider` 与瞬态扩展】**
   当前 `synthesize_scan_acquisition` 将信号均匀分摊至 $N_t$ 个时间箱。如果未来实验台接入已标定的单色仪–PMT–SR430 硬件数据，请设计一份符合 ArSpecTwin 科学约束（不编造硬件常数、保持哈希追溯与非破坏性）的扩展方案：
   - （a）在 `ScanCalibrationIdentity` 之外，实测硬件标定包还应补充哪些强制表（例如死时间/线性度标定曲线、接受触发计数记录、PMT 暗计数率表）及其 SI 单位？
   - （b）如何利用 `pixel_channel_sample_labels` 与 `CountVarianceProvider` 协议，在 `mode="sum"` 与 `mode="mean"` 下分别为时间分箱计数提供物理自洽的 `variance_counts2`？

---

## 10.8 参考文献

1. Knoll, G. F. (2010). *Radiation Detection and Measurement* (4th ed.). John Wiley & Sons.（第 4 章系统推导非瘫痪型与瘫痪型死时间模型、脉冲堆积与计数统计规律）
2. Stanford Research Systems. *Model SR430 Multichannel Scaler / Averager Operating Manual and Programming Reference*. Sunnyvale, CA.（多通道时间分箱光子计数器的箱宽、触发同步、记录忙时与硬件计数架构标准参考）
3. Kunze, H.-J. (2009). *Introduction to Plasma Spectroscopy*. Springer Series on Atomic, Optical, and Plasma Physics, Vol. 56.（发射光谱仪色散、仪器线型函数、标准灯相对响应定标与脉冲等离子体时间分辨诊断经典教材）
4. Anders, A. (2017). Tutorial: Reactive high power impulse magnetron sputtering (R-HiPIMS). *Journal of Applied Physics*, 121(17), 171101.（HiPIMS 脉冲放电毫秒–微秒瞬态演化物理背景与时间分辨诊断需求综述）
5. Fantz, U. (2006). Basics of plasma spectroscopy. *Plasma Sources Science and Technology*, 15(4), S137–S147.（低温等离子体 OES 线强比测温、仪器响应标定与系统误差分析）
6. JCGM 100:2008 (GUM 1995 with minor corrections). *Evaluation of Measurement Data — Guide to the Expression of Uncertainty in Measurement*. Bureau International des Poids et Mesures (BIPM).（波长标准不确定度、相对响应标准不确定度与方差传播评定规范）
7. NIST Special Publication 250-89 / NIST Photometric and Radiometric Calibration Services.（标准钨带灯与氘灯光谱辐亮度计量溯源及相对光谱响应定标实验方法）

---

> [← 上一章：第 9 章 阵列光谱仪的光学与光电探测数字孪生](./ch09_spectrometer_digital_twin.md) · [返回总目录](./README.md) · [下一章：第 11 章 计数域参数反演与病态非线性优化 →](./ch11_count_domain_inversion.md)

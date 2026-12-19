# V0.8-H 虚拟仪器参数消费与适用域

基线为 PR #23 的合并提交 `7fb676c`。本页描述 V08-H01 已追踪的执行入口。每个追踪标量保留 `source`、`source_ref`、不确定度、假设及审核状态。数值执行采用表中单位。采用其他单位的输入需由调用方显式换算，例如毫秒转秒。数值范围在加载配置时检查，声明的适用域在执行时按参与计算的参数核对。

| 参数 | 单位与来源 | 算子与适用域 | 缺失与拒绝 |
|---|---|---|---|
| `band_min_nm`、`band_max_nm`、`wavelength_medium`、`n_channels` | nm、波长介质、整数。配置输入 | 理想光谱选段、阵列像素边界或扫描设置坐标。执行域采用偏移后的物理波长，全计数扫描包含半通带 | 波段须正值且递增，介质须与源谱一致。`n_channels` 在理想输出中只保存配置 |
| `wavelength_offset_nm` | nm。默认显式零，也可由用户指定 | 阵列边界、扫描设置坐标和相应仪器计算域 | 稳态未知时降为理想谱，瞬态拒绝。移位后非正或越界拒绝 |
| `ilsf_fwhm_nm` | nm。预设、几何估算、测量或用户值 | 阵列伪 Voigt 的宽度。扫描 `/1` 配置沿用此键表示矩形通带的全宽，形状和计数共享该宽度 | 缺失降为理想谱，非正拒绝 |
| `ilsf_fwhm_end_nm`、`ilsf_lorentz_fraction`、`ilsf_fwhm_domain_nm` | nm、无量纲、nm 对。预设、几何估算或用户值 | 伪 Voigt 在源网格逐点求值。`ilsf_fwhm_domain_nm` 给出起/末宽度适用的物理波长坐标（中间线性插值，外侧钳制），独立于当前观测窗口；缺省时沿用旧行为，在观测波段两端之间插值。矩形计数核无相应参数 | 末端宽度缺省复用起始宽度，分数须在 0 到 1；定义域须满足 0 < min < max 且依赖起始宽度；扫描/PMT 拒绝定义域。窗口、偏置或适配编辑先冻结原物理坐标，不改写来源与证据；旧配置不含该字段且 `config_sha256` 不变。阵列分数未知时降为理想谱，ICCD 拒绝 |
| `relative_response`、`quantum_efficiency` | 无量纲曲线。预设、实存来源或用户值 | 阵列整段源网格响应与 PMT 扫描通带光子权重。旧扫描配置可同时保存两条曲线，量子效率优先参与扫描，相对响应标为 `inactive` | 缺失降级。拒绝无来源、非递增、全零、长度不合、域外覆盖以及超出 0 到 1 的量子效率 |
| `collection_etendue_m2_sr`、`optical_transmission` | m² sr、无量纲。预设、用户配置或几何估算 | PMT 通带积分后的光子计数尺度，包含完整通带和采集窗 | 缺失降级。展度须为正，透过率须大于零且至多为 1 |
| `conversion_counts_m2_sr_per_joule` | counts m² sr/J。预设或用户配置 | 稳态阵列能量到计数，ICCD 增益前的初级光电子换算 | 缺失时阵列降级、ICCD 拒绝，非正拒绝 |
| `exposure_s` | s。预设或用户配置 | 阵列在本次曝光的 0 至曝光终点积分 | 缺失降级，非正拒绝 |
| `bin_width_s`、`bin_count`、`acquired_windows` | s、整数、整数。采集配置 | PMT 原生时间箱和重复窗。稳态每窗从零开始，瞬态包括位移和求积采用的抖动范围 | 任一缺失时稳态扫描降级、瞬态拒绝。非正拒绝 |
| `gate_width_s`、`gate_delay_s`、`trigger_jitter_sigma_s` | s。预设、用户或显式零 | ICCD 门宽，瞬态门控起点，PMT/MCS 抖动积分 | 未知时拒绝依赖该参数的瞬态计数。ICCD 目前拒绝非零抖动。H03 负责门积分与抖动验收 |
| `dark_rate_counts_s` | counts/s。显式零、预设、用户或来源档案 | 随曝光或有效时间箱积分。当前 ICCD 代码把暗计数放在增益前，H03 负责电子阶段验收 | 未知时稳态降级、瞬态拒绝。负值拒绝 |
| `read_noise_std_counts`、`intensifier_gain` | counts、counts/photoelectron。预设或用户配置 | 阵列读出噪声，ICCD 初级抽样后的增益 | 读噪缺失使阵列降级、ICCD 拒绝。ICCD 拒绝未知增益。读噪非负，增益为正 |
| `full_well_counts`、`adc_bits`、`nonlinearity_curvature` | counts、整数、无量纲。探测器配置 | 阵列与 ICCD 复用满阱判定、非线性响应和 ADC 量化。ICCD 在增益和读噪之后执行 | 满阱缺失使阵列降级、ICCD 拒绝。ADC 范围为 8 到 24 位，曲率参数范围为 −0.5 到 0.5 |
| `maximum_linear_rate_counts_s` | counts/s。预设、制造商规格或用户输入 | PMT 含暗计数的线性率门禁，瞬态检查连续峰值 | 缺失时扫描降级、瞬态拒绝，非正或计数率超域拒绝 |
| `grating_index`、`entrance_slit_um`、`exit_slit_um`、`exit_slit_dial_mark`、`optics_geometry` | 次序、µm、档案及几何字段。规格或配置来源 | 本层用于绑定配置身份。光栅推导另行产生带来源的宽度和展度，只有写入算子使用的字段才参与观测 | 合成 SR430 构造要求狭缝字段完整。出射狭缝只有刻度时继续保留未知 |
| `single_bin_register_ceiling` | counts。站点硬件规格 | 配置身份。实采导入使用其原有饱和门禁，虚拟 PMT 仍是线性 Poisson 预测 | 模拟路径不模拟寄存器饱和。H03 后续验收电子学范围 |
| `schema_version`、`config_id`、`label`、`mode`、`kind`、`requires_transient_source`、`notes` | 配置元数据 | 版本、身份与路径选择。合成算子拒绝标定模式，稳态与瞬态入口各自验证类型 | 无效版本、类型或组合在配置或执行边界拒绝 |

能力报告中的 `parameter_roles` 随输出路径给出 `operator`、`identity_only` 或 `inactive`。追踪标量参照实际物理波段与采集时间，阵列宽度和线型分数参照求值的源网格。`valid_time_s` 在稳态以一次曝光或一次采集窗的起点为零，在瞬态使用解的时间坐标。缺少可用时间坐标时，带时间域的会被拒绝。

## 稳态光谱响应核

扫描矩形通带以移位后设定值为中心，积分范围为中心两侧各半个通带宽度。展宽预览把通过的能量谱对波长积分，再除以通带宽度，以保持谱密度单位。预览最外缘超出源网格的部分按零显示。实际观测要求完整通带落入源谱和适用响应曲线范围。相对形状使用该通带积分后归一化，若选择量子效率，则在积分内换算真空光子辐亮度后乘量子效率。完整计数追加展度、透过率、暗率及累计窗时间。`ilsf_fwhm_end_nm` 和非零 Lorentz 分数在扫描配置中拒绝。

阵列伪 Voigt 以同一 FWHM 构造面积归一的 Gaussian 和 Lorentz 分量，使用 Lorentz 面积分数线性组合。Gaussian 标准差为 FWHM 除以 2.35482，Lorentz 半高半宽为 FWHM 除以 2。沿波长插值宽度，谱仪响应先施加到源谱，再做展宽。相对曲线在观测坐标取样，完整计数在像素边界内积分并加探测器链。预览单列光学展宽谱，以供对比响应前后的形状。精确 Voigt 使用卷积，其参数语义有别于该伪 Voigt 混合模型。

站点档案的汞灯线型宽度中值仅作为矩形通带的代理估计，保留档案来源并标记 `physics_estimated`。波段取探测器范围作为合成档案的假设域，暗计数另用档案登记的 200–900 nm 范围。源谱图上的完整展宽预览超域或超过计算预算时省略该曲线，观测坐标的完整通带仍独立校验并计算。

## ICCD 门积分

ICCD 门内布居复用 SR430 的拐点切分、高斯求积和自适应细分，并在 ODE 求解器给出的内部时间步边界切分，以解析恒定驱动时的快速布居弛豫。在同一门窗合成平均谱，随后按门宽累计计数。门内积分相对误差估计上限为 `1e-5`，面板预算 1024，超出预算报告失败。测试涵盖原七点规则完全漏过的 0.2 微秒三角脉冲和恒定驱动下的双态指数弛豫。

ICCD 初级期望值包含门内光电子及增益前等效暗事件。抽样顺序为初级 Poisson、固定增益、高斯读噪，再到满阱、传递曲线和 ADC。读出附原始线性期望、线性方差、期望达满阱标记及实际抽样饱和标记。输出的 ADC 量化值为映回满阱计数单位的结果。模型明确拒绝非零触发抖动，瞬态峰值及有效门宽综合验收仍在 H03。

## 工作台中的 N₂ 模型

在「虚拟光谱实验室」的「物种与物理模型」中，可选择 N₂ Hund case (b) 或三重态精细结构参考，再使用相同的虚拟仪器配置运行观测。Hund case (b) 的风险提示由后端按固定 Gaussian、变宽或混合线型、矩形通带和无仪器路径给出。工作台参数表显示来源和本次用途。

## 工作台中的 Ar I 碰撞辐射模型

具备 M2 原子快照、截面表和清单时，可选择 15 态 Maxwellian 碰撞辐射模型（CR）或表格化电子能量分布（EEDF）。EEDF 还需 Puech 源清单，并沿用逆向速率未审查标记。输入 JSON 使用 `energy_eV`、`probability_per_eV`、`omitted_probability` 和 `description`，能隙约定由界面单独选择。参数单位与现有 M2 服务一致，源谱采用真空波长及光学薄模型。后端复用现有正演并返回源文件哈希，阵列与 SR430 扫描可以复用同一源谱。显式复用遇到缓存失效时提示重新合成。

当前模型、近似及后续齐备条件见 [V0.8-H 验收计划](../tasks/plan.md#v08-h-虚拟仪器科学契约与统一工作台2026-12-14)。

## 独立布居混合谱与瞬态 Ar I

- **Ar I + N₂ SPS**。选择独立布居模型，输入两条合成 Ar I 示例线的上态体密度和 N₂ 的转动温度及上态柱密度。可切换 Hund case (b) 与三重态参考谱。界面显示两个物种分量和总出射谱，阵列与扫描复用同一合成结果。物种间能量转移、自洽布居和耦合辐射传输在科学限制中列出。
- **瞬态 Ar I**。先填写 `time_s`、`electron_temperature_eV`、`electron_density_m3`、`neutral_argon_density_m3`、`line_of_sight_m`，再选 Radau 或 BDF。节点间线性插值，初值为基态。15 态表格化模型的电子温度覆盖 1–5 eV。统一工作台接收 2–64 个节点、最长 2 ms 的波形。源谱快照使用电子密度达到峰值的最早节点，布居曲线附时间坐标。
- **瞬态虚拟仪器**。ICCD 使用有限门平均谱和增益后期望计数。PMT/MCS 输出逐波长的原生时间箱，并可按设定波长查看期望及抽样曲线。时间箱中心包含名义触发延迟。源谱最小、最大波长约束可选的观测区间，内部仪器算子从同一布居解重建通带及线翼。改变仪器复用布居解，修改驱动后须重新求解。
- **瞬态积分边界**。虚拟 PMT/MCS 在驱动拐点和 ODE 内部时间步切分门积分，以捕获恒定驱动中的快速弛豫。单箱最多 1024 个积分面板，并保留整体预算与连续峰值门禁。历史 SR430 的直接调用保留默认分段与原配置摘要。

## 科研产物与重放

在观测前选中「保存完整科研产物」。运行结果提供 `request.json`、`result.json`、`manifest.json` 和 `receipt.json`。它们保存在 `runs/virtual_lab/<run_id>/`。`result.json` 保存完整本征谱、出射谱、仪器线型作用谱和原生观测。PMT/MCS 使用实际波长×时间箱通带积分输出，ICCD 附门内平均谱、光电子期望及满阱和抽样饱和掩码。瞬态另有 `transient-spectra.npz`，包含完整波长网格、求解输出时间和快照时刻上的光学薄本征及出射谱。

把 `request.json` 原样提交到 `POST /api/scene-lab/virtual/observe`，可在空缓存中重放，核对 `observation_sha256`。存档分别记录物理状态、谱数值表示、运行代码和仪器配置的身份，以及用于抽样的种子。下载校验请求和清单摘要，结果文件还须匹配清单中的自身摘要。时间×波长导出以 1000 万个点为预算，超过预算时明确返回错误。

## 版本化虚拟仪器批量数据

同一物理组只合成一次，随后对仪器组执行观测。数据包保留每个观测的原生波长坐标，瞬态 PMT/MCS 另保留时间箱边界及二维计数。清单登记源文件、执行代码、组划分、仪器配置与种子。独立审计检查跨划分的物理组、物理量近重复、出射谱和观测内容重复，并拒收空开发集及组内不一致。

可用本地 M2 公共表生成稳态和瞬态参考数据。每种数据含 6 个物理组和 12 个观测。用同一源码内容、数据表和解释器环境重放，核对 `dataset_sha256`。

```powershell
.venv\Scripts\python.exe -m scripts.virtual_sweep_reference build steady runs/v08h-reference/steady
.venv\Scripts\python.exe -m scripts.virtual_sweep_reference replay runs/v08h-reference/steady
.venv\Scripts\python.exe -m scripts.virtual_sweep_reference build transient runs/v08h-reference/transient
.venv\Scripts\python.exe -m scripts.virtual_sweep_reference replay runs/v08h-reference/transient
```

## 真实正演驱动的合成诊断基准

`scripts.physics_diagnostic_reference` 使用 Ar I 15 态 M2 正演和虚拟阵列算子。六个隔离数据组共 107 个合成观测，分别用于训练、校准、域内、域外、超出训练的仪器响应和两区光学薄失配。训练仪器与留出仪器在响应倾斜和线型宽度上有区别。传统基线在 42 点正演计数曲线上做加权反演，比较仪器盲 Ridge、仪器条件化 Ridge，以及使用条件化估计作为先验的物理约束反演。

报告保留各样本的估计和拒诊标记、相对传统误差、经验区间覆盖、风险—覆盖率以及 15 组数据间的泄漏审计。候选必须通过相对传统误差和受理样本风险检查，全部拒诊不能通过。基准采用合成数据，三类候选本轮均未达到全部科学准入条件。三线教学基准仍保留。

各基准数据包在清单和观测行都登记实际用途。训练为 `development`，校准为 `validation`，四个留出组为 `blind_test`。同为盲测的各组也逐对检查重复物理状态和观测。版本 1 数据包仍可用校验入口读取。

```powershell
.venv\Scripts\python.exe -m scripts.physics_diagnostic_reference runs/v08h-diagnostic-reference
```

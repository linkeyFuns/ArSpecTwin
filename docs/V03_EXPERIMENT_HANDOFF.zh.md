# 仪器标定与光谱数据交接

2026-12-10。面向拟接入的阵列光谱仪与单色仪（Monochromator）—光电倍增管（PMT）—SR430 计数链。当前本机标定目录只有占位文件。真实数据通过现有 [EXP-AR](notes/experimental_data_intake.md) 入库与人工审查。

## 标定资料和验收

通用阵列配置在 `instrument/config.py`，实际校准上下文在 `instrument/experimental.py`。
`experiment/calibration_request.py` 根据 `CalibrationRequestInstrument` 读取带哈希的通用
仪器几何，生成校准请求、表头和人工验收检查。旧的 `LoadedGeneralSpectrometerModel`
直接满足该契约。

`experiment/preprocess.py` 负责匹配暗谱扣除、校正计数、像素可用性和显式提供的方差。
`instrument/experimental.py` 的 `PreparedCalibrationInput` 只读接收校准曲线、波长介质、
曝光、坏像素、测量与预处理身份、校准来源哈希以及已暗扣状态。仪器编译据此检查像素边界覆盖，
核对独立电子学来源和批准状态，并协调探测器暗电流。原 `PreparedExperimentalObservation`
直接满足该契约，原包级调用与命令行入口可继续使用。

`ScanAcquisitionSpec`、`TimeBinSpec`、`ScanCalibrationIdentity` 提供扫描和时间箱的合成或回放契约。扫描合成按给定期望值分配时间箱，对 SR430 设备的时间响应、死时间和触发抖动需独立测定。

### SR430 离线重放的输入约定

波长扫描快检每行记录设置轴 `wavelength_nm`、计数率 `cps` 及窗口内累计计数
`total_counts`。快检头部给出请求重复数与窗长；常规扫描导出另有逐点 `nrec`、
`elapsed_s` 和暗扣状态。重放先核对有效窗口数、积分窗口和扫描坐标的介质及映射，
再按设置轴比较累计计数。暗扣状态和原始累计须分别保存。没有逐箱数据时，报告只做
波长维度比较；触发与时间分辨验收另外保留。

首个核查样本的灯谱及候选暗谱均已有本地快照，811.531 nm 的同域校准与独立观测
待补充。实测核查结果和数据缺口见 [逐轮记录](../tasks/todo.md)。

常规九列波长扫描可从项目根目录只读检查，并在取得预测后逐点对账。将示例输入路径
替换为实际文件。输出路径须为新文件。

```powershell
$scan = 'D:\Data\sr430\scan.csv'
$prediction = 'D:\Data\sr430\prediction.json'
.\.venv\Scripts\arspec.exe experiment inspect-sr430-scan $scan --output reports/sr430-observation.json
.\.venv\Scripts\arspec.exe experiment compare-sr430-counts $scan $prediction --output reports/sr430-residual.json
```

预测 JSON 采用 [SR430Prediction](../src/arspectwin/experiment/sr430.py) 契约，
`schema_version` 为 `sr430-raw-count-prediction/1`。`observation_sha256`、
`grating` 和逐点 `setpoint_nm`、`live_time_s` 使用检查结果中的源文件哈希、
记录光栅和逐点值。预测方声明 `model_commit`、`wavelength_medium`，
以及 `raw_total_including_dark` 计数口径，并将每个点的 `expected_counts`
写入 `points`。`sources` 供应模型输入、采集配置、波长、线型、光谱响应、
计数链、暗谱和标定评审文件，每个角色提供相对于预测 JSON 目录的 `path`
与 `sha256`。

入口回查原始 CSV 和全部来源字节。在扫描设置坐标上精确匹配逐点活时间，不重采样。
饱和记录阻止比较，采集端的品质标记随报告保留。残差为预测累计计数减实测原始累计
计数，观测端的泊松标准差由原始计数平方根给出。报告还登记预测文件与比较代码的
哈希。标定适用域、评审结论、留出资格及模型不确定度需根据绑定的证据人工判断。

### V0.4 合成预测生成

命令从带哈希引用的合成请求生成现有 `sr430-raw-count-prediction/1`，可直接交给上面的逐点对账。
输出与请求放在同一目录，以便保留相对来源路径。

```powershell
.\.venv\Scripts\arspec.exe experiment predict-sr430-counts synthetic-scan.csv bundle/request.json --output bundle/prediction.json
.\.venv\Scripts\arspec.exe experiment compare-sr430-counts synthetic-scan.csv bundle/prediction.json
```

请求使用 `sr430-synthetic-replay-request/1`，填模型提交和八个相对路径及 SHA-256 引用。
`model_input` 可以由 `SR430SpectrumInput.from_forward_result` 导出，提供介质、米制谱轴及传播后的
每米能量谱辐亮度。`acquisition_configuration` 绑定观察 CSV、实际光栅、入出射狭缝、计数设置、
介质和时间箱。`wavelength` 声明设定值有效范围和波长偏移。`line_shape` 提供集光展度、
矩形通带及透过率。`spectral_response` 提供波长相关 PMT 量子效率。`count_chain` 提供线性域上限，
`dark` 提供暗计数率。合成评审文件绑定这些配置与标定内容，状态为 `synthetic_test_only`。
最小实例及正演到原始计数对账的可运行测试见 `tests/test_sr430_replay.py`。

预测把谱辐亮度转换为光子辐亮度，在通带内积分，依次计入 PMT 效率、展度和暗计数。
按时间箱宽、箱数及逐点实际窗数累计。线性域超限、通带越界、配置或来源不匹配，以及采集标记
提示质量需审查时，生成入口拒绝继续。合成模型采用稳态信号和理想泊松（Poisson）计数链，
在给定固定率下计数方差等于期望，即使观察到零计数仍可有非零预测条件方差。历史比较文件的
`sqrt_of_raw_counts` 字段仅作为旧观测量描述。真实暗计数漂移、时间相关性、死时间和标定/模型
不确定度需另行测定与建模。真实请求仍待完成 EXP-AR 审查及匹配标定。

| 项目 | 已有实现 | 所需实物记录 | 验收方式 |
|---|---|---|---|
| 设备型号与配置 | 仪器资产、采集会话和扫描设备 ID | 阵列或单色仪型号及序列、CCD/CMOS 或 PMT 型号、计数器版本和连接图 | 采集与标定 ID 可互查，软硬件和配置可复核 |
| 光栅、狭缝和波段 | 通用谱轴、光栅 ID 与狭缝元数据 | 刻线密度、级次、闪耀、入出射狭缝和测量波段 | 在被验收光学设置下关联全部标定文件 |
| 波长与介质 | 波长映射、多项式标定和标准不确定度 | 参考线表、样机观测、残差、空气或真空声明、温漂 | 用未参与拟合的参考线检验残差与覆盖 |
| 仪器线型（ILSF） | 波长相关宽度和混合线型契约 | 多波段窄线原始扫描、背景及采样条件 | 给出拟合域、宽度、偏斜和留出残差 |
| 光谱响应和集光效率 | 作为曲线输入的相对响应及光通量仪器参数 | 响应标准、几何、有效面积、立体角、标定证书及不确定度 | 多波段留出比对，绝对量仅在可追溯有效域内启用 |
| 暗计数和坏道 | 阵列暗谱、掩码和电子学快照 | 关闭光路的重复暗测及各曝光、增益、温度设置 | 对账均值、方差、曝光缩放和坏道来源 |
| 死时间和线性 | 阵列非线性、饱和模型 | 计数链脉冲对实验、阈值、已知入射率 | 分光强检验线性域、死时间模型残差及过量计数拒绝 |
| PMT 增益 | 探测器增益元数据、扫描路径 PMT 身份 | 高压、辨别阈值、增益曲线、计数效率及漂移 | 受控增益扫描与重复测量对账 |
| 曝光、触发 | 阵列曝光、扫描触发计数和周期 | 实际曝光、触发源、延迟、偏置、抖动及丢触发日志 | 时间基准或外部同步信号对照 |
| 时间箱和重复 | `TimeBinSpec`、`RepeatAccumulation` | 箱宽、零点、门宽、重复数、累计/均值模式和测试脉冲 | 箱边界和触发时间对齐，重演原始总计数 |
| 数据格式与不确定度 | 入库清单、计数 CSV、校准上下文、方差提供器 | 原始设备导出、字段说明、校验和、重复暗/亮观测及协方差依据 | 留存原始字节，转换后逐像素/时间箱复核，按独立样本报告不确定度 |

标定通过后分别登记 E4 设备和域。待独立样品、留出工况及盲测完成后，按具体结论登记 E5。

### V0.4 的 811 nm 标定执行方案

本机重新读取灯谱、两份暗测与波长表。61 点共 150,693 个计数。按每点 8 个 0.33554432 s
时间窗重算，峰位 811.132708 nm，相对参考值 811.531 nm 偏移 −0.398292 nm，峰宽
0.170210 nm。波长表指纹与灯扫匹配。历史激活暗谱止于 700 nm。后续 700–900 nm 暗测
有 201 点，与灯扫的 12 项头部配置相同，但其文件指纹与当时激活暗谱不同。上述统计与历史
核查一致。七项来源中，采集项目 `py32/sp_worker.py` 的当前哈希和历史记录不同，其他六项相同。
重放只证明本地输入和峰位计算的对应关系，偏移来源待区分。

| 顺序 | 采集内容与拟定起始数量 | 验收记录 |
|---|---|---|
| 1 | 负责人锁定目标光栅和级次、入出射狭缝、滤光及光路、PMT 高压与阈值、SR430 模式和时序。每次配置变更建立新指纹。 | 记录设备资产/软件版本、时间与温度、触发源、箱宽与箱数、请求/实采窗数、饱和与异常标记。 |
| 2 | 选取来源已核对、覆盖目标区间两侧且能分辨的参考线。至少 3 条参考线进入低阶拟合，另保留至少 2 条独立参考线。每条做 3 次独立正反向扫描，至少跨两个会话。 | 根据残差、方向差、会话漂移及独立留出区分波长映射、回差、错误线指认等候选因素。拟合前固定留出线与准许误差，由负责人批准。 |
| 3 | 同一设置下在目标线附近至少重复 3 次更细步进的窄线扫描，保留谱翼与基线。每个会话在前、中、后分别采遮光暗测，覆盖 811 nm 与实际箱窗设置。 | 记录线型宽度、偏斜、采样密度、暗计数统计和漂移。核对参考灯线展宽与仪器宽度的可分离性。 |
| 4 | 用有溯源的不确定度标准测光谱响应和集光。计数链至少取暗、低、中、高及接近上限五档，每档 3 次独立记录。用已知脉冲率和时序检查计数。 | 在预先批准的残差与不确定度条件内核对线性域、死时间、饱和、低计数统计和窗口累计。超域配置单独审查。 |
| 5 | 标定冻结后至少取得 3 份目标放电条件下的独立重复记录及配对暗测，优先保留不同会话。 | 冻结标定与模型，再打开独立实测结果做原始计数对账。记录逐点残差、观测与预测不确定度、拒绝或缺失原因。 |

上述数量是计划起点。正式扫描范围、精度预算、仪器安全限制和审核阈值由负责人在采集前确定。
每点保存实际设置坐标、原始累计、计数窗、时间戳和配置指纹。快检只有请求窗而无逐点有效窗时，
可作为来源审计记录。正式预测对账用带逐点 `nrec` 的标准扫描。

入库时在本地给每份原件和派生件登记相对路径与 SHA-256，记录来源、许可、采集版本和父产物。
逐件核对实际角色。扫描的波长、线型、响应、计数链和暗测分别登记；额外保留配置指纹和
波长有效域。将复核通过的规范化谱表、掩码和标定表登记进现有 EXP-AR `1.0.0` manifest。
`files` 记录列与单位，`calibration_bundles` 绑定同域的波长、线型和响应文件，
`measurements` 绑定条件、重复、时区、曝光、独立留出角色与原始/暗谱身份。
把原始扫描和各派生文件的登记关系保留在本地来源记录，扫描附表保留逐点窗数与配置身份。
若未形成规范化表或不具备现有 manifest 的字段，保留外部原件和准备记录，先提交适配审查。
以 `human_review.status: pending` 生成首份清单，运行下列本地检查：

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath '<原始或派生文件>'
.\.venv\Scripts\arspec.exe experiment inspect-sr430-scan '<标准扫描.csv>'
.\.venv\Scripts\arspec.exe experiment validate-intake '<manifest.yaml>' '<本地数据根>' --report-path '<新入库报告.json>'
```

实验数据仍处准备状态。E4 需要同配置下通过独立留出检查的实际仪器标定。E5 需要在冻结模型后
取得独立放电观测，并按批准的评价条件报告。

## 与 spectra-platform 交换

已只读核对同级工作树 `spectra-platform` 的 `2385b5b`。现有 `spectra_core/model.py::DataObject` 使用 `spectra-object/1`，包括 `Axis`、`Measure`、`Provenance`、`Quality`、`relations`、`extensions`。 `spectra_core/schema.py::from_dict` 按该版本校验。交换在 ArSpecTwin 实验适配层进行，优先接受可独立重放的文件。双方运行时与仓库各自独立。

| 语义 | 已核对上游表达 | ArSpecTwin 接入条件 |
|---|---|---|
| 谱轴、轴单位、介质 | `Axis.quantity/unit/values` | 显式附 `air/vacuum` 和轴测量语义；入口确认单位并转 SI |
| 强度、原始计数和曝光 | `Measure.quantity/unit/values`、配方与元数据 | 单独传递原始通道、校正量及曝光秒。 `ExperimentalObservation` 保留净化前观测 |
| 仪器、标定身份和时间 | 元数据/扩展、来源和关系可承载 | 对照 `ExperimentIntakeManifest` 绑定设备、校准 SHA-256、时间戳，扫描数据另附触发及箱边 |
| 掩码、缺失和误差 | `Quality`、`Measure.missing_semantics`、`sigma/sigma_origin` | 逐元素绑定饱和、坏点、有用样点及各自理由；只有带来源、明确单位的 σ 可转换为方差。全矩阵另附版本和轴顺序 |
| 原始与处理产物关系 | `content_sha256`、`Provenance.source_sha256`、`recipe`、`relations` | 验证精确字节及父子身份，保存原始不可变、配置、配方、操作者和步骤；绑定至 `PreparedExperimentalObservation` |

接口提案使用现有对象及约定好的版本化扩展补充必需语义。验收需两端共享有许可的可公开夹具，
逐点对账坐标、计数、掩码和不确定度，拒绝缺介质、错轴、来源漂移及把校正计数当原始数据。
V0.4 已用 [合成夹具](../tests/fixtures/spectra_object_v04/object.json) 编写单向适配。
输出保留 `spectra-object/1` 的来源、处理历史和父子关系。版本化扩展
`arspectwin_oes_exchange` 指定采集、校准、原始与处理量的映射、掩码和不确定度。
上游 `b6968d6` 接受结构并原样保留扩展，报告一次 `EXTENSION_UNKNOWN` 提示。
ArSpecTwin 校验包内相对路径及 SHA-256、轴、原始整数计数、掩码和处理量。一份协方差矩阵
或带来源的逐点标准差可以表达处理量不确定度。源文件和对象字节保持原样。

```powershell
$fixture = 'tests/fixtures/spectra_object_v04'
$digest = (Get-FileHash -Algorithm SHA256 -LiteralPath "$fixture/object.json").Hash.ToLowerInvariant()
.\.venv\Scripts\arspec.exe experiment import-spectra-object "$fixture/object.json" $fixture --sha256 $digest
.\.venv\Scripts\python.exe -B -m scripts.check_spectra_exchange ../spectra-platform
```

导入结果记录独立的 `not_evaluated` 科学审批状态。真实数据生产配置、正式上游扩展登记以及
EXP-AR 审批待双方采用同一交接协议后推进。

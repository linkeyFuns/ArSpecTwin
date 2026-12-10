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
外部适配器和双仓端到端联调尚待夹具及字段协定，当前仅有上述已核对的交换边界。

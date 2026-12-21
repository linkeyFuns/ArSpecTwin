# V0.13-B 实验数据与研究准备适配

基线 `main @ dd68c31`，任务分支 `codex/v012bcd-v013ab-cr-platform`。在不替代现有实验数据系统、不改写 `EXP-AR-v1.0.0` 冻结边界的前提下，复用现有多项式波长标定与相对响应原语，提供规范化文件接口的研究准备适配层；全部验证使用原创合成文件，不包含受限真实数据。

## 交付内容

- `src/arspectwin/simulate/research_preparation.py`：
  - `ResearchPreparationManifest`（schema `arspectwin-research-preparation/1`）：声明来源名称/版本/日期/许可/哈希、`basis`（`synthetic_interface_fixture` 或 `approved_experimental`）、原始光谱/波长标定/相对响应/可选 ILSF 的相对路径与 SHA-256、曝光时间、积分窗口、时间箱边界、观测与各标定文件显式波长介质、扩展规范物理单位（含波长/响应/ILSF 不确定度与时间单位）；路径限制在数据根目录内，原始文件只读校验；标定介质与观测介质不一致时拒绝，不做隐式介质换算。
  - `load_research_preparation_package`：复用 `instrument.calibration.PolynomialWavelengthCalibration`/`map_wavelength`/`wavelength_standard_uncertainty` 与 `instrument.detector.apply_response`；生成不可变 `PreparedResearchSpectrum`，分别保留观测波长网格及其范围/像素范围、相对响应标定波长网格/介质/适用波长范围、ILSF 标定波长网格/介质/适用波长范围、原始计数与响应修正计数分离、波长/响应不确定度（若未提供协方差则显式缺失警告，不编造）、时间箱/积分窗口、逐文件哈希与处理历史；标定波长范围未覆盖观测网格时返回明确阻塞原因，禁止外推。
  - 缺失标定（波长或相对响应）返回 `blocked_missing_calibration`，缺失实验批准记录返回 `blocked_missing_authorization`，均不生成对齐数据或伪造结果；合成夹具报告为 E3，实验接口路径为 E0 且 `experimental_validation=false`、`scientific_validation="not_validated"`，不冒充 E4–E6。
  - `compare_theory_with_prepared_spectrum`：在严格相同波长介质与网格上比较理论谱与响应修正观测，报告最大绝对残差、RMS、平均残差；网格不匹配明确阻塞且不进行隐式重采样。
- 新增 `tests/test_v013b_research_preparation.py` 4 项：合成准备包读取、原始文件字节不变、单位/时间箱/积分窗口/独立标定网格与介质/适用范围保留与处理历史；缺失标定/授权阻塞不伪造；标定覆盖不足阻塞与介质不一致拒绝；理论-观测残差对齐与网格/介质/哈希篡改拒绝。

## 验收与边界

- 定向：V0.13-B 4 passed；现有实验接口/导入/观测/预处理相关回归 26 passed；Ruff、mypy 501 文件、19 项架构守卫 failed: 0、教材检查通过；`contract_v2.py` blob 保持 `7a450905fba892d1a7f920458a69256384c46160`。
- 原始数据始终只读；未下载/导入受限真实数据；未修改 `EXP-AR-v1.0.0` 冻结边界与层 D/`m2_eedf` 状态；所有测试夹具为原创合成文件。

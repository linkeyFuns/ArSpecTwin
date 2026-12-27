# CR v1.3 M10 理论光谱科研收敛

起点 `main@fb9785e`，M10 物理资产源自 `456dc3f`。收敛分支 `codex/crv13-m10-research-readiness`。最终提交、CI、独立复审与交付判定以关联 PR 和本地验收记录的固定 SHA 为准。

## 集成与架构

PR #67–#72 已按 `92057f4 → 017ea1e → 6220b28 → 307d2b9 → c9d9c5a → fb9785e` 合入主线。每个 PR 的常规 Python 3.12 / 3.13 与前端 CI 已通过。`fb9785e` 与 `456dc3f` 的树一致；M5 前的 `91e454c` 到 `fb9785e` 累计 135 个文件，新增 123、修改 12，无删除。主要为历次数据闭合脚本、FAC 输入、证据、模型登记和测试。各原分支无须重放或重定向；后续只审查本收敛分支的差异。原工作区的未跟踪 `data/catalog/` 是本机文件，保留于原位。[M10 原始合并](https://github.com/linkeyFuns/ArSpecTwin/pull/72)

运行路径为模型注册与资产校验（`cr_model_registry`）→ 稳态方程与验收（`atomic_dataset_solver`）→ 布居、电荷分数及发射（`cr_metrics`、`cr_observables`）→ 既有 Voigt 核的高斯分支与仪器线型、像素积分（`spectra.lines`、`instrument.general`）→ `cr_research` 协调输出。CLI 和科研工作台共用这一调用链。M5–M10 历史脚本仅留作科学验收与溯源。默认仍为 `crv12_306state`，M9 只提供历史相邻模型对照，M10 须显式选择。数据完整性失败立即拒绝运行。

## 数据产品与科研边界

| 项目 | 身份与限制 |
|---|---|
| M10 | `crv13_m10_explicit_560`，560 状态中有 510 个 Ar I、45 个 Ar II 和 5 个 Ar III 边界态。86,260 条辐射跃迁、260,071 个动力学过程。数据 SHA-256 为 `f3ce3e036531896ae3d34df8ce6161ec69c2f68d30af91f48e9c60dea8301fac`。 |
| 资产 | 模型 JSON 466,241,028 字节。122 项历史证据包合计 515,310,280 字节。按原相对路径恢复，全部复制后复核，20 个同名 `ce.log` 各有独立路径。历史源码与配置从冻结 Git 对象取回，模型、FAC 输出和溯源 CSV 取自已核验本机数据。 |
| 许可 | 本地模型、FAC 输出与溯源 CSV 依各源许可保管；包括标记 `restricted` / `unknown` 的来源，使用范围见资产清单。分析结果不得自动转为可公开再分发数据。 |
| 使用边界 | 稳态固定电子密度和准中性；光学薄；显式给定高斯本征宽度；仪器为非标定、平坦响应虚拟模型，输出期望计数。局部瞬态仅为固定电子密度下的 560 态弛豫及其积分核验。实验 E4–E6、完整 HiPIMS 放电和生产准入仍需独立证据。 |

资产来源、版本、许可和哈希见 [模型运行资产清单](../configs/models/cr_data_manifest_v1.0.0.json)、[M10 冻结资产清单](CRV13_M10_ASSET_MANIFEST.json) 和 [数据许可](provenance/DATA_LICENSES.md)。

## 十二工况适用域矩阵

`12/12` 是 M10 相对 M9 的物理更新判据。`4/12` 是同源截断 A（C10→E15）和 B（E15→E20）均满足既有 2 pp/10% 判据并通过求解验收的工况。其余八个可计算并带受限警告。数值验收分别看残差、有限性、非负性、总粒子守恒及准中性；网格之外仅作探索。M9 的历史 `converged` 记录相邻模型更新，运行登记返回 `HISTORICAL_MODEL_UPDATE_ONLY`。

下表来自冻结 M10 验收矩阵。净高态通量列是同源 A/B 的绝对差，单位 m⁻³ s⁻¹。相对变化在参考净通量接近零时会放大，仍按既有判据报告，同时查看绝对差值。所有截断差异均为经验观测，兼容字段 `truncation_error_bounds` 并不代表已证明的误差上界。通过的点也不外推到连续域。[冻结验收矩阵](CRV13_M10_ACCEPTANCE_SUMMARY.json)

| 模式 | Te（eV） | ne（m⁻³） | 同源验收 | 未过指标 | 净高态通量绝对差 A / B |
|---|---:|---:|---|---|---:|
| 固定 | 1.0 | 1e16 | 受限 | 净高态率 | 1.938e12 / 9.099e11 |
| 固定 | 1.0 | 1e17 | 受限 | 净高态率 | 9.544e13 / 5.472e13 |
| 固定 | 1.0 | 1e18 | 通过 | — | 2.546e15 / 3.476e15 |
| 固定 | 1.5 | 1e16 | 受限 | 电荷分数、净高态率 | 2.138e14 / 9.749e13 |
| 固定 | 1.5 | 1e17 | 受限 | 电荷分数、主线、净高态率、可见谱带 | 5.962e15 / 2.989e15 |
| 固定 | 1.5 | 1e18 | 受限 | 电荷分数、主线 | 1.303e16 / 1.510e16 |
| 固定 | 2.0 | 1e16 | 受限 | 净高态率 | 4.111e14 / 2.000e14 |
| 固定 | 2.0 | 1e17 | 受限 | 主线、净高态率 | 8.764e15 / 4.194e15 |
| 固定 | 2.0 | 1e18 | 通过 | — | 1.172e16 / 1.122e16 |
| 准中性 | 1.0 | 自解 | 通过 | — | 1.340e10 / 5.349e09 |
| 准中性 | 1.5 | 自解 | 受限 | 电荷分数、主线 | 2.213e16 / 2.270e16 |
| 准中性 | 2.0 | 自解 | 通过 | — | 1.219e16 / 1.188e16 |

## 剩余数据缺口及处置

| 缺口与状态 | 来源核对、候选方法和最终限制 |
|---|---|
| 9 个 Ar II 专门电离数据尚无可靠数据 | T03 与 8 个 AKD87 4d/5s 态见 [逐态清单](CRV13_M10_AR2_3D_GAP_SUMMARY.json)。T03 试算结构能量及阈值偏差已拒收；改进需核对联合 FAC 结构的能级身份与分支和总量。现有通道在 1.5 eV、1e17 m⁻³ 的份额约 0.0051%，只描述该点、该近似；未知真实差异不由此限界。 |
| 14 个 FAC 分支数据不存在于现有输出 | M9 9 块和 M10 5 块标识见 [审计](CRV13_M10_TAIL_VARIANTS_SUMMARY.json)。密文件缺块未区分未计算与输出阈值，冻结占位不得解释为物理零。可用重新导出的全分支积分与独立总电离交叉核对；若物理允许但未解析，不赋无依据的分支率。 |
| 低态碰撞覆盖并非所有通道经过测量或逐态计算 | M2 11 组低态到高态的定向闭合是已计算覆盖，M5 能级身份及 M6–M7 选择的高态网络仍有阈值与模型差异。用现有 FAC/既有低态来源同域比较，优先看主线和可见谱带。全组合和低于输出阈值的来源不当作物理零。[M2–M3 记录](CRV13_M2_M3_REPORT.zh.md) · [M7 记录](CRV13_M7_REPORT.zh.md) |
| 高 n、高 l 末尾未逐态计算 | 复核壳层拟合与统计权重 sink 变体。两变体遍历 12 工况，最大电荷变化分别约 0.145 / 0.178 pp；它们是敏感度估计。若目标谱带涉及这些末态，再以受控结构和正确阈值定向计算。[尾部变体验收](CRV13_M10_TAIL_VARIANTS_SUMMARY.json) |
| DR 末态分辨缺失、来源访问仍受许可限制 | Arnold 母态总率约束不能识别终态分支。M8/M9 现有 B/C/D 分配情景只提供敏感度，M9 D 的关键工况最大电荷变化约 0.169 pp。候选是经过许可的末态分辨 ADF09，或经母态和总率核对的直接理论计算。[M8](CRV13_M8_REPORT.zh.md) · [M9](CRV13_M9_REPORT.zh.md) · [OPEN-ADAS ADF09](https://open.adas.ac.uk/adf09) |

数据状态分别登记为物理禁戒零、计算低于有记录的阈值、已有输出中不存在、尚未计算、来源不可访问。没有选择定则或有记录的阈值时，缺块只能登记为未知。当前冻结速率字节未更换。Ar III 五态作为边界求解；分支与回流限制随结果披露，避免用 Ar I/Ar II 标签掩盖 Ar III 分量。

## 复现与使用

在任意路径的源码安装中使用 Python 3.12 或 3.13 与 `pip install -e ".[dev,web]"`。从项目根运行以下命令；`$assetRoot` 取项目树以外的空新目录。历史恢复及算例的输出目录也须为新目录。

```powershell
$assetRoot = Join-Path ([IO.Path]::GetTempPath()) ('arspec-m10-' + [Guid]::NewGuid())
python -m scripts.verify_crv13_m10_readiness --output reports/m10_example_replay --independent-asset-root $assetRoot
python -m scripts.run_crv13_m10_acceptance --preserve-frozen-summary
```

相同模型在 CLI 可按下列输入逐个运行，得到与批量复现实例相同的输入配置。新结果含 560 态布居、价态分数、86,260 条跃迁的原频标记录、本征谱密度、仪器像素和期望计数。谱密度单位为 W m⁻² sr⁻¹ nm⁻¹，线积分为 W m⁻² sr⁻¹。虚拟仪器的线宽、曝光、响应和饱和状态与本征结果分开记录。

```powershell
arspec cr-research --model-id crv13_m10_explicit_560 --asset-root $assetRoot --te 2 --ne 1e18 --out reports/m10_primary.json
arspec cr-research --model-id crv13_m10_explicit_560 --asset-root $assetRoot --te 1.5 --ne 1e17 --out reports/m10_restricted.json
arspec cr-research --model-id crv13_m10_explicit_560 --asset-root $assetRoot --te 2 --ne 1e18 --instrument-fwhm-nm 1 --out reports/m10_resolution.json
arspec cr-research --model-id crv13_m10_explicit_560 --asset-root $assetRoot --mode quasineutral --te 2 --out reports/m10_qn.json
```

本机独立资产根实测默认光程 0.05 m、真空 300–900 nm。同一等离子体条件的不同仪器设定共享 `condition_identity`，由 `observation_identity` 区分请求和导出文件。

| 输出 | 解读 | 可见积分（W m⁻² sr⁻¹） |
|---|---|---:|
| `primary.json` | 2 eV、1e18 m⁻³，有限域内。Ar III 分数约 0.04491。 | 0.1139899 |
| `restricted.json` | 1.5 eV、1e17 m⁻³，四个判据失败，仍返回研究光谱及警告。 | 0.001253534 |
| `resolution.json` | 同主域工况，虚拟线宽从 0.2 升至 1 nm，源谱一致，像素计数形状变化。 | 0.1139899 |
| `quasineutral.json` | 2 eV 导出电子密度约 1.03250e18 m⁻³。 | 0.1185889 |

工作台启动前可设 `$env:ARSPECTWIN_CR_ASSET_ROOT = $assetRoot`。进入「虚拟实验 → 合成耦合 CR → 登记模型的氩理论光谱」，选择 M10 并下载 JSON。API `POST /api/scene-lab/virtual/coupled-cr/research` 使用同一个模型和计算服务。服务端配置资产根，客户端只能传模型 ID 和计算参数。缺失、错误哈希或版本不匹配返回阻塞。发布候选验收须保留程序输出和完整科学回放，不能用常规 CI 的合成测试替代。

后续工作限于已列的科学缺口、独立验证与可移植证据。大规模模型求解可使用同进程已验证模型来避免批量解析；独立 API 请求逐次校验和加载，单个工作进程限制同时运行的科研计算。真实数据资产按原许可保留在本机或授权目录，普通 CI 只使用仓库测试数据。

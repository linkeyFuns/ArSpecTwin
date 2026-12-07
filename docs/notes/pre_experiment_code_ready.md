# 实验前代码准备版：光谱预览与真实数据接口

状态（2026-09-16）：软件链可生成并查看 **M1/通用光谱仪假设域**的 Ar I OES 预览，
可校验来源绑定的图像和 SI 数组；真实 OES 的只读接收、标定正演、M1/M2 试算和失败持久化
接口已预留。这里的“准备好”只指软件接口与合成测试，不代表 M2 物理模型、光谱仪标定或
实验反演得到验证。

## 现在可看的结果

- 本地网格检查版 PNG：
  `reports/pre_experiment_ar_i_m1_preview_grid_checked_v0.1.1_verified/spectrum-preview.png`
- 本征光谱/像素计数 SI 数组：同目录的 `spectrum-preview.npz`
- 原子、谱线、仪器、假设和输出哈希：同目录的 `spectrum-preview.manifest.json`

图上为 650–950 nm 的 12 条 provisional Ar I 谱线。上图是选定 M1 本征线谱，下图是
一般光谱仪假设下的确定性像素计数。输入采用明确标记为 `simulation_assumptions_unreviewed`
的激发温度 1.5 eV 等参考假设；激发温度 **不是电子温度**。没有实验观测、标定参数、
电子碰撞截面或捏造的 M2 速率。此本地 NIST-derived 快照的再分发权利状态为 `unknown`，
因此快照及由其生成的图/数组均不进入 Git 发行包。
新预览的源网格从 45,001 点细化到 90,001 点；确定性信号像素计数的相邻级相对 L1
差异为 `0.0004174003`，小于配置阈值 `0.001`。旧版
`reports/pre_experiment_ar_i_m1_preview_v0.1.0` 保留为未启用网格检查的对照。

从仓库根目录运行静态完整性检查：

```powershell
.\.venv\Scripts\python.exe -m arspectwin.cli simulate validate-preview reports/pre_experiment_ar_i_m1_preview_v0.1.0
```

改动 `configs/simulate/ar_i_m1_pre_experiment_preview_v0.1.0.yaml` 的假设或更换有真实
来源的原子/仪器配置后，指定**新的**输出目录重建；命令拒绝覆盖旧结果：

```powershell
.\.venv\Scripts\python.exe -m arspectwin.cli simulate preview-m1 `
  configs/simulate/ar_i_m1_pre_experiment_preview_v0.1.0.yaml `
  data/processed/ar_i_4p4s_650_950_nist_asd_5.12_20260911.yaml `
  configs/models/ar_i_m0_line_selection_v0.1.0.yaml `
  configs/instruments/generic_silicon_oes_v1.yaml `
  reports/my_local_preview_v2
```

若一般光谱仪配置含明显 Lorentz ILSF 分量，可在新的 M1 预览配置中显式加入
`max_ilsf_truncated_mass_fraction`，控制数值线翼支撑截断；解析界限、消融和适用范围见
`docs/simulation_ilsf_tail_accuracy.md`。更改配置后须使用新输出目录，避免混淆旧预览。

需要检查源线型采样对**像素计数**的影响时，使用
`configs/simulate/ar_i_m1_pre_experiment_preview_grid_checked_v0.1.1.yaml` 或按
`docs/m1_source_grid_convergence.md` 设置收敛阈值与细化上限。程序会重算细网格线谱，
只有满足逐级计数差异判据才写出新预览。

本地原子快照没有随仓库发布；在别的机器上运行前，必须先合法取得并登记来源、版本、
访问日期、内容哈希及权利状态，不能用任意数值填空。若仅要检查软件格式，可使用测试中的
明确 `test-only` 合成 fixture，绝不可把这种输出当作物理预测。

检查这组候选线的**独立上能级能量杠杆**与通用仪器下的近邻线几何间距：

```powershell
.\.venv\Scripts\python.exe -m arspectwin.cli model audit-m1-lines `
  data/processed/ar_i_4p4s_650_950_nist_asd_5.12_20260911.yaml `
  configs/models/ar_i_m0_line_selection_v0.1.0.yaml `
  configs/instruments/generic_silicon_oes_v1.yaml `
  1.5
```

末尾的 1.5 eV 仅是明确的 M1 激发温度参考假设。分支线不自动增加温度斜率的独立样本；
“相隔几倍 ILSF FWHM/像素宽度”也不能替代真实光谱仪标定、线型拟合或混叠测试。

在**相同上能级集合**下比较当前 12 线组与名义峰信噪比/间距筛出的另一个 12 线组：

```powershell
.\.venv\Scripts\python.exe -m arspectwin.cli model screen-m1-lines `
  configs/identifiability/ar_i_m1_line_set_candidate_screen_v0.1.0.yaml `
  data/processed/ar_i_4p4s_650_950_nist_asd_5.12_20260911.yaml `
  configs/models/ar_i_m0_line_selection_v0.1.0.yaml `
  configs/instruments/generic_silicon_oes_v1.yaml
```

该命令调用受限的平坦响应/常数 Gaussian ILSF 后端和已有计数空间 Fisher 算法；全部输入
假设、来源/权利和文件哈希会输出。替代线组仅为软件设计对照，不能替换人工审定的实验线单。

## 实验数据到来后的接入顺序

1. 依据 `docs/experimental_data_intake.md` 提供原始样品/暗场、五类标定数据和逐文件
   来源/权利/哈希；`arspec experiment validate-intake` 只读检查，并保留失败项。
2. 完成人工 intake、原子谱线及物理输入评审；预处理器提供匹配暗扣及独立
   `CountVarianceProvider`，标定链提供经审核的探测器电子学和完整协方差提供器。
   若标定方先给出**一组参考预测**的完整 count² 协方差，可按
   `docs/experimental_calibration_covariance_snapshot.md` 校验并接入静态快照；此接口
   不会将单次矩阵外推到其他反演参数。
3. 由 `build_experimental_likelihood_context`、`build_experimental_m1_forward_context`
   或 `build_experimental_m2_forward_context` 构造冻结身份的正演上下文。
4. `run_experimental_forward_trials` / `ExperimentalForwardTrialRecorder` 逐次保留成功和
   阻塞试算，`write_experimental_forward_trial_artifact` 写入不覆盖的 JSON/哈希清单。
   `arspec experiment validate-forward-trials` 只检查文件完整性。
   若需从一组已准备的文件直接检查 M1 前向链路，可按
   `docs/experimental_m1_rehearsal.md` 配置清单并运行
   `arspec experiment run-m1-rehearsal <运行清单.yaml> <文件包根目录>`。该命令只读且
   不保存结果；合成文件端到端测试已执行，真实实验演练尚未执行。
5. `ExperimentalWeightedObjectiveAdapter` 默认阻止无科学授权的实验标量；仅在
   `software_debug_only=True` 且计数方差、完整标定协方差都真的齐备时返回软件调试用
   加权目标值，仍标为 `not_authorized`。真实参数估计需另有已冻结的科学阶段门。

真实数据、真实标定、真实速率、端到端实验演练和 G2 评价目前均未执行，不能从本预览
推导准确度或实验工作点。

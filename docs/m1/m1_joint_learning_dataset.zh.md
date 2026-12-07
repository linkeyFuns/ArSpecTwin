# 联合模拟观测的直接学习接口

日期：2026-10-01。模块：`arspectwin.datasets.m1_joint_learning`。

## 用途与实现

把已保存的六参数联合 CPU 观测直接导出为学习数据。无需先运行逐条数值反演，
也不把生成真值伪装成数值反演结果。旧的“观测 + 已执行反演对照”路径继续保留。
两条路径共用标签转换、物理组隔离、像素质量、资格判断和 NumPy 视图实现，
避免以后分别维护两套不同的掩码或单位规则。

```mermaid
flowchart LR
    A[联合工况清单及固定分区] --> D[观测组装核心]
    B[原始计数、sigma、曝光及质量] --> D
    C[上游固定候选像素及来源哈希] --> D
    D --> E[原始数据全保留]
    E --> F[训练、验证、测试资格视图]
    F -.下一步.-> G[简单学习基线]
    B -.独立对照.-> H[数值反演]
```

本步没有计算新物理光谱、抽样新噪声、拟合归一化、执行参数优化或训练学习模型。
候选像素只来自原有演示中预先确定的选择；读取其选择掩码，不读取拟合参数作为标签。
图中的学习模型与数值对照是后续任务，不是本次已完成结果。

## 实际导出规模

来源为联合模拟 `v0.1.1` 图件修订包，它与 `v0.1.0` 原版使用相同数值数组。
本次保存全部 132 行、804 个候选像素和六列 SI 真值。每行保留曝光、权重、像素质量、
来源状态、物理组及原索引。所有行均有 804 个可用候选像素。

| 分区 | 独立物理组 | 原始保存行 | 默认含噪模型视图 |
| --- | ---: | ---: | ---: |
| 训练 | 25 | 100 | 75 |
| 验证 | 4 | 16 | 12 |
| 测试 | 4 | 16 | 12 |
| 合计 | 33 | 132 | 99 |

33 条理想参考仍保存在原数组中，默认不进入模型视图；通过 `include_noise_off` 可以
显式启用，但与原视图的比较必须说明这一变化。当前没有失败或不足像素的行；
实现仍保留这些状态，相关测试包含故意失败的代数夹具。
全体数据与训练视图的六目标均无恒定列。
这说明覆盖合同的一个缺口已消除，不代表六目标均可唯一恢复或已达到某种精度。
目前仅 33 个独立物理组，不把 99 次噪声重复称为 99 个独立物理工况。

## 数据合同与版本

| 数组 | 本次形状 | 内容 |
| --- | --- | --- |
| spectra_counts / sigma_counts | (132,804) | 不归一化的观测及计数权重 |
| feature_mask / saturated_mask | (132,804) | 每条观测的有效位置及饱和标志 |
| targets_SI | (132,6) | 生成真值，温度 K；其余为 m⁻²、m、W m⁻² sr⁻¹ m⁻¹、1、1 |
| source_truth_physical | (132,6) | 原生成 API 参数，温度字段明确为 eV |
| exposure_s / eligible_for_model | (132,) | 已知曝光与模型资格 |
| feature_pixel_indices / feature_wavelength_m | (804,) | 原像素索引及波长坐标 |
| baseline_estimates_SI | (132,0,6) | 未运行反演对照的空轴，不是零值估计 |

真值取自实际生成的 `case_records.truth_physical`，不是设计理想坐标重算的近似，
也不是拟合结果。温度按照记录的物理常数转换到 K；它仍是激发温度，不是电子温度。
每条样本的有效特征是固定选择、源端可用掩码、有限计数以及有限正 sigma 的交集。
模型视图将无效计数位置填零，同时返回掩码和原计数；填零不表示那里测得零光强。

学习格式新增 `1.1.0`：`source_mode=joint_observations_without_recovery`，
`baseline_arm_order=[]`，每行 `baseline_status={}`。
已有 `1.0.0` 数据、两臂反演估计和原有 CLI 仍能读取，未覆盖或改写旧数据。
通用 `load_m1_learning_dataset` 和校验命令识别两种版本。
消费者不能无条件访问 `baseline_estimates_SI[:,0,:]`，应先检查对照臂清单。

文件入口标记 `source_binding=files_with_hashes`，绑定导出配置、联合源清单/数组、
候选像素清单/数组和继承来源。内存 API 则标记 `in_memory_unbound`，
只能核对内部合同，不能宣称已经证明磁盘来源身份。后者主要便于软件测试。

## 操作与程序接口

在仓库根目录运行，新输出目录必须不存在：

```powershell
.venv\Scripts\arspec simulate build-m1-joint-learning-dataset reports\pre_experiment_ar_i_m1_joint_learning_dataset_v0.1.0 configs\datasets\ar_i_m1_joint_learning_dataset_v0.1.0.yaml
.venv\Scripts\arspec simulate validate-m1-learning-dataset reports\pre_experiment_ar_i_m1_joint_learning_dataset_v0.1.0
```

配置只指定来源目录、理想参考开关和最少可用像素数，不另填训练/测试名单。
分区从源清单继承，导出时重新检查物理组不交叉；不允许基于结果成败重新分区。
默认最少 32 个可用特征。失败/不合格行仍保留，资格过滤只影响返回的视图。

```python
from arspectwin.datasets.m1_learning import load_m1_learning_dataset

dataset = load_m1_learning_dataset(
    "reports/pre_experiment_ar_i_m1_joint_learning_dataset_v0.1.0"
)
train = dataset.view("train")
validation = dataset.view("validation")
test = dataset.view("test")

# train.spectra_counts: (75, 804), train.targets_SI: (75, 6)
# 同时使用 train.feature_mask 与 train.exposure_s。
# train.raw_spectra_counts 保留掩码前的原始数值。
```

读取时先校验保存结果，再返回独立复制的视图数组。
校验会检查来源及输出哈希、轴和掩码、真值单位、物理组、资格和固定分区。
文件绑定路径还会从原观测与候选像素重新组装导出数组，
因此仅修改数据并重算输出哈希，仍不能通过来源一致性检查。
这些步骤不调用光谱正演、噪声抽样、优化器或学习训练。

## 本次检查记录

39 项定向测试通过，覆盖新直接接口、旧学习接口、联合设计、工况生成与数值恢复。
两个数据模块的 Mypy、定向 Ruff、实际文件导出与视图读取均通过。
旧 30 行学习数据包通过兼容校验；没有执行全库测试。
实际输出 manifest SHA-256：
`d4855f0cff6f2e6ed7f745cccd567ddcbbc7e3edb900157d33a73f1a69ddeaf2`。

- [中文数据入口](C:/Users/15418/OneDrive/文档/ChatGPT/等离子体模拟平台搭建/reports/pre_experiment_ar_i_m1_joint_learning_dataset_v0.1.0/index.zh.html)
- [联合模拟说明](C:/Users/15418/OneDrive/文档/ChatGPT/等离子体模拟平台搭建/docs/m1_joint_design.zh.md)

数据包含本机外部来源身份，仍作为忽略的本地产物保存，不自动进入发行包。
原子输入的人审、权利与物理适用性边界没有因导出成功而改变。

## 下一步

训练首个简单且可复现的学习基线。输入显式包含计数、掩码和曝光；
缩放仅由训练分区拟合，验证区选择方案，冻结后评估测试区。
报告各目标的误差、难例与成本，并保留数值反演独立对照的接口。
本批用于小规模方法开发，学习精度必须来自实际执行的评价，不能从接口成功推断。

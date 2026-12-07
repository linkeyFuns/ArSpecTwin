# M1 像素采样密度：固定源辐亮度对照

## 问题与控制变量

上一轮把假设的高斯仪器线型收窄至 FWHM 0.10 nm，但仍固定使用 200–1100 nm 的 2048 像素。此处固定线型、波段、曝光 0.10 s、谱线与三组物理场景，比较 2048、4096、8192 像素，即约 0.439、0.220、0.110 nm/像素。每档重新计算 CPU 正演、快速后端、源端背景及配对噪声反演。4096 和 8192 档的源网格采用 180001→360001 点，三场景均达到预设的相对 L1 收敛容差 10⁻³；快速后端均为 3/3 通过既定 CPU 一致性容差。积分后的谱线总信号在三个像素网格上相同，差异低于浮点舍入量级。

直接沿用原背景构造会引入混杂：它将每档背景的**中心像素计数**归一到本档谱线峰值的 1%。像素变窄后，为满足这一规则所需的源谱辐亮度从约 3.0×10⁴ 增至 4.5×10⁴、8.4×10⁴ W·m⁻²·sr⁻¹·m⁻¹。因此，不能把这种原始扫描的全部差异归因于像素采样。

本轮新增 `--amplitude-reference` 开关，以已验证的 2048 像素源端产物为三档共同的**绝对源谱辐亮度**，再经各自的响应、ILSF 和像素积分生成背景计数。该数值来自本地模拟假设，不是实验测量；源产物、原子快照、跃迁选择、场景真值及文件哈希均被核对。三档沿用参考场景索引和同一随机种子序列，并在每档两种反演臂中复用同一次探测器采样。新权重按实际期望计数重算。原有不指定参考目录的行为保持不变，构成可回退的相对归一化消融路径。

## 固定辐亮度结果

每档为 3 场景×12 次模拟抽样；“内点”表示优化器解未贴参数边界，“准确内点”还要求本征线宽绝对相对误差≤10%。失败、触边和饱和均保留在产物中。

| 像素数 | 已建模内点 /36 | 已建模准确内点 /36 | 忽略背景内点 /36 | 忽略背景准确内点 /36 | 已建模内点的线宽误差中位数 |
|---:|---:|---:|---:|---:|---:|
| 2048 | 34 | 25 | 0 | 0 | 5.88% |
| 4096 | 34 | 33 | 0 | 0 | 3.20% |
| 8192 | 36 | 36 | 15 | 0 | 2.10% |

上表仅对应种子 `40812`。三档在拟合像素内均无预期或采样饱和，所有优化器调用得到解。按预先使用的双重试运行筛选（已建模内点≥90%，同时准确内点≥90%），2048 像素仅通过第一项，4096 和 8192 像素通过两项。8192 档忽略背景时虽有 15 个内点，线宽准确内点仍为零，故“未触边”不能替代准确性评价。后续独立种子 `72417` 下，4096 为 `32/36` 内点、`29/36` 准确内点，**未通过**；8192 为 `35/36`、`35/36`，仍通过。详见[双种子复核](m1_electronics_seed_sweep.zh.md)。

这是**特定模型下的数值试运行结果**，不是仪器采购建议或实验误差保证。每像素读噪、满阱和转换系数被保持不变；真实仪器增加像素数可能伴随这些性质、光学通量及采样几何改变。12 次/场景也不足以估计覆盖率。源端背景采用假设的平滑形状，线型、响应及原子输入均非实测校准。激发温度不等于电子温度。

## 复现与后续

输入产物分别位于忽略提交的 `reports/pre_experiment_ar_i_m1_resolution_0p10_source_v0.1.0/` 和 `reports/pre_experiment_ar_i_m1_pixel_sampling_{4096,8192}px_source_v0.1.0/`；固定辐亮度反演输出为 `reports/pre_experiment_ar_i_m1_pixel_sampling_{2048,4096,8192}px_fixed_source_noise_v0.1.0/`。以下命令以 4096 档为例：

```powershell
.venv\Scripts\arspec simulate recover-m1-source-background-noise `
  reports\pre_experiment_ar_i_m1_pixel_sampling_4096px_source_v0.1.0 `
  configs\infer\ar_i_m1_source_background_noise_v0.1.0.yaml `
  reports\my_4096px_fixed_source_noise `
  --amplitude-reference reports\pre_experiment_ar_i_m1_resolution_0p10_source_v0.1.0
.venv\Scripts\arspec simulate validate-m1-source-background-noise `
  reports\my_4096px_fixed_source_noise
```

## 机器可验证的三档汇总

已增加 `compare-m1-pixel-sampling` 与 `validate-m1-pixel-sampling`。汇总器重新验证每档上游噪声、源端和 CPU/快速后端产物，要求共同的参考源哈希、原子快照、跃迁选择、反演设置、随机种子、场景真值、背景配置与物理源波段；仪器响应、ILSF、曝光、转换系数、读噪、满阱等必须一致，仅允许均匀像素网格的数量变化。它将每个 CPU 谱的暗计数扣除后求和，以最粗网格为基准检查总谱线计数相对差≤`10⁻⁶`，并按双重 90% 条件重新计算筛选状态。验证器会从原始产物重建这些结果，而非只信任汇总文件自身的哈希。

本地三档的最大谱线总计数相对差依次为 `0、3.30×10⁻¹⁶、4.95×10⁻¹⁶`；**种子 40812** 的汇总记录首个通过档为 4096 像素，不能视作稳定配置结论。第二种子下首个通过档为 8192 像素。这些差值证明本次重采样在数值上保留了总信号，不证明真实仪器换用更多像素后仍保持光通量与电子学参数。首个汇总产物位于 `reports/pre_experiment_ar_i_m1_pixel_sampling_comparison_v0.1.0/`，可复现命令为：

```powershell
.venv\Scripts\arspec simulate compare-m1-pixel-sampling `
  reports\my_pixel_summary `
  reports\pre_experiment_ar_i_m1_pixel_sampling_2048px_fixed_source_noise_v0.1.0 `
  reports\pre_experiment_ar_i_m1_pixel_sampling_4096px_fixed_source_noise_v0.1.0 `
  reports\pre_experiment_ar_i_m1_pixel_sampling_8192px_fixed_source_noise_v0.1.0
.venv\Scripts\arspec simulate validate-m1-pixel-sampling reports\my_pixel_summary
```

后续已完成 4096 像素的[电子学单因素测试](m1_electronics_sensitivity.zh.md)和[双种子复核](m1_electronics_seed_sweep.zh.md)；其中基线判定随种子翻转，不宜把本页单次通过外推为设计阈值。原子快照的再分发权利仍待审核，因此本地数值产物不纳入发布包。

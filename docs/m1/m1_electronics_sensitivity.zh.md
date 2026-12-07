# M1 4096 像素电子学单因素敏感性

以下原始对照表仅使用种子 `40812`。后续独立种子表明 4096 像素基线自身未通过双重筛选，因此不能把本页的单种子“通过”解读为稳定配置；见[双种子复核](m1_electronics_seed_sweep.zh.md)。

上一轮在固定源谱辐亮度、假设的 0.10 nm 高斯 ILSF、200–1100 nm 波段和 0.10 s 曝光下，4096 像素档刚好通过双重 90% 试运行筛选。本步骤检验该结论对每像素电子学假设的依赖。基线为读噪标准差 `3 counts`、满阱 `65535 counts`、有效计数转换系数 `1.0×10⁸ counts·m²·sr·J⁻¹`。新增三档**人为设定的单因素压力测试**：分别把读噪改为 `30 counts`、满阱改为 `10000 counts`、转换系数减半为 `5.0×10⁷ counts·m²·sr·J⁻¹`。这些值不是仪器标定或可采购规格；转换系数还折合了收集几何，不能单独解释成探测器量子效率。

每档重新执行完整 CPU 谱线正演、快速后端 CPU 一致性审计、探测器背景消融、源端背景传输和三场景×12 次的配对噪声反演。源背景的绝对辐亮度仍由同一 2048 像素参考产物提供，谱线、场景真值、种子、像素网格与拟合设置保持一致。三档快速后端均在 3/3 场景达到既定容差。汇总器还检查只有指定电子学参数发生变化：读噪或满阱变化时，扣除暗计数的 CPU 谱线总计数必须不变；转换系数减半时，总计数必须按 0.5 倍缩放，容差 `10⁻⁶`。这是数值传输检查，不是物理标定。

| 4096 像素档 | 建模背景内点 /36 | 内点且线宽误差≤10% /36 | 采样饱和 /36 | 双重 90% 筛选 |
|---|---:|---:|---:|---|
| 基线：读噪 3、满阱 65535、转换 1.0×10⁸ | 34 | 33 | 0 | 通过 |
| 仅读噪升至 30 counts | 31 | 27 | 0 | 未通过 |
| 仅满阱降至 10000 counts | 32 | 30 | 3 | 饱和，不通过 |
| 仅转换系数减半 | 34 | 33 | 0 | 通过 |

满阱压力档的 3 个饱和样本均保留为 `saturated_fit_pixel`，未暗中丢弃。其余样本的内点与准确内点数也记录在汇总中；一旦出现饱和，本试运行规则直接标为 `saturated`。转换系数减半仍通过，只能说明在**这一次固定种子、每场景 12 次抽样和既定参数边界**下筛选状态未翻转，不能推论任意效率下降都可接受。读噪 30 counts 的失败也不提供真实设备的读噪阈值。激发温度不是电子温度。

汇总结果位于本地忽略提交的 `reports/pre_experiment_ar_i_m1_electronics_sensitivity_v0.1.0/`。三个变体的仪器配置在 `configs/instruments/generic_silicon_oes_4096px_{read_noise_30counts,full_well_10000counts,half_conversion}_v0.1.0.yaml`；每档完整产物位于 `reports/pre_experiment_ar_i_m1_electronics_*_v0.1.0/`。汇总命令：

```powershell
.venv\Scripts\arspec simulate compare-m1-electronics `
  reports\my_electronics_summary `
  reports\pre_experiment_ar_i_m1_pixel_sampling_4096px_fixed_source_noise_v0.1.0 `
  reports\pre_experiment_ar_i_m1_electronics_read_noise_30counts_fixed_source_noise_v0.1.0 `
  reports\pre_experiment_ar_i_m1_electronics_full_well_10000counts_fixed_source_noise_v0.1.0 `
  reports\pre_experiment_ar_i_m1_electronics_half_conversion_fixed_source_noise_v0.1.0
.venv\Scripts\arspec simulate validate-m1-electronics reports\my_electronics_summary
```

有序压力点与第二独立种子的复核已完成，结果见[双种子复核](m1_electronics_seed_sweep.zh.md)：基线判定随种子翻转，因此仍不能给出“推荐配置区间”或设计阈值。原子快照的再分发权利仍待审核，数值产物不纳入发布包。

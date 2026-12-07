# M1 重建管线索引

此索引把已完成的六分支正演源端、探测器试筛、重建线宽真值源，以及线宽报告/图示连成一条可重放的来源链。程序先调用三份顶层运行记录的校验器，再检查路径、manifest 哈希、8192 像素标称源、2048 像素幅度参考源，以及 0.09/0.11 nm 两个线宽真值源是否属于指定运行。最后重用五模块索引的校验与中英文摘要。若混入旧版线宽源或另一轮试筛，命令会拒绝生成。

```powershell
.venv\Scripts\arspec simulate index-m1-pipeline <新输出目录> <探测器管线目录> <线宽交接目录> <线宽真值源运行目录>
.venv\Scripts\arspec simulate validate-m1-pipeline-index <输出目录>
```

本地完成的索引为 `reports/pre_experiment_ar_i_m1_rebuilt_pipeline_index_v0.1.0/`。其中 `m1-pipeline-source-chain.manifest.json` 固定三份上游运行记录和五模块索引的 SHA-256；`m1-pre-experiment-index.zh.md` 与 `.en.md` 摘录原报告的状态，不重新计算物理结果。

正演展示取六分支运行中的 `pixel_8192/preview`（假设 ILSF FWHM 0.10 nm，图示 650–950 nm）。像素试筛为 2048 `interior_only`、4096/8192 `pilot_pass`；电子学试筛的高读出噪声为 `pilot_fail`，低满阱为 `saturated`；线宽报告中固定 ILSF 的六个失配行触边，无独立约束的九行不可辨识。这些状态来自不同试验条件，不能平均成诊断精度，也不是实验标定结论。原子来源许可仍标为 `unknown`，选线仍待人工审核。

下一步建议给这一来源链增加可携带的相对路径/打包检查，避免移动工作区后绝对路径失效；这不应改变当前模拟数值。

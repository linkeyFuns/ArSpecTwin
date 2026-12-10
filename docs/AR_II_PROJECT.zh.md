# Ar II 离子谱线项目

启动日期为 2026-12-11。首个工作包从单电离氩的源表和独立谱线正演开始。
后续研究使用同一套波长介质、原子数据来源和谱辐亮度约定，逐步加入离子布居、
仪器响应和实测评估。 [NIST ASD 谱线说明](https://physics.nist.gov/PhysRefData/ASD/Html/lineshelp.html)

## 启动基线

- [源表清单](../data/manifests/ar_ii_broadband_200_1100_v0.1.0.yaml) 固定 NIST ASD
  5.12 的 Ar II 本地导出及原始 SHA-256。200–1100 nm 筛选得到 80 个能级和
  296 条跃迁，含 292 条观测位置和 4 条仅有 Ritz 位置的跃迁。数据使用权限
  与科学评审状态见清单。 [NIST ASD 版本与内容](https://www.nist.gov/pml/atomic-spectra-database-contents)
- 全表已有逐线能级差与真空光子能量对照。最大相对残差约为 2.93 × 10⁻⁶，
  用于本地表的数值一致性检查。原子数据不确定度仍按波长、能级和跃迁概率的
  来源分别评估。
- 参考计算选用 413.17232 nm 和 447.47591 nm 两条共享上能级的空气波长线。
  在光学薄假设下，短波线除以长波线的积分能量辐亮度比为 3.17437867，
  光子数比为 2.93103448。采用能级差计算光子能量，并以 Einstein A 与能级差
  核对分支比。该证据属于限定假设下的解析及数值对照（E2）。

## 重放

在项目根目录用项目虚拟环境运行，输出目录须为新目录。

```powershell
.\.venv\Scripts\python.exe -m scripts.run_ar_ii_reference reports/ar-ii-reference-replay
```

[参考脚本](../scripts/run_ar_ii_reference.py) 使用既有光学薄正演。计算固定一个上能级
柱密度 10¹² m⁻²、空气波长高斯标准差 0.020 nm 和零 Lorentz 宽度。这组给定柱密度与
线宽仅用于数值参考。输出 `ar-ii-reference.json` 记录代码与来源身份、谱表审计、输入、
逐线积分和分支比。`ar-ii-spectrum.npz` 保存各线窗口的波长、谱辐亮度密度与跃迁 ID。
首份本地结果位于 `reports/ar-ii-reference-20261211/`，计算提交为 `9e3c398`。
分别读取采样光谱积分并与逐线解析结果核对。两次运行生成相同的 JSON 和 NPZ 字节。

## 后续工作

1. 复核候选谱线的跃迁概率来源、能级指认与相邻谱线，在目标仪器分辨率下量化混线。
2. 为离子布居和电荷守恒建立有来源的输入与独立对照，提交需裁决的物理假设。
3. 取得同配置标定和独立 Ar II 观测后，运行 [实验接入与对账](V03_EXPERIMENT_HANDOFF.zh.md)，
   验证仪器计数与不确定度。

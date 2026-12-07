# Maxwell 速率缺失区间的条件性上界

`arspectwin.kinetics.maxwell_interval_bound.maxwell_interval_rate_upper_bound` 计算一个能量区间对 Maxwell 平均速率系数的条件性上界。前提是调用者有独立依据证明该区间内截面满足 `0 ≤ σ(E) ≤ σ_max`；代码不从首点推断上界，不补齐截面，也不修改碰撞辐射模型。

数学上，区间贡献满足 `k_interval ≤ σ_max ∫ v(E) f_E(E) dE`；其中 E 与电子温度均以 eV 输入，σ_max 单位 m²，结果单位 m³/s。代码以数值积分计算速度加权的归一化三维 Maxwell 能量分布，确保区间有序、温度为正、上界非负且输入有限。

示例：1.079–1.100 eV、Te=2.5 eV，**假设**整个区间的截面上界为 1×10⁻¹⁸ m²，可得条件性上界 2.50523×10⁻¹⁵ m³/s。该数值只是演示，没有证据证明此上界适用于真实 1s2→2p10 截面，不能当作实际误差或精度。没有可信 σ_max 时无法据此给出物理上界。

项目根目录运行 `pytest tests/test_maxwell_interval_bound.py tests/test_m2_gap_intervals.py -q --tb=short -o cache_dir=.pytest-demo-cache-20261024`，8项通过（4.97秒），含独立速度×概率密度积分、非法输入及零区间；Ruff和该文件 mypy 通过。首次 mypy 报返回类型问题，显式转换后重跑通过。本步没有引入新截面、计算现有模型速率或执行 CR/光谱正演。

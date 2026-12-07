# 光子能量约定审计与可选迁移（2026-12-02）

[English](photon_energy_convention_20261202.en.md) · [审查](../PHYSICS_AUDIT.md) · [验证](../VALIDATION.md)

## 问题

旧 M1（[atomic.py](../../src/arspectwin/spectra/atomic.py)）和约化 CR 谱（[cr.py](../../src/arspectwin/spectra/cr.py)）以表列线心计算光子能量 *E* = *hc*/*λ*。NIST 快照中的 *λ* 为标准空气波长，所得能量比能级差 Δ*E* 高出约空气折射率减一。较新的布居到光谱接口已使用 Δ*E*。

## 本次改动

- 新增 [photon_energy.py](../../src/arspectwin/spectra/photon_energy.py)：`PhotonEnergyConvention` 显式区分 `hc_over_tabulated_wavelength`（旧）与 `level_energy_difference`（能级差）；Peck & Reeder（1972）标准空气色散公式（NIST ASD 用于空气/真空换算，限 185–1700 nm，不外推）；只读审计 `audit_photon_energy_conventions`。
- `atomic_m1_line_radiance`、`atomic_m1_spectrum`、`make_atomic_m1_log_line_radiance_forward`、`atomic_cr_spectrum` 新增关键字参数 `photon_energy_convention`。**默认仍为旧约定**，旧路径代码未改，测试逐位核对；结果对象记录所用约定。
- CLI：`arspec data photon-energy-audit SNAPSHOT [--selection YAML] [--output JSON]`，输出绑定输入文件哈希，拒绝覆盖。

## 实测结果（NIST ASD 5.12，650–950 nm，24 条 4p→4s 线）

| 量 | 24 线 | 12 线选集 |
|---|---|---|
| 旧约定相对偏高 (*hc*/*λ*<sub>air</sub>)/Δ*E* − 1 | 2.74158×10⁻⁴ – 2.75971×10⁻⁴ | 2.74422×10⁻⁴ – 2.75680×10⁻⁴ |
| 换算真空后残差 \|(*hc*/*λ*<sub>vac</sub>)/Δ*E* − 1\| 最大值 | 2.16×10⁻⁷ | 1.40×10⁻⁷ |
| 同上能级分支辐亮度比相对变化最大值 | 1.02×10⁻⁶（14 对） | 8.6×10⁻⁷（2 对） |

产物：[all_24_lines.json](../../reports/photon_energy_audit_20261202_v0.1.0/all_24_lines.json)、[selected_12_lines.json](../../reports/photon_energy_audit_20261202_v0.1.0/selected_12_lines.json)。

## 解读与边界

1. 旧约定的偏差几乎是一个统一比例因子（约 +0.0275%），由空气折射率决定；换算真空后残差降到 10⁻⁷ 量级，说明本快照的能级与线波长互相一致，未发现低精度或不一致能级。
2. 线强比随约定的变化 ≤1.02×10⁻⁶，对基于线比的 *T*<sub>exc</sub> 估计影响可忽略；绝对辐亮度或柱密度会相差约 0.0275%。
3. 真空残差全为负（−1.4×10⁻⁷ 至 −2.2×10⁻⁷），本次未判定其来源（可能涉及表列精度或换算约定），不据此修改数据。
4. 未切换默认约定，未重算或改写任何历史产物。切换默认需新模型版本号及冻结基准对照，由项目负责人决定。

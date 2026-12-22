# Ar 特征谱线分析案例（AR-LINE-01）

日期：2026-12-22。配置与原始结果位于 `reports/ar-application-readiness-20261222/cases/AR-LINE-01/`；复现命令见本文末尾。全部结果为模拟假设 / 本阶段数值验证（E2），不是实验验证，也不宣称 E4–E6。

## 1. 方法与身份来源

- **谱线身份**：仅来自实际原子数据：NIST ASD 5.12 Ar I/Ar II 快照与 M2 候选原子快照（29 条 CR 跃迁）；不使用采样谱峰最近邻归属。
- **逐线积分辐射强度**：调用既有权威核心 `arspectwin.spectra.atomic.atomic_m1_line_radiance`（给定激发温度/上态柱密度）与 `arspectwin.spectra.cr.atomic_cr_spectrum`（15 态 CR 布居）计算，单位 W m^-2 sr^-1。
- **混合/孤立判定**：对每条跃迁检查 0.2 nm 内的原子重叠；CR 谱线额外与 NIST Ar I 空气坐标转换后的跃迁做跨数据源重叠检查（相同上下能级的同一物理跃迁不重复计数），`blended` 线不参与干净比值对选择。比值对从最强孤立谱线中按最大上能级能量差确定性选择。
- **坐标与介质**：保留各原子表权威波长坐标（`wavelength_nm`、`wavelength_m`、`wavelength_medium`），并记录统一转换的 `wavelength_nm_vacuum` / `wavelength_nm_air`；CR 谱线使用空气坐标，比较/重叠检查显式转换到同一介质，不按最近采样峰归属。
- **配置**：`config.json` 记录选择规则、假设与数据来源；`summary.json` 记录结论与证据边界。

## 2. 逐线计算强度与特征谱线清单

- `characteristic_lines.csv`：Ar I 15 条、Ar II 15 条、Ar I CR 15 条，包含跃迁 ID、上/下能级、波长、介质、上能级能量/简并度、Einstein A、权威逐线积分辐射强度、孤立/混合状态、来源快照。
- `computed_line_intensities.csv`：完整逐线积分辐射强度表，共 657 行（AR-01 Ar I 332 + AR-02 Ar II 296 + AR-03 CR 29）。
- AR-01/AR-02/AR-04/AR-07 源案例也导出 `computed_line_intensities.csv`；AR-07 另导出 `instrument_peaks.csv` 作为观测峰表（与原子跃迁严格分离）。

## 3. 典型谱线与诊断响应

### 3.1 激发温度响应（Ar I / Ar II 独立上态布居）

- Ar I 比值对：750.5935 nm / 912.5471 nm（跃迁 `ar-i-transition-39c67dd916c2` / `ar-i-transition-fa9ff7373a84`）。在 1.0 eV 时强度比 `0.5441`；T_exc 从 0.8→1.4 eV 时比值从 `0.4715` 增至 `0.6409`（相对 1.0 eV 为 0.867→1.178），全区间比值对数灵敏度 `d ln R / d ln T_exc = 0.548`。单线强度对数灵敏度约 `-1.06` 至 `-1.43`，与柱密度完全简并。
- Ar II 独立上态布居比值对（0.2 nm 孤立筛选后）：309.4300 nm / 480.7364 nm（`ar-ii-transition-76a2a9b410a9` / `ar-ii-transition-9382b9a14226`）。在 1.8 eV 时比值 `0.6615`；在参数化独立 excitation temperature 1.4→2.6 eV 范围内从 `0.3161` 增至 `1.4649`（相对 1.8 eV 为 0.478→2.215），全区间比值对数灵敏度 `2.477`。该响应仅说明独立给定上态布居对温度参数的敏感性，**不代表自洽 Ar II 动力学或电离平衡**。

### 3.2 电子温度与电子密度响应（15 态 Maxwellian CR）

- CR 比值对：750.3869 nm / 912.2967 nm（跃迁 `ar-i-transition-1efdc8c36008` / `ar-i-transition-22051fa5e4e8`）。在 Te=2.5 eV、ne=1e16 m^-3 时比值 `1.6406`。
- 电子温度 1.5→3.0 eV 时比值从 `1.9542` 降至 `1.4500`；比值对数灵敏度 `-0.431`。典型 CR 单线（如 811.53、750.39、763.51 nm）强度对 Te 的对数灵敏度约 `6.5–7.4`。
- 电子密度 1e15→3e16 m^-3 时该比值仅从 `1.6620` 变至 `1.5964`；比值对数灵敏度 `-0.0118`。说明该单一比值主要敏感于 Te、对 ne 响应弱，且 ne 与 Te 在单比值诊断中仍可能相关；实际应用需多线/多工况联合分析。

### 3.3 亚稳态与自吸收影响

- AR-06 DCMS 均匀平板模拟假设（4s 亚稳态覆盖密度 `5e16 m^-3`）下，选出 5 条强 Ar I 线的衰减比例：811.5311 nm `0.3505`、840.8210 nm `0.2191`、842.4648 nm `0.2135`、763.5106 nm `0.1861`、810.3693 nm `0.1419`；整体最大线衰减 `0.4617`。
- AR-09 HiPIMS 模拟假设（`1.5e17 m^-3`）整体最大线衰减 `0.6016`。不同谱线衰减差异会改变线强比与推断布居，光学薄近似会有系统偏差；亚稳态密度和均匀平板假设属于模拟假设，不是实测标定。

### 3.4 仪器分辨率/响应影响

- AR-07 同一 Ar I 源谱的谱线对 763.7208 / 795.0362 nm：理想源谱积分强度比 `2.55826`；阵列仪器（`array-standard-v08`, FWHM 0.1 nm）为 `2.55770`（相对变化 `-0.022%`）；扫描单色仪（`scanning-sr430-parametric-v08`, FWHM 0.15 nm，81 通道）为 `2.54470`（相对变化 `-0.530%`）。
- 结论：阵列仪器对该远分离线对影响很小；扫描仪器粗采样与矩形通带会带来百分比级线比偏差，比较诊断时应使用仪器响应感知的积分窗口与分辨率检查，避免直接比较原始峰高。

## 4. 可辨识性结论

1. 单条独立谱线强度在“上态柱密度 × 激发温度”之间简并；需要使用上能级能量分离的孤立谱线比值才能约束激发温度。
2. Ar I CR 谱线比值同时受 Te 与 ne 影响；单比值诊断存在参数相关性，需多线、多工况联合分析。
3. Ar II 独立给定上态布居没有自洽 Te/ne 响应；在缺少许可 Ar II 逐态动力学数据前，不能用 Ar II 谱线推断电离平衡或自洽 Te/ne。
4. 亚稳态布居与自吸收会差异化压制 4s 相关强线，影响线比与布居反演；光学薄近似需与平板模型对照。
5. 仪器 ILSF、通带与扫描采样会改变观测峰与线比；应基于孤立原子线、仪器响应和明确积分窗口进行对照。

## 5. 输出文件与复现

- `characteristic_lines.csv`、`computed_line_intensities.csv`
- `line_ratios.csv`、`sensitivity.csv`
- `self_absorption_instrument.csv`、`instrument_peak_ratio_effects.csv`
- `config.json`、`summary.json`、`verified.json`
- `characteristic_lines.png` / `.svg` / `.pdf`

复现（在仓库根使用 `.venv`，输出目录需不存在）：

```powershell
.\.venv\Scripts\python.exe -m scripts.run_ar_scientific_closure reports/ar-application-readiness-20261222
```

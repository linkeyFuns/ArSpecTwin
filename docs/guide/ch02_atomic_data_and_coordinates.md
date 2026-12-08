# 第 2 章｜原子数据、SI 单位与谱坐标契约

> [← 上一章：导论](./ch01_introduction.md) · [返回总目录](./README.md) · [下一章：三条物理正演链与传输原语 →](./ch03_forward_physics_chains.md)

## 2.1 原子数据的来源绑定与静态快照

在 ArSpecTwin 中，任何原子能级、跃迁概率 $A_{ul}$ 与电子碰撞截面 $\sigma_{ij}(E)$ 都不得硬编码为来历不明的魔术数字，必须满足**原始导出 → 清单登记（SHA-256）→ 版本化解析/快照**的追溯链：

- **原始数据层（`data/raw/`，本地只读、不入库）**：存放第三方原始导出文件，例如 NIST ASD 导出的中性 Ar I 跃迁表、LXCat Puech 基态截面集与 NGFSRDW 逐级/ $4s$ 混合截面文件。
- **来源清单层（`data/manifests/*.yaml`，入库受控）**：记录每个外部文件的来源名称、版本号、获取日期、许可/权利状态以及精确的 `sha256` 校验值。计算或加载入口在执行前先通过 `src/arspectwin/atomic/manifest.py` 校验本地原始文件哈希，失配即拒绝运行。
- **处理快照层（`data/processed/`）**：通过 `src/arspectwin/atomic/io.py` 解析为结构化的 `LoadedAtomicSnapshot`（包含稳定能级 ID、组态/项、统计权重 $g_i$ 、能级能量 $E_i$ 、跃迁爱因斯坦系数 $A_{ul}$ 与表列波长），并在配置配方中绑定快照的内容哈希。
- **谱线选择层（`src/arspectwin/atomic/selection.py`）**：将版本化线表配置（如 `configs/models/ar_i_m0_line_selection_v0.1.0.yaml`）匹配为不可变的 `tuple[Transition, ...]`，避免因模糊波长匹配引入错误跃迁。

## 2.2 SI 单位体系与能量–波长关系

核心数值计算层（L0–L4）内部统一采用国际单位制（SI），外部 YAML 配置文件（如光谱仪波段、ILSF 宽度）允许以 `nm` 为单位书写，在加载阶段（`src/arspectwin/instrument/config.py`）立即显式换算为米（`m`）并保留元数据：

| 物理量 | 符号 | 核心计算单位（SI） | 说明 |
|---|---|---|---|
| 波长 | $\lambda$ | $\mathrm{m}$ | 展示与配置可用 $\mathrm{nm}$ ，核心数组统一为 $\mathrm{m}$ |
| 频率 / 角频率 / 波数 | $\nu, \omega, \tilde{\sigma}$ | $\mathrm{Hz},\ \mathrm{rad\,s^{-1}},\ \mathrm{m^{-1}}$ | 满足 $\lambda = c/\nu$ 、 $\omega = 2\pi\nu$ 、 $\tilde{\sigma} = 1/\lambda$ |
| 跃迁光子能量 | $\Delta E$ | $\mathrm{J}$ | 能级差（eV）乘元电荷 $e$ 得 $\mathrm{J}$ ；须与 $hc/\lambda_{\mathrm{vac}}$ 在数据库舍入精度内相容 |
| 体密度 / 柱密度 | $n_u, N_u$ | $\mathrm{m^{-3}},\ \mathrm{m^{-2}}$ | 均匀视线长度 $L$ （ $\mathrm{m}$ ）下 $N_u = \int n_u\,\mathrm{d}s = n_u L$ |
| 自发辐射系数 | $A_{ul}$ | $\mathrm{s^{-1}}$ | 来自 NIST ASD |
| 碰撞截面 / 速率系数 | $\sigma_{ij}, k_{ij}$ | $\mathrm{m^2},\ \mathrm{m^3\,s^{-1}}$ | 一阶电子碰撞过程率为 $n_{\mathrm{e}} k_{ij}$ （ $\mathrm{s^{-1}}$ ） |
| 整线能量辐亮度 | $I_{ul}$ | $\mathrm{W\,m^{-2}\,sr^{-1}}$ | 除以 $\Delta E$ 得光子辐亮度（ $\mathrm{photons\,m^{-2}\,s^{-1}\,sr^{-1}}$ ） |
| 谱能量辐亮度密度 | $I_\lambda$ | $\mathrm{W\,m^{-2}\,sr^{-1}\,m^{-1}}$ | 按 $\lambda$ 积分恢复整线能量辐亮度 $I_{ul}$ |

## 2.3 谱坐标 Jacobian 变换与能量/光子约定

光谱密度是微分量，在不同谱坐标间转换时必须乘以坐标导数的绝对值（Jacobian），保证物理总积分守恒：

$$
I_\nu = I_\lambda \frac{\lambda^2}{c}, \qquad I_\omega = \frac{I_\nu}{2\pi}, \qquad I_{\tilde{\sigma}} = I_\lambda \lambda^2
$$

若波数以 $\mathrm{cm^{-1}}$ 报告，则谱密度再乘 $100$ 。需要注意两条极易出错的工程边界：

1. **分箱积分不再乘 Jacobian**：像素分箱积分 $\int_{\lambda_{p,\mathrm{lo}}}^{\lambda_{p,\mathrm{hi}}} I_\lambda\,\mathrm{d}\lambda$ 已经是区间内的积分物理量，换坐标时只需变换积分边界与顺序，绝不能再乘一次密度 Jacobian。
2. **真空/空气介质显式化**：空气波长与真空波长的换算涉及标准空气折射率 $n_{\mathrm{air}}(\lambda)$ 及其色散 $\mathrm{d}n/\mathrm{d}\lambda$ ，不能把空气中心谱密度直接代入真空密度 Jacobian。

ArSpecTwin 在 `src/arspectwin/spectra/coordinates.py` 中实现了真空坐标（ $\lambda, \nu, \omega, \tilde{\sigma}$ ）的双向转换、能量/光子辐亮度换算与积分守恒校验；在 `src/arspectwin/spectra/atomic.py` 与 `src/arspectwin/spectra/cr.py` 中提供显式 `wavelength_medium` 关键字：

- 显式传入 `"air"` 或 `"vacuum"` 时，按 Peck–Reeder 标准空气色散公式（仅限 $185\text{–}1700\,\mathrm{nm}$ ，禁止外推）将表列线中心统一转换到目标网格介质，且线宽参数按该网格坐标解释；
- 省略 `wavelength_medium` 时保留既有冻结路径（表列中心直接放置），用于历史冻结产物的逐位复现；
- **光子能量约定**（按能级差 $\Delta E = E_u - E_l$ 或按真空波长 $hc/\lambda_{\mathrm{vac}}$ ）与**网格介质**是两个独立选择，互不隐式覆盖。

## 2.4 代码与测试定位

| 主题 | 源码位置 | 对应验证测试 |
|---|---|---|
| 来源清单与哈希校验 | `src/arspectwin/atomic/manifest.py` | `tests/test_source_manifest.py` |
| 原子快照加载与 NIST 解析 | `src/arspectwin/atomic/io.py` | `tests/test_atomic_io.py`（及相关快照测试） |
| 谱线选择匹配 | `src/arspectwin/atomic/selection.py` | `tests/test_line_selection.py`（若存在）/ `test_m1_*` |
| 真空谱坐标与守恒契约 | `src/arspectwin/spectra/coordinates.py` | `tests/test_spectral_coordinates.py` |

---

> [← 上一章：导论](./ch01_introduction.md) · [返回总目录](./README.md) · [下一章：三条物理正演链与传输原语 →](./ch03_forward_physics_chains.md)

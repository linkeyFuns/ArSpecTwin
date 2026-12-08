# 附录 A｜核心物理公式、SI 单位与符号速查表

> [← 第 10 章：软件架构扩展与二次开发指南](./ch10_architecture_and_extension.md) · [返回总目录](./README.md) · [附录 B：状态码排错与术语表 →](./appendix_b_troubleshooting_and_glossary.md)

## A.1 核心物理方程汇总

| 物理环节 | 核心方程 | SI 单位 | 主要源码位置 |
|---|---|---|---|
| 光子能量–真空波长 | $\Delta E = h\nu = hc/\lambda_{\mathrm{vac}}$ | $\mathrm{J}$ | `src/arspectwin/spectra/coordinates.py` |
| 谱密度 Jacobian 变换 | $I_\nu = I_\lambda \lambda^2 / c,\ I_\omega = I_\nu/(2\pi),\ I_{\tilde{\sigma}} = I_\lambda \lambda^2$ | 对应微分密度单位 | `src/arspectwin/spectra/coordinates.py` |
| M1 玻尔兹曼布居 | $N_u = N_{\mathrm{upper,tot}}\,g_u \exp(-E_u / k_{\mathrm{B}} T_{\mathrm{exc}}) / \sum_{u'} g_{u'} \exp(-E_{u'} / k_{\mathrm{B}} T_{\mathrm{exc}})$ | $\mathrm{m^{-2}}$ | `src/arspectwin/spectra/atomic.py` |
| 宽波段截断配分函数 | $Z_{\mathrm{trunc}}(T_{\mathrm{exc}}) = g_0 + \sum_i g_i \exp(-E_i / k_{\mathrm{B}} T_{\mathrm{exc}})$ | 无量纲 | `backend/broadband_ar_i.py` |
| 热多普勒展宽 | $\sigma_{\mathrm{D}}(\lambda_0) = \lambda_0 \sqrt{k_{\mathrm{B}} T_{\mathrm{g}} / (m_{\mathrm{Ar}} c^2)}$ | $\mathrm{m}$ | `backend/broadband_ar_i.py` |
| 麦克斯韦电子速率系数 | $k_{ij}(T_{\mathrm{e}}) = \int_{E_{\mathrm{th}}}^{\infty} \sigma_{ij}(E) v(E) f_{\mathrm{e}}(E)\,\mathrm{d}E$ | $\mathrm{m^3\,s^{-1}}$ | `src/arspectwin/kinetics/` |
| 约化 CR 稳态布居 | $M f = 0,\ \sum_{i=1}^{15} f_i = 1$ | 无量纲（布居分数） | `src/arspectwin/kinetics/reduced.py` |
| 薄极限整线能量辐亮度 | $I_{ul} = N_u A_{ul} \Delta E_{ul} / (4\pi)$ | $\mathrm{W\,m^{-2}\,sr^{-1}}$ | `src/arspectwin/spectra/atomic.py`, `cr.py` |
| 均匀平板辐射传输（L3） | $I_{\mathrm{out}} = I_{\mathrm{in}}\,\mathrm{e}^{-\tau} + I_{\mathrm{thin}}\,[-\mathrm{expm1}(-\tau)/\tau]$ | $\mathrm{W\,m^{-2}\,sr^{-1}\,m^{-1}}$ | `src/arspectwin/spectra/transfer.py` |
| 通用光谱仪期望计数（L4） | $\mu_p = C_{\mathrm{eff}}\,t_{\mathrm{exp}} \int_{\lambda_{p,\mathrm{lo}}}^{\lambda_{p,\mathrm{hi}}} (R \cdot I_\lambda \ast K_{\mathrm{ILSF}})\,\mathrm{d}\lambda + D_p$ | $\mathrm{counts}$ | `src/arspectwin/instrument/general.py` |
| 局部 Fisher 信息矩阵 | $F(\theta) = J^{\mathrm{T}} \Sigma^{-1} J,\quad \sigma[\ln T_{\mathrm{exc}}] = \sqrt{(F^{-1}) _ {TT}}$ | 无量纲（对数参数下） | `src/arspectwin/identifiability/local.py` |

## A.2 关键物理符号与易混辨析

| 符号 | 含义 | 易混边界提醒 |
|---|---|---|
| $T_{\mathrm{exc}}$ | 有效激发温度 | 仅描述上能级相对布居，不等同于 $T_{\mathrm{e}}$ 或 LTE 温度 |
| $T_{\mathrm{e}}$ | 电子温度 | 指定麦克斯韦电子能量分布的能量尺度，不自动由 $E/N$ 推导 |
| $T_{\mathrm{g}}$ | 气体温度（平动温度） | 控制热多普勒展宽 $\sigma_{\mathrm{D}}$ ，与 $T_{\mathrm{e}}$ 独立 |
| $\sigma_{\mathrm{G}}, \sigma_{\mathrm{D}}$ | Gaussian 标准差 | 与半高全宽的关系为 $\mathrm{FWHM} _ {\mathrm{G}} = 2\sqrt{2\ln 2}\,\sigma$ |
| $\gamma_{\mathrm{L}}$ | Lorentz 半高半宽（HWHM） | 与半高全宽的关系为 $\mathrm{FWHM} _ {\mathrm{L}} = 2\gamma_{\mathrm{L}}$ |
| $\beta_{\mathrm{1s4}}, \beta_{\mathrm{1s2}}$ | 共振逃逸因子 | 仅用于约化 CR 速率矩阵回落修正，不可代作传输光学厚度 $\tau$ |
| $\tau(\lambda)$ | 视线光学厚度 | L3 传输原语显式输入，拒绝缺省值 |

---

> [← 第 10 章：软件架构扩展与二次开发指南](./ch10_architecture_and_extension.md) · [返回总目录](./README.md) · [附录 B：状态码排错与术语表 →](./appendix_b_troubleshooting_and_glossary.md)

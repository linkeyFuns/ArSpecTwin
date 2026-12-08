# 第 4 章｜通用光谱仪数字孪生模型

> [← 上一章：三条物理正演链与传输原语](./ch03_forward_physics_chains.md) · [返回总目录](./README.md) · [下一章：计数域有界反演与机制归账 →](./ch05_inversion_and_accounting.md)

## 4.1 从本征源谱到探测器计数

物理正演层给出的源谱密度 $I_\lambda(\lambda)$ （ $\mathrm{W\,m^{-2}\,sr^{-1}\,m^{-1}}$ ）是理想光学入口前的物理量，不能直接与实验室光谱仪读出的像素计数比较。ArSpecTwin 在 `src/arspectwin/instrument/general.py::simulate_general_spectrometer` 中实现了通用阵列光谱仪数字孪生，按严格的因果顺序执行五个环节：

1. **相对光谱响应调制（Relative Spectral Response）**：
   将源谱密度乘以逐波长无量纲相对效率曲线 $R(\lambda)$ （涵盖光栅衍射效率、光纤/透镜透过率与探测器相对量子效率），得响应调制谱：

$$
I_{\mathrm{resp}}(\lambda) = R(\lambda)\,I_\lambda(\lambda)
$$

   在标定接口中严禁对 $R(\lambda)$ 做标定域外的物理外推。

2. **仪器线型函数卷积（ILSF Convolution）**：
   受入射狭缝宽度、像差与衍射极限影响，响应调制谱与归一化仪器线型核 $K_{\mathrm{ILSF}}(\Delta\lambda)$ （支持 Gaussian 或 Voigt）卷积：

$$
I_{\mathrm{inst}}(\lambda) = \left(I_{\mathrm{resp}} * K_{\mathrm{ILSF}}\right)(\lambda)
$$

   在大多数低温氩 OES 阵列光谱仪中，ILSF 宽度（典型 $0.05\text{–}0.5\,\mathrm{nm}$ ）远大于热多普勒本征宽度（约 $10^{-3}\,\mathrm{nm}$ ），因此卷积后单线峰高和线宽主要由 ILSF 决定，但**总面积在无窗口截断时守恒**。

3. **探测器像素分箱积分（Pixel Binning）**：
   阵列探测器的第 $p$ 个像素覆盖波长区间 $[\lambda_{p,\mathrm{lo}}, \lambda_{p,\mathrm{hi}}]$ ，其积分物理信号为：

$$
S_p = \int_{\lambda_{p,\mathrm{lo}}}^{\lambda_{p,\mathrm{hi}}} I_{\mathrm{inst}}(\lambda)\,\mathrm{d}\lambda
$$

   像素分箱是积分量而非单点采样值；像素间距过粗会导致欠采样并扭曲窄线峰形。

4. **曝光、有效转换与暗计数（Exposure, Conversion & Dark Counts）**：
   乘以曝光时间 $t_{\mathrm{exp}}$ 与有效响应转换系数 $C_{\mathrm{eff}}$ ，并叠加暗计数 $D_p$ （暗电流速率 $\times t_{\mathrm{exp}}$ + 电子学基线偏置），得到无噪声确定性期望计数：

$$
\mu_p = C_{\mathrm{eff}}\,t_{\mathrm{exp}}\,S_p + D_p
$$

5. **随机噪声、满阱饱和与 ADC 量化（Noise, Saturation & ADC）**：
   在随机观测模式下，由期望计数按固定随机种子（`seed`）生成泊松散粒噪声（Shot Noise）与高斯读出噪声（Read Noise），再施加满阱上限（如 16-bit 65,535 counts）与 ADC 量化，同时输出逐像素的**饱和掩膜**、**坏点掩膜**与**宇宙射线掩膜**。

## 4.2 分层产物保存契约

ArSpecTwin 禁止把上述五个环节混成单一“最终计数数组”覆盖写盘。每一次完整仪器模拟均分别保留：

- 源谱密度数组（ $I_\lambda$ ）与源网格；
- 响应调制与 ILSF 卷积后的像素积分量（ $S_p$ ）；
- 确定性期望计数（ $\mu_p$ ，用于 Asimov 可辨识性分析与无噪声消融）；
- 含噪/量化后的观测计数与逐像素有效掩膜（用于含噪反演测试）；
- 仪器配置 YAML 快照与内容 SHA-256 清单。

## 4.3 通用阵列模板与扫描采集的边界

- **通用阵列配置（`configs/instruments/generic_silicon_oes_v1.yaml`）**：提供 200–1100 nm 硅基阵列光谱仪的可配置通用模板，加载器 `src/arspectwin/instrument/config.py::load_general_spectrometer_config` 自动完成 `nm → m` 的 SI 单位转换与合法性校验。该模板仅用于算法开发与仿真设计，**不代表任何具体型号光谱仪的实测标定**。
- **单色仪–PMT–SR430 扫描采集契约（D4）**：对于逐波长扫描计数设备，每个中心波长对应独立放电触发组，按时间分箱（time-bin）与重复触发累积统计计数。核心数据契约与合成回放位于 `src/arspectwin/instrument/` 与 `src/arspectwin/experiment/`，真实硬件采集在缺少标定与人工授权时显式保持 `blocked`。
- **绝对光子计数的缺项**：当前通用模板使用有效转换系数 $C_{\mathrm{eff}}$ ；若未来要开展绝对辐亮度/绝对光子计数标定，必须通过 `EXP-AR` 接口提供实测收光几何通量（étendue）与逐波长绝对标定曲线。

---

> [← 上一章：三条物理正演链与传输原语](./ch03_forward_physics_chains.md) · [返回总目录](./README.md) · [下一章：计数域有界反演与机制归账 →](./ch05_inversion_and_accounting.md)

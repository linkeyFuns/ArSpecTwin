# 第 5 章｜计数域有界反演与机制归账

> [← 上一章：通用光谱仪数字孪生](./ch04_instrument_digital_twin.md) · [返回总目录](./README.md) · [下一章：Fisher 信息矩阵与实验设计 →](./ch06_fisher_and_design.md)

![F4 反演与可辨识性](../assets/project_overview_16x9_20261206/figures/f4_inversion_identifiability_zh.png)

## 5.1 为什么在计数域执行反演

传统光谱分析常先对实验谱做背景扣除、相对响应反除、分峰求面积，再画玻尔兹曼图（Boltzmann Plot）做线性回归。这种分步处理有两个致命缺陷：一是每一步都会破坏像素级噪声的独立性与方差结构，二是饱和像素或重叠线翼的误差会在面积积分时被静默放大。

ArSpecTwin 的反演主链（`src/arspectwin/infer/`）直接工作在**探测器计数域**：将待估参数通过前向算子映射为像素期望计数 $\mu_p(\theta)$ ，直接在原始有效像素上与观测计数 $y_p$ 做加权残差拟合，从而保留精确的泊松+读出噪声统计结构与饱和掩膜。

## 5.2 有效拟合掩膜与方差权重

拟合前首先构造逐像素有效掩膜（`detector_count_fit_mask`）：
- **显式剔除**：满阱饱和像素、标记坏点、宇宙射线污染像素以及选定拟合窗口外的像素均置为无效；
- **断线可视化**：前端绘图在被掩膜排除的像素位置以 `null` 断线，不插值、不补零；
- **计数标准差权重**：对有效像素，由预期或估计计数与读出噪声给出逐像素标准差 $\sigma_p$ （`detector_count_standard_deviation_counts`），加权最小二乘（Weighted Least Squares, **WLS**）目标函数为：

$$
\chi^2(\theta) = \sum_{p \in \mathcal{M}} \left(\frac{y_p - \mu_p(\theta)}{\sigma_p}\right)^2
$$

  其中 $\mathcal{M}$ 为有效像素集合。在真实实验反演接口中，若缺少经来源审核的增益、读出噪声或完整标定协方差快照，加权似然保持显式阻断，**绝不用合成权重或零标定误差顶替**。

## 5.3 解析前向算子、有界优化与消融对照

- **解析 Gaussian 计数算子（`GaussianLineInstrumentOperator`）**：对于纯 Gaussian ILSF 与 Gaussian 本征线型，二者卷积仍为解析 Gaussian（方差相加 $\sigma_{\mathrm{eff}}^2 = \sigma_{\mathrm{G}}^2 + \sigma_{\mathrm{ILSF}}^2$ ），可直接用误差函数 $\mathrm{erf}$ 精确求出每个像素区间 $[\lambda_{p,\mathrm{lo}}, \lambda_{p,\mathrm{hi}}]$ 的积分，大幅加速迭代拟合与 Jacobian 计算。若用户配置了非纯 Gaussian ILSF（如 Voigt），该算子在入口处直接返回 `422` 拒绝，避免静默失配。
- **有界优化与多起点（`fit_bounded_wls`、`src/arspectwin/infer/multistart.py`）**：
  - 在对数参数空间（如 $\ln T_{\mathrm{exc}}, \ln N_{\mathrm{upper,tot}}, \ln \sigma_{\mathrm{G}}$ ）施加显式物理边界与函数评估预算上限；
  - 保留全部成功、触边（bound-hit）与失败尝试记录，不静默丢弃失败样本；
  - 支持 **3 参数全拟合**与**固定本征线宽 2 参数消融**对照：当仪器 ILSF 远宽于本征线宽时，本征线宽极易触边，固定线宽消融可分离线宽不可辨识对温度恢复的影响。
- **六参数联合反演扩展（`src/arspectwin/infer/m1_joint_response_background.py`）**：在研究仪器响应倾斜与源端平滑背景耦合时，参数向量扩展为 6 维，支持联合拟合、固定形状与弱响应先验消融。

## 5.4 残差归账与 M2 物理机制追踪

得到拟合参数后，ArSpecTwin 不止步于输出单一残差标量，而是通过两层归账把谱差追查回物理过程：

1. **像素级有符号残差**：保留全谱与局部窗口的有符号残差 $r_p = y_p - \mu_p(\hat{\theta})$ ，定位偏差出现的精确波长与正负方向，防止正负误差在总 SSE 中相互抵消。
2. **M2 特征窗口与供体通道归账**（`src/arspectwin/identifiability/feature_window_attribution.py`）：
   - 将全谱 SSE 分解至关键特征窗口（例如 750 nm 与 811 nm 区域，二者常对相邻电子温度呈现相反偏好），同时保留全部像素余项；
   - 沿“像素残差 → 具体跃迁谱线 → 上能级 $4p$ 布居 → $4s$/基态供体过程通量”逐级归账；
   - 严格区分**稳态通量占比**（静态账本）与**受控速率干预效应**（例如将 $4s$ 混合速率乘以 $0.8\times / 1.25\times$ 后的因果响应），并同时对照固定亮度排序与自由亮度补偿排序。

---

> [← 上一章：通用光谱仪数字孪生](./ch04_instrument_digital_twin.md) · [返回总目录](./README.md) · [下一章：Fisher 信息矩阵与实验设计 →](./ch06_fisher_and_design.md)

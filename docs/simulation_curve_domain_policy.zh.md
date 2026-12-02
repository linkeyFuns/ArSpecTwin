# 仪器曲线的源网格覆盖策略

英文对应版：[`simulation_curve_domain_policy.en.md`](simulation_curve_domain_policy.en.md)。

## 问题

通用光谱仪需要在源波长网格上插值相对响应、ILSF FWHM 和 ILSF Lorentz 分量。`numpy.interp` 在目标波长超出曲线范围时会默认使用最近端点值。若不记录该行为，源网格超出标定或模拟曲线范围后仍会得到看似正常的计数，属于静默延拓。

## 显式策略

`GeneralSpectrometerModel.curve_out_of_bounds_policy` 和 YAML 字段 `curve_out_of_bounds_policy` 支持两种模式：

- `error`：默认且用于当前通用 OES 配置。响应或任一 ILSF 曲线没有覆盖完整源网格时立即拒绝模拟；比较时只放宽浮点坐标舍入量。
- `constant_endpoint`：显式数值消融。允许使用最近的曲线端点值延拓，但必须由调用者或配置文件主动选择。

该开关不改变曲线范围内的线性插值。响应和 ILSF 使用同一策略，避免一条曲线报错而另一条曲线继续静默延拓。M1 新预览清单使用 schema `1.2.0`，在 `assumptions.curve_out_of_bounds_policy` 中保存策略；静态校验器检查其取值。

## 测试与边界

物理测试使用明确的合成源网格：默认 `error` 对超出曲线两端的源网格报错，`constant_endpoint` 消融则完成同一模拟。仓库通用仪器配置显式选择 `error`，其 200–1100 nm 响应和 ILSF 曲线完整覆盖当前 M1 预览的 200–1100 nm 源网格。

`constant_endpoint` 只是一种可复现实验，不代表真实仪器在曲线外保持响应或分辨率不变。具体仪器应优先扩充有来源的曲线覆盖范围，而不是依赖端点延拓。

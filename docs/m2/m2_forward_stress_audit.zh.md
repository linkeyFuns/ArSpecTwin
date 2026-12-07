# M2 布居到像素的完整正演压力审计

英文对应版：[`m2_forward_stress_audit.en.md`](m2_forward_stress_audit.en.md)。

## 范围

`run_m2_forward_stress_audit` 复用 [`synthetic_m2_solver_stress_v0.1.0.yaml`](../../configs/simulate/synthetic_m2_solver_stress_v0.1.0.yaml) 的 54 个条件，把每次尝试依次推进到降阶 CR 布居、本征谱、通用光谱仪和 16 个确定性探测器像素。每条记录保留阶段、状态、原因码、部分中间结果、逐像素线性期望计数、数字化计数及饱和标记；失败条件不会被丢弃。报告写入器拒绝覆盖已有文件。

此审计使用 `tests/test_reduced_cr.py` 中明确标记为 test-only 的三能级网络和常数速率。波长网格为真空 `997.5–1002.5 nm`、1,001 点；光程 `0.1 m`；本征高斯宽度 `0.02 nm`；仪器为 `998–1002 nm` 的 16 像素、平坦响应、`0.1 nm` 高斯仪器线型，关闭随机噪声和宇宙射线。暴露时间、计数转换和满阱数也仅为软件测试参数，不是实际光谱仪标定。

## 结果与判据

54 条记录全部通过：`success=54`、`qc_failed=0`、`model_failed=0`。所有记录有 16 个像素值，且无饱和。最大全谱信号与线积分辐亮度的相对差为 `4.26e-15`；这项守恒检查只适用于本例的平坦响应和足够宽的覆盖，不能用作任意仪器的通用判据。相同条件下，关闭 `4s→4p` 阶跃激发使所有 27 对信号都降低；相对降低范围为 `1.44e-5–0.900`，仅验证过程消融传递到像素，并非真实氩等离子体效应大小。

附加测试故意制造两类失败：源网格超出仪器曲线覆盖时记录为 `model_failed`、失败阶段 `instrument`，并保留已得到的线辐亮度；满阱过低时记录为 `qc_failed`、失败阶段 `qc`，并保留像素计数和饱和掩码。后续尝试仍会执行。

本地 JSON 报告位于 `reports/synthetic_m2_forward_stress_v0.1.0.json`，属于被忽略的 test-only 软件证据；版本化配置和自动测试保存在仓库。运行 `python -m pytest tests/test_reduced_cr.py -q` 可复核。本审计不生成可信物理速率，不证明 M2 物理准确度，也不替代将来对实际光谱仪和实验数据的验证。

## 配置化重放

[`synthetic_m2_forward_replay_v0.1.0.yaml`](../../configs/simulate/synthetic_m2_forward_replay_v0.1.0.yaml) 固定上述源波长网格、线型、光程、所选跃迁 ID 和软件 QC 阈值。新入口不导入测试模块；调用方需显式提供原子快照、与其文件哈希绑定的 CR 拓扑、速率快照和标记为“仅模拟假设”的仪器配置：

```powershell
arspec simulate audit-m2-forward <重放配置.yaml> <54条件网格.yaml> <原子快照.yaml> <拓扑.yaml> <速率快照.yaml> <仪器配置.yaml> <新报告.json>
```

报告保存六份输入文件的 SHA-256 身份及所有尝试；运行结束前再次核对文件未变化。拓扑绑定的原子文件哈希不匹配会在计算前阻止重放，已有报告不会被覆盖。`tests/test_m2_forward_replay.py` 使用临时构造的 test-only 文件检验该入口；仓库不分发合成原子/速率文件，也不把它们称为物理数据。原有本地报告由早期测试夹具生成，未绑定六份输入文件身份；通过新入口生成的报告才具有完整文件绑定。

## 报告的独立完整性校验

新写入的 `1.1.0` 报告包含对规范化 JSON 内容计算的 SHA-256。无需重新运行模拟，即可检查哈希、输入文件身份字段格式、连续尝试编号、状态汇总、失败阶段、逐像素数组长度、计数求和与饱和掩码：

```powershell
arspec simulate validate-m2-forward <报告.json>
```

校验器接受显式保存的 `model_failed` 和 `qc_failed` 行。早期 `1.0.0` 本地报告未写入内容哈希，会得到明确的“unsigned legacy”提示；不会被自动改写或视作已校验。此哈希用于检测意外改动，并非签名、来源认证或物理准确度证明。

已用临时生成的本地 test-only 文件重放出 `reports/synthetic_m2_forward_replay_v0.1.0.json`：54 条成功记录、每条 16 个像素，独立校验通过。这个新报告及其四份本地输入均被 Git 忽略；旧报告保持原样。

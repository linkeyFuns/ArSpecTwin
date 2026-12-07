# 1s4→2p5截面表的覆盖贡献与供给尺度

2026-10-27 · R751-1–3 · [English](m2_751_covered_rate.en.md)

本轮实际计算三个温度点的**原表覆盖区间贡献**，并与六组保存的751 nm供给参考尺度比较。工作流耗时2.48秒；没有进行CR、光谱或拟合。

**覆盖贡献为1.310–1.428×10⁻¹³ m³/s。在固定保存布居下，它相当于现有逐级供给的0.82–1.36倍，或全部已建模供给的1.09%–1.19%。** 这使 `1s4→2p5` 成为值得优先核实的供给缺项。上述比例不是已求得的751谱线增幅、误差或实际物理下界。

## 1. 为什么没有直接运行两种总平均

原表有31点，覆盖1.650–1000 eV；导出名义阈值为1.649 eV，原子能级差为1.64944538 eV。这三个字段保留各自含义，没有互相覆盖。

原 `average_ngfsrdw_maxwellian` 在发现首样本高于阈值时，先于两种政策的积分步骤拒绝该表。既有[研究计划](../../tasks/plan.md)要求不得补零或外推。本轮保持该规则，实际记录三个温度乘两种政策的六次拒绝。

因此，原定“两起始假设下的完整平均”没有被执行。新增的是隔离诊断：只对原表已经覆盖的区间积分。两种政策用于比较既有基线的供给尺度，**不表示为这张缺项表生成了两个不同的总系数**。

## 2. 方法、产物类型与边界

复用原表有效性校验及原子状态映射，核对同一 `lxcat-277a3e5d5e18d0ce`：下态1s4、J=1；上态2p5、J=0。原始文件、数组、阈值、生产积分器及34条已纳入逐级组合都保持原样。

对原表的分段线性插值，在第一至最后样本间计算：

```text
k_covered(T) = [2/√π] √(2e/m_e) T^(−3/2)
               × ∫(1.650到1000 eV) σ_table(E) E exp(−E/T) dE

E、T用eV，σ用m²，结果单位m³/s。
```

此处e用于eV与J转换。每段先缩放截面再积分，数值参数沿用既有积分器。没有插入阈值节点，也没有在覆盖区间外计算截面。

输出类型为 `covered_interval_diagnostic`，不生成生产 `PairedRate`，`eligible_for_temperature_rate_selection=false`。以下字段保持空值：

- `gap_contribution_m3_s`：名义阈值至首样本的贡献未知。
- `tail_contribution_m3_s`：最后样本以上的贡献未知。
- `total_rate_coefficient_m3_s`：总系数未确定。

缺口的Maxwell能量概率约1.744–2.063×10⁻⁴，但这**不是缺失速率的误差上界**：速率还要乘截面与速度。表尾以上的概率很小也不能独立给出尾部速率上界。积分器给出的误差仅是数值求积误差，原RDW截面的物理误差尚未评估。

## 3. 实际结果

同一覆盖贡献在两种基线政策间共享：

| Te（eV） | 覆盖贡献（m³/s） | 求积绝对误差估计（m³/s） |
|---:|---:|---:|
|2.25|1.3100799×10⁻¹³|1.45×10⁻²⁷|
|2.50|1.3736559×10⁻¹³|1.53×10⁻²⁷|
|2.75|1.4283217×10⁻¹³|1.59×10⁻²⁷|

用上一轮保存的 `ne·f_1s4` 将其换成固定布居流量，再与现有供给比较：

| 基线政策 | Te（eV） | 覆盖流量／现有逐级供给 | 覆盖流量／全部模型供给 |
|---|---:|---:|---:|
|zero_onset|2.25|0.9073倍|1.0861%|
|zero_onset|2.50|0.8570倍|1.1017%|
|zero_onset|2.75|0.8184倍|1.1218%|
|clipped_table|2.25|1.3570倍|1.1622%|
|clipped_table|2.50|1.2554倍|1.1761%|
|clipped_table|2.75|1.1770倍|1.1949%|

两条曲线不同是因为保存的1s4布居及参考供给不同，不是覆盖积分采用了两种阈值填补。

![覆盖贡献相对于保存供给](../../reports/m2_751_covered_rate_20261027_v0.1.0/covered-comparison.png)

它说明该通道在“已有截面插值、固定保存布居”的诊断中与现有逐级总供给同量级。加入真实通道后，正反过程、供体和上能级会耦合反馈；本轮没有求解这种反馈，不能把右列直接当作751强度变化。它也不证明原表截面是真值。

## 4. 产物与验证

- [覆盖诊断JSON](../../reports/m2_751_covered_rate_20261027_v0.1.0/covered.json) / [CSV](../../reports/m2_751_covered_rate_20261027_v0.1.0/covered.csv)：三个部分积分、概率诊断和未知字段。
- [六组比较JSON](../../reports/m2_751_covered_rate_20261027_v0.1.0/comparisons.json) / [CSV](../../reports/m2_751_covered_rate_20261027_v0.1.0/comparisons.csv)：固定布居比较，`feedback_solved=false`。
- [六次原平均器拒绝](../../reports/m2_751_covered_rate_20261027_v0.1.0/strict-rejections.json)：保留原准入行为。
- [输入快照](../../reports/m2_751_covered_rate_20261027_v0.1.0/request.snapshot.json)：状态、能区、31点元数据及不复制原数组声明。
- [manifest](../../reports/m2_751_covered_rate_20261027_v0.1.0/751-covered.manifest.json)：354来源、8输出，三次部分积分、零完整平均及零CR/光谱。
- [独立核验](../../reports/m2_751_covered_verification_20261027_v0.1.0/verification.json)：使用不完全伽马函数矩，对原线性段做解析积分，不调用新工作流积分函数。

执行目录为项目根；解释器为 `.venv-engineering-20261023/Scripts/python.exe -B -X utf8`。下列是实际参数，pytest/工作流使用根目录 `PYTHONPATH`，mypy使用 `MYPYPATH=src`：

```powershell
-m pytest tests/test_751_covered_rate.py tests/test_ngfsrdw_stepwise.py::test_average_rejects_missing_interval_tail_or_invalid_controls tests/test_ngfsrdw_stepwise.py::test_clipped_constant_sigma_matches_independent_maxwellian_integral tests/test_ngfsrdw_stepwise.py::test_zero_onset_changes_only_threshold_to_first_above_sample -q
-m ruff check workflows/build_m2_751_covered_rate.py tests/test_751_covered_rate.py reports/m2_751_covered_verification_20261027_v0.1.0/verify.py
-m ruff format --check workflows/build_m2_751_covered_rate.py tests/test_751_covered_rate.py reports/m2_751_covered_verification_20261027_v0.1.0/verify.py
-m mypy --follow-imports=silent --explicit-package-bases workflows/build_m2_751_covered_rate.py
workflows/build_m2_751_covered_rate.py reports/m2_751_covered_rate_20261027_v0.1.0
reports/m2_751_covered_verification_20261027_v0.1.0/verify.py
```

17项定向测试4.89秒通过，三文件Ruff/format、一工作流mypy通过。独立核验354来源/8输出、三个解析积分、六拒绝和六比较通过，最大积分相对差1.47×10⁻¹⁵；这是数值一致性，不是科学准确度。图已视觉检查。初始10项RED因模块未实现失败；本轮没有修改生产拒绝规则、门槛或测试忽略项。

未重算原34通道，不做完整新平均、CR、光谱、反向系数、拟合、全库或CI。没有生成批准决定或晋级输入，无commit/push。

## 5. 总体进度与下一步

现已把“可能重要的供给缺项”推进到实际覆盖区间积分，结果足以支持优先核实 `1s4→2p5`，同时保留未知总系数。

下一步应核实提供方的近阈值原始数据：名义阈值与网格是否经过舍入、1.649–1.650 eV是否有未导出样本、起始形状的物理依据和误差资料。取得合规起始数据后，再使用现有严格平均器、详细平衡及六基线CR对照。若只能提出新的起始模型，应先形成独立待审草案，不改写原表或悄悄调整门槛。本轮没有发送外部消息，也没有开始该检索或新模型。推荐Sol高推理。

# 非整数温度节点：可配置ne与β的单条件正演

2026-10-28 · [English](noninteger_node.en.md)

PN1–PN3补齐单条件入口：复用已保存的2.25/2.5/2.75 eV精确速率，按JSON配置ne与两个β，调用已有139过程装配、CR求解与通用仪器。五温度网页正演原本已经支持参数配置，保持原入口；本步新增非整数节点命令行，不重复构建物理模型或截面积分器。

## 使用

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.run_m2_noninteger_node configs/simulate/ar_i_noninteger_node_example_v0.1.0.json reports/<new-output>
```

将`<new-output>`换为不存在的输出目录。复制示例JSON为自己的请求文件，所有字段显式填写：

```json
{
  "schema_version": "1.0.0",
  "temperature_eV": 2.5,
  "electron_density_m3": 20000000000000000.0,
  "beta_1s4": 0.02,
  "beta_1s2": 0.1,
  "onset_policy": "zero_onset"
}
```

Te只接受2.25、2.5、2.75 eV，不插值；ne沿用原模拟范围10¹⁵–10¹⁷ m⁻³，β沿用[0,1]，政策为zero_onset/clipped_table。严格拒绝非有限值、越界值、未知字段与无对应速率的温度。ne数值使用m⁻³，β无量纲。β=0仍为数学边界，不代表求解了辐射输运。

源谱640–1200nm、探测器650–1100nm/8192像素、Gaussian FWHM0.1nm、曝光0.1s、nAr和视线长度继续复用已保存仪器/正演合同。本步不提供任意仪器参数编辑或随机噪声采样。原始来源继续标记unreviewed；这不是物理批准或实测精度。

## 本轮实际示例

Te2.5eV、ne2×10¹⁶ m⁻³、β=(0.02,0.1)、zero_onset成功运行，得到139过程、15态布居、29线和8192像素谱。1次CR、1次正演、0次新增速率平均。原固定条件为ne10¹⁶、β=(0.01,0.1)，直接读取已保存基线，不重复求解。

![参数化条件与保存基线](../../reports/m2_configured_node_20261028_v0.1.0/simulation.png)

峰值期望由794.2873变为1588.7739 counts/pixel；两个参数同时改变，所以这次峰值变化不能单独归因于ne或某个β。窄谱峰在全波段图中可能重叠，精确值以数组和表格为准。

独立逐过程核对确认108条电子碰撞率按ne倍率2精确变化、两条共振回落率分别按β倍率2/1变化、29条自发辐射率不变。由139条过程逐项重建的矩阵与导出矩阵完全相同；布居和为0.9999999999999999，29线按上能级布居比例核验的最大观测相对差2.7730×10⁻¹⁶。保存CR相对残差1.0483×10⁻²³、相对列守恒误差6.9935×10⁻¹⁷；这些数值是本次运算诊断，不是物理误差或新门槛。

[结果清单](../../reports/m2_configured_node_20261028_v0.1.0/configured-node.manifest.json)绑定307来源/10输出：请求快照、过程CSV、布居CSV、谱线CSV、矩阵/布居/源谱/像素NPZ、诊断JSON、PNG/SVG和双语结果。输出目录已存在时沿用原保护合同拒绝覆盖，失败记录保留failed，不晋级旧数据。

## 构建与验证

- `src/arspectwin/simulate/noninteger_node.py`定义配置与参数映射，调用原`select_rate_records`和`assemble_temperature_node`。
- `workflows/run_m2_noninteger_node.py`核对两个完成父产物，加载精确速率与源文件，保存单条件结果及原固定条件对照。
- 共振态ID从已核验2.5eV请求读取；相邻节点请求未重复存该标签，不在新代码中硬编码状态ID。

实际命令在项目根目录、同一隔离解释器下：

```text
-m pytest tests/test_noninteger_node.py tests/test_temperature_node.py -q --tb=short --basetemp .pytest-configured-node-final-20261028 -o cache_dir=.pytest-demo-cache-20261024
reports/m2_configured_node_evidence_20261028_v0.1.0/verify.py
```

21项测试4.51秒通过，三文件Ruff/format、两实现mypy通过。首次静态检查发现浮点Literal类型不合法和长行，改为严格float加精确温度校验后通过。独立核验307来源/10输出、全部过程率、矩阵、布居缩放与像素变化通过，PNG已查看。完整科学运行本轮只覆盖上述2.5eV/zero_onset实例；2.25/2.75及clipped_table的完整新运行未执行。配置传递的三温度覆盖不等于三温度正演均已运行。

[验证凭据](../../reports/m2_configured_node_evidence_20261028_v0.1.0/validation.json) · [原五温度入口](../m2/m2_simulation_demo.zh.md) · [演示流程](research_demo.zh.md)。本轮不修改网页默认模型，不运行全库/CI/安装态，不新增质量门槛或commit/push。

下一步沿同一入口做ne、β1s4、β1s2的少量单因素对照，复用原基线，区分各参数对幅度和谱形的影响；不开展大规模扫描。推荐Sol高推理。

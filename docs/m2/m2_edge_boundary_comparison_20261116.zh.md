# 十六态边缘参数接入与保存工况对照

[English](m2_edge_boundary_comparison_20261116.en.md) · [边缘通量输入](m2_wall_edge_flux_20261116.zh.md)

新增 `workflows.compare_m2_edge_boundary_v4`，将显式给出的边缘/体平均密度比和法向速度转换为壁面通量，经过原 `BoundaryCase` 校验，调用既有16态边界求解器。保持原始回收、闭合及参考密度合同；新入口是独立对照工作流，没有改写旧工作流或默认模型。

本次使用合成条件：比值0.4，常规/慢壁面速度分别500/250 m/s，体平均参考离子密度10¹⁶ m⁻³。由此得到2×10¹⁸/1×10¹⁸ m⁻²s⁻¹，恰好复现旧三组通量；两政策×三条件共6组。新装配矩阵和新求得布居均与保存的对应数组逐元素一致；这是转换与旧算例的等价检查，不是新的物理参数校准、输运验证或光谱预测。电子密度仍外给，密度比与速度未从具体放电推导。

最终运行（项目根目录，输出目录须不存在）：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.compare_m2_edge_boundary_v4 reports/m2_edge_boundary_comparison_20261116_v0.1.3 --ratio 0.4 --nominal-speed 500 --slow-speed 250
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_m2_edge_boundary.py tests/test_wall_edge_processes.py tests/test_wall_edge_flux.py tests/test_wall_boundary.py -q --tb=short --basetemp .pytest-edge-boundary-v4-20261116 -o cache_dir=.pytest-demo-cache-20261024
```

37项测试通过、6.33秒；工作流和测试Ruff/format、工作流mypy通过。最终[结果](../../reports/m2_edge_boundary_comparison_20261116_v0.1.3/edge-comparison.json)的内容摘要与523条来源重新核验通过；这次核验读取保存的比较结果，不是另一次独立矩阵求解。最终产物6次布居求解，0次速率平均和光谱传播。

开发过程中v0.1.0先生成后发现类型导入问题；v0.1.1类型修正后因组合命令未在Ruff导入排序失败时停止而生成；v0.1.2静态检查通过后，自审发现配置转换使用 `model_copy` 未重新执行原正通量约束。三份历史产物和相应版本源码保留，不作为最终入口。v0.1.3在生成前通过静态检查，改用 `BoundaryCase.model_validate` 保留原约束。四个版本各6次求解，本轮合计24次布居求解，0速率平均/光谱传播。未运行全库、CI、网页、实验验证或新光谱；不推断历史谱之外的响应。

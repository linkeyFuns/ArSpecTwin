# 边缘通量到壁面过程：一致的参考密度

[English](m2_wall_edge_processes_20261116.en.md) · [边缘通量输入](m2_wall_edge_flux_20261116.zh.md)

新增 `edge_wall_processes` 将 `EdgeFluxInput.to_wall_patch()` 和既有 `frozen_wall_processes` 串联，两个步骤共用输入中的体平均离子密度，避免调用者分别填写时形成不一致的通量/参考密度。仍需显式给出边缘/体平均密度比、法向速度、面积、体积、回收及支路。单 patch 线性频率为 `(area/volume) * edge_to_volume_ratio * outward_edge_speed_m_s`，适用于固定比值与速度的冻结近似。没有求解鞘层、离子输运、电子能量或准中性。

零体平均参考密度时，原有通量计算可返回零，但通量/密度线性化未定义，因此组合接口拒绝；零速度允许且产生零壁面过程率。错误状态/返回支路继续由原接口拒绝。多 patch 可由调用者分别构建并组装；本步不自动推断不同 patch 的速度或密度关系。

测试在项目根目录运行：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_wall_edge_processes.py tests/test_wall_edge_flux.py tests/test_wall_recycling.py tests/test_wall_boundary.py -q --tb=short --basetemp .pytest-wall-edge-process-final-20261116 -o cache_dir=.pytest-demo-cache-20261024
```

47项通过，5.82秒，覆盖原接口等价、密度缩放、零速度/零密度、错误支路及两态解析稳态；Ruff、格式检查和新增模块mypy通过。首次Ruff发现测试导入顺序不符，已修正。测试使用合成参数；尚未把新接口接入16态正式工作流，没有新科研光谱、实验验证、全库或CI测试。旧模型和冻结结果保持原样。

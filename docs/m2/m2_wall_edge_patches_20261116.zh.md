# 多表面边缘参数与壁面过程

[English](m2_wall_edge_patches_20261116.en.md) · [单表面接口](m2_wall_edge_processes_20261116.zh.md)

`edge_patch_processes` 接受多个 `EdgeFluxInput`，将各表面的边缘/体平均离子密度比、朝壁面法向速度、面积和回收支路交给原 `frozen_wall_processes`。所有表面必须使用完全相同的体平均离子参考密度；不允许空表面列表、重复标识或参考密度不一致。输入依旧显式指定；没有默认几何、Bohm速度或密度比。每个表面的回收和未返回损失沿用原账本，避免重复计算总离子损失。

单个 patch 的线性壁面频率是 $A_jh_j u_j/V$ ，合计 $\nu_w=\sum_j A_jh_j u_j/V$ ，其中 $h_j$ 是该表面的边缘密度相对同一体平均密度的比值。该关系冻结比值与速度，并不求解空间分布；一个面积平均 patch 也不表示已解析鞘边局部分布。真实装置各表面的比值、速度、面积、回收分支和参考密度应另行给出来源及适用条件。

合成解析例：圆柱半径0.1 m、长度0.2 m，两端面合并为一个轴向 patch。侧壁取 $h=0.4,u=500$ m/s；端面取 $h=0.2,u=250$ m/s；两者均100%回收到基态。体积及面积代入后侧壁4000 s⁻¹、端面500 s⁻¹，合计4500 s⁻¹。两态、基态电离频率2 s⁻¹、总核密度4502 m⁻³的合成稳态为基态4500、离子2 m⁻³。这是软件解析测试，不是装置或实验建议值。

项目根目录执行：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_wall_edge_patches.py tests/test_wall_edge_processes.py tests/test_wall_recycling.py -q --tb=short --basetemp .pytest-wall-edge-patches-20261116 -o cache_dir=.pytest-demo-cache-20261024
```

23项通过，2.28秒；新实现/测试Ruff、格式检查与实现mypy通过。验证包括面积权重、两态稳态、零速度、重复patch、空列表和密度不一致。尚未把多patch配置接入16态正式工作流，也没有新科学光谱、实验、全库或CI验证。旧结果和默认入口不变。

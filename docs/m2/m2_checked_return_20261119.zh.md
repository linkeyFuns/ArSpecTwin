# 返回比例对照的受检入口

新增 `workflows.run_m2_return_comparison`，在运行既有 16 态壁面返回光谱工作流前，核验保存基线的来源，并比较圆柱尺寸、参考离子密度、总核密度及侧壁/端面边缘比与速度共八项条件。任一字段缺失或不同均报错，避免把几何或边界条件变化误读为单独改变返回比例的结果。比较为精确数值相等，不自动匹配近似条件或生成新基线。原工作流仍可直接调用；它不执行此新增入口的条件检查。

在项目根目录复制 `configs/m2_excited_return_20261116.json` 为新文件，修改 `excited_fraction`（0 到 1）和所需有效的 `excited_state_id`，其余八项须与保存基线一致。运行：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.run_m2_return_comparison <配置文件> <尚不存在的输出目录>
```

输出含两种 onset 政策的布居、积分线辐亮度、像素期望和相对基线摘要。返回比例及壁面模型是用户假设；结果不是实测精度。原工作流生成的清单记录自身来源，但未单独记录该受检入口脚本，复现入口检查请参照本说明及代码。

实际端到端运行使用原 5% 配置，输出 [v0.1.0](../../reports/m2_checked_return_20261119_v0.1.0/manifest.json)，两政策各一次布居求解和光谱正演，无新速率平均；布居、线辐亮度和期望像素与原保存结果逐元素一致。项目根目录 `pytest tests/test_m2_return_comparison.py tests/test_m2_excited_return.py -q --tb=short -o cache_dir=.pytest-demo-cache-20261024`：5项通过，5.41秒；Ruff通过。测试覆盖八项不匹配及缺失字段，其他比例及不同有效激发态未端到端运行。

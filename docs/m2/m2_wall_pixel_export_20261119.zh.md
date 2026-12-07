# 壁面算例像素光谱导出

新增 `workflows.export_m2_wall_pixels`：给定已完成的多表面/激发态返回产物目录，导出两种 onset 政策的像素中心空气波长及期望线性计数 CSV。检查父产物来源及输出哈希、指定的 Te=2.5 eV 仪器请求快照绑定、支持工作流来源和两份声明数组；不重算光谱。范围是与该快照及所列工作流兼容的产物，并非任意实验数据或任意模型的通用转换器。来源记录可能包含继承的工作流条目，不能仅凭条目存在证明直接生产者。

项目根目录（目标目录须不存在）：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.export_m2_wall_pixels reports/m2_excited_return_20261116_v0.1.0 reports/m2_wall_pixels_5pct_20261119_v0.1.0
```

[5% 示例 CSV](../../reports/m2_wall_pixels_5pct_20261119_v0.1.0/expected_pixels.csv) 包含8192行，计数包含暗计数。两政策列与保存数组逐元素一致。相关6项测试通过（4.53秒），Ruff通过；测试覆盖快照绑定缺失和哈希变化、像素数组错误。没有新速率平均、布居求解或光谱正演；尚未验证其他非本族格式或运行实验数据。

**来源判断补充：**继承脚本条目不能确认未知产物的直接生产者；对已知历史结果请优先使用[已知清单入口](m2_known_wall_pixels_20261119.zh.md)。

# 自描述算例的像素光谱导出

`workflows.export_m2_described_pixels` 从自描述壁面返回算例直接读取保存的两条像素波长轴和期望计数。导出前检查清单及来源哈希、受支持的直接生产者、仪器快照绑定、波长介质、两政策数组，并要求两条保存波长轴与仪器请求计算的像素中心逐元素相同。受支持的是当前自描述生产工作流，旧格式和不同生产者不会自动接受；记录来源不是对执行过程的密码学证明。

项目根目录使用虚拟环境运行，输出目录须不存在：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.export_m2_described_pixels reports/m2_return_self_describing_3pct_20261119_v0.1.0 reports/m2_described_pixels_3pct_20261119_v0.1.0
```

[3% 示例 CSV](../../reports/m2_described_pixels_3pct_20261119_v0.1.0/expected_pixels.csv) 含8192个空气波长中心与两种政策期望线性计数（含暗计数）。独立回读核对，两列波长及计数与 NPZ 逐元素一致。7项测试通过（4.91秒），Ruff通过；测试包括缺失快照绑定、生产者/坐标不匹配、波长及计数异常。无新速率平均、布居求解或光谱正演；其他新算例和实验数据未测试。

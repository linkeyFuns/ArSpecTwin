# 自描述壁面返回算例

新增 `workflows.build_m2_return_self_describing`：在既有假想激发态返回模型中，先检查八项基线比较条件，再将每种政策光谱的实际仪器像素中心空气波长保存在各自 NPZ 的 `pixel_center_wavelength_nm`；清单明确记录直接生产者脚本、仪器请求快照、波长介质和坐标字段。仪器请求快照为上游原请求；每次实际计算会按所求中性密度更新总密度，但仪器配置不变。产物来源/输出仍由现有校验方式检查。

项目根目录运行（输出目录须不存在）：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.build_m2_return_self_describing configs/m2_excited_return_3pct_20261119.json reports/m2_return_self_describing_3pct_20261119_v0.1.0
```

[3% 假想算例清单](../../reports/m2_return_self_describing_3pct_20261119_v0.1.0/manifest.json)：2次布居求解、2次光谱正演、0次新速率平均；相对全基态返回的像素期望 L2 差为 2.51085% / 2.00988%，包含暗计数。数值仅对应当前合成条件。`checked_parent` 核验538条绑定/输出，独立确认直接脚本和仪器请求哈希及两政策8192个保存波长与仪器配置逐元素相等。既有基线检查和激发态返回测试5项通过（5.72秒），Ruff通过；未新增专门的自动化元数据测试，未验证实验准确性。此清单记录直接生产者，并非密码学证明软件运行过程；其他新结果不会自动采用该格式。

# M2 合成速率过程组敏感性排序

英文对应版：[`m2_rate_group_ranking.en.md`](m2_rate_group_ranking.en.md)。

## 目的与方法

单组[速率扰动检查](m2_rate_sensitivity.zh.md)证明了阶跃激发组的响应与消融开关一致。本步把相同检查应用到速率快照内的**每一个电子碰撞过程组**，从而判断合成软件模型的输出主要对哪一组输入敏感，而不是凭单个例子推断。每组均独立使用同一来源文件、`0.9×/1.0×/1.1×` 倍率和相同参数网格，完整重跑 CR、本征谱及仪器计数。

排序仅使用 `baseline` 变体的全部条件，分数为各条件**绝对对数弹性系数的中位数**，并同时报告最大值、成功/失败/饱和/无效信号数量。一个过程组只要有任一基线条件不可比，就标为 `incomplete`、不给名次；不会靠删除失败点提高分数。其他消融变体以及各倍率的所有原始尝试仍保存在逐组审计中。多个过程 ID 属于同一组时，它们按同一倍率一起扰动。

```powershell
arspec simulate rank-m2-rate-groups <重放配置.yaml> <网格配置.yaml> <原子快照.yaml> <拓扑.yaml> <速率快照.yaml> <仪器配置.yaml> <新的输出目录>
```

可用 `--baseline-variant-id`、`--low-factor`、`--high-factor` 改变对照变体和倍率。新目录含 `m2-rate-group-ranking.csv`、绑定输入及输出 SHA-256 的 `m2-rate-group-ranking.manifest.json`，以及每组单独编号的完整 JSON/CSV 审计。目录不可覆盖，写出前复核来源文件身份。

本地 test-only 结果位于 `reports/synthetic_m2_rate_group_ranking_v0.1.0/`。4 组在 27 个基线条件上均可比较；按中位绝对弹性排序依次为：`stepwise_4s_to_4p`（约 0.554）、`ground_to_4p`（约 0.0921）、`electron_relaxation`（约 0.0920）、`ground_to_4s`（约 0.0615）。这只是三能级合成夹具和指定数值网格的**软件敏感性排序**，并非实际氩等离子体过程优先级、速率误差或实验结论。

# M2 自定义窗口候选库与评分覆盖

[English](m2_window_library_20261124.en.md) · [前一轮 2.5 eV 留出比较](m2_window_holdout_20261124.zh.md)

750–850 nm 与 700–900 nm 两个空气波长窗口各有 1080 个候选。每个候选复用原库的 29 条线辐亮度，用前一轮保存的同窗响应基底组装每像素源计数率。候选标签与原库逐字节一致。模板单位为 counts/s，在拟合时应按曝光换算，并单独加已知暗计数。

评分覆盖复用原始谱线选择、±0.5 nm 半宽和最近谱线的像素中心规则。该规则在原 8192 像素轴上重现了原两线和十线掩码，随后用于两个新像素轴。逐线 CSV 记录波长边界、完整／截断／带外状态、实际像素数及首末像素中心。

| 空气波段 | 候选 × 像素 | 原两线覆盖 | 原十线覆盖 | 两线／十线定义内保留的像素 |
|---|---:|---|---|---:|
| 750–850 nm | 1080 × 1024 | 1 完整，1 截断 | 8 完整，1 截断，1 带外 | 19／89 |
| 700–900 nm | 1080 × 2048 | 2 完整 | 9 完整，1 带外 | 20／90 |

两个窗口均缺少 912.2967 nm 的评分区间。窄窗口的 750.3869 nm 区间从 749.8869 nm 起，低端被截断。产物用 `covered_two_line_mask` 和 `covered_ten_line_mask` 标记覆盖子集。完整性分别记录在清单中，原十线反演需要完整覆盖才能沿用同一评分定义。

回读通过了现有候选库校验器。两个输出的 2160 行模板经独立矩阵收缩复核，候选和像素轴一致，原留出比较中的 10 个候选计数也在两个窗口内重现。17 项相关测试、Ruff 和格式检查通过。新增单线传播、布居求解、速率平均、噪声和检索调用均为 0。

在项目根目录运行，指定尚不存在的输出目录。

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.build_m2_window_library reports/m2_holdout_window_750_850_20261124_v0.1.0 reports/m2_window_library_750_850_NEW
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.build_m2_window_library reports/m2_holdout_window_700_900_20261124_v0.1.0 reports/m2_window_library_700_900_NEW
```

[750–850 nm 清单](../../reports/m2_window_library_750_850_20261124_v0.1.0/full-library.manifest.json) · [750–850 nm 覆盖 CSV](../../reports/m2_window_library_750_850_20261124_v0.1.0/aperture-coverage.csv) · [700–900 nm 清单](../../reports/m2_window_library_700_900_20261124_v0.1.0/full-library.manifest.json) · [700–900 nm 覆盖 CSV](../../reports/m2_window_library_700_900_20261124_v0.1.0/aperture-coverage.csv)

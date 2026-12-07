# M2 合成全链像素谱预览

英文对应版：[`m2_forward_pair_preview.en.md`](m2_forward_pair_preview.en.md)。

`simulate preview-m2-forward` 只读取并校验已有的 M2 全链 JSON 报告，不重新求解 CR 或生成新的物理输入。它将相同条件下的 `baseline` 与 `no_stepwise_4s_to_4p` 配对，跳过失败或饱和的配对，并按**期望信号计数绝对差最大**的固定规则选一组。未入选条件及失败状态仍保留在源报告；输出清单记录可选及跳过配对的数量和跳过原因。

```powershell
arspec simulate preview-m2-forward reports/synthetic_m2_forward_replay_v0.1.0.json <新的输出目录>
```

输出为 `m2-forward-pair.png`、`m2-forward-pair.csv` 和 `m2-forward-pair.manifest.json`。上图显示两条逐像素线性期望计数谱，下图显示基线减去消融后的计数差；CSV 另存逐像素数字化计数和饱和掩码。清单绑定源报告的文件与内容 SHA-256、所选尝试编号及图/CSV 的 SHA-256。目录不可覆盖，源报告在写出前必须保持原文件身份。

本地示例位于 `reports/synthetic_m2_forward_pair_preview_v0.1.2/`：27 组配对均可选、无跳过；选中尝试 10/11，数值压力条件为 `E/N=1 Td`、`nₑ=1 m⁻³`、`nAr=1e20 m⁻³`。合成网络中关闭阶跃激发使总期望信号由约 `2.432e7` 降为 `3.719e6` 计数，降幅 `84.7%`。这是为了让软件消融效果在图中清晰可见而选择的**test-only 数值条件**；图中约 1000 nm 的单条测试线和 16 像素布局不代表实际氩 OES 波段、仪器标定或效应大小。真实氩谱预览仍应查看 M1 的 12 条 Ar I 候选线示例。

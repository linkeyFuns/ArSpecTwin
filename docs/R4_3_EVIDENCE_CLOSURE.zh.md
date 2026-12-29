# R4.3 氩正演证据核验

基线 `2edd7f6`，本地分支 `codex/r4-3-evidence-closure`。本轮保留默认
`crv12_306state`、四套冻结模型及原生产门槛。未进行实验标定或生产准入。

## 科学结论

| 证据 | 结果与边界 |
| --- | --- |
| 数值 | 本轮 CLI 与 API 在两个 McElroy45 工况的条件身份、观测身份、数据哈希、布居份额和求解状态一致。严格工况 1 eV、固定电子密度 10¹⁸ m⁻³ 的归一化矩阵残差约 7.28×10⁻²⁴，受限工况 1.5 eV、10¹⁷ m⁻³ 约 5.20×10⁻²²。数值通过不代表物理收敛。 |
| 截断 | 冻结 McElroy45 的原判据仍为 2/12，分别为 1 eV 固定电子密度 10¹⁸ m⁻³ 和 1 eV 准中性。受限工况未通过。连续温度 3.25 eV 实测为节点候选，未继承冻结截断结论。 |
| 来源 | 48 条历史回放记录与归档字节、注册模型、条件和源版本逐项匹配。历史记录提供比较结论，本轮未重算这 48 条。另对一条无回放记录的工况执行当前复算并通过归档比较。来源替换对照独立登记，不作为截断证据。 |
| 适用域 | 数值、数据覆盖、同源截断、来源敏感性、外部比较和综合状态分别输出。模型与条件不匹配的外部报告不计入；250 态闭合 Ar II 的 ColRadPy 数值对照不验证 560 态耦合模型。ADF11 属模型比较。 |
| 实验 | 未完成独立实验验证。未将上述数值或模型对照提升为实验真值。 |

## 本地复现

在项目根目录使用项目环境及已授权的本地资产。下列路径按本机资产位置替换，输出须为新文件。

```powershell
python -m scripts.r42_domain_atlas --matrix <matrix-root> --replay <replay-48.jsonl> --asset-root <asset-root> --out <new-atlas.json>
python -m scripts.r4_audit_model_sources --asset-root <asset-root> --source-rights <rights.json> --model-id crv12_306state --out <new-directory>
python -m pytest tests/test_r43_evidence_closure.py tests/test_r32_data_layers_and_external_verification.py tests/test_r4_source_rights_config.py tests/test_r4_model_source_audit.py -q
```

省略 `--replay` 时逐条重新求解。回放记录缺失或不通过时也重新求解，归档身份错误直接拒绝。
`--scan` 额外执行温度和密度扫描。外部报告可用 `--external-report` 逐份传入，
并用 `--external-source` 提供本地参考数据文件。仅匹配报告中明确声明的模型、
数据哈希、条件身份及参考文件哈希。历史回放文件本身属于本地执行记录，
其哈希不能独立证明执行环境或报告真实性。

## 本轮实测清单

- 已验证 48 条归档身份、数据和历史回放结论，另有 1 条当前复算通过。
- 已验证真实严格、受限及 3.25 eV 连续节点 CLI；严格和受限 API 与 CLI 关键字段一致。
- 已验证自定义来源许可配置的实际字节哈希；错哈希、错模型和错条件负例通过。
- 定向测试 15 项通过，Ruff 通过，mypy 572 个源文件通过。前端 lint、45 项测试和构建通过。
- 本地详细输出位于 `reports/r4-3-local/`。历史 142 项缺资产失败未重跑全库，
  独立实验、全量浏览器与全库回归未在本轮验证。前端依赖离线安装缺缓存，
  使用相同 lockfile 的已有本地依赖副本完成检查。

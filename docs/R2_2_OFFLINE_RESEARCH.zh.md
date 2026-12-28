# R2.2 连续温度与定向数据离线研究

R2 冻结主线为 `9055045`，R2.1 整改见 [PR #77](https://github.com/linkeyFuns/ArSpecTwin/pull/77)。本专项使用获准的 R2 模型资产。McElroy45 的历史同源截断为 2/12，来源替换对照为 0/12。McElroy250 仅用于固定电子密度下的 Ar II 内部对照。离网格结果只用于探索。生产模型依然使用原有 15 个冻结温度节点。

## 恢复并复算

按 [R2 恢复说明](./R2_FINAL_FREEZE.zh.md) 从获准归档恢复四个模型。`$assets` 使用恢复后的独立根，`$raw` 指向授权的原始 ADF04 文件。`$release` 需要包含同一版资产产生的严格固定电子密度、严格准中性、受限固定电子密度及 250 态内部对照 CLI 结果。每次使用新的 `$out`，所有输出保留在本地。

```powershell
$assets = 'D:/ArSpecTwin-assets/R2-9055045'
$raw = 'D:/approved-Ar-data/ar_ii_correct_bp_3.dat'
$release = 'reports/r2-release-9055045'
$out = 'reports/r2-2-new-run'
New-Item -ItemType Directory -Path $out | Out-Null
.venv/Scripts/python.exe -m scripts.r2_1_temperature_study --asset-root $assets --raw-adf04 $raw --output "$out/fixed-ne"
.venv/Scripts/python.exe -m scripts.r2_2_temperature_validation --asset-root $assets --raw-adf04 $raw --release-evidence $release --output "$out/mixed-knots"
.venv/Scripts/python.exe -m scripts.r2_2_evidence_index --evidence "$out/fixed-ne" --output "$out/fixed-ne-index.json"
.venv/Scripts/python.exe -m scripts.r2_2_evidence_index --evidence "$out/mixed-knots" --output "$out/mixed-knots-index.json"
.venv/Scripts/python.exe -m scripts.r2_2_parameter_scan --asset-root $assets --output "$out/scan"
.venv/Scripts/python.exe -m scripts.r2_1_gap_inventory --asset-root $assets --raw-adf04 $raw --release-evidence $release --output "$out/gaps.json" --sensitivity
.venv/Scripts/python.exe -m scripts.r2_2_fac_inventory --asset-root $assets --raw-adf04 $raw --output "$out/fac.json"
```

FAC 核查默认读取工作区既有的 AKD-68 dense 及 M8 T03 `.lev`、`.cir` 文件。可用 `--dense-prefix`、`--t03-prefix` 传入无扩展名的获准源文件路径。在独立的 FAC/pFAC 环境和全新输出目录内，用 `python /path/to/scripts/fac_inputs/crv13_m8_ar2_t03_ci.py ce` 可复算现有 T03 的窄范围探针。源配置与模型态对齐需独立核验，运行成功本身只验证该输入的理论计算可重放。

## 按证据解释结果

- 原始节点留一检验只拟合保留的源节点。混合节点检验还从保留数据重建 15 个装配节点后再拟合，排除派生节点中的留出值。分位数同时报告无权重结果、参考工况双向总通量加权，以及指定谱线上能级的直接馈入加权。后者只度量直接激发，级联与布居反馈由独立的全模型光谱求解对照评价。
- 三种方法从同一有效碰撞强度（effective collision strength）重建 Maxwellian 正逆速率。源能隙、简并度和单位换算见 [R2.1 方法说明](./R2_1_RESEARCH_WORKFLOW.zh.md)。检查包括所有冻结节点速率、独立标量式、离网格详细平衡、混合节点两侧连续性及实际模型计算。1–4.5 eV 是离线速率测试范围，物理适用域另有独立的工况证据。
- 三模型扫描的电子温度为 1、1.5、2 eV，电子密度为 1e16、1e17、1e18 m⁻³，固定总氩密度为 1e18 m⁻³。完整真空源谱和 0.2、1.0 nm 虚拟仪器结果共 54 份。索引记录模型、输入、观测身份、数值验收、适用域、失败指标和输出 SHA-256。0.2 nm 线宽在 900 nm 全谱的 4096 个仪器像素上采样不足。分析细线形状应使用已验证的窄窗口算例。
- FAC 缺块保留为缺少计算输出。T03 可计算候选仍有约 5.1742 eV 源态能量偏差。其余候选仅以相同角动量或邻近能量匹配仍不充分。205 个新态按代表工况的内部布居与出射贡献排序。7 对等能碰撞可从源表得到非零成对系数，现有正能隙准入仍将它们排除。以上记录和正式模型验收分别保存。

## 连续温度集成提案

负责人已选择保留离线研究。线性对数温度可作为后续离线对照，三种方法的优势随权重及工况而变。独立的冻结与连续评估身份应包含模型及原始表哈希、映射和有效碰撞强度构造版本、插值策略和完整输入。观测身份再绑定仪器及网格配置。

若未来获批，先在共享速率求值器中接入显式、版本化的成对系数策略，使用经验证的源态、原始温度网格和装配节点，精确节点取冻结值。域外温度统一拒绝。新候选需独立绑定科学适用域和验收结果，CLI、API 与既有工作台共享同一求解入口。现用默认、准入和生产求值沿用原版本。

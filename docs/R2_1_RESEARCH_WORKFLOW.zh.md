# ArSpecTwin R2.1 科研使用与连续温度复验

起点是 `main@9055045`。R2.1 的脚本是离线科研入口。模型注册表、共用速率求值器、默认 CR v1.2、现有门槛与准入状态均沿用 R2。R2 主线及本地交付记录见 [冻结边界](./R2_FINAL_FREEZE.zh.md) 和 [主线 CI](https://github.com/linkeyFuns/ArSpecTwin/actions/runs/52120355269)。

## 复现实算

从 [R2 恢复命令](./R2_FINAL_FREEZE.zh.md) 使用获准的本地 bundle 恢复四个模型。下列 PowerShell 命令中的路径应指向恢复后的独立资产根、获准原始 ADF04 文件和 R2 工作台实跑记录。每次选择新的报告目录。

```powershell
$assets = 'D:/ArSpecTwin-assets/R2-9055045'
$raw = 'D:/approved-Ar-data/ar_ii_correct_bp_3.dat'
$releaseEvidence = 'reports/r2-release-9055045'
$out = 'reports/r2-1-new-run'
New-Item -ItemType Directory -Path $out | Out-Null
.venv/Scripts/python.exe -m scripts.r2_1_temperature_study --asset-root $assets --raw-adf04 $raw --output "$out/temperature"
.venv/Scripts/python.exe -m scripts.r2_1_research_examples --asset-root $assets --output "$out/examples"
.venv/Scripts/python.exe -m scripts.r2_1_gap_inventory --asset-root $assets --raw-adf04 $raw --release-evidence $releaseEvidence --output "$out/gaps.json" --sensitivity
```

模型与原始源的身份按仓库许可清单核验。实验结果与原始数据保存在本地。模型比较输出包含计算参数、模型与观测标识、计时、完整谱线、布居、源谱和虚拟仪器数据。峰值内存指每个模型独立 Python 进程的峰值驻留量，时间分为读入校验、求解及诊断、合成与仪器响应。采用仓库 150 mm 图稿规范。

## 温度方法的科学口径

对称型 ADF04 ITYP=3 表给出 Maxwellian 有效碰撞强度（effective collision strength）。温度原表以 K 给出，求解温度以 eV 给出。正逆碰撞率共用 $\Upsilon$ 、源能隙和态简并度。系数 `8.629e-6` 适用于 K 与 cm³/s，转 SI 时乘 `1e-6`。McElroy45 的碰撞能隙沿用 ADF04 源能级，发射仍保留原光谱能级。高能极限字段未用于曲线外推。 [ADAS 数据格式](https://open.adas.ac.uk/adf04) · [ADAS 转换公式](https://www.adas.ac.uk/notes/adas_c24-01.pdf) · [McElroy 2024](https://doi.org/10.1016/j.jqsrt.2024.109080)

三种候选分别在线性温度轴、对数温度轴做线性插值，以及在对数温度与对数强度上作分段三次 Hermite 保形插值（PCHIP）。正强度上取对数可保持正性，保形方法限制过冲。计算区间为 1–4.5 eV。候选共用原始 ADF04 节点及 R2 冻结装配节点，正逆速率在同一查询温度同步重建，精确表节点直接复用冻结系数。原始节点留一测试只用其余原始节点训练，排除由保留节点推得的装配值，从而避免数据泄漏。留一误差是对表数据的内部预测误差。 [SciPy 保形插值](https://docs.scipy.org/doc/scipy/reference/generated/scipy.interpolate.PchipInterpolator.html)

离网格谱只在研究脚本进程内计算，并带独立方法标识。此前的同源截断、来源替换和本轮插值敏感性分别使用各自的证据。模型间差异为理论对照。仪器响应为无标定的预期计数，归一化谱形总变差只描述模拟信号的形状差异。

## 缺口与交付边界

9 态现有非零电离及逆三体复合用于成对敏感性试验。14 个缺失 FAC 分支保留缺块身份，按母态已有通量做优先排序。250 态中的 205 新态按内部对照布居和出射贡献登记。7 对等能碰撞以原始强度估算未反馈布居的一向和净混合通量，保留实际准入限制。低布居或小通量用于优先级判断，缺失通道及未模拟的布居反馈仍开放。

所有原型输出为理论研究。生产求值仍实行离散节点限制。负责人如需采用连续温度方法，应在具体科研工况下审查候选方案和数据适用域。

## R2.2 结果身份与本地证据

离线原型的条件身份绑定模型数据、原始源哈希、成对过程、插值方法与求解版本。观测身份另外绑定完整观测输入。离网格结果仅用于探索，其警告明确说明生产模型仍使用冻结节点。

缺口排序入口重新求解并逐态核验所声明的三种 McElroy45 工况与 250 态内部对照。完整输出保存在获准本地目录。可使用下列命令生成参数、质量状态和文件 SHA-256 索引：

```powershell
.venv/Scripts/python.exe -m scripts.r2_2_evidence_index --evidence reports/r2-2/temperature --output reports/r2-2-temperature-index.json
```

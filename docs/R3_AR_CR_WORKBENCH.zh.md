# R3.0 氩碰撞辐射科研工作台

基线为 `main@7741d07`。现有注册表标识模型并绑定数据哈希。Python 和 CLI 调用 `run_cr_research_spectrum`，Web API 将同一个服务接入「虚拟实验 → 合成耦合 CR → 登记模型的氩理论光谱」。该服务使用统一的原子动力学求解器计算布居，按跃迁合成真空源谱，再经虚拟仪器响应和像素积分得到期望计数。

## 本机启动

使用 [README 的运行说明](../README.md) 恢复获准的数据 bundle。配置显式资产根后，模型目录会显示资产哈希、可用性、模型角色、能级和过程数、来源、适用域证据和已知缺口。

```powershell
$assets = 'D:/ArSpecTwin-assets/restored'
.venv/Scripts/arspec.exe cr-models --asset-root $assets
npm --prefix frontend ci
npm --prefix frontend run build
$env:ARSPECTWIN_CR_ASSET_ROOT = $assets
.venv/Scripts/arspec-web.exe --host 127.0.0.1 --port 8000
```

打开 `http://127.0.0.1:8000`，选择 McElroy45 560 态模型，设定 1 eV、固定电子密度 1e18 m⁻³、总氩密度 1e18 m⁻³、光程 0.075 m、690–711 nm、仪器线宽 0.2 nm 和 768 像素。点击「计算理论光谱」。结果显示数值验收与物理适用域，可按能级 ID 查询布居，下载含输入、模型身份、来源、质量及完整数据的 JSON，或分别下载四种 CSV。CSV 文件名含观测身份前缀，可与对应 JSON 配对。「停止等待」中断浏览器请求，服务器上已开始的计算可继续至完成。

## 证据与适用范围

| 分类 | 模型中的记录 |
| --- | --- |
| 经核验的文献或数据库数据 | McElroy ADF04 和 NIST 优先辐射数据按来源版本和本地哈希追溯。 |
| 经核验的理论数据 | 已装配的 FAC 理论过程按模型清单和溯源表追溯。 |
| 有物理依据的近似 | 部分复合和高态处理沿用各模型来源说明中的近似，影响随模型和工况而异。 |
| 探索性假设 | 虚拟平坦响应的仪器期望计数采用假设曝光与转换系数。离网格研究路径保持独立的求值器版本和观测身份。 |
| 缺失数据 | 9 态专用电离、14 个 FAC 分支、7 对等能碰撞与 205 个内部对照新增态的跨价态过程保留缺口说明。既有冻结占位和备选数据应按原来源解释。 |

适用域以每个模型及工况的独立证据判定。McElroy45 历史 12/12 数值通过，2/12 同源截断通过，来源替换 0/12。当前 McElroy 正式工作台入口使用冻结温度节点。连续温度离线结果只用于探索，正式接入待物理算法审批。理论谱使用辐亮度单位，虚拟探测器输出为未标定的期望计数。工作台光谱缩略图各自缩放以便查看形态，定量比较使用导出的原始数组。

## 复算命令

```powershell
$out = 'reports/r3-ar-cr-replay'
New-Item -ItemType Directory -Path $out
$model = 'crv13_mcelroy45_explicit_560'
.venv/Scripts/arspec.exe cr-research --model-id $model --asset-root $assets --mode fixed_ne --te 1 --ne 1e18 --min-nm 690 --max-nm 711 --los-m 0.075 --pixel-count 768 --out "$out/strict-cli.json"
.venv/Scripts/arspec.exe cr-research --model-id $model --asset-root $assets --mode fixed_ne --te 1.5 --ne 1e17 --out "$out/restricted-cli.json"
.venv/Scripts/arspec.exe cr-research --model-id crv13_mcelroy250_internal_ar2 --asset-root $assets --mode fixed_ne --te 1.5 --ne 1e17 --total 3e17 --out "$out/internal-cli.json"
.venv/Scripts/python.exe -m scripts.r2_2_offgrid_scan --asset-root $assets --mode quasineutral --temperature 1.4 --output "$out/exploratory"
.venv/Scripts/python.exe -m scripts.r3_ar_cr_study --asset-root $assets --strict-cli "$out/strict-cli.json" --scan-index reports/r2-2-research-9055045/scan/scan-index.json --output "$out/study"
$env:ARSPECTWIN_R3_STRICT_CLI_RESULT = (Resolve-Path "$out/strict-cli.json").Path
$env:ARSPECTWIN_R3_QUASI_RESULT = (Resolve-Path "$out/study/quasineutral.json").Path
$env:ARSPECTWIN_R2_CLI_RESULT = (Resolve-Path "$out/restricted-cli.json").Path
$env:ARSPECTWIN_R2_INTERNAL_CLI_RESULT = (Resolve-Path "$out/internal-cli.json").Path
npm --prefix frontend run test:e2e
```

如需重建绘图使用的 R2.2 参数扫描索引，运行 [离线流程中的参数扫描命令](R2_2_OFFLINE_RESEARCH.zh.md)。研究脚本核对四套恢复模型，生成窄带固定电子密度与准中性结果，并比较 768 和 1536 像素的积分。图稿中的温度、密度和数据来源对照复用有哈希记录的实际 R2.2 结果，仪器和窄带源谱来自本轮实算。

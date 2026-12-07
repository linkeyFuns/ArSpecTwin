# M1 最新冻结模型预测与光谱浏览入口

更新：2026-10-05。[English version](m1_prediction_browser.en.md)。

## 1. 本步完成了什么

第109步把扩充模拟数据上训练的六个模型接到一个可操作的本地页面。用户可以选择
数据划分、仪器、保存观测和模型，同时查看原生像素谱图、六参数输出及预测资格。
这不是再次训练或重复上一轮诊断：默认页面直接读第107步结果，只有点击“执行单条预测”
才对选定观测调用一次冻结模型。每次接受的请求另存独立回执，不覆盖模拟、特征或模型。

| 内容 | 当前范围 |
|---|---|
| 保存观测 | 192条，全部保留；96条含噪资格观测、96条无噪参考 |
| 工况 | 29个物理组；保持原 train／validation／test 划分 |
| 仪器 | sampling-4096、resolution-2048、narrow-8192 |
| 模型 | 共同、局部、共同＋局部特征，各有无仪器交互／有仪器交互两支 |
| 特征维数 | 30、60、90；使用已有特征，不重新投影 |
| 来源 | 启动时冻结400项文件绑定，请求前后检查内容哈希 |
| 服务 | 仅监听127.0.0.1；不上传数据，不接收任意文件路径 |

```mermaid
flowchart LR
    A[保存原生光谱<br/>轴／计数／sigma／掩码] --> V[谱图浏览]
    B[第106步保存特征<br/>30／60／90维 counts/s] --> I[单观测输入契约]
    C[第107步六个冻结模型] --> P[一次模型预测]
    I --> P
    D[第107步保存预测与状态] --> T[默认六参数表]
    P --> R[独立请求回执]
    R --> T
    V --> U[本地中英文页面]
    T --> U
```

原生谱图展示仪器积分计数，横轴从保存的米单位轴转换为nm，标明air／vacuum。
绘图跳过不可用像素，但完整计数、sigma和掩码仍由API返回；不插值、不平滑、不重采样。

## 2. 如何启动和使用

在项目目录的PowerShell中运行：

```powershell
.\Start-ArSpecTwin-Predictions.ps1
# 换端口时：
.\Start-ArSpecTwin-Predictions.ps1 -Port 8770
```

等待终端报告ready URL后，打开 `http://127.0.0.1:8768/`。默认显示第一条含噪资格观测。
启动脚本每次建立新的会话目录；不能用本步已经完成的检查目录再次启动。
若本机脚本执行策略限制.ps1，可直接运行下面的Python入口，无需修改系统策略：

```powershell
# reports/my_prediction_session 必须是尚不存在的新目录。
.venv/Scripts/python -X utf8 -m workflows.serve_frozen_predictions serve configs/learn/ar_i_m1_prediction_browser_v0.1.0.yaml reports/my_prediction_session --port 8768
# 不开页面，只计算指定保存观测；同样使用新的输出目录。
.venv/Scripts/python -X utf8 -m workflows.serve_frozen_predictions predict configs/learn/ar_i_m1_prediction_browser_v0.1.0.yaml reports/my_single_prediction --row 1 --model common_plus_local__bands_only
```

操作顺序：选择仪器与数据划分 → 选择观测 → 选择模型 → 查看保存结果 → 按需执行单条预测。
“保存结果”与“本次单条预测”有不同标记；后者显示回执ID。无噪参考仍能看谱图和状态，
但其六参数为空，预测按钮禁用。用户可下载当前观测与结果的JSON；本步实际检查没有
点击下载按钮，因此不声称完成了浏览器下载端到端测试。

服务停止后，回执仍保留。再次使用时运行启动脚本，得到新会话，不会自动恢复或重试旧请求。
CLI提供Ctrl+C停止入口。本步临时测试守卫服务的Ctrl+C未使进程退出，收尾时经端口与
进程身份确认后只终止了该测试监听进程；没有删除文件，也没有改动其他服务。

## 3. 六参数与单位

| 参数 | SI单位 | 页面解释 |
|---|---|---|
| excitation_temperature_K | K | 激发温度，不是电子温度 |
| total_upper_column_density_m2 | m^-2 | 所建模上能级总柱密度；历史字段m2不是面积单位 |
| intrinsic_gaussian_sigma_m | m | 本征高斯标准差；辅助显示pm，不是仪器FWHM |
| source_background_amplitude_W_m2_sr_m | W m^-2 sr^-1 m^-1 | 模型定义的源背景幅度 |
| response_tilt_fraction | 1 | 模型定义的响应倾斜系数 |
| background_slope_fraction | 1 | 模型定义的背景斜率系数 |

输出未裁剪，非物理估计仍保存并标记。页面不提供后验区间或实验准确率。
三仪器均属于训练见过的名义仪器；不能据有仪器交互分支推断已经适用于任意光谱仪。

## 4. 预测边界与后续数据接口

[模型加载与预测实现](../../src/arspectwin/learn/m1_frozen_predictor.py)使用已有
`GroupedRidgeModel`的CPU计算，加载保存的权重与train统计，不重新拟合归一化。
只读取NPZ中白名单的观测特征、曝光、仪器元数据、行身份、资格及保存预测。
`targets_SI`、原生真值、期望光谱和消融数组不读入预测；训练manifest中的历史指标
也不作为模型输入或页面准确率。没有使用物理反演估计作输入。

公开的 `FeatureObservation` 只接受：

- 观测ID、协议版本与 `feature_contract_sha256`；
- 精确有序的特征名、`rate_counts_s`、`counts/s`及原计数定义；
- 曝光秒数、四个名义仪器元数据（米）、仪器ID／配置哈希、波长介质；
- 显式资格布尔值与原因。

额外的真值字段被拒绝。速率已经是counts/s，预测不再除以曝光。特征名、顺序、单位、
维数、协议哈希和名义仪器身份不匹配时返回明确失败状态；不猜测特征对应关系，不插补。

```python
from arspectwin.learn.m1_frozen_predictor import FrozenFeaturePredictors, FeatureObservation

models = FrozenFeaturePredictors("reports/m1_intake_ridge_20261005_v0.1.0")
arm = "common_plus_local__bands_only"
observation = models.observation(1, arm)  # 当前保存特征适配器；不含标签
result = models.predict_features(arm, observation)  # 前后检查来源
# 后续外部适配器可生成 FeatureObservation；必须遵循 models.contracts[arm]。
```

这是有序特征接口，不是任意原始CSV光谱导入器。后续原生观测适配器应完成波长介质、
计数定义、曝光、像素掩码、共同／局部投影及校准来源检查，再生成该结构。协议哈希只能
验证所声明的接口一致性，不能自行证明调用方的光谱或校准是物理正确的。

曝光或某些特征超出train最小／最大范围时给出提示。范围只用于提示，不做自动剪裁，
不生成新统计变换，也不把“范围内”解释为模型可靠或“范围外”解释为确定失败。
存在实验标定误差、不同物种或未建模过程时，这类简单范围检查不能替代模型适用性判断。

## 5. 保存与安全规则

每个新会话生成 `browser.inputs.json`、页面资产和 `requests/<回执ID>.json`。
接受的预测请求无论成功、无资格或异常都有回执；来源变更或非法观测ID导致的失败也保留。
不合法JSON／含真值额外字段的请求在HTTP400阶段拒绝，不登记为已接受的光谱样本。
浏览不写科学结果；旧训练、特征和原生数据目录禁止作为会话输出。

| HTTP接口 | 行为 |
|---|---|
| GET /api/catalog | 返回全部192行与六模型库存；无预测 |
| GET /api/observation?index=…&model=… | 指定原生谱图及保存输出；无预测 |
| POST /api/predict | 仅接受row_index和model_id，执行一个模型并保存回执 |

Host与Origin限制在本机监听地址，JSON请求大小不超过8192字节，未知路由拒绝，
没有任意文件下载接口。数据来源变化时前端清空旧结果并禁用操作；快速切换时晚到的响应
不会替换当前选择。不要把该开发服务对外暴露，当前没有多用户认证或任务队列。

## 6. 已执行检查与明确边界

40项Python测试在7.64s通过：25项新预测／来源／回执／HTTP契约及15项既有CPU数值测试。
另有3项Node前端测试通过，覆盖只读浏览、显式预测、过期响应隔离和来源失败清屏。
Ruff检查6文件、严格Mypy检查4源文件通过；未运行全仓库测试。

实际来源400项保持不变。三仪器×六模型的18次单条计算与第107步CPU保存输出比较，
最大 `abs(本次−保存)/原train目标标准差` 为 **1.82898e-15**，限值 **1e-10**。
这证明接口数值一致性，不是物理精度验证，也不是再次计算原参考结果。
准入、只读浏览、18次一致性计算及一次无资格请求的守卫检查点记录了零新正演、训练、
反演、特征投影和禁止标签／期望读取。检查点形成耗时50.4073s，不含后续UI与文档。

随后页面实际点击一次预测并显示六参数，回执单独保存；最终共20个接受请求，
其中19次模型计算、1个无资格请求。中英文谱图／表格已查看；无资格行六空值与禁用按钮
已确认。临时服务收尾定向终止后终端退出码为1；最后实时守卫计数未写出，不把初始
检查点中的UI零计数冒充最终总计，最终19次来自独立回执库存。

[实际检查点](../../reports/m1_prediction_browser_evidence_20261005_v0.1.0/execution-receipt.json) /
[最终请求库存](../../reports/m1_prediction_browser_evidence_20261005_v0.1.0/final-receipt-inventory.json) /
[软件及页面检查](../../reports/m1_prediction_browser_evidence_20261005_v0.1.0/software-checks.json)。

当前一个显示细节：语言切换后，“全部”选项文字沿用启动语言；用 `?lang=en` 打开可
初始化英文选项。状态码和来源ID按机器字段展示，不翻译其内容。没有新引入物理数据或第三方代码。

## 7. 项目位置与下一步

模拟—特征—学习—物理恢复—联合诊断主线已有保存结果；本步让最新学习链可以实际选择、
浏览和预测。下一步做统一平台导航与入口衔接，使模拟工作台、最新预测浏览和同观测诊断
能从一个入口访问，并明确模型版本／结果来源；保持历史包只读，不再重训本轮六模型。

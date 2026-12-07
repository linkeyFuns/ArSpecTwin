# 保存模拟结果的多曝光检索闭环

[English](m2_demo_retrieval.en.md) · 2026-10-25 · Q1–Q3

保存模拟任务现在可以通过独立命令进入原有多曝光检索器，输出温度排序、格点参数、跨帧共享亮度和逐像素残差。本轮没有重算正演、CR、速率平均或随机噪声，也没有改动旧冻结模块。现有统一平台页面保持运行；本入口目前为CLI，尚未增加页面按钮。

```mermaid
flowchart LR
    A[已保存模拟任务] --> B[核验完成状态、来源与输出哈希]
    B --> C[只提取ADC、曝光和像素坐标]
    L[1080候选计数率库] --> D[固定谱请求与像素网格核对]
    C --> D
    W[库绑定的十线窗口] --> E[观测掩码与固定观测权重]
    D --> E
    E --> F[每候选拟合一个跨帧共享亮度]
    F --> G[全部SSE排序及每Te最低分]
    G --> H[参数、拟合谱与残差保存]
    G --> I[排序后查阅合成配置来源]
```

## 输入合同与使用方式

项目根目录，使用现有隔离环境：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.retrieve_m2_simulation_demo reports/m2_platform_ui_20261024_v0.1.1/m2-simulation/job-5591806c90634336/result reports/你的新输出目录
```

可用`--library`、`--apertures`指定其他符合合同的来源。要求完成且完整的模拟manifest和候选库manifest；窗口文件必须已在库来源绑定中登记。输出必须为新独立目录，禁止覆盖、写入冻结目录和链接路径。失败保留状态，修复后换新输出目录，不重签旧结果。

新适配器`arspectwin.infer.m2_demo_observations.extract_observed_frames`只读取`noisy_ADC_counts`、`exposures_s`、`pixel_centers_m`。返回独立只读数组，可传显式布尔有效掩码；原输入不变。拒绝非有限/负计数、非正曝光、帧形状不符及坐标不完全一致。模拟期望谱、布居、真值、名义饱和掩码不作为输入。

保存任务和候选库的固定`PopulationSpectrumRequest`须相同，仅忽略仪器配置中的名义`exposure_s`：实际每帧曝光始终显式提供。没有插值、重采样、自动仪器标定或跨模型兼容推断。

原`rank_multiexposure_counts`保持不变：十线固定窗口内按观测排除饱和及坏像素；暗计数按各曝光计算，保留去暗后的负值。权重方差为观测计数、读出噪声和ADC量化项之和。每候选只拟合一个非负、受有效像素满阱余量约束的亮度，跨曝光共享；所有候选使用同一掩码和权重。加权SSE是该固定权重拟合分数，不是概率或低计数精确似然。

## 本轮结果

复用两帧0.02/0.2 s、每帧8192像素，十线窗口183独立像素、366个有效测量。一次检索1080候选，工作流记录耗时6.231秒；未训练模型、未连续优化。

| 温度排序 | Te / eV | 本温度最小加权SSE |
|---:|---:|---:|
| 1 | 3 | 252.2343112 |
| 2 | 2 | 1094.5446939 |
| 3 | 4 | 1492.7714673 |
| 4 | 1 | 3453.6443344 |
| 5 | 5 | 3985.1488756 |

首位`sample-815`：clipped_table，ne=1e16 m^-3，β1s4=0.01，β1s2=1.0，共享亮度2.041276518，未触及亮度饱和上限。**排序结束后的配置核对**：原合成Te=3 eV、ne=2e16 m^-3、β=0.01/0.1。温度首位一致，密度和第二个β未恢复；不能将谱形相近或较小SSE解释为参数唯一性或实验精度。当前是一个保存的噪声实现，不能据此统计识别准确率。Te仍限于1/2/3/4/5 eV，库含数学零β边界；本轮未重新评估原物理来源的不确定性。

![两帧观测、所选模板及标准化残差](../../reports/m2_demo_retrieval_20261025_v0.1.0/retrieval.png)

左图展示全像素观测与所选模板，右图只展示参与评分的十线窗口残差。窗口之外的拟合曲线仅供查看，未被本轮评分约束。残差除以观测导出的标准差，不能当作模型正确性的独立证明。

结果目录：[双语结果](../../reports/m2_demo_retrieval_20261025_v0.1.0/results.zh.md)、[参数](../../reports/m2_demo_retrieval_20261025_v0.1.0/parameters.json)、[全部排序](../../reports/m2_demo_retrieval_20261025_v0.1.0/candidate-rankings.csv)、[数组](../../reports/m2_demo_retrieval_20261025_v0.1.0/retrieval.npz)。manifest绑定279来源和9输出；`synthetic_reference_after_ranking`保存配置文件身份，配置值的对比仅在评分完成后进行。

## 验证与边界

实际命令均在项目根运行，前缀为上面的Python命令：

- `-m pytest tests/test_m2_demo_observations.py tests/test_multiexposure_library.py -q --tb=short --basetemp .pytest-m2-bridge-final2-20261025 -o cache_dir=.pytest-demo-cache-20261024`：18项通过，11.36秒。覆盖只读/非观测字段毒化、合同失败、原排序等价、库输出/父来源篡改、旧目录保护与解析前路径检查。前一轮17通过1失败，原因是测试预期异常类型错误；按原接口改为`FileExistsError`，未削弱拒绝行为。
- `-m ruff check`及`-m ruff format --check`：新适配器、workflow和测试3文件通过。
- `-m mypy src/arspectwin/infer/m2_demo_observations.py workflows/retrieve_m2_simulation_demo.py`：2模块通过。
- 实际CLI使用上述保存job，输出`reports/m2_demo_retrieval_20261025_v0.1.0`，退出0。
- `reports/m2_demo_retrieval_evidence_20261025_v0.1.0/verify.py`：独立代数重算全部1080个亮度及分数，精确复现排序、5个温度最低分、所选预测/残差/掩码/标准差/SSE；3观测数组与原文件相同，279来源及9输出哈希通过。证据见[verification.json](../../reports/m2_demo_retrieval_evidence_20261025_v0.1.0/verification.json)。PNG已实际查看，坐标、两曝光及窗口间断可辨。

自审：旧排序算法及科学来源未改，观测与真值分开，输出不可覆盖，来源前后核对；没有新增门槛。未运行全库/CI/安装态/新页面测试。CLI尚未暴露自定义有效掩码，Python适配器已预留接口。下一步R1–R3将本入口接到现有模拟任务页面：选择已完成任务、异步调用独立检索命令、展示参数/残差和下载；沿用来源与写入保护，不重新计算正演。推荐Sol，高推理。未commit/push。

既有automation-4已通过工具更新Q完成/R续接检查点，保留原线程、ACTIVE及北京时间23:00–08:00每小时日程；未来唤醒是否实际执行尚未验证。[命令与自动化凭据](../../reports/m2_demo_retrieval_evidence_20261025_v0.1.0/validation.json)。独立核验脚本首次补跑Ruff发现输出语句过长，已仅换行修正，不涉及计算逻辑。

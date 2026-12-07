# Batch simulation configurations

The enforced dataset tiers are:

| Tier | Sample count | Intended use |
|---|---:|---|
| `tiny` | 10–50 | CI and end-to-end smoke tests |
| `debug` | 100–500 | Manual inspection and failure diagnosis |
| `benchmark` | 2,000–5,000 | Algorithm comparisons and ablations |
| `full` | 10,000–100,000 | Frozen research generation only |
| `audit` | 1–100,000 | Audited subset plus all failed samples |

Sobol counts must also be powers of two. Every parameter declares a unit, including
`dimensionless` where appropriate. A configuration records explicit input identities and is bound
to its own file SHA-256 when executed through `run_configured_batch`.

New artifacts use batch schema 1.1.0, which stores per-sample per-pixel saturation, bad-pixel,
and cosmic-ray masks plus separate availability vectors. The validator and loader retain explicit
read compatibility with schema 1.0.0, whose detector masks are unavailable rather than all-false.

`tiny_synthetic_contract_v0.1.0.yaml` is a software fixture, not an Ar plasma parameter range.
Physical M2 configurations must not be added until the BOLSIG+ and effective 4s-relaxation
snapshots have passed provenance and human review.

## Joint M1 operating design / M1 联合工况设计

`ar_i_m1_joint_design_v0.1.0.yaml` drives seven-dimensional SI Sobol/LHS sampling:
six generating parameters and known exposure. It uses the operating-sweep artifact format,
not `run_configured_batch` tiers above. The preset contains 32 joint points plus one fixed
reference, with three noisy repetitions and one ideal record per case. Partitions are fixed
before evaluation; failures are not replaced. See the bilingual
[中文说明](../../docs/m1/m1_joint_design.zh.md) / [English guide](../../docs/m1/m1_joint_design.en.md).

该配置使用明确的模拟假设范围，不是实验分布；设计、噪声和分区种子独立。
输出沿用工况模拟格式，不套用上表的批处理 tier 合同。

## Durable M1 CPU jobs / 可追踪单次 M1 CPU 任务

`ar_i_m1_simulation_job_v0.1.0.yaml` embeds an operating-sweep configuration in a run-once
request. Submission freezes bytes and source identities without CPU execution; a separate
command claims and executes the job, retaining failures and partial files. The preset changes
only exposure (1.0 and 1.4 factors), preserving one ideal and three noisy observations per case.
It is a simulation-assumption request, not experimental data or a dataset-tier configuration.
See [中文说明](../../docs/m1/m1_simulation_job.zh.md) /
[English guide](../../docs/m1/m1_simulation_job.en.md).

该预设已通过任务接口实际运行：2 个工况、8 条完整像素观测，6 次含噪抽样。
任务完成与工况质量分开记录；旧目录不覆盖，终态任务不重跑。

## Local workbench / 本机任务工作台

`ar_i_m1_workbench_v0.1.0.yaml` serves a bilingual loopback-only form/status/spectrum UI,
using the preceding job request as a fixed source template. Client parameters are bounded;
paths and backend selection cannot be submitted. One background CPU worker, no automatic
historical reruns. Managed jobs and the frozen library cannot overlap source directories.
See [中文说明](../../docs/m1/m1_workbench.zh.md) / [English guide](../../docs/m1/m1_workbench.en.md).

本机默认地址 `http://127.0.0.1:8769/index.zh.html`；已实际通过页面提交两个联合工况，
保留 4 条完整像素光谱。原离线结果库作为清单白名单只读资源提供，不开放整个仓库。

`model_registry` now enables explicit frozen-model inference for completed jobs. The fixed
registry is `../learn/ar_i_m1_job_models_v0.1.0.yaml`; `null` disables admission. No client model
paths or truth are accepted. Predictions are independent sidecars, not additions to job outputs.
完成任务可显式运行保存模型预测，联动六参数对照与 QC；真值不参与模型计算。
See [中文预测说明](../../docs/m1/m1_job_prediction.zh.md) / [English guide](../../docs/m1/m1_job_prediction.en.md).

`ar_i_m1_workbench_batch_request_v0.1.0.yaml` is a bounded two-request-case payload;
the server adds its fixed reference. Seed/repeats are shared, order is frozen, and normalized
duplicate requests are rejected. New simulation and prediction summaries are independent
sidecars; no physical data or backend changes are introduced by this example.
批次最多 6 个请求工况，不接受路径／模型／真值；逐工况状态与偏差可通过页面和双语报告查看。
See [中文批量说明](../../docs/m1/m1_workbench_batch.zh.md) / [English batch guide](../../docs/m1/m1_workbench_batch.en.md).

`ar_i_m1_workbench_scan_request_v0.1.0.yaml` documents the strict `POST /api/scans` payload,
not a new CLI configuration. Four fixed one-factor presets share seed/repeats and add the
reference; other factors remain one (including exposure in non-exposure scans). Native ideal
overlays and independent line-window sums/rates include background and dark, with retained QC.
扫描只使用轴／种子／重复数，不使用手动工况其他参数或批次草稿；不训练模型。
See [中文扫描说明](../../docs/m1/m1_parameter_scan.zh.md) / [English scan guide](../../docs/m1/m1_parameter_scan.en.md).

Completed workbench jobs now support explicit `POST /api/jobs/<id>/components` with `{}`.
Separate existing selected-line and continuum CPU transport plus dark once are checked
against saved pre-ADC expectation. Independent exports and QC do not rewrite core outputs;
this is not observation-background fitting, subtraction or new training.
完成任务可在页面显式计算源贡献分解，支持工况／波段／计数率／背景放大联动。
See [中文分解说明](../../docs/m1/m1_job_components.zh.md) / [English component guide](../../docs/m1/m1_job_components.en.md).

Pure width preset jobs with completed source decomposition support explicit
`POST /api/jobs/<id>/width-response` with `{}`. Saved native line metrics and a stationary
Gaussian pre-pixel budget are independent diagnostics, not fits or measured FWHM.
纯线宽任务现可对照源积分、窗口峰值／计数和、名义卷积宽度及像素间隔；不重算分量。
See [中文说明](../../docs/m1/m1_width_response.zh.md) / [English guide](../../docs/m1/m1_width_response.en.md).

`ar_i_m1_scan_comparison_v0.1.0.yaml` explicitly pins four saved one-factor workbench scans.
The comparison verifies shared reference/instrument/native pixels and freezes existing counts,
windows, optional components and width metrics. It does not propagate spectra, draw noise or fit.
独立四轴页面保留失败／QC、原任务链接、完整窗口 CSV 及中英说明；目标目录不覆盖。
通过工作台页首或 `/scan-comparison/index.zh.html` 访问，不依赖 `file://` 加载交互 JSON。
See [中文说明](../../docs/m1/m1_scan_comparison.zh.md) / [English guide](../../docs/m1/m1_scan_comparison.en.md).

`ar_i_m1_preparation_v0.1.0.yaml` binds the current workbench and requires the saved comparison.
`prepare-m1` checks runtime, hashes, UI resources and saved files without executing a scientific
validator, model replay or task. It reuses a matching loopback service or starts the existing server.
根目录 `Start-ArSpecTwin.ps1` 提供一条命令启动，`-CheckOnly` 只检查；报告只写新文件且不进入科学目录。
See [中文准备版手册](../../docs/m1/m1_preparation.zh.md) / [English guide](../../docs/m1/m1_preparation.en.md).

`ar_i_m1_shared_joint_expansion_v0.1.0.yaml` and
`ar_i_m1_shared_instrument_expansion_v0.1.0.yaml` expand the separate shared batch to
sixteen fresh Sobol joint points plus one fixed reference. New design/noise/partition seeds
preserve the preceding domain and three native profiles; pre-CPU admission permits only the
fixed train-reference overlap. Actual execution saved 102 observations and 102×30 common-band
features. No kernels, old batches or models are overwritten; no fitting/training occurs here.
扩充批次已实际运行，保留原生网格、全部状态及独立预划分；下一步转入带仪器信息的分组基线。
See [中文扩充与图表](../../docs/m1/m1_shared_expansion.zh.md) /
[English expansion and figures](../../docs/m1/m1_shared_expansion.en.md).

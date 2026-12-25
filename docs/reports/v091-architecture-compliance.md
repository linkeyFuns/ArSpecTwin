# ArSpecTwin V0.9.3 自动化架构合规报告（19 项守卫）

基线提交：`0246d5e`；守卫总数：19 项。

| 编号与检查项 | 状态 | 关键摘要 |
|---|---|---|
| `01_scientific_model_spec_uniqueness` | passed | ok |
| `02_physical_quantity_uniqueness` | passed | quantity_count=17 |
| `03_model_vs_preset_separation` | passed | template_count=10 |
| `04_capability_registry_completeness` | passed | presets=8 |
| `05_authoritative_task_execution_binding` | passed | ok |
| `06_rest_cli_use_case_unity` | passed | ok |
| `07_python_dependency_direction` | passed | inventory=modules=525 package_edges=128 |
| `08_circular_dependency_ratchet` | passed | ok |
| `09_frontend_legacy_entry_boundary` | passed | ok |
| `10_frontend_no_duplicate_science_or_conversions` | passed | ok |
| `11_openapi_typescript_consistency` | passed | operations=44 |
| `12_retired_api_enforcement` | passed | active_route_count=46 |
| `13_duplicate_scientific_algorithm_guard` | failed | historical_registered_candidate_groups=20 |
| `14_run_artifact_contract_consistency` | passed | frozen_spectrum_v2=7a450905fba892d1a7f920458a69256384c46160, version=0.9.3 |
| `15_scientific_regression_and_manual_review` | passed | manual_review_count=4, coverage_mode=static_presence_only |
| `16_four_tier_coverage_domain_integrity` | passed | checked_capabilities=8 |
| `17_operator_parameter_consumption_matrix` | passed | operator_count=7 |
| `18_parent_run_lineage_verification_guard` | passed | ok |
| `19_legacy_flat_endpoint_deprecation_governance` | passed | ok |

## 失败详情：13_duplicate_scientific_algorithm_guard

- 未登记重复函数体：scripts/run_crv11_fg_explicit_assembly.py:_band_l / scripts/run_crv1_assembly.py:_band_l

## 人工科学审查项（不可仅由静态守卫证明）

| 编号 | 审查范围 | 人工审查原因 | 关联实测证据 |
|---|---|---|---|
| MSR-01 | Ar I / Ar II Boltzmann 与 A1/A2/A3 宽波段展宽自吸收 | 静态守卫无法代替跨温度/压力/光程的物理极值与谱线能量守恒复核 | `scripts.check_forward_replay (v03 5/5 精确复现) + test_v091_scientific_regressions` |
| MSR-02 | M2 CR (Maxwellian) vs 非 Maxwellian 查表 EEDF (Klein-Rosseland) | 两种 EEDF 求解器数学内核不同；tabulated_eedf 仍保持 unreviewed 审查态 | `arspectwin.kinetics.temperature_rate_bundle + test_v06_m2_eedf_scenes` |
| MSR-03 | N₂ SPS Hund (b) 近似 vs 精确 3x3 ³Π 三重态参考谱与 T_rot 反演 | 需人工核验高分辨仪器 (< 0.25 nm) 下的三重态分裂与温度反演偏差界限 | `arspectwin.infer.molecular_recovery + test_v08_r4_entries_and_dependency_guard` |
| MSR-04 | EXP-AR-v1.0.0 实验数据与 G2/标定审批门禁 | 保持只读隔离 (PAUSED / BLOCKED)，不得由自动化重构解除实验标定门禁 | `backend.experiment_interface + /api/experiment/status` |

完整结构化指标见 [v091-architecture-compliance.json](v091-architecture-compliance.json)。

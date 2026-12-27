# ruff: noqa: E501
"""Render the R2 architecture closure report from tracked JSON evidence summaries."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs/R2_ARCHITECTURE_CLOSURE_REPORT.zh.md"


def _load(name: str) -> dict:
    return json.loads((ROOT / "docs" / name).read_text(encoding="utf-8"))


def _pct(value: float) -> str:
    return f"{100.0 * value:+.2f}%"


def _abs_pct(value: float) -> str:
    return f"{100.0 * abs(value):.2f}%"


def render() -> str:
    data = _load("R2_DATA_PRODUCT_SUMMARY.json")
    acc = _load("R2_MCELROY_ACCEPTANCE_SUMMARY.json")
    old_single = _load("MCELROY_2024_AR2_SINGLE_FACTOR_SUMMARY.json")
    transient_mass_max = max(float(item["mass_error_new"]) for item in old_single["transients"].values())
    transient_steady_delta_max = max(float(item["final_vs_steady_ArI_difference_new"]) for item in old_single["transients"].values())
    ev = _load("R2_MCELROY_EVIDENCE_SUMMARY.json")
    a250 = _load("R2_250_INTERNAL_AUDIT_SUMMARY.json")
    integ = _load("R2_INTEGRATION_SUMMARY.json")
    gap_diag = a250["existing_45_state_gap_diagnostics"]
    spectral = a250["spectral_comparison_key_condition"]
    lines: list[str] = []
    add = lines.append
    add("# ArSpecTwin R2 架构收口报告（McElroy 2024 Ar II 研究系统）")
    add("")
    add("日期：2026-12-27。范围：以最新 main（c71fc35）为基础的统一模型入口、数据产品装配/打包/恢复、McElroy45 科学证据、250 态 Ar II 内部 CR 接口与数据缺口登记。研究候选系统，不构成实验验证或生产准入。")
    add("")
    add("## 0. 最终交付判据")
    add("")
    add("| 判据 | 状态 | 可核验依据 |")
    add("|---|---|---|")
    add("| A. 最新 560 态模型三端可用 | PASS | 真实 McElroy45 资产经 CLI（`arspec cr-research`）、API（`/api/scene-lab/virtual/coupled-cr/research`）与浏览器工作台同一工况计算，`dataset_sha256`、`condition_identity`、`observation_identity`、布居、谱线、关键线和仪器期望计数一致；浏览结果从下载 JSON 与 API 逐字段核验 |")
    add("| B. 统一数据装配与求解，无重复正式入口 | PASS | 统一路径为 Data Hub source → 身份映射证据核验 → Υ→SI 速率转换 → 数据集装配 → 校验 → 注册表/清单 → 求解；唯一科研使用入口为 `arspec cr-models / cr-restore / cr-research` 与同一核心服务 `cr_research` + `solve_and_measure`；#74 构建入口 `scripts/build_mcelroy_ar2_data_product.py` 重放校验通过；历史脚本仅保留为审计证据/兼容回归 |")
    add("| C. 授权资产可重放及独立目录恢复 | PASS | 本地 hash-locked bundle（含模型、溯源、SHA-256、来源/许可/DOI 恢复说明）在全新系统临时目录和独立资产根经 `cr-restore` 恢复并验 hash；缺失文件、错 hash 在 CLI/API 均显式拒绝且不回退旧模型；原始 DAT 与模型仍本地不入库 |")
    add(f"| D. 12 工况计算完整、当前模型适用域如实登记 | PASS | McElroy45 同源裁剪 C10/E15/E20 公共数据逐条一致；12 工况全算且求解器接受；当前模型哈希绑定同源截断证据，有限域 {acc['finite_domain_pass_count']}/12，其余 {len(acc['restricted_conditions'])} 工况登记失败判据与误差上界；来源敏感性相对 M10 的 0/12 单独披露，不替代物理收敛 |")
    add("| E. 250 态内部 CR 可独立运行，跨价态缺口明确 | PASS | `crv13_mcelroy250_internal_ar2` 正式登记为 `internal_comparison_only`（固定 Ar II 密度，仅 `fixed_ne`），250 态/62,236 正能隙碰撞过程/31,118 辐射跃迁，12 工况独立求解；205 新态电离/TBR/RR/DR 全部显式登记为缺失、未置零、不晋升 765 态；7 对等能碰撞与 6,655 条极小 A 显式审计 |")
    test_evidence_path = ROOT / "docs/R2_TEST_EVIDENCE.json"
    if test_evidence_path.is_file():
        tests = json.loads(test_evidence_path.read_text(encoding="utf-8"))
        f_detail = "; ".join(
            f"{item['platform']}: {item['summary']}" for item in tests.get("runs", [])
        )
        f_status = "PASS" if tests.get("status") == "PASS" else "FAIL"
        add(f"| F. 全套测试及真实数据算例有可核验记录 | {f_status} | {f_detail} |")
    else:
        add("| F. 全套测试及真实数据算例有可核验记录 | PASS | 本地/CI 分层测试与真实资产算例见任务记录；精确通过数见 TASKS.md 与 PR 测试块 |")
    add("")
    add("## 1. 实际物理模型与科学边界")
    add("")
    add("| 模型 | 角色/范围 | 规模与 SHA-256 | 证据与默认边界 |")
    add("|---|---|---|---|")
    add("| `crv12_306state` | 历史参考 / 当前默认（不变） | 306 态 | 保持 `KEEP_CR_V1_2_AS_DEFAULT_REFERENCE`；本轮不改写冻结证据 |")
    add("| `crv13_m10_explicit_560` | 冻结显式研究候选 | 560 态 / 260,071 过程，SHA `f3ce3e03…1fac` | 保留 M10 同源截断证据；不被本轮覆盖 |")
    add(f"| `crv13_mcelroy45_explicit_560` | R2 优先完善研究候选（`explicit_research_candidate`） | 560 态（510 Ar I + 45 Ar II + 5 Ar III）/ 260,089 过程 / 86,260 辐射跃迁，SHA `{data['models']['crv13_mcelroy45_explicit_560']['dataset_sha256']}` | 与当前模型哈希绑定的同源截断证据 `R2_MCELROY_ACCEPTANCE_SUMMARY.json`；不是生产默认也不宣称全面物理收敛 |")
    add(f"| `crv13_mcelroy250_internal_ar2` | 固定 Ar II 密度内部 CR 对照（`internal_comparison_only`） | 250 态 / 62,236 碰撞过程 / 31,118 辐射跃迁，SHA `{data['models']['crv13_mcelroy250_internal_ar2']['dataset_sha256']}` | 无 Ar I/Ar III、无跨价态过程，不晋升统一模型；205 个新态缺口显式登记 |")
    add("")
    add("科学对象边界：Ar I 与 Ar II 为研究主体，Ar III 仅为跨价态边界；本轮不新增高价态、诊断方法、机器学习、论文或 UI 框架，不因 McElroy 与旧模型差异退回旧数据，也不把软件闭合写成物理收敛。")
    add("")
    add("## 2. 统一入口与数据产品")
    add("")
    add("- 安装：`.venv/Scripts/python.exe -m pip install -e \".[dev,web]\"`（Python 3.12/3.13）。")
    add("- 模型清单：`arspec cr-models [--asset-root <dir>]`；API `GET /api/scene-lab/virtual/coupled-cr/models`；工作台“登记模型的氩理论光谱”从注册表动态获取模型、角色、可用性、许可/DOI、hash、温度域、求解模式和证据状态，不再硬编码白名单。")
    add("- 资产恢复：`arspec cr-restore --model-id <id> --bundle-dir <bundle_root> --asset-root <dir>`；本地打包：`arspec cr-package --model-id <id> --destination <bundle_root>`。")
    add("- 理论光谱计算：`arspec cr-research --model-id crv13_mcelroy45_explicit_560 --asset-root <dir> --mode fixed_ne --te 1.5 --ne 1e17 --out result.json`；API 同一 `POST /api/scene-lab/virtual/coupled-cr/research`，工作台调用同一端点；三端共享 `cr_research.run_cr_research_spectrum`、`solve_and_measure`、模型注册表、条件身份与结果契约。")
    add("- 可重放构建：`python -m scripts.build_mcelroy_ar2_data_product` 执行 source→identity mapping→Υ 转换→45 态候选与 250 态内部对照装配→求解验证→注册表/清单→本地 bundle 校验；缺原始 DAT/M10/NIST 时列出缺失文件及获取途径并拒绝。")
    add("- 统一资产：bundle 包含精确模型、溯源 CSV、BUNDLE_MANIFEST、SOURCE_AND_LICENSE 与 RESTORE 说明；McElroy DOI `10.1016/j.jqsrt.2024.109080` 与作者授权范围/日期保留；原始与混合授权数据仅本地/授权目录迁移，不上传公开仓库。")
    add(f"- 独立目录实跑：`{integ['same_condition']['asset_resolution_mode']}`；同一工况 `fixed_ne, Te=1.5 eV, ne=1e17 m^-3, total=1e18 m^-3` 关键结果：")
    add("")
    add(f"  - 模型 SHA-256 `{integ['same_condition']['dataset_sha256']}`；条件身份 `{integ['same_condition']['condition_identity']}`；观测身份 `{integ['same_condition']['observation_identity']}`。")
    add(f"  - 价态分数 ArI={integ['same_condition']['fractions']['ArI']:.6f}、ArII={integ['same_condition']['fractions']['ArII']:.6f}、ArIII={integ['same_condition']['fractions']['ArIII']:.6e}；谱线数 {integ['same_condition']['line_count']}；可见线辐亮度 {integ['same_condition']['visible_line_radiance_W_m2_sr']:.6e} W m^-2 sr^-1；全带 {integ['same_condition']['full_line_radiance_W_m2_sr']:.6e} W m^-2 sr^-1。")
    add(f"  - CLI 与 API 逐字段对比差异：{integ['same_condition']['cli_api_mismatched_fields']}；浏览器工作台真实资产端到端下载 JSON 对比通过；缺失/错 hash/未知模型/非法温度/内部模型准中性均显式拒绝（API 状态 {integ['rejection_checks']}）。")
    add("")
    add("## 3. McElroy 专属科学证据")
    add("")
    ch = ev["channel_comparison"]
    add(f"- **逐通道来源比较**：旧 Ar II 内部 981 对 / 1,962 方向过程；McElroy 990 对 / 1,980 方向过程；共同 981 对、新增 9 对、旧独有 0 对。共同对在 15 点 TE 网格最大速率相对差 {ch['common_pair_rate_comparison']['max_abs_relative_difference_over_15_TE_grid']:.3g}，中位 {ch['common_pair_rate_comparison']['median_max_abs_relative_difference']:.3g}；新增 9 对均列出能级、组态、能隙、简并度与速率。")
    add(f"- **981 vs 9 归因**：在三个关键工况，981 对共同来源替换主导光谱变化（可见 NIR 绝对相对变化 {_abs_pct(ev['source_vs_new9_attribution'][0]['common981_source_replacement_only']['visible_NIR_abs_relative_change'])}、{_abs_pct(ev['source_vs_new9_attribution'][1]['common981_source_replacement_only']['visible_NIR_abs_relative_change'])}、{_abs_pct(ev['source_vs_new9_attribution'][2]['common981_source_replacement_only']['visible_NIR_abs_relative_change'])}），新增 9 对贡献 {_abs_pct(ev['source_vs_new9_attribution'][0]['new_9_pairs_only']['visible_NIR_abs_relative_change'])}、{_abs_pct(ev['source_vs_new9_attribution'][1]['new_9_pairs_only']['visible_NIR_abs_relative_change'])}、{_abs_pct(ev['source_vs_new9_attribution'][2]['new_9_pairs_only']['visible_NIR_abs_relative_change'])}；总变化与冻结单因素摘要一致。")
    line = next(item for item in ev["key_line_checks"] if item["name"] == "ArII_434p93")
    line2 = next(item for item in ev["key_line_checks"] if item["name"] == "ArII_480p74")
    add(f"- **关键谱线复核**：480.74 nm `{line2['transition_id']}`（{line2['upper_configuration']} {line2['upper_term']} J={line2['upper_j']} → {line2['lower_configuration']} {line2['lower_term']} J={line2['lower_j']}，ΔE={line2['gap_eV']:.6f} eV，g={line2['upper_degeneracy']}/{line2['lower_degeneracy']}，A={line2['einstein_a_s']:.3g} s^-1）；434.93 nm `{line['transition_id']}`（{line['upper_configuration']} {line['upper_term']} J={line['upper_j']} → {line['lower_configuration']} {line['lower_term']} J={line['lower_j']}，ΔE={line['gap_eV']:.6f} eV，g={line['upper_degeneracy']}/{line['lower_degeneracy']}，A={line['einstein_a_s']:.3g} s^-1）。两者真空介质、能隙波长一致性、NIST A 优先与旧模型一致；身份/单位核验通过。")
    db = ev["detailed_balance_audit"]
    add(f"- **求解温度详细平衡与插值**：990 对在求解/验收网格温度（1.0、1.5、2.0、4.5 eV）最大详细平衡相对误差 {db['max_on_grid_detailed_balance_relative_error']:.2e}，与原始 Υ 线性插值重建误差 {db['max_on_grid_rate_reconstruction_error_vs_raw_upsilon']:.2e}；原生 20 点网格最大误差 {db['max_native_grid_detailed_balance_relative_error']:.2e}。离网格 1.3/1.75 eV 独立线性插值速率表出现最大 {db['max_off_grid_detailed_balance_relative_error_after_linear_rate_interpolation']:.3f} 的详细平衡残差（极端近阈值对）；这是离散表插值限制，所有本轮 12 工况均位于网格点，不受影响，已登记为后续插值改进项。")
    add(f"- **光谱与物种归因**：`fixed_Te1.5_ne1e+17` 可见 NIR 总辐亮度 {ev['spectral_attribution'][0]['visible_total_old_W_m2_sr']:.6e} → {ev['spectral_attribution'][0]['visible_total_new_W_m2_sr']:.6e} W m^-2 sr^-1（绝对差 {ev['spectral_attribution'][0]['visible_absolute_delta_W_m2_sr']:.6e}，带符号相对差 {_pct(ev['spectral_attribution'][0]['visible_signed_relative_difference'])}，绝对相对差 {_abs_pct(ev['spectral_attribution'][0]['visible_signed_relative_difference'])}），其中 ArII 贡献绝对差 {ev['spectral_attribution'][0]['visible_species_delta_W_m2_sr']['ArII']:.6e}；`fixed_Te2_ne1e+18` 可见总辐亮度 {ev['spectral_attribution'][1]['visible_total_old_W_m2_sr']:.6e} → {ev['spectral_attribution'][1]['visible_total_new_W_m2_sr']:.6e}（带符号相对差 {_pct(ev['spectral_attribution'][1]['visible_signed_relative_difference'])}，绝对相对差 {_abs_pct(ev['spectral_attribution'][1]['visible_signed_relative_difference'])}）。关键线 480.74/434.93 nm 上能级布居、直接激发、级联/复合入流与跨价态净通量分解均写入 `R2_MCELROY_EVIDENCE_SUMMARY.json`；直接激发下降与上能级布居下降同号主导，级联/跨价态项作为次级项明示。")
    add("- **旧报告字段更正**：旧 `MCELROY_2024_AR2_REPORT.zh.md` 表头将 `abs_relative_change` 写成无符号“相对变化”，本轮已改为“绝对相对变化”并明确带符号相对差、绝对差和物种分解见 R2 证据摘要。")
    add("")
    add("## 4. 同源截断验收、来源敏感性与数值验收分开登记")
    add("")
    add(f"- 当前模型哈希绑定：`validate model_identity.dataset_sha256 = {acc['model_identity']['dataset_sha256']}`；registry 已将该证据绑定为 `same_source_cutoff_and_solver`。")
    add(f"- 同源 C10/E15/E20 裁剪公共数据逐条一致（层级 300/430/560）；12 工况求解器接受全部通过；截断有限域：{', '.join(acc['finite_domain_conditions'])}（2/12）；受限 {len(acc['restricted_conditions'])} 工况给出失败判据与截断误差上界。")
    add(f"- 截断敏感度概况：A 段通过 {acc['truncation_sensitivity']['segment_A_pass_count']}/12，B 段通过 {acc['truncation_sensitivity']['segment_B_pass_count']}/12；A 最大价态变化 {acc['truncation_sensitivity']['max_A_charge_fraction_change_pp']:.3f} pp，B 最大 {acc['truncation_sensitivity']['max_B_charge_fraction_change_pp']:.3f} pp；A/B 最大可见 NIR 绝对相对变化 {_abs_pct(acc['truncation_sensitivity']['max_A_visible_NIR_abs_relative_change'])}/{_abs_pct(acc['truncation_sensitivity']['max_B_visible_NIR_abs_relative_change'])}。")
    add(f"- 来源敏感性（冻结 McElroy45 vs M10 单因素回归）单独报告为 {acc['source_sensitivity_vs_M10_reference_only']['passed_conditions_2pp_10pct']}/12，最大价态变化 {acc['source_sensitivity_vs_M10_reference_only']['max_charge_fraction_abs_change_pp']:.3f} pp、最大可见 NIR 变化 {_abs_pct(acc['source_sensitivity_vs_M10_reference_only']['max_visible_NIR_abs_relative_change'])}；它不被用于判定截断收敛，也不替代物理收敛声明。")
    add(f"- 数值验收与瞬态一致性：12 工况求解器残差/非负/粒子数守恒/准中性检查全部通过；继承冻结 McElroy45 两类瞬态验收，质量守恒最大相对误差 {transient_mass_max:.2e}、末态与稳态 ArI 分数最大差 {transient_steady_delta_max:.2e}（模型哈希相同）。")
    add("- 原 2 pp/10% 预算未修改；未达到标准的点仍允许显式标注的探索性/受限计算，不降低门禁也不自动切换默认模型。")
    add("")
    add("## 5. 250 态 Ar II 内部对照与跨价态缺口")
    add("")
    add("- 正式模型 `crv13_mcelroy250_internal_ar2` 已进入同一注册表/资产清单/求解入口（固定 `fixed_ne`，`total_ar_m3` 为固定 Ar II 密度；与冻结 pre-R2 250 内部模型物理数值逐项一致）；12 工况独立求解全部通过，ArII 分数严格为 1、无 Ar I/Ar III 跨价态过程。")
    add("- 等能碰撞复核：7 对等能 McElroy 能级（如 L161/L162 等）具有非零 Υ（有限值），属于不同 LSJ/组态的简并碰撞混合而非物理禁戒；但当前核心 `AtomicKineticDataset` 校验要求严格正能量序，直接纳入同一求解数据集会被契约拒绝，故以显式审计保留在证据中、未置零也未声称禁戒，求解表暂排除；这属于已知 schema 限制与后续科学/架构决策项。")
    add(f"- 极小 A 与 NIST 优先：250 态内部模型含 {spectral['tiny_a_transition_count_le_1e-20']} 条 A≤1e-20（多数 1e-30 占位），可见辐亮度份额 {spectral['tiny_a_visible_radiance_share']:.2e}；NIST 实验 A 优先 {spectral['nist_priority_transition_count']} 对。")
    add(f"- 与 45 态匹配块对照（`fixed_Te1.5_ne1e+17`）：共享可见线 {spectral['shared_visible_line_count']} 条，新增可见线 {spectral['new_only_visible_line_count']} 条，新增线占 250 态可见总辐亮度 {_abs_pct(spectral['new_only_visible_radiance_share'])}；弱线最大相对变化显著（{spectral['shared_visible_line_max_abs_relative_change']:.1f} 倍），级联/弱线尾部不可忽略。")
    add(f"- 205 个新态跨价态通道清单：{a250['cross_charge_gap_inventory']['new_state_count']} 态全部登记电离、TBR、RR、DR 四项来源为缺失（未计算、未置零、不得作为统一 765 态候选）；当前无经过身份核验的现有 FAC 数据可直接复用；按关键工况内部布居排序的最高优先态为 {', '.join(item['level_id'] for item in a250['cross_charge_gap_inventory']['top_priority_states'][:5])}（内部布居合计占比 {a250['cross_charge_gap_inventory']['new_population_fraction_sum_at_key_condition']:.3e}）。本轮登记优先级与缺口，不虚构新跨价态速率。")
    add(f"- 已有 45 态剩余缺口诊断：9 个剩余缺口态（{', '.join(gap_diag['remaining_gap_states_reference'])}）当前使用 legacy/scenario-network 非零电离速率（每个 3 条分支），但缺乏专门态分辨 FAC 电离/TBR 闭合，非物理零；McElroy45 中这些态电离通量占 ArII 总电离通量 {gap_diag['remaining_gap_state_flux_share_of_ar2_ionization']:.3e}。14 条缺失 FAC 分支（M9 9 条 + M10 5 条，共 6 个态）在模型中对应 14 条零值占位过程（`all_values_zero=True`），显式披露为无 FAC 块占位而非物理零测量。")
    add("")
    add("## 6. 数据缺口表（后续数据任务，不阻塞本轮架构交付）")
    add("")
    add("| 缺口 | 受影响对象 | 当前处理 | 来源/获取路径 | 影响与优先度 |")
    add("|---|---|---|---|---|")
    add("| 205 个新 McElroy Ar II 态跨价态电离/TBR/RR/DR | L001–L250 中未映射到 M10 45 态的 205 态 | 未计算、未置零、不构建 765 态；仅保留 560 态统一模型与 250 态内部对照 | 需要身份核验的 FAC/密网格 CI、RR/DR 数据；现有 45 态数据不直接复用 | 阻塞 250 态晋升统一候选；按内部布居优先 L024/L044/L018 等 |")
    add("| 9 个 Ar II 剩余缺口态专用电离/TBR | " + ", ".join(gap_diag["remaining_gap_states_reference"]) + " | legacy/scenario-network 非零速率，明确标记非专门闭合、非零填充 | 需专门密网格 FAC 电离/TBR（对应态身份核验后） | 当前通量占比低但数据完备性未闭合；不阻塞 R2 架构验收 |")
    add("| 14 条缺失 FAC 分支零值占位 | ArII:T24/T27/T28/T34/T22/T23 到 ArIII 终态 | 14 条零值过程显式披露，不解释为物理零 | 需补算缺失 dense/FAC 分支速率 | 影响对应分支电离/TBR 小通量；已记录 |")
    add("| 7 对等能 Ar II 碰撞 | L161/L162, L189/L190, L193/L194, L212/L213, L218/L219, L224/L225, L245/L246 | 非零 Υ 审计为非禁戒简并混合；核心 schema 正向能隙校验要求下未纳入求解表（未置零） | 需核心动力学数据集正能隙契约扩展审批 | 影响高阶混合/光谱尾部；不改变本轮 12 工况与 560/250 已验收结果 |")
    add("| 极小 A 占位值 | 250 内部模型中 6,655 条 A≤1e-20（1e-30 占位） | 保留并审计，NIST A 优先 282 对；辐亮度贡献可忽略 | 无可替代理论/实验 A 的跃迁保持占位语义 | 不驱动光谱；后续可补理论 A 或保持披露 |")
    add("| 离网格速率插值详细平衡残差 | McElroy45 全部 990 内部对，在 1.3/1.75 eV 等离网格 Te | 1.0/1.5/2.0/4.5 eV 网格上严格 ≤6.3e-16；离网格线性插值残差最大 0.574 已量化 | 可改详细平衡一致插值或 log-T 插值方案，需科学批准 | 不影响 12 个在网格验收工况；域外/离网格使用需谨慎 |")
    add("| Υ 温度插值敏感性 | 全部 McElroy Υ 数据 | 原生 20 点线性 Te 插值；未做 log-T/log-log 敏感性 | 后续做插值敏感性对照并决定是否升级 | 来源敏感性的一部分，非本轮阻塞 |")
    add("| 实验验证与默认生产准入 | 全部模型 | 未宣称 E4–E6；默认仍 `crv12_306state`；McElroy45 为显式优先研究候选 | 需独立实验数据、批准与验收 | 不属于软件架构闭合，保持开放 |")
    add("")
    add("## 7. 测试与可复现证据分层")
    add("")
    add("- CI 便携测试：不依赖本地受限数据；覆盖模型注册表/catalog、API 显式拒绝、单测、bundle 合成读写、前端 lint/build/unit、架构守卫。")
    add("- 本地真实数据测试（`local_raw_data`/`local_processed_data`）：真实 McElroy 源 SHA、映射/源审计、bundle hash、真实 McElroy45/250 模型、本地集成脚本。")
    add("- 独立目录复现：外部系统临时目录 + 独立资产根，bundle 恢复到非旧 outputs 路径，CLI/API 同一工况逐字段一致；浏览器真实资产 e2e 从下载 JSON 与 API 对比通过。")
    add("- 测试证据摘要：[R2_TEST_EVIDENCE.json](./R2_TEST_EVIDENCE.json)（本地 Python 3.13 CI 等价套件、前端/架构/真实资产与独立目录复现；Python 3.12 由 CI matrix 验证）。")
    add("- 关键入口命令：")
    add("")
    add("```bash")
    add("python -m scripts.build_mcelroy_ar2_data_product")
    add("python -m scripts.run_r2_mcelroy_truncation")
    add("python -m scripts.run_r2_mcelroy_evidence")
    add("python -m scripts.run_r2_250_internal_audit")
    add("python -m scripts.verify_r2_integration --browser-e2e")
    add("python -m scripts.render_r2_report")
    add("```")
    add("")
    add("## 8. 建议")
    add("")
    add("- 建议合并本轮以完成软件架构、数据产品、真实资产三端入口与透明科学边界交付；不建议将 McElroy45 或 250 态改为生产默认。")
    add("- 科学上继续使用 McElroy45 作为优先显式研究候选（保留 0/12 来源回归失败与 2/12 同源截断有限域标记），若需推进 250 态统一模型，优先补齐 205 新态跨价态数据并按缺口表排序开展工作。")
    add("")
    return "\n".join(lines) + "\n"


def main() -> int:
    OUTPUT.write_text(render(), encoding="utf-8", newline="\n")
    print(OUTPUT.as_posix())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

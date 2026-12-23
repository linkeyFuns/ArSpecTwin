# P1 生产接入独立只读审查交接

日期：2026-12-23。分支：`codex/ar-cr-standard-data-audit`（P1 审查提交 `dcaa2e5`；本交接对应其后的生产接入本地提交，由接手会话以 `git log -1` 读取精确 SHA）。状态：**负责人已确认 P0 的 8 态映射与三条可见线配对，并批准 P1 候选以 `zero_onset` 主政策、`keep_first` 重复行选择进入生产模型；独立只读审查尚未执行，本次仅准备交接与本地实现，不推送、不合并、不提升层 D。**

## 1. 本次生产接入范围

- 保留旧 `atm01_ar_coupled_23state` / `atm01-aligned-assumptions/2.0.0` 基线完全不变，历史 Paper 1 / ATM-01 / ATM-02R 与既有测试结果不被覆盖。
- 新预设：`ATM01_P1_PRESET_ID = "atm01_ar_coupled_23state_lxcat_p1"`；模型版本常量 `ATM01_P1_MODEL_VERSION = "atm01-aligned-assumptions/3.0.0"`；新数据集 `snapshot_id = "atm01-ar-coupled-23state-aligned-v3-lxcat-p1"`。
- 新构建接口：
  - `build_aligned_atm01_dataset_p1(assumptions=None, *, onset_policy="zero_onset", project_root=None)`
  - `build_atm01_dataset(..., ar_i_rate_source="lxcat_puech_ngfsrdw", onset_policy="zero_onset", project_root=None)`
  - `build_atm01_experiment_spec(..., ar_i_rate_source="lxcat_puech_ngfsrdw", onset_policy="zero_onset", project_root=None)`
  - 默认 `ar_i_rate_source="synthetic"` 仍返回旧 2.0.0 基线。
- 新预设仅替换对齐拓扑中 54 对 Ar I 激发/退激发（108 条过程）为本地 Puech/NGFSRDW v0.2.0 速率：14 条基态→4s/4p（Puech）、34 条 4s→4p（NGFSRDW）、6 条 4s 混合（NGFSRDW）；NGFSRDW 使用 `zero_onset` 主政策，混合重复行使用 `keep_first`；速率在模型 `_TE_GRID`（0.5–6.0 eV、步长 0.25 eV）计算，反过程由 NIST 能隙/简并度按既有详细平衡函数生成。
- 其余 44 条过程（10 Ar I 电离、10 TBR、2 RR、2 DR、20 Ar II 碰撞）仍为旧合成假设；6 条逐级缺口、Puech 总电离末态拆分、4s/4p 电子淬灭、4p 混合等仍缺失，不置零。
- 混合数据集 `origin="synthetic"` 保留（不是 external admitted 数据集）；新增 3 条 `SourceRecord` 的 `license_status=restricted`（本地 Puech/NGFSRDW 原始数据，不随仓库分发）；过程 applicability note 标明来源、`onset_policy`、`duplicate_policy`、限制和“owner-approved hybrid candidate”。
- 本地数据可用性：新预设通过既有 `M2PublicSourceRepository` 读取本地 `data/raw/` 与 `reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml`；文件缺失时 `P1LxcatSourceUnavailableError` / API 409，不静默回退或伪造速率；工作台状态仅在本机文件可用时列出新预设。
- 工作台接入：`backend/coupled_cr_workbench.py` 新增 `CoupledCRPreset` 值、状态能力项与 preset option；`simulate`/`scan`/`sensitivity` 接受新预设；`frontend/src/workspaces/virtual-experiments/CoupledCRWorkbench.tsx` 增加仅当本地可用时显示的选项；`frontend/src/api/generated/api.generated.ts` 由 `python -m scripts.generate_openapi_types` 重新生成。
- 证据标签：`ATM01_P1_EVIDENCE_LABEL` 明确写明 owner-approved P1 hybrid E3、local source、independent review pending、restricted local source not admitted/released；工作台全局 `production_model_release` 仍为 `not_released`、`coupled_cr_readiness` 仍 `blocked`、`real_kinetics_data_admitted` 仍 `False`，层 D 保持 `BLOCKED`。

## 2. 独立审查重点清单

请使用固定提交与全新只读会话，逐项核对并输出 Critical/Required/Suggestion：

1. **基线未被破坏**：旧 `atm01_ar_coupled_23state` / 2.0.0 数据集的 `atm01_model_identity`、152 过程/37 跃迁/23 态、旧速率与全部既定测试不变；默认 `build_atm01_dataset()` 与 `build_atm01_experiment_spec()` 行为不变。
2. **P1 速率数值一致**：逐对抽查 Puech 14、NGFSRDW 34+6 对在新构建器中的速率与 `scripts/audit_p1_ar_i_lxcat_rates.py` 候选表在 `_TE_GRID` 上一致；检查 `zero_onset`、`keep_first`、NIST 能隙/简并度详细平衡、`ATM01Assumptions` 倍率缩放语义。
3. **来源与许可**：3 个 LXCat 来源记录哈希/版本/日期正确；`restricted` 标签、本地文件缺失错误路径、无原始或受限派生表进入 Git/CI/API 响应；`origin="synthetic"` 混合标签和 evidence label 是否如实、无“已准入/已实验验证”误导。
4. **拓扑与缺口**：仅有对齐 54 对（108 条过程）被替换，44 条仍合成；6 条逐级缺口、Ar II/电离/复合状态未变；未引入 40 对库存的几何外推或零填充。
5. **API/前端**：`CoupledCRPreset` 请求/响应 schema 与生成类型一致；新预设仅在本地源可用时列出；无本地源时不弹出不可用默认；前端仅展示/选择预设，不做物理计算；旧预设端点与测试无回归。
6. **测试与边界**：`tests/test_p1_production_preset.py` 覆盖基线不变、108 过程替换、来源/许可、详细平衡、缺失源错误、工作台新预设；`docs/textbook/verify_textbook.py`、Ruff、mypy、前端 lint/test/build 和定向 pytest 结果可重跑；层 D 与 `production_model_release` 状态未被误提升。

## 3. 审查辅助命令

```powershell
git log -1 --oneline
.venv\Scripts\python.exe -m ruff check .
.venv\Scripts\python.exe -m mypy src backend
.venv\Scripts\python.exe -m pytest tests/test_p1_production_preset.py tests/test_p1_ar_i_lxcat_rates.py tests/test_p0_ar_ii_mapping.py tests/test_atm01_ar_coupled_theory.py tests/test_atm02r_fusion.py tests/test_v013a_coupled_cr_workbench.py -q
.venv\Scripts\python.exe -m scripts.generate_openapi_types --check
.venv\Scripts\python.exe docs/textbook/verify_textbook.py
cd frontend && npm run lint && npm run test && npm run build
```

## 4. 已知边界与待审事项

- Puech/NGFSRDW 清单仍为未完成人工科学审查状态（NGFSRDW `unreviewed`、`threshold_model_physically_validated=false`）；本次负责人批准为本地混合候选采用决定，不自动构成独立科学审查或再分发许可。
- 新预设的数据集 `origin="synthetic"` 是混合/未准入兼容标记，不是“所有速率均为合成”的声明；请审查该标记与 source records 是否能被下游/API 正确解释，以及是否需要后续正式 `kinetic-admission/1` 回执路径。
- 新预设依赖本地忽略数据（`data/raw/`、本地 reports 原子快照）；不含原始或受限派生数据时不可运行，符合许可证边界但影响部署便携性，需负责人确认发布策略。
- 尚未推送、未创建 PR、未合并、未更新远端 CI；独立审查通过后再由负责人决定推送/合并及是否继续 P2 数据接入。

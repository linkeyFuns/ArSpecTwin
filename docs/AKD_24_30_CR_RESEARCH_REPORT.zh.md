# AKD-24—AKD-30 Ar CR-Full 研究扩展报告

日期：2026-12-24。分支：`codex/ar-cr-full-v1-research`，起点 PR #59 head `4a1eb98`。权威本地运行：`69d6a7cb38a7`（`outputs/akd01-akd07/runs/akd23-69d6a7cb38a7/`，不入库）。模型身份：`ac981f39243774576b3681601986ae1fc84379b7ef8c12382c1b57766e27f2f9`。全部为 E2/E3 研究原型（`research_only=true`、`production_admission=false`），未修改生产求解器、门禁、旧参数化模型、冻结契约；未做 E4–E6 或实验结论。当前改动尚未独立审查，脚本与重放均不自动把独立审查标为完成。

## 1. 过程覆盖矩阵与速率数据来源

当前 53 态（Ar I 15、Ar II 33、Ar III 5）共 1490 个过程（B 级 230、C 级 1260），逐组清单与逐过程闭合矩阵见 `akd19_23_process_closure_matrix.csv` 与 `summary.json`：

| 过程组 | 数量 | 来源/计算 | 等级 |
|---|---:|---|---|
| ArI_lxcat_public | 108 | 本地 Puech / NGFSRDW 54 对公开 LXCat 数据 | B |
| ArII_adf04_excitation / deexcitation | 488 / 488 | OPEN-ADAS `ssh42 ar1` ADF04 有效碰撞强度转换，ADI 能隙、详细平衡 | C |
| ArIII_adf04_excitation / deexcitation | 10 / 10 | OPEN-ADAS `ssh42 ar2` ADF04 转换 | C |
| ArI/II/III_radiative | 31 / 82 / 9 | 本地 NIST ASD 选中态 A 值（共 122 对） | B |
| ArI_ionization_ADF07_C / ArII_ionization_ADF07_C | 2 / 30 | ADF07 `dere07`、`szd97` 全温度曲线与显式末态分支 | C |
| ArI_ionization_C / ArII_ionization_C | 28 / 69 | 激发态/其余 Ar II 态 profile-shifted 参数化近似 | C |
| ArI_TBR_C / ArII_TBR_C | 30 / 99 | 与每条电离通道一一配对的 Saha/Klein-Rosseland 详细平衡逆过程 | C |
| ArII_RR_C / ArII_DR_C / ArIII_RR_C / ArIII_DR_C | 2 / 2 / 1 / 1 | 仅沿用 ATM-01 已选通道的显式 C 级参数化假设 | C |
| 明确省略：无 A 的 NIST Ar II 辐射对 | 40 | 不补零；见 AKD-28 误差预算情景 | omitted |
| 明确省略：NIST/ADF 能量次序冲突 Ar II 跃迁 | 40 | 不做最近能量重映射；见 AKD-24/28 审计与情景 | omitted |

## 2. AKD-24 速率转换、详细平衡与温度策略

- 转换/详细平衡已抽为 `scripts/ar_cr_rate_conversion.py` 的独立函数，并由 `tests/test_akd24_rate_conversion.py` 覆盖：`maxwellian_excitation_rate_from_effective_strength` 显式乘 `exp(-gap_adf/Te)` 并转 m³/s；`maxwellian_deexcitation_rate_from_effective_strength` 与 `detailed_balance_deexcitation_rate` 一致；`classify_adf_nist_transition` 对能量次序冲突只排除、不重映射。
- 40 对 NIST/ADF 能量次序冲突全部逐对记录于 `akd24_energy_order_conflict_audit.csv`（decision 均为 `exclude_pending_manual_mapping`），未并入基线过程。
- 温度/外推策略写入 `construction_metadata.temperature_policy`：模型网格 1.0–4.5 eV（15 点）；ADF04 对 Upsilon 在原生温度网格上线性插值，ADF07 在原生 0.6–4000 eV 表上 log-log 插值，均做越界硬失败检查；Puech 截面用既有 `ngfsrdw_stepwise` 求积，覆盖概率尾与求积误差有上限记录；禁止平直外推。

## 3. AKD-25 Puech/ADF07 实接、FAC 与分支

- Ar I 基态电离改用经清单 SHA 校验的 ADF07 `dere07_ar.dat` selection-1 全温度曲线；`ca09_ar.dat` 作为独立对照（`dere07/ca09` 中位比 0.138）。本地 Puech 文件中的 1 条 Ar 基态 IONIZATION 块接入独立交叉核对（1–4.5 eV 与 `dere07` 比值中位 0.829、范围 0.459–0.953），只作为交叉核对，不重复计为第二条速率。
- Ar II 核对了 `szd97_ar_ar1.dat` 的初态/末态信息：selection 1/2/3 分别对应 Ar II ground `2P`、`4D`、`4F` 初态，I.P. 27.637/11.272/9.944 eV；修正了 excited-term 阈值不应再减初态能量的错误。全曲线接入 ground/4D/4F 对应目标态，其余 Ar II 态仍为 profile-shifted C 级。
- ADF07 末态 Ar III 未分辨（`*`）：默认按基态 `3P` 精细结构统计权重 9:3:1 分支到 `ArIII:T01/T02/T03`，每条分支独立生成配对 TBR，总前沿速率守恒。分支敏感性覆盖 `all_T01`、`uniform_3p`、`statistical_ground_config`，2 eV Ar III 分数变化约 `4.1796\times 10^{-2}\to 4.1798\times 10^{-2}`，top-8 线最大相对变化小于 `10^{-6}`。
- FAC 配置收敛沿用 AKD-18 本地输出审计：Ar I/II/III 电离匹配 2/10/13 条，rate 列中位相对差 2.40%/1.23%/1.96%，最大 2.60%/4.29%/3.03%；仍是独立理论配置检查，未映射为逐态速率。

## 4. AKD-26 RR/DR/TBR

- 129 条电离通道与 129 条 TBR 通道一一配对（`all_ionization_channels_paired=true`）；TBR 按每条电离分支的同一阈值与简并度做详细平衡逆过程。
- 态分辨 RR/DR 仍仅为 ATM-01 已选 ArII/T01、T02 与 ArIII/T01 的 6 条显式 C 级参数化通道；未把速率任意平分到其他态。本地无经验证的 Arnold et al. Ar+ DR 拟合文件，未编造或静默导入文献数值；本地 ADF11 `scd89/acd89` 有效系数未被混入态分辨 CR 速率，避免重复计数。
- 2 eV 参考条件下显式通道总复合汇（`total_effective_recombination_coefficient_m3_s`）为 `2.7044\times 10^{-18}` m³/s，仅作为当前态分辨速率集合的汇总量，不等于 ADF11 有效系数。

## 5. AKD-27 固定 ne 与准中性自洽

- 固定外部电子浴模式保留：参考条件 2 eV、`n_e=10^{17}` m⁻³、总氩 `10^{18}` m⁻³ 下，稳态电荷分数 Ar I/II/III 为 0.347091/0.611112/0.041797，线性残差 `3.19\times10^{-20}`；1–4 eV 稳态均守恒、非负，残差小于 `10^{-17}`。
- 准中性模式联立总氩密度求 `n_e=n_{\mathrm{ArII}}+2n_{\mathrm{ArIII}}`：扫描 4 个总密度（`10^{17},5\times10^{17},10^{18},10^{19}` m⁻³）×15 个 Te 点共 60 点，59 点收敛；`10^{17}` m⁻³、1.0 eV 的低 ne 根落在矩阵秩有效区间以下，明确记为 `root_not_found_within_rank_valid_bracket`，未伪造根。其余点电荷相对误差最大约 `1.1\times10^{-9}`，固定 ne 与准中性稳态逐态最大相对差主要为极小幅值态敏感，相对范数差最大约 `2.2\times10^{-5}`。
- 2 eV 总密度 `10^{18}` m⁻³ 准中性解：`n_e=6.9535\times10^{17}` m⁻³，Ar I/II/III 分数 0.346919/0.610816/0.042265；3 eV `n_e=1.9025\times10^{18}`、Ar III 0.9040；4.5 eV `n_e=1.9965\times10^{18}`、Ar III 0.9965。高 Te 由封闭 Ar III 边界主导，不能当作无 Ar IV 的已验证预测。
- 瞬态守恒偏差显式报告，不用归一化掩盖：固定 ne 100 s 分段传播在每步投影前最大相对质量偏差 `5.01\times10^{-8}`、末步 `2.57\times10^{-8}`，200 步完全不投影漂移 `4.91\times10^{-6}`，单步 `expm` 100 s 漂移 `4.68\times10^{-6}`；投影后守恒误差 `1.28\times10^{-16}`，100 s 相对稳态差 `1.99\times10^{-7}`。
- 准中性刚性瞬态用 BDF 含解析 Jacobian 不投影积分：初始 Ar II 分数 0.001/0.01/0.1/0.5 积分至 100 s 均到达准中性根，末态相对差 `1.31\times10^{-9}\text{--}1.37\times10^{-9}`，未投影质量误差 `1.12\times10^{-9}\text{--}1.18\times10^{-9}`，最小布居非负；初始 0 电离因无电子种子（`n_e=0`）停留在平凡中性平衡，单独标记不比较。

## 6. AKD-28 辐射拓扑、缺失 A、亚稳态与逐层检查

- 122 条辐射线：31 个上态具有选中 A 值，22 个态无选中辐射 A；分支比求和最大误差 `1.1\times10^{-16}`；真空波长与 NIST observed/Ritz 波长比较中位差 `2.63\times10^{-5}` nm、最大 1.0019 nm（对应已知 Ar III 1S0 映射大能隙差）；参考条件下总辐射光子通量 `1.617\times10^{19}` m⁻³ s⁻¹。
- 40 对无 A 的 NIST 对：波长覆盖 59.77–1395 nm，其中包含部分可见/近红外线；在“缺失 A 取同一上态已知 A 总和（否则取该物种中位已知 A）”情景下，2 eV Ar III 分数由 0.04180 降至 0.01280，top-8 线最大相对变化 88.95%；该情景只是误差预算上界，不是目录数值，说明缺失 A 对当前模型影响不可忽略，必须在人工审查后补齐而不是视而不见。
- 40 对能量次序冲突：按 ADF 排序与 ADF 能隙构造 80 条情景过程，2 eV Ar III 分数变为 0.03806，top-8 线最大相对变化 12.29%；仅作为情景边界，未并入基线。
- 亚稳态/共振捕获：识别 Ar I `T02`（4s 3P2）与 `T04`（4s 3P0）为亚稳态；对 Ar I 至基态共振线施加逃逸因子 0.3/0.1，对亚稳态到基态施加有效输运/淬灭率 `10^3\text{--}10^6` s⁻¹ 情景扫描。共振逃逸因子 0.1 时 top-8 线最大变化 `7.7\times10^{-7}`；淬灭率 `10^6` s⁻¹ 时亚稳态分数由 `2.58\times10^{-6}` 降至 `2.98\times10^{-7}`，top-8 线最大变化 `1.98\times10^{-5}`；当前参考条件下影响较小，但模型未含真实几何/输运，结论仅限情景。
- 逐层能级检查：对 Ar II 按能量截断逐层加入（13.5/16.5/17.0/17.3/18.0/21.0 eV，保持 Ar I 与 Ar III 目标态完整），关键 top-8 线在 17.0–18.0 eV 层仍有最高约 87.99% 相对差，直到完整 53 态才闭合；说明当前 53 态上限下关键谱线尚未达到能级集收敛，继续扩大需要新的状态身份人工批准与额外数据，未伪造收敛。

## 7. AKD-29 统一研究数据集与合成正向光谱

- 构造并写出 `AtomicKineticDataset`（snapshot `akd-ar-cr-full-research-53state-v1.0.0`）：53 能级、122 辐射跃迁、1368 个动能过程（122 辐射以外全部非辐射过程），6 个来源记录；`akd29_atomic_kinetic_dataset.json` 通过 schema 校验并记录哈希。
- 复用既有 `atomic_cr_spectrum`、`compute_physical_broadening`、`gaussian_ilsf` 接口生成 300–900 nm 真空网格（0.05 nm 步长）合成光谱：98 条可见/近红外线，气体温度假设 500 K，仪器 Gaussian ILSF FWHM 0.1 nm；同时输出能量辐亮度（W m⁻² sr⁻¹ m⁻¹）与光子辐亮度（photons m⁻² sr⁻¹ s⁻¹ m⁻¹）。
- 内部前向核对：`atomic_cr_spectrum` 与线表积分辐亮度最大相对差 `3.85\times10^{-16}`；仪器卷积前后总能流相对守恒误差 `1.20\times10^{-16}`，光子总能流 `1.23\times10^{-16}`；积分总能量辐亮度 `1.804\times10^{-3}` W/m²/sr，积分光子辐亮度 `4.0796\times10^{15}` photons/m²/sr/s。代表线包括 Ar I 811.75、750.59、751.67 nm 与 Ar II 434.93、480.74、442.72 nm 等（10 条明细见 `akd29_visible_nir_lines.csv`）。尚无实验光谱验证，结果仅内部一致性/正向校验。

## 8. AKD-30 运行绑定、测试与重放

- 权威运行 `69d6a7cb38a7` 使用系统签发唯一 ID；`provenance` 与 `akd30_run_manifest.json` 绑定代码（6 个文件）、输入（目标态、NIST、OPEN-ADAS 清单与 8 个本地原始文件 SHA、LXCat、FAC 摘要）、模型配置、模型身份哈希与 18 个产物哈希；清单与摘要输出位于 `outputs/akd01-akd07/runs/akd23-69d6a7cb38a7/`，跟踪摘要 `docs/AKD_19_23_CR_FULL_SUMMARY.json` 现对应 AKD-24—30 扩展运行。
- 本地科学重放 `python -m scripts.replay_akd24_30_research`（replay `cd4d6d4f3590`，fresh run `ab131b675541`）：16 项检查全部通过（状态/过程/等级/线数、稳态与瞬态数值、准中性状态和分数、缺失 A/冲突计数、数据集计数、前向校验、模型身份、18 个产物哈希验证），`overall_passed=true`；重放不覆盖跟踪摘要，也不自动修改审查状态。
- ATM-13 claim registry 修复：`build_convergence(..., run_dirs=fresh_dirs)` 生成的 claim registry 现在使用实际 replay 新 run ID 与新输出路径（`run_dirs`），不再错误绑定历史 run；`replay_atm08_atm13` 以语义字段/数据文件 basename 与“claim run_id 必须等于实际 fresh run_id”双检，历史跟踪 registry 仍保留历史权威 run ID。完整 ATM-08—13 重放 `768fcae8f38d` 通过（223.67 s，`claim_registry_matches_tracked=true`、`claim_registry_bound_to_actual_replay_runs=true`，fresh convergence `0512b95f5142`，无失败检查点/无未重放原因）。
- 数据无关数值测试：新增 `tests/test_akd27_quasineutral_numeric.py`（log-log 外推拒绝、电荷权重与分支守恒、传播诊断）与扩展 `tests/test_akd24_rate_conversion.py`（阈值因子、详细平衡、冲突分类），与既有 CR 摘要测试合计 7 passed；ATM-13 定向测试 3 passed。常规全栈验证 `python -m arspectwin.verify` 通过：Ruff 全库通过、mypy 506 文件无问题、后端 43 passed、前端 lint 0 警告/0 错误且生产 build 成功；冻结 `contract_v2.py` blob 仍为 `7a450905fba892d1a7f920458a69256384c46160`。

## 9. 验收状态与未闭合风险

| 项目 | 状态 | 说明 |
|---|---|---|
| AKD-24 转换/详细平衡/冲突审计 | 完成（研究） | 独立函数与测试通过；40 对逐对排除；温度外推策略写入元数据 |
| AKD-25 Puech/ADF07 实接与分支/FAC 对照 | 完成（研究） | 全曲线接入 ground/4D/4F，初态阈值已核正；Puech 作交叉核对；FAC 配置检查引用 AKD-18 |
| AKD-26 RR/DR/TBR 来源与配对 | 完成（研究） | 129 对电离/TBR 全配；未混用 ADF11；无 Arnold 本地拟合，未编造 |
| AKD-27 固定 ne / 准中性 / 瞬态 | 完成（研究） | 59/60 QN 点收敛，1 个低 ne 根因秩边界报失败；投影前/不投影漂移显式报告 |
| AKD-28 辐射拓扑/缺失 A/亚稳态/逐层 | 完成（研究，含明确缺口） | 缺失 A 与冲突双侧情景预算；亚稳态情景影响小；53 态上限下关键线未收敛 |
| AKD-29 统一数据集与合成光谱 | 完成（研究） | schema 通过；内部前向与能流守恒通过；无实验验证 |
| AKD-30 溯源/重放/ATM-13 修复 | 完成（研究） | 唯一 run + 清单哈希；AKD 重放与 ATM-13 完整重放通过；审查状态 pending，不自动完成 |

未闭合风险：缺失 A 情景显示 NIST 缺失 A对 top-8 线影响可达约 89%，需要人工补齐；40 对能量次序冲突需人工映射；Ar II/Ar III 态映射、Ar III 1S0 能隙、C 级跨电荷近似与 Ar III 封闭边界仍主导高 Te 结果；逐层检查显示当前 53 态能级集尚未收敛；FAC 绝对单位/近阈共振/更大 CI 空间仍未完成；无实验验证或生产准入。下一轮需固定当前提交做全新只读独立科学审查（审查报告绑定实际 commit/run ID），再决定推送/合并/后续数据补齐。

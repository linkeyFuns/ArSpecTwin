# ATM-08：物理基线重建与原子动力学审查报告

日期：2026-12-23。分支：`codex/atm08-atm13-research-convergence`。权威本地 run：`a08c08c08c08`（`outputs/paper01-atm08-atm13/atm08-runs/a08c08c08c08/`，不入库）。全部为 E3 理论/数值研究，旧生产模型、门禁、冻结契约不变。

## 1. 数据与假设来源审查

- 对齐模型：23 态（Ar I 15 + Ar II 8）、37 条辐射跃迁（31 Ar I + 6 Ar II）、152 条动力学过程（64 激发、64 退激发、10 电离、10 TBR、2 RR、2 DR）；`origin="synthetic"`，模型身份及假设见本地产物 `atomic_provenance_audit.json`。
- 公开参考参数：Ar I 15 个能级与 29 条 4p→4s 跃迁（NIST ASD 5.12 对齐快照）；Ar I 14 条基态通道、34 条逐级与 6 条 4s 混合的拓扑。
- 人工理论假设：全部 152 条速率均为参数化 k0/公式假设；Ar II 8 态能量/波长/A 与碰撞速率均为合成代表值；2 条共振逃逸分支使用假设 `beta_1s4=0.01`、`beta_1s2=0.1`；10 条电离分支权重与 10 条 Saha 逆 TBR 通道为显式假设。
- 数值夹具/缺失：1e18 m⁻³ 总氩参考库存、0.05 m 光程、128 像素合成仪器；Ar II 逐态碰撞/电离、Ar I 4s/4p 逐态电离、4s/4p→基态电子淬灭、4p 态混合、Ar II→Ar I 复合及 Ar III 边界均缺失。
- 电子密度与总氩关系：`n_e` 是外加电子浴输入；模型 `quasineutral_electron_density_m3` 为电荷账本诊断量，不是自洽反馈；总氩库存由理想气体关系 `N_Ar = p/(k_B T_g)` 计算（`T_g` 不是电子温度）；`p = N_Ar k_B T_g`。
- Paschen 记号：`ArI:4s1..4s4 = 1s5,1s4,1s3,1s2`；`ArI:4p1..4p10 = 2p10..2p1`。完整映射表与能量/简并度见 `atomic_provenance_audit.json`。

## 2. 准中性参数空间扫描

- 扫描：初始 144 个状态 = 8 个 Te（1.0–4.5 eV）× 6 个气压（1–1000 Pa）× 3 个气体温度（300/600/1000 K），再在可行区域自适应加密 36 个状态，共 **180 个实际状态**。
- 方法：仅调用现有 `solve_atm01_steady`；对每个 (Te, N_Ar) 在允许电子密度区间搜索并二分求解 `q_ArII(n_e) - n_e = 0`；不修改生产求解器或公式。
- 结果：**141 个准中性候选**（相对残差 < 1e-4，`n_e ≤ N_Ar` 且位于模型电子密度适用域），**39 个无根状态**，失败原因均为 `root_above_ne_search_max`（高总氩库存/低温下所需自洽电子密度超过模型上限或搜索上界）；未降低物理要求伪造成功。
- 候选域范围：Te 1.0–4.5 eV、压力 1–1000 Pa、气体温度 300–1000 K、总氩 7.24×10¹⁹–2.41×10²³ m⁻³、自洽 n_e 1.15×10¹⁵–8.96×10²¹ m⁻³（模型数据适用域为 Te 1.0–4.5 eV、电子密度 1e15–1e22 m⁻³）。
- 外部电子浴域与模型数据适用域分别登记在 `summary.json`；模型数据适用性按自洽根电子密度单独判别，不用总氩库存替代。

## 3. 产物与证据

- `quasineutral_scan.csv`（180 行，含判断、失败原因、n_e、电离度、残差与守恒误差）；
- `populations_all_cases.csv`、`line_radiances_all_cases.csv`（全部可解状态的 23 态布居与 37 条理论谱线）；
- `representative_cases.csv`；`atomic_provenance_audit.json`；`summary.json`；
- 图稿（v2 样式，150 mm、Times New Roman 数学字体）：`fig08_quasineutral_domain`、`fig08_population_fraction`、`fig08_representative_spectra`（SVG/PDF/PNG + SHA-256 写入 `summary.json`）。
- 测试：`tests/test_atm08_physics_baseline.py`（理想气体互逆、来源计数、准中性根与超库存失败记录）。

## 4. 科学结论与边界

1. 在当前参数化 23 态模型下，存在大范围（141/180 状态）自洽准中性候选；这些是**外部电子浴模型 + 理想气体中性库存**条件下的理论候选，不是真实放电实验验证。
2. 失败状态集中于高气压/低温导致的库存超出可解域，说明模型适用域必须同时检查 Te、n_e、总氩库存及准中性可解性，不能仅凭单一参数范围宣称有效。
3. 激发态与线强度随 Te/压力/库存变化显著；所有数值仍受参数化动力学假设限制，不能作为真实仪器或真实等离子体诊断精度结论。
4. 未修改生产求解器、公式、默认假设、容差、门禁或冻结契约；无 E4–E6 声明。

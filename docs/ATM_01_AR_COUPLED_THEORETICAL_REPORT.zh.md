# ATM-01：Ar I/Ar II 23 态耦合理论计算报告

日期：2026-12-22。分支：`codex/atm01-ar-coupled-theoretical`；起始基线：`main@75a3735`（PR #50 合并后）。本报告给出实际运行的理论计算结果；所有速率均为明确声明的参数化理论假设，不是实测氩碰撞数据，也不是已准入的真实 Ar 耦合 CR 动力学。证据身份保持 E2/E3 合成理论计算，未开展 E4–E6 实验验证；`EXP-AR-v1.0.0`、层 D、`m2_eedf` 与冻结契约状态均未改变。

> **ATM-02R 修正说明（2026-12-22）**：本文记录 ATM-01 初始整改与 PR #51 合并时的 v1 模型基线（64 过程/27 跃迁，运行目录 `runs/13154693a704`）。此后 ATM-02R 将默认预设对齐到公开 M2/NIST 的 15 态中性拓扑、29 条辐射分支、完整 10 通道电离-TBR 配对与 152 过程/37 跃迁（v2），并修正 TBR 模式与数值可信度标记；修正前后数值差异、对齐后 ATM-01 全量重跑（`runs/500aecfdce97`）与当前科学结论以 `docs/ATM_02R_MODEL_FUSION_REPORT.zh.md` 为准。

## 1. 本轮交付摘要

1. 新增可求解的科研用 23 态 Ar I/Ar II 耦合理论预设：`src/arspectwin/simulate/ar_coupled_theory.py`。模型含 Ar I 15 态（基态 + 4 个 4s + 10 个 4p）与 Ar II 8 态（2 个基组态 + 3 个 4s + 3 个 4p），共 23 态、64 条动力学过程、27 条辐射跃迁；每个过程有独立来源记录、单位、温度/密度适用域与生成公式标记，数据集 `origin="synthetic"`，无准入回执。
2. 在现有耦合 CR 工作台 `backend/coupled_cr_workbench.py` 的既有 simulate/scan/sensitivity 请求中接入 `preset="atm01_ar_coupled_23state"`，默认三能级夹具行为保持不变；未新增独立工作台或并行求解器。
3. 新增实际计算脚本 `scripts/run_atm01_coupled_theory.py`，完成 ATM-01A–H 全部计算并生成 CSV、JSON、NPZ、8 组图谱（PNG/PDF/SVG）和校验摘要；每次运行签发独立 `run_id` 并写入 `reports/atm01-ar-coupled-theory-20261222/runs/<run_id>/`（本地受管产物目录，不入库；本轮修正运行目录为 `runs/13154693a704`），失败或历史运行保留在原目录。
4. 新增定向测试 `tests/test_atm01_ar_coupled_theory.py`；未修改 `run_ar_scientific_closure.py`、冻结 `contract_v2.py`（blob 仍为 `7a450905fba892d1a7f920458a69256384c46160`）或任何生产物理公式/常数/容差/科学门禁。

## 2. 模型、假设与来源身份

### 2.1 态空间与过程拓扑

- Ar I：`ArI:g`、`ArI:4s1..4s4`（代表 1s5/1s4/1s3/1s2 顺序）、`ArI:4p1..4p10`（代表 2p10..2p1 锚定能量）。4s/4p 能量采用仓库既有公开锚定值，显示名称保留代表态身份。
- Ar II：`ArII:g1,g2`（3p5 2P° 双重态，0 与 0.177493 eV）、`ArII:4s1..3`、`ArII:4p1..3`；Ar II 能级与全部 Einstein A 为原创建模假设，不声称来自已准入 NIST/LXCat 数据。
- 过程：Ar I 基态→4s 与 4s→4p 电子碰撞激发及详细平衡退激发；Ar I 基态/4s→Ar II g1/g2 逐级电离与末态分支；Ar II g1/g2→Ar I 的 RR、DR 与 TBR 假设通道；Ar II 同种电荷内 g1–g2、g→4s、4s→4p 碰撞激发/退激发；4p→4s 辐射分支及 4s→基态辐射/有效逃逸衰减。
- 电离末态分支：默认 `f(ArII:g2)=0.35`、`f(ArII:g1)=0.65`，并在每个电离过程公式中显式记录阈值与分支。TBR 通道通过 Saha–Boltzmann 逆关系与对应电离通道构造，使正逆速率在平衡下自洽，而不是独立随意赋值。

### 2.2 参考函数与倍率参数

所有速率均为电子温度的函数表（0.5–6.0 eV 网格，适用域 1.0–4.5 eV；适用密度 `1e15–1e22 m^-3`，Maxwellian 电子分布），参考函数如下（`T_ref=2.0 eV`）：

- 激发：`k_exc(T) = alpha_family * k0_family * sqrt(T/T_ref) * exp(-dE/T)`；退激发严格按详细平衡 `k_deexc(T) = (g_lower/g_upper) * k_exc(T) * exp(dE/T)` 生成。
- 电离：`k_ion(T) = alpha_family * f_final * k0_family * sqrt(T/T_ref) * exp(-chi_channel/T)`，`chi_channel` 含末态 Ar II g2 激发能偏移。
- 辐射复合：`k_rr(T) = alpha_rr * k0_rr * (T/T_ref)^(-0.5)`。
- 双电子复合：`k_dr(T) = alpha_dr * k0_dr * exp(-0.5 * ((sqrt(T)-sqrt(1.8))/0.9)^2)`。
- 三体复合：`k_tbr(T) = alpha_tbr * k0_tbr * (g_ArI/(2*g_ArII)) * (2*pi*m_e*e*T/h^2)^(-3/2) * sqrt(T/T_ref) * exp(chi_channel/T)`（与对应电离分支构造，参考 `k0_tbr=3e-16` 仅作为有效标度参数）。
- 全部基准 `k0` 与倍率见 `reports/atm01-ar-coupled-theory-20261222/config.json` 及 `dataset/atm01_ar_23state_dataset.json`；数据集 SHA-256 身份为 `sha256:4a4025746de9c1e3c846f1bff14165fd8c55f9a21de0ec427aba217fc6c8bb32`。

这些公式与参数是可扫描、可追溯的**理论假设**，不能用于声称真实 Ar 动力学已验证或生产模型已批准。

## 3. 实际理论计算结果

以下数值均为 `scripts/run_atm01_coupled_theory.py` 在基准工况（`Te=2.0 eV`, `ne=1e17 m^-3`, 总氩库存 `1e18 m^-3`, 路径长度 `0.05 m`, 光学薄）实际求解得到；全部图谱在 `reports/atm01-ar-coupled-theory-20261222/atlas/`。

### 3.1 ATM-01A 23 态稳态布居与电荷收支

基准稳态结果：Ar I 分数 `0.8771846`，Ar II 分数 `0.1228154`，平均电荷 `0.1228154`；准中性诊断电子密度 `1.22815e17 m^-3`（仅作为固定外加 `ne` 下的电荷账本诊断，不是自洽电子密度求解）。稳态相对残差 `2.63e-20`，元素守恒相对误差 `0`，所有布居非负。

| 代表态 | 布居密度 (m^-3) | 占总氩分数 |
| --- | --- | --- |
| `ArI:g` | 8.721374e17 | 0.87214 |
| `ArI:4s1` | 2.915953e15 | 2.916e-3 |
| `ArI:4s3` | 2.130789e15 | 2.131e-3 |
| `ArI:4s2` | 2.501650e11 | 2.502e-7 |
| `ArI:4p1` | 1.182593e10 | 1.183e-8 |
| `ArI:4p2` | 1.242217e10 | 1.242e-8 |
| `ArII:g1` | 8.428561e16 | 0.08429 |
| `ArII:g2` | 3.852977e16 | 0.03853 |
| `ArII:4s1` | 4.484262e8 | 4.484e-10 |
| `ArII:4p1` | 3.662552e2 | 3.663e-16 |

完整 23 态布居见 `atm01a_steady_populations.csv`。在当前假设下，Ar II 可见发射上态 4p 的稳态布居很小（`~1e2 m^-3`），导致 Ar II 可见线绝对辐亮度远低于 Ar I 4p→4s 线；这是参数化弱 Ar II 激发速率的直接结果，不是数值失败。

### 3.2 ATM-01B 光谱正演

基准光谱含 `ArI`、`ArII` 分量与 `mixed = ArI + ArII`（逐点加和误差 `< 1e-9`），输出 `atm01b_spectrum.csv/.npz`。主要发射线积分辐亮度：

| 跃迁 | 真空波长 (nm) | 积分辐亮度 (W m^-2 sr^-1) |
| --- | --- | --- |
| `ArI:4p1->4s1` | 912.5471 | 5.121379e-4 |
| `ArI:4p2->4s1` | 811.7542 | 4.233287e-4 |
| `ArI:4p5->4s1` | 763.7207 | 4.288498e-4 |
| `ArI:4p10->4s4` | 750.5934 | 1.737788e-8 |
| `ArII:4p1->4s1` | 476.4870 | 6.075327e-11 |
| `ArII:4p2->4s2` | 480.6020 | 1.253918e-11 |
| `ArII:4p3->4s3` | 487.9860 | 1.247380e-11 |

逐线解析公式与 `atomic_cr_spectrum` 输出的最大相对差异 `2.69e-16`；Gaussian 展宽积分数值收敛（10001/20001/40001 网格）相对误差从 `3.99e-6` 降至 `2.40e-14`、`5.61e-15`。

### 3.3 ATM-01C / ATM-01D 温度与密度扫描

二维稳态网格共 48 个工况：`Te = [1.0, 1.5, 2.0, 2.5, 3.0, 4.0] eV` 与 `ne = 1e16..1e20 m^-3` 的 8 个对数点。Ar II 分数在 48 工况中从 `3.6e-5`（1 eV 低电离）到 `0.92`（4 eV）；独立 Te 扫描（`ne=1e17`）关键点：

| Te (eV) | Ar II 分数 | Ar I 811.8/912.5 比值 | Ar II 476.5/480.6 比值 |
| --- | --- | --- | --- |
| 1.00 | 3.61e-5 | 0.7597 | 0.5440（4p 低于求解器截断阈值，比值不可用） |
| 1.50 | 0.00841 | 0.8037 | 8.1817 |
| 2.00 | 0.12282 | 0.8266 | 4.8451 |
| 2.50 | 0.4399 | 0.8407 | 3.5384 |
| 3.00 | 0.7177 | 0.8502 | 2.8706 |
| 4.00 | 0.9201 | 0.8622 | 2.2101 |

密度扫描（`Te=2.0 eV`, `ne=1e15..1e20`）显示 Ar II 分数在 `1e15–1e18` 基本维持 `0.1228`，在 `1e20` 升至 `0.1300`；Ar I 811.8 nm 线辐亮度随 `ne` 从 `4.23e-6` 近似线性增至 `4.27e-1 W m^-2 sr^-1`，而 Ar II 476.5 nm 从 `6.08e-15` 增至 `6.39e-5 W m^-2 sr^-1`，反映低 `ne` 下 Ar II 激发上态由碰撞产生、随 `ne` 近似线性增强的竞争机制。

### 3.4 ATM-01E 速率倍率敏感性

在基准工况下分别将 8 个过程族倍率 alpha 从 `0.1` 扫至 `10`（`1, 0.3, 1, 3, 10` 五点，共 40 次求解），对数灵敏度 `d ln(output)/d ln(alpha)`：

| 过程族 | Ar II 分数 | Ar I 811.8 nm 线 | Ar II 476.5 nm 线 |
| --- | --- | --- | --- |
| excitation | +0.273 | +0.674 | +0.273 |
| stepwise_excitation | -0.262 | +0.337 | -0.262 |
| ionization | +0.271 | -0.063 | +0.271 |
| stepwise_ionization | +0.503 | -0.166 | +0.503 |
| rr | -0.720 | +0.110 | -0.720 |
| dr | -0.150 | +0.020 | -0.150 |
| tbr | ~0（-4.6e-10） | ~0 | ~0 |
| ar2_collisions | ~0（1.2e-8） | ~0 | +2.00 |

结果表明：在当前低激发 Ar II 参数化下，Ar II 丰度主要受 RR 与逐级电离控制；Ar I 811.8 nm 绝对强度对基态激发与逐级激发敏感；Ar II 可见线主要响应 Ar II 内部碰撞激发（倍率弹性为 2，源于其上态逐级激发占主导）。TBR 参考速率在基准密度域内作用极弱，需在专门高密度/大倍率扫描下才显现：`Te=2 eV, ne=1e21 m^-3, alpha_tbr=1e8` 时 Ar II 分数由 `0.1785` 降至 `0.00095`，而 `alpha_tbr=1` 或 `1e4` 时变化 `<= 2%`；高密度 TBR 敏感性完整表见 `atm01e_tbr_high_density_scan.csv`。

### 3.5 ATM-01F 机制消融

基准 Ar II 分数 `0.1228`，Ar I 811.8/912.5 比值 `0.8266`；移除通道后的主要变化（完整表 `atm01f_ablation.csv`）：

- 移除逐级激发（4s→4p 正逆通道）：Ar II 分数升至 `0.2465`；由于 4p 上态失去碰撞布居来源，全部 Ar I 4p→4s 线降至零，比值记为 0（不可判定）。这明确说明该模型中的 Ar I 可见线依赖于逐级激发。
- 移除逐级电离（4s→Ar II）：Ar II 分数降至 `0.0376`，Ar I 4p 辐亮度上升；总 Ar I 线辐亮度由 `0.01726` 升至 `0.01909 W m^-2 sr^-1`。
- 移除 RR：Ar II 分数升至 `0.5715`，Ar II 476.5 nm 辐亮度升至 `2.827e-10 W m^-2 sr^-1`（约 4.7 倍）；移除 DR 时 Ar II 分数小幅升至 `0.1353`。
- 移除 TBR：与基准在显示精度内一致；移除 Ar II 内部碰撞：Ar II 线几乎全部归零而电荷分数基本不变；移除 Ar I 共振态有效逃逸衰减（4s2/4s4→基态）：Ar II 分数升至 `0.3417`，说明共振态辐射陷阱假设对电离收支影响显著。

### 3.6 ATM-01G 脉冲/余辉瞬态

初始为 `1e18 m^-3` 纯 Ar I 基态；脉冲阶段 `Te=3.0 eV, ne=3e17 m^-3, 2 s`，余辉阶段 `Te=1.0 eV, ne=3e16 m^-3, 28 s`。使用既有 `evolve_coupled_cr` 以 `dt=0.01 s` 分段推进（每段后仅将微小 expm 舍入漂移投影回总氩库存，最大段守恒误差 `5.2e-11`），得到 17 个采样时刻：

- 脉冲结束（2 s）：Ar II 分数 `0.7125`；余辉 10 s 降至 `0.2853`，20 s 降至 `0.0909`，30 s 降至 `0.0290`。
- Ar I/Ar II 谱线辐亮度随脉冲建立与余辉复合同步演化；完整时间序列在 `atm01g_transient_populations.csv`、`atm01g_transient_line_radiance.csv` 与 `atm01g_transient_states.npz`。

### 3.7 ATM-01H 与 Boltzmann、15 态 M2 CR 比较及 Ar III 截断

在 `Te=2.0 eV, ne=1e17 m^-3, n_Ar=1e18 m^-3` 下比较（`atm01h_model_comparison.csv`）：

| 模型 | Ar I 4p 总布居 (m^-3) | 说明 |
| --- | --- | --- |
| 23 态耦合 CR | 1.10487e11 | 参数化假设网络自洽稳态 |
| 独立 Boltzmann (Te=2 eV，与 23 态同 Ar I 总量) | 4.02556e16 | 仅按能级统计权重与温度分配 |
| 公开 15 态 Ar I M2 Maxwellian CR | 3.20740e10 | 复用现有公开源与 `calculate_m2_source`，`simulation_assumption_only` |

23 态与 M2 的 Ar I 4p 总量比值为 `3.44`，Boltzmann 比 M2 高约 `1.26e6` 倍；Ar I 4p 相对分布相关系数：23 态 vs M2 `0.285`，Boltzmann vs M2 `0.658`；10 nm 带宽积分谱形相关系数：23 态 vs M2 `0.467`，Boltzmann vs M2 `0.526`。M2 使用空气坐标而本模型使用真空坐标，故谱形比较只在 10 nm 分箱积分上进行，不做点对点峰位归属。

Ar III 截断采用开放反应器近似：仅从 Ar II g1/g2 按 0.65/0.35 分支权重施加一阶损失 `k_ArIII * ne`，同时向 Ar I 基态补给恒定通量 `1e17 m^-3 s^-1`，记录归一化保留分数与加权损失通量闭合（`atm01h_ar_iii_truncation.csv`）：`k=0` 时 Ar II 保留分数 `0.1228`；`k=1e-18 m3/s` 时 `0.1046`；`k=1e-17` 时 `0.0447`；`k=1e-16` 时 `0.00666`。加权损失通量 `0.65*loss_frequency*n_g1 + 0.35*loss_frequency*n_g2` 与补给通量 `1e17 m^-3 s^-1` 的最大相对闭合误差为 `5.25e-13`（旧版把完整 `loss_frequency` 同时乘到两个基态，已修正）。这是有界的 Ar III 截断敏感性对照，不是 Ar III 能级动力学模型；真实 Ar III 边界需后续模型补充。

## 4. 数值与科学验收

`verification.json` 实测汇总：

- 23 态、64 条动力学过程、27 条辐射跃迁全部生成并成功求解；每个过程拥有独立来源记录，数据集身份哈希绑定。
- 48 个二维稳态工况 + 40 个倍率扫描 + 9 个消融工况全部通过非负性与守恒检查：最大相对稳态残差 `1.52e-17`，最大元素守恒相对误差 `5.12e-16`，最小布居 `0`（3 个 Te=1 eV 且低 Ar II 4p 的工况被规范求解器按 `1e-12*max` 负值裁剪阈值置零，已在文档和摘要中标记）。
- 独立稠密最小二乘参考解与生产求解器相对 L2 差异 `1.20e-9`；瞬态长时间极限（60 s，分段 expm）与稳态相对 L2 差异 `2.62e-10`、守恒误差 `1.28e-16`。
- 光谱积分收敛最终相对误差 `5.61e-15`；解析-数值单位一致性相对误差 `2.69e-16`。
- 默认工作台自适应源谱网格（`build_atm01_source_grid`，33323 点，最小间距 `9.30e-6 nm`、最大间距 `0.02167 nm`）验证：源谱积分相对解析谱线辐亮度误差 `9.66e-5`；逐像素源谱重建相对 L1 误差 `5.67e-5`、最大/峰值 `7.11e-5`；与 36139 点加密网格相比仪器期望计数相对 L1 误差 `8.96e-5`、最大/峰值 `1.04e-4`（旧版 0.5 nm 均匀网格存在严重欠采样，已修正为现有自适应网格能力）。
- 定向测试 `tests/test_atm01_ar_coupled_theory.py` 与既有耦合 CR 测试共 17 项通过；工作台既有测试 4 项通过；Ruff、mypy（503 源文件）、19 项架构守卫、`arspectwin.verify` 与教材校验通过。

科学边界：以上全部是**参数化理论假设结果**与 **E2 数学/数值验证、E3 合成闭环**；未进行真实实验比较（E4–E6），未授予生产物理模型批准。`EXP-AR-v1.0.0` 保持 `PAUSED/BLOCKED`，层 D 保持 `BLOCKED`，`m2_eedf` 保持 `unreviewed`，`contract_v2.py` 冻结 blob 保持不变。

## 5. 已知局限与下一里程碑建议

1. **参数化速率未做物理标定**：Ar I 4s/4p 锚定能量之外的 Ar II 能级、全部 Einstein A 与 64 条碰撞/复合速率均为声明假设；Ar II 可见线绝对强度对 Ar II 激发与可见分支 A 的假设高度敏感，不能当作真实等离子体预测。
2. **固定外部电子温度/密度**：未求解自洽电子能量/密度；准中性诊断只是电荷账本。
3. **低 Te 小布居裁剪**：Te=1 eV 时 Ar II 4p 布居低于规范求解器负值裁剪阈值，Ar II 476/481 比值在该区域不可用；后续应使用更高精度缩放或专门低密度子网处理。
4. **TBR/Ar III 边界**：基准参考 TBR 在 `1e15–1e20 m^-3` 域极弱，只有极大倍率或高密度才影响电荷分数；Ar III 仅做开放损失近似，下一阶段应明确 Ar III 态空间与逐级电离边界。
5. **下一里程碑 ATM-02**：在此 23 态预设上接入 Maxwellian/非 Maxwellian EEDF 对照、能隙口径与速率积分误差界；随后 ATM-03 构建批量理论光谱数据集、特征提取与异模型失配反演测试。

## 6. 复现命令与产物位置

```powershell
.venv\Scripts\python.exe scripts\run_atm01_coupled_theory.py
.venv\Scripts\python.exe -m pytest tests\test_atm01_ar_coupled_theory.py tests\test_v013a_coupled_cr_workbench.py tests\test_v011a_coupled_cr_engine.py -q
.venv\Scripts\python.exe -m ruff check .
.venv\Scripts\python.exe -m mypy src backend
.venv\Scripts\python.exe -m arspectwin.verify
```

工作台入口（现有契约，无新路由）：`GET /api/scene-lab/virtual/coupled-cr/status`；`POST /api/scene-lab/virtual/coupled-cr/simulate`、`/scan`、`/sensitivity`，请求体附加 `"preset": "atm01_ar_coupled_23state"` 即可使用 Ar 理论预设；默认不传或传 `"synthetic_two_level"` 保持原有三能级夹具行为。

产物目录：`reports/atm01-ar-coupled-theory-20261222/runs/13154693a704/`（本轮修正运行；每次运行自动新建唯一子目录，旧目录保留）

- 配置与数据：`config.json`、`dataset/atm01_ar_23state_dataset.json`
- 稳态与扫描：`atm01a_steady_populations.csv`、`atm01a_charge_balance.json`、`atm01cde_te_ne_grid_populations.csv`、`atm01cde_te_ne_grid_summary.csv`、`atm01c_te_scan.csv`、`atm01d_ne_scan.csv`
- 光谱：`atm01b_line_radiance.csv`、`atm01b_spectrum.csv/.npz`、`atm01b_spectrum_integration_convergence.csv`、`atm01b_workbench_grid_validation.csv`
- 敏感性与消融：`atm01e_rate_multiplier_sweep.csv`、`atm01e_log_sensitivity.csv`、`atm01e_tbr_high_density_scan.csv`、`atm01f_ablation.csv`、`atm01f_ablation_spectra.npz`
- 瞬态与比较：`atm01g_transient_populations.csv`、`atm01g_transient_line_radiance.csv`、`atm01g_transient_states.npz`、`atm01h_model_comparison.csv`、`atm01h_model_comparison_summary.json`、`atm01h_ar_iii_truncation.csv`
- 图谱：`atlas/atm01a_population_baseline.*`、`atm01b_spectrum.*`、`atm01c_te_scan.*`、`atm01d_ne_scan.*`、`atm01e_sensitivity.*`、`atm01f_ablation.*`、`atm01g_transient.*`、`atm01h_model_comparison.*`（各 PNG/PDF/SVG）
- 校验：`verification.json`、`summary.json`、`transient_pulse_afterglow.json`、`ar_iii_truncation_summary.json`

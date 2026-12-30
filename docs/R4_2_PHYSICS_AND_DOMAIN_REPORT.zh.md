# R4.2 氩等离子体物理模型完善与可信正演能力扩展报告

基线：`main @ 53096b6`（PR #84 已合并）。分支：`feat/r4-2-physics-and-domain`。负责人决策：`1A 2A 3A 4A`。

全部 4 套冻结模型资产（`crv12_306state`、`crv13_m10_explicit_560`、`crv13_mcelroy45_explicit_560`、`crv13_mcelroy250_internal_ar2`）、默认参考模型 `crv12_306state`、`EXP-AR-v1.0.0` 与 `contract_v2.py` 均保持**零改动**。

## 1. 新增的真实物理计算能力

- **WP1 版本化连续电子温度候选（Decision 1A）**：新增 L1 模块 [continuous_temperature.py](../src/arspectwin/kinetics/continuous_temperature.py)，保留 `frozen_default`（McElroy 15 节点策略）不变；新增 `continuous_upsilon_logte_v1` 与 `continuous_upsilon_te_v1` 两种自包含求值策略，无需回读原始 `ADF04` 文件：
  - 节点完全一致（`0.0` 相对误差）。
  - 128,345 对激发/退激发经有效碰撞强度 $\Upsilon(T_e)$ 成对重构，离网格详细平衡残差最大 $2.22\times 10^{-16}$ 。
  - 1,178 对电离/三体复合经 Saha–Boltzmann 阈值因子插值成对重构，离网格详细平衡残差 $0.0$ 。
  - 连续温度结果绑定独立 `condition_identity`，自动标为 `CONTINUOUS_TE_RESEARCH_CANDIDATE_ONNODE` / `OFFGRID`，**不继承**冻结节点的有限适用域结论。
  - 在 `crv13_mcelroy45_explicit_560` 上完成 12 个离网格准中性与固定 $n_e$ 求解，证据见本地 `reports/r4-2/continuous-te-audit.json`。
- **WP4 物理本征线型展宽候选（Decision 3A）**：新增 L6 适配器 [cr_broadening.py](../src/arspectwin/simulate/cr_broadening.py)，默认保持 `thin_gaussian_v1` 不变；新增可选 `physical_voigt_v1`：
  - 对应 $T_g$ 的热多普勒高斯展宽。
  - 与全模型辐射寿命一致的总自然展宽 HWHM（标注 `total_radiative_lifetime_hwhm`）。
  - 可选 Ar–Ar 范德瓦尔斯压致展宽与半经验斯塔克展宽（明确标注 `semi_empirical_scaling`）。
  - 对整个模型线表做 Voigt 有限窗积分，纳入中心位于窗外的线翼。采样谱按各价态记录弱线舍弃面积，预算为各价态入窗面积的百亿分之一。采样面积须与有限窗积分相差至多 0.02%，超过时加密，保留 300,000 区间上限。
  - 平坦响应、固定高斯线展宽函数的虚拟仪器通过高斯方差相加实现卷积，按卷积后最窄有效结构采样，并用既有像素积分算子输出期望计数。该观测模式含窗外入射线翼，具有独立计算身份。
- **WP5 波长分辨体发射系数与气体状态契约（Decision 3A）**：
  - 在 `CRForwardSpectrum` 中新增与光程 $L$ 无关的 `emissivity_W_m3_sr_nm` 与 `species_emissivity_W_m3_sr_nm`（ $\mathrm{W\,m^{-3}\,sr^{-1}\,nm^{-1}}$ ）。
  - 在 `CRResearchRequest` 中新增可选 `gas_temperature_K`、`pressure_Pa`、`pressure_eos`（`heavy_ideal_gas` 与 `two_temperature_ideal_gas`，含准中性耦合 `brentq` 求解），并在 `state_conversion` 中明确声明不引入压力相关动力学。
  - 在 `scripts/r4_forward_batch.py` 中绑定 `BATCH_IMPLEMENTATION_VERSION` 到 `job_id` 与 `.receipt.json`，防止算法升级后复用过时缓存。
  - 全链路贯通 Python、CLI、FastAPI REST、React 统一“氩 CR 模拟”工作区（含体发射系数曲线与 CSV 导出）及 OpenAPI 生成类型。
- **连续谱与自吸收可行性审查**：详见 [连续谱与自吸收审查](R4_2_CONTINUUM_AND_SELF_ABSORPTION_REVIEW.zh.md)。

## 2. 原子动力学数据缺口实质性推进（WP2，Decision 2A）

| 缺口项 | R4.2 核验与补算结果 | 单因素影响量化 | 准入状态 |
| --- | --- | --- | --- |
| FAC `MaxwellRate` 打印单位 | **已从 FAC 1.1.5 C 源码独立证实**（`interpolation.c::CIMaxwell`：`217.16/pi * 1e-10 = 6.9124e-9 cm^3/s` 对齐 `2/sqrt(pi)*a0^2*v_au`），确认 `.cir` 第 3 列单位为 $10^{-16}\,\mathrm{m^3\,s^{-1}}$ | — | 证据 `reports/r4-2/fac-unit-verification.json` |
| 7 对等能态碰撞 | 已在 `kinetic_data.py` 建立正式 `collisional_mixing` 零能隙契约（要求不同能级、 $\lvert\Delta E\rvert \le 10^{-12}\,\mathrm{eV}$ ），14 条有向过程 | 12 工况（1–3 eV，$10^{16}\text{--}10^{18}\,\mathrm{m}^{-3}$ ）最大布居 L1 差 $1.60\times 10^{-10}$ ，200–1100 nm 谱带相对差 $2.92\times 10^{-8}$ ，强线最大相对差 $3.93\times 10^{-6}$ | **负责人已批准（2026-12-29）**，已登记至注册表与资产清单，不继承主适用域 |
| T03 5 个候选终态 | 用已证实的 $10^{-16}$ 单位对 3 组电离/TBR（6 条过程）做单因素替换 | 三标准工况下最大价态分数差 $\le 4.87\times 10^{-8}\,\mathrm{pp}$ ，关键线相对差 $\le 5.31\times 10^{-10}$ | **负责人已批准（2026-12-29）**，已登记至注册表与资产清单（保留约 0.44 eV 偏移说明），不继承主适用域 |
| 14 条缺失 FAC 分支 | 实跑 WSL **FAC 1.1.5**（`Ar II 3p4.4p1/3d1 -> Ar III 3p4`，8.34 s，生成 208/240 非零块）：缺块严格集中在 `T02 (2J=2)`、`T03 (2J=0)` 与 `T05 (2J=0)` 末态，与 LSJ/母态耦合选择规律一致 | — | 需多组态 CI/自电离计算方可判断是否赋予非零速率；证据 `reports/r4-2/fac-missing-branches-run.json` |
| 9 个 Ar II 态专用电离/TBR | 对 54 条现有过程做 $\times 10$ 上界扰动灵敏度测试 | 三标准工况下最大价态分数差 $\le 8.98\times 10^{-7}\,\mathrm{pp}$ ，关键线相对差 $\le 2.64\times 10^{-8}$ | 非当前主线光谱驱动项 |
| 205 个新增 Ar II 态 | 完成 4 工况光谱/布居/级联贡献全量排序 | 205 态占 200–1100 nm 发射：6.25%（1 eV）→ 15.94%（1.5 eV）→ 22.90%（2 eV）→ 32.66%（3 eV）；Top-5 为 `L018`、`L017`、`L047`、`L027`、`L025` | 证据 `reports/r4-2/ar2-205-priority-ranking.json`；未强行装配 765 态 |

## 3. 独立外部验证（WP6）

外部验证位于 ADR-0031 独立验证层。更正后的证据文件为本地 `reports/r4-3/external-verification.json`。旧文件中的六工况 NumPy 求解仅属于内部数值对照。

- ColRadPy 1.1 直接读取 ADF04 并调用 `solve_quasi_static`。250 态单价态网络的六工况同矩阵布居分数 L1 差为 $4.80\times 10^{-16}$ 至 $1.50\times 10^{-15}$ 。ColRadPy 用自身速率换算并装配矩阵时，差值为 $1.95\times 10^{-6}$ 至 $4.98\times 10^{-6}$ 。结果对应闭合 Ar II 网络。
- **OPEN-ADAS ADF11 模型级对照（`model_comparison`，个人研究数据）**：与 `scd89_ar.dat` / `acd89_ar.dat` 比较 18 个工况稳态电离平衡：
  - 在 `strict-fixed`（1.0 eV，$10^{18}\,\mathrm{m}^{-3}$ ）工况下，Ar II/Ar I 比为 0.0327 vs 0.0435（`-0.125 dex`），最大价态分数绝对差仅 **0.0101（1.0 pp）**。
  - 在低密度（1.0 eV，$10^{16}\,\mathrm{m}^{-3}$ ）下差值为 `-1.18 dex`，量化了逐级电离/亚稳态分辨模型差异。

## 4. 负责人审批记录与待决策项

1. **已批准并登记（2026-12-29）**：本地候选 `crv13_mcelroy250_r42_zero_gap_candidate`（7 对等能态 `collisional_mixing`）已登记进 `configs/models/cr_model_registry_v1.0.0.json` 与 `configs/models/cr_data_manifest_v1.0.0.json`（`evidence_summary: null`，不继承父模型主适用域）。
2. **已批准并登记（2026-12-29）**：本地候选 `crv13_mcelroy45_r42_t03_candidate`（FAC 1.1.5 单位证实的 T03 3+3 通道，保留约 0.44 eV 能量排序偏移说明）已登记进注册表与资产清单（`evidence_summary: null`，不继承父模型主适用域）。
3. **已授权推送开 PR（2026-12-29）**：分支 `feat/r4-2-physics-and-domain` 推送至 `origin` 并向 `main` 提交 PR（不自动合并）。
4. **后续待决定**：是否在完成离网格同源截断收敛扫描后，将 `continuous_upsilon_logte_v1` 从研究候选提升至受控扫描范围；`physical_voigt_v1` 半经验斯塔克项继续保持默认关闭。

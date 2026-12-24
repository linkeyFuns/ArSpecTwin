# AKD-19—AKD-23 Ar CR-Full v1.0 研究原型报告

日期：2026-12-24。分支：`codex/ar-cr-full-v1-research`。研究运行：`akd23-c23d4e5f6a7b`。状态：研究原型（research-only），`production_admission=false`，未修改生产求解器、门禁或冻结契约；独立科学审查已由独立只读复验完成（Critical 0/Required 0，3 项非阻塞建议保留），见第 3 节。

## 1. 模型与证据等级

模型复用既有 `RateProcess` / `assemble_rate_matrix` / `solve_population` / `expm` 求解链，状态为 AKD-17 的 53 个研究候选目标态（Ar I 15、Ar II 33、Ar III 5），共 1358 个过程。

- **B 级（230 个过程）**：Ar I 本地 LXCat 54 对公开数据（108 过程）；122 对带 A 值的 NIST 选中态辐射跃迁（Ar I 31、Ar II 82、Ar III 9；Ar III 3 对多分量 A 值按分量求和并待人工复核）。
- **C 级（1128 个过程）**：
  - Ar II/Ar III 由 OPEN-ADAS ADF04 `ssh42` 选中态有效碰撞强度转换的激发/退激发：Ar II 488 对、Ar III 10 对。转换式为 `k_exc = 8.629e-6 * Upsilon / (g_lower * sqrt(T_K)) * exp(-gap_adf/Te)`（cm³/s），逆过程为 `k_deexc = (g_lower/g_upper) * k_exc * exp(+gap_adf/Te) = 8.629e-6 * Upsilon / (g_upper * sqrt(T_K))`（cm³/s）；**ADF04 ITYP=3 的 Υ 不含阈值 Boltzmann 因子，必须显式乘 `exp(-gap_adf/Te)`**。能隙统一采用 ADF04 能级差，与 NIST 目标态能隙差中位/最大：Ar II 0.358/1.089 eV、Ar III 0.367/2.243 eV；因 NIST/ADF 能量次序冲突排除 Ar II 40 对跃迁；ADF/NIST 映射尚未人工批准，故转换结果归为 C 级而非已验证 B 级。
  - Ar I→Ar II 电离：现有 ATM-01 profile-shifted 形式（C 级）；逆过程 TBR 由 `three_body_from_ionization` 做 Saha/Klein-Rosseland 详细平衡。
  - Ar II→Ar III 电离：以已校验哈希的本地 ADF07 `szd97` selection-1 在 2 eV 的未分辨末态项速率（1.497e-14 cm³/s）校准的 profile-shifted 形式（C 级）；末态未分辨 Ar III 映射到 `ArIII:T01`，逆过程 TBR 做详细平衡；Ar III 为封闭边界（不含 Ar III→Ar IV）。
  - Ar II→Ar I 与 Ar III→Ar II 的 RR/DR：沿用现有 ATM-01 参数化形状作为显式 C 级假设。
- **明确省略项（不补零）**：Ar II 40 对 NIST 选中跃迁无 A 值；Ar II 40 对因 NIST/ADF 能量次序冲突排除；均在 `construction_metadata` 与闭合矩阵 CSV 中列出。跨电荷激发态末态分支未建模；Ar III 封闭边界限制在限制中说明。

## 2. 数值验证结果（修正后）

- **稳态 CR**：`Te=1.0/1.5/2.0/3.0/4.0 eV`、`ne=1e17 m^-3`、总氩 `1e18 m^-3`；矩阵秩 52（加总量约束后解秩 53），相对残差数值零级（`<1e-17`），粒子守恒误差 `<1e-12`，布居非负。
  - 2 eV 分数：Ar I 0.960764、Ar II 0.037928、Ar III 0.001308。
  - 3 eV：Ar I 0.167047、Ar II 0.137291、Ar III 0.695662；4 eV：Ar I 0.003520、Ar II 0.014708、Ar III 0.981772（Ar III 封闭边界和 C 级近似主导，不能作为已验证预测）。
- **瞬态 CR**：从纯 Ar I 基态出发，采用分段传播 + 每步总量投影（避免单步大时间 expm 质量漂移）至 100 s；100 s 相对稳态差 `5.54e-8`，总密度相对误差 `1.28e-16`，非负。
- **发射线表**：为 122 对有 A 值的选中态辐射跃迁生成真空波长/辐亮度线表（LOS=0.05 m 近似），非仪器卷积或实验标定光谱；不称为完整光谱。
- **不确定度情景传播（非概率分布）**：C 级电离/复合率独立 ±50%/×2、B 级激发/退激发 ±20% 对 2 eV 电荷分数与按辐亮度排序的 top-8 线传播。例如 C 电离低半值：Ar II 0.01935、Ar III 0.00033、top-8 线最大相对变化 48.98%；C 电离高倍：Ar II 0.07281、Ar III 0.00502、最大线变化 91.96%；B 激发低 0.8：最大线变化 20.43%（中位变化很小）。这些情景缩放不保证详细平衡闭合，仅作敏感性展示。

## 3. CR-Full v1.0 验收状态

| 验收项 | 状态 | 说明 |
|---|---|---|
| Ar I/II/III 所选能级唯一身份 | 研究候选 | AKD-17 候选，尚未人工批准 |
| 必需动力学通道具备速率及来源 | 通过（研究级） | 1358 过程带来源/等级；C 级转换/近似显式记录 |
| 缺失通道理论/物理推导补全 | 通过（研究级） | 详细平衡 TBR、profile-shifted 电离、参数化 RR/DR；省略项显式列出且不补零 |
| 粒子守恒与电荷态收支 | 通过（数值） | 稳态与瞬态均守恒（瞬态投影后质量误差 1.28e-16） |
| 稳态 CR 运行 | 通过 | 5 个参考 Te 收敛 |
| 瞬态 CR 运行 | 通过 | 分段传播 + 总量投影至 100 s，相对差 5.54e-8 |
| 布居与电离度计算 | 通过（研究级） | 输出 Ar I/II/III 分数；C 级近似主导 Ar III |
| 辐射发射线表生成 | 通过（研究级线表） | 122 对有 A 值线；非仪器卷积/非完整无 A 谱线 |
| 不确定度传播 | 通过（情景） | 已传播到电荷分数和 top-8 线辐亮度；非概率分布 |
| 逐过程闭合矩阵与独立科学审查 | 完成（研究原型范围） | 闭合矩阵含 2 条省略汇总行（各 40 项）；独立只读复验固定提交 2c6be94/479c1f2：Critical 0、Required 0，3 项非阻塞建议保留 |

## 4. 产物与边界

- 本地输出：`outputs/akd01-akd07/runs/akd23-c23d4e5f6a7b/`（稳态、瞬态、线表、情景敏感性、含省略项的闭合矩阵 CSV 与 `summary.json`）。
- 跟踪：`docs/AKD_19_23_CR_FULL_SUMMARY.json`、报告 `docs/AKD_19_23_CR_FULL_REPORT.zh.md`、脚本 `scripts/run_akd19_23_cr_full_research.py`、测试 `tests/test_akd19_23_cr_full_research.py`。
- 边界：瞬态 100 s 结果对传播步数敏感（200 步相对稳态 `5.54e-8`，4000 步约 `5.45e-9`）；Ar III `1S0` 目标态与 ADF04 能隙差约 `2.243 eV`（最大单项映射差异），映射仍需人工批准。所有结果为 E2/E3 研究原型；C 级转换与近似主导 Ar III 电荷态，FAC 配置仍未收敛，ADF/NIST 映射未人工批准，无 E4–E6 验证，禁止直接生产化；OPEN-ADAS/NIST 派生数值仅本地，原始受限文件未入库。

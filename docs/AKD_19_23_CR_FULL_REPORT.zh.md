# AKD-19—AKD-23 Ar CR-Full v1.0 研究原型报告

日期：2026-12-24。分支：`codex/ar-cr-full-v1-research`。研究运行：`akd23-c23d4e5f6a7b`。状态：研究原型（research-only），`production_admission=false`，未修改生产求解器、门禁或冻结契约。

## 1. 目标与模型范围

按 AKD-16—23 计划，构建了首个可运行的研究级 Ar I–Ar II–Ar III 耦合 CR 原型，复用项目既有 `RateProcess` / `assemble_rate_matrix` / `solve_population` / `expm` 求解链，不新建平行求解器。

- 状态：53 个（Ar I 15、Ar II 33、Ar III 5），来自 AKD-17 研究候选目标态（尚未人工批准唯一映射）。
- 过程总数：1358；证据等级 A/B/C 混合：B 1226、C 132（无未声明的 D 级必需通道；明确省略项已记录）。
- 过程来源：
  - Ar I 电子碰撞激发/退激发：本地 LXCat Puech/NGFSRDW/4s-mixing 的 54 对公开数据（108 过程，B 级研究候选）。
  - Ar II/Ar III 电子碰撞激发/退激发：OPEN-ADAS ADF04 `ssh42` 选中态之间的有效碰撞强度（Ar II 488 对可用，40 对因 ADF/NIST 能量次序冲突排除；Ar III 10 对），使用标准 `8.629e-6 cm3/s` 转换公式与详细平衡逆速率（B 级数据 + 转换 C 级不确定性）。
  - NIST 选中态辐射跃迁：Ar I 31、Ar II 82、Ar III 9 对带 A 值；Ar II 40 对无 A 值跃迁明确省略并登记（未补零）。
  - Ar I→Ar II 电离：现有 ATM-01 参数化 profile-shifted 形式（C 级）；TBR 由 `three_body_from_ionization` 做 Saha/Klein-Rosseland 详细平衡逆过程。
  - Ar II→Ar III 电离：以本地 ADF07 `szd97` selection-1 在 2 eV 速率为地面态校准的 profile-shifted 形式（C 级）；Ar III 边界返回用对应 TBR 详细平衡。
  - Ar II→Ar I RR/DR 与 Ar III→Ar II RR/DR：沿用现有 ATM-01 RR/DR 参数化形状作为 C 级假设（明确无状态分辨公开源，未冒充已审查数据）。

## 2. 数值验证结果

- **稳态 CR**：在 `Te=1.0/1.5/2.0/3.0/4.0 eV`、`ne=1e17 m^-3`、总氩 `1e18 m^-3` 下求解；残差均为 0，粒子和守恒相对误差 <1e-12，秩 53，非负布居。
  - 2 eV 电荷态分数：Ar I 0.9530、Ar II 0.0377、Ar III 0.00924。
  - 1 eV 时 Ar III 分数接近 0；4 eV 时 Ar III 0.9967（模型 C 级跨电荷近似主导，不能视为已验证预测）。
- **瞬态 CR**：从纯 Ar I 基态出发，现有速率矩阵 + `expm` 积分至 100 s；100 s 相对稳态差 `3.8e-6`，总密度守恒，无非负性问题。
- **发射线表**：生成 122 条选中态辐射跃迁的真空波长/辐射率线表（含布居、A 值、LOS=0.05 m 视线辐亮度近似），不是仪器卷积或实验标定光谱。
- **不确定度传播（情景敏感性，非概率分布）**：C 级电离/复合率 ±50%/×2、B 级激发/退激发 ±20% 情景下，2 eV 电荷态分数和主要 8 条线辐射率发生显著变化（例如 C 电离低半值时 Ar II 分数 0.0194、Ar III 0.00237，线辐射率最大相对变化约 48.7%；B 激发低 0.8 时最大线变化约 21.4%）。表明当前结果对 C 级跨电荷近似高度敏感。
- **逐过程闭合矩阵**：按过程组列出计数与等级，见本地 `akd19_23_process_closure_matrix.csv`；所有必需过程有来源与等级，省略项为 ADF/NIST 能量次序冲突 40 对和 NIST 无 A 值辐射对 40 对。

## 3. CR-Full v1.0 验收状态

| 验收项 | 状态 | 说明 |
|---|---|---|
| Ar I/II/III 所选能级唯一身份 | 研究候选 | AKD-17 未人工批准；目标态身份/映射待独立审查 |
| 必需动力学通道具备速率及来源 | 通过（研究级） | 1358 过程带来源/等级；C 级近似已显式记录 |
| 缺失通道理论/物理推导补全 | 通过（研究级） | 详细平衡 TBR、profile-shifted 电离、参数化 RR/DR；未补零 |
| 粒子守恒与电荷态收支 | 通过（数值） | 总密度约束、稳态/瞬态守恒误差 <1e-12 |
| 稳态 CR 运行 | 通过 | 5 个参考 Te 均收敛，残差 0 |
| 瞬态 CR 运行 | 通过 | expm 至 100 s 收敛到稳态 3.8e-6 |
| 布居与电离度计算 | 通过（研究级） | 输出 Ar I/II/III 分数；C 级近似敏感 |
| 发射光谱线表生成 | 通过（研究级线表） | 122 条线；非仪器卷积/实验验证 |
| 不确定度传播 | 通过（情景） | 输入参数敏感性已传播到电荷分数与线辐射率；非概率分布 |
| 逐过程闭合矩阵与独立科学审查 | 部分完成 | 闭合矩阵已生成；独立科学审查待进行（`independent_scientific_review=pending`） |

## 4. 产物与边界

- 本地输出目录：`outputs/akd01-akd07/runs/akd23-c23d4e5f6a7b/`（稳态、瞬态、线表、敏感性、闭合矩阵 CSV 与 `summary.json`）。
- 跟踪摘要：`docs/AKD_19_23_CR_FULL_SUMMARY.json`；脚本：`scripts/run_akd19_23_cr_full_research.py`；测试：`tests/test_akd19_23_cr_full_research.py`。
- 关键限制：C 级跨电荷近似主导 Ar III 分数；ADF04 effective-collision-strength 转换、近阈共振与详细平衡均需独立审查；FAC 配置未收敛；NIST/OPEN-ADAS 授权边界保持不变（派生数值仅本地）；所有结果 E2/E3 研究级，无 E4–E6，禁止直接生产化。

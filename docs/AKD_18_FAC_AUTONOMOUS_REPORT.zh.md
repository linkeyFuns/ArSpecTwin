# AKD-18 FAC 自主原子数据计算与配置收敛审计报告

日期：2026-12-24。分支：`codex/ar-cr-full-v1-research`。本报告对应 Ar CR-Full v1.0 Research 的 AKD-18 首轮：在独立 WSL2 FAC 1.1.5/pfac 环境中，为 Ar I、Ar II、Ar III 分别运行小/大两套组态空间的结构、电子碰撞激发/电离表及 MaxwellRate 表，并量化配置收敛与 NIST 能级交叉核对。

## 1. 计算配置

- 环境：WSL2 独立 `~/akd-fac`（FAC 1.1.5 GPL-3.0，pfac Python 接口），不链接 ArSpecTwin 核心；输出仅作为本地研究候选。
- 组态空间：
  - small：`g, s, p, d`（基组态 + 4s/4p/3d 激发组态 + 相应离子基组态）；
  - large：在 small 基础上增加 `5s, 5p, 4d`。
- 温度网格：`1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5 eV`。
- 输出目录：`outputs/akd01-akd07/fac/akd18/{ar1,ar2,ar3}_{small,large}/`；输入 deck `scripts/fac_inputs/akd18_*.sf` 与 pfac 运行脚本 `scripts/fac_inputs/akd18_pfac_species.py`；汇总跟踪于 `docs/AKD_18_FAC_AUTONOMOUS_SUMMARY.json`。

## 2. 配置空间与速率收敛结果

| 物种 | 能级 small/large | 共同唯一态 | 能量差中位/最大 (eV) | 激发速率匹配跃迁 | 激发 rate 列相对差中位/最大 | 电离速率匹配跃迁 |
|---|---:|---:|---:|---:|---:|---:|
| Ar I | 29 / 55 | 27 | 0.0177 / 0.176 | 24 | 9.14% / 134.3% | 2 |
| Ar II | 64 / 121 | 44 | 0.0679 / 0.747 | 74 | 24.21% / 1303.0% | 10 |
| Ar III | 86 / 162 | 50 | 0.0456 / 0.374 | 206 | 13.83% / 389.4% | 13 |

- 状态匹配采用 `unique (configuration, 2J, FAC parent tail)`，重复/未匹配态键排除；共同态上的激发/电离表均有限且非负（FAC 表列语义：cs 积分与 rate 列；**cs 积分不是已独立验证的有效碰撞强度 Υ**，绝对速率单位仍需按 FAC 手册/基准核验）。
- NIST 前 20 能级按 `J/宇称` 最近能量交叉核对（要求最近目标唯一，非身份映射）：
  - Ar I：候选 20/20，唯一最近目标在 0.05 eV / 0.2 eV 内 1/20、1/20（重复目标 11 行）；
  - Ar II：3/20、8/20（重复目标 9 行）；
  - Ar III：8/20、10/20（重复目标 4 行）。
- 结论：配置空间仍未收敛（rate 列最大相对差在 Ar II 达约 1303%，Ar I/Ar III 约 134%/389%）；当前只能作为**独立理论候选**，不得直接作为生产速率或宣称物理验证完成。

## 3. 尚未完成与下一步

- 能量网格/积分求积收敛与近阈共振处理（FAC 畸变波模式缺少近阈共振结构，禁止任意缩放）。
- 速率绝对单位核验、详细平衡逆过程闭合、逐态 NIST 唯一映射及不确定度传播。
- 更大 CI 组态空间/收敛加密计算，以及与 OPEN-ADAS/LXCat 的交叉验证。
- 未改生产物理/求解器/门禁/冻结契约；所有 FAC 数据保持 `research_only=true`、`production_admission=false`，无 E4–E6。

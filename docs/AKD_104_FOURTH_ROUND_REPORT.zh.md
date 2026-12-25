# ArSpecTwin AKD-93—104 第四轮数据闭合与科学收敛报告

日期：2026-12-25

## 1. 结论与范围

本轮基于 PR #62 最新 HEAD（`a63b059`）创建任务分支 `codex/akd93-104-closure` 开展 AKD-93—104。未改动冻结模型 `contract_v2.py`（blob `7a450905fba892d1a7f920458a69256384c46160`），未扩展 UI、仪器、机器学习、Ar IV+ 或平行求解器；所有新数据保持 `research_only=true`、`production_admission=false`。本轮最重要的两项交付为：

1. 可核验的 Ar+ DR 数据进入复合模型：Arnold 2017 逐父态总 DR 曲线完成双通道转录核验，AKD-96 以父态布居加权总通量约束进入 Hub 数据集 B/C；总 DR 通量不依赖末态分配，B/C 相对差约 `1.3e-7`；同时给出末态分配敏感性。
2. 高 Rydberg 有效复合收敛证据：AKD-97 tier15 加入合法高 l（6f—9f、6g—9g、6h—7h、7i），并明确 4g/4h 非法；2 eV 孤立原子总 RR 为 `4.9792e-19 m3/s`（较 tier14 +3.68%，较 tier12 +56.9%）。AKD-98 将单一高 n 储层拆为 13 个 n 带/l 类超能级，密度相关净有效复合系数与孤立原子总 RR 分列，高态级联存活概率与再电离通量显式计算。

最终逐项状态：AKD-93—104 脚本均已完成；除 AKD-95 为 `PARTIAL_BLOCKED_NIST_ENERGY_SHIFT`（低能 DR 显式开放）外，其余均通过各自检查；`docs/AKD_103_SCIENTIFIC_ACCEPTANCE_TABLE_SUMMARY.json` 为 `PASS_RESEARCH_CANDIDATE`；`docs/AKD_104_REPLAYABLE_RELEASE_SUMMARY.json` 为 `PASS_RESEARCH_CANDIDATE`。独立只读复审仍为 `PENDING_HUMAN_BOUND_FINAL_COMMIT`，脚本未自动标记 reviewed。

## 2. 任务交付摘要

| 任务 | 结果 | 核心证据 |
| --- | --- | --- |
| AKD-93 | PASS | Arnold 2017 Table B.1 双实现/视觉核验；2 eV T01=`3.649e-20`、T02=`2.270e-20 m3/s`（精确温度求值，非粗网格最近点）；15 eV T01=`5.782e-18 m3/s`；负指数、eV 温度、cm3/s→m3/s 因子明确；许可状态仅本地保留原始 PDF。 |
| AKD-94 | PASS | 逐父态捕获改用返回该父态的分自电离率（DR 表第 11 列），总自电离率仅用于稳定化竞争；共振去重、父态布居加权总通量；修正 AKD-85 总 AI 捕获高估。 |
| AKD-95 | PARTIAL_BLOCKED | 有界 FAC 精细结构高 Rydberg 探针：原始 FAC 中 n=9–15 3p5 nl 均低于 target 阈值，AI/DR 记录为 0；NIST 阈值平移诊断后 61 个 2P1/2-core 态落入 0—0.1775 eV 窗口；未伪造低能 DR。 |
| AKD-96 | PASS_RESEARCH_CANDIDATE | ADF09 无公开可下载数据；Arnold 逐父态总率进入 Hub 53 态数据集 B/C；总 DR 通量 B=`2.0335e15`、C=`2.0335e15 m-3 s-1`（基线经验 DR=`1.8268e16`），末态分配敏感性明确。 |
| AKD-97 | PASS | tier15 613 能级、1212 RR 块；2 eV 总 RR `4.9792e-19`；每 l 壳层增量量化；n=10—20 探索幂律斜率 `-3.06`（不外推）；孤立原子总 RR 与密度相关净有效复合分列。 |
| AKD-98 | PASS | 13 个超能级（4 n 带 × 可用 l 类）替代单一储层；152 能级数据集；1e17 净有效 k_eff=`3.30e-20` vs AKD-82 152 态模型 `5.65e-20 m3/s`，存活概率 0.173 vs 0.346；可见—近红外辐亮度接近（0.017824 vs 0.017789 W m-2 sr-1）。 |
| AKD-99 | PASS_RESEARCH_CANDIDATE | 12 个 Ar II 新态全部映射到 FAC 组态、2J、宇称并核对 E1 辐射拓扑；FAC CI、配对 TBR 与碰撞激发/详细平衡退激发验证完成；19 条剩余缺失 A 中 3 条高影响项由 FAC E1 候选修复（`T27->T19`、`T24->T14`、`T25->T15`），其余保持开放。 |
| AKD-100 | PASS | 全研究脚本统一 4s 分类：两亚稳态 `ArI:T02/T04`（1s5 J=2、1s3 J=0），两共振态 `ArI:T03/T05`（1s4 J=1、1s2 J=1）；基线跃迁与 E1 选择规则一致；AKD-65/71/82/89/90/91 已重跑更新。 |
| AKD-101 | PASS | 2^3 因子控制（RR、DR、电离）与 Ar II/缺口修复单因素模型全部非负守恒；单因素电荷分数敏感度排序：RR > 缺口修复 > DR > Ar II 网络 > 电离；交互项显式报告，未将任何倍率情景称为置信区间。 |
| AKD-102 | PASS | 稳态、准中性与指定 Te/ne 脉冲瞬态；独立隐式欧拉保持正性与粒子守恒（质量误差 <1e-10），与未投影 expm 最终电荷分数差 <1e-3；时间积分网格 81→161 相对差 <1e-3；tau_fast≈3.5e-10 s、tau_slow≈7.2 s，说明 1 s 脉冲段不能用全稳态 QSSA 替代。 |
| AKD-103 | PASS_RESEARCH_CANDIDATE | 9 维科学验收表（源覆盖、逐父态复合、身份、高态约化、粒子/电荷通量、谱线收敛、文献量级、瞬态数值、缺口修复）；超能级净有效复合系数与 ADF11 ACD 同量级（1e17 比值约 0.485），低能 DR 仍显式开放。 |
| AKD-104 | PASS_RESEARCH_CANDIDATE | 统一推荐研究数据集 152 能级/4686 跃迁/12468 过程，集成 AKD-98 超能级 + Arnold DR + AKD-88 缺口修复 + AKD-99 高影响 FAC 修复；保存 91 个 FAC/生成脚本哈希副本、5 个原始数据哈希与 10 个本地备份清单；PR #60—62 堆叠链核验一致；未自动标记 reviewed。 |

## 3. 关键数值与限制

- Arnold 2017 拟合在 2 eV 给出 `ArII:T01=3.649e-20`、`ArII:T02=2.270e-20 m3/s`（与 AKD-96 总通量约束所用值一致）；15 eV T01=`5.782e-18 m3/s`，峰值约 `5.78e-12 cm3/s`。AKD-96 B/C 以实际父态布居加权总 DR 通量，B 中 T01 通量份额约 0.780。
- AKD-97 高低 l 缺口：本轮高 l 补齐覆盖 6f—9f、6g—9g、6h—7h、7i；n≥10 的 f/g 通道与 20d 仍为显式开放边界，未宣称全高 l 尾部已收敛。
- AKD-98 超能级率由 AKD-82 显式 5s/5p/6d/5f 参考态标定并按 n 标度，属于透明的研究情景近似；在 1e18 m-3 下净有效复合为负（再电离主导），与 152 态模型一致。
- AKD-99 FAC 与 NIST 能级差最大约 0.77 eV，身份判定依据组态、2J、宇称与 E1 拓扑而非能量相等；FAC 跃迁表包含高多极项，已按 E1 选择规则过滤并计数。
- AKD-101/102 的所有敏感性/模型差值均为模型情景差值，不是统计置信区间；脉冲为指定外部 Te/ne 情景，不是自洽电路耦合。

## 4. 验证命令与结果

- `.venv/Scripts/python.exe -m ruff check .`：通过（0 错误）。
- `.venv/Scripts/python.exe -m mypy src backend`：通过（525 个源文件）。
- `.venv/Scripts/python.exe -m pytest tests/test_akd93_104_closure.py tests/test_akd81_92_physics_benchmarks.py -q`：14 passed。
- `.venv/Scripts/python.exe docs/textbook/verify_textbook.py`：通过（23 个核心 Markdown、18 个 lab）。
- 冻结契约 blob 校验：`7a450905fba892d1a7f920458a69256384c46160` 未变；`data/raw`、`outputs/` 无跟踪文件。

## 5. 未闭合风险与接续

1. 低能精细结构芯激发 Ar+ DR 仍开放：原始 FAC n=9—15 3p5 nl 低于靶阈值，需要在 NIST 能量对齐后重新计算 AI/辐射稳定化或 AUTOSTRUCTURE 基准，不得伪造低能共振。
2. ADF09 末态分辨数据不可得；末态分配只用显式敏感性情景，后续如获得合法数据再映射进入 Hub。
3. 高 l f/g 通道 n≥10 与 20d 尚未补齐，后续需扩展 FAC RR tier 并保持高 n 尾部显式边界。
4. 19 条缺失 A 中 16 条仍开放，3 条 FAC 修复仅为研究候选。
5. 无实验 E4—E6 验证，无生产准入；独立只读复审需绑定最终固定提交，reviewed 由负责人人工确认。

## 6. 交接建议

- 下一轮优先：在固定提交上完成独立只读复审并绑定最终 commit/run ID；补齐高 l n≥10 与 20d 的 FAC RR 并重跑 AKD-98；尝试 NIST 阈值对齐的 Ar+ 芯激发高 Rydberg DR 计算；对 3 条 FAC 修复及 16 条开放缺失 A 做人工身份/A 值审查。
- 接手建议：任务与起始提交（最终提交后填写）｜全新只读会话或实现会话（模型 ID 由接手者核实）｜只读复核与定向测试｜选择理由：本轮存在多个新脚本、统一数据集合成与外部文献基准，需要固定提交复核；交付与验收：绑定固定提交的复审记录、定向 pytest/Ruff/mypy 与 AKD-103/104 摘要一致。

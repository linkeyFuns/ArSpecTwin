# AKD-16 统一研究分支基线报告

日期：2026-12-24。分支：`codex/ar-cr-full-v1-research`（本地研究分支，未推送/未合并到 `main`）。本报告对应 Ar CR-Full v1.0 Research 的第一工作包：统一 PR #56、PR #57、PR #58 三条开发分支的数据、模型与验证成果。

## 1. 合并基线

| 来源 | 分支 | 固定提交 | 合并后作用 |
|---|---|---|---|
| PR #58 原子动力学数据闭环 | `codex/akd01-akd07-atomic-data-closure` | `58738e9` | 本分支起点；AKD-01—AKD-15 数据缺口、OPEN-ADAS 本地数据登记/审计、本地研究资产 intake 与来源缺口分类 |
| PR #56 Ar CR 标准数据审计与 P1 混合预设 | `codex/ar-cr-standard-data-audit` | `4cac022` | 并入 P0 Ar II NIST 映射评估、P1 LXCat Ar I 混合生产预设、既有 23 态耦合模型/工作台接线及对应文档测试 |
| PR #57 ATM-08—ATM-13 研究收敛 | `codex/atm08-atm13-research-convergence` | `1f0fc42` | 并入 ATM-08—ATM-13 物理基线、观测统计、诊断方法、可靠性、观测设计、独立基准与论文证据注册/重放脚本 |

合并提交：`5c81e53`（PR #56）、`6f98d0c`（PR #57）。`TASKS.md`、`tasks/plan.md`、`tasks/todo.md` 的冲突通过保留三条分支历史记录的方式解决，未丢弃原分支内容。

## 2. 当前统一能力

- **已有求解器/模型**：15 态 Ar I 公开数据驱动研究候选（54 对/108 条 Maxwellian 过程）、23 态 Ar I–Ar II 参数化/混合模型（PR #56 含 P1 LXCat Ar I 混合预设入口）、Ar III 边界结构与激发候选数据；稳态/瞬态/光谱正演/反演验证链路复用现有 `AtomicKineticDataset`、`KineticProcess`、`RateProcess`、`assemble_rate_matrix`、`solve_population` 与既有仪器模型。
- **数据资产**：AKD intake 索引登记 17 类本地资产、15 个规范化研究候选导出；OPEN-ADAS 8 文件（84,837,358 bytes）及 NIFS Ar 总光吸收表按授权声明仅本地保存，未入库/不再分发。
- **验证与审查边界**：PR #56/#57/#58 原分支各有既定审查/验证记录；本次统一分支仅完成工程合并与回归验证，不代表三条分支自动获得生产准入。`src/arspectwin/spectra/contract_v2.py` blob 仍为 `7a450905fba892d1a7f920458a69256384c46160`。

## 3. AKD-16 验证结果

- `tests/test_akd01_07_atomic_data_closure.py`、`tests/test_p0_ar_ii_mapping.py`、`tests/test_p1_ar_i_lxcat_rates.py`、`tests/test_p1_production_preset.py`、`tests/test_atm08..atm13` 定向测试：**35 passed**。
- `python -m ruff check .`：通过。
- `python -m mypy src backend`：506 源文件通过。
- `python -m arspectwin.verify`：后端 43 passed，前端 lint/build 通过。
- `python docs/textbook/verify_textbook.py`：通过。
- 工作树保持本地研究分支状态；未推送新分支、未合并到 `main`、未修改生产冻结契约。

## 4. 后续工作包

- **AKD-17**：Ar I/Ar II/Ar III 目标态唯一身份、重复态与辐射跃迁身份处理（优先建立研究级目标态集合与 NIST/ADF04/ADF07 映射候选表，禁止最近能量自动确认）。
- **AKD-18**：FAC 自主原子数据计算及配置/能量网格收敛验证（Ar I/II/III 统一组态与交叉验证）。
- **AKD-19/20**：基态/亚稳态/激发态电离与 RR/DR/TBR 理论计算及反向过程闭合。
- **AKD-21/22**：Ar I–Ar II–Ar III 耦合 CR 网络组装、稳态/瞬态/光谱正演与物理验证。
- **AKD-23**：统一数据集、软件入口和独立科学审查。

本阶段继续遵循“有数据即接入、无数据自主计算、缺实验不阻塞理论研发、统一求解器不另建体系、逐过程评估覆盖、授权受限数据本地科研使用与公开发布分离”的原则；未闭合的物理过程不得赋零或伪造来源。

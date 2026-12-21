# V0.12-D 数值验证、模型评估与性能

基线 `main @ dd68c31`，任务分支 `codex/v012bcd-v013ab-cr-platform`。本阶段建立独立解析/参考数值基准、重复合成恢复评估、证据等级防线与性能基准，并对重复矩阵装配与谱线轮廓计算做结果不变的缓存优化；不更改物理公式、默认假设或权威求解器。

## 交付内容

- `src/arspectwin/simulate/coupled_cr_validation.py`：
  - 独立验证套件 `run_validation_benchmark_suite`：二能级解析解、三能级辐射级联解析解、开/闭边界解析稳态、极端速率与多时间尺度、二电荷态粒子数守恒/非负性、曝光积分与计数平衡；独立解析/参考对照记为 E2。
  - `ValidationBasis` / `make_validation_evidence`：同模型合成闭环与留出合成都只能是 E3，独立参考对照为 E2；实验验证 E4–E6 保持 `not_run_blocked`，伪造批准记录或试图用字符串升级等级均拒绝。
  - `run_repeated_recovery_trials`：记录生成器（实验身份/真值/噪声模型/方差底）与预测器（模型/源哈希/参数规格）身份，重复噪声合成反演并报告样本数、接受数、拒诊率、偏差、RMSE、1σ 区间覆盖率、参数边界；复用既有不确定度预算，未指定误差来源保持 unknown。
  - `benchmark_coupled_cr_timeline`：记录状态数、过程/跃迁数、时间采样点、像素数、波长点数、冷启动/热复用耗时、加速比、峰值内存与结果摘要，并要求冷/热结果摘要完全一致。
- 结果不变优化：`spectra/lines.py` 对 Voigt 轮廓按（波长字节、中心、宽度）做有界 LRU 缓存；`kinetics/coupled_cr.py` 对固定输入组合的 `build_coupled_cr_system` 做有界内容缓存（最多 64 项），不改变矩阵、谱线数值或容差。
- 完善 [ADR-0030](decisions/ADR-0030-coupled-cr-timeline-solver-boundaries.md) V0.12-D 补充：明确稀疏刚性、连续驱动、电子自洽反馈的独立对照、验证门槛、性能与审批清单，继续保持 Proposed。
- 新增 `tests/test_v012d_validation_performance.py` 4 项：独立套件全部通过且证据等级守卫有效；性能基准缓存命中、加速且结果摘要一致；重复恢复统计与生成器/预测器身份；真值/模型失配身份变化与异常点拒诊。

## 验收与边界

- 定向：`pytest tests/test_v012d_validation_performance.py -q` → 4 passed；Ruff、mypy 通过；相邻回归与守卫见任务记录。
- 全部基准为原创 synthetic 夹具；不下载/导入受限数据；不宣称真实等离子体或 HiPIMS 实验验证；层 D `BLOCKED`、`m2_eedf` `unreviewed`、`EXP-AR-v1.0.0` `PAUSED / BLOCKED` 与冻结 `contract_v2.py` 不变。

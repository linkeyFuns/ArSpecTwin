# V0.13-R1/R2 架构统一与科学计算加固

基线 `main @ dd68c31`，任务分支 `codex/v012bcd-v013ab-cr-platform`。本轮不增加功能数量，优先收敛架构偏差、修复科学契约缺口并保留全部 E0–E6 与冻结边界。

## 1. 实际架构与目标架构偏差矩阵（R1）

| 对象 | 实际偏差（整改前） | 本轮整改 | 残余边界 |
|---|---|---|---|
| `ScientificModelSpec` / `CoupledCRExperimentSpec` | 耦合 CR 使用独立 dataclass 与参数字典，未携带五段式身份 | 对外公开 `COUPLED_CR_PARAMETER_CONTRACT`；`CoupledCRExperimentIdentity` 新增 `five_part_identity`（状态空间、动力学态、辐射模型、数值表示、仪器观测与代码字节哈希），序列化到身份载荷 | 通用耦合 CR 尚未作为 `ScientificModelSpec` 预设接入生产算子；保持合成测试预设范围，不冒充生产模型 |
| `capability_registry` / 独立能力字典 | `coupled_cr_synthetic.py` 自行维护能力字典 | 唯一权威字典迁入 `capability_registry.SYNTHETIC_COUPLED_CR_CAPABILITY`，参数消费由 `COUPLED_CR_PARAMETER_CONTRACT` 生成；合成模块仅重导出；守卫检查登记来源与参数集合一致 | 合成能力明确标记 `synthetic_test_preset_not_production_model` |
| 参数消费与适用域 | 能力字典与参数契约分离 | 参数单位、支持模式、是否影响仪器统一由参数契约驱动；`_validate_parameter_specs` 继续拒绝不支持模式/单位；架构守卫检查能力参数消费集合等于契约 | 仍不改变任何物理公式、容差或门限 |
| 运行身份与归档 | 工作台清单为自定义 1.0.0；联合反演无完整归档 | 工作台清单升级 1.1.0（能力 ID、身份 schema、结果契约），只读兼容 1.0.0；联合诊断新增完整归档写入/校验器 | 工作台 REST/CLI/前端继续共用 `CoupledCRWorkbenchService` |
| 重复入口 | 工作台单一任务绑定 REST/CLI；前端位于虚拟实验子页 | 未新增平行 API/服务/计算入口；架构守卫继续约束任务/REST/CLI 唯一性 | `backend.virtual_lab_runs` 等历史兼容适配器保留，退役条件见下 |
| 兼容适配器 | `_PARAMETER_CONTRACT` 内部旧名、工作台旧版 1.0.0 清单、旧扫描耗时摘要 | 以别名/兼容读取保留真实调用者 | `_PARAMETER_CONTRACT`：调用者为 `coupled_cr_joint`/历史测试，迁至公开名后退役；清单 1.0.0：旧归档只读兼容，无新写入后退役 |
| 合成三能级双谱线 | 易演变为独立模型体系 | 文档与能力元数据明确为测试预设；仅通过统一耦合 CR 正演栈工作 | 不扩展为长期独立软件体系 |
| 架构守卫 | 未检查合成能力统一登记 | 在现有参数消费守卫中新增合成能力登记、参数集合、模块复用检查（19 项守卫 0 失败） | 守卫数量与报告结构保持兼容 |

## 2. 科学计算质量加固（R2）

- 原生多观测契约：`CoupledCRJointObservationCollection` 载荷升级 `1.1.0`，显式记录 `native_multi_observation_contract`、共享波长介质、逐成员物理波长范围、采集事件（波段/时间窗/仪器哈希/观测摘要）、物理与通道索引映射以及分块协方差语义。
- 观测身份与重复使用：除 `observation_id` 与完整摘要外，新增排除 ID 的观测载荷摘要；修改 `observation_id` 不能绕过联合反演重复检测。
- 噪声协方差/相关性语义：协方差成员必须一致声明；混合显式协方差与缺失协方差组合被拒绝；重叠时间窗继续要求显式允许并保留依赖告警与统计限制标记。
- 参数与边界验证：共享/局部/固定参数绑定继续由现有 `_validate_parameter_bindings` 与 `_validate_parameter_specs` 验证，未放宽门禁。
- 证据区分：联合诊断结果与归档保持 `synthetic_joint_recovery_only`、E3、`experimental_validation=false`、`scientific_validation=not_validated`，保留同模型合成闭环与独立工况提示及 inverse-crime 警示。
- 完整联合归档：新增 `write_joint_diagnosis_archive` / `validate_joint_diagnosis_archive`，保存集合成员与采集事件、绑定、问题、观测、数组哈希、预测、残差、结果、参数相关性、可辨识性、可靠性与拒诊原因、不确定度预算、单诊断对照；数组或清单篡改被拒绝。
- 实验批准记录验证：`research_preparation` 不再仅凭非空 `approval_record_id` 视为获准；`approved_experimental` 需同时声明清单中的批准记录相对路径与文件 SHA-256，并通过既有 `load_experimental_approval_record` 校验内容哈希、记录 ID、人工审查批准状态和冻结评估协议；校验仅到接口层，保持 `experimental_validation=false` 与 E0。不完整/被篡改记录返回 `blocked_missing_authorization`。
- 缓存与并发：继续复用既有 LRU 缓存实现与冷/热一致性测试；本轮未改动缓存键或求解器。客户端取消语义仍为取消等待，不宣称终止后端计算。
- 求解器：ADR-0030 未获批前不更换当前权威求解器。

## 3. 测试与证据

- 定向验证：`tests/test_v012b_scientific_contract.py`、`tests/test_v012c_joint_diagnosis.py`、`tests/test_v012d_validation_performance.py`、`tests/test_v013a_coupled_cr_workbench.py`、`tests/test_v013b_research_preparation.py`、`tests/test_v014a_research_workflow.py`。
- 新增覆盖：ID 改名重复观测拒绝、原生多观测采集事件与物理/通道映射、联合归档完整字段与篡改拒绝、批准记录仅 ID 阻塞、篡改批准记录阻塞、五段式身份（字段、输入变化与载荷一致性）、能力注册一致性、归档清单 1.1.0 字段、工作台非标准 JSON（NaN/Infinity）409 拒绝。
- 独立只读复审（固定提交 `08d646d`）Critical 0 / Required 4，均已整改：联合归档校验器改为严格 JSON、校验必填段/数组集合/accepted 与拒诊理由一致；工作台归档读取严格 JSON 并将非法常量转为 409；合成工作流诊断证据等级统一钳制为 E3、未配置诊断阶段改为显式阻塞；补齐五段式身份与清单 1.1.0 测试断言。第二轮只读复核（`25feb12`）确认工作台严格 JSON/409 关闭，并指出联合归档交叉校验单向、阻塞工作流归档回归与校验器测试缺口；已补 accepted 与 reliability verdict/理由交叉校验、阻塞归档阶段合法化与状态一致性校验、严格 JSON/篡改/钳制反例测试；定向 26 passed。旧版 1.0.0 清单只读兼容，但因身份 schema 升级，逐字节重放匹配以 1.1.0 归档为准。
- 证据等级：全部为合成 E2/E3 与接口 E0；不替代 E4–E6，不下载受限数据，不修改冻结 `contract_v2.py`。
- 回滚：本轮改动集中在模拟契约、工作台归档、研究工作流与测试文档，可按提交独立回退；不影响 `EXP-AR-v1.0.0` 冻结边界。

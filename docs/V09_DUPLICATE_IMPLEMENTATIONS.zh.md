# V0.9 重复实现与权威迁移地图

基线 `ffd51cc`。判定依据为实际调用、输入适用域、数值输出和科研产物身份。静态筛查找到 20 组相同的较长函数体，下面同时记录独立检查识别的语义重复。函数体相同是审查入口，需继续核对引用绑定、参数、上下文及产物。

## 当前科研路径

| 编号 | 入口和实际调用 | 判定与目标 | 切换前的验证 |
|---|---|---|---|
| D01 | [稳态 M2](../src/arspectwin/simulate/m2_forward.py) 的 `_ground_rates_at_temperature`，与[瞬态 CR](../src/arspectwin/kinetics/transient_cr.py) 的 `_ground_rates_for_temperature`。两处均采用 Puech 表的共同能量上界、4001 点 Maxwellian、相同尾部约束和详细平衡。两处也各自遍历同型阶梯与混合截面。 | 基态成对速率是确认的数值重复。权威位置归 L1。阶梯与混合装配须先核对网络构造、速率变换和返回语义再合并。 | 同一表、同一温度与来源顺序逐项等价。保留稳态闭合求解和瞬态矩阵查表插值的差异。 |
| D02 | [虚拟实验室 Ar](../backend/virtual_lab.py) 和[场景源谱 Ar](../src/arspectwin/simulate/scene.py) 都调 `calculate_vacuum_plasma_source`，但各自把同一辐亮度转换为本征及出射 SpectrumV2。 [宽波段服务](../backend/broadband_ar_i.py) 经 `execute_forward` 下沉至同一宽波段物理实现。 | Ar 虚拟与场景重复包装，源谱链可共用。宽波段组合路径承担连续谱、传输和原生仪器归档，继续按自身证据范围执行。 | 逐位比较谱轴、辐亮度、光子能量约定、介质、线数和 R8 身份。 |
| D03 | [M2 模拟](../backend/m2_simulator.py) 的 `synthesize_cr_source → synthesize_scene` 与 `run → execute_scene`。CLI 的 `simulate preview-m2-forward` 读取旧配置，批处理[参考驱动](../scripts/virtual_sweep_reference.py) 从 Backend 私有加载器取来源。 | 模型的算子已共享一部分，L6 源数据绑定和默认值分散。旧像素、单位、仪器和证据包约定需要兼容适配。 | 用实际 M2 库对同网格和同模式对照布居、谱线、出处摘要与仪器输出。 |
| D04 | EEDF `/eedf-cr` 和 `/eedf-spectrum` 共用后端 `_compute_eedf_cr → solve_eedf_cr_channels`，场景调用 `calculate_m2_eedf_source`，二者都绑定[反向截面与网络](../src/arspectwin/kinetics/eedf_network.py)。 | 识别到重复入口装配。积分、阈值与能隙约定必须逐项对齐后才能共享用例。 | 保留 `atomic_gap` 和 `nominal_threshold` 口径、模型未审核状态、分布和通道记录。 |
| D05 | [旧分子与瞬态工作台](../backend/transient_molecular_workbench.py) 和[虚拟实验室](../backend/virtual_lab.py) 都调用 N₂ 算子。Ar/N₂ 二者共用 `synthesize_ar_n2_source`，瞬态二者共用 `solve_transient_source`。旧 N₂ 路径还包含仪器、三重态比较与转动温度诊断。 | 组件和请求装配重叠。N₂ Hund case (b) 和三重态实施不同分子结构模型。独立叠加的 Ar 两线为合成示例。 | 现有每一模型的轴、谱值及来源对照。旧转温闭环、驱动与原生门控同样回归。 |
| D06 | [单线拟合路由](../backend/routers/fit.py) 自行组装合成谱、噪声和搜索初值，调用 L5 有界拟合。 [诊断服务](../backend/diagnostics_engine.py) 以不同观测驱动统一反演闭环。 | 前者是适合迁移出 HTTP 路由的教学用例。不可把其单线合成参数边界套用于诊断工作区。 | 旧路由请求、固定种子、拟合状态和响应不变。主入口的识别与反演等价另测。 |
| D07 | [虚拟归档](../backend/virtual_lab_runs.py)、[旧场景服务](../backend/scene_lab.py)、[通用运行](../backend/runs.py) 和诊断运行分别管理配置、清单、凭据及访问。部分产物的身份包含源码字节或路径。 | 统一发现和展示接口，版本适配分离。禁止把各自的科学证据或产物目录直接合并。 | 冷缓存、旧归档、损坏记录、只读缺数据与可重放条件分项核对。 |
| D08 | [虚拟实验室](../frontend/src/components/VirtualInstrumentLab.tsx) 和 [SceneLab](../frontend/src/components/SceneLab.tsx) 管理重叠输入，N₂、M2 和宽波段页面也重复录入。旧请求和 `ScientificModelSpec` 有不同约束。 | 参数默认和能力移到权威契约输出。JavaScript 只收集、提交及展示，保留已登记旧默认。 | 同一 UI 操作生成相同的有效输入，身份和已保存配置继续有效。 |
| D09 | 前端每个工作台解析 JSON 并各自格式化错误。部分手写模式和后端字段同构。 | 统一 API Client 和生成类型，旧接口按域隔离。图表的显示格式与科学量派生分开。 | OpenAPI 变更使生成校验失败。状态、下载、409、422 以及断网行为可测试。 |

## 相同函数体候选的处置

下面 20 组候选来自 `scripts.audit_v09_inventory` 的相同 AST 判定。清单记录文件、行和函数名，便于从基线复查。工作流处置以历史重放安全为先。

| 组数 | 文件族或函数 | 审计结论 |
|---|---|---|
| 1 | `transient_cr._ground_rates_for_temperature` 与 `m2_forward._ground_rates_at_temperature` | 确认科学重复，按 D01 优先迁移。 |
| 2 | M1 分析与恢复浏览器、M1 观测与通用工作台，各自的 `_send` | 相同响应写入形状，入口归兼容。保留旧 HTTP 与归档行为。 |
| 1 | M1 宽度剖面、宽度律恢复、速度宽度的 `checkpoint` | 相同检查点骨架，引用各自运行状态。属于产物治理候选。 |
| 1 | M1 响应中心与响应精度的 `inspect_report` | 相同报告读取骨架，来源版本保留。 |
| 5 | M1 速度仪器扫描 v1/v2 的 `inspect`、`prepare`、`pair_diagnostics`、`ordered` 和两个启动脚本的 `main` | 版本化科研流程共用局部逻辑。保留版本差异和绑定源码。 |
| 1 | M2 连续精化及参数剖面脚本的 `main` | CLI 包装形状相同，调用模块是否等价须按模型追踪。 |
| 3 | M2 参考谱普通版与校验版的 `inspect`、`main`、`_plot` | 归档参数与绘图骨架相同，复现入口保留。 |
| 2 | M2 阶梯输入审计普通版及单位版的 `main`、`inspect` | 版本化审计壳，输出定义分别核对。 |
| 1 | 因子总览和科研总览交付的 `main` | 交付校验壳相同，报告对象不同。 |
| 2 | M2 边界对比 v1–v4 的 `main` 和 `run` | 分版本证据路径。等价性以每次运行的输入和产物判断。 |
| 1 | 5 个保存响应与稳健性工作流的 `main` | 各自渲染入口的调用壳相同。 |

V09-05 只有在检查 Python 导入、HTTP 路由、CLI、测试、历史报告及用户产物依赖后，才将具体候选标为可删除。旧史料按版本保存，科学与界面迁移不要求改写历史报告。

## V09-06 复审登记

| 项目 | 处置 | 证据 |
|---|---|---|
| 权威科研任务与实际调用的映射 | 已补齐七类任务的可执行应用登记，检查 REST 路由、CLI 与函数覆盖。 | [架构一致性报告](reports/architecture-compliance.md) |
| 扫描只返回观测摘要 | 已补齐受管数组归档、运行索引、下载和冷重放。 | [跨入口与归档测试](../tests/test_v09_authoritative_entries.py) |
| HiPIMS 观测默认值随界面迁移漂移 | 已恢复既有门控 ICCD 和 748–754 nm 观测范围。 | [工作台验收](V09_WORKBENCH.zh.md#本地验收) |
| 宽波段空气介质适配 | 保留既有前向实现和采样契约，在科学模拟中提供入口。 | [工作台验收](V09_WORKBENCH.zh.md) |
| 同一任务下的子入口有漏检 | 守卫独立核对九条命令、任务归属与 REST 路径，测试通过实际 REST 和 CLI 逐条触发共享调用。 | [跨入口测试](../tests/test_v09_authoritative_entries.py) |
| 错置或含异常成员的数组归档 | 严格校验输入容器和成员类型。文件损坏或含受密码保护的成员时，下载和重放返回 409，命令行输出归档完整性错误。 | [跨入口与归档测试](../tests/test_v09_authoritative_entries.py) |

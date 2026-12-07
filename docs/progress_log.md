# 历史开发记录 / Historical development records

> 本文件于 2026-12-02 由 `README.md` 迁出，逐字保留原文、原始顺序与历史结论，不改写、不补写。
> 文中出现的"最新""当前"均为当时语境。当前状态请读 [project_status.zh.md](project_status.zh.md) 与 [TASKS.md](../TASKS.md)。

以下旧“下一步”、未完成状态和测试数字按当时记录保留；当前状态以本节上方入口及最新进度为准，不能当作本轮全库验收。


第164步重建独立开发环境`.venv-engineering-20261023`：保持原数值库版本，补齐
pytest安装元数据及构建后端；pip check、wheel构建、CLI启动、mypy313源通过。
普通wheel安装测试57通过/1失败/14error，定位浏览器绑定源码树workflows路径的
可移植性缺陷；不掩盖失败。新环境现为项目既有editable模式，同组72项全部通过。
原环境未替换，生产源码/355历史保护文件/T3不变；安装版可移植性及R2重放仍未完成。
[中文环境与操作说明](./notes/engineering_environment_20261023.zh.md) /
[English environment notes](./notes/engineering_environment_20261023.en.md)。
下一片先版本化修复安装布局，再推进报告排序/来源重放；T4/T5与G1–G3状态不变。
以下为历史，以本节及链接凭据的最新记录为准。

第163步为工程审计与局部整改，不是新增物理计算：修复CI事件键、pytest临时输出
忽略规则和Windows HTTP拒绝测试夹具，19项相关测试通过；稳定源码下native bridge
另10项通过，项目mypy313源通过。原全库XML已结束：2262通过、30失败、1error，
不是全库通过；当前全库Ruff仍863条，pip check及wheel构建失败，项目尚未工程达标。
Git尚无提交/跟踪基线；没有自动commit/push，没有修改生产物理源码或冻结结果。
[中文工程审计](./notes/engineering_audit_20261023.zh.md) /
[English engineering audit](./notes/engineering_audit_20261023.en.md) /
[独立整改计划与待确认草案](../tasks/engineering_audit_20261023.md)。
总体：T1/T2/T3已完成、T4/T5保留未执行。建议先修复可复现环境与版本化重放问题，
再推进T4相邻温度分析；不以定向通过替代项目验收。以下为历史，以本节最新记录为准。

第162步完成T3五温度布居与29线积分库：一次37.08秒求432组Te2/4新CR，精确复制
648旧点，得到1080组15态139过程结果。0新速率积分/展宽谱/仪器/拟合。
1080矩阵从保存过程逐元素重建一致，355历史哈希不变；8输出＋清单、158来源绑定。
141相关测试（含28新增）、新文件Ruff/格式/严格类型及项目mypy313源通过。全库pytest
仍运行且有M1失败/error，原全库Ruff限制保留，不称项目级全部通过。
[中文方法、结果与证据](./m2/m2_temperature_population_grid.zh.md) /
[English methods, results and evidence](./m2/m2_temperature_population_grid.en.md) /
[1080组29线积分表](../reports/m2_temperature_populations_20261022_v0.1.0/line-integrals.csv)。
总体：Te1–5eV的条件正演线积分已齐备，新增温度不是插值结果。下一步T4直接复用
本库比较四相邻温度对的谱形混淆，不再重积分或求CR；仍未证明连续测温精度。
以下为历史，以本节及链接凭据的最新记录为准。

第161步完成Te＝2、4eV来源速率包：136逐级＋24混合新平均，精确复用28条已有
基态fine系数，在各新Te推导逆过程；188组正逆记录，0新布居/源谱/仪器/拟合。
正式运行5.613秒，8输出＋清单、117来源绑定；四组读取均返回14/34/6类系数。
31新增/最终142相关测试、新文件静态检查通过；项目mypy312源通过。项目Ruff有
863条诊断及访问受限，全库pytest尚在运行且已见旧M1分支消融失败；不称全库通过。
[中文物理、接口与证据](./m2/m2_temperature_rate_bundle.zh.md) /
[English physics, interfaces and evidence](./m2/m2_temperature_rate_bundle.en.md) /
[速率表](../reports/m2_temperature_rates_20261022_v0.1.0/rate-coefficients.csv)。
总体：Te2/4已具备有来源的速率输入，尚未变成新增模拟光谱。下一步T3求432组新CR
和29线积分，精确合并648组旧点为1080组，再做T4相邻温度比较；不靠温度插值造谱。
以下为历史，以本节及链接凭据的最新记录为准。

第160步完成两线/十线联合形状的有限样本温度混淆分析，复用648组线积分，不新增
物理求解。允许每对模板自由缩放整体亮度，区分ne精确已知/未知、正β/含零边界，
保存4,392条最近不同Te替代。一次4.50秒；113相关测试/静态通过，314旧哈希不变。
正β、ne未知、5%模板规则下，两线326/450有替代，十线0/450；十线最近不同Te
对的最小形状失配18.89%，只是当前1/3/5eV离散库的区别，不是温度误差或连续
可辨识性证明。β唯一性未检验，弱线可测性/仪器噪声尚未进入此形状度量。
[本轮联合形状图](../reports/m2_multiline_confusion_20261022_v0.1.0/multiline-confusion.png) /
[中文方法与结果](./m2/m2_multiline_confusion.zh.md) /
[English method and results](./m2/m2_multiline_confusion.en.md)。
总体：M2从单线比不稳健推进到多线联合的离散温度区分；下一步补Te2、4eV的真实
速率平均与CR正演，旧点复用、不插值造谱，检验相邻温度，而非直接宣布反演完成。
以下为历史，以本节最新记录为准。

第159步完成两个共振态独立β、两阈值臂与Te/ne的648组合扫描：一次6.01秒，
630新布居、18组β＝1旧布居与线积分逐元素复用，0新速率/源谱/仪器/拟合。
10个不同4p上能级代表线形成45候选对；正β域和含零边界域均0/45通过显式工程
稳健性规则。750.39/811.53nm有共同温度单调性，但联合干扰包络仍达2.70倍，
故排名第一不作测温推荐。β为净回流假设，0仅数学边界，不冒充辐射输运解。
101相关测试与静态检查通过，648矩阵独立重建一致，292旧文件哈希不变。
[本轮扫描图](../reports/m2_escape_scan_20261022_v0.1.0/escape-map.png) /
[中文物理、筛选与结果](./m2/m2_escape_scan.zh.md) /
[English physics, screening and results](./m2/m2_escape_scan.en.md)。
总体：M2已从逐级/4s混合机制推进到宽域诊断稳健性判断，仍是有明确物理缺项的
条件模拟。下一步用10线联合谱形检验Te–β混淆和可辨识性，不强行选单线比，
不重复谱计算或启动器扩建。以下为历史，以本节最新记录为准。

第158步已把官方NGFSRDW六组4s细结构混合及配对逆过程接入已有逐级模型，
15态127→139过程，并完成逐对去除消融。一次52.67秒/72平均/144新布居，
仅18组主模型生成源谱/仪器谱，旧基准不重算。Te3/ne1e16的zero_onset参考中，
亚稳总份额6.10e-4→7.54e-5，750.39/811.53nm比0.10369→0.48108；1s5↔1s4
去除可明显改变线比。两阈值臂的联合线强差最高19.29%，不是物理误差上界。
1s3→1s2原表5eV重复冲突默认拒绝，显式保留前/后对照的线强差≤0.0002416%。
130定向/静态检查通过，17输出/98来源，旧代码和结果不改，饱和单独保存。
[本轮主图](../reports/m2_4s_mixing_20261022_v0.1.0/comparison.png) /
[中文机制与消融结果](./m2/m2_4s_mixing.zh.md) /
[English mechanism and ablations](./m2/m2_4s_mixing.en.md)。
总体：M2已有真实来源的部分逐级过程、六组4s混合及主导通道对照，仍非完整物理
闭合。下一步做β逃逸因子与阈值策略的联合敏感性图，筛选相对稳健的诊断线比。
以下为历史，以本节最新记录为准。

第157步已下载官方NGFSRDW四个4s初态的39条逐级截面，按状态/J/能量/单位映射，
接入有阈值区间覆盖的34条；5条缺起始区间及1条未列出，不补造、不称完整覆盖。
明确比较阈值置零连接与原表阈值截断两种条件模型，15态59→127过程。
一次47.16秒完成204速率平均、18新布居/源谱/仪器，0基准重算/拟合/抽噪。
Te3eV/ne1e16时亚稳总份额0.177→6.10e-4，750.39/811.53nm比1.093→0.104，
已从仅同比缩放推进到真实来源逐级供给改变线比；这仍是条件参考，不是实测精度。
两阈值模型最大线强差0.927%，不当作物理误差上界；较亮工况ADC饱和单独保存。
117定向测试、严格类型/格式通过；17输出/75来源，旧基准与默认门槛不变。
[本轮对照图](../reports/m2_ngfsrdw_comparison_20261022_v0.1.0/comparison.png) /
[中文机制与结果](./m2/m2_ngfsrdw_stepwise.zh.md) /
[English mechanism and results](./m2/m2_ngfsrdw_stepwise.en.md)。
总体：M2已接通真实来源的部分逐级过程及两臂谱对照，M1代码准备链保持。
下一步加入同库4s态间电子混合及配对逆过程，做通道消融，不继续扩增同类启动器。
以下为历史，以本节最新记录为准。

第156步完成4s→4p逐级激发与Maxwellian逆过程的输入/装配接口，包含上下态与能差/
统计权重检查、ne·k、独立开关、子集/完整覆盖、CSV/原子哈希和确切Te读取，拒绝
单位/平均电子能量轴混用；可接到已有网络，不填未知零率。审查后补齐相同ID却
不同能量/权重/A值的拒绝。本地42过程中的40个激发全从基态出发，不是40个逐级对；
导出4×10候选清单，来源覆盖0明确留空，三条文献线索未冒充数值输入。
101定向/格式/类型通过，最终清单0.210秒/9文件/12来源/202旧哈希核查，0物理重算。
[中文接口与来源说明](./m2/m2_stepwise_interface.zh.md) /
[English interface and sources](./m2/m2_stepwise_interface.en.md) /
[40对清单](../reports/m2_stepwise_input_audit_20261021_v0.2.0/state-pairs.csv)。
总体：M2逐级过程已具备可用代码，但尚未导入真实逐级系数，保留第155步参考谱，
整库历史限制不变；下一步核查NGFSRDW/测量文献的可取得数值，允许明确子集接入，
比较逐级供给引起的布居及线比变化。以下为历史。

第155步已加入有NIST同源数据支撑的两个4s共振态→基态辐射过程：显式β·A，
15态57→59过程，亚稳态不填虚构E1损失，观察谱仍用原29空气波长分支。
一次17.101秒完成9组新布居/源谱/仪器，0基准求解/新速率/拟合/抽噪；完全逃逸
参考下，Te=3eV、ne=1e16m^-3的基态份额0.7105→0.8230，线强统一增15.8%。
线比不变是当前仅基态供给4p的结构限制，不是实际放电定律；β=1未由输运验证，
仍非完整4s闭合。87定向测试/格式/严格类型通过；12输出/54来源/19数组字段和
182旧文件哈希核查，审查无阻断；整库历史限制保留。
[查看机制对照图](../reports/m2_resonance_comparison_20261021_v0.1.0/comparison.png) /
[中文物理与使用说明](./m2/m2_resonance_losses.zh.md) /
[English mechanism and usage](./m2/m2_resonance_losses.en.md)。
总体：M2已从受限全链正演推进到有来源的4s损失增量；下一步补4s→4p逐级激发
及逆过程接口、核对独立截面，研究新的供给路径对谱线比的影响。以下为历史。

第154步已接通保存布居→本征谱→通用仪器像素谱：9组条件、29条辐射分支，
每组280001源点/8192像素。最终逐线检查版一次28.176秒，0新CR/速率平均/拟合/
随机噪声；保留逐线辐亮度、期望像素计数与ADC。源波段640–1200 nm、仪器
650–1100 nm均为空气波长参考；绝对密度/光程/仪器是假设，光学薄施加但未验证，
不是完整4s闭合或设备准确度。审查发现的粗网格误差抵消问题已在新checked接口
修复；首次版本及来源保留，两个版本15数组字段逐元素一致。57定向测试、Ruff/
严格类型通过，10输出/40来源/149旧文件哈希检查完成，整库历史限制保留。
[直接看模拟图](../reports/m2_population_spectra_20261021_v0.2.0/spectra.png) /
[中文物理与使用说明](./m2/m2_population_spectra.zh.md) /
[English physics and usage](./m2/m2_population_spectra.en.md)。
新计算使用`workflows.build_m2_reference_spectra_checked`；不覆盖已保存结果。
总体：M2受限正演链已贯通，下一步补入有独立来源的4s共振辐射损失，比较布居与
谱线比变化；不继续增加同类启动器。以下为历史，以最新进度节为准。

第153步已把参考k接入15态过程网络：14个ne·k激发＋14个Maxwellian详细平衡
反激发＋29条辐射分支，共57过程，正反碰撞/辐射独立可开关。九条件一次2.699秒，
27矩阵/18归一化布居参考求解；与Boltzmann/独立级联平衡最大相对差3.38e-14/
8.22e-15。关闭反激发后矩阵秩14→11，不添加小常数掩盖非唯一性。
这不是完整实际放电或完整4s闭合，未生成光谱；旧BOLSIG+/拓扑/默认不改。
82定向测试、严格类型/Ruff通过；10输出/20来源/三CSV/10数组字段检查与PNG查看
完成，126旧绑定文件哈希不变；第152步全库未通过的限制继续保留，本步不重扫。
[中文网络与布居说明](./m2/m2_maxwellian_network.zh.md) /
[English network reference](./m2/m2_maxwellian_network.en.md) /
[实际结果](../reports/m2_maxwellian_network_20261021_v0.1.0/results.zh.md)。
总体：M2已有参考速率驱动的过程矩阵和受限稳态份额；下一步连接本征谱接口，
并逐项补入独立来源的4s共振辐射等机制。以下为历史，以最新进度节为准。

第152步已实现独立电子碰撞截面平均：使用本地Puech截面，显式Maxwellian假设下
计算4个基态→4s及10个基态→4p过程，Te=1–5eV共17点，保存238组参考速率。
一次正式扫描4.744秒、476次双网格积分；不自动归一化、不外推截面、不混入E/N格式。
两档网格最大相对差3.5868e-5；独立对照全部238组解析分布积分，最大差1.1956e-5，
不是物理准确度。64定向测试/严格类型/Ruff通过，111旧文件哈希不变。
全库尝试中出现2个失败标记后中止，未获完整回溯，未宣称整库通过或确定根因。
详见[中文速率模块说明](./m2/m2_electron_reference.zh.md) /
[English rate-reference note](./m2/m2_electron_reference.en.md) /
[实际参考曲线](../reports/m2_electron_reference_20261021_v0.1.0/results.zh.md)。
总体：M2已有辐射候选库与真实截面支撑的参考激发速率，尚未解新的CR布居。
下一步连接ne·k过程与辐射分支、明确4s闭合，推进最小布居—光谱算例。
以下各步为历史，以本段与progress.md最新节为准。

第151步已回到M2真实物理输入：同一NIST导出由24条观测选线扩展为29条候选辐射
分支，14能级和原24条跃迁完整保留；新增4条窗口外分支及1条窗口内Ritz分支，
影响3个上能级。最大新增占候选已知ΣA的25.795%，不是布居误差或完整寿命证明。
已生成候选YAML、逐能级/分支表、PNG/SVG和中英说明，旧输入/拓扑/默认不替换。
26定向测试、格式及严格类型检查通过；95项执行前绑定旧文件哈希不变。
详见[中文物理输入说明](./m2/m2_radiative_coverage.zh.md) /
[English radiative-input note](./m2/m2_radiative_coverage.en.md)。
总体：M1代码准备版已交付，M2进入真实输入补齐；本步0布居求解/0新碰撞速率/0拟合。
下一步推进电子碰撞速率构造/导入及明确EEDF假设，不再增加同类启动器。
以下各步是历史记录，以本段与progress.md最新节为准。

第150步已形成内部代码准备版交付节点：新增单工况、无随机噪声的轻量配置，并通过
统一入口实际跑通。一次139.685秒，1观测/2模型/6收敛起点，3次CPU计算、329次优化
正演；源与终点对照均通过原容差，保存3组PNG/SVG、中英离线报告和参数表。
本步不改数值代码，不是新的精度研究。可直接查看
[轻量光谱结果](../reports/m1_code_ready_light_20261020_v0.1.0/review/index.zh.html)，
或阅读[中文交付清单与轻量例](./notes/code_ready_handoff.zh.md) /
[English internal handoff](./notes/code_ready_handoff.en.md)。
交付索引区分代码、配置、环境、声明的物理依赖和保存成果；不是便携安装包或数据
发行授权。18入口合同/25结果文件/694声明来源/21数组字段与3图查看完成。
代码准备版的入口整理到此收尾；下一步回到M2物理输入与最小正演算例，不继续增加
同类入口或重复扫描。以下第149步入口说明继续适用，历史进度以progress.md最新节为准。

第149步提供统一的本地命令入口，默认只读，不安装依赖或重算：

```powershell
./Run-ArSpecTwin.ps1
./Run-ArSpecTwin.ps1 -Action status -Kind dual_width
```

需要生成新场景时，显式执行到不存在的新目录：

```powershell
./Run-ArSpecTwin.ps1 -Action execute -OutputDirectory reports/my_first_run
```

它复用已有场景正演/曝光/噪声/配对反演流程，不新增物理模型，不重跑第148步。
场景参数、单位、配置复制与哈希、结果位置、失败处理和实验数据接口见
[中文使用手册](./notes/code_ready_guide.zh.md) /
[English operating guide](./notes/code_ready_guide.en.md)。
默认检查能定位已有场景光谱和双宽度结果；历史计算量与本次只读操作分开显示。
输出不能覆盖旧目录，也不能建在绑定的冻结示例内部。47项定向软件测试及新入口
类型/格式检查通过，实际跨目录PowerShell调用已检查；本步没有新增科学算例，
不是全库回归或正式发行认证。总体已收拢常用入口与双语操作路径；下一步准备内部
交付清单及轻量示例。以下第148步及更早段落是历史，以本节和progress.md最新节为准。

第148步已完成“已知仪器宽度 / 双宽度联合估计”的实际恢复：复用第147步25份
无噪声期望谱，50组拟合、150起点，每次独立拟合12条非负线强，不向求解器提供
真实速度或线强。一次92.816秒、3923基底计算，50组内点一致、150起点均收敛。
解析匹配谱闭合至浮点舍入；9份CPU谱上已知臂最大速度偏差8.35049m/s，联合臂
0.0566973m/s、最大仪器FWHM偏差0.0000290836nm。这是数值生成差异对照，
不是有噪声测量精度或联合估计普遍更优的证明。没有新增源/CPU卷积/抽噪/训练。
21本步测试、严格5源/Ruff7文件通过；16文件/175数组字段/832来源核查和3图查看
完成，旧冻结成果不改写。未登记网页或改变默认。详见
[中文方法与结果](./m1/m1_dual_width_recovery.zh.md) /
[English methods and results](./m1/m1_dual_width_recovery.en.md) /
[执行凭据](../reports/m1_dual_width_evidence_20261020_v0.1.0/execution-receipt.json)。
总体已从线宽/采样诊断推进到未知线强下的双宽度恢复；下一步收拢代码准备版的
端到端入口、配置示例、环境与双语手册，不重复同类扫描。以下第147步及更早段落
为历史记录，以本段与progress.md最新节为准。

第147步已完成固定0.10nm光学ILSF下的原生像素采样对照：P3/P4×四密度
2048/4096/8192/16384×四网格位置，共32工况、64噪声权重诊断、384逐线位置、
16相位范围、3PNG/SVG与中英报告。目的：分开光学分辨率与采样/线心位置影响。
手段：保持波段端点/总线信号与每像素电子参数，内部边界移动、原生积分；复用
两个原4096/零相位基准及CPU参考。实际一次30.794秒/630新解析/7新CPU，9参考
均通过；0拟合/抽噪/训练。P3完整噪声相位敏感度比从2048的2.203降至16K的
1.001496；P4同序1.769→1.000419，且2048到4096的相位比略升，非处处单调。
局部敏感度不是测量误差条，本次没有宣布通用最优密度或修改默认仪器。
20新合同/最终5源严格类型/Ruff6文件通过；17文件/238数组字段/809来源检查、
2基准逐元素一致，3图直接查看，旧封存代码/结果/平台/迁移索引保持不变。
[中文采样说明](./m1/m1_pixel_sampling_scan.zh.md) /
[English sampling guide](./m1/m1_pixel_sampling_scan.en.md) /
[新结果与图](../reports/m1_pixel_sampling_scan_20261008_v0.1.0/results.zh.md)。
总体已分别获得光学线宽与像素采样受控数据；下一步在保存无噪声谱上构建有限
双宽度恢复接口，对比已知仪器宽度与联合估计，不重复本批扫描，不改默认。
尚未登记网页；以下第146步及更早内容为历史，以本段和progress.md最新节为准。

第146步已完成速度本征宽度—仪器分辨率受控正演：六源点×ILSF FWHM
0.05/0.10/0.25 nm，共18份谱线计数谱、54波段诊断、3组PNG/SVG与中英结果。
目的：分开观察源速度展宽、仪器卷积和原生像素积分。手段：固定源/曝光/响应，
重建逐线高斯算子；只研究谱线形状，不错误复用改宽度后的旧连续背景缓存。
正式v0.1.2一次运行17.972秒，378解析预测、6数值参考均通过、0拟合/抽噪/训练。
全波段局部双宽度矩阵秩2但相关0.991111–0.993301；不能据此宣称双宽度可可靠
测出。仪器变宽后速度宽度敏感度下降。21不同合同/类型/格式通过，15文件、16
数组字段及789来源检查通过，三图已直接查看。初准备和一次远尾下溢比较失败
记录保留，正式版以独立下溢级检查处理，原数组不裁剪，误差阈值不放宽；详见说明。
[中文新模拟说明](./m1/m1_velocity_instrument_scan.zh.md) /
[English scan guide](./m1/m1_velocity_instrument_scan.en.md) /
[新光谱与结果](../reports/m1_velocity_instrument_scan_20261008_v0.1.2/results.zh.md)。
总体已补上速度/仪器宽度受控关系；下一步固定源和光学线宽，研究像素密度与线心
相对像素边界的位置效应，不重复本批扫描或响应约束拟合。尚未登记网页总览；
以下第145步及更早段落为历史，以本段与progress.md最新节为当前状态。

第145步已把第144步完整七组响应对照接入新版只读研究总览：六类成果、18图组、93
原始文件。目的：明确展示同中心精度比较与同精度中心比较，并能按源点查看误差与
交互差。手段：新增版本化登记和保存标量适配，复用旧文件集合/封印读取协议，统一
核对880去重来源及1021来源路径组件；所有文件仍逐一哈希，共享路径检查只在单次
刷新内复用。P2筛选42→7源点行、12→2交互行，总体比较仍3/4行；中英切换和原始
报告读取可用。最终15后端合同、6前端合同、严格4源/Ruff5文件通过；实际HTTP93/93
字节与原件一致（4.965秒），浏览器三张新图加载、P2/英文正文验收，保存页面截图。
0拟合/正演/噪声/训练/数组解码/科学图重绘；旧科学、报告、平台代码、入口和迁移
索引不改写。启动与手动刷新核对来源，下载提供成功快照，不是实时文件监控。
使用新增 [Start-ArSpecTwin-Research-Complete.ps1](../scripts/legacy/Start-ArSpecTwin-Research-Complete.ps1)
启动完整入口，旧五类入口保持不变。
[中文总览说明](./m1/m1_factorial_overview.zh.md) /
[English complete-overview guide](./m1/m1_factorial_overview.en.md) /
[交付凭据](../reports/m1_factorial_overview_evidence_20261008_v0.1.0/execution-receipt.json) /
[实际页面与软件检查记录](../reports/m1_factorial_overview_evidence_20261008_v0.1.0/browser-review.json)。
总体已贯通完整响应对照与可追溯查看/交付，不是全年计划完成。下一步回到模拟主线，
在固定源设置下开展仪器线宽受控扫描，比较卷积谱形、仪器展宽与等离子体速度线宽
的可辨识性，输出新的光谱对比结果；尚未执行，不再重复本批响应约束拟合。以下
第144步及更早内容均为历史记录，未登记平台等旧状态以本段及progress.md最新节为准。

第144步已补齐源对齐中心0.04/sigma0.03：同48保存观测仅新增48拟合，旧六组288结果
复用，形成三中心×两档精度＋无约束参考。目的：分离中心偏错与精度变化的影响。
手段：新增严格协调层、原冻结求解器一次执行、保存标量七组配对与四组交互统计；
权重、曝光、支持域、三起点和预算不变。实际265.131秒/8096优化正演/144收敛起点，
47内点＋1原温度边界保留，6预选CPU终点通过。固定中心0.04放宽精度，平均绝对T
误差398.76→452.14K，五点SD/RMSE增加；同精度低/高中心平均位移绝对值减小，
但中心依赖降低不是准确度提高，不改变默认精度。完成3图组、8CSV、JSON、中英MD，
18文件报告已看图，854科学/866报告来源一致；报告0科学调用/数组解码。9独立准备
合同最终通过（8首次通过＋1夹具修正定向复核），4标量报告合同/严格4源/Ruff6文件
通过，无旧科学或整套测试重跑；旧科学/报告/平台/迁移索引不改写。
[中文完整对照说明](./m1/m1_response_factorial_completion.zh.md) /
[English factorial guide](./m1/m1_response_factorial_completion.en.md) /
[七组结果与图](../reports/m1_response_factorial_report_20261008_v0.1.0/results.zh.md) /
[执行与审阅凭据](../reports/m1_response_factorial_evidence_20261008_v0.1.0/execution-receipt.json)。
总体主线已完成受控响应中心—精度对照模块，不是年计划全部完成。本步独立报告尚未
登记研究总览；下一步新增版本化只读适配与登记，展示七组源点统计/两类参照/交互差，
提供中英说明与原始下载，保留旧封存入口，0拟合/正演/数组解码/报告重绘。该下一步
尚未执行，不再重复这批计算。以下第143步及更早内容均为历史记录，以本段和
progress.md最新节为当前进度。

第143步已完成研究成果只读总览：第138–142步五类最终报告统一查看，15组图表、75个
原始文件，支持中英切换、保存标量/历史预算、报告读取及下载。目的：把已完成研究
转成实验前可直接浏览、可追溯的交付界面。手段：新增严格适配层和版本化登记，核对
867个去重来源，保存原字节快照；旧科学、平台代码、迁移索引及75个报告原件不改写。
14后端合同（13离线＋1本机HTTP）和6页面合同通过，4模块严格类型/5文件Ruff通过；
实际HTTP交付75/75字节一致，浏览器五研究/15张图加载、语言切换、英文正文及CSV
下载已验收。本步0拟合/正演/训练/数组解码/报告重绘，不将交付检查算作新科学成果。
使用 [.\Start-ArSpecTwin-Research.ps1](../scripts/legacy/Start-ArSpecTwin-Research.ps1) 独立启动本机
入口；启动与手动刷新核对来源，下载提供最近成功快照，不是实时文件监控。
[中文总览说明](./m1/m1_research_overview.zh.md) /
[English overview guide](./m1/m1_research_overview.en.md) /
[交付凭据](../reports/m1_research_overview_evidence_20261008_v0.1.0/execution-receipt.json)。
总体已贯通受控研究与可追溯成果交付，不是全年计划全部完成。下一步补齐源对齐中心
0.04/sigma0.03的弱约束组，同48保存观测只新增48拟合，补齐三个中心×两档精度；
不重跑旧六组，不预设改善，不改默认精度。该下一步尚未执行；下文均为历史记录。

第142步已完成偏错响应约束精度消融：中心0.02/0.06不变，标准差由0.01放宽至0.03；
同一48保存观测新增96拟合，旧四组保存复用，0新噪声/源生成/旧组恢复。目的：检验
中心依赖与随机离散程度的折中。手段：新精度唯一变化预检，复用冻结两臂运行协议，
按各组实际sigma计算pull，分别比较弱减同中心强、弱减0.04参考及同精度高减低中心。
实际548.526秒、16206优化正演、288收敛起点；94新内点＋2原温度边界保留，12预选
CPU终点通过。同精度中心平均T差501.28→313.00K，缩小37.56%；低/高中心平均绝对
误差424.35→437.76K、477.72→487.91K，两组各五点SD增加，不能宣称放宽精度更准。
中心差是有限配对差，不是精度提高率；弱减0.04同时改变中心/精度，未新增0.04/0.03。
新增3图组、6CSV、JSON、中英MD，16文件报告已看图；833科学/854报告来源一致，
0报告科学调用/数组解码。4独立定向合同通过，新增中心差单项4.39秒复核，4代码严格
检查及Ruff通过；没有重跑整套验证或实际科学任务。
[中文精度消融说明](./m1/m1_response_precision_sweep.zh.md) /
[English precision guide](./m1/m1_response_precision_sweep.en.md) /
[六组结果与图](../reports/m1_response_precision_report_20261008_v0.1.0/results.zh.md)。
总体主线推进到响应约束中心与精度的受控对照，不是全部一年研究计划完成。下一步新增
平台只读研究成果总览，统一查看/下载第138–142步五类成果，新增独立适配和版本化登记，
保留冻结来源且0科学重算。该下一步尚未执行，当前新报告仍是直链交付。下文第141步
及更早内容均为历史状态，以本段与progress.md最新节为当前进度。

第141步已完成响应约束中心偏移对照：新增中心0.02/0.06，标准差同为0.01；同一48条
保存观测、96新拟合，旧无约束与0.04参考结果保存复用，0新增噪声/源生成/旧结果拟合。
目的：检验强但偏错的响应信息是否把误差转移到温度。手段：两臂一次运行、只改变中心，
原权重/曝光/支持域/三个起点保持不变，分别保存光谱、约束和联合代价。
实际539.251秒、15886优化正演、288收敛起点；95新内点＋1温度下界保留，12预选CPU
终点通过。相对保存0.04，温度平均位移-247.60/+253.68K；平均绝对误差398.76→
424.35/477.72K，但仍低于无约束562.57K。低中心六点SD均降却仅四点RMSE降；高中心
消除原边界却总体误差升，不能用收敛/边界解除/相近谱代价代替准确性证明。
新增3图组、4CSV、JSON、中英MD，14文件报告已看图；810科学/830报告来源绑定一致，
0报告科学调用/数组解码。5独立定向合同最终通过，4新代码严格检查及Ruff通过。
[中文偏移说明](./m1/m1_response_center_sweep.zh.md) /
[English center-offset guide](./m1/m1_response_center_sweep.en.md) /
[四组结果与图](../reports/m1_response_center_report_20261008_v0.1.0/results.zh.md)。
总体已由有限精度约束推进到偏错约束的受控风险检查，不是全部研究计划完成。下一步
保持两个偏移中心，将标准差放宽到0.03，检验系统位移与随机波动折中；复用本步结果与
同一观测，只新增弱约束两臂。尚未执行。下文第140步及更早内容均为历史状态；新增报告
以独立文档交付，尚未登记平台首页。

第140步已实现有限精度响应约束接口，并完成同一48条保存含噪观测的配对恢复。
目的：将上一步发现的温度—响应—背景联合补偿，转为实际可检验的非线性约束反演。
手段：r中心0.04、标准差0.01，明确标记为合成oracle；r仍参与拟合，三种χ²分开保存，
旧48匹配模型基线不重拟合，0新增噪声/源生成。实际245.142秒、7795次优化正演、
144收敛起点，47内点＋1温度边界保留，6预选CPU终点通过。
六点温度RMSE下降9.5%–41.1%；28对绝对误差降低、19增加、1数值持平，平均绝对
误差562.6→398.8K；一点SD上升11.4%，边界1→1，不能宣称全面改善或实测精度。
16独立定向软件合同最终通过、4源严格检查/Ruff通过；797科学来源/806报告来源
保持一致。新增3图组、4CSV及中英MD，最终独立报告v0.1.1已看图、0科学重算。
[中文约束说明](./m1/m1_response_constraint_recovery.zh.md) /
[English constraint guide](./m1/m1_response_constraint_recovery.en.md) /
[结果与图](../reports/m1_response_constraint_report_20261008_v0.1.1/results.zh.md)。
总体主线推进到有限精度信息进入反演，不是全部研究计划完成。下一步检查约束中心
偏错时温度系统偏差如何变化，复用当前0.04基线与同一观测，不重复本步计算。
下文第139步及更早内容均为历史状态；本步结果暂以独立文档提供，尚未登记平台首页。

第139步已完成六源点局部可辨识性诊断：150次快速正演、21.258秒、六点两步长与
保存CPU基线核对通过，0拟合/噪声/CPU重传播。声明尺度下六点数值秩均为6，条件数
99.5–106.5；弱方向主要含温度、响应倾斜、背景斜率的联合变化。全自由温度局部能量
保留43.6–44.6%，理想固定响应约99.9%，但这不是精度或置信区间。826.452与750.387nm
区域约占投影温度能量64%。新增3图组、5CSV、中英MD；6独立定向合同最终集合、
4源严格检查及Ruff通过。796来源保持一致，旧科学批量未重算；最终报告v0.1.1独立提供。
[中文诊断说明](./m1/m1_source_point_diagnostics.zh.md) /
[English diagnostics](./m1/m1_source_point_diagnostics.en.md) /
[本步结果与图](../reports/m1_source_point_diagnostics_report_20261008_v0.1.1/results.zh.md)。
下一步实现独立响应约束接口，用保存的同一48条含噪观测检验温度恢复改善与边界变化，
不重新抽样或重拟合旧基线。下文第138步及更早内容为历史记录。

第138步完成一次新的有限含噪稳健性运行：6源点×8新抽样，48观测、96双模型分支、
288起点；94内点收敛、2温度下界受限保留，12预选含噪CPU终点通过。复用已保存
CPU无噪声均值，0源端生成/曝光重规划；实际16,871次优化正演、542.804秒。
匹配模型温度样本SD约357–967K、最大单次误差1795.1K，速度相对误差最大3.80%；
48配对中1次代价差反向。新增3组图、4CSV、中英HTML/MD，报告零科学重算/数组解码。
13个独立软件合同测试通过（最后报告绑定调整另有1次定向复核），4源严格检查/Ruff通过；
782科学来源及旧批量82文件保持绑定一致。本步新报告尚未登记到第137步平台首页。
[中文说明](./m1/m1_saved_mean_robustness.zh.md) /
[English guide](./m1/m1_saved_mean_robustness.en.md) /
[本轮中文结果](../reports/m1_saved_mean_robustness_report_20261008_v0.1.0/results.zh.md)。
下一步定位温度—柱密度—背景—响应的局部退化方向，依据诊断选择约束或曝光消融，
不继续盲目扩大抽样。下文第137步及更早内容是历史记录。

第137步已将有限批量接入默认本地平台：2配方、5只读归档、1份温度×速度展宽比较，
六源点表、4组图、中英报告及CSV/JSON/SVG下载集中可见。浏览读取封存结果，0新增
科学调用、0数组解码；原报告及子任务相对链接按严格登记映射，不改写科学文件。
33定向Python用例最终通过，11前端测试、4代码严格检查通过。
实际24次HTTP交付原字节一致，104已枚举文件绑定保持原哈希。
[中文平台说明](./m1/m1_batch_platform_integration.zh.md) /
[English platform guide](./m1/m1_batch_platform_integration.en.md) /
[本次中文平台](http://127.0.0.1:55531/index.zh.html)。
下一步进入固定源点的有限含噪恢复稳健性任务，声明新预算与种子，不重跑已完成三任务。
下文第136/135/134步为历史状态，默认目录现为v0.1.2。

第136步已实际执行第135步的有限批量一次，3场景全部completed：6源点、18条4096像素
观测、36内点收敛分支、108收敛起点、12预选off终点CPU通过；实际优化正演6305/43200，
整批552.630秒，6执行策略均选0.4s，6对照无解保留。新增4组PNG/SVG与4CSV、中英
离线比较报告；保存结果绘图不重算物理。10新报告测试、2源严格检查和Ruff通过。
无噪声匹配恢复温度误差最大0.022K、速度相对误差0.091%；含噪温度误差最高1439.8K，
18模型配对中1次代价差反向，收敛不等于可靠模型选择。第135步下文为准备阶段历史。
[中文执行说明](./m1/m1_scenario_batch_execution.zh.md) /
[English execution report](./m1/m1_scenario_batch_execution.en.md) /
[六源点中文比较报告](../reports/m1_local_batch_comparison_20261008_v0.1.1/index.zh.html)。
下一步将3新终态任务与批量比较接入本地只读平台，不重算本批及旧归档。

第135步新增有限批量配方协调器：预算预览→无计算准备→显式一次性顺序运行→跨场景
JSON汇总。实际准备3温度（14500/16500/19000 K）×2速度展宽（9000/11500 m/s），
共6源点、18观测槽、36分支、108起点；整批CPU预算18、优化正演上限43200。
本步3个子任务均prepared、8类实际计数0，不把准备说成新增科学结果。34定向测试、
2源严格类型检查及Ruff通过；失败保留并停止后续项，不自动重试/续跑。
[中文批量说明](./m1/m1_scenario_batch.zh.md) / [English batch guide](./m1/m1_scenario_batch.en.md)。
只读查询：`.venv/Scripts/python.exe -X utf8 -m workflows.run_scenario_batch summary reports/m1_local_batch_20261008_v0.1.0`。
下一步运行这份新有限批量一次，制作温度×展宽的光谱与恢复对照；不重放第129/133步。

第134步已把第133步新结果与第129步旧结果接入同一本地场景库：2配方、2只读归档，
可查看保存参数、曝光状态、耗时、预选CPU通过数和实际／预算表，并打开中英报告。
默认本地入口使用独立新版登记，不改写迁移索引或旧配置。24定向Python接口测试、
9前端测试、3源严格检查通过；六份HTTP传输原字节一致，新旧50科学文件保持原哈希。
本次0新科学计算、0实际会话任务；浏览器后续图像加载检查审批超时，不冒充通过。
[中文场景库说明](./m1/m1_local_scenario_catalogue.zh.md) /
[English catalogue guide](./m1/m1_local_scenario_catalogue.en.md)。启动新会话：
`.venv/Scripts/python.exe -X utf8 -m workflows.serve_migrated_workspace scenarios --session-directory reports/my_next_local_catalogue_session`。
下一步增加显式预算的多配方批量计划与跨场景结果汇总，推进参数扫描，不重复旧归档计算。

第133步已在当前目录实际执行新场景一次：2个源点、6条4096像素观测、12个模型分支、
36个拟合起点全部完成，4个预选off终点CPU核对通过；两点均选择0.4 s曝光，60,000计数
对照策略无解并保留。实际优化正演1,912次，约2分47秒。旧算例25份文件哈希不变。
无噪声恢复接近设定值，但个别含噪激发温度偏差约1,000 K，不将收敛解释为参数精度保证。
[中文执行报告](./m1/m1_local_scenario_execution.zh.md) /
[English execution report](./m1/m1_local_scenario_execution.en.md) /
[新模拟结果](../reports/m1_local_prepared_20261008_v0.1.0/review/index.zh.html)。
任务目录名仍含prepared，但终态已经completed，不可再次运行。下一步把新成果接入本地
场景库及报告导航，只读取保存成果，不重复计算。

第132步已解除原目录运行依赖。迁移前工作文件保存在本目录ZIP快照，运行元数据的路径、
哈希、目录身份与文件长度已本地化，数值内核和数组不重算。拒绝原目录访问的隔离检查
通过：演示900来源绑定、场景724绑定、6学习模型/192观测及4096像素保存谱可读取，
新独立任务prepared且8计数器0。849二进制文件、267核心Python文件保持原字节。
原Git的50个提交已归档；当前Git不覆盖。15定向测试和严格检查通过。
[中文完整迁移说明](./notes/workspace_self_contained.zh.md) /
[English self-contained guide](./notes/workspace_self_contained.en.md)。
建议先备份当前工作区与归档，再决定丢弃原目录；本次没有删除原目录。
下列第131步“仍依赖原目录”的表述是历史边界，已被本步替代。

第131步已将项目复制到当前新目录，并增加受约束的场景配方生成器。11,045份文件完成
逐文件哈希复制核对；新环境加载当前目录代码。新配方已登记，并准备好一份独立任务：
2源点/6观测槽/12分支/36起点预算，8个执行计数器仍为零；本步没有重跑科学算例。
48项定向Python测试通过。中英迁移说明、配方说明和日志已同步。

当前支持入口：在本目录运行
`.venv/Scripts/python.exe -X utf8 -m workflows.serve_migrated_workspace demo`。
历史来源仍只读依赖原目录，请保留原目录；这不是独立发行包。旧版Windows PowerShell
包装器受本机执行策略限制，未修改执行策略。以下旧启动说明是历史记录，未逐项重定位；
当前操作以[中文迁移说明](./notes/workspace_migration.zh.md) /
[English migration guide](./notes/workspace_migration.en.md)为准。
[中文配方说明](./m1/m1_scenario_recipe_builder.zh.md) /
[English recipe builder](./m1/m1_scenario_recipe_builder.en.md)。
当时下一步是对新目录prepared任务显式运行一次；第133步已完成该项，见顶部新报告。

第130步接入新场景任务页面：运行 `.\Start-ArSpecTwin-Scenarios.ps1`，可预览SI参数与计算预算，
显式准备、确认运行并查看状态及已保存报告。浏览与准备不计算，旧第129步结果只读。
34项定向Python测试、7项前端测试和严格类型/静态检查通过；实际元数据任务计数器为零。
[中文任务页说明](./m1/m1_scenario_browser.zh.md) / [English task entry](./m1/m1_scenario_browser.en.md)。
下一步推进受约束的场景配方生成与版本登记，支持后续参数扫描。

第129步完成新场景的配置驱动模拟—反演流程，并实际运行两个新源点：自动选出0.4 s，
保存6条观测、12个双模型分支、36个起点，全部内点收敛；4个预选CPU终点通过。
新结果有独立中英离线索引、3组PNG/SVG和SI表，旧三点不重算、不改写。
74项定向测试及严格类型/静态检查通过。
[中文流程说明](./m1/m1_scenario_pipeline.zh.md) / [English workflow](./m1/m1_scenario_pipeline.en.md)。
第130步已接入平台任务入口与新报告导航，没有重跑本次算例。

第128步新增统一本地演示入口：在项目根目录运行 `.\Start-ArSpecTwin-Demo.ps1`，
打开终端打印的地址，即可在同一地址查看模拟谱、曝光状态和三点反演结果。
默认中文，支持英文；`-CheckOnly` 只核对来源，不启动监听。现有三点结果全部只读，
不打开即计算。27项定向Python测试、7项前端测试及实际中英页面/启动/下载检查通过。
[中文使用说明](./m1/m1_demo_hub.zh.md) / [English guide](./m1/m1_demo_hub.en.md)。
第129步已完成配置驱动新场景流程，使用独立输出和明确预算，旧基准未重算。

新增独立三点反演结果页：9条保存观测、18个双模型分支、原生像素谱/残差、六参数SI表、
54个起点和12类下载已接通。界面只读，浏览、刷新、选择与语言切换均不运行科学计算。
26项定向Python测试与7项前端测试通过，实际中英页面及下载已检查；旧科学结果不改写。
[中文结果页说明](./m1/m1_recovery_results_browser.zh.md) /
[English results browser](./m1/m1_recovery_results_browser.en.md)。
启动：`.venv\Scripts\python.exe -X utf8 workflows\serve_recovery_results.py configs\platform\ar_i_m1_recovery_results_browser_v0.1.0.yaml --port 0`。
第128步已完成统一本地演示入口与结果导航，已有三点结果保持只读。

三速度点0.4 s模拟闭环已完成：第三任务新增3条观测、6个反演分支、18次起点，全部内点
收敛，2个新增CPU终点通过；前两点不重算。只读汇总现包含9条观测、18分支、54个起点，
统一SI参数表、光谱/残差与误差图已保存。43项定向测试通过，旧结果保持冻结。
[中文三点汇总](./m1/m1_planned_exposure_atlas.zh.md) /
[English three-point atlas](./m1/m1_planned_exposure_atlas.en.md)。
第127步已增加独立只读反演结果页，集中查看与下载，不自动计算。

新增规划曝光的双展宽反演：复用两份0.4 s任务的6条保存观测，共12个分支、36个起点，
全部内点收敛；4个预选CPU终点对照通过。未重新抽样，参数、加权残差、SI表和两组图已保存。
62项定向测试及严格类型/静态检查通过；含噪样本只做描述性分析，不宣称置信区间。
[中文反演说明](./m1/m1_planned_exposure_recovery.zh.md) /
[English planned-exposure recovery](./m1/m1_planned_exposure_recovery.en.md)。
第126步已补齐第三个速度点并只读合并三点结果，前两点没有重跑。

新增独立曝光任务页面：六条规划记录、实时子任务状态、原生像素谱和哈希检查后的下载，
只在按钮显式请求后执行，浏览／语言切换不计算。实际运行第2份0.4 s任务，生成3条ready
观测；现在2份完成、1份待运行、3份无解控制保留。旧源码、第一份结果和原输入不改写。
29项Python定向测试、6项前端测试和实际中英浏览器检查通过。
[中文页面说明](./m1/m1_exposure_browser.zh.md) /
[English exposure browser](./m1/m1_exposure_browser.en.md)。
第125步已将两份完成观测接入同观测双展宽恢复，产出状态、残差与CPU对照。

新增规划曝光任务：合格规划转换为独立queued任务，无解行保留但不建任务，提供准备／
显式运行／状态查询。第123步创建3份0.4 s任务并先运行第1份，产出1条理想谱＋2条含噪谱，
均无饱和，期望峰值44779 counts；第124步完成第2份，余下1份待运行，3份无解控制完整保留。
保存CPU均值的展宽规律和仪器不变，不套用固定波长宽度旧请求；64项限定测试通过。
[中文规划曝光任务](./m1/m1_exposure_jobs.zh.md) /
[English planned exposure tasks](./m1/m1_exposure_jobs.en.md)。
第123步完成包API／CLI；第124步已增加独立浏览器按钮与光谱预览，第二份也已完成。

新增模块化曝光规划：保存的ADC前模拟均值＋净计数目标＋满阱/噪声余量，返回连续区间、
最长合格候选与全部拒绝原因。三个源点在本次40000 counts、80%满阱和3倍噪声余量策略下
均选出0.4 s；60000 counts控制组全部无解。实际交付6份规划／42个候选记录，未重复正演、
抽样或拟合；54项限定测试通过。原科学输出保持冻结；尚未自动接线平台任务。
[中文曝光规划接口](./m1/m1_exposure_plan.zh.md) /
[English exposure planner](./m1/m1_exposure_plan.en.md)。第123步已完成规划转任务与一份示例运行。

新增曝光设计：复用CPU期望谱，实际完成0.2/0.5/1.0 s的54份新观测，0.1 s统计只读引用。
低两档曝光的72个双模型恢复均为内点解；1.0 s的18份饱和观测及36个阻断分支完整保留。
0.5 s三个速度点的样本SD为133/131/181 m/s，均低于0.1 s；激发温度波动并非全部单调下降。
6个预选CPU终点通过、67项限定测试通过，中英说明、三类图和CSV已保存。
[中文曝光量对照](./m1/m1_velocity_exposure.zh.md) /
[English exposure design](./m1/m1_velocity_exposure.en.md)。其曝光规划接口已由第122步补齐。

新增含噪声闭环：三个已知速度点、两个固定种子、每种子三次抽样，实际完成18份配对观测、
36个双模型恢复分支／108次起点优化：28个内点、8个触边解全部保留。
匹配模型的速度样本SD为228–298 m/s；11000 m/s点仅3/6次抽样的正确模型代价更低，
说明无噪声失配可见性不等于含噪声下的稳定判别。6个预选CPU终点对照通过，其余30个未独立检查。
已保存三类图、中英说明和CSV；79项限定测试通过，不声称模型概率或实验准确率。
[中文含噪声配对恢复](./m1/m1_velocity_noise.zh.md) /
[English paired noisy recovery](./m1/m1_velocity_noise.en.md)。下一步做曝光量对照，检查噪声波动与触边是否缓解。

新增模拟闭环：已知速度源的CPU整谱／快速自洽双输入，生成参数仅用于事后评分。
三个速度点实际完成12个内点恢复／36次优化，正确模型在CPU输入上的速度偏差
0.061%–0.114%；恒定波长失配留下更大残差和参数补偿。15次CPU整谱对照、90项
限定测试通过，三类结果图已保存；不是实验准确率、噪声显著性或热温度诊断。
[中文受控速度闭环](./m1/m1_velocity_closure.zh.md) /
[English controlled velocity closure](./m1/m1_velocity_closure.en.md)。本步包API／CLI已执行，平台入口保持原样。

新增恢复能力：恒定波长／恒定视线速度展宽的独立六参数恢复，速度域与单位单独声明。
同原观测实际完成12次多起点优化：3个内点解、1个宽度触边解，另4个源阻断分支保留；
859次快速预测和4次CPU终点线谱核对，90项限定测试通过。已生成拟合／残差、参数偏移、
逐线宽度三类图；代价下降仅表示本例假设敏感性，不是模型真实性或热温度证明。
[中文两种宽度规律恢复](./m1/m1_width_law_recovery.zh.md) /
[English width-law recovery](./m1/m1_width_law_recovery.en.md)。本步包API／CLI已接通，未新增平台按钮。

新增正演能力：可切换的恒定波长／恒定视线速度高斯展宽。逐谱线宽度与具名SI接口已接通，
同状态4个有效方案通过两级CPU线谱对照；旧模型关闭消融复现保存预测，另4个源阻断方案保留。
已生成宽度规律、原生计数和加权差谱三类图；速度是800 nm匹配约定，不是测量或拟合值。
[中文波长依赖展宽说明](./m1/m1_velocity_width.zh.md) / [English width-law guide](./m1/m1_velocity_width.en.md)。

新增研究能力：保存观测的本征宽度条件剖面。实际完成28个有效网格点／56次干扰参数优化，
并保留28个源阻断槽；1633次快速预测、零新增完整CPU传播。两条观测中，响应／背景形状
补偿不能消除大宽度造成的谱形差异；不把触边解或有限剖面解释为置信区间。
[中文宽度剖面与三类图](./m1/m1_width_profile.zh.md) / [English width-profile study](./m1/m1_width_profile.en.md)。

推荐统一入口：`./Start-ArSpecTwin-Archive-Platform.ps1`，就绪后打开 `http://127.0.0.1:8770/`。
一次启动连接四仪器模拟工作台、最新六个冻结特征模型的192条观测浏览与显式预测、
保存的同观测诊断、已完成模拟任务的最新六模型预测／结果页、显式物理恢复与结果关联，
以及重启后保存会话／结果的只读找回；
打开页面不自动计算。恢复页面将准备和一次执行分开，显示预算，按原生观测编号浏览计数／残差。
历史任务模型与最新模型分开标识，退出仅关闭
本次三个服务，任务和报告保留；端口已占用时拒绝接管。
[中文归档与找回说明](./m1/m1_session_archive.zh.md) / [English session archive guide](./m1/m1_session_archive.en.md)。
实际登记14条历史记录，两个独立会话重开同一清单，无新科学计算；54项限定Python测试与16项前端测试通过。
归档是来源绑定引用，不移动原文件、不自动续算、不代替数据备份。
阶段114入口 `./Start-ArSpecTwin-Recovery-Platform.ps1` 及其
[中文恢复平台说明](./m1/m1_recovery_platform.zh.md) / [English recovery platform guide](./m1/m1_recovery_platform.en.md) 保留原样。
阶段112／113入口 `./Start-ArSpecTwin-Native-Platform-v0.1.1.ps1` 及其
[中文说明](./m1/m1_native_platform.zh.md) / [English native-job guide](./m1/m1_native_platform.en.md) 保留原样。
旧入口 `./Start-ArSpecTwin-Platform.ps1` 保持原样；[旧版中文说明](./m1/m1_platform.zh.md) /
[Previous platform guide](./m1/m1_platform.en.md)。新旧入口不可同时占用相同端口。

同一保存任务现可独立提交既有无真值物理恢复，并与六模型的保存预测严格关联。
已实际处理一个4096像素任务：4条观测保留、2条带噪声观测的双分支恢复，12次优化，
2个收敛解／2个宽度边界解；导出192行同观测SI参数，不重新评估学习模型。
CLI／包API保留；新增恢复平台已实际从页面完成准备、预算取消／确认、一次恢复和关联导出。
本次41项Python与13项前端测试通过，实际11文件HTTP导出哈希核对通过；浏览不重新拟合。
以上为阶段114的执行范围；阶段115新增限定目录登记与重开，不改写原数值结果或重复恢复。
阶段113的v0.1.1入口只修正已有预测页的完成提示，不改写其原验收范围。
[中文同任务物理恢复](./m1/m1_native_recovery_bridge.zh.md) /
[English same-job physical recovery](./m1/m1_native_recovery_bridge.en.md)。
旧`Start-ArSpecTwin-Native-Platform.ps1`和阶段112冻结文件保留原样。

已保存的模拟任务现可独立调用最新六模型：按冻结算子提取30／60／90维特征，保存SI预测、
完整条件特征协方差、范围警告和失败／排除状态，不重跑正演、不重训、曝光只归一化一次。
实际三任务16条观测产生48次模型评估；命令行／包接口与平台按钮、结果页均已接通。
[中文任务—模型桥接说明](./m1/m1_native_job_bridge.zh.md) /
[English native-job model bridge](./m1/m1_native_job_bridge.en.md)。

已有项目可执行 `./Start-ArSpecTwin.ps1`，启动前检查来源／资源并复用或启动本机服务，
不自动生成光谱。启动、结果目录、复现实例和数据接口见
[中文模拟准备版手册](./m1/m1_preparation.zh.md) / [English quickstart](./m1/m1_preparation.en.md)。

工作台现可选择全波段 4096／2048 像素和 650–950 nm 高采样仪器配置，各自保存任务与光谱；
原 8192 像素入口及模型保持隔离。三种新配置已实际生成 12 条观测：
[中文多仪器说明](./m1/m1_instrument_profiles.zh.md) / [English instrument profiles](./m1/m1_instrument_profiles.en.md)。

三种新仪器现已接通激发温度、有效柱密度尺度、本征宽度和曝光四类扫描，独立保存
原生像素窗口的计数率、同仪器基准比值和实际边界，不插值、不拟合、不扣背景：
[中文多仪器扫描](./m1/m1_instrument_scans.zh.md) / [English instrument scans](./m1/m1_instrument_scans.en.md)。

四个保存扫描现已导出为多仪器开发数据集：24 条观测保留三个独立原生网格、SI 真值、曝光、
掩码、状态与来源，确定性重复不删除；提供显式模型资格视图，不强制训练／评估划分：
[中文数据接口](./m1/m1_instrument_dataset.zh.md) / [English dataset contract](./m1/m1_instrument_dataset.en.md)。

新增独立的多仪器数据浏览／下载入口：原生像素曲线、SI 真值、曝光、资格和重复关系同页展示，
不重新模拟、不借用旧模型。启动：
`.venv/Scripts/arspec simulate serve-m1-instrument-dataset configs/datasets/ar_i_m1_instrument_browser_v0.1.0.yaml`，
打开 `http://127.0.0.1:8770/index.zh.html`。
[中文浏览说明](./m1/m1_instrument_browser.zh.md) / [English browser guide](./m1/m1_instrument_browser.en.md)。

新增多仪器共享六参数／曝光联合设计：工况与物理分组在计算前冻结，再分别执行原有 CPU
正演。首批已实际新增 15 个工况评估、30 条观测，六目标均变化；三种原生网格保持独立。
[中文共享设计说明与光谱图](./m1/m1_shared_instrument_design.zh.md) /
[English shared-design guide and figures](./m1/m1_shared_instrument_design.en.md)。
新批次与旧浏览数据分开保存，预划分表不把开发数据改称泛化基准。

新增跨仪器共同波段接口：30 条保存观测转换为 `30×30` 波段计数率矩阵，同时保存
完整条件协方差、边界权重、实际支持区间与完整像素消融，不修改原生光谱或重算正演。
[中文特征说明](./m1/m1_common_band_features.zh.md) /
[English common-band feature guide](./m1/m1_common_band_features.en.md)。
统一输入形状不等于统一仪器响应或分辨率，缺失特征保留 NaN 和明确状态。

共享联合工况现已扩充：16 个新联合点加固定参考，三种仪器实际完成 51 个工况评估、
102 条光谱及 `102×30` 共同波段特征。全部通过预设数值 QC；新旧两批累计 21 个物理组，
旧结果不覆盖，不把跨仪器观测数量当作物理工况数量。
[中文扩充说明与四类图表](./m1/m1_shared_expansion.zh.md) /
[English expansion guide and figures](./m1/m1_shared_expansion.en.md)。
共同波段分组基线已实际训练：新旧两批逻辑合并保留 132 槽位，66 条资格行，21 个物理组；
仅训练组学习变换，验证组选正则化强度，模型冻结后评价测试。柱密度和背景幅度有预测增益，
六目标综合误差尚未胜过训练均值。两模型、逐目标误差、图表和只读批次兼容回放记录见
[中文基线说明](./m1/m1_common_band_baseline.zh.md) /
[English grouped-baseline guide](./m1/m1_common_band_baseline.en.md)。
原生局部谱线特征已实际导出：12 条已绑定谱线各五类有符号特征，保留 `132×60` 数组、
完整条件协方差和共同波段交叉块。窗口由名义 ILSF／像素网格固定，不用真值调窗；
邻线侧带、缺失及负值不隐藏，原回归基线保持冻结。
[中文局部特征与图表](./m1/m1_native_local_lines.zh.md) /
[English native local-feature guide](./m1/m1_native_local_lines.en.md)。
三种输入的分组预测对照已实际完成：六模型、36 个候选、792 条状态记录；组合输入
综合误差略低于训练均值，组合元数据模式本征标准差 RMSE 从共同模式约 5.69 pm 降至
2.98 pm，但激发温度和响应倾斜仍不足，不作六参数可靠诊断声明。
[中文三输入对照与误差图](./m1/m1_feature_comparison.zh.md) /
[English paired input comparison](./m1/m1_feature_comparison.en.md)。
原生计数有界物理恢复现已接入并执行：三种仪器 63 项 CPU 入场核对通过，9 条观测完成
联合／固定形状两臂、54 次初值优化，全部槽位与两条背景幅度触边记录保留。
联合拟合温度 RMSE 约 1288 K、本征标准差 2.64 pm；未全面改善响应和背景，收敛不等于准确。
[中文物理恢复说明](./m1/m1_native_recovery.zh.md) /
[English native recovery guide](./m1/m1_native_recovery.en.md)。
新增原生物理恢复结果浏览／导出入口：三仪器原生观测与两种保存拟合、加权残差、SI 参数、
触边／初值分歧、54 条初值日志、冻结对照与原始下载均可查看；全部 132 槽位和 264 方案记录保留。
启动：`.venv/Scripts/python -m workflows.serve_native_recovery serve configs/datasets/ar_i_m1_native_recovery_browser_v0.1.0.yaml`，
打开 `http://127.0.0.1:8771/index.zh.html`；不重新模拟或优化。
[中文结果浏览与导出](./m1/m1_native_recovery_browser.zh.md) /
[English recovery browser and exports](./m1/m1_native_recovery_browser.en.md)。
无真值观测反演任务接口已实现并实际执行：仅接受原生计数、标准差、掩码、曝光和网格，
仪器／物理配置与边界单独声明；支持导出、零计算冻结提交、一次执行、状态查询及只读回放。
一条新的保存观测完成两种配置、6 次初值优化，6 项 CPU 入场检查通过；两组激发温度均触上界，
质量状态明确保留，不将任务完成等同于参数可靠。模拟真值不作为该任务的拟合输入。
[中文任务接口与实际拟合图](./m1/m1_observation_task.zh.md) /
[English observation-task interface and fit figure](./m1/m1_observation_task.en.md)。
观测反演工作台现已接通页面登记、零计算冻结提交、后台执行一次、状态查询、原生结果与下载。
从页面实际运行了新的第 79 号观测：两组拟合均收敛、未触边，6 次优化成功；旧第 17 号结果仍只读。
启动：`.venv/Scripts/python -m workflows.serve_observation_workbench serve configs/infer/ar_i_m1_observation_workbench_v0.1.0.yaml`，
打开 `http://127.0.0.1:8772/index.zh.html`。
[中文观测任务工作台](./m1/m1_observation_workbench.zh.md) /
[English observation task workbench](./m1/m1_observation_workbench.en.md)。
三仪器观测流程现已接通：新增 4096／8192 像素匹配预设和独立包，实际各执行一次；
2048 像素第 79 号仅只读复用。两项新执行共 20 次 CPU 传播、12 次成功优化，未新增噪声。
8192 联合方案响应倾斜触上界，原样保存为边界受限，未扩边重跑。
新增只读原生光谱／残差对照图及中英文数值报告，不插值、不读取参数真值。
启动：`.venv/Scripts/python -m workflows.serve_observation_workbench serve configs/infer/ar_i_m1_observation_workbench_multi_v0.1.0.yaml`，
打开 `http://127.0.0.1:8773/index.zh.html`。
[中文多仪器任务与对照](./m1/m1_multi_observation_workbench.zh.md) /
[English multi-instrument tasks and comparison](./m1/m1_multi_observation_workbench.en.md)。
三仪器局部灵敏度分析已执行：六个保存拟合点共 126 次基底快速预测，没有新增完整 CPU
正演、优化或噪声；两步差分均通过，已有触边状态保留。弱方向主要涉及激发温度、响应
倾斜和背景斜率，数值满秩不等于可靠不确定度。新增同点四参数消融、边界斜率和可行区间，
附原生雅可比、轨迹及图，不计算置信区间。
[中文灵敏度说明与图](./m1/m1_observation_sensitivity.zh.md) /
[English sensitivity guide and figures](./m1/m1_observation_sensitivity.en.md)。
弱方向有限扰动已执行：六条路径、54 个声明点，41 个新快速预测、6 个复用基准、7 个
越界点全部保留；没有新增完整 CPU 正演、优化或噪声。输出真实模型谱形变化、线性误差、
残差目标及 SI 参数改变量；较大联合扰动的线性偏离约 8%–12%，不是置信区间。
[中文有限扰动说明与原生图](./m1/m1_weak_direction_paths.zh.md) /
[English finite-path guide and native figures](./m1/m1_weak_direction_paths.en.md)。
独立只读分析面板已接通：三仪器、六条路径、54 个声明点联动查看 SI 改变量、原生谱形、
线性余项与越界原因，提供原生 CSV 和原字节结果下载，不重新正演或拟合。
启动：`.venv/Scripts/python workflows/serve_analysis_browser.py serve configs/datasets/ar_i_m1_analysis_browser_v0.1.0.yaml`，
打开 `http://127.0.0.1:8774/index.zh.html`；旧启动器及旧工作台保持不动。
[中文分析面板说明](./m1/m1_analysis_browser.zh.md) /
[English analysis-panel guide](./m1/m1_analysis_browser.en.md)。
独立自动编排入口已完成：一次接通新观测任务／旧任务只读复用、原生对照、局部灵敏度、
有限路径及双语报告；失败和越界槽完整保留，不自动重试或改动旧任务。
新验证工况三仪器执行完毕：30 次 CPU、18 次优化、157 次分析快速预测、0 次新噪声。
54 个路径槽为 31 个新预测、6 个复用基准、17 个不可行，非精度或置信区间验收。
入口：`.venv/Scripts/python workflows/run_analysis_pipeline.py`（`plan/run/status/verify`）。
[中文编排说明、结果和图](./m1/m1_analysis_pipeline.zh.md) /
[English orchestration guide, results and figures](./m1/m1_analysis_pipeline.en.md)。
本次新结果的只读面板：`http://127.0.0.1:8775/index.zh.html`；需启动说明中的独立服务。
多物理组队列已完成：运行前检查来源、重复物理组和操作次数预算，逐组隔离，保存失败，
计数不完整时阻止后续新计算；保存组仍可只读处理，不重跑旧拟合。
实际零计算复用两组结果，汇总 12 个拟合槽和 108 个路径槽，输出状态 CSV 与双语报告。
入口：`.venv/Scripts/python workflows/run_analysis_queue.py`（`plan/run/status/verify`）。
[中文队列与预算说明](./m1/m1_analysis_queue.zh.md) /
[English queue and budget guide](./m1/m1_analysis_queue.en.md)。
分组概览已独立修正阶段表排版，旧冻结报告不改写。

批次结果导航已接通：统一选择物理组、仪器、方案和步长，联动原生光谱、SI 参数与导出；
切组与双语切换保留选择，来源漂移时清除旧展示，不执行新正演或拟合。
启动：`.venv/Scripts/python -m workflows.serve_analysis_queue_browser serve configs/datasets/ar_i_m1_analysis_queue_browser_v0.1.0.yaml`，
打开 `http://127.0.0.1:8776/index.zh.html`。
[中文导航说明与实际截图](./m1/m1_analysis_queue_browser.zh.md) /
[English navigation guide and actual screenshots](./m1/m1_analysis_queue_browser.en.md)。
批次异常筛选与可用性导出已接通：分开表示来源可查看、保存预测可用和有限变化可评估，
页面筛选不删除失败记录；完整 CSV/JSON 快照含组状态、检查原因与来源绑定，不作为训练资格。
实际保留 12 个拟合槽、108 个点：84 个有保存预测、72 个有限变化可评估、55 个有检查项。
启动：`.venv/Scripts/python -m workflows.serve_analysis_usability serve configs/datasets/ar_i_m1_analysis_usability_v0.1.0.yaml`，
打开 `http://127.0.0.1:8777/index.zh.html`；`check` 只检查，`export --directory 新目录` 保存完整快照。
[中文筛选与导出说明](./m1/m1_analysis_usability.zh.md) /
[English usability and export guide](./m1/m1_analysis_usability.en.md)。
统一只读分析启动入口已接通：`./Start-ArSpecTwin-Analysis.ps1` 核验 631 项绑定，
复用匹配服务或后台启动原筛选页面；`-CheckOnly` 零写入，`-OpenBrowser` 显式请求打开页面。
端口冲突不结束进程、不自动换端口；新启动日志独立保存，旧模拟启动器保持不动。
[中文启动说明](./m1/m1_analysis_launcher.zh.md) /
[English read-only launcher guide](./m1/m1_analysis_launcher.en.md)。
新预声明模拟批次已实际完成：四个新联合点加独立参考，三仪器共 15 个成功工况、30 条观测，
与前两批逻辑并集由 21 增至 25 个物理组；既有物理范围和数值容差不变。
新增“原生数据集→最小无真值观测包”接口，预选验证工况的三项反演任务已提交，尚未拟合。
实际三仪器光谱图、预算、状态与使用入口见
[中文批次说明](./m1/m1_predeclared_batch.zh.md) /
[English predeclared-batch guide](./m1/m1_predeclared_batch.en.md)。
入口：`.venv/Scripts/python -m workflows.run_simulation_batch`（`plan/prepare/run/status`）；
已有目录不覆盖，失败槽不删除；准备队列不冒称已完成分析。
三项新原生观测任务现已完成两臂拟合和分组比较：六臂均有参数与预测，3 臂普通收敛、
3 臂触边受限，全部保留；实际执行 30 次 CPU 基准传播、18 次优化启动、0 次新噪声。
新增原生样本索引适配，不伪造历史反演清单；比较仅读保存结果，不重拟合。
[中文反演与比较说明](./m1/m1_native_batch_recovery.zh.md) /
[English native recovery and comparison](./m1/m1_native_batch_recovery.en.md)。
六个新端点现已完成参数补偿与有限变化分析：54 个路径槽保留 33 个新预测、6 个基线、
15 个越界点；实际 159 次已有后端预测，CPU／优化／噪声均为零，旧拟合不重跑。
局部导数全部通过原规则；5 个大步长联合变化超过预设 5% 线性误差门槛，结果不据此调参。
三组只读清单现含 18 个拟合槽、162 个点，登记阶段零新计算；旧网页配置尚未切换。
[中文补偿与有限变化说明](./m1/m1_native_batch_analysis.zh.md) /
[English compensation and finite-change guide](./m1/m1_native_batch_analysis.en.md)。
实际差谱与目标变化图见上述说明；状态入口为
`.venv/Scripts/python -m workflows.run_native_batch_analysis status reports/m1_native_batch_analysis_20261005_v0.1.0`。
另一批新种子联合工况现已完成：新增 30 条光谱、六个普通收敛拟合和 54 个可行路径点，
声明模拟物理组逻辑并集 25→29，四组分析清单 24 个拟合／216 个点。原范围和算法不变。
新增一次性全流程入口，实际运行 60 次 CPU 传播、18 优化启动、15 噪声及 174 分析预测，
旧组只读复用；12 个新有限点超出原线性门槛，状态保留，不据此调参。
运行审计构建计数存在缓存别名覆盖限制，原记录保留并明确标注；保存结果算术／哈希核查
通过，没有为补计数重跑拟合或 CPU。
[中文新批次全流程说明](./m1/m1_validation_followup.zh.md) /
[English validation follow-up](./m1/m1_validation_followup.en.md)。
入口 `.venv/Scripts/python -m workflows.run_validation_followup`（prepare/run/status）。
四组保存分析已完成统一导出：24 个拟合、144 行 SI 参数、114,688 行全像素残差及
216 个路径点通过稳定身份关联，原像素轴、曝光、sigma 与掩码不变。17 个普通收敛、
7 个触边和 39 个不可行点全部保留，不混合成准确率排名；CSV／压缩 NPZ 与字段字典齐备。
实际导出与一次保存核查零新 CPU、拟合、噪声和分析预测；57 项针对性与回归测试通过。
[中文统一导出与横向对照](./m1/m1_saved_analysis_export.zh.md) /
[English unified saved-analysis export](./m1/m1_saved_analysis_export.en.md)。
入口 `.venv/Scripts/python -X utf8 -m workflows.export_saved_analysis`（export/verify）。
新增模拟学习接入已实际完成：旧 132 行特征直接复用，新增 60 行提取，共保留 192 条谱、
29 个物理组和 96 条资格含噪观测。原划分为训练 19 组／66 行、验证 5 组／15 行、测试
5 组／15 行；9 个重复参考关系保留。30／60／90 维输入与完整条件协方差已生成。
旧特征、模拟标签和划分逐元素不变；本步不训练模型，不使用拟合参数作标签。
[中文增量学习接入](./m1/m1_learning_intake.zh.md) /
[English incremental learning intake](./m1/m1_learning_intake.en.md)。
入口 `.venv/Scripts/python -X utf8 -m workflows.run_learning_intake`（prepare/run/status/verify）。
扩充数据上的六基线已实际训练：36 次候选拟合成功，按原 19／5／5 组划分进行训练、
验证选择与模型冻结后测试。六模型、1,152 条预测状态和 1,044 条分组参数误差均已保存。
共同／局部／组合的无元数据测试平均 NRMSE 为 0.557022／0.632996／0.531012；
对应仪器交互分支为 0.554350／0.598043／0.675801。训练均值基线为 0.819759。
组合无元数据支平均分最低，但温度、线宽和响应倾斜并未全部优于均值；六支温度均较差。
23 项针对性与数值测试通过；实际零新正演、物理反演、噪声和特征重提取，旧模型不重训。
[中文六基线训练与参数对照](./m1/m1_intake_ridge.zh.md) /
[English six-baseline training and target comparison](./m1/m1_intake_ridge.en.md)。
入口 `.venv/Scripts/python -X utf8 -m workflows.run_intake_ridge`（prepare/train/status/verify）。
当前 test 是已有模拟开发划分，不是新盲测。
冻结学习—物理同观测诊断已完成：按原生波长轴、像素计数、sigma、可用掩码、曝光与
仪器配置精确关联，24 个物理拟合全部对应 4 个 validation 工况的 12 条不同观测。
864 条 SI 参数对照及 192 条学习覆盖记录已保存；7 个触边拟合、84 条无物理库存的
资格观测和 96 条无噪参考均保留，固定臂最后两参数标为假设诊断，不当作自由恢复。
在这批同观测子集上，前四参数平均 NRMSE：物理联合 0.346760、物理固定 0.377521，
六个学习分支 0.465836–0.681149。该数值不是上一段 test 六参数平均分，不能直接排名。
935 项来源冻结；30 项针对性与数值测试通过。实际零新模拟、拟合、模型预测与特征重提取。
[中文同观测联合诊断](./m1/m1_joint_diagnostics.zh.md) /
[English same-observation joint diagnostics](./m1/m1_joint_diagnostics.en.md)。
入口 `.venv/Scripts/python -X utf8 -m workflows.export_joint_diagnostics`（export/verify）。
最新六模型的本地预测／浏览入口已接通：可切换全部 192 条保存观测、三仪器和六模型，
联动原生谱图、六参数 SI 输出、pm 辅助显示与资格；默认只读，点击才进行单条预测。
400 项来源绑定；每个接受请求独立保存成功／排除／异常回执，不覆盖旧科学结果。
三仪器×六模型的 18 次实际单条输出与保存 CPU 结果最大归一化差异为 1.83e-15，
限值 1e-10；另一次页面预测已完成。40 项 Python 及 3 项前端测试通过。
[中文最新模型预测入口](./m1/m1_prediction_browser.zh.md) /
[English latest-model browser](./m1/m1_prediction_browser.en.md)。
启动 `./Start-ArSpecTwin-Predictions.ps1`，或
`.venv/Scripts/python -X utf8 -m workflows.serve_frozen_predictions`（serve/predict；新会话目录）。
临时测试服务已关闭，回执保留；守卫检查点与后续 UI 请求的计数范围分别记录。
下一步统一模拟、最新模型预测及同观测诊断的导航入口，明确版本与结果来源，不重训当前模型。

当前版本为 `0.1.0`，已包含 M0/M1 正向链路、通用 OES 仪器模型、NIST ASD 导入、
速率表适配、15 状态 reduced CR/M2 软件链路、基础反演与可辨识性工具。仓库不再分发
第三方原子/截面数据库，也不作任何实验诊断精度声明。

首次接触项目可先读[中文知识手册](./notes/project_knowledge_handbook.zh.md)或
[English handbook](./notes/project_knowledge_handbook.en.md)；两版均说明物理模型、
软件模块、数据来源与结果解释边界。
新增多批离线光谱平台说明：
[中文](./m1/m1_expanded_portal.zh.md) / [English](./m1/m1_expanded_portal.en.md)。
可切换 200 条保存观测，联动查看选定像素谱图、真值和新旧模型预测；页面只展示已保存结果。
新增可追踪 CPU 任务接口：
[中文](./m1/m1_simulation_job.zh.md) / [English](./m1/m1_simulation_job.en.md)。
支持冻结提交、单次执行、JSON 状态查询和失败／产物索引；已实际生成 8 条完整像素光谱。
本机页面提交与状态查询现已接通，旧离线入口与科学快照不覆盖：
[中文工作台说明](./m1/m1_workbench.zh.md) / [English workbench guide](./m1/m1_workbench.en.md)。
支持受限参数表单、后台 CPU 执行、工况／观测谱图切换和旧结果库；已从页面实际提交联合任务。
启动：`.venv/Scripts/arspec simulate serve-m1-workbench configs/simulate/ar_i_m1_workbench_v0.1.1.yaml`。
新任务保存光谱现可显式接入六个既有模型，查看 SI 六参数配置值／估计及 QC，不重新训练：
[中文预测说明](./m1/m1_job_prediction.zh.md) / [English inference guide](./m1/m1_job_prediction.en.md)。
预测产物独立保存，不改写原模拟任务或将新观测自动并入学习集。
新增批量工况入口：固定基准＋最多 6 个请求工况，共享种子与重复数，联动光谱、模型和
逐工况质量／偏差汇总；模拟与预测汇总分别保存。
[中文批量说明](./m1/m1_workbench_batch.zh.md) / [English batch guide](./m1/m1_workbench_batch.en.md)。
新增四类单参数扫描预设，其他参数固定基准；全工况理想光谱可切换原始计数／每秒计数，
并独立保存 12 个谱线窗口的响应、QC、CSV 和图（窗口含背景，不是谱线辐亮度）。
[中文扫描说明](./m1/m1_parameter_scan.zh.md) / [English scan guide](./m1/m1_parameter_scan.en.md)。
新增源谱线／背景／暗计数贡献分解，分别经过相同 CPU 仪器链路，并与保存线性期望
核对闭合；独立保存分量、窗口份额、QC 和图，不从含噪观测拟合或扣背景。
[中文分解说明](./m1/m1_job_components.zh.md) / [English component guide](./m1/m1_job_components.en.md)。
纯线宽扫描现可生成独立分辨对照：区分源积分、全探测器计数率、窗口峰值／计数和，
展示像素积分前的名义高斯预算及采样告警，不将其称为测得的 FWHM 或本征宽度恢复。
[中文线宽响应说明](./m1/m1_width_response.zh.md) / [English width-response guide](./m1/m1_width_response.en.md)。
四组已保存扫描现有统一对照入口：联动 12 个谱线窗口、计数／计数率与全波段视图，
区分总窗口、谱线分量和原生峰值；不重新正演、抽样或拟合。
[中文四轴对照说明](./m1/m1_scan_comparison.zh.md) / [English comparison guide](./m1/m1_scan_comparison.en.md)。
本机入口：`http://127.0.0.1:8769/scan-comparison/index.zh.html`。
最新开发工况扩充与新版基线对照见
[中文说明](./m1/m1_development_expansion.zh.md) / [English guide](./m1/m1_development_expansion.en.md)：
新增 16 个同域组合，保留 200 条联合观测，训练可用行由 75 增至 114；
新摘要响应倾斜误差改善但其他目标存在取舍，旧模型与独立评价快照不覆盖。
截至 2026-10-01 的主线、物理机制、软件构建、调试管理和后续节点详见
[中文阶段报告](./notes/project_stage_report_2026-10-01.zh.md) /
[English interim report](./notes/project_stage_report_2026-10-01.en.md)；报告 v1.1 增补计算演练、
参数关系、数据合同、调试与发布流程图解，静态结构图同时提供 PNG/SVG。
六参数与曝光联合 Sobol/LHS 模拟入口见
[中文说明](./m1/m1_joint_design.zh.md) / [English guide](./m1/m1_joint_design.en.md)；
复用 CPU 正演，计算前固定分区，完整保留理想参考、含噪观测及失败状态。
联合观测可直接导出标准学习视图，无需先逐条拟合：
[中文说明](./m1/m1_joint_learning_dataset.zh.md) / [English guide](./m1/m1_joint_learning_dataset.en.md)；
格式 1.1 明确保存空反演对照轴，通用读取器仍兼容已有格式 1.0 数据。
首个联合模拟域学习基线已实际训练，保存六目标预测、分组误差与模型参数：
[中文说明](./m1/m1_ridge_baseline.zh.md) / [English guide](./m1/m1_ridge_baseline.en.md)。
温度等目标的留出工况误差仍较大；低维光谱特征结果见下文，不作实验精度声明。
低维谱线摘要基线已执行，40 个摘要加掩码共 80 通道，平均留出误差与温度恢复改善，
柱密度及背景幅度有退步；完整取舍见
[中文说明](./m1/m1_summary_ridge.zh.md) / [English guide](./m1/m1_summary_ridge.en.md)。
同上能级支线与条件背景分离已完成三组实际消融，保留无效代理和参数间取舍：
[中文说明](./m1/m1_branch_ablation.zh.md) / [English guide](./m1/m1_branch_ablation.en.md)。
联合组验证优势很小，模型排名仍属暂定。
统一批量预测入口已实际运行：三类保存模型各生成 99 条预测、保留 33 条排除参考，
无需新训练或待预测真值，输出六参数、质量标记及中英文 HTML/MD：
[中文说明](./m1/m1_saved_prediction.zh.md) / [English guide](./m1/m1_saved_prediction.en.md)。
统一离线演示入口现已接通模拟谱图、预测和质量报告，配置构建命令见
[中文说明](./m1/m1_demo_portal.zh.md) / [English guide](./m1/m1_demo_portal.en.md)。
历次执行说明已集中为[简明执行日志](./notes/execution_log.zh.md) /
[English execution log](./notes/execution_log.en.md)，原文件全部保留。
冻结模型的新工况评价已实际完成：8 个新工况、24 条含噪评价谱；摘要与支线联合模型
综合误差接近，逐组删除会互换排名，未更改默认模型。详见
[中文说明](./m1/m1_frozen_evaluation.zh.md) / [English guide](./m1/m1_frozen_evaluation.en.md)。
开发工况扩充及旧／新版比较已完成，详见上方对应说明；模型误差取舍仍保留。
文件制 M1 线宽状态报告见[中文说明](./m1/m1_width_ablation_report.zh.md) /
[English note](./m1/m1_width_ablation_report.en.md)；已完成固定 ILSF 与无约束两态的
CPU 合成谱重算，独立约束组代码接口已接入，真实结果须待经审核的独立来源输入。
线宽失配的可复现谱图与参数误差图见
[中文说明](./m1/m1_width_ablation_figures.zh.md) /
[English note](./m1/m1_width_ablation_figures.en.md)；图中触边拟合有单独标记，
不可辨识状态不画作零误差。
实验前五类模拟产物的可追溯索引见
[中文说明](./m1/m1_pre_experiment_index.zh.md) /
[English note](./m1/m1_pre_experiment_index.en.md)；各模块条件不完全相同，
索引保留原状态而不合并成精度排名。
从五个输入配置/来源文件复建预览和场景谱的第一阶段批处理配方见
[中文说明](./m1/m1_forward_recipe.zh.md) /
[English note](./m1/m1_forward_recipe.en.md)；原子快照仍须用户本地提供。
由六个已验证源端产物重跑像素与电子学试筛的第二阶段配方见
[中文说明](./m1/m1_detector_pilot_recipe.zh.md) /
[English note](./m1/m1_detector_pilot_recipe.en.md)；它复用固定源辐亮度，
保留失败状态，输入来自已验证的源端产物。
六条上游预览→CPU 场景→后端审计→背景→源端传输的配置驱动配方见
[中文说明](./m1/m1_detector_source_recipe.zh.md) /
[English note](./m1/m1_detector_source_recipe.en.md)；各分支独立保留失败状态。
从六分支运行自动生成下游配方并执行试筛的入口见
[中文说明](./m1/m1_detector_pipeline.zh.md) /
[English note](./m1/m1_detector_pipeline.en.md)；无需手填六个源端路径。
新管线标称/参考源与显式 0.09/0.11 nm 模拟真值接入线宽报告及图示，见
[中文说明](./m1/m1_width_pipeline_handoff.zh.md) /
[English note](./m1/m1_width_pipeline_handoff.en.md)；两条真值源现在也可从配置重建，见
[中文说明](./m1/m1_width_truth_source_recipe.zh.md) /
[English note](./m1/m1_width_truth_source_recipe.en.md)。
M1 谱线、源端连续谱和受约束 ILSF 宽度的联合数值内核见
[中文说明](./m1/m1_constrained_width.zh.md) /
[English note](./m1/m1_constrained_width.en.md)；合成测试与文件制逐场景接口均已接入。
受独立约束的高斯双宽度数值内核见
[中文说明](./notes/gaussian_width_decomposition.zh.md) /
[English note](./notes/gaussian_width_decomposition.en.md)；目前只用于已知谱线强度的
算法消融，尚未构成完整 M1 参数反演。
独立 ILSF 宽度标定的准入接口见[中文说明](./m1/m1_ilsf_width_constraint.zh.md) /
[English note](./m1/m1_ilsf_width_constraint.en.md)；当前无标定值，双宽度反演不放行。
本征线宽与仪器宽度的结构可辨识性见
[中文说明](./m1/m1_ilsf_width_identifiability.zh.md) /
[English note](./m1/m1_ilsf_width_identifiability.en.md)；当前高斯谱线模型不能单凭
谱线形状同时独立反演这两项宽度。
最新无噪声系统失配对照见[中文说明](./m1/m1_systematic_mismatch.zh.md) /
[English note](./m1/m1_systematic_mismatch.en.md)；其 ILSF 宽度失配条件全部触边，
仅代表当前合成场景的模型敏感性。
最新的固定辐亮度像素采样试运行见[中文说明](./m1/m1_pixel_sampling_fixed_source.zh.md) /
[English note](./m1/m1_pixel_sampling_fixed_source.en.md)；项目总进度见
[progress.md](./progress.md)。
4096 像素档的电子学单因素压力测试见[中文说明](./m1/m1_electronics_sensitivity.zh.md) /
[English note](./m1/m1_electronics_sensitivity.en.md)。
像素档与电子学有序压力点的第二种子复核见
[中文说明](./m1/m1_electronics_seed_sweep.zh.md) /
[English note](./m1/m1_electronics_seed_sweep.en.md)；4096 像素的单种子通过不可视为稳定结论。


---

## 2026-12-07 由 README.md 迁出的早期阶段说明（A8 瘦身，逐字保留）

> 以下段落原位于根目录 README.md，于 2026-12-07 完成 A8 瘦身时原样迁入本文件；相对路径已按 docs/ 目录层级修正。当前入口见 [../README.md](../README.md) 与 [MANUAL.zh.md](./MANUAL.zh.md)。

## 当前项目入口 / Current project entry — 2026-10-28

- [当前项目说明与阶段进度（中文）](./project_status.zh.md) / [Current project description and progress](./project_status.en.md)。包含主线、物理/软件框架、代表模拟图、已完成成果、工程边界和后续顺序。
- 当前已具备15态139过程条件正演、29线/通用仪器、五温度库及局部非整数温度正演、检索/补偿诊断和双语机制/混合结果页。并非仍停在环境整改阶段；也未证明完整物理闭合、普遍参数唯一性或实测精度。
- 物理候选状态（C751）：BSR62339原表已取得，1.772 eV追溯至同组显示能级差，12通道显示能量环核对通过；与本地能级体系的物理兼容性仍待解决，没有应用能量修正或晋级。[中文诊断](./m2/m2_bsr_energy_alignment.zh.md) / [English diagnosis](./m2/m2_bsr_energy_alignment.en.md)。
- [实际进度与验证边界](./progress.md) / [独立执行计划](../tasks/engineering_audit_20261023.md)。原plan/todo保留历史，不以其旧状态覆盖最新完成记录。既有质量约束不变，无自动commit/push。

最新JC1–JC3：新增密度与两β联合翻倍工况，信号近2倍、谱形接近基线，量化参数补偿与线强倍率非乘法性。全阶段仅1CR/1正演；最终采用v0.1.1，首版外层来源失效记录保留。[中文分析](./notes/joint_condition.zh.md) / [English](./notes/joint_condition.en.md)。

最新EX1–EX3：12组保存典型案例可交互选择，与同政策基线比较计数和归一化谱形；完整像素/配置可下载，未新增物理计算。[中文案例页](../reports/m2_example_gallery_20261028_v0.1.0/index.zh.html) / [English gallery](../reports/m2_example_gallery_20261028_v0.1.0/index.en.html) · [使用与核验](./notes/example_gallery.zh.md)。浏览器通过受限本地HTTP预览验证，file://直开未验收；预览已关闭。

最新W4：完整三服务平台接入收尾，新旧令牌与保存页包装兼容修复；45测试及13页面/9拒绝/11下载验收通过，HTTP正常关闭。启动：`Start-ArSpecTwin-Configured.ps1`，先用`-CheckOnly`预检。[中文启动与边界](./notes/configured_startup.zh.md) / [English](./notes/configured_startup.en.md)。完整浏览器结果展示仅部分验证，旧脚本保留。

最新W1–W3：非整数温度网页提交/结果/下载核心链路完成，29项测试及实际HTTP、双语浏览器交互通过。完整新运行时三服务启动待补，旧演示脚本未改。[中文使用](./notes/configured_web.zh.md) / [English](./notes/configured_web.en.md)。

最新PC1–PC3：相同单因素条件的两阈值政策对照完成。总体响应顺序一致，β1s2的微小811/750线比响应存在变号。[中文](./notes/onset_policy_controls.zh.md) / [English](./notes/onset_policy_controls.en.md)。

已完成OF1–OF3：ne与两β单因素对照已完成，分别保存亮度、归一化谱形、29线和15态响应。[中文](./notes/one_factor_controls.zh.md) / [English](./notes/one_factor_controls.en.md)。当前仅Te2.5/zero_onset三个条件。

已完成PN1–PN3：非整数Te2.25/2.5/2.75节点可按JSON配置ne与两β，复用精确速率做单条件正演。[中文使用](./notes/noninteger_node.zh.md) / [English](./notes/noninteger_node.en.md)。本轮完成一个2.5eV条件，不宣称其他新条件均已运行。

最新演示入口：`Start-ArSpecTwin-Research-Demo.ps1`（`-CheckOnly`先检查启动计划），复用最新保存结果运行时。[中文操作](./notes/research_demo.zh.md) / [English tour](./notes/research_demo.en.md)。完整启动及9页面通过；测试会话已关闭，浏览器英语交互未完成验收。

已完成FW1–FW3：窗口SSE与排序归账完成，揭示811与750区域对相邻温度的相反偏好；保留全部像素余项，复用旧分析和机制说明。[中文](./m2/m2_feature_windows.zh.md) / [English](./m2/m2_feature_windows.en.md)。本轮未新增平台层。

已完成RP1–RP3：八组全谱/局部有符号残差已接入原节点页面，并导出PNG/SVG、CSV与NPZ；可查看偏差的正负、位置和原SSE核对。[中文](./m2/m2_pixel_residuals.zh.md) / [English](./m2/m2_pixel_residuals.en.md)。

已完成NC1–NC3：已有非整数温度页现可并列查看保存的固定/自由亮度排序、a、原始SSE、ΔSSE与相对残差。新入口与范围：[中文](./m2/m2_node_comparison.zh.md) / [English](./m2/m2_node_comparison.en.md)。本轮验证真实HTTP处理器链，完整多服务启动与浏览器视觉未重验。

已完成N1–N3：六组已保存非整数温度正演已接入统一平台，双语参数/像素谱/来源与下载可查看。[中文使用说明](./m2/m2_node_platform.zh.md) / [English guide](./m2/m2_node_platform.en.md)。完整服务HTTP联调后已关闭测试会话；使用新启动入口开启独立会话。

来源阶段C751：本轮兼容来源核查已结束，两候选仍隔离；本轮已完成非整数温度正演页面入口，不以候选数据未知阻塞现有平台。[中文](./m2/m2_751_compatibility.zh.md) / [English](./m2/m2_751_compatibility.en.md)。


当前可复现基准见
[`reports/m1_reference_v0.1.0.md`](../reports/m1_reference_v0.1.0.md)。默认仪器配置覆盖
200–1100 nm；M1 氩原子示例使用 650–950 nm 子区间。所有默认响应与噪声参数均是可替换的
模拟假设，不代表具体光谱仪标定。

实验前可用 `simulate preview-m1` 生成 M1 本征线谱与通用仪器像素谱的 PNG、SI 数值数组和
来源哈希清单。示例参数复用已有的 1.5 eV 激发温度与柱密度/线宽模拟假设；若本地已导入
Ar I 原子快照，可将其路径传给上面的命令，在 650–950 nm 查看 12 条候选谱线。输出目录不能
覆盖，`validate-preview` 只检查文件完整性。快照权利状态仍未审核时，生成图和数组只保留在
本地，不进入发行包；M2 不会在缺少真实速率/弛豫输入时用占位值生成谱图。
预览生成后可用 `simulate inspect-preview-lines` 直接查看逐线波长、积分辐亮度及相对份额；
这不是探测器像素计数。参见[中文说明](./m1/m1_preview_line_summary.zh.md) /
[English note](./m1/m1_preview_line_summary.en.md)。
`simulate compare-m1-scenarios` 可进一步对照激发温度、柱密度和本征线宽假设的完整像素谱，
逐场景保留网格检查与失败状态；见[中文说明](./m1/m1_scenario_comparison.zh.md) /
[English note](./m1/m1_scenario_comparison.en.md)。
场景间差谱还可按通用仪器噪声假设扫描曝光时间，输出排除饱和像素后的计数空间距离；
见[中文说明](./m1/m1_scenario_noise_exposure.zh.md) /
[English note](./m1/m1_scenario_noise_exposure.en.md)。
消除整体亮度影响后的带符号像素残差及互斥谱线邻域贡献可生成图谱；
见[中文说明](./m1/m1_scenario_shape_atlas.zh.md) /
[English note](./m1/m1_scenario_shape_atlas.en.md)。
逐个移除谱线邻域并重新拟合整体亮度，可检查模拟谱形差异对波段的依赖；
见[中文说明](./m1/m1_band_ablation.zh.md) /
[English note](./m1/m1_band_ablation.en.md)。
同一区域划分下的多档曝光消融结果可进一步汇总，检查首要残差波段是否改变；
见[中文说明](./m1/m1_band_exposure_comparison.zh.md) /
[English note](./m1/m1_band_exposure_comparison.en.md)。
两个有限参数扰动的谱形残差可在共同像素和共同权重下计算方向余弦，诊断模拟中的
温度—线宽混淆；见[中文说明](./m1/m1_shape_confusion.zh.md) /
[English note](./m1/m1_shape_confusion.en.md)。
基线附近的 `±5%/±10%` 激发温度与线宽扰动可通过完整 M1 正演形成局部谱形雅可比，
比较两档步长与奇异值；见[中文说明](./m1/m1_local_shape_steps.zh.md) /
[English note](./m1/m1_local_shape_steps.en.md)。

M2 拓扑见
[`configs/models/ar_i_4s4p_cr_topology_v0.1.0.yaml`](../configs/models/ar_i_4s4p_cr_topology_v0.1.0.yaml)。
它冻结软件状态连接和消融开关，但不包含或暗示真实电子碰撞速率；运行研究级 M2 前必须
导入经过来源、状态映射和权利审查的速率快照。
当前合成网络的 54 条 M2 全链正演软件压力检查见
[`中文说明`](./m2/m2_forward_stress_audit.zh.md) / [`English note`](./m2/m2_forward_stress_audit.en.md)；
其中的速率和仪器参数均为 test-only，不能作为氩等离子体预测。
可查看的基线/消融像素谱及逐像素 CSV 见
[`中文预览说明`](./m2/m2_forward_pair_preview.zh.md) / [`English preview note`](./m2/m2_forward_pair_preview.en.md)。
覆盖全部 27 组条件、保留失败状态的合成消融总览见
[`中文总览说明`](./m2/m2_forward_ablation_overview.zh.md) / [`English overview note`](./m2/m2_forward_ablation_overview.en.md)。
同一合成网格上 `0.9×/1.0×/1.1×` 的阶跃激发速率扰动检查见
[`中文敏感性说明`](./m2/m2_rate_sensitivity.zh.md) / [`English sensitivity note`](./m2/m2_rate_sensitivity.en.md)；倍率不是物理不确定度。
同一扰动方法扩展到全部电子碰撞过程组的完整排序和逐组留档见
[`中文排序说明`](./m2/m2_rate_group_ranking.zh.md) / [`English ranking note`](./m2/m2_rate_group_ranking.en.md)。
逐探测器像素的速率敏感性数据表与合成热图见
[`中文图谱说明`](./m2/m2_pixel_sensitivity.zh.md) / [`English atlas note`](./m2/m2_pixel_sensitivity.en.md)；单线夹具尚不能提供多谱线波段选择结论。

当前本地数据层已解析官方 LXCat 2 Puech Ar 完整截面集并映射全部 14 个目标能级；
下一步仍需通过带版本的 BOLSIG+ 工作流生成速率系数。Puech 快照没有 4s→4p 阶跃截面，
因此该物理组默认关闭，不能用经验占位值代替。

已提供严格的 BOLSIG+ CSV 交换格式导入器：绑定截面、求解器输入和求解器输出三类哈希，
保留失败行报告，并要求 14 个基态激发过程精确匹配。导入还须提供原执行请求目录和 CR 拓扑，
核对约化电场轴、过程列顺序及原子/截面身份；见[中文说明](./notes/bolsig_import_request_binding.zh.md)
/ [English note](./notes/bolsig_import_request_binding.en.md)。文件式 M2 正演也会核对速率快照
与拓扑文件的哈希绑定；旧快照仅以明确的 `unbound_legacy` 状态继续用于软件检查。
仓库中的纯 Ar、300 K 配置只是运行
元数据模板，不代表已经执行或验证了 BOLSIG+。
速率快照和失败行报告均不覆盖已有文件，重复导入时请指定新的输出路径。

BOLSIG+ 外部运行交接包见
[`reports/m10_ar_i_bolsig_run_request_v0.1.0/INSPECTION.md`](../reports/m10_ar_i_bolsig_run_request_v0.1.0/INSPECTION.md)。
它冻结 41 个约化场点和 14 个速率列，并要求保留原生输入、原生输出与 SI 交换表；当前状态
是 `prepared_not_executed`，包中没有速率系数。0.1–1000 Td 范围是宽覆盖软件假设，运行前
仍需按实际工况进行人工复核。

4s 有效弛豫采用独立、带来源哈希的输入快照；程序要求四个 4s 能级各有且仅有一个返回
基态的正一阶速率。仓库不提供通用默认值，因为它取决于气压、组分、几何、扩散和壁面条件。

相应的无数值证据接收包见
[`reports/m11_ar_i_4s_relaxation_evidence_request_v0.1.0/INSPECTION.md`](../reports/m11_ar_i_4s_relaxation_evidence_request_v0.1.0/INSPECTION.md)。
它精确列出四个目标态、六类条件证据和现有消融开关，状态为
`blocked_missing_external_evidence`；其中没有弛豫率，也不会复用通用 BOLSIG+ 温度假设冒充
实际气体温度。

M6 批量执行内核支持固定种子的 Sobol/LHS 设计、逐样本随机种子、三态结果
（`success`、`qc_failed`、`model_failed`）、失败行保留、内容哈希、NPZ/JSON 和自动
`DATA_CARD`。批量产物 schema 1.1 同时保存逐样本、逐像素的饱和、坏点和宇宙射线掩膜，
并用独立可用性标志区分“全 false”与“未提供”；旧 schema 1.0 仍可读取，但下游只能在
显式允许时从计数或仪器配置重建掩膜。当前 tiny 基准仅为软件契约测试，不是氩等离子体数据。

首个 128 样本 M1 debug 假设域已生成，检查报告见
[`reports/m6_ar_i_m1_debug_assumption_v0.1.0/INSPECTION.md`](../reports/m6_ar_i_m1_debug_assumption_v0.1.0/INSPECTION.md)。
其中 5 条满阱光谱标为 `qc_failed` 并保留；`excitation_temperature_eV` 始终表示激发温度，
不是电子温度。

M7 已加入多起点 WLS/MAP 诊断与精确积分谱线闭环。128 个 M6 设计点的恢复报告见
[`reports/m7_ar_i_m1_line_recovery_v0.1.0/DATA_CARD.md`](../reports/m7_ar_i_m1_line_recovery_v0.1.0/DATA_CARD.md)。
该基线关闭线型、仪器响应和探测器噪声，只验证软件闭环与参数可辨识性；它不代表从模拟
探测器计数或实验光谱恢复参数的性能。

随机探测器计数的三参数反演也已执行，检查结果见
[`reports/m7_ar_i_m1_count_recovery_v0.1.0/INSPECTION.md`](../reports/m7_ar_i_m1_count_recovery_v0.1.0/INSPECTION.md)。
预先配置的软件 QC 下，128 个样本中 64 个通过、64 个保留为 `qc_failed`，没有优化或模型
失败。柱密度恢复较稳定，但低计数下激发温度误差显著；本征宽度受 0.5 nm 仪器展宽限制，
部分解命中边界。这些结论仅适用于当前通用仪器模拟假设。

已知每个合成样本真实本征宽度的 oracle 消融见
[`reports/m7_ar_i_m1_known_width_ablation_v0.1.0/INSPECTION.md`](../reports/m7_ar_i_m1_known_width_ablation_v0.1.0/INSPECTION.md)。
它把边界命中从 33 降至 15，但 QC 通过数只从 64 增至 70，激发温度超出 10% 的样本仍为
51 个。因此在当前假设域内，低计数时谱线强度比信息不足是激发温度恢复的主要限制；真实
宽度 oracle 不可用于实际部署。

局部 Fisher 可靠性诊断见
[`reports/m7_ar_i_m1_local_fisher_v0.1.0/INSPECTION.md`](../reports/m7_ar_i_m1_local_fisher_v0.1.0/INSPECTION.md)。
预设的 `σ[ln(T_exc)]≤0.1`、满秩且非边界规则具有 85.5% 精确率和 84.3% 特异度，但召回率
只有 61.0%。这只是同一批合成样本上的回顾性结果，必须用独立随机种子复核后才能作为自动
质量门槛。

固定判据的独立随机种子复核见
[`reports/m8_ar_i_m1_local_fisher_holdout_v0.1.0/INSPECTION.md`](../reports/m8_ar_i_m1_local_fisher_holdout_v0.1.0/INSPECTION.md)。
留出集使用新的 Sobol 设计种子和探测器噪声种子，并通过程序验证生成合同、Fisher 判据和
真值评分规则均未改变。精确率为 91.2%、召回率为 67.5%、特异度为 90.2%，预测不确定度与
实际激发温度误差的 Spearman 相关为 0.764。结果支持把它作为当前合成假设域内的警告指标，
但召回率仍不足以把它提升为硬质量门槛；这也不构成仪器或实验验证。

信号水平、仪器分辨率和光谱覆盖范围的局部可辨识性扫描见
[`reports/m8_ar_i_m1_signal_resolution_coverage_map_v0.1.0/INSPECTION.md`](../reports/m8_ar_i_m1_signal_resolution_coverage_map_v0.1.0/INSPECTION.md)。
112 个假设网格点均为局部满秩，但只有 44 个满足固定激发温度不确定度判据，说明“满秩”
并不等同于“测得准”。在参考切片中，较宽 ILSF 对激发温度影响较小，却使本征宽度的不确定度
显著增大；缩短谱段也会提高达到激发温度判据所需的信号水平。该结果采用固定像素间距、平坦
响应和 Asimov 期望计数，只能用于后续仿真与设备需求分析，不能当作真实光谱仪指标。

逐像素探测器掩膜的存储与消费回放见
[`reports/m8_ar_i_m1_mask_storage_contract_v0.1.0/INSPECTION.md`](../reports/m8_ar_i_m1_mask_storage_contract_v0.1.0/INSPECTION.md)。
新版 128 样本数据集中三类掩膜均完整可用；计数反演的 128 条记录全部使用存储掩膜，且与
相同计数的旧格式回放逐字段一致。该检查验证的是数据与软件契约，不是实验或仪器标定。

真实数据接收协议 `EXP-AR-v1.0.0` 见
[`docs/experimental_data_intake.md`](./notes/experimental_data_intake.md)。接收器会只读检查每个
光谱、暗场和标定 CSV 的路径、来源版本、访问日期、权利状态、单位、结构与 SHA-256，并把
每个失败文件保留在审计报告中。机器通过只表示 `ready_for_human_review`；未完成人工审核时
不会进入实验反演，也不会把通用仪器参数冒充标定值。

机器接收报告之后可用只读 observation adapter 检查下游数组接口。它默认只接受人工批准的
intake，逐测量保留 `loaded`/`blocked` 状态，并检查文件哈希、波长介质、探测器掩膜、像素
对齐和校准覆盖；不会自动暗扣、拟合、插值、平滑或执行反演。显式开发模式可以读取机器通过
但待审的数据，不过始终标记为不可用于科学结论。

实验预处理层已预留 `CountVarianceProvider` 插件协议。默认策略只做明确匹配的一一暗场减除，
保留负计数及其掩膜，并记录关闭暗扣的消融路径；没有经过来源审查的增益和读出噪声时，方差
状态保持 `unavailable`，不会生成任意权重或宣称已可进行加权反演。

实验 instrument context 编译器把已预处理观测与独立、来源哈希绑定的探测器电子学快照接到
现有通用光谱仪 forward model。像素边界生成方法显式版本化，ILSF/响应不允许物理外推；若已
执行暗扣，正演中的暗电流会关闭以避免重复计算。波长、响应和绝对转换不确定度会保留，但
完整不确定度传播仍明确标为未实现。

实验预测可通过 `build_experimental_likelihood_context` 与上述观测、预处理和仪器身份严格
绑定，再由 `compare_experimental_prediction` 生成完整像素轴及有效像素轴的计数残差。无效
预测和协方差提供器错误会保留为显式阻断状态。只有实验计数方差与经审核的完整标定协方差
提供器同时存在时，才计算相关高斯似然；当前仓库不会用合成探测器权重或零标定误差替代它们。

M1 与 M2 本征谱可统一交给 `predict_calibrated_detector_counts`，得到与实验预处理约定一致的
完整像素确定性计数。接口禁止源网格超出 ILSF/响应标定域；对于已暗扣数据，样品和暗场分别
经过饱和、非线性和 ADC 量化后再相减。源数组、预处理、标定、仪器编译和电子学身份均随
预测保留，随机探测器噪声与宇宙射线在似然正演中明确关闭。

`build_experimental_m1_forward_context` 与 `make_experimental_m1_log_evaluator` 已将具名正值
参数（激发温度、上能级柱密度、本征高斯宽度）接入这条标定预测链。每次评估保留原子快照、
谱线选择的实际文件哈希和显式失败状态；provisional 物理输入不会被视为实验审批。该接口
只生成数值预测/比较，不执行实验参数拟合，也不把激发温度称为电子温度。

`build_experimental_m2_forward_context` 与 `make_experimental_m2_log_evaluator` 进一步把
`E/N`、电子密度、总氩密度、视线长度和本征高斯宽度接入已有的 reduced-CR→本征谱→标定像素
链。拓扑、速率、谱线选择和可选的 4s 弛豫输入逐次核验文件哈希；具名过程开关与消融、CR
失败及比较失败均保留。该接口只表示软件正演可运行，未执行 M2 参数拟合或 G2 实验验证；
未提供完整计数方差与经批准的校准协方差时，加权似然仍阻塞。

`ExperimentalForwardTrialRecorder` 与 `run_experimental_forward_trials` 可按序记录 M1/M2
参数试算，保留完整正演结果、阻塞原因和预料外异常；汇总分别统计原始像素比较与加权似然。
记录器本身只在内存中工作，不返回最优参数，也不宣称科学审批通过。
`write_experimental_forward_trial_artifact` 可把全部试算（含失败和非有限输入）写成不覆盖的
JSON/哈希清单，`experiment validate-forward-trials` 只核对身份、顺序、计数及像素记录完整性。
`ExperimentalWeightedObjectiveAdapter` 补齐了试算到目标值的安全接口：默认即使已有加权
似然也阻止标量访问；只有显式 `software_debug_only=True` 且真实计数方差、经审核的完整标定
协方差都齐备时，才将其作为软件调试用负对数似然返回。每次调用仍写入试算记录；阻塞试算
抛具名错误，不用任意惩罚值代替。当前没有实验科学授权阶段门的通过结论，也没有真实实验
优化或参数估计。

通用 OES 标定采集合同与空白工作簿检查见
[`reports/m12_generic_oes_calibration_acquisition_v0.1.0.inspection.md`](../reports/m12_generic_oes_calibration_acquisition_v0.1.0.inspection.md)。
五类机器数据表直接采用 `EXP-AR-v1.0.0` 的 SI 表头，17 个采集/来源字段保持 `missing`，
7 项人工验收保持 `pending`。工作簿只用于采集与录入；其中没有波长、ILSF、响应、暗场或
探测器掩膜实测值，也没有预设校准通过阈值。

M2/G2 前置条件审计见
[`reports/m9_ar_i_m2_g2_readiness_v0.1.0/INSPECTION.md`](../reports/m9_ar_i_m2_g2_readiness_v0.1.0/INSPECTION.md)。
当前 10 项要求中 1 项满足、9 项阻塞、0 项损坏，科学决策保持 `not_evaluated`。即使未来
全部输入就绪，该命令也只会返回 `ready_for_evaluation`，不会自动宣称 reduced-CR 模型通过
实验验证；趋势指标、阈值、过程消融和失败动作必须先由人工冻结。

M2 物理输入待审包见
[`reports/m9_ar_i_m2_physical_input_review_v0.1.0/INSPECTION.md`](../reports/m9_ar_i_m2_physical_input_review_v0.1.0/INSPECTION.md)。
机器已把精确输入哈希、12 条跃迁、15 个拓扑状态、8 个过程开关和 14 个基态激发映射汇总
到同一不可变产物，但状态仍为 `pending_human_review`。人工结论必须另建文件并绑定包的内容
哈希；当前没有批准文件，也没有把这一步描述为速率、标定或实验验证。

研究与编程路线见
[`ArSpecTwin_Codex编程实施规划.md`](./history/ArSpecTwin_Codex编程实施规划.md)。
完整 CPU 联合扰动现可对照局部雅可比与单参数有限扰动相加的谱形预测，区分局部曲率与参数交互；见
[`中文说明`](./m1/m1_joint_shape_linearity.zh.md) / [`English guide`](./m1/m1_joint_shape_linearity.en.md)。
同一联合场景还可审计反演快速计数后端相对完整 CPU 的数值一致性；见
[`中文说明`](./m1/m1_joint_backend_audit.zh.md) / [`English guide`](./m1/m1_joint_backend_audit.en.md)。
无噪声配对反演进一步量化这种后端差异在三个 M1 参数上的投影；见
[`中文说明`](./m1/m1_joint_recovery_bias.zh.md) / [`English guide`](./m1/m1_joint_recovery_bias.en.md)。
可开关的探测器计数空间平滑背景模板现支持“关闭／建模／忽略”三臂反演消融；见
[`中文说明`](./m1/m1_background_ablation.zh.md) / [`English guide`](./m1/m1_background_ablation.en.md)。
平滑源端谱辐亮度假设现可经过完整光谱仪正演，并与计数空间模板作逐像素对照；见
[`中文说明`](./m1/m1_source_continuum.zh.md) / [`English guide`](./m1/m1_source_continuum.en.md)。
源端背景现在也可进入配对反演，以相同像素、权重和起点比较“建模／忽略”两种拟合路径；见
[`中文说明`](./m1/m1_source_background_recovery.zh.md) / [`English guide`](./m1/m1_source_background_recovery.en.md)。
配对噪声试验现支持无噪声、仅散粒及散粒加读出三档，并逐样本保留触边/失败状态；见
[`中文说明`](./m1/m1_source_background_noise.zh.md) / [`English guide`](./m1/m1_source_background_noise.en.md)。
源端背景含噪反演现可只改变曝光时间并汇总内点、触边与饱和状态；见
[`中文说明`](./m1/m1_source_background_exposure_sweep.zh.md) / [`English guide`](./m1/m1_source_background_exposure_sweep.en.md)。
固定像素网格下的 ILSF 宽度扫描现会重新计算完整 CPU 正演、源端背景与配对噪声反演，并同时筛选内点与线宽准确性；见
[`中文说明`](./m1/m1_resolution_comparison.zh.md) / [`English guide`](./m1/m1_resolution_comparison.en.md)。
M1 模拟现可逐线分解到像素，并标出假设激发温度扰动的像素响应；方法、状态和本机结果见
[`中文说明`](./m1/m1_line_pixel_transfer.zh.md) / [`English guide`](./m1/m1_line_pixel_transfer.en.md)。
同一逐线矩阵还可扫描假设曝光时间，显示单线信噪门槛与峰值饱和的取舍；见
[`中文说明`](./m1/m1_exposure_tradeoff.zh.md) / [`English guide`](./m1/m1_exposure_tradeoff.en.md)。
完整仪器正演现也可模拟并合成多次确定性曝光，保留饱和掩膜和逐像素权重；见
[`中文说明`](./m1/m1_exposure_fusion.zh.md) / [`English guide`](./m1/m1_exposure_fusion.en.md)。
实验前预览的查看、重建命令与后续真实数据接口见
[`docs/pre_experiment_code_ready.md`](./notes/pre_experiment_code_ready.md)。
选线阶段另可运行 `model audit-m1-lines`，量化独立上能级能量杠杆、同上能级分支冗余以及
选定仪器假设下的近邻线间距；它是选线设计检查，不是激发温度精度或实测分辨率结论。
`model screen-m1-lines` 则在版本化假设配置下，把 provisional 线组与保持相同上能级集合
的“名义强且隔离”替代组作 Fisher 对照；命令保留被拒候选与失败状态，不输出实验赢家。
下一步 `model test-m1-line-robustness` 冻结这两套跃迁 ID，使用完整 CPU 前向链路在
零扰动、相对响应 ±10% 和 ILSF FWHM ±20% 的**假设**倾斜下重新计算 Fisher 对照。
可在本地已导入的原子快照上运行：

```powershell
.venv\Scripts\arspec model test-m1-line-robustness configs\identifiability\ar_i_m1_line_set_candidate_screen_v0.1.0.yaml configs\identifiability\ar_i_m1_instrument_robustness_v0.1.0.yaml path\to\atomic_snapshot.yaml configs\models\ar_i_m0_line_selection_v0.1.0.yaml configs\instruments\generic_silicon_oes_v1.yaml
```

这项计算不是标定误差导致的参数偏差研究，更不能作为谱线实验冻结或激发温度精度声明。
若要检查“生成谱图的仪器模型与拟合模型不一致”，可在同一批冻结谱线上运行
`model test-m1-calibration-bias`：扰动后的**模拟**模型产生期望计数，名义模型作加权拟合，
输出参数对数偏差、逐线组加权残差及失败状态。命令仍不接收实测标定，也不批准实验反演：

```powershell
.venv\Scripts\arspec model test-m1-calibration-bias configs\identifiability\ar_i_m1_line_set_candidate_screen_v0.1.0.yaml configs\identifiability\ar_i_m1_instrument_robustness_v0.1.0.yaml configs\identifiability\ar_i_m1_wrong_instrument_bias_v0.1.0.yaml path\to\atomic_snapshot.yaml configs\models\ar_i_m0_line_selection_v0.1.0.yaml configs\instruments\generic_silicon_oes_v1.yaml
```

在决定是否将仪器斜率加入联合反演前，`model audit-m1-instrument-nuisance` 可对两套冻结
谱线作无标定先验的本地 Fisher 检查：在同一像素掩码下分别关闭/打开响应和 ILSF 斜率，
输出数值秩、激发温度不确定度放大倍数和参数相关性。它不执行实验联合拟合：

```powershell
.venv\Scripts\arspec model audit-m1-instrument-nuisance configs\identifiability\ar_i_m1_line_set_candidate_screen_v0.1.0.yaml configs\identifiability\ar_i_m1_instrument_robustness_v0.1.0.yaml configs\identifiability\ar_i_m1_instrument_nuisance_fisher_v0.1.0.yaml path\to\atomic_snapshot.yaml configs\models\ar_i_m0_line_selection_v0.1.0.yaml configs\instruments\generic_silicon_oes_v1.yaml
```

真实标定资料到来时，`experiment inspect-covariance-snapshot` 可只读校验外部**完整**
count² 协方差快照的来源、人工评审、文件哈希、像素轴和正半定性，并接入已有实验似然接口。
它只绑定一组参考预测，不支持任意参数扫描；文件要求见
[`docs/experimental_calibration_covariance_snapshot.md`](./notes/experimental_calibration_covariance_snapshot.md)。

## 数据原则

重建后的 M1 正演—试筛—线宽来源链及中英索引见
[`中文说明`](./m1/m1_pipeline_index.zh.md) / [`English guide`](./m1/m1_pipeline_index.en.md)。
三档假设 ILSF 宽度的逐像素模拟谱形差异见
[`中文说明`](./m1/m1_ilsf_pixel_contrast.zh.md) / [`English guide`](./m1/m1_ilsf_pixel_contrast.en.md)。
相同三档宽度的可重放含噪曝光组与无噪声消融见
[`中文说明`](./m1/m1_ilsf_noisy_ensemble.zh.md) / [`English guide`](./m1/m1_ilsf_noisy_ensemble.en.md)。
使用共同源端背景幅度的 CPU 线宽曝光及代表性拟合见
[`中文说明`](./m1/m1_width_background_exposures.zh.md) / [`English guide`](./m1/m1_width_background_exposures.en.md)。
在同一批曝光上扩展到四个选定重复的线宽拟合状态见
[`中文说明`](./m1/m1_width_background_batch_fit.zh.md) / [`English guide`](./m1/m1_width_background_batch_fit.en.md)。
八次/档拟合的已知模拟真值误差与状态分离报告见
[`中文说明`](./m1/m1_width_batch_diagnostics.zh.md) / [`English guide`](./m1/m1_width_batch_diagnostics.en.md)。
同一批 0.10 nm 含噪曝光上的源背景斜率失配配对消融见
[`中文说明`](./m1/m1_background_shape_mismatch.zh.md) / [`English guide`](./m1/m1_background_shape_mismatch.en.md)。
波长相关仪器响应倾斜的配对消融与 CPU 对照的解析谱线算子见
[`中文说明`](./m1/m1_response_tilt_mismatch.zh.md) / [`English guide`](./m1/m1_response_tilt_mismatch.en.md)。
相同曝光的七档响应倾斜幅度扫描及离散点图见
[`中文说明`](./m1/m1_response_tilt_sweep.zh.md) / [`English guide`](./m1/m1_response_tilt_sweep.en.md)。
响应倾斜与源背景斜率在同一拟合像素上的局部方向及参数补偿比较见
[`中文说明`](./m1/m1_response_background_directions.zh.md) / [`English guide`](./m1/m1_response_background_directions.en.md)。
有限幅度六参数联合拟合、固定形状与无噪声消融见
[`中文说明`](./m1/m1_joint_response_background.zh.md) / [`English guide`](./m1/m1_joint_response_background.en.md)。
同一批谱图增加背景区像素的配对拟合与开关消融见
[`中文说明`](./m1/m1_background_pixels.zh.md) / [`English guide`](./m1/m1_background_pixels.en.md)。
仅约束响应倾斜的模拟高斯先验接口与偏差消融见
[`中文说明`](./m1/m1_response_prior.zh.md) / [`English guide`](./m1/m1_response_prior.en.md)。
可直接打开的中英文离线模拟演示页、三组谱图与完整拟合数据包见
[`中文说明`](./m1/m1_simulation_demo.zh.md) / [`English guide`](./m1/m1_simulation_demo.en.md)。
配置驱动的温度、柱密度、线宽和曝光新工况模拟及噪声/饱和状态输出见
[`中文说明`](./m1/m1_operating_sweep.zh.md) / [`English guide`](./m1/m1_operating_sweep.en.md)。
新工况的六参数批量反演、无先验/弱响应先验配对及饱和像素排除见
[`中文说明`](./m1/m1_operating_recovery.zh.md) / [`English guide`](./m1/m1_operating_recovery.en.md)。
模拟真值标签、有效像素掩码、曝光输入及物理组隔离的学习数据集接口见
[`中文说明`](./m1/m1_learning_dataset.zh.md) / [`English guide`](./m1/m1_learning_dataset.en.md)。

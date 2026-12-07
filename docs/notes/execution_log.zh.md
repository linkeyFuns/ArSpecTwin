## 2026-11-16 假想激发态返回

5%假想亚稳态返回对照：两政策各一次布居/光谱，像素期望相对L2差4.18%/3.35%；9测试及静态检查、532来源/4输出核验通过。分支未经物理验证。[说明](../m2/m2_excited_return_20261116.zh.md)。

## 2026-11-16 多表面16态光谱

两政策各1次16态求解和光谱正演，合成多表面5500对旧基准6000 s⁻¹；像素期望相对L2约1.60×10⁻⁵。17测试、静态检查、525来源/4输出核验通过；无实验或自洽电荷验证。[说明](../m2/m2_multipatch_20261116.zh.md)。

## 2026-11-16 多表面边缘参数

新增统一参考密度的多patch壁面过程，合成圆柱面积加权频率4500 s⁻¹；23测试及静态检查通过，尚未接入16态正式工作流。[说明](../m2/m2_wall_edge_patches_20261116.zh.md)。

## 2026-11-16 Bohm条件参考

新增显式Te/质量的冷离子参考速度；旧合成工况反推边缘/体平均比，未作为实测参数。28项测试与静态检查通过，0新CR/光谱。[说明](../m2/m2_bohm_reference_20261116.zh.md)。

## 2026-11-16 十六态边缘参数对照

显式边缘参数经原输入校验接入旧16态求解器；6组合成工况矩阵/布居与旧结果逐元素一致，37测试及静态检查通过。四版本共24次求解，0平均/光谱；开发问题及旧产物保留。[说明](../m2/m2_edge_boundary_comparison_20261116.zh.md)。

## 2026-11-16 边缘通量与冻结过程

组合接口统一两次使用的参考密度；47相关测试及Ruff/格式/mypy通过。合成解析验证，未接入正式16态工作流或新正演。[说明](../m2/m2_wall_edge_processes_20261116.zh.md)。

## 2026-11-16 壁面边缘通量

显式输入体平均离子密度、边缘/体平均比与法向速度，转换为已有壁面通量；30项相关测试、Ruff和模块mypy通过。未运行科学正演或实验；后续核查具体放电的速度和密度比来源。[说明](../m2/m2_wall_edge_flux_20261116.zh.md)。

## 2026-10-30 图稿规范v2与重绘

按用户反馈检索并阅读IOP、Nature官方图稿指南及NIST符号排印规则，明确期刊差异；先固定项目本地profile，再重绘双语8图。标签9pt、公式10pt、脚本7pt；量斜体、单位/数值/描述性下标正体、运行索引斜体。Arial/微软雅黑标签、Times数学字体均实测嵌入PDF。删除大蓝标题与统一长竖框，按过程/能级/两态平衡/响应几何分别排版。48成品与新版双语图版说明书交付；183旧文件不变，37组正文公式未改。16图的SVG角色、PDF字号/嵌入及文字检查通过；既有碰撞工具仍对7幅横排图报告联合包围框误报，原报告保留，人工核对，不声称自动检查全过。无科研重算、业务模块修改或全局工作站修改，无commit/push。规范和后续入口见[图稿规范](../scientific_figure_style_20261030.zh.md)、[新版说明书](scientific_principles_revised_figures_20261030.zh.md)。

---

# 2026-10-30 本轮增补

2026-10-30：D1–D3说明书扩充与JCP1–JCP3同坐标政策对照完成。新增双语科学学习版，各16章/37组公式/8图，16幅图交付SVG/PDF/300dpi PNG；112个原链接检查通过，后补同日科研报告交叉链接。首次真实图稿碰撞已修正，原始检测和负对照保留。新clipped_table联合坐标Te2.5/ne2e16/beta(.02,.2)完成1CR/1正演/0平均；相对各自基线，zero/clipped信号比1.999587693/1.999522014、形状差0.00687450%/0.00982989%。同联合坐标跨政策信号比0.921364657、形状差7.478009%。乘法参考偏差0.764229%/0.959926%；仅有限对照，不作物理误差界。24测试17.77秒，两个分析/核验脚本Ruff最终通过；各139过程精确矩阵、各29谱线标量公式、449来源/15输出核验通过。无业务模块改动、新门槛或commit/push；全库/CI/平台/安装态未运行。下一建议复用已存布居/通量作机制归因，Sol高推理；未自动扩张任务。

[科学说明](scientific_principles_expanded_20261030.zh.md) · [科研结果](joint_policy_comparison_20261030.zh.md)

以下历史原文完整保留。

---

# 项目简明执行日志

整理依据：progress.md 的历史记录及现存执行说明；不删除、不搬动原文件。

顺序按历史进度记录反向排列，不使用文件修改时间推断日期。旧项只转述已有记录，本次没有逐项重跑；缺少日期的不补日期。补充索引只表示存在说明文件，不等于执行完成。

[详细历史进度](../progress.md)

## 逐步记录

| 序号 | 步骤 | 简记 | 原说明 |
|---:|---|---|---|
| JC1–JC3 | JC1–JC3：联合工况与线强非乘法性 | 1个联合工况，1CR/1正演；总信号近2倍但谱形差0.00687%，线强乘积相对L2差0.764%。24测试及矩阵/15布居/29线核验通过。首版外层来源失效保留，v0.1.1复用子计算未重算；69历史记录不变。 | [Guide](joint_condition.zh.md) |
| EX1–EX3 | EX1–EX3：保存典型案例与交互对照 | 12例与完整像素交互页；28测试、98,304像素/348线、6旧指标及浏览器选择/两项下载通过。402来源/5输出；64历史文件不变，0物理计算。file://直开未验收；预览已关闭。 | [Guide](example_gallery.zh.md) |
| W4 | W4：完整平台接入与启动收尾 | 三服务263秒启动；组合令牌/响应修复，45测试、13页面、9拒绝、11下载通过，1实际正演；HTTP正常关闭。浏览器结果展示部分验证；57历史文件不变。 | [Guide](configured_startup.zh.md) |
| W4-check | W4续接检查 | 额度查询接口不可用，未确认可用额度，也未确认额度耗尽；遵循既定规则未重试。已核对W1–W3完成、W4待办及8770–8772无监听。本轮无代码修改、无测试、无服务启动；预计刷新时间未知。未创建自动化。 | [Checkpoint](../../reports/m2_configured_startup_resume_20261028T120702Z.json) |
| W1–W3 | W1–W3：非整数温度网页计算 | W1–W3核心链路完成：非整数温度网页可显式提交Te/ne/两β/阈值政策，显示状态、光谱、诊断与11项下载；复用既有队列生命周期、局部访问保护和单条件正演，旧接口/冻结源码不改。29测试25.29秒、五文件Ruff/format、四实现mypy通过。真实HTTP Te2.5/zero_onset的9数组与旧同条件逐元素一致、11下载逐字节一致；英文表单另提交Te2.25/clipped_table成功，峰值656.594976。合计2CR/2正演/0新平均；45旧输入/源码不变。中文结果/英文切换及表单完成已在浏览器确认。完整新运行时三服务启动、全库/CI/安装态未验证，原启动脚本未改。下一只补完整集成启动与新入口启动方式，不新增平台层或研究扫描；Sol高推理。 | [Guide](configured_web.zh.md) |
| PC1–PC3 | Onset-policy controls | PC1–PC3完成：复用zero_onset三案例，新增clipped_table相同三个单因素条件，3CR/3正演/0新平均。两政策总信号变化方向与谱形响应顺序保持；clipped谱形差1.187541%/0.613233%/0.0340626%，zero为0.926962%/0.474510%/0.0271483%。β1s2的811/750微小线比响应由−0.00147892%变为+0.00394882%，不宣称所有线比稳健。19测试6.37秒、两文件Ruff/format、一实现mypy通过；417过程率/三矩阵/旧三行复用/361来源44输出核验通过，PNG已查，45旧源码/输入不变。仅Te2.5有限对照；未运行网页/全库/CI/安装态，无新门槛或commit/push。下一将已有非整数配置接入网页提交/结果查看，复用计算与产物合同；Sol高推理。 | [Guide](onset_policy_controls.zh.md) |
| OF1–OF3 | One-factor controls | OF1–OF3完成：固定Te2.5/zero_onset，复用基线，对ne、β1s4、β1s2分别翻倍，完成3CR/3正演/0新平均。总信号比分别2.031510/0.992259/0.999667，归一化谱形L2差0.926962%/0.474510%/0.0271483%；87线/45布居/6线比及PNG/SVG保存。22测试8.30秒、三文件Ruff/format、两实现mypy通过；独立确认唯一坐标变化、417条过程率与3矩阵，变化过程数108/1/1；314来源45输出核验通过，PNG已查，42旧输入/源码身份不变。仅单温度单政策条件对照，未运行其他政策/温度、网页/全库/CI/安装态，无新门槛或commit/push。下一用clipped_table核对相同三对照的方向与量级，不扩大扫描；Sol高推理。 | [Guide](one_factor_controls.zh.md) |
| PN1–PN3 | Configured noninteger forward | PN1–PN3完成：补齐保存非整数温度速率的可配置ne/β单条件CLI，沿用原参数域与139过程/CR/仪器。Te2.5、ne2e16、β(0.02,0.1)、zero_onset实际1CR/1正演、0新平均，峰值1588.7739（保存基线794.2873）。独立核对108电子率×2、两共振率×2/1、29辐射率不变，139过程重建矩阵完全一致；307来源/10输出通过，PNG已查。21测试4.51秒、三文件Ruff/format、两实现mypy通过；38旧源码/输入身份不变。实际完整运行仅覆盖2.5/zero_onset，其他温度/政策新运行、网页接入、全库/CI/安装态未运行，无新门槛或commit/push。下一按同一入口做ne与两β的少量单因素对照；Sol高推理。 | [Guide](noninteger_node.zh.md) |
| DM1–DM3 | Research demonstration | DM1–DM3完成：新增薄启动脚本Start-ArSpecTwin-Research-Demo.ps1，调用既有最新运行时；支持不启动服务的CheckOnly、独立新会话及失败保留，旧绑定脚本不改。3项实际PowerShell测试8.87秒通过，语法检查与新测试Ruff/format通过。完整Python运行时181.19秒就绪，9个演示页面通过并正常关闭，无科学任务提交。浏览器中文页与政策切换已确认；英语点击遇验收会话限时关闭，浏览器链路仅部分验证，英语HTTP通过。双语步骤/故障/离线图文已齐备；未验证交互Ctrl+C/移动/全库/CI/安装态，无新平台层/物理计算/质量门槛/commit/push。下一回到已有参数化正演入口，核对并贯通ne/β使用方式，优先补实际缺口；Sol高推理。 | [Guide](research_demo.zh.md) |
| FW1–FW3 | Feature-window SSE | FW1–FW3完成：复用RP八条保存残差，按750/751/811中心±0.4nm窗口与全部余项分解固定/自由亮度SSE。32分区/16排序贡献/8闭合记录、两张PNG及SVG完成；D阶段四个自由亮度像素案例及12条积分线贡献直接复用。自由亮度811窗口偏好2.75，750窗口反向偏好2.25，净差分别+246.092/+177.114 counts²。35测试6.08秒、三文件Ruff/format、两实现mypy通过；独立32分区/16差额/八组覆盖/335来源11输出核验通过，最大浮点闭合差2.3283e-10 counts²保留，无新容差。32旧源码/输入身份不变；未新增平台层或重跑HTTP/浏览器/全库/CI/安装态，无新正演/拟合/门槛/commit/push。收束残差支线，下一复用现有启动脚本整理统一可复现演示；Sol高推理。 | [Guide](../m2/m2_feature_windows.zh.md) |
| RP1–RP3 | Signed pixel residuals | RP1–RP3完成：现有节点/比较页追加八条有符号像素残差，含650–1100nm全图、745–825nm局部图和SSE核对表；固定/自由亮度使用保存a，不重新拟合。八条重建SSE与原值完全相等，独立逐元素65536值一致，fsum最大相对求和差2.0061e-16（观测量，非门槛）。38测试13.99秒、六文件Ruff/format、五实现mypy通过；原数据HTTP12页/14下载/10拒绝通过并关闭。科研导出8输出/308来源通过核验，两PNG已视觉检查；N/NC十份源码测试与16旧输入不变。完整多服务启动/浏览器视觉/全库/CI/安装态未运行，无新物理/拟合/门槛/commit/push。下一按750/751/811局部特征分解保存SSE贡献并连接机制说明；Sol高推理。 | [Guide](../m2/m2_pixel_residuals.zh.md) |
| NC1–NC3 | Saved holdout comparison | NC1–NC3完成：非整数温度页新增2.5 eV固定/自由亮度留出比较，读取原56分数，显示八组七候选排序、a、原始SSE、线性ΔSSE和相对L2；两个观测域分别比较。36项定向测试25.03秒、五文件Ruff/format及四实现mypy通过；原数据真实处理器链12页面/14逐字节下载/10拒绝通过，测试服务关闭，源码前后身份一致。上一轮五份源码/测试及16旧输入不变。完整多服务启动、浏览器视觉/全库/CI/安装态未运行，无新物理计算/拟合/门槛/commit/push。下一复用保存数组显示补偿前后逐像素有符号残差；Sol高推理。 | [Guide](../m2/m2_node_comparison.zh.md) |
| N1–N3 | Saved direct-node platform | N1–N3完成：现有平台接入Te2.25/2.5/2.75 eV、两政策六组保存正演，含双语切换、参数、8192像素谱、29线与10注册下载。304来源/40父输出读取通过；新增19项最终测试通过，既有混合11项本轮前序通过。Ruff/format、四实现mypy通过；完整服务16页面/10下载/4拒绝通过并关闭验收会话，16旧输入身份不变。未做浏览器视觉/全库/CI/安装态验证，无新物理计算/门槛/commit/push。下一接入已保存留出SSE/亮度补偿比较；Sol高推理。 | [Guide](../m2/m2_node_platform.zh.md) |
| C7511–3 complete | Compatibility check closed | C7511–3完成：限定提供方综述/原刊方法/INPTDAT路线后，仍未取得兼容近阈值原表或转换规则；来源核查本轮收口，不阻塞现有34通道平台开发。新取得17页LXCat综述，定位BSR/NGFSRDW说明；INPTDAT实际访问失败，完整资源清单未核实，不作无截面结论。两候选接入记录、六精确差值/16来源哈希独立核验、脚本Ruff/format通过；问题清单未发送。无新物理/产品行为/门槛/pytest/mypy/全库/CI/commit/push。下一检查现有模拟合同并接入已保存2.25/2.5/2.75eV正演结果入口，复用数据不重算；Sol高推理。 | [Guide](../m2/m2_751_compatibility.zh.md) |
| EBSR1–3 complete | BSR energy provenance / project notes | EBSR1–3完成：官方2016组地态62274/62282的11.624/13.396eV之差精确复现62339的1.772eV，12可比激发均在显示精度下闭合。与本地差0.12255462eV仍在；论文表I理论差1.532eV亦非导出差，处理历史/转换规则未知。新12行比较/14来源绑定、独立HTMLParser+Fraction核验及两脚本最终Ruff/format通过，PNG已查。直接论文全文401，表值来自出版方索引，未视觉核验PDF。更新双语当前项目说明与README；无新产品行为/物理计算/门槛/pytest/mypy/全库/CI/commit/push。 | [Guide](../m2/m2_bsr_energy_alignment.zh.md) · [Project](../project_status.zh.md) |
| BSR2–3 complete | Raw acquisition / isolated audit | 已按科研用途授权接受条款，实际下载62339原始TXT：11783字节/211点，1.771330–288.377eV，eV/m²。原文件标称损失1.772eV，与本地差0.12255462eV；首点高于本地阈值0.12188462eV，能量对应原因未知，保留隔离候选。211行独立解析、两拒绝场景和三原输入哈希核对通过；3测试1.87秒、Ruff/format通过。零新平均/CR/正演/生产晋级/门槛/commit/push。下一对照BSR原论文及元数据解释能量定义，Sol高推理。 | [Guide](../m2/m2_bsr_acquisition.zh.md) · [Audit](../../reports/m2_bsr_acquisition_20261027_v0.1.0/acquisition-audit.json) |
| BSR1检查点 | 实际目标定位，等条款决定 | 默认TLS的PowerShell HTTP200恢复，定位62339/阈值1.772eV，POST后遇强制条款；未接受/未下载，三原输入与元数据核对通过。BSR2/3未完成；下一用户同意后导出隔离，Sol高推理 | [双语记录](../m2/m2_bsr_acquisition.zh.md) · [待决定](../../reports/m2_bsr_acquisition_20261027_v0.1.0/pending-terms.json) |
| S751-1–3完成 | 阈值表示与替代来源 | 0.001eV精确缺口非浮点误差，舍入未证实；六来源/13绑定/三差值与三舍入区间核验、脚本静态及两表页检查通过。找到BSR替代出处，未取得新样本；INPTDAT平均能量率表不直接接入Maxwell。0新物理/生产变更，下一BSR原表隔离获取，Sol高推理 | [双语报告](../m2/m2_751_threshold_sources.zh.md) · [核验](../../reports/m2_751_threshold_sources_20261027_v0.1.0/verification.json) |
| R751-1–3完成 | 缺项覆盖区间速率贡献 | 三部分积分/六比较2.48秒，1.310–1.428e-13m³/s，固定布居占全部模型供给1.09%–1.19%。17测试4.89秒/静态/mypy、354来源8输出与独立解析积分通过。原总平均六拒绝，缺口/尾部/总率null，无补零/新CR/正演/门槛。下一核实近阈值源资料，Sol高推理 | [双语报告](../m2/m2_751_covered_rate.zh.md) · [核验](../../reports/m2_751_covered_verification_20261027_v0.1.0/verification.json) |
| D751-1–3完成 | 751供体与缺项参考尺度 | 保存后处理2.69秒，24供体/12条件比较量/六811复用；当前地态98.63%–99.14%，逐级0.86%–1.37%，1s5占逐级91.01%–92.44%。缺项物理值仍null；20测试5.20秒/静态/mypy、342来源8输出独立核验通过。0新CR/光谱；下一隔离评估缺项表速率量级，尚未实施，Sol高推理 | [双语报告](../m2/m2_751_donor_budget.zh.md) · [核验](../../reports/m2_751_donor_verification_20261027_v0.1.0/verification.json) |
| W1–W3完成 | 751弱辐射支路条件对照 | 六CR/六正演20.37秒，751约−0.00250%；15测试6.54秒/静态/mypy、374来源19输出/174逐线840流量独立核验通过。研究140过程，生产原样，候选弱线未合成。初始临时目录/JSON数组/类型问题已修；下一751供体账本，仅后处理，Sol高推理 | [双语报告](../m2/m2_weak_radiative_branch.zh.md) · [核验](../../reports/m2_weak_branch_verification_20261027_v0.1.0/verification.json) |
| SRC1–SRC3完成 | 七项缺口来源核实包 | 七候选/八来源/16绑定，39标签/七物理来源独立核验与两脚本Ruff/format通过。2p5→1s2二次表A候选1000 s⁻¹，原表数值/误差未核实；模型不变。三高能拟合不能补阈值，弱通道不填零。0新物理/生产/全库测试/输入晋级；下一751弱支路条件敏感性建议，未实施，Sol高推理 | [双语报告](../m2/m2_source_candidates_20261027.zh.md) · [核验](../../reports/m2_source_candidates_20261027_v0.1.0/verification.json) |
| J1–J3完成 | 物理覆盖与补数顺序 | 458来源/9输出/40逐级与40辐射组合独立核验；六逐级缺项、一个仅J兼容候选A未知，两图已查。报告脚本静态通过；NIST解析失败保留修复，34非目标注记行交叉检查。0新物理/生产变更/全库测试。下一来源候选包，不晋级；Sol高推理 | [双语报告](../m2/m2_physical_scope_20261027.zh.md) · [核验](../../reports/m2_physical_scope_verification_20261027_v0.1.0/verification.json) |
| I1–I3完成 | H2/H3保存结果只读页面 | 双语两政策/响应/排序/三图/20登记下载；460来源、11测试11.87秒/静态通过，真实13页20下载10拒绝与浏览器通过，0科学任务。本机8770保留，启动约138秒，隐藏附着已恢复；下一科研覆盖/适用范围整理建议，Sol高推理 | [交付](../m2/m2_mixing_platform.zh.md) · [HTTP](../../reports/m2_mixing_platform_evidence_20261027_v0.1.0/http.json) · [浏览器](../../reports/m2_mixing_platform_evidence_20261027_v0.1.0/browser.json) |
| H2/H3完成 | 24组受控正演与同模型温度排序 | 24CR+24正演67.62秒/六基线复用/0平均；后处理1080响应540斜率80评分40排序，11+23测试/静态及独立数值通过。Te2.5的811约+10%–12%/−9%–10%，750/751≤0.277%，32扰动排序无翻转。JSON数组核验误读修复保留原错，图已检查；下一只读页面接入建议，Sol高推理 | [报告](../m2/m2_mixing_perturbation_results.zh.md) · [H2核验](../../reports/m2_mixing_perturbation_verification_20261027_v0.1.0/verification.json) · [H3核验](../../reports/m2_mixing_analysis_verification_20261027_v0.1.0/verification.json) |
| H1完成 | 4s混合成对缩放/受控试验准入 | 避开旧Te1/3/5移除，新增全六对/供体三对0.8/1.25正反同步接口；35测试3.36秒/静态通过，355来源/六保存矩阵/24扰动装配核验通过，0新CR/正演/平均。H2的24CR+24正演未运行，下一实现并计算，Sol高推理 | [双语方案](../m2/m2_mixing_perturbation.zh.md) · [核验](../../reports/m2_mixing_perturbation_preparation_20261026_v0.1.0/preparation.json) |
| G2/G3完成 | 双语机制页面与真实验收 | 三线表格/39下载，供体仅811。16测试19.57秒/静态通过；13页面39逐字节下载10拒绝后元数据解析失败，保留错误并补验，不重放；浏览器通过，0科学任务，352保护来源+3源码不变。本机8770保留，启动约251秒。下一4s混合扰动范围建议，Sol高推理 | [交付](../m2/m2_mechanism_platform.zh.md) · [HTTP](../../reports/m2_mechanism_platform_evidence_20261026_v0.1.0/http.json) · [浏览器](../../reports/m2_mechanism_platform_evidence_20261026_v0.1.0/browser.json) |
| G1数据层 | D/E/F只读准入与三线关联 | 352来源/39文件实际读取，8测试8.51秒/静态通过；三线各4残差6上能级，供体仅811。0科学任务/服务切换；G2页面与G3HTTP/浏览器未实施，下一接入与验收，Sol高推理 | [双语说明](../m2/m2_saved_mechanisms.zh.md) · [准入](../../reports/m2_saved_mechanisms_admission_20261026_v0.1.0/admission.json) |
| F1–F3完成 | 主4s供体及流量变化分解 | 哈希承接24测试/静态；实际3.703秒，216过程/42组/6预算/7分解，0新积分/求解/拟合；338来源12输出独立核验与两PNG检查通过。2.5eV政策对照率+0.244%/供体−28.282%/流量−28.108%，非因果。下一建议D/E/F只读页，Sol中高推理 | [双语说明](../m2/m2_donor_budget.zh.md) · [核验](../../reports/m2_donor_budget_verification_20261026_v0.1.0/verification.json) |
| F1检查点 | 供体代码完成，实际账本待运行 | 24测试3.25秒/静态通过；运行前额度接口无法读取，按规则保存停止不重试。F2/F3无实际账本或图，0新积分/CR/传播/拟合；旧E保持。恢复查额度后运行新入口/独立核验，Sol高推理 | [检查点](../../reports/m2_donor_budget_checkpoint_20261026_v0.1.0/checkpoint.json) |
| E1–E3 | 三主导4p上能级通量账本 | 4.082秒，18预算/180过程/90组，0新求解或拟合。811逐级约46%–56%，两750线约99%基态供给；分开物理流量与亮度。22测试/静态/322来源12输出及独立数值通过；另存轴标签修正版。下一建议主要4s供体账本，Sol高推理 | [双语说明](../m2/m2_upper_state_budgets.zh.md) · [核验](../../reports/m2_upper_state_budgets_verification_20261026_v0.1.0/verification.json) |
| D1–D3 | 谱线/波段残差分解 | 6.909秒，116线/32768像素/72波段/94对照，0新物理或亮度拟合；三线占81%–84%、两波段占91%–92%，区域偏好相反。38测试/静态、12输出306来源与独立加和/覆盖通过，图已查。下一建议三主导上能级通量账本，Sol高推理 | [双语说明](../m2/m2_residual_attribution.zh.md) · [核验](../../reports/m2_residual_attribution_verification_20261026_v0.1.0/verification.json) |
| C1–C3恢复完成 | 2.25/2.75直接正演及2.5留出 | 修复双节点CSV；80平均复用80条/4CR4传播，37.287秒，188系数160诊断56分数。42测试/静态及25输出277来源与方程独立核验通过，PNG检查。固定首位2.25/补偿2.75，残差4.1%–4.5%，邻节点仍近。原失败保留，累计240积分/6CR6传播；下一建议保存谱残差归因，Sol高推理 | [双语说明](../m2/m2_local_temperature_nodes.zh.md) · [核验](../../reports/m2_local_nodes_verification_20261026_v0.1.0/verification.json) |
| C续接暂停 2026-10-26 15:52 | 无法确认当前额度 | 本轮额度接口返回无法读取；按既有规则不重试、不启动开发或计算。已读取失败检查点；C2写入故障尚未修复，C3未运行。本轮无代码改动、无测试、无新科学计算；旧刷新时间已过，当前余额及下一刷新未知。恢复后先查额度，再修复两节点写出、补回归并评估复用。推荐Sol高推理 | [原检查点](../../reports/m2_local_nodes_failure_20261026_v0.1.0/checkpoint.json) |
| C1/C2失败检查点 | 两节点正式计算中断并保存 | 34测试/静态通过；第二温度重复新建诊断CSV失败。实际160平均/2CR/2正演，188系数/80诊断保存，最终数组/C3缺失。93%额度停止，保留源码/指纹，下一步修写入并评估复用，Sol高推理 | [检查点](../../reports/m2_local_nodes_failure_20261026_v0.1.0/checkpoint.json) |
| 局部节点就绪核对 | 2.25/2.75方案与总体进度 | 28精确基态复用、34/6源对、267来源通过；默认入口拒绝新节点。下一C计划160平均/4CR/4完整正演，尚未执行。本轮只读审计/双语总体报告，0科学/pytest/生产改动；初次导入路径失败保留并修正环境。下一步C薄工作流/正式计算，Sol高推理 | [中英报告](../m2/m2_local_nodes_plan_20261026.zh.md) · [审计](../../reports/m2_local_nodes_readiness_20261026_v0.1.0/audit.json) |
| B1–B3 | Te2.5确定性留出比较 | 40分数/8排名/20解析投影，4.057s，0新物理计算。固定亮度首位2eV、补偿后3eV；像素相对残差约77%→8.0%/8.8%，2eV补偿后仍接近，不写成温度恢复。17测试/静态、40分数及255来源9输出核验通过，双语图文完成。下步建议2–3eV局部直接节点草案；Sol高推理 | [说明](../m2/m2_te2p5_holdout.zh.md) · [核验](../../reports/m2_te2p5_holdout_check_20261026_v0.1.0/verification.json) |
| B检查点 | Te2.5留出比较已授权，未实施 | 已保存B1来源/条件核对、B2距离与亮度投影、B3图文及验证计划；额度查询无法读取，按规则停止，不重试。无代码/测试/新计算，A不变，刷新时间未知；恢复先查额度，Sol高推理 | [计划](../../tasks/engineering_audit_20261023.md) |
| A1–A3 | Te2.5 eV直接正演 | 14基态精确复用/80新平均/2CR/2完整正演/0噪声拟合，成功35.934s；9测试、静态及15输出/169来源与代数核验通过。失败首版保留，合计81平均；既有物理边界保留。下一建议五节点留出比较，未启动，Sol高推理 | [说明](../m2/m2_te2p5_forward.zh.md) · [核验](../../reports/m2_te2p5_verification_20261025_v0.1.0/verification.json) |
| U1–U3 | 物理覆盖与科学扩展草案 | 7报告/298来源、28链接核验，22实现指纹记录；厘清已接入139过程与34/40数据/β/闭合边界。原T4/T5不重算，31/40贴边确认。推荐2.5eV直接正演草案，备选数据/闭合，待科学优先项选择；0新计算/pytest，推荐Sol高推理 | [中英报告](../m2/m2_physics_coverage_20261025.zh.md) · [证据](../../reports/m2_physics_coverage_20261025_v0.1.0/audit.json) |
| T1–T3 | 生成新历史配置 | 10测试/静态及真实2行生成/原消费者读回通过，313旧记录/live配置不变，0计算/重启；新JSON不覆盖旧文件。S额度阻断文档已补齐。下一只读物理覆盖/缺口核对，不重跑已完成T4/T5；推荐Sol高推理 | [说明](../m2/m2_history_registration.zh.md) · [证据](../../reports/m2_history_registration_evidence_20261025_v0.1.0/verification.json) |
| S1–S3 | 保存检索只读历史 | 2旧结果新进程打开，20下载/313记录不变，0新任务/拟合；10测试/静态/双语浏览器通过，原增量快照误记字段已完整补证。history服务保留，启动193秒/延迟仍存在。额度审批阻止的文档本轮补齐。下步T生成登记配置，推荐Sol中等推理 | [说明](../m2/m2_retrieval_history.zh.md) · [证据](../../reports/m2_history_platform_evidence_20261025_v0.1.0/http.json) |
| R3交付 | 页面闭环真实验收与标签修正 | 双语页面/两帧图/10下载、403/405/409、299记录核验通过；两行JS修正自动完成标签，13回归通过，首源码/结果保留。两版本各1检索，共2160拟合，0新正演/CR/噪声。v0.1.1保留运行，旧H/首R正常停止。下步S只读历史浏览，推荐Sol高推理 | [说明](../m2/m2_retrieval_platform.zh.md) · [证据](../../reports/m2_retrieval_platform_evidence_20261025_v0.1.0/http.corrected.json) |
| R1/R2，R3待验 | 模拟任务页面检索代码 | 45测试/73.03秒、mypy4模块/Ruff7文件通过并格式化；队列/页面/权限/下载夹具完成。额度查询无法读取后保存停止，无重试/新计算/服务切换，H保留。下一步额度确认后真实页面验收R3，推荐Sol高推理 | [说明](../m2/m2_retrieval_platform.zh.md) |
| Q1–Q3 | 保存模拟多曝光检索闭环 | 1080候选/6.231秒、366测量，Te3eV首位；ne/第二β不恢复真值，保留补偿解释。18测试/静态/1080分数与279来源9输出独立核验通过；首次测试异常类型不符已纠正。零新物理/噪声，旧服务不改。下步R页面异步检索/残差，推荐Sol高推理 | [双语说明](../m2/m2_demo_retrieval.zh.md) · [证据](../../reports/m2_demo_retrieval_evidence_20261025_v0.1.0/verification.json) |
| H1–H3 | 保存M2排序与参数诊断接入 | 7图/39下载中英页，298来源与8案例身份核验，26测试/静态/真实HTTP和浏览器通过；6下载字节一致、405/409/403、零新计算。旧会话正常切换、新页保留。下步Q：模拟任务观测接多曝光检索，推荐Sol高推理 | [说明](../m2/m2_saved_inversion.zh.md) · [证据](../../reports/m2_inversion_platform_evidence_20261025_v0.1.0/http.json) |
| G1–G3 / 夜间修正 | 五温度保存光谱接入 | 两图/五行数值/11下载、中英页完成；20测试/静态/实际HTTP与浏览器通过，拒绝405/409/403、原文件不变，零新计算。保留服务可看。原自动化去掉片段级等待并保存H排序/辨识性展示队列，日程不变，未来触发未验证。下步按主线连续推进，推荐Sol高推理 | [展示](../m2/m2_saved_comparison.zh.md) · [自动化排查](night_automation_20261025.zh.md) |
| PERF1–PERF3 | 有界并行原来源核验 | 函数5.83→2.11秒；HTTP状态/归档/下载改善，M2目录13.73→14.67秒未改善。23测试/静态及真实启动/拒绝/下载/停止通过，无新科学任务。旧产物保留，未缓存或减少核验。下步建议五温度保存结果页面对比；推荐Sol中高推理 | [说明](../m2/m2_parallel_source_checks.zh.md) · [HTTP](../../reports/m2_parallel_platform_evidence_20261024_v0.1.0/http.json) |
| F2b交付 | 新统一兼容入口完成 | 23测试/静态通过，三端口真实启动，中英首页/M2就绪及诊断下载；975绑定核验，非法请求403/409，无新计算。正常停止/退出0/端口释放。保留首验证脚本字段错误及接续证据；10/14归档条目登记通过，4项仍blocked；6–18秒响应待改善。下步建议减少重复核验开销，推荐Sol高推理 | [说明](../m2/m2_archive_compatibility.zh.md) · [HTTP](../../reports/m2_unified_platform_evidence_20261024_v0.1.0/http.json) · [停止](../../reports/m2_unified_platform_evidence_20261024_v0.1.0/shutdown.json) |
| F2b来源证据 | 找到逐字节历史CLI并保留快照 | 核验1307来源记录/33输出，唯一CLI漂移；Ruff/独立核验/原入口拒绝/重复运行不覆盖均符合预期。未改运行代码、门槛或重算；F2b-G1准入草案待确认，下一步限定兼容清单及测试。推荐Sol高推理 | [中英草案](../m2/m2_archive_compatibility_draft.zh.md) · [证据](../../reports/m2_archive_provenance_audit_20261024_v0.1.0/verification.json) |
| F2b续接检查点 | 只读核对后按额度规则停止 | 5小时95%已用；PlatformRegistry来源检查与context identity的not_proven关系已核对，未实施迁移、改代码或新测试。预计17:16:01刷新，自动仍限23:00–08:00。下步核对旧CLI快照和全部漂移项；推荐Sol高推理 | [检查点](../../tasks/engineering_audit_20261023.md) |
| F1/F2a/F3，F2b受阻 | M2参数页面与异步模拟 | 8780页面真实提交一次，9.264秒完成1CR/完整传播/2噪声帧；状态、图及11下载可见。27测试/静态/282来源11下载核验通过。原统一入口被历史CLI来源绑定阻断，未放宽校验；下步限定迁移该绑定以完成F2b，推荐Sol高推理 | [中文说明](../m2/m2_platform.zh.md) · [截图](../../reports/m2_platform_ui_evidence_20261024_v0.1.0/results.zh.png) · [证据](../../tasks/engineering_audit_20261023.md) |
| E1–E3 | 五温度固定条件光谱演示 | 48.652秒、4新CR/完整正演/噪声帧，3 eV复用；归一化源谱和去暗像素谱、29线占比图。41测试/静态/279来源56输出独立核验通过。原log轴范围问题以独立展示版修正，未重算正演。下一步平台M2配置/状态/预览接入；推荐Sol中高推理 | [中文图文](../m2/m2_temperature_demo_comparison.zh.md) · [证据](../../tasks/engineering_audit_20261023.md) |
| D1–D3 | JSON驱动的完整模拟演示 | 新配置/CR接口、独立命令、图文及数组输出。3 eV工况9.472秒：15态/29线、1次CR/完整传播、3噪声帧；23测试、Ruff/格式、mypy323源及266来源/10输出独立核验通过，未再算完整正演。下一步固定ne/β比较Te1–5谱形；推荐Sol中高推理 | [中文说明](../m2/m2_simulation_demo.zh.md) · [图与结果](../../reports/m2_simulation_demo_20261024_v0.1.0/results.zh.md) · [证据](../../tasks/engineering_audit_20261023.md) |
| L1–L3 | 低Te曝光设计，补齐延迟交付记录 | 12设计/18均值/456评分，7.356秒；弱谱峰值名义SNR0.319→8.927，亮谱短帧补回4/29/49像素。修复策略间密度锚点身份混用，v0.1.1复现152基线。22测试/静态/独立hash通过；上轮日志写入遇额度审批失败，本轮补齐，不重算。下一步JSON模拟演示；推荐Sol中高推理 | [中文](../../reports/m2_density_exposure_design_20261024_v0.1.1/results.zh.md) · [证据](../../tasks/engineering_audit_20261023.md) |
| K1–K3 | β已知/自由的密度条件对照 | 304CR/计数评分、152节点、8.800秒，无新优化/噪声。含噪双heldout-18密度SSE跨度0.394→9573，heldout-10仅0.000212→0.0310，已知β并非普遍解决密度弱约束。25测试、Ruff/格式、mypy322源及独立数值/284来源/13输出hash通过。下一步低Te曝光/饱和权衡；推荐Sol高推理 | [中文结果](../../reports/m2_fixed_beta_control_20261024_v0.1.0/results.zh.md) · [证据](../../tasks/engineering_audit_20261023.md) |
| P1–P3 | ne/β局部剖面与补偿诊断 | 8组、456节点/1,824尝试/41,186CR，48.873秒；heldout-10含噪双曝光密度两数量级仅ΔSSE0.00021235，弱约束不等于严格结构不可辨识。20测试、Ruff/格式、mypy322源及全部分数/264来源/17输出hash通过，4图保存。下一步β固定/自由对照与线性ΔSSE图；推荐Sol高推理 | [中文图文](../../reports/m2_parameter_profiles_20261024_v0.1.0/results.zh.md) · [数值与证据](../../tasks/engineering_audit_20261023.md) |
| C1–C3 | 固定Te连续ne/β精修 | 80组十线、800尝试、25,835CR，26.588秒。期望双/单19→20/20，含噪双19→20/20、单17→19/20；含噪31/40所选解贴边，非参数唯一性证明。35测试、Ruff/格式、mypy321源及800分数/400温度行/80排序、来源hash核验通过。下一步原始剖面SSE与参数可辨识性；推荐Sol高推理 | [中文结果](../../reports/m2_continuous_refinement_20261023_v0.1.0/results.zh.md) · [边界及证据](../../tasks/engineering_audit_20261023.md) |
| H1–H3 | 未入库ne/β独立CR与检索 | 20CR/完整正演、60帧、160排序/172,800拟合，43.565秒。期望十线19/20，含噪双十线19/20、单十线17/20；两线更易混淆。无噪声5→4eV错例暴露离散库失配。39测试、Ruff/格式、mypy320源及CR/全分数核验通过。下一步固定Te连续ne/β精修；推荐Sol高推理 | [中文结果](../../reports/m2_heldout_retrieval_20261023_v0.1.0/results.zh.md) · [证据](../../tasks/engineering_audit_20261023.md) |
| B1–B3 | 1080点像素库与全库检索 | 29线数值响应基底，1080×8192计数率；旧正演最大相对像素差1.11e-15。39.745秒，64检索/69,120拟合。含噪两线双/单均6/8，十线双8/8、单7/8，仅库内演示。34测试、Ruff/格式、mypy319源及全分数/hash核验通过。下一步离网格ne/β独立CR观测；推荐Sol高推理 | [中文结果](../../reports/m2_full_pixel_library_20261023_v0.1.0/results.zh.md) · [证据](../../tasks/engineering_audit_20261023.md) |
| R1–R3 | 多曝光有限谱库反演入口 | 8候选/24保存帧，64检索/512拟合/320温度行，4.342秒；观测掩码及权重独立于候选。期望全找回，含噪双曝光8/8，单曝光十线7/8，仅库内演示。20测试、Ruff/格式、mypy318源及全记录核验通过。下一步29线响应基底扩至1080候选；推荐Sol高推理 | [中文结果](../../reports/m2_multiexposure_retrieval_20261023_v0.1.0/results.zh.md) · [证据](../../tasks/engineering_audit_20261023.md) |
| J1–J3 | 短长曝光联合、同积分预算对照 | 24帧/16比较，3.584秒；十线D变化−0.5%/+2.2%/+17.8%/+38.6%，短帧保留长帧饱和窗口0/21/36/43像素。24测试、Ruff/格式、mypy317源及数组/hash核验通过；固定方差诊断，无分类率。下一步多曝光有限谱库排序；推荐Sol高推理 | [中文结果](../../reports/m2_joint_exposure_20261023_v0.1.0/results.zh.md) · [证据](../../tasks/engineering_audit_20261023.md) |
| E1–E3 | 代表工况曝光扫描 | 8工况×5曝光，40帧/40比较，5.968秒；0.1 s精确复现，0.01 s均无名义饱和，4/5 eV长曝光信息受饱和损失。18测试、Ruff/格式、mypy317源及数组/hash独立核验通过。下一步短长曝光共享亮度拟合，对照同总曝光单帧；推荐Sol中等推理 | [中文结果](../../reports/m2_adjacent_exposure_scan_20261023_v0.1.0/results.zh.md) · [证据](../../tasks/engineering_audit_20261023.md) |
| T4后续 | 代表温度对仪器与噪声预览 | 复用8个CR工况、29支线；8次正演/8帧种子噪声，30.095秒。十线D为0.06597/3.88612/11.94794/17.84645，窗口剔除0/0/9/17饱和像素；1/2 eV原亮度接近噪声底。52项测试、Ruff/格式、mypy317源与全部保存数组独立核验通过；非全库分类/实测精度。下一步：同8工况曝光权衡 | [中英结果入口](../../reports/m2_adjacent_pixel_preview_20261023_v0.1.0/results.zh.md) · [命令与证据](../../tasks/engineering_audit_20261023.md) |
| T4/T5 | 相邻Te混淆分析与科研交付 | 复用1080点库，32设置、11,712最近记录、96阈值统计、两幅科学图及中英结果；8.449秒，0新CR。正β/ne未知/5%规则下两线277/244/231/263（各300），十线均0；10%时十线仍有部分近似替代。39项测试、Ruff/格式、mypy317源及全记录独立核验通过；全库/CI/实验未验证 | [中文结果](../../reports/m2_adjacent_temperature_confusion_20261023_v0.1.0/results.zh.md) · [命令与证据](../../tasks/engineering_audit_20261023.md) |
| — | 执行范围收缩 | 用户确认暂停工程支线扩展，恢复原计划T4/T5；保留已有修复及质量约束，按研究任务统一双语交付。现有只读`load_grid`来源/输出校验通过，1080点、29线、432 computed/648 reused；T4尚未计算 | [当前执行决定](../../tasks/engineering_audit_20261023.md) |
| 183 | 修复wheel数据文件打包并验证安装态CLI | 构建器现在从`pyproject.toml`导入9个声明的data-file成员，逐一核对wheel路径与源SHA；构建状态completed、337个payload核验、未含科研数据。staged安装后真实`arspec audit context-identity --help`通过。34项相关测试、Ruff、三源码文件mypy通过；pip默认Temp被沙箱拒绝，重定向至项目内临时目录后安装，并恢复editable环境及pip check | [构建器](../../workflows/build_local_code_wheel.py) · [测试](../../tests/test_local_code_wheel.py) · [构建与安装证据](../../reports/engineering_environment_20261023_v0.1.0/context-identity-cli-install-smoke-v2-20261023/wheel/code-wheel.state.json) |
| 182 | Context identity只读审计CLI | 新增`arspec audit context-identity`，JSON分别显示核验来源和未提供来源；错误stderr/退出1。有效侧车无写入、hash篡改及解析路径越界拒绝均覆盖；27项相关测试、Ruff、mypy通过。无真实侧车，旧新关系仍`not_proven` | [CLI](../../src/arspectwin/cli.py) · [测试](../../tests/test_context_identity_v2.py) |
| 181 | Context-v2侧车只读加载 | 严格解析sidecar并验证固定新ID；旧context ID原样保留、关系只允许`not_proven`；对已提供来源路径核验根目录边界与文件SHA。24项定向测试、Ruff、mypy通过；未造实际旧映射 | [Context身份实现](../../src/arspectwin/learn/context_identity_v2.py) · [测试](../../tests/test_context_identity_v2.py) |
| 180 | Protocol replay只读审计CLI | 新增stdout JSON命令`arspec audit protocol-replay`；通过有效sidecar、不匹配父hash拒绝、解析后路径越界拒绝测试；确认成功时不新增/改写文件。21项定向测试、Ruff、mypy通过；无真实sidecar可审计 | [CLI](../../src/arspectwin/cli.py) · [审计实现](../../src/arspectwin/learn/protocol_replay_v2.py) · [测试](../../tests/test_protocol_replay_v2.py) |
| 179 | Protocol replay只读审计报告接口 | 新增内存报告接口，呈现引用完整性核验与未解决legacy/replay状态；18项定向测试、Ruff、mypy通过。仓库无真实v2 sidecar，未生成实际数据报告 | [协议重放审计模型与接口](../../src/arspectwin/learn/protocol_replay_v2.py) · [测试](../../tests/test_protocol_replay_v2.py) |
| 178 | Protocol replay sidecar只读加载 | 读取并校验所有引用文件当前SHA，解析后检查项目根边界与输出非覆盖；16项定向测试、Ruff、mypy通过。Windows实符号链接权限不足，越界以解析替身测试；无写入/迁移 | [协议重放加载器](../../src/arspectwin/learn/protocol_replay_v2.py) · [测试](../../tests/test_protocol_replay_v2.py) |
| 177 | Protocol replay sidecar类型模型 | 新增严格Pydantic模型，校验摘要/状态一致性、项目根路径、重复项、UTC时间及输出不得覆盖父项；11项合并测试、定向Ruff、mypy通过；无文件I/O/迁移 | [协议重放模型](../../src/arspectwin/learn/protocol_replay_v2.py) · [测试](../../tests/test_protocol_replay_v2.py) |
| 176 | Context-v2身份模型首片 | 新增固定四角色SHA模型、canonical摘要、生成式JSON Schema和身份校验；5项定向测试、Ruff、mypy通过；协议replay sidecar未做 | [context-v2实现](../../src/arspectwin/learn/context_identity_v2.py) · [测试](../../tests/test_context_identity_v2.py) |
| 175 | 迁移sidecar字段契约与context-v2摘要规范 | 明确两类sidecar字段/状态、拒绝码、固定角色顺序、canonical JSON预映像及路径/时间不参与身份；仅文档草案，未生成schema/代码、未测试 | [协议与context迁移设计第9节](../../tasks/protocol_context_migration_design_20261023.md) |
| 174 | 冻结协议与物理上下文迁移设计 | 提出只读保留旧身份、独立 protocol replay sidecar/context-v2、新旧默认不等价及 exact-match 拒绝不变；文档设计完成，未实施迁移或测试 | [协议与context迁移设计](../../tasks/protocol_context_migration_design_20261023.md) |
| 1 | 实验前代码准备检查点 | 见原进度记录 | — |
| 2 | M2 速率导入状态绑定 | BOLSIG+ 中间表导入现须显式提供约化 CR 拓扑，并核对拓扑所绑定的原子快照 ID 与文件哈希 | [bolsig_import_request_binding](bolsig_import_request_binding.zh.md) |
| 3 | M1 逐线预览查看 | 现可从通过完整性检查的 M1 预览中，按选线顺序查看每条跃迁的波长、本征积分辐亮度和相对份额 | [m1_preview_line_summary](../m1/m1_preview_line_summary.zh.md) |
| 4 | M2 外部求解请求绑定 | BOLSIG+ 导入命令现须提供已校验的执行请求目录 | [bolsig_import_request_binding](bolsig_import_request_binding.zh.md) |
| 5 | BOLSIG+ 导入输出保全 | 速率快照及失败行报告现只允许创建新文件 | [bolsig_import_request_binding](bolsig_import_request_binding.zh.md) |
| 6 | M1 整谱场景对照 | 新增带版本的四场景 M1 对照：激发温度、上能级柱密度和本征高斯线宽变化均经过完整通用仪器 正演 | [m1_scenario_comparison](../m1/m1_scenario_comparison.zh.md) |
| 7 | M2 运行时速率—拓扑绑定 | 文件式 M2 正演与实验 M2 前向接口现于计算前核对速率快照记录的拓扑 SHA-256 和实际加载 拓扑 | [bolsig_import_request_binding](bolsig_import_request_binding.zh.md) |
| 8 | M1 带符号场景差谱 | M1 场景产物现固定配置中的首个场景为唯一参考，保留带符号探测器像素差、相对 L1 变化、 最大绝对像素差和归一化谱形差 | [m1_scenario_comparison](../m1/m1_scenario_comparison.zh.md) |
| 9 | M1 场景曝光—噪声对照 | 新增基于已保存整谱产物的曝光对照：只改变显式曝光时间，沿用两次独立采集假设下的 散粒/读出/ADC 计数方差近似 | [m1_scenario_noise_exposure](../m1/m1_scenario_noise_exposure.zh.md) |
| 10 | M1 自由整体亮度消融 | 曝光—噪声对照现在同时给出固定亮度距离，以及在相同可用像素上、固定噪声权重下允许非负 整体系数后的距离 | [m1_scenario_noise_exposure](../m1/m1_scenario_noise_exposure.zh.md) |
| 11 | M1 谱形残差图谱 | 新增基于已有产物的图谱命令：在选定曝光下保存整体亮度消融后的带符号像素残差，并按 互斥的最近谱线邻域做可加汇总 | [m1_scenario_shape_atlas](../m1/m1_scenario_shape_atlas.zh.md) |
| 12 | M1 逐波段移除消融 | 已保存的 M1 谱形图谱现可逐次移除一个互斥谱线邻域，在保留像素上按同一固定计数方差和 饱和掩膜重新拟合非负整体亮度 | [m1_band_ablation](../m1/m1_band_ablation.zh.md) |
| 13 | M1 跨曝光波段对照 | 新增不可覆盖、绑定来源哈希的 JSON/PNG 多曝光报告，在相同区域划分下对照逐区移除结果 | [m1_band_exposure_comparison](../m1/m1_band_exposure_comparison.zh.md) |
| 14 | M1 有限场景谱形几何 | 新增绑定来源哈希的像素产物：两个非参考 M1 场景在三方共同可用掩膜上，以相同的对称 固定计数方差度量分别重拟合亮度，并记录带符号与绝对谱形残差余弦 | [m1_shape_confusion](../m1/m1_shape_confusion.zh.md) |
| 15 | M1 局部谱形步长审计 | 新增 9 场景完整 CPU M1 假设扫描，分别对激发温度和本征线宽施加对称 `±5%/±10%` 数值扰动 | [m1_local_shape_steps](../m1/m1_local_shape_steps.zh.md) |
| 16 | M1 联合扰动完整正演对照 | 新增 9 场景温度—本征线宽联合假设扫描，在先前固定像素掩膜和计数权重上，将完整 CPU 正演分别与细步长局部雅可比、单参数有限扰动相加预测比较 | [m1_joint_shape_linearity](../m1/m1_joint_shape_linearity.zh.md) |
| 17 | M1 联合场景后端一致性审计 | 现有 M1 优化器每次评估都重算非线性正演，因此不增加重复的“大步长重算开关” | [m1_joint_backend_audit](../m1/m1_joint_backend_audit.zh.md) |
| 18 | M1 联合场景配对反演 | 将九个完整 CPU 期望谱及同参数的快速后端自洽谱分别输入同一套多起点反演，固定掩膜、 CPU 权重、边界和三个起点 | [m1_joint_recovery_bias](../m1/m1_joint_recovery_bias.zh.md) |
| 19 | M1 平滑计数背景消融 | 新增可开关、参数明确的平滑探测器计数背景模板，对照关闭背景、拟合已知形状的背景幅度、 以及注入但忽略背景三臂 | [m1_background_ablation](../m1/m1_background_ablation.zh.md) |
| 20 | M1 源端平滑连续谱传输 | 新增可关闭的 SI 源端谱辐亮度模板，经原有响应、ILSF、像素积分后，在饱和前与 M1 谱线 期望计数线性叠加 | [m1_source_continuum](../m1/m1_source_continuum.zh.md) |
| 21 | M1 源端背景配对反演 | 源端背景已进入固定像素、权重、边界与起点的无噪声配对反演 | [m1_source_background_recovery](../m1/m1_source_background_recovery.zh.md) |
| 22 | M1 配对随机反演 | 现可用同一次探测器采样配对执行源端背景“建模／忽略”反演，含无噪声、仅散粒、散粒加读出 三档消融 | [m1_source_background_noise](../m1/m1_source_background_noise.zh.md) |
| 23 | M1 含噪曝光筛选 | 现可在同一源端背景模型和拟合窗口下只改变曝光，按比例更新谱线、背景与暗计数，同时重建 快速谱线算子和每个曝光点的计数权重 | [m1_source_background_exposure_sweep](../m1/m1_source_background_exposure_sweep.zh.md) |
| 24 | M1 固定像素分辨率对照 | 现已在相同 2048 像素网格上，分别对假设高斯 ILSF FWHM `0.50、0.25、0.10 nm` 重新执行 完整 CPU 正演、源端背景传输与配对噪声反演 | [m1_resolution_comparison](../m1/m1_resolution_comparison.zh.md) |
| 25 | M1 固定辐亮度像素采样 | 在假设的 0.10 nm 高斯 ILSF 和 200–1100 nm 波段下，已重新计算 2048、4096、8192 像素的 CPU 正演、源端背景和含噪反演 | [m1_pixel_sampling_fixed_source](../m1/m1_pixel_sampling_fixed_source.zh.md) |
| 26 | M1 电子学单因素压力测试 | 在固定 4096 像素档上，分别仅改变假设的每像素读噪 `3→30 counts`、满阱 `65535→10000 counts` 或有效计数转换 `1.0×10⁸→5.0×10⁷ counts·m²·sr·J⁻¹`， 每档均重新执行 CPU、源背景与含噪反演 | [m1_electronics_sensitivity](../m1/m1_electronics_sensitivity.zh.md) |
| 27 | M1 第二种子与有序压力点 | 第二独立噪声种子使 4096 像素的内点/线宽准确内点数从 `34/33` 变为 `32/29`（共 36 次）， 筛选判定随之翻转 | [m1_electronics_seed_sweep](../m1/m1_electronics_seed_sweep.zh.md) |
| 28 | M1 无噪声系统失配 | 在 8192 像素合成试运行档，新增关闭随机噪声、固定绝对源辐亮度的可重算配对实验，将源端 连续谱斜率误差与高斯 ILSF 宽度误差分开 | [m1_systematic_mismatch](../m1/m1_systematic_mismatch.zh.md) |
| 29 | M1 高斯线宽可辨识性 | 新增带输入哈希的解析审计，检验当前谱线算子的线宽恒等式：合成高斯方差等于本征方差与 ILSF 方差之和 | [m1_ilsf_width_identifiability](../m1/m1_ilsf_width_identifiability.zh.md) |
| 30 | M1 独立 ILSF 约束门禁 | 已增加默认拒绝的 API 与命令行门禁：后续双宽度反演必须先取得独立来源、完成审核的 ILSF 宽度快照 | [m1_ilsf_width_constraint](../m1/m1_ilsf_width_constraint.zh.md) |
| 31 | 高斯双宽度数值内核 | 新增已知谱线积分辐亮度条件下的双宽度数值内核，区分固定 ILSF、独立约束下联合拟合、 缺失约束三态 | [gaussian_width_decomposition](gaussian_width_decomposition.zh.md) |
| 32 | M1 谱线—连续谱—线宽联合反演 | 三态宽度消融现已接入 M1 计数模型，可联合拟合激发温度、上能级柱密度、本征高斯线宽与 源端连续谱幅度 | [m1_constrained_width](../m1/m1_constrained_width.zh.md) |
| 33 | M1 线宽状态文件报告 | 可选独立约束组现已接入文件制运行器及 CLI | [m1_width_ablation_report](../m1/m1_width_ablation_report.zh.md) |
| 34 | M1 线宽模拟图 | 已从 8192 像素报告导出可复算的 CPU 谱图和固定宽度拟合误差图，覆盖三个真值线宽与三个 场景 | [m1_width_ablation_figures](../m1/m1_width_ablation_figures.zh.md) |
| 35 | 跨模块模拟索引 | 五类已验证产物现通过带哈希的中英双语索引关联：正演谱、像素采样、电子学、线宽反演和图表 | [m1_pre_experiment_index](../m1/m1_pre_experiment_index.zh.md) |
| 36 | 配置驱动前向配方 | 五输入文件哈希绑定配方现可不依赖旧报告目录，重新生成 M1 预览和三场景 CPU 谱 | [m1_forward_recipe](../m1/m1_forward_recipe.zh.md) |
| 37 | 探测器试筛重跑配方 | 第二阶段现可从六个有哈希约束、已验证的源端连续谱产物，重跑固定辐亮度噪声反演并 重新汇总像素与电子学两项试筛 | [m1_detector_pilot_recipe](../m1/m1_detector_pilot_recipe.zh.md) |
| 38 | 六分支探测器源端重建 | 新配方现可从本地原子快照和配置，独立重建六条探测器试筛上游分支：预览、CPU 场景、 CPU/快速后端审计、背景消融、源端传输 | [m1_detector_source_recipe](../m1/m1_detector_source_recipe.zh.md) |
| 39 | 探测器试筛自动交接 | 现可用一条命令把已完成的六源端运行自动交给新生成的哈希绑定试筛配方 | [m1_detector_pipeline](../m1/m1_detector_pipeline.zh.md) |
| 40 | 线宽报告交接 | 新管线的 8192 像素标称源和 2048 像素辐亮度参考源已接入两状态线宽报告及图示 | [m1_width_pipeline_handoff](../m1/m1_width_pipeline_handoff.zh.md) |
| 41 | 线宽真值分支重建 | 源端配方的向后兼容 `1.1.0` 拓扑现可从本地原子/配置输入重建 0.09 和 0.11 nm 两条 ILSF 真值分支 | [m1_width_truth_source_recipe](../m1/m1_width_truth_source_recipe.zh.md) |
| 42 | 重建管线索引 | 已完成的探测器管线、两分支线宽真值重建和线宽交接现组成可重放的五产物索引 | [m1_pipeline_index](../m1/m1_pipeline_index.zh.md) |
| 43 | ILSF 逐像素谱形差异 | 0.09/0.10/0.11 nm 三条高斯 ILSF 预览现有带来源重放校验的逐像素差异产物： 期望计数、计数差、相对标称探测器噪声的比值及 811.531 nm 附近图示 | [m1_ilsf_pixel_contrast](../m1/m1_ilsf_pixel_contrast.zh.md) |
| 44 | ILSF 预览含噪曝光组 | 三档已保存的 ILSF 宽度预览现接入原有泊松/读出/ADC 采样器，以独立且可重放的 宽度—重复序号随机流各抽样 32 次 | [m1_ilsf_noisy_ensemble](../m1/m1_ilsf_noisy_ensemble.zh.md) |
| 45 | 带背景线宽曝光 | 现有 CPU 线宽报告已接入共同幅度的源端连续背景曝光组 | [m1_width_background_exposures](../m1/m1_width_background_exposures.zh.md) |
| 46 | 线宽小批量拟合 | 带背景曝光组现支持显式指定多个拟合重复序号，同时保持旧单序号产物可校验 | [m1_width_background_batch_fit](../m1/m1_width_background_batch_fit.zh.md) |
| 47 | 八次线宽拟合误差 | 同一批 96 条带背景曝光现选定每档前 8 条拟合，形成 48 条臂状态、72 条优化尝试， 并新增带来源重放校验的模拟真值误差索引 | [m1_width_batch_diagnostics](../m1/m1_width_batch_diagnostics.zh.md) |
| 48 | 配对连续谱形状失配 | 在 0.10 nm ILSF 档的相同 8 条已保存含噪曝光上，仅将拟合源连续谱斜率从匹配的 0.2 切换至 0.0 或 0.4，背景幅度仍自由拟合，其余物理、仪器、像素、边界、 初值和噪声均不变 | [m1_background_shape_mismatch](../m1/m1_background_shape_mismatch.zh.md) |
| 49 | 配对波长响应倾斜 | 新加入响应先于 ILSF 的仿射响应—高斯谱线解析算子，并以相对 L2 容差 `5e-4` 对照通用 CPU 正演 | [m1_response_tilt_mismatch](../m1/m1_response_tilt_mismatch.zh.md) |
| 50 | 七档响应倾斜扫描 | 相同八条已保存曝光现形成来源绑定的七档拟合索引，响应倾斜测试点为 −20%、−10%、−5%、0、+5%、+10%、+20% | [m1_response_tilt_sweep](../m1/m1_response_tilt_sweep.zh.md) |
| 51 | 响应与背景局部方向 | 在同一 M1 模拟真值的 292 个拟合像素上，使用相同的期望计数噪声权重， 比较响应倾斜 ±0.05 与背景斜率 0.0/0.4 的中心差分方向 | [m1_response_background_directions](../m1/m1_response_background_directions.zh.md) |
| 52 | 有限幅度六参数联合拟合 | 已执行三个预设响应/背景真值，每个含一条无噪声谱与两条含噪谱 | [m1_joint_response_background](../m1/m1_joint_response_background.zh.md) |
| 53 | 几何选取背景像素 | 复用九条原谱与旧拟合，在 292 个谱线像素上增加 512 个固定几何背景像素， 仅新增九条拟合、保留 27 次优化尝试 | [m1_background_pixels](../m1/m1_background_pixels.zh.md) |
| 54 | 模拟响应先验接口 | 相同九条 804 像素谱复用无先验解，两个预设平坦响应先验新增 18 条拟合、 保留 54 次优化尝试 | [m1_response_prior](../m1/m1_response_prior.zh.md) |
| 55 | 离线模拟演示入口 | 已完成 M1 可浏览结果层：独立中英文离线页面、三组固定案例谱图、两张原消融图、 完整六参数/状态 CSV，以及保留全部九条观测和 27 条全探测器拟合曲线的 NPZ （8192 像素） | [m1_simulation_demo](../m1/m1_simulation_demo.zh.md) |
| 56 | 新工况生成 | 已执行十个预设 CPU 工况，分别改变激发温度、上能级柱密度、本征高斯线宽和曝光 | [m1_operating_sweep](../m1/m1_operating_sweep.zh.md) |
| 57 | 新工况批量反演 | 全部 30 条新观测已完成无先验/弱响应先验六参数配对反演，保留 60 条拟合与 180 次 成功尝试，无触边或初值不一致 | [m1_operating_recovery](../m1/m1_operating_recovery.zh.md) |
| 58 | 模拟真值学习数据接口 | 已将已有 30 条工况观测导出为学习接口，含 804 个候选像素、SI 真值标签、曝光与掩码 | [m1_learning_dataset](../m1/m1_learning_dataset.zh.md) |
| 59 | 六参数联合 CPU 模拟域 | 新增六目标与曝光的 SI Sobol/LHS 联合设计及 CLI，复用 CPU 正演 | [m1_joint_design](../m1/m1_joint_design.zh.md) |
| 60 | 联合观测直接学习视图 | 已解除学习导出对逐条反演的依赖，直接继承联合工况分区与上游候选像素，格式为 1.1 | [m1_joint_learning_dataset](../m1/m1_joint_learning_dataset.zh.md) |
| 61 | 首次 M1 学习训练 | 已完成首个多目标学习基线的实际训练与模型保存 | [m1_ridge_baseline](../m1/m1_ridge_baseline.zh.md) |
| 62 | 低维光谱摘要学习 | 完成固定窗口低维特征提取和实际训练：40 个摘要加 40 个有效性通道，验证选 alpha=10 | [m1_summary_ridge](../m1/m1_summary_ridge.zh.md) |
| 63 | 支线与背景分离消融 | 主线新增两组来源明确的同上能级支线与条件背景描述，三组消融已实际执行 | [m1_branch_ablation](../m1/m1_branch_ablation.zh.md) |
| 64 | 保存模型统一批量预测 | 统一入口已连接三类保存模型，待预测观测不需要标签 | [m1_saved_prediction](../m1/m1_saved_prediction.zh.md) |
| 65 | 统一离线演示与执行日志 | 新增离线演示入口，集中复用模拟谱图、三类模型质量统计和逐条参数报告 | [m1_demo_portal](../m1/m1_demo_portal.zh.md) |
| 66 | 生成前登记的新工况评价 | 本次新增生成前固定协议的新工况评价：8 个新参数组合加重复参考，实际生成 36 条观测， 其中 24 条新工况含噪谱参与三类冻结模型评价，12 条明确排除并保留 | [m1_frozen_evaluation](../m1/m1_frozen_evaluation.zh.md) |
| 67 | 开发工况扩充与新版基线对照 | 本步实际新增 16 个同域开发组合，复用原 CPU 正演生成 68 条观测 | [m1_development_expansion](../m1/m1_development_expansion.zh.md) |
| 68 | 新版离线光谱与模型对照平台 | 新增独立离线平台入口，统一浏览 200 条观测、49 个物理组、6 个新旧模型版本 | [m1_expanded_portal](../m1/m1_expanded_portal.zh.md) |
| 69 | 可追踪单次 CPU 模拟任务 | 新增提交、执行、状态查询与验收接口，复用既有 CPU 正演 | [m1_simulation_job](../m1/m1_simulation_job.zh.md) |
| 70 | 本机页面模拟任务工作台 | 新增中英文本机工作台，支持受限参数提交、后台执行、真实状态查询、已保存完整像素 谱图与报告，并接入旧结果库 | [m1_workbench](../m1/m1_workbench.zh.md) |
| 71 | 新任务保存模型预测与六参数对照 | 新增独立预测适配器与工作台按钮，复用完整像素计数、曝光和掩码，连接六个保存模型 | [m1_job_prediction](../m1/m1_job_prediction.zh.md) |
| 72 | 批量工况任务与逐工况汇总 | 新增受限批量工况入口与独立汇总，固定基准加最多 6 个请求工况，复用既有 CPU 正演、 完整光谱和保存模型接口 | [m1_workbench_batch](../m1/m1_workbench_batch.zh.md) |
| 73 | 单参数扫描与谱线窗口响应 | 新增四类纯单参数预设、全工况理想光谱叠加及含背景的谱线窗口计数／计数率对照， 复用既有 CPU 正演并独立保存来源、QC、CSV、图和双语报告 | [m1_parameter_scan](../m1/m1_parameter_scan.zh.md) |
| 74 | 源谱线背景分解与闭合检查 | 新增源谱线／背景／暗计数贡献分解，复用既有 CPU 链路，独立保存完整像素分量、窗口、QC 与图 | [m1_job_components](../m1/m1_job_components.zh.md) |
| 75 | 本征线宽与仪器分辨响应 | 新增本征线宽／仪器分辨对照，分开显示源积分、原生峰值／窗口计数率与名义高斯宽度， 并给出仪器与像素采样告警 | [m1_width_response](../m1/m1_width_response.zh.md) |
| 76 | M1 四轴保存扫描统一对照 | 新增四轴保存扫描对照入口，共用原生像素控制并区分总窗口、谱线分量和峰值， 不重复正演、抽样或拟合 | [m1_scan_comparison](../m1/m1_scan_comparison.zh.md) |
| 77 | M1 本机模拟准备版交付封装 | 新增本机模拟准备版交付入口，整合一条命令启动、只读准备检查、结果清单及中英手册， 补齐安装包的四轴页面资源，不重复正演、抽样或训练 | [m1_preparation](../m1/m1_preparation.zh.md) |
| 78 | M1 模拟仪器配置选择与独立任务 | 新增模拟仪器配置选择与独立任务接口，复用既有 CPU 正演，按仪器隔离请求与结果， 保持原模型、旧结果库和历史科学快照不变 | [m1_instrument_profiles](../m1/m1_instrument_profiles.zh.md) |
| 79 | M1 多仪器扫描与原生像素窗口 | 新增多仪器四轴预设扫描与独立原生像素窗口统计，复用既有正演和求和函数，保留实际像素边界、 同仪器基准比值、失败状态与来源，解决不同采样密度的窗口比较歧义 | [m1_instrument_scans](../m1/m1_instrument_scans.zh.md) |
| 80 | M1 多仪器原生网格数据接口与导出 | 新增原生网格数据合同与保存任务导出，保留 SI 配置真值、曝光、掩码、完整状态、来源与跨仪器 物理组 | [m1_instrument_dataset](../m1/m1_instrument_dataset.zh.md) |
| 81 | M1 多仪器数据集只读浏览与下载 | 新增独立的多仪器数据集只读浏览与下载入口，将保存光谱、SI 配置真值、曝光、资格、重复关系 和来源同页展示 | [m1_instrument_browser](../m1/m1_instrument_browser.zh.md) |
| 82 | M1 多仪器共享工况联合模拟 | 新增先冻结共享真值再运行多仪器的批次接口，物理组与划分不依赖计算结果，噪声根种子 按仪器区分 | [m1_shared_instrument_design](../m1/m1_shared_instrument_design.zh.md) |
| 83 | M1 跨仪器共同波段特征与协方差 | 新增原生像素到共同波段的计数率与协方差接口，显式记录像素内近似、掩码和支持区间， 另存完整像素消融 | [m1_common_band_features](../m1/m1_common_band_features.zh.md) |
| 84 | M1 多仪器共享联合工况扩充 | 在既定范围内新增 16 个不重复联合工况并保留参考，计算前冻结真值、物理分组和划分， 三仪器分别运行原有 CPU 正演 | [m1_shared_expansion](../m1/m1_shared_expansion.zh.md) |
| 85 | M1 多仪器共同波段分组回归基线 | 新旧共同特征现已接入分组回归，保留全部槽位及重复关系 | [m1_common_band_baseline](../m1/m1_common_band_baseline.zh.md) |
| 86 | M1 原生局部谱线特征与交叉协方差 | 新增原生局部积分、线核与像素中心形状特征，窗口与侧带只依赖已绑定谱线、名义仪器和原像素， 主模式使用完整像素，比例拆分仅作消融 | [m1_native_local_lines](../m1/m1_native_local_lines.zh.md) |
| 87 | M1 三输入分组预测对照 | 三种观察输入现已接入相同训练／验证／测试机制，六模型已实际冻结运行，不是继续只做接口 | [m1_feature_comparison](../m1/m1_feature_comparison.zh.md) |
| 88 | M1 多仪器原生计数有界物理恢复 | 已完成原生计数物理恢复接入和实际小批执行，不新增物理机制、不改旧观测 | [m1_native_recovery](../m1/m1_native_recovery.zh.md) |
| 89 | M1 原生物理恢复结果浏览与导出 | 新增独立的本机只读入口，展示三种仪器的原生观测、两种保存预测、带掩码加权残差、 SI 参数／声明边界、触边／初值分歧与多初值日志 | [m1_native_recovery_browser](../m1/m1_native_recovery_browser.zh.md) |
| 90 | M1 无真值原生观测反演任务 | 新增与模拟真值解耦的 Python／命令行任务接口：六类原生观测数组、严格仪器／物理请求、 零计算冻结提交、独占执行一次、状态查询、失败保全与只读回放 | [m1_observation_task](../m1/m1_observation_task.zh.md) |
| 91 | M1 原生观测反演任务工作台 | 新增独立本机页面，将观测包登记、零计算冻结提交、后台执行一次、状态查询和原生结果／ 下载接通 | [m1_observation_workbench](../m1/m1_observation_workbench.zh.md) |
| 92 | M1 多仪器原生观测任务与对照 | 接通 4096 全波段、2048 全波段和 8192 窄波段原生观测包与匹配请求预设，共用原有 页面和任务引擎 | [m1_multi_observation_workbench](../m1/m1_multi_observation_workbench.zh.md) |
| 93 | M1 保存观测局部灵敏度与参数补偿 | 读取三仪器六个保存拟合点与已入场基底，完成有边界的加权雅可比、奇异值分解、导数列 余弦、多参数补偿范数、同点固定形状消融和边界内向斜率 | [m1_observation_sensitivity](../m1/m1_observation_sensitivity.zh.md) |
| 94 | M1 弱方向有限扰动与原生谱形变化 | 新增保存弱方向的有限路径模块，执行前固定正负步长、5% 线性近似规则与展示点 | [m1_weak_direction_paths](../m1/m1_weak_direction_paths.zh.md) |
| 95 | M1 只读灵敏度与有限路径分析面板 | 新增独立本机只读分析入口，联动三仪器、两方案与九步长的保存参数、原生预测光谱、 实际／线性加权变化及越界状态 | [m1_analysis_browser](../m1/m1_analysis_browser.zh.md) |
| 96 | M1 原生观测分析自动编排 | 新增独立命令行入口，一次贯通观测任务、原生对照、局部灵敏度、有限路径和双语报告 | [m1_analysis_pipeline](../m1/m1_analysis_pipeline.zh.md) |
| 97 | M1 多物理组分析队列与预算 | 新增多物理组队列，运行前检查来源身份、重复物理组与计算预算，顺序隔离处理， 保留失败和未执行槽，输出分组概览、状态 CSV 与中英文批次报告 | [m1_analysis_queue](../m1/m1_analysis_queue.zh.md) |
| 98 | M1 批次分析导航与原生光谱联动 | 新增统一批次入口，选择物理组后复用原生分析面板，联动仪器、拟合方案、步长和导出 | [m1_analysis_queue_browser](../m1/m1_analysis_queue_browser.zh.md) |
| 99 | M1 批次异常筛选与可用性导出 | 新增双语批次状态筛选表与完整导出，独立标记来源可查看、保存预测可用和有限变化可评估 | [m1_analysis_usability](../m1/m1_analysis_usability.zh.md) |
| 100 | M1 统一只读分析启动入口 | 新增独立一键分析入口，检查保存来源和服务身份，复用匹配服务或后台启动只读筛选页面 | [m1_analysis_launcher](../m1/m1_analysis_launcher.zh.md) |
| 101 | M1 预声明多工况模拟批次与无真值任务接入 | 新增四个预声明联合工况及独立参考，三仪器实际完成 15 个成功工况、30 条观测 | [m1_predeclared_batch](../m1/m1_predeclared_batch.zh.md) |
| 102 | M1 新原生批次两臂反演与结果比较 | 三项预声明原生观测任务已完成两臂反演与分组比较，六臂均有保存估计、预测和残差 | [m1_native_batch_recovery](../m1/m1_native_batch_recovery.zh.md) |
| 103 | M1 新原生批次参数补偿与有限变化分析 | 六个新拟合端点已完成局部导数与有限谱形变化分析，并登记为第三个只读物理组 | [m1_native_batch_analysis](../m1/m1_native_batch_analysis.zh.md) |
| 104 | M1 新验证批次与一次性全流程执行 | 四个新种子联合工况加固定参考已完成三仪器 CPU 光谱、实际拟合、有限变化和四组登记 | [m1_validation_followup](../m1/m1_validation_followup.zh.md) |
| 105 | M1 四组保存分析统一导出与横向对照 | 四个已登记验证组现已统一导出为 24 个拟合概要、144 行 SI 参数、114,688 行原生像素 残差、216 个路径点及完整 NPZ | [m1_saved_analysis_export](../m1/m1_saved_analysis_export.zh.md) |
| 106 | M1 新模拟批次增量学习数据接入 | 两个最新模拟批次已进入学习接口：旧 132 行特征直接复用，只提取新增 60 行，形成 192 条记录、29 个物理组及 30／60／90 维共同／局部／组合输入 | [m1_learning_intake](../m1/m1_learning_intake.zh.md) |
| 107 | M1 扩充模拟集六基线实际训练 | 第 107 步实际训练并冻结三种特征×两种名义仪器元数据模式的六个岭回归基线 | [m1_intake_ridge](../m1/m1_intake_ridge.zh.md) |
| 108 | M1 学习—物理同观测联合诊断 | 第 108 步已完成冻结学习预测与保存物理反演的精确同观测诊断 | [m1_joint_diagnostics](../m1/m1_joint_diagnostics.zh.md) |
| 109 | M1 最新冻结模型预测与光谱浏览入口 | 第109步完成最新六模型的独立本地预测／浏览入口 | [m1_prediction_browser](../m1/m1_prediction_browser.zh.md) |
| 110 | M1 统一本地平台入口与启动管理 | 第110步完成一次启动的统一入口：四仪器模拟工作台、最新六模型／192条观测预测浏览页、 阶段108保存的同观测诊断页 | [m1_platform](../m1/m1_platform.zh.md) |
| 111 | M1 原生保存任务到最新特征模型的桥接 | 第111步完成已保存模拟任务到阶段107六个冻结模型的独立命令行／包通道 | [m1_native_job_bridge](../m1/m1_native_job_bridge.zh.md) |
| 112 | M1 保存任务最新模型预测与平台结果页 | 第112步完成第111步原生任务桥接的平台操作通道 | [m1_native_platform](../m1/m1_native_platform.zh.md) |
| 113 | M1 同一保存任务的物理恢复与结果关联 | 第113步接通同一个原生保存任务的无真值物理恢复与已保存学习结果关联 | [m1_native_recovery_bridge](../m1/m1_native_recovery_bridge.zh.md) |
| 114 | M1 同一保存任务恢复平台与原生残差页 | 第114步把第113步恢复与关联接入统一平台，新增第五入口 | [m1_recovery_platform](../m1/m1_recovery_platform.zh.md) |
| 115 | M1 保存会话归档与只读结果找回 | 第115步新增统一平台第六入口：保存会话与结果 | [m1_session_archive](../m1/m1_session_archive.zh.md) |
| 116 | M1 本征宽度剖面与同参考形状补偿 | 第116步回到模拟研究主线，新增固定宽度、重新优化干扰参数的离散条件剖面 | [m1_width_profile](../m1/m1_width_profile.zh.md) |
| 117 | M1 波长依赖本征高斯展宽 | 第117步扩展正演本征谱形，新增恒定视线速度／恒定波长高斯展宽开关 | [m1_velocity_width](../m1/m1_velocity_width.zh.md) |
| 118 | M1 两种本征展宽规律的独立恢复 | 第118步接通恒定波长／恒定速度展宽的独立六参数恢复 | [m1_width_law_recovery](../m1/m1_width_law_recovery.zh.md) |
| 119 | M1 已知速度源的确定性模拟—恢复闭环 | 第119步新增已知速度源的受控生成与恢复评分 | [m1_velocity_closure](../m1/m1_velocity_closure.zh.md) |
| 120 | M1 固定种子含噪声配对速度闭环 | 第120步完成保存CPU期望谱的含噪声配对恢复 | [m1_velocity_noise](../m1/m1_velocity_noise.zh.md) |
| 121 | M1 曝光量设计与饱和边界 | 第121步完成曝光量对照 | [m1_velocity_exposure](../m1/m1_velocity_exposure.zh.md) |
| 122 | M1 模块化曝光规划接口 | 第122步完成曝光规划包API与保存模拟均值的文件适配器 | [m1_exposure_plan](../m1/m1_exposure_plan.zh.md) |
| 123 | M1 规划绑定的曝光模拟任务 | 第123步完成曝光规划转任务的包API与CLI适配层 | [m1_exposure_jobs](../m1/m1_exposure_jobs.zh.md) |
| 124 | M1 独立曝光任务页面 | 六条规划与实时状态、原生谱和下载接通；按钮显式运行第2份0.4 s任务一次，2完成/1待运行/3无解保留；29 Python + 6前端测试通过，旧结果不改写 | [m1_exposure_browser](../m1/m1_exposure_browser.zh.md) |
| 125 | M1 规划曝光双展宽反演 | 同一保存观测的12分支/36起点全部内点收敛，4个CPU终点通过；参数/残差图与SI表保存，62项定向测试通过；无新抽样，第三份待运行保留 | [m1_planned_exposure_recovery](../m1/m1_planned_exposure_recovery.zh.md) |
| 126 | M1 增量三点曝光反演汇总 | 第三任务与新增6分支完成，2个新增CPU终点通过；只读合并9观测/18分支/54起点，前两点不重算，三任务全完成；43项定向测试通过，中英图表与日志同步 | [m1_planned_exposure_atlas](../m1/m1_planned_exposure_atlas.zh.md) |
| 127 | M1 只读三点反演结果页 | 9观测/18分支/54起点、SI参数/原生谱/残差/12类下载接通；26 Python + 7前端测试和实际中英页面/下载检查通过，科学调用0，旧科学结果不变 | [m1_recovery_results_browser](../m1/m1_recovery_results_browser.zh.md) |
| 128 | M1 统一本地演示入口 | 一个启动命令/一个地址连接总览、模拟谱、曝光状态与反演结果；27 Python + 7前端测试、实际中英页面/启动/12下载通过，900来源绑定，101旧文件不变，科学调用0 | [m1_demo_hub](../m1/m1_demo_hub.zh.md) |
| 129 | M1 配置驱动新场景流程 | 实际两点新源生成→规划0.4s→6观测→12双模型恢复/36起点，全部内点收敛，4预选CPU通过；保存3组图/中英离线索引，74定向测试通过，旧三点不重跑 | [m1_scenario_pipeline](../m1/m1_scenario_pipeline.zh.md) |
| 130 | M1 新场景任务平台入口 | 接通预算预览、显式准备/运行、状态与旧报告；34 Python/7前端测试通过，实际准备1任务且8计数器为0，724来源绑定，旧结果不重算；中英说明同步 | [m1_scenario_browser](../m1/m1_scenario_browser.zh.md) |
| 131 | 新工作区与受约束场景配方 | 11,045文件哈希复制，旧目录只读；新配方与独立任务prepared，2源点/6观测槽/12分支/36起点预算，8计数器0；48定向测试通过，支持直接Python入口，旧PowerShell策略限制保留；下一步只运行新任务一次 | [迁移](workspace_migration.zh.md) / [配方](../m1/m1_scenario_recipe_builder.zh.md) |
| 132 | 完整本地化与原目录依赖解除 | ZIP保留原字节，路径/身份/哈希/长度按依赖图导入；拒绝原目录访问的隔离检查通过，900演示绑定/724场景绑定、6模型/192观测、4096像素谱正常；849二进制/267核心源码不变，旧Git50提交保留，15定向测试通过；新本地任务prepared，未重算/未删除原目录 | [完整迁移](workspace_self_contained.zh.md) |
| 133 | 本地新场景实际模拟与双展宽恢复 | 新任务显式一次运行completed：2点/6条4096像素观测/12分支/36起点，4预选CPU终点通过，1912优化正演，167.475秒；两点选0.4s，60k对照无解保留；3组图和中英报告已生成，含噪温度偏差如实报告，旧25文件哈希不变；下一步登记成果并接入本地页面，不重算 | [本地执行报告](../m1/m1_local_scenario_execution.zh.md) |
| 134 | 本地新旧成果场景库 | 新版2配方/2归档接入默认本地入口，显示源参数、曝光拒绝、耗时和8类实际/预算计数；750来源、6HTTP传输核对通过，新旧50科学文件不变；24Python接口/9前端测试通过，中英目录及新报告链接已查，后续图片检查审批超时保留；0实际会话任务/0新科学计算，下一步批量配方计划 | [本地场景库](../m1/m1_local_scenario_catalogue.zh.md) |
| 135 | 有限批量配方与总预算 | 新增预览/准备/一次顺序运行/只读汇总，3温度×2展宽实际准备3子任务、6点/18观测槽/36分支/108起点；CPU预算18、优化上限43200，实际8计数0；34定向契约及2源严格检查通过，失败/中断留痕不续跑，中英说明同步；下一步运行这份新批量并绘制对照 | [批量计划](../m1/m1_scenario_batch.zh.md) |
| 136 | 有限批量实际模拟与跨场景对照 | 3新任务一次执行completed，6点/18观测/36收敛分支/108收敛起点，12预选off CPU通过；6305优化正演、552.630秒，6主曝光0.4s/6对照无解；4图组与4CSV、中英报告已交付，含噪T误差最高1439.8K及1次代价反向保留；10新测试及2源严格检查通过，下一步接入本地只读平台 | [批量执行](../m1/m1_scenario_batch_execution.zh.md) |
| 137 | 批量成果接入本地平台 | 852来源、2配方、5只读归档＋1比较，六点表/四图/分开噪声恢复诊断/有符号配对和中英下载；零科学调用与数组解码，24次交付原字节一致/104已枚举绑定不变；33定向Python用例最终通过、11前端/4代码严格检查通过，下一步有限含噪稳健性 | [平台接入](../m1/m1_batch_platform_integration.zh.md) |
| 138 | 保存均值的有限含噪稳健性 | 一次新增6点×8抽样，48观测/96分支/288起点，94内点收敛＋2温度边界保留，12预选含噪CPU通过；16871优化正演/542.804秒，0源生成；匹配温度SD357–967K/最大误差1795.1K，48配对1负；3组图/4CSV和中英报告，13独立合同＋1绑定定向复核/严格4源通过，782来源及旧82文件一致；下一步局部可辨识性诊断 | [稳健性执行](../m1/m1_saved_mean_robustness.zh.md) |
| 139 | 六源点局部可辨识性诊断 | 150快速正演/21.258秒，6点两步长/保存CPU基线通过，0拟合/抽噪/CPU传播；数值秩6，温度—响应—背景斜率弱组合；全自由温度能量保留约44%、理想固定响应约99.9%，不是精度承诺；3组图/5CSV/中英报告v0.1.1，6独立软件用例最终集合/严格4源通过，796来源一致；下一步响应约束接口及同观测恢复对照 | [局部诊断](../m1/m1_source_point_diagnostics.zh.md) |
| 140 | 有限精度响应约束配对恢复 | 同一48保存观测＋声明合成响应0.04±0.01，旧基线不重拟合；245.142秒/7795正演/144起点，47内点＋1原温度边界，6预选CPU通过；六点RMSE降9.5%–41.1%，28对改善/19变差/1持平，一点SD升11.4%、边界1→1，不承诺实测精度；16独立软件合同/严格4源通过，3图组/4CSV/中英最终v0.1.1，797科学来源一致；下一步约束中心偏移两臂 | [响应约束](../m1/m1_response_constraint_recovery.zh.md) |
| 141 | 响应约束中心偏移四组对照 | 同一48观测新增0.02/0.06两臂，sigma_r=0.01，旧无约束/0.04不重拟合；539.251秒/15886正演/288起点，95新内点＋1温度边界，12预选CPU通过；相对0.04平均T位移-247.60/+253.68K，平均绝对误差398.76→424.35/477.72K，仍低于无约束562.57K；高中心解除边界不证明准确，三种代价分列；5独立定向合同/严格4源通过，3图组/4CSV/中英MD，810科学/830报告来源一致；下一步同中心标准差放宽到0.03 | [中心偏移](../m1/m1_response_center_sweep.zh.md) |
| 142 | 偏错响应约束精度消融 | 中心0.02/0.06固定，sigma_r=0.01→0.03，同一48观测新增96拟合；548.526秒/16206正演/288起点，94内点＋2温度边界，12预选CPU通过；同精度两中心平均T差501.28→313.00K缩小37.56%，但两组平均绝对误差424.35→437.76K及477.72→487.91K、各五点SD增；4独立合同＋中心差单项复核/严格4源通过，3图组/6CSV/中英MD，833科学/854报告来源一致；下一步平台统一只读展示第138–142步五类成果 | [精度消融](../m1/m1_response_precision_sweep.zh.md) |
| 143 | 研究成果只读总览 | 五类最终报告/15图组/75原文件统一登记，867去重来源核对；新适配与独立启动，旧科学/平台/迁移索引不改；中英切换、标量/历史预算、报告读取和下载可用；14后端＋6页面合同、严格4模块/Ruff5文件通过，实际HTTP75/75字节一致，浏览器15图加载及CSV哈希一致；0科学/数组解码/图重绘，明确手动刷新原字节快照；下一步补齐0.04/sigma0.03、同48观测48新拟合，不重跑旧组 | [研究总览](../m1/m1_research_overview.zh.md) |
| 144 | 响应中心—精度完整配对对照 | 补齐0.04/sigma0.03，同48保存观测48新拟合、旧六组288结果复用；265.131秒/8096优化正演/144收敛起点，47内点＋1原温度边界、6预选CPU通过；源对齐MAE398.76→452.14K、五点SD/RMSE增，同精度中心位移减小不等于准确度提高，默认精度不改；18文件/3图组/8CSV/中英报告、854科学/866报告来源一致，报告0科学/数组解码；9准备合同最终＋4标量合同/严格4源/Ruff6文件通过，无旧科学重跑；下一步版本化七组只读总览 | [完整对照](../m1/m1_response_factorial_completion.zh.md) |
| 145 | 完整对照只读总览 | 七组结果接入六类研究/18图组/93原文件；新登记/适配/入口，880去重来源哈希与1021来源路径组件检查，单刷新内复用路径检查但逐文件哈希；源点42→7/交互12→2、总体比较3/4行不变，中英及原始正文可读；15后端＋6前端/严格4源/Ruff5文件通过，实际HTTP93/93字节一致4.965秒，三张新图与P2/英文读取验收、两张截图；0科学/数组解码/图重绘，旧封存代码/结果不改；下一步仪器线宽受控模拟与可辨识性扫描 | [完整总览](../m1/m1_factorial_overview.zh.md) |

| 146 | 速度—仪器线宽受控模拟 | 6源点×3档ILSF，共18谱/54诊断/3PNG-SVG组/中英报告；正式17.972秒/378解析/6CPU均通过/1后端，0拟合抽噪训练；双宽度局部秩2但相关0.991111–0.993301，仪器变宽速度敏感度降；15文件/16数组字段/789来源与三图查看完成，21不同合同及类型格式通过；保留初准备与147解析/1CPU失败，下溢定位另1解析，新版只允许下溢负尾不裁剪不放宽误差；全工作流526解析/7CPU/3后端；未登记网页，下一步像素密度与线心相位受控模拟 | [线宽模拟](../m1/m1_velocity_instrument_scan.zh.md) |

| 147 | 固定光学线宽的像素采样 | P3/P4×4密度×4相位，32工况/64诊断/384逐线位置/16相位范围/3PNG-SVG/双语；复用2基准与2CPU，一次30.794秒/630新解析/7新CPU，9参考均通过，0拟合抽噪训练；P3完整噪声相位比2.203→1.001496，P4为1.769→1.000419但2048→4096略升，非通用最优/置信区间；20新合同/严格5源/Ruff6文件通过，17文件/238数组字段/809来源、2基准逐元素一致、3图已看；未登记网页，下一步用保存谱进行有限双宽度恢复 | [像素采样](../m1/m1_pixel_sampling_scan.zh.md) |

| 148 | 已知仪器宽度与双宽度恢复 | 复用25无噪声数组，50拟合/150起点全部内点一致并收敛；一次92.816秒/3923基底，每次独立NNLS线强；解析闭合近舍入，CPU已知臂最大速度误差8.35049m/s，联合0.0566973m/s、ILSF偏差2.90836e-5nm，不是含噪精度；21定向测试/类型5源/Ruff7文件，16文件/175数组字段/832来源核查及3图已看；无新源卷积抽噪训练、未登记网页、不改默认；下一步代码准备版入口与双语使用整合 | [双宽度恢复](../m1/m1_dual_width_recovery.zh.md) |

| 149 | 代码准备版统一操作入口 | 新增默认只读check、显式新目录execute、保存status的薄入口，复用原算法；配套绑定配置与中英操作手册；47定向测试（18新＋21场景＋8双宽度）/严格2源/Ruff3文件通过，跨目录PowerShell检查通过，默认0新计算；审查后以先失败后通过测试补齐冻结示例子目录保护与损坏YAML/状态错误；不新跑科学、不重绘、不安装；下一步内部交付清单与轻量示例 | [代码准备版手册](code_ready_guide.zh.md) |

| 150 | 内部交付与轻量真实演练 | 两份新YAML＋中英交付清单/机器索引/40分发包环境记录，原代码不改；统一入口一次139.685秒，1off观测/2模型/6收敛起点，3CPU/329优化正演，0随机噪声训练；原容差源/两终点均通过；25文件/694来源/21数组字段/6观测字段及残差核对、3图查看、18入口测试通过，51历史保护项不变；不是含噪精度/发行授权，下一步返回M2物理输入与最小正演 | [内部交付](code_ready_handoff.zh.md) |

| 151 | M2真实辐射损失输入 | 同一NIST导出24→29条，14能级/原24条不变；4窗口外+1Ritz，影响3上能级，新增/候选已知ΣA最大25.795%（非布居误差/完整寿命）；一次实际审计产9文件/7来源，26定向测试、类型/格式及10行求和通过，95旧文件哈希不变；0CR/新速率/拟合，下一步电子碰撞k与明确EEDF | [辐射分支说明](../m2/m2_radiative_coverage.zh.md) |

| 152 | M2截面—PDF速率平均 | 新增独立积分及参考生成流程，真实Puech截面/显式Maxwellian，14过程×17Te点=238行/476积分，正式4.744秒，8文件/8来源；网格最大差3.5868e-5，独立解析PDF积分最大差1.1956e-5，非物理准确度；64定向/类型/格式通过、111旧哈希不变；全库部分出现2失败后中止未归因，相关位置9项单独通过；0CR/拟合，不混E/N，下一步ne·k与辐射装配/显式4s闭合 | [电子速率参考](../m2/m2_electron_reference.zh.md) |

| 153 | M2详细平衡反激发与过程网络 | 14激发＋14推导反激发＋29辐射=57过程/15态，可独立开关；九条件2.699秒/27矩阵/18归一化份额求解，Boltzmann/级联相对差3.38e-14/8.22e-15，逆过程关闭秩14→11；82定向/类型/格式通过，独立审查无阻断，10文件/20来源/三CSV/10数组字段与126旧哈希检查；非完整4s闭合/实际放电，未生成谱，整库既有未归因失败限制保留；下一步布居—本征谱及独立闭合机制 | [网络与布居参考](../m2/m2_maxwellian_network.zh.md) |

| 154 | M2布居到本征谱与仪器像素谱 | 9组保存份额→29分支/280001源点/8192像素，最终28.176秒、0新CR/速率/拟合/抽噪；逐线能量用原子能差、空气坐标，均值/ADC分存；审查误差抵消问题以独立checked入口修复，旧版本保留、15数组逐元素相同；57定向/格式/类型通过，10文件/40来源/261线行/73728像素行/149旧哈希核查；光学薄施加未验证/非完整4s闭合，整库历史限制保留；下一步补有来源的4s共振损失及谱线比对照 | [布居—像素参考谱](../m2/m2_population_spectra.zh.md) |

| 155 | M2四个4s态区分与共振辐射损失 | 同一NIST原始hash提取两条VUV共振→基态分支，显式β·A，15态57→59过程；17.101秒/9新布居源谱仪器，0基准求解/新速率/拟合抽噪；Te3eV/ne1e16基态0.7105→0.8230、线强增15.8%，线比不变反映缺逐级供给；87定向/类型/格式通过，12文件/54来源/19字段/531过程行/182旧hash核查及图查看，审查无阻断；β是假设非完整闭合，整库历史限制保留；下一步逐级激发/逆过程接口与来源 | [共振辐射损失](../m2/m2_resonance_losses.zh.md) |

| 156 | M2逐级激发/逆过程接口与来源核查 | 新增k配对装配/哈希绑定CSV读取，4s权重与原子能差、独立开关/覆盖/工况检查；审查同ID异原子定义漏洞以回归修复；101定向(47新)/格式/类型通过；Puech42过程/40基态激发不等于40逐级对，0已验证逐级覆盖，模板留空；单位修订清单0.210秒/9文件/12来源/202旧hash核查，0物理重算；三文献线索未冒充数值，下一步取得并映射真实子集 | [逐级接口与来源](../m2/m2_stepwise_interface.zh.md) |

| 157 | M2真实逐级截面与两臂谱对照 | 官方NGFSRDW39表→34条子集，5缺起始区间/1未列出不补造；明确两种阈值处理，15态127过程；47.16秒/204平均/18新布居与谱/0基准重算；Te3/ne1e16亚稳总0.177→6.10e-4，750.39/811.53比1.093→0.104；两臂最大线强差0.927%非物理误差界；117定向/静态通过，17输出/75来源，饱和单独记录；下一步4s态间电子混合与消融 | [真实逐级对照](../m2/m2_ngfsrdw_stepwise.zh.md) |

| 158 | M2有来源的4s混合与逐对消融 | 六组激发/逆过程使15态127→139过程，重复5eV冲突默认拒绝/显式前后两选；52.67秒/72平均/144新布居(18主+108消融+18重复对照)，仅18新谱/0基准求解；Te3/ne1e16亚稳总6.10e-4→7.54e-5，750.39/811.53比0.104→0.481；1s5↔1s4为重要路径，联合阈值差19.29%非误差界；130定向/静态通过，17输出/98来源；下一步β/阈值联合敏感性 | [4s混合与消融](../m2/m2_4s_mixing.zh.md) |

| 159 | M2独立β扫描与非平凡线比筛选 | 两β轴×两阈值×九条件648点，6.01秒/630新布居/18旧复用/0新谱或速率；10上能级45候选正β及含零域均0通过，750/811虽同向测温响应但联合干扰因子2.70，非推荐；101相关测试/静态通过，10输出+清单/119绑定/292旧哈希不变；下一步10线联合Te–β混淆与可辨识性 | [共振逃逸扫描](../m2/m2_escape_scan.zh.md) |

| 160 | M2两线/十线联合形状温度混淆 | 648保存线积分/自由整体亮度/已知未知ne/正β含零分域，4.50秒、0新物理求解；4392最近记录，正β未知ne5%模板规则两线326/450有替代、十线0/450，十线最小跨Te失配18.89%非温度精度；113相关测试/静态通过，11输出+清单/133绑定/314旧哈希不变；下一步新积分Te2、4eV并求CR，检验相邻温度 | [多线温度混淆](../m2/m2_multiline_confusion.zh.md) |
| 161 | M2 Te2/4来源速率包（T2） | 160新平均＋28基态fine精确复用，188组正逆系数；5.613秒，0新CR，8输出＋清单/117绑定；31新增与最终142相关测试、新文件静态及项目mypy312源通过。项目Ruff863诊断且受限，全库pytest仍在运行并有M1失败，不称全库通过；下一步432新CR＋29线积分并精确复用648旧点 | [新温度速率包](../m2/m2_temperature_rate_bundle.zh.md) |
| 162 | M2五温度布居与29线库（T3） | 37.080秒，432新CR＋648精确复用为1080点，0新积分/源谱/仪器/拟合；1080矩阵独立重建逐元素一致，355旧哈希不变，8输出＋清单/158绑定；141相关测试含28新增、新文件静态/项目mypy313源通过。旧全库仍运行且有M1失败/error、Ruff限制不变；下一步T4复用本库作32相邻温度混淆设置 | [五温度布居库](../m2/m2_temperature_population_grid.zh.md) |
| 163 | 工程审计与局部整改（非新科研计算） | 独立整改计划保留T4/T5；修复CI键、临时目录忽略及HTTP测试夹具，19相关测试通过，稳定源码native bridge另10通过、mypy313源通过；旧全库最终2262通过/30失败/1error，全库Ruff863不变，pip check及构建失败；355保护文件/T3不变。G1–G3仅待确认草案，无commit/push；下一步确认隔离环境后修复可复现性及版本化重放 | [工程审计](engineering_audit_20261023.zh.md) |
| 164 | 隔离开发环境及安装边界 | 新环境保留原数值库，修复pytest元数据/构建依赖；pip check、wheel、CLI、mypy313通过。安装版57通过/1失败/14error定位源码树依赖，editable同组72通过；原始失败XML留档 | [环境修复](engineering_environment_20261023.zh.md) |
| 165 | 修复wheel中的冻结来源路径布局 | 仅调整pyproject发行资源，把浏览器驱动、计划作业模块来源、工作流映射到Windows与Py3.12/3.13 Unix安装层级；冻结Python源码SHA256不变。wheel重建成功，安装态浏览器15/15、原72项定向回归72/72通过，0失败/错误/跳过；pip check通过且隔离环境恢复editable。初始失败与中间失败XML保留；Unix未运行、无全库测试，G1–G3不变、无commit/push。下一步核对报告冻结消费者和键序，做版本化重放与篡改拒绝 | [环境修复](engineering_environment_20261023.zh.md) |
| 166 | 版本化报告渲染的显式排序切片 | 新增v2适配器，固定像素岭/摘要报告的train-validation-test顺序及消融arm配置顺序；未修改冻结v1源码、source pin、父manifest或六份报告。13项回归通过，反序JSON键仍稳定、缺项拒绝、数值变化可见，六份历史双语报告逐字节复现；定向Ruff和单文件mypy通过。仅证明渲染确定性，不证明来源/数组值篡改拒绝；下一步接入独立版本化重放并做端到端拒绝测试 | [环境修复](engineering_environment_20261023.zh.md) |
| 167 | Pixel-ridge v2版本化报告重放 | 增加独立sidecar，绑定父v1 manifest SHA256、渲染器源码SHA256及双语报告哈希；仅临时副本按SPLITS重排并调用原`validate_m1_ridge`，原运行目录所有文件哈希前后相同。19项定向测试通过：正常重放、父manifest/sidecar报告/渲染器身份篡改、保持旧source pin时配置来源字节变化，以及重签预测输出哈希后的有限预测值篡改均覆盖；突变移除renderer哈希守卫时测试如预期失败，恢复后全过。Ruff、格式、单文件mypy、pip check通过；summary/branch新父链未接入，全库/安装wheel/跨平台未验证；无科学重算、commit/push | [环境修复](engineering_environment_20261023.zh.md) |
| 168 | Summary-ridge 双父链 v2版本化重放 | sidecar绑定summary与pixel-ridge baseline双manifest、适配器源码及双语报告哈希；仅隔离临时项目镜像重排summary报告并调用冻结验证器。24项定向回归通过，覆盖两级父目录无写入、summary及baseline身份/manifest篡改、line-selection来源字节及重签输出哈希后的有限预测数组篡改拒绝；Ruff/format/mypy/pip check通过。branch-ablation、全库及当前新模块安装wheel/跨平台未验证；不触发科学计算、不commit/push | [环境修复](engineering_environment_20261023.zh.md) |
| 169 | Branch-ablation 三层父链 v2版本化重放 | sidecar绑定branch/summary/baseline三层manifest、源码身份、arm顺序及双语报告哈希；仅临时项目镜像重放冻结验证器。31项定向回归通过，覆盖三层父目录指纹、父身份、renderer/报告、line-selection来源与重签输出hash后的数组篡改拒绝；Ruff/format/mypy/pip check/receipt JSON通过。当前wheel安装态、全库、跨平台未验证；R2保存产物重放完成，无科研计算、不commit/push | [环境修复](engineering_environment_20261023.zh.md) |
| 170 | 当前 v2 普通 wheel 安装态验证 | 当前源码构建普通wheel（SHA256 `d769855055b5aad1b49a2f5650c2de9ed7fec84828437aa5fbca7500e7480502`），包内含v2适配模块；测试进程明确从独立installed-prefix导入该模块，31项定向测试31通过/0失败/0错误。pip安装曾意外卸载同名editable分发，随后已按原模式恢复；包及模块导入回到项目`src/`，`pip check`通过。测试XML、安装报告、恢复报告留档；全库/跨平台未运行，不是科研计算；下一步审计protocol/context迁移 | [环境修复](engineering_environment_20261023.zh.md) |
| 171 | 旧 protocol 与 cross-batch context 初步差异审计 | 只读核对冻结 protocol 与三份历史 shared-design。协议JSON 15条source记录当前逐一匹配绑定hash，但字节SHA `d0a946…a0b5cd` 与sidecar `dd28c2…00d2cd2`不同；compact JSON+LF可复现当前文件，freeze实现的indent=2结果也不匹配sidecar，根因未闭合。三份旧context均为`d9370074…814af`，当前按四项相同来源hash重算得`72a01a38…5b5d8`；compare guard正确拒绝。当前protocol重放另在上游pixel-ridge报告比较处以`learning report mismatch`中止；尚不能判定语义迁移。未改来源/sidecar/守卫，无新门槛；下一步核对历史字节副本及旧context计算时间点证据 | [环境修复](engineering_environment_20261023.zh.md) |
| 172 | 历史副本与旧计划留痕搜索 | reports内只找到一份protocol.json及对应sha侧车，没有可比较的旧字节副本。10月5日已保存batch/followup计划记录cross-batch分组由21→25→29且明确“exact physical identity”，证明当时计划链通过，但未保存四项来源SHA的创建时快照，不能倒推出旧context ID算法或源值。根因仍未决，当前可在工作区证据内做的只读搜索到此；下一步整理协议迁移证据边界并给出分支处置建议，不重签旧哈希、不绕过context guard | [环境修复](engineering_environment_20261023.zh.md) |
| 173 | 安装快照实现版本比对 | 源码树、wheel-source-v2、installed-prefix-v2/v3/v4/v5五份`m1_instrument.py` SHA均为`e3c66e40…517feb`，与旧manifest绑定的`native_export_implementation`一致；未发现可重现旧context ID的异版实现。该结果排除“现存安装快照含不同实现”，不等于证明历史算法未变或来源值从未被更正；旧ID根因仍未决。下一步在不动旧身份前提下提出新版本显式迁移/拒绝保留方案 | [环境修复](engineering_environment_20261023.zh.md) |

2026-10-30 SP1–SP3：联合工况单对4s混合正逆×0.8/1.25，两政策4CR/4正演/0平均；48定向测试及新增文件静态通过。467来源/17输出、4矩阵/116线倍率和7谱形指标核验通过；跨政策差仍7.30%–7.49%。临时目录测试错误改用项目basetemp解决。下一检查闭合缺项适用条件/接口，未实施；Sol高推理。[说明](../m2/m2_single_pair_intervention_20261030.zh.md)。

2026-10-30 PB1–PB3：新增绝对源损失粒子账本；31相关测试3.82秒、定向静态检查通过，2工况/468来源核对，均15中性态139内部过程、0外损失。未添加真实电离/复合输入，0科研求解/平均/正演。下一基态电离来源/中性—离子闭合设计核查，Sol高推理。[说明](../m2/m2_particle_closure_20261030.zh.md)。

2026-10-31 GI1–GI3：Puech本地基态电离来源核对与专用平均，6Te×2政策12速率/0CR正演；45测试6.39秒、定向静态/解析矩核验通过（6来源/2输出、最大差3.997e-15）。阈值差保留、不移动原表/提升默认。下一中性—离子成对装配与吸收态/补给合同，未实施；Sol高推理。[说明](../m2/m2_ground_ionization_20261031.zh.md)。

2026-11-03 NI1–NI3：新增可选中性—离子核守恒装配/事件账本，32相关测试17.97秒及定向静态通过；两政策16态140过程组装完成，474来源/3输出/280过程行核验，0新平均/科研稳态/正演。返回未给定、ne外给，不推断电荷闭合。下一核查真实返回/复合来源与壁面边界，Sol高推理。[说明](../m2/m2_neutral_ion_20261103.zh.md)。

2026-11-03 RB1–RB3：复合/壁面来源核查＋Maxwellian三体详细平衡内核，39相关测试4.34秒及静态通过。ADAS有效ACD候选元数据覆盖当前Te/ne但未下载数表/分配状态；真实返回仍未给定，0科研计算。下一核查配套ACD/SCD原表与消元层次，Sol高推理。[说明](../m2/m2_return_physics_20261103.zh.md)。

2026-11-03 OA1–OA3：用户批准仅个人离线下载ADAS后，两原表取得/哈希留存，18块48×26结构和SI核查、44928节点/合成检查、12条件19电荷态参考计算完成；脚本/数值保留忽略目录，未接平台/发行，非实验电离度。未重跑项目pytest，无生产代码变化。下一壁面输运/回收输入合同，不依赖受限表；Sol高推理。[说明](openadas_personal_review_20261103.zh.md)。

## 补充说明索引

以下文件未在上表直接关联；按名称排序，不推断执行先后。

| 文件 | 主题 |
|---|---|
| [detector_noise_moment_audit](detector_noise_moment_audit.zh.md) | 合成探测器噪声的统计矩审计 |
| [forward_physics_model](forward_physics_model.zh.md) | ArSpecTwin 正演的物理模型 |
| [m1_exposure_fusion](../m1/m1_exposure_fusion.zh.md) | M1 确定性多曝光合成（模拟） |
| [m1_exposure_tradeoff](../m1/m1_exposure_tradeoff.zh.md) | M1 曝光时间—信噪/饱和模拟图 |
| [m1_line_pixel_transfer](../m1/m1_line_pixel_transfer.zh.md) | M1 逐线到像素分解（模拟） |
| [m1_simulation_baseline_freeze](../m1/m1_simulation_baseline_freeze.zh.md) | M1 模拟基准冻结与回归运行手册 |
| [m2_forward_ablation_overview](../m2/m2_forward_ablation_overview.zh.md) | M2 合成全参数网格消融总览 |
| [m2_forward_pair_preview](../m2/m2_forward_pair_preview.zh.md) | M2 合成全链像素谱预览 |
| [m2_forward_stress_audit](../m2/m2_forward_stress_audit.zh.md) | M2 布居到像素的完整正演压力审计 |
| [m2_pixel_sensitivity](../m2/m2_pixel_sensitivity.zh.md) | M2 合成逐像素速率敏感性图谱 |
| [m2_rate_group_ranking](../m2/m2_rate_group_ranking.zh.md) | M2 合成速率过程组敏感性排序 |
| [m2_rate_sensitivity](../m2/m2_rate_sensitivity.zh.md) | M2 合成速率扰动敏感性检查 |
| [m2_solver_stress_audit](../m2/m2_solver_stress_audit.zh.md) | M2 降阶碰撞–辐射求解器压力与消融审计 |
| [pixel_integration_local_quadrature](pixel_integration_local_quadrature.zh.md) | 像素积分的局部区段计算 |
| [project_knowledge_handbook](project_knowledge_handbook.zh.md) | ArSpecTwin 知识手册：从低温等离子体发射到可追溯反演 |
| [project_stage_report_2026-10-01](project_stage_report_2026-10-01.zh.md) | ArSpecTwin 项目说明与阶段性研究报告 |
| [simulation_curve_domain_policy](simulation_curve_domain_policy.zh.md) | 仪器曲线的源网格覆盖策略 |
| [simulation_spectral_throughput_audit](simulation_spectral_throughput_audit.zh.md) | 模拟光谱仪的谱通量逐级审计 |

后续约定：每完成一个可独立检查的能力，先更新 progress.md，再刷新本日志；同一步的中英文说明合为一条，不把重放检查当作新的科学成果。

2026-10-30 BC1–BC3：物理内核新增两端点过程收支变化API，复用4案例完成3对照、417过程/45状态账本；33相关测试及Ruff/format/mypy通过，4矩阵精确重建、469来源/4输出核验；0新平均/CR/正演。代数分量不作独立因果归因。下一小规模4s混合受控干预设计，未执行；Sol高推理。详见[说明](../m2/m2_balance_changes_20261030.zh.md)。

2026-11-03 WR1–WR3：壁面通量积分、显式中性回收及冻结Γ/nion矩阵适配完成，复用原电离/求解器，未自动设定物理边界。最终47测试2.18秒（新增15），Ruff/format/mypy通过；首轮集成字段误用1失败已修正，失败记录保留。双语说明6节/5组相同公式、16本地链接检查、8来源文件哈希绑定；0科研平均/稳态/光谱、无ADAS表使用，原15态链未变。无新门槛/commit/push；全库/CI/平台/安装态/实验未验证。下一接可选16态的显式壁面配置并作有限合成边界对照，Sol高推理。[说明](../m2/m2_wall_recycling_20261103.zh.md)。

2026-11-03 WB1–WB3：可选16态壁面闭合与中性投影→光谱完成，2政策×3条件共6求解/6正演/0平均，38输出。59测试6.13秒（12新增），Ruff/format/mypy通过；初始长行与MYPYPATH问题已修正。521来源/清单/输出核验、6矩阵精确重建/174线公式，离子解析相对差≤2.4e-15。基态返回给出零谱形响应对照（最大像素差1.12636e-11），密度与离子池仍变化；外给ne未作电荷闭合。无默认/历史/门槛改动或commit/push；全库/CI/网页/安装态/实验未验。下一离子输运边界来源与有效速度约定，Sol高推理。[说明](../m2/m2_wall_boundary_20261103.zh.md)。

- 2026-11-19：复用保存数组完成58条逐线分析；6项测试、Ruff通过；无新平均/求解/正演。详见 m2_excited_line_analysis_20261119.zh.md。

- 2026-11-19：完成保存布居逐过程收支分析，7项测试及Ruff通过；修正导入顺序后保存v0.1.1，保留v0.1.0。

- 2026-11-19：整理三条主要谱线直接过程；校验6个跃迁/过程关联及2个CSV哈希，无新数值求解。

- 2026-11-19：增加返回比例受检入口；5测试、Ruff通过，原5%配置端到端与旧保存数组一致。

- 2026-11-19：生成假想10%返回算例；核验三产物并比较0%、5%、10%谱线及像素。两次求解/正演，无新平均。

- 2026-11-19：导出10%算例8192像素CSV；逐元素回读一致，5项测试和Ruff通过。

- 2026-11-19：制作10%光谱中英草稿；中文PDF文字/碰撞检查通过，SVG DTD不可审计、默认对比度检查与项目profile不符，待修订。

- 2026-11-19：光谱图修订至v0.1.1；两版PDF碰撞通过，工作站profile格式不兼容、SVG审计器缺少math导入，完整审计未完成。

- 2026-11-19：补看英文图，适配缺失math后SVG审计两版带宽度警告通过；计算项目配色对比度，完整样式审计仍未完成。

- 2026-11-19：新增壁面算例像素导出入口；5%算例逐元素一致，6项测试及Ruff通过。

- 2026-11-19：增加历史清单指纹识别导出，7测试与Ruff通过，10% CSV哈希一致；首次静态格式修正后保留v0.1.0并输出v0.1.1。

- 2026-11-19：新增自描述壁面返回工作流，3%算例2求解/2正演，波长轴与来源核验；已有5项测试、Ruff通过。

- 2026-11-19：完成自描述像素导出，3%结果逐元素回读一致；7项测试、Ruff通过。

- 2026-11-19：串联模拟与CSV导出，4%算例完成，4项测试、Ruff及CSV回读通过。

- 2026-11-19：一键入口导出故障及无效比例替身测试，6项测试和Ruff通过；未进行真实磁盘故障测试。

- 2026-11-19：添加仓库壁面返回CLI入口；6项测试、Ruff及实际帮助/输出拒绝检查通过，无新正演。

- 2026-11-19：生成壁面只读结果页；内嵌数据核对、Ruff通过，浏览器安全策略阻止本地文件验证。

- 2026-11-19：增加自选自描述壁面算例页面；4测试、Ruff及数据核对通过；浏览器交互未验证。

- 2026-11-19：映射6条逐级数据缺口至13条谱线；1测试、Ruff通过，未推断误差或补零。

- 2026-11-19：检索逐级数据原始文献，定位1s3→2p4表观截面候选并核对6个本地能差；未纳入模型。

- 2026-11-19：追溯候选截面和级联，计算条件性Maxwell能量概率；记录原文访问401和文献J范围冲突，未纳入模型。

- 2026-11-19：核对六条逐级缺口的原始表区间及Te2.5能量概率，1项测试和Ruff通过；未补齐或更改准入。

- 2026-11-19：核对1s2→2p10原表与1s3→2p9实验低信号标记；来源及可用性仍未确认，未纳入模型。

- 2026-11-19：补查Gangwar 2012 J=1共振态工作及拟合适用区间，未将高能拟合用于阈值缺口。

- 2026-11-19：新增条件性缺失区间速率上界接口，8测试、Ruff、mypy通过；没有物理截面上界或新模型结果。

- 2026-11-19：新增已采样区间Maxwell积分与假想等贡献上界；13测试、Ruff/mypy通过，修订产物v0.1.1。

- 2026-11-19：核对LXCat平台论文NGFSRDW近阈值说明；未赋予具体误差或修改模型。

- 2026-11-19：一键模拟入口加入物理覆盖和近阈值提示，7项测试与Ruff通过，未新正演。

- 2026-11-19：增加保存布居的仪器窗口正演与CSV导出；700–900 nm示例两次正演、3测试和Ruff通过。

- 2026-11-19：共同边界比较不同像素划分的扣暗波段总信号，3测试和Ruff通过。

- 2026-11-19：比较不同像素划分下四线的局部峰值和采样半高宽；4测试、Ruff通过，未重算正演。

- 2026-11-19：固定像素宽度完成半像素相位对照；两次正演、3测试、Ruff通过。

- 2026-11-19：非对齐像素局部波段积分上下界；3项测试和Ruff通过，无新正演。

- 2026-11-19：新增可复用期望波段积分界接口，5项测试、Ruff/mypy通过，8组历史结果一致。

- 2026-11-20：将可复用波段界接入保存仪器结果；实际算例与旧结果一致，5项相关测试及Ruff通过。

- 2026-11-20：波段报告接入CLI，实际生成结果一致，547来源/输出核验，7测试和Ruff通过。

- 2026-11-20：接入仪器窗口与导出CLI；5测试、Ruff、实际CSV哈希核验通过，未重做正演。

- 2026-11-20：实际运行750–850 nm、1024像素的CLI正演、CSV导出和811 nm波段报告；逐项核对CSV与数组及窗口/波段输出哈希，未运行全库测试。

- 2026-11-20：新增保存仪器窗口谱图脚本并生成双语预览；2项输入拒绝测试、Ruff和PDF碰撞子检查通过，整体图稿审计未通过（旧全局profile对比度失败、SVG不可审计），未作为正式规范图交付。

- 2026-11-20：绘图前接入既有完整来源校验并拒绝负期望计数；已保存算例重生成，4项测试及Ruff通过；图稿正式审计限制未改变。

- 2026-11-20：谱图增加项目样式标记与实际配色，修复色值大小写误标；5测试、双语PDF碰撞检查通过，完整工作站审计未重跑。

- 2026-11-20：CLI新增保存窗口绘图入口，实际生成双语6文件；相关入口6测试、Ruff和格式通过，未重做正演或完整图稿审计。

- 2026-11-20：绘图输出新增源清单、绘图输入和图文件的哈希记录；实际产物回读核对，10测试、Ruff和格式通过，未新正演。

- 2026-11-20：新增选定窗口图的M2只读页面及独立启动入口；HTTP联调成功、非法路径/写入/跨源请求被拒，2项测试和Ruff通过，浏览器视觉未验收。

- 2026-11-23：实际浏览器查看窗口中文谱图并切换英文页，浏览后任务数为0；下载和移动端未测试。

- 2026-11-23：支持启动时登记多个窗口并在页面切换；两个实际窗口HTTP及图片核对通过，2项测试、Ruff通过；未新正演。

- 2026-11-24：收尾多窗口页面语言、选中状态和下载改进的双语记录；此前浏览器验证切换与PNG下载一致，10项相关测试通过，本次Ruff及格式检查通过。

- 2026-11-24：M2窗口页新增双语算例与仪器条件，动力学参数取自已绑定汇总。两窗口四页面实际HTTP验收，10项测试及Ruff检查通过，任务数为0。

- 2026-11-24：新建两个窗口的 2.5 eV 留出比较，58 次单线传播、40 条分数。五温度排序与原窗口一致，31 项测试及 Ruff 通过。

- 2026-11-24：复用保存基底组装两个同窗库，各1080候选。重现旧掩码后逐线核对新轴，两个窗口均缺少912.2967 nm。17项测试和Ruff通过，未运行新检索。

- 2026-11-24：700–900 nm 两线无噪声检索完成，1080候选、20条温度汇总。固定首位3 eV、放开β后1 eV。独立复算、19项测试和Ruff通过。

- 2026-11-24：700–900 nm 九线留出对照完成，1080条配对分数、40条温度汇总。自由组两政策首位由1 eV变为3 eV，2 eV仍接近。独立复算、6项测试与Ruff通过。

- 2026-11-24：分别与同时加入 810.3693、842.4648 nm。单加任一线均使1 eV离开首位；810.3693 nm在两政策四组均以3 eV居首。3240次新拟合独立复算，6项测试和Ruff通过。

- 2026-11-28：完成 700–900 nm 的 2.25、2.75 eV 无噪声留出。加入 810.3693 nm 后两政策四组均选中最近库温度，2.25 eV 截断表自由组的 2／3 eV 分差为 0.597。10,800 条拟合及 400 条排序独立复算，9 项测试与 Ruff 通过。[中文说明](../m2/m2_window_local_holdouts_20261128.zh.md)

- 2026-11-28：完成留出检索的逐窗分差诊断。2.25 eV 截断表三线组中，原两窗合计 +1.223，810.3693 nm 窗 −0.626。独立核对 20 个温度对、84 个窗口，17 项相关测试和 Ruff 通过。[中文说明](../m2/m2_window_local_gap_20261128.zh.md)

- 2026-11-28：M2 窗口启动新增 `--holdout-results`。HTTP 核对仪器匹配、中英文排序和分差、五份下载及零任务；14 项测试与 Ruff 通过。浏览器未打开页面，测试端口已关闭。[中文说明](../m2/m2_instrument_window_20261119.zh.md)

- 2026-11-28：增加保存窗口 PowerShell 入口及显式 `-WithHoldouts` 选项。两种模式从项目外实启，HTTP 及防覆盖检查通过，Windows 停机复测写入 `stopped`。12 项相关测试、PowerShell 解析器与 Ruff 通过。[中文说明](../m2/m2_instrument_window_20261119.zh.md)

- 2026-11-28：新增窗口期望计数到候选检索入口。4% 壁面返回的 700–900 nm 新前向产物完成 1,080 拟合与 10 条温度排序并独立复算。两种评分方式实跑、错窗及两线截断拒绝、9 项相关测试与 Ruff 通过。[中文说明](../m2/m2_window_forward_retrieval_20261128.zh.md)

- 2026-11-28：新增单命令入口，正演前核对库及输出路径。750–850 nm 两次传播、1,080 拟合、10 条排序，独立复核通过。故障注入验证保留正演；10 项测试、Ruff 与格式检查通过。[中文说明](../m2/m2_window_forward_retrieval_20261128.zh.md)

- 2026-11-28：完成固定波段三档像素对照，复用 2048 档，新做 4 次光谱传播、58 次单线计算、2,160 拟合。独立核验了新分数和像素合并，跨波段输入被拒绝，10 项测试及 Ruff 通过。[中文说明](../m2/m2_window_sampling_20261128.zh.md)

- 2026-12-01：完成物理架构审查和均匀介质发射–吸收的小步整改。定向 110 通过；历史 Ridge 独立复现 1 失败、4 通过。明确旧空气波长能量差、实验仪器和许可边界。[审查](../PHYSICS_AUDIT.md) · [实测命令](../VALIDATION.md)

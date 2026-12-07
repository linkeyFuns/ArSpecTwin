# M1 保存会话归档与只读结果找回

阶段115；2026-10-05。[English version](m1_session_archive.en.md)。本步完成会话重启后的结果登记与浏览，不新增物理过程、不重新训练、不重新拟合。这里的“归档”是带来源与哈希的引用清单，不是复制全部数据的独立备份。

## 1. 目的与位置

原平台已能完成模拟任务、学习预测、物理恢复及同观测关联，但新会话的内存列表不会自动保留。本步在统一平台增加第六入口“保存会话与结果”，从允许的目录登记历史文件。用户可以查看旧任务的原始状态、参数、曲线及下载，不必为了找回结果再执行计算。

```mermaid
flowchart LR
    A[已有模拟任务] -->|来源与保存输出核对| D[引用归档清单与JSON快照]
    B[已有学习预测] -->|原任务身份关联| D
    C[已有物理恢复／SI关联] -->|保留固定／触边／失败／空值| D
    S[已停止的历史会话] -->|限定目录扫描| D
    D --> E[独立的新平台会话]
    E --> F[只读目录与观测选择]
    F --> G[选中时核对哈希；显示保存结果]
    G --> H[白名单原文件下载]
```

这条路径不接入模拟器、优化器或模型预测函数。历史任务与本会话的新任务分别管理；旧任务没有重新执行或续算权限。原有五个操作入口保留原行为，计算仍须在相应工作页明确提交。

## 2. 启动与使用

在项目目录运行：

```powershell
./Start-ArSpecTwin-Archive-Platform.ps1
```

就绪后打开 `http://127.0.0.1:8770/`，选择“保存会话与结果”；直接地址是 `http://127.0.0.1:8770/archive/index.zh.html`。启动器使用项目虚拟环境，新建 `reports/m1_archive_platform_session_日期_时间_随机标识/`，不安装依赖、不自动计算。三个服务仍仅绑定本机回环地址；端口冲突时不接管其他进程。退出使用平台已有的本会话正常关闭入口，保留文件。

1. 在“记录类型”中选择模拟、学习、物理恢复或会话；“全部”显示所有登记记录。
2. 选择保存记录。目录状态是登记时快照；此时重新核对该记录的来源、快照及输出，核对失败便清空旧显示，不沿用上一条结果。
3. 有观测记录时，按原始编号选择。物理参数和学习参数保留独立方法名、SI单位、固定项及警告。失败／排除记录不补值。
4. 已保存原生曲线的记录可查看计数和掩码残差。没有曲线的旧记录不临时运行模型生成曲线；可下载其保存静态图。
5. 下载仅允许该记录登记的文件名。中文／English切换在本地重绘；刷新只重新读取已有清单，不扫描新增目录、不重新登记、不启动计算。

单独建立或重新打开引用清单：

```powershell
.venv/Scripts/python.exe -X utf8 -m workflows.session_archive build configs/platform/ar_i_m1_session_archive_v0.1.0.yaml reports/my_saved_archive
.venv/Scripts/python.exe -X utf8 -m workflows.session_archive catalog reports/my_saved_archive
.venv/Scripts/python.exe -X utf8 -m workflows.session_archive serve configs/platform/ar_i_m1_archive_platform_v0.1.0.yaml reports/my_new_session --archive-directory reports/my_saved_archive
```

示例输出目录必须尚不存在；重复运行请指定新目录，不覆盖旧收据。默认启动器在新会话内建立新清单；`--archive-directory`直接重新打开现存清单，不再次调用历史文件适配器。

## 3. 登记规则与安全边界

配置为 [归档配置](../../configs/platform/ar_i_m1_session_archive_v0.1.0.yaml) 和 [平台扩展配置](../../configs/platform/ar_i_m1_archive_platform_v0.1.0.yaml)。相对路径以配置目录为基准，在生成身份与去重前消除`.`／`..`；链接与Windows目录联接另行拒绝，不通过解析链接来绕过来源边界。

| 配置项 | 实际范围 |
|---|---|
| job_roots | 六个明确的仪器任务父目录；扫描一层任务，不扫描requests |
| session_roots | 两个明确的已保存平台会话；只在终态会话内查看已知runs目录 |
| session_search_root | reports下一层，且目录名须具有三个已知平台启动器前缀之一 |
| learning_directories / recovery_directories | 明确列出的独立历史预测／恢复目录 |
| max_entries | 本配置128条；超限报错，不悄悄截断 |

默认并非扫描整个磁盘或任意历史报告。手工创建且名称不符合启动器前缀的会话，需写入新配置的`session_roots`；演示中的first_session／second_session也属于这种情形。活动或未完成任务保留阻断状态，不自动恢复。来源缺失、状态不合法或适配失败保留登记错误，不丢弃记录。

清单包含配置／生产代码来源、每条记录的文件来源、原任务与会话位置、JSON快照哈希、原状态和登记状态；清单自身有内容哈希。重新打开还检查记录种类、规范化身份与绑定配置的允许目录。选择详情／曲线／下载时核对该记录的完整来源账本。目录读取只核对清单与生产来源，明确标注`on_selection_not_catalog`；不是对全部历史文件持续健康监测。

归档页面没有自动轮询，HTTP写请求返回405，非本机同源请求拒绝。未登记编号、下载名和路径拒绝。引用清单依赖原文件和生产代码仍存在且哈希一致；移动项目、删文件或修改冻结代码后不能继续声称来源有效。它不是便携备份、认证签名或防恶意本机用户篡改系统。

## 4. 物理语义没有改变

仍使用原生像素网格，不插值、不重新采样噪声。阶梯图读取保存计数，残差读取保存的`(fit−obs)/sigma`及原掩码；横轴显示nm，接口使用m。空值表示无有效结果，不是零。

`excitation_temperature_K`为激发温度，不是电子温度；`total_upper_column_density_m2`单位为m^-2，历史后缀不表示面积；`intrinsic_gaussian_sigma_m`是标准差，不是FWHM。固定形状方案中的倾斜／背景斜率是给定常数，不是拟合估计。关联学习与物理结果不构成等先验精度排名。

阶段114保存任务仍是4条观测、8个物理槽位：2收敛、2宽度触边、4无噪声源阻断；192行同观测SI关联表不变。行3宽度触及20 pm下界，历史浏览没有扩大边界或重新求解。旧`native-fit.png`仅首条资格观测的静态图，不冒充所选观测图或四观测总览。

## 5. 本步实际执行与证据

成功清单：[v0.1.1归档状态](../../reports/m1_session_archive_20261005_v0.1.1/archive.state.json)。实际登记14条：7模拟、2学习（独立结果与会话run各1）、3物理恢复（独立2、会话run1）、2已停止会话。9条completed、1条failed_preparation、1条completed_with_failures、1条paired、2条stopped，全部通过登记时来源核对。

同一份清单实际用于两个新建平台会话，第一正常关闭后启动第二；两次目录内容一致，第二未再次调用适配器。实际页面检查包括类型筛选、保存记录／原始观测选择、失败错误展开、语言切换、学习参数与模拟图。第二会话仍显示同一行3的48个参数及保存计数／残差。两个会话各1035条平台来源绑定，三个本会话服务线程均正常关闭。

运行时监测42个相关函数别名（含缓存后端入口）。归档建立、重开和浏览均无NPZ数组解码；无新模拟、噪声、训练、模型预测、拟合或自动续算。原平台启动时每次有399次既有观测库存NPZ读取，这是旧工作台加载，不是零数组读取启动；真值／期望计数等禁止路径未触发。各会话新预测与恢复runs目录为空。

54项限定Python测试通过（13项新增、41项已有，29.17 s），16项Node前端测试通过；Ruff六文件、严格Mypy五源文件、CLI帮助和PowerShell语法检查通过。实际HTTP核对目录／四详情／三曲线和五文件下载，共13个成功读取及4个拒绝请求；参数、曲线和下载哈希与保存文件一致，归档未变。没有声称全仓库测试、GUI下载点击或正式启动脚本单独执行。

首次v0.1.0清单因Windows相对路径未规范化而无法重新打开，失败收据和原生产代码字节快照保留；先加入失败回归测试，再修复路径身份，使用新的v0.1.1目录。旧清单未重签，其原生产代码绑定已不匹配当前代码，不作为工作交付。该失败未启动平台、未解码数组、未执行科学计算。

- [运行与重启收据](../../reports/m1_session_archive_evidence_20261005_v0.1.1/execution-receipt.json)
- [软件检查](../../reports/m1_session_archive_evidence_20261005_v0.1.1/software-checks.json)
- [页面观察](../../reports/m1_session_archive_evidence_20261005_v0.1.1/ui-observations.json) / [HTTP导出](../../reports/m1_session_archive_evidence_20261005_v0.1.1/http-exports.json)
- [失败保留说明](../../reports/m1_session_archive_evidence_20261005_v0.1.1/retained-failure.json)
- [第一会话中文截图](../../reports/m1_session_archive_evidence_20261005_v0.1.1/archive-first.zh.jpg) / [第二会话英文截图](../../reports/m1_session_archive_evidence_20261005_v0.1.1/archive-second.en.jpg)

## 6. 总体进度与下一步

模拟→保存任务→学习预测／物理恢复→同观测关联→关闭后只读找回的开发链路已接通。本步解决操作连续性，不增加物理准确性证据，不把目录归档计作新的科学样本。

下一步回到模拟研究主线：针对保存恢复中的本征宽度触边，建设独立、有预算的可辨识性诊断，区分仪器分辨率限制与响应／背景耦合，给出可解释的对照谱图。不扩大原冻结边界、不继续增加同类平台页面，不把一次收敛判为准确恢复。

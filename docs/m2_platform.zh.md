# M2 本地模拟页面

[English](m2_platform.en.md) · [正演模型与配置](m2_simulation_demo.zh.md)

M2现在可以在浏览器中设置参数、显式运行、查看状态、预览谱图和下载数组。页面调用已有D正演命令，不另写物理模型，也不调用旧M1学习模型来代替CR布居。

## 启动和操作

在项目根目录运行：

```powershell
.\Start-ArSpecTwin-M2-Platform.ps1
```

脚本使用已准备的`.venv-engineering-20261023`，不安装依赖、不自动打开浏览器。就绪后访问`http://127.0.0.1:8780/m2/index.zh.html`；英文页面为`/m2/index.en.html`，页面也可切换语言。只绑定本机回环地址，端口已占用则明确失败，不接管其他进程。

1. 选择Te=1/2/3/4/5 eV，填写ne、两个β、阈值政策和噪声种子。ne范围为1e15–1e17 m^-3，β为0–1。
2. 曝光填写1至8个正秒数，用英文逗号分隔，例如`0.02, 0.2`。
3. 点击“运行模拟”。任务先queued再running；运行期间禁用提交，完成后可再次编辑。
4. 在任务列表选择本次会话中的任务。完成任务显示实际参数、每帧峰值/饱和数、谱图和下载链接；失败任务保留原因，不提供成功结果链接。

打开、刷新、切换语言、查看结果和下载都不执行正演。仅运行中的任务每1.5秒读取一次状态，结束后停止轮询。提交响应不确定时不自动重试；先点击刷新，检查是否已经建立任务。关闭启动终端结束服务，运行中的计算会等待完成，产物保留。

![实际中文页面](../reports/m2_platform_ui_evidence_20261024_v0.1.0/form.zh.png)

![完成状态与预览](../reports/m2_platform_ui_evidence_20261024_v0.1.0/results.zh.png)

## 数据和计算

每次启动建立新的`reports/m2_platform_session_日期时间_随机标识/`。任务位于`m2-simulation/job-标识/`：`config.json`保存提交参数，`job.state.json`保存状态，`run.log`保存原命令输出，`result/`保存完整D产物。当前任务列表只读取本次进程的任务；重启不会自动恢复旧任务列表或续算，已有目录和报告仍保留。

后台一次只接受一个M2任务，通过当前Python解释器启动`workflows.run_m2_simulation_demo`子进程；没有shell命令拼接。结果配置必须等于提交配置，manifest、来源、完整文件清单与hash校验通过后才发布下载。下载仅开放11个固定产物，不接受任意文件路径。POST沿用本地Host/Origin、同站请求和会话能力校验，正文限16384字节；归档扩展模式还使用原平台互斥锁和忙碌/停止规则。

用户能调整的物理范围、固定的650–1100 nm通用仪器、8192像素、15态和29支线含义见[模拟说明](m2_simulation_demo.zh.md)。曝光改变的是同一稳定源的计数和噪声。本页面没有实验校准或反演唯一性声明。

## 已验证的运行

浏览器实际编辑ne为2e16 m^-3、曝光为0.02/0.2 s，切换英文后显式提交一次，随后在中英文查看完成结果。Te=3 eV、β=0.01/0.1、clipped_table、种子20261024，正演9.263931秒，1次CR、1次完整传播、2帧噪声。期望峰值834.2852/8342.8522 counts，ADC峰值846/8348，均无饱和。实际产物位于`reports/m2_platform_ui_20261024_v0.1.1/m2-simulation/job-5591806c90634336/result/`。

27项相关测试覆盖非法配置不建任务、单任务忙碌、失败不重试、配置/结果一致性、结果篡改和路径拒绝、本地同源/能力保护、停止状态和其他平台POST互斥；Ruff/格式、4个新增模块mypy与PowerShell语法检查通过。实际HTTP下载11个文件逐字节比对，浏览与下载不新增任务。证据见[verification.json](../reports/m2_platform_ui_evidence_20261024_v0.1.0/verification.json)和[本轮计划](../tasks/engineering_audit_20261023.md)。未运行全库、CI、安装测试或移动端浏览器。

## 统一归档入口的当前限制

现已提供[新的统一兼容入口](m2_archive_compatibility.zh.md)：`Start-ArSpecTwin-M2-Unified.ps1`。
该入口已实际启动并检查首页/M2/诊断下载，使用原SHA一致的历史快照及新版本清单；下述阻塞仍适用于旧`-WithArchive`命令，旧入口没有改写。

2026-10-24补充：已找到并独立保存旧CLI的逐字节副本，两前置清单1307条来源记录/33输出核验完成。F2b尚未接通；[限定来源位置兼容草案](m2_archive_compatibility_draft.zh.md)待确认后落实，原校验保持。

可选命令`Start-ArSpecTwin-M2-Platform.ps1 -WithArchive`尝试把M2挂到原归档平台同一hub，首页追加M2导航；旧M1/归档源码和启动脚本均保留。当前真实启动受旧来源绑定阻断：`m1_joint_diagnostics_20261005_v0.1.0`记录的`native_comparison_input`指向历史版`src/arspectwin/cli.py`，expected SHA以`af35a879`开头，当前SHA以`c608a9ad`开头。尚未证明并迁移这条绑定，不能将该模式报告为可用。

默认8780页面使用独立M2会话及自身来源校验，不加载依赖旧CLI的M1归档；这没有关闭或放宽旧平台校验。旧统一入口的端到端联动与版本化绑定迁移留作后续工作，本轮不重写旧清单、不回退CLI、不重算旧科研结果。

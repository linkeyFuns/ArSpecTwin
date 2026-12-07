# 非整数温度网页正演

[English](configured_web.en.md)

本入口把已验证的单条件正演接到本地研究平台。用户选择温度、电子密度、两个共振逃逸因子和阈值政策，显式提交后查看任务状态、配置、求解诊断、光谱和11项注册下载。浏览页面不会自动计算，失败保留记录且不自动重试。

## 使用

从项目根目录运行以下PowerShell命令；会话目录须为尚不存在的新目录。原Research-Demo启动脚本仍调用保存结果版，本次通过新模块启动可计算版本。

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.serve_m2_configured reports/m2_archive_compatibility_20261024_v0.1.0 reports/configured_session_NEW
```

启动后访问Hub地址下的`/configured/index.zh.html`，英文页为`/configured/index.en.html`。Hub默认端口8770，以实际启动状态为准。其他已有页面沿用原路径。

| 输入 | 沿用的计算域 |
|---|---|
| Te | 2.25、2.5、2.75 eV，精确保存速率，无温度插值 |
| ne | 1e15–1e17 m⁻³ |
| β1s4、β1s2 | 0–1，外部指定 |
| 阈值政策 | zero_onset / clipped_table |

通用仪器固定为650–1100 nm、8192像素、0.1 s；图是确定性期望计数。每次新条件调用既有`run_m2_noninteger_node`，完成139过程CR和仪器正演，不重新平均碰撞截面。仅支持约化条件模型，不从页面宣称参数唯一可恢复或实测精度。

## 实现与追溯

`m2_configured_jobs.py`保留独立请求/清单合同，复用原队列的目录状态、单工作线程、下载白名单和关闭机制。`m2_configured_runtime.py`只在新命名空间转接到已有Host/Origin/capability、忙碌、停止和JSON大小保护；旧整数温度API不由新队列接管。提交配置、计算产物和来源均核验身份后才可展示/下载。新运行时继承现有保存结果平台，并复用其已核验节点，未新增物理求解器。

会话中任务写入`configured-jobs/job-*/`；`config.json`、`job.state.json`、`run.log`及`result/`保留。本次不实现重启后的任务目录导入；文件保留不等于任务列表自动恢复。

## 验证与范围

29项定向测试通过（25.29秒），覆盖软件夹具队列、真实loopback HTTP和既有M2路由回归；Ruff五文件、mypy四实现文件通过。真实来源接纳308项绑定；HTTP提交Te2.5、ne2e16、β(0.02,0.1)、zero_onset，9组数组与既有PN同条件结果逐元素相等，11项下载逐字节一致，45项旧输入/源码身份不变。实际峰值1588.7738993067 counts/pixel。

本地验收服务使用相同新处理器和真实科学队列，但没有启动完整继承平台的三个服务。完整新运行时启动、全库、CI和安装态尚未验证；旧启动脚本不据此声称已更新。浏览器交互结果以[执行凭据](../../reports/m2_configured_web_evidence_20261028_v0.1.0/browser.json)为准；验收后关闭测试服务。无新质量门槛、无commit/push。

浏览器额外实算：英文表单设置Te2.25、ne2e16、β(0.02,0.1)、clipped_table并提交，完成且显示峰值656.5949760504；139过程，11项下载链接。合计两条件、2CR/2正演/0新平均。

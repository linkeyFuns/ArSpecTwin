# 同一保存模拟任务的物理恢复与学习结果关联

阶段113，2026-10-05。English version: [English guide](m1_native_recovery_bridge.en.md)。

## 这一步接通了什么

阶段111／112已经能对保存任务调用最新六个冻结特征模型。本阶段增加独立的物理恢复
适配器：从同一个完成的仪器任务复制原生观测，提交既有的无真值恢复模块，然后与
已保存的学习结果建立严格的一一对应。不新增物理过程，不改参数优化算法或学习权重。

```text
保存任务的原生计数、σ、掩码、曝光、像素网格
              │ 原任务不修改；绑定来源哈希
       ┌──────┴─────────────────┐
       │                        │
冻结特征 → 六个冻结模型       原生观测包 → 显式一次物理恢复
       │                        │ joint_shapes / fixed_shapes
       └──────────┬─────────────┘
            观测身份与内容指纹核对
                   │
         保存的SI参数／状态并排导出
```

新入口为命令行和包API。**物理恢复尚未加入平台按钮**；下一阶段才接入同一页面。
页面仍采用阶段112的权限、单批次与退出逻辑，新启动器只增加完成状态提示修正。

## 数据与物理边界

支持三个已冻结的名义仪器配置：200–1100 nm的4096／2048像素配置，以及650–950 nm
的8192像素配置。原全波段8192像素参考任务不兼容，不能自动借用旧模型。
此次拟合窗口继承预设的650–950 nm；这不等于所有OES波段或所有氩谱线均已建立模型。

观测包仅包含六种数组：`pixel_centers_m`、`pixel_edges_m`、`observed_counts`、
`sigma_counts`、`usable_mask`、`exposure_s`。计数按原值复制，不插值、不扣背景、不填零、
不重复曝光归一化。每条曝光从已保存且核对了编号的工况记录取值。
不把模拟真值、保存的期望光谱、学习预测或旧拟合结果作为数值输入。
来源文件可以包含这些字段并接受文件哈希核对；这不表示它们被解码为拟合输入。

| 参数 | 公共SI单位 | 解释与限制 |
|---|---|---|
| excitation_temperature_K | K | 激发温度，不是电子温度 |
| total_upper_column_density_m2 | m^-2 | 有效上能级柱密度尺度；历史名称末尾m2不是面积单位 |
| intrinsic_gaussian_sigma_m | m | 本征高斯宽度；不是单凭此值即可确定的气体温度 |
| source_background_amplitude_W_m2_sr_m | W m^-2 sr^-1 m^-1 | 源连续背景幅度 |
| response_tilt_fraction | 1 | 声明模型中的仪器响应形状参数 |
| background_slope_fraction | 1 | 声明模型中的背景形状参数 |

物理恢复继承原预设的边界和三个分数起点0.25／0.5／0.75。前四个正参数在对数坐标内
生成起点；后两项在有符号线性坐标内生成。`joint_shapes`拟合六项；`fixed_shapes`
拟合前四项，后两项固定为0和0.05，并在导出中标明`is_fixed`。
没有根据当前观测、真值或学习结果调节初值、边界、窗口或容差。

无噪声对照保留为`blocked / excluded_noise_off`，每个拟合分支仍有对应的
`source_blocked`输出槽。源失败记录也保留阻断原因；其他无效曝光、掩码或数值问题由
原恢复模块报告，不能通过删除记录使结果看起来成功。
因此`completed_with_failures`可能包含主动保留的无噪声阻断槽，要阅读逐槽状态。

## 操作方法

以下路径均相对项目根目录。输出目录必须是尚不存在、与来源独立的新目录。

```powershell
# 1. 只冻结观测与任务：不正演、不拟合。
.venv/Scripts/python.exe -X utf8 -m workflows.recover_native_job prepare configs/infer/ar_i_m1_native_recovery_bridge_v0.1.0.yaml reports/pre_experiment_ar_i_m1_instrument_sampling4096_jobs_v0.1.0/web-cb6df3e78fe865ecf9cf reports/my_native_recovery

# 2. 明确执行一次物理恢复。
.venv/Scripts/python.exe -X utf8 -m workflows.recover_native_job run reports/my_native_recovery

# 3. 只读状态与哈希，不重放拟合或正演。
.venv/Scripts/python.exe -X utf8 -m workflows.recover_native_job status reports/my_native_recovery

# 4. 与已保存的学习结果关联，不重新评估模型。
.venv/Scripts/python.exe -X utf8 -m workflows.recover_native_job compare reports/my_native_recovery reports/m1_native_job_bridge_20261005_v0.1.0 reports/my_native_pairing
```

包接口：`NativeRecoveryBridge.prepare()`、`run_recovery_bridge()`、
`inspect_recovery_bridge()`、`export_native_pairing()`。
`prepare`构建冻结学习库存以做来源／仪器入场检查，但不评估模型。
`status`与`compare`不构建预测器，也不调用拟合或光谱重放。
任务与外层桥接都有独占执行声明；已经执行、失败或被其他调用者认领的任务不能自动重试。
失败后应检查保存记录，有必要时明确创建新目录，而不是覆写旧结果。

运行物理恢复确实需要计算：既有快速后端的四个连续背景CPU角点，加上每种有效曝光的
预设CPU探针。成功构建后的预算在执行前保存；构建中异常时可能无法精确计数，原状态
通过`cpu_count_complete`明确标记，不能把未知次数报成零。
后端沿用相对L2不超过1e-3、活跃信号最大相对差不超过7e-3的入场容差。
这些有限探针不证明连续参数域内的全域一致性，更不证明参数可辨识性。

新状态提示平台启动器：`./Start-ArSpecTwin-Native-Platform-v0.1.1.ps1`，沿用8770／8771／
8772三个端口和原四入口。完成批次返回后更新顶部提示、取消剩余轮询，并同步中英文。
旧启动器和阶段112源码保留原样。新旧入口不能同时占用同一组端口。

## 如何核实是同一条观测

学习端编号含冒号，物理包编号不能含冒号。桥接清单保存原编号、物理安全编号、来源任务、
行号、工况编号、曝光和一一对应关系，不能按参数相近程度或工况名称猜测匹配。
内容指纹以规范小端字节绑定计数、标准差、布尔掩码、曝光、中心和边界，同时绑定
名义仪器哈希、波长介质与计数定义。复制后的物理包重新核对该指纹。
关联导出还要求学习清单绑定同一原生NPZ的相同哈希，并核对来源行元数据和完整模型／分支库存。

输出包含`native-recovery.inputs.json`、不可变观测包、先验请求、一次恢复任务、
`paired-parameters.json`、`paired-parameters-SI.csv`与双语报告。来源、输出发生哈希漂移
即拒绝读取或关联。学习范围警告、非物理估计、边界解、多起点不一致、空值与错误不被裁剪或隐去。

这只是同观测的结果关联，不是等先验性能排名：学习模型使用冻结训练分布，物理方法使用
声明边界，固定形状分支另有常量约束。结果差异不能直接叫“谁更准确”。本阶段不计算
真值误差、参数后验、置信区间或实验精度，不由优化收敛推断六参数可靠恢复。

## 本次执行证据

实际处理原4096像素任务`web-cb6df3e78fe865ecf9cf`：4条观测全部保留，2条带噪声观测
进入两个恢复分支；每条使用1365个原生拟合像素。共8个分支槽：2个`converged`、
2个`boundary_limited`、4个无噪声对照`source_blocked`。两条边界解均为本征宽度触及
声明下界20 pm；未扩大边界或重跑。未报告多起点不一致，不代表参数可辨识。

| 原生行号 | 分支 | 状态 | 激发温度 / K | 高斯σ / pm |
|---:|---|---|---:|---:|
| 1 | joint_shapes | converged | 16037.84 | 21.7566 |
| 1 | fixed_shapes | converged | 16467.08 | 21.7000 |
| 3 | joint_shapes | boundary_limited | 16339.93 | 20.0000 |
| 3 | fixed_shapes | boundary_limited | 16993.20 | 20.0000 |

以上为保存的估计，不是真值或准确性结论。完整六参数、χ²、各起点及失败槽在结果文件中。

![首条可拟合观测的原生计数与加权残差](../../reports/m1_native_recovery_bridge_20261005_v0.1.1/recovery/task/native-fit.png)

继承的上图只展示第一条可拟合观测（原任务行1），不是4条观测的总览。上部为观测与两个
分支拟合，下部为掩码内`(fit−obs)/σ`；全部观测槽保存在CSV／JSON／NPZ。

实际执行16次完整CPU传播：4个连续背景角点加2种曝光各6个预设探针；4个拟合槽共12次
优化。计数完整，无新增噪声、训练、学习评估或模拟任务。12个探针全部通过继承容差；
最大相对L2为7.434e-5，活跃信号最大相对差为7.227e-4。准备、只读状态、关联导出与平台
启动／浏览均无CPU传播或优化。与阶段111保存预测关联产生24个学习槽、8个物理槽、
192行SI参数，不重评估模型。恢复626条、关联696条、状态平台1012条来源绑定。
全过程323.908 s包含哈希、作图、导出与平台检查，不作性能基准。

48项针对性Python测试（32.01 s）、9项Node DOM测试通过；9文件Ruff、6源码严格Mypy、
CLI帮助与新启动器PowerShell语法检查通过。实际HTTP核对新版JS及7个只读路由，三个
服务正常退出。DOM测试覆盖旧忙状态滞后、完成提示与语言更新；没有重测真实GUI确认
对话框，没有声称新启动器单独启动验收或全仓库测试通过。阶段112的GUI限制不追溯消除。

首次真实准备发现来源记录额外`label`不符合观测包严格契约，发生在CPU／优化之前；
修正为仅向观测包传递声明字段，完整来源说明仍保留。失败目录
`reports/m1_native_recovery_bridge_20261005_v0.1.0`和原回执
`execution-receipt-before-packet-contract-fix.json`保留，成功任务另存新目录，未覆写失败结果。

最终任务目录：
`reports/m1_native_recovery_bridge_20261005_v0.1.1`；证据目录：
`reports/m1_native_recovery_bridge_evidence_20261005_v0.1.0`。

下一步：把本阶段的显式准备／执行、逐观测身份、双分支状态、SI结果与残差图接入平台页面，
继续复用已保存学习结果，不扩充模型或另造模拟样本。

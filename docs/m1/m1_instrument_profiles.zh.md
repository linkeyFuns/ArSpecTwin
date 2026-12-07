# M1 模拟仪器配置选择与独立任务

日期：2026-10-04。对应执行日志第 78 步。

本步把模拟仪器从固定演示配置扩展为可选择的配置。新增独立任务后端，复用既有 CPU
原子发射、仪器卷积、像素积分与探测器抽样函数；不改动原来的科学结果，也不重新训练模型。
这是仪器参数化的软件能力，不是新的原子数据库或实验标定。

## 1. 可选择的配置

| 配置 | 空气波长范围 / nm | 像素数 | 单像素宽 / nm | 假设高斯 ILSF FWHM / nm |
|---|---:|---:|---:|---:|
| 来源绑定基准 | 200–1100 | 8192 | 0.10986328125 | 0.10 |
| sampling-4096 | 200–1100 | 4096 | 0.2197265625 | 0.10 |
| resolution-2048 | 200–1100 | 2048 | 0.439453125 | 0.25 |
| narrow-8192 | 650–950 | 8192 | 0.03662109375 | 0.10 |

三个新增入口均显式声明 `simulation_assumption_only: true`。前两种采用项目已有仪器配置；
窄波段配置仅改变原 8192 像素模型的探测器边界，其响应、ILSF、曝光和电子学参数保持原假设。
曲线仍覆盖整个探测器区间，不启用端点外推。表中的 ILSF 与像素宽不是同一个物理量，
不能把像素宽直接当作光学分辨率，也不能把名义 ILSF 当成实际测得的谱线宽度。

探测器覆盖区间不等于完整的等离子体发射谱库。本步仍使用已有、来源绑定的选定 Ar I M1
谱线及六参数源模型；页面总览显示 650–950 nm，局部显示 749.5–752.5 nm。
激发温度不是电子温度；有效上能级柱密度尺度不是总气体密度；本征高斯宽度不自动等于气体温度。

## 2. 软件组织与隔离

```mermaid
flowchart TB
    E[本机工作台 / 仪器选择] --> R[来源绑定基准]
    E --> P[受控仪器配置入口]
    P --> J[新的仪器任务后端]
    R --> O[原任务后端 / 原模型与结果库]
    J --> C[既有 CPU 正演与探测器函数]
    O --> C
    J --> S[按仪器隔离的请求 / 状态 / NPZ / 双语报告]
    L[全入口共享一个锁与一个 CPU 执行器] --- J
    L --- O
```

新增核心接口位于 `src/arspectwin/simulate/m1_instrument_job.py`：

- `submit_instrument_job`：冻结请求、配置及来源哈希，建立 queued 状态，不生成光谱。
- `run_instrument_job`：独占执行一次，依次保存 running 与 completed/failed 状态。
- `inspect_instrument_job`：只读检查请求重放、状态拓扑及产物索引。
- `validate_instrument_job`：只读重放像素坐标、仪器元数据、计数 QC 与产物哈希，不重新抽样或拟合。

新任务明确采用 `m1_instrument_profile_cpu` 后端，不能冒充原来的固定仪器任务。
来源清单同时保留原演示仪器记录和独立的 `instrument_override` 记录，二者含义不混淆。
原子数据的来源、版本、访问日期和哈希继承原冻结快照；本步没有引入新的外部物理数据。
波长在核心数组和公开仪器元数据中均为 m；YAML 中的 `_nm` 字段在加载时转换为 SI。

三个仪器的目录互不重叠：

| 入口路径 | 保存目录 |
|---|---|
| `/instruments/sampling-4096/` | `reports/pre_experiment_ar_i_m1_instrument_sampling4096_jobs_v0.1.0` |
| `/instruments/resolution-2048/` | `reports/pre_experiment_ar_i_m1_instrument_resolution2048_jobs_v0.1.0` |
| `/instruments/narrow-8192/` | `reports/pre_experiment_ar_i_m1_instrument_narrow8192_jobs_v0.1.0` |

浏览器只选择服务端声明的配置，不提交任意文件路径。切换会清空当前草稿和任务选择，不转移任务，
也不停止正在执行的任务。全部入口保留原有精确回环 Host、同源令牌、CSP 和请求长度限制。
历史任务不会自动重跑，失败及完整性检查失败的目录仍列出；任务执行完成和工况 QC 是否通过分别记录。

## 3. 当前功能边界

原入口继续支持保存模型预测、批次汇总、单参数扫描、窗口统计、分量分解、线宽诊断和四轴对照。
新入口支持单工况与批次 CPU 模拟、原生像素光谱、计数 NPZ、状态记录及中英文报告。
暂未将扫描诊断、分量分解和线宽侧车接到新任务后端；这些提交被明确拒绝，不生成半兼容侧车。
新仪器不得借用原结果库与模型注册表，避免把改变像素坐标后的谱误送入旧模型。
批次可以保存多工况光谱，但新入口尚不产生原后端的批次偏差汇总。

## 4. 使用方法

在仓库目录执行：

```powershell
./Start-ArSpecTwin.ps1
```

启动配置已切换到 `configs/simulate/ar_i_m1_preparation_v0.1.1.yaml`。
打开 `http://127.0.0.1:8769/index.zh.html`，在“模拟仪器配置”中选择配置，再提交工况。
首次生成后可直接选择历史任务查看光谱；改变显示波段或语言不触发新的 CPU 模拟。
`./Start-ArSpecTwin.ps1 -CheckOnly` 只读检查现存文件、配置与仪器入口。

命令行也提供独立接口：

```text
arspec simulate submit-m1-instrument-job REQUEST OUTPUT_DIRECTORY
arspec simulate run-m1-instrument-job OUTPUT_DIRECTORY
arspec simulate validate-m1-instrument-job OUTPUT_DIRECTORY
```

请求在旧 operating_sweep 结构外增加 `backend: m1_instrument_profile_cpu`、`profile_id` 和
`instrument_config`；真实仪器和实验数据仍使用原有标定/实验接口，不经由模拟假设入口冒充输入。

## 5. 本次实际运行与结果

三种新仪器各通过页面提交一项任务，保留固定基准和曝光 ×1.25 的请求工况。
每工况保留一条理想观测及一条新的含噪观测。它们使用相同的来源绑定 control 和已有精细源网格，
不是把旧 8192 像素数组插值为新仪器光谱。

| 配置 | 任务 ID |
|---|---|
| sampling-4096 | `web-cb6df3e78fe865ecf9cf` |
| resolution-2048 | `web-11fc9ad8e87b469fb52b` |
| narrow-8192 | `web-2ac684169f600228ac3f` |

实际汇总及科学绘图保存在 `reports/m1_instrument_profiles_20261004_v0.1.0`。
该汇总读取明确选择的三个任务和已保存的原基准，不生成新光谱、噪声或模型。
绘图使用理想计数 ÷ 曝光 ÷ 原生像素宽，纵轴为 counts·s⁻¹·nm⁻¹，包含已有背景与暗计数。
它连接相邻原像素，不插值、不拟合、不按峰值归一化；图中差异不能解释为不同等离子体的亮度变化。

数值证据、实际测试数量和下一步见同步的 `progress.md` 与汇总 manifest。

实际三组均完成、6 个工况 QC 为 ready、12 条观测为 sampled。粗细网格差异最大值分别为
2.26093×10⁻⁴、3.72623×10⁻⁵、5.69676×10⁻⁴，均低于 10⁻³ 门槛。8192→4096 像素求和
关系的相对 L2 差异为 1.78196×10⁻¹⁶（门槛 10⁻¹⁰）；扣除暗计数后的曝光线性相对差异
不超过 1.87718×10⁻¹⁶（门槛 10⁻¹²）。这些是既定假设下的数值关系，不是实验误差估计。
120 项相关测试通过，其中新增接口测试 14 项。准备清单有 9 项 ready 检查及 338 条来源绑定。
上一阶段 wheel 保留为历史快照，未重打包本步接口；当前入口使用本仓库源码环境。

![相同谱源下的原生像素仪器对照](../../reports/m1_instrument_profiles_20261004_v0.1.0/instrument-sampling-detail.png)

![窄波段中文工作台实际输出](../../reports/m1_instrument_profiles_20261004_v0.1.0/workbench-narrow-detail.zh.jpg)

## 6. 下一步

先将单参数扫描与谱线窗口统计接入新仪器任务，不重做历史四轴检查。
用原生像素、曝光单位和一致的窗口定义，评估采样密度与 ILSF 对谱线可提取性的影响；
再按仪器域接入分量分解和数据集构建，最后处理模型的域兼容性。

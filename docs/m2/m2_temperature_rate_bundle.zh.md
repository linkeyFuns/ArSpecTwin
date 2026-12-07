# Te＝2、4eV来源速率包：T2阶段交付

2026-10-22。[English](m2_temperature_rate_bundle.en.md)。
[总计划](../../tasks/plan.md) · [任务状态](../../tasks/todo.md)。

## 本步完成与未完成

已完成Te＝2、4eV的Maxwellian系数包及按确切温度/阈值策略读取的接口。正式运行
5.613311秒，160次新增积分＋28条旧基态系数精确复用，形成188组正逆系数记录。
本包不含新CR布居或光谱；432组新布居是下一片T3的任务，1080组温度库尚未生成。

| 家族 | 来源/处理 | 系数记录数 | 新截面积分数 |
|---|---|---:|---:|
| ground | 冻结Puech fine系数，Te2/4各14条 | 28 | 0 |
| stepwise | 34条可用NGFSRDW4s→4p，两Te、两onset | 136 | 136 |
| mixing | 6条NGFSRDW4s状态对，两Te、两onset | 24 | 24 |
| 合计 | 每条记录同时保存正向和逆向系数 | 188 | 160 |

ground系数在两onset选择间共享，不重复存成56条。保存逆系数不是新的截面积分；
也没有乘ne，所有k均为m³/s。后续CR装配时再乘ne一次。

## 物理关系与来源纪律

沿用原积分器计算

\[
k_{ij}(T_e)=\int_{E_{\rm th}}^{E_{\max}}\sigma_{ij}(E)
\sqrt{2eE/m_e}\,P_M(E;T_e)\,dE,
\quad k_{ji}=k_{ij}(g_i/g_j)\exp[(E_j-E_i)/T_e].
\]

Te以eV表示，E是电子能量，不是平均电子能量或E/N。逆系数使用NIST原子能差，
不把名义截面阈值当作精确能差。Maxwellian详细平衡给出推导系数，不是独立实测。

基态数值取自[已有速率表](../../reports/m2_electron_reference_20261021_v0.1.0/reference-rates.json)，
读取4001点PDF的fine结果，不重新积分、不取邻近温度、不插值。原28行诊断字典
同时保存，并与父表逐项相同。2001/4001点差异仍只是原数值诊断。

新积分来源保持[逐级来源清单](../../data/manifests/ar_i_ngfsrdw_stage157_v0.1.0.yaml)与
[混合来源清单](../../data/manifests/ar_i_4s_mixing_stage158_v0.1.0.yaml)。读取前验证它们、
七份原始文件和原子快照属于冻结基准的确切字节；不仅检查路径或相同snapshot ID。
过程ID、上下态、原子能差、名义阈值及原始文件SHA可在产物中追溯。

逐级覆盖仍为34/40：5条缺阈值起始区间、1条未列出，不补零、不外推。
六条4s混合均保留；1s3→1s2的5eV重复行冲突显式keep_first，原始字节不改，
默认解析器的reject策略不变。两阈值处理仍是明确假设，不是源数据纠正：

- `zero_onset`：阈值处置零，连接首个严格高于阈值的原始点。
- `clipped_table`：只在阈值以上积分原插值，保留其右极限。

未提升默认或人工审查状态；来源仍unreviewed，商用与重分发许可均未取得。

## 本次实际数值

最大数值积分误差估计/k为3.750509×10⁻¹⁴，最大未覆盖Maxwellian概率
4.218541×10⁻⁴³。前者是缩放核的求积诊断，后者不约束未知截面尾部的速率误差；
不能据此宣称模型具有10⁻¹⁴物理精度。使用直接指数公式独立核对逆系数，最大
相对差8.437695×10⁻¹⁵，和原log域详细平衡实现一致。

两种onset处理的最大正向k对照如下：

| Te/eV | 家族/状态对 | zero_onset/m³·s⁻¹ | clipped_table/m³·s⁻¹ | clipped/zero−1 |
|---:|---|---:|---:|---:|
| 2 | stepwise，1s2→2p2 | 2.324430×10⁻¹³ | 5.008821×10⁻¹³ | 115.486% |
| 2 | mixing，1s5→1s4 | 7.123131×10⁻¹³ | 1.249320×10⁻¹² | 75.389% |
| 4 | stepwise，1s2→2p2 | 3.204347×10⁻¹³ | 4.708543×10⁻¹³ | 46.942% |
| 4 | mixing，1s5→1s4 | 3.442114×10⁻¹³ | 5.467746×10⁻¹³ | 58.849% |

这是系数对假设处理的敏感性，不是布居或线比变化，也不是物理误差界。两个Te下
都应保留两臂进入T3，不根据系数变化直接推断最终光谱。

## 软件接口与拒绝行为

新增数值模块`src/arspectwin/kinetics/temperature_rate_bundle.py`：

- `PairedRate`：冻结的类型记录，显式家族、Te、onset、上下态、g、能差和正逆k。
- `reuse_ground_rates`：精确读取可用Te，校验单位、模型、覆盖与正值；不认证裸字典的来源。
- `average_excited_rate`：核对完整状态映射，调用原NGFSRDW积分器，再推导逆系数。
- `select_rate_records`：检查14/34/6库存、唯一性、能差/权重、来源类别与详细平衡，
  返回既有ground/stepwise/mixing装配器可直接使用的类型记录。

新增工作流`workflows/build_m2_temperature_rates.py`负责实际来源绑定、输出和读取。
源内核不依赖workflow；没有修改原积分器、装配器、既有结果或默认入口。

正式生成命令（项目根目录，已实际运行、退出码0）：

```powershell
.\.venv\Scripts\python.exe -B -X utf8 -m workflows.build_m2_temperature_rates reports/m2_temperature_rates_20261022_v0.1.0
```

后续CR消费接口：

```python
from pathlib import Path
from workflows.build_m2_temperature_rates import load_selection

selection = load_selection(
    Path("reports/m2_temperature_rates_20261022_v0.1.0"),
    Path("reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml"),
    electron_temperature_eV=2.0,
    onset_policy="zero_onset",
)
# selection.ground / selection.stepwise / selection.mixing：14 / 34 / 6
# 它们仍是m³/s系数，不是ne·k或布居。
```

正式产物的Te2/4×两onset四种读取均已执行，均返回14/34/6；不重做积分。
错误单位、缺行、重复过程、未知/缺失Te、逆系数不一致、权重错配、onset混用、
来源变更和输出库存篡改都会拒绝。仅允许新增目录；已有目录或冻结结果子目录拒绝。
`inspect`只检查字节与库存；`load_selection`还做数值和原始fine基态系数复核。

裸的数值函数不等于来源审查。正式使用应通过`load_selection`，不能绕过其来源
验证将任意构造的记录称为有来源结果。哈希用于一致性核查，不是外部认证签名。

## 产物与验证证据

目录：`reports/m2_temperature_rates_20261022_v0.1.0`。8个输出＋1清单，117条来源绑定：

- `rates.json`：188组正逆k、28原ground诊断行、160新诊断及原始过程来源。
- `rate-coefficients.csv`、`rate-diagnostics.csv`：可直接检查的系数和积分诊断。
- `coverage.csv`：46对状态库存；`source-conflicts.json`：重复值选择证据。
- `request.snapshot.json`、中英结果索引及`temperature-rates.manifest.json`。

实际执行目录均为项目根目录；测试、命令和退出码详见
[本步执行凭据](../../reports/m2_temperature_rates_evidence_20261022_v0.1.0/execution-receipt.json)。
31项新增测试先观察缺功能失败，再逐片通过；包含有限线性截面的独立闭式积分。
最终142项相关测试通过（36.37秒），4文件Ruff/格式、2生产源严格mypy通过。
项目级mypy检查312源通过。审查按五轴检查，并故意反转单位校验条件，实际测试
失败后恢复；恢复后相关测试通过，不是只阅读测试推测有效。

项目级Ruff记录863条诊断，本轮4个新增文件无诊断；另有旧目录访问受限提示，
扫描不完整，不能宣称全库lint通过。诊断是否全部历史遗留未逐项归因，本轮不
修改无关文件或添加排除规则。项目级pytest在本次交付检查点仍运行，已观察到
M1分支消融、演示入口、评估协议等测试失败；尚无最终数量、覆盖率或完整失败报告。
对原M1分支消融产物只读验证，独立重现`ValueError: learning report mismatch`，
发生于`m1_ridge.validate_m1_ridge`；未改写旧报告或据此断言其他失败同因。
运行会话为86105，后续先读取其实际终态，不重复启动全库测试。不能用142项定向
通过代替全库通过。当前不声称打包或CI触发已验证，T5/D项目级验收仍未完成。

下列是实际执行过的相关测试命令；`--basetemp`隔离本次测试产物，不改变测试选择：

```powershell
.\.venv\Scripts\python.exe -B -X utf8 -m pytest tests/test_temperature_rate_bundle.py tests/test_temperature_rates_workflow.py tests/test_electron_rate_average.py tests/test_ngfsrdw_stepwise.py tests/test_stepwise_4s4p.py tests/test_maxwellian_network.py tests/test_4s_mixing.py -q --tb=short --basetemp .pytest-stage161-final-20261022
```

五轴审查由本执行者完成，不称独立代理审查：正确性覆盖独立积分/详细平衡与拒绝
场景；结构上核心不依赖workflow；安全检查来源字节、无链接路径和不可覆盖输出；
性能上只积分160次且复用基态；可读性上速率与产物流程分离。336个历史保护文件
最终哈希不变。没有提高来源审查状态或新增/降低质量门槛，未commit/push。

## 总体进度与下一步

T1来源核对与T2速率包已完成；T3新432组CR、T4四相邻Te对分析仍未执行。
下一片用本包装配15态139过程，生成新布居和29线积分，再精确合并648旧点。
M2的物理缺项及极小β边界限制不变，不将速率包交付等同于模拟平台物理完成。

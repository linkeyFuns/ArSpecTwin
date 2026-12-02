# Ar I 七项物理输入缺口：来源核实与候选包

2026-10-27 · SRC1–SRC3 · [English](m2_source_candidates_20261027.en.md)

本轮将上一轮的六个逐级激发缺项和一个辐射候选逐项对应到可定位的来源。新增了一个**有数值的辐射候选**，但没有取得可直接补入的近阈值截面。现行原子快照、碰撞输入、过程开关及全部冻结光谱保持原样。

这份材料是候选来源核实包，不是物理输入批准记录。机器核验解决“标识、文件和引用是否对应”，不能替代对截面或跃迁概率适用性的科学审查。

## 1. 本轮的实质进展

- `2p5→1s2`：Stankov等（2022）表3第377项给出 `1.00×10³ s⁻¹`，引用Wiese等（1989）。已下载原刊PDF，并视觉核对表项和参考文献；1989年原表及该项不确定度仍未读到。因此新增字段是 `candidate_A_s=1000`，现行模型的 A 值仍为空。[原刊与获取记录](../reports/m2_source_candidates_20261027_v0.1.0/stankov-fetch.json)；[论文](https://doi.org/10.1088/1361-6595/ac9332)。
- `1s3→2p9`：Boffard等（1999）的出版社索引正文讨论激光移除 `1s5` 后的 `2p9` 荧光，提供此激发通道很弱的定性证据。本轮未取得完整数表、能量网格或误差条，不能把“近零”写成严格零，也不能据此给出 Maxwell 速率上界。[原始论文](https://journals.aps.org/pra/abstract/10.1103/PhysRevA.59.2749)。
- 三条共振态缺项在Gangwar等（2012）表II中有解析拟合，但其适用范围为电子能量 `E≥50 eV`。这类尾部拟合不能填补约1–2 eV附近的缺口，也不能把式中的原子单位直接当eV输入。[原始论文](https://doi.org/10.1063/1.3693043)。

上述结果改变了补数的依据，没有改变已计算光谱。尤其不能用新发现的弱支路数值解释已经保存的751 nm光谱变化，因为它尚未进入任何本项目计算。

## 2. 七项逐项结论

阈值列沿用原导出的名义阈值；首样本列来自原表。两者与原子能级差是不同字段，不互相覆盖。缺失区间宽度只是已保存网格的差值，不能解释为截面或速率的不确定度。

| 候选通道 | 原状态 | 名义阈值 / 首样本（eV） | 本轮来源核实 | 当前可用性 |
|---|---|---:|---|---|
| `1s3→2p9`，关联811 nm上能级 | 本地导出无此表 | 未知 / 未知；原子能级差1.35255532 | Boffard1999弱通道证据；Dasgupta2000理论来源线索及2002勘误 | 无新截面或速率，不能设零 |
| `1s4→2p5`，关联751 nm上能级 | 缺阈值区间 | 1.649 / 1.650 | Gangwar2012表II、式(6) | 仅确认高能拟合，不能补阈值 |
| `1s4→2p4` | 缺阈值区间 | 1.659 / 1.660 | 同上 | 同上 |
| `1s2→2p10` | 缺阈值区间 | 1.079 / 1.100 | 同上 | 同上；不能因区间短而自行放行 |
| `1s3→2p6` | 缺阈值区间 | 1.449 / 1.450 | Dasgupta2000及勘误 | 替代来源线索，未提取数表 |
| `1s3→2p4` | 缺阈值区间 | 1.559 / 1.560 | 同上 | 同上 |
| `2p5→1s2`，关联751 nm上能级损失 | 快照无匹配分支，原先仅通过J必要条件 | 不适用 | Stankov2022表3第377项，追溯至Wiese1989 | `A候选=1000 s⁻¹`；原始数值、不确定度和候选波长未核实 |

“本地导出无表”只描述这四个绑定文件，不能外推为整个LXCat、所有理论计算或自然界中不存在该过程。原五个阈值缺项已有较高能量样本，不是五份截面全部缺失。

## 3. 文献证据如何使用

### 3.1 高能拟合不是阈值模型

Gangwar等的三条对应行已定位。候选包保存适用电子能量下限和单位，不抄录拟合系数或重建截面。没有将电子能量 `E` 与 Maxwell 分布参数 `Te` 混为一谈，也没有进行新的速率平均。即使后续需要补高能尾部，仍须在该拟合适用范围内独立处理；尾部可用性不能证明阈值附近可用。

### 3.2 替代理论来源必须连同勘误读取

Dasgupta、Blaha和Giuliani的工作包含亚稳态至4p的计算，可作为三条 `1s3` 通道的替代来源。出版社另有2002年勘误；本轮只读到勘误记录，没有获得修正正文，因此尚未判断哪些数值受影响，没有采用旧文数表。[原论文](https://journals.aps.org/pra/abstract/10.1103/PhysRevA.61.012703) · [勘误](https://journals.aps.org/pra/abstract/10.1103/PhysRevA.65.039905)。

### 3.3 辐射候选分开记录二次表与原始出处

Stankov表中数值和引用均已确认；Wiese等论文的题录与摘要已读，其机构原文入口返回403，尚未核实原表对应项的数值类别或误差。不能将“引用链已追到”写成“原始测量已核验”。[Wiese等原论文](https://journals.aps.org/pra/abstract/10.1103/PhysRevA.39.2461)。

表页位置为：表3单位说明在印刷第7页（PDF第8页），目标行在印刷第9页（PDF第10页），参考文献[67]在印刷第22页（PDF第23页）。PDF含前置封面，初次第9页渲染不是目标表页；保留该图但不作为目标行证据。文本抽取曾因终端GBK编码无法输出参考文献字符，改用显式UTF-8后完成，未影响下载的PDF。

[目标表页](../reports/m2_source_candidates_20261027_v0.1.0/stankov-table3-p10.png) · [参考文献页](../reports/m2_source_candidates_20261027_v0.1.0/stankov-references-p23.png)。

## 4. 数据包与审查边界

| 文件 | 内容 |
|---|---|
| [candidates.json](../reports/m2_source_candidates_20261027_v0.1.0/candidates.json) | 七条记录；完整能级ID、构型、项、J、能量、原缺口字段、来源ID、候选值与未知字段 |
| [sources.json](../reports/m2_source_candidates_20261027_v0.1.0/sources.json) | 八个来源条目；页表定位、适用能区、访问限制、权限与未核实项 |
| [packet.json](../reports/m2_source_candidates_20261027_v0.1.0/packet.json) | 16个文件绑定、七项输出、未批准/未晋级标志 |
| [build.py](../reports/m2_source_candidates_20261027_v0.1.0/build.py) / [verify.py](../reports/m2_source_candidates_20261027_v0.1.0/verify.py) | 定向生成与独立核验；拒绝覆盖已存包 |
| [verification.json](../reports/m2_source_candidates_20261027_v0.1.0/verification.json) | 实际文件/标签/字段核验结果 |

现有LXCat manifest仍为未审查，禁止再分发原表及商业使用的标志未改；没有复制其能量/截面数组。下载的Stankov论文按仓储标注的CC BY 4.0保留出处，这不会改变LXCat原数据的使用边界。

新的NIST 850–865 nm请求返回HTTP500，直接表单请求403；Scite需要付费或试用。本轮均未取得新数据，没有把访问失败当作查无此线。旧快照的缺失结论仍限于原绑定导出。

依据[ADR-0007](decisions/ADR-0007-physical-input-human-review-boundary.md)，本包所有 `human_review_granted` 为false。没有生成批准决定，也没有打开受审查的生产逐级过程开关。六项 `candidate_rate_m3_s`、现行辐射A、候选波长及未取得的不确定度保持空值；仅单独保存已查到的二次表A候选。

## 5. 验证与总体进度

在项目根目录执行：

```powershell
$env:PYTHONPATH = (Get-Location).Path
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 reports/m2_source_candidates_20261027_v0.1.0/build.py
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m ruff check reports/m2_source_candidates_20261027_v0.1.0/build.py reports/m2_source_candidates_20261027_v0.1.0/verify.py
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m ruff format --check reports/m2_source_candidates_20261027_v0.1.0/build.py reports/m2_source_candidates_20261027_v0.1.0/verify.py
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 reports/m2_source_candidates_20261027_v0.1.0/verify.py
```

生成与独立核验的实际结果见JSON。生成脚本复用原解析器检查39对；独立脚本直接读原始过程头核对39个标签，确认六项缺口、一个辐射候选以及七份原物理来源不变，并检查16文件哈希与未知字段。Ruff首次发现两处长行，修复后定向检查；未调整规则。双语文档链接和原表图像另做实际检查。

总体上，平台已有可运行正演、连续温度合成对照、参数剖面、机制账本、4s混合扰动及保存结果浏览。本轮补上来源核实层：**七项均有定位记录；一项取得二次表数值；零项晋级生产输入**。34/40逐级纳入与29条现有光学分支的网络没有变化。物理完备性和参数可辨识性仍不能由“软件可运行”推出。

未运行新平均、CR、正演、拟合、全库测试、mypy或CI；没有生产代码变更，也未验证实验精度。未新增门槛，无commit/push。

下一建议把751 nm的弱辐射支路做成**隔离研究副本的条件敏感性对照**：明确采用二次表候选A的假设，比较同一输入下的布居损失及751强度，再决定是否值得继续投入原表获取；这不构成A值批准。本轮只建议，尚未实施或计算。近阈值补数仍优先 `1s4→2p5`；`1s3→2p9`继续保留弱通道证据，不自行填零。推荐模型：Sol，高推理。

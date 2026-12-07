# M2统一入口：历史CLI来源兼容草案

2026-10-24草案时状态：来源核验完成，准入规则待确认，F2b未完成。后续状态见下段。
[English](m2_archive_compatibility_draft.en.md)。

后续记录：用户在本草案后要求“继续”，本轮按F2b-G1实施，使用独立新入口。
原文作为决策记录保留；当前行为与使用方法见[实施说明](m2_archive_compatibility.zh.md)。

## 本轮结论

找到了与旧诊断清单要求逐字节一致的CLI文件，并将其保存为独立历史快照。
无需通过重算光谱来处理这处来源问题；目前也没有重算或修改统一入口的校验规则。

| 检查对象 | 来源记录次数 | 输出文件登记次数 | 结果 |
|---|---:|---:|---|
| `m1_intake_ridge_20261005_v0.1.0` | 372 | 21 | 来源与输出全部匹配 |
| `m1_joint_diagnostics_20261005_v0.1.0` | 935 | 12 | 输出全部匹配，CLI来源一处漂移 |

计数是清单内登记次数，包含跨清单重复来源，不是独立文件数。
本次覆盖PlatformRegistry的两个前置清单；没有声称整个归档平台依赖图均已通过。

旧CLI要求：`sha256:af35a8796690f141aecad6e31e3a92b04236f22f878c2e79cd20e8accf2e560a`。
当前CLI：`sha256:c608a9addfb12801e038abb13b60ce6873f73a9bd7a313763baf7157f86eeecc`。
候选`build/lib/arspectwin/cli.py`与旧要求完全一致；已复制到下面的独立证据目录，后续不依赖build目录长期保留。

差异为两项导入、audit命令组及两个只读命令：`audit protocol-replay`和`audit context-identity`。
AST核对表明旧文件的顶层语句按原顺序保留。这是语法证据，不是CLI行为等价证明：新增命令也会改变帮助和命令注册。
`context_identity_v2`的`legacy_relation=not_proven`不能用来证明当前代码等价于历史代码。

## 拟确认的准入规则 F2b-G1

这是待批准的历史来源位置兼容规则，本轮没有启用。原有直接按路径校验的入口保持原行为。

1. 只允许本报告列出的历史CLI绑定使用独立历史快照。快照内容必须与旧清单的原SHA-256完全相同；不得将当前CLI哈希写进旧清单。
2. 生成新版本兼容清单，绑定原清单的文件哈希、原始路径/角色/期望哈希，以及历史快照路径和相同内容哈希。原清单、旧状态、旧结果和旧启动器不修改。
3. 新统一入口只在明确选择该版本兼容清单时使用历史来源位置；同时独立绑定当前实际执行的代码、配置及兼容实现。历史快照作为来源证据保存，不作为当前可执行CLI。
4. 遇到快照缺失或漂移、原清单变化、未登记替换、其他来源或输出漂移，一律拒绝。不得跳过`check_sources`，不得全局替换校验函数。
5. 页面和会话记录明确标注“历史保存结果／来源位置兼容”。不得据此声称用当前代码重新验证了历史科学结果，或新旧CLI行为等价。

验收场景：完整原清单与逐字节历史快照可供新入口读取保存结果；篡改快照、清单或输出，以及尝试替换其他来源时均被拒绝。
既有M2同源/能力、忙碌、停止和下载校验继续保留。若后续遇到其他阻塞，记录具体证据，不将本规则自动扩大到其他文件。

## 确认后的实施顺序

1. 在新目录生成兼容清单，加入上述正常与拒绝场景的定向测试。
2. 接入新的统一入口配置，检查其余服务来源；不通过时保留失败并停止该项接入。
3. 实际启动、检查首页/M2/历史结果访问与停止流程；必要时复用既有M2结果验证下载，不重复进行已完成的科学计算。

## 本轮实际验证与交付

执行目录为项目根目录，使用`.venv-engineering-20261023/Scripts/python.exe -B -X utf8`。

```text
-m ruff format reports/m2_archive_provenance_audit_20261024_v0.1.0/verify.py
-m ruff check reports/m2_archive_provenance_audit_20261024_v0.1.0/verify.py
reports/m2_archive_provenance_audit_20261024_v0.1.0/verify.py
```

实际结果：Ruff通过；审计脚本完成1307条来源和33条输出核对，保存原始差异与历史快照。
另一次独立Python检查重新核对全部记录、清单/快照/脚本/差异文件哈希，均与审计一致；
真实构造`PlatformRegistry`仍因`source hash mismatch: native_comparison_input`拒绝；
重复调用审计脚本入口触发`FileExistsError`且文件哈希不变，证明不会覆盖已有证据。
该拒绝是预期场景通过，不表示统一入口启动成功。

- [完整审计记录](../../reports/m2_archive_provenance_audit_20261024_v0.1.0/audit.json)
- [核验脚本](../../reports/m2_archive_provenance_audit_20261024_v0.1.0/verify.py)
- [独立核验结果](../../reports/m2_archive_provenance_audit_20261024_v0.1.0/verification.json)
- [历史CLI快照](../../reports/m2_archive_provenance_audit_20261024_v0.1.0/cli.historical.py)
- [原始差异](../../reports/m2_archive_provenance_audit_20261024_v0.1.0/cli.diff)

未运行：全库pytest、统一归档启动/端到端测试、兼容准入正常/篡改场景（实现尚未落地）。
没有科学计算、监听端口、commit/push或质量门槛落实。
自审确认该脚本只生成独立证据，未修改运行源码和冻结产物，差异证据不被当作语义等价证明。
下一步推荐Sol高推理，完成有明确来源边界的兼容接入；草案确认前不执行该规则。

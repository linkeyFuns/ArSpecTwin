# 冻结协议与物理上下文的版本化迁移设计

日期：2026-10-23。状态：设计草案，尚未实施。本文从工程整改计划第3项拆出，保留原研究计划、冻结产物及旧拒绝行为不动。
[English](protocol_context_migration_design_20261023.en.md) · [工程整改计划](engineering_audit_20261023.md)

## 1. 决策摘要

旧协议和旧物理上下文身份都不能由当前证据完整重建。故不修补旧文件、不重签旧哈希、不把 `source_context_id` 精确相等检查降级为告警，也不把“当前来源文件哈希匹配”误当成历史身份已证明。

建议将后续工作分成两个独立版本化对象：

1. **协议重放 sidecar**：只描述旧协议字节、声明值、来源检查结果及新版本重放关系；不覆盖旧 `protocol.json` / `protocol.sha256`。
2. **物理上下文 v2 身份**：按明确版本化的规范化规则从四个已绑定来源角色重新计算；旧 context ID 只作为历史引用保留。新身份不得自动宣称与旧身份等价。

这是一项迁移与兼容性方案，不是科学正确性认证，也不是既有实验/模拟结果的追溯性修复。

## 2. 证据基线与未决项

| 项目 | 当前证据 | 结论/限制 |
|---|---|---|
| 冻结协议字节 | 实际 SHA256 `d0a946cf…45a0b5cd`；sidecar 声明 `dd28c282…00d2cd2` | 不一致；不得重签旧 sidecar |
| 协议来源记录 | 15 条 source record 当前文件均匹配各自绑定 SHA256 | 支持“当前来源字节一致”，不证明协议历史字节或语义完整 |
| 当前对象序列化 | compact JSON + LF 可重现当前文件；冻结器使用 indent=2，重建 SHA 为 `c4ce49f5…d1ba3f5` | 两种重建均不能复现 sidecar 声明值，差异原因未定 |
| 语义验证 | 先被旧协议外层哈希守卫阻止；直接比较又在冻结 pixel-ridge 报告校验处失败 | 不能据此判定协议字段语义是否一致 |
| 历史协议副本 | `reports/` 中未发现其它 `protocol.json` | 历史字节当前不可恢复 |
| 旧物理上下文 | 三份 manifest 保存 ID `sha256:d9370074…03814af`；四项来源绑定跨 manifest 一致 | 当前规则重算为 `sha256:72a01a38…8515b5d8`，原因未决；原 exact-match 拒绝仍有效 |
| 实现快照 | 当前源码、wheel-source-v2、installed-prefix-v2..v5 六份 `m1_instrument.py` 哈希相同，且等于旧 manifest 的实现绑定 | 未发现可重现旧 ID 的留存版本；不能排除更早未留存版本或输入更正 |

完整路径、哈希及命令证据见[工程环境报告](../docs/notes/engineering_environment_20261023.zh.md)第171–173步和执行凭据。上述缩略 SHA 只用于阅读，机器凭据保留完整值。

## 3. 目标与非目标

**目标**：在不改变冻结父项的前提下，为新协议/新批次提供可验证、版本明确、来源可追溯的身份；让兼容重放和跨批次物理可比性成为两个分别验收的问题。

**非目标**：恢复不存在的历史字节；猜测或反推旧 context 算法；重算并覆盖旧科研输出；自动把不同身份归并；更改科学模型、来源、冻结 validator、质量门槛或原计划 T4/T5。

## 4. 建议的产物与身份结构

```text
legacy frozen artifacts (read-only)
  protocol.json + protocol.sha256
  legacy manifests + source_context_id
             │ parent-byte and manifest hashes
             ▼
new, separate migration sidecars (create-new; never overwrite parent)
  protocol-replay-v2.json       context-identity-v2.json
  ├─ actual + declared hashes  ├─ canonicalization/schema version
  ├─ source-record results     ├─ four role→source SHA256 pairs
  ├─ adapter source SHA256     ├─ new context-v2 ID
  └─ replay outputs/hashes     └─ legacy ID + relation status
```

建议 sidecar 名称/字段是实现前接口草案，不是现有格式，也不构成已新增的质量门槛。新文件必须放入全新、独立输出目录；若目标已存在则拒绝，不能覆盖。

### 4.1 `protocol-replay-v2` 最小字段

- `schema_version`、创建工具/adapter 标识及其源码 SHA256。
- 父协议的相对标识、实际字节 SHA256、旧 sidecar 声明 SHA256；两值原样保留，不择一覆盖。
- 来源记录逐项结果：角色/路径、协议声明 SHA、当前实际 SHA、存在性与匹配状态。
- 语义 replay 使用的规范化版本、输入 manifest/报告父哈希、输出清单及逐文件 SHA256。
- `legacy_status: unresolved_hash_mismatch`；不可写为 `validated`，除非既有冻结 validator 在原件或经批准的隔离副本上按其原语义成功。
- `replay_status` 明确区分 `blocked`、`replayed`、`rejected`；兼容重放通过不能清除旧协议状态。

### 4.2 `context-identity-v2` 规则

- 固定且有序地列出四个角色：`source_demo_manifest`、`atomic_snapshot`、`line_selection`、`preview_config`，保存各自相对来源标识与实际 SHA256。
- 明确 canonical JSON 编码规则、字符编码、排序规则、空值/缺字段行为、摘要算法及 schema/version 前缀；禁止依赖 Python dict 插入顺序或隐藏默认值。
- 新 ID 由版本前缀和四项角色/哈希计算，建议形态 `sha256:<digest>` 外加独立 `identity_schema: context-v2`；实现时须先确定兼容字段布局，避免只看摘要而丢失算法版本。
- 同时记录 `legacy_context_id` 与 `legacy_relation: not_proven`。仅当取得可信创建时快照并可独立复算，才可另行评估 `equivalent`；当前材料不足，默认永久保留未证明状态。
- `compare_prior_designs` 保持精确身份保护。仅完全同一 context-v2 身份可进入既有跨批比较；legacy 与 v2 混用、新旧 ID 不同或缺字段时仍拒绝，不允许 warning-only。

## 5. 分片实施计划与验收

| 片 | 工作 | 可观察验收 | 停止条件 |
|---|---|---|---|
| M0 设计冻结 | 确认 sidecar schema/路径、父项哈希、状态枚举与 context-v2 规范 | 文档字段表和 JSON Schema/类型模型一一对应；旧输入/输出均无差异 | 若需要改质量门槛或改变旧文件语义，先提交草案等待用户确认 |
| M1 纯解析器 | 新增只读旧身份读取与 sidecar schema 验证；不碰旧 validator | actual/declared 不同被保留；未知字段/缺失角色/坏哈希拒绝；父文件字节前后不变 | 无可信输入副本时，任何“修正旧哈希”请求停止 |
| M2 context-v2 计算 | 实现有版本前缀的规范化指纹及单元测试 | 字段顺序重排稳定；任一角色、来源 hash、schema 变化均改变 ID；旧 ID 保持原值 | 不得把v2相等推导成旧身份等价 |
| M3 独立 replay sidecar | 基于已修复的 v2 报告排序 adapter，在临时镜像中调用冻结 validator；写入新目录 | 父 manifest/报告/来源/renderer/实际数值篡改按冻结规则拒绝；输出 sidecar 绑定全部输入与输出哈希 | 任一旧冻结消费仍因非排序差异失败，则状态记 `blocked`，先定位而非跳过 validator |
| M4 新批次接入 | 新建版本化批次使用 context-v2；旧批次保持只读 | 同 v2 identity 的批次才允许 exact-match 比较；legacy-v2/不同 v2 输入明确拒绝；新增测试覆盖拒绝与接受两侧 | 需要映射历史批次时必须提供创建时输入快照/用户审定映射；缺失则不能并入 |
| M5 审查与交付 | 五轴代码审查、针对性测试、双语说明与机器收据 | 记录命令/cwd/退出码、父项 hash 前后、测试范围；无父项改写、无自动 commit/push | 全套、跨平台和整库测试分开报告，未运行项不作通过声明 |

各片实现预计约2–5个实现/测试文件，具体范围以每片审查后为准。此为工程拆分建议，不对工期作无证据承诺。M0的文档字段契约已完成；机器schema/类型模型及M1–M5尚未实施。

## 6. 验证矩阵草案

| 场景 | 预期 |
|---|---|
| 旧协议实际 SHA ≠ 声明 SHA | 两值原样记录，旧状态未解决；验证不可被重签“修复” |
| 15条来源当前哈希均匹配 | 只报告来源当前匹配，不提升协议整体状态 |
| v2 sidecar 父协议/父 manifest 任一字节变化 | sidecar 验证失败 |
| v2报告键序变化但语义数据不变 | 由明确 v2 adapter 稳定渲染；冻结父版本不变 |
| 数值、来源、renderer 或输出文件篡改 | 拒绝；不能仅重算 sidecar 的输出 hash 掩盖未授权输入变化 |
| context-v2 角色顺序或 JSON key 顺序变化 | 规范化后 ID 稳定 |
| 任一 role hash、role 集合或 schema 版本变化 | 新 ID 必须变化或解析拒绝 |
| legacy ID 与当前重算 ID 不同 | `not_proven`；跨批次比较拒绝 |
| 两个新批次 context-v2 ID 精确相同且参数条件相同 | 按现有精确比较流程进入后续检查；不是 IID 独立性声明 |

本矩阵是设计级可观察行为；落地前映射为测试，不提前宣称通过，也不改变既有项目门槛。

## 7. 风险、回退与开放决定

- **身份误并风险**：可能把历史上不同物理条件当成同组。控制措施是默认 `not_proven`、保留 exact guard、新旧身份不可混比。
- **历史不可恢复**：若未来仍无协议原字节及 context 创建时输入快照，则相应旧身份维持不可复现。回退是停止迁移，不改父文件。
- **sidecar 自我背书风险**：sidecar 不是信任根；必须校验父哈希、实现源码哈希、逐项来源及冻结 validator 结果。输出哈希重算不能证明输入合法。
- **范围风险**：将版本化迁移误作放宽科研验收。迁移仅可建立新身份与隔离重放，不自动批准数据可合并或物理等价。

本轮未提出新增质量门槛，也没有请求用户确认后门槛；若实现阶段需要调整质量门槛，将另行展示草案并等待确认。当前工程决策建议：按“新建 v2 身份、旧身份只读且未证明、精确拒绝继续”的方向，先把M0文字契约转成机器schema及参考测试，再进入M1只读解析器。

## 8. 本轮执行边界

本轮只形成双语设计文档并同步项目状态/执行日志；不运行测试，不生成 sidecar，不改源代码、protocol、manifest、context ID、T4/T5 或质量门槛。未提交/推送。

## 9. M0：字段契约与 context-v2 规范

本节冻结为**实现前接口草案**。不新增项目质量门槛；M1落地时由schema验证器执行这些格式约束。字段命名采用snake_case，与项目JSON产物一致；JSON Schema建议使用Draft 2020-12，`additionalProperties: false`，格式校验启用。状态值为小写snake_case，错误使用稳定机器码，不依赖自然语言错误正文。

### 9.1 Protocol replay sidecar `arspectwin.protocol-replay/2.0.0`

必填顶层字段：

| 字段 | 类型/约束 | 含义 |
|---|---|---|
| `schema` | 固定字符串 `arspectwin.protocol-replay/2.0.0` | 侧车格式身份 |
| `parent_protocol` | 对象 | `path`、`actual_sha256`、`declared_sha256`；路径相对于项目根目录，SHA格式`sha256:`＋64位小写十六进制 |
| `legacy_status` | 固定 `unresolved_hash_mismatch` 或 `unresolved_semantics` | 历史协议评估；不得由 replay 状态覆盖 |
| `source_records` | 非空对象数组 | 每项含`role`、`path`、`declared_sha256`、`actual_sha256`（缺失为null）、`status`；status=`matched`/`missing`/`mismatched`，role不得重复 |
| `replay` | 对象 | `state`=`blocked`/`passed`/`failed`，`adapter`对象（`id`与源码`sha256`），`inputs`数组，`outputs`数组；每个输入/输出含项目根目录相对`path`及实际`sha256` |
| `created_utc` | RFC 3339 UTC日期时间，结尾`Z` | 仅记录生成时间，不进入任何内容身份摘要 |

约束：顶层和嵌套对象均拒绝未知字段；`actual_sha256`缺文件时必须为null且相应状态为`missing`；source记录SHA与路径按sidecar逐项绑定，role必须对应父协议source_records且不重复；所有path均相对项目根目录、不得为绝对路径或含`..`，运行时解析后的目标也不得经符号链接逃出项目根目录；输入/输出路径不得重复，输出不得覆盖任何父项。父协议actual与declared可以不同且必须原样保存。`legacy_status`仅允许固定的未解决状态，不能写`validated`。`replay.state=passed`只表示v2隔离重放步骤通过，不代表旧protocol有效或科学内容正确；若原冻结validator因历史hash/报告语义未通过，则state必须`blocked`或`failed`，不得跳过后记passed。

示意（哈希仅为格式占位，不是实际值）：

```json
{
  "schema": "arspectwin.protocol-replay/2.0.0",
  "parent_protocol": {
    "path": "reports/legacy/protocol.json",
    "actual_sha256": "sha256:<64-lowercase-hex>",
    "declared_sha256": "sha256:<64-lowercase-hex>"
  },
  "legacy_status": "unresolved_hash_mismatch",
  "source_records": [
    {
      "role": "example_source",
      "path": "../sources/example.dat",
      "declared_sha256": "sha256:<64-lowercase-hex>",
      "actual_sha256": "sha256:<64-lowercase-hex>",
      "status": "matched"
    }
  ],
  "replay": {
    "state": "blocked",
    "adapter": {"id": "protocol-replay-v2", "sha256": "sha256:<64-lowercase-hex>"},
    "inputs": [],
    "outputs": []
  },
  "created_utc": "2026-10-23T00:00:00Z"
}
```

### 9.2 Context identity sidecar `arspectwin.context-identity/2.0.0`

必填字段：`schema`固定为`arspectwin.context-identity/2.0.0`；`legacy_context_id`保留原始字符串；`legacy_relation`固定`not_proven`，当前不得写`equivalent`；`identity`包含`schema_version`=`context-v2`、`hash_algorithm`=`sha256`、`id`=`sha256:<64位小写hex>`及四项`roles`；`created_utc`仅为记录元数据，不参与ID。

`roles`必须恰好四项、顺序固定为 `source_demo_manifest`、`atomic_snapshot`、`line_selection`、`preview_config`。每项至少含`role`与`sha256`；`source_ref`可选但若提供必须为项目根目录相对路径。相对路径只用于来源追溯，不参与ID摘要，因此同一内容移至不同目录不会改变身份；来源内容SHA改变则ID改变。缺role、重复role、额外role或无效SHA一律拒绝。

该侧车的严格模型及只读加载器已实现：旧ID作为原始字段保留，`legacy_relation`只允许`not_proven`；加载器校验角色/新ID，并对所有非空`source_ref`解析根目录边界、核验当前文件SHA。空`source_ref`仍按契约允许，不能据此声称相应来源文件已复核。它不写文件、不生成sidecar，也不建立旧新身份等价关系。

**摘要预映像（唯一规范）**：构造对象`{"identity_schema":"context-v2","hash_algorithm":"sha256","roles":[{"role":"source_demo_manifest","sha256":"<hex>"}, ...]}`。角色数组严格按上述顺序；对象键按Unicode码点升序；JSON编码UTF-8、`ensure_ascii=false`、无空格分隔符`,`与`:`、禁止NaN/Infinity、不带BOM、不含末尾换行。ID为`sha256:`加该精确字节串的SHA-256小写十六进制。只将role名和来源内容SHA放入预映像；路径、时间、legacy ID及其他元数据均不参与。`context-v2` schema版本必须进入预映像，因此以后改变规则需升版本，不可复用同一版本号。

规范化伪代码：

```python
preimage = {
    "identity_schema": "context-v2",
    "hash_algorithm": "sha256",
    "roles": [
        {"role": role, "sha256": digest_hex}
        for role, digest_hex in FIXED_ROLE_ORDER
    ],
}
canonical = json.dumps(
    preimage, ensure_ascii=False, sort_keys=True,
    separators=(",", ":"), allow_nan=False,
).encode("utf-8")
identity = "sha256:" + hashlib.sha256(canonical).hexdigest()
```

伪代码只定义hash预映像，不表示已存在实现。JSON Schema结构验证、SHA格式校验与角色顺序校验须在信任sidecar前完成。变更任何角色hash须改变ID；变更 schema 版本须改变预映像并改变ID。修改`source_ref`不改变ID，但改变来源字节必改变hash并改变ID。

### 9.3 稳定拒绝码

M1建议只对外暴露稳定错误码，具体文案可改：`SIDECAR_SCHEMA_INVALID`、`PARENT_HASH_MISMATCH`、`SOURCE_RECORD_MISSING`、`SOURCE_HASH_MISMATCH`、`CONTEXT_ROLE_SET_INVALID`、`CONTEXT_ID_MISMATCH`、`DESTINATION_EXISTS`、`DESTINATION_OVERLAPS_PARENT`、`LEGACY_IDENTITY_UNPROVEN`。旧行为仍拒绝时不得转换为warning或自动重试。M1测试须验证码与拒绝场景，不锁定说明文案。

### 9.4 M0退出条件与未定项

M0契约的protocol/context严格模型、两种只读加载器、protocol内存审计报告API及protocol stdout CLI已落地。protocol入口：`arspec audit protocol-replay <sidecar> --project-root <root>`。context加载器保留旧ID且严格固定`legacy_relation=not_proven`；仅核验已提供的source_ref文件，不写入或建立身份等价。protocol报告区分当前绑定完整性核验、旧协议未解决状态与重放状态，不把hash检查通过解释为历史协议或科学内容有效；均不创建文件、运行冻结validator或迁移批次。加载器在解析路径后拒绝项目根外目标；protocol输出不得解析到父项/输入/来源。真实Windows符号链接用例因当前进程缺少创建权限，改由解析结果替身测试越界拒绝。未来若加入写入操作，仍须重新做文件系统级竞争/链接安全审查。`source_ref`只作项目根目录相对来源提示，不参与ID。

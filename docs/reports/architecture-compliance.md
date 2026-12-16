# V0.9 架构一致性报告

审计基线 `ffd51ccb0e6c32f2e53a627cd7bed6eb4241e89c`。

| 检查 | 结果 |
|---|---|
| 科学模型契约 | passed |
| 物理量权威定义 | passed |
| 重复计算候选 | passed |
| 权威调用入口 | passed |
| OpenAPI 与 TypeScript | passed |
| 前端历史入口边界 | passed |
| 依赖方向 | passed |
| 循环依赖 | passed |
| 兼容实现登记 | passed |
| 任务测试覆盖 | passed |

测试覆盖统计科学算子和应用函数体，REST 与 CLI 的实际分派由独立调用测试核对。跳过记录与执行环境见测试报告。

指标与已登记循环依赖见 [JSON 报告](architecture-compliance.json)。

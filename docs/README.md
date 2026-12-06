# docs/ 索引

本目录收纳项目的说明、约定、阶段记录与逐页设计文档。文件名遵循一条固定规则：
**主题前缀 + 主题 + 语言后缀**（`.zh.md` 中文 / `.en.md` 英文），便于按前缀检索。

命令行检索示例：

```bash
# 找所有 M1 相关文档（中文）
ls docs/m1_*zh.md
# 找某个关键词
rg -l "光学厚度" docs/*.zh.md
```

## 1. 建议阅读顺序

| 顺序 | 文档 | 说明 |
|---|---|---|
| 1 | [PROJECT.md](./PROJECT.md) | 项目为什么做、边界在哪 |
| 2 | [project_status.zh.md](./project_status.zh.md) · [en](./project_status.en.md) | 当前阶段与已完成能力（最新状态以此为准） |
| 3 | [ARCHITECTURE.md](./ARCHITECTURE.md) · [en](./ARCHITECTURE.en.md) | 软件架构与模块边界 |
| 4 | [PHYSICS_MODELS.md](./PHYSICS_MODELS.md) | 物理模型、公式与适用条件 |
| 5 | [ROADMAP.md](./ROADMAP.md) · [VALIDATION.md](./VALIDATION.md) | 路线与验证口径 |
| 6 | [ADD_A_HOST.md](./ADD_A_HOST.md) | 换一台机器接管开发 |
| 7 | [backend_error_codes.zh.md](./backend_error_codes.zh.md) | 全栈后端 HTTP 状态码、`/status` 缺失清单与校验边界 |

角色相关：

- 新接手开发者：[ADD_A_HOST.md](./ADD_A_HOST.md) → [ARCHITECTURE.md](./ARCHITECTURE.md) → [project_status.zh.md](./project_status.zh.md)
- 审阅物理结论：[PHYSICS_MODELS.md](./PHYSICS_MODELS.md) → [PHYSICS_AUDIT.md](./PHYSICS_AUDIT.md) → [VALIDATION.md](./VALIDATION.md)
- 只跑软件：[../README.md](../README.md) → [launch_scripts.zh.md](./launch_scripts.zh.md)

## 2. 目录与分区

| 分区 | 位置 | 内容 |
|---|---|---|
| 顶层说明 | `docs/*.md` | 项目、架构、物理、验证、路线、状态（600+ 份，以 `m1_`（287）/`m2_`（222）为最大宗） |
| 架构决策 | [decisions/](./decisions/) | ADR-0001…0004 等不可逆选择 |
| 来源与许可 | [provenance/](./provenance/) | 第三方数据来源、许可、LXCat 适配策略 |
| 模型快照 | [models/](./models/) | 模型/拓扑的一次性说明 |
| 智能体使用记录 | [ai_usage/](./ai_usage/) | 与编码智能体协作的约定与记录 |
| 图片资源 | [assets/](./assets/) | 文档引用的图（750+ 个文件；含 [16:9 项目说明图集 2026-12-06](./assets/project_overview_16x9_20261206/README.md)） |
| 历史归档 | [history/](./history/) | 早期规划与已冻结的阶段材料；正文不随现状改写 |

## 3. 命名与写作约定

- 语言成对：同一主题提供 `.zh.md` 与 `.en.md`；只写一侧时在文件头注明另一侧缺失。
- 阶段文档带日期：`*_2026MMDD*`，正文首行写“更新：YYYY-MM-DD”，不覆盖旧结论，只追加。
- 引用产物写相对路径，并说明“本地产物不入库”，避免 GitHub 上出现死链。
- 结论优先：先给判定与数字，再给推导；术语首次出现附英文。

## 4. 与仓库其它目录的关系

| 目录 | 内容 | 入口 |
|---|---|---|
| `../src/arspectwin/` | 计算库与门户实现 | [ARCHITECTURE.md](./ARCHITECTURE.md) |
| `../backend/` · `../frontend/` | 全栈工作台 | [../README.md](../README.md) |
| `../workflows/` | 启动入口与一次性工作流（`serve_*.py` 为 31 个遗留门户） | [workflows/README.md](../workflows/README.md) · [launch_scripts.zh.md](./launch_scripts.zh.md) |
| `../tasks/` | 阶段计划与逐轮任务记录 | [../TASKS.md](../TASKS.md) |
| `../tests/` | 契约、物理与端到端测试 | `python -m arspectwin.verify` |

## 5. 维护规则

- 新增顶层文档时登记到本索引的对应分区；不要只加文件不改索引。
- 索引中的链接必须指向真实文件；结构性改动后人工核对一次。
  注意 `reports/`、`migrations/`、`outputs/` 中的链接在 GitHub 上天然失效（本地产物不入库），
  不属于死链。
- 历史材料移入 `history/` 时保留原文与日期，不做追溯性改写。

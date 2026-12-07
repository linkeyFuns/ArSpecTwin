# docs/ 索引

本目录收纳项目的说明书、物理与架构文档、阶段记录与专题设计说明。为兼顾**人类读者**与**编程智能体（Agent）**快速检索，核心文档集中列于下方。

---

## 1. 给人看（人类读者推荐顺序）

| 顺序 | 文档 | 说明 |
|---|---|---|
| 1 | [MANUAL.zh.md](./MANUAL.zh.md) · [English](./MANUAL.en.md) | **项目完整说明书**（以 F1–F6 六幅 16:9 图为骨架，推荐首选） |
| 2 | [16:9 项目说明图集](./assets/project_overview_16x9_20261206/README.md) | F1–F6 中英文对照高清 PNG / 可编辑 SVG / PDF |
| 3 | [PROJECT.md](./PROJECT.md) | 项目目标与边界 |
| 4 | [PHYSICS_MODELS.md](./PHYSICS_MODELS.md) · [PHYSICS_AUDIT.md](./PHYSICS_AUDIT.md) | 物理方程、单位、适用条件与 L0–L6 物理审查 |
| 5 | [launch_scripts.zh.md](./launch_scripts.zh.md) | 全部启动入口与环境前置清单 |
| 6 | [ADD_A_HOST.md](./ADD_A_HOST.md) | 换一台机器接管开发 |

## 2. 给 Agent 看（接管与协作必读）

| 顺序 | 文档 | 说明 |
|---|---|---|
| 1 | [../AGENTS.md](../AGENTS.md) | 编程智能体统一规约（硬约束、测试口径、Git 与汇报规范） |
| 2 | [ARCHITECTURE.md](./ARCHITECTURE.md) | 软件分层、真实包级依赖现状与四条主干数据流 |
| 3 | [project_status.zh.md](./project_status.zh.md) · [en](./project_status.en.md) | 当前阶段实测状态与未闭合边界 |
| 4 | [backend_error_codes.zh.md](./backend_error_codes.zh.md) | 全栈后端 HTTP 状态码、`/status` 缺失清单与校验边界 |
| 5 | [../TASKS.md](../TASKS.md) · [../tasks/todo.md](../tasks/todo.md) | 任务总览与逐轮留痕 |

---

## 3. 目录与分区

| 分区 | 位置 | 内容 |
|---|---|---|
| 核心顶层文档 | `docs/MANUAL.*`、`ARCHITECTURE.*`、`PHYSICS_*`、`project_status.*` 等 | 项目核心入口文档（中英成对） |
| 历史专题说明 | `docs/m1_*`（287 份）、`docs/m2_*`（222 份）等 | 按主题前缀 + 语言后缀（`.zh.md` / `.en.md`）组织，可用 `rg` 按关键词检索 |
| 架构决策 | [decisions/](./decisions/) | ADR-0001…0004 等不可逆选择 |
| 来源与许可 | [provenance/](./provenance/) | 第三方数据来源、许可、LXCat 适配策略 |
| 模型快照 | [models/](./models/) | 模型/拓扑的一次性说明 |
| 智能体使用记录 | [ai_usage/](./ai_usage/) | 与编码智能体协作的约定与记录 |
| 图片资源 | [assets/](./assets/) | 规范图集与文档插图（含 [16:9 项目说明图集](./assets/project_overview_16x9_20261206/README.md) 与 [科研图稿规范 v2](./scientific_figure_style_20261030.zh.md)） |
| 历史归档 | [history/](./history/) · [progress_log.md](./progress_log.md) | 早期规划、历史说明书（`ArSpecTwin_软件说明书.zh.md`）与迁出的阶段日志 |

---

## 4. 检索示例与维护规则

```bash
# 按主题前缀找专题说明
ls docs/m1_*zh.md
# 按关键词全文检索
rg -l "光学厚度" docs/*.zh.md
```

- **命名约定**：核心文档中英成对（`.zh.md` / `.en.md`）；阶段文档带日期且只追加不覆盖旧结论。
- **链接规则**：新增顶层文档须登记到本索引；`reports/`、`migrations/`、`outputs/` 属于本地科研产物（不入库），在 GitHub 上链接不可用不属于死链。
- **历史保留**：历史材料移入 `history/` 或 `progress_log.md` 时保留原文，不做追溯性改写。

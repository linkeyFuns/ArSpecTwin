# WB1–WB3：可选十六态壁面条件对照

本片承接 WR1–WR3，不覆盖原 plan/todo 或冻结结果。使用 Agent Skills 的 planning-and-task-breakdown、incremental-implementation；engineering-reporting 负责实际证据汇报。无新增质量门槛、默认模型变更或 commit/push。

- [x] WB1：新增显式合成配置和工作流，复用已有两政策139中性过程及基态电离平均。全回收用总核密度约束，部分回收用明确外部源；不同时强加两种闭合。
- [x] WB2：测试闭合合同、解析两态解、中性投影和失败场景；运行两政策×三条件，保存矩阵、源、完整布居、逐态账本、29条谱线和8192像素。
- [x] WB3：核对来源、收支、离子/基态事件平衡及线辐射标量公式；同步双语说明、进度与日志。

验收：配置与父来源有效才运行；中性投影保持绝对中性密度，不把离子计入发光粒子；各条件有可追溯输出，失败留档，输出目录必须新建。全回收且仅基态返回作为中性条件谱形不变的解析对照；这不是对未知真实边界的预测。

实际命令：项目 `.venv-engineering-20261023/Scripts/python.exe -X utf8 -m pytest tests/test_wall_boundary.py tests/test_wall_recycling.py tests/test_neutral_ion.py tests/test_particle_balance.py tests/test_kinetics.py -q`，另运行新增文件 Ruff/format 和工作流 mypy。正式计算由 `-m workflows.build_m2_wall_boundary CONFIG OUTPUT` 启动。阶段结果填入对应双语说明，不重复历史计算。

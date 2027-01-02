# 任务执行记录（活跃窗口：R2–R4，只追加）

> R2 之前的历史执行记录已逐字节只读迁入 [todo_pre_r2_20261227.md](../docs/history/todo_pre_r2_20261227.md)（零删改，保留全部命令、哈希与证据）。

## 2026-12-27 R2 架构收口（McElroy45 优先研究系统）

1. 改动。分支 `codex/r2-mcelroy-architecture-closure` 基于 main `c71fc35`：`cr_research.py` 增加注册表驱动模型目录、模式/硬温度域校验、关键线/主要线/模型范围/许可字段；`scene_lab.py` 新增 models 端点并移除 research 白名单；`cr_model_registry.py` 增加 bundle 打包/恢复；`kinetic_adapters.py` 增加可选零能隙审计；新增 `atomic/mcelroy_product.py`、`scripts/build_mcelroy_ar2_data_product.py`、`run_r2_mcelroy_truncation.py`、`run_r2_mcelroy_evidence.py`、`run_r2_250_internal_audit.py`、`verify_r2_integration.py`、`render_r2_report.py`；CLI 新增 `cr-models/cr-restore/cr-package`；`CRResearchPanel.tsx`/API service/API 类型更新，真实浏览器 e2e 增加；注册表/数据清单登记 250 内部模型并补充证据/警告元数据；更新旧报告绝对变化表述、README/ARCHITECTURE/project_status/CHANGELOG/plan/tests。
2. 能力。统一三端模型入口与条件/观测身份；统一数据产品构建与 hash-locked bundle 独立目录恢复；McElroy45 981+9 通道比较、关键线/详细平衡/光谱物种归因；当前模型哈希绑定同源截断验收（有限域 2/12）；250 态内部对照正式登记及 205 新态跨价态/等能/极小 A/既有缺口清单；README 提供唯一当前科研使用说明与数据缺口表。
3. 命令与结果。数据产品/同源截断验收/证据/250 审计/集成摘要均 PASS；ruff 全通过、mypy 535 文件 0 问题、textbook PASSED；架构 19/19；前端 unit 23 passed、e2e 10 passed (1.1m)；真实资产 CLI/API/浏览器一致与显式拒绝通过；本地 Python 3.13 CI 等价全套 4021 passed, 38 skipped, 427 deselected, 6 warnings in 1619.11s (EXIT=0)；独立只读复审 APPROVE（固定提交 de25976；全新只读会话；Critical 0/Required 0/Suggestion 6，无阻塞项）；本机无 Python 3.12，远端 CI matrix 3.12/3.13 推进后记录。
4. 科学影响。McElroy45 可见谱变化主要由 981 对共同通道来源替换驱动（可见 NIR 绝对相对变化最大 80.62%，带符号为下降），新增 9 对贡献 <1.2%；434.93/480.74 nm 身份/单位/NIST A 优先一致；网格温度详细平衡严格、离网格线性插值残差已量化；同源截断有限域 2/12，与来源敏感性 0/12 分开；250 态内部对照保持物理等价但无跨价态闭合，205 新态未置零不晋升；全部为理论候选，不宣称生产准入或全面物理收敛，默认仍 crv12_306state。
5. 已知问题与未运行项。205 新态跨价态全部缺口；9 个剩余态 legacy 非零但无专门 FAC；14 条缺失分支零占位；7 对等能碰撞受核心正能隙 schema 限制暂不纳入求解表；离网格插值与 log-T 敏感性未做；NIST/McElroy A 差异；实验 E4–E6 与生产准入未做；本机无 3.12 解释器，3.12 由 CI matrix 验证。
6. 接续计划。任务与起始提交：审查固定提交 de25976（后续仅补充文档/架构合规报告）｜Qoder Desktop，推荐 Codex Desktop/`gpt-6.3-astra` 或接手可用同代模型｜`high` 全新只读审查｜核对统一入口/三端一致、bundle 独立恢复、McElroy 证据与截断证据 hash 绑定、250 内部登记/缺口披露、默认不变及文档缺口表｜固定 SHA、证据目录、全量/本地真实数据测试与独立审查记录；本轮实现 Qoder Desktop（宿主未提供可对外版本化模型 ID），不自动合并。


## R2 最终交付与架构冻结（承接已合并的 PR #75）

1. 改动。起点 `24e4c37`。共用速率求值器、资产打包恢复、证据加载、科研工作台文案和三端隔离验收已整改。
2. 能力。两个 McElroy 模型仅允许 15 个表节点，返回温度策略和有证据的截断差异。资产数据与溯源由仓库清单校验。
3. 命令与结果。`python -m scripts.run_r2_mcelroy_truncation --freeze-evidence reports/r2-final-freeze/truncation.json` 复算 36 次，三种截断模型各 12 工况。Python 3.12 与 3.13 定向回归均通过，Ruff、mypy、Markdown、19 项架构守卫和前端构建通过。最终独立三端日志与精确提交的 CI 结论见交付记录。
4. 科学影响。同源 2/12、来源变更 0/12 分列。McElroy45 净通量绝对差随模型、基线和求值策略绑定。1.75 eV 是表节点，1.3 和 1.7 eV 用于拒绝回归。
5. 已知问题。205 新态跨价态数据、7 对等能碰撞、9 个剩余电离态与 14 个缺失 FAC 分支仍见缺口表。原 PR 的远程 Codex 评论报告审查未完成，最终候选另行复审。
6. 接续计划。最终候选提交｜Codex Desktop｜`gpt-6.3-astra`（推荐，实际复审继承会话模型）｜全新独立只读、高推理｜检查恢复原子性、速率门控和证据身份｜最终 SHA、独立三端实跑与双版本 CI 齐备后停止。

## R2.1 科研使用能力完善

1. 改动。起点 `9055045`，新增离线温度、三模型谱和缺口脚本、4 项便携回归及实算手册。冻结的模型文件、速率逻辑、缺口证据与前端均未更改。
2. 能力。四模型从独立资产根恢复。严格、受限及虚拟仪器实跑具有三端导出证据。三模型在共享工况输出完整谱线、布居、200–1100 nm 光谱及亚波段仪器对照。
3. 命令与结果。实际命令见 `docs/R2_1_RESEARCH_WORKFLOW.zh.md`。本地 51 项相关回归、Ruff、mypy、19 项架构守卫和教材校验通过。R2 主线双版本 CI 通过，R2.1 为本地研究提交。
4. 科学影响。对数保形方法在两模型原始节点留一中表现更好，离网格谱维持探索边界。同源截断 2/12、来源对照 0/12 和插值差异分列。
5. 已知问题与未运行项。未在第二台工作站复现；本机从归档软件和干净环境复现。14 缺块、9 态、205 新态和 7 对等能记录在本地证据。现有速率和新温度方法仍分开。
6. 接续计划。固定研究提交｜Codex Desktop｜推荐 `gpt-6.3-astra`｜high，全新独立只读｜核对源有效碰撞强度、留一、详细平衡、实算报告和生产边界｜审查达标后结束专项。若实际科研提出连续温度使用需求，再以本轮证据交负责人决定。

## R2.2 第一阶段整改

1. 改动。对离线原型条件、观测及源表身份进行版本化绑定；更新生产节点警告；缺口排名前重新计算核对四个实算条件；提供轻量哈希索引。
2. 能力。不同方法和观测参数分别产生可追溯身份，异常工况或布居会拒绝用于排序。
3. 验证。定向身份回归、源资产重新求解和固定提交独立复核；完整温度科学评价另按后续专项记录。
4. 科学影响。研究原型与生产冻结策略分开，连续温度生产方案等待负责人批准。
5. 已知问题。来源和插值误差仍待更多工况审查；第二台工作站复现未执行。
6. 接续计划。固定提交｜Codex Desktop｜gpt-6.3-astra（可用性由接手者核实）｜high 全新只读｜校验科学身份与原始证据、提交 CI｜Critical/Required 为零后交负责人决定。

## R2.2 离线研究收口

1. 改动。增加混合节点留一和通量权重、FAC 资产核对和三模型参数扫描入口，补回归及轻量原始数据哈希索引。
2. 能力。可独立运行 990 对及 31,118 对的插值评估，以成对速率保持详细平衡，并生成带计算身份和质量状态的三模型完整光谱。
3. 命令与结果。见 [R2.2 离线流程](../docs/R2_2_OFFLINE_RESEARCH.zh.md)。复算 T03 窄范围 FAC 探针，四个冻结模型从归档恢复，两套 Python 定向回归各 49 项，架构守卫 19 项通过。
4. 科学影响。线性对数温度在部分加权留一中略优；保留三方法结果。离网格敏感性、同源截断 2/12 与来源替换 0/12 独立登记。54 份扫描结果数值通过，38 份按模型适用域保留受限状态。
5. 已知问题及未运行项。生产集成维持待批准。T03 复算未闭合源态能量偏差；8 个其他能级身份未证实，14 缺块与 205 态跨价态数据未闭合。7 对等能只保留离线系数。R2.1 草稿 PR #77 全量远端任务未运行，合并等待授权；本地研究分支单独记录测试。
6. 接续计划。固定研究提交｜Codex Desktop｜推荐 gpt-6.3-astra，实际 ID 待接手者核实，备选当前平台高级模型｜high、全新独立只读｜确认原始源表、混合留一和研究边界｜提交复核意见及本地索引，收口后只根据真实科研条件和负责人决定接续。

## R2.2 定向物理计算进展

1. 改动。新增 FAC 定向 CI 与 T03 审计脚本、等能混合和优先态核查、连续温度离线扫描。结果及哈希保存在本地 reports/r2-2 与 reports/r2-2-offgrid-20261228。
2. 能力。14 分支逐对和批量计算仍缺块，旁路控制产生非零结果。扩充关联组态后 T03 对五个终态各得到八个温度的非零候选，生成 40 个配对三体复合研究系数。
3. 验证。T03 源态能量差 0.436445 eV，前三终态阈值偏差约 1.55–1.59 eV；两个 J=0 和两个 J=2 的终态仍需独立映射，FAC 单位待确认。七对等能共 105 个点独立对照最大差 4.44e-16，平衡残差最大 2.71e-16。新增态优先候选 FAC 得到 203 块，态身份未唯一确定。
4. 科学影响。18 份 McElroy45 离网格真实观测通过数值验收，均标记域外探索。候选尚未进入冻结模型，正式新增过程数为零。
5. 未完成。连续温度正式策略等待负责人批准；未形成可准入的离子化过程，故未装配新模型、未进行 12 工况复验。主线 CI 与本轮固定提交复审另行登记。
6. 接续。固定提交｜Codex Desktop｜gpt-6.1-terra（可用性待核实）｜high 全新独立只读｜核验定向计算、态映射和证据身份｜明确 Critical/Required 与结果边界。

## R3.0 氩 CR 科研工作台交付

1. 改动。统一服务补齐数值验收字段检查和采样不足提示，CLI 与工作台开放像素数，工作台补齐光程、模型详情、布居查询与结构化导出。
2. 能力。四套模型与溯源哈希核验，真实模型贯通 CLI、Python、Web API 与浏览器。完整谱线、模型/工况标识、源谱和虚拟计数可导出。
3. 命令与结果。复算见 [工作台使用说明](../docs/R3_AR_CR_WORKBENCH.zh.md)。Python 3.12/3.13 各 56 项、前端行为 23 项、Chromium 11 项、架构守卫 19 项，Ruff、mypy 和教材校验通过。报告、图稿和截图保存在本地 reports/r3-ar-cr-7741d07。
4. 科学影响。真实固定密度、准中性和受限案例通过数值验收。McElroy45 复算保留 12/12 数值通过与 2/12 同源截断通过，历史来源替换 0/12 单列。离网格 1.4 eV 明确标记为探索。
5. 已知问题与未运行项。实验验证暂缓，连续温度正式策略待批准，T03 与其他候选尚待物理数据准入，R3 远端 CI 未触发。基线 7741d07 常规 CI 通过。
6. 接续。R3 固定提交｜Codex Desktop｜gpt-6.2-sol（可用性由接手者核实）｜high、全新独立只读｜固定复核真实资产与数值、前端和导出证据｜确认 CI、科学边界与发生变更的接口。

## R3.1 前端架构收敛与 CR 科研工作台整合

1. 改动。重构五区导航（默认“氩 CR 模拟”），移除旧 `CRResearchPanel` 重复入口并归档高级/夹具入口；将 CR 模型、草稿、结果、保存运行、复算、对照与扫描纳入 `workbenchState.ts` 共享 `crResearch` 切片；升级 `SpectrumChart`、新增 CR 主工作区/对照扫描/系统高级工作区及共享组件；后端模型目录补充权威 `temperature_nodes_eV` 并同步 OpenAPI 类型；更新前后端测试与文档。
2. 能力。打开即进行 Ar I/Ar II CR 理论计算；模型按科学角色分组，McElroy 仅允许冻结节点，内部模型明确固定 Ar II 密度；结果在参数编辑时标记过期但保留，可保存摘要、刷新后复算核验、导出 JSON/CSV、送入共享光谱分析；同工况模型对照与 Te/ne 扫描逐点调用真实研究接口并显式拒绝不兼容条件；定量光谱图支持悬停读数、缩放/拖拽/重置、线性/对数、多曲线与峰值标记。
3. 命令与结果。`npm --prefix frontend run lint` 0 warning/0 error；`npm --prefix frontend run build` 通过；`npm --prefix frontend test` 28 passed；`npm --prefix frontend run test:e2e` 默认 13 passed / 1 skipped（strict 需 CLI 结果环境变量），配置本地显式资产根与 R3 CLI 结果后 strict 项和真实 McElroy45 CLI/API 对照项通过；`.venv/Scripts/python.exe -m pytest tests/test_r2_architecture.py -k catalog` 2 passed；19 项架构守卫 failed: 0；`docs/textbook/verify_textbook.py` 0 broken links / 0 missing anchors；`mypy src backend` 535 files 0 issues；`python -m arspectwin.verify` 通过（后端专项 43 passed、Ruff/mypy/前端 lint/build）。
4. 科学影响。前端不重算科学量，不硬编码模型白名单或冻结节点；运行前后分离数据可用性、数值验收、物理适用性/证据状态，完整 SHA/来源/许可/长警告折叠；未通过判据和警告透明显示；不改变求解物理、默认模型、冻结证据或实验验证边界。
5. 已知问题与未运行项。默认 CI 环境缺少 strict CLI 结果时 strict E2E 仍按设计跳过；本轮未自动合并 PR，未修改连续温度正式策略、T03/205 态等未闭合物理数据；本地 `localStorage` 仅保存摘要，完整结果跨刷新需复算重建。
6. 接续计划。R3.1 提交｜Codex Desktop｜推荐 gpt-6.3-astra（可用性由接手者核实）｜high、全新独立只读｜核对共享状态、真实 CR 计算/保存复算/对照扫描与科学边界｜确认无重复入口、默认模型未变、真实资产 E2E 与截图证据后决定是否合并。

## R3.1.1 CR 科研工作台可靠性与产品可用性收敛

1. 改动。循环/归约与二分/像素包络采样重构 `SpectrumChart`；新增后端 `runs/cr_research` 完整归档与统一运行清单接入；拆分 CR state/controller/planner/views；实现精确参数、独立比较计划、准中性 Te 扫描、扫描关系图、模型跃迁表与 NIST 峰位识别分离、谱线表状态重置与说明、桌面截图布局。
2. 能力。300,001 点与三模型 144,003 点叠加稳定渲染且保留峰值/弱线；完整结果可保存、刷新恢复、独立复算并区分身份/数值/质量/来源，不覆盖原归档；固定 ne Te/ne 与准中性 Te 扫描全部可用；全耦合与内部模型禁止错误同工况比较；NIST 峰位识别仅识别不宣称反演。
3. 命令与结果。`npm run lint` 0/0；`npm run build` 通过；`npm test` 43 passed；Chromium 默认 18 passed / 1 skipped（19 项），显式资产根真实 McElroy45 对照 2 passed；`pytest tests/test_r3_1_1_cr_archive.py tests/test_r2_architecture.py` 22 passed（归档 6 项）；Ruff/mypy 536/19 项守卫/`arspectwin.verify`/教材通过；真实 CLI/API 无不一致字段且归档 verify=true。
4. 科学影响。不改物理公式、冻结数据集/默认模型/McElroy 节点策略/2-12 截断结论；前端不重算科学量；结果质量按结果自身模型身份展示；比较/扫描导出保留独立身份与差异，不以软件通过替代物理适用域或实验验证。
5. 已知问题与未运行项。保存端点会权威重算一次；复算验证状态为会话内且不写回归档；对照/扫描批量归档仅 JSON 导出；严格域真实资产 E2E 依赖本地显式资产根与 CLI 结果环境；独立审查/远端 CI 待固定提交后执行。
6. 接续计划。R3.1.1 固定提交｜Codex Desktop｜推荐 gpt-6.3-astra（可用性由接手者核实）｜high、全新独立只读｜核对归档完整性/复算语义/扫描与比较边界/绘图性能及真实资产证据｜确认 Critical/Required 清零与 CI 后决定是否合并。

## R3.1.2 氩 CR 工程终审与 R4.0 复算准备

1. 改动。扩展峰位识别请求到原始 300,001 点。加强归档读取与下载的身份核验、保存与删除的整目录切换，统一清单列出已验证文件的字节 SHA-256。
2. 能力。轻量摘要分页和按清单筛选幂等保存，完整下载有独立校验。旧 1.0.0 归档可读。
3. 命令与实测。真实默认谱、最大网格、窄谱和仪器期望计数由诊断 API 验证。100 份工程归档测试见 [终审说明](../docs/R3_1_2_CR_ENGINEERING_CLOSURE.zh.md)。Ruff、mypy、19 项架构守卫和项目验证入口已通过。
4. 科学影响。现有峰检阈值和适用域照常生效。候选归属以线表为依据。R4.0 冻结节点复算和诊断方法已登记，物理策略尚未调整。
5. 验证边界。完整本地套件与最终固定提交的远端 CI 分开记录。工程测试归档及原始科研结果留在本地。负责人决定合并。
6. 接续。R3.1.2 固定提交｜Codex Desktop｜gpt-6.2-sol，实际模型由接手者核实｜全新只读，high｜核对峰位原始数组和归档完整性｜关闭阻塞项与最终 CI。合并后依 [R4.0 方案](../docs/R4_AR_CR_RESEARCH_PLAN.zh.md) 由 Codex Desktop、gpt-6.2-sol、high 可写模式执行，验收三模型公共条件及可辨识性证据。

## PR #80 NumPy 类型检查整改

1. 改动。quality 安装为 NumPy 2.5.5 增加独立 CI 约束。
2. 能力。固定通过版类型声明，保留现有 mypy、覆盖率与架构检查命令。
3. 实测。fd5025a 的同环境仅切换 NumPy 后，2.5.5 类型检查通过，2.6.0 复现 GitHub 同类错误。详细日志位于本地 reports/r3_1_2_closure/numpy-mypy-fd5025a。
4. 科学影响。软件安装范围和物理计算代码未修改。未过滤测试继续使用项目正常解析的 NumPy。
5. 待验收。固定整改提交的 Python 3.12/3.13、前端及未过滤 CI，均记录最终通过和跳过情况。
6. 接续。PR #80 固定提交｜Codex Desktop｜gpt-6.2-sol，实际模型由接手者核实｜全新只读，high｜复核约束范围和验收证据｜负责人批准后才合并。

## R4.0 首批科研复算与冻结模型来源审计

1. 改动。新增 scripts/r4_audit_model_sources.py 与来源审计工作流说明。审计读取已验证的模型及溯源，只输出本地过程元数据。
2. 能力。三模型公共网格复算，补充温度节点、关键线比与虚拟仪器可辨识性。区分来源标签变化和节点详细平衡残差。
3. 命令与结果。主线 52439452824 通过。项目本地 reports/r4-ar-cr-f534d87 保留运行脚本、54 份观测、ColRadPy 同矩阵对照和四套来源矩阵。Ruff、8 项定向测试与教材校验通过。
4. 科学影响。27 工况数值验收通过，8 域内、19 受限。独立同矩阵证据限定于 45 态及 250 态 Ar II 内部单工况。四套资产和物理准入保持原登记版本。
5. 已知问题。OPEN-ADAS 书面系统集成与分发权利待核。间接衍生链路、新跨价态过程、ADF11/15 定量基准尚未验收。
6. 接续。当前 R4 审计与报告｜Codex Desktop｜gpt-6.2-sol，实际模型由接手者确认｜high、只读审查后由可写科研会话接续｜优先 T03 的态映射和 T22 分支｜门槛为许可、同条件独立复算与版本化证据。

## R3.2 架构治理与代码仓库整理（2026-12-29）

1. **改动**：
   - Phase 0：在 `chore/r3-2-architecture-consolidation`（起点 `main @ 1c052d0`）冻结本地基线 `reports/r3_2_baseline/`，新增 `docs/R3_2_REPOSITORY_INVENTORY.json`（49.9 KB）、`docs/decisions/ADR-0031-*.md`、`docs/decisions/ADR-0032-*.md`，更新 `docs/R4_DATA_PROVENANCE_WORKFLOW.zh.md` 消除 D3 术语冲突，逐字节归档 4 份核心管理文档 R2 之前历史至 `docs/history/`（体积 ~1,342 KB → ~42 KB，-96.9%）。
   - Phase 1：保留 `src/arspectwin/cli.py` 为普通文件薄入口（满足 `m2_archive_compatibility.py` 字节校验），201 命令拆入 `src/arspectwin/cli_commands/`；`backend/virtual_lab.py` 保留外观协调器（含 `@property dispatcher/archive_root` 与 Check 18 守卫方法），拆出 `virtual_lab_schemas` / `virtual_lab_cache` / `virtual_lab_synthesis` / `virtual_lab_archive`；`backend/routers/scene_lab.py` 拆出 4 个子路由与 `scene_lab_deps.py`（兼容测试 monkeypatch）。
   - Phase 2：`frontend/src/hooks/workbenchState.ts` 拆为 `types/workbenchState.ts`、`state/workbenchReducer.ts`、`controllers/workbenchController.ts` 与薄重导出；消除 4 组模块级环（`kinetics.closure <-> reduced`、`m1_width_profile_figures <-> run`、`m1_planned_exposure_atlas <-> figures`、`m1_archive_readers <-> m1_session_archive`），收紧 `audit_package_imports.py::HISTORICAL_CYCLIC_IMPORTS`（`module_cycles` 6 → 2）。
   - Phase 3：决策 1A（`pyproject.toml` 许可统一为 MIT，代码与第三方数据许可分离）、Ruff `target-version = "py312"`（忽略 `UP040/UP046/UP047` 避免不安全泛型语法变更）、决策 4A（`src/arspectwin/web.py` 与 `Start-ArSpecTwin-Fullstack.ps1` 默认仅校验 `dist/index.html + dist/assets/`，显式 `--setup/--build` 才安装构建）、新增 `configs/models/cr_source_rights_v1.0.0.json` 并去硬编码 `scripts/r4_audit_model_sources.py`。
2. **能力**：软件外部契约零变更（CLI 201 命令树、OpenAPI SHA-256、代表性正演数值哈希与冻结 `contract_v2.py` blob 全部零漂移），显著降低后续 R4 科研开发与智能体接管成本。
3. **命令与实测结果**：最终验收运行记录见 [R3.2 报告](../docs/R3_2_CONSOLIDATION_REPORT.zh.md) 与本轮最终汇报（`ruff check .`、`mypy src backend`、`audit_package_imports --check`、`check_architecture_compliance` 19/19、`verify_textbook.py`、前端 `lint / build / test`、定向 pytest）。
4. **科学影响**：无。默认模型保持 `crv12_306state`，未修改任何物理公式、默认假设、常数、拟合边界、冻结数据集或 `EXP-AR-v1.0.0` 实验门禁。
5. **已知问题与未运行项**：剩余 2 组历史 M1 模块环与 6 包 SCC 受 `PARAMETER_ORDER` 约束保留于棘轮白名单；`workflows/serve*.py`（31 个）与 `pyproject.toml` `data-files` 遗留条目仅分类未删除（待负责人批准）；依赖本地授权/原始数据的测试（`local_reports` / `local_raw_data` / `local_processed_data`）不计入普通 CI。
6. **接续计划**：任务与起始提交：`R3.2 固定提交（分支 chore/r3-2-architecture-consolidation）`｜智能体或平台：`Codex Desktop 或 Antigravity 全新只读会话`｜具体模型名或 ID：`Gemini Neon (High) 或 GPT-6.2 Sol（由接手者核实实际 ID）`｜工作模式与推理档：`独立只读审查、high`｜选择理由：`需独立核验冻结契约未改动、19 项架构守卫未被放宽、历史证据零丢失与 CLI/API/数值零漂移`｜交付与验收：`Critical=0、Required=0 且远端 Python 3.12/3.13 + frontend CI 全绿后再由负责人决定合并 main`。

### R3.2 贯通闭环补强（2026-12-29 `/goal`）

1. **改动**：
   - 抽离 `backend/virtual_lab_observation.py`（392 行），`backend/virtual_lab.py` 降至 928 行，保留 `VirtualLabService._verify_parent_source_run` 与 `_observe_with_entry` 直接调用（Check 18 零退化）。
   - 升级 `docs/R3_2_REPOSITORY_INVENTORY.json` 为 v2 真实静态调用关系扫描（246.5 KB，`scripts/` Active 36 / Research 205，`workflows/` Active 57 / Research 121 / Legacy 45）。
   - 新增 `DataLayer`（D0–D3）映射至 `src/arspectwin/atomic/data_hub/models.py`，新增薄外部验证契约 `src/arspectwin/simulate/external_verification.py` 与单测 `tests/test_r32_data_layers_and_external_verification.py`。
   - 同步更新 `docs/provenance/DATA_LICENSES.en.md`、`docs/launch_scripts.zh.md`、`docs/MANUAL.zh.md`、`docs/project_status.en.md`、`docs/README.md`，新增 `docs/history/README.md`。
   - 修复全量 pytest 揪出的 3 处兼容性细节：`scripts/r4_audit_model_sources.py` 的 `audit_model(..., source_rights=None)` 默认加载配置与 `default_audit_model_ids`；`backend/virtual_lab_observation.py` 移除 `TYPE_CHECKING` 反向导入以消除新增环；`backend/routers/scene_lab.py` 重导出 `load_cr_research_model` / `run_cr_research_spectrum` 兼容 `test_r3_1_1_cr_archive.py` monkeypatch。
2. **能力**：完成 R3.2 全部 5 项深化缺口补齐与全量实测闭环。
3. **命令与实测结果**：
   - `ruff check .`（`py312`）：0 错误；`mypy src backend`：0 错误（570 文件）。
   - `audit_package_imports --check`：V0.3/L0–L6 通过，`module_cycles` 6 → 2。
   - `pytest` 全量 CI 等价过滤 + 覆盖率 JSON：初轮 **4,058 passed, 40 skipped, 429 deselected**；修复上述 3 处兼容性后，复跑受影响 7 个测试文件共 **49 项（48 passed + 1 沙箱硬链接用例在沙箱外 1 passed）**，全部通过。
   - `check_architecture_compliance --coverage-json reports/r3_2_baseline/r32-coverage.json`：**19/19 通过（Check 15 为真实 `measured` 模式，应用入口覆盖 16/16）**。
   - `verify_textbook.py`：PASSED（23 core md, 18 labs, 0 broken links, 0 missing repo anchors）。
   - CLI 实测：`arspec.exe info`、`arspec.exe cr-models`、`python -m arspectwin.cli --help` 通过；201 命令树、OpenAPI SHA-256 与数值基线零漂移。
   - Playwright E2E：**18 passed, 1 skipped**（唯一 skip 为需显式 CLI 环境变量的 `strict` 项）。
   - 本地真实 4 套冻结模型 `r4_audit_model_sources.py` 实跑：`r4_audit_exit=0`（29 秒）。
4. **科学影响**：无。默认模型保持 `crv12_306state`，冻结 `contract_v2.py` blob 保持 `7a450905fba892d1a7f920458a69256384c46160`。
5. **已知问题与未运行项**：依赖本地授权/原始数据的 marker 用例不计入普通 CI；遗留 `serve*.py`（31 个）与 `data-files` 仅登记未删除；待独立只读审查与远端 Python 3.12/3.13 + frontend CI。
6. **接续计划**：立即在本会话启动全新 `research` 子智能体执行固定提交独立只读审查。

### R3.2 固定提交独立只读审查结论（2026-12-29）

- 审查对象：固定提交 `3fb7d17`（基线 `main @ 1c052d0`，提交链 `c52e410` → `085c4f1` → `699c87e` → `7439271` → `3fb7d17`）
- 审查方式：全新独立只读 `research` 子智能体（`1097a01f-16f6-4f15-96cb-0a515db60a8d`）
- 结论：**APPROVE**（**Critical: 0 / Required: 0 / Suggestion: 3**）
- 已核验冻结不变量：`contract_v2.py` blob `7a450905fba892d1a7f920458a69256384c46160`、`pyproject.toml` `version="0.9.3"` 与 `data-files` 完整、`workflows/serve*.py` 零删除、`scripts/check_architecture_compliance.py` 未放宽、`scripts/audit_package_imports.py` 棘轮仅收缩（`module_cycles` 6 → 2）、19/19 架构守卫通过（Check 15 `measured`）。
- 3 项非阻塞建议留待后续迭代：`models.py` 增一空行；`external_verification.py` 可考虑让 `model_comparison` 也禁止 `validates_physical_data_truth=True`；`docs/history/README.md` 可补充基准提交 SHA `1c052d0`。
- 接续建议：`R3.2（本地待合并）`｜由项目负责人决定是否推送分支、开启 PR 并跑远端 Python 3.12/3.13 + frontend CI，通过后合并至 `main`；合并后即可在干净主线上独立推进 R4 科研模型闭环。

## R4.1 氩 CR 光谱正演

1. 改动。给现行 CR 请求增加显式源谱策略，沿同一算子生成源谱及可选仪器结果。归档仍支持旧请求和观测身份。加入标准批量配置和摘要校验式断点续跑。
2. 能力。工作台默认理论源谱，支持固定电子密度、准中性、棒谱、源谱、价态分谱、峰值归一化、同网格叠加和完整导出。波长为真空坐标，谱线目录保留原始介质。
3. 命令与结果。`cr-restore` 从独立资产目录恢复并核对四套模型。 `scripts.r4_forward_batch` 计算 48 个工况并完成哈希验收式恢复；27 个既有工况在单线程环境与 R4.0 布居、源谱和判据逐项一致。真实标准工况与测试证据在本地 `reports/r4-1/`。
4. 科学影响。48 工况通过数值门禁，有限适用域 8、受限 19、域外 21。准中性和固定密度各有一个有限域标准工况，第三个受限案例保留既有 8 项未通过判据。粒子密度相对误差最大约 1.54×10⁻¹⁵，矩阵归一化残差最大约 9.95×10⁻²⁰。
5. 已知问题。复核历史 FAC 原始资产，14 个分支仍缺，9 个缺口态仍需独立数据验证，T03 的 5 个终态候选需核验映射和单位。7 对等能碰撞的 15 节点独立混合复验通过，正式契约与 205 个 Ar II 新态的跨价态连接待审。ColRadPy 在 `3015683` 上重跑 45、250 态内部单工况对照。此次正演验收限于光学薄、均匀稳态线发射。未过滤回归的旧 M1/M2 本地资产和兼容清单仍有阻塞。
6. 接续。R4.1 固定候选提交｜Codex Desktop｜GPT-6.2 Sol（实际 ID `gpt-6.2-sol`）｜high、全新独立只读审查｜核对旧归档与科学身份、真实四端输出与失败记录｜通过后由负责人决定是否进入下一阶段。数据核验可交给 Antigravity Gemini Neon（High，账号可用性待核，备选 Codex Desktop GPT-6.2 Sol high），用可写的离线科研会话提交 T03/T22 映射、单位与单因素验证证据。

验收记账。定向 58 项、浏览器 21 项、前端 44 项、Ruff、mypy 与实测架构守卫 19 项通过。未过滤回归 4373 通过、38 跳过、80 失败、62 错误，主要为历史本地归档及数据身份。常规筛选在单线程执行，4085 通过、38 跳过、429 排除、1 失败。该历史 CR v1 用例的单线程差异已复现，双线程定向复跑通过，保留既定容差。已有 990 对、31,118 对的连续温度离线评价重跑完成，12 个离网格准中性试算通过数值检查，正式节点策略仍保留。本地报告与日志在 `reports/r4-1/`。

## R4.1 独立复审与历史回归复验

1. 改动。修复源谱身份对高精度状态输入的碰撞。旧舍入身份仅允许读取已有归档，新保存使用严格身份检查。
2. 能力。保留旧请求和旧归档读取。旧归档无法证明历史舍入以下的精度，旧条件身份契约保持不变。
3. 命令与结果。`fd062dd` 固定提交独立只读复审 Critical=0、Required=0。定向 27 项、真实资产浏览器 2 项、Ruff、mypy、教材和实测架构 19 项通过。双线程常规回归 4091 通过、38 跳过、429 排除。未过滤回归 4378 通过、38 跳过、80 失败、62 错误。
4. 科学影响。未改求解器、物理公式、冻结模型、默认模型或科学门槛。真实资产 CLI、API、浏览器导出对照通过。
5. 已知问题。142 个失败或错误与上轮完全一致。124 条文件不存在记录，兼容清单无法从缺失的历史诊断产物重建；四份旧 NGFSRDW 原始字节未找到匹配哈希。单线程 CR v1 差异仍保留原容差。全量验收受阻。日志在本地 `reports/r4-1-review/`。
6. 接续计划。由负责人决定是否推送 `fd062dd`。如需未过滤全绿，先提供原始历史归档及匹配哈希的数据。建议 Codex Desktop GPT-6.2 Sol（`gpt-6.2-sol`，实际可用性由接手者核实）high 可写模式恢复后复跑；再由全新只读会话核对固定提交与证据。不得覆盖冻结数据。

## R4.2 氩等离子体物理模型完善与可信正演能力扩展

1. 改动。基线 `main@53096b6`，分支 `feat/r4-2-physics-and-domain`（负责人决策 `1A 2A 3A 4A`）。新增 L1 `continuous_temperature.py`（版本化连续 $T_e$ 求值）、L6 `cr_broadening.py`（`physical_voigt_v1` 本征展宽）、L0 `collisional_mixing` 零能隙契约、`cr_research.py` 波长分辨体发射系数与气压/ $T_g$ 状态契约、`r4_forward_batch.py` 实现版本绑定、`FacBackend` UTF-8 容错、OpenAPI 生成类型及前端统一“氩 CR 模拟”工作区同步。不改 4 套冻结模型资产、默认 `crv12_306state`、`EXP-AR-v1.0.0` 或 `contract_v2.py`。
2. 能力。支持冻结节点与连续 $T_e$ 研究候选（`continuous_upsilon_logte_v1` / `continuous_upsilon_te_v1`）、独立体发射系数 $\varepsilon_\lambda$ （ $\mathrm{W\,m^{-3}\,sr^{-1}\,nm^{-1}}$ ）、`physical_voigt_v1` 窄窗物理展宽、重粒子/双温理想气体气压换算、批处理缓存版本防错，以及 ColRadPy 1.1 / OPEN-ADAS ADF11 外部验证记录。
3. 命令与结果。`scripts.r42_audit_continuous_te`（560 态节点误差 `0.0`，128,345 对激发详细平衡残差 $2.22\times 10^{-16}$ ，1,178 对电离/TBR 残差 `0.0`，12 个离网格准中性/固定 $n_e$ 求解通过）；`scripts.r42_fac_missing_branches_run`（WSL FAC 1.1.5 实跑 8.34 s，208/240 非零 CI 块，C 源码证实打印单位 $10^{-16}\,\mathrm{m^3\,s^{-1}}$ ）；`scripts.r42_single_factor_zero_gap`（最大布居 L1 差 $1.60\times 10^{-10}$ ）；`scripts.r42_rank_205_ar2_states`（205 态发射占比 6.25%–32.66%）；`scripts.r42_external_verification`（ColRadPy 1.1 250 态 6 工况 L1 差 $4.48\times 10^{-16}\text{--}1.17\times 10^{-15}$ ；OPEN-ADAS ADF11 `strict-fixed` Ar II/Ar I 差 `-0.125 dex`）；`scripts.r42_check_continuum_and_tau`（745–820 nm 最大 $\tau_0 \le 3.14\times 10^{-3}$ ，检出 3 条弱反转线）；`scripts.r42_domain_atlas` 完成。`ruff check .`、`mypy src backend`（572 文件）、`audit_package_imports --check`、前端 `lint`/`build`/`test`（44 项）与 `verify_textbook.py` 通过。
4. 科学影响。冻结模型与历史结果保持零漂移。连续 $T_e$ 候选绑定独立身份且不继承冻结节点有限适用域；7 对等能态与 T03（单位已证实、待 0.44 eV 能量排序人工复核）以独立本地候选保存于 `outputs/r4-2-candidates/`；半经验斯塔克项默认关闭。
5. 已知问题与未运行项。未过滤全量测试中的 142 项历史 M1/M2 本地资产阻塞未动；14 条缺失 FAC 分支需多组态 CI/自电离计算；205 个新增 Ar II 态尚未装配 765 态跨价态模型；本轮未推送或开 PR。
6. 接续计划。R4.2 最终固定提交｜全新只读会话（`research` 子智能体或 Codex Desktop 独立只读）｜`Gemini Neon (High)`（备选 `gpt-6.2-sol` high）｜独立只读审查｜核对详细平衡、物理展宽、气压 EOS、来源许可边界及 R4.1 兼容性｜Critical=0、Required=0 后交负责人决定合并与候选准入。

## R4.2 候选模型登记与 PR 授权（2026-12-29）

1. 改动。按负责人决策 `1 登记 2 批准 3 授权`，在 `configs/models/cr_model_registry_v1.0.0.json` 与 `configs/models/cr_data_manifest_v1.0.0.json` 登记 `crv13_mcelroy250_r42_zero_gap_candidate`（250 态、62250 过程）与 `crv13_mcelroy45_r42_t03_candidate`（560 态、260089 过程），在 `src/arspectwin/simulate/cr_research.py` 将两者加入 `MCELROY_MODEL_IDS`，补充注册表回归测试并更新 R4.2 报告与 `TASKS.md`。
2. 能力。两套 R4.2 经批准本地研究候选可通过 `list_cr_research_models()` 与 `arspec cr-models` 发现，暴露 15 个冻结温度节点与显式 SHA-256 哈希校验，且不继承父模型主适用域。
3. 命令与结果。待本轮 `ruff`、`mypy`、`audit_package_imports`、`verify_textbook`、定向 `pytest`、`arspec cr-models` 与前端检查完成后核对输出。
4. 科学影响。4 套冻结模型资产、默认 `crv12_306state`、`EXP-AR-v1.0.0` 与 `contract_v2.py` 保持零改动；新候选 `evidence_summary` 为 `null`，`production_admission` 为 `false`，T03 约 0.44 eV 能量排序偏移已在注册表披露。
5. 已知问题与未运行项。未过滤全量测试中的 142 项历史 M1/M2 阻塞维持独立登记；新候选仍为本地资产（`local_only: true`），远端 CI 无法加载本地数据文件，须以本地实测与注册表测试共同佐证。
6. 接续计划。`feat/r4-2-physics-and-domain` PR 审阅与远端 CI｜Codex Desktop 或 Antigravity｜`gpt-6.2-sol`（备选 `Gemini Neon (High)`）｜独立只读审查（high）｜核对 R4.2 PR diff、CI 绿灯与候选登记边界｜待负责人确认后手动合并，不自动合并。


## PR #85 整改与 R4.3 首轮实测

1. 改动。Voigt 改为有限窗口积分并保留窗外线翼，平坦高斯仪器按卷积后的线宽采样。浏览器规范化请求时保留连续温度、气压、气体温度和状态方程。归档复算对旧结果兼容两个缺省发射系数字段。
2. 能力。候选资产可在显式资产根恢复。真实浏览器运行通过连续温度、气压和窄窗 Voigt 仪器观测链路。连续谱和有符号线中心光学厚度已有离线诊断数据。
3. 命令与结果。48 个 R4.1 历史工况逐项严格对照通过。ColRadPy 1.1 实际解析 ADF04 和求解六工况，同矩阵布居 L1 差最高约 1.50×10⁻¹⁵。用 ColRadPy 自身速率组装时最高约 4.98×10⁻⁶。本地证据在 reports/r4-3。
4. 科学影响。六个离网格工况分别比较两种插值和 C10、E15、E20。两种策略均无工况通过全部截断判据。两种策略的 300–900 nm 谱带最大差约 1.06%，同策略更换数据来源时最大约 79.5%。
5. 待核。扩展 FAC 计算得到 389 个 Ar II 到 Ar III 与 1342 个 Ar I 到 Ar II 的非零电离块，另有辐射复合和自电离输出。L027 与 L025 的最近 FAC 候选重合，T03 扩展组态能量相对 NIST 偏移 0.779 eV。14 条缺失分支中 9 条的候选映射下出现非零块，尚需确认态身份。本轮新准入过程数为 0。
6. 接续计划。PR #85 的最新固定提交｜Codex Desktop｜gpt-6.2-sol｜全新只读 high｜核对四项审查、真实复算和远端 CI。后续由同模型 high 可写科研会话检查 FAC 的 LSJ 变换、母态映射和速率灵敏度，形成独立候选与验收证据。

## R4.3 证据收口

1. 改动。适用域入口核对归档及回放身份，来源审计绑定实际配置字节，外部报告拒绝同源哈希冲突。
2. 能力。分别记录历史回放与当前重算，工作台显示截断证据和实验验证边界。
3. 命令与结果。48 条历史记录核对、1 条当前复算、严格与受限 CLI/API、3.25 eV 节点检查通过。定向 15 项、前端 45 项、Ruff、mypy 与构建通过。
4. 科学影响。冻结模型及门槛不变，McElroy45 同源截断仍为 2/12，模型比较不构成实验验证。
5. 已知问题。未运行全库与全量浏览器，历史 142 项缺资产问题独立保留。详细结果保存在本地 reports/r4-3-local。
6. 接续计划。本轮验收完成后停止，不推送或合并。若负责人开启独立审查，可用 Codex Desktop 的只读 high 模式，具体模型 ID 由接手者核实，依据固定提交及本地核验清单审查。

## R4.4 氩 CR 模型与原子动力学

1. 改动。补齐外部验证条件身份与资产哈希。接续已有光学诊断工作区，新增本地 Ar II 分级网络及 FAC 锚点对照。
2. 能力。最大对照 585 态、262939 个过程，本轮扩展 2850 条内部速率和 1259 条辐射跃迁。另建 3 条跨价态 FAC 研究过程及 2 条基态 RR 替代率。
3. 命令与结果。分级对照各六点通过数值验收。真实 Python、CLI、API、浏览器及保存后复算通过。36 项定向测试与 45 项前端测试通过。物理指标与引用见 [R4.4 实测](../docs/R4_4_AR_CR_CLOSURE.zh.md)。
4. 科学影响。585 态增强部分 Ar II 可见跃迁，现有 2/12 的冻结截断通过工况仍独立适用。ADF11 低密度偏差只部分由基态 RR 替换解释。
5. 已知问题。FAC 高贡献态端点、T03 通往 Ar III 的路径和 14 个历史缺口未获得准入。全库回归、宽带热 Voigt 优化、新对照目录恢复和独立实验未完成。
6. 接续计划。R4.4 本地最终提交｜Codex Desktop｜gpt-6.2-sol，接手者核实模型 ID｜全新独立只读 high｜核对三类物理对照、来源、批准边界与 CI｜待 #85、#86 审查和负责人批准后按依赖顺序处理。

## R4.5 氩跨价态动力学与复合级联

1. 改动。R4.4 审查整改保存通道排除记录、T03 阈值与权重及真空 ADF15 绑定。R4.5 本地分支加入通量预算、两套 FAC 网格对照、截断复算和 Top-25 研究变体。
2. 能力。按逐态及机制量化回流，识别 811.75 nm 主要级联路径。可从本地恢复、计算、导出及归档复算 585 态变体。
3. 命令与结果。Ruff、mypy、31 项定向 pytest、45 项前端单测、前端 lint/build、两个真实 Edge 场景及教材检查通过。72 次截断求解通过数值验收，物理判据结果见 [R4.5 实测](../docs/R4_5_RECOMBINATION.zh.md)。
4. 科学影响。两档固定密度的净中性氩通量余额闭合。三条 FAC 速率完成敏感度研究，低密度与 ADF11 的差距仍须解释。现有冻结节点截断证据为 2/12。
5. 已知问题。两条 FAC 通道未达网格稳定，3d 次母态未输出独立 RR 块，新增 25 态的跨价态覆盖为 0/25。未过滤全量与实验验证仍未执行。
6. 接续计划。R4.5 本地固定提交｜Codex Desktop，gpt-6.2-sol（实际 ID 由会话核实）｜全新独立只读 high｜验证源项解耦、FAC 阈值及工作台证据｜交付缺口清单。后续高精度 FAC 复算用可写 high，先按母态分段验证径向网格，并追查 3d 电子激发和 E1 分支。

## R4.5 独立审查整改（2026-12-30）

1. 改动。修复 `scripts/r45_recombination_budget.py` 的 `neutral_shell()`，显式解析 5 个按主量子数分组的 Rydberg 超能级（`n=5_6` / `n=7_10`）并在单因素减半对照中单列一组；补充 7 个参数化单测；重跑通量预算并更正 `docs/R4_5_RECOMBINATION.zh.md` 的壳层占比、减半速率数与 Ar II 增量及 3d 激发能差；将 R4.5 未入库产物备份到主仓库 `outputs/r4-5/`。
2. 能力。超能级不再因回退匹配内壳主量子数而被误归入主量子数小于 6 的低激发态组，低密度回流壳层归因与单因素 RR 灵敏度口径恢复一致。
3. 命令与结果。`ruff check --no-cache .`：`All checks passed!`；`mypy src backend`：`Success: no issues found in 572 source files`；定向 pytest（`test_r44_research_controls.py`、`test_r43_evidence_closure.py`、`test_r43_optical_diagnostics.py`、`test_r42_physical_broadening_and_state_contract.py`）：`38 passed`；`verify_textbook.py`：`PASSED: 23 core markdown files, 18 labs (executed=False), 0 broken links, 0 missing repo anchors`；重跑 `scripts.r45_recombination_budget` 输出 `outputs/r4-5/recombination-budget-reviewed.json`（SHA-256 `39d486316dd564f3c0b10480a210bddc8e528acb01c663135ef85582adcbcf6c`）退出码 0；`outputs/r4-5/` 备份至 `D:/Dev/Projects/ArSpecTwin/outputs/r4-5/`，96 个文件、4,505,155,174 字节，逐文件 SHA-256 与源树一致，树清单 SHA-256 `78bef2af7823fd0da9c5063132b21af45003534465131223e36690b285330f07`。
4. 科学影响。冻结模型、默认模型与科学门禁未改；总回流、机制占比、811.75 nm 归因与截断判据不变。显式低激发态份额由 59.98% 更正为 56.51%；5 个超能级单列（`n=5_6` 0.36%、`n=7_10` 3.12%，合计 3.48%）；显式 Rydberg 份额更正为 9.50%；低激发态减半组由 202 条降为 192 条、Ar II 增量由 0.09039 改为 0.08315 个百分点，新增超能级组 10 条、0.00370 个百分点；3d 激发能差更正为 0.95 eV。
5. 已知问题与未运行项。FAC RR 网格稳定性、高贡献 Ar II 态跨价态补全、截断收敛与全量非过滤测试仍未解决；整改提交尚待全新独立只读复审。FAC 与实验等本地受限计算未在本轮重跑。
6. 接续计划。R4.5 整改提交｜全新只读会话｜Antigravity 高级只读模型（实际 ID 由接手者核实；备选 Codex Desktop `gpt-6.2-sol`）｜独立只读审查 high｜核对 `neutral_shell()` 超能级分组、7 个参数化单测、报告数值更新与 `outputs/r4-5/` 备份哈希｜Critical=0、Required=0 且 CI 全绿后由负责人决定合并 PR #88，再按 R4.6 计划从合并后的 `main` 拉起任务分支。

## R4.6 氩原子动力学关键通道补全与物理收敛（2026-12-30）

1. 改动。分支 `codex/r4-6-excitation-fac-closure`（基线 `main@ae6282f`）。加固 `fac_backend.py` 的 RR Maxwellian 严格质量门禁与独立积分/尾界核对；新增 `scripts/r46_keyline_excitation_audit.py`、`scripts/r46_fac_convergence.py`、`scripts/fac_inputs/r46_segmented_rr.py`、`scripts/r46_cross_charge_assembly.py`、`scripts/r46_convergence_reassessment.py` 与 `tests/test_r46_kinetics_and_fac.py`；新增 `docs/R4_6_EXCITATION_AND_FAC_CLOSURE.zh.md` 并更新 `tasks/plan.md`、`TASKS.md`。
2. 能力。可按源项非负分解 811.75/750.59 nm 的直接流入与最后边界来源；严格拒绝负截面/非单调网格并区分未计算、打印零和正速率；可复核 FAC 分段重叠与 E1 候选同工况数值对照；跨价态映射缺少 LSJ 证据时给出明确未准入状态。
3. 命令与结果。`ruff check --no-cache .`：`All checks passed!`；`mypy src backend`：`Success: no issues found in 572 source files`；定向 pytest（`test_r46_kinetics_and_fac.py`、`test_r44_research_controls.py`、`test_r43_evidence_closure.py`、`test_r43_optical_diagnostics.py`、`test_r42_physical_broadening_and_state_contract.py`）：`44 passed`；`verify_textbook.py`：`PASSED: 23 core markdown files, 18 labs (executed=False), 0 broken links, 0 missing repo anchors`；`audit_package_imports --check`：V0.3 与 L0–L6 边界通过。WP 脚本实跑：keyline-audit（3 工况，811 等效系数 4.0298e-20/3.7807e-20/3.2487e-18 m³/s，ADF15 比值 16.77/15.10/12.22；3d→4p 候选单因素 −0.085%/−5.999%/−1.012%）；fac-convergence（96 点三分段均成功，重叠差 0.557% 与 99.77%，重叠门禁失败；32 点表 0/31 通过积分一致性，64 点表 31/31；`ArII:T02→F021` 无块）；cross-charge-audit（四态候选数 6/3/2/5，准入 0）；convergence-reassessment（3 模型 × 6 工况全部数值接受，E1 候选在 1 eV/10¹⁸ 使 811.75 nm −7.35%，Top-25 在 2 eV 使 450–650 nm +19.83%）。本地产物均在 `outputs/r4-6/`。
4. 科学影响。冻结模型、默认模型、资产与门禁未改。811.75 nm 主要直接通道仍是 3d 态级联，F021 的 3d→4p E1 复算较冻结低约 41.5%，高密度可解释约 −7% 线强但未闭合 ADF15 的 12–17 倍差异；F021 基态激发率与 AKD82 FAC 表逐位一致但能级标定差 1.0926 eV。严格 RR 门禁确认 32 点表不达独立积分一致性，分段网格改变 FAC 内部求解，不能准入。新增 Ar II 态跨价态映射未获 LS 项混合证据，过程准入仍为 0。
5. 已知问题与未运行项。未过滤全量与真实浏览器 E2E 未运行；WP2 分段无法给出收敛速率，需固定独立径向/内部网格；WP3 需 FAC LSJ 混合重叠与 RR/DR 正确方向计算；WP4 截断对照沿用冻结 R4.5 证据（2/12、0/6），无新跨价态数据；本轮未推送或开 PR，待全新独立只读复审。
6. 接续计划。R4.6 本地固定提交｜全新只读会话｜Antigravity 高级只读模型（实际 ID 由接手者核实；备选 Codex Desktop `gpt-6.2-sol`）｜独立只读审查 high｜核对源项非负性、RR 积分与分段重叠、Ar II 映射未准入边界和 E1 候选来源哈希｜Critical=0、Required=0 且 CI 全绿后由负责人决定推送/开 PR 与合并；后续可用 FAC 固定内部径向网格做分段 RR 与 LSJ 混合重叠映射。

## R4.6.1 审查整改（2026-12-31）

1. 改动。修复独立审查 R1–R5：`scripts/r46_convergence_reassessment.py` 候选产物独占创建/相同内容复用，拒绝覆盖旧产物，并为 E1 替换跃迁新增独立 `r46-fac-1.1.5-e1-fingerprints` SourceRecord 与来源引用；`src/arspectwin/atomic/data_hub/fac_backend.py` RR 积分要求至少 3 个能量点、增加低能尾部上界与 `integration_quality_passed`/`physical_admission` 分离；`scripts/r46_keyline_excitation_audit.py` 复合源项按各谱线上态判定直接/间接；`scripts/r46_fac_convergence.py` 分段能量网格改为强制校验（1e-4 容差匹配 FAC 打印精度）；`tests/test_r46_kinetics_and_fac.py` 增至 10 项回归测试。
2. 能力。重复运行不再可能覆盖不一致的候选科研产物；单点/两点 RR 网格不能通过积分门禁；811.75/750.59 nm 直接与间接复合分项不再互相混入；错误分段网格立即中止分析；E1 候选数据与来源哈希绑定完整。
3. 命令与结果。`ruff check --no-cache .`：`All checks passed!`；`mypy src backend`：`Success: no issues found in 572 source files`；定向 pytest（含 `test_r46_kinetics_and_fac.py`、`test_adh_atomic_data_hub.py` 及 R4.2–R4.4 对照文件）：`56 passed in 47.08s`；`verify_textbook.py`：`PASSED: 23 core markdown files, 18 labs (executed=False), 0 broken links, 0 missing repo anchors`。重跑结果：keyline-audit 三工况成功（811.75 nm 低密度 radiative/direct 0.130%、via 0.586%，合并复合项 0.721% 不变）；fac-convergence `--no-run` 三分段网格校验通过、重叠门禁仍失败；convergence-reassessment 18 次求解完成且全部数值接受，新候选数据集 SHA-256 `7735dc6cbbf342df17ee2f03361f5da2f2fdf55d393cadf96302d04692caad62`（来源哈希 `sha256:910cca52...`，FAC 证据 SHA-256 `88b91ae0386136ca8b1be5ee89d56fe3a35759f822e05f6a6ed08dd5f80c2b93`）。
4. 科学影响。冻结模型、默认模型、资产与门禁未改；分组后的主要物理占比与 E1 候选数值结论不变；仅修正 811.75/750.59 直接与间接复合子项分类、RR 质量字段命名/低能尾界与候选来源绑定；候选数据集哈希因 SourceRecord/跃迁来源更新而变化。全部新数据仍为 `research_only`，跨价态准入仍为 0。
5. 已知问题与未运行项。独立只读复审与远端 CI 仍需完成；分段 RR 仍因重叠不一致未准入；Ar II 映射缺 LSJ 证据；全量非过滤 pytest、真实浏览器 E2E 与实验验证未运行；低能尾界使用截面不超过最大值的保守假设，阈值以下按零截面处理。
6. 接续计划。R4.6.1 整改固定提交｜全新只读会话（Codex GPT-6.2 Sol 高推理只读，实际可用性由接手者核实）｜独立审查 high｜核对 R1–R5 修复、回归测试、重算产物哈希与 PR #89 状态｜Critical=0、Required=0 且 CI 全绿后由负责人决定是否合并；合并后再从主线启动 R4.7 关键原子动力学计算。

## R4.7 氩原子动力学关键通道补全与物理收敛（2026-12-31）

1. 改动。分支 `codex/r4-7-atomic-kinetics`（基线 `406823c`）。新增 `scripts/fac_inputs/r47_ce_calibrated.py`、`scripts/r47_ce_excitation_calibration.py`、`scripts/fac_inputs/r47_rr_fixed_internal.py`、`scripts/r47_fac_rr_convergence.py`、`scripts/r47_cross_charge_closure.py`、`scripts/r47_candidate_and_convergence.py`、`scripts/r47_truncation_replay.py` 与 `tests/test_r47_atomic_kinetics.py`；加固 `fac_backend.py` 的 RR 解析（按 QKMODE 跳过拟合行、保留非 FIT 首行）与低能尾界（电子动能下界为 0，不再用结合能阈值把低能尾界置零）；更新 `tests/test_r46_kinetics_and_fac.py` 合成低能网格夹具；新增 `docs/R4_7_ATOMIC_KINETICS.zh.md` 并更新 `tasks/plan.md`、`TASKS.md`。
2. 能力。可重算经能级校准的 FAC 激发表并复核反向退激发详细平衡；可对固定内部网格 RR 输出做主网格重叠、积分质量、内部网格与径向收敛审计；可按混合系数与 E1 指纹准入 Ar II 态并生成 CI/TBR 过程；可组装独立候选并在六工况及 C10/E15/E20 截断下复算，未达门禁项保留负结果。
3. 命令与结果。`ruff check --no-cache .`：All checks passed；`mypy src backend`：Success（572 source files）；定向 pytest（`test_r46_kinetics_and_fac.py`、`test_r47_atomic_kinetics.py`）：16 passed；`verify_textbook.py`：PASSED；`audit_package_imports --check`：通过。WP 实跑：CE 基线 86 条基态到高态通道在原生 9 温度与冻结算术差 3.55e-15，校准 F021 阈值 12.9999→14.0926 eV、1 eV 速率 1.8040e-20→5.2742e-21 m³/s（0.2924 倍），详细平衡恒等式误差 0；RR 固定内部 64 点 + QK_INTERPOLATE 重叠差 0、31/31 积分质量通过（最大梯形–Simpson 差 1.23%、高能尾界 1.74e-7、低能尾界 1.46e-5），48/64 网格差 0.0715%、径向 1800/1500 差 0.758%，与 R4.5 单网格 QK_FIT 最大差 3.11 倍；跨价态准入 3 态（L017/L047/L046）30 条 CI/TBR，L018 未解决，扩展 RR 15 块全部被积分质量/低能尾门禁拒绝；候选数据集 SHA-256 `51dcc15a6b49158fd76e006f34995f55b020568243a239f9ae62c68931e6d9ce`（585 能级、262,969 过程），六工况 18/18 数值接受，候选相对冻结在 1 eV/10¹⁶ 使 811.75 nm −64.71%、750.59 nm −42.05%，截断节点策略 0/12（冻结 2/12）、两种离网格各 0/6，最大可见/近红外变化 47.24%；API `run_cr_research_spectrum` 以本地候选复算成功（87,519 线，适用域状态 VARIANT_OR_MODEL_HAS_NO_DOMAIN_EVIDENCE）。本地产物在 `outputs/r4-7/`。
4. 科学影响。冻结模型、默认模型、资产与门禁未改。校准后的基态高态激发使 811.75 nm 显著下降并改善相对 ADF15 偏高方向，但降幅达 39%–65%，且未在同口径重算 ADF15 比值，不能宣称物理收敛；高态截断节点通过数由 2/12 降至 0/12，可见/近红外最大变化由 36.63% 增至 47.24%，未扩大可信域。跨价态最小闭环首次对 3 个高贡献 Ar II 态写入有来源与身份证据的 CI/TBR，但 Ar I↔Ar II 方向与 DR 仍缺失。
5. 已知问题与未运行项。候选为本地 `research_only` 未注册，未运行真实浏览器 E2E、全量非过滤 pytest 与实验验证；保留扩展 RR 表因仅 6 行且最低 0.4355 eV 未准入，L018 仍身份未解决；`Ar I↔Ar II` 需新建混合价态 FAC 结构，DR 缺可靠状态分辨来源；CE 校准后 811.75 nm 大幅下降需独立科学复核。
6. 接续计划。R4.7 本地固定提交｜全新只读会话（Codex GPT-6.2 Sol 或 Antigravity 高级模型，实际 ID 由接手者核实）｜独立只读审查 high｜核对 CE 校准能级/详细平衡、QK_FIT 与低能尾门禁语义、RR 重叠收敛、Ar II 身份判据与来源哈希、候选六工况/截断负结果及 `outputs/r4-7/` 证据哈希｜Critical=0、Required=0 且 CI 全绿后由负责人决定合并；后续优先新建 Ar I↔Ar II 混合价态 FAC 计算与 L018 消歧，并独立核验 811.75 nm 大幅变化。

## R4.7.1 审查整改（2026-12-31）

1. 改动。修复独立审查 R1–R6：`r47_candidate_and_convergence.py` 候选构建强制要求 RR `grid_converged_research_rates` 与完整通道比较、父数据集实际 SHA-256 必须与 manifest 一致；`r47_fac_rr_convergence.py` 的 `compare_rates` 按通道并集统计缺失/额外通道与零/非零不一致，收敛判据要求通道集完整；`r47_cross_charge_closure.py` 新增 `resolved_admitted_states()`，过程组装只使用身份准入结果；`r47_ce_excitation_calibration.py` 逐态读取冻结 `ArI:AKD82_Fxxx` 能量并新增能级/阈值/基线/详细平衡强制门禁与 `enforce_ce_calibration_gates()`；`fac_backend.py` 低能端验收改为要求打印网格最低动能 ≤1×10⁻⁴ eV，未经验证的恒定截面低能尾界仅保留诊断字段；`tests/test_r47_atomic_kinetics.py` 增至 11 项并补 R1–R6 负例。
2. 能力。未闭合的 RR 收敛、缺失通道、零值不一致、身份映射不一致、CE 能级/阈值误差与父数据集哈希不匹配现在会直接中止候选构建或分析；低能端不再以未证明假设作为通过依据。
3. 命令与结果。`ruff check --no-cache .`：All checks passed；`mypy src backend`：Success（572 source files）；定向 pytest（R4.2–R4.7 与 atomic data hub）：67 passed；`verify_textbook.py`：PASSED；`audit_package_imports --check`：通过。重算结果：CE 逐态校准 86 态偏移 1.0926302 eV（偏离统一参考平移 0），能级最大误差 5.0e-8 eV、阈值最大误差 1.8e-15 eV、基线差 3.55e-15、详细平衡恒等式误差 0；RR 收敛判据通道集完整、零不一致 0、31/31 质量通过；跨价态准入 3 态 / 30 过程不变；候选数据集 SHA-256 `c05e5cc65cf809a03136cf36cac3017b11632d0288b6567ec0ced4cd0f7834ae`（585 能级、262,969 过程），六工况 18/18 数值接受，截断 72/72 数值接受且节点 0/12、离网格各 0/6；API 本地候选复算 87,519 线成功。新证据哈希：CE `4bc54f11…`、RR `04ab1f31…`、跨价态 `3a602bac…`、对照 `9118e468…`、截断 `d29a057e…`、候选 manifest `79b9c31e…`。
4. 科学影响。冻结模型、默认模型、资产与门禁未改；六工况份额/谱线变化与截断判据数值结论不变，仅候选来源绑定与证据字段更新导致哈希变化；811.75 nm 降幅 38.97%–64.80% 与截断恶化仍为待独立科学复核的负结果，不宣称物理收敛。
5. 已知问题与未运行项。独立只读复审与 PR #89/#90 CI/合并顺序未完成；L018 身份、Ar I↔Ar II 混合价态 FAC 结构、DR、真实浏览器 E2E、全量非过滤 pytest 与实验验证未运行；低能尾诊断仍使用未验证的恒定截面假设，仅不再作为门禁。
6. 接续计划。R4.7.1 整改固定提交｜全新只读会话（Codex GPT-6.2 Sol 高推理只读，实际可用性由接手者核实）｜独立审查 high｜核对 R1–R6 修复、负例测试、重算证据哈希与候选数据集｜先合并 PR #89，再调整 PR #90 目标分支至 main，Critical=0、Required=0 且 CI 全绿后由负责人决定合并；合并后启动 R4.8 Ar I↔Ar II 混合价态 FAC 计算、单因素消融与截断来源分析。

## R4.8 氩原子动力学关键通道与物理收敛（2026-12-31）

1. 改动。分支 `codex/r4-8-atomic-kinetics-closure`（基线 `324d3ae`）。新增 `scripts/fac_inputs/r48_mixed_charge.py`（CI/RR/TR 三模式、64 内部网格 + 3×32 重叠窗口）、`scripts/r48_mixed_charge_closure.py`、`scripts/r48_ablation.py`、`scripts/r48_external_comparison.py`、`scripts/r48_truncation_analysis.py`、`scripts/r48_candidate_workflow_check.py` 与 `tests/test_r48_atomic_closure.py`；新增 `docs/R4_8_ATOMIC_KINETICS_CLOSURE.zh.md` 并更新 `tasks/plan.md`、`TASKS.md`。未改冻结模型/默认模型/资产/门禁，未改生产求解器与前端架构。
2. 能力。可在限制组态空间运行 Ar I 束缚 + Ar II 激发混合价态 FAC CI/RR/跃迁计算并审计临时身份；可构建 CE/RR/跨价态单因素消融候选；可同口径对照 ADF11/ADF15 并分析截断来源；可复用共享 CR 研究 API 复算本地候选并记录归档注册表边界。
3. 命令与结果。`ruff check --no-cache .`：All checks passed；`mypy src backend`：Success（572 source files）；定向 pytest（含 R4.2–R4.8 与 atomic data hub）：70 passed；`verify_textbook.py`：PASSED；`audit_package_imports --check`：通过。WP 实跑：混合价态 FAC 结构 86 能级，CI 868 块（24 条正过程：L017 12、L046 8、L047 4），RR 916/916 块质量通过、三分段重叠差 0/0、目标 24 通道全通过；临时身份 L017→35 （总 A 比 0.003）、L046→50（1.130）、L047→55（1.167），严格准入未过，过程未写入候选。消融 30/30 数值接受：CE-only 相对冻结最大 811.75 nm 65.16%、750.59 nm 44.37%、可见 55.59%、Ar II 份额 5.381 pp；RR-only 10.17%/10.20%/19.58%/2.205 pp；cross-only 相对父模型 0.00% 谱线与 0.0001 pp；combined 64.80%/44.24%/54.73%/3.199 pp。外部对照：ADF11 最大价态绝对差冻结 0.585→候选 0.570，|log10(ArII/ArI)| 1.311→1.282；ADF15 811.75 nm 比值 12.22–16.77→5.23–5.97，750.59 nm 0.84–1.22→0.59–0.68。截断来源：候选 C10→E15 最大可见/近红外 47.24%（冻结 36.63%）、E15→E20 18.85%（冻结 19.95%），主导段 C10→E15；节点 0/12 不变。API 两工况均 87,519 线、状态 VARIANT_OR_MODEL_HAS_NO_DOMAIN_EVIDENCE；归档明确拒绝未注册候选。
4. 科学影响。冻结模型、默认模型、资产与门禁未改。混合价态 CI/TBR/RR 为首个 Ar I↔Ar II 态分辨研究证据，但身份未严格闭合、未准入；消融证明 R4.7 变化主要由 CE 校准驱动，RR 次之，现有跨价态 CI/TBR 贡献可忽略；811.75 nm 相对 ADF15 改善但仍偏高 5–6 倍，750.59 nm 出现向下过冲，ADF11 价态差距未闭合；高态截断恶化集中于 C10→E15 且未改善，不宣称物理收敛或实验验证。
5. 已知问题与未运行项。独立只读复审、PR/CI 与全量非过滤 pytest/浏览器 E2E/实验验证未运行；严格 Ar II 身份需更完整混合基组或独立谱学证据，Ar I↔Ar II 过程未准入；DR 无可靠态分辨来源；截断未对消融变体单独重放，仅用六工况消融与冻结/候选截断对比限定其作用；本地 `outputs/r4-8/` 未入库。
6. 接续计划。R4.8 本地固定提交｜全新只读会话（Codex GPT-6.2 Sol 高推理只读，实际可用性由接手者核实）｜独立审查 high｜核对混合价态 FAC 证据与身份边界、消融数值、外部对照归一化、截断归因摘要｜Critical=0、Required=0 且 CI 全绿后由负责人决定推送/开 PR 与合并；后续优先扩大混合基组闭合 L017/L046/L047 身份与 Ar I↔Ar II 过程准入，并针对 C10→E15 高态回流继续收敛研究。

## R4.8.1 审查整改（2026-12-31）

1. 改动。修复独立审查 R1–R6：`r48_truncation_analysis.py` 归因由实际统计生成并新增消融父模型基准结果；`r48_ablation.py` 增加 `vs_parent_top25` 对照；`r48_mixed_charge_closure.py` 新增 `verify_level_tables` 强制核对 CI/RR 三分段/TR 五份能级表与 `validate_ci_temperatures` 逐点温度轴校验，RR 合并保留并校验原始 `threshold_eV`；`r48_candidate_workflow_check.py` 仅捕获 `unknown CR research model id`；`tests/test_r48_atomic_closure.py` 增至 5 项（跨运行身份/能量/索引负例与温度轴负例）；报告与任务台账同步 R6 求解数更正与 R4.8.1 说明。
2. 能力。混合价态证据跨独立 FAC 运行的身份不一致会中止分析；CI 温度轴不匹配或 RR 阈值不一致会显式中止；消融单因素结果不再与冻结基准混用；截断归因与统计一致。
3. 命令与结果。`ruff check --no-cache .`：All checks passed；`mypy src backend`：Success（572 source files）；定向 pytest（含 `test_r48_atomic_closure.py` 及 R4.2–R4.7 与 atomic data hub）：72 passed；`verify_textbook.py`：PASSED。重算：混合价态能级身份 5 表 86 能级一致（最大能量差 0），CI 温度轴 15 点全部匹配，RR 916/916 质量通过、目标阈值保留；消融 36/36 数值接受，combined vs Top-25 父模型最大 811.75 nm 64.80%、可见 54.73%、Ar II 份额 3.200 pp；截断归因按实际失败数生成（候选 C10→E15 net high 失败 23/24、E15→E20 13/24）。
4. 科学影响。冻结模型、默认模型、资产与门禁未改；数值结论与 R4.8 一致，仅证据字段/基准口径/身份校验与哈希更新；不宣称物理收敛。
5. 已知问题与未运行项。独立只读复审与 PR #91 CI 重跑未完成；L017 身份、Ar I↔Ar II 过程准入、0/12 截断、ADF11/ADF15 闭合与消融变体截断单独回放仍未完成；全量非过滤 pytest、浏览器 E2E 与实验验证未运行。
6. 接续计划。R4.8.1 整改固定提交｜全新只读会话（Codex GPT-6.2 Sol 高推理只读，实际可用性由接手者核实）｜独立审查 high｜核对 R1–R6 修复、负例测试、重算证据哈希与 PR #91｜Critical=0、Required=0 且 CI 全绿后由负责人决定合并；随后从主线开启 R4.9 最小可信 Ar I/Ar II CR 闭环。

## R4.8.1 CI 守卫修复（2026-12-31）

1. 改动。`scripts/r48_mixed_charge_closure.py` 删除重复的余弦函数实现，改为复用 `scripts/r47_cross_charge_closure.cosine_similarity` 别名 `cosine`。
2. 能力。满足 `13_duplicate_scientific_algorithm_guard` 架构守卫，不改变数值实现。
3. 命令与结果。`pytest tests/test_v092_p1_governance_and_guards.py`：2 passed；`pytest tests/test_r48_atomic_closure.py`：5 passed；`ruff check`：通过。
4. 科学影响。无；数值结论与证据哈希不变。
5. 已知问题与未运行项。等待 PR #91 CI 重跑。
6. 接续计划。R4.8.1 CI 修复提交｜PR #91 CI 全绿后由负责人决定合并；随后继续 R4.9。

## R4.9 最小可信 Ar I/Ar II CR 闭环（阶段一，2026-12-31）

1. 改动。分支 `codex/r4-9-ar1-ar2-closure`（基于 R4.8.1 整改）。新增 `scripts/fac_inputs/r49_mixed_charge_expanded.py`、`scripts/r49_mixed_charge_identity.py`、`scripts/r49_truncation_ablation.py`，补充 `tests/test_r48_atomic_closure.py` 详细低能级映射单测；新增 `docs/R4_9_AR1_AR2_CLOSURE.zh.md` 并更新 `tasks/plan.md`、`TASKS.md`。
2. 能力。扩展混合价态 FAC 结构支持 139 能级身份审计（含映射低能级 E1 详细指纹）；可按严格判据准入 L046/L047 并输出 CI/TBR 与三分段 RR 证据；可对 CE/RR/组合变体分别执行同源 72 次截断回放。
3. 命令与结果。`ruff check --no-cache .`：All checks passed；`mypy src backend`：Success（572 source files）；定向 pytest（含 `test_r48_atomic_closure.py`、R4.2–R4.7、atomic data hub 与架构守卫）：75 passed；`verify_textbook.py`：PASSED。实跑：扩展混合结构 139 能级、5 份能级表一致（最大能差 0）；L046→87（纯度 1.0、族余弦 0.932、详细余弦 0.885、A 比 0.836、dE −0.152 eV）、L047→88（1.0/0.947/0.952/0.854/−0.155 eV）通过，L017 无候选通过（最佳 A 比 0.319）；CI/TBR 12 条正过程（L046 8、L047 4，阈值 22.67–23.52 eV）；RR 632/632 质量通过、重叠差 0、目标 12 通道全通过。截断消融（3×72 求解全部接受）：CE-only 节点 0/12、C10→E15 可见 44.66%、份额 13.13 pp；RR-only 3/12、39.44%、10.54 pp；combined 0/12、47.24%、13.21 pp（冻结基线 2/12、36.63%）。本地产物在 `outputs/r4-9/`（33 文件、665,202,703 字节）。
4. 科学影响。冻结模型、默认模型、资产与门禁未改。L046/L047 首次在扩展混合基组通过严格身份判据并得到态分辨 CI/TBR/RR 研究速率，但尚未映射入 CR 候选；L017 仍未解决；截断恶化因果锁定为 CE 校准，RR 不是主因，节点仍 0/12，不宣称物理收敛。
5. 已知问题与未运行项。Ar I 激发网络分层校准、候选前端/归档全链路、L046/L047 速率入模评估、L017 消歧与独立复审未完成；全量非过滤 pytest、浏览器 E2E 与实验验证未运行。
6. 接续计划。R4.9 阶段一固定提交｜全新只读会话（Codex GPT-6.2 Sol 高推理只读，实际可用性由接手者核实）｜独立审查 high｜核对扩展身份判据、跨运行能级一致性、CI/RR 证据与截断消融｜Critical=0、Required=0 且 CI 全绿后由负责人决定推送/开 PR 与合并；后续继续 R4.9 分层校准与候选贯通。

## R4.9 最小可信 Ar I/Ar II CR 闭环（阶段二，2026-12-31）

1. 改动。新增 `scripts/r49_candidate_assembly.py`、`scripts/r49_ar1_ce_layering.py`；`scripts/r48_candidate_workflow_check.py` 增加 `--model-id`/`--parent-model-id` 参数；`tests/test_r48_atomic_closure.py` 增至 8 项（新增 4p 映射/负例与组标签单测）；更新 `docs/R4_9_AR1_AR2_CLOSURE.zh.md`、`tasks/plan.md`、`TASKS.md`。
2. 能力。可将 L046/L047 的 CI/TBR/RR 速率按 2J/宇称与能量序映射到冻结 ArI 4p 态并组装独立候选；可执行六工况收敛与高 Te 敏感性评估；可按高态组态组施加 CE 校准并评估 811.75/750.59 nm 与 ADF15 比值；可复用共享 API/归档边界复核 R4.9 候选。
3. 命令与结果。`ruff check --no-cache .`：All checks passed；`mypy src backend`：Success（572 source files）；定向 pytest（含 `test_r48_atomic_closure.py`、R4.2–R4.7、atomic data hub 与架构守卫）：77 passed；`verify_textbook.py`：PASSED。实跑：候选 `crv13_mcelroy45_r49_ar1_ar2_local_candidate`（585 能级、263,005 过程、+36 过程）dataset SHA-256 `a6cacd00…`；18/18 数值接受，相对 R4.7 候选最大 811.75 nm 相对变化 4.6e-9，相对冻结 811.75 nm −64.80%、750.59 nm −44.24%、可见 −54.73%、近红外 −63.04%、Ar II 份额 3.199 pp；高 Te（3.0/1e18、4.5/1e18、4.5/1e19）最大布居相对变化 3.69e-7/3.21e-6/7.40e-6；CE 分层 30/30 数值接受：3d1 单组 811.75 nm −42.9%/−39.3%/−29.7%、750.59 nm −24.3%/−26.1%/−16.2%，全部组 −64.5%/−63.7%/−45.3% 与 −42.1%/−44.4%/−23.1%；API 两工况均 87,519 线、状态 VARIANT_OR_MODEL_HAS_NO_DOMAIN_EVIDENCE，归档以未注册模型 ID 拒绝。本地产物 `outputs/r4-9/` 共 38 文件、995,127,175 字节；新证据哈希：`candidate-convergence.json` `a594b002…`、`ce-layering.json` `1e6d7266…`、`candidate-workflow.json` `18f3ee01…`。
4. 科学影响。冻结模型、默认模型、资产与门禁未改。L046/L047 速率首次进入独立候选并验证在 Te≤4.5 eV 范围内影响可忽略；CE 分层锁定 3d1 高态组为 811.75/750.59 nm 变化主导来源，且组级缩放无法同时改善两条谱线（750.59 nm 过冲），后续需过程分辨校准；不宣称物理收敛。
5. 已知问题与未运行项。L017 身份消解、过程分辨 CE 校准、n=11–15 高态回流/级联通道定位、候选注册表准入与前端贯通、独立只读复审未完成；全量非过滤 pytest、浏览器 E2E 与实验验证未运行。
6. 接续计划。R4.9 阶段二固定提交｜全新只读会话（Codex GPT-6.2 Sol 高推理只读，实际可用性由接手者核实）｜独立审查 high｜核对候选映射与收敛、CE 分层诊断、证据哈希与 PR #92｜Critical=0、Required=0 且 CI 全绿后由负责人决定合并（先 PR #91）；后续优先 L017 消歧、过程分辨 CE 校准与注册表准入。


## R4.9.1–R4.9.5 连续验收

1. 改动。核对 PR #91 与 #92 的固定提交，修复双波段汇总、截断归因、回放数据集与网格绑定、科研产物覆盖及中性 Ar I 能级映射。保持上一轮科研产物的原始身份。主工作从 `98f1d7a` 开始。
2. 能力。按 Ar I 4p→4s E1 指纹与目标能隙重算 FAC，三态对共 9 条 CI/TBR/RR 进入 585 态研究候选。现有工作台可调用、查看通量、导出、对照、扫描、存档与复算，现有批处理从显式资产根恢复三种工况。
3. 命令与结果。`scripts.r49_candidate_assembly` 六工况 18/18；`scripts.r47_truncation_replay` 72/72 数值接受；`scripts.r49_process_diagnostics` 产生逐过程排序和 10 工况的四组高态消融；真实 Chromium 的候选全链路通过，归档 `6e4f4877613b` 完整验证；`scripts.r4_forward_batch` 3 完成、3 哈希复用。报告记录原始证据位置和 SHA-256。
4. 科学影响。固定速率三态对的最大谱线影响低于 4.13×10⁻⁹。811.75 nm 的主碰撞灵敏度集中于 F021；750.59 nm 的主灵敏度集中于直达 T15 的激发和 F026/F032 级联。候选截断节点 0/12，两种离网格各 0/6。默认模型和科学门禁保持原身份。
5. 已知问题与未运行项。关键线仍偏离 ADF15，L017 与多条跨价态通道缺失，物理可信域尚未建立。全量测试中至少有历史数据源身份与 CR v1 参考问题，实际完整统计随后补记。
6. 接续与验收。整改后本地固定提交｜Codex 全新会话｜GPT-6，具体 API 模型 ID 与推理档未披露｜独立只读复审｜核验新增研究证据、API 兼容性和数据哈希，区分合并与发布的门禁。原提交的初审由同模型全新会话完成，Critical=0，Required 已纳入整改。

复核与验收结果：

- 固定代码提交 `9dd9637` 独立只读复审 Critical 0、Required 0。数据集逐字节重建一致，过程响应经实际矩阵中心差分核验。归档同线程独立复算四项匹配；跨线程环境出现末位数值差异，原有比较判据保持。
- 已验证 108 项定向 Python、45 项前端单元、24 个 Chromium 用例（两次运行覆盖）、19 项架构检查、Ruff、mypy 572 源文件、OpenAPI 类型一致性和教材检查。模型包从独立资产根恢复后的归档数值、身份和质量精确匹配，来源记录区分资产解析方式。
- 无 marker 过滤的全量 Python 结束，4,453 通过、82 失败、62 错误、38 跳过。主要阻塞为历史原始文件未匹配登记 SHA-256 和 M1/M2 冻结报告缺失。按仓库 CI marker 过滤的本地运行 4,167 通过、1 失败、38 跳过、429 筛除；旧 CR v1 的单线程精度用例恢复默认线程后定向重跑通过。
- 结束条件。R4.9 本地研究闭环与固定身份已经交付。物理与全量工程冻结受阻，未满足正式验收。后续核验从 `9dd9637` 与本地证据包开始，由负责人确认历史资产恢复后，使用同一 Codex 模型的只读复核及现有 CI 验证。本轮分支是 `codex/r4-9-ar1-ar2-closure`；远端 PR #91 和 #92 保留各自已审查的提交。


## R4.9.2 高态伪混合修复、关键线激发审计与截断诊断（2026-12-31）

1. 改动。分支 `codex/r4-9-ar1-ar2-closure`（起点 `74bae69`），未推送或合并 PR #91/#92。新增 `scripts/fac_inputs/r492_rydberg_spd_converged.py`、`scripts/fac_inputs/r492_l017_ci_probe.py`、`scripts/r492_rydberg_truncation_repair.py`、`scripts/r492_keyline_puech_audit.py`、`scripts/r492_cross_charge_and_l017.py`、`tests/test_r492_physics_closure.py` 与 [R4.9.2 报告](../docs/R4_9_2_PHYSICS_CLOSURE.zh.md)；更新 `TASKS.md` 与 `tasks/plan.md`；清理根目录 2 个误生成的重定向残留文件。冻结模型、默认 `crv12_306state`、注册表、manifest、`.gitattributes` 与 `nist-radiative` 均未修改。
2. 能力。实现逐主量子数 `per-n` FAC 高态结构/TR/CI/校准 CE 计算与 $n^{-3}$ 单调标度自动拦截；实现基于 NIST ASD E1 分支指纹最优二分匹配的 Puech `3d/5s/5p` 审计（含 `F028`/`F029` 能量互换消歧与 `nist-radiative` 只读异常检查）、保持矩阵连通的日冕基态+级联 ADF15 隔离对照、18 工况 ADF11 对照及 `L017` 单次关联探针。产出独立研究候选 `crv13_mcelroy45_r492_physics_candidate`（585 能级、262,978 过程、82,631 跃迁，SHA-256 `c3de39377bbfa437fd508776f1eef077d38f269a7655f9737dfce6e6c4296b24`，`research_only=true`、`production_admission=false`）。
3. 命令与结果。PR #92 CI（`52941737945` on `74bae69`）全部通过（`frontend`、`quality 3.12`、`quality 3.13`）。WSL FAC 1.1.5 完成 `per-n` TR+CI、5 块 `ce_g` 校准（最大能级与阈值误差 `1.776×10⁻¹⁵ eV`）与 `l017probe`（276 能级、12,111 跃迁）；`rp=4000` 对 `rp=8000` 强跃迁 $A \ge 10^4\ \mathrm{s^{-1}}$ 最大相对差 `0.49%`（ $A \ge 10^3\ \mathrm{s^{-1}}$ `1.11%`、强 CI `0.64%`）。在 `OPENBLAS_NUM_THREADS=1`、`PYTHONPATH=` 下：`scripts.r492_rydberg_truncation_repair`、`scripts.r492_keyline_puech_audit`、`scripts.r492_cross_charge_and_l017`、`scripts.r47_truncation_replay`（72/72 数值接受）、`scripts.r49_process_diagnostics`、`scripts.r48_candidate_workflow_check`（两工况均返回 82,631 线，归档被冻结注册表门禁阻断）全部退出 0。工程门禁：`ruff check --no-cache .`、`mypy src backend`（572 源文件）、`scripts.audit_package_imports --check`、定向 `pytest`（42 passed）、`docs/textbook/verify_textbook.py` 通过（报告写入后已复验）。
4. 科学影响。定位历史 `n=11`–`20` 辐射爆增根因为单块 `Structure(BOUND)` 在 `ArI:T07` 中引入伪 Rydberg `np` 混入（`19d8→T07` 旧/新 `10,118.92×`、`11s4→T07` `44.66×`）及 `19p0/20p0` 近半混叠。单因素截断：`v1` `0/12`、`v2` `3/12`、`v3` `2/12`（`C10→E15` 可见/近红外 `47.24%→16.15%`）；主候选 `1/12`、离网格各 `0/6`，`1.0 eV, 10¹⁶ m⁻³` 可见带增长由 `+94.59%` 降至 `+10.81%`。E1 匹配准入 17 条 Puech Tier-A 通道（排除 `F018`/`F025`/`F030`），`811.75 nm / ADF15` 降至全 CR `3.04–3.82`、日冕 `1.92–2.53`；`750.59 nm / ADF15` 降至 `0.41–0.49`（直达底线 `0.36–0.44`）；只读检出冻结 `nist-radiative` 57 条 `3d/5s/5p` 异常未改。ADF11 最大份额差 `0.5850→0.5416`（低密度 Ar II `0.2113%→0.2430%`，ADF11 `3.089%`）；`L017` 最佳 `FAC 16` 总 `A` 比 `0.460 < 0.50` 保持 `unresolved`。未向 ADF15/ADF11 调参。
5. 已知问题与未运行项。主候选截断仍未闭合（`1/12`，离网格各 `0/6`），`s/p/d3..f5→n=11`–`20` CE 仍未重算（`g,s,p` 首块超 180 s 终止）；`811.75 nm` 仍受 `F015` 混并、`F023` 缺失与 `4s→4p` 限制；57 条 `nist-radiative` 异常待负责人批准后专项核查；激发态 DR 与 `L017` 缺口仍在；未将主候选登记入冻结注册表，未重跑浏览器 E2E、全量非过滤 Python 测试或独立只读复审。
6. 接续计划。任务与起始提交：`R4.9.2 本地固定提交（分支 codex/r4-9-ar1-ar2-closure，基于 74bae69）`｜智能体或平台：`全新独立只读会话（Codex 或 Antigravity，实际可用性由接手者核实）`｜具体模型名或 ID：`推荐 gpt-6.2-sol 或 Gemini 高推理只读（具体 ID 与推理档由接手者核实）`｜工作模式与推理档：`独立只读审查、high`｜选择理由：`需独立复核 per-n 伪混合根因、网格收敛口径、coronal_ground_only 连通性、57 条只读异常、v1/v2/v3 与主候选哈希及未调参边界`｜交付与验收：`Critical=0、Required=0 后再由负责人决定推送 PR、注册表准入、s/p→n=11-20 补算及 nist-radiative 专项审批`。

## R4.9.3 原子数据一致性审查整改

1. 改动。基线 `722b4d1`。三份 R4.9.2 审计脚本增加 FAC 身份、能隙、温度轴、物理通道和外部参考的证据绑定，重新实现纯基态加自发辐射级联对照，并对 750.59 nm 应用光子分支换算。逐条追溯 57 条历史差异，保留冻结模型的原始证据。详见 [复核报告](../docs/R4_9_3_ATOMIC_CONSISTENCY.zh.md)。
2. 能力。支持严格重建校准 TR/CI/TBR 及 4s/4p 分块 CE 变体，独立验证 Saha 逆平衡，截断回放核对资产、快照、网格、判据和结果摘要。共享谱服务固定密度及准中性工况均返回 82,655 条线，归档报告研究变体未知 ID。
3. 命令与结果。FAC 1.1.5 校准 CI 500/500、十块 CE 3,640 条。两份 `scripts.r47_truncation_replay` 各 72/72 数值接受、物理节点各 2/12、两种离网格各 0/6。定向 pytest 49 项通过，`python -m arspectwin.verify` 48 项后端、前端 lint 和生产构建通过，Ruff、mypy 572 文件、架构与教材检查通过。历史 CI 和错误 ADF15 字节经实际调用拒绝。PR #92 原固定提交的两档 Python 和前端 CI 通过。
4. 科学影响。旧 CI 有 497 条与目标阈值不符，校准后全部通过。TBR 最大残差 `4.125e-14`。加入 4s/4p 后 C10→E15 最坏值从 13.98% 到 14.07%，关键线 PEC 变化至多 0.0733%。源标签问题覆盖 4,219 条 FAC82 辐射，其中 57 条曾被报作 NIST 差异。L017 仍未过既有门禁。
5. 已知问题与未运行项。完整基组收敛、高激发态碰撞转移、可信辐射映射和激发态 DR 仍待研究。独立复审、候选注册、工作台端到端和无过滤全量验收待完成。本地产物在 `outputs/r4-9-3/`，远端 PR #92 保持开放。
6. 接续计划。R4.9.3 本地整改提交，起点 `722b4d1`｜Codex 全新会话｜推荐 GPT-6，实际模型 ID 未暴露｜独立只读审查，建议高推理｜核对数据身份、20 条历史弱 CI 留用、ADF15 与截断口径｜验收固定差异、哈希和失效输入拒绝证据，负责人据此决定辐射专题修订及研究注册。


## R4.9.4 辐射来源核查与综合候选首轮

1. 改动。基于 `488e9cf` 登记六个工作包，新增 `scripts/r494_integrated_candidate.py`，追溯 AKD-82 并组装本地研究候选。
2. 能力。4,219 条记录逐一核对 FAC 原表、历史候选、过程分组、上下态及 A 值。综合候选纳入高态、17 对 Puech 和 1,204 对低态 FAC 激发与去激发。
3. 命令与结果。`python -m scripts.r494_integrated_candidate` 连续两次退出 0，证据字节一致。`scripts.r48_candidate_workflow_check` 两工况各返回 82,655 条线。产物在 `outputs/r4-9-4/`，数据集哈希 `eb1943c1e99e89e3f7a9c807347347ea2f3a4f3453e690d6c70be93673deaff5`。Ruff、教材检查和 Git 差异检查通过。
4. 科学影响。更正了已由原表证明的来源标签，综合候选沿用原表 A 值。与 NIST 有差异的 57 条仍需逐条核准谱学身份及替换证据。
5. 已知问题与未运行项。研究候选待注册，归档入口已验证会拒绝未知模型 ID。统一截断、ADF11/ADF15、通量和灵敏度排序、浏览器与批量复算、历史资产恢复待执行。
6. 接续。起点 `488e9cf` 加本地 R4.9.4 组装差异｜Codex｜推荐 `gpt-6.2-sol`，可用性由接手者确认｜可写实现、高推理｜推进谱学核准和统一物理对照｜对照固定候选哈希并提交工况和逐判据证据。另用独立只读会话复审。


## R4.9.4 综合候选统一验证与研究交付

1. 改动。基线 `488e9cf`。新增综合候选组装及对照脚本、独立研究注册和资产条目、可指定研究模型的浏览器验收入口。改动按候选 ID 隔离，回退本轮配置条目可退回原模型目录。
2. 能力。综合候选用同一 SHA-256 贯通 CLI、REST、Web、批量和归档。归档 `41719354259c` 在第二资产根及新进程复算通过。
3. 命令与结果。截断 72/72 数值接受，节点 1/12、离网格各 0/6。ADF11 18 点、ADF15 3 点完成。pytest 定向 69 项、全栈 48 项后端与前端构建、Chromium 候选端到端、Ruff、mypy、导入边界、教材检查均通过。批量首次 3/3、复用 3/3。无过滤全量 pytest 4,465 通过、81 失败、62 错误、38 跳过，失败或错误全部带本地依赖标记。
4. 科学影响。4,219 条 FAC 来源归档纠正，57 条差异保留数值待谱学核准。统一候选最坏 C10→E15 光谱变化 15.12%。净通量和灵敏度表定位基态电离、F019 回流和 T07/T15 复合。已核查现有母态总 DR 与公开 ADF09 线索，缺候选中性终态数据。
5. 已知问题与未运行项。物理冻结待达标，态分辨补缺和辐射候选替换待原始证据。历史三个原始导出哈希不符且链接返回 404，三个 M1 冻结报告目录缺失。远端 PR #92 仍为 `488e9cf`。
6. 接续。R4.9.4 对照与交付，自 `488e9cf`｜Codex｜本轮 `gpt-6.2-sol`，推荐同模型，可用性由接手者核验｜独立只读、高推理｜审查原表映射、重复率防护和科学限制｜固定 Git 差异、数据集哈希、回放判据和档案复算证据。依据核准的态分辨原始表推进辐射和价态专项。

## R4.9.4a 审查整改与 DCMS 理论源谱预演（2027-01-01）

1. **改动**：起点 `c39082a`（分支 `codex/r4-9-ar1-ar2-closure`）。`src/arspectwin/simulate/cr_research.py` 增补 `MCELROY45_R494_MODEL_ID` 并纳入 `MCELROY_MODEL_IDS`；重构 `scripts/r494_integrated_candidate.py` 与 `scripts/r494_science_validation.py` 抽取可测辅助函数、增加重复跃迁/重复过程拒绝与只读能隙差统计；新增 `tests/test_r494_integrated_candidate.py`；修改 `frontend/e2e/r3_1_cr_workflow.spec.ts` 从保存横幅提取本次 `run_id` 并以 `GET /runs/{run_id}` 校验；更新 `docs/R4_9_4_INTEGRATED_CANDIDATE.zh.md`、`docs/project_status.zh.md`、`TASKS.md`、`tasks/plan.md`。冻结资产、默认 `crv12_306state`、门禁与 R4.9.4 数据集字节未改。
2. **能力**：R4.9.4 综合候选在目录、CLI、REST、归档与前端统一恢复 15 冻结节点策略（`mcelroy-tabulated-nodes/1`）并拒绝离网格默认调用；派生 McElroy 模型漏配现由回归测试自动拦截；R4.9.4 组装与科学验证脚本具备重复/错配/哈希/轴负例测试与只读能隙审计输出；浏览器 E2E 精确绑定本次保存运行。
3. **命令与结果**：重建 `outputs/r4-9-4/integrated-r494a/`（`dataset_sha256` 逐字节一致 `eb1943c1e99e89e3f7a9c807347347ea2f3a4f3453e690d6c70be93673deaff5`，`radiative_gap_audit_summary` 最大能隙差 `1.0926351 eV`）；CLI `--te 1.5` 输出 `mcelroy-tabulated-nodes/1`，`--te 1.3` 退出码 1 拒绝；独立第二资产根新进程归档复算 `453347193944` 四项全匹配（内容 SHA-256 `001d8345...`）；`ruff check --no-cache .`、`mypy src backend`（572 文件）、`audit_package_imports --check`、`arspectwin.verify`（48 项后端 + oxlint + tsc/vite 构建）、前端单测 45/45、定向 pytest（`test_r494_integrated_candidate.py` 6/6，其余 7 个测试文件 78/78）与 Chromium `default CR workspace` 端到端 1/1（53.6 s）通过。DCMS 预演产物写入 `outputs/r4-9-4/dcms-preview/`（5 组宽波段 + 8 组 0.8 nm 窄窗 Voigt，摘要 SHA-256 `af238837...`）。
4. **科学影响**：不改变 R4.9.4 物理求解数值与截断结论（节点 1/12、离网格 0/6）。DCMS 预演表明： `Te = 1.0 eV` 下 R4.9.4 已消除冻结 McElroy45 中 396.25 nm 异常线霸榜问题，主谱线回到 811.75 / 912.55 / 763.72 nm；但在 `Te = 1.5–2.5 eV` 下闭合 0D CR 产生严重过电离（Ar II+Ar III 达 `44.9%–99.5%`），且因低估 4s 亚稳态密度，窄窗 `tau_0` 仍远小于真实 DCMS。
5. **已知问题与未运行项**：57 条辐射差异、态分辨跨价态补缺、激发态 DR、闭合 0D 缺少输运/壁损失与共振辐射陷获/4s 自吸收仍待 R4.10；未重跑全量无过滤 pytest 与实验验证。
6. **接续计划**：R4.9.4a 固定整改提交，起点 `c39082a`｜全新独立只读会话（Antigravity `research` 子智能体，备选 Codex `gpt-6.2-sol`，可用性由接手者核实）｜独立只读审查、高推理｜核对 `MCELROY_MODEL_IDS` 覆盖完整性、组装/验证脚本负例与数据集字节不变、E2E `run_id` 绑定及文档 GFM 格式｜`Critical=0 / Required=0` 且远端 CI 全绿后推送并更新 PR #92，待负责人按 PR #91 → PR #92 顺序合并后启动 R4.10。


## R4.10 第一阶段：DCMS 开放边界输运、辐射陷获与自吸收正演（2027-01-01）

1. **改动**：起点 `04f486e`（本地分支 `codex/r4-10-dcms-open-boundary`，未推送）。`src/arspectwin/kinetics/atomic_dataset_solver.py` 抽出 `_assemble_radiative_matrix` 并新增 `include_radiative`；新增纯 L1 `src/arspectwin/kinetics/dcms_boundary.py`；`src/arspectwin/spectra/self_absorption.py` 新增向量化 `voigt_slab_escape_factor`；`src/arspectwin/simulate/cr_research.py` 接入显式可选 `boundary` 与 `forward.transfer`（`uniform_slab_isolated_v1` / `uniform_slab_grid_v1`）并隔离身份与闭合 0D 适用域；`backend/cr_research_archive.py` 同步 `has_state_ext`；`src/arspectwin/cli_commands/core.py` 新增 CLI 参数；重新生成 `frontend/src/api/generated/api.generated.ts`；新增 `tests/test_r410_dcms_open_boundary.py` 与 `scripts/r410_dcms_source_study.py`；新增 [R4.10 第一阶段报告](../docs/R4_10_DCMS_OPEN_BOUNDARY_SPECTRUM.zh.md) 并更新 `TASKS.md`、`tasks/plan.md`、`docs/project_status.zh.md`。未改动冻结模型、默认 `crv12_306state`、`configs/models/*`、`.gitattributes` 或 `EXP-AR-v1.0.0`。
2. **能力**：支持在 CLI/Python/REST API 显式开启核守恒离子/亚稳态壁损失再循环、对数阻尼自洽共振/4s 辐射陷获（Voigt 均匀平板或 Mewe 逃逸因子）及均匀平板自吸收出射光谱；L1 经回调保持零依赖 L2/L6；默认请求零改动且不继承闭合 0D 截断域。
3. **命令与结果**：`ruff check --no-cache .` 通过；`mypy src backend` 573 文件 0 错误；`audit_package_imports --check` 通过（V0.3 与 L0–L6）；定向 pytest（9 文件）**89 passed**（1 warning，34.57 s，含 5 项新测试、Check 11/13 与全部 19 项架构守卫）；`arspectwin.verify` 全栈通过（48 项后端、`oxlint` 0/0、`tsc -b && vite build`）；`npm --prefix frontend run test` **45 passed**；CLI 冒烟退出码 `0`（`outputs/r4-10/cli-smoke.json`，SHA-256 `6133d6d5...`）；`python -m scripts.r410_dcms_source_study` 退出码 `0`（`outputs/r4-10/dcms-study/summary.json`，SHA-256 `c1d248a4...`；CSV SHA-256 `86efc727...`）。
4. **科学影响**：在 DCMS 近似工况（`p=0.55 Pa, T_g=400 K, ne=5e16 m^-3, L=0.05 m, L_eff=0.02 m, nu_meta=1000 s^-1`）下，`Te=2.0 eV` 时 `Ar II` 由闭合 0D `91.09%` 降至 `7.71e-6`，主线从 Ar II 恢复至 `Ar I 811.75/912.55/763.72 nm`；自洽陷获 14 步收敛，`n_4s_res` 提升 36.6×（`750.59 nm` +31.4%）；`811.75 nm` 线心光深 `0.1445`（`T=0.9510`），`2.5 eV` 时达 `0.6187`（`T=0.8141`）；窄窗 Voigt 网格交叉核验一致性为 `7.3 ppm`（`811.75 nm`）与 `0.0125%`（`750.59 nm`）。44 条高置信度 NIST 差异线中 25 条占 `200–1100 nm` 带内总辐射 `12.57%`（`434.92 nm` 占 `2.40%`、`1057.90 nm` 占 `2.32%`）。全部新物理输出标记 `simulation_assumption_only=True`，不替代实验标定。
5. **已知问题与未运行项**：无磁场 Bohm 近似在 `ne=5e16 m^-3, Te<=2.5 eV` 时仍给出 `n_i/n_e < 1`（`3.0 eV, L_eff=0.05 m` 时 `0.6800`）；Web 工作台表单尚未暴露 `boundary`/`transfer` 字段；44/57 条辐射差异线、激发态 DR、`F019` 复合回流、双麦克斯韦 EEDF 及无过滤全量 pytest 均未运行或未闭合。本轮分支未推送。
6. **接续计划**：任务与起始提交：R4.10 第一阶段固定本地提交（起点 `04f486e`）｜Antigravity `research` 子智能体（备选 Codex `gpt-6.2-sol`，可用性由接手者核实）｜独立只读审查、高推理｜核对 L1 纯净度、`boundary=None, transfer=None` 零漂移、OpenAPI 与归档身份同步、`voigt_slab_escape_factor` 数学与测试、Check 11/13/19、`outputs/r4-10/dcms-study/summary.json` 一致性及 Markdown GFM 格式｜`Critical=0 / Required=0` 后待负责人按 PR #91 → PR #92 顺序合并并决定 R4.10 推送及第二阶段范围（优先评估高权重辐射跃迁、`F019` 回流与双麦克斯韦/磁化约束系数）。


## R4.10.1 独立审查整改与复验（2027-01-01）

1. **改动**：起点 `7243b67`（分支 `codex/r4-10-dcms-open-boundary`，未 amend、未推送）。基于全新独立只读审查（`7d0d5ed2-15d8-4c86-bd94-092086182b21`，`REQUEST_CHANGES`，`Critical: 0 / Required: 5 / Suggestion: 6`）与计划复核整改：`src/arspectwin/simulate/cr_research.py` 在 `uniform_slab_isolated_v1` 下以衰减后 `radiance` 重算 `key_lines`、`main_lines`、`visible_line_radiance_W_m2_sr` 与 `full_line_radiance_W_m2_sr`，并在 `uniform_slab_grid_v1` 下修正 `out_of_window_line_radiance_W_m2_sr` 使用薄发射窗积分 `thin_window_sum`、显式写入 `discrete_line_fields_transfer="optically_thin"` 与告警说明；`src/arspectwin/kinetics/dcms_boundary.py` 拒绝非有限/负 `raw_beta`、非有限 `raw_tau0` 与非有限 `trapping_rtol`；`src/arspectwin/spectra/self_absorption.py` 对纯洛伦兹 `half_tau >= 1e8` 使用解析渐近展开消除 `ive` 的 `NaN`；`src/arspectwin/cli_commands/core.py` 将触发条件改为 `metastable_wall_loss_s != 0.0 or escape_length_m is not None` 以拦截负值与冗余参数；`docs/R4_10_DCMS_OPEN_BOUNDARY_SPECTRUM.zh.md` 将本机 `file:///` 链接替换为仓库相对路径、修正总密度误差上界为 `<= 9.9e-16` 并刷新两项产物哈希与测试计数；`tests/test_r410_dcms_open_boundary.py` 新增 3 组回归测试（共计 8 项）。
2. **能力**：消除自吸收模式离散线汇总与谱线数组/窗外积分口径不一致、`NaN` 静默钳制掩蔽、超高光深纯洛伦兹 `NaN` 及 CLI 负值/孤立参数静默忽略问题。
3. **命令与结果**：`ruff check --no-cache .` 通过；`mypy src backend` 573 文件 0 错误；`audit_package_imports --check` 通过；定向 pytest（9 文件）**92 passed**（1 warning，35.55 s），整改 `main_line_rows` 类型后复跑 `test_r410_dcms_open_boundary.py` **8 passed**（2.60 s）；`arspectwin.verify` 全栈通过（48 项后端、`oxlint` 0/0、`tsc -b && vite build`）；`verify_textbook.py` PASSED；`git diff --check` 退出码 0；刷新后 `outputs/r4-10/dcms-study/summary.json`（SHA-256 `c1d248a4...`）与 CSV（`86efc727...`）逐字节不变，`cli-smoke.json`（`ec3a3e1b...`）的 `full_line_radiance_W_m2_sr` = `sum(lines)` = `1.9702320965203315`、`key_lines[ArI_811p75]` = `main_lines[0]` = `0.055372803831942166`。
4. **科学影响**：不改变 R4.10 DCMS 物理消融/扫参数值、默认 `crv12_306state` 或闭合 0D 行为；修复自吸收输出摘要一致性与极端光深数值鲁棒性。
5. **已知问题与未运行项**：PR #91/#92 保持 CI 全绿未合并；本轮仍仅本地提交不推送；审查建议项中的纯高斯超高 `tau0` 求积尺度、CLI `--beta-1s4/--beta-1s2` 标量入口、动态 `margin_m` 及第二阶段物理项（44/57 条辐射差异、`F019` 回流、双麦克斯韦/磁化约束系数）待后续按需推进。本轮实际执行模型：Antigravity 宿主当前执行模型（未披露对外版本化模型 ID，以会话上下文为准）。
6. **接续计划**：任务与起始提交：R4.10.1 本地固定整改提交（起点 `7243b67`）｜智能体或平台：Antigravity `research` 全新只读子智能体（备选 Codex Desktop）｜具体模型名或 ID：继承父会话模型（宿主未披露对外版本化 ID；备选 `gpt-6.2-sol`，可用性由接手者核实）｜工作模式与推理档：独立只读审查、高推理｜选择理由：整改集中于自吸收摘要口径、逃逸因子数值边界与 CLI 负例拦截，需独立核对无回归且无需修改文件｜交付与验收：确认 5 项 Required 与 2 项计划复核修复闭合、无新增 Critical/Required 后交负责人按 PR #91 → PR #92 合并并决定 R4.10 推送及第二阶段范围。


## R4.10 闭合收尾：双麦克斯韦 EEDF、Web 工作台闭环与专项物理归因（2027-01-01）

1. **改动**：起点 `c9375e4`（分支 `codex/r4-10-dcms-open-boundary`，未 amend、未推送）。后端：`src/arspectwin/kinetics/dcms_boundary.py` 收口 `bool`/`np.bool_` 防护并新增 opt-in `hot_electron_fraction`/`hot_electron_temperature_eV` 线性混合与调和平均 Bohm 有效温度；`src/arspectwin/simulate/cr_research.py` 校验 `hot_te > te`、硬温度界与双温告警；`backend/cr_research_archive.py` 同步 McElroy 节点/硬界校验并在 `compare_results` 比较路径新增 `_normalize_json_numbers`（统一规整为 IEEE-754 `float64`，修复 V8 `JSON.stringify` 大数整数往返 422 且不改摘要哈希）；`src/arspectwin/cli_commands/core.py` 新增 `--sheath-edge-factor`、`--hot-electron-fraction`、`--hot-electron-te`；重新生成 `frontend/src/api/generated/api.generated.ts`；扩展 `tests/test_r410_dcms_open_boundary.py`；新增 `scripts/r410_closure_physics_study.py`。前端：`frontend/src/types/crResearch.ts`、`utils/crResearch.ts`（含 `boundaryEquals` 与 `OPEN_BOUNDARY_DCMS_RESEARCH_CANDIDATE` 标签）、`utils/crWorkflow.ts`、`workspaces/cr-simulation/CRSimulationWorkspace.tsx`（DCMS 折叠面板与一键工况预设）、`CRResultPanels.tsx`（只读 `boundary_diagnostics`/`transfer_summary`）、`frontend/tests/crResearch.test.ts` 与 `frontend/e2e/r3_1_cr_workflow.spec.ts`。文档：新增 `docs/R4_10_CLOSURE_REPORT.zh.md`，更新 `TASKS.md`、`tasks/plan.md`、`docs/project_status.zh.md`。未改动冻结资产、默认 `crv12_306state`、`.gitattributes` 或 `EXP-AR-v1.0.0`。
2. **能力**：完成 R4.10 全端（Python/CLI/REST/Web/归档复算/E2E）开放边界 DCMS 闭环、双麦克斯韦 EEDF 支持与三项专项物理研究闭合（`F019` 归因、44 异常敏感度、磁化约束与双温扫参 + 适用域矩阵）。
3. **命令与结果**：最终全量门禁见提交前复验输出；已完成 `scripts.r410_closure_physics_study`（退出码 `0`，`outputs/r4-10/closure-study/summary.json` SHA-256 `66cfd344...`、CSV `661befd2...`、第二资产根跨进程复算 `0cae47547dae` 五项全 `true`、`archive-replay-r410.json` `360f1b9b...`）与 Playwright Chromium `r3_1_cr_workflow.spec.ts`（**3 passed / 1 skipped**，`default CR workspace` 51.6 s、`advanced workspace` 557 ms、`open-boundary DCMS` 55.9 s）。
4. **科学影响**：确认 `F019` 高 `RR/CI`（`1,100.1`）属低温低密度辐射主导（`sum(A)/(ne*k_iz)=13,877.3`，`F019→T07` 仅 `1.60%`，DCMS 下 `0.0001`），无需单改速率；44 条高置信度 NIST 异常（25 条高评级子集）使 `415–455 nm` 蓝区下调 `56.25%`（`56.48%`），因能级/波长差达 `0.0294–0.2189 eV` / `0.44–573.11 nm`，正式替换需对齐后获批；磁化约束在 `2.0 eV` `1.533% Bohm` / `2.5 eV` `10.31% Bohm` 达到准中性，双麦克斯韦 `f_hot=10%` 抬升 `1.5 eV` `ni/ne` 约 250×（`TBR/wall <= 2.24e-8`）。全部新增功能标记 `simulation_assumption_only=True`。
5. **已知问题与未运行项**：PR #91/#92 保持 CI 全绿未合并；本分支仅本地提交不推送；44 条辐射异常正式替换、激发态 DR 率表、3 份历史 LXCat 链接与 M1 冻结报告恢复、金属溅射种及 E4–E6 实验反演留待负责人审批与 R5；未重跑无过滤全量 pytest。本轮实际执行模型：Antigravity 宿主当前执行模型（未披露对外版本化模型 ID，以会话上下文为准）。
6. **接续计划**：任务与起始提交：R4.10 闭合收尾本地固定提交（起点 `c9375e4`）｜智能体或平台：Antigravity `research` 全新只读子智能体（备选 Codex Desktop）｜具体模型名或 ID：继承父会话模型（宿主未披露对外版本化 ID；备选 `gpt-6.2-sol`，可用性由接手者核实）｜工作模式与推理档：独立只读审查、高推理｜选择理由：涉及前后端跨层契约、归档数字规整与三项专项物理结论汇总，需独立核对零回归、数值一致与冻结边界｜交付与验收：确认 `Critical=0 / Required=0` 后待负责人按 `PR #91 → PR #92` 顺序合并，再决定推送 R4.10 分支及启动 44 异常正式对齐或 R5 实验反演。

## PR #93 审查整改与 R4.11 验收计划（2027-01-02）

1. **改动**。从 `codex/r4-10-dcms-open-boundary@301bbc2` 接续。新增浏览器测试专用合成模型；修正自吸收输出与图表、CSV 标签；让逃逸因子诊断和 `F019` 通量分解使用实际求解矩阵；收窄归档保存对浏览器整数拼写的兼容。平台为 Codex Desktop，实际模型 ID 未暴露。
2. **能力**。无本地原子资产可执行 DCMS 浏览器闭环。自吸收输出区分本征体发射系数、光学薄离散线和出射光谱，旧版记录仍可读取。真实候选专项由 `ARSPECTWIN_E2E_CR_MODEL` 启用。
3. **命令与结果**。`npm run test:e2e` 空资产根 13 项通过、13 项跳过。真实 R4.9.4 模型的 DCMS 专项通过。定向 pytest 64 项、`npm test` 46 项通过。`python -m arspectwin.verify` 通过 48 项后端测试及 Ruff、mypy、前端 lint 和 build。L0–L6 导入、19 项架构检查、OpenAPI 同步与教材验证通过。
4. **科学影响**。最终布居所用的逃逸因子用于 `F019` 开放工况复算，收支相对残差 `2.40444e-16`。原子能隙审计文件经哈希核对并复算 4,219 条阈值计数。`F019` 的复算结果保存在 `outputs/r4-10/review-301bbc2/f019.json`。冻结数据文件未参与写入。
5. **已知问题与未运行项**。旧自吸收或陷获归档逐值复算时会报告这些字段的语义差异。准中性反求壁损失仍属条件约束。远端 CI、最终固定提交独立审查、实验验证、原子数据数值替换及预测模式尚待验收。
6. **接续计划**。PR #93 整改固定提交｜Codex Desktop｜`gpt-6.2-sol`，实际 ID 由接手者核实｜high、全新独立只读｜本轮修改跨求解、归档与工作台｜核对浏览器测试夹具隔离、残差、历史归档读写和远端 CI。随后按 [R4.11 验收计划](plan.md#r411-dcms-零维全局模型与理论源谱) 从合并后的 `main` 开始，首先实现粒子与能量账本并评审物理假设。

### 独立复审整改（起点 `d9befb4`）

1. **改动**。独立只读审查提出两项 Required。修正两份科研 CSV 和工作台窗外辐亮度标签，为两份专项复算脚本分配独立输出目录，为网格窗口积分添加 OpenAPI 字段说明。
2. **能力**。同一命令可反复复算到不同目录。跨资产根子进程在指定的新文件中记录结果，历史 CSV 和汇总保持可读。
3. **验证**。使用临时目录调用两个脚本入口，均能生成两个不同的新目录且保留历史文件字节。Ruff、教材和前端构建通过。真实源谱输出与归档复算另留本地证据。
4. **科学影响**。R4.11 在 585 态只读数据上统一跨价态基态零点，1,201 条表观负电离能隙全部转正。两组开放工况的原子内能账本闭合，电子吸收功率及壁、气体换能仍待纳入模型。
5. **未验证项**。原始通道阈值、实验验证及 R4.11 预测模式尚未验收。独立复审通过后以 PR 最新提交的 CI 为准。
6. **接续计划**。PR #93 最新固定提交｜Codex Desktop｜`gpt-6.2-sol`，实际 ID 待接手者核实｜high、全新独立只读｜复核两个 Required 的闭环和新旧证据区分｜给出审查结论，后续跟踪固定提交 CI 与合并授权。

## R4.11 DCMS 零维全局模型闭合

1. **改动**。从 `a7e3168` 启动本地分支 `codex/r4-11-dcms-global`。在现有开放 CR 求解上新增粒子与能量账本、冻结节点正密度搜索及 CLI、REST 和浏览器入口。执行平台为 Codex，实际模型 ID 未暴露。
2. **能力**。`dcms-global/1` 报文区分固定电子密度与正密度括根，按输入功率容差报告闭合节点或残差。保存宽波段出射谱及原子内能、电子能量和离子电荷通量。PVD 单区合成报文已回环。
3. **命令与结果**。`pytest` 定向 66 项通过，`arspectwin.verify` 48 项后端与前端构建通过，46 项前端单测、19 项架构检查及真实 Chromium 专项通过。实际 CLI 节点扫描与 `scripts.r411_dcms_study` 分别生成 `outputs/r4-11/run-235379b33c6b/`、`outputs/r4-11/study-_yux3s4t/`。
4. **科学影响**。585 态候选在 2.0 eV、0.55 Pa 得到准中性正根 `4.98397e16 m⁻³`，在声明的合成损失参数下所需吸收功率 `0.90243 W`，与独立输入 `1 W` 超差。11 个固定密度光谱工况均成功，只读核查更新真空紫外高权重异常排序。见 [闭合报告](../docs/R4_11_DCMS_GLOBAL.zh.md)。
5. **已知问题与未运行项**。设备实测与独立输运输入尚未建立。连续温度求根、可信 NIST 子集联动替换、多因素适用域、PVD 多价态无损回写与实验科学门禁仍待验收。本轮未执行无过滤全量测试。
6. **接续计划**。R4.11 最终本地固定提交｜Codex Desktop｜`gpt-6.2-sol`，实际 ID 待接手者核实｜high、全新独立只读｜复核矩阵账本与模型边界｜核查解析解和真实节点，验证 CLI/API/浏览器、冻结数据身份与公开输入口径。之后由负责人核准外部输运、吸收功率与连续温度依据。

独立初审 `d04e8df` 提出两项 Required。整改后，两温总压只接受单电子组分，重粒子总压继续支持双组分。正密度括根保留严格零残差端点，同号近零端点按无括根呈报，解析回归覆盖只在零密度极限逼近准中性的网络。补齐原子异常按光学薄功率加权排序的复算入口。

独立复审核对到 `1–10 m⁻³` 端点的浮点舍入仍会制造零或假变号。追加符号分辨门槛，`1e-8` 内的端点标记为符号待定，三个正密度下限回归均应拒绝只在零密度极限出现的假根。

## R4.12 自洽 DCMS 放电求解、物理能损模型、原子数据精化与跨项目联动（2027-01-02）

1. **改动**：从 `08b5735` 创建本地分支 `codex/r4-12-dcms-self-consistent`（不推送、不合并 PR #93/#94）。新增 `src/arspectwin/kinetics/dcms_physics_models.py`、`src/arspectwin/simulate/pvd_bridge.py`、`scripts/r412_atomic_refinement.py`、`scripts/r412_pvd_linkage_verify.py`、`scripts/r412_multifactor_study.py`、`tests/test_r412_dcms_self_consistent.py`、`tests/test_r412_pvd_bridge.py`、`frontend/e2e/r412_dcms_joint.spec.ts`、`docs/R4_12_DCMS_SELF_CONSISTENT.zh.md`；扩展 `dcms_ledger.py`、`dcms_boundary.py`、`dcms_global.py`、`cli_commands/core.py`、`api.generated.ts`、`DCMSGlobalPanel.tsx`、`crResearch.ts`、`dcms_fixture.py`、`r411_dcms_global.spec.ts` 及状态台账。冻结模型、默认 `crv12_306state`、`configs/models/*`、`data/manifests/*`、`.gitattributes`、`EXP-AR-v1.0.0` 与 `PVDPlasmaTwin` 均未改动。
2. **能力**：交付 `dcms-global/2` 联合 $(T_{\mathrm{e}}, \ln n_{\mathrm{e}})$ 求解（保留 `dcms-global/1` 兼容、零光谱插值、多解/折点/假根守卫与零近似局部锚点分支跟踪）、L1 物理能损与磁化圆柱输运模型、P2 账本完整性守卫（含 `collisional_mixing`）、`pvd-bridge` 纯文件跨项目联动（含 `Ar++` 无损侧车）、工作台 `joint_solve` 展示与干净 CI 合成 E2E。
3. **命令与结果**：三套真实 585 态研究运行全部完成并保存于 `outputs/r4-12/`（`atomic-candidate/run-svsk5dxm`、`pvd-bridge/run-gw8xuzwr`、`multifactor-study/run-3l76g2fw`，已清理所有中止目录），产物 SHA-256 详见 [R4.12 报告](../docs/R4_12_DCMS_SELF_CONSISTENT.zh.md#7-复算命令与本地产物清单未入库)。最终工程门禁（Ruff、mypy、L0–L6、19 项架构检查、定向 pytest、`arspectwin.verify`、前端单测、干净 CI Playwright、教材与 GFM 数学检查）及本地提交复审记录见下续。
4. **科学影响**：首次在 585 态候选上不调壁损失率实现三组 Voigt 自洽闭合（`cyl_B003_20W_voigt`: `3.647 eV / 7.332e16 m⁻³`、`unmag_bohm_50W_voigt`: `3.123 eV / 1.497e17 m⁻³`、`r411_842_1W_voigt`: `1.992 eV / 5.667e16 m⁻³`）；多因素扫描 `288` 组闭合 **`141` 组**（`47/96` 放电）；雅可比条件数 **`80,352.02`**；NIST 精化候选（3 个 `5p` 态、10 条 `Aki`、1,252 条波长、4 态交叉拒绝）使 `415–455 nm` 蓝区 `-20.59%`、`ne` `+0.064%`；68 条 `FAC82→T01` 确认 `+1.09263 eV` 偏移；`PVDPlasmaTwin`（`1.0 Pa, 20 W`）正演一致、无损保留 `Ar++` 并 Voigt 自洽闭合于 `3.133 eV / 8.455e16 m⁻³`。
5. **已知问题与未运行项**：`0.20 Pa` 小腔体超 4.5 eV 上限、`0.55 Pa / 40 W / 0.03 T` Voigt 30 次 Picard 未收敛（`1.462e-5`）、`LOO 3.5 eV` 下 `continuous_upsilon_te_v1` 触发单节点 `1e-6` 残差门禁（`3.7e-6`）、`0.55 Pa / 50 W` `PVDPlasmaTwin` 源态 `4.5475 eV` 越界、`dataset.json` 磁盘 CRLF 哈希与逻辑 LF 哈希差异已如实登记；未运行无过滤全量 pytest 与实验标定；精化候选未注册，PR #93/#94 保持开放未合并。
6. **接续计划**：R4.12 本地固定提交｜Antigravity `research` 子智能体（推荐 `Gemini Neon (High)`，备选 Codex Desktop `gpt-6.2-sol` high；本轮实际执行为 Antigravity 当前规划/执行会话，具体外部模型 ID 由接手者核实）｜全新独立只读审查｜核对 `dcms_global.py`、`dcms_physics_models.py`、`dcms_ledger.py`、`pvd_bridge.py`、交叉过滤脚本、门禁输出与本地产物 SHA-256｜`Critical=0 / Required=0` 后再由负责人决策 PR #93 → #94 → R4.12 推送合并、精化候选注册审批及下一阶段实验/反演规划。

### 独立审查整改（针对 `ff63c53`）

- 针对 `ff63c53` 独立只读审查（`REQUEST_CHANGES`, `Critical: 0 / Required: 4 / Suggestion: 9`），以独立新提交修复全部 4 项 `Required`（R1 精确 Fokker–Planck 弹性能损核、R2 电子功率拒绝 `"effective"`、R3 浮动鞘层与 Hobbs–Wesson 钳位 $\gamma_{\mathrm{eff}}$ 通量一致、R4 HTTP 禁止自定义 Puech 路径）及 `S4/S6/S8`（`arrays_file` 越界校验与 `with np.load`、激发/退激发轴校验与 `newline="\n"`、消除 `-0.0` 与外层 `truncated` 跳出），补齐 5 项回归测试；既有 `outputs/r4-12/` 主运行数值因低弹性占比（总功率差 `< 5e-6` ）、无 `effective` 过程、主运行 $\gamma = 0$ 而保持有效。详见 [R4.12 报告第 9 节](../docs/R4_12_DCMS_SELF_CONSISTENT.zh.md#9-独立审查整改针对-ff63c53)。

## R4.13 纯氩光谱正演核心收敛（Milestone M1 第 1 轮，2027-01-02）

1. **改动**：从 `main@8ace34b`（PR #93–#95 已按序合并并清理旧分支）新建本地分支 `codex/r4-13-forward-core-convergence`（未推送、未合并）。新增 [specified_species_solver.py](../src/arspectwin/kinetics/specified_species_solver.py)、[test_r413_forward_core.py](../tests/test_r413_forward_core.py)、[r413_forward_core_verify.py](../scripts/r413_forward_core_verify.py)、[R4_13_FORWARD_CORE_CONVERGENCE.zh.md](../docs/R4_13_FORWARD_CORE_CONVERGENCE.zh.md)；更新 [atomic_dataset_solver.py](../src/arspectwin/kinetics/atomic_dataset_solver.py)、[cr_metrics.py](../src/arspectwin/simulate/cr_metrics.py)、[cr_research.py](../src/arspectwin/simulate/cr_research.py)、[dcms_global.py](../src/arspectwin/simulate/dcms_global.py)、[core.py](../src/arspectwin/cli_commands/core.py)、[cr_research_archive.py](../backend/cr_research_archive.py)、[api.generated.ts](../frontend/src/api/generated/api.generated.ts)、[types/crResearch.ts](../frontend/src/types/crResearch.ts)、[utils/crResearch.ts](../frontend/src/utils/crResearch.ts)、[crWorkflow.ts](../frontend/src/utils/crWorkflow.ts)、[controllers/crResearch.ts](../frontend/src/controllers/crResearch.ts)、[crExport.ts](../frontend/src/utils/crExport.ts)、[CRSimulationWorkspace.tsx](../frontend/src/workspaces/cr-simulation/CRSimulationWorkspace.tsx)、[CRResultPanels.tsx](../frontend/src/workspaces/cr-simulation/CRResultPanels.tsx)、[crResearch.test.ts](../frontend/tests/crResearch.test.ts) 及状态台账。冻结模型、默认 `crv12_306state`、`configs/models/*`、`data/manifests/*`、`.gitattributes` 与 `EXP-AR-v1.0.0` 未改动。
2. **能力**：交付指定粒子状态内部 CR 正演模式（ `specified_state` ，解耦跨价态过程、逐非零物种校验残差与守恒、支持 Ar I 内部壁淬灭与辐射陷获及双麦克斯韦），保留耦合 CR（ `fixed_ne` / `quasineutral` ）并新增顶层 `charge_balance` 与 `state_constraint`（非准中性 `fixed_ne` 显式告警）；完善三层物理量语义（ `quantity_semantics` ）与分物种虚拟仪器期望计数（ `species_instrument_expected_counts` ）；通过 `PrecomputedCRState` 消除 `dcms_global.py` 重复求解漂移；CLI、REST、归档（兼容预 R4.13 历史归档回放）、OpenAPI 与前端最小工作台同步贯通。
3. **命令与结果**：`ruff check .` 0 错误、`mypy src backend`（578 文件）0 错误、包导入边界通过、历史 4 份 `docs/reports/*` 已还原且 19/19 架构检查通过；定向 pytest 全套 14 文件首轮 118 passed / 1 failed（合成两物种缺省 `ArIII` 键断言），整改 4 处细节（缺省 `ArIII` 身份规范化、单物种约束描述、Picard `base_pop_map`、2 物种忽略 `ArIII: 0.0`）后复跑 6 文件 68 passed + `test_r413_forward_core.py` **10 passed**；`arspectwin.verify` 全栈通过（48 项后端、`oxlint` 0/0、`tsc -b && vite build`）；前端 `npm test` **47 passed**；干净 CI 全套 Playwright Chromium **20 passed / 8 skipped / 0 failed**（1.8 m）；`verify_textbook.py` PASSED、`GFM_ERRS: []`、`git diff --check` 通过；585 态真实候选验证位于 `outputs/r4-13/run-b04d4831/`（未入库，SHA-256 见 [R4.13 报告](../docs/R4_13_FORWARD_CORE_CONVERGENCE.zh.md#5-本地产物清单与复算命令未入库)）。
4. **科学影响**：在 585 态真实候选上首次验证 `specified_state` 显式解耦 3,438 条跨价态过程且逐块残差 `<= 1.56e-22`、守恒误差 `<= 6.58e-16`；三层物理量线性叠加误差 `<= 1.59e-15`；光程 $L=0.02\text{ vs }0.05\ \mathrm{m}$ 本征体发射系数不变性 `2.67e-16`；`coupled_open_dcms_2p0eV` 准确标出非准中性（ $n_{\mathrm{i}}/n_{\mathrm{e}}=0.01535$ ）并通过归档复算 `b9eeaf7908d6`；`dcms-global/2` `classical_collisional_v1` 单状态移交 `max_species_density_rel_diff = 0.0`。本轮不改变冻结物理常数、速率公式或既有适用域判据。
5. **已知问题与未运行项**：R4.13 定位为纯氩正演核心收敛（Milestone M1 第 1 轮），不代表原子数据定量收敛、DCMS 工况参数域验证（留待 R4.14）或完整产品化改版/实验标定（留待 R4.15 及后续）。暂未运行无过滤全量 pytest，亦未推送或发起 PR。
6. **接续计划**：R4.13 本地固定提交（分支 `codex/r4-13-forward-core-convergence`）｜Antigravity `research` 子智能体（推荐；备选 Codex Desktop `gpt-6.2-sol`，可用性与实际 ID 由接手者核实；本轮执行为 Antigravity 规划/执行会话）｜全新独立只读、high｜独立核对分块内部 CR 解耦、电荷平衡诊断、三层线性叠加、单状态移交与预 R4.13 归档兼容｜给出固定差异审查结论（Critical/Required/Suggestion），达 `Critical=0 / Required=0` 后由负责人决定是否推送/合并并启动 R4.14。

### 独立审查整改（针对 `2d04140`）

- 针对 `2d04140` 独立只读复审（`REQUEST_CHANGES`, `Critical: 0 / Required: 2 / Suggestion: 5`），以新提交修复全部 2 项 Required 与 S1–S4：
  - **R1**：`frontend/src/utils/crResearch.ts` 中 `draftFromRequest` 对稀疏 `specified_state` 请求将被省略价态回填为 `'0'`（不再静默注入 `'9.95e19'`/`'5e16'`），补充 `{ ArII: 1e16 }` 与 `{ ArI: 9.95e19 }` 往返断言；
  - **R2**：`backend/cr_research_archive.py` 中 `is_pre_r413_result` 排除 `mode == "specified_state"` 并将 `_R413_FORWARD_FIELDS` 兼容剥离置于 `is_pre_r413_result` 门控下，补充 2 项防篡改负例测试；
  - **S1–S4**：`CRResultPanels.tsx` 上下文显示实际 `total_argon_density_m3`、`CRSimulationWorkspace.tsx` 增加 `effectiveSpeciesView` 回退、同步 `requestEquals`/`draftMatchesRequest`、`specified_species_solver.py` 校验 `max_trapping_iterations` 为整数。
- 复验：`ruff` 0、`mypy`（578 文件）0、定向 pytest（`test_r413_forward_core.py` + `test_r3_1_1_cr_archive.py`）**30 passed**、前端 `oxlint` 0/0、`npm test` **47 passed**、`tsc -b && vite build` 通过。

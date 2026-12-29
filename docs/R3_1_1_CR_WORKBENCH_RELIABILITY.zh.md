# R3.1.1 CR 科研工作台可靠性与产品可用性收敛

起始提交：`codex/r3-1-frontend-cr-workbench` / PR #80 基线 `862c298`（上一轮 R3.1 提交）。本轮不改变 CR 核心物理公式、冻结数据集与来源哈希、默认物理参考模型、McElroy 冻结温度策略、既有科学证据/适用域判据与实验验证门禁。

## 1. 修复的问题

### P0-01 大规模光谱绘图稳定性

- `SpectrumChart` 与新增纯数据模块 `frontend/src/utils/spectrumData.ts` 全部改为循环/归约计算有限区、可视范围和纵轴极值，移除 `Math.min(...array)`/`Math.max(...array)` 大数组展开，避免 300,001 点或三模型叠加触发 JavaScript 参数上限 `RangeError`。
- 单调波长轴使用二分查找确定可见索引范围与最近悬停索引；绘图路径按像素列进行 **min/max 包络采样**（保留每列峰值、弱/谷值、首尾点与断点），不再等间隔丢点；原始结果数组不修改，导出仍使用完整原始数组。
- 绘图路径、纵轴范围与刻度在 `useMemo` 中按数据、视图、对数/隐藏曲线缓存；悬停只更新垂直参考线与读数，不重建全部路径。
- 线性/对数纵轴均显式处理零值、负值、`NaN`/`Infinity`：线性轴保留有限值并断开非有限段；对数轴跳过非正值、显示警告并在当前视图无正值时临时回退线性显示（不宣称对数可显示零/负）。
- 新增单元测试覆盖 48,001 / 144,003 / 240,001 / 300,001 点及三序列；Chromium E2E 使用明确标注的合成渲染夹具验证 300,001 点单谱与 3×144,003 点叠加、图例显示隐藏和峰值保留。

### P0-02 保存运行与复算身份的原子性

- 后端新增 `backend/cr_research_archive.py`，在既有受控 `runs/cr_research/<12hex>` 本地目录保存完整 `result.json`、`request.json` 和哈希绑定 `manifest.json`（manifest 摘要字段与 `result.json` 逐字段交叉校验），并接入既有统一运行索引/清单（新增 `cr_research` run kind、manifest/artifact 路由）。保存执行幂等去重与身份校验，读取校验请求哈希、完整结果哈希、内容哈希（排除非确定性 `timings_s`）与清单标签；删除限制在受控根内并拒绝路径逃逸/链接路径。
- 前端移除 localStorage 摘要持久化，改为后端归档列表 + 完整归档详情读取：刷新/重启后可点击“加载完整归档结果”直接恢复完整结果，无需重新计算；保存失败/加载失败/删除失败均显示明确错误，不再静默保存。
- 复算验证改为调用 `POST /api/scene-lab/virtual/coupled-cr/research/runs/{run_id}/verify`：分别核对身份（模型、数据集哈希、条件身份、观测身份、输入参数、快照/评价策略）、数值输出（布居、分数、光谱数组、谱线与关键线、残差、求解验收等）、质量/证据（适用域、失败判据、警告等）与来源/解析模式；不再仅凭身份相同宣称逐字段复现成功。
- 仅当身份、数值与质量核验全部通过才更新保存运行的 `reproducedAt / reproductionVerified / verification` 元数据；核验失败时保留原保存结果、摘要、哈希和既有验证状态，将异常复算详情写入独立 `reproduction.anomaly` 记录，前端不提供把异常结果混入已验证运行的路径。保存请求按结果身份键控，旧结果在途保存的迟到响应只追加其自身归档记录、不会覆盖新结果的保存状态；归档详情加载使用独立序号并在新计算/新结果/草稿编辑时中止，迟到归档响应不能覆盖新结果；覆盖真实成功、数值不一致、资产变化/缺失、删除、取消、重复保存、并发保存、归档加载竞争、迟到响应与清单/结果篡改用例。

### P0-03 完整合法 CR 参数扫描模式

- 前端预检与控制器共享 `buildScanPlan` 契约（`frontend/src/utils/crWorkflow.ts`）：支持固定电子密度模式扫描 Te、固定电子密度模式扫描 ne、准中性模式扫描 Te（请求 `ne_m3=null`，结果点使用后端返回的 `result.ne_m3`），并在请求前明确拒绝准中性模式扫描固定 ne。
- McElroy 正式模型仍严格限定冻结温度节点，不启用连续温度插值；扫描请求输入与后端返回 `result.input` 逐值校验，禁止静默调整工况。
- 扫描逐点记录计划请求、实际结果、失败点并在单点失败后继续其余点；取消仅停止浏览器等待，不宣称服务器已取消当前点；导出记录包含完整计划请求、每点条件/观测身份、数值/适用域/截断差异、失败与取消状态。

### P0-04 同工况多模型比较科学语义

- `buildComparisonPlan` 在启动任何计算前检查每个模型的 `model_scope`、支持模式、密度含义、资产状态与观测/等离子体条件，禁止把全耦合 CR（总氩密度）与固定 Ar II 密度内部对照混为同物理工况；内部模型保留独立运行/同类范围对照能力，UI 对跨 scope 勾选禁用并显示原因。
- 对照状态改为独立比较条件记录：保存共享观测与工况参数、model_scope、密度含义、逐模型请求与独立 `condition_identity` / `observation_identity`；导出记录不含“首个模型共同条件哈希”，`condition_identity_policy=per_model_independent`。
- 仅当各结果波长/像素网格逐点一致时才直接叠加；不一致时不做重采样，分别展示各模型原始定量光谱。表格与详情独立区分数值验收、物理适用域、截断/净通量差异、数据来源与模型范围。

## 2. 前端产品可用性收敛

### P1-01 模型选择与精度

- 默认模型严格服从后端注册表 `default_model_id`；显式研究候选仅在界面提示并提供手动选择按钮，不再自动替换默认科学模型。
- `numberToInput` 使用精确 round-trip 字符串（`String(value)`），不再用 6 位指数格式化截断参数；Draft/预检/请求/结果输入/导出保持一致，单测与真实 E2E 校验 16 位小数与高精度 ne 请求值。
- 预检覆盖后端理论网格区间上限（300,000 intervals）、波段、FWHM/高斯宽度、像素数、模式、冻结节点/温度界、密度含义与资产可用性；不兼容均给出原因，不静默回退。

### P1-02 运行状态管理

- 状态明确分离：当前草稿 `draft`、在途请求 `pending_request`、最近成功结果 `result / request`、过期标记 `result_stale`、失败/取消 `status / error / last_outcome`。
- 启动新计算、失败或停止浏览器等待均保留最近一次成功结果并显示其原始条件；参数/模型修改时结果保留并标记过期，不丢弃；旧结果质量状态使用结果自身 `model_id` 在目录中查模型，不使用当前选中的其他模型信息。
- 加载归档/对照/扫描结果会终止之前的浏览器等待并递增请求序号，旧响应不得覆盖新结果；取消提示明确说明仅停止浏览器等待，服务器端已开始求解可能继续。

### P1-03 完整结果归档

- 完整结果、请求、谱线、布居、诊断与质量证据写入既有受控 `runs/` 目录下 `cr_research/<12hex>`；manifest 与 request/result 字节双向哈希绑定；列表接口仅返回摘要，详情接口返回完整结果；归档纳入统一运行清单/索引与受控下载路径。
- 浏览器 localStorage 仅不再承担持久化职责；刷新后直接读取后端归档；界面区分“完整结果已归档（未载入）/已在会话载入”，并显示实际归档路径、请求/结果哈希与错误状态。

### P1 界面与交互

- CR 模拟：紧凑顶部工具条、左侧可收起参数面板（操作按钮底部粘性可见、常用/高级参数分离）、结果以源谱/仪器谱切换 + 模型跃迁表/能级布居/粒子分数与关键线/质量来源/求解诊断组织；结果上下文明确显示原始模型、模式、Te/ne/密度、波段、网格/观测参数与策略；未请求完整谱线表时显示明确说明而非空表；谱线表筛选状态按结果身份重置，支持搜索/排序/分页/清除筛选。
- 对照与扫描：对照图例支持显示/隐藏，叠加仅在网格一致时启用；扫描新增真实点关系图（Te/ne 对粒子分数、关键谱线/总辐射亮度；点颜色区分数值验收与适用域；点击点与表格/光谱共享选中状态，不插值/预测），并显示计划/完成/失败/取消状态和完整扫描导出。
- 光谱分析：明确区分“CR 模型跃迁表查询”与“NIST 峰位识别（仅识别候选，不反演参数）”；通过既有 `/api/diagnostics/identify-lines` 契约识别当前 CR 理论源谱或虚拟仪器谱峰位，识别结果与源结果/视图身份绑定，切视图/结果后不沿用旧识别结果；合成单线拟合与 N₂ 转动温度诊断明确标注合成/仅 N₂，不强行接入 CR 光谱或宣称参数反演可靠性。
- 全局视觉：统一工作区间距、表单、按钮、状态、工具栏、表格和空白页；三档桌面视口 1920×1080 / 1440×900 / 1280×720 均无横向溢出并通过截图检查。

### P1 工程结构

- 将 CR 状态与 reducer 移至 `frontend/src/state/crResearchState.ts`，CR 请求/归档/验证/对照/扫描控制器移至 `frontend/src/controllers/crResearch.ts`，规划/导出记录契约移至 `frontend/src/utils/crWorkflow.ts`，图表数据采样移到 `frontend/src/utils/spectrumData.ts`。
- 拆分视图为 `CRModelDetails / CRResultPanels / CRComparisonPanel / CRScanPanel / ScanRelationshipChart / CRAnalysisPanel / CRSavedRunsPanel`；`WorkbenchProvider` 对外入口和跨工作区共享状态保持不变。

## 3. 后端与前端功能覆盖矩阵

| 能力 | 后端 | 前端 | 验证 |
|---|---|---|---|
| 注册表默认模型与角色分组 | `GET .../models` 权威目录 | 默认服从 `default_model_id`，推荐不自动切换 | 单测、E2E 默认页 |
| 冻结温度节点/内部密度约束 | 模型目录 + 请求校验 | 动态表单/预检/节点拒绝 | 单测、真实 E2E |
| 最大规模理论光谱 | `_make_spectrum` 最高 300,001 点 | 循环极值 + 二分/包络采样 | 48k–300k 单测、300k+3×144k E2E |
| 单次 CR 计算与状态分离 | `POST .../research` | draft/pending/result/stale/error 分离 | 单测取消/失败/迟到响应、E2E |
| 固定 ne Te/ne 扫描、准中性 Te 扫描 | 统一 research 服务 | 共享计划契约、关系图、失败点/取消状态 | 单测、真实 E2E 高精度导出 |
| 准中性 ne 扫描拒绝 | 契约拒绝 | 选项禁用/说明/预检拒绝 | 单测、E2E |
| 同工况模型对照 | 逐模型独立 condition/observation 身份 | scope/密度预检、独立记录、图例开关、网格检查 | 单测、真实 E2E |
| 完整归档/恢复/复算验证 | `runs/cr_research` + list/detail/save/verify/delete/artifact；统一运行清单 | 保存/刷新恢复/加载/核验/anomaly 独立展示 | 后端 6 项、单测、真实 E2E、真实资产验证 |
| CR 光谱分析 | 既有 identify-lines/fit/molecular 契约 | 模型跃迁表 vs NIST 峰位识别分离 | 单测、真实 E2E 截图 |
| 一级工作区桌面布局 | 同源静态托管 | 五工作区 × 三视口无溢出 | E2E 15 张截图 |

## 4. 实测性能与测试结果

大规模绘图数据路径（Node，300,001 点三序列，Windows 本机）：

- 有限轴域：约 2.6 ms；三序列纵轴范围：约 8.5 ms；单序列路径构建：约 27.2 ms（1,670 个渲染点）；三序列叠加路径：约 25.0 ms（5,010 个渲染点）；10,000 次单调轴最近邻查找：约 1.9 ms。原始数组保持完整，渲染点数与像素宽度相关而非与原始点数线性增长。

测试（以本轮最终提交前实际运行记录为准）：

- 前端 `npm run lint`：0 warning / 0 error；`npm run build`：通过；`npm test`：43 passed（含 CR 契约/状态/归档并发与加载竞争、NIST 识别契约与 4 档大规模绘图表、零/负/NaN/Infinity）。
- Chromium Playwright 默认：19 项中 18 passed / 1 skipped（strict 项需独立 CLI 结果与显式资产根）；显式本地资产根 + R3 CLI 结果：真实 McElroy45 CLI/API/Web 对照 2 项通过。新增合成 300k 绘图夹具、真实准中性 Te 扫描、保存/复算不一致保护、失败扫描点选择及三视口 15 张布局截图检查。
- Python：`tests/test_r3_1_1_cr_archive.py` 6 passed + `tests/test_r2_architecture.py` 16 passed 共 22 passed；Ruff 通过；mypy 536 文件 0 issues；19 项架构守卫 failed: 0；`python -m arspectwin.verify` 通过；`docs/textbook/verify_textbook.py` 通过。
- 真实本地显式资产根 McElroy45 窄窗（690–711 nm，768 像素）CLI/API 逐字段比较（排除 timings）：无不一致字段；保存端点权威重算后归档成功、完整归档读取成功、独立复算验证 `verified=true`（身份/数值/质量/来源均一致），结果见 `reports/r3_1_1_reliability/real_asset_verification.json`。

## 5. 截图与本地证据

以下为本地未入库证据，位于 `reports/r3_1_1_reliability/`（不随仓库分发）：

- 整改前后关键状态：`before_default.png`、`before_cr_result.png`、`before_analysis.png`、`before_compare.png`；`after_cr_result.png`、`after_cr_line_unavailable.png`、`after_scan.png`、`after_analysis.png`、`after_results.png`、`after_compare.png`。
- 全部一级工作区桌面截图：`after_{1920x1080,1440x900,1280x720}-{cr-simulation,scan-compare,analysis,results,system}.png` 共 15 张。
- 真实资产验证：`real_asset_verification.json`；性能记录：`performance.json`。
- 显式恢复资产根：`outputs/r31_1_test_assets/`（由 `outputs/r2_mcelroy_release/bundles` 的 `cr-restore` 还原，本地忽略目录，可通过同一命令重建）。

## 6. 科学边界与剩余问题

- 所有 CR 结果仍为理论研究候选；不宣称生产准入或实验验证；`crv12_306state` 默认与冻结证据未变；McElroy45 同源截断 2/12、来源替换 0/12 结论保持原状。
- 复算验证结果不写回归档文件（归档保持不可变）；刷新后验证状态需重新执行独立复算，异常记录仅在当前会话独立展示。保存操作会在服务端重新执行一次权威求解以校验提交结果，因此耗时约等于一次 CR 计算。
- 对照/扫描结果当前通过前端 JSON 导出保留完整条件与身份；完整单结果归档使用统一 `runs/cr_research`，未新增扫描/对照批量归档平台。
- 真实 McElroy45 严格域 Web 验收仍依赖本地显式资产根与独立 CLI 结果环境变量；CI 默认跳过该条件项，其余真实 crv12/准中性/归档测试与合成渲染夹具照常运行。

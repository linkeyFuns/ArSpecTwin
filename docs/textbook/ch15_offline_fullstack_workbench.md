> [← 上一章：第 14 章 科研软件架构的真实演化：小计算核、双契约与防静默错误](./ch14_scientific_software_architecture.md) · [返回总目录](./README.md) · [下一章：第 16 章 CI/CD 深度解析：科研代码的自动化“第三方公证人” →](./ch16_ci_cd_deep_dive.md)

# 第 15 章 面向科研的离线全栈工作台设计与安全工程

> **本章学科坐标**：软件工程（核心） · 科学计算（支撑） · 实验物理与诊断（支撑） · 仪器科学（支撑）

### 学习目标

学完本章后，读者应当能够：

1. 阐述科研 Web 工作台与普通互联网应用在运行环境、依赖复现与数据保密上的本质差异，理解 ArSpecTwin 采用“FastAPI + React 单端口同源托管 + 离线零 CDN”架构的工程依据；
2. 掌握“薄适配层（Thin Adapter Layer）”的设计铁律：区分参数单位换算、类型收口（`mypy strict` 逐处显式 `cast` 与 `response_model`）与核心物理计算的职责边界，并从可追溯性角度论证“前端严禁对后端数组做二次科学聚合”；
3. 精准应用面向科研软件的“诚实缺数据 HTTP 契约”（`200 / 400 / 404 / 409 / 422 / 503`），设计兼具跨机可观测性与路径脱敏能力的 `/status` 诊断端点，杜绝以全零数组或空曲线冒充真实光谱；
4. 独立分析并防御本地科研服务面临的四类典型安全边界风险：目录穿越（Path Traversal）与 Windows 目录联接（Directory Junction）逃逸、宿主机绝对路径泄露、子进程命令行选项注入（Flag Injection），以及内容安全策略（Content Security Policy, CSP）回环嵌入漂移；
5. 通过自动化测试与配套实验验证后端 API 契约、缺数据阻断与安全守卫的端到端行为。

---

## 15.1 科研工作台的特殊约束：为何采用“同源单端口托管 + 离线零 CDN”架构

当一套低温氩等离子体发射光谱（OES）模拟与诊断平台逐步演化出几十个命令行子命令、十余种机制诊断视图和数十个历史产物浏览器之后，纯命令行接口（Command-Line Interface, CLI）很快会遇到交互瓶颈：研究者需要在同一个视图中同步审阅宽波段谱线账本、光学厚度 $\tau_0$ 分布、时间分辨扫描热图、Fisher 可辨识性诊断与历史报告溯源清单。

然而，把科研计算内核包装为 Web 工作台，绝不能照搬互联网创业项目的“前后端分离 + 外部云服务 + 公共 CDN”套路。在真实等离子体实验室与工业腔室环境中，科研软件面临三类截然不同的硬约束。

### 15.1.1 实验室断网现实与“离线零 CDN”铁律

许多现代前端模板默认在 HTML 头部引用外部内容分发网络（Content Delivery Network, CDN）上的字体（如 Google Fonts）、图标库或图表脚本（如 jsDelivr、unpkg）。在科研工作台中，这种做法存在三项不可接受的缺陷：

1. **物理断网导致直接白屏**：高校真空腔室控制机、半导体产线分析工作站以及涉密科研内网普遍处于**物理断网（air-gapped）或严格出站受限**状态。只要页面中存在哪怕一条阻塞渲染的外部 `<script>` 或样式表请求，工作台在实验室现场就会卡死或排版崩溃；
2. **第三方供应链版本漂移破坏可复现性**：外部 CDN 的浮动版本链接（如 `@latest`）会在研究者毫不知情的情况下变更脚本行为，违背科研软件“同一提交在多年后依然产生逐字节一致行为”的底线；
3. **隐蔽遥测与元数据外泄风险**：外部资源请求会自动携带 `Referer` 请求头与浏览器指纹，对尚未公开发表的实验光谱分析工作站构成信息暴露面。

打开 ArSpecTwin 的前端入口文件 `frontend/index.html` 与依赖清单 `frontend/package.json`，可以看到极度克制的离线工程选择：

- `frontend/index.html` 全文仅 13 行，除了本地图标 `/favicon.svg` 与模块入口 `/src/main.tsx` 外，**不含任何外域 URL**；
- `frontend/package.json` 的运行时依赖仅有 `react` 与 `react-dom` 两项，开发构建链由 `vite`、`typescript`、`tailwindcss`（`@tailwindcss/vite`）与 `oxlint` 组成，光谱曲线与热图（如 `frontend/src/components/spectrum/SpectrumChart.tsx`、`frontend/src/components/charts/ScanHeatmap.tsx`）采用纯本地 SVG 渲染，不依赖在线字体或云端图表服务；
- 经 `npm run build` 编译打包后，全部 JavaScript、CSS 与矢量资源被内联或输出为带内容哈希的本地静态文件，写入 `frontend/dist/` 目录，拔掉网线后功能完全不受影响。

### 15.1.2 开发态反向代理与生产态单端口同源托管

前后端协作通常面临跨源资源共享（Cross-Origin Resource Sharing, CORS）的复杂性。如果生产环境下要求研究者同时打开两个终端——一个启动后端 API 端口 `8000`，另一个启动 Node.js 前端端口 `5173`——不仅使用门槛翻倍，而且会引入跨源 Cookie、预检请求（preflight）失败、双进程残留端口占用等大量运维噪音。

ArSpecTwin 在 `backend/main.py` 与 `frontend/vite.config.ts` 中设计了一套简洁的**双态同源架构（Dual-Mode Same-Origin Architecture）**：

| 运行模式 | 入口方式 | 请求拓扑 | 同源保障机制 | 适用场景 |
|---|---|---|---|---|
| **开发模式（Dev）** | 后端 `uvicorn`（`:8000`）+ 前端 `npm run dev`（`:5173`） | 浏览器 $\to$ Vite（`:5173`） $\xrightarrow{\text{proxy } /api}$ FastAPI（`:8000`） | `frontend/vite.config.ts` 配置 `/api` 代理转发，同时 `backend/main.py` 仅对 `http://localhost:5173` 与 `http://127.0.0.1:5173` 开放 `CORSMiddleware` | 前端热更新（HMR）迭代调试 |
| **生产模式（Prod）** | 一键启动 `arspec-web` 或 `Start-ArSpecTwin-Fullstack.ps1` | 浏览器 $\to$ FastAPI 单进程单端口（`127.0.0.1:8000`） | `backend/main.py::create_app` 直接托管 `frontend/dist` 静态文件，页面与 `/api/*` 天然同源 | 实验室日常使用、离线交付与端到端回归 |

精读 `backend/main.py` 第 116–143 行，还能发现一处极为精致的工程容错细节（历史审查编号 **M08**）：

```python
if (dist / "index.html").is_file() and (dist / "assets").is_dir():
    application.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @application.get("/", include_in_schema=False)
    def frontend_index() -> FileResponse:
        return FileResponse(dist / "index.html")

    ...
else:

    @application.get("/", include_in_schema=False)
    def frontend_missing() -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content={
                "status": "frontend_not_built",
                "message": "run `npm run build` in frontend/ or start `arspec-web`",
            },
        )
```

为什么条件必须是 `(dist / "index.html").is_file() and (dist / "assets").is_dir()`，而不能只判断 `index.html` 存在？原因在于：若上一次 `vite build` 因磁盘满或 `Ctrl+C` 中断，可能留下仅有 `index.html` 却缺少 `assets/` 子目录的**半成品构建树**。若贸然调用 `StaticFiles(directory=dist / "assets")`，Starlette 会在应用初始化阶段直接抛出 `RuntimeError` 导致整个后端崩溃——连 `/api/health` 和纯 API 调试端点也一并瘫痪！通过双条件检查并优雅降级返回 `503 Service Unavailable`，既给出可执行的修复提示，又保证了 API 探针与后端测试套件在无前端构建的纯 Python 环境中依然正常运行（该行为由 `tests/test_backend_hardening.py::test_half_built_frontend_answers_503_instead_of_crashing` 与 `tests/test_backend_static.py` 回归锁定）。

### 15.1.3 生命周期资源回收与一键确定性启动入口

科研工作台常常持有两类重型系统资源：一是只读历史报告服务缓存的文件句柄，二是统一编排的遗留门户子进程。如果在用户按下 `Ctrl+C` 关闭服务器时未做显式清理，孤儿 Python 子进程会持续占用随机回环端口并锁死 Windows 下的日志文件。

为此，`backend/main.py` 通过 FastAPI 的异步上下文管理器 `lifespan` 统一接管关闭阶段（shutdown hook）：

```python
@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    portals.manager.stop_all()
    m2_retrieval_service.close()
    m1_demo_hub_service.close()
    ...
    close_saved_m2()
```

在启动端，ArSpecTwin 提供了跨平台命令行入口 `arspec-web`（映射到 `src/arspectwin/web.py::main`）以及 Windows PowerShell 封装脚本 `Start-ArSpecTwin-Fullstack.ps1`。精读 `src/arspectwin/web.py` 可以看到三条贴近科研落地的关键实践：

1. **严格默认绑定回环地址**：`--host` 默认为 `"127.0.0.1"`（而非 `"0.0.0.0"`），防止本地未设认证的科研工作台意外暴露到校园网或工业局域网；
2. **可复现依赖安装优先（M09）**：当 `frontend/node_modules` 缺失时，`ensure_frontend` 优先检查 `frontend/package-lock.json` 是否存在——存在时必须执行 `npm ci`（严格按锁文件字节级还原依赖树），仅在无锁文件时才回退到较为宽松的 `npm install`（由 `tests/test_backend_hardening.py::test_ensure_frontend_prefers_npm_ci` 守护）；
3. **环境隔离启动**：`Start-ArSpecTwin-Fullstack.ps1` 强制检查并使用仓库私有虚拟环境 `.venv\Scripts\python.exe`，并附加 `-X utf8` 开关消除 Windows 中文系统默认 GBK 编码导致的配置文件读取乱码，绝不污染宿主机全局 Python 环境。

---

## 15.2 薄适配层原则与前后端科学计算边界

引入全栈架构后，科研项目最容易滑向的工程深渊是**“物理逻辑双写”**：后端为了响应 HTTP 请求顺手重写了一套简化版光谱公式，前端为了画图顺手在 TypeScript 里又算了一遍积分或平均。一旦物理模型升级（例如引入受激发射修正或新展宽机制），CLI 批处理算出的论文数据与 Web 工作台展示的曲线就会悄然分叉，彻底摧毁科研软件的公信力。

ArSpecTwin 在 `AGENTS.md` §12 中为 `backend/` 与 `frontend/` 确立了不可逾越的三道工程边界。

### 15.2.1 `backend/` 的“零物理重写”薄适配层设计

`backend/main.py` 共挂接了 **19 组 FastAPI 路由器**（位于 `backend/routers/`），可按科学职责清晰地划分为四大族群：

| 路由族群 | 代表后端路由模块 | 核心委托对象（`src/arspectwin/`） | 职责说明 |
|---|---|---|---|
| **合成正演与拟合** | `spectrum.py`、`run.py`、`fit.py` | `arspectwin.spectra`、`arspectwin.run`、`arspectwin.portable` | 单线预览、D6 可追溯合成运行（含校验/备份/恢复）与有界拟合 |
| **公开库模拟器与实验接口** | `broadband_ar_i.py`、`m1_simulator.py`、`m2_simulator.py`、`m1_recovery_sim.py`、`experiment.py` | `arspectwin.atomic`、`arspectwin.kinetics`、`arspectwin.instrument`、`arspectwin.experiment` | Ar I/Ar II 宽波段、M1/M2 公开库模拟、含噪反演与 `EXP-AR-v1.0.0` 只读门禁 |
| **13 个历史只读页** | `m1_demo_hub.py`、`m1_research.py`、`m1_exposure.py`、`m1_prediction.py`、`m1_recovery.py`、`m2_retrieval.py`、`m2_mechanism.py`、`m2_mixing.py`、`m2_nodes.py`、`m2_saved.py` | `arspectwin.platform.*`、`arspectwin.datasets.*`、`arspectwin.learn.*` | 懒加载只读封装已保存的科研报告与检索任务，缺数据时显式阻断 |
| **遗留门户编排** | `portals.py` | `workflows/serve_*.py`（31 个脚本） | AST 参数发现、白名单无 shell 启动与日志诊断 |

以最直观的 `backend/routers/scene_lab.py` 为例，观察一个合格的**科研薄适配层（Thin Adapter）**应该做什么、又不该做什么：

1. **只做边界单位换算与契约构造**：研究者习惯输入纳米（ $\mathrm{nm}$ ）与皮米（ $\mathrm{pm}$ ），于是 `SpectrumPreviewRequest`（定义于 `backend/schemas.py`）以 `center_wavelength_nm`、`gaussian_sigma_pm`、`lorentz_hwhm_pm` 接收并执行严格区间校验（例如 `gt=100.0, lt=2000.0`、`sample_count` 限定在 `[101, 200001]` 防止内存耗尽）。进入路由函数后，代码仅做确定性 SI 换算：

$$
\lambda_0 = \lambda_{0,\mathrm{nm}} \times 10^{-9}\,\mathrm{m}, \qquad \sigma = \sigma_{\mathrm{pm}} \times 10^{-12}\,\mathrm{m}, \qquad \gamma = \gamma_{\mathrm{pm}} \times 10^{-12}\,\mathrm{m}
$$

2. **完全委托核心物理内核**：波长网格与 Voigt 本征谱、真空波长坐标契约、合成测试光学厚度与均匀平板辐射传输全部原样调用 `arspectwin.spectra` 的 `intrinsic_spectrum`、`spectrum_v2`、`synthetic_test_optical_depth(..., confirm_test_only=True)` 与 `forward_spectrum`；
3. **原样透传守恒审计量与语义标签**：返回值 `SpectrumPreviewResponse` 直接回传核心库计算好的 `source_integral`、`emergent_integral`、`transfer_retained_fraction` 与 `synthetic_test_only=True`，后端既不重复数值积分，也不擦除“仅限软件测试”的安全水印。

### 15.2.2 静态类型防线：为什么严禁对 `backend.*` 关闭 `warn_return_any`

在将旧的标准库门户读取器（其返回类型常为动态 `dict` 或 `Any`）桥接到现代 FastAPI 路由时，一个常见的偷懒冲动是在 `pyproject.toml` 里为 `backend.*` 单独配置 `warn_return_any = false` 以快速消除 `mypy --strict` 告警。

ArSpecTwin 在第二轮独立审查（R04）中明确叫停了这种做法，并在 `pyproject.toml` 的 `[tool.mypy]` 注释中立下硬规约：

> `backend.*` 与核心计算库适用同等严格的 `strict = true` 与 `warn_return_any` 规则；委托旧读取器时，**必须在调用点逐处使用显式 `cast` 标注**，而不得在模块级关闭检查。

为什么这两者在工程后果上天差地别？

- **关闭 `warn_return_any` 是“全局致盲”**：一旦对整个 `backend.*` 关闭告警，后续任何开发者在路由层不小心把一个返回 `Any` 的未类型化表达式（例如误拼的 JSON 键、返回 `None` 的辅助函数或单位未换算的 NumPy 标量）直接塞进声明返回 `float` 或 `str` 的函数，静态类型检查器都会静默放行，错误被推迟到运行时才爆发；
- **逐处显式 `cast` 是“局部审计标记”**：正如 `backend/history_reader.py` 与 `backend/runs.py` 所展示的：
  ```python
  def overview(self) -> dict[str, Any]:
      return cast(dict[str, Any], self._ensure().metadata())
  ```
  ```python
  status = (cast(str, validated["status"]),)
  artifact_count = (cast(int, validated["artifact_count"]),)
  ```
  每一处 `cast` 都在代码审查中像荧光笔一样标出“此处跨过了动态旧接口与强类型新契约的边界”，且范围严格收束在单行表达式，不会掩盖函数体其余部分的任何类型错误。

与此同时，`AGENTS.md` §12 还要求**所有返回 `dict[str, object]` 的页面端点必须显式声明 `response_model`**（例如 `backend/routers/history.py` 中的 `@router.get("/status", response_model=dict[str, object])`）。这样 FastAPI 会在启动期把响应结构写入 OpenAPI Schema，并在序列化出口执行一致的类型校验，避免无意间把 `Path` 对象或不可 JSON 序列化的内部类直接泄露给响应层。

### 15.2.3 科学可视化铁律：严禁前端对后端数组做二次聚合

这是科研全栈开发中最容易被传统 Web 工程师忽视、却在科学溯源上极其致命的一条红线：

> **前端（`frontend/`）只负责忠实呈现后端给出的权威数组与标量，绝不得在浏览器中对后端已给出的科学数组做二次聚合、重新积分、拟合或派生新的物理量；若界面确需新的聚合视图，必须由后端（乃至核心计算库）新增权威字段并纳入产物校验。**

这一铁律并非纸上谈兵，而是源自 ArSpecTwin 第二轮独立审查中捕获的真实缺陷（**R03**）。在 D6 合成时间分辨扫描运行（`SyntheticRun`）中，核心库生成的四维计数数组 `scan_counts` 具有维度 `(trigger_count, repeat_count, time_bin_count, scan_center_count)`，同时在 `result.npz` 中已经算好并受 `manifest` 与 `receipt` 哈希绑定的三维累计计数数组 `scan_accumulated_counts`（维度为 `(trigger_count, time_bin_count, scan_center_count)`，语义上严格定义为“仅对 `repeat` 轴求和”）。

在早期前端实现中，为了把三维数组画成一张二维热图，界面代码曾在浏览器 JavaScript 里顺手写了一段循环，把多个 `trigger` 切片再次累加或平均后送给热图组件。这一看似无害的“可视化便利”破坏了三条科研底线：

1. **切断哈希追溯链**：屏幕上呈现的矩阵既不在 `result.npz` 中，也不受 `receipt_sha256` 校验覆盖；研究者截图贴入组会 PPT 后，哪怕保留了 `run_id`，也无法从归档文件中直接核对出图上每个格子的原始数值；
2. **引入隐式维度语义扭曲**：不同触发时刻（`trigger`）在脉冲放电（如 HiPIMS）中可能对应完全不同的等离子体演化相位，把跨触发数据静默求和会把时间分辨特征彻底抹平；
3. **表单状态与产物状态错位风险**：若用户改了输入框参数但尚未点击重新运行，按表单数值计算维度会与实际落盘数组失配。

审阅修复后的 `frontend/src/workspaces/results/ResultsWorkspace.tsx`（第 101–121 行），可以看到极其规范的科研前端写法：

```tsx
// 形状直接从产物数组回读，而非读取可能已被修改的表单输入
const scanShape =
  result && result.scan_counts.length > 0
    ? [
        result.scan_counts.length,
        result.scan_counts[0]?.length ?? 0,
        result.scan_counts[0]?.[0]?.length ?? 0,
        result.scan_counts[0]?.[0]?.[0]?.length ?? 0,
      ].join(' × ')
    : '—'

// scan_accumulated_counts 是受 receipt 绑定的权威数组（仅对 repeat 求和）。
// 前端按所选 trigger 直接切片展示，绝不在浏览器内二次聚合。
const triggerCount = result?.scan_accumulated_counts.length ?? 0
const selectedTrigger = triggerCount > 0 ? Math.min(triggerIndex, triggerCount - 1) : 0
const accumulatedSlice = triggerCount > 0 ? result!.scan_accumulated_counts[selectedTrigger] : []
```

前端不再篡改任何数值，而是提供一个“显示触发 `#0, #1, ...`”的切片选择器，将 `result.scan_accumulated_counts[selectedTrigger]` 原封不动交给 `ScanHeatmap` 渲染。屏幕上的每一个像素计数，都能与 `runs/<run_id>/output/result.npz` 中的对应元素逐比特吻合。

---

## 15.3 诚实的缺数据 HTTP 契约与可观测性设计

### 15.3.1 为什么“全零数组与空曲线”在科研软件中是危险谎言

在普通商业管理后台里，当数据库暂时没有记录时，接口返回一个空列表 `[]` 或全零折线图 `[0, 0, ..., 0]` 是司空见惯的“优雅降级”。但在光谱模拟与等离子体诊断软件中，**“缺数据返回零值”是一种极具误导性的科学伪造**：

- 在光谱图上，一条全零曲线在物理上意味着“无辐射发射”或“光学厚度 $\tau \equiv 0$ ”；
- 在拟合残差图上，全零残差意味着“理论模型与实测完美重合”；
- 在机制通量账本中，全零贡献意味着“该激发通道物理上完全关闭”。

更何况，ArSpecTwin 的 `reports/`、`data/raw/`、`data/processed/` 与 `data/calibration/` 按仓库边界规约均不纳入 Git 版本控制（见第 16 章 16.4 节）。这意味着：**任何在一台新克隆的机器上启动工作台的用户，面对的必然是“历史本地报告缺失”的常态，而非偶发异常。** 如果系统在缺产物时强行伪装成 `available=true` 并吐出空数组，研究者极易把“机器缺文件”误读为“物理结果为零”。

### 15.3.2 精读 `docs/backend_error_codes.zh.md`：六类 HTTP 状态码契约

为消除前后端对异常语义的猜测，ArSpecTwin 在 `docs/backend_error_codes.zh.md` 中将全栈后端的 HTTP 状态码收敛为六类正交语义（表 15.1）：

| HTTP 状态码 | 语义定位 | 典型端点 | 关键契约与禁止行为 |
|---|---|---|---|
| **`200 OK`** | 正常结果、健康检查与**可用性探针** | `GET /api/health`、全部 `GET /api/.../status`、正常计算端点 | 缺本地报告或公开库时，`/status` **必须返回 200** 且载荷中 `available=false`，绝不伪造 `available=true`，也不误用 `500` 让浏览器控制台刷红 |
| **`400 Bad Request`** | 门户白名单外名称或 CLI 参数构造失败 | `POST /api/portals/{name}/launch` | 仅用于未知门户名、缺必填参数、非法枚举、负整数或以 `-` 开头的 flag 注入拦截 |
| **`404 Not Found`** | 未知路由、未登记报告种类、未知产物文件名或不存在的 `run_id` | `GET /api/m2/saved/{kind}/*`、模拟器 `/artifacts/{name}` | 仅白名单内产物名允许下载，目录外或未登记名称一律 `404` |
| **`409 Conflict`** | **本地数据/产物边界阻塞**或产物哈希自检失败 | 全部 13 个历史只读页的 `catalog`/`metadata`/`views`/`download`、模拟器缺库运行（如缺 Ar II 导出却请求 `include_ar_ii=true`）、篡改后 `/validate` | 明确告知“请求本身语法无错，但当前机器状态（缺产物或校验冲突）不允许完成该操作”；**严禁返回全零数组或空曲线** |
| **`422 Unprocessable Entity`** | Pydantic 参数越界、非法 `run_id`、路径穿越、物理前提不满足或门户子进程启动崩退 | `POST /api/run/*`、模拟器参数校验、`POST /api/experiment/inspect-intake`、`POST /api/portals/{name}/launch` | 例如 `run_id` 非 12 位十六进制、`../` 穿越、非纯高斯 ILSF 传入解析卷积算子、显示波段超出仪器覆盖 |
| **`503 Service Unavailable`** | 前端静态构建缺失或半成品 | `GET /`（生产托管模式） | 不在启动时崩溃，返回 `{"status": "frontend_not_built", "message": ...}` |

请特别体会 **`200`（探针）与 `409`（数据拉取）分离设计**的巧妙之处：

- 当用户点开左侧导航栏中的任意历史研究页（如 M1 Demo Hub 或 M2 五温度比较）时，React 组件首先调用 `GET /api/.../status`。因为“本机尚未生成 `reports/`”是预期内的合法系统状态而非服务器崩溃，后端返回 `200 OK` 与结构化载荷：
  ```json
  {
    "available": false,
    "message": "FileNotFoundError: ... (config=configs/platform/ar_i_m1_demo_hub_v0.1.0.yaml)",
    "missing": [
      "reports/m1_exposure_jobs_20261007_v0.1.0/exposure-jobs.manifest.json"
    ],
    "config": "configs/platform/ar_i_m1_demo_hub_v0.1.0.yaml"
  }
  ```
  前端据此渲染清晰的“本地产物阻塞提示卡片”，逐条列出 `missing` 中的仓库相对路径，指导用户补齐数据，同时浏览器控制台保持 0 报错；
- 若有外部脚本绕过 `/status` 探针，直接请求 `GET /api/m1/demo/overview` 或 `GET /api/m2/saved/comparison/metadata`，后端的 `backend/routers/history.py` 与 `backend/routers/history.py` 则捕获底层 `RuntimeError` 并果断抛出 `HTTPException(status_code=409, detail=str(error))`——以强状态码阻断静默错误，绝不让调用方拿到伪造的空曲线！

### 15.3.3 懒加载、线程安全与不可伪造的阻塞态

打开 `backend/history_reader.py` 与 `backend/history_reader.py`，可以看到 13 个历史只读服务遵循统一的实现模板：

1. **懒初始化（Lazy Initialization）**：不在进程启动 `import` 阶段去读 `reports/`，而是在首次访问 `_ensure()` 时才构造旧只读读取器（如 `DemoHub(CONFIG)` 或 `SavedTemperatureComparison(reports_root=REPORTS_ROOT)`）。这使得缺报告的新机器能够在不到 1 秒内无错启动整个工作台；
2. **可重入互斥锁（`threading.RLock`）**：由于 FastAPI 同步路由在线程池中并发执行，`_ensure()` 与 `close()` 均受 `self._lock` 保护，防止并发首访重复构造读取器或与停机清理竞争；
3. **故障记忆与真实探测**：一旦底层读取器因缺失清单抛出异常，服务层调用 `format_service_error(error, config=CONFIG)` 缓存脱敏后的错误消息与 `missing` 列表，并在所有数据端点统一复抛 `RuntimeError`。注意 `tests/test_backend_hardening.py::test_status_reports_unavailable_for_really_missing_config` 的设计哲学：测试把 `CONFIG` 指向仓库内一个真实不存在的 YAML 路径，强制走通真实读取器的“文件缺失分支”，而不是用假桩（mock）糊弄过去；
4. **D6 阻塞运行不泄半成品数组（M01）**：在 `backend/runs.py::execute` 中，若核心运行器抛出 `RunBlockedError`（例如配置哈希不匹配 `run_config_hash_mismatch` 或输出数组语义重算未通过 `run_result_invalid`），响应将 `status` 标为 `"blocked"`、填充精确的 `reason_code`，并将全部光谱与扫描数组显式置为空列表 `[]` 与空审计字典 `{}`，由 `test_blocked_run_returns_empty_arrays` 锁死，确保半成品数值绝不混入前端图表。

### 15.3.4 产物校验的密码学信任边界（O1）

科研工作者很容易把“SHA-256 校验通过”等同于“防恶意造假”。`docs/backend_error_codes.zh.md` §3 专门以 **O1（Observation 1）** 明确划定了 `validate_run_artifact` 与独立 `/validate` 端点的**真实信任边界**：

- **能防什么**：校验归档包内 `manifest`、`receipt`、配置快照与 `result.npz` 数值数组之间的**内部自洽性**，能够以极高概率捕获磁盘静默位翻转（bit rot）、传输截断、手动修改单个文件或误覆盖配置导致的漂移；
- **不能防什么**：该机制**不包含外部非对称密码签名（如 GPG / Ed25519 私钥签名与可信时间戳）**。如果存在恶意篡改者同时全量重写整包 `result.npz`、`manifest` 与 `receipt`，内部自洽校验依然会通过。因此，论文投稿或跨机构正式交接时，仍必须在独立渠道（如 Git tag、实验记录本或第三方存证）留存顶层 `receipt_sha256` 并执行人工复核。

---

## 15.4 本地科研服务的安全工程边界

许多科研人员存在一种危险的误解：“我的 Web 工作台只跑在自己电脑的 `127.0.0.1` 上，又不上公网，还需要做安全工程吗？”答案是**绝对需要**。

首先，科研人员日常使用的浏览器会同时打开大量外部网页，恶意页面可以通过跨站请求、DNS 重绑定（DNS Rebinding）或 `<iframe>` 嵌套尝试探测并操控本机 `localhost` 服务；其次，即使没有外部攻击者，脚本误传的相对路径、包含 `-` 的文件名参数或配置拼写错误，同样足以把一个缺乏边界防护的本地服务变成“一键覆写宿主机重要文件的灾难机器”。ArSpecTwin 历经四轮独立安全与代码审查，围绕本地科研工作台构筑了四道纵深防线。

### 15.4.1 纵深防御防目录穿越：`run_id` 12 位白名单与 Windows 目录联接阻断

在 `backend/runs.py` 中，D6 运行服务负责管理 `runs/<run_id>/` 目录下的配置写入、产物校验、ZIP 备份与解压恢复。如果直接用用户传入的 `run_id` 拼接路径 `RUNS_ROOT / run_id`，Python 的 `pathlib.Path` 存在两个极其隐蔽的语义特性：

1. **相对父路径跳出**：若 `run_id = "../../etc"` 或 `"../outside"`，拼接后的路径会直接爬出 `runs/` 目录；
2. **绝对路径重置基路径**：在 Python `pathlib` 中，`Path("d:/repo/runs") / "C:/Windows"` 或 `Path("/repo/runs") / "/tmp"` 会**完全丢弃左侧的 `RUNS_ROOT`**，直接返回 `"C:/Windows"` 或 `"/tmp"`！这会把 `/api/run/backup` 变成“将任意宿主机目录打包并写入 ZIP”的高危漏洞。

为此，ArSpecTwin 在 **HTTP 入口**与**服务层**实施了双层纵深防御（Defense in Depth）：

- **第一道防线（HTTP 边界，`backend/routers/run.py`）**：定义私有校验模型 `_RunId`，通过 Pydantic 正则约束：
  ```python
  class _RunId(BaseModel):
      run_id: str = Field(pattern=r"^[0-9a-f]{12}$")
  ```
  由于 `runs.execute()` 统一使用 `uuid.uuid4().hex[:12]` 签发 12 位小写十六进制标识符，任何含 `/`, `\`, `..`, 盘符 `:`、空字符串或非十六进制字符（如 `"abcdefghijkl"`）的请求，在触碰磁盘之前就会被 FastAPI 直接拦截并返回 `422 Unprocessable Entity`。
- **第二道防线（服务层内核，`backend/runs.py`）**：即使内部 Python 代码绕过 HTTP 路由直接调用服务函数，`_run_dir()` 与 `_contained()` 也会再次校验 `RUN_ID_PATTERN.fullmatch(run_id)`，并执行关键的**解析后包含断言**：
  ```python
  def _run_dir(run_id: str) -> Path:
      if not RUN_ID_PATTERN.fullmatch(run_id):
          raise RunBlockedError(
              "run_id_invalid",
              "run_id must be the 12-character hexadecimal id issued by execute",
          )
      resolved = (RUNS_ROOT / run_id).resolve()
      if not resolved.is_relative_to(RUNS_ROOT.resolve()):
          raise RunBlockedError("run_id_invalid", "run_id resolves outside the runs directory")
      return resolved
  ```

读者可能会问：既然正则 `^[0-9a-f]{12}$` 已经排除了所有斜杠和点号，为什么还要多此一举做 `resolved.is_relative_to(RUNS_ROOT.resolve())`？

答案藏在 `tests/test_backend_run_paths.py::test_directory_junction_escape_is_rejected` 这个极为硬核的测试用例里！在 Windows 系统上，创建普通符号链接（symlink）通常需要管理员提权，但创建**目录联接（Directory Junction，`cmd /c mklink /J`）不需要任何管理员权限**。如果 `runs/0123456789ab` 是一个合法 12 位十六进制名字、底层却指向 `runs/` 外部敏感目录的重解析点（reparse point），单靠正则校验会被完全穿透！而 `Path.resolve()` 会跟随目录联接解析出真实物理目标路径，随后 `.is_relative_to(RUNS_ROOT.resolve())` 立即判定其逃逸并阻断（`reason_code="run_id_invalid"`），确保任何校验与 ZIP 写入都无法触及外部目录。测试还进一步验证了“拒绝发生在 `mkdir` 之前”，非法 ID 甚至不会在 `runs/` 下留下任何垃圾空目录。

### 15.4.2 宿主机绝对路径脱敏：`display_path` 与 `sanitize_paths`

早期版本的 `/status` 与备份恢复端点曾直接把 Python 异常文本（如 `FileNotFoundError: [Errno 2] No such file or directory: 'C:\\Users\\alice\\Lab\\ArSpecTwin\\reports\\...'`）原样返回给前端。这不仅泄露了宿主机的用户名与内部目录结构（历史审查 **M10** 与 **P2**），而且当开发者把报错 JSON 发给另一台 Linux 机器上的协作者时，Windows 绝对路径毫无可读性。

`backend/runs.py`（第 38–105 行）通过三个协作函数彻底根治了该问题：

1. **`display_path(path: Path) -> str`**：尝试计算 `path.resolve().relative_to(PROJECT_ROOT.resolve()).as_posix()`，将仓库内路径一律转换为跨平台 POSIX 相对路径（如 `configs/platform/ar_i_m1_demo_hub_v0.1.0.yaml`）；若路径落在仓库之外，则**仅保留末级文件名 `path.name`**，绝不回显任何父级宿主目录；
2. **`sanitize_paths(text: str) -> str`**：针对异常字符串中可能混杂的 Windows 原生路径、Python `repr` 转义后的双反斜杠 `\\` 与 POSIX 绝对前缀，按长度降序依次剥离 `PROJECT_ROOT` 前缀，并把仓库内片段（`reports|data|configs|runs|workflows`）中的反斜杠统一归一化为正斜杠 `/`；
3. **`format_service_error(error, config=...)`**：在脱敏后的诊断文本中，同时提取 `FileNotFoundError.filename` 与正则 `_REL_PATH_TOKEN` 匹配到的仓库相对路径，去重后填充进结构化 `missing: list[str]` 字段。

`tests/test_backend_hardening.py` 逐一轮询全部 13 个历史只读 `/status` 端点以及 `/api/run/backup`、`/api/run/restore`，严格断言序列化后的载荷中不含 `PROJECT_ROOT`、不含 `:\`、不含 `:/`，且 `missing` 中每一项均为非绝对的 POSIX 相对路径。

### 15.4.3 遗留门户的受控进程编排：AST 反射、防选项注入与真实就绪探针

ArSpecTwin 保留了 31 个基于标准库 `http.server` 编写的历史 M1/M2 门户脚本（`workflows/serve_*.py`），并通过 `workflows/serve_m1_portal.py` 在现代工作台中提供统一的参数表单、启停控制与 `<iframe>` 回退嵌入。让 Web 后端替用户启动本地子进程属于典型的“高危特权操作”，一旦疏忽就会演变为远程命令执行（Remote Code Execution, RCE）。

精读 `workflows/serve_m1_portal.py`（全文件 269 行），可以看到一套教科书级的安全进程编排四步曲：

1. **目录白名单发现（无任意脚本执行）**：`discover()` 在初始化时扫描 `workflows/serve_*.py` 构建固定目录字典 `self._catalog`（由 `tests/test_backend_hardening.py` 断言精确发现全部 31 个脚本）。`launch(name, values)` 仅接受目录中的已知键名，任何未知 `name` 直接抛出 `ValueError`（HTTP `400`）；
2. **基于抽象语法树（AST）的零执行参数反射**：工作台前端需要动态渲染每个旧门户支持的 CLI 参数（类型、选项、默认值、是否必填）。如果采用 `importlib` 动态导入脚本或执行 `--help` 子进程，不仅开销大，而且存在导入期副作用风险。`_arguments(path)` 使用标准库 `ast.parse` 静态解析源码，遍历所有 `.add_argument(...)` 调用节点，并仅用安全的 `ast.literal_eval` 提取字面量，在**完全不执行目标脚本代码**的前提下精确还原 `bool`、`choice`、`int`、`json`、`text` 五类参数模式；
3. **无 Shell 启动 + 防命令行选项注入（M06）**：启动子进程严格使用参数列表 `subprocess.Popen(argv, ...)`（默认 `shell=False`），从根源杜绝 `; rm -rf`、`&&`、反引号等 Shell 元字符注入。但即使没有 Shell，依然存在一种隐蔽攻击——**参数选项注入（Argument / Flag Injection）**！当用户的文本参数值以短横线 `-` 开头（例如 `--language=en`、`-o` 或 JSON 列表中的恶意项），或整数参数为负数（如 `-1`）时，子进程的 `argparse` 会把它误认作一个全新的命令行开关而非参数值！为此 `PortalManager._argv` 实施双重拦截：
   - 所有文本与 JSON 列表元素必须通过 `_reject_flag_like()`：若 `str(value).startswith("-")`，立刻抛出 `ValueError`；
   - 所有 `int` 参数强制要求 `value >= 0`，负整数一律拒之门外（由 `test_portal_argv_rejects_flag_like_text_values` 与 `test_portal_argv_rejects_negative_integers` 锁定）；
4. **“端口可连接 + 进程存活”双重就绪判定（M07）**：子进程输出到 `runs/portal-logs/<name>-<ts>.log` 后，`launch()` 在 12 秒超时窗口内轮询日志匹配回环 URL 正则 `_URL = re.compile(r"https?://(?:127\.0\.0\.1|localhost):\d+[^\s\"'<>]*")`。然而，旧门户脚本往往在真正调用 `socket.bind()` 监听之前就先 `print()` 出了计划地址，或者打印完地址后立刻因缺文件崩溃退出！因此 `portal_manager.py` 第 245 行绝不轻信日志文本，必须同时验证两项客观事实：
   ```python
   if process.poll() is None and _port_open(url):
       running.url = url
       return running
   ```
   其中 `_port_open(url)` 实际发起一次超时 `0.5 s` 的真实 TCP 握手（`socket.create_connection((parts.hostname, parts.port), timeout=timeout)`）。只有内核确认该回环端口正在接受连接且子进程仍存活，后端才向前端宣告就绪（由 `test_launch_does_not_trust_a_printed_url_before_the_port_listens` 专门守护）。

### 15.4.4 内容安全策略（CSP）回环白名单与“发射点锚定”防回退测试

旧版标准库门户在独立运行时，为防止点击劫持（Clickjacking）攻击，曾通过 HTTP 响应头设置最严格的 `Content-Security-Policy: frame-ancestors 'none'`，禁止任何页面通过 `<iframe>` 嵌入自己。当它们接入 ArSpecTwin 全栈工作台后，需要允许来自同机工作台（包括生产态 `:8000` 与开发态 `:5173`）的嵌入，但仍必须封堵一切外域网站。

因此，所有可嵌入的旧门户统一放宽为精确的**回环白名单策略**：

```text
frame-ancestors 'self' http://localhost:* http://127.0.0.1:*
```

更具教学价值的，是围绕这条安全规则在第三轮独立代码审查中暴露出的**测试盲区**与修复过程（精读 `tests/test_backend_hardening.py` 第 132–185 行）：

- **第一版静态检查的致命漏洞**：早期测试在源码中搜索 `"frame-ancestors"` 字面量，凡是包含该字符串的文件就检查它是否等于回环白名单。听起来天衣无缝，但在第三轮审查中却发现两个重要门户 `src/arspectwin/datasets/m1_analysis_browser.py` 与 `src/arspectwin/datasets/m1_recovery_browser.py` 被静默漏检了！原因何在？因为它们并没有手写 `"frame-ancestors"` 字面量，而是直接引用了共享常量 `m1_browser.CSP` 并发送 `self.send_header("Content-Security-Policy", browser.CSP)`！
- **动态派生 + 锚定发射点的彻底解法**：新版 `test_legacy_portal_csp_allows_only_loopback_workbench_embedding` 采用三层自动化推导：
  1. **目录动态派生**：不手写硬编码文件列表，而是直接从 `PortalManager().list()` 遍历全部 31 个已注册门户，并用 `ast.parse` 追踪每个 `serve_*.py` 导入的 `arspectwin.*` 运行时模块——未来只要新增第 32 个门户，测试会自动把它纳入审查；
  2. **锚定 HTTP 头发射点**：改为搜索 `"Content-Security-Policy"` 发射点，强制校验包含 `LOOPBACK_FRAME_ANCESTORS`，**并额外断言禁止出现** `send_header("Content-Security-Policy", browser.CSP)`（防止某文件里留着一条死代码字符串，实际发送的却仍是未放宽的旧常量）；
  3. **扫描完整性下界锚点**：显式断言 `len(emitters) >= 12` 且 `{"m1_analysis_browser.py", "m1_recovery_browser.py"} <= set(emitters)`，防止 AST 推导逻辑意外失效导致“空循环全绿”的假阳性通过！

这套测试方法论不仅保护了 CSP，也示范了软件工程中“如何编写不会静默失效的架构守护测试”。

---

## 15.5 动手实验：离线全栈 API 契约、缺数据阻断与安全边界实测

本节对应配套实验脚本：[lab15_backend_api_contract.py](./labs/lab15_backend_api_contract.py)。该脚本使用 FastAPI 的进程内测试客户端 `TestClient`，**无需启动外部网络端口，也不依赖任何本地私有 `reports/` 或实测数据**，即可直接对 ArSpecTwin 后端执行一次完整的安全与契约体检。

### 运行命令

在仓库根目录执行（Windows PowerShell 使用 `.venv/Scripts/python.exe`，Linux/macOS 使用 `.venv/bin/python`）：

```powershell
.venv/Scripts/python.exe docs/textbook/labs/lab15_backend_api_contract.py
```

### 实验核心流程与观察要点

1. **生产单源托管与半成品构建降级（M08）**：在临时目录中分别构造“完整 `dist/`（含 `index.html` 与 `assets/`）”和“半成品 `dist/`（仅有 `index.html`）”，调用 `backend.main.create_app(dist)`，验证前者在 `GET /` 返回 `200` 且正常提供静态资源，后者优雅返回 `503 Service Unavailable`（`status="frontend_not_built"`）且 `/api/health` 保持 `200 OK`；
2. **薄适配层单线预览与守恒量透传**：向 `POST /api/spectrum/preview` 发送合法 nm/pm 参数请求，核对返回数组维度、`synthetic_test_only == True`，以及 `transfer_retained_fraction` 与 `emergent_integral / source_integral` 的一致性；再故意发送越界参数（如 `center_wavelength_nm = -10`），确认 Pydantic 拦截并返回 `422`；
3. **缺数据 `200 / 409` 分层契约与路径脱敏（M10 / P2）**：轮询全部 13 个历史只读页的 `GET .../status`，核实状态码均为 `200`、载荷含 `available` 与 `missing` 列表且不含宿主机绝对路径分隔符（`:\` 或仓库绝对前缀）；对处于 `available=false` 阻塞态的端点请求其只读元数据/目录路由，验证严格返回 `409 Conflict` 而非全零数组；
4. **`run_id` 目录穿越阻断与门户选项注入防御（M06）**：向 `/api/run/validate-artifact` 与 `/api/run/backup` 注入 `"../../etc"`、`"C:/Windows"`、`"abcdefghijkl"` 等非法 `run_id`，观察 HTTP 层返回 `422`、服务层直接返回 `reason_code="run_id_invalid"` 且不在 `runs/` 创建任何目录；随后调用 `PortalManager()._argv` 测试 `"--language=en"` 与 `-1`，观察 `_reject_flag_like` 与负整数守卫立即抛错拦截。

---

## 15.6 习题与思考题

1. **（离线架构与单源托管）** 假设某高校实验室打算在 ArSpecTwin 前端引入一个外部 CDN 托管的交互式数学公式渲染库以美化界面。
   - (a) 请从物理断网可用性、科研可复现性与实验室信息安全三个维度，分析该方案为何违反第 15.1 节的工程约束；
   - (b) 查阅 `backend/main.py` 与 `frontend/vite.config.ts`，说明为何开发模式下需要 `CORSMiddleware` 与 Vite `/api` 代理，而在生产模式下 FastAPI 同源托管 `frontend/dist` 后浏览器请求天然无需跨源预检。

2. **（科学计算与前端可视化边界）** 某合作者提议：“`POST /api/broadband/ar-i/run` 返回的谱线表里已经包含每条线的中心波长、上能级能量和理论辐亮度，前端顺手在 TypeScript 里写个最小二乘斜率拟合，就能实时显示玻尔兹曼表观激发温度 $T_{\mathrm{exc}}$ ，这样不用改后端。”
   - (a) 请依据 15.2.3 节的“严禁前端二次聚合/重算科学量”铁律，指出该提议在数值一致性、哈希可追溯性与物理假设审查上会引发哪三类风险；
   - (b) 如果确有展示该诊断量的需求，请设计符合 ArSpecTwin 薄适配层规范的改动路径（涉及 `src/arspectwin/`、`backend/schemas.py`、产物校验与前端组件）。

3. **（类型防线与 `mypy strict`）** 打开 `pyproject.toml` 与 `backend/history_reader.py`：
   - (a) 解释为什么在 `pyproject.toml` 中对 `PySide6.*` 配置了 `ignore_missing_imports = true`，却坚决拒绝对 `backend.*` 关闭 `warn_return_any`；
   - (b) 假设 `backend/routers/history.py` 中的 `status()` 端点不小心遗漏了 `response_model=dict[str, object]`，且底层某次重构意外把一个 `pathlib.Path` 对象放进了返回字典，分析这会对 OpenAPI 文档与客户端契约造成什么影响。

4. **（HTTP 状态码与缺数据语义设计）** 对比以下两种缺本地报告时的 API 设计方案：
   - 方案 A：`GET /api/m2/mechanism/status` 返回 `404 Not Found`；`GET /api/m2/mechanism/metadata` 返回 `200 OK` 及 `{"contributions": []}`；
   - 方案 B（ArSpecTwin 当前方案）：`GET /api/m2/mechanism/status` 返回 `200 OK` 且 `{"available": false, "missing": [...]}`；`GET /api/m2/mechanism/metadata` 返回 `409 Conflict`。
   请结合 `docs/backend_error_codes.zh.md`，分别从“前端探针可观测性”“防止科学假零误读”与“HTTP 语义准确性（`404` vs `409` vs `422`）”三个角度论证为何方案 B 显著优于方案 A。

5. **（安全边界深度分析）** 阅读 `backend/runs.py` 与 `workflows/serve_m1_portal.py`：
   - (a) 为什么 `Path("D:/ArSpecTwin/runs") / "C:/Windows"` 在 Python 中极其危险？在已经使用正则 `^[0-9a-f]{12}$` 校验 `run_id` 的前提下，为什么 `runs._run_dir` 仍然必须调用 `.resolve().is_relative_to(RUNS_ROOT.resolve())`？
   - (b) 假设旧门户 `serve_research_overview.py` 接受一个整型参数 `--port` 和一个文本参数 `--output-dir`，且后端已采用 `subprocess.Popen(argv, shell=False)`。如果不加 `_reject_flag_like` 与非负整数校验，当调用方传入 `{"output_dir": "--check-only"}` 时，`argv` 会变成什么？子进程的 `argparse` 将如何解释它？

6. **（编程作业：扩展架构守护测试）** 阅读 `tests/test_backend_hardening.py` 与 `tests/test_backend_hardening.py`，编写一个独立的 pytest 检查函数（放在你自己的草稿或实验副本中运行，不提交破坏原仓规则）：
   - (a) 扫描 `frontend/index.html` 与 `frontend/src/` 下全部 `.ts`/`.tsx`/`.css` 文件，断言其中不存在指向外部 CDN 的 `http://` 或 `https://` `<script>`/`<link>`/`@import` 引用（允许纯文档注释或本地 `127.0.0.1`/`localhost` 回环地址）；
   - (b) 遍历 `backend.main.create_app().routes` 中全部以 `/api/` 开头的 `APIRoute`，核查哪些端点声明了 `response_model`、哪些返回原生 `Response`/`FileResponse`，验证与 `AGENTS.md` §12 约束的一致性。

---

## 15.7 参考文献

1. Fielding, R. T., Nottingham, M., & Reschke, J. (2022). *HTTP Semantics* (RFC 9110). Internet Engineering Task Force (IETF).（定义 `200 OK`、`400`、`404`、`409 Conflict`、`422 Unprocessable Content` 与 `503 Service Unavailable` 等状态码的权威标准。）
2. West, M., & Barth, A. (2024). *Content Security Policy Level 3*. W3C Working Draft. https://www.w3.org/TR/CSP3/ （定义 `frame-ancestors` 指令及其对抗点击劫持与跨源嵌套的规范语义。）
3. OWASP Foundation. *Path Traversal & OS Command Injection Defense Cheat Sheets*. OWASP Cheat Sheet Series. https://cheatsheetseries.owasp.org/ （涵盖路径规范化包含断言、无 Shell 参数列表与选项注入防御的标准工程指南。）
4. Ramírez, S. *FastAPI Documentation: Lifespan Events, Response Model, and Testing*. https://fastapi.tiangolo.com/ （FastAPI 异步生命周期、Pydantic 响应模型与 `TestClient` 进程内测试官方文档。）
5. Python Software Foundation. *`ast` — Abstract Syntax Trees & `pathlib` — Object-oriented filesystem paths*. Python 3.12/3.13 Official Documentation.（`ast.literal_eval` 安全字面量求值与 `Path.resolve()`/`is_relative_to()` 跨平台重解析点语义的权威参考。）
6. ArSpecTwin 后端状态码与安全工程契约：[docs/backend_error_codes.zh.md](../backend_error_codes.zh.md)、[AGENTS.md](../../AGENTS.md) §4 与 §12、[docs/project_status.zh.md](../project_status.zh.md)。
7. ArSpecTwin 关键源码与回归测试：`backend/main.py`、`backend/runs.py`、`workflows/serve_m1_portal.py`、`src/arspectwin/web.py`、`tests/test_backend_hardening.py`、`tests/test_backend_run_paths.py`、`tests/test_backend_hardening.py`。

---

> [← 上一章：第 14 章 科研软件架构的真实演化：小计算核、双契约与防静默错误](./ch14_scientific_software_architecture.md) · [返回总目录](./README.md) · [下一章：第 16 章 CI/CD 深度解析：科研代码的自动化“第三方公证人” →](./ch16_ci_cd_deep_dive.md)

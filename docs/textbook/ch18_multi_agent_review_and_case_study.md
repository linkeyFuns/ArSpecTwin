# 第 18 章｜多智能体协作、独立审查与真实项目排错复盘

> [← 上一章：第 17 章 面向严肃科研软件的编程智能体治理体系](./ch17_agentic_engineering_governance.md) · [返回总目录](./README.md) · [附录 A：核心物理公式与源码索引 →](./appendix_a_formula_and_code_index.md)

---

## 学习目标与学科坐标

- **学科定位**：实验物理与诊断（● 核心）、软件工程与 CI（● 核心）、编程智能体（Agent）工程（● 核心）。
- **核心问题**：单智能体即使受到 `AGENTS.md` 约束，仍无法克服上下文锚定与同源盲区；在真实的跨机器、多模型科研软件演进中，如何通过“按动作划分角色”“独立只读审查”与“防丢失交接闸门”拦截隐蔽的物理精度偏差、安全边界漏洞与测试失明问题，并确立人类科学家不可替代的最终签署权？
- **读完本章后，你应当能够**：
  1. 阐明 ArSpecTwin 在 [CONTRIBUTING.md](../../CONTRIBUTING.md) 中“按动作而非按职能划分角色”的设计原理，从概率相关性与上下文锚定角度证明“同会话自查等于自证无效”；
  2. 掌握跨机器、跨平台与跨模型交接的四道强制闸门、未入库科研产物的 SHA-256 备份规范，以及物理隔离、Git Worktree 与高耦合串行三种并行策略的适用条件；
  3. 深度复盘 ArSpecTwin 多轮真实独立审查捕获的五大排错案例（物理光子能量漂移、路径与参数安全逃逸、前端二次聚合科学量、静态类型与测试自证失明、宿主机代理引发 61 项回环测试失败），提炼可迁移的防御性工程红线；
  4. 明确机器智能体与人类科学家在物理假设审批、数据许可签署与实验结论担责上的认识论边界，并从全局视角贯通本教材七大学科在 ArSpecTwin 中的工程合流。

---

## 18.1 按动作而非按职能划分角色：实现者与独立审查者的严格隔离

在多智能体协作（Multi-Agent Collaboration）的早期热潮中，一种流行但极具误导性的做法是模仿大型商业软件公司，把大语言模型扮演成“产品经理”“架构师”“前端工程师”“后端工程师”“测试工程师”等十余个虚拟职能角色来回对话。在科研软件工程实践中，这种按职能堆砌虚拟角色的做法往往适得其反：一方面，物理公式、数据结构、接口契约与单元测试在科研平台中天然高度耦合，人为切分职能只会在多轮自然语言转述中不断引入信息损耗；另一方面，真正决定科研代码质量的不是角色名头的多寡，而是**“写入权限”与“审计权限”是否彻底分离**。

### 18.1.1 两种必要角色：实现者与独立审查者

ArSpecTwin 在 [CONTRIBUTING.md](../../CONTRIBUTING.md) 中给出了极为克制的角色模型：“不按‘架构师/前端/后端’分人分工。本项目只有两种必要角色，按**动作（Action）**而非**职能（Function）**划分”：

| 角色 | 唯一允许的核心动作 | 明确禁止的动作 | 承担主体 |
|---|---|---|---|
| **实现者（Implementer）** | 修改代码与文档、执行定向及全量测试、在 `tasks/todo.md` 写入六项留痕、提交分支并开 PR | 对自己的改动签发最终审查通过结论 | 任意编程智能体或人类开发者 |
| **独立审查者（Independent Reviewer）** | 在全新只读会话中读取固定 commit、diff、实际命令输出与任务记录；独立重跑关键测试；按分级清单输出审查结论 | 共享实现者对话上下文；直接修改被审查分支代码；凭口头汇报放行 | 另一独立智能体会话（优先跨供应商模型）或人类专家 |

![图 18.1 多智能体独立审查与跨机交接治理闭环](./figures/png/tb12_multi_agent_review_loop.png)

### 18.1.2 为什么“同对话顺便自查”等于自证无效

许多开发者习惯在让编程智能体写完代码后，在同一对话窗口里补一句：“请你仔细检查一下刚才的代码有没有 bug。”从概率建模与大语言模型的自回归机理来看，这种做法几乎等同于**自证无效（Circular Self-Validation）**。

其底层原因在于**上下文锚定（Context Anchoring）**与**错误相关性（Error Correlation）**。在同一个对话窗口中，实现者先前生成的推理链、代码草稿、自圆其说的注释以及“一切正常”的阶段性总结，全部作为条件前缀（Conditioning Prefix）保留在注意力窗口内。模型在执行“自查”时，其条件概率分布高度偏向于维持既有假设的一致性，因而倾向于把隐蔽缺陷合理化，而不是推翻自己的前提。

我们可以用一个简单的二元联合漏检模型定量刻画这种现象。设某类隐蔽缺陷（例如物理公式中误用转换后波长，或静态检查配置中放宽某条规则）被实现者漏检的概率为 $q_1 \in (0, 1)$ ，被审查者漏检的概率为 $q_2 \in (0, 1)$ ，二者漏检事件指示变量之间的皮尔逊相关系数（Pearson Correlation Coefficient）为 $\rho \in [0, 1]$ 。根据联合概率恒等式，该缺陷穿过双层防线逃逸进 `main` 分支的概率为：

$$
P(\text{miss}_1 \cap \text{miss}_2) = q_1 q_2 + \rho \sqrt{q_1 (1 - q_1)\, q_2 (1 - q_2)}
$$

观察两个极端极限便能瞬间看清制度设计的数学本质：

- **同对话自查（ $\rho \to 1$ ， $q_1 = q_2 = q$ ）**：此时 $P(\text{miss} _ 1 \cap \text{miss} _ 2) \to q^2 + q(1-q) = q$ 。审查环节几乎不提供任何额外检出能力，双层防线退化为单层防线。
- **独立只读跨模型审查（ $\rho \to 0$ ）**：当审查者开启**全新只读会话**（彻底切断上下文锚定），并**优先选用不同供应商或不同训练谱系的高级模型**（降低权重级共同盲区）时，联合逃逸概率趋近于乘积 $q_1 q_2$ 。例如，若单次检出漏网率为 $q_1 = q_2 = 0.15$ ，同对话自查的逃逸率仍接近 $15\%$ ，而近独立审查可将逃逸率压低至 $2.25\%$ ；若再经过两轮针对残余问题的闭环复审，逃逸率可进一步压低至 $10^{-3}$ 量级。

### 18.1.3 独立审查者的操作契约与合并闸门

为了防止独立审查流于形式，`CONTRIBUTING.md` 与 [.github/PULL_REQUEST_TEMPLATE.md](../../.github/PULL_REQUEST_TEMPLATE.md) 将审查流程固化为四条硬性操作契约：

1. **固定输入锚点（Immutable Review Target）**：审查必须绑定到一个具体的、不可变动的 **固定审查 commit SHA**（如 `85f5777`、`bf51ceb`、`4888d92`、`32bbc0b`）。审查结束后若需修复缺陷，必须创建**新提交**并在下一轮复审中绑定新 SHA，严禁通过 `git commit --amend` 或 `force push` 改写历史审查基准。
2. **工具链冒烟先验**：无论是开发模型还是审查模型，在发表结论前都必须通过仓库工具链冒烟（Git、项目内 `.venv`、`pytest`、`ruff`、`mypy`）。审查者不仅“看代码”，还可以且应当在只读状态下独立运行定向反例探针与回归测试，验证实现者粘贴的命令输出是否属实。
3. **如实记录模型身份**：PR 模板与 `tasks/todo.md` 强制记录开发与审查双方的平台、实际模型 ID 与版本；当宿主平台未向智能体暴露底层模型标识时（如 ArSpecTwin 2026-12-03 Qoder Desktop 会话中采用 Step5 开发策略但宿主未暴露模型 ID），必须明确写“未暴露”，**严禁猜测厂商或版本号**，并明确区分“开发策略名”与“实际模型 ID”。
4. **三级缺陷分级与硬合并闸门**：所有审查意见统一归类为三级：
   - **Critical（严重阻断）**：物理错误、数值失真、安全逃逸、破坏哈希完整性或伪造数据；
   - **Required（必须修复）**：违背硬性契约、类型门禁降级、测试结构性失明、缺项未闭环；
   - **Suggestion / Minor（建议或次要项）**：可观测性增强、结构清晰度、非阻断防御加固。

   **合并闸门规则极其刚性**：只要存在任何一条未闭环的 `Critical` 或 `Required`，PR 一律不得合并，且必须逐项勾选 `.github/PULL_REQUEST_TEMPLATE.md` 末尾的 11 项审查者检查清单（涵盖计划与已实现区分、未运行测试核查、物理公式审批、不应入库目录检查、`.gitattributes` 保护、模拟与实测区分、`tasks/todo.md` 六项留痕、模型身份与固定 commit 记录、全新只读会话确认、Critical/Required 闭环以及未入库产物备份 SHA-256 核对）。

---

## 18.2 跨机器、跨平台与跨模型交接闸门与并行开发纪律

严肃科研软件很少自始至终只在一台电脑、一个智能体宿主上完成。ArSpecTwin 的真实演进历程本身就是一部跨工具、跨平台交接史：它在 Windows 主开发机、WSL Ubuntu 环境与 GitHub Actions Linux runner 之间流转，并先后经历了 Qoder Desktop、WorkBuddy 与 Antigravity 等不同智能体宿主的接力开发与交叉复审。如果没有严格的交接闸门，跨机切换极易导致未入库大产物丢失、脏工作区覆盖他人修改、或因跨机路径差异误判回归。

### 18.2.1 跨机器与跨模型切换的四道强制交接闸门

根据 `CONTRIBUTING.md` 与 [docs/ADD_A_HOST.md](../ADD_A_HOST.md) §5，在把任务从一台机器或一个模型切换到另一台机器或另一个模型之前，**发送端**必须完成全部四道闸门检查：

1. **代码分支推送闸门**：所有代码、测试与文档变更必须提交到本地独立功能/修复分支（`feat/<主题>`、`fix/<主题>` 或 `docs/<主题>`）并推送至远端 Git 仓库；严禁直接推送 `main`，严禁仅靠复制压缩包传递源码。
2. **工作树洁净闸门**：执行 `git status` 确认工作区干净，不存在未提交的半成品修改，也未混入 `.pytest-*`、`__pycache__`、`.venv` 或临时调试文件。
3. **审计留痕闸门**：`tasks/todo.md` 必须已追加完整的六项收尾记录与当前实际平台/模型 ID（未暴露则注明未暴露），确保接收端无需依赖“口头对话摘要”即可还原决策上下文。
4. **未入库科研产物独立备份闸门**：由于 `AGENTS.md` §6 规定原始数据与大体积计算产物不进入 Git 仓库，切换机器前必须对以下 **6 个本地目录** 单独完成冷备份，并逐项登记来源、版本、SHA-256 校验和与恢复位置：
   - `reports/`（历史模拟、反演与机制诊断报告，约 GB 级）；
   - `migrations/`（历史迁移记录）；
   - `outputs/`（独立审查报告与本地导出文件）；
   - `data/raw/`（NIST ASD、LXCat Puech / NGFSRDW 等受版权或体积约束的原始导出）；
   - `data/processed/`（由原始导出重建的原子快照与中间表）；
   - `data/calibration/`（面向 `EXP-AR-v1.0.0` 的实验标定文件）。

   `CONTRIBUTING.md` 同时强调两条反脆弱红线：**不得只传递对话摘要**（对话摘要会丢失精确 SHA、命令输出与未运行边界），且**不得把计算节点或未入库产物目录作为唯一副本**（代码以 GitHub 为准，产物以主开发机与独立备份为准）。

### 18.2.2 接收端的冷启动核对与“不搬运 `reports/`”的跨机判据

当第二台开发机（如新配置的 Windows 笔记本、Ubuntu 主机或云端计算节点）克隆仓库并按 `docs/ADD_A_HOST.md` 完成 `.venv` 安装后，接收端面临的最大认知陷阱是：**“为什么新机器上有些测试跑不通？把 1.1 GB 的 `reports/` 拷过来是不是就能解决？”**

`docs/ADD_A_HOST.md` §3 用真实工程教训给出了清晰答案：**把 1.1 GB 的 `reports/` 复制到第二台机器并不能解决历史清单比对问题**。原因是早期冻结报告的清单中内嵌了原主开发机的 Windows 绝对路径（例如 `C:\Users\15418\OneDrive\...`，登记为 `TASKS.md` B5 历史设计债），换一台机器或切换至 Linux 后路径必然不匹配，清单校验仍会报 `inventory mismatch`。

因此，接收端接入时必须遵循三步实证判据：

1. **专用合成冒烟测试**：首先运行不依赖 `reports/` 和 `data/` 的纯合成冒烟组合：
   ```bash
   .venv/bin/python -m pytest tests/test_simulate_m1.py tests/test_m2_forward_replay.py -q
   ```
   期望得到 `8 passed`，从而干净地验证 Python 解释器、数值依赖与核心包导入正常；绝不可误用依赖本地产物的 `tests/test_4s_mixing.py` 作为环境冒烟基准。
2. **改动前后同机差分判据**：在新机器上判断“我的改动是否破坏了既有代码”，**绝对不能拿“全库未过滤通过率是否 100%”作标准**，而必须在改动前先在本机跑一次目标测试文件与 CI 等价过滤集记录基线，改动后再跑一次做同机差分比较。
3. **常驻计算节点依赖锁定**：若将第二台机器作为 24 小时批量计算节点，必须使用 `pip freeze` 与主开发机精确对齐数值库版本（如 NumPy / SciPy 版本），防止底层 BLAS/LAPACK 舍入差异导致产物字节哈希漂移。

### 18.2.3 并行开发的三种工程策略与“单人最优协作拓扑”

当多个任务同时推进时，让两个编程智能体同时编辑同一批文件必然触发难以手工合并的语义冲突。`CONTRIBUTING.md` 按优先级给出了三种并行控制策略：

1. **策略一：物理目录隔离（Physical Directory Isolation）**：当两个任务严格落在互不重叠的子包内（例如一个仅修改 `src/arspectwin/kinetics/`，另一个仅修改 `src/arspectwin/platform/`），各开独立分支即可并行推进，合并时冲突概率极低。
2. **策略二：Git Worktree 物理多目录检出**：在同一 `.git` 对象库下检出多个独立工作目录，使不同智能体会话拥有互不干扰的文件系统视角：
   ```bash
   git worktree add ../ArSpecTwin-feat-x feat/x
   ```
   特别需要注意工程细节：ArSpecTwin 的 `pytest` 临时目录 `--basetemp` 依赖调用目录的相对路径解析与 PID 隔离（`tests/conftest.py`），因此在独立 worktree 内运行测试时需显式确认或指定绝对 `--basetemp` 路径，避免临时目录错位。
3. **策略三：高耦合串行排队（Serialized Execution）**：当两项改动共享底层数据结构、核心契约（如 `src/arspectwin/schemas.py`）或全栈公共路由（`backend/main.py`、`frontend/src/app/App.tsx`）时，老老实实串行推进。**并行不是科研软件的目标，可追溯与低回归率才是。**

基于上述规律，`CONTRIBUTING.md` 提出了一个极具现实指导意义的“单人最优协作拓扑”结论：在“1 名人类研究者 + 若干编程智能体”的典型课题组配置下，**不要同时开启三个以上写代码的会话**。最高效、最低合并成本的稳定组合是：

- **会话 A（实现者）**：在单个分支上聚焦完成一件事，跑完定向与门禁验证，写齐六项留痕并提交；
- **会话 B（独立只读审查者）**：只读该固定提交，独立重跑关键测试与反例探针，按 PR 模板逐项核对并提出分级问题；
- **人类研究者**：统筹方向、裁决方案权衡、签署物理结论并执行合并。

经验表明，一旦同时铺开三个以上并发写入会话，人类花在解决冲突、甄别上下文漂移与复核多份长 diff 上的时间将迅速超过编码节省的时间，净科研产出反而下降。

---

## 18.3 ArSpecTwin 真实多轮独立审查排错案例深度复盘

理论与制度是否有效，最终要接受真实项目的检验。本节完整复盘 ArSpecTwin 在 2026-12-02 至 2026-12-06 期间经历多轮独立只读审查与全量回归时捕获的 **五大真实排错案例**。所有提交号、文件路径、物理误差与测试计数均直接取材于仓库真实源码与 [tasks/todo.md](../../tasks/todo.md)，未做任何虚构或美化。

### 案例 1（物理精度）：L2 审查捕获 CR 显式介质转换后的光子能量漂移

- **背景与触发点**：2026-12-03，在 `feat/l2-spectral-contracts` 分支完成 L2 本征谱介质与量纲契约开发，为 `src/arspectwin/spectra/atomic.py`（M1）与 `src/arspectwin/spectra/cr.py`（CR）新增了显式 `wavelength_medium`（`air` / `vacuum`）参数，并在 35 项 L2 目标测试与 52 项下游测试通过后冻结提交 `85f5777` 交由独立审查。
- **缺陷机理与物理危害**：独立审查者在逐行对照 `src/arspectwin/spectra/cr.py::atomic_cr_spectrum` 与 `src/arspectwin/spectra/photon_energy.py` 时发现了一处极其隐蔽的物理不变量破坏。在传统（legacy）光子能量约定下，单光子能量按 $E_\gamma = hc / \lambda$ 计算，光学薄整线能量辐亮度为

$$
I_{ul} = \frac{1}{4\pi}\, n_u L A_{ul}\, \frac{hc}{\lambda_{\mathrm{tab}}}
$$

  然而，在修复前的 CR 实现中，代码先调用 `line_centers_for_medium(transitions, wavelength_medium)` 将表列空气波长 $\lambda_{\mathrm{air}}$ 通过 Peck–Reeder 标准空气色散关系转换为真空网格上的谱线中心 $\lambda_{\mathrm{vac}} = n_{\mathrm{air}}(\lambda_{\mathrm{air}})\,\lambda_{\mathrm{air}}$ ，随后却把**转换后的网格中心**误传给了 `line_radiance(...)` 去计算 legacy 光子能量！在可见–近红外区（如 $750\,\mathrm{nm}$ 附近），标准干燥空气折射率满足 $n_{\mathrm{air}} - 1 \approx 2.75 \times 10^{-4}$ ，这导致仅仅因为用户把输出波长网格从空气坐标切换到真空坐标，整条谱线的积分辐亮度 $I_{ul}$ 就会平白无故地漂移约 $-2.75 \times 10^{-4}$ ：

$$
\frac{I_{ul}^{(\mathrm{bug})} - I_{ul}^{(\mathrm{true})}}{I_{ul}^{(\mathrm{true})}} = \frac{\lambda_{\mathrm{air}}}{\lambda_{\mathrm{vac}}} - 1 = \frac{1}{n_{\mathrm{air}}(\lambda_{\mathrm{air}})} - 1 \approx -2.75 \times 10^{-4}
$$

  从物理学第一性原理看，坐标介质变换只应平移谱线中心位置并按谱密度 Jacobian 调整密度高度，绝不能改变同一条跃迁线在单位立体角内发射的总功率（积分辐亮度必须是坐标变换下的不变量）。
- **根因修复与回归锁定**：修复方案严格分离了两个波长变量的物理职责——`src/arspectwin/spectra/cr.py` 中使用原始表列中心 `tabulated_centers` 传入 `line_radiance` 计算 legacy 整线辐亮度（或在 `level_energy_difference` 约定下直接采用上下能级差 $\Delta E = E_u - E_l$ ），而将 `line_centers_for_medium` 返回的转换中心 `centers` 仅用于 `intrinsic_spectrum` 生成线型分布。同时补充了空气 $\leftrightarrow$ 真空双向辐亮度不变测试、独立表列公式基线、混合介质拒绝与非法坐标拒绝，使 L2 目标测试由 35 项增至 `39 passed`（新提交建立于 `85f5777` 之上，不改写旧提交）。值得一提的是，在同日另一轮 Qoder 独立审查（R01）中，审查者还进一步捕获了介质转换 Jacobian 遗漏 Peck–Reeder 色散导数项的问题，修正后独立解析导数验证将离散积分误差压低至 $9.5 \times 10^{-15}$ 。
- **提炼出的工程红线**：任何坐标变换模块都必须配套**守恒不变量双向回归测试**（正向变换、逆向还原、积分守恒），且绝不可在修改旧提交的暗箱中掩盖审查发现。

### 案例 2（安全与输入边界）：多轮审查捕获三类路径穿越、符号链接与参数注入漏洞

即使在纯本地运行的科研工作台中，一旦引入 Web REST API 与子进程调度器，不严格的输入边界也会把科研工具变成任意文件覆盖器或命令选项注入点。ArSpecTwin 的独立只读审查先后精准拦截了三类真实边界漏洞：

1. **`run_id` 路径穿越与 Windows 目录联接（Junction）逃逸**（2026-12-05 第二轮复审 `4888d92` R01 及第三轮复审 `32bbc0b` N02）：
   - **缺陷机理**：在 Python `pathlib` 中，执行 `RUNS_ROOT / "/tmp"` 或 `RUNS_ROOT / "C:/Windows"` 会直接重置基路径，而 `RUNS_ROOT / "../../outside"` 会向上逃逸出 `runs/` 目录。在修复前，D6 运行验证、备份与恢复端点若接收未校验的 `run_id`，就可能对磁盘上任意目录执行校验甚至写入 `run.zip`。更隐蔽的是，在 Windows 宿主上普通账户虽无权限创建 POSIX 符号链接（Symlink），却无需管理员提权即可用 `mklink /J` 创建目录联接（Directory Junction），而 `Path.resolve()` 会静默跟随目录联接跳出 `runs/`！
   - **修复与锁定**：`backend/runs.py` 定义了严格正则 `RUN_ID_PATTERN = re.compile(r"^[0-9a-f]{12}$")`（只接受 `execute` 签发的 12 位小写十六进制标识），在 HTTP 入口返回 `422`，在服务层 `_run_dir` 返回 `run_id_invalid` 并在 `resolve()` 后再次断言 `is_relative_to(RUNS_ROOT.resolve())`；`tests/test_backend_run_paths.py`（18 项回归用例）全面锁定了 8 类逃逸载荷、非法 ID 不落盘（拒绝发生在 `mkdir` 之前）以及真实的 Windows `mklink /J` 目录联接逃逸拦截。
2. **门户参数 `-` 开头 Flag 注入与未监听伪就绪 URL**（2026-12-06 Minor 收口 M06/M07）：
   - **缺陷机理**：`workflows/serve_m1_portal.py` 通过 `subprocess.Popen` 列表形式启动 31 个 `workflows/serve_*.py` 遗留门户脚本。尽管已规避了 `shell=True`，但如果前端传入的参数值以 `-` 开头（例如 `--language=en`、`-o` 或负整数 `-1`），子进程的 `argparse` 会将其解析为新的命令行选项（Option Flag），构成参数注入（Argument Injection）。此外，旧版启动逻辑只要在子进程 stdout 日志中正则匹配到 `http://127.0.0.1:<port>` 就宣告门户就绪，哪怕该端口根本尚未开始监听 TCP 连接或进程随即崩溃。
   - **修复与锁定**：新增 `_reject_flag_like` 显式拒绝一切以 `-` 开头的字符串与负整数；新增 `_port_open`（真实 TCP 套接字探活），强制满足“子进程存活 + 目标端口可连接”双重条件方才认定就绪。两项防线由 `tests/test_backend_hardening.py` 与 `tests/test_backend_hardening.py`（含“打印 URL 但端口未监听”模拟子进程反例）永久锁定。
3. **`reports_root` 符号链接绕过 `no_links()`**（2026-12-03 L6 独立审查，固定提交 `3f46cf0`）：
   - **缺陷机理**：在 `src/arspectwin/platform/m2_retrieval_jobs.py` 接入可参数化 `reports_root` 时，初版代码先对传入路径调用了 `reports_root.resolve()`，随后才调用 `no_links(...)` 检查路径链上是否存在符号链接。这是一个经典的**检查顺序反转漏洞（TOCTOU / Canonicalization-Before-Check Bug）**：`resolve()` 已经把符号链接展开成了真实目标目录，等 `no_links()` 拿到展开后的路径时，自然检测不到任何链接，防线形同虚设。
   - **修复与锁定**：审查捕获后，代码立即调整为先对未展开绝对路径执行 `no_links(reports_root.absolute())`，校验通过后再调用 `reports_root.resolve()`，并补充了符号链接根拒绝测试。

### 案例 3（前后端科学分工）：审查拦截前端对 `scan_accumulated_counts` 二次聚合

- **背景与触发点**：2026-12-04 全栈阶段 2 上线「合成运行」页扫描热力图（`frontend/src/workspaces/results/ResultsWorkspace.tsx`）时，后端返回了由 D6 产物契约绑定的三维数组 `scan_accumulated_counts`（已对 repeat 轴求和，形状为 `trigger × time-bin × center`）。为了在一张二维热力图上总览数据，初版前端代码在浏览器里顺手把 `scan_accumulated_counts` 沿 `trigger` 轴又做了一次求和。
- **缺陷机理与科学危害**：2026-12-05 第二轮独立复审（`4888d92` R03）将其直接判定为 **Required（必须修复）**。原因并非 JavaScript 加法算错，而是破坏了科研软件的核心溯源不变量：**浏览器端临时二次聚合生成的二维数组，在后端落盘的 NPZ 文件、结果 JSON 与 SHA-256 receipt 中根本不存在！** 一旦科研人员截图或导出该热力图用于组会汇报或论文草稿，却无法从后端产物中查到对应字段，或者前端某次重构改动了聚合口径（例如 `sum` 与 `mean` 混用），就会制造“界面数字与归档数字对不上”的科学事故。此外，审查同时指出，前端显示扫描数组维度时不应读取用户事后可能编辑过的表单输入，而必须回读后端产物实际写出的数组形状。
- **根因修复与制度化红线**：`frontend/src/workspaces/results/ResultsWorkspace.tsx` 彻底移除前端二次聚合，改为展示单个权威 `trigger` 切片（`result.scan_accumulated_counts[selectedTrigger]`）并由产物数组直接派生 `scanShape`。更重要的是，这次审查直接催生了 `AGENTS.md` §12 的长期架构红线：**“前端不得对后端已给出的数组再聚合或重算科学量；需要新聚合量时由后端新增字段并纳入产物校验。”** 此后 2026-12-06 开发 Ar I 宽波段全光谱模拟器（`src/arspectwin/simulate/broadband_forward.py`）时，需要把 31,612 个自适应非均匀网格点降采样为 2,048 个等间距显示桶峰值包络以及按跃迁壳层族聚合贡献表，开发团队严格遵循该红线，将两项聚合全部放在后端计算并结构化输出，前端只做忠实渲染。

### 案例 4（静态类型、测试自证与配置防盲）：审查拦截四类“表面全绿、实则失明”隐患

最危险的工程隐患往往藏在“所有检查都显示绿灯”的表象之下。ArSpecTwin 的独立审查曾先后撕开四层“伪绿灯”：

1. **拒绝 `backend.*` 整包关闭 `mypy warn_return_any`**（2026-12-05 第二轮复审 `4888d92` R04）：
   全栈质量收口初期，为了让薄包装旧只读门户的后端代码快速通过 `mypy strict`，曾在 `pyproject.toml` 中对 `backend.*` 整包关闭了 `warn_return_any`。独立审查明确否决了这一做法——整包关闭意味着后端未来任意路由意外返回未类型化的 `Any` 都将被静态检查静默放行。最终修复方案移除整包豁免，在 10 个 `backend/*.py` 适配器中对旧读取器返回值逐处显式标注 `cast`（共计 32 处），既保持 `mypy src backend` 全部 432+ 文件零告警，又不牺牲一丝类型安全。
2. **拦截 L1 公开工厂绕过、可伪造空 `missing_pairs`**（2026-12-03 L1 独立审查，固定提交 `bf51ceb`）：
   L1 新增 `coverage_mode="report_missing"` 覆盖报告机制后，常规工厂函数 `select_rate_records` 会正确计算缺失通道列表 `missing_pairs`。但独立审查发现，数据类 `TemperatureRateSelection` 是公开可构造的：外部调用者可以绕过工厂直接构造一个 `missing_pairs=()`（声称“零缺失”）的不完整速率选择对象并传给节点装配函数，从而在 `strict` 或 `report_missing` 模式下悄然装配出残缺的 CR 速率网络！修复方案在 `src/arspectwin/kinetics/temperature_rate_bundle.py` 新增 `coverage_basis` 与期望逐级清单，并在 `src/arspectwin/kinetics/temperature_node.py::assemble_temperature_node_with_coverage` 中调用 `recompute_missing_pairs(atomic, selection)` 按原子清单强制重算核对，一旦与声明不符立即抛出 `ValueError`，同时补充伪造报告拒绝测试（L1 回归增至 `46 passed`）。
3. **捕获 CSP 门户测试“结构性失明”**（2026-12-05 第三轮复审 `32bbc0b` R02-残留）：
   第二轮修复时，为确保所有可嵌入门户的 CSP 都放行 loopback iframe，在 `tests/test_backend_hardening.py` 中新增了动态发现测试，通过扫描源码中含 `frame-ancestors` 字面量的模块来核对 CSP。然而第三轮独立审查敏锐地指出该测试存在**结构性失明（Structural Blindness）**：`m1_analysis_browser.py` 与 `m1_recovery_browser.py` 是通过引用共享常量 `browser.CSP` 来发射 `Content-Security-Policy` 响应头的，它们自身源码里并没有 `frame-ancestors` 字面量，因此完美躲过了测试扫描，在工作台 iframe 中加载必然白屏！修复方案同步放行这两个门户的 loopback `frame-ancestors`（保持共享常量本身不动以避免误伤非门户消费者），并将测试派生判据升级为扫描全部 `Content-Security-Policy` 发射点，附加“至少发现 12 个发射模块 + 显式锚定两个共享常量门户”的下限防线，防止未来测试因过滤条件写窄而静默通过。
4. **发现 `tests/test_atomic_io.py` 被误覆盖与 `docs/assets` 致 `ruff check .` 必红**（2026-12-02 阶段 1 第 2 轮审查）：
   在实现 Windows 原子替换重试模块 `src/arspectwin/atomic_io.py` 时，实现者无意间将新测试写入了已存在的 `tests/test_atomic_io.py`，覆盖了原本守卫原子快照字节哈希与单次读取的核心测试！独立审查及时拦截了这次“同名撞车”，恢复了原 `tests/test_atomic_io.py`，将新测试独立命名为 `tests/test_replace_with_retry.py`；同时审查发现 CI 命令 `ruff check .` 会扫描历史科研绘图脚本目录 `docs/assets` 而必然报错，促成在 `pyproject.toml` 中显式配置 `extend-exclude = ["docs/assets"]` 并修正两份工作流脚本的导入顺序。

### 案例 5（代理与环境实证）：2026-12-06 本机 CI 回归 61 项回环测试失败的精准归因

- **背景与触发点**：2026-12-06，在分支 `feat/m1-public-db-simulator` 完成 P2 可观测性收口（提交 `0ac5214`）后，本机执行完整的 CI 等价全量回归：
  ```powershell
  pytest -q -m "not local_reports and not local_raw_data and not local_processed_data and not requires_pwsh and not requires_prepared_venv"
  ```
  经过 22 分 11 秒（`1331.47s`），终端输出了一个乍看触目惊心的结果：**`61 failed, 3229 passed, 37 skipped, 338 deselected, 6 warnings`**。
- **冷静归因 vs. 盲目改代码**：面对 61 条红色失败，缺乏工程纪律的做法往往是慌忙修改测试代码、加 `@pytest.mark.xfail`、或者笼统归咎于“Windows 并发不稳定”。遵循实证排错纪律，开发者首先对 61 条失败进行聚类解剖，立刻发现一个高度一致的结构性特征：
  - 其余 3,229 条覆盖物理计算、坐标变换、反演优化与 FastAPI `TestClient` 的用例**全部通过**；
  - 全部 61 项失败**100% 集中于 22 个通过 Python 标准库 `urllib` 访问本地回环地址 `http://127.0.0.1:<port>` 的旧门户 HTTP 测试文件**，且报错统一为 `HTTP 400 Bad Request`！
  进一步检查终端环境变量，真相水落石出：当前 Windows 终端继承了宿主机代理环境变量 `HTTP_PROXY=http://127.0.0.1:53259`，却未设置 `NO_PROXY`，导致 `urllib` 把原本发往本机临时测试端口的回环请求全部绕道转发给了代理服务器，进而被代理直接拒返回 400。
- **洁净验证与诚实留痕**：验证方法零代码改动——在测试命令前清空代理环境变量（`HTTP_PROXY=""`、`HTTPS_PROXY=""`）并设置 `NO_PROXY="127.0.0.1,localhost"`，重跑全部 22 个受影响的回环 HTTP 测试文件，结果在 `102.87s` 内取得 **`263 passed / 0 failed`**，原 61 项失败全部清零，甚至未复现历史偶发的 `WinError 10053`。同样值得效法的是留痕口径：在 `tasks/todo.md` 的第 5 项“已知问题与未运行项”中，记录者没有宣称“一次性 22 分钟全绿”，而是如实写明“3,327 条选中测试在本机分两步完成，尚未在无代理环境下一次性重跑整套 22 分钟单次全绿，也未在 Linux CI runner 实测”。

下表将五大真实排错案例提炼为可供科研软件团队直接复用的“缺陷模式—拦截手段—固化红线”对照表：

| 案例编号与类别 | 真实触发提交 / 日期 | 隐蔽缺陷核心机理 | 最终固化的确定性防线 |
|---|---|---|---|
| **案例 1｜物理精度** | `85f5777`（2026-12-03） | 显式介质转换后误用转换波长算 legacy 光子能量，致辐亮度漂移 $\sim 2.75\times 10^{-4}$ | `src/arspectwin/spectra/cr.py` 分离 `tabulated_centers` 与 `centers`；双向辐亮度不变单测 |
| **案例 2｜安全与输入边界** | `3f46cf0`、`4888d92`、`32bbc0b`（2026-12-03/05/06） | `run_id` 路径穿越与 junction 逃逸；`-` 开头参数注入；`resolve()` 置于 `no_links()` 之前 | 12 位十六进制正则 + `is_relative_to` + `_reject_flag_like` + `_port_open` + 先 `no_links` 后 `resolve` |
| **案例 3｜前后端科学分工** | `4888d92` R03（2026-12-05） | 前端对 `scan_accumulated_counts` 二次聚合，展示量脱离后端 SHA-256 receipt 绑定 | `frontend/src/workspaces/results/ResultsWorkspace.tsx` 仅切片展示；`AGENTS.md` §12 确立前端零科学重算红线 |
| **案例 4｜静态类型与测试防盲** | 2026-12-02/03/05（`bf51ceb`、`4888d92`、`32bbc0b`） | 整包关 `warn_return_any`；绕过工厂伪造空 `missing_pairs`；CSP 扫描遗漏共享常量；误覆盖 `test_atomic_io.py` | 32 处逐点 `cast`；装配层重算 `recompute_missing_pairs`；CSP 发射点 $\ge 12$ 下限断言；拆分重试测试 |
| **案例 5｜环境与实证归因** | `0ac5214`（2026-12-06） | 宿主机 `HTTP_PROXY` 劫持 `urllib` 本地回环请求，造成 61 项 HTTP 400 假回归 | 零改测试代码，清代理设 `NO_PROXY` 后 22 文件 `263 passed / 0 failed`，如实分步留痕 |

---

## 18.4 人类科学家的不可替代角色

走完第 17 章的治理体系与本章的多智能体独立审查闭环，读者可能会产生一个自然的问题：既然确定性工具可以验证 SHA-256、运行 3,200+ 条自动化测试、执行严格类型检查，而独立高级审查模型又能精准揪出光子能量漂移、目录联接逃逸和测试结构性失明，那么**人类科学家在现代 AI 辅助科研软件工程中的不可替代职责究竟是什么？**

ArSpecTwin 在 `CONTRIBUTING.md` 中给出了振聋发聩的两句话：

> **物理结论的最终签署权在人，不在任何智能体。智能体可以指出“这里的量纲不对”，但不能宣布“这个模型已验证”。**

这种分工并非出于保守的“人类中心情结”，而是源于**形式验证（Verification）与物理确认（Validation）**之间不可逾越的认识论鸿沟。编程智能体与自动化工具极其擅长**内部一致性验证**（判断代码是否忠实实现了给定数学公式、数组形状与哈希是否匹配），但在以下四个关乎科学真理性与学术责任的核心环节中，人类科学家具有绝对不可让渡的决策权：

1. **物理模型假设的适用域审批（Model Applicability Sign-Off）**：
   程序能以 $3.35\times 10^{-24}$ 的相对残差解出 15 态 139 过程稳态速率矩阵，也能在 1 秒内算完 628 条 Ar I / Ar II 谱线的磁控溅射宽波段光谱；但这些计算均建立在特定物理假设之上——例如麦克斯韦电子能量分布函数（EEDF）、光学薄或均匀无散射平板近似、半经验斯塔克标度、以及人为指定的电离度与 4s 亚稳态布居。究竟当前实验室里的特定射频 CCP、感应耦合 ICP 或 HiPIMS 脉冲放电能否满足这些近似？是否因高气压重粒子碰撞、双温非麦克斯韦电子尾或空间非均匀性导致模型失效？只能由理解放电物理本质的人类研究者结合实验诊断条件审慎审批。
2. **原子数据与实验标定的科学审查与合规许可**：
   正如 `AGENTS.md` §3 与 `tasks/todo.md` 反复强调的：**SHA-256 一致只证明“今天的字节和下载那天的字节一模一样”，绝不证明原始截面表没有物理笔误、没有能量约定错位，也不替代数据库版权许可审查**。在 ArSpecTwin 中，LXCat 原始数据仍带有 `provisional_machine_parsed_pending_human_review` 与禁止再分发标记，而真实实验数据接入 `EXP-AR-v1.0.0` 必须通过人机分离签署门禁（第 10 章与第 13 章）。何时将某份数据从“候选隔离态”晋升为“研究批准态”，只能由人类科学家签名背书。
3. **面对开放科研缺项的战略取舍**：
   当软件清晰揭示出物理模型的结构性缺项——例如当前 34/40 逐级激发通道中 $751\,\mathrm{nm}$ 上能级缺项截面与候选 BSR 数据存在能量对齐差异，或五温度留出实验中因亮度补偿导致 $2.5\,\mathrm{eV}$ 查询光谱在固定亮度下靠近 $2\,\mathrm{eV}$ 、在亮度补偿后翻转向 $3\,\mathrm{eV}$ ——究竟应当投入精力去补测/联系原子物理团队获取新截面，还是重新设计光谱仪波段与多线比诊断方案，这是典型的科研战略判断，不能外包给任何模型。
4. **实验验证结论与学术出版的最终法律与伦理责任**：
   大语言模型不承担学术不端责任，也不为实验安全或论文勘误署名。任何面向同行评议论文、学位论文或工程交付报告的科学断言，都必须由人类研究者核验原始证据链、确认模拟与实测边界后，亲自承担最终签署责任。

---

## 18.5 全书总结：七大学科如何在一个真实科研平台中合流

至此，我们完成了全书十八章的旅程。回望前言中提出的初衷——打破传统高校课程中七大学科互不对话的孤岛——我们可以沿着**“一颗来自低温氩等离子体的光子，如何从微观电子碰撞一路走到可复现科研工作台与同行评议结论”**的完整生命链，鸟瞰七大学科如何在 ArSpecTwin 这一真实平台上严丝合缝地合流：

| 学科支柱 | 核心章节 | 在 ArSpecTwin 中的物理/工程角色 | 代表性核心思想与源码锚点 |
|---|---|---|---|
| **1. 等离子体物理** | 第 1、3、4、5 章 | 决定激发态布居如何随 $T_{\mathrm{e}}, n_{\mathrm{e}}, n_{\mathrm{Ar}}, \beta$ 演化 | 非平衡 EEDF 截面平均、详细平衡、15 态 139 过程约化 CR、4s 亚稳/共振态与供体通量归账（`src/arspectwin/kinetics/`） |
| **2. 原子与发射光谱学** | 第 2、6、7、8 章 | 将微观能级布居映射为宏观波段光谱辐亮度 | NIST/LXCat 原子契约、Peck–Reeder 空气–真空 Jacobian、五大物理展宽（Voigt）、自吸收均匀平板传输、Ar II 与连续谱（`src/arspectwin/atomic/`、`src/arspectwin/spectra/`） |
| **3. 仪器科学** | 第 9、10 章 | 刻画真实光学与光电探测链对本征光谱的畸变与采样 | 波长依赖伪 Voigt ILSF 与截断尾审计、散粒/读出/满阱饱和/ADC、单色仪–PMT–SR430 时间分箱扫描、`EXP-AR-v1.0.0` 六类 SI 标定表（`src/arspectwin/instrument/`、`src/arspectwin/experiment/`） |
| **4. 实验物理与诊断方法论** | 第 11、12、13、18 章 | 从含噪观测中反推等离子体状态并诚实量化不确定度与盲区 | 计数域对数–线性有界 WLS/MAP、多起点一致解、Fisher 信息矩阵数值秩与参数补偿诊断、预注册冻结计划与人机分离门禁（`src/arspectwin/infer/`、`src/arspectwin/identifiability/`） |
| **5. 科学计算** | 第 2、3、5、8、11、12 章 | 在有限双精度浮点硬件上守住物理不变量与数值稳定性 | $u=\sqrt{E}$ 与 4 点 Gauss–Legendre 精确求积、列主元 QR 替换奇异速率矩阵、`-expm1(-tau)/tau` 消抵消、自适应多尺度源网格与 `searchsorted` 积分（`src/arspectwin/spectra/transfer.py`、`src/arspectwin/simulate/broadband_forward.py`） |
| **6. 软件工程与 CI/CD** | 第 14、15、16 章 | 支撑长期演化、跨平台离线可复现与防静默错误 | 小计算核 + Pydantic/Dataclass 双契约、原子写入与 `/validate`、FastAPI + React 离线同源无 CDN 工作台、`200/409` 缺数据契约、GitHub Actions 双版本矩阵与 `arspec-verify`（`backend/`、`frontend/`、`.github/workflows/ci.yml`） |
| **7. 编程智能体工程** | 第 17、18 章 | 将概率性大模型纳入可审计、低幻觉、可回滚的科研研发体系 | `AGENTS.md` 单一事实源、确定性工具分工、六项留痕与五项事实汇报、实现者与独立只读审查者隔离、跨机交接闸门与人类最终签署权（`AGENTS.md`、`CONTRIBUTING.md`、`tasks/todo.md`） |

这七大学科之间并非简单的前后串联，而是相互咬合的反馈环：
- 如果没有**科学计算**的自适应多尺度网格与 `-expm1(-tau)/tau`，**光谱学**的窄多普勒线芯与光学薄极限就会在双精度下失真；
- 如果没有**仪器科学**的像元饱和与 ILSF 截断审计，**实验物理**的 Fisher 信息矩阵就会高估参数可辨识性；
- 如果没有**软件工程与 CI** 的字节级 SHA-256 清单、marker 隔离与反向守护测试，**等离子体物理**的 139 过程网络就会在数月迭代后悄然漂移；
- 而如果没有**编程智能体工程**的制度护栏与独立只读审查，AI 带来的高编码速度反而可能以更快的速度制造隐蔽的物理错误与伪验证幻觉。

当你能够从容驾驭这七个维度的交汇点——既推得出第一性原理公式，又写得出防静默错误的数值与全栈代码，既能设计严密的自动化门禁，又能以独立审查者的冷静目光审视人机产出的每一条结论——你便真正拥有了在人工智能时代构建下一代可信赖科学计算平台的核心能力。

---

## 18.6 动手实验：多智能体独立审查与门禁审计仿真

本节配套实验脚本位于 [lab18_review_audit_simulation.py](./labs/lab18_review_audit_simulation.py)。该脚本在无私有科研数据依赖的合成环境中，端到端复现本章案例 1–5 背后的核心审计检查与多智能体 PR 合并闸门判定逻辑。

### 实验目标

1. **物理不变量复现（对应案例 1）**：使用合成双态跃迁参数，对比“误用转换后真空波长计算 legacy 光子能量”与“固定用表列波长计算 legacy 光子能量、仅用转换波长定位线型”两种实现下的积分辐亮度差异，定量验证约 $2.75\times 10^{-4}$ 量级的空气–真空坐标漂移被彻底清零；
2. **安全边界模糊探针（对应案例 2）**：对 `backend/runs.py::_run_dir` 的规则与 `workflows/serve_m1_portal.py::_reject_flag_like` 的规则执行典型路径穿越字符串（`../../etc`、`C:/Windows`、非十六进制 ID）及 `-` 开头参数注入向量测试，确认全部被 Fail-Closed 拒绝；
3. **PR 合并闸门与联合逃逸概率仿真（对应 18.1 节）**：数值计算不同错误相关性 $\rho \in \{0.0, 0.3, 0.7, 0.95\}$ 下的联合漏检概率曲线，并对模拟 PR 审查记录（含 `Critical / Required / Suggestion` 与 11 项模板核查项）执行自动合并放行/阻断裁决。

### 运行命令

在仓库根目录执行：

```powershell
# Windows
.venv\Scripts\python.exe docs/textbook/labs/lab18_review_audit_simulation.py

# Linux / macOS
.venv/bin/python docs/textbook/labs/lab18_review_audit_simulation.py
```

### 观测要点与拓展练习

- 对比输出表中的联合逃逸率：观察当单轮漏检率为 $q_1 = q_2 = 0.15$ 时，将审查方式从高相关同对话自查（ $\rho = 0.90$ ）切换为独立跨供应商只读审查（ $\rho = 0.10$ ），联合逃逸率下降了多少倍；
- 尝试在本地临时拷贝中人为制造一条未闭环的 `Required` 项或删去一个模拟交接包文件的 SHA-256，观察合并闸门与交接校验器如何给出明确的阻断原因码。

---

## 18.7 习题与思考题

1. **【物理精度定量推导】** 在案例 1（L2 空气–真空介质转换）中，Ar I $750.3869\,\mathrm{nm}$ （标准空气波长）对应的标准干燥空气折射率为 $n_{\mathrm{air}} \approx 1.0002754$ 。
   - （a）计算其对应的真空波长 $\lambda_{\mathrm{vac}}$ （保留至 $10^{-4}\,\mathrm{nm}$ ）；
   - （b）若在 `legacy` 光子能量约定下误将 $\lambda_{\mathrm{vac}}$ 代入 $E_\gamma = hc/\lambda$ ，请计算由此引起的单线积分辐亮度相对误差；
   - （c）如果改用 `level_energy_difference` 约定（ $E_\gamma = E_u - E_l$ ），坐标网格从空气切换到真空时整线辐亮度是否会受到相同 bug 影响？为什么？
2. **【独立审查概率分析】** 设某类科研代码缺陷被实现者漏检的概率为 $q_1 = 0.20$ ，被审查者漏检的概率为 $q_2 = 0.10$ 。
   - （a）利用 18.1.2 节的公式 $P(\text{miss} _ 1 \cap \text{miss} _ 2) = q_1 q_2 + \rho\sqrt{q_1(1-q_1)q_2(1-q_2)}$ ，分别计算当 $\rho = 0$ （完全独立）、 $\rho = 0.5$ （同模型不同会话）和 $\rho = 0.9$ （同会话自查）时的缺陷逃逸概率；
   - （b）假设引入一条确定性自动化回归测试可将该类缺陷的检出率提升至 $100\%$ （即对受覆盖缺陷 $q_{\mathrm{det}} = 0$ ）。讨论为什么 ArSpecTwin 要求“每一轮独立审查捕获的 `Critical`/`Required` 缺陷，修复后都必须新增一条永久回归测试”？
3. **【安全边界审计】** 请解释以下两段看似合理的 Python 路径校验代码为何均存在安全漏洞，并写出符合案例 2 标准的修正代码：
   - （a）`target = (RUNS_ROOT / run_id).resolve()`（未对 `run_id` 做格式白名单与 `is_relative_to` 检查）；
   - （b）`root = reports_root.resolve(); no_links(root)`（`resolve()` 与 `no_links()` 顺序颠倒）。
4. **【测试反盲设计】** 结合案例 4 中第三轮复审捕获的“CSP 测试结构性失明”教训，思考：为什么一个仅仅“遍历匹配到列表并断言全部元素满足属性”的动态测试，在列表本身因过滤条件过窄而意外变空（或少漏几个模块）时仍然会返回 `PASSED`？在编写科研软件的架构守卫测试（Architecture Guard Test）时，应如何通过“基数下限 + 关键锚点”消除这类静默假阳？
5. **【跨机交接实战】** 设你刚刚在实验室 Windows 主开发机上完成了某项 Ar II 谱线反演扩展，准备把后续优化交给远端 Ubuntu 计算服务器上的另一套编程智能体继续推进。请依据 `CONTRIBUTING.md` 与 `docs/ADD_A_HOST.md`，逐项列出：（a）你在 Windows 发送端离开前必须完成的 4 道交接闸门；（b）Ubuntu 接收端首次接入后用于确认环境正常的冒烟测试命令，以及为什么不能靠拷贝 `reports/` 来做跨机全库通过率比对。
6. **【综合论述】** 请任选 ArSpecTwin 中的一条物理量测链（例如从 Ar I $750.39\,\mathrm{nm}$ / $811.53\,\mathrm{nm}$ 跃迁数据出发，经由 CR 或玻尔兹曼正演、通用光谱仪数字孪生、有界 WLS 反演到最终工作台展示与 CI 验证），绘制一张文字流程图，标出该链条上至少 5 个跨学科耦合节点，并明确指出哪些节点由确定性工具守卫、哪些节点可由编程智能体实现与审查、哪些节点必须由人类科学家最终签署。

---

## 18.8 参考文献

1. Fagan, M. E. (1976). Design and code inspections to reduce errors in program development. *IBM Systems Journal*, 15(3), 182–211.
2. Bacchelli, A., & Bird, C. (2013). Expectations, outcomes, and challenges of modern code review. *Proceedings of the 35th International Conference on Software Engineering (ICSE)*, 712–721.
3. Leveson, N. G. (2011). *Engineering a Safer World: Systems Thinking Applied to Safety*. MIT Press.
4. Peck, E. R., & Reeder, K. (1972). Dispersion of air. *Journal of the Optical Society of America*, 62(8), 958–962.
5. Oberkampf, W. L., & Roy, C. J. (2010). *Verification and Validation in Scientific Computing*. Cambridge University Press.
6. National Academies of Sciences, Engineering, and Medicine. (2019). *Reproducibility and Replicability in Science*. The National Academies Press.
7. ArSpecTwin Repository Collaboration & Audit Records: [CONTRIBUTING.md](../../CONTRIBUTING.md), [.github/PULL_REQUEST_TEMPLATE.md](../../.github/PULL_REQUEST_TEMPLATE.md), [docs/ADD_A_HOST.md](../ADD_A_HOST.md), [docs/project_status.zh.md](../project_status.zh.md), [tasks/todo.md](../../tasks/todo.md).

---

> [← 上一章：第 17 章 面向严肃科研软件的编程智能体治理体系](./ch17_agentic_engineering_governance.md) · [返回总目录](./README.md) · [附录 A：核心物理公式与源码索引 →](./appendix_a_formula_and_code_index.md)

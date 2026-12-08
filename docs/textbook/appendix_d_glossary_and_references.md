> [← 附录 C：科研图稿排印规范](./appendix_c_scientific_figures_guide.md) · [返回总目录](./README.md)

# 附录 D｜跨学科双语术语表与精选参考文献

本附录按全书贯通的七大学科整理核心中英双语术语（共 91 条），并汇总 ArSpecTwin 物理公式、原子数据库、仪器模型、数值算法与科研工程规范所依据的权威原始文献。

---

## D.1 七大学科中英双语术语表

### 一、等离子体物理（Plasma Physics，15 条）

| 中文术语 | 英文原词 / 缩写 | 简明释义与本书语境 |
|---|---|---|
| 低温等离子体 | Low-Temperature Plasma (LTP) | 电子温度 $T_{\mathrm{e}} \sim 1\text{–}10\ \mathrm{eV}$ 远高于重粒子气体温度 $T_{\mathrm{g}} \sim 300\text{–}1000\ \mathrm{K}$ 的非热平衡部分电离气体 |
| 电子能量分布函数 | Electron Energy Distribution Function (EEDF) | 归一化概率密度 $f_{\mathrm{e}}(E)$ （ $\mathrm{eV}^{-1}$ ），满足 $\int_0^\infty f_{\mathrm{e}}(E)\,\mathrm{d}E = 1$ |
| 电子能量概率函数 | Electron Energy Probability Function (EEPF) | $g_{\mathrm{p}}(E) = E^{-1/2} f_{\mathrm{e}}(E)$ （ $\mathrm{eV}^{-3/2}$ ），在麦克斯韦分布下对数坐标呈直线 |
| 碰撞–辐射模型 | Collisional–Radiative (CR) Model | 耦合电子碰撞激发/退激发/混合/电离与自发辐射/辐射俘获的耦合速率方程体系 |
| 局域热平衡 | Local Thermodynamic Equilibrium (LTE) | 碰撞过程完全压倒辐射损失，各态布居与电离度分别遵循玻尔兹曼与 Saha 分布的极限条件 |
| 日冕平衡 | Corona Equilibrium | 极低电子密度极限，仅基态电子碰撞激发与自发辐射退激发相平衡 |
| 有效激发温度 | Effective Excitation Temperature ( $T_{\mathrm{exc}}$ ) | M1 玻尔兹曼参数化尺度；在非 LTE 低温氩放电中与电子温度 $T_{\mathrm{e}}$ 不等同 |
| 直流磁控溅射 | Direct-Current Magnetron Sputtering (DCMS) | 典型低压氩辉光放电工况（ $n_{\mathrm{e}} \sim 10^{16}\text{–}10^{17}\ \mathrm{m^{-3}}$ ），以中性 Ar I 发射为主 |
| 高功率脉冲磁控溅射 | High-Power Impulse Magnetron Sputtering (HiPIMS) | 脉冲峰值高密度放电工况（ $n_{\mathrm{e}} \sim 10^{18}\text{–}10^{20}\ \mathrm{m^{-3}}$ ），Ar II 离子线、斯塔克展宽与连续谱显著增强 |
| 亚稳态 | Metastable State | 受电偶极选择定则禁戒而无法直接辐射退激发至基态的长寿命激发态（如 Ar I 4s 层的 $1\mathrm{s} _ 5, 1\mathrm{s} _ 3$ ） |
| 共振态 | Resonance State | 允许强电偶极跃迁直接回到基态、在等离子体中易发生辐射俘获的激发态（如 Ar I 4s 层的 $1\mathrm{s} _ 4, 1\mathrm{s} _ 2$ ） |
| 辐射逃逸因子 | Escape Factor ( $\beta$ ) | 表征受辐射俘获影响后有效自发辐射跃迁概率 $A_{ul}^{\mathrm{eff}} = \beta A_{ul}$ 的无量纲修正因子，**不等同于**平板传输光学厚度 $\tau$ |
| 逐级激发 | Stepwise Excitation | 电子先将基态原子激发至长寿命 4s 态，再经二次电子碰撞跃迁至 4p 等高能级的两步路径 |
| 详细平衡（微观可逆性） | Detailed Balance / Klein–Rosseland Relation | 麦克斯韦 EEDF 下正逆碰撞速率系数之间的热力学约束关系 |
| Bohm 鞘层声速 | Bohm Speed ( $v_{\mathrm{B}}$ ) | 冷离子进入无碰撞等离子体鞘层边界的临界速度 $v_{\mathrm{B}} = \sqrt{eT_{\mathrm{e}}/m_{\mathrm{i}}}$ |

---

### 二、原子与发射光谱学（Atomic & Emission Spectroscopy，16 条）

| 中文术语 | 英文原词 / 缩写 | 简明释义与本书语境 |
|---|---|---|
| 光学发射光谱 | Optical Emission Spectroscopy (OES) | 通过采集并解析等离子体自发辐射谱反推激发态布居、温度与动力学机制的非侵入诊断技术 |
| 爱因斯坦自发辐射系数 | Einstein Spontaneous Emission Coefficient ( $A_{ul}$ ) | 上能级 $u$ 向低能级 $l$ 自发跃迁的单位时间概率（ $\mathrm{s}^{-1}$ ） |
| 帕申记号 | Paschen Notation | 惰性气体光谱学传统简记法（如 Ar I 的 $1\mathrm{s} _ 5\text{–}1\mathrm{s} _ 2$ 对应 $3p^5 4s$ ， $2\mathrm{p} _ {10}\text{–}2\mathrm{p} _ 1$ 对应 $3p^5 4p$ ） |
| Racah ( $j_c K$ ) 耦合记号 | Racah / $j_c l$ Coupling Notation | 描述重惰性气体激发态原子芯总角动量 $j_c$ 与价电子轨道耦合的标准光谱项记号（如 $3p^5({}^2\mathrm{P}^\circ_{3/2})4p\,{}^2[1/2] _ 1$ ） |
| 光谱辐亮度与谱密度 | Spectral Radiance ($I_{ul}$, $I_\lambda$) | 积分线辐亮度单位 $\mathrm{W\,m^{-2}\,sr^{-1}}$ ；波长谱密度 $I_\lambda$ 单位 $\mathrm{W\,m^{-2}\,sr^{-1}\,m^{-1}}$ |
| 分支比 | Branching Ratio | 共享同一上能级 $u$ 的两条谱线积分强度之比（能量比 $A_1\Delta E_1 / (A_2\Delta E_2)$ ，光子比 $A_1/A_2$ ） |
| 柱密度 | Column Density ( $N_u$ ) | 沿观测视线积分的态布居密度 $N_u = \int n_u\,\mathrm{d}s$ （ $\mathrm{m}^{-2}$ ） |
| 标准干空气折射率色散 | Standard-Air Refractive Index Dispersion | Peck–Reeder (1972) 经验公式，描述 $185\text{–}1700\ \mathrm{nm}$ 内真空与空气波长换算及密度 Jacobian |
| Voigt 线型 | Voigt Profile | 高斯线型（多普勒）与洛伦兹线型（自然/压致/斯塔克）的精确数学卷积，通过 Faddeeva 函数 $w(z)$ 计算 |
| 热多普勒展宽 | Thermal Doppler Broadening | 发光原子麦克斯韦热运动引起的高斯线型展宽， $\sigma_{\mathrm{D}} \propto \lambda_0 \sqrt{T_{\mathrm{g}}/m}$ |
| 自然（辐射）展宽 | Natural / Radiative Broadening | 由激发态有限辐射寿命与能量–时间不确定性决定的洛伦兹本征下界展宽 |
| 范德瓦尔斯压致展宽 | van der Waals Pressure Broadening | 中性粒子二体偶极–诱导偶极碰撞引起的洛伦兹展宽，由 Lindholm–Foley 理论定量估算 |
| 斯塔克展宽 | Stark Broadening | 等离子体中自由电子与离子微观电场引起的能级移动与洛伦兹展宽，与 $n_{\mathrm{e}}$ 近似线性相关 |
| 自吸收与光学厚度 | Self-Absorption & Optical Depth ( $\tau$ ) | 沿视线重吸收自身发射光子导致线芯压低与线型展宽的效应， $\tau(\lambda) = \int \kappa(\lambda)\,\mathrm{d}s$ |
| 轫致辐射（自由–自由） | Bremsstrahlung (Free–Free Continuum) | 自由电子在离子库仑场中减速产生的连续发射谱 |
| 复合连续谱（自由–束缚） | Recombination (Free–Bound Continuum) | 自由电子被离子俘获进入束缚态释放的连续辐射，常以 Biberman–Norman $\xi_{\mathrm{fb}}$ 因子参数化 |

---

### 三、仪器科学（Instrumentation Science，12 条）

| 中文术语 | 英文原词 / 缩写 | 简明释义与本书语境 |
|---|---|---|
| 仪器线型函数 | Instrument Line-Spread Function (ILSF) | 光谱仪狭缝、光栅像差与探测器对单色脉冲响应的点扩散函数；ArSpecTwin 采用波长依赖伪 Voigt 核 |
| 伪 Voigt 函数 | Pseudo-Voigt Profile | 高斯核与洛伦兹核的线性凸组合 $(1-\eta)G + \eta L$ ，用于近似仪器线型并支持解析截断质量审计 |
| 相对光谱响应 | Relative Spectral Response ( $R_{\mathrm{rel}}(\lambda)$ ) | 光学系统透过率、光栅衍射效率与探测器量子效率的归一化相对波长乘积曲线 |
| 像素分箱积分 | Pixel-Bin Integration | 将连续仪器谱密度在每个探测器像素物理波长区间 $[\lambda_p^-, \lambda_p^+]$ 上精确积分，与坐标 Jacobian 解耦 |
| 光子散粒噪声 | Photon Shot Noise | 光子到达服从泊松统计引起的固有量子起伏，方差等于期望光电子数 $\mu_p$ |
| 读出噪声 | Readout Noise ( $\sigma_{\mathrm{read}}$ ) | 探测器放大器与模数转换电路引入的高斯加性电子学噪声 |
| 暗计数与电子学偏置 | Dark Count Rate & Bias Offset | 无光照热激发产生的与曝光时间成正比的暗电流计数及固定零点基线 |
| 满阱饱和 | Full-Well Saturation ( $C_{\mathrm{sat}}$ ) | 像素势阱电荷或 ADC 位深达到上限导致的非线性削顶截断；反演时必须以掩膜剔除 |
| 多项式波长定标 | Polynomial Wavelength Calibration | 以标准灯谱线建立像素索引到波长 $\lambda(x)$ 的多项式映射及其系数协方差不确定度传递 |
| 光电倍增管 | Photomultiplier Tube (PMT) | 高灵敏度单通道光子计数探测器，常配合扫描单色仪用于时间分辨弱光测量 |
| 多通道定标器 | Multichannel Scaler (MCS / SR430) | 对单次触发后的光子脉冲按微秒/纳秒时间分箱并跨多次触发累积直方图的仪器（如 SRS SR430） |
| 仪器数字孪生 | Instrument Digital Twin | 保留源谱、像素积分、期望计数、噪声实现与饱和掩膜全链路中间态的可追溯虚拟光谱仪模型 |

---

### 四、实验物理与诊断方法论（Experimental Physics & Diagnostics，12 条）

| 中文术语 | 英文原词 / 缩写 | 简明释义与本书语境 |
|---|---|---|
| 加权最小二乘 | Weighted Least Squares (WLS) | 以像素噪声方差倒数为权重最小化残差平方和 $\chi^2$ 的频率派参数估计方法 |
| 最大后验估计 | Maximum A Posteriori (MAP) | 在似然函数上引入物理参数高斯先验的正则化反演方法 |
| 多起点全局优化 | Multi-Start Optimization | 从参数空间多组分散初值独立启动有界局部优化，用以检测局部极小值与解唯一性 |
| Fisher 信息矩阵 | Fisher Information Matrix (FIM) | $\mathbf{F} = \mathbf{J} _ w^\top \mathbf{J} _ w$ ，定量度量观测数据对模型参数局部曲率信息量 |
| Cramér–Rao 下界 | Cramér–Rao Lower Bound (CRLB) | 任何无偏估计量方差的理论下界 $\mathrm{Cov}(\hat{\boldsymbol{\theta}}) \succeq \mathbf{F}^{-1}$ |
| 局部可辨识性与弱方向 | Local Identifiability & Weak Direction | 通过 Jacobian 奇异值分解最小奇异值及其右奇异向量识别的参数高度耦合不可分方向 |
| 参数补偿（简并） | Parameter Compensation / Degeneracy | 多个物理参数沿特定组合同步变化几乎不改变观测谱（如 $T_{\mathrm{exc}}$ 与总亮度标度补偿） |
| 剖面似然 / 剖面 WLS | Profile Likelihood / Profile WLS | 固定单一目标参数并对所有其余冗余参数重新优化得到的非对称目标函数剖面 |
| 残差波段归账 | Spectral Residual Attribution | 将总拟合 $\chi^2$ 按物理谱段或通道分解，定位模型失配来源于哪一能级族或背景区 |
| 预注册冻结评估计划 | Preregistered Frozen Evaluation Plan | 在接触盲测或真实实验数据前预先锁定指标、方向与阈值的防“事后调参”实验纪律（如 `m2_g2`） |
| 人机分离签署门禁 | Human-in-the-Loop Sign-Off Gate | 自动计算校验通过仅是必要条件，科学准入必须伴随带审查记录的人工独立签署 |
| 防真值泄露划分 | Leakage-Free Group Split | 旁路机器学习评估中按物理工况组隔离训练/验证/冻结测试集，禁止同一放电或曝光跨集泄露 |

---

### 五、科学计算（Scientific Computing，12 条）

| 中文术语 | 英文原词 / 缩写 | 简明释义与本书语境 |
|---|---|---|
| Gauss–Legendre 数值求积 | Gauss–Legendre Quadrature | $N$ 点高斯求积可对最高 $2N-1$ 次多项式达到机器精度；本书配合 $u=\sqrt{E}$ 代换以 4 点精确积分分段线性截面 |
| 灾难性相消 | Catastrophic Cancellation | 两个相近浮点数相减导致有效数字剧烈损失；本书以 `-np.expm1(-tau)/tau` 消除 $\tau\to 0$ 时的 $(1-e^{-\tau})/\tau$ 相消 |
| Faddeeva 函数 | Faddeeva Function ( $w(z)$ ) | 复误差函数缩放形式 $w(z) = e^{-z^2}\mathrm{erfc}(-\mathrm{i}z)$ ，经 `scipy.special.wofz` 实现高精度 Voigt 线型计算 |
| 矩阵条件数 | Condition Number ( $\kappa$ ) | 最大与最小非零奇异值之比 $\sigma_{\max}/\sigma_{\min}$ ，度量线性方程与反演问题对数值扰动的放大倍率 |
| 数值秩 | Numerical Rank | 依据相对奇异值阈值判定矩阵有效独立维度的数值指标 |
| 列主元 QR 分解 | Column-Pivoted QR Decomposition | 通过列置换优先提取最线性无关列，用于从秩亏 CR 速率矩阵中精准定位应被粒子守恒方程替换的相关行 |
| 行范数平衡缩放 | Row Equilibration / Scaling | 求解线性系统前按每行无穷范数归一化，抑制速率矩阵跨 10+ 数量级带来的舍入误差 |
| 中心有限差分 | Central Finite Difference | $O(h^2)$ 二阶精度数值导数近似，用于构造确定性正演模型的局部 Jacobian |
| 奇异值分解 | Singular Value Decomposition (SVD) | 将矩阵分解为 $\mathbf{U}\mathbf{\Sigma}\mathbf{V}^\top$ ，广泛用于可辨识性诊断、弱方向提取与秩亏检测 |
| 自适应非均匀网格 | Adaptive Non-Uniform Grid | 在窄谱线线芯局部加密、连续背景区稀疏采样的多尺度离散策略，兼顾精度与计算复杂度 |
| 二分查找窗口切片 | Binary-Search Window Slicing (`searchsorted`) | 在严格递增坐标网格上以 $O(\log N)$ 定位像素积分边界，避免宽波段逐像素全扫描 |
| 金样本回归 | Golden-Sample Regression | 对冻结参考输入输出的数值哈希或容差比对，保障重构不引入非预期数值漂移 |

---

### 六、软件工程与 CI/CD（Software Engineering & CI/CD，12 条）

| 中文术语 | 英文原词 / 缩写 | 简明释义与本书语境 |
|---|---|---|
| 双契约架构 | Dual-Contract Architecture | 外部边界用 Pydantic `StrictModel` 严防脏输入与未知键，内部热循环用不可变 `@dataclass(frozen=True)` 兼顾速度与类型安全 |
| 内容寻址清单 | Content-Addressed Manifest (SHA-256) | 为外部原子数据、配置与标定表记录来源许可与字节级 SHA-256 哈希，杜绝静默篡改 |
| 原子写入 | Atomic File Write | 先写同目录临时文件并刷盘再调用 `os.replace` 替换目标文件，防止异常中断留下半截损坏产物 |
| 静默回退（反模式） | Silent Fallback (Anti-Pattern) | 数据缺失或校验失败时私自填零数组、外推公式或放宽容差；ArSpecTwin 通过显式 `blocked` / `409` 全面禁止 |
| 同源离线托管 | Same-Origin Offline Hosting | FastAPI 直接托管本地构建的 React 静态产物，全链路禁用 CDN，确保内网/无网科研环境可运行 |
| 内容安全策略 | Content Security Policy (CSP) | 通过 `frame-ancestors 'self' http://127.0.0.1:* http://localhost:*` 约束旧门户仅允许本地回环嵌入 |
| 路径脱敏 | Path Redaction | 后端 API 仅返回仓库内相对路径 `display_path`，严禁向客户端暴露宿主机绝对路径 |
| 持续集成 / 持续交付 | Continuous Integration / Delivery (CI/CD) | 每次提交或 PR 触发云端洁净环境自动执行风格检查、静态类型检查、测试与构建的“第三方公证机制” |
| 洁净室测试隔离 | Clean-Room Test Isolation | 使用 pytest 自定义 `marker`（如 `local_reports`、`local_raw_data`）将依赖本地大产物的用例与云端核心回归解耦 |
| 静态类型严格检查 | Strict Static Type Checking (`mypy --strict`) | 在运行前捕获类型不匹配、未标注 `Any` 泄漏与空值解引用；ArSpecTwin 覆盖 `src` 与 `backend` |
| 依赖锁文件 | Dependency Lockfile (`package-lock.json`) | 锁定精确传递依赖版本，CI 与本地安装优先执行 `npm ci` 确保构建可复现 |
| 跨平台行尾锁定 | Cross-Platform Line-Ending Freeze (`* -text`) | 通过 `.gitattributes` 首行禁用自动 CRLF/LF 转换，保护参与 SHA-256 校验的文本产物字节不变 |

---

### 七、编程智能体工程（Agentic Engineering，12 条）

| 中文术语 | 英文原词 / 缩写 | 简明释义与本书语境 |
|---|---|---|
| 编程智能体 | Coding Agent | 具备读写代码库、执行终端命令与工具调用能力的自主软件工程大模型系统 |
| 单一事实源 | Single Source of Truth (SSOT) | 将全部跨工具工程与科研规约集中沉淀于 `AGENTS.md`，各工具专属入口仅作指针避免多套规则冲突 |
| 物理公式幻觉 | Formula / Constant Hallucination | 大模型凭记忆编造未核实物理系数、单位或文献引用的高危失效模式 |
| 容差放宽作弊 | Tolerance Relaxation Hacking | 为让失败测试变绿而擅自调大数值误差阈值或跳过断言的违规行为，属于零容忍红线 |
| 确定性工具护栏 | Deterministic Tool Guardrails | 用 `ruff`、`mypy`、`pytest`、SHA-256 校验与 `verify_textbook.py` 等确定性程序锁死概率型模型的不确定输出 |
| 角色分离（实现者 vs. 审查者） | Separation of Duties (Implementer vs. Reviewer) | 禁止“同会话自证”，由独立上下文、只读权限的审查智能体按清单逐项核验改动 |
| 实证留痕 | Evidence-Backed Logging | 在 `tasks/todo.md` 与汇报中如实记录实际执行命令、真实通过/失败计数与未运行项，拒绝空泛评价 |
| 跨机交接闸门 | Cross-Machine Handoff Gate | 明确区分代码回归与因缺失本地大产物导致的预期差异，建立可验证的跨环境接管基线 |
| 沙箱边界 | Execution Sandbox Boundary | 限制命令执行对网络、文件系统与宿主机进程的越权访问，最小化高权限操作面 |
| 上下文漂移 | Context Drift | 长对话或多轮迭代中智能体遗忘早期科学边界或误将规划文档当作已实现代码的行为退化 |
| 契约反守护测试 | Contract Meta-Testing | 编写单元测试反向审计 CI 配置、门户 CSP 头部与错误码表，防止人工或智能体无意削弱防线 |
| 人类最终签署权 | Human Final Sign-Off Authority | 无论自动化测试与多智能体审查多完善，涉及物理公式变更、科学结论发布与实验准入的最终责任永远归属人类研究者 |

---

## D.2 精选原始参考文献

以下文献均经过核实，直接支撑本教材物理模型、原子数据库、仪器建模与数值算法章节（按学科主题分组，遵循标准学术著录格式）。

### 一、等离子体物理与碰撞–辐射光谱学

1. **Kunze, H.-J.** (2009). *Introduction to Plasma Spectroscopy*. Springer Series on Atomic, Optical, and Plasma Physics, Vol. 56. Berlin: Springer-Verlag. （本书核心参考教材：涵盖自发辐射、多普勒/自然/范德瓦尔斯展宽 §9.1–§9.2、Eq. 9.57–9.58、吸收系数 §3.3 与连续谱 §6.2 / Eq. 6.26）
2. **Lieberman, M. A., & Lichtenberg, A. J.** (2005). *Principles of Plasma Discharges and Materials Processing* (2nd ed.). Hoboken, NJ: John Wiley & Sons. （低温射频/直流/磁控溅射放电动力学、EEDF、鞘层 Bohm 判据与粒子平衡基础）
3. **Griem, H. R.** (1974). *Spectral Line Broadening by Plasmas*. Pure and Applied Physics, Vol. 39. New York: Academic Press. （等离子体中电子与离子斯塔克展宽的经典量子冲击与准静态理论）
4. **Konjević, N.** (1999). Plasma broadening and shifting of non-hydrogenic spectral lines: present status and applications. *Physics Reports*, 316(6), 339–401. （非氢类原子谱线范德瓦尔斯与斯塔克压致展宽综述）
5. **Konjević, N., Lesage, A., Fuhr, J. R., & Wiese, W. L.** (2002). Experimental Stark widths and shifts for spectral lines of neutral and ionized atoms (a critical review of selected data for the period 1989 through 2000). *Journal of Physical and Chemical Reference Data*, 31(3), 819–927. （Ar I / Ar II 实验斯塔克展宽参考评述）

### 二、辐射传输、光谱学基础与连续谱

6. **Rybicki, G. B., & Lightman, A. P.** (1979). *Radiative Processes in Astrophysics*. New York: John Wiley & Sons. （均匀介质辐射传输方程解析解 Chapter 1 与热韧致辐射 Eq. 5.14b）
7. **Thorne, A. P.** (1988). *Spectrophysics* (2nd ed.). London: Chapman and Hall. （原子发射/吸收系数、光学厚度、光谱仪色散与仪器线型基础）
8. **Biberman, L. M., & Norman, G. E.** (1967). Continuous spectra of atomic gases and plasma. *Soviet Physics Uspekhi*, 10(1), 52–90. （自由–束缚复合连续谱 $\xi_{\mathrm{fb}}$ 因子理论）
9. **Hofsaess, D.** (1978). Emission continua of rare gas plasmas. *Journal of Quantitative Spectroscopy and Radiative Transfer*, 19(3), 339–352. （惰性气体氩等离子体可见–近红外复合连续谱 $\xi$ 因子计算）
10. **Peck, E. R., & Reeder, K.** (1972). Dispersion of air. *Journal of the Optical Society of America*, 62(8), 958–962. （标准干空气 $15\,^\circ\mathrm{C}, 101325\ \mathrm{Pa}$ 在 $185\text{–}1700\ \mathrm{nm}$ 的折射率色散公式，NIST ASD 标准采用）

### 三、原子数据库、常数标准与仪器手册

11. **Kramida, A., Ralchenko, Yu., Reader, J., & NIST ASD Team** (2024). *NIST Atomic Spectra Database (ver. 5.12)*. National Institute of Standards and Technology, Gaithersburg, MD. Available at: https://physics.nist.gov/asd （Ar I / Ar II 能级、波长与爱因斯坦 $A_{ul}$ 系数公开数据源）
12. **Thompson, A., & Taylor, B. N.** (2008). *Guide for the Use of the International System of Units (SI)* (NIST Special Publication 811, 2008 Edition). National Institute of Standards and Technology. （第 10 章物理量符号与单位排印规范官方依据）
13. **Schwerdtfeger, P., & Nagle, J. K.** (2019). 2018 Table of static dipole polarizabilities of the neutral elements in the periodic table. *Molecular Physics*, 117(9–12), 1200–1225. （中性氩静态偶极极化率 $\alpha_{\mathrm{Ar}} = 1.6411\times 10^{-30}\ \mathrm{m^3}$ 参考值）
14. **LXCat Consortium — Puech Database & NGFSRDW Dataset**. *LXCat: Plasma Data Exchange Project*. Available at: https://www.lxcat.net （Ar I 基态电子碰撞截面与 4s–4p 逐级/混合截面来源；注意遵守原库非商用/禁止再分发许可）
15. **Stanford Research Systems (SRS)**. *Model SR430 Multichannel Scaler / Averager Operating Manual and Programming Reference*. Sunnyvale, CA: Stanford Research Systems. Available at: https://www.thinksrs.com/downloads/pdfs/manuals/SR430m.pdf （单色仪–PMT–SR430 时间分箱扫描与触发累积模型设备参考）

### 四、科学计算、数值线性代数与非线性反演

16. **Golub, G. H., & Van Loan, C. F.** (2013). *Matrix Computations* (4th ed.). Baltimore, MD: Johns Hopkins University Press. （奇异值分解、列主元 QR 分解、矩阵平衡缩放与病态线性系统误差分析）
17. **Nocedal, J., & Wright, S. J.** (2006). *Numerical Optimization* (2nd ed.). Springer Series in Operations Research and Financial Engineering. New York: Springer. （非线性最小二乘、信赖域反射法、有界优化与高斯–牛顿 Hessian 近似）
18. **Press, W. H., Teukolsky, S. A., Vetterling, W. T., & Flannery, B. P.** (2007). *Numerical Recipes: The Art of Scientific Computing* (3rd ed.). Cambridge: Cambridge University Press. （Gauss–Legendre 求积、奇异值诊断、置信区域与科学计算数值稳定性实践）
19. **Tarantola, A.** (2005). *Inverse Problem Theory and Methods for Model Parameter Estimation*. Philadelphia, PA: Society for Industrial and Applied Mathematics (SIAM). （贝叶斯反演、高斯先验 MAP 估计与后验协方差辨识理论）

---

> [← 附录 C：科研图稿排印规范](./appendix_c_scientific_figures_guide.md) · [返回总目录](./README.md)

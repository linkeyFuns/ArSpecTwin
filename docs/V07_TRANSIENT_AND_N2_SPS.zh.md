# ArSpecTwin V0.7-B / V0.7-C 交付：HiPIMS 瞬态 CR 与 N₂ 第二正系分子带闭环

开发基线为 PR #19 合并提交 `9adcb7c`（`main`），软件包正式版本元数据维持 `0.2.0`。
本阶段并行交付两项高优先级科研能力，静态包依赖保持 `123` 条（`480` 模块，0 禁止依赖边、0 新增包环），未改变任何既有五组历史正演、冻结 `contract_v2.py` 源码身份或真实实验门禁。
全部新增结果继续标注 `E2` / `E3` 与 `simulation_assumption_only=true`，`experimental_validation=false`。

## 1. V0.7-B：HiPIMS 刚性瞬态 CR 求解器与有限门控瞬态 SR430

沿 [HiPIMS 瞬态动力学预研](V06B_HIPIMS_TRANSIENT_PRESTUDY.zh.md) 第 3 节蓝图交付核心模块：

1. **驱动波形与速率矩阵分解**（`src/arspectwin/kinetics/transient_cr.py`）：
   - `TransientPlasmaDrive` 显式声明严格递增时间网格 $t$ （s）、 $T_e(t)$ （eV）、 $n_e(t)$ （ $\mathrm{m}^{-3}$ ）、闭合常数中性密度 $n_\mathrm{Ar}$ 与光程 $L$ ，禁止域外外推。
   - `build_maxwellian_transient_provider` 复用既有冻结 `assemble_temperature_node`，按显式辐射与电子碰撞过程组白名单在单位电子密度处无抵消分解 $\mathbf{M}(T_e, n_e) = \mathbf{M} _ \mathrm{rad} + n_e \mathbf{K}(T_e)$ ；相邻温度节点间的 Arrhenius（ $1 / T_e$ 对数线性）插值与对角重构严格保持 Metzler 非负非对角元与零列和守恒。
2. **刚性隐式 ODE 求解与硬门禁**（`solve_transient_cr`）：
   - 按 `TransientPlasmaDrive.time_s` 内部 $C^0$ 拐点显式分段调用 `scipy.integrate.solve_ivp(..., method="Radau" | "BDF")` 附精确解析 Jacobian $\mathbf{J}(t, \mathbf{n}) = \mathbf{M}(t)$ 与分段致密输出，防止自适应步长跳过短脉冲/延迟脉冲，并拒绝显式非刚性方法。
   - 求解后强制校应收敛性、有限性、粒子守恒 $\lvert \sum_i n_i(t_k) - n_\mathrm{Ar}\rvert / n_\mathrm{Ar} \le \mathrm{tol}$ 与非负性；提供 `compare_transient_against_qss` 逐点量化瞬态相对准稳态（QSS）的激发态滞后。
3. **有限门控瞬态 SR430 观测**（`src/arspectwin/simulate/transient_sr430.py`）：
   - `TransientSR430Acquisition` 与稳态 `SR430SceneAcquisition` 严格分离，输出标签 `observation_regime="transient_time_resolved_synthetic"`。
   - 复用 `atomic_cr_spectrum` 与 `predict_synthetic_sr430_counts` 计算逐上能级精确线性计数率基，再经 Gauss–Legendre 门控积分与可选 Gauss–Hermite 触发抖动卷积得到二维（波长设定点 × 时间箱）计数预测。
   - 在每个求积节点检查瞬时峰值总计数率 $R_\mathrm{signal}(t) + R_\mathrm{dark} \le R_{\max,\mathrm{linear}}$ ，防止脉冲尖峰隐藏在时间箱均值之下绕过 PMT / SR430 线性上限。
4. **验证结果（`tests/test_v07_transient_cr_and_sr430.py`）**：
   - 2 态与 15 态阶跃响应（`Radau` / `BDF`）与精确矩阵指数 $\exp(\mathbf{M} t)\,\mathbf{n} _ 0$ 逐点对账通过；
   - 15 态恒定驱动 $t \to \infty$ 收敛至既有稳态 `solve_population`（相对误差 $\le 10^{-8}$ ）；
   - 恒定稳态布居下 `observe_transient_sr430` 与稳态 `observe_scene(..., SR430SceneAcquisition)` 逐箱及总计数精确对账（相对误差 $\le 10^{-9}$ ）；
   - HiPIMS 脉冲驱动检出显著 QSS 激发态滞后（ $> 20\%$ ），验证触发延迟、抖动展宽、瞬时峰值超限拦截与越界门控拒绝。
5. **显式缺失物理声明**：`wall_diffusion_and_quenching`、`ar_i_ar_ii_ionization_recombination`、`sputtered_metal_target_cooling` 与 `gas_rarefaction_hydrodynamics` 均在输出契约显式列出，不以经验因子掩盖。

## 2. V0.7-C：N₂ 第二正系（SPS）数据核查与最小可验证闭环

### 2.1 公开数据、来源与许可核查

新增版本化只读分子谱表 `configs/models/n2_sps_v0_minimal_v0.1.0.yaml`，仅收录来自同行评审 NIST / JPCRD 公开文献的物理常数（不重新分发任何受限第三方数据库）：

| 参数类别 | 权威出处 | 核查与适用范围 |
|---|---|---|
| $^{14}\mathrm{N} _ 2$ 电子/振转常数（ $C^3\Pi_u, B^3\Pi_g$ ： $T_e, \omega_e, \omega_e x_e, B_e, \alpha_e, D_e$ ） | K. P. Huber & G. Herzberg (1979)，NIST Chemistry WebBook（`C7727379`） | 公共物理常数；用于计算 $G(v)$ 与 $F_v(N)$ 真空波数 |
| $v'=0 \to v'' \in \{0, 1, 2\}$ 振动带 Einstein $A_{v'v''}$ | F. R. Gilmore, R. R. Laher & P. J. Espy (1992), *J. Phys. Chem. Ref. Data* 21(5), 1005（DOI `10.1063/1.555910`） | $A_{0,0}=1.31 \times 10^7$ 、 $A_{0,1}=8.84 \times 10^6$ 、 $A_{0,2}=3.56 \times 10^6\,\mathrm{s}^{-1}$ ；未核验的 $v' \ge 1$ 带不编造、不入库 |
| 空气带头实测对照（337.13 / 357.69 / 380.49 nm） | A. Lofthus & P. H. Krupenie (1977), *J. Phys. Chem. Ref. Data* 6(1), 113（DOI `10.1063/1.555546`） | 仅作带头位置交叉核对 |
| Hund (b) 情况 $\Delta\Lambda=0, \Lambda=1$ Hönl–London 因子 | G. Herzberg (1950), *Spectra of Diatomic Molecules* Vol. I, p. 208 | 对全部 $N' \ge 1$ 严格满足 $\sum_{P,Q,R} S(N', N'') = 2N' + 1$ |

### 2.2 物理近似与适用边界

1. **Hund (b) 自旋求和近似**：忽略自旋–轨道三重态分裂（ $A \approx 39\,\mathrm{cm}^{-1}$ ， $F_1/F_2/F_3$ 支头）与 $\Lambda$ 双重分裂；预测 $P$ 支带头与实测 $P_1$ 空气带头偏差 $\lesssim 0.03\,\mathrm{nm}$ ，适用于中低分辨率 OES（ $\mathrm{FWHM} \gtrsim 0.1\,\mathrm{nm}$ ），不用于高分辨三重态精细结构拟合。
2. **同核 $^{14}\mathrm{N} _ 2$ 核自旋统计权重**：对同核 $^{14}\mathrm{N} _ 2$ （ $I=1$ ） $\Pi$ 态，每个转动能级 $N$ 同时包含对称（权重 6）与反对称（权重 3）两个 $\Lambda$ 双重分裂宇称分量，未分辨 $\Lambda$ 双重线时各 $N$ 享有统一核自旋总权重（区别于 $\Sigma$ 态 2:1 奇偶交替）。
3. **振动范围**：当前最小谱表仅注册 $v'=0$ 带系，因此可验证转动温度 $T_\mathrm{rot}$ 诊断，但**不约束振动温度 $T_\mathrm{vib}$**（待独立核验 $v' \ge 1$ 原始表后再扩展）。

### 2.3 实现与验证（`src/arspectwin/spectra/molecular_n2_sps.py`、`tests/test_v07_n2_sps_molecular_band.py`）

- 产出标准不可变 `SpectrumV2`（显式 `VACUUM` / `AIR` 介质与 Peck–Reeder 转换、`LEVEL_ENERGY_DIFFERENCE` 光子能量与积分守恒审计），零重复代码直接接入既有 `observe_exit_spectrum`（同时支持阵列与 SR430）及 V0.6 统一反演/可辨识性引擎。
- 实测验收通过：
  - $N' = 1 \dots 80$ 全部 Hönl–London 求和规则精确至 $10^{-14}$ ；
  - `(0,0)`、`(0,1)`、`(0,2)` 空气带头与 Lofthus & Krupenie (1977) 实测值偏差均 $< 0.03\,\mathrm{nm}$ ；
  - `VACUUM` $\leftrightarrow$ `AIR` 积分辐亮度守恒（相对差 $< 10^{-4}$ ）且通过双仪器观测；
  - 含噪合成 `(0,0)` 阵列谱从独立初值 $420\,\mathrm{K}$ 经 `solve_inference_problem` 恢复真值 $T_\mathrm{rot} = 650\,\mathrm{K}$ （误差 $< 3\%$ 且落在 $3.5\sigma_\mathrm{Fisher}$ 内），局部数据专用 Fisher 满秩 `2 / 2`。

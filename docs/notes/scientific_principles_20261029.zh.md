# ArSpecTwin 科学原理详解：从电子碰撞到光谱与反演

> **交付状态：待核查初稿。** 中文正文已形成；英文对应版、图示渲染及链接、公式与来源的最终核查尚未完成。现有 Mermaid 图可在支持该语法的阅读器中查看。恢复进度见 [检查点](../assets/scientific_principles_20261029/checkpoint.md)。

2026-10-29 · Asia/Shanghai · [English](../scientific_principles_20261029.en.md) · [阶段成果图册](project_stage_atlas_20261029.zh.md)

本册解释项目中每个主要物理关系为什么成立、怎样连接、何时失效。它不增加新物理过程，也不重复计算历史光谱。文中标明三种层次：**通用理论**是建立模型的物理依据；**教学简化**是为看清依赖关系而减少过程；**当前实现**则指代码真实采用的方程。三者不能混为同一模型。

## 目录与阅读路线

1. [为什么等离子体会发光，为什么光谱不是温度计](#p1)
2. [能级、统计权重、亚稳态和共振态](#p2)
3. [电子温度、分布与高能尾](#p3)
4. [截面怎样变成反应速率](#p4)
5. [退激发与详细平衡](#p5)
6. [布居方程、稳态和物理闭合](#p6)
7. [低密度极限、逐级激发与参数补偿](#p7)
8. [辐亮度、分支比与真实751线算例](#p8)
9. [光学薄、辐射俘获和β](#p9)
10. [本征线形、仪器和像素](#p10)
11. [噪声、曝光和统计评分](#p11)
12. [反演、可辨识性和不确定度](#p12)
13. [本项目到底能解释什么](#p13)
14. [自测与依据](#p14)

第一次读1–4、6、8、10，理解正演；第二次读5、7、9、11–12，理解近似与反演。数学中的能量E、Te默认以eV表示；qₑ=1.602176634×10⁻¹⁹ J/eV专指能量单位换算，避免与指数函数的底数混淆。

<a id="p1"></a>
## 1. 发光不是由一个“温度”直接决定

电子与氩碰撞，可以把氩从低能态激发到高能态；高能态随后辐射、碰撞退激发或转入其他态。仪器接到的是其中沿视线传播并进入探测系统的光子。因而预测需要依次回答：激发速率多大、激发态有多少、它通过哪条支路衰变、多少光到达哪些像素。

```mermaid
flowchart TB
  E["电子能量分布"] --> K["碰撞激发与退激发"]
  K --> N["各能级布居"] --> R["自发辐射与谱线面积"]
  R --> T["沿视线传播"] --> I["仪器展宽与像素积分"]
  I --> C["期望计数与噪声"]
```

图P1：正演因果链。当前代码指定电子分布和条件，求稳态布居，再计算薄光学发射与仪器；完整空间传播并未求解。

一条线变强，可能因为供体增多、碰撞系数增大、损失减小、光程增加、响应变高或曝光变长。只有把其他条件说明白，才能把强度变化解释为某一个参数变化。OES首先给出观测约束，再借模型推断，不能把一个峰值直接换算成Te。

<a id="p2"></a>
## 2. 能级与寿命：为什么少量激发态也重要

能级i的能量Eᵢ相对选定基态定义，统计权重gᵢ表示被合并到该能级中的简并子态数。当前原子记录以J给出g=2J+1；它不是人为调节强度的自由系数。[NIST跃迁与统计权重](https://physics.nist.gov/Pubs/AtSpec/node17.html)

当前15态为基态、4个4s态和10个4p态。Paschen标记1s5/1s4/1s3/1s2不是氢原子式轨道名。1s5和1s3为亚稳态，1s4和1s2为共振态；代码使用稳定ID而非只按名称连接表。

**亚稳态**的相关强电偶极返回受到限制，因而可能积累；这不表示永不衰变。输运、壁面、猝灭、弱辐射和电子碰撞都可能改变其实际寿命。**共振态**具有较强的允许返回支路，但光子重新吸收会影响净回落，当前用外给β作约化表示。

对上态u，若只考虑独立自发衰变：

$$\tau_{u,\mathrm{rad}}=\frac{1}{\sum_l A_{ul}},\qquad b_{ul}=\frac{A_{ul}}{\sum_j A_{uj}}.$$

τrad是辐射寿命，b是分支概率；单个A的倒数通常不是总寿命。碰撞存在时，还要把相应损失频率加进总衰减率。某条线A大，但nu很小，仍可能很弱。

<a id="p3"></a>
## 3. Te、气体温度与电子高能尾

把Te写成eV，是把kBTₑ作为能量尺度。它不是说所有电子都具有同一个能量。当前假定各向同性Maxwell速度分布，其能量概率密度为

$$P(E;T_e)=\frac{2}{\sqrt\pi}\frac{\sqrt E}{T_e^{3/2}}\exp(-E/T_e),\qquad \int_0^\infty P(E;T_e)dE=1.$$

P单位eV⁻¹；P(E)dE是处于一小段能量区间的概率。由该分布积分得到

$$\langle E\rangle=\frac32T_e.$$

Te=2.5 eV时平均能量为3.75 eV，但高于13 eV的电子仍有非零概率，因此能激发本地13.2730381 eV上态。判断实际贡献必须对σvP积分，不能把exp(−Eth/Te)单独当成完整尾概率或速率。

**电子温度Te、重粒子温度Tg、激发温度Texc是不同量。**Tg控制氩原子热运动；Texc描述某个上态集合的分布斜率；Te控制当前假设电子分布。非平衡体系中它们不必相等。仅有稳态也不保证相等。

真实低温放电的EEDF可能非Maxwell，随约化电场、组分和碰撞改变。BOLSIG+求电子Boltzmann方程是另一条求分布与速率的路径；当前配置节点并不运行它，不能从输入Te反推唯一E/N。[BOLSIG+官方说明](https://www.bolsig.laplace.univ-tlse.fr/)

<a id="p4"></a>
## 4. 从碰撞截面到布居变化率

### 4.1 σ、k、r、通量是四种量

截面σ(E)是有效碰撞面积，单位m²。相对速度近似电子速度时

$$v(E)=\sqrt{2q_eE/m_e},\qquad k_{ij}(T_e)=\int_{E_{\rm th}}^\infty\sigma_{ij}(E)v(E)P(E;T_e)dE.$$

将Maxwell分布代入，两个√E相乘：

$$k_{ij}=\frac{2}{\sqrt\pi}\sqrt{\frac{2q_e}{m_e}}T_e^{-3/2}\int_{E_{\rm th}}^\infty\sigma_{ij}(E)E\exp(-E/T_e)dE.$$

σvP dE量纲为m³/s，所以k是二体速率系数。乘电子密度得到一个靶原子的跃迁频率，再乘供体密度得到体积反应率：

$$r_{ij}=n_ek_{ij},\qquad \Phi_{ij}=n_i r_{ij}=n_i n_e k_{ij}.$$

| 量 | 单位 | 含义 |
|---|---|---|
| σ | m² | 对给定能量的碰撞作用面积 |
| k | m³/s | 对电子分布平均后的二体系数 |
| r | s⁻¹ | 每个供体的跃迁频率 |
| Φ | m⁻³/s | 每体积每时间转移多少粒子 |

例如k=10⁻¹⁴ m³/s、ne=10¹⁶ m⁻³时，r=100 s⁻¹；若ni=10¹² m⁻³，Φ=10¹⁴ m⁻³/s。这是量纲教学例，不是新测得的氩过程。代码中的RateProcess已保存r，不能再重复乘ne。

### 4.2 为什么低能区和数据缺口重要

基态激发要跨过较高能隙；已处于4s的原子到4p只需较小能量，因此逐级激发可能利用更常见的低能电子。但4s供体远少于基态，最终大小取决于nₛkₛᵤ，不只取决于阈值或k。

当前代码对有覆盖的σ(E)分段积分。`zero_onset`在阈值插入0；`clipped_table`保留表的阈值插值。缺失阈值区间时两者都不允许凭空补齐。高能未覆盖概率小，也不自动界定σ可能较大的漏失速率。

```mermaid
flowchart TB
  A["截面与阈值身份"] --> B["有覆盖能量段的 sigma v P"]
  B --> C["平均系数 k"] --> D["乘 ne 得 r"]
  D --> E["乘供体布居得到真实入流"]
  U["未覆盖区间"] -.-> X["总率未知；不能填零代替"]
```

图P2：系数与通量。对应 [electron_average.py](../../src/arspectwin/kinetics/electron_average.py)、[ngfsrdw_stepwise.py](../../src/arspectwin/kinetics/ngfsrdw_stepwise.py)。

<a id="p5"></a>
## 5. 详细平衡为何给出逆向速率，却不使CR成为LTE

在Maxwell电子与相应微观可逆关系下，一对碰撞的热平衡比值可写为

$$\frac{n_j^{\rm eq}}{n_i^{\rm eq}}=\frac{g_j}{g_i}\exp[-(E_j-E_i)/T_e],\qquad n_i^{\rm eq}k_{ij}=n_j^{\rm eq}k_{ji}.$$

消去平衡布居得到

$$k_{ji}=k_{ij}\frac{g_i}{g_j}\exp[(E_j-E_i)/T_e].$$

这里eq只用于推导碰撞对之间的系数关系，不表示当前CR实际布居已经达到该比值。CR同时包含光子逸出、不同碰撞路径和外给参数，最终布居由所有过程平衡决定。若电子非Maxwell，不能继续无条件套这条温度关系。[代码对应](../../src/arspectwin/kinetics/maxwellian_network.py)

NIST的Saha–Boltzmann光谱模型明确依赖LTE近似；本项目约化CR不计算Saha电离平衡，也不因使用Boltzmann指数就成为LTE模型。[NIST LIBS适用说明](https://physics.nist.gov/PhysRefData/ASD/LIBS/libs-form.html)

<a id="p6"></a>
## 6. 布居是全部输入与损失的竞争结果

### 6.1 一般方程与列矩阵约定

对状态i，把来自其他态的入流减去离开它的出流：

$$\frac{dn_i}{dt}=\sum_{j\ne i}n_jr_{ji}-n_i\sum_{j\ne i}r_{ij}+s_i-L_i n_i.$$

s为外部体积源，L为未返回状态集合的损失。当前代表链为闭合中性15态、零外部源，电子密度与分布是外给驱动参数：

$$\dot{\boldsymbol n}=M\boldsymbol n,\qquad M_{ji}\mathrel{+}=r_{ij},\quad M_{ii}\mathrel{-}=r_{ij}.$$

每个过程在供体列一减一加，所以闭合网络列和为零、总中性模型粒子数守恒。这个守恒不等于已经求出了电子能量守恒、电荷平衡或放电功率平衡。

### 6.2 稳态为什么还要一个归一化约束

$$M\boldsymbol f=0,\qquad \sum_i f_i=1,\qquad n_i=n_{\rm Ar}f_i.$$

齐次方程允许整体缩放，需要指定总量；当前先解分数f，后用外给nAr缩放。一般可达且适当闭合的网络可有唯一归一化稳态；代码实际检查秩N−1，而不是仅凭“过程多”推断唯一。[求解器](../../src/arspectwin/kinetics/system.py)

教学两态系统的矩阵与解为

$$M=\begin{pmatrix}-a&b\\a&-b\end{pmatrix},\qquad (f_0,f_1)=\left(\frac b{a+b},\frac a{a+b}\right).$$

取a=2、b=3 s⁻¹，得(0.6,0.4)。两率同时乘c，稳态不变，但趋稳速率a+b改变。这说明稳态数据可能只限制比值；本例不证明真实139过程具有相同精确不变性。

```mermaid
flowchart LR
  A["状态0：f0"] -->|"a"| B["状态1：f1"]
  B -->|"b"| A
  A --- N["总和归一化"]
```

图P3：教学模型。稳态是宏观布居不再变化，热平衡还要求相应能量、辐射与粒子过程满足更强条件；两者不能互换。

<a id="p7"></a>
## 7. 从简化极限理解ne、4s供体与β补偿

### 7.1 低密度、辐射损失主导的上态

若只保留基态激发和上态辐射，且ng近似固定：

$$0\approx n_gn_ek_{gu}-n_uA_{u,\rm tot},\qquad n_u\approx\frac{n_gn_ek_{gu}}{A_{u,\rm tot}}.$$

因此该极限下发射近似正比ne。加入碰撞损失后，分母出现ne kdown等项，关系不再简单线性。写下这个近似必须同时说明忽略了逐级、混合、俘获和其他损失；不能把它当成当前每一条线的完整解。

### 7.2 一个共振供体的教学稳态

令s为共振4s供体，简化其生产和损失：

$$n_s\approx\frac{n_gn_ek_{gs}}{\beta A_s+n_ek_{su}+Q_s},\qquad n_u\approx\frac{n_e(n_gk_{gu}+n_sk_{su})}{A_{u,\rm tot}}.$$

Qs代表这里省略但明示的一阶损失（s⁻¹），不是项目新填入的实际率。若Qs可忽略，并且ne与β一起乘c，则第一式分子分母同时乘c，ns近似不变；第二式若辐射仍主导，nu近似乘c。于是总亮度变化而归一化谱形可很接近。

这解释了一种补偿机制，但真实网络还有退激发、混合、固定辐射以及基态分数变化，必须由实际CR确认。项目联合例总信号比1.999587693、归一化形状差0.00687450%，与这种近似图像相容，不能反推它在全域精确成立。

```mermaid
flowchart TB
  A["ne改变：多种电子过程同时改变"] --> C["共同重排4s与4p布居"]
  B["beta改变：共振净返回改变"] --> C
  C --> D["亮度与谱形的不同响应"]
  D --> E["归一化后可能移除区分信息"]
```

图P4：耦合机制示意，箭头不规定所有谱线的变化正负号。

<a id="p8"></a>
## 8. 从每秒衰变次数到辐亮度

上态密度nu乘A得到每体积每秒的该支路光子数；乘光子能量得到功率，假定各向同性再除4π。沿均匀长度L积分：

$$j_{ul}=\frac{n_uA_{ul}\Delta E_{ul}}{4\pi},\qquad I_{ul}=j_{ul}L=\frac{n_{\rm Ar}Lf_uA_{ul}\Delta E_{ul}}{4\pi}.$$

j单位W m⁻³ sr⁻¹，I单位W m⁻² sr⁻¹。公式的均匀、光学薄和各向同性假设需要独立判断；不是仅用A表便得到强度。[NIST发射关系](https://physics.nist.gov/Pubs/AtSpec/node17.html)

### 8.1 实际751.4652 nm支路

当前保存的联合工况：Te=2.5 eV、ne=2×10¹⁶ m⁻³、β=(0.02,0.2)、zero_onset。该线的上/下能量为13.2730381/11.62359272 eV，A=4×10⁷ s⁻¹，fu=1.7529608672030576×10⁻⁹。nAr=10²¹ m⁻³、L=0.01 m，所以

$$N_u=n_{\rm Ar}Lf_u=1.7529608672030576\times10^{10}\ \mathrm{m}^{-2},\qquad \Delta E=1.64944538q_e.$$

代入得到I=0.014745879511018165 W m⁻² sr⁻¹，与保存CSV一致。这是已保存值的代数核对，不是本次新求布居。[原始结果](../../reports/m2_joint_condition_20261028_v0.1.1/joint/lines.csv)

该上态的已建模入流约98.71455%来自基态；1s2供体虽有825.4971 s⁻¹的过程率，分数只有约9.7509×10⁻⁹，入流贡献约0.01148%。这再次说明r本身不能代替r f。未接入的1s4逐级通道仍未知，不能把“已建模占比”误称物理完整占比。

### 8.2 线比为何有时有用、有时没有独立信息

同一上态两支路在相同视线、薄光学且响应已校正时

$$\frac{I_{ul_1}}{I_{ul_2}}=\frac{A_{ul_1}\Delta E_{ul_1}}{A_{ul_2}\Delta E_{ul_2}}.$$

fu消去了，故这两线不是两个独立上态布居测量；可用于分支与响应一致性检查。不同上态的线比保留布居比，但它同时受Te、ne、供体、β和仪器影响，不是天然单参数温度计。

M1的Boltzmann图关系仅在所假定分配下成立：

$$\ln\frac{I_{ul}\lambda_{\rm vac}}{A_{ul}g_u}=C-\frac{E_u}{\Theta_{\rm exc}}.$$

该式不能直接套给非Boltzmann的CR布居。空气线中心用于作图，光子能量在当前M2用能级差计算；空气和真空波长不能无条件混用。

<a id="p9"></a>
## 9. 光学薄与β：当前模型做了哪一部分

更一般的一维辐射传输写为

$$\frac{dI_\lambda}{ds}=j_\lambda-\alpha_\lambda I_\lambda,\qquad \tau_\lambda=\int\alpha_\lambda ds.$$

若τ≪1且入射背景可忽略，可近似直接积j。均匀常系数且α>0的教学解为

$$I_\lambda(L)=I_\lambda(0)e^{-\tau_\lambda}+\frac{j_\lambda}{\alpha_\lambda}(1-e^{-\tau_\lambda}).$$

τ增大时，自吸收会破坏强度与柱密度简单线性。该传输解用于解释近似，**项目没有求α或此空间方程**。

共振光子若被再次吸收，会把另一个原子重新激发，因此自发一次不一定对应一次净激发损失。逃逸因子方法把某些净损失约写成βA；当前只对两个共振返回使用外给β。它不是给所有光学支路再乘同一β，也不从容器尺寸自动求β，更不等于完整俘获模型。

β=0是直接节点允许的数学边界；不表示真实系统没有其他损失。若省略的壁面或猝灭在该条件重要，较小残差也不能弥补物理缺项。

<a id="p10"></a>
## 10. 线宽、仪器展宽与像素积分

整线强度给面积，本征线形把面积分配到波长：

$$I_\lambda(\lambda)=\sum_{ul}I_{ul}V(\lambda-\lambda_{ul};\sigma,\gamma),\qquad \int Vd\lambda=1.$$

Gaussian标准差σ与Lorentz半宽γ不是同一宽度。Voigt为二者卷积；其数学定义见[SciPy](https://docs.scipy.org/doc/scipy/reference/generated/scipy.special.voigt_profile.html)。发射原子热运动在适当条件下给Gaussian Doppler展宽，但当前输入σ并未由Tg计算；压力、自然和Stark贡献也不能仅凭一个Lorentz参数自行分解。[NIST线形背景](https://physics.nist.gov/Pubs/AtSpec/node20.html)

在只有原子热运动的Gaussian教学极限：

$$\sigma_\lambda=\frac{\lambda_0}{c}\sqrt{\frac{k_BT_g}{m_{\rm Ar}}},\qquad \mathrm{FWHM}=2\sqrt{2\ln2}\,\sigma_\lambda.$$

这里Tg为K，mAr为kg；不能把电子Te代入。两个独立Gaussian卷积满足方差相加；在无限连续网格且无其他展宽时：

$$\sigma_{\rm obs}^2=\sigma_{\rm int}^2+\sigma_{\rm inst}^2.$$

这也造成双宽度退化：只测到一个总宽度，未必能分开两项。当前本征σ=0.02nm对应FWHM≈0.0470964nm；仪器FWHM=0.1nm，理想合成FWHM≈0.1105354nm，像素宽≈0.05493164nm。有限网格与像素积分会进一步影响观测，不能只用上述平方和倒算气温。

测量层的线性期望为

$$\mu_p=tC\int_{\lambda_{p,-}}^{\lambda_{p,+}}\int K(\lambda\mid\lambda')R(\lambda')I_\lambda(\lambda')d\lambda' d\lambda+tD_p.$$

当前先乘响应R再作用ILSF核K，随后按像素边界积分；不是取像素中心强度。Iλ内部按每m，按每nm显示时纵轴须乘10⁻⁹。C是有效收光/转换系数，当前不是已测绝对效率。

```mermaid
flowchart TB
  A["整线面积"] --> B["本征线形"] --> C["响应R"]
  C --> D["仪器核K"] --> E["像素边界积分"]
  E --> F["曝光 / 换算 / 暗信号"]
```

图P5：物理展宽与测量展宽分层。有限源窗和仪器核支持范围可能损失能量，代码不应在边缘偷偷重新归一化掩盖它。

<a id="p11"></a>
## 11. 噪声与曝光：为什么长曝光不总是更好

教学探测模型可写为

$$Y_p\sim\mathrm{Poisson}(\mu_p),\qquad C_p=Y_p+\epsilon_p,\quad \epsilon_p\sim\mathcal N(0,\sigma_{\rm read}^2).$$

两噪声独立且在线性区时，计数方差约μ+σread²。若信号率s、暗率d，则背景已知时一种简化SNR为

$$\mathrm{SNR}(t)\approx\frac{st}{\sqrt{(s+d)t+\sigma_{\rm read}^2}}.$$

散粒噪声主导时约随√t改善，读出主导时约随t改善；暗场估计若也有不确定度，还要计入相应方差。达到饱和后不能靠增加曝光恢复被截掉的强度，长短曝光可能需要联合考虑掩码。

这只是说明统计角色的近似式。实际量化、非线性、宇宙线与坏像素另有代码路径；保存的`expected_linear_counts`不是一次随机读数。当前配置式直接节点不传rng，因此本次引用的联合谱无新噪声抽样。

<a id="p12"></a>
## 12. 从正演到反演：为什么低误差不保证真参数

### 12.1 目标函数表达你决定保留的信息

令y为扣暗观测、x(θ)为模型信号。未加权SSE及固定方差WLS为

$$S(\theta,a)=\sum_p[y_p-a x_p(\theta)]^2,\qquad S_W=\sum_p\frac{[y_p-a x_p(\theta)]^2}{v_p}.$$

方差v是你采用的统计近似的一部分。WLS不自动成为低计数Poisson精确似然。若亮度未知且无上限，固定θ时

$$a_* =\max\left(0,\frac{x^TWy}{x^TWx}\right),\qquad W=\mathrm{diag}(1/v_p).$$

当前局部精修还限制探测器headroom，因此可能截断这个a。暗信号不应随a一起缩放；总和归一化也不等于最小二乘消亮度。

### 12.2 参数敏感，不代表能独立识别

局部小变化满足

$$\delta\boldsymbol\mu\approx J\delta\boldsymbol\theta,\qquad J_{pi}=\frac{\partial\mu_p}{\partial\theta_i},\qquad W^{1/2}J=U\Sigma V^T.$$

若某些列近共线，多参数变化可以相互补偿；小奇异值对应在该坐标尺度和权重下难以观测的组合。改变参数单位或用log参数会改变奇异值尺度，因此要明示参数化，不能只报一个很大条件数。

当自由亮度存在时，沿模板方向的变化可以被a吸收。未加权局部投影为

$$P_\perp=I-\frac{xx^T}{x^Tx}.$$

Px=0，所以主要只改变幅度的参数方向在消去亮度后信息减少。这是数学机制解释，不是证明本项目所有参数处处不可辨识。

```mermaid
flowchart TB
  A["参数变化"] --> B["谱变了：敏感性"]
  B --> C{"能否被其他参数或亮度抵消？"}
  C -->|"可能"| D["联合参数难区分"]
  C -->|"不能直接抵消"| E["仍需比较噪声与范围"]
  E --> F["条件可恢复性与独立验证"]
```

图P6：敏感性、可辨识性与准确性。合成模型能找回自身参数，不足以证明真实观测上的准确性。

### 12.3 剖面、边界与不确定度

固定一个θi并最小化其余参数得到剖面：

$$S_i(z)=\min_{\theta:\theta_i=z}S(\theta),\qquad \Delta S_i(z)=S_i(z)-\min_{z'}S_i(z').$$

实际有限起点只能得到采样局部剖面，不能默认上式全局最小已找到。贴边解可能是噪声、误设、约束或退化的结果；不是物理参数真实等于边界的证明。项目40个含噪选择中31个贴边正说明需要读原始评分和补偿。

只有统计模型、局部线性、可逆信息矩阵等条件合适时，才可能把类似(JᵀWJ)⁻¹用于局部协方差近似；它不能自动转成当前非线性、有限政策/边界模型的置信区间。ΔSSE也没有通用的、未经论证即可采用的置信阈值。

<a id="p13"></a>
## 13. 把科学原理落回项目

| 原理 | 当前实际采用 | 不能越过的边界 |
|---|---|---|
| 电子能量分布 | 指定Maxwell Te | 非自洽EEDF/E/N |
| 电子碰撞 | 14基态、34逐级、6混合上行及逆向 | 未覆盖通道保持未知 |
| 布居 | 15态139过程闭合中性稳态 | 无完整离子/壁面/时空闭合 |
| 辐射 | 29光学支路、ΔE光子能量 | 不是完整全波段或吸收模型 |
| 共振返回 | 两外给βA | 不解全部辐射输运 |
| 本征宽度 | 指定Gaussian/Lorentz参数 | 不自动推Tg、压力或Stark ne |
| 测量 | 响应、ILSF、像素及计数 | 当前参数为假设，非设备认证 |
| 推断 | 有限库、局部精修、剖面和对照 | 无普遍唯一性或实测精度保证 |

一个结果若拟合不好，先问误差在哪一层：源数据/能量约定、过程缺项、分布假设、布居闭合、辐射传播、仪器标定还是统计模型。优化器只能在给定模型内找参数，不能靠更长训练修复缺失物理。

<a id="p14"></a>
## 14. 自测、实现定位与检查记录

试用自己的话解释：为什么Te<激发阈值仍可有发射？为何一个大k过程通量可能小？为何详细平衡逆率不等于整个CR热平衡？为何同上态两线不提供两个独立布居？为何自由亮度会损失信息？为何β和光学薄假设要分开？

最短代码阅读：[速率平均](../../src/arspectwin/kinetics/electron_average.py) → [组网](../../src/arspectwin/kinetics/temperature_node.py) → [求解](../../src/arspectwin/kinetics/system.py) → [布居到谱](../../src/arspectwin/simulate/m2_population_spectrum.py) → [仪器](../../src/arspectwin/instrument/general.py) → [局部精修](../../src/arspectwin/infer/m2_continuous_refinement.py)。

资料核对日期为2026-10-29。外部链接用于支持相应定义与适用条件；Maxwell积分重排、两态解、简化补偿、投影与量纲步骤是本文明示推导，不声称来自某论文的原文。751线与联合指标依据已保存结果，不新增求解。本册的公式/链接/图示/数值与文件保护检查见[交付记录](../assets/scientific_principles_20261029/checks.json)，本轮未运行pytest、全库、CI、平台或新物理计算。

解释图独立SVG：[P1](../assets/scientific_principles_20261029/diagram-zh-01.svg)、[P2](../assets/scientific_principles_20261029/diagram-zh-02.svg)、[P3](../assets/scientific_principles_20261029/diagram-zh-03.svg)、[P4](../assets/scientific_principles_20261029/diagram-zh-04.svg)、[P5](../assets/scientific_principles_20261029/diagram-zh-05.svg)、[P6](../assets/scientific_principles_20261029/diagram-zh-06.svg)。

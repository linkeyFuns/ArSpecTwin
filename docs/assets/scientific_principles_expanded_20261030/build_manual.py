"""Build a new bilingual learning edition; never modify the earlier draft."""
from pathlib import Path
import re
import json

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
old = (ROOT / 'docs/scientific_principles_20261029.zh.md').read_text(encoding='utf-8')
parts = re.split(r'<a id="p\d+"></a>\s*', old)[1:]
assert len(parts) == 14

# Equations are inherited byte-for-byte; English prose explains them in the same order.
english = [
'''## 1. Emission is a chain of physical causes

Electron collisions can promote Ar into excited states. Each excited atom then competes between radiative decay, collisional de-excitation and transfer into other states. A detector receives only the radiation that propagates into its collection system. Prediction therefore requires an excitation rate, a population balance, a branching calculation and a measurement model.

One brighter peak can mean more donors, faster collisions, weaker losses, a longer emitting column, a different response or a longer exposure. OES supplies constraints on a model; a peak height by itself is not an electron thermometer. The current chain specifies the electron distribution and solves a steady neutral network, followed by optically thin emission and an instrument model. It does not solve spatial radiation transport.
''',
'''## 2. Levels, degeneracy, metastables and resonance states

Level energy is measured relative to a declared ground state. Statistical weight counts the degenerate substates represented by a level; the atomic records use g = 2J + 1. It is not an adjustable brightness factor. [NIST transition definitions](https://physics.nist.gov/Pubs/AtSpec/node17.html)

The present network has 15 states: the ground state, four 4s states and ten 4p states. Paschen labels 1s5, 1s4, 1s3 and 1s2 are not hydrogenic orbital names. The first and third are metastables; the other two have resonance returns. Stable IDs connect tables, rather than names alone. Suppression of a strong electric-dipole return permits accumulation but does not imply an infinite lifetime: walls, transport, quenching, weak radiation and electron collisions can matter.

For independent spontaneous decays from an upper level:

<EQ>

The total radiative lifetime depends on the sum of all included branches. The inverse of one branch probability is generally not that lifetime. Collisional loss frequencies must be added when relevant. A large A does not produce a bright line if its upper population is tiny.
''',
'''## 3. Electron temperature and the energetic tail

Writing electron temperature in eV means using the energy scale kBT, not assigning the same energy to every electron. The assumed isotropic Maxwell distribution has the following normalized energy probability density:

<EQ>

Its units are eV⁻¹; multiplying by an energy interval gives a probability. Integration gives:

<EQ>

At 2.5 eV the mean energy is 3.75 eV, yet a nonzero tail reaches above the 13.2730381 eV upper level. The rate depends on the complete cross-section–speed–probability integral. A single Boltzmann exponential is neither the full tail probability nor the collision rate.

Electron temperature, heavy-particle temperature and excitation temperature describe different distributions. They need not coincide in a non-equilibrium discharge. Steady populations do not imply thermal equilibrium. An actual EEDF may be non-Maxwellian and depend on field, mixture and collisions. BOLSIG+ solves an electron Boltzmann problem under its stated assumptions; this project does not run it at these prescribed-temperature nodes and cannot infer a unique E/N from the input temperature. [Official BOLSIG+ description](https://www.bolsig.laplace.univ-tlse.fr/)
''',
'''## 4. Cross section, rate coefficient, frequency and population flow

A cross section is an effective collision area, in m². Neglecting target thermal speed relative to electron speed gives:

<EQ>

Substitution of the Maxwell probability density combines the two square-root energy factors:

<EQ>

The integral has units m³/s. Multiplication by electron density gives the frequency for one donor; multiplication by donor density gives the volumetric transfer rate:

<EQ>

| Quantity | Units | Interpretation |
|---|---|---|
| Cross section σ | m² | Collision area at a specified energy |
| Coefficient k | m³/s | Two-body coefficient averaged over the EEDF |
| Frequency r | s⁻¹ | Transition frequency per donor |
| Flow Φ | m⁻³/s | Particles transferred per volume and time |

A teaching example with k = 10⁻¹⁴ m³/s and electron density 10¹⁶ m⁻³ gives r = 100 s⁻¹; donor density 10¹² m⁻³ then gives Φ = 10¹⁴ m⁻³/s. These are illustrative values, not new Ar measurements. RateProcess already stores the frequency: multiplying it by electron density again is incorrect.

Stepwise 4s-to-4p excitation has a smaller energy gap than ground excitation, but fewer donors. Its contribution depends on donor population times coefficient. Supported tabulations are integrated piecewise. The zero_onset policy inserts zero at threshold; clipped_table retains the table-interpolated threshold value. Neither repairs a missing threshold interval. Small uncovered probability does not bound the uncovered rate without controlling the cross section there. [Average implementation](../src/arspectwin/kinetics/electron_average.py), [stepwise implementation](../src/arspectwin/kinetics/ngfsrdw_stepwise.py).
''',
'''## 5. Detailed balance does not turn CR into LTE

For Maxwell electrons and the corresponding microscopic reversibility relation, an equilibrium population ratio and a balanced collision pair satisfy:

<EQ>

Eliminating the equilibrium populations gives the inverse coefficient:

<EQ>

The equilibrium superscript is used to derive the paired coefficients. It does not assert that the actual CR solution has the equilibrium ratio. Photon escape and competing channels determine the full steady populations. The temperature relation cannot be applied without qualification to a non-Maxwellian electron distribution. [Implementation](../src/arspectwin/kinetics/maxwellian_network.py)

The NIST Saha–Boltzmann spectrum explicitly assumes LTE. The reduced neutral CR model does not solve Saha ionization balance; using an exponential in one coefficient relation does not make it an LTE model. [NIST LIBS assumptions](https://physics.nist.gov/PhysRefData/ASD/LIBS/libs-form.html)
''',
'''## 6. Population balance, conservation and closure

For each state, incoming transfers minus outgoing transfers give:

<EQ>

Here the source is external production per volume and time, and L is a first-order loss outside the retained state set. The representative calculation uses a closed 15-state neutral network, zero external sources and externally supplied electron conditions:

<EQ>

Each process subtracts from its donor column and adds to the receiver row. Zero column sums express conservation of modeled neutral particles. They do not establish charge balance, electron-energy balance or discharge-power closure.

The homogeneous steady system needs normalization to fix the arbitrary scale:

<EQ>

The solver checks rank N−1 and obtains fractions, then the prescribed total Ar density scales them. Network size alone does not prove a unique normalized steady solution. [Population solver](../src/arspectwin/kinetics/system.py)

A teaching two-state example is:

<EQ>

For rates a = 2 and b = 3 s⁻¹, the fractions are 0.6 and 0.4. Multiplying both rates by the same positive factor changes relaxation time but not the steady ratio. This exact property of two states does not prove the same invariance for the real 139-process network. Steady state means time-independent macroscopic populations, not thermal equilibrium.
''',
'''## 7. Low-density limits and density–escape compensation

Retaining only ground excitation and radiative upper-state losses, with approximately fixed ground density, gives:

<EQ>

Emission is approximately proportional to electron density in this limit. Collisional losses add density-dependent terms to the denominator. Stepwise excitation, mixing, trapping and other losses invalidate an unqualified linear rule.

For one resonance-state donor s, a teaching reduction gives:

<EQ>

Q denotes an explicitly omitted first-order loss, not a newly assigned physical rate. When it is negligible, jointly scaling electron density and escape factor by the same factor approximately leaves the donor population fixed. If upper-state loss remains radiative, the upper population scales with that factor. Brightness can therefore change strongly while normalized shape changes little.

The real network also has inverse collisions, mixing, fixed radiative rates and a changing ground fraction. Its saved joint example has signal ratio 1.999587693 and sum-normalized shape difference 0.00687450%. This is compatible with the teaching mechanism; it does not establish exact compensation throughout parameter space.
''',
'''## 8. From decay events to radiance: the saved 751.4652 nm branch

Upper density times A gives branch photons per volume and time. Multiplying by photon energy and dividing by 4π for isotropic emission, then integrating a homogeneous path, gives:

<EQ>

The volume emission coefficient has units W m⁻³ sr⁻¹ and integrated radiance W m⁻² sr⁻¹. Homogeneity, optical thinness and isotropy require independent justification. [NIST emission relation](https://physics.nist.gov/Pubs/AtSpec/node17.html)

The saved joint condition has electron temperature 2.5 eV, electron density 2 × 10¹⁶ m⁻³, escape factors (0.02, 0.2), and zero_onset. The upper/lower energies are 13.2730381/11.62359272 eV, A = 4 × 10⁷ s⁻¹, upper fraction 1.7529608672030576 × 10⁻⁹, total Ar density 10²¹ m⁻³ and path 0.01 m:

<EQ>

Substitution gives 0.014745879511018165 W m⁻² sr⁻¹, matching the [saved CSV](../reports/m2_joint_condition_20261028_v0.1.1/joint/lines.csv). This is an algebraic reconstruction of existing populations, not a new solve. Approximately 98.71455% of modeled upper-state inflow comes from the ground state. The 1s2 donor has frequency 825.4971 s⁻¹ but fraction only about 9.7509 × 10⁻⁹, contributing about 0.01148%. The absent 1s4 stepwise channel remains unknown: modeled shares are not complete physical shares.

For two branches sharing an upper state, optically thin emission and corrected instrumental response give:

<EQ>

The population cancels. These are not two independent upper-population measurements, although they can check branching or response consistency. Different upper states retain population information but also depend on density, donor states and escape factors.

The M1 Boltzmann-plot relation is conditional on its assumed population law:

<EQ>

It cannot be applied automatically to non-Boltzmann CR populations. Current M2 uses level-energy differences for photon energies and air wavelengths for display. Air and vacuum coordinates must not be silently interchanged.
''',
'''## 9. Optical thinness, trapping and prescribed escape factors

A general one-dimensional transfer equation and optical depth are:

<EQ>

With small optical depth and negligible incident background, intensity approaches the path integral of emissivity. For homogeneous positive absorption the teaching solution is:

<EQ>

Increasing absorption breaks simple linearity between intensity and column density. This equation explains the approximation; the project does not calculate absorption or solve spatial transfer.

Reabsorption of a resonance photon can re-excite another atom. One spontaneous event is then not necessarily one net excitation loss. An escape factor approximates selected net losses by βA. Current code prescribes two resonance-return factors; it neither applies the same factor to every optical branch nor derives it from vessel geometry. The allowed mathematical boundary β = 0 does not mean the physical discharge has no other loss mechanism.
''',
'''## 10. Intrinsic shape, instrument broadening and pixel integration

A normalized line profile distributes each integrated radiance over wavelength:

<EQ>

Gaussian standard deviation and Lorentzian half-width are different quantities. A Voigt function convolves those distributions. [SciPy definition](https://docs.scipy.org/doc/scipy/reference/generated/scipy.special.voigt_profile.html). Doppler broadening can be Gaussian for thermal emitting atoms; the current width is prescribed rather than calculated from gas temperature. One Lorentz parameter does not separately identify natural, pressure and Stark contributions. [NIST line shapes](https://physics.nist.gov/Pubs/AtSpec/node20.html)

In the teaching limit of thermal atomic motion alone:

<EQ>

Gas temperature is in K and atomic mass in kg. Substituting electron temperature is incorrect. Two independent Gaussian convolutions add variances on an unbounded continuous coordinate:

<EQ>

Consequently one observed width need not identify both intrinsic and instrument widths. Current intrinsic standard deviation 0.02 nm gives FWHM about 0.0470964 nm; instrument FWHM 0.1 nm gives ideal total 0.1105354 nm. Pixel width is about 0.05493164 nm, so integration matters.

The linear expected measurement is:

<EQ>

Response is applied on the source coordinate, followed by the instrument kernel and integration over pixel boundaries. C is an effective collection/conversion coefficient, not measured absolute efficiency. Spectral density per metre must be multiplied by 10⁻⁹ when displayed per nanometre. Finite windows can lose area; silently renormalizing edge losses would conceal a real modeling effect. A wavelength-dependent response and kernel do not generally commute.
''',
'''## 11. Exposure and the statistical meaning of noise

A teaching linear detector model is:

<EQ>

Independent shot and read noise give variance approximately equal to mean counts plus read-noise variance. With known background, signal rate s and dark rate d give the approximate signal-to-noise ratio:

<EQ>

It improves approximately with square-root exposure in a shot-dominated regime and linearly in a read-dominated regime. An estimated dark frame adds its own uncertainty. Saturation removes information that longer exposure cannot restore; multiple exposures may need masks.

These equations explain roles, not every electronics option. Quantization, nonlinearity, cosmic rays and bad pixels have separate paths. The saved expected_linear_counts array is an expectation, not a stochastic observation. The configured joint calculation does not pass a random generator and therefore contains no new noise realization.
''',
'''## 12. Inversion, information loss and identifiability

For dark-subtracted observation y, modeled signal x and an optional global scale, unweighted and fixed-variance objectives are:

<EQ>

The adopted variances are part of the statistical approximation. Weighted least squares is not automatically an exact low-count Poisson likelihood. For fixed physical parameters and an unconstrained upper scale:

<EQ>

The local refinement also caps scale using detector headroom, so that optimum can be truncated. Dark counts must not be rescaled with the source. Sum normalization is a different operation from least-squares profiling of brightness.

For small local parameter changes:

<EQ>

Near-collinear Jacobian columns allow parameters to compensate. Small singular values identify poorly observed combinations under the stated coordinates and weights; changing units or using logarithmic parameters changes their scales. Sensitivity alone is not independent identifiability.

Free brightness removes the template direction; the unweighted projection is:

<EQ>

It annihilates x. Changes dominated by amplitude therefore lose information after brightness is profiled. This local explanation does not prove global non-identifiability everywhere.

Fixing one coordinate and minimizing the others defines an ideal profile:

<EQ>

Finite starts yield sampled local profiles, not certified global minima. A selected boundary solution can reflect noise, constraints, mismatch or degeneracy; it does not prove that nature selected the boundary. The saved study has 31 selected boundary solutions among 40 noisy cases. Approximate inverse information matrices require suitable statistics, local linearity and full rank; neither them nor a generic ΔSSE threshold automatically provides confidence intervals here.
''',
'''## 13. What the present model explains

| Physics layer | Actual implementation | Limit |
|---|---|---|
| Electrons | Prescribed Maxwell temperature | No self-consistent EEDF/E/N |
| Collisions | 14 ground, 34 stepwise and 6 mixing upward channels plus inverses | Missing channels remain unknown |
| Population | 15 neutral states and 139 directed processes | No full ions, walls, spatial or temporal closure |
| Emission | 29 optical branches using level gaps | No complete-band absorption model |
| Resonance return | Two prescribed βA terms | No full transport solution |
| Width | Prescribed Gaussian/Lorentz parameters | No automatic gas-temperature, pressure or Stark inference |
| Measurement | Response, line-spread kernel, pixels and counts | Assumed instrument, not certified calibration |
| Inference | Finite libraries, local fits and profiles | No general uniqueness or experimental-accuracy guarantee |

When a spectrum disagrees, locate the error layer before refining an optimizer: source identity, missing channels, EEDF, closure, propagation, instrument or statistics. Longer optimization cannot replace missing physics.
''',
'''## 14. Learning checks and implementation navigation

Explain in your own words why emission can occur below an excitation threshold in mean electron energy; why a large coefficient can yield a small flow; why inverse detailed-balance rates do not establish LTE; why common-upper branches are redundant; why free brightness removes information; and why escape factors and optical thinness describe different parts of the model.

Read [rate averaging](../src/arspectwin/kinetics/electron_average.py), [network assembly](../src/arspectwin/kinetics/temperature_node.py), [population solution](../src/arspectwin/kinetics/system.py), [emission](../src/arspectwin/simulate/m2_population_spectrum.py), [instrument](../src/arspectwin/instrument/general.py), then [refinement](../src/arspectwin/infer/m2_continuous_refinement.py).

Primary definitions were read on 2026-10-29 and checked again on 2026-10-30. Maxwell-integral rearrangements, the two-state example, compensation and projection are explicit teaching derivations, not attributed quotations. All cited joint-case values come from saved outputs. See the [delivery checks](assets/scientific_principles_expanded_20261030/checks.json) for actual documentation checks, distinguished from historical software tests and the subsequent matched-policy slice.
'''
]

extras = [
('控制变量与可观察量', 'Controls and observables',
'''研究问题必须写成条件命题：保持原子数据、电子分布、总中性密度、光程和仪器相同，只改变指定参数，哪些谱线或像素改变？输入量是模型控制量；相机读数是观测量；布居和过程通量是内部状态。三者层次不同。观察到变化并不能跳过内部状态直接归因。

完整正演可以压缩为“参数→速率→稳态→辐射→测量”。这一映射通常多对一：不同参数可能产生近似相同观测。正演只要求给定参数时能算；反演还要求观测足够区分参数。项目先把正演逐层审计，再研究反演，是因为任何上游单位或来源错误都会被优化器误解释为参数变化。''',
'''A research question should be conditional: with atomic inputs, EEDF, total neutral density, path and instrument held fixed, what changes when one designated parameter changes? Controls, measured counts and internal populations are different layers. Observation alone does not identify which internal mechanism changed. Forward prediction needs a calculable map; inversion additionally needs enough information to distinguish its inputs. An upstream error can otherwise be absorbed into fitted parameters.'''),
('态的命名与网络截断', 'Naming and network truncation',
'''Paschen符号只用于辨认状态，不能仅按符号相似匹配截面。匹配还要核对组态、角动量、奇偶性、能量及源表标识。相近能级间串错一条过程，可能不引发程序异常，却会改变整个布居网络。

当前闭合是在保留的15态内守恒，不等于真实氩的全部状态被保留。高激发态级联、离子复合供给或壁面损失若重要，就会改变被截断网络的有效源和损失。统计权重也不是经验简并“修正倍数”：已将磁子态合并的原子表不应再重复乘权重。''',
'''Paschen names alone cannot establish cross-section identity. Check configuration, angular momentum, parity, energy and source identifiers. A misconnected channel may produce numerically valid but physically wrong populations. Conservation within 15 retained states does not imply a complete Ar model: cascades, recombination or wall losses can alter effective sources and sinks. Do not multiply statistical weights twice when substates are already aggregated.'''),
('从速度球壳到能量概率', 'From velocity shells to an energy PDF',
'''Maxwell速度空间的分布包含速度平方的球壳体积因子。把速度换成动能时，还要乘变量变换的雅可比；二者合起来产生能量分布中的平方根，而不只是一个指数。电子能量概率密度EEDF与常见电子能量概率函数EEPF的定义可能相差能量因子，不能把数据库列名近似相似就直接代入。

“存在高能电子”只解释阈值以上的碰撞为何可能；它不保证发光显著。还需截面足够大、电子密度足够高、供体存在，并且激发后的辐射支路不被其他损失压制。当前高能尾是所假设Maxwell分布的尾，不是实测EEDF证据。''',
'''The velocity-shell volume contributes a squared-speed factor. Transforming kinetic energy adds a Jacobian; together they produce the square-root factor in the energy PDF. EEDF and EEPF conventions can differ by an energy factor and must be checked before import. A nonzero tail only makes excitation possible; visible emission still requires a cross section, enough electrons and donors, and a competitive radiative branch. The assumed tail is not a measured EEDF.'''),
('数值积分与物理误差分开', 'Separate numerical and physical errors',
'''阈值附近的积分核同时由截面形状、能量因子和指数衰减决定。低温时低能起始段通常更受权重，因此两种起始政策即使只改一个端点，经过分段插值也会改变一段面积。两政策差值表示这一处理选择的敏感性，不是截面真值误差的上下界。

求积器给出的误差估计只针对指定插值函数的积分，不能覆盖原始截面测量误差、理论模型偏差、缺失区间或错误态匹配。项目显式拒绝无覆盖的阈值区间，目的就是避免把缺数据悄悄改成物理零。检查时同时看积分范围、单位、阈值政策与源哈希。''',
'''Near threshold the kernel depends jointly on cross-section shape, the energy factor and exponential weighting. Changing one endpoint changes the first interpolated segment, especially at low temperature. The policy contrast is sensitivity to a convention, not a truth-error interval. Quadrature error concerns the selected interpolant; it excludes source uncertainty, missing intervals and misidentified states. Inspect range, units, onset convention and source hash together.'''),
('能量账本与退激发', 'Energy bookkeeping in de-excitation',
'''电子激发中，电子把能量交给原子；碰撞退激发则把内能还给电子，常称超弹性碰撞。反向系数在低温下可能比上行系数大，但实际出流仍取决于高态布居，不能只比较两系数。

详细平衡式的指数为正，来自把平衡布居比反过来消元，不是人为“增加能量”。代码在对数域处理相关比例以减少数值溢出；这是一项数值实现手段，不是改变逆过程物理。当前没有把这些电子能量交换反馈到自洽电子温度方程中，因此输入温度仍由外部规定。''',
'''Excitation transfers electron kinetic energy to atomic internal energy; de-excitation returns it to electrons and is often called superelastic scattering. A large downward coefficient does not imply a large downward flow without upper-state donors. The positive exponential follows from eliminating equilibrium populations. Log-domain evaluation manages overflow without changing physics. These energy exchanges do not currently feed a self-consistent electron-energy equation.'''),
('残差、唯一性与稳态时间尺度', 'Residuals, uniqueness and relaxation',
'''列和为零是一条结构恒等式；稳态残差是代入所求布居后的数值检查；非负性是物理可接受性的必要条件；秩检查则排查归一化后仍有自由度。四者验证不同问题，不能互相代替。即使都满足，也可能只是在错误率表上准确求解。

对于给定线性网络，非零特征值的实部决定扰动衰减尺度；接近零的慢模可能使实际放电在有限曝光期间尚未达到稳态。项目当前代表工作流直接求稳态，不积分瞬态，也没有拿曝光时间与全部慢模作系统比较。若要处理脉冲或快速调制，必须另行核对该假设。''',
'''Zero column sums, steady residual, nonnegative fractions and rank check different properties: structure, numerical solution, admissibility and uniqueness. All can pass for an incorrect rate table. Nonzero eigenvalue real parts determine linear relaxation scales; slow modes can invalidate a steady assumption during finite exposures. The representative workflow solves steady populations directly and has not systematically compared all relaxation times with exposure or pulse duration.'''),
('临界密度不是一个万能常数', 'Critical density is channel-dependent',
'''把上态碰撞损失频率与辐射总损失相等，可定义某一简化模型的临界电子密度。低于它时辐射通常更重要，高于它时碰撞重排可能更重要。但有多个供给和损失、多个β或逐级供给时，不存在对全部谱线通用的唯一临界密度。

为理解补偿，可以把稳态看成“供给/总损失”；增大供给和减小损失都可能增加布居。仅看最终亮度，往往分不清两者。这里的教学分母针对共振供体；不能把βA原封不动套给所有亚稳态，因为其强允许基态返回本来就不同。''',
'''Equating a selected collisional loss with total radiative loss defines a critical density only for that reduction. Multiple supplies, losses and escape factors preclude a universal value for every branch. Population as supply divided by total loss explains why increased production and reduced removal can look alike. The teaching βA denominator concerns a resonance donor; it cannot simply be assigned to every metastable.'''),
('用单位逐步复算751线', 'Audit the 751 branch by units',
'''上态柱密度约1.753×10¹⁰ m⁻²，乘4×10⁷ s⁻¹后得到约7.012×10¹⁷光子 m⁻² s⁻¹；每光子约2.643×10⁻¹⁹ J，得到约0.1853 W m⁻²；除4π后为约0.01475 W m⁻² sr⁻¹。这条链把“粒子数、衰变次数、能量、立体角”逐层连接，任何一步额外乘光程都会出错。

谱线面积不是峰高。面积相同而线宽增大时，峰值下降；因此比较整线辐射量与比较像素峰值可能得到不同结论。不同支路共用一个上态时，测得的数目多不等于独立布居约束多；选择诊断线要同时检查上态能量杠杆和分支冗余。''',
'''The upper column about 1.753 × 10¹⁰ m⁻² times 4 × 10⁷ s⁻¹ gives about 7.012 × 10¹⁷ photons m⁻² s⁻¹. Each photon carries about 2.643 × 10⁻¹⁹ J, giving about 0.1853 W m⁻² before division by 4π. This connects particles, events, energy and solid angle without multiplying path length twice. Integrated area is not peak height: broadening lowers a peak at fixed area. Branch redundancy and upper-energy leverage matter more than the raw number of lines.'''),
('两个不同的光学近似', 'Two distinct optical approximations',
'''当前β修改的是共振返回对布居的有效损失；可见/近红外29支路仍按光学薄公式计算。两者是分别施加的近似，不能把“设置了β”当成已经检验所有观测谱线都光学薄，也不能把某支路再次乘β制造重复修正。

真实逃逸因子可能依赖光深、几何、频率重分布与布居本身，因而使耦合非线性。当前固定β后，给定温度与密度的速率系统保持所实现的线性形式。这种简化便于参数条件对照，但不提供容器形状改变后的无条件预测。''',
'''The two escape factors modify resonance losses in the population equations; the 29 optical branches still use thin-emission formulas. Neither assumption validates the other, and multiplying optical branches by those factors again would duplicate an unrelated correction. A physically calculated escape factor may depend on optical depth, geometry and populations, creating nonlinear coupling. Prescribing it retains the current linear rate system but limits geometric prediction.'''),
('响应顺序与离散化', 'Operator order and discretization',
'''若响应随波长变化，先响应后展宽与先展宽后响应一般不同：仪器会把一个真实波长的能量分配给多个测量波长。当前顺序明确记录在哪个坐标评估响应。像素是有限宽积分，仪器分辨率是核宽；二者都以nm表示也不是同一个物理量。

线形归一化是连续无限域的面积定义；有限计算窗、离散积分与截断核需要另查通量。更细网格只减少数值离散误差，不让假设的仪器变成真实标定。不同nm/m纵轴必须同时带单位；面积相同才能正确比较。''',
'''A wavelength-dependent response and a spread operator generally do not commute: energy at one true wavelength is distributed over several measured wavelengths. Pixel width and instrument resolution are different even when both use nanometres. Continuous normalization does not guarantee finite-window area conservation. A finer grid reduces discretization error but does not calibrate an assumed instrument. Per-metre and per-nanometre densities must be converted with their axes.'''),
('噪声模型与权重', 'Noise model and weighting',
'''SSE把每像素差平方后相加，强信号像素可能主导；固定方差WLS改变了各像素相对权重。若方差由观测本身估计，特别在低计数或扣暗后为负时，可能引入偏差，不能简单把负读数删掉后宣称更准。

期望值光谱用于比较确定性机制，随机读数用于讨论可恢复性。把同一无噪声光谱反复拟合，不会得到噪声统计；固定随机种子帮助复现，却不代表覆盖全部噪声实现。当前引用数据是期望计数，本轮不增加随机实验。''',
'''Unweighted SSE may be dominated by high-signal pixels; fixed-variance WLS changes their relative importance. Estimating variances from observed low counts can bias fitting, especially after dark subtraction. Deleting negative readings is not automatically valid. Expected spectra isolate deterministic mechanisms; stochastic realizations address recovery under noise. Repeated fitting of one noiseless spectrum is not a noise study, and one fixed seed is reproducibility rather than statistical coverage.'''),
('归一化、评分层与局部信息', 'Normalization, scoring level and local information',
'''总和归一化把信号除以自身总量，比较相对份额；自由亮度拟合则寻找使残差最小的缩放。两者都减少绝对幅度信息，但计算定义不同。线层面的29个辐射量，与像素层面的8192计数，分辨率、量纲和权重都不同，SSE不能横向混用。

温度排序正确仅说明在所比较模型与条件中某温度得分更优，不能推出电子密度和两β同时准确恢复。剖面平坦或多个参数互相补偿时，应报告原始SSE、线性ΔSSE、边界和起点，而不是只给一个最优参数表。局部信息矩阵分析需要先说明参数坐标和亮度是否已消去。''',
'''Sum normalization compares relative shares, whereas free-scale fitting minimizes residuals over a scale parameter. Both remove amplitude information but are numerically different. Scores over 29 integrated branches and 8192 count pixels have different units and weights. Correct temperature ranking does not imply recovery of density and both escape factors. Report raw SSE, linear ΔSSE, bounds and starts when profiles are flat; declare parameter coordinates and whether brightness was profiled before using local information matrices.'''),
('分层可信度', 'Layered credibility',
'''软件实现、运行证据、物理依据和实验适用性要分别回答。哈希能证明当前文件是否等于绑定字节，不能证明原始数据正确；守恒能证明方程结构或数值满足某约束，不能证明所有过程齐全；合成恢复能证明特定生成模型中的可恢复性，不能证明实测准确。

最优先的科学问题仍是过程覆盖和条件适用性，其次是独立观测对参数组合的信息量。继续堆叠模型或页面，不能代替这两项。本册写作时的下一科研切片只比较同坐标下阈值政策改变的影响，不扩张到无依据的通用反演。''',
'''Implementation, execution evidence, physical support and experimental applicability are separate questions. Hashes establish byte identity, not truth; conservation does not prove channel completeness; synthetic recovery does not establish experimental accuracy. Process coverage and informative independent observations remain central. More models or pages cannot replace them. At writing time, the next authorized slice changes only threshold policy at matched coordinates.'''),
('负责人可以检验的六个回答', 'Six checks for the project lead',
'''1. Te低于阈值仍可激发，因为分布有高能尾；强弱需积分判断。
2. 过程贡献取决于供体布居乘跃迁频率，大系数不保证大通量。
3. 稳态只要求总入流等于总出流；热平衡还要求更强的分布与微观平衡条件。
4. 同上态两线共享布居，独立约束数少于支路数。
5. 自由亮度会吸收沿模板方向的变化，降低某些参数的信息量。
6. β约化共振净损失，光学薄是观测支路的传播假设，两者不能互相替代。

学习时先手算两态稳态和751线单位链，再阅读一条保存过程率及其供体布居；最后比较原始亮度与归一化谱形。能完成这三件事，就能开始独立检查本项目的核心结论。''',
'''1. A high-energy tail permits excitation below threshold in mean energy; the integral determines its strength.
2. Contribution is donor population times transition frequency.
3. Steady inflow–outflow balance is weaker than thermal equilibrium.
4. Common-upper branches share a population and are not independent states.
5. A free scale absorbs changes parallel to the template.
6. Resonance escape and thin propagation are distinct approximations.

First calculate the two-state solution and 751-line units. Next read one saved process rate with its donor fraction. Finally compare absolute brightness with normalized shape. These exercises prepare an independent review of the principal claims.''')
]

for lang in ('zh','en'):
    title = '科学原理详解·扩充学习版' if lang=='zh' else 'Scientific principles: expanded learning edition'
    twin = 'en' if lang=='zh' else 'zh'
    text = f'# ArSpecTwin {title}\n\n2026-10-30 · Asia/Shanghai · [{twin}](scientific_principles_expanded_20261030.{twin}.md)\n\n'
    text += ('本版承接10月29日初稿，逐章增加推导解释、可检验问题和局限，不覆盖旧稿。通用理论、教学简化、当前实现分别标注；公式能量默认eV，qₑ=1.602176634×10⁻¹⁹ J/eV。科学解释中的示意图不是实验结果。学术图使用正常上下标，代码名仅出现在实现定位处。\n\n' if lang=='zh' else 'This edition expands the October 29 draft without overwriting it. General theory, teaching reductions and actual implementation are distinguished. Energies in formulas default to eV; qₑ = 1.602176634 × 10⁻¹⁹ J/eV is the conversion. Schematics are not experimental results. Figures use academic notation rather than code identifiers.\n\n')
    text += '## '+('目录' if lang=='zh' else 'Contents')+'\n\n'
    for i,(part,ext) in enumerate(zip(parts,extras),1):
        heading=re.search(r'^## (.+)',part,re.M).group(1) if lang=='zh' else re.search(r'^## (.+)',english[i-1],re.M).group(1)
        text += f'{i}. [{heading}](#p{i})\n'
    text+='15. ['+('符号、单位和逐项检查' if lang=='zh' else 'Symbols, units and review checklist')+'](#p15)\n16. ['+('六个可以手推的关键关系' if lang=='zh' else 'Six worked derivations')+'](#p16)\n\n'
    for i,(part,ext) in enumerate(zip(parts,extras),1):
        if lang=='zh':
            chapter=re.sub(r'```mermaid\n[\s\S]*?```','',part)
            chapter=re.sub(r'图P\d+：', '原理说明：', chapter)
            chapter=re.sub(r'解释图独立SVG：[\s\S]*','',chapter)
            chapter=chapter.replace('2026-10-29。','2026-10-29及2026-10-30。').replace('assets/scientific_principles_20261029/checks.json','assets/scientific_principles_expanded_20261030/checks.json')
        else:
            chapter=english[i-1]
            equations=re.findall(r'\$\$[\s\S]*?\$\$',part)
            assert chapter.count('<EQ>')==len(equations),(i,len(equations))
            for equation in equations: chapter=chapter.replace('<EQ>',equation,1)
        text+=f'<a id="p{i}"></a>\n'+chapter.strip()+'\n\n'
        text+=f'### {i}.A '+ext[0 if lang=='zh' else 1]+'\n\n'+ext[2 if lang=='zh' else 3]+'\n\n'
        figure={1:1,2:2,4:3,6:4,7:5,8:6,10:7,12:8}.get(i)
        if figure:
            base=f'assets/scientific_principles_expanded_20261030/figures/principle-{figure:02}-{lang}'
            text+=f'![{title} P{figure}]({base}.png)\n\n'+(f'图P{figure}：本节关系的物理示意；箭头表示过程或计算方向，不表示定量大小。' if lang=='zh' else f'Figure P{figure}: physical schematic for this section; arrows show processes or calculation direction, not quantitative magnitudes.')+f'\n\n[SVG]({base}.svg) · [PDF]({base}.pdf)\n\n'
    text+='<a id="p15"></a>\n## 15. '+('符号、单位与逐项检查' if lang=='zh' else 'Symbols, units and review checklist')+'\n\n'
    text+=('下表将物理符号和代码字段分开，避免把实现名称当作图注。\n\n' if lang=='zh' else 'Physical notation is separated from implementation fields; field names belong in code navigation, not display labels.\n\n')
    text+='| '+('符号｜单位｜物理量｜实现位置' if lang=='zh' else 'Symbol｜Unit｜Quantity｜Implementation').replace('｜',' | ')+' |\n|---|---|---|---|\n'
    rows=[('Tₑ','eV','电子温度 / Electron temperature','temperature_eV'),('nₑ','m⁻³','电子密度 / Electron density','electron_density_m3'),('σ','m²','碰撞截面 / Cross section','atomic/lxcat.py'),('k','m³ s⁻¹','速率系数 / Rate coefficient','kinetics/electron_average.py'),('r','s⁻¹','跃迁频率 / Transition frequency','RateProcess.rate_s'),('fᵢ','1','布居分数 / Population fraction','population_fraction'),('A','s⁻¹','自发跃迁概率 / Spontaneous probability','einstein_a_s'),('β','1','净返回逃逸因子 / Escape factor','beta_1s4, beta_1s2'),('I','W m⁻² sr⁻¹','整线辐亮度 / Integrated radiance','line_radiance_W_m2_sr'),('Iλ','W m⁻² sr⁻¹ m⁻¹','谱辐亮度 / Spectral radiance','intrinsic_radiance_W_m2_sr_m'),('μ','counts','期望计数 / Expected counts','expected_linear_counts')]
    for row in rows:text+='| '+' | '.join(row)+' |\n'
    text+='\n'+('检查清单：' if lang=='zh' else 'Review checklist:')+'\n\n'
    checks=[('输入Te来自假设还是实测EEDF？查看请求与速率快照。','Is temperature prescribed or inferred from measured EEDF? Inspect request and rate snapshot.'),('截面阈值、单位、状态是否匹配？查看来源和映射，不凭名称。','Do thresholds, units and states agree? Check source and mapping, not names alone.'),('每条率是否已经乘ne？查看processes.csv与RateProcess。','Has electron density already been applied? Inspect processes.csv and RateProcess.'),('供体分数是否参与贡献排序？查看population.csv并算r f。','Are donor fractions used in flow ranking? Inspect population.csv and calculate r f.'),('守恒、秩、非负性与残差是否分别检查？','Are conservation, rank, nonnegativity and residuals checked separately?'),('I是面积还是峰值？nm/m和空气/真空是否一致？','Is I an area or peak? Are density units and air/vacuum coordinates consistent?'),('β改的是哪两条返回？是否误乘观测支路？','Which two returns use escape factors? Are optical branches incorrectly rescaled?'),('评分在谱线还是像素层？亮度与暗信号怎样处理？','Are scores line-level or pixel-level? How are scale and dark handled?'),('来源hash匹配是否被误称物理已批准？','Is matching provenance incorrectly presented as physical approval?')]
    for zh,en in checks:text+=f'- [ ] {zh if lang=="zh" else en}\n'
    text+='\n'+('图稿源与检查记录位于对应资源目录；旧初稿仍保留为未完成历史记录。本说明的新增推导是教学解释，不改变科研模型。' if lang=='zh' else 'Editable figure sources and checks are in the companion asset directory. The earlier draft remains an incomplete historical record. New teaching explanations do not alter the scientific model.')+'\n'
    text+=f'\n[{"阶段成果图册" if lang=="zh" else "Stage atlas"}](project_stage_atlas_20261029.{lang}.md) · [{"交付检查" if lang=="zh" else "Delivery checks"}](assets/scientific_principles_expanded_20261030/checks.json)\n'
    text+='\n'+('绘图约定见[项目图稿文字规范](figure_text_conventions.zh.md)。原子态标签的补充原始研究为[2015年LIF测量论文](https://doi.org/10.1063/1.4905611)：本轮可读取出版社索引中的态分类段落，全文跳转返回500，未声称完成全文精读，也未从该索引抽取新速率。其余外部来源只支撑正文相应定义，不用于证明本项目完整适用。' if lang=='zh' else 'See the [figure text convention](figure_text_conventions.en.md). An additional primary study is the [2015 LIF population measurement paper](https://doi.org/10.1063/1.4905611). Its publisher-indexed classification passage was readable; the full-text redirect returned HTTP 500. No full-paper review or new rate extraction is claimed. Other external sources support only the adjacent definitions, not complete applicability of this project.')+'\n'
    text+='\n<a id="p16"></a>\n## 16. '+('六个可以手推的关键关系' if lang=='zh' else 'Six worked derivations')+'\n\n'
    derivations=[
        ('高能尾不能只写成一个指数','The energetic tail is more than an exponential',
         '令x=E₀/Tₑ，将Maxwell概率从阈值积分到无穷，可用变量u=√(E/Tₑ)和分部积分得到：',
         'Put x = E₀/Tₑ. Substitution of u = √(E/Tₑ) and integration by parts give the Maxwell probability above threshold:',
         r'\Pr(E\ge E_0)=\operatorname{erfc}(\sqrt x)+\frac{2}{\sqrt\pi}\sqrt{x}\,e^{-x}.',
         '右侧是无量纲概率，不是速率。对激发而言，还要乘σ和速度再积分。两个气体即使有相同Maxwell尾，也会因截面不同而有不同激发率；同一气体的不同能级也一样。',
         'This dimensionless probability is not a rate. Excitation still needs cross-section and speed weighting. Identical electron tails can produce different rates for different gases or transitions.'),
        ('什么时候才有漏失速率上界','When a missing-rate bound exists',
         '若能独立证明未覆盖能区的σv不超过B，才有：',
         'Only if the uncovered-energy region has an independently justified bound σv ≤ B can one write:',
         r'0\le k_{\rm missing}=\int_{\cal U}\sigma vP\,dE\le B\int_{\cal U}P\,dE=Bp_{\cal U}.',
         'B单位m³/s，p为无量纲。当前仅检查尾概率并没有给出这个B，因此不能把概率尾容限换写成同数值的速率相对误差。绝对上界要再除以已知且非零的参考速率，才可能讨论相对上界。',
         'B has units m³/s and the probability is dimensionless. A probability-tail check alone does not supply B and is not a relative rate-error limit. A relative bound additionally needs a positive reference rate.'),
        ('两态系统如何到达稳态','How the two-state system relaxes',
         '把f₀=1−f₁代入两态方程，先得到一个一阶线性方程，再解出：',
         'Substitute f₀ = 1 − f₁ into the two-state equation and solve the resulting first-order linear equation:',
         r'\frac{df_1}{dt}=a-(a+b)f_1,\qquad f_1(t)=\frac{a}{a+b}+\left[f_1(0)-\frac{a}{a+b}\right]e^{-(a+b)t}.',
         'a、b必须非负且和大于零。稳态比只看a/b，时间常数为1/(a+b)。所以同一个稳态谱并不包含全部动力学信息；研究脉冲上升沿可能增加信息，但那属于另一个模型与任务。',
         'Nonnegative rates with positive sum are required. The steady ratio depends on a/b; the relaxation time is 1/(a+b). A steady spectrum therefore need not contain all kinetic information. Pulse dynamics may add information but require a different implemented task.'),
        ('简化临界密度从哪里来','Deriving a reduced critical density',
         '若一个上态只有辐射总损失A和碰撞退激发系数kᵤg，将两种损失设为相等，得到：',
         'For one upper state with only total radiative loss A and collisional de-excitation coefficient kᵤg, equating the loss frequencies gives:',
         r'n_{e,\rm crit}=\frac{A_{u,\rm tot}}{k_{ug}},\qquad n_u=\frac{n_gn_ek_{gu}}{A_{u,\rm tot}+n_ek_{ug}}.',
         '量纲为(s⁻¹)/(m³s⁻¹)=m⁻³。低密度时nu随ne近线性，高密度时该两过程近似趋向ng kgu/kug。它只说明这个缩减系统，不等价于全网络到达LTE，也没有自动给真实放电的通用临界密度。',
         'The ratio has units m⁻³. The reduced upper population is linear at low density and approaches ng kgu/kug at high density. This limit neither establishes full-network LTE nor supplies a universal critical density for a real discharge.'),
        ('有限倍率乘积为何不是完整物理模型','Why multiplying finite factors is a surrogate',
         '令两个参数的对数变化分别为h₁、h₂，某条正线强的对数为F。在共同基线作二阶展开：',
         'Let h₁ and h₂ be changes in log parameters, and F the logarithm of one positive line radiance. A second-order expansion about a common baseline gives:',
         r'F(h_1,h_2)-F(h_1,0)-F(0,h_2)+F(0,0)=h_1h_2\,\partial_{12}F+O(\|h\|^3).',
         '乘法参考相当于把两个单因素的对数增量相加，因此忽略交互项。若变化有限，不能只保留局部导数；必须直接计算联合CR，并把差异记为该有限对照的非乘法性。差异小也不表示不存在缺失物理。',
         'The multiplicative reference adds single-factor log increments and omits interaction. Finite perturbations require the actual joint CR calculation rather than a local derivative alone. The discrepancy describes finite nonmultiplicativity, not model completeness.'),
        ('每米与每纳米的面积为什么相同','Why per-metre and per-nanometre densities preserve area',
         '横轴数值满足λnm=10⁹λm，必须按微分一起变换谱密度：',
         'The numerical coordinates obey λnm = 10⁹λm. Transform spectral density together with the differential:',
         r'I_{\lambda,\rm nm}=10^{-9}I_{\lambda,\rm m},\qquad I_{\lambda,\rm nm}\,d\lambda_{\rm nm}=I_{\lambda,\rm m}\,d\lambda_{\rm m}.',
         '只把横轴乘10⁹而不改纵轴，会把图上积分面积放大10⁹倍。这里仅是同一介质中的单位变换；空气到真空还涉及折射率和波长映射，不能用这个常数代替。',
         'Changing only the horizontal coordinate makes the plotted integral wrong by 10⁹. This is a unit change within one wavelength medium. Air-to-vacuum conversion additionally requires refractive-index mapping.')]
    for k,(zhh,enh,zhp,enp,eq,zha,ena) in enumerate(derivations,1):
        text+=f'### 16.{k} '+(zhh if lang=='zh' else enh)+'\n\n'+(zhp if lang=='zh' else enp)+'\n\n$$'+eq+'$$\n\n'+(zha if lang=='zh' else ena)+'\n\n'
    text += f'\n[{"同日后续科研结果" if lang=="zh" else "Subsequent research results on the same date"}](joint_policy_comparison_20261030.{lang}.md)\n'
    (ROOT/'docs'/f'scientific_principles_expanded_20261030.{lang}.md').write_text(text,encoding='utf-8')
print('Built matching 16-chapter manuals; earlier draft unchanged.')

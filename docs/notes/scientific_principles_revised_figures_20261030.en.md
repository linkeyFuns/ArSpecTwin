# ArSpecTwin Scientific principles: expanded learning edition

> **Revised figure edition (2026-10-30)**: uses the v2 style fixed after checking official guidance. The physical text and37 equations are inherited. P4 uses the existing two-state teaching model; P8 illustrates local response geometry. Previous figures are preserved as history.

[Fixed figure standard](../scientific_figure_style_20261030.en.md)

2026-10-30 · Asia/Shanghai · [zh](scientific_principles_revised_figures_20261030.zh.md)

This edition expands the October 29 draft without overwriting it. General theory, teaching reductions and actual implementation are distinguished. Energies in formulas default to eV; qₑ = 1.602176634 × 10⁻¹⁹ J/eV is the conversion. Schematics are not experimental results. Figures use academic notation rather than code identifiers.

## Contents

1. [1. Emission is a chain of physical causes](#p1)
2. [2. Levels, degeneracy, metastables and resonance states](#p2)
3. [3. Electron temperature and the energetic tail](#p3)
4. [4. Cross section, rate coefficient, frequency and population flow](#p4)
5. [5. Detailed balance does not turn CR into LTE](#p5)
6. [6. Population balance, conservation and closure](#p6)
7. [7. Low-density limits and density–escape compensation](#p7)
8. [8. From decay events to radiance: the saved 751.4652 nm branch](#p8)
9. [9. Optical thinness, trapping and prescribed escape factors](#p9)
10. [10. Intrinsic shape, instrument broadening and pixel integration](#p10)
11. [11. Exposure and the statistical meaning of noise](#p11)
12. [12. Inversion, information loss and identifiability](#p12)
13. [13. What the present model explains](#p13)
14. [14. Learning checks and implementation navigation](#p14)
15. [Symbols, units and review checklist](#p15)
16. [Six worked derivations](#p16)

<a id="p1"></a>
## 1. Emission is a chain of physical causes

Electron collisions can promote Ar into excited states. Each excited atom then competes between radiative decay, collisional de-excitation and transfer into other states. A detector receives only the radiation that propagates into its collection system. Prediction therefore requires an excitation rate, a population balance, a branching calculation and a measurement model.

One brighter peak can mean more donors, faster collisions, weaker losses, a longer emitting column, a different response or a longer exposure. OES supplies constraints on a model; a peak height by itself is not an electron thermometer. The current chain specifies the electron distribution and solves a steady neutral network, followed by optically thin emission and an instrument model. It does not solve spatial radiation transport.

### 1.A Controls and observables

A research question should be conditional: with atomic inputs, EEDF, total neutral density, path and instrument held fixed, what changes when one designated parameter changes? Controls, measured counts and internal populations are different layers. Observation alone does not identify which internal mechanism changed. Forward prediction needs a calculable map; inversion additionally needs enough information to distinguish its inputs. An upstream error can otherwise be absorbed into fitted parameters.

![Scientific principles: expanded learning edition P1](../assets/academic_figure_style_20261030/figures/principle-01-en.png)

Figure P1: physical schematic for this section; arrows show processes or calculation direction, not quantitative magnitudes.

[SVG](../assets/academic_figure_style_20261030/figures/principle-01-en.svg) · [PDF](../assets/academic_figure_style_20261030/figures/principle-01-en.pdf)

<a id="p2"></a>
## 2. Levels, degeneracy, metastables and resonance states

Level energy is measured relative to a declared ground state. Statistical weight counts the degenerate substates represented by a level; the atomic records use g = 2J + 1. It is not an adjustable brightness factor. [NIST transition definitions](https://physics.nist.gov/Pubs/AtSpec/node17.html)

The present network has 15 states: the ground state, four 4s states and ten 4p states. Paschen labels 1s5, 1s4, 1s3 and 1s2 are not hydrogenic orbital names. The first and third are metastables; the other two have resonance returns. Stable IDs connect tables, rather than names alone. Suppression of a strong electric-dipole return permits accumulation but does not imply an infinite lifetime: walls, transport, quenching, weak radiation and electron collisions can matter.

For independent spontaneous decays from an upper level:

$$\tau_{u,\mathrm{rad}}=\frac{1}{\sum_l A_{ul}},\qquad b_{ul}=\frac{A_{ul}}{\sum_j A_{uj}}.$$

The total radiative lifetime depends on the sum of all included branches. The inverse of one branch probability is generally not that lifetime. Collisional loss frequencies must be added when relevant. A large A does not produce a bright line if its upper population is tiny.

### 2.A Naming and network truncation

Paschen names alone cannot establish cross-section identity. Check configuration, angular momentum, parity, energy and source identifiers. A misconnected channel may produce numerically valid but physically wrong populations. Conservation within 15 retained states does not imply a complete Ar model: cascades, recombination or wall losses can alter effective sources and sinks. Do not multiply statistical weights twice when substates are already aggregated.

![Scientific principles: expanded learning edition P2](../assets/academic_figure_style_20261030/figures/principle-02-en.png)

Figure P2: physical schematic for this section; arrows show processes or calculation direction, not quantitative magnitudes.

[SVG](../assets/academic_figure_style_20261030/figures/principle-02-en.svg) · [PDF](../assets/academic_figure_style_20261030/figures/principle-02-en.pdf)

<a id="p3"></a>
## 3. Electron temperature and the energetic tail

Writing electron temperature in eV means using the energy scale kBT, not assigning the same energy to every electron. The assumed isotropic Maxwell distribution has the following normalized energy probability density:

$$P(E;T_e)=\frac{2}{\sqrt\pi}\frac{\sqrt E}{T_e^{3/2}}\exp(-E/T_e),\qquad \int_0^\infty P(E;T_e)dE=1.$$

Its units are eV⁻¹; multiplying by an energy interval gives a probability. Integration gives:

$$\langle E\rangle=\frac32T_e.$$

At 2.5 eV the mean energy is 3.75 eV, yet a nonzero tail reaches above the 13.2730381 eV upper level. The rate depends on the complete cross-section–speed–probability integral. A single Boltzmann exponential is neither the full tail probability nor the collision rate.

Electron temperature, heavy-particle temperature and excitation temperature describe different distributions. They need not coincide in a non-equilibrium discharge. Steady populations do not imply thermal equilibrium. An actual EEDF may be non-Maxwellian and depend on field, mixture and collisions. BOLSIG+ solves an electron Boltzmann problem under its stated assumptions; this project does not run it at these prescribed-temperature nodes and cannot infer a unique E/N from the input temperature. [Official BOLSIG+ description](https://www.bolsig.laplace.univ-tlse.fr/)

### 3.A From velocity shells to an energy PDF

The velocity-shell volume contributes a squared-speed factor. Transforming kinetic energy adds a Jacobian; together they produce the square-root factor in the energy PDF. EEDF and EEPF conventions can differ by an energy factor and must be checked before import. A nonzero tail only makes excitation possible; visible emission still requires a cross section, enough electrons and donors, and a competitive radiative branch. The assumed tail is not a measured EEDF.

<a id="p4"></a>
## 4. Cross section, rate coefficient, frequency and population flow

A cross section is an effective collision area, in m². Neglecting target thermal speed relative to electron speed gives:

$$v(E)=\sqrt{2q_eE/m_e},\qquad k_{ij}(T_e)=\int_{E_{\rm th}}^\infty\sigma_{ij}(E)v(E)P(E;T_e)dE.$$

Substitution of the Maxwell probability density combines the two square-root energy factors:

$$k_{ij}=\frac{2}{\sqrt\pi}\sqrt{\frac{2q_e}{m_e}}T_e^{-3/2}\int_{E_{\rm th}}^\infty\sigma_{ij}(E)E\exp(-E/T_e)dE.$$

The integral has units m³/s. Multiplication by electron density gives the frequency for one donor; multiplication by donor density gives the volumetric transfer rate:

$$r_{ij}=n_ek_{ij},\qquad \Phi_{ij}=n_i r_{ij}=n_i n_e k_{ij}.$$

| Quantity | Units | Interpretation |
|---|---|---|
| Cross section σ | m² | Collision area at a specified energy |
| Coefficient k | m³/s | Two-body coefficient averaged over the EEDF |
| Frequency r | s⁻¹ | Transition frequency per donor |
| Flow Φ | m⁻³/s | Particles transferred per volume and time |

A teaching example with k = 10⁻¹⁴ m³/s and electron density 10¹⁶ m⁻³ gives r = 100 s⁻¹; donor density 10¹² m⁻³ then gives Φ = 10¹⁴ m⁻³/s. These are illustrative values, not new Ar measurements. RateProcess already stores the frequency: multiplying it by electron density again is incorrect.

Stepwise 4s-to-4p excitation has a smaller energy gap than ground excitation, but fewer donors. Its contribution depends on donor population times coefficient. Supported tabulations are integrated piecewise. The zero_onset policy inserts zero at threshold; clipped_table retains the table-interpolated threshold value. Neither repairs a missing threshold interval. Small uncovered probability does not bound the uncovered rate without controlling the cross section there. [Average implementation](../../src/arspectwin/kinetics/electron_average.py), [stepwise implementation](../../src/arspectwin/kinetics/ngfsrdw_stepwise.py).

### 4.A Separate numerical and physical errors

Near threshold the kernel depends jointly on cross-section shape, the energy factor and exponential weighting. Changing one endpoint changes the first interpolated segment, especially at low temperature. The policy contrast is sensitivity to a convention, not a truth-error interval. Quadrature error concerns the selected interpolant; it excludes source uncertainty, missing intervals and misidentified states. Inspect range, units, onset convention and source hash together.

![Scientific principles: expanded learning edition P3](../assets/academic_figure_style_20261030/figures/principle-03-en.png)

Figure P3: physical schematic for this section; arrows show processes or calculation direction, not quantitative magnitudes.

[SVG](../assets/academic_figure_style_20261030/figures/principle-03-en.svg) · [PDF](../assets/academic_figure_style_20261030/figures/principle-03-en.pdf)

<a id="p5"></a>
## 5. Detailed balance does not turn CR into LTE

For Maxwell electrons and the corresponding microscopic reversibility relation, an equilibrium population ratio and a balanced collision pair satisfy:

$$\frac{n_j^{\rm eq}}{n_i^{\rm eq}}=\frac{g_j}{g_i}\exp[-(E_j-E_i)/T_e],\qquad n_i^{\rm eq}k_{ij}=n_j^{\rm eq}k_{ji}.$$

Eliminating the equilibrium populations gives the inverse coefficient:

$$k_{ji}=k_{ij}\frac{g_i}{g_j}\exp[(E_j-E_i)/T_e].$$

The equilibrium superscript is used to derive the paired coefficients. It does not assert that the actual CR solution has the equilibrium ratio. Photon escape and competing channels determine the full steady populations. The temperature relation cannot be applied without qualification to a non-Maxwellian electron distribution. [Implementation](../../src/arspectwin/kinetics/maxwellian_network.py)

The NIST Saha–Boltzmann spectrum explicitly assumes LTE. The reduced neutral CR model does not solve Saha ionization balance; using an exponential in one coefficient relation does not make it an LTE model. [NIST LIBS assumptions](https://physics.nist.gov/PhysRefData/ASD/LIBS/libs-form.html)

### 5.A Energy bookkeeping in de-excitation

Excitation transfers electron kinetic energy to atomic internal energy; de-excitation returns it to electrons and is often called superelastic scattering. A large downward coefficient does not imply a large downward flow without upper-state donors. The positive exponential follows from eliminating equilibrium populations. Log-domain evaluation manages overflow without changing physics. These energy exchanges do not currently feed a self-consistent electron-energy equation.

<a id="p6"></a>
## 6. Population balance, conservation and closure

For each state, incoming transfers minus outgoing transfers give:

$$\frac{dn_i}{dt}=\sum_{j\ne i}n_jr_{ji}-n_i\sum_{j\ne i}r_{ij}+s_i-L_i n_i.$$

Here the source is external production per volume and time, and L is a first-order loss outside the retained state set. The representative calculation uses a closed 15-state neutral network, zero external sources and externally supplied electron conditions:

$$\dot{\boldsymbol n}=M\boldsymbol n,\qquad M_{ji}\mathrel{+}=r_{ij},\quad M_{ii}\mathrel{-}=r_{ij}.$$

Each process subtracts from its donor column and adds to the receiver row. Zero column sums express conservation of modeled neutral particles. They do not establish charge balance, electron-energy balance or discharge-power closure.

The homogeneous steady system needs normalization to fix the arbitrary scale:

$$M\boldsymbol f=0,\qquad \sum_i f_i=1,\qquad n_i=n_{\rm Ar}f_i.$$

The solver checks rank N−1 and obtains fractions, then the prescribed total Ar density scales them. Network size alone does not prove a unique normalized steady solution. [Population solver](../../src/arspectwin/kinetics/system.py)

A teaching two-state example is:

$$M=\begin{pmatrix}-a&b\\a&-b\end{pmatrix},\qquad (f_0,f_1)=\left(\frac b{a+b},\frac a{a+b}\right).$$

For rates a = 2 and b = 3 s⁻¹, the fractions are 0.6 and 0.4. Multiplying both rates by the same positive factor changes relaxation time but not the steady ratio. This exact property of two states does not prove the same invariance for the real 139-process network. Steady state means time-independent macroscopic populations, not thermal equilibrium.

### 6.A Residuals, uniqueness and relaxation

Zero column sums, steady residual, nonnegative fractions and rank check different properties: structure, numerical solution, admissibility and uniqueness. All can pass for an incorrect rate table. Nonzero eigenvalue real parts determine linear relaxation scales; slow modes can invalidate a steady assumption during finite exposures. The representative workflow solves steady populations directly and has not systematically compared all relaxation times with exposure or pulse duration.

![Scientific principles: expanded learning edition P4](../assets/academic_figure_style_20261030/figures/principle-04-en.png)

Figure P4: physical schematic for this section; arrows show processes or calculation direction, not quantitative magnitudes.

[SVG](../assets/academic_figure_style_20261030/figures/principle-04-en.svg) · [PDF](../assets/academic_figure_style_20261030/figures/principle-04-en.pdf)

<a id="p7"></a>
## 7. Low-density limits and density–escape compensation

Retaining only ground excitation and radiative upper-state losses, with approximately fixed ground density, gives:

$$0\approx n_gn_ek_{gu}-n_uA_{u,\rm tot},\qquad n_u\approx\frac{n_gn_ek_{gu}}{A_{u,\rm tot}}.$$

Emission is approximately proportional to electron density in this limit. Collisional losses add density-dependent terms to the denominator. Stepwise excitation, mixing, trapping and other losses invalidate an unqualified linear rule.

For one resonance-state donor s, a teaching reduction gives:

$$n_s\approx\frac{n_gn_ek_{gs}}{\beta A_s+n_ek_{su}+Q_s},\qquad n_u\approx\frac{n_e(n_gk_{gu}+n_sk_{su})}{A_{u,\rm tot}}.$$

Q denotes an explicitly omitted first-order loss, not a newly assigned physical rate. When it is negligible, jointly scaling electron density and escape factor by the same factor approximately leaves the donor population fixed. If upper-state loss remains radiative, the upper population scales with that factor. Brightness can therefore change strongly while normalized shape changes little.

The real network also has inverse collisions, mixing, fixed radiative rates and a changing ground fraction. Its saved joint example has signal ratio 1.999587693 and sum-normalized shape difference 0.00687450%. This is compatible with the teaching mechanism; it does not establish exact compensation throughout parameter space.

### 7.A Critical density is channel-dependent

Equating a selected collisional loss with total radiative loss defines a critical density only for that reduction. Multiple supplies, losses and escape factors preclude a universal value for every branch. Population as supply divided by total loss explains why increased production and reduced removal can look alike. The teaching βA denominator concerns a resonance donor; it cannot simply be assigned to every metastable.

![Scientific principles: expanded learning edition P5](../assets/academic_figure_style_20261030/figures/principle-05-en.png)

Figure P5: physical schematic for this section; arrows show processes or calculation direction, not quantitative magnitudes.

[SVG](../assets/academic_figure_style_20261030/figures/principle-05-en.svg) · [PDF](../assets/academic_figure_style_20261030/figures/principle-05-en.pdf)

<a id="p8"></a>
## 8. From decay events to radiance: the saved 751.4652 nm branch

Upper density times A gives branch photons per volume and time. Multiplying by photon energy and dividing by 4π for isotropic emission, then integrating a homogeneous path, gives:

$$j_{ul}=\frac{n_uA_{ul}\Delta E_{ul}}{4\pi},\qquad I_{ul}=j_{ul}L=\frac{n_{\rm Ar}Lf_uA_{ul}\Delta E_{ul}}{4\pi}.$$

The volume emission coefficient has units W m⁻³ sr⁻¹ and integrated radiance W m⁻² sr⁻¹. Homogeneity, optical thinness and isotropy require independent justification. [NIST emission relation](https://physics.nist.gov/Pubs/AtSpec/node17.html)

The saved joint condition has electron temperature 2.5 eV, electron density 2 × 10¹⁶ m⁻³, escape factors (0.02, 0.2), and zero_onset. The upper/lower energies are 13.2730381/11.62359272 eV, A = 4 × 10⁷ s⁻¹, upper fraction 1.7529608672030576 × 10⁻⁹, total Ar density 10²¹ m⁻³ and path 0.01 m:

$$N_u=n_{\rm Ar}Lf_u=1.7529608672030576\times10^{10}\ \mathrm{m}^{-2},\qquad \Delta E=1.64944538q_e.$$

Substitution gives 0.014745879511018165 W m⁻² sr⁻¹, matching the [saved CSV](../../reports/m2_joint_condition_20261028_v0.1.1/joint/lines.csv). This is an algebraic reconstruction of existing populations, not a new solve. Approximately 98.71455% of modeled upper-state inflow comes from the ground state. The 1s2 donor has frequency 825.4971 s⁻¹ but fraction only about 9.7509 × 10⁻⁹, contributing about 0.01148%. The absent 1s4 stepwise channel remains unknown: modeled shares are not complete physical shares.

For two branches sharing an upper state, optically thin emission and corrected instrumental response give:

$$\frac{I_{ul_1}}{I_{ul_2}}=\frac{A_{ul_1}\Delta E_{ul_1}}{A_{ul_2}\Delta E_{ul_2}}.$$

The population cancels. These are not two independent upper-population measurements, although they can check branching or response consistency. Different upper states retain population information but also depend on density, donor states and escape factors.

The M1 Boltzmann-plot relation is conditional on its assumed population law:

$$\ln\frac{I_{ul}\lambda_{\rm vac}}{A_{ul}g_u}=C-\frac{E_u}{\Theta_{\rm exc}}.$$

It cannot be applied automatically to non-Boltzmann CR populations. Current M2 uses level-energy differences for photon energies and air wavelengths for display. Air and vacuum coordinates must not be silently interchanged.

### 8.A Audit the 751 branch by units

The upper column about 1.753 × 10¹⁰ m⁻² times 4 × 10⁷ s⁻¹ gives about 7.012 × 10¹⁷ photons m⁻² s⁻¹. Each photon carries about 2.643 × 10⁻¹⁹ J, giving about 0.1853 W m⁻² before division by 4π. This connects particles, events, energy and solid angle without multiplying path length twice. Integrated area is not peak height: broadening lowers a peak at fixed area. Branch redundancy and upper-energy leverage matter more than the raw number of lines.

![Scientific principles: expanded learning edition P6](../assets/academic_figure_style_20261030/figures/principle-06-en.png)

Figure P6: physical schematic for this section; arrows show processes or calculation direction, not quantitative magnitudes.

[SVG](../assets/academic_figure_style_20261030/figures/principle-06-en.svg) · [PDF](../assets/academic_figure_style_20261030/figures/principle-06-en.pdf)

<a id="p9"></a>
## 9. Optical thinness, trapping and prescribed escape factors

A general one-dimensional transfer equation and optical depth are:

$$\frac{dI_\lambda}{ds}=j_\lambda-\alpha_\lambda I_\lambda,\qquad \tau_\lambda=\int\alpha_\lambda ds.$$

With small optical depth and negligible incident background, intensity approaches the path integral of emissivity. For homogeneous positive absorption the teaching solution is:

$$I_\lambda(L)=I_\lambda(0)e^{-\tau_\lambda}+\frac{j_\lambda}{\alpha_\lambda}(1-e^{-\tau_\lambda}).$$

Increasing absorption breaks simple linearity between intensity and column density. This equation explains the approximation; the project does not calculate absorption or solve spatial transfer.

Reabsorption of a resonance photon can re-excite another atom. One spontaneous event is then not necessarily one net excitation loss. An escape factor approximates selected net losses by βA. Current code prescribes two resonance-return factors; it neither applies the same factor to every optical branch nor derives it from vessel geometry. The allowed mathematical boundary β = 0 does not mean the physical discharge has no other loss mechanism.

### 9.A Two distinct optical approximations

The two escape factors modify resonance losses in the population equations; the 29 optical branches still use thin-emission formulas. Neither assumption validates the other, and multiplying optical branches by those factors again would duplicate an unrelated correction. A physically calculated escape factor may depend on optical depth, geometry and populations, creating nonlinear coupling. Prescribing it retains the current linear rate system but limits geometric prediction.

<a id="p10"></a>
## 10. Intrinsic shape, instrument broadening and pixel integration

A normalized line profile distributes each integrated radiance over wavelength:

$$I_\lambda(\lambda)=\sum_{ul}I_{ul}V(\lambda-\lambda_{ul};\sigma,\gamma),\qquad \int Vd\lambda=1.$$

Gaussian standard deviation and Lorentzian half-width are different quantities. A Voigt function convolves those distributions. [SciPy definition](https://docs.scipy.org/doc/scipy/reference/generated/scipy.special.voigt_profile.html). Doppler broadening can be Gaussian for thermal emitting atoms; the current width is prescribed rather than calculated from gas temperature. One Lorentz parameter does not separately identify natural, pressure and Stark contributions. [NIST line shapes](https://physics.nist.gov/Pubs/AtSpec/node20.html)

In the teaching limit of thermal atomic motion alone:

$$\sigma_\lambda=\frac{\lambda_0}{c}\sqrt{\frac{k_BT_g}{m_{\rm Ar}}},\qquad \mathrm{FWHM}=2\sqrt{2\ln2}\,\sigma_\lambda.$$

Gas temperature is in K and atomic mass in kg. Substituting electron temperature is incorrect. Two independent Gaussian convolutions add variances on an unbounded continuous coordinate:

$$\sigma_{\rm obs}^2=\sigma_{\rm int}^2+\sigma_{\rm inst}^2.$$

Consequently one observed width need not identify both intrinsic and instrument widths. Current intrinsic standard deviation 0.02 nm gives FWHM about 0.0470964 nm; instrument FWHM 0.1 nm gives ideal total 0.1105354 nm. Pixel width is about 0.05493164 nm, so integration matters.

The linear expected measurement is:

$$\mu_p=tC\int_{\lambda_{p,-}}^{\lambda_{p,+}}\int K(\lambda\mid\lambda')R(\lambda')I_\lambda(\lambda')d\lambda' d\lambda+tD_p.$$

Response is applied on the source coordinate, followed by the instrument kernel and integration over pixel boundaries. C is an effective collection/conversion coefficient, not measured absolute efficiency. Spectral density per metre must be multiplied by 10⁻⁹ when displayed per nanometre. Finite windows can lose area; silently renormalizing edge losses would conceal a real modeling effect. A wavelength-dependent response and kernel do not generally commute.

### 10.A Operator order and discretization

A wavelength-dependent response and a spread operator generally do not commute: energy at one true wavelength is distributed over several measured wavelengths. Pixel width and instrument resolution are different even when both use nanometres. Continuous normalization does not guarantee finite-window area conservation. A finer grid reduces discretization error but does not calibrate an assumed instrument. Per-metre and per-nanometre densities must be converted with their axes.

![Scientific principles: expanded learning edition P7](../assets/academic_figure_style_20261030/figures/principle-07-en.png)

Figure P7: physical schematic for this section; arrows show processes or calculation direction, not quantitative magnitudes.

[SVG](../assets/academic_figure_style_20261030/figures/principle-07-en.svg) · [PDF](../assets/academic_figure_style_20261030/figures/principle-07-en.pdf)

<a id="p11"></a>
## 11. Exposure and the statistical meaning of noise

A teaching linear detector model is:

$$Y_p\sim\mathrm{Poisson}(\mu_p),\qquad C_p=Y_p+\epsilon_p,\quad \epsilon_p\sim\mathcal N(0,\sigma_{\rm read}^2).$$

Independent shot and read noise give variance approximately equal to mean counts plus read-noise variance. With known background, signal rate s and dark rate d give the approximate signal-to-noise ratio:

$$\mathrm{SNR}(t)\approx\frac{st}{\sqrt{(s+d)t+\sigma_{\rm read}^2}}.$$

It improves approximately with square-root exposure in a shot-dominated regime and linearly in a read-dominated regime. An estimated dark frame adds its own uncertainty. Saturation removes information that longer exposure cannot restore; multiple exposures may need masks.

These equations explain roles, not every electronics option. Quantization, nonlinearity, cosmic rays and bad pixels have separate paths. The saved expected_linear_counts array is an expectation, not a stochastic observation. The configured joint calculation does not pass a random generator and therefore contains no new noise realization.

### 11.A Noise model and weighting

Unweighted SSE may be dominated by high-signal pixels; fixed-variance WLS changes their relative importance. Estimating variances from observed low counts can bias fitting, especially after dark subtraction. Deleting negative readings is not automatically valid. Expected spectra isolate deterministic mechanisms; stochastic realizations address recovery under noise. Repeated fitting of one noiseless spectrum is not a noise study, and one fixed seed is reproducibility rather than statistical coverage.

<a id="p12"></a>
## 12. Inversion, information loss and identifiability

For dark-subtracted observation y, modeled signal x and an optional global scale, unweighted and fixed-variance objectives are:

$$S(\theta,a)=\sum_p[y_p-a x_p(\theta)]^2,\qquad S_W=\sum_p\frac{[y_p-a x_p(\theta)]^2}{v_p}.$$

The adopted variances are part of the statistical approximation. Weighted least squares is not automatically an exact low-count Poisson likelihood. For fixed physical parameters and an unconstrained upper scale:

$$a_* =\max\left(0,\frac{x^TWy}{x^TWx}\right),\qquad W=\mathrm{diag}(1/v_p).$$

The local refinement also caps scale using detector headroom, so that optimum can be truncated. Dark counts must not be rescaled with the source. Sum normalization is a different operation from least-squares profiling of brightness.

For small local parameter changes:

$$\delta\boldsymbol\mu\approx J\delta\boldsymbol\theta,\qquad J_{pi}=\frac{\partial\mu_p}{\partial\theta_i},\qquad W^{1/2}J=U\Sigma V^T.$$

Near-collinear Jacobian columns allow parameters to compensate. Small singular values identify poorly observed combinations under the stated coordinates and weights; changing units or using logarithmic parameters changes their scales. Sensitivity alone is not independent identifiability.

Free brightness removes the template direction; the unweighted projection is:

$$P_\perp=I-\frac{xx^T}{x^Tx}.$$

It annihilates x. Changes dominated by amplitude therefore lose information after brightness is profiled. This local explanation does not prove global non-identifiability everywhere.

Fixing one coordinate and minimizing the others defines an ideal profile:

$$S_i(z)=\min_{\theta:\theta_i=z}S(\theta),\qquad \Delta S_i(z)=S_i(z)-\min_{z'}S_i(z').$$

Finite starts yield sampled local profiles, not certified global minima. A selected boundary solution can reflect noise, constraints, mismatch or degeneracy; it does not prove that nature selected the boundary. The saved study has 31 selected boundary solutions among 40 noisy cases. Approximate inverse information matrices require suitable statistics, local linearity and full rank; neither them nor a generic ΔSSE threshold automatically provides confidence intervals here.

### 12.A Normalization, scoring level and local information

Sum normalization compares relative shares, whereas free-scale fitting minimizes residuals over a scale parameter. Both remove amplitude information but are numerically different. Scores over 29 integrated branches and 8192 count pixels have different units and weights. Correct temperature ranking does not imply recovery of density and both escape factors. Report raw SSE, linear ΔSSE, bounds and starts when profiles are flat; declare parameter coordinates and whether brightness was profiled before using local information matrices.

![Scientific principles: expanded learning edition P8](../assets/academic_figure_style_20261030/figures/principle-08-en.png)

Figure P8: physical schematic for this section; arrows show processes or calculation direction, not quantitative magnitudes.

[SVG](../assets/academic_figure_style_20261030/figures/principle-08-en.svg) · [PDF](../assets/academic_figure_style_20261030/figures/principle-08-en.pdf)

<a id="p13"></a>
## 13. What the present model explains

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

### 13.A Layered credibility

Implementation, execution evidence, physical support and experimental applicability are separate questions. Hashes establish byte identity, not truth; conservation does not prove channel completeness; synthetic recovery does not establish experimental accuracy. Process coverage and informative independent observations remain central. More models or pages cannot replace them. At writing time, the next authorized slice changes only threshold policy at matched coordinates.

<a id="p14"></a>
## 14. Learning checks and implementation navigation

Explain in your own words why emission can occur below an excitation threshold in mean electron energy; why a large coefficient can yield a small flow; why inverse detailed-balance rates do not establish LTE; why common-upper branches are redundant; why free brightness removes information; and why escape factors and optical thinness describe different parts of the model.

Read [rate averaging](../../src/arspectwin/kinetics/electron_average.py), [network assembly](../../src/arspectwin/kinetics/temperature_node.py), [population solution](../../src/arspectwin/kinetics/system.py), [emission](../../src/arspectwin/simulate/m2_population_spectrum.py), [instrument](../../src/arspectwin/instrument/general.py), then [refinement](../../src/arspectwin/infer/m2_continuous_refinement.py).

Primary definitions were read on 2026-10-29 and checked again on 2026-10-30. Maxwell-integral rearrangements, the two-state example, compensation and projection are explicit teaching derivations, not attributed quotations. All cited joint-case values come from saved outputs. See the [delivery checks](../assets/academic_figure_style_20261030/delivery.json) for actual documentation checks, distinguished from historical software tests and the subsequent matched-policy slice.

### 14.A Six checks for the project lead

1. A high-energy tail permits excitation below threshold in mean energy; the integral determines its strength.
2. Contribution is donor population times transition frequency.
3. Steady inflow–outflow balance is weaker than thermal equilibrium.
4. Common-upper branches share a population and are not independent states.
5. A free scale absorbs changes parallel to the template.
6. Resonance escape and thin propagation are distinct approximations.

First calculate the two-state solution and 751-line units. Next read one saved process rate with its donor fraction. Finally compare absolute brightness with normalized shape. These exercises prepare an independent review of the principal claims.

<a id="p15"></a>
## 15. Symbols, units and review checklist

Physical notation is separated from implementation fields; field names belong in code navigation, not display labels.

| Symbol | Unit | Quantity | Implementation |
|---|---|---|---|
| Tₑ | eV | 电子温度 / Electron temperature | temperature_eV |
| nₑ | m⁻³ | 电子密度 / Electron density | electron_density_m3 |
| σ | m² | 碰撞截面 / Cross section | atomic/lxcat.py |
| k | m³ s⁻¹ | 速率系数 / Rate coefficient | kinetics/electron_average.py |
| r | s⁻¹ | 跃迁频率 / Transition frequency | RateProcess.rate_s |
| fᵢ | 1 | 布居分数 / Population fraction | population_fraction |
| A | s⁻¹ | 自发跃迁概率 / Spontaneous probability | einstein_a_s |
| β | 1 | 净返回逃逸因子 / Escape factor | beta_1s4, beta_1s2 |
| I | W m⁻² sr⁻¹ | 整线辐亮度 / Integrated radiance | line_radiance_W_m2_sr |
| Iλ | W m⁻² sr⁻¹ m⁻¹ | 谱辐亮度 / Spectral radiance | intrinsic_radiance_W_m2_sr_m |
| μ | counts | 期望计数 / Expected counts | expected_linear_counts |

Review checklist:

- [ ] Is temperature prescribed or inferred from measured EEDF? Inspect request and rate snapshot.
- [ ] Do thresholds, units and states agree? Check source and mapping, not names alone.
- [ ] Has electron density already been applied? Inspect processes.csv and RateProcess.
- [ ] Are donor fractions used in flow ranking? Inspect population.csv and calculate r f.
- [ ] Are conservation, rank, nonnegativity and residuals checked separately?
- [ ] Is I an area or peak? Are density units and air/vacuum coordinates consistent?
- [ ] Which two returns use escape factors? Are optical branches incorrectly rescaled?
- [ ] Are scores line-level or pixel-level? How are scale and dark handled?
- [ ] Is matching provenance incorrectly presented as physical approval?

Editable figure sources and checks are in the companion asset directory. The earlier draft remains an incomplete historical record. New teaching explanations do not alter the scientific model.

[Stage atlas](project_stage_atlas_20261029.en.md) · [Delivery checks](../assets/academic_figure_style_20261030/delivery.json)

See the [figure text convention](figure_text_conventions.en.md). An additional primary study is the [2015 LIF population measurement paper](https://doi.org/10.1063/1.4905611). Its publisher-indexed classification passage was readable; the full-text redirect returned HTTP 500. No full-paper review or new rate extraction is claimed. Other external sources support only the adjacent definitions, not complete applicability of this project.

<a id="p16"></a>
## 16. Six worked derivations

### 16.1 The energetic tail is more than an exponential

Put x = E₀/Tₑ. Substitution of u = √(E/Tₑ) and integration by parts give the Maxwell probability above threshold:

$$\Pr(E\ge E_0)=\operatorname{erfc}(\sqrt x)+\frac{2}{\sqrt\pi}\sqrt{x}\,e^{-x}.$$

This dimensionless probability is not a rate. Excitation still needs cross-section and speed weighting. Identical electron tails can produce different rates for different gases or transitions.

### 16.2 When a missing-rate bound exists

Only if the uncovered-energy region has an independently justified bound σv ≤ B can one write:

$$0\le k_{\rm missing}=\int_{\cal U}\sigma vP\,dE\le B\int_{\cal U}P\,dE=Bp_{\cal U}.$$

B has units m³/s and the probability is dimensionless. A probability-tail check alone does not supply B and is not a relative rate-error limit. A relative bound additionally needs a positive reference rate.

### 16.3 How the two-state system relaxes

Substitute f₀ = 1 − f₁ into the two-state equation and solve the resulting first-order linear equation:

$$\frac{df_1}{dt}=a-(a+b)f_1,\qquad f_1(t)=\frac{a}{a+b}+\left[f_1(0)-\frac{a}{a+b}\right]e^{-(a+b)t}.$$

Nonnegative rates with positive sum are required. The steady ratio depends on a/b; the relaxation time is 1/(a+b). A steady spectrum therefore need not contain all kinetic information. Pulse dynamics may add information but require a different implemented task.

### 16.4 Deriving a reduced critical density

For one upper state with only total radiative loss A and collisional de-excitation coefficient kᵤg, equating the loss frequencies gives:

$$n_{e,\rm crit}=\frac{A_{u,\rm tot}}{k_{ug}},\qquad n_u=\frac{n_gn_ek_{gu}}{A_{u,\rm tot}+n_ek_{ug}}.$$

The ratio has units m⁻³. The reduced upper population is linear at low density and approaches ng kgu/kug at high density. This limit neither establishes full-network LTE nor supplies a universal critical density for a real discharge.

### 16.5 Why multiplying finite factors is a surrogate

Let h₁ and h₂ be changes in log parameters, and F the logarithm of one positive line radiance. A second-order expansion about a common baseline gives:

$$F(h_1,h_2)-F(h_1,0)-F(0,h_2)+F(0,0)=h_1h_2\,\partial_{12}F+O(\|h\|^3).$$

The multiplicative reference adds single-factor log increments and omits interaction. Finite perturbations require the actual joint CR calculation rather than a local derivative alone. The discrepancy describes finite nonmultiplicativity, not model completeness.

### 16.6 Why per-metre and per-nanometre densities preserve area

The numerical coordinates obey λnm = 10⁹λm. Transform spectral density together with the differential:

$$I_{\lambda,\rm nm}=10^{-9}I_{\lambda,\rm m},\qquad I_{\lambda,\rm nm}\,d\lambda_{\rm nm}=I_{\lambda,\rm m}\,d\lambda_{\rm m}.$$

Changing only the horizontal coordinate makes the plotted integral wrong by 10⁹. This is a unit change within one wavelength medium. Air-to-vacuum conversion additionally requires refractive-index mapping.


[Subsequent research results on the same date](joint_policy_comparison_20261030.en.md)

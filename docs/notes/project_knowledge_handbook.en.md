# ArSpecTwin handbook: from low-temperature plasma emission to traceable inference

Version: 2026-09-22. Audience: researchers and collaborators who need to read, modify or use this repository. This is a knowledge map, not an experimental procedure or a substitute for physical-input review. Read Sections 1–4 for the physics, then Sections 5–9 for the software and evidence boundaries.

## 1. What the project calculates

ArSpecTwin's observable is not “plasma temperature.” It is the count registered by each spectrometer pixel. The forward chain has five layers:

    discharge conditions + atomic data → excited populations → intrinsic lines
                                    → instrument and detector → pixel counts
                                                                  ↓
                                                 inference and identifiability

The inverse problem searches for parameters whose forward predictions agree with observations. A close fit alone does not establish a true electron temperature or density: interpretation depends on the model, calibration and information in the selected lines. The present scope is neutral argon, Ar I, with selected 4p→4s visible/near-infrared lines. A local example uses 12 candidate lines between 696.5431 and 912.2967 nm; the generic instrument geometry spans 200–1100 nm. Neither range is a complete Ar I line list. The candidate lines are bound to a processed NIST ASD 5.12 snapshot accessed on 2026-09-11, with file SHA-256 5a1c04be247515078c503109972ba6b2e819f90a54dbcda4a3b04ffa0788a28f. Redistribution rights remain unreviewed, so the snapshot is not bundled for release. See the [binding topology](../../configs/models/ar_i_4s4p_cr_topology_v0.1.0.yaml) and [project status](../progress.md).

Four quantities should remain distinct. **Emissivity** is emitted power per source volume and solid angle; **radiance** integrates along a sightline; an **intrinsic spectrum** has not passed through an instrument; **pixel counts** include collection, spectral response, exposure and electronics. Their vertical axes cannot be interchanged.

## 2. Essential plasma and atomic physics

Electrons and heavy particles in a low-temperature plasma need not share thermal equilibrium. The electron energy distribution function (EEDF) controls the collision-energy distribution, whereas excited argon populations also reflect radiative decay, metastable transport and quenching. Consequently, no single “temperature” universally fixes the line intensities. The original [BOLSIG+ paper](https://doi.org/10.1088/0963-0252/14/4/011) describes a standard route from collision cross sections and the electron Boltzmann equation to rate coefficients.

An Ar I level has energy \(E_i\), statistical weight \(g_i\) and a stable identifier. In a spontaneous transition \(u\to l\), a photon carries approximately \(hc/\lambda_{ul}\), and \(A_{ul}\) is the transition probability per upper-state atom per second. [NIST ASD version 5.12](https://physics.nist.gov/PhysRefData/ASD/Html/verhist.shtml) provides evaluated energies, wavelengths and available transition probabilities. It does **not** provide \(n_u\) for this particular discharge, and its tabulated relative intensities cannot simply be used as predicted instrument intensities. See the [NIST ASD line help](https://pml.nist.gov/PhysRefData/ASD/Html/lineshelp.html).

Under isotropic, optically thin emission, the sightline-integrated line radiance is

\[
I_{ul}=\frac{hc}{4\pi\lambda_{ul}}A_{ul}
       \int_{\rm LOS}n_u(s)\,\mathrm ds .
\]

Its units are W m\(^{-2}\) sr\(^{-1}\). Only for an approximately uniform population across path length \(L\) may the integral be replaced by \(n_uL\). Optical thinness means the photons largely escape without reabsorption; otherwise radiance need not be proportional to \(n_u\). The condition and formula are given by [NIST](https://www.nist.gov/pml/atomic-spectroscopy-compendium-basic-ideas-notation-data-and-formulas/atomic-spectroscopy). The corresponding code is [line_radiance](../../src/arspectwin/spectra/lines.py).

More generally, line-of-sight radiative transfer includes both emission and absorption: \(\mathrm dI_\lambda/\mathrm ds=j_\lambda-\alpha_\lambda I_\lambda\). This project does not solve for \(\alpha_\lambda\). The optically thin expression is appropriate only when the relevant optical depth \(\tau_\lambda=\int\alpha_\lambda\,\mathrm ds\) is sufficiently small. That condition must be checked for the discharge and sightline; membership in an Ar I line list does not establish it. The [NIST FLYCHK manual](https://nlte.nist.gov/FLY/Doc/Manual_FLYCHK_Nov08.pdf) provides a more general transport and optical-depth discussion.

For two lines from the same upper level, with comparable sightlines, optical thinness and corrected relative response, \(I_{u l_1}/I_{u l_2}=(A_{u l_1}/\lambda_{u l_1})/(A_{u l_2}/\lambda_{u l_2})\). Such a pair is useful for checking line assignments, branching and response, but does not measure two independent upper-level populations. Lines from distinct upper levels carry population-distribution information and also require more kinetic interpretation.

## 3. Three population models: M0, M1 and M2

**M0: specified column densities.** Each upper-level column density \(N_u=\int n_u\,\mathrm ds\) is an input to the radiance equation. M0 is a units and emission baseline, not an excitation model.

**M1: an effective Boltzmann parameterization over selected levels.** Let \(S\) be the distinct upper levels in the selected transitions. The model sets

\[
p_u=\frac{g_u\exp[-E_u/\Theta_{\rm exc}]}
          {\sum_{j\in S}g_j\exp[-E_j/\Theta_{\rm exc}]},
\qquad N_u=N_Sp_u .
\]

\(\Theta_{\rm exc}=k_{\rm B}T_{\rm exc}\) is entered in eV as excitation_temperature_eV. The denominator contains **only \(S\)**, not a complete Ar I partition function; changing the selection changes what \(N_S\) means. The model applies no Saha ionization equilibrium and does not establish local thermodynamic equilibrium. M1 excitation temperature is an effective line-population parameter, **not electron temperature**. Likewise, \(N_S\) is **not total argon density**. See the [M1 implementation](../../src/arspectwin/spectra/atomic.py). For contrast, [NIST's Saha–Boltzmann LIBS description](https://physics.nist.gov/PhysRefData/ASD/LIBS/libs-form.html) explicitly states its LTE applicability conditions.

**M2: a reduced steady-state collisional–radiative (CR) network.** The current topology contains one ground-state reservoir, four 4s states and ten 4p states. A directed process \(i\to j\) removes \(r_{ij}n_i\) from \(i\) and adds the same amount to \(j\). The solver imposes

\[
\frac{\mathrm d\boldsymbol n}{\mathrm dt}=M\boldsymbol n,\qquad
M\boldsymbol n=0,\qquad \sum_i n_i=n_{\rm Ar,model}.
\]

Steady state refers to the balance of the represented processes; it does not assert that a real discharge never varies in time. Electron-impact rates use \(r_{ij}=n_e k_{ij}(E/N)\), with electron density and reduced field supplied as inputs. The code log–log interpolates external rate tables within their domain. It **does not solve for the EEDF during each M2 forward run**. The solver, cross-section source and rate-generation assumptions must accompany the imported snapshot. See the [rate contract](../../src/arspectwin/kinetics/config.py), [interpolator](../../src/arspectwin/kinetics/rates.py) and [matrix solver](../../src/arspectwin/kinetics/system.py).

M2 also includes spontaneous 4p→4s emission. Each 4s state requires an effective first-order return to the ground reservoir; it can aggregate diffusion, wall and quenching effects, but it is **not a universal rate derived from constants**. No physical default values are supplied. Stepwise 4s→4p excitation and electron-impact de-excitation have separate switches. Their default disabled state does not prove they are negligible. See the [topology](../../configs/models/ar_i_4s4p_cr_topology_v0.1.0.yaml), [relaxation contract](../models/effective_4s_relaxation.md) and [argon measurements and kinetic analysis by Nikolić et al.](https://doi.org/10.1063/1.4905611).

The current M2 is a **closed neutral-state subnetwork**. Ionization would remove population from it; the solver rejects open loss without an ion/source closure. The [BOLSIG+ importer](../../src/arspectwin/kinetics/bolsig.py) now requires an explicit topology, checks its atomic-snapshot identity, and sets the excitation source to its ground reservoir (currently **ar-i-ground**) without changing cross sections or rates. An operable interface does not mean the M2 physical inputs have been reviewed. See the [reduced solver](../../src/arspectwin/kinetics/reduced.py).

## 4. Cross sections, EEDF and rate coefficients

A collision cross section \(\sigma_{ij}(\varepsilon)\), in m\(^2\), describes an effective collision scale at electron energy \(\varepsilon\). A rate coefficient \(k_{ij}\), in m\(^3\) s\(^{-1}\), is an average \(\langle\sigma_{ij}v\rangle\) over an electron-energy distribution. Multiplying by electron density yields a first-order rate per target particle in s\(^{-1}\). **Cross-section tables, rate tables and first-order rates are different objects**, with different units.

An EEDF need not be Maxwellian. A solver such as BOLSIG+ computes rates for a declared collision set, gas composition, temperature and approximation, often over a grid in \(E/N\). [LXCat](https://doi.org/10.1002/ppap.201600098) hosts multiple contributor databases; different complete Ar sets need not agree, and mixing contributors does not preserve single-source provenance. The repository has locally parsed a Puech Ar set and mapped 14 ground-excitation targets. External solver execution and the four 4s relaxation inputs remain separate requirements. Synthetic rates used in tests are not physical argon predictions. See the [data-boundary decision](../decisions/ADR-0002-reduced-cr-topology-and-rate-boundary.md) and [project status](../progress.md).

## 5. Intrinsic line shape and detector response

The intrinsic spectrum uses a unit-area Voigt shape: \(I_\lambda(\lambda)=\sum I_{ul}V(\lambda-\lambda_{ul})\). Gaussian standard deviations and Lorentzian half-widths are supplied inputs; the code **does not** calculate Doppler, collisional or Stark widths from plasma conditions. The instrument line-spread function (ILSF) is a second, distinct layer, represented by a wavelength-dependent pseudo-Voigt model. Confusing an intrinsic width with an ILSF width undermines interpretation. See [NIST line-shape guidance](https://physics.nist.gov/Pubs/AtSpec/node20.html), [intrinsic profiles](../../src/arspectwin/spectra/lines.py) and [general instrument](../../src/arspectwin/instrument/general.py).

In the implemented order, relative response \(R\) precedes instrumental broadening \(K\), and the result is integrated over each pixel:

\[
\mu_p=tC\int_{\lambda_{p,-}}^{\lambda_{p,+}}
\int K(\lambda\mid\lambda')R(\lambda')I_\lambda(\lambda')
\,\mathrm d\lambda'\,\mathrm d\lambda+tD_p .
\]

Here \(\mu_p\) is an expected linear count, \(t\) is exposure, \(C\) combines collection geometry and energy-to-count conversion, and \(D_p\) is the dark-count rate. Response and convolution generally do not commute. Numerical pixel integration uses local linear interpolation and a trapezoidal rule. A finite wavelength domain and truncated line wings may lose energy, so source-grid, tail and throughput audits matter. See [pixel-integration note](pixel_integration_local_quadrature.en.md) and [throughput audit](simulation_spectral_throughput_audit.en.md).

If stochastic sampling is enabled, the model applies Poisson counting variation and Gaussian read noise to expected counts. Optional cosmic-ray events, full-well clipping, simple nonlinearity, ADC quantization and bad-pixel masking follow. Expected counts and a single noisy realization must be distinguished; a new random seed changes the latter, not the underlying physics. See the [detector](../../src/arspectwin/instrument/detector.py) and [spectrometer](../../src/arspectwin/instrument/general.py). The generic configuration's flat response, 0.5 nm ILSF FWHM and 0.1 s exposure are **simulation assumptions**, not measured calibration.

## 6. Inference, uncertainty and identifiability

For the usable pixels, write \(\boldsymbol y=\boldsymbol f(\boldsymbol\theta)+\boldsymbol\epsilon\). M1 parameters may include its effective excitation scale, selected upper-level column density and intrinsic width. M2 forward inputs may include \(E/N\), \(n_e\), total argon density and line-of-sight length. The data and calibration determine which can be distinguished simultaneously. See [M1 count inference](../../src/arspectwin/infer/m1_counts.py) and [M2 forward interface](../../src/arspectwin/infer/experimental_m2.py).

With independent Gaussian errors, weighted least squares minimizes \(\sum_p[(f_p-y_p)/s_p]^2\). Maximum-a-posteriori fitting adds an explicitly stated parameter prior; a prior can stabilize a fit without creating independent information in the data. The experimental correlated-Gaussian interface requires \(\Sigma=\operatorname{diag}(\sigma_{\rm count}^2)+\Sigma_{\rm cal}\), including a reviewed full calibration covariance. It uses Cholesky factorization for the Gaussian negative log likelihood. Missing reviewed variances or calibration covariance do not become assumed experimental weights. See [WLS](../../src/arspectwin/infer/wls.py), [MAP](../../src/arspectwin/infer/map.py) and [experimental likelihood](../../src/arspectwin/infer/experimental.py).

Local identifiability is checked through \(J_{pj}=\partial f_p/\partial\theta_j\). Singular values of an uncertainty-scaled Jacobian reveal which parameter combinations change the spectrum and which barely do. If \(J^\mathsf T\Sigma^{-1}J\) lacks rank, a local covariance inverse is not reliable. Full rank still permits large uncertainty when small singular values or strong correlations remain. Profile scans and multistart fits probe nonlinear structure and local minima. See [local diagnostics](../../src/arspectwin/identifiability/local.py), [profiles](../../src/arspectwin/identifiability/profile.py) and [multistart](../../src/arspectwin/infer/multistart.py).

An important project finding is that “visible lines” do not imply a precisely determined effective excitation temperature. Intrinsic width may also be confounded with ILSF width. Line selection should consider **distinct upper-level energy spread**, response, overlap and counts, not peak height alone. A local Fisher result is conditional on its forward and noise assumptions, not an experimental precision guarantee. See [line-selection audit](../decisions/ADR-0022-m1-line-selection-energy-audit.md), [instrument-mismatch study](../decisions/ADR-0025-m1-synthetic-instrument-mismatch-bias.md) and [status](../progress.md).

## 7. Software architecture: where to look

The repository is a Python package with an [arspec command-line entry point](../../src/arspectwin/cli.py). Dependencies and development checks are in [pyproject.toml](../../pyproject.toml). Algorithms live under src/arspectwin, versioned inputs under configs, and methods and decisions under docs. Reports and data products go to reports or newly specified output directories. Notebooks may call package APIs but are not the sole home of an algorithm. See [repository rules](../../AGENTS.md).

| Layer | Main modules | Input → output | Main questions |
| --- | --- | --- | --- |
| Data contracts | [schemas.py](../../src/arspectwin/schemas.py), [atomic](../../src/arspectwin/atomic) | NIST/LXCat files → identified, provenance-bound snapshots | Air/vacuum wavelength, observed/Ritz values, mapping, rights |
| Kinetics | [kinetics](../../src/arspectwin/kinetics) | Topology + rates + condition → state populations | Switches, closure, rank, residual |
| Intrinsic spectrum | [spectra](../../src/arspectwin/spectra) | Populations + transitions → spectral radiance | Units, line area, shared upper states |
| Instrument | [instrument](../../src/arspectwin/instrument) | Intrinsic spectrum + instrument → expected/sample counts and masks | Response, ILSF, integration, noise |
| Batch simulation | [simulate](../../src/arspectwin/simulate) | Parameter design + forward model → arrays, manifest, data card | Seeds, QC, failure retention, hashes |
| Inference | [infer](../../src/arspectwin/infer), [identifiability](../../src/arspectwin/identifiability) | Observation + forward model → fit and sensitivity | Priors, weights, bounds, conditioning |
| Experimental boundary | [experiment](../../src/arspectwin/experiment), [gates](../../src/arspectwin/gates) | Read-only files + calibration → reviewable observations/trials | Machine checks versus human approval |

The combination of numerical array functions, validated data objects and command-line workflows keeps units and identities visible at interfaces and allows the same numerical core to serve tests, batches and future measurements. Strict schemas reject unknown fields rather than silently accepting misspelled configuration keys. See [data contracts](../../src/arspectwin/schemas.py).

## 8. Data identity, numerical checks and what tests establish

External physical data require **source, version, access date, content SHA-256 and rights status**. A hash answers “are these the same bytes?”, not “is this physically correct or applicable here?” Atomic snapshots carry NIST source and stable level/transition IDs. Rate snapshots additionally record the contributor database, cross-section hash, external Boltzmann-solver version, input/output hashes and EEDF assumptions. Human scientific review is separate. See [atomic schema](../../src/arspectwin/schemas.py), [rate schema](../../src/arspectwin/kinetics/config.py) and [review decision](../decisions/ADR-0007-physical-input-human-review-boundary.md).

Numerical and physical evidence must not be collapsed. Line area, limiting profiles, pixel integration and CPU-backend agreement are **formula/implementation tests**. Grid refinement, ILSF-tail control and throughput audits are **discretization checks**. Synthetic recovery, ablation and sensitivity are **software behavior under stated assumptions**. Only comparisons with measured lines and calibrated instruments can contribute to an **experimental physical evaluation**. One level does not automatically certify the next. See [grid convergence](../m1/m1_source_grid_convergence.md), [ILSF-tail note](simulation_ilsf_tail_accuracy.md) and [throughput audit](simulation_spectral_throughput_audit.en.md).

The steady-state linear solve requires compatible matrix rank, no materially negative populations and a small residual when the result is substituted back into \(M\boldsymbol n\). A numerically converged but invalid solution is not a spectral input. Batch execution retains success, qc_failed and model_failed records, including reasons, seeds and detector masks; failures are not silently dropped. See [steady-state solver](../../src/arspectwin/kinetics/system.py) and [batch contract](../../src/arspectwin/simulate/batch.py). Reproducible seeds make software runs repeatable; they do not make a synthetic observation experimental data.

## 9. A practical reading and execution route

First read the [short forward-physics note](forward_physics_model.en.md), then the [intrinsic-spectrum functions](../../src/arspectwin/spectra/lines.py) and [general instrument](../../src/arspectwin/instrument/general.py). Check units at each boundary: level energies and excitation scales in eV; core wavelengths in m; volume densities in m\(^{-3}\); column densities in m\(^{-2}\); reduced-field grids in Td. Counts and radiance are not the same quantity.

Next, follow the [README](../../README.md) to set up the environment and run tests. If a NIST-derived Ar I snapshot has been **legally obtained and registered locally**, generate a new M1 preview directory. The atomic path below is a placeholder, not permission to invent data:

    .venv\Scripts\arspec simulate preview-m1 configs\simulate\ar_i_m1_pre_experiment_preview_grid_checked_v0.1.1.yaml <reviewed_atomic_snapshot.yaml> configs\models\ar_i_m0_line_selection_v0.1.0.yaml configs\instruments\generic_silicon_oes_v1.yaml <new_output_directory>

The preview contains an intrinsic spectrum, detector-count plot, SI arrays and input hashes. The output directory cannot be overwritten. Artifact validation checks integrity, not physical suitability. If the atomic snapshot is unavailable, inspect the [NIST importer](../../src/arspectwin/atomic/nist.py) and [pre-experiment guide](pre_experiment_code_ready.md); do not relabel a test fixture as an argon prediction.

For M2, start with the [topology YAML](../../configs/models/ar_i_4s4p_cr_topology_v0.1.0.yaml), then read the path “[LXCat parsing](../../src/arspectwin/atomic/lxcat.py) → [external BOLSIG+ table import](../../src/arspectwin/kinetics/bolsig.py) → [rate interpolation](../../src/arspectwin/kinetics/rates.py) → [CR solve](../../src/arspectwin/kinetics/reduced.py) → [full M2 forward chain](../../src/arspectwin/simulate/m2.py).” The current synthetic M2 stress runs test interfaces and ablation, not physical Ar predictions. See the [M2 audit](../m2/m2_forward_stress_audit.en.md).

Measured data enter through a distinct route: read-only raw-file intake → human approval → precisely matched dark-frame preprocessing → instrument/electronics calibration → count variance and full calibration covariance → forward residuals → a frozen evaluation rule. Saturated, bad and cosmic-ray pixels and negative dark-subtracted counts retain explicit status; silently deleting them is not an alternative. A likelihood lacking reviewed uncertainty inputs is blocked. See [experimental intake](experimental_data_intake.md), [preprocessing](../../src/arspectwin/experiment/preprocess.py) and [likelihood decision](../decisions/ADR-0014-experimental-likelihood-boundary.md). The experimental scalar objective is not scientifically authorized by default; a debug-only switch is not an approval. See [objective guard](../../src/arspectwin/infer/experimental_objective.py).

## 10. Reading plots and fitted parameters

For a simulated plot, establish whether the vertical axis is **intrinsic spectral density**, **integrated line radiance**, **expected linear count** or **one noisy count realization**. Then inspect wavelength medium, units, line selection, response and exposure. Peak height depends on \(n_u\), \(A_{ul}\), intrinsic width, ILSF, response and pixel width; it is not a direct level-population meter. A full-well plateau is not a physical line shape. See the [preview guide](pre_experiment_code_ready.md).

For a fit, ask which pixels and masks were used, where the noise variance came from, whether parameters hit bounds, whether the Jacobian has very small singular values, how parameters move under response/ILSF perturbations, and whether failed attempts remain recorded. A small residual without these answers is insufficient for stable physical interpretation.

This project currently does **not** solve the discharge field, electron density, EEDF, spatial profiles, time evolution, radiative transfer or molecular/continuum emission self-consistently; open ionization loss in M2 is not closed. Self-absorption, impurities, geometry, uncalibrated response and an air/vacuum wavelength mismatch can all explain discrepancies with measurements. A research claim must state conditions and exclusions; it cannot be summarized as “AI-validated.” See the [M2/G2 gate](../decisions/ADR-0006-m2-g2-readiness-gate.md).

## 11. Compact glossary

| Term | Meaning here |
| --- | --- |
| Ar I | Neutral argon spectrum, not Ar II ionic emission. |
| OES | Passive observation of emitted light; not a direct electron-temperature measurement. |
| \(A_{ul}\) | Spontaneous \(u\to l\) decay probability per upper-state atom per second. |
| \(N_u\) | Sightline-integrated upper-level density, in m\(^{-2}\). |
| \(T_{\rm exc}\) | M1 effective population parameter, not automatically \(T_e\). |
| EEDF | Electron energy distribution, which affects impact rates. |
| \(E/N\) | Reduced field; \(N\) is neutral number density, and the rate-grid unit is Td. |
| CR | Collisional–radiative balance; M2 is reduced, steady and neutral-closed. |
| ILSF | Instrument line-spread function, distinct from the intrinsic line shape. |
| Identifiability | Whether parameter changes produce distinguishable observations under the assumed model and noise. |
| Content hash | Exact-file identity, not scientific or licensing approval. |

## Sources and scope

External sources checked 2026-09-22. These links support concepts and equations; they do not imply that their numerical datasets have entered the release.

1. NIST, [Atomic Spectroscopy: spectral lines and radiance](https://www.nist.gov/pml/atomic-spectroscopy-compendium-basic-ideas-notation-data-and-formulas/atomic-spectroscopy), [Spectral Line Shapes](https://physics.nist.gov/Pubs/AtSpec/node20.html), and [ASD version history](https://physics.nist.gov/PhysRefData/ASD/Html/verhist.shtml).
2. Hagelaar, G. J. M. & Pitchford, L. C. (2005), *Plasma Sources Science and Technology* 14, 722–733, [doi:10.1088/0963-0252/14/4/011](https://doi.org/10.1088/0963-0252/14/4/011).
3. Pitchford, L. C. et al. (2017), “LXCat: an Open-Access, Web-Based Platform for Data Needed for Modeling Low Temperature Plasmas,” [doi:10.1002/ppap.201600098](https://doi.org/10.1002/ppap.201600098).
4. Nikolić, M. et al. (2015), “Measurements of population densities of metastable and resonant levels of argon using laser induced fluorescence,” *Journal of Applied Physics* 117, 023304, [doi:10.1063/1.4905611](https://doi.org/10.1063/1.4905611).
5. NIST, [FLYCHK User Manual: radiative transport and optical depth](https://nlte.nist.gov/FLY/Doc/Manual_FLYCHK_Nov08.pdf).

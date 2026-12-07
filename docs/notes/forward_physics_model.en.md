# Physical model of the ArSpecTwin forward calculation

This note describes what the present code computes. The object is Ar I optical emission: assign excited-state populations, convert them to line radiation, and propagate the spectrum to detector pixels. M0, M1 and M2 share the radiation stage; they differ mainly in how the upper-state populations are specified.

## 1. From populations to radiation

For a transition \(u\to l\), the model assumes isotropic spontaneous emission and an optically thin line of sight:

\[
I_{ul}=\frac{hc}{4\pi\lambda_{ul}}A_{ul}N_u,
\qquad N_u=\int_{\rm LOS}n_u(s)\,\mathrm ds .
\]

\(I_{ul}\) is the integrated line radiance in W m\(^{-2}\) sr\(^{-1}\), \(A_{ul}\) is the spontaneous transition probability in s\(^{-1}\), and \(N_u\) is the upper-level column density in m\(^{-2}\). The \(4\pi\) factor follows from isotropic emission. This is the optically thin relation stated by [NIST](https://www.nist.gov/pml/atomic-spectroscopy-compendium-basic-ideas-notation-data-and-formulas/atomic-spectroscopy). The current M2 interface uses \(N_u=n_uL\): it assumes the supplied population density is uniform across the specified path length and does not solve a spatial transport problem. See the [line-radiance implementation](../../src/arspectwin/spectra/lines.py) and [M2 line-of-sight mapping](../../src/arspectwin/spectra/cr.py).

The integrated line area is assigned by this equation. A unit-area Voigt profile supplies its wavelength shape:

\[
I_\lambda(\lambda)=\sum_{u\to l}I_{ul}
V(\lambda-\lambda_{ul};\sigma_{ul},\gamma_{ul}),
\qquad \int V(\Delta\lambda)\,\mathrm d\lambda=1 .
\]

The Gaussian standard deviation \(\sigma\) and Lorentzian half-width \(\gamma\) are **inputs**, not widths calculated from gas temperature, pressure or electron density. One therefore cannot identify a fitted width with a particular Doppler, collisional or Stark mechanism without additional evidence. [NIST's line-shape discussion](https://physics.nist.gov/Pubs/AtSpec/node20.html) distinguishes physical from instrumental broadening. See the [intrinsic-profile implementation](../../src/arspectwin/spectra/lines.py).

Wavelengths, level energies and \(A_{ul}\) values belong in versioned, hash-bound atomic-data snapshots. [NIST ASD](https://www.nist.gov/pml/atomic-spectra-database-contents) supplies evaluated atomic data, but it does not supply the excited-state populations of a particular discharge. As the [ASD line help](https://pml.nist.gov/PhysRefData/ASD/Html/lineshelp.html) notes, relative line intensities depend on those populations. The local example selects 12 candidate Ar I lines between 696.5431 and 912.2967 nm; this is a selection, not a claim that Ar I emits nowhere else. See [project status](../progress.md).

## 2. Three population descriptions

M0 accepts \(N_u\) directly. It is useful for checking units, line areas and transition probabilities, but does not explain how a state becomes populated.

M1 allocates a specified column density among the **distinct selected upper levels** \(S\):

\[
p_u=\frac{g_u\exp[-E_u/T_{\rm exc}^{(\rm eV)}]}
{\sum_{j\in S}g_j\exp[-E_j/T_{\rm exc}^{(\rm eV)}]},
\qquad N_u=N_Sp_u .
\]

The input \(T_{\rm exc}^{(\rm eV)}\) denotes the energy scale \(k_{\rm B}T_{\rm exc}\), expressed in eV. Normalization is over the selected levels only, not the full Ar I partition function. Transitions sharing an upper level use the same \(N_u\). Changing the selected set changes the meaning of \(N_S\), so it is not the total argon density. Nor is Saha ionization equilibrium applied. M1 is an effective, deliberately constrained baseline; its excitation temperature is **not the electron temperature**. A Boltzmann population law cannot in general be assumed for a non-equilibrium discharge. Even [NIST's Saha–Boltzmann LIBS model](https://physics.nist.gov/PhysRefData/ASD/LIBS/libs-form.html) explicitly states its LTE applicability condition. See [selected-level normalization](../../src/arspectwin/spectra/atomic.py).

M2 instead solves a reduced steady-state Ar I population network. The present topology has one ground-state reservoir, four 4s states and ten 4p states. Each directed process \(i\to j\) removes \(r_{ij}n_i\) from state \(i\) and adds it to \(j\):

\[
\frac{\mathrm d\boldsymbol n}{\mathrm dt}=M\boldsymbol n,
\qquad M\boldsymbol n=0,
\qquad \sum_i n_i=n_{\rm Ar,model} .
\]

For electron-impact processes the first-order rate is \(r_{ij}=n_e k_{ij}(E/N)\), where electron density \(n_e\) and reduced field \(E/N\) are specified inputs and \(k_{ij}\) has units m\(^3\) s\(^{-1}\). The code interpolates externally produced rate tables in log–log space and rejects extrapolation; it **does not solve the electron Boltzmann equation during an M2 run**. A reviewed cross-section set and an external solver are needed to produce the rates. The original [BOLSIG+ paper](https://doi.org/10.1088/0963-0252/14/4/011) describes that calculation, while the [LXCat project paper](https://doi.org/10.1002/ppap.201600098) makes clear that datasets have distinct contributors and provenance. See [rate interpolation](../../src/arspectwin/kinetics/rates.py), [rate-matrix assembly](../../src/arspectwin/kinetics/system.py) and [reduced solver](../../src/arspectwin/kinetics/reduced.py).

The network also includes 4p→4s spontaneous emission specified by \(A_{ul}\), plus an **effective first-order 4s-to-ground relaxation** for each 4s state. That aggregate can represent condition-dependent quenching, diffusion and wall effects, but no physical default values are bundled. Stepwise 4s→4p excitation and electron-impact de-excitation have separate switches and ablation paths. Being disabled by default does not establish that they are negligible. [Nikolić and co-workers' argon measurements and kinetic analysis](https://doi.org/10.1063/1.4905611) illustrate why ground-state excitation, metastable excitation and quenching must be considered in context. The implemented solver is a **closed neutral-state network**; open ionization loss is rejected without an explicit source/ion closure. See the [topology](../../configs/models/ar_i_4s4p_cr_topology_v0.1.0.yaml) and [4s relaxation input contract](../models/effective_4s_relaxation.md).

## 3. From intrinsic spectrum to detector pixels

The general spectrometer applies a relative response \(R(\lambda)\), a wavelength-dependent, normalized pseudo-Voigt instrument line-spread function \(K\), pixel integration, exposure and count conversion. In the **implemented order**, the expected linear count in pixel \(p\) is

\[
\mu_p=tC\int_{\lambda_{p,-}}^{\lambda_{p,+}}
\left[\int K(\lambda\mid\lambda')R(\lambda')I_\lambda(\lambda')
\,\mathrm d\lambda'\right]\mathrm d\lambda+tD_p .
\]

\(C\) is an effective geometry-and-conversion factor, \(t\) is exposure, and \(D_p\) is the dark-count rate. Response precedes broadening in the code; the two operations need not commute if response varies strongly with wavelength. Calibration should establish the appropriate description of a real instrument. In stochastic mode, Poisson counting noise and Gaussian read noise are applied; optional cosmic-ray events, full-well clipping, simple nonlinearity, ADC quantization and bad-pixel masking follow. The pseudo-Voigt **instrument function** is distinct from the Voigt **intrinsic line profile**. See the [general spectrometer](../../src/arspectwin/instrument/general.py) and [detector components](../../src/arspectwin/instrument/detector.py).

The generic configuration covers 200–1100 nm with 2048 pixels and a flat relative response. These are simulation **assumptions**, not a measured silicon response or absolute calibration. Atomic wavelengths and the instrument must also use the same air/vacuum convention. See the [generic configuration](../../configs/instruments/generic_silicon_oes_v1.yaml).

## 4. Scope and present status

The equations above omit self-absorption, radiation trapping, continuum and molecular emission, spatial nonuniformity and time evolution. They do not self-consistently solve the electric field, electron density or electron energy distribution. If these effects matter, disagreement with measured spectra should not be assigned automatically to the optimizer. In particular, the NIST radiance relation assumes photons escape. Unit tests, grid-convergence checks and synthetic ablations establish numerical behavior under specified inputs, **not experimental physical validation**.

The repository currently provides an assumption-based 12-line M1 preview and a generic spectrometer. M2 has a 15-state topology, an external-rate import boundary and synthetic-network tests, but research-grade use still requires reviewed impact rates and 4s relaxation data. The [BOLSIG+ import adapter](../../src/arspectwin/kinetics/bolsig.py) now requires an explicit [Ar I topology](../../configs/models/ar_i_4s4p_cr_topology_v0.1.0.yaml), checks its atomic-snapshot ID and file hash, and takes the ground-state ID from it (currently **ar-i-ground**) without changing collision rates. This resolves the software interface mismatch, not the physical-input review. See [project status](../progress.md).

## Sources

Checked 2026-09-22. These links support the model discussion; citing them does not import their numerical data into the repository.

1. NIST Atomic Spectroscopy, [Emission Intensities](https://www.nist.gov/pml/atomic-spectroscopy-compendium-basic-ideas-notation-data-and-formulas/atomic-spectroscopy) and [Spectral Line Shapes](https://physics.nist.gov/Pubs/AtSpec/node20.html).
2. Kramida et al., [NIST Atomic Spectra Database, version 5.12](https://physics.nist.gov/PhysRefData/ASD/Html/verhist.shtml), and [ASD Spectral Lines Help](https://pml.nist.gov/PhysRefData/ASD/Html/lineshelp.html).
3. Hagelaar, G. J. M. & Pitchford, L. C. (2005), “Solving the Boltzmann equation to obtain electron transport coefficients and rate coefficients for fluid models,” *Plasma Sources Science and Technology* 14, 722–733, [doi:10.1088/0963-0252/14/4/011](https://doi.org/10.1088/0963-0252/14/4/011).
4. Pitchford, L. C. et al. (2017), “LXCat: an Open-Access, Web-Based Platform for Data Needed for Modeling Low Temperature Plasmas,” *Plasma Processes and Polymers*, [doi:10.1002/ppap.201600098](https://doi.org/10.1002/ppap.201600098).
5. Nikolić, M. et al. (2015), “Measurements of population densities of metastable and resonant levels of argon using laser induced fluorescence,” *Journal of Applied Physics* 117, 023304, [doi:10.1063/1.4905611](https://doi.org/10.1063/1.4905611).

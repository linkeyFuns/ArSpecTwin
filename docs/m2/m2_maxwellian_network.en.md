# Maxwellian inverse collisions and collision–radiation reference networks

Step153, 2026-10-21. [中文版](m2_maxwellian_network.zh.md).

## Delivered connection

The14 stage152 ground-excitation coefficients now become first-order ne·k processes.
Fourteen Maxwellian detailed-balance inverse processes join the29 stage1514p→4s
radiative branches, yielding15 states and57 processes. Inverse collisions and radiation
have independent switches. Old BOLSIG/E–N contracts, topology, defaults and gates are unchanged.

Nine explicit reference conditions combineTe=1,3,5 eV andne=10¹⁵,10¹⁶,10¹⁷ m⁻³. Three
networks per condition—pairs+radiation, inverse-off and collision-pairs-only—produce27
matrix assemblies. The full restricted and collision-only networks each receive one
normalized-population solve, totaling18. The actual run took2.699425 s.

These are finite numerical reference conditions, not a device operating range. Solving
with total-density basis1 m⁻³ yields fractions, not actual absolute densities. No spectrum
was generated. **Numerical closure does not establish complete physical closure.**

## 1. Detailed balance and the energy convention

For ground g and excited level u under Maxwellian electrons,

\[
k_{u\to g}=k_{g\to u}\frac{g_g}{g_u}
\exp\!\left(\frac{E_u-E_g}{T_e}\right),\qquad R_{i\to j}=n_e k_{i\to j}.
\]

Energies andTe are in eV, k in m³/s and R in s⁻¹. The g values are statistical weights.
The relation is described in [CHIANTI's official theory guide, Eq14](https://www.chiantidatabase.org/cug.html);
no CHIANTI atomic dataset is used. Ar I groundJ=0 gives referenceg_g=1; the zero energy
andJ are listed in the [NIST Ar I level table](https://physics.nist.gov/PhysRefData/Handbook/Tables/argontable5.htm).
The API still requires an explicit ground weight.

The bound atomic snapshot supplies every inverse-process gap, withE_g=0. Puech nominal
thresholds are not shifted and stage152 excitation integrals are unchanged. Each pair
records nominal threshold minus atomic gap; the largest absolute offset is0.00114387 eV,
within the inherited0.01 eV mapping tolerance. This is a data-interface approximation,
not proof of identical energies. Cross sections were not corrected or reintegrated.

Evaluation useslog(k_up)+log(g_g)-log(g_u)+ΔE/Te to avoid intermediate exponential
overflow; unusable final coefficients are rejected. The inverse rate is inferred under
a distribution assumption, not independently measured. Do not apply this relation directly
to arbitrary non-Maxwellian EEDFs or relabel the result as an E/N rate.

## 2. Network structure and matrix direction

```mermaid
flowchart LR
    G[Ground reservoir\ng=1] -->|4 ne·k_up| S[Four4s levels]
    G -->|10 ne·k_up| P[Ten4p levels]
    S -->|4 ne·k_down\nswitchable| G
    P -->|10 ne·k_down\nswitchable| G
    P -->|29 A_ul\nindependent switch| S
    S -. not included here .-> X[Resonance radiation, trapping, wall and quenching]
```

The existing convention isdn/dt=M n: columns are source states, off-diagonal entries
add to target states, and the same rate is subtracted from the source diagonal. Every
process remains within the network, so each column sums to zero. Electron density is
applied once; radiativeA is not multiplied byne. Ground-directed4p deexcitation is not
misclassified as4p→4s.

| New file | Responsibility |
|---|---|
| `src/arspectwin/kinetics/maxwellian_network.py` | Detailed balance, complete coefficient coverage, energy-offset records, switches and assembly |
| `workflows/build_m2_maxwellian_network.py` | Sealed-input loading, nine conditions, independent balance checks and saved evidence |

The parent artifact and its sources must pass inspection. Accepted inputs have explicit
Maxwellian identity, m³/s units and aTe axis; the atomic file must match its bound identity.
Only exact saved temperatures are accepted, without implicit interpolation. Existing
effective4s return snapshots and general RateProcess interfaces remain available; no
arbitrary default closure rates are supplied.

## 3. Independent reference limits

**Collision pairs only.** With radiation disabled, equilibrium must recover
n_u/n_g=(g_u/g_g)exp(-ΔE/Te). This tests signs, weights, directions and density scaling;
it does not assert thermal equilibrium for a radiating real discharge.

**Pairs plus4p→4s radiation.** The restricted structure permits independent elimination:

\[
\frac{n_p}{n_g}=\frac{n_e k_{gp}}{n_e k_{pg}+\sum_sA_{ps}},\qquad
\frac{n_s}{n_g}=\frac{n_e k_{gs}+\sum_pA_{ps}(n_p/n_g)}{n_e k_{sg}}.
\]

Fractions are then normalized to sum to1. This cascade expression does not call the
matrix solver again. Of the27 matrices, only18 uniquely solvable reference variants
receive population solves.

| Actual check | Maximum over nine cases, or result |
|---|---:|
| Collision-only fractions versus Boltzmann, relative | 3.37508×10⁻¹⁴ |
| Restricted full fractions versus cascade balance, relative | 8.21565×10⁻¹⁵ |
| Column-sum residual / largest absolute column-sum scale | 2.74880×10⁻²² |
| Pairs+radiation matrix rank | 14 in all cases |
| Inverse-off matrix rank | 11 in all cases |

For15 conserved states and one total-density constraint, rank14 is required for a
unique normalized steady state. Without inverse processes the four4s states become
absorbing endpoints. Their undetermined shares are not hidden using tiny artificial
rates or arbitrary extra population constraints.

![Network and restricted reference populations](../../reports/m2_maxwellian_network_20261021_v0.1.0/network-reference.png)

The matrix and bottom panels useTe=3 eV,ne=10¹⁶ m⁻³; the upper-right panel fixes the same
ne. Matrix color represents signedlog10(1+|M|/(1 s⁻¹)): positive inflow is red and negative
diagonal loss blue. Labels4s1…4p14 indicate software state order, not Paschen terms;
stable IDs are saved in JSON/NPZ.

## 4. Computable fractions do not prove physical adequacy

Atne=10¹⁶ m⁻³ the restricted model gives:

| Te / eV | Ground | Sum of four4s states | Sum of ten4p states |
|---:|---:|---:|---:|
| 1 | 0.999870563 | 1.29436526×10⁻⁴ | 2.11633540×10⁻¹² |
| 3 | 0.710519504 | 0.289480482 | 1.48701459×10⁻⁸ |
| 5 | 0.301448547 | 0.698551408 | 4.49940428×10⁻⁸ |

The large4s fraction at5 eV illustrates why a unique positive solution is not itself
an accurate discharge prediction. Missing processes include4s resonance radiation,
radiation trapping, wall loss/quenching,4s→4p stepwise excitation and ionization/recombination.
They are excluded from this reference, not declared physically zero or unimportant.
Inverse collisions do not replace them or establish full M2 validation.

## 5. Checks, artifacts and next step

Thirty new tests were observed failing before implementation. With relevant integral,
solver and effective-return contracts,82 scoped tests passed in16.37 s. Ruff passed on
four files and strict typing on two new sources. Independent review found no Critical or
Important issue. It checked all nine saved matrices/fractions and reconstructed matrices
from excitation coefficients, detailed balance and original radiative branches: maximum
absolute difference9.38×10⁻¹³ s⁻¹, relative to each matrix's largest entry2.07×10⁻²⁰.
Narrow diagnostics for non-unit ground weight and both switches off passed; persistent
test cases for those paths remain optional, not freeze blockers.

Read-only artifact checks reconstructed nine matrices exactly from513 process-CSV rows;
135 fraction rows matched arrays elementwise and126 pair records retained derivation
metadata. Ten files/20 bound sources/ten NPZ fields were checked, and the PNG viewed.
All126 historical files pinned before execution retain their hashes. No full-suite repeat
was performed: the two unattributed failures in the interrupted stage152 full-suite attempt
remain an outstanding qualification. Scoped success does not establish full-suite success.

The actual command was:

```powershell
./.venv/Scripts/python.exe -B -X utf8 -m workflows.build_m2_maxwellian_network reports/m2_maxwellian_network_20261021_v0.1.0
```

That directory now exists; a future run must choose a fresh destination. Outputs comprise
JSON, process/pair/fraction CSVs, matrix/fraction NPZ, PNG/SVG, bilingual summaries and a
manifest. See the [saved report](../../reports/m2_maxwellian_network_20261021_v0.1.0/results.en.md)
and [execution receipt](../../reports/m2_maxwellian_network_evidence_20261021_v0.1.0/execution-receipt.json).
No raw cross sections were downloaded or copied; contributor restrictions and review
boundaries remain in force.

Project position: reference coefficients now drive a switchable network and restricted
steady-state fractions. Next connect the population-to-intrinsic-spectrum interface with
explicit scope labels, while adding4s resonance and other closure mechanisms as separately
sourced inputs. The current network is not a complete real-discharge model.

# M2 stepwise-excitation interface and independent-source audit

Stage156, 2026-10-21. [中文版](m2_stepwise_interface.zh.md).

## 1. Delivery and boundary

This stage implements independent4s→4p electron-excitation/Maxwellian-inverse attachment
and a hash-bound rate-CSV loader. New directions have separate switches; declared subsets
and complete4s–4p coverage are distinguished. Missing coefficients are never filled with zero.

The interface addresses stage155's ground-fed-only4p structure, but **no new physical
stepwise coefficients were imported into the argon reference**. Local Puech data contain
ground-state excitation only; literature leads have not yet become mapped, applicability-
checked numerical inputs. Deliverables are working code, input contracts and source
inventories, not new physical prediction spectra. Stage155's nine spectra remain unchanged.

```mermaid
flowchart LR
    A[Independently sourced state-resolved cross sections] -. Numerical acquisition/checks pending .-> B[Rates for a specified EEDF]
    B --> C[New: CSV/provenance identity, units, Te, states and coverage]
    C --> D[New: stepwise ne*k_up]
    C --> E[New: Maxwellian paired k_down]
    D --> F[Existing 15-state network]
    E --> F
    F --> G[Existing population/spectrum/instrument chain]
```

No new cross-section integrator is implemented here. The existing explicit-PDF method
can later be reused, but excited initial states, physical thresholds and the cross-section
energy axis must remain explicit; relabeling a ground-excitation record is not a mapping.

## 2. Physics and potential line-ratio changes

For4s state s and4p state p, excitation contributes ne·ns·ksp and deexcitation returns
ne·np·kps. For Maxwellian electrons, with energies/Te in eV:

\[
k_{p\to s}=k_{s\to p}\frac{g_s}{g_p}
\exp\!\left(\frac{E_p-E_s}{T_e}\right),\qquad R=n_e k.
\]

See the detailed-balance convention in section6.2 of the [official CHIANTI guide](https://www.chiantidatabase.org/cug.html).
Only the relation is referenced; no CHIANTI data are imported. The lower weight is that
of the selected4s state, not a universal ground weight1. The gap is Ep−Es, not the
much larger ground-to4p threshold. Declared atomic gaps must match the bound snapshot
within an absolute10⁻⁸ eV.

Without other4p couplings, balance becomes:

\[
\frac{n_p}{n_g}=
\frac{n_e k_{gp}+\sum_s(n_s/n_g)n_e k_{sp}}
{n_e k_{pg}+\sum_s A_{ps}+\sum_s n_e k_{ps}}.
\]

State-dependent feed and return remove the requirement that every4p state scale with
one common ground fraction. A synthetic small-system test verifies changed relative4p
populations, not the magnitude of an actual Ar line-ratio change. Not every possible
set of added rates must change every ratio.

Processes move atoms between s and p, preserving column-sum conservation. The collision-
only limit recovers Boltzmann ratios. Electron-collision candidate pairs are not filtered
by E1 radiative selection rules. The4×10=40 inventory is a set of potential state pairs,
not40 certified nonzero cross sections or40 radiative lines.

## 3. Two unrelated counts of forty

The bound local Puech export has42 processes: one elastic,40 ground-origin excitation
and one ionization. Each excitation's literal initial target is`Ar`, not an excited
`Ar(4s...)` target. Separately, four4s and ten4p levels yield40 candidate stepwise pairs.
The sets are different. Verified local numerical stepwise coverage is0; unknown is not zero.

Three checked source leads are retained:

| Source | Confirmed scope | Not claimed here |
|---|---|---|
| [Boffard et al., PRA59,2749(1999)](https://journals.aps.org/pra/abstract/10.1103/PhysRevA.59.2749) | Official abstract reports two-metastable excitation into eight of ten4p levels | No acquired/checked channel tables or complete40-pair coverage |
| [LXCat project paper, section4.16](https://nl.lxcat.net/notes/index.php?download=lxcat_team24) | Historical NGFSRDW description includes resonance4s→4p fine-structure data | Current downloadable inventory, threshold quality and complete coverage unverified |
| [INPTDAT electron-collision-rate metadata](https://www.inptdat.de/dataset/extended-reaction-kinetics-model-non-thermal-argon-plasmas-and-its-test-against-24) | 261 rates from a multi-term Boltzmann calculation, tabulated against mean electron energy | Not relabeled as Maxwellian Te or used as coefficients in this stage |

A general non-Maxwellian distribution cannot be reduced to Maxwellian Te using its
mean energy alone. The loader rejects mean-energy/E/N axes rather than converting them.
Only publicly accessible source scope was checked; access restrictions were not bypassed,
and figures were not guessed into cross sections.

The [candidate inventory](../../data/manifests/ar_i_stepwise_source_candidates_stage156_v0.1.0.yaml)
does not certify numerical completeness or40-pair coverage. Inherited raw-data rights remain.

## 4. Network integration

| New module | Responsibility |
|---|---|
| [stepwise_4s4p.py](../../src/arspectwin/kinetics/stepwise_4s4p.py) | Pair inventory, explicit k validation, inverse relation, switches and matrix attachment |
| [stepwise_input.py](../../src/arspectwin/kinetics/stepwise_input.py) | Manifest/CSV/atomic identity, all-row checks, exact Te selection and connected attachment |
| [Source-audit workflow](../../workflows/build_m2_stepwise_input_audit_units.py) | Local classifications, pair inventory, JSONSchema and empty template; no science replay |

Each`add_stepwise_pairs`record supplies a unique ID, lower/upper IDs, atomic gap and
positive finite k in m³/s. Repeated state pairs are rejected even under a different ID.
Zero rates are also rejected by this version's contract; they cannot represent both
unknown input and independently established zeros.

`declared_subset`allows an explicitly nonempty subset and returns missing pairs.
`complete_4s4p`requires every candidate pair. Neither fills missing coefficients. New
upward/downward switches leave existing radiation/ground processes alone; disabling
both preserves the baseline matrix elementwise.

When the baseline retains typed ground-pair metadata, Te/ne, atomic gaps and weights
are cross-checked, as are existing radiative IDs, endpoints and A values. Review exposed
the same-ID/different-atomic-definition case; failing regressions now cover its rejection.
Bare networks without retained metadata remain the caller's responsibility. The existing
base type cannot recover full atomic source/configuration/wavelength identity. Bare
caller-created coefficients do not establish source provenance.

## 5. File contract

The fixed CSV header is:

```text
process_id,lower_level_id,upper_level_id,electron_temperature_eV,atomic_gap_eV,rate_coefficient_m3_s
```

Every row is checked, including temperatures not selected in the current call. One ID
must identify the same pair across temperatures. Only exact stored Te values are selected;
there is no interpolation, extrapolation, unit guessing or fuzzy level matching.

`StepwiseRateManifest`YAML binds atomic/CSV SHA-256 identities and declares Maxwellian,
the`electron_temperature_eV`axis,`m3/s`, coverage mode, source reference, derivation,
data category, review declaration and redistribution declaration. The exported JSONSchema
lists all fields. Hashes establish byte identity, not scientific accuracy or release permission.

By default,`load_stepwise_rate_selection(..., require_source_review=True)`accepts only
`source_supported`and`reviewed`declarations. Synthetic/unreviewed inputs require an
explicit nonphysical-policy override; their review flag remains false and attachment
also rejects them by default. **These are supplier declarations, not automatic human
approval**. Relabeling a test fixture cannot make it a genuine physical source. All test
values remain software fixtures and do not enter physical outputs.

`attach_stepwise_selection`uses the loaded atomic snapshot, Te, coverage and coefficients
together, with no second Te argument. Existing population and spectrum APIs can follow;
this stage's actual output does not execute that path with real stepwise data.

## 6. Outputs and checks

The [saved result](../../reports/m2_stepwise_input_audit_20261021_v0.2.0/results.en.md) includes
the pair inventory,42 local process descriptions, input schema, header-only CSV template,
candidate snapshot and bilingual result notes. The empty template is not runnable data;
the loader rejects it. Inventory k cells remain blank, not zero.

The final inventory is v0.2.0. Saved-output inspection found that the old LXCat process
object stores elastic mass ratio in its generic`threshold_eV`attribute, causing a unit
mislabel in the initial inventory. The successor exports a separate dimensionless mass
ratio for ELASTIC/EFFECTIVE and leaves their energy threshold empty. Original v0.1.0
and its source identity are retained; its elastic threshold column is superseded.
No rate integration or population calculation is involved in this correction.

The final formal inventory run took0.210358 s, with nine files and twelve source
bindings. Independent saved checks cover all40 gaps/weights,42 process classifications
and the empty template. All202 pre-execution protected hashes remain unchanged. Candidate
gaps span1.07894414–1.9315324 eV. Population/average/spectrum/fit/noise counters are all zero.

From the root, choose a nonexistent output directory:

```powershell
./.venv/Scripts/python.exe -B -X utf8 -m workflows.build_m2_stepwise_input_audit_units reports/my_stepwise_input_audit_v0.1.0
```

Existing paths and nested frozen results are protected. The workflow's`inspect`verifies
saved identities without population or spectral computation. Runtime/inventory details
are recorded in the [execution receipt](../../reports/m2_stepwise_input_evidence_20261021_v0.1.0/execution-receipt.json).

Scoped tests cover weights/gaps, conservation, collision equilibrium, changed relative
populations, switches, repeated/missing pairs, mixed Te/ne, byte drift, distribution/
unit/axis declarations, synthetic-review policy, unselected-row errors, protected outputs
and tamper detection. Synthetic-system line ratios are not pre-experiment Ar predictions.
Final verification:101 scoped tests in12.73 s, including47 new cases; Ruff/format on
seven files and strict typing on four production sources passed. Follow-up review found
no remaining blocker. The receipt records full scope and saved checks. Historical
whole-suite failures remain; the whole suite was not rerun or declared passing.

## 7. Progress and next work

M1's code-ready chain and M2's restricted forward/resonance-loss results remain intact.
Stepwise excitation is now a usable input/assembly capability, rather than a planned
interface, but real numerical Ar stepwise data have not been imported. Defaults remain
unchanged, and previous spectra were not regenerated.

Next prioritize available NGFSRDW and measurement tables, explicitly checking states,
thresholds and energy ranges. A verified subset can already be attached and compared;
do not wait for all40 pairs or call a subset complete4s closure. Mean-energy Boltzmann
rates remain a separate path, not a relabeled Maxwellian table.

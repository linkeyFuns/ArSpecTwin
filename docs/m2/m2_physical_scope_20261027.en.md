# Neutral-argon coverage update and data-completion priorities

2026-10-27 · J1–J3 · [中文](m2_physical_scope_20261027.zh.md)

This is an incremental update to the [25 October coverage report](m2_physics_coverage_20261025.en.md), preserving that report and frozen results. The project supports conditional forward spectra, local temperature comparisons, mechanism accounts and controlled interventions. The next useful step is to verify state-resolved data for dominant lines before expanding mechanisms or parameter scans.

This slice inventories existing sources and results. It performs no new rate averaging, CR solves, forwards or fits. Priorities below are research recommendations, not new quality gates or physical approval of candidate inputs.

## 1. Actual network: 139 registered directed processes

Both saved baseline policies, `zero_onset` and `clipped_table`, use ground + four 4s + ten 4p states. All 24 H2 intervention cases retain this topology.

| Family | Forward | Reverse | Boundary |
|---|---:|---:|---|
| Ground↔4s electron collisions | 4 | 4 | Maxwellian detailed balance for reverse rates |
| Ground↔4p electron collisions | 10 | 10 | Does not supply higher-state cascades |
| 4s↔4p stepwise collisions | 34 | 34 | 34 of 40 state pairs included |
| Electron mixing among 4s states | 6 | 6 | Complete six-pair topology, retained source policies |
| Selected 4p→4s optical radiative branches | 29 | — | Known branch sum, not lifetime completeness |
| Two 4s resonance→ground net radiative returns | 2 | — | Prescribed escape factor β times A |
| Total | **139 directed processes** | | Closed neutral-state transfers |

The four raw 4s→4p exports contain 39 stepwise pairs: 34 included and five excluded for missing threshold intervals. One further Cartesian pair is absent from these exports. The six mixing pairs are separate from those 39 labels.

The conditional system solves `M f = 0`, `Σf = 1`. Electron density, total neutral-argon density, β and path length are prescribed externally. There is no ion, charge or electron-energy closure. Registration does not imply 139 nonzero rates at every condition.

## 2. Six explicit stepwise gaps and their line associations

![Stepwise coverage](../../reports/m2_physical_scope_20261027_v0.1.0/stepwise-coverage.png)

I means included; T means no samples between the declared threshold and first energy point; A means absent from the bound exports. Columns are 4p upper states and rows are 4s lower states. The 34/40 count is coverage, not 85% physical accuracy.

| Missing 4s→4p pair | Declared threshold/eV | First sample/eV | Current treatment |
|---|---:|---:|---|
| 1s3→2p9 | Unavailable | Unavailable | Absent from bound export; no invented rate |
| 1s2→2p10 | 1.079 | 1.100 | Missing threshold interval; excluded |
| 1s3→2p6 | 1.449 | 1.450 | Same |
| 1s3→2p4 | 1.559 | 1.560 | Same |
| 1s4→2p5 | 1.649 | 1.650 | Same |
| 1s4→2p4 | 1.659 | 1.660 | Same |

Declared thresholds and snapshot energy gaps are distinct fields in the [stepwise ledger](../../reports/m2_physical_scope_20261027_v0.1.0/stepwise-ledger.csv). A 0.001 eV missing interval does not bound a rate or line error. No omitted rate was calculated here; the existing two-policy comparison does not restore excluded pairs.

| Dominant line/nm | Upper state | Included 4s feed pairs | Specific gap |
|---|---|---:|---|
| 811.5311 | 2p9 | 3/4 | 1s3→2p9 absent from the export |
| 751.4652 | 2p5 | 3/4 | 1s4→2p5 missing threshold interval |
| 750.3869 | 2p1 | 4/4 | None in this inventory; other mechanisms remain limited |

Local numerical provenance is the four 2026-10-22 exports bound by the [NGFSRDW manifest](../../data/manifests/ar_i_ngfsrdw_stage157_v0.1.0.yaml). Human review and threshold validation remain false. Raw cross-section arrays are not reproduced or redistributed. The official LXCat review describes NGFSRDW provenance and near-threshold limitations; it supplies neither missing entries nor validation of local onset policies. [Official LXCat review](https://nl.lxcat.net/notes/index.php?download=lxcat_team24)

## 3. One unresolved radiative candidate; A remains unknown

![Radiative necessary-condition screen](../../reports/m2_physical_scope_20261027_v0.1.0/radiative-screen.png)

Of 40 upper/lower combinations, 30 pass the E1 J necessary-condition screen. The bound snapshot contains 29 selected branches. The remaining candidate is **2p5(J=0)→1s2(J=1)**, sharing the upper state of 751.4652 nm. Neither the bound snapshot nor its local NIST export provides a matching transition. The [candidate inventory](../../reports/m2_physical_scope_20261027_v0.1.0/data-gaps.json) keeps `einstein_A_s=null` and `wavelength_nm=null`.

This is a source-verification lead, not a confirmed missing physical loss. J compatibility is necessary for E1 but does not establish strength; configuration/term mixing and matrix elements matter. Failing this J test also does not exclude every higher-order radiative mechanism. [NIST line documentation](https://physics.nist.gov/PhysRefData/ASD/Html/lineshelp.html)

The independent check cross-references energies and state identities. Thirty-four NIST rows have blank or annotated energy fields; none has the target configuration/J identity. Unparsed entries were not counted as evidence of absence. The conclusion is restricted to **not found in this bound export**, not absence from all NIST data or nature.

The existing A sum is a sum of known selected branches. A further branch, if established, could change upper-state loss and branching, but its importance cannot be quantified without reliable A or lifetime/branch evidence. No value was inserted to make the count 30.

## 4. Temperature extension and interventions: what is established

```mermaid
flowchart LR
    A["Saved Te=1/2/3/4/5 eV library"] --> B["Direct 2.5 eV forward"]
    B --> C["Direct 2.25/2.75 nodes and 2.5 holdout"]
    C --> D["Line residuals → upper states → 4s donors"]
    D --> E["24 controlled 4s-mixing interventions"]
    E --> F["Bilingual read-only saved-result platform"]
    F --> G["This update: six stepwise gaps + one radiative candidate"]
    G --> H["Proposed: state-resolved source verification"]
```

The previous recommendation for a noninteger-temperature direct forward is complete: 2.5, 2.25 and 2.75 eV have actual full-network results. The default integer-temperature entry has not become an arbitrary continuous-Te interface. Local comparisons do not establish reliable inversion throughout Te/ne/β space. [Local temperature report](m2_local_temperature_nodes.en.md)

In saved H results at Te=2.5 eV, mixing multiplier 0.8 raises the 811 line integral by 10.42–12.00%; multiplier 1.25 lowers it by 8.63–10.04%. Changes in 750/751 are at most 0.277%. None of 32 nonbaseline orderings reverses its corresponding baseline preference: fixed brightness prefers 2.25 eV and profiled brightness 2.75 eV. Both candidates differ from the 2.5 eV query. These are intervention responses and relative preferences, not temperature-recovery accuracy. [Intervention results](m2_mixing_perturbation_results.en.md)

These results motivate attention to 811's 4s feed coupling. They do not establish that omitted stepwise channels, walls or quenching are negligible. Weak 751 response to this intervention does not certify its input or radiative inventory.

## 5. Applicability boundaries

| Layer | Current treatment | Not established |
|---|---|---|
| Electron kinetics | Maxwellian averages and corresponding reverse detailed balance | Transferability to arbitrary EEDFs |
| Populations | Zero-dimensional steady 15-neutral-state model, external conditions | Ion chemistry, self-consistent ne, time/space evolution |
| Resonance radiation | Two prescribed βA net returns | Radiative transport or OES self-absorption solution |
| Optical emission | 29 selected 4p→4s branches and existing profiles | Higher 3d/5s/5p cascades or complete lifetime losses |
| Collisions/losses | Present electron network | Physically zero walls, heavy-particle quenching, recombination or 4p mixing |
| Instrument | Current source 640–1200 nm, detector 650–1100 nm, generic response/pixels | Full OES coverage or calibration to a particular instrument |
| Parameter comparison | Conditional local solutions, brightness profiling, raw SSE | Global optimum, confidence intervals or experimental accuracy |

Historical “optical cascade” accounts refer to included 4p→4s return, not implemented higher-state cascades. No pressure-validity interval is assigned from this audit.

Direct excitation and apparent emission cross sections must be distinguished: the latter can already include cascades. The cited argon study discusses dataset completeness and condition-dependent losses; its operating boundaries are not transferred here. [Chung et al., 2021, Population Kinetics Modeling of Low-Temperature Argon Plasma](https://www.mdpi.com/2218-2004/9/4/100)

## 6. Recommended order: source closure before mechanism expansion

1. **Verify state-resolved inputs for dominant upper states.** Seek sources for all six missing pairs, prioritizing 811's 1s3→2p9 and 751's 1s4→2p5. Check whether reliable A, branching or lifetime evidence exists for 2p5→1s2. Produce a reviewable candidate package with source/version, state identifiers, units, energy convention, threshold coverage, uncertainty and permission. Preserve unknowns; do not zero-fill, borrow neighboring states or interpolate solely because a gap is small.
2. **Compare models only after inputs have support.** Keep candidates alongside the frozen baseline. Make reverse construction, upper-state loss and branching internally consistent. Start with targeted impact comparisons; do not automatically expand the temperature library or double-count apparent emission and explicit cascades.
3. **Then consider 4s quenching/wall closure.** Specify products, units and gas/wall conditions. Return to ground is an internal transfer; true particle removal requires sources/particle balance and cannot simply inherit closed normalization. Do not tune away unknown inputs.
4. **Advance EEDF, transport and higher levels when evidence warrants it.** Non-Maxwellian extensions need compatible EEDF-weighted forward/reverse cross sections, not a reused Maxwellian rate ratio. BOLSIG+ offers a separate EEDF/rate solver; it was neither integrated nor run here. [Official BOLSIG+ description](https://www.bolsig.laplace.univ-tlse.fr/)

These recommendations add no acceptance thresholds and grant no input promotion. Sol with high reasoning is recommended for source verification. This slice does not expand scans or change physical inputs automatically.

## 7. Executed evidence, recovery and unverified work

Working directory: project root. Python executable: `.venv-engineering-20261023/Scripts/python.exe -B -X utf8`. Set `PYTHONPATH` to the root before either report script.

| Actual check | Result | Coverage/limits |
|---|---|---|
| `python reports/m2_physical_scope_20261027_v0.1.0/audit.py` | Exit 0 | 458 sources, nine outputs, both 139-process policies, 24 intervention topologies, 40 stepwise/40 radiative cells |
| `python reports/m2_physical_scope_verification_20261027_v0.1.0/verify.py` | Exit 0 after repair | Independent 39 raw labels, both 40-cell inventories, source/output hashes and preserved unknowns |
| Ruff and format checks on both report scripts | Passed | Not a substitute for physics validation or production tests |
| Actual visual inspection of both PNGs | Completed | Readable labels, legends and target wavelengths; SVGs also supplied |

The first independent run failed on Decimal parsing of annotated NIST energies. The [failure record](../../reports/m2_physical_scope_verification_20261027_v0.1.0/initial-error.json) is retained. Target-state cross-checking repaired the report verifier without changing raw data or scientific results. Import ordering, variable naming, loop closure and formatting findings were fixed before finalization; no ignores or quality gates were added.

Log synchronization initially hit an overbroad historical-task-label duplicate assertion. Checking the exact new record completed synchronization while retaining old rows. [Recovery record](../../reports/m2_physical_scope_verification_20261027_v0.1.0/log-update-error.json)

Artifacts: [audit identity/provenance](../../reports/m2_physical_scope_20261027_v0.1.0/audit.json), [independent verification](../../reports/m2_physical_scope_verification_20261027_v0.1.0/verification.json), [machine-readable gaps](../../reports/m2_physical_scope_20261027_v0.1.0/data-gaps.json), [radiative ledger](../../reports/m2_physical_scope_20261027_v0.1.0/radiative-ledger.csv), [literature access record](../../reports/m2_physical_scope_20261027_v0.1.0/literature.json). Only the publisher abstract of the 2006 APS paper was checked for metastable-to-higher-p scope; its full numerical tables were not obtained. [Publisher abstract](https://journals.aps.org/pra/abstract/10.1103/PhysRevA.74.012715)

No production code, services or prior frozen artifacts were modified, and no new scientific calculations ran. Pytest, mypy, full-suite tests, CI and new experimental comparisons were not run; previous tests are not claimed as current evidence. No automatic commit/push, merge, publication or automation recreation.

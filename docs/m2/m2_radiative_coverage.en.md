# M2 radiative-loss inputs: observation selection versus kinetic branches

Step151, 2026-10-21. [中文版](m2_radiative_coverage.zh.md).

## Delivered result

A new branch-comparison module and one-shot workflow have processed the local NIST ASD
5.12 export. The candidate contains29 Ar I 4p→4s transitions, compared with24 in the
650–950 nm baseline. All14 level records are identical and every original transition,
including values and provenance, is retained unchanged. No default input or old topology
was replaced. This is physical-input preparation, not a new CR solve or simulated spectrum.

## Physical reason

A schematic upper-level balance is

\[
\frac{dn_u}{dt}=S_u+\sum_{v\ne u}R_{v\to u}n_v
-n_u\left(\sum_l A_{ul}+\sum_{v\ne u}C_{u\to v}+\cdots\right).
\]

Here S is a separately represented source, R denotes other incoming transfers and C
collisional losses; an implementation must count each process once. A spontaneous decay
depletes the upper level even if its photon lies outside the observation window.
Statistical equilibrium includes both radiative and collisional processes; see the
[official CHIANTI user guide](https://www.chiantidatabase.org/cug.html).
Only the equation structure is cited; no CHIANTI atomic dataset was used.

```mermaid
flowchart LR
    N[Same raw NIST export] --> K[Kinetic candidate branches\nincluding out-of-window decays]
    N --> W[Observation selection\n650–950 nm]
    K --> L[Known radiative loss sum ΣA]
    L --> P[Future CR population solve]
    P --> S[Intrinsic spectrum]
    W --> S
    S --> I[Instrument response and pixel integration]
```

Earlier M1 calculations prescribe populations or parameterized line strengths before
forming the in-window spectrum. This finding does not automatically invalidate those
results. M2 solves populations from rates and therefore needs a separate loss inventory.

## Data and numerical findings

The raw file is `data/raw/nist_asd_ArI_nist_export_20260911.txt`, retrieved2026-09-11,
not downloaded again today. The filter changes from observed wavelengths in650–950 nm
to600–1500 nm, permitting a Ritz wavelength where no observed value exists. Selection
remains restricted to4p→4s; retained level and transition records are unchanged.

| Added air wavelength / nm | Wavelength kind | A / s⁻¹ | A reference | Baseline exclusion |
|---:|---|---:|---|---|
| 747.11636 | Ritz, no observed value | 22,000 | T5223 | Observed-only filter |
| 965.7786 | Observed | 5,400,000 | T5223 | Beyond950 nm |
| 978.4503 | Observed | 1,470,000 | T5223 | Beyond950 nm |
| 1047.0054 | Observed | 980,000 | T5223 | Beyond950 nm |
| 1148.8109 | Observed | 190,000 | T1242n | Beyond950 nm |

The JSON and candidate YAML preserve reference/accuracy codes and both level IDs.
Accuracy codes were not converted into invented percentage uncertainties. A Ritz value
is derived from level energies, not a newly measured line. The
[NIST Ar I persistent-line table](https://physics.nist.gov/PhysRefData/Handbook/Tables/argontable3.htm)
also lists the965.7786 nm branch. All numbers here use the local ASD5.12 snapshot rather
than mixing its A values with the handbook version.

| Affected upper energy / eV; J | Baseline known ΣA / s⁻¹ | Candidate known ΣA / s⁻¹ | Added A / candidate known ΣA |
|---|---:|---:|---:|
| 12.90701530;1 | 18,900,000 | 25,470,000 | 25.795053% |
| 13.09487256;2 | 30,800,000 | 32,270,000 | 4.555315% |
| 13.28263902;1 | 33,130,000 | 33,152,000 | 0.066361% |

The remaining seven4p upper-level sums are unchanged. The percentage denominator is
the candidate's known sum, **not a proven complete physical loss rate, population error
or experimental precision**. Its reciprocal is not an established complete lifetime.
Only an isolated steady-state, fixed-source, radiative-only approximation gives n≈S/ΣA;
no populations were calculated using that approximation or a full CR solve here.

![Known upper-level radiative losses](../../reports/m2_radiative_coverage_20261021_v0.1.0/radiative-losses.png)

Left: baseline, candidate in-window and full candidate sums. Right: the newly admitted
fraction of the candidate known sum. A wider filter on the same export does not prove
branch completeness. Effective4s→ground closure was not addressed in this step.

## Implementation and saved evidence

- `src/arspectwin/kinetics/radiative_coverage.py` requires identical sources/levels and an
  exact superset of original transitions; duplicate state pairs, non-finite values and
  invalid windows are rejected. It sums by upper level and classifies added branches.
- `workflows/audit_m2_radiative_coverage.py` creates only a new directory, rejects nesting
  inside frozen results, binds seven input/implementation sources, and saves output hashes,
  status and failure information.
- `tests/test_radiative_coverage.py` provides14 synthetic-fixture tests, not physical results.

The single actual invocation was:

```powershell
./.venv/Scripts/python.exe -B -X utf8 -m workflows.audit_m2_radiative_coverage reports/m2_radiative_coverage_20261021_v0.1.0
```

Existing output directories are rejected; a future execution needs a new destination.
The [saved results](../../reports/m2_radiative_coverage_20261021_v0.1.0/results.en.md) contain
nine files: candidate YAML, branch JSON, upper-level CSV, added-branch CSV, PNG/SVG,
bilingual summaries and a manifest. The candidate remains in the report directory;
`data/processed` and the old topology's atomic-hash binding are not changed. Original
source date, unknown-license marker and pending human-review boundaries remain intact.
No data-publication permission or physical approval is granted.

Checks:26 targeted tests passed, Ruff passed on three files and strict typing passed on
the two new sources; this is not a full-suite regression. Read-only saved checks covered
nine files/seven sources,14 level identities, all24 retained transitions and ten CSV sums.
The PNG was directly viewed. All95 historical files pinned before execution retained
their hashes afterward. See the
[execution receipt](../../reports/m2_radiative_coverage_evidence_20261021_v0.1.0/execution-receipt.json).

## Project position and next step

M1 has an operational code-preparation handoff. M2 has modules and a synthetic test
chain; this step advances real atomic inputs but is not yet a closed Ar I case using real
collision rates. Existing M2 gates, review states and defaults are unchanged.

Next: construct/import electron-collision k values using local Puech cross sections and
the existing BOLSIG+ interface, with an explicit EEDF assumption, units, thresholds and
state mapping. The existing manifest records14 ground-excitation mappings, but cross
sections are not rate coefficients and this export lacks4s→4p stepwise excitation.
Effective4s closure still requires explicit processes. The
[LXCat scientific notes](https://us.lxcat.net/notes/) describe EEDF-dependent rate averaging.
Do not relabel Maxwellian Te results as E/N rates, fill physical gaps with arbitrary
constants, or repeat the M1 scans.

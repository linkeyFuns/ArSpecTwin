# Local Te2.25/2.75 extension plan and overall project status

2026-10-26. [中文](m2_local_nodes_plan_20261026.zh.md).

This slice audited source/API readiness and defined the next calculation. No new rate average,
CR solve, spectrum propagation or inversion was performed. The software chain is operational;
current research is extending noninteger temperature coverage and examining identifiability.

## Readiness findings

| Check | 2.25 eV | 2.75 eV |
|---|---:|---:|
| Exact saved ground rows in the 17-temperature table | 14 | 14 |
| Atomic identity, units, Maxwellian/fine-grid metadata | Match | Match |
| Excited-state rows in checked registered inventories | 0 | 0 |
| Default five-node simulation entry | Rejects | Rejects |
| Generic exact-node assembler | Accepts validated inventory | Accepts validated inventory |

Ground data come from `m2_electron_reference_20261021_v0.1.0/reference-rates.json`, with a
1–5 eV axis spaced by 0.25 eV. Reuse the exact fine values, without interpolation. Zero excited
rows refers specifically to the original five-node rates.json and A's Te2.5 rates.json checked
here, not an unrestricted disk search.

The original preparation API verified and mapped 34 stepwise and six mixing pairs under
keep_first. Coverage remains 34 included stepwise pairs, five missing threshold intervals,
one absent export and six included mixing pairs. New temperatures do not repair those six
missing stepwise pairs or upgrade unreviewed/threshold-physics flags.

`assemble_temperature_node` already accepts positive exact Te with complete 14/34/6 selections.
The frozen Te2.5 workflow hardcodes that temperature, while the default demo accepts only
1/2/3/4/5 eV. A new thin workflow is therefore required; changing a form field alone is insufficient.

## Proposed computation

Retain ne = 1e16 m^-3, betas = 0.01/0.1, both onset policies, A's 640–1200 nm source grid
with 0.002 nm spacing, and 650–1100 nm/8192-pixel/0.1 s instrument request.

| Work | Per temperature | Both temperatures |
|---|---:|---:|
| Exact ground reuses | 14 | **28** |
| New stepwise averages | 34 × 2 policies = 68 | 136 |
| New mixing averages | 6 × 2 policies = 12 | 24 |
| Total new averages | 80 | **160** |
| CR solves | 2 | **4** |
| Full intrinsic plus instrument forwards | 2 | **4** |
| Noise frames / physical optimizations | 0 | **0** |

Derive reverse coefficients with original detailed balance at each exact Te, without reverse
cross-section integrations. Expected records: 188 paired coefficients, 556 processes, 60 state
populations and 116 branch radiances. Expected matrix/population/line/pixel shapes are
(2 temperatures,2 policies,15,15), (2,2,15), (2,2,29) and (2,2,8192).
[proposed-request.json](../../reports/m2_local_nodes_readiness_20261026_v0.1.0/proposed-request.json)
is explicitly a draft unsupported by the current CLI, not computed node data.

A's successful 80-average/two-case calculation took 35.934 s. This workload is about twice as
large, giving only a numerical-work reference. Development, provenance, tests, I/O and failures
are additional; no fixed completion-time promise is made.

## Implementation sequence

**C1 — Thin parameterized workflow and inventory.** Add an explicit two-temperature request,
reusing ground selection, excited averaging and generic node assembly. Require matching
source/atomic identity, exact temperatures, 14/34/6 inventory and independent output paths.
Test request/inventory/source failures and assembly consistency without repeating A's averages.

**C2 — One formal calculation and independent verification.** Write a new version containing
160 average diagnostics, four CR/full-forward cases, raw matrices/populations/lines/pixels,
PNG/SVG and bilingual reports. Retain existing solver/population/line-integral checks. Preserve
failures without changing tolerances, raw data or historical outputs. Independently verify
source identity, detailed balance, matrix/population consistency, radiance formulas and outputs;
small numerical residuals do not establish experimental accuracy.

**C3 — Keep Te2.5 out of the candidate set.** Once nodes exist, the fixed-ne/beta small comparison
can include 1/2/2.25/2.75/3/4/5 eV: seven candidates per policy, with 2.5 excluded. Reuse B's
fixed and analytic brightness metrics, producing 56 rows/eight rankings. This is a targeted
diagnostic designed around the observed case, not an independent blind generalization test.
Do not expand the full 1080-case ne/beta grid, default range or deployed retrieval models in this
slice. Use reproducible sources, arrays, equations and existing numerical checks rather than
requiring a particular score reduction or winning node.

## Overall status

| Main line | Established capability | Remaining work |
|---|---|---|
| Data and rates | Source-bound ground/stepwise/mixing/radiation data; Maxwellian forward/reverse rates | 34/40 stepwise coverage, onset/duplicate review and other collision families |
| Steady CR | Ground + four 4s + ten 4p states; 139 registered processes | Self-consistent wall/heavy-particle loss, ionization/recombination, higher levels and radiation transport |
| Spectra/instrument | 29 branches, intrinsic profiles, response/ILSF/pixels/exposure/dark/noise/ADC | Current Ar red/NIR example does not cover every OES region or species |
| Temperature | Five-node default library; independent direct Te2.5 forward completed | Proposed 2.25/2.75 complete nodes not calculated; no general continuous-Te model |
| Conditional inversion | 1080 candidates, shared-brightness multiexposure retrieval, continuous ne/beta refinement and profiles at fixed Te | Compensation/boundary solutions and parameter recoverability |
| Web software | Bilingual simulation/comparison/diagnostics/retrieval/saved history/registration have validation records | Slow routes and some historical provenance failures; live service state not checked here |
| Noninteger-Te study | A direct Te2.5 and B deterministic out-of-library comparison complete | C local refinement and subsequent comparison |
| Engineering | Isolated runtime, strict config, provenance, versioned artifacts, focused checks and bilingual logs | Slice validation is not full-repository/product certification; avoid unrelated engineering expansion |

This summary uses saved reports, present implementation and earlier acceptance records, without
rerunning the entire study or test suite. The saved library registers 1080 candidates; refinement
registers 800 local attempts and parameter profiles 1824 attempts. The recent scientific result
is that Te2.5 ranks nearest to 2 eV at fixed amplitude and 3 eV after profiling, with both profiled
neighboring shapes close. Temperature coverage, amplitude assumptions and parameter recovery
must therefore remain distinct as data and physical closure are improved.

```mermaid
flowchart LR
    D[Sources and rates: connected] --> C[15-state / 139-process CR: connected]
    C --> S[29 branches / instrument: connected]
    S --> I[Five-node conditional inversion: connected]
    S --> A[Direct Te2.5 forward: complete]
    A --> B[Fixed/profiled holdout: complete]
    B --> P[Te2.25 / 2.75: ready plan, not calculated]
    P --> N[Local nodes and comparison: next slice]
    C -.later scientific extensions.-> G[Collision data / loss and radiation closure]
```

## Actual audit and limits

[audit.json](../../reports/m2_local_nodes_readiness_20261026_v0.1.0/audit.json) and
[sources.json](../../reports/m2_local_nodes_readiness_20261026_v0.1.0/sources.json) retain 267 checked
bindings, 28 exact ground rows and 34/6 mapped-pair readiness. Actual project-root commands:

```powershell
$env:PYTHONPATH = (Get-Location).Path
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 reports/m2_local_nodes_readiness_20261026_v0.1.0/audit.py
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m ruff check reports/m2_local_nodes_readiness_20261026_v0.1.0/audit.py
```

The first direct run lacked the root import path and failed before data auditing with
`ModuleNotFoundError: workflows`; that failure is retained. Adding the command's PYTHONPATH
resolved it without changing production code. Actual default-config rejections for both proposed
temperatures were checked. No pytest, new science, service switching, quality-gate change,
commit or push occurred. Mermaid was not separately rendered. C1–C3 is the next implementation
scope. Recommend Sol high reasoning for source/numerical/verification work; Luna for settled
formatting and log edits.

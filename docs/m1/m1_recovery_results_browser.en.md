# M1 three-point recovery results browser

Stage127, 2026-10-07. Chinese counterpart: [中文](m1_recovery_results_browser.zh.md).

## Purpose and deliverables

Stage126 completed the three source points, exposure tasks and paired recovery. This stage adds
an independent local read-only page for saved spectra, parameters, residuals, start records,
CPU-check scope and downloads. It does not repeat that scientific computation or edit frozen
scientific sources, inputs, results or the existing task browser.

Deliverables are a package API, CLI service, bilingual UI, versioned configuration, scoped tests
and actual page-inspection evidence. No new process, atomic constant, cross section, calibration
or experimental data was added. New draws, optimizer attempts, forwards, CPU transports and
training calls are all zero.

```mermaid
flowchart LR
    A[Stage125: first two saved recoveries] --> C[Stage126: read-only three-point atlas]
    B[Stage126: incremental third-point recovery] --> C
    C --> D[This stage: source and output hash checks]
    D --> E[Local read-only API]
    E --> F[Bilingual page: observations / parameters / residuals / statuses]
    E --> G[12 allowlisted original downloads]
```

## Starting and using the page

Run this in PowerShell from the project root:

```powershell
.venv\Scripts\python.exe -X utf8 workflows\serve_recovery_results.py configs\platform\ar_i_m1_recovery_results_browser_v0.1.0.yaml --port 0
```

Open the printed `http://127.0.0.1:<port>` in a browser. `/index.zh.html` starts in Chinese;
`/index.en.html` starts in English. The OS allocates the port; do not reuse old review URLs.
Closing the browser does not stop the service. Press Ctrl+C in the launching terminal to stop it.

1. Inspect the totals:9 observations,18 branches,6 historical CPU passes and3 retained blocked plans.
2. Select View beside an observation. `off` denotes the ideal mean; `shot_read` denotes a saved noisy draw.
3. Compare native counts across the fit band, pixel steps near811 nm and saved weighted residuals.
4. Read each law's six SI parameters and status. No new CPU checks are performed for noisy endpoints.
5. Expand all start records for declared start fractions, optimizer statuses, costs and forward counts.
6. Inspect separate ideal/noisy summaries and retained plan blocks; download original artifacts as needed.

Language changes reuse cached result data. Refresh and verify sources rereads and checks saved files,
without recalculating spectra or recovery. A status message retains its language at creation;
refresh produces the message in the current language. Narrow tables scroll horizontally. Count
plots appear side by side in a wide window and vertically in a narrow window.

## Actual saved scope

| Item | Saved result | New scientific work by this page |
|---|---:|---:|
| Source velocity sigmas | 3:8000 /9500 /11000 m/s | 0 |
| Exposure tasks | 3 completed,0.4 s each | 0 |
| Native observations | 9:1 ideal and2 noisy per point | 0 |
| Paired branches | 18:one wavelength law and one velocity law per row | 0 |
| Start records | 54:three per branch | 0 |
| Historical CPU passes | 6:preselected ideal endpoints only | 0 |
| Blocked planning controls | 3, statuses and reasons retained | 0 |

The native geometry has4096 pixels and4097 edges. The nominal data cover200–1100 nm; this page
primarily displays the650–950 nm fit band, with1365 usable pixels per observation. The local
811 nm window is a display window, not another fit domain or a reconstructed high-resolution spectrum.
The wavelength medium `air` is inherited from bound observation metadata, not inferred from names.

Saved noisy observation `obs-007 / row-002` has a velocity-law estimate of11032.041368 m/s.
The page reads this estimate without using it to initialize another optimization. Saved noisy summaries:

| Declared source sigma (m/s) | Saved noisy mean (m/s) | Saved sample SD (m/s) | n |
|---:|---:|---:|---:|
| 8000 | 8116.568237 | 13.340229 | 2 |
| 9500 | 9330.884748 | 104.927295 | 2 |
| 11000 | 11005.804080 | 37.105129 | 2 |

These are descriptive records, not confidence intervals, population precision, unbiasedness or
experimental-accuracy evidence.

## Reading plots and parameters

Count plots read saved counts and predictions and draw steps using the actual pixel edges.
Colors identify observations, constant-wavelength-width predictions and constant-velocity-width
predictions. Overlap indicates close fits in this example, not model truth. Wide steps in the
local view are native sampling, not an intrinsic continuous line profile.

Residuals are the saved weighted residuals, defined as `(saved prediction - observed) / saved sigma`.
The page does not recompute residuals, weights, costs or best solutions. Masked or nonfinite
residuals remain gaps, without zero filling, interpolation or connections across missing intervals.
The `off` sigma is fixed development weighting, not the actual stochastic SD of an ideal mean.

| Parameter | SI unit | Meaning |
|---|---|---|
| Excitation temperature | K | Selected upper-level population parameter; not electron temperature |
| Upper-level column density | m^-2 | Total column density for the selected normalized upper populations |
| Wavelength sigma, wavelength law | m | Intrinsic Gaussian standard deviation, not FWHM |
| Line-of-sight velocity sigma, velocity law | m s^-1 | Distribution width, not mean flow speed or gas temperature |
| Source background amplitude | W m^-2 sr^-1 m^-1 | Source spectral-radiance-density parameter, not detector dark counts |
| Response tilt / background slope | 1 | Dimensionless shape parameters under the declared supports |

Each width row uses its saved parameter identity and units. `line_of_sight_velocity_sigma_m_s`
is labeled Velocity sigma, not meters. The saved common equivalent-wavelength-width error at
800 nm is instead in meters. Post-fit errors are signed recovered-minus-reference differences,
not probabilities. Δχ² is a local paired WLS cost difference under common observations, weights,
masks and supports; it is not a model probability.

## Software structure and read-only controls

| File / component | Responsibility |
|---|---|
| [Backend](../../src/arspectwin/platform/m1_recovery_results_browser.py) | Configuration, binding, saved-array reads, read-only HTTP and downloads |
| [UI assets](../../src/arspectwin/platform/m1_recovery_results_browser_assets.py) | HTML/CSS/JS, bilingual labels, pixel steps, residual gaps and stale-data clearing |
| [CLI](../../workflows/serve_recovery_results.py) | Exclusive local port and service shutdown |
| [Versioned config](../../configs/platform/ar_i_m1_recovery_results_browser_v0.1.0.yaml) | Atlas directory and exact manifest hash |
| [Atlas](../../reports/m1_planned_exposure_atlas_20261007_v0.1.0/planned-atlas.manifest.json) | Frozen observations, branches, summaries and provenance relationships |

Startup reads metadata and hashes only; actual startup succeeded while `np.load` was forbidden.
Selection then decodes saved NPZ rows. Scientific algorithms remain in package APIs. This service
has no optimizer calls, task execution, retry/resume routes or file mutations.

It binds an exclusive `127.0.0.1` port and checks Host, Origin and cross-site request indicators.
POST/PUT/PATCH/DELETE return405; an unknown run GET returns404. Observation keys and downloads
are bounded by registered identities and an allowlist. Download bytes are hash-checked. Dynamic
result APIs verify sources before and after reads, rejecting file changes and link substitutions.
Source or observation API failures clear old plots, parameter/status tables and download links;
language changes cannot resurrect them. Downloads independently reject mismatched bytes.
There are no background polling timers or scientific calls on page load. These are local tool
isolation measures, not public hosting, multiuser authorization or a complete security audit.

The final actual service binds893 deduplicated file identities:876 atlas sources,13 atlas outputs,
and this stage's configuration plus three production sources. It preserves101 deduplicated prior
task/input/recovery/atlas files. The exact atlas manifest identity is:

```text
sha256:521e9235cc5d438ae2590bca5ff99faada926f238bb7d997b3310a7bf5311393
```

Existing source/version/access-date/hash metadata and license limitations remain inherited.
No external physical data was introduced, and no pending human review or redistribution limitation
was lifted.

## Downloads, evidence and limits

The12 allowlisted originals are the manifest, merged diagnostic NPZ, parameter/start/paired-cost
CSVs, two PNG/SVG pairs, bilingual atlas notes and render receipt. The CSVs contain108 parameter
rows,54 start rows and9 paired-cost rows. The NPZ includes saved predictions and is not a six-field
observation-input packet.

26 scoped Python tests passed (13 new,13 related),49.31 s;7 frontend software tests, strict typing
for three production sources, Ruff, formatting and CLI help passed. Actual UI inspection found
an untranslated internal velocity name. Only its display alias was corrected;7 frontend tests
then passed, without repeating scientific work or the full suite.

The actual HTTP audit compared `obs-007` geometry, counts, sigma, masks, both predictions and
residuals elementwise with saved arrays:4096 pixels/1365 usable, exact. All12 download byte hashes
matched;10 unsafe, cross-origin or out-of-range requests were rejected. Actual Chinese/English
pages, the third noisy point and English refresh were inspected. After shutdown, scientific calls
remained zero and saved scientific files were unchanged. No full-project test, global optimum,
confidence-interval or experimental-validation claim is made.

- [Scoped software checks](../../reports/m1_recovery_results_browser_evidence_20261007_v0.1.0/software-checks.json)
- [Actual HTTP audit](../../reports/m1_recovery_results_browser_evidence_20261007_v0.1.0/http-receipt.json)
- [Final owned-service shutdown](../../reports/m1_recovery_results_browser_evidence_20261007_v0.1.0/final-review/execution-receipt.json)
- [Chinese screenshot](../../reports/m1_recovery_results_browser_evidence_20261007_v0.1.0/results.zh.jpg)
- [English screenshot](../../reports/m1_recovery_results_browser_evidence_20261007_v0.1.0/results.en.jpg)
- [Chinese spectra/residual view](../../reports/m1_recovery_results_browser_evidence_20261007_v0.1.0/results-charts.zh.jpg)

## Overall progress and next capability

The current chain is connected:CPU forward → exposure planning → three tasks → saved native
observations → paired recovery → three-point atlas → read-only results page. Completion here
means this M1 synthetic loop under the nominal instrument, not the entire one-year research plan.

Next, organize a unified local demo launcher and results navigation across existing simulation,
task status and recovery views. Scientific execution remains explicit, saved results remain
read-only and input interfaces remain modular. Launcher work will not rerun the saved three-point study.

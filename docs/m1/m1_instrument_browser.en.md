# M1 read-only native-instrument dataset browsing and downloads

Updated: 2026-10-04. Execution-log step 81.

## 1. Delivery and purpose

Step 80 delivered native-grid export and Python reading. This step adds a separate local
browser showing saved spectra, configured truth, exposure, eligibility, duplicates and
provenance together. It does not submit jobs, propagate, sample noise, fit, train, or invoke
or modify old models.

The browser uses port 8770. The original simulation workbench on 8769 retains its configuration,
pages and jobs. Its startup script still starts only the original workbench, not this service.
A link returns to that workbench.

```mermaid
flowchart LR
  A[Explicit registry] --> B[Read and check saved datasets at startup]
  B --> C[Pin source and artifact hashes]
  C --> D[Read-only HTTP]
  D --> E[Native spectra and SI truth]
  D --> F[Record index and eligibility]
  D --> G[Allowlisted downloads]
  C --> H[A later read detects file drift]
  H --> I[Explicit 409 rejection<br/>No stale cached-array response]
```

## 2. Startup and usage

From the repository root:

```powershell
.venv/Scripts/arspec simulate serve-m1-instrument-dataset configs/datasets/ar_i_m1_instrument_browser_v0.1.0.yaml
```

Open the [Chinese entry](http://127.0.0.1:8770/index.zh.html) or
[English entry](http://127.0.0.1:8770/index.en.html). Stop with Ctrl+C in the serving terminal.
An occupied port causes an explicit error; unknown processes are never stopped.
The service binds only `127.0.0.1`, not remote sharing or public hosting.

1. Choose a registered dataset and instrument profile; different pixel grids remain separate.
2. Choose all records or model-eligible only. References, duplicates and failures are retained by default.
3. Select an observation or click its global row number in the index.
4. Select pixel counts/rate and the full/680–880 nm/750–753 nm display window.
5. Inspect truth, exposure, status, group and first duplicate row; download original files as needed.

Language switching uses the same registry but resets dataset/observation defaults; it does not
promise to preserve the current filter.

## 3. Registered batch and actual UI checks

Registry: `configs/datasets/ar_i_m1_instrument_browser_v0.1.0.yaml`.
Alias `m1-native-development` points to step 80's dataset. Aliases are URL identities, not
permission to submit arbitrary local filesystem paths through the browser.

| Domain | All records | Eligible records | Pixels | Native shape |
|---|---:|---:|---:|---|
| sampling-4096 | 6 | 3 | 4096 | 6 × 4096 |
| resolution-2048 | 6 | 3 | 2048 | 6 × 2048 |
| narrow-8192 | 12 | 5 | 8192 | 12 × 8192 |

The batch remains 12 cases, 24 observations, 3 physical groups and 2 exact duplicates.
No new cases or samples were generated. Every record remains development data with
`evaluation_ready=false`. Instruments remain generic simulation assumptions; excitation
temperature is not electron temperature, and effective upper-state column is not electron density.

Executed UI checks covered both languages, all three profiles, eligible counts 3/3/5,
2048-pixel rate mode, narrow-band local spectra and duplicate #19→#13. The computer-use skill's
observation workflow informed UI inspection using the provided browser interface where native
Windows control was unavailable; source inspection alone was not claimed as UI completion.

Actual Chinese local-spectrum screenshot, global row 19, with saved pixel counts on the vertical axis:

![Actual native-pixel spectrum](../../reports/m1_instrument_browser_20261004_v0.1.0/native-spectrum.zh.jpg)

## 4. Interpreting plots and labels

The two curves are original observation counts and saved CPU expectations, not newly fitted
curves. Steps use stored `pixel_edges_m`, converted to nm for display; no interpolation occurs
between pixel centers. Display windows may visually clip an edge pixel at the canvas boundary,
without reintegration or changing its count. Finite unusable raw values remain visible and are
marked red. Nonfinite values break the curve rather than becoming zeros. Negative noisy counts
are retained. Rate divides each pixel by exposure without subtracting dark/background or
correcting instrument response.

The truth table uses saved `targets_SI` in the fixed six-target order. Display has seven
significant digits; downloaded arrays retain their original precision. Exposure remains
separate from labels. Conversion and definitions follow the
[dataset contract](m1_instrument_dataset.en.md).

Completely failed jobs still expose planned truth, errors, `planned_only` and record indices.
Nonfinite counts become JSON `null` and nonexistent spectra are not plotted; NaN remains in
the original NPZ. This path was exercised with software failure fixtures. The actual registered
batch has 24 `sampled` observations, so fixture failures are not presented as real batch failures.

## 5. API and download contract

| Read-only route | Content |
|---|---|
| `/api/meta` | Method, read-only flag, pinned identity, binding count and registered aliases |
| `/api/datasets/{alias}` | Domains, all records, eligibility, target units, provenance states and download allowlist |
| `/api/datasets/{alias}/profiles/{profile}/samples/{global_index}` | One observation's native coordinates/edges, counts/expectation/sigma, masks, SI truth and job identity |
| `/downloads/{alias}/{registered_relative_path}` | Byte-exact original saved file with attachment disposition |

The global index must belong to the requested profile; a local row number never selects another
instrument. Eight files are currently downloadable: three NPZ domains, the CSV index, full
manifest, write state and two generated notes. There is no flattened spectral CSV,
cross-instrument concatenation, online ZIP packaging or automatic training.

Registry entries come only from local YAML: at most 16, unique aliases and nonoverlapping
directories. Traversal, unknown files, arbitrary path queries and cross-origin reads are
rejected. GET requires exact loopback Host and checks Origin/Sec-Fetch-Site; POST, PUT, PATCH
and DELETE return 405. Responses use no-store, nosniff and CSP; no external scripts or physical
data upload are accepted. These are local research-entry safeguards, not internet-deployment
security certification.

## 6. Pinning and drift

Startup checks dataset state, sources and exact projection using step 80's loader, then pins
97 files covering registry, browser code, three UI resources, exported dataset and upstream
sources. Their bindings define the browser identity. Each HTTP read checks pinned hashes;
source, artifact or UI-resource drift returns 409 rather than serving cached arrays as current
valid data. Downloads also hash the actual bytes read.

On failed reads, the page clears curves, truth, records and downloads and exposes the error.
There is no background monitoring: an already displayed page does not automatically detect
disk changes without a read request. Profile, observation, axis and window changes read again;
window resizing only redraws previously received historical arrays. After repairing/replacing
files, explicitly restart the service and reload; new provenance identities are not auto-accepted.

NIST ASD 5.12 access date, source ID and content hash remain inherited.
`license_status=unknown` and `provisional_machine_parsed_pending_human_review` remain visible.
Readability and file consistency do not imply licensing, human atomic-selection review or
instrument calibration approval.

## 7. Checks and software management

75 distinct targeted tests executed and passed: 24 new browser, 25 native-dataset contract,
20 workbench and 6 code-package tests. Coverage includes failed slots, download bytes,
read/write boundaries, source drift, registration, native arrays and CLI. Software fixtures
are not atomic or calibration data. The whole repository was not repeatedly rerun.
Scoped Ruff, browser/audit-workflow Mypy and JavaScript syntax checks passed. The package helper
lacks existing third-party setuptools stubs; its local logic was checked with only
`import-untyped` explicitly disabled. No dependencies were installed, and strict checking of
that third-party library is not claimed.

The actual HTTP audit compared all 24 observation projections against saved arrays, labels
and identities, with recorded tolerance zero. All eight downloads matched saved hashes;
source files remained unchanged after reads. Evidence:
`reports/m1_instrument_browser_20261004_v0.1.0/browser-audit.manifest.json`, with 98 input/workflow
bindings. `ui-evidence.manifest.json` separately records the screenshot hash. New propagation,
noise draws and fits are all zero.

The new UI resources are included in package-data and the explicit local code-package inventory.
The inventory was checked, but no wheel was rebuilt or installation revalidated; step 77's
wheel remains historical. Implementation: `src/arspectwin/datasets/m1_browser.py` and adjacent
`templates/`; audit: `workflows/report_instrument_dataset_browser.py`. Existing forward, job,
scan and step-80 data implementations were not rewritten.

## 8. Overall position and next step

The M1 simulation data platform now connects execution, saved outputs, scan analysis,
native export, browsing and downloads. This does not imply that different grids can already
share one inference model or that three truth groups adequately cover parameters.

Next: a shared multi-instrument operating-condition design interface. Freeze the same
six-parameter condition table and grouping policy first, then execute each instrument
independently with provenance, failed slots and native grids retained. Start with a bounded
batch that varies temperature, column, width and other parameters, enabling better simulation
coverage for subsequent cross-instrument feature adaptation and baselines.

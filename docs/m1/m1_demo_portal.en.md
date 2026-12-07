# Unified demo entry point and concise execution logs

## Purpose and method

An offline page now brings together existing simulated spectra, frozen-model predictions and
QC reports. A concise log indexes earlier execution notes, preserving original files and
not treating repeated replay checks as new research results.

Added `src/arspectwin/simulate/m1_demo_portal.py`. It reuses two joint-simulation images and
the previous batch inference CSV/NPZ/per-row HTML. The prediction dataset's bound joint
manifest hash must match the displayed simulation source, preventing mixed-condition
assembly. All prediction statuses remain unchanged. No training, simulation or noise draws.

The existing inputs contain 33 conditions, 132 observations and three model families.
Each model has 99 estimates and 33 excluded ideal references. Ordinary/warning-bearing
estimates are 91/8, 82/17 and 69/30, with zero failed/nonphysical estimates. This assembly
does not add accuracy or generalization evidence.

## One-command assembly

From the repository root:

```powershell
.venv/Scripts/arspec simulate build-m1-demo-portal reports/pre_experiment_ar_i_m1_demo_portal_v0.1.0 configs/simulate/ar_i_m1_demo_portal_v0.1.0.yaml
```

Open `index.en.html` in the output directory; Chinese is `index.zh.html`.
No server, network or extra frontend dependency is required. Existing output directories
are never overwritten; choose a new directory for another snapshot. Optional read-only check:

```powershell
.venv/Scripts/arspec simulate validate-m1-demo-portal reports/pre_experiment_ar_i_m1_demo_portal_v0.1.0
```

The page shows QC counts, CPU expected-count spectra and joint-domain coverage, with links
to per-row parameter reports, CSV, NPZ and logs. Plots show selected conditions/ranges, not
a complete atomic emission database over the detector's full native band. Excitation
temperature is not electron temperature. QC warnings are not confidence intervals, and
the combined branching arm retains only a very small, provisional validation advantage.

## Log organization

The repository's readable summary is [execution_log.en.md](../notes/execution_log.en.md), with
[Chinese version](../notes/execution_log.zh.md). Organization rules:

1. Reverse the recorded `progress.md` step order into forward history; never infer missing
   execution dates from filesystem modification times.
2. Each step contains its title, a short record and original-note links. Historical claims
   are not revalidated individually during this assembly.
3. Bilingual versions share one step. Unmatched notes appear in a supplementary index:
   an existing note is not proof of an executed capability.
4. Original Markdown files remain available for full physics, algorithms, metrics and limits.
5. After each independent capability, update `progress.md` and refresh this log, rather than
   leaving additional isolated explanations.

`build_execution_logs(progress_path, documents_directory, link_directory)` returns bilingual
texts and source hashes without overwriting source documents. `link_directory` controls
relative links. Portal assembly automatically writes `execution-log.zh.md` and `.en.md` in
its output. Repository `docs/execution_log.*.md` files are synchronized readable versions
from this step.

Portal pages, figures and prediction tables are offline assets. Original-note links in the
log still reference the repository; moving the output directory alone does not make all
historical notes/attachments portable. After notes change, generate a new snapshot. Validation
of an older snapshot may report changed sources; do not rewrite its manifest to bypass this
version boundary.

## Artifacts and checks

| File | Content |
|---|---|
| `index.zh.html` / `.en.html` | Unified home pages |
| `predictions.zh.html` / `.en.html` | Byte-identical previous per-row QC/parameter reports |
| `assets/operating-detail.png` | Existing spectral image, byte-identical |
| `assets/operating-overview.png` | Existing design-coverage image, byte-identical |
| `assets/predictions.csv` / `.npz` | Original predictions, including all excluded/failed slots |
| `execution-log.zh.md` / `.en.md` | Concise history and supplementary note index |
| `demo-portal.zh.md` / `.en.md` | Assembly summary |
| `demo-portal.manifest.json` | Sources, shared identity, status/log counts and output hashes |

Checks cover source identity, copied bytes, counts and page/log replay. Rehashing an edited
output cannot bypass replay. New tests exercise log order, missing translations, overwrite
refusal, actual local-artifact assembly and tampering. Twenty-six related simulation,
prediction and portal tests passed, along with Ruff and single-module Mypy. Neither the whole
repository suite nor all historical scientific steps were rerun.

## Overall progress and next step

Simulation → learning → saved models → batch prediction → offline viewing now forms a
browsable loop, with a unified explanation log. This remains a simulation-domain research
prototype, not completion of the full one-year program.

Next: freeze new simulated operating conditions and independently evaluate model ranking,
background-slope recovery and error distributions, instead of adding repeated presentation
or verification reports around the same results.

# M1 local simulation workbench

## Delivered capability

Connected the preceding job APIs to bilingual pages: enter relative parameters, submit a
background CPU simulation, inspect durable status, browse saved spectra and open reports.
The forward/job modules were not changed. Earlier offline portals and scientific snapshots
were retained. An actual browser submission was executed, not just a static-page inspection.

Current local entry: [Chinese workbench](http://127.0.0.1:8769/index.zh.html#web-24601828f113a7fdacfa) /
[English workbench](http://127.0.0.1:8769/index.en.html#web-24601828f113a7fdacfa).
Links stop working when the service stops; restart with the command below. Do not replace the
strict numeric loopback address with `localhost`.

Retained offline: [spectrum report](../../reports/pre_experiment_ar_i_m1_workbench_jobs_v0.1.0/web-24601828f113a7fdacfa/outputs/index.en.html) /
[frozen request](../../reports/pre_experiment_ar_i_m1_workbench_jobs_v0.1.0/web-24601828f113a7fdacfa/request.yaml) /
[web submission manifest](../../reports/pre_experiment_ar_i_m1_workbench_jobs_v0.1.0/web-24601828f113a7fdacfa/web-submission.manifest.json).

## Usage

1. Open the workbench. The form is for a new job; factors are relative to the source-bound control.
2. Adjust excitation temperature, effective upper-column scale, intrinsic Gaussian width,
   source background amplitude or exposure factors. Blank response-tilt/background-slope
   fields inherit the reference; entered numbers explicitly override those dimensionless shapes.
3. Set noisy repetitions and seed, then submit. Every job retains both reference and requested
   cases, each with a noise-off row plus the requested number of noisy rows.
4. Inspect queued/running/completed/failed. Queries remain available during computation.
   There is one CPU worker per service; a busy worker rejects another submission rather
   than silently queuing an unbounded amount of work.
5. After completion, switch case, observation and wavelength window. Noise-off observations
   are ablations, not experimental measurements.
6. Download frozen requests, state records and NPZ counts, or enter the full report. The saved
   library is a read-only entry to the existing 200 observations, 49 physical groups and six models.

Selecting history or changing language does not populate the new-job form from the old job.
The form always specifies the next submission; historical parameters are authoritative in the
frozen request. Plots/reports use selected-job saved data, not unsubmitted form values. Reused
requests/seeds can reproduce draws and must not be counted as new independent evidence.

## Bounds and physical interpretation

| Form parameter | Interface range | Meaning / unit |
| --- | --- | --- |
| temperature_factor | 0.8–1.2 | Relative excitation temperature, dimensionless |
| column_density_factor | 0.5–2.0 | Relative M1 effective upper-column scale, dimensionless |
| width_factor | 0.75–2.0 | Relative intrinsic Gaussian sigma, dimensionless |
| background_amplitude_factor | 0.5–1.5 | Relative source background radiance-density amplitude, dimensionless |
| exposure_factor | 0.6–1.6 | Relative known exposure time, dimensionless |
| response_tilt_fraction | −0.15–0.15 or blank | Response-shape parameter, dimensionless |
| background_slope_fraction | −0.25–0.35 or blank | Background-shape parameter, dimensionless |
| noisy_replicates | Integer 0–3 | New noisy draws per case; noise-off slot is additional |
| random_seed | Integer 0–2³²−1 | Reproducible random seed |

These are restricted interface operating limits, not experimental distributions, calibration
results or universally valid physical ranges. Source amplitude, intrinsic width and shape
constraints retain the existing backend meaning. No physical process was added. Excitation
temperature is not electron temperature; the upper-column scale is not total gas column
density; intrinsic width does not automatically determine gas temperature.

The source-bound selected Ar I M1 populations, intrinsic lines, background, general instrument
and detector sampling remain unchanged. No atomic, cross-section, calibration or experimental
data were added. The assumed instrument axis is 200–1100 nm, but selected Ar I lines are not
a complete OES species library. The page displays preset 650–950 and 749.5–752.5 nm windows.

## Software structure

```mermaid
flowchart LR
    A[Bilingual parameter form] --> B[JSON POST\nFixed sources and bounded parameters]
    B --> C[Loopback Host / Origin / session capability\nParameter and body-size checks]
    C --> D[Freeze request\nSave admission parameters and entry hashes]
    D --> E[Single background CPU worker]
    E --> F[Existing run_m1_simulation_job\nCoarse/fine forward model, detector draws and QC]
    F --> G[Durable state and spectral NPZ]
    G --> H[Read-only status / spectra API]
    H --> I[Canvas displays saved counts\nCase, observation and window controls]
    G --> J[Bilingual reports and downloads]
    K[Existing portal manifest and assets] --> L[Allowlisted read-only library]
```

Implementation: `src/arspectwin/simulate/m1_workbench.py`. HTML/CSS/JS are package templates,
declared as package data. Uses existing dependencies and Python's standard HTTP library;
no CDN, front-end framework or additional network data source. Scientific algorithms remain
in the package; the browser only displays data.

`POST /api/jobs` submits bounded parameters. `GET /api/jobs` lists records;
`GET /api/jobs/<id>` checks local job integrity and admission-parameter replay;
`GET /api/jobs/<id>/spectra` reads counts/masks only after completion. Active jobs poll actual
status approximately every two seconds; terminal jobs stop automatic polling. No fabricated
percentage is shown. Lightweight queries do not rerun CPU calculations or physical validation;
the job CLI remains the full scientific validation entry.

The spectra API retains every declared slot, pixel counts, usable/saturation masks and
case/draw identities. Nonfinite values become JSON null, not zeros. Blue lines join adjacent
original pixels; brown dots are saved observations; red crosses mark unusable pixels. Visual
connections do not create interpolated data, normalized spectra or fitted curves. Requested
joint cases remain selectable even when several parameters vary. The old backend's four-panel
preview shows only the reference for the joint group and must not replace the workbench plot.

## Local access boundary

- Configuration and server bind only to `127.0.0.1`; `0.0.0.0` is disallowed. Host must match
  the actual numeric loopback port.
- Writes require exact Origin and a fresh per-launch capability; cross-site requests are
  rejected and CORS is not enabled.
- Browser inputs cannot provide paths, sources, scenario arrays or backend names, only
  declared numeric parameters.
- JSON parsing is limited to 8192 bytes. Nonfinite values, wrong types, unknown fields and
  out-of-range parameters are rejected.
- Files are allowlisted and path-bound. No directory listings, arbitrary repository files or
  runner-claim downloads are exposed.
- Managed jobs cannot overlap the source demo or frozen library. Changed entry files block
  new submissions until service restart.

These are local research-prototype boundaries, not public-service security certification or
protection against malicious processes already controlling the local account. Do not expose
the port through proxies, tunnels or firewall changes. Existing library navigation to repository
notes/logs lies outside the HTTP allowlist; open those as repository files rather than enabling
whole-repository web access.

## Executed browser job and checks

On 2026-10-03 the Chinese page submitted `web-24601828f113a7fdacfa`: excitation-temperature
factor 1.05, exposure factor 1.25, other factors 1.0, shapes inherited, one noisy draw per case,
seed 202610031. Recorded backend results:

| Case | Group | Exposure / s | Grid relative L2 | Maximum ideal pixel counts | Status |
| --- | --- | ---: | ---: | ---: | --- |
| reference | reference | 0.100 | 0.0004055663 | 9373.55 | ready |
| requested | joint | 0.125 | 0.0004053885 | 11685.91 | ready |

Duration: 55.109 s. Retained 4 × 8192 counts, two new noisy draws and nine backend scientific
artifacts. All sample slots are sampled; no failure/saturation; maximum grid error below 0.001.
A separate admission manifest records form parameters, submission-time configuration/code/
template hashes and the job input-manifest hash. Later entry revisions can change entry hashes;
this is not a complete archive of the old executable. Actual physical requests/artifacts remain
independently bound by existing job snapshots. Admission parameters are replayed against
frozen cases; rehashed wrong parameters cannot masquerade as the executed request.

Browser checks exercised submission, active queries, completion, case/noise-off switching,
27-pixel detail, bilingual task retention and library entry. History remained accessible after
service restart without automatic reruns. No library JavaScript errors were observed at
inspection. A screenshot was retained as UI evidence, not physical data.

Forty targeted tests passed: twenty workbench HTTP/data contracts, thirteen job contracts and
seven existing operating tests. Coverage includes busy rejection, origins/capabilities, bounds
and body size, nonblocking workers, failure/restart retention, missing counts/masks, admission
tampering, paths and library hashes. Fixed Windows connection resets caused by unread small
rejected request bodies: only bounded draining, no parsing/admission of rejected content.
Ruff, new-module Mypy and actual job read-only validation passed. Not a whole suite, full
penetration test or release install. Prior exposure-job, joint-design and library manifest hashes
are unchanged. No training or automatic learning-data merge occurred.

## Startup, files and next milestone

```powershell
.venv/Scripts/arspec simulate serve-m1-workbench configs/simulate/ar_i_m1_workbench_v0.1.0.yaml
.venv/Scripts/arspec simulate validate-m1-job reports/pre_experiment_ar_i_m1_workbench_jobs_v0.1.0/web-24601828f113a7fdacfa
```

Server-created original requests remain under managed `requests/`. Independent job folders
retain the existing contract and add `web-submission.manifest.json`. No earlier files were
deleted or relocated. Normal Ctrl+C is designed to stop admission and wait for active work.
Forced termination/power loss can still leave running/claim records; no automatic success,
claim takeover or rerun is attempted. Cancellation, resume and batch scheduling are absent.

Overall progress: the M1 configuration → durable job → CPU spectrum → page/report loop is
connected; saved library and new jobs are reachable through one local service.
Next: pass new-job saved spectra to the existing saved-model prediction API and display six
estimates, configured truth and QC warnings. Keep models frozen, without retraining, and
retain failed/excluded slots.

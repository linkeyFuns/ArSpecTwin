# M1 simulation-instrument selection and isolated jobs

Date: 2026-10-04. Execution-log step 78.

This step replaces the fixed demonstration-only instrument entry with controlled selectable
profiles. A separate durable backend reuses the existing CPU atomic-emission, convolution,
pixel-integration and detector-sampling functions. Original scientific outputs remain unchanged;
no model is retrained. This is instrument parameterization, not a new atomic database or calibration.

## 1. Available profiles

| Profile | Air wavelength range / nm | Pixels | Pixel width / nm | Assumed Gaussian ILSF FWHM / nm |
|---|---:|---:|---:|---:|
| Source-bound reference | 200–1100 | 8192 | 0.10986328125 | 0.10 |
| sampling-4096 | 200–1100 | 4096 | 0.2197265625 | 0.10 |
| resolution-2048 | 200–1100 | 2048 | 0.439453125 | 0.25 |
| narrow-8192 | 650–950 | 8192 | 0.03662109375 | 0.10 |

All three new entries explicitly require `simulation_assumption_only: true`. The first two
reuse existing configurations. The narrow-band model changes only the original 8192-pixel
detector boundaries; response, ILSF, exposure and electronics retain the existing assumptions.
Curves cover the complete detector without endpoint extrapolation. Pixel width is not optical
resolution, and nominal ILSF is not a measured spectral-line width.

Detector coverage is not a complete plasma emission database. The source remains the existing
provenance-bound selected Ar I M1 lines and six-parameter model. The page overview is 650–950 nm
and detail is 749.5–752.5 nm. Excitation temperature is not electron temperature; effective
upper-level column scale is not total gas density; intrinsic Gaussian width is not automatically
gas temperature.

## 2. Architecture and isolation

```mermaid
flowchart TB
    E[Local workbench / instrument selector] --> R[Source-bound reference]
    E --> P[Controlled instrument contexts]
    P --> J[New instrument-job backend]
    R --> O[Original jobs / models / library]
    J --> C[Existing CPU forward and detector functions]
    O --> C
    J --> S[Per-instrument requests / states / NPZ / bilingual reports]
    L[One shared admission lock and CPU executor] --- J
    L --- O
```

The new package implementation is `src/arspectwin/simulate/m1_instrument_job.py`:

- `submit_instrument_job` freezes requests, configurations and source hashes; admission produces
  a queued state, not a spectrum.
- `run_instrument_job` claims execution once and commits running then completed/failed state.
- `inspect_instrument_job` checks request replay, lifecycle and artifact inventory read-only.
- `validate_instrument_job` replays pixel coordinates, instrument metadata, count QC and hashes
  without fresh propagation, detector draws or fitting.

The explicit `m1_instrument_profile_cpu` backend cannot masquerade as an original fixed-instrument
job. Source records retain the original demonstration instrument and a separate
`instrument_override`. Atomic source/version/access-date/hash records inherit the existing frozen
snapshot; no external physical data are added. Core wavelengths and public instrument metadata
use m; YAML `_nm` fields convert to SI during loading.

| URL namespace | Saved-job directory |
|---|---|
| `/instruments/sampling-4096/` | `reports/pre_experiment_ar_i_m1_instrument_sampling4096_jobs_v0.1.0` |
| `/instruments/resolution-2048/` | `reports/pre_experiment_ar_i_m1_instrument_resolution2048_jobs_v0.1.0` |
| `/instruments/narrow-8192/` | `reports/pre_experiment_ar_i_m1_instrument_narrow8192_jobs_v0.1.0` |

The browser selects server-declared profiles, not arbitrary file paths. Switching clears drafts
and selection but neither transfers jobs nor stops active work. Exact loopback Host, same-origin
capability, CSP and request-size guards remain. Historical jobs never resume automatically.
Failed/corrupt directories remain listed; workflow completion is separate from case QC.

## 3. Current capability boundary

The reference retains saved-model inference, batch summaries, one-factor scans, windows, source
components, width diagnostics and the four-axis comparison. New profiles support single/batch
CPU spectra, native-pixel viewing, count NPZ, state inspection and bilingual reports. Scan
diagnostics, components and width sidecars are not yet adapted: requests are rejected explicitly,
without partially compatible sidecars. New profiles cannot borrow the original library/model
registry, preventing changed pixel coordinates from being sent to incompatible frozen models.
Their batches save spectra but do not yet generate the original backend's bias summaries.

## 4. Operation

From the repository:

```powershell
./Start-ArSpecTwin.ps1
```

Startup now selects `configs/simulate/ar_i_m1_preparation_v0.1.1.yaml`. Open
`http://127.0.0.1:8769/index.en.html`, choose an instrument, then submit cases. Saved jobs can be
reopened without generation. Changing plot window or language does not trigger a CPU run.
`./Start-ArSpecTwin.ps1 -CheckOnly` inspects saved files, configurations and profile entries only.

Separate CLI commands are also available:

```text
arspec simulate submit-m1-instrument-job REQUEST OUTPUT_DIRECTORY
arspec simulate run-m1-instrument-job OUTPUT_DIRECTORY
arspec simulate validate-m1-instrument-job OUTPUT_DIRECTORY
```

Requests add `backend: m1_instrument_profile_cpu`, `profile_id`, and `instrument_config` outside
the existing operating_sweep structure. Actual calibrated instruments/experiments still use
the existing calibration/experimental interfaces, not this assumption-only entry.

## 5. Executed examples and results

All three profiles were submitted through the page. Each retains the fixed control and an
exposure ×1.25 case, each with one ideal observation and one new noisy draw. They use the same
source-bound control and existing refined source grids; no old 8192-pixel spectrum is interpolated
to create new detector results.

| Profile | Job ID |
|---|---|
| sampling-4096 | `web-cb6df3e78fe865ecf9cf` |
| resolution-2048 | `web-11fc9ad8e87b469fb52b` |
| narrow-8192 | `web-2ac684169f600228ac3f` |

The saved summary/figure is `reports/m1_instrument_profiles_20261004_v0.1.0`. It reads the three
explicit jobs and the existing original reference without generation, noise or model work.
The figure divides ideal counts by exposure and native pixel width, yielding counts·s⁻¹·nm⁻¹,
including existing source background and dark counts. Adjacent native pixels are connected;
there is no interpolation, fitting or peak normalization. Differences do not imply changed
plasma brightness. Numerical evidence, executed test totals and next work are recorded in
`progress.md` and the smoke-summary manifest.

All three runs completed, with six ready cases and twelve sampled observations. Maximum
coarse/fine relative-L2 differences were 2.26093e-4, 3.72623e-5 and 5.69676e-4, below 1e-3.
The adjacent 8192→4096 pixel-sum error was 1.78196e-16 relative L2 (tolerance 1e-10);
dark-subtracted exposure linearity error was at most 1.87718e-16 (tolerance 1e-12).
These are numerical relationships under declared assumptions, not experimental error estimates.
120 targeted tests passed, including 14 new profile tests. Preparation contains nine ready checks
and 338 source bindings. The previous wheel remains a historical snapshot; this step's interface
was not rebuilt into it, and the current entry uses the repository source environment.

![Same-source native-pixel instrument comparison](../../reports/m1_instrument_profiles_20261004_v0.1.0/instrument-sampling-detail.png)

![Executed narrow-band workbench](../../reports/m1_instrument_profiles_20261004_v0.1.0/workbench-narrow-detail.zh.jpg)

## 6. Next step

Adapt one-factor scans and line-window diagnostics to instrument jobs, without repeating the
historical four-axis checks. Use native pixels, exposure units and consistent window definitions
to assess sampling/ILSF effects on line extraction; then adapt source components and dataset
construction before addressing model domain compatibility.

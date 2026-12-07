# Signed pixel residuals: platform view and scientific figures

2026-10-28 · [中文](m2_pixel_residuals.zh.md)

RP1–RP3 reconstructs eight8192-pixel residuals from the saved2.5eV query,2.25/2.75eV candidates, two onset policies and stored brightness scales. It extends scalar SSE/L2 comparisons with pixel location and sign. No cross-section averaging, CR solving, new forwards, random noise or refitting.

## 1. Definition and figure conventions

For query counts q, candidate counts c, common dark d=0.02 and stored scale a:

`r = a × (c − d) − (q − d)`.

Positive means candidate high; negative means low. Fixed mode uses a=1; the other mode reads the stored nonnegative coefficient without estimating it again. Dark counts are never scaled. SSE uses all8192 pixels, not only the zoomed region.

```mermaid
flowchart LR
    A[Saved query/candidate NPZ] --> D[Policy/candidate ID/direct-node array checks]
    B[Saved scale and SSE CSV] --> D
    C[Original air-wavelength pixels] --> E[Plot original samples]
    D --> F[r=a*c_signal-q_signal]
    F --> E
    F --> G[Full SSE/largest absolute residual pixel]
    E --> H[650–1100nm full /745–825nm zoom]
    G --> I[Saved SSE comparison/CSV and NPZ]
```

Blue always denotes2.25eV, orange2.75eV. Rows arezero_onset/clipped_table; columns arefixed/free brightness. Each mode retains a common symmetric y-range across both policies and full/zoom figures. Units are absolutecounts/pixel; the two modes have different y-ranges. SVG plots retain every visible sample without decimation, interpolation or normalization.

![Full residuals](../../reports/m2_pixel_residuals_20261028_v0.1.0/residuals-full.png)

![Zoom residuals](../../reports/m2_pixel_residuals_20261028_v0.1.0/residuals-zoom.png)

## 2. Observed saved-data results

All eight cases have their largest absolute pixel residual at the air-wavelength pixel center811.526489nm, near the811.5311nm branch. The pixel center is not the atomic line center.

| Policy | Candidate Te/eV | Fixed residual at this pixel/counts | Compensated residual/counts |
|---|---:|---:|---:|
| zero_onset | 2.25 | −403.646 | −31.336 |
| zero_onset | 2.75 | +648.682 | +27.569 |
| clipped_table | 2.25 | −343.424 | −33.141 |
| clipped_table | 2.75 | +555.780 | +29.562 |

Brightness compensation reduces overall mismatch, while signed structures around750/751nm remain. A single amplitude scale therefore does not remove all differences. These results concern fixed synthetic conditions; the largest pixel does not replace full SSE or establish unique temperature/physical causation.

All eight NumPy sums of squares equal the original CSV SSE exactly. Independent Python scalar arithmetic reconstructed all65536 residual values identically; `math.fsum` differs from saved SSE by at most2.0061×10⁻¹⁶ relatively. This measured arithmetic difference is not physical error, a quality gate or a new tolerance.

The page rounds displayed a for readability; calculation uses CSV double-precision values. The [completed artifact](../../reports/m2_pixel_residuals_20261028_v0.1.0/pixel-residuals.manifest.json) binds eight outputs: an eight-row summary CSV, NPZ with eight residual arrays/two wavelength axes, full/zoom PNG+SVG and bilingual notes, with308 source bindings. Both scientific PNGs were visually inspected.

## 3. Page and launcher

Existing node routes such as`/nodes/2.5/zero_onset/index.en.html` gain a signed-residual anchor. Node spectra and holdout comparisons remain available. The residual query stays2.5eV when browsing another upper node. The existing14 downloads retain their handlers; new scientific exports are available through the report links above.

Project root, with a nonexistent session directory:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.serve_m2_pixel_residuals reports/m2_archive_compatibility_20261024_v0.1.0 <new-session>
```

`m2_saved_pixel_residuals.py` extends the saved comparison reader and checks query/candidate IDs/arrays before applying stored scales. `m2_pixel_residual_assets.py` renders bilingual SVGs;`m2_pixel_residual_runtime.py` appends responses while retaining routes/downloads/request guards. `export_m2_pixel_residuals.py` creates independent scientific exports and rejects existing output directories. N/NC code and historical artifacts are preserved.

## 4. Verification and next step

Project-root commands use`.venv-engineering-20261023/Scripts/python.exe -B -X utf8`:

```text
-m pytest tests/test_m2_pixel_residuals.py tests/test_m2_node_comparison.py -q --tb=short --basetemp .pytest-pixel-residual-final-20261028 -o cache_dir=.pytest-demo-cache-20261024
-m workflows.export_m2_pixel_residuals reports/m2_pixel_residuals_20261028_v0.1.0
reports/m2_pixel_residual_evidence_20261028_v0.1.0/verify.py
reports/m2_pixel_residual_evidence_20261028_v0.1.0/verify_http.py
```

38 focused tests passed in13.99s; six-file Ruff/format and five-implementation mypy passed. Independent verification checked308 sources/eight outputs and all eight curves. The [validation receipt](../../reports/m2_pixel_residual_evidence_20261028_v0.1.0/validation.json) records final HTTP pages/downloads/rejections/closure. Initial long lines and an NPZ keyword type hint were corrected; no gate was lowered.

Scope covers real readers and layered node/comparison/residual HTTP handlers. Complete multi-service startup, browser visual/mobile/accessibility, full suite, CI, installed wheel and other platforms were not run. Scientific-PNG inspection is not browser validation. No new gates, physical approvals or commit/push.

Next decompose the same saved residual arrays into SSE contributions around750/751/811nm, quantify local ranking contributions and connect them with existing mechanism explanations. No new forwards/scans are needed. Recommended model: Sol high reasoning.

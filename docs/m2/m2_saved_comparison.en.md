# Five-temperature saved spectra in the unified platform

[中文](m2_saved_comparison.zh.md) · [Physics/data explanation](m2_temperature_demo_comparison.en.md)

This entry presents existing Te=1,2,3,4,5eV fixed-condition results in the unified platform:
two verified figures,a five-temperature table and11allowlisted downloads.No rate averaging,CR,
instrument propagation or noise sampling is performed.

## Use

Retained local session:`http://127.0.0.1:8770/comparison/index.zh.html`;English uses
`/comparison/index.en.html`.Home also links to both.The URL requires the local service to run.
Session:`reports/m2_comparison_platform_check_20261025_v0.1.0`.

Future new session,from the project root with a nonexistent final directory:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.serve_m2_comparison_platform reports/m2_archive_compatibility_20261024_v0.1.0 reports/my_new_comparison_session
```

Occupied ports are not adopted.Stop your existing owned session through its original home
control after tasks finish.No forced termination of active work.Old entries/frozen files remain intact.

## Display

Fixed ne=1e16m^-3,beta(1s4)=0.01,beta(1s2)=0.1,clipped_table,exposure0.1s;
assumed650–1100nm/8192pixel instrument.Full parameters are in `request.snapshot.json`.
The four panels show absolute source,unit-area source,mean pixel counts and unit-sum dark-subtracted
pixel signal.Source normalization spans640–1200nm/all29branches,pixel normalization only the
detector band;they are not pointwise equivalent.The other figure shows29branch radiance fractions;
columns are categories and labels give actual wavelengths.

These are mean spectra,not noisyADC.The1eV mean peak~0.127counts is below assumed3count read-noise
standard deviation.Other conditions remain fixed;this does not prove uniqueTe recovery with
unknown density/betas.The page uses7significant digits;downloads preserve original precision.

## Provenance

Numerical source:`m2_temperature_demo_comparison_20261024_v0.1.0`;figures:
`m2_temperature_demo_check_20261024_v0.1.0` with corrected display limits.Original figures/data
are not changed or recomputed.Loading checks the registered comparison contentSHA,279source
occurrences,56output registrations and independent display-verification fileSHA.
The display check must reference the same comparison identity.Downloads accept only a fixed list.
Read requests check sources again.Drift409,bad origin403,write requests to display routes405.

## Actual validation

Project-root Python prefix:`.venv-engineering-20261023/Scripts/python.exe -B -X utf8`:

```text
-m pytest tests/test_m2_saved_comparison.py tests/test_m2_parallel_runtime.py tests/test_m2_platform.py -q --tb=short --basetemp .pytest-m2-gallery-final-20261025 -o cache_dir=.pytest-demo-cache-20261024
-m ruff check src/arspectwin/platform/m2_saved_comparison.py src/arspectwin/platform/m2_comparison_assets.py src/arspectwin/platform/m2_comparison_runtime.py workflows/serve_m2_comparison_platform.py tests/test_m2_saved_comparison.py
-m ruff format --check src/arspectwin/platform/m2_saved_comparison.py src/arspectwin/platform/m2_comparison_assets.py src/arspectwin/platform/m2_comparison_runtime.py workflows/serve_m2_comparison_platform.py tests/test_m2_saved_comparison.py
-m mypy src/arspectwin/platform/m2_saved_comparison.py src/arspectwin/platform/m2_comparison_assets.py src/arspectwin/platform/m2_comparison_runtime.py workflows/serve_m2_comparison_platform.py
```

20tests pass14.86s,Ruff/format5files,mypy4modules pass.RealHTTP home/bilingual pages,twoPNG/CSV/NPZ
byte identity and405/409/403pass.Protected manifest/arrays/table/display-verification/figure hashes
unchanged,jobs0→0.Browser confirms bilingual navigation,both images,five rows and11links.
[HTTP](../../reports/m2_comparison_platform_evidence_20261025_v0.1.0/http.json) ·
[Browser](../../reports/m2_comparison_platform_evidence_20261025_v0.1.0/browser.json).

Service retained for viewing;previously verified normal shutdown was not repeated.Fullsuite,CI,
installation,mobile and new physical calculations notrun.DevTools unavailable;actual browser
verification used availableCUA.No new quality/scientific gate or commit/push.

![Chinese page](../../reports/m2_comparison_platform_evidence_20261025_v0.1.0/comparison.zh.png)

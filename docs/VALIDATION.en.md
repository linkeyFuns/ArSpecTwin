# P0 verification record

[Audit](PHYSICS_AUDIT.en.md) · [中文](VALIDATION.md)

Commands ran from the repository root on Windows with Python 3.13.15.

| Check | Observed result |
|---|---|
| Targeted physics and experiment interfaces | 110 passed, including nine new slab test cases and regressions for atomic IO, Voigt limits, population/energy averaging, detector integration and experimental likelihood. |
| Historical M1 evaluation protocol | Four passed and one failed. The saved metrics mapping reloads as test/train/validation. The historical reports used train/validation/test. Reordering only the in-memory mapping reproduces both reports exactly. |
| Collection and startup | 3,143 tests collected. pip check and CLI help succeeded. |
| Saved M2 retrieval | `checked_parent` verified 571 source and output bindings for the 4% wall-return retrieval at 700–900 nm. [Retrieval manifest](../reports/m2_instrument_window_retrieval_4pct_700_900_20261128_v0.1.0/manifest.json) |
| Static checks | Ruff and format checks passed for both new Python files, and strict mypy passed for the operator. |

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_uniform_slab_transfer.py tests/test_spectra.py tests/test_atomic_io.py tests/test_atomic_cr_spectrum.py tests/test_m2_population_spectrum.py tests/test_m2_population_spectrum_checked.py tests/test_electron_rate_average.py tests/test_kinetics.py tests/test_general_instrument.py tests/test_experimental_likelihood.py -q --tb=short -o cache_dir=.pytest-demo-cache-20261024
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_m1_evaluation_protocol.py -q --tb=short -o cache_dir=.pytest-demo-cache-20261024
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest --collect-only -q -o cache_dir=.pytest-demo-cache-20261024
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pip check
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m arspectwin.cli --help
& .\.venv-engineering-20261023\Scripts\ruff.exe check src/arspectwin/spectra/transfer.py tests/test_uniform_slab_transfer.py
& .\.venv-engineering-20261023\Scripts\ruff.exe format --check src/arspectwin/spectra/transfer.py tests/test_uniform_slab_transfer.py
& .\.venv-engineering-20261023\Scripts\mypy.exe --strict src/arspectwin/spectra/transfer.py
```

The initial combined run had 113 passes and two failures. The new integration assertion subtracted dark counts from nearly zero signal tails, amplifying round-off. The revised assertion compares total expected counts. A separate analytical check verifies the 10⁻¹² optical-depth limit. The historical Ridge failure was reproduced separately.

## Analytical example

With a common radiance-density unit, the results are approximately 5, 4.999999999996, 2.942695040889 and 0.02. Another test composes normalized synthetic line emission, slab transfer and the existing detector, including the dark contribution.

```powershell
@'
import numpy as np
from arspectwin.spectra.transfer import propagate_uniform_slab

depth = np.array([0.0, 1e-12, np.log(2.0), 100.0])
print(propagate_uniform_slab(2.0, depth, incident_spectral_radiance=3.0))
'@ | & .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -
```

Full-suite execution and coverage, Python 3.12, hosted CI, full historical replay, measured opacity, absolute calibration and blind experiment acceptance remain unverified. Spectral-coordinate conversion and a sourced common-upper branch case are targets for the next increment.

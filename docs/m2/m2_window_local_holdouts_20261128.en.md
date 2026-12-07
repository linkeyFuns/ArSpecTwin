# 2.25 and 2.75 eV holdouts in the 700–900 nm window

The workflow reuses saved line radiances for 29 transitions at two holdout temperatures. Both queries have an electron density of 10¹⁶ m⁻³ and escape factors of 0.01 for 1s4 and 0.1 for 1s2. It reconstructs four saved spectra on the native 8192-pixel response basis, then projects the same radiances onto the saved 2048-pixel window basis. The queries use expected linear counts at 0.1 s. Each query is scored against the 540 candidates with the same onset policy, at library temperatures of 1, 2, 3, 4 and 5 eV. The analysis preserves the five aperture masks, observation-derived weights and nonnegative brightness fit per candidate from the line-addition study. [Previous 2.5 eV comparison](m2_window_line_additions_20261124.en.md) · [中文](m2_window_local_holdouts_20261128.zh.md)

The table shows the leading temperature and the rank of 1 eV when electron density and both escape factors are free.

| Mask | Pixels | 2.25 eV, zero onset | 2.25 eV, clipped table | 2.75 eV, zero onset | 2.75 eV, clipped table |
|---|---:|---|---|---|---|
| Original two lines | 20 | 2 eV / 2nd | 2 eV / 2nd | 1 eV / 1st | 3 eV / 2nd |
| Add 810.3693 nm | 30 | 2 eV / 3rd | 2 eV / 4th | 3 eV / 5th | 3 eV / 5th |
| Add 842.4648 nm | 30 | 2 eV / 2nd | 2 eV / 3rd | 3 eV / 4th | 3 eV / 5th |
| Add both lines | 40 | 2 eV / 3rd | 2 eV / 4th | 3 eV / 5th | 3 eV / 5th |
| Nine-line reference | 90 | 2 eV / 3rd | 2 eV / 3rd | 3 eV / 4th | 3 eV / 4th |

Adding 810.3693 nm ranks the nearest library temperature first for both queries under both policies and all four parameter scopes. Adding 842.4648 nm alone gives the same first ranks. The free-group weighted SSE gap between 3 and 2 eV for the 2.25 eV clipped-table query is 3.319 with two lines, 0.597 after adding 810.3693 nm, and 39.448 with nine lines. For the 2.75 eV query, adding 810.3693 nm increases the 3 eV lead over 2 eV to 89.389 under zero onset and 100.565 under clipped table. Score gaps sum contributions over each mask's selected pixels, so comparisons across masks also reflect their different pixel counts. These results apply to the current noise-free queries, discrete library and instrument assumptions. Ranking stability under noise remains open.

The workflow ran 20 library rankings, yielding 10,800 candidate scores and 400 temperature rows. It performed zero rate averages, population solves, line-response propagations or random noise draws. The largest native count reconstruction error was 2.685 × 10⁻¹⁶ in relative L2. Independent calculation verified the manifest digest, the four output hashes, the window count projection, all candidate fits and the temperature summaries.

Run from the project root and use a fresh output path.

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.compare_m2_window_local_holdouts reports/m2_local_temperature_nodes_20261026_v0.1.1 reports/m2_window_line_additions_700_900_20261124_v0.1.0 reports/m2_holdout_window_700_900_20261124_v0.1.0 reports/m2_window_library_700_900_20261124_v0.1.0 reports/m2_window_local_holdouts_700_900_NEW
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_multiexposure_library.py tests/test_line_response_library.py tests/test_m2_window_library.py -q --tb=short -o cache_dir=.pytest-demo-cache-20261024
& .\.venv-engineering-20261023\Scripts\ruff.exe check workflows/compare_m2_window_local_holdouts.py
& .\.venv-engineering-20261023\Scripts\ruff.exe format --check workflows/compare_m2_window_local_holdouts.py
```

Nine targeted tests, Ruff and the format check passed. [Temperature rankings](../../reports/m2_window_local_holdouts_700_900_20261128_v0.1.0/temperature-rankings.csv) · [Candidate scores](../../reports/m2_window_local_holdouts_700_900_20261128_v0.1.0/candidate-scores.csv) · [Native count reconstruction](../../reports/m2_window_local_holdouts_700_900_20261128_v0.1.0/native-validation.csv) · [Run manifest](../../reports/m2_window_local_holdouts_700_900_20261128_v0.1.0/manifest.json)

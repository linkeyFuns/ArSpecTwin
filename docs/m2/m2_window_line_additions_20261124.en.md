# Adding apertures to the 700–900 nm holdout comparison

[中文](m2_window_line_additions_20261124.zh.md) · [Two-line and nine-line comparison](m2_window_nine_line_mean_20261124.en.md)

Start from the 750.3869 and 811.5311 nm apertures. Add 810.3693 nm and 842.4648 nm separately, then together. All three comparisons use the saved noise-free 2.5 eV query at 0.1 s and the same 540 candidates for each onset policy. Each aperture uses the original ±0.5 nm width and nearest-line pixel assignment. Each template refits one nonnegative source brightness scale on the selected pixels. The two-line and nine-line scores are read from the saved comparison.

| Scoring apertures | Pixels | Zero-onset free-group lead | Clipped-table free-group lead | 1 eV temperature rank, zero onset / clipped table |
|---|---:|---:|---:|---|
| Original two lines | 20 | 1 eV | 1 eV | 1 / 1 |
| Original two + 810.3693 nm | 30 | 3 eV | 3 eV | 4 / 5 |
| Original two + 842.4648 nm | 30 | 2 eV | 3 eV | 3 / 4 |
| Original two + both additions | 40 | 3 eV | 3 eV | 4 / 5 |
| Nine-line reference | 90 | 3 eV | 3 eV | 3 / 3 |

Adding 810.3693 nm gives 3 eV first under both policies and all four candidate scopes: fixed density and escape factors, density free, escape factors free, and both free. In the free groups, the weighted SSE gap between the 2 eV runner-up and 3 eV lead is 8.73 for zero onset and 24.94 for clipped table. Adding 842.4648 nm also displaces 1 eV. For zero onset, 2 eV leads with escape factors free or with both parameter sets free. Adding both lines gives a 3 eV lead for both policies.

The comparison covers one 2.5 eV holdout, the two selected additions and the current discrete library. The query temperature is absent from the library. Scores describe the current ranking under the selected masks and fitted brightness. Experimental recognition rates and optimal line selection require separate evidence.

The run performed 3240 new fits and reused 2160 saved scores from the two-line and nine-line references. It saved five masks, 5400 candidate scores and 200 temperature rows. Independent readback checked the three new masks and all new fits. Both policies used 20, 30, 30, 40 and 90 pixels in the five cases. Six targeted tests, Ruff and format checks passed. There were zero new rate averages, population solves, spectrum propagations or noise draws.

Run from the project root with a new output directory.

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.compare_m2_window_line_additions reports/m2_window_nine_line_mean_700_900_20261124_v0.1.1 reports/m2_holdout_window_700_900_20261124_v0.1.0 reports/m2_window_library_700_900_20261124_v0.1.0 reports/m2_window_line_additions_700_900_NEW
```

[Temperature summary](../../reports/m2_window_line_additions_700_900_20261124_v0.1.0/temperature-rankings.csv) · [Candidate scores](../../reports/m2_window_line_additions_700_900_20261124_v0.1.0/candidate-scores.csv) · [Scoring masks](../../reports/m2_window_line_additions_700_900_20261124_v0.1.0/aperture-masks.npz) · [Run manifest](../../reports/m2_window_line_additions_700_900_20261124_v0.1.0/manifest.json)

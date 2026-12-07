# Two-line and nine-line holdout comparison in the 700–900 nm window

[中文](m2_window_nine_line_mean_20261124.zh.md) · [Two-line control](m2_window_two_line_mean_20261124.en.md)

Scoring on the same 700–900 nm air-wavelength grid expands from 20 pixels around two lines to 90 pixels around nine lines. The query remains the saved 2.5 eV count expectation at 0.1 s. Each cross-section onset policy uses the same 540 candidates as before. Templates, pixel axes and count weights follow the two-line control. Each template refits one nonnegative source brightness scale on the selected pixels. The original 912.2967 nm aperture is outside the detector. The nine apertures inside it are fully covered.

| Onset policy | Candidate scope | Two-line lead | Nine-line lead | Nine-line temperature order / eV |
|---|---|---:|---:|---|
| Zero onset | Fixed density and escape factors | 3 eV | 3 eV | 3, 2, 1, 4, 5 |
| Zero onset | Density free | 2 eV | 3 eV | 3, 2, 1, 4, 5 |
| Zero onset | Escape factors free | 1 eV | 3 eV | 3, 2, 1, 4, 5 |
| Zero onset | Both free | 1 eV | 3 eV | 3, 2, 1, 4, 5 |
| Clipped table | Fixed density and escape factors | 3 eV | 2 eV | 2, 3, 1, 4, 5 |
| Clipped table | Density free | 2 eV | 2 eV | 2, 3, 1, 4, 5 |
| Clipped table | Escape factors free | 1 eV | 3 eV | 3, 2, 1, 4, 5 |
| Clipped table | Both free | 1 eV | 3 eV | 3, 2, 1, 4, 5 |

The nine-line free groups give weighted SSEs of 36.6856 and 37.4353 for the leading 3 eV candidates. The 2 eV runners-up score 37.8263 and 38.1671. The former two-line 1 eV winners fall to candidate ranks 158 and 491 after refitting on nine lines, with brightness scales of about 2179 and 207. Even the best nine-line 1 eV candidates score 220.1654 and 211.2448, placing 1 eV third in both temperature rankings.

Grouping weighted residual contributions by nearest line after fitting shows the largest positive difference between the best 1 eV and 3 eV candidates at 811.5311 nm for both policies. Among newly included apertures, 810.3693 and 842.4648 nm have the largest positive differences. The 811.5311 nm aperture was already present in the two-line control. Its difference reflects the residual under the shared nine-line brightness fit. These contributions do not estimate the effect of adding a line by itself. Since the masks contain different numbers of pixels, interpretation uses rankings and score gaps within each mask. The 2.5 eV holdout is outside the library and 2 and 3 eV remain close. Cross-section source review remains `unreviewed`.

The run saved 1080 paired candidate scores and 40 temperature summaries. Independent reconstruction checked brightness, weighted SSE and the four group rankings. Both policies used 90 pixels and no fit hit the saturation constraint. There were no new forwards, population solves, rate averages or noise draws. Six targeted tests, Ruff and formatting checks passed from the project root. The first output remains at v0.1.0. Removing an unused import led to v0.1.1, with identical result CSV bytes.

Run from the project root with a new output directory.

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.compare_m2_window_nine_line reports/m2_window_two_line_mean_700_900_20261124_v0.1.0 reports/m2_holdout_window_700_900_20261124_v0.1.0 reports/m2_window_library_700_900_20261124_v0.1.0 reports/m2_window_nine_line_mean_700_900_NEW
```

[Temperature summary](../../reports/m2_window_nine_line_mean_700_900_20261124_v0.1.1/temperature-rankings.csv) · [Candidate scores](../../reports/m2_window_nine_line_mean_700_900_20261124_v0.1.1/candidate-scores.csv) · [Run manifest](../../reports/m2_window_nine_line_mean_700_900_20261124_v0.1.1/manifest.json)

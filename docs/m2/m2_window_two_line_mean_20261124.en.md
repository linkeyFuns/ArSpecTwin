# Two-line retrieval of the 700–900 nm holdout

[中文](m2_window_two_line_mean_20261124.zh.md) · [Window-specific candidate library](m2_window_library_20261124.en.md)

The query is the saved noise-free count expectation at 2.5 eV and 0.1 s exposure. The 700–900 nm window fully covers the original ±0.5 nm apertures around 750.3869 and 811.5311 nm. Both onset policies use 20 pixels. Each policy ranks its own 540 candidates. Each temperature is scored by the lowest weighted SSE among its candidates.

The existing count ranker uses nominal shot, read and quantization variances evaluated at the query expectations. It fits a nonnegative source brightness scale for each template and handles dark counts separately. The fixed group selects the five candidates at $n_{\mathrm e}=10^{16}\,\mathrm{m^{-3}}$, $\beta_{\mathrm{1s4}}=0.01$ and $\beta_{\mathrm{1s2}}=0.1$ from those scores. The free group uses every density and escape factor in the library. Both groups use the same mask, weights and brightness treatment.

| Onset policy | Fixed-group temperature order / eV | Free-group temperature order / eV | Fixed minimum weighted SSE | Free minimum weighted SSE | Free winner brightness scale |
|---|---|---|---:|---:|---:|
| Zero onset | 3, 2, 1, 4, 5 | 1, 2, 3, 4, 5 | 15.6606 | 4.320×10⁻⁷ | 3002.84 |
| Clipped table | 3, 2, 1, 4, 5 | 1, 3, 2, 4, 5 | 16.9739 | 0.0163917 | 612.86 |

Filtering the saved scores by one set of parameters at a time gives 2 eV at $10^{17}\,\mathrm{m^{-3}}$ when only density is free. When only the escape factors are free, both policies retain their original 1 eV free-group winner. Both select $\beta_{\mathrm{1s4}}=10^{-4}$, with $\beta_{\mathrm{1s2}}=0.1$ for zero onset and $10^{-6}$ for clipped table. Varying escape factors is sufficient for the switch to 1 eV in this case.

The 2.5 eV query is absent from the library. The leading scores quantify agreement around the two lines under the fitted brightness scale. The approximately 613-fold to 3003-fold scales show how weakly absolute brightness constrains these winners. This single synthetic holdout comparison provides finite-library ranks. Classification probabilities, confidence intervals and experimental accuracy were not estimated.

The result contains 1080 candidate scores and 20 temperature summaries. The summary's `rank` is the candidate rank among the 540 candidates of its policy. The `temperature_rank` is computed within the stated group. Readback independently reconstructed brightness and SSE. No candidate hit the saturation constraint. A 750–850 nm comparison was rejected for incomplete two-line coverage before creating an output directory. Nineteen targeted tests, Ruff and formatting checks passed. No new noise frames, rate averages, population solves or line propagations were generated.

Run from the repository root with a new output directory.

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.retrieve_m2_window_mean_control reports/m2_holdout_window_700_900_20261124_v0.1.0 reports/m2_window_library_700_900_20261124_v0.1.0 reports/m2_window_two_line_mean_700_900_NEW
```

[Temperature summary](../../reports/m2_window_two_line_mean_700_900_20261124_v0.1.0/temperature-rankings.csv) · [Candidate scores](../../reports/m2_window_two_line_mean_700_900_20261124_v0.1.0/candidate-scores.csv) · [Run manifest](../../reports/m2_window_two_line_mean_700_900_20261124_v0.1.0/manifest.json)

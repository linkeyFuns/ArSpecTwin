# M2 custom-window candidate libraries and scoring coverage

[中文](m2_window_library_20261124.zh.md) · [Previous 2.5 eV holdout comparison](m2_window_holdout_20261124.en.md)

The 750–850 nm and 700–900 nm air-wavelength windows each have 1080 candidate spectra. Each template combines the original library's 29 branch radiances with the saved response basis for that detector grid. Candidate labels match the original table byte for byte. Templates store source-only counts/s. Scoring should scale by exposure and add known dark counts separately.

Scoring coverage uses the original line selection, ±0.5 nm half width and nearest-line pixel-center rule. Reconstructing the original 8192-pixel masks reproduced both saved masks before application to the two new grids. The coverage CSV records the interval, geometric coverage, number of selected pixels, and first and last selected pixel centers for each line.

| Air wavelength span | Candidates × pixels | Original two-line coverage | Original ten-line coverage | Retained two-line / ten-line pixels |
|---|---:|---|---|---:|
| 750–850 nm | 1080 × 1024 | 1 full, 1 clipped | 8 full, 1 clipped, 1 outside | 19 / 89 |
| 700–900 nm | 1080 × 2048 | 2 full | 9 full, 1 outside | 20 / 90 |

The 912.2967 nm aperture lies outside both windows. The 750.3869 nm aperture begins at 749.8869 nm, so its lower end is clipped in the narrower window. The output stores coverage subsets as `covered_two_line_mask` and `covered_ten_line_mask`. The manifests record completeness for each feature set. The original ten-line retrieval requires complete coverage to use the same scoring definition.

Both outputs passed the existing library reader. An independent contraction checked all 2160 templates, candidate order and pixel axes. The ten candidate expectations in the previous holdout comparison were also recovered on both grids. Seventeen related tests, Ruff and formatting checks passed. This work made zero new line propagations, population solves, rate averages, noise draws or retrieval calls.

Run the commands from the repository root with new output directories.

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.build_m2_window_library reports/m2_holdout_window_750_850_20261124_v0.1.0 reports/m2_window_library_750_850_NEW
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.build_m2_window_library reports/m2_holdout_window_700_900_20261124_v0.1.0 reports/m2_window_library_700_900_NEW
```

[750–850 nm manifest](../../reports/m2_window_library_750_850_20261124_v0.1.0/full-library.manifest.json) · [750–850 nm coverage CSV](../../reports/m2_window_library_750_850_20261124_v0.1.0/aperture-coverage.csv) · [700–900 nm manifest](../../reports/m2_window_library_700_900_20261124_v0.1.0/full-library.manifest.json) · [700–900 nm coverage CSV](../../reports/m2_window_library_700_900_20261124_v0.1.0/aperture-coverage.csv)

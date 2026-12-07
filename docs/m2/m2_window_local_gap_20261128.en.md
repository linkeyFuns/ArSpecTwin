# Where the 2/3 eV score gap comes from in the 700–900 nm window

The queries use saved expected counts at 2.25 and 2.75 eV. For each query, onset policy and aperture set, the workflow reads the saved best fits at 2 and 3 eV from the group with free electron density and escape factors. It reconstructs weighted squared residuals with the original observation-derived variance and usable pixel rules. The difference is the 3 eV score minus the 2 eV score. A positive value means the counts in that aperture are closer to the selected 2 eV fit. [Previous holdout comparison](m2_window_local_holdouts_20261128.en.md) · [中文](m2_window_local_gap_20261128.zh.md)

## The 2.25 eV clipped-table case

| Aperture set | Original two apertures | Other apertures | 3 eV score minus 2 eV score |
|---|---:|---:|---:|
| Original two lines | +3.319 | 0 | +3.319 |
| Add 810.3693 nm | +1.223 | −0.626 | +0.597 |
| Add 842.4648 nm | +1.379 | +0.056 | +1.435 |
| Add both lines | +1.248 | −0.516 | +0.732 |
| Nine-line reference | +23.748 | +15.700 | +39.448 |

With the 810.3693 nm addition, the 750.3869, 811.5311 and 810.3693 nm apertures contribute +1.239, −0.016 and −0.626, respectively. Compared with the two-line fit, the contribution from the shared apertures decreases by 2.095 and the added aperture contributes −0.626. The best 2 eV candidate changes from `sample-662` to `sample-749`. The 3 eV candidate remains `sample-786`, with its fitted brightness changing from 0.93484 to 0.94072.

In the nine-line comparison, the 810.3693 nm aperture contributes +4.896. The 3 eV candidate is now `sample-819`, and the largest aperture contribution is +20.542 at 811.5311 nm. These values depend on the candidates and brightness scales selected for each aperture set. Each aperture groups saved detector pixels, whose expected signal includes contributions from every transition that reaches those pixels. The decomposition describes the deterministic score gap for the selected pair. Stability under noise remains open.

## Reproduction and checks

Run from the project root and use a fresh output path.

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.attribute_m2_window_local_gap reports/m2_window_local_holdouts_700_900_20261128_v0.1.0 reports/m2_window_line_additions_700_900_20261124_v0.1.0 reports/m2_holdout_window_700_900_20261124_v0.1.0 reports/m2_window_library_700_900_20261124_v0.1.0 reports/m2_window_local_gap_700_900_NEW
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_multiexposure_library.py tests/test_m2_window_library.py tests/test_feature_window_attribution.py -q --tb=short -o cache_dir=.pytest-demo-cache-20261024
& .\.venv-engineering-20261023\Scripts\ruff.exe check workflows/attribute_m2_window_local_gap.py
& .\.venv-engineering-20261023\Scripts\ruff.exe format --check workflows/attribute_m2_window_local_gap.py
```

The workflow saved 20 temperature pairs and 84 aperture contributions. An independent pixel-by-pixel calculation verified every aperture contribution, the two output hashes and the manifest digest. The largest absolute difference between the reconstructed and saved score gaps was 4.27 × 10⁻¹⁴. A repeat run rejected the existing output directory. All 17 targeted tests, Ruff and the format check passed. There were zero new candidate fits, rate averages, population solves, line-response propagations or random draws. [Temperature-pair summary](../../reports/m2_window_local_gap_700_900_20261128_v0.1.0/temperature-pair-summary.csv) · [Aperture contributions](../../reports/m2_window_local_gap_700_900_20261128_v0.1.0/aperture-contributions.csv) · [Run manifest](../../reports/m2_window_local_gap_700_900_20261128_v0.1.0/manifest.json)

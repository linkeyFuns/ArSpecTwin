# Pixel sampling at a fixed 700–900 nm band

The comparison uses the same hypothetical 4% excited-state wall-return case, atomic data, optical response, 700–900 nm air-wavelength band, 0.1 s exposure, and per-pixel dark count and read noise settings. It reuses the 2048-pixel baseline and generates spectra, response bases and candidate libraries on new 1024- and 4096-pixel grids. Scoring preserves the nine covered lines from the original ten-line definition, the ±0.5 nm apertures, nearest-line pixel assignment and fitted overall brightness. [Baseline workflow](m2_window_forward_retrieval_20261128.en.md) · [中文](m2_window_sampling_20261128.zh.md)

| Detector pixels | Pixel pitch (nm) | Scored pixels per policy | Zero-onset gap | Clipped-table gap |
|---:|---:|---:|---:|---:|
| 1024 | 0.1953125 | 48 | −6.1198 | −4.8914 |
| 2048 | 0.09765625 | 90 | −5.9146 | −4.7286 |
| 4096 | 0.048828125 | 183 | −5.5405 | −4.4224 |

The gap is the minimum weighted SSE at 3 eV minus the minimum weighted SSE at 2 eV. Both policies rank 3 eV first and 2 eV second at all three sampling densities. The same individual candidates achieve the best fits at those two temperatures. Increasing from 2048 to 4096 pixels reduces the 3 eV lead by about 6.3% and 6.5%, respectively. Under the clipped-table policy, 1 and 4 eV exchange third and fourth place. The full zero-onset order is stable across the three grids.

After removing the per-pixel dark contribution, adding adjacent fine pixels reconstructs the coarse grid. Independent checks covered the query signals and all candidate source count rates, with a maximum relative L2 error of 2.08 × 10⁻¹⁶ across the two grid pairs. The weighted scores still depend on the per-pixel signals, statistical weights and selected pixels. This comparison varies detector sampling while holding the optical line-spread and response curves fixed. It uses deterministic expected counts.

## Reproduction and checks

Run from the repository root. Use fresh `_NEW` directories and reuse the saved 2048-pixel ranking.

```powershell
$python = '.\.venv-engineering-20261023\Scripts\python.exe'
$case = 'reports/m2_return_self_describing_4pct_20261119_v0.1.0'
$rankings = @('reports/m2_instrument_window_retrieval_4pct_700_900_20261128_v0.1.0')
foreach ($pixels in 1024, 4096) {
    $tag = '700_900_p{0}_NEW' -f $pixels
    $window = "reports/m2_instrument_window_4pct_$tag"
    $basis = "reports/m2_holdout_window_$tag"
    $library = "reports/m2_window_library_$tag"
    $rank = "reports/m2_instrument_window_retrieval_4pct_$tag"
    & $python -B -X utf8 -m workflows.simulate_m2_instrument_window $case $window --min-nm 700 --max-nm 900 --pixels $pixels
    if ($LASTEXITCODE -ne 0) { throw 'Window forward failed' }
    & $python -B -X utf8 -m workflows.compare_m2_window_holdout $window $basis
    if ($LASTEXITCODE -ne 0) { throw 'Window basis failed' }
    & $python -B -X utf8 -m workflows.build_m2_window_library $basis $library
    if ($LASTEXITCODE -ne 0) { throw 'Window library failed' }
    & $python -B -X utf8 -m workflows.retrieve_m2_instrument_window $window $library $rank --aperture covered-lines
    if ($LASTEXITCODE -ne 0) { throw 'Ranking failed' }
    $rankings += $rank
}
& $python -B -X utf8 -m workflows.compare_m2_window_sampling reports/m2_window_sampling_700_900_NEW @rankings
```

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_m2_instrument_window.py tests/test_m2_window_library.py tests/test_line_response_library.py tests/test_multiexposure_library.py -q --tb=short -o cache_dir=.pytest-demo-cache-20261024
```

The two new grids required four window propagations, 58 single-line response calculations and 2,160 candidate fits using saved populations and rates. Independent calculation verified 31 output hashes, all new scores and the summary. Inputs with different spectral bands were rejected before creating a comparison. Ten targeted tests, Ruff and the format check passed. [Sampling summary CSV](../../reports/m2_window_sampling_700_900_20261128_v0.1.0/sampling-summary.csv) · [Source manifest](../../reports/m2_window_sampling_700_900_20261128_v0.1.0/manifest.json)

# M2 window forward simulation to candidate retrieval

Pass the directory produced by `arspec simulate instrument-window` directly to `workflows.retrieve_m2_instrument_window`. The queries are the saved expected linear counts, including dark counts, for the two cross-section onset policies. Each query is compared with candidates under the same policy. Scoring uses the existing observation-derived weights, usable-pixel rules and nonnegative brightness fit. Outputs include scores for all candidates, the best candidate at each temperature, the actual input counts and masks, and a provenance manifest with hashes.

Retrieval verifies the source bindings of the forward run and library. It reconstructs the instrument and optical settings from the forward lineage and requires matching atomic data, optics, instrument and pixel coordinates. The library stores source count rates. Scoring uses the exposure registered by the query to convert them to counts. Electron density and both escape factors can vary in the library. [Window libraries and coverage](m2_window_library_20261124.en.md) · [中文](m2_window_forward_retrieval_20261128.zh.md)

| Option | Scoring coverage |
|---|---|
| `--aperture two-line` | Both original apertures must be fully covered. The 700–900 nm window uses 20 pixels. |
| `--aperture covered-lines` | Uses the covered subset of the original ten-line definition. This selects 90 pixels from nine lines in the 700–900 nm window and 89 pixels in the 750–850 nm window. |

## Hypothetical 4% excited-state wall return

The saved 4% case populations were propagated through a 700–900 nm, 2048-pixel window at 0.1 s. The two new window propagations reused the saved populations and rates. Retrieval read these new files and scored 540 candidates for each onset policy.

| Onset policy | Temperature ranking (eV) | Best weighted SSE | Gap between 2 eV and the lead |
|---|---|---:|---:|
| Zero onset | 3, 2, 4, 1, 5 | 4.3062 | 5.9146 |
| Clipped table | 3, 2, 1, 4, 5 | 4.8418 | 4.7286 |

The query case uses an electron temperature of 2.5 eV. A 3 eV template gives the lowest score in the discrete library. The scores quantify spectral agreement in the nine-line window with fitted overall brightness for each candidate. The data review status is `unreviewed`, and this calculation uses deterministic expected counts.

## Reproduction and checks

Run from the project root and use fresh output directories for both stages. Start at the second command to reuse a saved forward result.

```powershell
& .\.venv-engineering-20261023\Scripts\arspec.exe simulate instrument-window reports/m2_return_self_describing_4pct_20261119_v0.1.0 reports/m2_instrument_window_4pct_700_900_NEW --min-nm 700 --max-nm 900 --pixels 2048
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.retrieve_m2_instrument_window reports/m2_instrument_window_4pct_700_900_NEW reports/m2_window_library_700_900_20261124_v0.1.0 reports/m2_instrument_window_retrieval_4pct_700_900_NEW --aperture covered-lines
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_cli_instrument_window.py tests/test_m2_instrument_window.py tests/test_m2_window_library.py tests/test_multiexposure_library.py -q --tb=short -o cache_dir=.pytest-demo-cache-20261024
```

Independent readback verified both manifests, six output hashes, both count arrays, all 1,080 fits and all 10 temperature rows. Separate live runs exercised the 750–850 nm coverage subset and the full two-line mask at 700–900 nm. An incompatible window and incomplete two-line coverage were each rejected before output creation. Nine targeted tests, Ruff and the format check passed. [Window forward manifest](../../reports/m2_instrument_window_4pct_700_900_20261128_v0.1.0/manifest.json) · [Candidate scores](../../reports/m2_instrument_window_retrieval_4pct_700_900_20261128_v0.1.0/candidate-scores.csv) · [Temperature ranking](../../reports/m2_instrument_window_retrieval_4pct_700_900_20261128_v0.1.0/temperature-rankings.csv) · [Retrieval manifest](../../reports/m2_instrument_window_retrieval_4pct_700_900_20261128_v0.1.0/manifest.json)

## One-command run and stage-specific retry

Run from the project root. The candidate library supplies the wavelength bounds and pixel count. The entry point checks output paths, provenance, atomic data, the instrument contract and aperture coverage before spectrum propagation. Each stage saves its own manifest. If ranking fails after the forward completes, the error identifies the saved forward directory. Use the stand-alone retrieval command above with that directory and a fresh ranking destination.

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.run_m2_window_retrieval reports/m2_return_self_describing_4pct_20261119_v0.1.0 reports/m2_window_library_750_850_20261124_v0.1.0 reports/m2_instrument_window_4pct_750_850_NEW reports/m2_instrument_window_retrieval_4pct_750_850_NEW --aperture covered-lines
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_m2_window_retrieval_pipeline.py tests/test_m2_instrument_window.py tests/test_m2_window_library.py tests/test_multiexposure_library.py -q --tb=short -o cache_dir=.pytest-demo-cache-20261024
```

This command used the saved 4% wall-return populations for a fresh 750–850 nm, 1024-pixel window. Both onset policies used 89 pixels. All ten temperature summary rows selected the same candidates and order as in the 700–900 nm run above. The largest weighted SSE difference was 1.99 × 10⁻¹³. Both windows have a pixel pitch of 0.09765625 nm, and their centers nearly coincide in the overlap. The comparison tests window cropping at this sampling interval. [Narrow-window forward manifest](../../reports/m2_instrument_window_4pct_750_850_20261128_v0.1.0/manifest.json) · [Narrow-window temperature ranks](../../reports/m2_instrument_window_retrieval_4pct_750_850_20261128_v0.1.0/temperature-rankings.csv) · [Narrow-window retrieval manifest](../../reports/m2_instrument_window_retrieval_4pct_750_850_20261128_v0.1.0/manifest.json)

Independent calculation checked both manifests, all six output hashes, 1,080 candidate scores and ten temperature rows. Ten targeted tests covered overlapping output paths, incomplete two-line coverage and forward preservation after an injected ranking failure. Ruff and the format check passed.

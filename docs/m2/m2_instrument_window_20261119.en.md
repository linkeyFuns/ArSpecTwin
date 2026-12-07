# Optional detector window from saved populations

`workflows.simulate_m2_instrument_window` reads both saved populations from a self-describing wall case, changes only the detector wavelength window and pixel count, then propagates the original source spectrum with the saved line parameters, instrument response, broadening, exposure and conversion. To avoid unvalidated extrapolation, the new window must lie within the original 650–1100 nm detector domain; instruments with bad pixels are rejected rather than remapped. This does not validate a wider OES range or a measured spectrometer.

From the project root in its environment, with new output directories:

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.simulate_m2_instrument_window reports/m2_return_self_describing_3pct_20261119_v0.1.0 reports/m2_instrument_window_700_900_20261119_v0.1.0 --min-nm 700 --max-nm 900 --pixels 2048
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.export_m2_instrument_window reports/m2_instrument_window_700_900_20261119_v0.1.0 reports/m2_instrument_window_700_900_csv_20261119_v0.1.0
```

The [pixel CSV](../../reports/m2_instrument_window_700_900_csv_20261119_v0.1.0/expected_pixels.csv) contains 2048 air-wavelength centers and two policies' expected linear counts including dark counts; the underlying 3% excited-return case is hypothetical. Pixel widths differ from the prior 8192-pixel case, so direct pixelwise subtraction is not a valid instrument comparison.

Two spectral forwards, zero new rate averages or population solves; 543 source/output bindings checked, both sets of 29 source-line radiances matched the saved case at rtol=1e-13, and both 2048-point axes/counts matched CSV elementwise. Three focused tests passed in 6.66 s; Ruff passed for both workflows and the test. Other window combinations, measured instruments, browser display and the full suite were not tested.

## Standard command flow

From the project root in its environment, use `arspec simulate instrument-window <saved-population> <new-window-output> --min-nm 700 --max-nm 900 --pixels 2048`, then `arspec simulate export-instrument-window <window-output> <new-csv-output>`, and `arspec simulate detector-band <window-output> <new-band-output> --min-nm 811.1311 --max-nm 811.9311`. Each output directory must not exist. These commands depend on repository workflows and saved research artifacts; standalone installation is not guaranteed. Help, stub dispatch and actual CLI export were checked; the CLI CSV hash matches the earlier workflow export. No instrument forward was rerun through the new CLI in this step. Five related tests and Ruff passed. Band bounds assume nonnegative expected signal and are neither confidence intervals nor automatically isolated lines.

## End-to-end 750–850 nm CLI example (2026-11-20)

From the project root, the three `arspec simulate` commands above were run in order with source `reports/m2_return_self_describing_3pct_20261119_v0.1.0`: `instrument-window` produced `reports/m2_cli_window_750_850_20261120_v0.1.0` with 750–850 nm and 1024 pixels; `export-instrument-window` produced `reports/m2_cli_window_750_850_csv_20261120_v0.1.0`; `detector-band` produced `reports/m2_cli_window_750_850_band_20261120_v0.1.0` for 811.1311–811.9311 nm.

The [pixel CSV](../../reports/m2_cli_window_750_850_csv_20261120_v0.1.0/expected_pixels.csv) matches the saved arrays element by element for all 1024 wavelengths and both policies. Window and band output hashes were checked. The window manifest records two spectral forwards and no new rate averages or population solves. Eight pixels lie entirely inside the band and ten intersect it. Background-subtracted geometric bounds are 372.93984460752637–372.9398446075264 counts for zero_onset and 313.9095803931207–313.9095803931208 for clipped_table. These assume a nonnegative continuous background-subtracted expected signal and known dark counts; they are neither confidence intervals nor isolated-line measurements. Full-suite and measured-instrument validation were not run; the command flow depends on repository workflows and saved research artifacts.

## Bilingual saved-window spectrum preview (2026-11-20)

Run `& 'C:/Users/15418/.workbuddy/binaries/python/envs/default/Scripts/python.exe' -B -X utf8 -m workflows.plot_m2_instrument_window reports/m2_cli_window_750_850_20261120_v0.1.0 <new-output-directory>` from the project root. The script writes bilingual PNG, PDF and text-preserving SVG using colors and sizes from the project profile. It checks each array against the manifest output hash and checks array shape, finiteness and ascending wavelengths; it does not verify the full provenance chain or recompute the spectrum. The lines connect pixel-center expected linear counts including dark counts, not a continuous noise-free source spectrum.

Both previews were visually inspected; PDF text and collision subchecks passed. Overall workstation audit did not pass: its old global profile contrast check failed, and the SVG schematic check returned NOT AUDITABLE. Records are saved alongside the figure. Project-profile role tagging is incomplete; these are previews, not figures with completed formal style review. Two input-rejection tests, Ruff and formatting passed. Full-suite and other-window tests were not run.

### Provenance check update (2026-11-20)

The earlier statement that full provenance is not checked describes the initial version. The current plotting script calls the existing `checked_parent` verifier in the project virtual environment before reading arrays: it checks completion, the manifest content digest, source bindings and declared output hashes, and rejects negative expected counts. Run from the project root with both the project and figure-workstation environments available. Preflight does not guarantee that external files remain unchanged during plotting. The existing 750–850 nm saved result was regenerated into `reports/m2_cli_window_750_850_figure_checked_20261120_v0.1.0`; four focused tests, Ruff and formatting passed. No physical model or full test suite was rerun; the formal figure-audit limitations above remain.

### Style annotations and figure checks (2026-11-20)

The plotting script follows the existing spectrum-figure approach to annotate SVG profile and text/curve roles, and applies project-profile text, axis and background colors. An initial case-sensitive color match mislabeled curves; this was corrected with a test and the initial output retained. In `reports/m2_cli_window_750_850_figure_styled_20261120_v0.1.1`, both images were visually inspected; each SVG has 18 editable text elements and two blue/two orange curve/legend elements with the orange line dashed. Both PDFs are 425.2 pt wide, use embedded 8/9 pt fonts, and have zero failures or warnings in PDF collision checks. Five tests, Ruff and formatting passed. The complete workstation audit was not rerun; prior old-global-profile contrast failure and SVG schematic NOT AUDITABLE findings cannot be claimed resolved. No journal compliance or physical accuracy is asserted.

### Standard command to view a saved window (2026-11-20)

From the project root, run `& .\.venv-engineering-20261023\Scripts\arspec.exe simulate plot-instrument-window reports/m2_cli_window_750_850_20261120_v0.1.0 <new-figure-directory>`. It invokes the local figure workstation and repository workflow, verifies the saved artifact and produces bilingual PNG/PDF/SVG without recomputing the physical model. The destination must not exist and both environments must be available. The actual command produced six files in `reports/m2_cli_window_750_850_cli_figure_20261120_v0.1.0`; dispatch, failure propagation, missing workstation and missing checkout were tested. The full figure-workstation audit was not rerun, so the prior limitations remain; the repository workflow is not guaranteed in a standalone installation.

### Figure-to-source record (2026-11-20)

The plotting command now writes `manifest.json` with the source manifest path and hash, hashes of the plotting script/project style/workstation style kernel, six figure hashes and zero physical forwards. Existing provenance checks run before and after drawing; a changed source manifest or rendering input prevents writing the completed manifest. The record does not capture the entire runtime or font files; hashes alone do not establish physical correctness or figure-audit approval. Old directories remain unchanged. In `reports/m2_cli_window_750_850_figure_manifest_20261120_v0.1.0`, one source manifest, three rendering inputs and six output hashes were independently read back; ten plotting/CLI tests, Ruff and formatting passed.

### View a saved window in the M2 page (2026-11-20)

From the project root, run `& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.serve_m2_window_platform reports/m2_cli_window_750_850_figure_manifest_20261120_v0.1.0 <new-session-directory> --port 8780`. Open the printed local M2 address and select “Saved window”; the read-only page offers bilingual views and registered PNG/PDF/SVG downloads. It displays the window, pixel count and synthetic expected counts including dark counts; browsing does not run a simulation. One preselected figure directory is served; arbitrary browsing is not supported. Stop the launching process to stop the server.

Actual HTTP checks returned the original M2 page/catalog, bilingual window pages and a byte-matching PNG; unregistered path, POST and cross-origin requests returned 404, 405 and 403 respectively. No job was created by browsing. Two focused tests checked changed-image and missing-manifest rejection, and Ruff/format passed. Browser visual interaction, full suite and complete workstation figure audit were not run. Hashes support tracing, not physical accuracy. This example uses a hypothetical 3% excited-return case.

2026-11-23 update: In a local browser, navigated from M2 to the Chinese window page, visually confirmed the spectrum and 750–850 nm / 1024-pixel description, and switched to the English page. The job catalog remained empty. Download controls, mobile layout, and the full figure audit were not tested.

### Multiple saved windows (2026-11-23)

Repeat `--extra-window <figure-directory>` at startup to add explicit, provenance-checked windows; links show wavelength and pixel count. For the existing example add `--extra-window reports/m2_window_700_900_figure_manifest_20261123_v0.1.0` before `--port 8780`. The 700–900 nm figure reuses saved spectra with no physical forward. Actual HTTP checks covered both windows and the English page, matched the second image bytewise, rejected an unregistered index with 404, and found zero jobs. Two related tests and Ruff passed. Multi-window browser visuals, downloads and full figure audit were not tested.

2026-11-24 update: The multi-window page preserves the entry language, identifies the selected window, and offers figure downloads. In the previous browser session, the English M2 page opened the 700–900 nm window, language switching retained the selection, and the downloaded PNG matched the saved file byte for byte. HTTP responses for all three Chinese figure formats matched their files; browsing created no jobs. Ten related tests passed, and Ruff and formatting checks now pass. Mobile layout and the full figure audit remain unverified.

### Inspect case and instrument conditions (2026-11-24)

Expand “Case and instrument conditions” above the spectrum. Exposure and wavelength medium come from the instrument file registered by the window manifest. Electron temperature, prescribed electron density, and the two escape factors come from the neutral–ion kinetics summary used to construct the wall-return populations. Total nuclei density and the hypothetical excited-state return fraction come from the wall-return request. Population conditions are shown when the lineage identifies one source and both cross-section onset policies have the same kinetic settings. Navigation links append the saved window directory name when the wavelength span and pixel count coincide.

The saved 750–850 nm (1024 pixels) and 700–900 nm (2048 pixels) examples both use air wavelengths, 0.1 s exposure, a 2.5 eV electron temperature, a prescribed electron density of 2×10¹⁶ m⁻³, escape factors of 0.02/0.2, a total nuclei density of 10²⁰ m⁻³, and a hypothetical 3% excited-state wall return. Local HTTP checks verified the conditions, selected item and download links for both windows in both languages, with an empty job catalog. Ten related tests, Ruff and formatting checks passed. Browser visuals and mobile layout were not checked in this round.

See the [2.5 eV holdout comparison](m2_window_holdout_20261124.en.md) for candidate rankings on both custom detector grids.

### Browse saved holdout retrieval (2026-11-28)

Start in PowerShell from the project root.

```powershell
.\Start-ArSpecTwin-M2-Window.ps1 -WithHoldouts
```

Open the local address printed by the launcher. Under “Saved windows,” the default window is 700–900 nm. To view the two saved windows alone, omit `-WithHoldouts`. Use `-Port 0` to let the system assign a port. The launcher creates a fresh session directory under `reports` by default. Use `-SessionDirectory` to choose a new directory. Relative paths are resolved from the project root.

To select your own saved artifacts, run the underlying workflow from the project root.

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.serve_m2_window_platform reports/m2_cli_window_750_850_figure_manifest_20261120_v0.1.0 reports/m2_window_holdout_platform_NEW --port 8780 --extra-window reports/m2_window_700_900_figure_manifest_20261123_v0.1.0 --holdout-results reports/m2_window_local_holdouts_700_900_20261128_v0.1.0 reports/m2_window_local_gap_700_900_20261128_v0.1.0
```

Open “Holdout temperature retrieval” in the 700–900 nm window. The bilingual page identifies the separate synthetic case and its data review status. It shows the 2.25 and 2.75 eV rankings and the pairwise score gap. Expand an aperture set to inspect each wavelength window's contribution. The page shows the group with free electron density and escape factors. The ranking CSV also contains all three other parameter groups. The downloads include three CSVs and both provenance manifests. [Holdout ranking notes](m2_window_local_holdouts_20261128.en.md) · [Aperture contribution notes](m2_window_local_gap_20261128.en.md)

`--holdout-results` takes a ranking directory and its corresponding attribution directory. Startup checks their lineage and requires at least one registered window with identical instrument settings. Only matching windows expose the read-only page. To browse windows alone, use the startup command without this option.

Run the targeted checks in the project root.

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_m2_window_platform.py tests/test_m2_window_plot.py tests/test_cli_window_plot.py -q --tb=short -o cache_dir=.pytest-demo-cache-20261024
```

All 14 targeted tests, Ruff and the format check passed. A live HTTP test covered both windows, both languages, 20 expandable contribution tables and five byte-identical downloads. Unregistered results, writes and cross-origin requests returned 404, 405 and 403, respectively. Startup with only an incompatible window stopped before creating a session. The job list stayed empty and the test port was closed. Headless Chrome failed to start and the app browser timed out. Visual and click checks remain open.

The PowerShell launcher was started from outside the repository with and without `-WithHoldouts`. Checks covered both windows in both languages, the optional ranking CSV, an empty job directory and rejection of an existing session directory. After the Windows `Ctrl+Break` fix, a repeat launch closed the test port and recorded `stopped`. The PowerShell parser, Ruff, the format check and 12 targeted tests from the project root passed.

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_m2_window_platform.py tests/test_m2_platform.py -q --tb=short -o cache_dir=.pytest-demo-cache-20261024
```

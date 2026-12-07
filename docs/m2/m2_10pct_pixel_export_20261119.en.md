# Pixel spectrum export for the 10% return case

[Download the CSV](../../reports/m2_excited_return_10pct_pixels_20261119_v0.1.0/expected_pixels.csv): zero-based pixel index, pixel-center air wavelength in nm, and expected linear counts for zero_onset and clipped_table. It contains 8192 rows, with centers from 650.027466 to 1099.972534 nm. These modeled expectations include dark counts; they are neither random detector readings nor spectral radiance density.

Centers are reconstructed from the saved Te=2.5 eV forward request using the original instrument model's `pixel_centers_m`; counts are read directly from the saved 10% case. Parent sources and output hashes are checked before export. The exporter is specific to this case, not a generic converter. [Provenance manifest](../../reports/m2_excited_return_10pct_pixels_20261119_v0.1.0/manifest.json).

Run from the project root in its environment: `python -B -X utf8 -m workflows.export_m2_10pct_pixels`; output must not exist. Five focused tests passed in 4.75 s and Ruff passed. Independent CSV readback matched all 8192 indices, wavelengths and both count arrays elementwise. No rates, populations or spectra were recomputed; graphical display and experimental accuracy were not checked.

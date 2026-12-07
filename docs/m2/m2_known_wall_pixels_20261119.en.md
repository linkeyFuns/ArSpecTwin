# Pixel export for identified historical wall cases

The earlier exporter inferred compatibility from inherited workflow source entries; these do not establish the direct producer and cannot establish an unknown artifact's wavelength axis. `workflows.export_m2_known_wall_pixels` identifies three examined historical manifest contents by fixed digest, verifies sources, outputs and the instrument request snapshot, and rejects unknown manifests. This historical compatibility method does not establish direct producers for arbitrary artifacts and does not automatically support new runs. The earlier entry and outputs remain for traceability; use them only for examined cases.

From the project root in its environment, run `python -B -X utf8 -m workflows.export_m2_known_wall_pixels reports/m2_excited_return_10pct_20261119_v0.1.0 reports/m2_known_wall_pixels_10pct_20261119_v0.1.1` with a nonexistent output directory. The [CSV](../../reports/m2_known_wall_pixels_10pct_20261119_v0.1.1/expected_pixels.csv) has the same SHA-256 as the previous 10% export. Seven focused tests passed in 5.32 s; Ruff passed. No physical computation was rerun. The preserved v0.1.0 pins the script before a formatting correction.

Future outputs need explicit direct-producer and actual instrument-snapshot records before support can safely be extended. Historical fingerprints are not a general protocol.

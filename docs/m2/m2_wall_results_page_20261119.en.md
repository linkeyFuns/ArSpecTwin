# Read-only wall-return results page

[Open the results page](../../reports/m2_wall_results_page_20261119_v0.1.0/index.html). The page embeds saved hypothetical 3% and 4% cases, with case/policy selectors, an intended top-ten-pixel table and full two-policy CSV download. Pixels are not independent spectral lines; expected counts include dark counts and are not measurements. The page does not submit jobs or run calculations.

Both parent export sources and CSV hashes were checked at generation; independent readback matched all 8192 embedded rows per case, controls and CSV header are present, and Ruff passed. No physical calculation was rerun. Browser security policy rejected opening local `file://` and explicitly prohibited alternative-path circumvention; actual interaction, download, browser rendering and offline opening remain **unverified**. The user may try opening the file locally; static checks are not an interaction test.

Build from the project root in its environment with `python -B -X utf8 -m workflows.build_m2_wall_results_page`; output must not exist. The page is limited to the two saved cases; it does not discover future cases or integrate into the existing job workbench.

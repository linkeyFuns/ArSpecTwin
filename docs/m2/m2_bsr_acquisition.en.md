# BSR raw cross-section acquisition and isolated audit

2026-10-27 · BSR1–3 complete for acquisition/software checks · [中文](m2_bsr_acquisition.zh.md)

The user's explicit research-only consent was applied to the current LXCat terms. The original TXT for process62339 was downloaded and independently parsed. It remains an isolated candidate: compatibility with local atomic energies is unresolved; production inputs were not promoted.

## Acquired data

| Item | Original file / actual finding |
|---|---|
| Database / group | BSR / BSR-500; database2, initial species9049, process62339 |
| Process | `Ar(4s[3/2]1) -> Ar(4p[1/2]0)` |
| Source update | 2016-05-29 13:48:12 |
| Retrieved | 2026-10-27; exact UTC time in retrieval.json |
| File / samples | 11783 bytes / 211 samples |
| Units | eV and m², consistent in COLUMNS and format description |
| Nominal energy loss | 1.772000 eV; the format calls this nominally the threshold |
| Original energy range | 1.771330–288.377 eV; first cross section is zero |
| Local separation | 13.27303810−11.62359272 = 1.64944538 eV |
| Nominal loss minus local separation | 0.12255462 eV |
| First energy minus local separation | 0.12188462 eV |
| Nominal loss minus first energy | 0.000670 eV |

Arrays remain only in the [isolated raw directory](../../data/raw/bsr_candidates_20261027_v0.1.0), covered by the existing `data/raw/*` ignore rule. Reports do not copy table arrays. [retrieval.json](../../data/raw/bsr_candidates_20261027_v0.1.0/retrieval.json) records original SHA256, actual URL, HTTP status, UTC timestamp and rights restrictions.

## State correspondence and unresolved physics

The tentative lower state is local1s4, `ar-i-level-f4ac4537279e`: configuration `3s2.3p5.(2P*<3/2>).4s`, term `2[3/2]*`, J=1. The upper state is local2p5, `ar-i-level-cb6d4c21a2b3`: configuration `3s2.3p5.(2P*<3/2>).4p`, term `2[1/2]`, J=0. Shell/jK/J correspondence was checked. The unprimed label must not be confused with `4p'[1/2]0` of the other parent term. This is not proof of numerical energy compatibility.

The raw file also reports1.772eV, so the discrepancy is not specific to the web page. The export does not explain this discrepancy or provide an explicit local-axis transformation. Rounding, theoretical shifts and labeling errors remain unconfirmed hypotheses.

Although the first sample is slightly below the source nominal loss, it lies0.12188462eV above the local separation. It does not cover the local onset interval; no samples exist above288.377eV in this table either. A zero first sample does not establish zero cross section outside coverage. No axis shift, zero fill, extrapolation, relaxed tolerance, total Maxwellian average, reverse coefficient, CR solve or spectrum was produced.

## Retrieval and rights

The [official entry](https://us.lxcat.net/data/preselect.php?a=1&b=9049&d=2&t=cs) was used to select only62339. Accepting terms returned to the checked process page; resubmitting that choice reached the preparation page. Its actual refresh behavior led to a cache page with a TXT link. PowerShell downloaded the file with default TLS certificate verification, without an account, disabled TLS or CAPTCHA bypass.

[LXCat terms](https://us.lxcat.net/instructions/how_reference.php) require attribution and restrict third-party redistribution and commercial use. Consent covers project research acquisition/use, not physical-input approval under ADR-0007. The exact consent is in [terms-consent.json](../../reports/m2_bsr_acquisition_20261027_v0.1.0/terms-consent.json). Old pending-terms/checkpoint files are historical; current findings are in [acquisition-audit.json](../../reports/m2_bsr_acquisition_20261027_v0.1.0/acquisition-audit.json).

Source citation: BSR database, www.lxcat.net, retrieved October27,2026. The process comment cites O.Zatsarinny, Y.Wang and K.Bartschat, Electron-impact excitation of argon at intermediate energies, Physical Review A89,022706(2014), [DOI](https://doi.org/10.1103/PhysRevA.89.022706). The database additionally requests its2006BSR-code paper and2013method review; full references remain in the local original header. General database validation claims do not establish this entry's local-energy compatibility.

## Actual verification

Commands ran in the project root, using `.venv-engineering-20261023/Scripts/python.exe` with `PYTHONPATH=src`.

| Python arguments | Actual result / scope |
|---|---|
| `-B -X utf8 reports/m2_bsr_acquisition_20261027_v0.1.0/audit.py` | Success: all211 independently extracted rows equal parser output; finite/nonnegative/increasing grid, units, unique target, J/configuration/term and three protected hashes checked; HTML and reversed-grid inputs actually rejected |
| `-B -X utf8 -m pytest tests/test_lxcat_parser.py -q -p no:cacheprovider --basetemp=.pytest-bsr-acquisition-20261027` | 3 passed in1.87s; existing synthetic format/units/mapping/rejection checks, not physical validation of BSR |
| `-m ruff check reports/m2_bsr_acquisition_20261027_v0.1.0/audit.py` | All checks passed |
| `-m ruff format --check reports/m2_bsr_acquisition_20261027_v0.1.0/audit.py` | 1file already formatted |

The [completion checkpoint](../../reports/m2_bsr_acquisition_20261027_v0.1.0/completion-checkpoint.json) binds delivered artifacts. The audit exclusively creates its result; use a new output version for a repeat audit. Self-review found no production-parser, scientific-input, algorithm or quality-gate change and no report copies of arrays. Mypy, full-suite tests, CI and new physics calculations were not run. No commit/push.

Next: reconcile62339's1.772eV loss against the original BSR paper's state ordering/energy definitions and provider metadata before considering an evidence-based energy mapping. Keep the candidate isolated meanwhile. Recommended model: Sol, high reasoning. Acquisition and issue localization are complete; the full missing rate and inversion accuracy have not been improved by this step alone.

# Threshold provenance for 1s4→2p5 and the alternative BSR route

2026-10-27 · S751-1–3 · [中文](m2_751_threshold_sources.zh.md)

The nominal 0.001 eV gap is an exact decimal difference, not floating-point noise. Rounding remains unconfirmed. An explicit alternative BSR citation chain was found, but no new near-threshold cross-section samples were acquired. The public INPTDAT rate table cannot be imported directly as Maxwellian k(Te).

## Original representation

The same NGFSRDW process, `lxcat-277a3e5d5e18d0ce`, was read as strings and checked with Decimal arithmetic. No source or atomic identity changed.

| Quantity | Value |
|---|---:|
| Raw threshold token | `1.649000e+0` |
| Raw first-energy token | `1.650000e+0` |
| Bound atomic energy gap | 1.64944538 eV |
| First sample minus nominal threshold | **0.001000 eV** |
| Atomic gap minus nominal threshold | 0.00044538 eV |
| First sample minus atomic gap | 0.00055462 eV |

The target's `PARAM.` also gives 1.649 eV. Its `UPDATED` field is 2016-06-15 17:39:10 with no timezone specified; retrieval in 2026 is not a 2026 calculation date.

Six decimal places in a formatted token do not establish the original grid precision. Assuming nearest rounding to 0.01 eV gives a bin containing the bound atomic gap; assuming 0.001 or 0.000001 eV does not. These are compatibility tests of unconfirmed hypotheses, not provider declarations or uncertainty intervals. The inspected metadata and paper sections do not establish the rounding rule. [Exact results](../../reports/m2_751_threshold_sources_20261027_v0.1.0/precision.json).

## Source findings

Gangwar et al. describe separate interpolation for rate integration and access through LXCat or author requests. The inspected sections give no export-specific rounding or unique onset prescription. High-energy fits still cannot repair the interval. [Author-posted article](https://www.researchgate.net/publication/292365359_Argon_plasma_modeling_with_detailed_fine-structure_cross_sections).

The official indexed LXCat descriptions identify NGFSRDW and BSR as different sources. Direct pages timed out or were unavailable; no fresh process export was obtained. [Provider descriptions](https://nl.lxcat.net/contributors/).

Stankov et al. Table 2, rows 74/75, assigns 1s4↔2p5 over 1.649–288 eV to reference 43, the BSR work by Zatsarinny, Wang and Bartschat; reference 47 covers higher energies. This is an alternative lead, not an acquired sample grid. [Stankov paper](https://doi.org/10.1088/1361-6595/ac9332) · [BSR original paper](https://journals.aps.org/pra/abstract/10.1103/PhysRevA.89.022706). Both [table page](../../reports/m2_751_threshold_sources_20261027_v0.1.0/stankov-table2-p5.png) and [reference page](../../reports/m2_751_threshold_sources_20261027_v0.1.0/stankov-references-p22.png) were visually inspected. Additional private-communication data cited elsewhere are not automatically public samples acquired here.

The INPTDAT resource describes `node585_Rate_coefficients.csv` as Boltzmann-derived coefficients indexed by mean electron energy. Relabeling or rescaling that axis does not establish the Maxwellian EEDF required here. [Official resource](https://www.inptdat.de/dataset/extended-reaction-kinetics-model-non-thermal-argon-plasmas-and-its-test-against-24). The [dataset](https://www.inptdat.de/dataset/extended-reaction-kinetics-model-non-thermal-argon-plasmas-and-its-test-against-experimental) is marked CC BY 4.0, which does not establish distribution compatibility or override LXCat restrictions. The CSV was not downloaded; indexed official descriptions were available while direct access and one credential-free TLS fetch timed out. [Fetch record](../../reports/m2_751_threshold_sources_20261027_v0.1.0/inptdat-fetch.json). Access failure is not proof that data are absent.

## Minimum acquisition information

Prioritize raw BSR cross sections and verify:

1. Initial 1s4/J1 and final 2p5/J0 configurations and terms, rather than Paschen names alone.
2. Incident-energy reference, theoretical/experimental energy shifts, actual threshold and first sample.
3. Near-threshold values with units and uncertainty/model information. A preaveraged coefficient needs an explicit EEDF and parameter definition.
4. Source version, citation and use rights. Preserve original NGFSRDW files and human-review status.

These are missing-information items, not new project gates. The NGFSRDW route can also request unexported 1.649–1.650 eV samples, rounding rules and physical onset information. No author or platform message was sent.

## Artifacts and checks

- [Sources](../../reports/m2_751_threshold_sources_20261027_v0.1.0/sources.json): six records distinguishing original text, official indexing and failed requests.
- [Precision](../../reports/m2_751_threshold_sources_20261027_v0.1.0/precision.json): exact tokens/differences, three unconfirmed rounding hypotheses and unknown total rate.
- [Audit](../../reports/m2_751_threshold_sources_20261027_v0.1.0/audit.json): 13 direct file bindings, carrying earlier verified evidence without replaying all 354 sources.
- [Script](../../reports/m2_751_threshold_sources_20261027_v0.1.0/audit.py): focused report-only audit refusing overwrite.
- [Independent checks](../../reports/m2_751_threshold_sources_20261027_v0.1.0/verification.json): Fraction arithmetic, hashes and source-field checks.

From the project root, interpreter `.venv-engineering-20261023/Scripts/python.exe -B -X utf8`, with root `PYTHONPATH`, ran the following arguments:

```powershell
-m ruff check reports/m2_751_threshold_sources_20261027_v0.1.0/audit.py
-m ruff format --check reports/m2_751_threshold_sources_20261027_v0.1.0/audit.py
reports/m2_751_threshold_sources_20261027_v0.1.0/audit.py
```

Ruff/format and the actual audit passed. Independent rational arithmetic checks the three differences; two original table/reference pages were inspected. This increment adds report code and evidence only. No pytest/mypy, physical averaging, CR, forward simulation or CI ran. No production changes, new gates or commit/push.

Rounding is now explicitly unconfirmed and an alternative BSR route has a precise transition locator. New raw samples remain unacquired; the current threshold gap and total coefficient stay unknown. Next prioritize isolated BSR raw-data acquisition/state mapping before rate or CR comparisons. Recommended model: Sol high reasoning.

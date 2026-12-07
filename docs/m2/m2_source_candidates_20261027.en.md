# Ar I: source verification for seven physical-input gaps

2026-10-27 · SRC1–SRC3 · [中文](m2_source_candidates_20261027.zh.md)

This package maps six excluded stepwise pairs and one radiative candidate to identifiable sources. One secondary-table radiative value was obtained; no usable near-threshold cross-section array was acquired. Atomic snapshots, collision inputs, production switches and frozen spectra were not changed. Machine consistency checks do not constitute scientific approval.

## Findings and item-level disposition

| Pair | Existing status | Nominal threshold / first sample, eV | Source and disposition |
|---|---|---:|---|
| `1s3→2p9`, feeds the 811 nm upper state | Absent from the four bound exports | Unknown / unknown; atomic gap 1.35255532 | Boffard1999 provides qualitative weak-channel evidence; no exact zero or numerical rate bound |
| `1s4→2p5`, feeds the 751 nm upper state | Unsupported threshold interval | 1.649 / 1.650 | Gangwar2012 Table II fit is for electron energies ≥50 eV; no threshold fill |
| `1s4→2p4` | Unsupported threshold interval | 1.659 / 1.660 | Same limitation |
| `1s2→2p10` | Unsupported threshold interval | 1.079 / 1.100 | Same limitation; a short interval does not justify admission |
| `1s3→2p6` | Unsupported threshold interval | 1.449 / 1.450 | Dasgupta2000 alternative-source lead; correction text and arrays not obtained |
| `1s3→2p4` | Unsupported threshold interval | 1.559 / 1.560 | Same limitation |
| `2p5→1s2`, loss from the 751 nm upper state | No matching selected snapshot branch | Not applicable | Stankov2022 Table 3, row 377: candidate A=1000 s⁻¹; primary numeric entry and uncertainty unverified |

Export thresholds, first samples and atomic gaps remain separate fields. Their differences are not uncertainty estimates. Five existing tables have higher-energy samples; only one pair is absent from these local exports. This is not evidence of absence from all databases or of a physically zero process.

## Evidence and limits

The three resonance-pair fits in Gangwar et al. use atomic units and electron energies ≥50 eV; they cannot repair these threshold gaps. No coefficients, reconstructed arrays or new Maxwellian averages were imported. [Original article](https://doi.org/10.1063/1.3693043).

Boffard et al.'s publisher-indexed Fig. 6 discussion supports a very weak `1s3→2p9` channel under their experiment. Direct full text returned 401; the complete energy grid and error bars were not obtained. [Original article](https://journals.aps.org/pra/abstract/10.1103/PhysRevA.59.2749).

Dasgupta et al. is an alternative metastable-excitation source. Its 2002 erratum record was found, but the correction text was not obtained; no numeric adoption is justified yet. [Original article](https://journals.aps.org/pra/abstract/10.1103/PhysRevA.61.012703) · [Erratum](https://journals.aps.org/pra/abstract/10.1103/PhysRevA.65.039905).

The downloaded Stankov paper was visually checked: Table 3 row 377 gives `2p5→1s2 = 1.00×10³ s⁻¹`, citing reference 67, Wiese et al. (1989). The table caption specifies radiation rates in s⁻¹. This is verified secondary tabulation, not verification of the primary numeric entry. [Stankov paper](https://doi.org/10.1088/1361-6595/ac9332) · [Wiese paper](https://journals.aps.org/pra/abstract/10.1103/PhysRevA.39.2461).

The original Wiese abstract was read; its institutional PDF route returned 403. The candidate's original uncertainty and provenance category remain unknown. No wavelength was adopted. The model A remains null, separate from `candidate_A_s=1000`. This candidate cannot explain any already saved spectrum, because it was never included in those calculations.

PDF locations, including the repository cover: units caption on PDF p.8/article p.7; row 377 on PDF p.10/article p.9; reference 67 on PDF p.23/article p.22. An initial p.9 render was the wrong target page and is retained but unused as candidate evidence. Terminal GBK output initially failed on a reference character; explicit UTF-8 recovered text inspection without changing the PDF. [Table image](../../reports/m2_source_candidates_20261027_v0.1.0/stankov-table3-p10.png) · [Reference image](../../reports/m2_source_candidates_20261027_v0.1.0/stankov-references-p23.png).

## Deliverables and boundaries

| Artifact | Purpose |
|---|---|
| [candidates.json](../../reports/m2_source_candidates_20261027_v0.1.0/candidates.json) | Seven entries with complete state IDs/configuration/term/J/energy, original gaps, source IDs and explicit unknowns |
| [sources.json](../../reports/m2_source_candidates_20261027_v0.1.0/sources.json) | Eight source records, locations, energy domains, access, rights and unverified fields |
| [packet.json](../../reports/m2_source_candidates_20261027_v0.1.0/packet.json) | Sixteen file bindings and candidate-output hash; unapproved/unpromoted status |
| [build.py](../../reports/m2_source_candidates_20261027_v0.1.0/build.py) / [verify.py](../../reports/m2_source_candidates_20261027_v0.1.0/verify.py) | Focused builder and independent checker; saved packet overwrite refused |
| [verification.json](../../reports/m2_source_candidates_20261027_v0.1.0/verification.json) | Actual structural, raw-label and hash results |

The NGFSRDW manifest remains unreviewed, redistribution and commercial-use flags remain false, and its arrays were not copied. The Stankov paper retains attribution under repository-marked CC BY 4.0; this does not override LXCat restrictions. All approvals remain false under [ADR-0007](../decisions/ADR-0007-physical-input-human-review-boundary.md); no reviewed production switch was enabled.

A fresh NIST 850–865 nm CGI request returned 500, and a direct form request returned 403. Scite required a subscription/trial. These failures produced no scientific data and establish no line absence. The old snapshot remains the bound coverage reference.

## Verification and overall progress

Commands, from the project root:

```powershell
$env:PYTHONPATH = (Get-Location).Path
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 reports/m2_source_candidates_20261027_v0.1.0/build.py
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m ruff check reports/m2_source_candidates_20261027_v0.1.0/build.py reports/m2_source_candidates_20261027_v0.1.0/verify.py
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m ruff format --check reports/m2_source_candidates_20261027_v0.1.0/build.py reports/m2_source_candidates_20261027_v0.1.0/verify.py
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 reports/m2_source_candidates_20261027_v0.1.0/verify.py
```

The builder checks all 39 mapped pairs with the existing parser; the independent verifier reads raw process headers directly, checks six excluded pairs and the radiative candidate, all 16 file hashes, seven unchanged physical source files and unknown-value boundaries. Actual results are in the JSON. Initial Ruff findings were two long lines; fixed without changing rules. Document links and the two target PDF images were checked separately.

The broader platform already supports forward simulation, continuous-temperature synthetic comparisons, parameter profiles, mechanism accounting, 4s-mixing interventions and saved-result browsing. This increment adds traceable source dispositions: **seven recorded candidates, one secondary numeric value, zero production promotions**. The network remains 34/40 admitted stepwise pairs and 29 selected optical branches. Software execution does not establish physical completeness or parameter identifiability.

No new averaging, CR, forward simulation, fitting, full suite, mypy or CI was run. No production code, quality gate, experimental-accuracy claim, commit or push was added.

Next proposal: an isolated research-copy sensitivity comparison for the weak 751 nm upper-state branch, explicitly conditional on the secondary-table A candidate. Compare population loss and 751 intensity before deciding whether further primary-table retrieval is worthwhile; this would not approve an A value. It has not been implemented or computed. Threshold-data acquisition still prioritizes `1s4→2p5`; retain the weak-channel evidence for `1s3→2p9` without filling zero. Recommended model: Sol, high reasoning.

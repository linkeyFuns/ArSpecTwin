# Closing the bounded 1s4-to-2p5 compatibility check

2026-10-28 · C7511–3 · [中文](m2_751_compatibility.zh.md)

## Decision

The provider overview, original Stankov methods and INPTDAT route did not yield new compatible onset samples or an explicit energy transformation. Both raw candidates remain isolated. The existing 34-channel baseline is unchanged. This public-source check is complete; repeat it only when new evidence appears, and do not make it a prerequisite for further platform development.

| Candidate | Available evidence | Unresolved obstacle | Material that could resolve it |
|---|---|---|---|
| NGFSRDW | 31 samples, 1.650–1000 eV; existing covered-interval integral | First point exceeds nominal loss by 0.001 eV and local separation by 0.00055462 eV | Original onset samples/energy definitions or documented provider treatment; review any new onset model first |
| BSR 62339 | 211 samples, 1.771330–288.377 eV; displayed source-energy closure | Loss exceeds local separation by 0.12255462 eV; first point by 0.12188462 eV; no confirmed transformation | Explicit state/energy history, consistent original axis/data or documented transformation |
| INPTDAT 585 | Indexed resource description and paper availability statement | CSV and complete inventory unacquired; indexed rates use Boltzmann/mean-energy variables | Actual channel cross sections and preprocessing; relabeling the rate axis cannot produce Maxwellian k(Te) |

These are findings under existing constraints, not a new validator, tolerance, quality gate or scientific approval. Total candidate rates remain null. No new averaging, CR, spectra or fitting.

## New source evidence and access limits

The contributor-authored [LXCat overview](https://nl.lxcat.net/notes/index.php?download=lxcat_team24), DOI [10.1002/ppap.201600098](https://doi.org/10.1002/ppap.201600098), was actually downloaded as a 17-page Early View PDF. Section 4.4 on PDF page 8 notes that some excited-state BSR data are not publicly uploaded. Section 4.16 on PDF page 11 warns of NGFSRDW near-threshold accuracy limitations. Neither inspected section establishes a channel-specific rounding, onset-fill or axis transformation rule. General cautions are not numerical uncertainty bounds or permission to relax the existing rejection.

The [original PDF](../../reports/m2_751_compatibility_20261028_v0.1.0/lxcat-platform-paper.pdf) is preserved, with header/page/section checks through pypdf and a recorded SHA256. No visual-review claim is made. Its Creative Commons Attribution statement does not change cross-section redistribution rights.

The saved Stankov paper's method/availability passages were inspected on PDF pages 4, 7 and 22. They describe multiterm Boltzmann averaging, high-energy treatments and the repository DOI, but did not establish this channel's local-energy transformation in those passages. This does not prove that such information exists nowhere. [Original paper](https://doi.org/10.1088/1361-6595/ac9332).

Two direct INPTDAT web routes timed out; PowerShell/default-TLS retrieval also failed. The official indexed [rate-resource description](https://www.inptdat.de/dataset/extended-reaction-kinetics-model-non-thermal-argon-plasmas-and-its-test-against-24) still establishes the distribution variable. Full inventory, CSV and any raw cross-section resources remain unverified. Do not claim that the repository contains only rates or no cross sections. Actual failure is recorded in inptdat-access.json; no TLS bypass or repeated old-table download.

## Precise questions prepared, not sent

No provider or author message was sent, and no raw arrays are attached.

For NGFSRDW, identify process `lxcat-277a3e5d5e18d0ce`, updated 2016-06-15, 1s4 to 2p5:

1. What original levels/grid produced the 1.649 eV loss and 1.650 eV first sample? Was rounding or point removal applied?
2. Can original samples between physical onset and the first exported point, with their calculation method, be provided rather than additional display digits alone?
3. If that interval was not calculated, is there a published channel-specific onset prescription and applicability statement?

For BSR, identify 62339 and ground entries 62274/62282:

1. How were the displayed 11.624/13.396 eV energies produced relative to the paper's theory column? Was the first energy column already threshold-adjusted?
2. Is a consistent original grid or documented transformation available, including which physical quantity the transformation preserves?
3. What explains the 1.771330 eV first sample versus the 1.772 eV nominal loss? Is there a channel revision/history?

For the Stankov data authors, identify Table 2 entries 74/75 and request the actual cross sections and preprocessing used, distinguishing the public LXCat original from other sources. The mean-energy rate table alone is not the requested cross section.

## Deliverables and actual checks

[candidate-intake.json](../../reports/m2_751_compatibility_20261028_v0.1.0/candidate-intake.json) stores two raw identities, sample counts, three exact differences per source, unapproved flags and specific hold reasons. No arrays are copied. Sixteen input bindings cover original physics, the original plan/todo, existing rejection code and the new overview.

The report build ran in the project root using `.venv-engineering-20261023/Scripts/python.exe`, `PYTHONPATH=src`; it produced two candidate holds and 16 bindings. Ruff/format passed. Independent Fraction arithmetic checked six differences, 16 hashes and null-rate/no-promotion states; see [verification.json](../../reports/m2_751_compatibility_20261028_v0.1.0/verification.json). PDF inspection used bundled Codex Python without modifying project dependencies.

Product source was unchanged; pytest, mypy, full suite and CI were not rerun. No new physical calculation, gate change, approval or commit/push. Original plan/todo and frozen artifacts were preserved.

## Next software slice

Inspect the current simulation contract, then connect the saved direct 2.25/2.5/2.75 eV forward results to the existing platform's saved-simulation entry, exposing parameters, spectra and provenance. Reuse current data/readers/rejection behavior; do not build another platform or recompute physics. This page change is not implemented in the present slice.

Keep candidate questions separate until new evidence arrives. Any new energy/onset model or quality-gate change needs a concrete proposal before confirmation. Recommended model: Sol with high reasoning for boundaries/regression; Luna for bounded bilingual wording.

# ArSpecTwin scientific figure standard v2

2026-10-30 · [中文](scientific_figure_style_20261030.zh.md)

This standard was fixed before redrawing. It replaces the earlier notation-only convention for new and revised project figures while preserving historical figures. It is a project style, not a universal journal standard or a change to scientific/statistical gates.

## Scope: earlier reports and all subsequent displayed figures

The standard applies to in-chat reports, architecture/progress diagrams, stage summaries, meeting/PowerPoint graphics, manual illustrations, scientific plots and exported raster/vector artwork, irrespective of channel or drawing tool. Previously reported figures are also within revision scope: check them against the current standard and save revised editions before reusing, displaying or delivering them. Unrevised historical figures must not be recommended as compliant deliverables. Preserve their original files and records; recording the rule does not mean every historical figure has already been redrawn.

Read this standard before drawing. Before delivery, inspect actual fonts, scripts, units, final-size lettering and overall readability. Automated checks do not replace visual judgment. Reflow figures for their actual slide/chat display size while retaining the same notation and visual semantics.

## 1. Official basis and selection

| Source | Verified guidance | Project use |
|---|---|---|
| [IOP figure guidance](https://publishingsupport.iopscience.iop.org/questions/figures-journal-articles/) | Aim for 8–12 pt at final size; typical widths85/150mm; standard fonts; captions outside artwork; redundant line/symbol encoding | Primary physical-science sizing reference:150mm and9pt labels; reflow instead of shrinking below that scale |
| [Nature official figure guide](https://research-figure-guide.nature.com/figures/preparing-figures-our-specifications/) | Arial/Helvetica preferred;5–7pt ordinary figure text,8pt bold upright panel letters; editable text and restrained decoration | Adopt simplicity and editability; do not combine its smaller typography with IOP as one universal requirement |
| [NIST SI guide Chapter10](https://www.nist.gov/pml/special-publication-811/nist-guide-si-chapter-10-more-printing-and-using-symbols-and-numbers) | Italic quantities; upright units/numbers; scripts depend on meaning: descriptive upright, variables/running indices italic | Separate semantic roles for quantities, labels, indices and units |

These pages were read. The separate Nature final-submission endpoint failed to redirect; the accessible official guide was used. The older IUPAC page returned403; a full reading is not claimed. Sources support only the adjacent guidance.

## 2. Fixed project style

- Default width150mm; choose height to fit the content without excessive whitespace. Shrinking a150mm figure to85mm changes actual type size and requires reflow.
- Arial for English labels, Microsoft YaHei for Chinese, and Times New Roman for mathematics. Use real italic/upright styles rather than accidental fallback. These are deliberate roles, not random mixed fonts.
- Ordinary labels9pt, secondary notes8pt, standalone mathematics10pt, mathematical scripts7pt. The70% script ratio is a project choice; no consulted authority requires one universal ratio. Scripts must actually be smaller, not just vertically displaced.
- Near-black text on white. Blue/orange encode processes or directions; secondary paths also differ by dashing. No large coloured headings, shadows, gradients or decorative icons.
- Typical line widths0.65–0.8pt. Short labels inside artwork; explanations, conditions, source statements and figure numbers outside.
- Select process, energy-level, equation-chain or geometric diagrams for the actual relationship. Consistency does not require identical vertical boxes.
- Paper and presentation figures share notation and visual semantics. Enlarge or reflow for projection rather than making slide labels artificially small.

Machine-readable complete style: [profile.json](assets/academic_figure_style_20261030/profile.json). The old global profile is unchanged; new project figures explicitly select v2.

## 3. Physical notation

| Object | Semantic typesetting | Meaning |
|---|---|---|
| Electron temperature/density | $T_{\mathrm e}$, $n_{\mathrm e}$ | Italic quantities, small upright descriptive e |
| Coefficients/frequencies | $k_{ij}$, $r_{ij}$ | Small italic running indices |
| Escape factor | $\beta_{\mathrm{1s4}}$ | Quantity β with upright state label |
| Units | $\mathrm{m^3\,s^{-1}}$, $\mathrm{W\,m^{-2}\,sr^{-1}}$ | Upright units and small real exponents; spaced factors |
| Scientific notation | $2\times10^{16}\ \mathrm{m^{-3}}$ | Upright numbers; multiplication sign; space before units |
| Operators | $\exp$, $\ln$, $\mathrm d$ | Upright operators/differential, italic variables |
| Elements | Ar I, Ar II | Upright labels |
| Matrices/vectors | Explicit convention from the text | Consistent and defined rather than inferred from weight |

Markdown math is source notation; delivered figures display actual typeset glyphs. No underscore fields, programming powers, raw LaTeX or long internal IDs appear in display labels. Code-navigation tables may retain exact identifiers.

## 4. Problems in the earlier figures

The previous baseline shift moved scripts without reducing the inherited15-unit size. A shared upright text role also failed to distinguish quantities from units. Large blue headings, repeated borders and long vertical layouts made the result resemble technical process documentation.

Collision-free geometry and live text therefore did not establish correct mathematical typography or good design. The numerical science is not invalidated by this finding, but the earlier figures are no longer the recommended edition.

## 5. Drawing and checking order

1. Define objects, relationships, diagram type and one main message before drawing.
2. Load the complete v2 profile and final size.
3. Inspect the unit-chain and energy-level examples first, then complete eight figures per language with consistent semantics and appropriate diagram types.
4. Check SVG roles, actual PDF font sizes/embedding and script ratio. Keep text editable.
5. Run existing PDF text/collision audits without changing their thresholds. Retain raw and baseline-split reports; visually inspect whole figures and scripts.
6. Deliver SVG/PDF and300dpi PNG with concise captions. This preview resolution does not certify every journal's artwork requirements.

The older guard permits only two body sizes and cannot express the new script roles. It is retained unchanged. A project figure preflight checks all explicit v2 roles; scientific tests and quality gates remain unchanged. See the [delivery record](assets/academic_figure_style_20261030/delivery.json) for actual scope and warnings.

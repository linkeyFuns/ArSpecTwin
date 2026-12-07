# OPEN-ADAS ACD/SCD personal offline review

2026-11-03 · [中文](openadas_personal_review_20261103.zh.md)

The user explicitly authorized personal research download/offline review in this chat. Raw tables,decoder and numerical outputs remain in Git-ignored local directories. This note records sources,method and limits without reproducing tables or integrating data into the platform/distribution.

## Scope and sources

[OPEN-ADAS terms](https://open.adas.ac.uk/terms-and-conditions) restrict downloaded files to personal use; website/database/code distribution or scientific-system incorporation requires applicable written permission. Personal-review approval is not platform-integration permission. No external inquiries,publication or website changes occurred.

Files are[acd89_ar.dat](https://open.adas.ac.uk/element/detail/adf11/acd89/acd89_ar.dat) and[scd89_ar.dat](https://open.adas.ac.uk/element/detail/adf11/scd89/scd89_ar.dat),232661 bytes each. Headers identify ARGON,ABELS-VAN MAANEN1985,ADF11;block dates are02.07.98. The89 filename does not establish one calculation/review year for all data. Hashes/download paths are in the local[acquisition receipt](../../data/raw/openadas_personal_20261103_v0.1.0/acquisition.json).

The web reader could not handle `data/adf11`;after user authorization,ordinary HTTP downloads were read locally and hashed. No access control was bypassed.

## Structure,units and blocks

Each table has nuclear charge18,18Z1 blocks,26densities and48temperatures. All inspectedIPRT/IGRD values are1;nontrivial metastable layouts are not silently flattened. FirstSCD connectsAr⁰→Ar⁺,matchingACD connectsAr⁺→Ar⁰;subsequent blocks connect neighboring charges up toAr¹⁸⁺.

The[official format specification](https://open.adas.ac.uk/man/appxa-11.pdf) gives log₁₀density(cm⁻³),log₁₀temperature(eV),temperature-outer/density-inner storage. ACD/SCD units cm³/s are established by[official ADAS course documentation](https://www.adas.ac.uk/adaseu_site/2013course/adas-eu13_demonstration_plasma_impurity.pdf). These raw files have no separate coefficient-unit footer string;none is claimed.

SI conversions are density×10⁶ and coefficient×10⁻⁶. Bilinear interpolation uses log₁₀density/temperature/coefficient with no extrapolation. This is an explicit offline choice,not a full reproduction of ADAS interpolation software.

## Charge-stage comparison

At prescribed electrons,matchedACD/SCD determine neighboring ionization/recombination. Compare the first-pair analytic fractions with all18pairs/19stages:

$$\frac{f_{q+1}}{f_q}=\frac{S_q}{A_{q+1}},\qquad\sum_{q=0}^{18}f_q=1.$$

Log-weight recursion avoids product underflow;every adjacent event balance nₑS_qf_q=nₑA_{q+1}f_{q+1} is checked. Explicitnₑ cancels in the ratio but the effective coefficients remain density-dependent.

Tₑ=1,2,2.5,3,4,5eV andnₑ=10¹⁶,2×10¹⁶m⁻³ give12conditions. Higher charges are appreciable in part of this range,so the first-pair truncation is not adopted as complete closure. Numerical values remain in personal offline[Chinese](../../data/processed/openadas_personal_20261103_v0.1.0/results.zh.md),[English](../../data/processed/openadas_personal_20261103_v0.1.0/results.en.md) and[JSON](../../data/processed/openadas_personal_20261103_v0.1.0/results.json) outputs.

This is prescribed-electron effective charge equilibrium without spatial transport or wall losses,not4s/4p populations,a full discharge steady state or experimental ionization degree. Total gas density and self-consistent charge closure are absent;noOES spectrum is generated. Arbitrary allocation ofACD to the15-state network would require a separate elimination/cascade/double-counting review.[ADF11 definition](https://open.adas.ac.uk/adf11)

## Checks and records

The private script is `data/processed/openadas_personal_20261103_v0.1.0/analyze.py`,executed with the existing isolated interpreter. It and the data are outside production source/workflows,web content,managed manifests and distribution resources.

Checks cover a synthetic log plane,orientation,SI conversion,out-of-range rejection,duplicate/missing blocks and nontrivial metastable-layout rejection;44928original grid-node round-trips and12conditions' normalization/neighbor balances pass. ScriptRuff/format pass. No projectpytest or repeated checks of unchanged production kernels,CI/web/installed-wheel/cross-platform,spectral or experimental validation.

Git confirms bothrawfiles,script andresultJSON are ignored. Existing research history/production source are preserved,no new gates,commit/push or integration-permission claim.

Next prioritize wall-transport/recycling inputs independent of restricted tables,with explicit geometry,ion flux and recycling fraction;state-resolved volumetric-recombination gaps remain. ADAS platform integration still requires applicable written permission beyond personal review. Recommended model:Sol with high reasoning.

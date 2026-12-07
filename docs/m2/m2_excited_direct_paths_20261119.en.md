# Direct modeled processes for three prominent lines

Using the [line comparison](m2_excited_line_analysis_20261119.en.md) and [process ledger](m2_excited_balance_20261119.en.md), the three largest absolute line-radiance changes in each policy correspond to distinct upper levels, but all three radiative transitions end at the hypothetical return target `ar-i-level-6d4b0125ffa8` (Ar I 4s 2[3/2]*, J=2). Each upper level has a stepwise electron-excitation process from that state.

| Air wavelength / nm | Upper ID suffix | Change in stepwise excitation, zero / clipped (m⁻³ s⁻¹) | Relative line-radiance change, zero / clipped |
|---:|---|---:|---:|
| 811.5311 | 3f8779a39e95 | +9.97886e17 / +7.17202e17 | +5.393% / +4.596% |
| 912.2967 | bf86116793fc | +4.23536e17 / +3.03849e17 | +4.473% / +3.730% |
| 763.5106 | 295e2b16bff3 | +3.38509e17 / +2.43145e17 | +4.164% / +3.419% |

The direct modeled sequence is return-target state → stepwise electron excitation → emitting upper level → radiative decay back to the target. Other processes also affect these levels. Entries are differences in individual fluxes between two steady states, not causal contributions established by independent intervention. The 5% return and model parameters are hypothetical; line ranking is not a decomposition of pixel error.

This comparison only reads existing outputs. Both CSV SHA-256 hashes and six joins between transition endpoints and excitation processes were checked. No rates, populations, spectra or automated tests were run in this step.

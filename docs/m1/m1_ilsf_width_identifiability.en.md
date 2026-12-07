# M1 intrinsic-width and ILSF-width identifiability audit

In the preceding noiseless comparison, all six nominal fits reached a bound when the true Gaussian ILSF FWHM was 0.09 or 0.11 nm but inversion fixed it at 0.10 nm. This audit explains those results and establishes a prerequisite for any later joint-width fit.

## Structural limit of the present model

The current fast line operator uses a **wavelength-constant intrinsic Gaussian standard deviation** `σ_int`, a **wavelength-constant Gaussian ILSF**, and linear pixel integration. Gaussian convolution makes every line profile depend on only

`σ_comb² = σ_int² + [FWHM_ILSF / (2√(2 ln 2))]²`.

Thus, within this restricted line model, the same line profiles identify the combined width `σ_comb`, not the two widths independently. Freeing both parameters creates a curve of equivalent predicted spectra. A numerical test using the project's instrument operator confirms that exchanging the widths while preserving `σ_comb` leaves pixel counts equal within an absolute tolerance of `1×10⁻⁸ counts`. This is a statement about the **current model structure**, not a claim for wavelength-dependent intrinsic widths, non-Gaussian or wavelength-dependent ILSFs, or independent calibration information.

## Why the preceding fits hit bounds

The true combined width is mapped to the intrinsic width that would be required under nominal ILSF FWHM 0.10 nm, then compared with the existing intrinsic-width fit limits of `15–25 pm`:

| True ILSF | Scenario | Intrinsic σ required under nominal ILSF | Analytic classification |
| --- | --- | ---: | --- |
| 0.09 nm | Reference | 7.57 pm | Below lower bound |
| 0.09 nm | Joint −10% | No real solution | Nominal instrumental width already exceeds combined width |
| 0.09 nm | Joint +10% | 11.89 pm | Below lower bound |
| 0.11 nm | Reference | 27.91 pm | Above upper bound |
| 0.11 nm | Joint −10% | 26.51 pm | Above upper bound |
| 0.11 nm | Joint +10% | 29.37 pm | Above upper bound |

All six analytic classifications predict a boundary-limited fixed-width inversion and agree with the six saved numerical fit statuses. The equivalent width follows from the Gaussian line-convolution identity alone. The full inverse also includes source continuum, finite fit windows, and count weights, so 6/6 agreement explains these saved simulations rather than proving a universal boundary outcome.

## Software artifact and next step

```powershell
.venv\Scripts\arspec simulate audit-m1-ilsf-width-identifiability <systematic-mismatch-artifact-dir> <new-output-dir>
.venv\Scripts\arspec simulate validate-m1-ilsf-width-identifiability <output-dir>
```

`reports/pre_experiment_ar_i_m1_ilsf_width_identifiability_v0.1.0/m1-ilsf-width-identifiability.manifest.json` records SI widths, analytic and observed states, and input SHA-256 hashes. Validation replays the preceding systematic-mismatch artifact before rebuilding this audit; it does not treat a boundary solution as a reliable width measurement.

The next step should not be an unconstrained two-width fit. First define an interface for an independent ILSF constraint (for example, a later real calibration width and uncertainty), or explicitly introduce a physical extension that breaks the structural degeneracy. Without such a constraint, the interface should report “not independently identifiable” rather than return two apparently precise widths. No calibration value or prior width has been invented here.

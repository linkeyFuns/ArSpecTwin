# Do background-region pixels improve six-parameter recovery?

## Purpose and scope

This step reuses all nine spectra from the preceding study to test whether pixels away from modeled lines reduce compensation among response tilt, continuum slope and excitation temperature. Spectra and noise are not regenerated, and baseline line-window fits are not rerun.

The observed result is limited: temperature errors change slightly, both temperature-bound hits remain, and median background-slope error increases. More pixels cannot be equated with improved identifiability. Excitation temperature is not electron temperature.

## Selection method

Geometry is fixed before fitting. Each candidate's entire wavelength interval must lie in 650–950 nm, outside a ±2 nm exclusion band around every modeled line, outside the original line windows, and away from known bad pixels and protected detector edges. Select 512 uniformly spaced ranks from eligible ordered pixel indices. Insufficient candidates raise an error rather than silently reducing the count.

The selector takes only pixel edges, modeled line positions and geometric settings. It uses no observed counts, noise levels, residuals or truth parameters. “Background” excludes the current model's 12 lines, not all possible real Ar, impurity or continuum features.

The original 292 line-window pixels are retained, producing 804 fit pixels. Both arms use the same six-parameter physics, three starts, parameter bounds and observed-count shot/read/ADC diagonal weights. Parameters are excitation temperature, upper-state column density, intrinsic Gaussian sigma, continuum amplitude, response tilt and continuum slope. The first four are log-encoded; the last two remain signed.

Physical provenance and applicability match the [preceding study](m1_joint_response_background.en.md). The existing NIST ASD 5.12 atomic snapshot remains bound; no new atomic, calibration or experimental data are introduced.

## Executed comparison

Each of three truths retains one noise-off and two noisy spectra. Nine baseline joint fits are read from the source-bound artifact. Only nine expanded-window fits are new, retaining all 27 multistart attempts. The disabled switch reuses the baseline without optimization; this ablation was executed and produced zero new attempts.

The table includes all six noisy pairs, including boundary estimates. Both arms have an estimate in all six pairs; poor outcomes are not removed.

| Metric | Line windows (292 pixels) | Added background (804 pixels) |
| --- | ---: | ---: |
| Interior convergence | 4/6 | 4/6 |
| Temperature upper-bound hits | 2/6 | 2/6 |
| Median absolute excitation-temperature relative error | 11.48% | 11.26% |
| Median absolute response-fraction error | 0.05460 | 0.05435 |
| Median absolute background-fraction error | 0.02328 | 0.03537 |

All three noise-off expanded fits remain close to truth; intrinsic-width error retains approximately 0.13% finite CPU-grid versus analytic-line mismatch. No general improvement follows from the noisy temperature changes: both boundary samples retain +20.00% error; another negative-response sample changes from +12.80% to +12.41%. Background error falls for some spectra and rises for others, as retained in the paired figure.

Total chi-square is not compared as an improvement metric across unequal pixel sets. The artifact separately saves the expanded estimate's chi-square on original line pixels and added background pixels; their sum is its fitting objective. Truth-error comparisons describe this small simulated design, not population accuracy or independent test-set performance.

## Implementation and checks

`infer/m1_background_pixels.py` implements selection, saved-spectrum reuse, fitting, summaries and bilingual artifacts. The affine Gaussian line operator accepts optional pixel indices and evaluates their actual integration boundaries, without modifying equations or dropping line tails. Continuum uses the corresponding pixels of the previous CPU four-corner basis, preserving the response×background interaction.

At all three truths, subset predictions equal the full prediction slice (maximum difference 0 counts). Relative L2 versus saved fine-grid CPU is at most approximately `1.40e-4`, below `1e-3`. Active-pixel maximum relative difference is approximately `8.68e-4`, below `7e-3`. These checks cover the three truth points, not the entire fitting domain.

Tests cover whole-pixel geometry exclusions, insufficient candidates, the disabled switch, subset/full-slice equality, failed-pair retention, artifact round trips, semantic tampering and CLI missing inputs. Validation reconstructs geometry and predictions and checks hashes, reused observations, optimization attempts, statuses, errors and chi-square. It does not rerun optimizers.

## Commands and artifacts

```powershell
.venv\Scripts\arspec simulate fit-m1-background-pixels <new-output-dir> configs/simulate/ar_i_m1_background_pixels_v0.1.0.yaml
.venv\Scripts\arspec simulate validate-m1-background-pixels <output-dir>
# Disabled switch: reuse estimates without optimization
.venv\Scripts\arspec simulate fit-m1-background-pixels <new-ablation-dir> configs/simulate/ar_i_m1_background_pixels_off_v0.1.0.yaml
```

Executed artifacts:

- `reports/pre_experiment_ar_i_m1_background_pixels_v0.1.0/`: 804-pixel fit and paired figure.
- `reports/pre_experiment_ar_i_m1_background_pixels_off_v0.1.0/`: disabled switch, 292 pixels, zero new attempts.

Each contains separate Chinese/English summaries, paired figure, NPZ and source-bound JSON. NPZ retains complete saved observations/weights, three masks and expanded predictions. JSON binds original fit-artifact hashes and retains baseline rows, new attempts and CPU comparisons. Existing artifacts are not overwritten.

## Project position and next step

Forward spectra, generic instrument, noise sampling, mismatch analysis, joint recovery and pixel-selection ablation are connected. This step establishes a specific limitation: expanding the current background window did not remove noisy parameter compensation.

Next, introduce a configurable independent-response prior interface and compare no, weak and stronger priors on the same spectra. Prior centers and widths must explicitly remain simulation assumptions, with effects on temperature and continuum slope reported. Later real calibration can replace those inputs through the same interface; simulated priors must not masquerade as measured calibration.

This interface is now implemented; see [simulated-response-prior ablation](m1_response_prior.en.md). Both priors remove this batch's temperature-bound hits, but a stronger wrong flat-response constraint biases noise-off nonflat cases. Next is a unified simulation-demo entry.

# M1 noiseless systematic-model mismatch

This experiment asks a limited question: under the existing synthetic Ar I scenarios and the assumed 8192-pixel generic OES model, what happens if the inverse model fixes either the source-continuum slope or the instrument line-spread-function (ILSF) width incorrectly? It is neither an experimental bias assessment nor a tolerance specification for a real instrument.

## Paired design

- Nominal model: 200–1100 nm, 8192 pixels, Gaussian ILSF FWHM 0.10 nm, and source-continuum slope fraction 0.20. The continuum amplitude is held at the previously defined source-radiance reference; it is not renormalized for each mismatch condition.
- Truth changes one factor at a time: slope fraction 0 or 0.40; ILSF FWHM 0.09 or 0.11 nm. An unchanged control is included. All three existing M1 scenarios are used.
- Full-CPU line expected counts plus source continuum propagated through the truth instrument produce a noiseless expected-count (Asimov) spectrum. Both inverse arms share the same spectrum, fit pixels, count weights, starts, and parameter bounds. `self_consistent` uses the truth forward model; `nominal_assumption` always uses the nominal one.
- The self-consistent arm is a numerical control, not empirical validation of atomic data or instrument assumptions. Parameters are excitation temperature, total upper-state column density, intrinsic Gaussian width, and continuum amplitude. Excitation temperature is not electron temperature.

## Local result

There are 30 recorded rows: 5 conditions × 3 scenarios × 2 arms. All 15 self-consistent fits are interior; excitation-temperature and column-density errors are approximately zero at the displayed precision, while intrinsic-width residual error is about 0.03–0.04%. Both control arms agree entry by entry. The table shows ranges over the three scenarios for the nominal inverse arm; relative error means `(fit − truth)/truth`.

| Truth condition | Nominal inverse status | Excitation-temperature error | Intrinsic-width error | Weighted sum of squared residuals |
| --- | --- | ---: | ---: | ---: |
| Control | 3/3 interior | ~0% | +0.03% to +0.04% | ~0 |
| Continuum slope 0 | 3/3 interior | +0.51% to +0.62% | ~−0.01% | 4.11–4.17 |
| Continuum slope 0.40 | 3/3 interior | −0.59% to −0.49% | +0.08% to +0.11% | 3.70–3.76 |
| ILSF 0.09 nm | 3/3 boundary-limited | +0.52% to +1.77% | −31.82% to −16.67% | 15.23–144.88 |
| ILSF 0.11 nm | 3/3 boundary-limited | −0.79% to −0.28% | +13.64% to +38.89% | 8.95–76.95 |

The intrinsic-width errors under ILSF mismatch are *constrained boundary solutions*, not stable unconstrained bias estimates. They expose a strong confusion between instrumental and intrinsic width in this configuration: incorrect ILSF width drives the fit to a bound even with stochastic noise disabled. Continuum-slope mismatch is smaller but leaves nonzero residuals, so parameter error alone is insufficient. These findings depend on the three selected scenarios and the fixed band and fit window; they do not establish general OES performance.

## Reproduction and artifact

```powershell
.venv\Scripts\arspec simulate compare-m1-systematic-mismatch <new-output-dir> <nominal-source-dir> <amplitude-reference-source-dir> <truth-source-dir> [more-truth-source-dirs...]
.venv\Scripts\arspec simulate validate-m1-systematic-mismatch <output-dir>
```

The local artifact is `reports/pre_experiment_ar_i_m1_systematic_mismatch_v0.1.0/`. Its `.npz` contains pixel centers, fixed fit masks, noiseless expected counts, and estimates. Its manifest contains per-scenario/per-arm status and error, every multistart attempt, input paths, and SHA-256 hashes. Validation checks input hashes and replays the calculation. Failure, boundary, and saturation statuses remain explicit instead of being silently averaged into success. The code rejects simultaneous slope and ILSF changes and changes to other instrument settings, scenarios, or fit masks.

Next, this noiseless sensitivity can inform a *simulation-only* calibration-needs screen: define an ILSF-width uncertainty input and a prior or joint-fit interface, then test whether independent synthetic scenarios remove boundary solutions. Actual error ranges require later calibration data.

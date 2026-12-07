# M1 line–continuum–ILSF-width joint inverse kernel

This step connects the preceding two-width numerical method to the M1 count model. Fitted parameters are excitation temperature in `eV`, total upper-state column density in `m⁻²`, intrinsic Gaussian standard deviation in `m`, and source-continuum amplitude in `W·m⁻²·sr⁻¹·m⁻¹`. With an independent width constraint, ILSF FWHM in `m` is added. Excitation temperature is not electron temperature. This is a software kernel and synthetic test, not an experimental inference result.

## States and computation

`fit_m1_constrained_width` accepts full pixel counts and count standard deviations, a fixed fit mask, atomic snapshot and transitions, the instrument model, and a unit-amplitude continuum template. Positive physical parameters are optimized in natural-log coordinates.

| Mode | Behavior |
| --- | --- |
| `fixed_ilsf` | Fix the input instrument's ILSF FWHM and jointly fit the first four parameters. |
| `independent_constraint` | After provenance and approval checks, also fit ILSF FWHM; add its independent measured value and standard uncertainty as one weighted datum. |
| `no_constraint` | Explicitly return `not_identifiable` without running a five-parameter optimization. |

The result separates pixel-data and ILSF-measurement residuals and preserves every multistart attempt, boundary outcome, failed fit, insufficient-pixel state, and saturated-fit-pixel state. The constrained arm rechecks calibration source and snapshot hashes immediately before fitting.

The continuum template has an important restriction: the current five-parameter path uses a fixed unit-amplitude template over the fit pixels. Callers must supply continuum templates at both ILSF fit bounds. The implementation checks their relative L2 differences from the nominal template on the **actual fit mask** against `1×10⁻⁸`. If that test fails, fitting is blocked and a width-dependent continuum model is required. The kernel checks array agreement but does not yet package these endpoint arrays as provenance-hashed files; a formal runner must add that layer.

A synthetic two-line test uses distinct upper levels so excitation temperature and column density have separate leverage. With an incorrect fixed ILSF, intrinsic width compensates. A clearly **test-only** independent width constraint recovers all five parameters within `0.1%` of the synthetic truth; removing it produces no five-parameter estimate. Continuum endpoint templates come from the full-CPU instrument calculation. Full-CPU and fast count predictions meet the existing `1×10⁻³` relative-L2 tolerance on the tested fit pixels. These are software-test results, not plasma or calibration accuracy claims.

Implementation: `src/arspectwin/infer/m1_constrained_width.py`. Next, a file-backed runner should bind validated M1 source-continuum artifacts, CPU truth, and endpoint templates by hash, then emit a replayable three-state report per scenario. Without independent calibration input it should run only the fixed-width and not-identifiable states, not invent a constrained result.

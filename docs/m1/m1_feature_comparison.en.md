# M1 common, native local and combined inputs: grouped prediction comparison

Executed on 2026-10-04. This is one separate input-ablation capability using saved simulated
observations and the same group-balanced Ridge algorithm. No atomic data, physical process,
forward spectrum or noise draw was added. Earlier windows, features and baseline models remain frozen.

Combined inputs have slightly lower six-target aggregate error than the training mean.
Local information helps intrinsic width, but excitation temperature and response tilt remain weak.
This does not establish reliable six-parameter recovery.

## 1. Position in the project

```mermaid
flowchart LR
    A[Completed generic CPU forward / three instruments] --> B[132 saved observations]
    B --> C[30 common bands]
    B --> D[60 native local features]
    C --> E[Common input]
    D --> F[Local input]
    C --> G[90 combined inputs]
    D --> G
    H[Shared eligibility and physical-group splits] --> I[Train-only transforms / equal-group Ridge]
    E --> I
    F --> I
    G --> I
    I --> J[Validation alpha selection]
    J --> K[Save and freeze six models]
    K --> L[Split predictions / target comparisons]
    L --> M[Next: observation-space physical recovery adapter]
```

The forward and instrument modules answer what spectrum given parameters produce. This stage
asks which saved information helps predict parameters from the same observations. Ridge is a
statistical baseline, not a replacement plasma model. Existing physical fitting implementations
will be adapted to this multi-instrument batch, not recreated from scratch.

## 2. Paired observations and sample contract

| Input | Observed dimensions | Without nominal metadata | With nominal metadata interactions |
|---|---:|---:|---:|
| Common bands | 30 | 31 | 155 |
| Local lines | 60 | 61 | 305 |
| Common + local | 90 | 91 | 455 |

Log exposure is included in each model. The second mode additionally includes four nominal
instrument coordinates and their interactions with each observation feature. The inherited
`bands_only` mode name means no nominal metadata, including for local/combined inputs; it does
not mean only broad bands. `instrument_aware` never reads true target response tilt.

Inputs are signed observed counts/s, already divided by exposure once. Local quantities are
sideband contrasts, cores, pixel-centre first/second weighted quantities and background templates,
not pure-line radiance or intrinsic width. CPU expected spectra, partial-pixel diagnostics and
fractional-edge ablation arrays are not learning inputs.

All 132 slots remain. Every arm uses the same 66 complete noisy rows from the local-feature
eligibility contract. There are 21 distinct physical groups, frozen as 15/3/3 train/validation/test
groups and 48/9/9 eligible observations. Instruments observing the same condition cannot cross
partitions. Extra reference observations do not increase that group's total weight. Three repeated
cross-batch noise-off slots remain in the index, not as new training samples.

Common and local quantities share pixels and are correlated. The input snapshot retains complete
`132×90×90` conditional covariance, including nonzero cross blocks:

$$
\Sigma_{CL}=\begin{bmatrix}\Sigma_C&\Sigma_{C,L}\\
\Sigma_{C,L}^{\mathsf T}&\Sigma_L\end{bmatrix}.
$$

Ridge is not inverse-covariance weighted; 90 features are not treated as 90 independent experimental
observations. The blocks preserve statistical relations for later observation-space work, not
parameter posterior intervals or systematic-error coverage.

## 3. Training, selection and freeze

Training groups have equal total weight and their observations share that weight equally.
For G groups and n_g observations in a group, each row has weight `1/(G n_g)`; weights sum to one.
Weighted train RMS determines signed asinh input scales. Means, standard deviations, exposure
transforms, nominal coordinates, interaction scaling and six-target scaling use training data only.

The frozen CPU golden solver minimizes

$$
\sum_i w_i\|X_i B-Z_i\|_2^2+\alpha\|B\|_F^2.
$$

Train centering gives an unpenalized intercept through the target training mean. Every input/mode
has the same six predeclared alpha candidates: `0.0001, 0.001, 0.01, 0.1, 1, 10`. The validation
score averages six equal-group RMSEs normalized by their train group standard deviations.
Minimum score selects alpha, with candidate order breaking ties. The selector has no test argument.

```mermaid
sequenceDiagram
    participant S as Sources and configuration
    participant T as Train/validation
    participant F as Frozen artifacts
    participant E as Test evaluation
    S->>F: Source hashes, paired inputs, full slot index
    T->>T: Train-only statistics and fits
    T->>T: Validation selection, failed trials retained
    T->>F: Save six models and candidate history
    F->>E: Evaluate test only after model freeze
    E->>F: Target errors, statuses, figures, inventory
```

No train+validation refit, clipping or deletion of nonphysical predictions. Predictions use separate
frozen split batches, so validation shape/order matches selection exactly. The previous 9-row versus
66-row roundoff issue is avoided without altering the frozen old code, failure evidence or compatibility replay.

## 4. Executed results

All 36 candidate fits succeeded. Each selected model has 66 finite predictions passing basic
positive-quantity/tilt range checks; all `6×132=792` model-slot records remain. Range checks do not
establish accurate parameters. Maximum normal-equation relative residual `3.46960e-15` is below
the recorded `1e-10` tolerance: linear-solve agreement, not physical-model accuracy.

| Input / mode | Alpha | Train score | Validation score | Test score |
|---|---:|---:|---:|---:|
| Training mean | — | 1.000000 | 1.024004 | 0.690701 |
| Common / no metadata | 0.01 | 0.382203 | 0.610810 | 0.763812 |
| Common / metadata | 0.1 | 0.437467 | 0.649665 | 0.735589 |
| Local / no metadata | 0.1 | 0.573638 | 0.739592 | 0.734971 |
| Local / metadata | 0.1 | 0.369300 | 0.841082 | 0.693140 |
| Combined / no metadata | 0.1 | 0.377007 | 0.604473 | 0.677660 |
| Combined / metadata | 0.0001 | 0.000879 | 0.670386 | 0.680753 |

Aggregate error is not percent accuracy or improvement in every target. Combined metadata training
error is almost zero, while validation/test errors remain approximately 0.67/0.68. There are 48 train
observations in 15 groups against 455 expanded coordinates; extra capacity does not eliminate
between-group prediction errors. Excellent train fit is not evidence of diagnostic capability.

Per-target test NRMSE, following the actual saved target order:

| Input / mode | Excitation T | Effective column | Intrinsic sigma | Background amplitude | Response tilt | Background slope |
|---|---:|---:|---:|---:|---:|---:|
| Training mean | 0.597971 | 1.012562 | 0.833972 | 0.998870 | 0.176373 | 0.524458 |
| Common / no metadata | 2.040751 | 0.085371 | 1.337462 | 0.078866 | 0.522344 | 0.518077 |
| Common / metadata | 1.937354 | 0.108048 | 1.186670 | 0.075240 | 0.569801 | 0.536419 |
| Local / no metadata | 1.509203 | 0.094173 | 0.793407 | 0.827518 | 0.416766 | 0.768758 |
| Local / metadata | 1.605856 | 0.103759 | 0.705617 | 0.474539 | 0.510574 | 0.758495 |
| Combined / no metadata | 1.856459 | 0.086480 | 1.010284 | 0.065607 | 0.522582 | 0.524551 |
| Combined / metadata | 2.162926 | 0.118700 | 0.621087 | 0.098291 | 0.616610 | 0.466904 |

Interpretation:

- Both local models and combined metadata have intrinsic-sigma error below the training mean.
  Combined metadata RMSE is `2.97970e-12 m = 2.97970 pm`, compared with common metadata's
  `5.69311 pm`. Sigma is not FWHM; 1 pm is `1e-12 m`.
- Without metadata, local excitation-temperature RMSE falls from common's `3990.27 K` to
  `2950.94 K`, but the train mean is only `1169.21 K`. Combined metadata is `4229.16 K`,
  worse than common metadata.
- Effective column and background amplitude benefit primarily from broad bands. Local input
  cannot replace broad-band background information.
- Every model's response-tilt error exceeds the train mean. Some target gains do not establish
  recovery of all six parameters.

Temperature always means excitation temperature `T_exc`, not electron temperature `T_e`.
Only three physical test groups and nine instrument observations are available, and all instruments
occur in train. Partitions have already been viewed during development, not a new blind final test,
unseen-instrument benchmark, significance test or experimental accuracy result.

![Target errors](../../reports/m1_feature_comparison_20261004_v0.1.0/target-errors.png)

Blue/orange/green indicate common/local/combined; hatching adds nominal metadata. Gray dashed lines
are train-mean references. The ordinate is RMSE / train group SD, not RMSE in the physical title units.
Two additional scatter figures use physical units for truth and prediction, with an identity line:
[no-metadata parity](../../reports/m1_feature_comparison_20261004_v0.1.0/parity.bands_only.png) /
[metadata parity](../../reports/m1_feature_comparison_20261004_v0.1.0/parity.instrument_aware.png).

## 5. Code, execution and artifact management

New modules leave previously hash-bound implementations unchanged:

| File | Responsibility |
|---|---|
| `learn/m1_feature_inputs.py` | Observed-input whitelist, shared eligibility, group/index identities, joint covariance snapshot |
| `learn/m1_feature_comparison.py` | Configuration, candidates, freeze, split predictions, full statuses, read-only replay |
| `learn/m1_feature_comparison_report.py` | Figures and bilingual summaries from saved results |
| `workflows/run_feature_comparison.py` | train/validate commands; algorithms remain in the package |
| `configs/learn/ar_i_m1_feature_comparison_v0.1.0.yaml` | Fixed sources, modes, candidate list and score |

From the project root; training requires a new output directory:

```powershell
.venv/Scripts/python -m workflows.run_feature_comparison train configs/learn/ar_i_m1_feature_comparison_v0.1.0.yaml <new-output-directory>
.venv/Scripts/python -m workflows.run_feature_comparison validate reports/m1_feature_comparison_20261004_v0.1.0
```

Executed artifacts: `reports/m1_feature_comparison_20261004_v0.1.0`. Two freeze manifests,
paired NPZ/index, six model NPZs, full prediction NPZ/CSV, three figures, bilingual summaries,
final manifest and checksum-protected atomically replaced state are retained. Failed candidates
have errors, prediction failures have NaNs/reasons, partial writes retain frozen inputs/models
and failure state. Existing directories cannot be overwritten.

The result binds 212 source files, all hashes unchanged. The two common-model NPZ hashes exactly
match the old baseline. Different prediction batch shapes have maximum train-scale-normalized
differences `1.86058e-15`/`6.73504e-16`, below recorded `1e-10`. No old-baseline refit or invocation
of its known terminal exact-roundoff comparison.
New manifest hash: `sha256:514e98ea69e8d2ea2e7d681b502c8c7b17bdaebc3f9310af6227b7bf4a93dbbf`.

26 distinct targeted tests executed successfully: 11 new boundary/file-workflow/figure-label checks
and 15 original grouped numerical regressions. Scoped Ruff and strict Mypy passed. Saved actual
results passed read-only replay; all three figures were generated and inspected. During test
development source protection rejected a concurrent edit; code was fixed before actual execution.
No whole-repository test, release-wheel or new third-party-data rights review is claimed.
State duration approximately 3.61 s covers fitting/writing/figures after input loading, not the whole task.

## 6. Next implementation

The chain now reaches multi-instrument simulation → common/local observations → six frozen models
and target-level evidence. Do not tune windows, line selection, larger networks or alpha using these test results.

Next, add a bounded physical-recovery adapter for this observation batch, reusing existing CPU
forward and physical-fitting implementations. Bind instrument identity, exposure, masks and SI
parameter bounds explicitly; initialization must not read simulated truth. Enable any fast operator
only after agreement with its corresponding native CPU golden propagation at a recorded tolerance.
Retain failures, boundary solutions and multiple-start disagreement. Implement the executable adapter
first, then a predeclared small recovery batch and target comparisons against these frozen models.
This restores line ratios, instrumental resolution and continuum relations as observation-space
constraints; it is not a promise that every target will improve.

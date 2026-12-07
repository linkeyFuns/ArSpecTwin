# Conditional sensitivity of the weak branch from the 751 nm upper state

2026-10-27 · W1–W3 · [中文](m2_weak_radiative_branch.zh.md)

Six new CR solves and six deterministic forwards completed in20.37s, reusing six saved baselines. AtTe2.25/2.5/2.75eV under both existing onset policies, adding `2p5→1s2, A=1000 s⁻¹` reduces751.4652nm radiance by approximately **0.00250%**. This supports lowering its data-acquisition priority under these conditions, not universal negligibility.

## Purpose and assumptions

The A candidate comes from secondary tabulation; the cited original numeric entry and uncertainty remain unverified. This experiment asks what would happen **if that candidate applies**, without approving it. [Source report](m2_source_candidates_20261027.en.md).

All baseline conditions are retained: ne10¹⁶m⁻³, β1s4=.01, β1s2=.1, Maxwellian coefficients, spectrum coordinates, instrument and brightness. Three temperatures times two policies produce six comparisons. The139 existing processes remain unchanged; one spontaneous transfer is appended. No averaging, noise, physical fitting or brightness compensation was added.

The candidate wavelength is unknown, so the insertion affects kinetics only. **The new weak line is not synthesized**. Forward outputs contain the original29 optical branches at the new populations; this is not a complete spectrum including that weak line.

## Implementation

The [research workflow](../../workflows/build_m2_weak_radiative_branch.py) reuses the six-baseline loader and existing checked CR/spectrum interfaces. Baseline populations and spectra are read, not recomputed. Atomic snapshots, collision sources and production configuration are unchanged.

Under the column convention `dn/dt=M n`, only two matrix entries change:

```text
ΔM[2p5,2p5] = −1000 s⁻¹
ΔM[1s2,2p5] = +1000 s⁻¹
All other entries unchanged; zero column-sum increment conserves Ar atoms.
```

Each case solves normalized populations, then runs the complete deterministic29-line forward. The added channel accounts for approximately2.500×10⁻⁵ of total upper-state loss. This explains the response scale; reported results use the full coupled network, including lower-state feedback, rather than a fixed-feed approximation.

The interface returns the original process tuple for zero A; it rejects negative/nonfinite A, absent states and duplicate spontaneous branches. A collision connecting the same two states remains allowed alongside spontaneous emission.

## Results

Ranges cover all six cases; units below are **percent changes**:

| Existing line | Minimum | Maximum |
|---|---:|---:|
|751.4652nm|−0.00249983%|−0.00249977%|
|811.5311nm|−0.00000394565%|−0.00000273327%|
|750.3869nm|−0.00000108080%|−0.000000842863%|

The2p5 population response matches751 radiance, while1s2 population increases by approximately0.000166–0.000175%. Thus the added process actually transfers population and feeds back into the network. The751 response of−0.0025% is a fractional change of−2.5×10⁻⁵.

![Conditional three-line response under both policies](../../reports/m2_weak_radiative_branch_20261027_v0.1.0/line-response.png)

The two smaller responses appear close to zero on this axis; exact values remain in CSV.

| Artifact | Content |
|---|---|
|[request](../../reports/m2_weak_radiative_branch_20261027_v0.1.0/request.snapshot.json)|Candidate/fixed conditions/kinetics-only declaration|
|[baselines](../../reports/m2_weak_radiative_branch_20261027_v0.1.0/baselines.npz)|Six reused baseline arrays and common axes|
|[summary](../../reports/m2_weak_radiative_branch_20261027_v0.1.0/summary.json)|Six loss budgets, branch fractions, population changes and diagnostics|
|[line responses](../../reports/m2_weak_radiative_branch_20261027_v0.1.0/line-responses.csv)|174 original/candidate radiances and responses|
|[process fluxes](../../reports/m2_weak_radiative_branch_20261027_v0.1.0/process-fluxes.csv)|840 process records; normalized population-fraction flow per second, not absolute density flow|
|[manifest](../../reports/m2_weak_radiative_branch_20261027_v0.1.0/weak-branch.manifest.json)|374 sources/19 outputs, counters/hashes; six case NPZs and process CSVs also saved|

## Verification

All commands ran from the project root using `.venv-engineering-20261023/Scripts/python.exe -B -X utf8`. Workflow/pytest used project-root `PYTHONPATH`; mypy used `MYPYPATH=src`. The lines below are arguments to that interpreter:

```powershell
-m pytest tests/test_weak_radiative_branch.py tests/test_m2_population_spectrum_checked.py -q --basetemp reports/m2_weak_branch_verification_20261027_v0.1.0/pytest-final
-m ruff check workflows/build_m2_weak_radiative_branch.py tests/test_weak_radiative_branch.py
-m ruff format --check workflows/build_m2_weak_radiative_branch.py tests/test_weak_radiative_branch.py
-m mypy --follow-imports=silent --explicit-package-bases workflows/build_m2_weak_radiative_branch.py
workflows/build_m2_weak_radiative_branch.py reports/m2_weak_radiative_branch_20261027_v0.1.0
reports/m2_weak_branch_verification_20261027_v0.1.0/verify.py
```

15 focused tests passed in6.54s; two-file Ruff/format and new-workflow mypy passed. Independent verification checks374 source hashes/19 outputs, six two-entry matrix changes and existing residual/conservation limits,834 unchanged existing processes,174 population-to-line scalings and840 fluxes. It performs no CR/forward replay. [Actual verification](../../reports/m2_weak_branch_verification_20261027_v0.1.0/verification.json). The plotted PNG was visually inspected.

Initial six RED failures preceded implementation. Supplementary tests encountered unavailable sandbox default temp storage; a new workspace basetemp resolved it. Mypy required local source paths and corrected dynamic NPZ argument typing. Subsequent checks found the object-only JSON reader rejected the candidate array; it was replaced with array reading. The overwrite test was aligned to existing `FileExistsError`. Final checks passed before numerical execution; no ignored rules or relaxed gates. [W1 record](../../reports/m2_weak_branch_verification_20261027_v0.1.0/W1.json).

No full suite, CI, adjacent-temperature ordering or new parameter scan ran. Primary A/uncertainty remain unverified; the weak line is absent from the synthesized spectrum. This provides no complete-spectrum error bound, confidence interval, global inverse optimum or experimental-accuracy claim.

## Progress and next step

W1 interface, W2 six comparisons and W3 budgets/figure/verification are complete. The conditional research network has140 processes; production inputs and the29-line snapshot were not promoted.

Next proposal: decompose the751 upper-state supply by4s donor using existing process ledgers, explicitly list the excluded1s4→2p5 pair, and prioritize near-threshold data acquisition. Previous donor-level decomposition covered811 only;751 donor detail is not implemented yet. No replay of these CR/spectrum cases is needed. Recommended model:Sol high reasoning. No new gates, commit/push or automation.

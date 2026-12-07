# Stage157: NGFSRDW stepwise cross-section integration

2026-10-22; [中文](stage157_plan.zh.md). Execute the already agreed physical-input step.

Goal: attach an actual, explicitly partial state-resolved dataset to stage155 and compare populations
and line ratios. Add files only; no dependency installation, Git commit, or historical-source edits.
There is no repository HEAD; continue in the user-designated workspace.

Four official exports contain39 transitions; 1s3→2p9 is absent. Five tables start above their nominal
threshold and are excluded without filling the missing interval. Other tables contain nonzero
subthreshold samples and cannot be passed off as valid input to the frozen strict integrator.

Compare two explicitly assumed numerical models: `zero_onset` inserts zero at the nominal threshold
and joins the first strictly-above-threshold original sample; `clipped_table` integrates the original
linear interpolant only above threshold, retaining its right-hand limit. Neither changes raw bytes
nor extrapolates outside the table. Use nominal thresholds for integration and NIST gaps for detailed
balance, recording offsets. Their difference is not a confidence interval or physical-error bound.
Retain unreviewed provenance; explicit reference execution does not promote a default input.

Implementation: test first, then add `kinetics/ngfsrdw_stepwise.py` for label/J/configuration/energy
mapping, validation and direct Maxwellian integration. Add `workflows/build_m2_ngfsrdw_comparison.py`
for hash-bound CSV/manifest generation, existing-loader attachment, new-network-only solutions,
both spectral arms, saved diagnostics and figures. Tests cover wrong labels/units/thresholds,
missing onset, tail coverage, policies, source changes and output protection.

One bounded independent review and targeted/static checks; no whole-suite rerun, honoring the user's
explicit instruction against validation loops. Do not claim whole-suite success: the historical
stage152 unattributed failures remain a limitation. Verify231 preserved files after the actual run,
record counts/timing, and update bilingual documentation and the simple execution log.

Review focus: ambiguous mapping, nominal-versus-atomic gaps, extrapolation or implicit zero filling,
unreviewed-input bypass by default, and mismatched case/line/state order. Never re-solve the baseline.

Ledger: four raw files acquired; all231 historical hashes verified before implementation.

# Conditional Maxwell rate bound for a missing interval

`arspectwin.kinetics.maxwell_interval_bound.maxwell_interval_rate_upper_bound` computes an upper bound on the interval's contribution to a Maxwellian rate coefficient, conditional on an independently justified `0 ≤ σ(E) ≤ σ_max` throughout that interval. It does not infer a cap from a sampled endpoint, fill cross sections, or modify the collisional-radiative model.

The inequality is `k_interval ≤ σ_max ∫ v(E) f_E(E) dE`, with E and electron temperature in eV, σ_max in m² and result in m³/s. A numerical integral weights the normalized three-dimensional Maxwell energy distribution by electron speed; invalid intervals, temperatures, caps and nonfinite inputs are rejected.

Illustration only: for 1.079–1.100 eV, Te=2.5 eV and an **assumed** cap of 1×10⁻¹⁸ m², the conditional bound is 2.50523×10⁻¹⁵ m³/s. No evidence establishes that cap for real 1s2→2p10, so this is not an actual error or accuracy estimate. Without a defensible cap, no physical bound follows.

From the project root, `pytest tests/test_maxwell_interval_bound.py tests/test_m2_gap_intervals.py -q --tb=short -o cache_dir=.pytest-demo-cache-20261024` passed eight tests in 4.97 s, including an independent speed-times-probability integral and invalid/empty cases. Ruff and mypy for the new module passed after fixing an initial mypy return-type error. No new cross sections, production model rates, CR solutions or spectra were generated.

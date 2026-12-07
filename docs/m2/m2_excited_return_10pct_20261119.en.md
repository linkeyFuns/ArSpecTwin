# Hypothetical 10% excited-state return

At the same baseline conditions, 10% of wall return is assigned to Ar I 4s 2[3/2]* J=2 and 90% to ground. The fraction is a hypothetical sensitivity condition, not a measurement or recommendation. Both onset policies were solved and propagated through the spectrum model.

| Air wavelength / nm | Relative line-radiance change at 5%, zero / clipped | At 10%, zero / clipped |
|---:|---:|---:|
| 811.5311 | +5.393% / +4.596% | +10.786% / +9.191% |
| 912.2967 | +4.473% / +3.730% | +8.946% / +7.460% |
| 763.5106 | +4.164% / +3.419% | +8.327% / +6.838% |

Each line uses the 0% ground-return case as denominator. The relative L2 difference in 8192 expected pixels, including dark counts, is 8.36948% / 6.69959% at 10%. The midpoint difference `||y10 − 2 y5 + y0|| / ||y0||` is 2.17443e-7 / 1.25031e-7. These three synthetic cases are nearly linear under this metric; this does not establish behavior at arbitrary fractions or measured accuracy.

Run from the project root using the project environment: `python -B -X utf8 -m workflows.run_m2_return_comparison configs/m2_excited_return_10pct_20261119.json reports/m2_excited_return_10pct_20261119_v0.1.0`. The [result](../../reports/m2_excited_return_10pct_20261119_v0.1.0/manifest.json) used two population solves, two forwards and no new rate averages. `checked_parent` verified status, sources and output hashes for the 0%, 5% and 10% artifacts; saved arrays were read to calculate the table and midpoint difference. No automated tests, other fractions, real wall physics or measurement accuracy were verified in this step. The wrapper itself is not separately pinned in the underlying manifest; see the [entry-point documentation](m2_checked_return_20261119.en.md).

# Expected band-integral bounds for nonaligned pixels

`arspectwin.instrument.band_bounds.expected_band_integral_bounds` accepts pixel edges in nm, expected total counts, known expected per-pixel background (scalar or vector), and band endpoints. The caller must explicitly provide `assume_nonnegative_net_density=True`, signifying a justified assumption that the continuous background-subtracted signal is nonnegative throughout the relevant pixels. Nonnegative pixel integrals **do not establish** that continuous condition.

The function does not prorate boundary pixels: its lower bound sums wholly contained net pixels, its upper bound sums all intersecting net pixels, and it reports both pixel counts. Inputs must be finite, edges strictly increasing, band within detector, expected counts/background nonnegative, and net pixel integrals nonnegative; negative values are not clipped. This is a geometric bound, not a confidence interval, and does not separate neighboring lines or continuum. Unknown background, noise-subtracted negative measurements and saturated data should not be given this interpretation directly.

For edges `[0,1,2,3]`, counts `[1.1,2.2,3.3]`, background `[.1,.2,.3]` and band `[.5,2.5]`, explicitly assuming nonnegative net density gives bounds 2–6 counts.

Five focused tests passed in 5.35 s, covering aligned/nonaligned edges, per-pixel background, explicit assumption and invalid input. Ruff and mypy for the new module passed. Independent readback of eight saved policy/phase/band cases exactly matched the prior calculation. Historic workflows/results were not changed; no rates, populations or spectra were recomputed. Experimental and platform integration were not tested.

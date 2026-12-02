# Coverage and cascades for the 1s3→2p4 candidate

The previously matched local 794.8176 nm transition connects the states corresponding to 2p4→1s3; the local frozen energy difference is 1.55947863 eV. The low-energy values in [Boffard et al. 1999](https://journals.aps.org/pra/abstract/10.1103/PhysRevA.59.2749) are apparent cross sections that include direct excitation and cascades, and cannot be substituted directly for collision input without treating cascades. Publisher-indexed text describes discrete table values, but the full-text request returned 401 during this check: the table was not visually verified, a machine-readable raw dataset was not obtained, and redistribution terms were not confirmed.

For a normalized three-dimensional Maxwellian electron energy distribution, the following are energy probabilities, computed with `scipy.special.gammainc/gammaincc`; they are **not rate contributions or error bounds**, since velocity and cross section also weight the rate. Treat the stated 2–12 eV bounds as a conditional coverage illustration until the channel-specific table is visually checked.

| Te / eV | P(1.55947863 ≤ E < 2 eV) | P(E > 12 eV) |
|---:|---:|---:|
| 1 | 0.11218134 | 0.00002498 |
| 2 | 0.09620556 | 0.00738316 |
| 2.5 | 0.08222620 | 0.02229098 |
| 4 | 0.05305477 | 0.11161023 |
| 5 | 0.04149788 | 0.18704175 |

[Bartschat and Zeman 1999](https://journals.aps.org/pra/abstract/10.1103/PhysRevA.59.R2552) explicitly describe R-matrix excitation from J=0,2 metastable states to 4s/4p in the publisher abstract. Channel-specific numerical data, energy grids and usage terms were not obtained.

The publisher abstract for [Dasgupta et al. PRA 61, 012703](https://journals.aps.org/pra/abstract/10.1103/PhysRevA.61.012703) says J=0,2, while the indexed introduction describes two J=1 initial states. This conflicting description and the paper's [erratum](https://journals.aps.org/pra/abstract/10.1103/PhysRevA.65.039905) could not be visually checked; J=1 coverage remains unconfirmed. This corrects the earlier progress message that stated J=1 coverage. [Maloney et al. 2000](https://journals.aps.org/pra/abstract/10.1103/PhysRevA.61.022701) describe distorted-wave and Born calculations for J=0,2 metastables to 4p; the abstract supplies no importable table.

Obtain usable original numerical tables and applicable article/erratum, then identify exact states, energy convention, threshold, units, direct/apparent nature and validity range before considering averaging. No dataset or model parameter was added; no collision averaging, population solve, forward run or automated tests were performed.

# Research development and acceptance

[Audit](PHYSICS_AUDIT.en.md) · [中文](ROADMAP.md)

| Stage | Status and remaining work | Acceptance evidence |
|---|---|---|
| P0 foundations | The audit and uniform-slab operator are delivered. Quantify legacy photon-energy differences and migrate with a new version. Review data rights and the monochromator–PMT–SR430 acquisition contract. | Integral-preserving coordinate transforms, correct same-upper energy and photon branching, thin/thick limits, and documented device assumptions or calibration. |
| P1 Ar OES loop | A synthetic forward-to-ranking workflow exists. Add calibrated acquisition, line assignment, background/instrument uncertainty and suitable inverse diagnostics. | Reproducible known, ambiguous and non-identifiable cases. Separate measured-data acceptance with preserved calibration and residuals. |
| P2 kinetics, time and molecules | Advance Ar external-EEDF and transient work before N₂, N₂⁺ and NO. | Process-specific provenance, conservation and steady limits, time-bin checks, and defensible rotational/vibrational assignments. |
| P3 physics-informed learning | Group-aware Ridge evaluation exists. Historical report replay currently fails. Add physically grouped, calibrated and out-of-domain assessment. | Reproducible training generation, no group leakage, independent shift tests and interval-coverage evidence under a specified model. |
| P4 distribution | Portable replay, release rights and a reproducible build remain prerequisites. | Install/replay evidence, release inventory, license notices and archival support. |

Prioritize photon energies and spectral units because they propagate across layers. Then bind measurements to actual hardware. Capture monochromator and PMT models, slit and grating settings, wavelength/throughput calibration, dark and trigger measurements, and SR430 binning and repeat counts. Acceptance criteria describe proposed evidence. New project quality gates require confirmation. [Validation status](VALIDATION.en.md)

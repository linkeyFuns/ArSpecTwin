# Physical layers and software boundaries

[Audit](PHYSICS_AUDIT.en.md) · [中文](ARCHITECTURE.md)

| Layer | Current modules | Target boundary |
|---|---|---|
| L0 | atomic, schemas and dataset manifests | Versioned species, states, transitions, processes, units, wavelength medium and uncertainties |
| L1 | kinetics and population adapters | State identities, column/volume densities, physical conditions and normalization |
| L2 | spectra and population forward | Optically thin spectral density, integrated branches and photon-energy provenance |
| L3 | New spectra.transfer and legacy thin paths | Optical depth and incoming/emergent radiance on a common coordinate |
| L4 | instrument and experiment | Array pixels or scan wavelength × time bins, with expectations, realizations, masks and instrument identity |
| L5 | infer, identifiability and learn | Candidate estimates, objective, diagnostics and group-aware training evidence |
| L6 | CLI, workflows and platform | Replayable requests, manifests, reports and navigation |

Keep the modular monolith. Data and populations feed the source spectrum, transfer, instrument and then fitting or comparison. Inversion calls the forward API, and the GUI remains a consumer. The new transfer function composes through Python with the existing detector. Bind it into CLI and front-end configuration once P1 has a stable validation case.

Array and scan acquisition share source and optical infrastructure while retaining distinct detector models. Future molecular states need rotational/vibrational metadata and validated transitions. Additional diagnostics can share data, populations and instrumentation while preserving their own physical measurement operators. In CARS, propagate the complex coherent response before calculating squared magnitude. [Roadmap](ROADMAP.en.md)

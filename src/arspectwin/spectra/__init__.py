"""Intrinsic spectrum models."""

from arspectwin.spectra.atomic import (
    AtomicM1LineRadiance,
    AtomicM1Spectrum,
    atomic_m1_line_radiance,
    atomic_m1_spectrum,
    make_atomic_m1_log_line_radiance_forward,
)
from arspectwin.spectra.contract_v2 import (
    SpectralConservationAudit,
    SpectralGridDeclaration,
    SpectrumV2,
    compare_legacy_and_v2,
    spectrum_v2,
)
from arspectwin.spectra.coordinates import SpectralDensityUnit
from arspectwin.spectra.cr import AtomicCRSpectrum, atomic_cr_spectrum
from arspectwin.spectra.lines import (
    boltzmann_population,
    integrate_pixels,
    intrinsic_spectrum,
    line_radiance,
    voigt_profile,
)
from arspectwin.spectra.photon_energy import (
    PhotonEnergyConvention,
    audit_photon_energy_conventions,
)
from arspectwin.spectra.tau import (
    OpticalDepth,
    TauBlockedError,
    TauSource,
    TauSourceKind,
    derive_optical_depth,
    load_optical_depth_json,
    synthetic_test_optical_depth,
)

__all__ = [
    "AtomicM1LineRadiance",
    "AtomicM1Spectrum",
    "AtomicCRSpectrum",
    "OpticalDepth",
    "PhotonEnergyConvention",
    "SpectralConservationAudit",
    "SpectralDensityUnit",
    "SpectralGridDeclaration",
    "SpectrumV2",
    "TauBlockedError",
    "TauSource",
    "TauSourceKind",
    "atomic_cr_spectrum",
    "atomic_m1_line_radiance",
    "atomic_m1_spectrum",
    "audit_photon_energy_conventions",
    "boltzmann_population",
    "compare_legacy_and_v2",
    "derive_optical_depth",
    "integrate_pixels",
    "intrinsic_spectrum",
    "line_radiance",
    "load_optical_depth_json",
    "make_atomic_m1_log_line_radiance_forward",
    "spectrum_v2",
    "synthetic_test_optical_depth",
    "voigt_profile",
]

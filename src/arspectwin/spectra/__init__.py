"""Intrinsic spectrum models."""

from arspectwin.spectra.atomic import (
    AtomicM1LineRadiance,
    AtomicM1Spectrum,
    atomic_m1_line_radiance,
    atomic_m1_spectrum,
    make_atomic_m1_log_line_radiance_forward,
)
from arspectwin.spectra.broadening import (
    PhysicalBroadeningBreakdown,
    compute_physical_broadening,
    natural_lorentz_hwhm_m,
    stark_lorentz_hwhm_m,
    thermal_doppler_sigma_m,
    van_der_waals_lorentz_hwhm_m,
)
from arspectwin.spectra.continuum import ContinuumSpectrum, electron_ion_continuum_spectrum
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
from arspectwin.spectra.self_absorption import (
    SelfAbsorptionResult,
    apply_ar_i_4s_density_override,
    boltzmann_level_densities,
    compute_uniform_slab_self_absorption,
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
    "ContinuumSpectrum",
    "OpticalDepth",
    "PhotonEnergyConvention",
    "PhysicalBroadeningBreakdown",
    "SelfAbsorptionResult",
    "SpectralConservationAudit",
    "SpectralDensityUnit",
    "SpectralGridDeclaration",
    "SpectrumV2",
    "TauBlockedError",
    "TauSource",
    "TauSourceKind",
    "apply_ar_i_4s_density_override",
    "atomic_cr_spectrum",
    "atomic_m1_line_radiance",
    "atomic_m1_spectrum",
    "audit_photon_energy_conventions",
    "boltzmann_level_densities",
    "boltzmann_population",
    "compare_legacy_and_v2",
    "compute_physical_broadening",
    "compute_uniform_slab_self_absorption",
    "derive_optical_depth",
    "electron_ion_continuum_spectrum",
    "integrate_pixels",
    "intrinsic_spectrum",
    "line_radiance",
    "load_optical_depth_json",
    "make_atomic_m1_log_line_radiance_forward",
    "natural_lorentz_hwhm_m",
    "spectrum_v2",
    "stark_lorentz_hwhm_m",
    "synthetic_test_optical_depth",
    "thermal_doppler_sigma_m",
    "van_der_waals_lorentz_hwhm_m",
    "voigt_profile",
]

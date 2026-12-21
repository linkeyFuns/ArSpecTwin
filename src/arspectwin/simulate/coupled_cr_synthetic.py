"""Explicitly isolated synthetic coupled-CR fixtures for the research workbench.

These are original synthetic software-test fixtures, not real argon kinetics data.
They support the synthetic-only workbench capability and never bypass local data
admission or unlock blocked production models.
"""

from __future__ import annotations

import dataclasses
from datetime import date
from typing import Any, Literal

import numpy as np

from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticProcess,
    KineticSpecies,
)
from arspectwin.instrument.general import (
    GeneralSpectrometerModel,
    build_generic_silicon_oes_model,
)
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.simulate.coupled_cr_experiment import (
    _PARAMETER_CONTRACT,
    CoupledCRExperimentSpec,
)
from arspectwin.simulate.coupled_cr_forward import CoupledCRPeriod
from arspectwin.simulate.coupled_cr_timeline import CoupledCRExposureWindow

_SRC = "synthetic-v013a"
SYNTHETIC_COUPLED_CR_CAPABILITY_ID = "synthetic_coupled_cr_two_line_three_level"

SYNTHETIC_COUPLED_CR_CAPABILITY: dict[str, Any] = {
    "capability_id": SYNTHETIC_COUPLED_CR_CAPABILITY_ID,
    "label": "合成耦合 CR 三能级/双谱线工作台（仅合成 E3）",
    "origin": "synthetic",
    "evidence_level": "E3",
    "scientific_validation": "not_validated",
    "experimental_validation": False,
    "production_model_release": "not_released",
    "coupled_cr_readiness": "blocked",
    "real_kinetics_data_admitted": False,
    "supported_modes": ["steady", "transient"],
    "supported_operations": [
        "simulate", "scan", "sensitivity", "joint", "archive-query", "archive-replay",
    ],
    "state_count": 3,
    "transition_count": 2,
    "wavelength_medium": "vacuum",
    "parameter_consumption": {
        name: {
            "unit": unit,
            "supported_modes": sorted(modes),
            "affects_instrument": affects_instrument,
        }
        for name, (unit, modes, affects_instrument) in _PARAMETER_CONTRACT.items()
    },
}


def build_synthetic_coupled_cr_dataset() -> AtomicKineticDataset:
    """Three-level, two-line excitation/emission synthetic fixture (He placeholder labels)."""

    processes = (
        KineticProcess(
            process_id="up1", from_level_id="g", to_level_id="e1", kind="excitation",
            recombination_mechanism=None, quantity="maxwellian_rate", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=(1.0, 2.0, 4.0),
            density_grid_m3=(), values=(1.0e-17, 4.0e-17, 16.0e-17), source_id=_SRC,
        ),
        KineticProcess(
            process_id="up2", from_level_id="g", to_level_id="e2", kind="excitation",
            recombination_mechanism=None, quantity="maxwellian_rate", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=(1.0, 2.0, 4.0),
            density_grid_m3=(), values=(4.0e-17, 8.0e-17, 16.0e-17), source_id=_SRC,
        ),
    )
    return AtomicKineticDataset(
        schema_version="atomic-kinetics/1",
        origin="synthetic",
        species=(KineticSpecies(
            species_id="synthetic-He", element="He", atomic_number=2, charge=0,
        ),),
        snapshot=AtomicSnapshot(
            schema_version="1.0.0",
            snapshot_id="synthetic-v013a",
            sources=(SourceRecord(
                source_id=_SRC, source_version="1", access_date=date(2026, 12, 21),
                source_hash="sha256:" + "1" * 64, license_status=LicenseStatus.REVIEWED,
            ),),
            levels=(
                AtomicLevel(
                    level_id="g", species="synthetic-He", energy_eV=0.0, degeneracy=1,
                    display_name="g", source_id=_SRC,
                ),
                AtomicLevel(
                    level_id="e1", species="synthetic-He", energy_eV=2.0, degeneracy=1,
                    display_name="e1", source_id=_SRC,
                ),
                AtomicLevel(
                    level_id="e2", species="synthetic-He", energy_eV=2.5, degeneracy=1,
                    display_name="e2", source_id=_SRC,
                ),
            ),
            transitions=(
                Transition(
                    transition_id="line1", upper_level_id="e1", lower_level_id="g",
                    wavelength_nm=1239.841984 / 2.0, einstein_a_s=5.0, source_id=_SRC,
                    wavelength_medium=WavelengthMedium.VACUUM,
                ),
                Transition(
                    transition_id="line2", upper_level_id="e2", lower_level_id="g",
                    wavelength_nm=1239.841984 / 2.5, einstein_a_s=10.0, source_id=_SRC,
                    wavelength_medium=WavelengthMedium.VACUUM,
                ),
            ),
        ),
        processes=processes,
    )


def build_synthetic_coupled_cr_instrument(
    *,
    wavelength_min_m: float = 300.0e-9,
    wavelength_max_m: float = 800.0e-9,
    pixel_count: int = 32,
) -> GeneralSpectrometerModel:
    return build_generic_silicon_oes_model(
        exposure_s=1.0,
        conversion_counts_m2_sr_per_joule=1.0e7,
        ilsf_fwhm_m=0.5e-9,
        dark_rate_counts_s=0.5,
        read_noise_std_counts=0.0,
        full_well_counts=1.0e9,
        wavelength_min_m=wavelength_min_m,
        wavelength_max_m=wavelength_max_m,
        pixel_count=pixel_count,
        adc_bits=32,
        wavelength_medium=WavelengthMedium.VACUUM,
    )


def build_synthetic_coupled_cr_band_instrument(
    band_min_m: float, band_max_m: float, *, pixel_count: int = 32,
) -> GeneralSpectrometerModel:
    """Full-range response curves with pixel edges restricted to one band."""

    base = build_synthetic_coupled_cr_instrument(pixel_count=pixel_count)
    return dataclasses.replace(
        base,
        pixel_edges_m=np.linspace(band_min_m, band_max_m, pixel_count + 1, dtype=np.float64),
    )


def build_synthetic_coupled_cr_spec(
    *,
    experiment_id: str,
    mode: Literal["steady", "transient"] = "steady",
    electron_temperature_eV: float = 2.2,
    electron_density_m3: float = 1.0e17,
    pulse_duration_s: float = 0.2,
    afterglow_duration_s: float = 1.0,
    initial_population_scale: float = 1.0,
    exposure_window_s: tuple[float, float] = (0.0, 0.2),
    instrument_model: GeneralSpectrometerModel | None = None,
    photon_energy_convention: str = "hc_over_tabulated_wavelength",
) -> CoupledCRExperimentSpec:
    instrument = (
        build_synthetic_coupled_cr_instrument()
        if instrument_model is None else instrument_model
    )
    wavelength = tuple(np.linspace(300.0e-9, 800.0e-9, 1001))
    common = dict(
        experiment_id=experiment_id,
        dataset=build_synthetic_coupled_cr_dataset(),
        process_ids=("up1", "up2"),
        radiative_ids=("line1", "line2"),
        boundary="closed",
        wavelength_m=wavelength,
        wavelength_medium=WavelengthMedium.VACUUM,
        line_of_sight_m=0.01,
        gaussian_sigma_m=0.05e-9,
        lorentz_hwhm_m=0.01e-9,
        instrument_model=instrument,
    )
    if mode == "steady":
        return CoupledCRExperimentSpec(
            **common,  # type: ignore[arg-type]
            mode="steady",
            periods=(
                CoupledCRPeriod(electron_temperature_eV, electron_density_m3, duration_s=0.0),
            ),
            totals_m3=(("He", 1.0e18),),
            photon_energy_convention=photon_energy_convention,  # type: ignore[arg-type]
        )
    total_s = float(pulse_duration_s) + float(afterglow_duration_s)
    window = CoupledCRExposureWindow(
        float(exposure_window_s[0]), float(exposure_window_s[1]),
    )
    sample_times = tuple(sorted({
        0.0, float(pulse_duration_s), total_s,
        float(window.start_s), float(window.end_s),
    }))
    return CoupledCRExperimentSpec(
        **common,  # type: ignore[arg-type]
        mode="transient",
        periods=(
            CoupledCRPeriod(
                electron_temperature_eV, electron_density_m3, duration_s=pulse_duration_s,
            ),
            CoupledCRPeriod(
                electron_temperature_eV, 0.0, duration_s=afterglow_duration_s,
            ),
        ),
        initial_population_m3=(
            1.0e18 * float(initial_population_scale), 0.0, 0.0,
        ),
        exposures=(window,),
        sample_times_s=sample_times,
        photon_energy_convention=photon_energy_convention,  # type: ignore[arg-type]
    )

"""Lab 01 (Ch 1): Minimal 5-line AtomicSnapshot -> M1 spectrum -> flat vs 25% tilted response.

Strictly ``simulation_assumption_only``; demonstrates triple coupling (plasma x transfer x
instrument) by quantifying apparent Boltzmann temperature bias from an uncalibrated 25% tilt.
"""

from __future__ import annotations

from datetime import date

import numpy as np

from arspectwin.instrument.general import (
    GeneralSpectrometerModel,
    build_generic_silicon_oes_model,
    simulate_general_spectrometer,
)
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthKind,
    WavelengthMedium,
)
from arspectwin.spectra.atomic import atomic_m1_spectrum


def _build_5line_snapshot() -> AtomicSnapshot:
    src = SourceRecord(
        source_id="nist_lab01",
        source_version="5.12",
        access_date=date(2026, 12, 7),
        source_hash="sha256:" + "1" * 64,
        license_status=LicenseStatus.UNKNOWN,
    )
    levels = (
        AtomicLevel(
            level_id="ArI_1s5",
            species="Ar I",
            display_name="1s5",
            energy_eV=11.548354,
            degeneracy=5,
            configuration="3p5.4s",
            source_id="nist_lab01",
        ),
        AtomicLevel(
            level_id="ArI_1s2",
            species="Ar I",
            display_name="1s2",
            energy_eV=11.828071,
            degeneracy=3,
            configuration="3p5.4s",
            source_id="nist_lab01",
        ),
        AtomicLevel(
            level_id="ArI_2p9",
            species="Ar I",
            display_name="2p9",
            energy_eV=13.075715,
            degeneracy=7,
            configuration="3p5.4p",
            source_id="nist_lab01",
        ),
        AtomicLevel(
            level_id="ArI_2p6",
            species="Ar I",
            display_name="2p6",
            energy_eV=13.171778,
            degeneracy=5,
            configuration="3p5.4p",
            source_id="nist_lab01",
        ),
        AtomicLevel(
            level_id="ArI_2p2",
            species="Ar I",
            display_name="2p2",
            energy_eV=13.327857,
            degeneracy=3,
            configuration="3p5.4p",
            source_id="nist_lab01",
        ),
        AtomicLevel(
            level_id="ArI_2p1",
            species="Ar I",
            display_name="2p1",
            energy_eV=13.479887,
            degeneracy=1,
            configuration="3p5.4p",
            source_id="nist_lab01",
        ),
    )
    transitions = (
        Transition(
            transition_id="696p54",
            upper_level_id="ArI_2p2",
            lower_level_id="ArI_1s5",
            wavelength_nm=696.5431,
            wavelength_medium=WavelengthMedium.AIR,
            wavelength_kind=WavelengthKind.OBSERVED,
            einstein_a_s=6.40e6,
            source_id="nist_lab01",
        ),
        Transition(
            transition_id="750p39",
            upper_level_id="ArI_2p1",
            lower_level_id="ArI_1s2",
            wavelength_nm=750.3869,
            wavelength_medium=WavelengthMedium.AIR,
            wavelength_kind=WavelengthKind.OBSERVED,
            einstein_a_s=4.45e7,
            source_id="nist_lab01",
        ),
        Transition(
            transition_id="763p51",
            upper_level_id="ArI_2p6",
            lower_level_id="ArI_1s5",
            wavelength_nm=763.5106,
            wavelength_medium=WavelengthMedium.AIR,
            wavelength_kind=WavelengthKind.OBSERVED,
            einstein_a_s=2.45e7,
            source_id="nist_lab01",
        ),
        Transition(
            transition_id="811p53",
            upper_level_id="ArI_2p9",
            lower_level_id="ArI_1s5",
            wavelength_nm=811.5311,
            wavelength_medium=WavelengthMedium.AIR,
            wavelength_kind=WavelengthKind.OBSERVED,
            einstein_a_s=3.31e7,
            source_id="nist_lab01",
        ),
        Transition(
            transition_id="826p45",
            upper_level_id="ArI_2p2",
            lower_level_id="ArI_1s2",
            wavelength_nm=826.4522,
            wavelength_medium=WavelengthMedium.AIR,
            wavelength_kind=WavelengthKind.OBSERVED,
            einstein_a_s=1.53e7,
            source_id="nist_lab01",
        ),
    )
    return AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="lab01_ar_i_5line",
        sources=(src,),
        levels=levels,
        transitions=transitions,
    )


def _naive_boltzmann_t_exc(
    centers_m: np.ndarray,
    counts: np.ndarray,
    transitions: tuple[Transition, ...],
    levels_by_id: dict[str, AtomicLevel],
) -> tuple[float, float]:
    areas = []
    energies = []
    y_vals = []
    for tr in transitions:
        lam_m = tr.wavelength_nm * 1e-9
        mask = np.abs(centers_m - lam_m) <= 0.8e-9
        area = float(np.sum(counts[mask]))
        up = levels_by_id[tr.upper_level_id]
        areas.append(area)
        energies.append(up.energy_eV)
        y_vals.append(np.log(area * lam_m / (up.degeneracy * tr.einstein_a_s)))
    slope, _ = np.polyfit(np.asarray(energies), np.asarray(y_vals), 1)
    branch_ratio = areas[0] / areas[4]  # 696.54 / 826.45 (both from 2p2)
    return float(-1.0 / slope), branch_ratio


def main() -> int:
    snapshot = _build_5line_snapshot()
    levels_by_id = {lvl.level_id: lvl for lvl in snapshot.levels}
    grid_m = np.linspace(690e-9, 835e-9, 14501)
    t_true = 1.0
    m1_spec = atomic_m1_spectrum(
        snapshot,
        snapshot.transitions,
        grid_m,
        excitation_temperature_eV=t_true,
        total_upper_column_density_m2=1.0e14,
        gaussian_sigma_m=0.015e-9,
        lorentz_hwhm_m=0.0,
        wavelength_medium=WavelengthMedium.AIR,
    )

    flat_model = build_generic_silicon_oes_model(
        exposure_s=0.1,
        conversion_counts_m2_sr_per_joule=2.5e3,
        ilsf_fwhm_m=0.15e-9,
        dark_rate_counts_s=0.0,
        read_noise_std_counts=6.0,
        full_well_counts=65535.0,
        wavelength_min_m=690e-9,
        wavelength_max_m=835e-9,
        pixel_count=1450,
    )
    tilted_model = GeneralSpectrometerModel(
        model_id="generic-tilted-25pct",
        wavelength_medium=flat_model.wavelength_medium,
        pixel_edges_m=flat_model.pixel_edges_m,
        ilsf_wavelength_m=flat_model.ilsf_wavelength_m,
        ilsf_fwhm_m=flat_model.ilsf_fwhm_m,
        ilsf_lorentz_fraction=flat_model.ilsf_lorentz_fraction,
        response_wavelength_m=np.array([690e-9, 835e-9]),
        response=np.array([0.875, 1.125]),
        exposure_s=flat_model.exposure_s,
        conversion_counts_m2_sr_per_joule=flat_model.conversion_counts_m2_sr_per_joule,
        dark_rate_counts_s=0.0,
        read_noise_std_counts=flat_model.read_noise_std_counts,
        full_well_counts=flat_model.full_well_counts,
        adc_bits=flat_model.adc_bits,
    )

    obs_flat = simulate_general_spectrometer(grid_m, m1_spec.spectral_density_W_m2_sr_m, flat_model)
    obs_tilt = simulate_general_spectrometer(
        grid_m, m1_spec.spectral_density_W_m2_sr_m, tilted_model
    )
    t_flat, br_flat = _naive_boltzmann_t_exc(
        obs_flat.pixel_centers_m,
        obs_flat.expected_linear_counts,
        snapshot.transitions,
        levels_by_id,
    )
    t_tilt, br_tilt = _naive_boltzmann_t_exc(
        obs_tilt.pixel_centers_m,
        obs_tilt.expected_linear_counts,
        snapshot.transitions,
        levels_by_id,
    )
    br_theory = (6.40e6 * 826.4522) / (1.53e7 * 696.5431)

    print("[Lab 01] simulation_assumption_only = True (5-line triple-coupling demonstration)")
    print(
        f"  True T_exc={t_true:.3f} eV | Flat R fit={t_flat:.4f} eV | "
        f"25% Tilt fit={t_tilt:.4f} eV"
    )
    print(
        f"  2p2 branching ratio (696/826): theory={br_theory:.4f}, "
        f"flat={br_flat:.4f}, tilted={br_tilt:.4f}"
    )

    assert abs(t_flat - t_true) / t_true < 0.02
    assert abs(t_tilt - t_true) / t_true > 0.10
    assert abs(br_flat - br_theory) / br_theory < 0.01
    assert abs(br_tilt - br_theory) / br_theory > 0.15
    print("Lab 01 PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

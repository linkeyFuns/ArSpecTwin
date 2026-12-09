from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import numpy as np
import pytest
from scipy.constants import c, elementary_charge, h
from typer.testing import CliRunner

from arspectwin.atomic import load_atomic_snapshot, load_line_selection, match_line_selection
from arspectwin.cli import app
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.spectra import (
    PhotonEnergyConvention,
    atomic_cr_spectrum,
    atomic_m1_line_radiance,
    atomic_m1_spectrum,
    audit_photon_energy_conventions,
)
from arspectwin.spectra.atomic import make_atomic_m1_log_line_radiance_forward
from arspectwin.spectra.lines import intrinsic_spectrum, line_radiance
from arspectwin.spectra.photon_energy import (
    air_to_vacuum_wavelength,
    standard_air_refractive_index,
    transition_photon_energy_J,
    vacuum_to_air_wavelength,
)

ROOT = Path(__file__).resolve().parents[1]
NIST_SNAPSHOT = ROOT / "data/processed/ar_i_4p4s_650_950_nist_asd_5.12_20260911.yaml"
SELECTION = ROOT / "configs/models/ar_i_m0_line_selection_v0.1.0.yaml"
HC_EV_M = h * c / elementary_charge
LEVEL = PhotonEnergyConvention.LEVEL_ENERGY_DIFFERENCE


def _snapshot(medium: WavelengthMedium = WavelengthMedium.AIR) -> AtomicSnapshot:
    """Two branches from one upper level; wavelengths are air values of the level gaps."""

    source = SourceRecord(
        source_id="synthetic",
        source_version="test-only",
        access_date=date(2026, 12, 2),
        source_hash="sha256:" + "0" * 64,
        license_status=LicenseStatus.REVIEWED,
    )
    energies = {"low_a": 11.5, "low_b": 11.7, "up": 13.1}
    levels = tuple(
        AtomicLevel(
            level_id=name,
            species="synthetic",
            display_name=name,
            energy_eV=energy,
            degeneracy=3,
            source_id="synthetic",
        )
        for name, energy in energies.items()
    )
    transitions = []
    for name, a_value in (("low_a", 2.0e7), ("low_b", 5.0e6)):
        vacuum_m = HC_EV_M / (energies["up"] - energies[name])
        tabulated_m = vacuum_m
        if medium is WavelengthMedium.AIR:
            tabulated_m = vacuum_m / float(standard_air_refractive_index(vacuum_m))
        transitions.append(
            Transition(
                transition_id=f"up-{name}",
                upper_level_id="up",
                lower_level_id=name,
                wavelength_nm=tabulated_m * 1e9,
                wavelength_medium=medium,
                einstein_a_s=a_value,
                source_id="synthetic",
            )
        )
    return AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id=f"synthetic-{medium.value}",
        sources=(source,),
        levels=levels,
        transitions=tuple(transitions),
    )


def test_peck_reeder_refractivity_and_roundtrip() -> None:
    # Refractivity of standard air in the red/near infrared is about 2.75e-4.
    n_800 = float(standard_air_refractive_index(800e-9))
    assert 2.74e-4 < n_800 - 1.0 < 2.76e-4
    # Normal dispersion: refractivity decreases with wavelength.
    assert standard_air_refractive_index(650e-9) > standard_air_refractive_index(950e-9)
    vacuum = np.array([300e-9, 811.7542e-9, 1600e-9])
    air = vacuum / standard_air_refractive_index(vacuum)
    np.testing.assert_allclose(air_to_vacuum_wavelength(air), vacuum, rtol=1e-14, atol=0.0)
    with pytest.raises(ValueError, match="185-1700"):
        standard_air_refractive_index(2000e-9)


def test_photon_energy_conventions_are_explicit() -> None:
    snapshot = _snapshot()
    level_energy = transition_photon_energy_J(snapshot, snapshot.transitions, LEVEL)
    np.testing.assert_allclose(level_energy, np.array([1.6, 1.4]) * elementary_charge, rtol=1e-14)
    legacy = transition_photon_energy_J(
        snapshot, snapshot.transitions, "hc_over_tabulated_wavelength"
    )
    ratio = legacy / level_energy - 1.0
    assert np.all((ratio > 2.7e-4) & (ratio < 2.8e-4))
    with pytest.raises(ValueError):
        transition_photon_energy_J(snapshot, snapshot.transitions, "unknown")


def test_m1_legacy_default_is_bit_identical_and_level_option_uses_gap() -> None:
    snapshot = _snapshot()
    kwargs = dict(total_upper_column_density_m2=1e16, excitation_temperature_eV=1.0)
    default = atomic_m1_line_radiance(snapshot, snapshot.transitions, **kwargs)
    centers = np.array([t.wavelength_nm * 1e-9 for t in snapshot.transitions])
    a_values = np.array([t.einstein_a_s for t in snapshot.transitions])
    # One upper level only, so its relative population is exactly one.
    np.testing.assert_array_equal(
        default.integrated_line_radiance_W_m2_sr,
        line_radiance(np.full(2, 1e16), a_values, centers),
    )
    assert default.photon_energy_convention is PhotonEnergyConvention.TABULATED_WAVELENGTH

    level = atomic_m1_line_radiance(
        snapshot, snapshot.transitions, photon_energy_convention=LEVEL, **kwargs
    )
    expected = 1e16 * a_values * np.array([1.6, 1.4]) * elementary_charge / (4 * np.pi)
    np.testing.assert_allclose(level.integrated_line_radiance_W_m2_sr, expected, rtol=1e-14)
    assert level.photon_energy_convention is LEVEL

    forward = make_atomic_m1_log_line_radiance_forward(
        snapshot, snapshot.transitions, photon_energy_convention=LEVEL
    )
    np.testing.assert_allclose(forward(np.log(np.array([1.0, 1e16]))), expected, rtol=1e-12)

    wavelength = np.linspace(760e-9, 1010e-9, 250001)
    spectrum = atomic_m1_spectrum(
        snapshot,
        snapshot.transitions,
        wavelength,
        gaussian_sigma_m=0.02e-9,
        lorentz_hwhm_m=0.0,
        photon_energy_convention=LEVEL,
        wavelength_medium=WavelengthMedium.AIR,
        **kwargs,
    )
    assert spectrum.photon_energy_convention is LEVEL
    assert np.trapezoid(spectrum.spectral_density_W_m2_sr_m, wavelength) == pytest.approx(
        expected.sum(), rel=1e-8
    )


def test_cr_spectrum_convention_option() -> None:
    snapshot = _snapshot()
    common = dict(
        population_by_level_m3={"up": 2e15},
        line_of_sight_m=0.05,
        gaussian_sigma_m=0.02e-9,
        lorentz_hwhm_m=0.0,
        wavelength_medium=WavelengthMedium.AIR,
    )
    wavelength = np.linspace(760e-9, 1010e-9, 2001)
    legacy = atomic_cr_spectrum(snapshot, snapshot.transitions, wavelength, **common)
    level = atomic_cr_spectrum(
        snapshot, snapshot.transitions, wavelength, photon_energy_convention=LEVEL, **common
    )
    a_values = np.array([t.einstein_a_s for t in snapshot.transitions])
    centers = np.array([t.wavelength_nm * 1e-9 for t in snapshot.transitions])
    np.testing.assert_array_equal(
        legacy.integrated_line_radiance_W_m2_sr,
        line_radiance(np.full(2, 2e15 * 0.05), a_values, centers),
    )
    expected = 2e15 * 0.05 * a_values * np.array([1.6, 1.4]) * elementary_charge / (4 * np.pi)
    np.testing.assert_allclose(level.integrated_line_radiance_W_m2_sr, expected, rtol=1e-14)
    assert legacy.photon_energy_convention is PhotonEnergyConvention.TABULATED_WAVELENGTH
    assert level.photon_energy_convention is LEVEL


def test_m1_explicit_air_grid_accepts_string_and_enum_medium() -> None:
    snapshot = _snapshot()
    kwargs = dict(
        total_upper_column_density_m2=1e16,
        excitation_temperature_eV=1.0,
        gaussian_sigma_m=0.02e-9,
        lorentz_hwhm_m=0.0,
    )
    wavelength = np.linspace(760e-9, 1010e-9, 20_001)
    explicit_string = atomic_m1_spectrum(
        snapshot, snapshot.transitions, wavelength, wavelength_medium="air", **kwargs
    )
    explicit_air = atomic_m1_spectrum(
        snapshot,
        snapshot.transitions,
        wavelength,
        wavelength_medium=WavelengthMedium.AIR,
        **kwargs,
    )
    np.testing.assert_array_equal(
        explicit_string.spectral_density_W_m2_sr_m, explicit_air.spectral_density_W_m2_sr_m
    )
    assert explicit_air.wavelength_medium is WavelengthMedium.AIR


def test_m1_spectrum_requires_explicit_wavelength_medium() -> None:
    snapshot = _snapshot()
    with pytest.raises(TypeError, match="wavelength_medium"):
        atomic_m1_spectrum(
            snapshot,
            snapshot.transitions,
            np.linspace(760e-9, 1010e-9, 20_001),
            total_upper_column_density_m2=1e16,
            excitation_temperature_eV=1.0,
            gaussian_sigma_m=0.02e-9,
            lorentz_hwhm_m=0.0,
        )


def test_m1_legacy_spectrum_matches_independent_tabulated_formula() -> None:
    snapshot = _snapshot()
    wavelength = np.linspace(760e-9, 1010e-9, 20_001)
    sigma = 0.02e-9
    result = atomic_m1_spectrum(
        snapshot,
        snapshot.transitions,
        wavelength,
        total_upper_column_density_m2=1e16,
        excitation_temperature_eV=1.0,
        gaussian_sigma_m=sigma,
        lorentz_hwhm_m=0.0,
        wavelength_medium=WavelengthMedium.AIR,
    )
    centers = np.array([transition.wavelength_nm * 1e-9 for transition in snapshot.transitions])
    a_values = np.array([transition.einstein_a_s for transition in snapshot.transitions])
    radiance = line_radiance(np.full(2, 1e16), a_values, centers)
    expected = intrinsic_spectrum(
        wavelength,
        centers,
        radiance,
        np.full(2, sigma),
        np.zeros(2),
    )
    np.testing.assert_array_equal(result.spectral_density_W_m2_sr_m, expected)


@pytest.mark.parametrize("source_medium", [WavelengthMedium.AIR, WavelengthMedium.VACUUM])
def test_cr_grid_conversion_preserves_tabulated_photon_energy(
    source_medium: WavelengthMedium,
) -> None:
    snapshot = _snapshot(source_medium)
    target_medium = (
        WavelengthMedium.VACUUM
        if source_medium is WavelengthMedium.AIR
        else WavelengthMedium.AIR
    )
    wavelength = np.linspace(750e-9, 910e-9, 20_001)
    kwargs = dict(
        population_by_level_m3={"up": 2e15},
        line_of_sight_m=0.05,
        gaussian_sigma_m=0.02e-9,
        lorentz_hwhm_m=0.0,
    )
    legacy = atomic_cr_spectrum(
        snapshot, snapshot.transitions, wavelength, wavelength_medium=source_medium, **kwargs
    )
    converted = atomic_cr_spectrum(
        snapshot,
        snapshot.transitions,
        wavelength,
        wavelength_medium=target_medium,
        **kwargs,
    )
    np.testing.assert_array_equal(
        converted.integrated_line_radiance_W_m2_sr,
        legacy.integrated_line_radiance_W_m2_sr,
    )
    assert not np.array_equal(
        converted.spectral_density_W_m2_sr_m, legacy.spectral_density_W_m2_sr_m
    )


def test_m1_explicit_vacuum_grid_converts_air_centres() -> None:
    snapshot = _snapshot()
    vacuum_centers = air_to_vacuum_wavelength(
        np.array([transition.wavelength_nm * 1e-9 for transition in snapshot.transitions])
    )
    wavelength = np.unique(
        np.concatenate((np.linspace(750e-9, 910e-9, 80_001), vacuum_centers))
    )
    result = atomic_m1_spectrum(
        snapshot,
        snapshot.transitions,
        wavelength,
        total_upper_column_density_m2=1e16,
        excitation_temperature_eV=1.0,
        gaussian_sigma_m=0.02e-9,
        lorentz_hwhm_m=0.0,
        wavelength_medium=WavelengthMedium.VACUUM,
    )
    assert result.wavelength_medium is WavelengthMedium.VACUUM
    for center in vacuum_centers:
        index = int(np.argmin(np.abs(wavelength - center)))
        assert wavelength[index] == pytest.approx(center, rel=0.0, abs=0.0)
        assert result.spectral_density_W_m2_sr_m[index] > 0.0
        if index > 0:
            assert result.spectral_density_W_m2_sr_m[index] >= (
                result.spectral_density_W_m2_sr_m[index - 1]
            )
        if index + 1 < wavelength.size:
            assert result.spectral_density_W_m2_sr_m[index] >= (
                result.spectral_density_W_m2_sr_m[index + 1]
            )


def test_cr_explicit_vacuum_grid_converts_air_centres() -> None:
    snapshot = _snapshot()
    wavelength = np.linspace(750e-9, 910e-9, 40_001)
    legacy = atomic_cr_spectrum(
        snapshot,
        snapshot.transitions,
        wavelength,
        population_by_level_m3={"up": 2e15},
        line_of_sight_m=0.05,
        gaussian_sigma_m=0.02e-9,
        lorentz_hwhm_m=0.0,
        wavelength_medium=WavelengthMedium.AIR,
    )
    explicit_air = atomic_cr_spectrum(
        snapshot,
        snapshot.transitions,
        wavelength,
        population_by_level_m3={"up": 2e15},
        line_of_sight_m=0.05,
        gaussian_sigma_m=0.02e-9,
        lorentz_hwhm_m=0.0,
        wavelength_medium=WavelengthMedium.AIR,
    )
    np.testing.assert_array_equal(
        legacy.spectral_density_W_m2_sr_m, explicit_air.spectral_density_W_m2_sr_m
    )
    vacuum = atomic_cr_spectrum(
        snapshot,
        snapshot.transitions,
        wavelength,
        population_by_level_m3={"up": 2e15},
        line_of_sight_m=0.05,
        gaussian_sigma_m=0.02e-9,
        lorentz_hwhm_m=0.0,
        wavelength_medium=WavelengthMedium.VACUUM,
    )
    assert vacuum.wavelength_medium is WavelengthMedium.VACUUM
    assert not np.array_equal(vacuum.spectral_density_W_m2_sr_m, legacy.spectral_density_W_m2_sr_m)


def test_vacuum_to_air_wavelength_round_trip_and_range_guard() -> None:
    vacuum = np.array([300e-9, 811.7542e-9, 1600e-9])
    air = vacuum_to_air_wavelength(vacuum)
    np.testing.assert_allclose(air_to_vacuum_wavelength(air), vacuum, rtol=1e-14, atol=0.0)
    with pytest.raises(ValueError, match="185-1700"):
        vacuum_to_air_wavelength(2000e-9)


@pytest.mark.parametrize("vacuum", [185e-9, 1700e-9])
def test_air_roundtrip_accepts_valid_vacuum_domain_endpoints(vacuum: float) -> None:
    air = vacuum_to_air_wavelength(vacuum)
    recovered = air_to_vacuum_wavelength(air)
    np.testing.assert_allclose(recovered, [vacuum], rtol=1e-14, atol=0.0)


@pytest.mark.parametrize("vacuum", [184.9e-9, 1800e-9])
def test_air_roundtrip_rejects_values_outside_vacuum_domain(vacuum: float) -> None:
    with pytest.raises(ValueError, match="185-1700"):
        air_to_vacuum_wavelength(vacuum / 1.0003)


def test_audit_separates_air_refractivity_from_level_consistency() -> None:
    audit = audit_photon_energy_conventions(_snapshot())
    summary = audit.summary()
    assert summary["air_transitions"] == 2
    assert 2.7e-4 < summary["legacy_relative_excess_min"] < 2.8e-4
    # Synthetic wavelengths were built from the gaps, so the vacuum residual is round-off.
    assert summary["vacuum_consistency_abs_max"] < 1e-13
    assert len(audit.branches) == 1
    branch = audit.branches[0]
    # Branch-ratio change equals the dispersion of the refractivity across the two lines.
    rows = {row.transition_id: row for row in audit.rows}
    ref, other = rows[branch.reference_transition_id], rows[branch.transition_id]
    expected = (1 + other.legacy_relative_excess) / (1 + ref.legacy_relative_excess) - 1
    assert branch.relative_ratio_change == pytest.approx(expected, rel=1e-9)
    assert abs(branch.relative_ratio_change) < 1e-6

    vacuum_audit = audit_photon_energy_conventions(_snapshot(WavelengthMedium.VACUUM))
    assert vacuum_audit.summary()["legacy_relative_excess_max"] < 1e-13
    json.dumps(audit.record())


def test_audit_rejects_foreign_or_duplicate_transitions() -> None:
    snapshot = _snapshot()
    foreign = (
        _snapshot(WavelengthMedium.VACUUM)
        .transitions[0]
        .model_copy(update={"transition_id": "foreign"})
    )
    with pytest.raises(ValueError, match="not part"):
        audit_photon_energy_conventions(snapshot, (foreign,))
    with pytest.raises(ValueError, match="duplicate"):
        audit_photon_energy_conventions(snapshot, snapshot.transitions[:1] * 2)


def test_m1_spectrum_rejects_mixed_wavelength_media() -> None:
    snapshot = _snapshot()
    transitions = (
        snapshot.transitions[0],
        snapshot.transitions[1].model_copy(
            update={"wavelength_medium": WavelengthMedium.VACUUM}
        ),
    )
    with pytest.raises(ValueError, match="one wavelength-medium"):
        atomic_m1_spectrum(
            snapshot,
            transitions,
            np.linspace(760e-9, 1010e-9, 1001),
            total_upper_column_density_m2=1e16,
            excitation_temperature_eV=1.0,
            gaussian_sigma_m=0.02e-9,
            lorentz_hwhm_m=0.0,
            wavelength_medium=WavelengthMedium.AIR,
        )


@pytest.mark.skipif(not NIST_SNAPSHOT.exists(), reason="local NIST snapshot not present")
def test_nist_snapshot_vacuum_residual_is_small() -> None:
    loaded = load_atomic_snapshot(NIST_SNAPSHOT)
    audit = audit_photon_energy_conventions(loaded.snapshot)
    summary = audit.summary()
    assert summary["transitions"] == 24
    # The 2026-12-01 review reported +0.0274158% to +0.0275971% for the legacy excess.
    assert summary["legacy_relative_excess_min"] == pytest.approx(2.74158e-4, abs=1e-9)
    assert summary["legacy_relative_excess_max"] == pytest.approx(2.75971e-4, abs=1e-9)
    # After standard-air dispersion the residual reflects only table precision.
    assert summary["vacuum_consistency_abs_max"] < 1e-6
    if SELECTION.exists():
        selected = match_line_selection(loaded.snapshot, load_line_selection(SELECTION))
        assert len(audit_photon_energy_conventions(loaded.snapshot, selected).rows) == 12


@pytest.mark.skipif(not NIST_SNAPSHOT.exists(), reason="local NIST snapshot not present")
def test_cli_photon_energy_audit_writes_once(tmp_path: Path) -> None:
    output = tmp_path / "audit.json"
    runner = CliRunner()
    args = ["data", "photon-energy-audit", str(NIST_SNAPSHOT), "--output", str(output)]
    first = runner.invoke(app, args)
    assert first.exit_code == 0, first.output
    record = json.loads(output.read_text(encoding="utf-8"))
    assert record["summary"]["transitions"] == 24
    assert record["inputs"]["snapshot_file_hash"].startswith("sha256:")
    second = runner.invoke(app, args)
    assert second.exit_code == 1
    assert "refusing to overwrite" in second.output

"""Synthetic validation of V0.11-C time-resolved coupled-CR spectra and exposures."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import numpy as np
import pytest

from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticProcess,
    KineticSpecies,
)
from arspectwin.instrument.general import build_generic_silicon_oes_model
from arspectwin.kinetics.coupled_cr import (
    build_coupled_cr_system,
    evolve_coupled_cr,
)
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.simulate.coupled_cr_forward import CoupledCRPeriod
from arspectwin.simulate.coupled_cr_timeline import (
    CoupledCRExposureWindow,
    run_coupled_cr_timeline,
    validate_coupled_cr_timeline_artifact,
    write_coupled_cr_timeline_artifact,
)

_SRC = "synthetic-v011c"


def _dataset() -> AtomicKineticDataset:
    return AtomicKineticDataset(
        schema_version="atomic-kinetics/1",
        origin="synthetic",
        species=(KineticSpecies(
            species_id="synthetic-He", element="He", atomic_number=2, charge=0,
        ),),
        snapshot=AtomicSnapshot(
            schema_version="1.0.0",
            snapshot_id="synthetic-v011c-pulse",
            sources=(SourceRecord(
                source_id=_SRC, source_version="1", access_date=date(2026, 12, 21),
                source_hash="sha256:" + "c" * 64, license_status=LicenseStatus.REVIEWED,
            ),),
            levels=(
                AtomicLevel(
                    level_id="g", species="synthetic-He", energy_eV=0.0, degeneracy=1,
                    display_name="g", source_id=_SRC,
                ),
                AtomicLevel(
                    level_id="e", species="synthetic-He", energy_eV=2.0, degeneracy=3,
                    display_name="e", source_id=_SRC,
                ),
            ),
            transitions=(Transition(
                transition_id="down", upper_level_id="e", lower_level_id="g",
                wavelength_nm=1239.841984 / 2.0, einstein_a_s=1.0, source_id=_SRC,
                wavelength_medium=WavelengthMedium.VACUUM,
            ),),
        ),
        processes=(KineticProcess(
            process_id="up", from_level_id="g", to_level_id="e", kind="excitation",
            recombination_mechanism=None, quantity="maxwellian_rate", unit="m3/s",
            axis="electron_temperature_eV", grid_eV=(1.0, 4.0),
            density_grid_m3=(), values=(1.0e-17, 1.0e-17), source_id=_SRC,
        ),),
    )


def _instrument():
    return build_generic_silicon_oes_model(
        exposure_s=1.0,
        conversion_counts_m2_sr_per_joule=1.0e7,
        ilsf_fwhm_m=0.1e-9,
        dark_rate_counts_s=0.5,
        read_noise_std_counts=2.0,
        full_well_counts=1.0e9,
        wavelength_min_m=300.0e-9,
        wavelength_max_m=800.0e-9,
        pixel_count=32,
        adc_bits=32,
        wavelength_medium=WavelengthMedium.VACUUM,
    )


def _periods() -> tuple[CoupledCRPeriod, CoupledCRPeriod]:
    return (
        CoupledCRPeriod(2.0, 1.0e17, duration_s=0.5),
        CoupledCRPeriod(2.0, 0.0, duration_s=1.0),
    )


def _common(**extra: object) -> dict[str, object]:
    values: dict[str, object] = dict(
        process_ids=("up",),
        radiative_ids=("down",),
        periods=_periods(),
        sample_times_s=(0.0, 0.1, 0.25, 0.5, 0.75, 1.0, 1.5),
        initial_population_m3=(1.0, 0.0),
        exposures=(
            CoupledCRExposureWindow(0.0, 0.5),
            CoupledCRExposureWindow(0.5, 1.5),
        ),
        wavelength_m=np.linspace(300.0e-9, 800.0e-9, 1001),
        wavelength_medium=WavelengthMedium.VACUUM,
        line_of_sight_m=0.1,
        gaussian_sigma_m=0.05e-9,
        lorentz_hwhm_m=0.01e-9,
        instrument_model=_instrument(),
        quadrature_rtol=1.0e-8,
    )
    values.update(extra)
    return values


def _analytic_piecewise(times: np.ndarray) -> np.ndarray:
    excited = np.where(
        times <= 0.5,
        0.5 * (1.0 - np.exp(-2.0 * times)),
        0.5 * (1.0 - np.exp(-1.0)) * np.exp(-(times - 0.5)),
    )
    return np.column_stack([1.0 - excited, excited])


def test_two_level_pulse_afterglow_analytic_and_piecewise_consistency() -> None:
    data = _dataset()
    result = run_coupled_cr_timeline(data, **_common())
    expected = _analytic_piecewise(result.sample_times_s)
    np.testing.assert_allclose(result.populations_m3, expected, rtol=1.0e-11, atol=1.0e-14)
    np.testing.assert_allclose(result.populations_m3.sum(axis=1), 1.0, rtol=1.0e-12)
    assert result.synthetic_test_only is True
    assert result.scientific_validation == "not_validated"
    assert result.time_unit == "s"
    assert result.wavelength_medium is WavelengthMedium.VACUUM

    # Piecewise propagation at boundaries matches the authoritative endpoint solver.
    pulse_network = build_coupled_cr_system(
        data, process_ids=("up",), radiative_ids=("down",),
        electron_temperature_eV=2.0, electron_density_m3=1.0e17,
    )
    afterglow_network = build_coupled_cr_system(
        data, process_ids=("up",), radiative_ids=("down",),
        electron_temperature_eV=2.0, electron_density_m3=0.0,
    )
    at_pulse_end = evolve_coupled_cr([1.0, 0.0], ((pulse_network, 0.5),))[-1]
    at_end = evolve_coupled_cr(
        [1.0, 0.0], ((pulse_network, 0.5), (afterglow_network, 1.0)),
    )[-1]
    np.testing.assert_allclose(result.populations_m3[3], at_pulse_end, rtol=1.0e-12)
    np.testing.assert_allclose(result.populations_m3[-1], at_end, rtol=1.0e-12)

    # Instantaneous line emission rises in the pulse and decays monotonically in afterglow.
    lines = result.instant_line_radiance_W_m2_sr[:, 0]
    assert lines[0] == pytest.approx(0.0, abs=1e-30)
    assert np.all(np.diff(lines[:4]) > 0.0)
    assert np.all(np.diff(lines[4:]) < 0.0)
    assert result.time_resolved_spectral_density_W_m2_sr_m.shape == (7, 1001)
    assert np.all(result.time_resolved_spectral_density_W_m2_sr_m >= 0.0)
    assert result.instant_line_radiance_W_m2_sr.shape == (7, 1)


def test_exposure_integrated_spectra_analytic_baseline_and_count_balance() -> None:
    data = _dataset()
    result = run_coupled_cr_timeline(data, **_common(seed=2026))
    pulse, afterglow = result.exposures
    excited_pulse = 0.25 * np.exp(-1.0)
    excited_afterglow = 0.5 * (1.0 - np.exp(-1.0)) ** 2
    assert pulse.exposure_s == pytest.approx(0.5)
    assert afterglow.exposure_s == pytest.approx(1.0)
    assert pulse.integrated_population_m3_s[1] == pytest.approx(excited_pulse, rel=2e-8)
    assert afterglow.integrated_population_m3_s[1] == pytest.approx(
        excited_afterglow, rel=2e-8,
    )
    np.testing.assert_allclose(
        pulse.mean_population_m3, pulse.integrated_population_m3_s / 0.5, rtol=1e-12,
    )
    assert pulse.quadrature_relative_error < 1e-8
    assert pulse.quadrature_panels >= 2
    # Exposure is not the final snapshot spectrum.
    last_instant_line = result.instant_line_radiance_W_m2_sr[-1, 0]
    assert not np.isclose(
        afterglow.mean_spectrum.integrated_line_radiance_W_m2_sr[0],
        last_instant_line, rtol=1e-6, atol=0.0,
    )
    np.testing.assert_allclose(
        afterglow.integrated_line_radiance_W_s_m2_sr,
        afterglow.mean_spectrum.integrated_line_radiance_W_m2_sr * 1.0, rtol=1e-12,
    )
    for exposure in result.exposures:
        observation = exposure.forward.instrument_observation
        assert observation is not None
        assert exposure.forward.conservation.count_balance_relative_error is not None
        assert exposure.forward.conservation.count_balance_relative_error < 1e-12
        assert np.all(np.isfinite(observation.expected_linear_counts))
        assert np.all(observation.expected_linear_counts >= 0.0)
        assert observation.expected_linear_counts.sum() > 0.0
        assert exposure.forward.conservation.count_balance_relative_error is not None


def test_sampling_convergence_rng_replay_and_timeline_archive(tmp_path: Path) -> None:
    data = _dataset()
    fine = run_coupled_cr_timeline(data, **_common(seed=99))
    coarse = run_coupled_cr_timeline(data, **_common(
        sample_times_s=(0.0, 0.5, 1.5), seed=99,
    ))
    for a, b in zip(fine.exposures, coarse.exposures, strict=True):
        np.testing.assert_allclose(
            a.integrated_population_m3_s, b.integrated_population_m3_s, rtol=1e-12,
        )
        assert a.quadrature_relative_error == pytest.approx(b.quadrature_relative_error)
        obs_a = a.forward.instrument_observation
        obs_b = b.forward.instrument_observation
        assert obs_a is not None and obs_b is not None
        np.testing.assert_array_equal(obs_a.expected_linear_counts, obs_b.expected_linear_counts)
        np.testing.assert_array_equal(obs_a.counts, obs_b.counts)

    repeat = run_coupled_cr_timeline(data, **_common(seed=99))
    for a, b in zip(fine.exposures, repeat.exposures, strict=True):
        obs_a = a.forward.instrument_observation
        obs_b = b.forward.instrument_observation
        assert obs_a is not None and obs_b is not None
        np.testing.assert_array_equal(obs_a.counts, obs_b.counts)
        assert a.instrument_model_sha256 == b.instrument_model_sha256
    other = run_coupled_cr_timeline(data, **_common(seed=100))
    for a, b in zip(fine.exposures, other.exposures, strict=True):
        obs_a = a.forward.instrument_observation
        obs_b = b.forward.instrument_observation
        assert obs_a is not None and obs_b is not None
        np.testing.assert_array_equal(obs_a.expected_linear_counts, obs_b.expected_linear_counts)
        assert not np.array_equal(obs_a.counts, obs_b.counts)

    written = write_coupled_cr_timeline_artifact(fine, tmp_path / "timeline")
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert manifest["status"] == "synthetic_software_test_only"
    assert manifest["scientific_validation"] == "not_validated"
    assert manifest["production_model_release"] == "not_released"
    assert manifest["time_unit"] == "s"
    assert manifest["wavelength_medium"] == "vacuum"
    assert len(manifest["exposures"]) == 2
    assert manifest["exposures"][0]["quadrature_panels"] >= 2
    assert manifest["instrument_model"]["pixel_count"] == 32
    assert manifest["instrument_model_id"] == manifest["instrument_model"]["model_id"]
    assert manifest["identity"]["synthetic_test_only_inputs"] == [
        "synthetic_kinetics", "synthetic_optical_depth",
    ]
    assert manifest["identity"]["optical_depth_synthetic_test_only"] is True
    assert manifest["randomness"]["seed"] == 99
    assert manifest["randomness"]["rng_policy"] == "numpy_seed_sequence_child_per_exposure"
    assert manifest["randomness"]["per_exposure_seed_sequence"] is True
    assert "SeedSequence" in manifest["randomness"]["seed_derivation"]
    expected_seeds = [
        int(np.random.SeedSequence([99, index]).generate_state(1, dtype=np.uint32)[0])
        for index in range(2)
    ]
    assert [item["seed"] for item in manifest["exposures"]] == expected_seeds
    assert [item.seed for item in fine.exposures] == expected_seeds
    assert fine.exposures[0].seed != fine.exposures[1].seed
    assert manifest["exposures"][0]["instrument_model"]["exposure_s"] == pytest.approx(0.5)
    validated = validate_coupled_cr_timeline_artifact(tmp_path / "timeline")
    assert validated.state_ids == ("g", "e")
    assert validated.sample_count == 7 and validated.exposure_count == 2
    with pytest.raises(FileExistsError):
        write_coupled_cr_timeline_artifact(fine, tmp_path / "timeline")
    manifest["array_sha256"]["sample_times_s"] = "sha256:" + "0" * 64
    written.manifest_path.write_text(json.dumps(manifest), encoding="utf-8", newline="\n")
    with pytest.raises(ValueError, match="array digest mismatch"):
        validate_coupled_cr_timeline_artifact(tmp_path / "timeline")


def test_timeline_rejects_invalid_schedules_samples_and_windows() -> None:
    data = _dataset()
    with pytest.raises(ValueError, match="strictly increasing"):
        run_coupled_cr_timeline(data, **_common(sample_times_s=(0.0, 0.5, 0.5)))
    with pytest.raises(ValueError, match="exceeds total"):
        run_coupled_cr_timeline(data, **_common(sample_times_s=(0.0, 1.6)))
    with pytest.raises(ValueError, match="overlapping exposure window"):
        run_coupled_cr_timeline(data, **_common(exposures=(
            CoupledCRExposureWindow(0.0, 0.8), CoupledCRExposureWindow(0.5, 1.0),
        )))
    with pytest.raises(ValueError, match="invalid or overlapping exposure window"):
        run_coupled_cr_timeline(data, **_common(exposures=(
            CoupledCRExposureWindow(0.0, 2.0),
        )))
    with pytest.raises(ValueError, match="positive and finite"):
        run_coupled_cr_timeline(data, **_common(periods=(CoupledCRPeriod(2.0, 1.0e17, 0.0),)))


def test_timeline_archive_validator_rejects_identity_instrument_and_seed_tampering(
    tmp_path: Path,
) -> None:
    data = _dataset()
    fine = run_coupled_cr_timeline(data, **_common(seed=99))
    written = write_coupled_cr_timeline_artifact(fine, tmp_path / "timeline-tamper")
    original = json.loads(written.manifest_path.read_text(encoding="utf-8"))

    def _write(payload: dict[str, object]) -> None:
        written.manifest_path.write_text(
            json.dumps(payload), encoding="utf-8", newline="\n",
        )

    # Synthetic archive with external identity carrying test-only flags is rejected.
    external = json.loads(json.dumps(original))
    external["origin"] = "external"
    external["status"] = "admitted_local_simulation_only"
    external["synthetic_test_only"] = False
    _write(external)
    with pytest.raises(ValueError, match="external timeline must not declare test-only"):
        validate_coupled_cr_timeline_artifact(tmp_path / "timeline-tamper")

    # Synthetic archive missing synthetic kinetics identity is rejected.
    missing = json.loads(json.dumps(original))
    missing["identity"]["synthetic_test_only_inputs"] = ["synthetic_optical_depth"]
    _write(missing)
    with pytest.raises(ValueError, match="synthetic timeline must declare synthetic kinetics"):
        validate_coupled_cr_timeline_artifact(tmp_path / "timeline-tamper")

    # Randomness policy and per-exposure derived seed must match recorded derivation.
    policy = json.loads(json.dumps(original))
    policy["randomness"]["rng_policy"] = "numpy_seed_sequence_per_exposure"
    _write(policy)
    with pytest.raises(ValueError, match="randomness/replay contract"):
        validate_coupled_cr_timeline_artifact(tmp_path / "timeline-tamper")

    seed_tamper = json.loads(json.dumps(original))
    seed_tamper["exposures"][0]["seed"] = 99
    _write(seed_tamper)
    with pytest.raises(ValueError, match="does not match recorded derivation"):
        validate_coupled_cr_timeline_artifact(tmp_path / "timeline-tamper")

    # Instrument model payload identity and exposure contract are checked.
    instrument = json.loads(json.dumps(original))
    instrument["instrument_model"]["pixel_count"] = 31
    _write(instrument)
    with pytest.raises(ValueError, match="instrument model identity"):
        validate_coupled_cr_timeline_artifact(tmp_path / "timeline-tamper")

    exposure_model = json.loads(json.dumps(original))
    exposure_model["exposures"][0]["instrument_model"]["exposure_s"] = 0.6
    _write(exposure_model)
    with pytest.raises(ValueError, match="exposure instrument model identity"):
        validate_coupled_cr_timeline_artifact(tmp_path / "timeline-tamper")

    _write(original)
    validate_coupled_cr_timeline_artifact(tmp_path / "timeline-tamper")

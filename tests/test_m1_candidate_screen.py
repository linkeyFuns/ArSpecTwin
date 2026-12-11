"""Synthetic-only line-set screen and Fisher comparison tests."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from pathlib import Path

import numpy as np
import pytest
import yaml
from typer.testing import CliRunner

from arspectwin.cli import app
from arspectwin.identifiability import M1CandidateScreenConfig, screen_m1_line_candidates
from arspectwin.instrument import (
    GaussianLineInstrumentOperator,
    build_generic_silicon_oes_model,
    simulate_general_spectrometer,
)
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.spectra import atomic_m1_line_radiance, atomic_m1_spectrum


def _test_only_inputs():  # type: ignore[no-untyped-def]
    source = SourceRecord(
        source_id="synthetic-candidate-test-only", source_version="test-only",
        access_date=date(2026, 9, 15), source_hash="sha256:" + "0" * 64,
        license_status=LicenseStatus.REVIEWED,
    )
    levels = (
        AtomicLevel(level_id="lower", species="synthetic test only", display_name="lower",
                    energy_eV=10.0, degeneracy=1, source_id=source.source_id),
        AtomicLevel(level_id="u1", species="synthetic test only", display_name="u1",
                    energy_eV=12.0, degeneracy=3, source_id=source.source_id),
        AtomicLevel(level_id="u2", species="synthetic test only", display_name="u2",
                    energy_eV=13.0, degeneracy=5, source_id=source.source_id),
    )
    transitions = (
        Transition(transition_id="weak-u1", upper_level_id="u1", lower_level_id="lower",
                   wavelength_nm=700.0, wavelength_medium=WavelengthMedium.AIR,
                   observed_wavelength_nm=700.0,
                   einstein_a_s=1e7, source_id=source.source_id),
        Transition(transition_id="strong-u1", upper_level_id="u1", lower_level_id="lower",
                   wavelength_nm=702.0, wavelength_medium=WavelengthMedium.AIR,
                   observed_wavelength_nm=702.0,
                   einstein_a_s=2e7, source_id=source.source_id),
        Transition(transition_id="u2", upper_level_id="u2", lower_level_id="lower",
                   wavelength_nm=750.0, wavelength_medium=WavelengthMedium.AIR,
                   observed_wavelength_nm=750.0,
                   einstein_a_s=3e7, source_id=source.source_id),
    )
    snapshot = AtomicSnapshot(
        schema_version="1.0.0", snapshot_id="synthetic-candidate-test-only",
        sources=(source,), levels=levels, transitions=transitions,
    )
    instrument = build_generic_silicon_oes_model(
        exposure_s=0.1, conversion_counts_m2_sr_per_joule=1e8,
        ilsf_fwhm_m=0.5e-9, dark_rate_counts_s=0.0,
        read_noise_std_counts=3.0, full_well_counts=1e6,
        wavelength_min_m=650e-9, wavelength_max_m=800e-9, pixel_count=600,
    )
    return snapshot, instrument


def _screen(snapshot, instrument, baseline=None, **overrides):  # type: ignore[no-untyped-def]
    settings = {
        "reference_excitation_temperature_eV": 1.5,
        "total_upper_column_density_m2": 1e10,
        "intrinsic_gaussian_sigma_m": 0.08e-9,
        "coverage_min_m": 650e-9,
        "coverage_max_m": 800e-9,
        "line_window_half_width_m": 1.5e-9,
        "minimum_fit_pixels": 10,
        "minimum_separation_local_fwhm": 2.0,
    }
    settings.update(overrides)
    return screen_m1_line_candidates(
        snapshot,
        (snapshot.transitions[0], snapshot.transitions[2]) if baseline is None else baseline,
        snapshot.transitions,
        instrument,
        **settings,
    )


def test_screen_preserves_upper_set_and_compares_bright_alternative() -> None:
    snapshot, instrument = _test_only_inputs()
    result = _screen(snapshot, instrument)
    assert result.status == "evaluated"
    assert result.candidate_build.status == "built"
    assert {line.upper_level_id for line in result.candidate_build.selected_transitions} == {
        "u1", "u2",
    }
    assert {line.transition_id for line in result.candidate_build.selected_transitions} == {
        "strong-u1", "u2",
    }
    assert len(result.candidate_build.pool_records) == 3
    assert sum(record.status == "selected" for record in result.candidate_build.pool_records) == 2
    assert [record.set_id for record in result.set_records] == [
        "baseline", "nominal_bright_isolated",
    ]
    assert all(record.status == "success" for record in result.set_records)
    assert all(record.fisher_point is not None for record in result.set_records)
    assert result.set_records[0].energy_audit is not None
    assert result.set_records[1].energy_audit is not None
    assert result.set_records[0].energy_audit.upper_energy_span_eV == (
        result.set_records[1].energy_audit.upper_energy_span_eV
    )
    assert result.set_records[0].fisher_point.peak_signal_to_noise is not None
    assert result.set_records[1].fisher_point.peak_signal_to_noise is not None
    assert result.set_records[0].fisher_point.sigma_ln_excitation_temperature is not None
    assert result.set_records[1].fisher_point.sigma_ln_excitation_temperature is not None
    assert result.set_records[1].fisher_point.sigma_ln_excitation_temperature < (
        result.set_records[0].fisher_point.sigma_ln_excitation_temperature
    )
    assert result.source_records == snapshot.sources


def test_alternate_set_fast_count_backend_agrees_with_cpu_golden_tolerance() -> None:
    snapshot, instrument = _test_only_inputs()
    result = _screen(snapshot, instrument)
    candidate = result.candidate_build.selected_transitions
    wavelength_m = np.linspace(650e-9, 800e-9, 30_001)
    intrinsic = atomic_m1_spectrum(
        snapshot, candidate, wavelength_m,
        total_upper_column_density_m2=1e10,
        excitation_temperature_eV=1.5,
        gaussian_sigma_m=0.08e-9,
        lorentz_hwhm_m=0.0,
        wavelength_medium=instrument.wavelength_medium,
    )
    cpu = simulate_general_spectrometer(
        intrinsic.wavelength_m, intrinsic.spectral_density_W_m2_sr_m,
        instrument, rng=None, cosmic_ray_probability=0.0,
        wavelength_medium=instrument.wavelength_medium,
    ).expected_linear_counts
    operator = GaussianLineInstrumentOperator.from_model(
        instrument, [line.wavelength_nm * 1e-9 for line in candidate]
    )
    lines = atomic_m1_line_radiance(
        snapshot, candidate,
        total_upper_column_density_m2=1e10,
        excitation_temperature_eV=1.5,
    )
    fast = operator.expected_linear_counts(
        lines.integrated_line_radiance_W_m2_sr, 0.08e-9
    )
    active = cpu > 1.0
    assert np.linalg.norm(fast - cpu) / np.linalg.norm(cpu) < 1e-3
    assert np.max(np.abs(fast[active] - cpu[active]) / cpu[active]) < 7e-3


def test_resolution_ablation_preserves_blocked_candidate_and_all_pool_rows() -> None:
    snapshot, instrument = _test_only_inputs()
    wide = replace(instrument, ilsf_fwhm_m=np.array([3e-9, 3e-9]))
    result = _screen(
        snapshot, wide,
        baseline=snapshot.transitions,
        minimum_separation_local_fwhm=2.0,
    )
    assert result.status == "blocked"
    assert result.candidate_build.status == "blocked"
    assert result.candidate_build.reason_code == "insufficient_isolated_lines"
    assert len(result.candidate_build.pool_records) == 3
    assert sum(
        record.status == "rejected_proximity" for record in result.candidate_build.pool_records
    ) == 1
    assert len(result.candidate_build.selected_transitions) == 2
    assert len(result.set_records) == 2
    assert result.set_records[1].status == "blocked"


def test_saturation_ablation_preserves_each_rejected_line() -> None:
    snapshot, instrument = _test_only_inputs()
    low_well = replace(instrument, full_well_counts=100.0)
    result = _screen(snapshot, low_well)
    assert result.status == "blocked"
    assert result.candidate_build.reason_code == "upper_group_no_isolated_line"
    assert len(result.candidate_build.pool_records) == 3
    assert all(
        record.status == "rejected_saturation"
        for record in result.candidate_build.pool_records
    )
    assert len(result.set_records) == 2


def test_upper_set_mismatch_is_blocked_not_compared_at_different_normalizations() -> None:
    snapshot, instrument = _test_only_inputs()
    result = _screen(snapshot, instrument, baseline=snapshot.transitions[:2])
    assert result.status == "blocked"
    assert result.reason_code == "upper_level_set_mismatch"
    assert len(result.set_records) == 2
    assert all(record.fisher_point is None for record in result.set_records)


def test_screen_rejects_unreviewed_performance_backend_modes_without_fallback() -> None:
    snapshot, instrument = _test_only_inputs()
    nonflat = replace(instrument, response=np.array([1.0, 0.8]))
    result = _screen(snapshot, nonflat)
    assert result.status == "blocked"
    assert result.candidate_build.status == "blocked"
    assert result.candidate_build.reason_code == "unsupported_instrument_backend"
    assert len(result.candidate_build.pool_records) == 3
    assert all(record.status == "not_evaluated" for record in result.candidate_build.pool_records)
    assert len(result.set_records) == 2


def _test_only_screen_config() -> dict[str, object]:
    return {
        "schema_version": "1.0.0",
        "screen_id": "synthetic-candidate-screen-test-only",
        "validation_status": "software_test_only_not_experimental",
        "reference_excitation_temperature_eV": 1.5,
        "total_upper_column_density_m2": 1e10,
        "intrinsic_gaussian_sigma_m": 0.08e-9,
        "coverage_min_nm": 650.0,
        "coverage_max_nm": 800.0,
        "line_window_half_width_m": 1.5e-9,
        "minimum_fit_pixels": 10,
        "minimum_separation_local_fwhm": 2.0,
    }


def test_candidate_screen_config_requires_explicit_finite_domains() -> None:
    payload = _test_only_screen_config()
    M1CandidateScreenConfig.model_validate(payload)
    with pytest.raises(ValueError, match="coverage maximum"):
        M1CandidateScreenConfig.model_validate({**payload, "coverage_max_nm": 600.0})
    with pytest.raises(ValueError, match="greater than 0"):
        M1CandidateScreenConfig.model_validate({
            **payload, "reference_excitation_temperature_eV": 0.0,
        })


def test_cli_runs_test_only_screen_and_reports_hashes(tmp_path: Path) -> None:
    snapshot, _ = _test_only_inputs()
    config_path = tmp_path / "screen-test-only.yaml"
    atomic_path = tmp_path / "atomic-test-only.yaml"
    selection_path = tmp_path / "selection-test-only.yaml"
    instrument_path = tmp_path / "instrument-test-only.yaml"
    config_path.write_text(yaml.safe_dump(_test_only_screen_config()), encoding="utf-8")
    atomic_path.write_text(
        yaml.safe_dump(snapshot.model_dump(mode="json")), encoding="utf-8"
    )
    selection_path.write_text(yaml.safe_dump({
        "schema_version": "1.0.0",
        "selection_id": "synthetic-baseline-test-only",
        "source_snapshot_id": snapshot.snapshot_id,
        "review_status": "synthetic_test_only",
        "nominal_ilsf_fwhm_nm": 0.5,
        "minimum_separation_fwhm": 2.0,
        "lines": [
            {"observed_wavelength_nm": line.wavelength_nm,
             "role": "synthetic-test", "rationale": "test only"}
            for line in (snapshot.transitions[0], snapshot.transitions[2])
        ],
    }), encoding="utf-8")
    instrument_path.write_text(yaml.safe_dump({
        "schema_version": "1.0.0",
        "model_id": "synthetic-instrument-test-only",
        "simulation_assumption_only": True,
        "wavelength_medium": "air",
        "wavelength_min_nm": 650.0,
        "wavelength_max_nm": 800.0,
        "pixel_count": 600,
        "ilsf_wavelength_nm": [650.0, 800.0],
        "ilsf_fwhm_nm": [0.5, 0.5],
        "ilsf_lorentz_fraction": [0.0, 0.0],
        "response_wavelength_nm": [650.0, 800.0],
        "relative_response": [1.0, 1.0],
        "exposure_s": 0.1,
        "conversion_counts_m2_sr_per_joule": 1e8,
        "dark_rate_counts_s": 0.0,
        "read_noise_std_counts": 3.0,
        "full_well_counts": 1e6,
        "adc_bits": 16,
        "nonlinearity_curvature": 0.0,
    }), encoding="utf-8")
    result = CliRunner().invoke(app, [
        "model", "screen-m1-lines", str(config_path), str(atomic_path),
        str(selection_path), str(instrument_path),
    ])
    assert result.exit_code == 0, result.output
    assert "status: evaluated; simulation assumptions only" in result.output
    assert "baseline: success" in result.output
    assert "nominal_bright_isolated: success" in result.output
    assert "pool selected: 2; rejected proximity: 0" in result.output
    assert "config file hash: sha256:" in result.output
    assert "rights: reviewed" in result.output
    instrument_payload = yaml.safe_load(instrument_path.read_text(encoding="utf-8"))
    instrument_payload["relative_response"] = [1.0, 0.8]
    instrument_path.write_text(yaml.safe_dump(instrument_payload), encoding="utf-8")
    blocked = CliRunner().invoke(app, [
        "model", "screen-m1-lines", str(config_path), str(atomic_path),
        str(selection_path), str(instrument_path),
    ])
    assert blocked.exit_code == 1
    assert "status: blocked; simulation assumptions only" in blocked.output
    assert "pool selected: 0; rejected proximity: 0" in blocked.output
    assert "not evaluated: 3" in blocked.output
    assert "scientific or experimental winner: not evaluated" in blocked.output

"""Synthetic-only physics/design tests; no external atomic or calibration values."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from pathlib import Path

import numpy as np
import pytest
import yaml
from typer.testing import CliRunner

from arspectwin.cli import app
from arspectwin.identifiability import audit_m1_line_selection
from arspectwin.instrument import GeneralSpectrometerModel
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)


def _synthetic_design() -> tuple[AtomicSnapshot, GeneralSpectrometerModel]:
    source = SourceRecord(
        source_id="synthetic-line-design-test-only",
        source_version="test-only-v1",
        access_date=date(2026, 9, 15),
        source_hash="sha256:" + "0" * 64,
        license_status=LicenseStatus.REVIEWED,
    )
    levels = (
        AtomicLevel(level_id="l1", species="synthetic test only", display_name="l1",
                    energy_eV=10.0, degeneracy=1, source_id=source.source_id),
        AtomicLevel(level_id="l2", species="synthetic test only", display_name="l2",
                    energy_eV=10.1, degeneracy=1, source_id=source.source_id),
        AtomicLevel(level_id="u1", species="synthetic test only", display_name="u1",
                    energy_eV=12.0, degeneracy=3, source_id=source.source_id),
        AtomicLevel(level_id="u2", species="synthetic test only", display_name="u2",
                    energy_eV=13.0, degeneracy=5, source_id=source.source_id),
    )
    transitions = (
        Transition(transition_id="a", upper_level_id="u1", lower_level_id="l1",
                   wavelength_nm=700.0, wavelength_medium=WavelengthMedium.AIR,
                   observed_wavelength_nm=700.0,
                   einstein_a_s=2.0, source_id=source.source_id),
        Transition(transition_id="b", upper_level_id="u1", lower_level_id="l2",
                   wavelength_nm=701.0, wavelength_medium=WavelengthMedium.AIR,
                   observed_wavelength_nm=701.0,
                   einstein_a_s=1.0, source_id=source.source_id),
        Transition(transition_id="c", upper_level_id="u2", lower_level_id="l1",
                   wavelength_nm=750.0, wavelength_medium=WavelengthMedium.AIR,
                   observed_wavelength_nm=750.0,
                   einstein_a_s=3.0, source_id=source.source_id),
    )
    snapshot = AtomicSnapshot(
        schema_version="1.0.0", snapshot_id="synthetic-design-test-only",
        sources=(source,), levels=levels, transitions=transitions,
    )
    model = GeneralSpectrometerModel(
        model_id="synthetic-spectrometer-test-only",
        wavelength_medium=WavelengthMedium.AIR,
        pixel_edges_m=np.linspace(650e-9, 850e-9, 801),
        ilsf_wavelength_m=np.array([650e-9, 850e-9]),
        ilsf_fwhm_m=np.array([0.5e-9, 0.5e-9]),
        ilsf_lorentz_fraction=np.zeros(2),
        response_wavelength_m=np.array([650e-9, 850e-9]),
        response=np.ones(2),
        exposure_s=0.1,
        conversion_counts_m2_sr_per_joule=1.0,
        dark_rate_counts_s=0.0,
        read_noise_std_counts=0.0,
        full_well_counts=1e6,
        adc_bits=16,
    )
    return snapshot, model


def test_branching_lines_do_not_create_extra_excitation_energy_contrast() -> None:
    snapshot, instrument = _synthetic_design()
    audit = audit_m1_line_selection(
        snapshot, snapshot.transitions, instrument,
        reference_excitation_temperature_eV=2.0,
    )
    assert audit.line_count == 3
    assert audit.unique_upper_level_count == 2
    assert audit.independent_energy_contrast_count == 1
    assert audit.branching_redundancy_count == 1
    assert audit.branch_families == (("u1", ("a", "b")),)
    assert audit.upper_energy_span_eV == pytest.approx(1.0)
    assert audit.energy_span_over_reference_excitation_temperature == pytest.approx(0.5)
    assert audit.temperature_contrast_status == "available_nominal_model_only"
    assert audit.closest_adjacent_pair is not None
    assert audit.closest_adjacent_pair.shorter_wavelength_transition_id == "a"
    assert audit.closest_adjacent_pair.longer_wavelength_transition_id == "b"
    assert audit.closest_adjacent_pair.separation_over_local_ilsf_fwhm == pytest.approx(2.0)
    assert audit.closest_adjacent_pair.separation_over_local_pixel_width == pytest.approx(4.0)
    assert audit.adjacent_pairs_closer_than_one_fwhm == 0
    assert audit.source_records == snapshot.sources


def test_resolution_ablation_changes_pair_flag_but_not_energy_leverage() -> None:
    snapshot, instrument = _synthetic_design()
    coarser = replace(instrument, ilsf_fwhm_m=np.array([2e-9, 2e-9]))
    original = audit_m1_line_selection(
        snapshot, snapshot.transitions, instrument,
        reference_excitation_temperature_eV=2.0,
    )
    ablated = audit_m1_line_selection(
        snapshot, snapshot.transitions, coarser,
        reference_excitation_temperature_eV=2.0,
    )
    assert ablated.closest_adjacent_pair is not None
    assert ablated.closest_adjacent_pair.separation_over_local_ilsf_fwhm == pytest.approx(0.5)
    assert ablated.adjacent_pairs_closer_than_one_fwhm == 1
    assert ablated.independent_energy_contrast_count == original.independent_energy_contrast_count


def test_single_upper_level_cannot_constrain_excitation_slope() -> None:
    snapshot, instrument = _synthetic_design()
    audit = audit_m1_line_selection(
        snapshot, snapshot.transitions[:2], instrument,
        reference_excitation_temperature_eV=2.0,
    )
    assert audit.unique_upper_level_count == 1
    assert audit.independent_energy_contrast_count == 0
    assert audit.temperature_contrast_status == "unavailable_single_upper_energy"


def test_audit_rejects_wrong_medium_out_of_range_and_invalid_reference() -> None:
    snapshot, instrument = _synthetic_design()
    with pytest.raises(ValueError, match="wavelength medium"):
        audit_m1_line_selection(
            snapshot, snapshot.transitions,
            replace(instrument, wavelength_medium=WavelengthMedium.VACUUM),
            reference_excitation_temperature_eV=2.0,
        )
    with pytest.raises(ValueError, match="pixel and ILSF domain"):
        audit_m1_line_selection(
            snapshot, snapshot.transitions,
            replace(instrument, pixel_edges_m=np.linspace(710e-9, 850e-9, 801)),
            reference_excitation_temperature_eV=2.0,
        )
    with pytest.raises(ValueError, match="reference excitation temperature"):
        audit_m1_line_selection(
            snapshot, snapshot.transitions, instrument,
            reference_excitation_temperature_eV=0.0,
        )


def test_cli_audits_test_only_selection_with_file_hashes(tmp_path: Path) -> None:
    snapshot, _ = _synthetic_design()
    atomic_path = tmp_path / "test-only-atomic.yaml"
    selection_path = tmp_path / "test-only-selection.yaml"
    instrument_path = tmp_path / "test-only-instrument.yaml"
    atomic_path.write_text(
        yaml.safe_dump(snapshot.model_dump(mode="json")), encoding="utf-8"
    )
    selection_path.write_text(yaml.safe_dump({
        "schema_version": "1.0.0",
        "selection_id": "synthetic-design-test-only-selection",
        "source_snapshot_id": snapshot.snapshot_id,
        "review_status": "synthetic_test_only",
        "nominal_ilsf_fwhm_nm": 0.5,
        "minimum_separation_fwhm": 1.0,
        "lines": [
            {"observed_wavelength_nm": line.wavelength_nm,
             "role": "synthetic-test", "rationale": "test only"}
            for line in snapshot.transitions
        ],
    }), encoding="utf-8")
    instrument_path.write_text(yaml.safe_dump({
        "schema_version": "1.0.0",
        "model_id": "synthetic-spectrometer-test-only",
        "simulation_assumption_only": True,
        "wavelength_medium": "air",
        "wavelength_min_nm": 650.0,
        "wavelength_max_nm": 850.0,
        "pixel_count": 800,
        "ilsf_wavelength_nm": [650.0, 850.0],
        "ilsf_fwhm_nm": [0.5, 0.5],
        "ilsf_lorentz_fraction": [0.0, 0.0],
        "response_wavelength_nm": [650.0, 850.0],
        "relative_response": [1.0, 1.0],
        "exposure_s": 0.1,
        "conversion_counts_m2_sr_per_joule": 1.0,
        "dark_rate_counts_s": 0.0,
        "read_noise_std_counts": 0.0,
        "full_well_counts": 1e6,
        "adc_bits": 16,
        "nonlinearity_curvature": 0.0,
    }), encoding="utf-8")
    result = CliRunner().invoke(app, [
        "model", "audit-m1-lines", str(atomic_path), str(selection_path),
        str(instrument_path), "2.0",
    ])
    assert result.exit_code == 0, result.output
    assert "simulation design audit only" in result.output
    assert "upper levels: 2; independent energy contrasts: 1" in result.output
    assert "branching redundancy: 1" in result.output
    assert "atomic file hash: sha256:" in result.output
    assert "selection review: synthetic_test_only" in result.output

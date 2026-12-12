from __future__ import annotations

import json
from datetime import date
from math import log, sqrt
from pathlib import Path

import numpy as np
import pytest

from arspectwin.atomic.io import file_sha256
from arspectwin.instrument.config import load_general_spectrometer_config
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.simulate.ar_ii_population import (
    ar_ii_atomic_snapshot_sha256,
    load_ar_ii_external_population,
    predict_ar_ii_emission,
)
from arspectwin.simulate.scene import ArIISceneInput, SceneSource, SceneSpec, execute_scene
from arspectwin.spectra.lines import voigt_profile
from scripts.audit_ar_ii_lines import gaussian_window_fraction
from scripts.run_ar_ii_prescribed_state import PrescribedState


def test_window_fraction_matches_normalized_voigt_integral() -> None:
    fwhm_nm = 0.25
    offset_nm = -0.20412
    wavelength_nm = np.linspace(-fwhm_nm / 2.0, fwhm_nm / 2.0, 10001)
    sigma_nm = fwhm_nm / (2.0 * sqrt(2.0 * log(2.0)))
    numeric = np.trapezoid(
        voigt_profile(wavelength_nm, offset_nm, sigma_nm, 0.0), wavelength_nm,
    )
    analytic = gaussian_window_fraction(offset_nm, fwhm_nm)
    assert analytic == pytest.approx(numeric, rel=1e-8)
    assert analytic == gaussian_window_fraction(-offset_nm, fwhm_nm)


def test_prescribed_inventory_preserves_residuals_and_checks_partial_sum() -> None:
    state = PrescribedState(
        schema_version="ar-ii-prescribed-state/1",
        case_id="synthetic",
        population_origin="synthetic_assumption_only",
        source_reference="Arithmetic fixture",
        total_argon_density_m3=100.0,
        neutral_density_m3=80.0,
        ion_density_m3=19.0,
        electron_density_m3=20.0,
        line_of_sight_m=1.0,
        gaussian_sigma_nm=0.02,
        population_by_level_m3={"upper": 3.0},
    )
    assert state.inventory() == {
        "listed_ion_level_density_m3": 3.0,
        "unallocated_ion_density_m3": 16.0,
        "argon_nuclei_residual_m3": -1.0,
        "charge_number_residual_m3": -1.0,
    }
    overdrawn = state.model_copy(update={"population_by_level_m3": {"upper": 20.0}})
    with pytest.raises(ValueError, match="exceed the supplied ion density"):
        overdrawn.inventory()


@pytest.fixture
def external_input() -> tuple[AtomicSnapshot, dict]:
    atomic = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="synthetic-ar-ii",
        sources=(SourceRecord(
            source_id="fixture", source_version="1", access_date=date(2026, 12, 11),
            source_hash="sha256:" + "a" * 64, license_status=LicenseStatus.REVIEWED,
        ),),
        levels=(AtomicLevel(
            level_id="upper", display_name="upper", species="Ar II", energy_eV=15.0,
            degeneracy=2, source_id="fixture",
        ),),
        transitions=(),
    )
    return atomic, {
        "schema_version": "ar-ii-external-population/1",
        "case_id": "synthetic",
        "origin": "synthetic_assumption_only",
        "source_reference": "arithmetic test fixture",
        "atomic_snapshot_id": atomic.snapshot_id,
        "atomic_snapshot_sha256": ar_ii_atomic_snapshot_sha256(atomic),
        "total_argon_density_m3": 100.0,
        "neutral_density_m3": 80.0,
        "ion_density_m3": 20.0,
        "electron_density_m3": 20.0,
        "line_of_sight_m": 0.5,
        "levels": [{
            "source_state_id": "test-upper",
            "atomic_level_id": "upper",
            "mapping_evidence": "fixture explicit state identity",
            "number_density_m3": 5.0,
        }],
    }


def test_external_partial_population_and_charge_inventory(tmp_path, external_input) -> None:
    atomic, payload = external_input
    path = tmp_path / "input.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    digest = file_sha256(path)
    result = load_ar_ii_external_population(path, atomic, expected_sha256=digest)
    assert result.file_sha256 == digest
    assert result.population.column_populations_m2() == {"upper": 2.5}
    assert result.inventory.unallocated_ion_density_m3 == 15.0
    assert result.inventory.argon_nuclei_residual_m3 == 0
    assert result.inventory.charge_number_residual_m3 == 0
    path.write_text(json.dumps(payload) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256 hash mismatch"):
        load_ar_ii_external_population(path, atomic, expected_sha256=digest)


def test_scene_preserves_prescribed_ar_ii_spectrum_and_rejects_other_domains(
    tmp_path: Path, external_input: tuple[AtomicSnapshot, dict],
) -> None:
    template, payload = external_input
    atomic = AtomicSnapshot(
        schema_version=template.schema_version, snapshot_id=template.snapshot_id,
        sources=template.sources,
        levels=(*template.levels, AtomicLevel(
            level_id="lower", display_name="lower", species="Ar II", energy_eV=12,
            degeneracy=1, source_id="fixture",
        )),
        transitions=(Transition(
            transition_id="test-line", upper_level_id="upper", lower_level_id="lower",
            wavelength_nm=413, wavelength_medium=WavelengthMedium.AIR,
            einstein_a_s=1e6, source_id="fixture",
        ),),
    )
    path = tmp_path / "population.json"
    path.write_text(json.dumps({
        **payload, "atomic_snapshot_sha256": ar_ii_atomic_snapshot_sha256(atomic),
    }), encoding="utf-8")
    digest = file_sha256(path)
    bound = load_ar_ii_external_population(path, atomic, expected_sha256=digest)
    instrument = load_general_spectrometer_config(
        Path(__file__).resolve().parents[1]
        / "configs/instruments/generic_silicon_oes_ilsf_0p25nm_v0.1.0.yaml"
    )
    axis = np.linspace(*instrument.model.pixel_edges_m[[0, -1]], 45001)
    native = predict_ar_ii_emission(atomic, bound, instrument.model, axis, gaussian_sigma_m=2e-11)
    inputs = ArIISceneInput(
        atomic=atomic, state=bound, instrument=instrument.config, wavelength_m=axis,
        gaussian_sigma_m=2e-11,
    )
    spec = SceneSpec(
        run_id="a11f17a00001", sources=(SceneSource(role="population", sha256=digest),),
        wavelength_medium=WavelengthMedium.AIR, transfer="optically_thin",
        observation="array_expected_counts", evidence="simulation_assumption_only",
    )
    scene = execute_scene(spec, inputs)
    assert scene.population == (bound.population,)
    assert scene.capabilities.population_scope == "prescribed_partial"
    assert scene.emergent is scene.intrinsic
    np.testing.assert_array_equal(
        scene.intrinsic.spectral_density, native.intrinsic.spectral_density_W_m2_sr_m,
    )
    np.testing.assert_array_equal(
        scene.observation.expected_linear_counts, native.detector.expected_linear_counts,
    )
    with pytest.raises(ValueError, match="scene wavelength medium differs"):
        execute_scene(
            spec.model_copy(update={"wavelength_medium": WavelengthMedium.VACUUM}), inputs,
        )
    with pytest.raises(ValueError, match="observation"):
        SceneSpec.model_validate({**spec.model_dump(), "observation": "sr430"})
    mismatched_sources = (SceneSource(role="population", sha256="b" * 64),)
    with pytest.raises(ValueError, match="scene sources do not cover"):
        execute_scene(spec.model_copy(update={"sources": mismatched_sources}), inputs)


@pytest.mark.parametrize(("key", "value", "message"), [
    ("atomic_snapshot_sha256", "sha256:" + "b" * 64, "different atomic snapshot"),
    ("total_argon_density_m3", 101.0, "total argon density"),
    ("electron_density_m3", 21.0, "charge balance"),
    ("origin", "external_prescribed", "upstream artifact"),
    ("levels", [{
        "source_state_id": "unknown",
        "atomic_level_id": "unknown",
        "mapping_evidence": "fixture",
        "number_density_m3": 5.0,
    }], "unknown or non-Ar II"),
])
def test_external_population_rejects_invalid_bindings(
    tmp_path: Path, external_input, key, value, message,
) -> None:
    atomic, payload = external_input
    path = tmp_path / "input.json"
    path.write_text(json.dumps({**payload, key: value}), encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        load_ar_ii_external_population(path, atomic, expected_sha256=file_sha256(path))


def test_external_input_binds_reviewed_upstream_bytes(tmp_path: Path, external_input) -> None:
    atomic, payload = external_input
    upstream = tmp_path / "upstream.json"
    upstream.write_text('{"test-upper": 5}', encoding="utf-8")
    path = tmp_path / "input.json"
    path.write_text(json.dumps({
        **payload, "origin": "external_prescribed",
        "source_artifact": {
            "relative_path": upstream.name,
            "sha256": file_sha256(upstream),
            "version": "fixture-1",
            "rights": "restricted",
            "state_mapping_review_reference": "test fixture correspondence",
        },
    }), encoding="utf-8")
    digest = file_sha256(path)
    result = load_ar_ii_external_population(path, atomic, expected_sha256=digest)
    assert result.population.model == "external_prescribed"
    upstream.write_text('{"test-upper": 6}', encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256 hash mismatch"):
        load_ar_ii_external_population(path, atomic, expected_sha256=digest)

"""V0.11-B engine reliability: identity, archive contracts, RNG, replay and stability."""

from __future__ import annotations

import dataclasses
import json
from datetime import date
from pathlib import Path

import numpy as np
import pytest

from arspectwin.atomic.io import file_sha256
from arspectwin.atomic.kinetic_admission import (
    KineticAdmissionManifest,
    KineticArtifact,
    KineticSourceAdmission,
    load_admitted_kinetics,
)
from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticProcess,
    KineticSpecies,
)
from arspectwin.instrument.general import build_generic_silicon_oes_model
from arspectwin.kinetics.coupled_cr import (
    build_coupled_cr_system,
    evolve_coupled_cr,
    solve_coupled_cr_steady,
)
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.simulate.coupled_cr_forward import (
    CoupledCRPeriod,
    replay_coupled_cr_forward_artifact,
    run_coupled_cr_forward,
    validate_coupled_cr_forward_artifact,
    write_coupled_cr_forward_artifact,
)
from arspectwin.spectra.tau import load_optical_depth_json, synthetic_test_optical_depth

_SRC = "synthetic-v011b"


def _process(
    process_id: str,
    start: str,
    end: str,
    kind: str,
    values: tuple[float, ...] = (1.0, 1.0),
    *,
    grid: tuple[float, ...] = (1.0, 4.0),
    mechanism: str | None = None,
) -> KineticProcess:
    return KineticProcess.model_validate({
        "process_id": process_id,
        "from_level_id": start,
        "to_level_id": end,
        "kind": kind,
        "recombination_mechanism": mechanism,
        "quantity": "maxwellian_rate",
        "unit": "m3/s",
        "axis": "electron_temperature_eV",
        "grid_eV": grid,
        "density_grid_m3": (),
        "values": values,
        "source_id": _SRC,
    })


def _dataset(
    level_defs: tuple[tuple[str, float], ...] = (("g", 0.0), ("e", 2.0)),
    transition_defs: tuple[tuple[str, str, str, float], ...] = (("down", "e", "g", 1.0),),
    processes: tuple[KineticProcess, ...] | None = None,
) -> AtomicKineticDataset:
    if processes is None:
        processes = (
            _process("up", "g", "e", "excitation", (1.0e-17, 1.0e-17)),
            _process("down-kin", "e", "g", "deexcitation", (2.0e-17, 2.0e-17)),
        )
    energy = dict(level_defs)
    return AtomicKineticDataset(
        schema_version="atomic-kinetics/1",
        origin="synthetic",
        species=(KineticSpecies(
            species_id="synthetic-He", element="He", atomic_number=2, charge=0,
        ),),
        snapshot=AtomicSnapshot(
            schema_version="1.0.0",
            snapshot_id="synthetic-v011b",
            sources=(SourceRecord(
                source_id=_SRC, source_version="1", access_date=date(2026, 12, 21),
                source_hash="sha256:" + "a" * 64, license_status=LicenseStatus.REVIEWED,
            ),),
            levels=tuple(AtomicLevel(
                level_id=level_id, species="synthetic-He", energy_eV=value,
                degeneracy=1, display_name=level_id, source_id=_SRC,
            ) for level_id, value in level_defs),
            transitions=tuple(Transition(
                transition_id=key, upper_level_id=upper, lower_level_id=lower,
                wavelength_medium=WavelengthMedium.VACUUM,
                wavelength_nm=1239.841984 / (energy[upper] - energy[lower]),
                einstein_a_s=a_value, source_id=_SRC,
            ) for key, upper, lower, a_value in transition_defs),
        ),
        processes=processes,
    )


def _instrument(*, read_noise: float = 2.0):
    return build_generic_silicon_oes_model(
        exposure_s=1.0,
        conversion_counts_m2_sr_per_joule=1.0e7,
        ilsf_fwhm_m=0.1e-9,
        dark_rate_counts_s=0.5,
        read_noise_std_counts=read_noise,
        full_well_counts=1.0e9,
        wavelength_min_m=300.0e-9,
        wavelength_max_m=800.0e-9,
        pixel_count=32,
        adc_bits=32,
        wavelength_medium=WavelengthMedium.VACUUM,
    )


def _common(**extra: object) -> dict[str, object]:
    values: dict[str, object] = dict(
        process_ids=("up", "down-kin"),
        radiative_ids=("down",),
        periods=(CoupledCRPeriod(2.0, 1.0e17, duration_s=0.0),),
        mode="steady",
        totals_m3={"He": 1.0e18},
        wavelength_m=np.linspace(300.0e-9, 800.0e-9, 1001),
        wavelength_medium=WavelengthMedium.VACUUM,
        line_of_sight_m=0.1,
        gaussian_sigma_m=0.05e-9,
        lorentz_hwhm_m=0.01e-9,
        instrument_model=_instrument(),
    )
    values.update(extra)
    return values


def _external_admitted_fixture(
    tmp_path: Path, data: AtomicKineticDataset,
) -> tuple[object, Path]:
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "raw").mkdir()
    (tmp_path / "processed").mkdir()
    raw = tmp_path / "raw" / "original.txt"
    raw.write_text("synthetic external fixture", encoding="utf-8")
    payload = data.model_dump(mode="json")
    payload["origin"] = "external"
    payload["snapshot"]["sources"][0]["source_hash"] = file_sha256(raw)
    payload["mappings"] = [
        {
            "source_id": _SRC, "source_level_id": f"source-{level}",
            "candidates": (level,), "evidence": "synthetic identity",
            "review_reference": "synthetic review",
        }
        for level in ("g", "e")
    ]
    normalized = tmp_path / "processed" / "kinetic.json"
    normalized.write_text(
        AtomicKineticDataset.model_validate(payload).model_dump_json(), encoding="utf-8",
    )
    entry = KineticSourceAdmission(
        source_id=_SRC, version="1", citation="synthetic fixture",
        raw=KineticArtifact(path="raw/original.txt", sha256=file_sha256(raw)),
        authorization="approved_local_research",
        permission_reference="synthetic permission",
        scientific_review_reference="synthetic review",
    )
    manifest = KineticAdmissionManifest(
        schema_version="kinetic-admission/1",
        sources=(entry,),
        normalized=KineticArtifact(path="processed/kinetic.json", sha256=file_sha256(normalized)),
        conversion_reference="synthetic conversion",
        required_process_ids=("up", "down-kin"),
        required_radiative_ids=("down",),
    )
    receipt = tmp_path / "manifest.json"
    receipt.write_text(manifest.model_dump_json(), encoding="utf-8")
    admitted = load_admitted_kinetics(
        receipt, data_root=tmp_path, expected_manifest_sha256=file_sha256(receipt),
    )
    return admitted, receipt


def test_b01_identity_propagation_and_mixed_external_synthetic_rejection(tmp_path: Path) -> None:
    data = _dataset()
    synthetic_result = run_coupled_cr_forward(data, **_common())
    assert synthetic_result.synthetic_test_only is True
    assert set(synthetic_result.synthetic_test_only_inputs) == {
        "synthetic_kinetics", "synthetic_optical_depth",
    }
    assert synthetic_result.optical_depth_synthetic_test_only is True
    written = write_coupled_cr_forward_artifact(synthetic_result, tmp_path / "syn")
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert manifest["status"] == "synthetic_software_test_only"
    assert set(manifest["identity"]["synthetic_test_only_inputs"]) == {
        "synthetic_kinetics", "synthetic_optical_depth",
    }
    assert validate_coupled_cr_forward_artifact(tmp_path / "syn").contract_verified

    admitted, _ = _external_admitted_fixture(tmp_path / "admitted", data)
    wavelength = np.linspace(300.0e-9, 800.0e-9, 1001)
    synthetic_tau = synthetic_test_optical_depth(
        wavelength, wavelength_medium=WavelengthMedium.VACUUM, scale=0.0,
        confirm_test_only=True,
    )
    with pytest.raises(ValueError, match="external kinetics cannot be combined"):
        run_coupled_cr_forward(admitted, **_common(optical_depth=synthetic_tau))
    tau_path = tmp_path / "external-tau.json"
    tau_path.write_text(json.dumps({
        "schema_version": "1.0.0",
        "wavelength_medium": "vacuum",
        "wavelength_m": wavelength.tolist(),
        "optical_depth": np.zeros_like(wavelength).tolist(),
    }), encoding="utf-8")
    derived_tau = load_optical_depth_json(
        tau_path,
        expected_sha256=file_sha256(tau_path),
        source_id="derived-zero-tau",
        wavelength_medium=WavelengthMedium.VACUUM,
    )
    external_result = run_coupled_cr_forward(admitted, **_common(optical_depth=derived_tau))
    assert external_result.synthetic_test_only is False
    assert external_result.synthetic_test_only_inputs == ()
    external_written = write_coupled_cr_forward_artifact(external_result, tmp_path / "ext")
    external_manifest = json.loads(external_written.manifest_path.read_text(encoding="utf-8"))
    assert external_manifest["status"] == "admitted_local_simulation_only"
    assert external_manifest["identity"]["synthetic_test_only_inputs"] == []
    assert validate_coupled_cr_forward_artifact(tmp_path / "ext").contract_verified
    external_manifest["identity"]["synthetic_test_only_inputs"] = ["synthetic_kinetics"]
    external_written.manifest_path.write_text(
        json.dumps(external_manifest), encoding="utf-8", newline="\n",
    )
    with pytest.raises(ValueError, match="external archive must not declare test-only"):
        validate_coupled_cr_forward_artifact(tmp_path / "ext")


def test_b02_coordinate_contract_array_digests_and_legacy_compatibility(
    tmp_path: Path,
) -> None:
    data = _dataset()
    result = run_coupled_cr_forward(data, **_common())
    written = write_coupled_cr_forward_artifact(result, tmp_path / "artifact")
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert manifest["schema_version"] == "1.1.0"
    assert manifest["wavelength_medium"] == "vacuum"
    assert manifest["photon_energy_convention"] == "hc_over_tabulated_wavelength"
    assert manifest["spectral_density_unit"] == "per_metre"
    assert manifest["spectral_radiance_unit"] == "W m-2 sr-1 m-1"
    assert manifest["time_unit"] == "s"
    assert manifest["population_unit"] == "m-3"
    assert manifest["instrument_model"]["model_id"] == manifest["instrument_model_id"]
    assert manifest["instrument_model"]["pixel_count"] == 32
    assert len(manifest["array_sha256"]) == 14
    validated = validate_coupled_cr_forward_artifact(tmp_path / "artifact")
    assert validated.contract_verified and validated.coordinates_verified
    assert validated.instrument_identity_verified and not validated.legacy_archive

    tampered = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    tampered["time_unit"] = "ms"
    written.manifest_path.write_text(json.dumps(tampered), encoding="utf-8", newline="\n")
    with pytest.raises(ValueError, match="coordinate/unit contract"):
        validate_coupled_cr_forward_artifact(tmp_path / "artifact")
    written.manifest_path.write_text(
        json.dumps(manifest), encoding="utf-8", newline="\n",
    )
    arrays_original = written.arrays_path.read_bytes()
    # Build an explicit legacy 1.0.0 view of the same array file without rewriting arrays.
    legacy = {
        key: manifest[key]
        for key in (
            "status", "origin", "mode", "synthetic_test_only", "scientific_validation",
            "production_model_release", "state_ids", "state_basis_sha256",
            "admission_sha256", "boundary", "selected_process_ids",
            "selected_radiative_ids", "selected_transition_ids", "process_records",
            "electron_conditions", "relative_residual", "max_element_conservation_error",
            "forward_conservation", "saturated_pixel_count", "bad_pixel_count",
            "arrays_file_sha256",
        )
    }
    legacy["schema_version"] = "1.0.0"
    written.manifest_path.write_text(json.dumps(legacy), encoding="utf-8", newline="\n")
    legacy_validated = validate_coupled_cr_forward_artifact(tmp_path / "artifact")
    assert legacy_validated.legacy_archive and not legacy_validated.contract_verified
    assert not legacy_validated.coordinates_verified
    assert written.arrays_path.read_bytes() == arrays_original
    assert json.loads(written.manifest_path.read_text(encoding="utf-8")) == legacy

    written.manifest_path.write_text(
        json.dumps(manifest), encoding="utf-8", newline="\n",
    )
    written.arrays_path.unlink()
    with pytest.raises(ValueError, match="missing or unreadable"):
        validate_coupled_cr_forward_artifact(tmp_path / "artifact")


def test_b03_rng_seed_replay_and_deterministic_modes(tmp_path: Path) -> None:
    data = _dataset()
    deterministic_a = run_coupled_cr_forward(data, **_common())
    deterministic_b = run_coupled_cr_forward(data, **_common())
    np.testing.assert_array_equal(
        deterministic_a.forward.instrument_observation.expected_linear_counts,
        deterministic_b.forward.instrument_observation.expected_linear_counts,
    )
    np.testing.assert_array_equal(
        deterministic_a.forward.instrument_observation.counts,
        deterministic_b.forward.instrument_observation.counts,
    )
    assert deterministic_a.seed is None
    assert deterministic_a.rng_policy == "deterministic_no_rng"

    seeded_a = run_coupled_cr_forward(data, **_common(seed=1234))
    seeded_b = run_coupled_cr_forward(data, **_common(seed=1234))
    seeded_c = run_coupled_cr_forward(data, **_common(seed=1235))
    obs_a = seeded_a.forward.instrument_observation
    obs_b = seeded_b.forward.instrument_observation
    obs_c = seeded_c.forward.instrument_observation
    assert obs_a is not None and obs_b is not None and obs_c is not None
    np.testing.assert_array_equal(obs_a.expected_linear_counts, obs_b.expected_linear_counts)
    np.testing.assert_array_equal(obs_a.counts, obs_b.counts)
    np.testing.assert_array_equal(obs_a.expected_linear_counts, obs_c.expected_linear_counts)
    assert not np.array_equal(obs_a.counts, obs_c.counts)
    assert seeded_a.rng_policy == "numpy_default_rng_single_stream"

    written = write_coupled_cr_forward_artifact(seeded_a, tmp_path / "seeded")
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert manifest["randomness"]["seed"] == 1234
    assert manifest["randomness"]["sampled_counts_stochastic"] is True
    assert manifest["randomness"]["expected_observation_deterministic"] is True
    assert validate_coupled_cr_forward_artifact(tmp_path / "seeded").contract_verified


def test_b04_numerical_replay_and_negative_archives(tmp_path: Path) -> None:
    data = _dataset()
    options = _common(seed=77)
    result = run_coupled_cr_forward(data, **options)
    written = write_coupled_cr_forward_artifact(result, tmp_path / "artifact")
    replay_options = dict(options)
    replay_options.pop("seed")
    audit = replay_coupled_cr_forward_artifact(
        data, tmp_path / "artifact", seed=77, **replay_options,
    )
    assert audit.file_integrity_verified and audit.contract_verified
    assert audit.numerical_replay_verified and not audit.legacy_archive
    assert audit.max_population_abs_error == 0.0
    assert audit.max_count_abs_error == 0.0

    with pytest.raises(ValueError, match="replay seed differs"):
        replay_coupled_cr_forward_artifact(
            data, tmp_path / "artifact", seed=78, **replay_options,
        )
    changed_period = dict(replay_options)
    changed_period["periods"] = (CoupledCRPeriod(2.5, 2.0e17, duration_s=0.0),)
    with pytest.raises(ValueError, match="numerical replay mismatch|outside declared"):
        replay_coupled_cr_forward_artifact(
            data, tmp_path / "artifact", seed=77, **changed_period,
        )
    changed_model = dict(replay_options)
    changed_model["instrument_model"] = _instrument(read_noise=3.0)
    with pytest.raises(ValueError, match="instrument model differs"):
        replay_coupled_cr_forward_artifact(
            data, tmp_path / "artifact", seed=77, **changed_model,
        )
    other_data = _dataset(processes=(
        _process("up", "g", "e", "excitation", (2.0e-17, 2.0e-17)),
        _process("down-kin", "e", "g", "deexcitation", (2.0e-17, 2.0e-17)),
    ))
    with pytest.raises(ValueError, match="state basis|instrument model|admission|numerical replay"):
        replay_coupled_cr_forward_artifact(
            other_data, tmp_path / "artifact", seed=77, **replay_options,
        )
    with pytest.raises(FileExistsError):
        write_coupled_cr_forward_artifact(result, tmp_path / "artifact")

    failed_result = dataclasses.replace(
        result,
        forward=dataclasses.replace(result.forward, instrument_observation=None),
    )
    failed_dir = tmp_path / "failed"
    with pytest.raises(ValueError, match="requires an instrument observation"):
        write_coupled_cr_forward_artifact(failed_result, failed_dir)
    assert not failed_dir.exists()

    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    manifest["array_sha256"]["times_s"] = "sha256:" + "0" * 64
    written.manifest_path.write_text(json.dumps(manifest), encoding="utf-8", newline="\n")
    with pytest.raises(ValueError, match="array digest mismatch"):
        validate_coupled_cr_forward_artifact(tmp_path / "artifact")


def test_b05_numeric_stability_scales_boundaries_and_failures() -> None:
    # Extreme fast and slow first-order scales remain finite and conserve populations.
    extreme = _dataset(processes=(
        _process("fast-up", "g", "e", "excitation", (1.0e8, 1.0e8)),
        _process("down-kin", "e", "g", "deexcitation", (2.0e8, 2.0e8)),
    ))
    fast = build_coupled_cr_system(
        extreme, process_ids=("fast-up", "down-kin"), radiative_ids=(),
        electron_temperature_eV=2.0, electron_density_m3=1.0,
    )
    steady = solve_coupled_cr_steady(fast, totals_m3={"He": 1.0})
    np.testing.assert_allclose(steady, [2.0 / 3.0, 1.0 / 3.0], rtol=1.0e-12)
    trace = evolve_coupled_cr([1.0, 0.0], ((fast, 1.0e-7), (fast, 1.0e-6)))
    np.testing.assert_allclose(trace.sum(axis=1), 1.0, rtol=1.0e-12)
    assert np.all(trace >= 0.0) and np.all(np.isfinite(trace))

    # Near-zero and zero electron density; underflow in reaction frequency is explicit.
    zero_density = build_coupled_cr_system(
        _dataset(), process_ids=("up", "down-kin"), radiative_ids=("down",),
        electron_temperature_eV=2.0, electron_density_m3=0.0,
    )
    np.testing.assert_allclose(
        solve_coupled_cr_steady(zero_density, totals_m3={"He": 1.0}), [1.0, 0.0],
    )
    tiny = _dataset(processes=(_process(
        "up", "g", "e", "excitation", (1.0e-300, 1.0e-300),
    ),))
    with pytest.raises(ValueError, match="reaction frequency underflow"):
        build_coupled_cr_system(
            tiny, process_ids=("up",), radiative_ids=(),
            electron_temperature_eV=2.0, electron_density_m3=1.0e-300,
        )
    with pytest.raises(ValueError, match="rate-system|frequency|finite"):
        build_coupled_cr_system(
            _dataset(processes=(_process(
                "up", "g", "e", "excitation", (1.0e308, 1.0e308),
            ),)),
            process_ids=("up",), radiative_ids=(),
            electron_temperature_eV=2.0, electron_density_m3=10.0,
        )
    overflow = build_coupled_cr_system(
        _dataset(processes=(_process(
            "up", "g", "e", "excitation", (1.0e308, 1.0e308),
        ),)),
        process_ids=("up",), radiative_ids=(),
        electron_temperature_eV=2.0, electron_density_m3=1.0,
    )
    with pytest.raises(ValueError, match="integrated kinetic rates overflow"):
        evolve_coupled_cr([1.0, 0.0], ((overflow, 10.0),))

    # Non-finite inputs and boundary failures have explicit errors.
    with pytest.raises(ValueError, match="non-finite|finite|nonnegative"):
        evolve_coupled_cr([np.nan, 0.0], ((fast, 1.0),))
    with pytest.raises(ValueError, match="finite positive"):
        build_coupled_cr_system(
            _dataset(), process_ids=("up",), radiative_ids=(),
            electron_temperature_eV=float("nan"), electron_density_m3=1.0,
        )
    with pytest.raises(ValueError, match="closed populations"):
        build_coupled_cr_system(
            _dataset(), process_ids=("up",), radiative_ids=(),
            electron_temperature_eV=2.0, electron_density_m3=1.0,
            source_m3_s={"g": 1.0},
        )

    # Disconnected closed network fails steady uniqueness; transient preserves identity.
    disconnected = _dataset(processes=())
    with pytest.raises(ValueError, match="rank N-1|singular"):
        solve_coupled_cr_steady(
            build_coupled_cr_system(
                disconnected, process_ids=(), radiative_ids=(),
                electron_temperature_eV=2.0, electron_density_m3=0.0,
            ),
            totals_m3={"He": 1.0},
        )
    identity_trace = evolve_coupled_cr(
        [0.25, 0.75],
        ((build_coupled_cr_system(
            disconnected, process_ids=(), radiative_ids=(),
            electron_temperature_eV=2.0, electron_density_m3=0.0,
        ), 0.4),),
    )
    np.testing.assert_allclose(identity_trace, [[0.25, 0.75], [0.25, 0.75]], rtol=0.0, atol=1e-15)

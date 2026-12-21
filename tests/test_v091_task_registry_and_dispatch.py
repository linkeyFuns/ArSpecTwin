"""V09.1-C verification: unified ScientificTaskDefinition registry and ScientificTaskDispatcher."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from arspectwin.instrument.virtual_twin import VirtualInstrumentConfig
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.authoritative_entries import (
    AUTHORITATIVE_TASK_BY_ID,
    AUTHORITATIVE_TASK_ENTRIES,
)
from arspectwin.simulate.dispatcher import (
    ALL_OPERATOR_KEYS,
    CapabilityResolver,
    OperatorNotRegisteredError,
    ScientificModelValidationError,
    ScientificTaskDispatcher,
)
from arspectwin.simulate.scientific_spec import (
    ScientificSynthesisRequest,
    build_preset_scientific_spec,
)
from arspectwin.simulate.task_registry import (
    SCIENTIFIC_TASK_REGISTRY,
    ScientificTaskDefinition,
    ScientificTaskRegistry,
)
from backend import workbench_cli
from backend.main import app as web_app
from backend.virtual_lab import ScientificObservationRequest, VirtualLabService
from backend.workbench_operations import WORKBENCH_OPERATIONS, WorkbenchOperation

ROOT = Path(__file__).resolve().parents[1]


def test_scientific_task_registry_completeness_and_single_source_of_truth() -> None:
    """AUTHORITATIVE_TASK_ENTRIES and WORKBENCH_OPERATIONS derive from SCIENTIFIC_TASK_REGISTRY."""
    definitions = SCIENTIFIC_TASK_REGISTRY.all()
    assert len(definitions) == 8
    assert tuple(d.task_id for d in definitions) == tuple(
        e.task_id for e in AUTHORITATIVE_TASK_ENTRIES
    )
    for defn in definitions:
        assert defn.scientific_domain
        assert defn.request_schema
        assert defn.response_schema
        assert defn.authoritative_use_case
        assert len(defn.scientific_operators) > 0
        if defn.task_id != "population_kinetics":
            assert len(defn.rest_bindings) > 0
            assert len(defn.cli_bindings) > 0
        assert len(defn.validation_tests) > 0
        # Every projected legacy entry carries exact same callable tuple
        legacy = AUTHORITATIVE_TASK_BY_ID[defn.task_id]
        assert legacy.operations == defn.scientific_operators
        # Lookup by REST & CLI returns identical task definition
        for rest in defn.rest_bindings:
            assert SCIENTIFIC_TASK_REGISTRY.resolve_by_rest(rest) is defn
        for cmd in defn.cli_bindings:
            assert SCIENTIFIC_TASK_REGISTRY.resolve_by_cli(cmd) is defn

    # Every WorkbenchOperation validates cleanly and has matching CLI entry
    for op in WORKBENCH_OPERATIONS:
        SCIENTIFIC_TASK_REGISTRY.validate_binding(
            task_id=op.task_id, rest_path=op.rest_path, command=op.command,
        )
        assert op.command in workbench_cli.CLI_COMMANDS

    # Mismatched REST/CLI bindings fail fast at construction time
    with pytest.raises(ValueError, match="not registered under task"):
        WorkbenchOperation(
            "physical_spectrum", "synthesize-spec", "/api/nonexistent/route", lambda x: x,
        )
    with pytest.raises(ValueError, match="not registered under task"):
        WorkbenchOperation(
            "physical_spectrum", "wrong-cli-cmd", "/api/scene-lab/virtual/spec/synthesize",
            lambda x: x,
        )


def test_task_registry_rejects_duplicate_ids_and_bindings() -> None:
    """ScientificTaskRegistry prevents duplicate task_ids, REST bindings, or CLI bindings."""
    sample = SCIENTIFIC_TASK_REGISTRY.get("physical_spectrum")
    reg = ScientificTaskRegistry((sample,))
    with pytest.raises(ValueError, match="Duplicate scientific task_id"):
        reg.register(sample)
    dup_rest = ScientificTaskDefinition(
        **{**sample.__dict__, "task_id": "other_task", "cli_bindings": ("other-cmd",)}
    )
    with pytest.raises(ValueError, match="already bound"):
        reg.register(dup_rest)


def test_dispatcher_covers_all_seven_distinct_physical_operator_families(tmp_path: Path) -> None:
    """Every physics solver family maps to its own registered operator without solver merging."""
    svc = VirtualLabService(ROOT, tmp_path)
    dispatcher = svc.dispatcher
    assert dispatcher.missing_keys() == ()
    assert set(dispatcher.registered_keys()) == set(ALL_OPERATOR_KEYS)

    expected_keys = {
        "ar_i": "ar_boltzmann_broadband",
        "ar_i_ar_ii": "ar_boltzmann_broadband",
        "ar_discharge_dcms": "ar_boltzmann_broadband",
        "ar_discharge_hipims": "ar_boltzmann_broadband",
        "m2_cr": "m2_cr_steady_maxwellian",
        "m2_eedf": "m2_cr_steady_eedf",
        "n2_sps": "n2_sps_hund_b",
        "n2_triplet": "n2_sps_triplet_reference",
        "ar_n2": "ar_n2_independent_superposition",
        "transient_ar_i": "transient_ar_i_stiff_cr",
    }
    resolver = CapabilityResolver()
    for template_id, expected_op in expected_keys.items():
        spec = build_preset_scientific_spec(template_id)  # type: ignore[arg-type]
        assert resolver.resolve_operator_key(spec) == expected_op
        ctx = dispatcher.resolve(spec)
        assert ctx.operator_key == expected_op
        assert ctx.compatibility.compatible is True

    # Empty dispatcher fails closed with OperatorNotRegisteredError
    empty_dispatcher: ScientificTaskDispatcher[object] = ScientificTaskDispatcher()
    with pytest.raises(OperatorNotRegisteredError):
        empty_dispatcher.dispatch(build_preset_scientific_spec("ar_i"))

    # Invalid spec fails closed at ScientificModelValidator before dispatch
    bad_n2 = build_preset_scientific_spec("n2_sps")
    bad_n2 = bad_n2.model_copy(
        update={
            "radiation_structure": bad_n2.radiation_structure.model_copy(
                update={"include_continuum": True}
            )
        }
    )
    with pytest.raises(ScientificModelValidationError):
        dispatcher.dispatch(bad_n2)


def test_synthesize_spec_and_observe_spec_rest_cli_python_parity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """REST, CLI, and Python use case produce identical spectra/observations via SPEC_* ops."""
    svc = VirtualLabService(ROOT, tmp_path / "runs")
    monkeypatch.setattr("backend.routers.scene_lab.virtual_lab_service", svc)
    monkeypatch.setattr(workbench_cli, "virtual_lab_service", svc)
    client = TestClient(web_app)

    spec = build_preset_scientific_spec("n2_sps")
    spec = spec.model_copy(
        update={
            "spectral_representation": spec.spectral_representation.model_copy(
                update={"source_min_nm": 334.0, "source_max_nm": 340.0}
            )
        }
    )
    synth_req = ScientificSynthesisRequest(scientific_spec=spec)
    synth_payload = synth_req.model_dump(mode="json")

    py_synth = svc.synthesize_spec(synth_req)
    rest_synth = client.post("/api/scene-lab/virtual/spec/synthesize", json=synth_payload)
    assert rest_synth.status_code == 200, rest_synth.text
    synth_file = tmp_path / "synth-spec.json"
    synth_file.write_text(json.dumps(synth_payload), encoding="utf-8")
    cli_synth = workbench_cli.execute("synthesize-spec", synth_file).model_dump(mode="json")

    assert rest_synth.json()["spectrum_sha256"] == py_synth.spectrum_sha256
    assert cli_synth["spectrum_sha256"] == py_synth.spectrum_sha256
    assert rest_synth.json()["five_part_identity"] == cli_synth["five_part_identity"]

    inst = VirtualInstrumentConfig(
        config_id="test-v091-array",
        label="Test Array",
        mode="ideal",
        kind="array_spectrometer",
        wavelength_medium=WavelengthMedium.VACUUM,
        band_min_nm=335.0,
        band_max_nm=339.0,
        n_channels=64,
    )
    obs_req = ScientificObservationRequest(
        scientific_spec=spec,
        instrument_enabled=True,
        instrument=inst,
    )
    obs_payload = obs_req.model_dump(mode="json")
    rest_obs = client.post("/api/scene-lab/virtual/spec/observe", json=obs_payload)
    assert rest_obs.status_code == 200, rest_obs.text
    obs_file = tmp_path / "observe-spec.json"
    obs_file.write_text(json.dumps(obs_payload), encoding="utf-8")
    cli_obs = workbench_cli.execute("observe-spec", obs_file).model_dump(mode="json")
    assert rest_obs.json()["observation_sha256"] == cli_obs["observation_sha256"]
    assert rest_obs.json()["expected_observation"] == cli_obs["expected_observation"]

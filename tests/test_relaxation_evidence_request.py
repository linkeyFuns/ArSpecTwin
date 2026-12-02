from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from arspectwin.atomic.io import LoadedAtomicSnapshot
from arspectwin.cli import app
from arspectwin.kinetics import CRProcessControl, CRStateRecord, ReducedCRTopology
from arspectwin.kinetics.reduced import LoadedReducedCRTopology
from arspectwin.kinetics.relaxation_request import (
    RelaxationConditionRequirement,
    RelaxationEvidenceRequestConfig,
    build_relaxation_evidence_request,
    load_relaxation_evidence_request,
    load_relaxation_evidence_request_config,
    validate_relaxation_evidence_request_bundle,
    write_relaxation_evidence_request_bundle,
)
from arspectwin.schemas import AtomicLevel, AtomicSnapshot, LicenseStatus, SourceRecord


def _atomic() -> LoadedAtomicSnapshot:
    source = SourceRecord(
        source_id="synthetic-source",
        source_version="test-only",
        access_date=date(2026, 9, 14),
        source_hash="sha256:" + "1" * 64,
        license_status=LicenseStatus.REVIEWED,
    )
    snapshot = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="synthetic-atomic",
        sources=(source,),
        levels=tuple(
            AtomicLevel(
                level_id=state_id,
                species="synthetic",
                display_name=state_id,
                energy_eV=energy_eV,
                degeneracy=3,
                source_id=source.source_id,
                configuration="test.4s",
            )
            for state_id, energy_eV in (("4s-a", 1.0), ("4s-b", 2.0))
        ),
        transitions=(),
    )
    return LoadedAtomicSnapshot(
        snapshot=snapshot,
        file_hash="sha256:" + "2" * 64,
        path=Path("synthetic-atomic.yaml"),
    )


def _topology() -> LoadedReducedCRTopology:
    topology = ReducedCRTopology(
        schema_version="1.0.0",
        model_id="synthetic-topology",
        review_status="synthetic_test_only",
        atomic_snapshot_id="synthetic-atomic",
        atomic_snapshot_sha256="2" * 64,
        states=(
            CRStateRecord(state_id="ground", role="ground_reservoir"),
            CRStateRecord(state_id="4s-a", role="4s", atomic_level_id="4s-a"),
            CRStateRecord(state_id="4s-b", role="4s", atomic_level_id="4s-b"),
        ),
        process_controls=(
            CRProcessControl(
                process_group="effective_4s_to_ground",
                enabled_by_default=True,
                required=True,
                description="synthetic test closure",
            ),
        ),
    )
    return LoadedReducedCRTopology(
        topology=topology,
        file_hash="sha256:" + "3" * 64,
        path=Path("synthetic-topology.yaml"),
    )


def _requirements() -> tuple[RelaxationConditionRequirement, ...]:
    return tuple(
        RelaxationConditionRequirement(
            field_id=field_id,
            unit=unit,
            rationale="synthetic unit test only",
        )
        for field_id, unit in (
            ("pressure_Pa", "Pa"),
            ("gas_temperature_K", "K"),
            ("gas_composition_mole_fraction", "dimensionless"),
            ("characteristic_diffusion_length_m", "m"),
            ("boundary_condition_description", "text"),
            ("rate_method_and_uncertainty_statement", "text"),
        )
    )


def _config() -> RelaxationEvidenceRequestConfig:
    return RelaxationEvidenceRequestConfig(
        schema_version="1.0.0",
        request_id="synthetic-relaxation-evidence-request",
        review_status="synthetic_test_only",
        atomic_snapshot_sha256="2" * 64,
        topology_sha256="3" * 64,
        process_group="effective_4s_to_ground",
        required_conditions=_requirements(),
    )


def _request():  # type: ignore[no-untyped-def]
    return build_relaxation_evidence_request(
        config=_config(),
        config_file_sha256="sha256:" + "4" * 64,
        atomic=_atomic(),
        topology=_topology(),
    )


def test_request_has_exact_4s_coverage_switch_and_missing_evidence_status() -> None:
    request = _request()

    assert request.status == "blocked_missing_external_evidence"
    assert [state.from_state for state in request.states] == ["4s-a", "4s-b"]
    assert all(state.to_state == "ground" for state in request.states)
    assert request.process_control.enabled_by_default is True
    assert request.process_control.required is True
    assert request.ablation_override == {"effective_4s_to_ground": False}
    assert all(condition.status == "missing" for condition in request.required_conditions)


def test_request_contains_no_relaxation_rate_values() -> None:
    payload = _request().model_dump_json()

    assert '"rate_s":' not in payload
    assert '"rate_value_s":' not in payload
    assert "missing_required_rate_s" in payload


def test_config_requires_complete_condition_metadata() -> None:
    payload = _config().model_dump()
    payload["required_conditions"] = payload["required_conditions"][:-1]

    with pytest.raises(ValueError, match="required condition fields"):
        RelaxationEvidenceRequestConfig.model_validate(payload)

    payload = _config().model_dump()
    payload["required_conditions"][0]["unit"] = "bar"
    with pytest.raises(ValueError, match="condition unit"):
        RelaxationEvidenceRequestConfig.model_validate(payload)


def test_request_rejects_hash_drift_and_disabled_required_process() -> None:
    with pytest.raises(ValueError, match="topology file hash"):
        build_relaxation_evidence_request(
            config=_config(),
            config_file_sha256="sha256:" + "4" * 64,
            atomic=_atomic(),
            topology=_topology().__class__(
                topology=_topology().topology,
                file_hash="sha256:" + "9" * 64,
                path=_topology().path,
            ),
        )

    topology = _topology()
    control = topology.topology.process_controls[0].model_copy(
        update={"enabled_by_default": False}
    )
    disabled = topology.__class__(
        topology=topology.topology.model_copy(update={"process_controls": (control,)}),
        file_hash=topology.file_hash,
        path=topology.path,
    )
    with pytest.raises(ValueError, match="enabled and required"):
        build_relaxation_evidence_request(
            config=_config(),
            config_file_sha256="sha256:" + "4" * 64,
            atomic=_atomic(),
            topology=disabled,
        )


def test_bundle_is_immutable_and_validates_all_derived_files(tmp_path: Path) -> None:
    destination = tmp_path / "bundle"
    write_relaxation_evidence_request_bundle(_request(), destination)

    validated = validate_relaxation_evidence_request_bundle(destination)
    assert validated.file_count == 5
    assert validated.request.status == "blocked_missing_external_evidence"
    assert "rate_s_status" in (destination / "state_requirements.csv").read_text(
        encoding="utf-8"
    )
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_relaxation_evidence_request_bundle(_request(), destination)


def test_bundle_detects_modified_condition_contract(tmp_path: Path) -> None:
    destination = write_relaxation_evidence_request_bundle(_request(), tmp_path / "bundle")
    (destination / "condition_requirements.csv").write_text("changed\n", encoding="utf-8")

    with pytest.raises(ValueError, match="condition_requirements.csv"):
        validate_relaxation_evidence_request_bundle(destination)


def test_loader_detects_content_hash_tampering(tmp_path: Path) -> None:
    destination = write_relaxation_evidence_request_bundle(_request(), tmp_path / "bundle")
    request_path = destination / "request.json"
    text = request_path.read_text(encoding="utf-8")
    request_path.write_text(text.replace("missing_required_rate_s", "changed"), encoding="utf-8")

    with pytest.raises(ValueError, match="content hash"):
        load_relaxation_evidence_request(request_path)


def test_config_loader_and_cli_bundle_validation(tmp_path: Path) -> None:
    config_path = tmp_path / "request.yaml"
    config_path.write_text(
        yaml.safe_dump(_config().model_dump(mode="json"), sort_keys=False),
        encoding="utf-8",
    )
    loaded = load_relaxation_evidence_request_config(config_path)
    assert loaded.file_hash.startswith("sha256:")

    destination = write_relaxation_evidence_request_bundle(_request(), tmp_path / "bundle")
    result = CliRunner().invoke(
        app,
        ["model", "validate-relaxation-request", str(destination)],
    )

    assert result.exit_code == 0, result.output
    assert "blocked_missing_external_evidence" in result.output
    assert "rate values present: false" in result.output

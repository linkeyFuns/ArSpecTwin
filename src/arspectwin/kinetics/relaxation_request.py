"""Prepare evidence requests for condition-specific effective 4s relaxation inputs."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import Field, model_validator

from arspectwin.atomic.io import LoadedAtomicSnapshot, file_sha256
from arspectwin.kinetics.reduced import (
    CRStateRole,
    LoadedReducedCRTopology,
    validate_reduced_cr_topology,
)
from arspectwin.schemas import StrictModel

_REQUIRED_CONDITION_UNITS = {
    "pressure_Pa": "Pa",
    "gas_temperature_K": "K",
    "gas_composition_mole_fraction": "dimensionless",
    "characteristic_diffusion_length_m": "m",
    "boundary_condition_description": "text",
    "rate_method_and_uncertainty_statement": "text",
}


class RelaxationConditionRequirement(StrictModel):
    field_id: str = Field(min_length=1)
    unit: str = Field(min_length=1)
    rationale: str = Field(min_length=1)


class RelaxationEvidenceRequestConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    request_id: str = Field(min_length=1)
    review_status: str = Field(min_length=1)
    atomic_snapshot_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    topology_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    process_group: Literal["effective_4s_to_ground"]
    required_conditions: tuple[RelaxationConditionRequirement, ...]

    @model_validator(mode="after")
    def exact_condition_contract(self) -> RelaxationEvidenceRequestConfig:
        identifiers = [record.field_id for record in self.required_conditions]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("required condition field IDs must be unique")
        required_fields = set(_REQUIRED_CONDITION_UNITS)
        if set(identifiers) != required_fields:
            missing = sorted(required_fields - set(identifiers))
            extra = sorted(set(identifiers) - required_fields)
            raise ValueError(
                f"required condition fields do not match contract; missing={missing}, extra={extra}"
            )
        for record in self.required_conditions:
            expected_unit = _REQUIRED_CONDITION_UNITS[record.field_id]
            if record.unit != expected_unit:
                raise ValueError(
                    f"condition unit for {record.field_id} must be {expected_unit}"
                )
        return self


@dataclass(frozen=True)
class LoadedRelaxationEvidenceRequestConfig:
    config: RelaxationEvidenceRequestConfig
    path: Path
    file_hash: str


class RelaxationStateRequirement(StrictModel):
    from_state: str
    to_state: str
    atomic_level_id: str
    display_name: str
    configuration: str | None = None
    energy_eV: float = Field(ge=0.0)
    degeneracy: int = Field(gt=0)
    rate_s_status: Literal["missing_required_rate_s"] = "missing_required_rate_s"


class RelaxationConditionRequestRecord(RelaxationConditionRequirement):
    status: Literal["missing"] = "missing"


class RelaxationProcessControlRecord(StrictModel):
    process_group: Literal["effective_4s_to_ground"]
    enabled_by_default: bool
    required: bool
    description: str | None = None


class RelaxationEvidenceRequest(StrictModel):
    schema_version: Literal["1.0.0"] = "1.0.0"
    request_id: str
    status: Literal["blocked_missing_external_evidence"] = (
        "blocked_missing_external_evidence"
    )
    content_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    review_status: str
    config_file_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    atomic_snapshot_id: str
    atomic_snapshot_file_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    topology_id: str
    topology_file_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    ground_state_id: str
    process_control: RelaxationProcessControlRecord
    ablation_override: dict[Literal["effective_4s_to_ground"], Literal[False]]
    states: tuple[RelaxationStateRequirement, ...] = Field(min_length=1)
    required_conditions: tuple[RelaxationConditionRequestRecord, ...]
    accepted_evidence_routes: tuple[str, ...] = Field(min_length=1)
    required_external_deliverables: tuple[str, ...] = Field(min_length=1)
    rate_values_present: Literal[False] = False
    limitations: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_request_contract(self) -> RelaxationEvidenceRequest:
        state_ids = [state.from_state for state in self.states]
        if len(state_ids) != len(set(state_ids)):
            raise ValueError("relaxation request state IDs must be unique")
        if any(state.to_state != self.ground_state_id for state in self.states):
            raise ValueError("all requested effective relaxation paths must return to ground")
        condition_ids = [record.field_id for record in self.required_conditions]
        if set(condition_ids) != set(_REQUIRED_CONDITION_UNITS):
            raise ValueError("request required condition fields do not match contract")
        if self.ablation_override != {"effective_4s_to_ground": False}:
            raise ValueError("relaxation request must retain the process ablation override")
        return self


@dataclass(frozen=True)
class ValidatedRelaxationEvidenceRequestBundle:
    path: Path
    request: RelaxationEvidenceRequest
    file_count: int


def load_relaxation_evidence_request_config(
    path: str | Path,
) -> LoadedRelaxationEvidenceRequestConfig:
    """Load the condition/evidence request and retain its exact identity."""

    config_path = Path(path).resolve()
    payload: Any = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("relaxation evidence request config must be a YAML mapping")
    return LoadedRelaxationEvidenceRequestConfig(
        config=RelaxationEvidenceRequestConfig.model_validate(payload),
        path=config_path,
        file_hash=file_sha256(config_path),
    )


def _assert_file_hash(actual: str, expected: str, *, label: str) -> None:
    expected_with_prefix = f"sha256:{expected}"
    if actual != expected_with_prefix:
        raise ValueError(f"{label} hash does not match request config")


def build_relaxation_evidence_request(
    *,
    config: RelaxationEvidenceRequestConfig,
    config_file_sha256: str,
    atomic: LoadedAtomicSnapshot,
    topology: LoadedReducedCRTopology,
) -> RelaxationEvidenceRequest:
    """Resolve the four-state contract while keeping all external rate values absent."""

    _assert_file_hash(
        atomic.file_hash,
        config.atomic_snapshot_sha256,
        label="atomic snapshot file",
    )
    _assert_file_hash(
        topology.file_hash,
        config.topology_sha256,
        label="topology file",
    )
    if not config_file_sha256.startswith("sha256:") or len(config_file_sha256) != 71:
        raise ValueError("request config file hash must use sha256:<64 lowercase hex>")
    validate_reduced_cr_topology(topology.topology, atomic.snapshot, atomic.file_hash)
    controls = [
        control
        for control in topology.topology.process_controls
        if control.process_group == config.process_group
    ]
    if len(controls) != 1:
        raise ValueError("topology must contain one effective_4s_to_ground process control")
    control = controls[0]
    if not control.enabled_by_default or not control.required:
        raise ValueError("effective_4s_to_ground must be enabled and required in this closure")

    ground_states = [
        state
        for state in topology.topology.states
        if state.role is CRStateRole.GROUND_RESERVOIR
    ]
    if len(ground_states) != 1:
        raise ValueError("topology must contain exactly one ground reservoir")
    ground_state_id = ground_states[0].state_id
    levels = {level.level_id: level for level in atomic.snapshot.levels}
    state_requirements: list[RelaxationStateRequirement] = []
    for state in topology.topology.states:
        if state.role is not CRStateRole.FOUR_S:
            continue
        assert state.atomic_level_id is not None
        level = levels[state.atomic_level_id]
        state_requirements.append(
            RelaxationStateRequirement(
                from_state=state.state_id,
                to_state=ground_state_id,
                atomic_level_id=state.atomic_level_id,
                display_name=level.display_name,
                configuration=level.configuration,
                energy_eV=level.energy_eV,
                degeneracy=level.degeneracy,
            )
        )
    if not state_requirements:
        raise ValueError("topology contains no 4s state for effective relaxation")

    return RelaxationEvidenceRequest(
        request_id=config.request_id,
        review_status=config.review_status,
        config_file_sha256=config_file_sha256,
        atomic_snapshot_id=atomic.snapshot.snapshot_id,
        atomic_snapshot_file_sha256=atomic.file_hash,
        topology_id=topology.topology.model_id,
        topology_file_sha256=topology.file_hash,
        ground_state_id=ground_state_id,
        process_control=RelaxationProcessControlRecord(
            process_group="effective_4s_to_ground",
            enabled_by_default=control.enabled_by_default,
            required=control.required,
            description=control.description,
        ),
        ablation_override={"effective_4s_to_ground": False},
        states=tuple(state_requirements),
        required_conditions=tuple(
            RelaxationConditionRequestRecord(**record.model_dump())
            for record in config.required_conditions
        ),
        accepted_evidence_routes=(
            "state-resolved measured decay rates with documented analysis and uncertainty",
            "documented physical derivation with all source data, assumptions, and uncertainty",
        ),
        required_external_deliverables=(
            "condition_record.yaml",
            "source_or_derivation_document",
            "effective_relaxation_snapshot.yaml",
            "identified_human_review_decision.yaml",
        ),
        limitations=(
            "No pressure, temperature, composition, geometry, boundary condition, or rate is "
            "supplied by this request.",
            "No universal default relaxation rate is valid for the declared model boundary.",
            "A completed snapshot must pass the existing four-state source-hash validator.",
        ),
    )


def _canonical_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def _request_json(request: RelaxationEvidenceRequest) -> str:
    payload = request.model_dump(mode="json", exclude={"content_sha256"})
    payload["content_sha256"] = hashlib.sha256(_canonical_bytes(payload)).hexdigest()
    return json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def _csv_text(rows: list[list[str]]) -> str:
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerows(rows)
    return stream.getvalue()


def _state_requirements_csv(request: RelaxationEvidenceRequest) -> str:
    rows = [
        [
            "from_state",
            "to_state",
            "atomic_level_id",
            "display_name",
            "configuration",
            "energy_eV",
            "degeneracy",
            "rate_s_status",
        ]
    ]
    rows.extend(
        [
            state.from_state,
            state.to_state,
            state.atomic_level_id,
            state.display_name,
            state.configuration or "",
            repr(state.energy_eV),
            str(state.degeneracy),
            state.rate_s_status,
        ]
        for state in request.states
    )
    return _csv_text(rows)


def _condition_requirements_csv(request: RelaxationEvidenceRequest) -> str:
    return _csv_text(
        [
            ["field_id", "unit", "status", "rationale"],
            *[
                [record.field_id, record.unit, record.status, record.rationale]
                for record in request.required_conditions
            ],
        ]
    )


def _instructions(request: RelaxationEvidenceRequest) -> str:
    return f"""# Effective 4s relaxation evidence request: {request.request_id}

Status: `blocked_missing_external_evidence`. No relaxation-rate value is present.

1. Record every field in `condition_requirements.csv` using SI units where applicable.
2. Provide either state-resolved measured decay evidence or a fully documented physical derivation.
3. Preserve the exact source/derivation file and record its source, version, access date, SHA-256,
   rights status, applicability, method, and uncertainty statement.
4. Create exactly one positive aggregate `rate_s` for each row of `state_requirements.csv`, all
   returning to `{request.ground_state_id}`. Do not silently merge, drop, or impute a state.
5. Validate the snapshot and exact source file with `arspec model validate-relaxation`.
6. Run the existing ablation with `effective_4s_to_ground: false` and retain any rank failure.

A valid machine snapshot is still pending identified human review and does not pass M2/G2.
"""


def _snapshot_field_guide(request: RelaxationEvidenceRequest) -> str:
    state_lines = "\n".join(
        f"- `{state.from_state}` → `{state.to_state}`" for state in request.states
    )
    return f"""# EffectiveRelaxationSnapshot field guide

This guide intentionally contains no rate placeholder that could be mistaken for data.

The completed YAML must declare schema/snapshot identity, review status, source name and version,
access date, source SHA-256, redistribution status, and a condition-specific applicability
statement.
It must contain one positive `rate_s` in `s-1`, mechanism, and exact source reference for each path:

{state_lines}

Use `docs/models/effective_4s_relaxation.md` for the validated schema. Store rejected or incomplete
attempts explicitly; do not promote this request file into a relaxation snapshot.
"""


def _bundle_files(request: RelaxationEvidenceRequest) -> dict[str, str]:
    return {
        "request.json": _request_json(request),
        "state_requirements.csv": _state_requirements_csv(request),
        "condition_requirements.csv": _condition_requirements_csv(request),
        "EVIDENCE_INSTRUCTIONS.md": _instructions(request),
        "SNAPSHOT_FIELD_GUIDE.md": _snapshot_field_guide(request),
    }


def write_relaxation_evidence_request_bundle(
    request: RelaxationEvidenceRequest,
    directory: str | Path,
) -> Path:
    """Write a five-file evidence request into a new directory only."""

    destination = Path(directory)
    if destination.exists():
        raise FileExistsError(
            f"refusing to overwrite existing relaxation evidence request: {destination}"
        )
    files = _bundle_files(request)
    destination.mkdir(parents=True)
    for name, text in files.items():
        (destination / name).write_text(text, encoding="utf-8", newline="\n")
    return destination


def load_relaxation_evidence_request(path: str | Path) -> RelaxationEvidenceRequest:
    """Load a request only when its embedded canonical content hash matches."""

    payload: Any = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("relaxation evidence request must be a JSON mapping")
    expected = payload.get("content_sha256")
    if not isinstance(expected, str):
        raise ValueError("relaxation evidence request is missing content_sha256")
    unhashed = dict(payload)
    del unhashed["content_sha256"]
    actual = hashlib.sha256(_canonical_bytes(unhashed)).hexdigest()
    if actual != expected:
        raise ValueError("relaxation evidence request content hash does not match")
    return RelaxationEvidenceRequest.model_validate(payload)


def validate_relaxation_evidence_request_bundle(
    directory: str | Path,
) -> ValidatedRelaxationEvidenceRequestBundle:
    """Verify the request hash and every derived evidence-handoff file."""

    bundle = Path(directory)
    request = load_relaxation_evidence_request(bundle / "request.json")
    expected_files = _bundle_files(request)
    actual_names = {path.name for path in bundle.iterdir() if path.is_file()}
    if actual_names != set(expected_files):
        raise ValueError("relaxation evidence request file set does not match the contract")
    for name, expected_text in expected_files.items():
        actual_text = (bundle / name).read_text(encoding="utf-8")
        if actual_text != expected_text:
            raise ValueError(f"relaxation evidence request file does not match: {name}")
    return ValidatedRelaxationEvidenceRequestBundle(
        path=bundle,
        request=request,
        file_count=len(expected_files),
    )

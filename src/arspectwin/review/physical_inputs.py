"""Auditable M2 physical-input review without manufacturing human approval."""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import Field, model_validator

from arspectwin.atomic.io import LoadedAtomicSnapshot
from arspectwin.atomic.lxcat import (
    LXCatCrossSectionDataset,
    map_ground_excitation_to_atomic_levels,
)
from arspectwin.atomic.selection import LineSelectionConfig, match_line_selection
from arspectwin.kinetics.reduced import (
    LoadedReducedCRTopology,
    validate_reduced_cr_topology,
)
from arspectwin.schemas import StrictModel


class LXCatReviewSource(StrictModel):
    """Provenance fields supplied alongside a locally retained LXCat export."""

    platform: str = Field(min_length=1)
    contributor_database: str = Field(min_length=1)
    source_version: str = Field(min_length=1)
    access_date: date
    rights_status: str = Field(min_length=1)


class ReviewFileIdentity(StrictModel):
    artifact_role: str = Field(min_length=1)
    file_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")


class AtomicSourceReviewRecord(StrictModel):
    source_id: str
    source_version: str
    access_date: date
    source_hash: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    license_status: str


class SelectedLineReviewRecord(StrictModel):
    transition_id: str
    observed_wavelength_nm: float = Field(gt=0.0)
    wavelength_medium: str
    upper_level_id: str
    lower_level_id: str
    einstein_a_s: float = Field(gt=0.0)
    einstein_a_relative_uncertainty: float | None = Field(default=None, ge=0.0)
    einstein_a_accuracy_code: str | None = None
    transition_probability_reference: str | None = None
    line_reference: str | None = None
    selection_role: str
    selection_rationale: str


class TopologyStateReviewRecord(StrictModel):
    state_id: str
    role: str
    atomic_level_id: str | None = None
    display_name: str | None = None
    configuration: str | None = None
    energy_eV: float | None = Field(default=None, ge=0.0)
    degeneracy: int | None = Field(default=None, gt=0)


class ProcessControlReviewRecord(StrictModel):
    process_group: str
    enabled_by_default: bool
    required: bool
    description: str | None = None


class GroundExcitationMappingReviewRecord(StrictModel):
    process_id: str
    lxcat_target: str
    threshold_eV: float = Field(ge=0.0)
    atomic_level_id: str
    process_group: str


class ReviewLimitation(StrictModel):
    limitation_id: str
    statement: str
    required_action: str


class ReviewChecklistItem(StrictModel):
    item_id: str
    subject: str
    required_evidence: str
    status: Literal["pending"] = "pending"


class ReviewCoverage(StrictModel):
    atomic_source_count: int = Field(ge=1)
    selected_line_count: int = Field(ge=1)
    topology_state_count: int = Field(ge=1)
    process_control_count: int = Field(ge=1)
    mapped_ground_excitation_count: int = Field(ge=1)
    mapped_ground_to_4s_count: int = Field(ge=0)
    mapped_ground_to_4p_count: int = Field(ge=0)


class PhysicalInputReviewPacket(StrictModel):
    schema_version: Literal["1.0.0"] = "1.0.0"
    packet_id: str = Field(min_length=1)
    status: Literal["pending_human_review"] = "pending_human_review"
    content_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    input_files: tuple[ReviewFileIdentity, ...]
    atomic_snapshot_id: str
    line_selection_id: str
    topology_id: str
    lxcat_database_name: str
    lxcat_source: LXCatReviewSource
    mapping_tolerance_eV: float = Field(gt=0.0)
    atomic_sources: tuple[AtomicSourceReviewRecord, ...]
    selected_lines: tuple[SelectedLineReviewRecord, ...]
    topology_states: tuple[TopologyStateReviewRecord, ...]
    process_controls: tuple[ProcessControlReviewRecord, ...]
    ground_excitation_mappings: tuple[GroundExcitationMappingReviewRecord, ...]
    coverage: ReviewCoverage
    limitations: tuple[ReviewLimitation, ...]
    checklist: tuple[ReviewChecklistItem, ...]

    @model_validator(mode="after")
    def validate_internal_counts_and_identifiers(self) -> PhysicalInputReviewPacket:
        expected_counts = (
            self.coverage.atomic_source_count == len(self.atomic_sources),
            self.coverage.selected_line_count == len(self.selected_lines),
            self.coverage.topology_state_count == len(self.topology_states),
            self.coverage.process_control_count == len(self.process_controls),
            self.coverage.mapped_ground_excitation_count
            == len(self.ground_excitation_mappings),
        )
        if not all(expected_counts):
            raise ValueError("review coverage counts do not match packet records")
        group_counts = {
            group: sum(
                record.process_group == group for record in self.ground_excitation_mappings
            )
            for group in ("electron_ground_to_4s", "electron_ground_to_4p")
        }
        if self.coverage.mapped_ground_to_4s_count != group_counts["electron_ground_to_4s"]:
            raise ValueError("4s mapping count does not match packet records")
        if self.coverage.mapped_ground_to_4p_count != group_counts["electron_ground_to_4p"]:
            raise ValueError("4p mapping count does not match packet records")
        for label, identifiers in (
            ("input file role", [record.artifact_role for record in self.input_files]),
            ("selected transition", [record.transition_id for record in self.selected_lines]),
            ("topology state", [record.state_id for record in self.topology_states]),
            ("mapping process", [record.process_id for record in self.ground_excitation_mappings]),
            ("limitation", [record.limitation_id for record in self.limitations]),
            ("checklist item", [record.item_id for record in self.checklist]),
        ):
            if len(identifiers) != len(set(identifiers)):
                raise ValueError(f"duplicate {label} ID")
        return self


class ReviewItemDecision(StrictModel):
    item_id: str = Field(min_length=1)
    decision: Literal["approved", "rejected"]
    notes: str = Field(min_length=1)


class PhysicalInputReviewDecision(StrictModel):
    schema_version: Literal["1.0.0"]
    decision_id: str = Field(min_length=1)
    packet_id: str = Field(min_length=1)
    packet_content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    overall_decision: Literal["approved", "rejected"]
    reviewer: str = Field(min_length=1)
    reviewed_at: datetime
    items: tuple[ReviewItemDecision, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_human_decision(self) -> PhysicalInputReviewDecision:
        if self.reviewed_at.tzinfo is None or self.reviewed_at.utcoffset() is None:
            raise ValueError("reviewed_at must include a timezone offset")
        item_ids = [item.item_id for item in self.items]
        if len(item_ids) != len(set(item_ids)):
            raise ValueError("decision item IDs must be unique")
        rejected = [item for item in self.items if item.decision == "rejected"]
        if self.overall_decision == "approved" and rejected:
            raise ValueError("overall decision cannot be approved when an item is rejected")
        if self.overall_decision == "rejected" and not rejected:
            raise ValueError("a rejected overall decision requires a rejected item")
        return self


_CHECKLIST = (
    ReviewChecklistItem(
        item_id="atomic_source_identity_and_rights",
        subject="Atomic source identity, version, access date, hash, and reuse rights",
        required_evidence=(
            "Confirm the recorded source identity and determine acceptable use rights."
        ),
    ),
    ReviewChecklistItem(
        item_id="wavelength_medium_and_selected_lines",
        subject="Observed wavelengths, wavelength medium, and selected-line suitability",
        required_evidence="Check every selected transition against the cited atomic source.",
    ),
    ReviewChecklistItem(
        item_id="transition_probability_references",
        subject="Einstein-A values, uncertainties, accuracy codes, and references",
        required_evidence=(
            "Review missing fields and confirm the values are fit for the study scope."
        ),
    ),
    ReviewChecklistItem(
        item_id="topology_state_roles",
        subject="Ground, 4s, and 4p state identities and roles",
        required_evidence=(
            "Confirm every topology state is assigned to the intended physical level."
        ),
    ),
    ReviewChecklistItem(
        item_id="process_switches_and_closed_boundary",
        subject="Process switches, required groups, and closed neutral model boundary",
        required_evidence="Confirm default switches and the ablation path for every process group.",
    ),
    ReviewChecklistItem(
        item_id="lxcat_source_identity_and_rights",
        subject="LXCat contributor source, version, access date, hash, and rights",
        required_evidence=(
            "Confirm provenance and that redistribution remains disabled as required."
        ),
    ),
    ReviewChecklistItem(
        item_id="threshold_to_level_mapping",
        subject="Ground-excitation threshold-to-level mapping",
        required_evidence="Review every process/level pair and the declared energy tolerance.",
    ),
    ReviewChecklistItem(
        item_id="missing_stepwise_process_scope",
        subject="Missing reviewed 4s-to-4p stepwise excitation source",
        required_evidence=(
            "Accept the disabled-process scope or provide a separately reviewed source."
        ),
    ),
)


def build_physical_input_review_packet(
    *,
    packet_id: str,
    atomic: LoadedAtomicSnapshot,
    selection: LineSelectionConfig,
    selection_file_sha256: str,
    topology: LoadedReducedCRTopology,
    lxcat_dataset: LXCatCrossSectionDataset,
    lxcat_file_sha256: str,
    lxcat_source: LXCatReviewSource,
    mapping_tolerance_eV: float,
) -> PhysicalInputReviewPacket:
    """Resolve exact inputs into a review-only packet without copying cross-section arrays."""

    validate_reduced_cr_topology(topology.topology, atomic.snapshot, atomic.file_hash)
    selected = match_line_selection(atomic.snapshot, selection)
    mappings = map_ground_excitation_to_atomic_levels(
        lxcat_dataset,
        atomic.snapshot,
        tolerance_eV=mapping_tolerance_eV,
    )
    topology_atomic_ids = {
        state.atomic_level_id
        for state in topology.topology.states
        if state.atomic_level_id is not None
    }
    mapped_atomic_ids = {mapping.atomic_level_id for mapping in mappings}
    if mapped_atomic_ids != topology_atomic_ids:
        missing = sorted(topology_atomic_ids - mapped_atomic_ids)
        extra = sorted(mapped_atomic_ids - topology_atomic_ids)
        raise ValueError(
            f"ground-excitation mapping must exactly cover topology levels; "
            f"missing={missing}, extra={extra}"
        )

    levels = {level.level_id: level for level in atomic.snapshot.levels}
    selection_entries = {
        entry.observed_wavelength_nm: entry for entry in selection.lines
    }
    selected_lines: list[SelectedLineReviewRecord] = []
    for transition in selected:
        assert transition.observed_wavelength_nm is not None
        observed_wavelength_nm = transition.observed_wavelength_nm
        entry = min(
            selection_entries.values(),
            key=lambda candidate: abs(
                candidate.observed_wavelength_nm - observed_wavelength_nm
            ),
        )
        selected_lines.append(
            SelectedLineReviewRecord(
                transition_id=transition.transition_id,
                observed_wavelength_nm=observed_wavelength_nm,
                wavelength_medium=transition.wavelength_medium.value,
                upper_level_id=transition.upper_level_id,
                lower_level_id=transition.lower_level_id,
                einstein_a_s=transition.einstein_a_s,
                einstein_a_relative_uncertainty=transition.einstein_a_relative_uncertainty,
                einstein_a_accuracy_code=transition.einstein_a_accuracy_code,
                transition_probability_reference=transition.transition_probability_reference,
                line_reference=transition.line_reference,
                selection_role=entry.role,
                selection_rationale=entry.rationale,
            )
        )

    topology_states: list[TopologyStateReviewRecord] = []
    for state in topology.topology.states:
        level = levels.get(state.atomic_level_id) if state.atomic_level_id is not None else None
        topology_states.append(
            TopologyStateReviewRecord(
                state_id=state.state_id,
                role=state.role.value,
                atomic_level_id=state.atomic_level_id,
                display_name=level.display_name if level is not None else None,
                configuration=level.configuration if level is not None else None,
                energy_eV=level.energy_eV if level is not None else None,
                degeneracy=level.degeneracy if level is not None else None,
            )
        )

    mapping_records = tuple(
        GroundExcitationMappingReviewRecord(
            process_id=mapping.process_id,
            lxcat_target=mapping.lxcat_target,
            threshold_eV=mapping.threshold_eV,
            atomic_level_id=mapping.atomic_level_id,
            process_group=mapping.process_group,
        )
        for mapping in mappings
    )
    return PhysicalInputReviewPacket(
        packet_id=packet_id,
        input_files=(
            ReviewFileIdentity(
                artifact_role="atomic_snapshot", file_sha256=atomic.file_hash
            ),
            ReviewFileIdentity(
                artifact_role="line_selection", file_sha256=selection_file_sha256
            ),
            ReviewFileIdentity(
                artifact_role="cr_topology", file_sha256=topology.file_hash
            ),
            ReviewFileIdentity(
                artifact_role="lxcat_cross_sections", file_sha256=lxcat_file_sha256
            ),
        ),
        atomic_snapshot_id=atomic.snapshot.snapshot_id,
        line_selection_id=selection.selection_id,
        topology_id=topology.topology.model_id,
        lxcat_database_name=lxcat_dataset.database_name,
        lxcat_source=lxcat_source,
        mapping_tolerance_eV=mapping_tolerance_eV,
        atomic_sources=tuple(
            AtomicSourceReviewRecord(
                source_id=source.source_id,
                source_version=source.source_version,
                access_date=source.access_date,
                source_hash=source.source_hash,
                license_status=source.license_status.value,
            )
            for source in atomic.snapshot.sources
        ),
        selected_lines=tuple(selected_lines),
        topology_states=tuple(topology_states),
        process_controls=tuple(
            ProcessControlReviewRecord(
                process_group=control.process_group,
                enabled_by_default=control.enabled_by_default,
                required=control.required,
                description=control.description,
            )
            for control in topology.topology.process_controls
        ),
        ground_excitation_mappings=mapping_records,
        coverage=ReviewCoverage(
            atomic_source_count=len(atomic.snapshot.sources),
            selected_line_count=len(selected_lines),
            topology_state_count=len(topology_states),
            process_control_count=len(topology.topology.process_controls),
            mapped_ground_excitation_count=len(mapping_records),
            mapped_ground_to_4s_count=sum(
                record.process_group == "electron_ground_to_4s"
                for record in mapping_records
            ),
            mapped_ground_to_4p_count=sum(
                record.process_group == "electron_ground_to_4p"
                for record in mapping_records
            ),
        ),
        limitations=(
            ReviewLimitation(
                limitation_id="missing_stepwise_4s_to_4p_source",
                statement=(
                    "This packet supplies no reviewed 4s-to-4p stepwise-excitation "
                    "cross sections or rate coefficients."
                ),
                required_action=(
                    "Keep electron_4s_to_4p disabled, or review a separately sourced "
                    "dataset before enabling it."
                ),
            ),
        ),
        checklist=_CHECKLIST,
    )


def _canonical_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def write_physical_input_review_packet(
    packet: PhysicalInputReviewPacket, path: str | Path
) -> Path:
    """Write a content-hashed packet once; existing artifacts are immutable."""

    destination = Path(path)
    if destination.exists():
        raise FileExistsError(f"refusing to overwrite existing review packet: {destination}")
    payload = packet.model_dump(mode="json", exclude={"content_sha256"})
    payload["content_sha256"] = hashlib.sha256(_canonical_bytes(payload)).hexdigest()
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return destination


def load_physical_input_review_packet(path: str | Path) -> PhysicalInputReviewPacket:
    """Load a packet only when its embedded canonical content hash matches."""

    payload: Any = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("physical-input review packet must be a JSON mapping")
    expected = payload.get("content_sha256")
    if not isinstance(expected, str):
        raise ValueError("physical-input review packet is missing content_sha256")
    unhashed = dict(payload)
    del unhashed["content_sha256"]
    actual = hashlib.sha256(_canonical_bytes(unhashed)).hexdigest()
    if actual != expected:
        raise ValueError("physical-input review packet content hash does not match")
    return PhysicalInputReviewPacket.model_validate(payload)


def load_physical_input_review_decision(path: str | Path) -> PhysicalInputReviewDecision:
    """Load a separate human-authored YAML or JSON decision record."""

    import yaml

    decision_path = Path(path)
    text = decision_path.read_text(encoding="utf-8")
    payload: Any = (
        json.loads(text) if decision_path.suffix.lower() == ".json" else yaml.safe_load(text)
    )
    if not isinstance(payload, dict):
        raise ValueError("physical-input review decision must be a YAML or JSON mapping")
    return PhysicalInputReviewDecision.model_validate(payload)


def validate_physical_input_review_decision(
    packet: PhysicalInputReviewPacket,
    decision: PhysicalInputReviewDecision,
) -> None:
    """Require an exact packet identity and one human decision per checklist item."""

    if packet.content_sha256 is None:
        raise ValueError("load the written review packet before validating a decision")
    if decision.packet_id != packet.packet_id:
        raise ValueError("decision packet ID does not match")
    if decision.packet_content_sha256 != packet.content_sha256:
        raise ValueError("decision packet content hash does not match")
    expected_items = {item.item_id for item in packet.checklist}
    actual_items = {item.item_id for item in decision.items}
    if actual_items != expected_items or len(decision.items) != len(packet.checklist):
        raise ValueError("decision must contain the exact checklist from the packet")

from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError
from typer.testing import CliRunner

from arspectwin.atomic import LineSelectionConfig, LineSelectionEntry
from arspectwin.atomic.io import LoadedAtomicSnapshot
from arspectwin.atomic.lxcat import parse_lxcat_cross_sections
from arspectwin.cli import app
from arspectwin.kinetics import CRProcessControl, CRStateRecord, ReducedCRTopology
from arspectwin.kinetics.reduced import LoadedReducedCRTopology
from arspectwin.review import (
    LXCatReviewSource,
    PhysicalInputReviewDecision,
    build_physical_input_review_packet,
    load_physical_input_review_packet,
    validate_physical_input_review_decision,
    write_physical_input_review_packet,
)
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)

SYNTHETIC_LXCAT = """\
DATABASE: synthetic review test
EXCITATION
Ar -> Ar(test.4s)
1.000
PROCESS: synthetic ground to 4s
-----------------------------
1.000 0.000e+0
2.000 1.000e-20
-----------------------------
EXCITATION
Ar -> Ar(test.4p)
2.000
PROCESS: synthetic ground to 4p
-----------------------------
2.000 0.000e+0
3.000 1.000e-20
-----------------------------
"""


def _atomic() -> LoadedAtomicSnapshot:
    source = SourceRecord(
        source_id="synthetic-source",
        source_version="test-only",
        access_date=date(2026, 9, 14),
        source_hash="sha256:" + "1" * 64,
        license_status=LicenseStatus.REVIEWED,
    )
    levels = (
        AtomicLevel(
            level_id="4s",
            species="synthetic",
            display_name="synthetic 4s",
            energy_eV=1.0,
            degeneracy=3,
            source_id=source.source_id,
            configuration="test.4s",
        ),
        AtomicLevel(
            level_id="4p",
            species="synthetic",
            display_name="synthetic 4p",
            energy_eV=2.0,
            degeneracy=5,
            source_id=source.source_id,
            configuration="test.4p",
        ),
    )
    transition = Transition(
        transition_id="4p-to-4s",
        upper_level_id="4p",
        lower_level_id="4s",
        wavelength_nm=700.0,
        observed_wavelength_nm=700.0,
        wavelength_medium=WavelengthMedium.AIR,
        einstein_a_s=1.0,
        transition_probability_reference="synthetic test reference",
        line_reference="synthetic test reference",
        source_id=source.source_id,
    )
    snapshot = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="synthetic-snapshot",
        sources=(source,),
        levels=levels,
        transitions=(transition,),
    )
    return LoadedAtomicSnapshot(
        snapshot=snapshot,
        file_hash="sha256:" + "2" * 64,
        path=Path("synthetic-atomic.yaml"),
    )


def _selection() -> LineSelectionConfig:
    return LineSelectionConfig(
        schema_version="1.0.0",
        selection_id="synthetic-selection",
        source_snapshot_id="synthetic-snapshot",
        review_status="synthetic_test_only",
        nominal_ilsf_fwhm_nm=0.5,
        minimum_separation_fwhm=2.0,
        lines=(
            LineSelectionEntry(
                observed_wavelength_nm=700.0,
                role="synthetic_test",
                rationale="synthetic unit test only",
            ),
        ),
    )


def _topology() -> LoadedReducedCRTopology:
    topology = ReducedCRTopology(
        schema_version="1.0.0",
        model_id="synthetic-topology",
        review_status="synthetic_test_only",
        atomic_snapshot_id="synthetic-snapshot",
        atomic_snapshot_sha256="2" * 64,
        states=(
            CRStateRecord(state_id="ground", role="ground_reservoir"),
            CRStateRecord(state_id="4s", role="4s", atomic_level_id="4s"),
            CRStateRecord(state_id="4p", role="4p", atomic_level_id="4p"),
        ),
        process_controls=(
            CRProcessControl(
                process_group="electron_ground_to_4s",
                enabled_by_default=True,
                required=True,
            ),
            CRProcessControl(
                process_group="electron_ground_to_4p",
                enabled_by_default=True,
                required=True,
            ),
            CRProcessControl(
                process_group="electron_4s_to_4p",
                enabled_by_default=False,
            ),
        ),
    )
    return LoadedReducedCRTopology(
        topology=topology,
        file_hash="sha256:" + "3" * 64,
        path=Path("synthetic-topology.yaml"),
    )


def _packet():  # type: ignore[no-untyped-def]
    return build_physical_input_review_packet(
        packet_id="synthetic-review-packet",
        atomic=_atomic(),
        selection=_selection(),
        selection_file_sha256="sha256:" + "4" * 64,
        topology=_topology(),
        lxcat_dataset=parse_lxcat_cross_sections(SYNTHETIC_LXCAT),
        lxcat_file_sha256="sha256:" + "5" * 64,
        lxcat_source=LXCatReviewSource(
            platform="synthetic LXCat-like source",
            contributor_database="synthetic test database",
            source_version="test-only",
            access_date=date(2026, 9, 14),
            rights_status="synthetic_test_only",
        ),
        mapping_tolerance_eV=0.01,
    )


def test_packet_resolves_lines_states_and_exact_ground_excitation_mapping() -> None:
    packet = _packet()

    assert packet.status == "pending_human_review"
    assert packet.coverage.selected_line_count == 1
    assert packet.coverage.topology_state_count == 3
    assert packet.coverage.mapped_ground_excitation_count == 2
    assert {record.atomic_level_id for record in packet.ground_excitation_mappings} == {
        "4s",
        "4p",
    }
    assert packet.limitations[0].limitation_id == "missing_stepwise_4s_to_4p_source"


def test_packet_does_not_redistribute_cross_section_arrays() -> None:
    payload = _packet().model_dump(mode="json")
    mappings = json.dumps(payload["ground_excitation_mappings"])

    assert "cross_section_m2" not in mappings
    assert '"energy_eV"' not in mappings
    assert "threshold_eV" in mappings


def test_packet_refuses_topology_bound_to_another_atomic_file() -> None:
    topology = _topology()
    bad = topology.topology.model_copy(update={"atomic_snapshot_sha256": "9" * 64})
    loaded_bad = LoadedReducedCRTopology(
        topology=bad,
        file_hash=topology.file_hash,
        path=topology.path,
    )

    with pytest.raises(ValueError, match="atomic snapshot hash"):
        build_physical_input_review_packet(
            packet_id="synthetic-review-packet",
            atomic=_atomic(),
            selection=_selection(),
            selection_file_sha256="sha256:" + "4" * 64,
            topology=loaded_bad,
            lxcat_dataset=parse_lxcat_cross_sections(SYNTHETIC_LXCAT),
            lxcat_file_sha256="sha256:" + "5" * 64,
            lxcat_source=LXCatReviewSource(
                platform="synthetic",
                contributor_database="synthetic",
                source_version="test-only",
                access_date=date(2026, 9, 14),
                rights_status="synthetic_test_only",
            ),
            mapping_tolerance_eV=0.01,
        )


def test_packet_writer_verifies_content_hash_and_refuses_overwrite(tmp_path: Path) -> None:
    destination = tmp_path / "packet.json"
    written = write_physical_input_review_packet(_packet(), destination)
    payload = json.loads(written.read_text(encoding="utf-8"))
    expected = payload.pop("content_sha256")
    canonical = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")

    assert expected == hashlib.sha256(canonical).hexdigest()
    assert load_physical_input_review_packet(destination).content_sha256 == expected
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_physical_input_review_packet(_packet(), destination)


def _decision_payload(packet_hash: str, item_ids: list[str]) -> dict[str, object]:
    return {
        "schema_version": "1.0.0",
        "decision_id": "synthetic-human-decision-test-only",
        "packet_id": "synthetic-review-packet",
        "packet_content_sha256": packet_hash,
        "overall_decision": "approved",
        "reviewer": "synthetic test reviewer",
        "reviewed_at": "2026-09-14T12:00:00+08:00",
        "items": [
            {"item_id": item_id, "decision": "approved", "notes": "test only"}
            for item_id in item_ids
        ],
    }


def test_human_decision_must_bind_complete_packet_checklist(tmp_path: Path) -> None:
    destination = tmp_path / "packet.json"
    write_physical_input_review_packet(_packet(), destination)
    packet = load_physical_input_review_packet(destination)
    item_ids = [item.item_id for item in packet.checklist]
    assert packet.content_sha256 is not None

    decision = PhysicalInputReviewDecision.model_validate(
        _decision_payload(packet.content_sha256, item_ids)
    )
    validate_physical_input_review_decision(packet, decision)

    wrong_hash = decision.model_copy(update={"packet_content_sha256": "9" * 64})
    with pytest.raises(ValueError, match="packet content hash"):
        validate_physical_input_review_decision(packet, wrong_hash)

    missing = decision.model_copy(update={"items": decision.items[:-1]})
    with pytest.raises(ValueError, match="exact checklist"):
        validate_physical_input_review_decision(packet, missing)


def test_human_decision_rejects_inconsistent_approval_and_naive_time() -> None:
    packet = _packet()
    item_ids = [item.item_id for item in packet.checklist]
    payload = _decision_payload("6" * 64, item_ids)
    items = list(payload["items"])  # type: ignore[arg-type]
    items[0] = {"item_id": item_ids[0], "decision": "rejected", "notes": "test"}
    payload["items"] = items

    with pytest.raises(ValidationError, match="cannot be approved"):
        PhysicalInputReviewDecision.model_validate(payload)

    payload = _decision_payload("6" * 64, item_ids)
    payload["reviewed_at"] = "2026-09-14T12:00:00"
    with pytest.raises(ValidationError, match="timezone"):
        PhysicalInputReviewDecision.model_validate(payload)


def test_cli_validates_a_separate_complete_decision(tmp_path: Path) -> None:
    packet_path = tmp_path / "packet.json"
    decision_path = tmp_path / "decision.yaml"
    write_physical_input_review_packet(_packet(), packet_path)
    packet = load_physical_input_review_packet(packet_path)
    assert packet.content_sha256 is not None
    decision_path.write_text(
        yaml.safe_dump(
            _decision_payload(
                packet.content_sha256,
                [item.item_id for item in packet.checklist],
            ),
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    result = CliRunner().invoke(
        app,
        [
            "review",
            "validate-physical-input-decision",
            str(packet_path),
            str(decision_path),
        ],
    )

    assert result.exit_code == 0, result.output
    assert "overall decision: approved" in result.output

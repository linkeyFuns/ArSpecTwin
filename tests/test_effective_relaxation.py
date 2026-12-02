from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from arspectwin.kinetics import (
    CRProcessControl,
    CRStateRecord,
    CRStateRole,
    EffectiveRelaxationRecord,
    EffectiveRelaxationSnapshot,
    ElectronImpactProcessRecord,
    ElectronImpactProcessType,
    RateCoefficientSnapshot,
    ReducedCRTopology,
    effective_relaxation_processes,
    load_effective_relaxation_snapshot,
    simulate_reduced_cr,
    validate_effective_relaxation_snapshot,
)
from arspectwin.schemas import AtomicLevel, AtomicSnapshot, LicenseStatus, SourceRecord


def _topology() -> ReducedCRTopology:
    return ReducedCRTopology(
        schema_version="1.0.0",
        model_id="synthetic-two-4s-closure",
        review_status="synthetic_test_only",
        atomic_snapshot_id="synthetic-atomic",
        atomic_snapshot_sha256="1" * 64,
        states=(
            CRStateRecord(state_id="ground", role=CRStateRole.GROUND_RESERVOIR),
            CRStateRecord(state_id="4s-a", role=CRStateRole.FOUR_S, atomic_level_id="4s-a"),
            CRStateRecord(state_id="4s-b", role=CRStateRole.FOUR_S, atomic_level_id="4s-b"),
        ),
        process_controls=(
            CRProcessControl(
                process_group="electron_ground_to_4s", enabled_by_default=True, required=True
            ),
            CRProcessControl(
                process_group="effective_4s_to_ground", enabled_by_default=True, required=True
            ),
        ),
    )


def _relaxation() -> EffectiveRelaxationSnapshot:
    return EffectiveRelaxationSnapshot(
        schema_version="1.0.0",
        snapshot_id="synthetic-effective-relaxation",
        review_status="synthetic_test_only",
        source_name="synthetic test assumption",
        source_version="test-only",
        access_date=date(2026, 9, 11),
        source_sha256="2" * 64,
        redistribution_allowed=False,
        applicability="synthetic unit-test states only",
        rates=(
            EffectiveRelaxationRecord(
                process_id="relax-a",
                from_state="4s-a",
                to_state="ground",
                rate_s=2.0,
                source_reference="synthetic test only",
            ),
            EffectiveRelaxationRecord(
                process_id="relax-b",
                from_state="4s-b",
                to_state="ground",
                rate_s=3.0,
                source_reference="synthetic test only",
            ),
        ),
    )


def _atomic() -> AtomicSnapshot:
    source = SourceRecord(
        source_id="synthetic-source",
        source_version="test-only",
        access_date=date(2026, 9, 11),
        source_hash="sha256:" + "0" * 64,
        license_status=LicenseStatus.REVIEWED,
    )
    return AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="synthetic-atomic",
        sources=(source,),
        levels=(
            AtomicLevel(
                level_id="4s-a",
                species="synthetic-Ar",
                display_name="4s-a",
                configuration="synthetic.4s",
                energy_eV=1.0,
                degeneracy=1,
                source_id=source.source_id,
            ),
            AtomicLevel(
                level_id="4s-b",
                species="synthetic-Ar",
                display_name="4s-b",
                configuration="synthetic.4s",
                energy_eV=2.0,
                degeneracy=3,
                source_id=source.source_id,
            ),
        ),
        transitions=(),
    )


def _electron_rates() -> RateCoefficientSnapshot:
    processes = tuple(
        ElectronImpactProcessRecord(
            process_id=f"excite-{target}",
            from_state="ground",
            to_state=target,
            process_type=ElectronImpactProcessType.EXCITATION,
            process_group="electron_ground_to_4s",
            threshold_eV=1.0,
            rate_coefficient_m3_s=(1.0, 1.0),
            cross_section_reference="synthetic test only",
        )
        for target in ("4s-a", "4s-b")
    )
    return RateCoefficientSnapshot(
        schema_version="1.0.0",
        snapshot_id="synthetic-electron-rates",
        source_database="synthetic",
        contributor_database="synthetic",
        retrieval_date=date(2026, 9, 11),
        redistribution_allowed=False,
        cross_section_sha256="3" * 64,
        boltzmann_solver="synthetic",
        boltzmann_solver_version="test-only",
        solver_input_sha256="4" * 64,
        solver_output_sha256="5" * 64,
        eedf_model="synthetic test only",
        gas_temperature_K=300.0,
        gas_composition={"synthetic-Ar": 1.0},
        reduced_field_Td=(1.0, 10.0),
        processes=processes,
    )


def test_effective_relaxation_requires_exactly_one_rate_per_4s_state() -> None:
    validate_effective_relaxation_snapshot(_relaxation(), _topology())
    processes = effective_relaxation_processes(_relaxation(), _topology())

    assert [process.rate_s for process in processes] == [2.0, 3.0]
    assert all(process.process_group == "effective_4s_to_ground" for process in processes)

    incomplete = _relaxation().model_copy(update={"rates": _relaxation().rates[:1]})
    with pytest.raises(ValueError, match="4s coverage mismatch"):
        validate_effective_relaxation_snapshot(incomplete, _topology())


def test_effective_relaxation_rejects_nonpositive_rates() -> None:
    payload = _relaxation().model_dump()
    payload["rates"][0]["rate_s"] = 0.0
    with pytest.raises(ValidationError, match="greater than 0"):
        EffectiveRelaxationSnapshot.model_validate(payload)


def test_effective_relaxation_closes_model_and_has_ablation_path() -> None:
    result = simulate_reduced_cr(
        _topology(),
        _atomic(),
        _electron_rates(),
        reduced_field_Td=1.0,
        electron_density_m3=1.0,
        total_argon_density_m3=1.0,
        effective_relaxation_snapshot=_relaxation(),
    )
    assert result.effective_relaxation_snapshot_id == _relaxation().snapshot_id
    assert "relax-a" in result.active_process_ids
    assert sum(result.population_by_state.values()) == pytest.approx(1.0)

    with pytest.raises(ValueError, match="rank"):
        simulate_reduced_cr(
            _topology(),
            _atomic(),
            _electron_rates(),
            reduced_field_Td=1.0,
            electron_density_m3=1.0,
            total_argon_density_m3=1.0,
            effective_relaxation_snapshot=_relaxation(),
            process_overrides={"effective_4s_to_ground": False},
        )


def test_effective_relaxation_loader_retains_file_hash(tmp_path: Path) -> None:
    path = tmp_path / "relaxation.yaml"
    path.write_text(
        """\
schema_version: 1.0.0
snapshot_id: synthetic-file
review_status: synthetic_test_only
source_name: synthetic test assumption
source_version: test-only
access_date: 2026-09-11
source_sha256: aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
redistribution_allowed: false
applicability: synthetic unit test only
rates:
  - process_id: relax-a
    from_state: 4s-a
    to_state: ground
    rate_s: 1.0
    source_reference: synthetic test only
""",
        encoding="utf-8",
    )
    loaded = load_effective_relaxation_snapshot(path)
    assert loaded.snapshot.snapshot_id == "synthetic-file"
    assert loaded.file_hash.startswith("sha256:")

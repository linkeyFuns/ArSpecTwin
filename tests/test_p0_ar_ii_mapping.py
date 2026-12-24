"""Tests for the P0 Ar II NIST mapping and impact assessment (read-only counterfactual)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from arspectwin.schemas import AtomicLevel, AtomicSnapshot, LicenseStatus, SourceRecord
from arspectwin.simulate.ar_coupled_theory import ATM01Assumptions, build_aligned_atm01_dataset
from scripts.audit_p0_ar_ii_nist_mapping import (
    _DESIGN_LINES,
    _TARGET_QUERIES,
    build_candidate_dataset,
    build_mapping_audit,
    compute_rate_impact,
    compute_steady_state_impact,
    load_nist_ar_ii_snapshot,
    select_target_levels,
)

_ROOT = Path(__file__).resolve().parents[1]


def _synthetic_source() -> SourceRecord:
    return SourceRecord(
        source_id="test-ar-ii",
        source_version="test",
        access_date=date(2026, 12, 23),
        source_hash="sha256:" + "a" * 64,
        license_status=LicenseStatus.UNKNOWN,
    )


def _synthetic_snapshot(extra_level: AtomicLevel | None = None) -> AtomicSnapshot:
    levels = [
        AtomicLevel(
            level_id=f"test-{index}",
            species="Ar II",
            display_name=f"{configuration} {term} J={j_value}",
            energy_eV=float(index),
            degeneracy=2,
            source_id="test-ar-ii",
            configuration=configuration,
            term=term,
            j_value=j_value,
        )
        for index, (_, configuration, term, j_value) in enumerate(_TARGET_QUERIES)
    ]
    if extra_level is not None:
        levels.append(extra_level)
    return AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="test-p0-mapping",
        sources=(_synthetic_source(),),
        levels=tuple(levels),
        transitions=(),
    )


def test_select_target_levels_requires_exact_unique_quantum_numbers() -> None:
    snapshot = _synthetic_snapshot()
    mapped, rows = select_target_levels(snapshot)
    assert set(mapped) == {target for target, _, _, _ in _TARGET_QUERIES}
    assert len(rows) == 8
    assert all(row["exact_match_count"] == 1 for row in rows)

    # A second state with the same configuration/term/J must be rejected, not tie-broken.
    duplicate = AtomicLevel(
        level_id="test-duplicate",
        species="Ar II",
        display_name="duplicate",
        energy_eV=99.0,
        degeneracy=2,
        source_id="test-ar-ii",
        configuration=_TARGET_QUERIES[2][1],
        term=_TARGET_QUERIES[2][2],
        j_value=_TARGET_QUERIES[2][3],
    )
    with pytest.raises(ValueError, match="exactly one NIST match"):
        select_target_levels(_synthetic_snapshot(duplicate))

    # A nearby-energy level with the wrong term must never be selected as fallback.
    wrong_term = AtomicLevel(
        level_id="test-wrong",
        species="Ar II",
        display_name="wrong term",
        energy_eV=16.64,
        degeneracy=6,
        source_id="test-ar-ii",
        configuration=_TARGET_QUERIES[2][1],
        term="2P",
        j_value=_TARGET_QUERIES[2][3],
    )
    levels_without_target = tuple(
        level for level in _synthetic_snapshot().levels
        if not (level.configuration == _TARGET_QUERIES[2][1] and level.term == "4P")
    ) + (wrong_term,)
    broken = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="test-broken",
        sources=(_synthetic_source(),),
        levels=levels_without_target,
        transitions=(),
    )
    with pytest.raises(ValueError, match="exactly one NIST match"):
        select_target_levels(broken)


@pytest.mark.local_raw_data
def test_real_nist_mapping_is_unique_and_preserves_baseline_dataset() -> None:
    snapshot, identity = load_nist_ar_ii_snapshot(_ROOT)
    assert identity["levels"] == 83
    assert identity["transitions"] == 307
    assert identity["coverage_rows"] == 2858
    target_map, level_rows = select_target_levels(snapshot)
    assert len(target_map) == 8
    assert all(row["exact_match_count"] == 1 for row in level_rows)
    assert target_map["ArII:g1"].level_id == "ar-ii-level-8845f999139c"
    assert target_map["ArII:g2"].level_id == "ar-ii-level-4fbed422223f"
    assert target_map["ArII:4s1"].energy_eV == pytest.approx(16.64385439, abs=1e-9)
    assert target_map["ArII:4p1"].level_id == "ar-ii-level-50acbcfbcc5f"

    dataset = build_aligned_atm01_dataset(ATM01Assumptions())
    baseline_levels = {level.level_id: level for level in dataset.snapshot.levels}
    assert baseline_levels["ArII:4s1"].energy_eV == pytest.approx(13.48)
    assert len(dataset.snapshot.transitions) == 37
    candidate = build_candidate_dataset(dataset, snapshot, target_map)
    assert len(candidate.snapshot.levels) == 23
    assert len(candidate.snapshot.transitions) == 43
    assert len(candidate.processes) == 152
    assert candidate.origin == "synthetic"
    assert candidate.snapshot.snapshot_id == "p0-ar-ii-nist-mapping-candidate-v0.1.0"
    assert baseline_levels["ArII:4s1"].energy_eV == pytest.approx(13.48)
    assert len(dataset.snapshot.transitions) == 37
    candidate_levels = {level.level_id: level for level in candidate.snapshot.levels}
    assert candidate_levels["ArII:4s1"].energy_eV == pytest.approx(16.64385439, abs=1e-9)
    assert candidate_levels["ArII:4s2"].degeneracy == 2
    assert candidate_levels["ArII:4p3"].degeneracy == 6


@pytest.mark.local_raw_data
def test_real_design_lines_branching_and_rate_impact() -> None:
    snapshot, _ = load_nist_ar_ii_snapshot(_ROOT)
    dataset = build_aligned_atm01_dataset(ATM01Assumptions())
    target_map, level_rows = select_target_levels(snapshot)
    audit = build_mapping_audit(snapshot, dataset, target_map, level_rows)
    assert len(audit["design_lines"]) == len(_DESIGN_LINES) == 3
    for row, (design_air, expected_upper, expected_lower) in zip(
        audit["design_lines"], _DESIGN_LINES, strict=True,
    ):
        assert row["design_air_wavelength_nm"] == design_air
        assert row["upper_target_id"] == expected_upper
        assert row["lower_target_id"] == expected_lower
        assert abs(row["air_wavelength_offset_nm"]) < 0.002
        assert row["nist_vacuum_wavelength_nm"] > row["design_air_wavelength_nm"]
    by_upper = {row["upper_target_id"]: row for row in audit["branch_summary"]}
    assert by_upper["ArII:4s1"]["nist_branch_count"] == 0
    assert by_upper["ArII:4s1"]["baseline_total_a_s"] == pytest.approx(1.0e8)
    assert by_upper["ArII:4s2"]["nist_total_a_s"] == pytest.approx(2.85e9)
    assert by_upper["ArII:4s3"]["nist_total_a_s"] == pytest.approx(2.75e9)
    assert by_upper["ArII:4p2"]["nist_external_branch_fraction"] > 0.4
    assert by_upper["ArII:4p3"]["nist_external_branch_fraction"] > 0.15
    comparison = {row["baseline_transition_id"]: row
                  for row in audit["baseline_transition_comparison"]}
    assert comparison["ArII:4p1->4s1"]["nist_wavelength_nm"] == pytest.approx(384.64956)
    assert comparison["ArII:4p2->4s2"]["classification"] == "pair_absent_in_local_nist_snapshot"
    assert comparison["ArII:4s1->g1"]["classification"] == "pair_absent_in_local_nist_snapshot"

    candidate = build_candidate_dataset(dataset, snapshot, target_map)
    rate_impact = compute_rate_impact(dataset, candidate)
    excitation = {
        row["process_id"]: row for row in rate_impact["ar2_collision_process_rows"]
        if row["kind"] == "excitation"
    }
    assert len(excitation) == 10
    assert excitation["exc:II:g1->4s1"]["rate_ratio_at_2eV"] == pytest.approx(0.2056, rel=1e-3)
    assert excitation["exc:II:4s2->4p2"]["rate_ratio_at_2eV"] == pytest.approx(1.3653, rel=1e-3)
    assert rate_impact["ground_doublet"]["g2_energy_shift_eV"] == pytest.approx(6.8e-7, rel=1e-3)


@pytest.mark.local_raw_data
def test_real_steady_state_counterfactual_is_documented_not_production() -> None:
    snapshot, _ = load_nist_ar_ii_snapshot(_ROOT)
    dataset = build_aligned_atm01_dataset(ATM01Assumptions())
    target_map, level_rows = select_target_levels(snapshot)
    audit = build_mapping_audit(snapshot, dataset, target_map, level_rows)
    candidate = build_candidate_dataset(dataset, snapshot, target_map)
    steady = compute_steady_state_impact(dataset, candidate, audit)
    assert steady["baseline"]["residual_relative"] < 1e-15
    assert steady["nist_candidate"]["residual_relative"] < 1e-15
    assert steady["nist_candidate"]["conservation_relative_error"] < 1e-12
    states = {row["state_id"]: row for row in steady["state_rows"]}
    assert states["ArII:4s1"]["candidate_over_baseline"] > 1e3
    assert states["ArII:4s2"]["candidate_over_baseline"] < 0.1
    assert states["ArII:4p1"]["candidate_over_baseline"] > 1e3
    assert len(steady["design_line_impact"]) == 3
    assert len(steady["caveats"]) == 3
    assert steady["nist_candidate"]["ar_ii_fraction"] == pytest.approx(
        steady["baseline"]["ar_ii_fraction"], rel=1e-3,
    )

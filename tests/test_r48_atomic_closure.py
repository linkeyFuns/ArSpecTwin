"""Asset-free tests for R4.8 mixed-charge, ablation and truncation analysis helpers."""

from __future__ import annotations

import pytest
from test_r42_physical_broadening_and_state_contract import _synthetic_model

from scripts.r48_ablation import build_variant
from scripts.r48_mixed_charge_closure import (
    TE_GRID,
    cosine,
    master_grid,
    norm_config,
    validate_ci_temperatures,
    verify_level_tables,
)
from scripts.r48_truncation_analysis import by_policy, summarize_rows


def test_mixed_identity_helpers() -> None:
    assert norm_config("3p4.4p1") == "3p44p1"
    assert norm_config("3p4 4p1") == "3p44p1"
    assert cosine({"3p5": 2.0, "3p44s1": 1.0}, {"3p5": 4.0, "3p44s1": 2.0}) == pytest.approx(1.0)
    assert cosine({"3p5": 1.0}, {"3p44s1": 1.0}) == 0.0
    grid = master_grid()
    assert len(grid) == 64
    assert grid[0] == pytest.approx(1.0e-5)
    assert grid[-1] == pytest.approx(150.0)


def _row(segment_values: dict[str, float], failed: str | None = None) -> dict:
    criteria = {
        "charge_fraction_max_change_pp_le_2": True,
        "visible_NIR_radiance_relative_change_le_10pct": True,
        "main_nonweak_line_change_le_10pct": True,
        "key_line_ratio_change_le_10pct": True,
        "tagged_cascade_effective_rate_change_le_10pct": True,
        "net_high_effective_rate_change_le_10pct": True,
    }
    if failed:
        criteria[failed] = False
    segment = {
        "criteria": criteria,
        "all_criteria_met": failed is None,
        "fraction_delta_signed_pp": {"ArI": -1.0, "ArII": 1.0, "ArIII": 0.0},
        "charge_fraction_max_abs_change_pp": 1.0,
        "visible_NIR_abs_relative_change": segment_values.get("visible", 0.02),
        "main_nonweak_line_max_abs_relative_change": 0.01,
        "key_line_ratio_relative_changes": {"key": 0.03},
        "tagged_cascade_abs_relative_change": 0.01,
        "net_high_effective_rate_abs_relative_change": 0.2,
        "net_high_flux_abs_delta_m-3_s-1": 1.0e12,
    }
    return {
        "te_eV": 1.0, "input_ne_m3": 1e16, "temperature_policy": "frozen_default",
        "passed": failed is None,
        "C10_to_E15": segment,
        "E15_to_E20": segment | {"visible_NIR_abs_relative_change": 0.005},
    }


def test_truncation_summary_attributes_failed_criteria() -> None:
    rows = [
        _row({"visible": 0.15}, failed="visible_NIR_radiance_relative_change_le_10pct"),
        _row({"visible": 0.03}),
    ]
    summary = summarize_rows(rows)
    segment = summary["C10_to_E15"]
    assert segment["condition_count"] == 2
    assert segment["passed_count"] == 1
    assert segment["failed_criteria_counts"] == {
        "visible_NIR_radiance_relative_change_le_10pct": 1
    }
    assert segment["max_abs"]["visible_NIR_abs_relative_change"] == pytest.approx(0.15)
    assert segment["max_abs_fraction_delta_pp"] == pytest.approx(1.0)
    assert segment["max_abs_key_line_ratio_change"] == pytest.approx(0.03)
    assert by_policy(rows) == {"frozen_default": {"rows": 2, "passed": 1}}


def test_ablation_variant_builder_identity_and_missing_sources() -> None:
    model = _synthetic_model()
    variant, manifest = build_variant(
        model.dataset, model.dataset, "r48_empty_variant", False, False, False,
    )
    assert variant.snapshot.snapshot_id == "r48_empty_variant"
    assert len(variant.processes) == len(model.dataset.processes)
    assert manifest["process_count"] == len(model.dataset.processes)
    assert manifest["research_only"] is True
    assert manifest["production_admission"] is False
    with pytest.raises(ValueError, match="missing required source records"):
        build_variant(model.dataset, model.dataset, "bad", True, False, False)


def test_cross_run_level_identity_is_mandatory() -> None:
    base = [
        {"index": 0, "energy_eV": 0.0, "configuration": "3p6", "two_j": 0, "parity": "even"},
        {"index": 1, "energy_eV": 12.3, "configuration": "3p5.4s1", "two_j": 4,
         "parity": "odd"},
    ]
    check = verify_level_tables({"ci": base, "rr_seg0": [dict(row) for row in base]})
    assert check["consistent"] is True
    assert check["level_count"] == 2
    changed_config = [dict(row) for row in base]
    changed_config[1]["configuration"] = "3p5.4p1"
    with pytest.raises(ValueError, match="identity mismatch"):
        verify_level_tables({"ci": base, "rr_seg0": changed_config})
    changed_energy = [dict(row) for row in base]
    changed_energy[1]["energy_eV"] = 12.5
    with pytest.raises(ValueError, match="energy mismatch"):
        verify_level_tables({"ci": base, "rr_seg0": changed_energy})
    with pytest.raises(ValueError, match="index set mismatch"):
        verify_level_tables({"ci": base, "rr_seg0": base[:1]})
    with pytest.raises(ValueError, match="no level tables"):
        verify_level_tables({})


def test_ci_temperature_axis_must_match_pointwise() -> None:
    validate_ci_temperatures(TE_GRID, "test")
    with pytest.raises(ValueError, match="temperature axis mismatch"):
        validate_ci_temperatures(TE_GRID[:-1], "test")
    with pytest.raises(ValueError, match="temperature axis mismatch"):
        validate_ci_temperatures((1.0, 1.5, 2.0), "test")


def test_r49_detailed_lower_mapping_skips_count_mismatches() -> None:
    from types import SimpleNamespace

    from scripts.r49_mixed_charge_identity import build_detailed_lower_mapping

    parsed = SimpleNamespace(levels=[
        SimpleNamespace(index=1, configuration="3s23p5(2P)", j_value=0.5,
                        parity="odd", excitation_energy_eV=0.0),
        SimpleNamespace(index=2, configuration="3s23p44s(2D)", j_value=2.5,
                        parity="even", excitation_energy_eV=17.0),
        SimpleNamespace(index=3, configuration="3s23p44s(2D)", j_value=2.5,
                        parity="even", excitation_energy_eV=17.1),
    ])
    mixed = {
        43: {"index": 43, "configuration": "3p5", "two_j": 1, "parity": "odd",
             "energy_eV": 16.3},
        44: {"index": 44, "configuration": "3p4.4s1", "two_j": 5, "parity": "even",
             "energy_eV": 32.1},
    }
    mapping, mc_count, meta = build_detailed_lower_mapping(parsed, mixed)
    assert mapping == {43: 1}
    assert mc_count == 3
    assert meta["mapped_levels"] == 1
    assert meta["skipped_groups"] == [
        {"configuration_2J_parity": ["3p4.4s1", 5, "even"],
         "mc_count": 2, "mixed_count": 1}
    ]


def test_r491_fac_neutral_fingerprints_reject_wrong_parity_and_energy() -> None:
    from types import SimpleNamespace

    from scripts.r491_atomic_identity import FOUR_P, FOUR_S, match_neutral_4p

    states = [
        SimpleNamespace(level_id=state, configuration="3p5.4s1", degeneracy=weight,
                        energy_eV=11.0 + i * 0.15)
        for i, (state, weight) in enumerate(zip(FOUR_S, (5, 3, 1, 3), strict=True))
    ] + [
        SimpleNamespace(level_id=state, configuration="3p5.4p1", degeneracy=7,
                        energy_eV=13.0 + i * 0.1)
        for i, state in enumerate(FOUR_P)
    ]
    lines = [SimpleNamespace(upper_level_id=FOUR_P[0], lower_level_id=FOUR_S[0],
                             einstein_a_s=100.0)]
    dataset = SimpleNamespace(snapshot=SimpleNamespace(levels=states, transitions=lines))
    fac = {
        i: {"index": i, "configuration": state.configuration, "two_j": state.degeneracy - 1,
            "degeneracy": state.degeneracy, "energy_eV": state.energy_eV, "parity": "odd" if i < 4
            else "even"}
        for i, state in enumerate(states[:5])
    }
    fac_lines = [{"upper_index": 4, "lower_index": 0, "a_s": 100.0}]
    assert match_neutral_4p(dataset, fac, fac_lines)[0] == {4: FOUR_P[0]}
    fac[4]["parity"] = "odd"
    assert match_neutral_4p(dataset, fac, fac_lines)[0] == {}
    fac[4]["parity"] = "even"
    fac[4]["energy_eV"] = 17.0
    assert match_neutral_4p(dataset, fac, fac_lines)[0] == {}


def test_r491_rate_triplet_rejects_bad_balance_grid_and_quality() -> None:
    from arspectwin.kinetics.three_body_balance import three_body_from_ionization
    from scripts.r491_atomic_identity import validate_rate_triplet

    rates = [1e-18] * len(TE_GRID)
    reverse = [three_body_from_ionization(k, te, ionization_energy_eV=20.0,
                                         neutral_statistical_weight=3,
                                         ion_statistical_weight=4)
               for k, te in zip(rates, TE_GRID, strict=True)]
    ci = {"threshold_eV": 20.0, "ci_rates_m3_s": rates, "tbr_rates_m6_s": reverse}
    rr = {"threshold_eV": 20.0, "rates_m3_s": rates, "quality": {
        "integration_quality_passed": True,
        "temperatures": [{"temperature_eV": te, "trapezoid_m3_s": rate}
                         for te, rate in zip(TE_GRID, rates, strict=True)],
    }}
    inputs = {"gap": 20.0, "neutral_weight": 3, "ion_weight": 4}
    assert validate_rate_triplet(ci, rr, **inputs)["max_balance_relative_error"] == 0
    with pytest.raises(ValueError, match="CI threshold"):
        validate_rate_triplet(ci, rr, **(inputs | {"gap": 20.1}))
    with pytest.raises(ValueError, match="TBR detailed balance"):
        validate_rate_triplet(ci | {"tbr_rates_m6_s": rates}, rr, **inputs)
    rr["quality"]["integration_quality_passed"] = False
    with pytest.raises(ValueError, match="RR integration quality"):
        validate_rate_triplet(ci, rr, **inputs)


def test_r491_replay_rejects_stale_or_changed_evidence(tmp_path) -> None:
    import hashlib
    import json

    from scripts.r49_truncation_ablation import read_bound_replay

    rows = [{"value": 3.0}]
    digest = hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()
    replay = {
        "candidate_dataset_sha256": "a" * 64, "candidate_snapshot_id": "sample",
        "result_digest_sha256": digest,
        "rows": rows,
    }
    path = tmp_path / "replay.json"
    path.write_text(json.dumps(replay), encoding="utf-8")
    assert read_bound_replay(path, "a" * 64, "sample")[0] == replay
    with pytest.raises(ValueError, match="dataset hash mismatch"):
        read_bound_replay(path, "b" * 64, "sample")
    rows[0]["value"] = 5.0
    path.write_text(json.dumps(replay), encoding="utf-8")
    with pytest.raises(ValueError, match="result digest mismatch"):
        read_bound_replay(path, "a" * 64, "sample")


def test_r491_triplet_join_rejects_duplicate_missing_and_failed_overlap() -> None:
    from scripts.r49_candidate_assembly import collect_triplets

    ci = {"lower_fac_index": 18, "status": "computed_positive"}
    ion = {"upper_fac_index": 87, "blocks": [ci]}
    rr = {"lower_fac_index": 18, "upper_fac_index": 87}
    summary = {"overlap_gate_passed": True, "target_channels": [rr]}
    assert collect_triplets({"target_records": [ion]}, summary) == {(87, 18): (ci, rr)}
    with pytest.raises(ValueError, match="duplicate CI"):
        collect_triplets({"target_records": [ion, ion]}, summary)
    with pytest.raises(ValueError, match="duplicate RR"):
        collect_triplets({"target_records": [ion]}, summary | {"target_channels": [rr, rr]})
    with pytest.raises(ValueError, match="channel sets differ"):
        collect_triplets({"target_records": [ion]}, summary | {"target_channels": []})
    with pytest.raises(ValueError, match="overlap gate failed"):
        collect_triplets({"target_records": [ion]}, summary | {"overlap_gate_passed": False})


def test_r491_replay_rejects_inconsistent_segment_summary() -> None:
    from collections import Counter

    from scripts.r47_truncation_replay import build_conditions
    from scripts.r49_truncation_ablation import verified_passes

    conditions = build_conditions()
    segment = {"criteria": {str(i): True for i in range(6)}, "all_criteria_met": True}
    rows = [{"te_eV": te, "input_ne_m3": ne, "temperature_policy": policy, "passed": True,
             "C10_to_E15": segment, "E15_to_E20": segment} for te, ne, policy in conditions]
    counts = Counter(policy for _, _, policy in conditions)
    evidence = {"rows": rows, "passes_by_policy": counts}
    assert verified_passes(evidence, "control") == counts
    segment["criteria"]["0"] = False
    with pytest.raises(ValueError, match="segment pass conflicts"):
        verified_passes(evidence, "control")


def test_r491_triplet_roster_rejects_shared_omissions() -> None:
    from scripts.r49_candidate_assembly import verify_triplet_roster

    historical = {(87, lower) for lower in range(12)}
    admitted = {(87, lower) for lower in (4, 5, 6)}
    verify_triplet_roster(historical, admitted, {4, 5, 6})
    with pytest.raises(ValueError, match="historical triplets"):
        verify_triplet_roster(historical - {(87, 4)}, admitted - {(87, 4)}, {4, 5, 6})
    with pytest.raises(ValueError, match="calibrated.*roster changed"):
        verify_triplet_roster(historical, admitted - {(87, 4)}, {4, 5, 6})


def test_r49_adjoint_matches_two_state_population_derivative() -> None:
    import numpy as np

    from scripts.r49_process_diagnostics import adjoint_response

    matrix = np.array([[-2.0, 3.0], [2.0, -3.0]])
    population = np.array([0.6, 0.4])
    adjoint = adjoint_response(matrix, np.array([[0.0], [1.0]]))
    forward_flux = 2.0 * population[0]
    inferred_derivative = forward_flux * (adjoint[0, 0] - adjoint[1, 0])
    assert inferred_derivative == pytest.approx(2.0 * 3.0 / (2.0 + 3.0) ** 2)


def test_r49_ce_group_label_strips_configuration_prefix() -> None:
    from scripts.r49_ar1_ce_layering import group_label

    assert group_label("3p5.3d1") == "3d1"
    assert group_label("3p5.5s1") == "5s1"
    assert group_label("3p5") == "ground"

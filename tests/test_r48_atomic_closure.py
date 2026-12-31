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


def test_r49_mixed_ar1_4p_mapping_is_by_two_j_and_energy() -> None:
    from types import SimpleNamespace

    from scripts.r49_candidate_assembly import map_mixed_ar1_4p

    frozen = {
        "ArI:T06": SimpleNamespace(j_value=1.0, energy_eV=12.907),
        "ArI:T07": SimpleNamespace(j_value=3.0, energy_eV=13.076),
        "ArI:T08": SimpleNamespace(j_value=2.0, energy_eV=13.095),
        "ArI:T09": SimpleNamespace(j_value=1.0, energy_eV=13.153),
        "ArI:T10": SimpleNamespace(j_value=2.0, energy_eV=13.172),
        "ArI:T11": SimpleNamespace(j_value=0.0, energy_eV=13.273),
        "ArI:T12": SimpleNamespace(j_value=1.0, energy_eV=13.283),
        "ArI:T13": SimpleNamespace(j_value=2.0, energy_eV=13.302),
        "ArI:T14": SimpleNamespace(j_value=1.0, energy_eV=13.328),
        "ArI:T15": SimpleNamespace(j_value=0.0, energy_eV=13.480),
    }
    mixed = {}
    for index, (two_j, energy) in enumerate(
        [(4, 20.1), (0, 20.0), (4, 20.2), (2, 19.9), (0, 20.1),
         (4, 20.0), (2, 20.1), (2, 20.0), (6, 19.8), (2, 20.2)],
        start=17,
    ):
        mixed[index] = {
            "index": index, "configuration": "3p5.4p1", "two_j": two_j,
            "energy_eV": energy,
        }
    mapping = map_mixed_ar1_4p(mixed, frozen)
    assert mapping[18] == "ArI:T11"
    assert mapping[21] == "ArI:T15"
    assert mapping[25] == "ArI:T07"
    assert set(mapping.values()) == set(frozen)
    broken = dict(mixed)
    del broken[17]
    with pytest.raises(ValueError, match="mapping count mismatch"):
        map_mixed_ar1_4p(broken, frozen)


def test_r49_ce_group_label_strips_configuration_prefix() -> None:
    from scripts.r49_ar1_ce_layering import group_label

    assert group_label("3p5.3d1") == "3d1"
    assert group_label("3p5.5s1") == "5s1"
    assert group_label("3p5") == "ground"

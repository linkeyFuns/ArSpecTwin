"""P1-00 baseline audit helpers and configuration-boundary tests."""

from __future__ import annotations

import math

import pytest

from arspectwin.simulate.ar_coupled_theory import build_atm01_dataset
from scripts.run_p1_baseline_audit import (
    DEFAULT_CONFIG,
    _build_instrument,
    _credibility_summary,
    _finite_csv_cell,
    _load_yaml,
    assign_group_isolated_split,
    audit_split_isolation,
    classify_physical_feasibility,
    instrument_sampling_metrics,
)


def _row(
    *,
    sample_id: str = "s1",
    layer: str = "core_aligned_23state",
    split: str = "train",
    te: float = 2.0,
    ne: float = 1.0e17,
    inventory: float = 1.0e18,
) -> dict[str, str]:
    return {
        "sample_id": sample_id,
        "layer": layer,
        "split": split,
        "model_family": "aligned_23state_maxwellian",
        "distribution_family": "maxwellian_reference",
        "energy_gap_convention": "",
        "tbr_mode": "detailed_balance",
        "electron_temperature_eV": str(te),
        "electron_density_m3": str(ne),
        "total_argon_m3": str(inventory),
        "neutral_argon_density_m3": "",
    }


def test_p1_config_domain_matches_declared_atm01_applicability() -> None:
    config = _load_yaml(DEFAULT_CONFIG)
    assert config["evidence_level"] == "E3"
    dataset = build_atm01_dataset()
    applicability = dataset.processes[0].applicability
    assert applicability is not None
    assert float(config["model_domain"]["temperature_min_eV"]) == applicability.temperature_min_eV
    assert float(config["model_domain"]["temperature_max_eV"]) == applicability.temperature_max_eV
    assert float(config["model_domain"]["density_min_m3"]) == applicability.density_min_m3
    assert float(config["model_domain"]["density_max_m3"]) == applicability.density_max_m3


def test_physical_feasibility_categories() -> None:
    config = _load_yaml(DEFAULT_CONFIG)
    physical = classify_physical_feasibility(_row(ne=1.0e17), config)
    assert physical["physical_feasibility_category"] == "physical_feasible"
    conditioned = classify_physical_feasibility(_row(ne=5.0e18), config)
    assert conditioned["physical_feasibility_category"] == "conditioned_external_electron_density"
    nonphysical = classify_physical_feasibility(_row(ne=5.0e19), config)
    assert nonphysical["physical_feasibility_category"] == "nonphysical_limit"
    outside = classify_physical_feasibility(_row(te=0.5), config)
    assert outside["physical_feasibility_category"] == "outside_model_applicability"
    eedf_row = _row(ne=1.0e17, inventory=1.0e20)
    eedf_row["neutral_argon_density_m3"] = "1e20"
    assert classify_physical_feasibility(eedf_row, config)[
        "physical_feasibility_category"
    ] == "physical_feasible"


def test_group_isolated_split_keeps_groups_together_and_splits_nonempty() -> None:
    config = _load_yaml(DEFAULT_CONFIG)
    rows = []
    for index in range(12):
        layer = f"layer-{index // 4}"
        rows.append(_row(sample_id=f"s{index}", layer=layer, split="train"))
    first = assign_group_isolated_split(rows, config)
    second = assign_group_isolated_split(rows, config)
    assert first == second
    assert first["group_isolated"] is True
    assert first["groups_spanning_splits"] == []
    assert all(count > 0 for count in first["split_counts"].values())
    assert sum(first["split_counts"].values()) == len(rows)


def test_split_audit_detects_leakage_and_neighbor_overlap() -> None:
    config = _load_yaml(DEFAULT_CONFIG)
    rows = [
        _row(sample_id="train-1", split="train", te=2.0, ne=1.0e17),
        _row(sample_id="blind-1", split="blind", te=2.01, ne=1.02e17),
        _row(sample_id="val-1", layer="other", split="validation", te=2.0, ne=1.0e17),
    ]
    audit = audit_split_isolation(rows, config)
    assert audit["current_groups_spanning_split_count"] >= 1
    assert audit["blind_cases_with_non_blind_neighbor_count"] == 1
    assert audit["blind_neighbors"][0]["nearest_non_blind_sample_id"] == "train-1"


def test_instrument_sampling_separates_historical_and_p1_configs() -> None:
    config = _load_yaml(DEFAULT_CONFIG)
    historical_spec = config["instruments"]["historical_atm03"]
    p1_spec = config["instruments"]["p1_visible_nir"]
    historical = _build_instrument(historical_spec)
    p1 = _build_instrument(p1_spec)
    historical_metrics = instrument_sampling_metrics(historical_spec, historical)
    p1_metrics = instrument_sampling_metrics(p1_spec, p1)
    assert historical.pixel_edges_m.size == 129
    assert p1.pixel_edges_m.size == 4097
    assert historical_metrics["samples_per_fwhm"] < 1.0
    assert historical_metrics["sampling_adequate"] is False
    assert p1_metrics["samples_per_fwhm"] >= 2.0
    assert p1_metrics["sampling_adequate"] is True
    assert math.isclose(
        historical_metrics["samples_per_fwhm"],
        0.15 / ((950.0 - 300.0) / 128.0),
        rel_tol=1e-9,
    )


def test_finite_csv_cell_rejects_non_finite_values() -> None:
    assert _finite_csv_cell("x", True) == "true"
    assert _finite_csv_cell("x", None) == ""
    assert _finite_csv_cell("x", 1.5) == "1.5"
    with pytest.raises(ValueError):
        _finite_csv_cell("x", float("nan"))
    with pytest.raises(ValueError):
        _finite_csv_cell("x", float("inf"))
    with pytest.raises(ValueError):
        _finite_csv_cell("x", "line\nbreak")


def test_config_binds_atm03_verification_identity() -> None:
    config = _load_yaml(DEFAULT_CONFIG)
    assert config["input_atm03"]["run_id"] == "5df7a0ef05d8"
    assert config["input_atm03"]["verification_sha256"] == (
        "b31a5e5e6d12c91a7cf184a0dc22151cab222d5ca7da0747a9ba5f7e6a04baa9"
    )


def test_credibility_summary_uses_radiance_weighted_mask(tmp_path) -> None:
    run_dir = tmp_path / "atm03"
    run_dir.mkdir()
    (run_dir / "line_radiances.csv").write_text(
        "sample_id,integrated_line_radiance_W_m2_sr,label_mask\n"
        "s1,3.0,true\n"
        "s1,1.0,false\n",
        encoding="utf-8",
    )
    rows = [{"sample_id": "s1", "layer": "core_aligned_23state"}]
    summary = _credibility_summary(run_dir, rows)
    entry = summary["core_aligned_23state"]
    assert entry["mean_credible_radiance_fraction"] == pytest.approx(0.75)
    assert entry["max_masked_radiance_fraction"] == pytest.approx(0.25)
    assert entry["mean_masked_line_count"] == pytest.approx(1.0)

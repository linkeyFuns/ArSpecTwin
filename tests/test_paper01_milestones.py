"""Paper 1 milestone protocol, leakage and integrity negative tests."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from scripts.paper01_common import assert_truth_isolated
from scripts.run_atm03r_audit import (
    _assert_file_sha256,
    _assert_observation_shape,
    build_split_protocol,
    validate_dataset_files,
)
from scripts.run_atm04_robust_inversion import _classify
from scripts.run_atm07_mismatch_uncertainty import _signed_bias


def _sample_row(index: int, layer: str, te: float, ne: float) -> dict[str, str]:
    return {
        "sample_id": f"s{index}",
        "layer": layer,
        "model_family": (
            "public_ar1_15state_eedf" if layer == "eedf_shape_public_ar1"
            else "aligned_23state_maxwellian"
        ),
        "distribution_family": (
            "maxwellian_reference" if layer != "eedf_shape_public_ar1"
            else ("maxwellian_reference" if index % 2 else "druyvesteyn_same_mean")
        ),
        "energy_gap_convention": "atomic_gap" if layer == "eedf_shape_public_ar1" else "",
        "tbr_mode": "detailed_balance",
        "electron_temperature_eV": str(te),
        "electron_density_m3": str(ne),
        "total_argon_m3": "1e18",
        "neutral_argon_density_m3": "1e20" if layer == "eedf_shape_public_ar1" else "",
    }


def test_truth_isolation_rejects_hidden_truth_keys() -> None:
    assert_truth_isolated({
        "observation": {"shape": [29]},
        "parameter_specs": {"initial_temperature_eV": 2.0},
    })
    with pytest.raises(ValueError):
        assert_truth_isolated({
            "observation": {"shape": [29]},
            "truth_temperature_eV": 2.0,
        })
    with pytest.raises(ValueError):
        assert_truth_isolated({"model": {"true_model": "hidden"}})


def test_split_protocol_groups_no_leakage_and_keeps_noise_seeds_together() -> None:
    rows = [
        _sample_row(i, "core_aligned_23state", 1.5 if i % 2 else 2.5, 1e17 if i < 5 else 3e17)
        for i in range(8)
    ] + [
        _sample_row(i + 8, "eedf_shape_public_ar1", 2.0, 1e17)
        for i in range(4)
    ]
    protocol = build_split_protocol(rows, 123)
    assert protocol["protocol_version"] == "atm03r-split-v0.2.0"
    assert protocol["groups_spanning_splits"] == []
    assert protocol["model_parameter_regions_spanning_splits"] == []
    assert sum(protocol["split_counts"].values()) == len(rows)
    assert all(count > 0 for count in protocol["split_counts"].values())
    assert protocol["noise_seed_grouping"]["same_sample_seeds_kept_together"] is True
    assert protocol["cross_model_holdout"]["held_out_blind_sample_count"] == 4


def test_integrity_negative_checks_missing_tamper_and_axis(tmp_path) -> None:
    with pytest.raises(FileNotFoundError):
        validate_dataset_files(tmp_path / "missing")
    target = tmp_path / "artifact.txt"
    target.write_text("original", encoding="utf-8")
    with pytest.raises(ValueError):
        _assert_file_sha256(target, "0" * 64)
    with pytest.raises(ValueError):
        _assert_observation_shape((48, 128), (96, 128))


def test_atm04_classification_and_signed_bias() -> None:
    fit = {
        "result": SimpleNamespace(status="converged", reason_code=None),
        "identifiability": SimpleNamespace(is_locally_full_rank=True),
        "estimated_temperature_eV": 2.01,
        "estimated_density_m3": 1.05e17,
    }
    label, te_err, ne_err = _classify(
        fit, 2.0, 1.0e17, truth_model="aligned_23state_nominal",
    )
    assert label == "converged_accurate"
    assert te_err == pytest.approx(0.005)
    assert ne_err == pytest.approx(0.05)
    mismatch_fit = dict(fit)
    mismatch_fit["result"] = SimpleNamespace(status="blocked", reason_code="fit_budget_exhausted")
    label_block, _, _ = _classify(
        mismatch_fit, 2.0, 1.0e17, truth_model="aligned_23state_nominal",
    )
    assert label_block == "budget_exhausted"
    assert _signed_bias(2.1, 2.0) == pytest.approx(0.05)
    assert _signed_bias(None, 2.0) is None

"""Regression checks for R2.2 offline cross-validation and weighting."""
import numpy as np
import pytest

from scripts.r2_1_temperature_study import NODES, interpolate
from scripts.r2_2_temperature_validation import conditions, mixed_holdout, weighted_quantile


@pytest.mark.parametrize("method", ["linear-te", "linear-log-te", "pchip-log-log"])
def test_rebuilds_assembly_knots_without_held_source_value(method: str) -> None:
    x = np.array([0.5, 1.3, 2.1, 3.1, 4.6])
    y = np.array([[2.0, 50.0, 4.0, 6.0, 7.0]])
    errors, held = mixed_holdout(x, y, method)
    assert held == [1.3, 2.1, 3.1]
    source_x, source_y = np.delete(x, 1), np.delete(y, 1, axis=1)
    knot_values = interpolate(source_x, source_y, NODES, "linear-te")
    merged = np.unique(np.concatenate((source_x, NODES)))
    expected_values = np.array([
        source_y[0, np.where(source_x == t)[0][0]] if t in source_x
        else knot_values[0, np.where(t == NODES)[0][0]] for t in merged
    ])[None, :]
    prediction = interpolate(merged, expected_values, np.array([1.3]), method)[0, 0]
    assert errors[0, 0] == pytest.approx(abs(prediction - 50) / 50)
    changed = y.copy()
    changed[0, 1] = 200
    changed_error, _ = mixed_holdout(x, changed, method)
    assert changed_error[0, 0] == pytest.approx(abs(prediction - 200) / 200)


def test_weighted_quantiles_disclose_missing_weight() -> None:
    result = weighted_quantile(np.array([1.0, 4.0, 8.0]), np.array([9.0, 1.0, 0.0]))
    assert result == {"p50": 1.0, "p95": 4.0, "p99": 4.0, "max": 4.0, "total_weight": 10.0}
    absent = weighted_quantile(np.array([1.0, 3.0]), np.zeros(2))
    assert absent["p95"] is None
    assert absent["total_weight"] == 0


def test_mislabeled_reference_cannot_be_skipped(tmp_path) -> None:
    (tmp_path / "strict-fixed.cli.json").write_text('{"model_id":"wrong-model"}', encoding="utf-8")
    with pytest.raises(ValueError, match="wrong reference model in strict-fixed"):
        conditions(tmp_path)


def test_quasineutral_prototype_identity_binds_source_method_and_request() -> None:
    from types import SimpleNamespace

    from scripts.r2_1_temperature_study import Pairs
    from scripts.r2_2_temperature_validation import bind_quasineutral

    pair = Pairs(
        (), (), np.array([[2.0, 3.0]]), np.array([1.0]), np.array([2]), np.array([4]), "a" * 64,
    )
    loaded = SimpleNamespace(entry={"dataset_sha256": "b" * 64})
    values = {"mode": "quasineutral", "te_eV": 1.3, "method": "linear-te", "ne_m3": 10.0}
    result = bind_quasineutral(values, loaded, pair, 1.3, "linear-te")
    for alternate in (
        bind_quasineutral(values, loaded, pair, 1.3, "linear-log-te"),
        bind_quasineutral(values, loaded, pair, 1.7, "linear-te"),
    ):
        assert alternate["condition_identity"] != result["condition_identity"]
        assert alternate["observation_identity"] != result["observation_identity"]
    assert result["raw_source_sha256"] == "a" * 64
    assert result["dataset_sha256"] == "b" * 64
    assert result["input"]["mode"] == "quasineutral"
    assert any("production" in warning for warning in result["warnings"])

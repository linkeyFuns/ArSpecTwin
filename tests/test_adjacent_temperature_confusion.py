"""Adjacent-pair selection and residual checks on synthetic line arrays."""

from pathlib import Path

import numpy as np
import pytest

from workflows.build_m2_adjacent_temperature_confusion import analyze, build


def library():
    samples = [
        dict(
            sample_id=i,
            temperature_eV=float(t),
            density_m3=float(n),
            beta_1s4=float(b),
            beta_1s2=1.0,
            onset_policy="fixture",
        )
        for i, (t, n, b) in enumerate(
            (t, n, b) for t in range(1, 6) for n in (1, 2) for b in (0, 1)
        )
    ]
    values = np.array([np.exp(np.arange(10) * s["temperature_eV"] * 0.01) for s in samples])
    return samples, values


def test_adjacent_domains_density_restrictions_and_residuals():
    samples, values = library()
    ids = [f"line-{i}" for i in range(10)]
    summary, nearest, thresholds = analyze(values, samples, ids, ids[:2], (0.01, 0.05, 0.1))
    assert len(summary) == 32
    assert len(nearest) == 192
    assert len(thresholds) == 96
    for row in nearest:
        assert {row["query_temperature_eV"], row["alternative_temperature_eV"]} == {
            row["temperature_a_eV"],
            row["temperature_b_eV"],
        }
        if row["density_mode"] == "known":
            assert row["query_density_m3"] == row["alternative_density_m3"]
        if row["domain"] == "positive_beta_only":
            assert row["query_beta_1s4"] > 0 and row["alternative_beta_1s4"] > 0
        assert row["distance_log_minimax"] == pytest.approx(row["max_profiled_log_residual"])
    for row in summary:
        assert row["compared_unordered_pairs"] == (
            (2 if row["density_mode"] == "known" else 4)
            * (1 if row["domain"] == "positive_beta_only" else 4)
        )
    for a, b in zip(summary[::2], summary[1::2], strict=True):
        assert a["feature_set"] == "two_lines" and b["feature_set"] == "ten_lines"
        assert b["minimum_log_distance"] >= a["minimum_log_distance"]


def test_free_brightness_and_exact_ties_use_first_saved_index():
    samples, values = library()
    ids = [str(i) for i in range(10)]
    _, original, _ = analyze(values, samples, ids, ids[:2], (0.05,))
    _, scaled, _ = analyze(values * np.arange(1, 21)[:, None], samples, ids, ids[:2], (0.05,))
    np.testing.assert_allclose(
        [r["distance_log_minimax"] for r in original],
        [r["distance_log_minimax"] for r in scaled],
        atol=1e-14,
        rtol=0,
    )
    _, ties, _ = analyze(np.ones_like(values), samples, ids, ids[:2], (0.05,))
    for row in ties:
        eligible = [
            s["sample_id"]
            for s in samples
            if s["temperature_eV"] in (row["temperature_a_eV"], row["temperature_b_eV"])
            and s["temperature_eV"] != row["query_temperature_eV"]
            and (row["density_mode"] == "unknown" or s["density_m3"] == row["query_density_m3"])
            and (row["domain"] != "positive_beta_only" or s["beta_1s4"] > 0)
        ]
        assert row["alternative_sample_id"] == min(eligible)


def test_missing_adjacent_coverage_and_nonpositive_lines_rejected():
    samples, values = library()
    ids = [str(i) for i in range(10)]
    with pytest.raises(ValueError):
        analyze(values[:16], samples[:16], ids, ids[:2], (0.05,))
    values[0, 0] = 0
    with pytest.raises(ValueError):
        analyze(values, samples, ids, ids[:2], (0.05,))


def test_existing_output_is_rejected_before_reading_sources(tmp_path: Path):
    with pytest.raises(FileExistsError):
        build(tmp_path / "missing", tmp_path)


def test_exact_five_percent_boundary_uses_inherited_tolerance():
    samples, _ = library()
    values = np.exp(
        np.array([s["temperature_eV"] for s in samples])[:, None]
        * 2
        * np.log1p(0.05)
        * np.linspace(0, 1, 10)
    )
    ids = [str(i) for i in range(10)]
    _, _, thresholds = analyze(values, samples, ids, [ids[0], ids[9]], (0.01, 0.05))
    for row in thresholds:
        assert row["ambiguous_query_count"] == (
            row["sample_count"] if row["fractional_mismatch_limit"] == 0.05 else 0
        )

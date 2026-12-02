"""Real saved-library integration; no population or instrument computation."""

import csv
import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "reports/m2_escape_scan_20261022_v0.1.0"
CONFIG = ROOT / "configs/models/ar_i_multiline_confusion_stage160_v0.1.0.yaml"


def api():
    assert importlib.util.find_spec("workflows.build_m2_multiline_confusion") is not None, (
        "saved-library multi-line workflow is not implemented"
    )
    from workflows import build_m2_multiline_confusion

    return build_m2_multiline_confusion


@pytest.mark.local_reports
def test_real_library_retains_all_samples_and_monotone_gain_without_physics_replay(tmp_path):
    out = tmp_path / "confusion"
    m = api().build(BASE, CONFIG, out)
    assert m["status"] == "completed", m["error"]
    assert m["new_population_solves"] == m["new_rate_averages"] == 0
    assert m["source_forwards"] == m["instrument_forwards"] == 0
    with np.load(out / "shape-library.npz") as z, np.load(BASE / "scan.npz") as old:
        assert z["line_radiance_W_m2_sr"].shape == (648, 10)
        ids = list(old["transition_ids"])
        expected = old["line_radiance_W_m2_sr"].reshape(648, 29)[
            :, [ids.index(t) for t in z["transition_ids"]]
        ]
        assert np.array_equal(z["line_radiance_W_m2_sr"], expected)
        assert z["distance_log_minimax"].shape == (2, 648, 648)
        assert np.all(z["distance_log_minimax"][1] + 2e-14 >= z["distance_log_minimax"][0])
    summary = json.loads((out / "confusion-reference.json").read_text(encoding="utf-8"))
    assert len(summary["comparisons"]) == 8
    for r in summary["comparisons"]:
        assert r["sample_count"] == (450 if r["domain"] == "positive_beta_only" else 648)
        assert (
            r["compared_unordered_pairs"]
            == {
                ("positive_beta_only", "known"): 22500,
                ("positive_beta_only", "unknown"): 67500,
                ("including_zero_boundary", "known"): 46656,
                ("including_zero_boundary", "unknown"): 139968,
            }[r["domain"], r["density_mode"]]
        )
    rows = list(csv.DictReader((out / "nearest-alternatives.csv").open(encoding="utf-8")))
    assert len(rows) == 4392
    assert all(r["query_temperature_eV"] != r["alternative_temperature_eV"] for r in rows)
    assert all(
        r["query_density_m3"] == r["alternative_density_m3"]
        for r in rows
        if r["density_mode"] == "known"
    )
    assert all(
        float(r["max_profiled_log_residual"])
        == pytest.approx(float(r["distance_log_minimax"]), abs=2e-14)
        for r in rows
    )
    assert api().inspect(out)["status"] == "completed"
    with (out / "nearest-alternatives.csv").open("a", encoding="utf-8") as f:
        f.write("tamper\n")
    with pytest.raises(ValueError, match="inventory"):
        api().inspect(out)


@pytest.mark.parametrize("values", [[True, 0.1], [0.1, 0.01], [0.0, 0.1]])
def test_invalid_thresholds_rejected_before_writing(tmp_path, values):
    data = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    data["fractional_mismatch_limits"] = values
    cfg = tmp_path / "invalid.yaml"
    cfg.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(ValueError):
        api().build(BASE, cfg, tmp_path / "invalid")
    assert not (tmp_path / "invalid").exists()


def test_existing_output_frozen_child_and_wrong_pair_rejected(tmp_path):
    out = tmp_path / "existing"
    out.mkdir()
    with pytest.raises((ValueError, FileExistsError)):
        api().build(BASE, CONFIG, out)
    with pytest.raises(ValueError):
        api().build(BASE, CONFIG, BASE / "child")
    data = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    data["pair_transition_ids"] = ["unknown", "unknown"]
    cfg = tmp_path / "bad-pair.yaml"
    cfg.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(ValueError):
        api().build(BASE, cfg, tmp_path / "invalid")
    assert not (tmp_path / "invalid").exists()

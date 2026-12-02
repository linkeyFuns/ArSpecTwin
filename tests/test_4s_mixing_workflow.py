"""One actual case exercises the new mixing+ablation path; baseline is saved."""

import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "reports/m2_ngfsrdw_comparison_20261022_v0.1.0"
ATOMIC = ROOT / "reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml"
SOURCE = ROOT / "data/manifests/ar_i_4s_mixing_stage158_v0.1.0.yaml"


pytestmark = pytest.mark.local_reports


def api():
    assert importlib.util.find_spec("workflows.build_m2_4s_mixing") is not None, (
        "sourced4s mixing/ablation workflow is not implemented"
    )
    from workflows import build_m2_4s_mixing

    return build_m2_4s_mixing


def test_bad_raw_source_hash_rejected_before_output_creation(tmp_path):
    source = yaml.safe_load(SOURCE.read_text())
    source["files"][0]["sha256"] = "sha256:" + "0" * 64
    path = tmp_path / "bad.yaml"
    path.write_text(yaml.safe_dump(source))
    with pytest.raises(ValueError, match="source identity"):
        api().build(BASE, ATOMIC, path, tmp_path / "new", case_indices=(4,))
    assert not (tmp_path / "new").exists()


def test_new_output_and_case_selection_contract(tmp_path):
    existing = tmp_path / "existing"
    existing.mkdir()
    with pytest.raises((ValueError, FileExistsError)):
        api().build(BASE, ATOMIC, SOURCE, existing, case_indices=(4,))
    with pytest.raises(ValueError):
        api().build(BASE, ATOMIC, SOURCE, BASE / "child", case_indices=(4,))
    for selected in [(), (4, 4), (True,), (-1,), (99,)]:
        with pytest.raises(ValueError):
            api().build(BASE, ATOMIC, SOURCE, tmp_path / "new", case_indices=selected)


def test_two_arm_one_case_mixing_ablation_and_duplicate_sensitivity(tmp_path):
    root = tmp_path / "one-case"
    result = api().build(BASE, ATOMIC, SOURCE, root, case_indices=(4,))
    assert result["status"] == "completed", result.get("error")
    report = json.loads((root / "mixing-reference.json").read_text())
    assert report["mixing_pairs"] == 6
    assert report["baseline_solves"] == 0
    assert result["new_rate_averages"] == 24
    assert result["population_solves"] == 16
    assert result["spectra_generated"] == 2
    assert not report["human_review_granted"] and not report["default_promoted"]
    with np.load(root / "spectra.npz") as z, np.load(BASE / "spectra.npz") as old:
        assert z["population_fraction"].shape == (2, 1, 15)
        assert np.array_equal(z["baseline_population_fraction"], old["population_fraction"][:, [4]])
        assert z["ablation_population_fraction"].shape == (2, 1, 6, 15)
        assert z["duplicate_last_population_fraction"].shape == (2, 1, 15)
        assert np.max(abs(z["line_ratio_factors"] - 1)) > 1e-5
        assert np.all(z["population_fraction"] >= 0)
        assert np.allclose(z["ablation_population_fraction"].sum(axis=-1), 1, atol=1e-12, rtol=0)
        assert np.allclose(z["matrix_s"].sum(axis=-2), 0, atol=1e-6, rtol=0)
    assert api().inspect(root)["content_sha256"] == result["content_sha256"]
    with (root / "rates.csv").open("a") as f:
        f.write("tampered\n")
    with pytest.raises(ValueError, match="inventory"):
        api().inspect(root)

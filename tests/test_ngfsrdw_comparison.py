"""Bound actual inputs, a one-case smoke run, and no historical baseline solve."""

import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "reports/m2_resonance_comparison_20261021_v0.1.0"
ATOMIC = ROOT / "reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml"
SOURCE = ROOT / "data/manifests/ar_i_ngfsrdw_stage157_v0.1.0.yaml"


pytestmark = pytest.mark.local_raw_data


def api():
    assert importlib.util.find_spec("workflows.build_m2_ngfsrdw_comparison") is not None, (
        "NGFSRDW numerical-to-spectrum workflow is not implemented"
    )
    from workflows import build_m2_ngfsrdw_comparison

    return build_m2_ngfsrdw_comparison


def test_input_source_drift_rejected_before_output_creation(tmp_path):
    source = yaml.safe_load(SOURCE.read_text())
    source["files"][0]["sha256"] = "sha256:" + "0" * 64
    f = tmp_path / "bad.yaml"
    f.write_text(yaml.safe_dump(source))
    output = tmp_path / "result"
    with pytest.raises(ValueError, match="source identity"):
        api().build(BASE, ATOMIC, f, output, case_indices=(4,))
    assert not output.exists()


def test_output_protection_and_case_controls(tmp_path):
    output = tmp_path / "existing"
    output.mkdir()
    with pytest.raises((ValueError, FileExistsError)):
        api().build(BASE, ATOMIC, SOURCE, output, case_indices=(4,))
    with pytest.raises(ValueError):
        api().build(BASE, ATOMIC, SOURCE, BASE / "new-child", case_indices=(4,))
    for indices in [(), (4, 4), (-1,), (True,), (99,)]:
        with pytest.raises(ValueError):
            api().build(BASE, ATOMIC, SOURCE, tmp_path / "unused", case_indices=indices)


def test_one_case_generates_two_new_networks_and_nonuniform_line_ratios(tmp_path):
    a = api()
    root = tmp_path / "actual-one-case"
    m = a.build(BASE, ATOMIC, SOURCE, root, case_indices=(4,))
    assert m["status"] == "completed", m.get("error")
    c = json.loads((root / "comparison.json").read_text())
    assert c["mapped_cross_sections"] == 39
    assert c["integrated_pairs"] == 34
    assert c["missing_pairs"] == 6
    assert c["actual_population_solves"] == 2
    assert c["baseline_population_solves"] == 0
    assert c["actual_spectra_generated"] == 2
    assert not c["human_review_granted"] and not c["default_promoted"]
    assert not c["complete_physical_4s_closure"]
    with np.load(root / "spectra.npz") as z, np.load(BASE / "spectra.npz") as old:
        assert z["population_fraction"].shape == (2, 1, 15)
        assert z["expected_linear_counts"].shape == (2, 1, 8192)
        assert np.array_equal(z["baseline_population_fraction"], old["population_fraction"][[4]])
        assert np.allclose(z["population_fraction"].sum(axis=-1), 1, rtol=0, atol=1e-12)
        assert np.all(z["population_fraction"] >= 0)
        assert np.max(abs(z["line_ratio_factors"] - 1)) > 0.01
        assert np.max(abs(z["matrix_s"].sum(axis=-2))) < 1e-6
    assert a.inspect(root)["content_sha256"] == m["content_sha256"]
    with (root / "rates-zero_onset.csv").open("a") as f:
        f.write("tampered\n")
    with pytest.raises(ValueError, match="inventory"):
        a.inspect(root)

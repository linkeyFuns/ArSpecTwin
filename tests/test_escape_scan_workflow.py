"""Small beta grid exercises saved reuse,source checking and nontrivial ratio screening."""

import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "reports/m2_4s_mixing_20261022_v0.1.0"
ATOMIC = ROOT / "reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml"
RAW = ROOT / "data/raw/nist_asd_ArI_nist_export_20260911.txt"
CONFIG = ROOT / "configs/models/ar_i_escape_scan_stage159_v0.1.0.yaml"


def api():
    assert importlib.util.find_spec("workflows.build_m2_escape_scan") is not None, (
        "two-resonance escape/ratio-robustness scan is not implemented"
    )
    from workflows import build_m2_escape_scan

    return build_m2_escape_scan


def config(tmp_path):
    data = yaml.safe_load(CONFIG.read_text())
    data["beta_1s4"] = [0.0, 1.0]
    data["beta_1s2"] = [0.0, 1.0]
    path = tmp_path / "small.yaml"
    path.write_text(yaml.safe_dump(data))
    return path


@pytest.mark.local_reports
def test_two_independent_betas_reuse_all18_baselines_without_new_spectra(tmp_path):
    root = tmp_path / "scan"
    m = api().build(BASE, ATOMIC, RAW, config(tmp_path), root)
    assert m["status"] == "completed", m.get("error")
    assert m["population_solves"] == 54
    assert m["reused_baselines"] == 18
    assert m["new_rate_averages"] == m["source_forwards"] == m["instrument_forwards"] == 0
    with np.load(root / "scan.npz") as z, np.load(BASE / "spectra.npz") as old:
        assert z["population_fraction"].shape == (2, 9, 2, 2, 15)
        assert np.array_equal(z["population_fraction"][:, :, 1, 1], old["population_fraction"])
        assert np.array_equal(
            z["line_radiance_W_m2_sr"][:, :, 1, 1], old["integrated_line_radiance_W_m2_sr"]
        )
        assert np.allclose(z["population_fraction"].sum(axis=-1), 1, rtol=0, atol=1e-12)
    report = json.loads((root / "escape-reference.json").read_text())
    assert report["candidate_upper_pairs"] == 45
    assert not report["human_review_granted"] and not report["default_promoted"]
    assert not report["radiation_transport_solved"]
    assert api().inspect(root)["status"] == "completed"
    with (root / "ratio-screening.csv").open("a") as f:
        f.write("tampered\n")
    with pytest.raises(ValueError, match="inventory"):
        api().inspect(root)


def test_output_and_config_controls(tmp_path):
    a = api()
    cfg = config(tmp_path)
    existing = tmp_path / "existing"
    existing.mkdir()
    with pytest.raises((FileExistsError, ValueError)):
        a.build(BASE, ATOMIC, RAW, cfg, existing)
    with pytest.raises(ValueError):
        a.build(BASE, ATOMIC, RAW, cfg, BASE / "child")
    data = yaml.safe_load(cfg.read_text())
    data["beta_1s4"] = [True, 1.0]
    cfg.write_text(yaml.safe_dump(data))
    with pytest.raises(ValueError):
        a.build(BASE, ATOMIC, RAW, cfg, tmp_path / "invalid")
    assert not (tmp_path / "invalid").exists()


@pytest.mark.local_reports
def test_raw_atomic_identity_mismatch_rejected_before_writing(tmp_path):
    raw = tmp_path / "other-raw.txt"
    raw.write_text("not the bound NIST source")
    with pytest.raises(ValueError, match="source"):
        api().build(BASE, ATOMIC, raw, config(tmp_path), tmp_path / "invalid")
    assert not (tmp_path / "invalid").exists()


@pytest.mark.parametrize("field", ["min_endpoint_ratio_change", "max_nuisance_ratio_factor"])
def test_boolean_screening_controls_rejected_before_writing(tmp_path, field):
    cfg = config(tmp_path)
    data = yaml.safe_load(cfg.read_text())
    data[field] = True
    cfg.write_text(yaml.safe_dump(data))
    with pytest.raises(ValueError):
        api().build(BASE, ATOMIC, RAW, cfg, tmp_path / "invalid")
    assert not (tmp_path / "invalid").exists()

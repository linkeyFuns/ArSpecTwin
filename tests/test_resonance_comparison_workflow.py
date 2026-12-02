"""A saved baseline is extended once, with no baseline solve or rate recomputation."""

import json
from importlib import import_module
from pathlib import Path

import numpy as np
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "reports/m2_population_spectra_20261021_v0.2.0"
ATOMIC = ROOT / "reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml"
RAW = ROOT / "data/raw/nist_asd_ArI_nist_export_20260911.txt"
CONFIG = ROOT / "configs/models/ar_i_4s_resonance_stage155_v0.1.0.yaml"


def workflow():
    return import_module("workflows.build_m2_resonance_comparison")


@pytest.mark.local_reports
def test_one_saved_case_produces_new_population_and_spectrum_without_replaying_baseline(tmp_path):
    before = (BASELINE / "population-spectrum.manifest.json").read_bytes()
    out = tmp_path / "comparison"
    result = workflow().build(BASELINE, ATOMIC, RAW, CONFIG, out, case_indices=(4,))
    assert result["status"] == "completed"
    assert result["population_solves"] == 1
    assert result["source_forwards"] == result["instrument_forwards"] == 1
    assert result["baseline_solves"] == result["new_rate_averages"] == 0
    data = json.loads((out / "comparison.json").read_text(encoding="utf-8"))
    assert data["complete_physical_4s_closure"] is False
    assert data["cases"][0]["active_processes"] == 59
    assert data["cases"][0]["line_ratio_max_relative_change"] < 1e-9
    with np.load(out / "spectra.npz", allow_pickle=False) as z:
        assert z["population_fraction"].shape == (1, 15)
        assert z["expected_linear_counts"].shape == (1, 8192)
        assert z["population_fraction"][0, 0] > z["baseline_population_fraction"][0, 0]
    assert (out / "comparison.png").is_file()
    assert (BASELINE / "population-spectrum.manifest.json").read_bytes() == before
    assert workflow().inspect(out)["status"] == "completed"
    with pytest.raises(FileExistsError):
        workflow().build(BASELINE, ATOMIC, RAW, CONFIG, out, case_indices=(4,))
    (out / "populations.csv").write_text("bad", encoding="utf-8")
    with pytest.raises(ValueError, match="inventory"):
        workflow().inspect(out)


@pytest.mark.local_reports
def test_missing_escape_factors_rejected_before_creating_output(tmp_path):
    config = tmp_path / "missing.yaml"
    config.write_text(
        yaml.safe_dump(
            dict(schema_version="1.0.0", simulation_assumption_only=True, escape_factors={})
        ),
        encoding="utf-8",
    )
    out = tmp_path / "absent"
    with pytest.raises(ValueError):
        workflow().build(BASELINE, ATOMIC, RAW, config, out, case_indices=(4,))
    assert not out.exists()


def test_output_cannot_be_nested_in_sealed_baseline():
    with pytest.raises(ValueError):
        workflow().build(BASELINE, ATOMIC, RAW, CONFIG, BASELINE / "forbidden", case_indices=(4,))
    assert not (BASELINE / "forbidden").exists()


@pytest.mark.parametrize("indices", [(4, 4), (-1,), (99,), ()])
@pytest.mark.local_reports
def test_invalid_case_selection_rejected_without_output(indices, tmp_path):
    out = tmp_path / "absent"
    with pytest.raises(ValueError):
        workflow().build(BASELINE, ATOMIC, RAW, CONFIG, out, case_indices=indices)
    assert not out.exists()

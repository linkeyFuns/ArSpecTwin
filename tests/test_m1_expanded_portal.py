"""Expanded portal contracts use saved observations, not fabricated physical data."""

import copy
import html
import json
import os
import re
import shutil
from pathlib import Path

import numpy as np
import pytest
from typer.testing import CliRunner

from arspectwin.atomic import file_sha256
from arspectwin.cli import app
from arspectwin.simulate.m1_expanded_portal import (
    build_browser_data,
    check_linked_identities,
    run_expanded_portal,
    validate_expanded_portal,
)

REPO = Path(__file__).resolve().parents[1]
PRED = REPO / "reports/pre_experiment_ar_i_m1_expanded_prediction_v0.1.0"
DATA = REPO / "reports/pre_experiment_ar_i_m1_merged_learning_v0.1.0"
COMPARE = REPO / "reports/pre_experiment_ar_i_m1_expanded_comparison_v0.1.0"
PORTAL = REPO / "reports/pre_experiment_ar_i_m1_expanded_portal_v0.1.0"


pytestmark = pytest.mark.local_reports


def _inputs():
    if not PRED.exists() or not DATA.exists():
        pytest.skip("local source-bound observations are not distributed")
    p = json.loads((PRED / "saved-predictions.manifest.json").read_text(encoding="utf-8"))
    d = json.loads((DATA / "m1-learning-dataset.manifest.json").read_text(encoding="utf-8"))
    with np.load(DATA / "m1-learning-dataset.npz", allow_pickle=False) as a:
        arrays = {k: a[k].copy() for k in a.files}
    with np.load(PRED / "saved-predictions.npz", allow_pickle=False) as a:
        predictions = a["predictions_SI"].copy()
    return p, d, arrays, predictions


def test_no_overwrite_before_reading_sources(tmp_path):
    with pytest.raises(ValueError, match="exists"):
        run_expanded_portal("missing.yaml", tmp_path)
    result = CliRunner().invoke(
        app, ["simulate", "build-m1-expanded-portal", str(tmp_path), "missing.yaml"]
    )
    assert result.exit_code == 1 and "exists" in result.output


def test_browser_data_retains_every_slot_masks_units_and_exclusions():
    p, d, arrays, predictions = _inputs()
    data = build_browser_data(p, d, arrays, predictions)
    assert len(data["rows"]) == 200
    assert len(data["pixel_indices"]) == len(data["wavelength_m"]) == 804
    assert len(data["rows"][0]["counts"]) == 804
    assert data["rows"][0]["predictions_SI"] == [[None] * 6] * 6
    assert data["rows"][0]["statuses"] == ["excluded_source"] * 6
    np.testing.assert_array_equal(data["rows"][137]["counts"], arrays["spectra_counts"][137])
    np.testing.assert_array_equal(data["rows"][137]["predictions_SI"], predictions[137])
    np.testing.assert_array_equal(data["rows"][137]["feature_mask"], arrays["feature_mask"][137])
    assert data["target_units"] == d["target_units"]
    json.dumps(data, allow_nan=False)


def test_failed_slot_and_nonfinite_counts_are_not_zero_filled():
    p, d, arrays, predictions = _inputs()
    # Deliberate structural failure fixture, not a new physical sample.
    d = copy.deepcopy(d)
    d["sample_records"][137].update(sample_status="failed", eligibility_reason="source_failed")
    arrays["spectra_counts"][137, 0] = np.nan
    arrays["feature_mask"][137, 0] = False
    predictions[137] = np.nan
    p = copy.deepcopy(p)
    for name in p["model_order"]:
        p["records"][name][137]["status"] = "failed_nonfinite_prediction"
    row = build_browser_data(p, d, arrays, predictions)["rows"][137]
    assert row["sample_status"] == "failed" and row["counts"][0] is None
    assert row["predictions_SI"] == [[None] * 6] * 6
    assert row["statuses"] == ["failed_nonfinite_prediction"] * 6


def test_identity_check_rejects_wrong_comparison_and_row_order():
    p, d, _, _ = _inputs()
    c = json.loads((COMPARE / "expanded-comparison.manifest.json").read_text(encoding="utf-8"))
    check_linked_identities(p, d, c, PRED, DATA)
    changed = copy.deepcopy(c)
    next(r for r in changed["source_records"] if r["role"] == "prediction_manifest")["sha256"] = (
        "wrong"
    )
    with pytest.raises(ValueError, match="identity"):
        check_linked_identities(p, d, changed, PRED, DATA)
    changed = copy.deepcopy(p)
    changed["source_sample_records"][0], changed["source_sample_records"][1] = (
        changed["source_sample_records"][1],
        changed["source_sample_records"][0],
    )
    with pytest.raises(ValueError, match="sample"):
        check_linked_identities(changed, d, c, PRED, DATA)


def test_actual_portal_local_links_and_rehashed_page_tamper(tmp_path):
    if not PORTAL.exists():
        pytest.skip("expanded portal is not built locally")
    root = tmp_path / "portal"
    shutil.copytree(PORTAL, root)
    p = json.loads((root / "expanded-portal.manifest.json").read_text(encoding="utf-8"))
    # Relocate live documentation links explicitly so a moved root cannot make
    # the tamper test pass spuriously through an unrelated metadata mismatch.
    for lang in ("zh", "en"):
        link = Path(os.path.relpath(REPO / f"docs/execution_log.{lang}.md", root)).as_posix()
        path = root / f"index.{lang}.html"
        text = path.read_text(encoding="utf-8").replace(
            html.escape(p["documentation_links"][lang], quote=True), html.escape(link, quote=True)
        )
        path.write_text(text, encoding="utf-8", newline="\n")
        p["documentation_links"][lang] = link
        p["output_hashes"][path.name] = file_sha256(path)
    (root / "expanded-portal.manifest.json").write_text(json.dumps(p), encoding="utf-8")
    validate_expanded_portal(root)
    assert p["sample_count"] == 200 and p["physical_group_count"] == 49
    assert p["model_version_count"] == 6 and p["new_training_fit_count"] == 0
    for lang in ("zh", "en"):
        text = (root / f"index.{lang}.html").read_text(encoding="utf-8")
        for url in re.findall(r'(?:src|href)="([^"]+)"', text):
            if not url.startswith(("#", "../", "http")):
                assert (root / url).exists(), url
    assert file_sha256(root / "predictions/predictions.csv") == file_sha256(
        PRED / "predictions.csv"
    )
    assert file_sha256(root / "comparison/test-comparison.png") == file_sha256(
        COMPARE / "test-comparison.png"
    )
    target = root / "index.zh.html"
    target.write_text(target.read_text(encoding="utf-8").replace("200", "999", 1), encoding="utf-8")
    p["output_hashes"][target.name] = file_sha256(target)
    (root / "expanded-portal.manifest.json").write_text(json.dumps(p), encoding="utf-8")
    with pytest.raises(ValueError, match="page/data replay mismatch"):
        validate_expanded_portal(root)

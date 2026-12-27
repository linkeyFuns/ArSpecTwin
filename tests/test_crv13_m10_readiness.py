"""Registry behavior and research spectrum contracts without private datasets."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from test_r1_architecture import _synthetic_dataset

from arspectwin.simulate.cr_model_registry import (
    ROOT,
    get_model_entry,
    load_registry,
    match_condition,
)
from arspectwin.simulate.cr_research import M10_MODEL_ID, CRResearchRequest, _make_spectrum
from backend.main import app
from scripts import verify_crv13_m10_readiness as recovery

EVIDENCE = json.loads((ROOT / "docs/CRV13_M10_ACCEPTANCE_SUMMARY.json").read_bytes())
PRIMARY = {"fixed_Te1_ne1e+18", "fixed_Te2_ne1e+18", "quasineutral_Te1", "quasineutral_Te2"}


@pytest.mark.parametrize("row", EVIDENCE["domain_rows"], ids=lambda row: row["condition"])
def test_m10_all_twelve_conditions_use_same_source_evidence(row: dict) -> None:
    registry = load_registry()
    condition = {k: row[k] for k in ("mode", "te_eV", "ne_m3", "total_ar_m3")}
    result = match_condition(get_model_entry(registry, M10_MODEL_ID), **condition)
    primary = row["condition"] in PRIMARY
    assert result["truncation_passed"] is primary
    assert result["in_primary_applicability_domain"] is primary
    assert result["adjacent_update_passed"] is True
    assert result["observed_truncation_differences"]
    assert set(result["observed_net_flux_abs_differences_m3_s"]) == {"A", "B"}
    assert bool(result["matched_row"]["failed_criteria"]) is not primary
    historical = match_condition(get_model_entry(registry, "crv13_m9_explicit_560"), **condition)
    assert historical["applicability_status"] == "HISTORICAL_MODEL_UPDATE_ONLY"
    assert historical["truncation_passed"] is None
    assert historical["in_primary_applicability_domain"] is False


def test_m10_does_not_transfer_domain_or_claim_an_offgrid_point() -> None:
    model = get_model_entry(load_registry(), M10_MODEL_ID)
    inputs = dict(mode="fixed_ne", ne_m3=1e18, total_ar_m3=1e18)
    offgrid = match_condition(model, te_eV=1.75, **inputs)
    assert offgrid["condition_match"] == "OUT_OF_SCANNED_DOMAIN"
    assert offgrid["truncation_passed"] is None
    with pytest.raises(ValueError, match="model id"):
        match_condition(dict(model, model_id="other"), te_eV=2.0, **inputs)


def test_instrument_resolution_changes_observation_not_theory() -> None:
    model = _synthetic_dataset(("ArI:T07", "ArI:T15", "ArI:synthetic"))
    lines = {t.transition_id: 1.0 for t in model.snapshot.transitions}
    narrow = CRResearchRequest(model_id=M10_MODEL_ID, ne_m3=1e18, min_nm=475.0, max_nm=486.0)
    wide = narrow.model_copy(update={"instrument_fwhm_nm": 1.0})
    x, y, _, counts, _ = _make_spectrum(model, lines, narrow)
    wide_x, wide_y, _, wide_counts, _ = _make_spectrum(model, lines, wide)
    np.testing.assert_array_equal(x, wide_x)
    np.testing.assert_array_equal(y, wide_y)
    assert np.trapezoid(y, x) == pytest.approx(1.0)
    assert max(counts) > max(wide_counts) > 0.0
    assert sum(counts) == pytest.approx(sum(wide_counts), rel=1e-6)


@pytest.mark.parametrize("corrupt", [False, True])
def test_research_endpoint_reports_bad_asset_without_fallback(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, corrupt: bool,
) -> None:
    if corrupt:
        path = tmp_path / M10_MODEL_ID / "dataset.json"
        path.parent.mkdir()
        path.write_bytes(b"wrong dataset version")
    monkeypatch.setenv("ARSPECTWIN_CR_ASSET_ROOT", str(tmp_path))
    response = TestClient(app).post(
        "/api/scene-lab/virtual/coupled-cr/research",
        json={"model_id": M10_MODEL_ID, "ne_m3": 1e18},
    )
    assert response.status_code == 409
    assert M10_MODEL_ID in response.json()["detail"] and str(tmp_path) not in response.text
    assert ("hash mismatch" if corrupt else "dataset missing") in response.json()["detail"]


def test_restore_keeps_same_named_logs_in_separate_directories(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    original = tmp_path / "original"
    records = []
    for name in ("n11_12", "n19_20"):
        path = original / name / "ce.log"
        path.parent.mkdir(parents=True)
        path.write_bytes(name.encode())
        records.append({"path": f"{name}/ce.log", "kind": "log",
                        "sha256": hashlib.sha256(name.encode()).hexdigest()})
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"assets": records, "asset_count": 2, "total_bytes": 12}))
    monkeypatch.setattr(recovery, "ROOT", original)
    monkeypatch.setattr(recovery, "MANIFEST", manifest)
    restore = tmp_path / "restored"
    result = recovery.restore_historical_bundle(restore)
    assert result["fac_log_count"] == 2
    assert (restore / "n11_12/ce.log").read_bytes() != (restore / "n19_20/ce.log").read_bytes()

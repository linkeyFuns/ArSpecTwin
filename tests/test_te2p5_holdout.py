"""Saved-contract admission and exact fixed-condition selection, without a forward call."""

import pytest

from arspectwin.learn.m1_frozen_predictor import canonical, digest, pin
from workflows.build_m2_te2p5_holdout import (
    POLICIES,
    TEMPERATURES,
    checked_parent,
    select_fixed_candidates,
)


def labels():
    return [
        dict(
            candidate_id=f"id-{p}-{t}",
            onset_policy=p,
            temperature_eV=str(t),
            density_m3="1e16",
            beta_1s4="0.01",
            beta_1s2="0.1",
        )
        for p in POLICIES
        for t in TEMPERATURES
    ]


def test_exact_selection_and_contract_mismatch():
    rows = labels()
    ids = [r["candidate_id"] for r in rows]
    request = dict(instrument=dict(exposure_s=0.1, model_id="same"), gaussian_sigma_nm=0.02)
    assert select_fixed_candidates(rows, ids, request, request) == [
        list(range(5)),
        list(range(5, 10)),
    ]
    for alternative in (
        dict(request, instrument=dict(request["instrument"], exposure_s=0.2)),
        dict(request, gaussian_sigma_nm=0.03),
    ):
        with pytest.raises(ValueError):
            select_fixed_candidates(rows, ids, request, alternative)
    with pytest.raises(ValueError, match="ordered"):
        select_fixed_candidates(rows, ids[::-1], request, request)
    rows[0]["density_m3"] = "1e17"
    with pytest.raises(ValueError, match="one exact"):
        select_fixed_candidates(rows, ids, request, request)


def test_duplicate_and_missing_fixed_candidates_rejected():
    request = dict(instrument=dict(exposure_s=0.1))
    rows = labels()
    for invalid in (rows[1:], [*rows, dict(rows[0], candidate_id="duplicate")]):
        with pytest.raises(ValueError, match="one exact"):
            select_fixed_candidates(invalid, [r["candidate_id"] for r in invalid], request, request)


def test_checked_parent_rejects_output_drift_and_unfinished(tmp_path):
    artifact = tmp_path / "data"
    artifact.write_bytes(b"saved")
    record = dict(
        status="completed",
        error=None,
        source_bindings=[],
        output_hashes={artifact.name: pin(artifact)["sha256"]},
    )
    manifest = tmp_path / "manifest.json"
    manifest.write_bytes(canonical(dict(record, content_sha256=digest(record))))
    checked, bound = checked_parent(tmp_path, manifest.name)
    assert checked["status"] == "completed" and len(bound) == 2
    artifact.write_bytes(b"changed")
    with pytest.raises(ValueError, match="output hash"):
        checked_parent(tmp_path, manifest.name)
    record["status"] = "running"
    manifest.write_bytes(canonical(dict(record, content_sha256=digest(record))))
    with pytest.raises(ValueError, match="completed"):
        checked_parent(tmp_path, manifest.name)

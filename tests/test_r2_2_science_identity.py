"""Regression checks for the offline science identities and evidence gate."""

from __future__ import annotations

from unittest.mock import patch

import numpy as np
import pytest

from scripts.r2_1_gap_inventory import verify_evidence
from scripts.r2_1_temperature_study import Pairs, prototype_identities


def test_prototype_identity_distinguishes_methods_sources_and_observation() -> None:
    pairs = Pairs(
        (),
        (),
        np.array([[1.0, 2.0]]),
        np.array([2.0]),
        np.array([2]),
        np.array([4]),
        "a" * 64,
    )
    result = {
        "dataset_sha256": "dataset",
        "input": {
            "mode": "fixed_ne",
            "te_eV": 1.3,
            "ne_m3": 1e17,
            "total_ar_m3": 1e18,
            "instrument_fwhm_nm": 0.2,
        },
    }
    c1, o1, source = prototype_identities(result, "linear-te", pairs)
    c2, o2, _ = prototype_identities(result, "linear-log-te", pairs)
    assert c1 != c2 and o1 != o2
    altered = {"dataset_sha256": "dataset", "input": {**result["input"], "instrument_fwhm_nm": 1.0}}
    c3, o3, _ = prototype_identities(altered, "linear-te", pairs)
    assert c1 == c3 and o1 != o3
    changed = Pairs((), (), np.array([[1.0, 3.0]]), pairs.gap, pairs.g_low, pairs.g_high, "a" * 64)
    assert prototype_identities(result, "linear-te", changed)[2] != source


def test_gap_evidence_rejects_wrong_condition_or_population() -> None:
    class Model:
        entry = {"model_id": "model", "dataset_sha256": "abc"}
        dataset = object()

    request = {
        "model_id": "model",
        "mode": "fixed_ne",
        "te_eV": 1.0,
        "ne_m3": 1e17,
        "total_ar_m3": 1e18,
        "los_m": 0.05,
    }
    result = {
        "model_id": "model",
        "dataset_sha256": "abc",
        "input": request,
        "condition_identity": "id",
        "populations_m3": {"state": 2.0},
        "ne_m3": 1e17,
    }
    recomputed = {
        "populations_m3": {"state": 1.0},
        "ne_m3": 1e17,
        "solution_acceptance": {"ok": True},
    }
    with (
        patch("scripts.r2_1_gap_inventory.condition_identity", return_value="id"),
        patch("scripts.r2_1_gap_inventory.model_state_roles", return_value={}),
        patch("scripts.r2_1_gap_inventory.solve_and_measure", return_value=recomputed),
    ):
        with pytest.raises(ValueError, match="population differs"):
            verify_evidence(Model(), result, {"te_eV": 1.0})
        with pytest.raises(ValueError, match="condition mismatch"):
            verify_evidence(Model(), result, {"te_eV": 1.5})


def test_evidence_index_resolves_from_index_location(tmp_path, monkeypatch) -> None:
    import json
    import sys

    from scripts.r2_2_evidence_index import main

    evidence = tmp_path / "runs" / "temperature"
    evidence.mkdir(parents=True)
    (evidence / "test.json").write_text(json.dumps({
        "model_id": "model", "key_lines": [1], "unvalidated_offgrid": True,
        "warnings": ["research only"], "visible_W_m2_sr": 0.25, "solver_acceptance": {"ok": True},
    }), encoding="utf-8")
    index = tmp_path / "indexes" / "index.json"
    monkeypatch.setattr(sys, "argv", ["index", "--evidence", str(evidence), "--output", str(index)])
    main()
    data = json.loads(index.read_bytes())
    assert (
        (index.parent / data["evidence_root_from_index"]) / data["files"][0]["path"]
    ).resolve() == (evidence / "test.json")
    assert data["files"][0]["key_lines"] == [1]
    assert data["files"][0]["unvalidated_offgrid"] is True
    assert data["files"][0]["warnings"] == ["research only"]
    assert data["files"][0]["visible_W_m2_sr"] == 0.25
    assert data["files"][0]["solver_acceptance"] == {"ok": True}

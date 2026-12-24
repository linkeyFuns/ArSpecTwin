"""ATM-13 Paper 1 convergence, catalog, claim registry and replay tests."""

from __future__ import annotations

import pytest

from scripts.atm08_13_common import ROOT
from scripts.build_atm13_paper_convergence import AUTHORITATIVE, build_convergence
from scripts.replay_atm08_atm13 import _normalize


@pytest.mark.local_reports
@pytest.mark.local_raw_data
def test_convergence_builds_twenty_candidates_and_bound_claims() -> None:
    summary = build_convergence(None, write_tracked_registry=False)
    assert summary["candidate_figure_count"] == 20
    assert summary["main_figure_count"] == 10
    assert summary["figure_hash_verified_count"] == 20
    assert summary["claim_count"] >= 14
    output_dir = ROOT / str(summary["output_root"])
    catalog = (output_dir / "atm13_figure_catalog.csv").read_text(encoding="utf-8")
    assert "fig13_capability_phase_diagram" in catalog
    assert "fig08_quasineutral_domain" in catalog
    claims = (output_dir / "atm13_claim_registry.json").read_text(encoding="utf-8")
    for token in (
        "replay_script", "run_id", "model_identity_sha256", "data_files", "evidence_level",
    ):
        assert token in claims
    assert "scripts/replay_atm08_atm13.py" in claims


@pytest.mark.local_reports
def test_authoritative_runs_and_replay_script_exist() -> None:
    for stage, (_, run_dir) in AUTHORITATIVE.items():
        assert (run_dir / "summary.json").is_file(), stage
    assert (ROOT / "scripts/replay_atm08_atm13.py").is_file()
    assert (ROOT / "docs/ATM_13_CLAIM_REGISTRY.json").is_file()


def test_replay_normalization_removes_volatile_fields() -> None:
    left = {
        "run_id": "aaaaaaaaaaaa", "elapsed_s": 1.2, "count": 3,
        "path": "x/aaaaaaaaaaaa/file.csv",
    }
    right = {
        "run_id": "bbbbbbbbbbbb", "elapsed_s": 4.5, "count": 3,
        "path": "x/bbbbbbbbbbbb/file.csv",
    }
    assert _normalize(left, "aaaaaaaaaaaa", "bbbbbbbbbbbb") == _normalize(
        right, "bbbbbbbbbbbb", "bbbbbbbbbbbb",
    )

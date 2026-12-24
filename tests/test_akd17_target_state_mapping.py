"""AKD-17 target state and radiative-transition identity tests."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_akd17_target_state_mapping_index() -> None:
    index_path = ROOT / "docs/AKD_17_TARGET_STATE_MAPPING.json"
    payload = json.loads(index_path.read_text(encoding="utf-8"))
    assert payload["target_state_count"] == 53
    assert payload["target_state_counts"] == {"ArI": 15, "ArII": 33, "ArIII": 5}
    assert payload["production_admission"] is False
    assert payload["identity_status"] == "research_candidate_pending_human_review"
    assert payload["adf04_selected_transition_summaries"]["ArII"][
        "selected_target_transition_pairs"
    ] == 528
    assert payload["adf04_selected_transition_summaries"]["ArIII"][
        "selected_target_transition_pairs"
    ] == 10
    assert payload["nist_radiative_transition_summaries"]["ArIII"][
        "multi_component_pair"
    ] == 3
    summary_path = ROOT / payload["run_root"] / "summary.json"
    if summary_path.is_file():
        assert (
            hashlib.sha256(summary_path.read_bytes()).hexdigest()
            == payload["summary_sha256"]
        )
        for output in payload["outputs"].values():
            path = ROOT / output["path"]
            if path.is_file():
                assert hashlib.sha256(path.read_bytes()).hexdigest() == output["sha256"]

"""Cross-module index preserves original pilot and inverse statuses."""

from __future__ import annotations

from pathlib import Path

import pytest

from arspectwin.atomic import file_sha256
from arspectwin.simulate import m1_pre_experiment_index as module
from arspectwin.simulate.m1_pre_experiment_index import (
    M1IndexSource,
    M1PreExperimentIndex,
    _shared_identity,
    _summarize_sources,
    validate_m1_pre_experiment_index,
    write_m1_pre_experiment_index,
)


def _payloads() -> dict[str, dict[str, object]]:
    # Structural software fixture only; no atomic, calibration, or experimental data.
    return {
        "forward_preview": {
            "instrument_model_id": "synthetic-test-only",
            "selected_transition_ids": ["synthetic-line"],
            "saturated_pixel_count": 0,
            "line_selection_review_status": "provisional_machine_parsed_pending_human_review",
            "atomic_source_records": [{"license_status": "unknown"}],
            "atomic_snapshot_file_sha256": "sha256:" + "a" * 64,
            "line_selection_file_sha256": "sha256:" + "b" * 64,
        },
        "pixel_sampling": {
            "atomic_snapshot_sha256": "sha256:" + "a" * 64,
            "line_selection_sha256": "sha256:" + "b" * 64,
            "scenario_ids": ["baseline"],
            "rows": [
                {"pixel_count": 2048, "screen_status": "interior_only"},
                {"pixel_count": 4096, "screen_status": "pilot_pass"},
            ],
            "first_pilot_pass_pixel_count": 4096,
            "screen_interpretation": "pilot_rule_not_confidence_or_experimental_validation",
        },
        "electronics": {
            "atomic_snapshot_sha256": "sha256:" + "a" * 64,
            "line_selection_sha256": "sha256:" + "b" * 64,
            "scenario_ids": ["baseline"],
            "rows": [
                {"factor": "baseline", "screen_status": "pilot_pass"},
                {"factor": "read_noise", "screen_status": "pilot_fail"},
                {"factor": "full_well", "screen_status": "saturated"},
            ],
            "screen_interpretation": "pilot_rule_not_confidence_or_experimental_validation",
        },
        "width_inversion": {
            "scenario_ids": ["baseline"],
            "case_ids": ["control", "mismatch"],
            "arm_order": ["fixed_ilsf", "no_constraint"],
            "rows": [
                {"arm": "fixed_ilsf", "status": "recovered"},
                {"arm": "no_constraint", "status": "not_identifiable"},
                {"arm": "fixed_ilsf", "status": "boundary_limited"},
                {"arm": "no_constraint", "status": "not_identifiable"},
            ],
        },
        "width_figures": {
            "scenario_id": "baseline",
            "scenario_ids": ["baseline"],
            "case_ids": ["control", "mismatch"],
            "focus_wavelength_nm": 811.5,
            "omitted_fixed_rows": [],
            "omitted_spectrum_cases": [],
        },
    }


def test_index_summary_retains_failure_and_review_labels() -> None:
    payloads = _payloads()
    summaries = _summarize_sources(payloads)
    assert summaries["pixel_sampling"]["statuses"] == {
        "2048": "interior_only", "4096": "pilot_pass",
    }
    assert summaries["electronics"]["statuses"]["full_well"] == "saturated"
    assert summaries["width_inversion"]["status_counts"] == {
        "fixed_ilsf": {"boundary_limited": 1, "recovered": 1},
        "no_constraint": {"not_identifiable": 2},
    }
    assert summaries["forward_preview"]["atomic_license_statuses"] == ["unknown"]
    assert "accuracy" not in str(summaries).lower()


def test_index_rejects_cross_module_physical_identity_mismatch() -> None:
    payloads = _payloads()
    atomic, lines, scenarios = _shared_identity(payloads, "sha256:" + "a" * 64,
                                                "sha256:" + "b" * 64)
    assert atomic == "sha256:" + "a" * 64
    assert lines == "sha256:" + "b" * 64
    assert scenarios == ("baseline",)
    payloads["electronics"]["line_selection_sha256"] = "sha256:" + "c" * 64
    with pytest.raises(ValueError, match="line-selection identity"):
        _shared_identity(payloads, "sha256:" + "a" * 64, "sha256:" + "b" * 64)


def test_index_documents_are_hash_bound_and_non_overwriting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    summaries = _summarize_sources(_payloads())
    sources = []
    for role in summaries:
        path = tmp_path / f"{role}.manifest.json"
        path.write_text("{}\n", encoding="utf-8")
        sources.append(M1IndexSource(role, path, file_sha256(path), summaries[role]))
    index = M1PreExperimentIndex(
        tuple(sources), "sha256:" + "a" * 64, "sha256:" + "b" * 64, ("baseline",)
    )
    written = write_m1_pre_experiment_index(index, tmp_path / "index")
    monkeypatch.setattr(module, "build_m1_pre_experiment_index", lambda *args: index)
    assert validate_m1_pre_experiment_index(written.directory).source_count == 5
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m1_pre_experiment_index(index, written.directory)
    written.english_path.write_text("changed\n", encoding="utf-8")
    with pytest.raises(ValueError, match="document hash differs"):
        validate_m1_pre_experiment_index(written.directory)

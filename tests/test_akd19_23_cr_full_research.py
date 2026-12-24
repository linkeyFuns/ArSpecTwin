"""AKD-19..23 Ar CR-Full v1.0 research prototype tests."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_akd19_23_cr_full_summary() -> None:
    path = ROOT / "docs/AKD_19_23_CR_FULL_SUMMARY.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["research_only"] is True
    assert payload["production_admission"] is False
    assert payload["state_count"] == 53
    assert payload["state_counts_by_species"] == {"ArI": 15, "ArII": 33, "ArIII": 5}
    assert payload["process_count"] == 1358
    assert payload["grade_counts"] == {"B": 230, "C": 1128}
    assert payload["acceptance"]["steady_model_runs"] is True
    assert payload["acceptance"]["transient_model_runs"] is True
    assert payload["acceptance"]["particle_conservation"] is True
    assert payload["acceptance"]["radiative_line_list_generated_for_pairs_with_A"] is True
    assert payload["acceptance"]["independent_scientific_review"] == "completed"
    assert payload["line_count"] == 122
    closure_groups = {row["process_group"]: row for row in payload["closure_matrix"]}
    assert closure_groups["omitted_nist_radiative_no_A"]["process_count"] == 40
    assert closure_groups["omitted_adf04_energy_order_conflict"]["process_count"] == 40
    assert all(
        not row["production_admission"] for row in payload["closure_matrix"]
    )
    assert all(
        row["particle_conservation_relative_error"] < 1e-9
        for row in payload["steady_state_validation"]
    )
    assert all(row["rate_matrix_rank"] == 52 for row in payload["steady_state_validation"])
    assert all(
        row["particle_conservation_relative_error"] < 1e-9
        for row in payload["transient_validation"]
    )
    assert payload["transient_validation"][-1]["relative_difference_to_steady"] < 1e-4
    adf_formula = payload["construction_metadata"]["adf04_ar_ii"]["conversion_formula"]
    assert "exp(-gap_adf/Te)" in adf_formula
    assert payload["construction_metadata"]["adf04_ar_ii"]["energy_order_conflict_count"] == 40
    assert len(payload["construction_metadata"]["nist_radiative"]["pairs_omitted_no_A"]) == 40
    top8 = payload["baseline_top8_by_radiance"]
    assert len(top8) == 8
    radiances = [row["line_radiance_W_m2_sr"] for row in top8]
    assert radiances == sorted(radiances, reverse=True)
    summary_path = ROOT / payload["outputs"]["summary.json"]["path"]
    if summary_path.is_file():
        assert (
            hashlib.sha256(summary_path.read_bytes()).hexdigest()
            == payload["outputs"]["summary.json"]["sha256"]
        )
        for output in payload["outputs"].values():
            local_path = ROOT / output["path"]
            assert hashlib.sha256(local_path.read_bytes()).hexdigest() == output["sha256"]

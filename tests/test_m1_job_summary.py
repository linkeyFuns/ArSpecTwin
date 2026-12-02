"""Summaries derive from saved local artifacts; statistics fixture is software-only."""

from pathlib import Path

import numpy as np
import pytest

from arspectwin.atomic import file_sha256
from arspectwin.simulate import m1_job_summary as summary

REPO = Path(__file__).resolve().parents[1]
JOB = REPO / "reports/pre_experiment_ar_i_m1_workbench_jobs_v0.1.0/web-24601828f113a7fdacfa"


pytestmark = pytest.mark.local_reports


def test_statistics_preserve_failures_and_do_not_average_nonphysical_rows():
    # Arithmetic contract only; these numbers are not physical measurements/estimates.
    estimates = np.array([[1.0, -1.0], [3.0, 3.0], [-99.0, 2.0], [np.nan, np.nan]])
    records = [
        dict(status=s, warnings=[])
        for s in (
            "predicted",
            "predicted_with_warnings",
            "predicted_nonphysical",
            "failed_numerical",
        )
    ]
    records[1]["warnings"] = ["software_warning"]
    result = summary.target_statistics(estimates, np.zeros((4, 2)), records)
    assert result["metric_row_count"] == 2
    assert result["status_counts"]["predicted_nonphysical"] == 1
    assert result["status_counts"]["failed_numerical"] == 1
    assert result["warning_row_count"] == 1
    np.testing.assert_allclose(result["mean_error_SI"], [2, 1])
    np.testing.assert_allclose(result["mae_SI"], [2, 2])
    np.testing.assert_allclose(result["rmse_SI"], [np.sqrt(5), np.sqrt(5)])
    empty = summary.target_statistics(
        estimates, np.zeros((4, 2)), [dict(status="excluded_source", warnings=[])] * 4
    )
    assert empty["mean_error_SI"] == [None, None] and empty["metric_row_count"] == 0


def test_actual_saved_summary_uses_si_truth_and_independent_output(tmp_path):
    if not JOB.exists():
        pytest.skip("local source-bound job is not distributed")
    before = file_sha256(JOB / "job.state.json")
    output = tmp_path / "summary"
    state = summary.save_job_summary(JOB, output, prediction_directory=JOB / "predictions.v0.1.0")
    assert state["status"] == "completed", state
    p = summary.read_job_summary(output)
    assert p["case_count"] == 2 and p["recorded_sample_count"] == 4
    assert p["case_records"][1]["configured_truth_SI"][0] > 18000
    metrics = p["case_records"][1]["predictions"]["old_branch"]
    assert metrics["metric_row_count"] == 1 and metrics["mean_error_SI"][0] < 0
    assert p["case_records"][0]["predictions"]["old_branch"]["warning_row_count"] == 1
    assert p["new_training_fit_count"] == p["new_physical_simulation_count"] == 0
    assert file_sha256(JOB / "job.state.json") == before
    with pytest.raises(ValueError, match="exists"):
        summary.save_job_summary(JOB, output)
    with (output / "cases.csv").open("a", encoding="utf-8") as stream:
        stream.write("tampered\n")
    with pytest.raises(ValueError, match="hash"):
        summary.read_job_summary(output)


def test_simulation_failure_retains_planned_cases_without_inventing_observations(
    tmp_path, monkeypatch
):
    from test_m1_workbench import _app

    from arspectwin.simulate import m1_simulation_job as jobs

    app = _app(tmp_path, monkeypatch)

    def fail(path):
        raise ValueError("software-only failure")

    monkeypatch.setattr(jobs, "build_m1_operating_sweep", fail)
    try:
        accepted = app.submit_batch(
            {"cases": [{"temperature_factor": 0.9}, {"temperature_factor": 1.1}]}
        )
        app.wait_for_active(timeout=10)
        output = app._root(accepted["job_id"]) / summary.SIMULATION_DIRECTORY
        p = summary.read_job_summary(output)
        assert p["simulation_status"] == "failed"
        assert p["case_count"] == 3 and p["recorded_sample_count"] == 0
        assert p["expected_sample_count"] == 6
        assert all(
            r["status"] == "not_recorded" and r["configured_truth_SI"] is None
            for r in p["case_records"]
        )
        assert "software-only failure" in p["simulation_error"]["message"]
    finally:
        app.close()

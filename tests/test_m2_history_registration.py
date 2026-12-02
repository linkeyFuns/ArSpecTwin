"""Fresh registry generation roundtrip and refusal contracts, no physical runs."""

from pathlib import Path

import pytest

from arspectwin.learn.m1_frozen_predictor import pin, read_json
from arspectwin.platform.m1_native_jobs import atomic_json
from arspectwin.platform.m2_history_registration import build_registry
from arspectwin.platform.m2_retrieval_history import SavedRetrievalHistory
from tests.test_m2_retrieval_history import history as history
from tests.test_m2_retrieval_jobs import inputs as inputs


def output_path(tmp_path):
    configs = tmp_path / "configs"
    configs.mkdir()
    return configs / "fresh.json"


def test_roundtrip_relative_paths_no_writes_to_inputs_or_fitting(history, tmp_path, monkeypatch):
    _, live_config, result = history
    output = output_path(tmp_path)
    before = {p: pin(p)["sha256"] for p in tmp_path.rglob("*") if p.is_file()}

    def forbidden(*args, **kwargs):
        raise AssertionError("registration must not fit")

    monkeypatch.setattr(
        "workflows.retrieve_m2_simulation_demo.rank_multiexposure_counts", forbidden
    )
    receipt = build_registry(output, [("saved", result, "Saved spectrum")], workspace=tmp_path)
    assert receipt["registered_results"] == 1 and not receipt["scientific_execution_requested"]
    config = read_json(output)
    stored = Path(config["entries"][0]["directory"])
    assert not stored.is_absolute() and (output.parent / stored).resolve() == result
    reopened = SavedRetrievalHistory(output, workspace=tmp_path)
    assert reopened.view("saved")["selected"]["weighted_sse"] == 5
    assert before == {p: pin(p)["sha256"] for p in before}
    with pytest.raises(FileExistsError):
        build_registry(live_config, [("saved", result, "Saved")], workspace=tmp_path)
    with pytest.raises(FileExistsError):
        build_registry(output, [("saved", result, "Saved")], workspace=tmp_path)


@pytest.mark.parametrize(
    "kind",
    [
        "outside_output",
        "wrong_suffix",
        "duplicate",
        "empty",
        "bad_id",
        "outside_source",
        "incomplete",
        "drift",
    ],
)
def test_failures_before_write(history, tmp_path, kind):
    _, _, result = history
    output = output_path(tmp_path)
    entries = [("saved", result, "Saved")]
    if kind == "outside_output":
        output = tmp_path / "outside.json"
    elif kind == "wrong_suffix":
        output = output.with_suffix(".txt")
    elif kind == "duplicate":
        entries *= 2
    elif kind == "empty":
        entries = []
    elif kind == "bad_id":
        entries = [("../bad", result, "Saved")]
    elif kind == "outside_source":
        entries = [("saved", tmp_path / "outside", "Saved")]
    elif kind == "incomplete":
        atomic_json(result / "retrieval.state.json", dict(status="running"))
    else:
        (result / "retrieval.npz").write_bytes(b"changed")
    with pytest.raises(ValueError):
        build_registry(output, entries, workspace=tmp_path)
    assert not output.exists()


def test_post_write_drift_retains_output_but_never_reports_success(history, tmp_path, monkeypatch):
    from arspectwin.platform import m2_history_registration as registration

    _, _, result = history
    output = output_path(tmp_path)
    original = registration.parallel_check
    calls = 0

    def check(records):
        nonlocal calls
        calls += 1
        if calls == 2:
            (result / "retrieval.npz").write_bytes(b"concurrent source change")
        original(records)

    monkeypatch.setattr(registration, "parallel_check", check)
    with pytest.raises(ValueError, match="source hash mismatch"):
        build_registry(output, [("saved", result, "Saved")], workspace=tmp_path)
    assert output.is_file()
    with pytest.raises(ValueError):
        SavedRetrievalHistory(output, workspace=tmp_path)

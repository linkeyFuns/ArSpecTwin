import json

import pytest

from workflows import run_m2_return_to_csv as flow


def test_existing_csv_dir_stops_before_simulation(tmp_path, monkeypatch):
    result = tmp_path / "result"
    csv_dir = tmp_path / "csv"
    csv_dir.mkdir()
    monkeypatch.setattr(flow, "run", lambda *_: pytest.fail("simulation must not start"))
    with pytest.raises(FileExistsError):
        flow.run_and_export(tmp_path / "config.json", result, csv_dir)
    assert not result.exists()


def test_overlapping_destinations_rejected_before_simulation(tmp_path, monkeypatch):
    monkeypatch.setattr(flow, "run", lambda *_: pytest.fail("simulation must not start"))
    with pytest.raises(ValueError, match="overlaps"):
        flow.run_and_export(
            tmp_path / "config.json", tmp_path / "result", tmp_path / "result" / "csv"
        )


def test_invalid_fraction_fails_before_simulation(tmp_path, monkeypatch):
    config = tmp_path / "config.json"
    case = json.loads(
        (flow.BASE.parents[1] / "configs/m2_excited_return_4pct_20261119.json").read_text(
            encoding="utf-8"
        )
    )
    case["excited_fraction"] = 1.1
    config.write_text(json.dumps(case), encoding="utf-8")
    monkeypatch.setattr(flow, "run", lambda *_: pytest.fail("simulation must not start"))
    with pytest.raises(ValueError, match="excited_fraction"):
        flow.run_and_export(config, tmp_path / "result", tmp_path / "csv")
    assert not (tmp_path / "result").exists()


@pytest.mark.local_reports
def test_export_failure_retains_result_and_reports_retry_path(tmp_path, monkeypatch):
    config = flow.BASE.parents[1] / "configs/m2_excited_return_4pct_20261119.json"
    result = tmp_path / "result"

    def fake_run(_config, dest):
        dest.mkdir()
        (dest / "saved.txt").write_text("simulation result", encoding="utf-8")

    def failed_export(_source, _dest):
        raise OSError("simulated export failure")

    monkeypatch.setattr(flow, "run", fake_run)
    monkeypatch.setattr(flow, "export", failed_export)
    with pytest.raises(RuntimeError) as caught:
        flow.run_and_export(config, result, tmp_path / "csv")
    assert str(result.resolve()) in str(caught.value)
    assert "simulated export failure" in str(caught.value)
    assert isinstance(caught.value.__cause__, OSError)
    assert (result / "saved.txt").read_text(encoding="utf-8") == "simulation result"


@pytest.mark.local_reports
def test_model_scope_is_visible_before_simulation(tmp_path, monkeypatch, capsys):
    config = flow.BASE.parents[1] / "configs/m2_excited_return_4pct_20261119.json"
    observed = []

    def fake_run(_config, _result):
        observed.append(capsys.readouterr().out)

    monkeypatch.setattr(flow, "run", fake_run)
    monkeypatch.setattr(flow, "export", lambda *_: None)
    flow.run_and_export(config, tmp_path / "result", tmp_path / "csv")
    assert "34 of 40" in observed[0]
    assert "near-threshold" in observed[0]

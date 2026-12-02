"""Code-preparation entry contracts; miniature fixtures are not physical datasets."""

import hashlib
import importlib
import importlib.util
import json

import numpy as np
import pytest
import yaml
from test_m1_scenario_pipeline import fake_recover
from test_m1_scenario_pipeline import fixture as scenario_fixture

from arspectwin.infer import m1_dual_width_run as widths
from arspectwin.learn.m1_frozen_predictor import pin, read_json
from arspectwin.platform.m1_native_jobs import atomic_json
from arspectwin.simulate import m1_scenario_pipeline as scenario


def module():
    name = "arspectwin.simulate.m1_code_ready"
    assert importlib.util.find_spec(name) is not None, "Code-ready entry not implemented"
    return importlib.import_module(name)


def setup_ready(tmp_path, monkeypatch):
    cfg, _, _ = scenario_fixture(tmp_path, monkeypatch)
    saved_scenario = scenario.prepare_pipeline(cfg, tmp_path / "saved-scenario")
    state = read_json(saved_scenario / scenario.STATE)
    state.update(status="completed", phase="terminal")
    scenario.checkpoint(saved_scenario, state)
    review = saved_scenario / "review"
    review.mkdir()
    for language in ("zh", "en"):
        (review / f"index.{language}.html").write_text("software-only report", encoding="utf-8")
    scenario.checkpoint(saved_scenario, state)
    saved_widths = tmp_path / "saved-widths"
    saved_widths.mkdir()
    width_budget = {key + "_upper_bound": 0 for key in widths.COUNTERS}
    atomic_json(
        saved_widths / widths.INPUTS,
        widths.seals.seal(
            dict(directory=str(saved_widths.resolve()), source_bindings=[], budget=width_budget)
        ),
    )
    for language in ("zh", "en"):
        (saved_widths / f"results.{language}.md").write_text(
            "software-only report", encoding="utf-8"
        )
    atomic_json(saved_widths / widths.STATE, {})
    width_state = dict(
        directory=str(saved_widths.resolve()),
        status="completed",
        error=None,
        inputs_sha256=pin(saved_widths / widths.INPUTS)["sha256"],
        budget=width_budget,
        **dict.fromkeys(widths.COUNTERS, 0),
    )
    widths.checkpoint(saved_widths, width_state)
    path = tmp_path / "ready.yaml"
    path.write_text(
        yaml.safe_dump(
            dict(
                schema_version="1.0.0",
                scenario_config=cfg.name,
                scenario_config_sha256=pin(cfg)["sha256"],
                saved_scenario_directory=saved_scenario.name,
                saved_scenario_state_sha256=pin(saved_scenario / scenario.STATE)["sha256"],
                saved_width_directory=saved_widths.name,
                saved_width_state_sha256=pin(saved_widths / widths.STATE)["sha256"],
            )
        ),
        encoding="utf-8",
    )
    return path, cfg, saved_scenario, saved_widths


def snapshot(root):
    return {
        str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in root.rglob("*")
        if path.is_file()
    }


def test_default_check_keeps_all_files_and_never_decodes_arrays(tmp_path, monkeypatch):
    ready = module()
    cfg, _, _, _ = setup_ready(tmp_path, monkeypatch)
    before = snapshot(tmp_path)
    monkeypatch.setattr(np, "load", lambda *a, **k: pytest.fail("read-only check decoded arrays"))
    monkeypatch.setattr(scenario, "prepare_pipeline", lambda *a: pytest.fail("unexpected prepare"))
    monkeypatch.setattr(scenario, "run_pipeline", lambda *a: pytest.fail("unexpected execution"))
    result = ready.inspect_code_ready(cfg, language="en")
    assert result["status"] == "ready_for_local_use"
    assert result["read_only"] is True and result["new_scientific_calls"] == 0
    assert result["saved_examples"]["scenario"]["selected_report"].endswith("index.en.html")
    assert result["saved_examples"]["dual_width"]["selected_report"].endswith("results.en.md")
    assert snapshot(tmp_path) == before


@pytest.mark.parametrize("field", ["resume", "automatic_retry"])
def test_unknown_automatic_execution_fields_are_rejected(tmp_path, monkeypatch, field):
    ready = module()
    cfg, _, _, _ = setup_ready(tmp_path, monkeypatch)
    value = yaml.safe_load(cfg.read_bytes()) | {field: True}
    cfg.write_text(yaml.safe_dump(value), encoding="utf-8")
    with pytest.raises(ValueError):
        ready.inspect_code_ready(cfg)


def test_changed_scenario_config_is_not_silently_rebound(tmp_path, monkeypatch):
    ready = module()
    cfg, simulation, _, _ = setup_ready(tmp_path, monkeypatch)
    simulation.write_bytes(simulation.read_bytes() + b"\n")
    target = tmp_path / "new-run"
    with pytest.raises(ValueError, match="scenario config identity"):
        ready.execute_code_ready(cfg, target)
    assert not target.exists()


def test_changed_saved_state_is_rejected_by_readiness(tmp_path, monkeypatch):
    ready = module()
    cfg, _, saved, _ = setup_ready(tmp_path, monkeypatch)
    state = read_json(saved / scenario.STATE)
    state.update(status="failed", error={"message": "software fixture failure"})
    scenario.checkpoint(saved, state)
    with pytest.raises(ValueError, match="saved scenario identity"):
        ready.inspect_code_ready(cfg)


def test_saved_file_tampering_is_not_hidden_by_unchanged_state(tmp_path, monkeypatch):
    ready = module()
    cfg, _, saved, _ = setup_ready(tmp_path, monkeypatch)
    (saved / "review/index.zh.html").write_text("modified fixture", encoding="utf-8")
    with pytest.raises(ValueError):
        ready.inspect_code_ready(cfg)


def test_existing_output_is_not_overwritten_or_resumed(tmp_path, monkeypatch):
    ready = module()
    cfg, _, saved, _ = setup_ready(tmp_path, monkeypatch)
    before = snapshot(saved)
    with pytest.raises(FileExistsError):
        ready.execute_code_ready(cfg, saved)
    assert snapshot(saved) == before


@pytest.mark.parametrize("kind", ["scenario", "dual_width"])
def test_new_output_cannot_be_nested_in_frozen_examples(tmp_path, monkeypatch, kind):
    ready = module()
    cfg, _, saved, saved_widths = setup_ready(tmp_path, monkeypatch)
    monkeypatch.setattr(scenario, "recover_noise_packet", fake_recover)
    protected = saved if kind == "scenario" else saved_widths
    before = snapshot(protected)
    with pytest.raises(ValueError, match="overlap"):
        ready.execute_code_ready(cfg, protected / "new-child")
    assert snapshot(protected) == before


def test_explicit_execution_uses_actual_coordinator_without_saved_example_dependency(
    tmp_path, monkeypatch
):
    ready = module()
    cfg, _, _, _ = setup_ready(tmp_path, monkeypatch)
    value = yaml.safe_load(cfg.read_bytes())
    value["saved_width_directory"] = "deliberately-absent-example"
    cfg.write_text(yaml.safe_dump(value), encoding="utf-8")
    monkeypatch.setattr(scenario, "recover_noise_packet", fake_recover)
    output = tmp_path / "explicit-run"
    result = ready.execute_code_ready(cfg, output)
    assert result["status"] == "completed"
    assert result["read_only"] is False
    assert result["saved_counters"]["generation_cpu_propagations"] == 2
    assert result["saved_counters"]["noise_draws"] == 4
    request = read_json(output / "recovery-request.json")
    assert request["generation_metadata_read_by_fitter"] is False
    assert (output / "runner.claim.json").is_file()
    before = snapshot(output)
    with pytest.raises(FileExistsError):
        ready.execute_code_ready(cfg, output)
    assert snapshot(output) == before


@pytest.mark.parametrize("kind", ["scenario", "dual_width"])
def test_status_reads_saved_counter_history_without_replaying(tmp_path, monkeypatch, kind):
    ready = module()
    _, _, saved, saved_widths = setup_ready(tmp_path, monkeypatch)
    monkeypatch.setattr(np, "load", lambda *a, **k: pytest.fail("status decoded arrays"))
    selected = saved if kind == "scenario" else saved_widths
    result = ready.saved_status(selected, kind=kind, language="zh")
    assert result["status"] == "completed"
    assert result["directory"] == str(selected.resolve())
    assert result["read_only"] is True and result["new_scientific_calls"] == 0
    assert result["selected_report"].endswith(
        "index.zh.html" if kind == "scenario" else "results.zh.md"
    )


def test_failed_execution_is_not_reported_as_ready_or_retried(tmp_path, monkeypatch):
    ready = module()
    cfg, _, _, _ = setup_ready(tmp_path, monkeypatch)

    def interrupted(*args):
        raise RuntimeError("deliberate software-fixture failure")

    monkeypatch.setattr(scenario, "execute_pipeline", interrupted)
    output = tmp_path / "failed-run"
    result = ready.execute_code_ready(cfg, output)
    assert result["status"] == "failed"
    assert result["error"]["message"] == "deliberate software-fixture failure"
    assert result["selected_report"] is None
    assert (output / "runner.claim.json").exists()
    with pytest.raises(FileExistsError):
        ready.execute_code_ready(cfg, output)


def test_cli_default_is_check_and_prints_machine_readable_result(tmp_path, monkeypatch, capsys):
    module()
    cli = importlib.import_module("workflows.run_code_ready")
    cfg, _, _, _ = setup_ready(tmp_path, monkeypatch)
    assert cli.main(["--config", str(cfg), "--language", "en"]) == 0
    value = json.loads(capsys.readouterr().out)
    assert value["read_only"] is True and value["new_scientific_calls"] == 0


def test_cli_execute_requires_explicit_output_without_creating_files(tmp_path, monkeypatch, capsys):
    module()
    cli = importlib.import_module("workflows.run_code_ready")
    cfg, _, _, _ = setup_ready(tmp_path, monkeypatch)
    before = snapshot(tmp_path)
    assert cli.main(["execute", "--config", str(cfg)]) == 2
    assert json.loads(capsys.readouterr().out)["status"] == "blocked"
    assert snapshot(tmp_path) == before


def test_cli_failed_run_has_nonzero_exit(tmp_path, monkeypatch, capsys):
    module()
    cli = importlib.import_module("workflows.run_code_ready")
    cfg, _, _, _ = setup_ready(tmp_path, monkeypatch)

    def interrupted(*args):
        raise RuntimeError("deliberate CLI fixture failure")

    monkeypatch.setattr(scenario, "execute_pipeline", interrupted)
    code = cli.main(["execute", "--config", str(cfg), "--directory", str(tmp_path / "out")])
    assert code == 1
    assert json.loads(capsys.readouterr().out)["status"] == "failed"


def test_malformed_yaml_returns_structured_block_without_writes(tmp_path, monkeypatch, capsys):
    module()
    cli = importlib.import_module("workflows.run_code_ready")
    cfg, _, _, _ = setup_ready(tmp_path, monkeypatch)
    cfg.write_text("schema_version: [", encoding="utf-8")
    before = snapshot(tmp_path)
    assert cli.main(["--config", str(cfg)]) == 2
    assert json.loads(capsys.readouterr().out)["status"] == "blocked"
    assert snapshot(tmp_path) == before


def test_malformed_state_returns_structured_block_without_repair(tmp_path, monkeypatch, capsys):
    module()
    cli = importlib.import_module("workflows.run_code_ready")
    _, _, saved, _ = setup_ready(tmp_path, monkeypatch)
    atomic_json(saved / scenario.STATE, {})
    before = snapshot(tmp_path)
    assert cli.main(["status", "--directory", str(saved)]) == 2
    value = json.loads(capsys.readouterr().out)
    assert value["status"] == "blocked"
    assert "malformed" in value["error"]["message"]
    assert snapshot(tmp_path) == before

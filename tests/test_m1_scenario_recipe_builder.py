"""Recipe construction is metadata-only; tiny parent fixtures are not physical data."""

import pytest
from test_m1_scenario_pipeline import fixture as pipeline_fixture

from arspectwin.learn.m1_frozen_predictor import canonical, pin, read_json
from arspectwin.simulate import m1_scenario_pipeline as pipeline
from arspectwin.simulate import m1_scenario_recipe_builder as builder


@pytest.fixture
def ready(tmp_path, monkeypatch):
    base, _, _ = pipeline_fixture(tmp_path, monkeypatch)
    config = read_json(base)
    request = tmp_path / "request.json"
    request.write_bytes(
        canonical(
            dict(
                schema_version="1.0.0",
                recipe_id="software-recipe",
                base_pipeline_config=str(base),
                base_pipeline_config_sha256=pin(base)["sha256"],
                source_state=config["source_state"],
                velocity_sigmas_m_s=[9000.0, 11000.0],
                random_seed=131,
            )
        )
    )
    return request, base, tmp_path / "recipe"


def test_build_and_verify_metadata_only_with_budget_and_provenance(ready, monkeypatch):
    request, base, output = ready
    monkeypatch.setattr(pipeline.np, "load", lambda *a, **k: pytest.fail("recipe decoded NPZ"))
    monkeypatch.setattr(pipeline, "run_pipeline", lambda *a: pytest.fail("recipe ran science"))
    builder.build_recipe(request, output)
    receipt = builder.inspect_recipe(output)
    cfg = read_json(output / builder.CONFIG)
    assert cfg["velocity_sigmas_m_s"] == [9000, 11000]
    assert cfg["random_seed"] == 131 and cfg["pipeline_id"] == "software-recipe"
    assert receipt["budget"]["optimizer_attempts_upper_bound"] == 36
    assert receipt["scientific_calls"] == 0
    assert pin(base)["sha256"] == receipt["base_config_sha256"]
    registered = read_json(output / builder.REGISTRATION)
    assert registered["recipes"][0]["config_sha256"] == pin(output / builder.CONFIG)["sha256"]
    assert registered["archives"] == []


def test_built_config_is_accepted_by_real_preparation_without_science(ready, monkeypatch):
    request, _, output = ready
    monkeypatch.setattr(pipeline.np, "load", lambda *a, **k: pytest.fail("prepare decoded NPZ"))
    builder.build_recipe(request, output)
    task = pipeline.prepare_pipeline(output / builder.CONFIG, output.parent / "new-task")
    assert pipeline.inspect_pipeline(task)["budget"] == builder.inspect_recipe(output)["budget"]
    assert all(pipeline.inspect_pipeline(task)[key] == 0 for key in pipeline.COUNTERS)


@pytest.mark.parametrize(
    "patch",
    [
        {"velocity_sigmas_m_s": [11000, 9000]},
        {"velocity_sigmas_m_s": [9000, 9000]},
        {"velocity_sigmas_m_s": [0, 9000]},
        {"velocity_sigmas_m_s": [9000, 11000, 11500]},
        {"source_state": {"excitation_temperature_K": 1}},
        {"experimental_calibration": "not allowed"},
    ],
)
def test_invalid_support_shape_or_budget_rejected_without_output(ready, patch):
    request, _, output = ready
    request.write_bytes(canonical(read_json(request) | patch))
    with pytest.raises(ValueError):
        builder.build_recipe(request, output)
    assert not output.exists()


def test_base_hash_drift_rejected_without_output(ready):
    request, base, output = ready
    base.write_bytes(base.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="hash"):
        builder.build_recipe(request, output)
    assert not output.exists()


def test_no_overwrite_and_inspection_detects_drift(ready):
    request, _, output = ready
    builder.build_recipe(request, output)
    with pytest.raises(FileExistsError):
        builder.build_recipe(request, output)
    cfg = output / builder.CONFIG
    cfg.write_bytes(cfg.read_bytes() + b"\n")
    with pytest.raises(ValueError):
        builder.inspect_recipe(output)


def test_inspection_rejects_unrecorded_artifacts(ready):
    request, _, output = ready
    builder.build_recipe(request, output)
    (output / "unrecorded.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="unexpected"):
        builder.inspect_recipe(output)

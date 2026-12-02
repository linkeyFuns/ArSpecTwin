"""New design guards / metadata contracts only; no old scientific fixture replay."""

from copy import deepcopy

import numpy as np
import pytest

from arspectwin.infer import m1_response_factorial_completion as study
from arspectwin.learn.m1_frozen_predictor import canonical, pin, read_json


def design(tmp_path):
    strong = dict(
        context=dict(task_directory=str(tmp_path / "original")),
        domain={},
        points=[dict(point_index=0, parameters_velocity_SI=[15000, 1e10, 9000, 30000, 0.04, 0.1])],
        observations=[dict(point_index=0, draw_index=0, observation_index=0)],
        baseline=[dict(observation_index=0)],
        budget={k + "_upper_bound": 1 for k in study.COUNTERS},
        constraint=dict(value=0.04, standard_deviation=0.01),
        config=dict(
            source_directory=str(tmp_path / "original"),
            source_inputs_sha256="a",
            source_state_sha256="b",
            max_nfev=120,
            max_forward_calls_per_attempt=400,
        ),
        source_bindings=[],
        slots=[dict(status="pending")],
    )
    plan = deepcopy(strong)
    plan["constraint"] = dict(
        value=0.04,
        standard_deviation=0.03,
        source_kind="synthetic_oracle",
        independently_measured=False,
        used_current_oes_observations=False,
    )
    recovery = tmp_path / "recovery.yaml"
    recovery.write_text("software fixture", encoding="utf-8")
    cfg = study.CompletionConfig.model_validate(
        dict(
            schema_version="1.0.0",
            recovery_config=str(recovery),
            recovery_config_sha256=pin(recovery)["sha256"],
            aligned_strong_directory=str(tmp_path / "strong"),
            aligned_strong_inputs_sha256="sha256:" + "0" * 64,
            aligned_strong_state_sha256="sha256:" + "0" * 64,
            precision_directory=str(tmp_path / "precision"),
            precision_inputs_sha256="sha256:" + "0" * 64,
            precision_state_sha256="sha256:" + "0" * 64,
            aligned_center=0.04,
            weak_standard_deviation=0.03,
        )
    )
    reference = dict(points=deepcopy(plan["points"]), baseline=deepcopy(plan["baseline"]))
    cases = [dict(saved=dict(constraint=dict(standard_deviation=0.03))) for _ in range(2)]
    old_saved = dict(reference_saved=reference, cases=cases)
    old_spec = dict(
        reference_saved=deepcopy(reference),
        strong_saved=dict(cases=[{}, {}]),
        protected_paths=[str(tmp_path / "strong"), str(tmp_path / "precision")],
        source_bindings=[],
    )
    return plan, strong, old_spec, old_saved, cfg


@pytest.mark.parametrize(
    "change",
    [
        "center",
        "sigma",
        "weights",
        "limits",
        "old-reference",
        "old-sigma",
        "measured",
        "current-oes",
    ],
)
def test_changed_design_rejected_without_scientific_calls(tmp_path, monkeypatch, change):
    plan, strong, old_spec, old_saved, cfg = design(tmp_path)
    study.check_design(plan, strong, old_spec, old_saved, cfg)
    monkeypatch.setattr(np, "load", lambda *a, **k: pytest.fail("array decoding"))
    if change == "center":
        plan["constraint"]["value"] = 0.041
    elif change == "sigma":
        plan["constraint"]["standard_deviation"] = 0.01
    elif change == "weights":
        plan["context"]["weights"] = "changed"
    elif change == "limits":
        plan["config"]["max_nfev"] = 121
    elif change == "old-reference":
        old_saved["reference_saved"]["baseline"] = []
    elif change == "old-sigma":
        old_saved["cases"][0]["saved"]["constraint"]["standard_deviation"] = 0.031
    elif change == "measured":
        plan["constraint"]["independently_measured"] = True
    else:
        plan["constraint"]["used_current_oes_observations"] = True
    with pytest.raises(ValueError):
        study.check_design(plan, strong, old_spec, old_saved, cfg)
    assert not (tmp_path / "new-run").exists()


def test_metadata_prepare_binds_old_sources_and_dispatches_only_new_case(tmp_path, monkeypatch):
    plan, strong, old_spec, old_saved, cfg = design(tmp_path)
    for directory, module in (
        (cfg.aligned_strong_directory, study.child),
        (cfg.precision_directory, study.previous),
    ):
        directory.mkdir()
        for name in (module.STATE, module.INPUTS, module.RESULT):
            (directory / name).write_bytes(b"opaque sealed fixture")
    config = tmp_path / "completion.json"
    config.write_bytes(canonical(cfg.model_dump(mode="json")))
    state = dict(output_hashes={study.child.INPUTS: "unused", study.child.RESULT: "unused"})

    def load(root, *args):
        if root.resolve() == cfg.aligned_strong_directory.resolve():
            return strong, deepcopy(old_saved["reference_saved"]), state
        return old_spec, old_saved, dict(
            output_hashes={study.previous.INPUTS: "unused", study.previous.RESULT: "unused"}
        )

    monkeypatch.setattr(study, "sealed_source", load)
    monkeypatch.setattr(study.child, "preview", lambda path: deepcopy(plan))
    monkeypatch.setattr(np, "load", lambda *a, **k: pytest.fail("preparation decoded arrays"))
    root = study.prepare(config, tmp_path / "new-run")
    saved = read_json(root / study.INPUTS)
    assert saved["new_fit_slots"] == 1 and saved["prior_fits_reused"] == 6
    assert saved["saved_precision_result"] == old_saved
    assert all(study.inspect(root)[k] == 0 for k in study.COUNTERS)
    dispatched = []
    monkeypatch.setattr(study.child, "run", lambda directory: dispatched.append(directory) or root)
    assert study.run(root) == root and dispatched == [root]
    protected = cfg.precision_directory / study.previous.RESULT
    protected.write_bytes(b"changed fixture source")
    with pytest.raises(ValueError):
        study.parent.check_sources(saved["source_bindings"])

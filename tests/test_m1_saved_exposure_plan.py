"""Saved-mean planning adapter: failures, provenance and no overwrite."""

from pathlib import Path

import numpy as np
import pytest
from test_exposure_plan import policy
from test_m1_velocity_noise import model

from arspectwin.learn.m1_frozen_predictor import canonical, pin, read_json
from arspectwin.simulate import m1_saved_exposure_plan as runner


def config(tmp_path, monkeypatch):
    marker = tmp_path / "software-only.txt"
    marker.write_text("arbitrary analytic counts; not physical data", encoding="utf-8")
    context = dict(
        source_bindings=[pin(marker)],
        model=model(),
        expected_linear_counts=np.full((3, 16), 11000.01),
        signal_target_mask=np.ones(16, dtype=bool),
        source_rows=[
            dict(
                mean_index=i,
                exposure_s=0.1,
                source_observation_index=2 * i,
                point_index=i,
                status="scaled",
                error=None,
            )
            for i in range(3)
        ],
    )
    monkeypatch.setattr(runner, "_load_saved_context", lambda *args: context)
    path = tmp_path / "plan.yaml"
    path.write_bytes(
        canonical(
            dict(
                schema_version="1.0.0",
                plan_id="software-plan",
                source_exposure_directory=str(tmp_path / "source"),
                mean_indices=[0, 1, 2],
                policies=[
                    dict(policy_id="nominal", policy=policy().model_dump(mode="json")),
                    dict(
                        policy_id="conflict",
                        policy=policy(minimum_peak_net_expected_counts=60000).model_dump(
                            mode="json"
                        ),
                    ),
                ],
            )
        )
    )
    return path, context, marker


def test_adapter_preserves_conflicts_and_candidates_and_refuses_overwrite(tmp_path, monkeypatch):
    path, _, _ = config(tmp_path, monkeypatch)
    root = runner.write_saved_exposure_plan(path, tmp_path / "out")
    result = read_json(root / runner.MANIFEST)
    assert result["status"] == "completed_with_retained_constraints_or_failures"
    assert len(result["rows"]) == 6
    assert [r["status"] for r in result["rows"]] == ["ready"] * 3 + ["infeasible_interval"] * 3
    assert all(r["plan"]["selected_exposure_s"] == 0.4 for r in result["rows"][:3])
    assert result["scientific_calls"] == dict(CPU_propagations=0, noise_draws=0, fits=0, training=0)
    assert len((root / "exposure-candidates.csv").read_text("utf-8").splitlines()) == 31
    for lang in ("zh", "en"):
        assert (root / f"exposure-plan.{lang}.md").is_file()
    with pytest.raises(FileExistsError):
        runner.write_saved_exposure_plan(path, root)


def test_invalid_mean_retained_for_each_policy_not_silently_removed(tmp_path, monkeypatch):
    path, context, _ = config(tmp_path, monkeypatch)
    context["expected_linear_counts"][1, 2] = np.nan
    root = runner.write_saved_exposure_plan(path, tmp_path / "out")
    rows = read_json(root / runner.MANIFEST)["rows"]
    assert len(rows) == 6
    assert rows[1]["status"] == rows[4]["status"] == "planning_failed"
    assert rows[1]["error"]["type"] == "ValueError" and rows[1]["plan"] is None


def test_source_block_retained_not_planned(tmp_path, monkeypatch):
    path, context, _ = config(tmp_path, monkeypatch)
    context["source_rows"][0]["status"] = "scaling_failed"
    root = runner.write_saved_exposure_plan(path, tmp_path / "out")
    rows = read_json(root / runner.MANIFEST)["rows"]
    assert rows[0]["status"] == rows[3]["status"] == "source_blocked"
    assert rows[0]["plan"] is None and rows[0]["error"] is not None


def test_source_hash_mismatch_rejected_before_output_creation(tmp_path, monkeypatch):
    path, _, marker = config(tmp_path, monkeypatch)
    marker.write_text("tampered software source", encoding="utf-8")
    with pytest.raises(ValueError, match="source hash mismatch"):
        runner.write_saved_exposure_plan(path, tmp_path / "out")
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize(
    "changes",
    [
        dict(mean_indices=[0, 0]),
        dict(policies=[]),
        dict(policies=[dict(policy_id="duplicate", policy=policy().model_dump(mode="json"))] * 2),
    ],
)
def test_duplicate_rows_or_policies_and_empty_policies_rejected(tmp_path, monkeypatch, changes):
    path, _, _ = config(tmp_path, monkeypatch)
    value = read_json(path)
    path.write_bytes(canonical(value | changes))
    with pytest.raises(ValueError):
        runner.write_saved_exposure_plan(path, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_parent_output_location_rejected_without_overwrite(tmp_path, monkeypatch):
    path, _, _ = config(tmp_path, monkeypatch)
    with pytest.raises((ValueError, FileExistsError)):
        runner.write_saved_exposure_plan(path, Path(tmp_path))

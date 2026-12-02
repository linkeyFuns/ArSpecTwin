"""Comparison bookkeeping contracts; mocked metadata is not physical source data."""

from pathlib import Path

import pytest

from arspectwin.learn.m1_frozen_predictor import canonical, pin, read_json
from arspectwin.simulate import m1_velocity_width_comparison as comparison


def fixture_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    marker = tmp_path / "source.txt"
    marker.write_text("software metadata fixture", encoding="utf-8")
    saved = dict(
        request=dict(
            lower_parameters_SI=[14000, 5e9, 2e-11, 15000, -0.15, -0.25],
            upper_parameters_SI=[21000, 2e10, 3.5e-11, 45000, 0.15, 0.35],
        ),
        source_bindings=[pin(marker)],
    )
    record = dict(
        observation_index=0,
        observation_id="software-slot",
        status="source_blocked",
        estimated_physical=None,
    )
    monkeypatch.setattr(
        comparison, "source_metadata", lambda directory: dict(spec=saved, records=[record])
    )
    config = tmp_path / "config.yaml"
    config.write_bytes(
        canonical(
            dict(
                schema_version="1.0.0",
                study_id="test-width-law",
                task_directory=str(tmp_path / "missing-task"),
                pivot_wavelength_m=800e-9,
                source_grid_points=[180001, 360001],
                relative_l2_tolerance=1e-3,
                active_max_relative_tolerance=7e-3,
            )
        )
    )
    return config


def test_failed_execution_retains_all_declared_slots_and_never_overwrites(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = fixture_config(tmp_path, monkeypatch)

    def fail(*args):
        raise RuntimeError("deliberate software failure")

    monkeypatch.setattr(comparison, "execute_comparison", fail)
    output = tmp_path / "output"
    with pytest.raises(RuntimeError, match="deliberate"):
        comparison.run_comparison(config, output)
    state = comparison.inspect_comparison(output)
    result = read_json(output / comparison.RESULT)
    assert state["status"] == "failed" and len(result["rows"]) == 2
    assert all(row["status"] == "study_failed" and row["error"] for row in result["rows"])
    with pytest.raises(FileExistsError):
        comparison.run_comparison(config, output)


def test_source_drift_is_detected_before_arrays_or_science(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = fixture_config(tmp_path, monkeypatch)

    def drift(*args):
        (tmp_path / "source.txt").write_text("changed", encoding="utf-8")
        comparison.check_sources([pin(tmp_path / "source.txt") | {"sha256": "sha256:" + "0" * 64}])

    monkeypatch.setattr(comparison, "execute_comparison", drift)
    with pytest.raises(ValueError):
        comparison.run_comparison(config, tmp_path / "output")
    assert comparison.inspect_comparison(tmp_path / "output")["status"] == "failed"


@pytest.mark.parametrize(
    "update",
    [
        {"source_grid_points": [360001, 180001]},
        {"source_grid_points": [180001, 180001]},
        {"pivot_wavelength_m": 0},
        {"resume": True},
        {"relative_l2_tolerance": 0.01},
        {"active_max_relative_tolerance": 0.1},
    ],
)
def test_unknown_scope_or_relaxed_tolerance_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, update: dict
) -> None:
    config = fixture_config(tmp_path, monkeypatch)
    data = read_json(config)
    config.write_bytes(canonical(data | update))
    with pytest.raises(ValueError):
        comparison.run_comparison(config, tmp_path / "output")
    assert not (tmp_path / "output").exists()

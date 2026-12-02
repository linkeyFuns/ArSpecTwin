"""Finite new geometry/reuse/weight contracts, without production scientific replay."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import yaml
from pydantic import ValidationError

from arspectwin.instrument import load_general_spectrometer_config
from arspectwin.instrument.pixel_phase import line_pixel_phases, phased_pixel_model
from arspectwin.simulate import m1_pixel_sampling_scan as study
from arspectwin.simulate.m1_pixel_sampling_scan_report import phase_envelopes


@pytest.fixture
def model():
    return load_general_spectrometer_config(
        "configs/instruments/generic_silicon_oes_ilsf_0p10nm_4096px_v0.1.0.yaml").model


def test_zero_phase_exact_saved_geometry(model) -> None:
    changed = phased_pixel_model(model, 4096, 0)
    np.testing.assert_array_equal(changed.pixel_edges_m, model.pixel_edges_m)
    np.testing.assert_array_equal(changed.ilsf_fwhm_m, model.ilsf_fwhm_m)
    assert changed.read_noise_std_counts == model.read_noise_std_counts


@pytest.mark.parametrize("count", [2048, 4096, 8192, 16384])
def test_phase_preserves_coverage_and_interior_step(model, count) -> None:
    phase = 0.75
    changed = phased_pixel_model(model, count, phase)
    widths = np.diff(changed.pixel_edges_m)
    step = (model.pixel_edges_m[-1] - model.pixel_edges_m[0]) / count
    assert changed.pixel_edges_m[0] == model.pixel_edges_m[0]
    assert changed.pixel_edges_m[-1] == model.pixel_edges_m[-1]
    np.testing.assert_allclose(widths[1:-1], step, rtol=1e-10, atol=0)
    assert widths[0] == pytest.approx(step * (1 + phase))
    assert widths[-1] == pytest.approx(step * (1 - phase))


@pytest.mark.parametrize("count,phase", [(0, 0), (4096, -0.1), (4096, 1), (4096, np.nan)])
def test_phase_rejects_invalid_design(model, count, phase) -> None:
    with pytest.raises(ValueError):
        phased_pixel_model(model, count, phase)


def test_bad_pixel_indices_not_silently_reinterpreted(model) -> None:
    with pytest.raises(ValueError, match="remapping"):
        phased_pixel_model(replace(model, bad_pixel_indices=(13,)), 8192, 0.25)


def test_actual_line_phase_uses_containing_pixel_and_boundary_right_assignment() -> None:
    records = line_pixel_phases([1, 2, 3, 4], [1.25, 2, 3.75])
    assert [r["pixel_index"] for r in records] == [0, 1, 2]
    assert [r["fraction_from_left_edge"] for r in records] == [0.25, 0, 0.75]


def test_weight_and_nuisance_geometry() -> None:
    rng = np.random.default_rng(147)
    j, a = rng.normal(size=(32, 2)), rng.normal(size=(32, 12))
    steps, mask = np.array([j, j]), np.ones(32, dtype=bool)
    result = study.weighted_width_diagnostics(steps, a, np.ones(32), mask, 1e-10)
    noisy = study.weighted_width_diagnostics(steps, a, np.full(32, 10), mask, 1e-10)
    assert result["unknown_ILSF_velocity_norm"] <= result["known_ILSF_velocity_norm"]
    assert result["unknown_ILSF_velocity_norm"] == pytest.approx(
        noisy["unknown_ILSF_velocity_norm"] * 10)
    assert max(result["step_relative_column_change"]) == 0


def test_invalid_weights_rejected() -> None:
    with pytest.raises(ValueError):
        study.weighted_width_diagnostics(np.ones((2, 32, 2)), np.ones((32, 12)),
                                         np.zeros(32), np.ones(32, bool), 1e-10)


def test_phase_envelope_not_statistics() -> None:
    ds = [dict(point_index=2, pixel_count=4096, noise_mode="shot_only",
               unknown_ILSF_velocity_norm=v, known_ILSF_velocity_norm=10)
          for v in (2, 3, 4, 5)]
    row = phase_envelopes(ds)[0]
    assert row["phases"] == 4
    assert row["unknown_ILSF_phase_max_min_ratio"] == 2.5
    ds[0]["unknown_ILSF_velocity_norm"] = None
    assert phase_envelopes(ds)[0]["status"] == "retained_unresolved_phase"


def fake_config(tmp_path, monkeypatch) -> Path:
    parent = tmp_path / "parent"
    parent.mkdir()
    old = dict(points=[dict(point_index=pi, parameters_velocity_SI=[16500, 1.1e10,
                    9000 if pi == 2 else 11500, 30000, 0.04, 0.1], exposure_s=0.4)
                       for pi in (2, 3)], context={"task_directory": str(tmp_path / "task")},
               config=dict(log_steps=[0.001, 0.0005], maximum_relative_column_change=0.01,
                           rank_relative_tolerance=1e-10), source_bindings=[])
    study.atomic_json(parent / study.parent.INPUTS, study.seals.seal(old))
    study.atomic_json(parent / study.parent.STATE, {"status": "completed"})
    study.atomic_json(parent / study.parent.RESULT, study.seals.seal(dict(rows=[dict(
        point_index=pi, condition_index=i, ilsf_fwhm_nm=0.1, step_status="accepted",
        CPU_status="within_tolerance") for i, pi in enumerate((2, 3))])))
    monkeypatch.setattr(study.parent, "inspect", lambda directory: dict(status="completed",
        error=None, output_hashes={name: study.pin(parent / name)["sha256"] for name in
                                  (study.parent.INPUTS, study.parent.RESULT)}))
    config = yaml.safe_load(Path(
        "configs/simulate/ar_i_m1_pixel_sampling_stage147_v0.1.0.yaml").read_bytes())
    config.update(parent_directory=str(parent),
        parent_inputs_sha256=study.pin(parent / study.parent.INPUTS)["sha256"],
        parent_state_sha256=study.pin(parent / study.parent.STATE)["sha256"])
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(config), encoding="utf-8")
    return path


def test_metadata_preview_budget_and_reuse_without_array_decode(tmp_path, monkeypatch) -> None:
    config = fake_config(tmp_path, monkeypatch)
    monkeypatch.setattr(np, "load", lambda *a, **k: pytest.fail("no arrays in preview"))
    spec = study.preview(config)
    assert len(spec["cases"]) == 32
    assert spec["budget"]["analytic_predictions_upper_bound"] == 630
    assert spec["budget"]["CPU_propagations_upper_bound"] == 7
    assert sum(c["reuse_baseline"] for c in spec["cases"]) == 2
    assert spec["preparation_array_decodes"] == 0


def test_prepare_inspect_tampering_and_no_overwrite(tmp_path, monkeypatch) -> None:
    config = fake_config(tmp_path, monkeypatch)
    root = tmp_path / "output"
    study.prepare(config, root)
    assert study.inspect(root)["status"] == "prepared"
    with pytest.raises(FileExistsError):
        study.prepare(config, root)
    (root / "extra.txt").write_text("unexpected", encoding="utf-8")
    with pytest.raises(ValueError, match="inventory"):
        study.inspect(root)


@pytest.mark.parametrize("status,claimed", [("completed", False), ("failed", False),
                                           ("prepared", True)])
def test_no_scientific_replay(tmp_path, monkeypatch, status, claimed) -> None:
    monkeypatch.setattr(study, "inspect", lambda path: {"status": status})
    if claimed:
        (tmp_path / "runner.claim.json").touch()
    monkeypatch.setattr(study.seals, "check_sources", lambda value: pytest.fail("no replay"))
    with pytest.raises(ValueError, match="runs once"):
        study.run(tmp_path)


def test_config_rejects_unselected_controls_and_duplicate_phases() -> None:
    value = yaml.safe_load(Path(
        "configs/simulate/ar_i_m1_pixel_sampling_stage147_v0.1.0.yaml").read_bytes())
    value["phase_fractions"] = [0, 0, 0.5]
    with pytest.raises(ValidationError):
        study.SamplingConfig.model_validate(value)
    value.update(phase_fractions=[0, 0.5], CPU_phase_fractions=[0.25])
    with pytest.raises(ValidationError):
        study.SamplingConfig.model_validate(value)

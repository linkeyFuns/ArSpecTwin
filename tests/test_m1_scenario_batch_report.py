"""Saved-only report contracts with tiny software fixtures; no physical accuracy claim."""

import csv
from pathlib import Path

import numpy as np
import pytest
from test_m1_scenario_batch import ready
from test_m1_scenario_pipeline import fake_recover

from arspectwin.infer import m1_observation_task as task
from arspectwin.learn.m1_frozen_predictor import canonical, pin, read_json
from arspectwin.simulate import m1_scenario_batch as batch
from arspectwin.simulate import m1_scenario_batch_report as report
from arspectwin.simulate import m1_scenario_pipeline as pipeline

pytestmark = pytest.mark.local_reports


def executed(tmp_path, monkeypatch, fail=False):
    request = ready(tmp_path, monkeypatch, size=2)
    data = read_json(request)
    data["recipes"][1]["source_state"]["excitation_temperature_K"] += 500
    request.write_bytes(canonical(data))
    original_task = tmp_path / "old-task"
    original_task.mkdir()
    instrument_path = (
        Path(__file__).resolve().parents[1] / "configs/instruments/generic_silicon_oes_v1.yaml"
    )
    (original_task / task.SPEC).write_bytes(
        canonical(dict(request=dict(instrument_config=str(instrument_path))))
    )
    monkeypatch.setattr(pipeline, "recover_noise_packet", fake_recover)

    def render(root):
        review = root / "review"
        review.mkdir()
        for lang in ("zh", "en"):
            (review / f"index.{lang}.html").write_text("software fixture", encoding="utf-8")

    monkeypatch.setattr(pipeline, "render_pipeline", render)
    if fail:

        def failed(*args):
            raise RuntimeError("fixture failure")

        monkeypatch.setattr(pipeline, "execute_pipeline", failed)
    root = batch.prepare_batch(request, tmp_path / "batch")
    batch.run_batch(root)
    return root


def test_actual_saved_renderer_preserves_source_counts_edges_and_all_rows(tmp_path, monkeypatch):
    source = executed(tmp_path, monkeypatch)
    before = batch.inspect_batch(source)
    monkeypatch.setattr(pipeline, "run_pipeline", lambda *a: pytest.fail("report executed"))
    monkeypatch.setattr(pipeline, "build_runtime", lambda *a: pytest.fail("report built backend"))
    monkeypatch.setattr(pipeline, "generate_pair", lambda *a: pytest.fail("report generated"))
    decoded = []
    original_load = np.load

    def load(path, *args, **kwargs):
        decoded.append(str(path))
        return original_load(path, *args, **kwargs)

    monkeypatch.setattr(np, "load", load)
    root = report.render_batch_comparison(source, tmp_path / "comparison")
    receipt = report.inspect_comparison(root)
    assert receipt["scientific_evaluations"] == receipt["new_optimizer_attempts"] == 0
    assert receipt["array_decodes"] == 4 and len(decoded) == 4
    assert receipt["source_points"] == 4
    assert receipt["original_native_edges_without_interpolation"]
    saved = read_json(root / report.SUMMARY)
    assert len(saved["points"]) == 4 and len(saved["fits"]) == 24 and len(saved["pairs"]) == 12
    assert all(p["control_status_counts"] == {"infeasible_interval": 1} for p in saved["points"])
    assert all(p["ready_observations"] == p["declared_observations"] == 3 for p in saved["points"])
    assert all(p["passed_selected_CPU_endpoints"] == 2 for p in saved["points"])
    assert {r["fitted_width_unit"] for r in saved["fits"]} == {"m", "m s^-1"}
    assert saved["batch_summary"]["confidence_interval_computed"] is False
    assert saved["reference_exposure_s"] == 0.1
    assert len(saved["responses"]) == 4
    assert all(r["display_mask_not_used_for_recovery"] for r in saved["responses"])
    assert all(r["active_max_relative"] == 0 for r in saved["responses"])
    with (root / "recovery-rows.csv").open(encoding="utf-8", newline="") as stream:
        assert len(list(csv.DictReader(stream))) == 24
    for lang in ("zh", "en"):
        page = (root / f"index.{lang}.html").read_text("utf-8")
        assert f"index.{'en' if lang == 'zh' else 'zh'}.html" in page
        assert "point-summary.csv" in page and "paired-costs.csv" in page
        assert f"review/index.{lang}.html" in page
    for figure in report.FIGURES:
        assert (root / (figure + ".png")).stat().st_size > 1000
        assert (root / (figure + ".svg")).is_file()
    assert batch.inspect_batch(source) == before
    with pytest.raises(FileExistsError):
        report.render_batch_comparison(source, root)


def test_prepared_batch_is_not_a_scientific_comparison(tmp_path, monkeypatch):
    request = ready(tmp_path, monkeypatch, size=1)
    source = batch.prepare_batch(request, tmp_path / "batch")
    monkeypatch.setattr(np, "load", lambda *a, **kw: pytest.fail("prepared array decode"))
    with pytest.raises(ValueError, match="terminal"):
        report.render_batch_comparison(source, tmp_path / "comparison")
    assert not (tmp_path / "comparison").exists()


def test_failed_batch_keeps_all_points_without_fabricated_spectra(tmp_path, monkeypatch):
    source = executed(tmp_path, monkeypatch, fail=True)
    monkeypatch.setattr(np, "load", lambda *a, **kw: pytest.fail("failure decoded arrays"))
    root = report.render_batch_comparison(source, tmp_path / "comparison")
    saved = read_json(root / report.SUMMARY)
    assert saved["batch_summary"]["status"] == "failed"
    assert len(saved["points"]) == 4 and saved["array_decodes"] == 0
    assert all(
        p["ready_observations"] == 0 and p["declared_observations"] == 3 for p in saved["points"]
    )
    assert all(p["off_matched_temperature_estimate_K"] is None for p in saved["points"])
    assert {p["generation_status"] for p in saved["points"]} == {"study_failed", "not_executed"}
    assert (root / "recovery-rows.csv").exists()


@pytest.mark.parametrize(
    "kind",
    ["summary", "source", "duplicate_temperature", "different_background", "different_widths"],
)
def test_drift_or_noncomparability_refused_before_decoding(tmp_path, monkeypatch, kind):
    source = executed(tmp_path, monkeypatch)
    if kind in {"source", "summary"}:
        path = source / (
            batch.SUMMARY if kind == "summary" else "runs/case-0/CPU-reference-means.npz"
        )
        path.write_bytes(path.read_bytes() + b"\n")
    else:
        # Corrupt the report input via a stub; actual scientific archive remains sealed.
        spec = read_json(source / batch.INPUTS)
        cfg = spec["recipes"][1]["config"]
        if kind == "duplicate_temperature":
            cfg["source_state"]["excitation_temperature_K"] = spec["recipes"][0]["config"][
                "source_state"
            ]["excitation_temperature_K"]
        elif kind == "different_background":
            cfg["source_state"]["response_tilt_fraction"] += 0.01
        else:
            cfg["velocity_sigmas_m_s"] = [9000]
        read = report.read_json
        monkeypatch.setattr(
            report, "read_json", lambda path: spec if path == source / batch.INPUTS else read(path)
        )
    monkeypatch.setattr(
        np, "load", lambda *a, **kw: pytest.fail("invalid comparison decoded arrays")
    )
    with pytest.raises(ValueError):
        report.render_batch_comparison(source, tmp_path / "comparison")
    assert not (tmp_path / "comparison").exists()


def test_bad_reference_exposure_refused_without_overwrite(tmp_path, monkeypatch):
    source = executed(tmp_path, monkeypatch)
    path = source / "runs/case-0/CPU-reference-means.npz"
    with np.load(path, allow_pickle=False) as stored:
        arrays = {k: stored[k].copy() for k in stored.files}
    arrays["reference_exposure_s"][:] = 0.2
    np.savez(path, **arrays)
    child = path.parent
    pipeline.checkpoint(child, read_json(child / pipeline.STATE))
    batch._checkpoint(source, read_json(source / batch.STATE))
    with pytest.raises(ValueError, match="reference exposure"):
        report.render_batch_comparison(source, tmp_path / "comparison")
    assert not (tmp_path / "comparison").exists()


def test_report_inventory_and_source_drift_rejected(tmp_path, monkeypatch):
    source = executed(tmp_path, monkeypatch)
    root = report.render_batch_comparison(source, tmp_path / "comparison")
    before = pin(source / batch.STATE)
    (root / "extra.txt").write_text("unexpected", encoding="utf-8")
    with pytest.raises(ValueError, match="inventory"):
        report.inspect_comparison(root)
    assert pin(source / batch.STATE) == before

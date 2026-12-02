"""Saved-export software contracts; fixtures are not plasma or calibration data."""

from __future__ import annotations

import csv
import json

import numpy as np
import pytest
import yaml

from arspectwin.atomic import file_sha256
from arspectwin.datasets import m1_saved_analysis_export as export


def _json(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")


def _fixture(tmp_path, monkeypatch, *, failed=False):
    source = tmp_path / "saved-paths"
    source.mkdir()
    task = tmp_path / "saved-task"
    task.mkdir()
    names = list(export.TARGET_NAMES)
    request = dict(lower_parameters_SI=[1] * 6, upper_parameters_SI=[10] * 6)
    _json(task / "task.inputs.manifest.json", dict(request=request))
    np.savez(
        task / "observations.npz",
        exposure_s=np.array([2.0]),
        observed_counts=np.array([[2.0, 4.0, 8.0]]),
        sigma_counts=np.array([[1.0, 2.0, 0.0]]),
        usable_mask=np.array([[True, True, False]]),
        pixel_centers_m=np.array([1.5, 2.5, 3.5]),
        pixel_edges_m=np.array([1.0, 2.0, 3.0, 4.0]),
        targets_SI=np.array([999.0]),  # forbidden sentinel, never accessed
    )
    arrays = dict(
        task0_fit_mask=np.array([True, True, False]),
        task0_observed_counts=np.array([2.0, 4.0, 8.0]),
        task0_sigma_counts=np.array([1.0, 2.0, 0.0]),
        task0_pixel_centers_m=np.array([1.5, 2.5, 3.5]),
        task0_pixel_edges_m=np.array([1.0, 2.0, 3.0, 4.0]),
    )
    records = []
    for arm in ("joint_shapes", "fixed_shapes"):
        prefix = "task0_" + arm
        fit = dict(
            arm=arm,
            status="numerical_failure" if failed else "boundary_limited",
            estimated_physical=None if failed else [5.0] * 6,
            observation_id="software-observation",
            observation_index=0,
            data_chi_square=None if failed else 2.0,
            fit_pixel_count=2,
            best_on_boundary=not failed,
            inconsistent_solutions=False,
            error_message="software failure" if failed else None,
        )
        sensitivity = dict(
            source_fit_record=fit,
            status="unavailable" if failed else "accepted",
            free_indices=list(range(6 if arm == "joint_shapes" else 4)),
            active_bounds=[dict(parameter_name=names[0], bound="upper")],
            metrics=None if failed else dict(numerical_rank=4, condition_number=2.0),
            step_check=None,
        )
        points = [
            dict(
                support_step=-0.1,
                status="infeasible",
                metrics=None,
                error=None,
                violated_indices=[0],
            ),
            dict(
                support_step=0.0,
                status="baseline_reused",
                error=None,
                violated_indices=[],
                metrics=dict(linearity_status="not_assessed", relative_linearity_error=None),
            ),
            dict(
                support_step=0.1,
                status="computed",
                error=None,
                violated_indices=[],
                metrics=dict(
                    linearity_status="outside_declared_limit", relative_linearity_error=0.07
                ),
            ),
        ]
        if failed:
            points = [
                dict(
                    support_step=p["support_step"],
                    status="sensitivity_unavailable",
                    metrics=None,
                    violated_indices=[],
                    error=dict(message="unavailable"),
                )
                for p in points
            ]
        records.append(
            dict(
                profile_id="software-profile",
                arm=arm,
                array_prefix=prefix,
                task_directory=str(task),
                source_sensitivity_record=sensitivity,
                status="unavailable" if failed else "completed",
                points=points,
                upstream_error="software failure" if failed else None,
            )
        )
        if not failed:
            arrays[prefix + "_baseline_counts"] = np.array([3.0, 6.0, 10.0])
        arrays[prefix + "_candidate_parameters_SI"] = np.array([[np.nan] * 6, [5.0] * 6, [5.1] * 6])
    np.savez(source / export.paths.ARRAYS, **arrays)
    bindings = [
        dict(path=str(p), sha256=file_sha256(p), role="software_fixture") for p in task.iterdir()
    ]
    counts = {}
    for r in records:
        for p in r["points"]:
            counts[p["status"]] = counts.get(p["status"], 0) + 1
    manifest = dict(
        method=export.paths.METHOD,
        records=records,
        source_bindings=bindings,
        source_physical_group="software-group",
        source_split="validation",
        target_names=names,
        target_units=list(export.TARGET_UNITS),
        status_counts=counts,
        config=dict(support_steps=[-0.1, 0.0, 0.1], maximum_relative_linearity_error=0.05),
        output_hashes={export.paths.ARRAYS: file_sha256(source / export.paths.ARRAYS)},
    )
    _json(source / export.paths.MANIFEST, manifest)
    queue = tmp_path / "queue"
    queue.mkdir()
    state = dict(
        status="completed",
        groups=[
            dict(
                alias="software-a",
                mode="saved_paths",
                status="reused",
                source_directory=str(source),
                source_split="validation",
                source_physical_group="software-group",
            )
        ],
        slots=[
            dict(
                group_alias="software-a",
                profile_id=r["profile_id"],
                arm=r["arm"],
                fit_status=r["source_sensitivity_record"]["source_fit_record"]["status"],
                point_count=3,
            )
            for r in records
        ],
    )
    _json(queue / export.queue.STATE, state)
    _json(queue / export.queue.MANIFEST, dict(source_bindings=[]))
    _json(queue / "analysis-queue.plan.json", {})
    monkeypatch.setattr(export.queue, "verify_analysis_queue", lambda _: state)
    cfg = tmp_path / "export.yaml"
    cfg.write_text(
        yaml.safe_dump(
            dict(
                schema_version="1.0.0",
                study_id="software-export",
                queue_directory=str(queue),
                expected_group_count=1,
                expected_fit_slot_count=2,
                split_policy="validation_only",
                weight_policy="preserve_native_saved_sigma",
                failure_policy="preserve_all_registered_slots",
            )
        ),
        encoding="utf-8",
    )
    return cfg, source, task, state


def _rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def test_residual_sign_mask_sigma_and_native_axis(tmp_path, monkeypatch):
    cfg, _, _, _ = _fixture(tmp_path, monkeypatch)
    root = export.export_saved_analysis(cfg, tmp_path / "export")
    fit = _rows(root / "fits.csv")
    assert len(fit) == 2 and float(fit[0]["weighted_residual_rms"]) == 1.0
    residuals = _rows(root / "native-residuals.csv")
    assert len(residuals) == 6
    assert float(residuals[0]["residual_counts"]) == 1.0
    assert float(residuals[1]["weighted_residual"]) == 1.0
    assert residuals[2]["weighted_residual"] == ""
    assert residuals[2]["fit_mask"] == "False"
    assert float(residuals[0]["pixel_left_m"]) == 1.0
    assert float(residuals[0]["exposure_s"]) == 2.0


def test_parameters_units_fixed_shapes_and_infeasible_rows(tmp_path, monkeypatch):
    cfg, _, _, _ = _fixture(tmp_path, monkeypatch)
    root = export.export_saved_analysis(cfg, tmp_path / "export")
    parameters = _rows(root / "parameters-SI.csv")
    assert len(parameters) == 12
    assert parameters[1]["unit_SI"] == "m^-2"
    assert parameters[-1]["is_free"] == "False"
    assert parameters[0]["active_bound"] == "upper"
    points = _rows(root / "paths.csv")
    assert len(points) == 6 and points[0]["point_status"] == "infeasible"
    assert points[0]["relative_linearity_error"] == ""
    assert points[1]["linearity_status"] == "not_assessed"
    assert points[2]["linearity_status"] == "outside_declared_limit"


def test_failed_fit_preserved_without_inventing_residuals(tmp_path, monkeypatch):
    cfg, _, _, _ = _fixture(tmp_path, monkeypatch, failed=True)
    root = export.export_saved_analysis(cfg, tmp_path / "export")
    fits = _rows(root / "fits.csv")
    assert len(fits) == 2 and fits[0]["fit_status"] == "numerical_failure"
    assert fits[0]["residual_status"] == "unavailable"
    assert fits[0]["weighted_residual_rms"] == ""
    assert len(_rows(root / "paths.csv")) == 6
    assert len(_rows(root / "native-residuals.csv")) == 6


def test_no_truth_array_access_or_scientific_calls(tmp_path, monkeypatch):
    from arspectwin.identifiability import m1_native_batch_analysis as adapter
    from arspectwin.identifiability import m1_observation_sensitivity as sensitivity
    from arspectwin.infer import m1_native_forward as native
    from arspectwin.infer import m1_observation_task as task

    cfg, _, _, _ = _fixture(tmp_path, monkeypatch)
    accessed = []
    old = np.lib.npyio.NpzFile.__getitem__

    def checked(self, key):
        accessed.append(key)
        assert key not in {"targets_SI", "source_truth_physical", "cpu_expected_counts"}
        return old(self, key)

    monkeypatch.setattr(np.lib.npyio.NpzFile, "__getitem__", checked)

    def forbidden(*args, **kwargs):
        raise AssertionError("saved export may not call a scientific implementation")

    for module in (native, adapter, sensitivity, export.paths):
        monkeypatch.setattr(module, "build_native_forward", forbidden)
    monkeypatch.setattr(task, "_build_backend", forbidden)  # cached alias also covered
    for name in ("_cpu_probe_counts", "fit_observation_SI", "run_observation_task"):
        monkeypatch.setattr(task, name, forbidden)
    monkeypatch.setattr(native.NativeForward, "predict_counts_SI", forbidden)
    export.export_saved_analysis(cfg, tmp_path / "export")
    assert "exposure_s" in accessed


def test_output_once_and_no_source_overlap(tmp_path, monkeypatch):
    cfg, source, _, _ = _fixture(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="overlap"):
        export.export_saved_analysis(cfg, source / "nested")
    root = export.export_saved_analysis(cfg, tmp_path / "export")
    with pytest.raises(FileExistsError):
        export.export_saved_analysis(cfg, root)


@pytest.mark.parametrize("change", ["split", "identity", "inventory", "units", "axis", "objective"])
def test_bad_metadata_or_arrays_rejected_before_output(tmp_path, monkeypatch, change):
    cfg, source, _, state = _fixture(tmp_path, monkeypatch)
    manifest = json.loads((source / export.paths.MANIFEST).read_bytes())
    if change == "split":
        state["groups"][0]["source_split"] = "test"
    elif change == "identity":
        manifest["source_physical_group"] = "wrong"
    elif change == "inventory":
        manifest["records"].pop()
    elif change == "units":
        manifest["target_units"][1] = "m^2"
    elif change == "objective":
        manifest["records"][0]["source_sensitivity_record"]["source_fit_record"][
            "data_chi_square"
        ] = 9
    else:
        with np.load(source / export.paths.ARRAYS) as saved:
            arrays = {k: saved[k] for k in saved.files}
        arrays["task0_pixel_centers_m"] = np.array([1.5, 3.5, 2.5])
        np.savez(source / export.paths.ARRAYS, **arrays)
        manifest["output_hashes"][export.paths.ARRAYS] = file_sha256(source / export.paths.ARRAYS)
    _json(source / export.paths.MANIFEST, manifest)
    with pytest.raises(ValueError):
        export.export_saved_analysis(cfg, tmp_path / "export")
    assert not (tmp_path / "export").exists()


def test_source_drift_blocks_export_and_verification(tmp_path, monkeypatch):
    cfg, _, task, _ = _fixture(tmp_path, monkeypatch)
    root = export.export_saved_analysis(cfg, tmp_path / "export")
    export.verify_saved_export(root)
    (task / "task.inputs.manifest.json").write_text("changed", encoding="utf-8")
    with pytest.raises(ValueError):
        export.verify_saved_export(root)
    with pytest.raises(ValueError):
        export.export_saved_analysis(cfg, tmp_path / "other")


def test_output_drift_detected_and_manifest_is_not_accuracy(tmp_path, monkeypatch):
    cfg, _, _, _ = _fixture(tmp_path, monkeypatch)
    root = export.export_saved_analysis(cfg, tmp_path / "export")
    receipt = export.verify_saved_export(root)
    assert receipt["counts"]["new_optimizer_attempt_count"] == 0
    assert receipt["summary"]["fit_status_counts"] == {"boundary_limited": 2}
    assert "no_pooled_accuracy" in receipt["comparison_policy"]
    (root / "fits.csv").write_text("changed", encoding="utf-8")
    with pytest.raises(ValueError):
        export.verify_saved_export(root)


def test_output_failure_retains_partial_files_and_status(tmp_path, monkeypatch):
    cfg, _, _, _ = _fixture(tmp_path, monkeypatch)

    def unavailable_plot(*args):
        raise RuntimeError("software plot failure")

    monkeypatch.setattr(export, "_figure", unavailable_plot)
    root = tmp_path / "export"
    with pytest.raises(RuntimeError, match="software plot failure"):
        export.export_saved_analysis(cfg, root)
    state = json.loads((root / export.STATE).read_bytes())
    assert state["status"] == "failed"
    assert (root / "fits.csv").exists() and not (root / export.MANIFEST).exists()
    with pytest.raises(FileExistsError):
        export.export_saved_analysis(cfg, root)

"""Saved-result merging contracts; arbitrary arrays are software fixtures, not physics data."""

from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest

from arspectwin.infer import m1_planned_exposure_atlas as atlas
from arspectwin.infer import m1_planned_exposure_recovery as recovery
from arspectwin.learn.m1_frozen_predictor import canonical, digest, pin, read_json


def fixture(tmp_path, monkeypatch):
    marker = tmp_path / "software-source.txt"
    marker.write_text("arbitrary software fixture; no physical validation", encoding="utf-8")
    sources = []
    for run, selected in enumerate(([0, 1], [2])):
        root = tmp_path / f"source-{run}"
        root.mkdir()
        observations, slots = [], []
        for job in selected:
            for draw in range(3):
                oi = len(observations)
                row = dict(
                    observation_index=oi,
                    point_index=job,
                    job_key=f"row-{job:03d}",
                    job_directory=str(tmp_path / f"job-{job}"),
                    source_draw_index=draw,
                    draw_index=draw,
                    noise_mode="off" if draw == 0 else "shot_read",
                    exposure_s=0.4,
                    status="ready",
                    error=None,
                )
                observations.append(row)
                for mode in recovery.noise.MODES:
                    slot = dict(
                        row,
                        mode=mode,
                        status="converged",
                        parameters_SI=[1] * 6,
                        chi_square=0.0,
                        synthetic_score=None,
                        parameter_names=[f"software_parameter_{j}" for j in range(6)],
                        parameter_units_SI=["1"] * 6,
                        endpoint_CPU_selected=draw == 0,
                        endpoint_CPU_status="software_stub_not_checked",
                        attempts=[dict(attempt_index=j, status="software_stub") for j in range(3)],
                    )
                    slots.append(slot)
        catalog = [
            dict(
                plan_row_index=i,
                point_index=i % 3,
                mean_index=i % 3,
                policy_id="software-ready" if i < 3 else "software-blocked",
                job_key=f"row-{i:03d}",
                status="completed" if i in selected else "queued" if i < 3 else "plan_blocked",
                error=None,
                selected_for_recovery=i in selected,
            )
            for i in range(6)
        ]
        spec = dict(
            config=dict(
                bundle_directory=str(tmp_path / "bundle"),
                bundle_manifest_sha256="sha256:" + "a" * 64,
                selected_plan_row_indices=selected,
                endpoint_CPU_draw_index=0,
                max_nfev=120,
                max_forward_calls_per_attempt=400,
            ),
            context=dict(
                domains="software fixture",
                display_pivot_wavelength_m=800e-9,
                fit_wavelength_bounds_m=[650e-9, 950e-9],
            ),
            weights_policy="exact_saved_sigma_and_mask_not_recomputed",
            catalog_rows=catalog,
            observations=observations,
            source_bindings=[pin(marker)],
        )
        spec["content_sha256"] = digest(spec)
        result = dict(
            status="completed",
            observations=observations,
            catalog_rows=catalog,
            slots=slots,
            confidence_interval_computed=False,
            global_minimum_guaranteed=False,
        )
        (root / recovery.INPUTS).write_bytes(canonical(spec))
        (root / recovery.RESULT).write_bytes(canonical(result))
        edges = np.linspace(650e-9, 950e-9, 9)
        y = np.stack(
            [
                np.full(8, (o["point_index"] + 1) * 10 + o["draw_index"], dtype=float)
                for o in observations
            ]
        )
        fit = np.stack([y[s["observation_index"]] for s in slots])
        np.savez(
            root / recovery.ARRAYS,
            pixel_centers_m=(edges[:-1] + edges[1:]) / 2,
            pixel_edges_m=edges,
            observed_counts=y,
            sigma_counts=np.ones_like(y),
            usable_mask=np.ones_like(y, dtype=bool),
            exposure_s=np.full(len(y), 0.4),
            fitted_counts=fit,
            weighted_residuals=np.zeros_like(fit),
            endpoint_CPU_total_counts=fit.copy(),
            attempt_predicted_counts=np.repeat(fit[:, None, :], 3, axis=1),
            line_centers_m=np.array([800e-9]),
        )
        sources.append(root)
    monkeypatch.setattr(
        recovery,
        "inspect_recovery",
        lambda root: dict(
            status=read_json(Path(root) / recovery.RESULT)["status"],
            error=None,
            **dict.fromkeys(recovery.COUNTERS, 0),
        ),
    )
    return sources, marker


def test_merges_reindexes_and_preserves_sources_without_science(tmp_path, monkeypatch):
    sources, _ = fixture(tmp_path, monkeypatch)
    before = [pin(p) for root in sources for p in root.iterdir()]
    monkeypatch.setattr(recovery, "run_recovery", lambda *a: pytest.fail("refit"))
    output = atlas.build_atlas(sources, tmp_path / "atlas")
    manifest = read_json(output / atlas.MANIFEST)
    assert len(manifest["observations"]) == 9 and len(manifest["slots"]) == 18
    assert manifest["scientific_evaluations"] == 0
    assert manifest["summary"]["off_and_stochastic_rows_are_separate"]
    assert [r["status"] for r in manifest["catalog_rows"]] == ["completed"] * 3 + [
        "plan_blocked"
    ] * 3
    with np.load(output / atlas.ARRAYS, allow_pickle=False) as saved:
        assert saved["observed_counts"].shape == (9, 8)
        assert saved["fitted_counts"].shape == (18, 8)
        for si, slot in enumerate(manifest["slots"]):
            np.testing.assert_array_equal(
                saved["fitted_counts"][si], saved["observed_counts"][slot["observation_index"]]
            )
        assert saved["observed_counts"][6, 0] == 30
    assert before == [pin(Path(p["path"])) for p in before]
    assert manifest["observations"][6]["source_observation_index_in_recovery"] == 0
    assert manifest["slots"][12]["source_slot_index"] == 0
    assert atlas.inspect_atlas(output)["status"] == "completed"
    with pytest.raises(FileExistsError):
        atlas.build_atlas(sources, output)


@pytest.mark.parametrize(
    "mutation",
    [
        "duplicate",
        "missing_point",
        "geometry",
        "weights",
        "context",
        "duplicate_draw",
        "missing_branch",
        "residual",
        "state",
        "content_hash",
    ],
)
def test_rejects_mismatches_before_creating_output(tmp_path, monkeypatch, mutation):
    sources, _ = fixture(tmp_path, monkeypatch)
    path = sources[1]
    spec, result = read_json(path / recovery.INPUTS), read_json(path / recovery.RESULT)
    if mutation == "duplicate":
        sources.append(sources[0])
    elif mutation == "missing_point":
        sources = sources[:1]
    elif mutation == "geometry":
        with np.load(path / recovery.ARRAYS, allow_pickle=False) as data:
            arrays = {k: data[k].copy() for k in data.files}
        arrays["pixel_edges_m"] += 1e-12
        arrays["pixel_centers_m"] += 1e-12
        np.savez(path / recovery.ARRAYS, **arrays)
    elif mutation == "weights":
        spec["weights_policy"] = "reweighted"
    elif mutation == "context":
        spec["context"]["display_pivot_wavelength_m"] = 810e-9
    elif mutation == "duplicate_draw":
        result["observations"][1]["draw_index"] = 0
        spec["observations"] = deepcopy(result["observations"])
    elif mutation == "missing_branch":
        result["slots"].pop()
    elif mutation == "residual":
        result["slots"][0]["chi_square"] = 1.0
    elif mutation == "state":
        result["status"] = "running"
    spec["content_sha256"] = digest({k: v for k, v in spec.items() if k != "content_sha256"})
    if mutation == "content_hash":
        spec["content_sha256"] = "sha256:" + "0" * 64
    (path / recovery.INPUTS).write_bytes(canonical(spec))
    (path / recovery.RESULT).write_bytes(canonical(result))
    with pytest.raises(ValueError):
        atlas.build_atlas(sources, tmp_path / "atlas")
    assert not (tmp_path / "atlas").exists()


def test_failed_branch_is_retained_not_removed_from_summary(tmp_path, monkeypatch):
    sources, _ = fixture(tmp_path, monkeypatch)
    path = sources[1]
    result = read_json(path / recovery.RESULT)
    result["status"] = "completed_with_retained_blocks_or_limits"
    result["slots"][2].update(
        status="forward_budget_exhausted", parameters_SI=None, chi_square=None
    )
    (path / recovery.RESULT).write_bytes(canonical(result))
    output = atlas.build_atlas(sources, tmp_path / "atlas")
    manifest = read_json(output / atlas.MANIFEST)
    assert len(manifest["slots"]) == 18
    assert manifest["status"] == "completed_with_retained_blocks_or_limits"
    assert manifest["summary"]["pairs"][7]["status"] == "missing_cost_pair"


def test_source_drift_and_output_drift_are_detected(tmp_path, monkeypatch):
    sources, marker = fixture(tmp_path, monkeypatch)
    output = atlas.build_atlas(sources, tmp_path / "atlas")
    marker.write_text("changed software source", encoding="utf-8")
    with pytest.raises(ValueError, match="source hash"):
        atlas.inspect_atlas(output)
    marker.write_text("arbitrary software fixture; no physical validation", encoding="utf-8")
    (output / "paired-costs.csv").write_text("changed", encoding="utf-8")
    with pytest.raises(ValueError, match="inventory"):
        atlas.inspect_atlas(output)

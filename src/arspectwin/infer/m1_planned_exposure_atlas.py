"""Read-only union of disjoint saved recoveries; never sample, build a forward or refit."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from copy import deepcopy
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.infer import m1_observation_inputs as inputs
from arspectwin.infer import m1_planned_exposure_recovery as recovery
from arspectwin.infer.m1_planned_exposure_atlas_constants import (
    ARRAYS as ARRAYS,
)
from arspectwin.infer.m1_planned_exposure_atlas_constants import (
    MANIFEST as MANIFEST,
)
from arspectwin.infer.m1_velocity_noise_run import MODES
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.simulate.m1_planned_exposure_job import safe_output

STATE = "planned-atlas.state.json"
REQUIRED_PLAN_ROWS = (0, 1, 2)
BRANCH_ARRAYS = (
    "fitted_counts",
    "weighted_residuals",
    "endpoint_CPU_total_counts",
    "attempt_predicted_counts",
)
STATIC_ARRAYS = ("pixel_centers_m", "pixel_edges_m", "line_centers_m")
OBSERVATION_ARRAYS = ("observed_counts", "sigma_counts", "usable_mask", "exposure_s")


def _load(root: Path) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    no_links(root)
    state = recovery.inspect_recovery(root)
    if state["status"] not in {"completed", "completed_with_retained_blocks_or_limits", "failed"}:
        raise ValueError("terminal saved recovery required, never execute it implicitly")
    spec, result = read_json(root / recovery.INPUTS), read_json(root / recovery.RESULT)
    if spec["content_sha256"] != digest({k: v for k, v in spec.items() if k != "content_sha256"}):
        raise ValueError("recovery input content hash mismatch")
    inputs.check_sources(spec["source_bindings"])
    if result["status"] != state["status"] or result["observations"] != spec["observations"]:
        raise ValueError("saved state/observation identity mismatch")
    if result["confidence_interval_computed"] or result["global_minimum_guaranteed"]:
        raise ValueError("atlas accepts the declared local descriptive recovery contract only")
    with np.load(root / recovery.ARRAYS, allow_pickle=False) as data:
        required = {*inputs.ARRAY_KEYS, *BRANCH_ARRAYS, "line_centers_m"}
        if set(data.files) != required:
            raise ValueError("saved recovery array contract mismatch")
        arrays = {k: data[k].copy() for k in required}
    observations, slots = result["observations"], result["slots"]
    inputs._check_arrays({k: arrays[k] for k in inputs.ARRAY_KEYS}, len(observations))
    pixels = arrays["pixel_centers_m"].size
    starts = {len(s["attempts"]) for s in slots}
    if len(slots) != 2 * len(observations) or len(starts) != 1:
        raise ValueError("all paired branches and declared starts required")
    for key in BRANCH_ARRAYS:
        shape = (
            (len(slots), next(iter(starts)), pixels)
            if key == "attempt_predicted_counts"
            else (len(slots), pixels)
        )
        if arrays[key].dtype != np.float64 or arrays[key].shape != shape:
            raise ValueError("saved branch array alignment mismatch")
    seen = set()
    for si, slot in enumerate(slots):
        oi = slot["observation_index"]
        branch_key = (oi, slot["mode"])
        if (
            oi not in range(len(observations))
            or slot["mode"] not in MODES
            or branch_key in seen
            or slot["status"] == "pending"
        ):
            raise ValueError("duplicate, missing, pending or unknown recovery branch")
        seen.add(branch_key)
        obs = observations[oi]
        if any(
            slot[k] != obs[k]
            for k in ("point_index", "job_key", "draw_index", "noise_mode", "exposure_s")
        ):
            raise ValueError("branch/observation identity mismatch")
        if slot["status"] == "converged":
            mask = arrays["usable_mask"][oi]
            residual = (
                arrays["fitted_counts"][si, mask] - arrays["observed_counts"][oi, mask]
            ) / arrays["sigma_counts"][oi, mask]
            if not np.any(mask) or not np.isfinite(residual).all():
                raise ValueError("converged branch requires finite usable residuals")
            if not np.array_equal(
                arrays["weighted_residuals"][si, mask], residual
            ) or not np.isclose(np.sum(residual**2), slot["chi_square"], rtol=1e-12, atol=1e-12):
                raise ValueError("saved residual/cost mismatch")
    return state, spec, result, arrays


def _signature(spec: dict[str, Any]) -> dict[str, Any]:
    cfg = spec["config"]
    return dict(
        context=spec["context"],
        weights_policy=spec["weights_policy"],
        **{
            k: cfg[k]
            for k in (
                "bundle_directory",
                "bundle_manifest_sha256",
                "endpoint_CPU_draw_index",
                "max_nfev",
                "max_forward_calls_per_attempt",
            )
        },
    )


def inspect_atlas(directory: str | Path) -> dict[str, Any]:
    raw = Path(directory).absolute()
    no_links(raw)
    root = raw.resolve()
    state = read_json(root / STATE)
    if state["content_sha256"] != digest({k: v for k, v in state.items() if k != "content_sha256"}):
        raise ValueError("atlas state hash mismatch")
    actual = {
        p.relative_to(root).as_posix(): pin(p)["sha256"]
        for p in sorted(root.rglob("*"))
        if p.is_file() and p.name != STATE
    }
    if state["directory"] != str(root) or state["output_hashes"] != actual:
        raise ValueError("atlas inventory mismatch")
    for path in root.rglob("*"):
        no_links(path)
    manifest = read_json(root / MANIFEST)
    inputs.check_sources(manifest["source_bindings"])
    return state


def build_atlas(source_directories: Sequence[str | Path], directory: str | Path) -> Path:
    """Join disjoint completed/limited results and preserve every saved branch and attempt."""
    raw = Path(directory).absolute()
    no_links(raw)
    root = raw.resolve()
    for source in source_directories:
        no_links(Path(source).absolute())
    sources = [Path(p).resolve() for p in source_directories]
    safe_output(root, sources)
    if not sources or len(set(sources)) != len(sources):
        raise ValueError("unique saved recovery directories required")
    loaded = [_load(p) for p in sources]
    signature = _signature(loaded[0][1])
    if signature["weights_policy"] != "exact_saved_sigma_and_mask_not_recomputed" or any(
        _signature(item[1]) != signature for item in loaded[1:]
    ):
        raise ValueError("same source context, supports, weights and fit budgets required")
    safe_output(root, [*sources, Path(signature["bundle_directory"])])
    static = {k: loaded[0][3][k] for k in STATIC_ARRAYS}
    if any(not np.array_equal(static[k], item[3][k]) for item in loaded for k in STATIC_ARRAYS):
        raise ValueError("native geometry/selected-line identity mismatch")
    selected: set[int] = set()
    identities: set[tuple[str, int]] = set()
    catalog = deepcopy(loaded[0][1]["catalog_rows"])
    observations: list[dict[str, Any]] = []
    slots: list[dict[str, Any]] = []
    observation_values: dict[str, list[Any]] = {k: [] for k in OBSERVATION_ARRAYS}
    branch_values: dict[str, list[Any]] = {k: [] for k in BRANCH_ARRAYS}
    for ri, (state, spec, result, arrays) in enumerate(loaded):
        indices = set(spec["config"]["selected_plan_row_indices"])
        if selected & indices or not indices or not indices.issubset(REQUIRED_PLAN_ROWS):
            raise ValueError("each planned job belongs to exactly one saved recovery")
        selected |= indices
        if {o["job_key"] for o in result["observations"]} != {f"row-{i:03d}" for i in indices}:
            raise ValueError("all selected planned jobs must retain their observations")
        if len(spec["catalog_rows"]) != len(catalog):
            raise ValueError("catalog rows cannot disappear")
        for i, row in enumerate(spec["catalog_rows"]):
            if any(
                row[k] != catalog[i][k]
                for k in ("plan_row_index", "point_index", "mean_index", "policy_id", "job_key")
            ):
                raise ValueError("catalog identity mismatch")
            if i in indices:
                catalog[i] = deepcopy(row)
        for oi, obs in enumerate(result["observations"]):
            key = (obs["job_key"], obs["draw_index"])
            if (
                oi != obs["observation_index"]
                or key in identities
                or obs["job_key"] not in {f"row-{i:03d}" for i in indices}
            ):
                raise ValueError("duplicate or invalid saved observation identity")
            plan_row = spec["catalog_rows"][int(obs["job_key"].split("-")[1])]
            if obs["point_index"] != plan_row["point_index"]:
                raise ValueError("source point/catalog mismatch")
            identities.add(key)
            ni = len(observations)
            provenance = dict(
                source_run_directory=str(sources[ri]),
                source_run_status=state["status"],
                source_observation_index_in_recovery=oi,
            )
            observations.append(dict(deepcopy(obs), **provenance, observation_index=ni))
            for name in OBSERVATION_ARRAYS:
                observation_values[name].append(arrays[name][oi])
            for mode in MODES:
                si, slot = next(
                    (j, s)
                    for j, s in enumerate(result["slots"])
                    if s["observation_index"] == oi and s["mode"] == mode
                )
                slots.append(
                    dict(deepcopy(slot), **provenance, observation_index=ni, source_slot_index=si)
                )
                for name in BRANCH_ARRAYS:
                    branch_values[name].append(arrays[name][si])
    if selected != set(REQUIRED_PLAN_ROWS):
        raise ValueError("complete three-point plan coverage required")
    if len({r["exposure_s"] for r in observations}) != 1:
        raise ValueError("one common planned exposure required")
    combined = {
        **static,
        **{k: np.stack(v) for k, v in observation_values.items()},
        **{k: np.stack(v) for k, v in branch_values.items()},
    }
    summary = recovery.summarize(observations, slots)
    workspace = Path(__file__).resolve().parents[3]
    bindings = merge_sources(
        [
            *(p for item in loaded for p in item[1]["source_bindings"]),
            *(pin(p) for source in sources for p in sorted(source.rglob("*")) if p.is_file()),
            pin(Path(__file__)),
            pin(Path(__file__).with_name("m1_planned_exposure_atlas_figures.py")),
            pin(workspace / "workflows/build_planned_exposure_atlas.py"),
        ]
    )
    inputs.check_sources(bindings)
    status = (
        "completed"
        if all(s["status"] == "converged" for s in slots)
        else ("completed_with_retained_blocks_or_limits")
    )
    manifest = dict(
        schema_version="1.0.0",
        method="read_only_disjoint_saved_planned_exposure_atlas",
        status=status,
        common_contract=signature,
        required_plan_row_indices=REQUIRED_PLAN_ROWS,
        source_runs=[
            dict(
                directory=str(p),
                status=item[0]["status"],
                recorded_recovery_counters={k: item[0][k] for k in recovery.COUNTERS},
            )
            for p, item in zip(sources, loaded, strict=True)
        ],
        observations=observations,
        slots=slots,
        catalog_rows=catalog,
        summary=summary,
        branch_status_counts=dict(Counter(s["status"] for s in slots)),
        source_bindings=bindings,
        scientific_evaluations=0,
        new_noise_draws=0,
        new_optimizer_attempts=0,
        new_CPU_propagations=0,
        confidence_interval_computed=False,
        data_origin="synthetic_development_not_experiment",
        created_utc=now(),
    )
    root.mkdir(parents=True, exist_ok=False)
    atomic_json(root / MANIFEST, manifest)
    np.savez(root / ARRAYS, **combined)
    recovery.export_tables(root, slots, summary)
    state = dict(directory=str(root), status=status, error=None, scientific_evaluations=0)
    try:
        from arspectwin.infer.m1_planned_exposure_atlas_figures import render_atlas

        render_atlas(root)
        inputs.check_sources(bindings)
    except BaseException as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
        atomic_json(root / MANIFEST, dict(manifest, status="failed", error=state["error"]))
    finally:
        state["output_hashes"] = {
            p.relative_to(root).as_posix(): pin(p)["sha256"]
            for p in sorted(root.rglob("*"))
            if p.is_file()
        }
        state["content_sha256"] = digest(state)
        atomic_json(root / STATE, state)
    return root

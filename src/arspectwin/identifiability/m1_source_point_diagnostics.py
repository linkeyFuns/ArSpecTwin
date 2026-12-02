"""Budgeted local source-point Jacobians; reuse frozen geometry/weights, no fits."""

from __future__ import annotations

from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.identifiability.m1_observation_sensitivity import (
    bounded_jacobians,
    decode_support,
    encode_support,
    matrix_diagnostics,
    step_check,
)
from arspectwin.infer import m1_observation_inputs as inputs
from arspectwin.infer import m1_saved_mean_robustness as parent
from arspectwin.infer.m1_joint_backend_audit import _signal_agreement
from arspectwin.infer.m1_width_law_recovery import WidthLawFitDomain, source_and_law
from arspectwin.learn.m1_frozen_predictor import merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.schemas import StrictModel
from arspectwin.simulate import m1_scenario_pipeline as pipeline
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.spectra.gaussian_width_law import WavelengthCoordinate

INPUTS = "source-diagnostics.inputs.json"
STATE = "source-diagnostics.state.json"
RESULT = "source-diagnostics.manifest.json"
ARRAYS = "source-diagnostics.npz"
CLAIM = "runner.claim.json"
COUNTERS = ("backend_builds", "fast_forward_calls", "source_packet_decodes")
ABLATIONS = {
    "all_free": (1, 2, 3, 4, 5),
    "response_fixed": (1, 2, 3, 5),
    "background_fixed": (1, 2, 4),
    "response_background_fixed": (1, 2),
}


class DiagnosticsConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    study_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
    source_directory: Path
    source_inputs_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    source_state_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    support_steps: tuple[float, float]
    maximum_relative_column_change: float = Field(gt=0, lt=1)
    svd_relative_rank_tolerance: float = Field(gt=0, lt=1e-2)
    line_region_half_width_nm: float = Field(gt=0, le=5)
    maximum_fast_forward_calls: int = Field(ge=25, le=200)

    @model_validator(mode="after")
    def steps(self) -> DiagnosticsConfig:
        if not 0 < self.support_steps[1] < self.support_steps[0] < 0.01:
            raise ValueError("two decreasing positive support-coordinate steps required")
        return self


def temperature_projection(
    matrix: Any, nuisance_indices: tuple[int, ...], relative_tolerance: float
) -> tuple[dict[str, Any], Any]:
    """Orthogonal nuisance removal; norm fraction and information fraction are distinct."""
    j = np.asarray(matrix, dtype=float)
    if j.ndim != 2 or j.shape[1] != 6 or j.shape[0] < 6 or not np.isfinite(j).all():
        raise ValueError("finite six-column masked matrix required")
    if not 0 < relative_tolerance < 1 or len(set(nuisance_indices)) != len(nuisance_indices):
        raise ValueError("valid relative threshold and unique nuisance columns required")
    if any(k not in range(1, 6) for k in nuisance_indices):
        raise ValueError("temperature cannot be a nuisance column")
    t = j[:, 0]
    norm = float(np.linalg.norm(t))
    nuisance = j[:, nuisance_indices]
    norms = np.linalg.norm(nuisance, axis=0)
    nonzero = norms > 0
    rank = 0
    residual = t.copy()
    if nonzero.any():
        u, singular, _ = np.linalg.svd(nuisance[:, nonzero] / norms[nonzero], full_matrices=False)
        rank = int(np.count_nonzero(singular > singular[0] * relative_tolerance))
        residual -= u[:, :rank] @ (u[:, :rank].T @ t)
    retained = float(np.linalg.norm(residual))
    fraction = retained / norm if norm else None
    return dict(
        nuisance_indices=list(nuisance_indices),
        nuisance_rank=rank,
        nuisance_column_count=len(nuisance_indices),
        raw_temperature_norm=norm,
        projected_temperature_norm=retained,
        retained_norm_fraction=fraction,
        retained_information_fraction=fraction**2 if fraction is not None else None,
        status="zero_temperature_column"
        if not norm
        else ("rank_deficient_nuisance" if rank < len(nuisance_indices) else "computed"),
    ), residual


def partition_regions(centers: Any, line_centers: Any, mask: Any, half_width_nm: float) -> Any:
    """Disjoint nearest-line windows and complement; no double counting overlapping windows."""
    x, lines, active = np.asarray(centers), np.asarray(line_centers), np.asarray(mask)
    if (
        x.ndim != 1
        or active.shape != x.shape
        or active.dtype != np.bool_
        or lines.ndim != 1
        or not lines.size
        or not np.isfinite(x).all()
        or not np.isfinite(lines).all()
        or half_width_nm <= 0
    ):
        raise ValueError("finite pixel/line centers, boolean mask and positive window required")
    distances = np.abs(x[:, None] - lines[None, :])
    nearest = distances.argmin(axis=1)
    labels = np.where(
        distances[np.arange(x.size), nearest] <= half_width_nm * 1e-9, nearest, lines.size
    )
    return np.where(active, labels, -1)


def region_energy(residual: Any, labels: Any, line_centers: Any) -> list[dict[str, Any]]:
    g, labels, lines = (
        np.asarray(residual, dtype=float),
        np.asarray(labels),
        np.asarray(line_centers),
    )
    if g.shape != labels.shape or not np.isfinite(g).all() or np.any(labels < 0):
        raise ValueError("finite masked derivative and disjoint active region labels required")
    total = float(g @ g)
    rows = []
    for k in range(lines.size + 1):
        local = g[labels == k]
        energy = float(local @ local)
        rows.append(
            dict(
                region_index=k,
                region_label=f"{lines[k] * 1e9:.3f} nm" if k < lines.size else "complement",
                line_center_m=float(lines[k]) if k < lines.size else None,
                pixel_count=local.size,
                projected_temperature_energy=energy,
                projected_temperature_energy_share=energy / total if total > 0 else None,
            )
        )
    return rows


def preview(config_path: str | Path) -> dict[str, Any]:
    path = Path(config_path).absolute()
    no_links(path)
    cfg = DiagnosticsConfig.model_validate(yaml.safe_load(path.read_bytes()))
    raw = path.parent / cfg.source_directory
    no_links(raw)
    source = raw.resolve()
    if (
        pin(source / parent.INPUTS)["sha256"] != cfg.source_inputs_sha256
        or pin(source / parent.STATE)["sha256"] != cfg.source_state_sha256
    ):
        raise ValueError("source identity mismatch")
    state = parent.inspect(source)
    if not state["status"].startswith("completed") or state["error"] is not None:
        raise ValueError("completed source cohort required")
    spec = read_json(source / parent.INPUTS)
    domain = WidthLawFitDomain.model_validate(spec["context"]["domains"]["constant_velocity"])
    points = []
    for point in spec["points"]:
        references = point["reference_off_slots"]
        if len(references) != 2 or any(
            r["endpoint_CPU_status"] != "within_tolerance" or r["noise_mode"] != "off"
            for r in references
        ):
            raise ValueError("CPU-admitted saved off source references required")
        p = {
            k: point[k]
            for k in (
                "point_index",
                "source_directory",
                "source_observation_index",
                "exposure_s",
                "parameters_velocity_SI",
            )
        }
        p["support_coordinates"] = encode_support(
            p["parameters_velocity_SI"], domain.lower_parameters_SI, domain.upper_parameters_SI
        ).tolist()
        points.append(p)
    if not 1 <= len(points) <= 8 or [p["point_index"] for p in points] != list(range(len(points))):
        raise ValueError("one to eight sequential source points required")
    budget = dict(
        backend_builds_upper_bound=1,
        fast_forward_calls_upper_bound=25 * len(points),
        source_packet_decodes_upper_bound=len({p["source_directory"] for p in points}),
    )
    if budget["fast_forward_calls_upper_bound"] > cfg.maximum_fast_forward_calls:
        raise ValueError("declared ceiling below full two-step derivative budget")
    sources = merge_sources(
        [
            *spec["source_bindings"],
            pin(source / parent.STATE),
            *(pin(source / name) for name in state["output_hashes"]),
            pin(path),
            pin(Path(__file__)),
            pin(Path(__file__).resolve().parents[3] / "workflows/run_source_point_diagnostics.py"),
        ]
    )
    parent.check_sources(sources)
    return parent.seal(
        dict(
            config=cfg.model_dump(mode="json") | {"source_directory": str(source)},
            context=spec["context"],
            domain=domain.model_dump(mode="json"),
            points=points,
            source_bindings=sources,
            budget=budget,
            preparation_scientific_calls=0,
            preparation_array_decodes=0,
            method="source_point_two_step_support_Jacobian_SVD_projection",
            optimizer_calls=0,
            CPU_propagations=0,
            noise_draws=0,
            confidence_interval_computed=False,
            model_probability_computed=False,
            fixed_weights_are_oracle_development_weights=True,
        )
    )


def checkpoint(root: Path, state: dict[str, Any]) -> None:
    state.update(
        output_hashes={
            p.relative_to(root).as_posix(): pin(p)["sha256"]
            for p in sorted(root.rglob("*"))
            if p.is_file() and p != root / STATE
        },
        updated_utc=now(),
    )
    atomic_json(root / STATE, parent.seal(state))


def inspect(directory: str | Path) -> dict[str, Any]:
    raw = Path(directory).absolute()
    no_links(raw)
    root = raw.resolve()
    spec, state = read_json(root / INPUTS), read_json(root / STATE)
    parent.check_seal(spec)
    parent.check_seal(state)
    inventory = {}
    for p in root.rglob("*"):
        no_links(p)
        if not p.resolve().is_relative_to(root):
            raise ValueError("diagnostics inventory escape")
        if p.is_file() and p != root / STATE:
            inventory[p.relative_to(root).as_posix()] = pin(p)["sha256"]
    if (
        spec["directory"] != str(root)
        or state["directory"] != str(root)
        or state["inputs_sha256"] != pin(root / INPUTS)["sha256"]
        or state["budget"] != spec["budget"]
        or state["output_hashes"] != inventory
        or any(not 0 <= state[k] <= state["budget"][k + "_upper_bound"] for k in COUNTERS)
    ):
        raise ValueError("diagnostics identity/input/budget/inventory mismatch")
    return state


def prepare(config_path: str | Path, directory: str | Path) -> Path:
    spec = preview(config_path)
    raw = Path(directory).absolute()
    no_links(raw)
    root = raw.resolve()
    safe_output(
        root,
        [
            Path(spec["config"]["source_directory"]),
            Path(spec["context"]["task_directory"]),
            *(Path(p["source_directory"]) for p in spec["points"]),
        ],
    )
    spec.update(directory=str(root), created_utc=now())
    root.mkdir(parents=True, exist_ok=False)
    atomic_json(root / INPUTS, parent.seal(spec))
    checkpoint(
        root,
        dict(
            directory=str(root),
            status="prepared",
            phase="awaiting_explicit_run",
            error=None,
            duration_s=None,
            inputs_sha256=pin(root / INPUTS)["sha256"],
            budget=spec["budget"],
            **dict.fromkeys(COUNTERS, 0),
        ),
    )
    return root


def run(directory: str | Path) -> Path:
    root = Path(directory).resolve()
    state = inspect(root)
    if state["status"] != "prepared" or (root / CLAIM).exists():
        raise ValueError("prepared diagnostics may run once; no replay/resume")
    spec = read_json(root / INPUTS)
    parent.check_sources(spec["source_bindings"])
    with (root / CLAIM).open("x", encoding="utf-8") as stream:
        stream.write(now())
    start = perf_counter()
    records = [
        dict(
            point_index=p["point_index"],
            source_parameters_SI=p["parameters_velocity_SI"],
            status="not_executed",
            error=None,
            metrics=None,
        )
        for p in spec["points"]
    ]
    arrays: dict[str, Any] = {}

    def persist() -> None:
        if arrays:
            np.savez(root / ARRAYS, **arrays)
        atomic_json(
            root / RESULT,
            parent.seal(
                pipeline.clean(
                    dict(
                        study_id=spec["config"]["study_id"],
                        status=state["status"],
                        points=records,
                        counters={k: state[k] for k in COUNTERS},
                        budget=spec["budget"],
                        error=state["error"],
                        config=spec["config"],
                        domain=spec["domain"],
                        optimizer_calls=0,
                        CPU_propagations=0,
                        noise_draws=0,
                        confidence_interval_computed=False,
                    )
                )
            ),
        )
        checkpoint(root, state)

    interrupted = None
    record = None
    trace: dict[str, Any] = {}
    try:
        state.update(status="running", phase="source_point_derivatives")
        state["backend_builds"] += 1
        persist()
        backend, _ = pipeline.build_runtime(spec)
        model = backend.model
        coordinate: WavelengthCoordinate = (
            "vacuum"
            if model.wavelength_medium.value == "vacuum"
            else "air_constant_index_approximation"
        )
        domain = WidthLawFitDomain.model_validate(spec["domain"])
        lo, hi = np.asarray(domain.lower_parameters_SI), np.asarray(domain.upper_parameters_SI)
        cache = {}
        for point, record in zip(spec["points"], records, strict=True):
            record["status"] = "numerical_failed"
            trace = {}
            source = point["source_directory"]
            if source not in cache:
                state["source_packet_decodes"] += 1
                cache[source] = inputs.load_observation_packet(Path(source) / "observations")
            packet = cache[source]
            i = point["source_observation_index"]
            if (
                packet.manifest.records[i].status != "ready"
                or packet.manifest.wavelength_medium != model.wavelength_medium.value
                or not np.array_equal(packet.arrays["pixel_centers_m"], model.pixel_centers_m)
                or not np.array_equal(packet.arrays["pixel_edges_m"], model.pixel_edges_m)
                or float(packet.arrays["exposure_s"][i]) != point["exposure_s"]
            ):
                raise ValueError("saved source native geometry/medium/exposure mismatch")
            sigma = packet.arrays["sigma_counts"][i]
            mask = packet.arrays["usable_mask"][i]
            q = np.asarray(point["support_coordinates"])

            def forward(value: Any, exposure: float = point["exposure_s"]) -> Any:
                if state["fast_forward_calls"] >= spec["budget"]["fast_forward_calls_upper_bound"]:
                    raise ValueError("fast forward budget exhausted")
                state["fast_forward_calls"] += 1
                source_state, law = source_and_law(
                    decode_support(value, lo, hi), "constant_velocity", coordinate
                )
                return backend.predict_counts_SI(source_state, law, exposure)

            values = bounded_jacobians(
                forward,
                q,
                tuple(range(6)),
                sigma,
                mask,
                tuple(spec["config"]["support_steps"]),
                trace=trace,
            )
            prefix = f"point_{point['point_index']:03d}_"
            arrays.update(
                {
                    prefix + k: values[k]
                    for k in (
                        "evaluation_coordinates",
                        "evaluation_predicted_counts",
                        "weighted_jacobians",
                    )
                }
            )
            arrays.update(
                {
                    prefix + "sigma_counts": sigma,
                    prefix + "fit_mask": mask,
                    prefix + "pixel_centers_m": model.pixel_centers_m,
                    prefix + "pixel_edges_m": model.pixel_edges_m,
                }
            )
            dark = model.dark_rate_counts_s * point["exposure_s"]
            l2, maximum = _signal_agreement(
                packet.arrays["observed_counts"][i] - dark,
                values["evaluation_predicted_counts"][0] - dark,
            )
            record.update(
                fit_pixel_count=int(mask.sum()),
                support_coordinates=q.tolist(),
                prediction_evaluation_count=values["prediction_evaluation_count"],
                stencils=values["stencils"],
                evaluation_status=values["evaluation_status"],
                saved_CPU_baseline_relative_l2=l2,
                saved_CPU_baseline_active_max_relative=maximum,
            )
            check = step_check(
                values["weighted_jacobians"][:, mask, :],
                spec["config"]["maximum_relative_column_change"],
            )
            record["step_check"] = check
            baseline_ok = (
                l2 <= spec["context"]["relative_l2_tolerance"]
                and maximum <= spec["context"]["active_max_relative_tolerance"]
            )
            record["status"] = (
                "accepted"
                if baseline_ok and check["status"] == "accepted"
                else ("baseline_outside_tolerance" if not baseline_ok else "step_unstable")
            )
            if record["status"] == "accepted":
                j = values["weighted_jacobians"][1, mask, :]
                record["metrics"] = matrix_diagnostics(
                    j, spec["config"]["svd_relative_rank_tolerance"]
                )
                projections = {}
                residual = None
                for name, indices in ABLATIONS.items():
                    metrics, g = temperature_projection(
                        j, indices, spec["config"]["svd_relative_rank_tolerance"]
                    )
                    projections[name] = metrics
                    if name == "all_free":
                        residual = g
                record["temperature_projections"] = projections
                labels = partition_regions(
                    model.pixel_centers_m,
                    backend.line_centers_m,
                    mask,
                    spec["config"]["line_region_half_width_nm"],
                )
                record["regions"] = region_energy(residual, labels[mask], backend.line_centers_m)
                arrays[prefix + "projected_temperature_derivative"] = residual
                arrays[prefix + "region_labels"] = labels
            persist()
        parent.check_sources(spec["source_bindings"])
        state["status"] = (
            "completed"
            if all(r["status"] == "accepted" for r in records)
            else "completed_with_retained_blocks"
        )
    except BaseException as error:
        state.update(status="failed", error=f"{type(error).__name__}: {error}")
        if record is not None:
            record.update(
                status="numerical_failed",
                error=state["error"],
                prediction_evaluation_count=len(trace.get("evaluation_status", [])),
                evaluation_status=trace.get("evaluation_status", []),
            )
            for key in (
                "evaluation_coordinates",
                "evaluation_predicted_counts",
                "weighted_jacobians",
            ):
                if key in trace:
                    arrays[f"point_{record['point_index']:03d}_" + key] = np.asarray(trace[key])
        if isinstance(error, (KeyboardInterrupt, SystemExit)):
            interrupted = error
    finally:
        state.update(phase="terminal", duration_s=perf_counter() - start)
        persist()
    if interrupted is not None:
        raise interrupted
    return root

"""Bound-aware local diagnostics of saved native fits; no CPU propagation or optimizer."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from numpy.typing import NDArray
from pydantic import Field, model_validator

from arspectwin.atomic import file_sha256
from arspectwin.infer import m1_observation_inputs as inputs
from arspectwin.infer import m1_observation_task as task
from arspectwin.infer.m1_native_forward import NativeForward, build_native_forward
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_simulation_job import _canonical

FloatArray = NDArray[np.float64]
MANIFEST = "local-sensitivity.manifest.json"
ARRAYS = "local-sensitivity.npz"
METHOD = "saved_native_basis_bound_aware_local_support_coordinate_jacobian_svd"
LABELS = ("T_exc", "N_upper", "sigma", "B", "r", "b")


class SensitivityConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    study_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
    comparison_directory: Path
    support_steps: tuple[float, float]
    maximum_relative_column_change: float = Field(gt=0, lt=1)
    svd_relative_rank_tolerance: float = Field(gt=0, lt=1)
    active_bound_coordinate_tolerance: float = Field(gt=0, lt=1e-2)

    @model_validator(mode="after")
    def declared_steps(self) -> SensitivityConfig:
        if not 0 < self.support_steps[1] < self.support_steps[0] < 0.25:
            raise ValueError("two positive decreasing support-coordinate steps required")
        return self


def _coordinate(point: Any) -> FloatArray:
    q = np.asarray(point, dtype=np.float64)
    if q.shape != (6,) or not np.isfinite(q).all() or np.any((q < 0) | (q > 1)):
        raise ValueError("six finite support coordinates inside [0, 1] required")
    return q


def _bounds(lower_SI: Any, upper_SI: Any) -> tuple[FloatArray, FloatArray]:
    lo, hi = np.asarray(lower_SI, dtype=float), np.asarray(upper_SI, dtype=float)
    if (
        lo.shape != (6,)
        or hi.shape != (6,)
        or not np.isfinite([lo, hi]).all()
        or np.any(hi <= lo)
        or np.any(lo[:4] <= 0)
    ):
        raise ValueError("six ordered finite SI bounds with positive first four required")
    return lo, hi


def encode_support(physical_SI: Any, lower_SI: Any, upper_SI: Any) -> FloatArray:
    lo, hi = _bounds(lower_SI, upper_SI)
    p = np.asarray(physical_SI, dtype=float)
    if p.shape != (6,) or not np.isfinite(p).all() or np.any((p < lo) | (p > hi)):
        raise ValueError("saved physical SI point must stay inside declared bounds")
    return _coordinate(
        np.r_[
            np.log(p[:4] / lo[:4]) / np.log(hi[:4] / lo[:4]), (p[4:] - lo[4:]) / (hi[4:] - lo[4:])
        ]
    )


def decode_support(coordinates: Any, lower_SI: Any, upper_SI: Any) -> FloatArray:
    q, (lo, hi) = _coordinate(coordinates), _bounds(lower_SI, upper_SI)
    p = np.r_[lo[:4] * np.exp(q[:4] * np.log(hi[:4] / lo[:4])), lo[4:] + q[4:] * (hi[4:] - lo[4:])]
    # Exact endpoints are reconstructed literally, not clipped extrapolations.
    return np.where(q == 0, lo, np.where(q == 1, hi, p))


def bounded_jacobians(
    forward: Callable[[FloatArray], FloatArray],
    coordinates: Any,
    free_indices: tuple[int, ...],
    sigma_counts: Any,
    fit_mask: Any,
    steps: tuple[float, float],
    *,
    trace: dict[str, Any] | None = None,
) -> dict[str, Any]:
    q = _coordinate(coordinates)
    sigma, mask = np.asarray(sigma_counts, dtype=float), np.asarray(fit_mask)
    if (
        sigma.ndim != 1
        or mask.shape != sigma.shape
        or mask.dtype != np.bool_
        or not mask.any()
        or not np.isfinite(sigma[mask]).all()
        or np.any(sigma[mask] <= 0)
    ):
        raise ValueError("aligned boolean fit mask and positive finite active sigma required")
    if (
        not free_indices
        or len(set(free_indices)) != len(free_indices)
        or any(i not in range(6) for i in free_indices)
    ):
        raise ValueError("unique free parameter indices required")
    if not 0 < steps[1] < steps[0] < 0.25:
        raise ValueError("two decreasing positive coordinate steps required")
    log = trace if trace is not None else {}
    log.update(
        evaluation_coordinates=[],
        evaluation_predicted_counts=[],
        evaluation_status=[],
        stencils=[[], []],
        weighted_jacobians=np.full((2, sigma.size, len(free_indices)), np.nan),
    )

    def evaluate(point: FloatArray) -> int:
        _coordinate(point)
        index = len(log["evaluation_coordinates"])
        log["evaluation_coordinates"].append(point.copy())
        log["evaluation_predicted_counts"].append(np.full_like(sigma, np.nan))
        log["evaluation_status"].append("failed")
        prediction = np.asarray(forward(point), dtype=float)
        if prediction.shape != sigma.shape or not np.isfinite(prediction[mask]).all():
            raise ValueError("finite aligned active native prediction required")
        log["evaluation_predicted_counts"][index] = prediction
        log["evaluation_status"][index] = "computed"
        return index

    evaluate(q)
    for si, h in enumerate(steps):
        for column, j in enumerate(free_indices):
            if q[j] - h >= 0 and q[j] + h <= 1:
                offsets, coefficients, kind = (
                    (h, -h),
                    (0.0, 1 / (2 * h), -1 / (2 * h)),
                    "central_second_order",
                )
            elif q[j] + 2 * h <= 1:
                offsets, coefficients, kind = (
                    (h, 2 * h),
                    (-3 / (2 * h), 4 / (2 * h), -1 / (2 * h)),
                    "forward_second_order",
                )
            elif q[j] - 2 * h >= 0:
                offsets, coefficients, kind = (
                    (-h, -2 * h),
                    (3 / (2 * h), -4 / (2 * h), 1 / (2 * h)),
                    "backward_second_order",
                )
            else:
                raise ValueError("no admissible derivative stencil")
            indices = [0]
            for offset in offsets:
                point = q.copy()
                point[j] += offset
                indices.append(evaluate(point))
            values = np.stack([log["evaluation_predicted_counts"][i][mask] for i in indices])
            log["weighted_jacobians"][si, mask, column] = (
                np.asarray(coefficients) @ values / sigma[mask]
            )
            log["stencils"][si].append(
                dict(axis=j, kind=kind, indices=indices, coefficients=coefficients)
            )
    result = dict(log)
    result.update(
        evaluation_coordinates=np.asarray(log["evaluation_coordinates"]),
        evaluation_predicted_counts=np.asarray(log["evaluation_predicted_counts"]),
        prediction_evaluation_count=len(log["evaluation_status"]),
    )
    return result


def step_check(matrices: Any, tolerance: float) -> dict[str, Any]:
    coarse, fine = np.asarray(matrices, dtype=float)
    if not np.isfinite([coarse, fine]).all():
        raise ValueError("finite masked derivative matrices required")
    norms = np.linalg.norm(fine, axis=0)
    absolute = np.linalg.norm(coarse - fine, axis=0)
    relative = absolute / np.maximum(norms, 1e-12)
    return dict(
        status="accepted" if np.all(relative <= tolerance) else "step_unstable",
        relative_column_changes=relative.tolist(),
        absolute_column_changes=absolute.tolist(),
        maximum_relative_column_change=float(relative.max()),
        denominator_floor=1e-12,
    )


def _nullable(value: Any) -> Any:
    if isinstance(value, np.ndarray):
        return _nullable(value.tolist())
    if isinstance(value, dict):
        return {k: _nullable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_nullable(v) for v in value]
    if isinstance(value, (float, np.floating)):
        return float(value) if np.isfinite(value) else None
    return value


def matrix_diagnostics(matrix: Any, relative_rank_tolerance: float) -> dict[str, Any]:
    j = np.asarray(matrix, dtype=float)
    if j.ndim != 2 or j.shape[0] < j.shape[1] or not j.shape[1] or not np.isfinite(j).all():
        raise ValueError("finite overdetermined weighted matrix required")
    if not 0 < relative_rank_tolerance < 1:
        raise ValueError("relative rank tolerance must be inside (0, 1)")
    _, s, vh = np.linalg.svd(j, full_matrices=False)
    rank = int(np.count_nonzero(s > relative_rank_tolerance * s[0]))
    norms = np.linalg.norm(j, axis=0)
    cosines = np.full((j.shape[1], j.shape[1]), np.nan)
    nonzero = norms > 0
    unit = j[:, nonzero] / norms[nonzero]
    cosines[np.ix_(nonzero, nonzero)] = np.clip(unit.T @ unit, -1, 1)
    retained: list[float | None] = []
    for k in range(j.shape[1]):
        other = np.arange(j.shape[1]) != k
        if norms[k] == 0:
            retained.append(None)
            continue
        nuisance = j[:, other][:, norms[other] > 0]
        if nuisance.shape[1]:
            nuisance /= np.linalg.norm(nuisance, axis=0)
            u, ns, _ = np.linalg.svd(nuisance, full_matrices=False)
            nr = int(np.count_nonzero(ns > ns[0] * relative_rank_tolerance))
            basis = u[:, :nr]
            perpendicular = j[:, k] - basis @ (basis.T @ j[:, k])
        else:
            perpendicular = j[:, k]
        retained.append(float(np.linalg.norm(perpendicular) / norms[k]))
    weak = vh[-1].copy()
    if weak[np.argmax(np.abs(weak))] < 0:
        weak *= -1
    return dict(
        singular_values=s.tolist(),
        numerical_rank=rank,
        condition_number=float(s[0] / s[-1]) if rank == j.shape[1] else None,
        column_norms=norms.tolist(),
        column_cosines=_nullable(cosines),
        retained_norm_fractions=retained,
        weak_direction=weak.tolist(),
        weak_direction_note=(
            "representative linear direction; sign arbitrary; not a confidence interval"
        ),
    )


def feasible_interval(coordinates: Any, direction: Any) -> list[float]:
    q, v = np.asarray(coordinates, dtype=float), np.asarray(direction, dtype=float)
    if (
        q.shape != v.shape
        or q.ndim != 1
        or not np.isfinite([q, v]).all()
        or np.any((q < 0) | (q > 1))
        or not np.any(v)
    ):
        raise ValueError("aligned feasible coordinates and nonzero finite direction required")
    nonzero = v != 0
    a, b = -q[nonzero] / v[nonzero], (1 - q[nonzero]) / v[nonzero]
    return [float(np.minimum(a, b).max()), float(np.maximum(a, b).min())]


def analyse_point(
    forward: Callable[[FloatArray], FloatArray],
    coordinates: Any,
    free_indices: tuple[int, ...],
    sigma_counts: Any,
    fit_mask: Any,
    observed_counts: Any,
    saved_prediction_counts: Any,
    config: SensitivityConfig,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """All attempts survive; unstable/failed derivatives never acquire success metrics."""
    trace: dict[str, Any] = {}
    record: dict[str, Any] = dict(
        status="numerical_failed",
        error=None,
        metrics=None,
        fixed_shapes_same_point_ablation=None,
        step_check=None,
        prediction_evaluation_count=0,
        free_indices=list(free_indices),
    )
    try:
        q = _coordinate(coordinates)
        mask, sigma = np.asarray(fit_mask), np.asarray(sigma_counts, dtype=float)
        observed, saved = (
            np.asarray(observed_counts, dtype=float),
            np.asarray(saved_prediction_counts, dtype=float),
        )
        if observed.shape != sigma.shape or saved.shape != sigma.shape or mask.shape != sigma.shape:
            raise ValueError("native observation/prediction alignment mismatch")
        if (
            mask.dtype != np.bool_
            or not np.isfinite(observed[mask]).all()
            or not np.isfinite(saved[mask]).all()
        ):
            raise ValueError("invalid active native observation or saved prediction")
        values = bounded_jacobians(
            forward, q, free_indices, sigma, mask, config.support_steps, trace=trace
        )
        base = values["evaluation_predicted_counts"][0]
        if not np.allclose(base, saved, rtol=1e-10, atol=1e-8, equal_nan=True):
            raise ValueError("saved base prediction replay mismatch")
        record["step_check"] = step_check(
            values["weighted_jacobians"][:, mask], config.maximum_relative_column_change
        )
        record["status"] = record["step_check"]["status"]
        record["support_coordinates"] = q.tolist()
        record["base_prediction_maximum_absolute_difference_counts"] = float(
            np.max(np.abs(base[mask] - saved[mask]))
        )
        if record["status"] == "accepted":
            j = values["weighted_jacobians"][1, mask]
            residual = (base[mask] - observed[mask]) / sigma[mask]
            record["data_chi_square"] = float(residual @ residual)
            record["metrics"] = matrix_diagnostics(j, config.svd_relative_rank_tolerance)
            gradient = j.T @ residual  # gradient of data chi-square / 2 in support coordinates.
            record["half_chi_square_gradient"] = gradient.tolist()
            record["weak_direction_bound_step_interval"] = feasible_interval(
                q[list(free_indices)], record["metrics"]["weak_direction"]
            )
            active = []
            for k, axis in enumerate(free_indices):
                bound = (
                    "lower"
                    if q[axis] <= config.active_bound_coordinate_tolerance
                    else (
                        "upper" if q[axis] >= 1 - config.active_bound_coordinate_tolerance else None
                    )
                )
                if bound:
                    active.append(
                        dict(
                            parameter_name=task.TARGET_NAMES[axis],
                            bound=bound,
                            feasible_inward_half_chi_square_slope=float(
                                gradient[k] if bound == "lower" else -gradient[k]
                            ),
                        )
                    )
            record["active_bounds"] = active
            if free_indices == tuple(range(6)):
                record["fixed_shapes_same_point_ablation"] = matrix_diagnostics(
                    j[:, :4], config.svd_relative_rank_tolerance
                )
    except Exception as error:
        record.update(
            status="numerical_failed",
            error=dict(type=type(error).__name__, message=str(error)),
            metrics=None,
            fixed_shapes_same_point_ablation=None,
        )
    record["prediction_evaluation_count"] = len(trace.get("evaluation_status", []))
    return record, trace


def _read(path: Path) -> dict[str, Any]:
    return dict(json.loads(path.read_bytes()))


def _sources(
    config_path: Path, config: SensitivityConfig
) -> tuple[Path, dict[str, Any], list[dict[str, Any]]]:
    root = (config_path.parent / config.comparison_directory).resolve()
    path = root / "comparison.manifest.json"
    comparison = _read(path)
    if comparison.get("method") != "read_only_paired_native_observation_diagnostics":
        raise ValueError("frozen paired observation comparison required")
    inputs.check_sources(comparison["source_bindings"])
    for name, digest in comparison["output_hashes"].items():
        if (
            name not in {"comparison.zh.md", "comparison.en.md", "native-instrument-comparison.png"}
            or file_sha256(root / name) != digest
        ):
            raise ValueError("comparison output identity mismatch")
    records = list(comparison["source_bindings"])
    for p, role in (
        (path, "paired_comparison"),
        (config_path, "sensitivity_config"),
        (Path(__file__).resolve(), "sensitivity_implementation"),
        (
            Path(__file__).resolve().parents[3] / "workflows/report_observation_sensitivity.py",
            "sensitivity_workflow",
        ),
    ):
        records.append(dict(path=str(p), sha256=file_sha256(p), role=role))
    return root, comparison, records


def _protect_output(output: Path, comparison_root: Path, sources: list[dict[str, Any]]) -> None:
    if any(p.is_symlink() for p in (output, *output.parents)):
        raise ValueError("output symlink forbidden")
    target = output.resolve()
    if target.is_relative_to(comparison_root) or any(
        target.is_relative_to(Path(r["path"]).parent) or Path(r["path"]).is_relative_to(target)
        for r in sources
    ):
        raise ValueError("output must stay outside frozen input and source directories")
    if target.exists():
        raise FileExistsError("refusing to overwrite local sensitivity report")


def _saved_point_forward(
    backend: NativeForward,
    baseline_SI: FloatArray,
    baseline_coordinates: FloatArray,
    lower_SI: FloatArray,
    upper_SI: FloatArray,
    exposure_s: float,
) -> Callable[[FloatArray], FloatArray]:
    def forward(point: FloatArray) -> FloatArray:
        # Preserve the saved baseline literally; perturb within declared support.
        physical = (
            baseline_SI
            if np.array_equal(point, baseline_coordinates)
            else decode_support(point, lower_SI, upper_SI)
        )
        return backend.predict_counts_SI(physical, exposure_s)

    return forward


def run_saved_sensitivity(config_path: str | Path, directory: str | Path) -> Path:
    path, output = Path(config_path).resolve(), Path(directory).absolute()
    config = SensitivityConfig.model_validate(yaml.safe_load(path.read_bytes()))
    comparison_root, comparison, sources = _sources(path, config)
    _protect_output(output, comparison_root, sources)
    rows: list[dict[str, Any]] = []
    arrays: dict[str, Any] = {}
    for ti, item in enumerate(comparison["tasks"]):
        root = Path(item["task_directory"])
        task.inspect_observation_task(root)
        if file_sha256(root / task.RESULT) != item["result_manifest_sha256"]:
            raise ValueError("saved fit result identity mismatch")
        spec = _read(root / task.SPEC)
        request = task.ObservationTaskRequest.model_validate(spec["request"])
        packet = inputs.load_observation_packet(root)
        model = task._load_instrument(request.instrument_config)
        geometry = task._geometry(request, packet, model)
        low, high = np.asarray(request.lower_parameters_SI), np.asarray(request.upper_parameters_SI)
        backend = None
        backend_error = None
        try:
            if item["backend_admission"]["status"] != "admitted":
                raise ValueError("saved backend was not admitted")
            with np.load(root / "continuum-basis.npz", allow_pickle=False) as saved:
                corners = saved["corner_unit_rate_counts_s"]
            backend = build_native_forward(
                model, spec["physical_bindings"], low, high, corners_counts_s=corners
            )
            if backend.new_cpu_corner_evaluation_count != 0:
                raise AssertionError("saved basis unexpectedly propagated CPU")
        except Exception as error:
            backend_error = dict(type=type(error).__name__, message=str(error))
        with np.load(root / "results.npz", allow_pickle=False) as saved_results:
            mask = saved_results["fit_mask"][0]
            predictions = saved_results["predicted_counts"].copy()
        if not np.array_equal(mask, packet.arrays["usable_mask"][0] & geometry):
            raise ValueError("saved fitting mask differs from immutable observation/geometry")
        prefix = f"task{ti}"
        arrays.update(
            {
                prefix + "_pixel_centers_m": packet.arrays["pixel_centers_m"],
                prefix + "_fit_mask": mask,
                prefix + "_sigma_counts": packet.arrays["sigma_counts"][0],
                prefix + "_observed_counts": packet.arrays["observed_counts"][0],
            }
        )
        for ai, arm in enumerate(request.fit_arms):
            upstream = item["arms"][arm]["record"]
            free = tuple(range(6 if arm == "joint_shapes" else 4))
            trace: dict[str, Any] = {}
            record: dict[str, Any]
            if upstream["estimated_physical"] is None or backend is None:
                record = dict(
                    status="fit_unavailable"
                    if upstream["estimated_physical"] is None
                    else "backend_unavailable",
                    error=backend_error,
                    metrics=None,
                    free_indices=list(free),
                    prediction_evaluation_count=0,
                )
            else:
                try:
                    q = encode_support(upstream["estimated_physical"], low, high)
                    exposure = float(packet.arrays["exposure_s"][0])
                    baseline = np.asarray(upstream["estimated_physical"], dtype=float)
                    forward = _saved_point_forward(backend, baseline, q, low, high, exposure)
                    record, trace = analyse_point(
                        forward,
                        q,
                        free,
                        packet.arrays["sigma_counts"][0],
                        mask,
                        packet.arrays["observed_counts"][0],
                        predictions[ai, 0],
                        config,
                    )
                except Exception as error:
                    record = dict(
                        status="numerical_failed",
                        error=dict(type=type(error).__name__, message=str(error)),
                        metrics=None,
                        free_indices=list(free),
                        prediction_evaluation_count=0,
                    )
            record.update(
                profile_id=upstream["source_profile_id"],
                observation_id=upstream["observation_id"],
                arm=arm,
                task_directory=str(root),
                source_fit_record=upstream,
                fit_pixel_count=int(mask.sum()),
                array_prefix=prefix + "_" + arm,
                evaluation_status=trace.get("evaluation_status", []),
                stencils=trace.get("stencils", [[], []]),
            )
            if record["status"] == "accepted" and not np.isclose(
                record["data_chi_square"], upstream["data_chi_square"], rtol=1e-10, atol=1e-8
            ):
                raise ValueError("base residual objective mismatch")
            ap = record["array_prefix"]
            p = mask.size
            arrays.update(
                {
                    ap + "_weighted_jacobians": trace.get(
                        "weighted_jacobians", np.full((2, p, len(free)), np.nan)
                    ),
                    ap + "_evaluation_coordinates": np.asarray(
                        trace.get("evaluation_coordinates", [])
                    ).reshape(-1, 6),
                    ap + "_evaluation_predicted_counts": np.asarray(
                        trace.get("evaluation_predicted_counts", [])
                    ).reshape(-1, p),
                }
            )
            rows.append(record)
    inputs.check_sources(sources)
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    np.savez(output / ARRAYS, **arrays)
    payload = _nullable(
        dict(
            schema_version="1.0.0",
            method=METHOD,
            study_id=config.study_id,
            config=config.model_dump(mode="json"),
            records=rows,
            source_bindings=sources,
            source_physical_group=comparison["source_physical_group"],
            source_split=comparison["source_split"],
            target_names=list(task.TARGET_NAMES),
            target_units=list(task.TARGET_UNITS),
            status_counts=dict(Counter(r["status"] for r in rows)),
            fast_prediction_evaluation_count=sum(r["prediction_evaluation_count"] for r in rows),
            new_cpu_propagation_count=0,
            new_optimizer_attempt_count=0,
            new_noise_draw_count=0,
            derivative_validation_policy="two_steps_on_saved_fast_model_not_CPU_derivative_validation",
            covariance_policy="not_computed_no_confidence_intervals_or_structural_identifiability_claim",
            truth_policy="no_truth_access_no_parameter_truth_scoring",
        )
    )
    _figures(output, payload)
    for lang in ("zh", "en"):
        (output / f"local-sensitivity.{lang}.md").write_text(
            _report(payload, lang == "zh"), encoding="utf-8"
        )
    inputs.check_sources(sources)
    payload["output_hashes"] = {p.name: file_sha256(p) for p in sorted(output.iterdir())}
    (output / MANIFEST).write_bytes(_canonical(payload) + b"\n")
    return output


def _figures(root: Path, payload: dict[str, Any]) -> None:
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    profiles = list(dict.fromkeys(r["profile_id"] for r in payload["records"]))
    with plt.rc_context({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False}):
        fig, axes = plt.subplots(len(profiles), 2, figsize=(13, 3 * len(profiles)), squeeze=False)
        for i, profile in enumerate(profiles):
            items = [r for r in payload["records"] if r["profile_id"] == profile]
            for row in items:
                if row["status"] != "accepted":
                    axes[i, 0].text(
                        0.05, 0.2, row["arm"] + ": " + row["status"], transform=axes[i, 0].transAxes
                    )
                    continue
                color = "#2563eb" if row["arm"] == "joint_shapes" else "#8b5cf6"
                sv = row["metrics"]["singular_values"]
                axes[i, 0].semilogy(
                    np.arange(1, len(sv) + 1), sv, "o-", color=color, label=row["arm"]
                )
                if row["arm"] == "joint_shapes":
                    ablation = row["fixed_shapes_same_point_ablation"]["singular_values"]
                    axes[i, 0].semilogy(
                        np.arange(1, len(ablation) + 1),
                        ablation,
                        ".--",
                        color="#64748b",
                        label="four free / SAME joint point",
                    )
                    axes[i, 1].bar(np.arange(6), row["metrics"]["weak_direction"], color=color)
                    axes[i, 1].set_xticks(np.arange(6), LABELS)
                    axes[i, 1].set_ylim(-1, 1)
                    axes[i, 1].axhline(0, color="#94a3b8", linewidth=0.7)
                    suffix = (
                        " / boundary-limited fit"
                        if row["source_fit_record"]["best_on_boundary"]
                        else ""
                    )
                    axes[i, 1].set_title(profile + suffix, loc="left")
            axes[i, 0].set_title(profile + " / support-scaled weighted SVD", loc="left")
            axes[i, 0].set_xlabel("Singular mode (strong to weak)")
            axes[i, 0].set_ylabel("Singular value / dimensionless")
            axes[i, 0].grid(alpha=0.15)
            axes[i, 1].set_ylabel("Weak direction coefficient in q")
            axes[i, 1].set_xlabel("Joint six-parameter linear direction; sign arbitrary")
        axes[0, 0].legend(fontsize=8)
        fig.suptitle("Local sensitivity from saved native bases", color="#142b49", fontsize=15)
        fig.tight_layout(rect=(0, 0.04, 1, 0.95))
        fig.text(
            0.02,
            0.01,
            "Log-bound coordinates for first four parameters; linear-bound coordinates for r,b. "
            "Local, conditional; no confidence intervals.",
            fontsize=9,
        )
        fig.savefig(root / "local-sensitivity-summary.png", dpi=150)
        plt.close(fig)
        fig, axes = plt.subplots(1, len(profiles), figsize=(5 * len(profiles), 5), squeeze=False)
        last = None
        for i, profile in enumerate(profiles):
            row = next(
                r
                for r in payload["records"]
                if r["profile_id"] == profile and r["arm"] == "joint_shapes"
            )
            ax = axes[0, i]
            if row["status"] == "accepted":
                last = ax.imshow(
                    np.asarray(row["metrics"]["column_cosines"], dtype=float),
                    vmin=-1,
                    vmax=1,
                    cmap="RdBu_r",
                )
                ax.set_xticks(np.arange(6), LABELS)
                ax.set_yticks(np.arange(6), LABELS)
            else:
                ax.text(0.1, 0.5, row["status"], transform=ax.transAxes)
            ax.set_title(profile, loc="left")
        if last is not None:
            fig.colorbar(
                last,
                ax=axes.ravel().tolist(),
                shrink=0.7,
                label="Derivative-column cosine (NOT parameter correlation)",
            )
        fig.suptitle("Spectral signature similarity / joint fits", color="#142b49", fontsize=15)
        fig.savefig(root / "derivative-column-cosines.png", dpi=150, bbox_inches="tight")
        plt.close(fig)


def _report(payload: dict[str, Any], chinese: bool) -> str:
    lines = [
        "# "
        + ("原生观测局部灵敏度报告" if chinese else "Native observation local sensitivity report"),
        "",
        (
            "只读保存基底；零 CPU、零优化、零新增噪声。未读取参数真值。"
            if chinese
            else "Saved-basis analysis: zero CPU, optimizer and noise draws; "
            "no parameter truth access."
        ),
        "",
        (
            "![局部奇异值与代表性弱方向](local-sensitivity-summary.png)"
            if chinese
            else "![Local SVD and representative weak directions](local-sensitivity-summary.png)"
        ),
        "",
        (
            "![导数列余弦](derivative-column-cosines.png)"
            if chinese
            else "![Derivative-column cosines](derivative-column-cosines.png)"
        ),
        "",
        (
            "| 仪器 | 方案 | 诊断状态 | 已有拟合状态 | 数值秩 | 条件数 | 最大步长差异 |"
            if chinese
            else "| Profile | Arm | Diagnostic status | Saved fit status | "
            "Rank | Condition | Max step change |"
        ),
        "|---|---|---|---|---:|---:|---:|",
    ]
    for row in payload["records"]:
        metrics = row["metrics"]
        rank = (
            "—"
            if metrics is None
            else str(metrics["numerical_rank"]) + "/" + str(len(row["free_indices"]))
        )
        condition = (
            "—"
            if metrics is None or metrics["condition_number"] is None
            else f"{metrics['condition_number']:.6g}"
        )
        change = (
            "—"
            if row.get("step_check") is None
            else f"{row['step_check']['maximum_relative_column_change']:.6g}"
        )
        lines.append(
            f"| {row['profile_id']} | {row['arm']} | {row['status']} | "
            f"{row['source_fit_record']['status']} | {rank} | {condition} | {change} |"
        )
    lines += [
        "",
        "## " + ("解释边界" if chinese else "Interpretation limits"),
        "",
        (
            "导数按保存 σ 加权；前四项使用归一化对数边界坐标，后两项使用线性边界坐标。"
            "条件数与弱方向依赖这些尺度。列余弦不是参数相关系数。边界处的线性方向不一定双向可行。"
            "同点四自由参数消融与已有固定方案（不同拟合点）分别报告。步长一致只检查快速模型，"
            "不构成 CPU 导数验证或置信区间。激发温度不是电子温度。"
            if chinese
            else "Derivatives use saved sigma. First four coordinates span declared log bounds; "
            "shapes span linear bounds. Condition numbers and weak directions depend on these "
            "scales. Column cosine is not parameter correlation. Boundary directions need not be "
            "feasible in both signs. The same-point four-free-parameter ablation is distinct from "
            "the saved fixed-shape fit at another point. Step agreement checks the fast-model "
            "difference only, not CPU derivatives or confidence intervals. "
            "Excitation temperature is not electron temperature."
        ),
        "",
        "## " + ("原始诊断与轨迹" if chinese else "Diagnostics and evaluation traces"),
        "",
        (
            "[清单、保留失败、梯度与来源哈希](local-sensitivity.manifest.json)"
            if chinese
            else "[Manifest, retained failures, gradients and hashes]"
            "(local-sensitivity.manifest.json)"
        ),
        "",
        (
            "[原生加权雅可比、边界坐标与预测轨迹](local-sensitivity.npz)"
            if chinese
            else "[Native Jacobians, support coordinates and prediction traces]"
            "(local-sensitivity.npz)"
        ),
        "",
    ]
    return "\n".join(lines)


def validate_saved_sensitivity(directory: str | Path) -> None:
    """Arithmetic/hash replay from saved evaluation traces, without any forward evaluations."""
    root = Path(directory).resolve()
    payload = _read(root / MANIFEST)
    if payload["method"] != METHOD:
        raise ValueError("unexpected local sensitivity method")
    inputs.check_sources(payload["source_bindings"])
    for name, digest in payload["output_hashes"].items():
        if Path(name).name != name or file_sha256(root / name) != digest:
            raise ValueError("local sensitivity output hash mismatch")
    config = SensitivityConfig.model_validate(payload["config"])
    records = payload["records"]
    if (
        dict(Counter(row["status"] for row in records)) != payload["status_counts"]
        or sum(row["prediction_evaluation_count"] for row in records)
        != payload["fast_prediction_evaluation_count"]
        or any(
            payload[key] != 0
            for key in (
                "new_cpu_propagation_count",
                "new_optimizer_attempt_count",
                "new_noise_draw_count",
            )
        )
    ):
        raise ValueError("saved status/evaluation totals mismatch")
    with np.load(root / ARRAYS, allow_pickle=False) as saved:
        for row in records:
            ap = row["array_prefix"]
            ti = ap.split("_")[0]
            mask, sigma = saved[ti + "_fit_mask"], saved[ti + "_sigma_counts"]
            jac = saved[ap + "_weighted_jacobians"]
            q = saved[ap + "_evaluation_coordinates"]
            predictions = saved[ap + "_evaluation_predicted_counts"]
            if (
                q.shape != (row["prediction_evaluation_count"], 6)
                or predictions.shape != (q.shape[0], mask.size)
                or len(row["evaluation_status"]) != q.shape[0]
                or not np.isfinite(q).all()
                or np.any((q < 0) | (q > 1))
            ):
                raise ValueError("saved evaluation coordinate/count mismatch")
            if not np.isnan(jac[:, ~mask]).all():
                raise ValueError("derivatives outside immutable mask must remain NaN")
            for index, status in enumerate(row["evaluation_status"]):
                if status == "computed":
                    if not np.isfinite(predictions[index, mask]).all():
                        raise ValueError("saved computed prediction is nonfinite")
                elif status != "failed" or not np.isnan(predictions[index]).all():
                    raise ValueError("saved failed prediction/status mismatch")
            for si, stencils in enumerate(row["stencils"]):
                for column, stencil in enumerate(stencils):
                    # Match construction layout/order, avoiding BLAS layout roundoff drift.
                    values = np.stack([predictions[index, mask] for index in stencil["indices"]])
                    replay = np.asarray(stencil["coefficients"]) @ values / sigma[mask]
                    if not np.array_equal(replay, jac[si, mask, column]):
                        raise ValueError("saved derivative stencil replay mismatch")
            if row["status"] in {"accepted", "step_unstable"} and (
                step_check(jac[:, mask], config.maximum_relative_column_change) != row["step_check"]
            ):
                raise ValueError("saved derivative step check mismatch")
            if row["status"] == "accepted":
                current = matrix_diagnostics(jac[1, mask], config.svd_relative_rank_tolerance)
                if current != row["metrics"]:
                    raise ValueError("saved SVD/projection diagnostic mismatch")
                free = row["free_indices"]
                if not np.array_equal(q[0], row["support_coordinates"]):
                    raise ValueError("saved baseline support coordinates mismatch")
                if (
                    feasible_interval(q[0, free], current["weak_direction"])
                    != row["weak_direction_bound_step_interval"]
                ):
                    raise ValueError("saved feasible weak-direction interval mismatch")
                if (
                    free == list(range(6))
                    and matrix_diagnostics(jac[1, mask, :4], config.svd_relative_rank_tolerance)
                    != row["fixed_shapes_same_point_ablation"]
                ):
                    raise ValueError("saved same-point fixed-shape ablation mismatch")
                residual = (predictions[0, mask] - saved[ti + "_observed_counts"][mask]) / sigma[
                    mask
                ]
                if (
                    float(residual @ residual) != row["data_chi_square"]
                    or not np.array_equal(
                        jac[1, mask].T @ residual, row["half_chi_square_gradient"]
                    )
                    or not np.isclose(
                        row["data_chi_square"],
                        row["source_fit_record"]["data_chi_square"],
                        rtol=1e-10,
                        atol=1e-8,
                    )
                ):
                    raise ValueError("saved residual/gradient/objective mismatch")
            elif row["metrics"] is not None:
                raise ValueError("failed/unstable derivative has success metrics")

"""Finite, non-optimized paths along frozen weak directions on native saved bases."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from numpy.typing import NDArray
from pydantic import Field, model_validator

from arspectwin.atomic import file_sha256
from arspectwin.identifiability import m1_observation_sensitivity as sensitivity
from arspectwin.infer import m1_observation_inputs as inputs
from arspectwin.infer import m1_observation_task as task
from arspectwin.infer.m1_native_forward import build_native_forward
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_simulation_job import _canonical

FloatArray = NDArray[np.float64]
MANIFEST = "weak-direction-paths.manifest.json"
ARRAYS = "weak-direction-paths.npz"
METHOD = "saved_native_basis_nonoptimized_finite_weak_direction_paths"


def _steps(values: Any) -> FloatArray:
    steps = np.asarray(values, dtype=float)
    if (
        steps.ndim != 1
        or not 3 <= steps.size <= 41
        or not np.isfinite(steps).all()
        or not np.all(np.diff(steps) > 0)
        or np.count_nonzero(steps == 0) != 1
        or steps[0] >= 0
        or steps[-1] <= 0
        or np.max(np.abs(steps)) > 1
    ):
        raise ValueError(
            "finite ordered unique steps, one zero, both signs, inside [-1,1] required"
        )
    return steps


class WeakPathConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    study_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
    sensitivity_directory: Path
    support_steps: tuple[float, ...]
    maximum_relative_linearity_error: float = Field(gt=0, lt=1)
    linear_norm_floor: float = Field(gt=0)
    display_support_step: float

    @model_validator(mode="after")
    def declared_protocol(self) -> WeakPathConfig:
        steps = _steps(self.support_steps)
        if self.display_support_step >= 0 or self.display_support_step not in steps:
            raise ValueError("negative display step must be one of the declared steps")
        return self


def candidate_coordinates(
    baseline_coordinates: Any, free_indices: tuple[int, ...], weak_direction: Any, steps: Any
) -> FloatArray:
    q = sensitivity._coordinate(baseline_coordinates)
    v = np.asarray(weak_direction, dtype=float)
    if (
        not free_indices
        or len(set(free_indices)) != len(free_indices)
        or any(axis not in range(6) for axis in free_indices)
        or v.shape != (len(free_indices),)
        or not np.isfinite(v).all()
        or not np.isclose(np.linalg.norm(v), 1, rtol=0, atol=1e-10)
    ):
        raise ValueError("aligned free indices and finite unit weak direction required")
    full_direction = np.zeros(6)
    full_direction[list(free_indices)] = v
    # Deliberately retain out-of-support candidates rather than clipping them.
    return q + _steps(steps)[:, None] * full_direction


def _metrics(
    predicted: FloatArray,
    baseline: FloatArray,
    observed: FloatArray,
    sigma: FloatArray,
    mask: NDArray[np.bool_],
    tangent: FloatArray,
    step: float,
    limit: float,
    floor: float,
) -> tuple[dict[str, Any], FloatArray, FloatArray]:
    delta = (predicted[mask] - baseline[mask]) / sigma[mask]
    linear = step * tangent[mask]
    residual = (predicted[mask] - observed[mask]) / sigma[mask]
    base_residual = (baseline[mask] - observed[mask]) / sigma[mask]
    linear_residual = base_residual + linear
    base_chi = float(base_residual @ base_residual)
    norm, linear_norm = float(np.linalg.norm(delta)), float(np.linalg.norm(linear))
    error = float(np.linalg.norm(delta - linear))
    relative = error / linear_norm if linear_norm > floor and step != 0 else None
    metric = dict(
        weighted_prediction_change_l2=norm,
        weighted_prediction_change_rms=norm / np.sqrt(int(mask.sum())),
        linear_prediction_change_l2=linear_norm,
        weighted_linearity_error_l2=error,
        relative_linearity_error=relative,
        linearity_status=(
            "not_assessed"
            if relative is None
            else "within_declared_limit"
            if relative <= limit
            else "outside_declared_limit"
        ),
        data_chi_square=float(residual @ residual),
        data_chi_square_change=float(residual @ residual) - base_chi,
        linear_residual_chi_square_change=float(linear_residual @ linear_residual) - base_chi,
    )
    if any(
        not np.isfinite(value)
        for key, value in metric.items()
        if key != "linearity_status" and value is not None
    ):
        raise ValueError("nonfinite finite-path metric")
    return metric, delta, linear


def _empty_arrays(count: int, pixels: int) -> dict[str, FloatArray]:
    return dict(
        candidate_coordinates=np.full((count, 6), np.nan),
        predicted_counts=np.full((count, pixels), np.nan),
        weighted_changes=np.full((count, pixels), np.nan),
        linear_weighted_changes=np.full((count, pixels), np.nan),
        weighted_tangent=np.full(pixels, np.nan),
    )


def unavailable_path(
    steps: Any, pixels: int, reason: str, *, status: str = "sensitivity_unavailable"
) -> tuple[dict[str, Any], dict[str, FloatArray]]:
    declared = _steps(steps)
    return (
        dict(
            status="unavailable",
            prediction_evaluation_count=0,
            points=[
                dict(
                    support_step=float(t),
                    status=status,
                    metrics=None,
                    error=dict(type="UnavailablePath", message=reason),
                    violated_indices=[],
                )
                for t in declared
            ],
        ),
        _empty_arrays(declared.size, pixels),
    )


def evaluate_weak_path(
    forward: Callable[[FloatArray], FloatArray],
    baseline_coordinates: Any,
    free_indices: tuple[int, ...],
    weak_direction: Any,
    weighted_jacobian: Any,
    baseline_counts: Any,
    observed_counts: Any,
    sigma_counts: Any,
    fit_mask: Any,
    steps: Any,
    maximum_relative_linearity_error: float,
    linear_norm_floor: float,
) -> tuple[dict[str, Any], dict[str, FloatArray]]:
    candidates = candidate_coordinates(baseline_coordinates, free_indices, weak_direction, steps)
    declared = _steps(steps)
    base, observed, sigma = (
        np.asarray(baseline_counts, dtype=float),
        np.asarray(observed_counts, dtype=float),
        np.asarray(sigma_counts, dtype=float),
    )
    mask = np.asarray(fit_mask)
    if (
        sigma.ndim != 1
        or mask.shape != sigma.shape
        or mask.dtype != np.bool_
        or not mask.any()
        or not np.isfinite(sigma[mask]).all()
        or np.any(sigma[mask] <= 0)
    ):
        raise ValueError("native mask and positive finite active sigma required")
    j = np.asarray(weighted_jacobian, dtype=float)
    if (
        base.shape != sigma.shape
        or observed.shape != sigma.shape
        or not np.isfinite(base[mask]).all()
        or not np.isfinite(observed[mask]).all()
        or j.shape != (sigma.size, len(free_indices))
        or not np.isfinite(j[mask]).all()
        or not 0 < maximum_relative_linearity_error < 1
        or not np.isfinite(linear_norm_floor)
        or linear_norm_floor <= 0
    ):
        raise ValueError("finite aligned baseline, observation, Jacobian and protocol required")
    arrays = _empty_arrays(declared.size, sigma.size)
    arrays["candidate_coordinates"] = candidates
    arrays["weighted_tangent"][mask] = j[mask] @ np.asarray(weak_direction)
    points: list[dict[str, Any]] = []
    evaluations = 0
    for index, step in enumerate(declared):
        point = candidates[index]
        violated = np.flatnonzero((point < 0) | (point > 1)).tolist()
        row: dict[str, Any] = dict(
            support_step=float(step),
            status="infeasible" if violated else "numerical_failed",
            metrics=None,
            error=None,
            violated_indices=violated,
        )
        if not violated:
            try:
                if step == 0:
                    predicted = base.copy()
                else:
                    evaluations += 1
                    predicted = np.asarray(forward(point), dtype=float)
                if predicted.shape != sigma.shape or not np.isfinite(predicted[mask]).all():
                    raise ValueError("finite aligned active trial prediction required")
                metric, delta, linear = _metrics(
                    predicted,
                    base,
                    observed,
                    sigma,
                    mask,
                    arrays["weighted_tangent"],
                    float(step),
                    maximum_relative_linearity_error,
                    linear_norm_floor,
                )
                arrays["predicted_counts"][index] = predicted
                arrays["weighted_changes"][index, mask] = delta
                arrays["linear_weighted_changes"][index, mask] = linear
                row.update(status="baseline_reused" if step == 0 else "computed", metrics=metric)
            except Exception as error:
                row["error"] = dict(type=type(error).__name__, message=str(error))
        points.append(row)
    return (
        dict(
            status="completed_with_failures"
            if any(r["status"] == "numerical_failed" for r in points)
            else "completed",
            points=points,
            fit_pixel_count=int(mask.sum()),
            prediction_evaluation_count=evaluations,
        ),
        arrays,
    )


def _sources(
    config_path: Path, config: WeakPathConfig
) -> tuple[Path, dict[str, Any], list[dict[str, Any]]]:
    source = (config_path.parent / config.sensitivity_directory).resolve()
    manifest = source / sensitivity.MANIFEST
    payload = sensitivity._read(manifest)
    if payload.get("method") != sensitivity.METHOD:
        raise ValueError("frozen local-sensitivity report required")
    bindings = list(payload["source_bindings"])
    additions = [(manifest, "saved_sensitivity_manifest")]
    expected = {
        sensitivity.ARRAYS,
        "local-sensitivity.zh.md",
        "local-sensitivity.en.md",
        "local-sensitivity-summary.png",
        "derivative-column-cosines.png",
    }
    if set(payload["output_hashes"]) != expected:
        raise ValueError("unexpected frozen sensitivity output inventory")
    for name, digest in payload["output_hashes"].items():
        if file_sha256(source / name) != digest:
            raise ValueError("frozen sensitivity output hash mismatch")
        additions.append((source / name, "saved_sensitivity_output"))
    project = Path(__file__).resolve().parents[3]
    additions.extend(
        [
            (config_path, "weak_path_config"),
            (Path(__file__).resolve(), "weak_path_implementation"),
            (project / "workflows/report_weak_direction_paths.py", "weak_path_workflow"),
            (project / "tests/test_m1_weak_direction_paths.py", "weak_path_numerical_tests"),
        ]
    )
    bindings.extend(
        dict(path=str(path), sha256=file_sha256(path), role=role) for path, role in additions
    )
    inputs.check_sources(bindings)
    return source, payload, bindings


def run_saved_weak_paths(config_path: str | Path, directory: str | Path) -> Path:
    path, output = Path(config_path).resolve(), Path(directory).absolute()
    config = WeakPathConfig.model_validate(yaml.safe_load(path.read_bytes()))
    source, upstream, bindings = _sources(path, config)
    sensitivity._protect_output(output, source, bindings)
    records: list[dict[str, Any]] = []
    arrays: dict[str, Any] = {"support_steps": np.asarray(config.support_steps)}
    contexts: dict[str, tuple[Any, Any, Any, Any, Any, Any]] = {}
    with np.load(source / sensitivity.ARRAYS, allow_pickle=False) as saved:
        for original in upstream["records"]:
            prefix = original["array_prefix"]
            instrument_prefix = prefix.split("_")[0]
            mask, sigma, observed = (
                saved[instrument_prefix + "_fit_mask"],
                saved[instrument_prefix + "_sigma_counts"],
                saved[instrument_prefix + "_observed_counts"],
            )
            p = mask.size
            backend = None
            error_message = None
            root = Path(original["task_directory"])
            try:
                if original["status"] != "accepted" or original["metrics"] is None:
                    raise ValueError("upstream sensitivity unavailable or unstable")
                if str(root) not in contexts:
                    task.inspect_observation_task(root)
                    spec = sensitivity._read(root / task.SPEC)
                    request = task.ObservationTaskRequest.model_validate(spec["request"])
                    admission = sensitivity._read(root / task.ADMISSION)
                    if admission["status"] != "admitted":
                        raise ValueError("saved native backend not admitted")
                    packet = inputs.load_observation_packet(root)
                    low, high = (
                        np.asarray(request.lower_parameters_SI),
                        np.asarray(request.upper_parameters_SI),
                    )
                    with np.load(root / "continuum-basis.npz", allow_pickle=False) as corners:
                        native = build_native_forward(
                            task._load_instrument(request.instrument_config),
                            spec["physical_bindings"],
                            low,
                            high,
                            corners_counts_s=corners["corner_unit_rate_counts_s"],
                        )
                    if native.new_cpu_corner_evaluation_count != 0:
                        raise AssertionError("finite paths unexpectedly constructed CPU basis")
                    contexts[str(root)] = (native, low, high, packet, request, spec)
                backend, low, high, packet, request, spec = contexts[str(root)]
                for field, current in (
                    ("sigma_counts", sigma),
                    ("observed_counts", observed),
                    ("fit_mask", mask),
                ):
                    expected = (
                        packet.arrays[field][0]
                        if field != "fit_mask"
                        else packet.arrays["usable_mask"][0]
                        & task._geometry(
                            request, packet, task._load_instrument(request.instrument_config)
                        )
                    )
                    if not np.array_equal(current, expected, equal_nan=True):
                        raise ValueError("frozen native observation/weight/mask identity mismatch")
                q = np.asarray(original["support_coordinates"])
                baseline_SI = np.asarray(original["source_fit_record"]["estimated_physical"])
                if not np.array_equal(q, sensitivity.encode_support(baseline_SI, low, high)):
                    raise ValueError("frozen baseline support coordinates mismatch")
                v = np.asarray(original["metrics"]["weak_direction"])
                free = tuple(original["free_indices"])
                j = saved[prefix + "_weighted_jacobians"][1]
                baseline = saved[prefix + "_evaluation_predicted_counts"][0]
                if not np.isclose(
                    np.linalg.norm(j[mask] @ v),
                    original["metrics"]["singular_values"][-1],
                    rtol=1e-10,
                    atol=1e-12,
                ):
                    raise ValueError("saved weakest singular direction and native tangent mismatch")
                candidates = candidate_coordinates(q, free, v, config.support_steps)
                physical_candidates = np.full((len(config.support_steps), 6), np.nan)
                for index, point in enumerate(candidates):
                    if np.all((point >= 0) & (point <= 1)):
                        physical_candidates[index] = (
                            baseline_SI
                            if config.support_steps[index] == 0
                            else sensitivity.decode_support(point, low, high)
                        )
                forward = sensitivity._saved_point_forward(
                    backend, baseline_SI, q, low, high, float(packet.arrays["exposure_s"][0])
                )
                record, data = evaluate_weak_path(
                    forward,
                    q,
                    free,
                    v,
                    j,
                    baseline,
                    observed,
                    sigma,
                    mask,
                    config.support_steps,
                    config.maximum_relative_linearity_error,
                    config.linear_norm_floor,
                )
                data["candidate_parameters_SI"] = physical_candidates
                data["baseline_counts"] = baseline
                data["weighted_jacobian"] = j
                data["baseline_coordinates"] = q
                data["weak_direction"] = v
                data["lower_parameters_SI"], data["upper_parameters_SI"] = low, high
                arrays[instrument_prefix + "_pixel_edges_m"] = packet.arrays["pixel_edges_m"]
            except Exception as error:
                error_message = str(error)
                record, data = unavailable_path(
                    config.support_steps,
                    p,
                    error_message,
                    status="sensitivity_unavailable"
                    if original["status"] != "accepted"
                    else "backend_or_input_unavailable",
                )
                data["candidate_parameters_SI"] = np.full((len(config.support_steps), 6), np.nan)
            record.update(
                profile_id=original["profile_id"],
                arm=original["arm"],
                array_prefix=prefix,
                source_sensitivity_record=original,
                upstream_error=error_message,
                task_directory=str(root),
            )
            records.append(record)
            arrays.update({prefix + "_" + name: value for name, value in data.items()})
            for field, value in (
                ("fit_mask", mask),
                ("sigma_counts", sigma),
                ("observed_counts", observed),
                ("pixel_centers_m", saved[instrument_prefix + "_pixel_centers_m"]),
            ):
                arrays[instrument_prefix + "_" + field] = value
    inputs.check_sources(bindings)
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    np.savez(output / ARRAYS, **arrays)
    payload = sensitivity._nullable(
        dict(
            schema_version="1.0.0",
            method=METHOD,
            study_id=config.study_id,
            config=config.model_dump(mode="json"),
            records=records,
            source_bindings=bindings,
            source_physical_group=upstream["source_physical_group"],
            source_split=upstream["source_split"],
            target_names=upstream["target_names"],
            target_units=upstream["target_units"],
            status_counts=dict(
                Counter(point["status"] for row in records for point in row["points"])
            ),
            fast_prediction_evaluation_count=sum(
                row["prediction_evaluation_count"] for row in records
            ),
            baseline_policy="reuse_saved_sensitivity_predictions_zero_baseline_evaluations",
            path_policy="straight_support_coordinate_ray_no_clipping_no_reoptimization_no_profile_likelihood",
            approximation_policy="saved_fast_basis_not_new_CPU_finite_path_validation",
            truth_policy="no_parameter_truth_access_or_scoring",
            new_cpu_propagation_count=0,
            new_optimizer_attempt_count=0,
            new_noise_draw_count=0,
        )
    )
    _figures(output, payload, arrays)
    for lang in ("zh", "en"):
        (output / f"weak-direction-paths.{lang}.md").write_text(
            _report(payload, lang == "zh"), encoding="utf-8"
        )
    inputs.check_sources(bindings)
    payload["output_hashes"] = {item.name: file_sha256(item) for item in sorted(output.iterdir())}
    (output / MANIFEST).write_bytes(_canonical(payload) + b"\n")
    return output


def _figures(root: Path, payload: dict[str, Any], arrays: dict[str, Any]) -> None:
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    profiles = list(dict.fromkeys(row["profile_id"] for row in payload["records"]))
    colors = dict(joint_shapes="#2563eb", fixed_shapes="#8b5cf6")
    limit_percent = 100 * payload["config"]["maximum_relative_linearity_error"]
    with plt.rc_context({"font.size": 10, "axes.spines.right": False, "axes.spines.top": False}):
        fig, axes = plt.subplots(len(profiles), 2, figsize=(13, 3.1 * len(profiles)), squeeze=False)
        objective_fig, objective_axes = plt.subplots(
            len(profiles), 2, figsize=(13, 3.1 * len(profiles)), squeeze=False
        )
        for index, profile in enumerate(profiles):
            rows = [row for row in payload["records"] if row["profile_id"] == profile]
            for row in rows:
                color = colors[row["arm"]]
                points = [r for r in row["points"] if r["metrics"] is not None]
                t = [r["support_step"] for r in points]
                metric = [r["metrics"] for r in points]
                axes[index, 0].plot(
                    t,
                    [m["weighted_prediction_change_l2"] for m in metric],
                    "o-",
                    color=color,
                    label=row["arm"] + " actual",
                )
                axes[index, 0].plot(
                    t,
                    [m["linear_prediction_change_l2"] for m in metric],
                    "--",
                    color=color,
                    label=row["arm"] + " linear",
                )
                nonzero = [
                    r for r in points if r["metrics"]["relative_linearity_error"] is not None
                ]
                axes[index, 1].plot(
                    [r["support_step"] for r in nonzero],
                    [100 * r["metrics"]["relative_linearity_error"] for r in nonzero],
                    "o-",
                    color=color,
                    label=row["arm"],
                )
                objective_axes[index, 0].plot(
                    t,
                    [m["data_chi_square_change"] for m in metric],
                    "o-",
                    color=color,
                    label=row["arm"] + " actual",
                )
                objective_axes[index, 0].plot(
                    t,
                    [m["linear_residual_chi_square_change"] for m in metric],
                    "--",
                    color=color,
                    label=row["arm"] + " linear residual",
                )
                if row["arm"] == "joint_shapes":
                    invalid = [
                        r["support_step"] for r in row["points"] if r["status"] == "infeasible"
                    ]
                    for axis in axes[index]:
                        axis.scatter(
                            invalid,
                            np.zeros(len(invalid)),
                            marker="x",
                            color="#b45309",
                            label="joint infeasible" if invalid else None,
                            zorder=5,
                        )
                    display = payload["config"]["display_support_step"]
                    selected = next(r for r in row["points"] if r["support_step"] == display)
                    spectral = objective_axes[index, 1]
                    if selected["metrics"] is not None:
                        ap, ti = row["array_prefix"], row["array_prefix"].split("_")[0]
                        di = payload["config"]["support_steps"].index(display)
                        edges_nm = arrays[ti + "_pixel_edges_m"] * 1e9
                        spectral.stairs(
                            arrays[ap + "_weighted_changes"][di],
                            edges_nm,
                            color=color,
                            label="actual native change",
                        )
                        spectral.stairs(
                            arrays[ap + "_linear_weighted_changes"][di],
                            edges_nm,
                            color="#64748b",
                            linestyle="--",
                            label="linear prediction",
                        )
                        spectral.set_xlim(650, 950)
                    else:
                        spectral.text(0.05, 0.5, selected["status"], transform=spectral.transAxes)
                    spectral.set_title(f"{profile} / joint t={display:g}", loc="left")
            for axis in axes[index]:
                axis.set_xlabel("Signed step t in declared support coordinates")
                axis.grid(alpha=0.15)
                axis.axvline(0, color="#94a3b8", linewidth=0.8)
            axes[index, 0].set_title(profile + " / spectral displacement", loc="left")
            axes[index, 0].set_ylabel("Weighted native change, L2")
            axes[index, 1].set_title(profile + " / linearity error", loc="left")
            axes[index, 1].set_ylabel("Error / linear change, %")
            axes[index, 1].axhline(
                100 * payload["config"]["maximum_relative_linearity_error"],
                color="#b45309",
                linestyle=":",
                label=f"declared {limit_percent:g}% limit",
            )
            objective_axes[index, 0].set_title(profile + " / objective displacement", loc="left")
            objective_axes[index, 0].set_xlabel("Signed support step t")
            objective_axes[index, 0].set_ylabel("Data chi-square change")
            objective_axes[index, 0].grid(alpha=0.15)
            objective_axes[index, 1].set_xlabel("Air wavelength / nm (native bins)")
            objective_axes[index, 1].set_ylabel("Prediction change / saved sigma")
            objective_axes[index, 1].grid(alpha=0.15)
        axes[0, 0].legend(fontsize=8)
        axes[0, 1].legend(fontsize=8)
        objective_axes[0, 0].legend(fontsize=8)
        objective_axes[0, 1].legend(fontsize=8)
        for current, title, name in (
            (fig, "Finite weak-direction paths / no reoptimization", "weak-path-linearity.png"),
            (
                objective_fig,
                "Finite objectives and native spectral changes",
                "weak-path-native-changes.png",
            ),
        ):
            current.suptitle(title, color="#142b49", fontsize=15)
            current.tight_layout(rect=(0, 0.025, 1, 0.96))
            current.text(
                0.02,
                0.008,
                "Saved fast bases; fixed weights and bounds. "
                "Discrete straight paths, not confidence intervals.",
                fontsize=9,
            )
            current.savefig(root / name, dpi=150)
            plt.close(current)


def _report(payload: dict[str, Any], chinese: bool) -> str:
    lines = [
        "# " + ("弱方向有限扰动报告" if chinese else "Finite weak-direction path report"),
        "",
        (
            "固定直线路径，不重新优化；零新增完整 CPU 正演与噪声，基准预测直接复用。"
            if chinese
            else "Fixed straight paths, no reoptimization; zero new full-CPU propagation "
            "or noise draws. Baseline predictions reused."
        ),
        "",
        "![Finite linearity](weak-path-linearity.png)",
        "",
        "![Objectives and native changes](weak-path-native-changes.png)",
        "",
        (
            "| 仪器 | 方案 | 步长 t | 状态 | 加权变化 L2 | 线性误差比例 | Δχ² | 线性残差 Δχ² |"
            if chinese
            else "| Profile | Arm | Step t | Status | Weighted L2 | Relative error | "
            "Delta chi-square | Linear-residual delta |"
        ),
        "|---|---|---:|---|---:|---:|---:|---:|",
    ]
    for row in payload["records"]:
        for point in row["points"]:
            metric = point["metrics"]
            values = (
                ["—"] * 4
                if metric is None
                else [
                    f"{metric[key]:.7g}" if metric[key] is not None else "—"
                    for key in (
                        "weighted_prediction_change_l2",
                        "relative_linearity_error",
                        "data_chi_square_change",
                        "linear_residual_chi_square_change",
                    )
                ]
            )
            lines.append(
                f"| {row['profile_id']} | {row['arm']} | {point['support_step']:g} | "
                f"{point['status']} | " + " | ".join(values) + " |"
            )
    lines += [
        "",
        (
            "可行点与失败槽均保留。5% 为声明的线性近似误差规则，不是精度或统计阈值。"
            "只检查保存快速模型，不构成 CPU 有限路径验证。激发温度不是电子温度。"
            if chinese
            else "All feasible, infeasible and failed slots survive. The declared 5% rule "
            "assesses linear approximation, not accuracy or statistical significance. "
            "Saved fast model only, not CPU finite-path validation. "
            "Excitation temperature is not electron temperature."
        ),
        "",
        "[Manifest and sources](weak-direction-paths.manifest.json)",
        "",
        "[Native path arrays](weak-direction-paths.npz)",
        "",
    ]
    return "\n".join(lines)


def validate_saved_weak_paths(directory: str | Path) -> None:
    """Replay coordinates and arithmetic without building a backend or predicting spectra."""
    root = Path(directory).resolve()
    payload = sensitivity._read(root / MANIFEST)
    if payload["method"] != METHOD:
        raise ValueError("unexpected weak-path method")
    inputs.check_sources(payload["source_bindings"])
    for name, digest in payload["output_hashes"].items():
        if Path(name).name != name or file_sha256(root / name) != digest:
            raise ValueError("weak-path output identity mismatch")
    config = WeakPathConfig.model_validate(payload["config"])
    statuses = Counter(point["status"] for row in payload["records"] for point in row["points"])
    if (
        dict(statuses) != payload["status_counts"]
        or sum(row["prediction_evaluation_count"] for row in payload["records"])
        != payload["fast_prediction_evaluation_count"]
    ):
        raise ValueError("weak-path status/evaluation totals mismatch")
    if any(
        payload[key] != 0
        for key in (
            "new_cpu_propagation_count",
            "new_optimizer_attempt_count",
            "new_noise_draw_count",
        )
    ):
        raise ValueError("weak-path no-propagation policy mismatch")
    with np.load(root / ARRAYS, allow_pickle=False) as saved:
        if not np.array_equal(saved["support_steps"], config.support_steps):
            raise ValueError("declared path steps mismatch")
        for row in payload["records"]:
            ap, ti = row["array_prefix"], row["array_prefix"].split("_")[0]
            predicted, candidates = (
                saved[ap + "_predicted_counts"],
                saved[ap + "_candidate_coordinates"],
            )
            mask, sigma, observed = (
                saved[ti + "_fit_mask"],
                saved[ti + "_sigma_counts"],
                saved[ti + "_observed_counts"],
            )
            original = row["source_sensitivity_record"]
            if len(row["points"]) != len(config.support_steps) or predicted.shape != (
                len(config.support_steps),
                mask.size,
            ):
                raise ValueError("weak-path point inventory mismatch")
            if row["status"] == "unavailable":
                if not np.isnan(predicted).all() or any(
                    p["metrics"] is not None for p in row["points"]
                ):
                    raise ValueError("unavailable path acquired computed metrics")
                continue
            q, v, free = (
                saved[ap + "_baseline_coordinates"],
                saved[ap + "_weak_direction"],
                tuple(original["free_indices"]),
            )
            if not np.array_equal(q, original["support_coordinates"]) or not np.array_equal(
                v, original["metrics"]["weak_direction"]
            ):
                raise ValueError("weak-path frozen coordinate/direction identity mismatch")
            if not np.array_equal(
                candidates, candidate_coordinates(q, free, v, config.support_steps)
            ):
                raise ValueError("weak-path candidate coordinate mismatch")
            j = saved[ap + "_weighted_jacobian"]
            tangent = saved[ap + "_weighted_tangent"]
            if not np.array_equal(tangent[mask], j[mask] @ v):
                raise ValueError("weak-path saved tangent mismatch")
            if row["prediction_evaluation_count"] != sum(
                point["status"] in {"computed", "numerical_failed"} for point in row["points"]
            ):
                raise ValueError("weak-path attempted prediction count mismatch")
            for index, point in enumerate(row["points"]):
                t = config.support_steps[index]
                invalid = np.flatnonzero((candidates[index] < 0) | (candidates[index] > 1)).tolist()
                if point["support_step"] != t or point["violated_indices"] != invalid:
                    raise ValueError("weak-path step/bound violation mismatch")
                if invalid:
                    if point["status"] != "infeasible" or point["metrics"] is not None:
                        raise ValueError("infeasible path point acquired success metrics")
                elif point["status"] in {"computed", "baseline_reused"}:
                    if point["status"] != ("baseline_reused" if t == 0 else "computed"):
                        raise ValueError("weak-path baseline policy mismatch")
                    baseline = saved[ap + "_baseline_counts"]
                    if t == 0 and not np.array_equal(predicted[index], baseline, equal_nan=True):
                        raise ValueError("weak-path baseline prediction mismatch")
                    metric, delta, linear = _metrics(
                        predicted[index],
                        baseline,
                        observed,
                        sigma,
                        mask,
                        tangent,
                        t,
                        config.maximum_relative_linearity_error,
                        config.linear_norm_floor,
                    )
                    if sensitivity._nullable(metric) != point["metrics"]:
                        raise ValueError("weak-path numerical metrics mismatch")
                    if t == 0 and not np.isclose(
                        metric["data_chi_square"],
                        original["data_chi_square"],
                        rtol=1e-10,
                        atol=1e-8,
                    ):
                        raise ValueError("weak-path frozen baseline objective mismatch")
                    if not np.array_equal(
                        saved[ap + "_weighted_changes"][index, mask], delta
                    ) or not (
                        np.array_equal(saved[ap + "_linear_weighted_changes"][index, mask], linear)
                    ):
                        raise ValueError("weak-path native change arrays mismatch")
                elif point["status"] != "numerical_failed" or point["metrics"] is not None:
                    raise ValueError("weak-path failure status mismatch")
                if point["metrics"] is None and not np.isnan(predicted[index]).all():
                    raise ValueError("unevaluated/failed path slot must remain NaN")
                for field in ("weighted_changes", "linear_weighted_changes"):
                    if not np.isnan(saved[ap + "_" + field][index, ~mask]).all():
                        raise ValueError("unselected derivative-change slots must remain NaN")
                low, high = saved[ap + "_lower_parameters_SI"], saved[ap + "_upper_parameters_SI"]
                physical = saved[ap + "_candidate_parameters_SI"][index]
                if invalid:
                    if not np.isnan(physical).all():
                        raise ValueError("infeasible path must not be decoded into SI parameters")
                elif t == 0 and not np.array_equal(
                    physical, original["source_fit_record"]["estimated_physical"]
                ):
                    raise ValueError("weak-path baseline SI parameters mismatch")
                elif t != 0 and not np.array_equal(
                    physical, sensitivity.decode_support(candidates[index], low, high)
                ):
                    raise ValueError("weak-path SI parameter decode mismatch")

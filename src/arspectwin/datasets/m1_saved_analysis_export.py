"""Lossless saved native-fit export; arithmetic only, no model or optimizer calls."""

from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from itertools import chain
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field

from arspectwin.atomic import file_sha256
from arspectwin.identifiability import m1_analysis_pipeline as flow
from arspectwin.identifiability import m1_analysis_queue as queue
from arspectwin.identifiability import m1_weak_direction_paths as paths
from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_simulation_job import _canonical, _now

METHOD = "saved_group_native_fit_parameter_residual_and_path_export"
MANIFEST = "saved-analysis-export.manifest.json"
STATE = "saved-analysis-export.state.json"
ARRAYS = "native-residuals.npz"
TARGET_NAMES = (
    "excitation_temperature_K",
    "total_upper_column_density_m2",
    "intrinsic_gaussian_sigma_m",
    "source_background_amplitude_W_m2_sr_m",
    "response_tilt_fraction",
    "background_slope_fraction",
)
TARGET_UNITS = ("K", "m^-2", "m", "W m^-2 sr^-1 m^-1", "1", "1")
RESIDUAL_RTOL = 1e-10
RESIDUAL_ATOL = 1e-9
COMPARISON_POLICY = "native_per_group_fixed_weights_no_pooled_accuracy_or_instrument_ranking"
ZERO_COUNTS = dict(
    new_cpu_propagation_count=0,
    new_optimizer_attempt_count=0,
    new_noise_draw_count=0,
    analysis_prediction_evaluation_count=0,
)


class SavedExportConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    study_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
    queue_directory: Path
    expected_group_count: int = Field(gt=0, strict=True)
    expected_fit_slot_count: int = Field(gt=0, strict=True)
    split_policy: Literal["validation_only"]
    weight_policy: Literal["preserve_native_saved_sigma"]
    failure_policy: Literal["preserve_all_registered_slots"]


def _pin(path: Path, role: str) -> dict[str, str]:
    return dict(path=str(flow._resolve(path)), role=role, sha256=file_sha256(path))


def prepare_saved_export(config_path: str | Path) -> dict[str, Any]:
    origin = flow._resolve(Path(config_path).absolute())
    config = SavedExportConfig.model_validate(yaml.safe_load(origin.read_bytes()))
    root = flow._resolve(origin.parent / config.queue_directory)
    state = queue.verify_analysis_queue(root)  # hashes/metadata, never scientific replay
    if len(state["groups"]) != config.expected_group_count or len(state["slots"]) != (
        config.expected_fit_slot_count
    ):
        raise ValueError("registered group/slot count differs from declared export inventory")
    if state["status"] not in {"completed", "completed_with_failures"}:
        raise ValueError("finished saved queue required")
    project = Path(__file__).resolve().parents[3]
    bindings = list(flow._read(root / queue.MANIFEST)["source_bindings"])
    bindings.extend(
        _pin(root / name, "saved_queue")
        for name in (queue.STATE, queue.MANIFEST, "analysis-queue.plan.json")
    )
    bindings.extend(
        _pin(p, "saved_export_implementation")
        for p in (
            origin,
            Path(__file__),
            project / "workflows/export_saved_analysis.py",
            project / "tests/test_m1_saved_analysis_export.py",
        )
    )
    groups = []
    for g in state["groups"]:
        if g["source_split"] != "validation":
            raise ValueError("validation-only export must not merge train/test groups")
        if g["mode"] != "saved_paths" or g["status"] not in {"reused", "completed"}:
            raise ValueError("saved path inventory required; unavailable groups cannot be dropped")
        source = flow._resolve(Path(g["source_directory"]))
        manifest, bound = queue._saved_paths(source)
        if (manifest["source_physical_group"], manifest["source_split"]) != (
            g["source_physical_group"],
            g["source_split"],
        ):
            raise ValueError("saved path group/split identity mismatch")
        if (
            tuple(manifest["target_names"]) != TARGET_NAMES
            or tuple(manifest["target_units"]) != TARGET_UNITS
        ):
            raise ValueError("exact declared six-parameter SI schema required")
        registered = [s for s in state["slots"] if s["group_alias"] == g["alias"]]
        if [(r["profile_id"], r["arm"]) for r in manifest["records"]] != [
            (s["profile_id"], s["arm"]) for s in registered
        ]:
            raise ValueError("registered/saved fit inventory mismatch")
        bound_paths = {r["path"]: r["sha256"] for r in bound}
        for record, slot in zip(manifest["records"], registered, strict=True):
            fit = record["source_sensitivity_record"]["source_fit_record"]
            if fit["status"] != slot["fit_status"] or len(record["points"]) != slot["point_count"]:
                raise ValueError("registered/saved fit status or point inventory mismatch")
            task_root = flow._resolve(Path(record["task_directory"]))
            for name in ("observations.npz", "task.inputs.manifest.json"):
                p = task_root / name
                if bound_paths.get(str(p)) != file_sha256(p):
                    raise ValueError("task observation/protocol must already be source-bound")
        bindings.extend(bound)
        groups.append(dict(**g, path_manifest=manifest))
    if len({g["source_physical_group"] for g in groups}) != len(groups):
        raise ValueError("duplicate physical groups are not independent export groups")
    return dict(
        method=METHOD,
        config=config.model_dump(mode="json"),
        queue_directory=str(root),
        groups=groups,
        source_bindings=flow._bindings(bindings),
        protected_directories=[
            str(root),
            *(g["source_directory"] for g in groups),
            *(r["task_directory"] for g in groups for r in g["path_manifest"]["records"]),
            *(str(project / p) for p in ("src", "tests", "workflows", "configs", "data")),
        ],
    )


def _finite(value: Any) -> float | None:
    if value is None:
        return None
    number = float(value)
    return number if np.isfinite(number) else None


def _cell(value: Any) -> Any:
    if isinstance(value, (dict, list, tuple)):
        return json.dumps(value, ensure_ascii=False, allow_nan=False)
    if isinstance(value, (float, np.floating)):
        return _finite(value)
    return value


def _geometry(arrays: dict[str, Any]) -> int:
    centers, edges, mask = (arrays[k] for k in ("pixel_centers_m", "pixel_edges_m", "fit_mask"))
    p = centers.size
    if centers.shape != (p,) or edges.shape != (p + 1,) or mask.shape != (p,):
        raise ValueError("native axis/mask dimensions mismatch")
    if (
        mask.dtype != np.bool_
        or not np.all(np.isfinite(edges))
        or not np.all(np.isfinite(centers))
        or not np.all(np.diff(edges) > 0)
        or not np.all(np.diff(centers) > 0)
        or not np.all((centers > edges[:-1]) & (centers < edges[1:]))
    ):
        raise ValueError("finite ordered native pixel geometry and boolean mask required")
    for name in ("observed_counts", "sigma_counts", "predicted_counts"):
        if arrays[name].shape != (p,):
            raise ValueError("aligned full native pixel arrays required")
    return int(p)


def _slot(
    group: dict[str, Any],
    record: dict[str, Any],
    saved: Any,
    index: int,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    sensitivity = record["source_sensitivity_record"]
    source_fit = sensitivity["source_fit_record"]
    arm = record["arm"]
    if source_fit["arm"] != arm:
        raise ValueError("saved fit arm mismatch")
    prefix = record["array_prefix"]
    instrument = prefix.split("_")[0]
    key = dict(
        group_alias=group["alias"],
        source_physical_group=group["source_physical_group"],
        source_split=group["source_split"],
        profile_id=record["profile_id"],
        arm=arm,
    )
    slot_id = "sha256:" + hashlib.sha256(_canonical(key)).hexdigest()
    identity = dict(slot_id=slot_id, **key, observation_id=source_fit["observation_id"])
    task_root = Path(record["task_directory"])
    spec = flow._read(task_root / "task.inputs.manifest.json")["request"]
    low = np.asarray(spec["lower_parameters_SI"], dtype=float)
    high = np.asarray(spec["upper_parameters_SI"], dtype=float)
    if (
        low.shape != (6,)
        or high.shape != (6,)
        or not np.all(np.isfinite(low) & np.isfinite(high) & (low < high))
    ):
        raise ValueError("declared finite six-parameter SI bounds required")
    data = {
        k: saved[instrument + "_" + k].copy()
        for k in ("pixel_centers_m", "pixel_edges_m", "fit_mask", "observed_counts", "sigma_counts")
    }
    with np.load(task_root / "observations.npz", allow_pickle=False) as observations:
        oi = source_fit["observation_index"]
        if type(oi) is not int or oi < 0:
            raise ValueError("nonnegative saved observation index required")
        exposure = float(observations["exposure_s"][oi])
        for field in ("pixel_centers_m", "pixel_edges_m", "observed_counts", "sigma_counts"):
            expected = (
                observations[field] if field.startswith("pixel_") else observations[field][oi]
            )
            if not np.array_equal(data[field], expected, equal_nan=True):
                raise ValueError("native saved axis/observation/weight identity mismatch")
        if np.any(data["fit_mask"] & ~observations["usable_mask"][oi]):
            raise ValueError("fit mask includes unusable observation pixels")
    if not np.isfinite(exposure) or exposure <= 0:
        raise ValueError("positive saved exposure_s required")
    baseline_key = prefix + "_baseline_counts"
    nominal = source_fit["status"] in {"converged", "boundary_limited"}
    available = baseline_key in saved.files and nominal
    data["predicted_counts"] = (
        saved[baseline_key].copy() if available else np.full(data["pixel_centers_m"].size, np.nan)
    )
    p = _geometry(data)
    mask = data["fit_mask"]
    n = int(mask.sum())
    if nominal and n != source_fit["fit_pixel_count"]:
        raise ValueError("saved fit pixel count differs from native mask")
    weighted = np.full(p, np.nan)
    residual = data["predicted_counts"] - data["observed_counts"]
    chi, rms = None, None
    if available:
        if (
            n == 0
            or not np.all(np.isfinite(data["sigma_counts"][mask]))
            or not np.all(data["sigma_counts"][mask] > 0)
            or not np.all(np.isfinite(residual[mask]))
        ):
            raise ValueError("finite active residuals and positive saved sigma required")
        weighted[mask] = residual[mask] / data["sigma_counts"][mask]
        chi = float(weighted[mask] @ weighted[mask])
        rms = float(np.sqrt(chi / n))
        if not np.isclose(
            chi, source_fit["data_chi_square"], rtol=RESIDUAL_RTOL, atol=RESIDUAL_ATOL
        ):
            raise ValueError("saved baseline objective/residual mismatch")
    elif nominal and record["status"] == "completed":
        raise ValueError("completed path cannot lose its saved baseline")
    estimated = source_fit.get("estimated_physical")
    if estimated is None:
        estimates = np.full(6, np.nan)
    else:
        estimates = np.asarray(estimated, dtype=float)
        if estimates.shape != (6,):
            raise ValueError("six SI estimates required; failed estimates may be null")
        if nominal and not np.all(np.isfinite(estimates)):
            raise ValueError("nominal saved fit has nonfinite estimates")
    free = list(range(6 if arm == "joint_shapes" else 4))
    if sensitivity.get("free_indices", free) != free:
        raise ValueError("declared joint/fixed parameter freedom mismatch")
    active = {b["parameter_name"]: b["bound"] for b in sensitivity.get("active_bounds", [])}
    parameters = [
        dict(
            **identity,
            parameter_index=i,
            parameter_name=name,
            unit_SI=TARGET_UNITS[i],
            estimated_value_SI=_finite(estimates[i]),
            lower_bound_SI=float(low[i]),
            upper_bound_SI=float(high[i]),
            is_free=i in free,
            active_bound=active.get(name),
            fit_status=source_fit["status"],
        )
        for i, name in enumerate(TARGET_NAMES)
    ]
    point_rows = []
    candidates = saved[prefix + "_candidate_parameters_SI"]
    if candidates.shape != (len(record["points"]), 6):
        raise ValueError("one six-parameter candidate row per declared path point required")
    threshold = group["path_manifest"]["config"]["maximum_relative_linearity_error"]
    for pi, point in enumerate(record["points"]):
        metrics = point.get("metrics") or {}
        point_rows.append(
            dict(
                **identity,
                point_index=pi,
                support_step=point["support_step"],
                point_status=point["status"],
                linearity_status=metrics.get("linearity_status", "unavailable"),
                maximum_relative_linearity_error=threshold,
                relative_linearity_error=metrics.get("relative_linearity_error"),
                data_chi_square=metrics.get("data_chi_square"),
                data_chi_square_change=metrics.get("data_chi_square_change"),
                weighted_prediction_change_l2=metrics.get("weighted_prediction_change_l2"),
                weighted_prediction_change_rms=metrics.get("weighted_prediction_change_rms"),
                linear_prediction_change_l2=metrics.get("linear_prediction_change_l2"),
                weighted_linearity_error_l2=metrics.get("weighted_linearity_error_l2"),
                linear_residual_chi_square_change=metrics.get("linear_residual_chi_square_change"),
                violated_indices=point.get("violated_indices", []),
                error=point.get("error"),
                **{name: _finite(candidates[pi, i]) for i, name in enumerate(TARGET_NAMES)},
            )
        )
    errors = [
        p["relative_linearity_error"]
        for p in point_rows
        if p["relative_linearity_error"] is not None
    ]
    metrics = sensitivity.get("metrics") or {}
    fit = dict(
        **identity,
        array_prefix=f"slot{index:04d}",
        task_directory=str(task_root),
        native_pixel_count=p,
        fit_pixel_count=n,
        exposure_s=exposure,
        fit_status=source_fit["status"],
        best_on_boundary=source_fit.get("best_on_boundary"),
        inconsistent_solutions=source_fit.get("inconsistent_solutions"),
        active_bounds=sensitivity.get("active_bounds", []),
        sensitivity_status=sensitivity["status"],
        path_status=record["status"],
        residual_status="available" if available else "unavailable",
        source_data_chi_square=source_fit.get("data_chi_square"),
        data_chi_square=chi,
        weighted_residual_rms=rms,
        numerical_rank=metrics.get("numerical_rank"),
        support_coordinate_condition_number=metrics.get("condition_number"),
        weak_direction_support_coordinates=metrics.get("weak_direction"),
        point_count=len(point_rows),
        point_status_counts=dict(Counter(p["point_status"] for p in point_rows)),
        linearity_status_counts=dict(Counter(p["linearity_status"] for p in point_rows)),
        maximum_relative_linearity_error=threshold,
        maximum_observed_relative_linearity_error=max(errors) if errors else None,
        error_message=source_fit.get("error_message"),
        upstream_error=record.get("upstream_error"),
    )
    data.update(
        residual_counts=residual,
        weighted_residual=weighted,
        exposure_s=np.array(exposure),
        estimated_parameters_SI=estimates,
        lower_parameters_SI=low,
        upper_parameters_SI=high,
    )
    return fit, parameters, point_rows, data


def _collect(plan: dict[str, Any]) -> dict[str, Any]:
    fits: list[dict[str, Any]] = []
    parameters: list[dict[str, Any]] = []
    points: list[dict[str, Any]] = []
    arrays: dict[str, Any] = {}
    for group in plan["groups"]:
        with np.load(Path(group["source_directory"]) / paths.ARRAYS, allow_pickle=False) as saved:
            for record in group["path_manifest"]["records"]:
                fit, pars, path_rows, data = _slot(group, record, saved, len(fits))
                fits.append(fit)
                parameters.extend(pars)
                points.extend(path_rows)
                arrays.update({fit["array_prefix"] + "_" + k: v for k, v in data.items()})
    if len({r["slot_id"] for r in fits}) != len(fits):
        raise ValueError("duplicate group/profile/arm identity")
    return dict(fits=fits, parameters=parameters, points=points, arrays=arrays)


def _summary(fits: list[dict[str, Any]], points: list[dict[str, Any]]) -> dict[str, Any]:
    return dict(
        physical_group_count=len({r["source_physical_group"] for r in fits}),
        fit_slot_count=len(fits),
        parameter_row_count=len(fits) * 6,
        native_residual_row_count=sum(r["native_pixel_count"] for r in fits),
        active_fit_pixel_row_count=sum(r["fit_pixel_count"] for r in fits),
        point_count=len(points),
        fit_status_counts=dict(Counter(r["fit_status"] for r in fits)),
        residual_status_counts=dict(Counter(r["residual_status"] for r in fits)),
        point_status_counts=dict(Counter(p["point_status"] for p in points)),
        linearity_status_counts=dict(Counter(p["linearity_status"] for p in points)),
    )


def _csv(path: Path, rows: Any, columns: list[str]) -> None:
    with path.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: _cell(row[k]) for k in columns})


def _pixel_rows(collected: dict[str, Any]) -> Any:
    for fit in collected["fits"]:
        data = {
            k.removeprefix(fit["array_prefix"] + "_"): v
            for k, v in collected["arrays"].items()
            if k.startswith(fit["array_prefix"] + "_")
        }
        for i in range(fit["native_pixel_count"]):
            yield dict(
                slot_id=fit["slot_id"],
                group_alias=fit["group_alias"],
                profile_id=fit["profile_id"],
                arm=fit["arm"],
                pixel_index=i,
                pixel_center_m=data["pixel_centers_m"][i],
                pixel_left_m=data["pixel_edges_m"][i],
                pixel_right_m=data["pixel_edges_m"][i + 1],
                exposure_s=fit["exposure_s"],
                fit_mask=bool(data["fit_mask"][i]),
                observed_counts=data["observed_counts"][i],
                predicted_counts=data["predicted_counts"][i],
                sigma_counts=data["sigma_counts"][i],
                residual_counts=data["residual_counts"][i],
                weighted_residual=data["weighted_residual"][i],
                residual_status=fit["residual_status"],
            )


def _report(fits: list[dict[str, Any]], summary: dict[str, Any], zh: bool) -> str:
    lines = [
        "# " + ("四组保存结果统一对照" if zh else "Unified saved-group analysis comparison"),
        "",
        (
            "只读导出：不生成新光谱，不重新拟合，不读取参数真值。"
            if zh
            else "Read-only export: no new spectra, refits or parameter-truth access."
        ),
        "",
        "```mermaid",
        "flowchart LR",
        " A[Saved group inventories] --> B[Hash and identity admission]",
        " B --> C[SI estimates / native residuals / path states]",
        " C --> D[CSV + NPZ + schema + bilingual report]",
        "```",
        "",
        "| Group | Profile | Arm | Fit | Active pixels | Exposure / s | "
        "Weighted RMS | Max linearity error |",
        "|---|---|---|---|---:|---:|---:|---:|",
    ]
    for r in fits:
        rms = r["weighted_residual_rms"]
        error = r["maximum_observed_relative_linearity_error"]
        lines.append(
            f"| {r['group_alias']} | {r['profile_id']} | {r['arm']} | {r['fit_status']} | "
            f"{r['fit_pixel_count']} | {r['exposure_s']:.6g} | "
            + (f"{rms:.6f}" if rms is not None else "—")
            + " | "
            + (f"{100 * error:.3f}%" if error is not None else "—")
            + " |"
        )
    lines += [
        "",
        "## " + ("库存与解释边界" if zh else "Inventory and interpretation"),
        "",
        "```json",
        json.dumps(summary, ensure_ascii=False, indent=2),
        "```",
        "",
        (
            "残差定义为预测减观测；加权残差只在原拟合掩码内除以保存 sigma。"
            "掩码外加权残差为缺失值，不填零；全像素轴与原始计数仍保留。"
            "RMS = sqrt(χ² / 拟合像素数)，不是 reduced χ²、参数准确率或泛化评价。"
            "不同组保留自己的曝光与固定权重，不合并评分、不作仪器排名。"
            if zh
            else "Residual = prediction minus observation. Weighted residuals use saved sigma only "
            "inside the original fit mask; outside-mask values are missing, not zero. Full native "
            "axes and counts are retained. RMS = sqrt(chi-square / active pixels), not reduced "
            "chi-square, parameter accuracy or generalization. Group-specific exposures and "
            "weights remain separate; no pooled score or instrument ranking."
        ),
        "",
        (
            "激发温度不是电子温度，上能级有效柱密度不是电子密度。局部弱方向使用原支持坐标；"
            "有限路径不重新优化，不是置信区间。触边、越界、失败及未评估状态全部保留。"
            "旧运行审计的构建计数覆盖限制未因本次导出而消失。"
            if zh
            else "Excitation temperature is not electron temperature; upper-state effective column "
            "density is not electron density. Weak directions use the original "
            "support coordinates. "
            "Finite paths are not reoptimized and are not confidence intervals. Boundaries, "
            "infeasible points, failures and unassessed states remain. This export does not remove "
            "the prior run's backend-build instrumentation limitation."
        ),
        "",
        "![Saved residual RMS; not accuracy ranking](four-group-residual-rms.png)",
        "",
        "[Fits](fits.csv) / [SI parameters](parameters-SI.csv) / [Paths](paths.csv) / "
        "[Native residual CSV](native-residuals.csv) / [Native NPZ](native-residuals.npz) / "
        "[Schema](export-schema.json) / [Manifest](saved-analysis-export.manifest.json)",
        "",
    ]
    return "\n".join(lines)


def _figure(root: Path, fits: list[dict[str, Any]]) -> None:
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    aliases = list(dict.fromkeys(r["group_alias"] for r in fits))
    columns = 2
    with plt.rc_context({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False}):
        fig, axes = plt.subplots(
            (len(aliases) + 1) // 2,
            columns,
            figsize=(12.5, 3.5 * ((len(aliases) + 1) // 2)),
            squeeze=False,
            layout="constrained",
            sharey=True,
        )
        for axis in axes.flat:
            axis.set_visible(False)
        for alias, axis in zip(aliases, axes.flat, strict=False):
            axis.set_visible(True)
            group = [r for r in fits if r["group_alias"] == alias]
            profiles = sorted({r["profile_id"] for r in group})
            for arm, color, marker, offset in (
                ("joint_shapes", "#2563eb", "o", -0.08),
                ("fixed_shapes", "#8b5cf6", "^", 0.08),
            ):
                for pi, profile in enumerate(profiles):
                    rows = [r for r in group if r["profile_id"] == profile and r["arm"] == arm]
                    if not rows or rows[0]["weighted_residual_rms"] is None:
                        continue
                    r = rows[0]
                    axis.scatter(
                        pi + offset,
                        r["weighted_residual_rms"],
                        color=color,
                        marker=marker,
                        s=60,
                        label=arm if pi == 0 else None,
                    )
                    if r["fit_status"] == "boundary_limited":
                        axis.scatter(
                            pi + offset,
                            r["weighted_residual_rms"],
                            facecolors="none",
                            edgecolors="#d97706",
                            s=160,
                            linewidths=1.5,
                        )
            axis.axhline(1, color="#64748b", linestyle="--", linewidth=0.8)
            axis.set_title(alias, loc="left", color="#142b49")
            axis.set_xticks(range(len(profiles)), profiles)
            axis.set_ylabel("Weighted residual RMS (saved sigma)")
            axis.grid(axis="y", alpha=0.15)
            handles, labels = axis.get_legend_handles_labels()
            if handles:
                axis.legend(handles, labels, fontsize=8, loc="upper right")
        fig.suptitle(
            "Saved native-fit residuals | orange ring: boundary-limited | not accuracy ranking",
            fontsize=12,
            color="#142b49",
        )
        fig.savefig(root / "four-group-residual-rms.png", dpi=160)
        plt.close(fig)


def _inventory(root: Path) -> dict[str, str]:
    result = {}
    for p in sorted(root.iterdir()):
        if p.is_symlink() or not p.is_file():
            raise ValueError("flat regular export files required")
        if p.name != MANIFEST:
            result[p.name] = file_sha256(p)
    return result


def export_saved_analysis(config_path: str | Path, directory: str | Path) -> Path:
    plan = prepare_saved_export(config_path)
    root = flow._resolve(Path(directory).absolute())
    if root.exists():
        raise FileExistsError("saved exports never overwrite or automatically retry")
    if any(
        root.is_relative_to(Path(p)) or Path(p).is_relative_to(root)
        for p in plan["protected_directories"]
    ) or any(Path(r["path"]).is_relative_to(root) for r in plan["source_bindings"]):
        raise ValueError("export output/source overlap forbidden")
    check_sources(plan["source_bindings"])
    collected = _collect(plan)  # semantic admission before creating any output
    check_sources(plan["source_bindings"])
    root.mkdir(parents=True, exist_ok=False)
    (root / "saved-analysis-export.plan.json").write_bytes(_canonical(plan) + b"\n")
    state: dict[str, Any] = dict(
        method=METHOD, status="running", started_at_utc=_now(), counts=ZERO_COUNTS
    )
    (root / STATE).write_bytes(_canonical(state) + b"\n")
    start = perf_counter()
    try:
        fits, parameters, points = (collected[k] for k in ("fits", "parameters", "points"))
        for name, rows in (
            ("fits.csv", fits),
            ("parameters-SI.csv", parameters),
            ("paths.csv", points),
        ):
            _csv(root / name, rows, list(rows[0]))
        pixels = _pixel_rows(collected)
        first = next(pixels)
        _csv(root / "native-residuals.csv", chain([first], pixels), list(first))
        np.savez_compressed(root / ARRAYS, **collected["arrays"])
        summary = _summary(fits, points)
        schema = dict(
            schema_version="1.0.0",
            method=METHOD,
            table_keys=dict(
                fits=["slot_id"],
                parameters=["slot_id", "parameter_index"],
                paths=["slot_id", "point_index"],
                residuals=["slot_id", "pixel_index"],
            ),
            parameters=[
                dict(parameter_name=n, unit_SI=u)
                for n, u in zip(TARGET_NAMES, TARGET_UNITS, strict=True)
            ],
            legacy_name_note=(
                "m2 in legacy identifiers denotes inverse square metres; consult unit_SI"
            ),
            residual_definition="predicted_counts - observed_counts",
            weighted_residual_definition=(
                "residual_counts / saved sigma_counts inside fit_mask only"
            ),
            weighted_rms_definition=(
                "sqrt(sum(weighted_residual**2) / fit_pixel_count); not reduced chi-square"
            ),
            missing_values=(
                "CSV empty; NPZ NaN. Baseline relative linearity error is unassessed, not zero."
            ),
            axis_unit="m",
            exposure_unit="s",
            counts_unit="detector counts",
            weights_policy="saved per-group fixed sigma; no reweighting or resampling",
            parameter_semantics=(
                "excitation temperature != electron temperature; "
                "upper-state column != electron density"
            ),
            path_policy=(
                "saved support-coordinate rays; no refitting, clipping, "
                "confidence intervals or CPU replay"
            ),
            comparison_policy=COMPARISON_POLICY,
        )
        (root / "export-schema.json").write_bytes(_canonical(schema) + b"\n")
        _figure(root, fits)
        for lang in ("zh", "en"):
            (root / f"saved-analysis-export.{lang}.md").write_text(
                _report(fits, summary, lang == "zh"), encoding="utf-8"
            )
        check_sources(plan["source_bindings"])
        state.update(
            status="completed",
            completed_at_utc=_now(),
            duration_s=perf_counter() - start,
            summary=summary,
        )
        (root / STATE).write_bytes(_canonical(state) + b"\n")
        manifest = dict(
            schema_version="1.0.0",
            method=METHOD,
            status="completed",
            summary=summary,
            source_bindings=plan["source_bindings"],
            output_hashes=_inventory(root),
            counts=ZERO_COUNTS,
            comparison_policy=COMPARISON_POLICY,
            truth_policy="no_truth_array_access_no_parameter_accuracy_scoring",
            residual_arithmetic_tolerance=dict(rtol=RESIDUAL_RTOL, atol=RESIDUAL_ATOL),
            source_audit_policy=(
                "source runtime instrumentation limitations remain unresolved by export"
            ),
        )
        (root / MANIFEST).write_bytes(_canonical(manifest) + b"\n")
    except BaseException as error:
        state.update(
            status="failed",
            error=dict(type=type(error).__name__, message=str(error)),
            duration_s=perf_counter() - start,
        )
        (root / STATE).write_bytes(_canonical(state) + b"\n")
        raise
    return root


def _read_csv(root: Path, name: str) -> list[dict[str, Any]]:
    with (root / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def verify_saved_export(directory: str | Path) -> dict[str, Any]:
    """Saved hash/count/residual arithmetic only; never rebuild a physical backend."""
    root = flow._resolve(Path(directory).absolute())
    manifest = flow._read(root / MANIFEST)
    if (
        manifest["method"] != METHOD
        or manifest["status"] != "completed"
        or manifest["output_hashes"] != _inventory(root)
    ):
        raise ValueError("saved export method/status/output hash mismatch")
    check_sources(manifest["source_bindings"])
    fits = _read_csv(root, "fits.csv")
    points = _read_csv(root, "paths.csv")
    parameters = _read_csv(root, "parameters-SI.csv")
    with (root / "native-residuals.csv").open(encoding="utf-8-sig", newline="") as stream:
        pixel_rows = sum(1 for _ in csv.DictReader(stream))
    normalized = [
        dict(
            r,
            native_pixel_count=int(r["native_pixel_count"]),
            fit_pixel_count=int(r["fit_pixel_count"]),
        )
        for r in fits
    ]
    if (
        _summary(normalized, points) != manifest["summary"]
        or len(parameters) != len(fits) * 6
        or (pixel_rows != manifest["summary"]["native_residual_row_count"])
        or manifest["counts"] != ZERO_COUNTS
    ):
        raise ValueError("saved export count/inventory mismatch")
    with np.load(root / ARRAYS, allow_pickle=False) as saved:
        for row in fits:
            prefix = row["array_prefix"] + "_"
            data = {
                k: saved[prefix + k]
                for k in (
                    "pixel_centers_m",
                    "pixel_edges_m",
                    "fit_mask",
                    "observed_counts",
                    "sigma_counts",
                    "predicted_counts",
                )
            }
            _geometry(data)
            mask = data["fit_mask"]
            residual = saved[prefix + "residual_counts"]
            weighted = saved[prefix + "weighted_residual"]
            if not np.array_equal(
                residual, data["predicted_counts"] - data["observed_counts"], equal_nan=True
            ):
                raise ValueError("saved residual sign/array mismatch")
            if np.any(np.isfinite(weighted[~mask])):
                raise ValueError("outside-mask weighted residual must be missing")
            if row["residual_status"] == "available":
                expected = residual[mask] / data["sigma_counts"][mask]
                if not np.array_equal(expected, weighted[mask]) or not np.isclose(
                    float(expected @ expected),
                    float(row["data_chi_square"]),
                    rtol=RESIDUAL_RTOL,
                    atol=RESIDUAL_ATOL,
                ):
                    raise ValueError("saved weighted residual/objective mismatch")
    return manifest

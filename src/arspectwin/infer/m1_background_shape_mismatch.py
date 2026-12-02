"""Paired source-continuum template mismatch on saved noisy M1 exposures."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.atomic import (
    file_sha256,
    load_atomic_snapshot,
    load_line_selection,
    match_line_selection,
)
from arspectwin.infer.m1_constrained_width import fit_m1_constrained_width
from arspectwin.infer.m1_counts import detector_count_standard_deviation_counts
from arspectwin.infer.m1_systematic_mismatch import _classify_mismatch, _load_source
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_width_background_exposures import (
    validate_m1_width_background_exposures,
)

MANIFEST_NAME = "m1-background-shape-mismatch.manifest.json"
ZH_NAME = "m1-background-shape-mismatch.zh.md"
EN_NAME = "m1-background-shape-mismatch.en.md"
METHOD = "paired_saved_nominal_exposures_fixed_ilsf_source_template_switch"
PARAMETERS = (
    "excitation_temperature_eV",
    "total_upper_column_density_m2",
    "intrinsic_gaussian_sigma_m",
    "source_background_amplitude_W_m2_sr_m",
)


class AlternativeTemplate(StrictModel):
    arm: str = Field(min_length=1)
    source_directory: Path
    expected_slope_fraction: float


class M1BackgroundShapeMismatchConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    case_id: str = Field(min_length=1)
    fit_replicate_indices: tuple[int, ...] = Field(min_length=1)
    alternative_templates: tuple[AlternativeTemplate, ...] = Field(min_length=1, max_length=4)

    @model_validator(mode="after")
    def valid_topology(self) -> M1BackgroundShapeMismatchConfig:
        if (tuple(sorted(set(self.fit_replicate_indices))) != self.fit_replicate_indices
                or self.fit_replicate_indices[0] < 0):
            raise ValueError("shape-mismatch fit indices must be strictly increasing")
        arms = [item.arm for item in self.alternative_templates]
        if ("matched" in arms or len(set(arms)) != len(arms)
                or any(not np.isfinite(x.expected_slope_fraction)
                       or abs(x.expected_slope_fraction) >= 1.0
                       for x in self.alternative_templates)):
            raise ValueError("shape-mismatch alternative arms or slopes are invalid")
        return self


@dataclass(frozen=True)
class BuiltM1BackgroundShapeMismatch:
    exposure_directory: Path
    exposure_manifest_sha256: str
    config_path: Path
    config_sha256: str
    config: M1BackgroundShapeMismatchConfig
    source_records: tuple[dict[str, Any], ...]
    scenario_id: str
    truth_physical: tuple[float, float, float, float]
    fit_pixel_count: int
    fit_rows: tuple[dict[str, Any], ...]
    fit_attempts: tuple[dict[str, Any], ...]
    summary: dict[str, Any]


@dataclass(frozen=True)
class WrittenM1BackgroundShapeMismatch:
    directory: Path
    manifest_path: Path
    chinese_path: Path
    english_path: Path


def summarize_paired_shape_errors(
    fit_rows: tuple[dict[str, Any], ...],
    *,
    truth_physical: tuple[float, float, float, float],
    indices: tuple[int, ...],
    arms: tuple[str, ...],
) -> dict[str, Any]:
    """Retain all outcomes; pair only rows having two finite estimates."""
    truth = np.asarray(truth_physical, dtype=np.float64)
    if (truth.shape != (4,) or np.any(truth <= 0.0) or not np.all(np.isfinite(truth))
            or not indices or tuple(sorted(set(indices))) != indices or indices[0] < 0
            or not arms or arms[0] != "matched" or len(set(arms)) != len(arms)):
        raise ValueError("shape-mismatch truth or topology is invalid")
    by_key: dict[tuple[int, str], dict[str, Any]] = {}
    for original in fit_rows:
        index = int(original["replicate_index"])
        arm = str(original["arm"])
        key = (index, arm)
        if key in by_key:
            raise ValueError("duplicate shape-mismatch fit row")
        if index not in indices or arm not in arms or not original.get("status"):
            raise ValueError("shape-mismatch row topology or status is invalid")
        estimate = original.get("estimated_physical")
        error: list[float] | None = None
        if estimate is not None:
            physical = np.asarray(estimate, dtype=np.float64)
            if (physical.shape != (4,) or np.any(physical <= 0.0)
                    or not np.all(np.isfinite(physical))):
                raise ValueError("shape-mismatch fit estimate is invalid")
            error = [float(x) for x in np.abs((physical - truth) / truth)]
        by_key[key] = {
            "replicate_index": index, "arm": arm, "status": str(original["status"]),
            "estimated_physical": estimate, "absolute_relative_error": error,
            "paired_delta_absolute_relative_error": None,
        }
    expected = {(index, arm) for index in indices for arm in arms}
    if set(by_key) != expected:
        raise ValueError("shape-mismatch fit row topology is incomplete")
    for index in indices:
        baseline = by_key[index, "matched"]["absolute_relative_error"]
        for arm in arms[1:]:
            row = by_key[index, arm]
            alternative = row["absolute_relative_error"]
            if baseline is not None and alternative is not None:
                row["paired_delta_absolute_relative_error"] = [
                    float(a - b) for a, b in zip(alternative, baseline, strict=True)
                ]
    arm_summaries: dict[str, Any] = {}
    for arm in arms:
        selected = [by_key[index, arm] for index in indices]
        errors = [row["absolute_relative_error"] for row in selected
                  if row["absolute_relative_error"] is not None]
        deltas = [row["paired_delta_absolute_relative_error"] for row in selected
                  if row["paired_delta_absolute_relative_error"] is not None]
        arm_summaries[arm] = {
            "row_count": len(selected),
            "status_counts": dict(sorted(Counter(row["status"] for row in selected).items())),
            "estimated_count": len(errors),
            "median_absolute_relative_error": (
                [float(x) for x in np.median(np.asarray(errors), axis=0)] if errors else None
            ),
            "paired_count": len(deltas),
            "median_paired_delta_absolute_relative_error": (
                [float(x) for x in np.median(np.asarray(deltas), axis=0)] if deltas else None
            ),
        }
    return {
        "rows": [by_key[index, arm] for index in indices for arm in arms],
        "arms": arm_summaries,
    }


def load_m1_background_shape_mismatch_config(
    path: str | Path,
) -> M1BackgroundShapeMismatchConfig:
    payload: Any = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("shape-mismatch config must be a YAML mapping")
    return M1BackgroundShapeMismatchConfig.model_validate(payload)


def build_m1_background_shape_mismatch(
    exposure_directory: str | Path, config_path: str | Path,
) -> BuiltM1BackgroundShapeMismatch:
    root = Path(exposure_directory).resolve()
    config_file = Path(config_path).resolve()
    validate_m1_width_background_exposures(root)
    config = load_m1_background_shape_mismatch_config(config_file)
    exposure_path = root / "m1-width-background-exposures.manifest.json"
    exposure = json.loads(exposure_path.read_text(encoding="utf-8"))
    saved_indices = tuple(exposure["config"]["fit_replicate_indices"])
    if (exposure["config"]["schema_version"] != "1.1.0"
            or config.fit_replicate_indices != saved_indices):
        raise ValueError("shape-mismatch selection must equal the saved fit batch")
    scenario_id = str(exposure["config"]["scenario_id"])
    source_record = next(item for item in exposure["source_records"]
                         if item["label"] == "nominal")
    nominal = _load_source(source_record["source_directory"])
    if (nominal.manifest_sha256 != source_record["manifest_sha256"]
            or nominal.arrays_sha256 != source_record["arrays_sha256"]):
        raise ValueError("shape-mismatch nominal source provenance differs")
    indices = [spec.scenario_id for spec in nominal.specs]
    scenario_index = indices.index(scenario_id)
    if nominal.manifest["rows"][scenario_index]["status"] != "compared":
        raise ValueError("shape-mismatch nominal source scenario unavailable")
    with np.load(root / "m1-width-background-exposures.npz", allow_pickle=False) as arrays:
        sampled = np.asarray(arrays["sampled_counts"], dtype=np.float64)
        fit_mask = np.asarray(arrays["fit_mask"], dtype=np.bool_)
        saved_pixel = np.asarray(arrays["pixel_centers_m"], dtype=np.float64)
    if (not np.array_equal(saved_pixel, nominal.pixel)
            or not np.array_equal(fit_mask, nominal.masks[scenario_index])):
        raise ValueError("shape-mismatch nominal pixel grid or mask differs")
    units = {"matched": nominal.unit}
    records: list[dict[str, Any]] = [{
        "arm": "matched", "source_directory": str(nominal.directory),
        "manifest_sha256": nominal.manifest_sha256,
        "arrays_sha256": nominal.arrays_sha256,
        "slope_fraction": nominal.config.background_slope_fraction,
        "fit_mask_relative_l2_from_matched": 0.0,
    }]
    baseline_assumptions = nominal.config.model_dump(
        mode="json", exclude={"ablation_id", "background_slope_fraction"}
    )
    for item in config.alternative_templates:
        source_path = (config_file.parent / item.source_directory).resolve()
        alternative = _load_source(source_path)
        fixed_source_inputs = (
            "preview_config", "atomic_snapshot", "line_selection", "instrument_config",
            "cpu_manifest", "cpu_arrays",
        )
        if (
            alternative.config.background_slope_fraction != item.expected_slope_fraction
            or any(alternative.inputs[label]["sha256"] != nominal.inputs[label]["sha256"]
                   for label in fixed_source_inputs)
            or alternative.config.model_dump(
                mode="json", exclude={"ablation_id", "background_slope_fraction"}
            ) != baseline_assumptions
            or _classify_mismatch(
                nominal.model, alternative.model,
                nominal.config.background_slope_fraction,
                alternative.config.background_slope_fraction,
            ) != "background_slope"
            or not np.array_equal(alternative.pixel, nominal.pixel)
            or not np.array_equal(alternative.masks, nominal.masks)
            or not np.array_equal(alternative.cpu, nominal.cpu)
            or [spec.scenario_id for spec in alternative.specs] != indices
            or alternative.manifest["rows"][scenario_index]["status"] != "compared"
        ):
            raise ValueError(f"shape-mismatch arm {item.arm} differs beyond source slope")
        relative_l2 = float(np.linalg.norm((alternative.unit - nominal.unit)[fit_mask])
                            / np.linalg.norm(nominal.unit[fit_mask]))
        if (not np.isfinite(relative_l2) or relative_l2 <= 0.0
                or not np.any(alternative.unit[fit_mask] > 0.0)):
            raise ValueError(f"shape-mismatch arm {item.arm} has no fit-pixel shape contrast")
        units[item.arm] = alternative.unit
        records.append({
            "arm": item.arm, "source_directory": str(alternative.directory),
            "manifest_sha256": alternative.manifest_sha256,
            "arrays_sha256": alternative.arrays_sha256,
            "slope_fraction": alternative.config.background_slope_fraction,
            "fit_mask_relative_l2_from_matched": relative_l2,
        })
    atomic = load_atomic_snapshot(nominal.inputs["atomic_snapshot"]["path"])
    selection = load_line_selection(nominal.inputs["line_selection"]["path"])
    transitions = match_line_selection(atomic.snapshot, selection)
    spec = nominal.specs[scenario_index]
    truth = (
        float(spec.excitation_temperature_eV),
        float(spec.total_upper_column_density_m2),
        float(spec.intrinsic_gaussian_sigma_m),
        float(exposure["common_source_amplitude_W_m2_sr_m"]),
    )
    midpoint = int(np.argmin(np.abs(nominal.pixel - 0.5 * (
        nominal.pixel[0] + nominal.pixel[-1]
    ))))
    unit_mid = float(nominal.unit[midpoint])
    if unit_mid <= 0.0:
        raise ValueError("shape-mismatch nominal midpoint source response is zero")
    peak = float(np.max(nominal.cpu[scenario_index]
                        - nominal.model.dark_rate_counts_s * nominal.model.exposure_s))
    lower_amp = nominal.config.background_amplitude_lower_peak_fraction * peak / unit_mid
    upper_amp = nominal.config.background_amplitude_upper_peak_fraction * peak / unit_mid
    starts = tuple(
        (*physical, truth[3] * multiplier)
        for physical, multiplier in zip(
            nominal.config.initial_points,
            nominal.config.initial_background_amplitude_multipliers,
            strict=True,
        )
    )
    matched = {int(row["replicate_index"]): row for row in exposure["fit_rows"]
               if row["label"] == "nominal" and row["arm"] == "fixed_ilsf"}
    rows: list[dict[str, Any]] = []
    attempts: list[dict[str, Any]] = []
    for replicate_index in config.fit_replicate_indices:
        prior = matched.get(replicate_index)
        if prior is None:
            raise ValueError("shape-mismatch matched saved fit is missing")
        rows.append({
            "replicate_index": replicate_index, "arm": "matched",
            "status": prior["status"], "estimated_physical": prior["estimated_physical"],
            "data_chi_square": prior["data_chi_square"],
            "successful_attempts": prior["successful_attempts"],
            "error_type": prior["error_type"], "error_message": prior["error_message"],
        })
        observed = sampled[1, replicate_index]
        blocked = (prior["status"] if prior["status"] in {
            "sample_failed", "saturated_fit_pixel"} else None)
        for item in config.alternative_templates:
            prefix = {"replicate_index": replicate_index, "arm": item.arm}
            if blocked is not None:
                rows.append({**prefix, "status": blocked, "estimated_physical": None,
                             "data_chi_square": None, "successful_attempts": 0,
                             "error_type": prior["error_type"],
                             "error_message": prior["error_message"]})
                continue
            try:
                fit = fit_m1_constrained_width(
                    mode="fixed_ilsf", snapshot=atomic.snapshot,
                    transitions=transitions, instrument=nominal.model,
                    observed_counts=observed,
                    standard_deviation_counts=detector_count_standard_deviation_counts(
                        observed, nominal.model
                    ),
                    fit_mask=fit_mask, source_background_unit_counts=units[item.arm],
                    lower_bounds=(*nominal.config.lower_bounds, lower_amp),
                    upper_bounds=(*nominal.config.upper_bounds, upper_amp),
                    initial_points=starts,
                    minimum_fit_pixels=nominal.config.minimum_fit_pixels,
                    relative_solution_tolerance_in_log_space=(
                        nominal.config.relative_solution_tolerance_in_log_space
                    ),
                )
                rows.append({
                    **prefix, "status": fit.status,
                    "estimated_physical": fit.estimated_physical,
                    "data_chi_square": fit.data_chi_square,
                    "successful_attempts": fit.successful_attempts,
                    "error_type": None, "error_message": None,
                })
                for attempt_index, attempt in enumerate(fit.attempts):
                    attempts.append({
                        **prefix, "attempt_index": attempt_index,
                        "status": attempt.status.value,
                        "initial_log_parameters": [float(x) for x in attempt.initial_parameters],
                        "fitted_log_parameters": (
                            [float(x) for x in attempt.parameters]
                            if attempt.parameters is not None else None
                        ),
                        "objective": attempt.objective,
                        "evaluations": attempt.evaluations,
                        "error_type": attempt.error_type,
                        "error_message": attempt.error_message,
                    })
            except Exception as error:
                rows.append({**prefix, "status": "fit_exception",
                             "estimated_physical": None, "data_chi_square": None,
                             "successful_attempts": 0, "error_type": type(error).__name__,
                             "error_message": str(error)})
    arms = ("matched", *(item.arm for item in config.alternative_templates))
    summary = summarize_paired_shape_errors(
        tuple(rows), truth_physical=truth,
        indices=config.fit_replicate_indices, arms=arms,
    )
    return BuiltM1BackgroundShapeMismatch(
        root, file_sha256(exposure_path), config_file, file_sha256(config_file),
        config, tuple(records), scenario_id, truth, int(np.count_nonzero(fit_mask)),
        tuple(rows), tuple(attempts), summary,
    )


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def _markdown(built: BuiltM1BackgroundShapeMismatch, *, chinese: bool) -> str:
    if chinese:
        lines = [
            "# M1 源背景形状失配：配对噪声曝光", "",
            f"场景 `{built.scenario_id}`；ILSF 固定 0.10 nm；"
            f"每臂 {len(built.config.fit_replicate_indices)} 条相同的已保存曝光。",
            "仅切换拟合的源连续谱斜率模板；背景幅度自由拟合，谱线、仪器、"
            "拟合像素、随机噪声与参数边界不变。", "",
            "| 拟合模板 | 状态 | 激发温度误差中位数 | 柱密度 | 本征 σ | 背景幅度 | "
            "相对匹配模板的配对温度误差变化中位数 |",
            "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
        ]
    else:
        lines = [
            "# M1 source-background shape mismatch: paired noisy exposures", "",
            f"Scenario `{built.scenario_id}`; fixed 0.10 nm ILSF; "
            f"{len(built.config.fit_replicate_indices)} identical saved exposures per arm.",
            "Only the fitted source-continuum slope template changes. Background amplitude "
            "remains free; lines, instrument, fit pixels, noise, and parameter bounds stay fixed.",
            "", "| Fit template | States | Median absolute relative error: excitation T | "
            "Upper column | Intrinsic σ | Background amplitude | "
            "Median paired change in temperature error vs matched |",
            "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
        ]
    for record in built.source_records:
        arm = record["arm"]
        item = built.summary["arms"][arm]
        status = ", ".join(f"{key}={value}" for key, value in item["status_counts"].items())
        errors = item["median_absolute_relative_error"]
        values = ["—"] * 4 if errors is None else [f"{100*x:.2f}%" for x in errors]
        delta = item["median_paired_delta_absolute_relative_error"]
        paired = "—" if delta is None else f"{100*delta[0]:+.2f} pp ({item['paired_count']})"
        lines.append(f"| {arm} ({record['slope_fraction']:.1f}) | {status} | "
                     + " | ".join(values) + f" | {paired} |")
    if chinese:
        lines.extend([
            "", "触边估计仍计入误差；无估计的行保留为空，不当作零误差。"
            "配对差值只用两臂均有估计的曝光。正值表示绝对误差增加，"
            "负值表示减小；不能仅凭此表判断物理模型优劣。",
            "这是单一假设、单一随机种子的模拟消融，并非实验精度或置信区间。"
            "激发温度不是电子温度。", "", "## 来源", "",
        ])
    else:
        lines.extend([
            "", "Boundary estimates remain in the error inventory. Missing estimates "
            "stay missing, not zero. Paired changes use only exposures with estimates "
            "in both arms. Positive means a larger absolute error; negative means smaller. "
            "This table alone does not rank physical models.",
            "This is a single-assumption, single-seed simulation ablation, not experimental "
            "precision or a confidence interval. Excitation temperature is not electron "
            "temperature.", "", "## Provenance", "",
        ])
    lines.append(f"- `{built.exposure_directory}` (`{built.exposure_manifest_sha256}`)")
    lines.append(f"- `{built.config_path}` (`{built.config_sha256}`)")
    for record in built.source_records:
        lines.append(f"- `{record['arm']}`: `{record['source_directory']}` "
                     f"(`{record['manifest_sha256']}`; `{record['arrays_sha256']}`)")
    return "\n".join(lines) + "\n"


def _payload(built: BuiltM1BackgroundShapeMismatch) -> dict[str, Any]:
    return {
        "schema_version": "1.0.0",
        "validation_status": "simulation_assumptions_only",
        "method": METHOD,
        "exposure_directory": str(built.exposure_directory),
        "exposure_manifest_sha256": built.exposure_manifest_sha256,
        "config_path": str(built.config_path),
        "config_sha256": built.config_sha256,
        "config": built.config.model_dump(mode="json"),
        "source_records": list(built.source_records),
        "scenario_id": built.scenario_id,
        "truth_parameter_order": list(PARAMETERS),
        "truth_physical": list(built.truth_physical),
        "fit_pixel_count": built.fit_pixel_count,
        "fit_rows": list(built.fit_rows),
        "fit_attempts": list(built.fit_attempts),
        "summary": built.summary,
    }


def write_m1_background_shape_mismatch(
    built: BuiltM1BackgroundShapeMismatch, output_directory: str | Path,
) -> WrittenM1BackgroundShapeMismatch:
    if (file_sha256(built.exposure_directory / "m1-width-background-exposures.manifest.json")
            != built.exposure_manifest_sha256
            or file_sha256(built.config_path) != built.config_sha256):
        raise ValueError("shape-mismatch input changed before write")
    root = Path(output_directory).resolve()
    if root.exists():
        raise FileExistsError(f"refusing to overwrite shape-mismatch artifact: {root}")
    root.mkdir(parents=True, exist_ok=False)
    zh_path, en_path, manifest_path = root / ZH_NAME, root / EN_NAME, root / MANIFEST_NAME
    zh_path.write_text(_markdown(built, chinese=True), encoding="utf-8", newline="\n")
    en_path.write_text(_markdown(built, chinese=False), encoding="utf-8", newline="\n")
    payload = _payload(built)
    payload["chinese_file_sha256"] = file_sha256(zh_path)
    payload["english_file_sha256"] = file_sha256(en_path)
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    manifest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2,
                                        allow_nan=False) + "\n", encoding="utf-8", newline="\n")
    return WrittenM1BackgroundShapeMismatch(root, manifest_path, zh_path, en_path)


def validate_m1_background_shape_mismatch(directory: str | Path) -> None:
    root = Path(directory).resolve()
    payload = json.loads((root / MANIFEST_NAME).read_text(encoding="utf-8"))
    checksum = payload.pop("content_sha256", None)
    if (payload.get("schema_version") != "1.0.0"
            or payload.get("validation_status") != "simulation_assumptions_only"
            or payload.get("method") != METHOD
            or checksum != "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
            or file_sha256(root / ZH_NAME) != payload.get("chinese_file_sha256")
            or file_sha256(root / EN_NAME) != payload.get("english_file_sha256")):
        raise ValueError("shape-mismatch manifest or report hash differs")
    rebuilt = build_m1_background_shape_mismatch(
        payload["exposure_directory"], payload["config_path"]
    )
    expected = _payload(rebuilt)
    expected["chinese_file_sha256"] = file_sha256(root / ZH_NAME)
    expected["english_file_sha256"] = file_sha256(root / EN_NAME)
    if (payload != json.loads(json.dumps(expected, allow_nan=False))
            or (root / ZH_NAME).read_text(encoding="utf-8") != _markdown(rebuilt, chinese=True)
            or (root / EN_NAME).read_text(encoding="utf-8") != _markdown(rebuilt, chinese=False)):
        raise ValueError("shape-mismatch artifact differs from source replay")

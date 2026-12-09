"""Paired wavelength-response tilt ablation on saved noisy M1 exposures."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from numpy.typing import NDArray
from pydantic import Field, model_validator

from arspectwin.atomic import (
    file_sha256,
    load_atomic_snapshot,
    load_line_selection,
    match_line_selection,
)
from arspectwin.infer.m1_background_shape_mismatch import summarize_paired_shape_errors
from arspectwin.infer.m1_counts import detector_count_standard_deviation_counts
from arspectwin.infer.m1_systematic_mismatch import _load_source
from arspectwin.infer.multistart import fit_wls_multistart
from arspectwin.instrument import GeneralSpectrometerModel, simulate_general_spectrometer
from arspectwin.instrument.affine_response_lines import (
    CPU_GOLDEN_RELATIVE_L2_TOLERANCE,
    AffineResponseGaussianLineOperator,
)
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_source_continuum import _source_continuum_shape
from arspectwin.simulate.m1_width_background_exposures import (
    validate_m1_width_background_exposures,
)
from arspectwin.simulate.preview import load_m1_simulation_preview_config
from arspectwin.spectra import atomic_m1_line_radiance

FloatArray = NDArray[np.float64]
MANIFEST_NAME = "m1-response-tilt-mismatch.manifest.json"
ARRAYS_NAME = "m1-response-tilt-mismatch.npz"
ZH_NAME = "m1-response-tilt-mismatch.zh.md"
EN_NAME = "m1-response-tilt-mismatch.en.md"
METHOD = "paired_saved_nominal_exposures_affine_pre_ilsf_response_switch"


class ResponseTiltArm(StrictModel):
    arm: str = Field(min_length=1)
    response_tilt_fraction: float


class M1ResponseTiltMismatchConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    case_id: str = Field(min_length=1)
    fit_replicate_indices: tuple[int, ...] = Field(min_length=1)
    alternative_arms: tuple[ResponseTiltArm, ...] = Field(min_length=1, max_length=4)

    @model_validator(mode="after")
    def valid_topology(self) -> M1ResponseTiltMismatchConfig:
        indices = self.fit_replicate_indices
        arms = [item.arm for item in self.alternative_arms]
        tilts = [item.response_tilt_fraction for item in self.alternative_arms]
        if (tuple(sorted(set(indices))) != indices or indices[0] < 0):
            raise ValueError("response-tilt indices must be strictly increasing")
        if "matched" in arms or len(set(arms)) != len(arms) or len(set(tilts)) != len(tilts):
            raise ValueError("response-tilt arms and fractions must be unique")
        if any(not np.isfinite(value) or value == 0.0 or abs(value) >= 1.0
               for value in tilts):
            raise ValueError("response-tilt fractions must be nonzero and inside (-1, 1)")
        return self


@dataclass(frozen=True)
class BuiltM1ResponseTiltMismatch:
    exposure_directory: Path
    exposure_manifest_sha256: str
    config_path: Path
    config_sha256: str
    config: M1ResponseTiltMismatchConfig
    source_directory: Path
    source_manifest_sha256: str
    source_arrays_sha256: str
    preview_config_sha256: str
    scenario_id: str
    truth_physical: tuple[float, float, float, float]
    fit_pixel_count: int
    pixel_centers_m: FloatArray
    source_units: FloatArray
    arm_records: tuple[dict[str, Any], ...]
    fit_rows: tuple[dict[str, Any], ...]
    fit_attempts: tuple[dict[str, Any], ...]
    summary: dict[str, Any]


@dataclass(frozen=True)
class WrittenM1ResponseTiltMismatch:
    directory: Path
    manifest_path: Path
    arrays_path: Path
    chinese_path: Path
    english_path: Path


def response_tilt_model(
    model: GeneralSpectrometerModel, tilt_fraction: float,
) -> GeneralSpectrometerModel:
    """Apply a positive midpoint-normalized affine relative-response switch.

    At response-grid endpoints the relative sensitivity is 1±tilt_fraction;
    no physical calibration curve is asserted.
    """
    if (not np.isfinite(tilt_fraction) or abs(tilt_fraction) >= 1.0
            or model.response.shape != (2,)
            or not np.array_equal(model.response, np.ones(2))):
        raise ValueError("response tilt requires |fraction| < 1 and a flat unit baseline")
    return replace(
        model, response=np.asarray([1.0 - tilt_fraction, 1.0 + tilt_fraction])
    )


def load_m1_response_tilt_mismatch_config(path: str | Path) -> M1ResponseTiltMismatchConfig:
    payload: Any = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("response-tilt config must be a YAML mapping")
    return M1ResponseTiltMismatchConfig.model_validate(payload)


def _source_unit_for_response(
    model: GeneralSpectrometerModel,
    source_wavelength_m: FloatArray,
    source_shape: FloatArray,
    *, max_truncated_mass_fraction: float | None,
) -> FloatArray:
    observation = simulate_general_spectrometer(
        source_wavelength_m, source_shape, model, rng=None,
        cosmic_ray_probability=0.0,
        max_ilsf_truncated_mass_fraction=max_truncated_mass_fraction,
        wavelength_medium=model.wavelength_medium,
    )
    signal = np.asarray(
        observation.expected_linear_counts - model.dark_rate_counts_s * model.exposure_s,
        dtype=np.float64,
    )
    if not np.all(np.isfinite(signal)) or np.any(signal < 0.0) or np.max(signal) <= 0.0:
        raise ValueError("response-tilt source unit response is invalid")
    return signal


def build_m1_response_tilt_mismatch(
    exposure_directory: str | Path, config_path: str | Path,
) -> BuiltM1ResponseTiltMismatch:
    root = Path(exposure_directory).resolve()
    config_file = Path(config_path).resolve()
    validate_m1_width_background_exposures(root)
    config = load_m1_response_tilt_mismatch_config(config_file)
    exposure_path = root / "m1-width-background-exposures.manifest.json"
    exposure = json.loads(exposure_path.read_text(encoding="utf-8"))
    if (exposure["config"]["schema_version"] != "1.1.0"
            or tuple(exposure["config"]["fit_replicate_indices"])
            != config.fit_replicate_indices):
        raise ValueError("response-tilt selection must equal saved fit batch")
    source_record = next(item for item in exposure["source_records"]
                         if item["label"] == "nominal")
    nominal = _load_source(source_record["source_directory"])
    if (nominal.manifest_sha256 != source_record["manifest_sha256"]
            or nominal.arrays_sha256 != source_record["arrays_sha256"]):
        raise ValueError("response-tilt nominal source provenance differs")
    scenario_id = str(exposure["config"]["scenario_id"])
    scenario_index = [spec.scenario_id for spec in nominal.specs].index(scenario_id)
    if nominal.manifest["rows"][scenario_index]["status"] != "compared":
        raise ValueError("response-tilt nominal source scenario unavailable")
    with np.load(root / "m1-width-background-exposures.npz", allow_pickle=False) as arrays:
        sampled = np.asarray(arrays["sampled_counts"], dtype=np.float64)
        fit_mask = np.asarray(arrays["fit_mask"], dtype=np.bool_)
        pixel = np.asarray(arrays["pixel_centers_m"], dtype=np.float64)
    if (not np.array_equal(pixel, nominal.pixel)
            or not np.array_equal(fit_mask, nominal.masks[scenario_index])):
        raise ValueError("response-tilt nominal grid or fit mask differs")
    preview_path = Path(nominal.inputs["preview_config"]["path"])
    preview = load_m1_simulation_preview_config(preview_path)
    source_grid = np.linspace(
        preview.config.source_wavelength_min_nm * 1e-9,
        preview.config.source_wavelength_max_nm * 1e-9,
        int(nominal.manifest["source_grid_points_fine"]),
        dtype=np.float64,
    )
    shape = _source_continuum_shape(
        source_grid, nominal.config.background_slope_fraction
    )
    arm_records: list[dict[str, Any]] = [{
        "arm": "matched", "response_tilt_fraction": 0.0,
        "fit_mask_relative_l2_source_unit_from_matched": 0.0,
    }]
    models: dict[str, GeneralSpectrometerModel] = {}
    units: dict[str, FloatArray] = {"matched": nominal.unit}
    for item in config.alternative_arms:
        model = response_tilt_model(nominal.model, item.response_tilt_fraction)
        unit = _source_unit_for_response(
            model, source_grid, shape,
            max_truncated_mass_fraction=preview.config.max_ilsf_truncated_mass_fraction,
        )
        relative_l2 = float(np.linalg.norm((unit - nominal.unit)[fit_mask])
                            / np.linalg.norm(nominal.unit[fit_mask]))
        if not np.isfinite(relative_l2) or relative_l2 <= 0.0:
            raise ValueError("response-tilt arm has no source-unit contrast on fit pixels")
        models[item.arm] = model
        units[item.arm] = unit
        arm_records.append({
            "arm": item.arm, "response_tilt_fraction": item.response_tilt_fraction,
            "fit_mask_relative_l2_source_unit_from_matched": relative_l2,
        })
    atomic = load_atomic_snapshot(nominal.inputs["atomic_snapshot"]["path"])
    selection = load_line_selection(nominal.inputs["line_selection"]["path"])
    transitions = match_line_selection(atomic.snapshot, selection)
    centers = [transition.wavelength_nm * 1e-9 for transition in transitions]
    operators = {arm: AffineResponseGaussianLineOperator.from_model(model, centers)
                 for arm, model in models.items()}
    spec = nominal.specs[scenario_index]
    truth = (
        float(spec.excitation_temperature_eV),
        float(spec.total_upper_column_density_m2),
        float(spec.intrinsic_gaussian_sigma_m),
        float(exposure["common_source_amplitude_W_m2_sr_m"]),
    )
    midpoint = int(np.argmin(np.abs(pixel - 0.5 * (pixel[0] + pixel[-1]))))
    unit_mid = float(nominal.unit[midpoint])
    if unit_mid <= 0.0:
        raise ValueError("response-tilt nominal midpoint source response is zero")
    peak = float(np.max(nominal.cpu[scenario_index]
                        - nominal.model.dark_rate_counts_s * nominal.model.exposure_s))
    lower_amp = nominal.config.background_amplitude_lower_peak_fraction * peak / unit_mid
    upper_amp = nominal.config.background_amplitude_upper_peak_fraction * peak / unit_mid
    lower = np.asarray((*nominal.config.lower_bounds, lower_amp), dtype=np.float64)
    upper = np.asarray((*nominal.config.upper_bounds, upper_amp), dtype=np.float64)
    starts = np.asarray([
        (*physical, truth[3] * multiplier)
        for physical, multiplier in zip(
            nominal.config.initial_points,
            nominal.config.initial_background_amplitude_multipliers,
            strict=True,
        )
    ], dtype=np.float64)
    matched = {int(row["replicate_index"]): row for row in exposure["fit_rows"]
               if row["label"] == "nominal" and row["arm"] == "fixed_ilsf"}
    rows: list[dict[str, Any]] = []
    attempts: list[dict[str, Any]] = []
    for replicate_index in config.fit_replicate_indices:
        prior = matched.get(replicate_index)
        if prior is None:
            raise ValueError("response-tilt matched saved fit is missing")
        rows.append({
            "replicate_index": replicate_index, "arm": "matched",
            "status": prior["status"], "estimated_physical": prior["estimated_physical"],
            "data_chi_square": prior["data_chi_square"],
            "successful_attempts": prior["successful_attempts"],
            "error_type": prior["error_type"], "error_message": prior["error_message"],
        })
        observed = sampled[1, replicate_index]
        sigma = (detector_count_standard_deviation_counts(observed, nominal.model)
                 if prior["status"] not in {"sample_failed", "saturated_fit_pixel"}
                 else None)
        for item in config.alternative_arms:
            prefix = {"replicate_index": replicate_index, "arm": item.arm}
            if sigma is None:
                rows.append({**prefix, "status": prior["status"],
                             "estimated_physical": None, "data_chi_square": None,
                             "successful_attempts": 0, "error_type": prior["error_type"],
                             "error_message": prior["error_message"]})
                continue
            operator = operators[item.arm]
            source_unit = units[item.arm][fit_mask]

            def forward(
                log_parameters: FloatArray,
                *,
                operator: AffineResponseGaussianLineOperator = operator,
                source_unit: FloatArray = source_unit,
            ) -> FloatArray:
                physical = np.exp(log_parameters)
                lines = atomic_m1_line_radiance(
                    atomic.snapshot, transitions,
                    excitation_temperature_eV=float(physical[0]),
                    total_upper_column_density_m2=float(physical[1]),
                )
                line_counts = operator.expected_linear_counts(
                    lines.integrated_line_radiance_W_m2_sr, float(physical[2])
                )
                return np.asarray(line_counts[fit_mask] + physical[3] * source_unit,
                                  dtype=np.float64)

            try:
                fit = fit_wls_multistart(
                    observed[fit_mask], sigma[fit_mask], forward,
                    initial_points=np.log(starts), parameter_scales=np.ones(4),
                    bounds=(np.log(lower), np.log(upper)),
                    relative_solution_tolerance=(
                        nominal.config.relative_solution_tolerance_in_log_space
                    ),
                )
                estimated: list[float] | None = None
                chi_square: float | None = None
                if fit.best_parameters is not None:
                    estimated = [float(x) for x in np.exp(fit.best_parameters)]
                    residual = (
                        forward(fit.best_parameters) - observed[fit_mask]
                    ) / sigma[fit_mask]
                    chi_square = float(residual @ residual)
                rows.append({
                    **prefix,
                    "status": (
                        "fit_failed" if estimated is None else
                        "boundary_limited" if fit.best_solution_on_boundary else "recovered"
                    ),
                    "estimated_physical": estimated,
                    "data_chi_square": chi_square,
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
    arm_order = ("matched", *(item.arm for item in config.alternative_arms))
    summary = summarize_paired_shape_errors(
        tuple(rows), truth_physical=truth,
        indices=config.fit_replicate_indices, arms=arm_order,
    )
    return BuiltM1ResponseTiltMismatch(
        root, file_sha256(exposure_path), config_file, file_sha256(config_file), config,
        nominal.directory, nominal.manifest_sha256, nominal.arrays_sha256,
        file_sha256(preview_path), scenario_id, truth, int(np.count_nonzero(fit_mask)),
        pixel, np.stack([units[arm] for arm in arm_order]), tuple(arm_records),
        tuple(rows), tuple(attempts), summary,
    )


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def _markdown(built: BuiltM1ResponseTiltMismatch, *, chinese: bool) -> str:
    n = len(built.config.fit_replicate_indices)
    if chinese:
        lines = [
            "# M1 波长响应倾斜失配：配对含噪曝光", "",
            f"0.10 nm ILSF 档，{n} 条相同的已保存曝光，生成响应为平坦单位曲线。",
            "仅在反演中切换响应端点的相对灵敏度；源连续谱和谱线均在响应后"
            "经过高斯 ILSF，背景幅度仍自由拟合。端点响应是模拟假设，不是仪器标定。", "",
            "| 反演响应 | 状态 | 激发温度误差中位数 | 柱密度 | 本征 σ | 背景幅度 | "
            "配对温度误差变化中位数 |",
            "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
        ]
    else:
        lines = [
            "# M1 wavelength-response tilt mismatch: paired noisy exposures", "",
            f"0.10 nm ILSF branch; {n} identical saved exposures generated "
            "with flat unit response.",
            "Only the fitted endpoint relative sensitivity changes. Source continuum "
            "and lines pass through response before Gaussian ILSF; background amplitude "
            "remains free. Endpoint curves are simulation assumptions, not calibrations.", "",
            "| Fitted response | States | Median abs. excitation-T error | Upper column | "
            "Intrinsic σ | Background amplitude | Median paired T-error change |",
            "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
        ]
    for record in built.arm_records:
        arm = record["arm"]
        item = built.summary["arms"][arm]
        status = ", ".join(f"{key}={value}" for key, value in item["status_counts"].items())
        errors = item["median_absolute_relative_error"]
        values = ["—"] * 4 if errors is None else [f"{100*x:.2f}%" for x in errors]
        delta = item["median_paired_delta_absolute_relative_error"]
        paired = "—" if delta is None else f"{100*delta[0]:+.2f} pp ({item['paired_count']})"
        lines.append(f"| {arm} ({record['response_tilt_fraction']:+.2f}) | {status} | "
                     + " | ".join(values) + f" | {paired} |")
    if chinese:
        lines.extend([
            "", "正倾斜表示短波端响应降低、长波端升高；负倾斜相反。"
            "触边估计仍计误差，无估计的行保留为空。配对差值只用两臂都有估计的曝光。"
            "激发温度不是电子温度。单场景、单种子的小批量结果不是实验精度。",
            "", "## 来源", "",
        ])
    else:
        lines.extend([
            "", "Positive tilt lowers short-wave sensitivity and raises long-wave sensitivity; "
            "negative tilt reverses this. Boundary estimates remain in errors; missing "
            "estimates stay null. Paired changes require estimates in both arms. Excitation "
            "temperature is not electron temperature. This single-scenario, single-seed "
            "small batch is not experimental precision.", "", "## Provenance", "",
        ])
    lines.extend([
        f"- `{built.exposure_directory}` (`{built.exposure_manifest_sha256}`)",
        f"- `{built.config_path}` (`{built.config_sha256}`)",
        f"- `{built.source_directory}` (`{built.source_manifest_sha256}`; "
        f"`{built.source_arrays_sha256}`)",
        f"- CPU-golden analytic-line relative L2 test tolerance: "
        f"`{CPU_GOLDEN_RELATIVE_L2_TOLERANCE}`",
    ])
    return "\n".join(lines) + "\n"


def _payload(built: BuiltM1ResponseTiltMismatch) -> dict[str, Any]:
    return {
        "schema_version": "1.0.0",
        "validation_status": "simulation_assumptions_only",
        "method": METHOD,
        "exposure_directory": str(built.exposure_directory),
        "exposure_manifest_sha256": built.exposure_manifest_sha256,
        "config_path": str(built.config_path),
        "config_sha256": built.config_sha256,
        "config": built.config.model_dump(mode="json"),
        "source_directory": str(built.source_directory),
        "source_manifest_sha256": built.source_manifest_sha256,
        "source_arrays_sha256": built.source_arrays_sha256,
        "preview_config_sha256": built.preview_config_sha256,
        "scenario_id": built.scenario_id,
        "truth_physical": list(built.truth_physical),
        "fit_pixel_count": built.fit_pixel_count,
        "arm_records": list(built.arm_records),
        "fit_rows": list(built.fit_rows),
        "fit_attempts": list(built.fit_attempts),
        "summary": built.summary,
        "affine_line_cpu_golden_relative_l2_tolerance": (
            CPU_GOLDEN_RELATIVE_L2_TOLERANCE
        ),
    }


def write_m1_response_tilt_mismatch(
    built: BuiltM1ResponseTiltMismatch, output_directory: str | Path,
) -> WrittenM1ResponseTiltMismatch:
    if (file_sha256(built.exposure_directory / "m1-width-background-exposures.manifest.json")
            != built.exposure_manifest_sha256
            or file_sha256(built.config_path) != built.config_sha256):
        raise ValueError("response-tilt input changed before write")
    root = Path(output_directory).resolve()
    if root.exists():
        raise FileExistsError(f"refusing to overwrite response-tilt artifact: {root}")
    root.mkdir(parents=True, exist_ok=False)
    arrays_path = root / ARRAYS_NAME
    np.savez_compressed(
        arrays_path, pixel_centers_m=built.pixel_centers_m,
        unit_source_background_signal_counts=built.source_units,
    )
    zh_path, en_path, manifest_path = root / ZH_NAME, root / EN_NAME, root / MANIFEST_NAME
    zh_path.write_text(_markdown(built, chinese=True), encoding="utf-8", newline="\n")
    en_path.write_text(_markdown(built, chinese=False), encoding="utf-8", newline="\n")
    payload = _payload(built)
    payload["arrays_file_sha256"] = file_sha256(arrays_path)
    payload["chinese_file_sha256"] = file_sha256(zh_path)
    payload["english_file_sha256"] = file_sha256(en_path)
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    manifest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2,
                                        allow_nan=False) + "\n", encoding="utf-8", newline="\n")
    return WrittenM1ResponseTiltMismatch(root, manifest_path, arrays_path, zh_path, en_path)


def validate_m1_response_tilt_mismatch(directory: str | Path) -> None:
    root = Path(directory).resolve()
    payload = json.loads((root / MANIFEST_NAME).read_text(encoding="utf-8"))
    checksum = payload.pop("content_sha256", None)
    if (payload.get("schema_version") != "1.0.0"
            or payload.get("validation_status") != "simulation_assumptions_only"
            or payload.get("method") != METHOD
            or checksum != "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
            or file_sha256(root / ARRAYS_NAME) != payload.get("arrays_file_sha256")
            or file_sha256(root / ZH_NAME) != payload.get("chinese_file_sha256")
            or file_sha256(root / EN_NAME) != payload.get("english_file_sha256")):
        raise ValueError("response-tilt manifest or report hash differs")
    rebuilt = build_m1_response_tilt_mismatch(
        payload["exposure_directory"], payload["config_path"]
    )
    expected = _payload(rebuilt)
    expected.update({
        "arrays_file_sha256": file_sha256(root / ARRAYS_NAME),
        "chinese_file_sha256": file_sha256(root / ZH_NAME),
        "english_file_sha256": file_sha256(root / EN_NAME),
    })
    with np.load(root / ARRAYS_NAME, allow_pickle=False) as arrays:
        valid_arrays = (
            set(arrays.files) == {
                "pixel_centers_m", "unit_source_background_signal_counts"
            }
            and np.array_equal(arrays["pixel_centers_m"], rebuilt.pixel_centers_m)
            and np.array_equal(
                arrays["unit_source_background_signal_counts"], rebuilt.source_units
            )
        )
    if (payload != json.loads(json.dumps(expected, allow_nan=False))
            or not valid_arrays
            or (root / ZH_NAME).read_text(encoding="utf-8") != _markdown(rebuilt, chinese=True)
            or (root / EN_NAME).read_text(encoding="utf-8") != _markdown(rebuilt, chinese=False)):
        raise ValueError("response-tilt artifact differs from source replay")

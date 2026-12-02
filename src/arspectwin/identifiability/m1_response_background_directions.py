"""Local spectral-direction comparison for response tilt and continuum slope."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import matplotlib
import numpy as np
import yaml
from numpy.typing import ArrayLike, NDArray
from pydantic import Field, model_validator

from arspectwin.atomic import (
    file_sha256,
    load_atomic_snapshot,
    load_line_selection,
    match_line_selection,
)
from arspectwin.infer.m1_counts import detector_count_standard_deviation_counts
from arspectwin.infer.m1_joint_backend_audit import RELATIVE_L2_TOLERANCE
from arspectwin.infer.m1_response_tilt_mismatch import response_tilt_model
from arspectwin.infer.m1_response_tilt_sweep import _load_source_artifact
from arspectwin.infer.m1_systematic_mismatch import _classify_mismatch, _load_source
from arspectwin.instrument import GaussianLineInstrumentOperator
from arspectwin.instrument.affine_response_lines import AffineResponseGaussianLineOperator
from arspectwin.schemas import StrictModel
from arspectwin.spectra import atomic_m1_line_radiance

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]
MANIFEST_NAME = "m1-response-background-directions.manifest.json"
ARRAYS_NAME = "m1-response-background-directions.npz"
FIGURE_NAME = "m1-response-background-directions.png"
ZH_NAME = "m1-response-background-directions.zh.md"
EN_NAME = "m1-response-background-directions.en.md"
METHOD = "local_weighted_direction_cosine_with_amplitude_and_full_fit_tangent_ablation"
NUISANCE_ORDER = (
    "log_excitation_temperature_eV", "log_total_upper_column_density_m2",
    "log_intrinsic_gaussian_sigma_m", "log_source_background_amplitude_W_m2_sr_m",
)
ABSORBED_RELATIVE_NORM_TOLERANCE = 1e-8
SVD_RELATIVE_RANK_TOLERANCE = 1e-10


class M1ResponseBackgroundDirectionsConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    study_id: str = Field(min_length=1)
    exposure_directory: Path
    response_artifact_directory: Path
    background_slope_low_source_directory: Path
    background_slope_high_source_directory: Path
    scenario_id: str = Field(min_length=1)
    response_step_fraction: float = Field(gt=0.0, lt=1.0)
    background_slope_low_fraction: float
    background_slope_high_fraction: float
    physical_log_step: float = Field(gt=0.0, lt=0.01)

    @model_validator(mode="after")
    def centered_background_step(self) -> M1ResponseBackgroundDirectionsConfig:
        low = self.background_slope_low_fraction
        high = self.background_slope_high_fraction
        if (not np.isfinite(low) or not np.isfinite(high)
                or not -1.0 < low < high < 1.0):
            raise ValueError("background-slope endpoints must be finite and ordered")
        return self


@dataclass(frozen=True)
class BuiltM1ResponseBackgroundDirections:
    config_path: Path
    config_sha256: str
    config: M1ResponseBackgroundDirectionsConfig
    input_records: tuple[dict[str, str], ...]
    truth_physical: tuple[float, float, float, float]
    fit_pixel_count: int
    baseline_fast_cpu_relative_l2: float
    pixel_centers_m: FloatArray
    fit_mask: BoolArray
    sigma_counts: FloatArray
    response_direction_counts_per_fraction: FloatArray
    background_direction_counts_per_fraction: FloatArray
    fit_tangent_counts_per_log_parameter: FloatArray
    metrics: dict[str, dict[str, Any]]


@dataclass(frozen=True)
class WrittenM1ResponseBackgroundDirections:
    directory: Path
    manifest_path: Path
    arrays_path: Path
    figure_path: Path
    chinese_path: Path
    english_path: Path


def compare_weighted_mismatch_directions(
    response_direction_counts: ArrayLike,
    background_direction_counts: ArrayLike,
    sigma_counts: ArrayLike,
    fit_mask: ArrayLike,
    fit_tangent_counts_per_log_parameter: ArrayLike,
) -> dict[str, dict[str, Any]]:
    """Compare two local derivatives in noise-whitened fit-pixel space.

    Projection ablations remove nothing, the source-amplitude tangent only, or the
    span of all four fit-parameter tangents. An absorbed signature has no angle.
    """
    response = np.asarray(response_direction_counts, dtype=np.float64)
    background = np.asarray(background_direction_counts, dtype=np.float64)
    sigma = np.asarray(sigma_counts, dtype=np.float64)
    mask = np.asarray(fit_mask, dtype=np.bool_)
    tangent = np.asarray(fit_tangent_counts_per_log_parameter, dtype=np.float64)
    n = response.size
    if (response.shape != (n,) or background.shape != (n,)
            or sigma.shape != (n,) or tangent.shape != (n, 4)
            or n < 5 or not np.all(np.isfinite(response))
            or not np.all(np.isfinite(background))
            or not np.all(np.isfinite(tangent))):
        raise ValueError("direction and fit-tangent arrays must be finite and aligned")
    if mask.shape != (n,) or np.count_nonzero(mask) < 5:
        raise ValueError("direction fit mask must select at least five pixels")
    if not np.all(np.isfinite(sigma)) or np.any(sigma <= 0.0):
        raise ValueError("direction sigma counts must be finite and positive")
    rw = response[mask] / sigma[mask]
    bw = background[mask] / sigma[mask]
    jw = tangent[mask] / sigma[mask, None]
    raw_response_norm = float(np.linalg.norm(rw))
    raw_background_norm = float(np.linalg.norm(bw))
    if raw_response_norm <= 0.0 or raw_background_norm <= 0.0:
        raise ValueError("weighted mismatch direction has zero norm")

    def one(indices: tuple[int, ...]) -> dict[str, Any]:
        rank = 0
        if indices:
            nuisance = jw[:, indices]
            norms = np.linalg.norm(nuisance, axis=0)
            nonzero = norms > 0.0
            if np.any(nonzero):
                unit_columns = nuisance[:, nonzero] / norms[nonzero]
                u, singular, _ = np.linalg.svd(unit_columns, full_matrices=False)
                rank = int(np.count_nonzero(
                    singular > singular[0] * SVD_RELATIVE_RANK_TOLERANCE
                ))
                basis = u[:, :rank]
                r = rw - basis @ (basis.T @ rw)
                b = bw - basis @ (basis.T @ bw)
            else:
                r, b = rw.copy(), bw.copy()
        else:
            r, b = rw.copy(), bw.copy()
        rnorm = float(np.linalg.norm(r))
        bnorm = float(np.linalg.norm(b))
        rretain = rnorm / raw_response_norm
        bretain = bnorm / raw_background_norm
        absorbed = (
            rretain <= ABSORBED_RELATIVE_NORM_TOLERANCE
            or bretain <= ABSORBED_RELATIVE_NORM_TOLERANCE
        )
        cosine = None if absorbed else float(np.clip((r @ b) / (rnorm * bnorm), -1.0, 1.0))
        angle = None if cosine is None else float(np.degrees(np.arccos(abs(cosine))))
        return {
            "status": (
                "signature_absorbed" if absorbed else
                "rank_deficient_nuisance" if rank < len(indices) else "ok"
            ),
            "nuisance_column_count": len(indices),
            "nuisance_rank": rank,
            "cosine": cosine,
            "absolute_cosine": None if cosine is None else abs(cosine),
            "acute_angle_deg": angle,
            "response_retained_norm_fraction": rretain,
            "background_retained_norm_fraction": bretain,
            "response_whitened_norm": rnorm,
            "background_whitened_norm": bnorm,
        }

    return {
        "raw": one(()),
        "amplitude_only": one((3,)),
        "all_fit_parameters": one((0, 1, 2, 3)),
    }


def load_m1_response_background_directions_config(
    path: str | Path,
) -> M1ResponseBackgroundDirectionsConfig:
    payload: Any = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("response-background directions config must be a YAML mapping")
    return M1ResponseBackgroundDirectionsConfig.model_validate(payload)


def _source_record(label: str, path: Path) -> dict[str, str]:
    return {"label": label, "path": str(path), "sha256": file_sha256(path)}


def build_m1_response_background_directions(
    config_path: str | Path,
) -> BuiltM1ResponseBackgroundDirections:
    config_file = Path(config_path).resolve()
    config = load_m1_response_background_directions_config(config_file)

    def resolved(relative: Path) -> Path:
        return (config_file.parent / relative).resolve()

    exposure_root = resolved(config.exposure_directory)
    response_root = resolved(config.response_artifact_directory)
    low_root = resolved(config.background_slope_low_source_directory)
    high_root = resolved(config.background_slope_high_source_directory)
    response_manifest, response_sha = _load_source_artifact(response_root)
    exposure_manifest_path = exposure_root / "m1-width-background-exposures.manifest.json"
    exposure = json.loads(exposure_manifest_path.read_text(encoding="utf-8"))
    exposure_arrays_path = exposure_root / "m1-width-background-exposures.npz"
    if (file_sha256(exposure_manifest_path) != response_manifest["exposure_manifest_sha256"]
            or file_sha256(exposure_arrays_path) != exposure["arrays_file_sha256"]
            or exposure["config"]["scenario_id"] != config.scenario_id):
        raise ValueError("direction exposure or scenario binding differs")
    nominal_record = next(item for item in exposure["source_records"]
                          if item["label"] == "nominal")
    nominal = _load_source(nominal_record["source_directory"])
    low = _load_source(low_root)
    high = _load_source(high_root)
    if (nominal.manifest_sha256 != nominal_record["manifest_sha256"]
            or nominal.arrays_sha256 != nominal_record["arrays_sha256"]
            or nominal.manifest_sha256 != response_manifest["source_manifest_sha256"]
            or low.config.background_slope_fraction != config.background_slope_low_fraction
            or high.config.background_slope_fraction != config.background_slope_high_fraction
            or not np.isclose(
                0.5 * (config.background_slope_low_fraction
                       + config.background_slope_high_fraction),
                nominal.config.background_slope_fraction, rtol=0.0, atol=1e-12,
            )):
        raise ValueError("direction nominal or background-slope source differs")
    baseline_assumptions = nominal.config.model_dump(
        mode="json", exclude={"ablation_id", "background_slope_fraction"}
    )
    fixed_inputs = (
        "preview_config", "atomic_snapshot", "line_selection", "instrument_config",
        "cpu_manifest", "cpu_arrays",
    )
    for alternative in (low, high):
        if (
            alternative.config.model_dump(
                mode="json", exclude={"ablation_id", "background_slope_fraction"}
            ) != baseline_assumptions
            or any(alternative.inputs[label]["sha256"] != nominal.inputs[label]["sha256"]
                   for label in fixed_inputs)
            or _classify_mismatch(
                nominal.model, alternative.model,
                nominal.config.background_slope_fraction,
                alternative.config.background_slope_fraction,
            ) != "background_slope"
            or not np.array_equal(alternative.pixel, nominal.pixel)
            or not np.array_equal(alternative.masks, nominal.masks)
            or not np.array_equal(alternative.cpu, nominal.cpu)
        ):
            raise ValueError("direction source differs beyond continuum slope")
    scenario_ids = [spec.scenario_id for spec in nominal.specs]
    scenario_index = scenario_ids.index(config.scenario_id)
    if any(source.manifest["rows"][scenario_index]["status"] != "compared"
           for source in (nominal, low, high)):
        raise ValueError("direction source scenario is unavailable")
    with np.load(exposure_arrays_path, allow_pickle=False) as arrays:
        fit_mask = np.asarray(arrays["fit_mask"], dtype=np.bool_)
        pixel = np.asarray(arrays["pixel_centers_m"], dtype=np.float64)
        expected = np.asarray(arrays["total_expected_counts"][1], dtype=np.float64)
    response_arrays_path = response_root / "m1-response-tilt-mismatch.npz"
    with np.load(response_arrays_path, allow_pickle=False) as arrays:
        response_units = np.asarray(
            arrays["unit_source_background_signal_counts"], dtype=np.float64
        )
        response_pixel = np.asarray(arrays["pixel_centers_m"], dtype=np.float64)
    records = response_manifest["arm_records"]
    tilt_by_arm = {float(record["response_tilt_fraction"]): index
                   for index, record in enumerate(records)}
    step = config.response_step_fraction
    if (len(tilt_by_arm) != len(records)
            or not {0.0, -step, step}.issubset(tilt_by_arm)
            or not np.array_equal(pixel, nominal.pixel)
            or not np.array_equal(pixel, response_pixel)
            or not np.array_equal(fit_mask, nominal.masks[scenario_index])
            or response_units.shape != (len(records), pixel.size)
            or not np.array_equal(response_units[tilt_by_arm[0.0]], nominal.unit)
            or not np.array_equal(
                expected, nominal.cpu[scenario_index]
                + float(exposure["common_source_amplitude_W_m2_sr_m"]) * nominal.unit
            )):
        raise ValueError("direction response-unit, pixel, or exposure geometry differs")
    # The response artifact may carry other levels; exact ±step and zero are required.
    # Discarding those other levels here does not discard samples or fit statuses.
    atomic = load_atomic_snapshot(nominal.inputs["atomic_snapshot"]["path"])
    selection = load_line_selection(nominal.inputs["line_selection"]["path"])
    transitions = match_line_selection(atomic.snapshot, selection)
    centers = [item.wavelength_nm * 1e-9 for item in transitions]
    spec = nominal.specs[scenario_index]
    temperature = float(spec.excitation_temperature_eV)
    column = float(spec.total_upper_column_density_m2)
    intrinsic = float(spec.intrinsic_gaussian_sigma_m)
    amplitude = float(exposure["common_source_amplitude_W_m2_sr_m"])
    truth = (temperature, column, intrinsic, amplitude)

    def line_counts(operator: Any, values: tuple[float, float, float]) -> FloatArray:
        line_radiance = atomic_m1_line_radiance(
            atomic.snapshot, transitions,
            excitation_temperature_eV=values[0],
            total_upper_column_density_m2=values[1],
        )
        return np.asarray(
            operator.expected_linear_counts(
                line_radiance.integrated_line_radiance_W_m2_sr, values[2]
            ), dtype=np.float64,
        )

    flat = GaussianLineInstrumentOperator.from_model(nominal.model, centers)
    flat_lines = line_counts(flat, (temperature, column, intrinsic))
    dark = nominal.model.dark_rate_counts_s * nominal.model.exposure_s
    cpu_signal = nominal.cpu[scenario_index] - dark
    fast_signal = flat_lines - dark
    relative_l2 = float(np.linalg.norm(fast_signal - cpu_signal)
                        / np.linalg.norm(cpu_signal))
    if relative_l2 > RELATIVE_L2_TOLERANCE:
        raise ValueError("direction fast baseline exceeds recorded CPU golden tolerance")
    plus = AffineResponseGaussianLineOperator.from_model(
        response_tilt_model(nominal.model, step), centers
    )
    minus = AffineResponseGaussianLineOperator.from_model(
        response_tilt_model(nominal.model, -step), centers
    )
    plus_counts = (line_counts(plus, (temperature, column, intrinsic))
                   + amplitude * response_units[tilt_by_arm[step]])
    minus_counts = (line_counts(minus, (temperature, column, intrinsic))
                    + amplitude * response_units[tilt_by_arm[-step]])
    response_direction = (plus_counts - minus_counts) / (2.0 * step)
    background_direction = amplitude * (high.unit - low.unit) / (
        config.background_slope_high_fraction - config.background_slope_low_fraction
    )
    tangent = np.empty((pixel.size, 4), dtype=np.float64)
    h = config.physical_log_step
    for index in range(3):
        high_values = [temperature, column, intrinsic]
        low_values = [temperature, column, intrinsic]
        high_values[index] *= float(np.exp(h))
        low_values[index] *= float(np.exp(-h))
        tangent[:, index] = (
            line_counts(flat, (high_values[0], high_values[1], high_values[2]))
            - line_counts(flat, (low_values[0], low_values[1], low_values[2]))
        ) / (2.0 * h)
    tangent[:, 3] = amplitude * nominal.unit
    sigma = detector_count_standard_deviation_counts(expected, nominal.model)
    metrics = compare_weighted_mismatch_directions(
        response_direction, background_direction, sigma, fit_mask, tangent
    )
    records_out = (
        _source_record("exposure_manifest", exposure_manifest_path),
        _source_record("exposure_arrays", exposure_arrays_path),
        {
            "label": "response_manifest",
            "path": str(response_root / "m1-response-tilt-mismatch.manifest.json"),
            "sha256": response_sha,
        },
        _source_record("response_arrays", response_arrays_path),
        _source_record("nominal_source_manifest", nominal.manifest_path),
        _source_record("nominal_source_arrays", nominal.arrays_path),
        _source_record("slope_low_source_manifest", low.manifest_path),
        _source_record("slope_low_source_arrays", low.arrays_path),
        _source_record("slope_high_source_manifest", high.manifest_path),
        _source_record("slope_high_source_arrays", high.arrays_path),
    )
    return BuiltM1ResponseBackgroundDirections(
        config_file, file_sha256(config_file), config, records_out, truth,
        int(np.count_nonzero(fit_mask)), relative_l2, pixel, fit_mask, sigma,
        response_direction, background_direction, tangent, metrics,
    )


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def _figure(built: BuiltM1ResponseBackgroundDirections, path: Path) -> None:
    names = ("Raw", "Amplitude removed", "All-fit tangent removed")
    modes = ("raw", "amplitude_only", "all_fit_parameters")
    angles = [built.metrics[mode]["acute_angle_deg"] for mode in modes]
    rkeep = [built.metrics[mode]["response_retained_norm_fraction"] for mode in modes]
    bkeep = [built.metrics[mode]["background_retained_norm_fraction"] for mode in modes]
    positions = np.arange(3)
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.2), layout="constrained")
    axes[0].bar(positions, [np.nan if x is None else x for x in angles], color="#1b4965")
    axes[0].set_ylim(0, 90)
    axes[0].set_ylabel("Acute separation angle (degrees)")
    axes[1].bar(positions - 0.17, rkeep, width=0.34, color="#2a9d8f",
                label="Response tilt")
    axes[1].bar(positions + 0.17, bkeep, width=0.34, color="#e76f51",
                label="Background slope")
    axes[1].set_ylim(0, 1.05)
    axes[1].set_ylabel("Retained whitened norm fraction")
    axes[1].legend(fontsize=8)
    for axis in axes:
        axis.set_xticks(positions, names, rotation=20, ha="right")
        axis.grid(axis="y", alpha=0.2)
    fig.suptitle("Local simulated mismatch directions; same fit pixels and count weights")
    fig.savefig(path, dpi=170)
    plt.close(fig)


def _markdown(built: BuiltM1ResponseBackgroundDirections, *, chinese: bool) -> str:
    if chinese:
        lines = [
            "# M1 响应倾斜与背景斜率的局部谱形方向", "",
            "在同一参考模拟真值、同一拟合像素和按期望计数构造的噪声权重下，"
            "使用中心差分比较相对响应倾斜与源连续谱斜率的谱形变化。"
            "先不投影，再去除自由背景幅度方向，最后去除四个拟合参数的局部切空间。"
            "角度取 |余弦| 的锐角：0° 表示两方向平行或反平行，90° 表示正交。", "",
            "| 投影方式 | 状态 | 锐角 | 响应方向剩余范数 | 背景方向剩余范数 |",
            "| --- | --- | ---: | ---: | ---: |",
        ]
    else:
        lines = [
            "# Local spectral directions of M1 response tilt and continuum slope", "",
            "At one reference simulation truth, identical fit pixels and expected-count "
            "noise weights, central differences compare relative-response tilt and source-"
            "continuum slope. We inspect raw directions, remove the free background-amplitude "
            "direction, then remove the local span of all four fitted parameters. The angle "
            "uses |cosine|: 0° means parallel or antiparallel; 90° means orthogonal.", "",
            "| Projection | Status | Acute angle | Response norm retained | "
            "Background norm retained |",
            "| --- | --- | ---: | ---: | ---: |",
        ]
    labels = (
        ("raw", "原始" if chinese else "Raw"),
        ("amplitude_only", "去背景幅度" if chinese else "Amplitude removed"),
        ("all_fit_parameters", "去四参数切空间" if chinese else "All-fit tangent removed"),
    )
    for mode, label in labels:
        item = built.metrics[mode]
        angle = "—" if item["acute_angle_deg"] is None else f"{item['acute_angle_deg']:.2f}°"
        lines.append(
            f"| {label} | `{item['status']}` | {angle} | "
            f"{100*item['response_retained_norm_fraction']:.2f}% | "
            f"{100*item['background_retained_norm_fraction']:.2f}% |"
        )
    if chinese:
        lines.extend([
            "", "剩余范数很小意味着该失配方向容易被现有拟合参数吸收；"
            "若任一方向被完全吸收，角度留空，不能误报为正交。"
            "这是单一真值附近的局部线性几何，不是联合非线性反演的唯一性证明。"
            "激发温度不是电子温度。", "", "## 来源与数值条件", "",
        ])
    else:
        lines.extend([
            "", "A small retained norm means the mismatch can be absorbed by existing "
            "fit parameters. If either signature is absorbed, the angle is null rather "
            "than falsely orthogonal. This is local linear geometry near one truth, not "
            "a proof of unique joint nonlinear recovery. Excitation temperature is not "
            "electron temperature.", "", "## Provenance and numerical conditions", "",
        ])
    lines.extend([
        f"- response central step: ±{built.config.response_step_fraction}; "
        f"background slope endpoints: {built.config.background_slope_low_fraction}, "
        f"{built.config.background_slope_high_fraction}",
        f"- physical log-parameter finite-difference step: {built.config.physical_log_step}",
        f"- fit pixels: {built.fit_pixel_count}; flat fast/CPU line relative L2: "
        f"{built.baseline_fast_cpu_relative_l2:.6g} "
        f"(limit {RELATIVE_L2_TOLERANCE})",
        f"- `{built.config_path}` (`{built.config_sha256}`)",
    ])
    lines.extend(f"- `{item['label']}`: `{item['path']}` (`{item['sha256']}`)"
                 for item in built.input_records)
    return "\n".join(lines) + "\n"


def _payload(built: BuiltM1ResponseBackgroundDirections) -> dict[str, Any]:
    return {
        "schema_version": "1.0.0",
        "validation_status": "simulation_assumptions_only",
        "method": METHOD,
        "config_path": str(built.config_path),
        "config_sha256": built.config_sha256,
        "config": built.config.model_dump(mode="json"),
        "input_records": list(built.input_records),
        "truth_physical": list(built.truth_physical),
        "fit_pixel_count": built.fit_pixel_count,
        "fit_tangent_parameter_order": list(NUISANCE_ORDER),
        "baseline_fast_cpu_relative_l2": built.baseline_fast_cpu_relative_l2,
        "baseline_fast_cpu_relative_l2_tolerance": RELATIVE_L2_TOLERANCE,
        "absorbed_relative_norm_tolerance": ABSORBED_RELATIVE_NORM_TOLERANCE,
        "svd_relative_rank_tolerance": SVD_RELATIVE_RANK_TOLERANCE,
        "metrics": built.metrics,
    }


def write_m1_response_background_directions(
    built: BuiltM1ResponseBackgroundDirections, output_directory: str | Path,
) -> WrittenM1ResponseBackgroundDirections:
    if (file_sha256(built.config_path) != built.config_sha256
            or any(file_sha256(item["path"]) != item["sha256"]
                   for item in built.input_records)):
        raise ValueError("response-background direction input changed before write")
    root = Path(output_directory).resolve()
    if root.exists():
        raise FileExistsError(f"refusing to overwrite direction artifact: {root}")
    root.mkdir(parents=True, exist_ok=False)
    arrays_path = root / ARRAYS_NAME
    np.savez_compressed(
        arrays_path, pixel_centers_m=built.pixel_centers_m, fit_mask=built.fit_mask,
        sigma_counts=built.sigma_counts,
        response_direction_counts_per_fraction=built.response_direction_counts_per_fraction,
        background_direction_counts_per_fraction=(
            built.background_direction_counts_per_fraction
        ),
        fit_tangent_counts_per_log_parameter=built.fit_tangent_counts_per_log_parameter,
    )
    figure_path, zh_path, en_path, manifest_path = (
        root / FIGURE_NAME, root / ZH_NAME, root / EN_NAME, root / MANIFEST_NAME
    )
    _figure(built, figure_path)
    zh_path.write_text(_markdown(built, chinese=True), encoding="utf-8", newline="\n")
    en_path.write_text(_markdown(built, chinese=False), encoding="utf-8", newline="\n")
    payload = _payload(built)
    payload["arrays_file_sha256"] = file_sha256(arrays_path)
    payload["figure_file_sha256"] = file_sha256(figure_path)
    payload["chinese_file_sha256"] = file_sha256(zh_path)
    payload["english_file_sha256"] = file_sha256(en_path)
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    manifest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2,
                                        allow_nan=False) + "\n", encoding="utf-8", newline="\n")
    return WrittenM1ResponseBackgroundDirections(
        root, manifest_path, arrays_path, figure_path, zh_path, en_path
    )


def validate_m1_response_background_directions(directory: str | Path) -> None:
    root = Path(directory).resolve()
    payload = json.loads((root / MANIFEST_NAME).read_text(encoding="utf-8"))
    checksum = payload.pop("content_sha256", None)
    if (payload.get("schema_version") != "1.0.0"
            or payload.get("validation_status") != "simulation_assumptions_only"
            or payload.get("method") != METHOD
            or checksum != "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
            or file_sha256(root / ARRAYS_NAME) != payload.get("arrays_file_sha256")
            or file_sha256(root / FIGURE_NAME) != payload.get("figure_file_sha256")
            or file_sha256(root / ZH_NAME) != payload.get("chinese_file_sha256")
            or file_sha256(root / EN_NAME) != payload.get("english_file_sha256")):
        raise ValueError("response-background direction manifest or output hash differs")
    rebuilt = build_m1_response_background_directions(payload["config_path"])
    expected = _payload(rebuilt)
    expected.update({
        "arrays_file_sha256": file_sha256(root / ARRAYS_NAME),
        "figure_file_sha256": file_sha256(root / FIGURE_NAME),
        "chinese_file_sha256": file_sha256(root / ZH_NAME),
        "english_file_sha256": file_sha256(root / EN_NAME),
    })
    arrays_expected = {
        "pixel_centers_m": rebuilt.pixel_centers_m,
        "fit_mask": rebuilt.fit_mask,
        "sigma_counts": rebuilt.sigma_counts,
        "response_direction_counts_per_fraction": (
            rebuilt.response_direction_counts_per_fraction
        ),
        "background_direction_counts_per_fraction": (
            rebuilt.background_direction_counts_per_fraction
        ),
        "fit_tangent_counts_per_log_parameter": rebuilt.fit_tangent_counts_per_log_parameter,
    }
    with np.load(root / ARRAYS_NAME, allow_pickle=False) as arrays:
        valid_arrays = set(arrays.files) == set(arrays_expected) and all(
            np.array_equal(arrays[key], value) for key, value in arrays_expected.items()
        )
    if (payload != json.loads(json.dumps(expected, allow_nan=False))
            or not valid_arrays
            or (root / ZH_NAME).read_text(encoding="utf-8") != _markdown(rebuilt, chinese=True)
            or (root / EN_NAME).read_text(encoding="utf-8") != _markdown(rebuilt, chinese=False)):
        raise ValueError("response-background directions differ from source replay")

"""Background-aware noisy exposures and limited width-fit handoff from a saved report."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import matplotlib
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
from arspectwin.infer.m1_constrained_width import fit_m1_constrained_width
from arspectwin.infer.m1_counts import detector_count_standard_deviation_counts
from arspectwin.infer.m1_systematic_mismatch import _classify_mismatch, _load_source
from arspectwin.infer.m1_width_ablation_report import validate_m1_width_ablation_report
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_ilsf_noisy_ensemble import (
    LABELS,
    NoiseMode,
    SampledIlsfEnsemble,
    sample_ilsf_ensemble,
)

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]
MANIFEST_NAME = "m1-width-background-exposures.manifest.json"
ARRAYS_NAME = "m1-width-background-exposures.npz"
FIGURE_NAME = "m1-width-background-exposures.png"
METHOD = "saved_cpu_width_truth_plus_common_source_amplitude_noise_and_representative_fit"
CASE_ORDER = ("ilsf_fwhm_0.09nm", "control", "ilsf_fwhm_0.11nm")
FitArm = Literal["fixed_ilsf", "no_constraint"]
ARMS: tuple[FitArm, FitArm] = ("fixed_ilsf", "no_constraint")


class M1WidthBackgroundExposureConfig(StrictModel):
    schema_version: Literal["1.0.0", "1.1.0"]
    ensemble_id: str = Field(min_length=1)
    scenario_id: str = Field(min_length=1)
    noise_mode: NoiseMode
    seed: int = Field(ge=0, le=2**32 - 1)
    replicates_per_width: int = Field(ge=1, le=64)
    fit_replicate_index: int | None = Field(default=None, ge=0)
    fit_replicate_indices: tuple[int, ...] | None = None

    @model_validator(mode="after")
    def selected_draw_exists(self) -> M1WidthBackgroundExposureConfig:
        if self.schema_version == "1.0.0":
            if self.fit_replicate_index is None or self.fit_replicate_indices is not None:
                raise ValueError("1.0.0 requires one fit replicate index")
            if self.fit_replicate_index >= self.replicates_per_width:
                raise ValueError("fit replicate index must be less than replicate count")
        else:
            indices = self.fit_replicate_indices
            if self.fit_replicate_index is not None or not indices:
                raise ValueError("1.1.0 requires explicit fit replicate indices")
            if any(index < 0 for index in indices) or tuple(sorted(set(indices))) != indices:
                raise ValueError("fit replicate indices must be strictly increasing")
            if indices[-1] >= self.replicates_per_width:
                raise ValueError("fit replicate index must be less than replicate count")
        return self

    @property
    def selected_fit_indices(self) -> tuple[int, ...]:
        if self.schema_version == "1.0.0":
            assert self.fit_replicate_index is not None
            return (self.fit_replicate_index,)
        assert self.fit_replicate_indices is not None
        return self.fit_replicate_indices


@dataclass(frozen=True)
class BuiltM1WidthBackgroundExposures:
    report_directory: Path
    report_manifest_sha256: str
    config_path: Path
    config_sha256: str
    config: M1WidthBackgroundExposureConfig
    source_records: tuple[dict[str, str], ...]
    amplitude_reference_W_m2_sr_m: float
    pixel_centers_m: FloatArray
    fit_mask: BoolArray
    line_counts: FloatArray
    background_counts: FloatArray
    expected_counts: FloatArray
    sampled: SampledIlsfEnsemble
    fit_rows: tuple[dict[str, Any], ...]
    fit_attempts: tuple[dict[str, Any], ...]
    focus_wavelength_m: float
    ilsf_fwhm_m: tuple[float, float, float]


@dataclass(frozen=True)
class WrittenM1WidthBackgroundExposures:
    directory: Path
    manifest_path: Path
    arrays_path: Path
    figure_path: Path


def load_m1_width_background_exposure_config(
    path: str | Path,
) -> M1WidthBackgroundExposureConfig:
    value: Any = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("width-background exposure config must be a YAML mapping")
    return M1WidthBackgroundExposureConfig.model_validate(value)


def compose_background_counts(
    cpu_line_counts: FloatArray, unit_background_counts: FloatArray,
    amplitude_W_m2_sr_m: float,
) -> tuple[FloatArray, FloatArray]:
    """Apply one source-radiance amplitude to all three ILSF responses."""
    cpu = np.asarray(cpu_line_counts, dtype=np.float64)
    unit = np.asarray(unit_background_counts, dtype=np.float64)
    if cpu.ndim != 2 or cpu.shape[0] != 3 or cpu.shape[1] < 2 or unit.shape != cpu.shape:
        raise ValueError("width-background CPU and unit arrays must share a 3-by-pixel shape")
    if (not np.all(np.isfinite(cpu)) or not np.all(np.isfinite(unit))
            or np.any(cpu < 0.0) or np.any(unit < 0.0)):
        raise ValueError("width-background input counts must be finite and nonnegative")
    if not np.isfinite(amplitude_W_m2_sr_m) or amplitude_W_m2_sr_m <= 0.0:
        raise ValueError("width-background source amplitude must be positive")
    background = amplitude_W_m2_sr_m * unit
    return background, cpu + background


def summarize_fit_statuses(
    rows: tuple[dict[str, Any], ...],
) -> dict[str, dict[str, dict[str, int]]]:
    """Count every selected fit outcome, including blocked and failed rows."""
    return {
        label: {
            arm: dict(sorted(Counter(
                str(row["status"]) for row in rows
                if row["label"] == label and row["arm"] == arm
            ).items()))
            for arm in ARMS
        }
        for label in LABELS
    }


def _source_record(label: str, source: Any) -> dict[str, str]:
    return {
        "label": label,
        "source_directory": str(source.directory),
        "manifest_sha256": source.manifest_sha256,
        "arrays_sha256": source.arrays_sha256,
    }


def _fit_representatives(
    sampled: SampledIlsfEnsemble,
    config: M1WidthBackgroundExposureConfig,
    nominal: Any,
    truths: tuple[Any, ...],
    reference_amplitude: float,
    scenario_indices: tuple[int, int, int],
    fit_mask: BoolArray,
) -> tuple[tuple[dict[str, Any], ...], tuple[dict[str, Any], ...]]:
    atomic = load_atomic_snapshot(nominal.inputs["atomic_snapshot"]["path"])
    selection = load_line_selection(nominal.inputs["line_selection"]["path"])
    transitions = match_line_selection(atomic.snapshot, selection)
    rows: list[dict[str, Any]] = []
    attempts: list[dict[str, Any]] = []
    midpoint = int(np.argmin(np.abs(nominal.pixel - 0.5 * (
        nominal.pixel[0] + nominal.pixel[-1]
    ))))
    unit_mid = float(nominal.unit[midpoint])
    if unit_mid <= 0.0:
        raise ValueError("width-background nominal source unit midpoint is zero")
    for width_index, (label, truth, source_index) in enumerate(zip(
        LABELS, truths, scenario_indices, strict=True
    )):
        peak = float(np.max(
            truth.cpu[source_index]
            - nominal.model.dark_rate_counts_s * nominal.model.exposure_s
        ))
        lower_amp = nominal.config.background_amplitude_lower_peak_fraction * peak / unit_mid
        upper_amp = nominal.config.background_amplitude_upper_peak_fraction * peak / unit_mid
        starts_amp = reference_amplitude * np.asarray(
            nominal.config.initial_background_amplitude_multipliers, dtype=np.float64
        )
        starts3 = np.asarray(nominal.config.initial_points, dtype=np.float64)
        starts4 = tuple(
            (float(row[0]), float(row[1]), float(row[2]), float(starts_amp[index]))
            for index, row in enumerate(starts3)
        )
        for replicate_index in config.selected_fit_indices:
            sample_row = sampled.rows[
                width_index * config.replicates_per_width + replicate_index
            ]
            observed = sampled.sampled_counts[width_index, replicate_index]
            count = int(np.count_nonzero(fit_mask))
            blocked: str | None = None
            if sample_row["status"] == "failed":
                blocked = "sample_failed"
            elif np.any(observed[fit_mask] >= nominal.model.full_well_counts):
                blocked = "saturated_fit_pixel"
            for arm in ARMS:
                prefix: dict[str, Any] = {
                    "label": label, "replicate_index": replicate_index,
                    "arm": arm, "fit_pixel_count": count,
                }
                if blocked is not None:
                    rows.append({**prefix, "status": blocked, "successful_attempts": 0,
                                 "data_chi_square": None, "estimated_physical": None,
                                 "fitted_ilsf_fwhm_m": None,
                                 "error_type": sample_row["error_type"],
                                 "error_message": sample_row["error_message"]})
                    continue
                try:
                    result = fit_m1_constrained_width(
                        mode=arm,
                        snapshot=atomic.snapshot,
                        transitions=transitions,
                        instrument=nominal.model,
                        observed_counts=observed,
                        standard_deviation_counts=detector_count_standard_deviation_counts(
                            observed, nominal.model
                        ),
                        fit_mask=fit_mask,
                        source_background_unit_counts=nominal.unit,
                        lower_bounds=(*nominal.config.lower_bounds, lower_amp),
                        upper_bounds=(*nominal.config.upper_bounds, upper_amp),
                        initial_points=starts4,
                        minimum_fit_pixels=nominal.config.minimum_fit_pixels,
                        relative_solution_tolerance_in_log_space=(
                            nominal.config.relative_solution_tolerance_in_log_space
                        ),
                    )
                    rows.append({
                        **prefix, "status": result.status,
                        "successful_attempts": result.successful_attempts,
                        "data_chi_square": result.data_chi_square,
                        "estimated_physical": result.estimated_physical,
                        "fitted_ilsf_fwhm_m": result.ilsf_fwhm_m,
                        "error_type": None, "error_message": None,
                    })
                    for attempt_index, attempt in enumerate(result.attempts):
                        attempts.append({
                            "label": label, "replicate_index": replicate_index,
                            "arm": arm, "attempt_index": attempt_index,
                            "status": attempt.status.value,
                            "initial_log_parameters": tuple(
                                float(x) for x in attempt.initial_parameters
                            ),
                            "fitted_log_parameters": (
                                tuple(float(x) for x in attempt.parameters)
                                if attempt.parameters is not None else None
                            ),
                            "objective": attempt.objective,
                            "evaluations": attempt.evaluations,
                            "error_type": attempt.error_type,
                            "error_message": attempt.error_message,
                        })
                except Exception as error:
                    rows.append({**prefix, "status": "fit_exception", "successful_attempts": 0,
                                 "data_chi_square": None, "estimated_physical": None,
                                 "fitted_ilsf_fwhm_m": None,
                                 "error_type": type(error).__name__,
                                 "error_message": str(error)})
    return tuple(rows), tuple(attempts)


def build_m1_width_background_exposures(
    width_report_directory: str | Path,
    config_path: str | Path,
) -> BuiltM1WidthBackgroundExposures:
    report_root = Path(width_report_directory).resolve()
    config_file = Path(config_path).resolve()
    validate_m1_width_ablation_report(report_root)
    config = load_m1_width_background_exposure_config(config_file)
    report_manifest = report_root / "m1-width-ablation.manifest.json"
    report = json.loads(report_manifest.read_text(encoding="utf-8"))
    if (report["case_ids"] != ["control", CASE_ORDER[0], CASE_ORDER[2]]
            or report["arm_order"] != list(ARMS)
            or config.scenario_id not in report["scenario_ids"]):
        raise ValueError("width-background report case, arm, or scenario topology differs")
    selected = report["scenario_ids"].index(config.scenario_id)
    input_files = {item["label"]: item for item in report["input_files"]}
    nominal = _load_source(Path(input_files["nominal_source_manifest"]["path"]).parent)
    reference = _load_source(Path(input_files["amplitude_reference_manifest"]["path"]).parent)
    truths = tuple(_load_source(Path(input_files[f"truth_manifest_{case}"]["path"]).parent)
                   for case in CASE_ORDER)
    source_records = tuple(_source_record(label, source) for label, source in zip(
        LABELS, truths, strict=True
    ))
    reference_rows = {row["scenario_id"]: row for row in reference.manifest["rows"]}
    reference_row = reference_rows[config.scenario_id]
    if reference_row["status"] != "compared":
        raise ValueError("width-background amplitude reference is unavailable")
    amplitude = float(reference_row["source_amplitude_W_m2_sr_m"])
    indices: list[int] = []
    for truth in truths:
        spec_ids = [spec.scenario_id for spec in truth.specs]
        index = spec_ids.index(config.scenario_id)
        indices.append(index)
        if (truth.manifest["rows"][index]["status"] != "compared"
                or not np.array_equal(truth.pixel, nominal.pixel)
                or _classify_mismatch(
                    nominal.model, truth.model,
                    nominal.config.background_slope_fraction,
                    truth.config.background_slope_fraction,
                ) not in {"control", "ilsf_fwhm"}):
            raise ValueError("width-background truth source differs beyond ILSF width")
    scenario_indices = (indices[0], indices[1], indices[2])
    cpu = np.stack([source.cpu[index] for source, index in zip(
        truths, scenario_indices, strict=True
    )])
    unit = np.stack([source.unit for source in truths])
    background, expected = compose_background_counts(cpu, unit, amplitude)
    with np.load(report_root / "m1-width-ablation.npz", allow_pickle=False) as arrays:
        source_expected = np.asarray(arrays["observed_expected_counts"], dtype=np.float64)
        masks = np.asarray(arrays["fit_masks"], dtype=np.bool_)
    if (not np.array_equal(expected, source_expected[[1, 0, 2], selected, :])
            or not np.array_equal(nominal.pixel, truths[1].pixel)
            or not np.array_equal(masks[selected], truths[1].masks[scenario_indices[1]])):
        raise ValueError("width-background sum or fit mask differs from saved width report")
    fit_mask = masks[selected]
    sampled = sample_ilsf_ensemble(
        expected, tuple(source.model for source in truths), config.noise_mode,
        seed=config.seed, replicates_per_width=config.replicates_per_width,
    )
    fit_rows, attempts = _fit_representatives(
        sampled, config, nominal, truths, amplitude, scenario_indices, fit_mask,
    )
    focus = float(nominal.pixel[np.argmax(cpu[1])])
    widths = tuple(float(source.model.ilsf_fwhm_m[0]) for source in truths)
    return BuiltM1WidthBackgroundExposures(
        report_root, file_sha256(report_manifest), config_file, file_sha256(config_file),
        config, source_records, amplitude, nominal.pixel, fit_mask, cpu, background,
        expected, sampled, fit_rows, attempts, focus,
        (widths[0], widths[1], widths[2]),
    )


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def _figure(built: BuiltM1WidthBackgroundExposures, path: Path) -> None:
    x = built.pixel_centers_m * 1e9
    focus_nm = built.focus_wavelength_m * 1e9
    selected = np.abs(x - focus_nm) <= 1.5
    colors = ("#1f77b4", "#ff7f0e", "#2ca02c")
    fig, axes = plt.subplots(3, 1, figsize=(9.2, 8.1), sharex=True, layout="constrained")
    for index, color in enumerate(colors):
        width_nm = built.ilsf_fwhm_m[index] * 1e9
        axes[0].plot(x[selected], built.expected_counts[index, selected], color=color,
                     label=f"{width_nm:.2f} nm total")
        if index == 1:
            axes[0].plot(x[selected], built.line_counts[index, selected], color="0.4",
                         linestyle="--", label="0.10 nm lines only")
        representative_index = built.config.selected_fit_indices[0]
        row = built.sampled.rows[index * built.config.replicates_per_width
                                 + representative_index]
        if row["status"] != "failed":
            sample = built.sampled.sampled_counts[index, representative_index]
            axes[1].plot(x[selected], sample[selected], color=color,
                         label=f"{width_nm:.2f} nm sample")
            axes[2].plot(x[selected], sample[selected] - built.expected_counts[index, selected],
                         color=color, label=f"{width_nm:.2f} nm residual")
    axes[0].set_ylabel("Expected counts / pixel")
    axes[1].set_ylabel("One sampled exposure (counts)")
    axes[2].axhline(0.0, color="0.5", linewidth=0.8)
    axes[2].set_ylabel("Sample - own expectation")
    axes[2].set_xlabel("Air wavelength (nm)")
    for axis in axes:
        axis.legend()
    fig.suptitle(f"Common source-background amplitude; width contrast near {focus_nm:.3f} nm")
    fig.savefig(path, dpi=170)
    plt.close(fig)


def write_m1_width_background_exposures(
    built: BuiltM1WidthBackgroundExposures, output_directory: str | Path,
) -> WrittenM1WidthBackgroundExposures:
    if (file_sha256(built.report_directory / "m1-width-ablation.manifest.json")
            != built.report_manifest_sha256
            or file_sha256(built.config_path) != built.config_sha256):
        raise ValueError("width-background input changed before write")
    root = Path(output_directory).resolve()
    if root.exists():
        raise FileExistsError(f"refusing to overwrite width-background exposures: {root}")
    root.mkdir(parents=True, exist_ok=False)
    arrays_path, manifest_path, figure_path = (
        root / ARRAYS_NAME, root / MANIFEST_NAME, root / FIGURE_NAME
    )
    np.savez_compressed(
        arrays_path, pixel_centers_m=built.pixel_centers_m, fit_mask=built.fit_mask,
        line_expected_counts=built.line_counts,
        source_background_expected_counts=built.background_counts,
        total_expected_counts=built.expected_counts,
        sampled_counts=built.sampled.sampled_counts,
    )
    _figure(built, figure_path)
    sample_statuses = {
        label: dict(sorted(Counter(
            str(row["status"]) for row in built.sampled.rows if row["label"] == label
        ).items())) for label in LABELS
    }
    payload: dict[str, Any] = {
        "schema_version": "1.0.0",
        "validation_status": "simulation_assumptions_only",
        "method": METHOD,
        "interpretation": "background_aware_simulation_not_experimental_width_validation",
        "width_report_directory": str(built.report_directory),
        "width_report_manifest_sha256": built.report_manifest_sha256,
        "config_path": str(built.config_path), "config_sha256": built.config_sha256,
        "config": built.config.model_dump(mode="json", exclude_none=True),
        "stream_rule": "SeedSequence([seed,width_index,replicate_index]); independent streams",
        "label_order": list(LABELS),
        "source_records": list(built.source_records),
        "common_source_amplitude_W_m2_sr_m": built.amplitude_reference_W_m2_sr_m,
        "focus_wavelength_m": built.focus_wavelength_m,
        "ilsf_fwhm_m": list(built.ilsf_fwhm_m),
        "sample_status_counts": sample_statuses,
        "sample_rows": list(built.sampled.rows),
        "fit_rows": list(built.fit_rows),
        "fit_attempts": list(built.fit_attempts),
        "arrays_file_sha256": file_sha256(arrays_path),
        "figure_file_sha256": file_sha256(figure_path),
    }
    if built.config.schema_version == "1.1.0":
        payload["fit_status_counts"] = summarize_fit_statuses(built.fit_rows)
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    manifest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2,
                                        allow_nan=False) + "\n", encoding="utf-8", newline="\n")
    return WrittenM1WidthBackgroundExposures(root, manifest_path, arrays_path, figure_path)


def validate_m1_width_background_exposures(directory: str | Path) -> None:
    root = Path(directory).resolve()
    payload = json.loads((root / MANIFEST_NAME).read_text(encoding="utf-8"))
    checksum = payload.pop("content_sha256", None)
    if (payload.get("schema_version") != "1.0.0"
            or payload.get("validation_status") != "simulation_assumptions_only"
            or payload.get("method") != METHOD
            or payload.get("interpretation")
            != "background_aware_simulation_not_experimental_width_validation"
            or payload.get("stream_rule")
            != "SeedSequence([seed,width_index,replicate_index]); independent streams"
            or checksum != "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
            or file_sha256(root / ARRAYS_NAME) != payload.get("arrays_file_sha256")
            or file_sha256(root / FIGURE_NAME) != payload.get("figure_file_sha256")):
        raise ValueError("width-background artifact manifest or file hash differs")
    rebuilt = build_m1_width_background_exposures(
        payload["width_report_directory"], payload["config_path"]
    )
    sample_statuses = {
        label: dict(sorted(Counter(
            str(row["status"]) for row in rebuilt.sampled.rows if row["label"] == label
        ).items())) for label in LABELS
    }
    expected_fields = {
        "width_report_directory": str(rebuilt.report_directory),
        "width_report_manifest_sha256": rebuilt.report_manifest_sha256,
        "config_path": str(rebuilt.config_path), "config_sha256": rebuilt.config_sha256,
        "config": rebuilt.config.model_dump(mode="json", exclude_none=True),
        "label_order": list(LABELS),
        "source_records": list(rebuilt.source_records),
        "common_source_amplitude_W_m2_sr_m": rebuilt.amplitude_reference_W_m2_sr_m,
        "focus_wavelength_m": rebuilt.focus_wavelength_m,
        "ilsf_fwhm_m": list(rebuilt.ilsf_fwhm_m),
        "sample_status_counts": sample_statuses,
        "sample_rows": list(rebuilt.sampled.rows),
        "fit_rows": json.loads(json.dumps(rebuilt.fit_rows, allow_nan=False)),
        "fit_attempts": json.loads(json.dumps(rebuilt.fit_attempts, allow_nan=False)),
    }
    if rebuilt.config.schema_version == "1.1.0":
        expected_fields["fit_status_counts"] = summarize_fit_statuses(rebuilt.fit_rows)
    elif "fit_status_counts" in payload:
        raise ValueError("legacy width-background artifact has unexpected fit summary")
    if any(payload.get(key) != value for key, value in expected_fields.items()):
        raise ValueError("width-background artifact differs from source replay")
    expected_arrays = {
        "pixel_centers_m": rebuilt.pixel_centers_m,
        "fit_mask": rebuilt.fit_mask,
        "line_expected_counts": rebuilt.line_counts,
        "source_background_expected_counts": rebuilt.background_counts,
        "total_expected_counts": rebuilt.expected_counts,
        "sampled_counts": rebuilt.sampled.sampled_counts,
    }
    with np.load(root / ARRAYS_NAME, allow_pickle=False) as arrays:
        if set(arrays.files) != set(expected_arrays) or any(
            not np.array_equal(arrays[key], value, equal_nan=True)
            for key, value in expected_arrays.items()
        ):
            raise ValueError("width-background arrays differ from source replay")

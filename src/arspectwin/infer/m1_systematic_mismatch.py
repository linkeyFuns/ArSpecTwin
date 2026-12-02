"""Noiseless M1 self-versus-nominal source-shape and Gaussian-ILSF mismatch."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal, cast

import numpy as np
import yaml
from numpy.typing import NDArray

from arspectwin.atomic import (
    file_sha256,
    load_atomic_snapshot,
    load_line_selection,
    match_line_selection,
)
from arspectwin.infer.m1_background_ablation import M1BackgroundAblationConfig
from arspectwin.infer.m1_counts import (
    detector_count_standard_deviation_counts,
    make_m1_log_expected_count_forward,
)
from arspectwin.infer.m1_joint_backend_audit import validate_m1_joint_backend_audit
from arspectwin.infer.m1_source_background_recovery import _with_source_background
from arspectwin.infer.multistart import MultiStartResult, fit_wls_multistart
from arspectwin.instrument import (
    GaussianLineInstrumentOperator,
    GeneralSpectrometerModel,
    load_general_spectrometer_config,
)
from arspectwin.simulate.m1_scenario_sweep import M1ScenarioSpec
from arspectwin.simulate.m1_source_continuum import validate_m1_source_continuum

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]
Kind = Literal["control", "background_slope", "ilsf_fwhm"]
Arm = Literal["self_consistent", "nominal_assumption"]
Status = Literal[
    "recovered",
    "boundary_limited",
    "source_unavailable",
    "insufficient_pixels",
    "expected_saturated_fit_pixel",
    "fit_failed",
]
ARMS: tuple[Arm, Arm] = ("self_consistent", "nominal_assumption")
METHOD = "noiseless_full_cpu_source_slope_or_ilsf_truth_vs_nominal_inverse"


@dataclass(frozen=True)
class M1SystematicMismatchRow:
    case_id: str
    kind: Kind
    truth_background_slope_fraction: float
    truth_ilsf_fwhm_nm: float
    scenario_id: str
    arm: Arm
    status: Status
    fit_pixel_count: int
    successful_attempts: int
    chi_square: float | None
    relative_error: tuple[float, float, float] | None
    fitted_source_amplitude_W_m2_sr_m: float | None
    best_on_boundary: bool | None
    inconsistent_solutions: bool | None


@dataclass(frozen=True)
class M1SystematicMismatchAttempt:
    case_id: str
    scenario_id: str
    arm: Arm
    attempt_index: int
    status: str
    initial_log_parameters: tuple[float, ...]
    fitted_log_parameters: tuple[float, ...] | None
    chi_square: float | None
    evaluations: int | None
    error_type: str | None
    error_message: str | None


@dataclass(frozen=True)
class M1SystematicMismatch:
    scenario_ids: tuple[str, ...]
    case_ids: tuple[str, ...]
    input_files: tuple[tuple[str, Path, str], ...]
    pixel_centers_m: FloatArray
    fit_masks: BoolArray
    observed_expected_counts: FloatArray
    estimated_physical: FloatArray
    rows: tuple[M1SystematicMismatchRow, ...]
    attempts: tuple[M1SystematicMismatchAttempt, ...]


@dataclass(frozen=True)
class WrittenM1SystematicMismatch:
    directory: Path
    arrays_path: Path
    manifest_path: Path


@dataclass(frozen=True)
class ValidatedM1SystematicMismatch:
    row_count: int
    case_count: int
    manifest_file_sha256: str


@dataclass(frozen=True)
class _Source:
    directory: Path
    manifest_path: Path
    arrays_path: Path
    manifest_sha256: str
    arrays_sha256: str
    manifest: dict[str, Any]
    inputs: dict[str, dict[str, Any]]
    model: GeneralSpectrometerModel
    config: M1BackgroundAblationConfig
    specs: tuple[M1ScenarioSpec, ...]
    pixel: FloatArray
    masks: BoolArray
    unit: FloatArray
    cpu: FloatArray


def _load_source(directory: str | Path) -> _Source:
    root = Path(directory).resolve()
    valid = validate_m1_source_continuum(root)
    manifest_path = root / "m1-source-continuum.manifest.json"
    arrays_path = root / "m1-source-continuum.npz"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    inputs = {item["label"]: item for item in manifest["input_files"]}
    backend_path = Path(inputs["backend_manifest"]["path"])
    backend_valid = validate_m1_joint_backend_audit(backend_path.parent)
    if backend_valid.within_tolerance_count != len(manifest["rows"]):
        raise ValueError("systematic-mismatch CPU backend did not meet golden tolerance")
    model = load_general_spectrometer_config(inputs["instrument_config"]["path"]).model
    config = M1BackgroundAblationConfig.model_validate(
        yaml.safe_load(Path(inputs["ablation_config"]["path"]).read_text(encoding="utf-8"))
    )
    cpu_manifest = json.loads(Path(inputs["cpu_manifest"]["path"]).read_text(encoding="utf-8"))
    specs = tuple(
        M1ScenarioSpec.model_validate(item) for item in cpu_manifest["config"]["scenarios"]
    )
    with np.load(arrays_path, allow_pickle=False) as arrays:
        pixel = np.asarray(arrays["pixel_centers_m"], dtype=np.float64)
        masks = np.asarray(arrays["fit_masks"], dtype=np.bool_)
        unit = np.asarray(arrays["unit_source_background_signal_counts"], dtype=np.float64)
    with np.load(Path(inputs["backend_arrays"]["path"]), allow_pickle=False) as arrays:
        cpu = np.asarray(arrays["cpu_expected_counts"], dtype=np.float64)
    if (
        not np.array_equal(pixel, model.pixel_centers_m)
        or masks.shape != cpu.shape
        or masks.shape != (len(specs), pixel.size)
        or unit.shape != pixel.shape
    ):
        raise ValueError("systematic-mismatch source array geometry differs")
    return _Source(
        root,
        manifest_path,
        arrays_path,
        valid.manifest_file_sha256,
        file_sha256(arrays_path),
        manifest,
        inputs,
        model,
        config,
        specs,
        pixel,
        masks,
        unit,
        cpu,
    )


def _instrument_invariants(model: GeneralSpectrometerModel) -> tuple[object, ...]:
    return (
        model.wavelength_medium,
        model.pixel_edges_m.tobytes(),
        model.ilsf_wavelength_m.tobytes(),
        model.ilsf_lorentz_fraction.tobytes(),
        model.response_wavelength_m.tobytes(),
        model.response.tobytes(),
        model.exposure_s,
        model.conversion_counts_m2_sr_per_joule,
        model.dark_rate_counts_s,
        model.read_noise_std_counts,
        model.full_well_counts,
        model.adc_bits,
        model.nonlinearity_curvature,
        model.bad_pixel_indices,
        model.curve_out_of_bounds_policy,
    )


def _classify_mismatch(
    nominal: GeneralSpectrometerModel,
    truth: GeneralSpectrometerModel,
    nominal_slope: float,
    truth_slope: float,
) -> Kind:
    if _instrument_invariants(nominal) != _instrument_invariants(truth):
        raise ValueError("systematic-mismatch instruments differ beyond Gaussian ILSF FWHM")
    if (
        not np.allclose(nominal.ilsf_fwhm_m, nominal.ilsf_fwhm_m[0], rtol=1e-12, atol=0.0)
        or not np.allclose(truth.ilsf_fwhm_m, truth.ilsf_fwhm_m[0], rtol=1e-12, atol=0.0)
        or np.any(nominal.ilsf_lorentz_fraction != 0.0)
        or np.any(truth.ilsf_lorentz_fraction != 0.0)
    ):
        raise ValueError("systematic-mismatch requires constant Gaussian ILSF")
    slope_changed = truth_slope != nominal_slope
    ilsf_changed = not np.array_equal(truth.ilsf_fwhm_m, nominal.ilsf_fwhm_m)
    if slope_changed and ilsf_changed:
        raise ValueError("systematic-mismatch truth must change exactly one physical factor")
    if slope_changed:
        return "background_slope"
    if ilsf_changed:
        return "ilsf_fwhm"
    return "control"


def _case_id(kind: Kind, slope: float, fwhm_nm: float) -> str:
    if kind == "control":
        return "control"
    if kind == "background_slope":
        return f"background_slope_{slope:.6g}"
    return f"ilsf_fwhm_{fwhm_nm:.6g}nm"


def _three(values: FloatArray) -> tuple[float, float, float]:
    if values.shape != (3,) or not np.all(np.isfinite(values)):
        raise ValueError("systematic-mismatch physical result is invalid")
    return float(values[0]), float(values[1]), float(values[2])


def _attempts(
    case_id: str, scenario_id: str, arm: Arm, fit: MultiStartResult
) -> tuple[M1SystematicMismatchAttempt, ...]:
    return tuple(
        M1SystematicMismatchAttempt(
            case_id,
            scenario_id,
            arm,
            index,
            item.status.value,
            tuple(float(x) for x in item.initial_parameters),
            tuple(float(x) for x in item.parameters)
            if item.parameters is not None and np.all(np.isfinite(item.parameters))
            else None,
            item.objective,
            item.evaluations,
            item.error_type,
            item.error_message,
        )
        for index, item in enumerate(fit.attempts)
    )


def build_m1_systematic_mismatch(
    nominal_source_directory: str | Path,
    amplitude_reference_directory: str | Path,
    truth_source_directories: Sequence[str | Path],
    *,
    scenario_ids: tuple[str, ...] | None = None,
) -> M1SystematicMismatch:
    """Fit full-CPU Asimov spectra under true and nominal source/ILSF assumptions."""
    nominal = _load_source(nominal_source_directory)
    reference = _load_source(amplitude_reference_directory)
    if not truth_source_directories:
        raise ValueError("systematic-mismatch needs at least one truth source")
    ids = scenario_ids or tuple(spec.scenario_id for spec in nominal.specs)
    if not ids or len(set(ids)) != len(ids):
        raise ValueError("systematic-mismatch scenario IDs must be unique")
    nominal_indices = {spec.scenario_id: index for index, spec in enumerate(nominal.specs)}
    reference_indices = {
        row["scenario_id"]: index for index, row in enumerate(reference.manifest["rows"])
    }
    if any(item not in nominal_indices or item not in reference_indices for item in ids):
        raise ValueError("systematic-mismatch scenario is absent from nominal or reference")
    for label in ("atomic_snapshot", "line_selection"):
        if nominal.inputs[label]["sha256"] != reference.inputs[label]["sha256"]:
            raise ValueError("systematic-mismatch reference physical source differs")
    reference_specs = {spec.scenario_id: spec for spec in reference.specs}
    if any(
        item not in reference_specs
        or reference_specs[item] != nominal.specs[nominal_indices[item]]
        for item in ids
    ):
        raise ValueError("systematic-mismatch reference scenario differs")
    amplitudes: dict[str, float] = {}
    for scenario_id in ids:
        row = reference.manifest["rows"][reference_indices[scenario_id]]
        if row["status"] != "compared":
            raise ValueError("systematic-mismatch amplitude reference scenario unavailable")
        amplitudes[scenario_id] = float(row["source_amplitude_W_m2_sr_m"])
    atomic = load_atomic_snapshot(nominal.inputs["atomic_snapshot"]["path"])
    selection = load_line_selection(nominal.inputs["line_selection"]["path"])
    transitions = match_line_selection(atomic.snapshot, selection)
    nominal_operator = GaussianLineInstrumentOperator.from_model(
        nominal.model, [item.wavelength_nm * 1e-9 for item in transitions]
    )
    common_config = nominal.config.model_dump(
        mode="json", exclude={"ablation_id", "background_slope_fraction"}
    )
    preview_nominal = yaml.safe_load(
        Path(nominal.inputs["preview_config"]["path"]).read_text(encoding="utf-8")
    )
    case_ids: list[str] = []
    rows: list[M1SystematicMismatchRow] = []
    attempts: list[M1SystematicMismatchAttempt] = []
    observed = np.full((len(truth_source_directories), len(ids), nominal.pixel.size), np.nan)
    estimates = np.full((len(truth_source_directories), len(ids), 2, 3), np.nan)
    masks = np.asarray([nominal.masks[nominal_indices[item]] for item in ids], dtype=np.bool_)
    inputs: list[tuple[str, Path, str]] = [
        ("nominal_source_manifest", nominal.manifest_path, nominal.manifest_sha256),
        ("nominal_source_arrays", nominal.arrays_path, nominal.arrays_sha256),
        ("amplitude_reference_manifest", reference.manifest_path, reference.manifest_sha256),
        ("amplitude_reference_arrays", reference.arrays_path, reference.arrays_sha256),
    ]
    for case_index, directory in enumerate(truth_source_directories):
        truth_source = _load_source(directory)
        kind = _classify_mismatch(
            nominal.model,
            truth_source.model,
            nominal.config.background_slope_fraction,
            truth_source.config.background_slope_fraction,
        )
        fwhm_nm = float(truth_source.model.ilsf_fwhm_m[0] * 1e9)
        case_id = _case_id(kind, truth_source.config.background_slope_fraction, fwhm_nm)
        if case_id in case_ids:
            raise ValueError("duplicate systematic-mismatch truth case")
        case_ids.append(case_id)
        truth_indices = {spec.scenario_id: index for index, spec in enumerate(truth_source.specs)}
        preview_truth = yaml.safe_load(
            Path(truth_source.inputs["preview_config"]["path"]).read_text(encoding="utf-8")
        )
        if (
            truth_source.config.model_dump(
                mode="json", exclude={"ablation_id", "background_slope_fraction"}
            )
            != common_config
            or any(
                truth_source.inputs[label]["sha256"] != nominal.inputs[label]["sha256"]
                for label in ("atomic_snapshot", "line_selection")
            )
            or any(
                preview_truth[key] != preview_nominal[key]
                for key in ("source_wavelength_min_nm", "source_wavelength_max_nm")
            )
            or any(
                item not in truth_indices
                or truth_source.specs[truth_indices[item]] != nominal.specs[nominal_indices[item]]
                for item in ids
            )
            or not np.array_equal(truth_source.pixel, nominal.pixel)
            or any(
                not np.array_equal(truth_source.masks[truth_indices[item]], masks[index])
                for index, item in enumerate(ids)
            )
        ):
            raise ValueError("systematic-mismatch truth differs beyond selected physical factor")
        truth_operator = GaussianLineInstrumentOperator.from_model(
            truth_source.model, [item.wavelength_nm * 1e-9 for item in transitions]
        )
        inputs.extend(
            (
                (
                    f"truth_manifest_{case_id}",
                    truth_source.manifest_path,
                    truth_source.manifest_sha256,
                ),
                (f"truth_arrays_{case_id}", truth_source.arrays_path, truth_source.arrays_sha256),
            )
        )
        for selected_index, scenario_id in enumerate(ids):
            truth_index = truth_indices[scenario_id]
            nominal_index = nominal_indices[scenario_id]
            truth_row = truth_source.manifest["rows"][truth_index]
            amplitude = amplitudes[scenario_id]
            mask = masks[selected_index]
            count = int(np.count_nonzero(mask))
            status: Status | None = None
            if (
                truth_row["status"] != "compared"
                or nominal.manifest["rows"][nominal_index]["status"] != "compared"
            ):
                status = "source_unavailable"
            elif count < nominal.config.minimum_fit_pixels:
                status = "insufficient_pixels"
            expected = truth_source.cpu[truth_index] + amplitude * truth_source.unit
            observed[case_index, selected_index] = expected
            if not np.all(np.isfinite(expected)) or np.any(expected < 0.0):
                raise ValueError("systematic-mismatch expected counts are invalid")
            if status is None and np.any(expected[mask] >= truth_source.model.full_well_counts):
                status = "expected_saturated_fit_pixel"
            if status is not None:
                for arm in ARMS:
                    rows.append(
                        M1SystematicMismatchRow(
                            case_id,
                            kind,
                            truth_source.config.background_slope_fraction,
                            fwhm_nm,
                            scenario_id,
                            arm,
                            status,
                            count,
                            0,
                            None,
                            None,
                            None,
                            None,
                            None,
                        )
                    )
                continue
            spec = nominal.specs[nominal_index]
            truth_physical = np.asarray(
                (
                    spec.excitation_temperature_eV,
                    spec.total_upper_column_density_m2,
                    spec.intrinsic_gaussian_sigma_m,
                ),
                dtype=np.float64,
            )
            peak = float(
                np.max(
                    truth_source.cpu[truth_index]
                    - nominal.model.dark_rate_counts_s * nominal.model.exposure_s
                )
            )
            midpoint = int(
                np.argmin(np.abs(nominal.pixel - 0.5 * (nominal.pixel[0] + nominal.pixel[-1])))
            )
            unit_mid = float(nominal.unit[midpoint])
            amp_lower = nominal.config.background_amplitude_lower_peak_fraction * peak / unit_mid
            amp_upper = nominal.config.background_amplitude_upper_peak_fraction * peak / unit_mid
            lower3 = np.log(np.asarray(nominal.config.lower_bounds, dtype=np.float64))
            upper3 = np.log(np.asarray(nominal.config.upper_bounds, dtype=np.float64))
            starts3 = np.log(np.asarray(nominal.config.initial_points, dtype=np.float64))
            amp_starts = amplitude * np.asarray(
                nominal.config.initial_background_amplitude_multipliers, dtype=np.float64
            )
            if not (0.0 < amp_lower < np.min(amp_starts) <= np.max(amp_starts) < amp_upper):
                raise ValueError("systematic-mismatch amplitude fit bounds are invalid")
            starts = np.column_stack((starts3, np.log(amp_starts)))
            bounds = (
                np.append(lower3, np.log(amp_lower)),
                np.append(upper3, np.log(amp_upper)),
            )
            sigma = detector_count_standard_deviation_counts(expected, nominal.model)[mask]
            arm_specs: tuple[tuple[Arm, GaussianLineInstrumentOperator, FloatArray], ...] = (
                ("self_consistent", truth_operator, truth_source.unit),
                ("nominal_assumption", nominal_operator, nominal.unit),
            )
            for arm_index, (arm, operator, unit) in enumerate(arm_specs):
                line_forward = make_m1_log_expected_count_forward(
                    atomic.snapshot, transitions, operator, fit_mask=mask
                )
                forward: Callable[[FloatArray], FloatArray] = _with_source_background(
                    line_forward, unit[mask]
                )
                fit = fit_wls_multistart(
                    expected[mask],
                    sigma,
                    forward,
                    initial_points=starts,
                    parameter_scales=np.ones(4),
                    bounds=bounds,
                    relative_solution_tolerance=nominal.config.relative_solution_tolerance_in_log_space,
                )
                attempts.extend(_attempts(case_id, scenario_id, arm, fit))
                if fit.best_parameters is None:
                    rows.append(
                        M1SystematicMismatchRow(
                            case_id,
                            kind,
                            truth_source.config.background_slope_fraction,
                            fwhm_nm,
                            scenario_id,
                            arm,
                            "fit_failed",
                            count,
                            fit.successful_attempts,
                            fit.best_objective,
                            None,
                            None,
                            fit.best_solution_on_boundary,
                            fit.inconsistent_solutions,
                        )
                    )
                    continue
                physical = np.exp(fit.best_parameters[:3])
                estimates[case_index, selected_index, arm_index] = physical
                rows.append(
                    M1SystematicMismatchRow(
                        case_id,
                        kind,
                        truth_source.config.background_slope_fraction,
                        fwhm_nm,
                        scenario_id,
                        arm,
                        "boundary_limited" if fit.best_solution_on_boundary else "recovered",
                        count,
                        fit.successful_attempts,
                        fit.best_objective,
                        _three((physical - truth_physical) / truth_physical),
                        float(np.exp(fit.best_parameters[3])),
                        fit.best_solution_on_boundary,
                        fit.inconsistent_solutions,
                    )
                )
    return M1SystematicMismatch(
        ids,
        tuple(case_ids),
        tuple(inputs),
        nominal.pixel,
        masks,
        observed,
        estimates,
        tuple(rows),
        tuple(attempts),
    )


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def _json_rows(
    items: Sequence[M1SystematicMismatchRow] | Sequence[M1SystematicMismatchAttempt],
) -> list[dict[str, Any]]:
    return cast(
        list[dict[str, Any]],
        json.loads(json.dumps([asdict(item) for item in items], allow_nan=False)),
    )


def write_m1_systematic_mismatch(
    result: M1SystematicMismatch, directory: str | Path
) -> WrittenM1SystematicMismatch:
    for label, path, digest in result.input_files:
        if file_sha256(path) != digest:
            raise ValueError(f"M1 systematic-mismatch input changed before write: {label}")
    root = Path(directory).resolve()
    if root.exists():
        raise FileExistsError(f"refusing to overwrite M1 systematic mismatch: {root}")
    root.mkdir(parents=True, exist_ok=False)
    arrays_path = root / "m1-systematic-mismatch.npz"
    manifest_path = root / "m1-systematic-mismatch.manifest.json"
    np.savez_compressed(
        arrays_path,
        pixel_centers_m=result.pixel_centers_m,
        fit_masks=result.fit_masks,
        observed_expected_counts=result.observed_expected_counts,
        estimated_physical=result.estimated_physical,
    )
    payload: dict[str, Any] = {
        "schema_version": "1.0.0",
        "validation_status": "simulation_assumptions_only",
        "method": METHOD,
        "noise_mode": "off_asimov_expected_counts",
        "arm_order": ARMS,
        "scenario_ids": result.scenario_ids,
        "case_ids": result.case_ids,
        "input_files": [
            {"label": label, "path": str(path), "sha256": digest}
            for label, path, digest in result.input_files
        ],
        "rows": _json_rows(result.rows),
        "attempts": _json_rows(result.attempts),
        "arrays_file_sha256": file_sha256(arrays_path),
    }
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    manifest_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return WrittenM1SystematicMismatch(root, arrays_path, manifest_path)


def validate_m1_systematic_mismatch(directory: str | Path) -> ValidatedM1SystematicMismatch:
    root = Path(directory).resolve()
    manifest_path = root / "m1-systematic-mismatch.manifest.json"
    arrays_path = root / "m1-systematic-mismatch.npz"
    payload: Any = json.loads(manifest_path.read_text(encoding="utf-8"))
    checksum = payload.pop("content_sha256", None)
    if (
        payload.get("schema_version") != "1.0.0"
        or payload.get("validation_status") != "simulation_assumptions_only"
        or payload.get("method") != METHOD
        or payload.get("noise_mode") != "off_asimov_expected_counts"
        or payload.get("arm_order") != list(ARMS)
        or checksum != "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
        or file_sha256(arrays_path) != payload.get("arrays_file_sha256")
    ):
        raise ValueError("M1 systematic-mismatch manifest identity is invalid")
    inputs = payload.get("input_files")
    if not isinstance(inputs, list) or len(inputs) < 6 or len(inputs) % 2:
        raise ValueError("M1 systematic-mismatch inputs are invalid")
    for item in inputs:
        if file_sha256(Path(item["path"])) != item["sha256"]:
            raise ValueError(f"M1 systematic-mismatch input hash mismatch: {item['label']}")
    nominal = Path(inputs[0]["path"]).parent
    reference = Path(inputs[2]["path"]).parent
    truth = [Path(inputs[index]["path"]).parent for index in range(4, len(inputs), 2)]
    rebuilt = build_m1_systematic_mismatch(
        nominal, reference, truth, scenario_ids=tuple(payload["scenario_ids"])
    )
    if (
        inputs
        != [
            {"label": label, "path": str(path), "sha256": digest}
            for label, path, digest in rebuilt.input_files
        ]
        or payload.get("case_ids") != list(rebuilt.case_ids)
        or payload.get("rows") != _json_rows(rebuilt.rows)
        or payload.get("attempts") != _json_rows(rebuilt.attempts)
    ):
        raise ValueError("M1 systematic-mismatch rows differ from sources")
    with np.load(arrays_path, allow_pickle=False) as arrays:
        if set(arrays.files) != {
            "pixel_centers_m",
            "fit_masks",
            "observed_expected_counts",
            "estimated_physical",
        }:
            raise ValueError("M1 systematic-mismatch array fields are invalid")
        for field in arrays.files:
            if not np.array_equal(arrays[field], getattr(rebuilt, field), equal_nan=True):
                raise ValueError(f"M1 systematic-mismatch array differs: {field}")
    return ValidatedM1SystematicMismatch(
        len(rebuilt.rows), len(rebuilt.case_ids), file_sha256(manifest_path)
    )

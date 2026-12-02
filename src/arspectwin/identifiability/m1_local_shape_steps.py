"""Step-size audit of brightness-profiled M1 temperature and width derivatives."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray

from arspectwin.atomic import file_sha256
from arspectwin.identifiability.local import svd_diagnostics
from arspectwin.infer.m1_counts import detector_count_standard_deviation_counts
from arspectwin.instrument import load_general_spectrometer_config
from arspectwin.simulate.m1_scenario_noise_exposure import _profile_brightness_distance
from arspectwin.simulate.m1_scenario_sweep import (
    M1ScenarioSpec,
    validate_m1_scenario_sweep_artifact,
)

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]
StepStatus = Literal[
    "computed", "scenario_unavailable", "no_common_pixels", "profile_failed",
    "numerical_failed",
]
_SVD_RELATIVE_THRESHOLD = 1e-10


@dataclass(frozen=True)
class M1LocalShapeStepRow:
    step_fraction: float
    temperature_minus_id: str
    temperature_plus_id: str
    width_minus_id: str
    width_plus_id: str
    status: StepStatus
    unavailable_scenario_ids: tuple[str, ...]
    brightness_saturation_limited_ids: tuple[str, ...]
    temperature_column_norm: float | None
    width_column_norm: float | None
    signed_column_cosine: float | None
    singular_value_1: float | None
    singular_value_2: float | None
    numerical_rank: int | None
    condition_number: float | None
    relative_change_from_finer: float | None


@dataclass(frozen=True)
class M1LocalShapeSteps:
    sweep_id: str
    exposure_s: float
    baseline_excitation_temperature_eV: float
    baseline_intrinsic_gaussian_sigma_m: float
    scenario_manifest_path: Path
    scenario_arrays_path: Path
    instrument_config_path: Path
    input_files: tuple[tuple[str, Path, str], ...]
    source_scenario_statuses: tuple[tuple[str, str], ...]
    pixel_centers_m: FloatArray
    plot_wavelength_min_nm: float
    plot_wavelength_max_nm: float
    common_mask: BoolArray
    excluded_saturated_pixel_count: int | None
    jacobian: FloatArray
    rows: tuple[M1LocalShapeStepRow, ...]


@dataclass(frozen=True)
class WrittenM1LocalShapeSteps:
    directory: Path
    arrays_path: Path
    figure_path: Path
    manifest_path: Path


@dataclass(frozen=True)
class ValidatedM1LocalShapeSteps:
    step_count: int
    computed_count: int
    manifest_file_sha256: str


def _central_fractional_difference(
    minus: FloatArray, plus: FloatArray, fraction: float,
) -> FloatArray:
    """Derivative per unit fractional parameter change from symmetric saved variants."""

    lower = np.asarray(minus, dtype=np.float64)
    upper = np.asarray(plus, dtype=np.float64)
    if (
        lower.ndim != 1 or lower.shape != upper.shape or lower.size == 0
        or not np.all(np.isfinite(lower)) or not np.all(np.isfinite(upper))
        or not np.isfinite(fraction) or fraction <= 0.0 or fraction >= 1.0
    ):
        raise ValueError("invalid central fractional difference inputs or fraction")
    return np.asarray((upper - lower) / (2.0 * fraction), dtype=np.float64)


def _same(value: float, reference: float) -> bool:
    return bool(np.isclose(value, reference, rtol=1e-10, atol=0.0))


def _step_pairs(
    specifications: tuple[M1ScenarioSpec, ...],
) -> tuple[tuple[float, tuple[str, str, str, str]], ...]:
    """Require two exact symmetric fractional steps of each of two isolated parameters."""

    if len(specifications) != 9:
        raise ValueError("M1 local shape step design requires baseline plus eight variants")
    baseline = specifications[0]
    groups: dict[tuple[str, float], dict[str, str]] = {}
    for current in specifications[1:]:
        if (
            not _same(current.total_upper_column_density_m2,
                      baseline.total_upper_column_density_m2)
            or not _same(current.intrinsic_lorentz_hwhm_m,
                         baseline.intrinsic_lorentz_hwhm_m)
        ):
            raise ValueError("M1 local shape variant changed a non-target parameter")
        delta_t = current.excitation_temperature_eV / baseline.excitation_temperature_eV - 1.0
        delta_w = current.intrinsic_gaussian_sigma_m / baseline.intrinsic_gaussian_sigma_m - 1.0
        changed_t = abs(delta_t) > 1e-10
        changed_w = abs(delta_w) > 1e-10
        if changed_t == changed_w:
            raise ValueError("M1 local shape variant must change exactly one parameter")
        if changed_t and not _same(current.intrinsic_gaussian_sigma_m,
                                   baseline.intrinsic_gaussian_sigma_m):
            raise ValueError("M1 local temperature variant also changed width")
        if changed_w and not _same(current.excitation_temperature_eV,
                                   baseline.excitation_temperature_eV):
            raise ValueError("M1 local width variant also changed temperature")
        parameter = "temperature" if changed_t else "width"
        delta = delta_t if changed_t else delta_w
        fraction = round(abs(delta), 12)
        if fraction <= 0.0 or fraction > 0.2 or not np.isclose(
            abs(delta), fraction, rtol=1e-10, atol=1e-12
        ):
            raise ValueError("M1 local shape step must be a finite fraction at most 0.2")
        sign = "plus" if delta > 0.0 else "minus"
        group = groups.setdefault((parameter, fraction), {})
        if sign in group:
            raise ValueError("duplicate M1 local shape step variant")
        group[sign] = current.scenario_id
    temperature_steps = sorted(
        fraction for parameter, fraction in groups if parameter == "temperature"
    )
    width_steps = sorted(fraction for parameter, fraction in groups if parameter == "width")
    if temperature_steps != width_steps or len(temperature_steps) != 2:
        raise ValueError("M1 local shape temperature and width step fractions do not match")
    pairs: list[tuple[float, tuple[str, str, str, str]]] = []
    for fraction in temperature_steps:
        temperature = groups[("temperature", fraction)]
        width = groups[("width", fraction)]
        if set(temperature) != {"minus", "plus"} or set(width) != {"minus", "plus"}:
            raise ValueError("M1 local shape step is missing a symmetric sign")
        pairs.append((fraction, (
            temperature["minus"], temperature["plus"], width["minus"], width["plus"]
        )))
    return tuple(pairs)


def build_m1_local_shape_steps(
    scenario_directory: str | Path,
    instrument_config_path: str | Path,
    *,
    exposure_s: float,
) -> M1LocalShapeSteps:
    """Audit two central log-parameter steps on one fixed mask and count metric."""

    if not np.isfinite(exposure_s) or exposure_s <= 0.0:
        raise ValueError("M1 local shape exposure must be positive and finite")
    root = Path(scenario_directory).resolve()
    validated = validate_m1_scenario_sweep_artifact(root)
    manifest_path = root / "m1-scenarios.manifest.json"
    arrays_path = root / "m1-scenarios.npz"
    manifest: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
    instrument = load_general_spectrometer_config(instrument_config_path)
    instrument_source = next(
        item for item in manifest["input_files"] if item["label"] == "instrument_config"
    )
    if instrument.file_hash != instrument_source["sha256"]:
        raise ValueError("M1 local shape instrument differs from scenario artifact")
    if not instrument.config.simulation_assumption_only:
        raise ValueError("M1 local shape audit requires a simulation-only instrument")
    model = instrument.model
    if model.nonlinearity_curvature != 0.0:
        raise ValueError("M1 local shape exposure scaling requires zero detector nonlinearity")
    specifications = tuple(
        M1ScenarioSpec.model_validate(item) for item in manifest["config"]["scenarios"]
    )
    pairs = _step_pairs(specifications)
    scenario_ids = tuple(item.scenario_id for item in specifications)
    statuses = tuple(
        (row["scenario_id"], row["status"]) for row in manifest["scenario_rows"]
    )
    with np.load(arrays_path, allow_pickle=False) as arrays:
        pixel = np.asarray(arrays["pixel_centers_m"], dtype=np.float64)
        expected_base = np.asarray(arrays["expected_linear_counts"], dtype=np.float64)
    if not np.array_equal(pixel, model.pixel_centers_m):
        raise ValueError("M1 local shape pixel grid differs from instrument")
    steps_count = len(pairs)
    jacobian = np.full((steps_count, pixel.size, 2), np.nan)
    common_mask = np.zeros(pixel.size, dtype=np.bool_)
    rows: list[M1LocalShapeStepRow] = []
    status_by_id = dict(statuses)
    if status_by_id[scenario_ids[0]] != "success":
        for fraction, ids in pairs:
            rows.append(M1LocalShapeStepRow(
                fraction, *ids, "scenario_unavailable", (scenario_ids[0],), (),
                None, None, None, None, None, None, None, None,
            ))
        saturated_count: int | None = None
    else:
        with np.errstate(over="ignore", invalid="ignore"):
            expected = expected_base * (exposure_s / model.exposure_s)
        reference = expected[0]
        bad = np.zeros(pixel.size, dtype=np.bool_)
        if model.bad_pixel_indices:
            bad[np.asarray(model.bad_pixel_indices, dtype=np.int64)] = True
        successful_indices = [
            index for index, scenario_id in enumerate(scenario_ids)
            if status_by_id[scenario_id] == "success"
        ]
        if not all(np.all(np.isfinite(expected[index])) for index in successful_indices):
            raise ValueError("M1 local shape successful scenario has nonfinite counts")
        saturated = np.any(
            expected[successful_indices] >= model.full_well_counts, axis=0
        )
        common_mask = ~bad & ~saturated
        saturated_count = int(np.count_nonzero(saturated & ~bad))
        ref_signal = np.maximum(reference - model.dark_rate_counts_s * exposure_s, 0.0)
        variance = 2.0 * detector_count_standard_deviation_counts(reference, model) ** 2
        headroom = np.full(
            int(np.count_nonzero(common_mask)),
            model.full_well_counts - model.dark_rate_counts_s * exposure_s,
        )
        profiles: dict[str, FloatArray] = {}
        profile_failures: set[str] = set()
        profile_limited: set[str] = set()
        if np.any(common_mask):
            for index in successful_indices[1:]:
                scenario_id = scenario_ids[index]
                alternative = np.maximum(
                    expected[index] - model.dark_rate_counts_s * exposure_s, 0.0
                )
                try:
                    scale, _, limited = _profile_brightness_distance(
                        ref_signal[common_mask], alternative[common_mask],
                        variance[common_mask], headroom,
                    )
                    if limited:
                        profile_limited.add(scenario_id)
                    with np.errstate(over="ignore", divide="ignore", invalid="ignore"):
                        residual = (
                            alternative[common_mask] - scale * ref_signal[common_mask]
                        ) / np.sqrt(variance[common_mask])
                    if not np.all(np.isfinite(residual)):
                        raise ValueError("nonfinite brightness-profiled residual")
                    profiles[scenario_id] = np.asarray(residual, dtype=np.float64)
                except ValueError:
                    profile_failures.add(scenario_id)
        for step_index, (fraction, ids) in enumerate(pairs):
            unavailable = tuple(scenario_id for scenario_id in ids
                                if status_by_id[scenario_id] != "success")
            failed = tuple(scenario_id for scenario_id in ids if scenario_id in profile_failures)
            if unavailable:
                rows.append(M1LocalShapeStepRow(
                    fraction, *ids, "scenario_unavailable", unavailable,
                    tuple(scenario_id for scenario_id in ids if scenario_id in profile_limited),
                    None, None, None, None, None, None, None, None,
                ))
                continue
            if not np.any(common_mask):
                rows.append(M1LocalShapeStepRow(
                    fraction, *ids, "no_common_pixels", (), (),
                    None, None, None, None, None, None, None, None,
                ))
                continue
            if failed:
                rows.append(M1LocalShapeStepRow(
                    fraction, *ids, "profile_failed", failed,
                    tuple(scenario_id for scenario_id in ids if scenario_id in profile_limited),
                    None, None, None, None, None, None, None, None,
                ))
                continue
            derivative_t = _central_fractional_difference(
                profiles[ids[0]], profiles[ids[1]], fraction
            )
            derivative_w = _central_fractional_difference(
                profiles[ids[2]], profiles[ids[3]], fraction
            )
            matrix = np.column_stack((derivative_t, derivative_w))
            if not np.all(np.isfinite(matrix)):
                rows.append(M1LocalShapeStepRow(
                    fraction, *ids, "numerical_failed", (),
                    tuple(scenario_id for scenario_id in ids if scenario_id in profile_limited),
                    None, None, None, None, None, None, None, None,
                ))
                continue
            jacobian[step_index, common_mask] = matrix
            svd = svd_diagnostics(matrix, relative_threshold=_SVD_RELATIVE_THRESHOLD)
            norm_t = float(np.linalg.norm(derivative_t))
            norm_w = float(np.linalg.norm(derivative_w))
            cosine = (
                float(np.dot(derivative_t, derivative_w) / (norm_t * norm_w))
                if norm_t > 1e-8 and norm_w > 1e-8 else None
            )
            rows.append(M1LocalShapeStepRow(
                fraction, *ids, "computed", (),
                tuple(scenario_id for scenario_id in ids if scenario_id in profile_limited),
                norm_t, norm_w, cosine,
                float(svd.singular_values[0]), float(svd.singular_values[1]),
                svd.numerical_rank,
                svd.condition_number if np.isfinite(svd.condition_number) else None,
                None,
            ))
        if rows[0].status == rows[1].status == "computed":
            fine = jacobian[0, common_mask]
            coarse = jacobian[1, common_mask]
            denominator = float(np.linalg.norm(fine))
            if denominator > 1e-8:
                rows[1] = replace(rows[1], relative_change_from_finer=float(
                    np.linalg.norm(coarse - fine) / denominator
                ))
    input_files = (
        ("scenario_manifest", manifest_path, validated.manifest_file_sha256),
        ("scenario_arrays", arrays_path, file_sha256(arrays_path)),
        ("instrument_config", instrument.path, instrument.file_hash),
    )
    for label, path, digest in input_files:
        if file_sha256(path) != digest:
            raise ValueError(f"M1 local shape input changed during run: {label}")
    return M1LocalShapeSteps(
        sweep_id=validated.sweep_id, exposure_s=exposure_s,
        baseline_excitation_temperature_eV=specifications[0].excitation_temperature_eV,
        baseline_intrinsic_gaussian_sigma_m=specifications[0].intrinsic_gaussian_sigma_m,
        scenario_manifest_path=manifest_path, scenario_arrays_path=arrays_path,
        instrument_config_path=instrument.path, input_files=input_files,
        source_scenario_statuses=statuses, pixel_centers_m=pixel,
        plot_wavelength_min_nm=float(manifest["plot_wavelength_min_nm"]),
        plot_wavelength_max_nm=float(manifest["plot_wavelength_max_nm"]),
        common_mask=common_mask, excluded_saturated_pixel_count=saturated_count,
        jacobian=jacobian, rows=tuple(rows),
    )


def _render_steps(result: M1LocalShapeSteps, path: Path) -> None:
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    figure = Figure(figsize=(11.5, 7.0), layout="constrained")
    FigureCanvasAgg(figure)
    upper, lower = figure.subplots(2, 1)
    computed = [index for index, row in enumerate(result.rows) if row.status == "computed"]
    if computed:
        finer = computed[0]
        wavelength_nm = result.pixel_centers_m * 1e9
        temperature_norm = result.rows[finer].temperature_column_norm
        width_norm = result.rows[finer].width_column_norm
        assert temperature_norm is not None and width_norm is not None
        unit_temperature = (
            result.jacobian[finer, :, 0] / temperature_norm
            if temperature_norm > 1e-8 else np.zeros_like(wavelength_nm)
        )
        unit_width = (
            result.jacobian[finer, :, 1] / width_norm
            if width_norm > 1e-8 else np.zeros_like(wavelength_nm)
        )
        upper.plot(wavelength_nm, unit_temperature,
                   label="excitation temperature", linewidth=1.0)
        upper.plot(wavelength_nm, unit_width,
                   label="intrinsic Gaussian width", linewidth=1.0)
        upper.set_xlim(result.plot_wavelength_min_nm, result.plot_wavelength_max_nm)
        upper.set_title(
            f"Unit-norm central shape-derivative directions at ±"
            f"{result.rows[finer].step_fraction:.0%}"
        )
        upper.legend(fontsize=8)
    else:
        upper.text(0.5, 0.5, "No computed step", ha="center", va="center")
    upper.set_xlabel("Wavelength (nm)")
    upper.set_ylabel("Unit-norm whitened shape derivative")
    upper.grid(True, alpha=0.2)
    for index, label in ((1, "largest singular value"), (2, "smallest singular value")):
        lower.plot(
            [result.rows[position].step_fraction for position in computed],
            [getattr(result.rows[position], f"singular_value_{index}") for position in computed],
            "o-", label=label,
        )
    lower.set_xlabel("Symmetric fractional step")
    lower.set_ylabel("Singular value (common-weight shape units)")
    lower.grid(True, alpha=0.2)
    if computed:
        lower.legend(fontsize=8)
    figure.suptitle("M1 local shape-step audit — simulation assumptions only")
    figure.savefig(path, dpi=170)


def _canonical_json(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def write_m1_local_shape_steps(
    result: M1LocalShapeSteps, directory: str | Path,
) -> WrittenM1LocalShapeSteps:
    """Write a non-overwriting, hash-bound local derivative figure and arrays."""

    for label, path, digest in result.input_files:
        if file_sha256(path) != digest:
            raise ValueError(f"M1 local shape input changed before write: {label}")
    destination = Path(directory).resolve()
    if destination.exists():
        raise FileExistsError(f"refusing to overwrite M1 local shape steps: {destination}")
    destination.mkdir(parents=True, exist_ok=False)
    arrays_path = destination / "m1-local-shape-steps.npz"
    figure_path = destination / "m1-local-shape-steps.png"
    manifest_path = destination / "m1-local-shape-steps.manifest.json"
    np.savez_compressed(
        arrays_path, pixel_centers_m=result.pixel_centers_m,
        common_mask=result.common_mask, jacobian=result.jacobian,
    )
    _render_steps(result, figure_path)
    payload: dict[str, Any] = {
        "schema_version": "1.0.0",
        "validation_status": "simulation_assumptions_only",
        "method": "central_fractional_difference_after_individual_brightness_profile",
        "common_variance_formula": "2 * var_reference",
        "svd_relative_threshold": _SVD_RELATIVE_THRESHOLD,
        "sweep_id": result.sweep_id,
        "exposure_s": result.exposure_s,
        "baseline_excitation_temperature_eV": result.baseline_excitation_temperature_eV,
        "baseline_intrinsic_gaussian_sigma_m": result.baseline_intrinsic_gaussian_sigma_m,
        "plot_wavelength_min_nm": result.plot_wavelength_min_nm,
        "plot_wavelength_max_nm": result.plot_wavelength_max_nm,
        "excluded_saturated_pixel_count": result.excluded_saturated_pixel_count,
        "input_files": [
            {"label": label, "path": str(path), "sha256": digest}
            for label, path, digest in result.input_files
        ],
        "source_scenario_statuses": [
            {"scenario_id": scenario_id, "status": status}
            for scenario_id, status in result.source_scenario_statuses
        ],
        "rows": [asdict(row) for row in result.rows],
        "arrays_file_sha256": file_sha256(arrays_path),
        "figure_file_sha256": file_sha256(figure_path),
    }
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical_json(payload)).hexdigest()
    manifest_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8", newline="\n",
    )
    return WrittenM1LocalShapeSteps(destination, arrays_path, figure_path, manifest_path)


def validate_m1_local_shape_steps(directory: str | Path) -> ValidatedM1LocalShapeSteps:
    """Check saved hashes and Jacobian/SVD numerical identities."""

    root = Path(directory).resolve()
    manifest_path = root / "m1-local-shape-steps.manifest.json"
    arrays_path = root / "m1-local-shape-steps.npz"
    figure_path = root / "m1-local-shape-steps.png"
    payload: Any = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("schema_version") != "1.0.0":
        raise ValueError("M1 local shape manifest schema is invalid")
    checksum = payload.pop("content_sha256", None)
    if checksum != "sha256:" + hashlib.sha256(_canonical_json(payload)).hexdigest():
        raise ValueError("M1 local shape content hash mismatch")
    if (
        payload.get("validation_status") != "simulation_assumptions_only"
        or payload.get("method")
        != "central_fractional_difference_after_individual_brightness_profile"
        or payload.get("common_variance_formula") != "2 * var_reference"
        or payload.get("svd_relative_threshold") != _SVD_RELATIVE_THRESHOLD
    ):
        raise ValueError("M1 local shape method metadata is invalid")
    if file_sha256(arrays_path) != payload.get("arrays_file_sha256"):
        raise ValueError("M1 local shape arrays hash mismatch")
    if file_sha256(figure_path) != payload.get("figure_file_sha256"):
        raise ValueError("M1 local shape figure hash mismatch")
    rows = payload.get("rows")
    if (
        not isinstance(rows, list) or len(rows) != 2
        or rows[0]["step_fraction"] >= rows[1]["step_fraction"]
    ):
        raise ValueError("M1 local shape step rows are invalid")
    with np.load(arrays_path, allow_pickle=False) as arrays:
        if set(arrays.files) != {"pixel_centers_m", "common_mask", "jacobian"}:
            raise ValueError("M1 local shape array fields are invalid")
        pixel = arrays["pixel_centers_m"]
        mask = arrays["common_mask"]
        jacobian = arrays["jacobian"]
        if (
            pixel.ndim != 1 or pixel.size < 2 or mask.shape != (pixel.size,)
            or mask.dtype != np.dtype("bool") or jacobian.shape != (2, pixel.size, 2)
            or not np.all(np.isfinite(pixel)) or np.any(np.diff(pixel) <= 0.0)
            or not np.isnan(jacobian[:, ~mask]).all()
        ):
            raise ValueError("M1 local shape array shapes are invalid")
        for index, row in enumerate(rows):
            variant_ids = {
                row.get("temperature_minus_id"), row.get("temperature_plus_id"),
                row.get("width_minus_id"), row.get("width_plus_id"),
            }
            limited_ids = row.get("brightness_saturation_limited_ids")
            if (
                not isinstance(limited_ids, list)
                or any(scenario_id not in variant_ids for scenario_id in limited_ids)
            ):
                raise ValueError("M1 local shape brightness-limit identities are invalid")
            if row["status"] != "computed":
                if not np.isnan(jacobian[index]).all():
                    raise ValueError("failed M1 local shape step has Jacobian values")
                continue
            matrix = jacobian[index, mask]
            if not np.all(np.isfinite(matrix)):
                raise ValueError("M1 local shape computed Jacobian is nonfinite")
            svd = svd_diagnostics(matrix, relative_threshold=_SVD_RELATIVE_THRESHOLD)
            norm_t, norm_w = np.linalg.norm(matrix, axis=0)
            cosine = (
                float(np.dot(matrix[:, 0], matrix[:, 1]) / (norm_t * norm_w))
                if norm_t > 1e-8 and norm_w > 1e-8 else None
            )
            expected_condition = (
                svd.condition_number if np.isfinite(svd.condition_number) else None
            )
            if (
                not np.isclose(norm_t, row["temperature_column_norm"], rtol=1e-10, atol=1e-10)
                or not np.isclose(norm_w, row["width_column_norm"], rtol=1e-10, atol=1e-10)
                or (cosine is None) != (row["signed_column_cosine"] is None)
                or (cosine is not None and not np.isclose(
                    cosine, row["signed_column_cosine"], rtol=1e-10, atol=1e-10
                ))
                or not np.isclose(svd.singular_values[0], row["singular_value_1"],
                                  rtol=1e-10, atol=1e-10)
                or not np.isclose(svd.singular_values[1], row["singular_value_2"],
                                  rtol=1e-10, atol=1e-10)
                or row["numerical_rank"] != svd.numerical_rank
                or (expected_condition is None) != (row["condition_number"] is None)
                or (expected_condition is not None and not np.isclose(
                    expected_condition, row["condition_number"], rtol=1e-10, atol=1e-10
                ))
            ):
                raise ValueError("M1 local shape Jacobian diagnostics disagree with arrays")
        if rows[0]["status"] == rows[1]["status"] == "computed":
            finer = jacobian[0, mask]
            coarse = jacobian[1, mask]
            denominator = float(np.linalg.norm(finer))
            expected_change = (
                float(np.linalg.norm(coarse - finer) / denominator)
                if denominator > 1e-8 else None
            )
            if (
                (expected_change is None) != (rows[1]["relative_change_from_finer"] is None)
                or (expected_change is not None and not np.isclose(
                    expected_change, rows[1]["relative_change_from_finer"],
                    rtol=1e-10, atol=1e-10,
                ))
            ):
                raise ValueError("M1 local shape step-change metric disagrees with arrays")
    return ValidatedM1LocalShapeSteps(
        step_count=len(rows),
        computed_count=sum(row["status"] == "computed" for row in rows),
        manifest_file_sha256=file_sha256(manifest_path),
    )

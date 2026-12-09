"""Source-radiance continuum through the CPU instrument versus detector-count template."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray

from arspectwin.atomic import file_sha256
from arspectwin.infer.m1_background_ablation import validate_m1_background_ablation
from arspectwin.infer.m1_joint_backend_audit import validate_m1_joint_backend_audit
from arspectwin.instrument import load_general_spectrometer_config, simulate_general_spectrometer
from arspectwin.simulate.preview import load_m1_simulation_preview_config

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]
Status = Literal[
    "compared",
    "disabled",
    "source_unavailable",
    "grid_qc_failed",
    "no_fit_pixels",
    "numerical_failed",
]


@dataclass(frozen=True)
class M1SourceContinuumRow:
    scenario_id: str
    status: Status
    source_amplitude_W_m2_sr_m: float | None
    target_mid_background_counts: float
    source_peak_background_counts: float | None
    detector_peak_background_counts: float | None
    fit_relative_l2_difference: float | None
    full_relative_l2_difference: float | None
    maximum_fit_absolute_difference_counts: float | None
    source_on_saturated_pixel_count: int | None
    error_type: str | None
    error_message: str | None


@dataclass(frozen=True)
class M1SourceContinuum:
    input_files: tuple[tuple[str, Path, str], ...]
    background_enabled: bool
    source_grid_points_coarse: int | None
    source_grid_points_fine: int | None
    grid_relative_tolerance: float | None
    grid_relative_l1: float | None
    grid_max_pixel_over_peak: float | None
    pixel_centers_m: FloatArray
    fit_masks: BoolArray
    unit_source_background_signal_counts: FloatArray
    source_background_counts: FloatArray
    detector_background_counts: FloatArray
    rows: tuple[M1SourceContinuumRow, ...]


@dataclass(frozen=True)
class WrittenM1SourceContinuum:
    directory: Path
    arrays_path: Path
    manifest_path: Path


@dataclass(frozen=True)
class ValidatedM1SourceContinuum:
    row_count: int
    compared_count: int
    manifest_file_sha256: str


def _source_continuum_shape(wavelength_m: FloatArray, slope_fraction: float) -> FloatArray:
    """Dimensionless positive linear shape, normalized at the source-grid midpoint."""
    wavelength = np.asarray(wavelength_m, dtype=np.float64)
    if (
        wavelength.ndim != 1
        or wavelength.size < 3
        or not np.all(np.isfinite(wavelength))
        or np.any(np.diff(wavelength) <= 0.0)
        or not np.isfinite(slope_fraction)
        or abs(slope_fraction) >= 1.0
    ):
        raise ValueError("invalid source continuum wavelength grid or slope")
    coordinate = (
        2.0
        * (wavelength - 0.5 * (wavelength[0] + wavelength[-1]))
        / (wavelength[-1] - wavelength[0])
    )
    shape = 1.0 + slope_fraction * coordinate
    if np.any(shape <= 0.0):
        raise ValueError("source continuum spectral density shape must remain positive")
    return np.asarray(shape, dtype=np.float64)


def _relative_l2(reference: FloatArray, alternative: FloatArray) -> float:
    norm = float(np.linalg.norm(reference))
    if norm <= 0.0 or not np.isfinite(norm):
        raise ValueError("source continuum reference has zero or nonfinite norm")
    return float(np.linalg.norm(alternative - reference) / norm)


def build_m1_source_continuum(background_directory: str | Path) -> M1SourceContinuum:
    """Propagate one unit-SI source template on two grids and scale it per saved scenario."""
    root = Path(background_directory).resolve()
    background_valid = validate_m1_background_ablation(root)
    background_manifest_path = root / "m1-background-ablation.manifest.json"
    background_arrays_path = root / "m1-background-ablation.npz"
    background = json.loads(background_manifest_path.read_text(encoding="utf-8"))
    config = background["config"]
    inputs = {item["label"]: item for item in background["input_files"]}
    backend_root = Path(inputs["backend_manifest"]["path"]).parent
    backend_valid = validate_m1_joint_backend_audit(backend_root)
    backend = json.loads(Path(inputs["backend_manifest"]["path"]).read_text(encoding="utf-8"))
    cpu_manifest = json.loads(Path(inputs["cpu_manifest"]["path"]).read_text(encoding="utf-8"))
    preview = load_m1_simulation_preview_config(inputs["preview_config"]["path"])
    instrument = load_general_spectrometer_config(inputs["instrument_config"]["path"])
    if (
        not instrument.config.simulation_assumption_only
        or instrument.model.nonlinearity_curvature != 0.0
    ):
        raise ValueError("source continuum requires a simulation-only linear-count instrument")
    with np.load(background_arrays_path, allow_pickle=False) as arrays:
        pixel = np.asarray(arrays["pixel_centers_m"], dtype=np.float64)
        detector_shape = np.asarray(arrays["background_shape"], dtype=np.float64)
        masks = np.asarray(arrays["fit_masks"], dtype=np.bool_)
    with np.load(Path(inputs["backend_arrays"]["path"]), allow_pickle=False) as arrays:
        cpu = np.asarray(arrays["cpu_expected_counts"], dtype=np.float64)
    if not np.array_equal(pixel, instrument.model.pixel_centers_m):
        raise ValueError("source continuum instrument pixel grid differs")
    n = len(backend["scenario_ids"])
    if cpu.shape != (n, pixel.size) or masks.shape != cpu.shape:
        raise ValueError("source continuum scenario arrays differ")
    source_counts = np.full_like(cpu, np.nan)
    detector_counts = np.full_like(cpu, np.nan)
    unit_signal = np.full(pixel.size, np.nan)
    coarse_points = fine_points = None
    grid_relative_l1 = grid_max_pixel = None
    tolerance = (
        preview.config.grid_convergence_relative_tolerance
        if preview.config.grid_convergence_relative_tolerance is not None
        else float(cpu_manifest["config"]["grid_relative_tolerance"])
    )
    grid_ok = False
    grid_error: Exception | None = None
    enabled = bool(config["background_enabled"])
    if enabled:
        coarse_points = preview.config.source_grid_points
        fine_points = 2 * (coarse_points - 1) + 1
        if fine_points > 2_000_001:
            raise ValueError("source continuum refined grid exceeds point limit")
        model = instrument.model
        dark = model.dark_rate_counts_s * model.exposure_s

        def propagate(points: int) -> FloatArray:
            wavelength = np.linspace(
                preview.config.source_wavelength_min_nm * 1e-9,
                preview.config.source_wavelength_max_nm * 1e-9,
                points,
                dtype=np.float64,
            )
            shape = _source_continuum_shape(wavelength, float(config["background_slope_fraction"]))
            observation = simulate_general_spectrometer(
                wavelength,
                shape,
                model,
                rng=None,
                cosmic_ray_probability=0.0,
                max_ilsf_truncated_mass_fraction=(preview.config.max_ilsf_truncated_mass_fraction),
                wavelength_medium=model.wavelength_medium,
            )
            signal = np.asarray(observation.expected_linear_counts - dark, dtype=np.float64)
            if not np.all(np.isfinite(signal)) or np.any(signal < 0.0):
                raise ValueError("source continuum produced invalid detector signal")
            return signal

        try:
            coarse = propagate(coarse_points)
            unit_signal = propagate(fine_points)
            norm = float(np.sum(unit_signal))
            peak = float(np.max(unit_signal))
            if norm <= 0.0 or peak <= 0.0:
                raise ValueError("source continuum unit response is zero")
            difference = np.abs(unit_signal - coarse)
            grid_relative_l1 = float(np.sum(difference) / norm)
            grid_max_pixel = float(np.max(difference) / peak)
            grid_ok = grid_relative_l1 <= tolerance and grid_max_pixel <= tolerance
        except ValueError as error:
            grid_error = error
    else:
        unit_signal = np.zeros(pixel.size, dtype=np.float64)
    midpoint_index = int(np.argmin(np.abs(pixel - 0.5 * (pixel[0] + pixel[-1]))))
    unit_mid = float(unit_signal[midpoint_index]) if grid_ok else 0.0
    if grid_ok and unit_mid <= 0.0:
        grid_ok = False
        grid_error = ValueError("source continuum midpoint response is zero")
    rows: list[M1SourceContinuumRow] = []
    dark = instrument.model.dark_rate_counts_s * instrument.model.exposure_s
    for index, scenario_id in enumerate(backend["scenario_ids"]):
        prior = background["rows"][3 * index]
        target = float(prior["injected_background_amplitude_counts"])
        status: Status = "compared"
        amplitude = source_peak = detector_peak = fit_l2 = full_l2 = max_fit = None
        saturated_count = None
        error_type = error_message = None
        if backend["rows"][index]["status"] not in {"within_tolerance", "outside_tolerance"}:
            status = "source_unavailable"
            error_type = "CpuScenarioUnavailable"
            error_message = str(backend["rows"][index]["status"])
        elif not enabled:
            status = "disabled"
            source_counts[index] = 0.0
            detector_counts[index] = 0.0
        elif not grid_ok:
            status = "grid_qc_failed"
            error_type = type(grid_error).__name__ if grid_error is not None else "GridConvergence"
            error_message = str(grid_error) if grid_error is not None else "grid tolerance exceeded"
            detector_counts[index] = target * detector_shape
        elif not np.any(masks[index]):
            status = "no_fit_pixels"
            detector_counts[index] = target * detector_shape
        else:
            try:
                amplitude = target / unit_mid
                source = amplitude * unit_signal
                detector = target * detector_shape
                if (
                    not np.isfinite(amplitude)
                    or amplitude <= 0.0
                    or not np.all(np.isfinite(source))
                    or np.any(source < 0.0)
                ):
                    raise ValueError("source continuum amplitude or counts are invalid")
                source_counts[index] = source
                detector_counts[index] = detector
                source_peak = float(np.max(source))
                detector_peak = float(np.max(detector))
                fit_l2 = _relative_l2(detector[masks[index]], source[masks[index]])
                full_l2 = _relative_l2(detector, source)
                max_fit = float(np.max(np.abs(source[masks[index]] - detector[masks[index]])))
                saturated_count = int(
                    np.count_nonzero(cpu[index] + source >= instrument.model.full_well_counts)
                )
            except ValueError as error:
                status = "numerical_failed"
                source_counts[index] = np.nan
                detector_counts[index] = np.nan
                amplitude = source_peak = detector_peak = fit_l2 = full_l2 = max_fit = None
                error_type, error_message = type(error).__name__, str(error)
        rows.append(
            M1SourceContinuumRow(
                scenario_id,
                status,
                amplitude,
                target,
                source_peak,
                detector_peak,
                fit_l2,
                full_l2,
                max_fit,
                saturated_count,
                error_type,
                error_message,
            )
        )
    source_files = (
        ("background_manifest", background_manifest_path, background_valid.manifest_file_sha256),
        ("background_arrays", background_arrays_path, file_sha256(background_arrays_path)),
        (
            "backend_manifest",
            Path(inputs["backend_manifest"]["path"]),
            backend_valid.manifest_file_sha256,
        ),
        *(
            (label, Path(item["path"]), item["sha256"])
            for label, item in inputs.items()
            if label != "backend_manifest"
        ),
    )
    return M1SourceContinuum(
        source_files,
        enabled,
        coarse_points,
        fine_points,
        tolerance,
        grid_relative_l1,
        grid_max_pixel,
        pixel,
        masks,
        unit_signal,
        source_counts,
        detector_counts,
        tuple(rows),
    )


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def write_m1_source_continuum(
    result: M1SourceContinuum,
    directory: str | Path,
) -> WrittenM1SourceContinuum:
    for label, path, digest in result.input_files:
        if file_sha256(path) != digest:
            raise ValueError(f"M1 source continuum input changed before write: {label}")
    root = Path(directory).resolve()
    if root.exists():
        raise FileExistsError(f"refusing to overwrite M1 source continuum: {root}")
    root.mkdir(parents=True, exist_ok=False)
    arrays_path = root / "m1-source-continuum.npz"
    manifest_path = root / "m1-source-continuum.manifest.json"
    np.savez_compressed(
        arrays_path,
        pixel_centers_m=result.pixel_centers_m,
        fit_masks=result.fit_masks,
        unit_source_background_signal_counts=result.unit_source_background_signal_counts,
        source_background_counts=result.source_background_counts,
        detector_background_counts=result.detector_background_counts,
    )
    payload: dict[str, Any] = {
        "schema_version": "1.0.0",
        "validation_status": "simulation_assumptions_only",
        "method": "unit_si_source_continuum_through_cpu_response_ilsf_pixel_vs_detector_template",
        "source_amplitude_unit": "W m^-2 sr^-1 m^-1",
        "background_enabled": result.background_enabled,
        "source_grid_points_coarse": result.source_grid_points_coarse,
        "source_grid_points_fine": result.source_grid_points_fine,
        "grid_relative_tolerance": result.grid_relative_tolerance,
        "grid_relative_l1": result.grid_relative_l1,
        "grid_max_pixel_over_peak": result.grid_max_pixel_over_peak,
        "input_files": [
            {"label": label, "path": str(path), "sha256": digest}
            for label, path, digest in result.input_files
        ],
        "rows": [asdict(row) for row in result.rows],
        "arrays_file_sha256": file_sha256(arrays_path),
    }
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    manifest_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return WrittenM1SourceContinuum(root, arrays_path, manifest_path)


def validate_m1_source_continuum(directory: str | Path) -> ValidatedM1SourceContinuum:
    root = Path(directory).resolve()
    manifest_path = root / "m1-source-continuum.manifest.json"
    arrays_path = root / "m1-source-continuum.npz"
    payload: Any = json.loads(manifest_path.read_text(encoding="utf-8"))
    checksum = payload.pop("content_sha256", None)
    if (
        payload.get("schema_version") != "1.0.0"
        or payload.get("validation_status") != "simulation_assumptions_only"
        or payload.get("method")
        != "unit_si_source_continuum_through_cpu_response_ilsf_pixel_vs_detector_template"
        or payload.get("source_amplitude_unit") != "W m^-2 sr^-1 m^-1"
        or checksum != "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    ):
        raise ValueError("M1 source continuum manifest identity is invalid")
    if file_sha256(arrays_path) != payload.get("arrays_file_sha256"):
        raise ValueError("M1 source continuum arrays hash mismatch")
    inputs = payload.get("input_files")
    if not isinstance(inputs, list):
        raise ValueError("M1 source continuum input identities are invalid")
    for item in inputs:
        if file_sha256(Path(item["path"])) != item["sha256"]:
            raise ValueError(f"M1 source continuum input hash mismatch: {item['label']}")
    by_label = {item["label"]: item for item in inputs}
    required = {
        "background_manifest",
        "background_arrays",
        "backend_manifest",
        "backend_arrays",
        "instrument_config",
        "preview_config",
        "cpu_manifest",
    }
    if not required.issubset(by_label) or len(by_label) != len(inputs):
        raise ValueError("M1 source continuum source identities are incomplete")
    background = json.loads(
        Path(by_label["background_manifest"]["path"]).read_text(encoding="utf-8")
    )
    prior_rows = background["rows"]
    with np.load(Path(by_label["background_arrays"]["path"]), allow_pickle=False) as prior_arrays:
        detector_shape = np.asarray(prior_arrays["background_shape"], dtype=np.float64)
        prior_masks = np.asarray(prior_arrays["fit_masks"], dtype=np.bool_)
    with np.load(Path(by_label["backend_arrays"]["path"]), allow_pickle=False) as backend_arrays:
        cpu_expected = np.asarray(backend_arrays["cpu_expected_counts"], dtype=np.float64)
    instrument = load_general_spectrometer_config(by_label["instrument_config"]["path"])
    rows = payload.get("rows")
    if not isinstance(rows, list):
        raise ValueError("M1 source continuum rows are invalid")
    with np.load(arrays_path, allow_pickle=False) as arrays:
        expected_fields = {
            "pixel_centers_m",
            "fit_masks",
            "unit_source_background_signal_counts",
            "source_background_counts",
            "detector_background_counts",
        }
        if set(arrays.files) != expected_fields:
            raise ValueError("M1 source continuum array fields are invalid")
        pixel = arrays["pixel_centers_m"]
        mask = arrays["fit_masks"]
        unit = arrays["unit_source_background_signal_counts"]
        source = arrays["source_background_counts"]
        detector = arrays["detector_background_counts"]
        if (
            pixel.ndim != 1
            or mask.shape != (len(rows), pixel.size)
            or mask.dtype != np.dtype("bool")
            or unit.shape != pixel.shape
            or source.shape != mask.shape
            or detector.shape != mask.shape
            or detector_shape.shape != pixel.shape
            or prior_masks.shape != mask.shape
            or not np.array_equal(mask, prior_masks)
            or cpu_expected.shape != mask.shape
            or len(prior_rows) != 3 * len(rows)
        ):
            raise ValueError("M1 source continuum array shapes are invalid")
        enabled = payload.get("background_enabled")
        if enabled is True:
            coarse = payload.get("source_grid_points_coarse")
            fine = payload.get("source_grid_points_fine")
            tolerance = payload.get("grid_relative_tolerance")
            if (
                not isinstance(coarse, int)
                or fine != 2 * (coarse - 1) + 1
                or not isinstance(tolerance, (float, int))
                or not 0.0 < tolerance < 1.0
            ):
                raise ValueError("M1 source continuum grid contract is invalid")
            if any(row["status"] == "compared" for row in rows) and (
                payload["grid_relative_l1"] is None
                or payload["grid_max_pixel_over_peak"] is None
                or payload["grid_relative_l1"] > tolerance
                or payload["grid_max_pixel_over_peak"] > tolerance
            ):
                raise ValueError("M1 source continuum compared rows failed grid QC")
        elif enabled is False:
            if not np.array_equal(unit, np.zeros(pixel.size)):
                raise ValueError("disabled M1 source continuum unit response must be zero")
        else:
            raise ValueError("M1 source continuum switch is invalid")
        midpoint = int(np.argmin(np.abs(pixel - 0.5 * (pixel[0] + pixel[-1]))))
        for index, row in enumerate(rows):
            target = prior_rows[3 * index]["injected_background_amplitude_counts"]
            if row["scenario_id"] != prior_rows[3 * index]["scenario_id"] or not np.isclose(
                row["target_mid_background_counts"], target, rtol=1e-12, atol=1e-12
            ):
                raise ValueError("M1 source continuum scenario target disagrees")
            status = row["status"]
            if status == "compared":
                if not np.all(np.isfinite(source[index])) or not np.all(
                    np.isfinite(detector[index])
                ):
                    raise ValueError("M1 source continuum compared counts are invalid")
                amplitude = row["source_amplitude_W_m2_sr_m"]
                if not np.allclose(source[index], amplitude * unit, rtol=1e-12, atol=1e-12):
                    raise ValueError("M1 source continuum source amplitude disagrees")
                if not np.allclose(
                    detector[index], target * detector_shape, rtol=1e-12, atol=1e-12
                ):
                    raise ValueError("M1 source continuum detector template disagrees")
                if not np.isclose(
                    source[index, midpoint],
                    row["target_mid_background_counts"],
                    rtol=1e-12,
                    atol=1e-12,
                ):
                    raise ValueError("M1 source continuum midpoint normalization disagrees")
                if not np.isclose(
                    _relative_l2(detector[index, mask[index]], source[index, mask[index]]),
                    row["fit_relative_l2_difference"],
                    rtol=1e-10,
                    atol=1e-10,
                ):
                    raise ValueError("M1 source continuum fit difference disagrees")
                if not np.isclose(
                    _relative_l2(detector[index], source[index]),
                    row["full_relative_l2_difference"],
                    rtol=1e-10,
                    atol=1e-10,
                ):
                    raise ValueError("M1 source continuum full difference disagrees")
                if (
                    not np.isclose(
                        row["source_peak_background_counts"],
                        np.max(source[index]),
                        rtol=1e-10,
                        atol=1e-10,
                    )
                    or not np.isclose(
                        row["detector_peak_background_counts"],
                        np.max(detector[index]),
                        rtol=1e-10,
                        atol=1e-10,
                    )
                    or not np.isclose(
                        row["maximum_fit_absolute_difference_counts"],
                        np.max(np.abs(source[index, mask[index]] - detector[index, mask[index]])),
                        rtol=1e-10,
                        atol=1e-10,
                    )
                    or row["source_on_saturated_pixel_count"]
                    != int(
                        np.count_nonzero(
                            cpu_expected[index] + source[index] >= instrument.model.full_well_counts
                        )
                    )
                ):
                    raise ValueError("M1 source continuum pixel metrics disagree")
            elif status == "disabled":
                if not np.array_equal(source[index], np.zeros(pixel.size)) or not np.array_equal(
                    detector[index], np.zeros(pixel.size)
                ):
                    raise ValueError("disabled M1 source continuum counts must be zero")
            elif status in {
                "source_unavailable",
                "grid_qc_failed",
                "no_fit_pixels",
                "numerical_failed",
            }:
                if not np.isnan(source[index]).all():
                    raise ValueError("failed M1 source continuum counts must remain NaN")
            else:
                raise ValueError("M1 source continuum status is invalid")
    return ValidatedM1SourceContinuum(
        len(rows),
        sum(row["status"] == "compared" for row in rows),
        file_sha256(manifest_path),
    )

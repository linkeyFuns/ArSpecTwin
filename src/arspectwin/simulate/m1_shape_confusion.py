"""Common-weight geometry of two finite M1 scenario shape changes."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray

from arspectwin.atomic import file_sha256
from arspectwin.infer.m1_counts import detector_count_standard_deviation_counts
from arspectwin.instrument import load_general_spectrometer_config
from arspectwin.simulate.m1_scenario_noise_exposure import (
    _profile_brightness_distance,
    validate_m1_scenario_noise_exposure_report,
)
from arspectwin.simulate.m1_scenario_sweep import validate_m1_scenario_sweep_artifact

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]
ConfusionStatus = Literal[
    "compared", "source_unavailable", "no_common_pixels", "reference_zero_signal",
    "profile_failed", "zero_shape_residual", "numerical_failed",
]
_ROUNDOFF_DISTANCE2 = 1e-16


@dataclass(frozen=True)
class M1ShapeConfusionRow:
    exposure_s: float
    status: ConfusionStatus
    common_usable_pixel_count: int | None
    excluded_saturated_pixel_count: int | None
    brightness_scale_a: float | None
    brightness_scale_b: float | None
    brightness_saturation_limited_a: bool | None
    brightness_saturation_limited_b: bool | None
    shape_distance_a: float | None
    shape_distance_b: float | None
    signed_cosine: float | None
    absolute_cosine: float | None
    orthogonal_fraction: float | None


@dataclass(frozen=True)
class M1ShapeConfusion:
    sweep_id: str
    reference_scenario_id: str
    scenario_a_id: str
    scenario_b_id: str
    exposures_s: tuple[float, ...]
    pixel_centers_m: FloatArray
    plot_wavelength_min_nm: float
    plot_wavelength_max_nm: float
    input_files: tuple[tuple[str, Path, str], ...]
    common_mask: BoolArray
    standardized_residual: FloatArray
    rows: tuple[M1ShapeConfusionRow, ...]


@dataclass(frozen=True)
class WrittenM1ShapeConfusion:
    directory: Path
    arrays_path: Path
    figure_path: Path
    manifest_path: Path


@dataclass(frozen=True)
class ValidatedM1ShapeConfusion:
    exposure_count: int
    compared_count: int
    manifest_file_sha256: str


def _shape_cosine(first: FloatArray, second: FloatArray) -> float:
    """Cosine of two already whitened, brightness-profiled residual vectors."""

    a = np.asarray(first, dtype=np.float64)
    b = np.asarray(second, dtype=np.float64)
    if (
        a.ndim != 1 or a.shape != b.shape or a.size == 0
        or not np.all(np.isfinite(a)) or not np.all(np.isfinite(b))
    ):
        raise ValueError("invalid shape-residual vectors")
    norm2_a = float(np.dot(a, a))
    norm2_b = float(np.dot(b, b))
    if norm2_a <= _ROUNDOFF_DISTANCE2 or norm2_b <= _ROUNDOFF_DISTANCE2:
        raise ValueError("zero shape residual prevents cosine")
    with np.errstate(over="ignore", divide="ignore", invalid="ignore"):
        cosine = float(np.dot(a, b) / np.sqrt(norm2_a * norm2_b))
    if not np.isfinite(cosine) or abs(cosine) > 1.0 + 1e-10:
        raise ValueError("nonfinite shape-residual cosine")
    return float(np.clip(cosine, -1.0, 1.0))


def compare_m1_scenario_shape_confusion(
    noise_report_path: str | Path,
    scenario_directory: str | Path,
    instrument_config_path: str | Path,
    scenario_a_id: str,
    scenario_b_id: str,
) -> M1ShapeConfusion:
    """Compare two finite scenario changes on a common mask and symmetric fixed metric."""

    if scenario_a_id == scenario_b_id:
        raise ValueError("M1 shape confusion requires distinct scenarios")
    noise_path = Path(noise_report_path).resolve()
    noise_validated = validate_m1_scenario_noise_exposure_report(noise_path)
    noise: dict[str, Any] = json.loads(noise_path.read_text(encoding="utf-8"))
    if noise["schema_version"] != "1.1.0":
        raise ValueError("M1 shape confusion requires schema 1.1.0 noise report")
    scenario_root = Path(scenario_directory).resolve()
    scenario_validated = validate_m1_scenario_sweep_artifact(scenario_root)
    scenario_manifest_path = scenario_root / "m1-scenarios.manifest.json"
    scenario_arrays_path = scenario_root / "m1-scenarios.npz"
    instrument = load_general_spectrometer_config(instrument_config_path)
    if (
        noise["scenario_manifest_file_sha256"] != file_sha256(scenario_manifest_path)
        or noise["scenario_arrays_file_sha256"] != file_sha256(scenario_arrays_path)
        or noise["instrument_config_file_sha256"] != instrument.file_hash
        or noise["sweep_id"] != scenario_validated.sweep_id
    ):
        raise ValueError("M1 shape confusion source identities do not match noise report")
    manifest: dict[str, Any] = json.loads(scenario_manifest_path.read_text(encoding="utf-8"))
    scenario_ids = tuple(str(item["scenario_id"]) for item in manifest["scenario_rows"])
    reference_id = scenario_ids[0]
    if (
        scenario_a_id not in scenario_ids or scenario_b_id not in scenario_ids
        or reference_id in {scenario_a_id, scenario_b_id}
    ):
        raise ValueError("M1 shape confusion requires two non-reference scenario IDs")
    if noise["reference_scenario_id"] != reference_id:
        raise ValueError("M1 shape confusion reference identity differs")
    index_a = scenario_ids.index(scenario_a_id)
    index_b = scenario_ids.index(scenario_b_id)
    with np.load(scenario_arrays_path, allow_pickle=False) as arrays:
        pixel = np.asarray(arrays["pixel_centers_m"], dtype=np.float64)
        expected_base = np.asarray(arrays["expected_linear_counts"], dtype=np.float64)
    model = instrument.model
    if not np.array_equal(pixel, model.pixel_centers_m):
        raise ValueError("M1 shape confusion pixels differ from instrument")
    if model.nonlinearity_curvature != 0.0:
        raise ValueError("M1 shape confusion requires linear exposure scaling")
    bad = np.zeros(pixel.size, dtype=np.bool_)
    if model.bad_pixel_indices:
        bad[np.asarray(model.bad_pixel_indices, dtype=np.int64)] = True
    exposures = tuple(float(value) for value in noise["exposures_s"])
    common_masks = np.zeros((len(exposures), pixel.size), dtype=np.bool_)
    residuals = np.full((len(exposures), 2, pixel.size), np.nan)
    rows: list[M1ShapeConfusionRow] = []
    for exposure_index, exposure_s in enumerate(exposures):
        source_rows = noise["rows"][
            exposure_index * len(scenario_ids):(exposure_index + 1) * len(scenario_ids)
        ]
        if any(source_rows[index]["status"] != "compared" for index in (0, index_a, index_b)):
            rows.append(M1ShapeConfusionRow(
                exposure_s, "source_unavailable", None, None, None, None,
                None, None, None, None, None, None, None,
            ))
            continue
        with np.errstate(over="ignore", invalid="ignore"):
            expected = expected_base * (exposure_s / model.exposure_s)
        reference, first, second = expected[[0, index_a, index_b]]
        if (
            any(not np.all(np.isfinite(value)) or np.any(value < 0.0)
                for value in (reference, first, second))
        ):
            rows.append(M1ShapeConfusionRow(
                exposure_s, "numerical_failed", None, None, None, None,
                None, None, None, None, None, None, None,
            ))
            continue
        saturated = (
            (reference >= model.full_well_counts) | (first >= model.full_well_counts)
            | (second >= model.full_well_counts)
        )
        usable = ~bad & ~saturated
        count = int(np.count_nonzero(usable))
        saturated_count = int(np.count_nonzero(saturated & ~bad))
        common_masks[exposure_index] = usable
        if count == 0:
            rows.append(M1ShapeConfusionRow(
                exposure_s, "no_common_pixels", 0, saturated_count, None, None,
                None, None, None, None, None, None, None,
            ))
            continue
        var_ref = detector_count_standard_deviation_counts(reference, model) ** 2
        var_a = detector_count_standard_deviation_counts(first, model) ** 2
        var_b = detector_count_standard_deviation_counts(second, model) ** 2
        variance = var_ref + 0.5 * (var_a + var_b)
        dark_counts = model.dark_rate_counts_s * exposure_s
        ref_signal = np.maximum(reference - dark_counts, 0.0)
        a_signal = np.maximum(first - dark_counts, 0.0)
        b_signal = np.maximum(second - dark_counts, 0.0)
        headroom = np.full(count, model.full_well_counts - dark_counts)
        scale_a: float | None = None
        scale_b: float | None = None
        limited_a: bool | None = None
        limited_b: bool | None = None
        try:
            scale_a, _, limited_a = _profile_brightness_distance(
                ref_signal[usable], a_signal[usable], variance[usable], headroom
            )
            scale_b, _, limited_b = _profile_brightness_distance(
                ref_signal[usable], b_signal[usable], variance[usable], headroom
            )
        except ValueError as error:
            status: ConfusionStatus = (
                "reference_zero_signal" if "zero reference signal" in str(error)
                else "profile_failed"
            )
            rows.append(M1ShapeConfusionRow(
                exposure_s, status, count, saturated_count, None, None,
                None, None, None, None, None, None, None,
            ))
            continue
        with np.errstate(over="ignore", divide="ignore", invalid="ignore"):
            vector_a = (a_signal[usable] - scale_a * ref_signal[usable]) / np.sqrt(
                variance[usable]
            )
            vector_b = (b_signal[usable] - scale_b * ref_signal[usable]) / np.sqrt(
                variance[usable]
            )
        if not np.all(np.isfinite(vector_a)) or not np.all(np.isfinite(vector_b)):
            rows.append(M1ShapeConfusionRow(
                exposure_s, "numerical_failed", count, saturated_count, None, None,
                None, None, None, None, None, None, None,
            ))
            continue
        residuals[exposure_index, 0, usable] = vector_a
        residuals[exposure_index, 1, usable] = vector_b
        norm_a = float(np.linalg.norm(vector_a))
        norm_b = float(np.linalg.norm(vector_b))
        try:
            cosine = _shape_cosine(vector_a, vector_b)
        except ValueError as error:
            status = "zero_shape_residual" if "zero shape residual" in str(error) else (
                "numerical_failed"
            )
            rows.append(M1ShapeConfusionRow(
                exposure_s, status, count, saturated_count, scale_a, scale_b,
                limited_a, limited_b, norm_a, norm_b, None, None, None,
            ))
            continue
        rows.append(M1ShapeConfusionRow(
            exposure_s, "compared", count, saturated_count, scale_a, scale_b,
            limited_a, limited_b, norm_a, norm_b, cosine, abs(cosine),
            float(np.sqrt(max(0.0, 1.0 - cosine**2))),
        ))
    input_files = (
        ("noise_report", noise_path, noise_validated.file_sha256),
        ("scenario_manifest", scenario_manifest_path, file_sha256(scenario_manifest_path)),
        ("scenario_arrays", scenario_arrays_path, file_sha256(scenario_arrays_path)),
        ("instrument_config", instrument.path, instrument.file_hash),
    )
    for label, path, digest in input_files:
        if file_sha256(path) != digest:
            raise ValueError(f"M1 shape confusion input changed during run: {label}")
    return M1ShapeConfusion(
        sweep_id=scenario_validated.sweep_id, reference_scenario_id=reference_id,
        scenario_a_id=scenario_a_id, scenario_b_id=scenario_b_id,
        exposures_s=exposures, pixel_centers_m=pixel,
        plot_wavelength_min_nm=float(manifest["plot_wavelength_min_nm"]),
        plot_wavelength_max_nm=float(manifest["plot_wavelength_max_nm"]),
        input_files=input_files, common_mask=common_masks,
        standardized_residual=residuals, rows=tuple(rows),
    )


def _render_confusion(report: M1ShapeConfusion, path: Path) -> float | None:
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    figure = Figure(figsize=(12.0, 7.5), layout="constrained")
    FigureCanvasAgg(figure)
    upper, lower = figure.subplots(2, 1)
    compared = [index for index, row in enumerate(report.rows) if row.status == "compared"]
    selected = (
        min(compared, key=lambda index: abs(index - len(report.rows) // 2))
        if compared else None
    )
    if selected is not None:
        wavelength_nm = report.pixel_centers_m * 1e9
        upper.plot(wavelength_nm, report.standardized_residual[selected, 0],
                   label=report.scenario_a_id, linewidth=1.0)
        upper.plot(wavelength_nm, report.standardized_residual[selected, 1],
                   label=report.scenario_b_id, linewidth=1.0)
        upper.set_xlim(report.plot_wavelength_min_nm, report.plot_wavelength_max_nm)
        upper.set_title(f"Common-weight shape residuals at {report.exposures_s[selected]:.3g} s")
        upper.legend(fontsize=8)
    else:
        upper.text(0.5, 0.5, "No comparable exposure", ha="center", va="center")
    upper.set_xlabel("Wavelength (nm)")
    upper.set_ylabel("Signed residual / common count std")
    upper.grid(True, alpha=0.2)
    x = [row.exposure_s for row in report.rows if row.signed_cosine is not None]
    signed = [row.signed_cosine for row in report.rows if row.signed_cosine is not None]
    absolute = [row.absolute_cosine for row in report.rows if row.absolute_cosine is not None]
    if x:
        lower.plot(x, signed, "o-", label="signed cosine")
        lower.plot(x, absolute, "s--", label="absolute cosine")
        lower.set_xscale("log")
        lower.legend(fontsize=8)
    lower.axhline(0.0, color="black", linewidth=0.6)
    cosine_extent = min(1.05, max(0.1, max((abs(value) for value in signed), default=0.0) * 1.25))
    lower.set_ylim(-cosine_extent, cosine_extent)
    lower.set_xlabel("Assumed exposure (s)")
    lower.set_ylabel("Shape-residual cosine")
    lower.grid(True, alpha=0.2)
    figure.suptitle("M1 finite-scenario shape geometry — simulation assumptions only")
    figure.savefig(path, dpi=170)
    return report.exposures_s[selected] if selected is not None else None


def _canonical_json(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def write_m1_shape_confusion(
    report: M1ShapeConfusion, directory: str | Path
) -> WrittenM1ShapeConfusion:
    """Persist a non-overwriting pixel geometry report bound to its physical inputs."""

    for label, path, digest in report.input_files:
        if file_sha256(path) != digest:
            raise ValueError(f"M1 shape confusion input changed before write: {label}")
    destination = Path(directory).resolve()
    if destination.exists():
        raise FileExistsError(f"refusing to overwrite M1 shape confusion: {destination}")
    destination.mkdir(parents=True, exist_ok=False)
    arrays_path = destination / "m1-shape-confusion.npz"
    figure_path = destination / "m1-shape-confusion.png"
    manifest_path = destination / "m1-shape-confusion.manifest.json"
    np.savez_compressed(
        arrays_path, pixel_centers_m=report.pixel_centers_m,
        common_mask=report.common_mask,
        standardized_residual=report.standardized_residual,
    )
    figure_exposure = _render_confusion(report, figure_path)
    payload: dict[str, Any] = {
        "schema_version": "1.0.0",
        "validation_status": "simulation_assumptions_only",
        "geometry_assumption": "common_mask_symmetric_fixed_diagonal_count_metric",
        "common_variance_formula": "var_reference + (var_a + var_b)/2",
        "roundoff_distance2_floor": _ROUNDOFF_DISTANCE2,
        "sweep_id": report.sweep_id,
        "reference_scenario_id": report.reference_scenario_id,
        "scenario_a_id": report.scenario_a_id,
        "scenario_b_id": report.scenario_b_id,
        "exposures_s": report.exposures_s,
        "plot_wavelength_min_nm": report.plot_wavelength_min_nm,
        "plot_wavelength_max_nm": report.plot_wavelength_max_nm,
        "figure_exposure_s": figure_exposure,
        "input_files": [
            {"label": label, "path": str(path), "sha256": digest}
            for label, path, digest in report.input_files
        ],
        "rows": [asdict(row) for row in report.rows],
        "arrays_file_sha256": file_sha256(arrays_path),
        "figure_file_sha256": file_sha256(figure_path),
    }
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical_json(payload)).hexdigest()
    manifest_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8", newline="\n",
    )
    return WrittenM1ShapeConfusion(destination, arrays_path, figure_path, manifest_path)


def validate_m1_shape_confusion(directory: str | Path) -> ValidatedM1ShapeConfusion:
    """Check saved hashes, masks and cosine identities without claiming physical validity."""

    root = Path(directory).resolve()
    manifest_path = root / "m1-shape-confusion.manifest.json"
    arrays_path = root / "m1-shape-confusion.npz"
    figure_path = root / "m1-shape-confusion.png"
    payload: Any = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("schema_version") != "1.0.0":
        raise ValueError("M1 shape confusion manifest schema is invalid")
    checksum = payload.pop("content_sha256", None)
    if checksum != "sha256:" + hashlib.sha256(_canonical_json(payload)).hexdigest():
        raise ValueError("M1 shape confusion content hash mismatch")
    if (
        payload.get("validation_status") != "simulation_assumptions_only"
        or payload.get("geometry_assumption")
        != "common_mask_symmetric_fixed_diagonal_count_metric"
        or payload.get("common_variance_formula") != "var_reference + (var_a + var_b)/2"
        or payload.get("roundoff_distance2_floor") != _ROUNDOFF_DISTANCE2
    ):
        raise ValueError("M1 shape confusion method metadata is invalid")
    if file_sha256(arrays_path) != payload.get("arrays_file_sha256"):
        raise ValueError("M1 shape confusion arrays hash mismatch")
    if file_sha256(figure_path) != payload.get("figure_file_sha256"):
        raise ValueError("M1 shape confusion figure hash mismatch")
    exposures = payload.get("exposures_s")
    rows = payload.get("rows")
    if (
        not isinstance(exposures, list) or not exposures
        or not isinstance(rows, list) or len(rows) != len(exposures)
        or payload.get("scenario_a_id") == payload.get("scenario_b_id")
    ):
        raise ValueError("M1 shape confusion row topology is invalid")
    with np.load(arrays_path, allow_pickle=False) as arrays:
        if set(arrays.files) != {
            "pixel_centers_m", "common_mask", "standardized_residual"
        }:
            raise ValueError("M1 shape confusion array fields are invalid")
        pixel = arrays["pixel_centers_m"]
        mask = arrays["common_mask"]
        residual = arrays["standardized_residual"]
        if (
            pixel.ndim != 1 or pixel.size < 2
            or mask.shape != (len(exposures), pixel.size)
            or residual.shape != (len(exposures), 2, pixel.size)
            or mask.dtype != np.dtype("bool")
            or not np.all(np.isfinite(pixel)) or np.any(np.diff(pixel) <= 0.0)
        ):
            raise ValueError("M1 shape confusion array shapes are invalid")
        for index, (exposure, row) in enumerate(zip(exposures, rows, strict=True)):
            if not isinstance(row, dict) or row.get("exposure_s") != exposure:
                raise ValueError("M1 shape confusion row order is invalid")
            if not np.isnan(residual[index, :, ~mask[index]]).all():
                raise ValueError("M1 shape confusion excluded pixels contain residuals")
            if row.get("status") in {"compared", "zero_shape_residual"}:
                vectors = residual[index][:, mask[index]]
                if (
                    not np.all(np.isfinite(vectors))
                    or row.get("common_usable_pixel_count") != int(np.count_nonzero(mask[index]))
                ):
                    raise ValueError("M1 shape confusion usable residuals are invalid")
                norm_a = float(np.linalg.norm(vectors[0]))
                norm_b = float(np.linalg.norm(vectors[1]))
                saved_norm_a = row.get("shape_distance_a")
                saved_norm_b = row.get("shape_distance_b")
                if (
                    not isinstance(saved_norm_a, (int, float))
                    or not isinstance(saved_norm_b, (int, float))
                    or not np.isclose(norm_a, saved_norm_a, rtol=1e-10, atol=1e-10)
                    or not np.isclose(norm_b, saved_norm_b, rtol=1e-10, atol=1e-10)
                ):
                    raise ValueError("M1 shape confusion residual norms disagree")
                if row["status"] == "compared":
                    cosine = _shape_cosine(vectors[0], vectors[1])
                    saved_cosine = row.get("signed_cosine")
                    saved_absolute = row.get("absolute_cosine")
                    saved_orthogonal = row.get("orthogonal_fraction")
                    if (
                        not isinstance(saved_cosine, (int, float))
                        or not isinstance(saved_absolute, (int, float))
                        or not isinstance(saved_orthogonal, (int, float))
                        or not np.isclose(cosine, saved_cosine, rtol=1e-10, atol=1e-10)
                        or not np.isclose(abs(cosine), saved_absolute, rtol=1e-10, atol=1e-10)
                        or not np.isclose(
                            np.sqrt(max(0.0, 1.0 - cosine**2)), saved_orthogonal,
                            rtol=1e-10, atol=1e-10,
                        )
                    ):
                        raise ValueError("M1 shape confusion cosine disagrees with pixels")
                elif row.get("signed_cosine") is not None:
                    raise ValueError("zero M1 shape residual has a cosine")
                elif norm_a**2 > _ROUNDOFF_DISTANCE2 and norm_b**2 > _ROUNDOFF_DISTANCE2:
                    raise ValueError("M1 shape residual is not at the round-off floor")
            elif row.get("status") in {
                "source_unavailable", "no_common_pixels", "reference_zero_signal",
                "profile_failed", "numerical_failed",
            }:
                if not np.isnan(residual[index]).all():
                    raise ValueError("failed M1 shape confusion row has residuals")
            else:
                raise ValueError("M1 shape confusion status is invalid")
    return ValidatedM1ShapeConfusion(
        exposure_count=len(exposures),
        compared_count=sum(row["status"] == "compared" for row in rows),
        manifest_file_sha256=file_sha256(manifest_path),
    )

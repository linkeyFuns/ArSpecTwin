"""Deterministic ILSF-width contrast on one pixel grid, not a detection test."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np
from numpy.typing import NDArray

from arspectwin.atomic import file_sha256
from arspectwin.infer.m1_counts import detector_count_standard_deviation_counts
from arspectwin.instrument import GeneralSpectrometerModel, load_general_spectrometer_config
from arspectwin.simulate.preview import validate_m1_simulation_preview_artifact

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]
LABELS = ("narrow", "nominal", "broad")
MANIFEST_NAME = "m1-ilsf-contrast.manifest.json"
ARRAYS_NAME = "m1-ilsf-contrast.npz"
FIGURE_NAME = "m1-ilsf-contrast.png"
METHOD = "matched_intrinsic_preview_expected_counts_per_pixel_nominal_noise_scale"


@dataclass(frozen=True)
class IlsfContrast:
    pixel_centers_m: FloatArray
    line_window_mask: BoolArray
    nominal_counts: FloatArray
    narrow_counts: FloatArray
    broad_counts: FloatArray
    nominal_sigma_counts: FloatArray
    narrow_delta_counts: FloatArray
    broad_delta_counts: FloatArray
    narrow_delta_over_sigma: FloatArray
    broad_delta_over_sigma: FloatArray
    narrow_summary: dict[str, float | int]
    broad_summary: dict[str, float | int]


@dataclass(frozen=True)
class BuiltM1IlsfContrast:
    contrast: IlsfContrast
    sources: tuple[dict[str, str], ...]
    ilsf_fwhm_m: tuple[float, float, float]
    focus_wavelength_m: float
    line_half_window_m: float
    atomic_snapshot_sha256: str
    line_selection_sha256: str


@dataclass(frozen=True)
class WrittenM1IlsfContrast:
    directory: Path
    manifest_path: Path
    arrays_path: Path
    figure_path: Path


def _summary(delta: FloatArray, scaled: FloatArray, mask: BoolArray) -> dict[str, float | int]:
    local = np.abs(scaled[mask])
    return {
        "maximum_absolute_difference_counts": float(np.max(np.abs(delta))),
        "maximum_absolute_difference_over_nominal_sigma": float(np.max(np.abs(scaled))),
        "line_window_pixel_count": int(np.count_nonzero(mask)),
        "line_window_pixels_at_or_above_1sigma": int(np.count_nonzero(local >= 1.0)),
        "line_window_pixels_at_or_above_3sigma": int(np.count_nonzero(local >= 3.0)),
    }


def compute_ilsf_contrast(
    *,
    pixel_centers_m: FloatArray,
    line_centers_m: FloatArray,
    nominal_counts: FloatArray,
    narrow_counts: FloatArray,
    broad_counts: FloatArray,
    nominal_sigma_counts: FloatArray,
    line_half_window_m: float,
) -> IlsfContrast:
    """Compare expected counts; sigma is descriptive, not a detection threshold."""
    pixel = np.asarray(pixel_centers_m, dtype=np.float64)
    lines = np.asarray(line_centers_m, dtype=np.float64)
    counts = tuple(np.asarray(value, dtype=np.float64) for value in (
        nominal_counts, narrow_counts, broad_counts, nominal_sigma_counts,
    ))
    if (pixel.ndim != 1 or pixel.size < 2 or np.any(np.diff(pixel) <= 0.0)
            or lines.ndim != 1 or lines.size == 0 or not np.all(np.isfinite(lines))
            or any(value.shape != pixel.shape or not np.all(np.isfinite(value))
                   for value in counts)
            or not np.isfinite(line_half_window_m) or line_half_window_m <= 0.0):
        raise ValueError("ILSF contrast arrays, wavelength axis, or line window are invalid")
    nominal, narrow, broad, sigma = counts
    if any(np.any(value < 0.0) for value in (nominal, narrow, broad)):
        raise ValueError("ILSF contrast expected counts must be nonnegative")
    if np.any(sigma <= 0.0):
        raise ValueError("ILSF contrast noise scale must be positive")
    mask = np.any(np.abs(pixel[:, None] - lines[None, :]) <= line_half_window_m, axis=1)
    if not np.any(mask):
        raise ValueError("ILSF contrast line window contains no pixels")
    narrow_delta = narrow - nominal
    broad_delta = broad - nominal
    narrow_scaled = narrow_delta / sigma
    broad_scaled = broad_delta / sigma
    return IlsfContrast(
        pixel, mask, nominal, narrow, broad, sigma,
        narrow_delta, broad_delta, narrow_scaled, broad_scaled,
        _summary(narrow_delta, narrow_scaled, mask),
        _summary(broad_delta, broad_scaled, mask),
    )


def _source(directory: Path, label: str) -> tuple[dict[str, Any], dict[str, FloatArray],
                                                 GeneralSpectrometerModel, dict[str, str]]:
    validate_m1_simulation_preview_artifact(directory)
    manifest_path = directory / "spectrum-preview.manifest.json"
    arrays_path = directory / "spectrum-preview.npz"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    source_manifest = directory.parent / "source" / "m1-source-continuum.manifest.json"
    source = json.loads(source_manifest.read_text(encoding="utf-8"))
    inputs = {item["label"]: item for item in source["input_files"]}
    config_path = Path(inputs["instrument_config"]["path"]).resolve()
    config = load_general_spectrometer_config(config_path)
    if (config.file_hash != inputs["instrument_config"]["sha256"]
            or config.file_hash != manifest["instrument_config_file_sha256"]
            or not config.config.simulation_assumption_only
            or manifest["stochastic_detector_enabled"] is not False):
        raise ValueError(f"ILSF contrast instrument identity is invalid: {label}")
    with np.load(arrays_path, allow_pickle=False) as saved:
        arrays = {key: np.asarray(saved[key], dtype=np.float64) for key in (
            "source_wavelength_m", "intrinsic_spectral_density_W_m2_sr_m",
            "selected_line_wavelength_m", "integrated_line_radiance_W_m2_sr",
            "pixel_centers_m", "expected_linear_counts",
        )}
    record = {
        "label": label, "preview_directory": str(directory),
        "preview_manifest_sha256": file_sha256(manifest_path),
        "preview_arrays_sha256": file_sha256(arrays_path),
        "instrument_config_path": str(config_path),
        "instrument_config_sha256": config.file_hash,
    }
    return manifest, arrays, config.model, record


def _only_width_differs(models: tuple[GeneralSpectrometerModel, ...]) -> tuple[float, ...]:
    reference = models[1]
    for model in models:
        for field in fields(GeneralSpectrometerModel):
            if field.name in {"model_id", "ilsf_fwhm_m"}:
                continue
            left = getattr(reference, field.name)
            right = getattr(model, field.name)
            same = np.array_equal(left, right) if isinstance(left, np.ndarray) else left == right
            if not same:
                raise ValueError(f"ILSF contrast other instrument setting differs: {field.name}")
        if np.any(model.ilsf_lorentz_fraction != 0.0):
            raise ValueError("ILSF contrast requires Gaussian-only ILSF")
        if not np.all(model.ilsf_fwhm_m == model.ilsf_fwhm_m[0]):
            raise ValueError("ILSF contrast requires constant ILSF FWHM")
    widths = tuple(float(model.ilsf_fwhm_m[0]) for model in models)
    if not widths[0] < widths[1] < widths[2]:
        raise ValueError("ILSF contrast widths must be narrow < nominal < broad")
    return widths


def build_m1_ilsf_contrast(
    narrow_preview_directory: str | Path,
    nominal_preview_directory: str | Path,
    broad_preview_directory: str | Path,
    *, line_half_window_m: float = 0.5e-9,
) -> BuiltM1IlsfContrast:
    roots = tuple(Path(path).resolve() for path in (
        narrow_preview_directory, nominal_preview_directory, broad_preview_directory,
    ))
    loaded = tuple(_source(root, label) for root, label in zip(roots, LABELS, strict=True))
    manifests = tuple(item[0] for item in loaded)
    arrays = tuple(item[1] for item in loaded)
    widths = _only_width_differs(tuple(item[2] for item in loaded))
    nominal_manifest = manifests[1]
    shared_manifest_keys = (
        "atomic_snapshot_file_sha256", "line_selection_file_sha256",
        "preview_config_file_sha256", "selected_transition_ids", "assumptions",
        "wavelength_medium", "line_selection_review_status",
    )
    if any(
        manifest[key] != nominal_manifest[key]
        for manifest in manifests for key in shared_manifest_keys
    ):
        raise ValueError("ILSF contrast source identities or physical assumptions differ")
    intrinsic_keys = (
        "source_wavelength_m", "intrinsic_spectral_density_W_m2_sr_m",
        "selected_line_wavelength_m", "integrated_line_radiance_W_m2_sr",
        "pixel_centers_m",
    )
    if any(
        not np.array_equal(item[key], arrays[1][key])
        for item in arrays for key in intrinsic_keys
    ):
        raise ValueError("ILSF contrast intrinsic spectrum or pixel axis differs")
    nominal = arrays[1]
    sigma = detector_count_standard_deviation_counts(
        nominal["expected_linear_counts"], loaded[1][2]
    )
    contrast = compute_ilsf_contrast(
        pixel_centers_m=nominal["pixel_centers_m"],
        line_centers_m=nominal["selected_line_wavelength_m"],
        nominal_counts=nominal["expected_linear_counts"],
        narrow_counts=arrays[0]["expected_linear_counts"],
        broad_counts=arrays[2]["expected_linear_counts"],
        nominal_sigma_counts=sigma,
        line_half_window_m=line_half_window_m,
    )
    focus = float(nominal["selected_line_wavelength_m"][np.argmax(
        nominal["integrated_line_radiance_W_m2_sr"]
    )])
    return BuiltM1IlsfContrast(
        contrast, tuple(item[3] for item in loaded),
        (widths[0], widths[1], widths[2]), focus, line_half_window_m,
        str(nominal_manifest["atomic_snapshot_file_sha256"]),
        str(nominal_manifest["line_selection_file_sha256"]),
    )


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def _figure(result: BuiltM1IlsfContrast, path: Path) -> None:
    c = result.contrast
    x = c.pixel_centers_m * 1e9
    focus_nm = result.focus_wavelength_m * 1e9
    selected = np.abs(x - focus_nm) <= 1.5
    fig, axes = plt.subplots(3, 1, figsize=(9.2, 8.2), sharex=True, layout="constrained")
    widths_nm = np.asarray(result.ilsf_fwhm_m) * 1e9
    axes[0].plot(x[selected], c.narrow_counts[selected], label=f"{widths_nm[0]:.2f} nm")
    axes[0].plot(x[selected], c.nominal_counts[selected], label=f"{widths_nm[1]:.2f} nm")
    axes[0].plot(x[selected], c.broad_counts[selected], label=f"{widths_nm[2]:.2f} nm")
    axes[0].set_ylabel("Expected counts / pixel")
    axes[0].legend()
    axes[1].plot(x[selected], c.narrow_delta_counts[selected], label="narrow - nominal")
    axes[1].plot(x[selected], c.broad_delta_counts[selected], label="broad - nominal")
    axes[1].axhline(0.0, color="0.5", linewidth=0.8)
    axes[1].set_ylabel("Count difference")
    axes[1].legend()
    axes[2].plot(x[selected], c.narrow_delta_over_sigma[selected])
    axes[2].plot(x[selected], c.broad_delta_over_sigma[selected])
    axes[2].axhline(1.0, color="0.5", linestyle="--", linewidth=0.8)
    axes[2].axhline(-1.0, color="0.5", linestyle="--", linewidth=0.8)
    axes[2].set_ylabel("Difference / nominal sigma")
    axes[2].set_xlabel("Air wavelength (nm)")
    fig.suptitle(f"Assumed Gaussian ILSF contrast near {focus_nm:.3f} nm (not detectability)")
    fig.savefig(path, dpi=170)
    plt.close(fig)


def write_m1_ilsf_contrast(
    result: BuiltM1IlsfContrast, output_directory: str | Path,
) -> WrittenM1IlsfContrast:
    for source in result.sources:
        root = Path(source["preview_directory"])
        if (file_sha256(root / "spectrum-preview.manifest.json")
                != source["preview_manifest_sha256"]
                or file_sha256(root / "spectrum-preview.npz")
                != source["preview_arrays_sha256"]
                or file_sha256(Path(source["instrument_config_path"]))
                != source["instrument_config_sha256"]):
            raise ValueError("ILSF contrast input changed before write")
    root = Path(output_directory).resolve()
    if root.exists():
        raise FileExistsError(f"refusing to overwrite ILSF contrast: {root}")
    root.mkdir(parents=True, exist_ok=False)
    c = result.contrast
    arrays_path = root / ARRAYS_NAME
    figure_path = root / FIGURE_NAME
    manifest_path = root / MANIFEST_NAME
    np.savez_compressed(
        arrays_path, pixel_centers_m=c.pixel_centers_m,
        line_window_mask=c.line_window_mask,
        nominal_expected_counts=c.nominal_counts,
        narrow_expected_counts=c.narrow_counts,
        broad_expected_counts=c.broad_counts,
        nominal_sigma_counts=c.nominal_sigma_counts,
        narrow_minus_nominal_counts=c.narrow_delta_counts,
        broad_minus_nominal_counts=c.broad_delta_counts,
        narrow_minus_nominal_over_sigma=c.narrow_delta_over_sigma,
        broad_minus_nominal_over_sigma=c.broad_delta_over_sigma,
    )
    _figure(result, figure_path)
    payload: dict[str, Any] = {
        "schema_version": "1.0.0",
        "validation_status": "simulation_assumptions_only",
        "method": METHOD,
        "interpretation": "per_pixel_descriptive_scale_not_joint_detection_or_experimental_limit",
        "source_previews": list(result.sources),
        "atomic_snapshot_sha256": result.atomic_snapshot_sha256,
        "line_selection_sha256": result.line_selection_sha256,
        "ilsf_fwhm_m": list(result.ilsf_fwhm_m),
        "focus_wavelength_m": result.focus_wavelength_m,
        "line_half_window_m": result.line_half_window_m,
        "noise_scale": (
            "sqrt(nominal_expected_counts + read_noise_std_counts^2 "
            "+ adc_step_counts^2/12)"
        ),
        "narrow_summary": result.contrast.narrow_summary,
        "broad_summary": result.contrast.broad_summary,
        "arrays_file_sha256": file_sha256(arrays_path),
        "figure_file_sha256": file_sha256(figure_path),
    }
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    manifest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2,
                                        allow_nan=False) + "\n", encoding="utf-8", newline="\n")
    return WrittenM1IlsfContrast(root, manifest_path, arrays_path, figure_path)


def validate_m1_ilsf_contrast(directory: str | Path) -> None:
    root = Path(directory).resolve()
    manifest = root / MANIFEST_NAME
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    checksum = payload.pop("content_sha256", None)
    if (payload.get("schema_version") != "1.0.0"
            or payload.get("validation_status") != "simulation_assumptions_only"
            or payload.get("method") != METHOD
            or payload.get("interpretation")
            != "per_pixel_descriptive_scale_not_joint_detection_or_experimental_limit"
            or checksum != "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
            or file_sha256(root / ARRAYS_NAME) != payload.get("arrays_file_sha256")
            or file_sha256(root / FIGURE_NAME) != payload.get("figure_file_sha256")):
        raise ValueError("ILSF contrast artifact identity or file hash differs")
    sources = payload.get("source_previews")
    if not isinstance(sources, list) or [item.get("label") for item in sources] != list(LABELS):
        raise ValueError("ILSF contrast source order is invalid")
    rebuilt = build_m1_ilsf_contrast(
        *(item["preview_directory"] for item in sources),
        line_half_window_m=float(payload["line_half_window_m"]),
    )
    if (sources != list(rebuilt.sources)
            or payload.get("atomic_snapshot_sha256") != rebuilt.atomic_snapshot_sha256
            or payload.get("line_selection_sha256") != rebuilt.line_selection_sha256
            or payload.get("ilsf_fwhm_m") != list(rebuilt.ilsf_fwhm_m)
            or payload.get("focus_wavelength_m") != rebuilt.focus_wavelength_m
            or payload.get("narrow_summary") != rebuilt.contrast.narrow_summary
            or payload.get("broad_summary") != rebuilt.contrast.broad_summary):
        raise ValueError("ILSF contrast summary differs from source replay")
    c = rebuilt.contrast
    expected = {
        "pixel_centers_m": c.pixel_centers_m,
        "line_window_mask": c.line_window_mask,
        "nominal_expected_counts": c.nominal_counts,
        "narrow_expected_counts": c.narrow_counts,
        "broad_expected_counts": c.broad_counts,
        "nominal_sigma_counts": c.nominal_sigma_counts,
        "narrow_minus_nominal_counts": c.narrow_delta_counts,
        "broad_minus_nominal_counts": c.broad_delta_counts,
        "narrow_minus_nominal_over_sigma": c.narrow_delta_over_sigma,
        "broad_minus_nominal_over_sigma": c.broad_delta_over_sigma,
    }
    with np.load(root / ARRAYS_NAME, allow_pickle=False) as saved:
        if set(saved.files) != set(expected) or any(
            not np.array_equal(saved[key], value) for key, value in expected.items()
        ):
            raise ValueError("ILSF contrast arrays differ from source replay")

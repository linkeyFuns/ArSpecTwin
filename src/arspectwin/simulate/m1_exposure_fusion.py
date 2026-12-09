"""Deterministic multi-exposure M1 detector simulation and masked count-rate fusion."""

from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from arspectwin.atomic import file_sha256
from arspectwin.infer.m1_counts import detector_count_standard_deviation_counts
from arspectwin.instrument import simulate_general_spectrometer
from arspectwin.simulate.preview import M1SimulationPreview

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]
IntArray = NDArray[np.int64]
FrameStatus = Literal["success", "model_failed"]
PixelStatus = Literal["combined", "unobserved"]


@dataclass(frozen=True)
class M1ExposureFusionFrameRow:
    exposure_s: float
    status: FrameStatus
    saturated_pixel_count: int | None
    bad_pixel_count: int | None
    usable_pixel_count: int | None
    error_type: str | None = None
    error_message: str | None = None


@dataclass(frozen=True)
class M1ExposureFusionPixelRow:
    pixel_index: int
    pixel_center_wavelength_m: float
    status: PixelStatus
    valid_frame_count: int
    fused_signal_rate_counts_s: float | None
    fused_signal_rate_std_counts_s: float | None


@dataclass(frozen=True)
class M1ExposureFusion:
    preview_id: str
    validation_status: str
    selection_review_status: str
    input_files: tuple[tuple[str, Path, str], ...]
    atomic_sources: tuple[dict[str, object], ...]
    exposures_s: FloatArray
    pixel_centers_m: FloatArray
    plot_wavelength_min_nm: float
    plot_wavelength_max_nm: float
    reference_signal_rate_counts_s: FloatArray
    frame_expected_linear_counts: FloatArray
    frame_counts: FloatArray
    saturated_mask: BoolArray
    bad_pixel_mask: BoolArray
    valid_frame_mask: BoolArray
    normalized_weights: FloatArray
    valid_frame_count: IntArray
    fused_signal_rate_counts_s: FloatArray
    fused_signal_rate_std_counts_s: FloatArray
    frame_rows: tuple[M1ExposureFusionFrameRow, ...]
    pixel_rows: tuple[M1ExposureFusionPixelRow, ...]

    @property
    def pixel_status_counts(self) -> dict[str, int]:
        return {
            status: sum(row.status == status for row in self.pixel_rows)
            for status in ("combined", "unobserved")
        }


@dataclass(frozen=True)
class WrittenM1ExposureFusion:
    directory: Path
    arrays_path: Path
    frame_csv_path: Path
    pixel_csv_path: Path
    figure_path: Path
    manifest_path: Path


def build_m1_exposure_fusion(
    preview: M1SimulationPreview,
    *,
    exposures_s: tuple[float, ...],
) -> M1ExposureFusion:
    """Fuse full-CPU deterministic frames after masking saturated and bad detector pixels.

    The public rate is dark-subtracted counts per second. Plug-in shot/read/ADC variance
    sets inverse-variance weights; no physical parameter inference is performed.
    """

    exposure_axis = np.asarray(exposures_s, dtype=np.float64)
    if (
        exposure_axis.ndim != 1 or exposure_axis.size == 0
        or not np.all(np.isfinite(exposure_axis)) or np.any(exposure_axis <= 0.0)
        or np.any(np.diff(exposure_axis) <= 0.0)
    ):
        raise ValueError("exposures_s must be positive, finite, and strictly increasing")
    model = preview.instrument.model
    if model.nonlinearity_curvature != 0.0:
        raise ValueError("M1 exposure fusion requires zero detector nonlinearity curvature")
    pixel_count = model.pixel_centers_m.size
    frame_shape = (exposure_axis.size, pixel_count)
    expected = np.full(frame_shape, np.nan)
    counts = np.full(frame_shape, np.nan)
    saturated = np.zeros(frame_shape, dtype=np.bool_)
    bad = np.zeros(frame_shape, dtype=np.bool_)
    valid = np.zeros(frame_shape, dtype=np.bool_)
    unnormalized_weights = np.zeros(frame_shape)
    rates = np.zeros(frame_shape)
    frame_rows: list[M1ExposureFusionFrameRow] = []

    for frame_index, exposure_s in enumerate(exposure_axis):
        try:
            exposure_model = replace(model, exposure_s=float(exposure_s))
            observation = simulate_general_spectrometer(
                preview.intrinsic.wavelength_m,
                preview.intrinsic.spectral_density_W_m2_sr_m,
                exposure_model,
                rng=None,
                max_ilsf_truncated_mass_fraction=(
                    preview.config.config.max_ilsf_truncated_mass_fraction
                ),
                wavelength_medium=exposure_model.wavelength_medium,
            )
            if (
                not np.all(np.isfinite(observation.expected_linear_counts))
                or not np.all(np.isfinite(observation.counts))
            ):
                raise ValueError("nonfinite detector output")
            std_counts = detector_count_standard_deviation_counts(
                observation.counts, exposure_model
            )
            with np.errstate(over="ignore", divide="ignore", invalid="ignore"):
                row_weights = (exposure_s / std_counts) ** 2
                row_rates = (
                    observation.counts - model.dark_rate_counts_s * exposure_s
                ) / exposure_s
            if not np.all(np.isfinite(row_weights)) or not np.all(np.isfinite(row_rates)):
                raise ValueError("nonfinite count-rate fusion weights")
        except (ValueError, OverflowError, FloatingPointError) as error:
            frame_rows.append(M1ExposureFusionFrameRow(
                exposure_s=float(exposure_s), status="model_failed",
                saturated_pixel_count=None, bad_pixel_count=None,
                usable_pixel_count=None, error_type=type(error).__name__,
                error_message=str(error),
            ))
            continue
        expected[frame_index] = observation.expected_linear_counts
        counts[frame_index] = observation.counts
        saturated[frame_index] = observation.saturated_mask
        bad[frame_index] = observation.bad_pixel_mask
        usable = (
            ~observation.saturated_mask & ~observation.bad_pixel_mask
            & ~observation.cosmic_ray_mask & (observation.counts < model.full_well_counts)
        )
        valid[frame_index] = usable
        unnormalized_weights[frame_index, usable] = row_weights[usable]
        rates[frame_index, usable] = row_rates[usable]
        frame_rows.append(M1ExposureFusionFrameRow(
            exposure_s=float(exposure_s), status="success",
            saturated_pixel_count=int(np.count_nonzero(observation.saturated_mask)),
            bad_pixel_count=int(np.count_nonzero(observation.bad_pixel_mask)),
            usable_pixel_count=int(np.count_nonzero(usable)),
        ))

    weight_sum = np.sum(unnormalized_weights, axis=0)
    observed = weight_sum > 0.0
    normalized = np.divide(
        unnormalized_weights, weight_sum[np.newaxis, :],
        out=np.zeros_like(unnormalized_weights), where=observed[np.newaxis, :],
    )
    fused_rate = np.full(pixel_count, np.nan)
    fused_std = np.full(pixel_count, np.nan)
    fused_rate[observed] = np.sum(normalized[:, observed] * rates[:, observed], axis=0)
    fused_std[observed] = np.sqrt(1.0 / weight_sum[observed])
    valid_count = np.asarray(np.sum(valid, axis=0), dtype=np.int64)
    pixel_rows = tuple(M1ExposureFusionPixelRow(
        pixel_index=index,
        pixel_center_wavelength_m=float(center),
        status="combined" if observed[index] else "unobserved",
        valid_frame_count=int(valid_count[index]),
        fused_signal_rate_counts_s=float(fused_rate[index]) if observed[index] else None,
        fused_signal_rate_std_counts_s=float(fused_std[index]) if observed[index] else None,
    ) for index, center in enumerate(model.pixel_centers_m))
    input_files = (
        ("preview_config", preview.config.path, preview.config.file_hash),
        ("atomic_snapshot", preview.atomic.path, preview.atomic.file_hash),
        ("line_selection", preview.selection_path, preview.selection_file_hash),
        ("instrument_config", preview.instrument.path, preview.instrument.file_hash),
    )
    baseline_s = model.exposure_s
    reference_rate = (
        preview.detector.expected_linear_counts - model.dark_rate_counts_s * baseline_s
    ) / baseline_s
    return M1ExposureFusion(
        preview_id=preview.config.config.preview_id,
        validation_status=preview.config.config.validation_status,
        selection_review_status=preview.selection_review_status,
        input_files=input_files,
        atomic_sources=tuple(
            source.model_dump(mode="json") for source in preview.atomic.snapshot.sources
        ),
        exposures_s=exposure_axis,
        pixel_centers_m=model.pixel_centers_m,
        plot_wavelength_min_nm=preview.config.config.plot_wavelength_min_nm,
        plot_wavelength_max_nm=preview.config.config.plot_wavelength_max_nm,
        reference_signal_rate_counts_s=reference_rate,
        frame_expected_linear_counts=expected,
        frame_counts=counts,
        saturated_mask=saturated,
        bad_pixel_mask=bad,
        valid_frame_mask=valid,
        normalized_weights=normalized,
        valid_frame_count=valid_count,
        fused_signal_rate_counts_s=fused_rate,
        fused_signal_rate_std_counts_s=fused_std,
        frame_rows=tuple(frame_rows),
        pixel_rows=pixel_rows,
    )


def _render_m1_exposure_fusion(fusion: M1ExposureFusion, path: Path) -> None:
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    wavelength_nm = fusion.pixel_centers_m * 1e9
    view = (
        (wavelength_nm >= fusion.plot_wavelength_min_nm)
        & (wavelength_nm <= fusion.plot_wavelength_max_nm)
    )
    figure = Figure(figsize=(12.0, 6.4), layout="constrained")
    FigureCanvasAgg(figure)
    spectrum_axis, coverage_axis = figure.subplots(2, 1, sharex=True)
    spectrum_axis.plot(
        wavelength_nm[view], fusion.reference_signal_rate_counts_s[view],
        color="#888888", linewidth=1.0, label="M1 expected signal rate",
    )
    spectrum_axis.plot(
        wavelength_nm[view], fusion.fused_signal_rate_counts_s[view],
        color="#12699b", linewidth=0.8, label="fused deterministic count rate",
    )
    spectrum_axis.set_yscale("symlog", linthresh=1.0)
    spectrum_axis.set_ylabel("Dark-subtracted rate (counts/s)")
    spectrum_axis.legend(loc="upper right", frameon=False)
    coverage_axis.step(
        wavelength_nm[view], fusion.valid_frame_count[view],
        where="mid", color="#38761d",
    )
    coverage_axis.set_ylabel("Usable exposure frames")
    coverage_axis.set_xlabel("Detector pixel-center wavelength (nm; instrument medium)")
    coverage_axis.set_xlim(fusion.plot_wavelength_min_nm, fusion.plot_wavelength_max_nm)
    coverage_axis.set_ylim(-0.1, fusion.exposures_s.size + 0.3)
    figure.suptitle("M1 multi-exposure fusion — deterministic simulation only")
    figure.savefig(path, dpi=170)


def write_m1_exposure_fusion(
    fusion: M1ExposureFusion,
    output_directory: str | Path,
) -> WrittenM1ExposureFusion:
    """Write non-overwriting frame, pixel, weight, and identity artifacts."""

    for name, source_path, expected_hash in fusion.input_files:
        if file_sha256(source_path) != expected_hash:
            raise ValueError(f"M1 exposure fusion input changed before writing: {name}")
    directory = Path(output_directory).resolve()
    if directory.exists():
        raise FileExistsError(f"refusing to overwrite M1 exposure fusion: {directory}")
    directory.mkdir(parents=True, exist_ok=False)
    arrays_path = directory / "m1-exposure-fusion.npz"
    frame_csv_path = directory / "m1-exposure-fusion-frames.csv"
    pixel_csv_path = directory / "m1-exposure-fusion-pixels.csv"
    figure_path = directory / "m1-exposure-fusion.png"
    manifest_path = directory / "m1-exposure-fusion.manifest.json"
    np.savez_compressed(
        arrays_path,
        exposures_s=fusion.exposures_s,
        pixel_centers_m=fusion.pixel_centers_m,
        reference_signal_rate_counts_s=fusion.reference_signal_rate_counts_s,
        frame_expected_linear_counts=fusion.frame_expected_linear_counts,
        frame_counts=fusion.frame_counts,
        saturated_mask=fusion.saturated_mask,
        bad_pixel_mask=fusion.bad_pixel_mask,
        valid_frame_mask=fusion.valid_frame_mask,
        normalized_weights=fusion.normalized_weights,
        valid_frame_count=fusion.valid_frame_count,
        fused_signal_rate_counts_s=fusion.fused_signal_rate_counts_s,
        fused_signal_rate_std_counts_s=fusion.fused_signal_rate_std_counts_s,
    )
    with frame_csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(tuple(M1ExposureFusionFrameRow.__dataclass_fields__))
        for row in fusion.frame_rows:
            writer.writerow(tuple(asdict(row).values()))
    with pixel_csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(tuple(M1ExposureFusionPixelRow.__dataclass_fields__))
        for pixel_row in fusion.pixel_rows:
            writer.writerow(tuple(asdict(pixel_row).values()))
    _render_m1_exposure_fusion(fusion, figure_path)
    manifest: dict[str, object] = {
        "schema_version": "1.0.0",
        "preview_id": fusion.preview_id,
        "validation_status": fusion.validation_status,
        "selection_review_status": fusion.selection_review_status,
        "input_file_sha256": {name: sha for name, _, sha in fusion.input_files},
        "atomic_snapshot_file_sha256": next(
            sha for name, _, sha in fusion.input_files if name == "atomic_snapshot"
        ),
        "atomic_sources": list(fusion.atomic_sources),
        "mode": "deterministic_quantized",
        "exposures_s": fusion.exposures_s.tolist(),
        "frame_status_counts": {
            status: sum(row.status == status for row in fusion.frame_rows)
            for status in ("success", "model_failed")
        },
        "pixel_status_counts": fusion.pixel_status_counts,
        "arrays_file_sha256": file_sha256(arrays_path),
        "frame_csv_file_sha256": file_sha256(frame_csv_path),
        "pixel_csv_file_sha256": file_sha256(pixel_csv_path),
        "figure_file_sha256": file_sha256(figure_path),
    }
    canonical = json.dumps(
        manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )
    manifest["content_sha256"] = "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    with manifest_path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(manifest, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    return WrittenM1ExposureFusion(
        directory, arrays_path, frame_csv_path, pixel_csv_path, figure_path, manifest_path
    )

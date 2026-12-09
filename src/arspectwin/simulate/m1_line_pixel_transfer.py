"""Decompose an M1 selected-line spectrum into detector-pixel contributions."""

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
from arspectwin.instrument import simulate_general_spectrometer
from arspectwin.simulate.preview import M1SimulationPreview
from arspectwin.spectra import atomic_m1_line_radiance, intrinsic_spectrum

FloatArray = NDArray[np.float64]
PixelStatus = Literal[
    "supported", "saturated", "invalid_signal", "no_signal", "below_support_floor"
]
_STATUSES: tuple[PixelStatus, ...] = (
    "supported", "saturated", "invalid_signal", "no_signal", "below_support_floor"
)


@dataclass(frozen=True)
class M1LinePixelRow:
    pixel_index: int
    pixel_center_wavelength_m: float
    nominal_signal_counts: float
    low_temperature_signal_counts: float
    high_temperature_signal_counts: float
    dominant_transition_id: str | None
    dominant_line_fraction: float | None
    excitation_temperature_elasticity: float | None
    status: PixelStatus


@dataclass(frozen=True)
class M1LinePixelTransfer:
    preview_id: str
    validation_status: str
    excitation_temperature_eV: float
    total_upper_column_density_m2: float
    low_factor: float
    high_factor: float
    relative_support_floor: float
    input_files: tuple[tuple[str, Path, str], ...]
    atomic_sources: tuple[dict[str, object], ...]
    selection_review_status: str
    transition_ids: tuple[str, ...]
    upper_level_ids: tuple[str, ...]
    line_centers_m: FloatArray
    pixel_centers_m: FloatArray
    source_wavelength_m: FloatArray
    response_counts_per_W_m2_sr: FloatArray
    nominal_line_radiance_W_m2_sr: FloatArray
    line_signal_counts: FloatArray
    nominal_signal_counts: FloatArray
    low_temperature_signal_counts: FloatArray
    high_temperature_signal_counts: FloatArray
    pixel_rows: tuple[M1LinePixelRow, ...]
    reconstruction_relative_l1: float
    plot_wavelength_min_nm: float
    plot_wavelength_max_nm: float

    @property
    def pixel_status_counts(self) -> dict[str, int]:
        return {
            status: sum(row.status == status for row in self.pixel_rows)
            for status in _STATUSES
        }


@dataclass(frozen=True)
class WrittenM1LinePixelTransfer:
    directory: Path
    arrays_path: Path
    pixel_csv_path: Path
    line_csv_path: Path
    figure_path: Path
    manifest_path: Path


def build_m1_line_pixel_transfer(
    preview: M1SimulationPreview,
    *,
    low_factor: float = 0.9,
    high_factor: float = 1.1,
    relative_support_floor: float = 1e-6,
) -> M1LinePixelTransfer:
    """Project each sourced line separately through the generic instrument's linear signal path.

    Excitation temperature is an effective M1 level-population temperature, not electron
    temperature. Line populations are normalized over the *full selected upper-level set*.
    """

    if not np.isfinite(low_factor) or not np.isfinite(high_factor) or not (
        0.0 < low_factor < 1.0 < high_factor
    ):
        raise ValueError("excitation-temperature factors must satisfy 0 < low < 1 < high")
    if not np.isfinite(relative_support_floor) or not 0.0 < relative_support_floor < 1.0:
        raise ValueError("relative support floor must satisfy 0 < floor < 1")
    config = preview.config.config
    transitions = preview.selected_transitions
    wavelength_m = preview.intrinsic.wavelength_m
    model = replace(preview.instrument.model, dark_rate_counts_s=0.0)
    columns: list[FloatArray] = []
    for transition in transitions:
        source = intrinsic_spectrum(
            wavelength_m,
            np.array([transition.wavelength_nm * 1e-9]),
            np.array([1.0]),
            np.array([config.intrinsic_gaussian_sigma_m]),
            np.array([config.intrinsic_lorentz_hwhm_m]),
        )
        observation = simulate_general_spectrometer(
            wavelength_m,
            source,
            model,
            rng=None,
            cosmic_ray_probability=0.0,
            max_ilsf_truncated_mass_fraction=config.max_ilsf_truncated_mass_fraction,
            wavelength_medium=model.wavelength_medium,
        )
        columns.append(observation.expected_linear_counts)
    response = np.column_stack(columns)
    if not np.all(np.isfinite(response)) or np.any(response < 0.0):
        raise ValueError("M1 line-to-pixel response contains invalid expected signal counts")
    baseline_radiance = preview.intrinsic.integrated_line_radiance_W_m2_sr
    if preview.intrinsic.transition_ids != tuple(t.transition_id for t in transitions):
        raise ValueError("M1 preview line and transition orders do not match")
    line_signal = response * baseline_radiance[np.newaxis, :]
    nominal_signal = np.sum(line_signal, axis=1)
    dark_counts = preview.instrument.model.dark_rate_counts_s * model.exposure_s
    reference_signal = preview.detector.expected_linear_counts - (
        preview.instrument.model.dark_rate_counts_s * model.exposure_s
    )
    denominator = float(np.sum(np.abs(reference_signal)))
    if denominator <= 0.0 or not np.isfinite(denominator):
        raise ValueError("M1 preview has no finite detector signal to decompose")
    reconstruction_relative_l1 = float(
        np.sum(np.abs(nominal_signal - reference_signal)) / denominator
    )
    if not np.isfinite(reconstruction_relative_l1) or reconstruction_relative_l1 > 1e-8:
        raise ValueError("M1 line-to-pixel response does not reconstruct the preview signal")
    low_radiance = atomic_m1_line_radiance(
        preview.atomic.snapshot,
        transitions,
        total_upper_column_density_m2=config.total_upper_column_density_m2,
        excitation_temperature_eV=config.excitation_temperature_eV * low_factor,
    ).integrated_line_radiance_W_m2_sr
    high_radiance = atomic_m1_line_radiance(
        preview.atomic.snapshot,
        transitions,
        total_upper_column_density_m2=config.total_upper_column_density_m2,
        excitation_temperature_eV=config.excitation_temperature_eV * high_factor,
    ).integrated_line_radiance_W_m2_sr
    low_signal = response @ low_radiance
    high_signal = response @ high_radiance
    peaks = (float(np.max(low_signal)), float(np.max(nominal_signal)), float(np.max(high_signal)))
    rows: list[M1LinePixelRow] = []
    for pixel_index, pixel_center in enumerate(preview.detector.pixel_centers_m):
        signals = (float(low_signal[pixel_index]), float(nominal_signal[pixel_index]),
                   float(high_signal[pixel_index]))
        dominant_id: str | None = None
        dominant_fraction: float | None = None
        elasticity: float | None = None
        if any(signal + dark_counts >= model.full_well_counts for signal in signals):
            status: PixelStatus = "saturated"
        elif any(not np.isfinite(signal) or signal < 0.0 for signal in signals):
            status = "invalid_signal"
        elif any(signal == 0.0 for signal in signals):
            status = "no_signal"
        elif any(signal < relative_support_floor * peak
                 for signal, peak in zip(signals, peaks, strict=True)):
            status = "below_support_floor"
        else:
            candidate = float(
                (np.log(signals[2]) - np.log(signals[0]))
                / np.log(high_factor / low_factor)
            )
            if not np.isfinite(candidate):
                status = "invalid_signal"
            else:
                status = "supported"
                dominant_index = int(np.argmax(line_signal[pixel_index]))
                dominant_id = transitions[dominant_index].transition_id
                dominant_fraction = float(
                    line_signal[pixel_index, dominant_index] / nominal_signal[pixel_index]
                )
                elasticity = candidate
        rows.append(M1LinePixelRow(
            pixel_index=pixel_index,
            pixel_center_wavelength_m=float(pixel_center),
            nominal_signal_counts=signals[1],
            low_temperature_signal_counts=signals[0],
            high_temperature_signal_counts=signals[2],
            dominant_transition_id=dominant_id,
            dominant_line_fraction=dominant_fraction,
            excitation_temperature_elasticity=elasticity,
            status=status,
        ))
    input_files = (
        ("preview_config", preview.config.path, preview.config.file_hash),
        ("atomic_snapshot", preview.atomic.path, preview.atomic.file_hash),
        ("line_selection", preview.selection_path, preview.selection_file_hash),
        ("instrument_config", preview.instrument.path, preview.instrument.file_hash),
    )
    return M1LinePixelTransfer(
        preview_id=config.preview_id,
        validation_status=config.validation_status,
        excitation_temperature_eV=config.excitation_temperature_eV,
        total_upper_column_density_m2=config.total_upper_column_density_m2,
        low_factor=low_factor,
        high_factor=high_factor,
        relative_support_floor=relative_support_floor,
        input_files=input_files,
        atomic_sources=tuple(
            source.model_dump(mode="json") for source in preview.atomic.snapshot.sources
        ),
        selection_review_status=preview.selection_review_status,
        transition_ids=tuple(t.transition_id for t in transitions),
        upper_level_ids=tuple(t.upper_level_id for t in transitions),
        line_centers_m=np.array([t.wavelength_nm * 1e-9 for t in transitions]),
        pixel_centers_m=preview.detector.pixel_centers_m,
        source_wavelength_m=wavelength_m,
        response_counts_per_W_m2_sr=response,
        nominal_line_radiance_W_m2_sr=baseline_radiance,
        line_signal_counts=line_signal,
        nominal_signal_counts=nominal_signal,
        low_temperature_signal_counts=low_signal,
        high_temperature_signal_counts=high_signal,
        pixel_rows=tuple(rows),
        reconstruction_relative_l1=reconstruction_relative_l1,
        plot_wavelength_min_nm=config.plot_wavelength_min_nm,
        plot_wavelength_max_nm=config.plot_wavelength_max_nm,
    )


def _render_transfer(transfer: M1LinePixelTransfer, path: Path) -> None:
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    wavelength_nm = transfer.pixel_centers_m * 1e9
    in_view = ((wavelength_nm >= transfer.plot_wavelength_min_nm)
               & (wavelength_nm <= transfer.plot_wavelength_max_nm))
    supported = np.array([row.status == "supported" for row in transfer.pixel_rows])
    visible = in_view & supported
    fractions = np.array([
        np.nan if row.dominant_line_fraction is None else row.dominant_line_fraction
        for row in transfer.pixel_rows
    ])
    elasticities = np.array([
        np.nan if row.excitation_temperature_elasticity is None
        else row.excitation_temperature_elasticity for row in transfer.pixel_rows
    ])
    figure = Figure(figsize=(12.0, 7.8), layout="constrained")
    FigureCanvasAgg(figure)
    signal_axis, purity_axis, temperature_axis = figure.subplots(3, 1, sharex=True)
    plotted_signal = np.where(visible, transfer.nominal_signal_counts, np.nan)
    plotted_fractions = np.where(visible, fractions, np.nan)
    plotted_elasticities = np.where(visible, elasticities, np.nan)
    signal_axis.semilogy(wavelength_nm, plotted_signal,
                        color="#20639b", marker=".", markersize=2, linewidth=0.8)
    for center_m in transfer.line_centers_m:
        center_nm = center_m * 1e9
        if transfer.plot_wavelength_min_nm <= center_nm <= transfer.plot_wavelength_max_nm:
            signal_axis.axvline(center_nm, color="#999999", alpha=0.35, linewidth=0.6)
    signal_axis.set_ylabel("Expected signal counts / pixel")
    purity_axis.plot(wavelength_nm, plotted_fractions, color="#8b5a2b",
                     marker=".", markersize=2, linewidth=0.8)
    purity_axis.set_ylabel("Dominant-line fraction")
    purity_axis.set_ylim(0.0, 1.05)
    temperature_axis.plot(wavelength_nm, plotted_elasticities, color="#38761d",
                          marker=".", markersize=2, linewidth=0.8)
    temperature_axis.axhline(0.0, color="#999999", linewidth=0.7)
    temperature_axis.set_ylabel("Excitation-temperature elasticity")
    temperature_axis.set_xlabel("Detector pixel-center wavelength (nm; instrument medium)")
    temperature_axis.set_xlim(transfer.plot_wavelength_min_nm, transfer.plot_wavelength_max_nm)
    figure.suptitle("M1 selected-line pixel contributions — simulation assumptions only")
    figure.savefig(path, dpi=170)


def write_m1_line_pixel_transfer(
    transfer: M1LinePixelTransfer,
    output_directory: str | Path,
) -> WrittenM1LinePixelTransfer:
    """Write the transfer matrix, line/pixel summaries, a figure, and input identities."""

    for name, source_path, expected_hash in transfer.input_files:
        if file_sha256(source_path) != expected_hash:
            raise ValueError(f"M1 line-pixel input changed before writing: {name}")
    directory = Path(output_directory).resolve()
    if directory.exists():
        raise FileExistsError(f"refusing to overwrite M1 line-pixel transfer: {directory}")
    directory.mkdir(parents=True, exist_ok=False)
    arrays_path = directory / "m1-line-pixel-transfer.npz"
    pixel_csv_path = directory / "m1-line-pixel-summary.csv"
    line_csv_path = directory / "m1-line-radiance.csv"
    figure_path = directory / "m1-line-pixel-transfer.png"
    manifest_path = directory / "m1-line-pixel-transfer.manifest.json"
    np.savez_compressed(
        arrays_path,
        source_wavelength_m=transfer.source_wavelength_m,
        pixel_centers_m=transfer.pixel_centers_m,
        line_centers_m=transfer.line_centers_m,
        response_counts_per_W_m2_sr=transfer.response_counts_per_W_m2_sr,
        nominal_line_radiance_W_m2_sr=transfer.nominal_line_radiance_W_m2_sr,
        line_signal_counts=transfer.line_signal_counts,
        nominal_signal_counts=transfer.nominal_signal_counts,
        low_temperature_signal_counts=transfer.low_temperature_signal_counts,
        high_temperature_signal_counts=transfer.high_temperature_signal_counts,
    )
    with pixel_csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(tuple(M1LinePixelRow.__dataclass_fields__))
        for row in transfer.pixel_rows:
            writer.writerow(tuple(asdict(row).values()))
    with line_csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("transition_id", "upper_level_id", "wavelength_m",
                         "nominal_integrated_line_radiance_W_m2_sr"))
        for index, transition_id in enumerate(transfer.transition_ids):
            writer.writerow((
                transition_id, transfer.upper_level_ids[index], transfer.line_centers_m[index],
                transfer.nominal_line_radiance_W_m2_sr[index],
            ))
    _render_transfer(transfer, figure_path)
    manifest: dict[str, object] = {
        "schema_version": "1.0.0",
        "preview_id": transfer.preview_id,
        "validation_status": transfer.validation_status,
        "input_file_sha256": {name: sha for name, _, sha in transfer.input_files},
        "atomic_snapshot_file_sha256": next(
            sha for name, _, sha in transfer.input_files if name == "atomic_snapshot"
        ),
        "atomic_sources": list(transfer.atomic_sources),
        "line_selection_review_status": transfer.selection_review_status,
        "excitation_temperature_eV": transfer.excitation_temperature_eV,
        "total_upper_column_density_m2": transfer.total_upper_column_density_m2,
        "low_factor": transfer.low_factor,
        "high_factor": transfer.high_factor,
        "relative_support_floor": transfer.relative_support_floor,
        "transition_ids": list(transfer.transition_ids),
        "source_grid_points": transfer.source_wavelength_m.size,
        "pixel_count": transfer.pixel_centers_m.size,
        "pixel_status_counts": transfer.pixel_status_counts,
        "reconstruction_relative_l1": transfer.reconstruction_relative_l1,
        "arrays_file_sha256": file_sha256(arrays_path),
        "pixel_csv_file_sha256": file_sha256(pixel_csv_path),
        "line_csv_file_sha256": file_sha256(line_csv_path),
        "figure_file_sha256": file_sha256(figure_path),
    }
    canonical = json.dumps(
        manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )
    manifest["content_sha256"] = "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    with manifest_path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(manifest, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    return WrittenM1LinePixelTransfer(
        directory, arrays_path, pixel_csv_path, line_csv_path, figure_path, manifest_path
    )

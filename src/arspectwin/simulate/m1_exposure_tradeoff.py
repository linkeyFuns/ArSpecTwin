"""Assumption-only M1 exposure sweep using the CPU-derived line-to-pixel response."""

from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from arspectwin.atomic import file_sha256
from arspectwin.infer.m1_counts import detector_count_standard_deviation_counts
from arspectwin.simulate.m1_line_pixel_transfer import build_m1_line_pixel_transfer
from arspectwin.simulate.preview import M1SimulationPreview

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]
ScenarioStatus = Literal["success", "model_failed"]
LineStatus = Literal[
    "usable", "below_snr", "peak_saturated", "bad_peak_pixel", "blended",
    "no_signal", "no_usable_pixels", "model_failed",
]
_LINE_STATUSES: tuple[LineStatus, ...] = (
    "usable", "below_snr", "peak_saturated", "bad_peak_pixel", "blended",
    "no_signal", "no_usable_pixels", "model_failed",
)


@dataclass(frozen=True)
class M1ExposureScenarioRow:
    exposure_s: float
    status: ScenarioStatus
    peak_expected_counts: float | None
    saturated_pixel_count: int | None
    error_type: str | None = None
    error_message: str | None = None


@dataclass(frozen=True)
class M1ExposureLineRow:
    exposure_s: float
    transition_id: str
    wavelength_m: float
    status: LineStatus
    peak_pixel_index: int | None
    peak_line_signal_counts: float | None
    candidate_pixel_count: int | None
    usable_candidate_pixel_count: int | None
    best_usable_line_snr: float | None
    best_usable_pixel_index: int | None


@dataclass(frozen=True)
class M1ExposureTradeoff:
    preview_id: str
    validation_status: str
    selection_review_status: str
    input_files: tuple[tuple[str, Path, str], ...]
    atomic_sources: tuple[dict[str, object], ...]
    transition_ids: tuple[str, ...]
    line_centers_m: FloatArray
    pixel_centers_m: FloatArray
    exposures_s: FloatArray
    minimum_line_snr: float
    minimum_line_fraction: float
    relative_line_floor: float
    base_transfer_reconstruction_relative_l1: float
    expected_linear_counts: FloatArray
    expected_saturated_mask: BoolArray
    scenario_rows: tuple[M1ExposureScenarioRow, ...]
    line_rows: tuple[M1ExposureLineRow, ...]

    @property
    def line_status_counts(self) -> dict[str, int]:
        return {
            status: sum(row.status == status for row in self.line_rows)
            for status in _LINE_STATUSES
        }


@dataclass(frozen=True)
class WrittenM1ExposureTradeoff:
    directory: Path
    arrays_path: Path
    scenario_csv_path: Path
    line_csv_path: Path
    figure_path: Path
    manifest_path: Path


def build_m1_exposure_tradeoff(
    preview: M1SimulationPreview,
    *,
    exposures_s: tuple[float, ...],
    minimum_line_snr: float = 10.0,
    minimum_line_fraction: float = 0.9,
    relative_line_floor: float = 1e-3,
) -> M1ExposureTradeoff:
    """Sweep exposure, holding the M1 source and all other instrument parameters fixed.

    Shot/read/ADC noise follows the existing count-space variance approximation. Status
    refers to an expected-count planning rule, not detection probability or measured SNR.
    """

    exposure_axis = np.asarray(exposures_s, dtype=np.float64)
    if (
        exposure_axis.ndim != 1 or exposure_axis.size == 0
        or not np.all(np.isfinite(exposure_axis)) or np.any(exposure_axis <= 0.0)
        or np.any(np.diff(exposure_axis) <= 0.0)
    ):
        raise ValueError("exposures_s must be positive, finite, and strictly increasing")
    if not np.isfinite(minimum_line_snr) or minimum_line_snr <= 0.0:
        raise ValueError("minimum line SNR must be positive and finite")
    if (
        not np.isfinite(minimum_line_fraction)
        or not 0.0 < minimum_line_fraction <= 1.0
    ):
        raise ValueError("minimum line fraction must lie in (0, 1]")
    if not np.isfinite(relative_line_floor) or not 0.0 < relative_line_floor < 1.0:
        raise ValueError("relative line floor must lie in (0, 1)")

    transfer = build_m1_line_pixel_transfer(preview)
    model = preview.instrument.model
    baseline_line_signal = transfer.line_signal_counts
    baseline_signal = transfer.nominal_signal_counts
    pixel_count, line_count = baseline_line_signal.shape
    expected_matrix = np.full((exposure_axis.size, pixel_count), np.nan)
    saturated_matrix = np.zeros((exposure_axis.size, pixel_count), dtype=np.bool_)
    scenario_rows: list[M1ExposureScenarioRow] = []
    line_rows: list[M1ExposureLineRow] = []
    bad_mask = np.zeros(pixel_count, dtype=np.bool_)
    if model.bad_pixel_indices:
        bad_mask[np.asarray(model.bad_pixel_indices, dtype=np.int64)] = True
    purity = np.divide(
        baseline_line_signal, baseline_signal[:, np.newaxis],
        out=np.zeros_like(baseline_line_signal),
        where=baseline_signal[:, np.newaxis] > 0.0,
    )
    line_peaks = np.max(baseline_line_signal, axis=0)
    peak_indices = np.argmax(baseline_line_signal, axis=0)

    for scenario_index, exposure_s in enumerate(exposure_axis):
        with np.errstate(over="ignore", invalid="ignore"):
            scale = float(exposure_s / model.exposure_s)
            expected = baseline_signal * scale + model.dark_rate_counts_s * exposure_s
        if not np.all(np.isfinite(expected)):
            scenario_rows.append(M1ExposureScenarioRow(
                exposure_s=float(exposure_s), status="model_failed",
                peak_expected_counts=None, saturated_pixel_count=None,
                error_type="nonfinite_expected_counts",
                error_message="exposure scaling produced nonfinite expected counts",
            ))
            for line_index in range(line_count):
                line_rows.append(M1ExposureLineRow(
                    exposure_s=float(exposure_s),
                    transition_id=transfer.transition_ids[line_index],
                    wavelength_m=float(transfer.line_centers_m[line_index]),
                    status="model_failed", peak_pixel_index=None,
                    peak_line_signal_counts=None, candidate_pixel_count=None,
                    usable_candidate_pixel_count=None, best_usable_line_snr=None,
                    best_usable_pixel_index=None,
                ))
            continue
        expected_matrix[scenario_index] = expected
        saturated = expected >= model.full_well_counts
        saturated_matrix[scenario_index] = saturated
        scenario_rows.append(M1ExposureScenarioRow(
            exposure_s=float(exposure_s), status="success",
            peak_expected_counts=float(np.max(expected)),
            saturated_pixel_count=int(np.count_nonzero(saturated)),
        ))
        std_counts = detector_count_standard_deviation_counts(expected, model)
        for line_index in range(line_count):
            peak = float(line_peaks[line_index])
            peak_index = int(peak_indices[line_index])
            if peak == 0.0:
                candidates = np.zeros(pixel_count, dtype=np.bool_)
                status: LineStatus = "no_signal"
            else:
                candidates = (
                    (baseline_line_signal[:, line_index] >= relative_line_floor * peak)
                    & (purity[:, line_index] >= minimum_line_fraction)
                )
                status = "blended" if not np.any(candidates) else "usable"
            usable_candidates = candidates & ~bad_mask & ~saturated
            best_snr: float | None = None
            best_index: int | None = None
            if np.any(usable_candidates):
                indices = np.flatnonzero(usable_candidates)
                signal = baseline_line_signal[indices, line_index] * scale
                snr = signal / std_counts[indices]
                best_local = int(np.argmax(snr))
                best_snr = float(snr[best_local])
                best_index = int(indices[best_local])
            if status == "usable":
                if bad_mask[peak_index]:
                    status = "bad_peak_pixel"
                elif saturated[peak_index]:
                    status = "peak_saturated"
                elif best_snr is None:
                    status = "no_usable_pixels"
                elif best_snr < minimum_line_snr:
                    status = "below_snr"
            line_rows.append(M1ExposureLineRow(
                exposure_s=float(exposure_s),
                transition_id=transfer.transition_ids[line_index],
                wavelength_m=float(transfer.line_centers_m[line_index]),
                status=status, peak_pixel_index=peak_index if peak > 0.0 else None,
                peak_line_signal_counts=peak * scale if peak > 0.0 else 0.0,
                candidate_pixel_count=int(np.count_nonzero(candidates)),
                usable_candidate_pixel_count=int(np.count_nonzero(usable_candidates)),
                best_usable_line_snr=best_snr,
                best_usable_pixel_index=best_index,
            ))

    return M1ExposureTradeoff(
        preview_id=transfer.preview_id,
        validation_status=transfer.validation_status,
        selection_review_status=transfer.selection_review_status,
        input_files=transfer.input_files,
        atomic_sources=transfer.atomic_sources,
        transition_ids=transfer.transition_ids,
        line_centers_m=transfer.line_centers_m,
        pixel_centers_m=transfer.pixel_centers_m,
        exposures_s=exposure_axis,
        minimum_line_snr=minimum_line_snr,
        minimum_line_fraction=minimum_line_fraction,
        relative_line_floor=relative_line_floor,
        base_transfer_reconstruction_relative_l1=transfer.reconstruction_relative_l1,
        expected_linear_counts=expected_matrix,
        expected_saturated_mask=saturated_matrix,
        scenario_rows=tuple(scenario_rows),
        line_rows=tuple(line_rows),
    )


def _render_exposure_tradeoff(tradeoff: M1ExposureTradeoff, path: Path) -> None:
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.colors import BoundaryNorm, ListedColormap
    from matplotlib.figure import Figure
    from matplotlib.patches import Patch

    status_codes = {status: index for index, status in enumerate(_LINE_STATUSES)}
    matrix = np.array([
        [status_codes[row.status] for row in tradeoff.line_rows[
            index * len(tradeoff.transition_ids):(index + 1) * len(tradeoff.transition_ids)
        ]]
        for index in range(tradeoff.exposures_s.size)
    ])
    colors = (
        "#31823b", "#f0bb43", "#cf5b4f", "#8866a9", "#d28b3b",
        "#dddddd", "#8c939b", "#333333",
    )
    cmap = ListedColormap(colors)
    norm = BoundaryNorm(np.arange(len(colors) + 1) - 0.5, len(colors))
    figure = Figure(figsize=(12.5, max(4.5, 0.75 * tradeoff.exposures_s.size + 2.3)),
                    layout="constrained")
    FigureCanvasAgg(figure)
    axis = figure.subplots()
    axis.imshow(matrix, cmap=cmap, norm=norm, aspect="auto", interpolation="nearest")
    axis.set_xticks(np.arange(len(tradeoff.transition_ids)))
    axis.set_xticklabels([f"{center * 1e9:.2f}" for center in tradeoff.line_centers_m],
                         rotation=45, ha="right")
    axis.set_yticks(np.arange(tradeoff.exposures_s.size))
    axis.set_yticklabels([f"{value:.3g}" for value in tradeoff.exposures_s])
    axis.set_xlabel("Selected line wavelength (nm; instrument medium)")
    axis.set_ylabel("Exposure (s)")
    axis.set_title("M1 expected-count exposure map — simulation assumptions only")
    present = {row.status for row in tradeoff.line_rows}
    axis.legend(
        handles=[Patch(facecolor=colors[status_codes[status]], label=status)
                 for status in _LINE_STATUSES if status in present],
        loc="upper center", bbox_to_anchor=(0.5, -0.22), ncol=4, frameon=False,
    )
    figure.savefig(path, dpi=170)


def write_m1_exposure_tradeoff(
    tradeoff: M1ExposureTradeoff,
    output_directory: str | Path,
) -> WrittenM1ExposureTradeoff:
    """Write non-overwriting exposure rows, pixel arrays, figure, and provenance."""

    for name, source_path, expected_hash in tradeoff.input_files:
        if file_sha256(source_path) != expected_hash:
            raise ValueError(f"M1 exposure input changed before writing: {name}")
    directory = Path(output_directory).resolve()
    if directory.exists():
        raise FileExistsError(f"refusing to overwrite M1 exposure tradeoff: {directory}")
    directory.mkdir(parents=True, exist_ok=False)
    arrays_path = directory / "m1-exposure-tradeoff.npz"
    scenario_csv_path = directory / "m1-exposure-scenarios.csv"
    line_csv_path = directory / "m1-exposure-lines.csv"
    figure_path = directory / "m1-exposure-tradeoff.png"
    manifest_path = directory / "m1-exposure-tradeoff.manifest.json"
    np.savez_compressed(
        arrays_path,
        exposures_s=tradeoff.exposures_s,
        pixel_centers_m=tradeoff.pixel_centers_m,
        line_centers_m=tradeoff.line_centers_m,
        expected_linear_counts=tradeoff.expected_linear_counts,
        expected_saturated_mask=tradeoff.expected_saturated_mask,
        scenario_success_mask=np.array(
            [row.status == "success" for row in tradeoff.scenario_rows], dtype=np.bool_
        ),
    )
    with scenario_csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(tuple(M1ExposureScenarioRow.__dataclass_fields__))
        for row in tradeoff.scenario_rows:
            writer.writerow(tuple(asdict(row).values()))
    with line_csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(tuple(M1ExposureLineRow.__dataclass_fields__))
        for line_row in tradeoff.line_rows:
            writer.writerow(tuple(asdict(line_row).values()))
    _render_exposure_tradeoff(tradeoff, figure_path)
    manifest: dict[str, object] = {
        "schema_version": "1.0.0",
        "preview_id": tradeoff.preview_id,
        "validation_status": tradeoff.validation_status,
        "selection_review_status": tradeoff.selection_review_status,
        "input_file_sha256": {name: sha for name, _, sha in tradeoff.input_files},
        "atomic_snapshot_file_sha256": next(
            sha for name, _, sha in tradeoff.input_files if name == "atomic_snapshot"
        ),
        "atomic_sources": list(tradeoff.atomic_sources),
        "transition_ids": list(tradeoff.transition_ids),
        "exposures_s": tradeoff.exposures_s.tolist(),
        "minimum_line_snr": tradeoff.minimum_line_snr,
        "minimum_line_fraction": tradeoff.minimum_line_fraction,
        "relative_line_floor": tradeoff.relative_line_floor,
        "base_transfer_reconstruction_relative_l1": (
            tradeoff.base_transfer_reconstruction_relative_l1
        ),
        "scenario_status_counts": {
            status: sum(row.status == status for row in tradeoff.scenario_rows)
            for status in ("success", "model_failed")
        },
        "line_status_counts": tradeoff.line_status_counts,
        "arrays_file_sha256": file_sha256(arrays_path),
        "scenario_csv_file_sha256": file_sha256(scenario_csv_path),
        "line_csv_file_sha256": file_sha256(line_csv_path),
        "figure_file_sha256": file_sha256(figure_path),
    }
    canonical = json.dumps(
        manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )
    manifest["content_sha256"] = "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    with manifest_path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(manifest, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    return WrittenM1ExposureTradeoff(
        directory, arrays_path, scenario_csv_path, line_csv_path, figure_path, manifest_path
    )

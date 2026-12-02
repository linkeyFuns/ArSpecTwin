"""Pixel-resolved M2 rate-group sensitivity from full-forward scenario outputs."""

from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

import numpy as np

from arspectwin.atomic import file_sha256
from arspectwin.simulate.m2_forward_stress import M2ForwardStressRecord
from arspectwin.simulate.m2_rate_group_ranking import M2RateGroupRanking

PixelStatus = Literal[
    "paired_success", "blocked", "saturated", "invalid_signal", "below_support_floor"
]
_STATUSES: tuple[PixelStatus, ...] = (
    "paired_success", "blocked", "saturated", "invalid_signal", "below_support_floor"
)


@dataclass(frozen=True)
class M2PixelSensitivityRow:
    process_group: str
    variant_id: str
    reduced_field_Td: float
    electron_density_m3: float
    total_argon_density_m3: float
    attempt_index: int
    pixel_index: int
    pixel_center_wavelength_m: float
    low_status: str
    base_status: str
    high_status: str
    low_expected_signal_counts: float | None
    base_expected_signal_counts: float | None
    high_expected_signal_counts: float | None
    low_relative_signal_change: float | None
    high_relative_signal_change: float | None
    elasticity: float | None
    status: PixelStatus


@dataclass(frozen=True)
class M2PixelSensitivitySummary:
    process_group: str
    pixel_index: int
    pixel_center_wavelength_m: float
    condition_count: int
    comparable_count: int
    blocked_count: int
    saturated_count: int
    invalid_signal_count: int
    below_support_floor_count: int
    status: Literal["complete", "incomplete"]
    median_absolute_elasticity: float | None
    maximum_absolute_elasticity: float | None


@dataclass(frozen=True)
class M2PixelSensitivityAtlas:
    baseline_variant_id: str
    low_factor: float
    high_factor: float
    relative_support_floor: float
    input_files: tuple[tuple[str, Path, str], ...]
    process_groups: tuple[str, ...]
    pixel_centers_m: tuple[float, ...]
    scenario_content_sha256: tuple[tuple[str, float, str], ...]
    rows: tuple[M2PixelSensitivityRow, ...]
    summaries: tuple[M2PixelSensitivitySummary, ...]

    @property
    def pixel_count(self) -> int:
        return len(self.pixel_centers_m)

    @property
    def row_status_counts(self) -> dict[str, int]:
        return {status: sum(row.status == status for row in self.rows) for status in _STATUSES}


@dataclass(frozen=True)
class WrittenM2PixelSensitivityAtlas:
    directory: Path
    rows_csv_path: Path
    summary_csv_path: Path
    figure_path: Path
    manifest_path: Path


def _identity(record: M2ForwardStressRecord) -> tuple[object, ...]:
    return (
        record.attempt_index, record.variant_id, record.reduced_field_Td,
        record.electron_density_m3, record.total_argon_density_m3,
    )


def _pixel_value(record: M2ForwardStressRecord, pixel_index: int, pixel_count: int) -> float | None:
    values = record.expected_linear_counts
    if values is None:
        return None
    if len(values) != pixel_count:
        raise ValueError("M2 pixel sensitivity scenario has inconsistent detector pixel count")
    return values[pixel_index]


def _pixel_row(
    process_group: str,
    low: M2ForwardStressRecord,
    base: M2ForwardStressRecord,
    high: M2ForwardStressRecord,
    pixel_index: int,
    pixel_centers_m: tuple[float, ...],
    low_factor: float,
    high_factor: float,
    relative_support_floor: float,
) -> M2PixelSensitivityRow:
    if _identity(low) != _identity(base) or _identity(high) != _identity(base):
        raise ValueError("M2 pixel sensitivity scenarios have nonmatching attempts")
    pixel_count = len(pixel_centers_m)
    records = (low, base, high)
    signals = tuple(_pixel_value(record, pixel_index, pixel_count) for record in records)
    low_change: float | None = None
    high_change: float | None = None
    elasticity: float | None = None
    if any(record.status != "success" for record in records):
        status: PixelStatus = "blocked"
    elif any(record.saturated_mask is None or len(record.saturated_mask) != pixel_count
             for record in records):
        raise ValueError("successful M2 scenario lacks a complete saturation mask")
    elif any(record.saturated_mask[pixel_index] for record in records
             if record.saturated_mask is not None):
        status = "saturated"
    elif any(value is None or not np.isfinite(value) or value <= 0.0 for value in signals):
        status = "invalid_signal"
    else:
        low_signal, base_signal, high_signal = signals
        assert low_signal is not None and base_signal is not None and high_signal is not None
        peaks = tuple(max(record.expected_linear_counts or (0.0,)) for record in records)
        if any(not np.isfinite(peak) or peak <= 0.0 for peak in peaks):
            status = "invalid_signal"
        elif any(value < relative_support_floor * peak
                 for value, peak in zip(signals, peaks, strict=True) if value is not None):
            status = "below_support_floor"
        else:
            low_ratio = low_signal / base_signal
            high_ratio = high_signal / base_signal
            candidate = float(
                (np.log(high_signal) - np.log(low_signal))
                / np.log(high_factor / low_factor)
            )
            if not all(np.isfinite(value) for value in (low_ratio, high_ratio, candidate)):
                status = "invalid_signal"
            else:
                status = "paired_success"
                low_change = low_ratio - 1.0
                high_change = high_ratio - 1.0
                elasticity = candidate
    return M2PixelSensitivityRow(
        process_group=process_group,
        variant_id=base.variant_id,
        reduced_field_Td=base.reduced_field_Td,
        electron_density_m3=base.electron_density_m3,
        total_argon_density_m3=base.total_argon_density_m3,
        attempt_index=base.attempt_index,
        pixel_index=pixel_index,
        pixel_center_wavelength_m=pixel_centers_m[pixel_index],
        low_status=low.status,
        base_status=base.status,
        high_status=high.status,
        low_expected_signal_counts=signals[0],
        base_expected_signal_counts=signals[1],
        high_expected_signal_counts=signals[2],
        low_relative_signal_change=low_change,
        high_relative_signal_change=high_change,
        elasticity=elasticity,
        status=status,
    )


def _summary(
    process_group: str,
    pixel_index: int,
    pixel_center_m: float,
    rows: tuple[M2PixelSensitivityRow, ...],
) -> M2PixelSensitivitySummary:
    comparable = [row for row in rows if row.status == "paired_success"]
    values = [abs(row.elasticity) for row in comparable if row.elasticity is not None]
    complete = len(values) == len(rows) and bool(rows) and all(np.isfinite(v) for v in values)
    return M2PixelSensitivitySummary(
        process_group=process_group,
        pixel_index=pixel_index,
        pixel_center_wavelength_m=pixel_center_m,
        condition_count=len(rows),
        comparable_count=len(comparable),
        blocked_count=sum(row.status == "blocked" for row in rows),
        saturated_count=sum(row.status == "saturated" for row in rows),
        invalid_signal_count=sum(row.status == "invalid_signal" for row in rows),
        below_support_floor_count=sum(row.status == "below_support_floor" for row in rows),
        status="complete" if complete else "incomplete",
        median_absolute_elasticity=float(np.median(values)) if complete else None,
        maximum_absolute_elasticity=max(values) if complete else None,
    )


def build_m2_pixel_sensitivity_atlas(
    ranking: M2RateGroupRanking,
    *,
    relative_support_floor: float = 1e-6,
) -> M2PixelSensitivityAtlas:
    """Resolve per-pixel elasticities without dropping failed or unsupported conditions."""

    if not np.isfinite(relative_support_floor) or not 0.0 < relative_support_floor < 1.0:
        raise ValueError("relative support floor must satisfy 0 < floor < 1")
    groups_by_id = {group.process_group: group for group in ranking.groups}
    process_groups = tuple(row.process_group for row in ranking.rows)
    if set(process_groups) != set(groups_by_id):
        raise ValueError("M2 pixel sensitivity ranking does not cover every process group")
    pixel_centers_m = ranking.groups[0].audit.scenarios[1].audit.pixel_centers_m
    rows: list[M2PixelSensitivityRow] = []
    scenario_hashes: list[tuple[str, float, str]] = []
    for group_id in process_groups:
        scenarios = groups_by_id[group_id].audit.scenarios
        if len(scenarios) != 3 or tuple(s.scale_factor for s in scenarios) != (
            ranking.low_factor, 1.0, ranking.high_factor
        ):
            raise ValueError("M2 pixel sensitivity requires low, neutral, and high scenarios")
        for scenario in scenarios:
            if scenario.audit.pixel_centers_m != pixel_centers_m:
                raise ValueError("M2 pixel sensitivity scenarios use different detector pixels")
            canonical = json.dumps(
                scenario.audit.manifest_record(), sort_keys=True, separators=(",", ":"),
                ensure_ascii=False, allow_nan=False,
            )
            scenario_hashes.append((
                group_id, scenario.scale_factor,
                "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
            ))
        condition_records = tuple(
            tuple(record for record in scenario.audit.records
                  if record.variant_id == ranking.baseline_variant_id)
            for scenario in scenarios
        )
        if not condition_records[1] or len({len(records) for records in condition_records}) != 1:
            raise ValueError("M2 pixel sensitivity baseline attempts are missing or unequal")
        for low, base, high in zip(*condition_records, strict=True):
            for pixel_index in range(len(pixel_centers_m)):
                rows.append(_pixel_row(
                    group_id, low, base, high, pixel_index, pixel_centers_m,
                    ranking.low_factor, ranking.high_factor, relative_support_floor,
                ))
    row_tuple = tuple(rows)
    summaries = tuple(
        _summary(
            group_id, pixel_index, pixel_centers_m[pixel_index],
            tuple(row for row in row_tuple if row.process_group == group_id
                  and row.pixel_index == pixel_index),
        )
        for group_id in process_groups
        for pixel_index in range(len(pixel_centers_m))
    )
    return M2PixelSensitivityAtlas(
        baseline_variant_id=ranking.baseline_variant_id,
        low_factor=ranking.low_factor,
        high_factor=ranking.high_factor,
        relative_support_floor=relative_support_floor,
        input_files=ranking.input_files,
        process_groups=process_groups,
        pixel_centers_m=pixel_centers_m,
        scenario_content_sha256=tuple(scenario_hashes),
        rows=row_tuple,
        summaries=summaries,
    )


def _render_atlas(atlas: M2PixelSensitivityAtlas, path: Path) -> None:
    from matplotlib import colormaps
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.colors import Normalize
    from matplotlib.figure import Figure

    matrix = np.full((len(atlas.process_groups), atlas.pixel_count), np.nan)
    for summary in atlas.summaries:
        if summary.status == "complete" and summary.median_absolute_elasticity is not None:
            y = atlas.process_groups.index(summary.process_group)
            matrix[y, summary.pixel_index] = summary.median_absolute_elasticity
    values = matrix[np.isfinite(matrix)]
    upper = float(max(values)) if values.size else 1.0
    if upper <= 0.0:
        upper = 1.0
    figure = Figure(figsize=(11.2, max(4.3, 0.7 * len(atlas.process_groups) + 2.4)),
                    layout="constrained")
    FigureCanvasAgg(figure)
    axis = figure.subplots()
    image = axis.imshow(
        np.ma.masked_invalid(matrix), aspect="auto",
        cmap=colormaps["viridis"].with_extremes(bad="#dddddd"),
        norm=Normalize(vmin=0.0, vmax=upper),
    )
    axis.set_yticks(range(len(atlas.process_groups)))
    axis.set_yticklabels(atlas.process_groups)
    ticks = list(range(0, atlas.pixel_count, max(1, atlas.pixel_count // 8)))
    axis.set_xticks(ticks)
    axis.set_xticklabels([f"{atlas.pixel_centers_m[i] * 1e9:.2f}" for i in ticks],
                         rotation=35, ha="right")
    axis.set_xlabel("Detector pixel-center wavelength (nm; instrument medium)")
    axis.set_ylabel("Electron-impact process group")
    for y in range(matrix.shape[0]):
        for x in range(matrix.shape[1]):
            value = matrix[y, x]
            if np.isfinite(value):
                axis.text(x, y, f"{value:.3f}", ha="center", va="center", fontsize=8,
                          color="white" if value < 0.55 * upper else "black")
    if values.size:
        colorbar = figure.colorbar(image, ax=axis, shrink=0.9)
        colorbar.set_label("Median absolute pixel elasticity")
    figure.suptitle(
        "M2 synthetic software test only — pixel-resolved rate sensitivity\n"
        "Gray = incomplete or outside relative signal support"
    )
    figure.savefig(path, dpi=170)


def write_m2_pixel_sensitivity_atlas(
    atlas: M2PixelSensitivityAtlas,
    output_directory: str | Path,
) -> WrittenM2PixelSensitivityAtlas:
    """Write complete pixel rows, summaries, figure, and hash-bound provenance."""

    for name, source_path, expected_hash in atlas.input_files:
        if file_sha256(source_path) != expected_hash:
            raise ValueError(f"M2 pixel sensitivity input changed before writing: {name}")
    directory = Path(output_directory).resolve()
    if directory.exists():
        raise FileExistsError(f"refusing to overwrite M2 pixel sensitivity atlas: {directory}")
    directory.mkdir(parents=True, exist_ok=False)
    rows_csv_path = directory / "m2-pixel-sensitivity-rows.csv"
    summary_csv_path = directory / "m2-pixel-sensitivity-summary.csv"
    figure_path = directory / "m2-pixel-sensitivity.png"
    manifest_path = directory / "m2-pixel-sensitivity.manifest.json"
    with rows_csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(tuple(M2PixelSensitivityRow.__dataclass_fields__))
        for row in atlas.rows:
            writer.writerow(tuple(asdict(row).values()))
    with summary_csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(tuple(M2PixelSensitivitySummary.__dataclass_fields__))
        for summary in atlas.summaries:
            writer.writerow(tuple(asdict(summary).values()))
    _render_atlas(atlas, figure_path)
    manifest: dict[str, object] = {
        "schema_version": "1.0.0",
        "validation_status": "synthetic_software_test_only",
        "baseline_variant_id": atlas.baseline_variant_id,
        "low_factor": atlas.low_factor,
        "high_factor": atlas.high_factor,
        "relative_support_floor": atlas.relative_support_floor,
        "input_file_sha256": {name: sha for name, _, sha in atlas.input_files},
        "process_groups": list(atlas.process_groups),
        "pixel_centers_m": list(atlas.pixel_centers_m),
        "scenario_content_sha256": [
            {"process_group": group, "scale_factor": factor, "content_sha256": sha}
            for group, factor, sha in atlas.scenario_content_sha256
        ],
        "row_count": len(atlas.rows),
        "summary_count": len(atlas.summaries),
        "row_status_counts": atlas.row_status_counts,
        "rows_csv_file_sha256": file_sha256(rows_csv_path),
        "summary_csv_file_sha256": file_sha256(summary_csv_path),
        "figure_file_sha256": file_sha256(figure_path),
    }
    canonical = json.dumps(
        manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )
    manifest["content_sha256"] = "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    with manifest_path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(manifest, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    return WrittenM2PixelSensitivityAtlas(
        directory, rows_csv_path, summary_csv_path, figure_path, manifest_path
    )

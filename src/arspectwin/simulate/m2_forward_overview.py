"""Whole-grid, failure-retaining M2 synthetic process-ablation overview."""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np

from arspectwin.atomic import file_sha256
from arspectwin.simulate.m2_forward_artifact import validate_m2_forward_stress_artifact

ComparisonStatus = Literal[
    "paired_success", "blocked", "missing_variant", "saturated", "zero_baseline"
]
_COMPARISON_STATUSES: tuple[ComparisonStatus, ...] = (
    "paired_success", "blocked", "missing_variant", "saturated", "zero_baseline"
)


@dataclass(frozen=True)
class M2ForwardAblationRow:
    reduced_field_Td: float
    electron_density_m3: float
    total_argon_density_m3: float
    baseline_attempt_index: int | None
    ablated_attempt_index: int | None
    baseline_status: str | None
    ablated_status: str | None
    baseline_failed_stage: str | None
    ablated_failed_stage: str | None
    baseline_reason_code: str | None
    ablated_reason_code: str | None
    baseline_reason_codes: tuple[str, ...]
    ablated_reason_codes: tuple[str, ...]
    baseline_expected_signal_counts_sum: float | None
    ablated_expected_signal_counts_sum: float | None
    absolute_signal_difference_counts: float | None
    relative_signal_reduction: float | None
    comparison_status: ComparisonStatus


@dataclass(frozen=True)
class M2ForwardAblationOverview:
    source_report_path: Path
    source_report_file_sha256: str
    source_report_content_sha256: str
    source_audit_id: str
    source_attempt_count: int
    baseline_variant_id: str
    ablated_variant_id: str
    rows: tuple[M2ForwardAblationRow, ...]

    @property
    def comparison_status_counts(self) -> dict[str, int]:
        return {
            status: sum(row.comparison_status == status for row in self.rows)
            for status in _COMPARISON_STATUSES
        }


@dataclass(frozen=True)
class WrittenM2ForwardAblationOverview:
    directory: Path
    figure_path: Path
    csv_path: Path
    manifest_path: Path


def _row(
    coordinates: tuple[float, float, float],
    baseline: dict[str, Any] | None,
    ablated: dict[str, Any] | None,
) -> M2ForwardAblationRow:
    baseline_signal = None if baseline is None else baseline["expected_signal_counts_sum"]
    ablated_signal = None if ablated is None else ablated["expected_signal_counts_sum"]
    absolute_difference: float | None = None
    relative_reduction: float | None = None
    if baseline is None or ablated is None:
        status: ComparisonStatus = "missing_variant"
    elif (
        baseline["status"] != "success"
        or ablated["status"] != "success"
        or baseline_signal is None
        or ablated_signal is None
    ):
        status = "blocked"
    elif any(baseline["saturated_mask"]) or any(ablated["saturated_mask"]):
        status = "saturated"
    elif baseline_signal <= 0.0:
        status = "zero_baseline"
    else:
        status = "paired_success"
        absolute_difference = float(baseline_signal - ablated_signal)
        relative_reduction = absolute_difference / float(baseline_signal)
    return M2ForwardAblationRow(
        reduced_field_Td=coordinates[0],
        electron_density_m3=coordinates[1],
        total_argon_density_m3=coordinates[2],
        baseline_attempt_index=None if baseline is None else baseline["attempt_index"],
        ablated_attempt_index=None if ablated is None else ablated["attempt_index"],
        baseline_status=None if baseline is None else baseline["status"],
        ablated_status=None if ablated is None else ablated["status"],
        baseline_failed_stage=None if baseline is None else baseline["failed_stage"],
        ablated_failed_stage=None if ablated is None else ablated["failed_stage"],
        baseline_reason_code=None if baseline is None else baseline["reason_code"],
        ablated_reason_code=None if ablated is None else ablated["reason_code"],
        baseline_reason_codes=() if baseline is None else tuple(baseline["reason_codes"]),
        ablated_reason_codes=() if ablated is None else tuple(ablated["reason_codes"]),
        baseline_expected_signal_counts_sum=baseline_signal,
        ablated_expected_signal_counts_sum=ablated_signal,
        absolute_signal_difference_counts=absolute_difference,
        relative_signal_reduction=relative_reduction,
        comparison_status=status,
    )


def build_m2_forward_ablation_overview(
    report_path: str | Path,
    *,
    baseline_variant_id: str = "baseline",
    ablated_variant_id: str = "no_stepwise_4s_to_4p",
) -> M2ForwardAblationOverview:
    """Account for every validated attempt in a two-variant stress report."""

    if (
        not baseline_variant_id
        or not ablated_variant_id
        or baseline_variant_id == ablated_variant_id
    ):
        raise ValueError("baseline and ablation variant IDs must be distinct and non-empty")
    validated = validate_m2_forward_stress_artifact(report_path)
    report_hash = file_sha256(validated.path)
    payload = json.loads(validated.path.read_text(encoding="utf-8"))
    if file_sha256(validated.path) != report_hash or (
        payload.get("content_sha256") != validated.content_sha256
    ):
        raise ValueError("M2 forward source report changed during overview construction")
    allowed = {baseline_variant_id, ablated_variant_id}
    unexpected = {row["variant_id"] for row in payload["records"]} - allowed
    if unexpected:
        raise ValueError(f"M2 forward overview has unrequested variants: {sorted(unexpected)}")
    groups: dict[tuple[float, float, float], dict[str, dict[str, Any]]] = {}
    for record in payload["records"]:
        coordinates = (
            float(record["reduced_field_Td"]),
            float(record["electron_density_m3"]),
            float(record["total_argon_density_m3"]),
        )
        group = groups.setdefault(coordinates, {})
        variant_id = record["variant_id"]
        if variant_id in group:
            raise ValueError(f"duplicate M2 forward variant at condition {coordinates}")
        group[variant_id] = record
    rows = tuple(
        _row(coordinates, group.get(baseline_variant_id), group.get(ablated_variant_id))
        for coordinates, group in sorted(groups.items())
    )
    if sum(int(row.baseline_attempt_index is not None) + int(row.ablated_attempt_index is not None)
           for row in rows) != validated.record_count:
        raise ValueError("M2 forward overview did not account for every source attempt")
    return M2ForwardAblationOverview(
        source_report_path=validated.path,
        source_report_file_sha256=report_hash,
        source_report_content_sha256=validated.content_sha256,
        source_audit_id=validated.audit_id,
        source_attempt_count=validated.record_count,
        baseline_variant_id=baseline_variant_id,
        ablated_variant_id=ablated_variant_id,
        rows=rows,
    )


def _percent_label(value: float) -> str:
    percent = value * 100.0
    if percent != 0.0 and abs(percent) < 1e-4:
        return f"{percent:.2g}%"
    if percent != 0.0 and abs(percent) < 0.1:
        return f"{percent:.4f}%"
    return f"{percent:.1f}%"


def _render_overview(overview: M2ForwardAblationOverview, figure_path: Path) -> None:
    from matplotlib import colormaps
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.colors import Normalize
    from matplotlib.figure import Figure
    from matplotlib.ticker import PercentFormatter

    fields = sorted({row.reduced_field_Td for row in overview.rows})
    electron_densities = sorted({row.electron_density_m3 for row in overview.rows})
    argon_densities = sorted({row.total_argon_density_m3 for row in overview.rows})
    if len(fields) > 6 or len(electron_densities) > 12 or len(argon_densities) > 12:
        raise ValueError("M2 overview plot supports at most 6 fields and 12-by-12 density cells")
    values = [
        row.relative_signal_reduction
        for row in overview.rows
        if row.relative_signal_reduction is not None
    ]
    lower = min(0.0, min(values)) if values else 0.0
    upper = max(0.0, max(values)) if values else 1.0
    if upper == lower:
        upper = lower + 1.0
    cmap = colormaps["viridis"].with_extremes(bad="#dddddd")
    normalization = Normalize(vmin=lower, vmax=upper)
    figure = Figure(figsize=(max(7.0, len(fields) * 3.7), 5.3), layout="constrained")
    FigureCanvasAgg(figure)
    axes = figure.subplots(1, len(fields), sharey=True)
    axes_tuple = (axes,) if len(fields) == 1 else tuple(axes)
    image = None
    for field, axis in zip(fields, axes_tuple, strict=True):
        matrix = np.full((len(argon_densities), len(electron_densities)), np.nan)
        for row in overview.rows:
            if row.reduced_field_Td == field and row.relative_signal_reduction is not None:
                y = argon_densities.index(row.total_argon_density_m3)
                x = electron_densities.index(row.electron_density_m3)
                matrix[y, x] = row.relative_signal_reduction
        image = axis.imshow(np.ma.masked_invalid(matrix), cmap=cmap, norm=normalization)
        axis.set_title(f"E/N = {field:g} Td")
        axis.set_xticks(range(len(electron_densities)))
        axis.set_xticklabels([f"{value:.0e}" for value in electron_densities])
        axis.set_yticks(range(len(argon_densities)))
        axis.set_yticklabels([f"{value:.0e}" for value in argon_densities])
        axis.set_xlabel("Electron density (m$^{-3}$)")
        for y in range(len(argon_densities)):
            for x in range(len(electron_densities)):
                value = matrix[y, x]
                label = "×" if np.isnan(value) else _percent_label(value)
                contrast = (value - lower) / (upper - lower) if np.isfinite(value) else 1.0
                axis.text(
                    x, y, label, ha="center", va="center", fontsize=9,
                    color="white" if contrast < 0.55 else "black",
                )
    axes_tuple[0].set_ylabel("Total Ar density (m$^{-3}$)")
    if values and image is not None:
        colorbar = figure.colorbar(image, ax=axes_tuple, shrink=0.85, format=PercentFormatter(1.0))
        colorbar.set_label("Expected-signal reduction")
    figure.suptitle("M2 synthetic software test only — whole-grid process ablation")
    figure.text(
        0.5, 0.01, "× = unavailable comparison; percentages are not physical Ar predictions",
        ha="center", fontsize=9,
    )
    figure.savefig(figure_path, dpi=170)


def write_m2_forward_ablation_overview(
    overview: M2ForwardAblationOverview,
    output_directory: str | Path,
) -> WrittenM2ForwardAblationOverview:
    """Write all comparison rows, one overview figure, and hash-bound metadata."""

    if file_sha256(overview.source_report_path) != overview.source_report_file_sha256:
        raise ValueError("M2 forward source report changed before overview writing")
    directory = Path(output_directory).resolve()
    if directory.exists():
        raise FileExistsError(f"refusing to overwrite M2 forward overview: {directory}")
    directory.mkdir(parents=True, exist_ok=False)
    figure_path = directory / "m2-ablation-overview.png"
    csv_path = directory / "m2-ablation-overview.csv"
    manifest_path = directory / "m2-ablation-overview.manifest.json"
    _render_overview(overview, figure_path)
    with csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow((
            "reduced_field_Td", "electron_density_m3", "total_argon_density_m3",
            "baseline_attempt_index", "ablated_attempt_index", "baseline_status", "ablated_status",
            "baseline_failed_stage", "ablated_failed_stage", "baseline_reason_code",
            "ablated_reason_code", "baseline_reason_codes", "ablated_reason_codes",
            "baseline_expected_signal_counts_sum", "ablated_expected_signal_counts_sum",
            "absolute_signal_difference_counts", "relative_signal_reduction", "comparison_status",
        ))
        for row in overview.rows:
            writer.writerow((
                row.reduced_field_Td, row.electron_density_m3, row.total_argon_density_m3,
                row.baseline_attempt_index, row.ablated_attempt_index,
                row.baseline_status, row.ablated_status,
                row.baseline_failed_stage, row.ablated_failed_stage,
                row.baseline_reason_code, row.ablated_reason_code,
                "|".join(row.baseline_reason_codes), "|".join(row.ablated_reason_codes),
                row.baseline_expected_signal_counts_sum, row.ablated_expected_signal_counts_sum,
                row.absolute_signal_difference_counts, row.relative_signal_reduction,
                row.comparison_status,
            ))
    values = [
        row.relative_signal_reduction
        for row in overview.rows
        if row.relative_signal_reduction is not None
    ]
    manifest = {
        "schema_version": "1.0.0",
        "validation_status": "synthetic_software_test_only",
        "source_audit_id": overview.source_audit_id,
        "source_report_file_sha256": overview.source_report_file_sha256,
        "source_report_content_sha256": overview.source_report_content_sha256,
        "source_attempt_count": overview.source_attempt_count,
        "condition_count": len(overview.rows),
        "baseline_variant_id": overview.baseline_variant_id,
        "ablated_variant_id": overview.ablated_variant_id,
        "comparison_status_counts": overview.comparison_status_counts,
        "minimum_relative_signal_reduction": min(values) if values else None,
        "maximum_relative_signal_reduction": max(values) if values else None,
        "figure_file_sha256": file_sha256(figure_path),
        "csv_file_sha256": file_sha256(csv_path),
    }
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8", newline="\n",
    )
    return WrittenM2ForwardAblationOverview(directory, figure_path, csv_path, manifest_path)

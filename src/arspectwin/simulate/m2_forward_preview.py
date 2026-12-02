"""Inspect one paired synthetic M2 pixel spectrum from a validated stress report."""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from arspectwin.atomic import file_sha256
from arspectwin.simulate.m2_forward_artifact import validate_m2_forward_stress_artifact


@dataclass(frozen=True)
class M2ForwardPairRecord:
    attempt_index: int
    variant_id: str
    reduced_field_Td: float
    electron_density_m3: float
    total_argon_density_m3: float
    expected_signal_counts_sum: float
    expected_linear_counts: tuple[float, ...]
    detector_counts: tuple[float, ...]
    saturated_mask: tuple[bool, ...]


@dataclass(frozen=True)
class M2ForwardSkippedPair:
    reduced_field_Td: float
    electron_density_m3: float
    total_argon_density_m3: float
    reason: str


@dataclass(frozen=True)
class M2ForwardPairPreview:
    source_report_path: Path
    source_report_file_sha256: str
    source_report_content_sha256: str
    source_audit_id: str
    pixel_centers_m: tuple[float, ...]
    baseline: M2ForwardPairRecord
    ablated: M2ForwardPairRecord
    eligible_pair_count: int
    skipped_pairs: tuple[M2ForwardSkippedPair, ...]

    @property
    def skipped_pair_count(self) -> int:
        return len(self.skipped_pairs)


@dataclass(frozen=True)
class WrittenM2ForwardPairPreview:
    directory: Path
    figure_path: Path
    csv_path: Path
    manifest_path: Path


def _pair_record(row: dict[str, Any]) -> M2ForwardPairRecord:
    return M2ForwardPairRecord(
        attempt_index=int(row["attempt_index"]),
        variant_id=str(row["variant_id"]),
        reduced_field_Td=float(row["reduced_field_Td"]),
        electron_density_m3=float(row["electron_density_m3"]),
        total_argon_density_m3=float(row["total_argon_density_m3"]),
        expected_signal_counts_sum=float(row["expected_signal_counts_sum"]),
        expected_linear_counts=tuple(float(value) for value in row["expected_linear_counts"]),
        detector_counts=tuple(float(value) for value in row["detector_counts"]),
        saturated_mask=tuple(bool(value) for value in row["saturated_mask"]),
    )


def build_m2_forward_pair_preview(
    report_path: str | Path,
    *,
    baseline_variant_id: str = "baseline",
    ablated_variant_id: str = "no_stepwise_4s_to_4p",
) -> M2ForwardPairPreview:
    """Pick the largest-count-contrast unsaturated pair without rerunning physics."""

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
        raise ValueError("M2 forward source report changed during preview selection")
    groups: dict[tuple[float, float, float], dict[str, dict[str, Any]]] = {}
    for row in payload["records"]:
        variant_id = row["variant_id"]
        if variant_id not in (baseline_variant_id, ablated_variant_id):
            continue
        coordinates = (
            float(row["reduced_field_Td"]),
            float(row["electron_density_m3"]),
            float(row["total_argon_density_m3"]),
        )
        group = groups.setdefault(coordinates, {})
        if variant_id in group:
            raise ValueError(f"duplicate M2 forward variant at condition {coordinates}")
        group[variant_id] = row
    eligible: list[tuple[tuple[float, float, float], dict[str, Any], dict[str, Any]]] = []
    skipped: list[M2ForwardSkippedPair] = []
    for coordinates, group in sorted(groups.items()):
        baseline = group.get(baseline_variant_id)
        ablated = group.get(ablated_variant_id)
        if baseline is None or ablated is None:
            reason = "missing_matched_variant"
        elif baseline["status"] != "success" or ablated["status"] != "success":
            reason = "non_successful_variant"
        elif any(baseline["saturated_mask"]) or any(ablated["saturated_mask"]):
            reason = "saturated_variant"
        elif baseline["expected_signal_counts_sum"] <= 0.0:
            reason = "nonpositive_baseline_signal"
        else:
            eligible.append((coordinates, baseline, ablated))
            continue
        skipped.append(M2ForwardSkippedPair(*coordinates, reason))
    if not eligible:
        raise ValueError("no successful unsaturated M2 forward variant pair is available")
    eligible.sort(
        key=lambda item: (
            -abs(
                item[1]["expected_signal_counts_sum"]
                - item[2]["expected_signal_counts_sum"]
            ),
            item[0],
        )
    )
    _, baseline_row, ablated_row = eligible[0]
    return M2ForwardPairPreview(
        source_report_path=validated.path,
        source_report_file_sha256=report_hash,
        source_report_content_sha256=validated.content_sha256,
        source_audit_id=validated.audit_id,
        pixel_centers_m=tuple(float(value) for value in payload["pixel_centers_m"]),
        baseline=_pair_record(baseline_row),
        ablated=_pair_record(ablated_row),
        eligible_pair_count=len(eligible),
        skipped_pairs=tuple(skipped),
    )


def _render_pair(preview: M2ForwardPairPreview, figure_path: Path) -> None:
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    wavelength_nm = [value * 1e9 for value in preview.pixel_centers_m]
    figure = Figure(figsize=(9.5, 6.5), layout="constrained")
    FigureCanvasAgg(figure)
    expected_axis, difference_axis = figure.subplots(2, 1, sharex=True)
    for record, label, color in (
        (preview.baseline, "Baseline", "#2864a5"),
        (preview.ablated, "Stepwise excitation off", "#b05b27"),
    ):
        expected_axis.step(
            wavelength_nm, record.expected_linear_counts,
            where="mid", label=label, color=color, linewidth=1.6,
        )
    difference = [
        baseline - ablated
        for baseline, ablated in zip(
            preview.baseline.expected_linear_counts,
            preview.ablated.expected_linear_counts,
            strict=True,
        )
    ]
    difference_axis.step(
        wavelength_nm, difference, where="mid", color="#5e4b91", linewidth=1.6
    )
    difference_axis.axhline(0.0, color="#777777", linewidth=0.7)
    expected_axis.set_ylabel("Expected linear counts / pixel")
    difference_axis.set_ylabel("Baseline − ablated\nexpected counts / pixel")
    difference_axis.set_xlabel("Pixel-center wavelength (nm)")
    for axis in (expected_axis, difference_axis):
        axis.grid(True, alpha=0.2)
        axis.ticklabel_format(axis="y", style="sci", scilimits=(-3, 4))
    expected_axis.legend(loc="upper right")
    field = preview.baseline.reduced_field_Td
    electron_density = preview.baseline.electron_density_m3
    argon_density = preview.baseline.total_argon_density_m3
    figure.suptitle(
        "M2 synthetic software test only — not a physical Ar prediction\n"
        f"Numerical stress point: E/N={field:g} Td, "
        f"nₑ={electron_density:.3g} m⁻³, nAr={argon_density:.3g} m⁻³"
    )
    figure.savefig(figure_path, dpi=170)


def write_m2_forward_pair_preview(
    preview: M2ForwardPairPreview,
    output_directory: str | Path,
) -> WrittenM2ForwardPairPreview:
    """Write a non-overwriting plot, exact pixel CSV, and hash-bound metadata."""

    if file_sha256(preview.source_report_path) != preview.source_report_file_sha256:
        raise ValueError("M2 forward source report changed before preview writing")
    directory = Path(output_directory).resolve()
    if directory.exists():
        raise FileExistsError(f"refusing to overwrite M2 forward preview: {directory}")
    directory.mkdir(parents=True, exist_ok=False)
    figure_path = directory / "m2-forward-pair.png"
    csv_path = directory / "m2-forward-pair.csv"
    manifest_path = directory / "m2-forward-pair.manifest.json"
    _render_pair(preview, figure_path)
    with csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow((
            "pixel_center_m", "baseline_expected_linear_counts", "ablated_expected_linear_counts",
            "baseline_detector_counts", "ablated_detector_counts",
            "baseline_saturated", "ablated_saturated",
        ))
        for index, wavelength in enumerate(preview.pixel_centers_m):
            writer.writerow((
                wavelength,
                preview.baseline.expected_linear_counts[index],
                preview.ablated.expected_linear_counts[index],
                preview.baseline.detector_counts[index],
                preview.ablated.detector_counts[index],
                preview.baseline.saturated_mask[index],
                preview.ablated.saturated_mask[index],
            ))
    baseline_sum = preview.baseline.expected_signal_counts_sum
    ablated_sum = preview.ablated.expected_signal_counts_sum
    manifest = {
        "schema_version": "1.0.0",
        "validation_status": "synthetic_software_test_only",
        "selection_rule": "largest_absolute_signal_count_contrast_unsaturated_matched_pair",
        "source_audit_id": preview.source_audit_id,
        "source_report_file_sha256": preview.source_report_file_sha256,
        "source_report_content_sha256": preview.source_report_content_sha256,
        "baseline_variant_id": preview.baseline.variant_id,
        "ablated_variant_id": preview.ablated.variant_id,
        "baseline_attempt_index": preview.baseline.attempt_index,
        "ablated_attempt_index": preview.ablated.attempt_index,
        "reduced_field_Td": preview.baseline.reduced_field_Td,
        "electron_density_m3": preview.baseline.electron_density_m3,
        "total_argon_density_m3": preview.baseline.total_argon_density_m3,
        "pixel_count": len(preview.pixel_centers_m),
        "baseline_expected_signal_counts_sum": baseline_sum,
        "ablated_expected_signal_counts_sum": ablated_sum,
        "relative_signal_reduction": (baseline_sum - ablated_sum) / baseline_sum,
        "eligible_pair_count": preview.eligible_pair_count,
        "skipped_pair_count": preview.skipped_pair_count,
        "skipped_pairs": [skipped.__dict__ for skipped in preview.skipped_pairs],
        "figure_file_sha256": file_sha256(figure_path),
        "csv_file_sha256": file_sha256(csv_path),
    }
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8", newline="\n",
    )
    return WrittenM2ForwardPairPreview(directory, figure_path, csv_path, manifest_path)

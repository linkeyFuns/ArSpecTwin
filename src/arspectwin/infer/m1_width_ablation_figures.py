"""Traceable static figures from an already validated M1 width-ablation report."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, cast

import numpy as np
from numpy.typing import NDArray

from arspectwin.atomic import file_sha256
from arspectwin.infer.m1_width_ablation_report import validate_m1_width_ablation_report

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]
METHOD = "saved_cpu_expected_counts_and_fixed_width_relative_error"


@dataclass(frozen=True)
class WidthFigureFitRow:
    case_id: str
    scenario_id: str
    truth_ilsf_fwhm_nm: float
    status: str
    relative_error: tuple[float, float, float] | None


@dataclass(frozen=True)
class M1WidthAblationFigures:
    report_manifest_path: Path
    report_manifest_sha256: str
    report_arrays_path: Path
    report_arrays_sha256: str
    scenario_id: str
    scenario_ids: tuple[str, ...]
    case_ids: tuple[str, ...]
    pixel_centers_nm: FloatArray
    fit_mask: BoolArray
    observed_expected_counts: FloatArray
    fixed_rows: tuple[WidthFigureFitRow, ...]
    omitted_fixed_rows: tuple[WidthFigureFitRow, ...]
    omitted_spectrum_cases: tuple[str, ...]
    no_constraint_count: int
    reference_case_index: int
    focus_index: int
    window_half_width_nm: float


@dataclass(frozen=True)
class WrittenM1WidthAblationFigures:
    directory: Path
    spectrum_path: Path
    error_path: Path
    manifest_path: Path


@dataclass(frozen=True)
class ValidatedM1WidthAblationFigures:
    case_count: int
    scenario_count: int
    omitted_fixed_count: int
    manifest_file_sha256: str


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def _json_rows(rows: tuple[WidthFigureFitRow, ...]) -> list[dict[str, Any]]:
    return cast(
        list[dict[str, Any]],
        json.loads(json.dumps([asdict(row) for row in rows], allow_nan=False)),
    )


def _fit_row(record: dict[str, Any]) -> WidthFigureFitRow:
    error = record["relative_error"]
    values = None if error is None else tuple(float(item) for item in error)
    if values is not None and (len(values) != 3 or not np.all(np.isfinite(values))):
        raise ValueError("M1 width figure relative error is invalid")
    return WidthFigureFitRow(
        str(record["case_id"]),
        str(record["scenario_id"]),
        float(record["truth_ilsf_fwhm_m"]) * 1e9,
        str(record["status"]),
        values,
    )


def build_m1_width_ablation_figures(
    report_directory: str | Path, *, scenario_id: str | None = None
) -> M1WidthAblationFigures:
    """Select saved counts and fit errors without rerunning or inventing a measurement."""
    root = Path(report_directory).resolve()
    validate_m1_width_ablation_report(root)
    manifest_path = root / "m1-width-ablation.manifest.json"
    arrays_path = root / "m1-width-ablation.npz"
    payload: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
    cases = tuple(str(item) for item in payload["case_ids"])
    scenarios = tuple(str(item) for item in payload["scenario_ids"])
    selected = scenario_id or scenarios[0]
    if selected not in scenarios:
        raise ValueError(f"M1 width figure scenario is absent: {selected}")
    rows = payload["rows"]
    fixed = tuple(_fit_row(row) for row in rows if row["arm"] == "fixed_ilsf")
    if len(fixed) != len(cases) * len(scenarios) or {
        (row.case_id, row.scenario_id) for row in fixed
    } != {(case, scenario) for case in cases for scenario in scenarios}:
        raise ValueError("M1 width figure fixed-arm row topology is invalid")
    no_constraint_count = sum(row["arm"] == "no_constraint" for row in rows)
    if no_constraint_count != len(cases) * len(scenarios):
        raise ValueError("M1 width figure no-constraint row topology is invalid")
    with np.load(arrays_path, allow_pickle=False) as arrays:
        pixel_nm = np.asarray(arrays["pixel_centers_m"], dtype=np.float64) * 1e9
        masks = np.asarray(arrays["fit_masks"], dtype=np.bool_)
        observed = np.asarray(arrays["observed_expected_counts"], dtype=np.float64)
    scenario_index = scenarios.index(selected)
    fit_mask = masks[scenario_index]
    selected_counts = observed[:, scenario_index, :]
    spectrum_available = tuple(
        np.all(np.isfinite(selected_counts[index]))
        and next(
            row for row in fixed
            if row.case_id == case and row.scenario_id == selected
        ).status != "source_unavailable"
        for index, case in enumerate(cases)
    )
    first_available = next(
        (index for index, available in enumerate(spectrum_available) if available),
        None,
    )
    if first_available is None or not np.any(fit_mask):
        raise ValueError("M1 width figure has no available CPU spectrum on the fit mask")
    selected_pixels = np.flatnonzero(fit_mask)
    focus_index = int(
        selected_pixels[np.argmax(selected_counts[first_available, selected_pixels])]
    )
    pitch_nm = float(np.median(np.diff(pixel_nm)))
    if not np.isfinite(pitch_nm) or pitch_nm <= 0.0:
        raise ValueError("M1 width figure pixel spacing is invalid")
    half_width_nm = 7.0 * pitch_nm
    omitted = tuple(row for row in fixed if row.relative_error is None)
    omitted_spectra = tuple(
        case for index, case in enumerate(cases) if not spectrum_available[index]
    )
    return M1WidthAblationFigures(
        manifest_path, file_sha256(manifest_path), arrays_path, file_sha256(arrays_path),
        selected, scenarios, cases, pixel_nm, fit_mask, selected_counts, fixed, omitted,
        omitted_spectra, no_constraint_count, first_available, focus_index, half_width_nm,
    )


def _render_spectrum(data: M1WidthAblationFigures, path: Path) -> None:
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    figure = Figure(figsize=(10.5, 6.2), layout="constrained")
    FigureCanvasAgg(figure)
    upper, lower = figure.subplots(2, 1, sharex=True, height_ratios=(2.1, 1.0))
    x = data.pixel_centers_nm
    center = x[data.focus_index]
    window = np.abs(x - center) <= data.window_half_width_nm
    reference = data.observed_expected_counts[data.reference_case_index, window]
    colors = ("#225A86", "#B45F35", "#39795C", "#755C92", "#84732D")
    for index, case in enumerate(data.case_ids):
        row = next(
            item for item in data.fixed_rows
            if item.case_id == case and item.scenario_id == data.scenario_id
        )
        counts = data.observed_expected_counts[index, window]
        if case in data.omitted_spectrum_cases:
            continue
        color = colors[index % len(colors)]
        label = f"{row.truth_ilsf_fwhm_nm:.3g} nm truth"
        upper.plot(x[window], counts, "o-", linewidth=1.3, markersize=3.8,
                   color=color, label=label)
        lower.plot(x[window], counts - reference, "o-", linewidth=1.1,
                   markersize=3.2, color=color)
    lower.axhline(0.0, color="0.35", linewidth=0.7)
    upper.set_title(
        f"M1 CPU expected counts · {data.scenario_id} · simulation assumptions only"
    )
    upper.set_ylabel("Expected detector counts / pixel")
    lower.set_ylabel(
        f"Difference from {data.case_ids[data.reference_case_index]} (counts)"
    )
    lower.set_xlabel("Wavelength in air (nm)")
    lower.set_xlim(center - data.window_half_width_nm, center + data.window_half_width_nm)
    upper.grid(True, alpha=0.18)
    lower.grid(True, alpha=0.18)
    upper.legend(fontsize=8)
    figure.savefig(path, dpi=170)


def _render_errors(data: M1WidthAblationFigures, path: Path) -> None:
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    figure = Figure(figsize=(10.5, 8.1), layout="constrained")
    FigureCanvasAgg(figure)
    axes = figure.subplots(3, 1, sharex=True)
    labels = (
        "Excitation temperature error (%)",
        "Upper-state column error (%)",
        "Intrinsic Gaussian sigma error (%)",
    )
    colors = ("#225A86", "#B45F35", "#39795C", "#755C92", "#84732D")
    for metric, axis in enumerate(axes):
        for index, scenario in enumerate(data.scenario_ids):
            scenario_rows = sorted(
                (row for row in data.fixed_rows
                 if row.scenario_id == scenario and row.relative_error is not None),
                key=lambda row: row.truth_ilsf_fwhm_nm,
            )
            if not scenario_rows:
                continue
            x = [row.truth_ilsf_fwhm_nm for row in scenario_rows]
            y = [100.0 * row.relative_error[metric] for row in scenario_rows
                 if row.relative_error is not None]
            color = colors[index % len(colors)]
            axis.plot(x, y, color=color, linewidth=1.0, alpha=0.75,
                      label=scenario if metric == 0 else None)
            for row, value in zip(scenario_rows, y, strict=True):
                marker = "x" if row.status == "boundary_limited" else "o"
                axis.plot(row.truth_ilsf_fwhm_nm, value, marker=marker, linestyle="none",
                          color=color, markersize=6)
        axis.axhline(0.0, linewidth=0.7, color="0.35")
        axis.set_ylabel(labels[metric])
        axis.grid(True, alpha=0.18)
    axes[0].set_title(
        "Fixed-ILSF fit error · circles: interior; crosses: boundary-limited"
    )
    axes[-1].set_xlabel("Truth ILSF FWHM (nm); inverse ILSF held fixed")
    if any(row.relative_error is not None for row in data.fixed_rows):
        axes[0].legend(fontsize=8)
    else:
        axes[0].text(0.5, 0.5, "No numeric fixed-ILSF estimates", ha="center",
                     va="center", transform=axes[0].transAxes)
    figure.suptitle(
        f"{data.no_constraint_count} no-constraint states have no estimate; "
        f"{len(data.omitted_fixed_rows)} fixed states omitted",
        fontsize=9,
    )
    figure.savefig(path, dpi=170)


def write_m1_width_ablation_figures(
    data: M1WidthAblationFigures, directory: str | Path
) -> WrittenM1WidthAblationFigures:
    for path, digest in (
        (data.report_manifest_path, data.report_manifest_sha256),
        (data.report_arrays_path, data.report_arrays_sha256),
    ):
        if file_sha256(path) != digest:
            raise ValueError("M1 width figure input changed before write")
    root = Path(directory).resolve()
    if root.exists():
        raise FileExistsError(f"refusing to overwrite M1 width figures: {root}")
    root.mkdir(parents=True, exist_ok=False)
    spectrum_path = root / "m1-width-spectra.png"
    error_path = root / "m1-width-errors.png"
    manifest_path = root / "m1-width-figures.manifest.json"
    _render_spectrum(data, spectrum_path)
    _render_errors(data, error_path)
    payload: dict[str, Any] = {
        "schema_version": "1.0.0",
        "validation_status": "simulation_assumptions_only",
        "method": METHOD,
        "report_manifest_path": str(data.report_manifest_path),
        "report_manifest_sha256": data.report_manifest_sha256,
        "report_arrays_path": str(data.report_arrays_path),
        "report_arrays_sha256": data.report_arrays_sha256,
        "scenario_id": data.scenario_id,
        "scenario_ids": list(data.scenario_ids),
        "case_ids": list(data.case_ids),
        "focus_wavelength_nm": float(data.pixel_centers_nm[data.focus_index]),
        "reference_case_id": data.case_ids[data.reference_case_index],
        "window_half_width_nm": data.window_half_width_nm,
        "fixed_rows": _json_rows(data.fixed_rows),
        "omitted_fixed_rows": _json_rows(data.omitted_fixed_rows),
        "omitted_spectrum_cases": list(data.omitted_spectrum_cases),
        "no_constraint_count": data.no_constraint_count,
        "spectrum_file_sha256": file_sha256(spectrum_path),
        "error_file_sha256": file_sha256(error_path),
    }
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    manifest_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8", newline="\n",
    )
    return WrittenM1WidthAblationFigures(root, spectrum_path, error_path, manifest_path)


def validate_m1_width_ablation_figures(
    directory: str | Path,
) -> ValidatedM1WidthAblationFigures:
    root = Path(directory).resolve()
    manifest_path = root / "m1-width-figures.manifest.json"
    payload: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
    checksum = payload.pop("content_sha256", None)
    if (
        payload.get("schema_version") != "1.0.0"
        or payload.get("validation_status") != "simulation_assumptions_only"
        or payload.get("method") != METHOD
        or checksum != "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    ):
        raise ValueError("M1 width figure manifest identity is invalid")
    for field, filename in (
        ("spectrum_file_sha256", "m1-width-spectra.png"),
        ("error_file_sha256", "m1-width-errors.png"),
    ):
        if file_sha256(root / filename) != payload.get(field):
            raise ValueError(f"M1 width figure hash differs: {field}")
    source_root = Path(payload["report_manifest_path"]).parent
    rebuilt = build_m1_width_ablation_figures(
        source_root, scenario_id=str(payload["scenario_id"])
    )
    expected = {
        "report_manifest_path": str(rebuilt.report_manifest_path),
        "report_manifest_sha256": rebuilt.report_manifest_sha256,
        "report_arrays_path": str(rebuilt.report_arrays_path),
        "report_arrays_sha256": rebuilt.report_arrays_sha256,
        "scenario_id": rebuilt.scenario_id,
        "scenario_ids": list(rebuilt.scenario_ids),
        "case_ids": list(rebuilt.case_ids),
        "focus_wavelength_nm": float(rebuilt.pixel_centers_nm[rebuilt.focus_index]),
        "reference_case_id": rebuilt.case_ids[rebuilt.reference_case_index],
        "window_half_width_nm": rebuilt.window_half_width_nm,
        "fixed_rows": _json_rows(rebuilt.fixed_rows),
        "omitted_fixed_rows": _json_rows(rebuilt.omitted_fixed_rows),
        "omitted_spectrum_cases": list(rebuilt.omitted_spectrum_cases),
        "no_constraint_count": rebuilt.no_constraint_count,
    }
    if any(payload.get(key) != value for key, value in expected.items()):
        raise ValueError("M1 width figure metadata differs from source replay")
    return ValidatedM1WidthAblationFigures(
        len(rebuilt.case_ids), len(rebuilt.scenario_ids), len(rebuilt.omitted_fixed_rows),
        file_sha256(manifest_path),
    )

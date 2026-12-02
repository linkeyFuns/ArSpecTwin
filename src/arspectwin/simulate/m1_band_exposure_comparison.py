"""Compare saved M1 leave-one-band-out ablations across exposure assumptions."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from arspectwin.atomic import file_sha256
from arspectwin.simulate.m1_band_ablation import validate_m1_band_ablation
from arspectwin.simulate.m1_scenario_shape_atlas import validate_m1_scenario_shape_atlas

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]


@dataclass(frozen=True)
class M1BandExposureInput:
    ablation_manifest_path: Path
    ablation_manifest_file_sha256: str
    atlas_manifest_path: Path
    atlas_manifest_file_sha256: str


@dataclass(frozen=True)
class M1BandExposureSummary:
    exposure_s: float
    scenario_id: str
    status: str
    baseline_distance: float | None
    usable_pixel_count: int | None
    saturated_pixel_count: int | None
    top_region_id: str | None
    top_distance2_drop_fraction: float | None


@dataclass(frozen=True)
class M1BandExposureRow:
    exposure_s: float
    scenario_id: str
    excluded_region_id: str
    status: str
    removed_pixel_count: int | None
    remaining_distance: float | None
    distance2_drop_fraction: float | None


@dataclass(frozen=True)
class M1BandExposureStability:
    scenario_id: str
    top_region_ids: tuple[str | None, ...]
    same_top_region_across_exposures: bool | None


@dataclass(frozen=True)
class M1BandExposureComparison:
    sweep_id: str
    exposures_s: tuple[float, ...]
    window_fwhm: float
    scenario_ids: tuple[str, ...]
    transition_ids: tuple[str, ...]
    line_centers_m: FloatArray
    source_files: tuple[tuple[str, str], ...]
    inputs: tuple[M1BandExposureInput, ...]
    summaries: tuple[M1BandExposureSummary, ...]
    rows: tuple[M1BandExposureRow, ...]
    stabilities: tuple[M1BandExposureStability, ...]


@dataclass(frozen=True)
class WrittenM1BandExposureComparison:
    directory: Path
    figure_path: Path
    manifest_path: Path


@dataclass(frozen=True)
class ValidatedM1BandExposureComparison:
    exposure_count: int
    scenario_count: int
    row_count: int
    manifest_file_sha256: str


def build_m1_band_exposure_comparison(
    ablation_directories: tuple[str | Path, ...] | list[str | Path],
) -> M1BandExposureComparison:
    """Contrast matched line-region ablations, retaining exposure-specific saturation."""

    if len(ablation_directories) < 2:
        raise ValueError("M1 band exposure comparison requires at least two ablations")
    inputs: list[M1BandExposureInput] = []
    summaries: list[M1BandExposureSummary] = []
    rows: list[M1BandExposureRow] = []
    exposures: list[float] = []
    expected_context: tuple[Any, ...] | None = None
    source_files: tuple[tuple[str, str], ...] = ()
    sweep_id = ""
    window_fwhm = 0.0
    scenario_ids: tuple[str, ...] = ()
    transition_ids: tuple[str, ...] = ()
    line_centers_m = np.array([], dtype=np.float64)
    for directory in ablation_directories:
        root = Path(directory).resolve()
        validate_m1_band_ablation(root)
        ablation_path = root / "m1-band-ablation.manifest.json"
        ablation: dict[str, Any] = json.loads(ablation_path.read_text(encoding="utf-8"))
        atlas_path = Path(ablation["atlas_manifest_path"]).resolve()
        if file_sha256(atlas_path) != ablation["atlas_manifest_file_sha256"]:
            raise ValueError("M1 band exposure source atlas changed")
        validate_m1_scenario_shape_atlas(atlas_path.parent)
        atlas: dict[str, Any] = json.loads(atlas_path.read_text(encoding="utf-8"))
        atlas_sources = tuple(
            (item["label"], item["sha256"]) for item in atlas["input_files"]
        )
        if atlas_sources != tuple(
            (item["label"], item["sha256"]) for item in ablation["source_files"]
        ):
            raise ValueError("M1 band exposure atlas and ablation source identities differ")
        for item in atlas["input_files"]:
            if file_sha256(Path(item["path"])) != item["sha256"]:
                raise ValueError(f"M1 band exposure physical input changed: {item['label']}")
        exposure = float(ablation["exposure_s"])
        if not np.isfinite(exposure) or exposure <= 0.0:
            raise ValueError("M1 band exposure value is invalid")
        if exposures and exposure <= exposures[-1]:
            raise ValueError("M1 band exposure inputs must be strictly increasing")
        if exposure != atlas["exposure_s"]:
            raise ValueError("M1 band exposure atlas and ablation differ")
        context = (
            ablation["sweep_id"], tuple(ablation["scenario_ids"]),
            tuple(ablation["transition_ids"]), tuple(ablation["line_centers_m"]),
            tuple((item["label"], item["sha256"]) for item in ablation["source_files"]),
            float(atlas["window_fwhm"]),
        )
        with np.load(atlas_path.parent / "m1-scenario-shape.npz", allow_pickle=False) as arrays:
            region_index = np.asarray(arrays["line_region_index"], dtype=np.int64)
            line_centers = np.asarray(arrays["line_centers_m"], dtype=np.float64)
        if not np.array_equal(line_centers, np.asarray(ablation["line_centers_m"])):
            raise ValueError("M1 band exposure line centers differ from atlas")
        if expected_context is None:
            expected_context = (*context, region_index)
            sweep_id = str(ablation["sweep_id"])
            window_fwhm = float(atlas["window_fwhm"])
            scenario_ids = tuple(str(value) for value in ablation["scenario_ids"])
            transition_ids = tuple(str(value) for value in ablation["transition_ids"])
            line_centers_m = np.asarray(ablation["line_centers_m"], dtype=np.float64)
            source_files = context[4]
        elif context != expected_context[:-1] or not np.array_equal(
            region_index, expected_context[-1]
        ):
            raise ValueError("M1 band exposure region partition or source identity differs")
        if (
            atlas["sweep_id"] != sweep_id
            or tuple(atlas["scenario_ids"]) != scenario_ids
            or tuple(atlas["transition_ids"]) != transition_ids
        ):
            raise ValueError("M1 band exposure atlas identities differ")
        exposures.append(exposure)
        inputs.append(M1BandExposureInput(
            ablation_path, file_sha256(ablation_path), atlas_path, file_sha256(atlas_path)
        ))
        region_ids = (*transition_ids, "outside_line_windows")
        for scenario_index, scenario_id in enumerate(scenario_ids):
            baseline = ablation["baselines"][scenario_index]
            atlas_row = atlas["rows"][scenario_index]
            if (
                baseline["scenario_id"] != scenario_id
                or atlas_row["scenario_id"] != scenario_id
                or baseline["usable_pixel_count"] != atlas_row["usable_pixel_count"]
                or (baseline["distance"] is not None and not np.isclose(
                    baseline["distance"] ** 2, atlas_row["squared_distance"],
                    rtol=1e-10, atol=1e-10,
                ))
            ):
                raise ValueError("M1 band exposure baseline disagrees with atlas")
            start = scenario_index * len(region_ids)
            source_rows = ablation["rows"][start:start + len(region_ids)]
            valid = [row for row in source_rows
                     if row["distance2_drop_fraction"] is not None]
            top = max(valid, key=lambda row: row["distance2_drop_fraction"], default=None)
            summaries.append(M1BandExposureSummary(
                exposure, scenario_id, baseline["status"], baseline["distance"],
                baseline["usable_pixel_count"], atlas_row["saturated_pixel_count"],
                top["excluded_region_id"] if top is not None else None,
                top["distance2_drop_fraction"] if top is not None else None,
            ))
            for row in source_rows:
                rows.append(M1BandExposureRow(
                    exposure, scenario_id, row["excluded_region_id"], row["status"],
                    row["removed_pixel_count"], row["remaining_distance"],
                    row["distance2_drop_fraction"],
                ))
    stabilities = tuple(
        M1BandExposureStability(
            scenario_id=scenario_id,
            top_region_ids=tuple(
                row.top_region_id for row in summaries if row.scenario_id == scenario_id
            ),
            same_top_region_across_exposures=(
                len({row.top_region_id for row in summaries if row.scenario_id == scenario_id})
                == 1
                if all(row.top_region_id is not None for row in summaries
                       if row.scenario_id == scenario_id) else None
            ),
        )
        for scenario_id in scenario_ids
    )
    for item in inputs:
        if (
            file_sha256(item.ablation_manifest_path) != item.ablation_manifest_file_sha256
            or file_sha256(item.atlas_manifest_path) != item.atlas_manifest_file_sha256
        ):
            raise ValueError("M1 band exposure input changed during run")
    return M1BandExposureComparison(
        sweep_id, tuple(exposures), window_fwhm, scenario_ids, transition_ids,
        line_centers_m, source_files, tuple(inputs), tuple(summaries), tuple(rows), stabilities,
    )


def _render_comparison(comparison: M1BandExposureComparison, path: Path) -> None:
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    informative = [
        scenario_id for scenario_id in comparison.scenario_ids
        if any(row.top_region_id is not None for row in comparison.summaries
               if row.scenario_id == scenario_id)
    ]
    figure = Figure(figsize=(12.5, max(3.8, 3.2 * len(informative))), layout="constrained")
    FigureCanvasAgg(figure)
    if not informative:
        axes = figure.subplots()
        axes.text(0.5, 0.5, "No non-roundoff profiled contrasts", ha="center", va="center")
        axes.axis("off")
    else:
        panels = figure.subplots(len(informative), 1, squeeze=False)
        region_ids = (*comparison.transition_ids, "outside_line_windows")
        labels = [
            *(f"{center * 1e9:.2f}" for center in comparison.line_centers_m), "outside"
        ]
        valid_fractions = [
            row.distance2_drop_fraction for row in comparison.rows
            if row.distance2_drop_fraction is not None
        ]
        color_max = min(1.0, max(0.1, max(valid_fractions, default=0.0) * 1.1))
        for panel_index, scenario_id in enumerate(informative):
            axes = panels[panel_index, 0]
            matrix = np.full((len(comparison.exposures_s), len(region_ids)), np.nan)
            for exposure_index, exposure in enumerate(comparison.exposures_s):
                for region_index, region_id in enumerate(region_ids):
                    row = next(row for row in comparison.rows
                               if row.scenario_id == scenario_id and row.exposure_s == exposure
                               and row.excluded_region_id == region_id)
                    if row.distance2_drop_fraction is not None:
                        matrix[exposure_index, region_index] = row.distance2_drop_fraction
            image = axes.imshow(
                matrix, aspect="auto", cmap="viridis", vmin=0.0, vmax=color_max
            )
            axes.set_xticks(np.arange(len(region_ids)), labels, rotation=45, ha="right", fontsize=8)
            exposure_labels: list[str] = []
            for exposure in comparison.exposures_s:
                saturated = next(
                    summary.saturated_pixel_count for summary in comparison.summaries
                    if summary.scenario_id == scenario_id and summary.exposure_s == exposure
                )
                exposure_labels.append(f"{exposure:.3g} s (sat {saturated})")
            axes.set_yticks(np.arange(len(comparison.exposures_s)), exposure_labels)
            axes.set_title(scenario_id)
            axes.set_xlabel("Excluded nearest-line region center (nm)")
            figure.colorbar(image, ax=axes, label="Fractional drop in profiled distance²")
    figure.suptitle("M1 band-ablation exposure comparison — simulation assumptions only")
    figure.savefig(path, dpi=170)


def _canonical_json(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def write_m1_band_exposure_comparison(
    comparison: M1BandExposureComparison, directory: str | Path,
) -> WrittenM1BandExposureComparison:
    """Write a new source-bound JSON/PNG comparison without overwriting older runs."""

    for item in comparison.inputs:
        if (
            file_sha256(item.ablation_manifest_path) != item.ablation_manifest_file_sha256
            or file_sha256(item.atlas_manifest_path) != item.atlas_manifest_file_sha256
        ):
            raise ValueError("M1 band exposure input changed before write")
    destination = Path(directory).resolve()
    if destination.exists():
        raise FileExistsError(f"refusing to overwrite M1 band exposure comparison: {destination}")
    destination.mkdir(parents=True, exist_ok=False)
    figure_path = destination / "m1-band-exposures.png"
    manifest_path = destination / "m1-band-exposures.manifest.json"
    _render_comparison(comparison, figure_path)
    payload: dict[str, Any] = {
        "schema_version": "1.0.0",
        "validation_status": "simulation_assumptions_only",
        "comparison_semantics": "conditional_leave_one_region_out_each_exposure",
        "sweep_id": comparison.sweep_id,
        "exposures_s": comparison.exposures_s,
        "window_fwhm": comparison.window_fwhm,
        "scenario_ids": comparison.scenario_ids,
        "transition_ids": comparison.transition_ids,
        "line_centers_m": comparison.line_centers_m.tolist(),
        "source_files": [
            {"label": label, "sha256": digest} for label, digest in comparison.source_files
        ],
        "inputs": [
            {"ablation_manifest_path": str(item.ablation_manifest_path),
             "ablation_manifest_file_sha256": item.ablation_manifest_file_sha256,
             "atlas_manifest_path": str(item.atlas_manifest_path),
             "atlas_manifest_file_sha256": item.atlas_manifest_file_sha256}
            for item in comparison.inputs
        ],
        "summaries": [asdict(item) for item in comparison.summaries],
        "rows": [asdict(item) for item in comparison.rows],
        "stabilities": [asdict(item) for item in comparison.stabilities],
        "figure_file_sha256": file_sha256(figure_path),
    }
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical_json(payload)).hexdigest()
    manifest_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8", newline="\n",
    )
    return WrittenM1BandExposureComparison(destination, figure_path, manifest_path)


def validate_m1_band_exposure_comparison(
    directory: str | Path,
) -> ValidatedM1BandExposureComparison:
    """Check stored comparison integrity, dimensions and source-result correspondence."""

    root = Path(directory).resolve()
    manifest_path = root / "m1-band-exposures.manifest.json"
    payload: Any = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("schema_version") != "1.0.0":
        raise ValueError("M1 band exposure manifest schema is invalid")
    checksum = payload.pop("content_sha256", None)
    if checksum != "sha256:" + hashlib.sha256(_canonical_json(payload)).hexdigest():
        raise ValueError("M1 band exposure content hash mismatch")
    if (
        payload.get("validation_status") != "simulation_assumptions_only"
        or payload.get("comparison_semantics")
        != "conditional_leave_one_region_out_each_exposure"
    ):
        raise ValueError("M1 band exposure method metadata is invalid")
    if file_sha256(root / "m1-band-exposures.png") != payload.get("figure_file_sha256"):
        raise ValueError("M1 band exposure figure hash mismatch")
    exposures = payload.get("exposures_s")
    scenarios = payload.get("scenario_ids")
    transitions = payload.get("transition_ids")
    summaries = payload.get("summaries")
    rows = payload.get("rows")
    stabilities = payload.get("stabilities")
    inputs = payload.get("inputs")
    if (
        not isinstance(exposures, list) or len(exposures) < 2
        or not all(isinstance(value, (int, float)) and np.isfinite(value) and value > 0.0
                   for value in exposures)
        or any(right <= left for left, right in zip(exposures[:-1], exposures[1:], strict=True))
        or not isinstance(scenarios, list) or not scenarios
        or not isinstance(transitions, list) or not transitions
        or not isinstance(inputs, list) or len(inputs) != len(exposures)
        or not isinstance(summaries, list)
        or len(summaries) != len(exposures) * len(scenarios)
        or not isinstance(rows, list)
        or len(rows) != len(summaries) * (len(transitions) + 1)
        or not isinstance(stabilities, list) or len(stabilities) != len(scenarios)
    ):
        raise ValueError("M1 band exposure row topology is invalid")
    region_ids = [*transitions, "outside_line_windows"]
    for exposure_index, exposure in enumerate(exposures):
        for scenario_index, scenario_id in enumerate(scenarios):
            summary = summaries[exposure_index * len(scenarios) + scenario_index]
            if (
                not isinstance(summary, dict) or summary.get("exposure_s") != exposure
                or summary.get("scenario_id") != scenario_id
            ):
                raise ValueError("M1 band exposure summary order is invalid")
            offset = (exposure_index * len(scenarios) + scenario_index) * len(region_ids)
            for region_index, region_id in enumerate(region_ids):
                row = rows[offset + region_index]
                if (
                    not isinstance(row, dict) or row.get("exposure_s") != exposure
                    or row.get("scenario_id") != scenario_id
                    or row.get("excluded_region_id") != region_id
                ):
                    raise ValueError("M1 band exposure region order is invalid")
            valid = [row for row in rows[offset:offset + len(region_ids)]
                     if row["distance2_drop_fraction"] is not None]
            top = max(valid, key=lambda row: row["distance2_drop_fraction"], default=None)
            if (
                summary.get("top_region_id")
                != (top["excluded_region_id"] if top is not None else None)
                or summary.get("top_distance2_drop_fraction")
                != (top["distance2_drop_fraction"] if top is not None else None)
            ):
                raise ValueError("M1 band exposure top region does not match rows")
    for scenario_index, scenario_id in enumerate(scenarios):
        stability = stabilities[scenario_index]
        top_ids = tuple(summaries[index * len(scenarios) + scenario_index]["top_region_id"]
                        for index in range(len(exposures)))
        same = len(set(top_ids)) == 1 if all(top_ids) else None
        if (
            not isinstance(stability, dict) or stability.get("scenario_id") != scenario_id
            or stability.get("top_region_ids") != list(top_ids)
            or stability.get("same_top_region_across_exposures") != same
        ):
            raise ValueError("M1 band exposure stability does not match summaries")
    return ValidatedM1BandExposureComparison(
        exposure_count=len(exposures), scenario_count=len(scenarios), row_count=len(rows),
        manifest_file_sha256=file_sha256(manifest_path),
    )

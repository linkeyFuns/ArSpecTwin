"""Leave-one-neighborhood-out ablation of saved M1 brightness-profile contrasts."""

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
from arspectwin.simulate.m1_scenario_shape_atlas import (
    build_m1_scenario_shape_atlas,
    validate_m1_scenario_shape_atlas,
)

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]
IntArray = NDArray[np.int64]
ProfileStatus = Literal[
    "profiled", "saturation_limited", "no_remaining_pixels",
    "reference_zero_signal", "profile_failed",
]
RowStatus = ProfileStatus | Literal["unavailable"]
_ROUNDOFF_DISTANCE2 = 1e-16


@dataclass(frozen=True)
class ExcludedRegionProfile:
    status: ProfileStatus
    remaining_pixel_count: int
    scale: float | None
    distance: float | None


@dataclass(frozen=True)
class M1BandAblationBaseline:
    scenario_id: str
    status: RowStatus
    usable_pixel_count: int | None
    scale: float | None
    distance: float | None


@dataclass(frozen=True)
class M1BandAblationRow:
    scenario_id: str
    excluded_region_id: str
    status: RowStatus
    removed_pixel_count: int | None
    remaining_pixel_count: int | None
    remaining_scale: float | None
    remaining_distance: float | None
    distance2_drop_fraction: float | None


@dataclass(frozen=True)
class M1BandAblation:
    sweep_id: str
    exposure_s: float
    atlas_manifest_path: Path
    atlas_manifest_file_sha256: str
    source_files: tuple[tuple[str, Path, str], ...]
    scenario_ids: tuple[str, ...]
    transition_ids: tuple[str, ...]
    line_centers_m: FloatArray
    baselines: tuple[M1BandAblationBaseline, ...]
    rows: tuple[M1BandAblationRow, ...]


@dataclass(frozen=True)
class WrittenM1BandAblation:
    directory: Path
    figure_path: Path
    manifest_path: Path


@dataclass(frozen=True)
class ValidatedM1BandAblation:
    scenario_count: int
    row_count: int
    manifest_file_sha256: str


def _profile_after_exclusion(
    reference_signal_counts: FloatArray,
    alternative_signal_counts: FloatArray,
    difference_variance_counts2: FloatArray,
    reference_headroom_counts: FloatArray,
    usable_mask: BoolArray,
    line_region_index: IntArray,
    *,
    excluded_region: int,
) -> ExcludedRegionProfile:
    """Refit one brightness factor after removing a region; -2 removes no pixels."""

    reference = np.asarray(reference_signal_counts, dtype=np.float64)
    alternative = np.asarray(alternative_signal_counts, dtype=np.float64)
    variance = np.asarray(difference_variance_counts2, dtype=np.float64)
    headroom = np.asarray(reference_headroom_counts, dtype=np.float64)
    usable = np.asarray(usable_mask, dtype=np.bool_)
    region = np.asarray(line_region_index, dtype=np.int64)
    if (
        reference.ndim != 1
        or any(value.shape != reference.shape for value in (
            alternative, variance, headroom, usable, region
        ))
    ):
        raise ValueError("M1 band-ablation pixel inputs have inconsistent shapes")
    remaining = usable & (region != excluded_region)
    count = int(np.count_nonzero(remaining))
    if count == 0:
        return ExcludedRegionProfile("no_remaining_pixels", 0, None, None)
    try:
        scale, distance, limited = _profile_brightness_distance(
            reference[remaining], alternative[remaining], variance[remaining],
            headroom[remaining],
        )
    except ValueError as error:
        status: ProfileStatus = (
            "reference_zero_signal" if "zero reference signal" in str(error)
            else "profile_failed"
        )
        return ExcludedRegionProfile(status, count, None, None)
    return ExcludedRegionProfile(
        "saturation_limited" if limited else "profiled", count, scale, distance
    )


def build_m1_band_ablation(atlas_directory: str | Path) -> M1BandAblation:
    """Refit brightness after excluding each saved exclusive line neighborhood."""

    root = Path(atlas_directory).resolve()
    validate_m1_scenario_shape_atlas(root)
    manifest_path = root / "m1-scenario-shape.manifest.json"
    manifest: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
    source_files = tuple(
        (str(entry["label"]), Path(entry["path"]), str(entry["sha256"]))
        for entry in manifest["input_files"]
    )
    sources = {label: (path, digest) for label, path, digest in source_files}
    if set(sources) != {
        "noise_report", "scenario_manifest", "scenario_arrays", "instrument_config"
    } or len(source_files) != 4:
        raise ValueError("M1 band-ablation source topology is invalid")
    for label, path, digest in source_files:
        if file_sha256(path) != digest:
            raise ValueError(f"M1 band-ablation source changed: {label}")
    noise_path = sources["noise_report"][0]
    validate_m1_scenario_noise_exposure_report(noise_path)
    scenario_directory = sources["scenario_manifest"][0].parent
    instrument_path = sources["instrument_config"][0]
    atlas = build_m1_scenario_shape_atlas(
        noise_path, scenario_directory, instrument_path,
        exposure_s=float(manifest["exposure_s"]), window_fwhm=float(manifest["window_fwhm"]),
    )
    with np.load(root / "m1-scenario-shape.npz", allow_pickle=False) as saved:
        for field in (
            "pixel_centers_m", "line_centers_m", "line_region_index",
            "signed_standardized_residual", "squared_contribution", "usable_mask",
            "saturated_mask",
        ):
            if not np.array_equal(saved[field], getattr(atlas, field), equal_nan=True):
                raise ValueError(f"M1 band-ablation atlas differs from its sources: {field}")
    if atlas.scenario_ids != tuple(manifest["scenario_ids"]):
        raise ValueError("M1 band-ablation atlas scenario identities differ from sources")
    with np.load(sources["scenario_arrays"][0], allow_pickle=False) as arrays:
        expected_base = np.asarray(arrays["expected_linear_counts"], dtype=np.float64)
    instrument = load_general_spectrometer_config(instrument_path)
    model = instrument.model
    noise: dict[str, Any] = json.loads(noise_path.read_text(encoding="utf-8"))
    exposure_s = atlas.exposure_s
    exposure_index = noise["exposures_s"].index(exposure_s)
    count = len(atlas.scenario_ids)
    selected = noise["rows"][exposure_index * count:(exposure_index + 1) * count]
    with np.errstate(over="ignore", invalid="ignore"):
        expected = expected_base * (exposure_s / model.exposure_s)
    reference = expected[0]
    dark_counts = model.dark_rate_counts_s * exposure_s
    headroom = np.full(reference.shape, model.full_well_counts - dark_counts)
    region_numbers = (*range(len(atlas.transition_ids)), -1)
    region_ids = (*atlas.transition_ids, "outside_line_windows")
    baselines: list[M1BandAblationBaseline] = []
    rows: list[M1BandAblationRow] = []
    for index, scenario_id in enumerate(atlas.scenario_ids):
        atlas_row = atlas.rows[index]
        if atlas_row.status == "unavailable":
            baselines.append(M1BandAblationBaseline(scenario_id, "unavailable", None, None, None))
            rows.extend(M1BandAblationRow(
                scenario_id, region_id, "unavailable", None, None, None, None, None
            ) for region_id in region_ids)
            continue
        alternative = expected[index]
        variance = (
            detector_count_standard_deviation_counts(reference, model) ** 2
            + detector_count_standard_deviation_counts(alternative, model) ** 2
        )
        reference_signal = np.maximum(reference - dark_counts, 0.0)
        alternative_signal = np.maximum(alternative - dark_counts, 0.0)
        usable = atlas.usable_mask[index]
        baseline = _profile_after_exclusion(
            reference_signal, alternative_signal, variance, headroom, usable,
            atlas.line_region_index, excluded_region=-2,
        )
        source_row = selected[index]
        if (
            baseline.status != source_row["brightness_profile_status"]
            or baseline.scale is None or baseline.distance is None
            or not np.isclose(
                baseline.scale, source_row["profiled_brightness_scale"],
                rtol=1e-10, atol=1e-10,
            )
            or not np.isclose(
                baseline.distance, source_row["profiled_aggregate_standardized_distance"],
                rtol=1e-10, atol=1e-10,
            )
        ):
            raise ValueError("M1 band-ablation baseline does not reproduce source profile")
        baselines.append(M1BandAblationBaseline(
            scenario_id, baseline.status, baseline.remaining_pixel_count,
            baseline.scale, baseline.distance,
        ))
        for region_number, region_id in zip(region_numbers, region_ids, strict=True):
            removed = int(np.count_nonzero(usable & (atlas.line_region_index == region_number)))
            result = _profile_after_exclusion(
                reference_signal, alternative_signal, variance, headroom, usable,
                atlas.line_region_index, excluded_region=region_number,
            )
            if result.distance is not None and result.distance > baseline.distance + 1e-8:
                raise ValueError("M1 band-ablation refit increased distance after exclusion")
            fraction = (
                (baseline.distance**2 - result.distance**2) / baseline.distance**2
                if result.distance is not None
                and baseline.distance**2 > _ROUNDOFF_DISTANCE2 else None
            )
            rows.append(M1BandAblationRow(
                scenario_id, region_id, result.status, removed,
                result.remaining_pixel_count, result.scale, result.distance, fraction,
            ))
    for _, path, digest in source_files:
        if file_sha256(path) != digest:
            raise ValueError("M1 band-ablation source changed during run")
    return M1BandAblation(
        sweep_id=atlas.sweep_id, exposure_s=exposure_s,
        atlas_manifest_path=manifest_path,
        atlas_manifest_file_sha256=file_sha256(manifest_path),
        source_files=source_files,
        scenario_ids=atlas.scenario_ids, transition_ids=atlas.transition_ids,
        line_centers_m=atlas.line_centers_m, baselines=tuple(baselines), rows=tuple(rows),
    )


def _render_ablation(ablation: M1BandAblation, path: Path) -> None:
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    figure = Figure(figsize=(12.5, 5.5), layout="constrained")
    FigureCanvasAgg(figure)
    axes = figure.subplots()
    region_ids = (*ablation.transition_ids, "outside_line_windows")
    labels = [*(f"{center * 1e9:.2f}" for center in ablation.line_centers_m), "outside"]
    plotted = [baseline for baseline in ablation.baselines
               if baseline.distance is not None
               and baseline.distance**2 > _ROUNDOFF_DISTANCE2]
    positions = np.arange(len(region_ids))
    width = 0.8 / max(1, len(plotted))
    for index, baseline in enumerate(plotted):
        fractions = [
            next(row.distance2_drop_fraction for row in ablation.rows
                 if row.scenario_id == baseline.scenario_id
                 and row.excluded_region_id == region_id)
            for region_id in region_ids
        ]
        plotted_fractions = [
            float(value) if value is not None else float("nan") for value in fractions
        ]
        axes.bar(positions - 0.4 + (index + 0.5) * width, plotted_fractions,
                 width=width, label=baseline.scenario_id)
    axes.set_xticks(positions, labels, rotation=45, ha="right", fontsize=8)
    axes.set_ylabel("Fractional drop in profiled distance²")
    axes.set_xlabel("Excluded nearest-line region center (nm)")
    valid_fractions = [
        row.distance2_drop_fraction for row in ablation.rows
        if row.distance2_drop_fraction is not None
    ]
    axes.set_ylim(0.0, min(1.05, max(0.1, max(valid_fractions, default=0.0) * 1.15)))
    axes.set_title(
        f"M1 leave-one-region-out at {ablation.exposure_s:.3g} s — simulation assumptions only"
    )
    axes.grid(True, axis="y", alpha=0.2)
    if plotted:
        axes.legend(fontsize=8)
    figure.savefig(path, dpi=170)


def _canonical_json(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def write_m1_band_ablation(
    ablation: M1BandAblation, directory: str | Path
) -> WrittenM1BandAblation:
    """Save a non-overwriting, source-bound JSON/PNG ablation report."""

    if file_sha256(ablation.atlas_manifest_path) != ablation.atlas_manifest_file_sha256:
        raise ValueError("M1 band-ablation atlas changed before write")
    for label, path, digest in ablation.source_files:
        if file_sha256(path) != digest:
            raise ValueError(f"M1 band-ablation source changed before write: {label}")
    destination = Path(directory).resolve()
    if destination.exists():
        raise FileExistsError(f"refusing to overwrite M1 band ablation: {destination}")
    destination.mkdir(parents=True, exist_ok=False)
    figure_path = destination / "m1-band-ablation.png"
    manifest_path = destination / "m1-band-ablation.manifest.json"
    _render_ablation(ablation, figure_path)
    payload: dict[str, Any] = {
        "schema_version": "1.0.0",
        "validation_status": "simulation_assumptions_only",
        "method": "leave_one_exclusive_region_out_refit_nonnegative_brightness_fixed_variance",
        "roundoff_distance2_floor": _ROUNDOFF_DISTANCE2,
        "sweep_id": ablation.sweep_id,
        "exposure_s": ablation.exposure_s,
        "atlas_manifest_path": str(ablation.atlas_manifest_path),
        "atlas_manifest_file_sha256": ablation.atlas_manifest_file_sha256,
        "source_files": [
            {"label": label, "path": str(path), "sha256": digest}
            for label, path, digest in ablation.source_files
        ],
        "scenario_ids": ablation.scenario_ids,
        "transition_ids": ablation.transition_ids,
        "line_centers_m": ablation.line_centers_m.tolist(),
        "baselines": [asdict(row) for row in ablation.baselines],
        "rows": [asdict(row) for row in ablation.rows],
        "figure_file_sha256": file_sha256(figure_path),
    }
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical_json(payload)).hexdigest()
    manifest_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8", newline="\n",
    )
    return WrittenM1BandAblation(destination, figure_path, manifest_path)


def validate_m1_band_ablation(directory: str | Path) -> ValidatedM1BandAblation:
    """Check manifest/figure integrity and the complete region-by-scenario topology."""

    root = Path(directory).resolve()
    manifest_path = root / "m1-band-ablation.manifest.json"
    figure_path = root / "m1-band-ablation.png"
    payload: Any = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("schema_version") != "1.0.0":
        raise ValueError("M1 band-ablation manifest schema is invalid")
    checksum = payload.pop("content_sha256", None)
    if checksum != "sha256:" + hashlib.sha256(_canonical_json(payload)).hexdigest():
        raise ValueError("M1 band-ablation content hash mismatch")
    if (
        payload.get("validation_status") != "simulation_assumptions_only"
        or payload.get("method")
        != "leave_one_exclusive_region_out_refit_nonnegative_brightness_fixed_variance"
        or payload.get("roundoff_distance2_floor") != _ROUNDOFF_DISTANCE2
    ):
        raise ValueError("M1 band-ablation method metadata is invalid")
    if file_sha256(figure_path) != payload.get("figure_file_sha256"):
        raise ValueError("M1 band-ablation figure hash mismatch")
    scenarios = payload.get("scenario_ids")
    transitions = payload.get("transition_ids")
    baselines = payload.get("baselines")
    rows = payload.get("rows")
    if (
        not isinstance(scenarios, list) or not scenarios
        or not isinstance(transitions, list) or not transitions
        or not isinstance(baselines, list) or len(baselines) != len(scenarios)
        or not isinstance(rows, list)
        or len(rows) != len(scenarios) * (len(transitions) + 1)
        or not isinstance(payload.get("line_centers_m"), list)
        or len(payload["line_centers_m"]) != len(transitions)
    ):
        raise ValueError("M1 band-ablation row topology is invalid")
    region_ids = [*transitions, "outside_line_windows"]
    for index, scenario_id in enumerate(scenarios):
        baseline = baselines[index]
        if not isinstance(baseline, dict) or baseline.get("scenario_id") != scenario_id:
            raise ValueError("M1 band-ablation baseline order is invalid")
        if baseline.get("status") == "unavailable":
            if any(baseline.get(key) is not None for key in (
                "usable_pixel_count", "scale", "distance"
            )):
                raise ValueError("M1 band-ablation unavailable baseline has values")
        elif (
            baseline.get("status") not in {"profiled", "saturation_limited"}
            or not isinstance(baseline.get("usable_pixel_count"), int)
            or baseline["usable_pixel_count"] <= 0
            or not isinstance(baseline.get("scale"), (int, float))
            or not np.isfinite(baseline["scale"]) or baseline["scale"] < 0.0
            or not isinstance(baseline.get("distance"), (int, float))
            or not np.isfinite(baseline["distance"]) or baseline["distance"] < 0.0
        ):
            raise ValueError("M1 band-ablation baseline values are invalid")
        removed_total = 0
        for region_index, region_id in enumerate(region_ids):
            row = rows[index * len(region_ids) + region_index]
            if (
                not isinstance(row, dict) or row.get("scenario_id") != scenario_id
                or row.get("excluded_region_id") != region_id
            ):
                raise ValueError("M1 band-ablation region order is invalid")
            if baseline.get("status") == "unavailable":
                if row.get("status") != "unavailable" or any(
                    row.get(key) is not None for key in (
                        "removed_pixel_count", "remaining_pixel_count", "remaining_scale",
                        "remaining_distance", "distance2_drop_fraction",
                    )
                ):
                    raise ValueError("M1 band-ablation unavailable row has values")
                continue
            removed = row.get("removed_pixel_count")
            remaining = row.get("remaining_pixel_count")
            distance = row.get("remaining_distance")
            if (
                not isinstance(removed, int) or removed < 0
                or not isinstance(remaining, int) or remaining < 0
                or removed + remaining != baseline.get("usable_pixel_count")
                or row.get("status") not in {
                    "profiled", "saturation_limited", "no_remaining_pixels",
                    "reference_zero_signal", "profile_failed",
                }
                or (row["status"] in {"profiled", "saturation_limited"})
                != isinstance(distance, (int, float))
            ):
                raise ValueError("M1 band-ablation row values are inconsistent")
            removed_total += removed
            if row["status"] in {"profiled", "saturation_limited"}:
                scale = row.get("remaining_scale")
                if (
                    not isinstance(scale, (int, float))
                    or not isinstance(distance, (int, float))
                ):
                    raise ValueError("M1 band-ablation refit values are invalid")
                distance_value = float(distance)
                baseline_distance = float(baseline["distance"])
                if (
                    not np.isfinite(scale) or scale < 0.0
                    or not np.isfinite(distance_value) or distance_value < 0.0
                    or distance_value > baseline_distance + 1e-8
                ):
                    raise ValueError("M1 band-ablation refit values are invalid")
                expected_fraction = (
                    (baseline_distance**2 - distance_value**2) / baseline_distance**2
                    if baseline_distance**2 > _ROUNDOFF_DISTANCE2 else None
                )
                recorded_fraction = row.get("distance2_drop_fraction")
                if (
                    (expected_fraction is None and recorded_fraction is not None)
                    or (expected_fraction is not None and (
                        not isinstance(recorded_fraction, (int, float))
                        or not np.isclose(
                            recorded_fraction, expected_fraction, rtol=1e-10, atol=1e-10
                        )
                    ))
                ):
                    raise ValueError("M1 band-ablation fraction does not match distances")
            elif any(row.get(key) is not None for key in (
                "remaining_scale", "remaining_distance", "distance2_drop_fraction"
            )):
                raise ValueError("M1 band-ablation failed refit has values")
        if baseline["status"] != "unavailable" and removed_total != baseline["usable_pixel_count"]:
            raise ValueError("M1 band-ablation regions do not partition usable pixels")
    return ValidatedM1BandAblation(
        scenario_count=len(scenarios), row_count=len(rows),
        manifest_file_sha256=file_sha256(manifest_path),
    )

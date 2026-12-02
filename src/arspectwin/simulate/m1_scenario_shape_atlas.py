"""Pixel and line-neighborhood atlas of M1 free-brightness residuals."""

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
    validate_m1_scenario_noise_exposure_report,
)
from arspectwin.simulate.m1_scenario_sweep import validate_m1_scenario_sweep_artifact

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]
IntArray = NDArray[np.int64]
AtlasStatus = Literal["profiled", "saturation_limited", "unavailable"]


@dataclass(frozen=True)
class M1ShapeAtlasRow:
    scenario_id: str
    status: AtlasStatus
    reason_code: str
    usable_pixel_count: int | None
    saturated_pixel_count: int | None
    squared_distance: float | None
    leading_region_id: str | None


@dataclass(frozen=True)
class M1ShapeRegionRow:
    scenario_id: str
    region_id: str
    center_wavelength_m: float | None
    usable_pixel_count: int | None
    squared_contribution: float | None
    fraction_of_scenario_distance2: float | None


@dataclass(frozen=True)
class M1ScenarioShapeAtlas:
    sweep_id: str
    exposure_s: float
    window_fwhm: float
    plot_wavelength_min_nm: float
    plot_wavelength_max_nm: float
    input_files: tuple[tuple[str, Path, str], ...]
    scenario_ids: tuple[str, ...]
    transition_ids: tuple[str, ...]
    pixel_centers_m: FloatArray
    line_centers_m: FloatArray
    line_region_index: IntArray
    signed_standardized_residual: FloatArray
    squared_contribution: FloatArray
    usable_mask: BoolArray
    saturated_mask: BoolArray
    rows: tuple[M1ShapeAtlasRow, ...]
    region_rows: tuple[M1ShapeRegionRow, ...]


@dataclass(frozen=True)
class WrittenM1ScenarioShapeAtlas:
    directory: Path
    arrays_path: Path
    figure_path: Path
    manifest_path: Path


@dataclass(frozen=True)
class ValidatedM1ScenarioShapeAtlas:
    scenario_count: int
    profiled_count: int
    manifest_file_sha256: str


def _assign_line_regions(
    pixel_centers_m: FloatArray,
    line_centers_m: FloatArray,
    line_fwhm_m: FloatArray,
    *,
    window_fwhm: float,
) -> IntArray:
    """Assign each pixel to at most one nearby line-center window, else -1."""

    pixel = np.asarray(pixel_centers_m, dtype=np.float64)
    center = np.asarray(line_centers_m, dtype=np.float64)
    fwhm = np.asarray(line_fwhm_m, dtype=np.float64)
    if (
        pixel.ndim != 1 or center.ndim != 1 or center.size == 0
        or fwhm.shape != center.shape or not np.all(np.isfinite(pixel))
        or not np.all(np.isfinite(center)) or not np.all(np.isfinite(fwhm))
        or np.any(fwhm <= 0.0) or not np.isfinite(window_fwhm) or window_fwhm <= 0.0
    ):
        raise ValueError("invalid M1 line-neighborhood partition")
    separation = np.abs(pixel[:, np.newaxis] - center[np.newaxis, :])
    nearest = np.argmin(separation, axis=1)
    in_window = separation[np.arange(pixel.size), nearest] <= window_fwhm * fwhm[nearest]
    return np.asarray(np.where(in_window, nearest, -1), dtype=np.int64)


def build_m1_scenario_shape_atlas(
    noise_report_path: str | Path,
    scenario_directory: str | Path,
    instrument_config_path: str | Path,
    *,
    exposure_s: float,
    window_fwhm: float = 3.0,
) -> M1ScenarioShapeAtlas:
    """Localize an existing fixed-weight brightness-profile distance without refitting."""

    if not np.isfinite(exposure_s) or exposure_s <= 0.0:
        raise ValueError("M1 shape-atlas exposure must be positive and finite")
    if not np.isfinite(window_fwhm) or window_fwhm <= 0.0:
        raise ValueError("M1 shape-atlas window_fwhm must be positive and finite")
    noise_path = Path(noise_report_path).resolve()
    validated_noise = validate_m1_scenario_noise_exposure_report(noise_path)
    noise: dict[str, Any] = json.loads(noise_path.read_text(encoding="utf-8"))
    if noise["schema_version"] != "1.1.0":
        raise ValueError("M1 shape atlas requires a brightness-profile report (schema 1.1.0)")
    try:
        exposure_index = noise["exposures_s"].index(exposure_s)
    except ValueError as error:
        raise ValueError("M1 shape-atlas exposure is absent from noise report") from error
    directory = Path(scenario_directory).resolve()
    validated_scenarios = validate_m1_scenario_sweep_artifact(directory)
    manifest_path = directory / "m1-scenarios.manifest.json"
    arrays_path = directory / "m1-scenarios.npz"
    instrument = load_general_spectrometer_config(instrument_config_path)
    if (
        file_sha256(manifest_path) != noise["scenario_manifest_file_sha256"]
        or file_sha256(arrays_path) != noise["scenario_arrays_file_sha256"]
        or instrument.file_hash != noise["instrument_config_file_sha256"]
    ):
        raise ValueError("M1 shape-atlas inputs do not match noise report")
    if validated_scenarios.sweep_id != noise["sweep_id"]:
        raise ValueError("M1 shape-atlas scenario sweep ID does not match noise report")
    manifest: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
    with np.load(arrays_path, allow_pickle=False) as arrays:
        pixel = np.asarray(arrays["pixel_centers_m"], dtype=np.float64)
        line = np.asarray(arrays["line_centers_m"], dtype=np.float64)
        expected_base = np.asarray(arrays["expected_linear_counts"], dtype=np.float64)
    model = instrument.model
    if not np.array_equal(pixel, model.pixel_centers_m):
        raise ValueError("M1 shape-atlas pixels do not match instrument")
    transition_ids = tuple(str(value) for value in manifest["transition_ids"])
    scenario_ids = tuple(str(row["scenario_id"]) for row in manifest["scenario_rows"])
    if len(noise["rows"]) != len(noise["exposures_s"]) * len(scenario_ids):
        raise ValueError("M1 shape-atlas noise rows are incomplete")
    selected = noise["rows"][
        exposure_index * len(scenario_ids):(exposure_index + 1) * len(scenario_ids)
    ]
    if [row["scenario_id"] for row in selected] != list(scenario_ids):
        raise ValueError("M1 shape-atlas scenario order does not match noise report")
    line_fwhm = np.interp(line, model.ilsf_wavelength_m, model.ilsf_fwhm_m)
    region_index = _assign_line_regions(pixel, line, line_fwhm, window_fwhm=window_fwhm)
    count = len(scenario_ids)
    shape = (count, pixel.size)
    residual = np.full(shape, np.nan)
    squared = np.full(shape, np.nan)
    usable_masks = np.zeros(shape, dtype=np.bool_)
    saturated_masks = np.zeros(shape, dtype=np.bool_)
    rows: list[M1ShapeAtlasRow] = []
    region_rows: list[M1ShapeRegionRow] = []
    bad = np.zeros(pixel.size, dtype=np.bool_)
    if model.bad_pixel_indices:
        bad[np.asarray(model.bad_pixel_indices, dtype=np.int64)] = True
    with np.errstate(over="ignore", invalid="ignore"):
        expected = expected_base * (exposure_s / model.exposure_s)
    reference = expected[0]
    for index, (scenario_id, source_row) in enumerate(zip(scenario_ids, selected, strict=True)):
        profile_status = source_row["brightness_profile_status"]
        if profile_status not in {"profiled", "saturation_limited"}:
            rows.append(M1ShapeAtlasRow(
                scenario_id=scenario_id, status="unavailable",
                reason_code=str(profile_status), usable_pixel_count=None,
                saturated_pixel_count=None, squared_distance=None, leading_region_id=None,
            ))
            for region_id, center_m in (
                *((transition_id, float(wavelength)) for transition_id, wavelength
                  in zip(transition_ids, line, strict=True)),
                ("outside_line_windows", None),
            ):
                region_rows.append(M1ShapeRegionRow(
                    scenario_id, region_id, center_m, None, None, None
                ))
            continue
        alternative = expected[index]
        if not np.all(np.isfinite(reference)) or not np.all(np.isfinite(alternative)):
            raise ValueError("M1 shape-atlas profiled row has nonfinite expected counts")
        saturation = (reference >= model.full_well_counts) | (
            alternative >= model.full_well_counts
        )
        usable = ~saturation & ~bad
        if (
            int(np.count_nonzero(usable)) != source_row["usable_pixel_count"]
            or int(np.count_nonzero(saturation & ~bad))
            != source_row["excluded_saturated_pixel_count"]
        ):
            raise ValueError("M1 shape-atlas usable/saturated mask differs from noise report")
        standard_deviation = np.hypot(
            detector_count_standard_deviation_counts(reference, model),
            detector_count_standard_deviation_counts(alternative, model),
        )
        dark_counts = model.dark_rate_counts_s * exposure_s
        scale = float(source_row["profiled_brightness_scale"])
        with np.errstate(over="ignore", divide="ignore", invalid="ignore"):
            signed = (
                (alternative[usable] - dark_counts)
                - scale * (reference[usable] - dark_counts)
            ) / standard_deviation[usable]
        if not np.all(np.isfinite(signed)):
            raise ValueError("M1 shape-atlas profiled residual is nonfinite")
        distance2 = float(np.sum(signed**2))
        stored_distance = float(source_row["profiled_aggregate_standardized_distance"])
        if not np.isclose(distance2, stored_distance**2, rtol=1e-10, atol=1e-10):
            raise ValueError("M1 shape-atlas residual does not reproduce profiled distance")
        residual[index, usable] = signed
        squared[index, usable] = signed**2
        usable_masks[index] = usable
        saturated_masks[index] = saturation
        region_values: list[tuple[str, float | None, int, float]] = []
        for region_id, center_m, region_number in (
            *((transition_id, float(wavelength), line_index)
              for line_index, (transition_id, wavelength)
              in enumerate(zip(transition_ids, line, strict=True))),
            ("outside_line_windows", None, -1),
        ):
            members = usable & (region_index == region_number)
            contribution = float(np.sum(squared[index, members]))
            region_values.append((
                region_id, center_m, int(np.count_nonzero(members)), contribution
            ))
            region_rows.append(M1ShapeRegionRow(
                scenario_id=scenario_id,
                region_id=region_id,
                center_wavelength_m=center_m,
                usable_pixel_count=int(np.count_nonzero(members)),
                squared_contribution=contribution,
                fraction_of_scenario_distance2=(
                    contribution / distance2 if distance2 > 0.0 else 0.0
                ),
            ))
        if not np.isclose(
            sum(value[3] for value in region_values), distance2, rtol=1e-12, atol=1e-10
        ):
            raise ValueError("M1 shape-atlas line-region partition does not conserve distance")
        leading = max(region_values, key=lambda item: item[3])[0] if distance2 > 0.0 else None
        rows.append(M1ShapeAtlasRow(
            scenario_id=scenario_id, status=profile_status,
            reason_code=profile_status, usable_pixel_count=int(np.count_nonzero(usable)),
            saturated_pixel_count=int(np.count_nonzero(saturation & ~bad)),
            squared_distance=distance2, leading_region_id=leading,
        ))
    input_files = (
        ("noise_report", noise_path, validated_noise.file_sha256),
        ("scenario_manifest", manifest_path, file_sha256(manifest_path)),
        ("scenario_arrays", arrays_path, file_sha256(arrays_path)),
        ("instrument_config", instrument.path, instrument.file_hash),
    )
    for label, path, expected_hash in input_files:
        if file_sha256(path) != expected_hash:
            raise ValueError(f"M1 shape-atlas input changed during run: {label}")
    return M1ScenarioShapeAtlas(
        sweep_id=validated_scenarios.sweep_id, exposure_s=exposure_s,
        window_fwhm=window_fwhm,
        plot_wavelength_min_nm=float(manifest["plot_wavelength_min_nm"]),
        plot_wavelength_max_nm=float(manifest["plot_wavelength_max_nm"]),
        input_files=input_files,
        scenario_ids=scenario_ids, transition_ids=transition_ids,
        pixel_centers_m=pixel, line_centers_m=line, line_region_index=region_index,
        signed_standardized_residual=residual, squared_contribution=squared,
        usable_mask=usable_masks, saturated_mask=saturated_masks,
        rows=tuple(rows), region_rows=tuple(region_rows),
    )


def _render_shape_atlas(atlas: M1ScenarioShapeAtlas, path: Path) -> None:
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    figure = Figure(figsize=(12.5, 8.0), layout="constrained")
    FigureCanvasAgg(figure)
    upper, lower = figure.subplots(2, 1)
    wavelength_nm = atlas.pixel_centers_m * 1e9
    for index, row in enumerate(atlas.rows):
        if row.status == "unavailable" or row.squared_distance is None:
            continue
        if row.squared_distance > 1e-16:
            upper.plot(
                wavelength_nm, atlas.signed_standardized_residual[index],
                linewidth=1.1, label=row.scenario_id,
            )
        saturated = atlas.saturated_mask[index]
        if np.any(saturated):
            upper.plot(wavelength_nm[saturated], np.zeros(int(np.count_nonzero(saturated))),
                       "x", color="black", markersize=4)
    for center in atlas.line_centers_m:
        upper.axvline(center * 1e9, linewidth=0.5, alpha=0.2, color="gray")
    upper.axhline(0.0, linewidth=0.7, color="black", alpha=0.5)
    upper.set_xlim(atlas.plot_wavelength_min_nm, atlas.plot_wavelength_max_nm)
    upper.set_xlabel("Wavelength (nm)")
    upper.set_ylabel("Profiled signed residual / count std")
    upper.set_title(
        f"M1 shape residuals at {atlas.exposure_s:.3g} s — simulation assumptions only"
    )
    upper.grid(True, alpha=0.2)
    if upper.lines:
        handles, labels = upper.get_legend_handles_labels()
        if labels:
            upper.legend(handles, labels, fontsize=8)
    region_ids = (*atlas.transition_ids, "outside_line_windows")
    positions = np.arange(len(region_ids), dtype=np.float64)
    relevant = [row for row in atlas.rows if row.squared_distance is not None
                and row.squared_distance > 1e-16]
    width = 0.8 / max(1, len(relevant))
    for position, row in enumerate(relevant):
        fractions = [
            next(region.fraction_of_scenario_distance2 for region in atlas.region_rows
                 if region.scenario_id == row.scenario_id and region.region_id == region_id)
            for region_id in region_ids
        ]
        lower.bar(
            positions - 0.4 + (position + 0.5) * width, fractions, width=width,
            label=row.scenario_id,
        )
    lower.set_xticks(positions)
    lower.set_xticklabels(
        [*(f"{center * 1e9:.2f}" for center in atlas.line_centers_m), "outside"],
        rotation=45, ha="right", fontsize=8,
    )
    lower.set_xlabel("Nearest selected line center (nm); outside = beyond windows")
    lower.set_ylabel("Fraction of profiled distance²")
    lower.set_ylim(0.0, 1.05)
    lower.grid(True, axis="y", alpha=0.2)
    if relevant:
        lower.legend(fontsize=8)
    figure.savefig(path, dpi=170)


def _canonical_json(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def write_m1_scenario_shape_atlas(
    atlas: M1ScenarioShapeAtlas, directory: str | Path
) -> WrittenM1ScenarioShapeAtlas:
    """Persist a new figure, pixel arrays and additive line-region summary."""

    for label, path, expected_hash in atlas.input_files:
        if file_sha256(path) != expected_hash:
            raise ValueError(f"M1 shape-atlas input changed before write: {label}")
    destination = Path(directory).resolve()
    if destination.exists():
        raise FileExistsError(f"refusing to overwrite M1 shape atlas: {destination}")
    destination.mkdir(parents=True, exist_ok=False)
    arrays_path = destination / "m1-scenario-shape.npz"
    figure_path = destination / "m1-scenario-shape.png"
    manifest_path = destination / "m1-scenario-shape.manifest.json"
    np.savez_compressed(
        arrays_path,
        pixel_centers_m=atlas.pixel_centers_m,
        line_centers_m=atlas.line_centers_m,
        line_region_index=atlas.line_region_index,
        signed_standardized_residual=atlas.signed_standardized_residual,
        squared_contribution=atlas.squared_contribution,
        usable_mask=atlas.usable_mask,
        saturated_mask=atlas.saturated_mask,
    )
    _render_shape_atlas(atlas, figure_path)
    payload: dict[str, Any] = {
        "schema_version": "1.0.0",
        "validation_status": "simulation_assumptions_only",
        "sweep_id": atlas.sweep_id,
        "exposure_s": atlas.exposure_s,
        "window_fwhm": atlas.window_fwhm,
        "plot_wavelength_min_nm": atlas.plot_wavelength_min_nm,
        "plot_wavelength_max_nm": atlas.plot_wavelength_max_nm,
        "region_policy": f"nearest_line_center_within_{atlas.window_fwhm:g}_ilsf_fwhm",
        "region_interpretation": "exclusive_nearest_center_not_unique_line_physics",
        "input_files": [
            {"label": label, "path": str(path), "sha256": digest}
            for label, path, digest in atlas.input_files
        ],
        "scenario_ids": atlas.scenario_ids,
        "transition_ids": atlas.transition_ids,
        "rows": [asdict(row) for row in atlas.rows],
        "region_rows": [asdict(row) for row in atlas.region_rows],
        "arrays_file_sha256": file_sha256(arrays_path),
        "figure_file_sha256": file_sha256(figure_path),
    }
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical_json(payload)).hexdigest()
    manifest_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8", newline="\n",
    )
    return WrittenM1ScenarioShapeAtlas(destination, arrays_path, figure_path, manifest_path)


def validate_m1_scenario_shape_atlas(directory: str | Path) -> ValidatedM1ScenarioShapeAtlas:
    """Check the stored atlas identity, array masks and additive squared contributions."""

    root = Path(directory).resolve()
    manifest_path = root / "m1-scenario-shape.manifest.json"
    arrays_path = root / "m1-scenario-shape.npz"
    figure_path = root / "m1-scenario-shape.png"
    payload: Any = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("schema_version") != "1.0.0":
        raise ValueError("M1 shape-atlas manifest schema is invalid")
    checksum = payload.pop("content_sha256", None)
    if checksum != "sha256:" + hashlib.sha256(_canonical_json(payload)).hexdigest():
        raise ValueError("M1 shape-atlas content hash mismatch")
    if payload.get("validation_status") != "simulation_assumptions_only":
        raise ValueError("M1 shape-atlas status cannot imply experimental validation")
    if file_sha256(arrays_path) != payload.get("arrays_file_sha256"):
        raise ValueError("M1 shape-atlas arrays hash mismatch")
    if file_sha256(figure_path) != payload.get("figure_file_sha256"):
        raise ValueError("M1 shape-atlas figure hash mismatch")
    scenario_ids = payload.get("scenario_ids")
    transition_ids = payload.get("transition_ids")
    rows = payload.get("rows")
    regions = payload.get("region_rows")
    if (
        not isinstance(scenario_ids, list) or not scenario_ids
        or not isinstance(transition_ids, list) or not transition_ids
        or not isinstance(rows, list) or len(rows) != len(scenario_ids)
        or not isinstance(regions, list)
        or len(regions) != len(scenario_ids) * (len(transition_ids) + 1)
    ):
        raise ValueError("M1 shape-atlas row topology is invalid")
    with np.load(arrays_path, allow_pickle=False) as arrays:
        if set(arrays.files) != {
            "pixel_centers_m", "line_centers_m", "line_region_index",
            "signed_standardized_residual", "squared_contribution",
            "usable_mask", "saturated_mask",
        }:
            raise ValueError("M1 shape-atlas array fields are invalid")
        pixel = arrays["pixel_centers_m"]
        line = arrays["line_centers_m"]
        region_index = arrays["line_region_index"]
        residual = arrays["signed_standardized_residual"]
        squared = arrays["squared_contribution"]
        usable = arrays["usable_mask"]
        saturated = arrays["saturated_mask"]
        shape = (len(scenario_ids), pixel.size)
        if (
            pixel.ndim != 1 or pixel.size < 2 or line.shape != (len(transition_ids),)
            or region_index.shape != (pixel.size,) or residual.shape != shape
            or squared.shape != shape or usable.shape != shape or saturated.shape != shape
            or usable.dtype != np.dtype("bool") or saturated.dtype != np.dtype("bool")
            or np.any(region_index < -1) or np.any(region_index >= len(transition_ids))
            or not np.all(np.isfinite(pixel)) or np.any(np.diff(pixel) <= 0.0)
        ):
            raise ValueError("M1 shape-atlas array shapes or coordinates are invalid")
        for index, row in enumerate(rows):
            if not isinstance(row, dict) or row.get("scenario_id") != scenario_ids[index]:
                raise ValueError("M1 shape-atlas scenario row order is invalid")
            scenario_regions = regions[
                index * (len(transition_ids) + 1):(index + 1) * (len(transition_ids) + 1)
            ]
            if row.get("status") == "unavailable":
                if (
                    np.any(usable[index]) or not np.isnan(residual[index]).all()
                    or not np.isnan(squared[index]).all()
                    or any(not isinstance(region, dict)
                           or region.get("squared_contribution") is not None
                           for region in scenario_regions)
                ):
                    raise ValueError("unavailable M1 shape-atlas row has residual data")
                continue
            if row.get("status") not in {"profiled", "saturation_limited"}:
                raise ValueError("M1 shape-atlas row status is invalid")
            if (
                np.any(usable[index] & saturated[index])
                or not np.all(np.isfinite(residual[index, usable[index]]))
                or not np.allclose(squared[index, usable[index]],
                                   residual[index, usable[index]] ** 2, rtol=1e-12, atol=1e-12)
                or not np.isnan(residual[index, ~usable[index]]).all()
                or not np.isnan(squared[index, ~usable[index]]).all()
                or not isinstance(row.get("squared_distance"), (int, float))
                or not np.isclose(float(np.sum(squared[index, usable[index]])),
                                  float(row["squared_distance"]), rtol=1e-10, atol=1e-10)
            ):
                raise ValueError("M1 shape-atlas residual arrays are inconsistent")
            for region_number, region in enumerate(scenario_regions):
                expected_id = (
                    transition_ids[region_number]
                    if region_number < len(transition_ids) else "outside_line_windows"
                )
                members = usable[index] & (region_index == (
                    region_number if region_number < len(transition_ids) else -1
                ))
                expected_contribution = float(np.sum(squared[index, members]))
                expected_fraction = (
                    expected_contribution / row["squared_distance"]
                    if row["squared_distance"] > 0.0 else 0.0
                )
                if (
                    not isinstance(region, dict)
                    or region.get("scenario_id") != scenario_ids[index]
                    or region.get("region_id") != expected_id
                    or region.get("usable_pixel_count") != int(np.count_nonzero(members))
                    or not isinstance(region.get("squared_contribution"), (int, float))
                    or not isinstance(region.get("fraction_of_scenario_distance2"), (int, float))
                    or not np.isclose(
                        region["squared_contribution"], expected_contribution,
                        rtol=1e-10, atol=1e-10,
                    )
                    or not np.isclose(
                        region["fraction_of_scenario_distance2"], expected_fraction,
                        rtol=1e-10, atol=1e-10,
                    )
                ):
                    raise ValueError("M1 shape-atlas region contribution does not match pixels")
            if not np.isclose(
                sum(float(region["squared_contribution"]) for region in scenario_regions),
                row["squared_distance"], rtol=1e-10, atol=1e-10
            ):
                raise ValueError("M1 shape-atlas region contributions do not sum to distance")
    return ValidatedM1ScenarioShapeAtlas(
        scenario_count=len(scenario_ids),
        profiled_count=sum(row["status"] != "unavailable" for row in rows),
        manifest_file_sha256=file_sha256(manifest_path),
    )

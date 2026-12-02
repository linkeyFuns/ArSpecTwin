"""Pilot ILSF-width comparison grounded in independent CPU and source reruns."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml

from arspectwin.atomic import file_sha256
from arspectwin.infer.m1_source_background_noise import (
    M1SourceBackgroundNoiseConfig,
    validate_m1_source_background_noise,
)
from arspectwin.instrument import GeneralSpectrometerModel, load_general_spectrometer_config
from arspectwin.simulate.m1_scenario_sweep import M1ScenarioSpec

ScreenStatus = Literal["pilot_pass", "interior_only", "pilot_fail", "saturated"]
METHOD = "fixed_pixel_ilsf_width_cpu_recomputed_paired_noise_pilot_screen"


@dataclass(frozen=True)
class M1ResolutionComparisonRow:
    ilsf_fwhm_nm: float
    screen_status: ScreenStatus
    draws: int
    modeled_interior_draws: int
    modeled_boundary_draws: int
    modeled_interior_width_accurate_draws: int
    ignored_interior_draws: int
    ignored_boundary_draws: int
    expected_saturated_draws: int
    sampled_saturated_draws: int
    failed_draws: int
    backend_within_tolerance_scenarios: int
    noise_manifest_sha256: str


@dataclass(frozen=True)
class M1ResolutionComparison:
    required_interior_fraction: float
    required_width_accurate_fraction: float
    relative_width_error_tolerance: float
    scenario_ids: tuple[str, ...]
    replicates_per_scenario: int
    noise_mode: str
    seed: int
    atomic_snapshot_sha256: str
    line_selection_sha256: str
    background_config_sha256: str
    input_files: tuple[tuple[str, Path, str], ...]
    rows: tuple[M1ResolutionComparisonRow, ...]


@dataclass(frozen=True)
class WrittenM1ResolutionComparison:
    directory: Path
    manifest_path: Path


@dataclass(frozen=True)
class ValidatedM1ResolutionComparison:
    resolution_count: int
    pilot_pass_count: int
    manifest_file_sha256: str


def _pilot_status(
    interior: int,
    accurate_interior: int,
    draws: int,
    saturated: int,
    required_interior_fraction: float,
    required_width_accurate_fraction: float,
) -> ScreenStatus:
    if draws <= 0 or not 0 <= accurate_interior <= interior <= draws or saturated < 0:
        raise ValueError("invalid M1 resolution pilot counts")
    if saturated:
        return "saturated"
    if interior / draws < required_interior_fraction:
        return "pilot_fail"
    if accurate_interior / draws < required_width_accurate_fraction:
        return "interior_only"
    return "pilot_pass"


def _instrument_invariants(model: GeneralSpectrometerModel) -> tuple[object, ...]:
    """Everything except the constant Gaussian ILSF FWHM must match exactly."""
    return (
        model.wavelength_medium,
        model.pixel_edges_m.tobytes(),
        model.ilsf_wavelength_m.tobytes(),
        model.ilsf_lorentz_fraction.tobytes(),
        model.response_wavelength_m.tobytes(),
        model.response.tobytes(),
        model.exposure_s,
        model.conversion_counts_m2_sr_per_joule,
        model.dark_rate_counts_s,
        model.read_noise_std_counts,
        model.full_well_counts,
        model.adc_bits,
        model.nonlinearity_curvature,
        model.bad_pixel_indices,
        model.curve_out_of_bounds_policy,
    )


def build_m1_resolution_comparison(
    noise_artifact_directories: Sequence[str | Path],
    *,
    required_interior_fraction: float = 0.9,
    required_width_accurate_fraction: float = 0.9,
    relative_width_error_tolerance: float = 0.1,
) -> M1ResolutionComparison:
    """Require independent source/CPU artifacts and screen interior plus width accuracy."""
    thresholds = (
        required_interior_fraction,
        required_width_accurate_fraction,
        relative_width_error_tolerance,
    )
    if any(not np.isfinite(item) or not 0.0 < item <= 1.0 for item in thresholds):
        raise ValueError("resolution pilot thresholds must lie in (0, 1]")
    if len(noise_artifact_directories) < 2:
        raise ValueError("resolution comparison needs at least two noise artifacts")
    common: (
        tuple[
            tuple[str, ...],
            int,
            str,
            int,
            str,
            str,
            str,
            tuple[object, ...],
            tuple[dict[str, Any], ...],
            tuple[object, ...],
        ]
        | None
    ) = None
    rows: list[M1ResolutionComparisonRow] = []
    inputs: list[tuple[str, Path, str]] = []
    for root_value in noise_artifact_directories:
        root = Path(root_value).resolve()
        valid = validate_m1_source_background_noise(root)
        manifest_path = root / "m1-source-background-noise.manifest.json"
        arrays_path = root / "m1-source-background-noise.npz"
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        config = M1SourceBackgroundNoiseConfig.model_validate(payload["config"])
        by_label = {item["label"]: item for item in payload["input_files"]}
        model = load_general_spectrometer_config(by_label["instrument_config"]["path"]).model
        if config.exposure_s is not None and config.exposure_s != model.exposure_s:
            raise ValueError(
                "resolution comparison must hold exposure fixed at instrument baseline"
            )
        if not np.allclose(model.ilsf_fwhm_m, model.ilsf_fwhm_m[0], rtol=1e-12, atol=0.0):
            raise ValueError("resolution comparison requires constant ILSF FWHM")
        if np.any(model.ilsf_lorentz_fraction != 0.0):
            raise ValueError("resolution comparison requires Gaussian ILSF")
        fwhm_nm = float(model.ilsf_fwhm_m[0] * 1e9)
        cpu = json.loads(Path(by_label["cpu_manifest"]["path"]).read_text(encoding="utf-8"))
        specs = {
            item.scenario_id: item.model_dump(mode="json")
            for item in (M1ScenarioSpec.model_validate(raw) for raw in cpu["config"]["scenarios"])
        }
        if any(item not in specs for item in config.scenario_ids):
            raise ValueError("resolution comparison scenario is absent from CPU source")
        selected_specs = tuple(specs[item] for item in config.scenario_ids)
        preview: Any = yaml.safe_load(
            Path(by_label["preview_config"]["path"]).read_text(encoding="utf-8")
        )
        preview_physics = (
            preview["source_wavelength_min_nm"],
            preview["source_wavelength_max_nm"],
            preview.get("max_ilsf_truncated_mass_fraction"),
            preview.get("grid_convergence_relative_tolerance"),
        )
        identity = (
            config.scenario_ids,
            config.replicates_per_scenario,
            config.noise_mode,
            config.seed,
            by_label["atomic_snapshot"]["sha256"],
            by_label["line_selection"]["sha256"],
            by_label["ablation_config"]["sha256"],
            _instrument_invariants(model),
            selected_specs,
            preview_physics,
        )
        if common is None:
            common = identity
        elif identity != common:
            raise ValueError("resolution artifacts differ beyond Gaussian ILSF FWHM or grid count")
        backend = json.loads(Path(by_label["backend_manifest"]["path"]).read_text(encoding="utf-8"))
        backend_rows = {item["scenario_id"]: item for item in backend["rows"]}
        within = sum(
            backend_rows[item]["status"] == "within_tolerance" for item in config.scenario_ids
        )
        if within != len(config.scenario_ids):
            raise ValueError("resolution fast backend failed its CPU-golden tolerance")
        source = json.loads(Path(by_label["source_manifest"]["path"]).read_text(encoding="utf-8"))
        source_rows = {item["scenario_id"]: item for item in source["rows"]}
        if any(source_rows[item]["status"] != "compared" for item in config.scenario_ids):
            raise ValueError("resolution source continuum comparison is incomplete")
        draws = len(config.scenario_ids) * config.replicates_per_scenario
        modeled = [item for item in payload["rows"] if item["arm"] == "source_modeled"]
        ignored = [item for item in payload["rows"] if item["arm"] == "source_ignored"]
        if valid.row_count != 2 * draws or len(modeled) != draws or len(ignored) != draws:
            raise ValueError("resolution noise arm count disagrees with configuration")

        def count(arm: list[dict[str, Any]], status: str) -> int:
            return sum(item["status"] == status for item in arm)

        interior = count(modeled, "recovered")
        accurate_interior = sum(
            item["status"] == "recovered"
            and abs(item["relative_error"][2]) <= relative_width_error_tolerance
            for item in modeled
        )
        saturated = count(modeled, "expected_saturated_fit_pixel") + count(
            modeled, "saturated_fit_pixel"
        )
        screen = _pilot_status(
            interior,
            accurate_interior,
            draws,
            saturated,
            required_interior_fraction,
            required_width_accurate_fraction,
        )
        rows.append(
            M1ResolutionComparisonRow(
                fwhm_nm,
                screen,
                draws,
                interior,
                count(modeled, "boundary_limited"),
                accurate_interior,
                count(ignored, "recovered"),
                count(ignored, "boundary_limited"),
                count(modeled, "expected_saturated_fit_pixel"),
                count(modeled, "saturated_fit_pixel"),
                sum(item["status"] not in {"recovered", "boundary_limited"} for item in modeled),
                within,
                valid.manifest_file_sha256,
            )
        )
        inputs.extend(
            (
                (f"noise_manifest_{fwhm_nm:.12g}nm", manifest_path, valid.manifest_file_sha256),
                (f"noise_arrays_{fwhm_nm:.12g}nm", arrays_path, file_sha256(arrays_path)),
            )
        )
    assert common is not None
    rows.sort(key=lambda item: item.ilsf_fwhm_nm)
    if any(
        left.ilsf_fwhm_nm >= right.ilsf_fwhm_nm for left, right in zip(rows, rows[1:], strict=False)
    ):
        raise ValueError("duplicate ILSF FWHM in resolution comparison")
    return M1ResolutionComparison(
        required_interior_fraction,
        required_width_accurate_fraction,
        relative_width_error_tolerance,
        common[0],
        common[1],
        common[2],
        common[3],
        common[4],
        common[5],
        common[6],
        tuple(inputs),
        tuple(rows),
    )


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def write_m1_resolution_comparison(
    result: M1ResolutionComparison, directory: str | Path
) -> WrittenM1ResolutionComparison:
    for label, path, digest in result.input_files:
        if file_sha256(path) != digest:
            raise ValueError(f"M1 resolution input changed before write: {label}")
    root = Path(directory).resolve()
    if root.exists():
        raise FileExistsError(f"refusing to overwrite M1 resolution comparison: {root}")
    root.mkdir(parents=True, exist_ok=False)
    manifest_path = root / "m1-resolution-comparison.manifest.json"
    payload: dict[str, Any] = {
        "schema_version": "1.0.0",
        "validation_status": "simulation_assumptions_only",
        "method": METHOD,
        "screen_interpretation": "pilot_rule_not_confidence_or_experimental_validation",
        "required_interior_fraction": result.required_interior_fraction,
        "required_width_accurate_fraction": result.required_width_accurate_fraction,
        "relative_width_error_tolerance": result.relative_width_error_tolerance,
        "scenario_ids": result.scenario_ids,
        "replicates_per_scenario": result.replicates_per_scenario,
        "noise_mode": result.noise_mode,
        "seed": result.seed,
        "atomic_snapshot_sha256": result.atomic_snapshot_sha256,
        "line_selection_sha256": result.line_selection_sha256,
        "background_config_sha256": result.background_config_sha256,
        "input_files": [
            {"label": label, "path": str(path), "sha256": digest}
            for label, path, digest in result.input_files
        ],
        "rows": [asdict(item) for item in result.rows],
        "first_pilot_pass_ilsf_fwhm_nm": next(
            (item.ilsf_fwhm_nm for item in result.rows if item.screen_status == "pilot_pass"),
            None,
        ),
    }
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    manifest_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return WrittenM1ResolutionComparison(root, manifest_path)


def validate_m1_resolution_comparison(directory: str | Path) -> ValidatedM1ResolutionComparison:
    root = Path(directory).resolve()
    manifest_path = root / "m1-resolution-comparison.manifest.json"
    payload: Any = json.loads(manifest_path.read_text(encoding="utf-8"))
    checksum = payload.pop("content_sha256", None)
    if (
        payload.get("schema_version") != "1.0.0"
        or payload.get("validation_status") != "simulation_assumptions_only"
        or payload.get("method") != METHOD
        or payload.get("screen_interpretation")
        != "pilot_rule_not_confidence_or_experimental_validation"
        or checksum != "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    ):
        raise ValueError("M1 resolution comparison manifest identity is invalid")
    inputs = payload.get("input_files")
    if not isinstance(inputs, list) or len(inputs) < 4 or len(inputs) % 2:
        raise ValueError("M1 resolution comparison inputs are invalid")
    for item in inputs:
        if file_sha256(Path(item["path"])) != item["sha256"]:
            raise ValueError(f"M1 resolution input hash mismatch: {item['label']}")
    roots = [Path(inputs[index]["path"]).parent for index in range(0, len(inputs), 2)]
    rebuilt = build_m1_resolution_comparison(
        roots,
        required_interior_fraction=payload["required_interior_fraction"],
        required_width_accurate_fraction=payload["required_width_accurate_fraction"],
        relative_width_error_tolerance=payload["relative_width_error_tolerance"],
    )
    if (
        payload.get("scenario_ids") != list(rebuilt.scenario_ids)
        or payload.get("replicates_per_scenario") != rebuilt.replicates_per_scenario
        or payload.get("noise_mode") != rebuilt.noise_mode
        or payload.get("seed") != rebuilt.seed
        or payload.get("atomic_snapshot_sha256") != rebuilt.atomic_snapshot_sha256
        or payload.get("line_selection_sha256") != rebuilt.line_selection_sha256
        or payload.get("background_config_sha256") != rebuilt.background_config_sha256
        or payload.get("rows") != [asdict(item) for item in rebuilt.rows]
        or payload.get("first_pilot_pass_ilsf_fwhm_nm")
        != next(
            (item.ilsf_fwhm_nm for item in rebuilt.rows if item.screen_status == "pilot_pass"),
            None,
        )
    ):
        raise ValueError("M1 resolution comparison differs from source artifacts")
    return ValidatedM1ResolutionComparison(
        len(rebuilt.rows),
        sum(item.screen_status == "pilot_pass" for item in rebuilt.rows),
        file_sha256(manifest_path),
    )

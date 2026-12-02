"""Hash-bound fixed-radiance pixel-grid pilot screen for independent M1 CPU runs."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from arspectwin.atomic import file_sha256
from arspectwin.infer.m1_joint_backend_audit import validate_m1_joint_backend_audit
from arspectwin.infer.m1_resolution_comparison import ScreenStatus, _pilot_status
from arspectwin.infer.m1_source_background_noise import (
    M1SourceBackgroundNoiseConfig,
    validate_m1_source_background_noise,
)
from arspectwin.instrument import GeneralSpectrometerModel, load_general_spectrometer_config
from arspectwin.simulate.m1_scenario_sweep import M1ScenarioSpec

METHOD = "fixed_source_radiance_pixel_grid_cpu_flux_paired_noise_pilot_screen"
LINE_SIGNAL_RELATIVE_TOLERANCE = 1e-6


@dataclass(frozen=True)
class M1PixelSamplingComparisonRow:
    pixel_count: int
    pixel_pitch_nm: float
    screen_status: ScreenStatus
    draws: int
    modeled_interior_draws: int
    modeled_width_accurate_interior_draws: int
    modeled_boundary_draws: int
    ignored_interior_draws: int
    ignored_width_accurate_interior_draws: int
    expected_saturated_draws: int
    sampled_saturated_draws: int
    failed_draws: int
    backend_within_tolerance_scenarios: int
    integrated_line_signal_counts: tuple[float, ...]
    max_relative_line_signal_drift: float
    noise_manifest_sha256: str


@dataclass(frozen=True)
class M1PixelSamplingComparison:
    required_interior_fraction: float
    required_width_accurate_fraction: float
    relative_width_error_tolerance: float
    line_signal_relative_tolerance: float
    scenario_ids: tuple[str, ...]
    replicates_per_scenario: int
    noise_mode: str
    seed: int
    reference_source_manifest_sha256: str
    atomic_snapshot_sha256: str
    line_selection_sha256: str
    background_config_sha256: str
    input_files: tuple[tuple[str, Path, str], ...]
    rows: tuple[M1PixelSamplingComparisonRow, ...]


@dataclass(frozen=True)
class WrittenM1PixelSamplingComparison:
    directory: Path
    manifest_path: Path


@dataclass(frozen=True)
class ValidatedM1PixelSamplingComparison:
    pixel_grid_count: int
    pilot_pass_count: int
    manifest_file_sha256: str


def _instrument_invariants(model: GeneralSpectrometerModel) -> tuple[object, ...]:
    """Hold all instrument behavior except uniform pixel count fixed."""
    edges = model.pixel_edges_m
    if not np.allclose(np.diff(edges), np.diff(edges)[0], rtol=1e-10, atol=0.0):
        raise ValueError("pixel-sampling comparison requires a uniform pixel grid")
    return (
        model.wavelength_medium,
        float(edges[0]),
        float(edges[-1]),
        model.ilsf_wavelength_m.tobytes(),
        model.ilsf_fwhm_m.tobytes(),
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


def build_m1_pixel_sampling_comparison(
    noise_artifact_directories: Sequence[str | Path],
    *,
    required_interior_fraction: float = 0.9,
    required_width_accurate_fraction: float = 0.9,
    relative_width_error_tolerance: float = 0.1,
) -> M1PixelSamplingComparison:
    """Verify one fixed-SI-radiance control and independently recomputed pixel grids."""
    thresholds = (
        required_interior_fraction,
        required_width_accurate_fraction,
        relative_width_error_tolerance,
    )
    if any(not np.isfinite(x) or not 0.0 < x <= 1.0 for x in thresholds):
        raise ValueError("pixel-sampling pilot thresholds must lie in (0, 1]")
    if len(noise_artifact_directories) < 2:
        raise ValueError("pixel-sampling comparison needs at least two noise artifacts")
    common: tuple[Any, ...] | None = None
    rows: list[M1PixelSamplingComparisonRow] = []
    inputs: list[tuple[str, Path, str]] = []
    for root_value in noise_artifact_directories:
        root = Path(root_value).resolve()
        valid = validate_m1_source_background_noise(root)
        manifest_path = root / "m1-source-background-noise.manifest.json"
        arrays_path = root / "m1-source-background-noise.npz"
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        by_label = {item["label"]: item for item in payload["input_files"]}
        if payload.get("source_amplitude_policy") != "fixed_reference_source_radiance":
            raise ValueError("pixel-sampling comparison requires fixed source radiance")
        config = M1SourceBackgroundNoiseConfig.model_validate(payload["config"])
        instrument = load_general_spectrometer_config(by_label["instrument_config"]["path"])
        model = instrument.model
        if not instrument.config.simulation_assumption_only or (
            config.exposure_s is not None and config.exposure_s != model.exposure_s
        ):
            raise ValueError("pixel-sampling comparison requires fixed simulation exposure")
        if not np.allclose(model.ilsf_fwhm_m, model.ilsf_fwhm_m[0], rtol=1e-12, atol=0.0):
            raise ValueError("pixel-sampling comparison requires a constant ILSF FWHM")
        if np.any(model.ilsf_lorentz_fraction != 0.0):
            raise ValueError("pixel-sampling comparison requires Gaussian ILSF")
        backend_path = Path(by_label["backend_manifest"]["path"])
        validate_m1_joint_backend_audit(backend_path.parent)
        backend = json.loads(backend_path.read_text(encoding="utf-8"))
        backend_rows = {item["scenario_id"]: item for item in backend["rows"]}
        within = sum(
            backend_rows[scenario_id]["status"] == "within_tolerance"
            for scenario_id in config.scenario_ids
        )
        if within != len(config.scenario_ids):
            raise ValueError("pixel-sampling backend differs from CPU golden implementation")
        source = json.loads(
            Path(by_label["source_manifest"]["path"]).read_text(encoding="utf-8")
        )
        source_rows = {item["scenario_id"]: item for item in source["rows"]}
        if any(source_rows[item]["status"] != "compared" for item in config.scenario_ids):
            raise ValueError("pixel-sampling source continuum comparison is incomplete")
        cpu = json.loads(Path(by_label["cpu_manifest"]["path"]).read_text(encoding="utf-8"))
        specs = tuple(
            M1ScenarioSpec.model_validate(item) for item in cpu["config"]["scenarios"]
        )
        cpu_indices = {item.scenario_id: index for index, item in enumerate(specs)}
        if any(item not in cpu_indices for item in config.scenario_ids):
            raise ValueError("pixel-sampling scenario is absent from CPU source")
        selected_specs = tuple(
            specs[cpu_indices[item]].model_dump(mode="json") for item in config.scenario_ids
        )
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
            by_label["amplitude_reference_manifest"]["sha256"],
            by_label["atomic_snapshot"]["sha256"],
            by_label["line_selection"]["sha256"],
            by_label["ablation_config"]["sha256"],
            by_label["noise_config"]["sha256"],
            _instrument_invariants(model),
            selected_specs,
            preview_physics,
        )
        if common is None:
            common = identity
        elif identity != common:
            raise ValueError("pixel-sampling artifacts differ beyond pixel count or source grid")
        with np.load(Path(by_label["backend_arrays"]["path"]), allow_pickle=False) as arrays:
            cpu_counts = np.asarray(arrays["cpu_expected_counts"], dtype=np.float64)
        if cpu_counts.shape != (len(specs), model.pixel_centers_m.size):
            raise ValueError("pixel-sampling CPU count array shape differs")
        dark = model.dark_rate_counts_s * model.exposure_s
        totals = tuple(
            float(np.sum(cpu_counts[cpu_indices[item]] - dark, dtype=np.float64))
            for item in config.scenario_ids
        )
        if any(not np.isfinite(x) or x <= 0.0 for x in totals):
            raise ValueError("pixel-sampling CPU line signal is nonpositive")
        draws = len(config.scenario_ids) * config.replicates_per_scenario
        modeled = [item for item in payload["rows"] if item["arm"] == "source_modeled"]
        ignored = [item for item in payload["rows"] if item["arm"] == "source_ignored"]
        if valid.row_count != 2 * draws or len(modeled) != draws or len(ignored) != draws:
            raise ValueError("pixel-sampling noise arm count differs")

        def count(arm: list[dict[str, Any]], status: str) -> int:
            return sum(item["status"] == status for item in arm)

        interior = count(modeled, "recovered")
        accurate = sum(
            item["status"] == "recovered"
            and abs(item["relative_error"][2]) <= relative_width_error_tolerance
            for item in modeled
        )
        ignored_accurate = sum(
            item["status"] == "recovered"
            and abs(item["relative_error"][2]) <= relative_width_error_tolerance
            for item in ignored
        )
        saturated = count(modeled, "expected_saturated_fit_pixel") + count(
            modeled, "saturated_fit_pixel"
        )
        pitch_nm = float(
            (model.pixel_edges_m[-1] - model.pixel_edges_m[0])
            * 1e9
            / len(model.pixel_centers_m)
        )
        rows.append(
            M1PixelSamplingComparisonRow(
                len(model.pixel_centers_m),
                pitch_nm,
                _pilot_status(
                    interior,
                    accurate,
                    draws,
                    saturated,
                    required_interior_fraction,
                    required_width_accurate_fraction,
                ),
                draws,
                interior,
                accurate,
                count(modeled, "boundary_limited"),
                count(ignored, "recovered"),
                ignored_accurate,
                count(modeled, "expected_saturated_fit_pixel"),
                count(modeled, "saturated_fit_pixel"),
                sum(item["status"] not in {"recovered", "boundary_limited"} for item in modeled),
                within,
                totals,
                0.0,
                valid.manifest_file_sha256,
            )
        )
        label = f"{len(model.pixel_centers_m)}px"
        inputs.extend(
            (
                (f"noise_manifest_{label}", manifest_path, valid.manifest_file_sha256),
                (f"noise_arrays_{label}", arrays_path, file_sha256(arrays_path)),
            )
        )
    assert common is not None
    rows.sort(key=lambda item: item.pixel_count)
    if any(a.pixel_count == b.pixel_count for a, b in zip(rows, rows[1:], strict=False)):
        raise ValueError("duplicate pixel count in pixel-sampling comparison")
    baseline = rows[0].integrated_line_signal_counts
    checked: list[M1PixelSamplingComparisonRow] = []
    for row in rows:
        drift = max(
            abs(observed - reference) / reference
            for observed, reference in zip(row.integrated_line_signal_counts, baseline, strict=True)
        )
        if drift > LINE_SIGNAL_RELATIVE_TOLERANCE:
            raise ValueError("pixel-sampling CPU integrated line signal is not conserved")
        checked.append(replace(row, max_relative_line_signal_drift=drift))
    return M1PixelSamplingComparison(
        required_interior_fraction,
        required_width_accurate_fraction,
        relative_width_error_tolerance,
        LINE_SIGNAL_RELATIVE_TOLERANCE,
        common[0],
        common[1],
        common[2],
        common[3],
        common[4],
        common[5],
        common[6],
        common[7],
        tuple(inputs),
        tuple(checked),
    )


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def _row_dict(row: M1PixelSamplingComparisonRow) -> dict[str, Any]:
    result = asdict(row)
    result["integrated_line_signal_counts"] = list(row.integrated_line_signal_counts)
    return result


def write_m1_pixel_sampling_comparison(
    result: M1PixelSamplingComparison, directory: str | Path
) -> WrittenM1PixelSamplingComparison:
    for label, path, digest in result.input_files:
        if file_sha256(path) != digest:
            raise ValueError(f"M1 pixel-sampling input changed before write: {label}")
    root = Path(directory).resolve()
    if root.exists():
        raise FileExistsError(f"refusing to overwrite M1 pixel-sampling comparison: {root}")
    root.mkdir(parents=True, exist_ok=False)
    manifest_path = root / "m1-pixel-sampling-comparison.manifest.json"
    payload: dict[str, Any] = {
        "schema_version": "1.0.0",
        "validation_status": "simulation_assumptions_only",
        "method": METHOD,
        "screen_interpretation": "pilot_rule_not_confidence_or_experimental_validation",
        "required_interior_fraction": result.required_interior_fraction,
        "required_width_accurate_fraction": result.required_width_accurate_fraction,
        "relative_width_error_tolerance": result.relative_width_error_tolerance,
        "line_signal_relative_tolerance": result.line_signal_relative_tolerance,
        "scenario_ids": result.scenario_ids,
        "replicates_per_scenario": result.replicates_per_scenario,
        "noise_mode": result.noise_mode,
        "seed": result.seed,
        "reference_source_manifest_sha256": result.reference_source_manifest_sha256,
        "atomic_snapshot_sha256": result.atomic_snapshot_sha256,
        "line_selection_sha256": result.line_selection_sha256,
        "background_config_sha256": result.background_config_sha256,
        "input_files": [
            {"label": label, "path": str(path), "sha256": digest}
            for label, path, digest in result.input_files
        ],
        "rows": [_row_dict(item) for item in result.rows],
        "first_pilot_pass_pixel_count": next(
            (item.pixel_count for item in result.rows if item.screen_status == "pilot_pass"),
            None,
        ),
    }
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    manifest_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return WrittenM1PixelSamplingComparison(root, manifest_path)


def validate_m1_pixel_sampling_comparison(
    directory: str | Path,
) -> ValidatedM1PixelSamplingComparison:
    root = Path(directory).resolve()
    manifest_path = root / "m1-pixel-sampling-comparison.manifest.json"
    payload: Any = json.loads(manifest_path.read_text(encoding="utf-8"))
    checksum = payload.pop("content_sha256", None)
    if (
        payload.get("schema_version") != "1.0.0"
        or payload.get("validation_status") != "simulation_assumptions_only"
        or payload.get("method") != METHOD
        or payload.get("screen_interpretation")
        != "pilot_rule_not_confidence_or_experimental_validation"
        or payload.get("line_signal_relative_tolerance") != LINE_SIGNAL_RELATIVE_TOLERANCE
        or checksum != "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    ):
        raise ValueError("M1 pixel-sampling comparison manifest identity is invalid")
    inputs = payload.get("input_files")
    if not isinstance(inputs, list) or len(inputs) < 4 or len(inputs) % 2:
        raise ValueError("M1 pixel-sampling comparison inputs are invalid")
    for item in inputs:
        if file_sha256(Path(item["path"])) != item["sha256"]:
            raise ValueError(f"M1 pixel-sampling input hash mismatch: {item['label']}")
    roots = [Path(inputs[index]["path"]).parent for index in range(0, len(inputs), 2)]
    rebuilt = build_m1_pixel_sampling_comparison(
        roots,
        required_interior_fraction=payload["required_interior_fraction"],
        required_width_accurate_fraction=payload["required_width_accurate_fraction"],
        relative_width_error_tolerance=payload["relative_width_error_tolerance"],
    )
    if (
        inputs
        != [
            {"label": label, "path": str(path), "sha256": digest}
            for label, path, digest in rebuilt.input_files
        ]
        or payload.get("scenario_ids") != list(rebuilt.scenario_ids)
        or payload.get("replicates_per_scenario") != rebuilt.replicates_per_scenario
        or payload.get("noise_mode") != rebuilt.noise_mode
        or payload.get("seed") != rebuilt.seed
        or payload.get("reference_source_manifest_sha256")
        != rebuilt.reference_source_manifest_sha256
        or payload.get("atomic_snapshot_sha256") != rebuilt.atomic_snapshot_sha256
        or payload.get("line_selection_sha256") != rebuilt.line_selection_sha256
        or payload.get("background_config_sha256") != rebuilt.background_config_sha256
        or payload.get("rows") != [_row_dict(item) for item in rebuilt.rows]
        or payload.get("first_pilot_pass_pixel_count")
        != next(
            (item.pixel_count for item in rebuilt.rows if item.screen_status == "pilot_pass"),
            None,
        )
    ):
        raise ValueError("M1 pixel-sampling comparison differs from source artifacts")
    return ValidatedM1PixelSamplingComparison(
        len(rebuilt.rows),
        sum(item.screen_status == "pilot_pass" for item in rebuilt.rows),
        file_sha256(manifest_path),
    )

"""One-factor detector-electronics stress screen on a fixed M1 pixel grid."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from numpy.typing import NDArray

from arspectwin.atomic import file_sha256
from arspectwin.infer.m1_joint_backend_audit import validate_m1_joint_backend_audit
from arspectwin.infer.m1_resolution_comparison import ScreenStatus, _pilot_status
from arspectwin.infer.m1_source_background_noise import (
    M1SourceBackgroundNoiseConfig,
    validate_m1_source_background_noise,
)
from arspectwin.instrument import GeneralSpectrometerModel, load_general_spectrometer_config
from arspectwin.simulate.m1_scenario_sweep import M1ScenarioSpec

Factor = Literal["baseline", "read_noise", "full_well", "conversion"]
METHOD = "fixed_pixel_single_electronics_factor_cpu_and_paired_noise_pilot_screen"
LINE_SIGNAL_RELATIVE_TOLERANCE = 1e-6


@dataclass(frozen=True)
class M1ElectronicsSensitivityRow:
    factor: Factor
    read_noise_std_counts: float
    full_well_counts: float
    conversion_counts_m2_sr_per_joule: float
    expected_line_signal_ratio: float
    max_relative_line_signal_ratio_error: float
    integrated_line_signal_counts: tuple[float, ...]
    screen_status: ScreenStatus
    draws: int
    modeled_interior_draws: int
    modeled_width_accurate_interior_draws: int
    modeled_boundary_draws: int
    ignored_interior_draws: int
    expected_saturated_draws: int
    sampled_saturated_draws: int
    failed_draws: int
    backend_within_tolerance_scenarios: int
    noise_manifest_sha256: str


@dataclass(frozen=True)
class M1ElectronicsSensitivity:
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
    rows: tuple[M1ElectronicsSensitivityRow, ...]


@dataclass(frozen=True)
class WrittenM1ElectronicsSensitivity:
    directory: Path
    manifest_path: Path


@dataclass(frozen=True)
class ValidatedM1ElectronicsSensitivity:
    variant_count: int
    pilot_pass_count: int
    manifest_file_sha256: str


def _instrument_invariants(model: GeneralSpectrometerModel) -> tuple[object, ...]:
    """All instrument settings except the three explicitly perturbed electronics fields."""
    return (
        model.wavelength_medium,
        model.pixel_edges_m.tobytes(),
        model.ilsf_wavelength_m.tobytes(),
        model.ilsf_fwhm_m.tobytes(),
        model.ilsf_lorentz_fraction.tobytes(),
        model.response_wavelength_m.tobytes(),
        model.response.tobytes(),
        model.exposure_s,
        model.dark_rate_counts_s,
        model.adc_bits,
        model.nonlinearity_curvature,
        model.bad_pixel_indices,
        model.curve_out_of_bounds_policy,
    )


def _changed_electronics(
    baseline: GeneralSpectrometerModel, variant: GeneralSpectrometerModel
) -> Factor:
    if _instrument_invariants(baseline) != _instrument_invariants(variant):
        raise ValueError("electronics artifacts differ beyond the three permitted factors")
    changes: list[Factor] = []
    if variant.read_noise_std_counts != baseline.read_noise_std_counts:
        changes.append("read_noise")
    if variant.full_well_counts != baseline.full_well_counts:
        changes.append("full_well")
    if (
        variant.conversion_counts_m2_sr_per_joule
        != baseline.conversion_counts_m2_sr_per_joule
    ):
        changes.append("conversion")
    if len(changes) != 1:
        raise ValueError("electronics variant must change exactly one factor")
    return changes[0]


def _relative_signal_error(
    variant: NDArray[np.float64], baseline: NDArray[np.float64], expected_ratio: float
) -> float:
    if (
        variant.shape != baseline.shape
        or variant.ndim != 1
        or variant.size == 0
        or not np.all(np.isfinite(variant))
        or not np.all(np.isfinite(baseline))
        or np.any(variant <= 0.0)
        or np.any(baseline <= 0.0)
        or not np.isfinite(expected_ratio)
        or expected_ratio <= 0.0
    ):
        raise ValueError("electronics line signal ratio inputs are invalid")
    difference = np.abs(variant / baseline - expected_ratio) / expected_ratio
    error = float(np.max(difference))
    if error > LINE_SIGNAL_RELATIVE_TOLERANCE:
        raise ValueError("electronics CPU line signal ratio violates conversion law")
    return error


def build_m1_electronics_sensitivity(
    baseline_noise_directory: str | Path,
    variant_noise_directories: Sequence[str | Path],
    *,
    required_interior_fraction: float = 0.9,
    required_width_accurate_fraction: float = 0.9,
    relative_width_error_tolerance: float = 0.1,
) -> M1ElectronicsSensitivity:
    """Compare independent CPU reruns under one electronics change at a time."""
    thresholds = (
        required_interior_fraction,
        required_width_accurate_fraction,
        relative_width_error_tolerance,
    )
    if any(not np.isfinite(x) or not 0.0 < x <= 1.0 for x in thresholds):
        raise ValueError("electronics pilot thresholds must lie in (0, 1]")
    if not 1 <= len(variant_noise_directories) <= 3:
        raise ValueError("electronics comparison needs one to three variant artifacts")
    roots = [Path(baseline_noise_directory).resolve()] + [
        Path(item).resolve() for item in variant_noise_directories
    ]
    common: tuple[Any, ...] | None = None
    baseline_model: GeneralSpectrometerModel | None = None
    baseline_totals: NDArray[np.float64] | None = None
    rows: list[M1ElectronicsSensitivityRow] = []
    inputs: list[tuple[str, Path, str]] = []
    seen: set[Factor] = set()
    for position, root in enumerate(roots):
        valid = validate_m1_source_background_noise(root)
        manifest_path = root / "m1-source-background-noise.manifest.json"
        arrays_path = root / "m1-source-background-noise.npz"
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        if payload.get("source_amplitude_policy") != "fixed_reference_source_radiance":
            raise ValueError("electronics comparison requires fixed source radiance")
        by_label = {item["label"]: item for item in payload["input_files"]}
        config = M1SourceBackgroundNoiseConfig.model_validate(payload["config"])
        instrument = load_general_spectrometer_config(by_label["instrument_config"]["path"])
        model = instrument.model
        if not instrument.config.simulation_assumption_only or (
            config.exposure_s is not None and config.exposure_s != model.exposure_s
        ):
            raise ValueError("electronics comparison requires fixed simulation exposure")
        if not np.allclose(model.ilsf_fwhm_m, model.ilsf_fwhm_m[0], rtol=1e-12, atol=0.0):
            raise ValueError("electronics comparison requires constant ILSF FWHM")
        if np.any(model.ilsf_lorentz_fraction != 0.0):
            raise ValueError("electronics comparison requires Gaussian ILSF")
        cpu = json.loads(Path(by_label["cpu_manifest"]["path"]).read_text(encoding="utf-8"))
        specs = tuple(
            M1ScenarioSpec.model_validate(item) for item in cpu["config"]["scenarios"]
        )
        cpu_indices = {item.scenario_id: index for index, item in enumerate(specs)}
        if any(item not in cpu_indices for item in config.scenario_ids):
            raise ValueError("electronics scenario is absent from CPU source")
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
            raise ValueError("electronics artifacts differ beyond the permitted factors")
        factor: Factor
        if position == 0:
            baseline_model = model
            factor = "baseline"
        else:
            assert baseline_model is not None
            factor = _changed_electronics(baseline_model, model)
            if factor in seen:
                raise ValueError("duplicate electronics factor in comparison")
            seen.add(factor)
        backend_path = Path(by_label["backend_manifest"]["path"])
        validate_m1_joint_backend_audit(backend_path.parent)
        backend = json.loads(backend_path.read_text(encoding="utf-8"))
        backend_rows = {item["scenario_id"]: item for item in backend["rows"]}
        within = sum(
            backend_rows[item]["status"] == "within_tolerance" for item in config.scenario_ids
        )
        if within != len(config.scenario_ids):
            raise ValueError("electronics fast backend differs from CPU golden implementation")
        source = json.loads(
            Path(by_label["source_manifest"]["path"]).read_text(encoding="utf-8")
        )
        source_rows = {item["scenario_id"]: item for item in source["rows"]}
        if any(source_rows[item]["status"] != "compared" for item in config.scenario_ids):
            raise ValueError("electronics source continuum comparison is incomplete")
        with np.load(Path(by_label["backend_arrays"]["path"]), allow_pickle=False) as arrays:
            cpu_counts = np.asarray(arrays["cpu_expected_counts"], dtype=np.float64)
        if cpu_counts.shape != (len(specs), model.pixel_centers_m.size):
            raise ValueError("electronics CPU count array shape differs")
        dark = model.dark_rate_counts_s * model.exposure_s
        totals = np.asarray(
            [
                np.sum(cpu_counts[cpu_indices[item]] - dark, dtype=np.float64)
                for item in config.scenario_ids
            ],
            dtype=np.float64,
        )
        if np.any(~np.isfinite(totals)) or np.any(totals <= 0.0):
            raise ValueError("electronics CPU line signal is nonpositive")
        if position == 0:
            baseline_totals = totals
            expected_ratio = 1.0
            signal_error = 0.0
        else:
            assert baseline_totals is not None and baseline_model is not None
            expected_ratio = (
                model.conversion_counts_m2_sr_per_joule
                / baseline_model.conversion_counts_m2_sr_per_joule
            )
            signal_error = _relative_signal_error(totals, baseline_totals, expected_ratio)
        draws = len(config.scenario_ids) * config.replicates_per_scenario
        modeled = [item for item in payload["rows"] if item["arm"] == "source_modeled"]
        ignored = [item for item in payload["rows"] if item["arm"] == "source_ignored"]
        if valid.row_count != 2 * draws or len(modeled) != draws or len(ignored) != draws:
            raise ValueError("electronics noise arm count differs")

        def count(arm: list[dict[str, Any]], status: str) -> int:
            return sum(item["status"] == status for item in arm)

        interior = count(modeled, "recovered")
        accurate = sum(
            item["status"] == "recovered"
            and abs(item["relative_error"][2]) <= relative_width_error_tolerance
            for item in modeled
        )
        saturated = count(modeled, "expected_saturated_fit_pixel") + count(
            modeled, "saturated_fit_pixel"
        )
        rows.append(
            M1ElectronicsSensitivityRow(
                factor,
                model.read_noise_std_counts,
                model.full_well_counts,
                model.conversion_counts_m2_sr_per_joule,
                expected_ratio,
                signal_error,
                tuple(float(x) for x in totals),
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
                count(modeled, "expected_saturated_fit_pixel"),
                count(modeled, "saturated_fit_pixel"),
                sum(item["status"] not in {"recovered", "boundary_limited"} for item in modeled),
                within,
                valid.manifest_file_sha256,
            )
        )
        inputs.extend(
            (
                (f"noise_manifest_{factor}", manifest_path, valid.manifest_file_sha256),
                (f"noise_arrays_{factor}", arrays_path, file_sha256(arrays_path)),
            )
        )
    assert common is not None
    factor_order = ("baseline", "read_noise", "full_well", "conversion")
    rows.sort(key=lambda item: factor_order.index(item.factor))
    return M1ElectronicsSensitivity(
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
        tuple(rows),
    )


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def _row_dict(row: M1ElectronicsSensitivityRow) -> dict[str, Any]:
    result = asdict(row)
    result["integrated_line_signal_counts"] = list(row.integrated_line_signal_counts)
    return result


def write_m1_electronics_sensitivity(
    result: M1ElectronicsSensitivity, directory: str | Path
) -> WrittenM1ElectronicsSensitivity:
    for label, path, digest in result.input_files:
        if file_sha256(path) != digest:
            raise ValueError(f"M1 electronics input changed before write: {label}")
    root = Path(directory).resolve()
    if root.exists():
        raise FileExistsError(f"refusing to overwrite M1 electronics sensitivity: {root}")
    root.mkdir(parents=True, exist_ok=False)
    manifest_path = root / "m1-electronics-sensitivity.manifest.json"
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
    }
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    manifest_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return WrittenM1ElectronicsSensitivity(root, manifest_path)


def validate_m1_electronics_sensitivity(
    directory: str | Path,
) -> ValidatedM1ElectronicsSensitivity:
    root = Path(directory).resolve()
    manifest_path = root / "m1-electronics-sensitivity.manifest.json"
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
        raise ValueError("M1 electronics sensitivity manifest identity is invalid")
    inputs = payload.get("input_files")
    if not isinstance(inputs, list) or len(inputs) < 4 or len(inputs) % 2:
        raise ValueError("M1 electronics sensitivity inputs are invalid")
    for item in inputs:
        if file_sha256(Path(item["path"])) != item["sha256"]:
            raise ValueError(f"M1 electronics input hash mismatch: {item['label']}")
    baseline = Path(inputs[0]["path"]).parent
    variants = [Path(inputs[index]["path"]).parent for index in range(2, len(inputs), 2)]
    rebuilt = build_m1_electronics_sensitivity(
        baseline,
        variants,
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
    ):
        raise ValueError("M1 electronics sensitivity differs from source artifacts")
    return ValidatedM1ElectronicsSensitivity(
        len(rebuilt.rows) - 1,
        sum(item.screen_status == "pilot_pass" for item in rebuilt.rows),
        file_sha256(manifest_path),
    )

"""Assumption-only M1 scenario comparisons through the complete CPU forward chain."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from numpy.typing import NDArray
from pydantic import Field, model_validator

from arspectwin.atomic import file_sha256
from arspectwin.instrument import GeneralSpectrometerObservation, simulate_general_spectrometer
from arspectwin.schemas import SourceRecord, StrictModel
from arspectwin.simulate.grid_convergence import run_m1_source_grid_convergence
from arspectwin.simulate.preview import M1SimulationPreview
from arspectwin.spectra import AtomicM1Spectrum, atomic_m1_spectrum

FloatArray = NDArray[np.float64]
ScenarioStatus = Literal["success", "qc_failed", "model_failed"]
ComparisonStatus = Literal["compared", "reference_unavailable", "scenario_unavailable"]


class M1ScenarioSpec(StrictModel):
    scenario_id: str = Field(min_length=1)
    excitation_temperature_eV: float = Field(gt=0.0)
    total_upper_column_density_m2: float = Field(gt=0.0)
    intrinsic_gaussian_sigma_m: float = Field(gt=0.0)
    intrinsic_lorentz_hwhm_m: float = Field(ge=0.0)

    @model_validator(mode="after")
    def finite_assumptions(self) -> M1ScenarioSpec:
        if not np.all(np.isfinite((
            self.excitation_temperature_eV,
            self.total_upper_column_density_m2,
            self.intrinsic_gaussian_sigma_m,
            self.intrinsic_lorentz_hwhm_m,
        ))):
            raise ValueError("M1 scenario assumptions must be finite")
        return self


class M1ScenarioSweepConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    sweep_id: str = Field(min_length=1)
    grid_relative_tolerance: float = Field(gt=0.0, lt=1.0)
    scenarios: tuple[M1ScenarioSpec, ...] = Field(min_length=2, max_length=12)

    @model_validator(mode="after")
    def unique_scenarios(self) -> M1ScenarioSweepConfig:
        ids = [scenario.scenario_id for scenario in self.scenarios]
        if len(ids) != len(set(ids)):
            raise ValueError("M1 scenario IDs must be unique")
        if not np.isfinite(self.grid_relative_tolerance):
            raise ValueError("M1 scenario grid tolerance must be finite")
        return self


@dataclass(frozen=True)
class M1ScenarioRow:
    scenario_id: str
    status: ScenarioStatus
    source_grid_points: int | None
    grid_relative_l1: float | None
    grid_max_pixel_over_peak: float | None
    peak_expected_counts: float | None
    saturated_pixel_count: int | None
    error_type: str | None = None
    error_message: str | None = None
    comparison_status: ComparisonStatus | None = None
    relative_l1_difference: float | None = None
    peak_absolute_difference_counts: float | None = None
    shape_total_variation: float | None = None


@dataclass(frozen=True)
class M1ScenarioSweep:
    config: M1ScenarioSweepConfig
    config_file_sha256: str
    preview_id: str
    input_files: tuple[tuple[str, Path, str], ...]
    atomic_sources: tuple[dict[str, object], ...]
    selection_review_status: str
    pixel_centers_m: FloatArray
    transition_ids: tuple[str, ...]
    line_centers_m: FloatArray
    expected_linear_counts: FloatArray
    delta_signal_counts: FloatArray
    detector_counts: FloatArray
    line_radiance_W_m2_sr: FloatArray
    success_mask: NDArray[np.bool_]
    rows: tuple[M1ScenarioRow, ...]
    dark_counts_per_pixel: float
    plot_wavelength_min_nm: float
    plot_wavelength_max_nm: float

    @property
    def status_counts(self) -> dict[str, int]:
        return {
            status: sum(row.status == status for row in self.rows)
            for status in ("success", "qc_failed", "model_failed")
        }


@dataclass(frozen=True)
class WrittenM1ScenarioSweep:
    directory: Path
    arrays_path: Path
    figure_path: Path
    manifest_path: Path


@dataclass(frozen=True)
class ValidatedM1ScenarioSweep:
    sweep_id: str
    scenario_count: int
    status_counts: dict[str, int]
    manifest_file_sha256: str


def load_m1_scenario_sweep_config(path: str | Path) -> M1ScenarioSweepConfig:
    payload: Any = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("M1 scenario sweep config must be a YAML mapping")
    return M1ScenarioSweepConfig.model_validate(payload)


def _compare_scenario_signals(
    expected: FloatArray,
    rows: tuple[M1ScenarioRow, ...],
    dark_counts_per_pixel: float,
) -> tuple[FloatArray, tuple[M1ScenarioRow, ...]]:
    """Keep the first configured scenario as the only quantitative reference."""

    delta = np.full_like(expected, np.nan)
    reference = np.maximum(expected[0] - dark_counts_per_pixel, 0.0)
    reference_total = float(np.sum(reference))
    reference_available = rows[0].status == "success" and reference_total > 0.0
    compared_rows: list[M1ScenarioRow] = []
    for index, row in enumerate(rows):
        if row.status != "success":
            compared_rows.append(replace(row, comparison_status="scenario_unavailable"))
            continue
        if not reference_available:
            compared_rows.append(replace(row, comparison_status="reference_unavailable"))
            continue
        signal = np.maximum(expected[index] - dark_counts_per_pixel, 0.0)
        signal_total = float(np.sum(signal))
        if signal_total <= 0.0:
            compared_rows.append(replace(row, comparison_status="scenario_unavailable"))
            continue
        difference = signal - reference
        delta[index] = difference
        compared_rows.append(replace(
            row,
            comparison_status="compared",
            relative_l1_difference=float(np.sum(np.abs(difference)) / reference_total),
            peak_absolute_difference_counts=float(np.max(np.abs(difference))),
            shape_total_variation=float(
                0.5 * np.sum(np.abs(signal / signal_total - reference / reference_total))
            ),
        ))
    return delta, tuple(compared_rows)


def run_m1_scenario_sweep(
    preview: M1SimulationPreview,
    config: M1ScenarioSweepConfig,
    *,
    config_file_sha256: str,
) -> M1ScenarioSweep:
    """Regenerate each intrinsic spectrum and detector result; retain every failed scenario."""

    if re.fullmatch(r"sha256:[0-9a-f]{64}", config_file_sha256) is None:
        raise ValueError("M1 scenario config requires a SHA-256 file identity")
    source_grid = preview.intrinsic.wavelength_m
    model = preview.instrument.model
    pixel_count = model.pixel_centers_m.size
    line_count = len(preview.selected_transitions)
    shape = (len(config.scenarios), pixel_count)
    expected = np.full(shape, np.nan)
    counts = np.full(shape, np.nan)
    radiances = np.full((len(config.scenarios), line_count), np.nan)
    success = np.zeros(len(config.scenarios), dtype=np.bool_)
    rows: list[M1ScenarioRow] = []
    dark_counts = model.dark_rate_counts_s * model.exposure_s
    for index, scenario in enumerate(config.scenarios):
        def evaluate(
            grid_m: FloatArray, *, current: M1ScenarioSpec = scenario
        ) -> tuple[AtomicM1Spectrum, GeneralSpectrometerObservation]:
            intrinsic = atomic_m1_spectrum(
                preview.atomic.snapshot,
                preview.selected_transitions,
                grid_m,
                excitation_temperature_eV=current.excitation_temperature_eV,
                total_upper_column_density_m2=current.total_upper_column_density_m2,
                gaussian_sigma_m=current.intrinsic_gaussian_sigma_m,
                lorentz_hwhm_m=current.intrinsic_lorentz_hwhm_m,
                wavelength_medium=model.wavelength_medium,
            )
            detector = simulate_general_spectrometer(
                intrinsic.wavelength_m,
                intrinsic.spectral_density_W_m2_sr_m,
                model,
                rng=None,
                cosmic_ray_probability=0.0,
                max_ilsf_truncated_mass_fraction=(
                    preview.config.config.max_ilsf_truncated_mass_fraction
                ),
                wavelength_medium=model.wavelength_medium,
            )
            return intrinsic, detector

        try:
            intrinsic, detector = evaluate(source_grid)
            audit = run_m1_source_grid_convergence(
                source_grid,
                intrinsic,
                detector,
                evaluate,
                relative_tolerance=config.grid_relative_tolerance,
                minimum_required_resolution_m=min(
                    scenario.intrinsic_gaussian_sigma_m,
                    float(np.min(model.ilsf_fwhm_m)) / 4.0,
                ),
                maximum_refinements=1,
                dark_counts=dark_counts,
            )
            last = audit.records[-1]
            if audit.status != "converged":
                rows.append(M1ScenarioRow(
                    scenario_id=scenario.scenario_id,
                    status="qc_failed",
                    source_grid_points=last.source_grid_points,
                    grid_relative_l1=last.relative_l1_signal_count_difference,
                    grid_max_pixel_over_peak=last.maximum_pixel_difference_over_peak_signal,
                    peak_expected_counts=None,
                    saturated_pixel_count=None,
                    error_type="GridConvergence",
                    error_message=f"{audit.status}: {last.reason_code}",
                ))
                continue
            final_intrinsic = audit.final_intrinsic
            final_detector = audit.final_detector
            expected[index] = final_detector.expected_linear_counts
            counts[index] = final_detector.counts
            radiances[index] = final_intrinsic.integrated_line_radiance_W_m2_sr
            success[index] = True
            rows.append(M1ScenarioRow(
                scenario_id=scenario.scenario_id,
                status="success",
                source_grid_points=last.source_grid_points,
                grid_relative_l1=last.relative_l1_signal_count_difference,
                grid_max_pixel_over_peak=last.maximum_pixel_difference_over_peak_signal,
                peak_expected_counts=float(np.max(final_detector.expected_linear_counts)),
                saturated_pixel_count=int(np.count_nonzero(final_detector.saturated_mask)),
            ))
        except Exception as error:  # noqa: BLE001 - retain each failed scenario.
            rows.append(M1ScenarioRow(
                scenario_id=scenario.scenario_id,
                status="model_failed",
                source_grid_points=None,
                grid_relative_l1=None,
                grid_max_pixel_over_peak=None,
                peak_expected_counts=None,
                saturated_pixel_count=None,
                error_type=type(error).__name__,
                error_message=str(error),
            ))
    input_files = (
        ("preview_config", preview.config.path, preview.config.file_hash),
        ("atomic_snapshot", preview.atomic.path, preview.atomic.file_hash),
        ("line_selection", preview.selection_path, preview.selection_file_hash),
        ("instrument_config", preview.instrument.path, preview.instrument.file_hash),
    )
    for label, path, expected_hash in input_files:
        if file_sha256(path) != expected_hash:
            raise ValueError(f"M1 scenario input changed during run: {label}")
    delta_signal_counts, compared_rows = _compare_scenario_signals(
        expected, tuple(rows), dark_counts
    )
    return M1ScenarioSweep(
        config=config,
        config_file_sha256=config_file_sha256,
        preview_id=preview.config.config.preview_id,
        input_files=input_files,
        atomic_sources=tuple(
            source.model_dump(mode="json") for source in preview.atomic.snapshot.sources
        ),
        selection_review_status=preview.selection_review_status,
        pixel_centers_m=model.pixel_centers_m,
        transition_ids=tuple(t.transition_id for t in preview.selected_transitions),
        line_centers_m=np.array([t.wavelength_nm * 1e-9 for t in preview.selected_transitions]),
        expected_linear_counts=expected,
        delta_signal_counts=delta_signal_counts,
        detector_counts=counts,
        line_radiance_W_m2_sr=radiances,
        success_mask=success,
        rows=compared_rows,
        dark_counts_per_pixel=dark_counts,
        plot_wavelength_min_nm=preview.config.config.plot_wavelength_min_nm,
        plot_wavelength_max_nm=preview.config.config.plot_wavelength_max_nm,
    )


def _render_scenario_sweep(sweep: M1ScenarioSweep, path: Path) -> None:
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    figure = Figure(figsize=(11.0, 9.0), layout="constrained")
    FigureCanvasAgg(figure)
    upper, middle, lower = figure.subplots(3, 1, sharex=True)
    wavelength_nm = sweep.pixel_centers_m * 1e9
    reference_available = sweep.rows[0].comparison_status == "compared"
    for index, row in enumerate(sweep.rows):
        if row.status != "success":
            continue
        signal = np.maximum(
            sweep.expected_linear_counts[index] - sweep.dark_counts_per_pixel, 0.0
        )
        upper.plot(wavelength_nm, signal, label=row.scenario_id, linewidth=1.2)
        if reference_available:
            reference = np.maximum(
                sweep.expected_linear_counts[0] - sweep.dark_counts_per_pixel,
                0.0,
            )
            support_floor = 1e-3 * float(np.max(reference))
            ratio = np.divide(
                signal,
                reference,
                out=np.full_like(signal, np.nan),
                where=reference > support_floor,
            )
            middle.plot(wavelength_nm, ratio, label=row.scenario_id, linewidth=1.2)
        if row.comparison_status == "compared":
            lower.plot(
                wavelength_nm, sweep.delta_signal_counts[index],
                label=row.scenario_id, linewidth=1.2,
            )
    upper.set_ylabel("Expected signal counts / pixel")
    middle.set_ylabel("Signal / configured reference")
    lower.set_ylabel("Signal minus reference (counts; symlog)")
    compared = [
        row.peak_absolute_difference_counts
        for row in sweep.rows if row.peak_absolute_difference_counts is not None
    ]
    lower.set_yscale("symlog", linthresh=max(1.0, 0.005 * max(compared, default=0.0)))
    lower.set_xlabel("Wavelength (nm)")
    lower.set_xlim(sweep.plot_wavelength_min_nm, sweep.plot_wavelength_max_nm)
    upper.set_title("M1 assumption scenarios — simulation only; not measured")
    upper.grid(True, alpha=0.2)
    middle.grid(True, alpha=0.2)
    lower.grid(True, alpha=0.2)
    if any(row.status == "success" for row in sweep.rows):
        upper.legend(loc="upper right", fontsize=8)
    else:
        upper.text(0.5, 0.5, "No converged scenario", ha="center", va="center",
                   transform=upper.transAxes)
    if not reference_available:
        middle.text(0.5, 0.5, "Configured reference unavailable", ha="center", va="center",
                    transform=middle.transAxes)
        lower.text(0.5, 0.5, "Configured reference unavailable", ha="center", va="center",
                   transform=lower.transAxes)
    figure.savefig(path, dpi=170)


def write_m1_scenario_sweep(
    sweep: M1ScenarioSweep, directory: str | Path
) -> WrittenM1ScenarioSweep:
    """Write a new hash-bound spectrum-comparison artifact without overwriting prior work."""

    for label, path, expected_hash in sweep.input_files:
        if file_sha256(path) != expected_hash:
            raise ValueError(f"M1 scenario input changed before write: {label}")
    destination = Path(directory).resolve()
    if destination.exists():
        raise FileExistsError(f"refusing to overwrite existing M1 scenario sweep: {destination}")
    destination.mkdir(parents=True, exist_ok=False)
    arrays_path = destination / "m1-scenarios.npz"
    figure_path = destination / "m1-scenarios.png"
    manifest_path = destination / "m1-scenarios.manifest.json"
    np.savez_compressed(
        arrays_path,
        pixel_centers_m=sweep.pixel_centers_m,
        line_centers_m=sweep.line_centers_m,
        expected_linear_counts=sweep.expected_linear_counts,
        delta_signal_counts=sweep.delta_signal_counts,
        detector_counts=sweep.detector_counts,
        line_radiance_W_m2_sr=sweep.line_radiance_W_m2_sr,
        success_mask=sweep.success_mask,
    )
    _render_scenario_sweep(sweep, figure_path)
    manifest = {
        "schema_version": "1.1.0",
        "sweep_id": sweep.config.sweep_id,
        "status": "simulation_assumptions_only",
        "preview_id": sweep.preview_id,
        "config_file_sha256": sweep.config_file_sha256,
        "config": sweep.config.model_dump(mode="json"),
        "input_files": [
            {"label": label, "path": str(path), "sha256": file_hash}
            for label, path, file_hash in sweep.input_files
        ],
        "atomic_sources": sweep.atomic_sources,
        "selection_review_status": sweep.selection_review_status,
        "transition_ids": sweep.transition_ids,
        "dark_counts_per_pixel": sweep.dark_counts_per_pixel,
        "plot_wavelength_min_nm": sweep.plot_wavelength_min_nm,
        "plot_wavelength_max_nm": sweep.plot_wavelength_max_nm,
        "ratio_reference_support_floor_fraction": 1e-3,
        "comparison_reference_scenario_id": sweep.config.scenarios[0].scenario_id,
        "scenario_rows": [asdict(row) for row in sweep.rows],
        "scenario_status_counts": sweep.status_counts,
        "arrays_file_sha256": file_sha256(arrays_path),
        "figure_file_sha256": file_sha256(figure_path),
    }
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8", newline="\n",
    )
    return WrittenM1ScenarioSweep(destination, arrays_path, figure_path, manifest_path)


def validate_m1_scenario_sweep_artifact(directory: str | Path) -> ValidatedM1ScenarioSweep:
    """Check artifact identity, scenario statuses, array alignment and finite successes."""

    destination = Path(directory).resolve()
    arrays_path = destination / "m1-scenarios.npz"
    figure_path = destination / "m1-scenarios.png"
    manifest_path = destination / "m1-scenarios.manifest.json"
    payload: Any = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("schema_version") not in {"1.0.0", "1.1.0"}:
        raise ValueError("M1 scenario manifest schema is invalid")
    has_differences = payload["schema_version"] == "1.1.0"
    if payload.get("status") != "simulation_assumptions_only":
        raise ValueError("M1 scenario artifact cannot imply experimental validation")
    hash_values = [payload.get("config_file_sha256")]
    inputs = payload.get("input_files")
    if not isinstance(inputs, list) or len(inputs) != 4 or any(
        not isinstance(item, dict)
        or not isinstance(item.get("label"), str)
        or not isinstance(item.get("path"), str)
        or not isinstance(item.get("sha256"), str)
        for item in inputs
    ):
        raise ValueError("M1 scenario input identities are invalid")
    if {item["label"] for item in inputs} != {
        "preview_config", "atomic_snapshot", "line_selection", "instrument_config"
    }:
        raise ValueError("M1 scenario input labels are invalid")
    hash_values.extend(item["sha256"] for item in inputs)
    if any(
        not isinstance(value, str) or re.fullmatch(r"sha256:[0-9a-f]{64}", value) is None
        for value in hash_values
    ):
        raise ValueError("M1 scenario source hashes are invalid")
    source_records = payload.get("atomic_sources")
    if not isinstance(source_records, list) or not source_records:
        raise ValueError("M1 scenario atomic provenance is missing")
    for record in source_records:
        SourceRecord.model_validate(record)
    if file_sha256(arrays_path) != payload.get("arrays_file_sha256"):
        raise ValueError("M1 scenario arrays hash does not match manifest")
    if file_sha256(figure_path) != payload.get("figure_file_sha256"):
        raise ValueError("M1 scenario figure hash does not match manifest")
    config = M1ScenarioSweepConfig.model_validate(payload.get("config"))
    if has_differences and payload.get("comparison_reference_scenario_id") != (
        config.scenarios[0].scenario_id
    ):
        raise ValueError("M1 scenario comparison reference does not match config")
    rows = payload.get("scenario_rows")
    if (
        not isinstance(rows, list) or len(rows) != len(config.scenarios)
        or any(not isinstance(row, dict) for row in rows)
    ):
        raise ValueError("M1 scenario records do not match config")
    statuses = [row.get("status") if isinstance(row, dict) else None for row in rows]
    if any(status not in {"success", "qc_failed", "model_failed"} for status in statuses):
        raise ValueError("M1 scenario status is invalid")
    if [row.get("scenario_id") for row in rows] != [
        scenario.scenario_id for scenario in config.scenarios
    ]:
        raise ValueError("M1 scenario record order does not match config")
    status_counts = {
        status: statuses.count(status) for status in ("success", "qc_failed", "model_failed")
    }
    if payload.get("scenario_status_counts") != status_counts:
        raise ValueError("M1 scenario status counts do not match records")
    transition_ids = payload.get("transition_ids")
    if (
        not isinstance(transition_ids, list) or not transition_ids
        or any(not isinstance(value, str) or not value for value in transition_ids)
        or len(transition_ids) != len(set(transition_ids))
    ):
        raise ValueError("M1 scenario transition IDs are missing")
    with np.load(arrays_path, allow_pickle=False) as arrays:
        expected_fields = {
            "pixel_centers_m", "line_centers_m", "expected_linear_counts",
            "detector_counts", "line_radiance_W_m2_sr", "success_mask",
        }
        if has_differences:
            expected_fields.add("delta_signal_counts")
        if set(arrays.files) != expected_fields:
            raise ValueError("M1 scenario array fields are invalid")
        pixel = arrays["pixel_centers_m"]
        line = arrays["line_centers_m"]
        expected = arrays["expected_linear_counts"]
        counts = arrays["detector_counts"]
        radiance = arrays["line_radiance_W_m2_sr"]
        mask = arrays["success_mask"]
        delta = arrays["delta_signal_counts"] if has_differences else None
        n = len(config.scenarios)
        if (
            pixel.ndim != 1 or pixel.size < 2 or line.shape != (len(transition_ids),)
            or expected.shape != (n, pixel.size) or counts.shape != expected.shape
            or radiance.shape != (n, line.size) or mask.shape != (n,)
            or (delta is not None and delta.shape != expected.shape)
            or mask.dtype != np.dtype("bool")
        ):
            raise ValueError("M1 scenario array shapes are inconsistent")
        if (
            not np.all(np.isfinite(pixel)) or not np.all(np.diff(pixel) > 0.0)
            or not np.all(np.isfinite(line)) or not np.all(line > 0.0)
            or any(bool(mask[index]) != (status == "success")
                   for index, status in enumerate(statuses))
        ):
            raise ValueError("M1 scenario coordinates or success mask are invalid")
        for index, status in enumerate(statuses):
            values = (expected[index], counts[index], radiance[index])
            if status == "success":
                if any(not np.all(np.isfinite(value)) or np.any(value < 0.0)
                       for value in values):
                    raise ValueError("successful M1 scenario arrays must be finite and nonnegative")
            elif any(not np.isnan(value).all() for value in values):
                raise ValueError("failed M1 scenario arrays must remain explicitly unavailable")
        if has_differences:
            assert delta is not None
            dark = payload.get("dark_counts_per_pixel")
            if (
                isinstance(dark, bool) or not isinstance(dark, (int, float))
                or not np.isfinite(dark) or dark < 0.0
            ):
                raise ValueError("M1 scenario dark-count reference is invalid")
            reference = np.maximum(expected[0] - dark, 0.0)
            reference_total = float(np.sum(reference))
            reference_available = statuses[0] == "success" and reference_total > 0.0
            for index, status in enumerate(statuses):
                row = rows[index]
                signal = np.maximum(expected[index] - dark, 0.0)
                signal_total = float(np.sum(signal))
                if status != "success" or (reference_available and signal_total <= 0.0):
                    comparison_status = "scenario_unavailable"
                elif not reference_available:
                    comparison_status = "reference_unavailable"
                else:
                    comparison_status = "compared"
                if row.get("comparison_status") != comparison_status:
                    raise ValueError("M1 scenario comparison status is inconsistent")
                metrics = (
                    "relative_l1_difference", "peak_absolute_difference_counts",
                    "shape_total_variation",
                )
                if comparison_status != "compared":
                    if not np.isnan(delta[index]).all() or any(
                        row.get(metric) is not None for metric in metrics
                    ):
                        raise ValueError("unavailable M1 scenario difference must remain NaN")
                    continue
                difference = signal - reference
                if not np.all(np.isfinite(delta[index])) or not np.allclose(
                    delta[index], difference, rtol=1e-12, atol=1e-12
                ):
                    raise ValueError("M1 scenario difference array does not match spectra")
                calculated = (
                    float(np.sum(np.abs(difference)) / reference_total),
                    float(np.max(np.abs(difference))),
                    float(0.5 * np.sum(np.abs(
                        signal / signal_total - reference / reference_total
                    ))),
                )
                for metric, value in zip(metrics, calculated, strict=True):
                    stored = row.get(metric)
                    if (
                        isinstance(stored, bool) or not isinstance(stored, (int, float))
                        or not np.isfinite(stored)
                        or not np.isclose(stored, value, rtol=1e-12, atol=1e-12)
                    ):
                        raise ValueError(f"M1 scenario {metric} does not match spectra")
    return ValidatedM1ScenarioSweep(
        sweep_id=config.sweep_id,
        scenario_count=len(config.scenarios),
        status_counts=status_counts,
        manifest_file_sha256=file_sha256(manifest_path),
    )

"""Pre-experiment M1 line-spectrum preview from explicit, hash-bound simulation inputs."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from numpy.typing import NDArray
from pydantic import Field, model_validator

from arspectwin import __version__
from arspectwin.atomic import (
    LoadedAtomicSnapshot,
    file_sha256,
    load_atomic_snapshot,
    load_line_selection,
    match_line_selection,
)
from arspectwin.instrument import (
    GeneralSpectrometerObservation,
    LoadedGeneralSpectrometerModel,
    load_general_spectrometer_config,
    simulate_general_spectrometer,
)
from arspectwin.schemas import SourceRecord, StrictModel, Transition
from arspectwin.simulate.grid_convergence import (
    M1GridConvergenceAudit,
    M1GridConvergenceError,
    run_m1_source_grid_convergence,
)
from arspectwin.spectra import AtomicM1Spectrum, atomic_m1_spectrum

FloatArray = NDArray[np.float64]


class M1SimulationPreviewConfig(StrictModel):
    """Explicit M1 and plotting assumptions; none are inferred from experimental data."""

    schema_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    preview_id: str = Field(min_length=1)
    validation_status: str = Field(min_length=1)
    source_wavelength_min_nm: float = Field(gt=0.0)
    source_wavelength_max_nm: float = Field(gt=0.0)
    source_grid_points: int = Field(ge=3, le=2_000_001)
    plot_wavelength_min_nm: float = Field(gt=0.0)
    plot_wavelength_max_nm: float = Field(gt=0.0)
    excitation_temperature_eV: float = Field(gt=0.0)
    total_upper_column_density_m2: float = Field(gt=0.0)
    intrinsic_gaussian_sigma_m: float = Field(gt=0.0)
    intrinsic_lorentz_hwhm_m: float = Field(ge=0.0)
    max_ilsf_truncated_mass_fraction: float | None = None
    grid_convergence_relative_tolerance: float | None = None
    max_grid_refinements: int = Field(default=0, ge=0, le=8)

    @model_validator(mode="after")
    def finite_increasing_domains(self) -> M1SimulationPreviewConfig:
        numerical = (
            self.source_wavelength_min_nm,
            self.source_wavelength_max_nm,
            self.plot_wavelength_min_nm,
            self.plot_wavelength_max_nm,
            self.excitation_temperature_eV,
            self.total_upper_column_density_m2,
            self.intrinsic_gaussian_sigma_m,
            self.intrinsic_lorentz_hwhm_m,
        )
        if not np.all(np.isfinite(numerical)):
            raise ValueError("M1 preview parameters and wavelength bounds must be finite")
        if self.source_wavelength_max_nm <= self.source_wavelength_min_nm:
            raise ValueError("M1 preview source wavelength bounds must increase")
        if self.max_ilsf_truncated_mass_fraction is not None and (
            not np.isfinite(self.max_ilsf_truncated_mass_fraction)
            or not 0.0 < self.max_ilsf_truncated_mass_fraction < 1.0
        ):
            raise ValueError("M1 preview max ILSF truncated mass must lie between zero and one")
        if self.grid_convergence_relative_tolerance is None:
            if self.max_grid_refinements != 0:
                raise ValueError("M1 preview refinements require a grid convergence tolerance")
        elif (
            not np.isfinite(self.grid_convergence_relative_tolerance)
            or not 0.0 < self.grid_convergence_relative_tolerance < 1.0
            or self.max_grid_refinements < 1
        ):
            raise ValueError("M1 preview grid convergence requires a valid tolerance and cap")
        if self.plot_wavelength_max_nm <= self.plot_wavelength_min_nm:
            raise ValueError("M1 preview plot wavelength bounds must increase")
        if (
            self.plot_wavelength_min_nm < self.source_wavelength_min_nm
            or self.plot_wavelength_max_nm > self.source_wavelength_max_nm
        ):
            raise ValueError("M1 preview plot range must lie inside the source grid")
        return self


@dataclass(frozen=True)
class LoadedM1SimulationPreviewConfig:
    config: M1SimulationPreviewConfig
    path: Path
    file_hash: str


@dataclass(frozen=True)
class M1SimulationPreview:
    config: LoadedM1SimulationPreviewConfig
    atomic: LoadedAtomicSnapshot
    selection_path: Path
    selection_file_hash: str
    selection_id: str
    selection_review_status: str
    selected_transitions: tuple[Transition, ...]
    instrument: LoadedGeneralSpectrometerModel
    intrinsic: AtomicM1Spectrum
    detector: GeneralSpectrometerObservation
    grid_convergence: M1GridConvergenceAudit | None


@dataclass(frozen=True)
class WrittenM1SimulationPreview:
    output_directory: Path
    arrays_path: Path
    figure_path: Path
    manifest_path: Path
    arrays_file_hash: str
    figure_file_hash: str


@dataclass(frozen=True)
class ValidatedM1SimulationPreviewArtifact:
    """Static integrity result, not physical or experimental validation."""

    preview_id: str
    source_grid_points: int
    pixel_count: int
    selected_line_count: int
    manifest_file_hash: str
    arrays_file_hash: str
    figure_file_hash: str


def load_m1_simulation_preview_config(path: str | Path) -> LoadedM1SimulationPreviewConfig:
    """Read one strictly versioned preview config and its actual file identity."""

    file_path = Path(path).resolve()
    with file_path.open("r", encoding="utf-8") as stream:
        payload: Any = yaml.safe_load(stream)
    if not isinstance(payload, dict):
        raise ValueError("M1 preview config must be a YAML mapping")
    return LoadedM1SimulationPreviewConfig(
        config=M1SimulationPreviewConfig.model_validate(payload),
        path=file_path,
        file_hash=file_sha256(file_path),
    )


def build_m1_simulation_preview(
    preview_config_path: str | Path,
    atomic_snapshot_path: str | Path,
    line_selection_path: str | Path,
    instrument_config_path: str | Path,
) -> M1SimulationPreview:
    """Build deterministic intrinsic and generic-instrument spectra without fabricated inputs."""

    loaded_config = load_m1_simulation_preview_config(preview_config_path)
    atomic = load_atomic_snapshot(atomic_snapshot_path)
    selection_file = Path(line_selection_path).resolve()
    selection = load_line_selection(selection_file)
    selection_hash = file_sha256(selection_file)
    transitions = match_line_selection(atomic.snapshot, selection)
    instrument = load_general_spectrometer_config(instrument_config_path)
    if not instrument.config.simulation_assumption_only:
        raise ValueError("M1 preview requires a simulation-assumption-only instrument model")
    media = {transition.wavelength_medium for transition in transitions}
    if len(media) != 1 or next(iter(media)) != instrument.model.wavelength_medium:
        raise ValueError("M1 preview line and instrument wavelength medium do not match")

    config = loaded_config.config
    wavelength = np.linspace(
        config.source_wavelength_min_nm * 1e-9,
        config.source_wavelength_max_nm * 1e-9,
        config.source_grid_points,
        dtype=np.float64,
    )
    model = instrument.model
    if wavelength[0] > model.pixel_edges_m[0] or wavelength[-1] < model.pixel_edges_m[-1]:
        raise ValueError("M1 preview source grid must cover all detector pixel edges")
    calibration_lower = max(model.ilsf_wavelength_m[0], model.response_wavelength_m[0])
    calibration_upper = min(model.ilsf_wavelength_m[-1], model.response_wavelength_m[-1])
    tolerance = 32.0 * np.finfo(np.float64).eps * max(
        abs(calibration_lower), abs(calibration_upper)
    )
    if (
        wavelength[0] < calibration_lower - tolerance
        or wavelength[-1] > calibration_upper + tolerance
    ):
        raise ValueError("M1 preview source grid extends beyond instrument assumption curves")
    if any(
        not (wavelength[0] < transition.wavelength_nm * 1e-9 < wavelength[-1])
        for transition in transitions
    ):
        raise ValueError("M1 preview selected line center lies outside source grid")

    def evaluate_grid(
        grid_m: FloatArray,
    ) -> tuple[AtomicM1Spectrum, GeneralSpectrometerObservation]:
        source = atomic_m1_spectrum(
            atomic.snapshot,
            transitions,
            grid_m,
            excitation_temperature_eV=config.excitation_temperature_eV,
            total_upper_column_density_m2=config.total_upper_column_density_m2,
            gaussian_sigma_m=config.intrinsic_gaussian_sigma_m,
            lorentz_hwhm_m=config.intrinsic_lorentz_hwhm_m,
            wavelength_medium=model.wavelength_medium,
        )
        counts = simulate_general_spectrometer(
            source.wavelength_m,
            source.spectral_density_W_m2_sr_m,
            model,
            rng=None,
            cosmic_ray_probability=0.0,
            max_ilsf_truncated_mass_fraction=config.max_ilsf_truncated_mass_fraction,
            wavelength_medium=model.wavelength_medium,
        )
        return source, counts

    intrinsic, detector = evaluate_grid(wavelength)
    grid_convergence: M1GridConvergenceAudit | None = None
    if config.grid_convergence_relative_tolerance is not None:
        grid_convergence = run_m1_source_grid_convergence(
            wavelength,
            intrinsic,
            detector,
            evaluate_grid,
            relative_tolerance=config.grid_convergence_relative_tolerance,
            minimum_required_resolution_m=min(
                config.intrinsic_gaussian_sigma_m,
                float(np.min(model.ilsf_fwhm_m)) / 4.0,
            ),
            maximum_refinements=config.max_grid_refinements,
            dark_counts=model.dark_rate_counts_s * model.exposure_s,
        )
        if grid_convergence.status != "converged":
            raise M1GridConvergenceError(grid_convergence)
        intrinsic = grid_convergence.final_intrinsic
        detector = grid_convergence.final_detector
    for path, expected in (
        (loaded_config.path, loaded_config.file_hash),
        (atomic.path, atomic.file_hash),
        (selection_file, selection_hash),
        (instrument.path, instrument.file_hash),
    ):
        if file_sha256(path) != expected:
            raise ValueError(f"M1 preview input changed during simulation: {path.name}")
    return M1SimulationPreview(
        config=loaded_config,
        atomic=atomic,
        selection_path=selection_file,
        selection_file_hash=selection_hash,
        selection_id=selection.selection_id,
        selection_review_status=selection.review_status,
        selected_transitions=transitions,
        instrument=instrument,
        intrinsic=intrinsic,
        detector=detector,
        grid_convergence=grid_convergence,
    )


def _render_m1_simulation_preview(preview: M1SimulationPreview, figure_path: Path) -> None:
    """Render SI-derived spectra in readable nm units without a notebook-only algorithm."""

    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    config = preview.config.config
    figure = Figure(figsize=(11.0, 7.0), layout="constrained")
    FigureCanvasAgg(figure)
    intrinsic_axis, detector_axis = figure.subplots(2, 1, sharex=True)
    source_nm = preview.intrinsic.wavelength_m * 1e9
    density_per_nm = preview.intrinsic.spectral_density_W_m2_sr_m * 1e-9
    pixel_nm = preview.detector.pixel_centers_m * 1e9
    intrinsic_axis.plot(source_nm, density_per_nm, color="#2864a5", linewidth=1.0)
    for transition in preview.selected_transitions:
        intrinsic_axis.axvline(
            transition.wavelength_nm, color="#777777", linewidth=0.55, alpha=0.3
        )
    intrinsic_axis.set_ylabel("Intrinsic radiance density\n(W m$^{-2}$ sr$^{-1}$ nm$^{-1}$)")
    intrinsic_axis.set_title("M1 selected-line spectrum — explicit simulation assumptions")
    intrinsic_axis.grid(True, alpha=0.2)
    intrinsic_axis.text(
        0.985, 0.95,
        "Simulation only; not measured or calibrated\n"
        "Excitation temperature is not electron temperature",
        transform=intrinsic_axis.transAxes, ha="right", va="top", fontsize=9,
        color="#8a3b12",
    )
    detector_axis.plot(
        pixel_nm, preview.detector.counts,
        color="#2864a5", linewidth=1.0,
    )
    detector_axis.set_ylabel("Deterministic digitized counts per pixel")
    detector_axis.set_xlabel(
        f"{preview.instrument.model.wavelength_medium.value.capitalize()} wavelength (nm)"
    )
    detector_axis.grid(True, alpha=0.2)
    detector_axis.set_xlim(config.plot_wavelength_min_nm, config.plot_wavelength_max_nm)
    figure.savefig(figure_path, dpi=170)


def write_m1_simulation_preview(
    preview: M1SimulationPreview,
    output_directory: str | Path,
) -> WrittenM1SimulationPreview:
    """Write a non-overwriting NPZ, viewable PNG and provenance/hash manifest."""

    for path, expected in (
        (preview.config.path, preview.config.file_hash),
        (preview.atomic.path, preview.atomic.file_hash),
        (preview.selection_path, preview.selection_file_hash),
        (preview.instrument.path, preview.instrument.file_hash),
    ):
        if file_sha256(path) != expected:
            raise ValueError(f"M1 preview input source hash changed: {path.name}")
    audit_payload = (
        None if preview.grid_convergence is None
        else preview.grid_convergence.manifest_record()
    )
    json.dumps(audit_payload, allow_nan=False)
    directory = Path(output_directory).resolve()
    if directory.exists():
        raise FileExistsError(f"refusing to overwrite existing preview artifact: {directory}")
    directory.mkdir(parents=True, exist_ok=False)
    arrays_path = directory / "spectrum-preview.npz"
    figure_path = directory / "spectrum-preview.png"
    manifest_path = directory / "spectrum-preview.manifest.json"
    np.savez_compressed(
        arrays_path,
        source_wavelength_m=preview.intrinsic.wavelength_m,
        intrinsic_spectral_density_W_m2_sr_m=preview.intrinsic.spectral_density_W_m2_sr_m,
        selected_line_wavelength_m=np.array(
            [transition.wavelength_nm * 1e-9 for transition in preview.selected_transitions]
        ),
        integrated_line_radiance_W_m2_sr=preview.intrinsic.integrated_line_radiance_W_m2_sr,
        pixel_centers_m=preview.detector.pixel_centers_m,
        expected_linear_counts=preview.detector.expected_linear_counts,
        detector_counts=preview.detector.counts,
        saturated_mask=preview.detector.saturated_mask,
        bad_pixel_mask=preview.detector.bad_pixel_mask,
        cosmic_ray_mask=preview.detector.cosmic_ray_mask,
    )
    _render_m1_simulation_preview(preview, figure_path)
    arrays_hash = file_sha256(arrays_path)
    figure_hash = file_sha256(figure_path)
    config = preview.config.config
    manifest = {
        "schema_version": "1.2.0",
        "preview_id": config.preview_id,
        "status": "simulation_assumptions_only",
        "validation_status": config.validation_status,
        "software_version": __version__,
        "atomic_snapshot_id": preview.atomic.snapshot.snapshot_id,
        "atomic_snapshot_file_sha256": preview.atomic.file_hash,
        "atomic_source_records": [
            source.model_dump(mode="json") for source in preview.atomic.snapshot.sources
        ],
        "line_selection_id": preview.selection_id,
        "line_selection_review_status": preview.selection_review_status,
        "line_selection_file_sha256": preview.selection_file_hash,
        "instrument_model_id": preview.instrument.model.model_id,
        "instrument_config_file_sha256": preview.instrument.file_hash,
        "preview_config_file_sha256": preview.config.file_hash,
        "wavelength_medium": preview.instrument.model.wavelength_medium.value,
        "assumptions": {
            "excitation_temperature_eV": config.excitation_temperature_eV,
            "total_upper_column_density_m2": config.total_upper_column_density_m2,
            "intrinsic_gaussian_sigma_m": config.intrinsic_gaussian_sigma_m,
            "intrinsic_lorentz_hwhm_m": config.intrinsic_lorentz_hwhm_m,
            "max_ilsf_truncated_mass_fraction": config.max_ilsf_truncated_mass_fraction,
            "curve_out_of_bounds_policy": (
                preview.instrument.model.curve_out_of_bounds_policy
            ),
            "source_wavelength_min_nm": config.source_wavelength_min_nm,
            "source_wavelength_max_nm": config.source_wavelength_max_nm,
            "initial_source_grid_points": config.source_grid_points,
            "source_grid_points": int(preview.intrinsic.wavelength_m.size),
            "grid_convergence_relative_tolerance": (
                config.grid_convergence_relative_tolerance
            ),
            "max_grid_refinements": config.max_grid_refinements,
            "plot_wavelength_min_nm": config.plot_wavelength_min_nm,
            "plot_wavelength_max_nm": config.plot_wavelength_max_nm,
        },
        "selected_transition_ids": [
            transition.transition_id for transition in preview.selected_transitions
        ],
        "stochastic_detector_enabled": False,
        "grid_convergence": audit_payload,
        "spectral_throughput_audit": preview.detector.spectral_throughput_audit.manifest_record(),
        "saturated_pixel_count": int(np.count_nonzero(preview.detector.saturated_mask)),
        "bad_pixel_count": int(np.count_nonzero(preview.detector.bad_pixel_mask)),
        "arrays_file_sha256": arrays_hash,
        "figure_file_sha256": figure_hash,
    }
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return WrittenM1SimulationPreview(
        output_directory=directory,
        arrays_path=arrays_path,
        figure_path=figure_path,
        manifest_path=manifest_path,
        arrays_file_hash=arrays_hash,
        figure_file_hash=figure_hash,
    )


def validate_m1_simulation_preview_artifact(
    output_directory: str | Path,
) -> ValidatedM1SimulationPreviewArtifact:
    """Verify stored identities, figure/array hashes and numerical array alignment."""

    directory = Path(output_directory).resolve()
    arrays_path = directory / "spectrum-preview.npz"
    figure_path = directory / "spectrum-preview.png"
    manifest_path = directory / "spectrum-preview.manifest.json"
    with manifest_path.open("r", encoding="utf-8") as stream:
        payload: Any = json.load(stream)
    if not isinstance(payload, dict):
        raise ValueError("M1 preview manifest must be a JSON object")
    schema_version = payload.get("schema_version")
    if schema_version not in {"1.0.0", "1.1.0", "1.2.0"}:
        raise ValueError("unsupported M1 preview manifest schema")
    if payload.get("status") != "simulation_assumptions_only":
        raise ValueError("M1 preview manifest status cannot imply experimental validation")
    if payload.get("stochastic_detector_enabled") is not False:
        raise ValueError("M1 preview deterministic detector switch is inconsistent")
    if file_sha256(arrays_path) != payload.get("arrays_file_sha256"):
        raise ValueError("M1 preview arrays hash does not match manifest")
    if file_sha256(figure_path) != payload.get("figure_file_sha256"):
        raise ValueError("M1 preview figure hash does not match manifest")
    identity_keys = (
        "atomic_snapshot_file_sha256",
        "line_selection_file_sha256",
        "instrument_config_file_sha256",
        "preview_config_file_sha256",
    )
    if any(
        not isinstance(payload.get(key), str)
        or re.fullmatch(r"sha256:[0-9a-f]{64}", payload[key]) is None
        for key in identity_keys
    ):
        raise ValueError("M1 preview manifest lacks source SHA-256 identities")
    source_records = payload.get("atomic_source_records")
    if not isinstance(source_records, list) or not source_records:
        raise ValueError("M1 preview manifest lacks atomic source provenance")
    for source in source_records:
        SourceRecord.model_validate(source)
    transition_ids = payload.get("selected_transition_ids")
    if not isinstance(transition_ids, list) or not transition_ids or any(
        not isinstance(value, str) or not value for value in transition_ids
    ):
        raise ValueError("M1 preview manifest needs selected transition IDs")
    if len(set(transition_ids)) != len(transition_ids):
        raise ValueError("M1 preview manifest has duplicate selected transitions")
    with np.load(arrays_path, allow_pickle=False) as arrays:
        names = {
            "source_wavelength_m",
            "intrinsic_spectral_density_W_m2_sr_m",
            "selected_line_wavelength_m",
            "integrated_line_radiance_W_m2_sr",
            "pixel_centers_m",
            "expected_linear_counts",
            "detector_counts",
            "saturated_mask",
            "bad_pixel_mask",
            "cosmic_ray_mask",
        }
        if set(arrays.files) != names:
            raise ValueError("M1 preview arrays have missing or unrecognized fields")
        source = arrays["source_wavelength_m"]
        density = arrays["intrinsic_spectral_density_W_m2_sr_m"]
        line_centers = arrays["selected_line_wavelength_m"]
        line_radiance = arrays["integrated_line_radiance_W_m2_sr"]
        pixels = arrays["pixel_centers_m"]
        expected = arrays["expected_linear_counts"]
        counts = arrays["detector_counts"]
        masks = tuple(arrays[name] for name in (
            "saturated_mask", "bad_pixel_mask", "cosmic_ray_mask"
        ))
        if (
            source.ndim != 1 or source.size < 3 or density.shape != source.shape
            or pixels.ndim != 1 or pixels.size < 2
            or expected.shape != pixels.shape or counts.shape != pixels.shape
            or line_centers.shape != (len(transition_ids),)
            or line_radiance.shape != line_centers.shape
            or any(mask.shape != pixels.shape or mask.dtype != np.dtype("bool")
                   for mask in masks)
        ):
            raise ValueError("M1 preview numerical array shapes or masks are inconsistent")
        numerical = (source, density, line_centers, line_radiance, pixels, expected, counts)
        if any(not np.all(np.isfinite(value)) for value in numerical):
            raise ValueError("M1 preview numerical arrays must be finite")
        if (
            np.any(np.diff(source) <= 0.0) or np.any(np.diff(pixels) <= 0.0)
            or np.any(source <= 0.0) or np.any(line_centers <= 0.0)
            or np.any(density < 0.0) or np.any(line_radiance < 0.0)
            or np.any(expected < 0.0) or np.any(counts < 0.0)
            or np.any(line_centers <= source[0]) or np.any(line_centers >= source[-1])
            or np.any(pixels <= source[0]) or np.any(pixels >= source[-1])
        ):
            raise ValueError("M1 preview numerical array values or coordinate order are invalid")
        if (
            int(np.count_nonzero(masks[0])) != payload.get("saturated_pixel_count")
            or int(np.count_nonzero(masks[1])) != payload.get("bad_pixel_count")
        ):
            raise ValueError("M1 preview detector mask counts do not match manifest")
        source_points = int(source.size)
        pixel_count = int(pixels.size)
        source_integral = float(np.trapezoid(density, source))
        expected_total = float(np.sum(expected))
    throughput = payload.get("spectral_throughput_audit")
    if schema_version in {"1.1.0", "1.2.0"}:
        expected_keys = {
            "source_spectral_integral_W_m2_sr",
            "response_weighted_spectral_integral_W_m2_sr",
            "broadened_spectral_integral_W_m2_sr",
            "detector_band_spectral_integral_W_m2_sr",
            "response_weighted_to_source_ratio",
            "ilsf_retained_fraction",
            "detector_band_retained_fraction",
            "expected_signal_counts_sum",
            "expected_dark_counts_sum",
            "expected_total_counts_sum",
        }
        if not isinstance(throughput, dict) or set(throughput) != expected_keys:
            raise ValueError("M1 preview spectral-throughput audit fields are invalid")
        scalar_keys = expected_keys - {
            "response_weighted_to_source_ratio",
            "ilsf_retained_fraction",
            "detector_band_retained_fraction",
        }
        if any(
            isinstance(throughput[key], bool)
            or not isinstance(throughput[key], (int, float))
            or not np.isfinite(throughput[key])
            or throughput[key] < 0.0
            for key in scalar_keys
        ):
            raise ValueError("M1 preview spectral-throughput audit values are invalid")
        for key in expected_keys - scalar_keys:
            value = throughput[key]
            if value is not None and (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not np.isfinite(value)
                or value < 0.0
            ):
                raise ValueError("M1 preview spectral-throughput audit ratios are invalid")
        recorded_source = throughput["source_spectral_integral_W_m2_sr"]
        recorded_signal = throughput["expected_signal_counts_sum"]
        recorded_dark = throughput["expected_dark_counts_sum"]
        recorded_total = throughput["expected_total_counts_sum"]
        if (
            not np.isclose(recorded_source, source_integral, rtol=1e-12, atol=0.0)
            or not np.isclose(recorded_signal + recorded_dark, recorded_total, rtol=1e-12)
            or not np.isclose(recorded_total, expected_total, rtol=1e-12, atol=0.0)
        ):
            raise ValueError("M1 preview spectral-throughput audit is inconsistent")
    elif throughput is not None:
        raise ValueError("legacy M1 preview schema cannot contain a throughput audit")
    assumptions = payload.get("assumptions")
    if not isinstance(assumptions, dict) or assumptions.get("source_grid_points") != source_points:
        raise ValueError("M1 preview source-grid identity does not match manifest")
    if schema_version == "1.2.0" and assumptions.get("curve_out_of_bounds_policy") not in {
        "error",
        "constant_endpoint",
    }:
        raise ValueError("M1 preview curve out-of-bounds policy is invalid")
    convergence = payload.get("grid_convergence")
    if convergence is not None:
        if not isinstance(convergence, dict) or convergence.get("status") != "converged":
            raise ValueError("M1 preview grid-convergence status is invalid")
        records = convergence.get("records")
        tolerance = convergence.get("relative_tolerance")
        initial_points = assumptions.get("initial_source_grid_points")
        if (
            not isinstance(records, list)
            or len(records) < 2
            or not isinstance(records[0], dict)
            or not isinstance(records[-1], dict)
            or not isinstance(initial_points, int)
            or records[0].get("source_grid_points") != initial_points
            or records[-1].get("source_grid_points") != source_points
            or tolerance != assumptions.get("grid_convergence_relative_tolerance")
            or not isinstance(tolerance, (int, float))
            or not np.isfinite(tolerance)
            or not 0.0 < tolerance < 1.0
        ):
            raise ValueError("M1 preview grid-convergence records do not match saved grid")
        if any(
            not isinstance(record, dict)
            or record.get("refinement_level") != index
            or record.get("source_grid_points") != 2**index * (initial_points - 1) + 1
            for index, record in enumerate(records)
        ):
            raise ValueError("M1 preview grid-convergence refinement sequence is invalid")
        final_record = records[-1]
        final_l1 = final_record.get("relative_l1_signal_count_difference")
        final_peak = final_record.get("maximum_pixel_difference_over_peak_signal")
        if (
            final_record.get("status") != "evaluated"
            or final_record.get("resolution_ok") is not True
            or final_record.get("reason_code") is not None
            or not isinstance(final_l1, (int, float))
            or not isinstance(final_peak, (int, float))
            or not np.isfinite(final_l1)
            or not np.isfinite(final_peak)
            or final_l1 < 0.0
            or final_peak < 0.0
            or final_l1 > tolerance
            or final_peak > tolerance
        ):
            raise ValueError("M1 preview final grid does not meet its recorded count tolerance")
    elif assumptions.get("grid_convergence_relative_tolerance") is not None:
        raise ValueError("M1 preview requested convergence but has no audit record")
    tail_limit = assumptions.get("max_ilsf_truncated_mass_fraction")
    if tail_limit is not None and (
        isinstance(tail_limit, bool)
        or not isinstance(tail_limit, (int, float))
        or not np.isfinite(tail_limit)
        or not 0.0 < tail_limit < 1.0
    ):
        raise ValueError("M1 preview ILSF truncated-mass assumption is invalid")
    preview_id = payload.get("preview_id")
    if not isinstance(preview_id, str) or not preview_id:
        raise ValueError("M1 preview manifest needs a preview ID")
    return ValidatedM1SimulationPreviewArtifact(
        preview_id=preview_id,
        source_grid_points=source_points,
        pixel_count=pixel_count,
        selected_line_count=len(transition_ids),
        manifest_file_hash=file_sha256(manifest_path),
        arrays_file_hash=file_sha256(arrays_path),
        figure_file_hash=file_sha256(figure_path),
    )

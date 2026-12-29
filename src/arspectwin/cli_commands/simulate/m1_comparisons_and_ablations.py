"""M1 comparison, ablation, audit, and summary CLI commands."""

from __future__ import annotations

import math
from pathlib import Path

import typer
from pydantic import ValidationError

from arspectwin.atomic import (
    file_sha256,
)
from arspectwin.cli_commands.apps import simulate_app
from arspectwin.identifiability.m1_response_background_directions import (
    build_m1_response_background_directions,
    validate_m1_response_background_directions,
    write_m1_response_background_directions,
)
from arspectwin.infer.m1_background_ablation import (
    run_m1_background_ablation,
    validate_m1_background_ablation,
    write_m1_background_ablation,
)
from arspectwin.infer.m1_background_shape_mismatch import (
    build_m1_background_shape_mismatch,
    validate_m1_background_shape_mismatch,
    write_m1_background_shape_mismatch,
)
from arspectwin.infer.m1_electronics_sensitivity import (
    build_m1_electronics_sensitivity,
    validate_m1_electronics_sensitivity,
    write_m1_electronics_sensitivity,
)
from arspectwin.infer.m1_ilsf_width_identifiability import (
    build_m1_ilsf_width_identifiability,
    validate_m1_ilsf_width_identifiability,
    write_m1_ilsf_width_identifiability,
)
from arspectwin.infer.m1_joint_backend_audit import (
    audit_m1_joint_backend,
    validate_m1_joint_backend_audit,
    write_m1_joint_backend_audit,
)
from arspectwin.infer.m1_pixel_sampling_comparison import (
    build_m1_pixel_sampling_comparison,
    validate_m1_pixel_sampling_comparison,
    write_m1_pixel_sampling_comparison,
)
from arspectwin.infer.m1_resolution_comparison import (
    build_m1_resolution_comparison,
    validate_m1_resolution_comparison,
    write_m1_resolution_comparison,
)
from arspectwin.infer.m1_response_tilt_mismatch import (
    build_m1_response_tilt_mismatch,
    validate_m1_response_tilt_mismatch,
    write_m1_response_tilt_mismatch,
)
from arspectwin.infer.m1_response_tilt_sweep import (
    build_m1_response_tilt_sweep,
    validate_m1_response_tilt_sweep,
    write_m1_response_tilt_sweep,
)
from arspectwin.infer.m1_source_background_exposure_sweep import (
    build_m1_source_background_exposure_sweep,
    validate_m1_source_background_exposure_sweep,
    write_m1_source_background_exposure_sweep,
)
from arspectwin.infer.m1_systematic_mismatch import (
    build_m1_systematic_mismatch,
    validate_m1_systematic_mismatch,
    write_m1_systematic_mismatch,
)
from arspectwin.learn.m1_branch_ablation import run_branch_ablation
from arspectwin.learn.m1_expanded_comparison import (
    run_expanded_comparison,
)
from arspectwin.simulate import (
    build_m1_band_ablation,
    build_m1_band_exposure_comparison,
    build_m1_exposure_tradeoff,
    build_m1_line_pixel_transfer,
    build_m1_scenario_shape_atlas,
    build_m1_simulation_preview,
    compare_m1_scenario_noise_exposures,
    compare_m1_scenario_shape_confusion,
    evaluate_m1_simulation_baseline,
    load_m1_scenario_sweep_config,
    run_m1_scenario_sweep,
    validate_m1_band_ablation,
    validate_m1_band_exposure_comparison,
    validate_m1_scenario_noise_exposure_report,
    validate_m1_scenario_shape_atlas,
    validate_m1_scenario_sweep_artifact,
    validate_m1_shape_confusion,
    write_m1_band_ablation,
    write_m1_band_exposure_comparison,
    write_m1_exposure_tradeoff,
    write_m1_line_pixel_transfer,
    write_m1_scenario_noise_exposure_report,
    write_m1_scenario_shape_atlas,
    write_m1_scenario_sweep,
    write_m1_shape_confusion,
    write_m1_simulation_baseline_audit,
)
from arspectwin.simulate.m1_ilsf_contrast import (
    build_m1_ilsf_contrast,
    validate_m1_ilsf_contrast,
    write_m1_ilsf_contrast,
)
from arspectwin.simulate.m1_ilsf_noisy_ensemble import (
    build_m1_ilsf_noisy_ensemble,
    validate_m1_ilsf_noisy_ensemble,
    write_m1_ilsf_noisy_ensemble,
)
from arspectwin.simulate.m1_source_continuum import (
    build_m1_source_continuum,
    validate_m1_source_continuum,
    write_m1_source_continuum,
)
from arspectwin.simulate.m1_width_background_exposures import (
    build_m1_width_background_exposures,
    validate_m1_width_background_exposures,
    write_m1_width_background_exposures,
)
from arspectwin.simulate.m1_width_batch_diagnostics import (
    build_m1_width_batch_diagnostics,
    validate_m1_width_batch_diagnostics,
    write_m1_width_batch_diagnostics,
)


@simulate_app.command("compare-m1-scenarios")
def compare_m1_scenarios(
    sweep_config_path: Path,
    preview_config_path: Path,
    atomic_snapshot_path: Path,
    line_selection_path: Path,
    instrument_config_path: Path,
    output_directory: Path,
) -> None:
    """Compare explicit M1 temperature, column-density and width assumptions."""

    try:
        config_hash = file_sha256(sweep_config_path)
        config = load_m1_scenario_sweep_config(sweep_config_path)
        preview = build_m1_simulation_preview(
            preview_config_path, atomic_snapshot_path, line_selection_path, instrument_config_path
        )
        sweep = run_m1_scenario_sweep(preview, config, config_file_sha256=config_hash)
        if file_sha256(sweep_config_path) != config_hash:
            raise ValueError("M1 scenario config changed during run")
        written = write_m1_scenario_sweep(sweep, output_directory)
        validated = validate_m1_scenario_sweep_artifact(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 scenario comparison blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"simulation assumptions only; scenarios: {validated.scenario_count}")
    typer.echo(f"status counts: {validated.status_counts}")
    typer.echo(f"figure: {written.figure_path}")
    typer.echo(f"arrays: {written.arrays_path}")
    typer.echo(f"manifest: {written.manifest_path}")
    if validated.status_counts["success"] == 0:
        raise typer.Exit(code=1)


@simulate_app.command("compare-m1-scenario-noise")
def compare_m1_scenario_noise(
    scenario_directory: Path,
    instrument_config_path: Path,
    output_json_path: Path,
    exposures_s: str = "0.01,0.1,1",
) -> None:
    """Compare saved M1 scenarios over assumed exposure and detector count noise."""

    try:
        exposure_axis = tuple(float(part.strip()) for part in exposures_s.split(","))
        report = compare_m1_scenario_noise_exposures(
            scenario_directory, instrument_config_path, exposures_s=exposure_axis
        )
        written = write_m1_scenario_noise_exposure_report(report, output_json_path)
        validated = validate_m1_scenario_noise_exposure_report(written)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 scenario noise comparison blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; noise-scaled distance is not detection probability")
    typer.echo(f"rows: {validated.row_count}; status counts: {validated.status_counts}")
    typer.echo(f"brightness profile statuses: {report.brightness_profile_status_counts}")
    typer.echo(f"report: {written}")


@simulate_app.command("map-m1-scenario-shape")
def map_m1_scenario_shape(
    noise_report_path: Path,
    scenario_directory: Path,
    instrument_config_path: Path,
    output_directory: Path,
    exposure_s: float = 0.1,
    window_fwhm: float = 3.0,
) -> None:
    """Locate profiled M1 scenario residuals on detector pixels and line neighborhoods."""

    try:
        atlas = build_m1_scenario_shape_atlas(
            noise_report_path,
            scenario_directory,
            instrument_config_path,
            exposure_s=exposure_s,
            window_fwhm=window_fwhm,
        )
        written = write_m1_scenario_shape_atlas(atlas, output_directory)
        validated = validate_m1_scenario_shape_atlas(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 scenario shape atlas blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; nearest-line regions are not unique line physics")
    typer.echo(f"scenarios: {validated.scenario_count}; profiled: {validated.profiled_count}")
    typer.echo(f"figure: {written.figure_path}")
    typer.echo(f"arrays: {written.arrays_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("ablate-m1-bands")
def ablate_m1_bands(atlas_directory: Path, output_directory: Path) -> None:
    """Refit M1 brightness after leaving out each exclusive line neighborhood."""

    try:
        ablation = build_m1_band_ablation(atlas_directory)
        written = write_m1_band_ablation(ablation, output_directory)
        validated = validate_m1_band_ablation(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 band ablation blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(
        "simulation assumptions only; removal effects are conditional on all retained pixels"
    )
    typer.echo(f"scenarios: {validated.scenario_count}; rows: {validated.row_count}")
    typer.echo(f"figure: {written.figure_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("compare-m1-band-exposures")
def compare_m1_band_exposures(
    output_directory: Path,
    ablation_directories: list[Path],
) -> None:
    """Compare matched leave-one-band-out results across assumed exposures."""

    try:
        comparison = build_m1_band_exposure_comparison(tuple(ablation_directories))
        written = write_m1_band_exposure_comparison(comparison, output_directory)
        validated = validate_m1_band_exposure_comparison(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 band exposure comparison blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; exposure-specific masks and noise are retained")
    typer.echo(
        f"exposures: {validated.exposure_count}; scenarios: {validated.scenario_count}; "
        f"rows: {validated.row_count}"
    )
    typer.echo(f"figure: {written.figure_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("compare-m1-shape-confusion")
def compare_m1_shape_confusion(
    noise_report_path: Path,
    scenario_directory: Path,
    instrument_config_path: Path,
    output_directory: Path,
    scenario_a: str,
    scenario_b: str,
) -> None:
    """Compare two M1 finite-scenario shape residuals with common weights and pixels."""

    try:
        report = compare_m1_scenario_shape_confusion(
            noise_report_path,
            scenario_directory,
            instrument_config_path,
            scenario_a,
            scenario_b,
        )
        written = write_m1_shape_confusion(report, output_directory)
        validated = validate_m1_shape_confusion(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 shape confusion blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; cosine is finite-scenario geometry, not precision")
    typer.echo(f"exposures: {validated.exposure_count}; compared: {validated.compared_count}")
    typer.echo(f"figure: {written.figure_path}")
    typer.echo(f"arrays: {written.arrays_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("compare-m1-source-continuum")
def compare_m1_source_continuum_command(
    background_directory: Path,
    output_directory: Path,
) -> None:
    """Propagate an assumed source continuum and compare the detector-count template."""

    try:
        result = build_m1_source_continuum(background_directory)
        written = write_m1_source_continuum(result, output_directory)
        validated = validate_m1_source_continuum(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 source continuum comparison blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; source continuum is not measured plasma emission")
    typer.echo(f"scenarios: {validated.row_count}; compared: {validated.compared_count}")
    typer.echo(f"arrays: {written.arrays_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("compare-m1-systematic-mismatch")
def compare_m1_systematic_mismatch_command(
    output_directory: Path,
    nominal_source_directory: Path,
    amplitude_reference_directory: Path,
    truth_source_directories: list[Path],
) -> None:
    """Compare noiseless source-slope or ILSF truth with a fixed nominal inverse."""

    try:
        result = build_m1_systematic_mismatch(
            nominal_source_directory,
            amplitude_reference_directory,
            truth_source_directories,
        )
        written = write_m1_systematic_mismatch(result, output_directory)
        validated = validate_m1_systematic_mismatch(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 systematic mismatch blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; noiseless mismatch is not experimental bias")
    typer.echo(f"cases: {validated.case_count}; paired rows: {validated.row_count}")
    typer.echo(f"arrays: {written.arrays_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("audit-m1-ilsf-width-identifiability")
def audit_m1_ilsf_width_identifiability_command(
    mismatch_directory: Path,
    output_directory: Path,
) -> None:
    """Audit the Gaussian intrinsic/ILSF-width degeneracy and fixed-width bounds."""

    try:
        result = build_m1_ilsf_width_identifiability(mismatch_directory)
        written = write_m1_ilsf_width_identifiability(result, output_directory)
        validated = validate_m1_ilsf_width_identifiability(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 ILSF width audit blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; line profiles identify combined Gaussian width")
    typer.echo(
        f"rows: {validated.row_count}; predicted boundaries: "
        f"{validated.predicted_boundary_count}; observed boundaries: "
        f"{validated.observed_boundary_count}; agreements: {validated.agreement_count}"
    )
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("summarize-m1-source-background-exposures")
def summarize_m1_source_background_exposures_command(
    output_directory: Path,
    artifact_directories: list[Path],
) -> None:
    """Screen a set of saved paired-noise runs across exposure times."""

    try:
        result = build_m1_source_background_exposure_sweep(artifact_directories)
        written = write_m1_source_background_exposure_sweep(result, output_directory)
        validated = validate_m1_source_background_exposure_sweep(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 source-background exposure summary blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; pilot screen is not uncertainty coverage")
    typer.echo(
        f"exposures: {validated.exposure_count}; pilot passes: {validated.pilot_pass_count}; "
        f"expected saturated: {validated.expected_saturated_count}"
    )
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("compare-m1-resolution")
def compare_m1_resolution_command(
    output_directory: Path,
    noise_artifact_directories: list[Path],
) -> None:
    """Summarize independent CPU-backed ILSF-width noisy recovery runs."""

    try:
        result = build_m1_resolution_comparison(noise_artifact_directories)
        written = write_m1_resolution_comparison(result, output_directory)
        validated = validate_m1_resolution_comparison(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 resolution comparison blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; resolution pilot is not experimental validation")
    typer.echo(
        f"resolutions: {validated.resolution_count}; pilot passes: {validated.pilot_pass_count}"
    )
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("compare-m1-pixel-sampling")
def compare_m1_pixel_sampling_command(
    output_directory: Path,
    noise_artifact_directories: list[Path],
) -> None:
    """Summarize fixed-radiance CPU-backed pixel-grid noisy recovery runs."""

    try:
        result = build_m1_pixel_sampling_comparison(noise_artifact_directories)
        written = write_m1_pixel_sampling_comparison(result, output_directory)
        validated = validate_m1_pixel_sampling_comparison(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 pixel-sampling comparison blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; pixel pilot is not experimental validation")
    typer.echo(
        f"pixel grids: {validated.pixel_grid_count}; pilot passes: {validated.pilot_pass_count}"
    )
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("compare-m1-electronics")
def compare_m1_electronics_command(
    output_directory: Path,
    baseline_noise_directory: Path,
    variant_noise_directories: list[Path],
) -> None:
    """Summarize single-factor detector-electronics stress runs."""

    try:
        result = build_m1_electronics_sensitivity(
            baseline_noise_directory, variant_noise_directories
        )
        written = write_m1_electronics_sensitivity(result, output_directory)
        validated = validate_m1_electronics_sensitivity(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 electronics comparison blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; electronics pilot is not calibrated performance")
    typer.echo(
        f"variants: {validated.variant_count}; pilot passes including baseline: "
        f"{validated.pilot_pass_count}"
    )
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("compare-m1-ilsf-widths")
def compare_m1_ilsf_widths_command(
    output_directory: Path,
    narrow_preview_directory: Path,
    nominal_preview_directory: Path,
    broad_preview_directory: Path,
) -> None:
    """Compare matched deterministic previews against nominal per-pixel noise scale."""

    try:
        built = build_m1_ilsf_contrast(
            narrow_preview_directory,
            nominal_preview_directory,
            broad_preview_directory,
        )
        written = write_m1_ilsf_contrast(built, output_directory)
        validate_m1_ilsf_contrast(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 ILSF contrast blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; per-pixel scale is not a detection limit")
    typer.echo(f"figure: {written.figure_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("sample-m1-ilsf-exposures")
def sample_m1_ilsf_exposures_command(
    output_directory: Path,
    contrast_directory: Path,
    config_path: Path,
) -> None:
    """Sample width-matched line-only exposures with explicit per-draw status."""

    try:
        built = build_m1_ilsf_noisy_ensemble(contrast_directory, config_path)
        written = write_m1_ilsf_noisy_ensemble(built, output_directory)
        validate_m1_ilsf_noisy_ensemble(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 ILSF exposure ensemble blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; no width-detection claim")
    typer.echo(f"figure: {written.figure_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("sample-m1-width-background")
def sample_m1_width_background_command(
    output_directory: Path,
    width_report_directory: Path,
    config_path: Path,
) -> None:
    """Sample saved CPU width truth with common source continuum and fit one draw."""

    try:
        built = build_m1_width_background_exposures(width_report_directory, config_path)
        written = write_m1_width_background_exposures(built, output_directory)
        validate_m1_width_background_exposures(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 width-background exposure blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; no experimental width validation")
    typer.echo(f"figure: {written.figure_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("summarize-m1-width-batch")
def summarize_m1_width_batch_command(
    output_directory: Path,
    exposure_directory: Path,
) -> None:
    """Summarize saved fit statuses and continuous errors against simulation truth."""

    try:
        built = build_m1_width_batch_diagnostics(exposure_directory)
        written = write_m1_width_batch_diagnostics(built, output_directory)
        validate_m1_width_batch_diagnostics(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 width-batch diagnostics blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; descriptive errors, not experimental precision")
    typer.echo(f"Chinese summary: {written.chinese_path}")
    typer.echo(f"English summary: {written.english_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("ablate-m1-background-shape")
def ablate_m1_background_shape_command(
    output_directory: Path,
    exposure_directory: Path,
    config_path: Path,
) -> None:
    """Compare source-background templates on identical saved noisy exposures."""

    try:
        built = build_m1_background_shape_mismatch(exposure_directory, config_path)
        written = write_m1_background_shape_mismatch(built, output_directory)
        validate_m1_background_shape_mismatch(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 background-shape ablation blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; paired template mismatch, not experimental precision")
    typer.echo(f"Chinese summary: {written.chinese_path}")
    typer.echo(f"English summary: {written.english_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("ablate-m1-response-tilt")
def ablate_m1_response_tilt_command(
    output_directory: Path,
    exposure_directory: Path,
    config_path: Path,
) -> None:
    """Compare affine relative-response assumptions on paired saved exposures."""

    try:
        built = build_m1_response_tilt_mismatch(exposure_directory, config_path)
        written = write_m1_response_tilt_mismatch(built, output_directory)
        validate_m1_response_tilt_mismatch(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 response-tilt ablation blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; response tilt is not measured calibration")
    typer.echo(f"Chinese summary: {written.chinese_path}")
    typer.echo(f"English summary: {written.english_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("summarize-m1-response-tilt-sweep")
def summarize_m1_response_tilt_sweep_command(
    output_directory: Path,
    config_path: Path,
) -> None:
    """Combine prespecified paired response-tilt levels from saved fit artifacts."""

    try:
        built = build_m1_response_tilt_sweep(config_path)
        written = write_m1_response_tilt_sweep(built, output_directory)
        validate_m1_response_tilt_sweep(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 response-tilt sweep blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; discrete levels, not a calibration threshold")
    typer.echo(f"figure: {written.figure_path}")
    typer.echo(f"Chinese summary: {written.chinese_path}")
    typer.echo(f"English summary: {written.english_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("compare-m1-response-background-directions")
def compare_m1_response_background_directions_command(
    output_directory: Path,
    config_path: Path,
) -> None:
    """Compare weighted local response-tilt and continuum-slope directions."""

    try:
        built = build_m1_response_background_directions(config_path)
        written = write_m1_response_background_directions(built, output_directory)
        validate_m1_response_background_directions(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 response-background direction study blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; local geometry, not joint recovery proof")
    typer.echo(f"figure: {written.figure_path}")
    typer.echo(f"Chinese summary: {written.chinese_path}")
    typer.echo(f"English summary: {written.english_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("ablate-m1-branch-features")
def ablate_m1_branch_features_command(output_directory: Path, config_path: Path) -> None:
    """Compare inherited summaries with source-bound branch/background descriptors."""
    try:
        root = run_branch_ablation(config_path, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 branch ablation blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"completed branch feature ablation; no new spectra/noise: {root}")
    typer.echo(f"Chinese report: {root / 'm1-branch-ablation.zh.md'}")
    typer.echo(f"English report: {root / 'm1-branch-ablation.en.md'}")


@simulate_app.command("compare-m1-expanded-models")
def compare_m1_expanded_models_command(output_directory: Path, config_path: Path) -> None:
    """Compare saved old/new model pairs on development splits using one fixed scale."""
    try:
        root = run_expanded_comparison(config_path, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 expanded comparison blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"completed development diagnosis; no training/simulation/noise: {root}")
    typer.echo(f"Chinese report: {root / 'expanded-comparison.zh.md'}")
    typer.echo(f"English report: {root / 'expanded-comparison.en.md'}")


@simulate_app.command("ablate-m1-background")
def ablate_m1_background_command(
    backend_directory: Path,
    background_config_path: Path,
    output_directory: Path,
) -> None:
    """Run off, modeled, and ignored detector-background M1 recovery arms."""

    try:
        result = run_m1_background_ablation(backend_directory, background_config_path)
        written = write_m1_background_ablation(result, output_directory)
        validated = validate_m1_background_ablation(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 background ablation blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; background template is not measured plasma continuum")
    typer.echo(
        f"arms: {validated.row_count}; optimizer solutions: {validated.recovered_count}; "
        f"boundary-limited: {validated.boundary_limited_count}"
    )
    typer.echo(f"arrays: {written.arrays_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("audit-m1-joint-backend")
def audit_m1_joint_backend_command(
    scenario_directory: Path,
    output_directory: Path,
) -> None:
    """Compare the M1 analytic count backend with saved full-CPU scenario spectra."""

    try:
        result = audit_m1_joint_backend(scenario_directory)
        written = write_m1_joint_backend_audit(result, output_directory)
        validated = validate_m1_joint_backend_audit(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 joint backend audit blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; CPU agreement is not experimental validation")
    typer.echo(
        f"scenarios: {validated.row_count}; within tolerance: {validated.within_tolerance_count}"
    )
    typer.echo(f"arrays: {written.arrays_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("map-m1-exposure")
def map_m1_exposure(
    preview_config_path: Path,
    atomic_snapshot_path: Path,
    line_selection_path: Path,
    instrument_config_path: Path,
    output_directory: Path,
    exposures_s: str = "0.001,0.01,0.1,1,10",
    minimum_line_snr: float = 10.0,
    minimum_line_fraction: float = 0.9,
    relative_line_floor: float = 1e-3,
) -> None:
    """Map expected line SNR and saturation over hypothetical exposures."""

    try:
        exposure_axis = tuple(float(part.strip()) for part in exposures_s.split(","))
    except ValueError as error:
        typer.echo(f"invalid exposures_s: {error}", err=True)
        raise typer.Exit(code=1) from error
    if (
        not exposure_axis
        or any(not math.isfinite(value) or value <= 0.0 for value in exposure_axis)
        or any(right <= left for left, right in zip(exposure_axis, exposure_axis[1:], strict=False))
    ):
        typer.echo("exposures_s must be positive, finite, and strictly increasing", err=True)
        raise typer.Exit(code=1)
    try:
        preview = build_m1_simulation_preview(
            preview_config_path,
            atomic_snapshot_path,
            line_selection_path,
            instrument_config_path,
        )
        tradeoff = build_m1_exposure_tradeoff(
            preview,
            exposures_s=exposure_axis,
            minimum_line_snr=minimum_line_snr,
            minimum_line_fraction=minimum_line_fraction,
            relative_line_floor=relative_line_floor,
        )
        written = write_m1_exposure_tradeoff(tradeoff, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 exposure map blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; expected-count SNR is not measured performance")
    typer.echo(f"line statuses: {tradeoff.line_status_counts}")
    typer.echo(f"figure: {written.figure_path}")
    typer.echo(f"arrays: {written.arrays_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("decompose-m1-lines")
def decompose_m1_lines(
    preview_config_path: Path,
    atomic_snapshot_path: Path,
    line_selection_path: Path,
    instrument_config_path: Path,
    output_directory: Path,
    low_factor: float = 0.9,
    high_factor: float = 1.1,
    relative_support_floor: float = 1e-6,
) -> None:
    """Project each selected M1 line onto detector pixels and map T_exc sensitivity."""

    if not (
        math.isfinite(low_factor)
        and math.isfinite(high_factor)
        and 0.0 < low_factor < 1.0 < high_factor
    ):
        typer.echo("invalid excitation-temperature factors: require 0 < low < 1 < high", err=True)
        raise typer.Exit(code=1)
    if not (math.isfinite(relative_support_floor) and 0.0 < relative_support_floor < 1.0):
        typer.echo("invalid relative support floor: require 0 < floor < 1", err=True)
        raise typer.Exit(code=1)
    try:
        preview = build_m1_simulation_preview(
            preview_config_path,
            atomic_snapshot_path,
            line_selection_path,
            instrument_config_path,
        )
        transfer = build_m1_line_pixel_transfer(
            preview,
            low_factor=low_factor,
            high_factor=high_factor,
            relative_support_floor=relative_support_floor,
        )
        written = write_m1_line_pixel_transfer(transfer, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 line-pixel decomposition blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; excitation temperature is not electron temperature")
    typer.echo(f"selected lines: {len(transfer.transition_ids)}")
    typer.echo(f"pixel statuses: {transfer.pixel_status_counts}")
    typer.echo(f"reconstruction relative L1: {transfer.reconstruction_relative_l1:.3g}")
    typer.echo(f"figure: {written.figure_path}")
    typer.echo(f"arrays: {written.arrays_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("audit-m1-baseline")
def audit_m1_simulation_baseline(
    policy_path: Path,
    preview_directory: Path,
    noise_audit_config_path: Path,
    output_path: Path,
) -> None:
    """Freeze software-regression checks without copying local atomic-derived arrays."""

    try:
        audit = evaluate_m1_simulation_baseline(
            policy_path,
            preview_directory,
            noise_audit_config_path,
        )
        written = write_m1_simulation_baseline_audit(audit, output_path)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 baseline audit blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"M1 simulation baseline: {audit.status}")
    typer.echo(f"policy: {audit.policy_id}")
    typer.echo(f"report: {written}")
    for record in audit.records:
        typer.echo(f"{record.check_id}: {record.status}")
    if audit.status != "passed":
        raise typer.Exit(code=1)


"""M1 validation CLI commands."""

from __future__ import annotations

from pathlib import Path

import typer
from pydantic import ValidationError

from arspectwin.cli_commands.apps import simulate_app
from arspectwin.datasets.m1_learning import (
    validate_m1_learning_dataset,
)
from arspectwin.identifiability import (
    validate_m1_joint_shape_linearity,
    validate_m1_local_shape_steps,
)
from arspectwin.identifiability.m1_response_background_directions import (
    validate_m1_response_background_directions,
)
from arspectwin.infer.m1_background_ablation import (
    validate_m1_background_ablation,
)
from arspectwin.infer.m1_background_pixels import (
    validate_m1_background_pixels,
)
from arspectwin.infer.m1_background_shape_mismatch import (
    validate_m1_background_shape_mismatch,
)
from arspectwin.infer.m1_detector_pilot_recipe import (
    validate_m1_detector_pilot_recipe_run,
)
from arspectwin.infer.m1_electronics_sensitivity import (
    validate_m1_electronics_sensitivity,
)
from arspectwin.infer.m1_ilsf_width_identifiability import (
    validate_m1_ilsf_width_identifiability,
)
from arspectwin.infer.m1_joint_backend_audit import (
    validate_m1_joint_backend_audit,
)
from arspectwin.infer.m1_joint_recovery_bias import (
    validate_m1_joint_recovery_bias,
)
from arspectwin.infer.m1_joint_response_background import (
    validate_m1_joint_response_background,
)
from arspectwin.infer.m1_operating_recovery import (
    validate_m1_operating_recovery,
)
from arspectwin.infer.m1_pixel_sampling_comparison import (
    validate_m1_pixel_sampling_comparison,
)
from arspectwin.infer.m1_resolution_comparison import (
    validate_m1_resolution_comparison,
)
from arspectwin.infer.m1_response_prior import (
    validate_m1_response_prior,
)
from arspectwin.infer.m1_response_tilt_mismatch import (
    validate_m1_response_tilt_mismatch,
)
from arspectwin.infer.m1_response_tilt_sweep import (
    validate_m1_response_tilt_sweep,
)
from arspectwin.infer.m1_source_background_exposure_sweep import (
    validate_m1_source_background_exposure_sweep,
)
from arspectwin.infer.m1_source_background_noise import (
    validate_m1_source_background_noise,
)
from arspectwin.infer.m1_source_background_recovery import (
    validate_m1_source_background_recovery,
)
from arspectwin.infer.m1_systematic_mismatch import (
    validate_m1_systematic_mismatch,
)
from arspectwin.infer.m1_width_ablation_report import (
    validate_m1_width_ablation_report,
)
from arspectwin.infer.m1_width_pipeline_handoff import (
    validate_m1_width_pipeline_handoff,
)
from arspectwin.learn.m1_branch_ablation import validate_branch_ablation
from arspectwin.learn.m1_expanded_comparison import (
    validate_expanded_comparison,
)
from arspectwin.learn.m1_frozen_evaluation import validate_frozen_evaluation
from arspectwin.learn.m1_ridge import validate_m1_ridge
from arspectwin.learn.m1_summary_ridge import validate_summary_ridge
from arspectwin.learn.saved_prediction import validate_saved_predictions
from arspectwin.simulate import (
    validate_m1_band_ablation,
    validate_m1_band_exposure_comparison,
    validate_m1_scenario_noise_exposure_report,
    validate_m1_scenario_shape_atlas,
    validate_m1_scenario_sweep_artifact,
    validate_m1_shape_confusion,
    validate_m1_simulation_preview_artifact,
)
from arspectwin.simulate.m1_demo_portal import validate_demo_portal
from arspectwin.simulate.m1_detector_pipeline import (
    validate_m1_detector_pipeline,
)
from arspectwin.simulate.m1_detector_source_recipe import (
    validate_m1_detector_source_recipe_run,
)
from arspectwin.simulate.m1_expanded_portal import validate_expanded_portal
from arspectwin.simulate.m1_forward_recipe import (
    validate_m1_forward_recipe_run,
)
from arspectwin.simulate.m1_ilsf_contrast import (
    validate_m1_ilsf_contrast,
)
from arspectwin.simulate.m1_ilsf_noisy_ensemble import (
    validate_m1_ilsf_noisy_ensemble,
)
from arspectwin.simulate.m1_joint_design import (
    validate_m1_joint_design,
)
from arspectwin.simulate.m1_operating_sweep import (
    validate_m1_operating_sweep,
)
from arspectwin.simulate.m1_pipeline_index import (
    validate_m1_pipeline_index,
)
from arspectwin.simulate.m1_pre_experiment_index import (
    validate_m1_pre_experiment_index,
)
from arspectwin.simulate.m1_simulation_demo import (
    validate_m1_simulation_demo,
)
from arspectwin.simulate.m1_simulation_job import (
    validate_m1_simulation_job,
)
from arspectwin.simulate.m1_source_continuum import (
    validate_m1_source_continuum,
)
from arspectwin.simulate.m1_width_background_exposures import (
    validate_m1_width_background_exposures,
)
from arspectwin.simulate.m1_width_batch_diagnostics import (
    validate_m1_width_batch_diagnostics,
)


@simulate_app.command("validate-preview")
def validate_m1_preview(output_directory: Path) -> None:
    """Check a stored M1 preview's static integrity, not its experimental validity."""

    try:
        validated = validate_m1_simulation_preview_artifact(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 preview: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only preview artifact: {validated.preview_id}")
    typer.echo(f"source points: {validated.source_grid_points}")
    typer.echo(f"pixels: {validated.pixel_count}; selected lines: {validated.selected_line_count}")
    typer.echo(f"manifest hash: {validated.manifest_file_hash}")


@simulate_app.command("validate-m1-detector-pipeline")
def validate_m1_detector_pipeline_command(output_directory: Path) -> None:
    """Check upstream identity, generated recipe, and saved pilot output."""

    try:
        valid = validate_m1_detector_pipeline(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 detector pipeline: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(
        f"valid simulation-only detector pipeline: {valid.status}; "
        f"pilot steps: {valid.completed_pilot_step_count}/8"
    )


@simulate_app.command("validate-m1-detector-source-recipe-run")
def validate_m1_detector_source_recipe_run_command(output_directory: Path) -> None:
    """Validate versioned source branch chains and explicit failures."""

    try:
        valid = validate_m1_detector_source_recipe_run(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 detector source recipe run: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(
        f"valid simulation-only detector source recipe: {valid.status}; "
        f"completed stages: {valid.completed_stage_count}/{valid.stage_count}"
    )


@simulate_app.command("validate-m1-forward-recipe-run")
def validate_m1_forward_recipe_run_command(output_directory: Path) -> None:
    """Check saved recipe identity, both artifacts, and explicit failure states."""

    try:
        validated = validate_m1_forward_recipe_run(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 forward recipe run: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(
        f"valid simulation-only M1 forward recipe: {validated.status}; "
        f"completed steps: {validated.completed_step_count}"
    )


@simulate_app.command("validate-m1-scenarios")
def validate_m1_scenarios(output_directory: Path) -> None:
    """Check stored M1 scenario comparison integrity without claiming physical validation."""

    try:
        validated = validate_m1_scenario_sweep_artifact(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 scenario artifact: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 scenarios: {validated.sweep_id}")
    typer.echo(f"status counts: {validated.status_counts}")
    typer.echo(f"manifest hash: {validated.manifest_file_sha256}")


@simulate_app.command("validate-m1-scenario-noise")
def validate_m1_scenario_noise(output_json_path: Path) -> None:
    """Check the stored M1 scenario-noise report's integrity and row completeness."""

    try:
        validated = validate_m1_scenario_noise_exposure_report(output_json_path)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 scenario noise report: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 scenario noise rows: {validated.row_count}")
    typer.echo(f"status counts: {validated.status_counts}")


@simulate_app.command("validate-m1-scenario-shape")
def validate_m1_scenario_shape(output_directory: Path) -> None:
    """Check a saved M1 shape atlas's hashes and pixel/region conservation."""

    try:
        validated = validate_m1_scenario_shape_atlas(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 scenario shape atlas: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 scenario shape atlas: {validated.scenario_count}")
    typer.echo(f"profiled scenarios: {validated.profiled_count}")


@simulate_app.command("validate-m1-band-ablation")
def validate_m1_bands(output_directory: Path) -> None:
    """Check a saved M1 band-ablation report and its figure."""

    try:
        validated = validate_m1_band_ablation(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 band ablation: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 band-ablation rows: {validated.row_count}")


@simulate_app.command("validate-m1-band-exposures")
def validate_m1_band_exposures(output_directory: Path) -> None:
    """Check a saved M1 cross-exposure band-ablation comparison."""

    try:
        validated = validate_m1_band_exposure_comparison(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 band exposure comparison: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(
        f"valid simulation-only M1 band exposure comparison: {validated.exposure_count} "
        f"exposures, {validated.row_count} rows"
    )


@simulate_app.command("validate-m1-shape-confusion")
def validate_m1_shape_confusion_output(output_directory: Path) -> None:
    """Check a saved M1 finite-scenario shape-geometry artifact."""

    try:
        validated = validate_m1_shape_confusion(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 shape confusion: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 shape confusion: {validated.compared_count}")


@simulate_app.command("validate-m1-source-continuum")
def validate_m1_source_continuum_command(output_directory: Path) -> None:
    """Validate a saved source-side continuum comparison."""

    try:
        validated = validate_m1_source_continuum(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 source continuum: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 source continuum rows: {validated.row_count}")


@simulate_app.command("validate-m1-source-background")
def validate_m1_source_background_command(output_directory: Path) -> None:
    """Validate saved paired source-background inverse results."""

    try:
        validated = validate_m1_source_background_recovery(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 source-background recovery: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 source-background rows: {validated.row_count}")


@simulate_app.command("validate-m1-systematic-mismatch")
def validate_m1_systematic_mismatch_command(output_directory: Path) -> None:
    """Recompute and validate a saved noiseless systematic-mismatch artifact."""

    try:
        validated = validate_m1_systematic_mismatch(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 systematic mismatch: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 systematic mismatch rows: {validated.row_count}")


@simulate_app.command("validate-m1-ilsf-width-identifiability")
def validate_m1_ilsf_width_identifiability_command(output_directory: Path) -> None:
    """Replay a saved Gaussian width-identifiability audit."""

    try:
        validated = validate_m1_ilsf_width_identifiability(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 ILSF width audit: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 ILSF width audit rows: {validated.row_count}")


@simulate_app.command("validate-m1-width-pipeline-handoff")
def validate_m1_width_pipeline_handoff_command(output_directory: Path) -> None:
    """Verify pipeline identity, truth inputs, width report, and figures."""

    try:
        valid = validate_m1_width_pipeline_handoff(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 width pipeline handoff: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(
        f"valid simulation-only width handoff: {valid.status}; "
        f"completed steps: {valid.completed_step_count}/2"
    )


@simulate_app.command("validate-m1-width-ablation")
def validate_m1_width_ablation_command(output_directory: Path) -> None:
    """Rebuild and verify either two- or three-state M1 width reports."""

    try:
        validated = validate_m1_width_ablation_report(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 width ablation: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 width ablation rows: {validated.row_count}")


@simulate_app.command("validate-m1-source-background-noise")
def validate_m1_source_background_noise_command(output_directory: Path) -> None:
    """Validate a saved paired noisy source-background inverse ensemble."""

    try:
        validated = validate_m1_source_background_noise(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 source-background noise recovery: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 source-background noise rows: {validated.row_count}")


@simulate_app.command("validate-m1-source-background-exposures")
def validate_m1_source_background_exposures_command(output_directory: Path) -> None:
    """Validate the saved pilot exposure screen."""

    try:
        validated = validate_m1_source_background_exposure_sweep(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 source-background exposure summary: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 source-background exposures: {validated.exposure_count}")


@simulate_app.command("validate-m1-resolution")
def validate_m1_resolution_command(output_directory: Path) -> None:
    """Validate a saved fixed-pixel ILSF-width comparison."""

    try:
        validated = validate_m1_resolution_comparison(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 resolution comparison: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 resolutions: {validated.resolution_count}")


@simulate_app.command("validate-m1-detector-pilot-recipe-run")
def validate_m1_detector_pilot_recipe_run_command(output_directory: Path) -> None:
    """Check the bound recipe, all artifacts, and explicit failure states."""

    try:
        valid = validate_m1_detector_pilot_recipe_run(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 detector pilot recipe run: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(
        f"valid simulation-only detector pilot recipe: {valid.status}; "
        f"completed steps: {valid.completed_step_count}/8"
    )


@simulate_app.command("validate-m1-pixel-sampling")
def validate_m1_pixel_sampling_command(output_directory: Path) -> None:
    """Validate a fixed-radiance pixel-grid comparison."""

    try:
        validated = validate_m1_pixel_sampling_comparison(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 pixel-sampling comparison: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 pixel grids: {validated.pixel_grid_count}")


@simulate_app.command("validate-m1-electronics")
def validate_m1_electronics_command(output_directory: Path) -> None:
    """Validate a one-factor electronics stress comparison."""

    try:
        validated = validate_m1_electronics_sensitivity(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 electronics sensitivity: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 electronics variants: {validated.variant_count}")


@simulate_app.command("validate-m1-pre-experiment-index")
def validate_m1_pre_experiment_index_command(output_directory: Path) -> None:
    """Replay every source and verify a saved cross-module M1 index."""

    try:
        validated = validate_m1_pre_experiment_index(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 pre-experiment index: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 index sources: {validated.source_count}")


@simulate_app.command("validate-m1-pipeline-index")
def validate_m1_pipeline_index_command(output_directory: Path) -> None:
    """Replay the completed run chain and its five saved artifact identities."""

    try:
        validate_m1_pipeline_index(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 pipeline index: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid simulation-only M1 pipeline index: three bound runs, five artifacts")


@simulate_app.command("validate-m1-ilsf-contrast")
def validate_m1_ilsf_contrast_command(output_directory: Path) -> None:
    """Replay and verify saved ILSF contrast against its three source previews."""

    try:
        validate_m1_ilsf_contrast(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 ILSF contrast: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid simulation-only M1 ILSF contrast")


@simulate_app.command("validate-m1-ilsf-exposures")
def validate_m1_ilsf_exposures_command(output_directory: Path) -> None:
    """Replay a saved ILSF exposure ensemble and each draw status."""

    try:
        validate_m1_ilsf_noisy_ensemble(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 ILSF exposure ensemble: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid simulation-only M1 ILSF exposure ensemble")


@simulate_app.command("validate-m1-width-background")
def validate_m1_width_background_command(output_directory: Path) -> None:
    """Replay background-aware width samples and representative fit statuses."""

    try:
        validate_m1_width_background_exposures(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 width-background exposure: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid simulation-only M1 width-background exposures")


@simulate_app.command("validate-m1-width-batch")
def validate_m1_width_batch_command(output_directory: Path) -> None:
    """Replay a known-truth M1 width-fit error inventory."""

    try:
        validate_m1_width_batch_diagnostics(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 width-batch diagnostics: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid simulation-only M1 width-batch diagnostics")


@simulate_app.command("validate-m1-background-shape")
def validate_m1_background_shape_command(output_directory: Path) -> None:
    """Replay paired M1 background-template fit outcomes and report hashes."""

    try:
        validate_m1_background_shape_mismatch(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 background-shape ablation: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid simulation-only M1 background-shape ablation")


@simulate_app.command("validate-m1-response-tilt")
def validate_m1_response_tilt_command(output_directory: Path) -> None:
    """Replay response-tilt model assumptions, fits and provenance hashes."""

    try:
        validate_m1_response_tilt_mismatch(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 response-tilt ablation: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid simulation-only M1 response-tilt ablation")


@simulate_app.command("validate-m1-response-tilt-sweep")
def validate_m1_response_tilt_sweep_command(output_directory: Path) -> None:
    """Check sweep hashes and rebuild its saved-fit inventory, without refitting."""

    try:
        validate_m1_response_tilt_sweep(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 response-tilt sweep: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid simulation-only M1 response-tilt saved-fit inventory")


@simulate_app.command("validate-m1-response-background-directions")
def validate_m1_response_background_directions_command(output_directory: Path) -> None:
    """Replay source-bound local direction vectors and summary metrics."""

    try:
        validate_m1_response_background_directions(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 response-background direction study: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid simulation-only M1 response-background local directions")


@simulate_app.command("validate-m1-joint-design")
def validate_m1_joint_design_command(output_directory: Path) -> None:
    """Check saved joint ranges, truth, partitions and masks without new spectra or fitting."""
    try:
        validate_m1_joint_design(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 joint design: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid joint design; no new physical simulation, noise draw or training")


@simulate_app.command("validate-m1-frozen-evaluation")
def validate_m1_frozen_evaluation_command(output_directory: Path) -> None:
    """Replay protocol, estimates, coverage and metrics without new simulations."""
    try:
        validate_frozen_evaluation(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid frozen evaluation: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid frozen evaluation; no new training/simulation/noise")


@simulate_app.command("validate-m1-job")
def validate_m1_job_command(output_directory: Path) -> None:
    """Validate a recorded job; no fresh simulation, noise or fitting."""
    try:
        state = validate_m1_simulation_job(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid simulation job: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid recorded simulation job: {state['status']}; no fresh CPU generation")


@simulate_app.command("validate-m1-instrument-job")
def validate_m1_instrument_job_command(output_directory: Path) -> None:
    """Read-only instrument/pixel/QC replay; no new spectra, fits or detector draws."""
    from arspectwin.simulate.m1_instrument_job import validate_instrument_job

    try:
        state = validate_instrument_job(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid instrument job: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid recorded instrument-profile job: {state['status']}; no fresh generation")


@simulate_app.command("validate-m1-shared-design")
def validate_m1_shared_design_command(output_directory: Path) -> None:
    """Read-only replay of shared truth, group assignments and saved native arrays."""
    from arspectwin.simulate.m1_shared_design import validate_shared_design

    try:
        state = validate_shared_design(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid shared design: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid recorded shared design: {state['status']}; no fresh generation")


@simulate_app.command("validate-m1-common-bands")
def validate_m1_common_bands_command(output_directory: Path) -> None:
    """Read-only replay of saved band geometry, counts, covariance and frozen group labels."""
    from arspectwin.datasets.m1_common_bands import validate_common_bands

    try:
        validate_common_bands(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid common-band export: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid saved common-band projection; no fresh generation")


@simulate_app.command("validate-m1-instrument-dataset")
def validate_m1_instrument_dataset_command(output_directory: Path) -> None:
    """Read-only native dataset/source projection replay; no simulation, draws or training."""
    from arspectwin.datasets.m1_instrument import validate_instrument_dataset

    try:
        validate_instrument_dataset(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid instrument dataset: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid saved instrument dataset; no fresh generation")


@simulate_app.command("validate-m1-instrument-scan")
def validate_m1_instrument_scan_command(response_directory: Path) -> None:
    """Replay saved native-pixel windows; no new CPU propagation, noise or fitting."""
    from arspectwin.simulate.m1_instrument_scan import validate_instrument_scan

    try:
        state = validate_instrument_scan(response_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid instrument scan: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid saved instrument scan: {state['status']}; no fresh generation")


@simulate_app.command("validate-m1-scan-comparison")
def validate_m1_scan_comparison_command(output_directory: Path) -> None:
    """Check saved comparison sources and artifacts; no physics replay."""
    from arspectwin.simulate.m1_scan_comparison import read_scan_comparison

    try:
        read_scan_comparison(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid saved scan comparison: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid saved scan comparison; no forward replay, draws or fits")


@simulate_app.command("validate-m1-expanded-portal")
def validate_m1_expanded_portal_command(output_directory: Path) -> None:
    """Replay portal source identities, copies, serialized observations and pages."""
    try:
        validate_expanded_portal(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid expanded portal: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid expanded offline portal; no new training/simulation/noise")


@simulate_app.command("validate-m1-demo-portal")
def validate_m1_demo_portal_command(output_directory: Path) -> None:
    """Check shared source identity, copied assets and page/log replay."""
    try:
        validate_demo_portal(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 demo portal: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid offline demo and execution logs; no new training/simulation/noise")


@simulate_app.command("validate-m1-saved-predictions")
def validate_m1_saved_predictions_command(output_directory: Path) -> None:
    """Check source identity, all-row prediction/status replay and report content."""
    try:
        validate_saved_predictions(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 saved prediction: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid frozen-model predictions; no training/simulation/noise")


@simulate_app.command("validate-m1-branch-ablation")
def validate_m1_branch_ablation_command(output_directory: Path) -> None:
    """Replay branch identities/features and arm predictions without training."""
    try:
        validate_branch_ablation(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 branch ablation: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid branching feature ablation; no training or physical simulation")


@simulate_app.command("validate-m1-summary-ridge")
def validate_m1_summary_ridge_command(output_directory: Path) -> None:
    """Replay fixed summaries, predictions and comparison without retraining."""
    try:
        validate_summary_ridge(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 summary run: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid summary features/predictions/metrics; no training or simulation")


@simulate_app.command("validate-m1-ridge")
def validate_m1_ridge_command(output_directory: Path) -> None:
    """Replay saved predictions and group metrics without retraining."""
    try:
        validate_m1_ridge(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 ridge run: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid ridge sources/predictions/metrics; no training or new simulation")


@simulate_app.command("validate-m1-expanded-comparison")
def validate_m1_expanded_comparison_command(output_directory: Path) -> None:
    """Replay comparison sources and fixed-scale metrics without training."""
    try:
        validate_expanded_comparison(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 expanded comparison: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid paired development comparison; no training/simulation/noise")


@simulate_app.command("validate-m1-learning-dataset")
def validate_m1_learning_dataset_command(output_directory: Path) -> None:
    """Check label units, source group isolation and raw feature identities read-only."""
    try:
        validate_m1_learning_dataset(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 learning dataset: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid interface dataset; no normalization fitted, sampling or training")


@simulate_app.command("validate-m1-operating-recovery")
def validate_m1_operating_recovery_command(output_directory: Path) -> None:
    """Check saved masks, split objectives and complete recovery inventory without refitting."""
    try:
        validate_m1_operating_recovery(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 operating recovery: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid simulation-only operating recovery; no refitting or sampling")


@simulate_app.command("validate-m1-operating-sweep")
def validate_m1_operating_sweep_command(output_directory: Path) -> None:
    """Read saved sweep inventories, QC and hashes without regeneration or fitting."""
    try:
        validate_m1_operating_sweep(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 operating sweep: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid simulation-only operating sweep; no regeneration or fitting")


@simulate_app.command("validate-m1-demo")
def validate_m1_demo_command(output_directory: Path) -> None:
    """Check provenance, output inventory and saved full-detector curve replay."""
    try:
        validate_m1_simulation_demo(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 simulation demo: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid saved-results simulation demo; no refitting or sampling")


@simulate_app.command("validate-m1-response-prior")
def validate_m1_response_prior_command(output_directory: Path) -> None:
    """Replay prior penalties, saved predictions and optimizer records without refitting."""
    try:
        validate_m1_response_prior(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 response-prior study: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid simulation-only response-prior split-objective replay")


@simulate_app.command("validate-m1-background-pixels")
def validate_m1_background_pixels_command(output_directory: Path) -> None:
    """Replay background geometry and saved predictions without re-optimization."""
    try:
        validate_m1_background_pixels(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 background-pixel study: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid simulation-only background-pixel geometry/prediction replay")


@simulate_app.command("validate-m1-joint-response-background")
def validate_m1_joint_response_background_command(output_directory: Path) -> None:
    """Replay hashes, noise seeds, fit predictions and chi-square without refitting."""
    try:
        validate_m1_joint_response_background(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 joint shape study: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid simulation-only joint shape prediction/sample replay")


@simulate_app.command("validate-m1-background")
def validate_m1_background_command(output_directory: Path) -> None:
    """Validate the saved three-arm M1 detector-background ablation."""

    try:
        validated = validate_m1_background_ablation(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 background ablation: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 background rows: {validated.row_count}")


@simulate_app.command("validate-m1-joint-recovery")
def validate_m1_joint_recovery_command(output_directory: Path) -> None:
    """Validate saved paired deterministic M1 recovery results."""

    try:
        validated = validate_m1_joint_recovery_bias(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 joint recovery bias: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 joint recovery rows: {validated.row_count}")


@simulate_app.command("validate-m1-joint-backend")
def validate_m1_joint_backend_command(output_directory: Path) -> None:
    """Validate saved M1 analytic-vs-CPU count comparisons."""

    try:
        validated = validate_m1_joint_backend_audit(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 joint backend audit: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 backend rows: {validated.row_count}")


@simulate_app.command("validate-m1-joint-shape")
def validate_m1_joint_shape(output_directory: Path) -> None:
    """Validate a saved M1 joint shape-error comparison."""

    try:
        validated = validate_m1_joint_shape_linearity(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 joint shape analysis: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 joint shape rows: {validated.compared_count}")


@simulate_app.command("validate-m1-local-shape")
def validate_m1_local_shape(output_directory: Path) -> None:
    """Check saved local shape-derivative numerical identities and file hashes."""

    try:
        validated = validate_m1_local_shape_steps(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 local shape-step audit: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 local shape steps: {validated.computed_count}")


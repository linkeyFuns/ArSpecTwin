"""Command-line entry points for reproducible ArSpecTwin workflows."""

from __future__ import annotations

import importlib
import json
import math
import subprocess
import sys
from datetime import date
from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError

from arspectwin import __version__
from arspectwin.atomic import (
    file_sha256,
    load_atomic_snapshot,
    load_line_selection,
    map_ground_excitation_to_atomic_levels,
    match_line_selection,
    parse_lxcat_cross_sections,
    snapshot_from_nist_asd_tsv,
    write_atomic_snapshot_yaml,
)
from arspectwin.datasets.m1_joint_learning import build_m1_joint_learning_dataset
from arspectwin.datasets.m1_learning import (
    build_m1_learning_dataset,
    validate_m1_learning_dataset,
    write_m1_learning_dataset,
)
from arspectwin.datasets.m1_merged_learning import build_merged_learning_dataset
from arspectwin.experiment import (
    assemble_experimental_observations,
    build_calibration_acquisition_request,
    inspect_experiment_intake,
    load_calibration_acquisition_request_config,
    load_experiment_intake_manifest,
    load_experiment_intake_report,
    load_experimental_preprocessing_config,
    preprocess_experimental_observations,
    validate_calibration_acquisition_request_bundle,
    write_calibration_acquisition_request_bundle,
    write_experiment_intake_report,
)
from arspectwin.experiment.sr430 import compare_sr430_raw_counts, load_sr430_wavelength_scan
from arspectwin.gates import (
    audit_m2_g2_readiness,
    load_m2_g2_readiness_config,
    write_m2_g2_readiness_report,
)
from arspectwin.identifiability import (
    audit_m1_line_selection,
    build_m1_joint_shape_linearity,
    build_m1_local_shape_steps,
    evaluate_m1_instrument_nuisance_fisher,
    evaluate_m1_line_set_instrument_robustness,
    evaluate_m1_wrong_instrument_bias,
    load_m1_candidate_screen_config,
    load_m1_instrument_nuisance_fisher_config,
    load_m1_instrument_robustness_config,
    load_m1_wrong_instrument_bias_config,
    screen_m1_line_candidates,
    validate_m1_joint_shape_linearity,
    validate_m1_local_shape_steps,
    write_m1_joint_shape_linearity,
    write_m1_local_shape_steps,
)
from arspectwin.identifiability.m1_response_background_directions import (
    build_m1_response_background_directions,
    validate_m1_response_background_directions,
    write_m1_response_background_directions,
)
from arspectwin.infer import (
    load_full_calibration_covariance_snapshot,
    validate_experimental_forward_trial_artifact,
)
from arspectwin.infer.experimental_rehearsal_files import run_m1_rehearsal_from_files
from arspectwin.infer.ilsf_width_constraint import (
    require_independent_ilsf_width_constraint,
)
from arspectwin.infer.m1_background_ablation import (
    run_m1_background_ablation,
    validate_m1_background_ablation,
    write_m1_background_ablation,
)
from arspectwin.infer.m1_background_pixels import (
    build_m1_background_pixels,
    validate_m1_background_pixels,
    write_m1_background_pixels,
)
from arspectwin.infer.m1_background_shape_mismatch import (
    build_m1_background_shape_mismatch,
    validate_m1_background_shape_mismatch,
    write_m1_background_shape_mismatch,
)
from arspectwin.infer.m1_detector_pilot_recipe import (
    execute_m1_detector_pilot_recipe,
    load_m1_detector_pilot_recipe,
    validate_m1_detector_pilot_recipe_run,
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
from arspectwin.infer.m1_joint_recovery_bias import (
    run_m1_joint_recovery_bias,
    validate_m1_joint_recovery_bias,
    write_m1_joint_recovery_bias,
)
from arspectwin.infer.m1_joint_response_background import (
    build_m1_joint_response_background,
    validate_m1_joint_response_background,
    write_m1_joint_response_background,
)
from arspectwin.infer.m1_operating_recovery import (
    build_m1_operating_recovery,
    validate_m1_operating_recovery,
    write_m1_operating_recovery,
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
from arspectwin.infer.m1_response_prior import (
    build_m1_response_prior,
    validate_m1_response_prior,
    write_m1_response_prior,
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
from arspectwin.infer.m1_source_background_noise import (
    run_m1_source_background_noise,
    validate_m1_source_background_noise,
    write_m1_source_background_noise,
)
from arspectwin.infer.m1_source_background_recovery import (
    run_m1_source_background_recovery,
    validate_m1_source_background_recovery,
    write_m1_source_background_recovery,
)
from arspectwin.infer.m1_systematic_mismatch import (
    build_m1_systematic_mismatch,
    validate_m1_systematic_mismatch,
    write_m1_systematic_mismatch,
)
from arspectwin.infer.m1_width_ablation_figures import (
    build_m1_width_ablation_figures,
    validate_m1_width_ablation_figures,
    write_m1_width_ablation_figures,
)
from arspectwin.infer.m1_width_ablation_report import (
    build_m1_width_ablation_report,
    validate_m1_width_ablation_report,
    write_m1_width_ablation_report,
)
from arspectwin.infer.m1_width_pipeline_handoff import (
    execute_m1_width_pipeline_handoff,
    validate_m1_width_pipeline_handoff,
)
from arspectwin.instrument import (
    load_detector_electronics_snapshot,
    load_general_spectrometer_config,
)
from arspectwin.kinetics import (
    build_bolsig_run_request,
    build_ground_excitation_snapshot,
    build_relaxation_evidence_request,
    load_bolsig_run_metadata,
    load_bolsig_run_request_config,
    load_effective_relaxation_snapshot,
    load_rate_coefficient_snapshot,
    load_reduced_cr_topology,
    load_relaxation_evidence_request_config,
    parse_bolsig_rate_table_csv,
    validate_bolsig_import_against_request,
    validate_bolsig_run_request_bundle,
    validate_effective_relaxation_snapshot,
    validate_reduced_cr_topology,
    validate_relaxation_evidence_request_bundle,
    write_bolsig_import_failures_yaml,
    write_bolsig_run_request_bundle,
    write_rate_coefficient_snapshot_yaml,
    write_relaxation_evidence_request_bundle,
)
from arspectwin.learn.context_identity_v2 import load_context_identity_sidecar
from arspectwin.learn.m1_branch_ablation import run_branch_ablation, validate_branch_ablation
from arspectwin.learn.m1_evaluation_protocol import freeze_evaluation
from arspectwin.learn.m1_expanded_comparison import (
    run_expanded_comparison,
    validate_expanded_comparison,
)
from arspectwin.learn.m1_frozen_evaluation import finish_evaluation, validate_frozen_evaluation
from arspectwin.learn.m1_job_prediction import (
    FrozenJobPredictors,
    inspect_job_prediction,
    reserve_job_prediction,
    run_reserved_job_prediction,
)
from arspectwin.learn.m1_ridge import run_m1_ridge, validate_m1_ridge
from arspectwin.learn.m1_summary_ridge import run_summary_ridge, validate_summary_ridge
from arspectwin.learn.protocol_replay_v2 import inspect_protocol_replay_sidecar
from arspectwin.learn.saved_prediction import run_saved_predictions, validate_saved_predictions
from arspectwin.portable import backup_run, restore_run, validate_portable_receipt
from arspectwin.review import (
    load_physical_input_review_decision,
    load_physical_input_review_packet,
    validate_physical_input_review_decision,
)
from arspectwin.run import validate_run_artifact, validate_run_spec
from arspectwin.simulate import (
    build_m1_band_ablation,
    build_m1_band_exposure_comparison,
    build_m1_exposure_fusion,
    build_m1_exposure_tradeoff,
    build_m1_line_pixel_transfer,
    build_m1_scenario_shape_atlas,
    build_m1_simulation_preview,
    build_m2_forward_ablation_overview,
    build_m2_forward_pair_preview,
    build_m2_pixel_sensitivity_atlas,
    compare_m1_scenario_noise_exposures,
    compare_m1_scenario_shape_confusion,
    evaluate_m1_simulation_baseline,
    load_batch_run_config,
    load_m1_scenario_sweep_config,
    run_m1_scenario_sweep,
    run_m2_forward_stress_from_files,
    run_m2_rate_group_ranking_from_files,
    run_m2_rate_sensitivity_from_files,
    summarize_m1_preview_lines,
    validate_batch_artifacts,
    validate_m1_band_ablation,
    validate_m1_band_exposure_comparison,
    validate_m1_scenario_noise_exposure_report,
    validate_m1_scenario_shape_atlas,
    validate_m1_scenario_sweep_artifact,
    validate_m1_shape_confusion,
    validate_m1_simulation_preview_artifact,
    validate_m2_forward_stress_artifact,
    write_m1_band_ablation,
    write_m1_band_exposure_comparison,
    write_m1_exposure_fusion,
    write_m1_exposure_tradeoff,
    write_m1_line_pixel_transfer,
    write_m1_scenario_noise_exposure_report,
    write_m1_scenario_shape_atlas,
    write_m1_scenario_sweep,
    write_m1_shape_confusion,
    write_m1_simulation_baseline_audit,
    write_m1_simulation_preview,
    write_m2_forward_ablation_overview,
    write_m2_forward_pair_preview,
    write_m2_forward_stress_audit,
    write_m2_pixel_sensitivity_atlas,
    write_m2_rate_group_ranking,
    write_m2_rate_sensitivity_audit,
)
from arspectwin.simulate.authoritative_entries import execute_synthetic_run, fit_synthetic_line
from arspectwin.simulate.m1_demo_portal import run_demo_portal, validate_demo_portal
from arspectwin.simulate.m1_detector_pipeline import (
    execute_m1_detector_pipeline,
    validate_m1_detector_pipeline,
)
from arspectwin.simulate.m1_detector_source_recipe import (
    execute_m1_detector_source_recipe,
    load_m1_detector_source_recipe,
    validate_m1_detector_source_recipe_run,
)
from arspectwin.simulate.m1_expanded_portal import run_expanded_portal, validate_expanded_portal
from arspectwin.simulate.m1_forward_recipe import (
    execute_m1_forward_recipe,
    load_m1_forward_recipe,
    validate_m1_forward_recipe_run,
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
from arspectwin.simulate.m1_job_summary import save_job_summary
from arspectwin.simulate.m1_joint_design import (
    build_m1_joint_design,
    validate_m1_joint_design,
)
from arspectwin.simulate.m1_operating_sweep import (
    build_m1_operating_sweep,
    validate_m1_operating_sweep,
    write_m1_operating_sweep,
)
from arspectwin.simulate.m1_pipeline_index import (
    validate_m1_pipeline_index,
    write_m1_pipeline_index,
)
from arspectwin.simulate.m1_pre_experiment_index import (
    build_m1_pre_experiment_index,
    validate_m1_pre_experiment_index,
    write_m1_pre_experiment_index,
)
from arspectwin.simulate.m1_simulation_demo import (
    build_m1_simulation_demo,
    validate_m1_simulation_demo,
    write_m1_simulation_demo,
)
from arspectwin.simulate.m1_simulation_job import (
    inspect_m1_simulation_job,
    run_m1_simulation_job,
    submit_m1_simulation_job,
    validate_m1_simulation_job,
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
from arspectwin.simulate.m1_workbench import serve_m1_workbench
from arspectwin.simulate.synthetic_line_fit import LineFitRequest

app = typer.Typer(help="Traceable low-temperature argon OES research workflows.")
data_app = typer.Typer(help="Validate and inspect versioned data snapshots.")
instrument_app = typer.Typer(help="Validate and inspect spectrometer models.")
model_app = typer.Typer(help="Validate and inspect physical model configurations.")
simulate_app = typer.Typer(help="Validate and run reproducible synthetic-data workflows.")
experiment_app = typer.Typer(help="Inspect real OES and calibration files without modifying them.")
gate_app = typer.Typer(help="Audit research-stage prerequisites without promoting claims.")
review_app = typer.Typer(help="Inspect machine review packets and validate human decisions.")
audit_app = typer.Typer(help="Read-only integrity audits for versioned replay sidecars.")
run_app = typer.Typer(help="Validate, execute and port explicit software-only runs.")
app.add_typer(data_app, name="data")
app.add_typer(instrument_app, name="instrument")
app.add_typer(model_app, name="model")
app.add_typer(simulate_app, name="simulate")
app.add_typer(experiment_app, name="experiment")
app.add_typer(gate_app, name="gate")
app.add_typer(review_app, name="review")
app.add_typer(audit_app, name="audit")
app.add_typer(run_app, name="run")


def _run_error(error: Exception) -> None:
    typer.echo(str(error), err=True)
    raise typer.Exit(code=1) from error


@run_app.command("validate")
def run_validate(spec: Path) -> None:
    """Validate a RunSpec and its hash-bound configuration without executing it."""

    result = validate_run_spec(spec)
    typer.echo(json.dumps(result, ensure_ascii=False, sort_keys=True))
    if result["status"] != "valid":
        raise typer.Exit(code=1)


@simulate_app.command("fit-synthetic-line")
def fit_synthetic_line_command(request: Path) -> None:
    """Run the shared synthetic line fit with a JSON request."""
    try:
        result = fit_synthetic_line(LineFitRequest.model_validate_json(request.read_bytes()))
    except (OSError, ValueError, RuntimeError) as error:
        _run_error(error)
    typer.echo(result.model_dump_json())


@run_app.command("synthetic")
def run_synthetic(spec: Path) -> None:
    """Execute an explicitly synthetic run; no scientific validation is implied."""

    try:
        result = execute_synthetic_run(spec)
    except (OSError, ValueError, RuntimeError) as error:
        _run_error(error)
    typer.echo(json.dumps(result, ensure_ascii=False, sort_keys=True))


@run_app.command("validate-artifact")
def run_validate_artifact(directory: Path) -> None:
    """Rebuild and verify a completed synthetic run receipt and inventory."""

    try:
        result = validate_run_artifact(directory)
    except (OSError, ValueError, RuntimeError) as error:
        _run_error(error)
    typer.echo(json.dumps(result, ensure_ascii=False, sort_keys=True))


@run_app.command("backup")
def run_backup(directory: Path, archive: Path) -> None:
    """Create a hash-bound portable ZIP and sidecar receipt."""

    try:
        result = backup_run(directory, archive)
    except (OSError, ValueError, RuntimeError) as error:
        _run_error(error)
    typer.echo(json.dumps(result, ensure_ascii=False, sort_keys=True))


@run_app.command("restore")
def run_restore(archive: Path, output: Path) -> None:
    """Verify every ZIP entry before restoring into a new directory."""

    try:
        result = restore_run(archive, output)
    except (OSError, ValueError, RuntimeError) as error:
        _run_error(error)
    typer.echo(json.dumps(result, ensure_ascii=False, sort_keys=True))


@run_app.command("validate-portable")
def run_validate_portable(receipt: Path, archive: Path) -> None:
    """Verify a portable sidecar receipt against its archive."""

    try:
        result = validate_portable_receipt(receipt, archive)
    except (OSError, ValueError, RuntimeError) as error:
        _run_error(error)
    typer.echo(json.dumps(result, ensure_ascii=False, sort_keys=True))


@app.command()
def info() -> None:
    """Print software status without claiming a validated physical model."""

    typer.echo(f"ArSpecTwin {__version__}")
    typer.echo("research prototype; no bundled atomic database or diagnostic claim")


@app.command("cr-research")
def cr_research(
    out: Annotated[Path, typer.Option(help="New JSON result file.")],
    model_id: str = "crv12_306state",
    asset_root: Path | None = None,
    mode: str = "fixed_ne",
    te: Annotated[float, typer.Option(help="Electron temperature in eV.")] = 2.0,
    ne: Annotated[float | None, typer.Option(help="Electron number density in m^-3.")] = None,
    total: Annotated[float, typer.Option(help="Total argon number density in m^-3.")] = 1e18,
    los_m: float = 0.05,
    min_nm: float = 300.0,
    max_nm: float = 900.0,
    gaussian_sigma_nm: float = 0.05,
    instrument_fwhm_nm: float = 0.2,
    pixel_count: int = 2048,
    exposure_s: float = 0.01,
    without_lines: bool = False,
) -> None:
    """Export a registered CR theory spectrum and an uncalibrated virtual observation."""
    from arspectwin.simulate.cr_research import CRResearchRequest, run_cr_research_spectrum

    try:
        if out.exists():
            raise FileExistsError(f"refusing to overwrite: {out}")
        request = CRResearchRequest.model_validate({
            "model_id": model_id, "mode": mode, "te_eV": te,
            "ne_m3": 1e17 if ne is None and mode == "fixed_ne" else ne,
            "total_ar_m3": total, "los_m": los_m, "min_nm": min_nm, "max_nm": max_nm,
            "gaussian_sigma_nm": gaussian_sigma_nm, "instrument_fwhm_nm": instrument_fwhm_nm,
            "exposure_s": exposure_s, "pixel_count": pixel_count,
            "include_lines": not without_lines,
        })
        result = run_cr_research_spectrum(request, asset_root=asset_root)
        payload = result.model_dump_json() + "\n"
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("x", encoding="utf-8", newline="\n") as output:
            output.write(payload)
    except (KeyError, OSError, ValueError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"{result.model_id} {result.applicability_status} "
               f"{result.line_count} lines -> {out}")


@app.command("cr-models")
def cr_models(
    asset_root: Path | None = None,
    registry: Path | None = None,
    skip_hash: bool = False,
) -> None:
    """List registry-bound CR research models, availability, license and evidence metadata."""
    from arspectwin.simulate.cr_research import list_cr_research_models

    try:
        catalog = list_cr_research_models(
            asset_root=asset_root, registry_path=registry, verify_hashes=not skip_hash,
        )
    except (KeyError, OSError, ValueError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=1) from error
    typer.echo(catalog.model_dump_json(indent=2))


@app.command("cr-restore")
def cr_restore(
    model_id: Annotated[str, typer.Option(help="Registered CR model id.")],
    asset_root: Annotated[Path, typer.Option(help="Explicit asset root destination.")],
    bundle_dir: Annotated[Path | None, typer.Option(help="Local hash-locked bundle root.")] = None,
) -> None:
    """Restore a registered model into an explicit asset root from local source or bundle."""
    from arspectwin.simulate.cr_model_registry import (
        restore_model_asset,
        restore_model_bundle,
        verify_restored_asset,
    )

    try:
        if bundle_dir is not None:
            restored = restore_model_bundle(bundle_dir, asset_root, model_id=model_id)
        else:
            restored = restore_model_asset(model_id, asset_root)
        verified = verify_restored_asset(model_id, asset_root)
    except (KeyError, OSError, ValueError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=1) from error
    typer.echo(json.dumps(
        {"restored": restored, "verified": verified}, ensure_ascii=False, indent=2,
    ))


@app.command("cr-package")
def cr_package(
    model_id: Annotated[str, typer.Option(help="Registered CR model id.")],
    destination: Annotated[Path, typer.Option(help="Bundle destination root.")],
) -> None:
    """Create a local-only hash-locked model bundle with source and license metadata."""
    from arspectwin.simulate.cr_model_registry import package_model_bundle

    try:
        result = package_model_bundle(model_id, destination)
    except (KeyError, OSError, ValueError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=1) from error
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


@simulate_app.command("wall-return-csv")
def simulate_wall_return_csv(config: Path, result_dir: Path, csv_dir: Path) -> None:
    """Run the repository wall-return example and export its synthetic pixel CSV."""

    checkout = Path.cwd()
    if (checkout / "pyproject.toml").is_file() and (
        checkout / "workflows/run_m2_return_to_csv.py"
    ).is_file():
        checkout_path = str(checkout)
        if checkout_path not in sys.path:
            sys.path.insert(0, checkout_path)
    try:
        workflow = importlib.import_module("workflows.run_m2_return_to_csv")
    except ModuleNotFoundError as error:
        if error.name not in {"workflows", "workflows.run_m2_return_to_csv"}:
            raise
        typer.echo(
            "Wall-return example requires the project checkout and saved research artifacts; "
            "run this command from the project root in the project environment.",
            err=True,
        )
        raise typer.Exit(code=1) from error
    try:
        workflow.run_and_export(config, result_dir, csv_dir)
    except (OSError, ValueError, ValidationError, RuntimeError) as error:
        typer.echo(f"Wall-return simulation or export failed: {error}", err=True)
        raise typer.Exit(code=1) from error


@simulate_app.command("detector-band")
def simulate_detector_band(
    source: Path,
    output: Path,
    min_nm: Annotated[float, typer.Option("--min-nm", help="Lower wavelength edge in nm.")],
    max_nm: Annotated[float, typer.Option("--max-nm", help="Upper wavelength edge in nm.")],
) -> None:
    """Report geometric bounds for a saved repository detector-window simulation."""

    checkout = Path.cwd()
    if (checkout / "pyproject.toml").is_file() and (
        checkout / "workflows/report_m2_detector_band.py"
    ).is_file():
        checkout_path = str(checkout)
        if checkout_path not in sys.path:
            sys.path.insert(0, checkout_path)
    try:
        workflow = importlib.import_module("workflows.report_m2_detector_band")
    except ModuleNotFoundError as error:
        if error.name not in {"workflows", "workflows.report_m2_detector_band"}:
            raise
        typer.echo(
            "Detector-band report requires the project checkout; run from its root.", err=True
        )
        raise typer.Exit(code=1) from error
    try:
        workflow.report(source, output, min_nm, max_nm)
    except (OSError, ValueError, ValidationError, RuntimeError) as error:
        typer.echo(f"Detector-band report failed: {error}", err=True)
        raise typer.Exit(code=1) from error


def _repository_workflow(module: str, filename: str) -> object:
    """Load a repository-only workflow, with a clear installed-package boundary."""

    checkout = Path.cwd()
    if (
        (checkout / "pyproject.toml").is_file()
        and (checkout / "workflows" / filename).is_file()
        and str(checkout) not in sys.path
    ):
        sys.path.insert(0, str(checkout))
    try:
        return importlib.import_module(module)
    except ModuleNotFoundError as error:
        if error.name not in {"workflows", module}:
            raise
        typer.echo("This command requires the project checkout; run from its root.", err=True)
        raise typer.Exit(code=1) from error


@simulate_app.command("instrument-window")
def simulate_instrument_window(
    source: Path,
    output: Path,
    min_nm: Annotated[float, typer.Option("--min-nm", help="Lower wavelength edge in nm.")],
    max_nm: Annotated[float, typer.Option("--max-nm", help="Upper wavelength edge in nm.")],
    pixels: Annotated[int, typer.Option("--pixels", help="Number of detector pixels.")],
) -> None:
    """Propagate a saved population through a repository detector window."""

    workflow = _repository_workflow(
        "workflows.simulate_m2_instrument_window", "simulate_m2_instrument_window.py"
    )
    try:
        workflow.run(source, output, min_nm, max_nm, pixels)  # type: ignore[attr-defined]
    except (OSError, ValueError, ValidationError, RuntimeError) as error:
        typer.echo(f"Instrument-window simulation failed: {error}", err=True)
        raise typer.Exit(code=1) from error


@simulate_app.command("export-instrument-window")
def export_instrument_window(source: Path, output: Path) -> None:
    """Export a repository detector-window result as a pixel CSV."""

    workflow = _repository_workflow(
        "workflows.export_m2_instrument_window", "export_m2_instrument_window.py"
    )
    try:
        workflow.export(source, output)  # type: ignore[attr-defined]
    except (OSError, ValueError, ValidationError, RuntimeError) as error:
        typer.echo(f"Instrument-window export failed: {error}", err=True)
        raise typer.Exit(code=1) from error


def _figure_python() -> Path:
    return Path.home() / ".workbuddy/binaries/python/envs/default/Scripts/python.exe"


@simulate_app.command("plot-instrument-window")
def plot_instrument_window(source: Path, output: Path) -> None:
    """Plot an existing repository detector window without recomputing it."""

    checkout = Path.cwd()
    if (
        not (checkout / "pyproject.toml").is_file()
        or not (checkout / "workflows/plot_m2_instrument_window.py").is_file()
    ):
        typer.echo("This command requires the project checkout; run from its root.", err=True)
        raise typer.Exit(code=1)
    try:
        completed = subprocess.run(
            [
                str(_figure_python()),
                "-B",
                "-X",
                "utf8",
                "-m",
                "workflows.plot_m2_instrument_window",
                str(source),
                str(output),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except OSError as error:
        typer.echo(f"Figure environment unavailable: {error}", err=True)
        raise typer.Exit(code=1) from error
    if completed.returncode:
        typer.echo(f"Instrument-window plot failed: {completed.stderr.strip()}", err=True)
        raise typer.Exit(code=1)
    typer.echo(f"Saved bilingual spectrum figures to {output}")


@audit_app.command("protocol-replay")
def audit_protocol_replay(
    sidecar_path: Path,
    project_root: Annotated[
        Path, typer.Option(help="Root used to resolve sidecar file references.")
    ],
) -> None:
    """Print a read-only JSON audit of a protocol replay sidecar and its file bindings."""

    try:
        report = inspect_protocol_replay_sidecar(sidecar_path, project_root=project_root)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"protocol replay audit failed: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(report.model_dump_json(indent=2, by_alias=True))


@audit_app.command("context-identity")
def audit_context_identity(
    sidecar_path: Path,
    project_root: Annotated[
        Path, typer.Option(help="Root used to resolve sidecar source references.")
    ],
) -> None:
    """Print a read-only audit of context identity and explicitly supplied sources."""

    try:
        sidecar = load_context_identity_sidecar(sidecar_path, project_root=project_root)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"context identity audit failed: {error}", err=True)
        raise typer.Exit(code=1) from error

    checked = [role.role for role in sidecar.identity.roles if role.source_ref is not None]
    not_provided = [role.role for role in sidecar.identity.roles if role.source_ref is None]
    typer.echo(
        json.dumps(
            {
                "schema": "arspectwin.context-identity-audit/1.0.0",
                "status": "audit_completed",
                "legacy_context_id": sidecar.legacy_context_id,
                "legacy_relation": sidecar.legacy_relation,
                "context_v2_id": sidecar.identity.id,
                "sources_checked": checked,
                "sources_not_provided": not_provided,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


@data_app.command("validate")
def validate_data(
    path: Path,
    expected_sha256: Annotated[str | None, typer.Option("--expected-sha256")] = None,
) -> None:
    """Validate an atomic-data YAML snapshot and print its identity."""

    try:
        loaded = load_atomic_snapshot(path, expected_sha256=expected_sha256)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid snapshot: {loaded.snapshot.snapshot_id}")
    typer.echo(f"levels: {len(loaded.snapshot.levels)}")
    typer.echo(f"transitions: {len(loaded.snapshot.transitions)}")
    typer.echo(f"file hash: {loaded.file_hash}")
    typer.echo(f"integrity: {loaded.integrity_status}; not scientific or redistribution approval")


@data_app.command("validate-source-manifest")
def validate_source_data(
    path: Path,
    data_root: Annotated[Path, typer.Option("--data-root")],
    expected_sha256: Annotated[str | None, typer.Option("--expected-sha256")] = None,
    atomic: Annotated[bool, typer.Option("--atomic/--no-atomic")] = False,
    for_release: Annotated[bool, typer.Option("--for-release/--local-use")] = False,
) -> None:
    """Check source artifact bytes without rewriting manifests or approving physics."""
    from arspectwin.atomic.manifest import (
        load_atomic_snapshot_from_manifest,
        validate_source_manifest,
    )

    try:
        checked = validate_source_manifest(
            path, data_root=data_root, expected_sha256=expected_sha256, for_release=for_release
        )
        snapshot = None
        if atomic:
            snapshot = load_atomic_snapshot_from_manifest(
                path, data_root=data_root, expected_sha256=checked.manifest.file_hash,
                for_release=for_release,
            )
        record = {
            "manifest_id": checked.manifest.manifest_id,
            "manifest_sha256": checked.manifest.file_hash,
            "manifest_integrity": checked.manifest.integrity_status,
            "artifact_integrity": "verified",
            "checked_artifact_count": len(checked.checked_paths),
            "snapshot_id": None if snapshot is None else snapshot.snapshot.snapshot_id,
            "review_status": checked.manifest.review_status,
            "redistribution_allowed": checked.manifest.redistribution_allowed,
            "commercial_use_allowed": checked.manifest.commercial_use_allowed,
            "human_review_granted": checked.manifest.human_review_granted,
            "unverified_references": checked.manifest.unverified_references,
            "scientific_validation_performed": False,
        }
    except (OSError, ValueError) as error:
        typer.echo(f"invalid source manifest: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(json.dumps(record, ensure_ascii=False, indent=2))


@data_app.command("photon-energy-audit")
def photon_energy_audit(
    snapshot_path: Path,
    selection_path: Annotated[
        Path | None, typer.Option("--selection", help="Optional line-selection YAML.")
    ] = None,
    output_path: Annotated[
        Path | None, typer.Option("--output", help="New JSON file; never overwritten.")
    ] = None,
) -> None:
    """Compare legacy hc/lambda photon energies with level-energy gaps (read-only)."""

    from arspectwin.spectra.photon_energy import audit_photon_energy_conventions

    try:
        loaded = load_atomic_snapshot(snapshot_path)
        transitions = None
        selection_hash = None
        if selection_path is not None:
            selection = load_line_selection(selection_path)
            transitions = match_line_selection(loaded.snapshot, selection)
            selection_hash = file_sha256(selection_path)
        audit = audit_photon_energy_conventions(loaded.snapshot, transitions)
        record = audit.record()
        record["inputs"] = {
            "snapshot_path": str(snapshot_path),
            "snapshot_file_hash": loaded.file_hash,
            "selection_path": None if selection_path is None else str(selection_path),
            "selection_file_hash": selection_hash,
        }
        record["software_version"] = __version__
        if output_path is not None:
            if output_path.exists():
                raise ValueError(f"refusing to overwrite existing output: {output_path}")
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with output_path.open("x", encoding="utf-8") as stream:
                json.dump(record, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"audit failed: {error}", err=True)
        raise typer.Exit(code=1) from error
    summary = audit.summary()
    typer.echo(f"snapshot: {audit.snapshot_id}")
    for key, value in summary.items():
        typer.echo(f"{key}: {value}")
    if output_path is not None:
        typer.echo(f"written: {output_path}")


@data_app.command("import-nist-asd")
def import_nist_asd(
    input_path: Path,
    output_path: Path,
    wavelength_min_nm: float = typer.Option(650.0),
    wavelength_max_nm: float = typer.Option(950.0),
    only_4p_to_4s: bool = typer.Option(True),
    require_observed_wavelength: bool = typer.Option(True),
    access_date: str = typer.Option(..., help="Download date in YYYY-MM-DD format."),
    source_version: str = typer.Option("5.12"),
) -> None:
    """Convert a saved official NIST ASD TSV export into a validated local snapshot."""

    try:
        parsed_date = date.fromisoformat(access_date)
        snapshot = snapshot_from_nist_asd_tsv(
            input_path,
            wavelength_min_nm=wavelength_min_nm,
            wavelength_max_nm=wavelength_max_nm,
            access_date=parsed_date,
            source_version=source_version,
            only_4p_to_4s=only_4p_to_4s,
            require_observed_wavelength=require_observed_wavelength,
        )
        written = write_atomic_snapshot_yaml(snapshot, output_path)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"import failed: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"snapshot: {snapshot.snapshot_id}")
    typer.echo(f"levels: {len(snapshot.levels)}")
    typer.echo(f"transitions: {len(snapshot.transitions)}")
    typer.echo(f"written: {written}")


@data_app.command("validate-rates")
def validate_rates(path: Path) -> None:
    """Validate an externally generated electron-impact rate-coefficient snapshot."""

    try:
        snapshot = load_rate_coefficient_snapshot(path)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid: {error}", err=True)
        raise typer.Exit(code=1) from error
    groups = sorted({process.process_group for process in snapshot.processes})
    typer.echo(f"valid rate snapshot: {snapshot.snapshot_id}")
    typer.echo(f"contributor database: {snapshot.contributor_database}")
    typer.echo(f"field range: {snapshot.reduced_field_Td[0]}-{snapshot.reduced_field_Td[-1]} Td")
    typer.echo(f"processes: {len(snapshot.processes)}")
    typer.echo(f"process groups: {groups}")
    typer.echo(f"redistribution allowed: {snapshot.redistribution_allowed}")


@data_app.command("import-bolsig-table")
def import_bolsig_table(
    table_path: Path,
    metadata_path: Path,
    cross_section_path: Path,
    atomic_snapshot_path: Path,
    solver_input_path: Path,
    output_path: Path,
    topology_path: Annotated[Path, typer.Option("--topology", help="Reduced CR topology YAML")],
    request_bundle_path: Annotated[
        Path, typer.Option("--request-bundle", help="Validated BOLSIG+ request bundle")
    ],
) -> None:
    """Import a checked BOLSIG+ interchange table into a ground-excitation rate snapshot."""

    failure_path = output_path.with_suffix(".failures.yaml")
    try:
        table_text = table_path.read_text(encoding="utf-8-sig")
        parsed = parse_bolsig_rate_table_csv(table_text)
        table_hash = file_sha256(table_path).removeprefix("sha256:")
        if parsed.failures:
            written_failure = write_bolsig_import_failures_yaml(
                parsed,
                failure_path,
                solver_output_sha256=table_hash,
            )
            raise ValueError(
                f"table has {len(parsed.failures)} failed rows; report: {written_failure}"
            )
        metadata = load_bolsig_run_metadata(metadata_path)
        request = validate_bolsig_run_request_bundle(request_bundle_path).request
        atomic = load_atomic_snapshot(atomic_snapshot_path)
        topology = load_reduced_cr_topology(topology_path)
        validate_reduced_cr_topology(topology.topology, atomic.snapshot, atomic.file_hash)
        cross_section_text = cross_section_path.read_text(encoding="utf-8-sig")
        cross_sections = parse_lxcat_cross_sections(cross_section_text)
        mapped = map_ground_excitation_to_atomic_levels(
            cross_sections,
            atomic.snapshot,
            tolerance_eV=request.mapping_tolerance_eV,
        )
        validate_bolsig_import_against_request(
            request,
            parsed,
            metadata=metadata,
            metadata_file_sha256=file_sha256(metadata_path),
            atomic=atomic,
            lxcat_dataset=cross_sections,
            lxcat_file_sha256=file_sha256(cross_section_path),
            mapped_processes=mapped,
        )
        snapshot = build_ground_excitation_snapshot(
            parsed,
            topology=topology.topology,
            metadata=metadata,
            mapped_processes=mapped,
            cross_section_sha256=file_sha256(cross_section_path).removeprefix("sha256:"),
            solver_input_sha256=file_sha256(solver_input_path).removeprefix("sha256:"),
            solver_output_sha256=table_hash,
            run_request_content_sha256=request.content_sha256,
            topology_file_sha256=topology.file_hash.removeprefix("sha256:"),
        )
        written = write_rate_coefficient_snapshot_yaml(snapshot, output_path)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"import failed: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"snapshot: {snapshot.snapshot_id}")
    typer.echo(f"field points: {len(snapshot.reduced_field_Td)}")
    typer.echo(f"processes: {len(snapshot.processes)}")
    typer.echo(f"written: {written}")


@data_app.command("inspect-lxcat-mapping")
def inspect_lxcat_mapping(
    cross_section_path: Path,
    atomic_snapshot_path: Path,
    mapping_tolerance_eV: float = typer.Option(0.01),
) -> None:
    """Print the exact LXCat-to-atomic mapping and interchange-table column header."""

    try:
        atomic = load_atomic_snapshot(atomic_snapshot_path)
        dataset = parse_lxcat_cross_sections(cross_section_path.read_text(encoding="utf-8-sig"))
        mapped = map_ground_excitation_to_atomic_levels(
            dataset,
            atomic.snapshot,
            tolerance_eV=mapping_tolerance_eV,
        )
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"mapping failed: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("process_id,atomic_level_id,process_group,threshold_eV")
    for process in mapped:
        typer.echo(
            f"{process.process_id},{process.atomic_level_id},"
            f"{process.process_group},{process.threshold_eV}"
        )
    typer.echo("interchange header:")
    typer.echo(",".join(["reduced_field_Td", *(process.process_id for process in mapped)]))


@data_app.command("prepare-bolsig-request")
def prepare_bolsig_request(
    config_path: Path,
    metadata_path: Path,
    cross_section_path: Path,
    atomic_snapshot_path: Path,
    output_directory: Path,
) -> None:
    """Prepare a solver-neutral, explicitly unexecuted external BOLSIG+ handoff bundle."""

    try:
        loaded_config = load_bolsig_run_request_config(config_path)
        metadata = load_bolsig_run_metadata(metadata_path)
        atomic = load_atomic_snapshot(atomic_snapshot_path)
        dataset = parse_lxcat_cross_sections(cross_section_path.read_text(encoding="utf-8-sig"))
        request = build_bolsig_run_request(
            config=loaded_config.config,
            config_file_sha256=loaded_config.file_hash,
            metadata=metadata,
            metadata_file_sha256=file_sha256(metadata_path),
            atomic=atomic,
            lxcat_dataset=dataset,
            lxcat_file_sha256=file_sha256(cross_section_path),
        )
        written = write_bolsig_run_request_bundle(request, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"BOLSIG+ request preparation failed: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"request: {request.request_id}")
    typer.echo(f"status: {request.status}")
    typer.echo(f"field points: {len(request.reduced_field_Td)}")
    typer.echo(f"process columns: {len(request.processes)}")
    typer.echo(f"bundle: {written}")


@data_app.command("validate-bolsig-request")
def validate_bolsig_request(directory: Path) -> None:
    """Verify an unexecuted BOLSIG+ handoff bundle and all derived files."""

    try:
        validated = validate_bolsig_run_request_bundle(directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid BOLSIG+ request bundle: {error}", err=True)
        raise typer.Exit(code=1) from error
    request = validated.request
    typer.echo(f"valid BOLSIG+ request: {request.request_id}")
    typer.echo(f"status: {request.status}")
    typer.echo(f"files: {validated.file_count}; process columns: {len(request.processes)}")
    typer.echo("rate coefficients present: false")


@instrument_app.command("validate")
def validate_instrument(path: Path) -> None:
    """Validate a spectrometer YAML model and print its scope and identity."""

    try:
        loaded = load_general_spectrometer_config(path)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid: {error}", err=True)
        raise typer.Exit(code=1) from error
    scope = "simulation assumptions" if loaded.config.simulation_assumption_only else "calibration"
    typer.echo(f"valid instrument model: {loaded.model.model_id}")
    typer.echo(f"scope: {scope}")
    typer.echo(f"pixels: {loaded.model.pixel_centers_m.size}")
    typer.echo(f"file hash: {loaded.file_hash}")



@instrument_app.command("prepare-calibration-request")
def prepare_calibration_request(
    config_path: Path,
    instrument_path: Path,
    output_directory: Path,
) -> None:
    """Prepare a provenance-bound calibration request containing no measured values."""

    try:
        loaded_config = load_calibration_acquisition_request_config(config_path)
        instrument = load_general_spectrometer_config(instrument_path)
        request = build_calibration_acquisition_request(
            config=loaded_config.config,
            config_file_sha256=loaded_config.file_hash,
            instrument=instrument,
        )
        written = write_calibration_acquisition_request_bundle(request, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"calibration request preparation failed: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"request: {request.request_id}")
    typer.echo(f"status: {request.status}")
    typer.echo(f"required tables: {len(request.tables)}")
    typer.echo("calibration values present: false")
    typer.echo(f"bundle: {written}")


@instrument_app.command("validate-calibration-request")
def validate_calibration_request(directory: Path) -> None:
    """Verify a blocked calibration acquisition request and every derived file."""

    try:
        validated = validate_calibration_acquisition_request_bundle(directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid calibration acquisition request: {error}", err=True)
        raise typer.Exit(code=1) from error
    request = validated.request
    typer.echo(f"valid calibration acquisition request: {request.request_id}")
    typer.echo(f"status: {request.status}")
    typer.echo(f"files: {validated.file_count}; required tables: {len(request.tables)}")
    typer.echo("calibration values present: false")


@instrument_app.command("validate-electronics")
def validate_detector_electronics(snapshot_path: Path, source_path: Path) -> None:
    """Validate an externally authored detector-electronics snapshot and exact source file."""

    try:
        loaded = load_detector_electronics_snapshot(snapshot_path)
        source_hash = file_sha256(source_path)
        if source_hash != f"sha256:{loaded.snapshot.source_sha256}":
            raise ValueError("detector electronics source hash does not match snapshot")
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid detector electronics snapshot: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid detector electronics snapshot: {loaded.snapshot.snapshot_id}")
    typer.echo(f"review: {loaded.snapshot.review_status}")
    typer.echo(f"source: {loaded.snapshot.source_name} {loaded.snapshot.source_version}")
    typer.echo(f"source hash: {source_hash}")
    typer.echo(f"snapshot file hash: {loaded.file_hash}")


@instrument_app.command("validate-ilsf-width-constraint")
def validate_ilsf_width_constraint_command(
    snapshot_path: Path,
    source_path: Path,
    instrument_config_path: Path,
    line_wavelengths_nm: list[float],
) -> None:
    """Require an independent, reviewed ILSF-width source covering all fit lines."""

    try:
        instrument = load_general_spectrometer_config(instrument_config_path)
        loaded = require_independent_ilsf_width_constraint(
            snapshot_path,
            source_path,
            instrument.model,
            [wavelength_nm * 1e-9 for wavelength_nm in line_wavelengths_nm],
        )
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"ILSF width constraint unavailable: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"usable independent ILSF constraint: {loaded.snapshot.snapshot_id}")
    typer.echo(f"width m: {loaded.snapshot.ilsf_fwhm_m:.12g}")
    typer.echo(f"standard uncertainty m: {loaded.snapshot.standard_uncertainty_m:.12g}")
    typer.echo(f"source hash: {loaded.source_file_sha256}")
    typer.echo(f"snapshot file hash: {loaded.snapshot_file_sha256}")


@model_app.command("screen-m1-lines")
def screen_m1_lines(
    screen_config_path: Path,
    atomic_snapshot_path: Path,
    line_selection_path: Path,
    instrument_config_path: Path,
) -> None:
    """Compare baseline and nominal bright/isolated M1 line sets without choosing a winner."""

    try:
        loaded_config = load_m1_candidate_screen_config(screen_config_path)
        config = loaded_config.config
        atomic = load_atomic_snapshot(atomic_snapshot_path)
        selection_hash = file_sha256(line_selection_path)
        selection = load_line_selection(line_selection_path)
        baseline = match_line_selection(atomic.snapshot, selection)
        instrument = load_general_spectrometer_config(instrument_config_path)
        if not instrument.config.simulation_assumption_only:
            raise ValueError("M1 candidate screen requires a simulation-assumption-only instrument")
        result = screen_m1_line_candidates(
            atomic.snapshot,
            baseline,
            atomic.snapshot.transitions,
            instrument.model,
            reference_excitation_temperature_eV=config.reference_excitation_temperature_eV,
            total_upper_column_density_m2=config.total_upper_column_density_m2,
            intrinsic_gaussian_sigma_m=config.intrinsic_gaussian_sigma_m,
            coverage_min_m=config.coverage_min_nm * 1e-9,
            coverage_max_m=config.coverage_max_nm * 1e-9,
            line_window_half_width_m=config.line_window_half_width_m,
            minimum_fit_pixels=config.minimum_fit_pixels,
            minimum_separation_local_fwhm=config.minimum_separation_local_fwhm,
        )
        for path, expected in (
            (loaded_config.path, loaded_config.file_hash),
            (atomic.path, atomic.file_hash),
            (line_selection_path, selection_hash),
            (instrument.path, instrument.file_hash),
        ):
            if file_sha256(path) != expected:
                raise ValueError(f"M1 candidate-screen source changed: {path.name}")
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 candidate screen blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"status: {result.status}; simulation assumptions only")
    typer.echo(f"screen: {config.screen_id}; baseline selection: {selection.selection_id}")
    typer.echo(f"selection review: {selection.review_status}")
    typer.echo(
        f"reference excitation temperature: {config.reference_excitation_temperature_eV:.9g} eV; "
        f"selected-upper column density: {config.total_upper_column_density_m2:.9g} m^-2"
    )
    typer.echo(
        f"intrinsic Gaussian sigma: {config.intrinsic_gaussian_sigma_m:.9g} m; "
        f"minimum pair separation: {config.minimum_separation_local_fwhm:.9g} local FWHM"
    )
    statuses = [record.status for record in result.candidate_build.pool_records]
    typer.echo(
        f"pool selected: {statuses.count('selected')}; "
        f"rejected proximity: {statuses.count('rejected_proximity')}; "
        f"rejected saturation: {statuses.count('rejected_saturation')}; "
        f"not selected: {statuses.count('not_selected')}; "
        f"not evaluated: {statuses.count('not_evaluated')}"
    )
    typer.echo(
        "nominal candidate transition IDs: "
        + ", ".join(line.transition_id for line in result.candidate_build.selected_transitions)
    )
    for record in result.set_records:
        typer.echo(
            f"{record.set_id}: {record.status}; lines: {len(record.selected_transition_ids)}"
        )
        audit = record.energy_audit
        point = record.fisher_point
        if audit is not None:
            typer.echo(
                f"  upper levels: {audit.unique_upper_level_count}; "
                f"energy span: {audit.upper_energy_span_eV:.9g} eV; "
                f"adjacent <1 FWHM: {audit.adjacent_pairs_closer_than_one_fwhm}"
            )
        if point is not None:
            typer.echo(
                f"  rank: {point.numerical_rank}; "
                f"sigma ln(excitation temperature): "
                f"{point.sigma_ln_excitation_temperature}; "
                f"peak nominal SNR: {point.peak_signal_to_noise}; "
                f"saturated fit-window pixels: {point.saturated_pixel_count}"
            )
        if record.reason_code is not None:
            typer.echo(f"  reason: {record.reason_code}")
    typer.echo(f"config file hash: {loaded_config.file_hash}")
    typer.echo(f"atomic file hash: {atomic.file_hash}")
    typer.echo(f"selection file hash: {selection_hash}")
    typer.echo(f"instrument file hash: {instrument.file_hash}")
    for source in result.source_records:
        typer.echo(
            f"source: {source.source_id}; version: {source.source_version}; "
            f"access: {source.access_date}; hash: {source.source_hash}; "
            f"rights: {source.license_status.value}"
        )
    typer.echo("scientific or experimental winner: not evaluated")
    if result.status != "evaluated":
        raise typer.Exit(code=1)


@model_app.command("test-m1-line-robustness")
def test_m1_line_robustness(
    screen_config_path: Path,
    robustness_config_path: Path,
    atomic_snapshot_path: Path,
    line_selection_path: Path,
    instrument_config_path: Path,
) -> None:
    """Recompute frozen M1 line sets under hypothetical response/ILSF tilts."""

    try:
        screen_loaded = load_m1_candidate_screen_config(screen_config_path)
        robustness_loaded = load_m1_instrument_robustness_config(robustness_config_path)
        atomic = load_atomic_snapshot(atomic_snapshot_path)
        selection_hash = file_sha256(line_selection_path)
        selection = load_line_selection(line_selection_path)
        baseline = match_line_selection(atomic.snapshot, selection)
        instrument = load_general_spectrometer_config(instrument_config_path)
        if not instrument.config.simulation_assumption_only:
            raise ValueError("M1 robustness requires a simulation-assumption-only instrument")
        config = screen_loaded.config
        screen = screen_m1_line_candidates(
            atomic.snapshot,
            baseline,
            atomic.snapshot.transitions,
            instrument.model,
            reference_excitation_temperature_eV=config.reference_excitation_temperature_eV,
            total_upper_column_density_m2=config.total_upper_column_density_m2,
            intrinsic_gaussian_sigma_m=config.intrinsic_gaussian_sigma_m,
            coverage_min_m=config.coverage_min_nm * 1e-9,
            coverage_max_m=config.coverage_max_nm * 1e-9,
            line_window_half_width_m=config.line_window_half_width_m,
            minimum_fit_pixels=config.minimum_fit_pixels,
            minimum_separation_local_fwhm=config.minimum_separation_local_fwhm,
        )
        result = evaluate_m1_line_set_instrument_robustness(
            atomic.snapshot,
            screen,
            config,
            instrument.model,
            robustness_loaded.config,
            nominal_screen_config_file_sha256=screen_loaded.file_hash,
        )
        for path, expected in (
            (screen_loaded.path, screen_loaded.file_hash),
            (robustness_loaded.path, robustness_loaded.file_hash),
            (atomic.path, atomic.file_hash),
            (line_selection_path, selection_hash),
            (instrument.path, instrument.file_hash),
        ):
            if file_sha256(path) != expected:
                raise ValueError(f"M1 robustness input changed: {path.name}")
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 line-set robustness blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"status: {result.status}; simulation assumptions only")
    typer.echo(
        f"robustness: {robustness_loaded.config.robustness_id}; frozen screen: {config.screen_id}"
    )
    typer.echo(
        "perturbations: hypothetical, correctly specified instrument models; "
        "not measured calibration or miscalibration bias"
    )
    for variant in result.variants:
        baseline_record, alternative_record = variant.set_records
        typer.echo(
            f"{variant.variant_id}: baseline {baseline_record.status}; "
            f"alternative {alternative_record.status}; "
            f"response tilt {variant.response_tilt_fraction:+.3f}; "
            f"ILSF FWHM tilt {variant.ilsf_fwhm_tilt_fraction:+.3f}; "
            f"sigma ln(excitation temperature) ratio "
            f"{variant.sigma_ln_excitation_temperature_ratio}"
        )
        for record in variant.set_records:
            typer.echo(
                f"  {record.set_id}: rank {record.numerical_rank}; "
                f"sigma ln(excitation temperature) "
                f"{record.sigma_ln_excitation_temperature}; "
                f"fit pixels {record.fit_pixel_count}; "
                f"saturated pixels {record.saturated_fit_window_pixel_count}; "
                f"peak nominal SNR {record.peak_nominal_signal_to_noise}; "
                f"reason {record.reason_code}"
            )
    typer.echo(f"screen config file hash: {screen_loaded.file_hash}")
    typer.echo(f"robustness config file hash: {robustness_loaded.file_hash}")
    typer.echo(f"atomic file hash: {atomic.file_hash}")
    typer.echo(f"selection file hash: {selection_hash}")
    typer.echo(f"instrument file hash: {instrument.file_hash}")
    for source in result.source_records:
        typer.echo(
            f"source: {source.source_id}; version: {source.source_version}; "
            f"access: {source.access_date}; hash: {source.source_hash}; "
            f"rights: {source.license_status.value}"
        )
    typer.echo(f"scientific use: {result.scientific_use_status}")
    typer.echo("scientific or experimental winner: not evaluated")
    if result.status != "evaluated":
        raise typer.Exit(code=1)


@model_app.command("test-m1-calibration-bias")
def test_m1_calibration_bias(
    screen_config_path: Path,
    robustness_config_path: Path,
    bias_config_path: Path,
    atomic_snapshot_path: Path,
    line_selection_path: Path,
    instrument_config_path: Path,
) -> None:
    """Fit synthetic tilted-instrument M1 counts with the deliberately wrong nominal model."""

    try:
        screen_loaded = load_m1_candidate_screen_config(screen_config_path)
        robustness_loaded = load_m1_instrument_robustness_config(robustness_config_path)
        bias_loaded = load_m1_wrong_instrument_bias_config(bias_config_path)
        atomic = load_atomic_snapshot(atomic_snapshot_path)
        selection_hash = file_sha256(line_selection_path)
        selection = load_line_selection(line_selection_path)
        baseline = match_line_selection(atomic.snapshot, selection)
        instrument = load_general_spectrometer_config(instrument_config_path)
        if not instrument.config.simulation_assumption_only:
            raise ValueError("M1 mismatch bias requires a simulation-assumption-only instrument")
        config = screen_loaded.config
        screen = screen_m1_line_candidates(
            atomic.snapshot,
            baseline,
            atomic.snapshot.transitions,
            instrument.model,
            reference_excitation_temperature_eV=config.reference_excitation_temperature_eV,
            total_upper_column_density_m2=config.total_upper_column_density_m2,
            intrinsic_gaussian_sigma_m=config.intrinsic_gaussian_sigma_m,
            coverage_min_m=config.coverage_min_nm * 1e-9,
            coverage_max_m=config.coverage_max_nm * 1e-9,
            line_window_half_width_m=config.line_window_half_width_m,
            minimum_fit_pixels=config.minimum_fit_pixels,
            minimum_separation_local_fwhm=config.minimum_separation_local_fwhm,
        )
        result = evaluate_m1_wrong_instrument_bias(
            atomic.snapshot,
            screen,
            config,
            instrument.model,
            robustness_loaded.config,
            bias_loaded.config,
            nominal_screen_config_file_sha256=screen_loaded.file_hash,
            robustness_config_file_sha256=robustness_loaded.file_hash,
        )
        for path, expected in (
            (screen_loaded.path, screen_loaded.file_hash),
            (robustness_loaded.path, robustness_loaded.file_hash),
            (bias_loaded.path, bias_loaded.file_hash),
            (atomic.path, atomic.file_hash),
            (line_selection_path, selection_hash),
            (instrument.path, instrument.file_hash),
        ):
            if file_sha256(path) != expected:
                raise ValueError(f"M1 mismatch-bias input changed: {path.name}")
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 calibration-assumption bias blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"status: {result.status}; synthetic model mismatch only")
    typer.echo(
        f"bias study: {bias_loaded.config.bias_id}; "
        f"frozen screen: {config.screen_id}; "
        f"tilt assumptions: {robustness_loaded.config.robustness_id}"
    )
    typer.echo(
        "generating instrument: simulated tilt; fitting instrument: nominal; "
        "Asimov expected-linear counts, no random observation"
    )
    for variant in result.variants:
        baseline_record, alternative_record = variant.set_records
        typer.echo(
            f"{variant.variant_id}: baseline {baseline_record.status}; "
            f"alternative {alternative_record.status}; "
            f"response tilt {variant.response_tilt_fraction:+.3f}; "
            f"ILSF FWHM tilt {variant.ilsf_fwhm_tilt_fraction:+.3f}"
        )
        for record in variant.set_records:
            typer.echo(
                f"  {record.set_id}: log excitation-temperature bias "
                f"{record.log_excitation_temperature_bias}; "
                f"log column bias {record.log_total_upper_column_density_bias}; "
                f"log intrinsic-width bias {record.log_intrinsic_gaussian_sigma_bias}; "
                f"weighted RMS residual {record.weighted_rms_residual}; "
                f"chi-square {record.chi_square}; fit pixels {record.fit_pixel_count}; "
                f"saturated pixels {record.saturated_fit_window_pixel_count}; "
                f"evaluations {record.optimizer_evaluations}; bounds {record.active_bounds}; "
                f"reason {record.reason_code}"
            )
    typer.echo(f"screen config file hash: {screen_loaded.file_hash}")
    typer.echo(f"robustness config file hash: {robustness_loaded.file_hash}")
    typer.echo(f"bias config file hash: {bias_loaded.file_hash}")
    typer.echo(f"atomic file hash: {atomic.file_hash}")
    typer.echo(f"selection file hash: {selection_hash}")
    typer.echo(f"instrument file hash: {instrument.file_hash}")
    for source in result.source_records:
        typer.echo(
            f"source: {source.source_id}; version: {source.source_version}; "
            f"access: {source.access_date}; hash: {source.source_hash}; "
            f"rights: {source.license_status.value}"
        )
    typer.echo(f"scientific use: {result.scientific_use_status}")
    typer.echo("scientific or experimental winner: not evaluated")
    if result.status != "evaluated":
        raise typer.Exit(code=1)


@model_app.command("audit-m1-instrument-nuisance")
def audit_m1_instrument_nuisance(
    screen_config_path: Path,
    robustness_config_path: Path,
    nuisance_config_path: Path,
    atomic_snapshot_path: Path,
    line_selection_path: Path,
    instrument_config_path: Path,
) -> None:
    """Audit no-prior M1 response/ILSF tilt nuisance identifiability on frozen line sets."""

    try:
        screen_loaded = load_m1_candidate_screen_config(screen_config_path)
        robustness_loaded = load_m1_instrument_robustness_config(robustness_config_path)
        nuisance_loaded = load_m1_instrument_nuisance_fisher_config(nuisance_config_path)
        atomic = load_atomic_snapshot(atomic_snapshot_path)
        selection_hash = file_sha256(line_selection_path)
        selection = load_line_selection(line_selection_path)
        baseline = match_line_selection(atomic.snapshot, selection)
        instrument = load_general_spectrometer_config(instrument_config_path)
        if not instrument.config.simulation_assumption_only:
            raise ValueError("M1 nuisance audit requires a simulation-assumption-only instrument")
        config = screen_loaded.config
        screen = screen_m1_line_candidates(
            atomic.snapshot,
            baseline,
            atomic.snapshot.transitions,
            instrument.model,
            reference_excitation_temperature_eV=config.reference_excitation_temperature_eV,
            total_upper_column_density_m2=config.total_upper_column_density_m2,
            intrinsic_gaussian_sigma_m=config.intrinsic_gaussian_sigma_m,
            coverage_min_m=config.coverage_min_nm * 1e-9,
            coverage_max_m=config.coverage_max_nm * 1e-9,
            line_window_half_width_m=config.line_window_half_width_m,
            minimum_fit_pixels=config.minimum_fit_pixels,
            minimum_separation_local_fwhm=config.minimum_separation_local_fwhm,
        )
        result = evaluate_m1_instrument_nuisance_fisher(
            atomic.snapshot,
            screen,
            config,
            instrument.model,
            robustness_loaded.config,
            nuisance_loaded.config,
            nominal_screen_config_file_sha256=screen_loaded.file_hash,
            robustness_config_file_sha256=robustness_loaded.file_hash,
        )
        for path, expected in (
            (screen_loaded.path, screen_loaded.file_hash),
            (robustness_loaded.path, robustness_loaded.file_hash),
            (nuisance_loaded.path, nuisance_loaded.file_hash),
            (atomic.path, atomic.file_hash),
            (line_selection_path, selection_hash),
            (instrument.path, instrument.file_hash),
        ):
            if file_sha256(path) != expected:
                raise ValueError(f"M1 nuisance-audit input changed: {path.name}")
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 instrument-nuisance audit blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"status: {result.status}; no calibration prior; simulation assumptions only")
    typer.echo(
        f"nuisance audit: {nuisance_loaded.config.nuisance_id}; frozen screen: {config.screen_id}"
    )
    typer.echo(
        "temperature parameter: excitation temperature, not electron temperature; "
        "precision values are local no-prior Fisher assumptions"
    )
    for ablation in result.ablations:
        baseline_record, alternative_record = ablation.set_records
        typer.echo(
            f"{ablation.ablation_id}: baseline {baseline_record.status}; "
            f"alternative {alternative_record.status}; "
            f"parameters {ablation.parameter_count}; "
            f"response switch {ablation.enable_response_tilt}; "
            f"ILSF switch {ablation.enable_ilsf_fwhm_tilt}"
        )
        for record in ablation.set_records:
            typer.echo(
                f"  {record.set_id}: rank {record.numerical_rank}; "
                f"condition {record.condition_number}; "
                f"sigma ln(excitation temperature) "
                f"{record.sigma_ln_excitation_temperature}; "
                f"precision inflation {record.temperature_precision_inflation_vs_fixed}; "
                f"sigma response tilt {record.sigma_response_tilt_fraction}; "
                f"sigma ILSF tilt {record.sigma_ilsf_fwhm_tilt_fraction}; "
                f"corr ln(T)-response {record.correlation_ln_temperature_response_tilt}; "
                f"corr ln(T)-ILSF {record.correlation_ln_temperature_ilsf_tilt}; "
                f"corr ln(width)-ILSF "
                f"{record.correlation_ln_intrinsic_width_ilsf_tilt}; "
                f"response column norm {record.response_tilt_weighted_column_norm}; "
                f"ILSF column norm {record.ilsf_tilt_weighted_column_norm}; "
                f"fit pixels {record.fit_pixel_count}; "
                f"saturated pixels {record.saturated_fit_window_pixel_count}; "
                f"reason {record.reason_code}"
            )
    typer.echo(f"screen config file hash: {screen_loaded.file_hash}")
    typer.echo(f"robustness config file hash: {robustness_loaded.file_hash}")
    typer.echo(f"nuisance config file hash: {nuisance_loaded.file_hash}")
    typer.echo(f"atomic file hash: {atomic.file_hash}")
    typer.echo(f"selection file hash: {selection_hash}")
    typer.echo(f"instrument file hash: {instrument.file_hash}")
    for source in result.source_records:
        typer.echo(
            f"source: {source.source_id}; version: {source.source_version}; "
            f"access: {source.access_date}; hash: {source.source_hash}; "
            f"rights: {source.license_status.value}"
        )
    typer.echo(f"scientific use: {result.scientific_use_status}")
    typer.echo("experimental nuisance fit: not authorized")
    if result.status != "evaluated":
        raise typer.Exit(code=1)


@model_app.command("audit-m1-lines")
def audit_m1_lines(
    atomic_snapshot_path: Path,
    line_selection_path: Path,
    instrument_config_path: Path,
    reference_excitation_temperature_eV: float,
) -> None:
    """Inspect upper-energy leverage and line spacing without claiming resolution or accuracy."""

    try:
        atomic = load_atomic_snapshot(atomic_snapshot_path)
        selection_hash = file_sha256(line_selection_path)
        selection = load_line_selection(line_selection_path)
        transitions = match_line_selection(atomic.snapshot, selection)
        instrument = load_general_spectrometer_config(instrument_config_path)
        audit = audit_m1_line_selection(
            atomic.snapshot,
            transitions,
            instrument.model,
            reference_excitation_temperature_eV=reference_excitation_temperature_eV,
        )
        for path, expected in (
            (atomic.path, atomic.file_hash),
            (line_selection_path, selection_hash),
            (instrument.path, instrument.file_hash),
        ):
            if file_sha256(path) != expected:
                raise ValueError(f"M1 line-audit source changed during calculation: {path.name}")
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 line selection audit blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("status: simulation design audit only; no experimental resolution claim")
    typer.echo(f"line selection: {selection.selection_id}; lines: {audit.line_count}")
    typer.echo(f"selection review: {selection.review_status}")
    typer.echo(
        f"upper levels: {audit.unique_upper_level_count}; "
        f"independent energy contrasts: {audit.independent_energy_contrast_count}"
    )
    typer.echo(f"branching redundancy: {audit.branching_redundancy_count}")
    typer.echo(
        f"upper-energy span: {audit.upper_energy_span_eV:.9g} eV; "
        f"span/reference excitation temperature: "
        f"{audit.energy_span_over_reference_excitation_temperature:.9g}"
    )
    typer.echo(f"temperature contrast: {audit.temperature_contrast_status}")
    closest = audit.closest_adjacent_pair
    if closest is not None:
        typer.echo(
            f"closest adjacent separation: {closest.separation_m * 1e9:.9g} nm; "
            f"local ILSF FWHM ratio: {closest.separation_over_local_ilsf_fwhm:.9g}; "
            f"local pixel-width ratio: {closest.separation_over_local_pixel_width:.9g}"
        )
    typer.echo(
        f"adjacent pairs closer than one nominal FWHM: {audit.adjacent_pairs_closer_than_one_fwhm}"
    )
    typer.echo(f"atomic file hash: {atomic.file_hash}")
    typer.echo(f"selection file hash: {selection_hash}")
    typer.echo(f"instrument file hash: {instrument.file_hash}")
    for source in audit.source_records:
        typer.echo(
            f"source: {source.source_id}; version: {source.source_version}; "
            f"access: {source.access_date}; hash: {source.source_hash}; "
            f"rights: {source.license_status.value}"
        )


@model_app.command("validate-cr")
def validate_cr_model(topology_path: Path, atomic_snapshot_path: Path) -> None:
    """Validate a reduced CR topology against an exact atomic snapshot file."""

    try:
        topology = load_reduced_cr_topology(topology_path)
        atomic = load_atomic_snapshot(atomic_snapshot_path)
        validate_reduced_cr_topology(topology.topology, atomic.snapshot, atomic.file_hash)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid: {error}", err=True)
        raise typer.Exit(code=1) from error
    role_counts: dict[str, int] = {}
    for state in topology.topology.states:
        role_counts[state.role.value] = role_counts.get(state.role.value, 0) + 1
    typer.echo(f"valid reduced CR topology: {topology.topology.model_id}")
    typer.echo(f"states: {len(topology.topology.states)} {role_counts}")
    typer.echo(f"process groups: {len(topology.topology.process_controls)}")
    typer.echo(f"topology hash: {topology.file_hash}")


@model_app.command("validate-relaxation")
def validate_relaxation(relaxation_path: Path, topology_path: Path, source_path: Path) -> None:
    """Validate a provenance-bound effective 4s relaxation snapshot against a CR topology."""

    try:
        loaded = load_effective_relaxation_snapshot(relaxation_path)
        topology = load_reduced_cr_topology(topology_path)
        validate_effective_relaxation_snapshot(loaded.snapshot, topology.topology)
        actual_source_hash = file_sha256(source_path)
        expected_source_hash = f"sha256:{loaded.snapshot.source_sha256}"
        if actual_source_hash != expected_source_hash:
            raise ValueError("effective relaxation source hash does not match")
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid effective relaxation snapshot: {loaded.snapshot.snapshot_id}")
    typer.echo(f"source: {loaded.snapshot.source_name} {loaded.snapshot.source_version}")
    typer.echo(f"4s rates: {len(loaded.snapshot.rates)}")
    typer.echo(f"source hash: {actual_source_hash}")
    typer.echo(f"file hash: {loaded.file_hash}")



@model_app.command("prepare-relaxation-request")
def prepare_relaxation_request(
    config_path: Path,
    topology_path: Path,
    atomic_snapshot_path: Path,
    output_directory: Path,
) -> None:
    """Prepare a four-state evidence request without creating relaxation-rate values."""

    try:
        loaded_config = load_relaxation_evidence_request_config(config_path)
        topology = load_reduced_cr_topology(topology_path)
        atomic = load_atomic_snapshot(atomic_snapshot_path)
        request = build_relaxation_evidence_request(
            config=loaded_config.config,
            config_file_sha256=loaded_config.file_hash,
            atomic=atomic,
            topology=topology,
        )
        written = write_relaxation_evidence_request_bundle(request, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"relaxation evidence request preparation failed: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"request: {request.request_id}")
    typer.echo(f"status: {request.status}")
    typer.echo(f"4s states: {len(request.states)}")
    typer.echo(f"missing condition fields: {len(request.required_conditions)}")
    typer.echo(f"bundle: {written}")


@model_app.command("validate-relaxation-request")
def validate_relaxation_request(directory: Path) -> None:
    """Verify a blocked relaxation evidence request and its derived files."""

    try:
        validated = validate_relaxation_evidence_request_bundle(directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid relaxation evidence request: {error}", err=True)
        raise typer.Exit(code=1) from error
    request = validated.request
    typer.echo(f"valid relaxation evidence request: {request.request_id}")
    typer.echo(f"status: {request.status}")
    typer.echo(f"files: {validated.file_count}; 4s states: {len(request.states)}")
    typer.echo("rate values present: false")


@simulate_app.command("validate-config")
def validate_batch_config(path: Path) -> None:
    """Validate a batch tier, design, QC policy, units, and bound input identities."""

    try:
        loaded = load_batch_run_config(path)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid: {error}", err=True)
        raise typer.Exit(code=1) from error
    config = loaded.config
    typer.echo(f"valid batch config: {config.dataset_id}")
    typer.echo(f"tier: {config.tier}; samples: {config.sample_count}")
    typer.echo(f"design: {config.design_method}; seed: {config.design_seed}")
    typer.echo(
        "parameters: "
        + ", ".join(f"{parameter.name} [{parameter.unit}]" for parameter in config.parameters)
    )
    typer.echo(f"validation status: {config.validation_status}")
    typer.echo(f"config hash: {loaded.file_hash}")


@simulate_app.command("validate-artifact")
def validate_batch_artifact(manifest_path: Path, arrays_path: Path) -> None:
    """Verify hashes, shapes, row alignment, statuses, and failure rows in a batch artifact."""

    try:
        validated = validate_batch_artifacts(manifest_path, arrays_path)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid batch artifact: {validated.dataset_id}")
    typer.echo(f"schema: {validated.schema_version}")
    typer.echo(f"per-pixel masks stored: {validated.per_pixel_masks_stored}")
    typer.echo(f"samples: {validated.sample_count}")
    typer.echo(f"status counts: {validated.status_counts}")
    typer.echo(f"content hash: {validated.content_sha256}")


@simulate_app.command("preview-m1")
def preview_m1_spectrum(
    preview_config_path: Path,
    atomic_snapshot_path: Path,
    line_selection_path: Path,
    instrument_config_path: Path,
    output_directory: Path,
) -> None:
    """Render a deterministic M1 spectrum from explicit assumption-only inputs."""

    try:
        preview = build_m1_simulation_preview(
            preview_config_path,
            atomic_snapshot_path,
            line_selection_path,
            instrument_config_path,
        )
        written = write_m1_simulation_preview(preview, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 preview blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; not calibrated experimental data")
    typer.echo(f"figure: {written.figure_path}")
    typer.echo(f"arrays: {written.arrays_path}")
    typer.echo(f"manifest: {written.manifest_path}")
    typer.echo(f"selected lines: {len(preview.selected_transitions)}")
    typer.echo(f"saturated pixels: {int(preview.detector.saturated_mask.sum())}")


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


@simulate_app.command("run-m1-detector-pipeline")
def run_m1_detector_pipeline_command(
    source_run_directory: Path,
    noise_config_path: Path,
    output_directory: Path,
) -> None:
    """Generate a hash-bound pilot recipe from a completed six-source run and execute it."""

    try:
        written = execute_m1_detector_pipeline(
            source_run_directory, noise_config_path, output_directory
        )
        valid = validate_m1_detector_pipeline(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 detector pipeline blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; not measured detector performance")
    typer.echo(
        f"pipeline status: {valid.status}; pilot steps: {valid.completed_pilot_step_count}/8"
    )
    typer.echo(f"generated recipe: {written.recipe_path}")
    typer.echo(f"manifest: {written.manifest_path}")
    if valid.status != "completed":
        raise typer.Exit(code=1)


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


@simulate_app.command("run-m1-detector-source-recipe")
def run_m1_detector_source_recipe_command(recipe_path: Path, output_directory: Path) -> None:
    """Rebuild six pilot or two width-truth branches from bound atomic/config inputs."""

    try:
        loaded = load_m1_detector_source_recipe(recipe_path)
        written = execute_m1_detector_source_recipe(loaded, output_directory)
        valid = validate_m1_detector_source_recipe_run(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 detector source recipe blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; physical source rights remain external")
    typer.echo(
        f"run status: {valid.status}; completed stages: "
        f"{valid.completed_stage_count}/{valid.stage_count}"
    )
    typer.echo(f"manifest: {written.manifest_path}")
    if valid.status != "completed":
        raise typer.Exit(code=1)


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


@simulate_app.command("run-m1-forward-recipe")
def run_m1_forward_recipe_command(recipe_path: Path, output_directory: Path) -> None:
    """Rebuild M1 preview and scenarios from a five-input hash-bound recipe."""

    try:
        loaded = load_m1_forward_recipe(recipe_path)
        written = execute_m1_forward_recipe(loaded, output_directory)
        validated = validate_m1_forward_recipe_run(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 forward recipe blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; physical source rights remain external")
    typer.echo(f"run status: {validated.status}; completed steps: {validated.completed_step_count}")
    typer.echo(f"manifest: {written.manifest_path}")
    if validated.status != "completed":
        raise typer.Exit(code=1)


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


@simulate_app.command("validate-m1-band-ablation")
def validate_m1_bands(output_directory: Path) -> None:
    """Check a saved M1 band-ablation report and its figure."""

    try:
        validated = validate_m1_band_ablation(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 band ablation: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 band-ablation rows: {validated.row_count}")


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


@simulate_app.command("validate-m1-shape-confusion")
def validate_m1_shape_confusion_output(output_directory: Path) -> None:
    """Check a saved M1 finite-scenario shape-geometry artifact."""

    try:
        validated = validate_m1_shape_confusion(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 shape confusion: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 shape confusion: {validated.compared_count}")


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


@simulate_app.command("validate-m1-source-continuum")
def validate_m1_source_continuum_command(output_directory: Path) -> None:
    """Validate a saved source-side continuum comparison."""

    try:
        validated = validate_m1_source_continuum(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 source continuum: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 source continuum rows: {validated.row_count}")


@simulate_app.command("recover-m1-source-background")
def recover_m1_source_background_command(
    source_directory: Path,
    output_directory: Path,
) -> None:
    """Fit source-propagated background as modeled and ignored paired arms."""

    try:
        result = run_m1_source_background_recovery(source_directory)
        written = write_m1_source_background_recovery(result, output_directory)
        validated = validate_m1_source_background_recovery(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 source-background recovery blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; source continuum is not measured plasma emission")
    typer.echo(
        f"arms: {validated.row_count}; optimizer solutions: {validated.solved_count}; "
        f"boundary-limited: {validated.boundary_limited_count}"
    )
    typer.echo(f"arrays: {written.arrays_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("validate-m1-source-background")
def validate_m1_source_background_command(output_directory: Path) -> None:
    """Validate saved paired source-background inverse results."""

    try:
        validated = validate_m1_source_background_recovery(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 source-background recovery: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 source-background rows: {validated.row_count}")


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


@simulate_app.command("validate-m1-systematic-mismatch")
def validate_m1_systematic_mismatch_command(output_directory: Path) -> None:
    """Recompute and validate a saved noiseless systematic-mismatch artifact."""

    try:
        validated = validate_m1_systematic_mismatch(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 systematic mismatch: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 systematic mismatch rows: {validated.row_count}")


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


@simulate_app.command("validate-m1-ilsf-width-identifiability")
def validate_m1_ilsf_width_identifiability_command(output_directory: Path) -> None:
    """Replay a saved Gaussian width-identifiability audit."""

    try:
        validated = validate_m1_ilsf_width_identifiability(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 ILSF width audit: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 ILSF width audit rows: {validated.row_count}")


@simulate_app.command("run-m1-width-pipeline-handoff")
def run_m1_width_pipeline_handoff_command(
    detector_pipeline_directory: Path,
    truth_config_path: Path,
    output_directory: Path,
) -> None:
    """Rebuild width report and figures from pipeline nominal and explicit truth sources."""

    try:
        written = execute_m1_width_pipeline_handoff(
            detector_pipeline_directory, truth_config_path, output_directory
        )
        valid = validate_m1_width_pipeline_handoff(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 width pipeline handoff blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; no independent ILSF calibration supplied")
    typer.echo(f"handoff status: {valid.status}; completed steps: {valid.completed_step_count}/2")
    typer.echo(f"manifest: {written.manifest_path}")
    if valid.status != "completed":
        raise typer.Exit(code=1)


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


@simulate_app.command("recover-m1-width-ablation")
def recover_m1_width_ablation_command(
    output_directory: Path,
    nominal_source_directory: Path,
    amplitude_reference_directory: Path,
    truth_source_directories: list[Path],
    constraint_snapshot: Annotated[Path | None, typer.Option()] = None,
    constraint_source: Annotated[Path | None, typer.Option()] = None,
    ilsf_lower_nm: Annotated[float | None, typer.Option()] = None,
    ilsf_upper_nm: Annotated[float | None, typer.Option()] = None,
    lower_endpoint_source: Annotated[Path | None, typer.Option()] = None,
    upper_endpoint_source: Annotated[Path | None, typer.Option()] = None,
) -> None:
    """Replay width states; add a reviewed independent arm only with complete inputs."""

    try:
        option_values = (
            constraint_snapshot,
            constraint_source,
            ilsf_lower_nm,
            ilsf_upper_nm,
            lower_endpoint_source,
            upper_endpoint_source,
        )
        if any(value is not None for value in option_values) and not all(
            value is not None for value in option_values
        ):
            raise ValueError("all six independent-constraint CLI options are required together")
        constrained = all(value is not None for value in option_values)
        result = build_m1_width_ablation_report(
            nominal_source_directory,
            amplitude_reference_directory,
            truth_source_directories,
            constraint_snapshot_path=constraint_snapshot,
            constraint_source_path=constraint_source,
            ilsf_fwhm_bounds_m=(ilsf_lower_nm * 1e-9, ilsf_upper_nm * 1e-9)
            if ilsf_lower_nm is not None and ilsf_upper_nm is not None
            else None,
            source_unit_endpoint_directories=(lower_endpoint_source, upper_endpoint_source)
            if lower_endpoint_source is not None and upper_endpoint_source is not None
            else None,
        )
        written = write_m1_width_ablation_report(result, output_directory)
        validated = validate_m1_width_ablation_report(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 width ablation blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(
        "simulation assumptions only; reviewed ILSF source supplied"
        if constrained
        else "simulation assumptions only; no independent ILSF calibration was supplied"
    )
    typer.echo(
        f"cases: {validated.case_count}; rows: {validated.row_count}; "
        f"not identifiable: {validated.not_identifiable_count}"
    )
    typer.echo(f"arrays: {written.arrays_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("validate-m1-width-ablation")
def validate_m1_width_ablation_command(output_directory: Path) -> None:
    """Rebuild and verify either two- or three-state M1 width reports."""

    try:
        validated = validate_m1_width_ablation_report(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 width ablation: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 width ablation rows: {validated.row_count}")


@simulate_app.command("render-m1-width-ablation")
def render_m1_width_ablation_command(
    report_directory: Path,
    output_directory: Path,
    scenario_id: Annotated[str | None, typer.Option()] = None,
) -> None:
    """Render saved CPU width spectra and fixed-fit errors without new physical data."""

    try:
        figures = build_m1_width_ablation_figures(report_directory, scenario_id=scenario_id)
        written = write_m1_width_ablation_figures(figures, output_directory)
        validated = validate_m1_width_ablation_figures(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 width figures blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; source width report replayed")
    typer.echo(
        f"cases: {validated.case_count}; scenarios: {validated.scenario_count}; "
        f"fixed states without estimates: {validated.omitted_fixed_count}"
    )
    typer.echo(f"spectra: {written.spectrum_path}")
    typer.echo(f"errors: {written.error_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("recover-m1-source-background-noise")
def recover_m1_source_background_noise_command(
    source_directory: Path,
    noise_config_path: Path,
    output_directory: Path,
    amplitude_reference: Annotated[
        Path | None,
        typer.Option("--amplitude-reference", help="Source directory for fixed SI radiance."),
    ] = None,
) -> None:
    """Run paired noisy source-background inverse ensembles."""

    try:
        result = run_m1_source_background_noise(
            source_directory,
            noise_config_path,
            source_amplitude_reference_directory=amplitude_reference,
        )
        written = write_m1_source_background_noise(result, output_directory)
        validated = validate_m1_source_background_noise(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 source-background noise recovery blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; noise ensemble is not experimental uncertainty")
    typer.echo(
        f"arms: {validated.row_count}; optimizer solutions: {validated.solved_count}; "
        f"boundary-limited: {validated.boundary_limited_count}"
    )
    typer.echo(f"arrays: {written.arrays_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("validate-m1-source-background-noise")
def validate_m1_source_background_noise_command(output_directory: Path) -> None:
    """Validate a saved paired noisy source-background inverse ensemble."""

    try:
        validated = validate_m1_source_background_noise(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 source-background noise recovery: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 source-background noise rows: {validated.row_count}")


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


@simulate_app.command("validate-m1-source-background-exposures")
def validate_m1_source_background_exposures_command(output_directory: Path) -> None:
    """Validate the saved pilot exposure screen."""

    try:
        validated = validate_m1_source_background_exposure_sweep(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 source-background exposure summary: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 source-background exposures: {validated.exposure_count}")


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


@simulate_app.command("validate-m1-resolution")
def validate_m1_resolution_command(output_directory: Path) -> None:
    """Validate a saved fixed-pixel ILSF-width comparison."""

    try:
        validated = validate_m1_resolution_comparison(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 resolution comparison: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 resolutions: {validated.resolution_count}")


@simulate_app.command("run-m1-detector-pilot-recipe")
def run_m1_detector_pilot_recipe_command(recipe_path: Path, output_directory: Path) -> None:
    """Re-sample and compare fixed-radiance pixel and electronics pilots."""

    try:
        loaded = load_m1_detector_pilot_recipe(recipe_path)
        written = execute_m1_detector_pilot_recipe(loaded, output_directory)
        valid = validate_m1_detector_pilot_recipe_run(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 detector pilot recipe blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; not calibrated instrument performance")
    typer.echo(f"run status: {valid.status}; completed steps: {valid.completed_step_count}/8")
    typer.echo(f"manifest: {written.manifest_path}")
    if valid.status != "completed":
        raise typer.Exit(code=1)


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


@simulate_app.command("validate-m1-pixel-sampling")
def validate_m1_pixel_sampling_command(output_directory: Path) -> None:
    """Validate a fixed-radiance pixel-grid comparison."""

    try:
        validated = validate_m1_pixel_sampling_comparison(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 pixel-sampling comparison: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 pixel grids: {validated.pixel_grid_count}")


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


@simulate_app.command("validate-m1-electronics")
def validate_m1_electronics_command(output_directory: Path) -> None:
    """Validate a one-factor electronics stress comparison."""

    try:
        validated = validate_m1_electronics_sensitivity(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 electronics sensitivity: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 electronics variants: {validated.variant_count}")


@simulate_app.command("index-m1-pre-experiment")
def index_m1_pre_experiment_command(
    output_directory: Path,
    forward_preview_directory: Path,
    pixel_sampling_directory: Path,
    electronics_directory: Path,
    width_inversion_directory: Path,
    width_figures_directory: Path,
) -> None:
    """Index five already validated M1 simulation artifacts without pooling conditions."""

    try:
        result = build_m1_pre_experiment_index(
            forward_preview_directory,
            pixel_sampling_directory,
            electronics_directory,
            width_inversion_directory,
            width_figures_directory,
        )
        written = write_m1_pre_experiment_index(result, output_directory)
        validated = validate_m1_pre_experiment_index(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 pre-experiment index blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; conditions differ across modules")
    typer.echo(f"sources: {validated.source_count}; shared scenarios: {validated.scenario_count}")
    typer.echo(f"Chinese index: {written.chinese_path}")
    typer.echo(f"English index: {written.english_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("validate-m1-pre-experiment-index")
def validate_m1_pre_experiment_index_command(output_directory: Path) -> None:
    """Replay every source and verify a saved cross-module M1 index."""

    try:
        validated = validate_m1_pre_experiment_index(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 pre-experiment index: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 index sources: {validated.source_count}")


@simulate_app.command("index-m1-pipeline")
def index_m1_pipeline_command(
    output_directory: Path,
    detector_pipeline_directory: Path,
    width_handoff_directory: Path,
    truth_source_run_directory: Path,
) -> None:
    """Index a completed detector/width chain with bound truth-source provenance."""

    try:
        written = write_m1_pipeline_index(
            detector_pipeline_directory,
            width_handoff_directory,
            truth_source_run_directory,
            output_directory,
        )
        validate_m1_pipeline_index(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 pipeline index blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; no pooled cross-condition accuracy")
    typer.echo(f"Chinese index: {written.chinese_path}")
    typer.echo(f"English index: {written.english_path}")
    typer.echo(f"chain manifest: {written.chain_manifest_path}")


@simulate_app.command("validate-m1-pipeline-index")
def validate_m1_pipeline_index_command(output_directory: Path) -> None:
    """Replay the completed run chain and its five saved artifact identities."""

    try:
        validate_m1_pipeline_index(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 pipeline index: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid simulation-only M1 pipeline index: three bound runs, five artifacts")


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


@simulate_app.command("validate-m1-ilsf-contrast")
def validate_m1_ilsf_contrast_command(output_directory: Path) -> None:
    """Replay and verify saved ILSF contrast against its three source previews."""

    try:
        validate_m1_ilsf_contrast(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 ILSF contrast: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid simulation-only M1 ILSF contrast")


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


@simulate_app.command("validate-m1-ilsf-exposures")
def validate_m1_ilsf_exposures_command(output_directory: Path) -> None:
    """Replay a saved ILSF exposure ensemble and each draw status."""

    try:
        validate_m1_ilsf_noisy_ensemble(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 ILSF exposure ensemble: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid simulation-only M1 ILSF exposure ensemble")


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


@simulate_app.command("validate-m1-width-background")
def validate_m1_width_background_command(output_directory: Path) -> None:
    """Replay background-aware width samples and representative fit statuses."""

    try:
        validate_m1_width_background_exposures(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 width-background exposure: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid simulation-only M1 width-background exposures")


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


@simulate_app.command("validate-m1-width-batch")
def validate_m1_width_batch_command(output_directory: Path) -> None:
    """Replay a known-truth M1 width-fit error inventory."""

    try:
        validate_m1_width_batch_diagnostics(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 width-batch diagnostics: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid simulation-only M1 width-batch diagnostics")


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


@simulate_app.command("validate-m1-background-shape")
def validate_m1_background_shape_command(output_directory: Path) -> None:
    """Replay paired M1 background-template fit outcomes and report hashes."""

    try:
        validate_m1_background_shape_mismatch(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 background-shape ablation: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid simulation-only M1 background-shape ablation")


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


@simulate_app.command("validate-m1-response-tilt")
def validate_m1_response_tilt_command(output_directory: Path) -> None:
    """Replay response-tilt model assumptions, fits and provenance hashes."""

    try:
        validate_m1_response_tilt_mismatch(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 response-tilt ablation: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid simulation-only M1 response-tilt ablation")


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


@simulate_app.command("validate-m1-response-tilt-sweep")
def validate_m1_response_tilt_sweep_command(output_directory: Path) -> None:
    """Check sweep hashes and rebuild its saved-fit inventory, without refitting."""

    try:
        validate_m1_response_tilt_sweep(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 response-tilt sweep: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid simulation-only M1 response-tilt saved-fit inventory")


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


@simulate_app.command("validate-m1-response-background-directions")
def validate_m1_response_background_directions_command(output_directory: Path) -> None:
    """Replay source-bound local direction vectors and summary metrics."""

    try:
        validate_m1_response_background_directions(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 response-background direction study: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid simulation-only M1 response-background local directions")


@simulate_app.command("generate-m1-joint-design")
def generate_m1_joint_design_command(output_directory: Path, config_path: Path) -> None:
    """Generate joint-domain CPU truth and noisy observations with frozen partitions."""
    try:
        if output_directory.exists():
            raise ValueError("output directory already exists")
        built = build_m1_joint_design(config_path)
        root = write_m1_operating_sweep(built, output_directory)
        validate_m1_joint_design(root)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 joint design blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(
        f"CPU cases: {len(built.payload['case_records'])}; samples: {built.payload['sample_count']}"
    )
    typer.echo(f"new noise draws: {built.payload['new_noise_draw_count']}; optimizer attempts: 0")
    typer.echo("partitions frozen; no learned model trained")
    typer.echo(f"Chinese entry: {root / 'index.zh.html'}")
    typer.echo(f"English entry: {root / 'index.en.html'}")


@simulate_app.command("validate-m1-joint-design")
def validate_m1_joint_design_command(output_directory: Path) -> None:
    """Check saved joint ranges, truth, partitions and masks without new spectra or fitting."""
    try:
        validate_m1_joint_design(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 joint design: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid joint design; no new physical simulation, noise draw or training")


@simulate_app.command("freeze-m1-evaluation")
def freeze_m1_evaluation_command(output_directory: Path, config_path: Path) -> None:
    """Freeze model identities, novel source vectors and rules before CPU generation."""
    try:
        root = freeze_evaluation(config_path, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 evaluation freeze blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"frozen evaluation protocol; no generation or training: {root / 'protocol.json'}")


@simulate_app.command("evaluate-m1-frozen")
def evaluate_m1_frozen_command(output_directory: Path) -> None:
    """Evaluate saved new CPU observations against an already frozen protocol."""
    try:
        root = finish_evaluation(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 frozen evaluation blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"completed independent-condition evaluation; no model refitting: {root}")
    typer.echo(f"Chinese report: {root / 'index.zh.html'}")
    typer.echo(f"English report: {root / 'index.en.html'}")


@simulate_app.command("validate-m1-frozen-evaluation")
def validate_m1_frozen_evaluation_command(output_directory: Path) -> None:
    """Replay protocol, estimates, coverage and metrics without new simulations."""
    try:
        validate_frozen_evaluation(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid frozen evaluation: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid frozen evaluation; no new training/simulation/noise")


@simulate_app.command("serve-m1-workbench")
def serve_m1_workbench_command(config_path: Path) -> None:
    """Serve a bounded loopback-only submission/status UI with one CPU worker."""
    try:
        serve_m1_workbench(config_path)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"local workbench blocked: {error}", err=True)
        raise typer.Exit(code=1) from error


@simulate_app.command("submit-m1-job")
def submit_m1_job_command(request_path: Path, output_directory: Path) -> None:
    """Freeze a CPU simulation request and sources without generating spectra."""
    try:
        root = submit_m1_simulation_job(request_path, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"simulation job submission blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"queued simulation job; no CPU generation: {root}")


@simulate_app.command("predict-m1-job")
def predict_m1_job_command(
    job_directory: Path, model_registry: Path, output_directory: Path
) -> None:
    """Predict a completed job using fixed saved weights; never fit or simulate."""
    try:
        predictors = FrozenJobPredictors(model_registry)
        root = reserve_job_prediction(job_directory, predictors, output_directory)
        state = run_reserved_job_prediction(job_directory, predictors, root)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"job prediction blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"prediction {state['status']}: {root}")
    if state["status"] == "failed":
        typer.echo(json.dumps(state["error"], ensure_ascii=False), err=True)
        raise typer.Exit(code=1)


@simulate_app.command("inspect-m1-job-prediction")
def inspect_m1_job_prediction_command(output_directory: Path) -> None:
    """Read/check the saved inference snapshot, without loading models or physical replay."""
    try:
        state = inspect_job_prediction(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"prediction inspection blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(json.dumps(state, ensure_ascii=False, indent=2))


@simulate_app.command("summarize-m1-job")
def summarize_m1_job_command(
    job_directory: Path,
    output_directory: Path,
    prediction_directory: Annotated[Path | None, typer.Option()] = None,
) -> None:
    """Write an independent saved-job summary; no physics, inference or noise rerun."""
    try:
        state = save_job_summary(
            job_directory, output_directory, prediction_directory=prediction_directory
        )
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"job summary blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"summary {state['status']}: {output_directory.resolve()}")
    if state["status"] == "failed":
        typer.echo(json.dumps(state["error"], ensure_ascii=False), err=True)
        raise typer.Exit(code=1)


@simulate_app.command("inspect-m1-job")
def inspect_m1_job_command(output_directory: Path) -> None:
    """Read local job status and artifact index as JSON, without physical replay."""
    try:
        state = inspect_m1_simulation_job(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"simulation job inspection blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(json.dumps(state, ensure_ascii=False, indent=2, allow_nan=False))


@simulate_app.command("run-m1-job")
def run_m1_job_command(output_directory: Path) -> None:
    """Execute a queued job once using the existing CPU forward backend."""
    try:
        state = run_m1_simulation_job(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"simulation job execution blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"job {state['job_id']}: {state['status']}; duration_s: {state['duration_s']:.3f}")
    if state["status"] == "failed":
        typer.echo(json.dumps(state["error"], ensure_ascii=False), err=True)
        raise typer.Exit(code=1)
    typer.echo(json.dumps(state["result"], ensure_ascii=False, sort_keys=True))
    typer.echo(f"Chinese report: {output_directory.resolve() / 'outputs/index.zh.html'}")
    typer.echo(f"English report: {output_directory.resolve() / 'outputs/index.en.html'}")


@simulate_app.command("validate-m1-job")
def validate_m1_job_command(output_directory: Path) -> None:
    """Validate a recorded job; no fresh simulation, noise or fitting."""
    try:
        state = validate_m1_simulation_job(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid simulation job: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid recorded simulation job: {state['status']}; no fresh CPU generation")


@simulate_app.command("submit-m1-instrument-job")
def submit_m1_instrument_job_command(request_path: Path, output_directory: Path) -> None:
    """Freeze one declared simulation-instrument request; no generation at admission."""
    from arspectwin.simulate.m1_instrument_job import submit_instrument_job

    try:
        root = submit_instrument_job(request_path, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"instrument job submission blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"queued instrument-profile job; no CPU generation: {root}")


@simulate_app.command("run-m1-instrument-job")
def run_m1_instrument_job_command(output_directory: Path) -> None:
    """Execute a frozen instrument-profile job once with the CPU golden kernels."""
    from arspectwin.simulate.m1_instrument_job import run_instrument_job

    try:
        state = run_instrument_job(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"instrument job execution blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"instrument job {state['job_id']}: {state['status']}")
    typer.echo(json.dumps(state["result"] or state["error"], ensure_ascii=False))
    if state["status"] == "failed":
        raise typer.Exit(code=1)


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


@simulate_app.command("export-m1-instrument-dataset")
def export_m1_instrument_dataset_command(output_directory: Path, config_path: Path) -> None:
    """Export native-grid development data from explicit saved jobs; no fresh generation."""
    from arspectwin.datasets.m1_instrument import export_instrument_dataset

    try:
        root = export_instrument_dataset(config_path, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"instrument dataset export blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"saved instrument dataset: {root}; no fresh generation")


@simulate_app.command("prepare-m1-shared-design")
def prepare_m1_shared_design_command(output_directory: Path, config_path: Path) -> None:
    """Freeze shared SI conditions and group partitions before any instrument simulation."""
    from arspectwin.simulate.m1_shared_design import prepare_shared_design

    try:
        root = prepare_shared_design(config_path, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"shared design preparation blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"prepared shared design; no CPU generation: {root}")


@simulate_app.command("run-m1-shared-design")
def run_m1_shared_design_command(output_directory: Path) -> None:
    """Run a prepared multi-instrument design once and export every planned native slot."""
    from arspectwin.simulate.m1_shared_design import run_shared_design

    try:
        state = run_shared_design(output_directory, progress=typer.echo)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"shared design execution blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"shared design: {state['status']}")
    typer.echo(json.dumps(state["result"] or state["error"], ensure_ascii=False))
    if state["status"] == "failed":
        raise typer.Exit(code=1)
    if state["status"] == "completed_with_failures":
        raise typer.Exit(code=2)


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


@simulate_app.command("serve-m1-instrument-dataset")
def serve_m1_instrument_dataset_command(config_path: Path) -> None:
    """Serve explicitly registered native datasets on loopback, read-only."""
    from arspectwin.datasets.m1_browser import serve_instrument_dataset_browser

    try:
        serve_instrument_dataset_browser(config_path)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"instrument dataset browser blocked: {error}", err=True)
        raise typer.Exit(code=1) from error


@simulate_app.command("export-m1-common-bands")
def export_m1_common_bands_command(output_directory: Path, config_path: Path) -> None:
    """Project saved native integrated counts into common bands with full conditional covariance."""
    from arspectwin.datasets.m1_common_bands import export_common_bands

    try:
        root = export_common_bands(config_path, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"common-band export blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"saved common-band features: {root}; no propagation, draws or training")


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


@simulate_app.command("prepare-m1")
def prepare_m1_command(
    config_path: Path,
    check_only: Annotated[bool, typer.Option()] = False,
    report_path: Annotated[Path | None, typer.Option()] = None,
) -> None:
    """Inspect local delivery inputs, then reuse/start the existing loopback UI; no tasks."""
    from arspectwin.simulate.m1_preparation import (
        inspect_m1_preparation,
        start_m1_preparation,
        write_preparation_report,
    )

    try:
        report = inspect_m1_preparation(config_path)
        if report_path is not None:
            write_preparation_report(report, report_path)
        typer.echo(f"M1 preparation / 模拟准备: {report['status']}")
        for check in report["checks"]:
            typer.echo(f"  {check['check_id']}: {check['status']}")
            if check.get("error"):
                typer.echo(check["error"]["message"], err=True)
        if report["status"] != "ready_to_start":
            raise typer.Exit(code=1)
        typer.echo(f"Saved jobs / 保存任务: {report['job_status_counts']}")
        typer.echo(f"中文工作台: {report['urls']['workbench_zh']}")
        typer.echo(f"中文四轴对照: {report['urls']['comparison_zh']}")
        typer.echo(f"English workbench: {report['urls']['workbench_en']}")
        typer.echo(f"English comparison: {report['urls']['comparison_en']}")
        typer.echo("New propagation/draws/fits / 新正演、抽样、拟合 = 0/0/0")
        if not check_only:
            typer.echo("Foreground service; Ctrl+C stops admission and finishes active work.")
            result = start_m1_preparation(report)
            typer.echo(f"Service / 服务: {result}")
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 preparation blocked: {error}", err=True)
        raise typer.Exit(code=1) from error


@simulate_app.command("build-m1-scan-comparison")
def build_m1_scan_comparison_command(output_directory: Path, config_path: Path) -> None:
    """Compare four explicitly selected saved scans without forward replay or fitting."""
    from arspectwin.simulate.m1_scan_comparison import build_saved_scan_comparison

    try:
        state = build_saved_scan_comparison(config_path, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"saved scan comparison blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    if state["status"] != "completed":
        typer.echo(json.dumps(state["error"], ensure_ascii=False), err=True)
        raise typer.Exit(code=1)
    typer.echo("saved scans compared; new CPU propagation/draws/fits: 0/0/0")
    typer.echo(json.dumps(state["result"], ensure_ascii=False, sort_keys=True))
    typer.echo(f"Chinese entry: {output_directory.resolve() / 'index.zh.html'}")
    typer.echo(f"English entry: {output_directory.resolve() / 'index.en.html'}")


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


@simulate_app.command("build-m1-expanded-portal")
def build_m1_expanded_portal_command(output_directory: Path, config_path: Path) -> None:
    """Assemble saved multi-batch spectra, old/new predictions and comparison offline."""
    try:
        root = run_expanded_portal(config_path, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"expanded portal blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("assembled saved artifacts; new training/simulation/noise: 0/0/0")
    typer.echo(f"Chinese entry: {root / 'index.zh.html'}")
    typer.echo(f"English entry: {root / 'index.en.html'}")


@simulate_app.command("validate-m1-expanded-portal")
def validate_m1_expanded_portal_command(output_directory: Path) -> None:
    """Replay portal source identities, copies, serialized observations and pages."""
    try:
        validate_expanded_portal(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid expanded portal: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid expanded offline portal; no new training/simulation/noise")


@simulate_app.command("build-m1-demo-portal")
def build_m1_demo_portal_command(output_directory: Path, config_path: Path) -> None:
    """Assemble existing spectral images, predictions and execution-note logs."""
    try:
        root = run_demo_portal(config_path, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 demo portal blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"assembled offline demo/logs; no training/simulation/noise: {root}")
    typer.echo(f"Chinese entry: {root / 'index.zh.html'}")
    typer.echo(f"English entry: {root / 'index.en.html'}")


@simulate_app.command("validate-m1-demo-portal")
def validate_m1_demo_portal_command(output_directory: Path) -> None:
    """Check shared source identity, copied assets and page/log replay."""
    try:
        validate_demo_portal(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 demo portal: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid offline demo and execution logs; no new training/simulation/noise")


@simulate_app.command("predict-m1-saved")
def predict_m1_saved_command(output_directory: Path, config_path: Path) -> None:
    """Apply frozen models to all observation slots without training or simulation."""
    try:
        root = run_saved_predictions(config_path, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 saved prediction blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"completed saved-model prediction; no training/simulation/noise: {root}")
    typer.echo(f"Chinese report: {root / 'index.zh.html'}")
    typer.echo(f"English report: {root / 'index.en.html'}")


@simulate_app.command("validate-m1-saved-predictions")
def validate_m1_saved_predictions_command(output_directory: Path) -> None:
    """Check source identity, all-row prediction/status replay and report content."""
    try:
        validate_saved_predictions(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 saved prediction: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid frozen-model predictions; no training/simulation/noise")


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


@simulate_app.command("validate-m1-branch-ablation")
def validate_m1_branch_ablation_command(output_directory: Path) -> None:
    """Replay branch identities/features and arm predictions without training."""
    try:
        validate_branch_ablation(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 branch ablation: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid branching feature ablation; no training or physical simulation")


@simulate_app.command("train-m1-summary-ridge")
def train_m1_summary_ridge_command(output_directory: Path, config_path: Path) -> None:
    """Train fixed-window low-dimensional summaries on inherited group partitions."""
    try:
        root = run_summary_ridge(config_path, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 summary training blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"trained summary ridge; no new spectra/noise: {root}")
    typer.echo(f"Chinese report: {root / 'm1-summary-ridge.zh.md'}")
    typer.echo(f"English report: {root / 'm1-summary-ridge.en.md'}")


@simulate_app.command("validate-m1-summary-ridge")
def validate_m1_summary_ridge_command(output_directory: Path) -> None:
    """Replay fixed summaries, predictions and comparison without retraining."""
    try:
        validate_summary_ridge(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 summary run: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid summary features/predictions/metrics; no training or simulation")


@simulate_app.command("train-m1-ridge")
def train_m1_ridge_command(output_directory: Path, config_path: Path) -> None:
    """Train a simple joint-domain baseline; freeze before test evaluation."""
    try:
        root = run_m1_ridge(config_path, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 ridge training blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"trained ridge; train-only scaling, validation-only alpha: {root}")
    typer.echo(f"Chinese report: {root / 'm1-ridge.zh.md'}")
    typer.echo(f"English report: {root / 'm1-ridge.en.md'}")


@simulate_app.command("validate-m1-ridge")
def validate_m1_ridge_command(output_directory: Path) -> None:
    """Replay saved predictions and group metrics without retraining."""
    try:
        validate_m1_ridge(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 ridge run: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid ridge sources/predictions/metrics; no training or new simulation")


@simulate_app.command("build-m1-joint-learning-dataset")
def build_m1_joint_learning_dataset_command(output_directory: Path, config_path: Path) -> None:
    """Export joint CPU observations directly, inheriting frozen source partitions."""
    try:
        if output_directory.exists():
            raise ValueError("dataset directory already exists")
        built = build_m1_joint_learning_dataset(config_path)
        root = write_m1_learning_dataset(built, output_directory)
        validate_m1_learning_dataset(root)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 joint learning dataset blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(
        f"retained samples: {built.payload['sample_count']}; "
        f"feature pixels: {built.payload['feature_pixel_count']}"
    )
    for name, row in built.payload["split_summary"].items():
        typer.echo(
            f"{name}: stored={row['stored_row_count']}; eligible={row['eligible_row_count']}"
        )
    typer.echo("no recovery required; no noise draws, optimization or training")
    typer.echo(f"Chinese entry: {root / 'index.zh.html'}")
    typer.echo(f"English entry: {root / 'index.en.html'}")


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


@simulate_app.command("validate-m1-expanded-comparison")
def validate_m1_expanded_comparison_command(output_directory: Path) -> None:
    """Replay comparison sources and fixed-scale metrics without training."""
    try:
        validate_expanded_comparison(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 expanded comparison: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid paired development comparison; no training/simulation/noise")


@simulate_app.command("merge-m1-learning-datasets")
def merge_m1_learning_datasets_command(output_directory: Path, config_path: Path) -> None:
    """Retain source partitions and all rows, rejecting nonreference/evaluation overlap."""
    try:
        if output_directory.exists():
            raise ValueError("dataset directory already exists")
        built = build_merged_learning_dataset(config_path)
        root = write_m1_learning_dataset(built, output_directory)
        validate_m1_learning_dataset(root)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 merged learning dataset blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(
        f"retained samples: {built.payload['sample_count']}; "
        f"unique physical groups: {built.payload['unique_physical_group_count']}"
    )
    typer.echo(f"Chinese entry: {root / 'index.zh.html'}")
    typer.echo(f"English entry: {root / 'index.en.html'}")


@simulate_app.command("build-m1-learning-dataset")
def build_m1_learning_dataset_command(output_directory: Path, config_path: Path) -> None:
    """Export truth-labeled masked spectra with source-physics-disjoint partitions."""
    try:
        built = build_m1_learning_dataset(config_path)
        root = write_m1_learning_dataset(built, output_directory)
        validate_m1_learning_dataset(root)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 learning dataset blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(
        f"retained samples: {built.payload['sample_count']}; "
        f"feature pixels: {built.payload['feature_pixel_count']}"
    )
    for name, row in built.payload["split_summary"].items():
        typer.echo(
            f"{name}: stored={row['stored_row_count']}; eligible={row['eligible_row_count']}"
        )
    typer.echo("simulation truth labels; no model trained or new optimization")
    typer.echo(f"Chinese entry: {root / 'index.zh.html'}")
    typer.echo(f"English entry: {root / 'index.en.html'}")


@simulate_app.command("validate-m1-learning-dataset")
def validate_m1_learning_dataset_command(output_directory: Path) -> None:
    """Check label units, source group isolation and raw feature identities read-only."""
    try:
        validate_m1_learning_dataset(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 learning dataset: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid interface dataset; no normalization fitted, sampling or training")


@simulate_app.command("fit-m1-operating-sweep")
def fit_m1_operating_sweep_command(output_directory: Path, config_path: Path) -> None:
    """Fit both prior arms to new saved operating spectra with saturation exclusions."""
    try:
        built = build_m1_operating_recovery(config_path)
        root = write_m1_operating_recovery(built, output_directory)
        validate_m1_operating_recovery(root)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 operating recovery blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(
        f"fit rows: {len(built.payload['fit_rows'])}; "
        f"attempts: {built.payload['optimizer_attempt_count']}"
    )
    typer.echo("new noise draws: 0; all sample/arm slots retained")
    typer.echo(f"Chinese entry: {root / 'index.zh.html'}")
    typer.echo(f"English entry: {root / 'index.en.html'}")


@simulate_app.command("validate-m1-operating-recovery")
def validate_m1_operating_recovery_command(output_directory: Path) -> None:
    """Check saved masks, split objectives and complete recovery inventory without refitting."""
    try:
        validate_m1_operating_recovery(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 operating recovery: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid simulation-only operating recovery; no refitting or sampling")


@simulate_app.command("generate-m1-operating-sweep")
def generate_m1_operating_sweep_command(output_directory: Path, config_path: Path) -> None:
    """Generate new CPU operating scenarios and noisy spectra without inverse fitting."""
    try:
        built = build_m1_operating_sweep(config_path)
        root = write_m1_operating_sweep(built, output_directory)
        validate_m1_operating_sweep(root)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 operating sweep blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(
        f"new cases: {len(built.payload['case_records'])}; samples: {built.payload['sample_count']}"
    )
    typer.echo(f"new noise draws: {built.payload['new_noise_draw_count']}; optimizer attempts: 0")
    typer.echo(f"Chinese entry: {root / 'index.zh.html'}")
    typer.echo(f"English entry: {root / 'index.en.html'}")


@simulate_app.command("validate-m1-operating-sweep")
def validate_m1_operating_sweep_command(output_directory: Path) -> None:
    """Read saved sweep inventories, QC and hashes without regeneration or fitting."""
    try:
        validate_m1_operating_sweep(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 operating sweep: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid simulation-only operating sweep; no regeneration or fitting")


@simulate_app.command("build-m1-demo")
def build_m1_demo_command(output_directory: Path, config_path: Path) -> None:
    """Create an offline bilingual spectrum demo without refitting or sampling."""
    try:
        built = build_m1_simulation_demo(config_path)
        root = write_m1_simulation_demo(built, output_directory)
        validate_m1_simulation_demo(root)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 simulation demo blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"samples: {built.payload['sample_count']}; fits: {built.payload['fit_row_count']}")
    typer.echo("new optimizer attempts: 0; new noise draws: 0")
    typer.echo(f"Chinese entry: {root / 'index.zh.html'}")
    typer.echo(f"English entry: {root / 'index.en.html'}")


@simulate_app.command("validate-m1-demo")
def validate_m1_demo_command(output_directory: Path) -> None:
    """Check provenance, output inventory and saved full-detector curve replay."""
    try:
        validate_m1_simulation_demo(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 simulation demo: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid saved-results simulation demo; no refitting or sampling")


@simulate_app.command("fit-m1-response-prior")
def fit_m1_response_prior_command(output_directory: Path, config_path: Path) -> None:
    """Ablate explicit simulated response priors on identical saved joint-fit spectra."""
    try:
        built = build_m1_response_prior(config_path)
        written = write_m1_response_prior(built, output_directory)
        validate_m1_response_prior(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 response-prior study blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation priors only, not calibration; no-prior fits reused")
    typer.echo(
        f"fit rows: {len(built.payload['fit_rows'])}; "
        f"new retained attempts: {len(built.payload['fit_attempts'])}"
    )
    typer.echo(f"figure: {written.figure_path}")
    typer.echo(f"Chinese summary: {written.chinese_path}")
    typer.echo(f"English summary: {written.english_path}")


@simulate_app.command("validate-m1-response-prior")
def validate_m1_response_prior_command(output_directory: Path) -> None:
    """Replay prior penalties, saved predictions and optimizer records without refitting."""
    try:
        validate_m1_response_prior(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 response-prior study: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid simulation-only response-prior split-objective replay")


@simulate_app.command("fit-m1-background-pixels")
def fit_m1_background_pixels_command(output_directory: Path, config_path: Path) -> None:
    """Add geometry-selected background pixels to saved six-parameter M1 spectra."""
    try:
        built = build_m1_background_pixels(config_path)
        written = write_m1_background_pixels(built, output_directory)
        validate_m1_background_pixels(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 background-pixel study blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; saved observations and baseline fits reused")
    typer.echo(
        f"fit pixels: {built.payload['extended_pixel_count']}; "
        f"new retained attempts: {len(built.payload['fit_attempts'])}"
    )
    typer.echo(f"figure: {written.figure_path}")
    typer.echo(f"Chinese summary: {written.chinese_path}")
    typer.echo(f"English summary: {written.english_path}")


@simulate_app.command("validate-m1-background-pixels")
def validate_m1_background_pixels_command(output_directory: Path) -> None:
    """Replay background geometry and saved predictions without re-optimization."""
    try:
        validate_m1_background_pixels(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 background-pixel study: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid simulation-only background-pixel geometry/prediction replay")


@simulate_app.command("fit-m1-joint-response-background")
def fit_m1_joint_response_background_command(
    output_directory: Path,
    config_path: Path,
) -> None:
    """Fit signed response/background shapes with CPU truths and fixed-shape ablation."""
    try:
        built = build_m1_joint_response_background(config_path)
        root = write_m1_joint_response_background(built, output_directory)
        validate_m1_joint_response_background(root)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 joint shape study blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; convergence is not identifiability")
    typer.echo(
        f"fit rows: {len(built.payload['fit_rows'])}; "
        f"retained attempts: {len(built.payload['fit_attempts'])}"
    )
    typer.echo(f"Chinese summary: {root / 'm1-joint-response-background.zh.md'}")
    typer.echo(f"English summary: {root / 'm1-joint-response-background.en.md'}")


@simulate_app.command("validate-m1-joint-response-background")
def validate_m1_joint_response_background_command(output_directory: Path) -> None:
    """Replay hashes, noise seeds, fit predictions and chi-square without refitting."""
    try:
        validate_m1_joint_response_background(output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M1 joint shape study: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("valid simulation-only joint shape prediction/sample replay")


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


@simulate_app.command("validate-m1-background")
def validate_m1_background_command(output_directory: Path) -> None:
    """Validate the saved three-arm M1 detector-background ablation."""

    try:
        validated = validate_m1_background_ablation(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 background ablation: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 background rows: {validated.row_count}")


@simulate_app.command("recover-m1-joint-bias")
def recover_m1_joint_bias_command(
    backend_directory: Path,
    recovery_config_path: Path,
    output_directory: Path,
) -> None:
    """Contrast fast-self and full-CPU noise-free M1 count recovery."""

    try:
        result = run_m1_joint_recovery_bias(backend_directory, recovery_config_path)
        written = write_m1_joint_recovery_bias(result, output_directory)
        validated = validate_m1_joint_recovery_bias(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 joint recovery bias blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; noiseless backend bias is not uncertainty")
    typer.echo(f"scenarios: {validated.row_count}; recovered: {validated.recovered_count}")
    typer.echo(f"arrays: {written.arrays_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("validate-m1-joint-recovery")
def validate_m1_joint_recovery_command(output_directory: Path) -> None:
    """Validate saved paired deterministic M1 recovery results."""

    try:
        validated = validate_m1_joint_recovery_bias(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 joint recovery bias: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 joint recovery rows: {validated.row_count}")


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


@simulate_app.command("validate-m1-joint-backend")
def validate_m1_joint_backend_command(output_directory: Path) -> None:
    """Validate saved M1 analytic-vs-CPU count comparisons."""

    try:
        validated = validate_m1_joint_backend_audit(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 joint backend audit: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 backend rows: {validated.row_count}")


@simulate_app.command("analyze-m1-joint-shape")
def analyze_m1_joint_shape(
    local_directory: Path,
    joint_directory: Path,
    instrument_config_path: Path,
    output_directory: Path,
) -> None:
    """Compare full-CPU joint M1 corners with local and finite-additive shape predictions."""

    try:
        result = build_m1_joint_shape_linearity(
            local_directory, joint_directory, instrument_config_path
        )
        written = write_m1_joint_shape_linearity(result, output_directory)
        validated = validate_m1_joint_shape_linearity(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 joint shape analysis blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; relative errors are not experimental accuracy")
    typer.echo(f"joint corners: {validated.row_count}; compared: {validated.compared_count}")
    typer.echo(f"figure: {written.figure_path}")
    typer.echo(f"arrays: {written.arrays_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("validate-m1-joint-shape")
def validate_m1_joint_shape(output_directory: Path) -> None:
    """Validate a saved M1 joint shape-error comparison."""

    try:
        validated = validate_m1_joint_shape_linearity(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 joint shape analysis: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 joint shape rows: {validated.compared_count}")


@simulate_app.command("analyze-m1-local-shape")
def analyze_m1_local_shape(
    scenario_directory: Path,
    instrument_config_path: Path,
    output_directory: Path,
    exposure_s: float = 0.1,
) -> None:
    """Audit two central M1 temperature/width shape-derivative step sizes."""

    try:
        result = build_m1_local_shape_steps(
            scenario_directory, instrument_config_path, exposure_s=exposure_s
        )
        written = write_m1_local_shape_steps(result, output_directory)
        validated = validate_m1_local_shape_steps(written.directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 local shape-step audit blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("simulation assumptions only; singular values are not experimental error bars")
    typer.echo(f"steps: {validated.step_count}; computed: {validated.computed_count}")
    typer.echo(f"figure: {written.figure_path}")
    typer.echo(f"arrays: {written.arrays_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("validate-m1-local-shape")
def validate_m1_local_shape(output_directory: Path) -> None:
    """Check saved local shape-derivative numerical identities and file hashes."""

    try:
        validated = validate_m1_local_shape_steps(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 local shape-step audit: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid simulation-only M1 local shape steps: {validated.computed_count}")


@simulate_app.command("inspect-preview-lines")
def inspect_m1_preview_lines(output_directory: Path) -> None:
    """Print intrinsic line radiances from a validated simulation-only M1 preview."""

    try:
        summary = summarize_m1_preview_lines(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid M1 preview: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"preview: {summary.preview_id}; simulation assumptions only")
    typer.echo(f"manifest hash: {summary.manifest_file_hash}")
    typer.echo(
        "transition_id\twavelength_nm\tintegrated_radiance_W_m2_sr\tfraction_of_total_line_radiance"
    )
    for line in summary.lines:
        typer.echo(
            f"{line.transition_id}\t{line.wavelength_nm:.9g}\t"
            f"{line.integrated_radiance_W_m2_sr:.9g}\t"
            f"{line.fraction_of_total_line_radiance:.9g}"
        )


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


@simulate_app.command("fuse-m1-exposures")
def fuse_m1_exposures(
    preview_config_path: Path,
    atomic_snapshot_path: Path,
    line_selection_path: Path,
    instrument_config_path: Path,
    output_directory: Path,
    exposures_s: str = "0.01,0.1,10",
) -> None:
    """Fuse deterministic, quantized M1 frames while retaining saturation masks."""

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
        fusion = build_m1_exposure_fusion(preview, exposures_s=exposure_axis)
        written = write_m1_exposure_fusion(fusion, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 exposure fusion blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("deterministic simulation only; no stochastic or measured-noise claim")
    typer.echo(f"frame statuses: {[row.status for row in fusion.frame_rows]}")
    typer.echo(f"pixel statuses: {fusion.pixel_status_counts}")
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


@simulate_app.command("audit-m2-forward")
def audit_m2_forward_from_files(
    replay_config_path: Path,
    grid_config_path: Path,
    atomic_snapshot_path: Path,
    topology_path: Path,
    rate_snapshot_path: Path,
    instrument_config_path: Path,
    output_path: Path,
) -> None:
    """Replay a file-bound, test-only M2 population-to-pixel stress audit."""

    try:
        audit = run_m2_forward_stress_from_files(
            replay_config_path,
            grid_config_path,
            atomic_snapshot_path,
            topology_path,
            rate_snapshot_path,
            instrument_config_path,
        )
        written = write_m2_forward_stress_audit(audit, output_path)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M2 forward replay blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("synthetic software test only; not a physical M2 prediction")
    typer.echo(f"M2 forward stress: {audit.status}; attempts: {len(audit.records)}")
    typer.echo(f"report: {written}")
    if audit.status != "passed":
        raise typer.Exit(code=1)


@simulate_app.command("validate-m2-forward")
def validate_m2_forward_report(report_path: Path) -> None:
    """Validate stored M2 forward counts and statuses without rerunning the model."""

    try:
        validated = validate_m2_forward_stress_artifact(report_path)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"invalid M2 forward artifact: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid M2 forward artifact: {validated.audit_id}")
    typer.echo(f"status: {validated.status}; attempts: {validated.record_count}")
    typer.echo(f"pixels: {validated.pixel_count}; counts: {validated.status_counts}")
    typer.echo(f"content hash: {validated.content_sha256}")


@simulate_app.command("preview-m2-forward")
def preview_m2_forward_pair(
    report_path: Path,
    output_directory: Path,
    baseline_variant_id: str = "baseline",
    ablated_variant_id: str = "no_stepwise_4s_to_4p",
) -> None:
    """Plot one validated, paired M2 synthetic pixel spectrum without rerunning physics."""

    try:
        preview = build_m2_forward_pair_preview(
            report_path,
            baseline_variant_id=baseline_variant_id,
            ablated_variant_id=ablated_variant_id,
        )
        written = write_m2_forward_pair_preview(preview, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M2 forward preview blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("synthetic software test only; not a physical M2 prediction")
    typer.echo(
        f"selected attempts: {preview.baseline.attempt_index}, {preview.ablated.attempt_index}"
    )
    typer.echo(
        f"eligible pairs: {preview.eligible_pair_count}; skipped: {preview.skipped_pair_count}"
    )
    typer.echo(f"figure: {written.figure_path}")
    typer.echo(f"pixels: {written.csv_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("overview-m2-forward")
def overview_m2_forward_ablation(
    report_path: Path,
    output_directory: Path,
    baseline_variant_id: str = "baseline",
    ablated_variant_id: str = "no_stepwise_4s_to_4p",
) -> None:
    """Summarize every matched condition in a validated synthetic M2 report."""

    try:
        overview = build_m2_forward_ablation_overview(
            report_path,
            baseline_variant_id=baseline_variant_id,
            ablated_variant_id=ablated_variant_id,
        )
        written = write_m2_forward_ablation_overview(overview, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M2 forward overview blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("synthetic software test only; not a physical M2 prediction")
    typer.echo(f"{len(overview.rows)} conditions from {overview.source_attempt_count} attempts")
    typer.echo(f"comparison statuses: {overview.comparison_status_counts}")
    typer.echo(f"figure: {written.figure_path}")
    typer.echo(f"table: {written.csv_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("sensitivity-m2-rate")
def sensitivity_m2_rate(
    replay_config_path: Path,
    grid_config_path: Path,
    atomic_snapshot_path: Path,
    topology_path: Path,
    rate_snapshot_path: Path,
    instrument_config_path: Path,
    process_group: str,
    output_directory: Path,
    low_factor: float = 0.9,
    high_factor: float = 1.1,
) -> None:
    """Rerun a synthetic M2 grid at three hypothetical rate scales."""

    try:
        audit = run_m2_rate_sensitivity_from_files(
            replay_config_path,
            grid_config_path,
            atomic_snapshot_path,
            topology_path,
            rate_snapshot_path,
            instrument_config_path,
            process_group=process_group,
            low_factor=low_factor,
            high_factor=high_factor,
        )
        written = write_m2_rate_sensitivity_audit(audit, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M2 rate sensitivity blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("synthetic software test only; rate factors are not physical uncertainty bounds")
    typer.echo(f"{len(audit.rows)} condition-variant rows; {len(audit.scenarios)} scale scenarios")
    typer.echo(f"comparison statuses: {audit.comparison_status_counts}")
    typer.echo(f"table: {written.csv_path}")
    typer.echo(f"report: {written.report_path}")


@simulate_app.command("rank-m2-rate-groups")
def rank_m2_rate_groups(
    replay_config_path: Path,
    grid_config_path: Path,
    atomic_snapshot_path: Path,
    topology_path: Path,
    rate_snapshot_path: Path,
    instrument_config_path: Path,
    output_directory: Path,
    baseline_variant_id: str = "baseline",
    low_factor: float = 0.9,
    high_factor: float = 1.1,
) -> None:
    """Compare every synthetic electron-impact rate group on the same grid."""

    try:
        ranking = run_m2_rate_group_ranking_from_files(
            replay_config_path,
            grid_config_path,
            atomic_snapshot_path,
            topology_path,
            rate_snapshot_path,
            instrument_config_path,
            baseline_variant_id=baseline_variant_id,
            low_factor=low_factor,
            high_factor=high_factor,
        )
        written = write_m2_rate_group_ranking(ranking, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M2 rate-group ranking blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("synthetic software test only; rankings are not physical Ar priorities")
    typer.echo(f"{len(ranking.groups)} groups; {len(ranking.rows)} summary rows")
    typer.echo(f"ranked: {sum(row.ranking_status == 'ranked' for row in ranking.rows)}")
    typer.echo(f"table: {written.csv_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@simulate_app.command("map-m2-pixel-sensitivity")
def map_m2_pixel_sensitivity(
    replay_config_path: Path,
    grid_config_path: Path,
    atomic_snapshot_path: Path,
    topology_path: Path,
    rate_snapshot_path: Path,
    instrument_config_path: Path,
    output_directory: Path,
    baseline_variant_id: str = "baseline",
    low_factor: float = 0.9,
    high_factor: float = 1.1,
    relative_support_floor: float = 1e-6,
) -> None:
    """Map synthetic rate-group sensitivity onto detector pixels."""

    try:
        if not math.isfinite(relative_support_floor) or not 0 < relative_support_floor < 1:
            raise ValueError("relative support floor must satisfy 0 < floor < 1")
        ranking = run_m2_rate_group_ranking_from_files(
            replay_config_path,
            grid_config_path,
            atomic_snapshot_path,
            topology_path,
            rate_snapshot_path,
            instrument_config_path,
            baseline_variant_id=baseline_variant_id,
            low_factor=low_factor,
            high_factor=high_factor,
        )
        atlas = build_m2_pixel_sensitivity_atlas(
            ranking, relative_support_floor=relative_support_floor
        )
        written = write_m2_pixel_sensitivity_atlas(atlas, output_directory)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M2 pixel sensitivity blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo("synthetic software test only; pixel map is not a real Ar OES diagnostic")
    typer.echo(f"{len(atlas.process_groups)} groups; {atlas.pixel_count} detector pixels")
    typer.echo(f"pixel comparison statuses: {atlas.row_status_counts}")
    typer.echo(f"figure: {written.figure_path}")
    typer.echo(f"rows: {written.rows_csv_path}")
    typer.echo(f"summary: {written.summary_csv_path}")
    typer.echo(f"manifest: {written.manifest_path}")


@experiment_app.command("inspect-covariance-snapshot")
def inspect_covariance_snapshot(metadata_path: Path, data_root: Path) -> None:
    """Check external reference-bound full covariance identities without endorsing its method."""

    try:
        provider = load_full_calibration_covariance_snapshot(metadata_path, data_root=data_root)
        for path, expected in (
            (provider.metadata_path, provider.metadata_file_sha256),
            (provider.npz_path, provider.npz_file_sha256),
            (provider.method_document_path, provider.method_document_sha256),
        ):
            if file_sha256(path) != expected:
                raise ValueError(f"covariance snapshot source changed: {path.name}")
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"covariance snapshot blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"snapshot: {provider.snapshot_id}; version: {provider.provider_version}")
    typer.echo(f"review: {provider.review_status}; reviewer: {provider.reviewer}")
    typer.echo(f"scope: {provider.scope}")
    typer.echo(
        f"measurement: {provider.measurement_id}; "
        f"calibration: {provider.calibration_id}; "
        f"instrument context: {provider.instrument_context_id}"
    )
    typer.echo(
        f"pixels: {provider.pixel_index.size}; "
        f"matrix shape: {provider.covariance_matrix_counts2.shape}; units: counts^2"
    )
    typer.echo(f"metadata file hash: {provider.metadata_file_sha256}")
    typer.echo(f"covariance NPZ file hash: {provider.npz_file_sha256}")
    typer.echo(f"method document hash: {provider.method_document_sha256}")
    typer.echo(f"implementation hash: {provider.implementation_sha256}")
    source = provider.source
    typer.echo(
        f"source: {source.source_id}; version: {source.source_version}; "
        f"access: {source.access_date}; hash: {source.source_hash}; "
        f"rights: {source.license_status.value}"
    )
    typer.echo("scientific completeness: not machine-certified")
    typer.echo("parameter optimization: not supported by this static reference snapshot")


@experiment_app.command("validate-forward-trials")
def validate_experimental_forward_trials(output_directory: Path) -> None:
    """Check saved forward trials for completeness, hashes and statuses only."""

    try:
        validated = validate_experimental_forward_trial_artifact(output_directory)
    except (OSError, ValueError) as error:
        typer.echo(f"invalid forward trials: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid forward-trial artifact: {validated.model_kind}")
    typer.echo(f"measurement: {validated.measurement_id}")
    typer.echo(f"trials: {validated.total_trials}; raw compared: {validated.raw_compared_trials}")
    typer.echo(
        f"blocked: {validated.blocked_trials}; exceptions: {validated.evaluator_exception_trials}"
    )
    typer.echo(f"weighted likelihoods: {validated.weighted_likelihood_trials}")
    typer.echo("scientific approval: not evaluated by this command")


def _emit_experiment_json(content: str, output: Path | None) -> None:
    if output is None:
        typer.echo(content)
        return
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(content + "\n")


@experiment_app.command("inspect-sr430-scan")
def inspect_sr430_scan_command(
    scan_csv: Path,
    output: Annotated[Path | None, typer.Option(help="Write a new JSON report.")] = None,
) -> None:
    """Verify an SR430 wavelength-scan export and report setpoints, live times and counts."""
    try:
        observation = load_sr430_wavelength_scan(scan_csv)
        _emit_experiment_json(observation.model_dump_json(indent=2), output)
    except (OSError, ValueError) as error:
        typer.echo(f"SR430 scan blocked: {error}", err=True)
        raise typer.Exit(code=1) from error


@experiment_app.command("predict-sr430-counts")
def predict_sr430_counts_command(
    scan_csv: Path,
    request_json: Path,
    output: Annotated[Path, typer.Option(help="New prediction JSON in the request directory.")],
) -> None:
    """Generate a raw-count prediction for a hash-bound synthetic SR430 scan."""
    from arspectwin.instrument.acquisition import ScanAcquisitionBlockedError
    from arspectwin.sr430_forward import generate_sr430_raw_prediction

    try:
        if output.resolve().parent != request_json.resolve().parent:
            raise ValueError("SR430 prediction output must share the request bundle directory")
        prediction = generate_sr430_raw_prediction(scan_csv, request_json)
        _emit_experiment_json(prediction.model_dump_json(indent=2), output)
    except (OSError, ValueError, ScanAcquisitionBlockedError) as error:
        typer.echo(f"SR430 prediction blocked: {error}", err=True)
        raise typer.Exit(code=1) from error


@experiment_app.command("compare-sr430-counts")
def compare_sr430_counts_command(
    scan_csv: Path,
    prediction_json: Path,
    output: Annotated[Path | None, typer.Option(help="Write a new JSON report.")] = None,
) -> None:
    """Compare source-bound predictions and raw SR430 counts on identical scan setpoints."""
    try:
        comparison = compare_sr430_raw_counts(scan_csv, prediction_json)
        _emit_experiment_json(comparison.model_dump_json(indent=2), output)
    except (OSError, ValueError) as error:
        typer.echo(f"SR430 comparison blocked: {error}", err=True)
        raise typer.Exit(code=1) from error


@experiment_app.command("import-spectra-object")
def import_spectra_object_command(
    object_json: Path,
    data_root: Path,
    sha256: Annotated[str, typer.Option(help="Expected SHA-256 of the upstream object file.")],
    output: Annotated[Path | None, typer.Option(help="Write a new local import JSON.")] = None,
) -> None:
    """Read the exchange profile without changing the upstream object or EXP-AR approval."""
    from arspectwin.experiment.spectra_object import import_spectra_object

    try:
        result = import_spectra_object(object_json, expected_sha256=sha256, data_root=data_root)
        _emit_experiment_json(result.model_dump_json(indent=2), output)
    except (ValueError, OSError) as error:
        typer.echo(f"spectra-object import blocked: {error}", err=True)
        raise typer.Exit(code=1) from error


@experiment_app.command("run-m1-rehearsal")
def run_experimental_m1_rehearsal_files_command(
    config_path: Path,
    bundle_root: Path,
) -> None:
    """Read hash-bound files and print every M1 measurement/trial status without fitting."""

    try:
        run = run_m1_rehearsal_from_files(config_path, bundle_root=bundle_root)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"M1 rehearsal setup blocked: {error}", err=True)
        raise typer.Exit(code=1) from error
    rehearsal = run.rehearsal
    typer.echo(f"run: {run.run_id}; config hash: {run.config_file_sha256}")
    typer.echo(
        f"measurements: {rehearsal.total_measurements}; "
        f"evaluated: {rehearsal.evaluated_measurements}; "
        f"blocked: {rehearsal.blocked_measurements}"
    )
    for record in rehearsal.records:
        if record.status == "blocked":
            typer.echo(
                f"blocked: {record.measurement_id} [{record.stage}/{record.reason_code}] "
                f"{record.error_message}",
                err=True,
            )
            continue
        assert record.trials is not None
        trials = record.trials
        typer.echo(
            f"evaluated: {record.measurement_id}; trials: {trials.total_trials}; "
            f"raw compared: {trials.raw_compared_trials}; trial blocked: {trials.blocked_trials}; "
            f"weighted: {trials.weighted_likelihood_trials}"
        )
        for trial in trials.trials:
            if trial.status != "evaluated":
                typer.echo(
                    f"trial blocked: {record.measurement_id} #{trial.trial_index} "
                    f"[{trial.reason_code}] {trial.error_message}",
                    err=True,
                )
    typer.echo("scientific approval: not evaluated by this command")
    if rehearsal.blocked_measurements:
        raise typer.Exit(code=2)


@experiment_app.command("validate-intake")
def validate_experiment_intake(
    manifest_path: Path,
    data_root: Path,
    report_path: Annotated[
        Path | None,
        typer.Option(help="Optional new JSON report path; existing files are never overwritten."),
    ] = None,
) -> None:
    """Verify every declared experimental/calibration CSV and its provenance hash."""

    try:
        loaded = load_experiment_intake_manifest(manifest_path)
        report = inspect_experiment_intake(loaded, data_root=data_root)
        written = (
            write_experiment_intake_report(report, report_path) if report_path is not None else None
        )
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"intake invalid: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"intake: {report.intake_id}")
    typer.echo(f"status: {report.status}")
    typer.echo(
        f"files: {report.file_count}; verified: {report.verified_file_count}; "
        f"failed: {report.failed_file_count}"
    )
    typer.echo(
        f"measurements: {report.measurement_count}; machine-valid: "
        f"{report.machine_valid_measurement_count}; blocked: {report.blocked_measurement_count}"
    )
    typer.echo(f"human review: {report.human_review_status.value}")
    for record in report.files:
        if record.status == "failed":
            typer.echo(
                f"failed file: {record.file_id} [{record.error_type}] {record.error_message}",
                err=True,
            )
    if written is not None:
        typer.echo(f"report: {written}")
    if report.status == "machine_validation_failed":
        raise typer.Exit(code=1)


@experiment_app.command("inspect-observations")
def inspect_experimental_observations(
    manifest_path: Path,
    report_path: Path,
    data_root: Path,
    review_policy: str = typer.Option(
        "approved_only",
        help="approved_only for scientific use; machine_valid for explicit development access.",
    ),
) -> None:
    """Inspect the read-only adapter from audited CSV files to aligned measurement arrays."""

    try:
        manifest = load_experiment_intake_manifest(manifest_path)
        report = load_experiment_intake_report(report_path)
        assembly = assemble_experimental_observations(
            manifest,
            report,
            data_root=data_root,
            review_policy=review_policy,
        )
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"experimental observation inspection failed: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"intake: {assembly.intake_id}")
    typer.echo(f"review policy: {assembly.review_policy.value}")
    typer.echo(
        f"measurements: {len(assembly.records)}; loaded: {assembly.loaded_count}; "
        f"blocked: {assembly.blocked_count}"
    )
    typer.echo(f"approved for scientific use: {assembly.approved_for_scientific_use_count}")
    for record in assembly.records:
        if record.status == "blocked":
            typer.echo(
                f"blocked: {record.measurement_id} [{record.reason_code}] {record.error_message}",
                err=True,
            )
    if assembly.blocked_count:
        raise typer.Exit(code=2)


@experiment_app.command("inspect-preprocessing")
def inspect_experimental_preprocessing(
    config_path: Path,
    manifest_path: Path,
    report_path: Path,
    data_root: Path,
    review_policy: str = typer.Option(
        "approved_only",
        help="approved_only for scientific use; machine_valid for explicit development access.",
    ),
) -> None:
    """Inspect dark-processing readiness without writing transformed experimental data."""

    try:
        loaded_config = load_experimental_preprocessing_config(config_path)
        manifest = load_experiment_intake_manifest(manifest_path)
        report = load_experiment_intake_report(report_path)
        observations = assemble_experimental_observations(
            manifest,
            report,
            data_root=data_root,
            review_policy=review_policy,
        )
        prepared = preprocess_experimental_observations(
            observations,
            config=loaded_config.config,
            config_file_sha256=loaded_config.file_hash,
        )
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"experimental preprocessing inspection failed: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"preprocessing: {prepared.preprocessing_id}")
    typer.echo(
        f"measurements: {len(prepared.records)}; processed: {prepared.processed_count}; "
        f"blocked: {prepared.blocked_count}"
    )
    typer.echo(f"weighted-inference ready: {prepared.weighted_inference_ready_count}")
    typer.echo(
        "dark subtraction: "
        f"{'enabled' if loaded_config.config.dark_subtraction_enabled else 'disabled'}"
    )
    typer.echo(f"uncertainty mode: {loaded_config.config.uncertainty_mode}")
    for record in prepared.records:
        if record.status == "blocked":
            typer.echo(
                f"blocked: {record.measurement_id} [{record.reason_code}] {record.error_message}",
                err=True,
            )
    if prepared.blocked_count:
        raise typer.Exit(code=2)


@gate_app.command("audit-m2-g2")
def audit_m2_g2_gate(
    config_path: Path,
    project_root: Path,
    report_path: Path,
) -> None:
    """Audit every M2/G2 prerequisite and write a non-overwriting readiness report."""

    try:
        loaded = load_m2_g2_readiness_config(config_path)
        report = audit_m2_g2_readiness(loaded, project_root=project_root)
        written = write_m2_g2_readiness_report(report, report_path)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"G2 readiness audit failed: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"gate: {report.gate_id}")
    typer.echo(f"status: {report.status}")
    typer.echo(
        f"requirements: {report.requirement_count}; satisfied: {report.satisfied_count}; "
        f"blocked: {report.blocked_count}; failed: {report.failed_count}"
    )
    typer.echo(f"scientific decision: {report.scientific_gate_decision}")
    for record in report.requirements:
        if record.status != "satisfied":
            typer.echo(
                f"{record.status}: {record.requirement_id} [{record.reason_code}]",
                err=record.status == "failed",
            )
    typer.echo(f"report: {written}")
    if report.status == "failed":
        raise typer.Exit(code=1)
    if report.status == "blocked":
        raise typer.Exit(code=2)


@review_app.command("validate-physical-input-decision")
def validate_physical_input_decision(packet_path: Path, decision_path: Path) -> None:
    """Validate a separately authored human decision against an immutable review packet."""

    try:
        packet = load_physical_input_review_packet(packet_path)
        decision = load_physical_input_review_decision(decision_path)
        validate_physical_input_review_decision(packet, decision)
    except (OSError, ValueError, ValidationError) as error:
        typer.echo(f"physical-input decision invalid: {error}", err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"valid physical-input decision: {decision.decision_id}")
    typer.echo(f"packet: {packet.packet_id} sha256:{packet.content_sha256}")
    typer.echo(f"overall decision: {decision.overall_decision}")
    typer.echo(f"reviewer: {decision.reviewer}; reviewed at: {decision.reviewed_at.isoformat()}")


if __name__ == "__main__":  # pragma: no cover
    app()

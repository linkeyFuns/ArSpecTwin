"""M1 fitting, recovery, design, sweep, and learning CLI commands."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError

from arspectwin.cli_commands.apps import simulate_app
from arspectwin.cli_commands.common import (
    _run_error,
)
from arspectwin.datasets.m1_learning import (
    validate_m1_learning_dataset,
    write_m1_learning_dataset,
)
from arspectwin.datasets.m1_merged_learning import build_merged_learning_dataset
from arspectwin.identifiability import (
    build_m1_joint_shape_linearity,
    build_m1_local_shape_steps,
    validate_m1_joint_shape_linearity,
    validate_m1_local_shape_steps,
    write_m1_joint_shape_linearity,
    write_m1_local_shape_steps,
)
from arspectwin.infer.m1_background_pixels import (
    build_m1_background_pixels,
    validate_m1_background_pixels,
    write_m1_background_pixels,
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
from arspectwin.infer.m1_response_prior import (
    build_m1_response_prior,
    validate_m1_response_prior,
    write_m1_response_prior,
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
from arspectwin.learn.m1_evaluation_protocol import freeze_evaluation
from arspectwin.learn.m1_frozen_evaluation import finish_evaluation
from arspectwin.learn.m1_ridge import run_m1_ridge
from arspectwin.learn.m1_summary_ridge import run_summary_ridge
from arspectwin.learn.saved_prediction import run_saved_predictions
from arspectwin.simulate import (
    build_m1_exposure_fusion,
    build_m1_simulation_preview,
    load_batch_run_config,
    validate_batch_artifacts,
    write_m1_exposure_fusion,
)
from arspectwin.simulate.authoritative_entries import fit_synthetic_line
from arspectwin.simulate.m1_joint_design import (
    build_m1_joint_design,
    validate_m1_joint_design,
)
from arspectwin.simulate.m1_operating_sweep import (
    build_m1_operating_sweep,
    validate_m1_operating_sweep,
    write_m1_operating_sweep,
)
from arspectwin.simulate.synthetic_line_fit import LineFitRequest


@simulate_app.command("fit-synthetic-line")
def fit_synthetic_line_command(request: Path) -> None:
    """Run the shared synthetic line fit with a JSON request."""
    try:
        result = fit_synthetic_line(LineFitRequest.model_validate_json(request.read_bytes()))
    except (OSError, ValueError, RuntimeError) as error:
        _run_error(error)
    typer.echo(result.model_dump_json())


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


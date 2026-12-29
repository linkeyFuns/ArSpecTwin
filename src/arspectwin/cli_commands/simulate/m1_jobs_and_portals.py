"""M1 job, portal, recipe, window, and export CLI commands."""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError

from arspectwin.cli_commands.apps import simulate_app
from arspectwin.cli_commands.common import (
    call_repository_workflow,
)
from arspectwin.datasets.m1_joint_learning import build_m1_joint_learning_dataset
from arspectwin.datasets.m1_learning import (
    build_m1_learning_dataset,
    validate_m1_learning_dataset,
    write_m1_learning_dataset,
)
from arspectwin.infer.m1_detector_pilot_recipe import (
    execute_m1_detector_pilot_recipe,
    load_m1_detector_pilot_recipe,
    validate_m1_detector_pilot_recipe_run,
)
from arspectwin.infer.m1_width_pipeline_handoff import (
    execute_m1_width_pipeline_handoff,
    validate_m1_width_pipeline_handoff,
)
from arspectwin.learn.m1_job_prediction import (
    FrozenJobPredictors,
    inspect_job_prediction,
    reserve_job_prediction,
    run_reserved_job_prediction,
)
from arspectwin.simulate import (
    build_m1_simulation_preview,
    summarize_m1_preview_lines,
    write_m1_simulation_preview,
)
from arspectwin.simulate.m1_demo_portal import run_demo_portal
from arspectwin.simulate.m1_detector_pipeline import (
    execute_m1_detector_pipeline,
    validate_m1_detector_pipeline,
)
from arspectwin.simulate.m1_detector_source_recipe import (
    execute_m1_detector_source_recipe,
    load_m1_detector_source_recipe,
    validate_m1_detector_source_recipe_run,
)
from arspectwin.simulate.m1_expanded_portal import run_expanded_portal
from arspectwin.simulate.m1_forward_recipe import (
    execute_m1_forward_recipe,
    load_m1_forward_recipe,
    validate_m1_forward_recipe_run,
)
from arspectwin.simulate.m1_job_summary import save_job_summary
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
)
from arspectwin.simulate.m1_workbench import serve_m1_workbench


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


@simulate_app.command("instrument-window")
def simulate_instrument_window(
    source: Path,
    output: Path,
    min_nm: Annotated[float, typer.Option("--min-nm", help="Lower wavelength edge in nm.")],
    max_nm: Annotated[float, typer.Option("--max-nm", help="Upper wavelength edge in nm.")],
    pixels: Annotated[int, typer.Option("--pixels", help="Number of detector pixels.")],
) -> None:
    """Propagate a saved population through a repository detector window."""

    workflow = call_repository_workflow(
        "workflows.simulate_m2_instrument_window", "simulate_m2_instrument_window.py"
    )
    try:
        workflow.run(source, output, min_nm, max_nm, pixels)  # type: ignore[attr-defined]
    except (OSError, ValueError, ValidationError, RuntimeError) as error:
        typer.echo(f"Instrument-window simulation failed: {error}", err=True)
        raise typer.Exit(code=1) from error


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


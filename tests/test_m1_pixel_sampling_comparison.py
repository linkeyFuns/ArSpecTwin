"""Only pixel sampling may vary in the fixed-radiance M1 pilot comparison."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from test_m1_source_background_noise import _config
from test_m1_source_background_recovery import _source
from typer.testing import CliRunner

from arspectwin.atomic import file_sha256
from arspectwin.cli import app
from arspectwin.infer.m1_background_ablation import (
    run_m1_background_ablation,
    write_m1_background_ablation,
)
from arspectwin.infer.m1_joint_backend_audit import (
    audit_m1_joint_backend,
    write_m1_joint_backend_audit,
)
from arspectwin.infer.m1_pixel_sampling_comparison import (
    build_m1_pixel_sampling_comparison,
    validate_m1_pixel_sampling_comparison,
    write_m1_pixel_sampling_comparison,
)
from arspectwin.infer.m1_source_background_noise import (
    run_m1_source_background_noise,
    write_m1_source_background_noise,
)
from arspectwin.simulate import build_m1_simulation_preview
from arspectwin.simulate.m1_scenario_sweep import (
    M1ScenarioSweepConfig,
    run_m1_scenario_sweep,
    write_m1_scenario_sweep,
)
from arspectwin.simulate.m1_source_continuum import (
    build_m1_source_continuum,
    write_m1_source_continuum,
)


def test_pixel_summary_rejects_duplicate_grid(tmp_path: Path) -> None:
    source = _source(tmp_path)
    config = _config(tmp_path, "off", 1)
    result = run_m1_source_background_noise(
        source, config, source_amplitude_reference_directory=source
    )
    first = write_m1_source_background_noise(result, tmp_path / "first")
    second = write_m1_source_background_noise(result, tmp_path / "second")
    with pytest.raises(ValueError, match="duplicate pixel count"):
        build_m1_pixel_sampling_comparison([first.directory, second.directory])


def test_pixel_summary_recomputes_and_validates_independent_grids(tmp_path: Path) -> None:
    reference_source = _source(tmp_path)
    source_manifest = json.loads(
        (reference_source / "m1-source-continuum.manifest.json").read_text(encoding="utf-8")
    )
    inputs = {item["label"]: Path(item["path"]) for item in source_manifest["input_files"]}
    config_path = _config(tmp_path, "off", 1)
    first = write_m1_source_background_noise(
        run_m1_source_background_noise(
            reference_source,
            config_path,
            source_amplitude_reference_directory=reference_source,
        ),
        tmp_path / "first-noise",
    )
    instrument = yaml.safe_load(inputs["instrument_config"].read_text(encoding="utf-8"))
    instrument["model_id"] = "synthetic-double-pixel-test-only"
    instrument["pixel_count"] *= 2
    instrument_path = tmp_path / "double-pixel-instrument.yaml"
    instrument_path.write_text(yaml.safe_dump(instrument), encoding="utf-8")
    preview = build_m1_simulation_preview(
        inputs["preview_config"],
        inputs["atomic_snapshot"],
        inputs["line_selection"],
        instrument_path,
    )
    cpu_manifest = json.loads(inputs["cpu_manifest"].read_text(encoding="utf-8"))
    cpu_config_path = tmp_path / "double-pixel-scenarios.yaml"
    cpu_config_path.write_text(yaml.safe_dump(cpu_manifest["config"]), encoding="utf-8")
    cpu = run_m1_scenario_sweep(
        preview,
        M1ScenarioSweepConfig.model_validate(cpu_manifest["config"]),
        config_file_sha256=file_sha256(cpu_config_path),
    )
    cpu_dir = write_m1_scenario_sweep(cpu, tmp_path / "double-pixel-cpu").directory
    backend = audit_m1_joint_backend(cpu_dir)
    assert all(row.status == "within_tolerance" for row in backend.rows)
    backend_dir = write_m1_joint_backend_audit(
        backend, tmp_path / "double-pixel-backend"
    ).directory
    background = run_m1_background_ablation(backend_dir, inputs["ablation_config"])
    background_dir = write_m1_background_ablation(
        background, tmp_path / "double-pixel-background"
    ).directory
    source = build_m1_source_continuum(background_dir)
    source_dir = write_m1_source_continuum(
        source, tmp_path / "double-pixel-source"
    ).directory
    second = write_m1_source_background_noise(
        run_m1_source_background_noise(
            source_dir,
            config_path,
            source_amplitude_reference_directory=reference_source,
        ),
        tmp_path / "second-noise",
    )
    summary = build_m1_pixel_sampling_comparison([second.directory, first.directory])
    assert [row.pixel_count for row in summary.rows] == [30, 60]
    assert all(row.max_relative_line_signal_drift <= 1e-6 for row in summary.rows)
    written = write_m1_pixel_sampling_comparison(summary, tmp_path / "summary")
    assert validate_m1_pixel_sampling_comparison(written.directory).pixel_grid_count == 2
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m1_pixel_sampling_comparison(summary, written.directory)
    cli = CliRunner().invoke(
        app, ["simulate", "validate-m1-pixel-sampling", str(written.directory)]
    )
    assert cli.exit_code == 0, cli.output
    created = CliRunner().invoke(
        app,
        [
            "simulate",
            "compare-m1-pixel-sampling",
            str(tmp_path / "cli-summary"),
            str(first.directory),
            str(second.directory),
        ],
    )
    assert created.exit_code == 0, created.output
    assert validate_m1_pixel_sampling_comparison(tmp_path / "cli-summary").pixel_grid_count == 2
    written.manifest_path.write_text(
        written.manifest_path.read_text(encoding="utf-8") + "changed", encoding="utf-8"
    )
    with pytest.raises((ValueError, json.JSONDecodeError)):
        validate_m1_pixel_sampling_comparison(written.directory)

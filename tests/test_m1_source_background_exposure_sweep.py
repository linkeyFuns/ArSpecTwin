"""Auditable exposure-axis summary of paired source-background noise artifacts."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from test_m1_source_background_noise import _config
from test_m1_source_background_recovery import _source
from typer.testing import CliRunner

from arspectwin.cli import app
from arspectwin.infer.m1_source_background_exposure_sweep import (
    build_m1_source_background_exposure_sweep,
    validate_m1_source_background_exposure_sweep,
    write_m1_source_background_exposure_sweep,
)
from arspectwin.infer.m1_source_background_noise import (
    run_m1_source_background_noise,
    write_m1_source_background_noise,
)
from arspectwin.instrument import load_general_spectrometer_config


def test_exposure_sweep_summary_keeps_saturation_and_input_hashes(tmp_path: Path) -> None:
    source = _source(tmp_path)
    manifest = json.loads((source / "m1-source-continuum.manifest.json").read_text())
    instrument_path = next(
        item["path"] for item in manifest["input_files"] if item["label"] == "instrument_config"
    )
    baseline_s = load_general_spectrometer_config(instrument_path).model.exposure_s
    roots = []
    for name, exposure_s in (("short", baseline_s / 2), ("base", baseline_s), ("sat", 1e6)):
        config = _config(tmp_path, "off", 1, exposure_s)
        result = run_m1_source_background_noise(source, config)
        roots.append(write_m1_source_background_noise(result, tmp_path / name).directory)
    summary = build_m1_source_background_exposure_sweep(roots, required_interior_fraction=0.9)
    assert len(summary.rows) == 3
    assert summary.rows[-1].screen_status == "expected_saturated"
    assert summary.rows[-1].expected_saturated_draws == 1
    assert summary.rows[1].effective_exposure_s == baseline_s
    written = write_m1_source_background_exposure_sweep(summary, tmp_path / "summary")
    assert validate_m1_source_background_exposure_sweep(written.directory).exposure_count == 3
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m1_source_background_exposure_sweep(summary, written.directory)
    cli_output = tmp_path / "cli-summary"
    run = CliRunner().invoke(
        app,
        [
            "simulate",
            "summarize-m1-source-background-exposures",
            str(cli_output),
            *(str(root) for root in roots),
        ],
    )
    assert run.exit_code == 0, run.output
    assert validate_m1_source_background_exposure_sweep(cli_output).exposure_count == 3
    with pytest.raises(ValueError, match="duplicate exposure"):
        build_m1_source_background_exposure_sweep([roots[0], roots[0]])
    written.manifest_path.write_bytes(written.manifest_path.read_bytes() + b"changed")
    with pytest.raises((ValueError, json.JSONDecodeError)):
        validate_m1_source_background_exposure_sweep(written.directory)

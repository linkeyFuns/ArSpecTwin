"""Figure export reads saved CPU spectra; it does not create physical observations."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from test_m1_source_background_recovery import _source
from typer.testing import CliRunner

from arspectwin.cli import app
from arspectwin.infer.m1_width_ablation_figures import (
    build_m1_width_ablation_figures,
    validate_m1_width_ablation_figures,
    write_m1_width_ablation_figures,
)
from arspectwin.infer.m1_width_ablation_report import (
    build_m1_width_ablation_report,
    write_m1_width_ablation_report,
)


def test_figures_replay_spectra_and_do_not_plot_missing_estimates(tmp_path: Path) -> None:
    source = _source(tmp_path)
    report = build_m1_width_ablation_report(source, source, [source], scenario_ids=("baseline",))
    saved = write_m1_width_ablation_report(report, tmp_path / "width-report")
    figures = build_m1_width_ablation_figures(saved.directory)
    assert figures.scenario_id == "baseline"
    assert len(figures.fixed_rows) == 1
    assert figures.omitted_fixed_rows == ()
    assert figures.no_constraint_count == 1
    written = write_m1_width_ablation_figures(figures, tmp_path / "figures")
    assert written.spectrum_path.is_file()
    assert written.error_path.is_file()
    assert validate_m1_width_ablation_figures(written.directory).case_count == 1
    manifest = json.loads(written.manifest_path.read_text(encoding="utf-8"))
    assert manifest["no_constraint_count"] == 1
    assert manifest["omitted_fixed_rows"] == []
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m1_width_ablation_figures(figures, written.directory)
    written.error_path.write_bytes(written.error_path.read_bytes() + b"tamper")
    with pytest.raises(ValueError, match="figure hash"):
        validate_m1_width_ablation_figures(written.directory)


def test_width_figure_cli_rejects_unknown_scenario(tmp_path: Path) -> None:
    source = _source(tmp_path)
    report = build_m1_width_ablation_report(source, source, [source], scenario_ids=("baseline",))
    saved = write_m1_width_ablation_report(report, tmp_path / "width-report")
    cli = CliRunner().invoke(app, [
        "simulate", "render-m1-width-ablation", str(saved.directory),
        str(tmp_path / "missing-scenario"), "--scenario-id", "absent",
    ])
    assert cli.exit_code == 1
    assert "scenario" in cli.output
    assert not (tmp_path / "missing-scenario").exists()

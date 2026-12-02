from pathlib import Path
from types import SimpleNamespace

from typer.testing import CliRunner

from arspectwin import cli


def test_plot_command_invokes_figure_environment(monkeypatch):
    calls = []
    monkeypatch.setattr(cli, "_figure_python", lambda: Path("figure-python"))
    monkeypatch.setattr(
        cli.subprocess,
        "run",
        lambda args, **kwargs: (
            calls.append((args, kwargs)) or SimpleNamespace(returncode=0, stderr="")
        ),
    )
    result = CliRunner().invoke(
        cli.app, ["simulate", "plot-instrument-window", "source", "figures"]
    )
    assert result.exit_code == 0
    assert calls[0][0] == [
        "figure-python",
        "-B",
        "-X",
        "utf8",
        "-m",
        "workflows.plot_m2_instrument_window",
        "source",
        "figures",
    ]
    assert "figures" in result.output


def test_plot_command_reports_subprocess_failure(monkeypatch):
    monkeypatch.setattr(cli, "_figure_python", lambda: Path("figure-python"))
    monkeypatch.setattr(
        cli.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=1, stderr="invalid source"),
    )
    result = CliRunner().invoke(cli.app, ["simulate", "plot-instrument-window", "source", "out"])
    assert result.exit_code != 0
    assert "invalid source" in result.output


def test_plot_command_rejects_missing_checkout(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(cli.app, ["simulate", "plot-instrument-window", "source", "out"])
    assert result.exit_code != 0
    assert "project checkout" in result.output


def test_plot_command_reports_missing_figure_environment(monkeypatch):
    def missing(*args, **kwargs):
        raise FileNotFoundError("figure environment missing")

    monkeypatch.setattr(cli.subprocess, "run", missing)
    result = CliRunner().invoke(cli.app, ["simulate", "plot-instrument-window", "source", "out"])
    assert result.exit_code != 0
    assert "Figure environment unavailable" in result.output

import re
from types import SimpleNamespace

from typer.testing import CliRunner

from arspectwin import cli


def _plain(result) -> str:
    """Flatten a CLI result into searchable text (streams and rich wrapping both vary)."""

    text = result.output + (getattr(result, "stderr", "") or "")
    return " ".join(re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", text).split())


def test_instrument_commands_dispatch(monkeypatch):
    calls = []
    fake = SimpleNamespace(
        run=lambda *x: calls.append(("run", x)), export=lambda *x: calls.append(("export", x))
    )
    monkeypatch.setattr(cli, "_repository_workflow", lambda *_: fake)
    runner = CliRunner()
    run = runner.invoke(
        cli.app,
        [
            "simulate",
            "instrument-window",
            "input",
            "result",
            "--min-nm",
            "700",
            "--max-nm",
            "900",
            "--pixels",
            "2048",
        ],
    )
    assert run.exit_code == 0
    assert calls[0][1][2:] == (700.0, 900.0, 2048)
    out = runner.invoke(cli.app, ["simulate", "export-instrument-window", "result", "csv"])
    assert out.exit_code == 0
    assert calls[1][0] == "export"


def test_instrument_window_requires_pixels():
    result = CliRunner().invoke(
        cli.app,
        ["simulate", "instrument-window", "input", "result", "--min-nm", "700", "--max-nm", "900"],
    )
    assert result.exit_code != 0
    assert "--pixels" in _plain(result)

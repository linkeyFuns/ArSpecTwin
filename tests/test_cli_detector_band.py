import re
from types import SimpleNamespace

from typer.testing import CliRunner

from arspectwin import cli


def _plain(result) -> str:
    """Flatten a CLI result into searchable text.

    Click splits stdout/stderr depending on version and rich colours and wraps the error
    panel to the terminal width, so the option name can be on another line or stream.
    """

    text = result.output + (getattr(result, "stderr", "") or "")
    return " ".join(re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", text).split())


def test_detector_band_dispatches_paths_and_limits(monkeypatch):
    calls = []
    fake = SimpleNamespace(report=lambda *args: calls.append(args))
    monkeypatch.setattr(cli.importlib, "import_module", lambda name: fake)
    result = CliRunner().invoke(
        cli.app,
        ["simulate", "detector-band", "source", "output", "--min-nm", "810", "--max-nm", "812"],
    )
    assert result.exit_code == 0
    assert [str(v) for v in calls[0][:2]] == ["source", "output"]
    assert calls[0][2:] == (810.0, 812.0)


def test_detector_band_requires_both_limits():
    result = CliRunner().invoke(
        cli.app, ["simulate", "detector-band", "source", "output", "--min-nm", "810"]
    )
    assert result.exit_code != 0
    assert "--max-nm" in _plain(result)

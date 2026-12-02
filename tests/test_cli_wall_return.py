from types import SimpleNamespace

from typer.testing import CliRunner

from arspectwin import cli


def test_wall_return_cli_dispatches_arguments(monkeypatch, tmp_path):
    calls = []
    fake = SimpleNamespace(run_and_export=lambda *args: calls.append(args))
    monkeypatch.setattr(cli.importlib, "import_module", lambda name: fake)
    result = CliRunner().invoke(
        cli.app, ["simulate", "wall-return-csv", "case.json", "result", "csv"]
    )
    assert result.exit_code == 0
    assert len(calls) == 1
    assert [str(value) for value in calls[0]] == ["case.json", "result", "csv"]


def test_wall_return_cli_reports_missing_checkout(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)

    def missing(name):
        raise ModuleNotFoundError("missing", name="workflows")

    monkeypatch.setattr(cli.importlib, "import_module", missing)
    result = CliRunner().invoke(
        cli.app, ["simulate", "wall-return-csv", "case.json", "result", "csv"]
    )
    assert result.exit_code == 1
    assert "project checkout" in result.output

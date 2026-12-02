"""Read-only browser contracts; fixtures are software-only, not physical evidence."""

from __future__ import annotations

import http.client
import json
from contextlib import contextmanager
from pathlib import Path
from threading import Thread

import numpy as np
import pytest
import yaml
from test_m1_instrument_dataset import _file_config
from typer.testing import CliRunner

from arspectwin.cli import app as cli
from arspectwin.datasets import m1_browser as web
from arspectwin.datasets import m1_instrument as data


def _browser(tmp_path: Path, monkeypatch, *, failed=False):
    config, source = _file_config(tmp_path, monkeypatch, terminal_failed=failed)
    dataset = data.export_instrument_dataset(config, tmp_path / "dataset")
    path = tmp_path / "browser.yaml"
    path.write_text(
        yaml.safe_dump(
            dict(
                schema_version="1.0.0",
                port=8770,
                workbench_port=8769,
                datasets=[dict(alias="development", directory="dataset")],
            )
        ),
        encoding="utf-8",
    )
    return web.InstrumentDatasetBrowser(path), source, dataset


@contextmanager
def _server(browser):
    server = web.create_dataset_browser_server(browser, port=0)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _call(server, path, *, method="GET", headers=None):
    connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=10)
    connection.request(method, path, headers=headers or {})
    response = connection.getresponse()
    result = response.status, response.read(), dict(response.getheaders())
    connection.close()
    return result


def test_native_row_and_inventory_are_preserved_without_execution(tmp_path, monkeypatch):
    browser, source, dataset = _browser(tmp_path, monkeypatch)
    before = {
        p: p.read_bytes() for root in (source, dataset) for p in root.rglob("*") if p.is_file()
    }
    monkeypatch.setattr(data.jobs, "run_instrument_job", lambda *args: pytest.fail("browser reran"))
    with _server(browser) as server:
        code, body, _ = _call(server, "/api/meta")
        assert code == 200 and json.loads(body)["read_only"] is True
        meta = json.loads(_call(server, "/api/datasets/development")[1])
        assert meta["sample_count"] == 2 and len(meta["sample_records"]) == 2
        assert not meta["evaluation_ready"]
        row = json.loads(
            _call(server, "/api/datasets/development/profiles/sampling-4096/samples/1")[1]
        )
        assert len(row["pixel_edges_m"]) == 4097
        assert row["record"]["sample_index"] == 1
        assert row["target_units"][0] == "K" and row["targets_SI"][0] > 10000
        assert np.array_equal(
            row["spectra_counts"],
            browser.datasets["development"].domains["sampling-4096"]["spectra_counts"][1],
        )
        assert _call(server, "/api/datasets/development/profiles/another/samples/1")[0] == 404
        assert (
            _call(server, "/api/datasets/development/profiles/sampling-4096/samples/99")[0] == 404
        )
    assert before == {
        p: p.read_bytes() for root in (source, dataset) for p in root.rglob("*") if p.is_file()
    }


def test_failed_slots_are_visible_as_null_not_nan(tmp_path, monkeypatch):
    browser, _, _ = _browser(tmp_path, monkeypatch, failed=True)
    with _server(browser) as server:
        body = _call(server, "/api/datasets/development/profiles/sampling-4096/samples/0")[1]
        row = json.loads(body)
        assert row["record"]["status"] == "source_failed"
        assert row["record"]["planned_only"]
        assert set(row["spectra_counts"]) == {None}
        assert not any(row["feature_mask"])
        assert row["targets_SI"][0] > 10000 and b"NaN" not in body


def test_bilingual_pages_and_security_headers(tmp_path, monkeypatch):
    browser, _, _ = _browser(tmp_path, monkeypatch)
    with _server(browser) as server:
        for language in ("zh", "en"):
            code, body, headers = _call(server, f"/index.{language}.html")
            assert code == 200 and f'lang="{language}"'.encode() in body
            assert b"dataset-browser.js" in body
            assert headers["Cache-Control"] == "no-store"
            assert "Content-Security-Policy" in headers
            assert headers["X-Content-Type-Options"] == "nosniff"
        assert _call(server, "/assets/dataset-browser.js")[0] == 200
        assert _call(server, "/assets/dataset-browser.css")[0] == 200


def test_allowlisted_download_is_exact_with_attachment(tmp_path, monkeypatch):
    browser, _, dataset = _browser(tmp_path, monkeypatch)
    with _server(browser) as server:
        for relative in (
            "domains/sampling-4096.npz",
            "sample-index.csv",
            data.MANIFEST,
            data.STATE,
        ):
            code, body, headers = _call(server, "/downloads/development/" + relative)
            assert code == 200 and body == (dataset / relative).read_bytes()
            assert headers["Content-Disposition"].startswith("attachment;")


@pytest.mark.parametrize(
    "path",
    [
        "/downloads/development/../browser.yaml",
        "/downloads/development/%2e%2e/browser.yaml",
        "/downloads/development/%252e%252e/browser.yaml",
        "/downloads/development/a%5cb",
        "/downloads/development/not-registered.json",
        "/api/meta?directory=x",
        "/api/datasets/unknown",
        "/api/datasets/development/profiles/sampling-4096/samples/-1",
    ],
)
def test_unknown_paths_and_arbitrary_inputs_are_rejected(tmp_path, monkeypatch, path):
    browser, _, _ = _browser(tmp_path, monkeypatch)
    with _server(browser) as server:
        assert _call(server, path)[0] == 404


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_all_write_methods_are_disabled(tmp_path, monkeypatch, method):
    browser, _, dataset = _browser(tmp_path, monkeypatch)
    before = {p: p.read_bytes() for p in dataset.rglob("*") if p.is_file()}
    with _server(browser) as server:
        assert _call(server, "/api/meta", method=method)[0] == 405
    assert before == {p: p.read_bytes() for p in dataset.rglob("*") if p.is_file()}


@pytest.mark.parametrize(
    "headers",
    [
        {"Host": "attacker.example"},
        {"Origin": "https://attacker.example"},
        {"Sec-Fetch-Site": "cross-site"},
    ],
)
def test_cross_origin_reads_are_blocked(tmp_path, monkeypatch, headers):
    browser, _, _ = _browser(tmp_path, monkeypatch)
    with _server(browser) as server:
        assert _call(server, "/api/meta", headers=headers)[0] == 403


@pytest.mark.parametrize("changed", ["source", "dataset", "config"])
def test_drift_blocks_cached_api_and_download(tmp_path, monkeypatch, changed):
    browser, source, dataset = _browser(tmp_path, monkeypatch)
    target = {
        "source": source / data.durable.SPEC_NAME,
        "dataset": dataset / "sample-index.csv",
        "config": browser.config_path,
    }[changed]
    target.write_bytes(target.read_bytes() + b"\n")
    with _server(browser) as server:
        assert _call(server, "/api/datasets/development")[0] == 409
        assert _call(server, "/downloads/development/sample-index.csv")[0] == 409


def test_registry_is_loopback_only_unique_and_nonoverlapping(tmp_path, monkeypatch):
    browser, _, _ = _browser(tmp_path, monkeypatch)
    raw = yaml.safe_load(browser.config_path.read_text("utf-8"))
    for update in (
        dict(host="0.0.0.0"),
        dict(datasets=raw["datasets"] * 2),
        dict(datasets=[dict(alias="../unsafe", directory="dataset")]),
        dict(
            datasets=[
                dict(alias="a", directory="dataset"),
                dict(alias="b", directory="dataset/domains"),
            ]
        ),
    ):
        browser.config_path.write_text(yaml.safe_dump(dict(raw, **update)), encoding="utf-8")
        with pytest.raises(ValueError):
            web.InstrumentDatasetBrowser(browser.config_path)


def test_cli_dispatches_read_only_server(tmp_path, monkeypatch):
    browser, _, _ = _browser(tmp_path, monkeypatch)
    calls = []
    monkeypatch.setattr(web, "serve_instrument_dataset_browser", lambda path: calls.append(path))
    result = CliRunner().invoke(
        cli, ["simulate", "serve-m1-instrument-dataset", str(browser.config_path)]
    )
    assert result.exit_code == 0, result.output
    assert calls == [browser.config_path]

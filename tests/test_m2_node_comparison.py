"""Saved-score completeness, presentation and layered HTTP rejection tests."""

import csv
from itertools import product
from types import SimpleNamespace

import pytest

from arspectwin.learn.m1_frozen_predictor import pin
from arspectwin.platform.m2_saved_mixing import POLICIES
from arspectwin.platform.m2_saved_node_comparison import (
    CANDIDATES,
    DOMAINS,
    EXPORTS,
    MODES,
    SavedNodeComparison,
)


def write_scores(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


@pytest.fixture
def parent(tmp_path):
    rows = []
    for policy, domain, mode in product(POLICIES, DOMAINS, MODES):
        target = 2.24 if mode == "fixed" else 2.76
        ordered = sorted(CANDIDATES, key=lambda te: (te - target) ** 2)
        for te in CANDIDATES:
            rows.append(
                dict(
                    onset_policy=policy,
                    domain=domain,
                    mode=mode,
                    temperature_eV=te,
                    candidate_id=f"{policy}-{te}",
                    brightness_scale=1 if mode == "fixed" else 2,
                    raw_sse=(te - target) ** 2 + 0.01,
                    relative_l2=abs(te - target),
                    rank=ordered.index(te) + 1,
                )
            )
    for name in EXPORTS:
        (tmp_path / name).write_bytes(b"synthetic export fixture")
    write_scores(tmp_path / "holdout-scores.csv", rows)
    node = SimpleNamespace(
        sources=[pin(tmp_path / name) for name in EXPORTS],
        artifacts={"neighbors--manifest.json": tmp_path / "manifest.json"},
    )
    return node, rows, tmp_path


def test_exact_groups_deltas_and_copy_isolation(parent):
    node, _, _ = parent
    app = SavedNodeComparison(node)
    for policy in POLICIES:
        view = app.view(policy)
        assert view["query_temperature_eV"] == 2.5 and len(view["groups"]) == 4
        for group in view["groups"]:
            best = group["rows"][0]
            assert best["temperature_eV"] == (2.25 if group["mode"] == "fixed" else 2.75)
            assert best["delta_sse"] == 0
            for row in group["rows"]:
                assert row["delta_sse"] == row["raw_sse"] - best["raw_sse"]
        view["groups"].clear()
        assert len(app.view(policy)["groups"]) == 4
    with pytest.raises(KeyError):
        app.view("unknown")
    with pytest.raises(ValueError):
        app.artifact("../holdout-scores.csv")


@pytest.mark.parametrize(
    "change", ["missing", "duplicate", "query", "nan", "rank", "negative", "scale"]
)
def test_incomplete_or_invalid_scores_rejected(parent, change):
    node, rows, directory = parent
    if change == "missing":
        rows.pop()
    elif change == "duplicate":
        rows.append(dict(rows[0]))
    else:
        field, value = {
            "query": ("temperature_eV", 2.5),
            "nan": ("raw_sse", "nan"),
            "rank": ("rank", 7),
            "negative": ("raw_sse", -1),
            "scale": ("brightness_scale", 2),
        }[change]
        rows[0][field] = value
    write_scores(directory / "holdout-scores.csv", rows)
    node.sources = [pin(directory / name) for name in EXPORTS]
    with pytest.raises(ValueError):
        SavedNodeComparison(node)


@pytest.mark.parametrize("policy,lang", product(POLICIES, ("zh", "en")))
def test_bilingual_tables_use_saved_values(parent, policy, lang):
    from arspectwin.platform.m2_node_comparison_assets import render

    app = SavedNodeComparison(parent[0])
    page = render(app.view(policy), lang)
    assert 'id="holdout"' in page and page.count('<th scope="col">ΔSSE</th>') == 4
    assert "2.25" in page and "2.75" in page and "0.02" in page
    assert all(name in page for name in EXPORTS)
    assert page.count('scope="col"') == 29


@pytest.mark.parametrize("name", EXPORTS)
def test_changed_registered_output_rejected(parent, name):
    app = SavedNodeComparison(parent[0])
    (parent[2] / name).write_bytes(b"changed")
    with pytest.raises(ValueError):
        app.view("zero_onset")


def test_layered_actual_http(parent, monkeypatch):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread
    from urllib.error import HTTPError
    from urllib.request import Request, urlopen

    from arspectwin.platform.m2_node_comparison_runtime import comparison_handler
    from arspectwin.platform.m2_node_runtime import node_handler
    from arspectwin.platform.m2_platform import m2_handler

    app = SavedNodeComparison(parent[0])
    runtime = SimpleNamespace(sources=app.sources, servers={})

    class Base(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            self.m2_reply(200, b"<main><nav></nav><details>legacy</details></main>", "text/html")

        def do_POST(self):
            self.send_error(404)

        def do_PUT(self):
            self.send_error(418)

    class Nodes:
        def view(self, te, policy):
            return {}

        def metadata(self):
            return {}

    # Node HTML composition is separately exercised with real spectra in the integration receipt.
    from arspectwin.platform import m2_node_runtime

    monkeypatch.setattr(
        m2_node_runtime.assets,
        "render",
        lambda *args: "<main><nav></nav><details>legacy</details></main>",
    )
    handler = m2_handler(Base, SimpleNamespace(busy=False), runtime)
    handler = comparison_handler(node_handler(handler, Nodes(), runtime), app, runtime)
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    runtime.servers["hub"] = server
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        for policy, lang in product(POLICIES, ("zh", "en")):
            with urlopen(f"{base}/nodes/2.5/{policy}/index.{lang}.html", timeout=20) as r:
                body = r.read()
                assert b'id="holdout"' in body and b'href="#holdout"' in body
        for name, path in app.artifacts.items():
            with urlopen(base + "/node-comparison/download/" + name, timeout=20) as r:
                assert r.read() == path.read_bytes()
        for path, method, headers, code in (
            ("/node-comparison/other", "GET", {}, 404),
            ("/node-comparison/download/..%2Fsecret", "GET", {}, 409),
            (
                "/node-comparison/download/holdout.npz",
                "GET",
                {"Origin": "https://bad.example"},
                403,
            ),
            *(
                ("/node-comparison/download/holdout.npz", m, {}, 405)
                for m in ("POST", "PUT", "PATCH", "DELETE")
            ),
            ("/old", "PUT", {}, 418),
        ):
            with pytest.raises(HTTPError) as error:
                urlopen(Request(base + path, method=method, headers=headers), timeout=20)
            assert error.value.code == code
        (parent[2] / "holdout-scores.csv").write_bytes(b"drift")
        with pytest.raises(HTTPError) as error:
            urlopen(base + "/nodes/2.5/zero_onset/index.zh.html", timeout=20)
        assert error.value.code == 409
    finally:
        server.shutdown()
        server.server_close()
        thread.join()

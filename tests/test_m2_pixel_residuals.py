"""Signed residual arithmetic, dark handling and invalid-input rejection."""

import numpy as np
import pytest

from arspectwin.platform.m2_saved_pixel_residuals import signed_residual


def test_saved_scale_does_not_scale_dark_and_sign_is_candidate_minus_query():
    q, c = np.array([11.0, 21.0, 31.0]), np.array([6.0, 12.0, 14.0])
    actual = signed_residual(q, c, 2.0, 1.0)
    np.testing.assert_array_equal(actual, [0.0, 2.0, -4.0])
    assert float(actual @ actual) == 20.0
    np.testing.assert_array_equal(q, [11.0, 21.0, 31.0])
    np.testing.assert_array_equal(c, [6.0, 12.0, 14.0])


def test_fixed_and_zero_scales_keep_absolute_signed_units():
    np.testing.assert_array_equal(signed_residual([3.0, 8.0], [5.0, 4.0], 1.0, 1.0), [2.0, -4.0])
    np.testing.assert_array_equal(signed_residual([3.0, 8.0], [5.0, 4.0], 0.0, 1.0), [-2.0, -7.0])


@pytest.mark.parametrize(
    "q,c,a,d",
    [
        ([], [], 1, 0),
        ([1], [1, 2], 1, 0),
        ([[1]], [[1]], 1, 0),
        ([float("nan")], [1], 1, 0),
        ([1], [float("inf")], 1, 0),
        ([1], [1], -1, 0),
        ([1], [1], 1, -1),
        ([1], [1], float("inf"), 0),
        ([1], [1], 1, float("nan")),
        ([0.5], [2], 1, 1),
        ([2], [0.5], 1, 1),
        ([1], [1e308], 1e308, 0),
    ],
)
def test_invalid_or_overflow_signals_rejected(q, c, a, d):
    with pytest.raises(ValueError):
        signed_residual(q, c, a, d)


@pytest.fixture
def saved(tmp_path):
    import csv
    from types import SimpleNamespace

    from arspectwin.learn.m1_frozen_predictor import pin
    from arspectwin.platform.m2_saved_mixing import POLICIES
    from arspectwin.platform.m2_saved_node_comparison import CANDIDATES, EXPORTS
    from arspectwin.platform.m2_saved_pixel_residuals import SavedPixelResiduals

    dark = 0.02
    query = np.array([[2.0, 4.0, 8.0, 3.0], [3.0, 6.0, 12.0, 4.0]]) + dark
    counts = np.array(
        [
            [((q - dark) * te / 2.5 + [0.1, 0.0, 0.2, 0.0] + dark) for te in CANDIDATES]
            for q in query
        ]
    )
    ids = np.array([[f"{p}-{te}" for te in CANDIDATES] for p in POLICIES])
    rows = []
    views = {}
    for pi, policy in enumerate(POLICIES):
        for te in (2.25, 2.5, 2.75):
            values = query[pi] if te == 2.5 else counts[pi, CANDIDATES.index(te)]
            views[str(te), policy] = dict(
                counts=values.tolist(), wavelength_nm=[650.0, 750.0, 810.0, 1100.0]
            )
        for domain in ("line_radiance", "pixel_counts"):
            for mode in ("fixed", "profiled"):
                group = []
                for ti, te in enumerate(CANDIDATES):
                    a = 1.0 if mode == "fixed" else 2.5 / te
                    residual = a * (counts[pi, ti] - dark) - (query[pi] - dark)
                    group.append(
                        dict(
                            onset_policy=policy,
                            domain=domain,
                            mode=mode,
                            temperature_eV=te,
                            candidate_id=ids[pi, ti],
                            brightness_scale=a,
                            raw_sse=float(np.sum(residual**2)),
                            relative_l2=float(
                                np.linalg.norm(residual) / np.linalg.norm(query[pi] - dark)
                            ),
                        )
                    )
                for rank, row in enumerate(sorted(group, key=lambda r: r["raw_sse"]), 1):
                    rows.append(dict(row, rank=rank))
    with (tmp_path / "holdout-scores.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    np.savez_compressed(
        tmp_path / "holdout.npz",
        allow_pickle=False,
        temperature_eV=np.array(CANDIDATES),
        query_expected_counts=query,
        candidate_expected_counts=counts,
        candidate_ids=ids,
        known_dark_counts=dark,
    )
    for name in ("local-holdout.png", "local-holdout.svg"):
        (tmp_path / name).write_bytes(b"synthetic plot")
    nodes = SimpleNamespace(
        sources=[pin(tmp_path / name) for name in EXPORTS],
        views=views,
        artifacts={"neighbors--manifest.json": tmp_path / "manifest.json"},
    )
    return SavedPixelResiduals(nodes), nodes, tmp_path


def test_eight_saved_cases_sse_copy_isolation_and_shared_limits(saved):
    app, _, _ = saved
    limits = None
    for policy in app.views:
        view = app.view(policy)
        residuals = view["pixel_residuals"]
        assert len(residuals["cases"]) == 4
        assert all(c["sse_difference"] == 0 for c in residuals["cases"])
        if limits is not None:
            assert limits == residuals["symmetric_limits_counts"]
        limits = residuals["symmetric_limits_counts"]
        residuals["cases"][0]["residual"].clear()
        assert len(app.view(policy)["pixel_residuals"]["cases"][0]["residual"]) == 4


@pytest.mark.parametrize("change", ["query", "id", "candidate"])
def test_wrong_query_or_candidate_identity_rejected(saved, change):
    from arspectwin.learn.m1_frozen_predictor import pin
    from arspectwin.platform.m2_saved_pixel_residuals import SavedPixelResiduals

    _, nodes, directory = saved
    path = directory / "holdout.npz"
    with np.load(path, allow_pickle=False) as z:
        arrays = {k: z[k] for k in z.files}
    if change == "query":
        arrays["query_expected_counts"][0, 0] += 1
    elif change == "id":
        arrays["candidate_ids"][0, 2] = "wrong"
    else:
        arrays["candidate_expected_counts"][0, 2, 0] += 1
    np.savez_compressed(path, allow_pickle=False, **arrays)
    nodes.sources = [pin(directory / p.name) for p in directory.iterdir()]
    with pytest.raises(ValueError, match="match"):
        SavedPixelResiduals(nodes)


@pytest.mark.parametrize("lang", ["zh", "en"])
def test_full_and_zoom_svg_preserve_signed_axes_and_colors(saved, lang):
    from arspectwin.platform.m2_pixel_residual_assets import render

    page = render(saved[0].view("zero_onset"), lang)
    assert page.count("<svg ") == 4 and page.count("<polyline ") == 8
    assert 'id="pixel-residuals"' in page and "counts/pixel" in page
    assert "#24557a" in page and "#b85c28" in page
    assert "650–1100 nm" in page and "745–825 nm" in page
    assert "Saved SSE / counts²" in page and "Reconstructed SSE / counts²" in page


def test_actual_http_composes_existing_sections_and_rejects_source_drift(saved):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread
    from types import SimpleNamespace
    from urllib.error import HTTPError
    from urllib.request import urlopen

    from arspectwin.platform.m2_node_comparison_runtime import comparison_handler
    from arspectwin.platform.m2_pixel_residual_runtime import residual_handler
    from arspectwin.platform.m2_platform import m2_handler

    app, _, directory = saved
    runtime = SimpleNamespace(sources=app.sources, servers={})

    class Base(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.m2_allowed():
                try:
                    app.check()
                    self.m2_reply(
                        200, b"<main><nav></nav><details>old</details></main>", "text/html"
                    )
                except ValueError:
                    self.m2_reply(409, b"drift", "text/plain")

    handler = m2_handler(Base, SimpleNamespace(busy=False), runtime)
    handler = residual_handler(comparison_handler(handler, app, runtime), app, runtime)
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    runtime.servers["hub"] = server
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_port}/nodes/2.5/zero_onset/index.zh.html"
    try:
        with urlopen(url, timeout=20) as response:
            body = response.read()
            assert body.count(b'id="pixel-residuals"') == 1 and body.count(b'id="holdout"') == 1
            assert b'href="#pixel-residuals"' in body
        (directory / "holdout.npz").write_bytes(b"changed")
        with pytest.raises(HTTPError) as error:
            urlopen(url, timeout=20)
        assert error.value.code == 409
    finally:
        server.shutdown()
        server.server_close()
        thread.join()

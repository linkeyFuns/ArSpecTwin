"""Task-page contracts; fixture counts/runner are software tests, not physics."""

import json
from contextlib import contextmanager
from threading import Event, Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest
from test_m1_scenario_pipeline import fixture as pipeline_fixture

from arspectwin.learn.m1_frozen_predictor import canonical, digest, pin, read_json
from arspectwin.platform import m1_scenario_browser as browser
from arspectwin.simulate import m1_scenario_pipeline as pipeline


@pytest.fixture
def ready(tmp_path, monkeypatch):
    recipe, _, _ = pipeline_fixture(tmp_path, monkeypatch)
    config = tmp_path / "page.json"
    config.write_bytes(
        canonical(
            dict(
                schema_version="1.0.0",
                browser_id="software-page",
                recipes=[
                    dict(
                        recipe_key="recipe-one",
                        config_path=str(recipe),
                        config_sha256=pin(recipe)["sha256"],
                    )
                ],
                archives=[],
            )
        )
    )
    app = browser.ScenarioBrowser(config)
    app.reserve(tmp_path / "session")
    yield app, recipe
    app.close()


def prepare(app, key="prepare-one"):
    return app.prepare(browser.PrepareRequest(request_key=key, recipe_key="recipe-one"))


def fake_run(path):
    # No scientific kernel: only the coordinator's lifecycle/inventory contract.
    root = path
    (root / pipeline.CLAIM).write_text("software runner claim", encoding="utf-8")
    state = read_json(root / pipeline.STATE)
    state.update(status="completed", phase="terminal")
    pipeline.checkpoint(root, state)
    return root


def test_start_preview_refresh_and_prepare_are_science_free(ready, monkeypatch):
    app, _ = ready
    monkeypatch.setattr(pipeline, "run_pipeline", lambda *a: pytest.fail("implicit execution"))
    monkeypatch.setattr(pipeline.np, "load", lambda *a, **k: pytest.fail("metadata decoded NPZ"))
    view = app.catalog()
    assert view["tasks"] == [] and not view["busy"]
    assert view["recipes"][0]["preview"]["budget"]["optimizer_attempts_upper_bound"] == 36
    record = prepare(app)
    state = pipeline.inspect_pipeline(app.tasks[record["task_key"]]["directory"])
    assert state["budget"] == view["recipes"][0]["preview"]["budget"]
    assert all(state[k] == 0 for k in pipeline.COUNTERS)
    assert app.catalog()["tasks"][0]["can_run"]
    assert not app.futures


def test_prepare_idempotency_payload_and_unknown_recipe(ready):
    app, _ = ready
    first = prepare(app)
    assert prepare(app)["task_key"] == first["task_key"]
    with pytest.raises(ValueError):
        app.prepare(browser.PrepareRequest(request_key="prepare-one", recipe_key="unknown"))
    with pytest.raises(ValueError):
        app.prepare(browser.PrepareRequest(request_key="unknown-one", recipe_key="../recipe-one"))
    assert len(app.tasks) == 1


def test_explicit_run_once_with_no_auto_retry(ready, monkeypatch):
    app, _ = ready
    key = prepare(app)["task_key"]
    calls = []

    def run(path):
        calls.append(path)
        return fake_run(path)

    monkeypatch.setattr(pipeline, "run_pipeline", run)
    request = browser.RunRequest(request_key="run-one", task_key=key)
    app.submit(request)
    app.futures[key].result(timeout=10)
    assert app.submit(request)["task_key"] == key
    assert len(calls) == 1
    assert app.catalog()["tasks"][0]["status"] == "completed"
    with pytest.raises(ValueError):
        app.submit(browser.RunRequest(request_key="run-two", task_key=key))
    with pytest.raises(ValueError):
        app.submit(browser.RunRequest(request_key="run-one", task_key="unknown"))


def test_live_owner_status_avoids_transient_inventory_check_and_busy_rejects(ready, monkeypatch):
    app, _ = ready
    key = prepare(app)["task_key"]
    second = prepare(app, "prepare-two")["task_key"]
    entered, release = Event(), Event()

    def run(path):
        (path / pipeline.CLAIM).write_text("software starting", encoding="utf-8")
        entered.set()
        assert release.wait(10)
        state = read_json(path / pipeline.STATE)
        state.update(status="completed", phase="terminal")
        pipeline.checkpoint(path, state)
        return path

    monkeypatch.setattr(pipeline, "run_pipeline", run)
    app.submit(browser.RunRequest(request_key="run-one", task_key=key))
    assert entered.wait(5)
    try:
        rows = app.catalog()["tasks"]
        assert rows[0]["status"] == "running" and rows[0]["checkpoint_status"] == "prepared"
        assert not any(r["can_run"] for r in rows)
        with pytest.raises(ValueError):
            app.submit(browser.RunRequest(request_key="run-two", task_key=second))
    finally:
        release.set()
    app.futures[key].result(timeout=10)


def test_failed_worker_retained_without_retry(ready, monkeypatch):
    app, _ = ready
    key = prepare(app)["task_key"]

    def fail(path):
        raise RuntimeError("software interrupted before scientific runner")

    monkeypatch.setattr(pipeline, "run_pipeline", fail)
    app.submit(browser.RunRequest(request_key="run-one", task_key=key))
    app.futures[key].result(timeout=10)
    row = app.catalog()["tasks"][0]
    assert row["status"] == "execution_failed" and not row["can_run"]
    assert "interrupted" in row["error"]["message"]
    assert (app.output / "records" / f"{key}.json").is_file()


def test_source_drift_rejects_prepare_without_new_task(ready):
    app, recipe = ready
    recipe.write_text("software drift", encoding="utf-8")
    with pytest.raises(ValueError):
        app.catalog()
    with pytest.raises(ValueError):
        prepare(app)
    assert not app.tasks


def test_prepared_inventory_drift_is_visible_not_runnable(ready):
    app, _ = ready
    key = prepare(app)["task_key"]
    (app.tasks[key]["directory"] / "unexpected.txt").write_text("software drift", encoding="utf-8")
    row = app.catalog()["tasks"][0]
    assert row["status"] == "failed_integrity" and not row["can_run"]
    assert "source_config" not in row and "outcome_summary" not in row
    with pytest.raises(ValueError):
        app.submit(browser.RunRequest(request_key="run-one", task_key=key))


def test_prepared_source_parameters_without_saved_outcomes_or_array_loading(ready, monkeypatch):
    app, recipe = ready
    monkeypatch.setattr(pipeline.np, "load", lambda *a, **k: pytest.fail("decoded arrays"))
    monkeypatch.setattr(pipeline, "run_pipeline", lambda *a: pytest.fail("executed science"))
    row = prepare(app)
    config = read_json(recipe)
    assert row["source_config"]["source_state"] == config["source_state"]
    assert row["source_config"]["velocity_sigmas_m_s"] == [8500, 10500]
    assert row["outcome_summary"] is None
    assert all(count == 0 for count in row["counters"].values())


def test_terminal_metadata_retains_blocks_and_CPU_denominators(ready, monkeypatch):
    app, _ = ready
    key = prepare(app)["task_key"]
    root = app.tasks[key]["directory"]
    spec = read_json(root / pipeline.INPUTS)
    # Metadata fixture only: no generation, sampling, fits or saved-array decoding.
    fake_run(root)
    for i, observation in enumerate(spec["observations"]):
        observation["status"] = "ready" if i < 4 else "source_blocked"
    selected = [s for s in spec["slots"] if s["endpoint_CPU_selected"]]
    for i, slot in enumerate(selected):
        slot["endpoint_CPU_status"] = "within_tolerance" if i < 3 else "CPU_outside_tolerance"
    spec["plans"][0].update(status="ready", plan=dict(selected_exposure_s=0.4))
    spec["plans"][-1].update(status="infeasible_interval", plan=None)
    (root / pipeline.RESULT).write_bytes(canonical(spec))
    state = read_json(root / pipeline.STATE)
    state.update(status="completed_with_retained_blocks_or_limits", optimization_forward_calls=12)
    pipeline.checkpoint(root, state)
    monkeypatch.setattr(pipeline.np, "load", lambda *a, **k: pytest.fail("decoded arrays"))
    monkeypatch.setattr(pipeline, "run_pipeline", lambda *a: pytest.fail("executed science"))
    row = app._record(key, root, archive=True)
    assert row["archive"] and not row["can_run"]
    outcome = row["outcome_summary"]
    assert outcome["declared_observations"] == 6 and outcome["ready_observations"] == 4
    assert outcome["declared_branches"] == 12
    assert outcome["selected_CPU_passes"] == 3 and outcome["selected_CPU_endpoints"] == 4
    assert outcome["exposure_plans"][-1]["status"] == "infeasible_interval"
    assert outcome["exposure_plans"][-1]["selected_exposure_s"] is None
    assert row["counters"]["optimization_forward_calls"] == 12
    assert row["budget"]["optimization_forward_calls_upper_bound"] == 14400


def test_session_does_not_overwrite_or_overlap_recipe(ready):
    app, recipe = ready
    with pytest.raises(ValueError):
        app.reserve(app.output)
    with pytest.raises(ValueError):
        app.reserve(recipe.parent)


def test_preparation_failure_and_duplicate_preserve_record(ready, monkeypatch):
    app, _ = ready

    def fail(*args):
        raise ValueError("software preparation failure")

    monkeypatch.setattr(pipeline, "prepare_pipeline", fail)
    row = prepare(app)
    assert row["status"] == "preparation_failed" and not row["can_run"]
    assert prepare(app)["task_key"] == row["task_key"]
    assert len(app.tasks) == 1


def test_preview_rejects_ceiling_without_output(ready):
    _, recipe = ready
    cfg = read_json(recipe)
    cfg["maximum_optimizer_attempts"] = 1
    recipe.write_bytes(canonical(cfg))
    with pytest.raises(ValueError, match="ceiling"):
        browser.preview_recipe(recipe)


def test_archived_html_original_bytes_downloads_and_pin_drift(ready, tmp_path):
    app, recipe = ready
    key = prepare(app)["task_key"]
    root = app.tasks[key]["directory"]
    fake_run(root)
    review = root / "review"
    review.mkdir()
    html = b"<!doctype html><title>software-only saved report</title>"
    (review / "index.en.html").write_bytes(html)
    pipeline.checkpoint(root, read_json(root / pipeline.STATE))
    cfg = dict(
        schema_version="1.0.0",
        browser_id="archive-fixture",
        recipes=[
            dict(
                recipe_key="recipe-one",
                config_path=str(recipe),
                config_sha256=pin(recipe)["sha256"],
            )
        ],
        archives=[
            dict(
                archive_key="saved-one",
                directory=str(root),
                inputs_sha256=pin(root / pipeline.INPUTS)["sha256"],
                state_sha256=pin(root / pipeline.STATE)["sha256"],
            )
        ],
    )
    path = tmp_path / "archive-page.json"
    path.write_bytes(canonical(cfg))
    saved = browser.ScenarioBrowser(path)
    try:
        row = saved.catalog()["archives"][0]
        assert not row["can_run"] and row["archive"]
        assert pipeline.STATE in row["reports"]
        assert saved.artifact("saved-one", "review/index.en.html") == html
        with pytest.raises(ValueError):
            saved.artifact("saved-one", "../AGENTS.md")
        with pytest.raises(ValueError):
            saved.submit(browser.RunRequest(request_key="bad-run", task_key="saved-one"))
        (review / "index.en.html").write_bytes(b"software drift")
        with pytest.raises(ValueError):
            saved.artifact("saved-one", "review/index.en.html")
    finally:
        saved.close()


@contextmanager
def serving(app):
    server = browser.create_server(app)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)


def fetch(origin, path, body=None, headers=None):
    request = Request(origin + path, data=body, headers=headers or {})
    try:
        with urlopen(request, timeout=15) as response:
            return response.status, response.read()
    except HTTPError as error:
        return error.code, error.read()


def test_http_explicit_prepare_token_and_get_never_runs(ready, monkeypatch):
    app, _ = ready
    monkeypatch.setattr(pipeline, "run_pipeline", lambda *a: pytest.fail("HTTP GET executed"))
    with serving(app) as origin:
        code, raw = fetch(origin, "/api/catalog")
        assert code == 200
        token = json.loads(raw)["capability"]
        assert fetch(origin, "/index.en.html")[0] == 200
        assert fetch(origin, "/api/run")[0] == 404
        body = canonical(dict(request_key="http-prepare", recipe_key="recipe-one"))
        assert fetch(origin, "/api/prepare", body)[0] == 403
        headers = {"Origin": origin, "Content-Type": "application/json", "X-ArSpec-Scenario": token}
        assert fetch(origin, "/api/prepare", body, headers)[0] == 201
        assert len(app.tasks) == 1 and not app.futures
        assert (
            fetch(origin, "/api/prepare", body, headers | {"Origin": "https://invalid.test"})[0]
            == 403
        )
        assert fetch(origin, "/api/catalog", headers={"Host": "invalid.test"})[0] == 403
        assert fetch(origin, "/reports/unknown/../../AGENTS.md")[0] == 409


def test_http_run_stub_idempotent_and_bad_json_rejected(ready, monkeypatch):
    app, _ = ready
    key = prepare(app)["task_key"]
    monkeypatch.setattr(pipeline, "run_pipeline", fake_run)
    with serving(app) as origin:
        token = json.loads(fetch(origin, "/api/catalog")[1])["capability"]
        headers = {"Origin": origin, "Content-Type": "application/json", "X-ArSpec-Scenario": token}
        body = canonical(dict(request_key="http-run", task_key=key))
        assert fetch(origin, "/api/run", body, headers)[0] == 202
        app.futures[key].result(timeout=10)
        assert fetch(origin, "/api/run", body, headers)[0] == 202
        assert fetch(origin, "/api/run", b"[]", headers)[0] == 409
        assert fetch(origin, "/api/run", b"x" * 2049, headers)[0] == 409
        assert fetch(origin, "/api/run", body, headers | {"Content-Type": "text/plain"})[0] == 409


def saved_comparison_fixture(ready, tmp_path):
    """Sealed metadata/byte fixture only; no scientific report generation."""
    app, recipe = ready
    key = prepare(app)["task_key"]
    child = app.tasks[key]["directory"]
    fake_run(child)
    review = child / "review"
    review.mkdir()
    (review / "index.en.html").write_bytes(b"software child report")
    pipeline.checkpoint(child, read_json(child / pipeline.STATE))
    root = tmp_path / "comparison"
    root.mkdir()
    summary = dict(
        batch_directory=str(app.output),
        batch_summary=dict(
            batch_id="software-batch",
            status="completed",
            source_points=1,
            observation_slots=3,
            branch_slots=6,
            counters=dict(optimizer_attempts=18),
            budget={},
            children=[dict(recipe_id=key, inputs_sha256=pin(child / pipeline.INPUTS)["sha256"])],
        ),
        points=[],
        fits=[],
        pairs=[],
        temperatures=[15000],
        widths=[9000],
        reference_exposure_s=0.1,
        noisy_replicates=2,
    )
    (root / "comparison-summary.json").write_bytes(canonical(summary))
    (root / "index.en.html").write_bytes(b"software comparison report")
    (root / "reference-spectra.png").write_bytes(b"software opaque PNG bytes")
    manifest = dict(
        directory=str(root),
        status="rendered_pending_visual_review",
        source_bindings=[pin(child / pipeline.INPUTS)],
        output_hashes={p.name: pin(p)["sha256"] for p in root.iterdir()},
    )
    manifest["content_sha256"] = digest(manifest)
    (root / "batch-comparison.manifest.json").write_bytes(canonical(manifest))
    cfg = dict(
        schema_version="1.0.0",
        browser_id="software-comparison-entry",
        recipes=[
            dict(
                recipe_key="recipe-one",
                config_path=str(recipe),
                config_sha256=pin(recipe)["sha256"],
            )
        ],
        archives=[
            dict(
                archive_key="child-one",
                directory=str(child),
                inputs_sha256=pin(child / pipeline.INPUTS)["sha256"],
                state_sha256=pin(child / pipeline.STATE)["sha256"],
            )
        ],
        comparisons=[
            dict(
                comparison_key="comparison-one",
                directory=str(root),
                manifest_sha256=pin(root / "batch-comparison.manifest.json")["sha256"],
                archive_keys=["child-one"],
            )
        ],
    )
    config = tmp_path / "comparison-entry.json"
    config.write_bytes(canonical(cfg))
    return config, root, child, cfg


def test_saved_comparison_browsing_and_aliases_are_science_free(ready, tmp_path, monkeypatch):
    config, root, child, _ = saved_comparison_fixture(ready, tmp_path)
    monkeypatch.setattr(pipeline.np, "load", lambda *a, **k: pytest.fail("array decoded"))
    monkeypatch.setattr(pipeline, "run_pipeline", lambda *a: pytest.fail("science rerun"))
    from arspectwin.simulate import m1_scenario_batch_report as report

    monkeypatch.setattr(
        report, "render_batch_comparison", lambda *a: pytest.fail("report rerender")
    )
    app = browser.ScenarioBrowser(config)
    try:
        row = app.catalog()["comparisons"][0]
        assert row["metadata_only"] and not row["can_run"]
        assert row["browsing_array_decodes"] == row["browsing_scientific_calls"] == 0
        assert row["counters"]["optimizer_attempts"] == 18  # software fixture, not live counter
        assert app.saved_artifact(row["reports"]["index.en.html"]) == b"software comparison report"
        url = (
            "/saved-reports/" + child.relative_to(root.parent).as_posix() + "/review/index.en.html"
        )
        assert app.saved_artifact(url) == b"software child report"
        with pytest.raises(ValueError):
            app.submit(browser.RunRequest(request_key="no-run", task_key="comparison-one"))
        for name in ("../AGENTS.md", "%2e%2e/AGENTS.md", "unknown.json"):
            with pytest.raises(ValueError):
                app.saved_artifact("/saved-reports/comparison/" + name)
        with pytest.raises(FileExistsError):
            app.reserve(root)
        with pytest.raises(ValueError):
            app.reserve(root / "new-session")
        assert not app.tasks and not app.futures
    finally:
        app.close()


@pytest.mark.parametrize("drift", ["output", "extra", "source"])
def test_saved_comparison_drift_fails_closed(ready, tmp_path, drift):
    config, root, child, _ = saved_comparison_fixture(ready, tmp_path)
    app = browser.ScenarioBrowser(config)
    try:
        path = {
            "output": root / "reference-spectra.png",
            "extra": root / "unexpected.txt",
            "source": child / pipeline.INPUTS,
        }[drift]
        path.write_bytes(b"software drift")
        with pytest.raises(ValueError):
            app.catalog()
        with pytest.raises(ValueError):
            app.saved_artifact("/saved-reports/comparison/index.en.html")
        assert not app.tasks and not app.futures
    finally:
        app.close()


@pytest.mark.parametrize("change", ["manifest", "child", "duplicate", "key_collision"])
def test_saved_comparison_registration_rejects_bad_identity(ready, tmp_path, change):
    config, _, _, cfg = saved_comparison_fixture(ready, tmp_path)
    registration = cfg["comparisons"][0]
    if change == "manifest":
        registration["manifest_sha256"] = "sha256:" + "0" * 64
    elif change == "child":
        registration["archive_keys"] = []
    elif change == "duplicate":
        registration["archive_keys"] *= 2
    else:
        registration["comparison_key"] = "child-one"
    config.write_bytes(canonical(cfg))
    with pytest.raises(ValueError):
        browser.ScenarioBrowser(config)


def test_http_saved_comparison_and_child_alias_preserve_bytes(ready, tmp_path, monkeypatch):
    config, root, child, _ = saved_comparison_fixture(ready, tmp_path)
    monkeypatch.setattr(pipeline.np, "load", lambda *a, **k: pytest.fail("GET array decoded"))
    monkeypatch.setattr(pipeline, "run_pipeline", lambda *a: pytest.fail("GET science executed"))
    app = browser.ScenarioBrowser(config)
    try:
        with serving(app) as origin:
            row = json.loads(fetch(origin, "/api/catalog")[1])["comparisons"][0]
            for name, url in row["reports"].items():
                assert fetch(origin, url) == (200, (root / name).read_bytes())
            url = (
                "/saved-reports/"
                + child.relative_to(root.parent).as_posix()
                + "/review/index.en.html"
            )
            assert fetch(origin, url) == (200, b"software child report")
            assert fetch(origin, "/saved-reports/comparison/%2e%2e/AGENTS.md")[0] == 409
            assert fetch(origin, "/saved-reports/unregistered/index.en.html")[0] == 409
            token = json.loads(fetch(origin, "/api/catalog")[1])["capability"]
            headers = {
                "Origin": origin,
                "Content-Type": "application/json",
                "X-ArSpec-Scenario": token,
            }
            assert (
                fetch(origin, "/saved-reports/comparison/index.en.html", b"{}", headers)[0] == 404
            )
            assert not app.tasks and not app.futures
    finally:
        app.close()

"""Finite delivery contracts, opaque software fixtures; no physical accuracy claims."""

from __future__ import annotations

import json
import threading
from copy import deepcopy
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import numpy as np
import pytest
import yaml
from test_m1_research_overview import fixture as old_fixture

from arspectwin.platform import m1_factorial_overview as overview
from arspectwin.platform import m1_research_overview as legacy


def summary() -> dict:
    descriptors = [
        (None, None, "unconstrained"),
        (0.02, 0.01, "low-center"),
        (0.02, 0.03, "weak-low-center"),
        (0.04, 0.01, "aligned-reference"),
        (0.04, 0.03, "weak-aligned-reference"),
        (0.06, 0.01, "high-center"),
        (0.06, 0.03, "weak-high-center"),
    ]
    cases = [
        dict(
            center=c,
            standard_deviation=s,
            scenario=name,
            reused=name != "weak-aligned-reference",
            declared_fits=48,
            finite_fits=48,
            mean_absolute_T_error_K=2.0,
            mean_signed_T_error_K=-1.0,
            status_counts={"converged": 47, "boundary_limited": 1},
        )
        for c, s, name in descriptors
    ]
    groups = [
        dict(
            **{k: case[k] for k in ("center", "standard_deviation", "scenario", "reused")},
            point_index=p,
            source_temperature_K=14500 + p * 1000,
            source_velocity_sigma_m_s=9000,
            declared_fits=8,
            status_counts={"converged": 7, "boundary_limited": 1},
            temperature_error_K=dict(finite_count=8, bias=-1.0, sample_sd=3.0, rmse=4.0),
        )
        for p in range(6)
        for case in cases
    ]
    comparisons = [
        dict(
            comparison_kind=kind,
            scenario=target,
            reference=reference,
            declared_pairs=48,
            finite_pairs=48,
            mean_T_shift_K=5.0,
            mean_absolute_T_error_change_K=1.0,
            lower_absolute_T_error=20,
            higher_absolute_T_error=27,
            tied_absolute_T_error=1,
        )
        for kind, target, reference in [
            ("precision", "weak-low-center", "low-center"),
            ("precision", "weak-aligned-reference", "aligned-reference"),
            ("precision", "weak-high-center", "high-center"),
            ("center", "low-center", "aligned-reference"),
            ("center", "high-center", "aligned-reference"),
            ("center", "weak-low-center", "weak-aligned-reference"),
            ("center", "weak-high-center", "weak-aligned-reference"),
        ]
    ]
    return dict(
        study_id=overview.FACTORIAL_SPEC["study"],
        status="completed_with_retained_blocks_or_limits",
        confidence_interval_computed=False,
        model_probability_computed=False,
        observations_reused=48,
        new_fit_slots=48,
        prior_fits_reused=288,
        new_counters={"optimizer_attempts": 144},
        new_budget={"optimizer_attempts_upper_bound": 144},
        cases=cases,
        groups=groups,
        comparisons=comparisons,
        fits=[{}] * 336,
        pairs=[{}] * 336,
        interactions=[{}] * 96,
        points=[
            dict(point_index=p, parameters_velocity_SI=[14500 + p * 1000, 1e10, 9000])
            for p in range(6)
        ],
        interaction_groups=[
            dict(
                point_index=p,
                center=c,
                declared_pairs=8,
                finite_pairs=8,
                mean_strong_center_T_shift_K=-15.0,
                mean_weak_center_T_shift_K=-10.0,
                mean_interaction_T_K=5.0,
            )
            for p in range(6)
            for c in (0.02, 0.06)
        ],
    )


def fixture(tmp_path: Path) -> tuple[Path, Path]:
    old_config, source = old_fixture(tmp_path)
    root = tmp_path / "reports" / "factorial"
    root.mkdir()
    spec = overview.FACTORIAL_SPEC
    for name in legacy.expected_names(spec):
        body = (
            legacy.canonical(summary())
            if name == spec["summary"]
            else b"original new software bytes"
        )
        (root / name).write_bytes(body)
    manifest = dict(
        directory=str(root.resolve()),
        status="rendered_pending_visual_review",
        array_decodes=0,
        scientific_calls=0,
        source_bindings=[dict(path=str(source), sha256=legacy.byte_hash(source.read_bytes()))],
        output_hashes={p.name: legacy.byte_hash(p.read_bytes()) for p in root.iterdir()},
    )
    manifest["content_sha256"] = legacy.byte_hash(legacy.canonical(manifest))
    manifest_path = root / spec["manifest"]
    manifest_path.write_bytes(legacy.canonical(manifest))
    config = tmp_path / "expanded.yaml"
    config.write_text(
        yaml.safe_dump(
            dict(
                schema_version="1.0.0",
                overview_id="expanded-fixture",
                legacy_config=str(old_config),
                legacy_config_sha256=legacy.byte_hash(old_config.read_bytes()),
                factorial=dict(
                    key="factorial",
                    family="factorial",
                    directory=str(root),
                    manifest_sha256=legacy.byte_hash(manifest_path.read_bytes()),
                ),
            )
        ),
        encoding="utf-8",
    )
    return config, source


def test_six_reports_original_bytes_and_no_array_decode(tmp_path: Path, monkeypatch) -> None:
    config, _ = fixture(tmp_path)
    originals = {p: p.read_bytes() for p in (tmp_path / "reports").rglob("*") if p.is_file()}
    monkeypatch.setattr(np, "load", lambda *a, **k: pytest.fail("array decode prohibited"))
    old_specs = deepcopy(legacy.SPECS)
    app = overview.ResearchOverview(config, workspace=tmp_path)
    catalog = app.refresh()
    assert len(catalog["reports"]) == 6 and len(app.bodies) == 93
    assert catalog["unique_source_files"] == 1
    assert (
        catalog["scientific_calls"]
        == catalog["array_decodes"]
        == catalog["report_regenerations"]
        == 0
    )
    assert old_specs == legacy.SPECS
    for report in catalog["reports"]:
        for download in report["downloads"]:
            body = app.artifact(catalog["snapshot_id"], report["key"], download["name"])
            assert legacy.byte_hash(body) == download["sha256"]
    assert originals == {p: p.read_bytes() for p in originals}


def test_saved_projection_retains_references_and_nonfinite_states() -> None:
    data = summary()
    data["groups"][0]["temperature_error_K"].update(
        finite_count=0, bias=None, sample_sd=None, rmse=None
    )
    data["groups"][0]["status_counts"] = {"source_blocked": 8}
    projected = overview.factorial_tables(data)
    sections = {s["key"]: s for s in projected["sections"]}
    assert [len(s["rows"]) for s in projected["sections"]] == [42, 3, 4, 12]
    first = dict(
        zip(
            sections["point-statistics"]["columns"],
            sections["point-statistics"]["rows"][0],
            strict=True,
        )
    )
    assert first["finite_count"] == 0 and first["sample_sd"] is None
    assert first["status_counts"] == {"source_blocked": 8}
    weak = sections["center"]["rows"][-1]
    assert weak[:2] == ["weak-high-center", "weak-aligned-reference"]
    assert projected["table"]["rows"][4][3] is False
    assert projected["cohort"]["displayed_fits"] == 336


@pytest.mark.parametrize("what", ["source", "old_output", "new_output", "extra", "config"])
def test_failed_refresh_clears_entire_snapshot(tmp_path: Path, what: str) -> None:
    config, source = fixture(tmp_path)
    app = overview.ResearchOverview(config, workspace=tmp_path)
    identity = app.snapshot_id
    assert identity is not None
    target = {
        "source": source,
        "old_output": tmp_path / "reports" / "precision" / "results.en.md",
        "new_output": tmp_path / "reports" / "factorial" / "results.en.md",
        "extra": tmp_path / "reports" / "factorial" / "extra.txt",
        "config": config,
    }[what]
    target.write_bytes(b"changed software fixture")
    assert app.artifact(identity, "factorial", "results.en.md") == b"original new software bytes"
    with pytest.raises(ValueError, match="snapshot invalidated"):
        app.refresh()
    assert app.snapshot_id is None and not app.bodies
    with pytest.raises(ValueError):
        app.artifact(identity, "factorial", "results.en.md")


@pytest.mark.parametrize("what", ["duplicate_key", "escape", "legacy_hash"])
def test_invalid_registration_rejected(tmp_path: Path, what: str) -> None:
    config, _ = fixture(tmp_path)
    data = yaml.safe_load(config.read_text("utf-8"))
    if what == "duplicate_key":
        data["factorial"]["key"] = "precision"
    elif what == "escape":
        data["factorial"]["directory"] = str(tmp_path.parent)
    else:
        data["legacy_config_sha256"] = "sha256:" + "0" * 64
    config.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(ValueError):
        overview.ResearchOverview(config, workspace=tmp_path)


@pytest.mark.parametrize("what", ["grid", "reuse", "comparisons"])
def test_incomplete_saved_semantics_rejected(what: str) -> None:
    data = summary()
    if what == "grid":
        data["cases"][4]["standard_deviation"] = 0.01
    elif what == "reuse":
        data["cases"][4]["reused"] = True
    else:
        data["comparisons"][0]["comparison_kind"] = "center"
    with pytest.raises(ValueError):
        overview.factorial_tables(data)


def test_http_filtered_data_and_original_delivery(tmp_path: Path) -> None:
    config, _ = fixture(tmp_path)
    app = overview.ResearchOverview(config, workspace=tmp_path)
    server = overview.create_server(app)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    origin = f"http://127.0.0.1:{server.server_port}"
    try:
        with urlopen(origin + "/api/catalog", timeout=15) as response:
            catalog = json.load(response)
        report = catalog["reports"][-1]
        assert len(report["sections"][0]["rows"]) == 42
        download = next(d for d in report["downloads"] if d["name"] == "point-interactions.csv")
        with urlopen(origin + download["url"], timeout=15) as response:
            assert legacy.byte_hash(response.read()) == download["sha256"]
            assert response.headers["X-ArSpec-Content-SHA256"] == download["sha256"]
        for route, headers, method, expected in [
            ("/api/run", {}, "POST", 405),
            ("/api/catalog", {"Origin": "https://untrusted.test"}, "GET", 403),
            ("/saved-research/%2e%2e/foo", {}, "GET", 404),
            ("/api/catalog?point=1", {}, "GET", 404),
        ]:
            with pytest.raises(HTTPError) as error:
                urlopen(Request(origin + route, headers=headers, method=method), timeout=15)
            assert error.value.code == expected
        with urlopen(origin + "/app.js", timeout=15) as response:
            assert b"factorialSections" in response.read()
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=5)


def test_component_memoization_does_not_admit_junctions(tmp_path: Path, monkeypatch) -> None:
    folder = tmp_path / "source-folder"
    folder.mkdir()
    path = folder / "opaque.bin"
    path.write_bytes(b"opaque software source")
    assert overview.source_file(path, tmp_path.resolve(), set()) == path.resolve()
    monkeypatch.setattr(Path, "is_junction", lambda p: p == folder)
    # A fresh set is mandatory per refresh; a newly blocked ancestor is rejected.
    with pytest.raises(ValueError, match="junction"):
        overview.source_file(path, tmp_path.resolve(), set())

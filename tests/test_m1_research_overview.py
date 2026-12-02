"""Small software contracts only; synthetic fixtures are not physics evidence."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest
import yaml
from pydantic import ValidationError

from arspectwin.platform.m1_research_overview import (
    SPECS,
    OverviewConfig,
    ResearchOverview,
    byte_hash,
    canonical,
    create_server,
    expected_names,
)


def fixture(tmp_path: Path, families: tuple[str, ...] = tuple(SPECS)) -> tuple[Path, Path]:
    source = tmp_path / "source.npz"
    source.write_bytes(b"opaque software source: must not be decoded")
    registrations = []
    for family in families:
        spec = SPECS[family]
        root = tmp_path / "reports" / family
        root.mkdir(parents=True)
        summary: dict[str, Any] = dict(
            study_id=spec["study"],
            status="completed_with_retained_blocks_or_limits",
            confidence_interval_computed=False,
            model_probability_computed=False,
            counters={"optimizer_attempts": 3},
            budget={"optimizer_attempts_upper_bound": 3},
            points=[
                dict(
                    point_index=0,
                    status="accepted",
                    metrics=dict(numerical_rank=6, condition_number=100.0),
                )
            ],
            groups=[
                dict(
                    point_index=0,
                    mode="velocity",
                    source_temperature_K=14500.0,
                    source_velocity_sigma_m_s=9000.0,
                    status_counts={"boundary_limited": 1},
                    temperature_error_K={"sample_sd": 1.0},
                )
            ],
            comparisons=[
                dict(
                    scenario="low-center",
                    center=0.02,
                    declared_pairs=1,
                    finite_pairs=1,
                    mean_temperature_shift_K=-1.0,
                    mean_absolute_T_error_change_K=1.0,
                    lower_absolute_T_error=0,
                    higher_absolute_T_error=1,
                    tied_absolute_T_error=0,
                )
            ],
            case_summaries=[
                dict(
                    scenario="weak-low-center",
                    center=0.02,
                    standard_deviation=0.03,
                    reused=False,
                    declared_fits=1,
                    finite_fits=1,
                    mean_absolute_T_error_K=1.0,
                    mean_signed_T_error_K=-1.0,
                    status_counts={"boundary_limited": 1},
                )
            ],
            declared_pairs=1,
            finite_pairs=1,
            abs_error_improved_pairs=0,
            abs_error_worsened_pairs=1,
            abs_error_unchanged_pairs=0,
            mean_paired_abs_error_change_K=1.0,
            constrained_status_counts={"boundary_limited": 1},
        )
        for name in expected_names(spec):
            (root / name).write_bytes(
                canonical(summary)
                if name == spec["summary"]
                else f"original software bytes {family}/{name}".encode()
            )
        manifest = dict(
            directory=str(root.resolve()),
            status="rendered_pending_visual_review",
            array_decodes=0,
            **{spec["science_key"]: 0},
            source_bindings=[dict(path=str(source), sha256=byte_hash(source.read_bytes()))],
            output_hashes={p.name: byte_hash(p.read_bytes()) for p in root.iterdir()},
        )
        manifest["content_sha256"] = byte_hash(canonical(manifest))
        path = root / spec["manifest"]
        path.write_bytes(canonical(manifest))
        registrations.append(
            dict(
                key=family,
                family=family,
                directory=str(root),
                manifest_sha256=byte_hash(path.read_bytes()),
            )
        )
    config = tmp_path / "catalog.yaml"
    config.write_text(
        yaml.safe_dump(
            dict(schema_version="1.0.0", overview_id="software-fixture", reports=registrations)
        ),
        encoding="utf-8",
    )
    return config, source


def test_five_schema_snapshots_are_original_bytes_and_no_science_imports(tmp_path: Path) -> None:
    config, _ = fixture(tmp_path)
    app = ResearchOverview(config, workspace=tmp_path)
    catalog = app.refresh()
    assert len(catalog["reports"]) == 5
    assert len(app.bodies) == 75
    assert catalog["unique_source_files"] == 1
    assert catalog["scientific_calls"] == catalog["array_decodes"] == 0
    for r in catalog["reports"]:
        assert r["creation_status"] == "rendered_pending_visual_review"
        for d in r["downloads"]:
            body = app.artifact(catalog["snapshot_id"], r["key"], d["name"])
            assert body == (tmp_path / "reports" / r["family"] / d["name"]).read_bytes()
            assert byte_hash(body) == d["sha256"]
    source = Path(__import__(ResearchOverview.__module__, fromlist=["__file__"]).__file__)
    code = source.read_text(encoding="utf-8")
    assert "import numpy" not in code and "arspectwin.infer" not in code
    assert "arspectwin.simulate" not in code and "import matplotlib" not in code


@pytest.mark.parametrize("what", ["source", "output", "manifest", "extra", "config"])
def test_failed_refresh_invalidates_all_old_links(tmp_path: Path, what: str) -> None:
    config, source = fixture(tmp_path, ("precision",))
    app = ResearchOverview(config, workspace=tmp_path)
    snapshot = app.snapshot_id
    assert snapshot is not None
    root = tmp_path / "reports" / "precision"
    target = {
        "source": source,
        "output": root / "results.zh.md",
        "manifest": root / SPECS["precision"]["manifest"],
        "extra": root / "unknown.txt",
        "config": config,
    }[what]
    target.write_bytes(b"changed software fixture")
    # Snapshot bytes are explicit and unchanged until a user requests refresh.
    assert app.artifact(snapshot, "precision", "results.en.md").startswith(b"original")
    with pytest.raises(ValueError, match="snapshot invalidated"):
        app.refresh()
    assert not app.bodies and app.snapshot_id is None
    with pytest.raises(ValueError):
        app.artifact(snapshot, "precision", "results.en.md")


@pytest.mark.parametrize("name", ["../source.npz", "unknown.csv", "results.zh.md/extra"])
def test_only_exact_registered_files_are_delivered(tmp_path: Path, name: str) -> None:
    config, _ = fixture(tmp_path, ("precision",))
    app = ResearchOverview(config, workspace=tmp_path)
    assert app.snapshot_id is not None
    with pytest.raises(KeyError):
        app.artifact(app.snapshot_id, "precision", name)
    with pytest.raises(ValueError):
        app.artifact("0" * 64, "precision", "results.zh.md")


@pytest.mark.parametrize("field", ["key", "family", "directory"])
def test_duplicate_registrations_rejected(tmp_path: Path, field: str) -> None:
    config, _ = fixture(tmp_path, ("precision", "center"))
    data = yaml.safe_load(config.read_text("utf-8"))
    data["reports"][1][field] = data["reports"][0][field]
    with pytest.raises(ValidationError, match="unique"):
        OverviewConfig.model_validate(data)


def test_directory_escape_and_unknown_family_rejected(tmp_path: Path) -> None:
    config, _ = fixture(tmp_path, ("precision",))
    data = yaml.safe_load(config.read_text("utf-8"))
    data["reports"][0]["family"] = "arbitrary-directory"
    with pytest.raises(ValidationError):
        OverviewConfig.model_validate(data)
    data["reports"][0]["family"] = "precision"
    data["reports"][0]["directory"] = str(tmp_path.parent)
    config.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(ValueError):
        ResearchOverview(config, workspace=tmp_path)


def test_http_story_and_same_origin_get_only(tmp_path: Path) -> None:
    config, _ = fixture(tmp_path, ("precision",))
    app = ResearchOverview(config, workspace=tmp_path)
    server = create_server(app)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    origin = f"http://127.0.0.1:{server.server_port}"
    try:
        with urlopen(origin + "/api/catalog", timeout=15) as response:
            catalog = json.load(response)
        record = catalog["reports"][0]
        download = next(d for d in record["downloads"] if d["name"] == "results.en.md")
        with urlopen(origin + download["url"], timeout=15) as response:
            assert byte_hash(response.read()) == download["sha256"]
            assert "attachment" in response.headers["Content-Disposition"]
            assert response.headers["Cache-Control"] == "no-store"
        for route, headers, method, code in [
            ("/api/run", {}, "POST", 405),
            ("/api/catalog", {"Origin": "https://untrusted.test"}, "GET", 403),
            ("/api/catalog", {"Host": "untrusted.test"}, "GET", 403),
            ("/api/catalog", {"Sec-Fetch-Site": "cross-site"}, "GET", 403),
            ("/saved-research/%2e%2e/source.npz", {}, "GET", 404),
            ("/api/catalog?file=source.npz", {}, "GET", 404),
        ]:
            with pytest.raises(HTTPError) as error:
                urlopen(Request(origin + route, headers=headers, method=method), timeout=15)
            assert error.value.code == code
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=5)

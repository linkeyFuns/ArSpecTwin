"""Read-only D/E/F admission and line-to-upper-to-donor identity mapping."""

import csv
from pathlib import Path

import pytest

from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform import m2_saved_mechanisms as module
from arspectwin.platform.m1_native_jobs import atomic_json
from arspectwin.platform.m2_saved_inversion import Report

ROOT = Path(__file__).resolve().parents[1]


pytestmark = pytest.mark.local_reports


@pytest.fixture
def fixture(tmp_path, monkeypatch):
    source = tmp_path / "source.txt"
    source.write_text("physical source", encoding="utf-8")
    specs = {}
    names = {
        "residual": ("line-contributions.csv",),
        "upper": ("summary.csv", "targets.json"),
        "donor": ("summary.csv", "dominant-link.csv", "donor.json", "link-changes.csv"),
    }
    for key, spec in module.REPORTS.items():
        directory = tmp_path / key
        directory.mkdir()
        for name in names[key]:
            (directory / name).write_bytes((ROOT / spec.directory / name).read_bytes())
        value = dict(
            status="completed",
            error=None,
            source_bindings=[pin(source)],
            output_hashes={p.name: pin(p)["sha256"] for p in directory.iterdir()},
        )
        value["content_sha256"] = digest(value)
        atomic_json(directory / spec.manifest, value)
        specs[key] = Report(key, spec.manifest, value["content_sha256"], ())
    monkeypatch.setattr(module, "REPORTS", specs)
    return tmp_path, source


def test_three_lines_map_to_saved_cases_and_scope_donor(fixture):
    root, _ = fixture
    app = module.SavedMechanismDiagnostics(root)
    for nm in (811.5311, 751.4652, 750.3869):
        item = app.line_details(nm)
        assert len(item["residual"]) == 4 and len(item["upper"]) == 6
        assert item["donor_available"] is (nm == 811.5311)
        assert len(item["donor"]) == (6 if nm == 811.5311 else 0)
    assert app.metadata()["scientific_execution_requested"] is False
    assert app.artifact("upper--summary.csv") == root / "upper/summary.csv"


def test_unknown_line_or_file_rejected(fixture):
    root, _ = fixture
    app = module.SavedMechanismDiagnostics(root)
    with pytest.raises(KeyError):
        app.line_details(700.0)
    with pytest.raises(ValueError):
        app.artifact("../summary.csv")


@pytest.mark.parametrize("change", ["source", "output", "manifest"])
def test_changed_evidence_is_not_served(fixture, change):
    root, source = fixture
    app = module.SavedMechanismDiagnostics(root)
    path = {
        "source": source,
        "output": root / "upper/summary.csv",
        "manifest": root / "upper" / module.REPORTS["upper"].manifest,
    }[change]
    path.write_text("changed", encoding="utf-8")
    with pytest.raises(ValueError):
        app.line_details(811.5311)


def test_uncompleted_registered_parent_rejected(fixture):
    root, _ = fixture
    atomic_json(root / "donor" / module.REPORTS["donor"].manifest, dict(status="running"))
    with pytest.raises(ValueError):
        module.SavedMechanismDiagnostics(root)


@pytest.mark.parametrize("key", ["upper", "donor"])
def test_mismatched_chain_identity_rejected_even_with_consistent_file_hashes(fixture, key):
    root, _ = fixture
    name = "summary.csv" if key == "upper" else "dominant-link.csv"
    path = root / key / name
    with path.open(encoding="utf-8", newline="") as stream:
        data = list(csv.DictReader(stream))
    data[0]["upper_level_id" if key == "upper" else "to_state"] = "wrong-upper-state"
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(data[0]))
        writer.writeheader()
        writer.writerows(data)
    spec = module.REPORTS[key]
    manifest = root / key / spec.manifest
    value = read_json(manifest)
    value["output_hashes"][name] = pin(path)["sha256"]
    value["content_sha256"] = digest({k: v for k, v in value.items() if k != "content_sha256"})
    atomic_json(manifest, value)
    module.REPORTS[key] = Report(key, spec.manifest, value["content_sha256"], ())
    with pytest.raises(ValueError, match="identity mismatch"):
        module.SavedMechanismDiagnostics(root)

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from arspectwin.atomic import file_sha256
from arspectwin.learn.m1_ordered_reports_v2 import (
    create_m1_branch_replay_v2,
    create_m1_ridge_replay_v2,
    create_m1_summary_replay_v2,
    render_branch_ablation_reports_v2,
    render_ridge_reports_v2,
    render_summary_ridge_reports_v2,
    validate_m1_branch_replay_v2,
    validate_m1_ridge_replay_v2,
    validate_m1_summary_replay_v2,
)

ROOT = Path(__file__).resolve().parents[1]
SAVED_RUNS = {
    "ridge": ROOT / "reports/pre_experiment_ar_i_m1_ridge_baseline_v0.1.0",
    "summary": ROOT / "reports/pre_experiment_ar_i_m1_summary_ridge_v0.1.0",
    "branch": ROOT / "reports/pre_experiment_ar_i_m1_branch_ablation_v0.1.0",
}


pytestmark = pytest.mark.local_reports


def _payload(kind: str) -> dict[str, Any]:
    manifest_path = next(SAVED_RUNS[kind].glob("*.manifest.json"))
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def _reversed_mapping(payload: dict[str, Any], key: str) -> dict[str, Any]:
    changed = dict(payload)
    changed[key] = dict(reversed(list(payload[key].items())))
    return changed


@pytest.mark.parametrize(
    ("kind", "renderer", "ordered_key"),
    [
        ("ridge", render_ridge_reports_v2, "metrics"),
        ("summary", render_summary_ridge_reports_v2, "metrics"),
        ("branch", render_branch_ablation_reports_v2, "arms"),
    ],
)
def test_v2_reports_ignore_json_mapping_insertion_order(
    kind: str, renderer: Any, ordered_key: str
) -> None:
    payload = _payload(kind)

    assert renderer(payload) == renderer(_reversed_mapping(payload, ordered_key))


@pytest.mark.parametrize(
    ("kind", "renderer", "ordered_key", "labels"),
    [
        ("ridge", render_ridge_reports_v2, "metrics", ("## train", "## validation", "## test")),
        (
            "summary",
            render_summary_ridge_reports_v2,
            "metrics",
            ("## train", "## validation", "## test"),
        ),
        (
            "branch",
            render_branch_ablation_reports_v2,
            "arms",
            ("| base |", "| branch |", "| branch_background |"),
        ),
    ],
)
def test_v2_reports_use_declared_order(
    kind: str, renderer: Any, ordered_key: str, labels: tuple[str, ...]
) -> None:
    rendered = renderer(_reversed_mapping(_payload(kind), ordered_key))

    for report in rendered.values():
        positions = [report.index(label) for label in labels]
        assert positions == sorted(positions)


@pytest.mark.parametrize(
    ("kind", "renderer"),
    [
        ("ridge", render_ridge_reports_v2),
        ("summary", render_summary_ridge_reports_v2),
        ("branch", render_branch_ablation_reports_v2),
    ],
)
def test_v2_reports_reproduce_frozen_report_bytes(kind: str, renderer: Any) -> None:
    rendered = renderer(_payload(kind))

    for filename, text in rendered.items():
        assert (SAVED_RUNS[kind] / filename).read_text(encoding="utf-8") == text


def test_m1_ridge_replay_v2_creates_and_validates_separate_sidecar(tmp_path: Path) -> None:
    parent = tmp_path / "parent"
    parent.mkdir()
    shutil.copytree(SAVED_RUNS["ridge"], parent / SAVED_RUNS["ridge"].name)
    parent_run = parent / SAVED_RUNS["ridge"].name
    replay = tmp_path / "ridge-replay-v2"
    parent_hashes_before = {
        path.relative_to(parent_run).as_posix(): file_sha256(path)
        for path in parent_run.rglob("*")
        if path.is_file()
    }

    create_m1_ridge_replay_v2(parent_run, replay)

    assert validate_m1_ridge_replay_v2(parent_run, replay) is None
    assert parent_hashes_before == {
        path.relative_to(parent_run).as_posix(): file_sha256(path)
        for path in parent_run.rglob("*")
        if path.is_file()
    }
    assert {path.name for path in replay.iterdir()} == {
        "m1-ridge-replay-v2.manifest.json",
        "m1-ridge.zh.md",
        "m1-ridge.en.md",
    }


def test_m1_ridge_replay_v2_rejects_parent_manifest_change(tmp_path: Path) -> None:
    parent_root = tmp_path / "parent"
    parent_root.mkdir()
    shutil.copytree(SAVED_RUNS["ridge"], parent_root / SAVED_RUNS["ridge"].name)
    parent = parent_root / SAVED_RUNS["ridge"].name
    replay = tmp_path / "ridge-replay-v2"
    create_m1_ridge_replay_v2(parent, replay)
    manifest = parent / "m1-ridge.manifest.json"
    manifest.write_text(manifest.read_text(encoding="utf-8") + "\n", encoding="utf-8")

    with pytest.raises(ValueError, match="parent manifest hash mismatch"):
        validate_m1_ridge_replay_v2(parent, replay)


def test_m1_ridge_replay_v2_rejects_report_tamper(tmp_path: Path) -> None:
    parent_root = tmp_path / "parent"
    parent_root.mkdir()
    shutil.copytree(SAVED_RUNS["ridge"], parent_root / SAVED_RUNS["ridge"].name)
    parent = parent_root / SAVED_RUNS["ridge"].name
    replay = tmp_path / "ridge-replay-v2"
    create_m1_ridge_replay_v2(parent, replay)
    report = replay / "m1-ridge.en.md"
    report.write_text(report.read_text(encoding="utf-8") + "tampered\n", encoding="utf-8")

    with pytest.raises(ValueError, match="v2 replay output hash mismatch: m1-ridge.en.md"):
        validate_m1_ridge_replay_v2(parent, replay)


def test_m1_ridge_replay_v2_rejects_renderer_identity_tamper(tmp_path: Path) -> None:
    parent_root = tmp_path / "parent"
    parent_root.mkdir()
    shutil.copytree(SAVED_RUNS["ridge"], parent_root / SAVED_RUNS["ridge"].name)
    parent = parent_root / SAVED_RUNS["ridge"].name
    replay = tmp_path / "ridge-replay-v2"
    create_m1_ridge_replay_v2(parent, replay)
    manifest_path = replay / "m1-ridge-replay-v2.manifest.json"
    receipt = json.loads(manifest_path.read_text(encoding="utf-8"))
    receipt["renderer_sha256"] = "sha256:tampered"
    manifest_path.write_text(json.dumps(receipt, indent=2), encoding="utf-8")

    with pytest.raises(ValueError, match="v2 replay identity mismatch"):
        validate_m1_ridge_replay_v2(parent, replay)


def test_m1_ridge_replay_v2_rejects_rehashed_prediction_tamper(tmp_path: Path) -> None:
    parent_root = tmp_path / "parent"
    parent_root.mkdir()
    shutil.copytree(SAVED_RUNS["ridge"], parent_root / SAVED_RUNS["ridge"].name)
    parent = parent_root / SAVED_RUNS["ridge"].name
    manifest_path = parent / "m1-ridge.manifest.json"
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    with np.load(parent / "predictions.npz", allow_pickle=False) as archive:
        arrays = {name: archive[name] for name in archive.files}
    first_finite = tuple(np.argwhere(np.isfinite(arrays["predictions_SI"]))[0])
    arrays["predictions_SI"][first_finite] += 0.1
    np.savez_compressed(parent / "predictions.npz", **arrays)
    payload["output_hashes"]["predictions.npz"] = file_sha256(parent / "predictions.npz")
    manifest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    with pytest.raises(ValueError, match="prediction replay mismatch: predictions_SI"):
        create_m1_ridge_replay_v2(parent, tmp_path / "replay")


def test_m1_ridge_replay_v2_rejects_changed_pinned_source(tmp_path: Path) -> None:
    parent_root = tmp_path / "parent"
    parent_root.mkdir()
    shutil.copytree(SAVED_RUNS["ridge"], parent_root / SAVED_RUNS["ridge"].name)
    parent = parent_root / SAVED_RUNS["ridge"].name
    manifest_path = parent / "m1-ridge.manifest.json"
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    source = next(row for row in payload["source_records"] if row["role"] == "learning_config")
    altered = tmp_path / "altered-learning-config.yaml"
    altered.write_bytes(Path(source["path"]).read_bytes() + b"\n# tampered source bytes\n")
    source["path"] = str(altered)
    manifest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    with pytest.raises(ValueError, match="learning source hash mismatch: learning_config"):
        create_m1_ridge_replay_v2(parent, tmp_path / "replay")


def test_m1_summary_replay_v2_creates_separate_sidecar(tmp_path: Path) -> None:
    parent = tmp_path / SAVED_RUNS["summary"].name
    shutil.copytree(SAVED_RUNS["summary"], parent)
    baseline = SAVED_RUNS["ridge"]
    baseline_hashes = {
        path.relative_to(baseline).as_posix(): file_sha256(path)
        for path in baseline.rglob("*")
        if path.is_file()
    }
    parent_hashes = {
        path.relative_to(parent).as_posix(): file_sha256(path)
        for path in parent.rglob("*")
        if path.is_file()
    }
    replay = tmp_path / "summary-replay-v2"

    create_m1_summary_replay_v2(parent, replay)

    assert validate_m1_summary_replay_v2(parent, replay) is None
    assert parent_hashes == {
        path.relative_to(parent).as_posix(): file_sha256(path)
        for path in parent.rglob("*")
        if path.is_file()
    }
    assert baseline_hashes == {
        path.relative_to(baseline).as_posix(): file_sha256(path)
        for path in baseline.rglob("*")
        if path.is_file()
    }
    assert {path.name for path in replay.iterdir()} == {
        "m1-summary-ridge-replay-v2.manifest.json",
        "m1-summary-ridge.zh.md",
        "m1-summary-ridge.en.md",
    }


def test_m1_summary_replay_v2_rejects_changed_parent_manifest(tmp_path: Path) -> None:
    parent = tmp_path / SAVED_RUNS["summary"].name
    shutil.copytree(SAVED_RUNS["summary"], parent)
    replay = tmp_path / "summary-replay-v2"
    create_m1_summary_replay_v2(parent, replay)
    manifest = parent / "m1-summary-ridge.manifest.json"
    manifest.write_text(manifest.read_text(encoding="utf-8") + "\n", encoding="utf-8")

    with pytest.raises(ValueError, match="summary parent manifest hash mismatch"):
        validate_m1_summary_replay_v2(parent, replay)


def test_m1_summary_replay_v2_rejects_baseline_identity_tamper(tmp_path: Path) -> None:
    parent = tmp_path / SAVED_RUNS["summary"].name
    shutil.copytree(SAVED_RUNS["summary"], parent)
    replay = tmp_path / "summary-replay-v2"
    create_m1_summary_replay_v2(parent, replay)
    manifest_path = replay / "m1-summary-ridge-replay-v2.manifest.json"
    receipt = json.loads(manifest_path.read_text(encoding="utf-8"))
    receipt["baseline"]["manifest_sha256"] = "sha256:tampered"
    manifest_path.write_text(json.dumps(receipt, indent=2), encoding="utf-8")

    with pytest.raises(ValueError, match="summary parent manifest hash mismatch"):
        validate_m1_summary_replay_v2(parent, replay)


def test_m1_summary_replay_v2_rejects_changed_pinned_source(tmp_path: Path) -> None:
    parent = tmp_path / SAVED_RUNS["summary"].name
    shutil.copytree(SAVED_RUNS["summary"], parent)
    manifest_path = parent / "m1-summary-ridge.manifest.json"
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    source = next(row for row in payload["source_records"] if row["role"] == "line_selection")
    altered = tmp_path / "altered-line-selection.yaml"
    altered.write_bytes(Path(source["path"]).read_bytes() + b"\n# tampered source bytes\n")
    source["path"] = str(altered)
    manifest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    with pytest.raises(ValueError, match="summary source hash mismatch: line_selection"):
        create_m1_summary_replay_v2(parent, tmp_path / "replay")


def test_m1_summary_replay_v2_rejects_rehashed_prediction_tamper(tmp_path: Path) -> None:
    parent = tmp_path / SAVED_RUNS["summary"].name
    shutil.copytree(SAVED_RUNS["summary"], parent)
    manifest_path = parent / "m1-summary-ridge.manifest.json"
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    arrays_path = parent / "summaries-and-predictions.npz"
    with np.load(arrays_path, allow_pickle=False) as archive:
        arrays = {name: archive[name] for name in archive.files}
    first_finite = tuple(np.argwhere(np.isfinite(arrays["predictions_SI"]))[0])
    arrays["predictions_SI"][first_finite] += 0.1
    np.savez_compressed(arrays_path, **arrays)
    payload["output_hashes"][arrays_path.name] = file_sha256(arrays_path)
    manifest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    with pytest.raises(ValueError, match="summary extraction/prediction replay mismatch"):
        create_m1_summary_replay_v2(parent, tmp_path / "replay")


def test_m1_branch_replay_v2_creates_separate_sidecar(tmp_path: Path) -> None:
    parent = tmp_path / SAVED_RUNS["branch"].name
    shutil.copytree(SAVED_RUNS["branch"], parent)
    original_roots = (parent, SAVED_RUNS["summary"], SAVED_RUNS["ridge"])
    original_hashes = [
        {
            path.relative_to(root).as_posix(): file_sha256(path)
            for path in root.rglob("*")
            if path.is_file()
        }
        for root in original_roots
    ]
    replay = tmp_path / "branch-replay-v2"

    create_m1_branch_replay_v2(parent, replay)

    assert validate_m1_branch_replay_v2(parent, replay) is None
    assert original_hashes == [
        {
            path.relative_to(root).as_posix(): file_sha256(path)
            for path in root.rglob("*")
            if path.is_file()
        }
        for root in original_roots
    ]
    assert {path.name for path in replay.iterdir()} == {
        "m1-branch-ablation-replay-v2.manifest.json",
        "m1-branch-ablation.zh.md",
        "m1-branch-ablation.en.md",
    }


def test_m1_branch_replay_v2_rejects_changed_parent_manifest(tmp_path: Path) -> None:
    parent = tmp_path / SAVED_RUNS["branch"].name
    shutil.copytree(SAVED_RUNS["branch"], parent)
    replay = tmp_path / "branch-replay-v2"
    create_m1_branch_replay_v2(parent, replay)
    manifest = parent / "m1-branch-ablation.manifest.json"
    manifest.write_text(manifest.read_text(encoding="utf-8") + "\n", encoding="utf-8")

    with pytest.raises(ValueError, match="branch parent manifest hash mismatch"):
        validate_m1_branch_replay_v2(parent, replay)


def test_m1_branch_replay_v2_rejects_changed_pinned_source(tmp_path: Path) -> None:
    parent = tmp_path / SAVED_RUNS["branch"].name
    shutil.copytree(SAVED_RUNS["branch"], parent)
    manifest_path = parent / "m1-branch-ablation.manifest.json"
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    source = next(row for row in payload["source_records"] if row["role"] == "line_selection")
    altered = tmp_path / "altered-branch-line-selection.yaml"
    altered.write_bytes(Path(source["path"]).read_bytes() + b"\n# tampered source bytes\n")
    source["path"] = str(altered)
    manifest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    with pytest.raises(ValueError, match="branch source hash mismatch: line_selection"):
        create_m1_branch_replay_v2(parent, tmp_path / "replay")


def test_m1_branch_replay_v2_rejects_rehashed_array_tamper(tmp_path: Path) -> None:
    parent = tmp_path / SAVED_RUNS["branch"].name
    shutil.copytree(SAVED_RUNS["branch"], parent)
    manifest_path = parent / "m1-branch-ablation.manifest.json"
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    arrays_path = parent / "branch-ablation.npz"
    with np.load(arrays_path, allow_pickle=False) as archive:
        arrays = {name: archive[name] for name in archive.files}
    arrays["branch_values"][0, 0] += 0.1
    np.savez_compressed(arrays_path, **arrays)
    payload["output_hashes"][arrays_path.name] = file_sha256(arrays_path)
    manifest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    with pytest.raises(ValueError, match="branch extraction/prediction replay mismatch"):
        create_m1_branch_replay_v2(parent, tmp_path / "replay")


def test_m1_branch_replay_v2_rejects_baseline_identity_tamper(tmp_path: Path) -> None:
    parent = tmp_path / SAVED_RUNS["branch"].name
    shutil.copytree(SAVED_RUNS["branch"], parent)
    replay = tmp_path / "branch-replay-v2"
    create_m1_branch_replay_v2(parent, replay)
    manifest_path = replay / "m1-branch-ablation-replay-v2.manifest.json"
    receipt = json.loads(manifest_path.read_text(encoding="utf-8"))
    receipt["baseline"]["manifest_sha256"] = "sha256:tampered"
    manifest_path.write_text(json.dumps(receipt, indent=2), encoding="utf-8")

    with pytest.raises(ValueError, match="branch parent manifest hash mismatch"):
        validate_m1_branch_replay_v2(parent, replay)


def test_m1_branch_replay_v2_rejects_renderer_identity_tamper(tmp_path: Path) -> None:
    parent = tmp_path / SAVED_RUNS["branch"].name
    shutil.copytree(SAVED_RUNS["branch"], parent)
    replay = tmp_path / "branch-replay-v2"
    create_m1_branch_replay_v2(parent, replay)
    manifest_path = replay / "m1-branch-ablation-replay-v2.manifest.json"
    receipt = json.loads(manifest_path.read_text(encoding="utf-8"))
    receipt["renderer_sha256"] = "sha256:tampered"
    manifest_path.write_text(json.dumps(receipt, indent=2), encoding="utf-8")

    with pytest.raises(ValueError, match="branch v2 replay identity mismatch"):
        validate_m1_branch_replay_v2(parent, replay)


def test_m1_branch_replay_v2_rejects_report_tamper(tmp_path: Path) -> None:
    parent = tmp_path / SAVED_RUNS["branch"].name
    shutil.copytree(SAVED_RUNS["branch"], parent)
    replay = tmp_path / "branch-replay-v2"
    create_m1_branch_replay_v2(parent, replay)
    report = replay / "m1-branch-ablation.en.md"
    report.write_text(report.read_text(encoding="utf-8") + "tampered\n", encoding="utf-8")

    with pytest.raises(ValueError, match="branch v2 output hash mismatch"):
        validate_m1_branch_replay_v2(parent, replay)


@pytest.mark.parametrize(
    ("kind", "renderer", "ordered_key"),
    [
        ("ridge", render_ridge_reports_v2, "metrics"),
        ("summary", render_summary_ridge_reports_v2, "metrics"),
        ("branch", render_branch_ablation_reports_v2, "arms"),
    ],
)
def test_v2_reports_reject_missing_ordered_entries(
    kind: str, renderer: Any, ordered_key: str
) -> None:
    payload = _payload(kind)
    changed = dict(payload)
    changed[ordered_key] = dict(payload[ordered_key])
    changed[ordered_key].pop(next(iter(changed[ordered_key])))

    with pytest.raises(ValueError, match="inventory mismatch"):
        renderer(changed)


def test_v2_ridge_report_is_sensitive_to_metric_value_change() -> None:
    payload = _payload("ridge")
    changed = json.loads(json.dumps(payload))
    changed["metrics"]["test"]["ridge"]["score"] += 0.01

    assert render_ridge_reports_v2(payload) != render_ridge_reports_v2(changed)

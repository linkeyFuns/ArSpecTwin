"""Version-2 deterministic report adapters for frozen M1 learning payloads.

These adapters leave the version-1 renderers and their source pins untouched.
They impose the declared split/arm order before calling those renderers.
"""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path
from typing import Any

import yaml

from arspectwin.atomic import file_sha256
from arspectwin.datasets.m1_learning import ARRAYS_NAME, MANIFEST_NAME, SPLITS
from arspectwin.learn import m1_branch_ablation, m1_ridge, m1_summary_ridge

RIDGE_REPLAY_MANIFEST_V2 = "m1-ridge-replay-v2.manifest.json"
RIDGE_REPLAY_SCHEMA_V2 = "2.0.0"
RIDGE_REPLAY_REPORTS_V2 = ("m1-ridge.zh.md", "m1-ridge.en.md")
SUMMARY_REPLAY_MANIFEST_V2 = "m1-summary-ridge-replay-v2.manifest.json"
SUMMARY_REPLAY_REPORTS_V2 = ("m1-summary-ridge.zh.md", "m1-summary-ridge.en.md")
BRANCH_REPLAY_MANIFEST_V2 = "m1-branch-ablation-replay-v2.manifest.json"
BRANCH_REPLAY_REPORTS_V2 = ("m1-branch-ablation.zh.md", "m1-branch-ablation.en.md")


def _ordered_inventory(payload: dict[str, Any], key: str, order: tuple[str, ...]) -> dict[str, Any]:
    entries = payload.get(key)
    if not isinstance(entries, dict) or set(entries) != set(order):
        raise ValueError(f"{key} inventory mismatch")
    ordered_payload = dict(payload)
    ordered_payload[key] = {name: entries[name] for name in order}
    return ordered_payload


def render_ridge_reports_v2(payload: dict[str, Any]) -> dict[str, str]:
    """Render a pixel-ridge payload in the declared train/validation/test order."""
    ordered = _ordered_inventory(payload, "metrics", SPLITS)
    return {
        "m1-ridge.zh.md": m1_ridge._report(ordered, chinese=True),
        "m1-ridge.en.md": m1_ridge._report(ordered, chinese=False),
    }


def render_summary_ridge_reports_v2(payload: dict[str, Any]) -> dict[str, str]:
    """Render a summary-ridge payload in the declared train/validation/test order."""
    ordered = _ordered_inventory(payload, "metrics", SPLITS)
    return {
        "m1-summary-ridge.zh.md": m1_summary_ridge._report(ordered, chinese=True),
        "m1-summary-ridge.en.md": m1_summary_ridge._report(ordered, chinese=False),
    }


def render_branch_ablation_reports_v2(payload: dict[str, Any]) -> dict[str, str]:
    """Render ablation arms in their configuration-defined order."""
    config = m1_branch_ablation.BranchAblationConfig.model_validate(payload.get("config"))
    arms = tuple(m1_branch_ablation._arms(config))
    ordered = _ordered_inventory(payload, "arms", arms)
    return {
        "m1-branch-ablation.zh.md": m1_branch_ablation._report(ordered, chinese=True),
        "m1-branch-ablation.en.md": m1_branch_ablation._report(ordered, chinese=False),
    }


def _validated_ridge_payload(parent_directory: Path) -> tuple[dict[str, Any], str]:
    parent = parent_directory.resolve()
    manifest_path = parent / m1_ridge.RUN_MANIFEST
    manifest_sha256 = file_sha256(manifest_path)
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("parent learning manifest must be a JSON object")
    with tempfile.TemporaryDirectory(
        prefix="arspectwin-ridge-replay-v2-", dir=parent.parent
    ) as temporary:
        staged = Path(temporary) / parent.name
        shutil.copytree(parent, staged)
        if file_sha256(staged / m1_ridge.RUN_MANIFEST) != manifest_sha256:
            raise ValueError("parent manifest changed during staging")
        _normalize_ridge_copy(staged)
        if file_sha256(manifest_path) != manifest_sha256:
            raise ValueError("parent manifest changed during replay validation")
    return payload, manifest_sha256


def _normalize_ridge_copy(directory: Path) -> dict[str, Any]:
    manifest_path = directory / m1_ridge.RUN_MANIFEST
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("parent learning manifest must be a JSON object")
    normalized = _ordered_inventory(payload, "metrics", SPLITS)
    for filename, text in render_ridge_reports_v2(normalized).items():
        (directory / filename).write_text(text, encoding="utf-8")
        normalized["output_hashes"][filename] = file_sha256(directory / filename)
    manifest_path.write_text(
        json.dumps(normalized, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8"
    )
    m1_ridge.validate_m1_ridge(directory)
    return normalized


def _check_replay_destination(parent: Path, destination: Path) -> None:
    if not destination.parent.is_dir():
        raise ValueError("replay destination parent directory must exist")
    if destination.exists():
        raise ValueError("replay destination already exists")
    if destination == parent or parent in destination.parents or destination in parent.parents:
        raise ValueError("parent artifact and replay destination must be separate")


def create_m1_ridge_replay_v2(parent_directory: str | Path, replay_directory: str | Path) -> Path:
    """Create a separate, parent-manifest-bound v2 replay without changing the parent run."""
    parent = Path(parent_directory).resolve()
    destination = Path(replay_directory).resolve()
    _check_replay_destination(parent, destination)
    payload, validated_manifest_sha256 = _validated_ridge_payload(parent)
    reports = render_ridge_reports_v2(payload)
    with tempfile.TemporaryDirectory(
        prefix="arspectwin-ridge-replay-v2-output-", dir=destination.parent
    ) as temporary:
        staged = Path(temporary) / destination.name
        staged.mkdir()
        for filename, text in reports.items():
            (staged / filename).write_text(text, encoding="utf-8")
        receipt = {
            "schema_version": RIDGE_REPLAY_SCHEMA_V2,
            "replay_type": "m1_ridge_ordered_report_replay",
            "renderer_sha256": file_sha256(Path(__file__).resolve()),
            "parent": {
                "artifact_directory": parent.name,
                "manifest": m1_ridge.RUN_MANIFEST,
                "manifest_sha256": validated_manifest_sha256,
            },
            "report_order": list(SPLITS),
            "output_hashes": {filename: file_sha256(staged / filename) for filename in reports},
        }
        (staged / RIDGE_REPLAY_MANIFEST_V2).write_text(
            json.dumps(receipt, ensure_ascii=False, indent=2, allow_nan=False),
            encoding="utf-8",
        )
        validate_m1_ridge_replay_v2(parent, staged)
        staged.replace(destination)
    return destination


def validate_m1_ridge_replay_v2(parent_directory: str | Path, replay_directory: str | Path) -> None:
    """Verify v2 report bytes and replay the bound v1 parent in an isolated copy."""
    parent = Path(parent_directory).resolve()
    replay = Path(replay_directory).resolve()
    receipt = json.loads((replay / RIDGE_REPLAY_MANIFEST_V2).read_text(encoding="utf-8"))
    if not isinstance(receipt, dict) or not isinstance(receipt.get("parent"), dict):
        raise ValueError("invalid v2 replay manifest")
    parent_record = receipt["parent"]
    parent_manifest = parent / m1_ridge.RUN_MANIFEST
    if (
        receipt.get("schema_version") != RIDGE_REPLAY_SCHEMA_V2
        or receipt.get("replay_type") != "m1_ridge_ordered_report_replay"
        or receipt.get("renderer_sha256") != file_sha256(Path(__file__).resolve())
        or receipt.get("report_order") != list(SPLITS)
    ):
        raise ValueError("v2 replay identity mismatch")
    if (
        parent_record.get("artifact_directory") != parent.name
        or parent_record.get("manifest") != m1_ridge.RUN_MANIFEST
        or parent_record.get("manifest_sha256") != file_sha256(parent_manifest)
    ):
        raise ValueError("parent manifest hash mismatch")
    hashes = receipt.get("output_hashes")
    if not isinstance(hashes, dict) or set(hashes) != set(RIDGE_REPLAY_REPORTS_V2):
        raise ValueError("v2 replay output inventory mismatch")
    if {path.name for path in replay.iterdir()} != {
        RIDGE_REPLAY_MANIFEST_V2,
        *RIDGE_REPLAY_REPORTS_V2,
    }:
        raise ValueError("v2 replay directory inventory mismatch")
    for filename, digest in hashes.items():
        if file_sha256(replay / filename) != digest:
            raise ValueError("v2 replay output hash mismatch: " + filename)
    payload, validated_manifest_sha256 = _validated_ridge_payload(parent)
    if (
        validated_manifest_sha256 != parent_record["manifest_sha256"]
        or file_sha256(parent_manifest) != validated_manifest_sha256
    ):
        raise ValueError("parent manifest changed during replay validation")
    for filename, text in render_ridge_reports_v2(payload).items():
        if (replay / filename).read_text(encoding="utf-8") != text:
            raise ValueError("v2 replay report mismatch: " + filename)


def _summary_context(payload: dict[str, Any], parent: Path) -> tuple[Path, Path, Path, Path]:
    sources = {row["role"]: row for row in payload["source_records"]}
    config_path = Path(sources["config"]["path"]).resolve()
    config = m1_summary_ridge.SummaryRidgeConfig.model_validate(payload["config"])
    if config.reference_baseline_directory is None:
        raise ValueError("summary v2 replay requires its frozen pixel-ridge baseline")
    project_root = config_path.parents[2]
    dataset_root = (config_path.parent / config.dataset_directory).resolve()
    baseline_root = (config_path.parent / config.reference_baseline_directory).resolve()
    if Path(sources["dataset_manifest"]["path"]) != dataset_root / MANIFEST_NAME or (
        Path(sources["dataset_arrays"]["path"]) != dataset_root / ARRAYS_NAME
    ):
        raise ValueError("summary dataset identity mismatch")
    if Path(sources["baseline_manifest"]["path"]) != baseline_root / m1_ridge.RUN_MANIFEST:
        raise ValueError("summary baseline identity mismatch")
    try:
        parent.relative_to(project_root)
        dataset_root.relative_to(project_root)
        baseline_root.relative_to(project_root)
        config_path.relative_to(project_root)
    except ValueError as exc:
        raise ValueError("summary replay inputs must remain inside the project tree") from exc
    return project_root, config_path, dataset_root, baseline_root


def _stage_summary_copy(
    staged_project: Path,
    parent: Path,
    project_root: Path,
    config_path: Path,
    dataset_root: Path,
    baseline_root: Path,
    payload: dict[str, Any],
    baseline_payload: dict[str, Any],
) -> tuple[Path, Path, str]:
    staged_parent = staged_project / parent.relative_to(project_root)
    staged_config = staged_project / config_path.relative_to(project_root)
    staged_dataset = staged_project / dataset_root.relative_to(project_root)
    staged_baseline = staged_project / baseline_root.relative_to(project_root)
    baseline_sources = {row["role"]: row for row in baseline_payload["source_records"]}
    baseline_config = Path(baseline_sources["learning_config"]["path"]).resolve()
    staged_baseline_config = staged_project / baseline_config.relative_to(project_root)

    staged_config.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(config_path, staged_config)
    staged_baseline_config.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(baseline_config, staged_baseline_config)
    staged_dataset.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(dataset_root, staged_dataset)
    shutil.copytree(baseline_root, staged_baseline)
    shutil.copytree(parent, staged_parent)

    staged_base_manifest_path = staged_baseline / m1_ridge.RUN_MANIFEST
    staged_base_manifest = json.loads(staged_base_manifest_path.read_text(encoding="utf-8"))
    staged_base_sources = {row["role"]: row for row in staged_base_manifest["source_records"]}
    staged_base_sources["learning_config"]["path"] = str(staged_baseline_config)
    staged_base_sources["dataset_manifest"]["path"] = str(staged_dataset / MANIFEST_NAME)
    staged_base_sources["dataset_arrays"]["path"] = str(staged_dataset / ARRAYS_NAME)
    staged_base_manifest_path.write_text(
        json.dumps(staged_base_manifest, ensure_ascii=False, indent=2, allow_nan=False),
        encoding="utf-8",
    )
    _normalize_ridge_copy(staged_baseline)
    normalized_baseline_sha256 = file_sha256(staged_base_manifest_path)

    staged_summary_manifest_path = staged_parent / m1_summary_ridge.RUN_MANIFEST
    staged_summary = json.loads(staged_summary_manifest_path.read_text(encoding="utf-8"))
    staged_sources = {row["role"]: row for row in staged_summary["source_records"]}
    staged_sources["config"]["path"] = str(staged_config)
    staged_sources["dataset_manifest"]["path"] = str(staged_dataset / MANIFEST_NAME)
    staged_sources["dataset_arrays"]["path"] = str(staged_dataset / ARRAYS_NAME)
    staged_sources["baseline_manifest"]["path"] = str(staged_base_manifest_path)
    staged_sources["baseline_manifest"]["sha256"] = normalized_baseline_sha256
    staged_summary = _ordered_inventory(staged_summary, "metrics", SPLITS)
    for filename, text in render_summary_ridge_reports_v2(staged_summary).items():
        (staged_parent / filename).write_text(text, encoding="utf-8")
        staged_summary["output_hashes"][filename] = file_sha256(staged_parent / filename)
    staged_summary_manifest_path.write_text(
        json.dumps(staged_summary, ensure_ascii=False, indent=2, allow_nan=False),
        encoding="utf-8",
    )
    m1_summary_ridge.validate_summary_ridge(staged_parent)
    return staged_parent, staged_base_manifest_path, normalized_baseline_sha256


def _validated_summary_payload(
    parent_directory: Path,
) -> tuple[dict[str, Any], str, Path, str]:
    parent = parent_directory.resolve()
    manifest_path = parent / m1_summary_ridge.RUN_MANIFEST
    manifest_sha256 = file_sha256(manifest_path)
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("summary manifest must be a JSON object")
    project_root, config_path, dataset_root, baseline_root = _summary_context(payload, parent)
    baseline_manifest = baseline_root / m1_ridge.RUN_MANIFEST
    baseline_payload, baseline_sha256 = _validated_ridge_payload(baseline_root)
    sources = {row["role"]: row for row in payload["source_records"]}
    baseline_source = sources.get("baseline_manifest", {})
    if (
        Path(baseline_source.get("path", "")) != baseline_manifest
        or baseline_source.get("sha256") != baseline_sha256
    ):
        raise ValueError("summary baseline source hash mismatch")

    with tempfile.TemporaryDirectory(
        prefix="arspectwin-summary-replay-v2-", dir=parent.parent
    ) as temporary:
        staged_project = Path(temporary) / "project"
        _stage_summary_copy(
            staged_project,
            parent,
            project_root,
            config_path,
            dataset_root,
            baseline_root,
            payload,
            baseline_payload,
        )
        if (
            file_sha256(manifest_path) != manifest_sha256
            or file_sha256(baseline_manifest) != baseline_sha256
        ):
            raise ValueError("summary parent manifest changed during replay validation")
    return payload, manifest_sha256, baseline_root, baseline_sha256


def create_m1_summary_replay_v2(parent_directory: str | Path, replay_directory: str | Path) -> Path:
    """Create a summary replay sidecar bound to both summary and baseline manifests."""
    parent = Path(parent_directory).resolve()
    destination = Path(replay_directory).resolve()
    _check_replay_destination(parent, destination)
    payload, summary_sha256, baseline_root, baseline_sha256 = _validated_summary_payload(parent)
    _check_replay_destination(baseline_root, destination)
    reports = render_summary_ridge_reports_v2(payload)
    with tempfile.TemporaryDirectory(
        prefix="arspectwin-summary-replay-v2-output-", dir=destination.parent
    ) as temporary:
        staged = Path(temporary) / destination.name
        staged.mkdir()
        for filename, text in reports.items():
            (staged / filename).write_text(text, encoding="utf-8")
        receipt = {
            "schema_version": RIDGE_REPLAY_SCHEMA_V2,
            "replay_type": "m1_summary_ridge_ordered_report_replay",
            "renderer_sha256": file_sha256(Path(__file__).resolve()),
            "parent": {
                "artifact_directory": parent.name,
                "manifest": m1_summary_ridge.RUN_MANIFEST,
                "manifest_sha256": summary_sha256,
            },
            "baseline": {
                "artifact_directory": baseline_root.name,
                "manifest": m1_ridge.RUN_MANIFEST,
                "manifest_sha256": baseline_sha256,
            },
            "report_order": list(SPLITS),
            "output_hashes": {filename: file_sha256(staged / filename) for filename in reports},
        }
        (staged / SUMMARY_REPLAY_MANIFEST_V2).write_text(
            json.dumps(receipt, ensure_ascii=False, indent=2, allow_nan=False),
            encoding="utf-8",
        )
        validate_m1_summary_replay_v2(parent, staged)
        staged.replace(destination)
    return destination


def validate_m1_summary_replay_v2(
    parent_directory: str | Path, replay_directory: str | Path
) -> None:
    """Verify summary replay outputs and both original parent-manifest identities."""
    parent = Path(parent_directory).resolve()
    replay = Path(replay_directory).resolve()
    receipt = json.loads((replay / SUMMARY_REPLAY_MANIFEST_V2).read_text(encoding="utf-8"))
    if not isinstance(receipt, dict) or not isinstance(receipt.get("parent"), dict):
        raise ValueError("invalid summary v2 replay manifest")
    parent_record = receipt["parent"]
    baseline_record = receipt.get("baseline")
    if not isinstance(baseline_record, dict):
        raise ValueError("invalid summary v2 baseline identity")
    parent_manifest = parent / m1_summary_ridge.RUN_MANIFEST
    parent_payload = json.loads(parent_manifest.read_text(encoding="utf-8"))
    if not isinstance(parent_payload, dict):
        raise ValueError("summary manifest must be a JSON object")
    _, _, _, baseline_root = _summary_context(parent_payload, parent)
    baseline_manifest = baseline_root / m1_ridge.RUN_MANIFEST
    if (
        receipt.get("schema_version") != RIDGE_REPLAY_SCHEMA_V2
        or receipt.get("replay_type") != "m1_summary_ridge_ordered_report_replay"
        or receipt.get("renderer_sha256") != file_sha256(Path(__file__).resolve())
        or receipt.get("report_order") != list(SPLITS)
    ):
        raise ValueError("summary v2 replay identity mismatch")
    if (
        parent_record.get("artifact_directory") != parent.name
        or parent_record.get("manifest") != m1_summary_ridge.RUN_MANIFEST
        or parent_record.get("manifest_sha256") != file_sha256(parent_manifest)
        or baseline_record.get("artifact_directory") != baseline_root.name
        or baseline_record.get("manifest") != m1_ridge.RUN_MANIFEST
        or baseline_record.get("manifest_sha256") != file_sha256(baseline_manifest)
    ):
        raise ValueError("summary parent manifest hash mismatch")
    hashes = receipt.get("output_hashes")
    if not isinstance(hashes, dict) or set(hashes) != set(SUMMARY_REPLAY_REPORTS_V2):
        raise ValueError("summary v2 output inventory mismatch")
    if {path.name for path in replay.iterdir()} != {
        SUMMARY_REPLAY_MANIFEST_V2,
        *SUMMARY_REPLAY_REPORTS_V2,
    }:
        raise ValueError("summary v2 replay directory inventory mismatch")
    for filename, digest in hashes.items():
        if file_sha256(replay / filename) != digest:
            raise ValueError("summary v2 output hash mismatch: " + filename)
    payload, summary_sha256, validated_baseline_root, baseline_sha256 = _validated_summary_payload(
        parent
    )
    if (
        summary_sha256 != parent_record["manifest_sha256"]
        or validated_baseline_root != baseline_root
        or baseline_sha256 != baseline_record["manifest_sha256"]
        or file_sha256(parent_manifest) != summary_sha256
        or file_sha256(baseline_manifest) != baseline_sha256
    ):
        raise ValueError("summary parent manifest changed during replay validation")
    for filename, text in render_summary_ridge_reports_v2(payload).items():
        if (replay / filename).read_text(encoding="utf-8") != text:
            raise ValueError("summary v2 report mismatch: " + filename)


def _branch_context(
    payload: dict[str, Any], parent: Path
) -> tuple[Path, Path, m1_branch_ablation.BranchAblationConfig, Path, dict[str, Any]]:
    sources = {row["role"]: row for row in payload["source_records"]}
    config_path = Path(sources["config"]["path"]).resolve()
    config = m1_branch_ablation.BranchAblationConfig.model_validate(
        yaml.safe_load(config_path.read_text(encoding="utf-8"))
    )
    project_root = config_path.parents[2]
    summary_root = (config_path.parent / config.source_summary_directory).resolve()
    summary_manifest = summary_root / m1_summary_ridge.RUN_MANIFEST
    if Path(sources["summary_manifest"]["path"]).resolve() != summary_manifest:
        raise ValueError("branch summary identity mismatch")
    try:
        parent.relative_to(project_root)
        config_path.relative_to(project_root)
        summary_root.relative_to(project_root)
    except ValueError as exc:
        raise ValueError("branch replay inputs must remain inside the project tree") from exc
    summary_payload = json.loads(summary_manifest.read_text(encoding="utf-8"))
    if not isinstance(summary_payload, dict):
        raise ValueError("branch summary manifest must be a JSON object")
    return project_root, config_path, config, summary_root, summary_payload


def _validated_branch_payload(
    parent_directory: Path,
) -> tuple[dict[str, Any], str, Path, str, Path, str]:
    parent = parent_directory.resolve()
    manifest_path = parent / m1_branch_ablation.RUN_MANIFEST
    manifest_sha256 = file_sha256(manifest_path)
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("branch manifest must be a JSON object")
    project_root, config_path, config, summary_root, summary_payload = _branch_context(
        payload, parent
    )
    summary_sources = {row["role"]: row for row in summary_payload["source_records"]}
    _, _, dataset_root, baseline_root = _summary_context(summary_payload, summary_root)
    summary_sha256 = file_sha256(summary_root / m1_summary_ridge.RUN_MANIFEST)
    baseline_sha256 = file_sha256(baseline_root / m1_ridge.RUN_MANIFEST)
    sources = {row["role"]: row for row in payload["source_records"]}
    for role, path in (
        ("summary_manifest", summary_root / m1_summary_ridge.RUN_MANIFEST),
        ("summary_arrays", summary_root / "summaries-and-predictions.npz"),
        ("summary_model", summary_root / "summary-model.npz"),
    ):
        if Path(sources[role]["path"]).resolve() != path.resolve():
            raise ValueError("branch summary identity mismatch")
    if sources["summary_manifest"]["sha256"] != summary_sha256:
        raise ValueError("branch summary manifest source hash mismatch")

    (
        validated_summary,
        validated_summary_sha256,
        validated_baseline_root,
        validated_baseline_sha256,
    ) = _validated_summary_payload(summary_root)
    if (
        validated_summary_sha256 != summary_sha256
        or validated_baseline_root != baseline_root
        or validated_baseline_sha256 != baseline_sha256
    ):
        raise ValueError("branch summary parent changed during replay validation")
    baseline_manifest_path = baseline_root / m1_ridge.RUN_MANIFEST
    baseline_payload = json.loads(baseline_manifest_path.read_text(encoding="utf-8"))
    if (
        not isinstance(baseline_payload, dict)
        or file_sha256(baseline_manifest_path) != baseline_sha256
    ):
        raise ValueError("branch baseline parent changed during replay validation")

    branch_config = m1_branch_ablation.BranchAblationConfig.model_validate(
        yaml.safe_load(config_path.read_text(encoding="utf-8"))
    )
    if branch_config != config:
        raise ValueError("branch configuration changed during replay validation")
    with tempfile.TemporaryDirectory(
        prefix="arspectwin-branch-replay-v2-", dir=parent.parent
    ) as temporary:
        staged_project = Path(temporary) / "project"
        staged_config = staged_project / config_path.relative_to(project_root)
        staged_parent = staged_project / parent.relative_to(project_root)
        staged_config.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(config_path, staged_config)
        _stage_summary_copy(
            staged_project,
            summary_root,
            project_root,
            Path(summary_sources["config"]["path"]).resolve(),
            dataset_root,
            baseline_root,
            validated_summary,
            baseline_payload,
        )
        shutil.copytree(parent, staged_parent)
        staged_branch_manifest_path = staged_parent / m1_branch_ablation.RUN_MANIFEST
        staged_branch = json.loads(staged_branch_manifest_path.read_text(encoding="utf-8"))
        staged_sources = {row["role"]: row for row in staged_branch["source_records"]}
        staged_summary_root = staged_project / summary_root.relative_to(project_root)
        staged_sources["config"]["path"] = str(staged_config)
        staged_sources["summary_manifest"]["path"] = str(
            staged_summary_root / m1_summary_ridge.RUN_MANIFEST
        )
        staged_sources["summary_manifest"]["sha256"] = file_sha256(
            staged_summary_root / m1_summary_ridge.RUN_MANIFEST
        )
        staged_sources["summary_arrays"]["path"] = str(
            staged_summary_root / "summaries-and-predictions.npz"
        )
        staged_sources["summary_model"]["path"] = str(staged_summary_root / "summary-model.npz")
        staged_branch_manifest_path.write_text(
            json.dumps(staged_branch, ensure_ascii=False, indent=2, allow_nan=False),
            encoding="utf-8",
        )
        _normalize_branch_copy(staged_parent)
        if (
            file_sha256(manifest_path) != manifest_sha256
            or file_sha256(summary_root / m1_summary_ridge.RUN_MANIFEST) != summary_sha256
            or file_sha256(baseline_root / m1_ridge.RUN_MANIFEST) != baseline_sha256
        ):
            raise ValueError("branch parent manifest changed during replay validation")
    return payload, manifest_sha256, summary_root, summary_sha256, baseline_root, baseline_sha256


def _normalize_branch_copy(directory: Path) -> dict[str, Any]:
    manifest_path = directory / m1_branch_ablation.RUN_MANIFEST
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("branch manifest must be a JSON object")
    normalized = dict(payload)
    normalized["arms"] = {
        name: payload["arms"][name]
        for name in m1_branch_ablation._arms(
            m1_branch_ablation.BranchAblationConfig.model_validate(payload["config"])
        )
    }
    for filename, text in render_branch_ablation_reports_v2(normalized).items():
        (directory / filename).write_text(text, encoding="utf-8")
        normalized["output_hashes"][filename] = file_sha256(directory / filename)
    manifest_path.write_text(
        json.dumps(normalized, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8"
    )
    m1_branch_ablation.validate_branch_ablation(directory)
    return normalized


def create_m1_branch_replay_v2(parent_directory: str | Path, replay_directory: str | Path) -> Path:
    """Create a branch replay sidecar bound to branch, summary, and baseline manifests."""
    parent = Path(parent_directory).resolve()
    destination = Path(replay_directory).resolve()
    _check_replay_destination(parent, destination)
    payload, branch_sha256, summary_root, summary_sha256, baseline_root, baseline_sha256 = (
        _validated_branch_payload(parent)
    )
    _check_replay_destination(summary_root, destination)
    _check_replay_destination(baseline_root, destination)
    reports = render_branch_ablation_reports_v2(payload)
    config = m1_branch_ablation.BranchAblationConfig.model_validate(payload["config"])
    with tempfile.TemporaryDirectory(
        prefix="arspectwin-branch-replay-v2-output-", dir=destination.parent
    ) as temporary:
        staged = Path(temporary) / destination.name
        staged.mkdir()
        for filename, text in reports.items():
            (staged / filename).write_text(text, encoding="utf-8")
        receipt = {
            "schema_version": RIDGE_REPLAY_SCHEMA_V2,
            "replay_type": "m1_branch_ablation_ordered_report_replay",
            "renderer_sha256": file_sha256(Path(__file__).resolve()),
            "parent": {
                "artifact_directory": parent.name,
                "manifest": m1_branch_ablation.RUN_MANIFEST,
                "manifest_sha256": branch_sha256,
            },
            "summary": {
                "artifact_directory": summary_root.name,
                "manifest": m1_summary_ridge.RUN_MANIFEST,
                "manifest_sha256": summary_sha256,
            },
            "baseline": {
                "artifact_directory": baseline_root.name,
                "manifest": m1_ridge.RUN_MANIFEST,
                "manifest_sha256": baseline_sha256,
            },
            "arm_order": m1_branch_ablation._arms(config),
            "output_hashes": {filename: file_sha256(staged / filename) for filename in reports},
        }
        (staged / BRANCH_REPLAY_MANIFEST_V2).write_text(
            json.dumps(receipt, ensure_ascii=False, indent=2, allow_nan=False),
            encoding="utf-8",
        )
        validate_m1_branch_replay_v2(parent, staged)
        staged.replace(destination)
    return destination


def validate_m1_branch_replay_v2(
    parent_directory: str | Path, replay_directory: str | Path
) -> None:
    """Validate branch sidecar identity and replay its complete source chain in isolation."""
    parent = Path(parent_directory).resolve()
    replay = Path(replay_directory).resolve()
    receipt = json.loads((replay / BRANCH_REPLAY_MANIFEST_V2).read_text(encoding="utf-8"))
    if not isinstance(receipt, dict) or not isinstance(receipt.get("parent"), dict):
        raise ValueError("invalid branch v2 replay manifest")
    parent_payload = json.loads(
        (parent / m1_branch_ablation.RUN_MANIFEST).read_text(encoding="utf-8")
    )
    if not isinstance(parent_payload, dict):
        raise ValueError("branch manifest must be a JSON object")
    _, _, config, summary_root, _ = _branch_context(parent_payload, parent)
    summary_payload = json.loads(
        (summary_root / m1_summary_ridge.RUN_MANIFEST).read_text(encoding="utf-8")
    )
    _, _, _, baseline_root = _summary_context(summary_payload, summary_root)
    baseline_manifest = baseline_root / m1_ridge.RUN_MANIFEST
    summary_manifest = summary_root / m1_summary_ridge.RUN_MANIFEST
    parent_manifest = parent / m1_branch_ablation.RUN_MANIFEST
    if (
        receipt.get("schema_version") != RIDGE_REPLAY_SCHEMA_V2
        or receipt.get("replay_type") != "m1_branch_ablation_ordered_report_replay"
        or receipt.get("renderer_sha256") != file_sha256(Path(__file__).resolve())
        or receipt.get("arm_order") != m1_branch_ablation._arms(config)
    ):
        raise ValueError("branch v2 replay identity mismatch")
    for role, directory, filename, manifest_path in (
        ("parent", parent, m1_branch_ablation.RUN_MANIFEST, parent_manifest),
        ("summary", summary_root, m1_summary_ridge.RUN_MANIFEST, summary_manifest),
        ("baseline", baseline_root, m1_ridge.RUN_MANIFEST, baseline_manifest),
    ):
        record = receipt.get(role)
        if (
            not isinstance(record, dict)
            or record.get("artifact_directory") != directory.name
            or record.get("manifest") != filename
            or record.get("manifest_sha256") != file_sha256(manifest_path)
        ):
            raise ValueError("branch parent manifest hash mismatch")
    hashes = receipt.get("output_hashes")
    if not isinstance(hashes, dict) or set(hashes) != set(BRANCH_REPLAY_REPORTS_V2):
        raise ValueError("branch v2 output inventory mismatch")
    if {path.name for path in replay.iterdir()} != {
        BRANCH_REPLAY_MANIFEST_V2,
        *BRANCH_REPLAY_REPORTS_V2,
    }:
        raise ValueError("branch v2 replay directory inventory mismatch")
    for filename, digest in hashes.items():
        if file_sha256(replay / filename) != digest:
            raise ValueError("branch v2 output hash mismatch: " + filename)
    (
        payload,
        branch_sha256,
        validated_summary_root,
        summary_sha256,
        validated_baseline_root,
        baseline_sha256,
    ) = _validated_branch_payload(parent)
    if (
        branch_sha256 != receipt["parent"]["manifest_sha256"]
        or validated_summary_root != summary_root
        or summary_sha256 != receipt["summary"]["manifest_sha256"]
        or validated_baseline_root != baseline_root
        or baseline_sha256 != receipt["baseline"]["manifest_sha256"]
    ):
        raise ValueError("branch parent manifest changed during replay validation")
    for filename, text in render_branch_ablation_reports_v2(payload).items():
        if (replay / filename).read_text(encoding="utf-8") != text:
            raise ValueError("branch v2 report mismatch: " + filename)

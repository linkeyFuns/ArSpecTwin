"""Direct learning views of saved joint CPU observations, with no inverse prerequisites."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from numpy.typing import NDArray

from arspectwin.atomic import file_sha256
from arspectwin.datasets.m1_learning import (
    BuiltM1LearningDataset,
    M1LearningDatasetSettings,
    build_dataset_from_observations,
)
from arspectwin.simulate.m1_joint_design import validate_m1_joint_design
from arspectwin.simulate.m1_operating_sweep import ARRAYS_NAME as SOURCE_ARRAYS
from arspectwin.simulate.m1_operating_sweep import MANIFEST_NAME as SOURCE_MANIFEST
from arspectwin.simulate.m1_simulation_demo import ARRAYS_NAME as DEMO_ARRAYS


class M1JointLearningDatasetConfig(M1LearningDatasetSettings):
    schema_version: Literal["1.1.0"]
    source_joint_directory: Path


def build_joint_dataset_from_observations(
    config: M1JointLearningDatasetConfig,
    source: dict[str, Any],
    arrays: dict[str, Any],
    selected_mask: NDArray[np.bool_],
) -> BuiltM1LearningDataset:
    """In-memory API explicitly marks unbound inputs; file entry binds/checks all sources."""
    if "joint_design" not in source:
        raise ValueError("joint design and frozen partition metadata required")
    partitions = source["joint_design"]["case_splits"]
    built = build_dataset_from_observations(
        config,
        source["case_records"],
        source["sample_records"],
        arrays,
        selected_mask,
        partitions,
    )
    built.payload.update(
        schema_version="1.1.0",
        source_mode="joint_observations_without_recovery",
        source_binding="in_memory_unbound",
        source_case_splits=dict(partitions),
        baseline_availability="not_run; zero-length arm axis, not zero-valued estimates",
        feature_selection_policy="fixed upstream demo candidate pixels; not outcome-adaptive",
    )
    return built


def _load_source(
    root: Path,
) -> tuple[dict[str, Any], dict[str, Any], NDArray[np.bool_], list[dict[str, Any]]]:
    validate_m1_joint_design(root)
    source_path = root / SOURCE_MANIFEST
    source = json.loads(source_path.read_text(encoding="utf-8"))
    with np.load(root / SOURCE_ARRAYS, allow_pickle=False) as npz:
        arrays = {key: npz[key].copy() for key in npz.files}
    bound = [r for r in source["source_records"] if r["role"] == "source_demo_manifest"]
    if len(bound) != 1:
        raise ValueError("unique upstream feature-selection manifest required")
    demo_path = Path(bound[0]["path"])
    if file_sha256(demo_path) != bound[0]["sha256"]:
        raise ValueError("feature-selection manifest hash mismatch")
    demo = json.loads(demo_path.read_text(encoding="utf-8"))
    selection_path = demo_path.parent / DEMO_ARRAYS
    if file_sha256(selection_path) != demo["output_hashes"][DEMO_ARRAYS]:
        raise ValueError("feature-selection arrays hash mismatch")
    with np.load(selection_path, allow_pickle=False) as npz:
        mask = npz["selected_mask"].copy()
        pixel = npz["pixel_centers_m"]
        if not np.array_equal(pixel, arrays["pixel_centers_m"]):
            raise ValueError("candidate selector and observation wavelength axes differ")
    sources = [
        dict(
            role="joint_observation_manifest",
            path=str(source_path),
            sha256=file_sha256(source_path),
        ),
        dict(
            role="joint_observation_arrays",
            path=str(root / SOURCE_ARRAYS),
            sha256=file_sha256(root / SOURCE_ARRAYS),
        ),
        dict(role="feature_selection_manifest", path=str(demo_path), sha256=file_sha256(demo_path)),
        dict(
            role="feature_selection_arrays",
            path=str(selection_path),
            sha256=file_sha256(selection_path),
        ),
        *source["source_records"],
    ]
    return source, arrays, mask, sources


def build_m1_joint_learning_dataset(config_path: str | Path) -> BuiltM1LearningDataset:
    path = Path(config_path).resolve()
    config = M1JointLearningDatasetConfig.model_validate(
        yaml.safe_load(path.read_text(encoding="utf-8"))
    )
    config_hash = file_sha256(path)
    root = (path.parent / config.source_joint_directory).resolve()
    source, arrays, selection, sources = _load_source(root)
    built = build_joint_dataset_from_observations(config, source, arrays, selection)
    if file_sha256(path) != config_hash:
        raise ValueError("dataset config changed during assembly")
    built.payload.update(
        config_path=str(path),
        source_binding="files_with_hashes",
        source_records=[dict(role="dataset_config", path=str(path), sha256=config_hash), *sources],
        atomic_sources=source.get("atomic_sources", []),
        selection_review_status=source.get("selection_review_status"),
    )
    return built


def replay_joint_dataset_source(
    payload: dict[str, Any],
    config: M1LearningDatasetSettings,
) -> BuiltM1LearningDataset | None:
    """Reassemble only saved observations and selector; no CPU forward, optimizer or draws."""
    if not isinstance(config, M1JointLearningDatasetConfig):
        raise ValueError("joint dataset config type mismatch")
    if payload.get("source_binding") == "in_memory_unbound":
        if payload["source_records"]:
            raise ValueError("unbound record-only dataset must not claim file sources")
        return None
    if payload.get("source_binding") != "files_with_hashes":
        raise ValueError("joint dataset source binding missing")
    sources = {r["role"]: r for r in payload["source_records"]}
    required = {
        "dataset_config",
        "joint_observation_manifest",
        "joint_observation_arrays",
        "feature_selection_manifest",
        "feature_selection_arrays",
    }
    if not required <= set(sources):
        raise ValueError("joint dataset bound-source inventory incomplete")
    source, arrays, selection, expected_sources = _load_source(
        Path(sources["joint_observation_manifest"]["path"]).parent,
    )
    expected_map = {r["role"]: r for r in expected_sources}
    if any(sources[role] != expected_map[role] for role in required - {"dataset_config"}):
        raise ValueError("joint dataset selector/observation source mapping mismatch")
    declared = M1JointLearningDatasetConfig.model_validate(
        yaml.safe_load(Path(sources["dataset_config"]["path"]).read_text(encoding="utf-8"))
    )
    declared_root = (
        Path(sources["dataset_config"]["path"]).parent / declared.source_joint_directory
    ).resolve()
    if (
        declared != config
        or declared_root != Path(sources["joint_observation_manifest"]["path"]).parent.resolve()
    ):
        raise ValueError("joint dataset config/source identity mismatch")
    return build_joint_dataset_from_observations(config, source, arrays, selection)

"""Source-bound union of development observations without resampling or repartitioning."""

from __future__ import annotations

import copy
import json
from collections import Counter
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field

from arspectwin.atomic import file_sha256
from arspectwin.datasets.m1_learning import (
    ARRAYS_NAME,
    MANIFEST_NAME,
    SPLITS,
    BuiltM1LearningDataset,
    M1LearningDataset,
    M1LearningDatasetSettings,
    _constant_names,
    _csv,
    _html,
    _markdown,
    assign_case_partitions,
    load_m1_learning_dataset,
)
from arspectwin.learn.m1_evaluation_protocol import overlapping_rows

STATIC_ARRAYS = {"feature_pixel_indices", "feature_wavelength_m", "bad_pixel_mask"}
CONTEXT_ROLES = (
    "atomic_snapshot",
    "line_selection",
    "instrument_config",
    "preview_config",
    "feature_selection_manifest",
    "feature_selection_arrays",
)


class MergedLearningConfig(M1LearningDatasetSettings):
    schema_version: Literal["1.2.0"]
    parent_directories: tuple[Path, ...] = Field(min_length=1)
    forbidden_evaluation_directory: Path


def merge_learning_views(
    parents: list[M1LearningDataset],
    dataset_id: str,
) -> BuiltM1LearningDataset:
    """Pure union; callers must bind/validate files before claiming physical provenance."""
    if not parents:
        raise ValueError("at least one parent dataset required")
    first = parents[0]
    train_scale = np.std(first.view("train").targets_SI, axis=0)
    if np.any(~np.isfinite(train_scale)) or np.any(train_scale <= 0):
        raise ValueError("positive original training scales required for overlap audit")
    cases: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []
    partitions: dict[str, str] = {}
    seen_truth: list[np.ndarray[Any, Any]] = []
    seen_reference: list[bool] = []
    for pi, parent in enumerate(parents):
        if parent.payload["schema_version"] != "1.1.0" or parent.payload["baseline_arm_order"]:
            raise ValueError("only observation-only schema 1.1 parents are supported")
        if set(parent.arrays) != set(first.arrays):
            raise ValueError("parent array inventory mismatch")
        for key in STATIC_ARRAYS:
            if not np.array_equal(parent.arrays[key], first.arrays[key]):
                raise ValueError("parent feature axis/mask mismatch")
        for key in ("target_names", "target_units", "temperature_conversion", "method"):
            if parent.payload[key] != first.payload[key]:
                raise ValueError("parent physical metadata mismatch")
        case_offset = len(cases)
        sample_offset = len(rows)
        parent_cases = parent.payload["case_records"]
        for ci, old in enumerate(parent_cases):
            matches = np.flatnonzero(
                np.asarray([r["case_index"] == ci for r in parent.payload["sample_records"]])
            )
            if matches.size == 0:
                raise ValueError("parent case has no sample records")
            truth = parent.arrays["targets_SI"][matches[0]]
            reference = old["group"] == "reference"
            if seen_truth:
                overlaps = overlapping_rows(np.asarray(seen_truth), truth[None, :], train_scale)
                if np.any(overlaps) and (
                    not reference or not all(seen_reference[i] for i in np.flatnonzero(overlaps))
                ):
                    raise ValueError("nonreference physical overlap between parent datasets")
            seen_truth.append(truth.copy())
            seen_reference.append(reference)
            case = copy.deepcopy(old)
            case.update(
                case_id=f"source{pi}_{old['case_id']}",
                case_index=case_offset + ci,
                parent_index=pi,
                parent_case_id=old["case_id"],
                parent_case_index=ci,
            )
            splits = set(parent.arrays["split_names"][matches].tolist())
            if len(splits) != 1:
                raise ValueError("parent physical case crosses partitions")
            partitions[case["case_id"]] = splits.pop()
            cases.append(case)
        for ri, old in enumerate(parent.payload["sample_records"]):
            row = copy.deepcopy(old)
            row.update(
                sample_index=sample_offset + ri,
                case_index=case_offset + old["case_index"],
                case_id=f"source{pi}_{old['case_id']}",
                parent_index=pi,
                parent_sample_index=old["sample_index"],
                parent_case_id=old["case_id"],
            )
            rows.append(row)
    labels, groups = assign_case_partitions(cases, partitions)
    arrays = {
        key: first.arrays[key].copy()
        if key in STATIC_ARRAYS
        else np.concatenate([parent.arrays[key] for parent in parents], axis=0)
        for key in first.arrays
    }
    arrays["sample_indices"] = np.arange(len(rows), dtype=np.int64)
    for row in rows:
        ci = row["case_index"]
        if row["split"] != labels[ci] or row["source_physical_group"] != groups[ci]:
            raise ValueError("parent group/partition not preserved by union")
    summary = {}
    for split in SPLITS:
        included = [r for r in rows if r["split"] == split]
        summary[split] = dict(
            case_count=sum(s == split for s in labels),
            physical_group_count=len({r["source_physical_group"] for r in included}),
            stored_row_count=len(included),
            eligible_row_count=sum(r["eligible_for_model"] for r in included),
            eligibility_reasons=dict(Counter(r["eligibility_reason"] for r in included)),
        )
    reference_indices = {c["case_index"] for c in cases if c["group"] == "reference"}
    payload = copy.deepcopy(first.payload)
    payload.pop("output_hashes", None)
    payload.pop("config_path", None)
    settings = {
        k: first.payload["config"][k] for k in ("include_noise_off", "minimum_usable_pixels")
    }
    payload.update(
        schema_version="1.2.0",
        config=dict(dataset_id=dataset_id, **settings),
        source_mode="merged_development_observations_without_recovery",
        source_binding="in_memory_unbound",
        source_records=[],
        case_records=cases,
        sample_records=rows,
        sample_count=len(rows),
        source_case_splits=partitions,
        split_summary=summary,
        constant_target_names=_constant_names(arrays["targets_SI"]),
        training_constant_target_names=_constant_names(
            arrays["targets_SI"][(arrays["split_names"] == "train") & arrays["eligible_for_model"]]
        ),
        unique_physical_group_count=len(set(groups)),
        retained_reference_case_count=len(reference_indices),
        retained_reference_eligible_row_count=sum(
            r["case_index"] in reference_indices and r["eligible_for_model"] for r in rows
        ),
        new_noise_draw_count=0,
        new_optimizer_attempt_count=0,
        normalization_fitted=False,
        merge_policy=(
            "retain every row and parent partition; reference aliases explicit; no balancing"
        ),
    )
    return BuiltM1LearningDataset(payload, arrays)


def _record(role: str, path: Path) -> dict[str, str]:
    return dict(role=role, path=str(path.resolve()), sha256=file_sha256(path))


def build_merged_learning_dataset(config_path: str | Path) -> BuiltM1LearningDataset:
    path = Path(config_path).resolve()
    config_hash = file_sha256(path)
    config = MergedLearningConfig.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    roots = [(path.parent / r).resolve() for r in config.parent_directories]
    if len(set(roots)) != len(roots):
        raise ValueError("duplicate parent directory")
    parents = [load_m1_learning_dataset(root) for root in roots]
    contexts = [{r["role"]: r for r in p.payload["source_records"]} for p in parents]
    for parent, context in zip(parents, contexts, strict=True):
        if any(
            parent.payload["config"][key] != getattr(config, key)
            for key in ("include_noise_off", "minimum_usable_pixels")
        ):
            raise ValueError("parent eligibility policy mismatch")
        if any(context[role]["sha256"] != contexts[0][role]["sha256"] for role in CONTEXT_ROLES):
            raise ValueError("parent atomic/instrument/selector context mismatch")
    built = merge_learning_views(parents, config.dataset_id)
    # Evaluation is a deny-list only: its outcomes do not select training rows or models.
    from arspectwin.learn.m1_frozen_evaluation import validate_frozen_evaluation

    forbidden = (path.parent / config.forbidden_evaluation_directory).resolve()
    validate_frozen_evaluation(forbidden)
    with np.load(forbidden / "evaluation.npz", allow_pickle=False) as saved:
        denied = saved["truth_SI"][saved["requested"]]
    if np.any(
        overlapping_rows(
            built.arrays["targets_SI"], denied, np.std(parents[0].view("train").targets_SI, axis=0)
        )
    ):
        raise ValueError("merged development rows overlap reserved evaluation conditions")
    sources = [_record("dataset_config", path), _record("merge_implementation", Path(__file__))]
    # Unprefixed context entries support existing saved predictor geometry/native-axis APIs.
    sources.extend(
        copy.deepcopy(r)
        for r in parents[0].payload["source_records"]
        if r["role"] != "dataset_config"
    )
    for i, (root, parent) in enumerate(zip(roots, parents, strict=True)):
        sources.extend(
            (
                _record(f"parent{i}_manifest", root / MANIFEST_NAME),
                _record(f"parent{i}_arrays", root / ARRAYS_NAME),
            )
        )
        sources.extend(
            dict(r, role=f"parent{i}_{r['role']}") for r in parent.payload["source_records"]
        )
    sources.extend(
        (
            _record("reserved_evaluation_manifest", forbidden / "frozen-evaluation.manifest.json"),
            _record("reserved_evaluation_arrays", forbidden / "evaluation.npz"),
        )
    )
    if file_sha256(path) != config_hash:
        raise ValueError("merge config changed during assembly")
    built.payload.update(
        config=config.model_dump(mode="json"),
        config_path=str(path),
        source_binding="files_with_hashes",
        source_records=sources,
        reserved_evaluation_use="overlap deny-list only; no outcomes used in selection",
    )
    return built


def validate_merged_learning_dataset(directory: str | Path) -> None:
    """Reconstruct exact parent union and reports; no forward simulation, draw or fit."""
    root = Path(directory).resolve()
    payload = json.loads((root / MANIFEST_NAME).read_text(encoding="utf-8"))
    if payload.get("source_binding") != "files_with_hashes":
        raise ValueError("file union requires bound sources")
    for record in payload["source_records"]:
        if file_sha256(record["path"]) != record["sha256"]:
            raise ValueError("merged dataset source hash mismatch")
    expected = build_merged_learning_dataset(payload["config_path"])
    metadata = {k: v for k, v in payload.items() if k != "output_hashes"}
    if metadata != expected.payload:
        raise ValueError("merged dataset metadata/lineage replay mismatch")
    reports = {"sample-index.csv": _csv(payload)}
    for language in ("zh", "en"):
        reports[f"index.{language}.html"] = _html(payload, chinese=language == "zh")
        reports[f"m1-learning-dataset.{language}.md"] = _markdown(payload, chinese=language == "zh")
    if set(payload["output_hashes"]) != {ARRAYS_NAME, *reports}:
        raise ValueError("merged output inventory mismatch")
    for name, digest in payload["output_hashes"].items():
        if file_sha256(root / name) != digest:
            raise ValueError("merged output hash mismatch")
    with np.load(root / ARRAYS_NAME, allow_pickle=False) as stored:
        if set(stored.files) != set(expected.arrays):
            raise ValueError("merged array inventory mismatch")
        for key, array in expected.arrays.items():
            equal_nan = np.issubdtype(array.dtype, np.inexact)
            if not np.array_equal(stored[key], array, equal_nan=equal_nan):
                raise ValueError(f"merged array replay mismatch: {key}")
    for name, content in reports.items():
        encoding = "utf-8-sig" if name.endswith(".csv") else "utf-8"
        newline = "" if name.endswith(".csv") else None
        with (root / name).open(encoding=encoding, newline=newline) as stream:
            if stream.read() != content:
                raise ValueError(f"merged report replay mismatch: {name}")

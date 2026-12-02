"""Join source-bound saved features to existing learning inputs, without reprojecting history."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.datasets import m1_common_bands as common
from arspectwin.datasets import m1_local_lines as local
from arspectwin.identifiability import m1_analysis_pipeline as files
from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.learn import m1_common_ridge as grouping
from arspectwin.learn.m1_feature_inputs import FeatureInputs, assemble_feature_inputs

SPLITS = ("train", "validation", "test")
COMMON_KEYS = (
    "rate_counts_s",
    "sigma_counts_s",
    "covariance_counts2_s2",
    "valid_mask",
    "feature_status",
    "targets_SI",
    "exposure_s",
    "profile_id",
    "source_physical_groups",
    "frozen_split",
    "eligible_for_model",
    "band_edges_m",
)
LOCAL_KEYS = (
    "common_band_rate_counts_s",
    "common_band_sigma_counts_s",
    "common_band_covariance_counts2_s2",
    "common_band_valid_mask",
    "local_rate_counts_s",
    "local_sigma_counts_s",
    "local_covariance_counts2_s2",
    "common_local_covariance_counts2_s2",
    "local_valid_mask",
    "targets_SI",
    "exposure_s",
    "profile_id",
    "source_physical_groups",
    "frozen_split",
    "eligible_for_model",
    "common_eligible_for_model",
    "source_dataset_index",
    "source_sample_index",
)
LOCAL_PROTOCOL_KEYS = (
    "wavelength_medium",
    "projection_mode",
    "write_fractional_ablation",
    "fwhm_half_width_factor",
    "pixel_half_width_factor",
    "core_fraction",
    "side_inner_factor",
    "side_outer_factor",
    "pixel_covariance_policy",
    "figure_line_index",
)


def saved_payload(root: Path, kind: str) -> dict[str, Any]:
    """Hash/metadata admission, not another numerical feature extraction."""
    module = common if kind == "common" else local if kind == "local" else None
    if module is None:
        raise ValueError("common or local feature kind required")
    state = (
        common.inspect_common_bands(root) if kind == "common" else local.inspect_local_lines(root)
    )
    if state["status"] != "completed":
        raise ValueError(
            "completed saved feature package required; failed slots remain in its data"
        )
    payload = files._read(root / module.MANIFEST)
    if payload["method"] != module.METHOD:
        raise ValueError("unexpected saved feature method")
    check_sources(payload["source_bindings"])
    return payload


def load_saved_common(directory: str | Path) -> common.CommonBandDataset:
    root = files._resolve(Path(directory).absolute())
    payload = saved_payload(root, "common")
    with np.load(root / common.ARRAYS, allow_pickle=False) as saved:
        arrays = {k: saved[k].copy() for k in COMMON_KEYS}
    return common.CommonBandDataset(payload, arrays, {})


def load_saved_local(directory: str | Path) -> local.LocalLineDataset:
    root = files._resolve(Path(directory).absolute())
    payload = saved_payload(root, "local")
    with np.load(root / local.ARRAYS, allow_pickle=False) as saved:
        arrays = {k: saved[k].copy() for k in LOCAL_KEYS}
    return local.LocalLineDataset(payload, arrays, {}, {})


def join_learning_inputs(
    common_datasets: list[common.CommonBandDataset],
    common_directories: list[Path],
    context_ids: list[str],
    local_datasets: list[local.LocalLineDataset],
) -> FeatureInputs:
    """Reuses the existing group/duplicate and input whitelist algorithms; no learned statistics."""
    if not local_datasets or len(common_datasets) != len(common_directories):
        raise ValueError("nonempty aligned common/local inventories required")
    directory_names = [str(p.resolve()) for p in common_directories]
    parent_names = [
        str(Path(p).resolve())
        for d in local_datasets
        for p in d.payload["config"]["source_common_band_directories"]
    ]
    if parent_names != directory_names or len(set(directory_names)) != len(directory_names):
        raise ValueError("exact ordered local-to-common source mapping required")
    first = local_datasets[0].payload
    for parent in local_datasets:
        for key in ("catalog", "feature_names", "feature_units", "target_names", "target_units"):
            if parent.payload[key] != first[key]:
                raise ValueError("saved local catalog/feature/unit mismatch")
        if any(parent.payload["config"][k] != first["config"][k] for k in LOCAL_PROTOCOL_KEYS):
            raise ValueError("saved local geometry/protocol mismatch")
    cohort = grouping.assemble_inputs(common_datasets, context_ids)
    merged: dict[str, Any] = {}
    # Common arrays/metadata come from the exact original source ordering and existing grouping API.
    renamed = dict(
        rate_counts_s="common_band_rate_counts_s",
        sigma_counts_s="common_band_sigma_counts_s",
        covariance_counts2_s2="common_band_covariance_counts2_s2",
        valid_mask="common_band_valid_mask",
    )
    merged.update({renamed.get(k, k): v.copy() for k, v in cohort.arrays.items()})
    for key in (
        "local_rate_counts_s",
        "local_sigma_counts_s",
        "local_covariance_counts2_s2",
        "common_local_covariance_counts2_s2",
        "local_valid_mask",
    ):
        merged[key] = np.concatenate([d.arrays[key] for d in local_datasets], axis=0)
    old_rows = []
    offset, source_offset = 0, 0
    for parent in local_datasets:
        a, p = parent.arrays, parent.payload
        n = p["sample_count"]
        if len(p["sample_records"]) != n:
            raise ValueError("saved local row/slot mismatch")
        for original, new in (
            ("common_band_rate_counts_s", "common_band_rate_counts_s"),
            ("common_band_sigma_counts_s", "common_band_sigma_counts_s"),
            ("common_band_covariance_counts2_s2", "common_band_covariance_counts2_s2"),
            ("common_band_valid_mask", "common_band_valid_mask"),
            ("targets_SI", "targets_SI"),
            ("frozen_split", "frozen_split"),
            ("profile_id", "profile_id"),
            ("exposure_s", "exposure_s"),
            ("source_physical_groups", "source_physical_groups"),
        ):
            left, right = a[original], merged[new][offset : offset + n]
            equal_nan = left.dtype.kind in "fc"
            if not np.array_equal(left, right, equal_nan=equal_nan):
                raise ValueError("saved local/common observation or truth identity mismatch")
        if not np.array_equal(
            a["source_dataset_index"] + source_offset,
            merged["source_dataset_index"][offset : offset + n],
        ) or not np.array_equal(
            a["source_sample_index"], merged["source_sample_index"][offset : offset + n]
        ):
            raise ValueError("saved local source row mapping mismatch")
        old_rows.extend(p["sample_records"])
        offset += n
        source_offset += len(p["config"]["source_common_band_directories"])
    if offset != cohort.payload["sample_count"]:
        raise ValueError("local join must preserve every common source slot")
    merged["common_eligible_for_model"] = cohort.arrays["eligible_for_model"].copy()
    complete = merged["local_valid_mask"].all(axis=1)
    successful = np.array([r["status"] in {"sampled", "saturation_limited"} for r in cohort.rows])
    merged["eligible_for_model"] = merged["common_eligible_for_model"] & complete & successful
    rows = []
    for i, (row, old) in enumerate(zip(cohort.rows, old_rows, strict=True)):
        rows.append(
            dict(
                row,
                local_feature_row_status=old["local_feature_row_status"],
                local_valid_feature_count=int(merged["local_valid_mask"][i].sum()),
                common_eligible_for_model=bool(merged["common_eligible_for_model"][i]),
                local_eligible_for_model=bool(merged["eligible_for_model"][i]),
                local_eligibility_reason="eligible"
                if merged["eligible_for_model"][i]
                else "incomplete_local_features"
                if not complete[i]
                else row["baseline_eligibility_reason"],
            )
        )
    payload = dict(
        method="joined_saved_local_and_common_features_with_original_partitions",
        sample_count=offset,
        sample_records=rows,
        cohort=cohort.payload,
        feature_names=first["feature_names"],
        target_names=first["target_names"],
        target_units=first["target_units"],
    )
    view = assemble_feature_inputs(local.LocalLineDataset(payload, merged, {}, {}))
    view.payload.update(
        intake_policy="keep_all_slots_original_partitions_group_balance_training_only",
        normalization_fitted=False,
        model_training_performed=False,
        label_policy="source_bound_simulation_targets_not_inverse_estimates",
        reused_local_row_count=local_datasets[0].payload["sample_count"],
        appended_local_row_count=sum(d.payload["sample_count"] for d in local_datasets[1:]),
        duplicate_row_count=sum(
            r["cross_source_duplicate_of_global_index"] is not None for r in rows
        ),
    )
    return view

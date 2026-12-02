"""Three explicit, paired observation views of the frozen native-feature dataset."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

import numpy as np

from arspectwin.datasets.m1_learning import TARGET_NAMES, TARGET_UNITS
from arspectwin.datasets.m1_local_lines import LocalLineDataset
from arspectwin.learn.m1_common_ridge import Batch, group_weights

InputKind = Literal["common_only", "local_only", "common_plus_local"]
INPUT_KINDS: tuple[InputKind, ...] = ("common_only", "local_only", "common_plus_local")
SPLITS = ("train", "validation", "test")


@dataclass(frozen=True)
class FeatureInputs:
    arrays: dict[str, Any]
    rows: list[dict[str, Any]]
    payload: dict[str, Any]

    def batch(self, kind: InputKind, split: str) -> Batch:
        if kind not in INPUT_KINDS or split not in SPLITS:
            raise ValueError("declared input and frozen partition required")
        a = self.arrays
        selected = a["eligible_for_model"] & (a["frozen_split"] == split)
        return (
            a[kind + "_rate_counts_s"][selected],
            a["exposure_s"][selected],
            a["metadata_SI"][selected],
            a["targets_SI"][selected],
            a["source_physical_groups"][selected],
        )


def assemble_feature_inputs(data: LocalLineDataset) -> FeatureInputs:
    """Whitelist observed counts/s, not expectation, partial or fractional diagnostics.

    One existing complete-local eligibility mask is shared by all arms. The loader
    has already checked provenance and replayed source projections; this boundary
    checks paired identities, partitions and usable values again, without fitting.
    """
    d, p = data.arrays, data.payload
    if p["target_names"] != list(TARGET_NAMES) or p["target_units"] != list(TARGET_UNITS):
        raise ValueError("existing six-target M1 SI convention required")
    rows = [dict(r) for r in p["sample_records"]]
    n = p["sample_count"]
    keys = (
        "targets_SI",
        "exposure_s",
        "metadata_SI",
        "profile_id",
        "source_physical_groups",
        "frozen_split",
        "eligible_for_model",
        "source_dataset_index",
        "source_sample_index",
    )
    a = {k: d[k].copy() for k in keys}
    common, local = d["common_band_rate_counts_s"], d["local_rate_counts_s"]
    if len(rows) != n or any(v.shape[0] != n for v in a.values()):
        raise ValueError("feature slot/array identity mismatch")
    if common.ndim != 2 or local.ndim != 2 or common.shape[0] != n or local.shape[0] != n:
        raise ValueError("observation dimensions mismatch")
    a.update(
        common_only_rate_counts_s=common.copy(),
        local_only_rate_counts_s=local.copy(),
        common_plus_local_rate_counts_s=np.column_stack((common, local)),
    )
    common_cov, local_cov, cross = (
        d[k]
        for k in (
            "common_band_covariance_counts2_s2",
            "local_covariance_counts2_s2",
            "common_local_covariance_counts2_s2",
        )
    )
    nc, nl = common.shape[1], local.shape[1]
    if (
        common_cov.shape != (n, nc, nc)
        or local_cov.shape != (n, nl, nl)
        or cross.shape != (n, nc, nl)
    ):
        raise ValueError("conditional covariance block dimensions mismatch")
    a["joint_covariance_counts2_s2"] = np.concatenate(
        (
            np.concatenate((common_cov, cross), axis=2),
            np.concatenate((cross.transpose(0, 2, 1), local_cov), axis=2),
        ),
        axis=1,
    )
    a["common_valid_mask"], a["local_valid_mask"] = (
        d["common_band_valid_mask"].copy(),
        d["local_valid_mask"].copy(),
    )
    contracts: dict[str, tuple[str, Any]] = {}
    for i, r in enumerate(rows):
        group, split = a["source_physical_groups"][i], a["frozen_split"][i]
        if (
            r["global_sample_index"] != i
            or r["source_physical_group"] != group
            or r["frozen_split"] != split
            or r["profile_id"] != a["profile_id"][i]
            or r["source_dataset_index"] != a["source_dataset_index"][i]
            or r["source_sample_index"] != a["source_sample_index"][i]
            or bool(r["local_eligible_for_model"]) != bool(a["eligible_for_model"][i])
            or split not in SPLITS
            or not group
        ):
            raise ValueError("paired row/array partition identity mismatch")
        if group in contracts and (
            contracts[group][0] != split
            or not np.array_equal(contracts[group][1], a["targets_SI"][i])
        ):
            raise ValueError("same physical group crosses partitions or changes truth")
        contracts[group] = split, a["targets_SI"][i].copy()
        if a["eligible_for_model"][i] and (
            not d["common_eligible_for_model"][i]
            or r["noise_mode"] == "off"
            or not a["common_valid_mask"][i].all()
            or not a["local_valid_mask"][i].all()
            or not np.isfinite(a["common_plus_local_rate_counts_s"][i]).all()
            or not np.isfinite(a["targets_SI"][i]).all()
            or not np.isfinite(a["joint_covariance_counts2_s2"][i]).all()
        ):
            raise ValueError(
                "eligible paired features, covariance and targets must be complete finite"
            )
        r["comparison_eligible_for_model"] = bool(a["eligible_for_model"][i])
    a["train_weight"] = np.zeros(n)
    train = a["eligible_for_model"] & (a["frozen_split"] == "train")
    a["train_weight"][train] = group_weights(a["source_physical_groups"][train])
    counts = {s: int((a["eligible_for_model"] & (a["frozen_split"] == s)).sum()) for s in SPLITS}
    if any(not v for v in counts.values()):
        raise ValueError("each frozen partition needs complete paired observations")
    names = p["cohort"]["feature_names"]
    feature_names = {
        "common_only": names,
        "local_only": p["feature_names"],
        "common_plus_local": names + p["feature_names"],
    }
    payload = dict(
        sample_count=n,
        eligible_row_count=int(a["eligible_for_model"].sum()),
        physical_group_count=len(contracts),
        eligible_split_counts=counts,
        group_split_counts={s: sum(v[0] == s for v in contracts.values()) for s in SPLITS},
        feature_names=feature_names,
        feature_unit="counts/s",
        feature_counts={k: a[k + "_rate_counts_s"].shape[1] for k in INPUT_KINDS},
        target_names=p["target_names"],
        target_units=p["target_units"],
        source_context_id=p["cohort"]["source_context_id"],
        nominal_profiles=p["cohort"]["nominal_profiles"],
        shared_eligibility_policy="existing_complete_local_and_common_noisy_rows",
        diagnostic_expectation_or_fractional_features_used=False,
    )
    return FeatureInputs(a, rows, payload)

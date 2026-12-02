"""Saved native-array views: no forward prediction, optimizer or truth input."""

from __future__ import annotations

from pathlib import Path
from typing import Any, cast

import numpy as np
import yaml

from arspectwin.infer import m1_observation_inputs as packets
from arspectwin.infer import m1_observation_task as task
from arspectwin.infer.m1_native_recovery_bridge import INPUTS, inspect_recovery_bridge
from arspectwin.learn.m1_frozen_predictor import read_json
from arspectwin.learn.m1_native_job_bridge import json_safe


def native_curve(
    edges_m: Any,
    observed_counts: Any,
    sigma_counts: Any,
    fit_mask: Any,
    predictions: dict[str, Any],
) -> dict[str, Any]:
    """Keep every native pixel; display-only weighted residuals preserve invalid gaps."""
    edges, observed, sigma, mask = map(
        np.asarray, (edges_m, observed_counts, sigma_counts, fit_mask)
    )
    if (
        observed.ndim != 1
        or edges.shape != (observed.size + 1,)
        or sigma.shape != observed.shape
        or mask.shape != observed.shape
        or mask.dtype != np.bool_
        or any(np.asarray(p).shape != observed.shape for p in predictions.values())
    ):
        raise ValueError("native display requires aligned arrays and an explicit boolean mask")
    residuals = {}
    for arm, prediction in predictions.items():
        predicted = np.asarray(prediction)
        valid = (
            mask & np.isfinite(observed) & np.isfinite(sigma) & (sigma > 0) & np.isfinite(predicted)
        )
        residual = np.full(observed.shape, np.nan)
        residual[valid] = (predicted[valid] - observed[valid]) / sigma[valid]
        residuals[arm] = residual
    return cast(
        dict[str, Any],
        json_safe(
            dict(
                pixel_edges_m=edges,
                observed_counts=observed,
                sigma_counts=sigma,
                fit_mask=mask,
                predicted_counts=predictions,
                weighted_residual=residuals,
            )
        ),
    )


def snapshot_native_results(directory: Path) -> dict[str, Any]:
    """Decode only bound observables and saved fitted counts, never replay the model."""
    state = inspect_recovery_bridge(directory)
    inputs = read_json(directory / INPUTS)
    packet = packets.load_observation_packet(directory / "packet")
    request = task.ObservationTaskRequest.model_validate(
        yaml.safe_load((directory / "request.yaml").read_text("utf-8"))
    )
    physical = directory / "task"
    rows = (
        read_json(physical / task.RESULT)["sample_records"]
        if (physical / task.RESULT).is_file()
        else []
    )
    predictions, masks = {}, None
    if (physical / "results.npz").is_file():
        with np.load(physical / "results.npz", allow_pickle=False) as raw:
            fitted, masks = raw["predicted_counts"].copy(), raw["fit_mask"].copy()
            arm_ids, ids = raw["arm_id"].tolist(), raw["observation_id"].tolist()
        if ids != [r.observation_id for r in packet.manifest.records] or arm_ids != list(
            request.fit_arms
        ):
            raise ValueError("saved fitted array observation/arm alignment mismatch")
        if fitted.shape != (len(arm_ids), len(ids), packet.arrays["pixel_centers_m"].size):
            raise ValueError("saved fitted native pixel dimensions mismatch")
        predictions = {arm: fitted[i] for i, arm in enumerate(arm_ids)}
    x = packet.arrays["pixel_centers_m"]
    lo, hi = request.fit_wavelength_bounds_m
    geometry = (x >= lo) & (x < hi)
    observations, curves = [], []
    for i, identity in enumerate(inputs["identity_records"]):
        record = packet.manifest.records[i]
        if (
            identity["packet_index"] != i
            or identity["packet_observation_id"] != record.observation_id
        ):
            raise ValueError("native view identity mapping mismatch")
        observations.append(
            dict(identity, packet_status=record.status, block_reason=record.error_message)
        )
        mask = packet.arrays["usable_mask"][i] & geometry if masks is None else masks[i]
        curve = native_curve(
            packet.arrays["pixel_edges_m"],
            packet.arrays["observed_counts"][i],
            packet.arrays["sigma_counts"][i],
            mask,
            {arm: values[i] for arm, values in predictions.items()},
        )
        curves.append(
            dict(
                curve,
                observation_id=identity["learning_observation_id"],
                packet_observation_id=record.observation_id,
            )
        )
    inspect_recovery_bridge(directory)
    return dict(
        status=state["status"],
        observations=observations,
        physical_records=rows,
        curves=curves,
        fit_wavelength_bounds_m=list(request.fit_wavelength_bounds_m),
        target_names=list(task.TARGET_NAMES),
        target_units=list(task.TARGET_UNITS),
    )

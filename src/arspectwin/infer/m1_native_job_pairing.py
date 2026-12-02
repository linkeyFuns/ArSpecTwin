"""Hash-only same-native-observation export of already saved learning/physics rows."""

from __future__ import annotations

import csv
import io
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.infer import m1_observation_inputs as packets
from arspectwin.infer import m1_observation_task as task
from arspectwin.infer.m1_native_recovery_bridge import (
    INPUTS,
    inspect_recovery_bridge,
    observation_digest,
    real_path,
)
from arspectwin.learn.m1_frozen_predictor import canonical, merge_sources, pin, read_json
from arspectwin.learn.m1_native_feature_adapter import NativeObservation
from arspectwin.learn.m1_native_job_bridge import METHOD as LEARNING_METHOD


def join_saved_rows(
    identities: list[dict[str, Any]],
    physical: list[dict[str, Any]],
    learning: list[dict[str, Any]],
    model_ids: list[str],
    fit_arms: list[str],
) -> list[dict[str, Any]]:
    """One-to-one identity join, never a nearest-match or case/truth-parameter join."""
    fits = {(r["observation_id"], r["arm"]): r for r in physical}
    selected_ids = {r["learning_observation_id"] for r in identities}
    selected = [r for r in learning if r["observation_id"] in selected_ids]
    models = {(r["observation_id"], r["model_id"]): r for r in selected}
    expected_fits = {(r["packet_observation_id"], arm) for r in identities for arm in fit_arms}
    expected_models = {(r["learning_observation_id"], arm) for r in identities for arm in model_ids}
    if (
        len(fits) != len(physical)
        or set(fits) != expected_fits
        or len(models) != len(selected)
        or set(models) != expected_models
    ):
        raise ValueError("exact complete unique learning/physical observation inventory required")
    rows = []
    for identity in identities:
        base = dict(
            observation_id=identity["learning_observation_id"],
            packet_observation_id=identity["packet_observation_id"],
            observable_sha256=identity["observable_sha256"],
        )
        for arm in fit_arms:
            result = fits[(identity["packet_observation_id"], arm)]
            if result["observation_index"] != identity["packet_index"]:
                raise ValueError("physical observation index differs from identity map")
            values = result["estimated_physical"]
            if values is not None and (len(values) != 6 or not np.isfinite(values).all()):
                raise ValueError("saved physical estimates require six finite SI values or null")
            for i, (name, unit) in enumerate(
                zip(task.TARGET_NAMES, task.TARGET_UNITS, strict=True)
            ):
                rows.append(
                    dict(
                        base,
                        method_kind="physical",
                        method_id=arm,
                        status=result["status"],
                        name=name,
                        unit_SI=unit,
                        value_SI=None if values is None else values[i],
                        is_fixed=arm == "fixed_shapes" and i >= 4,
                        warnings=[],
                        best_on_boundary=result.get("best_on_boundary"),
                        inconsistent_solutions=result.get("inconsistent_solutions"),
                        error_message=result.get("error_message"),
                    )
                )
        for arm in model_ids:
            result = models[(identity["learning_observation_id"], arm)]
            parameters = result["parameters"]
            if (
                len(parameters) != 6
                or [p["name"] for p in parameters] != list(task.TARGET_NAMES)
                or [p["unit_SI"] for p in parameters] != list(task.TARGET_UNITS)
                or any(
                    p["value_SI"] is not None and not np.isfinite(p["value_SI"]) for p in parameters
                )
            ):
                raise ValueError("saved learning parameter SI contract mismatch")
            for p in parameters:
                rows.append(
                    dict(
                        base,
                        method_kind="learning",
                        method_id=arm,
                        status=result["status"],
                        name=p["name"],
                        unit_SI=p["unit_SI"],
                        value_SI=p["value_SI"],
                        is_fixed=False,
                        warnings=result.get("warnings", []),
                        best_on_boundary=None,
                        inconsistent_solutions=None,
                        error_message=result.get("error"),
                    )
                )
    return rows


def export_native_pairing(
    recovery_directory: str | Path, learning_directory: str | Path, output: str | Path
) -> dict[str, Any]:
    recovery, learning, root = (
        real_path(p) for p in (recovery_directory, learning_directory, output)
    )
    workspace = Path(__file__).resolve().parents[3]
    protected = [
        recovery,
        learning,
        *(workspace / n for n in ("src", "tests", "configs", "workflows", "data", "docs")),
    ]
    if any(root.is_relative_to(p) or p.is_relative_to(root) for p in protected):
        raise ValueError("independent pairing output required")
    if root.exists():
        raise FileExistsError("refusing to overwrite native pairing")
    state = inspect_recovery_bridge(recovery)
    if not state["status"].startswith("completed"):
        raise ValueError("completed physical task required; failures remain in its saved state")
    inputs = read_json(recovery / INPUTS)
    frozen = read_json(learning / "bridge.manifest.json")
    if frozen["method"] != LEARNING_METHOD or not frozen["status"].startswith("completed"):
        raise ValueError("completed saved native-job learning bridge required")
    sources = [*inputs["source_bindings"], *frozen["source_bindings"]]
    for relative, digest in frozen["output_hashes"].items():
        path = (learning / relative).resolve()
        if not path.is_relative_to(learning) or Path(relative).is_absolute():
            raise ValueError("saved learning output path escape")
        sources.append(dict(path=str(path), sha256=digest, role="saved_learning_output"))
    packets.check_sources(sources)
    origin = Path(inputs["source_job_directory"])
    original_array = str(origin / "outputs/m1-operating-sweep.npz")
    original_hash = next(
        r["sha256"] for r in inputs["source_bindings"] if r["path"] == original_array
    )
    if not any(
        r["path"] == original_array and r["sha256"] == original_hash
        for r in frozen["source_bindings"]
    ):
        raise ValueError("learning/physical source native NPZ hash mismatch")
    index = read_json(learning / "observation-index.json")["records"]
    for identity in inputs["identity_records"]:
        matches = [r for r in index if r["observation_id"] == identity["learning_observation_id"]]
        if len(matches) != 1 or any(
            matches[0][key] != identity[key]
            for key in (
                "source_job_directory",
                "source_sample_index",
                "case_id",
                "case_index",
                "profile_id",
                "noise_mode",
                "source_status",
                "exposure_s",
            )
        ):
            raise ValueError("saved learning metadata does not identify the same native row")
    packet = packets.load_observation_packet(recovery / "task")
    for i, identity in enumerate(inputs["identity_records"]):
        o = NativeObservation(
            schema_version="1.0.0",
            source_kind="simulation_development",
            observation_id=identity["learning_observation_id"],
            **inputs["observable_contract"],
            pixel_edges_m=tuple(packet.arrays["pixel_edges_m"]),
            pixel_centers_m=tuple(packet.arrays["pixel_centers_m"]),
            observed_counts=tuple(packet.arrays["observed_counts"][i]),
            sigma_counts=tuple(packet.arrays["sigma_counts"][i]),
            usable_mask=tuple(packet.arrays["usable_mask"][i].tolist()),
            exposure_s=float(packet.arrays["exposure_s"][i]),
            noise_mode=identity["noise_mode"],
            source_status=identity["source_status"],
        )
        if (
            i != identity["packet_index"]
            or packet.manifest.records[i].observation_id != identity["packet_observation_id"]
            or observation_digest(o) != identity["observable_sha256"]
        ):
            raise ValueError("copied physical observation differs from original native fingerprint")
    result = read_json(recovery / "task" / task.RESULT)
    cfg = read_json(recovery / "task" / task.SPEC)["request"]
    rows = join_saved_rows(
        inputs["identity_records"],
        result["sample_records"],
        read_json(learning / "predictions.json")["records"],
        inputs["model_ids"],
        cfg["fit_arms"],
    )
    sources += [
        pin(learning / "bridge.manifest.json"),
        pin(recovery / INPUTS),
        pin(recovery / "job.state.json"),
        pin(recovery / "task" / task.STATE),
        pin(Path(__file__)),
        *(
            dict(path=str(recovery / "task" / p), sha256=h, role="saved_physical_output")
            for p, h in state["physical_task_state"]["output_hashes"].items()
        ),
    ]
    sources = merge_sources(sources)
    packets.check_sources(sources)
    root.mkdir(parents=True, exist_ok=False)
    (root / "paired-parameters.json").write_bytes(
        canonical(dict(records=rows, identities=inputs["identity_records"]))
    )
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    (root / "paired-parameters-SI.csv").write_text(stream.getvalue(), "utf-8")
    counts = dict(
        observation_count=len(inputs["identity_records"]),
        physical_arm_slot_count=len(result["sample_records"]),
        learning_model_slot_count=len(inputs["identity_records"]) * len(inputs["model_ids"]),
        parameter_row_count=len(rows),
        new_cpu_propagation_count=0,
        new_optimizer_attempt_count=0,
        new_prediction_evaluation_count=0,
        new_training_count=0,
    )
    for lang in ("zh", "en"):
        zh = lang == "zh"
        content = [
            "# 同一原生光谱的学习／物理结果"
            if zh
            else "# Learning/physics results for the same native spectra",
            "",
            str(counts),
            "",
            "按来源NPZ哈希、行号、曝光、掩码和观测内容指纹关联，不重新计算。"
            if zh
            else (
                "Joined by source NPZ hash, row identity, exposure, mask and observable "
                "byte fingerprint; no recomputation."
            ),
            "",
            "激发温度不是电子温度；柱密度单位为m^-2。fixed_shapes最后两项是设定值。"
            if zh
            else (
                "Excitation temperature is not electron temperature; column density is m^-2. "
                "Last two fixed_shapes entries are constants."
            ),
            "",
            "此表不是等先验性能排名，不计算真值误差、后验或置信区间。收敛／边界与范围警告原样保留。"
            if zh
            else (
                "Not an equal-prior ranking: no target errors, posteriors or confidence intervals. "
                "Convergence/boundary states and range warnings are retained."
            ),
            "",
            "[SI CSV](paired-parameters-SI.csv) / [JSON](paired-parameters.json)",
            "",
        ]
        (root / f"pairing.{lang}.md").write_text("\n".join(content), "utf-8")
    packets.check_sources(sources)
    manifest = dict(
        schema_version="1.0.0",
        method="hash_bound_same_native_observation_pairing",
        status="completed",
        counts=counts,
        source_bindings=sources,
        output_hashes={p.name: pin(p)["sha256"] for p in root.iterdir()},
    )
    (root / "pairing.manifest.json").write_bytes(canonical(manifest))
    return dict(status="completed", counts=counts)

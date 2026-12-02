"""Saved-fit comparison using native dataset identity, with no observation truth arrays.

The historical comparison formatters and objective replay are reused unchanged.
Only the provenance join is new: native sample index + profile + frozen partition.
"""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic import file_sha256
from arspectwin.datasets import m1_instrument as native
from arspectwin.infer import m1_observation_comparison as comparison
from arspectwin.infer import m1_observation_inputs as packets
from arspectwin.infer import m1_observation_task as task
from arspectwin.simulate import m1_predeclared_batch as batch
from arspectwin.simulate import m1_shared_design as shared
from arspectwin.simulate.m1_simulation_job import _canonical

METHOD = "saved_native_dataset_group_fit_comparison_without_truth_or_refitting"


def _read(path: Path) -> dict[str, Any]:
    value: Any = json.loads(path.read_bytes())
    if not isinstance(value, dict):
        raise ValueError("native comparison JSON mapping required")
    return value


def associate_observation(
    manifest: dict[str, Any],
    partitions: list[dict[str, Any]],
    selection: dict[str, Any],
    observation: dict[str, Any],
) -> dict[str, Any]:
    """Read grouping/status metadata only; no case truth or historical arm fields."""
    index = observation["source_global_index"]
    rows = [r for r in manifest["sample_records"] if r["sample_index"] == index]
    splits = [r for r in partitions if r["sample_index"] == index]
    if len(rows) != 1 or len(splits) != 1:
        raise ValueError("unique native sample and frozen partition index required")
    row, split = rows[0], splits[0]
    if (
        row["noise_mode"] != "shot_read"
        or observation["source_profile_id"] != row["profile_id"]
        or observation["source_split"] != split["split"]
        or any(
            row[k] != selection[k] or split[k] != row[k]
            for k in ("profile_id", "case_id", "source_physical_group")
        )
        or split["split"] != selection["split"]
    ):
        raise ValueError("native observation/frozen selection identity mismatch")
    return dict(
        source_physical_group=row["source_physical_group"],
        source_split=split["split"],
        sample_index=index,
        profile_id=row["profile_id"],
        case_id=row["case_id"],
        upstream_status=row["status"],
    )


def saved_arm(
    record: dict[str, Any],
    predicted: Any,
    observed: Any,
    sigma: Any,
    mask: Any,
) -> dict[str, Any]:
    """Replay saved masked objective; do not fit, draw noise or evaluate a forward model."""
    valid = mask & np.isfinite(predicted) & np.isfinite(observed) & np.isfinite(sigma) & (sigma > 0)
    residual = np.full_like(observed, np.nan, dtype=np.float64)
    residual[valid] = (predicted[valid] - observed[valid]) / sigma[valid]
    arm = dict(
        record=record,
        weighted_residual=residual,
        parameter_is_fixed=[False] * 4 + [record["arm"] == "fixed_shapes"] * 2,
    )
    return dict(
        summary=comparison.summarize_arm(arm),
        weighted_residual=residual,
        predicted_counts=predicted,
    )


def collect_native_batch(
    batch_directory: str | Path,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Integrity-check saved results once and retain every declared fit-arm slot."""
    parent = Path(batch_directory).resolve()
    batch.inspect_batch(parent)
    plan, queue = _read(parent / batch.PLAN), _read(parent / batch.QUEUE)
    dataset_path = parent / "simulation/dataset" / native.MANIFEST
    manifest = _read(dataset_path)
    partitions_path = parent / "simulation" / shared.PARTITIONS
    partitions = _read(partitions_path)["rows"]
    selections = {(s["case_id"], s["profile_id"]): s for s in plan["selections"]}
    if len(queue["records"]) != len(selections):
        raise ValueError("complete declared native task inventory required")
    sources: dict[str, str] = {}

    def pin(path: Path, expected: str | None = None) -> None:
        digest = file_sha256(path)
        key = str(path.resolve())
        if any(p.is_symlink() for p in (path, *path.parents)) or (expected and digest != expected):
            raise ValueError("native comparison input hash mismatch")
        if key in sources and sources[key] != digest:
            raise ValueError("inconsistent native comparison identity")
        sources[key] = digest

    for path in (
        parent / batch.PLAN,
        parent / batch.STATE,
        parent / batch.QUEUE,
        dataset_path,
        partitions_path,
        Path(__file__),
        Path(comparison.__file__),
    ):
        pin(path)
    repository = Path(__file__).resolve().parents[3]
    for relative in (
        "workflows/report_native_batch_comparison.py",
        "tests/test_m1_native_batch_comparison.py",
    ):
        pin(repository / relative)
    summaries, spectra, configs, associations = [], [], [], []
    seen = set()
    for item in queue["records"]:
        key = item["case_id"], item["profile_id"]
        if key not in selections or key in seen:
            raise ValueError("unique declared native task required")
        seen.add(key)
        selection = selections[key]
        if "task_directory" not in item:
            raise ValueError(
                "missing preparation task path; preserve source queue and inspect error"
            )
        root = Path(item["task_directory"]).resolve()
        if not root.is_relative_to(parent / "tasks"):
            raise ValueError("native task does not belong to batch")
        state = task.inspect_observation_task(root)
        spec = _read(root / task.SPEC)
        packets.check_sources(spec["source_bindings"])
        config = task.ObservationTaskRequest.model_validate(spec["request"])
        packet = packets.load_observation_packet(root)
        if (
            len(packet.manifest.records) != 1
            or packet.manifest.source_kind != "simulation_development"
        ):
            raise ValueError("one simulation observation required per native task")
        source_manifests = [
            b.path for b in packet.manifest.source_bindings if b.role == "source_manifest"
        ]
        if source_manifests != [dataset_path]:
            raise ValueError("packet must refer to actual native dataset manifest")
        observation = packet.manifest.records[0].model_dump(mode="json")
        association = associate_observation(manifest, partitions, selection, observation)
        associations.append(association)
        instrument = task._load_instrument(config.instrument_config)
        geometry = task._geometry(config, packet, instrument)
        model_record = next(
            p for p in plan["shared_design"]["profiles"] if p["profile_id"] == item["profile_id"]
        )
        if (
            file_sha256(config.instrument_config)
            != model_record["instrument"]["instrument_config_sha256"]
        ):
            raise ValueError("fit instrument differs from native design")
        configs.append(config.model_dump(mode="json"))
        # One saved-result integrity/replay per completed task; supplied saved
        # continuum corners make this replay CPU-free and optimizer-free.
        if state["status"].startswith("completed"):
            task.validate_observation_task(root)
        if (root / task.RESULT).exists():
            result = _read(root / task.RESULT)
            records = result["sample_records"]
            if [r["arm"] for r in records] != list(config.fit_arms):
                raise ValueError("all declared fit-arm slots required")
            with np.load(root / "results.npz", allow_pickle=False) as arrays:
                predictions = arrays["predicted_counts"].copy()
                mask = arrays["fit_mask"][0].copy()
            if predictions.shape != (len(config.fit_arms), 1, len(geometry)):
                raise ValueError("saved prediction/native pixel inventory mismatch")
        else:
            records = task._empty_records(config, packet)
            for record in records:
                record.update(
                    status="not_run",
                    error_message="No saved fit result; task status: " + state["status"],
                )
            predictions = np.full((len(config.fit_arms), 1, len(geometry)), np.nan)
            mask = packet.arrays["usable_mask"][0] & geometry
        arms, plotted = {}, {}
        for ai, record in enumerate(records):
            arm = saved_arm(
                record,
                predictions[ai, 0],
                packet.arrays["observed_counts"][0],
                packet.arrays["sigma_counts"][0],
                mask,
            )
            arms[record["arm"]] = arm["summary"]
            plotted[record["arm"]] = dict(
                predicted_counts=arm["predicted_counts"], weighted_residual=arm["weighted_residual"]
            )
        admission = (
            _read(root / task.ADMISSION)
            if (root / task.ADMISSION).exists()
            else dict(status="not_run")
        )
        summaries.append(
            dict(
                task_directory=str(root),
                task_id=config.task_id,
                status=state["status"],
                observation=observation,
                association=association,
                native_pixel_count=len(geometry),
                exposure_s=float(packet.arrays["exposure_s"][0]),
                arms=arms,
                backend_admission=admission,
                duration_s=state["duration_s"],
                cpu_count_complete=state["cpu_count_complete"],
                new_cpu_propagation_count=state["new_cpu_propagation_count"],
                optimizer_attempt_count=state["optimizer_attempt_count"],
                new_noise_draw_count=state["new_noise_draw_count"],
            )
        )
        spectra.append(
            dict(
                pixel_centers_m=packet.arrays["pixel_centers_m"],
                pixel_edges_m=packet.arrays["pixel_edges_m"],
                observed_counts=packet.arrays["observed_counts"][0],
                exposure_s=float(packet.arrays["exposure_s"][0]),
                arms=plotted,
            )
        )
        for name in (task.STATE, *state["output_hashes"]):
            pin(root / name)
        for b in spec["source_bindings"]:
            pin(Path(b["path"]), b["sha256"])
    if len({(a["source_physical_group"], a["source_split"]) for a in associations}) != 1:
        raise ValueError("paired native tasks must share frozen group and split")
    payload = dict(
        schema_version="1.0.0",
        method=METHOD,
        batch_directory=str(parent),
        source_physical_group=associations[0]["source_physical_group"],
        source_split=associations[0]["source_split"],
        shared_protocol=comparison.common_protocol(configs),
        tasks=summaries,
        target_names=list(task.TARGET_NAMES),
        target_units=list(task.TARGET_UNITS),
        truth_policy="no_native_truth_array_access_no_truth_scoring_no_refit",
        report_cpu_propagation_count=0,
        report_optimizer_attempt_count=0,
        report_noise_draw_count=0,
        diagnostic_policy="chi_square_per_valid_pixel_is_not_reduced_chi_square_or_accuracy",
        source_bindings=[
            dict(path=p, sha256=h, role="native_comparison_input")
            for p, h in sorted(sources.items())
        ],
    )
    packets.check_sources(payload["source_bindings"])
    return payload, spectra


def _csv(payload: dict[str, Any]) -> bytes:
    stream = io.StringIO(newline="")
    fields = [
        "profile_id",
        "arm",
        "status",
        "fit_pixel_count",
        "data_chi_square",
        "data_chi_square_per_valid_pixel",
        "weighted_residual_rms",
        "best_on_boundary",
        "inconsistent_solutions",
        *task.TARGET_NAMES,
    ]
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for item in payload["tasks"]:
        for name, arm in item["arms"].items():
            record = arm["record"]
            row = {
                k: record.get(k)
                for k in (
                    "status",
                    "fit_pixel_count",
                    "data_chi_square",
                    "best_on_boundary",
                    "inconsistent_solutions",
                )
            }
            row.update(
                profile_id=item["observation"]["source_profile_id"],
                arm=name,
                data_chi_square_per_valid_pixel=arm["data_chi_square_per_valid_pixel"],
                weighted_residual_rms=arm["weighted_residual_rms"],
            )
            row.update(
                zip(task.TARGET_NAMES, record["estimated_physical"] or [None] * 6, strict=True)
            )
            writer.writerow(row)
    return stream.getvalue().encode("utf-8-sig")


def write_native_comparison(batch_directory: str | Path, directory: str | Path) -> Path:
    parent = Path(batch_directory).resolve()
    requested = Path(directory).absolute()
    if any(p.is_symlink() for p in (requested, *requested.parents)):
        raise ValueError("comparison output symlink forbidden")
    root = requested.resolve()
    if root.exists():
        raise FileExistsError("refusing to overwrite native comparison")
    if root.is_relative_to(parent) or parent.is_relative_to(root):
        raise ValueError("comparison must remain outside native batch")
    payload, spectra = collect_native_batch(parent)
    if any(Path(b["path"]).is_relative_to(root) for b in payload["source_bindings"]):
        raise ValueError("comparison destination contains an input")
    root.mkdir(parents=True, exist_ok=False)
    comparison._plot(root, payload, spectra)
    for zh, suffix in ((True, "zh"), (False, "en")):
        (root / f"comparison.{suffix}.md").write_text(
            comparison._report(payload, zh), encoding="utf-8"
        )
    (root / "native-fit-summary-SI.csv").write_bytes(_csv(payload))
    packets.check_sources(payload["source_bindings"])
    payload["output_hashes"] = {p.name: file_sha256(p) for p in sorted(root.iterdir())}
    (root / "comparison.manifest.json").write_bytes(_canonical(payload) + b"\n")
    return root

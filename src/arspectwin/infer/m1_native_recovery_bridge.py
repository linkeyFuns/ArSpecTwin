"""Additive saved-job adapter to run-once, truth-free native-count recovery."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field

from arspectwin.infer import m1_observation_inputs as packets
from arspectwin.infer import m1_observation_task as task
from arspectwin.instrument import load_general_spectrometer_config
from arspectwin.learn.m1_frozen_predictor import canonical, merge_sources, pin, read_json
from arspectwin.learn.m1_native_feature_adapter import NativeObservation
from arspectwin.learn.m1_native_job_bridge import NativeJob, NativeJobBridge, read_native_job
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_simulation_job import _write_state

METHOD = "saved_native_job_to_truth_free_physical_recovery"
INPUTS = "native-recovery.inputs.json"
STATE = "job.state.json"
PATH_FIELDS = ("instrument_config", "atomic_snapshot", "line_selection", "preview_config")


def real_path(value: str | Path) -> Path:
    path = Path(value).absolute()
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError("native recovery paths cannot use symlinks")
    return path.resolve()


class RecoveryBridgeConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    bridge_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
    native_bridge_config: Path
    recovery_presets: dict[str, Path] = Field(min_length=1)


def observation_digest(o: NativeObservation) -> str:
    """Canonical little-endian bytes; no JSON rounding of native observables."""
    digest = hashlib.sha256(
        canonical(
            dict(
                schema_version="1.0.0",
                profile_id=o.profile_id,
                instrument_config_sha256=o.instrument_config_sha256,
                wavelength_medium=o.wavelength_medium,
                count_definition=o.count_definition,
            )
        )
    )
    for name in (
        "pixel_edges_m",
        "pixel_centers_m",
        "observed_counts",
        "sigma_counts",
        "usable_mask",
        "exposure_s",
    ):
        values = np.asarray(getattr(o, name), dtype="u1" if name == "usable_mask" else "<f8")
        digest.update(canonical(dict(name=name, shape=list(values.shape), dtype=values.dtype.str)))
        digest.update(values.tobytes(order="C"))
    return "sha256:" + digest.hexdigest()


def packet_arrays(job: NativeJob) -> dict[str, Any]:
    first = job.observations[0]
    for o in job.observations:
        if (
            o.pixel_edges_m != first.pixel_edges_m
            or o.pixel_centers_m != first.pixel_centers_m
            or o.wavelength_medium != first.wavelength_medium
        ):
            raise ValueError("one packet requires exact common native geometry/medium")
    return dict(
        pixel_edges_m=np.asarray(first.pixel_edges_m, dtype=np.float64),
        pixel_centers_m=np.asarray(first.pixel_centers_m, dtype=np.float64),
        observed_counts=np.asarray([o.observed_counts for o in job.observations], dtype=np.float64),
        sigma_counts=np.asarray([o.sigma_counts for o in job.observations], dtype=np.float64),
        usable_mask=np.asarray([o.usable_mask for o in job.observations], dtype=np.bool_),
        exposure_s=np.asarray([o.exposure_s for o in job.observations], dtype=np.float64),
    )


def _identities(job: NativeJob) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    identities, records = [], []
    for i, (o, source) in enumerate(zip(job.observations, job.records, strict=True)):
        reason = (
            "failed_upstream"
            if o.source_status not in {"sampled", "saturation_limited"}
            else "excluded_noise_off"
            if o.noise_mode == "off"
            else None
        )
        # Short stable identity avoids the physical packet's colon/length restrictions.
        identifier = "native-" + hashlib.sha256(o.observation_id.encode("utf-8")).hexdigest()[:40]
        identities.append(
            dict(
                source,
                learning_observation_id=o.observation_id,
                packet_observation_id=identifier,
                packet_index=i,
                observable_sha256=observation_digest(o),
                recovery_eligibility_reason=reason,
            )
        )
        records.append(
            dict(
                observation_id=identifier,
                status="ready" if reason is None else "blocked",
                source_status=o.source_status,
                error_message=reason,
                source_global_index=i,
                source_profile_id=job.profile_id,
                source_split="new_saved_job_development",
            )
        )
    if len({r["observation_id"] for r in records}) != len(records):
        raise ValueError("packet observation identity collision")
    return identities, records


def _request(preset: Path, job: NativeJob, root: Path) -> task.ObservationTaskRequest:
    cfg = task.ObservationTaskRequest.model_validate(yaml.safe_load(preset.read_text("utf-8")))
    cfg = cfg.model_copy(
        update={name: (preset.parent / getattr(cfg, name)).resolve() for name in PATH_FIELDS}
    )
    loaded = load_general_spectrometer_config(cfg.instrument_config)
    first = job.observations[0]
    if (
        loaded.file_hash != first.instrument_config_sha256
        or loaded.model.wavelength_medium.value != first.wavelength_medium
        or not np.array_equal(loaded.model.pixel_edges_m, first.pixel_edges_m)
    ):
        raise ValueError("recovery preset and native job instrument/medium/edges mismatch")
    for name in ("atomic_snapshot", "line_selection", "preview_config"):
        bound = pin(getattr(cfg, name))
        if not any(
            r["role"] == name and r["path"] == bound["path"] and r["sha256"] == bound["sha256"]
            for r in job.sources
        ):
            raise ValueError("recovery preset differs from saved physical recipe: " + name)
    identifier = "native-recovery-" + hashlib.sha256(str(root).encode("utf-8")).hexdigest()[:32]
    return cfg.model_copy(update=dict(task_id=identifier, observation_directory=root / "packet"))


def _budget(
    cfg: task.ObservationTaskRequest, arrays: dict[str, Any], records: list[dict[str, Any]]
) -> dict[str, Any]:
    ready = [i for i, r in enumerate(records) if r["status"] == "ready"]
    exposures = {
        float(arrays["exposure_s"][i])
        for i in ready
        if np.isfinite(arrays["exposure_s"][i]) and arrays["exposure_s"][i] > 0
    }
    return dict(
        maximum_optimizer_attempt_count=len(ready)
        * len(cfg.fit_arms)
        * len(cfg.initial_bound_fractions),
        declared_probe_count=len(task._probes(cfg)),
        ready_exposure_count=len(exposures),
        maximum_successful_build_cpu_propagation_count=4 + len(exposures) * len(task._probes(cfg)),
        cpu_policy=(
            "existing four continuum corners plus declared start/fixed-shape CPU probes; "
            "partial build count may be unknown"
        ),
        new_training_requested=False,
        new_noise_requested=False,
    )


def _write(path: Path, value: Any) -> None:
    path.write_bytes(canonical(value))


def _state(root: Path, state: dict[str, Any]) -> None:
    _write_state(root, state)


class NativeRecoveryBridge:
    def __init__(self, config: str | Path):
        self.path = real_path(config)
        self.config = RecoveryBridgeConfig.model_validate(
            yaml.safe_load(self.path.read_text("utf-8"))
        )
        self.presets = {
            key: (self.path.parent / value).resolve()
            for key, value in self.config.recovery_presets.items()
        }
        self.native = NativeJobBridge(
            (self.path.parent / self.config.native_bridge_config).resolve()
        )
        workspace = Path(__file__).resolve().parents[3]
        self.sources = merge_sources(
            [
                *self.native.sources,
                pin(self.path),
                *(pin(p) for p in self.presets.values()),
                pin(Path(__file__)),
                pin(workspace / "workflows/recover_native_job.py"),
            ]
        )
        packets.check_sources(self.sources)

    def prepare(self, job_directory: str | Path, output: str | Path) -> dict[str, Any]:
        """Hash admission, exact observable copy and prior-only task submission; zero physics."""
        origin, root = real_path(job_directory), real_path(output)
        workspace = Path(__file__).resolve().parents[3]
        protected = [
            origin,
            *(workspace / n for n in ("src", "tests", "configs", "workflows", "data", "docs")),
            *(Path(r["path"]) for r in self.sources),
        ]
        protected += [
            Path(value)
            for owner, names in (
                (self.native.predictors, ("root", "intake_root")),
                (self.native.catalog, ("common_root", "local_root")),
            )
            for name in names
            if (value := getattr(owner, name, None)) is not None
        ]
        if any(root.is_relative_to(p) or p.is_relative_to(root) for p in protected):
            raise ValueError("independent recovery bridge output required")
        packets.check_sources(self.sources)
        root.mkdir(parents=True, exist_ok=False)
        state: dict[str, Any] = dict(
            schema_version="1.0.0",
            method=METHOD,
            directory=str(root),
            source_job_directory=str(origin),
            status="preparing",
            error=None,
            created_utc=datetime.now(UTC).isoformat(),
        )
        _state(root, state)
        try:
            job = read_native_job(origin, self.native.catalog)
            if job.profile_id not in self.presets:
                raise ValueError("no declared recovery preset for native instrument profile")
            cfg = _request(self.presets[job.profile_id], job, root)
            arrays = packet_arrays(job)
            identities, records = _identities(job)
            sources = merge_sources([*self.sources, *job.sources])
            state.update(
                job_id=job.job_id,
                profile_id=job.profile_id,
                observation_count=len(records),
                identity_records=identities,
            )
            _state(root, state)
            # The packet has a narrower provenance schema than the saved-job inventory.
            # Preserve full bindings in bridge inputs; project only declared fields here.
            packet_sources = [{key: r[key] for key in ("path", "sha256", "role")} for r in sources]
            packets.write_observation_packet(
                root / "packet",
                packet_id=cfg.task_id,
                source_kind="simulation_development",
                wavelength_medium=job.observations[0].wavelength_medium,
                arrays=arrays,
                records=records,
                source_bindings=packet_sources,
            )
            (root / "request.yaml").write_text(
                yaml.safe_dump(cfg.model_dump(mode="json"), sort_keys=False), "utf-8"
            )
            task.submit_observation_task(root / "request.yaml", root / "task")
            # Every task input, but never mutable task state/results, is fixed before execution.
            sources = merge_sources(
                [
                    *sources,
                    *read_json(root / "task" / task.SPEC)["source_bindings"],
                    pin(root / "task" / task.SPEC),
                    pin(root / "task" / packets.MANIFEST),
                    pin(root / "task" / packets.ARRAYS),
                ]
            )
            inputs = dict(
                schema_version="1.0.0",
                method=METHOD,
                bridge_id=self.config.bridge_id,
                source_job_directory=str(origin),
                job_id=job.job_id,
                profile_id=job.profile_id,
                observable_contract={
                    name: getattr(job.observations[0], name)
                    for name in (
                        "profile_id",
                        "instrument_config_sha256",
                        "wavelength_medium",
                        "metadata_SI",
                        "count_definition",
                    )
                },
                directory=str(root),
                source_bindings=sources,
                identity_records=identities,
                execution_budget=_budget(cfg, arrays, records),
                model_ids=self.native.predictors.arm_ids,
                numerical_input_policy=(
                    "only native counts/sigma/mask/exposure/geometry; "
                    "no targets or saved expected spectra"
                ),
                prior_policy=(
                    "declared preset bounds and fractional starts, unchanged; "
                    "no learning estimate initialization"
                ),
            )
            packets.check_sources(sources)
            _write(root / INPUTS, inputs)
            state.update(
                status="prepared",
                inputs_sha256=pin(root / INPUTS)["sha256"],
                observation_count=len(records),
                ready_observation_count=sum(r["status"] == "ready" for r in records),
            )
            _state(root, state)
            return state
        except BaseException as error:
            state.update(
                status="failed_preparation",
                error=dict(type=type(error).__name__, message=str(error)),
            )
            _state(root, state)
            raise


def inspect_recovery_bridge(directory: str | Path) -> dict[str, Any]:
    """Hash-only read; never instantiate a predictor or replay a fitted spectrum."""
    root = real_path(directory)
    state = read_json(root / STATE)
    checksum = (
        "sha256:"
        + hashlib.sha256(
            canonical({k: v for k, v in state.items() if k != "content_sha256"})
        ).hexdigest()
    )
    if (
        state["method"] != METHOD
        or state["directory"] != str(root)
        or state["content_sha256"] != checksum
    ):
        raise ValueError("recovery bridge state identity/checksum mismatch")
    if state.get("inputs_sha256"):
        if pin(root / INPUTS)["sha256"] != state["inputs_sha256"]:
            raise ValueError("recovery bridge input hash mismatch")
        inputs = read_json(root / INPUTS)
        packets.check_sources(inputs["source_bindings"])
        state = dict(state, physical_task_state=task.inspect_observation_task(root / "task"))
    if (
        state.get("runner_claim_sha256")
        and pin(root / "runner.claim.json")["sha256"] != state["runner_claim_sha256"]
    ):
        raise ValueError("native recovery runner claim hash mismatch")
    return state


def run_recovery_bridge(directory: str | Path) -> dict[str, Any]:
    """Explicit once-only execution; a saved failed/finished task cannot be retried."""
    root = real_path(directory)
    state = inspect_recovery_bridge(root)
    physical = state.pop("physical_task_state", None)
    if state["status"] != "prepared" or physical is None or physical["status"] != "submitted":
        raise ValueError("only a prepared/submitted native recovery may run once")
    # Exclusive outer claim prevents concurrent callers from corrupting bridge state.
    with (root / "runner.claim.json").open("xb") as handle:
        handle.write(
            canonical(
                dict(
                    method=METHOD,
                    inputs_sha256=state["inputs_sha256"],
                    claimed_utc=datetime.now(UTC).isoformat(),
                )
            )
        )
    state.update(status="running", runner_claim_sha256=pin(root / "runner.claim.json")["sha256"])
    _state(root, state)
    try:
        task.run_observation_task(root / "task")
        physical = task.inspect_observation_task(root / "task")
        budget = read_json(root / INPUTS)["execution_budget"]
        if (
            physical["optimizer_attempt_count"] > budget["maximum_optimizer_attempt_count"]
            or physical["cpu_count_complete"]
            and physical["new_cpu_propagation_count"]
            > budget["maximum_successful_build_cpu_propagation_count"]
        ):
            raise ValueError("physical execution exceeded declared adapter budget")
        state.update(
            status=physical["status"],
            execution_counts={
                key: physical[key]
                for key in (
                    "optimizer_attempt_count",
                    "new_cpu_propagation_count",
                    "new_noise_draw_count",
                    "cpu_count_complete",
                )
            },
        )
        _state(root, state)
    except BaseException as error:
        state.update(
            status="failed_execution", error=dict(type=type(error).__name__, message=str(error))
        )
        _state(root, state)
        raise
    return inspect_recovery_bridge(root)

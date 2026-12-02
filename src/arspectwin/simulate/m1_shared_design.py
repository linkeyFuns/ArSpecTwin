"""Freeze shared SI conditions before run-once native-instrument CPU jobs."""

from __future__ import annotations

import hashlib
import os
from collections import Counter
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.atomic import file_sha256
from arspectwin.atomic_io import replace_with_retry
from arspectwin.datasets import m1_instrument as native
from arspectwin.datasets import m1_learning as units
from arspectwin.schemas import StrictModel
from arspectwin.simulate import design as sampling
from arspectwin.simulate import m1_instrument_job as jobs
from arspectwin.simulate import m1_joint_design as joint
from arspectwin.simulate import m1_operating_sweep as cpu
from arspectwin.simulate import m1_simulation_job as durable
from arspectwin.simulate.m1_simulation_demo import MANIFEST_NAME as DEMO_MANIFEST

MANIFEST = "shared-design.manifest.json"
STATE = "shared-design.state.json"
CLAIM = "shared-design.runner.claim.json"
PARTITIONS = "dataset-partitions.json"
METHOD = "frozen_shared_si_design_then_run_once_native_instrument_cpu_jobs"
TERMINAL = {"completed", "completed_with_failures", "failed"}
TRUTH_RELATIVE_TOLERANCE = 1e-12


class SharedInstrumentProfile(StrictModel):
    profile_id: str = Field(pattern=jobs.PROFILE_PATTERN)
    instrument_config: Path


class M1SharedDesignConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    plan_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$")
    joint_design_config: Path
    instrument_profiles: tuple[SharedInstrumentProfile, ...] = Field(min_length=1, max_length=8)
    minimum_usable_pixels: int = Field(default=32, ge=1)

    @model_validator(mode="after")
    def unique_profiles(self) -> M1SharedDesignConfig:
        if len({p.profile_id for p in self.instrument_profiles}) != len(self.instrument_profiles):
            raise ValueError("instrument profile IDs must be unique")
        return self


def _seed(base: int, profile_id: str) -> int:
    """Order-independent domain separation, with collisions rejected by the planner."""
    digest = hashlib.sha256(
        durable._canonical(dict(noise_seed=base, profile_id=profile_id))
    ).digest()
    return int.from_bytes(digest[:4], "big")


def _assemble(
    path: Path, root: Path
) -> tuple[dict[str, Any], dict[str, jobs.M1InstrumentJobRequest]]:
    config = M1SharedDesignConfig.model_validate(yaml.safe_load(path.read_bytes()))
    joint_path = (path.parent / config.joint_design_config).resolve()
    point_config = joint.M1JointDesignConfig.model_validate(yaml.safe_load(joint_path.read_bytes()))
    source_root = (joint_path.parent / point_config.source_demo_directory).resolve()
    if root == source_root or root.is_relative_to(source_root) or source_root.is_relative_to(root):
        raise ValueError("shared design destination overlaps source demo")
    point_config = point_config.model_copy(update=dict(source_demo_directory=source_root))
    parent_path = source_root / DEMO_MANIFEST
    parent = durable._read(parent_path)
    matches = [r for r in parent["case_records"] if r["case_id"] == point_config.source_case_id]
    if len(matches) != 1 or matches[0]["status"] != "ready":
        raise ValueError("shared design needs one ready source reference")
    base = units._truth_vector(matches[0]["truth_physical"]).tolist()
    parent_bindings = [
        dict(role="source_demo_manifest", path=str(parent_path), sha256=file_sha256(parent_path)),
        *parent["source_records"],
    ]
    durable._assert_sources(dict(source_bindings=parent_bindings))
    context = native._source_context(dict(source_bindings=parent_bindings))
    records = list(parent_bindings)

    def bind(role: str, source: str | Path) -> None:
        resolved = Path(source).resolve()
        if resolved == root or resolved.is_relative_to(root):
            raise ValueError("shared design output overlaps a source file")
        records.append(dict(role=role, path=str(resolved), sha256=file_sha256(resolved)))

    bind("shared_configuration", path)
    bind("joint_configuration", joint_path)
    for role, source in (
        ("shared_implementation", __file__),
        ("joint_implementation", joint.__file__),
        ("sampler_implementation", sampling.__file__),
        ("native_export_implementation", native.__file__),
        ("si_labels_implementation", units.__file__),
        ("instrument_jobs_implementation", jobs.__file__),
        ("durable_jobs_implementation", durable.__file__),
        ("operating_cpu_implementation", cpu.__file__),
    ):
        bind(role, source)
    design = joint.sample_m1_joint_design(point_config)
    requests: dict[str, jobs.M1InstrumentJobRequest] = {}
    profiles: list[dict[str, Any]] = []
    cases: list[dict[str, Any]] = []
    metadata: dict[str, Any] = {}
    media: set[str] = set()
    seeds: set[int] = set()
    occupied: dict[str, str] = {}
    for profile in config.instrument_profiles:
        instrument_path = (path.parent / profile.instrument_config).resolve()
        from arspectwin.instrument import load_general_spectrometer_config

        loaded = load_general_spectrometer_config(instrument_path)
        operating, current_metadata = joint.make_joint_operating_config(
            point_config,
            design,
            base,
            loaded.model.exposure_s,
        )
        noise_seed = _seed(point_config.noise_seed, profile.profile_id)
        if noise_seed in seeds:
            raise ValueError("profile noise seed collision")
        seeds.add(noise_seed)
        operating = operating.model_copy(update=dict(random_seed=noise_seed))
        job_id = (
            "shared-"
            + hashlib.sha256(
                durable._canonical(
                    dict(plan_id=config.plan_id, profile_id=profile.profile_id),
                )
            ).hexdigest()[:24]
        )
        request = jobs.M1InstrumentJobRequest(
            schema_version="1.0.0",
            job_id=job_id,
            backend="m1_instrument_profile_cpu",
            profile_id=profile.profile_id,
            instrument_config=instrument_path,
            operating_sweep=operating,
        )
        jobs._instrument(request)
        media.add(loaded.config.wavelength_medium)
        bind("shared_instrument_" + profile.profile_id, instrument_path)
        profile_cases = []
        for index, scenario in enumerate(operating.scenarios):
            truth = cpu._physical(base, scenario)
            target = units._to_si(np.asarray(truth)).tolist()
            group = native._digest(
                dict(
                    source_context_id=context,
                    source_physical=[0.0 if value == 0 else float(value) for value in truth],
                )
            )
            split = current_metadata["case_splits"][scenario.scenario_id]
            if group in occupied and occupied[group] != split:
                raise ValueError("implemented physical group crosses partitions")
            occupied[group] = split
            exposure = loaded.model.exposure_s * scenario.exposure_factor
            if index and not np.allclose(
                [*target, exposure],
                design.values[index - 1],
                rtol=TRUTH_RELATIVE_TOLERANCE,
                atol=0,
            ):
                raise ValueError(
                    "implemented shared SI truth/exposure outside conversion tolerance"
                )
            entry = dict(
                case_id=scenario.scenario_id,
                source_physical_group=group,
                truth_physical=truth,
                targets_SI=target,
                split=split,
            )
            if not requests:
                cases.append(entry)
            elif entry != cases[index]:
                raise ValueError("instrument profiles do not share exact implemented truth")
            profile_cases.append(dict(case_id=scenario.scenario_id, exposure_s=exposure))
        if requests and current_metadata != metadata:
            raise ValueError("instrument joint design metadata mismatch")
        metadata = current_metadata
        raw = durable._canonical(request.model_dump(mode="json")) + b"\n"
        profiles.append(
            dict(
                profile_id=profile.profile_id,
                job_id=job_id,
                job_directory="jobs/" + profile.profile_id,
                request_path="requests/" + profile.profile_id + ".json",
                request_sha256="sha256:" + hashlib.sha256(raw).hexdigest(),
                noise_seed=noise_seed,
                cases=profile_cases,
                instrument=jobs.instrument_metadata(profile.profile_id, loaded),
            )
        )
        requests[profile.profile_id] = request
    if len(media) != 1:
        raise ValueError("shared instruments must use the same wavelength medium")
    if len({r["role"] for r in records}) != len(records):
        raise ValueError("shared source roles must be unique")
    durable._assert_sources(dict(source_bindings=records))
    settings = native.InstrumentDatasetConfig(
        schema_version="1.0.0",
        dataset_id=config.plan_id + "-native",
        include_noise_off=False,
        exclude_exact_duplicates=True,
        minimum_usable_pixels=config.minimum_usable_pixels,
        job_directories=tuple(root / p["job_directory"] for p in profiles),
    )
    payload = dict(
        schema_version="1.0.0",
        method=METHOD,
        plan_id=config.plan_id,
        plan_directory=str(root),
        config_path=str(path),
        source_bindings=records,
        source_context_id=context,
        joint_design=metadata,
        case_design=cases,
        profiles=profiles,
        planned_case_count=len(cases) * len(profiles),
        planned_sample_count=len(cases) * len(profiles) * (point_config.noisy_replicates + 1),
        physical_group_count=len(occupied),
        dataset_config=settings.model_dump(mode="json"),
        truth_relative_tolerance=TRUTH_RELATIVE_TOLERANCE,
        noise_policy=(
            "sha256 canonical {noise_seed,profile_id}; "
            "first 32 bits big-endian; collisions rejected"
        ),
        reference_exposure_policy=(
            "fixed source reference at each profile's declared baseline exposure"
        ),
        partition_policy=(
            "frozen before CPU; instrument/exposure/noise aliases retain the physical-group split"
        ),
        evaluation_ready=False,
        model_training_performed=False,
        new_fit_count=0,
    )
    return payload, requests


def _write_state(root: Path, state: dict[str, Any]) -> None:
    clean = {k: v for k, v in state.items() if k != "content_sha256"}
    state["content_sha256"] = native._digest(clean)
    temporary = root / "shared-design.state.pending.json"
    with temporary.open("wb") as stream:
        stream.write(durable._canonical(state) + b"\n")
        stream.flush()
        os.fsync(stream.fileno())
    replace_with_retry(temporary, root / STATE)


def _inventory(root: Path) -> list[dict[str, Any]]:
    rows = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise ValueError("shared artifacts must remain inside the plan directory")
        if path.is_file() and path not in (root / STATE, root / "shared-design.state.pending.json"):
            rows.append(
                dict(
                    path=path.relative_to(root).as_posix(),
                    size_bytes=path.stat().st_size,
                    sha256=file_sha256(path),
                )
            )
    return rows


def _job_states(root: Path, plan: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for profile in plan["profiles"]:
        path = root / profile["job_directory"]
        if (path / durable.STATE_NAME).exists():
            state = jobs.inspect_instrument_job(path)
            rows.append(
                dict(
                    profile_id=profile["profile_id"],
                    status=state["status"],
                    duration_s=state["duration_s"],
                    result=state["result"],
                    error=state["error"],
                )
            )
        else:
            rows.append(
                dict(
                    profile_id=profile["profile_id"],
                    status="not_submitted",
                    duration_s=None,
                    result=None,
                    error=None,
                )
            )
    return rows


def prepare_shared_design(config_path: str | Path, directory: str | Path) -> Path:
    """Freeze all conditions/partitions before submitting jobs; no CPU evaluation."""
    path, root = Path(config_path).resolve(), Path(directory).resolve()
    if root.exists():
        raise FileExistsError("refusing to overwrite shared design")
    plan, requests = _assemble(path, root)
    root.mkdir(parents=True, exist_ok=False)
    (root / MANIFEST).write_bytes(durable._canonical(plan) + b"\n")
    state = dict(
        schema_version="1.0.0",
        method=METHOD,
        plan_id=plan["plan_id"],
        plan_directory=str(root),
        manifest_sha256=file_sha256(root / MANIFEST),
        status="preparing",
        history=[dict(status="preparing", timestamp_utc=durable._now())],
        job_input_hashes={},
        jobs=[],
        duration_s=None,
        result=None,
        error=None,
        artifacts=[],
    )
    _write_state(root, state)
    started = perf_counter()
    try:
        (root / "requests").mkdir()
        (root / "dataset.config.json").write_bytes(
            durable._canonical(plan["dataset_config"]) + b"\n"
        )
        for profile in plan["profiles"]:
            origin = root / profile["request_path"]
            origin.write_bytes(
                durable._canonical(
                    requests[profile["profile_id"]].model_dump(mode="json"),
                )
                + b"\n"
            )
        durable._assert_sources(plan)
        for profile in plan["profiles"]:
            job_root = jobs.submit_instrument_job(
                root / profile["request_path"], root / profile["job_directory"]
            )
            state["job_input_hashes"][profile["profile_id"]] = file_sha256(
                job_root / durable.SPEC_NAME
            )
        state["status"] = "prepared"
    except BaseException as error:
        state.update(
            status="failed",
            error=dict(type=type(error).__name__, message=str(error)),
            duration_s=perf_counter() - started,
        )
        raise
    finally:
        state["jobs"] = _job_states(root, plan)
        state["history"].append(dict(status=state["status"], timestamp_utc=durable._now()))
        if state["status"] == "failed":
            state["artifacts"] = _inventory(root)
        _write_state(root, state)
    return root


def inspect_shared_design(directory: str | Path) -> dict[str, Any]:
    """Inspect checksums, job identities and terminal inventory without CPU evaluation."""
    root = Path(directory).resolve()
    state = durable._read(root / STATE)
    clean = {k: v for k, v in state.items() if k != "content_sha256"}
    if (
        state["schema_version"] != "1.0.0"
        or state["method"] != METHOD
        or state["plan_directory"] != str(root)
        or state["content_sha256"] != native._digest(clean)
        or state["status"] not in {"preparing", "prepared", "running", *TERMINAL}
    ):
        raise ValueError("shared state identity/checksum mismatch")
    if file_sha256(root / MANIFEST) != state["manifest_sha256"]:
        raise ValueError("shared manifest hash mismatch")
    plan = durable._read(root / MANIFEST)
    if (
        plan["method"] != METHOD
        or plan["plan_id"] != state["plan_id"]
        or plan["plan_directory"] != str(root)
    ):
        raise ValueError("shared manifest identity mismatch")
    history = state["history"]
    statuses = [r["status"] for r in history]
    if statuses not in (
        ["preparing"],
        ["preparing", "prepared"],
        ["preparing", "failed"],
        ["preparing", "prepared", "running"],
        *[["preparing", "prepared", "running", s] for s in TERMINAL],
    ):
        raise ValueError("invalid shared lifecycle history")
    timestamps = [datetime.fromisoformat(r["timestamp_utc"]) for r in history]
    if (
        statuses[-1] != state["status"]
        or any(t.utcoffset() is None for t in timestamps)
        or timestamps != sorted(timestamps)
    ):
        raise ValueError("shared lifecycle timestamps mismatch")
    if "running" in statuses:
        claim = durable._read(root / CLAIM)
        if (
            claim["plan_id"] != state["plan_id"]
            or type(claim["pid"]) is not int
            or claim["pid"] <= 0
            or claim["timestamp_utc"] != history[2]["timestamp_utc"]
        ):
            raise ValueError("shared runner claim mismatch")
    for profile in plan["profiles"]:
        job_root = root / profile["job_directory"]
        if profile["profile_id"] in state["job_input_hashes"]:
            if (
                file_sha256(job_root / durable.SPEC_NAME)
                != state["job_input_hashes"][profile["profile_id"]]
            ):
                raise ValueError("shared job input hash mismatch")
            jobs.inspect_instrument_job(job_root)
    if state["status"] in TERMINAL:
        if (
            state["artifacts"] != _inventory(root)
            or not np.isfinite(state["duration_s"])
            or state["duration_s"] < 0
            or state["jobs"] != _job_states(root, plan)
        ):
            raise ValueError("shared terminal inventory/duration/job mismatch")
        if (state["status"] == "failed") != (state["error"] is not None):
            raise ValueError("shared terminal error mismatch")
    return state


def _partitions(plan: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    cases = {r["case_id"]: r for r in plan["case_design"]}
    rows = []
    if payload["sample_count"] != plan["planned_sample_count"]:
        raise ValueError("shared export must preserve every planned slot")
    for row in payload["sample_records"]:
        case = cases[row["case_id"]]
        if row["source_physical_group"] != case["source_physical_group"]:
            raise ValueError("shared exported physical group mismatch")
        rows.append(
            dict(
                sample_index=row["sample_index"],
                profile_id=row["profile_id"],
                case_id=row["case_id"],
                source_physical_group=row["source_physical_group"],
                split=case["split"],
            )
        )
    native.check_group_partitions(
        payload["sample_records"], {r["sample_index"]: r["split"] for r in rows}
    )
    return dict(
        schema_version="1.0.0",
        plan_id=plan["plan_id"],
        rows=rows,
        evaluation_ready=False,
        model_training_performed=False,
        policy=plan["partition_policy"],
        native_dataset_split_unchanged="development",
    )


def _result(root: Path, plan: dict[str, Any], states: list[dict[str, Any]]) -> dict[str, Any]:
    payload = durable._read(root / "dataset" / native.MANIFEST)
    return dict(
        dataset_manifest_sha256=file_sha256(root / "dataset" / native.MANIFEST),
        partition_sha256=file_sha256(root / PARTITIONS),
        case_count=payload["case_count"],
        sample_count=payload["sample_count"],
        physical_group_count=payload["physical_group_count"],
        eligible_row_count=payload["eligible_row_count"],
        constant_target_names=payload["constant_target_names"],
        case_status_counts=dict(
            sorted(Counter(r["status"] for r in payload["case_records"]).items())
        ),
        sample_status_counts=dict(
            sorted(Counter(r["status"] for r in payload["sample_records"]).items())
        ),
        completed_job_case_evaluation_count=sum(
            r["result"]["case_count"] for r in states if r["result"]
        ),
        completed_job_noise_draw_count=sum(
            r["result"]["new_noise_draw_count"] for r in states if r["result"]
        ),
        planned_coarse_fine_forward_evaluation_count=2 * plan["planned_case_count"],
        failed_job_partial_work="not inferred from failed/partial output",
        new_fit_count=0,
        evaluation_ready=False,
        model_training_performed=False,
    )


def validate_shared_design(directory: str | Path) -> dict[str, Any]:
    """Replay frozen design and saved projections; no new propagation, draws or fits."""
    root = Path(directory).resolve()
    state = inspect_shared_design(root)
    plan = durable._read(root / MANIFEST)
    durable._assert_sources(plan)
    expected, requests = _assemble(Path(plan["config_path"]), root)
    if plan != expected:
        raise ValueError("shared design replay mismatch")
    if state["status"] in {"preparing", "failed"}:
        return state  # Incomplete preparation/execution is preserved, not relabelled successful.
    if durable._read(root / "dataset.config.json") != plan["dataset_config"]:
        raise ValueError("shared dataset configuration replay mismatch")
    for profile in plan["profiles"]:
        if file_sha256(root / profile["request_path"]) != profile["request_sha256"]:
            raise ValueError("shared request hash mismatch")
        job_root = root / profile["job_directory"]
        if jobs.load_request(job_root) != requests[profile["profile_id"]]:
            raise ValueError("shared job request replay mismatch")
        jobs.validate_instrument_job(job_root)
    if state["status"] == "prepared" and any(
        r["status"] != "queued" for r in _job_states(root, plan)
    ):
        raise ValueError("prepared shared design requires all jobs queued")
    if state["status"] in {"completed", "completed_with_failures"}:
        native.validate_instrument_dataset(root / "dataset")
        payload = durable._read(root / "dataset" / native.MANIFEST)
        if durable._read(root / PARTITIONS) != _partitions(plan, payload):
            raise ValueError("shared partition replay mismatch")
        if state["result"] != _result(root, plan, state["jobs"]):
            raise ValueError("shared result replay mismatch")
        ready = all(
            r["status"] == "completed" and r["result"]["all_cases_ready"] for r in state["jobs"]
        )
        if (state["status"] == "completed") != ready:
            raise ValueError("shared completion/QC mismatch")
    return state


def run_shared_design(
    directory: str | Path, *, progress: Callable[[str], None] | None = None
) -> dict[str, Any]:
    """Claim once; run profiles serially; retain failed jobs and all planned dataset slots."""
    root = Path(directory).resolve()
    state = validate_shared_design(root)
    if state["status"] != "prepared":
        raise ValueError(
            "only a prepared shared design can run; create a new plan for another attempt"
        )
    plan = durable._read(root / MANIFEST)
    claim = dict(plan_id=plan["plan_id"], pid=os.getpid(), timestamp_utc=durable._now())
    with (root / CLAIM).open("xb") as stream:
        stream.write(durable._canonical(claim) + b"\n")
    started = perf_counter()
    state.update(status="running")
    state["history"].append(dict(status="running", timestamp_utc=claim["timestamp_utc"]))
    _write_state(root, state)
    try:
        for profile in plan["profiles"]:
            durable._assert_sources(plan)
            if progress:
                progress("starting instrument: " + profile["profile_id"])
            recorded = jobs.run_instrument_job(root / profile["job_directory"])
            state["jobs"] = _job_states(root, plan)
            _write_state(root, state)
            if progress:
                progress(
                    f"finished {profile['profile_id']}: {recorded['status']}; "
                    f"{recorded['duration_s']:.2f} s"
                )
        durable._assert_sources(plan)
        native.export_instrument_dataset(root / "dataset.config.json", root / "dataset")
        payload = durable._read(root / "dataset" / native.MANIFEST)
        (root / PARTITIONS).write_bytes(durable._canonical(_partitions(plan, payload)) + b"\n")
        state["jobs"] = _job_states(root, plan)
        state["result"] = _result(root, plan, state["jobs"])
        ready = all(
            r["status"] == "completed" and r["result"]["all_cases_ready"] for r in state["jobs"]
        )
        state["status"] = "completed" if ready else "completed_with_failures"
        durable._assert_sources(plan)
    except BaseException as error:
        state.update(
            status="failed", result=None, error=dict(type=type(error).__name__, message=str(error))
        )
        if not isinstance(error, Exception):
            raise
    finally:
        state.update(duration_s=perf_counter() - started, jobs=_job_states(root, plan))
        state["history"].append(dict(status=state["status"], timestamp_utc=durable._now()))
        state["artifacts"] = _inventory(root)
        _write_state(root, state)
    return state

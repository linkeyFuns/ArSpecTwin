"""Read-only native-grid export of frozen instrument jobs; no simulation or inference."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
import scipy
import yaml
from pydantic import Field
from scipy.constants import Boltzmann, elementary_charge

from arspectwin.atomic import file_sha256
from arspectwin.atomic_io import replace_with_retry
from arspectwin.datasets import m1_learning as units
from arspectwin.datasets.m1_learning import TARGET_NAMES, TARGET_UNITS
from arspectwin.infer.m1_joint_response_background import PARAMETER_ORDER
from arspectwin.schemas import StrictModel
from arspectwin.simulate import m1_instrument_job as jobs
from arspectwin.simulate import m1_operating_sweep as cpu
from arspectwin.simulate import m1_simulation_job as durable
from arspectwin.simulate.m1_simulation_job import _canonical

MANIFEST = "instrument-dataset.manifest.json"
STATE = "instrument-dataset.state.json"
METHOD = "native_instrument_development_export_from_saved_cpu_jobs_without_generation"
CONTEXT_ROLES = ("source_demo_manifest", "atomic_snapshot", "line_selection", "preview_config")


class InstrumentDatasetSettings(StrictModel):
    dataset_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
    include_noise_off: bool = False
    exclude_exact_duplicates: bool = True
    minimum_usable_pixels: int = Field(default=32, ge=1)


class InstrumentDatasetConfig(InstrumentDatasetSettings):
    schema_version: Literal["1.0.0"]
    job_directories: tuple[Path, ...] = Field(min_length=1, max_length=256)


@dataclass(frozen=True)
class InstrumentSource:
    job_directory: Path
    job_id: str
    job_status: str
    job_error: dict[str, Any] | None
    payload: dict[str, Any]
    arrays: dict[str, Any]
    pixel_edges_m: np.ndarray
    context_id: str


@dataclass(frozen=True)
class BuiltInstrumentDataset:
    payload: dict[str, Any]
    domains: dict[str, dict[str, np.ndarray]]


@dataclass(frozen=True)
class NativeInstrumentView:
    sample_indices: np.ndarray
    pixel_centers_m: np.ndarray
    pixel_edges_m: np.ndarray
    raw_counts: np.ndarray
    spectra_counts: np.ndarray
    sigma_counts: np.ndarray
    feature_mask: np.ndarray
    targets_SI: np.ndarray
    exposure_s: np.ndarray
    source_physical_groups: np.ndarray

    @property
    def rate_counts_s(self) -> np.ndarray:
        return np.asarray(self.spectra_counts / self.exposure_s[:, None])


@dataclass(frozen=True)
class InstrumentDataset:
    payload: dict[str, Any]
    domains: dict[str, dict[str, np.ndarray]]

    def view(self, profile_id: str, *, eligible_only: bool = False) -> NativeInstrumentView:
        """Return copies; the default includes every slot, while model eligibility is explicit."""
        a = self.domains[profile_id]
        indices = (
            np.flatnonzero(a["eligible_for_model"])
            if eligible_only
            else np.arange(len(a["sample_indices"]))
        )
        raw, mask = a["spectra_counts"][indices].copy(), a["feature_mask"][indices].copy()
        return NativeInstrumentView(
            a["sample_indices"][indices].copy(),
            a["pixel_centers_m"].copy(),
            a["pixel_edges_m"].copy(),
            raw,
            np.where(mask, raw, 0.0),
            a["sigma_counts"][indices].copy(),
            mask,
            a["targets_SI"][indices].copy(),
            a["exposure_s"][indices].copy(),
            a["source_physical_groups"][indices].copy(),
        )


def _read(path: Path) -> dict[str, Any]:
    return dict(json.loads(path.read_text("utf-8")))


def _digest(value: dict[str, Any]) -> str:
    return "sha256:" + hashlib.sha256(_canonical(value)).hexdigest()


def _source(path: Path) -> dict[str, str]:
    return dict(path=str(path.resolve()), sha256=file_sha256(path))


def _check_sources(records: list[dict[str, str]]) -> None:
    for row in records:
        if file_sha256(row["path"]) != row["sha256"]:
            raise ValueError("instrument dataset source hash mismatch: " + row["path"])


def _config(path: Path) -> InstrumentDatasetConfig:
    config = InstrumentDatasetConfig.model_validate(yaml.safe_load(path.read_bytes()))
    roots = tuple((path.parent / p).resolve() for p in config.job_directories)
    if len(set(roots)) != len(roots):
        raise ValueError("duplicate source job directories")
    return config.model_copy(update=dict(job_directories=roots))


def _source_context(spec: dict[str, Any]) -> str:
    roles = {r["role"]: r["sha256"] for r in spec["source_bindings"]}
    if len(roles) != len(spec["source_bindings"]) or not set(CONTEXT_ROLES) <= set(roles):
        raise ValueError("unique atomic/selection/preview/source-demo bindings required")
    return _digest({key: roles[key] for key in CONTEXT_ROLES})


def _failed_source(
    request: jobs.M1InstrumentJobRequest, spec: dict[str, Any], error: dict[str, Any], loaded: Any
) -> tuple[dict[str, Any], dict[str, np.ndarray]]:
    """Materialize planned labels/slots only; never trust partial failed output arrays."""
    parent_record = next(r for r in spec["source_bindings"] if r["role"] == "source_demo_manifest")
    parent = _read(Path(parent_record["path"]))
    matches = [
        r for r in parent["case_records"] if r["case_id"] == request.operating_sweep.source_case_id
    ]
    if len(matches) != 1 or matches[0]["status"] != "ready":
        raise ValueError("failed-job planned truth requires a uniquely ready source case")
    base = units._truth_vector(matches[0]["truth_physical"]).tolist()
    cases, samples = [], []
    repeats = request.operating_sweep.noisy_replicates + 1
    for ci, scenario in enumerate(request.operating_sweep.scenarios):
        cases.append(
            dict(
                case_index=ci,
                case_id=scenario.scenario_id,
                group=scenario.group,
                truth_physical=cpu._physical(base, scenario),
                exposure_s=loaded.model.exposure_s * scenario.exposure_factor,
                status="job_failed",
                error_type=error["type"],
                error_message=error["message"],
                planned_only=True,
            )
        )
        for draw in range(repeats):
            samples.append(
                dict(
                    sample_index=ci * repeats + draw,
                    case_index=ci,
                    case_id=scenario.scenario_id,
                    draw_index=draw,
                    noise_mode="off" if draw == 0 else "shot_read",
                    seed_entropy=[request.operating_sweep.random_seed, ci, draw],
                    status="source_failed",
                    error_type=error["type"],
                    error_message=error["message"],
                    planned_only=True,
                )
            )
    pixel = loaded.model.pixel_centers_m
    shape = (len(samples), len(pixel))
    bad = np.zeros(len(pixel), bool)
    bad[list(loaded.model.bad_pixel_indices)] = True
    arrays = dict(
        pixel_centers_m=pixel.copy(),
        sampled_counts=np.full(shape, np.nan),
        sigma_counts=np.full(shape, np.nan),
        usable_mask=np.zeros(shape, bool),
        saturated_mask=np.zeros(shape, bool),
        bad_pixel_mask=bad,
        cpu_expected_counts=np.full((len(cases), len(pixel)), np.nan),
        sample_case_index=np.repeat(np.arange(len(cases)), repeats),
    )
    return dict(
        parameter_order=list(PARAMETER_ORDER), case_records=cases, sample_records=samples
    ), arrays


def _load_source_job(root: Path) -> InstrumentSource:
    state = jobs.inspect_instrument_job(root)
    if state["status"] not in {"completed", "failed"}:
        raise ValueError("terminal instrument job required; queued/running jobs are not exported")
    spec = _read(root / durable.SPEC_NAME)
    durable._assert_sources(spec)  # Even failed-source drift blocks an export explicitly.
    context_id = _source_context(spec)
    request = jobs.load_request(root)
    loaded = jobs._instrument(request)
    if state["status"] == "completed":
        jobs.validate_instrument_job(root)  # Saved-array replay only, no forward evaluator.
        payload = _read(root / "outputs" / cpu.MANIFEST_NAME)
        with np.load(root / "outputs" / cpu.ARRAYS_NAME, allow_pickle=False) as stored:
            arrays = {key: stored[key].copy() for key in stored.files}
    else:
        payload, arrays = _failed_source(request, spec, state["error"], loaded)
        parent = _read(
            request.operating_sweep.source_demo_directory / "m1-simulation-demo.manifest.json"
        )
        payload.update(
            atomic_sources=parent.get("atomic_sources", []),
            selection_review_status=parent.get("selection_review_status"),
        )
    payload["instrument_profile"] = jobs.instrument_metadata(request.profile_id, loaded)
    return InstrumentSource(
        root,
        state["job_id"],
        state["status"],
        state["error"],
        payload,
        arrays,
        loaded.model.pixel_edges_m.copy(),
        context_id,
    )


def _domain_id(info: dict[str, Any], arrays: dict[str, Any], edges: np.ndarray) -> str:
    return _digest(
        dict(
            instrument={
                k: v for k, v in info.items() if k not in {"profile_id", "instrument_config_path"}
            },
            pixel_centers_m=arrays["pixel_centers_m"].tolist(),
            pixel_edges_m=edges.tolist(),
            bad_pixel_mask=arrays["bad_pixel_mask"].tolist(),
        )
    )


def _check_source_arrays(source: InstrumentSource) -> None:
    p, a, edges = source.payload, source.arrays, source.pixel_edges_m
    x = a["pixel_centers_m"]
    n, c = len(p["sample_records"]), len(p["case_records"])
    if (
        source.job_status not in {"completed", "failed"}
        or (source.job_status == "failed" and not source.job_error)
        or not c
        or not n
        or p["parameter_order"] != list(PARAMETER_ORDER)
        or x.ndim != 1
        or x.dtype.kind != "f"
        or edges.dtype.kind != "f"
        or not np.isfinite(x).all()
        or np.any(x <= 0)
        or edges.shape != (len(x) + 1,)
        or not np.isfinite(edges).all()
        or np.any(np.diff(edges) <= 0)
        or np.any(np.diff(x) <= 0)
        or not np.all((edges[:-1] < x) & (x < edges[1:]))
        or p["instrument_profile"]["pixel_count"] != len(x)
    ):
        raise ValueError("native source axis/status/metadata mismatch")
    shapes = dict(
        sampled_counts=(n, len(x)),
        sigma_counts=(n, len(x)),
        usable_mask=(n, len(x)),
        saturated_mask=(n, len(x)),
        bad_pixel_mask=(len(x),),
        cpu_expected_counts=(c, len(x)),
        sample_case_index=(n,),
    )
    if (
        any(a[k].shape != shape for k, shape in shapes.items())
        or a["sample_case_index"].dtype.kind not in "iu"
        or any(a[k].dtype != np.bool_ for k in ("usable_mask", "saturated_mask", "bad_pixel_mask"))
        or any(
            a[k].dtype.kind != "f"
            for k in ("sampled_counts", "sigma_counts", "cpu_expected_counts")
        )
    ):
        raise ValueError("native source array shape/type mismatch")
    if np.any(a["usable_mask"] & (a["saturated_mask"] | a["bad_pixel_mask"][None, :])):
        raise ValueError("usable source mask includes bad/saturated pixels")
    if len({r["case_id"] for r in p["case_records"]}) != c:
        raise ValueError("duplicate source case IDs")
    for ci, case in enumerate(p["case_records"]):
        units._truth_vector(case["truth_physical"])
        if (
            type(case["case_index"]) is not int
            or case["case_index"] != ci
            or not np.isfinite(case["exposure_s"])
            or case["exposure_s"] <= 0
        ):
            raise ValueError("source case index/exposure mismatch")
    for si, sample in enumerate(p["sample_records"]):
        ci = sample["case_index"]
        if (
            type(ci) is not int
            or not 0 <= ci < c
            or type(sample["sample_index"]) is not int
            or sample["sample_index"] != si
            or a["sample_case_index"][si] != ci
            or sample["case_id"] != p["case_records"][ci]["case_id"]
            or sample["noise_mode"] not in {"off", "shot_read"}
        ):
            raise ValueError("source sample/case mapping mismatch")


def assemble_instrument_dataset(
    settings: InstrumentDatasetSettings, sources: list[InstrumentSource]
) -> BuiltInstrumentDataset:
    """Pure assembly is explicitly unbound; file entry points add checked provenance."""
    if not sources or len({s.context_id for s in sources}) != 1:
        raise ValueError("one common frozen source context required")
    chunks: dict[str, dict[str, list[np.ndarray]]] = {}
    profiles: dict[str, dict[str, Any]] = {}
    rows: list[dict[str, Any]] = []
    cases: list[dict[str, Any]] = []
    job_records: list[dict[str, Any]] = []
    if len({s.payload["instrument_profile"]["wavelength_medium"] for s in sources}) != 1:
        raise ValueError("a common wavelength medium is required for one source context")
    seen: dict[str, tuple[int, tuple[np.ndarray, ...]]] = {}
    seen_sources: set[Path] = set()
    for ji, source in enumerate(sources):
        _check_source_arrays(source)
        if source.job_directory.resolve() in seen_sources:
            raise ValueError("duplicate job source")
        seen_sources.add(source.job_directory.resolve())
        p, a, edges = source.payload, source.arrays, source.pixel_edges_m
        info = p["instrument_profile"]
        profile = info["profile_id"]
        if not re.fullmatch(jobs.PROFILE_PATTERN, profile):
            raise ValueError("unsafe instrument profile ID")
        identity = _domain_id(info, a, edges)
        if profile in profiles and identity != profiles[profile]["domain_id"]:
            raise ValueError("one profile cannot contain different instrument/native grids")
        if profile not in profiles:
            profiles[profile] = dict(
                profile_id=profile,
                domain_id=identity,
                instrument=info,
                array_file=f"domains/{profile}.npz",
            )
            chunks[profile] = {}
        case_offset, domain_offset = (
            len(cases),
            sum(len(v) for v in chunks[profile].get("sample_indices", [])),
        )
        groups = []
        for ci, case in enumerate(p["case_records"]):
            truth = units._truth_vector(case["truth_physical"])
            groups.append(
                _digest(
                    dict(
                        source_context_id=source.context_id,
                        source_physical=[0.0 if v == 0 else float(v) for v in truth],
                    )
                )
            )
            cases.append(
                dict(
                    case,
                    case_index=case_offset + ci,
                    job_index=ji,
                    job_case_index=ci,
                    profile_id=profile,
                    job_id=source.job_id,
                    source_physical_group=groups[-1],
                )
            )
        n = len(p["sample_records"])
        feature = (
            a["usable_mask"]
            & np.isfinite(a["sampled_counts"])
            & np.isfinite(a["sigma_counts"])
            & (a["sigma_counts"] > 0)
        )
        current: dict[str, Any] = dict(
            spectra_counts=a["sampled_counts"].copy(),
            sigma_counts=a["sigma_counts"].copy(),
            usable_mask=a["usable_mask"].copy(),
            feature_mask=feature.copy(),
            saturated_mask=a["saturated_mask"].copy(),
            cpu_expected_counts=a["cpu_expected_counts"][a["sample_case_index"]].copy(),
            sample_indices=np.arange(len(rows), len(rows) + n, dtype=np.int64),
            targets_SI=np.empty((n, 6)),
            source_truth_physical=np.empty((n, 6)),
            exposure_s=np.empty(n),
            eligible_for_model=np.zeros(n, bool),
            source_physical_groups=np.empty(n, dtype="U71"),
        )
        for si, sample in enumerate(p["sample_records"]):
            ci = sample["case_index"]
            case = p["case_records"][ci]
            truth, exposure = units._truth_vector(case["truth_physical"]), float(case["exposure_s"])
            current["source_truth_physical"][si] = truth
            current["targets_SI"][si] = units._to_si(truth)
            current["exposure_s"][si] = exposure
            current["source_physical_groups"][si] = groups[ci]
            valid_source = (
                source.job_status == "completed"
                and case["status"] in {"ready", "saturation_limited"}
                and sample["status"] in {"sampled", "saturation_limited"}
            )
            realization, duplicate = None, None
            if valid_source:
                realization = _digest(
                    dict(
                        source_physical_group=groups[ci],
                        domain_id=identity,
                        exposure_s=exposure,
                        noise_mode=sample["noise_mode"],
                        seed_entropy=sample["seed_entropy"]
                        if sample["noise_mode"] != "off"
                        else None,
                    )
                )
                values = tuple(
                    a[k][si]
                    for k in ("sampled_counts", "sigma_counts", "usable_mask", "saturated_mask")
                )
                if realization in seen:
                    previous, original = seen[realization]
                    if any(
                        not np.array_equal(v, old, equal_nan=True)
                        for v, old in zip(values, original, strict=True)
                    ):
                        raise ValueError("same realization identity has different saved arrays")
                    duplicate = previous
                else:
                    seen[realization] = (len(rows), values)
            usable = int(feature[si].sum())
            reason = (
                "source_failed"
                if not valid_source
                else "noise_off_reference"
                if sample["noise_mode"] == "off" and not settings.include_noise_off
                else "duplicate_observation"
                if duplicate is not None and settings.exclude_exact_duplicates
                else "insufficient_usable_pixels"
                if usable < settings.minimum_usable_pixels
                else "eligible"
            )
            current["eligible_for_model"][si] = reason == "eligible"
            rows.append(
                dict(
                    sample,
                    sample_index=len(rows),
                    job_sample_index=si,
                    job_case_index=ci,
                    case_index=case_offset + ci,
                    job_index=ji,
                    job_id=source.job_id,
                    profile_id=profile,
                    domain_row_index=domain_offset + si,
                    source_physical_group=groups[ci],
                    realization_id=realization,
                    duplicate_of_sample_index=duplicate,
                    exposure_s=exposure,
                    case_status=case["status"],
                    job_status=source.job_status,
                    split="development",
                    eligible_for_model=reason == "eligible",
                    eligibility_reason=reason,
                    usable_feature_count=usable,
                )
            )
        for key, value in current.items():
            chunks[profile].setdefault(key, []).append(value)
        if "pixel_centers_m" not in profiles[profile]:
            profiles[profile].update(
                pixel_centers_m=a["pixel_centers_m"].copy(),
                pixel_edges_m=edges.copy(),
                bad_pixel_mask=a["bad_pixel_mask"].copy(),
            )
        job_records.append(
            dict(
                job_index=ji,
                job_id=source.job_id,
                job_directory=str(source.job_directory.resolve()),
                profile_id=profile,
                status=source.job_status,
                error=source.job_error,
                case_count=len(p["case_records"]),
                sample_count=n,
                atomic_sources=p.get("atomic_sources", []),
                selection_review_status=p.get("selection_review_status"),
            )
        )
    domains = {}
    for profile, pieces in chunks.items():
        combined = {key: np.concatenate(values, axis=0) for key, values in pieces.items()}
        combined.update(
            {
                key: profiles[profile].pop(key)
                for key in ("pixel_centers_m", "pixel_edges_m", "bad_pixel_mask")
            }
        )
        domains[profile] = combined
        local = [r for r in rows if r["profile_id"] == profile]
        profiles[profile].update(
            sample_count=len(local),
            eligible_row_count=sum(r["eligible_for_model"] for r in local),
            physical_group_count=len({r["source_physical_group"] for r in local}),
            eligibility_reasons=dict(
                sorted(Counter(r["eligibility_reason"] for r in local).items())
            ),
        )
    payload = dict(
        schema_version="1.0.0",
        method=METHOD,
        dataset_tier="instrument_interface_development",
        evaluation_ready=False,
        source_binding="in_memory_unbound",
        settings=settings.model_dump(mode="json"),
        source_context_id=sources[0].context_id,
        domains=[profiles[k] for k in sorted(profiles)],
        jobs=job_records,
        case_records=cases,
        sample_records=rows,
        case_count=len(cases),
        sample_count=len(rows),
        physical_group_count=len({r["source_physical_group"] for r in rows}),
        eligible_row_count=sum(r["eligible_for_model"] for r in rows),
        duplicate_row_count=sum(r["duplicate_of_sample_index"] is not None for r in rows),
        target_names=list(TARGET_NAMES),
        target_units=list(TARGET_UNITS),
        source_target_names=list(PARAMETER_ORDER),
        target_source="configured_simulation_truth_not_fit_estimates",
        temperature_conversion=dict(
            eV_to_K=units.EV_TO_K,
            elementary_charge_C=elementary_charge,
            Boltzmann_J_K=Boltzmann,
            scipy_version=scipy.__version__,
        ),
        constant_target_names=units._constant_names(
            np.asarray([units._to_si(c["truth_physical"]) for c in cases])
        ),
        group_policy=(
            "exact six source parameters plus frozen context; excludes instrument/exposure/noise; "
            "signed zero canonicalized"
        ),
        source_bindings=[],
        new_cpu_propagation_count=0,
        new_noise_draw_count=0,
        new_fit_count=0,
    )
    return BuiltInstrumentDataset(payload, domains)


def check_group_partitions(records: list[dict[str, Any]], assignments: Mapping[int, str]) -> None:
    """Audit a future explicit split map; this export itself assigns development only."""
    if set(assignments) != {r["sample_index"] for r in records} or any(
        type(i) is not int for i in assignments
    ):
        raise ValueError("partition map must cover the exact sample inventory")
    occupied: dict[str, str] = {}
    for row in records:
        split = assignments[row["sample_index"]]
        if split not in {"development", "train", "validation", "test"}:
            raise ValueError("unknown partition name")
        group = row["source_physical_group"]
        if group in occupied and occupied[group] != split:
            raise ValueError("same source physical group crosses partitions")
        occupied[group] = split


def build_instrument_dataset(config_path: Path) -> BuiltInstrumentDataset:
    path = config_path.resolve()
    config = _config(path)
    sources, bindings = [], [_source(path), _source(Path(__file__)), _source(Path(units.__file__))]
    for root in config.job_directories:
        source = _load_source_job(root)
        sources.append(source)
        spec = _read(root / durable.SPEC_NAME)
        bindings.extend(
            _source(root / name)
            for name in (*durable.SNAPSHOTS, durable.SPEC_NAME, durable.STATE_NAME)
        )
        if (root / durable.CLAIM_NAME).exists():
            bindings.append(_source(root / durable.CLAIM_NAME))
        bindings.extend(spec["source_bindings"])
        bindings.extend(
            _source(root / r["path"]) for r in jobs.inspect_instrument_job(root)["artifacts"]
        )
    unique = {r["path"]: dict(path=r["path"], sha256=r["sha256"]) for r in bindings}
    _check_sources(list(unique.values()))
    settings = InstrumentDatasetSettings.model_validate(
        {key: getattr(config, key) for key in InstrumentDatasetSettings.model_fields}
    )
    built = assemble_instrument_dataset(settings, sources)
    built.payload.update(
        source_binding="verified_file_bound",
        config_path=str(path),
        source_bindings=[unique[key] for key in sorted(unique)],
    )
    return built


def _csv(payload: dict[str, Any]) -> bytes:
    stream = io.StringIO(newline="")
    fields = (
        "sample_index",
        "profile_id",
        "job_id",
        "job_sample_index",
        "job_case_index",
        "case_id",
        "domain_row_index",
        "source_physical_group",
        "realization_id",
        "duplicate_of_sample_index",
        "split",
        "job_status",
        "case_status",
        "status",
        "noise_mode",
        "exposure_s",
        "eligible_for_model",
        "eligibility_reason",
        "usable_feature_count",
    )
    writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(payload["sample_records"])
    return stream.getvalue().encode("utf-8")


def _markdown(p: dict[str, Any], language: str) -> str:
    text = (
        "# M1 多仪器模拟数据导出\n\n"
        "全部槽位保存。每种仪器使用独立原生像素 NPZ；不插值、不归一化、不拟合或训练。"
        "标签来自配置真值，温度以激发温度 K 表示，不是电子温度。所有样本为 development；"
        "不是独立测试集。相同六参数与冻结来源共享物理组，排除仪器、曝光和噪声身份。"
        "重复观测标记而不删除；默认模型资格排除噪声关闭与重复记录。"
        "失败任务的计划槽位来自冻结请求，计数为 NaN，不使用未核实的部分结果。"
        "view 默认返回全槽位；eligible_only=True 显式选择模型资格。原始值保留，"
        "安全视图对不可用像素填零并同时返回掩码。\n\n"
        if language == "zh"
        else "# M1 native-instrument simulation dataset export\n\n"
        "All slots are retained in independent native-grid NPZ domains. No interpolation, fitted "
        "normalization, inference or training. Labels are configured truth; temperature is "
        "excitation "
        "temperature in K, not electron temperature. All rows are development, not an independent "
        "test set. Exact six parameters and frozen source context define a group, excluding "
        "instrument/exposure/noise identity. Duplicates are marked, not deleted; default model "
        "eligibility excludes noise-off/duplicate rows. Failed jobs retain planned slots with NaN "
        "counts, not unchecked partial results. Views default to all slots; eligible_only=True "
        "is explicit. Raw values are retained; safe views zero-fill invalid pixels and return "
        "masks.\n\n"
    )
    text += (
        f"Dataset: `{p['settings']['dataset_id']}`\n\n"
        f"{p['case_count']} cases · {p['sample_count']} rows · "
        f"{p['physical_group_count']} physical groups · {p['eligible_row_count']} eligible rows\n\n"
        "| Profile | Native pixels | Stored rows | Eligible rows | Physical groups |\n"
        "|---|---:|---:|---:|---:|\n"
    )
    for domain in p["domains"]:
        text += (
            f"| {domain['profile_id']} | {domain['instrument']['pixel_count']} | "
            f"{domain['sample_count']} | {domain['eligible_row_count']} | "
            f"{domain['physical_group_count']} |\n"
        )
    text += "\n[Sample index](sample-index.csv) · [Manifest](instrument-dataset.manifest.json)\n"
    return text


def _inventory(root: Path) -> dict[str, str]:
    result = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise ValueError("dataset artifact escape")
        if path.relative_to(root).as_posix() in {
            STATE,
            "instrument-dataset.pending.json",
            MANIFEST,
        }:
            continue
        if path.is_file():
            result[path.relative_to(root).as_posix()] = file_sha256(path)
    return result


def _write_state(root: Path, state: dict[str, Any]) -> None:
    clean = {k: v for k, v in state.items() if k != "content_sha256"}
    state["content_sha256"] = _digest(clean)
    temporary = root / "instrument-dataset.pending.json"
    with temporary.open("wb") as stream:
        stream.write(_canonical(state) + b"\n")
        stream.flush()
        os.fsync(stream.fileno())
    replace_with_retry(temporary, root / STATE)


def _check_destination(config_path: Path, root: Path) -> None:
    for job in _config(config_path).job_directories:
        spec = _read(job / durable.SPEC_NAME)
        protected = [
            job,
            *[
                Path(r["path"]).parent.resolve()
                for r in spec["source_bindings"]
                if r["role"] == "source_demo_manifest"
            ],
        ]
        if any(root.is_relative_to(p) or p.is_relative_to(root) for p in protected):
            raise ValueError("dataset/input source directory overlap")


def write_instrument_dataset(built: BuiltInstrumentDataset, directory: Path) -> Path:
    root = directory.resolve()
    if root.exists():
        raise FileExistsError("refusing to overwrite instrument dataset")
    if built.payload["source_binding"] != "verified_file_bound":
        raise ValueError(
            "file-bound dataset required; unbound fixtures cannot claim checked provenance"
        )
    _check_sources(built.payload["source_bindings"])
    _check_destination(Path(built.payload["config_path"]), root)
    root.mkdir(parents=True, exist_ok=False)
    state: dict[str, Any] = dict(
        schema_version="1.0.0",
        method=METHOD,
        status="writing",
        error=None,
        dataset_directory=str(root),
        created_utc=datetime.now(UTC).isoformat(),
        manifest_sha256=None,
        artifacts={},
        duration_s=None,
    )
    _write_state(root, state)
    started = perf_counter()
    try:
        (root / "domains").mkdir()
        for domain in built.payload["domains"]:
            arrays_to_save: dict[str, Any] = dict(built.domains[domain["profile_id"]])
            np.savez_compressed(root / domain["array_file"], **arrays_to_save)
        (root / "sample-index.csv").write_bytes(_csv(built.payload))
        for language in ("zh", "en"):
            (root / f"instrument-dataset.{language}.md").write_bytes(
                _markdown(built.payload, language).encode("utf-8")
            )
        _check_sources(built.payload["source_bindings"])
        payload = dict(built.payload, output_hashes=_inventory(root))
        (root / MANIFEST).write_bytes(_canonical(payload) + b"\n")
        state.update(status="completed", manifest_sha256=file_sha256(root / MANIFEST))
    except Exception as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
        raise
    finally:
        state.update(artifacts=_inventory(root), duration_s=perf_counter() - started)
        _write_state(root, state)
    return root


def export_instrument_dataset(config_path: str | Path, directory: str | Path) -> Path:
    path, root = Path(config_path).resolve(), Path(directory).resolve()
    if root.exists():
        raise FileExistsError("refusing to overwrite instrument dataset")
    _check_destination(path, root)
    return write_instrument_dataset(build_instrument_dataset(path), root)


def inspect_instrument_dataset(directory: str | Path) -> dict[str, Any]:
    root = Path(directory).resolve()
    state = _read(root / STATE)
    clean = {k: v for k, v in state.items() if k != "content_sha256"}
    if (
        state["method"] != METHOD
        or state["schema_version"] != "1.0.0"
        or state["dataset_directory"] != str(root)
        or state["content_sha256"] != _digest(clean)
        or state["status"] not in {"writing", "completed", "failed"}
    ):
        raise ValueError("dataset state identity/checksum mismatch")
    if state["status"] != "writing":
        if (
            state["artifacts"] != _inventory(root)
            or not np.isfinite(state["duration_s"])
            or state["duration_s"] < 0
        ):
            raise ValueError("dataset artifact/duration mismatch")
        if state["status"] == "failed" and not state["error"]:
            raise ValueError("failed dataset must preserve error")
        if state["status"] == "completed" and (
            state["error"] is not None or file_sha256(root / MANIFEST) != state["manifest_sha256"]
        ):
            raise ValueError("dataset manifest hash mismatch")
    return state


def validate_instrument_dataset(directory: str | Path) -> None:
    """Replay the saved source projection exactly, including failures; no new evaluator/draws."""
    root = Path(directory).resolve()
    if inspect_instrument_dataset(root)["status"] != "completed":
        raise ValueError("completed dataset required")
    payload = _read(root / MANIFEST)
    _check_sources(payload["source_bindings"])
    expected = build_instrument_dataset(Path(payload["config_path"]))
    if {k: v for k, v in payload.items() if k != "output_hashes"} != expected.payload or payload[
        "output_hashes"
    ] != _inventory(root):
        raise ValueError("dataset source/metadata replay mismatch")
    required = {"sample-index.csv", "instrument-dataset.zh.md", "instrument-dataset.en.md"}
    required.update(d["array_file"] for d in payload["domains"])
    if set(payload["output_hashes"]) != required:
        raise ValueError("dataset artifact inventory mismatch")
    for domain in payload["domains"]:
        with np.load(root / domain["array_file"], allow_pickle=False) as stored:
            original = expected.domains[domain["profile_id"]]
            if set(stored.files) != set(original):
                raise ValueError("dataset array replay inventory mismatch")
            for key, value in original.items():
                equal = (
                    np.array_equal(stored[key], value, equal_nan=True)
                    if value.dtype.kind in "fc"
                    else np.array_equal(stored[key], value)
                )
                if (
                    stored[key].dtype != value.dtype
                    or stored[key].shape != value.shape
                    or not equal
                ):
                    raise ValueError("dataset array replay mismatch: " + key)
    if (root / "sample-index.csv").read_bytes() != _csv(payload):
        raise ValueError("dataset CSV replay mismatch")
    for language in ("zh", "en"):
        if (root / f"instrument-dataset.{language}.md").read_text("utf-8") != _markdown(
            payload, language
        ):
            raise ValueError("dataset Markdown replay mismatch")


def load_instrument_dataset(directory: str | Path) -> InstrumentDataset:
    root = Path(directory).resolve()
    validate_instrument_dataset(root)
    payload = _read(root / MANIFEST)
    domains = {}
    for domain in payload["domains"]:
        with np.load(root / domain["array_file"], allow_pickle=False) as stored:
            domains[domain["profile_id"]] = {k: stored[k].copy() for k in stored.files}
    return InstrumentDataset(payload, domains)

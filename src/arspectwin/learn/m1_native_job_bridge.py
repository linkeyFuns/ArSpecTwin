"""Explicit saved-simulation job to latest frozen feature-model bridge."""

from __future__ import annotations

import csv
import io
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field

from arspectwin.datasets.m1_instrument import _source_context
from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.instrument import load_general_spectrometer_config
from arspectwin.learn.m1_frozen_predictor import (
    FrozenFeaturePredictors,
    canonical,
    merge_sources,
    parameters,
    pin,
    read_json,
)
from arspectwin.learn.m1_native_feature_adapter import (
    FrozenProjectionCatalog,
    NativeObservation,
    ProjectedObservation,
    feature_observation,
    project_native,
)
from arspectwin.schemas import StrictModel
from arspectwin.simulate import m1_instrument_job as jobs
from arspectwin.simulate import m1_simulation_job as durable

METHOD = "saved_native_job_to_latest_frozen_feature_predictions"
JOB_KEYS = ("pixel_centers_m", "sampled_counts", "sigma_counts", "usable_mask", "sample_case_index")


class BridgeConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    bridge_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
    training_directory: Path
    common_geometry_directory: Path
    local_geometry_directory: Path
    expected_common_feature_count: int = Field(ge=1)
    expected_local_feature_count: int = Field(ge=1)


@dataclass(frozen=True)
class NativeJob:
    directory: Path
    job_id: str
    profile_id: str
    observations: tuple[NativeObservation, ...]
    records: tuple[dict[str, Any], ...]
    sources: list[dict[str, Any]]


def json_safe(value: Any) -> Any:
    """JSON null corresponds to NaN in NPZ; status/mask always accompanies it."""
    if isinstance(value, np.ndarray):
        return json_safe(value.tolist())
    if isinstance(value, dict):
        return {key: json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    if isinstance(value, (float, np.floating)):
        return float(value) if np.isfinite(value) else None
    if isinstance(value, np.generic):
        return value.item()
    return value


def read_native_job(directory: Path, catalog: FrozenProjectionCatalog) -> NativeJob:
    """Hash-only job admission; never call full physical replay or read expected/truth arrays."""
    root = directory.resolve()
    if any(path.is_symlink() for path in (directory, *directory.parents)):
        raise ValueError("native job path cannot use symlinks")
    state = read_json(root / durable.STATE_NAME)
    if state["method"] != jobs.METHOD:
        raise ValueError(
            "latest bridge requires an instrument-profile job, not the8192 reference backend"
        )
    state = jobs.inspect_instrument_job(root)
    if state["status"] != "completed":
        raise ValueError(
            "completed source job required; failed/nonterminal jobs retain admission errors"
        )
    spec = read_json(root / durable.SPEC_NAME)
    if _source_context(spec) != catalog.predictors.cohort["source_context_id"]:
        raise ValueError("job source recipe context differs from frozen learning context")
    sources = [dict(r, role=r.get("role", "saved_job_source")) for r in spec["source_bindings"]]
    sources += [
        pin(root / name)
        for name in (*durable.SNAPSHOTS, durable.SPEC_NAME, durable.STATE_NAME, durable.CLAIM_NAME)
    ]
    sources += [
        dict(role="saved_job_artifact", path=str(root / r["path"]), sha256=r["sha256"])
        for r in state["artifacts"]
    ]
    check_sources(sources)
    manifest_path, array_path = (
        root / "outputs/m1-operating-sweep.manifest.json",
        root / "outputs/m1-operating-sweep.npz",
    )
    payload = read_json(manifest_path)
    if state["result"]["manifest_sha256"] != pin(manifest_path)["sha256"]:
        raise ValueError("saved job manifest hash mismatch")
    instrument = payload["instrument_profile"]
    profile = instrument["profile_id"]
    if profile not in catalog.bundles:
        raise ValueError("job instrument profile is not in the latest model inventory")
    bundle = catalog.bundles[profile]
    expected = catalog.predictors.cohort["nominal_profiles"][profile]
    if instrument != expected:
        raise ValueError("job nominal instrument contract mismatch")
    loaded = load_general_spectrometer_config(instrument["instrument_config_path"])
    if loaded.file_hash != bundle.instrument_config_sha256 or not np.array_equal(
        loaded.model.pixel_edges_m, bundle.common.pixel_edges_m
    ):
        raise ValueError("job configured pixel edges/hash differ from frozen operators")
    with np.load(array_path, allow_pickle=False) as raw:
        arrays = {key: raw[key].copy() for key in JOB_KEYS}
    count, pixel_count = payload["sample_count"], len(bundle.local.pixel_centers_m)
    records = payload["sample_records"]
    cases = payload["case_records"]
    if (
        len(records) != count
        or len({r["sample_index"] for r in records}) != count
        or arrays["sample_case_index"].shape != (count,)
    ):
        raise ValueError("job sample inventory/index mismatch")
    if (
        any(
            arrays[key].shape != (count, pixel_count)
            for key in ("sampled_counts", "sigma_counts", "usable_mask")
        )
        or arrays["usable_mask"].dtype != np.bool_
    ):
        raise ValueError("job native observable dimensions/mask mismatch")
    if not np.array_equal(arrays["pixel_centers_m"], loaded.model.pixel_centers_m):
        raise ValueError("job native pixel centers differ from bound instrument")
    observations, kept = [], []
    for index, row in enumerate(records):
        case_index = row["case_index"]
        if (
            row["sample_index"] != index
            or type(case_index) is not int
            or not 0 <= case_index < len(cases)
            or arrays["sample_case_index"][index] != case_index
        ):
            raise ValueError("job observable row/case alignment mismatch")
        case = cases[case_index]
        if case["case_index"] != case_index or row["case_id"] != case["case_id"]:
            raise ValueError("job observable case identity mismatch")
        source_status = (
            row["status"]
            if case["status"] in {"ready", "saturation_limited"}
            else "upstream_case_failed"
        )
        observation = NativeObservation(
            schema_version="1.0.0",
            observation_id=f"{state['job_id']}:{index}",
            source_kind="simulation_development",
            profile_id=profile,
            instrument_config_sha256=bundle.instrument_config_sha256,
            wavelength_medium=bundle.wavelength_medium,
            metadata_SI=bundle.metadata_SI,
            pixel_edges_m=tuple(loaded.model.pixel_edges_m),
            pixel_centers_m=tuple(arrays["pixel_centers_m"]),
            observed_counts=tuple(arrays["sampled_counts"][index]),
            sigma_counts=tuple(arrays["sigma_counts"][index]),
            usable_mask=tuple(arrays["usable_mask"][index].tolist()),
            exposure_s=case["exposure_s"],
            noise_mode=row["noise_mode"],
            source_status=source_status,
        )
        observations.append(observation)
        kept.append(
            dict(
                observation_id=observation.observation_id,
                job_id=state["job_id"],
                source_job_directory=str(root),
                source_sample_index=index,
                case_id=row["case_id"],
                case_index=case_index,
                profile_id=profile,
                noise_mode=row["noise_mode"],
                source_status=source_status,
                exposure_s=case["exposure_s"],
            )
        )
    check_sources(sources)
    return NativeJob(root, state["job_id"], profile, tuple(observations), tuple(kept), sources)


def projection_arrays(projected: list[ProjectedObservation], b: int, q: int) -> dict[str, Any]:
    return {
        name: np.asarray(
            [getattr(p, name) for p in projected],
            dtype=bool if name.endswith("mask") else "U40" if name.endswith("status") else float,
        ).reshape((len(projected), *shape))
        for name, shape in (
            ("common_rate_counts_s", (b,)),
            ("local_rate_counts_s", (q,)),
            ("common_plus_local_rate_counts_s", (b + q,)),
            ("common_valid_mask", (b,)),
            ("local_valid_mask", (q,)),
            ("common_feature_status", (b,)),
            ("local_feature_status", (q,)),
            ("joint_covariance_counts2_s2", (b + q, b + q)),
        )
    }


class NativeJobBridge:
    def __init__(self, config_path: str | Path):
        self.path = Path(config_path).resolve()
        cfg = BridgeConfig.model_validate(yaml.safe_load(self.path.read_text("utf-8")))
        cfg = cfg.model_copy(
            update={
                key: (self.path.parent / getattr(cfg, key)).resolve()
                for key in (
                    "training_directory",
                    "common_geometry_directory",
                    "local_geometry_directory",
                )
            }
        )
        self.config = cfg
        self.predictors = FrozenFeaturePredictors(cfg.training_directory)
        self.catalog = FrozenProjectionCatalog(
            self.predictors, cfg.common_geometry_directory, cfg.local_geometry_directory
        )
        if (
            self.predictors.cohort["feature_counts"]["common_only"]
            != cfg.expected_common_feature_count
            or self.predictors.cohort["feature_counts"]["local_only"]
            != cfg.expected_local_feature_count
        ):
            raise ValueError("declared native projection feature dimensions mismatch")
        workspace = Path(__file__).resolve().parents[3]
        self.sources = merge_sources(
            [
                *self.catalog.sources,
                pin(self.path),
                pin(Path(__file__)),
                pin(workspace / "workflows/predict_native_jobs.py"),
            ]
        )
        check_sources(self.sources)

    def run(
        self, job_directories: list[Path], output: Path, model_ids: list[str] | None = None
    ) -> dict[str, Any]:
        """Explicit run; independent output, no source mutation, no truth-based metrics."""
        directories = [p.resolve() for p in job_directories]
        arms = self.predictors.arm_ids if model_ids is None else list(model_ids)
        if (
            not directories
            or len(set(directories)) != len(directories)
            or not arms
            or len(set(arms)) != len(arms)
            or any(arm not in self.predictors.models for arm in arms)
        ):
            raise ValueError("unique nonempty source jobs and known model IDs required")
        root = output.resolve()
        workspace = Path(__file__).resolve().parents[3]
        protected = [
            self.predictors.root,
            self.predictors.intake_root,
            self.catalog.common_root,
            self.catalog.local_root,
            *directories,
            *(
                workspace / name
                for name in ("src", "tests", "configs", "workflows", "data", "docs")
            ),
        ]
        if any(root.is_relative_to(p) or p.is_relative_to(root) for p in protected):
            raise ValueError("native bridge output must be independent of all protected sources")
        check_sources(self.sources)
        root.mkdir(parents=True, exist_ok=False)
        state: dict[str, Any] = dict(
            schema_version="1.0.0",
            method=METHOD,
            status="running",
            created_utc=datetime.now(UTC).isoformat(),
            error=None,
        )
        state_path = root / "bridge.state.json"
        state_path.write_bytes(canonical(state))
        all_sources = list(self.sources)
        projected: list[ProjectedObservation] = []
        rows: list[dict[str, Any]] = []
        results: list[dict[str, Any]] = []
        job_records: list[dict[str, Any]] = []
        (root / "requests").mkdir()
        try:
            for directory in directories:
                job_record: dict[str, Any] = dict(
                    directory=str(directory),
                    status="failed_admission",
                    error=None,
                    sample_count=None,
                )
                try:
                    job = read_native_job(directory, self.catalog)
                except (ValueError, OSError, KeyError, IndexError) as error:
                    job_record["error"] = dict(type=type(error).__name__, message=str(error))
                    # Bind available inputs even when admission fails; do not conceal it.
                    all_sources.extend(
                        pin(directory / name)
                        for name in (durable.STATE_NAME, durable.SPEC_NAME)
                        if (directory / name).is_file()
                    )
                    job_records.append(job_record)
                    continue
                all_sources += job.sources
                job_record.update(
                    status="processed",
                    job_id=job.job_id,
                    profile_id=job.profile_id,
                    sample_count=len(job.observations),
                )
                job_records.append(job_record)
                bundle = self.catalog.bundles[job.profile_id]
                for observation, source_row in zip(job.observations, job.records, strict=True):
                    p = project_native(observation, bundle)
                    global_index = len(rows)
                    projected.append(p)
                    rows.append(
                        dict(
                            source_row,
                            global_observation_index=global_index,
                            projection_status=p.status,
                            eligible_for_prediction=p.eligible,
                            eligibility_reason=p.eligibility_reason,
                            error=p.error,
                            projection_evaluation_count=p.projection_evaluation_count,
                            valid_common_feature_count=int(p.common_valid_mask.sum()),
                            valid_local_feature_count=int(p.local_valid_mask.sum()),
                        )
                    )
                    first_result = len(results)
                    try:
                        for arm in arms:
                            result: dict[str, Any]
                            if p.status.startswith("failed"):
                                result = dict(
                                    observation_id=observation.observation_id,
                                    model_id=arm,
                                    status=p.status,
                                    parameters=parameters(),
                                    warnings=[],
                                    error=p.error,
                                    prediction_evaluation_count=0,
                                )
                            else:
                                packet = feature_observation(
                                    observation, p, self.predictors.contracts[arm]
                                )
                                result = self.predictors.predict_features(arm, packet)
                            results.append(
                                dict(
                                    result,
                                    global_observation_index=global_index,
                                    result_kind="native_job_frozen_feature_prediction",
                                )
                            )
                    except BaseException as error:
                        results.append(
                            dict(
                                observation_id=observation.observation_id,
                                model_id=arm,
                                global_observation_index=global_index,
                                status="failed_prediction_boundary",
                                parameters=parameters(),
                                warnings=[],
                                error=dict(type=type(error).__name__, message=str(error)),
                                prediction_evaluation_count=None,
                            )
                        )
                        raise
                    finally:
                        (root / "requests" / f"observation-{global_index:06d}.json").write_bytes(
                            canonical(
                                json_safe(
                                    dict(
                                        record=rows[-1],
                                        results=results[first_result:],
                                        common_plus_local_rate_counts_s=p.common_plus_local_rate_counts_s,
                                        common_valid_mask=p.common_valid_mask,
                                        local_valid_mask=p.local_valid_mask,
                                    )
                                )
                            )
                        )
            all_sources = merge_sources(all_sources)
            check_sources(all_sources)
            (root / "bridge.inputs.json").write_bytes(
                canonical(
                    dict(
                        schema_version="1.0.0",
                        method=METHOD,
                        bridge_id=self.config.bridge_id,
                        source_bindings=all_sources,
                        source_jobs=[str(p) for p in directories],
                        model_ids=arms,
                        feature_contracts=self.predictors.contracts,
                        numerical_input_policy=(
                            "whitelisted observables only; no truth/expected arrays"
                        ),
                        new_training_requested=False,
                        new_cpu_propagation_requested=False,
                    )
                )
            )
            arrays = projection_arrays(
                projected,
                self.config.expected_common_feature_count,
                self.config.expected_local_feature_count,
            )
            np.savez_compressed(
                root / "features.npz",
                **arrays,
                eligible_for_prediction=np.asarray([p.eligible for p in projected], bool),
                exposure_s=np.asarray([r["exposure_s"] for r in rows]),
            )
            (root / "observation-index.json").write_bytes(
                canonical(json_safe(dict(records=rows, jobs=job_records)))
            )
            (root / "predictions.json").write_bytes(canonical(json_safe(dict(records=results))))
            csv_stream = io.StringIO(newline="")
            fields = [
                "observation_id",
                "model_id",
                "status",
                "name",
                "unit_SI",
                "value_SI",
                "prediction_evaluation_count",
            ]
            writer = csv.DictWriter(
                csv_stream, fieldnames=fields, extrasaction="ignore", lineterminator="\n"
            )
            writer.writeheader()
            for result in results:
                for parameter in result["parameters"]:
                    writer.writerow(dict(result, **parameter))
            (root / "predictions-SI.csv").write_text(csv_stream.getvalue(), encoding="utf-8")
            counts = dict(
                source_job_count=len(job_records),
                source_job_status_counts=dict(Counter(j["status"] for j in job_records)),
                observation_count=len(rows),
                eligible_observation_count=sum(p.eligible for p in projected),
                projection_status_counts=dict(Counter(p.status for p in projected)),
                result_status_counts=dict(Counter(r["status"] for r in results)),
                projection_evaluation_count=sum(p.projection_evaluation_count for p in projected),
                prediction_evaluation_count=sum(r["prediction_evaluation_count"] for r in results),
                new_cpu_propagation_count=0,
                new_training_count=0,
                new_inverse_fit_count=0,
            )
            final_status = (
                "completed_with_failures"
                if any(j["status"] != "processed" for j in job_records)
                or any(r["status"].startswith("failed") for r in results)
                else "completed"
            )
            for lang in ("zh", "en"):
                (root / f"bridge.{lang}.md").write_text(report(counts, lang), encoding="utf-8")
            check_sources(all_sources)
            state.update(status=final_status, counts=counts, source_binding_count=len(all_sources))
        except BaseException as error:
            state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
            (root / "observation-index.json").write_bytes(
                canonical(json_safe(dict(records=rows, jobs=job_records)))
            )
            (root / "predictions.json").write_bytes(canonical(json_safe(dict(records=results))))
            (root / "bridge.inputs.json").write_bytes(
                canonical(
                    dict(source_bindings=merge_sources(all_sources), method=METHOD, status="failed")
                )
            )
            if projected:
                np.savez_compressed(
                    root / "features.npz",
                    **projection_arrays(
                        projected,
                        self.config.expected_common_feature_count,
                        self.config.expected_local_feature_count,
                    ),
                )
            state_path.write_bytes(canonical(state))
            raise
        state_path.write_bytes(canonical(state))
        manifest = dict(
            schema_version="1.0.0",
            method=METHOD,
            status=state["status"],
            counts=state["counts"],
            source_bindings=all_sources,
            feature_unit="counts/s",
            conditional_covariance_unit="counts^2/s^2",
            truth_used_for_prediction=False,
            output_hashes={
                p.relative_to(root).as_posix(): pin(p)["sha256"]
                for p in root.rglob("*")
                if p.is_file()
            },
        )
        (root / "bridge.manifest.json").write_bytes(canonical(manifest))
        return state


def report(counts: dict[str, Any], lang: str) -> str:
    zh = lang == "zh"
    title = (
        "保存模拟任务到最新六模型的特征桥接"
        if zh
        else "Saved simulation jobs to latest frozen feature models"
    )
    note = (
        "使用冻结的共同波段与原生局部算子，计数只除以曝光一次。缺失为NaN／JSON null，"
        "失败和无噪参考保留；不填零、不重新训练、正演或反演。激发温度不是电子温度。"
        "条件计数协方差不是参数后验。"
        if zh
        else "Frozen common/local operators; divide counts by exposure once. Missing values remain "
        "NaN/JSON null, failures and noise-off references retained. No imputation, retraining, "
        "forward or inverse fitting. Excitation temperature is not electron temperature. "
        "Conditional feature covariance is not a parameter posterior."
    )
    return (
        f"# {title}\n\n{note}\n\n```json\n{canonical(counts).decode()}\n```\n\n"
        "[SI predictions](predictions-SI.csv) · [Predictions](predictions.json) · "
        "[Observation status](observation-index.json) · [Features](features.npz) · "
        "[Manifest](bridge.manifest.json)\n"
    )

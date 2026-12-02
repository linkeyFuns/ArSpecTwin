"""Independent, durable frozen-model inference sidecars for completed CPU jobs."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import sys
from collections import Counter
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field, model_validator
from scipy.constants import Boltzmann, elementary_charge

from arspectwin.atomic import file_sha256
from arspectwin.datasets.m1_learning import TARGET_NAMES, TARGET_UNITS
from arspectwin.learn import saved_prediction
from arspectwin.learn.saved_prediction import ModelReference, SpectrumBatch, load_saved_predictor
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_simulation_job import (
    SPEC_NAME,
    _canonical,
    inspect_m1_simulation_job,
    validate_m1_simulation_job,
)
from arspectwin.simulate.m1_simulation_job import (
    STATE_NAME as JOB_STATE,
)

STATE = "prediction.state.json"
INPUTS = "prediction.inputs.json"
MANIFEST = "job-predictions.manifest.json"
ARRAYS = "job-predictions.npz"
SIDECAR = "predictions.v0.1.0"


class JobModelRegistry(StrictModel):
    schema_version: Literal["1.0.0"]
    models: tuple[ModelReference, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_ids(self) -> JobModelRegistry:
        if len({m.model_id for m in self.models}) != len(self.models):
            raise ValueError("duplicate model IDs")
        return self


def _read(path: Path) -> dict[str, Any]:
    return dict(json.loads(path.read_text(encoding="utf-8")))


def _source(path: Path) -> dict[str, str]:
    return dict(path=str(path.resolve()), sha256=file_sha256(path))


def _checked(records: list[dict[str, str]]) -> None:
    for r in records:
        if file_sha256(r["path"]) != r["sha256"]:
            raise ValueError("source changed: " + r["path"])


def _lineage(records: list[dict[str, str]]) -> list[dict[str, str]]:
    """Freeze validated transitive sources and outputs, not just the weight file."""
    seen: dict[str, dict[str, str]] = {}
    pending = list(records)
    while pending:
        r = pending.pop()
        path = Path(r["path"]).resolve()
        key = str(path)
        if key in seen:
            if seen[key]["sha256"] != r["sha256"]:
                raise ValueError("conflicting source hashes")
            continue
        seen[key] = dict(path=key, sha256=r["sha256"])
        _checked([seen[key]])
        if path.name.endswith(".manifest.json"):
            p = _read(path)
            pending.extend(p.get("source_records", []))
            pending.extend(
                dict(path=str(path.parent / n), sha256=h)
                for n, h in p.get("output_hashes", {}).items()
            )
    return list(seen.values())


class FrozenJobPredictors:
    """Load/replay once on the worker; recheck all cached source hashes before reuse."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path).resolve()
        self.config = JobModelRegistry.model_validate(yaml.safe_load(self.path.read_text("utf-8")))
        self.source_records = [
            _source(self.path),
            _source(Path(__file__)),
            _source(Path(saved_prediction.__file__)),
        ]
        self.models: list[Any] | None = None

    def load(self) -> list[Any]:
        _checked(self.source_records)
        if self.models is None:
            models = [
                load_saved_predictor(
                    r.model_copy(update={"directory": (self.path.parent / r.directory).resolve()})
                )
                for r in self.config.models
            ]
            self.source_records = _lineage(
                [*self.source_records, *(s for m in models for s in m.source_records)]
            )
            self.models = models
        return self.models


def prepare_job_batch(job_directory: str | Path) -> tuple[SpectrumBatch, dict[str, Any]]:
    """No truth field is supplied to SpectrumBatch; all native detector slots survive."""
    root = Path(job_directory).resolve()
    p = _read(root / "outputs/m1-operating-sweep.manifest.json")
    with np.load(root / "outputs/m1-operating-sweep.npz", allow_pickle=False) as a:
        arrays = {k: a[k].copy() for k in a.files}
    records, cases = p["sample_records"], p["case_records"]
    n = len(records)
    mapping = np.asarray([r["case_index"] for r in records])
    if (
        arrays["sampled_counts"].shape[0] != n
        or not np.array_equal(mapping, arrays["sample_case_index"])
        or any(
            r["sample_index"] != i or r["case_id"] != cases[r["case_index"]]["case_id"]
            for i, r in enumerate(records)
        )
    ):
        raise ValueError("sample/case alignment mismatch")
    sources = {r["role"]: r for r in p["source_records"]}
    instrument = sources["instrument_config"]
    _checked([instrument])
    medium = yaml.safe_load(Path(instrument["path"]).read_text("utf-8"))["wavelength_medium"]
    batch = SpectrumBatch(
        arrays["sampled_counts"],
        arrays["usable_mask"],
        np.asarray([cases[i]["exposure_s"] for i in mapping]),
        arrays["pixel_centers_m"],
        medium,
        "detector_integrated_counts",
        instrument["sha256"],
        tuple(f"{r['case_id']}:{r['draw_index']}" for r in records),
        np.asarray(
            [
                r["noise_mode"] != "off" and r["status"] in {"sampled", "saturation_limited"}
                for r in records
            ],
            dtype=bool,
        ),
        arrays["saturated_mask"],
        arrays["bad_pixel_mask"],
    )
    return batch, p


def configured_truth_SI(payload: dict[str, Any]) -> Any:
    """Convert legacy excitation eV to kelvin only for post-inference comparison."""
    truth = np.asarray(
        [
            payload["case_records"][r["case_index"]]["truth_physical"]
            for r in payload["sample_records"]
        ],
        dtype=float,
    )
    if truth.shape != (len(payload["sample_records"]), 6):
        raise ValueError("configured truth shape mismatch")
    truth[:, 0] *= elementary_charge / Boltzmann
    return truth


def _save_state(root: Path, state: dict[str, Any]) -> dict[str, Any]:
    state = {k: v for k, v in state.items() if k != "content_sha256"}
    state["updated_utc"] = datetime.now(UTC).isoformat()
    state["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(state)).hexdigest()
    temporary = root / "prediction.state.tmp"
    temporary.write_bytes(_canonical(state) + b"\n")
    temporary.replace(root / STATE)
    return state


def reserve_job_prediction(
    job_directory: str | Path, predictors: FrozenJobPredictors, output_directory: str | Path
) -> Path:
    job, root = Path(job_directory).resolve(), Path(output_directory).resolve()
    if job.is_relative_to(root) or root.is_relative_to(job / "outputs"):
        raise ValueError("prediction output must not overlap immutable job artifacts")
    state = inspect_m1_simulation_job(job)
    if state["status"] != "completed":
        raise ValueError("completed simulation job required")
    _checked(predictors.source_records)
    if root.exists():
        raise ValueError("prediction directory exists; refusing overwrite")
    sources = [
        _source(job / n)
        for n in (
            SPEC_NAME,
            JOB_STATE,
            "outputs/m1-operating-sweep.manifest.json",
            "outputs/m1-operating-sweep.npz",
        )
    ]
    inputs = dict(
        schema_version="1.0.0",
        job_directory=str(job),
        job_id=state["job_id"],
        registry_path=str(predictors.path),
        source_records=sources,
        registry_sha256=file_sha256(predictors.path),
        implementation_sha256=file_sha256(__file__),
    )
    root.mkdir(parents=True, exist_ok=False)  # Exclusive reservation; never automatic retries.
    (root / INPUTS).write_bytes(_canonical(inputs) + b"\n")
    _save_state(
        root,
        dict(
            schema_version="1.0.0",
            job_id=state["job_id"],
            status="queued",
            input_sha256=file_sha256(root / INPUTS),
            error=None,
            artifacts={},
        ),
    )
    return root


def _report_texts(p: dict[str, Any], predictions: Any, truth: Any) -> dict[str, str]:
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(
        [
            "model_id",
            "sample_id",
            "upstream_status",
            "status",
            "warnings",
            *["configured_" + n for n in TARGET_NAMES],
            *TARGET_NAMES,
        ]
    )
    for j, name in enumerate(p["model_order"]):
        for i, r in enumerate(p["records"][name]):
            writer.writerow(
                [
                    name,
                    r["sample_id"],
                    r["upstream_status"],
                    r["status"],
                    ";".join(r["warnings"]),
                    *truth[i],
                    *[
                        format(float(v), ".16g") if np.isfinite(v) else ""
                        for v in predictions[i, j]
                    ],
                ]
            )
    texts = {"predictions.csv": stream.getvalue()}
    for lang in ("zh", "en"):
        title = "新任务保存模型预测" if lang == "zh" else "Frozen-model prediction for a new job"
        note = (
            "配置真值仅在预测后作对照，不进入模型；激发温度不是电子温度。理想谱和上游失败样本"
            "保留为 excluded_source，并记录原因。QC 不是置信区间；此对照不选择或推广模型。"
            if lang == "zh"
            else "Configured truth is compared after inference, never passed to the model. "
            "Excitation temperature is not electron temperature. Ideal and upstream-failed "
            "rows are retained as excluded_source with reasons. QC is not uncertainty; "
            "this comparison neither selects nor promotes a model."
        )
        lines = [
            f"# {title}",
            "",
            note,
            "",
            f"Job: `{p['job_id']}`",
            "",
            "New fits / physical simulations / noise draws: **0 / 0 / 0**.",
            "",
            "| Model | Status | Rows |",
            "|---|---|---:|",
        ]
        for name in p["model_order"]:
            lines.extend(
                f"| {name} | {s} | {n} |"
                for s, n in sorted(Counter(r["status"] for r in p["records"][name]).items())
            )
        lines += [
            "",
            "SI: "
            + "; ".join(f"{n} [{u}]" for n, u in zip(TARGET_NAMES, TARGET_UNITS, strict=True)),
            "",
            "predictions.csv / job-predictions.npz: every retained sample and model.",
            "",
        ]
        texts[f"job-predictions.{lang}.md"] = "\n".join(lines)
    return texts


def run_reserved_job_prediction(
    job_directory: str | Path, predictors: FrozenJobPredictors, output_directory: str | Path
) -> dict[str, Any]:
    root, job = Path(output_directory).resolve(), Path(job_directory).resolve()
    state = inspect_job_prediction(root)
    if state["status"] != "queued":
        raise ValueError("prediction is not queued; refusing replay/overwrite")
    # Exclusive runner claim also rejects concurrent callers that read the same queued state.
    with (root / "runner.claim.json").open("xb") as stream:
        stream.write(_canonical(dict(started_utc=datetime.now(UTC).isoformat())) + b"\n")
    state = _save_state(root, dict(state, status="running"))
    start = perf_counter()
    try:
        inputs = _read(root / INPUTS)
        if (
            inputs["job_directory"] != str(job)
            or inputs["registry_path"] != str(predictors.path)
            or inputs["registry_sha256"] != file_sha256(predictors.path)
            or inputs["implementation_sha256"] != file_sha256(__file__)
        ):
            raise ValueError("reserved input/source mismatch")
        _checked(inputs["source_records"])
        validate_m1_simulation_job(job)  # One gate per inference run, not per HTTP poll.
        batch, payload = prepare_job_batch(job)
        models = predictors.load()
        results = [m.predict(batch) for m in models]
        predictions = np.stack([r.predictions_SI for r in results], axis=1)
        if predictions.shape != (len(batch.counts), len(models), 6) or any(
            len(r.records) != len(batch.counts) for r in results
        ):
            raise ValueError("prediction row/target shape mismatch")
        truth = configured_truth_SI(payload)  # Deliberately only after all model calls.
        records = {}
        for m, result in zip(models, results, strict=True):
            enriched = []
            for i, r in enumerate(result.records):
                if (
                    batch.sample_ids is None
                    or r["row_index"] != i
                    or r["sample_id"] != batch.sample_ids[i]
                ):
                    raise ValueError("prediction sample identity mismatch")
                source = payload["sample_records"][i]
                enriched.append(
                    dict(
                        r,
                        upstream_status=source["status"],
                        exclusion_reason=(
                            "noise_off"
                            if source["noise_mode"] == "off"
                            else "upstream_" + source["status"]
                        )
                        if not batch.requested[i]
                        else None,
                    )
                )
            records[m.reference.model_id] = enriched
        p = dict(
            schema_version="1.0.0",
            job_id=inputs["job_id"],
            model_order=[m.reference.model_id for m in models],
            records=records,
            model_references=[m.reference.model_dump(mode="json") for m in models],
            resolved_arms={m.reference.model_id: m.context["arm"] for m in models},
            source_records=[*inputs["source_records"], *predictors.source_records],
            target_names=list(TARGET_NAMES),
            target_units=list(TARGET_UNITS),
            sample_records=payload["sample_records"],
            model_contracts={m.reference.model_id: m.contract for m in models},
            excitation_eV_to_K=elementary_charge / Boltzmann,
            new_training_fit_count=0,
            new_physical_simulation_count=0,
            new_noise_draw_count=0,
            wall_time_s=perf_counter() - start,
            runtime_versions={
                "python": sys.version.split()[0],
                **{name: version(name) for name in ("numpy", "scipy", "pydantic")},
            },
        )
        _checked(p["source_records"])
        np.savez_compressed(
            root / ARRAYS,
            predictions_SI=predictions,
            configured_truth_SI=truth,
            exposure_s=batch.exposure_s,
            requested=batch.requested,
        )
        for name, content in _report_texts(p, predictions, truth).items():
            (root / name).write_text(content, encoding="utf-8", newline="\n")
        p["output_hashes"] = {
            n: file_sha256(root / n)
            for n in (ARRAYS, "predictions.csv", "job-predictions.zh.md", "job-predictions.en.md")
        }
        (root / MANIFEST).write_bytes(_canonical(p) + b"\n")
        state.update(
            status="completed",
            artifacts={**p["output_hashes"], MANIFEST: file_sha256(root / MANIFEST)},
            duration_s=p["wall_time_s"],
        )
    except BaseException as error:
        state.update(
            status="failed",
            duration_s=perf_counter() - start,
            error=dict(type=type(error).__name__, message=str(error)),
            artifacts={
                f.name: file_sha256(f)
                for f in root.iterdir()
                if f.is_file() and f.name not in {STATE, INPUTS, "runner.claim.json"}
            },
        )
        _save_state(root, state)
        if not isinstance(error, Exception):
            raise
        return state
    return _save_state(root, state)


def inspect_job_prediction(output_directory: str | Path) -> dict[str, Any]:
    root = Path(output_directory).resolve()
    p = _read(root / STATE)
    clean = {k: v for k, v in p.items() if k != "content_sha256"}
    if p["content_sha256"] != "sha256:" + hashlib.sha256(_canonical(clean)).hexdigest() or p[
        "input_sha256"
    ] != file_sha256(root / INPUTS):
        raise ValueError("prediction state/input hash mismatch")
    for name, digest in p["artifacts"].items():
        path = root / name
        if (
            path.is_symlink()
            or not path.resolve().is_relative_to(root)
            or file_sha256(path) != digest
        ):
            raise ValueError("prediction output hash mismatch")
    return p


def read_job_prediction(output_directory: str | Path) -> dict[str, Any]:
    root = Path(output_directory).resolve()
    if inspect_job_prediction(root)["status"] != "completed":
        raise ValueError("completed predictions required")
    p = _read(root / MANIFEST)
    with np.load(root / ARRAYS, allow_pickle=False) as a:
        for name in ("predictions_SI", "configured_truth_SI", "exposure_s", "requested"):
            value = a[name]
            converted: Any = (
                np.where(np.isfinite(value), value, None) if value.dtype.kind == "f" else value
            )
            p[name] = converted.tolist()
    # This reader checks the saved local snapshot, not a fresh scientific replay.
    return p

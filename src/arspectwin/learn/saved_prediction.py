"""Label-free, source-bound inference from frozen M1 models; no fitting or simulation."""

from __future__ import annotations

import csv
import html
import io
import json
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.atomic import file_sha256
from arspectwin.datasets.m1_learning import TARGET_NAMES, TARGET_UNITS, load_m1_learning_dataset
from arspectwin.learn import m1_branch_ablation as branch
from arspectwin.learn import m1_ridge as pixel
from arspectwin.learn import m1_summary_ridge as summary
from arspectwin.learn.branch_features import background_separation, branch_features
from arspectwin.learn.spectral_features import extract_features
from arspectwin.schemas import StrictModel

MANIFEST = "saved-predictions.manifest.json"
ARRAYS = "saved-predictions.npz"
REPLAY_ATOL = 1e-10  # normalized by each frozen model's training target scale


class ModelReference(StrictModel):
    model_id: str = Field(min_length=1)
    kind: Literal["pixel_ridge", "summary_ridge", "branch_ablation"]
    directory: Path
    arm: Literal["base", "branch", "branch_background"] | None = None

    @model_validator(mode="after")
    def check_arm(self) -> ModelReference:
        if self.arm is not None and self.kind != "branch_ablation":
            raise ValueError("arm only applies to branch_ablation")
        return self


class PredictionConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    run_id: str = Field(min_length=1)
    input_dataset_directory: Path
    models: tuple[ModelReference, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_ids(self) -> PredictionConfig:
        if len({m.model_id for m in self.models}) != len(self.models):
            raise ValueError("duplicate model IDs")
        return self


@dataclass(frozen=True)
class SpectrumBatch:
    counts: Any
    usable_mask: Any
    exposure_s: Any
    wavelength_m: Any
    wavelength_medium: str
    count_definition: str
    instrument_source_hash: str
    sample_ids: tuple[str, ...] | None = None
    requested: Any = None
    saturated_mask: Any = None
    bad_pixel_mask: Any = None


@dataclass(frozen=True)
class PredictionResult:
    predictions_SI: Any
    records: list[dict[str, Any]]


def _read(path: Path) -> dict[str, Any]:
    result: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return result


def _npz(path: Path) -> dict[str, Any]:
    with np.load(path, allow_pickle=False) as a:
        return {k: a[k].copy() for k in a.files}


def _source(role: str, path: Path) -> dict[str, str]:
    path = path.resolve()
    return dict(role=role, path=str(path), sha256=file_sha256(path))


@dataclass
class LoadedPredictor:
    reference: ModelReference
    model: Any
    contract: dict[str, Any]
    context: dict[str, Any]
    source_records: list[dict[str, str]]

    def _inputs(self, batch: SpectrumBatch) -> tuple[Any, ...]:
        c, m, t, w = (
            np.asarray(a)
            for a in (batch.counts, batch.usable_mask, batch.exposure_s, batch.wavelength_m)
        )
        if any(a.dtype.kind not in "iuf" for a in (c, t, w)):
            raise ValueError("input contract: real numeric counts/exposure/wavelength required")
        if c.ndim != 2 or m.shape != c.shape or m.dtype != np.bool_ or t.shape != (len(c),):
            raise ValueError("input contract: counts/mask/exposure shape or mask type")
        if w.shape != (c.shape[1],) or not np.isfinite(w).all():
            raise ValueError("input contract: wavelength shape/values")
        for name in ("wavelength_medium", "count_definition", "instrument_source_hash"):
            if getattr(batch, name) != self.contract[name]:
                raise ValueError("input contract: " + name + " mismatch")
        if np.array_equal(w, self.context["selected_axis"]):
            selection: Any = slice(None)
        elif np.array_equal(w, self.context["native_axis"]):
            selection = self.context["pixel_indices"]
        else:
            raise ValueError("input contract: exact saved wavelength axis required; no resampling")
        n = len(c)
        requested = np.ones(n, bool) if batch.requested is None else np.asarray(batch.requested)
        if requested.shape != (n,) or requested.dtype != np.bool_:
            raise ValueError("input contract: requested must be a boolean row mask")
        ids = batch.sample_ids or tuple(str(i) for i in range(n))
        if len(ids) != n or len(set(ids)) != n or any(not isinstance(v, str) for v in ids):
            raise ValueError("input contract: unique string sample IDs required")
        masks = []
        for supplied in (batch.saturated_mask, batch.bad_pixel_mask):
            a = np.zeros(c.shape, bool) if supplied is None else np.asarray(supplied)
            if a.dtype != np.bool_ or a.shape not in (c.shape, (c.shape[1],)):
                raise ValueError("input contract: saturation/bad-pixel mask shape/type")
            masks.append(np.broadcast_to(a, c.shape)[:, selection])
        return c[:, selection], m[:, selection], t, requested, ids, masks

    def predict(self, batch: SpectrumBatch) -> PredictionResult:
        """Preserve every row, including failed and intentionally excluded observations."""
        counts, mask, exposure, requested, ids, masks = self._inputs(batch)
        output = np.full((len(counts), len(TARGET_NAMES)), np.nan)
        records = []
        for i in range(len(counts)):
            record: dict[str, Any] = dict(
                row_index=i, sample_id=ids[i], warnings=[], usable_pixel_count=int(mask[i].sum())
            )
            status = None
            if not requested[i]:
                status = "excluded_source"
            elif not np.isfinite(exposure[i]) or exposure[i] <= 0:
                status = "failed_invalid_exposure"
            elif np.any(mask[i] & (masks[0][i] | masks[1][i])):
                status = "failed_mask_conflict"
            elif mask[i].sum() < self.contract["minimum_usable_pixels"]:
                status = "failed_insufficient_usable_pixels"
            elif not np.isfinite(counts[i, mask[i]]).all():
                status = "failed_nonfinite_usable_counts"
            elif np.any(counts[i, mask[i]] >= self.contract["full_well_counts"]):
                status = "failed_unmasked_saturation"
            if status is None:
                try:
                    y, invalid = self._predict_row(
                        counts[i : i + 1], mask[i : i + 1], exposure[i : i + 1]
                    )
                    record["invalid_feature_count"] = invalid
                    if invalid:
                        record["warnings"].append("training_mean_imputation")
                    if y.shape != (1, 6) or not np.isfinite(y).all():
                        status = "failed_nonfinite_prediction"
                    else:
                        output[i] = y[0]  # Never clip or substitute a failed estimate.
                        lo, hi = self.context["exposure_range_s"]
                        if not lo <= exposure[i] <= hi:
                            record["warnings"].append("exposure_outside_training_range")
                        if np.any(
                            (y[0] < self.context["target_min_SI"])
                            | (y[0] > self.context["target_max_SI"])
                        ):
                            record["warnings"].append("prediction_outside_training_range")
                        status = (
                            "predicted_nonphysical"
                            if pixel._physical_status(y[0]) != "predicted"
                            else ("predicted_with_warnings" if record["warnings"] else "predicted")
                        )
                except (ValueError, FloatingPointError, np.linalg.LinAlgError) as error:
                    status = "failed_feature_or_numerical"
                    record["error_type"], record["error_message"] = type(error).__name__, str(error)
            record["status"] = status
            records.append(record)
        return PredictionResult(output, records)

    def _predict_row(self, counts: Any, mask: Any, exposure: Any) -> tuple[Any, int]:
        if self.reference.kind == "pixel_ridge":
            return self.model.predict(counts, mask, exposure), int((~mask).sum())
        c = self.context
        f = extract_features(c["geometry"], counts, mask, exposure)
        if f.valid_line_count[0] < c["minimum_valid_lines"] or not f.background_valid[0]:
            raise ValueError("insufficient valid line/background summaries")
        values, valid = [f.values], [f.valid]
        if c["arm"] not in (None, "base"):
            b = branch_features(
                f.line_integral_counts_per_s,
                c["geometry"].line_centers_m,
                c["pairs"],
                c["response_endpoints_m"],
            )
            values.append(b.values)
            valid.append(b.valid)
            if c["arm"] == "branch_background":
                bg = background_separation(
                    c["selected_axis"],
                    counts,
                    mask,
                    exposure,
                    c["geometry"].line_centers_m,
                    c["geometry"].sideband_inner_m,
                    b.response_proxy,
                    c["response_endpoints_m"],
                    c["source_endpoints_m"],
                    c["instrument"]["dark_rate_counts_s"],
                )
                values.append(bg.values)
                valid.append(bg.valid)
        v, ok = np.column_stack(values), np.column_stack(valid)
        return self.model.predict(v, ok), int((~ok).sum())


def load_saved_predictor(reference: ModelReference) -> LoadedPredictor:
    """Check source lineage and saved model replay once before label-free inference."""
    root = reference.directory.resolve()
    context: dict[str, Any] = {"arm": None}
    if reference.kind == "pixel_ridge":
        pixel.validate_m1_ridge(root)
        manifest_path, model_path = root / pixel.RUN_MANIFEST, root / "model.npz"
        model_class: Any = pixel.RidgeModel
    elif reference.kind == "summary_ridge":
        summary.validate_summary_ridge(root)
        manifest_path, model_path = root / summary.RUN_MANIFEST, root / "summary-model.npz"
        model_class = summary.SummaryRidgeModel
    else:
        branch.validate_branch_ablation(root)
        manifest_path = root / branch.RUN_MANIFEST
        p = _read(manifest_path)
        arm = reference.arm or p["selected_arm"]
        if arm not in p["arms"]:
            raise ValueError("requested arm not present in saved ablation")
        model_path, model_class = root / f"model-{arm}.npz", summary.SummaryRidgeModel
        sources = {r["role"]: r for r in p["source_records"]}
        original = Path(sources["config"]["path"])
        upstream = branch._context(
            original, branch.BranchAblationConfig.model_validate(p["config"])
        )
        context.update(upstream)
        context["arm"] = arm
        endpoints = upstream["instrument"]["response_wavelength_nm"]
        preview = upstream["preview"]
        context["response_endpoints_m"] = (endpoints[0] * 1e-9, endpoints[-1] * 1e-9)
        context["source_endpoints_m"] = (
            preview["source_wavelength_min_nm"] * 1e-9,
            preview["source_wavelength_max_nm"] * 1e-9,
        )
    p = _read(manifest_path)
    sources = {r["role"]: r for r in p["source_records"]}
    if reference.kind == "branch_ablation":
        dataset = context["dataset"]
        feature_config = summary.SummaryRidgeConfig.model_validate(context["prior"]["config"])
    else:
        dataset = load_m1_learning_dataset(Path(sources["dataset_manifest"]["path"]).parent)
        feature_config = None
        if reference.kind == "summary_ridge":
            feature_config = summary.SummaryRidgeConfig.model_validate(p["config"])
            context["geometry"], _ = summary._geometry(dataset, feature_config)
    if feature_config is not None:
        context["minimum_valid_lines"] = feature_config.minimum_valid_lines
    upstream_sources = {r["role"]: r for r in dataset.payload["source_records"]}
    instrument = yaml.safe_load(
        Path(upstream_sources["instrument_config"]["path"]).read_text(encoding="utf-8")
    )
    native_record = upstream_sources.get("joint_observation_arrays") or upstream_sources.get(
        "feature_selection_arrays"
    )
    if native_record is None:
        raise ValueError("native detector axis missing from saved source contract")
    native = _npz(Path(native_record["path"]))["pixel_centers_m"]
    a = dataset.arrays
    indices, selected = a["feature_pixel_indices"], a["feature_wavelength_m"]
    if not np.array_equal(native[indices], selected):
        raise ValueError("saved selected/native axis contract mismatch")
    train = dataset.view("train")
    context.update(
        selected_axis=selected,
        native_axis=native,
        pixel_indices=indices,
        target_min_SI=train.targets_SI.min(axis=0),
        target_max_SI=train.targets_SI.max(axis=0),
        exposure_range_s=(float(train.exposure_s.min()), float(train.exposure_s.max())),
    )
    contract = dict(
        wavelength_medium=instrument["wavelength_medium"],
        count_definition="detector_integrated_counts",
        instrument_source_hash=upstream_sources["instrument_config"]["sha256"],
        minimum_usable_pixels=dataset.payload["config"]["minimum_usable_pixels"],
        full_well_counts=instrument["full_well_counts"],
    )
    return LoadedPredictor(
        reference,
        model_class.from_arrays(_npz(model_path)),
        contract,
        context,
        [
            _source(reference.model_id + ":manifest", manifest_path),
            _source(reference.model_id + ":model", model_path),
        ],
    )


def _prepare(
    config_path: Path,
) -> tuple[PredictionConfig, Any, SpectrumBatch, list[LoadedPredictor]]:
    config = PredictionConfig.model_validate(
        yaml.safe_load(config_path.read_text(encoding="utf-8"))
    )
    dataset_root = (config_path.parent / config.input_dataset_directory).resolve()
    dataset = load_m1_learning_dataset(dataset_root)
    models = [
        load_saved_predictor(
            r.model_copy(update={"directory": (config_path.parent / r.directory).resolve()})
        )
        for r in config.models
    ]
    sources = {r["role"]: r for r in dataset.payload["source_records"]}
    instrument = yaml.safe_load(
        Path(sources["instrument_config"]["path"]).read_text(encoding="utf-8")
    )
    a, records = dataset.arrays, dataset.payload["sample_records"]
    batch = SpectrumBatch(
        a["spectra_counts"],
        a["feature_mask"],
        a["exposure_s"],
        a["feature_wavelength_m"],
        instrument["wavelength_medium"],
        "detector_integrated_counts",
        sources["instrument_config"]["sha256"],
        tuple(f"{r['case_id']}:{r['draw_index']}" for r in records),
        a["eligible_for_model"],
        a["saturated_mask"],
        a["bad_pixel_mask"],
    )
    return config, dataset, batch, models


def _texts(p: dict[str, Any], predictions: Any) -> dict[str, str]:
    stream = io.StringIO(newline="")
    fields = ["model_id", "sample_id", "row_index", "status", "warnings", *TARGET_NAMES]
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(fields)
    rows = []
    for j, name in enumerate(p["model_order"]):
        for i, r in enumerate(p["records"][name]):
            row = [
                name,
                r["sample_id"],
                i,
                r["status"],
                ";".join(r["warnings"]),
                *[format(float(v), ".12g") if np.isfinite(v) else "" for v in predictions[i, j]],
            ]
            writer.writerow(row)
            rows.append(
                "<tr>" + "".join("<td>" + html.escape(str(v)) + "</td>" for v in row) + "</tr>"
            )
    texts = {"predictions.csv": stream.getvalue()}
    for lang in ("zh", "en"):
        title = "保存模型批量预测报告" if lang == "zh" else "Frozen-model batch prediction report"
        note = (
            "仅限当前模拟域；激发温度不是电子温度。质量告警不代表误差条或实验精度。"
            "支线联合模型的验证领先很小，默认选择仍为暂定。"
            if lang == "zh"
            else "Current simulation domain only; excitation temperature is not electron "
            "temperature. QC warnings are not uncertainty or experimental accuracy. "
            "Branch-arm selection is provisional."
        )
        lines = [
            f"# {title}",
            "",
            note,
            "",
            f"Run: `{p['run_id']}`",
            "",
            "New fits / physical simulations / noise draws: **0 / 0 / 0**.",
            "",
            "| Model | Status | Rows |",
            "|---|---|---:|",
        ]
        for name in p["model_order"]:
            for status, count in sorted(Counter(r["status"] for r in p["records"][name]).items()):
                lines.append(f"| {name} | {status} | {count} |")
        lines += [
            "",
            "SI targets: "
            + "; ".join(f"{n} [{u}]" for n, u in zip(TARGET_NAMES, TARGET_UNITS, strict=True)),
            "",
            "See `predictions.csv` and `saved-predictions.npz` for every retained input slot.",
            "",
        ]
        texts[f"saved-predictions.{lang}.md"] = "\n".join(lines)
        headers = [
            *fields[:5],
            *[f"{n} [{u}]" for n, u in zip(TARGET_NAMES, TARGET_UNITS, strict=True)],
        ]
        texts[f"index.{lang}.html"] = (
            '<!doctype html><html lang="' + lang + '"><meta charset="utf-8">'
            "<title>" + title + "</title><style>body{font:14px system-ui;margin:24px;color:#17293b}"
            "table{border-collapse:collapse;font-variant-numeric:tabular-nums}"
            "td,th{border:1px solid #ccd4dc;"
            "padding:6px;text-align:left}th{background:#e9eff5;position:sticky;top:0}h1{font-size:24px}"
            "</style><h1>"
            + title
            + "</h1><p>"
            + html.escape(note)
            + "</p><pre>"
            + html.escape("\n".join(lines[4:]))
            + '</pre><div style="overflow:auto"><table><thead><tr>'
            + "".join("<th>" + html.escape(h) + "</th>" for h in headers)
            + "</tr></thead><tbody>"
            + "".join(rows)
            + "</tbody></table></div></html>"
        )
    return texts


def run_saved_predictions(config_path: str | Path, output_directory: str | Path) -> Path:
    root, config_path = Path(output_directory).resolve(), Path(config_path).resolve()
    if root.exists():
        raise ValueError("output directory exists; refusing overwrite")
    start = perf_counter()
    config, dataset, batch, models = _prepare(config_path)
    sources = _run_sources(config_path, config, models)
    results = [model.predict(batch) for model in models]
    predictions = np.stack([r.predictions_SI for r in results], axis=1)
    p = dict(
        schema_version="1.0.0",
        run_id=config.run_id,
        config=config.model_dump(mode="json"),
        created_utc=datetime.now(UTC).isoformat(),
        model_order=[m.model_id for m in config.models],
        records={m.reference.model_id: r.records for m, r in zip(models, results, strict=True)},
        model_contracts={m.reference.model_id: m.contract for m in models},
        resolved_arms={m.reference.model_id: m.context["arm"] for m in models},
        source_records=sources,
        target_names=list(TARGET_NAMES),
        target_units=list(TARGET_UNITS),
        source_sample_records=dataset.payload["sample_records"],
        normalized_replay_atol=REPLAY_ATOL,
        new_training_fit_count=0,
        new_physical_simulation_count=0,
        new_noise_draw_count=0,
        wall_time_s=perf_counter() - start,
    )
    for source in sources:
        if file_sha256(source["path"]) != source["sha256"]:
            raise ValueError("source changed during prediction")
    texts = _texts(p, predictions)
    root.mkdir(parents=True)
    np.savez_compressed(
        root / ARRAYS,
        predictions_SI=predictions,
        requested=batch.requested,
        exposure_s=batch.exposure_s,
        sample_indices=dataset.arrays["sample_indices"],
    )
    for name, content in texts.items():
        (root / name).write_text(content, encoding="utf-8", newline="\n")
    p["output_hashes"] = {name: file_sha256(root / name) for name in [ARRAYS, *texts]}
    (root / MANIFEST).write_text(
        json.dumps(p, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    return root


def _run_sources(
    config_path: Path, config: PredictionConfig, models: list[LoadedPredictor]
) -> list[dict[str, str]]:
    dataset_root = config_path.parent / config.input_dataset_directory
    sources = [
        _source("config", config_path),
        _source("algorithm", Path(__file__)),
        _source("input_manifest", dataset_root / "m1-learning-dataset.manifest.json"),
        _source("input_arrays", dataset_root / "m1-learning-dataset.npz"),
    ]
    for model in models:
        sources.extend(model.source_records)
    return sources


def validate_saved_predictions(output_directory: str | Path) -> None:
    """Replay frozen predictions and quality statuses; do not fit models or regenerate data."""
    root = Path(output_directory).resolve()
    p = _read(root / MANIFEST)
    expected_files = {
        ARRAYS,
        "predictions.csv",
        *[f"saved-predictions.{lang}.md" for lang in ("zh", "en")],
        *[f"index.{lang}.html" for lang in ("zh", "en")],
    }
    if set(p["output_hashes"]) != expected_files:
        raise ValueError("output inventory mismatch")
    for name, digest in p["output_hashes"].items():
        if file_sha256(root / name) != digest:
            raise ValueError("output hash mismatch: " + name)
    for r in p["source_records"]:
        if file_sha256(r["path"]) != r["sha256"]:
            raise ValueError("source hash mismatch: " + r["role"])
    source_config = next(r for r in p["source_records"] if r["role"] == "config")
    config, dataset, batch, models = _prepare(Path(source_config["path"]))
    if p["source_records"] != _run_sources(Path(source_config["path"]), config, models):
        raise ValueError("source inventory mismatch")
    if (
        config.model_dump(mode="json") != p["config"]
        or config.run_id != p["run_id"]
        or [m.model_id for m in config.models] != p["model_order"]
        or list(TARGET_NAMES) != p["target_names"]
        or list(TARGET_UNITS) != p["target_units"]
        or dataset.payload["sample_records"] != p["source_sample_records"]
        or p["normalized_replay_atol"] != REPLAY_ATOL
        or any(
            p[k] != 0
            for k in (
                "new_training_fit_count",
                "new_physical_simulation_count",
                "new_noise_draw_count",
            )
        )
    ):
        raise ValueError("prediction manifest contract mismatch")
    a = _npz(root / ARRAYS)
    if set(a) != {"predictions_SI", "requested", "exposure_s", "sample_indices"}:
        raise ValueError("prediction array inventory mismatch")
    if a["predictions_SI"].shape != (len(batch.counts), len(models), 6):
        raise ValueError("prediction replay mismatch: shape")
    for key, value in (
        ("requested", batch.requested),
        ("exposure_s", batch.exposure_s),
        ("sample_indices", dataset.arrays["sample_indices"]),
    ):
        if not np.array_equal(a[key], value, equal_nan=True):
            raise ValueError("prediction replay mismatch: " + key)
    for j, model in enumerate(models):
        result = model.predict(batch)
        name = model.reference.model_id
        if (
            p["records"][name] != result.records
            or p["model_contracts"][name] != model.contract
            or p["resolved_arms"][name] != model.context["arm"]
            or not np.allclose(
                a["predictions_SI"][:, j] / model.model.target_scale_SI,
                result.predictions_SI / model.model.target_scale_SI,
                rtol=0,
                atol=REPLAY_ATOL,
                equal_nan=True,
            )
        ):
            raise ValueError("prediction replay mismatch: " + name)
    for name, content in _texts(p, a["predictions_SI"]).items():
        if (root / name).read_text(encoding="utf-8") != content:
            raise ValueError("report replay mismatch: " + name)

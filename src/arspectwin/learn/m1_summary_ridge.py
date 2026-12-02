"""Train-only ridge on fixed, source-bound low-dimensional spectral summaries."""

from __future__ import annotations

import csv
import json
import platform
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
import yaml
from numpy.typing import NDArray
from pydantic import Field

from arspectwin import __version__
from arspectwin.atomic import file_sha256, load_line_selection
from arspectwin.datasets.m1_learning import (
    ARRAYS_NAME,
    MANIFEST_NAME,
    SPLITS,
    TARGET_NAMES,
    TARGET_UNITS,
    load_m1_learning_dataset,
)
from arspectwin.learn import m1_ridge, spectral_features
from arspectwin.learn.m1_ridge import M1RidgeConfig, _physical_status, _plot, group_metrics
from arspectwin.learn.spectral_features import FeatureGeometry, extract_features

FloatArray = NDArray[np.float64]
SummaryBatch = tuple[FloatArray, NDArray[np.bool_], FloatArray]
RUN_MANIFEST = "m1-summary-ridge.manifest.json"
NORMAL_RTOL = 1e-10


class SummaryRidgeConfig(M1RidgeConfig):
    schema_version: Literal["1.0.0"]
    reference_baseline_directory: Path | None = None
    core_half_width_m: float = Field(gt=0)
    sideband_inner_m: float = Field(gt=0)
    sideband_outer_m: float = Field(gt=0)
    background_degree: int = Field(ge=1, le=3)
    reference_line_index: int = Field(ge=0)
    minimum_valid_lines: int = Field(ge=1)
    include_line_ratios: bool = True
    include_second_moments: bool = True


@dataclass(frozen=True)
class SummaryRidgeModel:
    alpha: float
    imputation_mean: FloatArray
    feature_mean: FloatArray
    feature_scale: FloatArray
    target_mean_SI: FloatArray
    target_scale_SI: FloatArray
    coefficients: FloatArray

    def features(self, values: FloatArray, valid: NDArray[np.bool_]) -> FloatArray:
        if (
            values.ndim != 2
            or values.shape[1] != self.imputation_mean.size
            or valid.shape != values.shape
        ):
            raise ValueError("summary feature shape mismatch")
        if valid.dtype != np.bool_ or not np.isfinite(values[valid]).all():
            raise ValueError("valid summary features must be finite")
        x = np.column_stack((np.where(valid, values, self.imputation_mean), valid))
        return np.asarray((x - self.feature_mean) / self.feature_scale, dtype=float)

    def predict(self, values: FloatArray, valid: NDArray[np.bool_]) -> FloatArray:
        return np.asarray(
            (self.features(values, valid) @ self.coefficients) * self.target_scale_SI
            + self.target_mean_SI,
            dtype=float,
        )

    def arrays(self) -> dict[str, Any]:
        return {name: np.asarray(getattr(self, name)) for name in self.__dataclass_fields__}

    @classmethod
    def from_arrays(cls, arrays: dict[str, Any]) -> SummaryRidgeModel:
        if set(arrays) != set(cls.__dataclass_fields__):
            raise ValueError("summary model inventory mismatch")
        fields: dict[str, Any] = {
            k: float(v) if k == "alpha" else v.copy() for k, v in arrays.items()
        }
        model = cls(**fields)
        d = model.imputation_mean.size
        shapes = {
            "imputation_mean": (d,),
            "feature_mean": (2 * d,),
            "feature_scale": (2 * d,),
            "target_mean_SI": (6,),
            "target_scale_SI": (6,),
            "coefficients": (2 * d, 6),
        }
        if not d or any(getattr(model, k).shape != s for k, s in shapes.items()):
            raise ValueError("summary model shapes invalid")
        if any(not np.isfinite(a).all() for a in model.arrays().values()) or model.alpha <= 0:
            raise ValueError("summary model nonfinite or invalid alpha")
        if np.any(model.feature_scale <= 0) or np.any(model.target_scale_SI <= 0):
            raise ValueError("summary model scale invalid")
        return model


def _transform(
    values: FloatArray, valid: NDArray[np.bool_], targets: FloatArray, alpha: float
) -> SummaryRidgeModel:
    if values.ndim != 2 or valid.shape != values.shape or valid.dtype != np.bool_:
        raise ValueError("summary training mask shape/type invalid")
    if values.shape[0] < 2 or targets.shape != (values.shape[0], 6):
        raise ValueError("summary training needs at least two rows and six targets")
    if (
        not np.isfinite(values[valid]).all()
        or not np.isfinite(targets).all()
        or not np.isfinite(alpha)
        or alpha <= 0
    ):
        raise ValueError("summary training values/alpha invalid")
    mean = np.sum(np.where(valid, values, 0.0), axis=0) / np.maximum(valid.sum(axis=0), 1)
    x = np.column_stack((np.where(valid, values, mean), valid))
    scale = x.std(axis=0)
    scale = np.where(scale > 1e-12, scale, 1.0)
    target_scale = targets.std(axis=0)
    if np.any(target_scale == 0):
        raise ValueError("constant target in summary training")
    return SummaryRidgeModel(
        alpha,
        mean,
        x.mean(axis=0),
        scale,
        targets.mean(axis=0),
        target_scale,
        np.zeros((x.shape[1], 6)),
    )


def fit_summary_ridge(
    values: FloatArray, valid: NDArray[np.bool_], targets: FloatArray, alpha: float
) -> SummaryRidgeModel:
    model = _transform(values, valid, targets, alpha)
    x = model.features(values, valid)
    y = (targets - model.target_mean_SI) / model.target_scale_SI
    coefficients = x.T @ np.linalg.solve(x @ x.T + alpha * np.eye(x.shape[0]), y)
    return SummaryRidgeModel(
        alpha,
        model.imputation_mean,
        model.feature_mean,
        model.feature_scale,
        model.target_mean_SI,
        model.target_scale_SI,
        coefficients,
    )


def select_summary_ridge(
    train: SummaryBatch,
    validation: SummaryBatch,
    groups: NDArray[np.str_],
    alphas: tuple[float, ...],
) -> tuple[SummaryRidgeModel, list[dict[str, Any]]]:
    records, models = [], []
    for alpha in alphas:
        model = fit_summary_ridge(*train, alpha)
        m = group_metrics(
            validation[2], model.predict(*validation[:2]), model.target_scale_SI, groups
        )
        records.append(dict(alpha=alpha, validation_score=m["score"]))
        models.append(model)
    if not records:
        raise ValueError("empty summary alpha grid")
    return models[min(range(len(records)), key=lambda i: records[i]["validation_score"])], records


def _geometry(dataset: Any, config: SummaryRidgeConfig) -> tuple[FeatureGeometry, dict[str, Any]]:
    records = [r for r in dataset.payload["source_records"] if r["role"] == "line_selection"]
    if len(records) != 1 or file_sha256(records[0]["path"]) != records[0]["sha256"]:
        raise ValueError("one hash-bound upstream line selection required")
    selection = load_line_selection(records[0]["path"])
    centers = np.sort([line.observed_wavelength_nm * 1e-9 for line in selection.lines])
    if config.minimum_valid_lines > centers.size:
        raise ValueError("minimum valid lines exceeds selected inventory")
    geometry = FeatureGeometry(
        dataset.arrays["feature_wavelength_m"],
        centers,
        config.core_half_width_m,
        config.sideband_inner_m,
        config.sideband_outer_m,
        config.background_degree,
        config.reference_line_index,
        config.include_line_ratios,
        config.include_second_moments,
    )
    return geometry, records[0]


def _extract(dataset: Any, geometry: FeatureGeometry, config: SummaryRidgeConfig) -> dict[str, Any]:
    a = dataset.arrays
    f = extract_features(geometry, a["spectra_counts"], a["feature_mask"], a["exposure_s"])
    usable = (
        a["eligible_for_model"]
        & (f.valid_line_count >= config.minimum_valid_lines)
        & f.background_valid
    )
    return dict(
        summary_features=f.values,
        summary_valid=f.valid,
        line_integral_counts_per_s=f.line_integral_counts_per_s,
        second_moment_m2=f.second_moment_m2,
        valid_line_count=f.valid_line_count,
        background_valid=f.background_valid,
        line_status=f.line_status,
        eligible_for_model=usable,
        feature_wavelength_m=geometry.feature_wavelength_m,
        line_centers_m=geometry.line_centers_m,
        targets_SI=a["targets_SI"].copy(),
        sample_indices=a["sample_indices"].copy(),
    )


def _indices(dataset: Any, extracted: dict[str, Any], split: str) -> NDArray[np.int64]:
    return np.flatnonzero(
        (dataset.arrays["split_names"] == split) & extracted["eligible_for_model"]
    )


def _batch(a: dict[str, Any], indices: NDArray[np.int64]) -> SummaryBatch:
    return a["summary_features"][indices], a["summary_valid"][indices], a["targets_SI"][indices]


def _evaluate(
    dataset: Any, a: dict[str, Any], model: SummaryRidgeModel, baseline: FloatArray | None
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    predictions = np.full_like(a["targets_SI"], np.nan)
    metrics: dict[str, Any] = {}
    for split in SPLITS:
        ids = _indices(dataset, a, split)
        predicted = model.predict(*_batch(a, ids)[:2])
        predictions[ids] = predicted
        groups = dataset.arrays["source_physical_groups"][ids]
        metrics[split] = {
            "summary_ridge": group_metrics(
                a["targets_SI"][ids], predicted, model.target_scale_SI, groups
            ),
            "train_mean": group_metrics(
                a["targets_SI"][ids],
                np.broadcast_to(model.target_mean_SI, predicted.shape),
                model.target_scale_SI,
                groups,
            ),
        }
        if baseline is not None:
            metrics[split]["pixel_ridge"] = group_metrics(
                a["targets_SI"][ids], baseline[ids], model.target_scale_SI, groups
            )
    a["predictions_SI"] = predictions
    rows = []
    for r in dataset.payload["sample_records"]:
        i = r["sample_index"]
        if not r["eligible_for_model"]:
            status = "excluded_" + r["eligibility_reason"]
        elif not a["eligible_for_model"][i]:
            status = "feature_failed_insufficient_lines_or_background"
        else:
            status = _physical_status(predictions[i])
        rows.append(
            dict(
                sample_index=i,
                case_id=r["case_id"],
                split=r["split"],
                status=status,
                valid_line_count=int(a["valid_line_count"][i]),
            )
        )
    return metrics, rows


def _load_baseline(root: Path | None, dataset_root: Path) -> FloatArray | None:
    if root is None:
        return None
    m1_ridge.validate_m1_ridge(root)
    p = json.loads((root / m1_ridge.RUN_MANIFEST).read_text(encoding="utf-8"))
    identity = next(r for r in p["source_records"] if r["role"] == "dataset_manifest")
    if identity["sha256"] != file_sha256(dataset_root / MANIFEST_NAME):
        raise ValueError("pixel baseline and summary run require identical dataset identity")
    with np.load(root / "predictions.npz", allow_pickle=False) as a:
        return np.asarray(a["predictions_SI"].copy(), dtype=float)


def _report(p: dict[str, Any], chinese: bool) -> str:
    title = "低维光谱特征学习基线" if chinese else "Low-dimensional spectral-summary baseline"
    note = (
        "仅限模拟域；激发温度不是电子温度。固定窗口，无测试驱动调参；已有测试区为开发诊断，"
        "不是新盲测。积分为背景扣除后的像素计数率之和，二阶矩不是本征线宽。"
        if chinese
        else "Simulation-only; excitation temperature is not electron temperature. "
        "Fixed windows and validation-only selection; the previously viewed test is development "
        "diagnosis, not a new blind test. Integrals sum background-subtracted pixel count rates; "
        "second moments are not intrinsic widths."
    )
    lines = [
        f"# {title}",
        "",
        note,
        "",
        f"Run: `{p['config']['run_id']}`; alpha={p['selected_alpha']}; "
        f"measured features={p['summary_feature_count']}; channels={p['model_input_count']}.",
        "",
        "```mermaid",
        "flowchart LR",
        "A[Counts + mask + exposure] --> B[Fixed source-bound windows]",
        "B --> C[Integrals + ratios + moments + background]",
        "C --> D[Train-only transforms]",
        "D --> E[Validation-selected ridge]",
        "E --> F[Retained predictions / comparison]",
        "```",
        "",
        "![Parity](prediction-parity.png)",
        "",
        "![Comparison](error-comparison.png)",
        "",
        "| Split | Rows / groups | Summary normalized RMSE | Pixel normalized RMSE | Train mean |",
        "|---|---:|---:|---:|---:|",
    ]
    for split, row in p["metrics"].items():
        m = row["summary_ridge"]
        prior = f"{row['pixel_ridge']['score']:.6f}" if "pixel_ridge" in row else "not supplied"
        lines.append(
            f"| {split} | {m['sample_count']}/{m['group_count']} | {m['score']:.6f} | "
            f"{prior} | {row['train_mean']['score']:.6f} |"
        )
    for split, row in p["metrics"].items():
        lines += [
            "",
            f"## {split}",
            "",
            "| Target | Unit | RMSE | R² | Normalized RMSE |",
            "|---|---|---:|---:|---:|",
        ]
        m = row["summary_ridge"]
        for j, name in enumerate(TARGET_NAMES):
            lines.append(
                f"| {name} | {TARGET_UNITS[j]} | {m['rmse_SI'][j]:.6g} | {m['r2'][j]} | "
                f"{m['normalized_rmse'][j]:.6f} |"
            )
    lines += [
        "",
        f"Retained rows={len(p['sample_records'])}; feature failures={p['feature_failure_count']}; "
        f"nonphysical predictions={p['nonphysical_prediction_count']}.",
        "Metric weights: equal physical groups, equal replicates within group. "
        "Normalization uses summary training target std, not percent error. "
        "Pixel comparison is recomputed on identical accepted rows and scales.",
        f"Extraction/selection seconds={p['extraction_selection_seconds']:.6f}.",
        "No spectra/noise regenerated. Every source slot and feature status is retained. "
        "Per-row diagnostics: summaries-and-predictions.npz, predictions.csv; "
        "full provenance and alpha grid: m1-summary-ridge.manifest.json.",
        "",
    ]
    return "\n".join(lines)


def _comparison_plot(root: Path, metrics: dict[str, Any]) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    labels = ["T_exc", "N_upper", "sigma", "background", "response tilt", "bg slope"]
    fig, axes = plt.subplots(1, 2, figsize=(12, 4), constrained_layout=True)
    for ax, split in zip(axes, ("validation", "test"), strict=True):
        row = metrics[split]
        x = np.arange(6)
        ax.bar(
            x - 0.18,
            row["summary_ridge"]["normalized_rmse"],
            0.36,
            label="summary ridge",
            color="#246a96",
        )
        if "pixel_ridge" in row:
            ax.bar(
                x + 0.18,
                row["pixel_ridge"]["normalized_rmse"],
                0.36,
                label="pixel ridge",
                color="#9aa5b1",
            )
        ax.set(title=split, ylabel="RMSE / train target std", xticks=x)
        ax.set_xticklabels(labels, rotation=25, ha="right")
        ax.grid(axis="y", alpha=0.2)
        ax.legend(fontsize=8)
    fig.savefig(root / "error-comparison.png", dpi=160)
    fig.savefig(root / "error-comparison.svg")
    plt.close(fig)


def run_summary_ridge(config_path: str | Path, directory: str | Path) -> Path:
    root = Path(directory).resolve()
    if root.exists():
        raise ValueError("summary learning directory already exists")
    path = Path(config_path).resolve()
    initial_hash = file_sha256(path)
    config = SummaryRidgeConfig.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    dataset_root = (path.parent / config.dataset_directory).resolve()
    dataset = load_m1_learning_dataset(dataset_root)
    geometry, line_source = _geometry(dataset, config)
    baseline_root = (
        (path.parent / config.reference_baseline_directory).resolve()
        if config.reference_baseline_directory is not None
        else None
    )
    baseline = _load_baseline(baseline_root, dataset_root)
    sources = [
        dict(role=role, path=str(f), sha256=file_sha256(f))
        for role, f in (
            ("config", path),
            ("dataset_manifest", dataset_root / MANIFEST_NAME),
            ("dataset_arrays", dataset_root / ARRAYS_NAME),
            ("algorithm", Path(__file__).resolve()),
            ("feature_algorithm", Path(spectral_features.__file__).resolve()),
            ("shared_ridge_algorithm", Path(m1_ridge.__file__).resolve()),
        )
    ]
    sources.append(
        dict(role="line_selection", path=line_source["path"], sha256=line_source["sha256"])
    )
    if baseline_root is not None:
        sources.append(
            dict(
                role="baseline_manifest",
                path=str(baseline_root / m1_ridge.RUN_MANIFEST),
                sha256=file_sha256(baseline_root / m1_ridge.RUN_MANIFEST),
            )
        )
    started = perf_counter()
    a = _extract(dataset, geometry, config)
    train, val = _indices(dataset, a, "train"), _indices(dataset, a, "validation")
    model, grid = select_summary_ridge(
        _batch(a, train),
        _batch(a, val),
        dataset.arrays["source_physical_groups"][val],
        config.alpha_candidates,
    )
    seconds = perf_counter() - started
    metrics, rows = _evaluate(dataset, a, model, baseline)
    p = dict(
        schema_version="1.0.0",
        method="fixed_window_summaries_train_only_ridge",
        config=config.model_dump(mode="json"),
        created_at_utc=datetime.now(UTC).isoformat(),
        selected_alpha=model.alpha,
        validation_candidates=grid,
        feature_names=geometry.names,
        feature_units=geometry.units,
        summary_feature_count=len(geometry.names),
        model_input_count=model.feature_mean.size,
        line_centers_m=geometry.line_centers_m.tolist(),
        sample_records=rows,
        metrics=metrics,
        source_records=sources,
        inherited_source_records=dataset.payload["source_records"],
        atomic_sources=dataset.payload.get("atomic_sources", []),
        selection_review_status=dataset.payload.get("selection_review_status", "not recorded"),
        scaling_fit_split="train",
        selection_uses_test=False,
        test_role="previously_viewed_development_holdout",
        feature_failure_count=sum(r["status"].startswith("feature_failed") for r in rows),
        nonphysical_prediction_count=sum(r["status"] == "predicted_nonphysical" for r in rows),
        physical_simulation_count=0,
        new_noise_draw_count=0,
        extraction_selection_seconds=seconds,
        software=dict(
            arspectwin=__version__, python=platform.python_version(), numpy=np.__version__
        ),
        replay_normalized_atol=NORMAL_RTOL,
        normal_equation_rtol=NORMAL_RTOL,
    )
    if file_sha256(path) != initial_hash or any(
        file_sha256(s["path"]) != s["sha256"] for s in sources
    ):
        raise ValueError("summary source changed during run")
    root.mkdir(parents=True)
    np.savez_compressed(root / "summary-model.npz", **model.arrays())
    np.savez_compressed(root / "summaries-and-predictions.npz", **a)
    _plot(root, dataset, a)
    _comparison_plot(root, metrics)
    with (root / "predictions.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            ["sample_index", "case_id", "split", "status", "valid_line_count", *TARGET_NAMES]
        )
        for r in rows:
            i = r["sample_index"]
            writer.writerow(
                [*r.values(), *[float(v) if np.isfinite(v) else "" for v in a["predictions_SI"][i]]]
            )
    for lang in ("zh", "en"):
        (root / f"m1-summary-ridge.{lang}.md").write_text(
            _report(p, lang == "zh"), encoding="utf-8"
        )
    p["output_hashes"] = {f.name: file_sha256(f) for f in root.iterdir() if f.is_file()}
    (root / RUN_MANIFEST).write_text(
        json.dumps(p, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8"
    )
    validate_summary_ridge(root)
    return root


def validate_summary_ridge(directory: str | Path) -> None:
    """Replay feature extraction, train statistics, predictions and metrics; no training."""
    root = Path(directory).resolve()
    p = json.loads((root / RUN_MANIFEST).read_text(encoding="utf-8"))
    if (
        p["schema_version"] != "1.0.0"
        or p["scaling_fit_split"] != "train"
        or p["selection_uses_test"]
    ):
        raise ValueError("summary policy mismatch")
    files = {
        "summary-model.npz",
        "summaries-and-predictions.npz",
        "predictions.csv",
        "prediction-parity.png",
        "prediction-parity.svg",
        "error-comparison.png",
        "error-comparison.svg",
        "m1-summary-ridge.zh.md",
        "m1-summary-ridge.en.md",
    }
    if set(p["output_hashes"]) != files:
        raise ValueError("summary output inventory mismatch")
    for name, digest in p["output_hashes"].items():
        if file_sha256(root / name) != digest:
            raise ValueError("summary output hash mismatch: " + name)
    sources = {r["role"]: r for r in p["source_records"]}
    config = SummaryRidgeConfig.model_validate(p["config"])
    roles = {
        "config",
        "dataset_manifest",
        "dataset_arrays",
        "algorithm",
        "feature_algorithm",
        "shared_ridge_algorithm",
        "line_selection",
    }
    if config.reference_baseline_directory is not None:
        roles.add("baseline_manifest")
    if set(sources) != roles or len(sources) != len(p["source_records"]):
        raise ValueError("summary source inventory mismatch")
    for row in sources.values():
        if file_sha256(row["path"]) != row["sha256"]:
            raise ValueError("summary source hash mismatch: " + row["role"])
    config_path = Path(sources["config"]["path"])
    if (
        SummaryRidgeConfig.model_validate(yaml.safe_load(config_path.read_text(encoding="utf-8")))
        != config
    ):
        raise ValueError("summary configuration mismatch")
    dataset_root = (config_path.parent / config.dataset_directory).resolve()
    if Path(sources["dataset_manifest"]["path"]) != dataset_root / MANIFEST_NAME or (
        Path(sources["dataset_arrays"]["path"]) != dataset_root / ARRAYS_NAME
    ):
        raise ValueError("summary dataset identity mismatch")
    dataset = load_m1_learning_dataset(dataset_root)
    geometry, line_source = _geometry(dataset, config)
    if sources["line_selection"] != dict(
        role="line_selection", path=line_source["path"], sha256=line_source["sha256"]
    ):
        raise ValueError("summary line selection identity mismatch")
    baseline_root = (
        (config_path.parent / config.reference_baseline_directory).resolve()
        if config.reference_baseline_directory is not None
        else None
    )
    if (
        baseline_root is not None
        and Path(sources["baseline_manifest"]["path"]) != baseline_root / m1_ridge.RUN_MANIFEST
    ):
        raise ValueError("summary baseline identity mismatch")
    baseline = _load_baseline(baseline_root, dataset_root)
    a = _extract(dataset, geometry, config)
    with np.load(root / "summary-model.npz", allow_pickle=False) as data:
        model = SummaryRidgeModel.from_arrays({k: data[k] for k in data.files})
    grid = p["validation_candidates"]
    if (
        [r["alpha"] for r in grid] != list(config.alpha_candidates)
        or model.alpha != p["selected_alpha"]
        or (min(grid, key=lambda r: r["validation_score"])["alpha"] != model.alpha)
    ):
        raise ValueError("summary alpha selection mismatch")
    train = _indices(dataset, a, "train")
    batch = _batch(a, train)
    transform = _transform(*batch, model.alpha)
    for k, value in transform.arrays().items():
        if k not in {"alpha", "coefficients"} and not np.array_equal(model.arrays()[k], value):
            raise ValueError("summary train transform mismatch")
    x = model.features(*batch[:2])
    y = (batch[2] - model.target_mean_SI) / model.target_scale_SI
    residual = x.T @ (x @ model.coefficients - y) + model.alpha * model.coefficients
    if np.linalg.norm(residual) / max(1, float(np.linalg.norm(x.T @ y))) > NORMAL_RTOL:
        raise ValueError("summary normal-equation mismatch")
    metrics, rows = _evaluate(dataset, a, model, baseline)
    selected = next(r for r in grid if r["alpha"] == model.alpha)
    if selected["validation_score"] != metrics["validation"]["summary_ridge"]["score"]:
        raise ValueError("summary selected validation score mismatch")
    with np.load(root / "summaries-and-predictions.npz", allow_pickle=False) as stored:
        if set(stored.files) != set(a):
            raise ValueError("summary array inventory mismatch")
        for k, value in a.items():
            if k == "predictions_SI":
                equal = np.allclose(
                    stored[k] / model.target_scale_SI,
                    value / model.target_scale_SI,
                    atol=NORMAL_RTOL,
                    rtol=0,
                    equal_nan=True,
                )
            elif value.dtype.kind in "fc":
                equal = np.array_equal(stored[k], value, equal_nan=True)
            else:
                equal = np.array_equal(stored[k], value)
            if not equal:
                raise ValueError("summary extraction/prediction replay mismatch: " + k)
    if (
        p["metrics"] != metrics
        or p["sample_records"] != rows
        or p["feature_names"] != geometry.names
    ):
        raise ValueError("summary metric/status/feature replay mismatch")
    for lang in ("zh", "en"):
        if (root / f"m1-summary-ridge.{lang}.md").read_text(encoding="utf-8") != _report(
            p, lang == "zh"
        ):
            raise ValueError("summary report mismatch")

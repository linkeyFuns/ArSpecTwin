"""Train-only transformed ridge baseline with frozen physical-group partitions."""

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
from pydantic import Field, model_validator

from arspectwin import __version__
from arspectwin.atomic import file_sha256
from arspectwin.datasets.m1_learning import (
    ARRAYS_NAME,
    MANIFEST_NAME,
    SPLITS,
    TARGET_NAMES,
    TARGET_UNITS,
    M1LearningView,
    load_m1_learning_dataset,
)
from arspectwin.schemas import StrictModel

FloatArray = NDArray[np.float64]
Batch = tuple[FloatArray, NDArray[np.bool_], FloatArray, FloatArray]
RUN_MANIFEST = "m1-ridge.manifest.json"
REPLAY_NORMALIZED_ATOL = 1e-10
NORMAL_EQUATION_RTOL = 1e-10


class M1RidgeConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    run_id: str = Field(min_length=1)
    dataset_directory: Path
    alpha_candidates: tuple[float, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def valid_alphas(self) -> M1RidgeConfig:
        if any(not np.isfinite(a) or a <= 0 for a in self.alpha_candidates) or len(
            set(self.alpha_candidates)
        ) != len(self.alpha_candidates):
            raise ValueError("alpha candidates must be unique finite positive numbers")
        return self


def _rates(counts: FloatArray, mask: NDArray[np.bool_], exposure_s: FloatArray) -> FloatArray:
    if counts.ndim != 2 or mask.shape != counts.shape or mask.dtype != np.bool_:
        raise ValueError("count/mask dimensions or mask type invalid")
    if exposure_s.shape != (counts.shape[0],) or not np.isfinite(exposure_s).all():
        raise ValueError("invalid exposure shape or values")
    if np.any(exposure_s <= 0):
        raise ValueError("exposure must be positive")
    if not np.isfinite(counts[mask]).all() or np.any(mask.sum(axis=1) == 0):
        raise ValueError("usable counts must be finite and each row needs usable pixels")
    with np.errstate(over="ignore", invalid="ignore"):
        rates = np.where(mask, counts, 0.0) / exposure_s[:, None]
    if not np.isfinite(rates).all():
        raise ValueError("nonfinite usable count rates")
    return rates


@dataclass(frozen=True)
class RidgeModel:
    alpha: float
    rate_scale_counts_per_s: FloatArray
    imputation_mean: FloatArray
    feature_mean: FloatArray
    feature_scale: FloatArray
    target_mean_SI: FloatArray
    target_scale_SI: FloatArray
    coefficients: FloatArray

    def features(
        self, counts: FloatArray, mask: NDArray[np.bool_], exposure_s: FloatArray
    ) -> FloatArray:
        rates = _rates(counts, mask, exposure_s)
        if rates.shape[1] != self.rate_scale_counts_per_s.size:
            raise ValueError("feature pixel count differs from fitted model")
        transformed = np.arcsinh(rates / self.rate_scale_counts_per_s)
        filled = np.where(mask, transformed, self.imputation_mean)
        x = np.column_stack((filled, mask.astype(float), np.log(exposure_s / 1.0)))
        return np.asarray((x - self.feature_mean) / self.feature_scale, dtype=float)

    def predict(
        self, counts: FloatArray, mask: NDArray[np.bool_], exposure_s: FloatArray
    ) -> FloatArray:
        """Return un-clipped SI predictions; caller must retain physical-status flags."""
        x = self.features(counts, mask, exposure_s)
        return np.asarray(
            (x @ self.coefficients) * self.target_scale_SI + self.target_mean_SI, dtype=float
        )

    def arrays(self) -> dict[str, FloatArray]:
        return {
            "alpha": np.asarray(self.alpha),
            **{
                name: np.asarray(getattr(self, name))
                for name in self.__dataclass_fields__
                if name != "alpha"
            },
        }

    @classmethod
    def from_arrays(cls, arrays: dict[str, Any]) -> RidgeModel:
        if set(arrays) != set(cls.__dataclass_fields__):
            raise ValueError("model array inventory mismatch")
        fields: dict[str, Any] = {
            k: float(v) if k == "alpha" else v.copy() for k, v in arrays.items()
        }
        model = cls(**fields)
        d = model.rate_scale_counts_per_s.size
        expected = {
            "imputation_mean": (d,),
            "feature_mean": (2 * d + 1,),
            "feature_scale": (2 * d + 1,),
            "target_mean_SI": (6,),
            "target_scale_SI": (6,),
            "coefficients": (2 * d + 1, 6),
        }
        if d == 0 or model.rate_scale_counts_per_s.shape != (d,):
            raise ValueError("model feature shape invalid")
        for name, shape in expected.items():
            if getattr(model, name).shape != shape:
                raise ValueError("model shape invalid: " + name)
        if any(not np.isfinite(a).all() for a in model.arrays().values()):
            raise ValueError("nonfinite model")
        if model.alpha <= 0 or any(
            np.any(getattr(model, k) <= 0)
            for k in ("rate_scale_counts_per_s", "feature_scale", "target_scale_SI")
        ):
            raise ValueError("model scaling must be positive")
        return model


def _training_transform(
    counts: FloatArray,
    mask: NDArray[np.bool_],
    exposure_s: FloatArray,
    targets_SI: FloatArray,
    alpha: float,
) -> RidgeModel:
    """Compute only train statistics, without fitting any coefficient."""
    rates = _rates(counts, mask, exposure_s)
    if counts.shape[0] < 2 or targets_SI.shape != (counts.shape[0], 6):
        raise ValueError("training requires at least two rows and six target columns")
    if not np.isfinite(targets_SI).all() or not np.isfinite(alpha) or alpha <= 0:
        raise ValueError("finite targets and positive alpha required")
    target_scale = targets_SI.std(axis=0)
    if np.any(target_scale == 0):
        raise ValueError("constant target in train; joint variable-target dataset required")
    valid_count = np.maximum(mask.sum(axis=0), 1)
    rate_scale = np.sqrt(np.sum(rates**2, axis=0) / valid_count)
    rate_scale = np.where(rate_scale > 0, rate_scale, 1.0)
    transformed = np.arcsinh(rates / rate_scale)
    imputation = np.sum(np.where(mask, transformed, 0.0), axis=0) / valid_count
    x = np.column_stack((np.where(mask, transformed, imputation), mask, np.log(exposure_s)))
    feature_scale = x.std(axis=0)
    feature_scale = np.where(feature_scale > 1e-12, feature_scale, 1.0)
    mean = targets_SI.mean(axis=0)
    model = RidgeModel(
        alpha,
        rate_scale,
        imputation,
        x.mean(axis=0),
        feature_scale,
        mean,
        target_scale,
        np.zeros((x.shape[1], 6)),
    )
    return model


def fit_ridge(
    counts: FloatArray,
    mask: NDArray[np.bool_],
    exposure_s: FloatArray,
    targets_SI: FloatArray,
    alpha: float,
) -> RidgeModel:
    """Minimize ||XZ-Y||_F^2 + alpha ||Z||_F^2; centered intercept is unpenalized."""
    model = _training_transform(counts, mask, exposure_s, targets_SI, alpha)
    x = model.features(counts, mask, exposure_s)
    mean, target_scale = model.target_mean_SI, model.target_scale_SI
    y = (targets_SI - mean) / target_scale
    # Dual CPU solve avoids an approximately 1609 x 1609 primal matrix in this small batch.
    coefficients = x.T @ np.linalg.solve(x @ x.T + alpha * np.eye(x.shape[0]), y)
    return RidgeModel(
        alpha,
        model.rate_scale_counts_per_s,
        model.imputation_mean,
        model.feature_mean,
        model.feature_scale,
        mean,
        target_scale,
        coefficients,
    )


def group_metrics(
    truth_SI: FloatArray,
    predictions_SI: FloatArray,
    training_scale_SI: FloatArray,
    groups: NDArray[np.str_],
) -> dict[str, Any]:
    """Equal weight per physical group, then equal weight per replicate within group."""
    if truth_SI.shape != predictions_SI.shape or truth_SI.shape != (groups.size, 6):
        raise ValueError("metric shape mismatch")
    if not groups.size or not np.isfinite(predictions_SI).all():
        raise ValueError("metrics require nonempty finite predictions")
    unique, inverse, counts = np.unique(groups, return_inverse=True, return_counts=True)
    weights = 1.0 / (unique.size * counts[inverse])
    error = predictions_SI - truth_SI
    mse = np.sum(weights[:, None] * error**2, axis=0)
    center = np.sum(weights[:, None] * truth_SI, axis=0)
    variance = np.sum(weights[:, None] * (truth_SI - center) ** 2, axis=0)
    normalized = np.sqrt(mse) / training_scale_SI
    return dict(
        sample_count=int(groups.size),
        group_count=int(unique.size),
        mae_SI=np.sum(weights[:, None] * np.abs(error), axis=0).tolist(),
        rmse_SI=np.sqrt(mse).tolist(),
        normalized_rmse=normalized.tolist(),
        score=float(np.mean(normalized)),
        r2=[float(1 - m / v) if v > 0 else None for m, v in zip(mse, variance, strict=True)],
    )


def select_ridge(
    train: Batch,
    validation: Batch,
    validation_groups: NDArray[np.str_],
    alpha_candidates: tuple[float, ...],
) -> tuple[RidgeModel, list[dict[str, Any]]]:
    """No test argument: all fitted transforms and targets originate from train only."""
    records = []
    models = []
    for alpha in alpha_candidates:
        model = fit_ridge(*train, alpha)
        predicted = model.predict(*validation[:3])
        metrics = group_metrics(validation[3], predicted, model.target_scale_SI, validation_groups)
        records.append(dict(alpha=alpha, validation_score=metrics["score"]))
        models.append(model)
    if not records:
        raise ValueError("at least one alpha candidate required")
    winner = min(range(len(records)), key=lambda i: records[i]["validation_score"])
    return models[winner], records


def _batch(view: M1LearningView) -> Batch:
    return view.spectra_counts, view.feature_mask, view.exposure_s, view.targets_SI


def _physical_status(prediction: FloatArray) -> str:
    if not np.isfinite(prediction).all():
        return "prediction_failed_nonfinite"
    if np.any(prediction[:3] <= 0) or prediction[3] < 0 or np.any(np.abs(prediction[4:]) >= 1):
        return "predicted_nonphysical"
    return "predicted"


def _evaluate(dataset: Any, model: RidgeModel) -> tuple[dict[str, Any], dict[str, Any], list[Any]]:
    a = dataset.arrays
    predictions = np.full_like(a["targets_SI"], np.nan)
    metrics: dict[str, Any] = {}
    for split in SPLITS:
        view = dataset.view(split)
        predicted = model.predict(*_batch(view)[:3])
        predictions[view.sample_indices] = predicted
        groups = a["source_physical_groups"][view.sample_indices]
        metrics[split] = {
            "ridge": group_metrics(view.targets_SI, predicted, model.target_scale_SI, groups),
            "train_mean": group_metrics(
                view.targets_SI,
                np.broadcast_to(model.target_mean_SI, predicted.shape),
                model.target_scale_SI,
                groups,
            ),
        }
    rows = []
    for row in dataset.payload["sample_records"]:
        i = row["sample_index"]
        eligible = row["eligible_for_model"]
        score = float(np.max(np.abs(predictions[i] - a["targets_SI"][i]) / model.target_scale_SI))
        rows.append(
            dict(
                sample_index=i,
                case_id=row["case_id"],
                split=row["split"],
                source_physical_group=row["source_physical_group"],
                status=_physical_status(predictions[i])
                if eligible
                else "excluded_" + row["eligibility_reason"],
                max_normalized_absolute_error=score if eligible and np.isfinite(score) else None,
            )
        )
    return (
        dict(
            predictions_SI=predictions,
            targets_SI=a["targets_SI"].copy(),
            eligible_for_model=a["eligible_for_model"].copy(),
            sample_indices=a["sample_indices"].copy(),
            feature_wavelength_m=a["feature_wavelength_m"].copy(),
        ),
        metrics,
        rows,
    )


def _plot(root: Path, dataset: Any, arrays: dict[str, Any]) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 3, figsize=(13, 7.5), constrained_layout=True)
    labels = (
        "Excitation temperature [K]",
        "Column density [m^-2]",
        "Intrinsic sigma [m]",
        "Background amplitude [W m^-2 sr^-1 m^-1]",
        "Response tilt [1]",
        "Background slope [1]",
    )
    colors = {"train": "#9aa5b1", "validation": "#c77c26", "test": "#246a96"}
    for j, ax in enumerate(axes.flat):
        for split in SPLITS:
            selected = (dataset.arrays["split_names"] == split) & arrays["eligible_for_model"]
            ax.scatter(
                arrays["targets_SI"][selected, j],
                arrays["predictions_SI"][selected, j],
                s=20,
                alpha=0.65,
                color=colors[split],
                label=split,
            )
        valid = arrays["eligible_for_model"]
        values = np.r_[arrays["targets_SI"][valid, j], arrays["predictions_SI"][valid, j]]
        low, high = float(values.min()), float(values.max())
        pad = max((high - low) * 0.05, np.finfo(float).tiny)
        ax.plot([low - pad, high + pad], [low - pad, high + pad], "--", color="#333333", lw=1)
        ax.set(
            xlim=(low - pad, high + pad),
            ylim=(low - pad, high + pad),
            title=labels[j],
            xlabel="Simulation truth",
            ylabel="Ridge prediction",
        )
        ax.ticklabel_format(style="sci", axis="both", scilimits=(-3, 4))
        ax.grid(alpha=0.2)
    axes.flat[0].legend(loc="best", fontsize=8)
    fig.suptitle("M1 simulation-only ridge baseline | fixed physical-group splits", fontsize=13)
    fig.savefig(root / "prediction-parity.png", dpi=160)
    fig.savefig(root / "prediction-parity.svg")
    plt.close(fig)


def _report(p: dict[str, Any], chinese: bool) -> str:
    heading = "M1 首个学习基线执行报告" if chinese else "M1 first learning baseline run"
    note = (
        "仅限当前模拟域，不是实验精度。激发温度不是电子温度。训练区拟合缩放，验证区选 alpha；"
        "不在训练+验证上重训，冻结后评估测试区。非物理预测不截断、不删除。"
        if chinese
        else "Simulation-domain results, not experimental accuracy. Excitation temperature is not "
        "electron temperature. Train-only transforms, validation-only alpha selection, "
        "no train+validation refit; test evaluated after freezing. Nonphysical predictions "
        "are neither clipped nor dropped."
    )
    lines = [
        f"# {heading}",
        "",
        note,
        "",
        f"Run: `{p['config']['run_id']}`; alpha: `{p['selected_alpha']}`.",
        "",
        "```mermaid",
        "flowchart LR",
        "A[Saved masked counts + exposure] --> B[Train-only transforms]",
        "B --> C[Ridge alpha candidates]",
        "C --> D[Validation group score]",
        "D --> E[Frozen model]",
        "E --> F[Test + retained row statuses]",
        "```",
        "",
        "![Prediction / truth](prediction-parity.png)",
        "",
        "| Split | Rows / groups | Ridge normalized RMSE | Train-mean normalized RMSE |",
        "|---|---:|---:|---:|",
    ]
    for split, row in p["metrics"].items():
        m = row["ridge"]
        lines.append(
            f"| {split} | {m['sample_count']} / {m['group_count']} | {m['score']:.6f} | "
            f"{row['train_mean']['score']:.6f} |"
        )
    for split, row in p["metrics"].items():
        lines.extend(
            [
                "",
                f"## {split}",
                "",
                "| Target | SI unit | MAE | RMSE | RMSE / train std | R² |",
                "|---|---|---:|---:|---:|---:|",
            ]
        )
        m = row["ridge"]
        for j, name in enumerate(TARGET_NAMES):
            r2 = "undefined" if m["r2"][j] is None else f"{m['r2'][j]:.6f}"
            lines.append(
                f"| {name} | {TARGET_UNITS[j]} | {m['mae_SI'][j]:.6g} | "
                f"{m['rmse_SI'][j]:.6g} | {m['normalized_rmse'][j]:.6f} | {r2} |"
            )
    lines.extend(
        [
            "",
            "## Hard cases / 难例（验证、测试；保留样本）",
            "",
            "| Sample | Split | Case | Max abs error / train std | Status |",
            "|---:|---|---|---:|---|",
        ]
    )
    for row in p["hard_cases"]:
        lines.append(
            f"| {row['sample_index']} | {row['split']} | {row['case_id']} | "
            f"{row['max_normalized_absolute_error']:.6f} | {row['status']} |"
        )
    lines.extend(
        [
            "",
            "## Record / 记录",
            "",
            f"Retained rows: {len(p['sample_records'])}; "
            f"nonphysical predictions: {p['nonphysical_prediction_count']}.",
            f"Fit/selection seconds: {p['fit_selection_seconds']:.6f}.",
            "Metric weights: equal per physical group, equal per replicate within group. "
            "Normalized error uses training standard deviation; it is not percentage error.",
            "Model: model.npz; predictions: predictions.npz; row status: predictions.csv. "
            "Provenance, full validation grid and software versions: m1-ridge.manifest.json.",
            "No new physical simulation, noise draw, optimizer recovery or external data. "
            "Release rights and physical-input review remain inherited from the source dataset.",
            "",
        ]
    )
    return "\n".join(lines)


def run_m1_ridge(config_path: str | Path, directory: str | Path) -> Path:
    root = Path(directory).resolve()
    if root.exists():
        raise ValueError("learning run directory already exists")
    path = Path(config_path).resolve()
    config_hash = file_sha256(path)
    config = M1RidgeConfig.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    source_root = (path.parent / config.dataset_directory).resolve()
    sources = [
        dict(role=role, path=str(source), sha256=file_sha256(source))
        for role, source in (
            ("learning_config", path),
            ("dataset_manifest", source_root / MANIFEST_NAME),
            ("dataset_arrays", source_root / ARRAYS_NAME),
            ("algorithm", Path(__file__).resolve()),
        )
    ]
    dataset = load_m1_learning_dataset(source_root)
    train, validation = dataset.view("train"), dataset.view("validation")
    started = perf_counter()
    model, grid = select_ridge(
        _batch(train),
        _batch(validation),
        dataset.arrays["source_physical_groups"][validation.sample_indices],
        config.alpha_candidates,
    )
    seconds = perf_counter() - started
    arrays, metrics, rows = _evaluate(dataset, model)
    hard_cases = sorted(
        [
            r
            for r in rows
            if r["split"] != "train" and r["max_normalized_absolute_error"] is not None
        ],
        key=lambda r: r["max_normalized_absolute_error"],
        reverse=True,
    )[:10]
    p = dict(
        schema_version="1.0.0",
        method="train_scaled_asinh_rate_mask_exposure_ridge",
        created_at_utc=datetime.now(UTC).isoformat(),
        config=config.model_dump(mode="json"),
        selected_alpha=model.alpha,
        validation_candidates=grid,
        metrics=metrics,
        sample_records=rows,
        hard_cases=hard_cases,
        scaling_fit_split="train",
        selection_uses_test=False,
        refit_train_plus_validation=False,
        source_records=sources,
        inherited_source_records=dataset.payload["source_records"],
        atomic_sources=dataset.payload.get("atomic_sources", []),
        target_names=list(TARGET_NAMES),
        target_units=list(TARGET_UNITS),
        fit_selection_seconds=seconds,
        physical_simulation_count=0,
        new_noise_draw_count=0,
        optimizer_recovery_count=0,
        nonphysical_prediction_count=sum(r["status"] == "predicted_nonphysical" for r in rows),
        software=dict(
            arspectwin=__version__, python=platform.python_version(), numpy=np.__version__
        ),
        prediction_replay_tolerance=dict(normalized_atol=REPLAY_NORMALIZED_ATOL, rtol=0),
        normal_equation_relative_tolerance=NORMAL_EQUATION_RTOL,
    )
    if file_sha256(path) != config_hash or any(
        file_sha256(r["path"]) != r["sha256"] for r in sources
    ):
        raise ValueError("source changed during training")
    root.mkdir(parents=True)
    model_arrays: dict[str, Any] = model.arrays()
    np.savez_compressed(root / "model.npz", **model_arrays)
    np.savez_compressed(root / "predictions.npz", **arrays)
    _plot(root, dataset, arrays)
    with (root / "predictions.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["sample_index", "case_id", "split", "status", *TARGET_NAMES])
        for row in rows:
            i = row["sample_index"]
            writer.writerow(
                [
                    i,
                    row["case_id"],
                    row["split"],
                    row["status"],
                    *[float(v) if np.isfinite(v) else "" for v in arrays["predictions_SI"][i]],
                ]
            )
    for language in ("zh", "en"):
        (root / f"m1-ridge.{language}.md").write_text(
            _report(p, language == "zh"), encoding="utf-8"
        )
    p["output_hashes"] = {f.name: file_sha256(f) for f in root.iterdir() if f.is_file()}
    (root / RUN_MANIFEST).write_text(
        json.dumps(p, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8"
    )
    validate_m1_ridge(root)
    return root


def validate_m1_ridge(directory: str | Path) -> None:
    """Check source/output identities and replay predictions/metrics without training."""
    root = Path(directory).resolve()
    p = json.loads((root / RUN_MANIFEST).read_text(encoding="utf-8"))
    if (
        p["schema_version"] != "1.0.0"
        or p["scaling_fit_split"] != "train"
        or (p["selection_uses_test"] or p["refit_train_plus_validation"])
    ):
        raise ValueError("learning policy mismatch")
    required_outputs = {
        "model.npz",
        "predictions.npz",
        "predictions.csv",
        "prediction-parity.png",
        "prediction-parity.svg",
        "m1-ridge.zh.md",
        "m1-ridge.en.md",
    }
    if set(p["output_hashes"]) != required_outputs:
        raise ValueError("learning output inventory mismatch")
    for name, digest in p["output_hashes"].items():
        if file_sha256(root / name) != digest:
            raise ValueError("learning output hash mismatch: " + name)
    sources = {r["role"]: r for r in p["source_records"]}
    if len(sources) != 4 or set(sources) != {
        "learning_config",
        "dataset_manifest",
        "dataset_arrays",
        "algorithm",
    }:
        raise ValueError("learning source inventory mismatch")
    for row in sources.values():
        if file_sha256(row["path"]) != row["sha256"]:
            raise ValueError("learning source hash mismatch: " + row["role"])
    config = M1RidgeConfig.model_validate(p["config"])
    config_path = Path(sources["learning_config"]["path"])
    original_config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if M1RidgeConfig.model_validate(original_config) != config:
        raise ValueError("learning configuration identity mismatch")
    source_root = (config_path.parent / config.dataset_directory).resolve()
    if Path(sources["dataset_manifest"]["path"]) != source_root / MANIFEST_NAME or (
        Path(sources["dataset_arrays"]["path"]) != source_root / ARRAYS_NAME
    ):
        raise ValueError("learning dataset identity mismatch")
    dataset = load_m1_learning_dataset(source_root)
    with np.load(root / "model.npz", allow_pickle=False) as data:
        model = RidgeModel.from_arrays({k: data[k] for k in data.files})
    if model.alpha != p["selected_alpha"] or model.alpha not in config.alpha_candidates:
        raise ValueError("selected alpha mismatch")
    candidates = p["validation_candidates"]
    if [r["alpha"] for r in candidates] != list(config.alpha_candidates) or (
        min(candidates, key=lambda r: r["validation_score"])["alpha"] != model.alpha
    ):
        raise ValueError("alpha selection record mismatch")
    # Recompute train statistics and check stationarity; no solve or alpha refit is performed.
    train = dataset.view("train")
    transform = _training_transform(*_batch(train), model.alpha)
    for key, expected_stat in transform.arrays().items():
        if key not in {"alpha", "coefficients"} and not np.array_equal(
            model.arrays()[key], expected_stat
        ):
            raise ValueError("train-only transform mismatch: " + key)
    x = model.features(*_batch(train)[:3])
    y = (train.targets_SI - model.target_mean_SI) / model.target_scale_SI
    residual = x.T @ (x @ model.coefficients - y) + model.alpha * model.coefficients
    relative_residual = np.linalg.norm(residual) / max(1.0, float(np.linalg.norm(x.T @ y)))
    if relative_residual > NORMAL_EQUATION_RTOL:
        raise ValueError("ridge normal-equation mismatch")
    expected, metrics, rows = _evaluate(dataset, model)
    selected = next(r for r in candidates if r["alpha"] == model.alpha)
    if selected["validation_score"] != metrics["validation"]["ridge"]["score"]:
        raise ValueError("selected validation score mismatch")
    with np.load(root / "predictions.npz", allow_pickle=False) as data:
        if set(data.files) != set(expected):
            raise ValueError("prediction array inventory mismatch")
        for key, value in expected.items():
            equal = (
                np.allclose(
                    data[key] / model.target_scale_SI,
                    value / model.target_scale_SI,
                    rtol=0,
                    atol=REPLAY_NORMALIZED_ATOL,
                    equal_nan=True,
                )
                if key in {"predictions_SI", "targets_SI"}
                else np.array_equal(data[key], value)
            )
            if not equal:
                raise ValueError("prediction replay mismatch: " + key)
    if p["metrics"] != metrics or p["sample_records"] != rows:
        raise ValueError("learning metric/status replay mismatch")
    if p["nonphysical_prediction_count"] != sum(
        r["status"] == "predicted_nonphysical" for r in rows
    ):
        raise ValueError("nonphysical prediction inventory mismatch")
    for language in ("zh", "en"):
        if (root / f"m1-ridge.{language}.md").read_text(encoding="utf-8") != _report(
            p, language == "zh"
        ):
            raise ValueError("learning report mismatch")

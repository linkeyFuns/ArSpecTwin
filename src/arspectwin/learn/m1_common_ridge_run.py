"""Frozen file-backed common-band ridge comparison; no new spectra or physical fits."""

from __future__ import annotations

import csv
import io
import os
import platform
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin import __version__
from arspectwin.atomic import file_sha256
from arspectwin.atomic_io import replace_with_retry
from arspectwin.datasets import m1_common_bands as common
from arspectwin.datasets import m1_instrument as native
from arspectwin.datasets.m1_learning import TARGET_NAMES, TARGET_UNITS
from arspectwin.learn import m1_common_ridge as numerical
from arspectwin.learn import m1_ridge as legacy
from arspectwin.schemas import StrictModel
from arspectwin.simulate import m1_shared_design as shared
from arspectwin.simulate.m1_simulation_job import _canonical, _now, _read

MANIFEST = "common-ridge.manifest.json"
STATE = "common-ridge.state.json"
INPUTS = "run-inputs.manifest.json"
SELECTION = "model-selection.manifest.json"
SPLITS = ("train", "validation", "test")
METHOD = "group_balanced_train_only_common_band_ridge_nominal_instrument_ablation"


class CommonRidgeConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    run_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
    dataset_directories: tuple[Path, ...] = Field(min_length=1, max_length=16)
    alpha_candidates: tuple[float, ...] = Field(min_length=1, max_length=32)
    instrument_modes: tuple[numerical.Mode, ...] = Field(min_length=1, max_length=2)
    group_weight_policy: Literal["equal_physical_groups_then_equal_observations"]
    selection_score: Literal["mean_group_normalized_rmse_over_six_targets"]

    @model_validator(mode="after")
    def contracts(self) -> CommonRidgeConfig:
        if len(set(self.dataset_directories)) != len(self.dataset_directories):
            raise ValueError("duplicate dataset directories")
        if len(set(self.instrument_modes)) != len(self.instrument_modes):
            raise ValueError("duplicate ablation modes")
        if len(set(self.alpha_candidates)) != len(self.alpha_candidates) or any(
            not np.isfinite(a) or a <= 0 for a in self.alpha_candidates
        ):
            raise ValueError("unique finite positive alpha candidates required")
        return self


def _config(path: Path) -> CommonRidgeConfig:
    return CommonRidgeConfig.model_validate(yaml.safe_load(path.read_bytes()))


def _load(
    path: Path,
    config: CommonRidgeConfig,
) -> tuple[numerical.GroupedBandInputs, list[dict[str, str]]]:
    roots = [(path.parent / p).resolve() for p in config.dataset_directories]
    if len(set(roots)) != len(roots):
        raise ValueError("dataset aliases resolve to the same directory")
    datasets = [common.load_common_band_dataset(r) for r in roots]
    contexts = [
        _read(Path(d.payload["config"]["source_plan_directory"]) / shared.MANIFEST)[
            "source_context_id"
        ]
        for d in datasets
    ]
    data = numerical.assemble_inputs(datasets, contexts)
    if data.payload["target_names"] != list(TARGET_NAMES) or data.payload["target_units"] != list(
        TARGET_UNITS
    ):
        raise ValueError("baseline requires the existing six-target M1 SI convention")
    sources = [r for d in datasets for r in d.payload["source_bindings"]]
    source_paths = [
        path,
        Path(__file__).resolve(),
        Path(numerical.__file__).resolve(),
        Path(legacy.__file__).resolve(),
        Path(common.__file__).resolve(),
    ]
    source_paths += [p for r in roots for p in r.rglob("*") if p.is_file()]
    sources += [dict(path=str(p.resolve()), sha256=file_sha256(p)) for p in source_paths]
    bindings = list({r["path"]: dict(path=r["path"], sha256=r["sha256"]) for r in sources}.values())
    native._check_sources(bindings)
    data.payload["dataset_directories"] = [str(r) for r in roots]
    data.payload["source_plan_directories"] = [
        d.payload["config"]["source_plan_directory"] for d in datasets
    ]
    for row in data.rows:
        i = row["global_sample_index"]
        row["baseline_eligible_for_model"] = bool(data.arrays["eligible_for_model"][i])
    if any(not data.batch(s)[0].shape[0] for s in SPLITS):
        raise ValueError("each frozen partition needs eligible observations")
    data.payload["eligible_split_counts"] = {
        s: int(((data.arrays["frozen_split"] == s) & data.arrays["eligible_for_model"]).sum())
        for s in SPLITS
    }
    train = (data.arrays["frozen_split"] == "train") & data.arrays["eligible_for_model"]
    data.arrays["train_weight"] = np.zeros(data.payload["sample_count"])
    data.arrays["train_weight"][train] = numerical.group_weights(
        data.arrays["source_physical_groups"][train]
    )
    return data, bindings


def _guard(root: Path, sources: list[dict[str, str]], data: numerical.GroupedBandInputs) -> None:
    directories = [
        Path(p)
        for key in ("dataset_directories", "source_plan_directories")
        for p in data.payload[key]
    ]
    for p in directories:
        if root.is_relative_to(p) or p.is_relative_to(root):
            raise ValueError("learning output overlaps a frozen dataset")
    if any(Path(r["path"]).is_relative_to(root) for r in sources):
        raise ValueError("learning output overlaps an input source")


def _inventory(root: Path) -> dict[str, str]:
    result = {}
    for p in sorted(root.rglob("*")):
        if p.is_symlink() or not p.resolve().is_relative_to(root):
            raise ValueError("baseline artifact escape")
        if p.is_file() and p.name not in {MANIFEST, STATE, "baseline.pending.json"}:
            result[p.relative_to(root).as_posix()] = file_sha256(p)
    return result


def _state(root: Path, state: dict[str, Any]) -> None:
    state["content_sha256"] = native._digest(
        {k: v for k, v in state.items() if k != "content_sha256"}
    )
    pending = root / "baseline.pending.json"
    with pending.open("wb") as stream:
        stream.write(_canonical(state) + b"\n")
        stream.flush()
        os.fsync(stream.fileno())
    replace_with_retry(pending, root / STATE)


def _phase(root: Path, state: dict[str, Any], name: str) -> None:
    state["phase"] = name
    state["history"].append(dict(phase=name, timestamp_utc=_now()))
    _state(root, state)


def _csv(rows: list[dict[str, Any]], fields: list[str]) -> bytes:
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fields, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8-sig")


def _evaluate(
    data: numerical.GroupedBandInputs,
    models: dict[str, numerical.GroupedRidgeModel | None],
    target_mean: numerical.FloatArray,
    target_scale: numerical.FloatArray,
) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    a, modes = data.arrays, list(models)
    eligible = a["eligible_for_model"]
    n = data.payload["sample_count"]
    predictions = np.full((len(modes), n, 6), np.nan)
    mean_predictions = np.full((n, 6), np.nan)
    mean_predictions[eligible] = target_mean
    metrics: dict[str, Any] = {}
    records = []
    for mi, mode in enumerate(modes):
        model = models[mode]
        error = None
        if model is not None:
            try:
                predictions[mi, eligible] = model.predict(
                    a["rate_counts_s"][eligible],
                    a["exposure_s"][eligible],
                    a["metadata_SI"][eligible],
                )
            except Exception as caught:
                error = dict(type=type(caught).__name__, message=str(caught))
        metrics[mode] = {}
        for split in SPLITS:
            selected = eligible & (a["frozen_split"] == split)
            predicted = predictions[mi, selected]
            mean_result = legacy.group_metrics(
                a["targets_SI"][selected],
                mean_predictions[selected],
                target_scale,
                a["source_physical_groups"][selected],
            )
            result = (
                legacy.group_metrics(
                    a["targets_SI"][selected],
                    predicted,
                    target_scale,
                    a["source_physical_groups"][selected],
                )
                if np.isfinite(predicted).all()
                else None
            )
            per_profile = {}
            for profile in data.payload["nominal_profiles"]:
                local = selected & (a["profile_id"] == profile)
                if local.any():
                    per_profile[profile] = (
                        legacy.group_metrics(
                            a["targets_SI"][local],
                            predictions[mi, local],
                            target_scale,
                            a["source_physical_groups"][local],
                        )
                        if np.isfinite(predictions[mi, local]).all()
                        else None
                    )
            metrics[mode][split] = dict(
                ridge=result,
                train_mean=mean_result,
                by_profile=per_profile,
                prediction_failure_count=int((~np.isfinite(predicted).all(axis=1)).sum()),
            )
        for i, row in enumerate(data.rows):
            status = (
                (
                    legacy._physical_status(predictions[mi, i])
                    if model is not None
                    else "model_failed"
                )
                if eligible[i]
                else "excluded_" + row["baseline_eligibility_reason"]
            )
            residual = np.abs(predictions[mi, i] - a["targets_SI"][i]) / target_scale
            records.append(
                dict(
                    row,
                    mode=mode,
                    status=status,
                    upstream_status=row["status"],
                    prediction_error=error,
                    max_normalized_absolute_error=float(residual.max())
                    if np.isfinite(residual).all()
                    else None,
                )
            )
    arrays = dict(
        predictions_SI=predictions,
        train_mean_predictions_SI=mean_predictions,
        targets_SI=a["targets_SI"],
        eligible_for_model=eligible,
        frozen_split=a["frozen_split"],
        source_physical_groups=a["source_physical_groups"],
        profile_id=a["profile_id"],
        mode=np.asarray(modes),
        source_dataset_index=a["source_dataset_index"],
        source_sample_index=a["source_sample_index"],
    )
    return arrays, metrics, records


def _plot(
    root: Path, data: numerical.GroupedBandInputs, arrays: dict[str, Any], metrics: dict[str, Any]
) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    labels = [
        "Excitation temperature / kK",
        "Upper-state column / 1e10 m$^{-2}$",
        "Intrinsic Gaussian sigma / nm",
        "Source background / $10^4$\nW m$^{-2}$ sr$^{-1}$ m$^{-1}$",
        "Response tilt",
        "Background slope",
    ]
    scales = np.asarray([1e3, 1e10, 1e-9, 1e4, 1, 1])
    modes = arrays["mode"].tolist()
    colors = {"bands_only": "#25577E", "instrument_aware": "#B17638"}
    chosen = arrays["eligible_for_model"] & (arrays["frozen_split"] == "test")
    fig, axes = plt.subplots(2, 3, figsize=(13, 7.5), constrained_layout=True)
    for j, ax in enumerate(axes.flat):
        values = [arrays["targets_SI"][chosen, j] / scales[j]]
        for mi, mode in enumerate(modes):
            x = arrays["targets_SI"][chosen, j] / scales[j]
            y = arrays["predictions_SI"][mi, chosen, j] / scales[j]
            ax.scatter(x, y, s=30, alpha=0.85, c=colors[mode], label=mode)
            values.append(y[np.isfinite(y)])
        finite = np.concatenate(values)
        if finite.size:
            lo, hi = float(finite.min()), float(finite.max())
            ax.plot([lo, hi], [lo, hi], "--", c="#737D87", lw=1)
        ax.set_title(labels[j], loc="left", fontsize=10)
        ax.set_xlabel("Configured truth")
        ax.set_ylabel("Unclipped prediction")
        ax.grid(alpha=0.2)
    axes[0, 0].legend(fontsize=8)
    fig.suptitle(
        "Frozen test-group predictions | development simulation only; not experimental accuracy",
        fontsize=13,
    )
    fig.savefig(root / "prediction-parity.png", dpi=170)
    plt.close(fig)
    fig, axes = plt.subplots(2, 3, figsize=(13, 7.3), constrained_layout=True)
    for j, ax in enumerate(axes.flat):
        x = np.arange(3)
        for mi, mode in enumerate(modes):
            y = [
                metrics[mode][s]["ridge"]["normalized_rmse"][j]
                if metrics[mode][s]["ridge"]
                else np.nan
                for s in SPLITS
            ]
            ax.bar(x + (mi - 0.5) * 0.23, y, 0.23, color=colors[mode], label=mode)
        mean_y = [metrics[modes[0]][s]["train_mean"]["normalized_rmse"][j] for s in SPLITS]
        ax.plot(x, mean_y, "s--", color="#737D87", lw=1, ms=4, label="train mean")
        ax.set_xticks(x, ["Train", "Validation", "Test"])
        ax.set_title(labels[j], loc="left", fontsize=10)
        ax.set_ylabel("Group RMSE / training std")
        ax.grid(axis="y", alpha=0.2)
    axes[0, 0].legend(fontsize=8)
    fig.suptitle(
        "Per-target grouped errors | lower is better; normalization is not percentage error",
        fontsize=13,
    )
    fig.savefig(root / "target-errors.png", dpi=170)
    plt.close(fig)


def _report(payload: dict[str, Any], lang: str) -> str:
    zh = lang == "zh"
    lines = [
        "# M1 共同波段分组回归基线" if zh else "# M1 grouped common-band ridge baseline",
        "",
        (
            "这是保存模拟数据的开发对照，不是实验精度或跨未知仪器泛化证明。"
            if zh
            else "Saved-simulation development comparison, not experimental accuracy "
            "or unseen-instrument generalization."
        ),
        "",
        f"Run: `{payload['run_id']}`; {payload['cohort']['sample_count']} slots; "
        f"{payload['cohort']['eligible_row_count']} eligible noisy rows; "
        f"{payload['cohort']['physical_group_count']} physical groups.",
        "",
        (
            "所有统计只由训练组得到；每个物理组总权重相同，组内观测均分。模型先冻结，后计算测试指标。"
            if zh
            else "Train-only statistics and equal physical-group weights, "
            "shared within each group. "
            "Models frozen before test metrics."
        ),
        "",
        "| Mode | Alpha | Train score | Validation score | Test score |",
        "|---|---:|---:|---:|---:|",
    ]
    for mode in payload["instrument_modes"]:
        model = payload["selected_models"][mode]
        scores = [
            payload["metrics"][mode][s]["ridge"]["score"]
            if payload["metrics"][mode][s]["ridge"]
            else None
            for s in SPLITS
        ]
        lines.append(
            f"| {mode} | {model['alpha'] if model else 'failed'} | "
            + " | ".join("—" if v is None else f"{v:.6f}" for v in scores)
            + " |"
        )
    for mode in payload["instrument_modes"]:
        result = payload["metrics"][mode]["test"]["ridge"]
        lines += [
            "",
            f"## {mode}: test groups",
            "",
            "| Target | Unit | MAE | RMSE | RMSE / train std | R² |",
            "|---|---|---:|---:|---:|---:|",
        ]
        if result:
            for i, name in enumerate(payload["cohort"]["target_names"]):
                r2 = result["r2"][i]
                lines.append(
                    f"| {name} | {payload['cohort']['target_units'][i]} | "
                    f"{result['mae_SI'][i]:.6g} | "
                    f"{result['rmse_SI'][i]:.6g} | {result['normalized_rmse'][i]:.6f} | "
                    + ("undefined" if r2 is None else f"{r2:.6f}")
                    + " |"
                )
        else:
            lines.append("Predictions unavailable; all failed slots retained.")
    lines += [
        "",
        "![Parity](prediction-parity.png)",
        "",
        "![Errors](target-errors.png)",
        "",
        (
            "仪器感知输入仅使用名义像素宽度、恒定 ILSF FWHM 和波段边界，及其与波段的交互。"
            "不输入真值倾斜系数。输出不裁剪；非物理预测与全部排除/失败保留。"
            if zh
            else "Aware inputs use only nominal pixel width, constant ILSF FWHM "
            "and wavelength bounds, "
            "plus band interactions. Truth tilt is not an input. Predictions remain unclipped; "
            "all nonphysical/excluded/failed slots remain stored."
        ),
        "",
        (
            "宽波段丢失局部线形；此结果不能证明本征线宽可辨识。条件协方差保留但未用作反演似然或参数置信区间。"
            if zh
            else "Broad bands lose local shape; this does not establish intrinsic-width "
            "identifiability. Conditional covariance is retained, "
            "not used as an inverse likelihood or parameter interval."
        ),
        "",
        "[Manifest](common-ridge.manifest.json) · [Selection](model-selection.manifest.json) · "
        "[All rows](predictions.csv) · [Arrays](predictions.npz)",
        "",
    ]
    return "\n".join(lines)


def run_common_ridge(config_path: str | Path, directory: str | Path) -> Path:
    root, path = Path(directory).resolve(), Path(config_path).resolve()
    if root.exists():
        raise FileExistsError("refusing to overwrite common-band baseline")
    config = _config(path)
    data, sources = _load(path, config)
    _guard(root, sources, data)
    root.mkdir(parents=True, exist_ok=False)
    state: dict[str, Any] = dict(
        schema_version="1.0.0",
        method=METHOD,
        directory=str(root),
        status="running",
        phase="freezing_inputs",
        history=[],
        error=None,
        duration_s=None,
        manifest_sha256=None,
        artifacts={},
    )
    started = perf_counter()
    _phase(root, state, "freezing_inputs")
    try:
        inputs = dict(
            schema_version="1.0.0",
            config_path=str(path),
            config=config.model_dump(mode="json"),
            cohort=data.payload,
            source_bindings=sources,
            new_cpu_propagation_count=0,
            new_noise_draw_count=0,
            test_used_for_selection=False,
        )
        (root / INPUTS).write_bytes(_canonical(inputs) + b"\n")
        np.savez_compressed(root / "combined-inputs.npz", **data.arrays)
        fields = [
            "global_sample_index",
            "source_dataset_index",
            "source_sample_index",
            "profile_id",
            "case_id",
            "source_physical_group",
            "noise_mode",
            "frozen_split",
            "status",
            "eligible_for_model",
            "baseline_eligible_for_model",
            "baseline_eligibility_reason",
            "cross_source_duplicate_of_global_index",
            "exposure_s",
        ]
        (root / "combined-index.csv").write_bytes(_csv(data.rows, fields))
        train, validation = data.batch("train"), data.batch("validation")
        stats = numerical.training_transform(*train, "bands_only", config.alpha_candidates[0])
        models: dict[str, numerical.GroupedRidgeModel | None] = {}
        selected: dict[str, Any] = {}
        histories = {}
        _phase(root, state, "training_and_validation_selection")
        for mode in config.instrument_modes:
            model, history = numerical.select_grouped_ridge(
                train, validation, mode, config.alpha_candidates
            )
            models[mode], histories[mode] = model, history
            selected[mode] = None
            if model is not None:
                name = f"model.{mode}.npz"
                np.savez_compressed(root / name, **model.arrays())
                selected[mode] = dict(
                    alpha=model.alpha,
                    path=name,
                    sha256=file_sha256(root / name),
                    feature_count=model.coefficients.shape[0],
                    normal_equation_relative_residual=numerical.stationarity_residual(model, train),
                )
        selection = dict(
            input_manifest_sha256=file_sha256(root / INPUTS),
            selected_models=selected,
            validation_candidates=histories,
            test_evaluated_at_freeze=False,
            selection_uses_test=False,
            refit_train_plus_validation=False,
        )
        (root / SELECTION).write_bytes(_canonical(selection) + b"\n")
        _phase(root, state, "models_frozen_then_test_evaluation")
        arrays, metrics, records = _evaluate(
            data, models, stats.target_mean_SI, stats.target_scale_SI
        )
        np.savez_compressed(root / "predictions.npz", **arrays)
        prediction_rows = []
        for row in records:
            i = row["global_sample_index"]
            mi = config.instrument_modes.index(row["mode"])
            prediction_rows.append(
                dict(
                    row,
                    **{
                        n: float(v) if np.isfinite(v) else ""
                        for n, v in zip(TARGET_NAMES, arrays["predictions_SI"][mi, i], strict=True)
                    },
                )
            )
        (root / "predictions.csv").write_bytes(
            _csv(
                prediction_rows,
                [
                    "mode",
                    *fields,
                    "upstream_status",
                    "max_normalized_absolute_error",
                    *TARGET_NAMES,
                ],
            )
        )
        payload = dict(
            schema_version="1.0.0",
            method=METHOD,
            run_id=config.run_id,
            config_path=str(path),
            config=config.model_dump(mode="json"),
            cohort=data.payload,
            input_manifest_sha256=file_sha256(root / INPUTS),
            selection_manifest_sha256=file_sha256(root / SELECTION),
            source_bindings=sources,
            instrument_modes=list(config.instrument_modes),
            selected_models=selected,
            validation_candidates=histories,
            metrics=metrics,
            sample_records=records,
            scaling_fit_split="train",
            selection_uses_test=False,
            refit_train_plus_validation=False,
            model_training_performed=True,
            evaluation_ready=False,
            new_cpu_propagation_count=0,
            new_noise_draw_count=0,
            optimizer_recovery_count=0,
            training_fit_attempt_count=sum(len(h) for h in histories.values()),
            failed_candidate_count=sum(
                r["status"] == "fit_failed" for h in histories.values() for r in h
            ),
            nonphysical_prediction_count=sum(
                r["status"] == "predicted_nonphysical" for r in records
            ),
            repeated_slot_count=sum(
                r["cross_source_duplicate_of_global_index"] is not None for r in data.rows
            ),
            covariance_usage=(
                "stored input covariance; not weighting a physical likelihood "
                "or supplying parameter intervals"
            ),
            normal_equation_relative_tolerance=numerical.NORMAL_EQUATION_RTOL,
            prediction_replay_normalized_atol=numerical.REPLAY_NORMALIZED_ATOL,
            software=dict(
                arspectwin=__version__, python=platform.python_version(), numpy=np.__version__
            ),
        )
        _plot(root, data, arrays, metrics)
        for lang in ("zh", "en"):
            (root / f"common-ridge.{lang}.md").write_text(_report(payload, lang), encoding="utf-8")
        native._check_sources(sources)
        payload["output_hashes"] = _inventory(root)
        (root / MANIFEST).write_bytes(_canonical(payload) + b"\n")
        has_failures = any(m is None for m in models.values()) or any(
            r["status"].startswith("prediction_failed") for r in records
        )
        state.update(
            status="completed_with_failures" if has_failures else "completed",
            manifest_sha256=file_sha256(root / MANIFEST),
            phase="finished",
        )
    except BaseException as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
        raise
    finally:
        state.update(duration_s=perf_counter() - started, artifacts=_inventory(root))
        _state(root, state)
    return root


def inspect_common_ridge(directory: str | Path) -> dict[str, Any]:
    root = Path(directory).resolve()
    state = _read(root / STATE)
    if (
        state["method"] != METHOD
        or state["directory"] != str(root)
        or state["content_sha256"]
        != native._digest({k: v for k, v in state.items() if k != "content_sha256"})
    ):
        raise ValueError("baseline state identity/checksum mismatch")
    if state["status"] != "running" and state["artifacts"] != _inventory(root):
        raise ValueError("baseline artifact inventory/hash mismatch")
    if (
        state["status"] in {"completed", "completed_with_failures"}
        and file_sha256(root / MANIFEST) != state["manifest_sha256"]
    ):
        raise ValueError("baseline manifest hash mismatch")
    if state["status"] == "failed" and not state["error"]:
        raise ValueError("failed baseline must retain an error")
    return state


def _equal_arrays(
    path: Path, expected: dict[str, Any], scale: numerical.FloatArray | None = None
) -> None:
    with np.load(path, allow_pickle=False) as saved:
        if set(saved.files) != set(expected):
            raise ValueError("baseline array inventory mismatch")
        for key, value in expected.items():
            if scale is not None and key in {"predictions_SI", "train_mean_predictions_SI"}:
                equal = np.allclose(
                    saved[key] / scale,
                    value / scale,
                    rtol=0,
                    atol=numerical.REPLAY_NORMALIZED_ATOL,
                    equal_nan=True,
                )
            else:
                equal = (
                    np.array_equal(saved[key], value, equal_nan=True)
                    if value.dtype.kind in "fc"
                    else np.array_equal(saved[key], value)
                )
            if saved[key].shape != value.shape or saved[key].dtype != value.dtype or not equal:
                raise ValueError("baseline array replay mismatch: " + key)


def validate_common_ridge(directory: str | Path) -> None:
    """Replay saved input/statistics/selected-model stationarity/predictions, never refit."""
    root = Path(directory).resolve()
    if inspect_common_ridge(root)["status"] not in {"completed", "completed_with_failures"}:
        raise ValueError("terminal baseline result required")
    p, inputs, selection = (_read(root / name) for name in (MANIFEST, INPUTS, SELECTION))
    if p["output_hashes"] != _inventory(root):
        raise ValueError("baseline output hash mismatch")
    native._check_sources(p["source_bindings"])
    if p["input_manifest_sha256"] != file_sha256(root / INPUTS) or p[
        "selection_manifest_sha256"
    ] != file_sha256(root / SELECTION):
        raise ValueError("freeze manifest hash mismatch")
    config = _config(Path(p["config_path"]))
    if (
        config.model_dump(mode="json") != p["config"]
        or inputs["config"] != p["config"]
        or (
            p["scaling_fit_split"] != "train"
            or p["selection_uses_test"]
            or p["refit_train_plus_validation"]
            or selection["test_evaluated_at_freeze"]
            or selection["selection_uses_test"]
            or selection["selected_models"] != p["selected_models"]
            or selection["validation_candidates"] != p["validation_candidates"]
            or selection["input_manifest_sha256"] != p["input_manifest_sha256"]
        )
    ):
        raise ValueError("baseline selection/configuration contract mismatch")
    data, sources = _load(Path(p["config_path"]), config)
    if (
        data.payload != p["cohort"]
        or inputs["cohort"] != p["cohort"]
        or sources != p["source_bindings"]
    ):
        raise ValueError("baseline frozen input replay mismatch")
    _equal_arrays(root / "combined-inputs.npz", data.arrays)
    train = data.batch("train")
    stats = numerical.training_transform(*train, "bands_only", config.alpha_candidates[0])
    models: dict[str, numerical.GroupedRidgeModel | None] = {}
    for mode in config.instrument_modes:
        records, chosen = p["validation_candidates"][mode], p["selected_models"][mode]
        if [r["alpha"] for r in records] != list(config.alpha_candidates):
            raise ValueError("candidate trial inventory mismatch")
        success = [r for r in records if r["status"] == "fitted"]
        if chosen is None:
            if success:
                raise ValueError("successful candidates cannot be silently unselected")
            models[mode] = None
            continue
        if (
            not success
            or min(success, key=lambda r: r["validation_score"])["alpha"] != chosen["alpha"]
        ):
            raise ValueError("validation-only selected alpha mismatch")
        if file_sha256(root / chosen["path"]) != chosen["sha256"]:
            raise ValueError("selected-model hash mismatch")
        with np.load(root / chosen["path"], allow_pickle=False) as saved:
            model = numerical.GroupedRidgeModel.from_arrays({k: saved[k] for k in saved.files})
        if model.mode != mode or model.alpha != chosen["alpha"]:
            raise ValueError("selected model identity mismatch")
        expected = numerical.training_transform(*train, mode, model.alpha)
        for key, value in expected.arrays().items():
            if key != "coefficients" and not np.array_equal(model.arrays()[key], value):
                raise ValueError("train-only transform replay mismatch: " + key)
        if numerical.stationarity_residual(model, train) > numerical.NORMAL_EQUATION_RTOL:
            raise ValueError("selected-model normal-equation mismatch")
        models[mode] = model
    arrays, metrics, rows = _evaluate(data, models, stats.target_mean_SI, stats.target_scale_SI)
    _equal_arrays(root / "predictions.npz", arrays, stats.target_scale_SI)
    if p["metrics"] != metrics or p["sample_records"] != rows:
        raise ValueError("baseline prediction metric/status replay mismatch")
    for mode_name, selected_model in models.items():
        if selected_model is not None:
            chosen = next(
                r
                for r in p["validation_candidates"][mode_name]
                if r["alpha"] == selected_model.alpha
            )
            if chosen["validation_metrics"] != metrics[mode_name]["validation"]["ridge"]:
                raise ValueError("selected validation metric mismatch")
    for lang in ("zh", "en"):
        if (root / f"common-ridge.{lang}.md").read_text("utf-8") != _report(p, lang):
            raise ValueError("baseline bilingual report replay mismatch")

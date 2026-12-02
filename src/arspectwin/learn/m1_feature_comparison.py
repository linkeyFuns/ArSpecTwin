"""Frozen paired common/local/combined Ridge ablation; no new physical propagation."""

from __future__ import annotations

import os
import platform
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.atomic import file_sha256
from arspectwin.atomic_io import replace_with_retry
from arspectwin.datasets import m1_instrument as native
from arspectwin.datasets import m1_local_lines as local
from arspectwin.learn import m1_common_ridge as numerical
from arspectwin.learn import m1_common_ridge_run as earlier
from arspectwin.learn import m1_feature_comparison_report as presentation
from arspectwin.learn import m1_feature_inputs as inputs_module
from arspectwin.learn import m1_ridge as metrics_module
from arspectwin.learn.m1_feature_inputs import INPUT_KINDS, SPLITS, FeatureInputs
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_simulation_job import _canonical, _now, _read

MANIFEST = "feature-comparison.manifest.json"
STATE = "feature-comparison.state.json"
INPUTS = "run-inputs.manifest.json"
SELECTION = "model-selection.manifest.json"
METHOD = "paired_group_balanced_common_local_combined_ridge_ablation"
_plot = presentation.plot_comparison


class FeatureComparisonConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    run_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
    dataset_directory: Path
    frozen_common_baseline_directory: Path | None = None
    alpha_candidates: tuple[float, ...] = Field(min_length=1, max_length=32)
    instrument_modes: tuple[numerical.Mode, ...] = Field(min_length=1, max_length=2)
    group_weight_policy: Literal["equal_physical_groups_then_equal_observations"]
    selection_score: Literal["mean_group_normalized_rmse_over_six_targets"]

    @model_validator(mode="after")
    def contracts(self) -> FeatureComparisonConfig:
        if len(set(self.instrument_modes)) != len(self.instrument_modes):
            raise ValueError("duplicate metadata modes")
        if len(set(self.alpha_candidates)) != len(self.alpha_candidates) or any(
            not np.isfinite(v) or v <= 0 for v in self.alpha_candidates
        ):
            raise ValueError("unique positive finite alpha candidates required")
        return self


def _config(path: Path) -> FeatureComparisonConfig:
    return FeatureComparisonConfig.model_validate(yaml.safe_load(path.read_bytes()))


def _load(
    path: Path, config: FeatureComparisonConfig
) -> tuple[FeatureInputs, list[dict[str, str]]]:
    root = (path.parent / config.dataset_directory).resolve()
    dataset = local.load_local_line_dataset(root)
    data = inputs_module.assemble_feature_inputs(dataset)
    directories = [root]
    sources = list(dataset.payload["source_bindings"])
    if config.frozen_common_baseline_directory is not None:
        reference = (path.parent / config.frozen_common_baseline_directory).resolve()
        if earlier.inspect_common_ridge(reference)["status"] not in {
            "completed",
            "completed_with_failures",
        }:
            raise ValueError("completed frozen common baseline required")
        old = _read(reference / earlier.MANIFEST)
        _check_reference_cohort(reference, data)
        sources += old["source_bindings"]
        directories.append(reference)
        data.payload["frozen_common_baseline_directory"] = str(reference)
    else:
        data.payload["frozen_common_baseline_directory"] = None
    source_paths = [
        path,
        Path(__file__).resolve(),
        Path(numerical.__file__).resolve(),
        Path(inputs_module.__file__).resolve(),
        Path(presentation.__file__).resolve(),
        Path(earlier.__file__).resolve(),
        Path(metrics_module.__file__).resolve(),
        Path(local.__file__).resolve(),
        Path(__file__).resolve().parents[3] / "workflows/run_feature_comparison.py",
    ]
    source_paths += [p for r in directories for p in r.rglob("*") if p.is_file()]
    sources += [dict(path=str(p.resolve()), sha256=file_sha256(p)) for p in source_paths]
    bindings = list({r["path"]: dict(path=r["path"], sha256=r["sha256"]) for r in sources}.values())
    native._check_sources(bindings)
    data.payload["dataset_directory"] = str(root)
    data.payload["source_plan_directories"] = dataset.payload["source_plan_directories"]
    data.payload["input_kinds"] = list(INPUT_KINDS)
    return data, bindings


def _guard(root: Path, data: FeatureInputs, sources: list[dict[str, str]]) -> None:
    directories = [data.payload["dataset_directory"], *data.payload["source_plan_directories"]]
    if data.payload["frozen_common_baseline_directory"]:
        directories.append(data.payload["frozen_common_baseline_directory"])
    if any(root.is_relative_to(Path(p)) or Path(p).is_relative_to(root) for p in directories):
        raise ValueError("comparison output overlaps frozen inputs")
    if any(Path(s["path"]).is_relative_to(root) for s in sources):
        raise ValueError("comparison output overlaps source binding")


def _inventory(root: Path) -> dict[str, str]:
    result = {}
    for p in sorted(root.rglob("*")):
        if p.is_symlink() or not p.resolve().is_relative_to(root):
            raise ValueError("comparison artifact escape")
        if p.is_file() and p.name not in {STATE, MANIFEST, "comparison.pending.json"}:
            result[p.relative_to(root).as_posix()] = file_sha256(p)
    return result


def _state(root: Path, state: dict[str, Any], phase: str | None = None) -> None:
    if phase is not None:
        state["phase"] = phase
        state["history"].append(dict(phase=phase, timestamp_utc=_now()))
    state["content_sha256"] = native._digest(
        {k: v for k, v in state.items() if k != "content_sha256"}
    )
    pending = root / "comparison.pending.json"
    with pending.open("wb") as stream:
        stream.write(_canonical(state) + b"\n")
        stream.flush()
        os.fsync(stream.fileno())
    replace_with_retry(pending, root / STATE)


def inspect_feature_comparison(directory: str | Path) -> dict[str, Any]:
    root = Path(directory).resolve()
    state = _read(root / STATE)
    if (
        state["method"] != METHOD
        or state["directory"] != str(root)
        or state["status"] not in {"running", "completed", "completed_with_failures", "failed"}
        or state["content_sha256"]
        != native._digest({k: v for k, v in state.items() if k != "content_sha256"})
    ):
        raise ValueError("comparison state identity/checksum mismatch")
    if state["status"] != "running" and state["artifacts"] != _inventory(root):
        raise ValueError("comparison artifact inventory/hash mismatch")
    if (
        state["status"].startswith("completed")
        and file_sha256(root / MANIFEST) != state["manifest_sha256"]
    ):
        raise ValueError("comparison manifest hash mismatch")
    if state["status"] == "failed" and not state["error"]:
        raise ValueError("failed comparison must retain an error")
    return state


def _evaluate(
    data: FeatureInputs,
    models: dict[str, numerical.GroupedRidgeModel | None],
    mean: numerical.FloatArray,
    scale: numerical.FloatArray,
) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    a = data.arrays
    arms = list(models)
    eligible = a["eligible_for_model"]
    predictions = np.full((len(arms), len(data.rows), 6), np.nan)
    mean_predictions = np.full((len(data.rows), 6), np.nan)
    mean_predictions[eligible] = mean
    metrics: dict[str, Any] = {}
    records = []
    for mi, arm in enumerate(arms):
        kind, mode = arm.split("__")
        model = models[arm]
        metrics[arm] = {}
        errors: dict[str, Any] = {}
        # Validation uses the identical batch shape/order as alpha selection.
        for split in SPLITS:
            mask = eligible & (a["frozen_split"] == split)
            errors[split] = None
            if model is not None:
                try:
                    predictions[mi, mask] = model.predict(
                        a[kind + "_rate_counts_s"][mask],
                        a["exposure_s"][mask],
                        a["metadata_SI"][mask],
                    )
                except Exception as e:
                    errors[split] = dict(type=type(e).__name__, message=str(e))
            pred = predictions[mi, mask]
            truth, groups = a["targets_SI"][mask], a["source_physical_groups"][mask]
            result = (
                metrics_module.group_metrics(truth, pred, scale, groups)
                if np.isfinite(pred).all()
                else None
            )
            profiles = {}
            for profile in data.payload["nominal_profiles"]:
                pm = mask & (a["profile_id"] == profile)
                if pm.any():
                    profiles[profile] = (
                        metrics_module.group_metrics(
                            a["targets_SI"][pm],
                            predictions[mi, pm],
                            scale,
                            a["source_physical_groups"][pm],
                        )
                        if np.isfinite(predictions[mi, pm]).all()
                        else None
                    )
            metrics[arm][split] = dict(
                ridge=result,
                train_mean=metrics_module.group_metrics(
                    truth, mean_predictions[mask], scale, groups
                ),
                by_profile=profiles,
                prediction_failure_count=int((~np.isfinite(pred).all(axis=1)).sum()),
                nonphysical_prediction_count=sum(
                    metrics_module._physical_status(v) == "predicted_nonphysical" for v in pred
                ),
                prediction_error=errors[split],
            )
        for i, row in enumerate(data.rows):
            status = (
                (
                    metrics_module._physical_status(predictions[mi, i])
                    if model is not None
                    else "model_failed"
                )
                if eligible[i]
                else "excluded_" + row["local_eligibility_reason"]
            )
            residual = np.abs(predictions[mi, i] - a["targets_SI"][i]) / scale
            records.append(
                dict(
                    row,
                    arm_id=arm,
                    input_kind=kind,
                    instrument_mode=mode,
                    upstream_status=row["status"],
                    status=status,
                    prediction_error=errors[row["frozen_split"]],
                    max_normalized_absolute_error=float(residual.max())
                    if np.isfinite(residual).all()
                    else None,
                )
            )
    arrays = {
        k: a[k].copy()
        for k in (
            "targets_SI",
            "eligible_for_model",
            "frozen_split",
            "source_physical_groups",
            "profile_id",
            "source_dataset_index",
            "source_sample_index",
        )
    }
    arrays.update(
        predictions_SI=predictions,
        train_mean_predictions_SI=mean_predictions,
        arm_id=np.asarray(arms),
    )
    return arrays, metrics, records


def _reference(
    data: FeatureInputs, arrays: dict[str, Any], scale: numerical.FloatArray
) -> dict[str, Any] | None:
    """Read frozen baseline, not its batch-roundoff-sensitive legacy validator or fitter."""
    directory = data.payload["frozen_common_baseline_directory"]
    if directory is None:
        return None
    root = Path(directory)
    earlier.inspect_common_ridge(root)
    p = _read(root / earlier.MANIFEST)
    native._check_sources(p["source_bindings"])
    _check_reference_cohort(root, data)
    result: dict[str, Any] = dict(
        directory=directory,
        manifest_sha256=file_sha256(root / earlier.MANIFEST),
        source="frozen_predictions_no_refit",
        cohort_identical=True,
        modes={},
    )
    with np.load(root / "predictions.npz", allow_pickle=False) as saved:
        for mode in p["instrument_modes"]:
            arm = "common_only__" + mode
            if arm not in arrays["arm_id"].tolist():
                continue
            index = arrays["arm_id"].tolist().index(arm)
            previous = saved["predictions_SI"][saved["mode"].tolist().index(mode)]
            mask = data.arrays["eligible_for_model"]
            delta = np.abs((arrays["predictions_SI"][index, mask] - previous[mask]) / scale)
            maximum = float(delta.max()) if np.isfinite(delta).all() else None
            chosen = p["selected_models"][mode]
            result["modes"][mode] = dict(
                selected_alpha=chosen["alpha"] if chosen is not None else None,
                max_normalized_prediction_difference=maximum,
                within_recorded_replay_tolerance=maximum is not None
                and maximum <= numerical.REPLAY_NORMALIZED_ATOL,
                original_test_metrics=p["metrics"][mode]["test"]["ridge"],
            )
    return result


def _check_reference_cohort(root: Path, data: FeatureInputs) -> None:
    with np.load(root / "combined-inputs.npz", allow_pickle=False) as old:
        for key in (
            "targets_SI",
            "eligible_for_model",
            "source_physical_groups",
            "frozen_split",
            "profile_id",
            "exposure_s",
            "metadata_SI",
            "source_dataset_index",
            "source_sample_index",
        ):
            if (
                not np.array_equal(old[key], data.arrays[key], equal_nan=True)
                if old[key].dtype.kind in "fc"
                else not np.array_equal(old[key], data.arrays[key])
            ):
                raise ValueError("frozen reference cohort/identity mismatch: " + key)
        if not np.array_equal(
            old["rate_counts_s"], data.arrays["common_only_rate_counts_s"], equal_nan=True
        ):
            raise ValueError("frozen reference observed common features mismatch")


INDEX_FIELDS = [
    "global_sample_index",
    "source_dataset_index",
    "source_sample_index",
    "profile_id",
    "case_id",
    "source_physical_group",
    "noise_mode",
    "frozen_split",
    "status",
    "comparison_eligible_for_model",
    "local_eligibility_reason",
    "cross_source_duplicate_of_global_index",
    "exposure_s",
]


def _prediction_csv(
    records: list[dict[str, Any]], arrays: dict[str, Any], names: list[str]
) -> bytes:
    rows = []
    for r in records:
        mi = arrays["arm_id"].tolist().index(r["arm_id"])
        values = arrays["predictions_SI"][mi, r["global_sample_index"]]
        rows.append(
            dict(
                r,
                prediction_error=_canonical(r["prediction_error"]).decode("utf-8"),
                **{
                    n: float(v) if np.isfinite(v) else ""
                    for n, v in zip(names, values, strict=True)
                },
            )
        )
    return earlier._csv(
        rows,
        [
            "arm_id",
            "input_kind",
            "instrument_mode",
            *INDEX_FIELDS,
            "upstream_status",
            "prediction_error",
            "max_normalized_absolute_error",
            *names,
        ],
    )


def run_feature_comparison(config_path: str | Path, directory: str | Path) -> Path:
    root, path = Path(directory).resolve(), Path(config_path).resolve()
    if root.exists():
        raise FileExistsError("refusing to overwrite comparison")
    config = _config(path)
    data, sources = _load(path, config)
    _guard(root, data, sources)
    root.mkdir(parents=True, exist_ok=False)
    state: dict[str, Any] = dict(
        method=METHOD,
        directory=str(root),
        status="running",
        history=[],
        error=None,
        duration_s=None,
        manifest_sha256=None,
        artifacts={},
    )
    started = perf_counter()
    _state(root, state, "freezing_inputs")
    try:
        settings = config.model_dump(mode="json")
        (root / INPUTS).write_bytes(
            _canonical(
                dict(
                    config_path=str(path),
                    config=settings,
                    cohort=data.payload,
                    source_bindings=sources,
                    selection_uses_test=False,
                )
            )
            + b"\n"
        )
        np.savez_compressed(root / "paired-inputs.npz", **data.arrays)
        (root / "paired-index.csv").write_bytes(earlier._csv(data.rows, INDEX_FIELDS))
        stats = numerical.training_transform(
            *data.batch("common_only", "train"), "bands_only", config.alpha_candidates[0]
        )
        models: dict[str, numerical.GroupedRidgeModel | None] = {}
        selected: dict[str, Any] = {}
        histories = {}
        _state(root, state, "training_and_validation_selection")
        for kind in INPUT_KINDS:
            train, validation = data.batch(kind, "train"), data.batch(kind, "validation")
            for mode in config.instrument_modes:
                arm = kind + "__" + mode
                model, history = numerical.select_grouped_ridge(
                    train, validation, mode, config.alpha_candidates
                )
                models[arm], histories[arm], selected[arm] = model, history, None
                if model is not None:
                    name = f"model.{arm}.npz"
                    np.savez_compressed(root / name, **model.arrays())
                    selected[arm] = dict(
                        path=name,
                        sha256=file_sha256(root / name),
                        alpha=model.alpha,
                        feature_count=model.coefficients.shape[0],
                        normal_equation_relative_residual=numerical.stationarity_residual(
                            model, train
                        ),
                    )
        (root / SELECTION).write_bytes(
            _canonical(
                dict(
                    input_manifest_sha256=file_sha256(root / INPUTS),
                    selected_models=selected,
                    validation_candidates=histories,
                    test_evaluated_at_freeze=False,
                    selection_uses_test=False,
                    refit_train_plus_validation=False,
                )
            )
            + b"\n"
        )
        _state(root, state, "models_frozen_then_test_evaluation")
        arrays, metrics, records = _evaluate(
            data, models, stats.target_mean_SI, stats.target_scale_SI
        )
        np.savez_compressed(root / "predictions.npz", **arrays)
        (root / "predictions.csv").write_bytes(
            _prediction_csv(records, arrays, data.payload["target_names"])
        )
        payload = dict(
            schema_version="1.0.0",
            method=METHOD,
            run_id=config.run_id,
            config_path=str(path),
            config=settings,
            cohort=data.payload,
            source_bindings=sources,
            input_manifest_sha256=file_sha256(root / INPUTS),
            selection_manifest_sha256=file_sha256(root / SELECTION),
            arm_ids=list(models),
            selected_models=selected,
            validation_candidates=histories,
            metrics=metrics,
            sample_records=records,
            frozen_common_reference=_reference(data, arrays, stats.target_scale_SI),
            scaling_fit_split="train",
            selection_uses_test=False,
            refit_train_plus_validation=False,
            prediction_batch_policy="separate_frozen_split_batches",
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
            covariance_usage=(
                "full conditional and cross blocks retained; "
                "not likelihood weighting or parameter intervals"
            ),
            normal_equation_relative_tolerance=numerical.NORMAL_EQUATION_RTOL,
            prediction_replay_normalized_atol=numerical.REPLAY_NORMALIZED_ATOL,
            software=dict(python=platform.python_version(), numpy=np.__version__),
        )
        _plot(root, data, arrays, metrics)
        for lang in ("zh", "en"):
            (root / f"comparison.{lang}.md").write_text(
                presentation.comparison_markdown(payload, lang), encoding="utf-8"
            )
        native._check_sources(sources)
        payload["output_hashes"] = _inventory(root)
        (root / MANIFEST).write_bytes(_canonical(payload) + b"\n")
        failures = (
            payload["failed_candidate_count"]
            or any(m is None for m in models.values())
            or any(r["status"].startswith("prediction_failed") for r in records)
        )
        state.update(
            status="completed_with_failures" if failures else "completed",
            manifest_sha256=file_sha256(root / MANIFEST),
        )
        _state(root, state, "finished")
    except BaseException as e:
        state.update(status="failed", error=dict(type=type(e).__name__, message=str(e)))
        raise
    finally:
        state.update(duration_s=perf_counter() - started, artifacts=_inventory(root))
        _state(root, state)
    return root


def validate_feature_comparison(directory: str | Path) -> None:
    """Replay input, train-only transforms, stationarity, split predictions; never fit."""
    root = Path(directory).resolve()
    if not inspect_feature_comparison(root)["status"].startswith("completed"):
        raise ValueError("completed comparison required")
    p, inp, freeze = (_read(root / f) for f in (MANIFEST, INPUTS, SELECTION))
    native._check_sources(p["source_bindings"])
    config = _config(Path(p["config_path"]))
    if (
        p["output_hashes"] != _inventory(root)
        or config.model_dump(mode="json") != p["config"]
        or inp["config"] != p["config"]
        or freeze["selected_models"] != p["selected_models"]
        or freeze["validation_candidates"] != p["validation_candidates"]
        or p["input_manifest_sha256"] != file_sha256(root / INPUTS)
        or p["selection_manifest_sha256"] != file_sha256(root / SELECTION)
        or freeze["input_manifest_sha256"] != p["input_manifest_sha256"]
        or p["scaling_fit_split"] != "train"
        or p["selection_uses_test"]
        or p["refit_train_plus_validation"]
        or freeze["test_evaluated_at_freeze"]
        or freeze["selection_uses_test"]
        or freeze["refit_train_plus_validation"]
        or inp["selection_uses_test"]
        or p["prediction_batch_policy"] != "separate_frozen_split_batches"
    ):
        raise ValueError("comparison freeze/configuration contract mismatch")
    data, sources = _load(Path(p["config_path"]), config)
    if (
        data.payload != p["cohort"]
        or inp["cohort"] != p["cohort"]
        or sources != p["source_bindings"]
        or inp["source_bindings"] != sources
    ):
        raise ValueError("comparison frozen paired inputs mismatch")
    earlier._equal_arrays(root / "paired-inputs.npz", data.arrays)
    if (root / "paired-index.csv").read_bytes() != earlier._csv(data.rows, INDEX_FIELDS):
        raise ValueError("paired index replay mismatch")
    expected_arms = [k + "__" + m for k in INPUT_KINDS for m in config.instrument_modes]
    if p["arm_ids"] != expected_arms or set(p["selected_models"]) != set(expected_arms):
        raise ValueError("input ablation arm inventory mismatch")
    models: dict[str, numerical.GroupedRidgeModel | None] = {}
    for kind in INPUT_KINDS:
        for mode in config.instrument_modes:
            arm = kind + "__" + mode
            chosen, history = p["selected_models"][arm], p["validation_candidates"][arm]
            if [h["alpha"] for h in history] != list(config.alpha_candidates) or any(
                h["status"] not in {"fitted", "fit_failed"}
                or (h["status"] == "fit_failed" and not h["error"])
                for h in history
            ):
                raise ValueError("candidate status/alpha inventory mismatch")
            success = [h for h in history if h["status"] == "fitted"]
            if chosen is None:
                if success:
                    raise ValueError("successful candidates silently unselected")
                models[arm] = None
                continue
            if (
                not success
                or min(success, key=lambda h: h["validation_score"])["alpha"] != chosen["alpha"]
            ):
                raise ValueError("validation-only selection mismatch")
            if (
                chosen["path"] != f"model.{arm}.npz"
                or file_sha256(root / chosen["path"]) != chosen["sha256"]
            ):
                raise ValueError("selected model identity/hash mismatch")
            with np.load(root / chosen["path"], allow_pickle=False) as saved:
                model = numerical.GroupedRidgeModel.from_arrays({k: saved[k] for k in saved.files})
            train = data.batch(kind, "train")
            transform = numerical.training_transform(*train, mode, chosen["alpha"])
            for key, value in transform.arrays().items():
                if key != "coefficients" and not np.array_equal(model.arrays()[key], value):
                    raise ValueError("train-only transform replay mismatch: " + key)
            residual = numerical.stationarity_residual(model, train)
            if (
                residual > numerical.NORMAL_EQUATION_RTOL
                or residual != chosen["normal_equation_relative_residual"]
                or model.coefficients.shape[0] != chosen["feature_count"]
            ):
                raise ValueError("selected model stationarity/shape mismatch")
            models[arm] = model
    stats = numerical.training_transform(
        *data.batch("common_only", "train"), "bands_only", config.alpha_candidates[0]
    )
    arrays, metrics, records = _evaluate(data, models, stats.target_mean_SI, stats.target_scale_SI)
    earlier._equal_arrays(root / "predictions.npz", arrays, stats.target_scale_SI)
    if metrics != p["metrics"] or records != p["sample_records"]:
        raise ValueError("split metrics/status replay mismatch")
    for arm in expected_arms:
        chosen = p["selected_models"][arm]
        if chosen is not None:
            winner = next(
                h for h in p["validation_candidates"][arm] if h["alpha"] == chosen["alpha"]
            )
            if winner["validation_metrics"] != metrics[arm]["validation"]["ridge"]:
                raise ValueError("same-batch validation selection metrics mismatch")
    if p["frozen_common_reference"] != _reference(data, arrays, stats.target_scale_SI):
        raise ValueError("frozen reference replay mismatch")
    if (root / "predictions.csv").read_bytes() != _prediction_csv(
        records, arrays, data.payload["target_names"]
    ):
        raise ValueError("prediction CSV replay mismatch")
    for lang in ("zh", "en"):
        if (root / f"comparison.{lang}.md").read_text("utf-8") != presentation.comparison_markdown(
            p, lang
        ):
            raise ValueError("bilingual comparison report replay mismatch")

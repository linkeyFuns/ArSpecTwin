"""Frozen six-arm training on saved incremental intake; no feature/physics reruns."""

from __future__ import annotations

import argparse
import json
import platform
from pathlib import Path
from time import perf_counter
from typing import Any

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.atomic import file_sha256
from arspectwin.datasets import m1_instrument as native
from arspectwin.identifiability import m1_analysis_pipeline as files
from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.learn import m1_common_ridge as numerical
from arspectwin.learn import m1_common_ridge_run as earlier
from arspectwin.learn import m1_feature_comparison as paired
from arspectwin.learn import m1_feature_comparison_report as previous_report
from arspectwin.learn import m1_feature_inputs as inputs_module
from arspectwin.learn import m1_intake_ridge_report as report
from arspectwin.learn import m1_ridge as metric
from arspectwin.learn.m1_feature_inputs import INPUT_KINDS, SPLITS, FeatureInputs
from arspectwin.simulate.m1_simulation_job import _now
from workflows import run_learning_intake as intake

METHOD = "frozen_incremental_intake_six_arm_grouped_ridge"
PLAN = "intake-ridge.plan.json"
CLAIM = "intake-ridge.runner.claim.json"
STATE, MANIFEST, INPUTS, SELECTION = paired.STATE, paired.MANIFEST, paired.INPUTS, paired.SELECTION


class IntakeRidgeConfig(paired.FeatureComparisonConfig):
    expected_sample_count: int = Field(gt=0, strict=True)
    expected_physical_group_count: int = Field(gt=0, strict=True)
    expected_eligible_split_counts: dict[str, int]
    expected_feature_counts: dict[str, int]

    @model_validator(mode="after")
    def intake_contract(self) -> IntakeRidgeConfig:
        if self.frozen_common_baseline_directory is not None:
            raise ValueError("different historical cohort is not an identical-cohort reference")
        if self.instrument_modes != ("bands_only", "instrument_aware"):
            raise ValueError("six-arm protocol requires both ordered metadata modes")
        for values, keys in (
            (self.expected_eligible_split_counts, SPLITS),
            (self.expected_feature_counts, INPUT_KINDS),
        ):
            if set(values) != set(keys) or any(v <= 0 for v in values.values()):
                raise ValueError("complete positive expected inventory required")
        return self


def config(path: Path) -> IntakeRidgeConfig:
    return IntakeRidgeConfig.model_validate(yaml.safe_load(path.read_bytes()))


def _load(path: Path, settings: IntakeRidgeConfig) -> tuple[FeatureInputs, list[dict[str, Any]]]:
    source = files._resolve(path.parent / settings.dataset_directory)
    data = intake.load_learning_inputs(source)
    for key in ("sample_count", "physical_group_count", "eligible_split_counts", "feature_counts"):
        if data.payload[key] != getattr(settings, "expected_" + key):
            raise ValueError("declared intake inventory mismatch: " + key)
    if any(
        "expected" in k or "fractional" in k or "estimated_parameters" in k for k in data.arrays
    ):
        raise ValueError("diagnostic arrays forbidden in learner interface")
    parent = files._read(source / intake.MANIFEST)
    project = Path(__file__).resolve().parents[1]
    paths = [
        path,
        Path(__file__),
        Path(intake.__file__),
        Path(numerical.__file__),
        Path(paired.__file__),
        Path(earlier.__file__),
        Path(inputs_module.__file__),
        Path(metric.__file__),
        Path(report.__file__),
        Path(previous_report.__file__),
        project / "tests/test_m1_intake_ridge.py",
        *intake._tree(source),
    ]
    sources = files._bindings([*parent["source_bindings"], *(intake.pin(p) for p in paths)])
    # FeatureInputs is frozen; payload records remain unchanged and are copied into the plan.
    return data, sources


def freeze(config_path: str | Path, directory: str | Path) -> Path:
    path = files._resolve(Path(config_path).absolute())
    root = files._resolve(Path(directory).absolute())
    if root.exists():
        raise FileExistsError("refusing to overwrite frozen intake training")
    settings = config(path)
    data, sources = _load(path, settings)
    source = files._resolve(path.parent / settings.dataset_directory)
    project = Path(__file__).resolve().parents[1]
    protected = [source, *(project / p for p in ("src", "tests", "workflows", "configs", "data"))]
    if any(root.is_relative_to(p) or p.is_relative_to(root) for p in protected) or any(
        Path(s["path"]).is_relative_to(root) for s in sources
    ):
        raise ValueError("training destination overlaps frozen inputs")
    plan = dict(
        method=METHOD,
        directory=str(root),
        config_path=str(path),
        config=settings.model_dump(mode="json"),
        cohort=data.payload,
        source_bindings=sources,
        source_intake_directory=str(source),
        source_intake_manifest_sha256=file_sha256(source / intake.MANIFEST),
        arm_ids=[k + "__" + m for k in INPUT_KINDS for m in settings.instrument_modes],
        selection_uses_test=False,
        scaling_fit_split="train",
        refit_train_plus_validation=False,
        no_auto_resume=True,
    )
    plan["content_sha256"] = native._digest(plan)
    root.mkdir(parents=True, exist_ok=False)
    intake.write(root / PLAN, plan)
    return root


def _plan(root: Path) -> dict[str, Any]:
    p = files._read(root / PLAN)
    if (
        p["method"] != METHOD
        or p["directory"] != str(root)
        or p["content_sha256"]
        != (native._digest({k: v for k, v in p.items() if k != "content_sha256"}))
    ):
        raise ValueError("frozen training plan identity/hash mismatch")
    check_sources(p["source_bindings"])
    if config(Path(p["config_path"])).model_dump(mode="json") != p["config"]:
        raise ValueError("frozen configuration mismatch")
    return p


def inspect(directory: str | Path) -> dict[str, Any]:
    root = files._resolve(Path(directory).absolute())
    p = files._read(root / STATE)
    if (
        p["method"] != METHOD
        or p["directory"] != str(root)
        or p["content_sha256"]
        != (native._digest({k: v for k, v in p.items() if k != "content_sha256"}))
    ):
        raise ValueError("training state identity/hash mismatch")
    if p["status"] not in {"running", "failed", "completed", "completed_with_failures"}:
        raise ValueError("unsupported training status")
    if p["status"] != "running" and p["artifacts"] != paired._inventory(root):
        raise ValueError("training artifact inventory/hash mismatch")
    if p["status"].startswith("completed") and p["manifest_sha256"] != file_sha256(root / MANIFEST):
        raise ValueError("training manifest hash mismatch")
    if p["status"] == "failed" and not p["error"]:
        raise ValueError("failed training must preserve error")
    return p


def _group_rows(
    data: FeatureInputs, arrays: dict[str, Any], scale: numerical.FloatArray
) -> list[dict[str, Any]]:
    rows = []
    a = data.arrays
    for index, arm in enumerate(arrays["arm_id"].tolist()):
        for split in SPLITS:
            selected = a["eligible_for_model"] & (a["frozen_split"] == split)
            for group in np.unique(a["source_physical_groups"][selected]):
                mask = selected & (a["source_physical_groups"] == group)
                pred = arrays["predictions_SI"][index, mask]
                result = (
                    metric.group_metrics(
                        a["targets_SI"][mask], pred, scale, a["source_physical_groups"][mask]
                    )
                    if (np.isfinite(pred).all())
                    else None
                )
                for t, name in enumerate(data.payload["target_names"]):
                    rows.append(
                        dict(
                            arm_id=arm,
                            frozen_split=split,
                            source_physical_group=str(group),
                            sample_count=int(mask.sum()),
                            target_name=name,
                            target_unit=data.payload["target_units"][t],
                            status="evaluated_unclipped" if result else "prediction_failed",
                            mae_SI=result["mae_SI"][t] if result else None,
                            rmse_SI=result["rmse_SI"][t] if result else None,
                            normalized_rmse=result["normalized_rmse"][t] if result else None,
                        )
                    )
    return rows


def train(directory: str | Path) -> dict[str, Any]:
    root = files._resolve(Path(directory).absolute())
    plan = _plan(root)
    with (root / CLAIM).open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(dict(claimed_at_utc=_now(), no_auto_resume=True)))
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
    start = perf_counter()
    paired._state(root, state, "loading_frozen_intake")
    try:
        settings = config(Path(plan["config_path"]))
        data, sources = _load(Path(plan["config_path"]), settings)
        if sources != plan["source_bindings"] or data.payload != plan["cohort"]:
            raise ValueError("saved intake changed after freeze")
        intake.write(
            root / INPUTS,
            dict(
                plan_sha256=file_sha256(root / PLAN),
                cohort=data.payload,
                config=plan["config"],
                source_bindings=sources,
                selection_uses_test=False,
            ),
        )
        np.savez_compressed(root / "paired-inputs.npz", **data.arrays)
        (root / "paired-index.csv").write_bytes(earlier._csv(data.rows, paired.INDEX_FIELDS))
        stats = numerical.training_transform(
            *data.batch("common_only", "train"), "bands_only", settings.alpha_candidates[0]
        )
        models: dict[str, numerical.GroupedRidgeModel | None] = {}
        selected: dict[str, Any] = {}
        histories = {}
        paired._state(root, state, "training_and_validation_selection")
        for kind in INPUT_KINDS:
            training, validation = data.batch(kind, "train"), data.batch(kind, "validation")
            for mode in settings.instrument_modes:
                arm = kind + "__" + mode
                model, history = numerical.select_grouped_ridge(
                    training, validation, mode, settings.alpha_candidates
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
                            model, training
                        ),
                    )
        intake.write(
            root / SELECTION,
            dict(
                input_manifest_sha256=file_sha256(root / INPUTS),
                selected_models=selected,
                validation_candidates=histories,
                test_evaluated_at_freeze=False,
                selection_uses_test=False,
                refit_train_plus_validation=False,
            ),
        )
        paired._state(root, state, "models_frozen_then_test_evaluation")
        arrays, metrics, records = paired._evaluate(
            data, models, stats.target_mean_SI, stats.target_scale_SI
        )
        np.savez_compressed(root / "predictions.npz", **arrays)
        (root / "predictions.csv").write_bytes(
            paired._prediction_csv(records, arrays, data.payload["target_names"])
        )
        grouped = _group_rows(data, arrays, stats.target_scale_SI)
        intake.write(root / "group-target-errors.json", dict(records=grouped))
        (root / "group-target-errors.csv").write_bytes(
            earlier._csv(grouped, list(grouped[0]))
        )
        payload = dict(
            schema_version="1.0.0",
            method=METHOD,
            run_id=settings.run_id,
            config=plan["config"],
            cohort=data.payload,
            source_bindings=sources,
            plan_sha256=file_sha256(root / PLAN),
            input_manifest_sha256=file_sha256(root / INPUTS),
            selection_manifest_sha256=file_sha256(root / SELECTION),
            arm_ids=list(models),
            selected_models=selected,
            validation_candidates=histories,
            metrics=metrics,
            sample_records=records,
            grouped_target_record_count=len(grouped),
            scaling_fit_split="train",
            selection_uses_test=False,
            refit_train_plus_validation=False,
            prediction_batch_policy="separate_frozen_split_batches",
            model_training_performed=True,
            evaluation_ready=False,
            new_cpu_propagation_count=0,
            new_noise_draw_count=0,
            new_feature_reprojection_count=0,
            optimizer_recovery_count=0,
            training_fit_attempt_count=sum(len(h) for h in histories.values()),
            failed_candidate_count=sum(
                r["status"] == "fit_failed" for h in histories.values() for r in h
            ),
            nonphysical_prediction_count=sum(
                r["status"] == "predicted_nonphysical" for r in records
            ),
            normal_equation_relative_tolerance=numerical.NORMAL_EQUATION_RTOL,
            prediction_replay_normalized_atol=numerical.REPLAY_NORMALIZED_ATOL,
            covariance_usage="retained; not likelihood weighting or posterior intervals",
            historical_models_refitted=False,
            test_role="existing_simulation_development",
            software=dict(python=platform.python_version(), numpy=np.__version__),
        )
        paired._state(root, state, "reporting_saved_predictions")
        report.plot(root, data, arrays, metrics)
        for lang in ("zh", "en"):
            (root / f"comparison.{lang}.md").write_text(
                report.markdown(payload, lang), encoding="utf-8"
            )
        check_sources(sources)
        payload["output_hashes"] = paired._inventory(root)
        intake.write(root / MANIFEST, payload)
        failed = (
            payload["failed_candidate_count"]
            or any(m is None for m in models.values())
            or any(r["status"].startswith("prediction_failed") for r in records)
        )
        state.update(
            status="completed_with_failures" if failed else "completed",
            manifest_sha256=file_sha256(root / MANIFEST),
        )
        paired._state(root, state, "finished")
    except BaseException as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
        raise
    finally:
        state.update(duration_s=perf_counter() - start, artifacts=paired._inventory(root))
        paired._state(root, state)
    return state


def verify(directory: str | Path) -> None:
    """One saved model replay: train statistics, stationarity, split predictions; no fit."""
    root = files._resolve(Path(directory).absolute())
    if not inspect(root)["status"].startswith("completed"):
        raise ValueError("completed intake training required")
    plan = _plan(root)
    p, inp, chosen = (files._read(root / name) for name in (MANIFEST, INPUTS, SELECTION))
    settings = config(Path(plan["config_path"]))
    data, sources = _load(Path(plan["config_path"]), settings)
    if (
        p["method"] != METHOD
        or p["config"] != plan["config"]
        or inp["config"] != plan["config"]
        or p["cohort"] != data.payload
        or inp["cohort"] != data.payload
        or sources != plan["source_bindings"]
        or sources != p["source_bindings"]
        or sources != inp["source_bindings"]
        or p["output_hashes"] != paired._inventory(root)
        or p["plan_sha256"] != file_sha256(root / PLAN)
        or inp["plan_sha256"] != p["plan_sha256"]
        or p["input_manifest_sha256"] != file_sha256(root / INPUTS)
        or p["selection_manifest_sha256"] != file_sha256(root / SELECTION)
        or chosen["input_manifest_sha256"] != p["input_manifest_sha256"]
        or chosen["selected_models"] != p["selected_models"]
        or chosen["validation_candidates"] != p["validation_candidates"]
        or any(
            r["selection_uses_test"] or r["refit_train_plus_validation"] for r in (plan, p, chosen)
        )
        or chosen["test_evaluated_at_freeze"]
        or inp["selection_uses_test"]
        or p["scaling_fit_split"] != "train"
        or p["arm_ids"] != plan["arm_ids"]
        or p["prediction_batch_policy"] != "separate_frozen_split_batches"
    ):
        raise ValueError("saved freeze/source/selection contract mismatch")
    earlier._equal_arrays(root / "paired-inputs.npz", data.arrays)
    models: dict[str, numerical.GroupedRidgeModel | None] = {}
    for kind in INPUT_KINDS:
        for mode in settings.instrument_modes:
            arm = kind + "__" + mode
            selected, history = p["selected_models"][arm], p["validation_candidates"][arm]
            if [h["alpha"] for h in history] != list(settings.alpha_candidates) or any(
                h["status"] not in {"fitted", "fit_failed"}
                or h["status"] == "fit_failed"
                and not h["error"]
                for h in history
            ):
                raise ValueError("candidate inventory/status mismatch")
            success = [h for h in history if h["status"] == "fitted"]
            if selected is None:
                if success:
                    raise ValueError("successful candidates silently unselected")
                models[arm] = None
                continue
            if (
                not success
                or min(success, key=lambda h: h["validation_score"])["alpha"] != selected["alpha"]
            ):
                raise ValueError("validation-only alpha selection mismatch")
            if selected["path"] != f"model.{arm}.npz" or selected["sha256"] != file_sha256(
                root / selected["path"]
            ):
                raise ValueError("selected model identity/hash mismatch")
            with np.load(root / selected["path"], allow_pickle=False) as saved_model:
                model = numerical.GroupedRidgeModel.from_arrays(
                    {k: saved_model[k] for k in saved_model.files}
                )
            batch = data.batch(kind, "train")
            transform = numerical.training_transform(*batch, mode, selected["alpha"])
            for key, value in transform.arrays().items():
                if key != "coefficients" and not np.array_equal(model.arrays()[key], value):
                    raise ValueError("train-only transform mismatch: " + key)
            residual = numerical.stationarity_residual(model, batch)
            if (
                residual > numerical.NORMAL_EQUATION_RTOL
                or not np.isclose(
                    residual, selected["normal_equation_relative_residual"], rtol=1e-12, atol=1e-14
                )
                or model.coefficients.shape[0] != selected["feature_count"]
            ):
                raise ValueError("saved normal equation/shape mismatch")
            models[arm] = model
    stats = numerical.training_transform(
        *data.batch("common_only", "train"), "bands_only", settings.alpha_candidates[0]
    )
    arrays, metrics, records = paired._evaluate(
        data, models, stats.target_mean_SI, stats.target_scale_SI
    )
    earlier._equal_arrays(root / "predictions.npz", arrays, stats.target_scale_SI)
    if metrics != p["metrics"] or records != p["sample_records"]:
        raise ValueError("saved prediction metrics/status mismatch")
    for arm, selected in p["selected_models"].items():
        if selected is not None:
            winner = next(
                h for h in p["validation_candidates"][arm] if h["alpha"] == selected["alpha"]
            )
            if winner["validation_metrics"] != metrics[arm]["validation"]["ridge"]:
                raise ValueError("validation selection metrics mismatch")
    grouped = _group_rows(data, arrays, stats.target_scale_SI)
    if (
        files._read(root / "group-target-errors.json")["records"] != grouped
        or len(grouped) != p["grouped_target_record_count"]
    ):
        raise ValueError("group target error replay mismatch")
    for name, expected in (
        ("group-target-errors.csv", earlier._csv(grouped, list(grouped[0]))),
        ("paired-index.csv", earlier._csv(data.rows, paired.INDEX_FIELDS)),
        ("predictions.csv", paired._prediction_csv(records, arrays, data.payload["target_names"])),
    ):
        if (root / name).read_bytes() != expected:
            raise ValueError("saved CSV replay mismatch: " + name)
    for lang in ("zh", "en"):
        if (root / f"comparison.{lang}.md").read_text("utf-8") != report.markdown(p, lang):
            raise ValueError("bilingual report replay mismatch")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "train", "verify", "status"))
    parser.add_argument("input")
    parser.add_argument("directory", nargs="?")
    args = parser.parse_args()
    if args.command == "prepare":
        if args.directory is None:
            parser.error("prepare requires config and new output directory")
        print(freeze(args.input, args.directory))
    elif args.command == "train":
        print(json.dumps(train(args.input), ensure_ascii=False, indent=2))
    elif args.command == "verify":
        verify(args.input)
        print(
            "saved train-only statistics, stationarity and split prediction replay passed; no fit"
        )
    else:
        print(json.dumps(inspect(args.input), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

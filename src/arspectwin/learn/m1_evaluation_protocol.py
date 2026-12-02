"""Freeze identities and evaluation rules before generating new M1 observations."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from itertools import combinations
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field, model_validator
from scipy.constants import Boltzmann, elementary_charge

from arspectwin.atomic import file_sha256
from arspectwin.datasets.m1_learning import TARGET_NAMES, TARGET_UNITS, load_m1_learning_dataset
from arspectwin.learn import saved_prediction
from arspectwin.learn.m1_ridge import group_metrics
from arspectwin.learn.saved_prediction import ModelReference, load_saved_predictor
from arspectwin.schemas import StrictModel
from arspectwin.simulate import m1_joint_design, m1_operating_sweep
from arspectwin.simulate.m1_joint_design import (
    M1JointDesignConfig,
    make_joint_operating_config,
    sample_m1_joint_design,
)

OVERLAP_ATOL = 1e-12
TIE_ATOL = 1e-12
METRIC_POLICY = "equal_physical_group_weight_common_finite_rows_frozen_training_scale"


class FrozenEvaluationConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    run_id: str = Field(min_length=1)
    design_config: Path
    reference_dataset_directory: Path
    models: tuple[ModelReference, ...] = Field(min_length=2)

    @model_validator(mode="after")
    def fixed_models(self) -> FrozenEvaluationConfig:
        if len({r.model_id for r in self.models}) != len(self.models):
            raise ValueError("model IDs must be unique")
        if any(r.kind == "branch_ablation" and r.arm is None for r in self.models):
            raise ValueError("evaluation requires an explicit frozen branching arm")
        return self


def source_record(role: str, path: Path) -> dict[str, str]:
    return dict(role=role, path=str(path.resolve()), sha256=file_sha256(path))


def read_json(path: Path) -> dict[str, Any]:
    result: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return result


def physical_to_SI(values: Any) -> Any:
    result = np.asarray(values, dtype=float).copy()
    result[..., 0] *= elementary_charge / Boltzmann
    return result


def overlapping_rows(new: Any, previous: Any, scale: Any) -> Any:
    """Detect source-vector aliases regardless of exposure, noise or legacy split."""
    new, previous, scale = (np.asarray(v, dtype=float) for v in (new, previous, scale))
    if (
        new.ndim != 2
        or previous.ndim != 2
        or new.shape[1] != 6
        or previous.shape[1] != 6
        or scale.shape != (6,)
        or np.any(scale <= 0)
        or not all(np.isfinite(v).all() for v in (new, previous, scale))
    ):
        raise ValueError("overlap requires finite six-component vectors and positive scales")
    if not len(previous):
        return np.zeros(len(new), bool)
    distance = np.max(np.abs(new[:, None, :] - previous[None, :, :]) / scale, axis=2)
    return np.any(distance <= OVERLAP_ATOL, axis=1)


def evaluate_common_rows(
    truth: Any, predictions: Any, groups: Any, requested: Any, scale: Any, names: list[str]
) -> dict[str, Any]:
    """Use a frozen denominator; keep missing prediction counts visible and unpenalized."""
    truth, predictions, groups, requested, scale = (
        np.asarray(v) for v in (truth, predictions, groups, requested, scale)
    )
    n, m = len(truth), len(names)
    if (
        truth.shape != (n, 6)
        or predictions.shape != (n, m, 6)
        or groups.shape != (n,)
        or requested.shape != (n,)
        or requested.dtype != np.bool_
        or scale.shape != (6,)
        or len(set(names)) != m
        or np.any(scale <= 0)
        or not np.isfinite(scale).all()
    ):
        raise ValueError("evaluation metric contract mismatch")
    valid_truth = np.isfinite(truth).all(axis=1) & requested
    finite = np.isfinite(predictions).all(axis=2) & valid_truth[:, None]
    common = finite.all(axis=1)
    indices = np.flatnonzero(common)
    result: dict[str, Any] = dict(
        status="evaluated" if indices.size else "no_common_evaluable_rows",
        requested_row_count=int(requested.sum()),
        finite_truth_requested_row_count=int(valid_truth.sum()),
        finite_prediction_row_counts={
            name: int(finite[:, j].sum()) for j, name in enumerate(names)
        },
        common_row_count=int(indices.size),
        common_row_indices=indices.tolist(),
        common_group_count=int(np.unique(groups[common]).size),
        metrics={},
        ranking=[],
        leave_one_group_out=[],
        pair_stability=[],
    )
    if not indices.size:
        return result

    def metrics(mask: Any) -> dict[str, Any]:
        return {
            name: group_metrics(truth[mask], predictions[mask, j], scale, groups[mask])
            for j, name in enumerate(names)
        }

    def ranking(values: dict[str, Any]) -> list[str]:
        return sorted(names, key=lambda name: (values[name]["score"], name))

    result["metrics"] = metrics(common)
    result["ranking"] = ranking(result["metrics"])
    for group in np.unique(groups[common]):
        remaining = common & (groups != group)
        if not remaining.any():
            continue
        values = metrics(remaining)
        result["leave_one_group_out"].append(
            dict(
                omitted_group=str(group),
                common_row_count=int(remaining.sum()),
                scores={name: values[name]["score"] for name in names},
                ranking=ranking(values),
            )
        )
    for first, second in combinations(names, 2):
        margin = result["metrics"][first]["score"] - result["metrics"][second]["score"]
        margins = [r["scores"][first] - r["scores"][second] for r in result["leave_one_group_out"]]
        stable = (
            bool(margins)
            and abs(margin) > TIE_ATOL
            and all(abs(v) > TIE_ATOL and np.sign(v) == np.sign(margin) for v in margins)
        )
        result["pair_stability"].append(
            dict(
                first=first,
                second=second,
                full_score_difference_first_minus_second=margin,
                delete_group_differences=margins,
                status="direction_stable_for_single_group_deletions"
                if stable
                else "unstable_or_tied",
            )
        )
    return result


def protocol_context(config_path: Path) -> dict[str, Any]:
    config_path = config_path.resolve()
    config = FrozenEvaluationConfig.model_validate(
        yaml.safe_load(config_path.read_text(encoding="utf-8"))
    )
    design_path = (config_path.parent / config.design_config).resolve()
    design = M1JointDesignConfig.model_validate(
        yaml.safe_load(design_path.read_text(encoding="utf-8"))
    )
    dataset_root = (config_path.parent / config.reference_dataset_directory).resolve()
    dataset = load_m1_learning_dataset(dataset_root)
    upstream = {r["role"]: r for r in dataset.payload["source_records"]}
    old_joint = read_json(Path(upstream["joint_observation_manifest"]["path"]))
    old_design = old_joint["joint_design"]["config"]
    if design.model_dump(mode="json")["parameter_ranges"] != old_design["parameter_ranges"]:
        raise ValueError("independent study requires the same declared simulation domain")
    if (
        design.design_seed == old_design["design_seed"]
        or design.noise_seed == old_design["noise_seed"]
    ):
        raise ValueError("independent study requires new design and noise seeds")
    if design.noisy_replicates < 1:
        raise ValueError("at least one noisy replicate required")
    demo_path = (
        design_path.parent / design.source_demo_directory / "m1-simulation-demo.manifest.json"
    ).resolve()
    demo = read_json(demo_path)
    base = next(r for r in demo["case_records"] if r["case_id"] == design.source_case_id)
    instrument_path = Path(
        next(r["path"] for r in demo["source_records"] if r["role"] == "instrument_config")
    )
    if file_sha256(instrument_path) != upstream["instrument_config"]["sha256"]:
        raise ValueError("independent study instrument differs from frozen model source")
    instrument = yaml.safe_load(instrument_path.read_text(encoding="utf-8"))
    operating, _ = make_joint_operating_config(
        design, sample_m1_joint_design(design), base["truth_physical"], instrument["exposure_s"]
    )
    physical = np.array(
        [m1_operating_sweep._physical(base["truth_physical"], s) for s in operating.scenarios]
    )
    truth = physical_to_SI(physical)
    scale = dataset.view("train").targets_SI.std(axis=0)
    previous = physical_to_SI(dataset.arrays["source_truth_physical"])
    if overlapping_rows(truth[1:], previous, scale).any():
        raise ValueError("independent design overlaps a previously viewed physical group")
    for i in range(1, len(truth)):
        if overlapping_rows(truth[i : i + 1], truth[1:i], scale).any():
            raise ValueError("independent design contains duplicate physical groups")
    models = [
        load_saved_predictor(
            r.model_copy(update={"directory": (config_path.parent / r.directory).resolve()})
        )
        for r in config.models
    ]
    reference_hash = file_sha256(dataset_root / "m1-learning-dataset.manifest.json")
    for model in models:
        payload = read_json(Path(model.source_records[0]["path"]))
        roles = {r["role"]: r for r in payload["source_records"]}
        if model.reference.kind == "branch_ablation":
            roles = {
                r["role"]: r
                for r in read_json(Path(roles["summary_manifest"]["path"]))["source_records"]
            }
        if roles["dataset_manifest"]["sha256"] != reference_hash:
            raise ValueError("models do not share the declared reference training dataset")
    sources = [
        source_record("config", config_path),
        source_record("protocol_algorithm", Path(__file__)),
        source_record("inference_algorithm", Path(saved_prediction.__file__)),
        source_record("joint_algorithm", Path(m1_joint_design.__file__)),
        source_record("operating_algorithm", Path(m1_operating_sweep.__file__)),
        source_record("design_config", design_path),
        source_record("source_demo_manifest", demo_path),
        source_record(
            "reference_dataset_manifest", dataset_root / "m1-learning-dataset.manifest.json"
        ),
        source_record("reference_dataset_arrays", dataset_root / "m1-learning-dataset.npz"),
    ]
    for model in models:
        sources.extend(model.source_records)
    plan = dict(
        schema_version="1.0.0",
        run_id=config.run_id,
        config=config.model_dump(mode="json"),
        metric_policy=METRIC_POLICY,
        evaluation_policy="all_novel_joint_cases_no_training_or_selection",
        exclusion_policy="all_ideal_rows_and_all_fixed_reference_replicates_retained_but_excluded",
        failure_policy="retain_all_slots_report_model_coverage_rank_common_finite_rows_only",
        nonphysical_policy="finite_nonphysical_estimates_included_in_error_metrics_and_counted_separately",
        stability_policy="single_physical_group_deletion_not_confidence_or_significance",
        new_case_count=design.sample_count,
        planned_observation_count=len(operating.scenarios) * (1 + design.noisy_replicates),
        evaluation_case_ids=[s.scenario_id for s in operating.scenarios[1:]],
        actual_case_truth_SI=truth.tolist(),
        actual_case_exposure_s=[
            instrument["exposure_s"] * s.exposure_factor for s in operating.scenarios
        ],
        target_names=list(TARGET_NAMES),
        target_units=list(TARGET_UNITS),
        common_training_scale_SI=scale.tolist(),
        overlap_atol_normalized=OVERLAP_ATOL,
        ranking_tie_atol=TIE_ATOL,
        source_records=sources,
    )
    return dict(plan=plan, models=models, design_path=design_path, dataset=dataset)


def freeze_evaluation(config_path: str | Path, output_directory: str | Path) -> Path:
    root = Path(output_directory).resolve()
    if root.exists():
        raise ValueError("evaluation directory exists; refusing overwrite")
    context = protocol_context(Path(config_path))
    for r in context["plan"]["source_records"]:
        if file_sha256(r["path"]) != r["sha256"]:
            raise ValueError("protocol source changed during freezing")
    root.mkdir(parents=True)
    plan = dict(context["plan"], created_utc=datetime.now(UTC).isoformat())
    (root / "protocol.json").write_text(
        json.dumps(plan, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    (root / "protocol.sha256").write_text(
        file_sha256(root / "protocol.json") + "\n", encoding="ascii"
    )
    return root


def validate_protocol(output_directory: str | Path) -> dict[str, Any]:
    root = Path(output_directory).resolve()
    if (
        file_sha256(root / "protocol.json")
        != (root / "protocol.sha256").read_text(encoding="ascii").strip()
    ):
        raise ValueError("protocol hash mismatch")
    plan = read_json(root / "protocol.json")
    for r in plan["source_records"]:
        if file_sha256(r["path"]) != r["sha256"]:
            raise ValueError("protocol source hash mismatch: " + r["role"])
    path = Path(next(r["path"] for r in plan["source_records"] if r["role"] == "config"))
    context = protocol_context(path)
    if {k: v for k, v in plan.items() if k != "created_utc"} != context["plan"]:
        raise ValueError("protocol replay mismatch")
    return context

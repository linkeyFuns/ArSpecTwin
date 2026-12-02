"""Exact saved-observation pairing and retrospective parameter errors; no predictions."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.atomic import file_sha256
from arspectwin.datasets import m1_instrument as native
from arspectwin.datasets import m1_joint_diagnostics_report as report
from arspectwin.datasets import m1_saved_analysis_export as saved
from arspectwin.identifiability import m1_analysis_pipeline as files
from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.learn import m1_ridge as metrics
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_simulation_job import _canonical, _now

METHOD = "exact_saved_learning_physical_observation_parameter_diagnostics"
MANIFEST = "joint-diagnostics.manifest.json"
STATE = "joint-diagnostics.state.json"
ARRAYS = "paired-errors-SI.npz"
TARGET_NAMES, TARGET_UNITS = saved.TARGET_NAMES, saved.TARGET_UNITS
OBS_KEYS = (
    "pixel_centers_m",
    "pixel_edges_m",
    "observed_counts",
    "sigma_counts",
    "usable_mask",
    "exposure_s",
)
ZERO_COUNTS = dict(
    new_cpu_propagation_count=0,
    new_optimizer_attempt_count=0,
    new_model_fit_count=0,
    new_prediction_evaluation_count=0,
    new_feature_reprojection_count=0,
    new_noise_draw_count=0,
)


class JointConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    study_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
    learning_directory: Path
    physical_export_directory: Path
    expected_learning_row_count: int = Field(gt=0, strict=True)
    expected_learning_arm_count: int = Field(gt=0, strict=True)
    expected_physical_fit_count: int = Field(gt=0, strict=True)
    split_policy: Literal["saved_validation_only"]
    identity_policy: Literal["exact_native_observation_and_instrument"]
    label_policy: Literal["frozen_source_simulation_truth_diagnostic_only"]
    score_policy: Literal["common_complete_observations_equal_physical_groups"]
    headline_targets: tuple[int, ...]

    @model_validator(mode="after")
    def headline(self) -> JointConfig:
        if self.headline_targets != (0, 1, 2, 3):
            raise ValueError("headline requires the four parameters free in both physical arms")
        return self


@dataclass(frozen=True)
class JointInputs:
    learning_rows: list[dict[str, Any]]
    learning_arrays: dict[str, Any]
    fits: list[dict[str, Any]]
    parameters: list[dict[str, Any]]
    physical_fingerprints: dict[str, str]
    learner_fingerprints: dict[int, str]
    target_scale_SI: Any


def fingerprint(obs: dict[str, Any], medium: str, instrument_sha256: str) -> str:
    """Versioned exact float64/bool native bytes, shape, medium and instrument identity."""
    digest = hashlib.sha256(
        _canonical(
            dict(
                protocol="native-observation-SI-v1",
                wavelength_medium=medium,
                instrument_sha256=instrument_sha256,
            )
        )
    )
    for key in OBS_KEYS:
        value = np.asarray(obs[key])
        expected = np.dtype(bool) if key == "usable_mask" else np.dtype(np.float64)
        if value.dtype != expected:
            raise ValueError("native fingerprint dtype mismatch: " + key)
        digest.update(_canonical(dict(field=key, dtype=value.dtype.str, shape=list(value.shape))))
        digest.update(np.ascontiguousarray(value).tobytes())
    return "sha256:" + digest.hexdigest()


def _matches(data: JointInputs) -> list[dict[str, Any]]:
    result = []
    for fit in data.fits:
        candidates = [
            r
            for r in data.learning_rows
            if (r["source_physical_group"], r["frozen_split"], r["profile_id"], r["exposure_s"])
            == (
                fit["source_physical_group"],
                fit["source_split"],
                fit["profile_id"],
                fit["exposure_s"],
            )
        ]
        exact = [
            r
            for r in candidates
            if data.learner_fingerprints.get(r["global_sample_index"])
            == data.physical_fingerprints[fit["slot_id"]]
        ]
        eligible = [r for r in exact if r["local_eligible_for_model"]]
        status = (
            "matched_exact"
            if len(eligible) == 1
            else "ambiguous_eligible_identity"
            if len(eligible) > 1
            else "matched_learning_ineligible"
            if exact
            else "native_identity_mismatch"
            if candidates
            else "no_learning_candidate"
        )
        chosen = eligible[0] if len(eligible) == 1 else exact[0] if exact and not eligible else None
        result.append(
            dict(
                fit,
                native_observation_sha256=data.physical_fingerprints[fit["slot_id"]],
                match_status=status,
                matched_global_sample_index=chosen["global_sample_index"] if chosen else None,
                candidate_indexes=[r["global_sample_index"] for r in candidates],
                exact_candidate_indexes=[r["global_sample_index"] for r in exact],
            )
        )
    return result


def build_diagnostics(data: JointInputs) -> dict[str, Any]:
    """Keep every fit, target, model and learner slot; aggregate an explicit common cohort."""
    n, nf = len(data.learning_rows), len(data.fits)
    a, scale = data.learning_arrays, np.asarray(data.target_scale_SI, dtype=float)
    arms = a["arm_id"].tolist()
    if scale.shape != (6,) or not np.isfinite(scale).all() or np.any(scale <= 0):
        raise ValueError("positive frozen six-target SI scale required")
    if a["targets_SI"].shape != (n, 6) or a["predictions_SI"].shape != (len(arms), n, 6):
        raise ValueError("saved learning prediction/label shape mismatch")
    if len(set(arms)) != len(arms) or len({f["slot_id"] for f in data.fits}) != nf:
        raise ValueError("duplicate model or physical fit identity")
    pars: dict[str, list[dict[str, Any]]] = {}
    for row in data.parameters:
        pars.setdefault(row["slot_id"], []).append(row)
    estimates = np.full((nf, 6), np.nan)
    free = np.zeros((nf, 6), bool)
    ordered_parameters = []
    for i, fit in enumerate(data.fits):
        rows = sorted(pars.get(fit["slot_id"], []), key=lambda r: r["parameter_index"])
        if len(rows) != 6 or [
            (r["parameter_index"], r["parameter_name"], r["unit_SI"]) for r in rows
        ] != list(zip(range(6), TARGET_NAMES, TARGET_UNITS, strict=True)):
            raise ValueError("physical parameter order/name/unit mismatch")
        expected_free = np.arange(6) < (6 if fit["arm"] == "joint_shapes" else 4)
        free[i] = [r["is_free"] for r in rows]
        if fit["arm"] not in {"joint_shapes", "fixed_shapes"} or not np.array_equal(
            free[i], expected_free
        ):
            raise ValueError("physical parameter freedom mismatch")
        estimates[i] = [
            float(r["estimated_value_SI"]) if r["estimated_value_SI"] is not None else np.nan
            for r in rows
        ]
        ordered_parameters.append(rows)
    if len(data.parameters) != nf * 6:
        raise ValueError("extra or missing physical parameter slots")
    matches = _matches(data)
    truth = np.full((nf, 6), np.nan)
    predicted = np.full((len(arms), nf, 6), np.nan)
    matched_index = np.full(nf, -1, dtype=np.int64)
    for i, match in enumerate(matches):
        j = match["matched_global_sample_index"]
        if j is not None and match["match_status"] == "matched_exact":
            if not a["eligible_for_model"][j] or not np.isfinite(a["targets_SI"][j]).all():
                raise ValueError("matched eligible learner label/status mismatch")
            matched_index[i] = j
            truth[i] = a["targets_SI"][j]
            predicted[:, i] = a["predictions_SI"][:, j]
    physical_error = estimates - truth
    learning_error = predicted - truth[None, :, :]
    pairs = []
    for i, match in enumerate(matches):
        for m, arm in enumerate(arms):
            for t, name in enumerate(TARGET_NAMES):
                status = (
                    "observation_unmatched"
                    if matched_index[i] < 0
                    else "physical_estimate_unavailable"
                    if not np.isfinite(estimates[i, t])
                    else "learning_prediction_unavailable"
                    if not np.isfinite(predicted[m, i, t])
                    else "paired"
                )
                par = ordered_parameters[i][t]
                pairs.append(
                    dict(
                        slot_id=match["slot_id"],
                        group_alias=match.get("group_alias"),
                        source_physical_group=match["source_physical_group"],
                        source_split=match["source_split"],
                        profile_id=match["profile_id"],
                        observation_id=match["observation_id"],
                        physical_arm=match["arm"],
                        learning_arm=arm,
                        matched_global_sample_index=int(matched_index[i])
                        if matched_index[i] >= 0
                        else None,
                        match_status=match["match_status"],
                        comparison_status=status,
                        physical_fit_status=match["fit_status"],
                        parameter_index=t,
                        parameter_name=name,
                        unit_SI=TARGET_UNITS[t],
                        is_free=bool(free[i, t]),
                        parameter_role="free_recovery"
                        if free[i, t]
                        else "fixed_assumption_diagnostic_only",
                        active_bound=par.get("active_bound"),
                        lower_bound_SI=par.get("lower_bound_SI"),
                        upper_bound_SI=par.get("upper_bound_SI"),
                        truth_SI=saved._finite(truth[i, t]),
                        physical_estimate_SI=saved._finite(estimates[i, t]),
                        learning_prediction_SI=saved._finite(predicted[m, i, t]),
                        physical_signed_error_SI=saved._finite(physical_error[i, t]),
                        learning_signed_error_SI=saved._finite(learning_error[m, i, t]),
                        physical_abs_error_normalized=saved._finite(
                            abs(physical_error[i, t]) / scale[t]
                        ),
                        learning_abs_error_normalized=saved._finite(
                            abs(learning_error[m, i, t]) / scale[t]
                        ),
                        learning_minus_physical_abs_error_normalized=saved._finite(
                            (abs(learning_error[m, i, t]) - abs(physical_error[i, t])) / scale[t]
                        ),
                        saved_weighted_residual_rms=match.get("weighted_residual_rms"),
                    )
                )
    coverage = []
    for row in data.learning_rows:
        j = row["global_sample_index"]
        slots = [
            r["slot_id"]
            for r in matches
            if r["match_status"] == "matched_exact" and r["matched_global_sample_index"] == j
        ]
        coverage.append(
            dict(
                row,
                matched_physical_slot_ids=slots,
                coverage_status="matched_eligible"
                if slots
                else "eligible_not_in_physical_inventory"
                if row["local_eligible_for_model"]
                else "learning_ineligible",
            )
        )
    by_observation: dict[int, dict[str, int]] = {}
    for i, j in enumerate(matched_index):
        if j >= 0:
            arms_for_observation = by_observation.setdefault(int(j), {})
            if matches[i]["arm"] in arms_for_observation:
                raise ValueError(
                    "repeated physical analysis is not another independent observation"
                )
            arms_for_observation[matches[i]["arm"]] = i
    common = [
        j
        for j, slots in by_observation.items()
        if set(slots) == {"joint_shapes", "fixed_shapes"}
        and all(
            np.isfinite(estimates[i]).all()
            and matches[i]["fit_status"] in {"converged", "boundary_limited"}
            for i in slots.values()
        )
        and np.isfinite(a["predictions_SI"][:, j]).all()
        and np.isfinite(a["train_mean_predictions_SI"][j]).all()
    ]
    common.sort()
    groups = np.asarray([data.learning_rows[j]["source_physical_group"] for j in common])
    methods: dict[str, Any] = {
        "learning__" + arm: a["predictions_SI"][m, common] for m, arm in enumerate(arms)
    }
    methods.update(
        {
            "physics__" + arm: estimates[[by_observation[j][arm] for j in common]]
            for arm in ("joint_shapes", "fixed_shapes")
        }
    )
    methods["training_mean"] = a["train_mean_predictions_SI"][common]
    scores = {}
    for name, values in methods.items():
        result = (
            metrics.group_metrics(a["targets_SI"][common], values, scale, groups)
            if common
            else None
        )
        scores[name] = dict(
            metrics=result,
            headline_target_indexes=[0, 1, 2, 3],
            headline_four_target_score=float(np.mean(result["normalized_rmse"][:4]))
            if result
            else None,
            six_target_score=result["score"]
            if result and name != "physics__fixed_shapes"
            else None,
            fixed_target_indexes=[4, 5] if name == "physics__fixed_shapes" else [],
        )
    complete_slots = np.asarray([j in common for j in matched_index], dtype=bool)
    arrays = dict(
        target_scale_SI=scale,
        physical_fit_slot_id=np.asarray([r["slot_id"] for r in matches]),
        learning_arm_id=np.asarray(arms),
        matched_global_sample_index=matched_index,
        truth_SI=truth,
        physical_estimates_SI=estimates,
        learning_predictions_SI=predicted,
        physical_signed_errors_SI=physical_error,
        learning_signed_errors_SI=learning_error,
        parameter_is_free=free,
        common_complete_physical_slots=complete_slots,
        complete_common_learning_indexes=np.asarray(common, dtype=np.int64),
    )
    summary = dict(
        physical_fit_count=nf,
        learning_row_count=n,
        learning_arm_count=len(arms),
        physical_match_status_counts=dict(Counter(r["match_status"] for r in matches)),
        physical_fit_status_counts=dict(Counter(r["fit_status"] for r in matches)),
        matched_observation_count=len(by_observation),
        complete_common_observation_count=len(common),
        complete_common_group_count=len(set(groups.tolist())),
        paired_parameter_record_count=len(pairs),
        comparison_status_counts=dict(Counter(r["comparison_status"] for r in pairs)),
        learning_coverage_status_counts=dict(Counter(r["coverage_status"] for r in coverage)),
        common_cohort_policy=(
            "both_physical_arms_and_all_learning_arms_complete; boundary_fits_retained"
        ),
    )
    return dict(
        matches=matches,
        coverage=coverage,
        pairs=pairs,
        arrays=arrays,
        metrics=scores,
        summary=summary,
        target_names=list(TARGET_NAMES),
        target_units=list(TARGET_UNITS),
    )


def _tree(root: Path) -> dict[str, str]:
    result = {}
    for p in sorted(root.rglob("*")):
        if p.is_symlink() or not p.resolve().is_relative_to(root):
            raise ValueError("saved source tree escape")
        if p.is_file():
            result[p.relative_to(root).as_posix()] = file_sha256(p)
    return result


def _admit(root: Path, filename: str, excluded: set[str]) -> dict[str, Any]:
    p = files._read(root / filename)
    inventory = {k: v for k, v in _tree(root).items() if k not in excluded}
    if p["output_hashes"] != inventory:
        raise ValueError("saved source inventory/hash mismatch")
    check_sources(p["source_bindings"])
    return p


def _bool(value: str) -> bool:
    if value not in {"True", "False"}:
        raise ValueError("explicit physical parameter freedom required")
    return value == "True"


def prepare_joint_diagnostics(config_path: str | Path) -> tuple[dict[str, Any], JointInputs]:
    origin = files._resolve(Path(config_path).absolute())
    c = JointConfig.model_validate(yaml.safe_load(origin.read_bytes()))
    learn = files._resolve(origin.parent / c.learning_directory)
    physical = files._resolve(origin.parent / c.physical_export_directory)
    lp = _admit(
        learn,
        "feature-comparison.manifest.json",
        {
            "feature-comparison.manifest.json",
            "feature-comparison.state.json",
            "comparison.pending.json",
        },
    )
    state = files._read(learn / "feature-comparison.state.json")
    if (
        lp["method"] != "frozen_incremental_intake_six_arm_grouped_ridge"
        or state["method"] != lp["method"]
        or state["directory"] != str(learn)
        or state["content_sha256"]
        != native._digest({k: v for k, v in state.items() if k != "content_sha256"})
        or state["status"] not in {"completed", "completed_with_failures"}
        or state["manifest_sha256"] != file_sha256(learn / "feature-comparison.manifest.json")
    ):
        raise ValueError("completed frozen learning source required")
    pp = _admit(physical, saved.MANIFEST, {saved.MANIFEST})
    if pp["method"] != saved.METHOD or pp["status"] != "completed":
        raise ValueError("completed physical export required")
    if (
        tuple(lp["cohort"]["target_names"]) != TARGET_NAMES
        or tuple(lp["cohort"]["target_units"]) != TARGET_UNITS
    ):
        raise ValueError("learning target name/unit mismatch")
    learning_plan = files._read(learn / "intake-ridge.plan.json")
    intake_root = files._resolve(Path(learning_plan["source_intake_directory"]))
    ip = _admit(intake_root, "intake.manifest.json", {"intake.manifest.json", "intake.state.json"})
    if (
        ip["status"] != "completed"
        or ip["state_sha256"] != file_sha256(intake_root / "intake.state.json")
        or (
            learning_plan["source_intake_manifest_sha256"]
            != file_sha256(intake_root / "intake.manifest.json")
        )
    ):
        raise ValueError("frozen intake identity mismatch")
    rows = files._read(intake_root / "learning-row-index.json")["records"]
    keys = (
        "predictions_SI",
        "train_mean_predictions_SI",
        "targets_SI",
        "eligible_for_model",
        "frozen_split",
        "source_physical_groups",
        "profile_id",
        "source_dataset_index",
        "source_sample_index",
        "arm_id",
    )
    with np.load(learn / "predictions.npz", allow_pickle=False) as archive:
        a = {k: archive[k].copy() for k in keys}
    fits = saved._read_csv(physical, "fits.csv")
    parameters = saved._read_csv(physical, "parameters-SI.csv")
    for fit in fits:
        fit["exposure_s"] = float(fit["exposure_s"])
        fit["native_pixel_count"], fit["fit_pixel_count"] = (
            int(fit["native_pixel_count"]),
            int(fit["fit_pixel_count"]),
        )
        for key in ("weighted_residual_rms", "support_coordinate_condition_number"):
            fit[key] = float(fit[key]) if fit[key] else None
        fit["numerical_rank"] = int(fit["numerical_rank"]) if fit["numerical_rank"] else None
        for key in ("active_bounds", "weak_direction_support_coordinates"):
            fit[key] = json.loads(fit[key]) if fit[key] else None
        if fit["source_split"] != "validation":
            raise ValueError("saved validation-only physical inventory required")
    for par in parameters:
        par["parameter_index"] = int(par["parameter_index"])
        par["is_free"] = _bool(par["is_free"])
        for key in ("estimated_value_SI", "lower_bound_SI", "upper_bound_SI"):
            par[key] = float(par[key]) if par[key] else None
        par["active_bound"] = par["active_bound"] or None
    if (len(rows), len(a["arm_id"]), len(fits)) != (
        c.expected_learning_row_count,
        c.expected_learning_arm_count,
        c.expected_physical_fit_count,
    ):
        raise ValueError("declared diagnostic inventory mismatch")
    if a["arm_id"].tolist() != lp["arm_ids"]:
        raise ValueError("saved learning arm order mismatch")
    for i, row in enumerate(rows):
        if row["global_sample_index"] != i or any(
            row[r] != a[k][i]
            for r, k in (
                ("source_physical_group", "source_physical_groups"),
                ("frozen_split", "frozen_split"),
                ("profile_id", "profile_id"),
                ("source_dataset_index", "source_dataset_index"),
                ("source_sample_index", "source_sample_index"),
                ("local_eligible_for_model", "eligible_for_model"),
            )
        ):
            raise ValueError("learning saved row identity mismatch")
    scales = []
    for chosen in lp["selected_models"].values():
        if chosen is not None:
            if file_sha256(learn / chosen["path"]) != chosen["sha256"]:
                raise ValueError("saved model scale source hash mismatch")
            with np.load(learn / chosen["path"], allow_pickle=False) as model:
                scales.append(model["target_scale_SI"].copy())
    if not scales or any(not np.array_equal(s, scales[0]) for s in scales):
        raise ValueError(
            "consistent saved training target scale required; no new statistics fitted"
        )
    bound = [*lp["source_bindings"], *pp["source_bindings"], *ip["source_bindings"]]
    project = Path(__file__).resolve().parents[3]
    protected = [
        learn,
        physical,
        intake_root,
        *(project / p for p in ("src", "tests", "workflows", "configs", "data")),
    ]
    pin_paths = [
        origin,
        Path(__file__),
        Path(report.__file__),
        Path(saved.__file__),
        Path(metrics.__file__),
        project / "workflows/export_joint_diagnostics.py",
        project / "tests/test_m1_joint_diagnostics.py",
    ]
    pin_paths += [
        p for root in (learn, physical, intake_root) for p in root.rglob("*") if p.is_file()
    ]
    intake_plan = files._read(intake_root / "intake.plan.json")
    common_roots = [Path(r) for r in intake_plan["existing_common_directories"]] + [
        Path(e["directory"]) for e in intake_plan["new_common_exports"]
    ]
    native_sources = []
    native_archives: dict[tuple[int, str], dict[str, Any]] = {}
    fingerprints = {}
    candidate_groups = {f["source_physical_group"] for f in fits}
    for root in common_roots:
        cp = files._read(root / "common-bands.manifest.json")
        native_root = files._resolve(Path(cp["config"]["source_plan_directory"]) / "dataset")
        native_payload = files._read(native_root / "instrument-dataset.manifest.json")
        if native_payload["source_context_id"] != lp["cohort"]["source_context_id"]:
            raise ValueError("native simulation context mismatch")
        native_sources.append((native_root, native_payload))
        pin_paths.append(native_root / "instrument-dataset.manifest.json")
        protected.append(native_root)
    for row in rows:
        if row["source_physical_group"] not in candidate_groups:
            continue
        si, profile = row["source_dataset_index"], row["profile_id"]
        native_root, npayload = native_sources[si]
        original = npayload["sample_records"][row["source_sample_index"]]
        if any(
            original[k] != row[k]
            for k in (
                "profile_id",
                "source_physical_group",
                "realization_id",
                "domain_row_index",
                "exposure_s",
            )
        ):
            raise ValueError("native learner source identity mismatch")
        domain = next(d for d in npayload["domains"] if d["profile_id"] == profile)
        cache_key = (si, profile)
        if cache_key not in native_archives:
            path = native_root / domain["array_file"]
            with np.load(path, allow_pickle=False) as raw:
                native_archives[cache_key] = {
                    k: raw[k].copy()
                    for k in (
                        "pixel_centers_m",
                        "pixel_edges_m",
                        "spectra_counts",
                        "sigma_counts",
                        "feature_mask",
                        "exposure_s",
                        "sample_indices",
                    )
                }
            pin_paths.append(path)
        archive = native_archives[cache_key]
        oi = row["domain_row_index"]
        if archive["sample_indices"][oi] != row["source_sample_index"]:
            raise ValueError("native learner index alignment mismatch")
        obs = dict(
            pixel_centers_m=archive["pixel_centers_m"],
            pixel_edges_m=archive["pixel_edges_m"],
            observed_counts=archive["spectra_counts"][oi],
            sigma_counts=archive["sigma_counts"][oi],
            usable_mask=archive["feature_mask"][oi],
            exposure_s=np.asarray(archive["exposure_s"][oi]),
        )
        fingerprints[row["global_sample_index"]] = fingerprint(
            obs,
            domain["instrument"]["wavelength_medium"],
            domain["instrument"]["instrument_config_sha256"],
        )
    physical_fingerprints = {}
    task_cache: dict[str, tuple[dict[str, Any], dict[str, Any], dict[str, Any]]] = {}
    with np.load(physical / saved.ARRAYS, allow_pickle=False) as exported:
        for fit in fits:
            task = Path(fit["task_directory"])
            if str(task) not in task_cache:
                spec = files._read(task / "task.inputs.manifest.json")
                packet_root = Path(spec["request"]["observation_directory"])
                packet_path = packet_root / "observations.manifest.json"
                if file_sha256(packet_path) != spec["observation_manifest_sha256"]:
                    raise ValueError("original packet/task identity mismatch")
                packet = files._read(packet_path)
                with np.load(task / "observations.npz", allow_pickle=False) as raw:
                    obs = {k: raw[k].copy() for k in OBS_KEYS}
                task_cache[str(task)] = (spec, packet, obs)
                pin_paths += [
                    task / "task.inputs.manifest.json",
                    task / "observations.npz",
                    packet_path,
                ]
                protected.extend([task, packet_root])
            spec, packet, obs = task_cache[str(task)]
            indexes = [
                i
                for i, r in enumerate(packet["records"])
                if r["observation_id"] == fit["observation_id"]
            ]
            if len(indexes) != 1:
                raise ValueError("physical packet observation ID not unique")
            oi = indexes[0]
            packet_record = packet["records"][oi]
            if (
                packet_record["source_profile_id"] != fit["profile_id"]
                or packet_record["source_split"] != fit["source_split"]
            ):
                raise ValueError("physical packet profile/split mismatch")
            current = {k: obs[k] if k.startswith("pixel_") else obs[k][oi] for k in OBS_KEYS}
            prefix = fit["array_prefix"] + "_"
            for key in (
                "pixel_centers_m",
                "pixel_edges_m",
                "observed_counts",
                "sigma_counts",
                "exposure_s",
            ):
                if not np.array_equal(exported[prefix + key], current[key], equal_nan=True):
                    raise ValueError("physical export/task native observation identity mismatch")
            if np.any(exported[prefix + "fit_mask"] & ~current["usable_mask"]):
                raise ValueError("physical fit mask exceeds usable pixels")
            if float(current["exposure_s"]) != fit["exposure_s"]:
                raise ValueError("physical CSV exposure mismatch")
            instrument = Path(spec["request"]["instrument_config"])
            pin_paths.append(instrument)
            physical_fingerprints[fit["slot_id"]] = fingerprint(
                current, packet["wavelength_medium"], file_sha256(instrument)
            )
    bound.extend(saved._pin(p, "joint_diagnostic_source") for p in pin_paths)
    plan = dict(
        method=METHOD,
        config=c.model_dump(mode="json"),
        config_path=str(origin),
        learning_directory=str(learn),
        physical_export_directory=str(physical),
        source_bindings=files._bindings(bound),
        protected_directories=[str(p) for p in protected],
        label_policy="source simulation truth for retrospective diagnostics only; not model inputs",
        scale_policy="saved train-only model target scales; no refitting or new normalization",
        comparison_role=(
            "matched validation subset; not blind evaluation or equal-prior algorithm ranking"
        ),
    )
    return plan, JointInputs(
        rows, a, fits, parameters, physical_fingerprints, fingerprints, scales[0]
    )


def _inventory(root: Path) -> dict[str, str]:
    return {k: v for k, v in _tree(root).items() if k != MANIFEST}


def export_joint_diagnostics(config_path: str | Path, directory: str | Path) -> Path:
    root = files._resolve(Path(directory).absolute())
    if root.exists():
        raise FileExistsError("joint diagnostics never overwrite or automatically retry")
    plan, data = prepare_joint_diagnostics(config_path)
    if any(
        root.is_relative_to(Path(p)) or Path(p).is_relative_to(root)
        for p in plan["protected_directories"]
    ) or any(Path(r["path"]).is_relative_to(root) for r in plan["source_bindings"]):
        raise ValueError("joint diagnostic output/source overlap forbidden")
    check_sources(plan["source_bindings"])
    result = build_diagnostics(data)
    root.mkdir(parents=True, exist_ok=False)
    (root / "joint-diagnostics.plan.json").write_bytes(_canonical(plan) + b"\n")
    state: dict[str, Any] = dict(
        method=METHOD, status="running", counts=ZERO_COUNTS, started_at_utc=_now()
    )
    (root / STATE).write_bytes(_canonical(state) + b"\n")
    start = perf_counter()
    try:
        for name, key in (
            ("observation-matches", "matches"),
            ("learning-coverage", "coverage"),
            ("paired-parameters", "pairs"),
        ):
            (root / f"{name}.json").write_bytes(_canonical(dict(records=result[key])) + b"\n")
            saved._csv(root / f"{name}.csv", result[key], list(result[key][0]))
        np.savez_compressed(root / ARRAYS, **result["arrays"])
        payload = {k: result[k] for k in ("summary", "metrics", "target_names", "target_units")}
        payload.update(
            method=METHOD,
            counts=ZERO_COUNTS,
            source_bindings=plan["source_bindings"],
            scale_policy=plan.get("scale_policy"),
            comparison_role=plan.get("comparison_role"),
            input_predicted_values_reused=True,
            simulation_truth_is_diagnostic_only=True,
        )
        report.plot(root, result)
        for lang in ("zh", "en"):
            (root / f"joint-diagnostics.{lang}.md").write_text(
                report.markdown(payload, lang), encoding="utf-8"
            )
        check_sources(plan["source_bindings"])
        state.update(
            status="completed",
            completed_at_utc=_now(),
            duration_s=perf_counter() - start,
            summary=result["summary"],
        )
        (root / STATE).write_bytes(_canonical(state) + b"\n")
        payload["status"], payload["output_hashes"] = "completed", _inventory(root)
        (root / MANIFEST).write_bytes(_canonical(payload) + b"\n")
    except BaseException as error:
        state.update(
            status="failed",
            error=dict(type=type(error).__name__, message=str(error)),
            duration_s=perf_counter() - start,
        )
        (root / STATE).write_bytes(_canonical(state) + b"\n")
        raise
    return root


def verify_joint_diagnostics(directory: str | Path) -> dict[str, Any]:
    """One saved hash/count/error-arithmetic check, not source reprojection or model replay."""
    root = files._resolve(Path(directory).absolute())
    p = files._read(root / MANIFEST)
    if (
        p["method"] != METHOD
        or p["status"] != "completed"
        or p["output_hashes"] != _inventory(root)
    ):
        raise ValueError("joint diagnostic status/inventory/hash mismatch")
    check_sources(p["source_bindings"])
    matches = files._read(root / "observation-matches.json")["records"]
    coverage = files._read(root / "learning-coverage.json")["records"]
    pairs = files._read(root / "paired-parameters.json")["records"]
    if (len(matches), len(coverage), len(pairs)) != (
        p["summary"]["physical_fit_count"],
        p["summary"]["learning_row_count"],
        p["summary"]["paired_parameter_record_count"],
    ) or p["counts"] != ZERO_COUNTS:
        raise ValueError("joint diagnostic row/count mismatch")
    with np.load(root / ARRAYS, allow_pickle=False) as a:
        scale = a["target_scale_SI"]
        physical = a["physical_estimates_SI"] - a["truth_SI"]
        learning = a["learning_predictions_SI"] - a["truth_SI"][None, :, :]
        if not np.array_equal(
            physical, a["physical_signed_errors_SI"], equal_nan=True
        ) or not np.array_equal(learning, a["learning_signed_errors_SI"], equal_nan=True):
            raise ValueError("saved error sign/arithmetic mismatch")
        nf, nm = len(matches), p["summary"]["learning_arm_count"]
        for i in range(nf):
            for m in range(nm):
                for t in range(6):
                    row = pairs[(i * nm + m) * 6 + t]
                    if (
                        row["physical_signed_error_SI"] != saved._finite(physical[i, t])
                        or row["learning_signed_error_SI"] != saved._finite(learning[m, i, t])
                        or row["learning_minus_physical_abs_error_normalized"]
                        != saved._finite((abs(learning[m, i, t]) - abs(physical[i, t])) / scale[t])
                    ):
                        raise ValueError("paired JSON/error arithmetic mismatch")
    return p

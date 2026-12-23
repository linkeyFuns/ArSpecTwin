"""ATM-04 robust inversion with per-start budgets, orthogonal classes and audit guards."""

from __future__ import annotations

import argparse
import csv
import dataclasses
import hashlib
import json
import math
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from typing import Any
from uuid import uuid4

import numpy as np

from arspectwin.simulate.ar_coupled_theory import (
    ATM01Assumptions,
    atm01_line_table,
    build_atm01_dataset,
    build_atm01_experiment_spec,
    solve_atm01_steady,
)
from arspectwin.simulate.m2_public_sources import M2PublicSourceRepository

try:
    from .paper01_common import (
        EVIDENCE_ROOT,
        ROOT,
        LineVectorModel,
        fit_line_vector,
        noisy_line_observation,
        public_line_vector,
        write_csv_artifact,
        write_json_artifact,
    )
    from .run_atm03r_audit import build_split_protocol
except ImportError:
    from paper01_common import (
        EVIDENCE_ROOT,
        ROOT,
        LineVectorModel,
        fit_line_vector,
        noisy_line_observation,
        public_line_vector,
        write_csv_artifact,
        write_json_artifact,
    )
    from run_atm03r_audit import build_split_protocol

ATM03_RUN = ROOT / "outputs" / "atm03-aligned-theory-full-v0.1.0" / "runs" / "5df7a0ef05d8"
BOUNDS_TE = (1.0, 4.5)
BOUNDS_NE = (1.0e15, 1.0e22)
TOLERANCE_TE = 0.05
TOLERANCE_NE = 0.10
LOW_SIGNAL_LINE_SUM = 5.0e-5
PIXEL_STARTS = ((2.0, 1.0e17), (1.25, 3.0e16), (3.0, 3.0e17))
PIXEL_MAX_EVALUATIONS_PER_START = 160
STRATEGIES = (
    "baseline_160",
    "per_start_multistart",
    "additional_starts_bundle",
    "dictionary_guided",
    "staged_budget",
)


def _truth_aligned_vector(row: dict[str, Any], ids: tuple[str, ...]) -> np.ndarray:
    if row.get("layer") != "core_aligned_23state" and row.get("tbr_mode"):
        assumptions = dataclasses.replace(
            ATM01Assumptions().validated(),
            ionization_scale=float(row["ionization_scale"]),
            stepwise_ionization_scale=1.0,
            tbr_mode=str(row["tbr_mode"]),
            tbr_scale=float(row["tbr_scale"]),
        ).validated()
    else:
        assumptions = ATM01Assumptions().validated()
    total_argon = float(row.get("total_argon_m3") or 1.0e18)
    dataset = build_atm01_dataset(assumptions)
    steady = solve_atm01_steady(
        dataset,
        electron_temperature_eV=float(row["electron_temperature_eV"]),
        electron_density_m3=float(row["electron_density_m3"]),
        total_argon_m3=total_argon,
    )
    table = atm01_line_table(
        dataset, steady.state_ids, steady.population_m3, line_of_sight_m=0.05,
    )
    mapping = {
        str(item["transition_id"]): float(item["integrated_line_radiance_W_m2_sr"])
        for item in table
    }
    return np.asarray([mapping[item] for item in ids], dtype=np.float64)


def _truth_vector_for_case(
    row: dict[str, Any], model: LineVectorModel, loaded: Any,
) -> tuple[np.ndarray, str, str]:
    if row["layer"] == "eedf_shape_public_ar1":
        vector = public_line_vector(
            loaded,
            distribution_family=str(row["distribution_family"]),
            energy_gap_convention=str(row["energy_gap_convention"]),
            reference_temperature_eV=float(row["reference_temperature_eV"]),
            electron_density_m3=float(row["electron_density_m3"]),
            neutral_argon_density_m3=float(row["neutral_argon_density_m3"]),
        )
        return vector, "public_ar1_15state_eedf", "public_eedf_mismatch"
    vector = _truth_aligned_vector(row, model.ids)
    if row["layer"] != "core_aligned_23state":
        return vector, "aligned_23state_charge_sensitivity", "charge_rate_sensitivity"
    return vector, "aligned_23state_nominal", "nominal_matched"


def _objective(model: LineVectorModel, observation: Any, fit: dict[str, Any]) -> float | None:
    est_te = fit["estimated_temperature_eV"]
    est_ne = fit["estimated_density_m3"]
    if est_te is None or est_ne is None:
        return None
    pred = model.vector(est_te, est_ne)
    values = np.asarray(observation.values, dtype=np.float64)
    sigma = np.sqrt(np.asarray(observation.variance, dtype=np.float64))
    return float(np.sum(((pred - values) / sigma) ** 2))


def _dictionary_initial(
    observation: Any, dictionary: list[dict[str, Any]],
) -> tuple[float, float]:
    log_values = np.log(np.maximum(np.asarray(observation.values), 1.0e-300))
    best = min(
        dictionary,
        key=lambda item: float(np.linalg.norm(log_values - item["log_vector"])),
    )
    return float(best["te"]), float(best["ne"])


def _build_dictionary(model: LineVectorModel) -> list[dict[str, Any]]:
    dictionary = []
    for te in np.linspace(1.0, 4.0, 5):
        for ne in np.geomspace(1.0e16, 1.0e20, 5):
            vector = model.vector(float(te), float(ne))
            dictionary.append({
                "te": float(te), "ne": float(ne),
                "log_vector": np.log(np.maximum(vector, 1.0e-300)),
            })
    return dictionary


def _run_strategy(
    model: LineVectorModel,
    dictionary: list[dict[str, Any]],
    observation: Any,
    strategy: str,
    *,
    case_id: str,
    candidates_out: list[dict[str, Any]],
) -> dict[str, Any]:
    started = time.perf_counter()
    if strategy == "baseline_160":
        fit = fit_line_vector(
            model, observation, problem_id=f"atm04-{case_id}-baseline",
            bounds_te=BOUNDS_TE, bounds_ne=BOUNDS_NE,
            max_evaluations=160, relative_tolerance=1.0e-3, method="wls",
        )
        fit["total_evaluations"] = int(fit["result"].evaluations)
        fit["budget_rule"] = "single_start_160_fixed_control"
        fit["elapsed_s"] = time.perf_counter() - started
        return fit
    if strategy == "per_start_multistart":
        starts = ((2.0, 1.0e17), (1.25, 3.0e16), (3.0, 3.0e17), (2.0, 1.0e20))
        fits: list[tuple[int, dict[str, Any], float | None]] = []
        total_evals = 0
        for start_index, (init_te, init_ne) in enumerate(starts):
            fit = fit_line_vector(
                model, observation, problem_id=f"atm04-{case_id}-ps{start_index}",
                bounds_te=BOUNDS_TE, bounds_ne=BOUNDS_NE,
                initial_te=init_te, initial_ne=init_ne,
                max_evaluations=160, relative_tolerance=1.0e-3, method="wls",
            )
            obj = _objective(model, observation, fit)
            fits.append((start_index, fit, obj))
            total_evals += int(fit["result"].evaluations)
            candidates_out.append({
                "case_id": case_id,
                "strategy": strategy,
                "start_index": start_index,
                "start_temperature_eV": init_te,
                "start_density_m3": init_ne,
                "fit_status": fit["result"].status,
                "reason_code": fit["result"].reason_code,
                "evaluations": int(fit["result"].evaluations),
                "objective_chi2_observation_only": obj,
                "estimated_temperature_eV": fit["estimated_temperature_eV"],
                "estimated_density_m3": fit["estimated_density_m3"],
            })
        converged = [
            item for item in fits
            if item[1]["result"].status == "converged" and item[2] is not None
        ]
        if converged:
            selected_index = min(converged, key=lambda item: float(item[2]))[0]
            chosen = fits[selected_index][1]
            rule = "min_observation_chi2_among_converged_independent_per_start_160"
        else:
            finite = [item for item in fits if item[2] is not None]
            selected_index = min(finite, key=lambda item: float(item[2]))[0] if finite else 0
            chosen = fits[selected_index][1]
            rule = "all_starts_nonconverged_best_observation_chi2_retained"
        chosen = dict(chosen)
        chosen["total_evaluations"] = total_evals
        chosen["budget_rule"] = rule
        chosen["candidates_count"] = len(starts)
        chosen["selected_start_index"] = selected_index
        chosen["elapsed_s"] = time.perf_counter() - started
        return chosen
    if strategy == "additional_starts_bundle":
        fit = fit_line_vector(
            model, observation, problem_id=f"atm04-{case_id}-bundle",
            bounds_te=BOUNDS_TE, bounds_ne=BOUNDS_NE,
            additional_starts=((1.25, 3.0e16), (3.0, 3.0e17), (2.0, 1.0e20)),
            max_evaluations=640, relative_tolerance=1.0e-3, method="wls",
        )
        fit["total_evaluations"] = int(fit["result"].evaluations)
        fit["budget_rule"] = "shared_budget_640_for_4_starts_additional_starts_physical"
        fit["elapsed_s"] = time.perf_counter() - started
        return fit
    if strategy == "dictionary_guided":
        init_te, init_ne = _dictionary_initial(observation, dictionary)
        fit = fit_line_vector(
            model, observation, problem_id=f"atm04-{case_id}-dict",
            bounds_te=BOUNDS_TE, bounds_ne=BOUNDS_NE,
            initial_te=init_te, initial_ne=init_ne,
            max_evaluations=240, relative_tolerance=1.0e-3, method="wls",
        )
        fit["total_evaluations"] = int(fit["result"].evaluations)
        fit["budget_rule"] = "dictionary_initial_then_240"
        fit["elapsed_s"] = time.perf_counter() - started
        return fit
    if strategy == "staged_budget":
        first = fit_line_vector(
            model, observation, problem_id=f"atm04-{case_id}-stage1",
            bounds_te=BOUNDS_TE, bounds_ne=BOUNDS_NE,
            max_evaluations=60, relative_tolerance=1.0e-3, method="wls",
        )
        if first["result"].status == "converged":
            first["total_evaluations"] = int(first["result"].evaluations)
            first["budget_rule"] = "stage1_60_converged"
            first["elapsed_s"] = time.perf_counter() - started
            return first
        init_te, init_ne = _dictionary_initial(observation, dictionary)
        second_budget = 240
        second = fit_line_vector(
            model, observation, problem_id=f"atm04-{case_id}-stage2",
            bounds_te=BOUNDS_TE, bounds_ne=BOUNDS_NE,
            initial_te=init_te, initial_ne=init_ne,
            max_evaluations=second_budget, relative_tolerance=1.0e-3, method="wls",
        )
        second["total_evaluations"] = (
            int(first["result"].evaluations) + int(second["result"].evaluations)
        )
        second["budget_rule"] = f"stage1_60_then_stage2_dictionary_{second_budget}"
        second["elapsed_s"] = time.perf_counter() - started
        return second
    raise ValueError(f"unknown strategy: {strategy}")


def _classify(
    fit: dict[str, Any],
    truth_temperature: float,
    truth_density: float,
    *,
    observation_sum: float,
) -> tuple[str, str, bool, float | None, float | None]:
    result = fit["result"]
    est_te = fit["estimated_temperature_eV"]
    est_ne = fit["estimated_density_m3"]
    te_err = None if est_te is None else abs(est_te - truth_temperature) / truth_temperature
    ne_err = None if est_ne is None else abs(est_ne - truth_density) / truth_density
    accuracy = bool(
        result.status == "converged" and fit["identifiability"].is_locally_full_rank
        and te_err is not None and ne_err is not None
        and te_err <= TOLERANCE_TE and ne_err <= TOLERANCE_NE
    )
    if result.status != "converged":
        if result.reason_code == "fit_budget_exhausted":
            return "budget_exhausted", "", accuracy, te_err, ne_err
        return "optimizer_failed", "", accuracy, te_err, ne_err
    if observation_sum < LOW_SIGNAL_LINE_SUM and not accuracy:
        return "low_signal", "", accuracy, te_err, ne_err
    if not fit["identifiability"].is_locally_full_rank:
        return "rank_deficient", "", accuracy, te_err, ne_err
    if est_te is None or est_ne is None:
        return "missing_estimate", "", accuracy, te_err, ne_err
    at_bound = (
        abs(est_te - BOUNDS_TE[0]) <= BOUNDS_TE[0] * 1.0e-5
        or abs(est_te - BOUNDS_TE[1]) <= BOUNDS_TE[1] * 1.0e-5
        or abs(est_ne - BOUNDS_NE[0]) <= BOUNDS_NE[0] * 1.0e-5
        or abs(est_ne - BOUNDS_NE[1]) <= BOUNDS_NE[1] * 1.0e-5
    )
    if at_bound:
        return "boundary_solution", "boundary_regime", accuracy, te_err, ne_err
    if accuracy:
        return "converged_accurate", "", accuracy, te_err, ne_err
    return "converged_biased", "", accuracy, te_err, ne_err


def _result_row(
    *, case_id: str, dataset_version: str, split: str, strategy: str,
    truth_temperature: float, truth_density: float, truth_model: str,
    model_regime: str, observation: Any, fit: dict[str, Any],
) -> dict[str, Any]:
    classification, tag, accuracy, te_err, ne_err = _classify(
        fit, truth_temperature, truth_density,
        observation_sum=float(np.sum(np.asarray(observation.values))),
    )
    result = fit["result"]
    origin = fit["evaluation_point_origin"]
    cond = float(fit["identifiability"].condition_number)
    return {
        "case_id": case_id,
        "dataset_version": dataset_version,
        "split": split,
        "strategy": strategy,
        "model_regime": model_regime,
        "truth_model_label_for_scoring_only": truth_model,
        "fit_model": "aligned_23state_nominal",
        "truth_temperature_eV": truth_temperature,
        "truth_density_m3": truth_density,
        "observation_sum": float(np.sum(np.asarray(observation.values))),
        "observation_noise_mode": "synthetic_lognormal_1pct_realization",
        "fit_status": result.status,
        "reason_code": result.reason_code,
        "evaluations": int(fit["total_evaluations"]),
        "budget_rule": fit["budget_rule"],
        "estimated_temperature_eV": fit["estimated_temperature_eV"],
        "estimated_density_m3": fit["estimated_density_m3"],
        "temperature_relative_error": te_err,
        "density_relative_error": ne_err,
        "accuracy_pass": accuracy,
        "classification": classification,
        "classification_tag": tag,
        "identifiability_evaluation_point": fit["identifiability_evaluation_point"],
        "evaluation_point_origin": origin,
        "local_full_rank": bool(fit["identifiability"].is_locally_full_rank),
        "condition_number": cond if math.isfinite(cond) else None,
        "reliability_verdict": fit["reliability"].verdict,
        "reliability_accepted": bool(
            result.status == "converged"
            and fit["reliability"].verdict == "reliable_under_model_assumptions"
            and fit["identifiability"].is_locally_full_rank
        ),
        "truth_isolation_forward_calls": int(fit.get("truth_isolation_forward_calls", 0)),
        "elapsed_s": float(fit.get("elapsed_s", 0.0)),
    }


def _run_pixel_blind_case(task: dict[str, Any]) -> dict[str, Any]:
    from arspectwin.infer.unified_problem import ParameterSpec
    from arspectwin.simulate.coupled_cr_experiment import (
        make_coupled_cr_forward_predictor,
        make_coupled_cr_observation,
    )
    from arspectwin.simulate.coupled_cr_inversion import solve_coupled_cr_inversion

    case_id = str(task["case_id"])
    truth_layer = str(task["truth_layer"])
    truth_te = float(task["truth_te"])
    truth_ne = float(task["truth_ne"])
    array_kind = str(task["array_kind"])
    npz_index = int(task["npz_index"])
    npz = np.load(task["npz_path"], allow_pickle=False)
    if array_kind == "aligned":
        expected = np.asarray(npz["aligned_expected_counts"][npz_index], dtype=np.float64)
        sampled = np.asarray(npz["aligned_sampled_counts_seed101"][npz_index], dtype=np.float64)
        centers = np.asarray(npz["aligned_pixel_centers_m"], dtype=np.float64)
    else:
        expected = np.asarray(npz["eedf_expected_counts"][npz_index], dtype=np.float64)
        sampled = np.asarray(npz["eedf_sampled_counts_seed101"][npz_index], dtype=np.float64)
        centers = np.asarray(npz["eedf_pixel_centers_m"], dtype=np.float64)
    spec = build_atm01_experiment_spec(
        experiment_id=f"atm04-pixel-full-{case_id}",
        mode="steady",
        electron_temperature_eV=2.0,
        electron_density_m3=1.0e17,
        total_argon_m3=1.0e18,
    )
    template = make_coupled_cr_observation(
        spec, {"electron_temperature_eV": 2.0, "electron_density_m3": 1.0e17},
        observation_id=f"atm04-pixel-full-{case_id}", noisy_seed=101,
        noise_model="synthetic_poisson_variance",
    )
    if not np.allclose(centers, template.coordinate_m, rtol=1e-12, atol=0.0):
        raise ValueError(f"historical pixel centers do not match instrument for {case_id}")
    variance = np.maximum(expected, 0.0) + 1.0
    provenance = dict(template.source_provenance)
    provenance["historical_observation_source"] = (
        f"atm03_full_instrument_observations.npz:{array_kind}_sampled_counts_seed101[{npz_index}]"
    )
    provenance["historical_expected_source"] = (
        f"atm03_full_instrument_observations.npz:{array_kind}_expected_counts[{npz_index}]"
    )
    observation = dataclasses.replace(
        template, values=sampled, raw_counts=sampled, variance=variance,
        source_provenance=provenance,
    )
    forward_predictor = make_coupled_cr_forward_predictor(spec)
    valid_mask = np.asarray(observation.valid_mask, dtype=np.bool_)
    obs_values = np.asarray(observation.values, dtype=np.float64)
    obs_variance = np.asarray(observation.variance, dtype=np.float64)

    def objective_at(est_te: float | None, est_ne: float | None) -> float | None:
        if est_te is None or est_ne is None:
            return None
        pred = forward_predictor({
            "electron_temperature_eV": float(est_te),
            "electron_density_m3": float(est_ne),
        })
        return float(np.sum(
            ((pred[valid_mask] - obs_values[valid_mask]) ** 2) / obs_variance[valid_mask]
        ))

    started = time.perf_counter()
    candidates: list[dict[str, Any]] = []
    solved: list[dict[str, Any]] = []
    total_evaluations = 0
    for start_index, (start_te, start_ne) in enumerate(PIXEL_STARTS):
        params = (
            ParameterSpec(
                name="electron_temperature_eV", unit="eV", role="free",
                value=float(start_te), lower=BOUNDS_TE[0], upper=BOUNDS_TE[1], transform="log",
            ),
            ParameterSpec(
                name="electron_density_m3", unit="m-3", role="free",
                value=float(start_ne), lower=BOUNDS_NE[0], upper=BOUNDS_NE[1], transform="log",
            ),
        )
        report = solve_coupled_cr_inversion(
            spec, problem_id=f"atm04-pixel-full-{case_id}-start{start_index}",
            parameter_specs=params, observation=observation,
            max_evaluations=PIXEL_MAX_EVALUATIONS_PER_START,
            relative_solution_tolerance=1.0e-3,
        )
        est = report.result.estimated_physical or {}
        est_te = est.get("electron_temperature_eV")
        est_ne = est.get("electron_density_m3")
        objective = objective_at(est_te, est_ne)
        evals = int(report.result.evaluations)
        total_evaluations += evals
        te_signed = None if est_te is None else (float(est_te) - truth_te) / truth_te
        ne_signed = None if est_ne is None else (float(est_ne) - truth_ne) / truth_ne
        candidates.append({
            "case_id": case_id,
            "truth_layer": truth_layer,
            "start_index": start_index,
            "start_temperature_eV": float(start_te),
            "start_density_m3": float(start_ne),
            "fit_status": report.result.status,
            "reason_code": report.result.reason_code,
            "evaluations": evals,
            "objective_chi2_observation_only": objective,
            "estimated_temperature_eV": None if est_te is None else float(est_te),
            "estimated_density_m3": None if est_ne is None else float(est_ne),
            "temperature_relative_error": te_signed,
            "density_relative_error": ne_signed,
            "local_full_rank": bool(report.identifiability.is_locally_full_rank),
            "reliability_verdict": report.reliability.verdict,
            "accepted": bool(report.accepted),
        })
        solved.append({
            "index": start_index, "report": report, "est_te": est_te,
            "est_ne": est_ne, "obj": objective,
        })
    converged = [
        item for item in solved
        if item["report"].result.status == "converged" and item["obj"] is not None
    ]
    if converged:
        selected = min(converged, key=lambda item: float(item["obj"]))
        budget_rule = "min_observation_chi2_among_converged_independent_per_start_160"
    else:
        finite = [item for item in solved if item["obj"] is not None]
        selected = (
            min(finite, key=lambda item: float(item["obj"])) if finite else solved[0]
        )
        budget_rule = "all_starts_nonconverged_best_observation_chi2_retained"
    elapsed = time.perf_counter() - started
    report = selected["report"]
    est_te = selected["est_te"]
    est_ne = selected["est_ne"]
    te_signed = None if est_te is None else (float(est_te) - truth_te) / truth_te
    ne_signed = None if est_ne is None else (float(est_ne) - truth_ne) / truth_ne
    converged_selected = (
        report.result.status == "converged" and est_te is not None and est_ne is not None
    )
    full_rank = bool(report.identifiability.is_locally_full_rank)
    accuracy = bool(
        converged_selected and full_rank
        and te_signed is not None and ne_signed is not None
        and abs(te_signed) <= TOLERANCE_TE and abs(ne_signed) <= TOLERANCE_NE
    )
    row = {
        "case_id": case_id,
        "truth_layer": truth_layer,
        "instrument_pixels": 128,
        "observation_source": (
            "historical atm03_full instrument_observations.npz sampled_counts_seed101"
        ),
        "array_kind": array_kind,
        "max_evaluations_per_start": PIXEL_MAX_EVALUATIONS_PER_START,
        "multistart_starts": len(PIXEL_STARTS),
        "selected_start_index": int(selected["index"]),
        "budget_rule": budget_rule,
        "total_evaluations_across_starts": total_evaluations,
        "status": report.result.status,
        "reason_code": report.result.reason_code,
        "evaluations": int(report.result.evaluations),
        "objective_chi2_observation_only": selected["obj"],
        "truth_temperature_eV": truth_te,
        "truth_density_m3": truth_ne,
        "estimated_temperature_eV": None if est_te is None else float(est_te),
        "estimated_density_m3": None if est_ne is None else float(est_ne),
        "temperature_relative_error": te_signed,
        "density_relative_error": ne_signed,
        "abs_temperature_relative_error": None if te_signed is None else abs(te_signed),
        "abs_density_relative_error": None if ne_signed is None else abs(ne_signed),
        "accuracy_pass": accuracy,
        "local_full_rank": full_rank,
        "reliability_verdict": report.reliability.verdict,
        "reliability_accepted": bool(report.accepted),
        "elapsed_s": elapsed,
    }
    return {"row": row, "candidates": candidates}


def _pixel_blind_checks(
    sample_rows: list[dict[str, str]],
    *,
    max_cases: int,
    workers: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if max_cases <= 0:
        return [], []
    npz_path = str(ATM03_RUN / "instrument_observations.npz")
    npz = np.load(npz_path, allow_pickle=False)
    aligned_index = {
        str(value): idx for idx, value in enumerate(npz["aligned_sample_ids"])
    }
    eedf_index = {str(value): idx for idx, value in enumerate(npz["eedf_sample_ids"])}
    tasks: list[dict[str, Any]] = []
    for row in sample_rows:
        if row["split"] != "blind":
            continue
        sample_id = row["sample_id"]
        if row["layer"] == "eedf_shape_public_ar1":
            if sample_id not in eedf_index:
                continue
            truth_te = float(row["reference_temperature_eV"])
            array_kind = "eedf"
            npz_index = eedf_index[sample_id]
        else:
            if sample_id not in aligned_index:
                continue
            truth_te = float(row["electron_temperature_eV"])
            array_kind = "aligned"
            npz_index = aligned_index[sample_id]
        tasks.append({
            "case_id": sample_id,
            "truth_layer": row["layer"],
            "truth_te": truth_te,
            "truth_ne": float(row["electron_density_m3"]),
            "array_kind": array_kind,
            "npz_index": npz_index,
            "npz_path": npz_path,
        })
        if len(tasks) >= max_cases:
            break
    if workers <= 1:
        results = [_run_pixel_blind_case(task) for task in tasks]
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(_run_pixel_blind_case, tasks))
    rows = [item["row"] for item in results]
    candidate_rows = [cand for item in results for cand in item["candidates"]]
    return rows, candidate_rows


def _new_holdout_rows_from_protocol() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    parameter_values = [
        (1.3, 2.0e16), (1.7, 2.0e16), (2.3, 2.0e16), (2.7, 2.0e16),
        (1.3, 2.0e17), (1.7, 2.0e17), (2.3, 2.0e17), (2.7, 2.0e17),
        (1.4, 5.0e16), (1.8, 5.0e16), (2.2, 5.0e16), (2.6, 5.0e16),
        (1.4, 4.0e17), (1.8, 4.0e17), (2.2, 4.0e17), (2.6, 4.0e17),
        (1.6, 8.0e16), (1.9, 8.0e16), (2.1, 8.0e16), (2.5, 8.0e16),
        (1.6, 3.0e17), (1.9, 3.0e17), (2.1, 3.0e17), (2.5, 3.0e17),
        (1.25, 4.0e16), (1.55, 4.0e16), (2.35, 4.0e16), (2.85, 4.0e16),
        (1.25, 1.2e17), (1.55, 1.2e17), (2.35, 1.2e17), (2.85, 1.2e17),
    ]
    candidates = []
    for idx, (te, ne) in enumerate(parameter_values):
        candidates.append({
            "sample_id": f"new-v021-candidate-{idx:03d}",
            "layer": "core_aligned_23state",
            "model_family": "aligned_23state_maxwellian",
            "distribution_family": "maxwellian_reference",
            "energy_gap_convention": "",
            "tbr_mode": "detailed_balance",
            "electron_temperature_eV": str(te),
            "electron_density_m3": str(ne),
            "total_argon_m3": "1e18",
            "neutral_argon_density_m3": "",
        })
    protocol = build_split_protocol(candidates, 20261223)
    blind = [
        row for row in candidates
        if protocol["sample_split"][row["sample_id"]] == "blind"
    ]
    return blind, protocol


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--pixel-cases", type=int, default=2)
    parser.add_argument("--pixel-workers", type=int, default=4)
    arguments = parser.parse_args()
    run_id = arguments.run_id or uuid4().hex[:12]
    if len(run_id) != 12 or any(ch not in "0123456789abcdef" for ch in run_id):
        raise ValueError("run_id must be 12 lowercase hexadecimal characters")
    output_dir = EVIDENCE_ROOT / "atm04-runs" / run_id
    if output_dir.exists():
        raise FileExistsError(f"ATM-04 run directory exists: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=False)
    started = time.perf_counter()
    sample_rows = list(csv.DictReader((ATM03_RUN / "sample_index.csv").open(encoding="utf-8")))
    blind_rows = [row for row in sample_rows if row["split"] == "blind"]
    model = LineVectorModel(n_ar=1.0e18)
    loaded = M2PublicSourceRepository.for_project_root(ROOT).load_public_inputs()
    dictionary = _build_dictionary(model)
    rows: list[dict[str, Any]] = []
    candidate_rows: list[dict[str, Any]] = []
    work_items: list[dict[str, Any]] = []
    for row in blind_rows:
        truth_te = float(
            row["reference_temperature_eV"]
            if row["layer"] == "eedf_shape_public_ar1"
            else row["electron_temperature_eV"]
        )
        truth_ne = float(row["electron_density_m3"])
        truth_vector, truth_model, regime = _truth_vector_for_case(row, model, loaded)
        work_items.append({
            "case_id": row["sample_id"],
            "dataset_version": "atm03-historical-full-v0.1.0",
            "split": "blind",
            "truth_vector": truth_vector,
            "truth_te": truth_te,
            "truth_ne": truth_ne,
            "truth_model": truth_model,
            "regime": regime,
        })
    new_blind, new_protocol = _new_holdout_rows_from_protocol()
    for row in new_blind:
        te = float(row["electron_temperature_eV"])
        ne = float(row["electron_density_m3"])
        work_items.append({
            "case_id": row["sample_id"],
            "dataset_version": "atm03r-split-v0.2.1",
            "split": "protocol_blind",
            "truth_vector": model.vector(te, ne),
            "truth_te": te,
            "truth_ne": ne,
            "truth_model": "aligned_23state_nominal",
            "regime": "nominal_matched",
        })
    for item in work_items:
        case_id = item["case_id"]
        observation_seed = 12000 + (
            int.from_bytes(hashlib.sha256(case_id.encode()).digest()[:4], "little") % 100000
        )
        observation, _ = noisy_line_observation(
            f"atm04-{case_id}", item["truth_vector"], model.wavelengths_nm,
            relative_sigma=0.01, seed=observation_seed,
            provenance={
                "origin": "paper01_atm04_line_proxy_observation",
                "dataset_version": item["dataset_version"],
                "split": item["split"],
            },
            include_noise=True,
        )
        for strategy in STRATEGIES:
            fit = _run_strategy(
                model, dictionary, observation, strategy,
                case_id=case_id, candidates_out=candidate_rows,
            )
            rows.append(_result_row(
                case_id=case_id, dataset_version=item["dataset_version"],
                split=item["split"], strategy=strategy,
                truth_temperature=item["truth_te"], truth_density=item["truth_ne"],
                truth_model=item["truth_model"], model_regime=item["regime"],
                observation=observation, fit=fit,
            ))
    write_csv_artifact(output_dir / "atm04_inversion_results.csv", rows)
    write_csv_artifact(output_dir / "multistart_candidates.csv", candidate_rows)
    pixel_spot, pixel_candidates = _pixel_blind_checks(
        sample_rows,
        max_cases=max(0, arguments.pixel_cases),
        workers=max(1, arguments.pixel_workers),
    )
    write_json_artifact(output_dir / "pixel_level_spot_checks.json", pixel_spot)
    if pixel_candidates:
        write_csv_artifact(output_dir / "pixel_level_candidates.csv", pixel_candidates)
    summary_rows = []
    for dataset_version, strategy in sorted({(r["dataset_version"], r["strategy"]) for r in rows}):
        subset = [
            r for r in rows
            if r["dataset_version"] == dataset_version and r["strategy"] == strategy
        ]
        classifications = Counter(r["classification"] for r in subset)
        summary_rows.append({
            "dataset_version": dataset_version,
            "strategy": strategy,
            "case_count": len(subset),
            "converged_count": sum(r["fit_status"] == "converged" for r in subset),
            "parameter_accuracy_pass_count": sum(bool(r["accuracy_pass"]) for r in subset),
            "converged_accurate_count": classifications.get("converged_accurate", 0),
            "reliability_accepted_count": sum(bool(r["reliability_accepted"]) for r in subset),
            "budget_exhausted_count": classifications.get("budget_exhausted", 0),
            "classification_counts": ";".join(
                f"{key}:{value}" for key, value in sorted(classifications.items())
            ),
        })
    write_csv_artifact(output_dir / "atm04_strategy_summary.csv", summary_rows)
    core_dict = [
        r for r in rows
        if r["dataset_version"].startswith("atm03-historical")
        and r["model_regime"] == "nominal_matched"
        and r["strategy"] == "per_start_multistart"
    ]
    elapsed = time.perf_counter() - started
    summary = {
        "milestone": "ATM-04",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "evidence_level": "E3",
        "protocol_version": new_protocol["protocol_version"],
        "historical_blind_case_count": len(blind_rows),
        "new_protocol_blind_case_count": len(new_blind),
        "strategy_row_count": len(rows),
        "strategy_summaries": summary_rows,
        "core_nominal_per_start_multistart": {
            "case_count": len(core_dict),
            "converged_count": sum(r["fit_status"] == "converged" for r in core_dict),
            "parameter_accuracy_pass_count": sum(bool(r["accuracy_pass"]) for r in core_dict),
            "converged_accurate_count": sum(
                r["classification"] == "converged_accurate" for r in core_dict
            ),
        },
        "pixel_level_case_count": len(pixel_spot),
        "pixel_level_converged_count": sum(
            row["status"] == "converged" for row in pixel_spot
        ),
        "pixel_level_accuracy_pass_count": sum(
            bool(row["accuracy_pass"]) for row in pixel_spot
        ),
        "pixel_level_reliability_accepted_count": sum(
            bool(row["reliability_accepted"]) for row in pixel_spot
        ),
        "pixel_level_by_layer": {
            layer: {
                "case_count": sum(row["truth_layer"] == layer for row in pixel_spot),
                "converged_count": sum(
                    row["truth_layer"] == layer and row["status"] == "converged"
                    for row in pixel_spot
                ),
                "accuracy_pass_count": sum(
                    row["truth_layer"] == layer and bool(row["accuracy_pass"])
                    for row in pixel_spot
                ),
                "reliability_accepted_count": sum(
                    row["truth_layer"] == layer and bool(row["reliability_accepted"])
                    for row in pixel_spot
                ),
            }
            for layer in sorted({row["truth_layer"] for row in pixel_spot})
        },
        "pixel_level_spot_checks": pixel_spot,
        "pixel_level_candidates_csv": (
            (output_dir / "pixel_level_candidates.csv").relative_to(ROOT).as_posix()
            if pixel_candidates else None
        ),
        "pixel_inversion_starts": [list(item) for item in PIXEL_STARTS],
        "pixel_max_evaluations_per_start": PIXEL_MAX_EVALUATIONS_PER_START,
        "full_pixel_recompute_completed": bool(
            len(pixel_spot) == len(blind_rows) and len(pixel_spot) > 0
        ),
        "remaining_full_pixel_cases": max(0, len(blind_rows) - len(pixel_spot)),
        "environment_note": (
            "Strategies are evaluated on 1% noisy 29-line proxy observations for all "
            "historical and protocol blind cases. Pixel-level recomputation uses the actual "
            "historical 128-pixel sampled counts (seed 101) for every requested historical "
            "blind case (all 26 when --pixel-cases 26): 3 independent deterministic starts "
            "with 160 evaluations each, nominal fit model, selection by observation "
            "chi-square only. The second historical noise realization (seed 102) is not "
            "included in this pixel-level checkpoint."
        ),
        "truth_isolation": (
            "All fit calls go through fit_line_vector which asserts clean observation "
            "provenance and audits every predictor physical call; selection of multistart "
            "candidates uses observation chi-square only, never truth."
        ),
        "total_elapsed_s": elapsed,
    }
    write_json_artifact(output_dir / "summary.json", summary)
    write_json_artifact(output_dir / "config.snapshot.json", {
        "run_id": run_id,
        "milestone": "ATM-04",
        "protocol_version": new_protocol["protocol_version"],
        "strategies": list(STRATEGIES),
        "bounds_temperature_eV": list(BOUNDS_TE),
        "bounds_density_m3": list(BOUNDS_NE),
        "accuracy_tolerance": [TOLERANCE_TE, TOLERANCE_NE],
        "pixel_cases_run": arguments.pixel_cases,
        "pixel_workers": arguments.pixel_workers,
        "pixel_inversion_starts": [list(item) for item in PIXEL_STARTS],
        "pixel_max_evaluations_per_start": PIXEL_MAX_EVALUATIONS_PER_START,
        "pixel_observation_source": "atm03_full_instrument_observations.npz sampled_counts_seed101",
        "evidence_level": "E3",
    })
    print(json.dumps({
        "milestone": "ATM-04",
        "run_id": run_id,
        "historical_blind": len(blind_rows),
        "new_protocol_blind": len(new_blind),
        "strategy_summaries": summary_rows,
        "core_per_start": summary["core_nominal_per_start_multistart"],
        "pixel_level_case_count": len(pixel_spot),
        "pixel_level_converged_count": summary["pixel_level_converged_count"],
        "full_pixel_recompute_completed": summary["full_pixel_recompute_completed"],
        "total_elapsed_s": elapsed,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

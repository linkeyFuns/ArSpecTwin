"""ATM-04 robust inversion strategies on all 26 historical blind + new holdout cases.

Uses the existing unified inference stack on 29-line radiance proxy observations;
preserves the 160-evaluation fixed-start baseline as an immutable control and
evaluates deterministic log multistart, dictionary-guided initialization and
staged-budget strategies. No test truth is passed to fit inputs.
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import json
import math
import time
from collections import Counter
from typing import Any
from uuid import uuid4

import numpy as np

from arspectwin.simulate.ar_coupled_theory import (
    ATM01Assumptions,
    atm01_line_table,
    build_atm01_dataset,
    solve_atm01_steady,
)
from arspectwin.simulate.m2_public_sources import M2PublicSourceRepository

try:
    from .paper01_common import (
        EVIDENCE_ROOT,
        ROOT,
        LineVectorModel,
        assert_truth_isolated,
            fit_line_vector,
        noisy_line_observation,
        public_line_vector,
        write_csv_artifact,
        write_json_artifact,
    )
except ImportError:
    from paper01_common import (
        EVIDENCE_ROOT,
        ROOT,
        LineVectorModel,
        assert_truth_isolated,
        fit_line_vector,
        noisy_line_observation,
        public_line_vector,
        write_csv_artifact,
        write_json_artifact,
    )

ATM03_RUN = ROOT / "outputs" / "atm03-aligned-theory-full-v0.1.0" / "runs" / "5df7a0ef05d8"
BOUNDS_TE = (1.0, 4.5)
BOUNDS_NE = (1.0e15, 1.0e22)
TOLERANCE_TE = 0.05
TOLERANCE_NE = 0.10


def _truth_aligned_vector(row: dict[str, str], ids: tuple[str, ...]) -> np.ndarray:
    if row["layer"] == "core_aligned_23state":
        assumptions = ATM01Assumptions().validated()
    else:
        assumptions = dataclasses.replace(
            ATM01Assumptions().validated(),
            ionization_scale=float(row["ionization_scale"]),
            stepwise_ionization_scale=1.0,
            tbr_mode=str(row["tbr_mode"]),
            tbr_scale=float(row["tbr_scale"]),
        ).validated()
    dataset = build_atm01_dataset(assumptions)
    steady = solve_atm01_steady(
        dataset,
        electron_temperature_eV=float(row["electron_temperature_eV"]),
        electron_density_m3=float(row["electron_density_m3"]),
        total_argon_m3=float(row["total_argon_m3"]),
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
    row: dict[str, str], model: LineVectorModel, loaded: Any,
) -> tuple[np.ndarray, str]:
    if row["layer"] == "eedf_shape_public_ar1":
        vector = public_line_vector(
            loaded,
            distribution_family=str(row["distribution_family"]),
            energy_gap_convention=str(row["energy_gap_convention"]),
            reference_temperature_eV=float(row["reference_temperature_eV"]),
            electron_density_m3=float(row["electron_density_m3"]),
            neutral_argon_density_m3=float(row["neutral_argon_density_m3"]),
        )
        return vector, "public_ar1_15state_eedf"
    vector = _truth_aligned_vector(row, model.ids)
    truth_model = (
        "aligned_23state_nominal"
        if row["layer"] == "core_aligned_23state" else "aligned_23state_charge_sensitivity"
    )
    return vector, truth_model


def _dictionary_initial(
    observation_log: np.ndarray,
    dictionary: list[dict[str, Any]],
) -> tuple[float, float]:
    distances = [
        float(np.linalg.norm(observation_log - item["log_vector"]))
        for item in dictionary
    ]
    best = int(np.argmin(distances))
    return float(dictionary[best]["te"]), float(dictionary[best]["ne"])


def _build_dictionary(model: LineVectorModel) -> list[dict[str, Any]]:
    te_values = np.linspace(1.0, 4.0, 4)
    ne_values = np.geomspace(1.0e16, 1.0e20, 5)
    dictionary: list[dict[str, Any]] = []
    for te in te_values:
        for ne in ne_values:
            vector = model.vector(float(te), float(ne))
            dictionary.append({
                "te": float(te),
                "ne": float(ne),
                "log_vector": np.log(np.maximum(vector, 1.0e-300)),
            })
    return dictionary


def _classify(
    fit: dict[str, Any],
    truth_temperature: float,
    truth_density: float,
    *,
    truth_model: str,
) -> tuple[str, float | None, float | None]:
    result = fit["result"]
    est_te = fit["estimated_temperature_eV"]
    est_ne = fit["estimated_density_m3"]
    te_err = None if est_te is None else abs(est_te - truth_temperature) / truth_temperature
    ne_err = None if est_ne is None else abs(est_ne - truth_density) / truth_density
    if result.status != "converged":
        if result.reason_code == "fit_budget_exhausted":
            return "budget_exhausted", te_err, ne_err
        return "optimizer_failed", te_err, ne_err
    if not fit["identifiability"].is_locally_full_rank:
        return "rank_deficient", te_err, ne_err
    if est_te is None or est_ne is None:
        return "missing_estimate", te_err, ne_err
    at_te_bound = (
        abs(est_te - BOUNDS_TE[0]) <= BOUNDS_TE[0] * 1.0e-5
        or abs(est_te - BOUNDS_TE[1]) <= BOUNDS_TE[1] * 1.0e-5
    )
    at_ne_bound = (
        abs(est_ne - BOUNDS_NE[0]) <= BOUNDS_NE[0] * 1.0e-5
        or abs(est_ne - BOUNDS_NE[1]) <= BOUNDS_NE[1] * 1.0e-5
    )
    if at_te_bound or at_ne_bound:
        return "boundary_solution", te_err, ne_err
    if truth_model != "aligned_23state_nominal":
        return "model_mismatch", te_err, ne_err
    if (
        te_err is not None and ne_err is not None
        and te_err <= TOLERANCE_TE and ne_err <= TOLERANCE_NE
    ):
        return "converged_accurate", te_err, ne_err
    return "converged_biased", te_err, ne_err


def _run_strategy(
    model: LineVectorModel,
    dictionary: list[dict[str, Any]],
    observation: Any,
    strategy: str,
    *,
    case_id: str,
) -> dict[str, Any]:
    if strategy == "baseline_160":
        fit = fit_line_vector(
            model, observation, problem_id=f"atm04-{case_id}-{strategy}",
            bounds_te=BOUNDS_TE, bounds_ne=BOUNDS_NE,
            max_evaluations=160, relative_tolerance=1.0e-3, method="wls",
        )
        fit["total_evaluations"] = int(fit["result"].evaluations)
        return fit
    if strategy == "multistart_log":
        starts = ((1.25, 3.0e16), (3.0, 3.0e18), (2.0, 5.0e19))
        fit = fit_line_vector(
            model, observation, problem_id=f"atm04-{case_id}-{strategy}",
            bounds_te=BOUNDS_TE, bounds_ne=BOUNDS_NE,
            additional_starts=starts, max_evaluations=480,
            relative_tolerance=1.0e-3, method="wls",
        )
        fit["total_evaluations"] = int(fit["result"].evaluations)
        return fit
    if strategy == "dictionary_guided":
        log_values = np.log(np.maximum(np.asarray(observation.values), 1.0e-300))
        init_te, init_ne = _dictionary_initial(log_values, dictionary)
        fit = fit_line_vector(
            model, observation, problem_id=f"atm04-{case_id}-{strategy}",
            bounds_te=BOUNDS_TE, bounds_ne=BOUNDS_NE,
            initial_te=init_te, initial_ne=init_ne,
            max_evaluations=240, relative_tolerance=1.0e-3, method="wls",
        )
        fit["total_evaluations"] = int(fit["result"].evaluations)
        fit["initial_from_dictionary_te"] = init_te
        fit["initial_from_dictionary_ne"] = init_ne
        return fit
    if strategy == "staged_budget":
        first = fit_line_vector(
            model, observation, problem_id=f"atm04-{case_id}-{strategy}-stage1",
            bounds_te=BOUNDS_TE, bounds_ne=BOUNDS_NE,
            max_evaluations=60, relative_tolerance=1.0e-3, method="wls",
        )
        if first["result"].status == "converged":
            first["total_evaluations"] = int(first["result"].evaluations)
            first["staged_stage"] = "stage1_60"
            return first
        log_values = np.log(np.maximum(np.asarray(observation.values), 1.0e-300))
        init_te, init_ne = _dictionary_initial(log_values, dictionary)
        second = fit_line_vector(
            model, observation, problem_id=f"atm04-{case_id}-{strategy}-stage2",
            bounds_te=BOUNDS_TE, bounds_ne=BOUNDS_NE,
            initial_te=init_te, initial_ne=init_ne,
            max_evaluations=240, relative_tolerance=1.0e-3, method="wls",
        )
        second["total_evaluations"] = (
            int(first["result"].evaluations) + int(second["result"].evaluations)
        )
        second["staged_stage"] = "stage2_dictionary_160"
        return second
    raise ValueError(f"unknown strategy: {strategy}")


def _write_result_row(
    *,
    case_id: str,
    dataset_version: str,
    split: str,
    strategy: str,
    truth_temperature: float,
    truth_density: float,
    truth_model: str,
    fit: dict[str, Any],
) -> dict[str, Any]:
    classification, te_err, ne_err = _classify(
        fit, truth_temperature, truth_density, truth_model=truth_model,
    )
    result = fit["result"]
    origin = (
        "estimated_solution"
        if result.status == "converged" and fit["estimated_temperature_eV"] is not None
        else "initial_point_after_nonconvergence"
    )
    return {
        "case_id": case_id,
        "dataset_version": dataset_version,
        "split": split,
        "strategy": strategy,
        "truth_model": truth_model,
        "fit_model": "aligned_23state_nominal",
        "truth_temperature_eV": truth_temperature,
        "truth_density_m3": truth_density,
        "fit_status": result.status,
        "reason_code": result.reason_code,
        "evaluations": int(fit.get("total_evaluations", result.evaluations)),
        "estimated_temperature_eV": fit["estimated_temperature_eV"],
        "estimated_density_m3": fit["estimated_density_m3"],
        "temperature_relative_error": te_err,
        "density_relative_error": ne_err,
        "identifiability_evaluation_point": fit["evaluation_physical"],
        "evaluation_point_origin": origin,
        "local_full_rank": bool(fit["identifiability"].is_locally_full_rank),
        "condition_number": float(fit["identifiability"].condition_number)
        if math.isfinite(float(fit["identifiability"].condition_number)) else None,
        "reliability_verdict": fit["reliability"].verdict,
        "reliability_accepted": bool(
            result.status == "converged"
            and fit["reliability"].verdict == "reliable_under_model_assumptions"
            and fit["identifiability"].is_locally_full_rank
        ),
        "classification": classification,
        "accuracy_pass": bool(
            te_err is not None and ne_err is not None
            and te_err <= TOLERANCE_TE and ne_err <= TOLERANCE_NE
        ),
        "staged_stage": fit.get("staged_stage", ""),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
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
    if len(blind_rows) != 26:
        raise ValueError(f"expected 26 historical blind rows, got {len(blind_rows)}")
    model = LineVectorModel(n_ar=1.0e18)
    loaded = M2PublicSourceRepository.for_project_root(ROOT).load_public_inputs()
    dictionary = _build_dictionary(model)
    strategies = ("baseline_160", "multistart_log", "dictionary_guided", "staged_budget")
    rows: list[dict[str, Any]] = []
    for row_index, row in enumerate(blind_rows):
        truth_te = float(
            row["reference_temperature_eV"]
            if row["layer"] == "eedf_shape_public_ar1"
            else row["electron_temperature_eV"]
        )
        truth_ne = float(row["electron_density_m3"])
        truth_vector, truth_model = _truth_vector_for_case(row, model, loaded)
        provenance = {
            "origin": "paper01_atm04_line_proxy",
            "dataset_version": "atm03-historical-full-v0.1.0",
            "split": "blind",
        }
        observation, _ = noisy_line_observation(
            f"atm04-{row['sample_id']}",
            truth_vector,
            model.wavelengths_nm,
            relative_sigma=0.01,
            seed=5000 + row_index,
            provenance=provenance,
            include_noise=False,
        )
        fit_payload_audit = {
            "observation_values_shape": list(np.asarray(observation.values).shape),
            "initial_temperature_eV": 2.0,
            "initial_density_m3": 1.0e17,
            "bounds": {"temperature_eV": BOUNDS_TE, "density_m3": BOUNDS_NE},
            "dictionary_size": len(dictionary),
        }
        assert_truth_isolated(fit_payload_audit)
        for strategy in strategies:
            fit = _run_strategy(
                model, dictionary, observation, strategy, case_id=row["sample_id"],
            )
            result_row = _write_result_row(
                case_id=row["sample_id"],
                dataset_version="atm03-historical-full-v0.1.0",
                split="blind",
                strategy=strategy,
                truth_temperature=truth_te,
                truth_density=truth_ne,
                truth_model=truth_model,
                fit=fit,
            )
            rows.append(result_row)
            print(
                f"[ATM04 {row['sample_id']} {strategy}] {result_row['classification']} "
                f"evals={result_row['evaluations']} "
                f"te_rel={result_row['temperature_relative_error']} "
                f"ne_rel={result_row['density_relative_error']}",
                flush=True,
            )
    # New protocol independent held-out synthetic cases (not in historical 144).
    new_parameter_points = (
        (1.2, 2.0e16), (1.7, 8.0e16), (2.4, 1.5e17), (2.9, 4.0e17),
        (1.4, 5.0e16), (2.1, 2.5e17),
    )
    new_rows: list[dict[str, Any]] = []
    for point_index, (te, ne) in enumerate(new_parameter_points):
        case_id = f"heldout-v0p2-{point_index + 1:02d}"
        truth_vector = model.vector(te, ne)
        observation, _ = noisy_line_observation(
            f"atm04-{case_id}",
            truth_vector,
            model.wavelengths_nm,
            relative_sigma=0.01,
            seed=7000 + point_index,
            provenance={
                "origin": "paper01_atm04_heldout_line_proxy",
                "dataset_version": "atm03r-split-v0.2.0",
                "split": "blind_holdout",
            },
            include_noise=False,
        )
        assert_truth_isolated({
            "observation_values_shape": list(np.asarray(observation.values).shape),
            "initial_temperature_eV": 2.0,
            "initial_density_m3": 1.0e17,
            "bounds": {"temperature_eV": BOUNDS_TE, "density_m3": BOUNDS_NE},
        })
        for strategy in strategies:
            fit = _run_strategy(
                model, dictionary, observation, strategy, case_id=case_id,
            )
            result_row = _write_result_row(
                case_id=case_id,
                dataset_version="atm03r-split-v0.2.0",
                split="blind_holdout",
                strategy=strategy,
                truth_temperature=te,
                truth_density=ne,
                truth_model="aligned_23state_nominal",
                fit=fit,
            )
            new_rows.append(result_row)
    rows.extend(new_rows)
    write_csv_artifact(output_dir / "atm04_inversion_results.csv", rows)
    summary_rows: list[dict[str, Any]] = []
    summary_keys = sorted({(r["dataset_version"], r["strategy"]) for r in rows})
    for dataset_version, strategy in summary_keys:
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
            "accurate_count": sum(bool(r["accuracy_pass"]) for r in subset),
            "reliability_accepted_count": sum(bool(r["reliability_accepted"]) for r in subset),
            "classification_counts": ";".join(
                f"{key}:{value}" for key, value in sorted(classifications.items())
            ),
        })
    write_csv_artifact(output_dir / "atm04_strategy_summary.csv", summary_rows)
    elapsed = time.perf_counter() - started
    same_model_core = [
        r for r in rows
        if r["dataset_version"] == "atm03-historical-full-v0.1.0"
        and r["truth_model"] == "aligned_23state_nominal"
        and r["strategy"] == "dictionary_guided"
    ]
    summary = {
        "milestone": "ATM-04",
        "run_id": run_id,
        "output_root": str(output_dir.relative_to(ROOT)),
        "evidence_level": "E3",
        "historical_blind_case_count": len(blind_rows),
        "new_holdout_case_count": len(new_parameter_points),
        "strategy_row_count": len(rows),
        "strategy_summaries": summary_rows,
        "core_same_model_dictionary_guided": {
            "case_count": len(same_model_core),
            "converged_count": sum(r["fit_status"] == "converged" for r in same_model_core),
            "accurate_count": sum(bool(r["accuracy_pass"]) for r in same_model_core),
        },
        "environment_note": (
            "Observations are 29-line radiance proxies built from existing aligned/public "
            "models for all 26 historical blind cases and 6 new held-out cases; full "
            "128-pixel historical-instrument recomputation remains a compute checkpoint."
        ),
        "total_elapsed_s": elapsed,
    }
    write_json_artifact(output_dir / "summary.json", summary)
    write_json_artifact(output_dir / "config.snapshot.json", {
        "run_id": run_id,
        "milestone": "ATM-04",
        "strategies": list(strategies),
        "bounds_temperature_eV": list(BOUNDS_TE),
        "bounds_density_m3": list(BOUNDS_NE),
        "historical_run": str(ATM03_RUN.relative_to(ROOT)),
        "evidence_level": "E3",
    })
    print(json.dumps({
        "milestone": "ATM-04",
        "run_id": run_id,
        "output_root": str(output_dir.relative_to(ROOT)),
        "row_count": len(rows),
        "strategy_summaries": summary_rows,
        "total_elapsed_s": elapsed,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

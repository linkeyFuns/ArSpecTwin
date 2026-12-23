"""P1-03 controlled single-factor inversion matrix (E3 synthetic).

Isolates rate, neutral-density, EEDF-shape and gap-convention mismatches on
line-integrated radiance vectors using the existing unified inference stack.
Public 15-state EEDF truth/fit comparisons keep atomic topology, cross-section
source, neutral/electron density and energy-gap convention fixed; changing the
declared EEDF family changes the distribution-integrated mean collision rates
endogenously, so the comparison isolates the declared distribution family.
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import hashlib
import json
import math
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

import numpy as np
import yaml

from arspectwin.identifiability.scene_identifiability import (
    analyze_local_identifiability,
)
from arspectwin.infer.mismatch_diagnostics import assess_diagnostic_reliability
from arspectwin.infer.unified_problem import (
    BoundInferenceProblem,
    DiagnosticObservation,
    ForwardModelIdentity,
    InferenceProblem,
    ParameterSpec,
    solve_inference_problem,
)
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.ar_coupled_theory import (
    ATM01Assumptions,
    atm01_line_table,
    atm01_model_identity,
    build_atm01_dataset,
    solve_atm01_steady,
)
from arspectwin.simulate.ar_eedf_theory import (
    build_atm02_distributions,
    run_public_15state_eedf_case,
)
from arspectwin.simulate.m2_public_sources import M2PublicSourceRepository

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = (
    ROOT / "configs" / "p1" / "p1_single_factor_inversion_v0.1.0.yaml"
)
OUTPUT_BASE = ROOT / "outputs" / "p1-single-factor-inversion-v0.1.0"


def _load_config(path: Path) -> dict[str, Any]:
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("evidence_level") != "E3":
        raise ValueError("P1 single-factor config must be a mapping declaring E3")
    return payload


def _finite_text(name: str, value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (bool, np.bool_)):
        return "true" if bool(value) else "false"
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        number = float(value)
        if not math.isfinite(number):
            raise ValueError(f"non-finite CSV value {name}: {number}")
        return repr(number)
    return str(value)


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        raise ValueError(f"empty CSV rejected: {path}")
    columns = list(rows[0])
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(columns)
        for row in rows:
            writer.writerow([_finite_text(key, row[key]) for key in columns])


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
        + "\n",
        encoding="utf-8",
        newline="\n",
    )


def build_line_observation(
    *,
    observation_id: str,
    wavelength_nm: np.ndarray,
    values: np.ndarray,
    relative_sigma: float,
    source_provenance: dict[str, str],
) -> DiagnosticObservation:
    wavelengths = np.asarray(wavelength_nm, dtype=np.float64)
    line_values = np.asarray(values, dtype=np.float64)
    if (
        wavelengths.ndim != 1
        or line_values.shape != wavelengths.shape
        or wavelengths.size < 2
        or not np.all(np.isfinite(wavelengths))
        or np.any(np.diff(wavelengths) <= 0.0)
        or not np.all(np.isfinite(line_values))
        or np.any(line_values < 0.0)
    ):
        raise ValueError("line observation requires increasing wavelengths and nonnegative values")
    if not math.isfinite(relative_sigma) or relative_sigma <= 0.0:
        raise ValueError("relative_sigma must be positive and finite")
    coordinate_m = wavelengths * 1e-9
    edges = np.empty(coordinate_m.size + 1, dtype=np.float64)
    edges[0] = coordinate_m[0] * 0.99
    edges[-1] = coordinate_m[-1] * 1.01
    edges[1:-1] = 0.5 * (coordinate_m[:-1] + coordinate_m[1:])
    floor = max(float(np.max(line_values)) * 1.0e-6, 1.0e-300)
    sigma = relative_sigma * np.maximum(line_values, floor)
    channel_descriptor = (
        f"p1-03-line-proxy|sigma={relative_sigma:.12g}|"
        + ",".join(f"{float(value):.12g}" for value in wavelengths)
    )
    return DiagnosticObservation(
        observation_id=observation_id,
        observation_kind="array_pixels",
        wavelength_medium=WavelengthMedium.VACUUM,
        coordinate_m=coordinate_m,
        coordinate_edges_m=edges,
        values=line_values,
        raw_counts=None,
        valid_mask=np.ones(coordinate_m.shape, dtype=np.bool_),
        saturated_mask=None,
        bad_channel_mask=None,
        variance=sigma * sigma,
        data_semantics="calibrated_radiance",
        data_origin="synthetic_simulation",
        evidence_level="E3",
        instrument_config_sha256="sha256:" + hashlib.sha256(
            channel_descriptor.encode()
        ).hexdigest(),
        source_provenance=dict(source_provenance),
    )


def _assumptions(name: str) -> ATM01Assumptions:
    if name == "nominal":
        return ATM01Assumptions().validated()
    if name == "rate_high":
        return dataclasses.replace(
            ATM01Assumptions(),
            ionization_scale=3.0,
            stepwise_ionization_scale=3.0,
            tbr_mode="independent_scale",
            tbr_scale=10.0,
        ).validated()
    if name == "rate_low":
        return dataclasses.replace(
            ATM01Assumptions(),
            ionization_scale=0.3,
        ).validated()
    raise ValueError(f"unknown aligned assumption set: {name}")


def aligned_line_observation(
    config: dict[str, Any],
    truth_cfg: dict[str, Any],
) -> tuple[np.ndarray, np.ndarray, list[str], dict[str, str]]:
    reference = config["reference_case"]
    te = float(reference["electron_temperature_eV"])
    ne = float(reference["electron_density_m3"])
    los = float(reference["line_of_sight_m"])
    dataset_truth = build_atm01_dataset(_assumptions(str(truth_cfg["assumptions"])))
    n_ar_truth = float(truth_cfg["total_argon_m3"])
    steady = solve_atm01_steady(
        dataset_truth,
        electron_temperature_eV=te,
        electron_density_m3=ne,
        total_argon_m3=n_ar_truth,
    )
    table = atm01_line_table(
        dataset_truth, steady.state_ids, steady.population_m3, line_of_sight_m=los,
    )
    visible = [
        row for row in table
        if row["species"] == "ArI"
        and "resonance_escape" not in str(row["transition_id"])
        and 300.0 <= float(row["wavelength_nm"]) <= 1200.0
    ]
    visible.sort(key=lambda row: float(row["wavelength_nm"]))
    wavelengths = np.asarray(
        [float(row["wavelength_nm"]) for row in visible], dtype=np.float64,
    )
    values = np.asarray(
        [float(row["integrated_line_radiance_W_m2_sr"]) for row in visible],
        dtype=np.float64,
    )
    ids = [str(row["transition_id"]) for row in visible]
    provenance = {
        "model": "aligned_23state_line_integrated_proxy",
        "assumptions": str(truth_cfg["assumptions"]),
        "total_argon_m3": str(n_ar_truth),
        "data_semantics_proxy": "calibrated_radiance_line_array",
    }
    return wavelengths, values, ids, provenance


def aligned_predictor(
    config: dict[str, Any],
    fit_cfg: dict[str, Any],
    ordered_ids: list[str],
) -> Any:
    reference = config["reference_case"]
    los = float(reference["line_of_sight_m"])
    dataset_fit = build_atm01_dataset(_assumptions(str(fit_cfg["assumptions"])))
    n_ar_fit = float(fit_cfg["total_argon_m3"])

    def predict(physical: dict[str, float]) -> np.ndarray:
        te = float(physical["electron_temperature_eV"])
        ne = float(physical["electron_density_m3"])
        steady = solve_atm01_steady(
            dataset_fit,
            electron_temperature_eV=te,
            electron_density_m3=ne,
            total_argon_m3=n_ar_fit,
        )
        table = atm01_line_table(
            dataset_fit, steady.state_ids, steady.population_m3, line_of_sight_m=los,
        )
        mapping = {
            str(row["transition_id"]): float(row["integrated_line_radiance_W_m2_sr"])
            for row in table
        }
        return np.asarray([mapping[item] for item in ordered_ids], dtype=np.float64)

    return predict


def _public_lines(
    loaded: Any,
    *,
    distribution_family: str,
    energy_gap_convention: str,
    reference_temperature_eV: float,
    electron_density_m3: float,
    neutral_argon_density_m3: float,
    case_id: str,
) -> dict[str, float]:
    specs = build_atm02_distributions(reference_temperature_eV)
    distribution = next(item for item in specs if item.name == distribution_family)
    case = run_public_15state_eedf_case(
        loaded,
        distribution.distribution,
        distribution_name=distribution.name,
        case_id=case_id,
        energy_gap_convention=energy_gap_convention,  # type: ignore[arg-type]
        electron_density_m3=electron_density_m3,
        neutral_argon_density_m3=neutral_argon_density_m3,
        line_of_sight_m=0.05,
        wavelength_medium=WavelengthMedium.VACUUM,
        source_bounds_m=(650.0e-9, 1200.0e-9),
        sampling_fwhm_m=0.10e-9,
        intrinsic_gaussian_sigma_pm=20.0,
        source_grid_points=101,
    )
    return {str(key): float(value) for key, value in case.line_radiance_by_transition.items()}


def _public_ordered_ids(
    loaded: Any, available_ids: set[str],
) -> tuple[list[str], np.ndarray]:
    transitions = [
        item for item in loaded.atomic_loaded.snapshot.transitions
        if item.transition_id in available_ids
    ]
    transitions.sort(key=lambda item: float(item.wavelength_nm))
    ids = [str(item.transition_id) for item in transitions]
    wavelengths = np.asarray(
        [float(item.wavelength_nm) for item in transitions], dtype=np.float64,
    )
    return ids, wavelengths


def public_predictor(
    config: dict[str, Any],
    loaded: Any,
    *,
    distribution_family: str,
    energy_gap_convention: str,
    ordered_ids: list[str],
) -> Any:
    reference = config["reference_case"]
    n_ar = float(reference["total_argon_m3"])

    def predict(physical: dict[str, float]) -> np.ndarray:
        te_ref = float(physical["reference_temperature_eV"])
        ne = float(physical["electron_density_m3"])
        line_map = _public_lines(
            loaded,
            distribution_family=distribution_family,
            energy_gap_convention=energy_gap_convention,
            reference_temperature_eV=te_ref,
            electron_density_m3=ne,
            neutral_argon_density_m3=n_ar,
            case_id="p1-03-public-fit-predict",
        )
        return np.asarray([line_map[item] for item in ordered_ids], dtype=np.float64)

    return predict


def _solve_case(
    *,
    case_id: str,
    factor: str,
    truth_model: str,
    fit_model: str,
    observation: DiagnosticObservation,
    predictor: Any,
    temperature_parameter: str,
    truth_temperature: float,
    truth_density: float,
    initial_temperature: float,
    initial_density: float,
    temperature_bounds: tuple[float, float],
    density_bounds: tuple[float, float],
    max_evaluations: int,
    relative_tolerance: float,
    model_family: str,
    source_hash: str,
) -> dict[str, Any]:
    te_spec = ParameterSpec(
        name=temperature_parameter,
        unit="eV",
        role="free",
        value=float(np.clip(
            initial_temperature,
            temperature_bounds[0] * 1.001,
            temperature_bounds[1] * 0.999,
        )),
        lower=temperature_bounds[0],
        upper=temperature_bounds[1],
        transform="log",
        scale=1.0,
    )
    ne_spec = ParameterSpec(
        name="electron_density_m3",
        unit="m-3",
        role="free",
        value=float(np.clip(
            initial_density,
            density_bounds[0] * 1.001,
            density_bounds[1] * 0.999,
        )),
        lower=density_bounds[0],
        upper=density_bounds[1],
        transform="log",
        scale=1.0,
    )
    problem = InferenceProblem(
        problem_id=f"p1-03-{case_id}",
        forward_model=ForwardModelIdentity(
            model_id=f"p1-03-{fit_model}",
            model_family=model_family,  # type: ignore[arg-type]
            population_model="line_integrated_cr_proxy",
            transfer_mode="optically_thin",
            source_hashes={"model_identity": source_hash},
            review_status="simulation_assumption_only",
        ),
        parameters=(te_spec, ne_spec),
        likelihood="gaussian_wls",
        optimizer="trf_wls_multistart",
        max_evaluations=max_evaluations,
        relative_solution_tolerance=relative_tolerance,
        evidence_level="E3",
    )
    bound = BoundInferenceProblem(
        problem=problem,
        observation=observation,
        forward_predictor=predictor,
    )
    started = time.perf_counter()
    result = solve_inference_problem(bound)
    elapsed = time.perf_counter() - started
    if result.estimated_physical is not None:
        evaluation = {
            temperature_parameter: float(result.estimated_physical[temperature_parameter]),
            "electron_density_m3": float(result.estimated_physical["electron_density_m3"]),
        }
    else:
        evaluation = {
            temperature_parameter: float(te_spec.value),
            "electron_density_m3": float(ne_spec.value),
        }
    identifiability = analyze_local_identifiability(
        bound,
        evaluation_physical=evaluation,
        relative_steps=1.0e-4,
        relative_threshold=1.0e-8,
    )
    reliability = assess_diagnostic_reliability(
        result, is_locally_full_rank=identifiability.is_locally_full_rank,
    )
    estimated = result.estimated_physical or {}
    est_te = (
        None if temperature_parameter not in estimated
        else float(estimated[temperature_parameter])
    )
    est_ne = (
        None if "electron_density_m3" not in estimated
        else float(estimated["electron_density_m3"])
    )
    engine_accepted = bool(
        result.status == "converged"
        and est_te is not None
        and est_ne is not None
        and reliability.verdict == "reliable_under_model_assumptions"
        and identifiability.is_locally_full_rank
    )
    return {
        "case_id": case_id,
        "factor": factor,
        "truth_model": truth_model,
        "fit_model": fit_model,
        "truth_temperature_parameter": temperature_parameter,
        "truth_temperature_eV": truth_temperature,
        "truth_density_m3": truth_density,
        "initial_temperature_eV": float(te_spec.value),
        "initial_density_m3": float(ne_spec.value),
        "status": result.status,
        "reason_code": result.reason_code,
        "evaluations": int(result.evaluations),
        "estimated_temperature_eV": est_te,
        "estimated_density_m3": est_ne,
        "temperature_relative_error": (
            None if est_te is None else abs(est_te - truth_temperature) / truth_temperature
        ),
        "density_relative_error": (
            None if est_ne is None else abs(est_ne - truth_density) / truth_density
        ),
        "temperature_bias_direction": (
            None if est_te is None
            else "over" if est_te > truth_temperature else "under"
        ),
        "density_bias_direction": (
            None if est_ne is None
            else "over" if est_ne > truth_density else "under"
        ),
        "local_full_rank": bool(identifiability.is_locally_full_rank),
        "data_effective_rank": int(identifiability.data_effective_rank),
        "condition_number": float(identifiability.condition_number)
        if math.isfinite(float(identifiability.condition_number)) else None,
        "reliability_verdict": reliability.verdict,
        "rejection_reasons": ";".join(reliability.rejection_reasons),
        "caution_reasons": ";".join(reliability.caution_reasons),
        "engine_accepted": engine_accepted,
        "reduced_statistic": result.reduced_statistic,
        "elapsed_s": elapsed,
    }


def _public_binding_identity(loaded: Any) -> str:
    payload = [
        {
            "role": str(item.role),
            "path": str(item.path),
            "sha256": str(item.sha256),
        }
        for item in loaded.source_bindings
    ]
    return "sha256:" + hashlib.sha256(
        json.dumps(payload, sort_keys=True).encode()
    ).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--run-id", default=None)
    arguments = parser.parse_args()
    run_id = arguments.run_id or uuid4().hex[:12]
    if len(run_id) != 12 or any(ch not in "0123456789abcdef" for ch in run_id):
        raise ValueError("run_id must be 12 lowercase hexadecimal characters")
    output_dir = OUTPUT_BASE / "runs" / run_id
    if output_dir.exists():
        raise FileExistsError(f"P1 single-factor run directory exists: {output_dir}")
    config_path = arguments.config.resolve()
    config = _load_config(config_path)
    output_dir.mkdir(parents=True, exist_ok=False)
    started = time.perf_counter()
    reference = config["reference_case"]
    te0 = float(reference["electron_temperature_eV"])
    ne0 = float(reference["electron_density_m3"])
    relative_sigma = float(reference["relative_observation_sigma"])
    max_evaluations = int(reference["max_evaluations"])
    tolerance = float(reference["relative_solution_tolerance"])
    bounds = config["bounds"]
    rows: list[dict[str, Any]] = []
    for case in config["aligned_cases"]:
        wavelengths, values, ordered_ids, provenance = aligned_line_observation(
            config, case["truth"],
        )
        observation = build_line_observation(
            observation_id=f"p1-03-{case['case_id']}-obs",
            wavelength_nm=wavelengths,
            values=values,
            relative_sigma=relative_sigma,
            source_provenance=provenance,
        )
        predictor = aligned_predictor(config, case["fit"], ordered_ids)
        fit_identity = atm01_model_identity(
            build_atm01_dataset(_assumptions(str(case["fit"]["assumptions"])))
        )
        row = _solve_case(
            case_id=str(case["case_id"]),
            factor=str(case["factor"]),
            truth_model=f"aligned_23state_{case['truth']['assumptions']}_nAr{case['truth']['total_argon_m3']}",
            fit_model=f"aligned_23state_{case['fit']['assumptions']}_nAr{case['fit']['total_argon_m3']}",
            observation=observation,
            predictor=predictor,
            temperature_parameter="electron_temperature_eV",
            truth_temperature=te0,
            truth_density=ne0,
            initial_temperature=2.0,
            initial_density=1.0e17,
            temperature_bounds=(
                float(bounds["aligned"]["temperature_eV"][0]),
                float(bounds["aligned"]["temperature_eV"][1]),
            ),
            density_bounds=(
                float(bounds["aligned"]["density_m3"][0]),
                float(bounds["aligned"]["density_m3"][1]),
            ),
            max_evaluations=max_evaluations,
            relative_tolerance=tolerance,
            model_family="custom",
            source_hash=fit_identity,
        )
        rows.append(row)
        print(f"[{row['case_id']}] {row['status']} evals={row['evaluations']} "
              f"te_rel={row['temperature_relative_error']} ne_rel={row['density_relative_error']} "
              f"verdict={row['reliability_verdict']}", flush=True)
    loaded = M2PublicSourceRepository.for_project_root(ROOT).load_public_inputs()
    public_truth_maps: dict[str, dict[str, float]] = {}
    for case in config["public_15state_cases"]:
        line_map = _public_lines(
            loaded,
            distribution_family=str(case["truth_distribution_family"]),
            energy_gap_convention=str(case["truth_energy_gap_convention"]),
            reference_temperature_eV=te0,
            electron_density_m3=ne0,
            neutral_argon_density_m3=float(reference["total_argon_m3"]),
            case_id=f"p1-03-{case['case_id']}-truth",
        )
        public_truth_maps[str(case["case_id"])] = line_map
    public_identity = _public_binding_identity(loaded)
    baseline_ids, baseline_wavelengths = _public_ordered_ids(
        loaded, set(public_truth_maps[str(config["public_15state_cases"][0]["case_id"])]),
    )
    for case in config["public_15state_cases"]:
        line_map = public_truth_maps[str(case["case_id"])]
        values = np.asarray([line_map[item] for item in baseline_ids], dtype=np.float64)
        provenance = {
            "model": "public_ar1_15state_eedf_line_integrated_proxy",
            "truth_distribution_family": str(case["truth_distribution_family"]),
            "truth_energy_gap_convention": str(case["truth_energy_gap_convention"]),
            "neutral_argon_density_m3": str(reference["total_argon_m3"]),
        }
        observation = build_line_observation(
            observation_id=f"p1-03-{case['case_id']}-obs",
            wavelength_nm=baseline_wavelengths,
            values=values,
            relative_sigma=relative_sigma,
            source_provenance=provenance,
        )
        predictor = public_predictor(
            config,
            loaded,
            distribution_family=str(case["fit_distribution_family"]),
            energy_gap_convention=str(case["fit_energy_gap_convention"]),
            ordered_ids=baseline_ids,
        )
        row = _solve_case(
            case_id=str(case["case_id"]),
            factor=str(case["factor"]),
            truth_model=f"public_15state_{case['truth_distribution_family']}_{case['truth_energy_gap_convention']}",
            fit_model=f"public_15state_{case['fit_distribution_family']}_{case['fit_energy_gap_convention']}",
            observation=observation,
            predictor=predictor,
            temperature_parameter="reference_temperature_eV",
            truth_temperature=te0,
            truth_density=ne0,
            initial_temperature=2.0,
            initial_density=1.0e17,
            temperature_bounds=(
                float(bounds["public_15state"]["temperature_eV"][0]),
                float(bounds["public_15state"]["temperature_eV"][1]),
            ),
            density_bounds=(
                float(bounds["public_15state"]["density_m3"][0]),
                float(bounds["public_15state"]["density_m3"][1]),
            ),
            max_evaluations=max_evaluations,
            relative_tolerance=tolerance,
            model_family="m2_eedf_cr",
            source_hash=public_identity,
        )
        rows.append(row)
        print(f"[{row['case_id']}] {row['status']} evals={row['evaluations']} "
              f"te_rel={row['temperature_relative_error']} ne_rel={row['density_relative_error']} "
              f"verdict={row['reliability_verdict']}", flush=True)
    _write_csv(output_dir / "single_factor_inversion_results.csv", rows)
    elapsed = time.perf_counter() - started
    groups: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault(str(row["factor"]), []).append(row)
    group_summary = {
        factor: {
            "case_count": len(items),
            "converged": sum(row["status"] == "converged" for row in items),
            "rejected": sum(
                row["reliability_verdict"] == "rejected_unreliable_diagnostic"
                for row in items
            ),
            "caution": sum(
                row["reliability_verdict"] == "caution_elevated_residuals"
                for row in items
            ),
            "engine_accepted": sum(bool(row["engine_accepted"]) for row in items),
            "max_temperature_relative_error": max(
                (
                    float(row["temperature_relative_error"])
                    for row in items
                    if row["temperature_relative_error"] is not None
                ),
                default=None,
            ),
            "max_density_relative_error": max(
                (
                    float(row["density_relative_error"])
                    for row in items
                    if row["density_relative_error"] is not None
                ),
                default=None,
            ),
        }
        for factor, items in groups.items()
    }
    summary = {
        "study_id": str(config["study_id"]),
        "run_id": run_id,
        "output_root": str(output_dir.relative_to(ROOT)),
        "evidence_level": "E3",
        "experimental_validation": False,
        "production_model_release": "not_released",
        "frozen_contract_v2_blob": "7a450905fba892d1a7f920458a69256384c46160",
        "layer_d": "BLOCKED",
        "m2_eedf": "unreviewed",
        "EXP-AR-v1.0.0": "PAUSED_BLOCKED",
        "case_count": len(rows),
        "group_summary": group_summary,
        "results": rows,
        "noise_model_note": (
            "Synthetic line-vector observation with Gaussian WLS weights equal to "
            "1% relative standard deviation of each line radiance; deterministic "
            "expected line radiances are used so bias isolates model factors."
        ),
        "total_elapsed_s": elapsed,
    }
    _write_json(output_dir / "single_factor_inversion_summary.json", summary)
    _write_json(output_dir / "config.snapshot.json", {
        "run_id": run_id,
        "config_path": str(config_path.relative_to(ROOT)),
        "config_sha256": hashlib.sha256(config_path.read_bytes()).hexdigest(),
        "evidence_level": "E3",
    })
    print(json.dumps({
        "run_id": run_id,
        "output_root": str(output_dir.relative_to(ROOT)),
        "case_count": len(rows),
        "group_summary": group_summary,
        "total_elapsed_s": elapsed,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

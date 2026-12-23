"""P1-05 instrument-count mismatch validation and nonlinear coverage calibration (E3).

Part A validates controlled single-factor cases on the P1 4096-pixel instrument
count forward. Part B compares local Fisher intervals with nonlinear profile
likelihood and empirical WLS coverage over 20 synthetic noise seeds per case.
Reuses existing unified inference and profile_wls implementations.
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

from arspectwin.identifiability.local import fisher_diagnostics
from arspectwin.identifiability.profile import profile_wls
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
from arspectwin.instrument.general import build_generic_silicon_oes_model
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.ar_coupled_theory import (
    ATM01Assumptions,
    atm01_line_table,
    atm01_model_identity,
    build_atm01_dataset,
    build_atm01_experiment_spec,
    solve_atm01_steady,
)
from arspectwin.simulate.coupled_cr_experiment import (
    make_coupled_cr_forward_predictor,
    make_coupled_cr_inference_problem,
    make_coupled_cr_observation,
)
from arspectwin.simulate.coupled_cr_inversion import solve_coupled_cr_inversion

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = (
    ROOT / "configs" / "p1" / "p1_instrument_validation_and_coverage_v0.1.0.yaml"
)
OUTPUT_BASE = ROOT / "outputs" / "p1-instrument-validation-coverage-v0.1.0"


def _load_config(path: Path) -> dict[str, Any]:
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("evidence_level") != "E3":
        raise ValueError("P1-05 config must be a mapping declaring E3")
    return payload


def _cell_text(key: str, value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (bool, np.bool_)):
        return "true" if value else "false"
    if isinstance(value, (int, np.integer)):
        return f"{int(value)}"
    if isinstance(value, (float, np.floating)):
        number = float(value)
        if not math.isfinite(number):
            raise ValueError(f"non-finite CSV value {key}: {number}")
        return f"{number!r}"
    return str(value)


def _write_table(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        raise ValueError(f"empty CSV rejected: {path}")
    columns = list(rows[0])
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(columns)
        for row in rows:
            writer.writerow([_cell_text(key, row[key]) for key in columns])


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
        + "\n",
        encoding="utf-8",
        newline="\n",
    )


def _aligned_assumptions(name: str) -> ATM01Assumptions:
    overrides_by_name = {
        "nominal": {},
        "rate_high": {
            "ionization_scale": 3.0,
            "stepwise_ionization_scale": 3.0,
            "tbr_mode": "independent_scale",
            "tbr_scale": 10.0,
        },
        "rate_low": {"ionization_scale": 0.3},
    }
    if name not in overrides_by_name:
        raise ValueError(f"unknown aligned assumptions: {name}")
    base = ATM01Assumptions().validated()
    overrides = overrides_by_name[name]
    if not overrides:
        return base
    return dataclasses.replace(base, **overrides).validated()


def _instrument(config: dict[str, Any]) -> Any:
    spec = config["p1_instrument"]
    return build_generic_silicon_oes_model(
        exposure_s=float(spec["exposure_s"]),
        conversion_counts_m2_sr_per_joule=float(spec["conversion_counts_m2_sr_per_joule"]),
        ilsf_fwhm_m=float(spec["ilsf_fwhm_nm"]) * 1e-9,
        dark_rate_counts_s=float(spec["dark_rate_counts_s"]),
        read_noise_std_counts=float(spec["read_noise_std_counts"]),
        full_well_counts=float(spec["full_well_counts"]),
        wavelength_min_m=float(spec["wavelength_min_nm"]) * 1e-9,
        wavelength_max_m=float(spec["wavelength_max_nm"]) * 1e-9,
        pixel_count=int(spec["pixel_count"]),
        adc_bits=int(spec["adc_bits"]),
        wavelength_medium=WavelengthMedium.VACUUM,
    )


def _parameter_specs(
    bounds_te: tuple[float, float],
    bounds_ne: tuple[float, float],
) -> tuple[ParameterSpec, ParameterSpec]:
    te_spec = ParameterSpec(
        name="electron_temperature_eV",
        unit="eV",
        role="free",
        value=float(np.clip(2.0, bounds_te[0] * 1.001, bounds_te[1] * 0.999)),
        lower=bounds_te[0],
        upper=bounds_te[1],
        transform="log",
        scale=1.0,
    )
    ne_spec = ParameterSpec(
        name="electron_density_m3",
        unit="m-3",
        role="free",
        value=float(np.clip(1.0e17, bounds_ne[0] * 1.001, bounds_ne[1] * 0.999)),
        lower=bounds_ne[0],
        upper=bounds_ne[1],
        transform="log",
        scale=1.0,
    )
    return te_spec, ne_spec


def _instrument_case_rows(config: dict[str, Any]) -> list[dict[str, Any]]:
    reference = config["reference_case"]
    te = float(reference["electron_temperature_eV"])
    ne = float(reference["electron_density_m3"])
    bounds_te = (
        float(config["bounds"]["temperature_eV"][0]),
        float(config["bounds"]["temperature_eV"][1]),
    )
    bounds_ne = (
        float(config["bounds"]["density_m3"][0]),
        float(config["bounds"]["density_m3"][1]),
    )
    instrument = _instrument(config)
    solve_cfg = config["instrument_solve"]
    rows: list[dict[str, Any]] = []
    for case in config["instrument_cases"]:
        case_id = str(case["case_id"])
        truth_assumptions = _aligned_assumptions(str(case["truth_assumptions"]))
        fit_assumptions = _aligned_assumptions(str(case["fit_assumptions"]))
        truth_nar = float(case["truth_total_argon_m3"])
        fit_nar = float(case["fit_total_argon_m3"])
        experiment_id = f"p1-05-{case_id}"
        truth_spec = build_atm01_experiment_spec(
            experiment_id=experiment_id,
            mode="steady",
            electron_temperature_eV=te,
            electron_density_m3=ne,
            total_argon_m3=truth_nar,
            instrument_model=instrument,
            assumptions=truth_assumptions,
        )
        observation = make_coupled_cr_observation(
            truth_spec,
            {"electron_temperature_eV": te, "electron_density_m3": ne},
            observation_id=f"p1-05-{case_id}-obs",
            noisy_seed=None,
            noise_model="synthetic_poisson_variance",
        )
        fit_spec = build_atm01_experiment_spec(
            experiment_id=experiment_id,
            mode="steady",
            electron_temperature_eV=te,
            electron_density_m3=ne,
            total_argon_m3=fit_nar,
            instrument_model=instrument,
            assumptions=fit_assumptions,
        )
        te_spec, ne_spec = _parameter_specs(bounds_te, bounds_ne)
        params = (te_spec, ne_spec)
        same_model = (
            str(case["truth_assumptions"]) == str(case["fit_assumptions"])
            and abs(truth_nar - fit_nar) <= 0.0
        )
        started = time.perf_counter()
        if same_model:
            report = solve_coupled_cr_inversion(
                fit_spec,
                problem_id=f"p1-05-{case_id}",
                parameter_specs=params,
                observation=observation,
                max_evaluations=int(solve_cfg["max_evaluations"]),
                relative_solution_tolerance=float(
                    solve_cfg["relative_solution_tolerance"]
                ),
                validation_scope="same_model_synthetic_cycle",
            )
            result = report.result
            identifiability = report.identifiability
            reliability = report.reliability
            accepted = bool(report.accepted)
        else:
            problem = make_coupled_cr_inference_problem(
                fit_spec,
                problem_id=f"p1-05-{case_id}",
                parameter_specs=params,
                max_evaluations=int(solve_cfg["max_evaluations"]),
                relative_solution_tolerance=float(
                    solve_cfg["relative_solution_tolerance"]
                ),
            )
            bound = BoundInferenceProblem(
                problem=problem,
                observation=observation,
                forward_predictor=make_coupled_cr_forward_predictor(fit_spec),
            )
            result = solve_inference_problem(bound)
            evaluation = {
                item.name: float((result.estimated_physical or {}).get(item.name, item.value))
                for item in params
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
            accepted = bool(
                result.status == "converged"
                and result.estimated_physical is not None
                and reliability.verdict == "reliable_under_model_assumptions"
                and identifiability.is_locally_full_rank
            )
        elapsed = time.perf_counter() - started
        estimated = result.estimated_physical or {}
        est_te = (
            None if "electron_temperature_eV" not in estimated
            else float(estimated["electron_temperature_eV"])
        )
        est_ne = (
            None if "electron_density_m3" not in estimated
            else float(estimated["electron_density_m3"])
        )
        rows.append({
            "case_id": case_id,
            "factor": str(case["factor"]),
            "truth_assumptions": str(case["truth_assumptions"]),
            "fit_assumptions": str(case["fit_assumptions"]),
            "truth_total_argon_m3": truth_nar,
            "fit_total_argon_m3": fit_nar,
            "truth_temperature_eV": te,
            "truth_density_m3": ne,
            "same_model_binding_used": same_model,
            "status": result.status,
            "reason_code": result.reason_code,
            "evaluations": int(result.evaluations),
            "estimated_temperature_eV": est_te,
            "estimated_density_m3": est_ne,
            "temperature_relative_error": (
                None if est_te is None else abs(est_te - te) / te
            ),
            "density_relative_error": (
                None if est_ne is None else abs(est_ne - ne) / ne
            ),
            "local_full_rank": bool(identifiability.is_locally_full_rank),
            "data_effective_rank": int(identifiability.data_effective_rank),
            "condition_number": float(identifiability.condition_number)
            if math.isfinite(float(identifiability.condition_number)) else None,
            "reliability_verdict": reliability.verdict,
            "rejection_reasons": ";".join(reliability.rejection_reasons),
            "caution_reasons": ";".join(reliability.caution_reasons),
            "engine_accepted": accepted,
            "reduced_statistic": result.reduced_statistic,
            "elapsed_s": elapsed,
        })
        print(
            f"[{case_id}] {result.status} evals={result.evaluations} "
            f"te_rel={rows[-1]['temperature_relative_error']} "
            f"ne_rel={rows[-1]['density_relative_error']} verdict={reliability.verdict}",
            flush=True,
        )
    return rows


class _LineModel:
    def __init__(self, dataset: Any, n_ar: float) -> None:
        self.dataset = dataset
        self.n_ar = n_ar
        steady = solve_atm01_steady(
            dataset, electron_temperature_eV=2.0, electron_density_m3=1.0e17,
            total_argon_m3=n_ar,
        )
        table = atm01_line_table(
            dataset, steady.state_ids, steady.population_m3, line_of_sight_m=0.05,
        )
        visible = [
            row for row in table
            if row["species"] == "ArI"
            and "resonance_escape" not in str(row["transition_id"])
            and 300.0 <= float(row["wavelength_nm"]) <= 1200.0
        ]
        visible.sort(key=lambda row: float(row["wavelength_nm"]))
        self.ids = [str(row["transition_id"]) for row in visible]
        self.wavelengths = np.asarray(
            [float(row["wavelength_nm"]) for row in visible], dtype=np.float64,
        )

    def vector(self, te: float, ne: float) -> np.ndarray:
        steady = solve_atm01_steady(
            self.dataset,
            electron_temperature_eV=float(te),
            electron_density_m3=float(ne),
            total_argon_m3=self.n_ar,
        )
        table = atm01_line_table(
            self.dataset, steady.state_ids, steady.population_m3, line_of_sight_m=0.05,
        )
        mapping = {
            str(row["transition_id"]): float(row["integrated_line_radiance_W_m2_sr"])
            for row in table
        }
        return np.asarray([mapping[item] for item in self.ids], dtype=np.float64)


def _line_observation(
    observation_id: str,
    wavelengths_nm: np.ndarray,
    values: np.ndarray,
    sigma: np.ndarray,
) -> DiagnosticObservation:
    wavelength_m = wavelengths_nm * 1e-9
    channel_hash = hashlib.sha256(
        b"p1-05-line-channels|"
        + np.round(wavelength_m, 15).tobytes()
        + np.round(np.asarray(sigma, dtype=np.float64), 15).tobytes()
    ).hexdigest()
    edges = np.empty(wavelength_m.size + 1, dtype=np.float64)
    edges[0] = wavelength_m[0] * 0.97
    edges[-1] = wavelength_m[-1] * 1.03
    edges[1:-1] = 0.5 * (wavelength_m[:-1] + wavelength_m[1:])
    return DiagnosticObservation(
        observation_id=observation_id,
        observation_kind="array_pixels",
        wavelength_medium=WavelengthMedium.VACUUM,
        coordinate_m=wavelength_m,
        coordinate_edges_m=edges,
        values=values,
        raw_counts=None,
        valid_mask=np.ones(wavelength_m.shape, dtype=np.bool_),
        variance=sigma * sigma,
        data_semantics="calibrated_radiance",
        data_origin="synthetic_simulation",
        evidence_level="E3",
        instrument_config_sha256="sha256:" + channel_hash,
        source_provenance={"model": "p1-05-line-vector-coverage"},
    )


def _line_wls(
    model: _LineModel,
    observation: DiagnosticObservation,
    bounds_te: tuple[float, float],
    bounds_ne: tuple[float, float],
    *,
    max_evaluations: int,
    relative_tolerance: float,
    problem_id: str,
) -> tuple[dict[str, Any], Any]:
    te_spec, ne_spec = _parameter_specs(bounds_te, bounds_ne)
    problem = InferenceProblem(
        problem_id=problem_id,
        forward_model=ForwardModelIdentity(
            model_id="p1-05-line-proxy-wls",
            model_family="custom",
            population_model="p1_line_proxy",
            transfer_mode="optically_thin",
            source_hashes={
                "aligned_23state_identity": atm01_model_identity(model.dataset),
            },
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
        forward_predictor=lambda physical: model.vector(
            physical["electron_temperature_eV"], physical["electron_density_m3"],
        ),
    )
    result = solve_inference_problem(bound)
    estimated = result.estimated_physical
    if estimated is None:
        info = {
            "status": result.status,
            "reason_code": result.reason_code,
            "te": None,
            "ne": None,
        }
    else:
        info = {
            "status": result.status,
            "reason_code": result.reason_code,
            "te": float(estimated["electron_temperature_eV"]),
            "ne": float(estimated["electron_density_m3"]),
        }
    return info, bound


def _coverage_rng_seed(case_index: int, seed: int) -> int:
    return int(seed) + 10_000 + 200_000 * int(case_index)


def _unavailable_coverage_row(
    case_id: str,
    seed: int,
    truth_te: float,
    truth_ne: float,
    wls: dict[str, Any],
) -> dict[str, Any]:
    return {
        "case_id": case_id,
        "noise_seed": int(seed),
        "truth_temperature_eV": truth_te,
        "truth_density_m3": truth_ne,
        "wls_status": wls["status"],
        "wls_reason_code": wls["reason_code"],
        "estimated_temperature_eV": None,
        "estimated_density_m3": None,
        "temperature_relative_error": None,
        "density_relative_error": None,
        "local_std_log_temperature": None,
        "local_std_log_density": None,
        "local_1sigma_coverage_temperature": None,
        "local_1sigma_coverage_density": None,
        "local_2sigma_coverage_temperature": None,
        "local_2sigma_coverage_density": None,
        "profile_delta_chi2_at_truth_temperature": None,
        "profile_delta_chi2_at_truth_density": None,
        "profile_min_temperature_eV": None,
        "profile_min_density_m3": None,
        "profile_1sigma_coverage_temperature": None,
        "profile_1sigma_coverage_density": None,
        "profile_2sigma_coverage_temperature": None,
        "profile_2sigma_coverage_density": None,
    }


def _local_and_profile_coverage(
    config: dict[str, Any],
    model: _LineModel,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    pcfg = config["profile_coverage"]
    bounds_te = (
        float(config["bounds"]["temperature_eV"][0]),
        float(config["bounds"]["temperature_eV"][1]),
    )
    bounds_ne = (
        float(config["bounds"]["density_m3"][0]),
        float(config["bounds"]["density_m3"][1]),
    )
    relative_sigma = float(pcfg["relative_sigma"])
    chi2_thresholds = [float(v) for v in pcfg["chi2_thresholds"]]
    rows: list[dict[str, Any]] = []
    curve_rows: list[dict[str, Any]] = []
    for case_index, case in enumerate(pcfg["cases"]):
        case_id = str(case["case_id"])
        truth_te = float(case["electron_temperature_eV"])
        truth_ne = float(case["electron_density_m3"])
        truth_vector = model.vector(truth_te, truth_ne)
        te_grid_template = np.linspace(
            bounds_te[0], bounds_te[1], int(pcfg["te_profile_points"]),
        )
        ne_grid_template = np.geomspace(
            bounds_ne[0], bounds_ne[1], int(pcfg["ne_profile_points"]),
        )
        for seed in pcfg["noise_seeds"]:
            rng = np.random.default_rng(_coverage_rng_seed(case_index, int(seed)))
            noise = np.exp(
                relative_sigma * rng.standard_normal(truth_vector.size)
                - 0.5 * relative_sigma**2
            )
            observed = truth_vector * noise
            sigma = relative_sigma * observed
            observation = _line_observation(
                f"p1-05-{case_id}-seed{seed}",
                model.wavelengths,
                observed,
                sigma,
            )
            wls, bound = _line_wls(
                model,
                observation,
                bounds_te,
                bounds_ne,
                max_evaluations=int(pcfg["wls_max_evaluations"]),
                relative_tolerance=float(pcfg["wls_relative_solution_tolerance"]),
                problem_id=f"p1-05-{case_id}-{seed}-wls",
            )
            if wls["te"] is None or wls["ne"] is None:
                row = _unavailable_coverage_row(
                    case_id, int(seed), truth_te, truth_ne, wls,
                )
                rows.append(row)
                print(
                    f"[coverage {case_id} seed={seed}] wls={wls['status']} unavailable",
                    flush=True,
                )
                continue
            est_te = float(wls["te"])
            est_ne = float(wls["ne"])
            # Local Fisher interval at WLS estimate.
            step = 1.0e-4
            te_spec_local = min(est_te * math.exp(step), bounds_te[1])
            te_minus_local = max(est_te * math.exp(-step), bounds_te[0])
            ne_spec_local = min(est_ne * math.exp(step), bounds_ne[1])
            ne_minus_local = max(est_ne * math.exp(-step), bounds_ne[0])
            jacobian = np.column_stack((
                (
                    model.vector(te_spec_local, est_ne)
                    - model.vector(te_minus_local, est_ne)
                ) / (math.log(te_spec_local) - math.log(te_minus_local)),
                (
                    model.vector(est_te, ne_spec_local)
                    - model.vector(est_te, ne_minus_local)
                ) / (math.log(ne_spec_local) - math.log(ne_minus_local)),
            ))
            weighted = jacobian / sigma[:, np.newaxis]
            fisher = fisher_diagnostics(weighted, relative_threshold=1.0e-8)
            if fisher.covariance is None:
                cov = None
                std_log = [None, None]
            else:
                cov = np.asarray(fisher.covariance, dtype=np.float64)
                std_log = [
                    float(math.sqrt(max(cov[0, 0], 0.0))),
                    float(math.sqrt(max(cov[1, 1], 0.0))),
                ]
            local_cov_1_te = (
                None if std_log[0] is None
                else est_te * math.exp(-std_log[0]) <= truth_te
                <= est_te * math.exp(std_log[0])
            )
            local_cov_1_ne = (
                None if std_log[1] is None
                else est_ne * math.exp(-std_log[1]) <= truth_ne
                <= est_ne * math.exp(std_log[1])
            )
            local_cov_2_te = (
                None if std_log[0] is None
                else est_te * math.exp(-1.96 * std_log[0]) <= truth_te
                <= est_te * math.exp(1.96 * std_log[0])
            )
            local_cov_2_ne = (
                None if std_log[1] is None
                else est_ne * math.exp(-1.96 * std_log[1]) <= truth_ne
                <= est_ne * math.exp(1.96 * std_log[1])
            )
            # Nonlinear profile likelihood over Te (fix Te, optimize ne) and ne
            # (fix ne, optimize Te) using existing profile_wls.
            te_grid = np.unique(np.concatenate((te_grid_template, [truth_te])))
            ne_grid = np.unique(np.concatenate((ne_grid_template, [truth_ne])))
            lower = np.asarray([bounds_te[0], bounds_ne[0]], dtype=np.float64)
            upper = np.asarray([bounds_te[1], bounds_ne[1]], dtype=np.float64)
            reference_params = np.asarray([est_te, est_ne], dtype=np.float64)
            profile_te = profile_wls(
                observed,
                sigma,
                lambda parameters: model.vector(parameters[0], parameters[1]),
                reference_params,
                parameter_index=0,
                grid=te_grid,
                bounds=(lower, upper),
            )
            profile_ne = profile_wls(
                observed,
                sigma,
                lambda parameters: model.vector(parameters[0], parameters[1]),
                reference_params,
                parameter_index=1,
                grid=ne_grid,
                bounds=(lower, upper),
            )
            profile_te_delta = profile_te.chi_square - float(np.min(profile_te.chi_square))
            profile_ne_delta = profile_ne.chi_square - float(np.min(profile_ne.chi_square))
            truth_te_idx = int(np.argmin(np.abs(profile_te.parameter_values - truth_te)))
            truth_ne_idx = int(np.argmin(np.abs(profile_ne.parameter_values - truth_ne)))
            profile_te_valid = bool(np.all(profile_te.success))
            profile_ne_valid = bool(np.all(profile_ne.success))
            profile_te_delta_truth = (
                float(profile_te_delta[truth_te_idx]) if profile_te_valid else None
            )
            profile_ne_delta_truth = (
                float(profile_ne_delta[truth_ne_idx]) if profile_ne_valid else None
            )
            for index, te_val in enumerate(profile_te.parameter_values):
                curve_rows.append({
                    "case_id": case_id,
                    "noise_seed": int(seed),
                    "parameter": "electron_temperature_eV",
                    "grid_value": float(te_val),
                    "chi_square": float(profile_te.chi_square[index]),
                    "delta_chi_square": float(profile_te_delta[index]),
                    "fitted_other_parameter": float(profile_te.fitted_parameters[index, 1]),
                    "success": bool(profile_te.success[index]),
                })
            for index, ne_val in enumerate(profile_ne.parameter_values):
                curve_rows.append({
                    "case_id": case_id,
                    "noise_seed": int(seed),
                    "parameter": "electron_density_m3",
                    "grid_value": float(ne_val),
                    "chi_square": float(profile_ne.chi_square[index]),
                    "delta_chi_square": float(profile_ne_delta[index]),
                    "fitted_other_parameter": float(profile_ne.fitted_parameters[index, 0]),
                    "success": bool(profile_ne.success[index]),
                })
            row = {
                "case_id": case_id,
                "noise_seed": int(seed),
                "truth_temperature_eV": truth_te,
                "truth_density_m3": truth_ne,
                "wls_status": wls["status"],
                "wls_reason_code": wls["reason_code"],
                "estimated_temperature_eV": wls["te"],
                "estimated_density_m3": wls["ne"],
                "temperature_relative_error": (
                    None if wls["te"] is None else abs(wls["te"] - truth_te) / truth_te
                ),
                "density_relative_error": (
                    None if wls["ne"] is None else abs(wls["ne"] - truth_ne) / truth_ne
                ),
                "local_std_log_temperature": std_log[0],
                "local_std_log_density": std_log[1],
                "local_1sigma_coverage_temperature": local_cov_1_te,
                "local_1sigma_coverage_density": local_cov_1_ne,
                "local_2sigma_coverage_temperature": local_cov_2_te,
                "local_2sigma_coverage_density": local_cov_2_ne,
                "profile_delta_chi2_at_truth_temperature": profile_te_delta_truth,
                "profile_delta_chi2_at_truth_density": profile_ne_delta_truth,
                "profile_min_temperature_eV": (
                    float(profile_te.parameter_values[int(np.argmin(profile_te.chi_square))])
                    if profile_te_valid else None
                ),
                "profile_min_density_m3": (
                    float(profile_ne.parameter_values[int(np.argmin(profile_ne.chi_square))])
                    if profile_ne_valid else None
                ),
                "profile_1sigma_coverage_temperature": (
                    profile_te_delta_truth <= chi2_thresholds[0]
                    if profile_te_delta_truth is not None else None
                ),
                "profile_1sigma_coverage_density": (
                    profile_ne_delta_truth <= chi2_thresholds[0]
                    if profile_ne_delta_truth is not None else None
                ),
                "profile_2sigma_coverage_temperature": (
                    profile_te_delta_truth <= chi2_thresholds[1]
                    if profile_te_delta_truth is not None else None
                ),
                "profile_2sigma_coverage_density": (
                    profile_ne_delta_truth <= chi2_thresholds[1]
                    if profile_ne_delta_truth is not None else None
                ),
            }
            rows.append(row)
            print(
                f"[coverage {case_id} seed={seed}] wls={wls['status']} "
                f"te_rel={row['temperature_relative_error']} "
                f"ne_rel={row['density_relative_error']} "
                f"prof1scoverage=({row['profile_1sigma_coverage_temperature']},"
                f"{row['profile_1sigma_coverage_density']})",
                flush=True,
            )
    return rows, curve_rows


def _coverage_fraction(subset: list[dict[str, Any]], field: str) -> float | None:
    values = [bool(row[field]) for row in subset if row.get(field) is not None]
    return float(np.mean(values)) if values else None


def _coverage_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_case: dict[str, Any] = {}
    for case_id in sorted({row["case_id"] for row in rows}):
        subset = [row for row in rows if row["case_id"] == case_id]
        te_err = [
            float(row["temperature_relative_error"]) for row in subset
            if row["temperature_relative_error"] is not None
        ]
        ne_err = [
            float(row["density_relative_error"]) for row in subset
            if row["density_relative_error"] is not None
        ]
        by_case[case_id] = {
            "seed_count": len(subset),
            "wls_converged": sum(row["wls_status"] == "converged" for row in subset),
            "mean_temperature_relative_error": float(np.mean(te_err)) if te_err else None,
            "mean_density_relative_error": float(np.mean(ne_err)) if ne_err else None,
            "local_1sigma_coverage_temperature": _coverage_fraction(
                subset, "local_1sigma_coverage_temperature"
            ),
            "local_1sigma_coverage_density": _coverage_fraction(
                subset, "local_1sigma_coverage_density"
            ),
            "local_2sigma_coverage_temperature": _coverage_fraction(
                subset, "local_2sigma_coverage_temperature"
            ),
            "local_2sigma_coverage_density": _coverage_fraction(
                subset, "local_2sigma_coverage_density"
            ),
            "profile_1sigma_coverage_temperature": _coverage_fraction(
                subset, "profile_1sigma_coverage_temperature"
            ),
            "profile_1sigma_coverage_density": _coverage_fraction(
                subset, "profile_1sigma_coverage_density"
            ),
            "profile_2sigma_coverage_temperature": _coverage_fraction(
                subset, "profile_2sigma_coverage_temperature"
            ),
            "profile_2sigma_coverage_density": _coverage_fraction(
                subset, "profile_2sigma_coverage_density"
            ),
        }
    return by_case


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
        raise FileExistsError(f"P1-05 run directory exists: {output_dir}")
    config_path = arguments.config.resolve()
    config = _load_config(config_path)
    output_dir.mkdir(parents=True, exist_ok=False)
    started = time.perf_counter()
    instrument_rows = _instrument_case_rows(config)
    _write_table(output_dir / "instrument_count_cases.csv", instrument_rows)
    model = _LineModel(build_atm01_dataset(), float(config["reference_case"]["total_argon_m3"]))
    coverage_rows, curve_rows = _local_and_profile_coverage(config, model)
    _write_table(output_dir / "coverage_observations.csv", coverage_rows)
    _write_table(output_dir / "profile_curves.csv", curve_rows)
    coverage_summary = _coverage_summary(coverage_rows)
    elapsed = time.perf_counter() - started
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
        "instrument_case_count": len(instrument_rows),
        "coverage_observation_count": len(coverage_rows),
        "profile_curve_row_count": len(curve_rows),
        "instrument_cases": instrument_rows,
        "coverage_summary": coverage_summary,
        "noise_model_note": (
            "Part B observations are 5% log-normal multiplicative-noise 29-line "
            "radiance proxies; profile likelihood uses existing profile_wls with "
            "truth included in the fixed-parameter grids. Local Fisher intervals "
            "are linearized at the WLS estimate."
        ),
        "total_elapsed_s": elapsed,
    }
    _write_json(output_dir / "instrument_validation_coverage_summary.json", summary)
    _write_json(output_dir / "config.snapshot.json", {
        "run_id": run_id,
        "config_path": str(config_path.relative_to(ROOT)),
        "config_sha256": hashlib.sha256(config_path.read_bytes()).hexdigest(),
        "evidence_level": "E3",
    })
    print(json.dumps({
        "run_id": run_id,
        "output_root": str(output_dir.relative_to(ROOT)),
        "instrument_case_count": len(instrument_rows),
        "coverage_observation_count": len(coverage_rows),
        "coverage_summary": coverage_summary,
        "total_elapsed_s": elapsed,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

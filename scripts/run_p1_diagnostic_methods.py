"""P1-04 diagnostic-method comparison on controlled noisy line observations (E3).

Compares line-ratio calibration, Gaussian WLS, Gaussian MAP, closed-form Ridge
regression and local-information confidence intervals on the same synthetic
29-line radiance observations, with an additional P1 instrument-count baseline
validation. No production physics/gate code is modified.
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

from arspectwin.identifiability.local import fisher_diagnostics, svd_diagnostics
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
from arspectwin.simulate.coupled_cr_experiment import make_coupled_cr_observation
from arspectwin.simulate.coupled_cr_inversion import solve_coupled_cr_inversion

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "configs" / "p1" / "p1_diagnostic_methods_v0.1.0.yaml"
OUTPUT_BASE = ROOT / "outputs" / "p1-diagnostic-methods-v0.1.0"


def _read_config(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("evidence_level") != "E3":
        raise ValueError("P1-04 config must be a mapping declaring E3")
    return data


def _csv_value(key: str, value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (bool, np.bool_)):
        return "true" if bool(value) else "false"
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        number = float(value)
        if not math.isfinite(number):
            raise ValueError(f"non-finite CSV value {key}: {number}")
        return repr(number)
    return str(value)


def _save_table(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        raise ValueError(f"empty table rejected: {path}")
    headers = list(rows[0])
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(headers)
        for row in rows:
            writer.writerow([_csv_value(header, row[header]) for header in headers])


def _save_document(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
        + "\n",
        encoding="utf-8",
        newline="\n",
    )


_DATASET_CACHE: dict[str, Any] = {}


def _dataset(assumption_key: str) -> Any:
    if assumption_key in _DATASET_CACHE:
        return _DATASET_CACHE[assumption_key]
    if assumption_key == "nominal":
        dataset = build_atm01_dataset()
    elif assumption_key == "rate_high":
        assumptions = dataclasses.replace(
            ATM01Assumptions().validated(),
            ionization_scale=3.0,
            stepwise_ionization_scale=3.0,
            tbr_mode="independent_scale",
            tbr_scale=10.0,
        ).validated()
        dataset = build_atm01_dataset(assumptions)
    elif assumption_key == "rate_low":
        assumptions = dataclasses.replace(
            ATM01Assumptions().validated(),
            ionization_scale=0.3,
        ).validated()
        dataset = build_atm01_dataset(assumptions)
    else:
        raise ValueError(f"unknown assumption set: {assumption_key}")
    _DATASET_CACHE[assumption_key] = dataset
    return dataset


def _ordered_visible_lines(
    dataset: Any, te: float, ne: float, n_ar: float,
) -> tuple[list[str], np.ndarray, np.ndarray]:
    steady = solve_atm01_steady(
        dataset,
        electron_temperature_eV=float(te),
        electron_density_m3=float(ne),
        total_argon_m3=float(n_ar),
    )
    table = atm01_line_table(
        dataset, steady.state_ids, steady.population_m3, line_of_sight_m=0.05,
    )
    selected = [
        row for row in table
        if row["species"] == "ArI"
        and "resonance_escape" not in str(row["transition_id"])
        and 300.0 <= float(row["wavelength_nm"]) <= 1200.0
    ]
    selected.sort(key=lambda row: float(row["wavelength_nm"]))
    ids = [str(row["transition_id"]) for row in selected]
    wavelengths = np.asarray(
        [float(row["wavelength_nm"]) for row in selected], dtype=np.float64,
    )
    values = np.asarray(
        [float(row["integrated_line_radiance_W_m2_sr"]) for row in selected],
        dtype=np.float64,
    )
    return ids, wavelengths, values


def _nominal_predictor(ordered_ids: list[str], n_ar: float) -> Any:
    dataset = _dataset("nominal")

    def predict(physical: dict[str, float]) -> np.ndarray:
        steady = solve_atm01_steady(
            dataset,
            electron_temperature_eV=float(physical["electron_temperature_eV"]),
            electron_density_m3=float(physical["electron_density_m3"]),
            total_argon_m3=float(n_ar),
        )
        table = atm01_line_table(
            dataset, steady.state_ids, steady.population_m3, line_of_sight_m=0.05,
        )
        lookup = {
            str(row["transition_id"]): float(row["integrated_line_radiance_W_m2_sr"])
            for row in table
        }
        return np.asarray([lookup[item] for item in ordered_ids], dtype=np.float64)

    return predict


def _observation_from_lines(
    *,
    observation_id: str,
    wavelengths_nm: np.ndarray,
    values: np.ndarray,
    variance: np.ndarray,
    provenance: dict[str, str],
) -> DiagnosticObservation:
    wavelength_m = np.asarray(wavelengths_nm, dtype=np.float64) * 1e-9
    channel_hash = hashlib.sha256(
        b"p1-04-line-channels|" + np.round(wavelength_m, 15).tobytes()
    ).hexdigest()
    edges = np.empty(wavelength_m.size + 1, dtype=np.float64)
    edges[0] = wavelength_m[0] * 0.98
    edges[-1] = wavelength_m[-1] * 1.02
    edges[1:-1] = (wavelength_m[:-1] + wavelength_m[1:]) / 2.0
    return DiagnosticObservation(
        observation_id=observation_id,
        observation_kind="array_pixels",
        wavelength_medium=WavelengthMedium.VACUUM,
        coordinate_m=wavelength_m,
        coordinate_edges_m=edges,
        values=np.asarray(values, dtype=np.float64),
        raw_counts=None,
        valid_mask=np.ones(wavelength_m.shape, dtype=np.bool_),
        variance=np.asarray(variance, dtype=np.float64),
        data_semantics="calibrated_radiance",
        data_origin="synthetic_simulation",
        evidence_level="E3",
        instrument_config_sha256="sha256:" + channel_hash,
        source_provenance=dict(provenance),
    )


def _method_problem(
    *,
    problem_id: str,
    predictor: Any,
    observation: DiagnosticObservation,
    bounds_te: tuple[float, float],
    bounds_ne: tuple[float, float],
    method: str,
    config: dict[str, Any],
) -> dict[str, Any]:
    reference = config["reference_case"]
    prior_cfg = config["map_method"]
    prior_te = math.log(float(prior_cfg["prior_center_temperature_eV"]))
    prior_ne = math.log(float(prior_cfg["prior_center_density_m3"]))
    prior_std = float(prior_cfg["prior_std_log"])
    map_mode = method == "map"
    te_spec = ParameterSpec(
        name="electron_temperature_eV",
        unit="eV",
        role="free",
        value=float(np.clip(2.0, bounds_te[0] * 1.001, bounds_te[1] * 0.999)),
        lower=bounds_te[0],
        upper=bounds_te[1],
        transform="log",
        scale=1.0,
        prior_mean_transformed=prior_te if map_mode else None,
        prior_std_transformed=prior_std if map_mode else None,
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
        prior_mean_transformed=prior_ne if map_mode else None,
        prior_std_transformed=prior_std if map_mode else None,
    )
    problem = InferenceProblem(
        problem_id=problem_id,
        forward_model=ForwardModelIdentity(
            model_id=f"p1-04-{method}-aligned-line-proxy",
            model_family="custom",
            population_model="aligned_23state_line_proxy",
            transfer_mode="optically_thin",
            source_hashes={
                "aligned_23state_identity": atm01_model_identity(_dataset("nominal")),
            },
            review_status="simulation_assumption_only",
        ),
        parameters=(te_spec, ne_spec),
        likelihood="gaussian_map" if map_mode else "gaussian_wls",
        optimizer="trf_map_multistart" if map_mode else "trf_wls_multistart",
        max_evaluations=int(reference["max_evaluations"]),
        relative_solution_tolerance=float(reference["relative_solution_tolerance"]),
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
    estimate = result.estimated_physical
    return {
        "result": result,
        "bound": bound,
        "elapsed_s": elapsed,
        "estimated_temperature_eV": (
            None if estimate is None else float(estimate["electron_temperature_eV"])
        ),
        "estimated_density_m3": (
            None if estimate is None else float(estimate["electron_density_m3"])
        ),
    }


def _ridge_fit(features: np.ndarray, targets: np.ndarray, alpha: float) -> dict[str, np.ndarray]:
    x = np.asarray(features, dtype=np.float64)
    y = np.asarray(targets, dtype=np.float64)
    mean_x = np.mean(x, axis=0)
    std_x = np.std(x, axis=0)
    std_x = np.where(std_x > 0.0, std_x, 1.0)
    z = (x - mean_x) / std_x
    mean_y = np.mean(y, axis=0)
    gram = z.T @ z + float(alpha) * np.eye(z.shape[1], dtype=np.float64)
    weights = np.linalg.solve(gram, z.T @ (y - mean_y))
    return {
        "mean_x": mean_x,
        "std_x": std_x,
        "mean_y": mean_y,
        "weights": weights,
    }


def _ridge_predict(model: dict[str, np.ndarray], features: np.ndarray) -> np.ndarray:
    x = np.asarray(features, dtype=np.float64)
    z = (x - model["mean_x"]) / model["std_x"]
    return model["mean_y"] + z @ model["weights"]


def _ratio_estimate(
    observation_values: np.ndarray,
    table_te: np.ndarray,
    table_log_ratio: np.ndarray,
    numerator_index: int,
    denominator_index: int,
    predictor: Any,
    reference_ne: float,
) -> tuple[float, float]:
    ratio = float(observation_values[numerator_index]) / float(
        observation_values[denominator_index]
    )
    te_est = float(np.interp(math.log(ratio), table_log_ratio, table_te))
    model_vector = predictor({
        "electron_temperature_eV": te_est,
        "electron_density_m3": reference_ne,
    })
    ne_est = reference_ne * float(np.sum(observation_values)) / float(np.sum(model_vector))
    return te_est, ne_est


def _information_diagnostics(
    predictor: Any,
    observation: DiagnosticObservation,
    estimated_te: float,
    estimated_ne: float,
    bounds_te: tuple[float, float],
    bounds_ne: tuple[float, float],
    *,
    relative_step: float,
    acceptance_threshold: float,
    confidence_sigma: float,
    truth_te: float,
    truth_ne: float,
) -> dict[str, Any]:
    te = float(np.clip(estimated_te, bounds_te[0], bounds_te[1]))
    ne = float(np.clip(estimated_ne, bounds_ne[0], bounds_ne[1]))
    step_te = min(relative_step, 0.2 * (bounds_te[1] - bounds_te[0]) / max(te, 1.0))
    step_ne = min(relative_step, 0.2 * (bounds_ne[1] - bounds_ne[0]) / max(ne, 1.0))
    te_plus = min(te * math.exp(step_te), bounds_te[1])
    te_minus = max(te * math.exp(-step_te), bounds_te[0])
    ne_plus = min(ne * math.exp(step_ne), bounds_ne[1])
    ne_minus = max(ne * math.exp(-step_ne), bounds_ne[0])
    plus_te = predictor({"electron_temperature_eV": te_plus, "electron_density_m3": ne})
    minus_te = predictor({"electron_temperature_eV": te_minus, "electron_density_m3": ne})
    plus_ne = predictor({"electron_temperature_eV": te, "electron_density_m3": ne_plus})
    minus_ne = predictor({"electron_temperature_eV": te, "electron_density_m3": ne_minus})
    denominator_te = math.log(te_plus) - math.log(te_minus)
    denominator_ne = math.log(ne_plus) - math.log(ne_minus)
    jacobian = np.column_stack((
        (plus_te - minus_te) / denominator_te,
        (plus_ne - minus_ne) / denominator_ne,
    ))
    variance = np.asarray(observation.variance, dtype=np.float64)
    sigma = np.sqrt(np.maximum(variance, np.finfo(np.float64).tiny))
    weighted = jacobian / sigma[:, np.newaxis]
    svd = svd_diagnostics(weighted, relative_threshold=1.0e-8)
    fisher = fisher_diagnostics(weighted, relative_threshold=1.0e-8)
    if fisher.covariance is None:
        return {
            "available": False,
            "accepted": False,
            "coverage_te": None,
            "coverage_ne": None,
            "relative_std_te_log": None,
            "relative_std_ne_log": None,
            "interval_temperature_low_eV": None,
            "interval_temperature_high_eV": None,
            "interval_density_low_m3": None,
            "interval_density_high_m3": None,
            "condition_number": None,
        }
    covariance = np.asarray(fisher.covariance, dtype=np.float64)
    std_log = np.sqrt(np.maximum(np.diag(covariance), 0.0))
    z = float(confidence_sigma)
    te_low = te * math.exp(-z * float(std_log[0]))
    te_high = te * math.exp(z * float(std_log[0]))
    ne_low = ne * math.exp(-z * float(std_log[1]))
    ne_high = ne * math.exp(z * float(std_log[1]))
    coverage_te = te_low <= truth_te <= te_high
    coverage_ne = ne_low <= truth_ne <= ne_high
    accepted = bool(
        svd.numerical_rank == 2
        and float(np.max(std_log)) <= acceptance_threshold
    )
    return {
        "available": True,
        "accepted": accepted,
        "coverage_te": bool(coverage_te),
        "coverage_ne": bool(coverage_ne),
        "relative_std_te_log": float(std_log[0]),
        "relative_std_ne_log": float(std_log[1]),
        "interval_temperature_low_eV": te_low,
        "interval_temperature_high_eV": te_high,
        "interval_density_low_m3": ne_low,
        "interval_density_high_m3": ne_high,
        "condition_number": float(svd.condition_number)
        if math.isfinite(float(svd.condition_number)) else None,
    }


def _p1_instrument_validation(config: dict[str, Any]) -> dict[str, Any]:
    spec_cfg = config["instrument_count_validation"]["band"]
    instrument = build_generic_silicon_oes_model(
        exposure_s=float(spec_cfg["exposure_s"]),
        conversion_counts_m2_sr_per_joule=float(
            spec_cfg["conversion_counts_m2_sr_per_joule"]
        ),
        ilsf_fwhm_m=float(spec_cfg["ilsf_fwhm_nm"]) * 1e-9,
        dark_rate_counts_s=float(spec_cfg["dark_rate_counts_s"]),
        read_noise_std_counts=float(spec_cfg["read_noise_std_counts"]),
        full_well_counts=float(spec_cfg["full_well_counts"]),
        wavelength_min_m=float(spec_cfg["wavelength_min_nm"]) * 1e-9,
        wavelength_max_m=float(spec_cfg["wavelength_max_nm"]) * 1e-9,
        pixel_count=int(spec_cfg["pixel_count"]),
        adc_bits=int(spec_cfg["adc_bits"]),
        wavelength_medium=WavelengthMedium.VACUUM,
    )
    reference = config["reference_case"]
    te = float(reference["electron_temperature_eV"])
    ne = float(reference["electron_density_m3"])
    n_ar = float(reference["total_argon_m3"])
    spec = build_atm01_experiment_spec(
        experiment_id="p1-04-instrument-count-validation",
        mode="steady",
        electron_temperature_eV=te,
        electron_density_m3=ne,
        total_argon_m3=n_ar,
        instrument_model=instrument,
    )
    observation = make_coupled_cr_observation(
        spec,
        {"electron_temperature_eV": te, "electron_density_m3": ne},
        observation_id="p1-04-instrument-count-validation-obs",
        noisy_seed=None,
        noise_model="synthetic_poisson_variance",
    )
    bounds_te = (
        float(config["bounds"]["temperature_eV"][0]),
        float(config["bounds"]["temperature_eV"][1]),
    )
    bounds_ne = (
        float(config["bounds"]["density_m3"][0]),
        float(config["bounds"]["density_m3"][1]),
    )
    params = (
        ParameterSpec(
            name="electron_temperature_eV",
            unit="eV",
            role="free",
            value=2.0,
            lower=bounds_te[0],
            upper=bounds_te[1],
            transform="log",
            scale=1.0,
        ),
        ParameterSpec(
            name="electron_density_m3",
            unit="m-3",
            role="free",
            value=1.0e17,
            lower=bounds_ne[0],
            upper=bounds_ne[1],
            transform="log",
            scale=1.0,
        ),
    )
    started = time.perf_counter()
    report = solve_coupled_cr_inversion(
        spec,
        problem_id="p1-04-instrument-count-validation",
        parameter_specs=params,
        observation=observation,
        max_evaluations=int(config["instrument_count_validation"]["max_evaluations"]),
        relative_solution_tolerance=float(
            config["instrument_count_validation"]["relative_solution_tolerance"]
        ),
        validation_scope="same_model_synthetic_cycle",
    )
    elapsed = time.perf_counter() - started
    estimated = report.result.estimated_physical
    est_te = None if estimated is None else float(estimated["electron_temperature_eV"])
    est_ne = None if estimated is None else float(estimated["electron_density_m3"])
    return {
        "instrument": "p1_visible_nir_4096",
        "status": report.result.status,
        "reason_code": report.result.reason_code,
        "evaluations": int(report.result.evaluations),
        "estimated_temperature_eV": est_te,
        "estimated_density_m3": est_ne,
        "temperature_relative_error": (
            None if est_te is None else abs(est_te - te) / te
        ),
        "density_relative_error": (
            None if est_ne is None else abs(est_ne - ne) / ne
        ),
        "reliability_verdict": report.reliability.verdict,
        "local_full_rank": bool(report.identifiability.is_locally_full_rank),
        "condition_number": float(report.identifiability.condition_number)
        if math.isfinite(float(report.identifiability.condition_number)) else None,
        "engine_accepted": bool(report.accepted),
        "elapsed_s": elapsed,
    }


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
        raise FileExistsError(f"P1-04 run directory exists: {output_dir}")
    config_path = arguments.config.resolve()
    config = _read_config(config_path)
    output_dir.mkdir(parents=True, exist_ok=False)
    started_all = time.perf_counter()
    reference = config["reference_case"]
    n_ar = float(reference["total_argon_m3"])
    sigma_rel = float(reference["relative_observation_sigma"])
    bounds_te = (
        float(config["bounds"]["temperature_eV"][0]),
        float(config["bounds"]["temperature_eV"][1]),
    )
    bounds_ne = (
        float(config["bounds"]["density_m3"][0]),
        float(config["bounds"]["density_m3"][1]),
    )
    nominal_ids, nominal_wavelengths, nominal_nominal_values = _ordered_visible_lines(
        _dataset("nominal"),
        float(reference["electron_temperature_eV"]),
        float(reference["electron_density_m3"]),
        n_ar,
    )
    nominal_predictor = _nominal_predictor(nominal_ids, n_ar)
    ratio_cfg = config["line_ratio_method"]
    numerator_id = str(ratio_cfg["numerator_transition_id"])
    denominator_id = str(ratio_cfg["denominator_transition_id"])
    numerator_index = nominal_ids.index(numerator_id)
    denominator_index = nominal_ids.index(denominator_id)
    table_te = np.linspace(
        float(ratio_cfg["lookup_te_min_eV"]),
        float(ratio_cfg["lookup_te_max_eV"]),
        int(ratio_cfg["lookup_points"]),
    )
    reference_ne_ratio = float(ratio_cfg["reference_ne_m3"])
    table_ratios = []
    for te_value in table_te:
        vector = nominal_predictor({
            "electron_temperature_eV": float(te_value),
            "electron_density_m3": reference_ne_ratio,
        })
        table_ratios.append(float(vector[numerator_index] / vector[denominator_index]))
    table_log_ratio = np.log(np.asarray(table_ratios, dtype=np.float64))
    ridge_cfg = config["ridge_method"]
    train_features = []
    train_targets = []
    for te_value in ridge_cfg["training_temperature_eV"]:
        for ne_value in ridge_cfg["training_density_m3"]:
            vector = nominal_predictor({
                "electron_temperature_eV": float(te_value),
                "electron_density_m3": float(ne_value),
            })
            train_features.append(np.log(np.maximum(vector, 1.0e-300)))
            train_targets.append([math.log(float(te_value)), math.log(float(ne_value))])
    ridge_model = _ridge_fit(
        np.asarray(train_features, dtype=np.float64),
        np.asarray(train_targets, dtype=np.float64),
        float(ridge_cfg["alpha"]),
    )
    rows: list[dict[str, Any]] = []
    noise_seeds = [int(value) for value in reference["noise_seeds"]]
    for case_index, case in enumerate(config["test_cases"]):
        case_id = str(case["case_id"])
        truth_te = float(case["electron_temperature_eV"])
        truth_ne = float(case["electron_density_m3"])
        truth_ids, truth_wavelengths, truth_values = _ordered_visible_lines(
            _dataset(str(case["assumptions"])), truth_te, truth_ne, n_ar,
        )
        if truth_ids != nominal_ids:
            raise ValueError(f"line order mismatch for case {case_id}")
        for seed in noise_seeds:
            rng = np.random.default_rng(seed + 1000 * (case_index + 1))
            noise = np.exp(sigma_rel * rng.standard_normal(truth_values.size) - 0.5 * sigma_rel**2)
            observed_values = truth_values * noise
            sigma = sigma_rel * observed_values
            variance = sigma * sigma
            observation_id = f"p1-04-{case_id}-seed{seed}"
            observation = _observation_from_lines(
                observation_id=observation_id,
                wavelengths_nm=truth_wavelengths,
                values=observed_values,
                variance=variance,
                provenance={
                    "model": "p1-04-noisy-line-proxy",
                    "case_id": case_id,
                    "truth_assumptions": str(case["assumptions"]),
                    "noise_seed": str(seed),
                },
            )
            ratio_te, ratio_ne = _ratio_estimate(
                observed_values,
                table_te,
                table_log_ratio,
                numerator_index,
                denominator_index,
                nominal_predictor,
                reference_ne_ratio,
            )
            wls = _method_problem(
                problem_id=f"p1-04-{case_id}-{seed}-wls",
                predictor=nominal_predictor,
                observation=observation,
                bounds_te=bounds_te,
                bounds_ne=bounds_ne,
                method="wls",
                config=config,
            )
            map_result = _method_problem(
                problem_id=f"p1-04-{case_id}-{seed}-map",
                predictor=nominal_predictor,
                observation=observation,
                bounds_te=bounds_te,
                bounds_ne=bounds_ne,
                method="map",
                config=config,
            )
            ridge_prediction = _ridge_predict(
                ridge_model,
                np.log(np.maximum(observed_values, 1.0e-300)),
            )
            ridge_te = float(math.exp(ridge_prediction[0]))
            ridge_ne = float(math.exp(ridge_prediction[1]))
            wls_te = wls["estimated_temperature_eV"]
            wls_ne = wls["estimated_density_m3"]
            info = _information_diagnostics(
                nominal_predictor,
                observation,
                wls_te if wls_te is not None else 2.0,
                wls_ne if wls_ne is not None else 1.0e17,
                bounds_te,
                bounds_ne,
                relative_step=float(config["information_method"]["finite_difference_relative_step"]),
                acceptance_threshold=float(config["information_method"]["acceptance_relative_std"]),
                confidence_sigma=float(config["information_method"]["confidence_sigma"]),
                truth_te=truth_te,
                truth_ne=truth_ne,
            )
            method_entries = [
                ("line_ratio", ratio_te, ratio_ne, "ok", None, None),
                (
                    "wls",
                    wls["estimated_temperature_eV"],
                    wls["estimated_density_m3"],
                    wls["result"].status,
                    wls["result"].reason_code,
                    wls["elapsed_s"],
                ),
                (
                    "map",
                    map_result["estimated_temperature_eV"],
                    map_result["estimated_density_m3"],
                    map_result["result"].status,
                    map_result["result"].reason_code,
                    map_result["elapsed_s"],
                ),
                ("ridge", ridge_te, ridge_ne, "ok", None, None),
                (
                    "information_ci",
                    wls_te,
                    wls_ne,
                    wls["result"].status if info["available"] else "unavailable",
                    wls["result"].reason_code if info["available"] else "rank_deficient",
                    wls["elapsed_s"],
                ),
            ]
            for method, est_te, est_ne, status, reason, elapsed in method_entries:
                rows.append({
                    "case_id": case_id,
                    "case_kind": str(case["kind"]),
                    "observation_id": observation_id,
                    "noise_seed": seed,
                    "truth_temperature_eV": truth_te,
                    "truth_density_m3": truth_ne,
                    "method": method,
                    "status": status,
                    "reason_code": reason,
                    "estimated_temperature_eV": est_te,
                    "estimated_density_m3": est_ne,
                    "temperature_relative_error": (
                        None if est_te is None else abs(est_te - truth_te) / truth_te
                    ),
                    "density_relative_error": (
                        None if est_ne is None else abs(est_ne - truth_ne) / truth_ne
                    ),
                    "relative_std_te_log": (
                        info["relative_std_te_log"] if method == "information_ci" else None
                    ),
                    "relative_std_ne_log": (
                        info["relative_std_ne_log"] if method == "information_ci" else None
                    ),
                    "coverage_te": (
                        info["coverage_te"] if method == "information_ci" else None
                    ),
                    "coverage_ne": (
                        info["coverage_ne"] if method == "information_ci" else None
                    ),
                    "information_accepted": (
                        info["accepted"] if method == "information_ci" else None
                    ),
                    "interval_temperature_low_eV": (
                        info["interval_temperature_low_eV"] if method == "information_ci" else None
                    ),
                    "interval_temperature_high_eV": (
                        info["interval_temperature_high_eV"] if method == "information_ci" else None
                    ),
                    "interval_density_low_m3": (
                        info["interval_density_low_m3"] if method == "information_ci" else None
                    ),
                    "interval_density_high_m3": (
                        info["interval_density_high_m3"] if method == "information_ci" else None
                    ),
                    "elapsed_s": elapsed,
                })
    _save_table(output_dir / "method_comparison_observations.csv", rows)
    instrument_validation = _p1_instrument_validation(config)
    _save_document(output_dir / "instrument_count_validation.json", instrument_validation)
    summaries: dict[str, Any] = {}
    for kind in ("all", "in_domain", "rate_mismatch"):
        kind_rows = rows if kind == "all" else [row for row in rows if row["case_kind"] == kind]
        by_method: dict[str, Any] = {}
        for method in ("line_ratio", "wls", "map", "ridge", "information_ci"):
            method_rows = [row for row in kind_rows if row["method"] == method]
            if not method_rows:
                continue
            te_errors = [
                float(row["temperature_relative_error"]) for row in method_rows
                if row["temperature_relative_error"] is not None
            ]
            ne_errors = [
                float(row["density_relative_error"]) for row in method_rows
                if row["density_relative_error"] is not None
            ]
            info_rows = [row for row in method_rows if row["method"] == "information_ci"]
            by_method[method] = {
                "observation_count": len(method_rows),
                "estimates_available": len(te_errors),
                "mean_temperature_relative_error": (
                    float(np.mean(te_errors)) if te_errors else None
                ),
                "median_temperature_relative_error": (
                    float(np.median(te_errors)) if te_errors else None
                ),
                "max_temperature_relative_error": max(te_errors) if te_errors else None,
                "mean_density_relative_error": (
                    float(np.mean(ne_errors)) if ne_errors else None
                ),
                "median_density_relative_error": (
                    float(np.median(ne_errors)) if ne_errors else None
                ),
                "max_density_relative_error": max(ne_errors) if ne_errors else None,
                "coverage_te_fraction": (
                    float(np.mean([bool(row["coverage_te"]) for row in info_rows]))
                    if info_rows else None
                ),
                "coverage_ne_fraction": (
                    float(np.mean([bool(row["coverage_ne"]) for row in info_rows]))
                    if info_rows else None
                ),
                "information_accepted_fraction": (
                    float(np.mean([bool(row["information_accepted"]) for row in info_rows]))
                    if info_rows else None
                ),
            }
        summaries[kind] = by_method
    elapsed = time.perf_counter() - started_all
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
        "observation_count": len(rows) // 5,
        "method_row_count": len(rows),
        "noise_model": (
            "Log-normal multiplicative relative noise with sigma=5% on deterministic "
            "29-line radiance vectors; identical observations shared by all methods."
        ),
        "ml_baseline_note": (
            "scikit-learn is not a project dependency; the ML baseline is a closed-form "
            "Ridge regression in the existing project style, not a Random Forest claim."
        ),
        "summaries": summaries,
        "instrument_count_validation": instrument_validation,
        "total_elapsed_s": elapsed,
    }
    _save_document(output_dir / "method_comparison_summary.json", summary)
    _save_document(output_dir / "config.snapshot.json", {
        "run_id": run_id,
        "config_path": str(config_path.relative_to(ROOT)),
        "config_sha256": hashlib.sha256(config_path.read_bytes()).hexdigest(),
        "evidence_level": "E3",
    })
    print(json.dumps({
        "run_id": run_id,
        "output_root": str(output_dir.relative_to(ROOT)),
        "observation_count": summary["observation_count"],
        "method_row_count": len(rows),
        "summaries": summaries,
        "instrument_count_validation": instrument_validation,
        "total_elapsed_s": elapsed,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""ATM-03 synthetic parameter inversion: same-model and cross-model mismatch study.

Reuses the existing unified inference stack (``solve_coupled_cr_inversion`` for
same-model cycles and ``solve_inference_problem`` + local identifiability for
controlled cross-model mismatch). All observations are synthetic E3 outputs;
no experimental E4-E6 claim is made and no missing data are fabricated.
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import json
import math
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

import numpy as np

from arspectwin.forward import forward_spectrum
from arspectwin.identifiability.scene_identifiability import (
    analyze_local_identifiability,
)
from arspectwin.infer.mismatch_diagnostics import assess_diagnostic_reliability
from arspectwin.infer.unified_problem import (
    BoundInferenceProblem,
    ParameterSpec,
    solve_inference_problem,
)
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.ar_coupled_theory import (
    ATM01Assumptions,
    build_atm01_experiment_spec,
    build_atm01_instrument,
)
from arspectwin.simulate.ar_eedf_theory import (
    build_atm02_distributions,
    run_public_15state_eedf_case,
)
from arspectwin.simulate.coupled_cr_experiment import (
    make_coupled_cr_forward_predictor,
    make_coupled_cr_inference_problem,
    make_coupled_cr_observation,
)
from arspectwin.simulate.coupled_cr_inversion import solve_coupled_cr_inversion
from arspectwin.simulate.m2_public_sources import M2PublicSourceRepository
from arspectwin.spectra.contract_v2 import SpectralGridDeclaration, spectrum_v2
from arspectwin.spectra.coordinates import SpectralDensityUnit
from arspectwin.spectra.tau import synthetic_test_optical_depth

ROOT = Path(__file__).resolve().parents[1]
BASE_OUTPUT = ROOT / "outputs" / "atm03-inversion-study-v0.1.0"
FULL_DATASET_CONFIG = (
    ROOT / "configs" / "datasets" / "atm03_aligned_theory_full_v0.1.0.yaml"
)
BASE_ASSUMPTIONS = ATM01Assumptions().validated()
TOTAL_ARGON_M3 = 1.0e18
LINE_OF_SIGHT_M = 0.05
SAME_MODEL_CASES = (
    ("same-te2-neLow", 2.0, 1.3895e17),
    ("same-te2-neHigh", 2.0, 5.1795e17),
    ("same-te3-neLow", 3.0, 1.3895e17),
    ("same-te3-neHigh", 3.0, 5.1795e17),
)
RATE_MISMATCH_CASE = ("cross-rate-independent-tbr", 2.0, 1.3895e17)
EEDF_MISMATCH_CASE = ("cross-eedf-druyvesteyn", 2.0, 1.0e17)


def _format_number(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, (bool, np.bool_)):
        return "true" if bool(value) else "false"
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        number = float(value)
        return format(number, ".17g") if math.isfinite(number) else ""
    return value


def write_table(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    columns = list(rows[0].keys())
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(columns)
        for row in rows:
            writer.writerow([
                _format_number(row.get(column)) for column in columns
            ])


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
        + "\n",
        encoding="utf-8",
        newline="\n",
    )


def _parameter_pair(
    temperature: float,
    density: float,
    *,
    te_initial: float,
    ne_initial: float,
    te_bounds: tuple[float, float] = (1.5, 4.0),
    ne_bounds: tuple[float, float] = (5.0e16, 1.0e18),
) -> tuple[ParameterSpec, ParameterSpec]:
    return (
        ParameterSpec(
            name="electron_temperature_eV",
            unit="eV",
            role="free",
            value=float(np.clip(te_initial, te_bounds[0] * 1.001, te_bounds[1] * 0.999)),
            lower=te_bounds[0],
            upper=te_bounds[1],
            transform="log",
            scale=1.0,
        ),
        ParameterSpec(
            name="electron_density_m3",
            unit="m-3",
            role="free",
            value=float(np.clip(ne_initial, ne_bounds[0] * 1.001, ne_bounds[1] * 0.999)),
            lower=ne_bounds[0],
            upper=ne_bounds[1],
            transform="log",
            scale=1.0,
        ),
    )


def _error_metrics(truth: dict[str, float], estimated: dict[str, float] | None) -> dict[str, Any]:
    if estimated is None:
        return {
            "estimated_temperature_eV": None,
            "estimated_density_m3": None,
            "temperature_abs_error_eV": None,
            "temperature_relative_error": None,
            "density_abs_error_m3": None,
            "density_relative_error": None,
        }
    est_te = float(estimated["electron_temperature_eV"])
    est_ne = float(estimated["electron_density_m3"])
    true_te = truth["electron_temperature_eV"]
    true_ne = truth["electron_density_m3"]
    return {
        "estimated_temperature_eV": est_te,
        "estimated_density_m3": est_ne,
        "temperature_abs_error_eV": abs(est_te - true_te),
        "temperature_relative_error": abs(est_te - true_te) / true_te,
        "density_abs_error_m3": abs(est_ne - true_ne),
        "density_relative_error": abs(est_ne - true_ne) / true_ne,
    }


def _common_row(
    *,
    case_id: str,
    mode: str,
    truth_model: str,
    fit_model: str,
    truth_temperature: float,
    truth_density: float,
    parameters: tuple[ParameterSpec, ParameterSpec],
    result: Any,
    identifiability: Any,
    reliability: Any,
    elapsed_s: float,
    validation_scope: str,
    interval: dict[str, tuple[float, float]] | None,
) -> dict[str, Any]:
    truth = {
        "electron_temperature_eV": truth_temperature,
        "electron_density_m3": truth_density,
    }
    estimated = (
        None if result.estimated_physical is None
        else {key: float(value) for key, value in result.estimated_physical.items()}
    )
    metrics = _error_metrics(truth, estimated)
    return {
        "case_id": case_id,
        "mode": mode,
        "truth_model": truth_model,
        "fit_model": fit_model,
        "validation_scope": validation_scope,
        "truth_temperature_eV": truth_temperature,
        "truth_density_m3": truth_density,
        "initial_temperature_eV": parameters[0].value,
        "initial_density_m3": parameters[1].value,
        "status": result.status,
        "reason_code": result.reason_code,
        "evaluations": result.evaluations,
        **metrics,
        "local_full_rank": bool(identifiability.is_locally_full_rank),
        "data_effective_rank": int(identifiability.data_effective_rank),
        "condition_number": (
            float(identifiability.condition_number)
            if identifiability.condition_number is not None
            and math.isfinite(float(identifiability.condition_number))
            else None
        ),
        "reliability_verdict": reliability.verdict,
        "rejection_reasons": ";".join(reliability.rejection_reasons),
        "caution_reasons": ";".join(reliability.caution_reasons),
        "accepted": bool(
            result.status == "converged"
            and reliability.verdict == "reliable_under_model_assumptions"
            and identifiability.is_locally_full_rank
        ),
        "interval_temperature_low_eV": (
            None if interval is None else interval["electron_temperature_eV"][0]
        ),
        "interval_temperature_high_eV": (
            None if interval is None else interval["electron_temperature_eV"][1]
        ),
        "interval_density_low_m3": (
            None if interval is None else interval["electron_density_m3"][0]
        ),
        "interval_density_high_m3": (
            None if interval is None else interval["electron_density_m3"][1]
        ),
        "reduced_statistic": result.reduced_statistic,
        "elapsed_s": elapsed_s,
    }


def run_same_model_case(
    case_id: str,
    truth_te: float,
    truth_ne: float,
    *,
    max_evaluations: int,
) -> tuple[dict[str, Any], dict[str, Any]]:
    spec = build_atm01_experiment_spec(
        experiment_id=f"atm03-inv-{case_id}",
        mode="steady",
        electron_temperature_eV=truth_te,
        electron_density_m3=truth_ne,
        total_argon_m3=TOTAL_ARGON_M3,
        assumptions=BASE_ASSUMPTIONS,
    )
    observation = make_coupled_cr_observation(
        spec,
        {
            "electron_temperature_eV": truth_te,
            "electron_density_m3": truth_ne,
        },
        observation_id=f"{case_id}-obs",
        noisy_seed=None,
        noise_model="synthetic_poisson_variance",
    )
    parameters = _parameter_pair(
        truth_te, truth_ne,
        te_initial=0.85 * truth_te,
        ne_initial=0.70 * truth_ne,
    )
    started = time.perf_counter()
    report = solve_coupled_cr_inversion(
        spec,
        problem_id=f"atm03-inv-{case_id}",
        parameter_specs=parameters,
        observation=observation,
        max_evaluations=max_evaluations,
        relative_solution_tolerance=1.0e-3,
        validation_scope="same_model_synthetic_cycle",
    )
    elapsed = time.perf_counter() - started
    interval = report.confidence_intervals_1sigma_physical
    row = _common_row(
        case_id=case_id,
        mode="same_model",
        truth_model="aligned_23state_nominal",
        fit_model="aligned_23state_nominal",
        truth_temperature=truth_te,
        truth_density=truth_ne,
        parameters=parameters,
        result=report.result,
        identifiability=report.identifiability,
        reliability=report.reliability,
        elapsed_s=elapsed,
        validation_scope=report.validation_scope,
        interval=interval,
    )
    details = {
        "row": row,
        "inverse_crime_notice": report.inverse_crime_notice,
        "reduced_statistic": report.result.reduced_statistic,
        "degrees_of_freedom": report.result.degrees_of_freedom,
        "max_abs_whitened_residual": report.reliability.max_abs_whitened_residual,
        "gof_upper_p_value": report.reliability.gof_upper_p_value,
        "lag1_residual_autocorrelation": report.reliability.lag1_residual_autocorrelation,
        "estimated_physical": (
            None if report.result.estimated_physical is None
            else {key: float(value) for key, value in report.result.estimated_physical.items()}
        ),
    }
    return row, details


def run_cross_model_rate_case(
    case_id: str,
    truth_te: float,
    truth_ne: float,
    *,
    max_evaluations: int,
) -> tuple[dict[str, Any], dict[str, Any]]:
    truth_assumptions = dataclasses.replace(
        BASE_ASSUMPTIONS,
        ionization_scale=3.0,
        stepwise_ionization_scale=3.0,
        tbr_mode="independent_scale",
        tbr_scale=10.0,
    ).validated()
    truth_spec = build_atm01_experiment_spec(
        experiment_id=f"atm03-inv-truth-{case_id}",
        mode="steady",
        electron_temperature_eV=truth_te,
        electron_density_m3=truth_ne,
        total_argon_m3=TOTAL_ARGON_M3,
        assumptions=truth_assumptions,
    )
    truth_observation = make_coupled_cr_observation(
        truth_spec,
        {
            "electron_temperature_eV": truth_te,
            "electron_density_m3": truth_ne,
        },
        observation_id=f"{case_id}-truth-obs",
        noisy_seed=None,
        noise_model="synthetic_poisson_variance",
    )
    fit_spec = build_atm01_experiment_spec(
        experiment_id=f"atm03-inv-fit-{case_id}",
        mode="steady",
        electron_temperature_eV=truth_te,
        electron_density_m3=truth_ne,
        total_argon_m3=TOTAL_ARGON_M3,
        assumptions=BASE_ASSUMPTIONS,
    )
    parameters = _parameter_pair(
        truth_te, truth_ne,
        te_initial=0.85 * truth_te,
        ne_initial=0.70 * truth_ne,
    )
    problem = make_coupled_cr_inference_problem(
        fit_spec,
        problem_id=f"atm03-inv-{case_id}",
        parameter_specs=parameters,
        max_evaluations=max_evaluations,
        relative_solution_tolerance=1.0e-3,
    )
    bound = BoundInferenceProblem(
        problem=problem,
        observation=truth_observation,
        forward_predictor=make_coupled_cr_forward_predictor(fit_spec),
    )
    started = time.perf_counter()
    result = solve_inference_problem(bound)
    elapsed = time.perf_counter() - started
    evaluation = {
        item.name: float(
            (result.estimated_physical or {}).get(item.name, item.value)
        )
        for item in parameters
    }
    if result.estimated_physical is None:
        evaluation = {item.name: float(item.value) for item in parameters}
    identifiability = analyze_local_identifiability(
        bound,
        evaluation_physical=evaluation,
        relative_steps=1.0e-4,
        relative_threshold=1.0e-8,
    )
    reliability = assess_diagnostic_reliability(
        result, is_locally_full_rank=identifiability.is_locally_full_rank,
    )
    row = _common_row(
        case_id=case_id,
        mode="cross_model_rate_assumption_mismatch",
        truth_model="aligned_23state_ion_scale3_independent_tbr_scale10",
        fit_model="aligned_23state_nominal",
        truth_temperature=truth_te,
        truth_density=truth_ne,
        parameters=parameters,
        result=result,
        identifiability=identifiability,
        reliability=reliability,
        elapsed_s=elapsed,
        validation_scope="cross_model_synthetic_mismatch",
        interval=None,
    )
    return row, {
        "row": row,
        "truth_provenance_kinetics_payload": truth_observation.source_provenance.get(
            "kinetics_payload_sha256"
        ),
        "fit_provenance_not_used_for_binding": True,
        "note": (
            "Truth and fitting models intentionally differ; observation binding validation "
            "is bypassed by design for this controlled synthetic model-mismatch study."
        ),
    }


@dataclasses.dataclass(frozen=True)
class _InversionRadianceSource:
    wavelength_m: np.ndarray
    spectral_density_W_m2_sr_m: np.ndarray
    wavelength_medium: WavelengthMedium
    photon_energy_convention: Any


def _eedf_observation_counts(
    reference_temperature_eV: float,
    electron_density_m3: float,
    *,
    instrument: Any,
) -> tuple[np.ndarray, dict[str, Any]]:
    loaded = M2PublicSourceRepository.for_project_root(ROOT).load_public_inputs()
    specs = build_atm02_distributions(reference_temperature_eV)
    distribution = next(
        spec for spec in specs if spec.name == "druyvesteyn_same_mean"
    )
    bounds = (
        float(instrument.pixel_edges_m[0]),
        float(instrument.pixel_edges_m[-1]),
    )
    case = run_public_15state_eedf_case(
        loaded,
        distribution.distribution,
        distribution_name=distribution.name,
        case_id="atm03-inv-cross-eedf-truth",
        energy_gap_convention="atomic_gap",
        electron_density_m3=electron_density_m3,
        neutral_argon_density_m3=1.0e21,
        line_of_sight_m=LINE_OF_SIGHT_M,
        wavelength_medium=WavelengthMedium.VACUUM,
        source_bounds_m=bounds,
        sampling_fwhm_m=0.10e-9,
        intrinsic_gaussian_sigma_pm=20.0,
        source_grid_points=501,
    )
    waveform = np.asarray(case.result.source_wavelength_m, dtype=np.float64)
    density = np.asarray(
        case.result.intrinsic.spectral_density_W_m2_sr_m, dtype=np.float64,
    )
    source = _InversionRadianceSource(
        wavelength_m=waveform,
        spectral_density_W_m2_sr_m=density,
        wavelength_medium=WavelengthMedium.VACUUM,
        photon_energy_convention=case.result.intrinsic.photon_energy_convention,
    )
    grid = SpectralGridDeclaration(
        wavelength_medium=WavelengthMedium.VACUUM,
        photon_energy_convention=case.result.intrinsic.photon_energy_convention,
        spectral_density_unit=SpectralDensityUnit.PER_METRE,
    )
    spectrum = spectrum_v2(source, grid=grid)
    tau = synthetic_test_optical_depth(
        waveform,
        wavelength_medium=WavelengthMedium.VACUUM,
        scale=0.0,
        source_id="atm03-inversion-zero-tau",
        confirm_test_only=True,
    )
    forward = forward_spectrum(
        spectrum, tau, instrument_model=instrument, rng=None,
    )
    observation = forward.instrument_observation
    if observation is None:
        raise ValueError("EEDF truth forward produced no instrument observation")
    return np.asarray(observation.expected_linear_counts, dtype=np.float64), {
        "distribution": distribution.name,
        "reference_temperature_eV": reference_temperature_eV,
        "electron_density_m3": electron_density_m3,
        "mean_energy_eV": distribution.mean_energy_eV,
        "public_binding_count": len(loaded.source_bindings),
    }


def run_cross_model_eedf_case(
    case_id: str,
    truth_te: float,
    truth_ne: float,
    *,
    max_evaluations: int,
) -> tuple[dict[str, Any], dict[str, Any]]:
    fit_spec = build_atm01_experiment_spec(
        experiment_id=f"atm03-inv-fit-{case_id}",
        mode="steady",
        electron_temperature_eV=truth_te,
        electron_density_m3=truth_ne,
        total_argon_m3=TOTAL_ARGON_M3,
        assumptions=BASE_ASSUMPTIONS,
    )
    instrument = build_atm01_instrument()
    base_observation = make_coupled_cr_observation(
        fit_spec,
        {
            "electron_temperature_eV": truth_te,
            "electron_density_m3": truth_ne,
        },
        observation_id=f"{case_id}-base-binder",
        noisy_seed=None,
        noise_model="synthetic_poisson_variance",
    )
    counts, eedf_meta = _eedf_observation_counts(
        truth_te, truth_ne, instrument=instrument,
    )
    if counts.shape != base_observation.values.shape:
        raise ValueError("EEDF truth counts do not match aligned fit pixel shape")
    provenance = dict(base_observation.source_provenance)
    provenance.update({
        "truth_model": "public_ar1_15state_eedf_druyvesteyn_same_mean",
        "truth_origin": "synthetic_cross_model_mismatch_E3",
        "truth_public_binding_count": str(eedf_meta["public_binding_count"]),
    })
    truth_observation = dataclasses.replace(
        base_observation,
        observation_id=f"{case_id}-truth-obs",
        values=counts,
        raw_counts=counts.copy(),
        variance=np.maximum(counts, 0.0) + 1.0,
        source_provenance=provenance,
    )
    parameters = _parameter_pair(
        truth_te, truth_ne,
        te_initial=1.15 * truth_te,
        ne_initial=1.35 * truth_ne,
    )
    problem = make_coupled_cr_inference_problem(
        fit_spec,
        problem_id=f"atm03-inv-{case_id}",
        parameter_specs=parameters,
        max_evaluations=max_evaluations,
        relative_solution_tolerance=1.0e-3,
    )
    bound = BoundInferenceProblem(
        problem=problem,
        observation=truth_observation,
        forward_predictor=make_coupled_cr_forward_predictor(fit_spec),
    )
    started = time.perf_counter()
    result = solve_inference_problem(bound)
    elapsed = time.perf_counter() - started
    evaluation = {
        item.name: float(
            (result.estimated_physical or {}).get(item.name, item.value)
        )
        for item in parameters
    }
    if result.estimated_physical is None:
        evaluation = {item.name: float(item.value) for item in parameters}
    identifiability = analyze_local_identifiability(
        bound,
        evaluation_physical=evaluation,
        relative_steps=1.0e-4,
        relative_threshold=1.0e-8,
    )
    reliability = assess_diagnostic_reliability(
        result, is_locally_full_rank=identifiability.is_locally_full_rank,
    )
    row = _common_row(
        case_id=case_id,
        mode="cross_model_eedf_shape_mismatch",
        truth_model="public_ar1_15state_eedf_druyvesteyn_same_mean",
        fit_model="aligned_23state_nominal",
        truth_temperature=truth_te,
        truth_density=truth_ne,
        parameters=parameters,
        result=result,
        identifiability=identifiability,
        reliability=reliability,
        elapsed_s=elapsed,
        validation_scope="cross_model_synthetic_mismatch",
        interval=None,
    )
    return row, {
        "row": row,
        "truth_model_metadata": eedf_meta,
        "note": (
            "Truth is public Ar I 15-state Druyvesteyn EEDF synthetic counts; fit model "
            "is aligned 23-state Maxwellian parameterized hypothesis. Binding validation "
            "is intentionally not applied for this cross-model mismatch study."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--dataset-run", type=Path, default=None)
    parser.add_argument("--max-evaluations", type=int, default=120)
    parser.add_argument("--same-max-evaluations", type=int, default=120)
    arguments = parser.parse_args()
    run_id = arguments.run_id or uuid4().hex[:12]
    if len(run_id) != 12 or any(ch not in "0123456789abcdef" for ch in run_id):
        raise ValueError("run_id must be 12 lowercase hexadecimal characters")
    output_root = BASE_OUTPUT / "runs" / run_id
    if output_root.exists():
        raise FileExistsError(f"inversion study directory already exists: {output_root}")
    output_root.mkdir(parents=True, exist_ok=False)
    if not FULL_DATASET_CONFIG.is_file():
        raise FileNotFoundError(f"full dataset config missing: {FULL_DATASET_CONFIG}")
    dataset_reference: dict[str, Any] = {"provided": arguments.dataset_run is not None}
    if arguments.dataset_run is not None:
        if not arguments.dataset_run.is_dir():
            raise FileNotFoundError(f"dataset run directory missing: {arguments.dataset_run}")
        dataset_reference["summary"] = json.loads(
            (arguments.dataset_run / "summary.json").read_text(encoding="utf-8")
        )
    rows: list[dict[str, Any]] = []
    details: list[dict[str, Any]] = []
    started = time.perf_counter()

    def _record(row: dict[str, Any], detail: dict[str, Any]) -> None:
        rows.append(row)
        details.append(detail)
        write_table(output_root / "inversion_results.csv", rows)
        print(
            f"[{row['case_id']}] status={row['status']} evals={row['evaluations']} "
            f"te_rel={row['temperature_relative_error']} "
            f"ne_rel={row['density_relative_error']} "
            f"verdict={row['reliability_verdict']} elapsed={row['elapsed_s']:.2f}s",
            flush=True,
        )

    for case_id, truth_te, truth_ne in SAME_MODEL_CASES:
        row, detail = run_same_model_case(
            case_id, truth_te, truth_ne,
            max_evaluations=arguments.same_max_evaluations,
        )
        _record(row, {"kind": "same_model", **detail})
    row, detail = run_cross_model_rate_case(
        RATE_MISMATCH_CASE[0], RATE_MISMATCH_CASE[1], RATE_MISMATCH_CASE[2],
        max_evaluations=arguments.max_evaluations,
    )
    _record(row, {"kind": "cross_model_rate_assumption_mismatch", **detail})
    row, detail = run_cross_model_eedf_case(
        EEDF_MISMATCH_CASE[0], EEDF_MISMATCH_CASE[1], EEDF_MISMATCH_CASE[2],
        max_evaluations=arguments.max_evaluations,
    )
    _record(row, {"kind": "cross_model_eedf_shape_mismatch", **detail})
    total_elapsed = time.perf_counter() - started
    write_table(output_root / "inversion_results.csv", rows)
    same_rows = [row for row in rows if row["mode"] == "same_model"]
    cross_rows = [row for row in rows if row["mode"] != "same_model"]
    summary = {
        "study_id": "atm03-inversion-study-v0.1.0",
        "run_id": run_id,
        "output_root": str(output_root.relative_to(ROOT)),
        "evidence_level": "E3",
        "synthetic_test_only": True,
        "experimental_validation": False,
        "production_model_release": "not_released",
        "warning": (
            "All observations are synthetic; same-model recovery is an inverse-crime "
            "closed-loop test, cross-model cases are controlled synthetic mismatch tests, "
            "and none are real-plasma diagnostic validation (E4-E6 not claimed)."
        ),
        "dataset_reference": dataset_reference,
        "case_count": len(rows),
        "same_model_case_count": len(same_rows),
        "cross_model_case_count": len(cross_rows),
        "same_model_converged": sum(row["status"] == "converged" for row in same_rows),
        "same_model_full_rank": sum(bool(row["local_full_rank"]) for row in same_rows),
        "same_model_accepted_by_engine": sum(bool(row["accepted"]) for row in same_rows),
        "same_model_max_temperature_relative_error": max(
            (float(row["temperature_relative_error"]) for row in same_rows
             if row["temperature_relative_error"] is not None),
            default=None,
        ),
        "same_model_max_density_relative_error": max(
            (float(row["density_relative_error"]) for row in same_rows
             if row["density_relative_error"] is not None),
            default=None,
        ),
        "cross_model_rows": cross_rows,
        "details": details,
        "total_elapsed_s": total_elapsed,
        "frozen_contract_v2_blob": "7a450905fba892d1a7f920458a69256384c46160",
        "layer_d": "BLOCKED",
        "m2_eedf": "unreviewed",
        "EXP-AR-v1.0.0": "PAUSED_BLOCKED",
    }
    write_json(output_root / "inversion_summary.json", summary)
    write_json(output_root / "config.snapshot.json", {
        "run_id": run_id,
        "full_dataset_config_path": str(FULL_DATASET_CONFIG.relative_to(ROOT)),
        "max_evaluations": arguments.max_evaluations,
        "same_max_evaluations": arguments.same_max_evaluations,
        "same_model_cases": [
            {"case_id": item[0], "truth_temperature_eV": item[1], "truth_density_m3": item[2]}
            for item in SAME_MODEL_CASES
        ],
        "rate_mismatch_case": {
            "case_id": RATE_MISMATCH_CASE[0],
            "truth_temperature_eV": RATE_MISMATCH_CASE[1],
            "truth_density_m3": RATE_MISMATCH_CASE[2],
        },
        "eedf_mismatch_case": {
            "case_id": EEDF_MISMATCH_CASE[0],
            "truth_temperature_eV": EEDF_MISMATCH_CASE[1],
            "truth_density_m3": EEDF_MISMATCH_CASE[2],
        },
        "parameter_bounds": {
            "electron_temperature_eV": [1.5, 4.0],
            "electron_density_m3": [5.0e16, 1.0e18],
        },
    })
    print(json.dumps({
        "run_id": run_id,
        "output_root": str(output_root.relative_to(ROOT)),
        "case_count": len(rows),
        "same_model_converged": summary["same_model_converged"],
        "same_model_full_rank": summary["same_model_full_rank"],
        "same_model_accepted_by_engine": summary["same_model_accepted_by_engine"],
        "same_model_max_temperature_relative_error": summary[
            "same_model_max_temperature_relative_error"
        ],
        "same_model_max_density_relative_error": summary[
            "same_model_max_density_relative_error"
        ],
        "cross_model": [
            {
                "case_id": row["case_id"],
                "status": row["status"],
                "temperature_relative_error": row["temperature_relative_error"],
                "density_relative_error": row["density_relative_error"],
                "reliability_verdict": row["reliability_verdict"],
                "rejection_reasons": row["rejection_reasons"],
            }
            for row in cross_rows
        ],
        "total_elapsed_s": total_elapsed,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

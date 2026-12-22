"""ATM-03 blind-split inversion, perturbation sensitivity and extra mismatch study.

This script reads the local 144-case ATM-03 theoretical dataset run, evaluates
all blind-split cases through the existing inference stack, and adds controlled
initial-parameter, Poisson-noise-seed and cross-model mismatch perturbations.
All observations/models remain synthetic E3 artefacts; no E4-E6 claim is made
and the existing provenance binding is only bypassed for explicitly labeled
cross-model mismatch cases.
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import json
import math
import time
from concurrent.futures import ProcessPoolExecutor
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
OUTPUT_BASE = ROOT / "outputs" / "atm03-blind-robustness-v0.1.0"
FULL_DATASET_CONFIG = (
    ROOT / "configs" / "datasets" / "atm03_aligned_theory_full_v0.1.0.yaml"
)
BASE_ASSUMPTIONS = ATM01Assumptions().validated()
TOTAL_ARGON_M3 = 1.0e18
LINE_OF_SIGHT_M = 0.05
TE_BOUNDS = (1.0, 4.5)
NE_BOUNDS = (1.0e15, 1.0e22)
INITIAL_TEMPERATURE_EV = 2.0
INITIAL_DENSITY_M3 = 1.0e18
RELATIVE_TOLERANCE = 1.0e-3
PARAMETER_STARTS = (
    ("start-center", 2.0, 1.0e18),
    ("start-low-low", 1.2, 1.0e17),
    ("start-high-high", 3.0, 3.0e18),
    ("start-low-high", 1.2, 3.0e18),
)
NOISE_CASE_ID = "atm03-full-core_aligned_23state-0020"
NOISE_SEEDS = (101, 102)
RESULT_COLUMNS = (
    "case_id",
    "study_group",
    "dataset_sample_id",
    "split",
    "layer",
    "validation_scope",
    "truth_model",
    "fit_model",
    "truth_temperature_eV",
    "truth_density_m3",
    "initial_temperature_eV",
    "initial_density_m3",
    "observation_kind",
    "observation_seed",
    "status",
    "reason_code",
    "evaluations",
    "estimated_temperature_eV",
    "estimated_density_m3",
    "temperature_abs_error_eV",
    "temperature_relative_error",
    "density_abs_error_m3",
    "density_relative_error",
    "local_full_rank",
    "data_effective_rank",
    "condition_number",
    "reliability_verdict",
    "rejection_reasons",
    "caution_reasons",
    "engine_accepted",
    "recovery_within_5pct",
    "reduced_statistic",
    "interval_temperature_low_eV",
    "interval_temperature_high_eV",
    "interval_density_low_m3",
    "interval_density_high_m3",
    "elapsed_s",
)


@dataclasses.dataclass(frozen=True)
class _BlindRadianceSource:
    wavelength_m: np.ndarray
    spectral_density_W_m2_sr_m: np.ndarray
    wavelength_medium: WavelengthMedium
    photon_energy_convention: Any
    component_tag: str = "atm03-blind-robustness"


def _cell_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (bool, np.bool_)):
        return "true" if bool(value) else "false"
    if isinstance(value, (float, np.floating)):
        number = float(value)
        return repr(number) if math.isfinite(number) else ""
    return str(value)


def _append_result_row(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    needs_header = not path.exists() or path.stat().st_size == 0
    with path.open("a", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(RESULT_COLUMNS))
        if needs_header:
            writer.writeheader()
        writer.writerow({key: _cell_text(row.get(key)) for key in RESULT_COLUMNS})


def _dump_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(
        payload, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False,
    )
    path.write_text(encoded + "\n", encoding="utf-8", newline="\n")


def _parameter_specs(temperature: float, density: float) -> tuple[ParameterSpec, ParameterSpec]:
    te_spec = ParameterSpec(
        name="electron_temperature_eV",
        unit="eV",
        role="free",
        value=float(np.clip(temperature, TE_BOUNDS[0] * 1.001, TE_BOUNDS[1] * 0.999)),
        lower=TE_BOUNDS[0],
        upper=TE_BOUNDS[1],
        transform="log",
        scale=1.0,
    )
    ne_spec = ParameterSpec(
        name="electron_density_m3",
        unit="m-3",
        role="free",
        value=float(np.clip(density, NE_BOUNDS[0] * 1.001, NE_BOUNDS[1] * 0.999)),
        lower=NE_BOUNDS[0],
        upper=NE_BOUNDS[1],
        transform="log",
        scale=1.0,
    )
    return te_spec, ne_spec


def _build_fit_spec(
    experiment_id: str,
    assumptions: ATM01Assumptions = BASE_ASSUMPTIONS,
) -> Any:
    return build_atm01_experiment_spec(
        experiment_id=experiment_id,
        mode="steady",
        electron_temperature_eV=INITIAL_TEMPERATURE_EV,
        electron_density_m3=INITIAL_DENSITY_M3,
        total_argon_m3=TOTAL_ARGON_M3,
        assumptions=assumptions,
    )


def _recovery_metrics(
    truth: dict[str, float], estimated: dict[str, float] | None,
) -> dict[str, Any]:
    if estimated is None:
        return {
            "estimated_temperature_eV": None,
            "estimated_density_m3": None,
            "temperature_abs_error_eV": None,
            "temperature_relative_error": None,
            "density_abs_error_m3": None,
            "density_relative_error": None,
            "recovery_within_5pct": None,
        }
    est_te = float(estimated["electron_temperature_eV"])
    est_ne = float(estimated["electron_density_m3"])
    true_te = truth["electron_temperature_eV"]
    true_ne = truth["electron_density_m3"]
    te_rel = abs(est_te - true_te) / true_te
    ne_rel = abs(est_ne - true_ne) / true_ne
    return {
        "estimated_temperature_eV": est_te,
        "estimated_density_m3": est_ne,
        "temperature_abs_error_eV": abs(est_te - true_te),
        "temperature_relative_error": te_rel,
        "density_abs_error_m3": abs(est_ne - true_ne),
        "density_relative_error": ne_rel,
        "recovery_within_5pct": bool(te_rel <= 0.05 and ne_rel <= 0.05),
    }


def _row_from_result(
    *,
    case_id: str,
    study_group: str,
    dataset_sample_id: str,
    split: str,
    layer: str,
    validation_scope: str,
    truth_model: str,
    fit_model: str,
    truth_temperature_eV: float,
    truth_density_m3: float,
    parameter_specs: tuple[ParameterSpec, ParameterSpec],
    result: Any,
    identifiability: Any,
    reliability: Any,
    observation_kind: str,
    observation_seed: int | None,
    interval: dict[str, tuple[float, float]] | None,
    elapsed_s: float,
) -> dict[str, Any]:
    truth = {
        "electron_temperature_eV": float(truth_temperature_eV),
        "electron_density_m3": float(truth_density_m3),
    }
    estimated = (
        None if result.estimated_physical is None
        else {key: float(value) for key, value in result.estimated_physical.items()}
    )
    metrics = _recovery_metrics(truth, estimated)
    engine_accepted = bool(
        result.status == "converged"
        and result.estimated_physical is not None
        and reliability.verdict == "reliable_under_model_assumptions"
        and identifiability.is_locally_full_rank
    )
    condition = (
        float(identifiability.condition_number)
        if identifiability.condition_number is not None
        and math.isfinite(float(identifiability.condition_number))
        else None
    )
    row: dict[str, Any] = {
        "case_id": case_id,
        "study_group": study_group,
        "dataset_sample_id": dataset_sample_id,
        "split": split,
        "layer": layer,
        "validation_scope": validation_scope,
        "truth_model": truth_model,
        "fit_model": fit_model,
        "truth_temperature_eV": float(truth_temperature_eV),
        "truth_density_m3": float(truth_density_m3),
        "initial_temperature_eV": float(parameter_specs[0].value),
        "initial_density_m3": float(parameter_specs[1].value),
        "observation_kind": observation_kind,
        "observation_seed": observation_seed,
        "status": result.status,
        "reason_code": result.reason_code,
        "evaluations": result.evaluations,
        **metrics,
        "local_full_rank": bool(identifiability.is_locally_full_rank),
        "data_effective_rank": int(identifiability.data_effective_rank),
        "condition_number": condition,
        "reliability_verdict": reliability.verdict,
        "rejection_reasons": ";".join(reliability.rejection_reasons),
        "caution_reasons": ";".join(reliability.caution_reasons),
        "engine_accepted": engine_accepted,
        "reduced_statistic": result.reduced_statistic,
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
        "elapsed_s": elapsed_s,
    }
    return row


def _load_dataset_run(run_dir: Path) -> dict[str, Any]:
    if not run_dir.is_dir():
        raise FileNotFoundError(f"dataset run directory missing: {run_dir}")
    sample_rows = list(csv.DictReader(
        (run_dir / "sample_index.csv").open(encoding="utf-8")
    ))
    observations_npz = np.load(run_dir / "instrument_observations.npz", allow_pickle=False)
    observations = {name: np.asarray(observations_npz[name]) for name in observations_npz.files}
    aligned_ids = [str(value) for value in observations["aligned_sample_ids"]]
    eedf_ids = [str(value) for value in observations["eedf_sample_ids"]]
    verification_path = run_dir / "verification.json"
    verification = (
        json.loads(verification_path.read_text(encoding="utf-8"))
        if verification_path.is_file() else {}
    )
    blind_rows = [row for row in sample_rows if row["split"] == "blind"]
    if len(sample_rows) != 144 or len(blind_rows) != 26:
        raise ValueError(
            f"expected 144 total / 26 blind rows, got {len(sample_rows)} / {len(blind_rows)}"
        )
    return {
        "run_dir": run_dir,
        "sample_rows": sample_rows,
        "blind_rows": blind_rows,
        "verification": verification,
        "aligned_index": {sample_id: index for index, sample_id in enumerate(aligned_ids)},
        "eedf_index": {sample_id: index for index, sample_id in enumerate(eedf_ids)},
        **{f"arr_{key}": value for key, value in observations.items()},
    }


def _saved_aligned_expected(dataset: dict[str, Any], sample_id: str) -> np.ndarray:
    index = dataset["aligned_index"][sample_id]
    return np.asarray(dataset["arr_aligned_expected_counts"][index], dtype=np.float64)


def _saved_aligned_sampled(
    dataset: dict[str, Any], sample_id: str, seed: int,
) -> np.ndarray:
    index = dataset["aligned_index"][sample_id]
    key = f"arr_aligned_sampled_counts_seed{seed}"
    return np.asarray(dataset[key][index], dtype=np.float64)


def _saved_eedf_expected(dataset: dict[str, Any], sample_id: str) -> np.ndarray:
    index = dataset["eedf_index"][sample_id]
    return np.asarray(dataset["arr_eedf_expected_counts"][index], dtype=np.float64)


def _saved_eedf_sampled(
    dataset: dict[str, Any], sample_id: str, seed: int,
) -> np.ndarray:
    index = dataset["eedf_index"][sample_id]
    key = f"arr_eedf_sampled_counts_seed{seed}"
    return np.asarray(dataset[key][index], dtype=np.float64)


def _check_saved_aligned(
    values: np.ndarray, saved: np.ndarray, sample_id: str, label: str,
) -> np.ndarray:
    if values.shape != saved.shape or not np.allclose(values, saved, rtol=1e-10, atol=1e-8):
        max_delta = float(np.max(np.abs(values - saved))) if values.shape == saved.shape else None
        raise ValueError(
            f"saved aligned observations differ from regenerated {label} for {sample_id}: "
            f"max_abs_delta={max_delta}"
        )
    return saved


def _blind_core_case(
    dataset: dict[str, Any],
    row: dict[str, Any],
    *,
    max_evaluations: int,
) -> tuple[dict[str, Any], Any]:
    sample_id = row["sample_id"]
    truth_te = float(row["electron_temperature_eV"])
    truth_ne = float(row["electron_density_m3"])
    truth_params = {
        "electron_temperature_eV": truth_te,
        "electron_density_m3": truth_ne,
    }
    fit_spec = _build_fit_spec(sample_id)
    base_observation = make_coupled_cr_observation(
        fit_spec,
        truth_params,
        observation_id=f"{sample_id}-expected",
        noisy_seed=None,
        noise_model="synthetic_poisson_variance",
    )
    saved_expected = _check_saved_aligned(
        np.asarray(base_observation.values, dtype=np.float64),
        _saved_aligned_expected(dataset, sample_id),
        sample_id,
        "expected counts",
    )
    observation = dataclasses.replace(
        base_observation,
        observation_id=f"{sample_id}-blind-expected",
        values=saved_expected.copy(),
        raw_counts=saved_expected.copy(),
        variance=np.maximum(saved_expected, 0.0) + 1.0,
    )
    params = _parameter_specs(INITIAL_TEMPERATURE_EV, INITIAL_DENSITY_M3)
    started = time.perf_counter()
    report = solve_coupled_cr_inversion(
        fit_spec,
        problem_id=f"atm03-blind-{sample_id}",
        parameter_specs=params,
        observation=observation,
        max_evaluations=max_evaluations,
        relative_solution_tolerance=RELATIVE_TOLERANCE,
        validation_scope="same_model_synthetic_cycle",
    )
    elapsed = time.perf_counter() - started
    result_row = _row_from_result(
        case_id=f"blind-core-{sample_id.rsplit('-', 1)[-1]}",
        study_group="blind_core_same_model",
        dataset_sample_id=sample_id,
        split=row["split"],
        layer=row["layer"],
        validation_scope="same_model_blind_expected_counts",
        truth_model="aligned_23state_nominal",
        fit_model="aligned_23state_nominal",
        truth_temperature_eV=truth_te,
        truth_density_m3=truth_ne,
        parameter_specs=params,
        result=report.result,
        identifiability=report.identifiability,
        reliability=report.reliability,
        observation_kind="dataset_expected_counts",
        observation_seed=None,
        interval=report.confidence_intervals_1sigma_physical,
        elapsed_s=elapsed,
    )
    return result_row, fit_spec


def _blind_charge_case(
    dataset: dict[str, Any],
    row: dict[str, Any],
    *,
    max_evaluations: int,
) -> dict[str, Any]:
    sample_id = row["sample_id"]
    truth_te = float(row["electron_temperature_eV"])
    truth_ne = float(row["electron_density_m3"])
    truth_params = {
        "electron_temperature_eV": truth_te,
        "electron_density_m3": truth_ne,
    }
    truth_assumptions = dataclasses.replace(
        BASE_ASSUMPTIONS,
        ionization_scale=float(row["ionization_scale"]),
        tbr_scale=float(row["tbr_scale"]),
        tbr_mode=str(row["tbr_mode"]),
    ).validated()
    truth_spec = _build_fit_spec(sample_id, assumptions=truth_assumptions)
    base_observation = make_coupled_cr_observation(
        truth_spec,
        truth_params,
        observation_id=f"{sample_id}-expected",
        noisy_seed=None,
        noise_model="synthetic_poisson_variance",
    )
    saved_expected = _check_saved_aligned(
        np.asarray(base_observation.values, dtype=np.float64),
        _saved_aligned_expected(dataset, sample_id),
        sample_id,
        "charge expected counts",
    )
    observation = dataclasses.replace(
        base_observation,
        observation_id=f"{sample_id}-blind-charge-expected",
        values=saved_expected.copy(),
        raw_counts=saved_expected.copy(),
        variance=np.maximum(saved_expected, 0.0) + 1.0,
    )
    fit_spec = _build_fit_spec(sample_id)
    params = _parameter_specs(INITIAL_TEMPERATURE_EV, INITIAL_DENSITY_M3)
    problem = make_coupled_cr_inference_problem(
        fit_spec,
        problem_id=f"atm03-blind-charge-{sample_id}",
        parameter_specs=params,
        max_evaluations=max_evaluations,
        relative_solution_tolerance=RELATIVE_TOLERANCE,
    )
    bound = BoundInferenceProblem(
        problem=problem,
        observation=observation,
        forward_predictor=make_coupled_cr_forward_predictor(fit_spec),
    )
    started = time.perf_counter()
    result = solve_inference_problem(bound)
    elapsed = time.perf_counter() - started
    evaluation = {
        item.name: float((result.estimated_physical or {}).get(item.name, item.value))
        for item in params
    }
    if result.estimated_physical is None:
        evaluation = {item.name: float(item.value) for item in params}
    identifiability = analyze_local_identifiability(
        bound,
        evaluation_physical=evaluation,
        relative_steps=1.0e-4,
        relative_threshold=1.0e-8,
    )
    reliability = assess_diagnostic_reliability(
        result, is_locally_full_rank=identifiability.is_locally_full_rank,
    )
    return _row_from_result(
        case_id=f"blind-charge-{sample_id.rsplit('-', 1)[-1]}",
        study_group="blind_charge_rate_mismatch",
        dataset_sample_id=sample_id,
        split=row["split"],
        layer=row["layer"],
        validation_scope="cross_model_blind_rate_mismatch",
        truth_model=(
            f"aligned_23state_ion_scale_{float(row['ionization_scale']):g}"
            f"_tbr_scale_{float(row['tbr_scale']):g}_independent"
        ),
        fit_model="aligned_23state_nominal",
        truth_temperature_eV=truth_te,
        truth_density_m3=truth_ne,
        parameter_specs=params,
        result=result,
        identifiability=identifiability,
        reliability=reliability,
        observation_kind="dataset_expected_counts",
        observation_seed=None,
        interval=None,
        elapsed_s=elapsed,
    )


def _blind_eedf_case(
    dataset: dict[str, Any],
    row: dict[str, Any],
    *,
    max_evaluations: int,
) -> dict[str, Any]:
    sample_id = row["sample_id"]
    truth_te = float(row["reference_temperature_eV"])
    truth_ne = float(row["electron_density_m3"])
    fit_spec = _build_fit_spec(sample_id)
    base_observation = make_coupled_cr_observation(
        fit_spec,
        None,
        observation_id=f"{sample_id}-structure",
        noisy_seed=None,
        noise_model="synthetic_poisson_variance",
    )
    saved_expected = _saved_eedf_expected(dataset, sample_id)
    if saved_expected.shape != base_observation.values.shape:
        raise ValueError(f"EEDF expected counts shape mismatch for {sample_id}")
    provenance = dict(base_observation.source_provenance)
    provenance.update({
        "truth_model": "public_ar1_15state_eedf",
        "truth_distribution_family": str(row["distribution_family"]),
        "truth_energy_gap_convention": str(row["energy_gap_convention"]),
        "truth_neutral_argon_density_m3": str(row["neutral_argon_density_m3"]),
        "truth_origin": "atm03_full_dataset_blind_split_E3",
    })
    observation = dataclasses.replace(
        base_observation,
        observation_id=f"{sample_id}-blind-eedf-expected",
        values=saved_expected.copy(),
        raw_counts=saved_expected.copy(),
        variance=np.maximum(saved_expected, 0.0) + 1.0,
        source_provenance=provenance,
    )
    params = _parameter_specs(INITIAL_TEMPERATURE_EV, INITIAL_DENSITY_M3)
    problem = make_coupled_cr_inference_problem(
        fit_spec,
        problem_id=f"atm03-blind-eedf-{sample_id}",
        parameter_specs=params,
        max_evaluations=max_evaluations,
        relative_solution_tolerance=RELATIVE_TOLERANCE,
    )
    bound = BoundInferenceProblem(
        problem=problem,
        observation=observation,
        forward_predictor=make_coupled_cr_forward_predictor(fit_spec),
    )
    started = time.perf_counter()
    result = solve_inference_problem(bound)
    elapsed = time.perf_counter() - started
    evaluation = {
        item.name: float((result.estimated_physical or {}).get(item.name, item.value))
        for item in params
    }
    if result.estimated_physical is None:
        evaluation = {item.name: float(item.value) for item in params}
    identifiability = analyze_local_identifiability(
        bound,
        evaluation_physical=evaluation,
        relative_steps=1.0e-4,
        relative_threshold=1.0e-8,
    )
    reliability = assess_diagnostic_reliability(
        result, is_locally_full_rank=identifiability.is_locally_full_rank,
    )
    return _row_from_result(
        case_id=f"blind-eedf-{sample_id.rsplit('-', 1)[-1]}",
        study_group="blind_eedf_shape_mismatch",
        dataset_sample_id=sample_id,
        split=row["split"],
        layer=row["layer"],
        validation_scope="cross_model_blind_eedf_mismatch",
        truth_model=(
            f"public_ar1_15state_{row['distribution_family']}"
            f"_{row['energy_gap_convention']}"
        ),
        fit_model="aligned_23state_nominal",
        truth_temperature_eV=truth_te,
        truth_density_m3=truth_ne,
        parameter_specs=params,
        result=result,
        identifiability=identifiability,
        reliability=reliability,
        observation_kind="dataset_expected_counts",
        observation_seed=None,
        interval=None,
        elapsed_s=elapsed,
    )


def _parameter_perturbation_rows(
    dataset: dict[str, Any],
    row: dict[str, Any],
    *,
    max_evaluations: int,
) -> list[dict[str, Any]]:
    sample_id = row["sample_id"]
    truth_te = float(row["electron_temperature_eV"])
    truth_ne = float(row["electron_density_m3"])
    truth_params = {
        "electron_temperature_eV": truth_te,
        "electron_density_m3": truth_ne,
    }
    fit_spec = _build_fit_spec(sample_id)
    base_observation = make_coupled_cr_observation(
        fit_spec,
        truth_params,
        observation_id=f"{sample_id}-perturbation-base",
        noisy_seed=None,
        noise_model="synthetic_poisson_variance",
    )
    saved_expected = _check_saved_aligned(
        np.asarray(base_observation.values, dtype=np.float64),
        _saved_aligned_expected(dataset, sample_id),
        sample_id,
        "perturbation expected counts",
    )
    observation = dataclasses.replace(
        base_observation,
        observation_id=f"{sample_id}-perturbation-expected",
        values=saved_expected.copy(),
        raw_counts=saved_expected.copy(),
        variance=np.maximum(saved_expected, 0.0) + 1.0,
    )
    rows: list[dict[str, Any]] = []
    for start_id, start_te, start_ne in PARAMETER_STARTS:
        params = _parameter_specs(start_te, start_ne)
        started = time.perf_counter()
        report = solve_coupled_cr_inversion(
            fit_spec,
            problem_id=f"atm03-param-{start_id}",
            parameter_specs=params,
            observation=observation,
            max_evaluations=max_evaluations,
            relative_solution_tolerance=RELATIVE_TOLERANCE,
            validation_scope="same_model_synthetic_cycle",
        )
        elapsed = time.perf_counter() - started
        rows.append(_row_from_result(
            case_id=f"param-{start_id}",
            study_group="parameter_start_perturbation",
            dataset_sample_id=sample_id,
            split=row["split"],
            layer=row["layer"],
            validation_scope="same_model_parameter_start_perturbation",
            truth_model="aligned_23state_nominal",
            fit_model="aligned_23state_nominal",
            truth_temperature_eV=truth_te,
            truth_density_m3=truth_ne,
            parameter_specs=params,
            result=report.result,
            identifiability=report.identifiability,
            reliability=report.reliability,
            observation_kind="dataset_expected_counts",
            observation_seed=None,
            interval=report.confidence_intervals_1sigma_physical,
            elapsed_s=elapsed,
        ))
    return rows


def _noise_perturbation_rows(
    dataset: dict[str, Any],
    row: dict[str, Any],
    *,
    max_evaluations: int,
) -> list[dict[str, Any]]:
    sample_id = row["sample_id"]
    truth_te = float(row["electron_temperature_eV"])
    truth_ne = float(row["electron_density_m3"])
    truth_params = {
        "electron_temperature_eV": truth_te,
        "electron_density_m3": truth_ne,
    }
    fit_spec = _build_fit_spec(sample_id)
    params = _parameter_specs(INITIAL_TEMPERATURE_EV, INITIAL_DENSITY_M3)
    rows: list[dict[str, Any]] = []
    for seed in NOISE_SEEDS:
        base_observation = make_coupled_cr_observation(
            fit_spec,
            truth_params,
            observation_id=f"{sample_id}-sampled-{seed}",
            noisy_seed=seed,
            noise_model="synthetic_poisson_variance",
        )
        saved_sampled = _check_saved_aligned(
            np.asarray(base_observation.values, dtype=np.float64),
            _saved_aligned_sampled(dataset, sample_id, seed),
            sample_id,
            f"sampled counts seed {seed}",
        )
        observation = dataclasses.replace(
            base_observation,
            observation_id=f"{sample_id}-noise-{seed}",
            values=saved_sampled.copy(),
            raw_counts=saved_sampled.copy(),
            variance=np.asarray(base_observation.variance, dtype=np.float64).copy(),
        )
        started = time.perf_counter()
        report = solve_coupled_cr_inversion(
            fit_spec,
            problem_id=f"atm03-noise-{seed}",
            parameter_specs=params,
            observation=observation,
            max_evaluations=max_evaluations,
            relative_solution_tolerance=RELATIVE_TOLERANCE,
            validation_scope="same_model_synthetic_cycle",
        )
        elapsed = time.perf_counter() - started
        rows.append(_row_from_result(
            case_id=f"noise-seed-{seed}",
            study_group="noise_realization_perturbation",
            dataset_sample_id=sample_id,
            split=row["split"],
            layer=row["layer"],
            validation_scope="same_model_noise_realization_perturbation",
            truth_model="aligned_23state_nominal",
            fit_model="aligned_23state_nominal",
            truth_temperature_eV=truth_te,
            truth_density_m3=truth_ne,
            parameter_specs=params,
            result=report.result,
            identifiability=report.identifiability,
            reliability=report.reliability,
            observation_kind=f"dataset_sampled_counts_seed{seed}",
            observation_seed=seed,
            interval=report.confidence_intervals_1sigma_physical,
            elapsed_s=elapsed,
        ))
    return rows


def _public_eedf_counts(
    loaded: Any,
    instrument: Any,
    *,
    distribution_name: str,
    reference_temperature_eV: float,
    electron_density_m3: float,
    neutral_argon_density_m3: float,
    energy_gap_convention: str,
    case_id: str,
) -> tuple[np.ndarray, dict[str, Any]]:
    specs = build_atm02_distributions(reference_temperature_eV)
    distribution = next(item for item in specs if item.name == distribution_name)
    bounds = (
        float(instrument.pixel_edges_m[0]),
        float(instrument.pixel_edges_m[-1]),
    )
    case = run_public_15state_eedf_case(
        loaded,
        distribution.distribution,
        distribution_name=distribution.name,
        case_id=case_id,
        energy_gap_convention=energy_gap_convention,  # type: ignore[arg-type]
        electron_density_m3=electron_density_m3,
        neutral_argon_density_m3=neutral_argon_density_m3,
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
    source = _BlindRadianceSource(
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
        source_id="atm03-blind-zero-tau",
        confirm_test_only=True,
    )
    forward = forward_spectrum(spectrum, tau, instrument_model=instrument, rng=None)
    observation = forward.instrument_observation
    if observation is None:
        raise ValueError("EEDF cross-mismatch forward produced no instrument observation")
    counts = np.asarray(observation.expected_linear_counts, dtype=np.float64)
    metadata = {
        "distribution": distribution.name,
        "reference_temperature_eV": reference_temperature_eV,
        "mean_energy_eV": float(distribution.mean_energy_eV),
        "electron_density_m3": electron_density_m3,
        "neutral_argon_density_m3": neutral_argon_density_m3,
        "energy_gap_convention": energy_gap_convention,
        "public_binding_count": len(loaded.source_bindings),
    }
    return counts, metadata


def _cross_mismatch_rows(
    *,
    max_evaluations: int,
) -> list[dict[str, Any]]:
    loaded = M2PublicSourceRepository.for_project_root(ROOT).load_public_inputs()
    instrument = build_atm01_instrument()
    cases = (
        (
            "cross-15state-maxwellian",
            "maxwellian_reference",
            "atomic_gap",
            "cross_model_15state_vs_23state_topology",
        ),
        (
            "cross-15state-bimaxwellian",
            "bimaxwellian_same_mean",
            "atomic_gap",
            "cross_model_eedf_shape_bimaxwellian",
        ),
        (
            "cross-15state-gap-nominal",
            "maxwellian_reference",
            "nominal_threshold",
            "cross_model_eedf_gap_convention",
        ),
    )
    rows: list[dict[str, Any]] = []
    for case_id, distribution_name, gap_convention, scope in cases:
        sample_id = f"atm03-cross-{case_id}"
        truth_te = 2.0
        truth_ne = 1.0e17
        fit_spec = _build_fit_spec(sample_id)
        base_observation = make_coupled_cr_observation(
            fit_spec,
            None,
            observation_id=f"{sample_id}-structure",
            noisy_seed=None,
            noise_model="synthetic_poisson_variance",
        )
        counts, metadata = _public_eedf_counts(
            loaded,
            instrument,
            distribution_name=distribution_name,
            reference_temperature_eV=truth_te,
            electron_density_m3=truth_ne,
            neutral_argon_density_m3=1.0e21,
            energy_gap_convention=gap_convention,
            case_id=f"atm03-cross-{case_id}",
        )
        if counts.shape != base_observation.values.shape:
            raise ValueError(f"cross-mismatch counts shape differs for {case_id}")
        provenance = dict(base_observation.source_provenance)
        provenance.update({
            "truth_model": f"public_ar1_15state_{distribution_name}_{gap_convention}",
            "truth_origin": "atm03_cross_model_mismatch_E3",
            "truth_public_binding_count": str(metadata["public_binding_count"]),
        })
        observation = dataclasses.replace(
            base_observation,
            observation_id=f"{sample_id}-truth-expected",
            values=counts.copy(),
            raw_counts=counts.copy(),
            variance=np.maximum(counts, 0.0) + 1.0,
            source_provenance=provenance,
        )
        params = _parameter_specs(INITIAL_TEMPERATURE_EV, INITIAL_DENSITY_M3)
        problem = make_coupled_cr_inference_problem(
            fit_spec,
            problem_id=f"atm03-{case_id}",
            parameter_specs=params,
            max_evaluations=max_evaluations,
            relative_solution_tolerance=RELATIVE_TOLERANCE,
        )
        bound = BoundInferenceProblem(
            problem=problem,
            observation=observation,
            forward_predictor=make_coupled_cr_forward_predictor(fit_spec),
        )
        started = time.perf_counter()
        result = solve_inference_problem(bound)
        elapsed = time.perf_counter() - started
        evaluation = {
            item.name: float((result.estimated_physical or {}).get(item.name, item.value))
            for item in params
        }
        if result.estimated_physical is None:
            evaluation = {item.name: float(item.value) for item in params}
        identifiability = analyze_local_identifiability(
            bound,
            evaluation_physical=evaluation,
            relative_steps=1.0e-4,
            relative_threshold=1.0e-8,
        )
        reliability = assess_diagnostic_reliability(
            result, is_locally_full_rank=identifiability.is_locally_full_rank,
        )
        rows.append(_row_from_result(
            case_id=case_id,
            study_group="cross_model_extra_mismatch",
            dataset_sample_id=sample_id,
            split="not_applicable",
            layer="cross_model_synthetic",
            validation_scope=scope,
            truth_model=f"public_ar1_15state_{distribution_name}_{gap_convention}",
            fit_model="aligned_23state_nominal",
            truth_temperature_eV=truth_te,
            truth_density_m3=truth_ne,
            parameter_specs=params,
            result=result,
            identifiability=identifiability,
            reliability=reliability,
            observation_kind="synthetic_expected_counts",
            observation_seed=None,
            interval=None,
            elapsed_s=elapsed,
        ))
    return rows


def _group_summary(rows: list[dict[str, Any]], group: str) -> dict[str, Any]:
    selected = [row for row in rows if row["study_group"] == group]
    if not selected:
        return {"case_count": 0}
    converged = [row for row in selected if row["status"] == "converged"]
    errors_te = [
        float(row["temperature_relative_error"]) for row in selected
        if row["temperature_relative_error"] is not None
    ]
    errors_ne = [
        float(row["density_relative_error"]) for row in selected
        if row["density_relative_error"] is not None
    ]
    return {
        "case_count": len(selected),
        "converged_count": len(converged),
        "blocked_count": len(selected) - len(converged),
        "locally_full_rank_count": sum(bool(row["local_full_rank"]) for row in selected),
        "engine_accepted_count": sum(bool(row["engine_accepted"]) for row in selected),
        "recovery_within_5pct_count": sum(
            bool(row["recovery_within_5pct"]) for row in selected
            if row["recovery_within_5pct"] is not None
        ),
        "reliability_verdict_counts": {
            verdict: sum(row["reliability_verdict"] == verdict for row in selected)
            for verdict in sorted({row["reliability_verdict"] for row in selected})
        },
        "max_temperature_relative_error": max(errors_te) if errors_te else None,
        "max_density_relative_error": max(errors_ne) if errors_ne else None,
        "median_temperature_relative_error": (
            float(np.median(errors_te)) if errors_te else None
        ),
        "median_density_relative_error": (
            float(np.median(errors_ne)) if errors_ne else None
        ),
        "rows": selected,
    }


def _execute_study_task(task: dict[str, Any]) -> list[dict[str, Any]]:
    kind = str(task.get("kind", "unknown"))
    row = task.get("row")
    dataset = task.get("dataset")
    try:
        if kind == "blind":
            if dataset is None or row is None:
                raise ValueError("blind task requires dataset and row")
            max_evaluations = int(task["max_evaluations"])
            if row["layer"] == "core_aligned_23state":
                result_row, _ = _blind_core_case(
                    dataset, row, max_evaluations=max_evaluations,
                )
            elif row["layer"] == "charge_rate_sensitivity_independent_tbr":
                result_row = _blind_charge_case(
                    dataset, row, max_evaluations=max_evaluations,
                )
            else:
                result_row = _blind_eedf_case(
                    dataset, row, max_evaluations=max_evaluations,
                )
            return [result_row]
        if kind == "parameter":
            if dataset is None or row is None:
                raise ValueError("parameter task requires dataset and row")
            return _parameter_perturbation_rows(
                dataset, row, max_evaluations=int(task["max_evaluations"]),
            )
        if kind == "noise":
            if dataset is None or row is None:
                raise ValueError("noise task requires dataset and row")
            return _noise_perturbation_rows(
                dataset, row, max_evaluations=int(task["max_evaluations"]),
            )
        if kind == "cross":
            return _cross_mismatch_rows(max_evaluations=int(task["max_evaluations"]))
        raise ValueError(f"unknown study task kind: {kind}")
    except Exception as error:  # retain a failed task without aborting the batch
        if kind == "blind" and row is not None:
            error_groups = {
                "core_aligned_23state": "blind_core_same_model",
                "charge_rate_sensitivity_independent_tbr": "blind_charge_rate_mismatch",
                "eedf_shape_public_ar1": "blind_eedf_shape_mismatch",
            }
            return [_error_row(
                dataset_sample_id=row["sample_id"],
                study_group=error_groups[row["layer"]],
                layer=row["layer"],
                error=error,
            )]
        group_map = {
            "parameter": "parameter_start_perturbation",
            "noise": "noise_realization_perturbation",
            "cross": "cross_model_extra_mismatch",
        }
        layer = str(row["layer"]) if row is not None else "study_task"
        sample_id = str(row["sample_id"]) if row is not None else "study-task"
        return [_error_row(
            dataset_sample_id=sample_id,
            study_group=group_map.get(kind, "unknown_study_task"),
            layer=layer,
            error=error,
        )]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-run", type=Path, required=True)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--max-evaluations", type=int, default=160)
    parser.add_argument("--noise-max-evaluations", type=int, default=200)
    parser.add_argument("--workers", type=int, default=3)
    arguments = parser.parse_args()
    if arguments.workers < 1:
        raise ValueError("workers must be positive")
    run_id = arguments.run_id or uuid4().hex[:12]
    if len(run_id) != 12 or any(ch not in "0123456789abcdef" for ch in run_id):
        raise ValueError("run_id must be 12 lowercase hexadecimal characters")
    output_dir = OUTPUT_BASE / "runs" / run_id
    if output_dir.exists():
        raise FileExistsError(f"blind robustness run directory already exists: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=False)
    if not FULL_DATASET_CONFIG.is_file():
        raise FileNotFoundError(f"full dataset config missing: {FULL_DATASET_CONFIG}")
    dataset = _load_dataset_run(arguments.dataset_run.resolve())
    rows: list[dict[str, Any]] = []
    started_all = time.perf_counter()
    results_path = output_dir / "blind_robustness_results.csv"

    def _record(row: dict[str, Any]) -> None:
        rows.append(row)
        _append_result_row(results_path, row)
        print(
            f"[{row['study_group']}:{row['case_id']}] status={row['status']} "
            f"evals={row['evaluations']} te_rel={row['temperature_relative_error']} "
            f"ne_rel={row['density_relative_error']} verdict={row['reliability_verdict']} "
            f"elapsed={row['elapsed_s']:.2f}s",
            flush=True,
        )

    blind_rows = list(dataset["blind_rows"])
    blind_rows.sort(key=lambda item: (item["layer"], item["sample_id"]))
    noise_row = next(row for row in blind_rows if row["sample_id"] == NOISE_CASE_ID)
    tasks: list[dict[str, Any]] = []
    for row in blind_rows:
        tasks.append({
            "kind": "blind",
            "dataset": dataset,
            "row": row,
            "max_evaluations": arguments.max_evaluations,
        })
    tasks.append({
        "kind": "parameter",
        "dataset": dataset,
        "row": noise_row,
        "max_evaluations": arguments.max_evaluations,
    })
    tasks.append({
        "kind": "noise",
        "dataset": dataset,
        "row": noise_row,
        "max_evaluations": arguments.noise_max_evaluations,
    })
    tasks.append({
        "kind": "cross",
        "max_evaluations": arguments.max_evaluations,
    })
    if arguments.workers == 1:
        for task in tasks:
            for row in _execute_study_task(task):
                _record(row)
    else:
        with ProcessPoolExecutor(max_workers=arguments.workers) as executor:
            for task_rows in executor.map(_execute_study_task, tasks):
                for row in task_rows:
                    _record(row)
    total_elapsed = time.perf_counter() - started_all
    groups = (
        "blind_core_same_model",
        "blind_charge_rate_mismatch",
        "blind_eedf_shape_mismatch",
        "parameter_start_perturbation",
        "noise_realization_perturbation",
        "cross_model_extra_mismatch",
    )
    summary = {
        "study_id": "atm03-blind-robustness-v0.1.0",
        "run_id": run_id,
        "output_root": str(output_dir.relative_to(ROOT)),
        "evidence_level": "E3",
        "synthetic_test_only": True,
        "experimental_validation": False,
        "production_model_release": "not_released",
        "boundary_notice": (
            "All observations and models are synthetic E3 outputs from the local "
            "144-case ATM-03 theoretical dataset or public Ar I reference topology; "
            "blind cases use dataset expected counts, noise perturbations use the "
            "dataset sampled Poisson counts seeds 101/102, and cross-model cases "
            "intentionally bypass provenance binding only for controlled mismatch "
            "diagnostics. No E4-E6 or production-model approval is claimed."
        ),
        "dataset_run": {
            "path": str(arguments.dataset_run.resolve().relative_to(ROOT))
            if arguments.dataset_run.resolve().is_relative_to(ROOT)
            else str(arguments.dataset_run.resolve()),
            "verification": dataset["verification"],
        },
        "settings": {
            "temperature_bounds_eV": list(TE_BOUNDS),
            "density_bounds_m3": list(NE_BOUNDS),
            "initial_temperature_eV": INITIAL_TEMPERATURE_EV,
            "initial_density_m3": INITIAL_DENSITY_M3,
            "relative_solution_tolerance": RELATIVE_TOLERANCE,
            "max_evaluations": arguments.max_evaluations,
            "noise_max_evaluations": arguments.noise_max_evaluations,
            "workers": arguments.workers,
            "parameter_starts": [
                {"start_id": item[0], "temperature_eV": item[1], "density_m3": item[2]}
                for item in PARAMETER_STARTS
            ],
            "noise_case_id": NOISE_CASE_ID,
            "noise_seeds": list(NOISE_SEEDS),
            "blind_case_count": len(blind_rows),
        },
        "case_count": len(rows),
        "group_summaries": {
            group: _group_summary(rows, group) for group in groups
        },
        "total_elapsed_s": total_elapsed,
        "frozen_contract_v2_blob": "7a450905fba892d1a7f920458a69256384c46160",
        "layer_d": "BLOCKED",
        "m2_eedf": "unreviewed",
        "EXP-AR-v1.0.0": "PAUSED_BLOCKED",
    }
    _dump_json(output_dir / "blind_robustness_summary.json", summary)
    _dump_json(output_dir / "config.snapshot.json", {
        "run_id": run_id,
        "dataset_run": str(arguments.dataset_run),
        "full_dataset_config_path": str(FULL_DATASET_CONFIG.relative_to(ROOT)),
        "settings": summary["settings"],
        "groups": list(groups),
        "evidence_level": "E3",
    })
    print(json.dumps({
        "run_id": run_id,
        "output_root": str(output_dir.relative_to(ROOT)),
        "case_count": len(rows),
        "total_elapsed_s": total_elapsed,
        "group_summaries": {
            group: {
                key: value for key, value in _group_summary(rows, group).items()
                if key != "rows"
            }
            for group in groups
        },
    }, ensure_ascii=False, indent=2))
    return 0


def _error_row(
    *,
    dataset_sample_id: str,
    study_group: str,
    layer: str,
    error: Exception,
) -> dict[str, Any]:
    return {
        "case_id": f"error-{dataset_sample_id}",
        "study_group": study_group,
        "dataset_sample_id": dataset_sample_id,
        "split": "blind",
        "layer": layer,
        "validation_scope": "script_error",
        "truth_model": "",
        "fit_model": "",
        "truth_temperature_eV": None,
        "truth_density_m3": None,
        "initial_temperature_eV": None,
        "initial_density_m3": None,
        "observation_kind": "",
        "observation_seed": None,
        "status": "script_error",
        "reason_code": f"{type(error).__name__}: {error}",
        "evaluations": None,
        "estimated_temperature_eV": None,
        "estimated_density_m3": None,
        "temperature_abs_error_eV": None,
        "temperature_relative_error": None,
        "density_abs_error_m3": None,
        "density_relative_error": None,
        "local_full_rank": None,
        "data_effective_rank": None,
        "condition_number": None,
        "reliability_verdict": "script_error",
        "rejection_reasons": "script_error",
        "caution_reasons": "",
        "engine_accepted": False,
        "recovery_within_5pct": None,
        "reduced_statistic": None,
        "interval_temperature_low_eV": None,
        "interval_temperature_high_eV": None,
        "interval_density_low_m3": None,
        "interval_density_high_m3": None,
        "elapsed_s": 0.0,
    }


if __name__ == "__main__":
    raise SystemExit(main())

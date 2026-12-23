"""P1-06 reliability statistics across scenarios and instrument-count EEDF check (E3).

Evaluates the unchanged reliability gate over 30 noise seeds per model-matched /
mismatched line-radiance scenario, and validates public 15-state EEDF expected
counts against aligned 23-state fits on the P1 4096-pixel instrument.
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

from arspectwin.forward import forward_spectrum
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
from arspectwin.simulate.ar_eedf_theory import (
    build_atm02_distributions,
    run_public_15state_eedf_case,
)
from arspectwin.simulate.coupled_cr_experiment import (
    make_coupled_cr_forward_predictor,
    make_coupled_cr_inference_problem,
    make_coupled_cr_observation,
)
from arspectwin.simulate.m2_public_sources import M2PublicSourceRepository
from arspectwin.spectra.contract_v2 import SpectralGridDeclaration, spectrum_v2
from arspectwin.spectra.coordinates import SpectralDensityUnit
from arspectwin.spectra.tau import synthetic_test_optical_depth

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "configs" / "p1" / "p1_reliability_statistics_v0.1.0.yaml"
OUTPUT_BASE = ROOT / "outputs" / "p1-reliability-statistics-v0.1.0"


@dataclasses.dataclass(frozen=True)
class _EedfRadianceSource:
    wavelength_m: np.ndarray
    spectral_density_W_m2_sr_m: np.ndarray
    wavelength_medium: WavelengthMedium
    photon_energy_convention: Any
    source_tag: str = "p1-06-public-15state"


def _load_config(path: Path) -> dict[str, Any]:
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("evidence_level") != "E3":
        raise ValueError("P1-06 config must be a mapping declaring E3")
    return payload


def _format_cell(value: Any, key: str) -> str:
    if value is None:
        return ""
    if isinstance(value, (bool, np.bool_)):
        return "true" if bool(value) else "false"
    if isinstance(value, (float, np.floating)):
        number = float(value)
        if not math.isfinite(number):
            raise ValueError(f"non-finite CSV field {key}: {number}")
        return f"{number:.17g}"
    return str(value)


def _write_table(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        raise ValueError(f"empty CSV rejected: {path}")
    headers = list(rows[0])
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(headers)
        for row in rows:
            writer.writerow([_format_cell(row[header], header) for header in headers])


def _write_document(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
        + "\n",
        encoding="utf-8",
        newline="\n",
    )


def _assumptions(name: str) -> ATM01Assumptions:
    mapping = {
        "nominal": {},
        "rate_high": {
            "ionization_scale": 3.0,
            "stepwise_ionization_scale": 3.0,
            "tbr_mode": "independent_scale",
            "tbr_scale": 10.0,
        },
        "rate_low": {"ionization_scale": 0.3},
    }
    if name not in mapping:
        raise ValueError(f"unknown assumptions: {name}")
    base = ATM01Assumptions().validated()
    if not mapping[name]:
        return base
    return dataclasses.replace(base, **mapping[name]).validated()


class _NominalLineModel:
    def __init__(self, dataset: Any, n_ar: float) -> None:
        self.dataset = dataset
        self.n_ar = n_ar
        base = solve_atm01_steady(
            dataset, electron_temperature_eV=2.0, electron_density_m3=1.0e17,
            total_argon_m3=n_ar,
        )
        table = atm01_line_table(
            dataset, base.state_ids, base.population_m3, line_of_sight_m=0.05,
        )
        selected = [
            row for row in table
            if row["species"] == "ArI"
            and "resonance_escape" not in str(row["transition_id"])
            and 300.0 <= float(row["wavelength_nm"]) <= 1200.0
        ]
        selected.sort(key=lambda row: float(row["wavelength_nm"]))
        self.ids = [str(row["transition_id"]) for row in selected]
        self.wavelengths = np.asarray(
            [float(row["wavelength_nm"]) for row in selected], dtype=np.float64,
        )

    def model_vector(self, te: float, ne: float, assumptions_name: str = "nominal") -> np.ndarray:
        dataset = self.dataset if assumptions_name == "nominal" else build_atm01_dataset(
            _assumptions(assumptions_name)
        )
        steady = solve_atm01_steady(
            dataset,
            electron_temperature_eV=float(te),
            electron_density_m3=float(ne),
            total_argon_m3=self.n_ar,
        )
        table = atm01_line_table(
            dataset, steady.state_ids, steady.population_m3, line_of_sight_m=0.05,
        )
        lookup = {
            str(row["transition_id"]): float(row["integrated_line_radiance_W_m2_sr"])
            for row in table
        }
        return np.asarray([lookup[item] for item in self.ids], dtype=np.float64)


def _public_truth_vector(
    loaded: Any,
    *,
    distribution_family: str,
    energy_gap_convention: str,
    reference_temperature_eV: float,
    electron_density_m3: float,
    neutral_argon_density_m3: float,
    expected_size: int,
) -> np.ndarray:
    specs = build_atm02_distributions(reference_temperature_eV)
    distribution = next(item for item in specs if item.name == distribution_family)
    case = run_public_15state_eedf_case(
        loaded,
        distribution.distribution,
        distribution_name=distribution.name,
        case_id="p1-06-public-truth",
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
    line_map = case.line_radiance_by_transition
    transitions = [
        item for item in loaded.atomic_loaded.snapshot.transitions
        if item.transition_id in line_map
    ]
    transitions.sort(key=lambda item: float(item.wavelength_nm))
    vector = np.asarray(
        [float(line_map[item.transition_id]) for item in transitions], dtype=np.float64,
    )
    if vector.size != expected_size:
        raise ValueError(f"public truth line count mismatch: {vector.size} != {expected_size}")
    return vector


def _line_observation(
    observation_id: str,
    wavelengths_nm: np.ndarray,
    values: np.ndarray,
    sigma: np.ndarray,
) -> DiagnosticObservation:
    wavelength_m = wavelengths_nm * 1e-9
    channel_hash = hashlib.sha256(
        b"p1-06-line-channels|"
        + np.round(wavelength_m, 15).tobytes()
        + np.round(np.asarray(sigma, dtype=np.float64), 15).tobytes()
    ).hexdigest()
    edges = np.empty(wavelength_m.size + 1, dtype=np.float64)
    edges[0] = wavelength_m[0] * 0.96
    edges[-1] = wavelength_m[-1] * 1.04
    edges[1:-1] = (wavelength_m[:-1] + wavelength_m[1:]) / 2.0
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
        source_provenance={"model": "p1-06-reliability-line-proxy"},
    )


def _fit_scenario_line(
    model: _NominalLineModel,
    observed: np.ndarray,
    sigma: np.ndarray,
    bounds_te: tuple[float, float],
    bounds_ne: tuple[float, float],
    *,
    max_evaluations: int,
    relative_tolerance: float,
    problem_id: str,
) -> dict[str, Any]:
    observation = _line_observation(
        problem_id, model.wavelengths, observed, sigma,
    )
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
    problem = InferenceProblem(
        problem_id=problem_id,
        forward_model=ForwardModelIdentity(
            model_id="p1-06-aligned-line-proxy",
            model_family="custom",
            population_model="aligned_23state_line_proxy",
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
        forward_predictor=lambda physical: model.model_vector(
            physical["electron_temperature_eV"], physical["electron_density_m3"],
        ),
    )
    result = solve_inference_problem(bound)
    if result.estimated_physical is not None:
        evaluation = {
            "electron_temperature_eV": float(
                result.estimated_physical["electron_temperature_eV"]
            ),
            "electron_density_m3": float(
                result.estimated_physical["electron_density_m3"]
            ),
        }
    else:
        evaluation = {
            "electron_temperature_eV": float(te_spec.value),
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
    return {
        "result": result,
        "reliability": reliability,
        "identifiability": identifiability,
        "estimated_temperature_eV": (
            None if result.estimated_physical is None
            else float(result.estimated_physical["electron_temperature_eV"])
        ),
        "estimated_density_m3": (
            None if result.estimated_physical is None
            else float(result.estimated_physical["electron_density_m3"])
        ),
    }


def _gate_flags(
    *,
    model_kind: str,
    gate_accept: bool,
    accuracy: bool | None,
) -> dict[str, bool]:
    model_matched = model_kind == "model_matched"
    return {
        "model_matched": model_matched,
        "missed_bias_accept": bool(gate_accept and accuracy is False),
        "false_accept_model_mismatch": bool((not model_matched) and gate_accept),
        "false_reject_model_matched": bool(model_matched and not gate_accept),
    }


def _reliability_statistics(
    config: dict[str, Any],
    model: _NominalLineModel,
    loaded: Any,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    line_cfg = config["line_reliability"]
    reference = config["reference_case"]
    bounds_te = (
        float(config["bounds"]["temperature_eV"][0]),
        float(config["bounds"]["temperature_eV"][1]),
    )
    bounds_ne = (
        float(config["bounds"]["density_m3"][0]),
        float(config["bounds"]["density_m3"][1]),
    )
    sigma_rel = float(reference["relative_observation_sigma"])
    accuracy_tol = float(line_cfg["accuracy_tolerance"])
    rows: list[dict[str, Any]] = []
    for scenario_index, scenario in enumerate(line_cfg["scenarios"]):
        case_id = str(scenario["case_id"])
        truth_te = float(scenario["electron_temperature_eV"])
        truth_ne = float(scenario["electron_density_m3"])
        if scenario.get("truth_source") == "public_15state_eedf":
            truth_vector = _public_truth_vector(
                loaded,
                distribution_family=str(scenario["distribution_family"]),
                energy_gap_convention=str(scenario["energy_gap_convention"]),
                reference_temperature_eV=truth_te,
                electron_density_m3=truth_ne,
                neutral_argon_density_m3=float(reference["total_argon_m3"]),
                expected_size=len(model.ids),
            )
        else:
            truth_vector = model.model_vector(
                truth_te, truth_ne, str(scenario["assumptions"]),
            )
        for seed in line_cfg["noise_seeds"]:
            rng = np.random.default_rng(int(seed) + 1000 * (scenario_index + 1))
            noise = np.exp(
                sigma_rel * rng.standard_normal(truth_vector.size) - 0.5 * sigma_rel**2
            )
            observed = truth_vector * noise
            sigma = sigma_rel * observed
            fit = _fit_scenario_line(
                model,
                observed,
                sigma,
                bounds_te,
                bounds_ne,
                max_evaluations=int(line_cfg["max_evaluations"]),
                relative_tolerance=float(line_cfg["relative_solution_tolerance"]),
                problem_id=f"p1-06-{case_id}-{seed}",
            )
            result = fit["result"]
            reliability = fit["reliability"]
            est_te = fit["estimated_temperature_eV"]
            est_ne = fit["estimated_density_m3"]
            te_error = None if est_te is None else abs(est_te - truth_te) / truth_te
            ne_error = None if est_ne is None else abs(est_ne - truth_ne) / truth_ne
            accuracy = (
                None if te_error is None or ne_error is None
                else bool(te_error <= accuracy_tol and ne_error <= accuracy_tol)
            )
            gate_accept = bool(
                result.status == "converged"
                and reliability.verdict == "reliable_under_model_assumptions"
                and fit["identifiability"].is_locally_full_rank
                and est_te is not None
                and est_ne is not None
            )
            flags = _gate_flags(
                model_kind=str(scenario["model_kind"]),
                gate_accept=gate_accept,
                accuracy=accuracy,
            )
            rows.append({
                "case_id": case_id,
                "model_kind": str(scenario["model_kind"]),
                "noise_seed": int(seed),
                "truth_temperature_eV": truth_te,
                "truth_density_m3": truth_ne,
                "status": result.status,
                "reason_code": result.reason_code,
                "evaluations": int(result.evaluations),
                "estimated_temperature_eV": est_te,
                "estimated_density_m3": est_ne,
                "temperature_relative_error": te_error,
                "density_relative_error": ne_error,
                "accuracy_within_tolerance": accuracy,
                "local_full_rank": bool(fit["identifiability"].is_locally_full_rank),
                "condition_number": float(fit["identifiability"].condition_number)
                if math.isfinite(float(fit["identifiability"].condition_number)) else None,
                "reliability_verdict": reliability.verdict,
                "rejection_reasons": ";".join(reliability.rejection_reasons),
                "caution_reasons": ";".join(reliability.caution_reasons),
                "gate_accept": gate_accept,
                "missed_bias_accept": flags["missed_bias_accept"],
                "model_matched": flags["model_matched"],
                "false_accept_model_mismatch": flags["false_accept_model_mismatch"],
                "false_reject_model_matched": flags["false_reject_model_matched"],
            })
    summary: dict[str, Any] = {
        "observation_count": len(rows),
        "scenario_count": len(line_cfg["scenarios"]),
        "seeds_per_scenario": len(line_cfg["noise_seeds"]),
        "by_scenario": {},
    }
    for case_id in sorted({row["case_id"] for row in rows}):
        subset = [row for row in rows if row["case_id"] == case_id]
        verdicts: dict[str, int] = {}
        for row in subset:
            key = str(row["reliability_verdict"])
            verdicts[key] = verdicts.get(key, 0) + 1
        te_errors = [
            float(row["temperature_relative_error"]) for row in subset
            if row["temperature_relative_error"] is not None
        ]
        ne_errors = [
            float(row["density_relative_error"]) for row in subset
            if row["density_relative_error"] is not None
        ]
        summary["by_scenario"][case_id] = {
            "observation_count": len(subset),
            "verdict_counts": verdicts,
            "gate_accept_count": sum(bool(row["gate_accept"]) for row in subset),
            "accuracy_within_tolerance_count": sum(
                row["accuracy_within_tolerance"] is True for row in subset
            ),
            "missed_bias_accept_count": sum(
                bool(row["missed_bias_accept"]) for row in subset
            ),
            "mean_temperature_relative_error": float(np.mean(te_errors)) if te_errors else None,
            "mean_density_relative_error": float(np.mean(ne_errors)) if ne_errors else None,
        }
    matched = [row for row in rows if row["model_matched"]]
    mismatched = [row for row in rows if not row["model_matched"]]
    summary["overall"] = {
        "model_matched_count": len(matched),
        "model_mismatch_count": len(mismatched),
        "false_reject_model_matched": sum(
            bool(row["false_reject_model_matched"]) for row in matched
        ),
        "false_reject_rate_model_matched": (
            sum(bool(row["false_reject_model_matched"]) for row in matched) / len(matched)
            if matched else None
        ),
        "false_accept_model_mismatch": sum(
            bool(row["false_accept_model_mismatch"]) for row in mismatched
        ),
        "false_accept_rate_model_mismatch": (
            sum(bool(row["false_accept_model_mismatch"]) for row in mismatched)
            / len(mismatched) if mismatched else None
        ),
        "gate_accept_count": sum(bool(row["gate_accept"]) for row in rows),
        "missed_bias_accept_count": sum(
            bool(row["missed_bias_accept"]) for row in rows
        ),
        "accuracy_within_tolerance_count": sum(
            row["accuracy_within_tolerance"] is True for row in rows
        ),
        "accuracy_tolerance": accuracy_tol,
    }
    return rows, summary


def _instrument_from_config(config: dict[str, Any]) -> Any:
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


def _public_eedf_counts_on_p1(
    loaded: Any,
    instrument: Any,
    *,
    distribution_family: str,
    energy_gap_convention: str,
    case_id: str,
    reference_temperature_eV: float,
    electron_density_m3: float,
    neutral_argon_density_m3: float,
) -> np.ndarray:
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
        source_bounds_m=(
            float(instrument.pixel_edges_m[0]),
            float(instrument.pixel_edges_m[-1]),
        ),
        sampling_fwhm_m=0.10e-9,
        intrinsic_gaussian_sigma_pm=20.0,
        source_grid_points=501,
    )
    wavelength_m = np.asarray(case.result.source_wavelength_m, dtype=np.float64)
    density = np.asarray(
        case.result.intrinsic.spectral_density_W_m2_sr_m, dtype=np.float64,
    )
    source = _EedfRadianceSource(
        wavelength_m=wavelength_m,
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
        wavelength_m,
        wavelength_medium=WavelengthMedium.VACUUM,
        scale=0.0,
        source_id="p1-06-eedf-zero-tau",
        confirm_test_only=True,
    )
    forward = forward_spectrum(spectrum, tau, instrument_model=instrument, rng=None)
    observation = forward.instrument_observation
    if observation is None:
        raise ValueError("public EEDF P1 forward produced no instrument observation")
    return np.asarray(observation.expected_linear_counts, dtype=np.float64)


def _instrument_eedf_cases(
    config: dict[str, Any],
    loaded: Any,
) -> list[dict[str, Any]]:
    reference = config["reference_case"]
    te = float(reference["electron_temperature_eV"])
    ne = float(reference["electron_density_m3"])
    n_ar = float(reference["total_argon_m3"])
    bounds_te = (
        float(config["bounds"]["temperature_eV"][0]),
        float(config["bounds"]["temperature_eV"][1]),
    )
    bounds_ne = (
        float(config["bounds"]["density_m3"][0]),
        float(config["bounds"]["density_m3"][1]),
    )
    instrument = _instrument_from_config(config)
    solve_cfg = config["instrument_solve"]
    rows: list[dict[str, Any]] = []
    for case in config["instrument_eedf_cases"]:
        case_id = str(case["case_id"])
        experiment_id = f"p1-06-{case_id}"
        fit_spec = build_atm01_experiment_spec(
            experiment_id=experiment_id,
            mode="steady",
            electron_temperature_eV=te,
            electron_density_m3=ne,
            total_argon_m3=n_ar,
            instrument_model=instrument,
        )
        base_observation = make_coupled_cr_observation(
            fit_spec,
            None,
            observation_id=f"{experiment_id}-structure",
            noisy_seed=None,
            noise_model="synthetic_poisson_variance",
        )
        counts = _public_eedf_counts_on_p1(
            loaded,
            instrument,
            distribution_family=str(case["distribution_family"]),
            energy_gap_convention=str(case["energy_gap_convention"]),
            case_id=f"{experiment_id}-truth",
            reference_temperature_eV=te,
            electron_density_m3=ne,
            neutral_argon_density_m3=n_ar,
        )
        if counts.shape != base_observation.values.shape:
            raise ValueError(f"EEDF P1 counts shape mismatch for {case_id}")
        base_provenance = base_observation.source_provenance
        provenance = {
            "instrument_model_sha256": base_observation.instrument_config_sha256,
            "baseline_instrument_model_sha256": str(
                base_provenance.get("baseline_instrument_model_sha256", "")
            ),
            "effective_instrument_model_sha256": str(
                base_provenance.get("effective_instrument_model_sha256", "")
            ),
            "truth_model": (
                f"public_ar1_15state_{case['distribution_family']}_{case['energy_gap_convention']}"
            ),
            "truth_origin": "p1_06_instrument_eedf_combined_E3",
            "observation_semantics": "public_ar1_15state_eedf_expected_counts_on_p1_instrument",
            "binding_intentionally_bypassed": "true",
            "synthetic_test_only": "true",
        }
        observation = dataclasses.replace(
            base_observation,
            observation_id=f"{experiment_id}-truth-obs",
            values=counts.copy(),
            raw_counts=counts.copy(),
            variance=np.maximum(counts, 0.0) + 1.0,
            source_provenance=provenance,
        )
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
        params = (te_spec, ne_spec)
        problem = make_coupled_cr_inference_problem(
            fit_spec,
            problem_id=experiment_id,
            parameter_specs=params,
            max_evaluations=int(solve_cfg["max_evaluations"]),
            relative_solution_tolerance=float(solve_cfg["relative_solution_tolerance"]),
        )
        bound = BoundInferenceProblem(
            problem=problem,
            observation=observation,
            forward_predictor=make_coupled_cr_forward_predictor(fit_spec),
        )
        started = time.perf_counter()
        result = solve_inference_problem(bound)
        elapsed = time.perf_counter() - started
        if result.estimated_physical is not None:
            evaluation = {
                "electron_temperature_eV": float(
                    result.estimated_physical["electron_temperature_eV"]
                ),
                "electron_density_m3": float(
                    result.estimated_physical["electron_density_m3"]
                ),
            }
        else:
            evaluation = {
                "electron_temperature_eV": float(te_spec.value),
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
        est_te = (
            None if result.estimated_physical is None
            else float(result.estimated_physical["electron_temperature_eV"])
        )
        est_ne = (
            None if result.estimated_physical is None
            else float(result.estimated_physical["electron_density_m3"])
        )
        rows.append({
            "case_id": case_id,
            "truth_model": (
                f"public_ar1_15state_{case['distribution_family']}"
                f"_{case['energy_gap_convention']}"
            ),
            "fit_model": "aligned_23state_maxwellian_nominal",
            "model_mismatch_scope": "combined_topology_rate_eedf_E3",
            "truth_temperature_eV": te,
            "truth_density_m3": ne,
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
            "engine_accepted": bool(
                result.status == "converged"
                and result.estimated_physical is not None
                and reliability.verdict == "reliable_under_model_assumptions"
                and identifiability.is_locally_full_rank
            ),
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
        raise FileExistsError(f"P1-06 run directory exists: {output_dir}")
    config_path = arguments.config.resolve()
    config = _load_config(config_path)
    output_dir.mkdir(parents=True, exist_ok=False)
    started = time.perf_counter()
    loaded = M2PublicSourceRepository.for_project_root(ROOT).load_public_inputs()
    model = _NominalLineModel(
        build_atm01_dataset(), float(config["reference_case"]["total_argon_m3"]),
    )
    reliability_rows, reliability_summary = _reliability_statistics(
        config, model, loaded,
    )
    _write_table(output_dir / "reliability_scenario_observations.csv", reliability_rows)
    instrument_rows = _instrument_eedf_cases(config, loaded)
    _write_table(output_dir / "instrument_eedf_cases.csv", instrument_rows)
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
        "reliability_scenario_row_count": len(reliability_rows),
        "reliability_summary": reliability_summary,
        "instrument_eedf_cases": instrument_rows,
        "instrument_eedf_scope_note": (
            "Public 15-state Ar I EEDF truth vs aligned 23-state nominal fit on P1 "
            "instrument counts changes topology, rates, EEDF shape and Ar II "
            "channels together; results must not be attributed solely to EEDF shape."
        ),
        "total_elapsed_s": elapsed,
    }
    _write_document(output_dir / "reliability_statistics_summary.json", summary)
    _write_document(output_dir / "config.snapshot.json", {
        "run_id": run_id,
        "config_path": str(config_path.relative_to(ROOT)),
        "config_sha256": hashlib.sha256(config_path.read_bytes()).hexdigest(),
        "evidence_level": "E3",
    })
    print(json.dumps({
        "run_id": run_id,
        "output_root": str(output_dir.relative_to(ROOT)),
        "reliability_summary": reliability_summary["overall"],
        "instrument_eedf_cases": [
            {
                "case_id": row["case_id"],
                "status": row["status"],
                "temperature_relative_error": row["temperature_relative_error"],
                "density_relative_error": row["density_relative_error"],
                "reliability_verdict": row["reliability_verdict"],
            }
            for row in instrument_rows
        ],
        "total_elapsed_s": elapsed,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

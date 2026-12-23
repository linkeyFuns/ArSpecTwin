"""P1-01A ideal-condition intrinsic observability and degradation study.

Reuses the aligned 23-state CR solver, line/spectrum generators, local SVD/Fisher
diagnostics, profile WLS and existing coupled-CR inversion stack. All results are
E3 theoretical/synthetic; no new solver or production gate is introduced.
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
from arspectwin.identifiability.profile import profile_wls
from arspectwin.identifiability.single_factor_response import signal_response
from arspectwin.infer.unified_problem import ParameterSpec
from arspectwin.instrument.general import build_generic_silicon_oes_model
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.ar_coupled_theory import (
    atm01_line_table,
    build_atm01_dataset,
    build_atm01_experiment_spec,
    build_atm01_source_grid,
    compute_atm01_spectra,
    solve_atm01_steady,
)
from arspectwin.simulate.ar_eedf_theory import (
    build_atm02_distributions,
    run_public_15state_eedf_case,
)
from arspectwin.simulate.coupled_cr_experiment import (
    make_coupled_cr_observation,
)
from arspectwin.simulate.coupled_cr_inversion import solve_coupled_cr_inversion
from arspectwin.simulate.m2_public_sources import M2PublicSourceRepository

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "configs" / "p1" / "p1_research_baseline_v0.1.0.yaml"
OUTPUT_BASE = ROOT / "outputs" / "p1-identifiability-study-v0.1.0"
PARAM_NAMES = ("electron_temperature_eV", "electron_density_m3")


@dataclasses.dataclass(frozen=True)
class _P1SpectrumSource:
    wavelength_m: np.ndarray
    spectral_density_W_m2_sr_m: np.ndarray
    wavelength_medium: WavelengthMedium
    photon_energy_convention: Any
    component_tag: str = "p1-identifiability-study"


def _load_config(path: Path) -> dict[str, Any]:
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("evidence_level") != "E3":
        raise ValueError("P1 config must be a mapping declaring E3")
    return payload


def _build_p1_instrument(spec: dict[str, Any]) -> Any:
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


def _finite_cell(name: str, value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (bool, np.bool_)):
        return "true" if bool(value) else "false"
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        number = float(value)
        if not math.isfinite(number):
            raise ValueError(f"non-finite value in field {name}: {number}")
        return repr(number)
    return str(value)


def _save_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        raise ValueError(f"empty CSV not written: {path}")
    keys = list(rows[0])
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(keys)
        for row in rows:
            writer.writerow([_finite_cell(key, row[key]) for key in keys])


def _save_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
        + "\n",
        encoding="utf-8",
        newline="\n",
    )


def _line_vectors(
    dataset: Any,
    electron_temperature_eV: float,
    electron_density_m3: float,
    total_argon_m3: float,
    *,
    line_of_sight_m: float,
) -> tuple[np.ndarray, np.ndarray, list[str], list[float]]:
    steady = solve_atm01_steady(
        dataset,
        electron_temperature_eV=electron_temperature_eV,
        electron_density_m3=electron_density_m3,
        total_argon_m3=total_argon_m3,
    )
    table = atm01_line_table(
        dataset, steady.state_ids, steady.population_m3, line_of_sight_m=line_of_sight_m,
    )
    radiance = np.asarray(
        [float(row["integrated_line_radiance_W_m2_sr"]) for row in table],
        dtype=np.float64,
    )
    wavelengths = np.asarray(
        [float(row["wavelength_nm"]) for row in table], dtype=np.float64,
    )
    ids = [str(row["transition_id"]) for row in table]
    return radiance, wavelengths, ids, [str(row["species"]) for row in table]


def _relative_log_sensitivity(
    dataset: Any,
    base_temperature: float,
    base_density: float,
    total_argon_m3: float,
    *,
    line_of_sight_m: float,
    relative_step: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, list[str], list[float], list[str]]:
    base_radiance, wavelengths, ids, species = _line_vectors(
        dataset, base_temperature, base_density, total_argon_m3,
        line_of_sight_m=line_of_sight_m,
    )
    sensitivity = np.empty((base_radiance.size, 2), dtype=np.float64)
    for index, parameter in enumerate((base_temperature, base_density)):
        step = relative_step * max(abs(parameter), 1.0)
        plus = base_temperature + (step if index == 0 else 0.0)
        minus = base_temperature - (step if index == 0 else 0.0)
        plus_ne = base_density + (step if index == 1 else 0.0)
        minus_ne = base_density - (step if index == 1 else 0.0)
        plus_radiance, _, _, _ = _line_vectors(
            dataset, plus, plus_ne, total_argon_m3,
            line_of_sight_m=line_of_sight_m,
        )
        minus_radiance, _, _, _ = _line_vectors(
            dataset, minus, minus_ne, total_argon_m3,
            line_of_sight_m=line_of_sight_m,
        )
        derivative = (plus_radiance - minus_radiance) / (2.0 * step)
        with np.errstate(divide="ignore", invalid="ignore"):
            sensitivity[:, index] = derivative * parameter / base_radiance
    return sensitivity, base_radiance, wavelengths, ids, species, []


def _observable_matrices(
    sensitivity: np.ndarray,
    radiance: np.ndarray,
    inactive: np.ndarray,
    reference_index: int,
) -> dict[str, np.ndarray]:
    active_rows = np.where(~inactive)[0]
    sub_sensitivity = sensitivity[active_rows, :]
    sub_radiance = radiance[active_rows]
    absolute = sub_sensitivity.copy()
    weights = sub_radiance / np.sum(sub_radiance)
    normalized = sub_sensitivity - np.sum(
        weights[:, np.newaxis] * sub_sensitivity, axis=0
    )[np.newaxis, :]
    ratio = sub_sensitivity - sub_sensitivity[reference_index, :][np.newaxis, :]
    return {
        "absolute_log_line_intensity": absolute,
        "sum_normalized_line_intensity": normalized,
        "line_ratio_to_reference": ratio,
    }


def _diagnostics_row(
    case_id: str,
    scope: str,
    observable: str,
    matrix: np.ndarray,
    *,
    relative_threshold: float,
) -> dict[str, Any]:
    svd = svd_diagnostics(matrix, relative_threshold=relative_threshold)
    fisher = fisher_diagnostics(matrix, relative_threshold=relative_threshold)
    weakest = svd.right_singular_vectors[-1] if svd.right_singular_vectors.size else np.zeros(2)
    singular = list(np.asarray(svd.singular_values, dtype=np.float64))
    return {
        "case_id": case_id,
        "line_scope": scope,
        "observable": observable,
        "row_count": int(matrix.shape[0]),
        "parameter_count": int(matrix.shape[1]),
        "numerical_rank": int(svd.numerical_rank),
        "condition_number": float(svd.condition_number)
        if math.isfinite(float(svd.condition_number)) else None,
        "singular_value_1": float(singular[0]) if len(singular) > 0 else None,
        "singular_value_2": float(singular[1]) if len(singular) > 1 else None,
        "weakest_direction_log_temperature": float(weakest[0]),
        "weakest_direction_log_density": float(weakest[1]),
        "fisher_numerical_rank": int(fisher.numerical_rank),
        "fisher_information_condition": float(fisher.condition_number)
        if math.isfinite(float(fisher.condition_number)) else None,
        "fisher_standard_deviation_temperature": (
            None if fisher.parameter_standard_deviations is None
            else float(fisher.parameter_standard_deviations[0])
        ),
        "fisher_standard_deviation_density": (
            None if fisher.parameter_standard_deviations is None
            else float(fisher.parameter_standard_deviations[1])
        ),
        "relative_rank_threshold": relative_threshold,
    }


def _model_line_vector(
    dataset: Any,
    temperature: float,
    density: float,
    total_argon_m3: float,
    *,
    line_of_sight_m: float,
    selected_ids: tuple[str, ...],
) -> np.ndarray:
    radiance, _, ids, _ = _line_vectors(
        dataset, temperature, density, total_argon_m3,
        line_of_sight_m=line_of_sight_m,
    )
    mapping = dict(zip(ids, radiance, strict=True))
    return np.asarray([mapping[item] for item in selected_ids], dtype=np.float64)


def _normalized_band_vector(
    dataset: Any,
    temperature: float,
    density: float,
    total_argon_m3: float,
    *,
    line_of_sight_m: float,
    selected_ids: tuple[str, ...],
    cache: dict[tuple[float, float], np.ndarray],
) -> np.ndarray:
    key = (round(float(temperature), 12), round(float(density), 12))
    if key not in cache:
        vector = _model_line_vector(
            dataset, float(temperature), float(density), total_argon_m3,
            line_of_sight_m=line_of_sight_m, selected_ids=selected_ids,
        )
        cache[key] = vector / float(np.sum(vector))
    return cache[key]


def _profile_case(
    config: dict[str, Any],
    dataset: Any,
    case: dict[str, Any],
    selected_ids: tuple[str, ...],
    total_argon_m3: float,
    line_of_sight_m: float,
) -> list[dict[str, Any]]:
    profile_cfg = config["identifiability"]["profile"]
    truth_te = float(case["electron_temperature_eV"])
    truth_ne = float(case["electron_density_m3"])
    reference = np.array([truth_te, truth_ne], dtype=np.float64)
    cache: dict[tuple[float, float], np.ndarray] = {}

    def model(parameters: np.ndarray) -> np.ndarray:
        return _normalized_band_vector(
            dataset,
            float(parameters[0]),
            float(parameters[1]),
            total_argon_m3,
            line_of_sight_m=line_of_sight_m,
            selected_ids=selected_ids,
            cache=cache,
        )

    observation = model(reference)
    sigma = float(profile_cfg["relative_noise_sigma"]) * observation
    te_low, te_high = (float(value) for value in profile_cfg["temperature_bounds_eV"])
    ne_low, ne_high = (float(value) for value in profile_cfg["density_bounds_m3"])
    grid = np.unique(np.concatenate((
        np.linspace(te_low, te_high, int(profile_cfg["grid_points"])),
        np.asarray([truth_te], dtype=np.float64),
    )))
    result = profile_wls(
        observation,
        sigma,
        model,
        reference,
        parameter_index=0,
        grid=grid,
        bounds=(np.array([te_low, ne_low]), np.array([te_high, ne_high])),
    )
    min_chi = float(np.min(result.chi_square))
    rows: list[dict[str, Any]] = []
    for index, fixed_te in enumerate(result.parameter_values):
        rows.append({
            "case_id": str(case["case_id"]),
            "fixed_temperature_eV": float(fixed_te),
            "fitted_density_m3": float(result.fitted_parameters[index, 1]),
            "chi_square": float(result.chi_square[index]),
            "delta_chi_square_from_profile_min": float(result.chi_square[index] - min_chi),
            "success": bool(result.success[index]),
            "relative_noise_sigma": float(profile_cfg["relative_noise_sigma"]),
            "observable": "p1_band_sum_normalized_line_intensity",
            "truth_temperature_eV": truth_te,
            "truth_density_m3": truth_ne,
        })
    return rows


def _public_reference_comparison(
    config: dict[str, Any],
    dataset: Any,
) -> dict[str, Any]:
    reference = config["reference_case"]
    te = float(reference["electron_temperature_eV"])
    ne = float(reference["electron_density_m3"])
    n_ar = float(reference["neutral_argon_density_m3_for_public_15state"])
    loaded = M2PublicSourceRepository.for_project_root(ROOT).load_public_inputs()
    specs = build_atm02_distributions(te)
    distribution = next(
        item for item in specs if item.name == str(reference["public_distribution_name"])
    )
    case = run_public_15state_eedf_case(
        loaded,
        distribution.distribution,
        distribution_name=distribution.name,
        case_id="p1-reference-public-15state",
        energy_gap_convention=str(reference["public_energy_gap_convention"]),  # type: ignore[arg-type]
        electron_density_m3=ne,
        neutral_argon_density_m3=n_ar,
        line_of_sight_m=float(reference["line_of_sight_m"]),
        wavelength_medium=WavelengthMedium.VACUUM,
        source_bounds_m=(650.0e-9, 1200.0e-9),
        sampling_fwhm_m=0.10e-9,
        intrinsic_gaussian_sigma_pm=20.0,
        source_grid_points=501,
    )
    transitions = {
        item.transition_id: item
        for item in loaded.atomic_loaded.snapshot.transitions
        if item.transition_id in case.line_radiance_by_transition
    }
    ordered_public = sorted(transitions.values(), key=lambda item: float(item.wavelength_nm))
    public_vector = np.asarray(
        [float(case.line_radiance_by_transition[item.transition_id]) for item in ordered_public],
        dtype=np.float64,
    )
    aligned_radiance, aligned_wavelengths, aligned_ids, aligned_species = _line_vectors(
        dataset, te, ne, float(reference["total_argon_m3"]),
        line_of_sight_m=float(reference["line_of_sight_m"]),
    )
    aligned_visible = [
        index for index, transition_id in enumerate(aligned_ids)
        if aligned_species[index] == "ArI"
        and "resonance_escape" not in transition_id
        and 300.0 <= aligned_wavelengths[index] <= 1200.0
    ]
    aligned_visible.sort(key=lambda index: aligned_wavelengths[index])
    aligned_vector = aligned_radiance[aligned_visible]
    metrics = signal_response(public_vector, aligned_vector)
    return {
        "reference_temperature_eV": te,
        "reference_density_m3": ne,
        "public_neutral_density_m3": n_ar,
        "aligned_total_argon_m3": float(reference["total_argon_m3"]),
        "common_ar_i_line_count": int(public_vector.size),
        "aligned_visible_ar_i_line_count": int(aligned_vector.size),
        "public_total_line_radiance": float(np.sum(public_vector)),
        "aligned_total_line_radiance": float(np.sum(aligned_vector)),
        "total_signal_ratio_aligned_over_public": float(metrics["total_signal_ratio"]),
        "fixed_relative_l2": float(metrics["fixed_relative_l2"]),
        "normalized_shape_relative_l2": float(metrics["normalized_shape_relative_l2"]),
        "comparison_note": (
            "Combined comparison: public Ar I 15-state topology/rates vs aligned "
            "23-state parameterized Ar I/Ar II model; not a pure topology factor."
        ),
    }


def _intrinsic_spectrum_diagnostics(
    config: dict[str, Any],
    dataset: Any,
    instrument: Any,
) -> dict[str, Any]:
    reference = config["reference_case"]
    te = float(reference["electron_temperature_eV"])
    ne = float(reference["electron_density_m3"])
    n_ar = float(reference["total_argon_m3"])
    los = float(reference["line_of_sight_m"])
    edges = np.asarray(instrument.pixel_edges_m, dtype=np.float64)
    wavelength_m = build_atm01_source_grid(
        dataset,
        lower_m=float(edges[0]),
        upper_m=float(edges[-1]),
        gaussian_sigma_m=0.04e-9,
        lorentz_hwhm_m=0.01e-9,
        sampling_fwhm_m=float(np.max(np.asarray(instrument.ilsf_fwhm_m))),
    )
    step = 1.0e-4

    def spectrum_density(temperature: float, density: float) -> np.ndarray:
        steady = solve_atm01_steady(
            dataset,
            electron_temperature_eV=temperature,
            electron_density_m3=density,
            total_argon_m3=n_ar,
        )
        spectra = compute_atm01_spectra(
            dataset,
            steady.state_ids,
            steady.population_m3,
            wavelength_m,
            line_of_sight_m=los,
            gaussian_sigma_m=0.04e-9,
            lorentz_hwhm_m=0.01e-9,
            wavelength_medium=WavelengthMedium.VACUUM,
        )
        return np.asarray(spectra.mixed.spectral_density_W_m2_sr_m, dtype=np.float64)

    base = spectrum_density(te, ne)
    active = base > max(float(np.max(base)) * 1.0e-12, 1.0e-300)
    log_sensitivity = np.empty((int(np.count_nonzero(active)), 2), dtype=np.float64)
    for index, parameter in enumerate((te, ne)):
        delta = step * max(abs(parameter), 1.0)
        if index == 0:
            plus = spectrum_density(te + delta, ne)
            minus = spectrum_density(te - delta, ne)
        else:
            plus = spectrum_density(te, ne + delta)
            minus = spectrum_density(te, ne - delta)
        derivative = (plus[active] - minus[active]) / (2.0 * delta)
        log_sensitivity[:, index] = derivative * parameter / base[active]
    normalized = log_sensitivity - np.mean(log_sensitivity, axis=0)[np.newaxis, :]
    svd = svd_diagnostics(normalized, relative_threshold=1.0e-8)
    fisher = fisher_diagnostics(normalized, relative_threshold=1.0e-8)
    weakest = svd.right_singular_vectors[-1]
    return {
        "case_id": "reference_intrinsic_spectrum",
        "source_grid_points": int(wavelength_m.size),
        "active_spectrum_points": int(np.count_nonzero(active)),
        "observable": "sum_normalized_intrinsic_spectrum",
        "numerical_rank": int(svd.numerical_rank),
        "condition_number": float(svd.condition_number)
        if math.isfinite(float(svd.condition_number)) else None,
        "singular_value_1": float(svd.singular_values[0]),
        "singular_value_2": float(svd.singular_values[1])
        if svd.singular_values.size > 1 else None,
        "weakest_direction_log_temperature": float(weakest[0]),
        "weakest_direction_log_density": float(weakest[1]),
        "fisher_numerical_rank": int(fisher.numerical_rank),
        "fisher_standard_deviation_temperature": (
            None if fisher.parameter_standard_deviations is None
            else float(fisher.parameter_standard_deviations[0])
        ),
        "fisher_standard_deviation_density": (
            None if fisher.parameter_standard_deviations is None
            else float(fisher.parameter_standard_deviations[1])
        ),
    }


def _multi_start_rows(
    config: dict[str, Any],
    instrument: Any,
) -> list[dict[str, Any]]:
    reference = config["reference_case"]
    n_ar = float(reference["total_argon_m3"])
    settings = config["identifiability"]["multi_start"]
    domain = config["model_domain"]
    bounds_te = (float(domain["temperature_min_eV"]), float(domain["temperature_max_eV"]))
    bounds_ne = (float(domain["density_min_m3"]), float(domain["density_max_m3"]))
    rows: list[dict[str, Any]] = []
    for case in settings["cases"]:
        truth_te = float(case["electron_temperature_eV"])
        truth_ne = float(case["electron_density_m3"])
        spec = build_atm01_experiment_spec(
            experiment_id=f"p1-{case['case_id']}",
            mode="steady",
            electron_temperature_eV=truth_te,
            electron_density_m3=truth_ne,
            total_argon_m3=n_ar,
            instrument_model=instrument,
        )
        observation = make_coupled_cr_observation(
            spec,
            {
                "electron_temperature_eV": truth_te,
                "electron_density_m3": truth_ne,
            },
            observation_id=f"p1-{case['case_id']}-expected",
            noisy_seed=None,
            noise_model="synthetic_poisson_variance",
        )
        for start_index, start in enumerate(case["starts"], start=1):
            start_te = float(start[0])
            start_ne = float(start[1])
            params = (
                ParameterSpec(
                    name="electron_temperature_eV",
                    unit="eV",
                    role="free",
                    value=float(np.clip(start_te, bounds_te[0] * 1.001, bounds_te[1] * 0.999)),
                    lower=bounds_te[0],
                    upper=bounds_te[1],
                    transform="log",
                    scale=1.0,
                ),
                ParameterSpec(
                    name="electron_density_m3",
                    unit="m-3",
                    role="free",
                    value=float(np.clip(start_ne, bounds_ne[0] * 1.001, bounds_ne[1] * 0.999)),
                    lower=bounds_ne[0],
                    upper=bounds_ne[1],
                    transform="log",
                    scale=1.0,
                ),
            )
            started = time.perf_counter()
            report = solve_coupled_cr_inversion(
                spec,
                problem_id=f"p1-multistart-{case['case_id']}-{start_index}",
                parameter_specs=params,
                observation=observation,
                max_evaluations=int(settings["max_evaluations"]),
                relative_solution_tolerance=float(settings["relative_solution_tolerance"]),
                validation_scope="same_model_synthetic_cycle",
            )
            elapsed = time.perf_counter() - started
            estimated = report.result.estimated_physical
            est_te = None if estimated is None else float(estimated["electron_temperature_eV"])
            est_ne = None if estimated is None else float(estimated["electron_density_m3"])
            rows.append({
                "case_id": str(case["case_id"]),
                "start_index": start_index,
                "start_temperature_eV": start_te,
                "start_density_m3": start_ne,
                "truth_temperature_eV": truth_te,
                "truth_density_m3": truth_ne,
                "status": report.result.status,
                "reason_code": report.result.reason_code,
                "evaluations": int(report.result.evaluations),
                "estimated_temperature_eV": est_te,
                "estimated_density_m3": est_ne,
                "temperature_relative_error": (
                    None if est_te is None else abs(est_te - truth_te) / truth_te
                ),
                "density_relative_error": (
                    None if est_ne is None else abs(est_ne - truth_ne) / truth_ne
                ),
                "local_full_rank": bool(report.identifiability.is_locally_full_rank),
                "condition_number": float(report.identifiability.condition_number)
                if math.isfinite(float(report.identifiability.condition_number)) else None,
                "reliability_verdict": report.reliability.verdict,
                "engine_accepted": bool(report.accepted),
                "elapsed_s": elapsed,
            })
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
        raise FileExistsError(f"P1 identifiability run directory exists: {output_dir}")
    config_path = arguments.config.resolve()
    config = _load_config(config_path)
    output_dir.mkdir(parents=True, exist_ok=False)
    ident_cfg = config["identifiability"]
    grid_cfg = ident_cfg["grid"]
    total_argon = float(ident_cfg["total_argon_m3"])
    los = float(ident_cfg["line_of_sight_m"])
    relative_step = float(ident_cfg["relative_step"])
    relative_threshold = float(ident_cfg["relative_rank_threshold"])
    flux_floor = float(ident_cfg["relative_flux_floor"])
    reference_line = str(ident_cfg["reference_line_transition_id"])
    p1_instrument = _build_p1_instrument(config["instruments"]["p1_visible_nir"])
    te_band = (
        float(config["instruments"]["p1_visible_nir"]["wavelength_min_nm"]),
        float(config["instruments"]["p1_visible_nir"]["wavelength_max_nm"]),
    )
    started = time.perf_counter()
    dataset = build_atm01_dataset()
    line_sensitivity_rows: list[dict[str, Any]] = []
    diagnostic_rows: list[dict[str, Any]] = []
    grid_cases = [
        (float(te), float(ne))
        for te in grid_cfg["electron_temperature_eV"]
        for ne in grid_cfg["electron_density_m3"]
    ]
    reference_band_ids: tuple[str, ...] | None = None
    for te, ne in grid_cases:
        case_id = f"grid-te{te:g}-ne{ne:.1e}".replace("+", "")
        sensitivity, radiance, wavelengths, ids, species, _ = _relative_log_sensitivity(
            dataset,
            te,
            ne,
            total_argon,
            line_of_sight_m=los,
            relative_step=relative_step,
        )
        positive = radiance > float(np.max(radiance)) * flux_floor
        band_mask = np.array([
            positive[index]
            and te_band[0] <= wavelengths[index] <= te_band[1]
            for index in range(len(ids))
        ])
        if reference_line not in ids:
            raise ValueError(f"reference line missing: {reference_line}")
        ref_index_band = int(np.where(np.array(ids) == reference_line)[0][0])
        band_indices = np.where(band_mask)[0]
        if band_indices.size == 0 or not band_mask[ref_index_band]:
            raise ValueError("reference line is not active inside P1 band")
        for index in range(len(ids)):
            line_sensitivity_rows.append({
                "case_id": case_id,
                "electron_temperature_eV": te,
                "electron_density_m3": ne,
                "transition_id": ids[index],
                "species": species[index],
                "wavelength_nm": float(wavelengths[index]),
                "integrated_line_radiance_W_m2_sr": float(radiance[index]),
                "in_p1_band": bool(band_mask[index]),
                "above_flux_floor": bool(positive[index]),
                "dlogI_dlogTe": float(sensitivity[index, 0]),
                "dlogI_dlogNe": float(sensitivity[index, 1]),
            })
        if reference_band_ids is None:
            reference_band_ids = tuple(ids[index] for index in band_indices)
        for scope, active in (
            ("p1_band_700_950", band_mask & positive),
            ("all_model_positive", positive),
        ):
            active_indices = np.where(active)[0]
            local_reference = int(np.where(active_indices == ref_index_band)[0][0])
            matrices = _observable_matrices(
                sensitivity, radiance, ~active, local_reference,
            )
            for observable_name, matrix in matrices.items():
                diagnostic_rows.append(_diagnostics_row(
                    case_id, scope, observable_name, matrix,
                    relative_threshold=relative_threshold,
                ))
    _save_csv(output_dir / "line_sensitivity.csv", line_sensitivity_rows)
    _save_csv(output_dir / "svd_fisher_summary.csv", diagnostic_rows)
    if reference_band_ids is None:
        raise ValueError("no reference band lines selected")
    profile_rows: list[dict[str, Any]] = []
    for case in ident_cfg["profile"]["cases"]:
        profile_rows.extend(_profile_case(
            config, dataset, case, reference_band_ids, total_argon, los,
        ))
    _save_csv(output_dir / "profile_likelihood.csv", profile_rows)
    multi_start = _multi_start_rows(config, p1_instrument)
    _save_csv(output_dir / "multi_start_results.csv", multi_start)
    reference_comparison = _public_reference_comparison(config, dataset)
    intrinsic_spectrum = _intrinsic_spectrum_diagnostics(
        config, dataset, p1_instrument,
    )
    _save_json(output_dir / "model_reference_comparison.json", reference_comparison)
    _save_json(output_dir / "intrinsic_spectrum_diagnostics.json", intrinsic_spectrum)
    elapsed = time.perf_counter() - started
    summary = {
        "study_id": "p1-01a-identifiability-v0.1.0",
        "run_id": run_id,
        "output_root": str(output_dir.relative_to(ROOT)),
        "evidence_level": "E3",
        "experimental_validation": False,
        "production_model_release": "not_released",
        "frozen_contract_v2_blob": "7a450905fba892d1a7f920458a69256384c46160",
        "layer_d": "BLOCKED",
        "m2_eedf": "unreviewed",
        "EXP-AR-v1.0.0": "PAUSED_BLOCKED",
        "grid_case_count": len(grid_cases),
        "reference_line_transition_id": reference_line,
        "reference_band_transition_count": len(reference_band_ids),
        "line_sensitivity_row_count": len(line_sensitivity_rows),
        "diagnostic_row_count": len(diagnostic_rows),
        "profile_row_count": len(profile_rows),
        "multi_start_row_count": len(multi_start),
        "reference_model_comparison": reference_comparison,
        "intrinsic_spectrum_diagnostics": intrinsic_spectrum,
        "caveat": (
            "Local log-sensitivity SVD/Fisher analysis treats the declared line "
            "observables as dimensionless local observables; it is not a calibrated "
            "instrument noise model and local full rank is not proof of practical "
            "diagnostic reliability."
        ),
        "total_elapsed_s": elapsed,
    }
    _save_json(output_dir / "identifiability_summary.json", summary)
    _save_json(output_dir / "config.snapshot.json", {
        "run_id": run_id,
        "config_path": str(config_path.relative_to(ROOT)),
        "config_sha256": hashlib.sha256(config_path.read_bytes()).hexdigest(),
        "evidence_level": "E3",
    })
    print(json.dumps({
        "run_id": run_id,
        "output_root": str(output_dir.relative_to(ROOT)),
        "grid_case_count": len(grid_cases),
        "diagnostic_row_count": len(diagnostic_rows),
        "multi_start_rows": multi_start,
        "profile_rows": profile_rows,
        "total_elapsed_s": elapsed,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

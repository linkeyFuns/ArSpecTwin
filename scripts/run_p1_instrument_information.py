"""P1-02 instrument information-loss scan and reliability calibration (E3).

Builds instrument design grids, evaluates representative P1 configurations on the
existing aligned 23-state CR forward and synthetic instrument model, computes
local Fisher/CRLB information metrics, and calibrates the existing reliability
gate with synthetic residual patterns. No production solver or gate is changed.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import numpy as np
import yaml

from arspectwin.identifiability.local import fisher_diagnostics, svd_diagnostics
from arspectwin.infer.mismatch_diagnostics import assess_diagnostic_reliability
from arspectwin.instrument.general import (
    GeneralSpectrometerModel,
    build_generic_silicon_oes_model,
    simulate_general_spectrometer,
)
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.ar_coupled_theory import (
    build_atm01_dataset,
    build_atm01_source_grid,
    compute_atm01_spectra,
    solve_atm01_steady,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "configs" / "p1" / "p1_instrument_scan_v0.1.0.yaml"
OUTPUT_BASE = ROOT / "outputs" / "p1-instrument-information-v0.1.0"


def _read_config(path: Path) -> dict[str, Any]:
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("evidence_level") != "E3":
        raise ValueError("P1 instrument scan config must be a mapping declaring E3")
    return payload


def _finite_cell(field: str, value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (bool, np.bool_)):
        return "true" if bool(value) else "false"
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        number = float(value)
        if not math.isfinite(number):
            raise ValueError(f"non-finite CSV value {field}: {number}")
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
            writer.writerow([_finite_cell(key, row[key]) for key in columns])


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
        + "\n",
        encoding="utf-8",
        newline="\n",
    )


def _pixel_count_for_design(
    span_nm: float, fwhm_nm: float, sampling_ratio: float,
) -> int:
    spacing_nm = fwhm_nm / sampling_ratio
    if spacing_nm <= 0.0:
        raise ValueError("pixel spacing must be positive")
    return max(2, int(math.ceil(span_nm / spacing_nm - 1.0e-12)))


def design_grid_rows(config: dict[str, Any]) -> list[dict[str, Any]]:
    design = config["instrument_design"]
    max_pixels = int(design["max_pixel_count"])
    rows: list[dict[str, Any]] = []
    for band_name, band in design["bands"].items():
        lower = float(band["wavelength_min_nm"])
        upper = float(band["wavelength_max_nm"])
        span = upper - lower
        for fwhm in design["fwhm_nm"]:
            for ratio in design["sampling_ratios"]:
                fwhm_value = float(fwhm)
                ratio_value = float(ratio)
                pixel_count = _pixel_count_for_design(span, fwhm_value, ratio_value)
                spacing = span / pixel_count
                rows.append({
                    "band": str(band_name),
                    "wavelength_min_nm": lower,
                    "wavelength_max_nm": upper,
                    "fwhm_nm": fwhm_value,
                    "requested_sampling_ratio": ratio_value,
                    "pixel_count": pixel_count,
                    "mean_pixel_spacing_nm": spacing,
                    "actual_samples_per_fwhm": fwhm_value / spacing,
                    "max_pixel_count": max_pixels,
                    "feasible_pixel_budget": pixel_count <= max_pixels,
                })
    return rows


def representative_designs(config: dict[str, Any]) -> list[dict[str, Any]]:
    design = config["instrument_design"]
    grid = design_grid_rows(config)
    fwhm_ratio = float(design["representative"]["fwhm_sweep_ratio"])
    sampling_fwhm = float(design["representative"]["sampling_sweep_fwhm_nm"])
    fallback_ratio = float(design["representative"]["minimum_fwhm_fallback_ratio"])
    minimum_fwhm = min(float(value) for value in design["fwhm_nm"])
    selected: dict[tuple[str, float, float], dict[str, Any]] = {}
    for row in grid:
        if not row["feasible_pixel_budget"]:
            continue
        fwhm = float(row["fwhm_nm"])
        ratio = float(row["requested_sampling_ratio"])
        if (
            ratio == fwhm_ratio
            or abs(fwhm - sampling_fwhm) < 1.0e-12
            or (abs(fwhm - minimum_fwhm) < 1.0e-12 and ratio == fallback_ratio)
        ):
            key = (str(row["band"]), fwhm, ratio)
            selected[key] = row
    ordered = sorted(selected.values(), key=lambda item: (
        item["band"], item["fwhm_nm"], item["requested_sampling_ratio"],
    ))
    return ordered


def _build_instrument(
    config: dict[str, Any], band: dict[str, Any], fwhm_nm: float, pixel_count: int,
) -> GeneralSpectrometerModel:
    fixed = config["instrument_design"]["fixed_instrument"]
    return build_generic_silicon_oes_model(
        exposure_s=float(fixed["exposure_s"]),
        conversion_counts_m2_sr_per_joule=float(
            fixed["conversion_counts_m2_sr_per_joule"]
        ),
        ilsf_fwhm_m=float(fwhm_nm) * 1e-9,
        dark_rate_counts_s=float(fixed["dark_rate_counts_per_s"]),
        read_noise_std_counts=float(fixed["read_noise_std_counts"]),
        full_well_counts=float(fixed["full_well_counts"]),
        wavelength_min_m=float(band["wavelength_min_nm"]) * 1e-9,
        wavelength_max_m=float(band["wavelength_max_nm"]) * 1e-9,
        pixel_count=int(pixel_count),
        adc_bits=int(fixed["adc_bits"]),
        wavelength_medium=WavelengthMedium.VACUUM,
    )


def _band_spectra(
    dataset: Any,
    config: dict[str, Any],
    band_name: str,
    band: dict[str, Any],
) -> dict[str, Any]:
    reference = config["reference_case"]
    te = float(reference["electron_temperature_eV"])
    ne = float(reference["electron_density_m3"])
    n_ar = float(reference["total_argon_m3"])
    los = float(reference["line_of_sight_m"])
    relative_step = float(reference["relative_step"])
    min_fwhm = min(float(value) for value in config["instrument_design"]["fwhm_nm"])
    wavelength_m = build_atm01_source_grid(
        dataset,
        lower_m=float(band["wavelength_min_nm"]) * 1e-9,
        upper_m=float(band["wavelength_max_nm"]) * 1e-9,
        gaussian_sigma_m=0.04e-9,
        lorentz_hwhm_m=0.01e-9,
        sampling_fwhm_m=min_fwhm * 1e-9,
    )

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

    return {
        "band": band_name,
        "wavelength_m": np.asarray(wavelength_m, dtype=np.float64),
        "base": spectrum_density(te, ne),
        "te_plus": spectrum_density(te * (1.0 + relative_step), ne),
        "te_minus": spectrum_density(te * (1.0 - relative_step), ne),
        "ne_plus": spectrum_density(te, ne * (1.0 + relative_step)),
        "ne_minus": spectrum_density(te, ne * (1.0 - relative_step)),
    }


def _simulate_counts(
    wavelength_m: np.ndarray,
    density: np.ndarray,
    instrument: GeneralSpectrometerModel,
    *,
    rng: np.random.Generator | None = None,
) -> np.ndarray:
    observation = simulate_general_spectrometer(
        wavelength_m,
        density,
        instrument,
        wavelength_medium=WavelengthMedium.VACUUM,
        rng=rng,
    )
    return np.asarray(observation.expected_linear_counts, dtype=np.float64)


def _config_information_row(
    config: dict[str, Any],
    row: dict[str, Any],
    band_spectrum: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    band = config["instrument_design"]["bands"][row["band"]]
    instrument = _build_instrument(
        config, band, float(row["fwhm_nm"]), int(row["pixel_count"]),
    )
    wavelength_m = band_spectrum["wavelength_m"]
    base_counts = _simulate_counts(wavelength_m, band_spectrum["base"], instrument)
    te_plus = _simulate_counts(wavelength_m, band_spectrum["te_plus"], instrument)
    te_minus = _simulate_counts(wavelength_m, band_spectrum["te_minus"], instrument)
    ne_plus = _simulate_counts(wavelength_m, band_spectrum["ne_plus"], instrument)
    ne_minus = _simulate_counts(wavelength_m, band_spectrum["ne_minus"], instrument)
    relative_step = float(config["reference_case"]["relative_step"])
    jacobian = np.column_stack((
        (te_plus - te_minus) / (2.0 * relative_step),
        (ne_plus - ne_minus) / (2.0 * relative_step),
    ))
    sigma_unit = np.maximum(base_counts, np.finfo(np.float64).tiny)
    weighted_unit = jacobian / sigma_unit[:, np.newaxis]
    svd = svd_diagnostics(weighted_unit, relative_threshold=1.0e-8)
    fisher = fisher_diagnostics(weighted_unit, relative_threshold=1.0e-8)
    std_unit = (
        None if fisher.parameter_standard_deviations is None
        else np.asarray(fisher.parameter_standard_deviations, dtype=np.float64)
    )
    weakest = svd.right_singular_vectors[-1]
    target_std = float(config["snr_study"]["target_relative_std"])
    snr_levels = [float(value) for value in config["snr_study"]["snr_levels"]]
    if std_unit is not None and np.all(std_unit > 0.0):
        required_te = float(std_unit[0] / target_std)
        required_ne = float(std_unit[1] / target_std)
        required_snr = max(required_te, required_ne)
    else:
        required_te = None
        required_ne = None
        required_snr = None
    if required_snr is None:
        information_class = "rank_deficient"
    elif required_snr <= 5.0:
        information_class = "snr_le_5"
    elif required_snr <= 10.0:
        information_class = "snr_le_10"
    elif required_snr <= 20.0:
        information_class = "snr_le_20"
    elif required_snr <= 50.0:
        information_class = "snr_le_50"
    elif required_snr <= 100.0:
        information_class = "snr_le_100"
    else:
        information_class = "snr_gt_100"
    result_row: dict[str, Any] = {
        "band": row["band"],
        "fwhm_nm": float(row["fwhm_nm"]),
        "requested_sampling_ratio": float(row["requested_sampling_ratio"]),
        "pixel_count": int(row["pixel_count"]),
        "actual_samples_per_fwhm": float(row["actual_samples_per_fwhm"]),
        "mean_pixel_spacing_nm": float(row["mean_pixel_spacing_nm"]),
        "expected_counts_sum": float(np.sum(base_counts)),
        "expected_counts_peak": float(np.max(base_counts)),
        "numerical_rank": int(svd.numerical_rank),
        "condition_number": float(svd.condition_number)
        if math.isfinite(float(svd.condition_number)) else None,
        "singular_value_1": float(svd.singular_values[0]),
        "singular_value_2": float(svd.singular_values[1])
        if svd.singular_values.size > 1 else None,
        "weakest_direction_log_temperature": float(weakest[0]),
        "weakest_direction_log_density": float(weakest[1]),
        "fisher_numerical_rank": int(fisher.numerical_rank),
        "relative_std_te_at_snr_1": None if std_unit is None else float(std_unit[0]),
        "relative_std_ne_at_snr_1": None if std_unit is None else float(std_unit[1]),
        "required_snr_te_for_10pct": required_te,
        "required_snr_ne_for_10pct": required_ne,
        "required_snr_for_10pct": required_snr,
        "information_class": information_class,
        "noise_model": str(config["snr_study"]["noise_model"]),
    }
    for snr in snr_levels:
        label = f"snr{int(snr)}"
        result_row[f"relative_std_te_{label}"] = (
            None if std_unit is None else float(std_unit[0] / snr)
        )
        result_row[f"relative_std_ne_{label}"] = (
            None if std_unit is None else float(std_unit[1] / snr)
        )
    return result_row, {
        "instrument": instrument,
        "base_counts": base_counts,
        "jacobian": jacobian,
        "sigma_unit": sigma_unit,
        "weighted_unit": weighted_unit,
        "fisher": fisher,
    }


def _synthetic_result(whitened: np.ndarray, dof: int) -> Any:
    residuals = np.asarray(whitened, dtype=np.float64)
    rchi2 = float(np.dot(residuals, residuals) / dof) if dof > 0 else None
    return SimpleNamespace(
        status="converged",
        reason_code=None,
        whitened_residuals=residuals,
        degrees_of_freedom=int(dof),
        reduced_statistic=rchi2,
        best_solution_on_boundary=False,
        inconsistent_multistart=False,
    )


def _verdict_counts(assessments: list[Any]) -> dict[str, Any]:
    verdicts: dict[str, int] = {}
    reasons: dict[str, int] = {}
    cautions: dict[str, int] = {}
    for item in assessments:
        verdicts[item.verdict] = verdicts.get(item.verdict, 0) + 1
        for reason in item.rejection_reasons:
            reasons[reason] = reasons.get(reason, 0) + 1
        for caution in item.caution_reasons:
            cautions[caution] = cautions.get(caution, 0) + 1
    n = len(assessments)
    return {
        "draws": n,
        "verdict_counts": verdicts,
        "verdict_fractions": {
            key: value / n for key, value in sorted(verdicts.items())
        },
        "rejection_reason_counts": reasons,
        "caution_reason_counts": cautions,
    }


def reliability_calibration(
    config: dict[str, Any],
    representative_rows: list[dict[str, Any]],
    simulations: list[dict[str, Any]],
) -> dict[str, Any]:
    calibration = config["reliability_calibration"]
    n = int(calibration["residual_length"])
    dof = n - 2
    draws = int(calibration["null_draws"])
    rng = np.random.default_rng(int(calibration["random_seed"]))
    noise_scale_results: dict[str, Any] = {}
    for scale in calibration["noise_scales"]:
        assessments = []
        for _ in range(draws):
            residuals = rng.normal(0.0, float(scale), size=n)
            assessments.append(assess_diagnostic_reliability(
                _synthetic_result(residuals, dof),
                is_locally_full_rank=True,
            ))
        noise_scale_results[str(scale)] = _verdict_counts(assessments)
    block_pattern = np.concatenate((
        np.ones(n // 2, dtype=np.float64),
        -np.ones(n - n // 2, dtype=np.float64),
    ))
    block_norm = math.sqrt(float(np.dot(block_pattern, block_pattern)))
    block_pattern = block_pattern / block_norm * math.sqrt(dof)
    clustered_noisefree = assess_diagnostic_reliability(
        _synthetic_result(block_pattern * 1.0e-8, dof),
        is_locally_full_rank=True,
    )
    mismatch_results: dict[str, Any] = {}
    for amplitude in calibration["mismatch_amplitudes"]:
        residual = block_pattern * float(amplitude)
        assessment = assess_diagnostic_reliability(
            _synthetic_result(residual, dof),
            is_locally_full_rank=True,
        )
        mismatch_results[str(amplitude)] = {
            "verdict": assessment.verdict,
            "rejection_reasons": list(assessment.rejection_reasons),
            "caution_reasons": list(assessment.caution_reasons),
            "reduced_statistic": assessment.reduced_statistic,
            "sign_runs_z_score": assessment.sign_runs_z_score,
        }
    outlier_assessments = []
    for _ in range(draws):
        residuals = rng.normal(0.0, 1.0, size=n)
        residuals[n // 2] = float(calibration["outlier_sigma"])
        outlier_assessments.append(assess_diagnostic_reliability(
            _synthetic_result(residuals, dof),
            is_locally_full_rank=True,
        ))
    outlier_summary = _verdict_counts(outlier_assessments)
    coverage_cfg = calibration["coverage"]
    coverage_draws = int(coverage_cfg["draws"])
    coverage_rng = np.random.default_rng(int(coverage_cfg["random_seed"]))
    if representative_rows:
        rep_spec = config["noise_realizations"]["representative_case"]
        rep_index = next(
            (
                index for index, row in enumerate(representative_rows)
                if row["band"] == rep_spec["band"]
                and abs(row["fwhm_nm"] - float(rep_spec["fwhm_nm"])) < 1e-12
                and abs(
                    row["requested_sampling_ratio"]
                    - float(rep_spec["sampling_ratio"])
                ) < 1e-12
            ),
            0,
        )
        weighted = simulations[rep_index]["weighted_unit"]
        fisher = fisher_diagnostics(weighted, relative_threshold=1.0e-8)
    else:
        fisher = None
    coverage: dict[str, Any] = {"available": False}
    if fisher is not None and fisher.covariance is not None:
        covariance = np.asarray(fisher.covariance, dtype=np.float64)
        standard = np.sqrt(np.maximum(np.diag(covariance), 0.0))
        samples = coverage_rng.multivariate_normal(
            np.zeros(2, dtype=np.float64), covariance, size=coverage_draws,
        )
        standardized = samples / standard[np.newaxis, :]
        coverage = {
            "available": True,
            "draws": coverage_draws,
            "random_seed": int(coverage_cfg["random_seed"]),
            "covariance": covariance.tolist(),
            "one_sigma_coverage_te": float(np.mean(np.abs(standardized[:, 0]) <= 1.0)),
            "one_sigma_coverage_ne": float(np.mean(np.abs(standardized[:, 1]) <= 1.0)),
            "two_sigma_coverage_te": float(np.mean(np.abs(standardized[:, 0]) <= 2.0)),
            "two_sigma_coverage_ne": float(np.mean(np.abs(standardized[:, 1]) <= 2.0)),
            "note": (
                "Local linear Gaussian Monte Carlo coverage check of the Jacobian; "
                "not a nonlinear profile/empirical interval calibration."
            ),
        }
    return {
        "iid_null_noise_scale": noise_scale_results,
        "clustered_noisefree_small_residual": {
            "verdict": clustered_noisefree.verdict,
            "rejection_reasons": list(clustered_noisefree.rejection_reasons),
            "caution_reasons": list(clustered_noisefree.caution_reasons),
            "sign_runs_z_score": clustered_noisefree.sign_runs_z_score,
            "reduced_statistic": clustered_noisefree.reduced_statistic,
        },
        "clustered_mismatch_amplitude": mismatch_results,
        "outlier_injection": outlier_summary,
        "local_linear_coverage": coverage,
        "caveat": (
            "These residual-pattern experiments test the existing reliability gate "
            "on synthetic residual vectors; they do not modify gate thresholds and "
            "do not replace full nonlinear inversion calibration."
        ),
    }


def _noise_realization_rows(
    config: dict[str, Any],
    representative_rows: list[dict[str, Any]],
    simulations: list[dict[str, Any]],
    band_spectra: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    spec = config["noise_realizations"]["representative_case"]
    index = next(
        (idx for idx, row in enumerate(representative_rows)
         if row["band"] == spec["band"]
         and abs(row["fwhm_nm"] - float(spec["fwhm_nm"])) < 1e-12
         and abs(row["requested_sampling_ratio"] - float(spec["sampling_ratio"])) < 1e-12),
        0,
    )
    row = representative_rows[index]
    simulation = simulations[index]
    band = config["instrument_design"]["bands"][row["band"]]
    instrument = _build_instrument(
        config, band, float(row["fwhm_nm"]), int(row["pixel_count"]),
    )
    band_spectrum = band_spectra[row["band"]]
    base_counts = simulation["base_counts"]
    jacobian = simulation["jacobian"]
    variance = np.maximum(base_counts, 1.0)
    sigma = np.sqrt(variance)
    weighted = jacobian / sigma[:, np.newaxis]
    fisher = fisher_diagnostics(weighted, relative_threshold=1.0e-8)
    covariance = (
        None if fisher.covariance is None
        else np.asarray(fisher.covariance, dtype=np.float64)
    )
    rows: list[dict[str, Any]] = []
    for seed in config["noise_realizations"]["seeds"]:
        rng = np.random.default_rng(int(seed))
        observation = simulate_general_spectrometer(
            band_spectrum["wavelength_m"],
            band_spectrum["base"],
            instrument,
            wavelength_medium=WavelengthMedium.VACUUM,
            rng=rng,
        )
        sampled = np.asarray(observation.counts, dtype=np.float64)
        residual = sampled - base_counts
        if covariance is not None:
            delta = covariance @ (weighted.T @ (residual / sigma))
            te_error = float(delta[0])
            ne_error = float(delta[1])
        else:
            te_error = None
            ne_error = None
        rows.append({
            "case_id": "noise-realization-nir-fwhm0p5-ratio2",
            "seed": int(seed),
            "band": row["band"],
            "fwhm_nm": float(row["fwhm_nm"]),
            "requested_sampling_ratio": float(row["requested_sampling_ratio"]),
            "pixel_count": int(row["pixel_count"]),
            "linearized_log_temperature_error": te_error,
            "linearized_log_density_error": ne_error,
            "note": (
                "Linearized Fisher/WLS propagation of Poisson-sampled instrument "
                "counts; not a full nonlinear refit."
            ),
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
        raise FileExistsError(f"P1 instrument information run directory exists: {output_dir}")
    config_path = arguments.config.resolve()
    config = _read_config(config_path)
    output_dir.mkdir(parents=True, exist_ok=False)
    started = time.perf_counter()
    design_rows = design_grid_rows(config)
    representative_rows = representative_designs(config)
    _write_csv(output_dir / "instrument_design_grid.csv", design_rows)
    dataset = build_atm01_dataset()
    band_spectra = {
        band_name: _band_spectra(dataset, config, band_name, band)
        for band_name, band in config["instrument_design"]["bands"].items()
    }
    information_rows: list[dict[str, Any]] = []
    simulations: list[dict[str, Any]] = []
    for row in representative_rows:
        info_row, simulation = _config_information_row(
            config, row, band_spectra[row["band"]],
        )
        information_rows.append(info_row)
        simulations.append(simulation)
        print(
            f"[{row['band']} fwhm={row['fwhm_nm']} ratio={row['requested_sampling_ratio']}] "
            f"pixels={row['pixel_count']} rank={info_row['numerical_rank']} "
            f"cond={info_row['condition_number']} class={info_row['information_class']}",
            flush=True,
        )
    _write_csv(output_dir / "instrument_information_summary.csv", information_rows)
    calibration = reliability_calibration(
        config, representative_rows, simulations,
    )
    _write_json(output_dir / "reliability_calibration.json", calibration)
    noise_rows = _noise_realization_rows(
        config, representative_rows, simulations, band_spectra,
    )
    _write_csv(output_dir / "noise_realizations.csv", noise_rows)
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
        "design_grid_row_count": len(design_rows),
        "design_feasible_count": sum(row["feasible_pixel_budget"] for row in design_rows),
        "representative_config_count": len(representative_rows),
        "information_class_counts": {
            cls: sum(row["information_class"] == cls for row in information_rows)
            for cls in sorted({row["information_class"] for row in information_rows})
        },
        "instrument_information": information_rows,
        "reliability_calibration": calibration,
        "noise_realization_rows": noise_rows,
        "total_elapsed_s": elapsed,
    }
    _write_json(output_dir / "instrument_information_summary.json", summary)
    _write_json(output_dir / "config.snapshot.json", {
        "run_id": run_id,
        "config_path": str(config_path.relative_to(ROOT)),
        "config_sha256": hashlib.sha256(config_path.read_bytes()).hexdigest(),
        "evidence_level": "E3",
    })
    print(json.dumps({
        "run_id": run_id,
        "output_root": str(output_dir.relative_to(ROOT)),
        "design_grid_rows": len(design_rows),
        "representative_configs": len(representative_rows),
        "information_class_counts": summary["information_class_counts"],
        "total_elapsed_s": elapsed,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

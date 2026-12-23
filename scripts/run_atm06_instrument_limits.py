"""ATM-06 instrument limits with Poisson+readout Fisher, real SNR levels and phase maps."""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import math
import time
from concurrent.futures import ProcessPoolExecutor
from typing import Any
from uuid import uuid4

import numpy as np

from arspectwin.identifiability.local import fisher_diagnostics, svd_diagnostics
from arspectwin.identifiability.scene_identifiability import analyze_local_identifiability
from arspectwin.infer.mismatch_diagnostics import assess_diagnostic_reliability
from arspectwin.infer.unified_problem import (
    BoundInferenceProblem,
    DiagnosticObservation,
    ForwardModelIdentity,
    InferenceProblem,
    ParameterSpec,
    solve_inference_problem,
)
from arspectwin.instrument.general import (
    GeneralSpectrometerModel,
    build_generic_silicon_oes_model,
    simulate_general_spectrometer,
)
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.ar_coupled_theory import (
    atm01_model_identity,
    build_atm01_source_grid,
    compute_atm01_spectra,
    solve_atm01_steady,
)

try:
    from .paper01_common import (
        EVIDENCE_ROOT,
        ROOT,
        assert_truth_isolated,
        dataset_by_name,
        write_csv_artifact,
        write_json_artifact,
    )
except ImportError:
    from paper01_common import (
        EVIDENCE_ROOT,
        ROOT,
        assert_truth_isolated,
        dataset_by_name,
        write_csv_artifact,
        write_json_artifact,
    )

REFERENCE_TE = 2.0
REFERENCE_NE = 1.0e17
N_AR = 1.0e18
MAX_PIXELS = 32768
FWHM_LEVELS = (0.05, 0.15, 0.5, 1.0, 2.0)
SAMPLING_LEVELS = (0.5, 1.0, 2.0, 4.0, 8.0)
SNR_LEVELS = (5, 10, 20, 50, 100, 300)
BANDS = {
    "300-650 nm": (300.0, 650.0),
    "650-950 nm": (650.0, 950.0),
    "300-950 nm full reference": (300.0, 950.0),
}
MAIN_PHASE_BAND = "650-950 nm"
RELATIVE_STEP = 1.0e-4
PIXEL_STARTS = (
    (2.0, 1.0e17),
    (1.25, 3.0e16),
    (3.0, 3.0e17),
    (2.0, 1.0e19),
)
PIXEL_MAX_EVALUATIONS_PER_START = 100

_WORKER_SPECTRA: dict[str, _WorkerBandCache] = {}


def exposure_for_target_snr(
    peak_signal_rate_counts_s: float,
    dark_rate_counts_s: float,
    read_noise_std_counts: float,
    target_snr: float,
) -> float:
    """Exposure solving peak signal^2 = SNR^2 * (shot signal + shot dark + read variance)."""
    if peak_signal_rate_counts_s <= 0.0 or target_snr <= 0.0:
        raise ValueError("peak signal rate and target SNR must be positive")
    a = peak_signal_rate_counts_s ** 2
    b = target_snr ** 2 * (peak_signal_rate_counts_s + dark_rate_counts_s)
    c = target_snr ** 2 * read_noise_std_counts ** 2
    return float((b + math.sqrt(b * b + 4.0 * a * c)) / (2.0 * a))


def poisson_readout_fisher_metrics(
    jacobian_log_params: np.ndarray,
    signal_mean_counts: np.ndarray,
    dark_counts: float,
    read_noise_std_counts: float,
    full_well_counts: float,
) -> dict[str, Any]:
    """Fisher/SVD on unsaturated pixels with variance = signal + dark + read_noise^2."""
    signal_mean = np.asarray(signal_mean_counts, dtype=np.float64)
    jacobian = np.asarray(jacobian_log_params, dtype=np.float64)
    total_mean = signal_mean + float(dark_counts)
    saturated = total_mean > float(full_well_counts)
    variance = total_mean + float(read_noise_std_counts) ** 2
    valid = (~saturated) & (variance > 0.0)
    valid_count = int(np.count_nonzero(valid))
    if jacobian.shape[0] != signal_mean.size:
        raise ValueError("Jacobian row count must equal signal mean pixel count")
    dark_dominated_fraction = float(np.mean(dark_counts >= signal_mean))
    base_result = {
        "local_full_rank": False,
        "weakest_direction_log_temperature": None,
        "weakest_direction_log_density": None,
        "relative_std_log_te": None,
        "relative_std_log_ne": None,
        "corr_log_te_log_ne": None,
        "valid_unsaturated_pixel_count": valid_count,
        "saturated_pixel_count": int(np.count_nonzero(saturated)),
        "saturated_pixel_fraction": float(np.mean(saturated)),
        "expected_peak_counts": float(np.max(total_mean)),
        "expected_counts_sum": float(np.sum(total_mean)),
        "dark_shot_noise_dominant_pixel_fraction": dark_dominated_fraction,
    }
    if valid_count < 2:
        return {
            **base_result,
            "rank": 0,
            "condition_number": None,
            "singular_value_1": None,
            "singular_value_2": None,
        }
    weighted = jacobian[valid] / np.sqrt(variance[valid])[:, np.newaxis]
    svd = svd_diagnostics(weighted, relative_threshold=1.0e-8)
    fisher = fisher_diagnostics(weighted, relative_threshold=1.0e-8)
    std_rel = (
        None if fisher.parameter_standard_deviations is None
        else np.asarray(fisher.parameter_standard_deviations, dtype=np.float64)
    )
    corr = (
        None
        if fisher.correlation_matrix is None
        else float(fisher.correlation_matrix[0, 1])
    )
    weakest = svd.right_singular_vectors[-1]
    return {
        "rank": int(svd.numerical_rank),
        "local_full_rank": bool(svd.numerical_rank == 2),
        "condition_number": (
            float(svd.condition_number) if math.isfinite(float(svd.condition_number)) else None
        ),
        "singular_value_1": float(svd.singular_values[0]),
        "singular_value_2": (
            float(svd.singular_values[1]) if svd.singular_values.size > 1 else None
        ),
        "weakest_direction_log_temperature": float(weakest[0]),
        "weakest_direction_log_density": float(weakest[1]),
        "relative_std_log_te": None if std_rel is None else float(std_rel[0]),
        "relative_std_log_ne": None if std_rel is None else float(std_rel[1]),
        "corr_log_te_log_ne": corr,
        **{k: v for k, v in base_result.items() if k not in (
            "local_full_rank", "weakest_direction_log_temperature",
            "weakest_direction_log_density", "relative_std_log_te",
            "relative_std_log_ne", "corr_log_te_log_ne",
        )},
    }


@dataclasses.dataclass(frozen=True)
class _WorkerBandCache:
    band_label: str
    source_wavelength_m: np.ndarray
    base_density: np.ndarray
    te_plus_density: np.ndarray
    te_minus_density: np.ndarray
    ne_plus_density: np.ndarray
    ne_minus_density: np.ndarray


def _get_band_cache(band_label: str, shift_nm: float = 0.0) -> _WorkerBandCache:
    key = f"{band_label}|{shift_nm:+.6f}"
    cached = _WORKER_SPECTRA.get(key)
    if cached is not None:
        return cached
    lo, hi = BANDS[band_label]
    dataset = dataset_by_name("nominal")
    wavelength_m = build_atm01_source_grid(
        dataset,
        lower_m=(lo + shift_nm) * 1e-9,
        upper_m=(hi + shift_nm) * 1e-9,
        gaussian_sigma_m=0.04e-9,
        lorentz_hwhm_m=0.01e-9,
        sampling_fwhm_m=0.05e-9,
    )

    def density(te: float, ne: float) -> np.ndarray:
        state = solve_atm01_steady(
            dataset, electron_temperature_eV=te,
            electron_density_m3=ne, total_argon_m3=N_AR,
        )
        spectra = compute_atm01_spectra(
            dataset, state.state_ids, state.population_m3, wavelength_m,
            line_of_sight_m=0.05,
            gaussian_sigma_m=0.04e-9,
            lorentz_hwhm_m=0.01e-9,
            wavelength_medium=WavelengthMedium.VACUUM,
        )
        return np.asarray(spectra.mixed.spectral_density_W_m2_sr_m, dtype=np.float64)

    result = _WorkerBandCache(
        band_label=band_label,
        source_wavelength_m=wavelength_m,
        base_density=density(REFERENCE_TE, REFERENCE_NE),
        te_plus_density=density(REFERENCE_TE * math.exp(RELATIVE_STEP), REFERENCE_NE),
        te_minus_density=density(REFERENCE_TE * math.exp(-RELATIVE_STEP), REFERENCE_NE),
        ne_plus_density=density(REFERENCE_TE, REFERENCE_NE * math.exp(RELATIVE_STEP)),
        ne_minus_density=density(REFERENCE_TE, REFERENCE_NE * math.exp(-RELATIVE_STEP)),
    )
    _WORKER_SPECTRA[key] = result
    return result


def _build_instrument(
    band_min_nm: float,
    band_max_nm: float,
    fwhm_nm: float,
    ratio: float,
    *,
    exposure_s: float = 1.0,
    dark_rate_counts_s: float = 0.2,
    read_noise_std_counts: float = 0.0,
    full_well_counts: float = 1.0e9,
    response_tilt: float = 0.0,
    wavelength_shift_nm: float = 0.0,
) -> tuple[GeneralSpectrometerModel, int, float]:
    span = band_max_nm - band_min_nm
    spacing = fwhm_nm / ratio
    pixels = max(2, int(math.ceil(span / spacing - 1.0e-12)))
    lo = (band_min_nm + wavelength_shift_nm) * 1e-9
    hi = (band_max_nm + wavelength_shift_nm) * 1e-9
    model = build_generic_silicon_oes_model(
        exposure_s=exposure_s,
        conversion_counts_m2_sr_per_joule=1.0e6,
        ilsf_fwhm_m=fwhm_nm * 1e-9,
        dark_rate_counts_s=dark_rate_counts_s,
        read_noise_std_counts=read_noise_std_counts,
        full_well_counts=full_well_counts,
        wavelength_min_m=lo,
        wavelength_max_m=hi,
        pixel_count=pixels,
        adc_bits=32,
        wavelength_medium=WavelengthMedium.VACUUM,
    )
    if response_tilt != 0.0:
        curve_lambda = np.asarray(model.response_wavelength_m, dtype=np.float64)
        normalized = (curve_lambda - curve_lambda[0]) / max(
            curve_lambda[-1] - curve_lambda[0], 1e-30
        )
        response = np.maximum(1.0 + response_tilt * (normalized - 0.5), 0.05)
        model = dataclasses.replace(model, response=np.asarray(response, dtype=np.float64))
    return model, pixels, float(span / pixels)


def _expected_signal_rate_and_log_jacobian(
    cache: _WorkerBandCache,
    instrument: GeneralSpectrometerModel,
) -> tuple[np.ndarray, np.ndarray]:
    dark_rate = instrument.dark_rate_counts_s
    exposure = instrument.exposure_s

    def signal_counts(density: np.ndarray) -> np.ndarray:
        obs = simulate_general_spectrometer(
            cache.source_wavelength_m, density, instrument,
            wavelength_medium=WavelengthMedium.VACUUM,
        )
        linear = np.asarray(obs.expected_linear_counts, dtype=np.float64)
        return (linear - dark_rate * exposure) / exposure

    base_rate = signal_counts(cache.base_density)
    te_rate_p = signal_counts(cache.te_plus_density)
    te_rate_m = signal_counts(cache.te_minus_density)
    ne_rate_p = signal_counts(cache.ne_plus_density)
    ne_rate_m = signal_counts(cache.ne_minus_density)
    jacobian_log = np.column_stack((
        (te_rate_p - te_rate_m) / (2.0 * RELATIVE_STEP),
        (ne_rate_p - ne_rate_m) / (2.0 * RELATIVE_STEP),
    ))
    return np.maximum(base_rate, 0.0), jacobian_log


def _snr_metrics_for_rates(
    signal_rate: np.ndarray,
    jacobian_log_rate: np.ndarray,
    *,
    dark_rate: float,
    read_noise_std: float,
    full_well_counts: float,
    target_snr: float,
) -> tuple[float, dict[str, Any]]:
    exposure = exposure_for_target_snr(
        float(np.max(signal_rate)), dark_rate, read_noise_std, target_snr,
    )
    metrics = poisson_readout_fisher_metrics(
        jacobian_log_rate * exposure,
        signal_rate * exposure,
        dark_rate * exposure,
        read_noise_std,
        full_well_counts,
    )
    mean_total = signal_rate * exposure + dark_rate * exposure
    valid = mean_total <= full_well_counts
    achieved_peak_snr = (
        float(np.max((signal_rate[valid] * exposure) / np.sqrt(
            mean_total[valid] + read_noise_std ** 2
        )))
        if np.any(valid) else 0.0
    )
    return exposure, {
        "target_snr": float(target_snr),
        "exposure_days_for_target_snr": exposure / 86400.0,
        **metrics,
        "achieved_unsaturated_peak_snr": achieved_peak_snr,
    }


def _eval_grid_pair(task: tuple[Any, ...]) -> dict[str, Any]:
    band_label, fwhm, ratio = task[0], float(task[1]), float(task[2])
    lo, hi = BANDS[band_label]
    planned_pixels = max(2, int(math.ceil((hi - lo) / (fwhm / ratio) - 1.0e-12)))
    design_row = {
        "band": band_label,
        "wavelength_min_nm": lo,
        "wavelength_max_nm": hi,
        "fwhm_nm": fwhm,
        "sampling_per_fwhm": ratio,
        "pixel_count": planned_pixels,
        "feasible_pixel_budget": planned_pixels <= MAX_PIXELS,
        "max_pixel_budget": MAX_PIXELS,
    }
    snr_rows: list[dict[str, Any]] = []
    summary_row: dict[str, Any] | None = None
    if planned_pixels <= MAX_PIXELS:
        cache = _get_band_cache(band_label)
        instrument, actual_pixels, spacing = _build_instrument(lo, hi, fwhm, ratio)
        signal_rate, j_log_rate = _expected_signal_rate_and_log_jacobian(cache, instrument)
        snr_300_row = None
        for snr in SNR_LEVELS:
            exposure, metrics = _snr_metrics_for_rates(
                signal_rate, j_log_rate,
                dark_rate=instrument.dark_rate_counts_s,
                read_noise_std=instrument.read_noise_std_counts,
                full_well_counts=instrument.full_well_counts,
                target_snr=float(snr),
            )
            row = {
                "band": band_label,
                "wavelength_min_nm": lo,
                "wavelength_max_nm": hi,
                "fwhm_nm": fwhm,
                "sampling_per_fwhm": ratio,
                "pixel_count": actual_pixels,
                "mean_spacing_nm": spacing,
                "exposure_s_for_target_snr": exposure,
                "noise_model": "poisson_signal_plus_dark_plus_gaussian_read_unsaturated_mask",
                **metrics,
            }
            snr_rows.append(row)
            if snr == 300:
                snr_300_row = row
        assert snr_300_row is not None
        summary_row = dict(snr_300_row)
        summary_row["crlb_rel_std_te_at_target_snr"] = snr_300_row["relative_std_log_te"]
        summary_row["crlb_rel_std_ne_at_target_snr"] = snr_300_row["relative_std_log_ne"]
    return {"design_row": design_row, "snr_rows": snr_rows, "summary_row": summary_row}


def _eval_perturbation(kwargs: dict[str, Any]) -> dict[str, Any]:
    band_label = MAIN_PHASE_BAND
    fwhm, ratio = 0.5, 2.0
    lo, hi = BANDS[band_label]
    defaults = {
        "exposure_s": 1.0,
        "dark_rate_counts_s": 0.2,
        "read_noise_std_counts": 0.0,
        "full_well_counts": 1.0e9,
        "response_tilt": 0.0,
        "wavelength_shift_nm": 0.0,
    }
    effective = {**defaults, **kwargs}
    cache = _get_band_cache(band_label, float(effective["wavelength_shift_nm"]))
    inst_kwargs = {key: value for key, value in effective.items() if key != "label"}
    instrument, pixels, spacing = _build_instrument(lo, hi, fwhm, ratio, **inst_kwargs)
    signal_rate, j_log_rate = _expected_signal_rate_and_log_jacobian(cache, instrument)
    metrics = poisson_readout_fisher_metrics(
        j_log_rate * effective["exposure_s"],
        signal_rate * effective["exposure_s"],
        effective["dark_rate_counts_s"] * effective["exposure_s"],
        effective["read_noise_std_counts"],
        effective["full_well_counts"],
    )
    return {
        "perturbation": kwargs.get("label", "baseline"),
        "band": band_label,
        "fwhm_nm": fwhm,
        "sampling_per_fwhm": ratio,
        "pixel_count": pixels,
        "mean_spacing_nm": spacing,
        **{key: value for key, value in effective.items() if key != "label"},
        "noise_model": "poisson_signal_plus_dark_plus_gaussian_read_unsaturated_mask",
        **metrics,
    }


def _pixel_objective(
    predictor: Any, observation: DiagnosticObservation, estimates: dict[str, float] | None,
) -> float | None:
    if estimates is None:
        return None
    te = estimates.get("electron_temperature_eV")
    ne = estimates.get("electron_density_m3")
    if te is None or ne is None:
        return None
    pred = predictor({"electron_temperature_eV": float(te), "electron_density_m3": float(ne)})
    mask = np.asarray(observation.valid_mask, dtype=np.bool_)
    values = np.asarray(observation.values, dtype=np.float64)
    variance = np.asarray(observation.variance, dtype=np.float64)
    return float(np.sum(((pred[mask] - values[mask]) ** 2) / variance[mask]))


def _run_pixel_inversion(task: dict[str, Any]) -> dict[str, Any]:
    lo, hi = task["band_nm"]
    fwhm = float(task["fwhm_nm"])
    ratio = float(task["sampling_per_fwhm"])
    target_snr = float(task["target_snr"])
    truth_te = float(task["truth_te"])
    truth_ne = float(task["truth_ne"])
    label = str(task["label"])
    cache = _get_band_cache(MAIN_PHASE_BAND)
    source_wavelength_m = cache.source_wavelength_m
    dataset = dataset_by_name("nominal")

    def forward_counts(te: float, ne: float, inst: GeneralSpectrometerModel) -> np.ndarray:
        state = solve_atm01_steady(
            dataset, electron_temperature_eV=te,
            electron_density_m3=ne, total_argon_m3=N_AR,
        )
        spectra = compute_atm01_spectra(
            dataset, state.state_ids, state.population_m3, source_wavelength_m,
            line_of_sight_m=0.05,
            gaussian_sigma_m=0.04e-9,
            lorentz_hwhm_m=0.01e-9,
            wavelength_medium=WavelengthMedium.VACUUM,
        )
        density = np.asarray(spectra.mixed.spectral_density_W_m2_sr_m, dtype=np.float64)
        obs = simulate_general_spectrometer(
            source_wavelength_m, density,
            inst, wavelength_medium=WavelengthMedium.VACUUM,
        )
        return np.asarray(obs.expected_linear_counts, dtype=np.float64)

    unit_inst, _, _ = _build_instrument(lo, hi, fwhm, ratio)
    unit_linear = forward_counts(truth_te, truth_ne, unit_inst)
    dark_unit = unit_inst.dark_rate_counts_s * unit_inst.exposure_s
    signal_unit = np.maximum(unit_linear - dark_unit, 0.0)
    exposure_s = exposure_for_target_snr(
        float(np.max(signal_unit)), unit_inst.dark_rate_counts_s, 0.0, target_snr,
    )
    inst, pixel_count, _ = _build_instrument(
        lo, hi, fwhm, ratio, exposure_s=exposure_s, read_noise_std_counts=2.0,
    )
    mean_linear = forward_counts(truth_te, truth_ne, inst)
    saturated_mask = mean_linear >= inst.full_well_counts
    valid_mask = ~saturated_mask
    seed = int.from_bytes(hashlib.sha256(label.encode()).digest()[:4], "little")
    rng = np.random.default_rng(seed)
    sampled = rng.poisson(mean_linear).astype(np.float64)
    sampled += rng.normal(0.0, inst.read_noise_std_counts, size=sampled.shape)
    sampled = np.maximum(sampled, 0.0)
    variance = np.maximum(mean_linear + inst.read_noise_std_counts ** 2, 1.0)
    obs_key = hashlib.sha256(inst.pixel_edges_m.tobytes()).hexdigest()
    observation = DiagnosticObservation(
        observation_id=f"atm06-pixel-{label}",
        observation_kind="array_pixels",
        wavelength_medium=WavelengthMedium.VACUUM,
        coordinate_m=np.asarray(inst.pixel_centers_m, dtype=np.float64),
        coordinate_edges_m=np.asarray(inst.pixel_edges_m, dtype=np.float64),
        values=sampled,
        raw_counts=sampled,
        valid_mask=valid_mask,
        saturated_mask=saturated_mask,
        variance=variance,
        data_semantics="raw_counts",
        data_origin="synthetic_simulation",
        evidence_level="E3",
        instrument_config_sha256="sha256:" + obs_key,
        source_provenance={
            "origin": "paper01_atm06_pixel_simulation",
            "noise_model": "poisson_signal_plus_dark_plus_read2_counts",
        },
    )

    def predictor(physical: dict[str, float]) -> np.ndarray:
        allowed = {"electron_temperature_eV", "electron_density_m3"}
        if not set(physical).issubset(allowed):
            raise ValueError(f"unexpected predictor keys: {sorted(physical)}")
        assert_truth_isolated(physical)
        return forward_counts(
            physical["electron_temperature_eV"], physical["electron_density_m3"], inst,
        )

    forward_model = ForwardModelIdentity(
        model_id="atm06-pixel-coupled-cr-model",
        model_family="custom",
        population_model="atm01_23state_spectral_forward",
        transfer_mode="optically_thin",
        source_hashes={"nominal_dataset": atm01_model_identity(dataset)},
        review_status="simulation_assumption_only",
    )
    started = time.perf_counter()
    candidates: list[dict[str, Any]] = []
    solved: list[dict[str, Any]] = []
    total_evaluations = 0
    for start_index, (start_te, start_ne) in enumerate(PIXEL_STARTS):
        te_spec = ParameterSpec(
            name="electron_temperature_eV", unit="eV", role="free", value=float(start_te),
            lower=1.0, upper=4.5, transform="log", scale=1.0,
        )
        ne_spec = ParameterSpec(
            name="electron_density_m3", unit="m-3", role="free", value=float(start_ne),
            lower=1.0e15, upper=1.0e22, transform="log", scale=1.0,
        )
        problem = InferenceProblem(
            problem_id=f"atm06-pixel-{label}-start{start_index}",
            forward_model=forward_model,
            parameters=(te_spec, ne_spec),
            likelihood="gaussian_wls",
            optimizer="trf_wls_multistart",
            max_evaluations=PIXEL_MAX_EVALUATIONS_PER_START,
            relative_solution_tolerance=1.0e-3,
            evidence_level="E3",
        )
        bound = BoundInferenceProblem(
            problem=problem, observation=observation, forward_predictor=predictor,
        )
        result = solve_inference_problem(bound)
        est = result.estimated_physical
        objective = _pixel_objective(predictor, observation, est)
        total_evaluations += int(result.evaluations)
        est_te = None if est is None else est.get("electron_temperature_eV")
        est_ne = None if est is None else est.get("electron_density_m3")
        candidate = {
            "case_label": label,
            "start_index": start_index,
            "start_temperature_eV": float(start_te),
            "start_density_m3": float(start_ne),
            "fit_status": result.status,
            "reason_code": result.reason_code,
            "evaluations": int(result.evaluations),
            "objective_chi2_observation_only": objective,
            "estimated_temperature_eV": None if est_te is None else float(est_te),
            "estimated_density_m3": None if est_ne is None else float(est_ne),
        }
        candidates.append(candidate)
        solved.append({
            "start_index": start_index, "bound": bound, "result": result,
            "est_te": est_te, "est_ne": est_ne, "objective": objective,
            "te_initial": float(te_spec.value), "ne_initial": float(ne_spec.value),
        })
    converged = [
        item for item in solved
        if item["result"].status == "converged" and item["objective"] is not None
    ]
    if converged:
        selected = min(converged, key=lambda item: float(item["objective"]))
        budget_rule = "min_observation_chi2_among_converged_independent_per_start_100"
    else:
        finite = [item for item in solved if item["objective"] is not None]
        selected = (
            min(finite, key=lambda item: float(item["objective"])) if finite else solved[0]
        )
        budget_rule = "all_starts_nonconverged_best_observation_chi2_retained"
    elapsed = time.perf_counter() - started
    selected_result = selected["result"]
    est_te = selected["est_te"]
    est_ne = selected["est_ne"]
    evaluation_point = {
        "electron_temperature_eV": (
            selected["te_initial"] if est_te is None else float(est_te)
        ),
        "electron_density_m3": (
            selected["ne_initial"] if est_ne is None else float(est_ne)
        ),
    }
    ident = analyze_local_identifiability(
        selected["bound"], evaluation_physical=evaluation_point,
        relative_steps=1.0e-4, relative_threshold=1.0e-8,
    )
    reliability = assess_diagnostic_reliability(
        selected_result, is_locally_full_rank=ident.is_locally_full_rank,
    )
    te_err = None if est_te is None else (float(est_te) - truth_te) / truth_te
    ne_err = None if est_ne is None else (float(est_ne) - truth_ne) / truth_ne
    row = {
        "case_label": label,
        "band": MAIN_PHASE_BAND,
        "fwhm_nm": fwhm,
        "sampling_per_fwhm": ratio,
        "target_snr": target_snr,
        "exposure_s": exposure_s,
        "pixel_count": pixel_count,
        "saturated_pixel_count": int(np.count_nonzero(saturated_mask)),
        "truth_temperature_eV": truth_te,
        "truth_density_m3": truth_ne,
        "estimated_temperature_eV": None if est_te is None else float(est_te),
        "estimated_density_m3": None if est_ne is None else float(est_ne),
        "signed_relative_error_te": te_err,
        "signed_relative_error_ne": ne_err,
        "abs_relative_error_te": None if te_err is None else abs(te_err),
        "abs_relative_error_ne": None if ne_err is None else abs(ne_err),
        "fit_status": selected_result.status,
        "reason_code": selected_result.reason_code,
        "evaluations": int(selected_result.evaluations),
        "total_evaluations_across_starts": total_evaluations,
        "max_evaluations_per_start": PIXEL_MAX_EVALUATIONS_PER_START,
        "multistart_starts": len(PIXEL_STARTS),
        "selected_start_index": int(selected["start_index"]),
        "budget_rule": budget_rule,
        "objective_chi2_observation_only": selected["objective"],
        "identifiability_evaluation_point": evaluation_point,
        "evaluation_point_origin": (
            "estimated_solution"
            if selected_result.status == "converged" and est_te is not None
            else "initial_point_after_nonconvergence"
        ),
        "local_full_rank": bool(ident.is_locally_full_rank),
        "reliability_verdict": reliability.verdict,
        "reliability_accepted": bool(
            selected_result.status == "converged"
            and reliability.verdict == "reliable_under_model_assumptions"
            and ident.is_locally_full_rank
        ),
        "accurate_10pct_te_25pct_ne": bool(
            te_err is not None and ne_err is not None
            and abs(te_err) <= 0.10 and abs(ne_err) <= 0.25
        ),
        "elapsed_s": elapsed,
    }
    return {"row": row, "candidates": candidates}


def _build_perturbation_tasks() -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = [{"label": "baseline"}]
    for exposure in (0.1, 1.0, 10.0, 100.0):
        tasks.append({"label": f"exposure {exposure:g} s", "exposure_s": exposure})
    for dark in (0.2, 2.0, 20.0):
        tasks.append({"label": f"dark rate {dark:g} counts/s", "dark_rate_counts_s": dark})
    for read_noise in (0.0, 1.0, 10.0, 50.0):
        tasks.append({
            "label": f"read noise {read_noise:g} counts",
            "read_noise_std_counts": read_noise,
        })
    for full_well in (1.0e2, 3.0e2, 1.0e3, 1.0e6):
        tasks.append({
            "label": f"full well {full_well:.0e} counts",
            "full_well_counts": full_well,
        })
    for shift in (-0.1, 0.0, 0.1):
        tasks.append({
            "label": f"wavelength shift {shift:+.1f} nm",
            "wavelength_shift_nm": shift,
        })
    for tilt in (-0.2, 0.0, 0.2):
        tasks.append({"label": f"response tilt {tilt:+.1f}", "response_tilt": tilt})
    return tasks


def _build_pixel_tasks() -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = []
    for te in (1.5, 2.0, 2.5, 3.0):
        for ne in (3.0e16, 1.0e17, 3.0e17):
            tasks.append({
                "label": f"Te{te:g}_ne{ne:.0e}_SNR50",
                "band_nm": BANDS[MAIN_PHASE_BAND],
                "fwhm_nm": 0.5,
                "sampling_per_fwhm": 2.0,
                "target_snr": 50.0,
                "truth_te": te,
                "truth_ne": ne,
            })
    for fwhm, ratio, snr in (
        (0.15, 4.0, 10.0), (0.15, 1.0, 10.0), (0.5, 0.5, 10.0),
        (1.0, 2.0, 10.0), (2.0, 2.0, 10.0), (2.0, 0.5, 5.0),
        (0.15, 4.0, 50.0), (2.0, 1.0, 50.0),
    ):
        tasks.append({
            "label": f"fwhm{fwhm:g}_r{ratio:g}_snr{snr:g}_truth2",
            "band_nm": BANDS[MAIN_PHASE_BAND],
            "fwhm_nm": fwhm,
            "sampling_per_fwhm": ratio,
            "target_snr": snr,
            "truth_te": 2.0,
            "truth_ne": 1.0e17,
        })
    return tasks


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--workers", type=int, default=4)
    arguments = parser.parse_args()
    run_id = arguments.run_id or uuid4().hex[:12]
    if len(run_id) != 12 or any(ch not in "0123456789abcdef" for ch in run_id):
        raise ValueError("run_id must be 12 lowercase hexadecimal characters")
    output_dir = EVIDENCE_ROOT / "atm06-runs" / run_id
    if output_dir.exists():
        raise FileExistsError(f"ATM-06 run directory exists: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=False)
    started = time.perf_counter()

    grid_tasks = [
        (band_label, fwhm, ratio)
        for band_label in BANDS
        for fwhm in FWHM_LEVELS
        for ratio in SAMPLING_LEVELS
    ]
    with ProcessPoolExecutor(max_workers=max(1, arguments.workers)) as pool:
        grid_results = list(pool.map(_eval_grid_pair, grid_tasks))
    design_rows = [r["design_row"] for r in grid_results]
    snr_rows = [row for r in grid_results for row in r["snr_rows"]]
    info_rows = [r["summary_row"] for r in grid_results if r["summary_row"] is not None]
    write_csv_artifact(output_dir / "design_grid.csv", design_rows)
    write_csv_artifact(output_dir / "resolution_snr_fisher.csv", snr_rows)
    write_csv_artifact(output_dir / "resolution_sampling_phase_snr300.csv", info_rows)

    band_comparison_rows = [
        row for row in snr_rows
        if row["sampling_per_fwhm"] == 2.0 and row["target_snr"] == 50.0
    ]
    write_csv_artifact(output_dir / "band_information_at_snr50_r2.csv", band_comparison_rows)

    with ProcessPoolExecutor(max_workers=max(1, arguments.workers)) as pool:
        perturbation_rows = list(pool.map(_eval_perturbation, _build_perturbation_tasks()))
        pixel_results = list(pool.map(_run_pixel_inversion, _build_pixel_tasks()))
    pixel_rows = [item["row"] for item in pixel_results]
    pixel_candidate_rows = [
        candidate for item in pixel_results for candidate in item["candidates"]
    ]
    write_csv_artifact(output_dir / "perturbation_sensitivity.csv", perturbation_rows)
    write_csv_artifact(output_dir / "pixel_inversion_phase_map.csv", pixel_rows)
    write_csv_artifact(output_dir / "pixel_inversion_candidates.csv", pixel_candidate_rows)

    unsaturated_snr_rows = [
        r for r in snr_rows
        if r["saturated_pixel_count"] == 0 and r["achieved_unsaturated_peak_snr"] > 0.0
    ]
    snr_target_errors = [
        abs(float(r["achieved_unsaturated_peak_snr"]) - float(r["target_snr"]))
        for r in unsaturated_snr_rows
    ]
    elapsed = time.perf_counter() - started
    summary = {
        "milestone": "ATM-06",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "evidence_level": "E3",
        "fisher_model": (
            "Variance = signal_mean + dark_mean + read_noise_std^2; Jacobian in log(Te), "
            "log(ne); pixels with mean > full_well excluded and counted explicitly."
        ),
        "snr_definition": (
            "Peak signal rate s_peak scaled by exposure t solving s_peak^2 t^2 = "
            "T^2 ((s_peak + dark_rate) t + read_noise^2); verified per row by achieved SNR."
        ),
        "max_achieved_snr_error": max(snr_target_errors) if snr_target_errors else None,
        "snr_scan_unsaturated_row_count": len(unsaturated_snr_rows),
        "snr_scan_saturated_or_dark_limited_row_count": len(snr_rows) - len(unsaturated_snr_rows),
        "exposure_days_over_10pct_of_snr_rows": sum(
            r["exposure_days_for_target_snr"] > 0.1 for r in snr_rows
        ),
        "design_grid_rows": len(design_rows),
        "design_feasible_rows": sum(r["feasible_pixel_budget"] for r in design_rows),
        "computed_resolution_sampling_pairs": len(info_rows),
        "snr_scan_rows": len(snr_rows),
        "perturbation_rows": len(perturbation_rows),
        "perturbation_saturated_cases": [
            r["perturbation"] for r in perturbation_rows if r["saturated_pixel_count"] > 0
        ],
        "pixel_inversion_case_count": len(pixel_rows),
        "pixel_inversion_converged_count": sum(
            r["fit_status"] == "converged" for r in pixel_rows
        ),
        "pixel_inversion_reliable_accepted_count": sum(
            bool(r["reliability_accepted"]) for r in pixel_rows
        ),
        "pixel_inversion_accurate_count": sum(
            bool(r["accurate_10pct_te_25pct_ne"]) for r in pixel_rows
        ),
        "pixel_inversion_candidate_rows": len(pixel_candidate_rows),
        "pixel_inversion_max_evaluations_per_start": PIXEL_MAX_EVALUATIONS_PER_START,
        "pixel_inversion_multistart_starts": len(PIXEL_STARTS),
        "pixel_inversion_budget_rule": (
            "Each of 4 deterministic starts runs an independent 100-evaluation fit; "
            "selection uses observation chi-square only, never truth."
        ),
        "phase_map_coverage_note": (
            "Full 5x5 FWHM-sampling grid is computed for every band where the pixel budget "
            "allows it (all cells on 650-950 nm except FWHM=0.05 nm at ratio 8); Fisher and "
            "SNR maps are local Cramer-Rao bounds, while pixel_inversion_phase_map.csv holds "
            "actual unified-stack noisy inversions on 12 Te-ne grid points plus 8 selected "
            "resolution/sampling/SNR instruments, each with 4 independent 100-evaluation starts "
            "(candidates in pixel_inversion_candidates.csv)."
        ),
        "total_elapsed_s": elapsed,
    }
    write_json_artifact(output_dir / "summary.json", summary)
    write_json_artifact(output_dir / "config.snapshot.json", {
        "run_id": run_id,
        "milestone": "ATM-06",
        "fwhm_levels_nm": list(FWHM_LEVELS),
        "sampling_levels_per_fwhm": list(SAMPLING_LEVELS),
        "snr_levels": list(SNR_LEVELS),
        "bands": {key: list(value) for key, value in BANDS.items()},
        "main_phase_band": MAIN_PHASE_BAND,
        "max_pixel_budget": MAX_PIXELS,
        "read_noise_for_pixel_inversions": 2.0,
        "pixel_inversion_starts": [list(item) for item in PIXEL_STARTS],
        "pixel_inversion_max_evaluations_per_start": PIXEL_MAX_EVALUATIONS_PER_START,
        "evidence_level": "E3",
    })
    print(json.dumps({
        "milestone": "ATM-06",
        "run_id": run_id,
        "computed_pairs": len(info_rows),
        "snr_rows": len(snr_rows),
        "max_snr_error": summary["max_achieved_snr_error"],
        "saturated_perturbations": summary["perturbation_saturated_cases"],
        "pixel_cases": len(pixel_rows),
        "pixel_converged": summary["pixel_inversion_converged_count"],
        "pixel_accurate": summary["pixel_inversion_accurate_count"],
        "total_elapsed_s": elapsed,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

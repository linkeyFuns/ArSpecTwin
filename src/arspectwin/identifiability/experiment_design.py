"""Virtual experiment design comparing instrument setups on a shared plasma state (V06-07).

Reuses unified scene synthesis/observation (V0.5-B/V06-01), unified inference contracts
(V06-02), peak/line blending diagnostics (V06-03), and local Fisher identifiability
(V06-05). Synchronizes the reference plasma state with declared ``ParameterSpec`` values,
handles per-setpoint SR430 dark subtraction, masks invalid/saturated pixels prior to peak
detection, and records all-saturated candidates without crashing the comparison study.

All rankings carry an explicit synthetic-only caveat and must NOT be presented as real
instrument operating recommendations without calibrated hardware validation.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Literal

import numpy as np

from arspectwin.identifiability.scene_identifiability import (
    LocalIdentifiabilityReport,
    analyze_local_identifiability,
)
from arspectwin.infer.line_identification import (
    CatalogLineEntry,
    detect_spectral_peaks,
    identify_spectral_peaks,
)
from arspectwin.infer.scene_recovery import (
    generate_synthetic_observation,
    make_m2_cr_predictor,
    make_vacuum_ar_i_predictor,
)
from arspectwin.infer.unified_problem import (
    BoundInferenceProblem,
    InferenceProblem,
    LikelihoodKind,
    OptimizerKind,
    ParameterSpec,
)
from arspectwin.simulate.broadband_forward import (
    BroadbandForwardParameters,
    VacuumPlasmaSourceInput,
)
from arspectwin.simulate.m2_forward import M2SourceInput
from arspectwin.simulate.scene import SceneSource
from arspectwin.simulate.scene_observation import (
    ArraySceneAcquisition,
    SceneAcquisition,
)

SYNTHETIC_DESIGN_CAVEAT = (
    "Virtual experiment design evaluates a synthetic plasma and uncalibrated synthetic "
    "instrument templates only; it is NOT a real instrument operating recommendation."
)


@dataclass(frozen=True, kw_only=True)
class VirtualExperimentCandidate:
    """One candidate instrument configuration to evaluate on a shared plasma state."""

    candidate_id: str
    description: str
    acquisition: SceneAcquisition
    likelihood: LikelihoodKind = "gaussian_wls"
    optimizer: OptimizerKind = "trf_wls_multistart"


@dataclass(frozen=True)
class VirtualExperimentEvaluation:
    """Quantitative information, SNR, saturation, and blending metrics for one candidate."""

    candidate_id: str
    description: str
    observation_kind: Literal["array_pixels", "sr430_scan_bins"]
    wavelength_band_nm: tuple[float, float]
    nominal_resolution_nm: float
    total_channels: int
    valid_channels: int
    saturated_channels: int
    peak_signal_counts: float
    dark_counts_per_channel_mean: float
    peak_snr: float
    blended_peak_count: int | None
    effective_rank: int
    free_parameter_count: int
    is_locally_full_rank: bool
    condition_number: float
    fisher_logdet: float
    parameter_relative_std: dict[str, float] | None
    worst_parameter_relative_std: float
    identifiability: LocalIdentifiabilityReport | None
    status_note: str = "ok"
    synthetic_design_only: Literal[True] = True
    design_caveat: str = SYNTHETIC_DESIGN_CAVEAT


@dataclass(frozen=True)
class VirtualExperimentDesignReport:
    """Side-by-side comparison of candidate instrument setups on the same plasma state."""

    study_id: str
    target_parameters: tuple[str, ...]
    evaluations: tuple[VirtualExperimentEvaluation, ...]
    ranked_candidate_ids: tuple[str, ...]
    synthetic_design_only: Literal[True] = True
    design_caveat: str = SYNTHETIC_DESIGN_CAVEAT


def _synchronize_source_with_parameters(
    source_input: VacuumPlasmaSourceInput | M2SourceInput,
    parameters: tuple[ParameterSpec, ...],
) -> VacuumPlasmaSourceInput | M2SourceInput:
    """Ensure source_input matches ParameterSpec values so noise & Jacobian share one state."""
    values = {p.name: float(p.value) for p in parameters}
    if isinstance(source_input, VacuumPlasmaSourceInput):
        data = source_input.parameters.model_dump()
        for key, val in values.items():
            if key not in data:
                raise ValueError(f"unknown vacuum Ar I parameter in design: {key!r}")
            data[key] = val
        return replace(source_input, parameters=BroadbandForwardParameters.model_validate(data))

    allowed_m2 = {
        "electron_temperature_eV",
        "electron_density_m3",
        "neutral_argon_density_m3",
        "line_of_sight_m",
        "beta_1s4",
        "beta_1s2",
        "intrinsic_gaussian_sigma_pm",
        "intrinsic_lorentz_hwhm_pm",
    }
    unknown = set(values) - allowed_m2
    if unknown:
        raise ValueError(f"unknown M2 CR parameter(s) in design: {sorted(unknown)}")
    return replace(
        source_input,
        electron_temperature_eV=values.get(
            "electron_temperature_eV", source_input.electron_temperature_eV
        ),
        electron_density_m3=values.get("electron_density_m3", source_input.electron_density_m3),
        neutral_argon_density_m3=values.get(
            "neutral_argon_density_m3", source_input.neutral_argon_density_m3
        ),
        line_of_sight_m=values.get("line_of_sight_m", source_input.line_of_sight_m),
        beta_1s4=values.get("beta_1s4", source_input.beta_1s4),
        beta_1s2=values.get("beta_1s2", source_input.beta_1s2),
        intrinsic_gaussian_sigma_pm=values.get(
            "intrinsic_gaussian_sigma_pm", source_input.intrinsic_gaussian_sigma_pm
        ),
        intrinsic_lorentz_hwhm_pm=values.get(
            "intrinsic_lorentz_hwhm_pm", source_input.intrinsic_lorentz_hwhm_pm
        ),
    )


def _nominal_resolution_and_dark_array(
    acquisition: SceneAcquisition,
    channel_count: int,
    live_time_s: np.ndarray | None,
) -> tuple[float, np.ndarray]:
    if isinstance(acquisition, ArraySceneAcquisition):
        inst = acquisition.instrument
        fwhm = float(np.mean(inst.ilsf_fwhm_nm))
        dark = np.full(channel_count, float(inst.dark_rate_counts_s * inst.exposure_s))
        return fwhm, dark
    assert acquisition.calibration is not None
    passband_nm = float(acquisition.calibration.monochromator_passband_m * 1e9)
    if live_time_s is not None:
        dark = acquisition.calibration.dark_rate_counts_s * np.asarray(
            live_time_s, dtype=np.float64
        )
    else:
        win = np.asarray(acquisition.acquired_windows, dtype=np.float64)
        live = acquisition.time_bins.bin_width_s * acquisition.time_bins.bin_count * win
        dark = acquisition.calibration.dark_rate_counts_s * live
    return passband_nm, np.asarray(dark, dtype=np.float64)


def compare_virtual_experiment_designs(
    *,
    study_id: str,
    source_input: VacuumPlasmaSourceInput | M2SourceInput,
    parameters: tuple[ParameterSpec, ...],
    candidates: tuple[VirtualExperimentCandidate, ...],
    catalog: tuple[CatalogLineEntry, ...] | None = None,
    extra_sources: tuple[SceneSource, ...] = (),
    relative_steps: float = 1e-4,
    relative_threshold: float = 1e-8,
) -> VirtualExperimentDesignReport:
    """Evaluate multiple candidate instrument setups on the exact same synthetic plasma state."""
    if not study_id.strip():
        raise ValueError("study_id is required")
    if not candidates:
        raise ValueError("at least one VirtualExperimentCandidate is required")
    ids = [c.candidate_id for c in candidates]
    if len(ids) != len(set(ids)):
        raise ValueError("candidate_id values must be unique")

    synced_source = _synchronize_source_with_parameters(source_input, parameters)
    free_names = tuple(p.name for p in parameters if p.role == "free")
    evals: list[VirtualExperimentEvaluation] = []

    for idx, cand in enumerate(candidates):
        try:
            obs = generate_synthetic_observation(
                synced_source,
                cand.acquisition,
                observation_id=f"{study_id}-{cand.candidate_id}",
                use_sampled=False,
                extra_sources=extra_sources,
                run_id=f"67{idx:010x}",
            )
        except ValueError as error:
            if "at least one valid channel" in str(error) and isinstance(
                cand.acquisition, ArraySceneAcquisition
            ):
                inst = cand.acquisition.instrument
                res_nm, dark_arr = _nominal_resolution_and_dark_array(
                    cand.acquisition, inst.pixel_count, None
                )
                evals.append(
                    VirtualExperimentEvaluation(
                        candidate_id=cand.candidate_id,
                        description=cand.description,
                        observation_kind="array_pixels",
                        wavelength_band_nm=(inst.wavelength_min_nm, inst.wavelength_max_nm),
                        nominal_resolution_nm=res_nm,
                        total_channels=inst.pixel_count,
                        valid_channels=0,
                        saturated_channels=inst.pixel_count,
                        peak_signal_counts=0.0,
                        dark_counts_per_channel_mean=float(np.mean(dark_arr)),
                        peak_snr=0.0,
                        blended_peak_count=None,
                        effective_rank=0,
                        free_parameter_count=len(free_names),
                        is_locally_full_rank=False,
                        condition_number=float("inf"),
                        fisher_logdet=float("-inf"),
                        parameter_relative_std=None,
                        worst_parameter_relative_std=float("inf"),
                        identifiability=None,
                        status_note="all_channels_saturated_or_invalid",
                    )
                )
                continue
            raise

        if isinstance(synced_source, VacuumPlasmaSourceInput):
            identity, predictor = make_vacuum_ar_i_predictor(
                synced_source, cand.acquisition, run_id=f"67a{idx:09x}"
            )
        else:
            identity, predictor = make_m2_cr_predictor(
                synced_source,
                cand.acquisition,
                extra_sources=extra_sources,
                run_id=f"67b{idx:09x}",
            )
        problem = InferenceProblem(
            problem_id=f"{study_id}:{cand.candidate_id}",
            forward_model=identity,
            parameters=parameters,
            likelihood=cand.likelihood,
            optimizer=cand.optimizer,
            evidence_level="E3",
        )
        bound = BoundInferenceProblem(problem, obs, predictor)
        ident = analyze_local_identifiability(
            bound,
            relative_steps=relative_steps,
            relative_threshold=relative_threshold,
        )

        res_nm, dark_arr = _nominal_resolution_and_dark_array(
            cand.acquisition, int(obs.coordinate_m.size), obs.live_time_s
        )
        valid_mask = obs.valid_mask
        valid_vals = obs.values[valid_mask]
        valid_dark = dark_arr[valid_mask]
        net_signal = np.maximum(valid_vals - valid_dark, 0.0)
        peak_sig = float(np.max(net_signal)) if net_signal.size else 0.0
        if obs.variance is not None:
            valid_sigma = np.sqrt(obs.variance[valid_mask])
            peak_idx = int(np.argmax(net_signal))
            peak_snr = float(net_signal[peak_idx] / max(float(valid_sigma[peak_idx]), 1e-12))
        else:
            peak_idx = int(np.argmax(net_signal))
            peak_snr = float(
                peak_sig / math.sqrt(max(peak_sig + float(valid_dark[peak_idx]), 1.0))
            )

        sat_count = (
            int(np.count_nonzero(obs.saturated_mask)) if obs.saturated_mask is not None else 0
        )
        wl_nm = obs.coordinate_m * 1e9
        band = (float(np.min(wl_nm)), float(np.max(wl_nm)))

        blended_count: int | None = None
        if catalog is not None and int(np.count_nonzero(valid_mask)) >= 5:
            # Run peak detection on dark-subtracted valid channels only (never saturated/bad).
            prom = max(0.05 * peak_sig, 1.0)
            peaks = detect_spectral_peaks(
                wl_nm[valid_mask],
                net_signal,
                wavelength_medium=obs.wavelength_medium,
                min_prominence=prom,
                baseline=0.0,
            )
            identified = identify_spectral_peaks(
                peaks,
                catalog,
                match_tolerance_nm=max(0.5 * res_nm, 0.02),
                instrument_fwhm_nm=res_nm,
            )
            blended_count = sum(1 for item in identified if item.blended)

        if ident.is_data_locally_full_rank and ident.data_local_std_physical_delta is not None:
            svals = ident.data_fisher.singular_values
            logdet = float(2.0 * np.sum(np.log(svals)))
            rel_std_map = {
                name: float(
                    ident.data_local_std_physical_delta[name]
                    / max(abs(ident.evaluation_point_physical[name]), 1e-30)
                )
                for name in free_names
            }
            rel_std: dict[str, float] | None = rel_std_map
            worst_rel = max(rel_std_map.values())
        else:
            logdet = float("-inf")
            rel_std = None
            worst_rel = float("inf")

        evals.append(
            VirtualExperimentEvaluation(
                candidate_id=cand.candidate_id,
                description=cand.description,
                observation_kind=obs.observation_kind,
                wavelength_band_nm=band,
                nominal_resolution_nm=res_nm,
                total_channels=int(obs.coordinate_m.size),
                valid_channels=int(np.count_nonzero(valid_mask)),
                saturated_channels=sat_count,
                peak_signal_counts=peak_sig,
                dark_counts_per_channel_mean=float(np.mean(dark_arr)),
                peak_snr=peak_snr,
                blended_peak_count=blended_count,
                effective_rank=ident.data_effective_rank,
                free_parameter_count=len(free_names),
                is_locally_full_rank=ident.is_data_locally_full_rank,
                condition_number=(
                    float(ident.data_fisher.condition_number)
                    if ident.is_data_locally_full_rank
                    else float("inf")
                ),
                fisher_logdet=logdet,
                parameter_relative_std=rel_std,
                worst_parameter_relative_std=worst_rel,
                identifiability=ident,
            )
        )

    # Rank: prefer locally full rank (data-only), zero saturation, then highest Fisher logdet.
    ranked = sorted(
        evals,
        key=lambda e: (
            not e.is_locally_full_rank,
            e.saturated_channels > 0,
            -e.fisher_logdet if math.isfinite(e.fisher_logdet) else float("inf"),
            e.worst_parameter_relative_std,
        ),
    )
    return VirtualExperimentDesignReport(
        study_id=study_id,
        target_parameters=free_names,
        evaluations=tuple(evals),
        ranked_candidate_ids=tuple(e.candidate_id for e in ranked),
    )

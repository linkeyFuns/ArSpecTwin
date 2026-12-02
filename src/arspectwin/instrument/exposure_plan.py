"""Linear pre-ADC count constraints, not a parameter-precision or chance optimizer."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike
from pydantic import Field, model_validator

from arspectwin.instrument.general import GeneralSpectrometerModel
from arspectwin.schemas import StrictModel

PlanStatus = Literal[
    "ready",
    "infeasible_interval",
    "no_supported_candidate",
    "no_signal",
    "read_noise_margin_exceeds_headroom",
]


class ExposurePlanningPolicy(StrictModel):
    """Explicit software policy; candidate values do not assert hardware availability."""

    minimum_peak_net_expected_counts: float = Field(gt=0, allow_inf_nan=False)
    maximum_full_well_fraction: float = Field(gt=0, lt=1, allow_inf_nan=False)
    noise_margin_standard_deviations: float = Field(ge=0, allow_inf_nan=False)
    minimum_exposure_s: float = Field(gt=0, allow_inf_nan=False)
    maximum_exposure_s: float = Field(gt=0, allow_inf_nan=False)
    candidate_exposures_s: tuple[float, ...] = Field(min_length=1, max_length=128)

    @model_validator(mode="after")
    def ordered_times(self) -> ExposurePlanningPolicy:
        times = np.asarray(self.candidate_exposures_s)
        if not np.isfinite(times).all() or np.any(times <= 0) or np.any(np.diff(times) <= 0):
            raise ValueError("candidate_exposures_s must be finite, positive and increasing")
        if self.minimum_exposure_s > self.maximum_exposure_s:
            raise ValueError("minimum_exposure_s exceeds maximum_exposure_s")
        return self


@dataclass(frozen=True)
class ExposureCandidate:
    exposure_s: float
    eligible: bool
    reason_codes: tuple[str, ...]
    target_peak_net_expected_counts: float | None
    detector_peak_expected_counts: float | None
    detector_peak_margin_counts: float | None


@dataclass(frozen=True)
class ExposurePlan:
    status: PlanStatus
    reason_codes: tuple[str, ...]
    minimum_exposure_s: float | None
    maximum_exposure_s: float
    selected_exposure_s: float | None
    eligible_exposures_s: tuple[float, ...]
    signal_peak_pixel_index: int
    protection_peak_pixel_index: int
    signal_peak_rate_counts_s: float
    detector_peak_rate_counts_s: float
    headroom_limit_counts: float
    maximum_mean_for_headroom_counts: float
    fixed_noise_variance_counts_squared: float
    signal_target_pixel_count: int
    protected_pixel_count: int
    candidates: tuple[ExposureCandidate, ...]


def _exceeds(value: float, limit: float) -> bool:
    """Roundoff-only tolerance, not a physical relaxation of the policy."""
    return bool(value - limit > 32 * np.finfo(np.float64).eps * max(1.0, abs(value), abs(limit)))


def plan_exposure_from_expected_counts(
    expected_linear_counts: ArrayLike,
    *,
    reference_exposure_s: float,
    model: GeneralSpectrometerModel,
    signal_target_mask: ArrayLike,
    policy: ExposurePlanningPolicy,
) -> ExposurePlan:
    """Return the longest eligible supplied duration, preserving every rejected candidate.

    The caller must supply stationary, unrounded pre-ADC expectations including dark.
    All detector pixels are protected, including pixels outside the signal mask and bad
    pixels. The target is the strongest net signal pixel in the explicit good-pixel mask;
    it is not a weak-line SNR or inference-accuracy target. The optional sigma multiplier
    is engineering headroom under the existing count variance approximation, not an
    exact saturation-probability or confidence guarantee. Zero multiplier is an ablation.
    """
    mean = np.asarray(expected_linear_counts, dtype=np.float64)
    mask = np.asarray(signal_target_mask)
    size = model.pixel_edges_m.size - 1
    if (
        not np.isfinite(reference_exposure_s)
        or reference_exposure_s <= 0
        or model.nonlinearity_curvature != 0
    ):
        raise ValueError("positive finite reference exposure and zero nonlinearity required")
    if mean.shape != (size,) or not np.isfinite(mean).all() or np.any(mean < 0):
        raise ValueError("finite nonnegative aligned pre-ADC expectations required")
    if mask.shape != (size,) or mask.dtype != np.bool_ or not np.any(mask):
        raise ValueError("nonempty aligned boolean signal_target_mask required")
    if model.bad_pixel_indices and np.any(mask[np.asarray(model.bad_pixel_indices)]):
        raise ValueError("signal_target_mask must explicitly exclude bad pixels")
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        dark = model.dark_rate_counts_s * reference_exposure_s
        net = mean - dark
        rates = mean / reference_exposure_s
        read_variance = model.read_noise_std_counts**2
        quantization_step = model.full_well_counts / (2**model.adc_bits - 1)
        fixed_variance = read_variance + quantization_step**2 / 12
    if not np.isfinite(dark) or not np.isfinite(rates).all() or not np.isfinite(fixed_variance):
        raise ValueError("exposure rates or detector noise variance overflow")
    roundoff = 32 * np.finfo(float).eps * max(1.0, float(np.max(mean)), dark)
    if np.any(net < -roundoff):
        raise ValueError("pre-ADC expected counts fall below configured dark expectation")
    signal_rates = np.maximum(net, 0) / reference_exposure_s
    if not np.isfinite(signal_rates).all():
        raise ValueError("net signal rate overflow")
    target_indices = np.flatnonzero(mask)
    signal_peak = int(target_indices[np.argmax(signal_rates[mask])])
    protection_peak = int(np.argmax(rates))
    signal_rate, peak_rate = float(signal_rates[signal_peak]), float(rates[protection_peak])
    limit = policy.maximum_full_well_fraction * model.full_well_counts
    z = policy.noise_margin_standard_deviations
    # Solve mu + z*sqrt(mu+R) <= limit. Stable root avoids subtracting two large terms.
    with np.errstate(over="ignore", invalid="ignore"):
        root_denominator = np.hypot(z, 2 * np.sqrt(limit + fixed_variance)) + z
        root = 2 * (limit + fixed_variance) / root_denominator
        maximum_mean = max(0.0, float(limit - z * root))
        baseline_margin = z * np.sqrt(fixed_variance)
    if not np.isfinite([root_denominator, maximum_mean, baseline_margin]).all():
        raise ValueError("headroom policy arithmetic overflow")
    minimum = (
        max(policy.minimum_exposure_s, policy.minimum_peak_net_expected_counts / signal_rate)
        if signal_rate > 0
        else None
    )
    maximum = (
        min(policy.maximum_exposure_s, maximum_mean / peak_rate)
        if peak_rate
        else (policy.maximum_exposure_s)
    )
    if minimum is not None and not np.isfinite(minimum):
        raise ValueError("minimum exposure overflow")
    candidates = []
    for exposure_s in policy.candidate_exposures_s:
        reasons = []
        if _exceeds(policy.minimum_exposure_s, exposure_s):
            reasons.append("below_minimum_exposure")
        if _exceeds(exposure_s, policy.maximum_exposure_s):
            reasons.append("above_maximum_exposure")
        with np.errstate(over="ignore", invalid="ignore"):
            signal = float(np.float64(signal_rate) * exposure_s)
            peak = float(np.float64(peak_rate) * exposure_s)
            margin = float(peak + z * np.sqrt(peak + fixed_variance))
        if not np.isfinite([signal, peak, margin]).all():
            candidates.append(
                ExposureCandidate(
                    exposure_s,
                    False,
                    (*reasons, "nonfinite_prediction"),
                    None,
                    None,
                    None,
                )
            )
            continue
        if _exceeds(policy.minimum_peak_net_expected_counts, signal):
            reasons.append("signal_target_not_met")
        if _exceeds(margin, limit):
            reasons.append("headroom_exceeded")
        if peak >= model.full_well_counts:
            reasons.append("expected_full_well_exceeded")
        candidates.append(
            ExposureCandidate(
                exposure_s,
                not reasons,
                tuple(reasons),
                signal,
                peak,
                margin,
            )
        )
    eligible = tuple(c.exposure_s for c in candidates if c.eligible)
    status: PlanStatus
    if signal_rate == 0:
        status = "no_signal"
    elif _exceeds(float(baseline_margin), limit):
        status = "read_noise_margin_exceeds_headroom"
    elif minimum is not None and _exceeds(minimum, maximum):
        status = "infeasible_interval"
    elif not eligible:
        status = "no_supported_candidate"
    else:
        status = "ready"
    return ExposurePlan(
        status,
        () if status == "ready" else (status,),
        minimum,
        maximum,
        max(eligible) if status == "ready" else None,
        eligible,
        signal_peak,
        protection_peak,
        signal_rate,
        peak_rate,
        limit,
        maximum_mean,
        float(fixed_variance),
        int(np.count_nonzero(mask)),
        size,
        tuple(candidates),
    )

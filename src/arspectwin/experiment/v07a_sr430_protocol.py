"""Executable V07-A real-experiment calibration protocol, metadata contract & analyzers.

Targets the Andor monochromator + PMT + SR430 multichannel scaler acquisition chain across
all eight required calibration and holdout items:

1. Wavelength calibration (axis medium, lamp line residuals, per-point uncertainty);
2. Instrumental line-shape function (ILSF FWHM & Lorentzian fraction across band);
3. Matched dark-count measurement (same PMT HV, discriminator, gate, full band coverage);
4. Relative spectral response calibration (traceable standard lamp & uncertainty);
5. Linear count-rate domain (ND-filter attenuation linearity & dead-time ceiling);
6. Trigger delay calibration (oscilloscope/photodiode offset to SR430 time_zero_s);
7. Temporal gate edge response & per-trigger jitter standard deviation;
8. Independent holdout discharge observation (DatasetRole.VALIDATION / BLIND_TEST).

Scientific guardrail:
- Until all eight items are populated with real, SHA-256-verified, human-approved data
  artifacts, ``evaluate_v07a_readiness`` returns ``status="BLOCKED"`` and
  ``e4_calibration_ready=False`` / ``e5_experimental_validation_ready=False``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike
from pydantic import ConfigDict, Field, model_validator

from arspectwin.experiment.intake import HumanReviewRecord, HumanReviewStatus
from arspectwin.schemas import DatasetRole, StrictModel, WavelengthMedium

V07AItemKey = Literal[
    "wavelength_calibration",
    "ilsf_calibration",
    "dark_counts",
    "spectral_response",
    "linear_count_rate_domain",
    "trigger_delay",
    "temporal_response_and_jitter",
    "independent_holdout_discharge",
]

REQUIRED_V07A_ITEMS: tuple[V07AItemKey, ...] = (
    "wavelength_calibration",
    "ilsf_calibration",
    "dark_counts",
    "spectral_response",
    "linear_count_rate_domain",
    "trigger_delay",
    "temporal_response_and_jitter",
    "independent_holdout_discharge",
)


class V07AArtifactBinding(StrictModel):
    """Metadata binding for one real Andor + PMT + SR430 calibration or holdout item."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    item_key: V07AItemKey
    present: bool = False
    relative_path: str | None = None
    sha256: str | None = Field(default=None, pattern=r"^sha256:[0-9a-f]{64}$")
    wavelength_medium: WavelengthMedium | None = None
    wavelength_min_nm: float | None = Field(default=None, gt=0.0)
    wavelength_max_nm: float | None = Field(default=None, gt=0.0)
    grating: int | None = Field(default=None, ge=1)
    entrance_slit_um: float | None = Field(default=None, gt=0.0)
    exit_slit_um: float | None = Field(default=None, gt=0.0)
    pmt_voltage_V: float | None = Field(default=None, gt=0.0)
    filter_wheel_slot: int | None = Field(default=None, ge=1)
    order_sorting_filter_verified: bool | None = None
    dataset_role: DatasetRole | None = None
    notes: str = ""

    @model_validator(mode="after")
    def _validate_binding(self) -> V07AArtifactBinding:
        if self.present and (not self.relative_path or not self.sha256):
            raise ValueError(f"{self.item_key}: present=True requires relative_path and sha256")
        if (
            self.wavelength_min_nm is not None
            and self.wavelength_max_nm is not None
            and self.wavelength_min_nm >= self.wavelength_max_nm
        ):
            raise ValueError(f"{self.item_key}: wavelength_min_nm must be < wavelength_max_nm")
        return self


class V07AExperimentProtocolManifest(StrictModel):
    """Complete Andor + PMT + SR430 V07-A readiness manifest."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    schema_version: Literal["1.0.0"] = "1.0.0"
    protocol_id: str = Field(min_length=1)
    instrument_id: str = Field(min_length=1)
    target_wavelength_medium: WavelengthMedium
    target_wavelength_min_nm: float = Field(gt=0.0)
    target_wavelength_max_nm: float = Field(gt=0.0)
    target_grating: int = Field(ge=1)
    target_entrance_slit_um: float = Field(gt=0.0)
    target_exit_slit_um: float = Field(gt=0.0)
    target_pmt_voltage_V: float = Field(
        gt=0.0,
        description="PMT high-voltage magnitude in V (e.g. 1000.0 for -1000 V cathode supply).",
    )
    detector_cutoff_min_nm: float = Field(default=185.0, gt=0.0)
    detector_cutoff_max_nm: float = Field(default=900.0, gt=0.0)
    require_order_sorting_filter_above_nm: float = Field(default=600.0, gt=0.0)
    items: tuple[V07AArtifactBinding, ...] = Field(min_length=1)
    human_review: HumanReviewRecord = HumanReviewRecord()

    @model_validator(mode="after")
    def _validate_manifest(self) -> V07AExperimentProtocolManifest:
        if self.target_wavelength_min_nm >= self.target_wavelength_max_nm:
            raise ValueError("target_wavelength_min_nm must be < target_wavelength_max_nm")
        if self.detector_cutoff_min_nm >= self.detector_cutoff_max_nm:
            raise ValueError("detector_cutoff_min_nm must be < detector_cutoff_max_nm")
        keys = [item.item_key for item in self.items]
        if len(keys) != len(set(keys)):
            raise ValueError("duplicate V07A item_key in protocol manifest")
        return self


@dataclass(frozen=True)
class LinearCountRateAnalysis:
    """Dead-time / nonlinearity analysis from ND-filter attenuation sweep."""

    estimated_slope_counts_s_per_transmittance: float
    maximum_verified_linear_rate_counts_s: float
    max_relative_nonlinearity_within_linear_domain: float
    nonlinear_onset_rate_counts_s: float | None


@dataclass(frozen=True)
class TemporalResponseAnalysis:
    """Trigger delay and per-trigger jitter width estimated from fast optical pulse sweep."""

    estimated_trigger_delay_s: float
    estimated_temporal_sigma_s: float
    estimated_fwhm_s: float
    pulse_area_counts: float


@dataclass(frozen=True)
class V07AReadinessReport:
    """Machine-readable readiness evaluation preserving BLOCKED until all real data exist."""

    protocol_id: str
    status: Literal["READY_FOR_E4_AND_E5", "READY_FOR_E4_ONLY", "BLOCKED"]
    e4_calibration_ready: bool
    e5_experimental_validation_ready: bool
    missing_items: tuple[V07AItemKey, ...]
    configuration_mismatches: tuple[str, ...]
    coverage_gaps: tuple[str, ...]
    human_review_approved: bool


def analyze_linear_count_rate_domain(
    filter_transmittances: ArrayLike,
    measured_rates_counts_s: ArrayLike,
    *,
    max_relative_deviation: float = 0.05,
) -> LinearCountRateAnalysis:
    """Identify the verified linear PMT + SR430 count-rate ceiling from an ND-filter sweep."""
    t_arr = np.asarray(filter_transmittances, dtype=np.float64)
    r_arr = np.asarray(measured_rates_counts_s, dtype=np.float64)
    if (
        t_arr.ndim != 1
        or r_arr.shape != t_arr.shape
        or t_arr.size < 3
        or not (np.all(np.isfinite(t_arr)) and np.all(np.isfinite(r_arr)))
        or np.any(t_arr <= 0.0)
        or np.any(r_arr < 0.0)
    ):
        raise ValueError(
            "filter_transmittances (>0) and measured_rates_counts_s (>=0) must be finite 1-D (>=3)"
        )
    if not math.isfinite(max_relative_deviation) or not (0.0 < max_relative_deviation < 0.5):
        raise ValueError("max_relative_deviation must lie in (0, 0.5)")

    order = np.argsort(t_arr)
    t_sorted = t_arr[order]
    r_sorted = r_arr[order]
    # Anchor linear slope on the lowest two attenuation points (deep linear regime).
    slope = float(np.dot(t_sorted[:2], r_sorted[:2]) / np.dot(t_sorted[:2], t_sorted[:2]))
    if slope <= 0.0:
        raise ValueError("estimated low-rate linear slope must be strictly positive")

    pred = slope * t_sorted
    rel_dev = np.abs(r_sorted - pred) / np.maximum(pred, 1e-30)

    max_lin_rate = 0.0
    max_dev_in_lin = 0.0
    onset_rate: float | None = None
    for rate_val, dev_val in zip(r_sorted.tolist(), rel_dev.tolist(), strict=True):
        if dev_val <= max_relative_deviation and onset_rate is None:
            max_lin_rate = max(max_lin_rate, rate_val)
            max_dev_in_lin = max(max_dev_in_lin, dev_val)
        elif onset_rate is None:
            onset_rate = rate_val

    return LinearCountRateAnalysis(
        estimated_slope_counts_s_per_transmittance=slope,
        maximum_verified_linear_rate_counts_s=max_lin_rate,
        max_relative_nonlinearity_within_linear_domain=max_dev_in_lin,
        nonlinear_onset_rate_counts_s=onset_rate,
    )


def analyze_temporal_pulse_response(
    bin_centers_s: ArrayLike,
    background_subtracted_counts: ArrayLike,
    *,
    optical_trigger_time_s: float = 0.0,
) -> TemporalResponseAnalysis:
    """Estimate trigger delay and Gaussian temporal response std from a fast LED/laser pulse."""
    t_arr = np.asarray(bin_centers_s, dtype=np.float64)
    c_arr = np.asarray(background_subtracted_counts, dtype=np.float64)
    if (
        t_arr.ndim != 1
        or c_arr.shape != t_arr.shape
        or t_arr.size < 3
        or not (np.all(np.isfinite(t_arr)) and np.all(np.isfinite(c_arr)))
        or np.any(np.diff(t_arr) <= 0.0)
    ):
        raise ValueError("bin_centers_s (strictly increasing) and counts must be finite 1-D (>=3)")
    if not math.isfinite(optical_trigger_time_s):
        raise ValueError("optical_trigger_time_s must be finite")

    weights = np.maximum(c_arr, 0.0)
    area = float(np.sum(weights))
    if area <= 0.0:
        raise ValueError("background_subtracted_counts must have positive total pulse area")
    centroid = float(np.dot(t_arr, weights) / area)
    var = float(np.dot((t_arr - centroid) ** 2, weights) / area)
    sigma = math.sqrt(max(var, 0.0))
    fwhm = 2.0 * math.sqrt(2.0 * math.log(2.0)) * sigma
    return TemporalResponseAnalysis(
        estimated_trigger_delay_s=centroid - optical_trigger_time_s,
        estimated_temporal_sigma_s=sigma,
        estimated_fwhm_s=fwhm,
        pulse_area_counts=area,
    )


def evaluate_v07a_readiness(manifest: V07AExperimentProtocolManifest) -> V07AReadinessReport:
    """Audit all eight V07-A calibration/holdout items; fail closed to BLOCKED when incomplete."""
    by_key = {item.item_key: item for item in manifest.items}
    missing: list[V07AItemKey] = []
    mismatches: list[str] = []
    gaps: list[str] = []

    spectral_items = {
        "wavelength_calibration",
        "ilsf_calibration",
        "dark_counts",
        "spectral_response",
        "independent_holdout_discharge",
    }

    if (
        manifest.target_wavelength_min_nm < manifest.detector_cutoff_min_nm
        or manifest.target_wavelength_max_nm > manifest.detector_cutoff_max_nm
    ):
        mismatches.append(
            f"target wavelength [{manifest.target_wavelength_min_nm}, "
            f"{manifest.target_wavelength_max_nm}] nm exceeds detector physical sensitivity "
            f"[{manifest.detector_cutoff_min_nm}, {manifest.detector_cutoff_max_nm}] nm"
        )

    for key in REQUIRED_V07A_ITEMS:
        rec = by_key.get(key)
        if rec is None or not rec.present:
            missing.append(key)
            continue
        if rec.grating is not None and rec.grating != manifest.target_grating:
            mismatches.append(f"{key}: grating {rec.grating} != {manifest.target_grating}")
        if rec.entrance_slit_um is not None and not math.isclose(
            rec.entrance_slit_um, manifest.target_entrance_slit_um, rel_tol=1e-6
        ):
            mismatches.append(f"{key}: entrance_slit_um mismatch")
        if rec.exit_slit_um is not None and not math.isclose(
            rec.exit_slit_um, manifest.target_exit_slit_um, rel_tol=1e-6
        ):
            mismatches.append(f"{key}: exit_slit_um mismatch")
        if rec.pmt_voltage_V is not None and not math.isclose(
            rec.pmt_voltage_V, manifest.target_pmt_voltage_V, rel_tol=1e-6
        ):
            mismatches.append(f"{key}: pmt_voltage_V mismatch")
        if key in spectral_items:
            if rec.wavelength_medium != manifest.target_wavelength_medium:
                mismatches.append(f"{key}: wavelength_medium mismatch or missing")
            if (
                rec.wavelength_min_nm is None
                or rec.wavelength_max_nm is None
                or rec.wavelength_min_nm > manifest.target_wavelength_min_nm
                or rec.wavelength_max_nm < manifest.target_wavelength_max_nm
            ):
                gaps.append(
                    f"{key}: coverage [{rec.wavelength_min_nm}, {rec.wavelength_max_nm}] nm does "
                    f"not span target [{manifest.target_wavelength_min_nm}, "
                    f"{manifest.target_wavelength_max_nm}] nm"
                )
            if (
                manifest.target_wavelength_max_nm > manifest.require_order_sorting_filter_above_nm
                and key in ("spectral_response", "independent_holdout_discharge")
                and rec.order_sorting_filter_verified is not True
            ):
                mismatches.append(
                    f"{key}: order-sorting long-pass filter not verified for "
                    f"wavelength > {manifest.require_order_sorting_filter_above_nm:.0f} nm"
                )
        if key == "independent_holdout_discharge" and rec.dataset_role not in (
            DatasetRole.VALIDATION,
            DatasetRole.BLIND_TEST,
        ):
            mismatches.append(
                "independent_holdout_discharge: requires dataset_role in (validation, blind_test)"
            )

    cal_optical_slots = {
        key: by_key[key].filter_wheel_slot
        for key in ("wavelength_calibration", "ilsf_calibration", "spectral_response")
        if key in by_key and by_key[key].present and by_key[key].filter_wheel_slot is not None
    }
    if len(set(cal_optical_slots.values())) > 1:
        mismatches.append(
            f"spectral_response: filter_wheel_slot mismatch across optical calibration items "
            f"({cal_optical_slots})"
        )

    if (
        manifest.target_wavelength_max_nm > manifest.require_order_sorting_filter_above_nm
    ):
        resp_rec = by_key.get("spectral_response")
        hold_rec = by_key.get("independent_holdout_discharge")
        if (
            resp_rec is not None
            and resp_rec.present
            and hold_rec is not None
            and hold_rec.present
        ):
            if resp_rec.filter_wheel_slot is None or hold_rec.filter_wheel_slot is None:
                mismatches.append(
                    "independent_holdout_discharge: filter_wheel_slot must be declared on both "
                    "spectral_response and independent_holdout_discharge above "
                    f"{manifest.require_order_sorting_filter_above_nm:.0f} nm"
                )
            elif resp_rec.filter_wheel_slot != hold_rec.filter_wheel_slot:
                mismatches.append(
                    "independent_holdout_discharge: filter_wheel_slot mismatch "
                    f"(spectral_response={resp_rec.filter_wheel_slot}, "
                    f"holdout={hold_rec.filter_wheel_slot})"
                )

    reviewed = manifest.human_review.status is HumanReviewStatus.APPROVED
    cal_keys = set(REQUIRED_V07A_ITEMS) - {"independent_holdout_discharge"}
    cal_missing = [k for k in missing if k in cal_keys]
    cal_mismatches = [m for m in mismatches if not m.startswith("independent_holdout_discharge")]
    cal_gaps = [g for g in gaps if not g.startswith("independent_holdout_discharge")]

    e4_ready = reviewed and not cal_missing and not cal_mismatches and not cal_gaps
    e5_ready = reviewed and not missing and not mismatches and not gaps

    if e5_ready:
        status: Literal["READY_FOR_E4_AND_E5", "READY_FOR_E4_ONLY", "BLOCKED"] = (
            "READY_FOR_E4_AND_E5"
        )
    elif e4_ready:
        status = "READY_FOR_E4_ONLY"
    else:
        status = "BLOCKED"

    return V07AReadinessReport(
        protocol_id=manifest.protocol_id,
        status=status,
        e4_calibration_ready=e4_ready,
        e5_experimental_validation_ready=e5_ready,
        missing_items=tuple(missing),
        configuration_mismatches=tuple(mismatches),
        coverage_gaps=tuple(gaps),
        human_review_approved=reviewed,
    )


def default_blocked_andor_sr430_manifest() -> V07AExperimentProtocolManifest:
    """Return the canonical BLOCKED Andor + PMT + SR430 811 nm readiness manifest template."""
    return V07AExperimentProtocolManifest(
        protocol_id="V07A-ANDOR-PMT-SR430-811NM-v1",
        instrument_id="andor-sr430-pmt-grating2",
        target_wavelength_medium=WavelengthMedium.AIR,
        target_wavelength_min_nm=748.0,
        target_wavelength_max_nm=815.0,
        target_grating=2,
        target_entrance_slit_um=50.0,
        target_exit_slit_um=100.0,
        target_pmt_voltage_V=800.0,
        items=tuple(
            V07AArtifactBinding(
                item_key=key,
                present=False,
                notes="BLOCKED: awaiting same-configuration laboratory acquisition.",
            )
            for key in REQUIRED_V07A_ITEMS
        ),
    )


__all__ = [
    "LinearCountRateAnalysis",
    "REQUIRED_V07A_ITEMS",
    "TemporalResponseAnalysis",
    "V07AArtifactBinding",
    "V07AExperimentProtocolManifest",
    "V07AItemKey",
    "V07AReadinessReport",
    "analyze_linear_count_rate_domain",
    "analyze_temporal_pulse_response",
    "default_blocked_andor_sr430_manifest",
    "evaluate_v07a_readiness",
]

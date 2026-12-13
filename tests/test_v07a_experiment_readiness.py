"""V07-A tests: executable Andor + PMT + SR430 calibration protocol, analyzers & BLOCKED gate."""

from __future__ import annotations

from datetime import UTC, datetime

import numpy as np
import pytest

from arspectwin.experiment.intake import (
    HumanReviewChecks,
    HumanReviewRecord,
    HumanReviewStatus,
)
from arspectwin.experiment.v07a_sr430_protocol import (
    REQUIRED_V07A_ITEMS,
    V07AArtifactBinding,
    V07AExperimentProtocolManifest,
    analyze_linear_count_rate_domain,
    analyze_temporal_pulse_response,
    default_blocked_andor_sr430_manifest,
    evaluate_v07a_readiness,
)
from arspectwin.schemas import DatasetRole, WavelengthMedium


def test_default_v07a_manifest_stays_blocked_and_detects_dark_gap() -> None:
    manifest = default_blocked_andor_sr430_manifest()
    report = evaluate_v07a_readiness(manifest)
    assert report.status == "BLOCKED"
    assert report.e4_calibration_ready is False
    assert report.e5_experimental_validation_ready is False
    assert report.missing_items == REQUIRED_V07A_ITEMS

    # Historical dark spectrum ending at 700 nm (< 748-815 nm target) must flag coverage gap!
    approved_review = HumanReviewRecord(
        status=HumanReviewStatus.APPROVED,
        reviewer="Dr. Lab Lead",
        reviewed_at=datetime(2026, 12, 13, 14, 0, tzinfo=UTC),
        checks=HumanReviewChecks(
            line_selection_reviewed=True,
            calibration_provenance_reviewed=True,
            experimental_conditions_reviewed=True,
            data_rights_reviewed=True,
        ),
    )
    items = []
    for key in REQUIRED_V07A_ITEMS:
        wl_max = 700.0 if key == "dark_counts" else 820.0
        items.append(
            V07AArtifactBinding(
                item_key=key,
                present=True,
                relative_path=f"lab/{key}.csv",
                sha256="sha256:" + "1" * 64,
                wavelength_medium=WavelengthMedium.AIR,
                wavelength_min_nm=680.0,
                wavelength_max_nm=wl_max,
                grating=2,
                entrance_slit_um=50.0,
                exit_slit_um=100.0,
                pmt_voltage_V=800.0,
                dataset_role=(
                    DatasetRole.VALIDATION
                    if key == "independent_holdout_discharge"
                    else DatasetRole.DEVELOPMENT
                ),
            )
        )
    gap_manifest = V07AExperimentProtocolManifest(
        protocol_id="V07A-DARK-GAP",
        instrument_id="andor-sr430-pmt-grating2",
        target_wavelength_medium=WavelengthMedium.AIR,
        target_wavelength_min_nm=748.0,
        target_wavelength_max_nm=815.0,
        target_grating=2,
        target_entrance_slit_um=50.0,
        target_exit_slit_um=100.0,
        target_pmt_voltage_V=800.0,
        items=tuple(items),
        human_review=approved_review,
    )
    gap_report = evaluate_v07a_readiness(gap_manifest)
    assert gap_report.status == "BLOCKED"
    assert any("dark_counts" in g for g in gap_report.coverage_gaps)


def test_v07a_linear_count_rate_and_temporal_pulse_analyzers() -> None:
    # 1. Non-paralyzable PMT/SR430 dead-time model R_meas = R_true / (1 + tau * R_true).
    tau_s = 25.0e-9  # 25 ns dead time -> ~5% nonlinearity around 2e6 s^-1
    trans = np.array([1e-4, 1e-3, 5e-3, 1e-2, 5e-2, 2e-1], dtype=np.float64)
    r_true = 1.0e8 * trans
    r_meas = r_true / (1.0 + tau_s * r_true)
    lin = analyze_linear_count_rate_domain(trans, r_meas, max_relative_deviation=0.05)
    assert lin.estimated_slope_counts_s_per_transmittance == pytest.approx(1.0e8, rel=5e-3)
    assert lin.maximum_verified_linear_rate_counts_s == pytest.approx(r_meas[3], rel=1e-6)
    assert lin.nonlinear_onset_rate_counts_s == pytest.approx(r_meas[4], rel=1e-6)

    # 2. Fast optical pulse centroid delay & Gaussian jitter width recovery.
    t_s = np.linspace(0.0, 20.0e-6, 401)
    true_delay = 3.2e-6
    true_sigma = 0.65e-6
    counts = 5000.0 * np.exp(-0.5 * ((t_s - true_delay) / true_sigma) ** 2)
    temp = analyze_temporal_pulse_response(t_s, counts, optical_trigger_time_s=0.0)
    assert temp.estimated_trigger_delay_s == pytest.approx(true_delay, rel=1e-3)
    assert temp.estimated_temporal_sigma_s == pytest.approx(true_sigma, rel=1e-3)

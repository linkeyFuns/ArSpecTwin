"""Lab 10 (Ch 10): Synthetic time-binned scan replay, hardware blocks, and EXP-AR intake checks."""

from __future__ import annotations

from datetime import date

import numpy as np
from pydantic import ValidationError

from arspectwin.experiment.intake import ExperimentFileRecord, ExperimentFileRole
from arspectwin.instrument.acquisition import (
    RepeatAccumulation,
    ScanAcquisitionBlockedError,
    ScanAcquisitionSpec,
    ScanAxis,
    ScanCalibrationIdentity,
    TimeBinSpec,
    validate_scan_request,
)
from arspectwin.schemas import LicenseStatus, WavelengthMedium


def main() -> int:
    axis = ScanAxis(
        center_wavelengths_m=np.array([750.3869e-9, 763.5106e-9, 811.5311e-9]),
        wavelength_medium=WavelengthMedium.AIR,
    )
    time_bins = TimeBinSpec(bin_width_s=1.0e-6, bin_count=16, time_zero_s=0.0)
    repeats = RepeatAccumulation(repeat_count=4, mode="sum")

    # 1. Synthetic test-only spec passes validation
    syn_spec = ScanAcquisitionSpec(
        scan_id="lab10-syn-scan",
        axis=axis,
        time_bins=time_bins,
        trigger_count=5,
        trigger_interval_s=1.0e-3,
        repeats=repeats,
        synthetic_test_only=True,
    )
    mode = validate_scan_request(syn_spec)

    # 2. Non-synthetic spec without calibration is blocked with scan_calibration_missing
    real_spec = ScanAcquisitionSpec(
        scan_id="lab10-real-scan",
        axis=axis,
        time_bins=time_bins,
        trigger_count=5,
        trigger_interval_s=1.0e-3,
        repeats=repeats,
        synthetic_test_only=False,
    )
    missing_cal_code = ""
    try:
        validate_scan_request(real_spec, calibration=None)
    except ScanAcquisitionBlockedError as exc:
        missing_cal_code = exc.reason_code

    # 3. Even with calibration identity, software-only release blocks real hardware
    cal_id = ScanCalibrationIdentity(
        monochromator_id="demo-mono-01",
        pmt_id="demo-pmt-01",
        counter_id="sr430-demo",
        calibration_file_sha256="sha256:" + "0" * 64,
    )
    unauth_hw_code = ""
    try:
        validate_scan_request(real_spec, calibration=cal_id)
    except ScanAcquisitionBlockedError as exc:
        unauth_hw_code = exc.reason_code

    # 4. EXP-AR ExperimentFileRecord rejects path traversal ('../secret.csv')
    traversal_rejected = False
    try:
        ExperimentFileRecord(
            file_id="bad_path",
            role=ExperimentFileRole.WAVELENGTH_CALIBRATION,
            relative_path="../escape.csv",
            sha256="sha256:" + "a" * 64,
            source_name="lab_test",
            source_version="1.0",
            access_date=date(2026, 12, 7),
            license_status=LicenseStatus.UNKNOWN,
            columns=("pixel_index", "wavelength_m", "wavelength_standard_uncertainty_m"),
            units={
                "pixel_index": "dimensionless",
                "wavelength_m": "m",
                "wavelength_standard_uncertainty_m": "m",
            },
        )
    except ValidationError:
        traversal_rejected = True

    print("[Lab 10] Time-Binned Scan Acquisition & EXP-AR Intake Contract Audit")
    print(f"  Synthetic scan request result:        {mode}")
    print(f"  Missing calibration block code:       {missing_cal_code}")
    print(f"  Unauthorized hardware block code:     {unauth_hw_code}")
    print(f"  EXP-AR rejects '../' path traversal:  {traversal_rejected}")

    assert mode == "synthetic_test_only"
    assert missing_cal_code == "scan_calibration_missing"
    assert unauth_hw_code == "scan_real_hardware_not_authorized"
    assert traversal_rejected is True
    print("Lab 10 PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Portable tests for V07-A Stage 0 SR430 hardware profile, sidecar, QC waiver & time-resolved."""

from __future__ import annotations

import json
import math
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest
import yaml

from arspectwin.atomic.io import file_sha256
from arspectwin.experiment.intake import (
    HumanReviewChecks,
    HumanReviewRecord,
    HumanReviewStatus,
)
from arspectwin.experiment.sr430 import (
    QC_BIT_ISOLATED_SPIKE,
    QC_BIT_LOW_COUNTS,
    SR430QCReviewWaiver,
    compare_sr430_relative_shape,
    load_sr430_qc_waiver,
    load_sr430_wavelength_scan,
    validate_sr430_qc_waiver,
)
from arspectwin.experiment.sr430_meta import (
    cross_check_scan_and_meta,
    load_spectro_meta,
    load_sr430_dark_baseline,
    load_sr430_wavelength_cal_table,
)
from arspectwin.experiment.sr430_time_resolved import (
    SINGLE_BIN_REGISTER_CEILING,
    TRUSTED_MIN_GATE_WIDTH_S,
    compute_bin_fano_diagnostics,
    load_sr430_time_resolved_csv,
    rebin_time_resolved_sr430,
    require_physical_t0_for_lifetime,
)
from arspectwin.experiment.v07a_sr430_protocol import (
    REQUIRED_V07A_ITEMS,
    V07AArtifactBinding,
    V07AExperimentProtocolManifest,
    evaluate_v07a_readiness,
)
from arspectwin.schemas import DatasetRole, WavelengthMedium
from arspectwin.sr430_forward import SR430SpectrumInput, generate_sr430_raw_prediction

_ROOT = Path(__file__).resolve().parents[1]

_SCAN_WITH_LOW_QC = """\
# 波长扫描（光谱）  grating=1
# start=364.8000 stop=365.0400 step=0.0600 nrec=1
# T_BIN=0.00032768s window=0.335544s nbins=1024 bg_mode=none grating_req=当前
wavelength_nm,cps,cps_bg_sub,total_counts,peak_bin,peak_bin_idx,nrec,elapsed_s,cps_sigma
364.8000,268.2,268.2,90,2,5,1,0.4,28.3
364.8600,447.0,447.0,150,3,5,1,0.8,36.5
364.9200,1788.1,1788.1,600,6,5,1,1.2,73.0
364.9800,4768.4,4768.4,1600,9,5,1,1.6,119.2
365.0400,298.0,298.0,100,2,5,1,2.0,29.8
# ok=5 fail=0 skip=0 total_elapsed_s=2.0 aborted=0 terminated=0
# nrec_req=1 nrec_got=1
# qc=low=1,spike=0  位1=低计数(total<100) 位2=孤立尖峰；明细=波长:标志
# qc_flags=364.8000:1
"""


def _write_spectro_meta(path: Path, data_file: str, *, grating: str = "1") -> Path:
    payload = {
        "schema": "spectro-meta/1",
        "written_at": "2026-11-20T22:47:18+08:00",
        "title": "波长扫描（光谱）",
        "data_file": data_file,
        "software": {
            "version": "1.0.0",
            "read_mode": "ASCII",
            "bwth": 14,
            "nbins": 1024,
            "rec_window_s": 0.335544,
        },
        "instrument": {"serial": "SR-2357", "n_gratings": 2, "turret": 1},
        "config": {
            "wlcal_sha": "abcdef12",
            "wlcal_updated": "2026-11-20",
            "baseline_sha": {"merged": "12345678"},
        },
        "operator": "lab_operator",
        "conditions": {
            "hv": -1000.0,
            "grating": grating,
            "filter": "slot1_unregistered",
            "flipper2": "side_pmt",
            "slit_um": "10.0",
            "exit_slit": "10",
            "bwth": "14",
            "dclv": "-0.020",
            "dcsl": "falling",
            "trlv": "0.500",
            "trsl": "rising",
            "wl_cal": "enabled",
            "trig_mode": "A",
            "hv_mode": "Local",
        },
        "params": {
            "start": 364.8,
            "stop": 365.04,
            "step": 0.06,
            "nrec": 1,
            "grating_req": "当前",
            "gr_switch": 0.0,
            "bg_mode": "none",
            "segs": [],
        },
    }
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_hardware_profile_yaml_loads_and_matches_r928_constraints() -> None:
    profile_path = _ROOT / "configs" / "experiments" / "sr500i_sr430_r928_profile_v0.1.0.yaml"
    data = yaml.safe_load(profile_path.read_text(encoding="utf-8"))
    assert data["profile_id"] == "sr500i_sr430_r928_sr2357_v0.1.0"
    assert data["hardware_chain"]["monochromator"]["serial"] == "SR-2357"
    assert data["hardware_chain"]["detector"]["spectral_sensitivity_range_nm"] == [185.0, 900.0]
    assert (
        data["hardware_chain"]["scaler"]["single_bin_register_ceiling"]
        == SINGLE_BIN_REGISTER_CEILING
    )
    assert data["hardware_chain"]["scaler"]["trusted_temporal_gate_min_s"] == pytest.approx(
        TRUSTED_MIN_GATE_WIDTH_S
    )
    assert data["experimental_validation"] is False
    assert data["interface_routing"]["excluded_interface"] == (
        "interface_c_array_ccd_electronics_snapshot"
    )


def test_spectro_meta_dark_baseline_wlcal_and_cross_check(tmp_path: Path) -> None:
    scan_path = tmp_path / "scan.csv"
    scan_path.write_text(_SCAN_WITH_LOW_QC, encoding="utf-8")
    meta_path = _write_spectro_meta(tmp_path / "scan.meta.json", scan_path.name)

    scan = load_sr430_wavelength_scan(scan_path)
    meta = load_spectro_meta(meta_path)
    audit = cross_check_scan_and_meta(scan, meta, csv_filename=scan_path.name)
    assert audit.consistent
    assert not audit.exit_slit_um_calibrated
    assert audit.exit_slit_dial_mark == "10"
    assert any("exit_slit_dial_mark_uncalibrated_um" in w for w in audit.provenance_warnings)
    assert any("hv_mode_local_manual_registration" in w for w in audit.provenance_warnings)

    bad_meta = _write_spectro_meta(tmp_path / "bad.meta.json", scan_path.name, grating="2")
    bad_audit = cross_check_scan_and_meta(scan, load_spectro_meta(bad_meta))
    assert not bad_audit.consistent
    assert any("grating mismatch" in m for m in bad_audit.mismatches)

    dark_path = tmp_path / "dark_merged.csv"
    dark_path.write_text(
        "# tag=merged_g1g2 hv=-1000 hv_ok=1 BWTH=14 window=0.335544s\n"
        "wavelength_nm,cps\n"
        "300.0,480.0\n"
        "500.0,490.0\n"
        "900.0,470.0\n",
        encoding="utf-8",
    )
    dark = load_sr430_dark_baseline(dark_path)
    assert dark.merged_multi_grating
    assert dark.recorded_grating is None
    assert dark.interpolate_cps([300.0, 400.0]) == pytest.approx((480.0, 485.0))
    with pytest.raises(ValueError, match="exceed dark baseline coverage"):
        dark.interpolate_cps([950.0])

    cal_path = tmp_path / "wlcal.json"
    cal_path.write_text(
        json.dumps({
            "enabled": True,
            "auto_update": False,
            "updated": "2026-12-07",
            "note_slit": "10um",
            "grating1": [[313.155, -0.1473], [546.07, -0.1594]],
            "grating2": [[576.96, -0.2955], [706.72, -0.289]],
        }),
        encoding="utf-8",
    )
    cal = load_sr430_wavelength_cal_table(cal_path)
    off_in, extrap_in = cal.correction_nm(1, 400.0)
    assert not extrap_in
    assert -0.16 < off_in < -0.14
    off_out, extrap_out = cal.correction_nm(2, 811.531)
    assert extrap_out
    assert off_out == pytest.approx(-0.289)


def test_v07a_protocol_enforces_r928_cutoff_and_order_sorting_filter() -> None:
    def _manifest(*, filter_verified: bool, target_hi: float) -> V07AExperimentProtocolManifest:
        items = tuple(
            V07AArtifactBinding(
                item_key=key,
                present=True,
                relative_path=f"cal/{key}.csv",
                sha256="sha256:" + "a" * 64,
                wavelength_medium=WavelengthMedium.AIR,
                wavelength_min_nm=700.0,
                wavelength_max_nm=max(target_hi, 860.0),
                grating=2,
                entrance_slit_um=10.0,
                exit_slit_um=10.0,
                pmt_voltage_V=1000.0,
                filter_wheel_slot=1,
                order_sorting_filter_verified=filter_verified,
                dataset_role=(
                    DatasetRole.VALIDATION
                    if key == "independent_holdout_discharge"
                    else None
                ),
            )
            for key in REQUIRED_V07A_ITEMS
        )
        return V07AExperimentProtocolManifest(
            protocol_id="sr2357-stage0-test",
            instrument_id="SR-2357-R928-SR430",
            target_wavelength_medium=WavelengthMedium.AIR,
            target_wavelength_min_nm=700.0,
            target_wavelength_max_nm=target_hi,
            target_grating=2,
            target_entrance_slit_um=10.0,
            target_exit_slit_um=10.0,
            target_pmt_voltage_V=1000.0,
            detector_cutoff_min_nm=185.0,
            detector_cutoff_max_nm=900.0,
            require_order_sorting_filter_above_nm=600.0,
            items=items,
            human_review=HumanReviewRecord(
                status=HumanReviewStatus.APPROVED,
                reviewer="lab_pi",
                reviewed_at=datetime(2026, 12, 14, 12, 0, 0, tzinfo=UTC),
                checks=HumanReviewChecks(
                    line_selection_reviewed=True,
                    calibration_provenance_reviewed=True,
                    experimental_conditions_reviewed=True,
                    data_rights_reviewed=True,
                ),
                notes=("synthetic readiness check",),
            ),
        )

    rep_cutoff = evaluate_v07a_readiness(_manifest(filter_verified=True, target_hi=912.3))
    assert rep_cutoff.status == "BLOCKED"
    assert any(
        "exceeds detector physical sensitivity" in m for m in rep_cutoff.configuration_mismatches
    )

    rep_filter = evaluate_v07a_readiness(_manifest(filter_verified=False, target_hi=850.0))
    assert rep_filter.status == "BLOCKED"
    assert any("order-sorting long-pass filter" in m for m in rep_filter.configuration_mismatches)

    rep_ok = evaluate_v07a_readiness(_manifest(filter_verified=True, target_hi=850.0))
    assert rep_ok.status == "READY_FOR_E4_AND_E5"
    assert rep_ok.e4_calibration_ready is True
    assert rep_ok.e5_experimental_validation_ready is True
    assert rep_ok.configuration_mismatches == ()


def test_qc_flag_parsing_waiver_guards_and_relative_shape_comparison(tmp_path: Path) -> None:
    scan_path = tmp_path / "hg365.csv"
    scan_path.write_text(_SCAN_WITH_LOW_QC, encoding="utf-8")
    scan = load_sr430_wavelength_scan(scan_path)
    assert scan.qc_flags_reported
    assert len(scan.qc_flag_points) == 1
    assert scan.qc_flag_points[0].setpoint_nm == pytest.approx(364.8)
    assert scan.qc_flag_points[0].flag_bits == QC_BIT_LOW_COUNTS

    model_rate = [0.02, 0.08, 0.36, 1.0, 0.03]
    dark_cps = [200.0] * 5

    # Refuses without waiver when qc_flags_reported=True.
    with pytest.raises(ValueError, match="SR430QCReviewWaiver is required"):
        compare_sr430_relative_shape(
            scan,
            model_rate,
            dark_cps_per_point=dark_cps,
            wavelength_medium=WavelengthMedium.AIR,
            model_id="hg365_gaussian_test",
            source_hashes={"scan": scan.source_sha256},
        )

    # Naive timestamp rejected.
    with pytest.raises(ValueError, match="timezone offset"):
        SR430QCReviewWaiver(
            observation_sha256=scan.source_sha256,
            reviewer="lab_pi",
            reviewed_at=datetime(2026, 12, 14, 10, 0, 0),
            allowed_flag_bits=(QC_BIT_LOW_COUNTS,),
            rationale="Wing point below 100 counts.",
        )

    # Waiver covering only spike bit fails to cover low_counts bit.
    wrong_bit_waiver = SR430QCReviewWaiver(
        observation_sha256=scan.source_sha256,
        reviewer="lab_pi",
        reviewed_at=datetime(2026, 12, 14, 10, 0, 0, tzinfo=UTC),
        allowed_flag_bits=(QC_BIT_ISOLATED_SPIKE,),
        rationale="Wrong bit.",
    )
    with pytest.raises(ValueError, match="not covered by waiver"):
        validate_sr430_qc_waiver(scan, wrong_bit_waiver)

    # Valid waiver round-trip via JSON + relative-shape comparison.
    waiver = SR430QCReviewWaiver(
        observation_sha256=scan.source_sha256,
        reviewer="lab_pi",
        reviewed_at=datetime(2026, 12, 14, 10, 0, 0, tzinfo=UTC),
        allowed_flag_bits=(QC_BIT_LOW_COUNTS,),
        rationale="Reviewed low-count wing point at 364.80 nm; peak is unsaturated.",
    )
    waiver_path = tmp_path / "waiver.json"
    waiver_path.write_text(waiver.model_dump_json(indent=2), encoding="utf-8")
    loaded_waiver, waiver_sha = load_sr430_qc_waiver(waiver_path)

    cmp_res = compare_sr430_relative_shape(
        scan,
        model_rate,
        dark_cps_per_point=dark_cps,
        wavelength_medium=WavelengthMedium.AIR,
        model_id="hg365_gaussian_test",
        source_hashes={"scan": scan.source_sha256},
        qc_waiver=loaded_waiver,
        qc_waiver_sha256=waiver_sha,
    )
    assert cmp_res.count_basis == "relative_shape_uncalibrated_etendue"
    assert cmp_res.absolute_flux_calibrated is False
    assert cmp_res.experimental_validation is False
    assert cmp_res.scientific_review == "not_evaluated"
    assert cmp_res.qc_waiver_applied is True
    assert cmp_res.observed_peak_nm == pytest.approx(364.98)
    assert cmp_res.predicted_peak_nm == pytest.approx(364.98)
    assert cmp_res.peak_offset_nm == pytest.approx(0.0)
    assert cmp_res.scalar_scale_factor > 0.0

    # Saturation can NEVER be waived.
    sat_path = tmp_path / "sat.csv"
    sat_path.write_text(_SCAN_WITH_LOW_QC + "# saturated=1 nm=364.9800\n", encoding="utf-8")
    sat_scan = load_sr430_wavelength_scan(sat_path)
    sat_waiver = SR430QCReviewWaiver(
        observation_sha256=sat_scan.source_sha256,
        reviewer="lab_pi",
        reviewed_at=datetime(2026, 12, 14, 10, 0, 0, tzinfo=UTC),
        allowed_flag_bits=(QC_BIT_LOW_COUNTS, QC_BIT_ISOLATED_SPIKE),
        rationale="Attempt to waive saturation must fail.",
    )
    with pytest.raises(ValueError, match="saturation cannot be waived"):
        validate_sr430_qc_waiver(sat_scan, sat_waiver)


def test_generate_sr430_raw_prediction_accepts_waiver_for_low_qc_only(tmp_path: Path) -> None:
    scan_path = tmp_path / "scan_qc.csv"
    scan_path.write_text(_SCAN_WITH_LOW_QC, encoding="utf-8")
    scan = load_sr430_wavelength_scan(scan_path)

    cfg = {
        "chain_id": "synthetic-sr430",
        "grating": 1,
        "entrance_slit_m": 10e-6,
        "exit_slit_m": 10e-6,
        "counting_settings_id": "synthetic-threshold",
    }
    grid = [364.0e-9, 365.0e-9, 366.0e-9]
    spectrum = SR430SpectrumInput(
        wavelength_medium=WavelengthMedium.VACUUM,
        wavelength_m=tuple(grid),
        spectral_radiance_W_m2_sr_m=(30.0, 30.0, 30.0),
    )
    payloads = {
        "model_input": spectrum.model_dump(mode="json"),
        "acquisition_configuration": {
            **cfg,
            "observation_sha256": scan.source_sha256,
            "wavelength_medium": "vacuum",
            "bin_count": 1024,
            "bin_width_s": 0.00032768,
        },
        "wavelength": {
            "wavelength_medium": "vacuum",
            "minimum_setpoint_nm": 364.5,
            "maximum_setpoint_nm": 365.5,
            "offset_m": 0.0,
        },
        "line_shape": {
            "collection_etendue_m2_sr": 1e-8,
            "monochromator_passband_m": 0.1e-9,
            "monochromator_transmission": 0.25,
        },
        "spectral_response": {
            "wavelength_medium": "vacuum",
            "wavelength_m": grid,
            "quantum_efficiency": [0.2, 0.2, 0.2],
        },
        "count_chain": {"maximum_linear_rate_counts_s": 1e6},
        "dark": {"dark_rate_counts_s": 200.0},
    }
    sources = {}
    for role, payload in payloads.items():
        p = tmp_path / f"{role}.json"
        p.write_text(json.dumps(payload), encoding="utf-8")
        sources[role] = {"path": p.name, "sha256": file_sha256(p)}
    review_path = tmp_path / "calibration_review.json"
    review_path.write_text(
        json.dumps({
            "review_status": "synthetic_test_only",
            "configuration": cfg,
            "approved_fixture_hashes": {
                r: ref["sha256"] for r, ref in sources.items() if r != "model_input"
            },
        }),
        encoding="utf-8",
    )
    sources["calibration_review"] = {"path": review_path.name, "sha256": file_sha256(review_path)}
    req_path = tmp_path / "request.json"
    req_path.write_text(
        json.dumps({
            "schema_version": "sr430-synthetic-replay-request/1",
            "model_commit": "b" * 40,
            "sources": sources,
        }),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="requires review of saturation or quality flags"):
        generate_sr430_raw_prediction(scan_path, req_path)

    waiver_path = tmp_path / "waiver.json"
    waiver_path.write_text(
        SR430QCReviewWaiver(
            observation_sha256=scan.source_sha256,
            reviewer="lab_pi",
            reviewed_at=datetime(2026, 12, 14, 10, 0, 0, tzinfo=UTC),
            allowed_flag_bits=(QC_BIT_LOW_COUNTS,),
            rationale="Wing low-count point inspected.",
        ).model_dump_json(),
        encoding="utf-8",
    )
    pred = generate_sr430_raw_prediction(scan_path, req_path, qc_waiver_json=waiver_path)
    assert len(pred.points) == 5
    assert pred.observation_sha256 == scan.source_sha256


def test_time_resolved_sr430_waveform_matrix_fano_saturation_rebin_and_t0_guards(
    tmp_path: Path,
) -> None:
    # 1. Single-wavelength waveform (Mode B -> physical_t0_valid MUST be False)
    rng = np.random.default_rng(20261214)
    n_bins = 64
    t_bin = 10.24e-6  # 10.24 us per bin
    # Overdispersed counts (negative binomial / bursty afterpulsing, Fano ~ 2.0)
    lam = rng.gamma(shape=10.0, scale=1.0, size=n_bins)
    counts_over = rng.poisson(lam)
    wf_lines = [
        f"# grating=2 T_BIN={t_bin}s nbins={n_bins} nrec=16 wavelength_nm=811.531 trig_mode=B",
        "bin_index,time_s,counts",
    ] + [f"{i},{i * t_bin:.9f},{int(c)}" for i, c in enumerate(counts_over)]
    wf_path = tmp_path / "waveform_modeB.csv"
    wf_path.write_text("\n".join(wf_lines) + "\n", encoding="utf-8")

    obs_b = load_sr430_time_resolved_csv(
        wf_path,
        trigger_jitter_calibrated=True,  # Must STILL be refused for Mode B!
        trigger_delay_s=0.0,
        trigger_jitter_sigma_s=1e-6,
    )
    assert obs_b.layout == "single_wavelength_waveform"
    assert not obs_b.bin_saturation_reported
    assert obs_b.physical_t0_valid is False
    assert obs_b.t0_refusal_reason == "trig_mode_B_lacks_physical_t0"
    with pytest.raises(ValueError, match="trig_mode_B_lacks_physical_t0"):
        require_physical_t0_for_lifetime(obs_b)

    fano = compute_bin_fano_diagnostics(obs_b)
    assert fano.points[0].fano_factor is not None
    assert fano.points[0].fano_factor > 1.25
    assert fano.any_overdispersed is True

    # Sub-100 us gate refused by default
    with pytest.raises(ValueError, match="below trusted temporal floor"):
        rebin_time_resolved_sr430(obs_b, target_gate_width_s=4 * t_bin)

    # 16 * 10.24 us = 163.84 us >= 100 us succeeds and conserves total counts exactly
    rebinned = rebin_time_resolved_sr430(obs_b, target_gate_width_s=16 * t_bin)
    assert rebinned.bins_per_gate == 16
    assert len(rebinned.gate_counts[0]) == 4
    assert sum(rebinned.gate_counts[0]) == int(np.sum(counts_over))
    assert rebinned.below_trusted_gate_floor is False

    # 2. 2-D matrix with Mode A + calibrated jitter + hardware register saturation check
    bin_cols = ",".join(f"bin_{i}" for i in range(16))
    row1 = ",".join(["10"] * 16)
    row2 = ",".join(["10"] * 15 + [str(SINGLE_BIN_REGISTER_CEILING)])
    mat_path = tmp_path / "matrix_sat.csv"
    mat_path.write_text(
        f"# grating=2 T_BIN=1.0e-4s nbins=16 trig_mode=A\n"
        f"wavelength_nm,nrec,{bin_cols}\n"
        f"750.387,8,{row1}\n"
        f"811.531,8,{row2}\n",
        encoding="utf-8",
    )
    obs_sat = load_sr430_time_resolved_csv(
        mat_path,
        trigger_jitter_calibrated=True,
        trigger_delay_s=2.5e-6,
        trigger_jitter_sigma_s=0.4e-6,
    )
    assert obs_sat.layout == "wavelength_bin_matrix"
    assert obs_sat.physical_t0_valid is True
    assert obs_sat.t0_refusal_reason is None
    require_physical_t0_for_lifetime(obs_sat)
    assert obs_sat.bin_saturation_reported is True
    assert obs_sat.saturated_bin_count == 1
    assert obs_sat.max_bin_counts == SINGLE_BIN_REGISTER_CEILING
    with pytest.raises(ValueError, match="hardware saturation"):
        rebin_time_resolved_sr430(obs_sat, target_gate_width_s=2.0e-4)

    # Uncalibrated Mode A refuses t=0 lifetime claims
    obs_uncal_a = load_sr430_time_resolved_csv(mat_path, trigger_jitter_calibrated=False)
    assert obs_uncal_a.physical_t0_valid is False
    with pytest.raises(ValueError, match="trigger_delay_and_jitter_uncalibrated"):
        require_physical_t0_for_lifetime(obs_uncal_a)
    assert math.isclose(obs_uncal_a.bin_edges_s[-1], 16 * 1.0e-4)

    # Rebinned Mode B observation also refuses lifetime analysis
    with pytest.raises(ValueError, match="trig_mode_B_lacks_physical_t0"):
        require_physical_t0_for_lifetime(rebinned)


def test_review_hardening_regressions_for_saturation_validation_and_slots(tmp_path: Path) -> None:
    from pydantic import ValidationError

    from arspectwin.experiment.sr430 import SR430QCFlagPoint, SR430Scan, SR430ScanPoint
    from arspectwin.experiment.sr430_meta import SR430DarkBaseline
    from arspectwin.experiment.sr430_time_resolved import (
        SR430RebinnedTimeObservation,
        SR430TimeResolvedMatrix,
    )

    sha = "sha256:" + "a" * 64

    # 1. Critical #1: Direct matrix construction cannot spoof bin_saturation_reported=False
    with pytest.raises(ValidationError, match="bin_saturation_reported cannot be False"):
        SR430TimeResolvedMatrix(
            source_sha256=sha,
            layout="single_wavelength_waveform",
            recorded_grating=2,
            trig_mode="B",
            physical_t0_valid=False,
            t0_refusal_reason="trig_mode_B_lacks_physical_t0",
            bin_count=4,
            bin_width_s=1e-4,
            setpoints_nm=(811.531,),
            acquired_windows=(8,),
            bin_counts=((SINGLE_BIN_REGISTER_CEILING, 10, 10, 10),),
            max_bin_counts=SINGLE_BIN_REGISTER_CEILING,
            saturated_bin_count=1,
            bin_saturation_reported=False,
        )

    # 2. Required #1: peak_bin >= 32767 without # saturated= comment still flags saturation
    peak_sat_csv = tmp_path / "peak_sat.csv"
    peak_sat_csv.write_text(
        _SCAN_WITH_LOW_QC.replace("1600,9,5,1", f"1600,{SINGLE_BIN_REGISTER_CEILING},5,1"),
        encoding="utf-8",
    )
    sat_scan = load_sr430_wavelength_scan(peak_sat_csv)
    assert sat_scan.saturation_reported is True

    # SR430Scan rejects qc_flag_points when qc_flags_reported=False
    with pytest.raises(ValidationError, match="qc_flags_reported cannot be False"):
        SR430Scan(
            source_sha256=sha,
            recorded_grating=1,
            grating_request="1",
            bin_count=1024,
            bin_width_s=0.00032768,
            background_mode="none",
            saturation_reported=False,
            qc_flags_reported=False,
            qc_flag_points=(SR430QCFlagPoint(setpoint_nm=365.0, flag_bits=1),),
            points=(
                SR430ScanPoint(
                    setpoint_nm=365.0, acquired_windows=1, live_time_s=0.33554432, total_counts=100
                ),
            ),
        )

    # Bool rejected in allowed_flag_bits
    with pytest.raises(ValidationError):
        SR430QCReviewWaiver(
            observation_sha256=sha,
            reviewer="pi",
            reviewed_at=datetime(2026, 12, 14, 10, 0, 0, tzinfo=UTC),
            allowed_flag_bits=(True,),  # type: ignore[arg-type]
            rationale="bool must not coerce to bit 1",
        )

    # 3. Required #2: SR430RebinnedTimeObservation rejects Mode B with physical_t0_valid=True
    with pytest.raises(ValidationError, match="physical_t0_valid cannot be True"):
        SR430RebinnedTimeObservation(
            source_sha256=sha,
            recorded_grating=2,
            trig_mode="B",
            physical_t0_valid=True,
            raw_bin_width_s=1e-4,
            bins_per_gate=2,
            gate_width_s=2e-4,
            below_trusted_gate_floor=False,
            gate_edges_s=(0.0, 2e-4, 4e-4),
            setpoints_nm=(811.531,),
            acquired_windows=(8,),
            gate_counts=((20, 20),),
        )

    # 4. Required #3: cross_check_scan_and_meta catches wavelength-range mismatch
    scan_path = tmp_path / "scan_range.csv"
    scan_path.write_text(_SCAN_WITH_LOW_QC, encoding="utf-8")
    meta_path = _write_spectro_meta(tmp_path / "scan_range.meta.json", scan_path.name)
    meta_payload = json.loads(meta_path.read_text(encoding="utf-8"))
    meta_payload["params"]["start"] = 545.0
    meta_payload["params"]["stop"] = 547.0
    meta_path.write_text(json.dumps(meta_payload), encoding="utf-8")
    xc_bad = cross_check_scan_and_meta(
        load_sr430_wavelength_scan(scan_path), load_spectro_meta(meta_path)
    )
    assert xc_bad.consistent is False
    assert any("start wavelength mismatch" in m for m in xc_bad.mismatches)

    # 5. Required #4: SR430DarkBaseline rejects non-finite wavelength_nm
    with pytest.raises(ValidationError, match="finite and positive"):
        SR430DarkBaseline(
            source_sha256=sha,
            wavelength_nm=(200.0, float("inf")),
            dark_cps=(400.0, 400.0),
            mean_cps=400.0,
            min_cps=400.0,
            max_cps=400.0,
        )

    # 6. Required #5: filter_wheel_slot mismatch between spectral_response & holdout > 600 nm
    items_slot_mismatch = tuple(
        V07AArtifactBinding(
            item_key=key,
            present=True,
            relative_path=f"cal/{key}.csv",
            sha256=sha,
            wavelength_medium=WavelengthMedium.AIR,
            wavelength_min_nm=700.0,
            wavelength_max_nm=860.0,
            grating=2,
            entrance_slit_um=10.0,
            exit_slit_um=10.0,
            pmt_voltage_V=1000.0,
            filter_wheel_slot=2 if key == "spectral_response" else 1,
            order_sorting_filter_verified=True,
            dataset_role=DatasetRole.VALIDATION if key == "independent_holdout_discharge" else None,
        )
        for key in REQUIRED_V07A_ITEMS
    )
    rep_slot = evaluate_v07a_readiness(
        V07AExperimentProtocolManifest(
            protocol_id="sr2357-slot-mismatch",
            instrument_id="SR-2357-R928-SR430",
            target_wavelength_medium=WavelengthMedium.AIR,
            target_wavelength_min_nm=700.0,
            target_wavelength_max_nm=850.0,
            target_grating=2,
            target_entrance_slit_um=10.0,
            target_exit_slit_um=10.0,
            target_pmt_voltage_V=1000.0,
            items=items_slot_mismatch,
            human_review=HumanReviewRecord(
                status=HumanReviewStatus.APPROVED,
                reviewer="lab_pi",
                reviewed_at=datetime(2026, 12, 14, 12, 0, 0, tzinfo=UTC),
                checks=HumanReviewChecks(
                    line_selection_reviewed=True,
                    calibration_provenance_reviewed=True,
                    experimental_conditions_reviewed=True,
                    data_rights_reviewed=True,
                ),
            ),
        )
    )
    assert rep_slot.status == "BLOCKED"
    assert rep_slot.e5_experimental_validation_ready is False
    assert any("filter_wheel_slot mismatch" in m for m in rep_slot.configuration_mismatches)


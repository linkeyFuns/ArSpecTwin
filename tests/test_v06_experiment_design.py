"""V06-07 tests: virtual experiment design comparing bands, resolutions, and instruments."""

from __future__ import annotations

import numpy as np

from arspectwin.identifiability.experiment_design import (
    SYNTHETIC_DESIGN_CAVEAT,
    VirtualExperimentCandidate,
    compare_virtual_experiment_designs,
)
from arspectwin.infer.line_identification import catalog_entries_from_snapshot
from arspectwin.infer.unified_problem import ParameterSpec
from arspectwin.instrument.acquisition import ScanAxis, TimeBinSpec
from arspectwin.instrument.config import GeneralSpectrometerConfig
from arspectwin.instrument.sr430 import SR430Configuration, SR430SyntheticCalibration
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.scene_observation import ArraySceneAcquisition, SR430SceneAcquisition
from tests.test_v06_synthetic_recovery import _ar_i_source

VACUUM = WavelengthMedium.VACUUM


def _make_array(
    *,
    model_id: str,
    wl_min_nm: float,
    wl_max_nm: float,
    pixels: int,
    fwhm_nm: float,
    exposure_s: float = 0.1,
    full_well: float = 1.0e7,
) -> ArraySceneAcquisition:
    return ArraySceneAcquisition(
        instrument=GeneralSpectrometerConfig(
            schema_version="1.0.0",
            model_id=model_id,
            simulation_assumption_only=True,
            wavelength_medium=VACUUM,
            wavelength_min_nm=wl_min_nm,
            wavelength_max_nm=wl_max_nm,
            pixel_count=pixels,
            ilsf_wavelength_nm=(749.0, 755.0),
            ilsf_fwhm_nm=(fwhm_nm, fwhm_nm),
            ilsf_lorentz_fraction=(0.0, 0.0),
            response_wavelength_nm=(749.0, 755.0),
            relative_response=(1.0, 1.0),
            exposure_s=exposure_s,
            conversion_counts_m2_sr_per_joule=2.5e3,
            dark_rate_counts_s=5.0,
            read_noise_std_counts=1.5,
            full_well_counts=full_well,
            adc_bits=24,
            nonlinearity_curvature=0.0,
        ),
        random_seed=None,
    )


def _make_sr430() -> SR430SceneAcquisition:
    cfg = SR430Configuration(
        instrument_id="v06-design-sr430",
        grating=2,
        entrance_slit_m=50e-6,
        exit_slit_m=100e-6,
        counting_settings_id="v06-pmt",
    )
    cal = SR430SyntheticCalibration(
        configuration=cfg,
        response_axis=ScanAxis(np.array([749.0, 755.0]) * 1e-9, VACUUM),
        quantum_efficiency=(0.25, 0.25),
        collection_etendue_m2_sr=2.0e-14,
        monochromator_passband_m=0.08e-9,
        monochromator_transmission=0.30,
        wavelength_offset_m=0.0,
        dark_rate_counts_s=5.0,
        maximum_linear_rate_counts_s=1.0e7,
    )
    return SR430SceneAcquisition(
        setpoints=ScanAxis(
            np.array([750.48, 750.50, 750.52, 751.98, 752.00, 752.02, 753.48, 753.50, 753.52])
            * 1e-9,
            VACUUM,
        ),
        time_bins=TimeBinSpec(0.01, 10, time_zero_s=0.0),
        acquired_windows=(5,) * 9,
        configuration=cfg,
        calibration=cal,
        synthetic_test_only=True,
        random_seed=None,
    )


def test_virtual_experiment_design_ranks_band_resolution_saturation_and_sr430() -> None:
    src = _ar_i_source(texc=0.85, upper_col=5.0e12, sigma_pm=25.0)
    params = (
        ParameterSpec(
            name="excitation_temperature_eV", unit="eV", role="free",
            value=0.85, lower=0.25, upper=3.0, transform="log", scale=0.3,
        ),
        ParameterSpec(
            name="total_upper_column_density_m2", unit="m^-2", role="free",
            value=5.0e12, lower=1.0e10, upper=1.0e15, transform="log", scale=0.5,
        ),
        ParameterSpec(
            name="intrinsic_gaussian_sigma_pm", unit="pm", role="free",
            value=25.0, lower=5.0, upper=80.0, transform="log", scale=0.3,
        ),
    )
    candidates = (
        VirtualExperimentCandidate(
            candidate_id="wide_fine_array",
            description="3-line wide band with 0.05 nm ILSF FWHM",
            acquisition=_make_array(
                model_id="wide-fine", wl_min_nm=750.0, wl_max_nm=754.0, pixels=160, fwhm_nm=0.05
            ),
        ),
        VirtualExperimentCandidate(
            candidate_id="wide_coarse_array",
            description="3-line wide band with coarse 0.20 nm ILSF FWHM",
            acquisition=_make_array(
                model_id="wide-coarse", wl_min_nm=750.0, wl_max_nm=754.0, pixels=160, fwhm_nm=0.20
            ),
        ),
        VirtualExperimentCandidate(
            candidate_id="narrow_one_line_array",
            description="Single-line narrow band (750-751.2 nm)",
            acquisition=_make_array(
                model_id="narrow-1", wl_min_nm=750.0, wl_max_nm=751.2, pixels=60, fwhm_nm=0.05
            ),
        ),
        VirtualExperimentCandidate(
            candidate_id="saturated_array",
            description="Overexposed 3-line array hitting low full-well ceiling",
            acquisition=_make_array(
                model_id="saturated",
                wl_min_nm=750.0,
                wl_max_nm=754.0,
                pixels=160,
                fwhm_nm=0.05,
                exposure_s=1.0,
                full_well=200.0,
            ),
        ),
        VirtualExperimentCandidate(
            candidate_id="sr430_poisson_scan",
            description="3-line SR430 Poisson scanning acquisition",
            acquisition=_make_sr430(),
            likelihood="poisson_mle",
            optimizer="lbfgsb_multistart",
        ),
    )
    catalog = catalog_entries_from_snapshot(src.neutral_snapshot)
    report = compare_virtual_experiment_designs(
        study_id="v06-ar-i-design",
        source_input=src,
        parameters=params,
        candidates=candidates,
        catalog=catalog,
    )
    assert report.synthetic_design_only is True
    assert report.design_caveat == SYNTHETIC_DESIGN_CAVEAT
    assert len(report.evaluations) == 5
    by_id = {e.candidate_id: e for e in report.evaluations}

    # Wide fine-resolution array beats coarse-resolution array in D-optimality (Fisher logdet).
    assert by_id["wide_fine_array"].is_locally_full_rank is True
    assert by_id["wide_coarse_array"].is_locally_full_rank is True
    assert by_id["wide_fine_array"].fisher_logdet > by_id["wide_coarse_array"].fisher_logdet
    rank_pos = {cid: i for i, cid in enumerate(report.ranked_candidate_ids)}
    assert rank_pos["wide_fine_array"] < rank_pos["wide_coarse_array"]
    # Saturated array is detected and ranked behind unsaturated full-rank arrays.
    assert by_id["saturated_array"].saturated_channels > 0
    assert rank_pos["wide_coarse_array"] < rank_pos["saturated_array"]

    # Single-line narrow band has worse Fisher logdet than 3-line wide band.
    assert (
        not by_id["narrow_one_line_array"].is_locally_full_rank
        or by_id["narrow_one_line_array"].fisher_logdet < by_id["wide_coarse_array"].fisher_logdet
    )
    # SR430 scan preserves sr430_scan_bins semantics cleanly.
    assert by_id["sr430_poisson_scan"].observation_kind == "sr430_scan_bins"
    assert by_id["wide_fine_array"].blended_peak_count == 0

    # R10: All-saturated array is handled gracefully (no crash) and ranked last.
    all_sat = VirtualExperimentCandidate(
        candidate_id="all_saturated",
        description="Completely saturated detector",
        acquisition=_make_array(
            model_id="all-sat",
            wl_min_nm=750.0,
            wl_max_nm=754.0,
            pixels=80,
            fwhm_nm=0.05,
            exposure_s=100.0,
            full_well=1.0,
        ),
    )
    rep_sat = compare_virtual_experiment_designs(
        study_id="v06-all-sat",
        source_input=src,
        parameters=params,
        candidates=(candidates[0], all_sat),
    )
    sat_eval = {e.candidate_id: e for e in rep_sat.evaluations}["all_saturated"]
    assert sat_eval.valid_channels == 0
    assert sat_eval.status_note == "all_channels_saturated_or_invalid"
    assert rep_sat.ranked_candidate_ids[-1] == "all_saturated"

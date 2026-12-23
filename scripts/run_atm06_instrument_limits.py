"""ATM-06 instrument-limit study: FWHM/sampling/SNR/band phase diagrams and
controlled photon/readout/saturation/shift/response perturbations (E3)."""

from __future__ import annotations

import argparse
import dataclasses
import json
import math
import time
from typing import Any
from uuid import uuid4

import numpy as np

from arspectwin.identifiability.local import fisher_diagnostics, svd_diagnostics
from arspectwin.instrument.general import (
    GeneralSpectrometerModel,
    build_generic_silicon_oes_model,
    simulate_general_spectrometer,
)
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.ar_coupled_theory import (
    build_atm01_source_grid,
    compute_atm01_spectra,
    solve_atm01_steady,
)

try:
    from .paper01_common import (
        EVIDENCE_ROOT,
        ROOT,
        dataset_by_name,
        write_csv_artifact,
        write_json_artifact,
    )
except ImportError:
    from paper01_common import (
        EVIDENCE_ROOT,
        ROOT,
        dataset_by_name,
        write_csv_artifact,
        write_json_artifact,
    )

REFERENCE_TE = 2.0
REFERENCE_NE = 1.0e17
N_AR = 1.0e18
MAX_PIXELS = 16384
FWHM_LEVELS = (0.05, 0.15, 0.5, 1.0, 2.0)
SAMPLING_LEVELS = (0.5, 1.0, 2.0, 4.0, 8.0)
SNR_LEVELS = (5, 10, 20, 50, 100, 300)
BANDS = {
    "full_300_950": (300.0, 950.0),
    "visible_450_850": (450.0, 850.0),
    "nir_700_950": (700.0, 950.0),
}
REPRESENTATIVE_PAIRS = (
    (0.05, 0.5), (0.15, 2.0), (0.5, 0.5), (0.5, 2.0), (0.5, 8.0),
    (1.0, 2.0), (2.0, 2.0),
)
RELATIVE_STEP = 1.0e-4


@dataclasses.dataclass(frozen=True)
class _InstrumentSource:
    wavelength_m: np.ndarray
    spectral_density_W_m2_sr_m: np.ndarray
    wavelength_medium: WavelengthMedium
    photon_energy_convention: Any
    tag: str = "paper01-atm06"


def _build_instrument(
    band_min_nm: float, band_max_nm: float, fwhm_nm: float, ratio: float,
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
        normalized = (
            (curve_lambda - curve_lambda[0])
            / max(curve_lambda[-1] - curve_lambda[0], 1e-30)
        )
        response = np.maximum(1.0 + response_tilt * (normalized - 0.5), 0.05)
        model = dataclasses.replace(model, response=np.asarray(response, dtype=np.float64))
    actual_spacing_nm = span / pixels
    return model, pixels, actual_spacing_nm


def _band_spectra(band_name: str, band: tuple[float, float]) -> dict[str, Any]:
    dataset = dataset_by_name("nominal")
    wavelength_m = build_atm01_source_grid(
        dataset,
        lower_m=band[0] * 1e-9,
        upper_m=band[1] * 1e-9,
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

    return {
        "band": band_name,
        "wavelength_m": wavelength_m,
        "base": density(REFERENCE_TE, REFERENCE_NE),
        "te_plus": density(REFERENCE_TE * (1 + RELATIVE_STEP), REFERENCE_NE),
        "te_minus": density(REFERENCE_TE * (1 - RELATIVE_STEP), REFERENCE_NE),
        "ne_plus": density(REFERENCE_TE, REFERENCE_NE * (1 + RELATIVE_STEP)),
        "ne_minus": density(REFERENCE_TE, REFERENCE_NE * (1 - RELATIVE_STEP)),
    }


def _simulate_counts(
    wavelength_m: np.ndarray, density: np.ndarray,
    instrument: GeneralSpectrometerModel, rng: np.random.Generator | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    observation = simulate_general_spectrometer(
        wavelength_m, density, instrument,
        wavelength_medium=WavelengthMedium.VACUUM, rng=rng,
    )
    return (
        np.asarray(observation.expected_linear_counts, dtype=np.float64),
        np.asarray(observation.counts, dtype=np.float64),
    )


def _information_metrics(base_counts: np.ndarray, jacobian: np.ndarray) -> dict[str, Any]:
    sigma_unit = np.maximum(base_counts, np.finfo(np.float64).tiny)
    weighted = jacobian / sigma_unit[:, np.newaxis]
    svd = svd_diagnostics(weighted, relative_threshold=1.0e-8)
    fisher = fisher_diagnostics(weighted, relative_threshold=1.0e-8)
    std_unit = (
        None if fisher.parameter_standard_deviations is None
        else np.asarray(fisher.parameter_standard_deviations, dtype=np.float64)
    )
    weakest = svd.right_singular_vectors[-1]
    required_snr = None if std_unit is None else float(np.max(std_unit / 0.10))
    return {
        "rank": int(svd.numerical_rank),
        "condition_number": float(svd.condition_number)
        if math.isfinite(float(svd.condition_number)) else None,
        "singular_value_1": float(svd.singular_values[0]),
        "singular_value_2": float(svd.singular_values[1])
        if svd.singular_values.size > 1 else None,
        "weakest_direction_log_temperature": float(weakest[0]),
        "weakest_direction_log_density": float(weakest[1]),
        "required_snr_for_10pct": required_snr,
        "relative_std_te_snr_300": None if std_unit is None else float(std_unit[0] / 300.0),
        "relative_std_ne_snr_300": None if std_unit is None else float(std_unit[1] / 300.0),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    arguments = parser.parse_args()
    run_id = arguments.run_id or uuid4().hex[:12]
    if len(run_id) != 12 or any(ch not in "0123456789abcdef" for ch in run_id):
        raise ValueError("run_id must be 12 lowercase hexadecimal characters")
    output_dir = EVIDENCE_ROOT / "atm06-runs" / run_id
    if output_dir.exists():
        raise FileExistsError(f"ATM-06 run directory exists: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=False)
    started = time.perf_counter()
    design_rows: list[dict[str, Any]] = []
    for band_name, (lo, hi) in BANDS.items():
        for fwhm in FWHM_LEVELS:
            for ratio in SAMPLING_LEVELS:
                pixels = max(2, int(math.ceil((hi - lo) / (fwhm / ratio) - 1.0e-12)))
                design_rows.append({
                    "band": band_name,
                    "fwhm_nm": fwhm,
                    "sampling_per_fwhm": ratio,
                    "pixel_count": pixels,
                    "feasible_pixel_budget": pixels <= MAX_PIXELS,
                    "max_pixel_budget": MAX_PIXELS,
                })
    write_csv_artifact(output_dir / "design_grid.csv", design_rows)
    spectra_by_band = {
        name: _band_spectra(name, band) for name, band in BANDS.items()
    }
    scan_rows: list[dict[str, Any]] = []
    representative_summary: list[dict[str, Any]] = []
    for band_name, band in BANDS.items():
        spectra = spectra_by_band[band_name]
        for fwhm, ratio in REPRESENTATIVE_PAIRS:
            pixels = max(2, int(math.ceil((band[1] - band[0]) / (fwhm / ratio) - 1.0e-12)))
            if pixels > MAX_PIXELS:
                continue
            instrument, actual_pixels, spacing_nm = _build_instrument(
                band[0], band[1], fwhm, ratio,
            )
            base, _ = _simulate_counts(spectra["wavelength_m"], spectra["base"], instrument)
            te_plus, _ = _simulate_counts(spectra["wavelength_m"], spectra["te_plus"], instrument)
            te_minus, _ = _simulate_counts(spectra["wavelength_m"], spectra["te_minus"], instrument)
            ne_plus, _ = _simulate_counts(spectra["wavelength_m"], spectra["ne_plus"], instrument)
            ne_minus, _ = _simulate_counts(spectra["wavelength_m"], spectra["ne_minus"], instrument)
            jacobian = np.column_stack((
                (te_plus - te_minus) / (2.0 * RELATIVE_STEP),
                (ne_plus - ne_minus) / (2.0 * RELATIVE_STEP),
            ))
            metrics = _information_metrics(base, jacobian)
            row = {
                "band": band_name,
                "wavelength_min_nm": band[0],
                "wavelength_max_nm": band[1],
                "fwhm_nm": fwhm,
                "sampling_per_fwhm": ratio,
                "pixel_count": actual_pixels,
                "mean_spacing_nm": spacing_nm,
                "expected_counts_sum": float(np.sum(base)),
                "expected_counts_peak": float(np.max(base)),
                **metrics,
            }
            scan_rows.append(row)
            if band_name == "nir_700_950" and fwhm == 0.5 and ratio == 2.0:
                representative_summary.append(row)
            print(
                f"[ATM06 {band_name} fwhm={fwhm} ratio={ratio}] pixels={actual_pixels} "
                f"rank={metrics['rank']} cond={metrics['condition_number']} "
                f"reqSNR={metrics['required_snr_for_10pct']}",
                flush=True,
            )
    write_csv_artifact(output_dir / "instrument_information.csv", scan_rows)
    # Controlled photon/readout/saturation/wavelength-shift/response perturbations
    # on the representative NIR instrument (front-end forward + Fisher sensitivity).
    band_name = "nir_700_950"
    band = BANDS[band_name]
    spectra = spectra_by_band[band_name]
    base_instrument, _, _ = _build_instrument(band[0], band[1], 0.5, 2.0)
    base_counts, _ = _simulate_counts(spectra["wavelength_m"], spectra["base"], base_instrument)
    base_te_plus, _ = _simulate_counts(spectra["wavelength_m"], spectra["te_plus"], base_instrument)
    base_te_minus, _ = _simulate_counts(spectra["wavelength_m"],
        spectra["te_minus"], base_instrument,
    )
    base_ne_plus, _ = _simulate_counts(spectra["wavelength_m"],
        spectra["ne_plus"], base_instrument,
    )
    base_ne_minus, _ = _simulate_counts(spectra["wavelength_m"],
        spectra["ne_minus"], base_instrument,
    )
    shifted_spectra = {
        shift: _band_spectra(f"shifted_{shift:+.1f}", (band[0] + shift, band[1] + shift))
        for shift in (-0.1, 0.1)
    }
    perturbation_rows: list[dict[str, Any]] = []
    perturbation_specs = []
    for exposure in (0.1, 1.0, 10.0):
        perturbation_specs.append((f"exposure_{exposure:g}s", {"exposure_s": exposure}))
    for dark in (0.2, 2.0, 20.0):
        perturbation_specs.append((f"dark_{dark:g}_per_s", {"dark_rate_counts_s": dark}))
    for read_noise in (0.0, 1.0, 10.0, 50.0):
        perturbation_specs.append((
            f"read_noise_{read_noise:g}",
            {"read_noise_std_counts": read_noise},
        ))
    for full_well in (1.0e9, 1.0e7, 1.0e6):
        perturbation_specs.append((f"full_well_{full_well:.0e}", {"full_well_counts": full_well}))
    for shift in (-0.1, 0.0, 0.1):
        perturbation_specs.append((
            f"wavelength_shift_{shift:+.1f}nm",
            {"wavelength_shift_nm": shift},
        ))
    for tilt in (-0.2, 0.0, 0.2):
        perturbation_specs.append((f"response_tilt_{tilt:+.1f}", {"response_tilt": tilt}))
    for label, kwargs in perturbation_specs:
        instrument, pixels, spacing = _build_instrument(band[0], band[1], 0.5, 2.0, **kwargs)
        shift = kwargs.get("wavelength_shift_nm")
        active_spectra = shifted_spectra.get(shift, spectra)
        counts, sampled = _simulate_counts(
            active_spectra["wavelength_m"], active_spectra["base"], instrument,
        )
        te_plus, _ = _simulate_counts(
            active_spectra["wavelength_m"], active_spectra["te_plus"], instrument,
        )
        te_minus, _ = _simulate_counts(
            active_spectra["wavelength_m"], active_spectra["te_minus"], instrument,
        )
        ne_plus, _ = _simulate_counts(
            active_spectra["wavelength_m"], active_spectra["ne_plus"], instrument,
        )
        ne_minus, _ = _simulate_counts(
            active_spectra["wavelength_m"], active_spectra["ne_minus"], instrument,
        )
        jacobian = np.column_stack((
            (te_plus - te_minus) / (2.0 * RELATIVE_STEP),
            (ne_plus - ne_minus) / (2.0 * RELATIVE_STEP),
        ))
        metrics = _information_metrics(counts, jacobian)
        perturbation_rows.append({
            "perturbation": label,
            "pixel_count": pixels,
            "mean_spacing_nm": spacing,
            "expected_counts_sum": float(np.sum(counts)),
            "expected_counts_peak": float(np.max(counts)),
            "saturated_pixel_count": int(np.count_nonzero(
                sampled >= kwargs.get("full_well_counts", 1.0e9)
            )),
            "target_is_saturated_fraction": (
                float(np.mean(base_counts >= kwargs.get("full_well_counts", 1.0e9)))
                if kwargs.get("full_well_counts") is not None else 0.0
            ),
            **metrics,
        })
    write_csv_artifact(output_dir / "perturbation_sensitivity.csv", perturbation_rows)
    elapsed = time.perf_counter() - started
    summary = {
        "milestone": "ATM-06",
        "run_id": run_id,
        "output_root": str(output_dir.relative_to(ROOT)),
        "evidence_level": "E3",
        "design_grid_rows": len(design_rows),
        "design_feasible_rows": sum(row["feasible_pixel_budget"] for row in design_rows),
        "representative_instrument_count": len(scan_rows),
        "representative_pairs": [[a, b] for a, b in REPRESENTATIVE_PAIRS],
        "information_rows": scan_rows,
        "perturbation_rows": perturbation_rows,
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
        "max_pixel_budget": MAX_PIXELS,
        "evidence_level": "E3",
    })
    print(json.dumps({
        "milestone": "ATM-06",
        "run_id": run_id,
        "output_root": str(output_dir.relative_to(ROOT)),
        "design_grid_rows": len(design_rows),
        "representative_count": len(scan_rows),
        "perturbation_count": len(perturbation_rows),
        "total_elapsed_s": elapsed,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

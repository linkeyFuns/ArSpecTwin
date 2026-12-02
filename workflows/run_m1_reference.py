"""Generate the deterministic, assumption-only M1 reference artifact."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from arspectwin import __version__
from arspectwin.atomic import (
    file_sha256,
    load_atomic_snapshot,
    load_line_selection,
    match_line_selection,
)
from arspectwin.instrument import (
    load_general_spectrometer_config,
    simulate_general_spectrometer,
)
from arspectwin.spectra import atomic_m1_spectrum


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    atomic_path = (
        root / "data" / "processed" / "ar_i_4p4s_650_950_nist_asd_5.12_20260911.yaml"
    )
    selection_path = root / "configs" / "models" / "ar_i_m0_line_selection_v0.1.0.yaml"
    instrument_path = root / "configs" / "instruments" / "generic_silicon_oes_v1.yaml"
    output_path = root / "data" / "processed" / "m1_reference_v0.1.0.npz"
    metadata_path = root / "data" / "processed" / "m1_reference_v0.1.0.json"
    report_path = root / "reports" / "m1_reference_v0.1.0.md"
    for path in (output_path, metadata_path, report_path):
        if path.exists():
            raise FileExistsError(f"refusing to overwrite existing artifact: {path}")

    loaded_atomic = load_atomic_snapshot(atomic_path)
    selection = load_line_selection(selection_path)
    transitions = match_line_selection(loaded_atomic.snapshot, selection)
    loaded_instrument = load_general_spectrometer_config(instrument_path)
    wavelength_m = np.linspace(200e-9, 1100e-9, 45_001)

    assumptions = {
        "excitation_temperature_eV": 1.5,
        "total_upper_column_density_m2": 1.0e10,
        "intrinsic_gaussian_sigma_nm": 0.02,
        "intrinsic_lorentz_hwhm_nm": 0.0,
        "stochastic_detector": False,
    }
    intrinsic = atomic_m1_spectrum(
        loaded_atomic.snapshot,
        transitions,
        wavelength_m,
        total_upper_column_density_m2=assumptions["total_upper_column_density_m2"],
        excitation_temperature_eV=assumptions["excitation_temperature_eV"],
        gaussian_sigma_m=assumptions["intrinsic_gaussian_sigma_nm"] * 1e-9,
        lorentz_hwhm_m=assumptions["intrinsic_lorentz_hwhm_nm"] * 1e-9,
    )
    observation = simulate_general_spectrometer(
        intrinsic.wavelength_m,
        intrinsic.spectral_density_W_m2_sr_m,
        loaded_instrument.model,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        output_path,
        wavelength_m=intrinsic.wavelength_m,
        intrinsic_spectral_density_W_m2_sr_m=intrinsic.spectral_density_W_m2_sr_m,
        pixel_centers_m=observation.pixel_centers_m,
        expected_linear_counts=observation.expected_linear_counts,
        detector_counts=observation.counts,
        saturated_mask=observation.saturated_mask,
        bad_pixel_mask=observation.bad_pixel_mask,
    )
    metadata = {
        "artifact_id": "m1-reference-v0.1.0",
        "scope": "deterministic simulation assumptions; not an experimental accuracy claim",
        "software_version": __version__,
        "atomic_snapshot_id": loaded_atomic.snapshot.snapshot_id,
        "atomic_snapshot_file_sha256": loaded_atomic.file_hash,
        "line_selection_id": selection.selection_id,
        "line_selection_review_status": selection.review_status,
        "instrument_model_id": loaded_instrument.model.model_id,
        "instrument_config_sha256": loaded_instrument.file_hash,
        "assumptions": assumptions,
        "selected_transition_ids": list(intrinsic.transition_ids),
        "upper_level_ids": list(intrinsic.upper_level_ids),
        "saturated_pixel_count": int(np.count_nonzero(observation.saturated_mask)),
        "bad_pixel_count": int(np.count_nonzero(observation.bad_pixel_mask)),
    }
    metadata_path.write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    line_rows = "\n".join(
        "| "
        f"{transition.wavelength_nm:.4f} | {transition.upper_level_id} | "
        f"{radiance:.8e} |"
        for transition, radiance in zip(
            transitions,
            intrinsic.integrated_line_radiance_W_m2_sr,
            strict=True,
        )
    )
    report = f"""# M1 deterministic reference v0.1.0

This artifact verifies the code path from a validated NIST-derived snapshot through an effective
Boltzmann upper-level population, intrinsic line spectrum, generic response/ILSF, pixel integration,
nonlinearity, saturation, and ADC quantization.

It is **not** a calibrated experimental spectrum and makes no electron-temperature or diagnostic
accuracy claim.

## Identity

- Atomic snapshot: `{loaded_atomic.snapshot.snapshot_id}`
- Atomic file: `{loaded_atomic.file_hash}`
- Line selection: `{selection.selection_id}` (`{selection.review_status}`)
- Instrument: `{loaded_instrument.model.model_id}`
- Instrument config: `{loaded_instrument.file_hash}`
- Software: `{__version__}`

## Explicit synthetic assumptions

- Effective excitation temperature: {assumptions['excitation_temperature_eV']} eV
- Total selected-upper-level column density: {assumptions['total_upper_column_density_m2']:.3e} m^-2
- Intrinsic Gaussian sigma: {assumptions['intrinsic_gaussian_sigma_nm']} nm
- Intrinsic Lorentz HWHM: {assumptions['intrinsic_lorentz_hwhm_nm']} nm
- Detector sampling: deterministic expectation
- Saturated pixels: {metadata['saturated_pixel_count']}
- Bad pixels: {metadata['bad_pixel_count']}

## Selected transitions

| Wavelength (air nm) | Upper level ID | Integrated radiance (W m^-2 sr^-1) |
|---:|---|---:|
{line_rows}

Machine-readable arrays are stored outside the release by default at
`data/processed/m1_reference_v0.1.0.npz`; identity metadata are stored beside them as JSON.
"""
    report_path.write_text(report, encoding="utf-8", newline="\n")
    print(report_path)
    print(output_path)
    print(f"maximum expected counts: {np.max(observation.expected_linear_counts):.6g}")
    print(f"saturated pixels: {metadata['saturated_pixel_count']}")
    print(f"array sha256: {file_sha256(output_path)}")


if __name__ == "__main__":
    main()


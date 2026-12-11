"""Produce the first Ar II-only, optically thin reference spectrum."""

from __future__ import annotations

import argparse
import json
import subprocess
from dataclasses import asdict
from pathlib import Path

import numpy as np

from arspectwin.atomic.io import file_sha256
from arspectwin.atomic.manifest import validate_source_manifest
from arspectwin.atomic.nist import snapshot_from_nist_asd_tsv
from arspectwin.schemas import WavelengthKind, WavelengthMedium
from arspectwin.spectra.atomic import atomic_m1_spectrum
from arspectwin.spectra.photon_energy import (
    PhotonEnergyConvention,
    audit_photon_energy_conventions,
    transition_photon_energy_J,
)

_ROOT = Path(__file__).resolve().parents[1]
_SOURCE = Path("data/manifests/ar_ii_broadband_200_1100_v0.1.0.yaml")
_TRANSITION_IDS = ("ar-ii-transition-67d4a3722504", "ar-ii-transition-68dbeb3c7dc7")


def run_reference(output: Path) -> None:
    """Check the source bytes and write the line audit and sampled spectrum to a new directory."""
    verified = validate_source_manifest(_ROOT / _SOURCE, data_root=_ROOT)
    manifest = verified.manifest
    if manifest.species != "Ar II" or manifest.source_access_date is None:
        raise ValueError("expected Ar II and an acquisition date in the source manifest")
    if manifest.source_version is None or len(verified.checked_paths) != 1:
        raise ValueError("expected a versioned single Ar II TSV export")
    snapshot = snapshot_from_nist_asd_tsv(
        verified.checked_paths[0],
        wavelength_min_nm=200.0,
        wavelength_max_nm=1100.0,
        access_date=manifest.source_access_date,
        source_version=manifest.source_version,
        expected_sha256=manifest.artifacts[0].sha256,
        species="Ar II",
    )
    transitions = {transition.transition_id: transition for transition in snapshot.transitions}
    pair = tuple(transitions[transition_id] for transition_id in _TRANSITION_IDS)
    if len({transition.upper_level_id for transition in pair}) != 1:
        raise ValueError("the reference pair must share one upper level")
    if any(
        transition.wavelength_medium != WavelengthMedium.AIR
        or transition.wavelength_kind != WavelengthKind.OBSERVED
        for transition in pair
    ):
        raise ValueError("the reference pair requires observed wavelengths in air")

    # Fixed software experiment. Neither width nor population is an instrument measurement.
    upper_column_m2 = 1.0e12
    excitation_eV = 1.8
    sigma_m = 0.020e-9
    centers_m = np.array([transition.wavelength_nm * 1e-9 for transition in pair])
    unit_window = np.linspace(-8.0, 8.0, 1001)
    windows_m = centers_m[:, None] + sigma_m * unit_window
    wavelength_m = windows_m.ravel()
    convention = PhotonEnergyConvention.LEVEL_ENERGY_DIFFERENCE
    spectrum = atomic_m1_spectrum(
        snapshot,
        pair,
        wavelength_m,
        total_upper_column_density_m2=upper_column_m2,
        excitation_temperature_eV=excitation_eV,
        gaussian_sigma_m=sigma_m,
        lorentz_hwhm_m=0.0,
        photon_energy_convention=convention,
        wavelength_medium=WavelengthMedium.AIR,
    )
    integrated = spectrum.integrated_line_radiance_W_m2_sr
    sampled = spectrum.spectral_density_W_m2_sr_m.reshape(windows_m.shape)
    window_integrals = np.trapezoid(sampled, windows_m, axis=1)
    energies_J = transition_photon_energy_J(snapshot, pair, convention)
    a_values = np.array([transition.einstein_a_s for transition in pair])
    predicted_energy_ratio = integrated[0] / integrated[1]
    branching_energy_ratio = (a_values[0] * energies_J[0]) / (a_values[1] * energies_J[1])
    predicted_photon_flux = integrated / energies_J
    predicted_photon_ratio = predicted_photon_flux[0] / predicted_photon_flux[1]
    np.testing.assert_allclose(window_integrals, integrated, rtol=1e-12, atol=0)
    np.testing.assert_allclose(predicted_energy_ratio, branching_energy_ratio, rtol=1e-12, atol=0)
    np.testing.assert_allclose(
        predicted_photon_ratio, a_values[0] / a_values[1], rtol=1e-12, atol=0,
    )

    source_audit = audit_photon_energy_conventions(snapshot)
    checkout_head = subprocess.check_output(
        ["git", "-C", str(_ROOT), "rev-parse", "HEAD"], text=True,
    ).strip()
    source_changes = subprocess.check_output(
        [
            "git", "-C", str(_ROOT), "status", "--porcelain", "--",
            "src/arspectwin", Path(__file__).resolve().relative_to(_ROOT).as_posix(),
        ],
        text=True,
    )
    output.mkdir(parents=True, exist_ok=False)
    spectrum_path = output / "ar-ii-spectrum.npz"
    np.savez_compressed(
        spectrum_path,
        window_wavelength_m=windows_m,
        spectral_density_W_m2_sr_m=sampled,
        transition_ids=np.array(_TRANSITION_IDS),
    )
    report = {
        "schema_version": "ar-ii-reference/1",
        "evidence": "simulation_assumption_only",
        "checkout_head": checkout_head,
        "source_tree_matches_head": not source_changes,
        "reference_script_sha256": file_sha256(Path(__file__)),
        "source_manifest": _SOURCE.as_posix(),
        "source_manifest_sha256": manifest.file_hash,
        "raw_sha256": manifest.artifacts[0].sha256,
        "source_review": manifest.review_status,
        "rights_status": manifest.rights_status,
        "source_snapshot": snapshot.snapshot_id,
        "source_level_count": len(snapshot.levels),
        "source_wavelength_kind_counts": {
            kind.value: sum(
                transition.wavelength_kind == kind for transition in snapshot.transitions
            )
            for kind in WavelengthKind
        },
        "source_photon_energy_audit": source_audit.summary(),
        "pair_wavelength_energy_audit": [
            asdict(row) for row in source_audit.rows if row.transition_id in _TRANSITION_IDS
        ],
        "inputs": {
            "upper_column_m2": upper_column_m2,
            "excitation_temperature_eV": excitation_eV,
            "gaussian_sigma_m": sigma_m,
            "lorentz_hwhm_m": 0.0,
            "wavelength_medium": spectrum.wavelength_medium.value,
            "photon_energy_convention": convention.value,
        },
        "pair_transition_ids": list(_TRANSITION_IDS),
        "wavelength_nm": [transition.wavelength_nm for transition in pair],
        "einstein_a_s": a_values.tolist(),
        "integrated_radiance_W_m2_sr": integrated.tolist(),
        "window_integrals_W_m2_sr": window_integrals.tolist(),
        "energy_ratio_short_over_long": float(predicted_energy_ratio),
        "photon_ratio_short_over_long": float(predicted_photon_ratio),
        "spectrum_file_sha256": file_sha256(spectrum_path),
    }
    (output / "ar-ii-reference.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8", newline="\n",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New local output directory")
    run_reference(parser.parse_args().output)

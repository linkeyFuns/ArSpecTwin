"""Propagate a prescribed optically thin Ar II population through an assumed array detector."""

from __future__ import annotations

import argparse
import json
from math import fsum
from pathlib import Path
from typing import Annotated, Literal

import numpy as np
from pydantic import Field

from arspectwin.atomic.io import file_sha256, read_verified_bytes
from arspectwin.atomic.manifest import validate_source_manifest
from arspectwin.atomic.nist import snapshot_from_nist_asd_tsv
from arspectwin.instrument.config import load_general_spectrometer_config
from arspectwin.instrument.general import simulate_general_spectrometer
from arspectwin.schemas import StrictModel
from arspectwin.spectra.cr import atomic_cr_spectrum
from arspectwin.spectra.photon_energy import PhotonEnergyConvention

_ROOT = Path(__file__).resolve().parents[1]
_ATOMIC_MANIFEST = Path("data/manifests/ar_ii_broadband_200_1100_v0.1.0.yaml")
_INSTRUMENT_CONFIG = Path("configs/instruments/generic_silicon_oes_ilsf_0p25nm_v0.1.0.yaml")
_DENSITY = Annotated[float, Field(strict=True, ge=0.0, allow_inf_nan=False)]
_POSITIVE = Annotated[float, Field(strict=True, gt=0.0, allow_inf_nan=False)]


class PrescribedState(StrictModel):
    """Uniform plasma input for an optically thin Ar I and Ar II inventory audit."""

    schema_version: Literal["ar-ii-prescribed-state/1"]
    case_id: str = Field(min_length=1)
    population_origin: Literal["synthetic_assumption_only", "external_prescribed"]
    source_reference: str = Field(min_length=1)
    total_argon_density_m3: _DENSITY
    neutral_density_m3: _DENSITY
    ion_density_m3: _DENSITY
    electron_density_m3: _DENSITY
    line_of_sight_m: _POSITIVE
    gaussian_sigma_nm: _POSITIVE
    population_by_level_m3: dict[str, _DENSITY] = Field(min_length=1)

    def inventory(self) -> dict[str, float]:
        """Check the partial level inventory and report signed number-density residuals."""
        listed = fsum(self.population_by_level_m3.values())
        if listed > self.ion_density_m3:
            raise ValueError("listed Ar II level populations exceed the supplied ion density")
        return {
            "listed_ion_level_density_m3": listed,
            "unallocated_ion_density_m3": self.ion_density_m3 - listed,
            "argon_nuclei_residual_m3": fsum((
                self.neutral_density_m3, self.ion_density_m3, -self.total_argon_density_m3,
            )),
            "charge_number_residual_m3": self.ion_density_m3 - self.electron_density_m3,
        }


def run_prescribed_state(case_path: Path, output: Path) -> None:
    """Forward supplied populations into deterministic detector expectations."""
    content, case_sha256 = read_verified_bytes(case_path, None)
    state = PrescribedState.model_validate_json(content)
    budget = state.inventory()
    verified = validate_source_manifest(_ROOT / _ATOMIC_MANIFEST, data_root=_ROOT)
    manifest = verified.manifest
    if manifest.species != "Ar II" or manifest.source_access_date is None:
        raise ValueError("the source manifest must identify the Ar II export and access date")
    if manifest.source_version is None or len(verified.checked_paths) != 1:
        raise ValueError("expected a versioned single Ar II export")
    atomic = snapshot_from_nist_asd_tsv(
        verified.checked_paths[0],
        wavelength_min_nm=200.0,
        wavelength_max_nm=1100.0,
        access_date=manifest.source_access_date,
        source_version=manifest.source_version,
        expected_sha256=manifest.artifacts[0].sha256,
        species="Ar II",
    )
    population = state.population_by_level_m3
    if set(population).difference(level.level_id for level in atomic.levels):
        raise ValueError("supplied Ar II populations reference unknown atomic level IDs")
    transitions = tuple(t for t in atomic.transitions if t.upper_level_id in population)
    instrument = load_general_spectrometer_config(_ROOT / _INSTRUMENT_CONFIG)
    edges = instrument.model.pixel_edges_m
    step_m = 0.005e-9
    grid_size = int(np.ceil((edges[-1] - edges[0]) / step_m)) + 1
    wavelength_m = np.linspace(edges[0], edges[-1], grid_size)
    spectrum = atomic_cr_spectrum(
        atomic,
        transitions,
        wavelength_m,
        population_by_level_m3=population,
        line_of_sight_m=state.line_of_sight_m,
        gaussian_sigma_m=state.gaussian_sigma_nm * 1e-9,
        lorentz_hwhm_m=0.0,
        wavelength_medium=instrument.model.wavelength_medium,
        photon_energy_convention=PhotonEnergyConvention.LEVEL_ENERGY_DIFFERENCE,
    )
    line_sum = float(np.sum(spectrum.integrated_line_radiance_W_m2_sr))
    sampled = float(np.trapezoid(spectrum.spectral_density_W_m2_sr_m, wavelength_m))
    if not np.isclose(sampled, line_sum, rtol=1e-8, atol=0.0):
        raise ValueError("sampled spectrum loses line area or needs a finer reference grid")
    detector = simulate_general_spectrometer(
        wavelength_m,
        spectrum.spectral_density_W_m2_sr_m,
        instrument.model,
        wavelength_medium=spectrum.wavelength_medium,
    )
    output.mkdir(parents=True, exist_ok=False)
    array_path = output / "ar-ii-prescribed-detector.npz"
    np.savez_compressed(
        array_path,
        wavelength_m=wavelength_m,
        spectral_density_W_m2_sr_m=spectrum.spectral_density_W_m2_sr_m,
        pixel_edges_m=edges,
        expected_counts=detector.expected_linear_counts,
        saturated_mask=detector.saturated_mask,
    )
    report = {
        "schema_version": "ar-ii-prescribed-detector/1",
        "evidence": "simulation_assumption_only",
        "analysis_code_sha256": file_sha256(Path(__file__)),
        "prescribed_state_sha256": case_sha256,
        "prescribed_state": state.model_dump(mode="json"),
        "inventory": budget,
        "atomic_manifest": _ATOMIC_MANIFEST.as_posix(),
        "atomic_manifest_sha256": manifest.file_hash,
        "raw_sha256": manifest.artifacts[0].sha256,
        "instrument_config": _INSTRUMENT_CONFIG.as_posix(),
        "instrument_config_sha256": instrument.file_hash,
        "wavelength_medium": spectrum.wavelength_medium.value,
        "photon_energy_convention": spectrum.photon_energy_convention.value,
        "max_source_grid_step_nm": step_m * 1e9,
        "transitions": [
            {
                "transition_id": line.transition_id,
                "upper_level_id": line.upper_level_id,
                "source_wavelength_nm": line.wavelength_nm,
                "integrated_radiance_W_m2_sr": float(radiance),
            }
            for line, radiance in zip(
                transitions, spectrum.integrated_line_radiance_W_m2_sr, strict=True,
            )
        ],
        "throughput": detector.spectral_throughput_audit.manifest_record(),
        "saturated_pixel_count": int(np.count_nonzero(detector.saturated_mask)),
        "array_sha256": file_sha256(array_path),
    }
    (output / "ar-ii-prescribed-detector.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n",
        encoding="utf-8", newline="\n",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    parser.add_argument("output", type=Path, help="New local output directory")
    arguments = parser.parse_args()
    run_prescribed_state(arguments.case, arguments.output)

"""Audit local Ar I / Ar II ASD exports and write an optically thin line ledger."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from uuid import uuid4

import numpy as np

from arspectwin.atomic.io import file_sha256, parse_yaml_mapping
from arspectwin.atomic_io import replace_with_retry
from arspectwin.instrument.config import GeneralSpectrometerConfig
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.line_catalog import SpeciesLineLedger, build_species_line_ledger
from arspectwin.simulate.scene import SceneSource, SceneSpec, VacuumCatalogSceneInput, execute_scene
from arspectwin.simulate.vacuum_line_forward import VacuumLineForwardResult
from arspectwin.spectra.photon_energy import PhotonEnergyConvention

_ROOT = Path(__file__).resolve().parents[1]
_MANIFESTS = _ROOT / "data" / "manifests"
_DEFAULT_AR_I = _MANIFESTS / "ar_i_4p4s_650_950_v0.1.0.yaml"
_DEFAULT_AR_II = _MANIFESTS / "ar_ii_broadband_200_1100_v0.1.0.yaml"
_FULL_VACUUM_AR_I = _MANIFESTS / "ar_i_nist_asd_5.12_full_vacuum_20261211.yaml"
_FULL_VACUUM_AR_II = _MANIFESTS / "ar_ii_nist_asd_5.12_full_vacuum_20261211.yaml"
_COLUMNS = (
    "species", "source_row", "wavelength_medium", "wavelength_nm", "wavelength_kind",
    "observed_wavelength_nm", "ritz_wavelength_nm", "observed_uncertainty_nm",
    "ritz_uncertainty_nm", "einstein_a_s", "accuracy_code", "probability_reference",
    "wavelength_reference", "status", "missing_fields", "transition_id",
    "integrated_line_radiance_W_m2_sr",
)


@dataclass(frozen=True)
class _VacuumPrediction:
    result: VacuumLineForwardResult
    instrument_bytes: bytes
    summary: dict[str, object]


def _predict_vacuum(
    ledgers: tuple[SpeciesLineLedger, ...],
    instrument_path: Path,
    gas_temperature_K: float,
    native_only: bool,
) -> _VacuumPrediction:
    raw = instrument_path.read_bytes()
    instrument = GeneralSpectrometerConfig.model_validate(parse_yaml_mapping(raw, "instrument"))
    if instrument.wavelength_medium is not WavelengthMedium.VACUUM:
        raise ValueError("a vacuum-medium spectrometer is required for vacuum line synthesis")
    if not instrument.simulation_assumption_only:
        raise ValueError("line catalog prediction requires a synthetic spectrometer configuration")
    scene = SceneSpec(
        run_id=uuid4().hex[:12], wavelength_medium=WavelengthMedium.VACUUM,
        transfer="optically_thin", observation="array_expected_counts",
        evidence="simulation_assumption_only",
        sources=(
            *(
                SceneSource(role=ledger.species, sha256=ledger.manifest_sha256)
                for ledger in ledgers
            ),
            SceneSource(role="instrument", sha256=hashlib.sha256(raw).hexdigest()),
        ),
    )
    computed = execute_scene(scene, VacuumCatalogSceneInput(
        ledgers=ledgers, instrument=instrument, gas_temperature_K=gas_temperature_K,
        allow_air_rows=native_only,
    )).native
    result = computed.spectrum
    summary = {
        "band_nm": [instrument.wavelength_min_nm, instrument.wavelength_max_nm],
        "wavelength_medium": WavelengthMedium.VACUUM.value,
        "spectral_density_unit": "W m^-2 sr^-1 m^-1",
        "instrument_model_id": instrument.model_id,
        "source_policy": "native_vacuum_subset" if native_only else "vacuum_only_exports",
        "gas_temperature_K": gas_temperature_K,
        "by_species": computed.by_species,
        "source_grid_points": len(result.wavelength_m),
        "analytic_in_band_radiance_W_m2_sr": result.analytic_in_band_radiance_W_m2_sr,
        "source_quadrature_relative_error": result.source_quadrature_relative_error,
        "pixel_count": len(result.detector.pixel_centers_m),
        "saturated_pixel_count": int(np.count_nonzero(result.detector.saturated_mask)),
        "throughput": result.detector.spectral_throughput_audit.manifest_record(),
    }
    return _VacuumPrediction(result, raw, summary)


def _write_vacuum_prediction(
    output_directory: Path, prediction: _VacuumPrediction,
) -> dict[str, object]:
    config_path = output_directory / "instrument.yaml"
    config_path.write_bytes(prediction.instrument_bytes)
    arrays_path = output_directory / "vacuum-spectrum.npz"
    result = prediction.result
    observation = result.detector
    np.savez_compressed(
        arrays_path, wavelength_m=result.wavelength_m,
        spectral_density_W_m2_sr_m=result.spectral_density_W_m2_sr_m,
        pixel_centers_m=observation.pixel_centers_m,
        expected_linear_counts=observation.expected_linear_counts, counts=observation.counts,
        saturated_mask=observation.saturated_mask, bad_pixel_mask=observation.bad_pixel_mask,
    )
    return {
        **prediction.summary,
        "artifacts": {
            path.name: {"sha256": file_sha256(path)} for path in (config_path, arrays_path)
        },
    }


def run_line_catalog(
    output_directory: Path, *,
    excitation_temperature_eV: float,
    neutral_argon_density_m3: float,
    ar_ii_density_m3: float,
    line_of_sight_m: float,
    ar_i_manifest: Path = _DEFAULT_AR_I,
    ar_ii_manifest: Path = _DEFAULT_AR_II,
    source_root: Path = _ROOT,
    vacuum_instrument: Path | None = None,
    gas_temperature_K: float | None = None,
    native_vacuum_only: bool = False,
) -> dict[str, object]:
    """Write a local line ledger and optionally predict a vacuum spectrum and counts."""
    if vacuum_instrument is not None and gas_temperature_K is None:
        raise ValueError("gas temperature is required with a vacuum instrument")
    if vacuum_instrument is None and (gas_temperature_K is not None or native_vacuum_only):
        raise ValueError("gas temperature and native-vacuum selection require a vacuum instrument")
    ledgers = tuple(
        build_species_line_ledger(
            manifest, source_root.resolve(), species, density_m3=density,
            excitation_temperature_eV=excitation_temperature_eV, line_of_sight_m=line_of_sight_m,
        )
        for manifest, species, density in (
            (ar_i_manifest, "Ar I", neutral_argon_density_m3),
            (ar_ii_manifest, "Ar II", ar_ii_density_m3),
        )
    )
    prediction = None
    if vacuum_instrument is not None and gas_temperature_K is not None:
        prediction = _predict_vacuum(
            ledgers, vacuum_instrument, gas_temperature_K, native_vacuum_only,
        )
    output_directory.mkdir(parents=True, exist_ok=False)
    ledger_path = output_directory / "line-catalog.csv"
    with ledger_path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=_COLUMNS, lineterminator="\n")
        writer.writeheader()
        for ledger in ledgers:
            for row in ledger.coverage:
                values = {} if row.position is None else asdict(row.position)
                radiance = None
                if row.transition_id is not None:
                    radiance = ledger.radiance_by_id[row.transition_id]
                status = "calculated"
                if row.position is None:
                    status = "missing_wavelength"
                elif row.transition_id is None:
                    status = "incomplete_transition"
                values.update(
                    species=ledger.species, source_row=row.source_row,
                    wavelength_medium=row.wavelength_medium, status=status,
                    missing_fields=" ".join(row.missing_fields), transition_id=row.transition_id,
                    integrated_line_radiance_W_m2_sr=radiance,
                )
                writer.writerow(values)
    summary: dict[str, object] = {
        "schema_version": "1.0.0",
        "simulation_assumption_only": True,
        "experimental_validation": False,
        "model": "optically_thin_truncated_boltzmann",
        "photon_energy_convention": PhotonEnergyConvention.LEVEL_ENERGY_DIFFERENCE.value,
        "excitation_temperature_eV": excitation_temperature_eV,
        "species_density_m3": {"Ar I": neutral_argon_density_m3, "Ar II": ar_ii_density_m3},
        "line_of_sight_m": line_of_sight_m,
        "coverage": {ledger.species: ledger.summary for ledger in ledgers},
        "artifact": {"path": ledger_path.name, "sha256": file_sha256(ledger_path)},
    }
    if prediction is not None:
        summary["vacuum_prediction"] = _write_vacuum_prediction(output_directory, prediction)
    # Publish the checksum only after the ledger has been closed successfully.
    summary_path = output_directory / "line-catalog.json"
    temporary = summary_path.with_suffix(".json.tmp")
    try:
        temporary.write_text(
            json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n",
        )
        replace_with_retry(temporary, summary_path)
    finally:
        temporary.unlink(missing_ok=True)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_directory", type=Path, help="New local output directory")
    parser.add_argument("--excitation-temperature-ev", type=float, required=True)
    parser.add_argument("--neutral-argon-density-m3", type=float, required=True)
    parser.add_argument("--ar-ii-density-m3", type=float, required=True)
    parser.add_argument("--line-of-sight-m", type=float, required=True)
    parser.add_argument("--ar-i-manifest", type=Path)
    parser.add_argument("--ar-ii-manifest", type=Path)
    parser.add_argument(
        "--full-vacuum", action="store_true",
        help="Use the pinned, unbounded vacuum exports for both charge states",
    )
    parser.add_argument("--source-root", type=Path, default=_ROOT)
    parser.add_argument("--vacuum-instrument", type=Path, help="Synthetic vacuum instrument YAML")
    parser.add_argument("--gas-temperature-k", type=float, help="Doppler gas temperature in kelvin")
    parser.add_argument(
        "--native-vacuum-only", action="store_true",
        help="Predict from native vacuum rows of mixed or partial exports",
    )
    arguments = parser.parse_args()
    if arguments.full_vacuum and (arguments.ar_i_manifest or arguments.ar_ii_manifest):
        parser.error("--full-vacuum selects both manifests and cannot be combined with custom ones")
    default_ar_i, default_ar_ii = (
        (_FULL_VACUUM_AR_I, _FULL_VACUUM_AR_II) if arguments.full_vacuum
        else (_DEFAULT_AR_I, _DEFAULT_AR_II)
    )
    try:
        summary = run_line_catalog(
            arguments.output_directory,
            excitation_temperature_eV=arguments.excitation_temperature_ev,
            neutral_argon_density_m3=arguments.neutral_argon_density_m3,
            ar_ii_density_m3=arguments.ar_ii_density_m3, line_of_sight_m=arguments.line_of_sight_m,
            ar_i_manifest=arguments.ar_i_manifest or default_ar_i,
            ar_ii_manifest=arguments.ar_ii_manifest or default_ar_ii,
            source_root=arguments.source_root,
            vacuum_instrument=arguments.vacuum_instrument,
            gas_temperature_K=arguments.gas_temperature_k,
            native_vacuum_only=arguments.native_vacuum_only,
        )
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(summary, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()

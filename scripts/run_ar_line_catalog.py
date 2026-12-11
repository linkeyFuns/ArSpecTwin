"""Audit local Ar I / Ar II ASD exports and write an optically thin line ledger."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

import numpy as np

from arspectwin.atomic.io import file_sha256, parse_yaml_mapping
from arspectwin.atomic.nist import NistAsdCoverageRow, inspect_nist_asd_tsv
from arspectwin.atomic_io import replace_with_retry
from arspectwin.instrument.config import GeneralSpectrometerConfig
from arspectwin.schemas import AtomicSnapshot, WavelengthMedium
from arspectwin.simulate.broadband_forward import truncated_boltzmann_upper_column_density
from arspectwin.simulate.vacuum_line_forward import (
    VacuumLineForwardResult,
    predict_vacuum_line_spectrum,
)
from arspectwin.spectra.atomic import atomic_m1_line_radiance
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
class _SpeciesLedger:
    species: str
    coverage: tuple[NistAsdCoverageRow, ...]
    radiance_by_id: dict[str, float]
    summary: dict[str, object]


@dataclass(frozen=True)
class _VacuumPrediction:
    result: VacuumLineForwardResult
    instrument_bytes: bytes
    summary: dict[str, object]


def _compute_radiances(
    snapshot: AtomicSnapshot, species: str, *,
    density_m3: float, excitation_temperature_eV: float, line_of_sight_m: float,
) -> dict[str, float]:
    radiances: dict[str, float] = {}
    for medium in WavelengthMedium:
        transitions = tuple(t for t in snapshot.transitions if t.wavelength_medium == medium)
        if not transitions:
            continue
        # Each medium shares the same species partition function from the full snapshot.
        upper_column, _ = truncated_boltzmann_upper_column_density(
            snapshot, transitions, species=species,
            excitation_temperature_eV=excitation_temperature_eV,
            neutral_argon_density_m3=density_m3, line_of_sight_m=line_of_sight_m,
        )
        result = atomic_m1_line_radiance(
            snapshot, transitions, total_upper_column_density_m2=upper_column,
            excitation_temperature_eV=excitation_temperature_eV,
            photon_energy_convention=PhotonEnergyConvention.LEVEL_ENERGY_DIFFERENCE,
        )
        radiances.update(zip(
            result.transition_ids, result.integrated_line_radiance_W_m2_sr.tolist(), strict=True,
        ))
    if any(not math.isfinite(radiance) for radiance in radiances.values()):
        raise ValueError(f"non-finite integrated line radiance for {species}")
    return radiances


def _vacuum_band_counts(
    coverage: tuple[NistAsdCoverageRow, ...],
) -> dict[str, dict[str, int]]:
    counts = {
        label: {"position_rows": 0, "calculated_lines": 0}
        for label in ("below_200_nm", "200_to_1100_nm", "above_1100_nm")
    }
    for row in coverage:
        if row.position is None or row.wavelength_medium is not WavelengthMedium.VACUUM:
            continue
        label = "200_to_1100_nm"
        if row.position.wavelength_nm < 200.0:
            label = "below_200_nm"
        elif row.position.wavelength_nm > 1100.0:
            label = "above_1100_nm"
        counts[label]["position_rows"] += 1
        counts[label]["calculated_lines"] += int(row.transition_id is not None)
    return counts


def _build_ledger(
    manifest_path: Path, source_root: Path, species: str, *,
    density_m3: float, excitation_temperature_eV: float, line_of_sight_m: float,
) -> _SpeciesLedger:
    manifest_bytes = manifest_path.read_bytes()
    manifest = parse_yaml_mapping(manifest_bytes, "NIST source manifest")
    source, raw = manifest.get("source"), manifest.get("raw_artifact")
    if (
        not isinstance(source, dict)
        or not isinstance(raw, dict)
        or source.get("species") != species
    ):
        raise ValueError(f"manifest must describe a NIST ASD export for {species}: {manifest_path}")
    raw_path, expected_sha = raw.get("path"), raw.get("sha256")
    version, access_date = source.get("database_version"), source.get("access_date")
    if not isinstance(raw_path, str) or not isinstance(expected_sha, str):
        raise ValueError(f"manifest requires raw_artifact with path and SHA-256 for {species}")
    if not isinstance(version, str) or not isinstance(access_date, (str, date)):
        raise ValueError(f"manifest requires database version and access date for {species}")
    data_path = (source_root / raw_path).resolve()
    if not data_path.is_relative_to(source_root):
        raise ValueError(f"source path for {species} must stay inside the source root")
    snapshot, coverage = inspect_nist_asd_tsv(
        data_path, species=species, source_version=version,
        access_date=date.fromisoformat(str(access_date)), expected_sha256=expected_sha,
    )
    radiances = {} if snapshot is None else _compute_radiances(
        snapshot, species, density_m3=density_m3,
        excitation_temperature_eV=excitation_temperature_eV, line_of_sight_m=line_of_sight_m,
    )
    by_medium: dict[str, object] = {}
    for medium in WavelengthMedium:
        positions = [
            row.position.wavelength_nm for row in coverage
            if row.wavelength_medium == medium and row.position is not None
        ]
        if positions:
            by_medium[medium.value] = {
                "position_rows": len(positions),
                "position_span_nm": [min(positions), max(positions)],
                "calculated_lines": sum(
                    row.wavelength_medium == medium and row.transition_id is not None
                    for row in coverage
                ),
            }
    summary = {
        "snapshot_id": snapshot.snapshot_id if snapshot is not None else None,
        "source": (
            snapshot.sources[0].model_dump(mode="json") if snapshot is not None else {
                "source_id": f"nist-asd-{version}-{species}-{access_date}",
                "source_version": version,
                "access_date": str(access_date),
                "source_hash": file_sha256(data_path),
                "license_status": "unknown",
            }
        ),
        "manifest_id": manifest.get("manifest_id"),
        "manifest_sha256": "sha256:" + hashlib.sha256(manifest_bytes).hexdigest(),
        "manifest_source_url": source.get("url"),
        "rights_status": source.get("rights_status"),
        "data_rows": len(coverage),
        "rows_with_tabulated_probability_and_position": sum(
            row.position is not None and row.position.einstein_a_s is not None for row in coverage
        ),
        "calculated_lines": len(radiances),
        "missing_wavelength_rows": sum(row.position is None for row in coverage),
        "incomplete_transition_rows": sum(
            row.position is not None and row.transition_id is None for row in coverage
        ),
        "missing_field_counts": dict(Counter(
            field for row in coverage for field in row.missing_fields
        )),
        "by_wavelength_medium": by_medium,
        "by_vacuum_band": (
            _vacuum_band_counts(coverage) if WavelengthMedium.VACUUM.value in by_medium else {}
        ),
    }
    return _SpeciesLedger(species, coverage, radiances, summary)


def _predict_vacuum(
    ledgers: tuple[_SpeciesLedger, ...],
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
    by_species: dict[str, object] = {}
    centres_nm: list[float] = []
    intensities: list[float] = []
    for ledger in ledgers:
        vacuum_positions = []
        excluded_air_positions = 0
        line_radiances = []
        for row in ledger.coverage:
            if row.position is None:
                continue
            if row.wavelength_medium is WavelengthMedium.AIR:
                excluded_air_positions += 1
                continue
            wavelength_nm = row.position.wavelength_nm
            vacuum_positions.append(wavelength_nm)
            if row.transition_id is not None and (
                instrument.wavelength_min_nm <= wavelength_nm <= instrument.wavelength_max_nm
            ):
                radiance = ledger.radiance_by_id[row.transition_id]
                centres_nm.append(wavelength_nm)
                intensities.append(radiance)
                line_radiances.append(radiance)
        if not native_only and (excluded_air_positions or not vacuum_positions):
            raise ValueError(f"{ledger.species} requires a vacuum-only source export")
        by_species[ledger.species] = {
            "vacuum_position_rows": len(vacuum_positions),
            "vacuum_position_span_nm": (
                [min(vacuum_positions), max(vacuum_positions)] if vacuum_positions else None
            ),
            "excluded_air_position_rows": excluded_air_positions,
            "selected_lines": len(line_radiances),
            "selected_line_radiance_W_m2_sr": math.fsum(line_radiances),
        }
    result = predict_vacuum_line_spectrum(
        np.asarray(centres_nm) * 1e-9, np.asarray(intensities),
        gas_temperature_K=gas_temperature_K, instrument=instrument.to_model(),
    )
    summary = {
        "band_nm": [instrument.wavelength_min_nm, instrument.wavelength_max_nm],
        "wavelength_medium": WavelengthMedium.VACUUM.value,
        "spectral_density_unit": "W m^-2 sr^-1 m^-1",
        "instrument_model_id": instrument.model_id,
        "source_policy": "native_vacuum_subset" if native_only else "vacuum_only_exports",
        "gas_temperature_K": gas_temperature_K,
        "by_species": by_species,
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
        _build_ledger(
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

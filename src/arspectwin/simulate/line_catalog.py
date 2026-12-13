"""Hash-bound line coverage and thin line integrals for local NIST ASD exports."""

from __future__ import annotations

import hashlib
import math
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from arspectwin.atomic.io import normalize_sha256, parse_yaml_mapping
from arspectwin.atomic.nist import NistAsdCoverageRow, inspect_nist_asd_tsv
from arspectwin.schemas import AtomicSnapshot, WavelengthMedium
from arspectwin.simulate.broadband_forward import truncated_boltzmann_upper_column_density
from arspectwin.simulate.population import PopulationState
from arspectwin.spectra.atomic import atomic_m1_line_radiance
from arspectwin.spectra.photon_energy import PhotonEnergyConvention


@dataclass(frozen=True)
class SpeciesLineLedger:
    """Audited source rows and the model's radiance and population claims."""

    species: str
    coverage: tuple[NistAsdCoverageRow, ...]
    radiance_by_id: dict[str, float]
    summary: dict[str, object]
    manifest_sha256: str
    vacuum_population: PopulationState | None


@dataclass(frozen=True)
class NistLineSource:
    """Verified table and coverage with the manifest identity used at load time."""

    snapshot: AtomicSnapshot | None
    coverage: tuple[NistAsdCoverageRow, ...]
    manifest_sha256: str
    manifest_id: object
    raw_sha256: str
    version: str
    access_date: date
    url: object
    rights_status: object


def _compute_radiances(
    snapshot: AtomicSnapshot, species: str, *,
    density_m3: float, excitation_temperature_eV: float, line_of_sight_m: float,
) -> tuple[dict[str, float], PopulationState | None]:
    radiances: dict[str, float] = {}
    vacuum_population = None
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
        if medium is WavelengthMedium.VACUUM:
            vacuum_population = PopulationState(
                species=species, role="emission", scope="selected_upper_levels",
                quantity="relative_fraction", level_ids=result.upper_level_ids,
                values=tuple(map(float, result.upper_relative_population)),
                selected_upper_column_density_m2=upper_column, line_of_sight_m=line_of_sight_m,
                model="truncated_boltzmann", state_space_id=snapshot.snapshot_id,
            )
    if any(not math.isfinite(radiance) for radiance in radiances.values()):
        raise ValueError(f"non-finite integrated line radiance for {species}")
    return radiances, vacuum_population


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


def load_nist_line_source(manifest_path: Path, source_root: Path, species: str) -> NistLineSource:
    """Verify the manifest-directed NIST bytes and parse the declared species and version."""
    source_root = source_root.resolve()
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
    as_of = date.fromisoformat(str(access_date))
    snapshot, coverage = inspect_nist_asd_tsv(
        data_path, species=species, source_version=version,
        access_date=as_of, expected_sha256=expected_sha,
    )
    return NistLineSource(
        snapshot, coverage, "sha256:" + hashlib.sha256(manifest_bytes).hexdigest(),
        manifest.get("manifest_id"), normalize_sha256(expected_sha), version, as_of,
        source.get("url"), source.get("rights_status"),
    )


def build_species_line_ledger(
    manifest_path: Path, source_root: Path, species: str, *,
    density_m3: float, excitation_temperature_eV: float, line_of_sight_m: float,
) -> SpeciesLineLedger:
    """Verify a source and preserve incomplete rows alongside computed thin line radiance.

    Density and sight path use SI, excitation temperature uses eV, and line radiance
    is in W m^-2 sr^-1. Invalid bindings raise ValueError before computation.
    """
    source = load_nist_line_source(manifest_path, source_root, species)
    snapshot, coverage = source.snapshot, source.coverage
    radiances, vacuum_population = ({}, None) if snapshot is None else _compute_radiances(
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
    manifest_sha256 = source.manifest_sha256
    summary = {
        "snapshot_id": snapshot.snapshot_id if snapshot is not None else None,
        "source": (
            snapshot.sources[0].model_dump(mode="json") if snapshot is not None else {
                "source_id": f"nist-asd-{source.version}-{species}-{source.access_date}",
                "source_version": source.version,
                "access_date": str(source.access_date),
                "source_hash": source.raw_sha256,
                "license_status": "unknown",
            }
        ),
        "manifest_id": source.manifest_id,
        "manifest_sha256": manifest_sha256,
        "manifest_source_url": source.url,
        "rights_status": source.rights_status,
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
    return SpeciesLineLedger(
        species, coverage, radiances, summary, manifest_sha256, vacuum_population,
    )


@dataclass(frozen=True)
class VacuumCatalogSelection:
    """Calculated line centres (m), radiances (W m^-2 sr^-1) and selection totals."""

    centres_m: NDArray[np.float64]
    radiance_W_m2_sr: NDArray[np.float64]
    by_species: dict[str, object]


def select_vacuum_catalog(
    ledgers: tuple[SpeciesLineLedger, ...], *,
    wavelength_min_nm: float, wavelength_max_nm: float, native_only: bool,
) -> VacuumCatalogSelection:
    """Select calculated native vacuum lines by centre within the instrument band."""
    if not ledgers or len({ledger.species for ledger in ledgers}) != len(ledgers):
        raise ValueError("vacuum selection requires one ledger per represented species")
    by_species: dict[str, object] = {}
    centres_nm: list[float] = []
    intensities: list[float] = []
    for ledger in ledgers:
        vacuum_positions: list[float] = []
        excluded_air_positions = 0
        line_radiances: list[float] = []
        for row in ledger.coverage:
            if row.position is None:
                continue
            if row.wavelength_medium is not WavelengthMedium.VACUUM:
                excluded_air_positions += 1
                continue
            wavelength_nm = row.position.wavelength_nm
            vacuum_positions.append(wavelength_nm)
            if row.transition_id is not None and wavelength_min_nm <= wavelength_nm <= (
                wavelength_max_nm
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
    return VacuumCatalogSelection(
        np.asarray(centres_nm) * 1e-9, np.asarray(intensities), by_species,
    )

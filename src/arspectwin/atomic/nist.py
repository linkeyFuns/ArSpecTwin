"""Parser for tab-separated NIST ASD line exports.

The parser preserves source identity and filters locally because the remote form may return a
broader response than requested. It does not scrape or silently reinterpret missing fields.
"""

from __future__ import annotations

import csv
import hashlib
import io
import math
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import TextIO

import yaml

from arspectwin.atomic.io import read_verified_bytes
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthKind,
    WavelengthMedium,
)

_NUMBER = re.compile(
    r"^[\s=\[\(]*([+-]?(?:(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?"
    r"|(?i:inf(?:inity)?|nan)))"
)


def _number(value: str) -> float | None:
    match = _NUMBER.match(value)
    if match is None:
        return None
    number = float(match.group(1))
    if not math.isfinite(number):
        raise ValueError(f"NIST ASD number must be finite: {value!r}")
    return number


def _degeneracy(value: str, column: str) -> int:
    # Check the original token: float rounding must not hide a fractional weight.
    match = _NUMBER.match(value)
    assert match is not None  # Missing values have already been filtered by _number.
    number = Decimal(match.group(1))
    if not number.is_finite() or number <= 0 or number != number.to_integral_value():
        raise ValueError(f"{column} must be a finite positive integer")
    return int(number)


def _header_medium(header: list[str]) -> WavelengthMedium:
    if len(header) != len(set(header)):
        raise ValueError("duplicate column in NIST ASD header")
    observed_key = header[0]
    if observed_key == "obs_wl_air(nm)":
        medium = WavelengthMedium.AIR
    elif observed_key == "obs_wl_vac(nm)":
        medium = WavelengthMedium.VACUUM
    else:
        raise ValueError(f"unsupported NIST ASD wavelength header: {observed_key!r}")
    ritz_key = observed_key.replace("obs_wl_", "ritz_wl_", 1)
    for prefix, expected in (
        ("obs_wl", observed_key),
        ("ritz_wl", ritz_key),
        ("Ei", "Ei(eV)"),
        ("Ek", "Ek(eV)"),
        ("Aki", "Aki(s^-1)"),
    ):
        if [column for column in header if column.startswith(prefix)] != [expected]:
            raise ValueError(f"unsupported NIST ASD {prefix} header; expected {expected}")
    return medium


def _line_rows(
    stream: TextIO, *, strict_rows: bool = False,
) -> Iterator[tuple[int, str, WavelengthMedium, dict[str, str]]]:
    reader = csv.reader(stream, delimiter="\t")
    header: list[str] | None = None
    medium: WavelengthMedium | None = None
    for row in reader:
        if not row or not any(field.strip() for field in row):
            continue
        if row[0].strip().startswith("obs_wl"):
            header = [field.strip() for field in row]
            medium = _header_medium(header)
            continue
        if header is not None and medium is not None and len(row) >= len(header):
            if strict_rows and any(field.strip() for field in row[len(header) :]):
                raise ValueError(f"unexpected extra fields in NIST ASD row {reader.line_num}")
            record = dict(zip(header, (field.strip() for field in row[: len(header)]), strict=True))
            yield reader.line_num, header[0], medium, record
        elif strict_rows:
            raise ValueError(f"malformed NIST ASD data row {reader.line_num}")


@dataclass(frozen=True)
class NistAsdWavelengthRecord:
    """A source line position, including rows with incomplete transition parameters."""

    source_row: int
    wavelength_medium: WavelengthMedium
    observed_wavelength_nm: float | None
    ritz_wavelength_nm: float | None
    wavelength_nm: float
    wavelength_kind: WavelengthKind
    observed_uncertainty_nm: float | None
    ritz_uncertainty_nm: float | None
    einstein_a_s: float | None
    accuracy_code: str | None
    probability_reference: str | None
    wavelength_reference: str | None


@dataclass(frozen=True)
class NistAsdCoverageRow:
    """A data row in a recognized ASD table, linked to its accepted transition when complete."""

    source_row: int
    wavelength_medium: WavelengthMedium
    position: NistAsdWavelengthRecord | None
    transition_id: str | None
    missing_fields: tuple[str, ...]


def _wavelength_record(
    number: int,
    medium: WavelengthMedium,
    record: dict[str, str],
    observed: float | None,
    ritz: float | None,
) -> NistAsdWavelengthRecord | None:
    position = observed if observed is not None else ritz
    if position is None:
        return None
    if position <= 0:
        raise ValueError(f"NIST ASD row {number} requires a positive line position")
    return NistAsdWavelengthRecord(
        source_row=number,
        wavelength_medium=medium,
        observed_wavelength_nm=observed,
        ritz_wavelength_nm=ritz,
        wavelength_nm=position,
        wavelength_kind=WavelengthKind.OBSERVED if observed is not None else WavelengthKind.RITZ,
        observed_uncertainty_nm=_number(record.get("unc_obs_wl", "")),
        ritz_uncertainty_nm=_number(record.get("unc_ritz_wl", "")),
        einstein_a_s=_number(record.get("Aki(s^-1)", "")),
        accuracy_code=record.get("Acc") or None,
        probability_reference=record.get("tp_ref") or None,
        wavelength_reference=record.get("line_ref") or None,
    )


def read_nist_asd_wavelength_catalog(
    path: str | Path, *, expected_sha256: str | None = None,
) -> tuple[NistAsdWavelengthRecord, ...]:
    """Read positions and source annotations without requiring complete emission data."""
    content, _ = read_verified_bytes(Path(path), expected_sha256)
    records = []
    with io.StringIO(content.decode("utf-8-sig"), newline="") as stream:
        for number, observed_key, medium, record in _line_rows(stream):
            ritz_key = observed_key.replace("obs_wl_", "ritz_wl_", 1)
            observed = _number(record.get(observed_key, ""))
            ritz = _number(record.get(ritz_key, ""))
            position = _wavelength_record(number, medium, record, observed, ritz)
            if position is not None:
                records.append(position)
    if not records:
        raise ValueError("no NIST ASD catalog positions found")
    return tuple(records)


def _add_level(levels: dict[str, AtomicLevel], level: AtomicLevel) -> None:
    previous = levels.get(level.level_id)
    if previous is not None:
        for attribute in ("degeneracy", "configuration", "term", "j_value"):
            if getattr(previous, attribute) != getattr(level, attribute):
                raise ValueError(f"conflicting {attribute} for NIST ASD level ID {level.level_id}")
    levels.setdefault(level.level_id, level)


def _relative_intensity(value: str) -> tuple[float | None, str | None]:
    intensity = _number(value)
    if intensity is None:
        return None, value or None
    match = _NUMBER.match(value)
    assert match is not None
    note = value[match.end() :].strip() or None
    return intensity, note


def _species_slug(species: str) -> str:
    tokens = [part for part in re.split(r"[^A-Za-z0-9]+", species.strip().lower()) if part]
    if not tokens:
        raise ValueError("species must be non-empty")
    return "-".join(tokens)


def _stable_level_id(
    configuration: str,
    term: str,
    j_value: str,
    energy_eV: float,
    *,
    species_slug: str = "ar-i",
) -> str:
    identity = f"{configuration}|{term}|{j_value}|{energy_eV:.12g}"
    suffix = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:12]
    return f"{species_slug}-level-{suffix}"


def _stable_transition_id(
    upper_level_id: str,
    lower_level_id: str,
    wavelength_nm: float,
    *,
    species_slug: str = "ar-i",
) -> str:
    identity = f"{upper_level_id}|{lower_level_id}|{wavelength_nm:.12g}"
    suffix = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:12]
    return f"{species_slug}-transition-{suffix}"


def snapshot_from_nist_asd_tsv(
    path: str | Path,
    *,
    wavelength_min_nm: float,
    wavelength_max_nm: float,
    access_date: date,
    source_version: str = "5.12",
    only_4p_to_4s: bool = False,
    require_observed_wavelength: bool = False,
    expected_sha256: str | None = None,
    species: str = "Ar I",
) -> AtomicSnapshot:
    """Build an atomic snapshot (default Ar I), parsing and verifying the same raw TSV bytes."""

    if (
        not math.isfinite(wavelength_min_nm)
        or not math.isfinite(wavelength_max_nm)
        or wavelength_min_nm <= 0.0
        or wavelength_max_nm <= wavelength_min_nm
    ):
        raise ValueError("wavelength limits must be finite, positive and increasing")
    snapshot = _snapshot_from_nist_asd_tsv(
        path,
        wavelength_range_nm=(wavelength_min_nm, wavelength_max_nm),
        access_date=access_date,
        source_version=source_version,
        only_4p_to_4s=only_4p_to_4s,
        require_observed_wavelength=require_observed_wavelength,
        expected_sha256=expected_sha256,
        species=species,
    )
    assert snapshot is not None
    return snapshot


def inspect_nist_asd_tsv(
    path: str | Path,
    *,
    access_date: date,
    source_version: str,
    expected_sha256: str,
    species: str,
) -> tuple[AtomicSnapshot | None, tuple[NistAsdCoverageRow, ...]]:
    """Verify an export and classify its data rows without applying a wavelength filter."""
    coverage: list[NistAsdCoverageRow] = []
    snapshot = _snapshot_from_nist_asd_tsv(
        path,
        access_date=access_date,
        source_version=source_version,
        expected_sha256=expected_sha256,
        species=species,
        coverage=coverage,
    )
    return snapshot, tuple(coverage)


def _snapshot_from_nist_asd_tsv(
    path: str | Path,
    *,
    wavelength_range_nm: tuple[float, float] | None = None,
    access_date: date,
    source_version: str,
    only_4p_to_4s: bool = False,
    require_observed_wavelength: bool = False,
    expected_sha256: str | None,
    species: str,
    coverage: list[NistAsdCoverageRow] | None = None,
) -> AtomicSnapshot | None:
    species_clean = species.strip()
    if not species_clean:
        raise ValueError("species must be non-empty")
    species_slug = _species_slug(species_clean)
    species_tag = "-".join(species_clean.split())
    file_path = Path(path).resolve()
    content, source_hash = read_verified_bytes(file_path, expected_sha256)
    source_id = f"nist-asd-{source_version}-{species_tag}-{access_date.isoformat()}"
    source = SourceRecord(
        source_id=source_id,
        source_version=source_version,
        access_date=access_date,
        source_hash=source_hash,
        license_status=LicenseStatus.UNKNOWN,
    )
    levels: dict[str, AtomicLevel] = {}
    transitions: list[Transition] = []

    with io.StringIO(content.decode("utf-8-sig"), newline="") as stream:
        for number, observed_key, medium, record in _line_rows(
            stream, strict_rows=coverage is not None
        ):
            ritz_key = observed_key.replace("obs_wl_", "ritz_wl_", 1)
            observed = _number(record.get(observed_key, ""))
            ritz = _number(record.get(ritz_key, ""))
            if require_observed_wavelength and observed is None:
                continue
            selected = observed if observed is not None else ritz
            kind = WavelengthKind.OBSERVED if observed is not None else WavelengthKind.RITZ
            position = None
            if coverage is not None:
                position = _wavelength_record(number, medium, record, observed, ritz)
            if selected is None and coverage is not None:
                coverage.append(NistAsdCoverageRow(number, medium, None, None, ("wavelength",)))
            if selected is None or (
                wavelength_range_nm is not None
                and not wavelength_range_nm[0] <= selected <= wavelength_range_nm[1]
            ):
                continue

            numeric_columns = ("Aki(s^-1)", "Ei(eV)", "Ek(eV)", "g_i", "g_k")
            required_values = tuple(_number(record.get(column, "")) for column in numeric_columns)
            a_value, lower_energy, upper_energy, lower_g, upper_g = required_values
            lower_configuration = record.get("conf_i", "")
            upper_configuration = record.get("conf_k", "")
            lower_term = record.get("term_i", "")
            upper_term = record.get("term_k", "")
            lower_j = record.get("J_i", "")
            upper_j = record.get("J_k", "")
            required_text = (
                lower_configuration,
                upper_configuration,
                lower_term,
                upper_term,
                lower_j,
                upper_j,
            )
            if any(value is None for value in required_values) or not all(required_text):
                if coverage is not None:
                    missing = tuple(
                        column
                        for column, value in zip(numeric_columns, required_values, strict=True)
                        if value is None
                    ) + tuple(
                        column
                        for column, value in zip(
                            ("conf_i", "conf_k", "term_i", "term_k", "J_i", "J_k"),
                            required_text,
                            strict=True,
                        )
                        if not value
                    )
                    coverage.append(NistAsdCoverageRow(number, medium, position, None, missing))
                continue
            assert a_value is not None
            assert lower_energy is not None and upper_energy is not None
            assert lower_g is not None and upper_g is not None
            if only_4p_to_4s and not (
                ".4s" in lower_configuration and ".4p" in upper_configuration
            ):
                continue

            lower_degeneracy = _degeneracy(record["g_i"], "g_i")
            upper_degeneracy = _degeneracy(record["g_k"], "g_k")

            lower_id = _stable_level_id(
                lower_configuration,
                lower_term,
                lower_j,
                lower_energy,
                species_slug=species_slug,
            )
            upper_id = _stable_level_id(
                upper_configuration,
                upper_term,
                upper_j,
                upper_energy,
                species_slug=species_slug,
            )
            _add_level(
                levels,
                AtomicLevel(
                    level_id=lower_id,
                    species=species_clean,
                    display_name=f"{lower_configuration} {lower_term} J={lower_j}",
                    energy_eV=lower_energy,
                    degeneracy=lower_degeneracy,
                    source_id=source_id,
                    configuration=lower_configuration,
                    term=lower_term,
                    j_value=lower_j,
                ),
            )
            _add_level(
                levels,
                AtomicLevel(
                    level_id=upper_id,
                    species=species_clean,
                    display_name=f"{upper_configuration} {upper_term} J={upper_j}",
                    energy_eV=upper_energy,
                    degeneracy=upper_degeneracy,
                    source_id=source_id,
                    configuration=upper_configuration,
                    term=upper_term,
                    j_value=upper_j,
                ),
            )
            intensity, intensity_note = _relative_intensity(record.get("intens", ""))
            transition_id = _stable_transition_id(
                upper_id, lower_id, selected, species_slug=species_slug
            )
            transitions.append(
                Transition(
                    transition_id=transition_id,
                    upper_level_id=upper_id,
                    lower_level_id=lower_id,
                    wavelength_nm=selected,
                    wavelength_medium=medium,
                    wavelength_kind=kind,
                    observed_wavelength_nm=observed,
                    ritz_wavelength_nm=ritz,
                    einstein_a_s=a_value,
                    einstein_a_accuracy_code=record.get("Acc") or None,
                    relative_intensity=intensity,
                    relative_intensity_note=intensity_note,
                    transition_probability_reference=record.get("tp_ref") or None,
                    line_reference=record.get("line_ref") or None,
                    source_id=source_id,
                )
            )
            if coverage is not None:
                coverage.append(NistAsdCoverageRow(number, medium, position, transition_id, ()))

    transitions.sort(key=lambda transition: transition.wavelength_nm)
    if not transitions and coverage is None:
        raise ValueError("no complete NIST ASD transitions matched the requested filters")
    if not transitions:
        return None
    band = "all-wavelengths"
    if wavelength_range_nm is not None:
        lo, hi = wavelength_range_nm
        band = f"{lo:g}-{hi:g}nm"
    return AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id=(
            f"{species_tag}-{band}-"
            f"nist-asd-{source_version}-{access_date.isoformat()}"
        ),
        sources=(source,),
        levels=tuple(sorted(levels.values(), key=lambda level: (level.energy_eV, level.level_id))),
        transitions=tuple(transitions),
    )


def write_atomic_snapshot_yaml(snapshot: AtomicSnapshot, path: str | Path) -> Path:
    """Write a validated snapshot as UTF-8 YAML without overwriting an existing file."""

    output_path = Path(path).resolve()
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite released or existing snapshot: {output_path}")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = snapshot.model_dump(mode="json", exclude_none=True)
    with output_path.open("x", encoding="utf-8", newline="\n") as stream:
        yaml.safe_dump(payload, stream, sort_keys=False, allow_unicode=True)
    return output_path

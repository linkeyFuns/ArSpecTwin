"""Parser for tab-separated NIST ASD line exports.

The parser preserves source identity and filters locally because the remote form may return a
broader response than requested. It does not scrape or silently reinterpret missing fields.
"""

from __future__ import annotations

import csv
import hashlib
import re
from datetime import date
from pathlib import Path

import yaml

from arspectwin.atomic.io import file_sha256
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthKind,
    WavelengthMedium,
)

_NUMBER = re.compile(r"^[\s=\[\(]*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?)")


def _number(value: str) -> float | None:
    match = _NUMBER.match(value)
    return float(match.group(1)) if match else None


def _relative_intensity(value: str) -> tuple[float | None, str | None]:
    intensity = _number(value)
    if intensity is None:
        return None, value or None
    match = _NUMBER.match(value)
    assert match is not None
    note = value[match.end() :].strip() or None
    return intensity, note


def _stable_level_id(configuration: str, term: str, j_value: str, energy_eV: float) -> str:
    identity = f"{configuration}|{term}|{j_value}|{energy_eV:.12g}"
    suffix = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:12]
    return f"ar-i-level-{suffix}"


def _stable_transition_id(
    upper_level_id: str,
    lower_level_id: str,
    wavelength_nm: float,
) -> str:
    identity = f"{upper_level_id}|{lower_level_id}|{wavelength_nm:.12g}"
    suffix = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:12]
    return f"ar-i-transition-{suffix}"


def snapshot_from_nist_asd_tsv(
    path: str | Path,
    *,
    wavelength_min_nm: float,
    wavelength_max_nm: float,
    access_date: date,
    source_version: str = "5.12",
    only_4p_to_4s: bool = False,
    require_observed_wavelength: bool = False,
) -> AtomicSnapshot:
    """Build a validated Ar I snapshot from an official NIST ASD TSV export."""

    if wavelength_min_nm <= 0.0 or wavelength_max_nm <= wavelength_min_nm:
        raise ValueError("wavelength limits must be positive and increasing")
    file_path = Path(path).resolve()
    source_id = f"nist-asd-{source_version}-Ar-I-{access_date.isoformat()}"
    source = SourceRecord(
        source_id=source_id,
        source_version=source_version,
        access_date=access_date,
        source_hash=file_sha256(file_path),
        license_status=LicenseStatus.UNKNOWN,
    )
    levels: dict[str, AtomicLevel] = {}
    transitions: list[Transition] = []
    header: list[str] | None = None
    medium: WavelengthMedium | None = None

    with file_path.open("r", encoding="utf-8-sig", newline="") as stream:
        for row in csv.reader(stream, delimiter="\t"):
            if not row or not any(field.strip() for field in row):
                continue
            first = row[0].strip()
            if first.startswith("obs_wl_"):
                header = [field.strip() for field in row]
                medium = (
                    WavelengthMedium.VACUUM if "_vac(" in first else WavelengthMedium.AIR
                )
                continue
            if header is None or medium is None or len(row) < len(header):
                continue
            record = dict(
                zip(header, (field.strip() for field in row[: len(header)]), strict=True)
            )
            observed_key = f"obs_wl_{medium.value}(nm)"
            ritz_key = f"ritz_wl_{medium.value}(nm)"
            observed = _number(record.get(observed_key, ""))
            ritz = _number(record.get(ritz_key, ""))
            if require_observed_wavelength and observed is None:
                continue
            selected = observed if observed is not None else ritz
            kind = WavelengthKind.OBSERVED if observed is not None else WavelengthKind.RITZ
            if selected is None or not wavelength_min_nm <= selected <= wavelength_max_nm:
                continue

            a_value = _number(record.get("Aki(s^-1)", ""))
            lower_energy = _number(record.get("Ei(eV)", ""))
            upper_energy = _number(record.get("Ek(eV)", ""))
            lower_g = _number(record.get("g_i", ""))
            upper_g = _number(record.get("g_k", ""))
            lower_configuration = record.get("conf_i", "")
            upper_configuration = record.get("conf_k", "")
            lower_term = record.get("term_i", "")
            upper_term = record.get("term_k", "")
            lower_j = record.get("J_i", "")
            upper_j = record.get("J_k", "")
            required_values = (a_value, lower_energy, upper_energy, lower_g, upper_g)
            required_text = (
                lower_configuration,
                upper_configuration,
                lower_term,
                upper_term,
                lower_j,
                upper_j,
            )
            if any(value is None for value in required_values) or not all(required_text):
                continue
            assert a_value is not None
            assert lower_energy is not None and upper_energy is not None
            assert lower_g is not None and upper_g is not None
            if only_4p_to_4s and not (
                ".4s" in lower_configuration and ".4p" in upper_configuration
            ):
                continue

            lower_id = _stable_level_id(
                lower_configuration,
                lower_term,
                lower_j,
                lower_energy,
            )
            upper_id = _stable_level_id(
                upper_configuration,
                upper_term,
                upper_j,
                upper_energy,
            )
            levels.setdefault(
                lower_id,
                AtomicLevel(
                    level_id=lower_id,
                    species="Ar I",
                    display_name=f"{lower_configuration} {lower_term} J={lower_j}",
                    energy_eV=lower_energy,
                    degeneracy=int(lower_g),
                    source_id=source_id,
                    configuration=lower_configuration,
                    term=lower_term,
                    j_value=lower_j,
                ),
            )
            levels.setdefault(
                upper_id,
                AtomicLevel(
                    level_id=upper_id,
                    species="Ar I",
                    display_name=f"{upper_configuration} {upper_term} J={upper_j}",
                    energy_eV=upper_energy,
                    degeneracy=int(upper_g),
                    source_id=source_id,
                    configuration=upper_configuration,
                    term=upper_term,
                    j_value=upper_j,
                ),
            )
            intensity, intensity_note = _relative_intensity(record.get("intens", ""))
            transitions.append(
                Transition(
                    transition_id=_stable_transition_id(upper_id, lower_id, selected),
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

    transitions.sort(key=lambda transition: transition.wavelength_nm)
    if not transitions:
        raise ValueError("no complete NIST ASD transitions matched the requested filters")
    return AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id=(
            f"Ar-I-{wavelength_min_nm:g}-{wavelength_max_nm:g}nm-"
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

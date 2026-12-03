"""Parse LXCat cross-section text without redistributing contributor data."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from enum import StrEnum

import numpy as np

from arspectwin.schemas import AtomicSnapshot


class LXCatCollisionType(StrEnum):
    ELASTIC = "ELASTIC"
    EFFECTIVE = "EFFECTIVE"
    EXCITATION = "EXCITATION"
    IONIZATION = "IONIZATION"
    ATTACHMENT = "ATTACHMENT"


@dataclass(frozen=True)
class LXCatCrossSectionProcess:
    process_id: str
    collision_type: LXCatCollisionType
    target: str
    threshold_eV: float | None
    energy_eV: tuple[float, ...]
    cross_section_m2: tuple[float, ...]
    metadata: dict[str, str]


@dataclass(frozen=True)
class LXCatCrossSectionDataset:
    database_name: str
    processes: tuple[LXCatCrossSectionProcess, ...]


@dataclass(frozen=True)
class MappedGroundExcitation:
    process_id: str
    atomic_level_id: str
    process_group: str
    threshold_eV: float
    energy_eV: tuple[float, ...]
    cross_section_m2: tuple[float, ...]
    lxcat_target: str


def _is_separator(line: str) -> bool:
    stripped = line.strip()
    return len(stripped) >= 5 and set(stripped) == {"-"}


def parse_lxcat_cross_sections(text: str) -> LXCatCrossSectionDataset:
    """Parse the documented block-based LXCat TXT export format."""

    lines = text.splitlines()
    database_lines = [line for line in lines if line.startswith("DATABASE:")]
    if len(database_lines) != 1:
        raise ValueError("expected exactly one LXCat DATABASE header")
    database_name = database_lines[0].split(":", 1)[1].strip()
    if not database_name:
        raise ValueError("LXCat database name must not be empty")
    keywords = {member.value: member for member in LXCatCollisionType}
    processes: list[LXCatCrossSectionProcess] = []
    process_ids: set[str] = set()
    index = 0
    while index < len(lines):
        keyword = lines[index].strip()
        if keyword not in keywords:
            index += 1
            continue
        collision_type = keywords[keyword]
        if index + 2 >= len(lines):
            raise ValueError("truncated LXCat process header")
        target = lines[index + 1].strip()
        if not target:
            raise ValueError("LXCat process target must not be empty")
        threshold: float | None = None
        cursor = index + 2
        if collision_type is not LXCatCollisionType.ATTACHMENT:
            try:
                threshold = float(lines[cursor].split()[0])
            except (IndexError, ValueError) as error:
                raise ValueError("invalid LXCat process threshold/mass ratio") from error
            if not np.isfinite(threshold) or threshold < 0.0:
                raise ValueError(
                    "LXCat process threshold/mass ratio must be finite and non-negative"
                )
            cursor += 1
        metadata: dict[str, str] = {}
        while cursor < len(lines) and not _is_separator(lines[cursor]):
            line = lines[cursor]
            if ":" in line:
                key, value = line.split(":", 1)
                if (
                    key.strip().upper() == "COLUMNS"
                    and re.fullmatch(
                        r"Energy\s*\(eV\)\s*\|\s*Cross\s+section\s*\(m2\)", value.strip()
                    )
                    is None
                ):
                    raise ValueError("LXCat COLUMNS must declare Energy (eV) | Cross section (m2)")
                metadata[key.strip()] = value.strip()
            cursor += 1
        if cursor >= len(lines):
            raise ValueError("LXCat process is missing the opening table separator")
        cursor += 1
        energy: list[float] = []
        cross_section: list[float] = []
        while cursor < len(lines) and not _is_separator(lines[cursor]):
            if lines[cursor].strip() in keywords:
                raise ValueError("LXCat process is missing the closing table separator")
            fields = lines[cursor].split()
            if len(fields) != 2:
                raise ValueError("LXCat cross-section row must contain two numbers")
            energy.append(float(fields[0]))
            cross_section.append(float(fields[1]))
            cursor += 1
        if cursor >= len(lines):
            raise ValueError("LXCat process is missing the closing table separator")
        energy_array = np.asarray(energy, dtype=np.float64)
        sigma_array = np.asarray(cross_section, dtype=np.float64)
        if not np.all(np.isfinite(energy_array)) or not np.all(np.isfinite(sigma_array)):
            raise ValueError("LXCat energies and cross sections must be finite")
        if energy_array.size < 2 or np.any(np.diff(energy_array) <= 0.0):
            raise ValueError("LXCat energy grid must be strictly increasing")
        if np.any(energy_array < 0.0) or np.any(sigma_array < 0.0):
            raise ValueError("LXCat energies and cross sections must be non-negative")
        identity = f"{keyword}|{target}|{threshold}".encode()
        process_id = f"lxcat-{hashlib.sha256(identity).hexdigest()[:16]}"
        if process_id in process_ids:
            raise ValueError(f"duplicate LXCat process_id: {process_id}")
        process_ids.add(process_id)
        processes.append(
            LXCatCrossSectionProcess(
                process_id=process_id,
                collision_type=collision_type,
                target=target,
                threshold_eV=threshold,
                energy_eV=tuple(float(value) for value in energy_array),
                cross_section_m2=tuple(float(value) for value in sigma_array),
                metadata=metadata,
            )
        )
        index = cursor + 1
    if not processes:
        raise ValueError("LXCat export contains no process blocks")
    return LXCatCrossSectionDataset(database_name=database_name, processes=tuple(processes))


def map_ground_excitation_to_atomic_levels(
    dataset: LXCatCrossSectionDataset,
    atomic_snapshot: AtomicSnapshot,
    *,
    tolerance_eV: float,
) -> tuple[MappedGroundExcitation, ...]:
    """Map ground-state excitation thresholds to 4s/4p stable NIST level IDs."""

    if not np.isfinite(tolerance_eV) or tolerance_eV <= 0.0:
        raise ValueError("mapping tolerance must be positive and finite")
    candidates = [
        process
        for process in dataset.processes
        if process.collision_type is LXCatCollisionType.EXCITATION
        and process.threshold_eV is not None
        and "->" in process.target
    ]
    mapped: list[MappedGroundExcitation] = []
    used_process_ids: set[str] = set()

    def energy_difference(process: LXCatCrossSectionProcess, level_energy_eV: float) -> float:
        assert process.threshold_eV is not None
        return abs(process.threshold_eV - level_energy_eV)

    for level in atomic_snapshot.levels:
        configuration = level.configuration or ""
        if ".4s" not in configuration and ".4p" not in configuration:
            continue
        ranked = sorted(candidates, key=lambda process: energy_difference(process, level.energy_eV))
        if not ranked or energy_difference(ranked[0], level.energy_eV) > tolerance_eV:
            raise ValueError(f"no unique LXCat excitation match for atomic level {level.level_id}")
        selected = ranked[0]
        if len(ranked) > 1 and energy_difference(selected, level.energy_eV) == energy_difference(
            ranked[1], level.energy_eV
        ):
            raise ValueError(
                f"no unique LXCat excitation match for atomic level {level.level_id}: "
                "equally near thresholds"
            )
        if selected.process_id in used_process_ids:
            raise ValueError(f"no unique LXCat excitation match for atomic level {level.level_id}")
        used_process_ids.add(selected.process_id)
        group = "electron_ground_to_4s" if ".4s" in configuration else "electron_ground_to_4p"
        assert selected.threshold_eV is not None
        mapped.append(
            MappedGroundExcitation(
                process_id=selected.process_id,
                atomic_level_id=level.level_id,
                process_group=group,
                threshold_eV=selected.threshold_eV,
                energy_eV=selected.energy_eV,
                cross_section_m2=selected.cross_section_m2,
                lxcat_target=selected.target,
            )
        )
    return tuple(mapped)

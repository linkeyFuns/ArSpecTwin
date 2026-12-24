"""Unified normalized data models and adapters for existing local atomic sources."""
# ruff: noqa: E501

from __future__ import annotations

import csv
import importlib
import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np
from scipy.constants import e as ELEMENTARY_CHARGE_C
from scipy.constants import k as BOLTZMANN_J_K

from arspectwin.atomic.adf_parsers import parse_adf07
from arspectwin.atomic.lxcat import parse_lxcat_cross_sections
from arspectwin.atomic.nist import read_nist_asd_wavelength_catalog

from .models import AssetRecord, ParsedSummary
from .registry import sha256_file

KELVIN_TO_EV = float(BOLTZMANN_J_K / ELEMENTARY_CHARGE_C)


@dataclass(frozen=True)
class AtomicLevelData:
    source_id: str
    level_id: str
    species: str
    charge: int
    energy_eV: float | None
    degeneracy: int | None
    configuration: str
    term: str
    j_value: str
    mapping_status: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class RadiativeTransitionData:
    source_id: str
    transition_id: str
    upper_level_id: str
    lower_level_id: str
    wavelength_nm: float | None
    wavelength_medium: str
    einstein_a_s: float | None
    mapping_status: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class CrossSectionData:
    source_id: str
    process_id: str
    species: str
    charge: int
    process: str
    target: str
    threshold_eV: float | None
    energy_grid_eV: tuple[float, ...]
    cross_section_m2: tuple[float, ...]
    source_unit: str
    canonical_unit: str
    conversion_factor_to_si: float
    mapping_status: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class CollisionStrengthData:
    source_id: str
    transition_id: str
    lower_level_index: int
    upper_level_index: int
    lower_state_hint: str
    upper_state_hint: str
    einstein_a_s: float | None
    temperature_grid_K: tuple[float, ...]
    effective_collision_strengths: tuple[float, ...]
    source_unit: str
    canonical_unit: str
    mapping_status: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class RateCoefficientData:
    source_id: str
    process_id: str
    species: str
    initial_charge: int
    final_charge: int
    process: str
    mechanism: str
    selection: int
    temperature_grid_eV: tuple[float, ...]
    rate_coefficients_cm3_s: tuple[float, ...]
    source_unit: str
    canonical_unit: str
    conversion_factor_to_si: float
    mapping_status: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class RecombinationData:
    source_id: str
    process_id: str
    species: str
    from_level: str
    to_level: str
    mechanism: str
    energy_grid_eV: tuple[float, ...]
    quantity: str
    values: tuple[float, ...]
    source_unit: str
    canonical_unit: str
    conversion_factor_to_si: float
    mapping_status: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class EffectiveCoefficientData:
    source_id: str
    block_id: str
    stage: int
    process: str
    log10_density_cm3: tuple[float, ...]
    log10_temperature_eV: tuple[float, ...]
    log10_coefficients_cm3_s: tuple[tuple[float, ...], ...]
    source_unit: str
    canonical_unit: str
    mapping_status: str
    effective_only: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class NormalizedBundle:
    summary: ParsedSummary
    levels: tuple[AtomicLevelData, ...] = ()
    transitions: tuple[RadiativeTransitionData, ...] = ()
    cross_sections: tuple[CrossSectionData, ...] = ()
    collision_strengths: tuple[CollisionStrengthData, ...] = ()
    rate_coefficients: tuple[RateCoefficientData, ...] = ()
    recombinations: tuple[RecombinationData, ...] = ()
    effective_coefficients: tuple[EffectiveCoefficientData, ...] = ()

    def records(self) -> tuple[dict[str, Any], ...]:
        items: list[dict[str, Any]] = []
        for group in (
            self.levels,
            self.transitions,
            self.cross_sections,
            self.collision_strengths,
            self.rate_coefficients,
            self.recombinations,
            self.effective_coefficients,
        ):
            items.extend(item.to_dict() for item in group)
        return tuple(items)


def _research_parser() -> Any:
    return importlib.import_module("scripts.akd_open_adas_research")


def _asset_file_paths(root: Path, asset: AssetRecord) -> list[Path]:
    paths: list[Path] = []
    for item in asset.files:
        path = root / item.path
        if path.is_file():
            paths.append(path)
    return paths


def _nist_bundle(root: Path, asset: AssetRecord) -> NormalizedBundle:
    level_rows: dict[str, AtomicLevelData] = {}
    transition_samples: list[RadiativeTransitionData] = []
    transition_count = 0
    a_count = 0
    for path in _asset_file_paths(root, asset):
        if not path.name.endswith(".tsv"):
            continue
        catalog = read_nist_asd_wavelength_catalog(path)
        transition_count += len(catalog)
        for item in catalog[:12]:
            transition_samples.append(
                RadiativeTransitionData(
                    source_id=asset.asset_id,
                    transition_id=f"nist-row-{item.source_row}",
                    upper_level_id="unmapped_upper",
                    lower_level_id="unmapped_lower",
                    wavelength_nm=item.wavelength_nm,
                    wavelength_medium=item.wavelength_medium.value,
                    einstein_a_s=item.einstein_a_s,
                    mapping_status="raw_catalog_position_only",
                )
            )
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream, delimiter="\t")
            for row in reader:
                lower_conf = str(row.get("conf_i", "")).strip()
                lower_term = str(row.get("term_i", "")).strip()
                lower_j = str(row.get("J_i", "")).strip()
                lower_e = str(row.get("Ei(eV)", "")).strip()
                upper_conf = str(row.get("conf_k", "")).strip()
                upper_term = str(row.get("term_k", "")).strip()
                upper_j = str(row.get("J_k", "")).strip()
                upper_e = str(row.get("Ek(eV)", "")).strip()
                a_text = str(row.get("Aki(s^-1)", "")).strip()
                if a_text:
                    try:
                        if math.isfinite(float(a_text.replace(" ", ""))):
                            a_count += 1
                    except ValueError:
                        pass
                for prefix, conf, term, j_value, energy_text in (
                    ("lo", lower_conf, lower_term, lower_j, lower_e),
                    ("up", upper_conf, upper_term, upper_j, upper_e),
                ):
                    if not (conf or term or j_value):
                        continue
                    key = f"{prefix}|{conf}|{term}|{j_value}|{energy_text}"
                    if key in level_rows:
                        continue
                    try:
                        energy = float(energy_text) if energy_text else None
                    except ValueError:
                        energy = None
                    degeneracy: int | None = None
                    try:
                        if "/" in j_value:
                            numerator, denominator = j_value.split("/", 1)
                            degeneracy = int(round(2.0 * float(numerator) / float(denominator) + 1.0))
                        elif j_value:
                            degeneracy = int(round(2.0 * float(j_value) + 1.0))
                    except (ValueError, ZeroDivisionError):
                        degeneracy = None
                    if len(level_rows) < 24:
                        level_rows[key] = AtomicLevelData(
                            source_id=asset.asset_id,
                            level_id=key,
                            species=asset.species[0] if asset.species else "ArI",
                            charge=asset.charge_states[0] if asset.charge_states else 0,
                            energy_eV=energy,
                            degeneracy=degeneracy,
                            configuration=conf,
                            term=term,
                            j_value=j_value,
                            mapping_status="nist_raw_level_identity",
                        )
        if any(not math.isfinite(item.wavelength_nm) for item in catalog):
            raise ValueError(f"non-finite wavelength in {path.name}")
        if any(item.wavelength_nm <= 0 for item in catalog):
            raise ValueError(f"non-positive wavelength in {path.name}")
    summary = ParsedSummary(
        asset_id=asset.asset_id,
        adapter="nist_asd_tsv",
        source_unit="nm; s^-1; eV",
        canonical_unit="m; s^-1; J",
        conversion_factor_to_si=1.0,
        records=len(level_rows) + transition_count,
        levels=len(level_rows),
        transitions=transition_count,
        processes=0,
        grids={"wavelength_medium": "vacuum_or_air_from_header"},
        mapping_status="unmapped_source_identifiers_preserved",
        notes=(
            f"catalog positions={transition_count}; rows_with_A={a_count}",
            "NIST identities are source labels; manual mapping to CR states is separate",
        ),
    )
    return NormalizedBundle(
        summary=summary,
        levels=tuple(level_rows.values()),
        transitions=tuple(transition_samples),
    )


def _lxcat_bundle(root: Path, asset: AssetRecord) -> NormalizedBundle:
    cross_sections: list[CrossSectionData] = []
    process_count = 0
    total_points = 0
    notes: list[str] = []
    for path in _asset_file_paths(root, asset):
        dataset = parse_lxcat_cross_sections(path.read_text(encoding="utf-8", errors="replace"))
        process_count += len(dataset.processes)
        for process in dataset.processes:
            total_points += len(process.energy_eV)
            if len(cross_sections) < 12:
                cross_sections.append(
                    CrossSectionData(
                        source_id=asset.asset_id,
                        process_id=process.process_id,
                        species="ArI",
                        charge=0,
                        process=process.collision_type.value.lower(),
                        target=process.target,
                        threshold_eV=process.threshold_eV,
                        energy_grid_eV=process.energy_eV[:16],
                        cross_section_m2=process.cross_section_m2[:16],
                        source_unit="eV; m2",
                        canonical_unit="J; m2",
                        conversion_factor_to_si=1.0,
                        mapping_status="raw_target_label_only",
                    )
                )
        notes.append(f"{path.name}: {len(dataset.processes)} blocks, database={dataset.database_name}")
    summary = ParsedSummary(
        asset_id=asset.asset_id,
        adapter="lxcat_txt",
        source_unit="eV; m2",
        canonical_unit="J; m2",
        conversion_factor_to_si=1.0,
        records=process_count,
        levels=0,
        transitions=0,
        processes=process_count,
        grids={"energy_points_total": total_points, "strictly_increasing": True},
        mapping_status="threshold_target_only; no state mapping inferred",
        notes=tuple(notes),
    )
    return NormalizedBundle(summary=summary, cross_sections=tuple(cross_sections))


def _adf04_bundle(root: Path, asset: AssetRecord) -> NormalizedBundle:
    data = _research_parser()
    strengths: list[CollisionStrengthData] = []
    total_transitions = 0
    total_levels = 0
    fields: list[str] = []
    for path in _asset_file_paths(root, asset):
        if path.suffix != ".dat":
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        dataset = data.parse_adf04_research(
            text, filename=path.name, source_sha256=sha256_file(path)
        )
        total_levels += len(dataset.levels)
        total_transitions += len(dataset.transitions)
        fields.append(f"{path.name}: charge={dataset.ion_charge}, ityp={dataset.ityp}")
        for transition in dataset.transitions[:8]:
            strengths.append(
                CollisionStrengthData(
                    source_id=asset.asset_id,
                    transition_id=f"adf04:{path.name}:{transition.upper_index}-{transition.lower_index}",
                    lower_level_index=transition.lower_index,
                    upper_level_index=transition.upper_index,
                    lower_state_hint=f"level_index={transition.lower_index}",
                    upper_state_hint=f"level_index={transition.upper_index}",
                    einstein_a_s=transition.einstein_a_s,
                    temperature_grid_K=tuple(float(v) for v in dataset.temperatures_K),
                    effective_collision_strengths=tuple(float(v) for v in transition.effective_collision_strengths),
                    source_unit="effective_collision_strength (dimensionless); T in K",
                    canonical_unit="Upsilon (dimensionless); T in eV via K*8.617333262e-5",
                    mapping_status="source_level_index_only; no NIST/CR state mapping inferred",
                )
            )
    warnings: list[str] = []
    if any("cllike" in item for item in fields):
        warnings.append("cllike term-resolved ADF04 cannot be split into J-resolved levels")
    if any("ssh42" in item for item in fields):
        warnings.append("ssh42 term-resolved ADF04 requires explicit NIST mapping; J splitting unsupported")
    summary = ParsedSummary(
        asset_id=asset.asset_id,
        adapter="adf04_research",
        source_unit="Upsilon(dimensionless); temperature K; A s^-1",
        canonical_unit="Upsilon(dimensionless); temperature eV",
        conversion_factor_to_si=1.0,
        records=total_levels + total_transitions,
        levels=total_levels,
        transitions=total_transitions,
        processes=0,
        grids={"temperature_K": "per-file native grids", "temperature_eV_factor": KELVIN_TO_EV},
        mapping_status="explicit_source_level_indices_preserved",
        notes=tuple(fields),
        warnings=tuple(warnings),
    )
    return NormalizedBundle(summary=summary, collision_strengths=tuple(strengths))


def _adf07_bundle(root: Path, asset: AssetRecord) -> NormalizedBundle:
    rates: list[RateCoefficientData] = []
    total_reactions = 0
    notes: list[str] = []
    for path in _asset_file_paths(root, asset):
        if path.suffix != ".dat":
            continue
        dataset = parse_adf07(path.read_text(encoding="utf-8", errors="replace"))
        total_reactions += len(dataset.reactions)
        notes.append(f"{path.name}: {len(dataset.reactions)} selection(s); title={dataset.title}")
        for reaction in dataset.reactions:
            if len(rates) < 12:
                rates.append(
                    RateCoefficientData(
                        source_id=asset.asset_id,
                        process_id=f"adf07:{path.name}:sel{reaction.selection}",
                        species=f"{reaction.element} charge+{reaction.initial_charge}",
                        initial_charge=reaction.initial_charge,
                        final_charge=reaction.final_charge,
                        process="ionization" if reaction.final_charge > reaction.initial_charge else "recombination",
                        mechanism="effective_collision_rate",
                        selection=reaction.selection,
                        temperature_grid_eV=tuple(float(v) for v in reaction.temperatures_eV),
                        rate_coefficients_cm3_s=tuple(float(v) for v in reaction.rate_coefficients_cm3_s),
                        source_unit="cm3/s; temperature eV; IP cm^-1",
                        canonical_unit="m3/s; temperature eV; IP eV",
                        conversion_factor_to_si=1e-6,
                        mapping_status="term/stage selection only; unresolved final-state mapping not inferred",
                    )
                )
    summary = ParsedSummary(
        asset_id=asset.asset_id,
        adapter="adf07",
        source_unit="cm3/s; T eV",
        canonical_unit="m3/s; T eV",
        conversion_factor_to_si=1e-6,
        records=total_reactions,
        levels=0,
        transitions=0,
        processes=total_reactions,
        grids={"temperature_eV": "native 0.6-4000 eV grids where present"},
        mapping_status="selection_and_initial_charge_preserved",
        notes=tuple(notes),
    )
    return NormalizedBundle(summary=summary, rate_coefficients=tuple(rates))


def _adf11_bundle(root: Path, asset: AssetRecord) -> NormalizedBundle:
    data = _research_parser()
    effective: list[EffectiveCoefficientData] = []
    blocks_total = 0
    notes: list[str] = []
    for path in _asset_file_paths(root, asset):
        if path.suffix != ".dat":
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        dataset = data.parse_adf11_research(
            text, filename=path.name, source_sha256=sha256_file(path)
        )
        blocks_total += len(dataset.blocks)
        notes.append(f"{path.name}: stages={dataset.stage_min}-{dataset.stage_max}, blocks={len(dataset.blocks)}")
        for block in dataset.blocks[:4]:
            effective.append(
                EffectiveCoefficientData(
                    source_id=asset.asset_id,
                    block_id=f"adf11:{path.name}:stage{block.stage}",
                    stage=int(block.stage),
                    process="effective_recombination" if "acd" in path.name else "effective_ionization",
                    log10_density_cm3=tuple(float(v) for v in dataset.log10_density_cm3),
                    log10_temperature_eV=tuple(float(v) for v in dataset.log10_temperature_eV),
                    log10_coefficients_cm3_s=tuple(tuple(float(v) for v in row) for row in block.log10_coefficients),
                    source_unit="log10 cm3/s; log10 cm^-3; log10 eV",
                    canonical_unit="effective coefficient (log10); kept separate from explicit processes",
                    mapping_status="unresolved charge-stage effective coefficient; no state decomposition",
                )
            )
    summary = ParsedSummary(
        asset_id=asset.asset_id,
        adapter="adf11_research",
        source_unit="log10(cm3/s); log10(cm^-3); log10(eV)",
        canonical_unit="log10 effective coefficients",
        conversion_factor_to_si=None,
        records=blocks_total,
        levels=0,
        transitions=0,
        processes=blocks_total,
        grids={"density_cm3_log10": True, "temperature_eV_log10": True},
        mapping_status="charge_stage_effective_only",
        notes=tuple(notes),
        warnings=(
            "effective coefficients must not be decomposed into state-resolved processes",
        ),
    )
    return NormalizedBundle(summary=summary, effective_coefficients=tuple(effective))


def _nifs_bundle(root: Path, asset: AssetRecord) -> NormalizedBundle:
    rows: list[tuple[float, float]] = []
    for path in _asset_file_paths(root, asset):
        if path.name.endswith(".csv"):
            continue
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        for line in lines:
            parts = line.split()
            if len(parts) == 5:
                try:
                    energy_ev = float(parts[0])
                    sigma_mb = float(parts[2])
                except ValueError:
                    continue
                if energy_ev > 0 and sigma_mb >= 0:
                    rows.append((energy_ev, sigma_mb))
    energies = np.asarray([row[0] for row in rows], dtype=np.float64)
    sigma_m2 = np.asarray([row[1] for row in rows], dtype=np.float64) * 1e-22
    if energies.size > 1 and np.any(np.diff(energies) <= 0):
        raise ValueError("NIFS photoabsorption energies must increase strictly")
    sample = RecombinationData(
        source_id=asset.asset_id,
        process_id="nifs_photoabsorption_total_channel",
        species="ArI",
        from_level="ArI ground",
        to_level="ArII ground manifold (photoabsorption proxy)",
        mechanism="photoionization_proxy_for_radiative_recombination",
        energy_grid_eV=tuple(float(v) for v in energies[:24]),
        quantity="photoabsorption_cross_section",
        values=tuple(float(v) for v in sigma_m2[:24]),
        source_unit="eV; Mb",
        canonical_unit="eV; m2",
        conversion_factor_to_si=1e-22,
        mapping_status="total_channel_only; Milne proxy not state-resolved",
    )
    summary = ParsedSummary(
        asset_id=asset.asset_id,
        adapter="nifs_photoabsorption_table_iii",
        source_unit="eV; Mb",
        canonical_unit="eV; m2",
        conversion_factor_to_si=1e-22,
        records=len(rows),
        levels=0,
        transitions=0,
        processes=1,
        grids={"energy_min_eV": float(energies.min()) if energies.size else None, "energy_max_eV": float(energies.max()) if energies.size else None},
        mapping_status="total_photoabsorption_only",
        notes=("Milne detailed-balance RR coefficient is an approximate total-channel proxy",),
    )
    return NormalizedBundle(summary=summary, recombinations=(sample,))


def _fac_existing_bundle(root: Path, asset: AssetRecord) -> NormalizedBundle:
    files = _asset_file_paths(root, asset)
    levels: list[dict[str, Any]] = []
    blocks: list[dict[str, Any]] = []
    for path in files:
        if path.suffix == ".lev":
            levels = _parse_fac_levels(path)
        elif path.suffix in (".cir", ".cer"):
            blocks = _parse_fac_rate_table(path)
    notes = [
        f"files_present={len(files)}; levels={len(levels)}; rate_blocks={len(blocks)}",
        "FAC level indices and state mapping require explicit NIST mapping",
        "FAC output columns are theory candidate tables; absolute units verified only for explicitly audited paths",
    ]
    transitions = tuple(
        RadiativeTransitionData(
            source_id=asset.asset_id,
            transition_id=f"fac_level_{level['index']}",
            upper_level_id=f"fac_level_{level['index']}",
            lower_level_id="N/A",
            wavelength_nm=None,
            wavelength_medium="not_applicable",
            einstein_a_s=None,
            mapping_status="fac_structure_level",
        )
        for level in levels[:12]
    )
    summary = ParsedSummary(
        asset_id=asset.asset_id,
        adapter="fac_ascii_existing",
        source_unit="eV; FAC rate table columns",
        canonical_unit="eV; candidate rate table",
        conversion_factor_to_si=None,
        records=len(levels) + len(blocks),
        levels=len(levels),
        transitions=len(transitions),
        processes=len(blocks),
        grids={"levels": len(levels), "rate_blocks": len(blocks)},
        mapping_status="source_level_index_preserved",
        notes=tuple(notes),
        warnings=("FAC candidate is unvalidated theory data; not production admitted",),
    )
    return NormalizedBundle(summary=summary, transitions=transitions)


def _parse_fac_levels(path: Path) -> list[dict[str, Any]]:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    levels: list[dict[str, Any]] = []
    started = False
    for line in lines:
        if line.strip().startswith("ILEV"):
            started = True
            continue
        if not started:
            continue
        parts = line.split()
        if len(parts) < 7 or not parts[0].isdigit():
            continue
        try:
            energy = float(parts[2])
            parity_code = int(parts[3])
            two_j = int(parts[5])
        except ValueError:
            continue
        levels.append(
            {
                "index": int(parts[0]),
                "energy_eV": energy,
                "parity": "even" if parity_code == 0 else "odd",
                "two_j": two_j,
                "degeneracy": two_j + 1,
                "configuration": parts[7] if len(parts) > 7 else parts[6],
                "tail": " ".join(parts[8:] if len(parts) > 8 else parts[7:]),
            }
        )
    return levels


def _is_number(token: str) -> bool:
    try:
        float(token)
        return True
    except ValueError:
        return False


def _parse_fac_rate_table(path: Path) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            parts = line.lstrip("#").split()
            if len(parts) >= 6 and all(part.isdigit() for part in parts[:4]) and _is_number(parts[4]):
                current = {
                    "lower_index": int(parts[0]),
                    "lower_two_j": int(parts[1]),
                    "upper_index": int(parts[2]),
                    "upper_two_j": int(parts[3]),
                    "threshold_eV": float(parts[4]),
                    "rows": [],
                }
                blocks.append(current)
            continue
        parts = line.split()
        if current is not None and len(parts) in (3, 5) and all(_is_number(p) for p in parts):
            current["rows"].append([float(p) for p in parts])
    return blocks


def _json_bundle(root: Path, asset: AssetRecord) -> NormalizedBundle:
    levels = 0
    transitions = 0
    processes = 0
    notes: list[str] = []
    for path in _asset_file_paths(root, asset):
        if path.suffix == ".json":
            payload = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(payload, dict):
                snapshot = payload.get("snapshot")
                if isinstance(snapshot, dict):
                    levels += len(snapshot.get("levels", []))
                    transitions += len(snapshot.get("transitions", []))
                    processes += len(payload.get("processes", []))
                    notes.append(f"{path.name}: AtomicKineticDataset snapshot")
                else:
                    notes.append(f"{path.name}: JSON summary parsed")
        elif path.suffix == ".csv":
            with path.open(encoding="utf-8", newline="") as stream:
                row_count = max(0, sum(1 for _ in csv.reader(stream)) - 1)
            if "target_states" in path.name:
                levels += row_count
            elif "transition" in path.name:
                transitions += row_count
            else:
                processes += row_count
            notes.append(f"{path.name}: CSV rows={row_count}")
    summary = ParsedSummary(
        asset_id=asset.asset_id,
        adapter="json_or_derived",
        source_unit="canonical JSON/CSV",
        canonical_unit="canonical JSON/CSV",
        conversion_factor_to_si=None,
        records=levels + transitions + processes or len(notes),
        levels=levels,
        transitions=transitions,
        processes=processes,
        grids={},
        mapping_status="derived_artifact_summary",
        notes=tuple(notes),
    )
    return NormalizedBundle(summary=summary)


def parse_asset(root: Path, asset: AssetRecord) -> NormalizedBundle:
    """Dispatch an asset to its adapter; never silently fabricates missing data."""
    asset_id = asset.asset_id
    paths = _asset_file_paths(root, asset)
    if not paths:
        return NormalizedBundle(
            summary=ParsedSummary(
                asset_id=asset_id,
                adapter="unavailable",
                source_unit="",
                canonical_unit="",
                conversion_factor_to_si=None,
                records=0,
                levels=0,
                transitions=0,
                processes=0,
                grids={},
                mapping_status="missing_files",
                notes=("no files exist on disk; asset not parsed",),
                warnings=("missing local file; no fabricated content",),
            )
        )
    try:
        if "nist_" in asset_id and any(path.suffix == ".tsv" for path in paths):
            return _nist_bundle(root, asset)
        if "lxcat_" in asset_id:
            return _lxcat_bundle(root, asset)
        if "adf04" in asset_id:
            return _adf04_bundle(root, asset)
        if "adf07" in asset_id:
            return _adf07_bundle(root, asset)
        if "adf11" in asset_id:
            return _adf11_bundle(root, asset)
        if asset_id == "nifs_aladdin_ar_ionization":
            from .nifs_adapters import parse_aladdin_bundle

            return parse_aladdin_bundle(root, asset)
        if asset_id == "nifs_ieej_ar_cross_sections":
            from .nifs_adapters import parse_ieej_bundle

            return parse_ieej_bundle(root, asset)
        if "nifs" in asset_id:
            return _nifs_bundle(root, asset)
        if "fac_" in asset_id and any(path.suffix in (".lev", ".cir", ".cer", ".rr") for path in paths):
            return _fac_existing_bundle(root, asset)
        if "fac_" in asset_id and all(path.suffix == ".json" for path in paths):
            return _json_bundle(root, asset)
        if "fac_" in asset_id:
            return _fac_existing_bundle(root, asset)
        return _json_bundle(root, asset)
    except Exception as exc:  # adapter boundary reports failure reason instead of guessing
        return NormalizedBundle(
            summary=ParsedSummary(
                asset_id=asset_id,
                adapter="error",
                source_unit="",
                canonical_unit="",
                conversion_factor_to_si=None,
                records=0,
                levels=0,
                transitions=0,
                processes=0,
                grids={},
                mapping_status="parse_failed",
                notes=(f"parse failure: {type(exc).__name__}: {exc}",),
                warnings=("do not use without fixing adapter/input",),
            )
        )


def active_quality_state(summary: ParsedSummary, asset: AssetRecord) -> str:
    if summary.adapter == "unavailable":
        return "discovered"
    if summary.adapter == "error" or summary.mapping_status == "parse_failed":
        return "rejected_conflict"
    if asset.quality_state == "research_usable" and not summary.warnings:
        return "research_usable"
    if summary.mapping_status == "derived_artifact_summary":
        return "pending_verification"
    return "pending_verification"

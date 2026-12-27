# ruff: noqa: E501
"""Replayable McElroy 2024 Ar II data-product assembly on the unified Data Hub/registry path."""

from __future__ import annotations

import csv
import json
import re
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any

from scipy.constants import c as SPEED_OF_LIGHT
from scipy.constants import h as PLANCK

from arspectwin.atomic.adf_parsers import (
    Adf04FixedDataset,
    Adf04FixedLevel,
    fixed_configuration_key,
    fixed_configuration_parity,
    parse_adf04_fixed_ityp3,
)
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_adapters import adf04_fixed_rate_processes_from_parsed
from arspectwin.atomic.kinetic_data import AtomicKineticDataset, KineticSpecies
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthKind,
    WavelengthMedium,
)

ROOT = Path(__file__).resolve().parents[3]
SOURCE_ASSET_ID = "mcelroy_ar2_2024_correct_bp_3"
SOURCE_RECORD_PATH = ROOT / "docs/MCELROY_2024_AR2_SOURCE_RECORD.json"
MAPPING_SUMMARY_PATH = ROOT / "docs/MCELROY_2024_AR2_MAPPING_AUDIT_SUMMARY.json"
DEFAULT_NIST_TSV = ROOT / "data/raw/nist_asd_ArII_vacuum_20261211.tsv"
MC_SOURCE_ID = "mcelroy-2024-ar2-adf04"
TE_GRID = tuple(round(1.0 + 0.25 * i, 2) for i in range(15))
L_MAP = {0: "S", 1: "P", 2: "D", 3: "F", 4: "G", 5: "H", 6: "I"}
_LS = re.compile(r"^(\d+)([SPDFGHIK])(\*?)$")


def source_record() -> dict[str, Any]:
    payload: dict[str, Any] = json.loads(SOURCE_RECORD_PATH.read_text(encoding="utf-8"))
    return payload


def default_raw_path() -> Path:
    return ROOT / str(source_record()["raw_file"]["local_source_path"])


def require_build_inputs(raw_path: Path | None, base_model_path: Path | None, nist_tsv: Path | None) -> dict[str, Path]:
    """Check all local-only build inputs and report exact missing files plus acquisition route."""
    record = source_record()
    raw = raw_path or ROOT / str(record["raw_file"]["local_source_path"])
    inputs = {
        "raw_mcelroy_dat": raw,
        "m10_base_dataset": base_model_path or Path(""),
        "nist_ar2_tsv": nist_tsv or DEFAULT_NIST_TSV,
    }
    missing = [f"{name}={path} (exists={path.is_file()})" for name, path in inputs.items() if not path.is_file()]
    if missing:
        raise FileNotFoundError(
            "Missing local-only McElroy product build inputs: "
            + "; ".join(missing)
            + ". Raw DAT is author-authorized (DOI 10.1016/j.jqsrt.2024.109080; "
            "restore ar_ii_correct_bp_3.dat from the local authorized archive); "
            "M10 base is local-only (restore via `arspec cr-restore --model-id crv13_m10_explicit_560 --asset-root <root>` "
            "or existing local asset); NIST TSV is the local vacuum snapshot under data/raw/."
        )
    return inputs


def load_parsed_source(raw_path: Path) -> tuple[Adf04FixedDataset, str]:
    record = source_record()
    raw_sha = sha256_file(raw_path)
    expected = str(record["raw_file"]["sha256"])
    if raw_sha != expected:
        raise ValueError(f"McElroy raw SHA-256 mismatch: {raw_sha} != {expected}")
    parsed = parse_adf04_fixed_ityp3(
        raw_path.read_text(encoding="utf-8", errors="replace"),
        filename=raw_path.name, source_sha256=raw_sha,
    )
    return parsed, raw_sha


def _j_frac(text: str) -> float:
    value = str(text).strip()
    if "/" in value:
        num, den = value.split("/", 1)
        return float(num) / float(den)
    return float(value)


def mapping_rows_from_audit(base: AtomicKineticDataset, parsed: Adf04FixedDataset) -> list[dict[str, Any]]:
    """Validate the frozen 45-state identity mapping evidence against base model and raw source levels."""
    payload = json.loads(MAPPING_SUMMARY_PATH.read_text(encoding="utf-8"))
    if payload.get("status") != "PASS_RESEARCH_CANDIDATE" or not all(payload.get("checks", {}).values()):
        raise ValueError("McElroy mapping audit is not passing")
    rows = list(payload["mapping_rows"])
    base_ar2 = {lv.level_id: lv for lv in base.snapshot.levels if lv.species == "ArII"}
    mc_levels = {lv.index: lv for lv in parsed.levels}
    state_ids = {str(row["state_id"]) for row in rows}
    indices = {int(row["mcelroy_index"]) for row in rows}
    if len(rows) != 45 or len(state_ids) != 45 or len(indices) != 45 or state_ids != set(base_ar2):
        raise ValueError("mapping evidence does not cover exactly 45 M10 Ar II states one-to-one")
    for row in rows:
        if row.get("sequence_index_matching_used") is not False:
            raise ValueError("mapping evidence must forbid sequence-only matching")
        sid = str(row["state_id"])
        idx = int(row["mcelroy_index"])
        level = base_ar2[sid]
        mc = mc_levels[idx]
        if fixed_configuration_key(str(level.configuration)) != fixed_configuration_key(str(mc.configuration)):
            raise ValueError(f"mapping configuration mismatch for {sid}")
        if int(level.degeneracy) != int(mc.degeneracy):
            raise ValueError(f"mapping degeneracy mismatch for {sid}")
        if abs(float(level.energy_eV) - float(mc.excitation_energy_eV)) > 1e-4:
            raise ValueError(f"mapping energy mismatch for {sid}")
        if abs(float(row["model_energy_eV"]) - float(level.energy_eV)) > 1e-9:
            raise ValueError(f"mapping evidence model energy mismatch for {sid}")
        if abs(float(row["mcelroy_energy_eV"]) - float(mc.excitation_energy_eV)) > 1e-9:
            raise ValueError(f"mapping evidence McElroy energy mismatch for {sid}")
    return rows


def _mc_source_record(raw_sha: str) -> SourceRecord:
    return SourceRecord(
        source_id=MC_SOURCE_ID,
        source_version="McElroy-2024-ar_ii_correct_bp_3-ADF04-ITYP3",
        access_date=date(2026, 12, 27),
        source_hash=f"sha256:{raw_sha}",
        license_status=LicenseStatus.REVIEWED,
    )


def build_mcelroy45_dataset(
    base: AtomicKineticDataset, parsed: Adf04FixedDataset, mapping_rows: list[dict[str, Any]], raw_sha: str,
) -> AtomicKineticDataset:
    """Assemble the 560-state McElroy45 candidate from M10 base plus verified 45-state mapping."""
    endpoints = {int(row["mcelroy_index"]): str(row["state_id"]) for row in mapping_rows}
    base_ar2 = {lv.level_id: lv for lv in base.snapshot.levels if lv.species == "ArII"}
    mc_processes, conversion_audit = adf04_fixed_rate_processes_from_parsed(
        parsed, endpoints_by_index=endpoints, source_id=MC_SOURCE_ID,
        temperature_grid_eV=TE_GRID, process_id_prefix="mcelroy2024",
        lower_energies_target_eV={idx: float(base_ar2[sid].energy_eV) for idx, sid in endpoints.items()},
        target_degeneracies={idx: int(base_ar2[sid].degeneracy) for idx, sid in endpoints.items()},
    )
    if conversion_audit["converted_pairs"] != 990 or len(mc_processes) != 1980:
        raise ValueError(f"unexpected McElroy45 conversion counts: {conversion_audit}")
    ar2_ids = set(endpoints.values())
    removed = [p for p in base.processes if p.kind in ("excitation", "deexcitation") and p.from_level_id in ar2_ids and p.to_level_id in ar2_ids]
    removed_ids = {p.process_id for p in removed}
    new_processes = [p for p in base.processes if p.process_id not in removed_ids]
    if len(removed) != 1962 or {p.source_id for p in removed} != {"openadas-adf04-ssh42"}:
        raise ValueError("unexpected old internal Ar II process set in base model")
    if any(p.process_id in {q.process_id for q in new_processes} for p in mc_processes):
        raise ValueError("McElroy process id collision")
    new_processes.extend(mc_processes)
    sources = list(base.snapshot.sources)
    if all(s.source_id != MC_SOURCE_ID for s in sources):
        sources.append(_mc_source_record(raw_sha))
    snapshot = base.snapshot.model_copy(update={
        "snapshot_id": str(base.snapshot.snapshot_id) + "-mcelroy2024-ar2-internal-v1.0.0",
        "sources": tuple(sources),
    })
    return base.model_copy(update={"snapshot": snapshot, "processes": tuple(new_processes)})


def _nist_key(config: str, term: str, j_text: str) -> tuple[str, int, str, str, int] | None:
    match = _LS.fullmatch(str(term).strip())
    if match is None:
        return None
    return (
        fixed_configuration_key(str(config)),
        int(match.group(1)),
        fixed_configuration_parity(str(config)),
        match.group(2),
        round(2.0 * _j_frac(j_text)),
    )


def _mc_key(level: Adf04FixedLevel) -> tuple[str, int, str, str, int]:
    return (fixed_configuration_key(level.configuration), level.multiplicity, level.parity, L_MAP[level.orbital_l], level.two_j)


def load_nist_a_transitions(parsed: Adf04FixedDataset, nist_tsv: Path) -> tuple[dict[tuple[int, int], dict[str, Any]], dict[str, Any]]:
    mc_levels = {level.index: level for level in parsed.levels}
    by_key: dict[tuple[str, int, str, str, int], list[Adf04FixedLevel]] = defaultdict(list)
    for level in mc_levels.values():
        by_key[_mc_key(level)].append(level)

    def match_nist_endpoint(config: str, term: str, j_text: str, energy: float) -> Adf04FixedLevel | None:
        """Resolve one NIST endpoint to the unique closest McElroy level within 0.05 eV."""
        level_key = _nist_key(config, term, j_text)
        if level_key is None:
            return None
        pool = by_key.get(level_key, [])
        if not pool:
            return None
        ordered = sorted(pool, key=lambda item: abs(item.excitation_energy_eV - energy))
        best = ordered[0]
        if abs(best.excitation_energy_eV - energy) > 0.05:
            return None
        if len(ordered) > 1:
            second = ordered[1]
            if abs(second.excitation_energy_eV - energy) <= 0.05 and abs(second.excitation_energy_eV - best.excitation_energy_eV) < 1e-6:
                return None
        return best

    max_energy_diff = 0.0
    nist_rows_with_a = 0
    unmatched_endpoint = 0
    conflicting_order = 0
    priority: dict[tuple[int, int], dict[str, Any]] = {}
    with nist_tsv.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            a_text = str(row.get("Aki(s^-1)") or "").strip()
            if not a_text:
                continue
            try:
                a_value = float(a_text)
                lower_e = float(row.get("Ei(eV)") or "")
                upper_e = float(row.get("Ek(eV)") or "")
            except ValueError:
                continue
            if a_value <= 0.0:
                continue
            nist_rows_with_a += 1
            lower = match_nist_endpoint(str(row.get("conf_i") or ""), str(row.get("term_i") or ""), str(row.get("J_i") or ""), lower_e)
            upper = match_nist_endpoint(str(row.get("conf_k") or ""), str(row.get("term_k") or ""), str(row.get("J_k") or ""), upper_e)
            if lower is None or upper is None:
                unmatched_endpoint += 1
                continue
            max_energy_diff = max(max_energy_diff, abs(lower.excitation_energy_eV - lower_e), abs(upper.excitation_energy_eV - upper_e))
            if upper.excitation_energy_eV <= lower.excitation_energy_eV:
                conflicting_order += 1
                continue
            pair = (upper.index, lower.index)
            wl_text = str(row.get("ritz_wl_vac(nm)") or "").strip()
            kind = "ritz"
            if not wl_text:
                wl_text = str(row.get("obs_wl_vac(nm)") or "").strip()
                kind = "observed"
            try:
                wl = float(wl_text)
            except ValueError:
                wl = float(PLANCK * SPEED_OF_LIGHT / ((upper.excitation_energy_eV - lower.excitation_energy_eV) * 1.602176634e-19) * 1e9)
                kind = "ritz"
            if wl <= 0:
                continue
            priority[pair] = {"A": a_value, "wavelength_nm": wl, "wavelength_kind": kind}
    audit = {
        "nist_rows_with_A": nist_rows_with_a,
        "matched_priority_pairs": len(priority),
        "unmatched_endpoint_rows": unmatched_endpoint,
        "conflicting_energy_order_rows": conflicting_order,
        "max_abs_endpoint_energy_difference_eV": max_energy_diff,
    }
    return priority, audit


def build_mcelroy250_internal_dataset(
    base: AtomicKineticDataset,
    parsed: Adf04FixedDataset,
    raw_sha: str,
    nist_tsv: Path = DEFAULT_NIST_TSV,
    *,
    include_zero_gap: bool = False,
) -> tuple[AtomicKineticDataset, dict[str, Any]]:
    """Assemble the fixed-density Ar II internal comparison model (250 levels, no cross-charge)."""
    mc_levels = {level.index: level for level in parsed.levels}
    nist_priority, nist_audit = load_nist_a_transitions(parsed, nist_tsv)
    base_sources = {s.source_id: s for s in base.snapshot.sources}
    nist_source = base_sources.get("nist-radiative")
    if nist_source is None:
        raise ValueError("M10 base source nist-radiative missing")
    levels: list[AtomicLevel] = []
    id_by_idx: dict[int, str] = {}
    for idx in sorted(mc_levels):
        lv = mc_levels[idx]
        lid = f"ArII:MC2024:L{idx:03d}"
        id_by_idx[idx] = lid
        levels.append(AtomicLevel(
            level_id=lid, species="ArII",
            display_name=f"ArII McElroy2024 L{idx:03d} {lv.configuration} {lv.term} J={lv.two_j}/2",
            energy_eV=float(lv.excitation_energy_eV), degeneracy=int(lv.degeneracy),
            source_id=MC_SOURCE_ID, configuration=lv.configuration, term=lv.term, j_value=f"{lv.two_j}/2",
        ))
    collisions, conversion = adf04_fixed_rate_processes_from_parsed(
        parsed, endpoints_by_index=id_by_idx, source_id=MC_SOURCE_ID,
        temperature_grid_eV=TE_GRID, process_id_prefix="mc250",
        lower_energies_target_eV={idx: float(mc_levels[idx].excitation_energy_eV) for idx in mc_levels},
        target_degeneracies={idx: int(mc_levels[idx].degeneracy) for idx in mc_levels},
        include_zero_gap=include_zero_gap,
    )
    expected_pairs = 31125 if include_zero_gap else 31125 - 7
    if conversion["converted_pairs"] != expected_pairs or len(collisions) != 2 * expected_pairs:
        raise ValueError(f"unexpected 250-state collision count: {conversion}")
    transitions: list[Transition] = []
    equal_or_reversed: list[list[int]] = []
    equal_energy_audit: list[dict[str, Any]] = []
    for tr in parsed.transitions:
        lo, up = mc_levels[tr.lower_index], mc_levels[tr.upper_index]
        if up.excitation_energy_eV <= lo.excitation_energy_eV:
            equal_or_reversed.append([tr.upper_index, tr.lower_index])
            equal_energy_audit.append({
                "source_upper_index": tr.upper_index,
                "source_lower_index": tr.lower_index,
                "source_gap_eV": float(up.excitation_energy_eV - lo.excitation_energy_eV),
                "upper_configuration": up.configuration,
                "lower_configuration": lo.configuration,
                "upper_term": up.term,
                "lower_term": lo.term,
                "upper_degeneracy": int(up.degeneracy),
                "lower_degeneracy": int(lo.degeneracy),
                "einstein_a_s": float(tr.einstein_a_s),
                "positive_upsilon_count": sum(1 for value in tr.effective_collision_strengths if value > 0.0),
                "upsilon_min": float(min(tr.effective_collision_strengths)),
                "upsilon_max": float(max(tr.effective_collision_strengths)),
                "physical_interpretation": (
                    "distinct LSJ/config levels with identical tabulated energy; finite Upsilon indicates "
                    "collisional mixing, not a physically forbidden pair; zero-gap detailed balance "
                    "k_deexc/k_exc = g_lower/g_upper is well-defined"
                ),
                "inclusion_status": (
                    "included_explicit_zero_gap_detailed_balance"
                    if include_zero_gap
                    else "excluded_from_solver_dataset_positive_energy_gap_required_by_AtomicKineticDataset_validation_not_interpreted_as_forbidden"
                ),
            })
            continue
        pair = (tr.upper_index, tr.lower_index)
        if pair in nist_priority:
            info = nist_priority[pair]
            kind = WavelengthKind(str(info["wavelength_kind"]))
            transitions.append(Transition(
                transition_id=f"rad:MC250NIST:{up.index:03d}->{lo.index:03d}",
                upper_level_id=id_by_idx[up.index], lower_level_id=id_by_idx[lo.index],
                wavelength_nm=float(info["wavelength_nm"]), wavelength_medium=WavelengthMedium.VACUUM, wavelength_kind=kind,
                observed_wavelength_nm=float(info["wavelength_nm"]) if kind is WavelengthKind.OBSERVED else None,
                ritz_wavelength_nm=float(info["wavelength_nm"]) if kind is WavelengthKind.RITZ else None,
                einstein_a_s=float(info["A"]), source_id="nist-radiative",
                transition_probability_reference="NIST ASD experimental/evaluated A (priority over McElroy theoretical A)",
            ))
        else:
            if tr.einstein_a_s <= 0.0:
                continue
            wavelength = float(PLANCK * SPEED_OF_LIGHT / ((up.excitation_energy_eV - lo.excitation_energy_eV) * 1.602176634e-19) * 1e9)
            transitions.append(Transition(
                transition_id=f"mc2024_rad:{up.index:03d}->{lo.index:03d}",
                upper_level_id=id_by_idx[up.index], lower_level_id=id_by_idx[lo.index],
                wavelength_nm=wavelength, wavelength_medium=WavelengthMedium.VACUUM, wavelength_kind=WavelengthKind.RITZ,
                ritz_wavelength_nm=wavelength, einstein_a_s=float(tr.einstein_a_s), source_id=MC_SOURCE_ID,
                transition_probability_reference="McElroy2024 A" + ("; tiny_A_placeholder_le_1e-20" if tr.einstein_a_s <= 1e-20 else ""),
            ))
    snapshot = AtomicSnapshot(
        schema_version=base.snapshot.schema_version,
        snapshot_id=str(base.snapshot.snapshot_id) + "-mcelroy250-internal-ar2-r2-v1.0.0",
        sources=(nist_source, _mc_source_record(raw_sha)),
        levels=tuple(levels), transitions=tuple(transitions),
    )
    dataset = AtomicKineticDataset(
        schema_version="atomic-kinetics/1", origin="external", snapshot=snapshot,
        species=(KineticSpecies(species_id="ArII", element="Ar", atomic_number=18, charge=1),),
        processes=tuple(collisions), mappings=(), level_metadata=(),
    )
    audit = {
        "conversion": conversion, "nist_priority": nist_audit,
        "equal_or_reversed_radiative_pairs_skipped": len(equal_or_reversed),
        "equal_or_reversed_pairs": equal_or_reversed,
        "equal_energy_collision_audit": equal_energy_audit,
        "level_count": len(levels), "transition_count": len(transitions), "process_count": len(collisions),
    }
    return dataset, audit


def slice_dataset(dataset: AtomicKineticDataset, keep_level_ids: set[str], snapshot_id: str) -> AtomicKineticDataset:
    """Return a common-data-identical subset of levels/transitions/processes without touching values."""
    payload = dataset.model_dump(mode="json")
    payload["snapshot"]["snapshot_id"] = snapshot_id
    payload["snapshot"]["levels"] = [lv for lv in payload["snapshot"]["levels"] if lv["level_id"] in keep_level_ids]
    payload["snapshot"]["transitions"] = [
        tr for tr in payload["snapshot"]["transitions"]
        if tr["upper_level_id"] in keep_level_ids and tr["lower_level_id"] in keep_level_ids
    ]
    payload["processes"] = [
        proc for proc in payload["processes"]
        if proc["from_level_id"] in keep_level_ids and proc["to_level_id"] in keep_level_ids
    ]
    return AtomicKineticDataset.model_validate(payload)


def write_provenance(dataset: AtomicKineticDataset, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["process_id", "from_level_id", "to_level_id", "kind", "recombination_mechanism", "source_id"])
        for process in dataset.processes:
            writer.writerow([
                process.process_id, process.from_level_id, process.to_level_id,
                process.kind, process.recombination_mechanism or "", process.source_id,
            ])

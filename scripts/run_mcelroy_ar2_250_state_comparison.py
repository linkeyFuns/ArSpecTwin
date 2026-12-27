# ruff: noqa: E501
"""McElroy 2024 independent 250-state Ar II internal CR comparison vs 45-state matched internal Ar II block.

This comparison intentionally contains only Ar II internal excitation/deexcitation and
radiative transitions (fixed Ar II density from M10). It does NOT add ionization/recombination
for new states and is NOT promoted to a unified CR candidate while cross-charge connections
for the 205 new states remain uncomputed/unclosed.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import time
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any

from scipy.constants import c as SPEED_OF_LIGHT
from scipy.constants import h as PLANCK

from arspectwin.atomic.adf_parsers import (
    Adf04FixedLevel,
    fixed_configuration_key,
    fixed_configuration_parity,
    parse_adf04_fixed_ityp3,
)
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_adapters import (
    adf04_fixed_rate_processes_from_parsed,
)
from arspectwin.atomic.kinetic_data import AtomicKineticDataset, KineticSpecies
from arspectwin.schemas import AtomicLevel, AtomicSnapshot, LicenseStatus, SourceRecord, Transition
from arspectwin.simulate.cr_metrics import DEFAULT_LOS_M, solve_and_measure
from arspectwin.simulate.cr_model_registry import (
    ROOT as REGISTRY_ROOT,  # noqa: F401
)
from arspectwin.simulate.cr_model_registry import (
    get_model_entry,
    load_registry,
    resolve_model_asset,
)
from scripts.akd_common import new_run_dir, write_json
from scripts.run_crv13_m4_regression import _all_conditions, _read_json

ROOT = Path(__file__).resolve().parents[1]
TRACKED = ROOT / "docs/MCELROY_2024_AR2_250STATE_COMPARISON_SUMMARY.json"
MAPPING_SUMMARY = ROOT / "docs/MCELROY_2024_AR2_MAPPING_AUDIT_SUMMARY.json"
SINGLE_FACTOR_SUMMARY = ROOT / "docs/MCELROY_2024_AR2_SINGLE_FACTOR_SUMMARY.json"
M10_ACCEPTANCE = ROOT / "docs/CRV13_M10_ACCEPTANCE_SUMMARY.json"
NIST_TSV = ROOT / "data/raw/nist_asd_ArII_vacuum_20261211.tsv"
MODEL_ID = "crv13_m10_explicit_560"
MC_SOURCE_ID = "mcelroy-2024-ar2-adf04"
TE_GRID = tuple(round(1.0 + 0.25 * i, 2) for i in range(15))
L_MAP = {0: "S", 1: "P", 2: "D", 3: "F", 4: "G", 5: "H", 6: "I"}
_LS = re.compile(r"^(\d+)([SPDFGHIK])(\*?)$")


def _j_frac(text: str) -> float:
    s = str(text).strip()
    if "/" in s:
        a, b = s.split("/", 1)
        return float(a) / float(b)
    return float(s)


def _nist_key(config: str, term: str, j_text: str) -> tuple[str, int, str, str, int] | None:
    m = _LS.fullmatch(str(term).strip())
    if m is None:
        return None
    return (
        fixed_configuration_key(str(config)),
        int(m.group(1)),
        fixed_configuration_parity(str(config)),
        m.group(2),
        round(2.0 * _j_frac(j_text)),
    )


def _mc_key(level: Adf04FixedLevel) -> tuple[str, int, str, str, int]:
    return (fixed_configuration_key(level.configuration), level.multiplicity, level.parity, L_MAP[level.orbital_l], level.two_j)


def _mc_source_record(raw_sha: str) -> SourceRecord:
    return SourceRecord(
        source_id=MC_SOURCE_ID,
        source_version="McElroy-2024-ar_ii_correct_bp_3-ADF04-ITYP3",
        access_date=date(2026, 12, 27),
        source_hash=f"sha256:{raw_sha}",
        license_status=LicenseStatus.REVIEWED,
    )


def _load_nist_a_transitions(parsed: Any, mc_levels: dict[int, Adf04FixedLevel]) -> tuple[dict[tuple[int, int], dict[str, Any]], dict[str, Any]]:
    by_key: dict[tuple[str, int, str, str, int], list[Adf04FixedLevel]] = defaultdict(list)
    for level in mc_levels.values():
        by_key[_mc_key(level)].append(level)

    def match(config: str, term: str, j_text: str, energy: float) -> Adf04FixedLevel | None:
        key = _nist_key(config, term, j_text)
        if key is None:
            return None
        candidates = sorted(by_key.get(key, []), key=lambda lv: abs(lv.excitation_energy_eV - energy))
        if not candidates or abs(candidates[0].excitation_energy_eV - energy) > 0.05:
            return None
        if (
            len(candidates) > 1
            and abs(candidates[1].excitation_energy_eV - energy) <= 0.05
            and abs(candidates[1].excitation_energy_eV - candidates[0].excitation_energy_eV) < 1e-6
        ):
            return None
        return candidates[0]

    max_energy_diff = 0.0
    nist_rows_with_a = 0
    unmatched_endpoint = 0
    conflicting_order = 0
    priority: dict[tuple[int, int], dict[str, Any]] = {}
    with NIST_TSV.open(encoding="utf-8", newline="") as stream:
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
            lower = match(str(row.get("conf_i") or ""), str(row.get("term_i") or ""), str(row.get("J_i") or ""), lower_e)
            upper = match(str(row.get("conf_k") or ""), str(row.get("term_k") or ""), str(row.get("J_k") or ""), upper_e)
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
            priority[pair] = {"A": a_value, "wavelength_nm": wl, "wavelength_kind": kind, "lower_energy_nist_eV": lower_e, "upper_energy_nist_eV": upper_e}
    audit = {
        "nist_rows_with_A": nist_rows_with_a,
        "matched_priority_pairs": len(priority),
        "unmatched_endpoint_rows": unmatched_endpoint,
        "conflicting_energy_order_rows": conflicting_order,
        "max_abs_endpoint_energy_difference_eV": max_energy_diff,
        "priority_policy": "NIST experimental A retained where both endpoints have unambiguous LSJ/config/parity/J and energy (<=0.05 eV) match to McElroy levels",
    }
    return priority, audit


def _build_internal_dataset(
    *,
    levels: tuple[AtomicLevel, ...],
    transitions: tuple[Transition, ...],
    processes: tuple[Any, ...],
    sources: tuple[SourceRecord, ...],
    snapshot_id: str,
    root_source: AtomicKineticDataset | None = None,
) -> AtomicKineticDataset:
    if root_source is None:
        raise ValueError("root_source required")
    snapshot = AtomicSnapshot(
        schema_version=root_source.snapshot.schema_version,
        snapshot_id=snapshot_id,
        sources=sources,
        levels=levels,
        transitions=transitions,
    )
    return AtomicKineticDataset(
        schema_version="atomic-kinetics/1",
        origin="external",
        snapshot=snapshot,
        species=(KineticSpecies(species_id="ArII", element="Ar", atomic_number=18, charge=1),),
        processes=processes,
        mappings=(),
        level_metadata=(),
    )


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("mcelroy_ar2_250_internal", run_id)
    mapping = _read_json(MAPPING_SUMMARY)
    single = _read_json(SINGLE_FACTOR_SUMMARY)
    acceptance = _read_json(M10_ACCEPTANCE)
    raw_sha = str(mapping["source_sha256"])
    raw_path = ROOT / _read_json(ROOT / "docs/MCELROY_2024_AR2_SOURCE_RECORD.json")["raw_file"]["local_source_path"]
    if sha256_file(raw_path) != raw_sha:
        raise ValueError("McElroy raw SHA mismatch")
    parsed = parse_adf04_fixed_ityp3(raw_path.read_text(encoding="utf-8", errors="replace"), filename=raw_path.name, source_sha256=raw_sha)
    mc_levels = {level.index: level for level in parsed.levels}
    registry = load_registry()
    entry = get_model_entry(registry, MODEL_ID)
    base_path = Path(resolve_model_asset(entry)["path"])
    if sha256_file(base_path) != str(entry["dataset_sha256"]):
        raise ValueError("M10 base model hash mismatch")
    base = AtomicKineticDataset.model_validate_json(base_path.read_text(encoding="utf-8"))
    base_ar2 = {lv.level_id: lv for lv in base.snapshot.levels if lv.species == "ArII"}
    map_rows = mapping["mapping_rows"]
    index_by_state = {str(r["state_id"]): int(r["mcelroy_index"]) for r in map_rows}
    state_by_index = {int(r["mcelroy_index"]): str(r["state_id"]) for r in map_rows}
    nist_priority, nist_audit = _load_nist_a_transitions(parsed, mc_levels)
    base_sources = {s.source_id: s for s in base.snapshot.sources}
    mc_source = _mc_source_record(raw_sha)
    nist_source = base_sources.get("nist-radiative")
    target_source = base_sources.get("akd17-target-states")
    if nist_source is None or target_source is None:
        raise ValueError("M10 base sources missing nist-radiative or akd17-target-states")

    # 250-state internal model: 250 McElroy levels, all 31125 pairs collisions except 7 equal-energy pairs;
    # radiative A: NIST priority where matched, otherwise McElroy A.
    levels250 = []
    id250_by_index: dict[int, str] = {}
    for idx in sorted(mc_levels):
        lv = mc_levels[idx]
        lid = f"ArII:MC2024:L{idx:03d}"
        id250_by_index[idx] = lid
        levels250.append(AtomicLevel(
            level_id=lid, species="ArII",
            display_name=f"ArII McElroy2024 L{idx:03d} {lv.configuration} {lv.term} J={lv.two_j}/2",
            energy_eV=float(lv.excitation_energy_eV), degeneracy=int(lv.degeneracy),
            source_id=MC_SOURCE_ID, configuration=lv.configuration, term=lv.term, j_value=f"{lv.two_j}/2",
        ))
    coll250, conv250 = adf04_fixed_rate_processes_from_parsed(
        parsed, endpoints_by_index=id250_by_index, source_id=MC_SOURCE_ID,
        temperature_grid_eV=TE_GRID, process_id_prefix="mc250",
        lower_energies_target_eV={idx: float(mc_levels[idx].excitation_energy_eV) for idx in mc_levels},
        target_degeneracies={idx: int(mc_levels[idx].degeneracy) for idx in mc_levels},
    )
    if conv250["converted_pairs"] != 31125 - 7 or len(coll250) != 2 * (31125 - 7):
        raise ValueError(f"unexpected 250-state collision count: {conv250}")
    transitions250: list[Transition] = []
    equal_energy_pairs: list[list[int]] = []
    for tr in parsed.transitions:
        lo, up = mc_levels[tr.lower_index], mc_levels[tr.upper_index]
        if up.excitation_energy_eV <= lo.excitation_energy_eV:
            equal_energy_pairs.append([tr.upper_index, tr.lower_index])
            continue
        pair = (tr.upper_index, tr.lower_index)
        if pair in nist_priority:
            info = nist_priority[pair]
            kind = info["wavelength_kind"]
            transitions250.append(Transition(
                transition_id=f"rad:MC250NIST:{up.index:03d}->{lo.index:03d}",
                upper_level_id=id250_by_index[up.index], lower_level_id=id250_by_index[lo.index],
                wavelength_nm=float(info["wavelength_nm"]), wavelength_medium="vacuum", wavelength_kind=kind,
                observed_wavelength_nm=float(info["wavelength_nm"]) if kind == "observed" else None,
                ritz_wavelength_nm=float(info["wavelength_nm"]) if kind == "ritz" else None,
                einstein_a_s=float(info["A"]), source_id="nist-radiative",
                transition_probability_reference="NIST ASD experimental/evaluated A (priority over McElroy theoretical A)",
            ))
        else:
            if tr.einstein_a_s <= 0.0:
                continue
            wavelength = float(PLANCK * SPEED_OF_LIGHT / ((up.excitation_energy_eV - lo.excitation_energy_eV) * 1.602176634e-19) * 1e9)
            tiny = tr.einstein_a_s <= 1.0e-20
            transitions250.append(Transition(
                transition_id=f"mc2024_rad:{up.index:03d}->{lo.index:03d}",
                upper_level_id=id250_by_index[up.index], lower_level_id=id250_by_index[lo.index],
                wavelength_nm=wavelength, wavelength_medium="vacuum", wavelength_kind="ritz",
                ritz_wavelength_nm=wavelength, einstein_a_s=float(tr.einstein_a_s), source_id=MC_SOURCE_ID,
                transition_probability_reference="McElroy2024 A" + ("; tiny_A_placeholder_le_1e-20" if tiny else ""),
            ))
    sources250 = (nist_source, mc_source)
    dataset250 = _build_internal_dataset(
        levels=tuple(levels250), transitions=tuple(transitions250), processes=tuple(coll250),
        sources=sources250, snapshot_id=str(base.snapshot.snapshot_id) + "-mcelroy250-internal-ar2-v1.0.0", root_source=base,
    )
    path250 = out_dir / "M10E20_mcelroy250_internal_dataset.json"
    write_json(path250, dataset250.model_dump(mode="json"))
    # 45-state matched internal model for truncation/cascade comparison (same internal-only construction).
    levels45 = []
    id45_by_index: dict[int, str] = {}
    for row in map_rows:
        sid = str(row["state_id"])
        idx = int(row["mcelroy_index"])
        base_lv = base_ar2[sid]
        id45_by_index[idx] = sid
        levels45.append(base_lv)
    coll45, conv45 = adf04_fixed_rate_processes_from_parsed(
        parsed, endpoints_by_index=id45_by_index, source_id=MC_SOURCE_ID,
        temperature_grid_eV=TE_GRID, process_id_prefix="mc45int",
        lower_energies_target_eV={idx: float(base_ar2[sid].energy_eV) for idx, sid in id45_by_index.items()},
        target_degeneracies={idx: int(base_ar2[sid].degeneracy) for idx, sid in id45_by_index.items()},
    )
    if conv45["converted_pairs"] != 990 or len(coll45) != 1980:
        raise ValueError(f"unexpected 45 internal collision count: {conv45}")
    base_transition_by_pair: dict[tuple[str, str], Transition] = {}
    for tr in base.snapshot.transitions:
        if tr.upper_level_id in base_ar2 and tr.lower_level_id in base_ar2:
            base_transition_by_pair[(tr.upper_level_id, tr.lower_level_id)] = tr
    transitions45: list[Transition] = []
    for tr in parsed.transitions:
        if tr.upper_index not in state_by_index or tr.lower_index not in state_by_index:
            continue
        lo, up = mc_levels[tr.lower_index], mc_levels[tr.upper_index]
        if up.excitation_energy_eV <= lo.excitation_energy_eV:
            continue
        upper_id = state_by_index[tr.upper_index]
        lower_id = state_by_index[tr.lower_index]
        base_tr = base_transition_by_pair.get((upper_id, lower_id))
        if base_tr is not None:
            transitions45.append(base_tr)
        else:
            pair_src = (tr.upper_index, tr.lower_index)
            if pair_src in nist_priority:
                info = nist_priority[pair_src]
                kind = info["wavelength_kind"]
                transitions45.append(Transition(
                    transition_id=f"rad:MC45NIST:{upper_id}->{lower_id}",
                    upper_level_id=upper_id, lower_level_id=lower_id,
                    wavelength_nm=float(info["wavelength_nm"]), wavelength_medium="vacuum", wavelength_kind=kind,
                    observed_wavelength_nm=float(info["wavelength_nm"]) if kind == "observed" else None,
                    ritz_wavelength_nm=float(info["wavelength_nm"]) if kind == "ritz" else None,
                    einstein_a_s=float(info["A"]), source_id="nist-radiative",
                    transition_probability_reference="NIST ASD experimental/evaluated A (priority over McElroy theoretical A)",
                ))
            else:
                if tr.einstein_a_s <= 0.0:
                    continue
                wavelength = float(PLANCK * SPEED_OF_LIGHT / ((float(base_ar2[upper_id].energy_eV) - float(base_ar2[lower_id].energy_eV)) * 1.602176634e-19) * 1e9)
                transitions45.append(Transition(
                    transition_id=f"mc2024_rad:{upper_id}->{lower_id}",
                    upper_level_id=upper_id, lower_level_id=lower_id,
                    wavelength_nm=wavelength, wavelength_medium="vacuum", wavelength_kind="ritz",
                    ritz_wavelength_nm=wavelength, einstein_a_s=float(tr.einstein_a_s), source_id=MC_SOURCE_ID,
                    transition_probability_reference="McElroy2024 A" + ("; tiny_A_placeholder_le_1e-20" if tr.einstein_a_s <= 1e-20 else ""),
                ))
    dataset45 = _build_internal_dataset(
        levels=tuple(levels45), transitions=tuple(transitions45), processes=tuple(coll45),
        sources=(target_source, nist_source, mc_source), snapshot_id=str(base.snapshot.snapshot_id) + "-mcelroy45-internal-ar2-v1.0.0", root_source=base,
    )
    path45 = out_dir / "M10E20_mcelroy45_internal_dataset.json"
    write_json(path45, dataset45.model_dump(mode="json"))
    # Base M10 ArII fractions / ne from completed single-factor and acceptance summaries.
    base_frac_by_cond = {r["condition"]: r["base_fractions"] for r in single["conditions"]}
    m10_ne_by_cond = {r["condition"]: r["next_ne_m3"] for r in acceptance["comparisons"]["M10_vs_M9_explicit_12"]}
    conditions = _all_conditions()
    results: list[dict[str, Any]] = []
    for cond in conditions:
        name = cond["condition"]
        te = float(cond["te_eV"])
        ne = float(cond["ne_m3"]) if cond["mode"] == "fixed_ne" else float(m10_ne_by_cond[name])
        total_ar2 = 1.0e18 * float(base_frac_by_cond[name]["ArII"])
        m45 = solve_and_measure(dataset45, roles={}, mode="fixed_ne", te_eV=te, ne_m3=ne, total_ar_m3=total_ar2, los_m=DEFAULT_LOS_M)
        m250 = solve_and_measure(dataset250, roles={}, mode="fixed_ne", te_eV=te, ne_m3=ne, total_ar_m3=total_ar2, los_m=DEFAULT_LOS_M)
        p45, p250 = m45["populations_m3"], m250["populations_m3"]
        ground45 = float(p45.get("ArII:T01", 0.0)) / total_ar2
        ground250 = float(p250.get("ArII:MC2024:L001", 0.0)) / total_ar2
        matched_changes = []
        for row in map_rows:
            sid = str(row["state_id"])
            mid = f"ArII:MC2024:L{int(row['mcelroy_index']):03d}"
            f45 = float(p45.get(sid, 0.0)) / total_ar2
            f250 = float(p250.get(mid, 0.0)) / total_ar2
            matched_changes.append({"state_id": sid, "mcelroy_index": int(row["mcelroy_index"]), "fraction_45": f45, "fraction_250": f250, "delta_fraction_250_minus_45": f250 - f45, "signed_relative_change": (f250 - f45) / f45 if f45 > 0 else None})
        matched_changes.sort(key=lambda r: abs(r["delta_fraction_250_minus_45"]), reverse=True)
        # shared visible line radiances by McElroy endpoint pair
        def line_map_by_pair(model: AtomicKineticDataset, metrics: dict[str, Any]) -> dict[tuple[int, int], float]:
            idx_by_id = {lv.level_id: int(lv.level_id.split("L")[-1]) if "MC2024:L" in lv.level_id else index_by_state.get(lv.level_id, -1) for lv in model.snapshot.levels}
            tr_by_id = {t.transition_id: t for t in model.snapshot.transitions}
            out = {}
            for tid, rad in metrics.get("visible_line_radiances_W_m2_sr", {}).items():
                tr = tr_by_id.get(tid)
                if tr is None:
                    continue
                upper_idx = idx_by_id.get(tr.upper_level_id, -1)
                lower_idx = idx_by_id.get(tr.lower_level_id, -1)
                if upper_idx >= 0 and lower_idx >= 0:
                    out[(upper_idx, lower_idx)] = float(rad)
            return out

        lines45 = line_map_by_pair(dataset45, m45)
        lines250 = line_map_by_pair(dataset250, m250)
        shared_pairs = sorted(set(lines45) & set(lines250), key=lambda p: -lines45[p])
        line_changes = []
        for pair in shared_pairs:
            r45, r250 = lines45[pair], lines250[pair]
            if r45 > 0:
                line_changes.append({"upper_index": pair[0], "lower_index": pair[1], "radiance_45_W_m2_sr": r45, "radiance_250_W_m2_sr": r250, "signed_relative_change": (r250 - r45) / r45, "abs_relative_change": abs((r250 - r45) / r45)})
        new_only = [(pair, lines250[pair]) for pair in set(lines250) - set(lines45) if lines250[pair] > 0]
        new_only.sort(key=lambda item: -item[1])
        vis45 = float(m45["visible_NIR_300_900_line_sum_W_m2_sr"])
        vis250 = float(m250["visible_NIR_300_900_line_sum_W_m2_sr"])
        key_480_pair = (index_by_state["ArII:T24"], index_by_state["ArII:T08"])
        key_434_pair = (index_by_state["ArII:T27"], index_by_state["ArII:T08"])
        ratio_45_pair = lines45.get(key_480_pair, 0.0) / lines45[key_434_pair] if lines45.get(key_434_pair, 0.0) > 0 else None
        ratio_250_pair = lines250.get(key_480_pair, 0.0) / lines250[key_434_pair] if lines250.get(key_434_pair, 0.0) > 0 else None
        results.append({
            "condition": name, "mode": cond["mode"], "te_eV": te, "ne_m3": ne, "model_total_ar2_m3": total_ar2,
            "solver_acceptance_45": m45.get("solution_acceptance"),
            "solver_acceptance_250": m250.get("solution_acceptance"),
            "ground_fraction_45": ground45, "ground_fraction_250": ground250,
            "excited_fraction_45": 1.0 - ground45, "excited_fraction_250": 1.0 - ground250,
            "excited_fraction_delta_250_minus_45": (1.0 - ground250) - (1.0 - ground45),
            "matched_45_state_max_abs_fraction_delta": max(abs(r["delta_fraction_250_minus_45"]) for r in matched_changes),
            "matched_45_state_top_changes": matched_changes[:10],
            "visible_line_sum_45_W_m2_sr": vis45, "visible_line_sum_250_W_m2_sr": vis250,
            "visible_line_sum_relative_change": (vis250 - vis45) / vis45 if vis45 > 0 else None,
            "full_band_line_sum_relative_change": (float(m250["full_band_line_sum_W_m2_sr"]) - float(m45["full_band_line_sum_W_m2_sr"])) / float(m45["full_band_line_sum_W_m2_sr"]) if float(m45["full_band_line_sum_W_m2_sr"]) > 0 else None,
            "shared_visible_line_count": len(line_changes),
            "shared_visible_line_max_abs_relative_change": max((r["abs_relative_change"] for r in line_changes), default=None),
            "top_shared_visible_line_changes": line_changes[:10],
            "new_only_visible_line_count_250": len(new_only),
            "top_new_only_visible_lines_250": [{"upper_index": p[0], "lower_index": p[1], "radiance_W_m2_sr": r} for p, r in new_only[:8]],
            "key_line_ratio_ArII_480p74_over_434p93_45": ratio_45_pair,
            "key_line_ratio_ArII_480p74_over_434p93_250": ratio_250_pair,
            "key_line_ratio_45_metric_check": m45.get("key_ratio_ArII_480p74_over_434p93"),
            "key_line_ratio_250_metric_note": "computed from shared McElroy-index pairs 30->8 / 33->8 because canonical KEY_LINES transition_ids use M10 ArII:T* level ids and are intentionally absent in the independent 250-state internal dataset",
        })
        print(f"McElroy internal comparison solved {name}", flush=True)
    checks = {
        "base_m10_hash_verified": sha256_file(base_path) == str(entry["dataset_sha256"]),
        "mapping_audit_passed": mapping["status"] == "PASS_RESEARCH_CANDIDATE" and all(mapping["checks"].values()),
        "250_state_level_count": len(dataset250.snapshot.levels) == 250,
        "45_state_level_count": len(dataset45.snapshot.levels) == 45,
        "250_internal_only_no_cross_charge_processes": all(p.kind in ("excitation", "deexcitation") and p.from_level_id.startswith("ArII:MC2024:L") and p.to_level_id.startswith("ArII:MC2024:L") for p in dataset250.processes),
        "45_internal_only_no_cross_charge_processes": all(p.kind in ("excitation", "deexcitation") and p.from_level_id in base_ar2 and p.to_level_id in base_ar2 for p in dataset45.processes),
        "detailed_balance_250_strict": conv250["max_detailed_balance_relative_error"] < 1e-12 and conv250["upsilon_or_bethe_treated_as_cross_section"] is False,
        "detailed_balance_45_strict": conv45["max_detailed_balance_relative_error"] < 1e-12 and conv45["upsilon_or_bethe_treated_as_cross_section"] is False,
        "nist_priority_applied": nist_audit["matched_priority_pairs"] >= 182 and all(not t.transition_id.startswith("rad:MC250NIST") or t.source_id == "nist-radiative" for t in dataset250.snapshot.transitions),
        "transition_counts_positive": len(dataset250.snapshot.transitions) > 0 and len(dataset45.snapshot.transitions) == 990,
        "key_line_ratio_250_computed_by_source_pair": all(
            r["key_line_ratio_ArII_480p74_over_434p93_45"] is not None
            and r["key_line_ratio_ArII_480p74_over_434p93_250"] is not None
            and (
                r["key_line_ratio_45_metric_check"] is None
                or abs(r["key_line_ratio_ArII_480p74_over_434p93_45"] - r["key_line_ratio_45_metric_check"]) <= 1e-12
            )
            for r in results
        ),
        "all_12_conditions_solved": len(results) == 12 and all(r["solver_acceptance_45"]["full_matrix_residual_ok"] and r["solver_acceptance_250"]["full_matrix_residual_ok"] for r in results),
        "cross_charge_closure_not_claimed": True,
        "promotion_decision_not_unified": True,
    }
    summary = {
        "milestone": "McElroy 2024 independent 250-state Ar II internal CR comparison vs 45-state matched internal Ar II block (internal-only, cross-charge unclosed)",
        "date": "2026-12-27", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "base_model": {"model_id": MODEL_ID, "dataset_sha256": entry["dataset_sha256"]},
        "source": {"asset_id": "mcelroy_ar2_2024_correct_bp_3", "raw_sha256": raw_sha, "doi": "10.1016/j.jqsrt.2024.109080"},
        "model_250": {"dataset_path": path250.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(path250), "level_count": len(dataset250.snapshot.levels), "transition_count": len(dataset250.snapshot.transitions), "process_count": len(dataset250.processes)},
        "model_45_internal": {"dataset_path": path45.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(path45), "level_count": len(dataset45.snapshot.levels), "transition_count": len(dataset45.snapshot.transitions), "process_count": len(dataset45.processes)},
        "conversion_250": conv250,
        "conversion_45": conv45,
        "nist_priority_audit": nist_audit,
        "equal_energy_pairs_skipped_250": len(equal_energy_pairs),
        "unified_model_candidate": False,
        "promotion_decision": "NOT_PROMOTED_INTERNAL_COMPARISON_ONLY_CROSS_CHARGE_FOR_205_NEW_STATES_UNCLOSED",
        "cross_charge_closure_statement": "The 250-state model is an independent fixed-charge-state Ar II internal CR comparison only. The 205 new Ar II states have no computed or justified ionization/recombination/cross-charge connections; their cross-charge rates are not zero-filled and no unified CR closure is claimed. Only the 45-state single-factor replacement model is a unified 560-state research candidate pending acceptance.",
        "conditions": results,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "250-state model is internal-only at fixed Ar II density taken from M10 baseline per condition; no Ar I/Ar III species or cross-charge processes are included; it is not a unified CR candidate.",
            "Cross-charge connections for the 205 new Ar II states are uncomputed and not zero-filled; only after physical calculation or justified closure approximation may a 250-state unified candidate be built.",
            "NIST A priority used where NIST lines match McElroy levels unambiguously within 0.05 eV; unmatched NIST endpoint rows are recorded, and McElroy theoretical A is used for remaining transitions.",
            "Equal-energy McElroy pairs (7) are skipped for collisional/radiative transitions because schema requires strict energy ordering; they are disclosed rather than assigned an artificial gap.",
            "All values are theoretical/evaluated research candidates; production_admission=false and crv12_306state remains default.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    tracked = dict(summary)
    tracked["conditions"] = [{**r, "matched_45_state_top_changes": r["matched_45_state_top_changes"][:5], "top_shared_visible_line_changes": r["top_shared_visible_line_changes"][:5], "top_new_only_visible_lines_250": r["top_new_only_visible_lines_250"][:5]} for r in results]
    write_json(TRACKED, tracked)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({
        "run_id": summary["run_id"], "status": summary["status"], "checks": summary["checks"],
        "model_250": summary["model_250"], "model_45_internal": summary["model_45_internal"],
        "nist_priority_audit": summary["nist_priority_audit"], "equal_energy_skipped": summary["equal_energy_pairs_skipped_250"],
        "conditions": {r["condition"]: {"excited_fraction_delta": r["excited_fraction_delta_250_minus_45"], "matched_45_max_abs_fraction_delta": r["matched_45_state_max_abs_fraction_delta"], "visible_sum_rel": r["visible_line_sum_relative_change"], "max_line_rel": r["shared_visible_line_max_abs_relative_change"]} for r in summary["conditions"]},
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

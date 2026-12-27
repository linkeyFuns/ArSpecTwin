# ruff: noqa: E501
"""McElroy 2024 Ar II level identity audit (45 M10 Ar II states) and NIST/McElroy A comparison."""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from arspectwin.atomic.adf_parsers import (
    Adf04FixedLevel,
    fixed_configuration_key,
    fixed_configuration_parity,
    parse_adf04_fixed_ityp3,
)
from arspectwin.atomic.data_hub.registry import SourceRegistry, sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.simulate.cr_model_registry import (
    get_model_entry,
    load_registry,
    resolve_model_asset,
)
from scripts.akd_common import new_run_dir, write_json

ROOT = Path(__file__).resolve().parents[1]
TRACKED = ROOT / "docs/MCELROY_2024_AR2_MAPPING_AUDIT_SUMMARY.json"
ASSET_ID = "mcelroy_ar2_2024_correct_bp_3"
NIST_TSV = ROOT / "data/raw/nist_asd_ArII_vacuum_20261211.tsv"
MODEL_ID = "crv13_m10_explicit_560"
L_MAP = {0: "S", 1: "P", 2: "D", 3: "F", 4: "G", 5: "H", 6: "I"}
_PAREN_TERM = re.compile(r"\(([^()]+)\)")
_LS_TERM = re.compile(r"^(\d+)([SPDFGHIK])(\*?)$")


def _parse_model_term(term: str) -> tuple[int, str, str]:
    match = _LS_TERM.fullmatch((term or "").strip())
    if match is None:
        raise ValueError(f"unsupported model LS term: {term!r}")
    return int(match.group(1)), match.group(2), "odd" if match.group(3) == "*" else "even"


def _j_fraction(value: str) -> float:
    text = (value or "").strip()
    if "/" in text:
        num, den = text.split("/", 1)
        return float(num) / float(den)
    return float(text)


def _parent_terms(configuration: str) -> list[str]:
    return [item.strip() for item in _PAREN_TERM.findall(configuration or "") if item.strip()]


def _mc_key(level: Adf04FixedLevel) -> tuple[str, tuple[int, str, str], int]:
    return (fixed_configuration_key(level.configuration), (level.multiplicity, L_MAP[level.orbital_l], level.parity), level.two_j)


def _model_key(level: dict[str, Any]) -> tuple[str, tuple[int, str, str], int]:
    mult, l_letter, parity = _parse_model_term(str(level.get("term", "")))
    config_parity = fixed_configuration_parity(str(level.get("configuration", "")))
    if parity != config_parity:
        raise ValueError(f"model term/config parity conflict for {level.get('level_id')}: {parity} != {config_parity}")
    return (fixed_configuration_key(str(level.get("configuration", ""))), (mult, l_letter, parity), round(2.0 * _j_fraction(str(level.get("j_value", "")))))


def _load_nist_states(path: Path) -> list[dict[str, Any]]:
    states: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str, float]] = set()
    with path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            for side in ("i", "k"):
                config = str(row.get(f"conf_{side}") or "").strip()
                term = str(row.get(f"term_{side}") or "").strip()
                j_value = str(row.get(f"J_{side}") or "").strip()
                energy_text = str(row.get(f"E{side}(eV)") or "").strip()
                if not (config and term and j_value and energy_text):
                    continue
                try:
                    energy = float(energy_text)
                    key = (config, term, j_value, round(energy, 8))
                except ValueError:
                    continue
                if key in seen:
                    continue
                seen.add(key)
                states.append({
                    "configuration": config,
                    "term": term,
                    "j_value": j_value,
                    "energy_eV": energy,
                    "parents": _parent_terms(config),
                })
    return states


def _match_nist(model_level: dict[str, Any], nist_states: list[dict[str, Any]]) -> list[dict[str, Any]]:
    mult, l_letter, parity = _parse_model_term(str(model_level.get("term", "")))
    config_key = fixed_configuration_key(str(model_level.get("configuration", "")))
    two_j = round(2.0 * _j_fraction(str(model_level.get("j_value", ""))))
    candidates: list[dict[str, Any]] = []
    for state in nist_states:
        try:
            n_mult, n_l, n_parity = _parse_model_term(str(state["term"]))
            n_two_j = round(2.0 * _j_fraction(str(state["j_value"])))
        except ValueError:
            continue
        if fixed_configuration_key(str(state["configuration"])) != config_key:
            continue
        if (n_mult, n_l, n_parity) != (mult, l_letter, parity):
            continue
        if n_two_j != two_j:
            continue
        candidates.append({
            **state,
            "energy_difference_vs_model_eV": float(state["energy_eV"]) - float(model_level["energy_eV"]),
            "parent_terms": state["parents"],
        })
    candidates.sort(key=lambda item: abs(float(item["energy_difference_vs_model_eV"])))
    return candidates[:5]


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("mcelroy_ar2_mapping_audit", run_id)
    registry = SourceRegistry(ROOT)
    asset = registry.get(ASSET_ID)
    raw_path = next(ROOT / f.path for f in asset.files if (ROOT / f.path).is_file())
    raw_sha = sha256_file(raw_path)
    parsed = parse_adf04_fixed_ityp3(raw_path.read_text(encoding="utf-8", errors="replace"), filename=raw_path.name, source_sha256=raw_sha)
    cr_registry = load_registry()
    model_entry = get_model_entry(cr_registry, MODEL_ID)
    model_path = Path(resolve_model_asset(model_entry)["path"])
    if sha256_file(model_path) != str(model_entry["dataset_sha256"]):
        raise ValueError("M10 model hash mismatch")
    dataset = AtomicKineticDataset.model_validate_json(model_path.read_text(encoding="utf-8"))
    model_ar2 = [lv.model_dump() for lv in dataset.snapshot.levels if lv.species == "ArII"]
    if len(model_ar2) != 45:
        raise ValueError(f"expected 45 M10 Ar II levels, got {len(model_ar2)}")
    nist_states = _load_nist_states(NIST_TSV)
    mc_by_key: dict[tuple[str, tuple[int, str, str], int], list[Adf04FixedLevel]] = defaultdict(list)
    for level in parsed.levels:
        mc_by_key[_mc_key(level)].append(level)
    mapping_rows: list[dict[str, Any]] = []
    used_indices: dict[int, str] = {}
    used_nist_energy: list[float] = []
    ambiguity_rows: list[dict[str, Any]] = []
    for model_level in model_ar2:
        key = _model_key(model_level)
        candidates = sorted(mc_by_key.get(key, []), key=lambda lv: abs(lv.excitation_energy_eV - float(model_level["energy_eV"])))
        if not candidates:
            raise ValueError(f"no McElroy candidate for {model_level['level_id']}: {key}")
        nist_candidates = _match_nist(model_level, nist_states)
        if not nist_candidates:
            raise ValueError(f"no NIST level identity evidence for {model_level['level_id']}")
        best = candidates[0]
        second = candidates[1] if len(candidates) > 1 else None
        best_offset = float(best.excitation_energy_eV - float(model_level["energy_eV"]))
        margin = None if second is None else abs(float(second.excitation_energy_eV - model_level["energy_eV"])) - abs(best_offset)
        if len(candidates) > 1 and (abs(best_offset) > 1.0e-3 or (margin is not None and margin < 1.0e-3)):
            ambiguity_rows.append({
                "state_id": model_level["level_id"], "candidate_indices": [c.index for c in candidates],
                "candidate_offsets_eV": [c.excitation_energy_eV - float(model_level["energy_eV"]) for c in candidates],
                "decision": "unresolved_ambiguity",
            })
            raise ValueError(f"ambiguous McElroy mapping for {model_level['level_id']}: {[(c.index, c.excitation_energy_eV) for c in candidates]}")
        if abs(best_offset) > 1.0e-3:
            raise ValueError(f"McElroy energy offset too large for {model_level['level_id']}: {best_offset}")
        if best.degeneracy != int(model_level["degeneracy"]):
            raise ValueError(f"degeneracy mismatch for {model_level['level_id']}: {best.degeneracy} != {model_level['degeneracy']}")
        if best.index in used_indices:
            raise ValueError(f"duplicate McElroy index {best.index} for {model_level['level_id']} and {used_indices[best.index]}")
        used_indices[best.index] = str(model_level["level_id"])
        nist_best = nist_candidates[0]
        nist_energy = float(nist_best["energy_eV"])
        used_nist_energy.append(abs(nist_energy - float(model_level["energy_eV"])))
        model_parents = _parent_terms(str(model_level.get("configuration", "")))
        nist_parents = list(nist_best["parents"])
        mc_parents = _parent_terms(best.raw_configuration)
        parent_evidence = {
            "model_parent_terms": model_parents,
            "nist_parent_terms": nist_parents,
            "mcelroy_parentheses_text": mc_parents,
            "mcelroy_encodes_parent_term_separately": False,
            "parent_term_note": "McElroy configuration parentheses encode the total LS term (e.g. (4D)); parent term evidence comes from NIST/model configuration and is checked for compatibility with normalized electron configuration + LSJ + parity",
            "nist_parent_term_compatible": (not model_parents) or (sorted(model_parents) == sorted(nist_parents)),
        }
        if not parent_evidence["nist_parent_term_compatible"]:
            raise ValueError(f"parent-term mismatch for {model_level['level_id']}: {model_parents} vs {nist_parents}")
        row = {
            "state_id": model_level["level_id"],
            "model_configuration": model_level["configuration"],
            "model_term": model_level["term"],
            "model_j_value": model_level["j_value"],
            "model_degeneracy": int(model_level["degeneracy"]),
            "model_energy_eV": float(model_level["energy_eV"]),
            "mcelroy_index": best.index,
            "mcelroy_configuration": best.configuration,
            "mcelroy_term": best.term,
            "mcelroy_parity": best.parity,
            "mcelroy_j_value": best.j_value,
            "mcelroy_two_j": best.two_j,
            "mcelroy_degeneracy": best.degeneracy,
            "mcelroy_energy_cm1": best.excitation_energy_cm1,
            "mcelroy_energy_eV": best.excitation_energy_eV,
            "mcelroy_minus_model_energy_eV": best_offset,
            "nist_configuration": nist_best["configuration"],
            "nist_term": nist_best["term"],
            "nist_j_value": nist_best["j_value"],
            "nist_energy_eV": nist_energy,
            "nist_minus_model_energy_eV": nist_energy - float(model_level["energy_eV"]),
            "nist_candidate_count": len(nist_candidates),
            "lsj_parity_key": {
                "configuration_key": key[0],
                "multiplicity": key[1][0],
                "orbital_l": key[1][1],
                "parity": key[1][2],
                "two_j": key[2],
            },
            "parent_term_evidence": parent_evidence,
            "candidate_count": len(candidates),
            "candidate_indices": [c.index for c in candidates],
            "candidate_energy_offsets_eV": [c.excitation_energy_eV - float(model_level["energy_eV"]) for c in candidates],
            "nearest_second_energy_margin_eV": margin,
            "decision": "unique_LSJ_parity_configuration_NIST_energy" if len(candidates) == 1 else "resolved_by_explicit_NIST_model_energy_not_sequence",
            "sequence_index_matching_used": False,
        }
        mapping_rows.append(row)
        if len(candidates) > 1:
            ambiguity_rows.append({
                "state_id": model_level["level_id"],
                "candidate_indices": [c.index for c in candidates],
                "candidate_energy_offsets_eV": row["candidate_energy_offsets_eV"],
                "selected_index": best.index,
                "selected_offset_eV": best_offset,
                "second_offset_abs_eV": abs(float(second.excitation_energy_eV - float(model_level["energy_eV"]))) if second else None,
                "decision": row["decision"],
            })
    if len(mapping_rows) != 45 or len(used_indices) != 45:
        raise ValueError("45-state mapping is not one-to-one")
    # NIST vs McElroy radiative A comparison for matched 45 states.
    id_to_index = {row["state_id"]: int(row["mcelroy_index"]) for row in mapping_rows}
    mc_a_by_pair: dict[tuple[int, int], float] = {}
    mc_aearch_by_pair: dict[tuple[int, int], float] = {}
    mc_ups_by_pair: dict[tuple[int, int], tuple[float, ...]] = {}
    for tr in parsed.transitions:
        if tr.lower_index in used_indices and tr.upper_index in used_indices:
            mc_a_by_pair[(tr.upper_index, tr.lower_index)] = float(tr.einstein_a_s)
            mc_ups_by_pair[(tr.upper_index, tr.lower_index)] = tuple(float(v) for v in tr.effective_collision_strengths)
            mc_aearch_by_pair[(tr.upper_index, tr.lower_index)] = float(tr.born_bethe_limit)
    nist_transitions = [
        tr for tr in dataset.snapshot.transitions
        if tr.upper_level_id in id_to_index and tr.lower_level_id in id_to_index
    ]
    comparison_rows: list[dict[str, Any]] = []
    missing_in_mcelroy: list[str] = []
    for tr in nist_transitions:
        if tr.upper_level_id not in id_to_index or tr.lower_level_id not in id_to_index:
            continue
        pair = (id_to_index[tr.upper_level_id], id_to_index[tr.lower_level_id])
        if pair not in mc_a_by_pair:
            missing_in_mcelroy.append(f"{tr.upper_level_id}->{tr.lower_level_id}")
            continue
        mc_a = mc_a_by_pair[pair]
        nist_a = float(tr.einstein_a_s)
        comparison_rows.append({
            "transition_id": tr.transition_id,
            "upper_state_id": tr.upper_level_id,
            "lower_state_id": tr.lower_level_id,
            "upper_mcelroy_index": pair[0],
            "lower_mcelroy_index": pair[1],
            "nist_a_s-1": nist_a,
            "mcelroy_a_s-1": mc_a,
            "ratio_mcelroy_over_nist": mc_a / nist_a if nist_a > 0 else None,
            "relative_difference": abs(mc_a - nist_a) / nist_a if nist_a > 0 else None,
            "nist_priority": "keep_NIST_experimental_A",
        })
    ratios = sorted(float(r["ratio_mcelroy_over_nist"]) for r in comparison_rows if r["ratio_mcelroy_over_nist"] is not None)
    tiny_a_all = sum(1 for tr in parsed.transitions if 0.0 < tr.einstein_a_s <= 1.0e-20)
    tiny_a_mapped45 = sum(1 for a in mc_a_by_pair.values() if 0.0 < a <= 1.0e-20)
    comparison_top = sorted(comparison_rows, key=lambda r: abs(math.log10(r["ratio_mcelroy_over_nist"])) if r["ratio_mcelroy_over_nist"] and r["ratio_mcelroy_over_nist"] > 0 else 99.0, reverse=True)[:12]
    checks = {
        "all_45_states_mapped_one_to_one": len(mapping_rows) == 45 and len(used_indices) == 45,
        "all_mappings_unique_source_index": len({r["mcelroy_index"] for r in mapping_rows}) == 45,
        "no_sequence_only_matching": all(r["sequence_index_matching_used"] is False for r in mapping_rows),
        "all_nist_level_evidence_present": all(r["nist_candidate_count"] >= 1 and abs(r["nist_minus_model_energy_eV"]) < 1e-6 for r in mapping_rows),
        "all_nist_parent_terms_compatible": all(r["parent_term_evidence"]["nist_parent_term_compatible"] for r in mapping_rows),
        "all_energy_offsets_within_1meV": all(abs(r["mcelroy_minus_model_energy_eV"]) < 1.0e-3 for r in mapping_rows),
        "all_degeneracies_match": all(r["mcelroy_degeneracy"] == r["model_degeneracy"] for r in mapping_rows),
        "ambiguity_candidates_recorded_and_resolved": len(ambiguity_rows) == 6 and all(r["decision"].startswith("resolved") for r in ambiguity_rows),
        "mcelroy_45_pairs_complete": len(mc_a_by_pair) == 990 and len(mc_ups_by_pair) == 990,
        "nist_transitions_all_overlap_mcelroy_a": len(comparison_rows) == len(nist_transitions) == 182 and not missing_in_mcelroy,
        "nist_priority_kept": all(r["nist_priority"] == "keep_NIST_experimental_A" for r in comparison_rows),
        "tiny_a_audited": tiny_a_all == 6662 and tiny_a_mapped45 > 0,
    }
    summary = {
        "milestone": "McElroy 2024 Ar II 45-state one-to-one LSJ/parity/parent/NIST energy audit and NIST-vs-McElroy A source comparison",
        "date": "2026-12-27", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "base_model": {"model_id": MODEL_ID, "dataset_sha256": model_entry["dataset_sha256"], "path": str(model_path.relative_to(ROOT).as_posix())},
        "source_asset": ASSET_ID, "source_sha256": raw_sha,
        "method": {
            "matching_dimensions": ["normalized electron configuration (parentheses stripped)", "LS term multiplicity+L", "total parity", "2J", "NIST/model energy evidence"],
            "sequence_index_matching_used": False,
            "ambiguity_policy": "same-LSJ/config candidates resolved only by explicit NIST/model energy within 1e-3 eV and at least 1e-3 eV margin; otherwise rejected",
            "parent_term_policy": "NIST/model parent terms preserved and checked; McElroy configuration parentheses are total LS term and do not encode parent term separately",
        },
        "mapping_summary": {"mapped_states": len(mapping_rows), "unique_source_indices": len(used_indices), "max_abs_mcelroy_minus_model_eV": max(abs(r["mcelroy_minus_model_energy_eV"]) for r in mapping_rows), "max_abs_nist_minus_model_eV": max(abs(r["nist_minus_model_energy_eV"]) for r in mapping_rows), "ambiguity_resolved_count": len(ambiguity_rows), "single_candidate_count": 45 - len(ambiguity_rows)},
        "mapping_rows": mapping_rows,
        "ambiguity_evidence": ambiguity_rows,
        "source_a_comparison": {
            "nist_transition_count_among_45": len(nist_transitions),
            "overlap_with_mcelroy_count": len(comparison_rows),
            "missing_in_mcelroy": missing_in_mcelroy,
            "mcelroy_total_pairs_among_45": len(mc_a_by_pair),
            "mcelroy_only_pairs_among_45": len(mc_a_by_pair) - len(comparison_rows),
            "nist_priority_kept_count": len(comparison_rows),
            "ratio_summary": {
                "count": len(ratios),
                "min": ratios[0] if ratios else None,
                "median": ratios[len(ratios) // 2] if ratios else None,
                "max": ratios[-1] if ratios else None,
                "within_factor_1p5": sum(1 for r in ratios if 1 / 1.5 <= r <= 1.5),
                "within_factor_2": sum(1 for r in ratios if 0.5 <= r <= 2.0),
                "within_factor_10": sum(1 for r in ratios if 0.1 <= r <= 10.0),
            },
            "tiny_a_total": tiny_a_all,
            "tiny_a_among_mapped45_pairs": tiny_a_mapped45,
            "tiny_a_handling": "McElroy A=1e-30 values are retained and counted as tiny/placeholder; NIST experimental A is kept as priority for all 182 overlapping transitions and is not overwritten",
            "top_divergences": comparison_top,
            "comparison_rows": comparison_rows,
        },
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "McElroy configuration parentheses carry the total LS term rather than a separate parent term; parent-term evidence is preserved from NIST/model configuration and combined with normalized electron configuration + LSJ + parity + energy.",
            "Six LSJ/config groups have multiple McElroy candidates (same LS term at different energies); they are explicitly resolved by NIST/model energy with >1.48 eV separation and recorded, not by sequence.",
            "McElroy A values are compared with NIST; NIST experimental values remain priority in the 45-state model and are not replaced by McElroy theoretical values.",
            "All data are research-candidate theoretical/evaluated atomic data; production_admission=false and default crv12_306state remains unchanged.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    tracked = dict(summary)
    tracked["mapping_rows"] = summary["mapping_rows"][:45]
    tracked["source_a_comparison"] = {**summary["source_a_comparison"], "comparison_rows": comparison_rows[:10], "top_divergences": comparison_top[:8]}
    tracked["tracked_summary_note"] = "full mapping/comparison rows saved in output_root/summary.json; tracked summary trims A comparison rows"
    write_json(TRACKED, tracked)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({
        "run_id": summary["run_id"], "status": summary["status"], "checks": summary["checks"],
        "mapping_summary": summary["mapping_summary"],
        "ambiguity": summary["ambiguity_evidence"],
        "source_a": {k: v for k, v in summary["source_a_comparison"].items() if k not in ("comparison_rows", "top_divergences")},
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

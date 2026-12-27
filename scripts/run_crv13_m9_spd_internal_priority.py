# ruff: noqa: E501
"""CR v1.3 M9-02 spd internal collision priority: full-band vs focused within-n FAC comparison and replacement.

Ranks M7 spd-internal processes by explicit steady-state flux at Te=1.5 eV ne=1e17 m^-3, compares
focused within-n rates with full-band 131-level structures for n=11..20, verifies formula/printed
rates and model thresholds, and builds an M9 model replacing the 10 within-n compact datasets by
full-band FAC rates.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import time
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels, parse_fac_rate_table
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticApplicability,
    KineticProcess,
)
from arspectwin.kinetics.rate_evaluation import evaluate_kinetic_process
from arspectwin.schemas import LicenseStatus, SourceRecord
from arspectwin.simulate.cr_metrics import solve_and_measure
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    get_model_entry,
    load_registry,
    state_roles_for_derived_dataset,
)
from scripts.akd_common import new_run_dir, write_json
from scripts.run_crv13_m2_mixing_evidence import parse_basis
from scripts.run_crv13_m4_regression import (
    KEY_CONDS,
    TOTAL,
    _all_conditions,
    _pair_row,
    _read_json,
    _snapshot,
)
from scripts.run_crv13_m6_unified_assembly import (
    FAST_BASIS,
    _fast_mapping,
    _model_groups,
    _norm,
    _structure_mapping,
    _two_j,
)

TRACKED = ROOT / "docs/CRV13_M9_SPD_INTERNAL_PRIORITY_SUMMARY.json"
M9_ION = ROOT / "docs/CRV13_M9_IONIZATION_BRANCH_TBR_SUMMARY.json"
NEW_SOURCE_ID = "crv13-m9-fac-spd-within-fullband"
TE_GRID = tuple(round(1.0 + 0.25 * i, 2) for i in range(15))
T_CE = (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5)
HARTREE_EV = 27.211386245988
SPD_CONF = {f"3p5.{n}{ang}1" for n in range(11, 21) for ang in ("s", "p", "d")}
SPD_NORM = {_norm(c) for c in SPD_CONF}


def _n_of_conf(conf: str) -> int | None:
    m = re.fullmatch(r"3p5(\d+)([spd])1", _norm(conf))
    return int(m.group(1)) if m else None


def _fullband_paths() -> dict[int, tuple[Path, Path, Path]]:
    paths = {}
    for idx in range(5):
        n = 11 + idx
        d = ROOT / f"outputs/akd01-akd07/runs/crv13_m7_spd_internal/band0_within{idx}"
        paths[n] = (d / f"m7spdw0_{idx}.lev", d / f"m7spdw0_{idx}.basis", d / f"m7spdw0_{idx}_ce.cer")
    d = ROOT / "outputs/akd01-akd07/runs/crv13_m7_spd_internal/band1_within0"
    paths[16] = (d / "m7spdw1_0.lev", d / "m7spdw1_0.basis", d / "m7spdw1_0_ce.cer")
    for n in range(17, 21):
        d = ROOT / f"outputs/crv13_m9_fac/spd_within_fullband/n{n}"
        paths[n] = (d / f"m9spdwfb{n}.lev", d / f"m9spdwfb{n}.basis", d / f"m9spdwfb{n}_ce.cer")
    return paths


def _compact_paths() -> dict[int, tuple[Path, Path, Path]]:
    paths = {}
    for n in range(11, 21):
        d = ROOT / f"outputs/akd01-akd07/runs/crv13_m7_spd_internal/within{n}"
        paths[n] = (d / f"m7spdw{n}.lev", d / f"m7spdw{n}.basis", d / f"m7spdw{n}_ce.cer")
    return paths


def _curve(rows: list[list[float]]) -> np.ndarray:
    from scripts.run_crv13_m6_unified_assembly import _curve as m6_curve
    return m6_curve(rows)


def _extract_with_thresholds(src: dict[str, Any], mapping: dict[int, str], model_levels: dict[str, Any]) -> tuple[dict[tuple[str, str], np.ndarray], dict[str, Any], dict[tuple[str, str], list[float]]]:
    blocks = parse_fac_rate_table(src["cer"])
    pairs: dict[tuple[str, str], np.ndarray] = {}
    thresholds: dict[tuple[str, str], list[float]] = defaultdict(list)
    stats_skipped = Counter()
    flipped = 0
    flipped_error = 0.0
    duplicates = 0
    formula_errors: list[float] = []
    printed_errors: list[float] = []
    formula_samples = 0
    for block in blocks:
        lo_idx, up_idx = int(block["lower_index"]), int(block["upper_index"])
        lo_sid, up_sid = mapping.get(lo_idx), mapping.get(up_idx)
        if lo_sid is None or up_sid is None or lo_sid == up_sid:
            stats_skipped["unmapped_or_same"] += 1
            continue
        values = _curve(block["rows"])
        if not np.any(values > 0):
            stats_skipped["zero_rate"] += 1
            continue
        if formula_samples < 3:
            g_low = int(block["lower_two_j"]) + 1
            threshold = float(block["threshold_eV"])
            temp_counts = Counter(round(float(row[0]), 2) for row in block["rows"] if len(row) >= 3 and float(row[0]) > 0)
            ferrs = []
            perrs = []
            for row in block["rows"]:
                if len(row) >= 3 and float(row[0]) > 0 and float(row[1]) > 0 and float(row[2]) > 0:
                    temp = float(row[0])
                    expected = 217.16 * math.sqrt(HARTREE_EV / (2.0 * temp)) * math.exp(-threshold / temp) * float(row[1]) / g_low
                    ferrs.append(abs(expected - float(row[2])) / float(row[2]))
                    t_round = round(temp, 2)
                    if t_round in TE_GRID and temp_counts[t_round] == 1:
                        idx = TE_GRID.index(t_round)
                        perrs.append(abs(float(values[idx]) - float(row[2]) * 1e-16) / (float(row[2]) * 1e-16))
            if ferrs:
                formula_samples += 1
                formula_errors.extend(ferrs)
            printed_errors.extend(perrs)
        gap = float(model_levels[up_sid].energy_eV) - float(model_levels[lo_sid].energy_eV)
        if gap > 0:
            pair = (lo_sid, up_sid)
            k_exc = values
        elif gap < 0:
            high_sid, low_sid = lo_sid, up_sid
            gap_pos = -gap
            g_low, g_high = int(model_levels[low_sid].degeneracy), int(model_levels[high_sid].degeneracy)
            k_exc = (g_high / g_low) * np.exp(-gap_pos / np.asarray(TE_GRID, dtype=np.float64)) * values
            back = (g_low / g_high) * np.exp(gap_pos / np.asarray(TE_GRID, dtype=np.float64)) * k_exc
            mask = values > 0
            if np.any(mask):
                flipped_error = max(flipped_error, float(np.max(np.abs(back[mask] - values[mask]) / values[mask])))
            pair = (low_sid, high_sid)
            flipped += 1
        else:
            stats_skipped["same_level"] += 1
            continue
        thresholds[pair].append(float(block["threshold_eV"]))
        if pair in pairs:
            duplicates += 1
            continue
        pairs[pair] = np.asarray(k_exc, dtype=np.float64)
    stats = {
        "blocks": len(blocks), "pairs": len(pairs), "flipped": flipped, "duplicates": duplicates,
        "flipped_backreconstruction_max_rel_error": flipped_error, "skipped": dict(stats_skipped),
        "formula_samples": formula_samples,
        "max_relative_formula_error": max(formula_errors, default=0.0),
        "max_relative_model_vs_printed_rate_error": max(printed_errors, default=0.0),
    }
    return pairs, stats, dict(thresholds)


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m9_spd_internal", run_id)
    registry = load_registry()
    base_entry = get_model_entry(registry, "crv12_306state")
    m9s = _read_json(M9_ION)
    model = AtomicKineticDataset.model_validate_json((ROOT / m9s["model"]["dataset_path"]).read_text(encoding="utf-8"))
    levels = {lv.level_id: lv for lv in model.snapshot.levels}
    full_paths = _fullband_paths()
    compact_paths = _compact_paths()
    missing = [str(p) for n in range(11, 21) for p in full_paths[n] + compact_paths[n][:2] if not p.is_file()]
    missing += [str(compact_paths[n][2]) for n in range(11, 21) if not compact_paths[n][2].is_file()]
    if missing:
        raise FileNotFoundError(f"missing spd within-n inputs: {missing}")
    groups = _model_groups(model)
    fast_map = _fast_mapping(model, groups)
    _fast_labels, fast_eigen = parse_basis(FAST_BASIS)
    j0_targets = {lv.level_id for lv in model.snapshot.levels if lv.species == "ArI" and _norm(lv.configuration) in ("3p519p1", "3p520p1") and _two_j(lv) == 0}
    j0_fast = [i for i, sid in fast_map.items() if sid in j0_targets]
    j0_by_conf = defaultdict(list)
    for i in j0_fast:
        j0_by_conf[_norm(levels[fast_map[i]].configuration)].append(i)
    # 1) Ranking by explicit steady-state flux at Te=1.5 ne=1e17.
    roles = state_roles_for_derived_dataset(base_entry, model)
    measured = solve_and_measure(model, roles=roles, mode="fixed_ne", te_eV=1.5, ne_m3=1e17, total_ar_m3=TOTAL)
    pops = measured["populations_m3"]
    rank_rows = []
    pair_flux = defaultdict(float)
    pair_info = {}
    spd_process_count = 0
    for proc in model.processes:
        if not proc.process_id.startswith("crv13_m7_fac_"):
            continue
        frm, to = proc.from_level_id, proc.to_level_id
        if frm not in levels or to not in levels:
            continue
        if _norm(levels[frm].configuration) not in SPD_NORM or _norm(levels[to].configuration) not in SPD_NORM:
            continue
        spd_process_count += 1
        k = evaluate_kinetic_process(proc, 1.5).per_second(1e17)
        flux = float(k) * float(pops.get(frm, 0.0))
        n1, n2 = _n_of_conf(levels[frm].configuration), _n_of_conf(levels[to].configuration)
        within = n1 == n2
        rank_rows.append({
            "process_id": proc.process_id, "kind": proc.kind, "from": frm, "to": to,
            "from_config": str(levels[frm].configuration), "to_config": str(levels[to].configuration),
            "within_n": within, "n_from": n1, "n_to": n2,
            "gap_eV": float(levels[to].energy_eV) - float(levels[frm].energy_eV),
            "rate_s-1_at_Te1p5_ne1e17": float(k), "flux_m-3_s-1": flux,
        })
        key = tuple(sorted((frm, to)))
        pair_flux[key] += abs(flux)
        pair_info[key] = {"from_config": str(levels[frm].configuration), "to_config": str(levels[to].configuration), "within_n": within, "gap_eV": float(levels[to].energy_eV) - float(levels[frm].energy_eV)}
    rank_rows.sort(key=lambda r: -r["flux_m-3_s-1"])
    total_spd_flux = sum(r["flux_m-3_s-1"] for r in rank_rows)
    top20 = rank_rows[:20]
    top20_share = sum(r["flux_m-3_s-1"] for r in top20) / max(total_spd_flux, 1e-300)
    top_pair_rows = sorted([{"pair": list(k), "gross_flux_m-3_s-1": v, **pair_info[k]} for k, v in pair_flux.items()], key=lambda r: -r["gross_flux_m-3_s-1"])[:20]
    # 2) full-band vs focused comparison for n=11..20.
    comparison = {}
    compact_pair_sets: dict[int, set[tuple[str, str]]] = {}
    full_pairs_all: dict[tuple[str, str], np.ndarray] = {}
    thresholds_all: dict[tuple[str, str], list[float]] = {}
    for n in range(11, 21):
        flev, fbas, fcer = full_paths[n]
        clev, cbas, ccer = compact_paths[n]
        present = {_norm(str(x["configuration"])) for x in parse_fac_levels(flev)}
        sub = [i for k in ("3p519p1", "3p520p1") if k in present for i in j0_by_conf[k]]
        fmap, fstats = _structure_mapping(flev, fbas, groups, fast_map, fast_eigen, sub, auto_swap=True)
        fpairs, fst, fthr = _extract_with_thresholds({"class": "fullband", "part": f"fullband{n}", "lev": flev, "basis": fbas, "cer": fcer}, fmap, levels)
        present_c = {_norm(str(x["configuration"])) for x in parse_fac_levels(clev)}
        sub_c = [i for k in ("3p519p1", "3p520p1") if k in present_c for i in j0_by_conf[k]]
        cmap, cstats = _structure_mapping(clev, cbas, groups, fast_map, fast_eigen, sub_c, auto_swap=True)
        cpairs, cst, cthr = _extract_with_thresholds({"class": "focused", "part": f"focused{n}", "lev": clev, "basis": cbas, "cer": ccer}, cmap, levels)
        compact_pair_sets[n] = set(cpairs)
        common = sorted(set(fpairs) & set(cpairs))
        idx15 = TE_GRID.index(1.5)
        ratios = [float(fpairs[p][idx15] / cpairs[p][idx15]) for p in common if cpairs[p][idx15] > 0 and fpairs[p][idx15] > 0]
        rel = [abs(float(fpairs[p][idx15] - cpairs[p][idx15]) / max(float(cpairs[p][idx15]), 1e-300)) for p in common]
        diffs = []
        for p in common:
            gap = float(levels[p[1]].energy_eV) - float(levels[p[0]].energy_eV)
            diffs.append((abs(float(fpairs[p][idx15] - cpairs[p][idx15]) / max(float(cpairs[p][idx15]), 1e-300)), p, gap, float(cpairs[p][idx15]), float(fpairs[p][idx15])))
        diffs.sort(key=lambda x: -x[0])
        threshold_diffs = []
        for p in common:
            if p in fthr and p in cthr:
                threshold_diffs.append({"pair": list(p), "model_gap_eV": float(levels[p[1]].energy_eV) - float(levels[p[0]].energy_eV), "fac_full_thresholds_eV": fthr[p], "fac_focus_thresholds_eV": cthr[p]})
        comparison[str(n)] = {
            "fullband_mapping": fstats, "focused_mapping": cstats,
            "fullband_stats": fst, "focused_stats": cst,
            "fullband_pairs": len(fpairs), "focused_pairs": len(cpairs), "common_pairs": len(common),
            "fullband_only_pairs": len(set(fpairs) - set(cpairs)), "focused_only_pairs": len(set(cpairs) - set(fpairs)),
            "ratio_full_over_focus_Te1p5": {"count": len(ratios), "min": min(ratios) if ratios else None, "median": float(np.median(ratios)) if ratios else None, "max": max(ratios) if ratios else None},
            "max_abs_relative_difference_Te1p5": max(rel) if rel else None,
            "top_10_abs_differences": [{"pair": list(x[1]), "gap_eV": x[2], "focused_rate_m3_s": x[3], "fullband_rate_m3_s": x[4], "abs_relative_difference": x[0]} for x in diffs[:10]],
            "top_5_threshold_records": threshold_diffs[:5],
        }
        for p, curve in fpairs.items():
            if p in full_pairs_all:
                raise ValueError(f"duplicate fullband pair across n: {p}")
            full_pairs_all[p] = curve
            thresholds_all[p] = fthr.get(p, [])
    # 3) build M9 model replacing the exact M7 compact within-n pair processes by full-band pairs.
    all_compact_within_pairs: set[frozenset[str]] = set()
    for pair_set in compact_pair_sets.values():
        all_compact_within_pairs |= {frozenset(pair) for pair in pair_set}
    def is_compact_within(proc: KineticProcess) -> bool:
        if not proc.process_id.startswith("crv13_m7_fac_"):
            return False
        return frozenset((proc.from_level_id, proc.to_level_id)) in all_compact_within_pairs
    new_procs = [p for p in model.processes if not is_compact_within(p)]
    removed_count = len(model.processes) - len(new_procs)
    applicability = KineticApplicability(
        temperature_min_eV=float(TE_GRID[0]), temperature_max_eV=float(TE_GRID[-1]), electron_distribution="Maxwellian",
        note="CR v1.3 M9 full-band 131-level within-n s/p/d FAC CE replacement; research only",
    )
    added = 0
    idx15 = TE_GRID.index(1.5)
    for (lo_sid, up_sid), k_exc in sorted(full_pairs_all.items()):
        gap = float(levels[up_sid].energy_eV) - float(levels[lo_sid].energy_eV)
        if gap <= 0:
            continue
        g_lo, g_up = int(levels[lo_sid].degeneracy), int(levels[up_sid].degeneracy)
        k_deexc = (g_lo / g_up) * np.exp(gap / np.asarray(TE_GRID, dtype=np.float64)) * k_exc
        for kind, frm, to, values in (("excitation", lo_sid, up_sid, k_exc), ("deexcitation", up_sid, lo_sid, k_deexc)):
            if not np.any(values > 0):
                continue
            new_procs.append(KineticProcess(
                process_id=f"crv13_m9_fac_{kind}:{frm}->{to}", from_level_id=frm, to_level_id=to, kind=kind,
                quantity="maxwellian_rate", unit="m3/s", axis="electron_temperature_eV", grid_eV=TE_GRID,
                values=tuple(float(v) for v in values), source_id=NEW_SOURCE_ID, applicability=applicability,
            ))
            added += 1
    sources = list(model.snapshot.sources)
    if all(s.source_id != NEW_SOURCE_ID for s in sources):
        h = hashlib.sha256(("crv13-m9-spd-within-fullband:" + ",".join(f"{sha256_file(full_paths[n][2])}" for n in range(11, 21))).encode("utf-8")).hexdigest()
        sources.append(SourceRecord(
            source_id=NEW_SOURCE_ID, source_version="crv13-m9-spd-fullband-2026-12-27", access_date=date(2026, 12, 27),
            source_hash=f"sha256:{h}", license_status=LicenseStatus.UNKNOWN,
        ))
    snapshot = model.snapshot.model_copy(update={"snapshot_id": str(model.snapshot.snapshot_id) + "-m9-spd-within-fullband-v1.0.0", "sources": tuple(sources)})
    m9 = model.model_copy(update={"snapshot": snapshot, "processes": tuple(new_procs)})
    dataset_path = out_dir / "M9E20_fullband_within_dataset.json"
    write_json(dataset_path, m9.model_dump(mode="json"))
    roles9 = state_roles_for_derived_dataset(base_entry, m9)
    conds = {c["condition"]: c for c in _all_conditions()}
    impact = {}
    for cond_name in KEY_CONDS:
        cond = conds[cond_name]
        snap0 = _snapshot(model, solve_and_measure(model, roles=roles, mode=cond["mode"], te_eV=cond["te_eV"], ne_m3=cond["ne_m3"], total_ar_m3=TOTAL))
        snap1 = _snapshot(m9, solve_and_measure(m9, roles=roles9, mode=cond["mode"], te_eV=cond["te_eV"], ne_m3=cond["ne_m3"], total_ar_m3=TOTAL))
        row = _pair_row(snap0, snap1, "M9E20_branch", "M9E20_fullband_within", cond)
        impact[cond_name] = {
            "fraction_delta_signed_pp": row["fraction_delta_signed_pp"],
            "charge_fraction_max_abs_change_pp": row["charge_fraction_max_abs_change_pp"],
            "visible_NIR_abs_relative_change": row["visible_NIR_abs_relative_change"],
            "main_nonweak_line_max_abs_relative_change": row["main_nonweak_line_max_abs_relative_change"],
            "net_high_effective_rate_abs_relative_change": row["net_high_effective_rate_abs_relative_change"],
            "all_criteria_met": row["all_criteria_met"],
        }
    checks = {
        "all_10_fullband_sources_present": all(comparison[str(n)]["fullband_pairs"] == 325 for n in range(11, 21)),
        "all_10_focused_sources_complete": all(comparison[str(n)]["focused_pairs"] == 325 for n in range(11, 21)),
        "mapping_verified": all(comparison[str(n)]["fullband_mapping"]["best_match_mismatch_count"] == 0 and comparison[str(n)]["fullband_mapping"]["min_self_overlap"] > 0.7 and comparison[str(n)]["focused_mapping"]["best_match_mismatch_count"] == 0 for n in range(11, 21)),
        "formula_and_printed_checks": all(comparison[str(n)]["fullband_stats"]["max_relative_formula_error"] < 2e-4 and comparison[str(n)]["fullband_stats"]["max_relative_model_vs_printed_rate_error"] < 1e-6 and comparison[str(n)]["focused_stats"]["max_relative_formula_error"] < 2e-4 for n in range(11, 21)),
        "fullband_replacement_process_count": removed_count == 6500 and added == 6500 and len(m9.processes) == len(model.processes),
        "key_condition_impact_computed": len(impact) == 4,
    }
    summary = {
        "milestone": "CR v1.3 M9-02 spd internal collision priority: flux ranking, full-band vs focused comparison and within-n replacement",
        "date": "2026-12-27", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "ranking": {
            "condition": {"mode": "fixed_ne", "te_eV": 1.5, "ne_m3": 1e17, "total_ar_m3": TOTAL},
            "spd_internal_process_count": spd_process_count, "total_spd_internal_flux_m-3_s-1": total_spd_flux,
            "top20_flux_share": top20_share, "top_20_processes": top20, "top_20_config_pairs": top_pair_rows,
        },
        "fullband_vs_focused": comparison,
        "ratio_full_over_focus_Te1p5_summary": {str(n): comparison[str(n)]["ratio_full_over_focus_Te1p5"] for n in range(11, 21)},
        "threshold_comparison": {str(n): comparison[str(n)]["top_5_threshold_records"] for n in range(11, 21)},
        "model": {"dataset_path": dataset_path.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(dataset_path), "level_count": len(m9.snapshot.levels), "process_count": len(m9.processes), "removed_within_processes": removed_count, "added_fullband_processes": added},
        "key_condition_impact_vs_branch_model": impact,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "Only within-n s/p/d groups (3,250 pairs of the 16,770 M7 spd-internal pairs) are replaced by full-band 131-level FAC calculations; cross-n s/p/d pairs (13,520) remain on focused pair structures and are ranked but not full-band recomputed.",
            "Full-band structures for n=11..16 reuse previously completed full-band M7 outputs (131-level band structures); n=17..20 use new full-band runs.",
            "J=0 basis-mixing relabeling in n=19/20 may change a small number of pair labels; counts and mapping checks are recorded per n.",
            "Formula/printed-rate checks verify FAC output consistency, not experimental accuracy; all values are theoretical research candidates.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    tracked = dict(summary)
    tracked["ranking"] = {**summary["ranking"], "top_20_processes": summary["ranking"]["top_20_processes"][:10], "top_20_config_pairs": summary["ranking"]["top_20_config_pairs"][:10]}
    tracked["fullband_vs_focused"] = {k: {kk: vv for kk, vv in v.items() if kk not in ("top_10_abs_differences", "top_5_threshold_records")} for k, v in summary["fullband_vs_focused"].items()}
    tracked["tracked_summary_note"] = "ranking and top difference details trimmed; full details in output_root/summary.json"
    write_json(TRACKED, tracked)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({"run_id": summary["run_id"], "status": summary["status"], "checks": summary["checks"], "ranking": {k: v for k, v in summary["ranking"].items() if k not in ("top_20_processes", "top_20_config_pairs")}, "ratio_summary": summary["ratio_full_over_focus_Te1p5_summary"], "model": summary["model"], "impact": summary["key_condition_impact_vs_branch_model"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

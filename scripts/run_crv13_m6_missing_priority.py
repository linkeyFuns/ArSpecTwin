# ruff: noqa: E501
"""CR v1.3 M6-01 missing-pair rescreen on M5E20 and truncation common-data check.

Re-enumerates energy-ordered excitation pairs among the 505 explicit Ar I target states of
M5E20_hh_explicit (after M4/M5 HI_BASE<->HI_FG CE), confirms the remaining 81,471 missing pairs,
ranks classes/config-pair groups with the same transparent Boltzmann-gap proxy, and verifies that
the common data shared by C10_hh / M5E15 / M5E20 cutoffs are identical where expected.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.atomic_dataset_solver import solve_cr_condition
from arspectwin.kinetics.rate_evaluation import evaluate_kinetic_process
from arspectwin.simulate.cr_model_registry import ROOT
from scripts.akd_common import new_run_dir, write_json

TRACKED = ROOT / "docs/CRV13_M6_MISSING_PRIORITY_SUMMARY.json"
M5_ASSEMBLY = ROOT / "docs/CRV13_M5_CORRECTED_ASSEMBLY_SUMMARY.json"
M5_FAIR = ROOT / "docs/CRV13_M5_FAIR_CUTOFF_SUMMARY.json"
KEY_CONDITIONS = (("fixed_ne", 1.5, 1e17, "fixed_Te1.5_ne1e+17"), ("fixed_ne", 1.5, 1e18, "fixed_Te1.5_ne1e+18"), ("quasineutral", 1.5, None, "quasineutral_Te1.5"))
FG_CONFIGS = {
    "3p5.5g1", "3p5.6f1", "3p5.6g1", "3p5.6h1", "3p5.7f1", "3p5.7g1", "3p5.7h1",
    "3p5.7i1", "3p5.8f1", "3p5.8g1", "3p5.9f1", "3p5.9g1",
}
TARGET_CLASSES = ("LOW", "HI_BASE", "HI_FG", "HI_SPD_11_15", "HI_SPD_16_20")


def _read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _norm(conf: str) -> str:
    return str(conf).replace(".", "").replace(" ", "")


def _state_class(level: Any) -> str:
    species_name = str(level.species)
    if species_name != "ArI":
        return species_name
    configuration_text = str(level.configuration)
    level_id = str(level.level_id)
    if "superlevel" in configuration_text:
        return "SUPER"
    if level_id.startswith("ArI:T") and int(level_id[-2:]) <= 15:
        return "LOW"
    if configuration_text in FG_CONFIGS:
        return "HI_FG"
    if not level_id.startswith("ArI:CRV13_"):
        return "HI_BASE"
    parsed = re.fullmatch(r"3p5(\d+)([spd])1", _norm(configuration_text))
    if parsed is None:
        return "HI_BASE"
    n_value = int(parsed.group(1))
    return "HI_SPD_11_15" if n_value <= 15 else "HI_SPD_16_20"


def _gap_bin(gap: float) -> str:
    if gap <= 0.5:
        return "le_0.5eV"
    if gap <= 1.0:
        return "0.5_1.0eV"
    if gap <= 2.0:
        return "1.0_2.0eV"
    return "gt_2.0eV"


def _common_data_check(m5e15: AtomicKineticDataset, m5e20: AtomicKineticDataset, c10hh: AtomicKineticDataset | None) -> dict[str, Any]:
    ids15 = {lv.level_id for lv in m5e15.snapshot.levels}
    ids20 = {lv.level_id for lv in m5e20.snapshot.levels}
    size15 = {lv.level_id: lv for lv in m5e15.snapshot.levels}
    size20 = {lv.level_id: lv for lv in m5e20.snapshot.levels}
    shared_levels = ids15 & ids20
    level_identical = all(
        (str(size15[sid].configuration), float(size15[sid].energy_eV), int(size15[sid].degeneracy), str(size15[sid].species))
        == (str(size20[sid].configuration), float(size20[sid].energy_eV), int(size20[sid].degeneracy), str(size20[sid].species))
        for sid in shared_levels
    )
    p15 = {p.process_id: p for p in m5e15.processes}
    p20 = {p.process_id: p for p in m5e20.processes}
    common_pids = set(p15) & set(p20)
    common_identical = all(tuple(float(v) for v in p15[pid].values) == tuple(float(v) for v in p20[pid].values) for pid in common_pids)
    result: dict[str, Any] = {
        "m5e15_level_count": len(ids15),
        "m5e20_level_count": len(ids20),
        "shared_level_count": len(shared_levels),
        "shared_levels_identical": level_identical,
        "m5e15_process_count": len(p15),
        "m5e20_process_count": len(p20),
        "common_process_count": len(common_pids),
        "common_process_values_identical": common_identical,
        "m5e15_processes_all_in_m5e20": set(p15) <= set(p20),
    }
    if c10hh is not None:
        pc = {p.process_id: p for p in c10hh.processes}
        common_hh = {pid for pid in pc if pid.startswith("crv13_m4_fac_")} & set(p20)
        c_ids = {lv.level_id for lv in c10hh.snapshot.levels}
        result.update({
            "c10hh_level_count": len(c_ids),
            "c10hh_process_count": len(pc),
            "c10hh_shared_level_count_with_m5e20": len(c_ids & ids20),
            "c10hh_highhigh_process_count": sum(1 for pid in pc if pid.startswith("crv13_m4_fac_")),
            "c10hh_vs_m5e20_common_highhigh_process_count": len(common_hh),
            "c10hh_vs_m5e20_common_highhigh_identical": all(tuple(float(v) for v in pc[pid].values) == tuple(float(v) for v in p20[pid].values) for pid in common_hh),
        })
    return result


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m6_missing_priority", run_id)
    asm = _read(M5_ASSEMBLY)
    model_paths = {name: ROOT / info["dataset_path"] for name, info in asm["models"].items()}
    m5e20 = AtomicKineticDataset.model_validate_json(model_paths["M5E20_hh_explicit"].read_text(encoding="utf-8"))
    m5e15 = AtomicKineticDataset.model_validate_json(model_paths["M5E15_hh_explicit"].read_text(encoding="utf-8"))
    c10hh_path = None
    if M5_FAIR.is_file():
        fair = _read(M5_FAIR)
        c10hh_path = ROOT / fair["c10_hh_construction"]["dataset_path"]
    c10hh = AtomicKineticDataset.model_validate_json(c10hh_path.read_text(encoding="utf-8")) if c10hh_path and c10hh_path.is_file() else None
    levels = {lv.level_id: lv for lv in m5e20.snapshot.levels}
    classes = {sid: _state_class(lv) for sid, lv in levels.items()}
    explicit_ids = sorted([sid for sid, cls in classes.items() if cls in TARGET_CLASSES], key=lambda sid: float(levels[sid].energy_eV))
    existing_pairs = {(p.from_level_id, p.to_level_id) for p in m5e20.processes if p.kind == "excitation"}
    missing_by_class: dict[tuple[str, str], list[tuple[str, str, float]]] = defaultdict(list)
    existing_subset = 0
    for i, lo in enumerate(explicit_ids):
        for up in explicit_ids[i + 1:]:
            if (lo, up) in existing_pairs:
                existing_subset += 1
            else:
                missing_by_class[(classes[lo], classes[up])].append((lo, up, float(levels[up].energy_eV) - float(levels[lo].energy_eV)))
    missing_total = sum(len(v) for v in missing_by_class.values())
    total_pairs = len(explicit_ids) * (len(explicit_ids) - 1) // 2
    condition_out: dict[str, Any] = {}
    for mode, te, ne, label in KEY_CONDITIONS:
        solved = solve_cr_condition(m5e20, mode=mode, te_eV=te, total_ar_m3=1e18, ne_m3=ne)
        pops = {sid: float(solved["population_array_m3"][idx]) for idx, sid in enumerate(solved["state_ids"])}
        ne_used = float(solved["ne_m3"])
        turnover: dict[str, float] = defaultdict(float)
        hihi_rates: list[float] = []
        for proc in m5e20.processes:
            rate = evaluate_kinetic_process(proc, te).per_second(ne_used)
            flux = rate * pops.get(proc.from_level_id, 0.0)
            if flux > 0:
                turnover[proc.from_level_id] += flux
            if proc.kind == "excitation" and classes[proc.from_level_id] == "HI_BASE" and classes[proc.to_level_id] == "HI_BASE":
                hihi_rates.append(rate / ne_used if ne_used > 0 else 0.0)
        for tr in m5e20.snapshot.transitions:
            turnover[tr.upper_level_id] += float(tr.einstein_a_s) * pops.get(tr.upper_level_id, 0.0)
        k_ref = float(sorted(hihi_rates)[len(hihi_rates) // 2]) if hihi_rates else 1e-14
        k0 = k_ref * math.exp(0.5 / te)
        class_rows = []
        config_flux: dict[tuple[str, str], float] = defaultdict(float)
        config_pairs: Counter[tuple[str, str]] = Counter()
        for (c_from, c_to), pairs in sorted(missing_by_class.items(), key=lambda item: -len(item[1])):
            gaps = [gap for _lo, _up, gap in pairs]
            proxy_flux = 0.0
            involved_lower: set[str] = set()
            for lo, _up, gap in pairs:
                proxy = pops.get(lo, 0.0) * ne_used * k0 * math.exp(-gap / te)
                proxy_flux += proxy
                involved_lower.add(lo)
                if c_from in ("HI_FG", "HI_SPD_11_15", "HI_SPD_16_20") and c_to in ("HI_FG", "HI_SPD_11_15", "HI_SPD_16_20"):
                    key = (str(levels[lo].configuration), str(levels[_up].configuration))
                    config_flux[key] += proxy
                    config_pairs[key] += 1
            lower_loss = sum(turnover.get(lo, 0.0) for lo in involved_lower)
            class_rows.append({
                "from_class": c_from, "to_class": c_to, "missing_pairs": len(pairs),
                "gap_min_eV": min(gaps), "gap_median_eV": sorted(gaps)[len(gaps) // 2], "gap_max_eV": max(gaps),
                "gap_bins": dict(Counter(_gap_bin(gap) for gap in gaps)),
                "proxy_flux_boltzmann_weighted_m-3_s-1": proxy_flux,
                "proxy_to_existing_total_loss_ratio": proxy_flux / max(lower_loss, 1e-300),
            })
        class_rows.sort(key=lambda row: -row["proxy_flux_boltzmann_weighted_m-3_s-1"])
        top_config_rows = [
            {"from_configuration": key[0], "to_configuration": key[1], "missing_pairs": config_pairs[key], "proxy_flux_m-3_s-1": value}
            for key, value in sorted(config_flux.items(), key=lambda item: -item[1])[:40]
        ]
        condition_out[label] = {
            "mode": mode, "te_eV": te, "ne_m3": ne_used, "reference_median_k_m3_s": k_ref,
            "class_pair_priority": class_rows,
            "top_40_config_pair_proxy": top_config_rows,
        }
    common_data = _common_data_check(m5e15, m5e20, c10hh)
    checks = {
        "pair_count_closes": existing_subset + missing_total == total_pairs,
        "missing_total_matches_review_81471": missing_total == 81471,
        "highhigh_ce_no_longer_missing": ("HI_BASE", "HI_FG") not in missing_by_class and ("HI_FG", "HI_BASE") not in missing_by_class,
        "priority_computed_for_key_conditions": all(label in condition_out for _m, _t, _n, label in KEY_CONDITIONS),
        "truncation_common_data_verified": common_data["shared_levels_identical"] and common_data["common_process_values_identical"] and common_data["m5e15_processes_all_in_m5e20"],
    }
    summary = {
        "milestone": "CR v1.3 M6-01 missing-pair rescreen on M5E20 and truncation common-data verification",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "base_assembly": "docs/CRV13_M5_CORRECTED_ASSEMBLY_SUMMARY.json",
        "base_model": "M5E20_hh_explicit", "base_model_sha256": asm["models"]["M5E20_hh_explicit"]["dataset_sha256"],
        "explicit_state_count": len(explicit_ids), "total_energy_ordered_pairs": total_pairs,
        "existing_excitation_pairs_within_505_states": existing_subset,
        "dataset_excitation_process_count_all_species": sum(1 for p in m5e20.processes if p.kind == "excitation"),
        "missing_excitation_pairs_total": missing_total,
        "missing_class_pair_summary": [
            {"from_class": c_from, "to_class": c_to, "missing_pairs": len(pairs), "gap_min_eV": min(g for _a, _b, g in pairs), "gap_median_eV": sorted(g for _a, _b, g in pairs)[len(pairs) // 2], "gap_max_eV": max(g for _a, _b, g in pairs), "gap_bins": dict(Counter(_gap_bin(g) for _a, _b, g in pairs))}
            for (c_from, c_to), pairs in sorted(missing_by_class.items(), key=lambda item: -len(item[1]))
        ],
        "conditions": condition_out,
        "truncation_common_data_check": common_data,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "Proxy flux uses the transparent Boltzmann gap weighting anchored at 0.5 eV with median HI_BASE->HI_BASE rate; it is a priority indicator only, not a measured contribution or rigorous upper bound.",
            "Only energy-ordered excitation pairs among explicit Ar I states are enumerated; missing classes and top config-pair groups guide M6 FAC chunk selection.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    write_json(TRACKED, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    payload = {
        "run_id": summary["run_id"], "status": summary["status"], "checks": summary["checks"],
        "explicit_states": summary["explicit_state_count"],
        "existing_subset": summary["existing_excitation_pairs_within_505_states"],
        "missing_total": summary["missing_excitation_pairs_total"],
        "missing_classes": [(row["from_class"], row["to_class"], row["missing_pairs"]) for row in summary["missing_class_pair_summary"]],
        "truncation_common_data_check": summary["truncation_common_data_check"],
        "top_classes_ne1e17": [(row["from_class"], row["to_class"], row["missing_pairs"], round(row["proxy_flux_boltzmann_weighted_m-3_s-1"], 3), round(row["proxy_to_existing_total_loss_ratio"], 4)) for row in summary["conditions"]["fixed_Te1.5_ne1e+17"]["class_pair_priority"][:8]],
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

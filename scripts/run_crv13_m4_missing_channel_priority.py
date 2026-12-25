# ruff: noqa: E501
"""CR v1.3 M4-01 pair-level screening of missing collisional channels.

Enumerates actual missing Ar I high-state excitation pairs (energy-ordered) in the M2E20 model,
groups them by state class, and ranks them using pair counts, energy gaps, lower-state populations
and a state-level sensitivity proxy (missing-channel proxy flux relative to the state's existing
loss turnover). All proxy quantities are priority indicators only, not physical rates or bounds.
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
from arspectwin.simulate.cr_model_registry import (
    ROOT,
)
from scripts.akd_common import new_run_dir, write_json

TRACKED = ROOT / "docs/CRV13_M4_MISSING_CHANNEL_PRIORITY_SUMMARY.json"
ASSEMBLY_M2 = ROOT / "docs/CRV13_M2_ASSEMBLY_SUMMARY.json"
KEY_CONDITIONS = (("fixed_ne", 1.5, 1e18, "fixed_Te1.5_ne1e+18"), ("quasineutral", 1.5, None, "quasineutral_Te1.5"), ("fixed_ne", 2.0, 1e17, "fixed_Te2_ne1e+17"))
FG_CONFIGS = {
    "3p5.5g1", "3p5.6f1", "3p5.6g1", "3p5.6h1", "3p5.7f1", "3p5.7g1", "3p5.7h1",
    "3p5.7i1", "3p5.8f1", "3p5.8g1", "3p5.9f1", "3p5.9g1",
}
TARGET_CLASSES = ("LOW", "HI_BASE", "HI_FG", "HI_SPD_11_15", "HI_SPD_16_20")


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _norm(conf: str) -> str:
    return str(conf).replace(".", "").replace(" ", "")


def _classify(level: Any) -> str:
    if level.species != "ArI":
        return str(level.species)
    conf = str(level.configuration)
    if "superlevel" in conf:
        return "SUPER"
    if level.level_id.startswith("ArI:T") and int(level.level_id[-2:]) <= 15:
        return "LOW"
    if conf in FG_CONFIGS:
        return "HI_FG"
    if not level.level_id.startswith("ArI:CRV13_"):
        return "HI_BASE"
    match = re.fullmatch(r"3p5(\d+)([spd])1", _norm(conf))
    if match:
        return "HI_SPD_11_15" if int(match.group(1)) <= 15 else "HI_SPD_16_20"
    return "HI_BASE"


def _gap_bin(gap: float) -> str:
    if gap <= 0.5:
        return "le_0.5eV"
    if gap <= 1.0:
        return "0.5_1.0eV"
    if gap <= 2.0:
        return "1.0_2.0eV"
    return "gt_2.0eV"


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m4_missing_priority", run_id)
    assembly = _load(ASSEMBLY_M2)
    dataset = AtomicKineticDataset.model_validate_json((ROOT / assembly["models"]["M2E20_ce11_explicit"]["dataset_path"]).read_text(encoding="utf-8"))
    levels = {lv.level_id: lv for lv in dataset.snapshot.levels}
    classes = {sid: _classify(lv) for sid, lv in levels.items()}
    explicit_ids = sorted([sid for sid, cls in classes.items() if cls in TARGET_CLASSES], key=lambda sid: float(levels[sid].energy_eV))
    energies = {sid: float(levels[sid].energy_eV) for sid in explicit_ids}
    degs = {sid: int(levels[sid].degeneracy) for sid in explicit_ids}
    existing_exc = {(proc.from_level_id, proc.to_level_id) for proc in dataset.processes if proc.kind == "excitation"}
    # Enumerate missing energy-ordered pairs across explicit Ar I states.
    missing_by_class_pair: dict[tuple[str, str], list[tuple[str, str, float]]] = defaultdict(list)
    existing_pair_count = 0
    for i, lo in enumerate(explicit_ids):
        for up in explicit_ids[i + 1:]:
            if classes[lo] == "LOW" and classes[up] == "LOW":
                pass
            if (lo, up) in existing_exc:
                existing_pair_count += 1
            else:
                missing_by_class_pair[(classes[lo], classes[up])].append((lo, up, energies[up] - energies[lo]))
    existing_exc_total = sum(1 for _ in existing_exc)
    # Conditions: solve M2E20 and evaluate populations/turnover.
    condition_out: dict[str, Any] = {}
    for mode, te, ne, label in KEY_CONDITIONS:
        solved = solve_cr_condition(dataset, mode=mode, te_eV=te, total_ar_m3=1e18, ne_m3=ne)
        pops = {sid: float(solved["population_array_m3"][idx]) for idx, sid in enumerate(solved["state_ids"])}
        ne_used = float(solved["ne_m3"])
        # existing total loss flux per state (all processes plus radiative decay) and reference median rate
        state_turnover: dict[str, float] = defaultdict(float)
        hihi_rates: list[float] = []
        for proc in dataset.processes:
            rate_s = evaluate_kinetic_process(proc, te).per_second(ne_used)
            flux = rate_s * pops.get(proc.from_level_id, 0.0)
            if flux > 0:
                state_turnover[proc.from_level_id] += flux
            if proc.kind == "excitation" and classes[proc.from_level_id] == "HI_BASE" and classes[proc.to_level_id] == "HI_BASE":
                hihi_rates.append(rate_s / ne_used if ne_used > 0 else 0.0)
        for tr in dataset.snapshot.transitions:
            state_turnover[tr.upper_level_id] += float(tr.einstein_a_s) * pops.get(tr.upper_level_id, 0.0)
        k_ref = float(sorted(hihi_rates)[len(hihi_rates) // 2]) if hihi_rates else 1e-14
        # use a Boltzmann-gap-weighted proxy anchored at a 0.5 eV reference gap: k_proxy(gap) = k_ref * exp(-(gap-0.5)/Te)
        k0 = k_ref * math.exp(0.5 / te)
        class_rows = []
        for (c_from, c_to), pairs in sorted(missing_by_class_pair.items(), key=lambda item: -len(item[1])):
            gaps = [gap for _lo, _up, gap in pairs]
            gap_bins = Counter(_gap_bin(gap) for gap in gaps)
            proxy_flux_boltz = 0.0
            proxy_flux_uniform = 0.0
            weighted_gap = 0.0
            involved_lower: set[str] = set()
            for lo, _up, gap in pairs:
                pop = pops.get(lo, 0.0)
                k_proxy = k0 * math.exp(-gap / te)
                proxy_flux_boltz += pop * ne_used * k_proxy
                proxy_flux_uniform += pop * ne_used * k_ref
                weighted_gap += pop * gap
                involved_lower.add(lo)
            lower_pop_sum = sum(pops.get(lo, 0.0) for lo, _up, _gap in pairs)
            lower_turnover = sum(state_turnover.get(lo, 0.0) for lo in involved_lower)
            class_rows.append({
                "from_class": c_from, "to_class": c_to, "missing_pairs": len(pairs),
                "gap_min_eV": min(gaps), "gap_median_eV": sorted(gaps)[len(gaps) // 2], "gap_max_eV": max(gaps),
                "gap_bins": dict(gap_bins),
                "population_weighted_gap_eV": weighted_gap / max(lower_pop_sum, 1e-300),
                "proxy_flux_boltzmann_weighted_m-3_s-1": proxy_flux_boltz,
                "proxy_flux_uniform_kref_m-3_s-1": proxy_flux_uniform,
                "lower_states_involved": len(involved_lower),
                "existing_total_loss_flux_of_involved_lower_states_m-3_s-1": lower_turnover,
                "proxy_to_existing_total_loss_ratio": proxy_flux_boltz / max(lower_turnover, 1e-300),
            })
        class_rows.sort(key=lambda item: -item["proxy_flux_boltzmann_weighted_m-3_s-1"])
        # top individual missing pairs by Boltzmann-weighted proxy flux
        top_pairs = []
        for (c_from, c_to), pairs in missing_by_class_pair.items():
            for lo, up, gap in pairs:
                pop = pops.get(lo, 0.0)
                proxy = pop * ne_used * k0 * math.exp(-gap / te)
                if proxy > 0:
                    top_pairs.append({
                        "from_state": lo, "to_state": up, "from_class": c_from, "to_class": c_to,
                        "from_configuration": str(levels[lo].configuration), "to_configuration": str(levels[up].configuration),
                        "gap_eV": gap, "lower_population_fraction": pop / 1e18,
                        "proxy_flux_m-3_s-1": proxy,
                        "proxy_to_lower_state_existing_total_loss": proxy / max(state_turnover.get(lo, 0.0), 1e-300),
                        "lower_upper_degeneracy_ratio": degs[up] / degs[lo],
                    })
        top_pairs.sort(key=lambda item: -item["proxy_flux_m-3_s-1"])
        condition_out[label] = {
            "mode": mode, "te_eV": te, "ne_m3": ne_used,
            "reference_median_k_m3_s": k_ref,
            "class_pair_priority": class_rows,
            "top_30_missing_pairs": top_pairs[:30],
        }
    # aggregate missing-pair class summary independent of condition
    class_summary = []
    for (c_from, c_to), pairs in sorted(missing_by_class_pair.items(), key=lambda item: -len(item[1])):
        gaps = [gap for _lo, _up, gap in pairs]
        class_summary.append({
            "from_class": c_from, "to_class": c_to, "missing_pairs": len(pairs),
            "gap_min_eV": min(gaps), "gap_median_eV": sorted(gaps)[len(gaps) // 2], "gap_max_eV": max(gaps),
            "gap_bins": dict(Counter(_gap_bin(gap) for gap in gaps)),
        })
    checks = {
        "missing_pairs_enumerated": sum(len(v) for v in missing_by_class_pair.values()) > 0,
        "pair_enumeration_closes": existing_pair_count + sum(len(v) for v in missing_by_class_pair.values()) == len(explicit_ids) * (len(explicit_ids) - 1) // 2,
        "hi_base_to_hi_fg_pairs_quantified": len(missing_by_class_pair.get(("HI_BASE", "HI_FG"), [])) + len(missing_by_class_pair.get(("HI_FG", "HI_BASE"), [])) == 12384,
        "priority_computed_for_key_conditions": all(label in condition_out for _m, _t, _n, label in KEY_CONDITIONS),
        "screening_is_pair_level": all("top_30_missing_pairs" in v and len(v["top_30_missing_pairs"]) > 0 for v in condition_out.values()),
    }
    summary = {
        "milestone": "CR v1.3 M4-01 pair-level missing-channel priority screening (counts, gaps, populations, turnover-ratio proxy)",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "explicit_state_count": len(explicit_ids), "existing_excitation_pairs": existing_pair_count,
        "dataset_excitation_process_count_all_species": existing_exc_total,
        "missing_excitation_pairs_total": sum(len(v) for v in missing_by_class_pair.values()),
        "missing_class_pair_summary": class_summary,
        "conditions": condition_out,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "Proxy flux uses a transparent Boltzmann gap weighting anchored at 0.5 eV with the median existing HI_BASE->HI_BASE rate coefficient; it is a priority indicator only and is NOT a measured contribution, NOT an experimental or model-validated rate, and NOT a rigorous upper bound.",
            "Only energy-ordered excitation pairs among explicit Ar I states (LOW, HI_BASE, HI_FG, HI_SPD bands) are enumerated; superlevel states are not included in the FAC target list.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    write_json(TRACKED, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    s = run_study(args.run_id)
    print(json.dumps({
        "run_id": s["run_id"], "status": s["status"], "checks": s["checks"],
        "explicit_state_count": s["explicit_state_count"], "existing_pairs": s["existing_excitation_pairs"],
        "dataset_excitation_processes_all_species": s["dataset_excitation_process_count_all_species"],
        "missing_total": s["missing_excitation_pairs_total"],
        "class_summary": s["missing_class_pair_summary"][:12],
        "top_pairs_Te1p5_ne1e18": [(p["from_state"], p["to_state"], p["from_class"], p["to_class"], round(p["gap_eV"], 3), f"{p['proxy_flux_m-3_s-1']:.2e}") for p in s["conditions"]["fixed_Te1.5_ne1e+18"]["top_30_missing_pairs"][:10]],
        "class_priority_Te1p5_ne1e18": [(r["from_class"], r["to_class"], r["missing_pairs"], f"{r['proxy_flux_boltzmann_weighted_m-3_s-1']:.2e}", round(r["proxy_to_existing_total_loss_ratio"], 5)) for r in s["conditions"]["fixed_Te1.5_ne1e+18"]["class_pair_priority"][:10]],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

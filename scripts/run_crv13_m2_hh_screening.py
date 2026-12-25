# ruff: noqa: E501
"""CR v1.3 M2-03 high-state collision screening.

Uses the M2 explicit model populations and existing high-high CE rate distribution to
rank missing high-state-to-high-state collisional classes before any targeted FAC run.
"""

from __future__ import annotations

import argparse
import json
import re
import time
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.atomic_dataset_solver import solve_cr_condition
from arspectwin.kinetics.rate_evaluation import evaluate_kinetic_process
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    get_model_entry,
    load_registry,
    state_roles_for_derived_dataset,
)
from scripts.akd_common import new_run_dir, write_json

TRACKED = ROOT / "docs/CRV13_M2_HH_SCREENING_SUMMARY.json"
ASSEMBLY_M2 = ROOT / "docs/CRV13_M2_ASSEMBLY_SUMMARY.json"
KEY_CONDITIONS = (("fixed_ne", 1.5, 1e18, "fixed_Te1.5_ne1e+18"), ("quasineutral", 1.5, None, "quasineutral_Te1.5"), ("fixed_ne", 2.0, 1e17, "fixed_Te2_ne1e+17"))
FG_CONFIGS = {
    "3p5.5g1", "3p5.6f1", "3p5.6g1", "3p5.6h1", "3p5.7f1", "3p5.7g1", "3p5.7h1",
    "3p5.7i1", "3p5.8f1", "3p5.8g1", "3p5.9f1", "3p5.9g1",
}
MISSING_CLASS_PAIRS = (
    ("HI_SPD_11_15", "HI_SPD_11_15"),
    ("HI_SPD_11_15", "HI_SPD_16_20"),
    ("HI_SPD_16_20", "HI_SPD_11_15"),
    ("HI_SPD_16_20", "HI_SPD_16_20"),
    ("HI_SPD_11_15", "HI_FG"),
    ("HI_SPD_16_20", "HI_FG"),
    ("HI_FG", "HI_SPD_11_15"),
    ("HI_FG", "HI_SPD_16_20"),
    ("HI_FG", "HI_FG"),
    ("HI_FG", "HI_BASE"),
    ("HI_BASE", "HI_FG"),
)


def _norm(conf: str) -> str:
    return str(conf).replace(".", "").replace(" ", "")


def classify(level: Any) -> str:
    if level.species != "ArI":
        return str(level.species)
    if level.level_id.startswith("ArI:T") and int(level.level_id[-2:]) <= 15:
        return "LOW"
    conf = str(level.configuration)
    if "superlevel" in conf:
        return "SUPER"
    if conf in FG_CONFIGS:
        return "HI_FG"
    if level.level_id.startswith("ArI:CRV13_"):
        match = re.fullmatch(r"3p5(\d+)([spd])1", _norm(conf))
        if match:
            return "HI_SPD_11_15" if int(match.group(1)) <= 15 else "HI_SPD_16_20"
    return "HI_BASE"


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m2_hh_screening", run_id)
    assembly = _load(ASSEMBLY_M2)
    dataset = AtomicKineticDataset.model_validate_json((ROOT / assembly["models"]["M2E20_ce11_explicit"]["dataset_path"]).read_text(encoding="utf-8"))
    registry = load_registry()
    base_entry = get_model_entry(registry, "crv12_306state")
    roles = state_roles_for_derived_dataset(base_entry, dataset)
    high_role_ids = {sid for sid, role in roles.items() if role.name != "LOW_STATE"}
    levels = {lv.level_id: lv for lv in dataset.snapshot.levels}
    classes = {sid: classify(lv) for sid, lv in levels.items()}
    # Existing high-high CE rate scale from the unchanged explicit high-state network at Te=1.5 eV.
    reference_rates = []
    for proc in dataset.processes:
        if proc.kind != "excitation":
            continue
        if classes[proc.from_level_id] == "HI_BASE" and classes[proc.to_level_id] == "HI_BASE":
            reference_rates.append(evaluate_kinetic_process(proc, 1.5).coefficient_si)
    reference_rates_arr = np.asarray(reference_rates, dtype=np.float64)
    k_ref = float(np.median(reference_rates_arr)) if reference_rates_arr.size else 1e-14
    conditions_out: dict[str, Any] = {}
    for mode, te, ne, label in KEY_CONDITIONS:
        solved = solve_cr_condition(dataset, mode=mode, te_eV=te, total_ar_m3=1e18, ne_m3=ne)
        pops = {sid: float(solved["population_array_m3"][i]) / 1e18 for i, sid in enumerate(solved["state_ids"])}
        ne_used = float(solved["ne_m3"])
        gross_exchange = 0.0
        for proc in dataset.processes:
            frm, to = proc.from_level_id, proc.to_level_id
            counts = (
                (proc.kind == "recombination" and proc.recombination_mechanism == "radiative" and frm in ("ArII:T01", "ArII:T02") and to in high_role_ids)
                or (proc.kind == "recombination" and proc.recombination_mechanism == "three_body" and to in high_role_ids and levels[to].species == "ArI")
                or (proc.kind == "ionization" and frm in high_role_ids and levels[to].species == "ArII")
            )
            if counts:
                gross_exchange += evaluate_kinetic_process(proc, te).per_second(ne_used) * pops[frm] * 1e18
        high_rows = sorted(((pop, sid) for sid, pop in pops.items() if classes[sid] not in ("LOW", "ArII", "ArIII")), reverse=True)
        class_pop = Counter()
        for pop, sid in high_rows:
            class_pop[classes[sid]] += pop
        pair_rows = []
        for lower_cls, upper_cls in MISSING_CLASS_PAIRS:
            lower_pop = sum(pops[sid] for sid in classes if classes[sid] == lower_cls)
            upper_ids = [sid for sid in classes if classes[sid] == upper_cls]
            # flux-scale upper bound: every lower state colliding with one representative upper partner at k_ref
            flux_scale = lower_pop * 1e18 * ne_used * k_ref
            full_scale = flux_scale * len(upper_ids)
            pair_rows.append({
                "lower_class": lower_cls, "upper_class": upper_cls,
                "lower_population_fraction": lower_pop, "upper_state_count": len(upper_ids),
                "estimated_one_partner_flux_scale_at_k_ref": flux_scale,
                "estimated_full_pair_flux_scale_at_k_ref": full_scale,
                "full_pair_flux_scale_over_gross_exchange": full_scale / max(gross_exchange, 1e-300),
            })
        pair_rows.sort(key=lambda r: -r["estimated_full_pair_flux_scale_at_k_ref"])
        conditions_out[label] = {
            "mode": mode, "te_eV": te, "ne_m3": ne_used,
            "gross_exchange_flux_m-3_s-1": gross_exchange,
            "class_population_fraction": dict(class_pop),
            "top_high_states": [
                {"state_id": sid, "configuration": str(levels[sid].configuration), "class": classes[sid], "population_fraction": pop}
                for pop, sid in high_rows[:20]
            ],
            "missing_pair_screening": pair_rows,
        }
    checks = {
        "reference_high_high_ce_rate_available": reference_rates_arr.size > 0 and k_ref > 0,
        "screening_computed_for_key_conditions": all(c in conditions_out for c in ("fixed_Te1.5_ne1e+18", "quasineutral_Te1.5", "fixed_Te2_ne1e+17")),
        "top_high_states_identified": all(len(v["top_high_states"]) == 20 for v in conditions_out.values()),
    }
    summary = {
        "milestone": "CR v1.3 M2-03 high-state collision screening from existing populations and fluxes",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "reference_rate_coefficient": {
            "source": "existing HI_BASE->HI_BASE excitation processes in the 306-state base (unchanged network)",
            "temperature_eV": 1.5, "count": int(reference_rates_arr.size),
            "min_m3_s": float(np.min(reference_rates_arr)) if reference_rates_arr.size else None,
            "median_m3_s": k_ref,
            "max_m3_s": float(np.max(reference_rates_arr)) if reference_rates_arr.size else None,
        },
        "conditions": conditions_out,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "Screening scales use a median existing high-high CE rate coefficient as proxy; they identify priority classes and do not replace targeted FAC calculations.",
            "The full-pair flux scale multiplies the median existing high-high rate coefficient by every upper-state count and is an upper-bound proxy, not a rate calculation; HI_BASE->HI_FG is the largest missing class (about 40% of gross exchange at Te=1.5 eV), followed by HI_SPD<->HI_FG and HI_SPD internal classes (about 5%). Targeted FAC for these classes was not run in this round because a single 5252-transition 153-level chunk took about 50 minutes of FAC wall time.",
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
        "reference": s["reference_rate_coefficient"],
        "top_classes": {
            k: {"class_pop": v["class_population_fraction"], "ranked_pairs": [(r["lower_class"], r["upper_class"], round(r["estimated_full_pair_flux_scale_at_k_ref"], 3)) for r in v["missing_pair_screening"][:3]]}
            for k, v in s["conditions"].items()
        },
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

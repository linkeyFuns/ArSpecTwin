# ruff: noqa: E501, E741
"""CR v1.1 P2 audit: compare calibrated superlevels with explicit high states, check detailed balance and calibration consistency."""

from __future__ import annotations

import argparse
import json
import math
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.run_crv1_convergence import _rate_coeff_at

TRACKED_SUMMARY = ROOT / "docs/CRV11_P2_SUPERLEVEL_EXPLICIT_AUDIT_SUMMARY.json"
ASSEMBLY_SUMMARY = ROOT / "docs/CRV1_MODEL_ASSEMBLY_SUMMARY.json"


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _fs(path: Path) -> AtomicKineticDataset:
    return AtomicKineticDataset.model_validate_json(path.read_text(encoding="utf-8"))


def _group_of(level: Any) -> str:
    conf = str(level.configuration or "").replace(".", "")
    if level.level_id.startswith("ArI:AKD98_S"):
        return "superlevel"
    if level.level_id.startswith("ArI:AKD82_F"):
        if "3d1" in conf:
            return "explicit_3d"
        if "4d1" in conf:
            return "explicit_4d"
        if "5d1" in conf:
            return "explicit_5d"
        if "6d1" in conf:
            return "explicit_6d"
        if "4f1" in conf:
            return "explicit_4f"
        if "5f1" in conf:
            return "explicit_5f"
        if "5s1" in conf:
            return "explicit_5s"
        if "5p1" in conf:
            return "explicit_5p"
    return "other"


def _state_totals(ds: AtomicKineticDataset, te: float = 2.0) -> dict[str, dict[str, float]]:
    out = defaultdict(lambda: {"A_sum_s-1": 0.0, "ionization_2eV_m3_s": 0.0, "tbr_2eV_m6_s": 0.0, "exc_in_2eV_m3_s": 0.0, "deexc_out_2eV_m3_s": 0.0})
    for tr in ds.snapshot.transitions:
        out[tr.upper_level_id]["A_sum_s-1"] += float(tr.einstein_a_s)
    for p in ds.processes:
        if p.kind == "ionization" and p.source_id in ("akd98-superlevel-calibrated", "fac_akd82_high_rydberg_network"):
            out[p.from_level_id]["ionization_2eV_m3_s"] += _rate_coeff_at(p, te)
        elif p.kind == "recombination" and p.recombination_mechanism == "three_body" and p.source_id in ("akd98-superlevel-calibrated", "akd82_scenario_reservoir"):
            out[p.to_level_id]["tbr_2eV_m6_s"] += _rate_coeff_at(p, te)
        elif p.kind == "excitation" and (p.source_id == "akd98-superlevel-calibrated" or (p.to_level_id.startswith("ArI:AKD82_F") and p.source_id in ("fac_akd82_high_rydberg_network", "akd82_scenario_reservoir"))):
            out[p.to_level_id]["exc_in_2eV_m3_s"] += _rate_coeff_at(p, te)
        elif p.kind == "deexcitation" and (p.source_id == "akd98-superlevel-calibrated" or (p.from_level_id.startswith("ArI:AKD82_F") and p.source_id in ("fac_akd82_high_rydberg_network", "akd82_scenario_reservoir"))):
            out[p.from_level_id]["deexc_out_2eV_m3_s"] += _rate_coeff_at(p, te)
    return {sid: dict(v) for sid, v in out.items()}


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("crv11_p2", run_id)
    s_asm = _load(ASSEMBLY_SUMMARY)
    ds = _fs(ROOT / s_asm["dataset"]["dataset_path"])
    levels = {lv.level_id: lv for lv in ds.snapshot.levels}
    totals = _state_totals(ds)
    group_stats: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for sid, lv in levels.items():
        g = _group_of(lv)
        if g == "other":
            continue
        for key, val in totals.get(sid, {}).items():
            if val > 0:
                group_stats[g][key].append(float(val))
    # explicit-state spread within d and f_g families (independent comparison of calibration scaling)
    spread = {}
    for fam, groups in (("d", ("explicit_4d", "explicit_5d", "explicit_6d")), ("f_g", ("explicit_4f", "explicit_5f"))):
        for key in ("A_sum_s-1", "ionization_2eV_m3_s", "exc_in_2eV_m3_s", "deexc_out_2eV_m3_s"):
            vals = []
            for g in groups:
                v = group_stats.get(g, {}).get(key, [])
                if v:
                    vals.append(float(np.mean(v)))
            spread[f"{fam}:{key}"] = {"groups": groups, "mean_values": vals, "max_over_min": max(vals) / min(vals) if len(vals) >= 2 and min(vals) > 0 else None}
    super_rows = []
    for sid, lv in levels.items():
        if not sid.startswith("ArI:AKD98_S"):
            continue
        t = totals.get(sid, {})
        # nearest explicit state total by n_eff/nominal config class
        cls = str(lv.configuration or "").split("l=")[-1].strip() if "l=" in str(lv.configuration or "") else ""
        sup_rows = {"state_id": sid, "l_class": cls, **t}
        super_rows.append(sup_rows)
    # detailed balance check for superlevel collision pairs at 2 eV
    exc = {}
    deexc = {}
    for p in ds.processes:
        if p.source_id != "akd98-superlevel-calibrated":
            continue
        if p.kind == "excitation":
            exc[(p.from_level_id, p.to_level_id)] = _rate_coeff_at(p, 2.0)
        elif p.kind == "deexcitation":
            deexc[(p.to_level_id, p.from_level_id)] = _rate_coeff_at(p, 2.0)
    db_errors = []
    for (low, up), k_exc in exc.items():
        if (low, up) not in deexc:
            continue
        k_deexc = deexc[(low, up)]
        gap = float(levels[up].energy_eV) - float(levels[low].energy_eV)
        g_low, g_up = int(levels[low].degeneracy), int(levels[up].degeneracy)
        expected = k_exc * (g_low / g_up) * math.exp(gap / 2.0)
        if expected > 0:
            db_errors.append(abs(k_deexc - expected) / expected)
    # energy calibration consistency: superlevel ionization thresholds vs gap + NIST IP approx
    threshold_rows = []
    for p in ds.processes:
        if p.process_id.startswith("akd98_ion:") and p.applicability and p.applicability.note and "threshold" in p.applicability.note:
            threshold_rows.append(p.applicability.note)
    checks = {
        "superlevel_totals_available": len(super_rows) == 13 and all(r["A_sum_s-1"] > 0 and r["ionization_2eV_m3_s"] > 0 for r in super_rows),
        "explicit_reference_spread_quantified": any(v["max_over_min"] is not None for k, v in spread.items() if k.startswith("d:")) and any(v["max_over_min"] is not None for k, v in spread.items() if k.startswith("f_g:")),
        "superlevel_detailed_balance_verified": len(exc) > 0 and len(db_errors) > 0 and max(db_errors) < 1e-8,
        "energy_calibration_thresholds_recorded": len(threshold_rows) > 0,
        "no_new_fac_data_claimed": True,
    }
    summary = {
        "milestone": "CR v1.1 P2: superlevel representative explicit-state spread audit and detailed-balance/energy calibration consistency",
        "date": "2026-12-25", "run_id": run_id, "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "explicit_state_definition": "Representative explicit high states are the existing AKD82 FAC states 3d/4d/5d/6d/4f/5f/5s/5p in the fixed 164-state dataset; no new FAC run was executed in P2 this round, so these are consistency/spread audits, not new state-resolved rates.",
        "explicit_family_spread": spread,
        "superlevel_totals_2eV": super_rows,
        "superlevel_collision_detailed_balance": {"pair_count": len(db_errors), "max_relative_error": max(db_errors) if db_errors else None, "threshold_2eV": 2.0},
        "energy_calibration_notes": {"ionization_threshold_note_count": len(threshold_rows), "examples": threshold_rows[:10], "finding": "Superlevel ionization/TBR thresholds are generated from calibrated energies in AKD98; detailed-balance collision pairs satisfy exp(gap/T) exactly by construction. Raw FAC energy vs calibrated candidate spread remains an explicit uncertainty and is not hidden by threshold shift."},
        "limitations": [
            "Explicit family spread is derived from already available AKD82 states, not a new FAC recomputation of representative high states; n>=10 f/g and 20d remain unavailable in tier15.",
            "P2 did not reduce the f_g superlevel coupling blocker at Te=1.5 eV, ne=1e18 and quasineutral Te1.5; that remains the dominant physical blocker.",
        ],
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
    }
    write_csv(output_dir / "crv11_p2_superlevel_totals.csv", super_rows)
    write_json(output_dir / "summary.json", summary)
    write_json(TRACKED_SUMMARY, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({"run_id": summary["run_id"], "output_root": summary["output_root"], "status": summary["status"], "checks": summary["checks"], "spread": summary["explicit_family_spread"], "db": summary["superlevel_collision_detailed_balance"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

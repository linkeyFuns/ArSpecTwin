# ruff: noqa: E501
"""CR v1.3 M10-03 controlled high-n/high-l RR tail closure variants and missing-branch audit.

Builds explicit model variants on the frozen M10 final model:
  tail_n20plus: adds empirical n=21..30 RR tail (3.41755e-21 m3/s at 2 eV)
  tail_n20plus_highl: adds n=21..30 tail plus high-l missing n=10..19 estimate (7.909e-22 at 2 eV)
Tail temperature dependence is a power law fitted to AKD-97 tier15 1.5/2/3 eV values.
Rates are distributed over explicit n=20 s/p/d ArI sink levels by degeneracy from ArII:T01/T02
and are explicitly labeled as controlled closure variants, not measured state-resolved tails.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from datetime import date
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset, KineticProcess
from arspectwin.schemas import LicenseStatus, SourceRecord
from arspectwin.simulate.cr_metrics import solve_and_measure
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    get_model_entry,
    load_registry,
    state_roles_for_derived_dataset,
)
from scripts.akd_common import new_run_dir, write_json
from scripts.run_crv13_m4_regression import (
    TOTAL,
    _all_conditions,
    _pair_row,
    _read_json,
    _snapshot,
)

TRACKED = ROOT / "docs/CRV13_M10_TAIL_VARIANTS_SUMMARY.json"
M10_CROSS = ROOT / "docs/CRV13_M10_SPD_CROSS_FULLBAND_SUMMARY.json"
M10_GAP = ROOT / "docs/CRV13_M10_AR2_3D_GAP_SUMMARY.json"
M9_TAIL = ROOT / "docs/CRV13_M9_TAIL_RECOMBINATION_SUMMARY.json"
M9_BRANCH = ROOT / "docs/CRV13_M9_IONIZATION_BRANCH_TBR_SUMMARY.json"
AKD97 = ROOT / "docs/AKD_97_RR_HIGH_L_N_SUMMARY.json"
NEW_SOURCE_ID = "crv13-m10-empirical-highn-tail"
TE_GRID = tuple(round(1.0 + 0.25 * i, 2) for i in range(15))


def _tail_rate_series(tail_2ev: float, akd97: dict[str, Any]) -> tuple[list[float], float]:
    tier = akd97["tier15"]
    temps = np.asarray([1.5, 2.0, 3.0], dtype=np.float64)
    rates = np.asarray([float(tier["rr_rate_at_1p5eV_m3_s"]), float(tier["rr_rate_at_2eV_m3_s"]), float(tier["rr_rate_at_3eV_m3_s"])], dtype=np.float64)
    slope, intercept = np.polyfit(np.log(temps), np.log(rates), 1)
    vals = tail_2ev * (np.asarray(TE_GRID, dtype=np.float64) / 2.0) ** float(slope)
    return [float(v) for v in vals], float(slope)


def _add_tail_variant(base: AtomicKineticDataset, total_rate_2ev: float, akd97: dict[str, Any], target_cfg_prefix: str = "3p5.20", tag: str = "tail") -> tuple[AtomicKineticDataset, dict[str, Any]]:
    targets = [lv for lv in base.snapshot.levels if lv.species == "ArI" and str(lv.configuration).replace(".", "").startswith("3p520")]
    if not targets:
        raise ValueError("no n=20 target levels for tail sink")
    deg_sum = float(sum(int(lv.degeneracy) for lv in targets))
    series, slope = _tail_rate_series(total_rate_2ev, akd97)
    source_id = f"{NEW_SOURCE_ID}-{tag}"
    new_procs = list(base.processes)
    existing = {p.process_id for p in new_procs}
    added = []
    for parent in ("ArII:T01", "ArII:T02"):
        for lv in targets:
            frac = float(lv.degeneracy) / deg_sum
            vals = tuple(float(v) * frac for v in series)
            pid = f"crv13_m10_emp_rr_tail:{tag}:{parent}->{lv.level_id}"
            if pid in existing:
                continue
            proc = KineticProcess(
                process_id=pid, from_level_id=parent, to_level_id=lv.level_id, kind="recombination",
                recombination_mechanism="radiative", quantity="maxwellian_rate", unit="m3/s",
                axis="electron_temperature_eV", grid_eV=TE_GRID, values=vals, source_id=source_id,
                applicability=base.processes[0].applicability.model_copy(update={"note": f"CR v1.3 M10 controlled empirical high-n/high-l RR tail variant ({tag}); sink proxy over n=20 s/p/d explicit levels by degeneracy; research only"}),
            )
            new_procs.append(proc)
            added.append(proc)
    sources = list(base.snapshot.sources)
    if all(s.source_id != source_id for s in sources):
        h = hashlib.sha256((f"crv13-m10-tail:{tag}:{total_rate_2ev}").encode()).hexdigest()
        sources.append(SourceRecord(source_id=source_id, source_version="crv13-m10-tail-variant-2026-12-27", access_date=date(2026, 12, 27), source_hash=f"sha256:{h}", license_status=LicenseStatus.UNKNOWN))
    snapshot = base.snapshot.model_copy(update={"snapshot_id": str(base.snapshot.snapshot_id) + f"-m10-{tag}", "sources": tuple(sources)})
    model = base.model_copy(update={"snapshot": snapshot, "processes": tuple(new_procs)})
    meta = {
        "tag": tag, "total_rate_2ev_m3_s": total_rate_2ev,
        "rate_scope": "effective per-parent group coefficient applied in full to each of ArII:T01 and ArII:T02",
        "summed_process_coefficient_2ev_m3_s": 2.0 * total_rate_2ev,
        "summed_process_coefficient_note": "two ground fine-structure parents each receive the per-parent effective coefficient; the raw sum of added process coefficients is 2x the per-parent AKD-97 tier15-normalized effective rate",
        "temperature_power_law_exponent": slope, "rates_m3_s": series,
        "parent_states": ["ArII:T01", "ArII:T02"], "target_count": len(targets), "target_degeneracy_sum": deg_sum,
        "target_config_prefix": target_cfg_prefix, "added_process_count": len(added),
        "added_process_ids": [p.process_id for p in added[:4]],
        "method": "Controlled empirical tail variant: rates from M9 AKD-97 n=10..19 power-law extrapolation (n>20) and optional high-l missing estimate; T scaling fitted to AKD-97 tier15 1.5/2/3 eV; distributed by degeneracy over explicit n=20 s/p/d target levels from ArII:T01/T02; not state-resolved measured rates.",
    }
    return model, meta


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m10_tail_variants", run_id)
    for path in (M10_CROSS, M10_GAP, M9_TAIL, M9_BRANCH, AKD97):
        if not path.is_file():
            raise FileNotFoundError(f"missing M10 tail input: {path}")
    registry = load_registry()
    base_entry = get_model_entry(registry, "crv12_306state")
    cross = _read_json(M10_CROSS)
    base_path = ROOT / cross["model"]["dataset_path"]
    if not base_path.is_file():
        raise FileNotFoundError(f"M10 final model missing: {base_path}")
    if sha256_file(base_path) != cross["model"]["dataset_sha256"]:
        raise ValueError("M10 final model hash mismatch")
    base = AtomicKineticDataset.model_validate_json(base_path.read_text(encoding="utf-8"))
    tail = _read_json(M9_TAIL)["rr_tail_empirical"]
    tail_2 = float(tail["predicted_tail_n21_30_m3_s_at_2eV"])
    highl_2 = float(tail["missing_high_l_n10_19_estimate_m3_s_at_2eV"])
    akd97 = _read_json(AKD97)
    variants = {"base_m10_final": (base, {"tag": "base", "note": "frozen M10 final model, no empirical high-n/high-l tail added"})}
    v1, m1 = _add_tail_variant(base, tail_2, akd97, tag="n20plus")
    v2, m2 = _add_tail_variant(base, tail_2 + highl_2, akd97, tag="n20plus_highl")
    variants["tail_n20plus"] = (v1, m1)
    variants["tail_n20plus_highl"] = (v2, m2)
    # Missing-branch audit from M9 and M10 gap summaries + process-level verification in base.
    m9_abs = _read_json(M9_BRANCH)["absent_fac_branch_blocks"]
    m10_abs = _read_json(M10_GAP)["absent_fac_branch_blocks"]
    zero_ion_ids = sorted(p.process_id for p in base.processes if p.kind == "ionization" and not any(v > 0 for v in p.values))
    all_conditions = _all_conditions()
    condition_names = [c["condition"] for c in all_conditions]
    snaps: dict[str, dict[str, dict[str, Any]]] = {}
    for label, (ds, _meta) in variants.items():
        roles = state_roles_for_derived_dataset(base_entry, ds)
        per = {}
        for cond in all_conditions:
            per[cond["condition"]] = _snapshot(ds, solve_and_measure(ds, roles=roles, mode=cond["mode"], te_eV=cond["te_eV"], ne_m3=cond["ne_m3"], total_ar_m3=TOTAL))
        snaps[label] = per
        print(f"M10-03 tail variant solved {label} 12 conditions", flush=True)
    impacts = {}
    for label in ("tail_n20plus", "tail_n20plus_highl"):
        impacts[label] = {}
        for cond in all_conditions:
            cond_name = cond["condition"]
            row = _pair_row(snaps["base_m10_final"][cond_name], snaps[label][cond_name], "base_m10_final", label, cond)
            impacts[label][cond_name] = {
                "fraction_delta_signed_pp": row["fraction_delta_signed_pp"],
                "charge_fraction_max_abs_change_pp": row["charge_fraction_max_abs_change_pp"],
                "visible_NIR_abs_relative_change": row["visible_NIR_abs_relative_change"],
                "main_nonweak_line_max_abs_relative_change": row["main_nonweak_line_max_abs_relative_change"],
                "net_high_effective_rate_abs_relative_change": row["net_high_effective_rate_abs_relative_change"],
                "all_criteria_met": row["all_criteria_met"],
            }
    checks = {
        "base_model_hash_matches_m10_cross": sha256_file(base_path) == cross["model"]["dataset_sha256"],
        "two_tail_variants_added_explicit_processes": m1["added_process_count"] > 0 and m2["added_process_count"] > 0,
        "tail_process_values_positive": all(v > 0 for v in m1["rates_m3_s"]) and all(v > 0 for v in m2["rates_m3_s"]),
        "missing_branch_audit_matches_model_zeros": len(m9_abs["branches"]) == 9 and len(m10_abs["branches"]) == 5 and len(zero_ion_ids) == 14,
        "all_12_condition_impact_computed": len(impacts) == 2 and all(len(v) == len(condition_names) == 12 for v in impacts.values()),
    }
    summary = {
        "milestone": "CR v1.3 M10-03 controlled high-n/high-l RR tail closure variants and missing-branch audit",
        "date": "2026-12-27", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "base_model": {"dataset_path": base_path.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(base_path)},
        "tail_inputs_2ev_m3_s": {"m9_n21_30_empirical_tail": tail_2, "m9_high_l_missing_n10_19": highl_2, "akd97_tier15_1p5_2_3eV": [akd97["tier15"]["rr_rate_at_1p5eV_m3_s"], akd97["tier15"]["rr_rate_at_2eV_m3_s"], akd97["tier15"]["rr_rate_at_3eV_m3_s"]]},
        "variants": {k: {"meta": v[1], "process_count": len(v[0].processes)} for k, v in variants.items()},
        "missing_branch_audit": {
            "m9_absent_branch_blocks": m9_abs, "m10_3d_absent_branch_blocks": m10_abs,
            "zero_valued_ionization_process_count": len(zero_ion_ids), "zero_valued_ionization_process_ids": zero_ion_ids,
            "handling": "zero-valued absent FAC branches are explicitly retained for final-state indexing and disclosed; 9+5=14 zero-valued ionization entries are audited in the frozen M10 model",
        },
        "all_condition_impact_vs_base": impacts,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "Tail variants use a degenerate statistical sink over explicit n=20 s/p/d target levels as a controlled closure proxy; they do not claim state-resolved n>20 levels or measured branching.",
            "High-l missing n=10..19 estimate is an approximate shell-ratio extrapolation with factor-2 uncertainty; tail temperature scaling is fitted to AKD-97 tier15 1.5/2/3 eV.",
            "All values are theoretical research candidates; no experimental validation.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    write_json(TRACKED, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    result = run_study(args.run_id)
    print(json.dumps({"run_id": result["run_id"], "status": result["status"], "checks": result["checks"], "variants": {k: {kk: vv for kk, vv in v["meta"].items() if kk != "rates_m3_s"} for k, v in result["variants"].items()}, "impact": result["all_condition_impact_vs_base"], "missing_branch_audit": result["missing_branch_audit"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

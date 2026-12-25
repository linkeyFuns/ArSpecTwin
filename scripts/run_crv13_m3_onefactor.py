# ruff: noqa: E501
"""CR v1.3 M3-02 one-factor channel substitution on the updated M2 data.

Starting from the frozen 306-state baseline (B306), replace one channel category at a
time (radiative recombination, radiative cascade, ionization + paired TBR, collisional
excitation/deexcitation) for the n=11-20 superlevels with the M2 aggregated explicit
channels, then measure the response at key conditions.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.simulate.cr_metrics import compare_cr_metrics, solve_and_measure
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    get_model_entry,
    load_registry,
    state_roles_for_derived_dataset,
    verify_model_dataset,
)
from scripts.akd_common import new_run_dir, write_json

TRACKED = ROOT / "docs/CRV13_M3_ONEFACTOR_SUMMARY.json"
ASSEMBLY = ROOT / "docs/CRV13_M2_ASSEMBLY_SUMMARY.json"
KEY_CONDITIONS = (("fixed_ne", 1.5, 1e18, "fixed_Te1.5_ne1e+18"), ("quasineutral", 1.5, None, "quasineutral_Te1.5"))
CATEGORIES = {
    "F_RR": ("rr",),
    "F_radiative_cascade": ("radiative",),
    "F_ion_TBR": ("ion_tbr",),
    "F_collisional": ("collisional",),
}


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _category_of_process(proc: dict[str, Any]) -> str | None:
    if proc["kind"] == "recombination" and proc.get("recombination_mechanism") == "radiative":
        return "rr"
    if proc["kind"] == "recombination" and proc.get("recombination_mechanism") == "three_body":
        return "ion_tbr"
    if proc["kind"] == "ionization":
        return "ion_tbr"
    if proc["kind"] in ("excitation", "deexcitation"):
        return "collisional"
    return None


def _build_factor(base: AtomicKineticDataset, aggregated: AtomicKineticDataset, super_ids: set[str], categories: tuple[str, ...], snapshot_id: str) -> AtomicKineticDataset:
    base_payload = base.model_dump(mode="json")
    agg_payload = aggregated.model_dump(mode="json")
    base_trans = base_payload["snapshot"]["transitions"]
    agg_trans = agg_payload["snapshot"]["transitions"]
    base_procs = base_payload["processes"]
    agg_procs = agg_payload["processes"]

    def touches_super(a: str, b: str) -> bool:
        return a in super_ids or b in super_ids

    def keep_base_process(proc: dict[str, Any]) -> bool:
        if not touches_super(proc["from_level_id"], proc["to_level_id"]):
            return True
        return _category_of_process(proc) not in categories

    def keep_base_transition(trans: dict[str, Any]) -> bool:
        if not touches_super(trans["upper_level_id"], trans["lower_level_id"]):
            return True
        return "radiative" not in categories

    def take_agg_process(proc: dict[str, Any]) -> bool:
        return touches_super(proc["from_level_id"], proc["to_level_id"]) and _category_of_process(proc) in categories

    def take_agg_transition(trans: dict[str, Any]) -> bool:
        return touches_super(trans["upper_level_id"], trans["lower_level_id"]) and "radiative" in categories

    payload = dict(base_payload)
    payload["snapshot"] = dict(base_payload["snapshot"])
    payload["snapshot"]["snapshot_id"] = snapshot_id
    payload["snapshot"]["transitions"] = [t for t in base_trans if keep_base_transition(t)] + [t for t in agg_trans if take_agg_transition(t)]
    payload["processes"] = [p for p in base_procs if keep_base_process(p)] + [p for p in agg_procs if take_agg_process(p)]
    payload["snapshot"]["sources"] = [s for s in base_payload["snapshot"]["sources"] if s["source_id"] != "crv13-m2-super-reduced"] + [s for s in agg_payload["snapshot"]["sources"] if s["source_id"] == "crv13-m2-super-reduced"]
    return AtomicKineticDataset.model_validate(payload)


def _summary_metrics(measured: dict[str, Any]) -> dict[str, Any]:
    return {
        "fractions": measured["fractions"],
        "low_state_population_fractions": {
            "ground_T01": measured["populations_m3"].get("ArI:T01", 0.0) / 1e18,
            "metastable_T02_T04": (measured["populations_m3"].get("ArI:T02", 0.0) + measured["populations_m3"].get("ArI:T04", 0.0)) / 1e18,
            "resonance_T03_T05": (measured["populations_m3"].get("ArI:T03", 0.0) + measured["populations_m3"].get("ArI:T05", 0.0)) / 1e18,
        },
        "ne_m3": measured["ne_m3"],
        "visible_NIR_300_900_line_sum_W_m2_sr": measured["visible_NIR_300_900_line_sum_W_m2_sr"],
        "visible_line_radiances_W_m2_sr": measured["visible_line_radiances_W_m2_sr"],
        "main_lines": measured["main_lines"],
        "key_ratio_ArII_480p74_over_434p93": measured["key_ratio_ArII_480p74_over_434p93"],
        "key_ratio_ArI_811p75_over_750p59": measured["key_ratio_ArI_811p75_over_750p59"],
        "tagged_RR_cascade_survival": measured["tagged_RR_cascade_survival"],
        "gross_and_net_diagnostics": measured["gross_and_net_diagnostics"],
        "channel_fluxes_m-3_s-1": measured["channel_fluxes_m-3_s-1"],
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m3_onefactor", run_id)
    registry = load_registry()
    base_entry = get_model_entry(registry, "crv12_306state")
    base = verify_model_dataset(base_entry)
    assembly = _load(ASSEMBLY)
    aggregated = AtomicKineticDataset.model_validate_json((ROOT / assembly["models"]["M2R20_ce11_reduced"]["dataset_path"]).read_text(encoding="utf-8"))
    super_ids = {"ArI:AKD98_S11_15_s", "ArI:AKD98_S11_15_p", "ArI:AKD98_S11_15_d", "ArI:AKD98_S16_20_s", "ArI:AKD98_S16_20_p", "ArI:AKD98_S16_20_d"}
    models: dict[str, AtomicKineticDataset] = {"B306_baseline": base, "M2R20_all_categories": aggregated}
    for name, categories in CATEGORIES.items():
        models[name] = _build_factor(base, aggregated, super_ids, categories, f"crv13-m3-onefactor-{name}")
    results: dict[str, dict[str, Any]] = {}
    timing: dict[str, float] = {}
    for name, ds in models.items():
        roles = state_roles_for_derived_dataset(base_entry, ds)
        t0 = time.perf_counter()
        per_condition = {}
        for mode, te, ne, label in KEY_CONDITIONS:
            measured = solve_and_measure(ds, roles=roles, mode=mode, te_eV=te, ne_m3=ne, total_ar_m3=1e18)
            per_condition[label] = _summary_metrics(measured)
        results[name] = per_condition
        timing[name] = time.perf_counter() - t0
        print(f"M3 one-factor solved {name} in {timing[name]:.1f}s", flush=True)
    comparison: dict[str, Any] = {}
    for name in CATEGORIES:
        comparison[name] = {}
        for _mode, _te, _ne, label in KEY_CONDITIONS:
            cmp = compare_cr_metrics(results["B306_baseline"][label], results[name][label])
            channel = results[name][label]["channel_fluxes_m-3_s-1"]
            exchange = channel.get("RR_to_high", 0.0) + channel.get("TBR_to_high", 0.0) + channel.get("high_reionization_to_ArII", 0.0)
            prev_net = results["B306_baseline"][label]["gross_and_net_diagnostics"]["net_high_RR_plus_TBR_minus_reion_flux"]
            next_net = results[name][label]["gross_and_net_diagnostics"]["net_high_RR_plus_TBR_minus_reion_flux"]
            comparison[name][label] = {
                "fraction_delta_signed_pp": {sp: cmp["fraction_delta"][sp] * 100.0 for sp in ("ArI", "ArII", "ArIII")},
                "charge_fraction_max_abs_change_pp": cmp["charge_fraction_max_change_pp"],
                "visible_NIR_abs_relative_change": cmp["visible_NIR_relative_change"],
                "visible_NIR_signed_relative_change": (results[name][label]["visible_NIR_300_900_line_sum_W_m2_sr"] - results["B306_baseline"][label]["visible_NIR_300_900_line_sum_W_m2_sr"]) / results["B306_baseline"][label]["visible_NIR_300_900_line_sum_W_m2_sr"],
                "net_high_effective_rate_abs_relative_change": cmp["net_high_effective_rate_relative_change"],
                "net_high_effective_rate_signed_relative_change": (next_net - prev_net) / abs(prev_net) if prev_net else None,
                "tagged_cascade_abs_relative_change": cmp["tagged_cascade_effective_rate_relative_change"],
                "net_high_flux_abs_delta_m-3_s-1": abs(next_net - prev_net),
                "net_high_flux_delta_over_gross_exchange": abs(next_net - prev_net) / max(exchange, 1e-300),
                "criteria": cmp["criteria"], "all_criteria_met": cmp["all_criteria_met"],
                "undefined_relative_changes": cmp["undefined_relative_changes"],
            }
    checks = {
        "all_factor_models_built_and_solved": all(name in results for name in (*CATEGORIES, "B306_baseline", "M2R20_all_categories")),
        "factor_models_keep_306_levels": all(len(models[name].snapshot.levels) == 306 for name in CATEGORIES),
        "comparison_complete": all(len(v) == len(KEY_CONDITIONS) for v in comparison.values()),
    }
    summary = {
        "milestone": "CR v1.3 M3-02 one-factor channel substitution on the updated M2 data (RR, radiative cascade, ionization+TBR, collisional)",
        "date": "2026-12-26", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "model_counts": {name: {"levels": len(ds.snapshot.levels), "transitions": len(ds.snapshot.transitions), "processes": len(ds.processes)} for name, ds in models.items()},
        "solve_seconds": timing,
        "one_factor_vs_B306": comparison,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": ["One-factor categories are substituted for the six n=11-20 superlevels only, with the M2 aggregated explicit channels replacing the frozen base superlevel channels.", "Structural sensitivities only; not confidence intervals or experimental uncertainty."],
    }
    write_json(out_dir / "summary.json", summary)
    write_json(TRACKED, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    s = run_study(args.run_id)
    print(json.dumps({"run_id": s["run_id"], "status": s["status"], "checks": s["checks"], "comparison": {k: {c: {"max_pp": v["charge_fraction_max_abs_change_pp"], "vis": v["visible_NIR_abs_relative_change"], "net": v["net_high_effective_rate_abs_relative_change"]} for c, v in row.items()} for k, row in s["one_factor_vs_B306"].items()}}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

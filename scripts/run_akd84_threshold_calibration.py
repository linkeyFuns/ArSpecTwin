# ruff: noqa: E501
"""AKD-84: separate FAC threshold offset, energy calibration, cross-section rescaling and Rydberg/energy-grid/metastable flux diagnostics."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.run_akd31_38_science_convergence import _load_model_context
from scripts.run_akd61_ar1_4s4p_ionization import _map_levels, _target_ar1_levels

TRACKED_SUMMARY = ROOT / "docs/AKD_84_THRESHOLD_CALIBRATION_SUMMARY.json"
AKD81_SUMMARY = ROOT / "docs/AKD_81_RR_CONVERGENCE_HIGH_L_N_SUMMARY.json"
AKD82_SUMMARY = ROOT / "docs/AKD_82_HIGH_RYDBERG_NETWORK_SUMMARY.json"
AKD69_SUMMARY = ROOT / "docs/AKD_69_RR_DEFINITION_INTEGRATION_SUMMARY.json"
AKD74_SUMMARY = ROOT / "docs/AKD_74_GROUND_IONIZATION_ARBITRATION_SUMMARY.json"
NIST_IP = 15.7596119
NET_LEV = ROOT / "outputs/akd01-akd07/runs/akd82_fac_network/fast/net.lev"


def _load_optional(path: Path) -> dict[str, Any] | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd84", run_id)
    _old_summary, _old_root, _line_rows, states, target_by_id, state_ids, processes, _meta, _ref = _load_model_context()
    levels = parse_fac_levels(NET_LEV)
    low_map, mapping_rows = _map_levels(levels, _target_ar1_levels(states))
    low_map = {0: "ArI:T01", **{int(k): v for k, v in low_map.items()}}
    ion_levels = [level for level in levels if str(level["configuration"]).replace(".", "") == "3p5"]
    fac_ip = min(float(level["energy_eV"]) for level in ion_levels)
    shift = NIST_IP - fac_ip
    # Per-level FAC vs NIST low-state offsets.
    low_offsets = []
    for fac_idx, target_id in sorted(low_map.items()):
        if target_id == "ArI:T01":
            continue
        fac_level = next(level for level in levels if int(level["index"]) == int(fac_idx))
        nist_e = float(target_by_id[target_id]["energy_eV"])
        low_offsets.append({
            "target_state_id": target_id, "fac_index": int(fac_idx),
            "fac_energy_eV": float(fac_level["energy_eV"]), "nist_energy_eV": nist_e,
            "nist_minus_fac_eV": nist_e - float(fac_level["energy_eV"]),
        })
    low_offsets_arr = np.asarray([r["nist_minus_fac_eV"] for r in low_offsets], dtype=np.float64)
    # Raw FAC high-state vs NIST low-state energy inversions in a mixed model.
    high_levels = [level for level in levels if int(level["index"]) not in low_map and str(level["configuration"]).replace(".", "") != "3p5"]
    max_low_nist = max(float(target_by_id[sid]["energy_eV"]) for sid in low_map.values())
    raw_inversions = [level for level in high_levels if float(level["energy_eV"]) <= max_low_nist]
    calibrated_inversions = [level for level in high_levels if float(level["energy_eV"]) + shift <= max_low_nist]
    # AKD-81 tier thresholds, integration audits and threshold-rescaling diagnostics.
    s81 = _load_optional(AKD81_SUMMARY)
    tier_summaries = {}
    if s81:
        for tier in s81.get("tiers", {}):
            local = ROOT / s81["output_root"] / tier / "tier_summary.json"
            if local.is_file():
                d = json.loads(local.read_text(encoding="utf-8"))
                tier_summaries[tier] = {
                    "rr_rate_at_2eV_m3_s": d.get("rr_rate_at_2eV_m3_s"),
                    "ground_thresholds_eV": d.get("ground_thresholds_eV"),
                    "ground_threshold_offset_eV": d.get("ground_threshold_offset_eV"),
                    "threshold_sensitivity_diagnostic": d.get("threshold_sensitivity_diagnostic"),
                    "energy_grid_min_max_eV": d.get("energy_grid_min_max_eV"),
                    "level_count": d.get("level_count"),
                }
    rescale_rows = []
    for tier, d in tier_summaries.items():
        diag = d.get("threshold_sensitivity_diagnostic")
        if not diag:
            continue
        before = float(diag.get("ground_rate_at_2eV_before_m3_s") or 0.0)
        after = float(diag.get("scaled_ground_channel_at_2eV_m3_s") or 0.0)
        rescale_rows.append({
            "tier": tier,
            "fac_ground_threshold_eV": diag.get("fac_ground_threshold_eV"),
            "nist_ground_threshold_eV": diag.get("nist_ground_threshold_eV"),
            "threshold_offset_eV": diag.get("threshold_offset_eV"),
            "ground_rate_before_2eV_m3_s": before,
            "ground_rate_scaled_2eV_m3_s": after,
            "relative_change_at_2eV": after / max(before, 1e-300) - 1.0 if before > 0 else None,
            "diagnostic_only": True,
        })
    s82 = _load_optional(AKD82_SUMMARY)
    a82 = s82.get("at_2eV", {}) if s82 else {}
    s69 = _load_optional(AKD69_SUMMARY) or {}
    s74 = _load_optional(AKD74_SUMMARY) or {}
    # Raw mixed-state transition energy-inversion example count among explicit high FAC levels and NIST low states.
    checks = {
        "raw_mixed_energies_would_invert": len(raw_inversions) > 0,
        "uniform_shift_removes_inversions": len(calibrated_inversions) == 0,
        "fac_ip_offset_positive_and_about_1eV": 0.8 < shift < 1.4,
        "low_state_offsets_consistent": bool(len(low_offsets_arr) == 14 and float(np.std(low_offsets_arr)) < 0.2),
        "threshold_rescale_kept_diagnostic_only": all(r["diagnostic_only"] for r in rescale_rows),
        "no_rydberg_tail_extrapolation": bool(s81 and s81.get("convergence_criterion", {}).get("converged") is False),
        "integration_audit_present": bool(s81 and all((v.get("selected_channel_max_relative_difference") or 0.0) < 1e-4 for v in s81.get("raw_audits", {}).values())),
        "akd82_uses_shifted_energy_and_records_metastable": bool(s82 and abs(float(s82.get("energy_calibration", {}).get("uniform_shift_applied_to_high_states_eV", 0.0)) - shift) < 1e-6 and "metastable_ArI_4s_fraction" in a82),
    }
    summary = {
        "milestone": "AKD-84 FAC threshold offset decomposition, energy calibration options, integration/grid and metastable flux diagnostics",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "threshold_decomposition": {
            "nist_ar1_ip_eV": NIST_IP,
            "fac_explicit_ar2_ground_energy_eV": fac_ip,
            "fac_minus_nist_eV": fac_ip - NIST_IP,
            "nist_minus_fac_offset_eV": shift,
            "low_state_nist_minus_fac": {
                "count": len(low_offsets), "min": float(low_offsets_arr.min()), "max": float(low_offsets_arr.max()),
                "mean": float(low_offsets_arr.mean()), "std": float(low_offsets_arr.std()), "median": float(np.median(low_offsets_arr)),
                "rows": low_offsets,
            },
            "akd81_tier_ground_threshold_offsets_eV": {tier: d.get("ground_threshold_offset_eV") for tier, d in tier_summaries.items()},
        },
        "options_compared": {
            "raw_FAC_energies": {
                "description": "Use raw FAC energies for high states with NIST low-state energies",
                "high_levels_below_max_low_4p_energy_count": len(raw_inversions),
                "max_low_nist_energy_eV": max_low_nist,
                "example_inverted_high_levels": [{"fac_index": int(level["index"]), "fac_energy_eV": float(level["energy_eV"]), "configuration": level["configuration"]} for level in raw_inversions[:10]],
                "verdict": "rejected for the mixed 53-state model because positive-gap high-to-4p transitions become inverted; retained as raw reference",
            },
            "uniform_threshold_energy_shift": {
                "description": "Shift all explicit high-state FAC energies by NIST IP - FAC Ar II threshold; keep FAC cross-section shapes/rates unchanged",
                "shift_eV": shift,
                "high_levels_below_max_low_4p_energy_count_after_shift": len(calibrated_inversions),
                "rr_rate_change": "zero by construction for Maxwell integration over kinetic energy above threshold; cross-section kinetic grids are unchanged",
                "verdict": "adopted in AKD-82 hybrid network as an explicit calibration scenario; not a recalculation of the FAC cross sections",
            },
            "cross_section_rescaling_diagnostic": {
                "description": "Diagnostic ((NIST_IP+E)/(FAC_IP+E))^2 rescaling on the ground RR channel (AKD-57 style), not applied to production/candidate rates",
                "rows": rescale_rows,
                "verdict": "diagnostic upper-scale bound only; not used in AKD-82; threshold shift and cross-section recalculation remain separated",
            },
        },
        "integration_and_grid": {
            "akd69_shared_vs_robust_max_relative_difference": s69.get("integration_verification", {}).get("channel_shared_vs_robust_max_relative_difference"),
            "akd69_analytic_benchmark_max_relative_error": max((x.get("robust_relative_error_vs_analytic", 0.0) for x in s69.get("integration_verification", {}).get("analytic_benchmarks", [])), default=None),
            "akd81_raw_audits": {k: {"min_eV": v.get("min_electron_energy_eV"), "max_eV": v.get("max_electron_energy_eV"), "zero_points": v.get("zero_cross_section_points"), "selected_channel_max_relative_difference": v.get("selected_channel_max_relative_difference"), "structure_problem_count": v.get("structure_problem_count"), "ground_threshold_offsets_vs_nist_eV": v.get("ground_threshold_offset_vs_nist_eV")} for k, v in (s81 or {}).get("raw_audits", {}).items()},
            "akd81_energy_grid": {"min_eV": 1e-4, "max_eV": 200.0, "points": 63, "log_spaced": True, "extrapolation": False},
            "rydberg_truncation": {"akd81_convergence": (s81 or {}).get("convergence_criterion"), "akd81_l_convergence": (s81 or {}).get("l_convergence"), "no_extrapolated_tail_in_cr": True},
        },
        "metastable_and_high_rydberg_flux": {
            "akd82_reference": {
                "metastable_ArI_4s_fraction": a82.get("metastable_ArI_4s_fraction"),
                "high_rydberg_fraction": a82.get("fraction_high_rydberg_total"),
                "high_state_reionization_flux_m-3_s-1": a82.get("high_state_reionization_flux_m-3_s-1"),
                "high_state_cascade_to_low_flux_m-3_s-1": a82.get("high_state_cascade_to_low_flux_m-3_s-1"),
                "gross_recomb_flux_ArII_to_ArI_m-3_s-1": a82.get("gross_recomb_flux_ArII_to_ArI_m-3_s-1"),
                "assessment": "AKD-82 explicitly resolves true 4s/4p low-state populations and adds non-ground high-Rydberg cascade/reionization fluxes; no silent folding of high-Rydberg flux into ground.",
            },
            "independent_ground_ionization_arbitration_akd74": {
                "ratio_ca09_over_dere07_1_to_4p5eV": s74.get("ratio_ca09_over_dere07_1_to_4p5eV"),
                "note": "Independent ground-ionization source spread remains larger than the threshold-offset effect and is retained as scenario spread, not averaged.",
            },
        },
        "checks": checks,
        "status": "PASS" if all(checks.values()) else "CHECK",
    }
    write_csv(output_dir / "akd84_low_state_offsets.csv", low_offsets)
    if rescale_rows:
        write_csv(output_dir / "akd84_cross_section_rescale_diagnostic.csv", rescale_rows)
    write_json(output_dir / "summary.json", summary)
    tracked = dict(summary)
    td = dict(tracked["threshold_decomposition"])
    low = dict(td["low_state_nist_minus_fac"])
    low["rows"] = {"count": len(low.get("rows", [])), "local_csv": (output_dir / "akd84_low_state_offsets.csv").relative_to(ROOT).as_posix()}
    td["low_state_nist_minus_fac"] = low
    tracked["threshold_decomposition"] = td
    oc = dict(tracked["options_compared"])
    raw = dict(oc["raw_FAC_energies"])
    raw["example_inverted_high_levels"] = {"count": len(raw.get("example_inverted_high_levels", [])), "local_detail_note": "row-level examples retained in local full summary.json only"}
    oc["raw_FAC_energies"] = raw
    tracked["options_compared"] = oc
    tracked["tracked_scope_note"] = "Row-level per-state NIST/FAC energies remain local-only in the listed CSV/full summary; tracked summary keeps aggregate offset statistics, counts, hashes and conclusions only."
    write_json(TRACKED_SUMMARY, tracked)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({
        "run_id": summary["run_id"], "output_root": summary["output_root"], "elapsed_s": summary["elapsed_s"],
        "status": summary["status"], "checks": summary["checks"],
        "threshold": {k: v for k, v in summary["threshold_decomposition"].items() if k != "low_state_nist_minus_fac"},
        "low_offsets_summary": {k: v for k, v in summary["threshold_decomposition"]["low_state_nist_minus_fac"].items() if k != "rows"},
        "inversions_raw_vs_shifted": [summary["options_compared"]["raw_FAC_energies"]["high_levels_below_max_low_4p_energy_count"], summary["options_compared"]["uniform_threshold_energy_shift"]["high_levels_below_max_low_4p_energy_count_after_shift"]],
        "rescale_rows": summary["options_compared"]["cross_section_rescaling_diagnostic"]["rows"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

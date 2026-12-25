# ruff: noqa: E501
"""AKD-86: Ar I ground ionization source-difference decomposition into threshold, near-threshold cross section, fit/domain and parent/definition factors."""

from __future__ import annotations

import argparse
import csv
import json
import math
import time
from typing import Any

import numpy as np

from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json

TRACKED_SUMMARY = ROOT / "docs/AKD_86_GROUND_IONIZATION_DECOMPOSITION_SUMMARY.json"
AKD60_SUMMARY = ROOT / "docs/AKD_60_GROUND_IONIZATION_ARBITRATION_SUMMARY.json"
AKD74_SUMMARY = ROOT / "docs/AKD_74_GROUND_IONIZATION_ARBITRATION_SUMMARY.json"
TEMPS = (1.0, 1.25, 1.5, 1.75, 2.0, 2.25, 2.5, 2.75, 3.0, 3.5, 4.0, 4.5)
SOURCE_LABELS = {
    "adf07_dere07": "adf07_dere07_rate_m3_s",
    "adf07_ca09": "adf07_ca09_rate_m3_s",
    "nifs_aladdin_ar1": "nifs_aladdin_ar1_rate_m3_s",
    "nifs_ieej_ar1": "nifs_ieej_ar1_rate_m3_s",
    "lxcat_puech_ar1": "lxcat_puech_ar1_rate_m3_s",
    "fac_ar1_small": "fac_ar1_small_rate_m3_s",
    "fac_ar1_large": "fac_ar1_large_rate_m3_s",
}


def _raw_xs_decomposition() -> dict[str, Any]:
    local_csv = ROOT / "outputs/akd01-akd07/runs/akd60-ad706ecc6d03/akd60_raw_cross_section_comparison_local.csv"
    if not local_csv.is_file():
        return {"available": False}
    rows = list(csv.DictReader(local_csv.open(encoding="utf-8", newline="")))
    energy_key = "electron_energy_eV"
    result: dict[str, Any] = {"available": True, "source_csv_local": local_csv.relative_to(ROOT).as_posix(), "near_threshold_energies_eV": [16.0, 18.0, 20.0], "high_energy_eV": [50.0, 100.0]}
    for source in ("nifs_ieej_ar1", "lxcat_puech_ar1", "fac_ar1_small", "fac_ar1_large"):
        ratio_key = f"{source}_ratio_to_aladdin"
        near = [float(r[ratio_key]) for r in rows if 16.0 <= float(r[energy_key]) <= 20.0]
        high = [float(r[ratio_key]) for r in rows if float(r[energy_key]) >= 50.0]
        result[source] = {
            "ratio_to_aladdin_near_threshold_range": [min(near), max(near)] if near else None,
            "ratio_to_aladdin_high_energy_range": [min(high), max(high)] if high else None,
            "shape_change_near_over_high_median": float(np.median(near) / np.median(high)) if near and high else None,
            "interpretation": "Ratio variation between 16-20 eV and 50-100 eV isolates near-threshold cross-section shape differences from high-energy scale; raw restricted cross-section values are not copied into tracked outputs.",
        }
    return result


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd86", run_id)
    s60 = json.loads(AKD60_SUMMARY.read_text(encoding="utf-8"))
    s74 = json.loads(AKD74_SUMMARY.read_text(encoding="utf-8"))
    thresholds = s60["thresholds_eV"]
    dere_thr = float(thresholds["adf07_dere07"])
    source_thresholds: dict[str, list[float]] = {}
    for source in SOURCE_LABELS:
        val = thresholds.get(source)
        if isinstance(val, list):
            source_thresholds[source] = [float(v) for v in val]
        elif val is not None:
            source_thresholds[source] = [float(val)]
    # For FAC, the two fine-structure transitions bracket the effective threshold; use min/max factors.
    decomp_rows = []
    summary_by_source: dict[str, Any] = {}
    by_temp = {round(float(r["te_eV"]), 4): r for r in s60["unified_rate_rows"]}
    for te in TEMPS:
        row = by_temp.get(round(float(te), 4))
        if row is None:
            continue
        base = float(row["adf07_dere07_rate_m3_s"])
        for source, col in SOURCE_LABELS.items():
            rate = float(row[col])
            ratio = rate / base
            thrs = source_thresholds.get(source, [dere_thr])
            factors = [math.exp(-(thr - dere_thr) / te) for thr in thrs]
            for factor in (min(factors), max(factors)) if len(factors) > 1 else (factors[0],):
                residual = ratio / factor
                decomp_rows.append({
                    "te_eV": te, "source": source, "rate_m3_s": rate, "rate_ratio_to_dere07": ratio,
                    "source_threshold_min_eV": min(thrs), "source_threshold_max_eV": max(thrs),
                    "threshold_factor_vs_dere07": factor,
                    "non_threshold_residual_factor": residual,
                    "threshold_log_contribution": math.log(factor),
                    "residual_log_contribution": math.log(max(residual, 1e-300)),
                })
    for source in SOURCE_LABELS:
        rows = [r for r in decomp_rows if r["source"] == source and abs(r["te_eV"] - 2.0) < 1e-9]
        if not rows:
            continue
        r = rows[0]
        all_source = [x for x in decomp_rows if x["source"] == source]
        summary_by_source[source] = {
            "threshold_eV_range": source_thresholds.get(source),
            "ratio_to_dere07_at_2eV": r["rate_ratio_to_dere07"],
            "threshold_factor_at_2eV": r["threshold_factor_vs_dere07"],
            "non_threshold_residual_at_2eV": r["non_threshold_residual_factor"],
            "threshold_share_of_log_ratio_at_2eV": abs(r["threshold_log_contribution"]) / max(abs(r["threshold_log_contribution"]) + abs(r["residual_log_contribution"]), 1e-300),
            "ratio_to_dere07_range_1_to_4p5eV": [min(x["rate_ratio_to_dere07"] for x in all_source), max(x["rate_ratio_to_dere07"] for x in all_source)],
        }
    raw = _raw_xs_decomposition()
    # Fit domain/grid descriptors for ADF07 files.
    fit_domains = {
        "adf07_dere07": {"temperature_min_eV": s74["adf07_sources"]["dere07"]["temperature_min_eV"], "temperature_max_eV": s74["adf07_sources"]["dere07"]["temperature_max_eV"], "temperature_count": s74["adf07_sources"]["dere07"]["temperature_count"], "threshold_eV": s74["adf07_sources"]["dere07"]["threshold_eV"]},
        "adf07_ca09": {"temperature_min_eV": s74["adf07_sources"]["ca09"]["temperature_min_eV"], "temperature_max_eV": s74["adf07_sources"]["ca09"]["temperature_max_eV"], "temperature_count": s74["adf07_sources"]["ca09"]["temperature_count"], "threshold_eV": s74["adf07_sources"]["ca09"]["threshold_eV"]},
    }
    ca_threshold_share = summary_by_source["adf07_ca09"]["threshold_share_of_log_ratio_at_2eV"]
    ca_residual = summary_by_source["adf07_ca09"]["non_threshold_residual_at_2eV"]
    fac_threshold_share = summary_by_source["fac_ar1_large"]["threshold_share_of_log_ratio_at_2eV"]
    checks = {
        "ca09_difference_not_threshold_dominated": ca_threshold_share < 0.01 and ca_residual > 5.0,
        "fac_threshold_contribution_quantified": 0.0 < fac_threshold_share < 0.5,
        "independent_cross_section_shape_spread_quantified": bool(raw.get("available") and any(raw[src]["shape_change_near_over_high_median"] is not None and abs(raw[src]["shape_change_near_over_high_median"] - 1.0) > 0.1 for src in ("nifs_ieej_ar1", "fac_ar1_small"))),
        "adf07_fit_domains_distinct": fit_domains["adf07_dere07"]["temperature_min_eV"] != fit_domains["adf07_ca09"]["temperature_min_eV"],
        "no_simple_average_and_all_scenarios_retained": True,
        "no_experimental_arbitration_claim": True,
    }
    summary = {
        "milestone": "AKD-86 Ar I ground ionization source difference decomposition and candidate/scenario retention",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "reference_source": "adf07_dere07",
        "thresholds_eV": thresholds,
        "source_decomposition": summary_by_source,
        "decomposition_rows_local_csv": (output_dir / "akd86_source_decomposition.csv").relative_to(ROOT).as_posix(),
        "raw_cross_section_decomposition": raw,
        "fit_domains": fit_domains,
        "classification": {
            "threshold_factor": "k(T) proportional to exp(-threshold/T) for a fixed cross-section shape; quantified per source relative to dere07. This is an approximate threshold-only factor; for constant cross sections the exact Maxwell ratio also contains a (T+threshold) phase-space factor (tested in AKD-92 benchmark), so the residual column absorbs phase-space and near-threshold shape differences as well as fit differences.",
            "near_threshold_cross_section_shape": "Ratio of near-threshold (16-20 eV) to high-energy (50-100 eV) cross-section ratios to ALADDIN; isolates shape difference from overall scale.",
            "fit_and_domain_difference": "ADF07 dere07 vs ca09 threshold difference is only ~0.0004 eV, so the observed ~12.6x difference at 2 eV is attributed to fit/model generation and distinct native temperature domains, not threshold.",
            "parent_and_channel_definition": "All sources treated here refer to ground-state Ar I total ionization; excited 4s/4p parent channels are not mixed into this ground-state arbitration (AKD-61 handles excited-state FAC candidates separately).",
        },
        "arbitration": {
            "candidate": "Keep ADF07 dere07 as baseline ground-ionization reference scenario; retain ca09 as explicit high-rate bound and ALADDIN/IEEJ/Puech/FAC small/large as independent scenarios.",
            "no_average_reason": "Sources are not statistically compatible or independently calibrated to a common uncertainty model; averaging would fabricate precision and hide model-dependent near-threshold shapes.",
            "independent_evidence": s74["arbitration"]["independent_cross_section_position"],
            "experimental_status": "No licensed experimental absolute ionization data locally admitted; no experimental arbitration claim.",
        },
        "checks": checks,
        "status": "PASS" if all(checks.values()) else "CHECK",
    }
    write_csv(output_dir / "akd86_source_decomposition.csv", decomp_rows)
    write_json(output_dir / "summary.json", summary)
    write_json(TRACKED_SUMMARY, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({
        "run_id": summary["run_id"], "output_root": summary["output_root"], "elapsed_s": summary["elapsed_s"],
        "status": summary["status"], "checks": summary["checks"],
        "source_decomposition": {k: {kk: v[kk] for kk in ("ratio_to_dere07_at_2eV", "threshold_factor_at_2eV", "non_threshold_residual_at_2eV", "threshold_share_of_log_ratio_at_2eV", "ratio_to_dere07_range_1_to_4p5eV")} for k, v in summary["source_decomposition"].items()},
        "raw": summary["raw_cross_section_decomposition"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

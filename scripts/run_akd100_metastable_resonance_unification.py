# ruff: noqa: E501
"""AKD-100: unify Ar I 4s metastable/resonance classification via NIST identity and E1 selection rules and audit band-field consistency."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.ar1_4s_classification import (
    AR1_4S_METASTABLE_IDS,
    AR1_4S_RESONANCE_IDS,
    AR1_4S_TERMS,
    classify_ar1_4s_levels,
)

TRACKED_SUMMARY = ROOT / "docs/AKD_100_METASTABLE_RESONANCE_UNIFICATION_SUMMARY.json"
AKD89_SUMMARY = ROOT / "docs/AKD_89_UNIFIED_DATASETS_V2_SUMMARY.json"
CHECK_SUMMARIES = {
    "AKD82": "docs/AKD_82_HIGH_RYDBERG_NETWORK_SUMMARY.json",
    "AKD89": "docs/AKD_89_UNIFIED_DATASETS_V2_SUMMARY.json",
    "AKD90": "docs/AKD_90_MULTICONDITION_TRANSIENT_SUMMARY.json",
    "AKD91": "docs/AKD_91_METRICS_UNCERTAINTY_SUMMARY.json",
}


def _load_baseline() -> tuple[dict[str, Any], dict[str, Any]]:
    summary = json.loads(AKD89_SUMMARY.read_text(encoding="utf-8"))
    a_path = ROOT / summary["datasets"]["A_baseline"]["dataset_path"]
    return json.loads(a_path.read_text(encoding="utf-8")), summary


def _source_scan() -> list[dict[str, Any]]:
    hits = []
    for path in sorted((ROOT / "scripts").glob("run_akd*.py")):
        if path.name == Path(__file__).name:
            continue
        for lineno, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            text = line.lower()
            if "metastable" in text and ".4s" in line:
                hits.append({"script": path.relative_to(ROOT).as_posix(), "line": lineno, "text": line.strip()[:200]})
    return hits


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd100", run_id)
    baseline, s89 = _load_baseline()
    levels = {lv["level_id"]: lv for lv in baseline["snapshot"]["levels"]}
    transitions = baseline["snapshot"]["transitions"]
    classes = classify_ar1_4s_levels(baseline["snapshot"]["levels"])
    identity_rows = []
    for sid in sorted(classes["all_4s"]):
        lv = levels[sid]
        nist_term, nist_j, expected_class = AR1_4S_TERMS[sid]
        term = str(lv.get("term") or "")
        j_val = str(lv.get("j_value") or "").strip()
        identity_rows.append({
            "state_id": sid, "configuration": str(lv.get("configuration")), "nist_term": term, "nist_j": j_val,
            "expected_term": nist_term, "expected_j": nist_j, "expected_class": expected_class,
            "classified_as": "metastable" if sid in classes["metastable"] else "resonance",
            "identity_match": nist_term in term and j_val == nist_j,
        })
    ground = "ArI:T01"
    radiative_to_ground = {}
    for sid in sorted(classes["all_4s"]):
        rows = [t for t in transitions if t["upper_level_id"] == sid and t["lower_level_id"] == ground]
        radiative_to_ground[sid] = {
            "E1_transition_count_to_ground": len(rows),
            "A_sum_to_ground_s-1": float(sum(float(t["einstein_a_s"]) for t in rows)),
            "wavelengths_nm": [float(t["wavelength_nm"]) for t in rows],
        }
    # E1 selection rule for 4s odd -> ground even: Delta J = 1 allowed; J=2->0 and J=0->0 forbidden.
    selection_rows = []
    for sid in sorted(classes["all_4s"]):
        lv = levels[sid]
        j = int(round(float(lv["j_value"])))
        dj = abs(j - 0)
        allowed = dj == 1
        selection_rows.append({
            "state_id": sid, "nist_j": float(lv["j_value"]),
            "E1_to_ground_J_selection_allowed": allowed,
            "J_selection_reason": "Delta J=1 allowed" if allowed else f"Delta J={dj} forbidden for J_ground=0",
            "has_radiative_transition_to_ground_in_baseline": radiative_to_ground[sid]["E1_transition_count_to_ground"] > 0,
            "consistent_with_classification": (allowed and radiative_to_ground[sid]["E1_transition_count_to_ground"] > 0) if sid in classes["resonance"] else ((not allowed) and radiative_to_ground[sid]["E1_transition_count_to_ground"] == 0),
        })
    regenerated_audit = {}
    for name, rel in CHECK_SUMMARIES.items():
        payload = json.loads((ROOT / rel).read_text(encoding="utf-8"))
        if name == "AKD82":
            metrics = payload["at_2eV"]
            ok = set(metrics.get("metastable_ArI_4s_state_ids", [])) == set(AR1_4S_METASTABLE_IDS) and set(metrics.get("resonance_ArI_4s_state_ids", [])) == set(AR1_4S_RESONANCE_IDS)
            regenerated_audit[name] = {"metastable_ids": metrics.get("metastable_ArI_4s_state_ids"), "resonance_ids": metrics.get("resonance_ArI_4s_state_ids"), "consistent": ok}
        elif name == "AKD89":
            ds = payload["datasets"]
            ids_ok = all(set(item["metrics_at_2eV"].get("metastable_ArI_4s_state_ids", [])) == set(AR1_4S_METASTABLE_IDS) and set(item["metrics_at_2eV"].get("resonance_ArI_4s_state_ids", [])) == set(AR1_4S_RESONANCE_IDS) for item in ds.values())
            band_ok = all("full_band_line_sum_W_m2_sr" in item["metrics_at_2eV"] and "visible_NIR_300_900_line_sum_W_m2_sr" in item["metrics_at_2eV"] for item in ds.values())
            regenerated_audit[name] = {"all_datasets_ids_consistent": ids_ok, "band_fields_separable": band_ok, "consistent": ids_ok and band_ok}
        elif name == "AKD90":
            tr = payload["transients"]
            ids_ok = all(set(r.get("metastable_state_ids", [])) == set(AR1_4S_METASTABLE_IDS) and set(r.get("resonance_state_ids", [])) == set(AR1_4S_RESONANCE_IDS) for r in tr)
            band_ok = all("time_integrated_full_band_radiance_J_m2_sr" in r and "time_integrated_visible_NIR_300_900_radiance_J_m2_sr" in r for r in tr)
            regenerated_audit[name] = {"all_transients_ids_consistent": ids_ok, "band_fields_separable": band_ok, "consistent": ids_ok and band_ok}
        elif name == "AKD91":
            ref = payload["reference_metrics"]
            ids_ok = all(set(item.get("metastable_ArI_4s_state_ids", [])) == set(AR1_4S_METASTABLE_IDS) and set(item.get("resonance_ArI_4s_state_ids", [])) == set(AR1_4S_RESONANCE_IDS) for item in ref.values())
            band_ok = bool(payload["checks"].get("band_fields_separate_with_counts"))
            regenerated_audit[name] = {"all_datasets_ids_consistent": ids_ok, "band_fields_separate": band_ok, "consistent": ids_ok and band_ok and bool(payload["checks"].get("true_metastable_and_resonance_ids_distinct"))}
    scan = _source_scan()
    checks = {
        "nist_identities_match_for_all_four_4s_states": all(r["identity_match"] for r in identity_rows),
        "metastable_ids_are_T02_T04": tuple(classes["metastable"]) == AR1_4S_METASTABLE_IDS,
        "resonance_ids_are_T03_T05": tuple(classes["resonance"]) == AR1_4S_RESONANCE_IDS,
        "selection_rules_and_baseline_transitions_consistent": all(r["consistent_with_classification"] for r in selection_rows),
        "regenerated_summaries_consistent": all(v["consistent"] for v in regenerated_audit.values()),
        "no_blanket_4s_metastable_pattern_remains_in_research_scripts": len(scan) == 0,
        "band_fields_kept_separate": all(v.get("band_fields_separable", v.get("band_fields_separate", True)) for v in regenerated_audit.values()),
    }
    summary = {
        "milestone": "AKD-100 unified Ar I 4s classification: two metastables (T02 1s5 J=2, T04 1s3 J=0) and two resonance states (T03 1s4 J=1, T05 1s2 J=1) via NIST identity and E1 selection rules",
        "date": "2026-12-25", "run_id": run_id, "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "reference": "https://doi.org/10.1088/1361-6463/aa7d67",
        "canonical_classification": {"metastable": list(AR1_4S_METASTABLE_IDS), "resonance": list(AR1_4S_RESONANCE_IDS), "all_4s": list(classes["all_4s"])},
        "identity_rows": identity_rows,
        "selection_rule_rows": selection_rows,
        "summary_audit": regenerated_audit,
        "residual_legacy_pattern_hits": scan,
        "band_fields_note": "Full-band and visible/NIR 300-900 nm line sums, counts and time-integrals are reported in separate fields in AKD-89/90/91; earlier blanket 4s metastable labels are corrected in AKD-65/71/82/89/90/91.",
        "checks": checks,
        "status": "PASS" if all(checks.values()) else "CHECK",
    }
    write_csv(output_dir / "akd100_identity.csv", identity_rows)
    write_csv(output_dir / "akd100_selection_rules.csv", selection_rows)
    write_json(output_dir / "summary.json", summary)
    write_json(TRACKED_SUMMARY, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({
        "run_id": summary["run_id"], "output_root": summary["output_root"], "status": summary["status"],
        "checks": summary["checks"], "canonical_classification": summary["canonical_classification"],
        "selection_rules": summary["selection_rule_rows"], "summary_audit": summary["summary_audit"],
        "residual_legacy_hits": summary["residual_legacy_pattern_hits"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

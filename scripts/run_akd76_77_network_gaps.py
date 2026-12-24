# ruff: noqa: E501
"""AKD-76/77: Ar II 4p/T34 cascade network and 40+40 gap audit with explicit non-fabrication boundaries."""

from __future__ import annotations

import argparse
import csv
import json
import time
from pathlib import Path
from typing import Any

from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json

TRACKED_SUMMARY = ROOT / "docs/AKD_76_77_NETWORK_GAPS_SUMMARY.json"
AKD63_SUMMARY = ROOT / "docs/AKD_63_KEY_LEVELS_RADIATIVE_NETWORK_SUMMARY.json"


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd76", run_id)
    akd63 = json.loads(AKD63_SUMMARY.read_text(encoding="utf-8"))
    base = ROOT / akd63["output_root"]
    missing_a = _read_csv(base / "akd63_missing_a_40_items.csv")
    conflicts = _read_csv(base / "akd63_energy_order_conflicts_40_items.csv")
    incoming = akd63["t34_incoming_radiative_network"]
    strongest = incoming.get("strongest_incoming_lines", [])
    # Select a small set of high-A incoming upper states for targeted expansion consideration.
    selected_upper = []
    seen = set()
    for row in sorted([r for r in strongest if r.get("aki_s-1")], key=lambda r: -float(r["aki_s-1"])):
        key = (row["upper_conf"], row["upper_term"], row["upper_j"])
        if key in seen:
            continue
        seen.add(key)
        selected_upper.append({
            "upper_conf": row["upper_conf"], "upper_term": row["upper_term"], "upper_j": row["upper_j"],
            "strongest_line_air_or_vac_nm": row["wavelength_vacuum_nm"], "aki_s-1": float(row["aki_s-1"]),
            "upper_target_state": row.get("upper_target_state"), "missing_from_baseline_target": row.get("missing_from_baseline_target"),
        })
        if len(selected_upper) >= 8:
            break
    write_csv(output_dir / "akd76_selected_t34_cascade_upper_states.csv", selected_upper)
    # Rank gap items already enriched by AKD-63.
    top_missing = sorted(missing_a, key=lambda r: int(r.get("contribution_rank") or 9999))[:10]
    top_conflicts = sorted(conflicts, key=lambda r: int(r.get("contribution_rank") or 9999))[:10]
    summary = {
        "milestone": "AKD-76/77 Ar II 4p/T34 cascade upper states and high-impact 40+40 gap audit",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "akd76": {
            "t34_status": "manual research candidate pending human review; 54-state scenario exists (AKD-44); radiative entry missing in 53/54-state set",
            "total_nist_incoming_lines_with_t34_lower": incoming["total_nist_lines_with_t34_lower"],
            "threshold_A_selected_upper_state_count": len(selected_upper),
            "selected_upper_states": selected_upper,
            "decision": "No new 4p/T34 cascade state was added to the 53-state baseline: the upper states with strong lines to T34 are absent from target ADF04/NIST mapping and would require complete collision/radiative entry-exit networks. The selected list is a bounded target for the next extension cycle, not a fabricated level/rate addition.",
            "existing_54state_candidate": "ArII:T34 has 77 T34 processes (31 collisional pairs, 9 radiative out, 3 ionization, 3 paired TBR) and zero radiative-in processes; formal_recommendation_ready=false in AKD-63.",
        },
        "akd77": {
            "missing_A_pair_count": len(missing_a),
            "conflict_pair_count": len(conflicts),
            "high_impact_missing_A_top10": top_missing,
            "high_impact_conflict_top10": top_conflicts,
            "fac_missing_A_attempt": {
                "attempted": False,
                "reason": "Within this overnight window, no independent, fully mapped FAC radiative-A product for the selected high-impact Ar II upper states was completed; no FAC A value was fabricated. Existing NIST A data remain the only admitted radiative values for the baseline, and missing-A channels stay explicitly omitted.",
                "follow_up": "Run a dedicated FAC Ar II transition-table calculation with complete target mapping and compare oscillator strengths/A to NIST; require double-check before any catalog admission.",
            },
            "conflict_definition_audit": "ADF/NIST energy-order conflicts remain excluded; collisional rates converted using ADF energy gaps preserve detailed balance for included pairs, while excluded conflict pairs are not remapped or zero-filled.",
            "detailed_balance_reference": "AKD-64 baseline detailed-balance median abs-ln residual 0.1549 (<ln2 warning threshold), 552 paired excitation/deexcitation channels; AKD-62 TBR pair roundtrip error 0.",
            "source_retention": "Low-impact missing-A/conflict channels remain explicit omissions; no zero filling, no nearest-energy remapping.",
        },
        "status": "COMPLETED",
    }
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
        "status": summary["status"], "akd76_selected": summary["akd76"]["selected_upper_states"][:4],
        "top_missing": [r["transition_id"] for r in summary["akd77"]["high_impact_missing_A_top10"][:5]],
        "top_conflict": [(r["lower_id"], r["upper_id"]) for r in summary["akd77"]["high_impact_conflict_top10"][:5]],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""R4.8 WP4: source analysis of C10/E15/E20 truncation sensitivity.

Summarizes the frozen McElroy45 and R4.7-candidate same-criteria truncation
replays, attributes failed criteria to C10->E15 (n>=11 removal) versus
E15->E20 (n>=16 removal), and compares fraction, visible/near-IR, key-line,
tagged-cascade and net-high-flux responses. Criteria are unchanged; this is a
post-hoc analysis only.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import median
from typing import Any


def summarize_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    segments: dict[str, Any] = {}
    for segment in ("C10_to_E15", "E15_to_E20"):
        records = [row[segment] for row in rows]
        failure_counts: dict[str, int] = {}
        for record in records:
            for criterion, passed in record.get("criteria", {}).items():
                if not passed:
                    failure_counts[criterion] = failure_counts.get(criterion, 0) + 1
        values = {
            key: [float(record[key]) for record in records if record.get(key) is not None]
            for key in (
                "visible_NIR_abs_relative_change",
                "main_nonweak_line_max_abs_relative_change",
                "charge_fraction_max_abs_change_pp",
                "tagged_cascade_abs_relative_change",
                "net_high_effective_rate_abs_relative_change",
                "net_high_flux_abs_delta_m-3_s-1",
            )
        }
        key_ratio = []
        for record in records:
            key_ratio.extend(
                abs(float(value))
                for value in record.get("key_line_ratio_relative_changes", {}).values()
            )
        fraction_delta = []
        for record in records:
            fraction_delta.extend(
                abs(float(value))
                for value in record.get("fraction_delta_signed_pp", {}).values()
            )
        segments[segment] = {
            "condition_count": len(records),
            "passed_count": sum(1 for record in records if record.get("all_criteria_met")),
            "failed_criteria_counts": failure_counts,
            "max_abs": {key: max(items) if items else None for key, items in values.items()},
            "median_abs": {
                key: median([abs(item) for item in items]) if items else None
                for key, items in values.items()
            },
            "max_abs_fraction_delta_pp": max(fraction_delta) if fraction_delta else None,
            "max_abs_key_line_ratio_change": max(key_ratio) if key_ratio else None,
        }
    return segments


def by_policy(rows: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    result: dict[str, dict[str, int]] = {}
    for row in rows:
        policy = str(row["temperature_policy"])
        entry = result.setdefault(policy, {"rows": 0, "passed": 0})
        entry["rows"] += 1
        entry["passed"] += int(bool(row["passed"]))
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--frozen", type=Path, default=Path("outputs/r4-5/truncation-replay-bound.json"),
    )
    parser.add_argument(
        "--candidate", type=Path,
        default=Path("outputs/r4-7/truncation-replay-candidate.json"),
    )
    parser.add_argument(
        "--ablation", type=Path, default=Path("outputs/r4-8/ablation-candidates.json"),
    )
    parser.add_argument(
        "--out", type=Path, default=Path("outputs/r4-8/truncation-source-analysis.json"),
    )
    args = parser.parse_args()
    frozen = json.loads(args.frozen.read_text(encoding="utf-8"))
    candidate = json.loads(args.candidate.read_text(encoding="utf-8"))
    summaries = {
        "frozen_mcelroy45": {
            "passes_by_policy": frozen.get("passes_by_policy"),
            "segments": summarize_rows(frozen["rows"]),
            "by_policy": by_policy(frozen["rows"]),
        },
        "r47_research_candidate": {
            "passes_by_policy": candidate.get("passes_by_policy"),
            "segments": summarize_rows(candidate["rows"]),
            "by_policy": by_policy(candidate["rows"]),
        },
    }
    ablation_effect = None
    if args.ablation.is_file():
        ablation = json.loads(args.ablation.read_text(encoding="utf-8"))
        effects = {}
        for variant in ("r48_ce_only_candidate", "r48_rr_only_candidate",
                        "r48_cross_only_candidate", "r48_combined_candidate"):
            rows_by_baseline = {
                "vs_parent_top25": ablation["comparisons"][variant]["vs_parent_top25"],
                "vs_frozen_mcelroy45": ablation["comparisons"][variant][
                    "vs_frozen_mcelroy45"
                ],
            }
            effects[variant] = {}
            for baseline_name, rows in rows_by_baseline.items():
                effects[variant][baseline_name] = {
                    "max_visible_nir_integrated_change": max(
                        abs(float(row["spectral_bands"]["visible_450_650_nm"][
                            "relative_integrated_change"
                        ]))
                        for row in rows
                    ),
                    "max_key_line_811_relative_change": max(
                        abs(float(row["key_lines"]["ArI_811p75"]["relative_change"]))
                        for row in rows
                    ),
                    "max_fraction_delta_pp": max(
                        abs(float(row["fraction_delta_pp"]["ArII"])) for row in rows
                    ),
                }
        ablation_effect = effects
    candidate_segments = summaries["r47_research_candidate"]["segments"]
    frozen_segments = summaries["frozen_mcelroy45"]["segments"]
    dominant = max(
        ("C10_to_E15", "E15_to_E20"),
        key=lambda seg: candidate_segments[seg]["max_abs"]["visible_NIR_abs_relative_change"],
    )
    result = {
        "schema_version": "r4.8-truncation-source-analysis/1",
        "scope": (
            "Post-hoc source analysis of existing frozen/candidate truncation replays; "
            "criteria unchanged and no new model admission."
        ),
        "research_only": True,
        "production_admission": False,
        "summaries": summaries,
        "dominant_segment_for_visible_nir_change": dominant,
        "candidate_vs_frozen_visible_nir_ratio": {
            segment: (
                candidate_segments[segment]["max_abs"]["visible_NIR_abs_relative_change"]
                / frozen_segments[segment]["max_abs"]["visible_NIR_abs_relative_change"]
            )
            for segment in ("C10_to_E15", "E15_to_E20")
        },
        "ablation_spectral_effects": ablation_effect,
        "attribution": (
            "Visible/near-IR truncation sensitivity is dominated by C10->E15 "
            "(removal of n=11..15); "
            f"passed conditions C10->E15: frozen "
            f"{frozen_segments['C10_to_E15']['passed_count']}/"
            f"{frozen_segments['C10_to_E15']['condition_count']}, candidate "
            f"{candidate_segments['C10_to_E15']['passed_count']}/"
            f"{candidate_segments['C10_to_E15']['condition_count']}; "
            "E15->E20: frozen "
            f"{frozen_segments['E15_to_E20']['passed_count']}/"
            f"{frozen_segments['E15_to_E20']['condition_count']}, candidate "
            f"{candidate_segments['E15_to_E20']['passed_count']}/"
            f"{candidate_segments['E15_to_E20']['condition_count']}. "
            "Failure counts are taken from the recorded criteria and are not assumed "
            "to be all 24 conditions."
        ),
        "limitations": (
            "Reported ablation spectral effects use the Top-25 parent as baseline for "
            "single-factor variants. No same-source 72-run truncation replay was run "
            "for each ablation variant in R4.8; only the frozen and candidate replays "
            "and six-condition ablation spectra are analyzed here."
        ),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2, allow_nan=False)
    print(json.dumps({
        "dominant": dominant,
        "candidate_segments": {
            key: value["max_abs"] for key, value in candidate_segments.items()
        },
        "frozen_segments": {
            key: value["max_abs"] for key, value in frozen_segments.items()
        },
        "ablation": ablation_effect,
    }, indent=2))


if __name__ == "__main__":
    main()

# ruff: noqa: E501
"""ADH-13: literature/print backfill candidate from Ochkin Table 5.3 and NIFS-DATA reports (research only)."""

from __future__ import annotations

import argparse
import json
import re
import time
from typing import Any

from arspectwin.atomic.data_hub import AtomicCatalog, DataWorkbench
from arspectwin.atomic.data_hub.adapters import parse_asset
from arspectwin.atomic.data_hub.literature import LiteratureRegistry
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.run_adh01_08_atomic_data_hub import TRACKED_CATALOG_SNAPSHOT, _catalog_snapshot

TRACKED_SUMMARY = ROOT / "docs/ADH_13_LITERATURE_BACKFILL_SUMMARY.json"
OCHKIN_TRANSCRIPTION = ROOT / "data/raw/ochkin_20261224/ochkin_table5p3_ar1_metastable.csv"
NIST_SELECTED = ROOT / "outputs/akd01-akd07/runs/akd17-a17b2c3d4e5f/akd17_nist_selected_transition_identities.csv"
TERM_RE = re.compile(r"\[([0-9/]+)\]\s*([0-9/]+)$")


def _parse_bracket_j(term: str) -> tuple[str, str] | None:
    match = TERM_RE.search(term.strip())
    if match is None:
        return None
    return match.group(1), match.group(2)


def _nist_term_j(term: str, j_value: str) -> tuple[str, str] | None:
    match = re.search(r"\[([0-9/]+)\]", term.strip())
    if match is None:
        return None
    return match.group(1), j_value.strip()


def _load_print_rows() -> list[dict[str, str]]:
    import csv

    with OCHKIN_TRANSCRIPTION.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def _load_nist_rows() -> list[dict[str, Any]]:
    import csv

    rows = []
    with NIST_SELECTED.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["species"] != "ArI":
                continue
            try:
                wavelength = float(row["observed_or_ritz_wavelength_vacuum_nm"])
                a_value = float(row["einstein_a_s"]) if str(row["einstein_a_s"]).strip() else None
            except ValueError:
                continue
            upper = _nist_term_j(str(row["nist_upper_term"]), str(row["nist_upper_j"]))
            lower = _nist_term_j(str(row["nist_lower_term"]), str(row["nist_lower_j"]))
            if upper is None or lower is None:
                continue
            rows.append(
                {
                    "row": row,
                    "wavelength_nm": wavelength,
                    "A_s-1": a_value,
                    "upper": upper,
                    "lower": lower,
                }
            )
    return rows


def _crosscheck(print_rows: list[dict[str, str]], nist_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    for index, row in enumerate(print_rows, start=1):
        wavelength_book = float(row["wavelength_source_nm"])
        a_book = float(row["A_ul_s-1"])
        lower = _parse_bracket_j(row["metastable_term"])
        upper = _parse_bracket_j(row["excited_term"])
        if lower is None or upper is None:
            output.append({
                "row": index,
                "excited_term": row["excited_term"],
                "metastable_term": row["metastable_term"],
                "wavelength_source_nm": wavelength_book,
                "A_print_s-1": a_book,
                "match_status": "unparsed_terms",
            })
            continue
        candidates = [
            item for item in nist_rows
            if item["upper"] == upper and item["lower"] == lower
        ]
        if not candidates:
            output.append({
                "row": index,
                "excited_term": row["excited_term"],
                "metastable_term": row["metastable_term"],
                "wavelength_source_nm": wavelength_book,
                "A_print_s-1": a_book,
                "match_status": "no_matching_15state_nist_candidate",
                "match_note": "upper state likely outside current Ar I 15-state topology (e.g. 5p/6p) or not in selected table",
            })
            continue
        best = min(candidates, key=lambda item: abs(float(item["wavelength_nm"]) - wavelength_book))
        delta_wl = float(best["wavelength_nm"]) - wavelength_book
        if abs(delta_wl) > 1.0:
            output.append({
                "row": index,
                "excited_term": row["excited_term"],
                "metastable_term": row["metastable_term"],
                "wavelength_source_nm": wavelength_book,
                "A_print_s-1": a_book,
                "match_status": "candidate_wavelength_mismatch",
                "nearest_wavelength_nm": float(best["wavelength_nm"]),
            })
            continue
        a_nist = best["A_s-1"]
        rel_diff = abs(a_book - a_nist) / max(abs(a_nist), 1e-300) if a_nist else None
        output.append({
            "row": index,
            "excited_term": row["excited_term"],
            "metastable_term": row["metastable_term"],
            "wavelength_source_nm": wavelength_book,
            "A_print_s-1": a_book,
            "match_status": "matched_by_term_and_wavelength",
            "matched_transition_id": best["row"]["canonical_transition_id"],
            "nist_vacuum_wavelength_nm": float(best["wavelength_nm"]),
            "wavelength_difference_vacuum_minus_print_nm": delta_wl,
            "A_nist_s-1": a_nist,
            "ratio_A_print_over_nist": (a_book / a_nist) if a_nist else None,
            "abs_relative_A_difference": rel_diff,
        })
    return output


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("adh13", run_id)
    workbench = DataWorkbench(ROOT)
    literature = LiteratureRegistry(ROOT)
    literature_summary = literature.summary()

    catalog_path = ROOT / "data/catalog/atomic_data_hub_catalog.json"
    catalog = AtomicCatalog(catalog_path)
    catalog.load()
    if not catalog.entries:
        catalog.build(workbench.registry, workbench.gate)

    print_asset = workbench.registry.get("ochkin_table5p3_ar1_metastable")
    print_bundle = parse_asset(ROOT, print_asset)
    print_report = workbench.gate.evaluate(print_asset, print_bundle)
    workbench.registry.register(print_asset)
    catalog.upsert_candidate(print_asset, print_bundle, print_report)
    catalog.save()
    write_json(TRACKED_CATALOG_SNAPSHOT, _catalog_snapshot(catalog))

    if OCHKIN_TRANSCRIPTION.is_file() and NIST_SELECTED.is_file():
        print_rows = _load_print_rows()
        nist_rows = _load_nist_rows()
        crosscheck_rows = _crosscheck(print_rows, nist_rows)
        all_keys = list(dict.fromkeys(key for row in crosscheck_rows for key in row))
        write_csv(
            output_dir / "adh13_ochkin_table5p3_nist_crosscheck.csv",
            [{key: row.get(key) for key in all_keys} for row in crosscheck_rows],
        )
        matched = [row for row in crosscheck_rows if row["match_status"] == "matched_by_term_and_wavelength"]
        relative_diffs = [float(row["abs_relative_A_difference"]) for row in matched if row.get("abs_relative_A_difference") is not None]
        unmatched = [row for row in crosscheck_rows if row["match_status"] != "matched_by_term_and_wavelength"]
        crosscheck_summary = {
            "print_rows": len(print_rows),
            "matched_rows": len(matched),
            "unmatched_rows": len(unmatched),
            "matched_transition_ids": [row["matched_transition_id"] for row in matched],
            "unmatched_reasons": [
                {
                    "row": row["row"],
                    "excited_term": row["excited_term"],
                    "metastable_term": row["metastable_term"],
                    "match_status": row["match_status"],
                    "wavelength_source_nm": row["wavelength_source_nm"],
                }
                for row in unmatched
            ],
            "A_relative_difference_median": float(sorted(relative_diffs)[len(relative_diffs) // 2]) if relative_diffs else None,
            "A_relative_difference_max": max(relative_diffs) if relative_diffs else None,
            "wavelength_difference_range_nm": (
                [
                    min(float(row["wavelength_difference_vacuum_minus_print_nm"]) for row in matched),
                    max(float(row["wavelength_difference_vacuum_minus_print_nm"]) for row in matched),
                ]
                if matched
                else None
            ),
            "note": "Print wavelengths have unspecified medium and are rounded; wavelength differences vs NIST vacuum include air/vacuum/rounding effects. A-value differences reflect older/rounded print compilation; print data is cross-check only, not baseline replacement.",
        }
    else:
        crosscheck_summary = {"status": "skipped_missing_local_transcription_or_nist_table"}

    summary = {
        "milestone": "ADH-13 literature/print backfill round (Ochkin Table 5.3 + NIFS-DATA reports)",
        "date": "2026-12-24",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "literature_registry": literature_summary,
        "print_candidate_ingest": {
            "asset_id": print_asset.asset_id,
            "adapter": print_bundle.summary.adapter,
            "transition_rows": print_bundle.summary.transitions,
            "quality_state": print_report.state,
            "quality_grade": print_report.quality_grade,
            "license_status": print_asset.license_status,
            "redistribution_allowed": print_asset.redistribution_allowed,
            "production_admission": False,
            "catalog_asset_count_after": len(catalog.entries),
        },
        "ochkin_table5p3_vs_nist_crosscheck": crosscheck_summary,
        "nifs_data_report_status": {
            "reports_local_scanned_no_text_layer": [
                "NIFS-DATA-072 (Argon electron/photon cross-section bibliography)",
                "NIFS-DATA-051 (electron impact ionization data 1998 update)",
                "NIFS-DATA-054 (comparison of recombination empirical formulas)",
                "NIFS-DATA-014 (comparison of ionization rate coefficients)",
                "NIFS-DATA-039 (fusion AM data review)",
            ],
            "numeric_extraction": "not performed; PDFs are scanned images without text layer; OCR/manual page verification required",
            "no_fabricated_tables": True,
        },
        "gap_impact": {
            "GAP-P0-RECOMB-AR2-AR1": "still open; NIFS-DATA-054 local scanned report identified as effective-formula reference needing OCR/manual extraction",
            "GAP-P0-AR2-4D4F-IONIZATION": "no new excited-state numerical data extracted; print bibliography NIFS-DATA-072 guides further paper retrieval",
            "GAP-P0-AR1-4S4P-IONIZATION": "Ochkin Table 5.3 mainly transition probabilities of Ar I metastable to 4p/5p/6p; not excited-state ionization rates; not filled",
            "GAP-P1-NO-A-MAPPING-CONFLICTS": "print NSRDS-NBS-4/22 references registered; no-A list unchanged (40 pairs); no silent filling",
        },
        "tracked_catalog_snapshot": TRACKED_CATALOG_SNAPSHOT.relative_to(ROOT).as_posix(),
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
        "run_id": summary["run_id"],
        "output_root": summary["output_root"],
        "elapsed_s": summary["elapsed_s"],
        "catalog_asset_count_after": summary["print_candidate_ingest"]["catalog_asset_count_after"],
        "crosscheck": summary["ochkin_table5p3_vs_nist_crosscheck"],
        "literature_sources": summary["literature_registry"]["source_count"],
        "gap_impact": summary["gap_impact"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

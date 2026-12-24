# ruff: noqa: E501
"""AKD-73: OCR and local literature verification of NIFS-DATA-054 and NIFS-DATA-072."""

from __future__ import annotations

import argparse
import json
import re
import time
from typing import Any

from scripts.akd_common import ROOT, new_run_dir, sha256_file, write_csv, write_json

TRACKED_SUMMARY = ROOT / "docs/AKD_73_RECOMBINATION_LITERATURE_OCR_SUMMARY.json"
OCR_ROOT = ROOT / "outputs/akd01-akd07/runs/akd73_ocr"
RAW_ROOT = ROOT / "data/raw/nifs_data_reports_20261224"


def _split_pages(text: str) -> list[tuple[str, str]]:
    parts = re.split(r"===== (page-\d+\.png) =====\s*", text)
    return [(parts[i].strip(), parts[i + 1]) for i in range(1, len(parts), 2)]


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd73", run_id)
    pdfs = {
        "NIFS-DATA-054": RAW_ROOT / "NIFS-DATA-054.pdf",
        "NIFS-DATA-072": RAW_ROOT / "NIFS-DATA-072.pdf",
    }
    ocr_files = {
        "NIFS-DATA-054": OCR_ROOT / "054_ocr.txt",
        "NIFS-DATA-072": OCR_ROOT / "072_ocr.txt",
    }
    pages_by_doc = {}
    for key, path in ocr_files.items():
        if not path.is_file():
            raise FileNotFoundError(f"OCR text missing: {path}")
        text = path.read_text(encoding="utf-8", errors="replace")
        pages_by_doc[key] = _split_pages(text)
    p54 = pages_by_doc["NIFS-DATA-054"]
    p72 = pages_by_doc["NIFS-DATA-072"]
    # Extract text-section evidence from NIFS-054 (formulas and references); graphs are not digitized.
    p54_text_pages = []
    for name, body in p54[:10]:
        plain = " ".join(body.split())
        if re.search(r"formula|recombination|Argon|argon|Ref\.|Hulse|Mewe|Arnaud|Aldrovandi|Itikawa", plain, re.I):
            p54_text_pages.append({"page": name, "excerpt": plain[:900]})
    p54_ar_pages = [name for name, body in p54 if re.search(r"\bAr\b|Argon|argon", body, re.I)]
    # NIFS-072 scope and recommended-set table pages.
    intro = " ".join(p72[2][1].split()) if len(p72) > 2 else ""
    scope_exclusion = bool(re.search(r"ion papers|argon ion|not included", intro, re.I))
    recommended_titles = []
    table_pages = []
    for name, body in p72:
        plain = " ".join(body.split())
        if re.search(r"Electron Collision Cross Section Set for Argon|Cross Section Set", plain, re.I):
            recommended_titles.append({"page": name, "excerpt": plain[:500]})
        if int(name.split("-")[1].split(".")[0]) >= 199:
            token_numbers = re.findall(r"\b\d+(?:\.\d+)?\b", plain)
            table_pages.append({"page": name, "caption_excerpt": plain[:260], "numeric_token_count": len(token_numbers)})
    # OCR uncertainty: only pages with clean headings/formula text are extracted; numeric tables are marked unconfirmed.
    page_checks = []
    for key, pdf in pdfs.items():
        page_checks.append({
            "document": key,
            "pdf_path": PDF_REL(key),
            "pdf_sha256": sha256_file(pdf),
            "ocr_text_local": ocr_files[key].relative_to(ROOT).as_posix(),
            "ocr_text_sha256": sha256_file(ocr_files[key]),
            "ocr_pages": len(pages_by_doc[key]),
            "ocr_engine": "Windows.Media.Ocr (PowerShell WinRT), 150 dpi page renders (local-only)",
        })
    summary = {
        "milestone": "AKD-73 NIFS recombination/argon literature OCR verification",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "ocr_environment": {"engine": "Windows built-in OCR via PowerShell WinRT", "tesseract_available": False, "dpi_primary": 150, "raw_rendered_pages_local_only": True, "note": "OCR text and page images remain local; only page-level bibliographic facts and citations are tracked."},
        "documents": page_checks,
        "nifs_data_054": {
            "title_scope": "Kato & Asano, Comparison of Recombination Rate Coefficients Given by Empirical Formulas for Ions from Hydrogen through Nickel (NIFS-DATA-54, 1999)",
            "text_pages": p54_text_pages[:8],
            "ar_pages_detected": p54_ar_pages,
            "formula_sources_mentioned": ["Aldrovandi & Pequignot", "Mewe", "Hulse/MIST", "Arnaud & Rothenflug / Arnaud & Raymond", "Itikawa et al."],
            "numeric_data_extracted": 0,
            "data_registered": False,
            "reason": "The report compares empirical recombination formulas mainly through graphs (RR+DR total); OCR of graph pages does not yield reliably verified numerical tables. No numeric values were transcribed or registered by guessing; formula/citation map retained as literature evidence.",
        },
        "nifs_data_072": {
            "title_scope": "Hayashi, Bibliography of Electron and Photon Cross Sections with Atoms and Molecules Published in the 20th Century - Argon - (NIFS-DATA-72, 2003)",
            "scope_exclusion_of_argon_ions_verified": scope_exclusion,
            "scope_excerpt": intro[:450],
            "recommended_section_pages": recommended_titles,
            "table_page_ocr_summary": table_pages,
            "numeric_data_extracted": 0,
            "data_registered": False,
            "reason": "Report scope states argon-ion papers are not included in principle; it is a neutral-Ar bibliography plus a tentative recommended neutral-Ar electron collision cross section set. Numeric table OCR at 150 dpi is noisy and was not treated as verified data; recommended-set pages are recorded for targeted high-resolution/manual transcription only.",
        },
        "conclusion": "OCR converted scanned NIFS reports into searchable local text and verified scope/citations, but did not yield reliable machine-verifiable low-charge Ar+ recombination/DR numeric tables. No fabricated numeric data were registered in Data Hub; low-energy DR remains an explicit open gap and independent literature retrieval path.",
        "status": "COMPLETED",
    }
    if table_pages:
        write_csv(output_dir / "akd73_nifs072_table_pages.csv", table_pages)
    write_json(output_dir / "summary.json", summary)
    write_json(TRACKED_SUMMARY, summary)
    return summary


def PDF_REL(key: str) -> str:
    return (RAW_ROOT / f"{key}.pdf").relative_to(ROOT).as_posix()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({
        "run_id": summary["run_id"], "output_root": summary["output_root"], "elapsed_s": summary["elapsed_s"],
        "documents": summary["documents"], "nifs054": {k: v for k, v in summary["nifs_data_054"].items() if k not in ("text_pages",)},
        "nifs072": {k: v for k, v in summary["nifs_data_072"].items() if k not in ("table_page_ocr_summary",)},
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

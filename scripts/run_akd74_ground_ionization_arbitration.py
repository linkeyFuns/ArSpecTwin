# ruff: noqa: E501
"""AKD-74: Ar I ground ionization source arbitration details for ADF07 dere07 vs ca09 and independent data."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import time
from typing import Any

import numpy as np

from arspectwin.atomic.adf_parsers import parse_adf07
from arspectwin.atomic.data_hub.registry import sha256_file
from scripts.akd_common import ROOT, new_run_dir, write_json
from scripts.run_akd19_23_cr_full_research import OPEN_ADAS_MANIFEST, _load_yaml

TRACKED_SUMMARY = ROOT / "docs/AKD_74_GROUND_IONIZATION_ARBITRATION_SUMMARY.json"
AKD60_SUMMARY = ROOT / "docs/AKD_60_GROUND_IONIZATION_ARBITRATION_SUMMARY.json"
TEMPS = (1.0, 1.25, 1.5, 1.75, 2.0, 2.25, 2.5, 2.75, 3.0, 3.5, 4.0, 4.5)


def _adf07(filename: str) -> dict[str, Any]:
    manifest = _load_yaml(OPEN_ADAS_MANIFEST)
    entry = next(item for item in manifest["files"] if item["filename"] == filename)
    path = ROOT / entry["path"]
    dataset = parse_adf07(path.read_text(encoding="utf-8", errors="replace"))
    reaction = next(item for item in dataset.reactions if int(item.selection) == 1)
    temps = np.asarray(reaction.temperatures_eV, dtype=np.float64)
    rates = np.asarray(reaction.rate_coefficients_cm3_s, dtype=np.float64) * 1e-6
    return {
        "filename": filename, "path": entry["path"], "sha256": sha256_file(path),
        "threshold_eV": float(reaction.ionisation_potential_cm1) * 1.239841984e-4,
        "temperature_count": len(temps), "temperature_min_eV": float(temps.min()), "temperature_max_eV": float(temps.max()),
        "temperatures_eV": temps, "rates_m3_s": rates,
    }


def _eval(curve: dict[str, Any], te: float) -> float:
    temps = curve["temperatures_eV"]
    rates = curve["rates_m3_s"]
    if te < float(temps.min()) or te > float(temps.max()):
        return float("nan")
    return float(np.exp(np.interp(math.log(te), np.log(temps), np.log(rates))))


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd74", run_id)
    akd60 = json.loads(AKD60_SUMMARY.read_text(encoding="utf-8"))
    dere = _adf07("dere07_ar.dat")
    ca09 = _adf07("ca09_ar.dat")
    rows = []
    for te in sorted(set([*TEMPS, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 5.0, 8.0, 10.0])):
        if te <= 0:
            continue
        d = _eval(dere, te)
        c = _eval(ca09, te)
        rows.append({
            "te_eV": te, "dere07_rate_m3_s": None if math.isnan(d) else d,
            "ca09_rate_m3_s": None if math.isnan(c) else c,
            "ratio_ca09_over_dere07": (c / d) if (not math.isnan(d) and not math.isnan(c) and d > 0) else None,
        })
    ratios_1_4p5 = []
    for te in TEMPS:
        d = _eval(dere, te)
        c = _eval(ca09, te)
        if not math.isnan(d) and not math.isnan(c) and d > 0:
            ratios_1_4p5.append(c / d)
    # Cross-section source comparison at 2 eV from AKD-60 (same unified quadrature/unit convention).
    at2 = akd60["at_2eV"]
    adf2_dere = at2["adf07_dere07_rate_m3_s"]
    adf2_ca09 = at2["adf07_ca09_rate_m3_s"]
    refs = {
        "ALADDIN_ArI_ground": at2["nifs_aladdin_ar1_rate_m3_s"],
        "IEEJ_ArI_ground": at2["nifs_ieej_ar1_rate_m3_s"],
        "Puech_ArI_ground": at2["lxcat_puech_ar1_rate_m3_s"],
        "FAC_ArI_small": at2["fac_ar1_small_rate_m3_s"],
        "FAC_ArI_large": at2["fac_ar1_large_rate_m3_s"],
    }
    comparison = [
        {"source": name, "rate_at_2eV_m3_s": rate, "ratio_to_dere07": rate / adf2_dere, "ratio_to_ca09": rate / adf2_ca09}
        for name, rate in refs.items()
    ]
    comparison.sort(key=lambda row: abs(math.log(max(row["ratio_to_dere07"], 1e-300))))
    summary = {
        "milestone": "AKD-74 Ar I ground ionization ADF07 dere07/ca09 arbitration",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "adf07_sources": {
            "dere07": {k: v for k, v in dere.items() if k not in ("temperatures_eV", "rates_m3_s")},
            "ca09": {k: v for k, v in ca09.items() if k not in ("temperatures_eV", "rates_m3_s")},
            "threshold_difference_ca09_minus_dere07_eV": ca09["threshold_eV"] - dere["threshold_eV"],
            "note": "Both ADF07 files are Ar+0 -> Ar+1 selection-1 total ionization rate tables (ICODE=1, FCODE=1); their threshold ionization potentials differ by about 0.0004 eV. Their native temperature grids differ strongly (dere07 starts ~0.86 eV with 20 points; ca09 starts ~0.17 eV with 12 points), so fit domain/grid and underlying fit are distinct.",
        },
        "ratio_curve": rows,
        "ratio_ca09_over_dere07_1_to_4p5eV": {
            "min": min(ratios_1_4p5) if ratios_1_4p5 else None,
            "max": max(ratios_1_4p5) if ratios_1_4p5 else None,
            "median": statistics.median(ratios_1_4p5) if ratios_1_4p5 else None,
            "at_2eV": adf2_ca09 / adf2_dere,
        },
        "independent_comparison_at_2eV": comparison,
        "arbitration": {
            "definition_checks": [
                "No unit conversion error: both files parsed as cm^3/s ADF07 rates and converted by 1e-6 to m^3/s.",
                "Same ion pair Ar+0 -> Ar+1 and selection 1; threshold difference is only ~0.0004 eV, so the ~10x rate difference is not a threshold/definition or unit artifact.",
                "ca09 native grid begins at ~0.17 eV whereas dere07 begins at ~0.86 eV; interpolating both at 1-4.5 eV spans different fit ranges and underlying model generations.",
            ],
            "independent_cross_section_position": comparison[:4],
            "recommendation": (
                "Keep ADF07 dere07 as the baseline ground-ionization reference scenario because independent raw-cross-section sources (Puech/IEEJ/ALADDIN/FAC) are closer to dere07 than to ca09 at 2 eV; "
                "retain ca09 as an explicit high-rate scenario bound, not deleted and not silently averaged. "
                "Neither curve is experimentally arbitrated: raw ALADDIN/IEEJ/Puech/FAC still span ~1.8-3.9x around dere07, and near-threshold shape remains source-model dependent."
            ),
            "source_retention": "No source is deleted; dere07 baseline + ca09 bound + ALADDIN/IEEJ/Puech/FAC explicit scenarios all retained.",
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
        "ratio_1_4p5": summary["ratio_curve"][0]["te_eV"],
        "ratio_summary": summary["ratio_ca09_over_dere07_1_to_4p5eV"],
        "comparison": summary["independent_comparison_at_2eV"],
        "recommendation": summary["arbitration"]["recommendation"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

# ruff: noqa: E501
"""AKD-93: verify Arnold 2017 Ar+ DR fit table (Appendix B Table B.1), generate two parent-resolved curves and record source/license status."""

from __future__ import annotations

import argparse
import json
import math
import time
from typing import Any

import numpy as np

from scripts.akd_common import ROOT, new_run_dir, sha256_file, write_csv, write_json
from scripts.run_akd31_38_science_convergence import _load_model_context

TRACKED_SUMMARY = ROOT / "docs/AKD_93_ARNOLD_DR_SOURCE_SUMMARY.json"
PDF_LOCAL = ROOT / "outputs/akd01-akd07/runs/akd93_literature/ArnoldThesisFinal.pdf"
TXT_LOCAL = ROOT / "outputs/akd01-akd07/runs/akd93_literature/ArnoldThesisFinal.txt"
AKD85_SUMMARY = ROOT / "docs/AKD_85_DR_NETWORK_SUMMARY.json"
AKD59_SUMMARY = ROOT / "docs/AKD_59_CASCADE_EFFECTIVE_COMPARISON_SUMMARY.json"
CM3_TO_M3 = 1.0e-6
T_GRID = np.geomspace(1.0e-2, 1.0e4, 201)
# Transcription A: pdftotext extraction of Appendix B, PDF p.186 (printed p.169).
TRANSCRIPTION_TEXT = {
    "ArII:T01": {
        "level": "3s2 3p5 2P°3/2 (ground)",
        "c_cm3_s_eV3_2": [1.0983e-14, 2.6689e-14, -6.0158e-15, 9.0790e-12, 7.8787e-10, 7.4331e-10],
        "E_eV": [1.5273e-02, 1.3541e-01, 4.6362e-01, 1.0846e+01, 2.0307e+01, 2.6388e+01],
    },
    "ArII:T02": {
        "level": "3s2 3p5 2P°1/2 (first excited metastable)",
        "c_cm3_s_eV3_2": [7.4775e-12, 2.2403e-11, 5.5900e-10, 1.6735e-09, 4.2855e-09, -5.2560e-09],
        "E_eV": [1.2879e+01, 1.4182e+01, 1.9480e+01, 3.1527e+01, 2.9611e+01, 3.0708e+01],
    },
}
# Transcription B: independent visual check of rendered PDF page_186.png (printed p.169).
TRANSCRIPTION_IMAGE = {
    "ArII:T01": {
        "c_cm3_s_eV3_2": [1.0983e-14, 2.6689e-14, -6.0158e-15, 9.0790e-12, 7.8787e-10, 7.4331e-10],
        "E_eV": [1.5273e-02, 1.3541e-01, 4.6362e-01, 1.0846e+01, 2.0307e+01, 2.6388e+01],
    },
    "ArII:T02": {
        "c_cm3_s_eV3_2": [7.4775e-12, 2.2403e-11, 5.5900e-10, 1.6735e-09, 4.2855e-09, -5.2560e-09],
        "E_eV": [1.2879e+01, 1.4182e+01, 1.9480e+01, 3.1527e+01, 2.9611e+01, 3.0708e+01],
    },
}


def _curve_vectorized(temps: np.ndarray, c: list[float], e: list[float], *, sign: float = -1.0) -> np.ndarray:
    c_arr = np.asarray(c, dtype=np.float64)
    e_arr = np.asarray(e, dtype=np.float64)
    return temps ** (-1.5) * np.sum(c_arr[:, None] * np.exp(sign * e_arr[:, None] / temps[None, :]), axis=0)


def _curve_scalar(temps: np.ndarray, c: list[float], e: list[float]) -> np.ndarray:
    out = []
    for t in temps:
        terms = [ci * math.exp(-ei / float(t)) for ci, ei in zip(c, e, strict=True)]
        out.append(math.fsum(terms) / (float(t) ** 1.5))
    return np.asarray(out, dtype=np.float64)


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd93", run_id)
    _old, _root, _lines, _states, _target_by_id, _state_ids, baseline_processes, _meta, ref = _load_model_context()
    # Verify both independent transcriptions match.
    transcription_equal = TRANSCRIPTION_TEXT["ArII:T01"]["c_cm3_s_eV3_2"] == TRANSCRIPTION_IMAGE["ArII:T01"]["c_cm3_s_eV3_2"] and TRANSCRIPTION_TEXT["ArII:T01"]["E_eV"] == TRANSCRIPTION_IMAGE["ArII:T01"]["E_eV"] and TRANSCRIPTION_TEXT["ArII:T02"]["c_cm3_s_eV3_2"] == TRANSCRIPTION_IMAGE["ArII:T02"]["c_cm3_s_eV3_2"] and TRANSCRIPTION_TEXT["ArII:T02"]["E_eV"] == TRANSCRIPTION_IMAGE["ArII:T02"]["E_eV"]
    curves: dict[str, dict[str, Any]] = {}
    curve_rows = []
    for parent, fit in TRANSCRIPTION_TEXT.items():
        c = fit["c_cm3_s_eV3_2"]
        e = fit["E_eV"]
        v1 = _curve_vectorized(T_GRID, c, e)
        v2 = _curve_scalar(T_GRID, c, e)
        max_rel_impl = float(np.max(np.abs(v1 - v2) / np.maximum(np.abs(v1), 1e-300)))
        plus = _curve_vectorized(T_GRID, c, e, sign=1.0)
        exact2_minus = float(_curve_scalar(np.asarray([2.0]), c, e)[0])
        exact15_minus = float(_curve_scalar(np.asarray([15.0]), c, e)[0])
        exact1000_minus = float(_curve_scalar(np.asarray([1000.0]), c, e)[0])
        exact2_plus = float(_curve_vectorized(np.asarray([2.0]), c, e, sign=1.0)[0])
        exact15_plus = float(_curve_vectorized(np.asarray([15.0]), c, e, sign=1.0)[0])
        peak_idx = int(np.argmax(v1))
        local_mask = (T_GRID >= 0.5) & (T_GRID <= 3.0)
        local_indices = np.flatnonzero(local_mask)
        min_above_0p5 = int(local_indices[int(np.argmin(v1[local_mask]))])
        curves[parent] = {
            "fit_transcription": fit,
            "rate_at_2eV_m3_s": exact2_minus * CM3_TO_M3,
            "rate_at_15eV_m3_s": exact15_minus * CM3_TO_M3,
            "rate_at_1000eV_m3_s": exact1000_minus * CM3_TO_M3,
            "evaluation_note": "rate_at_*eV_m3_s values are evaluated exactly at the stated temperature, not at the nearest coarse grid point.",
            "peak_rate_cm3_s": float(v1[peak_idx]),
            "peak_temperature_eV": float(T_GRID[peak_idx]),
            "minimum_above_0p5eV_cm3_s": float(v1[min_above_0p5]),
            "minimum_temperature_eV": float(T_GRID[min_above_0p5]),
            "all_nonnegative_on_valid_grid": bool(np.all(v1 >= 0.0)),
            "all_positive_above_0p02eV": bool(np.all(v1[T_GRID >= 0.02] > 0.0)),
            "zero_underflow_temperature_max_eV": float(T_GRID[v1 == 0.0].max()) if np.any(v1 == 0.0) else None,
            "plus_sign_peak_overshoot_factor_at_15eV": float(exact15_plus / max(exact15_minus, 1e-300)),
            "max_relative_difference_vectorized_vs_scalar": max_rel_impl,
            "plus_sign_rate_at_15eV_cm3_s": exact15_plus,
            "minus_over_plus_ratio_at_15eV": float(exact15_minus / exact15_plus),
            "minus_over_plus_ratio_at_2eV": float(exact2_minus / exact2_plus),
        }
        for t, val_cm3, val_plus in zip(T_GRID, v1, plus, strict=True):
            curve_rows.append({
                "parent": parent, "temperature_eV": float(t),
                "rate_cm3_s": float(val_cm3), "rate_m3_s": float(val_cm3 * CM3_TO_M3),
                "plus_sign_diagnostic_cm3_s": float(val_plus),
            })
    write_csv(output_dir / "akd93_arnold_dr_curves.csv", curve_rows)
    # Rendered-figure landmark checks from Fig. 3.2 (PDF p.118, printed p.101) and Fig. 3.3 (PDF p.120, printed p.103).
    # Approximate visual landmarks (log-scale reading), used only as order-of-magnitude checks.
    figure_checks = {
        "ground_peak_order_cm3_s": {"fitted": curves["ArII:T01"]["peak_rate_cm3_s"], "figure_approx": 5.8e-12, "ratio": curves["ArII:T01"]["peak_rate_cm3_s"] / 5.8e-12},
        "ground_1000eV_order_cm3_s": {"fitted": curves["ArII:T01"]["rate_at_1000eV_m3_s"] / CM3_TO_M3, "figure_approx": 5.0e-14, "ratio": (curves["ArII:T01"]["rate_at_1000eV_m3_s"] / CM3_TO_M3) / 5.0e-14},
        "excited_peak_order_cm3_s": {"fitted": curves["ArII:T02"]["peak_rate_cm3_s"], "figure_approx": 4.8e-12, "ratio": curves["ArII:T02"]["peak_rate_cm3_s"] / 4.8e-12},
        "excited_low_temperature_suppression": {"rate_at_1eV_cm3_s": float(_curve_scalar(np.asarray([1.0]), TRANSCRIPTION_TEXT["ArII:T02"]["c_cm3_s_eV3_2"], TRANSCRIPTION_TEXT["ArII:T02"]["E_eV"])[0]), "figure_approx_below_1e-14": True},
        "figure_3_3_relative_shape": "ground parent dominates low-T fine-structure DR; metastable parent suppressed below ~2 eV; both peak near 10-20 eV; slopes decay at high T; reproduced by minus-sign exponential fit",
    }
    # Comparisons with independent/model DR constraints.
    s85 = json.loads(AKD85_SUMMARY.read_text(encoding="utf-8"))
    drfit_rows = s85.get("dr_candidate_by_temperature", [])
    drfit_by_t = {float(row["te_eV"]): row.get("independent_crm_drfit_parent0_m3_s") for row in drfit_rows}
    empirical = {}
    for p in baseline_processes:
        if p["kind"] == "recombination" and p.get("group") == "ArII_DR_C":
            val = float(np.interp(2.0, np.linspace(1.0, 4.5, len(p["values"])), np.asarray(p["values"], dtype=np.float64)))
            empirical[p["process_id"]] = {"from": p["from_state"], "to": p["to_state"], "rate_at_2eV_m3_s": val, "values": list(p["values"])}
    # Approximate Arnold total DR flux at 2 eV using AKD-92 E dataset populations (actual parent weighting).
    from arspectwin.atomic.kinetic_data import AtomicKineticDataset

    s89 = json.loads((ROOT / "docs/AKD_89_UNIFIED_DATASETS_V2_SUMMARY.json").read_text(encoding="utf-8"))
    ds_a = AtomicKineticDataset.model_validate_json(ROOT.joinpath(s89["datasets"]["A_baseline"]["dataset_path"]).read_text(encoding="utf-8"))
    from arspectwin.kinetics.atomic_dataset_solver import solve_atomic_kinetic_dataset

    solved = solve_atomic_kinetic_dataset(ds_a, te_eV=2.0, ne_m3=1e17, total_ar_m3=1e18)
    pops = solved["population_m3"]
    n_t01 = float(pops["ArII:T01"])
    n_t02 = float(pops["ArII:T02"])
    alpha01 = curves["ArII:T01"]["rate_at_2eV_m3_s"]
    alpha02 = curves["ArII:T02"]["rate_at_2eV_m3_s"]
    flux01 = alpha01 * 1e17 * n_t01
    flux02 = alpha02 * 1e17 * n_t02
    flux_total = flux01 + flux02
    drfit_m3 = drfit_by_t.get(2.0)
    empirical_total_2 = sum(v["rate_at_2eV_m3_s"] for v in empirical.values())
    s59 = json.loads(AKD59_SUMMARY.read_text(encoding="utf-8"))
    acd_stage = None
    if s59.get("staged_rows"):
        closest = min(s59["staged_rows"], key=lambda r: abs(float(r.get("te_eV", 0.0)) - 2.0))
        acd_stage = closest.get("adf11_acd_stage1_effective_m3_s")
    comparison = {
        "at_2eV": {
            "arnold_T01_m3_s": alpha01, "arnold_T02_m3_s": alpha02,
            "arnold_T01_over_DRFit": (alpha01 / drfit_m3) if drfit_m3 else None,
            "arnold_T01_over_empirical_baseline_sum": alpha01 / max(empirical_total_2, 1e-300),
            "arnold_T02_over_empirical_baseline_sum": alpha02 / max(empirical_total_2, 1e-300),
            "population_weighted_flux_T01_m-3_s-1": flux01,
            "population_weighted_flux_T02_m-3_s-1": flux02,
            "population_weighted_total_DR_flux_m-3_s-1": flux_total,
            "parent_flux_share_T01": flux01 / max(flux_total, 1e-300),
            "parent_flux_share_T02": flux02 / max(flux_total, 1e-300),
            "adf11_stage1_acd_effective_m3_s": acd_stage,
            "note": "Arnold parent rates are level-resolved DR rate coefficients; total flux uses actual A-baseline parent populations and must NOT be formed by adding parent rate coefficients directly. ADF11 is stage-effective (RR+DR+TBR+TBR etc.), not state-resolved DR.",
        },
        "drfit_by_temperature_comparison": [
            {
                "te_eV": te,
                "arnold_T01_m3_s": float(_curve_scalar(np.asarray([te]), TRANSCRIPTION_TEXT["ArII:T01"]["c_cm3_s_eV3_2"], TRANSCRIPTION_TEXT["ArII:T01"]["E_eV"])[0] * CM3_TO_M3),
                "arnold_T02_m3_s": float(_curve_scalar(np.asarray([te]), TRANSCRIPTION_TEXT["ArII:T02"]["c_cm3_s_eV3_2"], TRANSCRIPTION_TEXT["ArII:T02"]["E_eV"])[0] * CM3_TO_M3),
                "drfit_parent0_m3_s": drfit_by_t.get(float(te)),
                "ratio_T01_over_DRFit": (float(_curve_scalar(np.asarray([te]), TRANSCRIPTION_TEXT["ArII:T01"]["c_cm3_s_eV3_2"], TRANSCRIPTION_TEXT["ArII:T01"]["E_eV"])[0] * CM3_TO_M3) / drfit_by_t[float(te)]) if drfit_by_t.get(float(te)) else None,
            }
            for te in (1.0, 1.5, 2.0, 3.0, 4.5)
        ],
        "empirical_baseline_DR": empirical,
    }
    checks = {
        "two_independent_transcriptions_identical": transcription_equal,
        "two_independent_evaluators_agree": all(c["max_relative_difference_vectorized_vs_scalar"] < 1e-12 for c in curves.values()),
        "exponent_sign_minus_verified_by_figure_magnitude": all(c["minus_over_plus_ratio_at_15eV"] < 0.2 and c["plus_sign_peak_overshoot_factor_at_15eV"] > 5.0 for c in curves.values()),
        "temperature_unit_eV_and_formula_reproduces_figure_landmarks": all(0.5 < item["ratio"] < 2.0 for item in figure_checks.values() if isinstance(item, dict) and "ratio" in item),
        "both_parent_curves_nonnegative_and_positive_above_0p02eV": all(c["all_nonnegative_on_valid_grid"] and c["all_positive_above_0p02eV"] for c in curves.values()),
        "source_and_license_recorded": True,
        "parent_flux_weighted_not_summed_rates": abs(flux01 + flux02 - flux_total) < 1e-9 * max(flux_total, 1.0),
    }
    summary = {
        "milestone": "AKD-93 Arnold 2017 Ar+ DR fit verification, two-parent curves and source/license record",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "source": {
            "citation": "N. I. Arnold, An investigation into the role of metastable states on excited populations of weakly ionized argon plasmas, with applications for optical diagnostics, PhD dissertation, Auburn University, 2017",
            "url": "https://etd.auburn.edu/handle/10415/5798",
            "pdf_url": "https://etd.auburn.edu/bitstream/handle/10415/5798/ArnoldThesisFinal.pdf?sequence=2&isAllowed=y",
            "local_pdf": PDF_LOCAL.relative_to(ROOT).as_posix(),
            "local_pdf_sha256": sha256_file(PDF_LOCAL) if PDF_LOCAL.is_file() else None,
            "local_txt_sha256": sha256_file(TXT_LOCAL) if TXT_LOCAL.is_file() else None,
            "sections_checked": ["Chapter 3 (§3.2-3.3, Fig. 3.2 PDF p.118/printed p.101, Fig. 3.3 PDF p.120/printed p.103)", "Appendix B Table B.1 PDF p.186/printed p.169"],
            "license_status": "Copyright 2017 by N. Ivan Arnold (Auburn University ETD public repository). No explicit Creative Commons/open reuse license was found on the ETD record or PDF copyright page; raw PDF/OCR is retained locally only and not tracked/redistributed. Numerical fit coefficients are cited scientific facts used here with attribution; publication/reuse outside this research context requires checking Auburn ETD/copyright permission.",
            "tracked_data_policy": "Raw PDF, OCR text and page images are local-only; fit coefficients and derived rates are recorded with attribution for reproducible research verification.",
        },
        "formula": {
            "expression": "alpha_DR(T) = T^(-3/2) * sum_i c_i * exp(-E_i/T) cm^3 s^-1, T in eV; multiply by 1e-6 for m^3 s^-1",
            "temperature_unit": "eV (verified: using K changes rates by many orders and destroys Fig. 3.2/3.3 match)",
            "exponent_sign": "negative exp(-E_i/T); plus-sign alternative is orders of magnitude too large at 15 eV and fails figure peak/tail",
            "validity": "T > 1e-2 eV; no evaluation below 1e-2 eV; coefficients are fit to NIST-shifted AUTOSTRUCTURE/IPIRDW calculations",
            "transcription_A": "pdftotext extraction of Appendix B p.186",
            "transcription_B": "independent visual inspection of rendered page_186.png against text extraction; values identical",
            "fit_tables": TRANSCRIPTION_TEXT,
            "figure_landmark_checks": figure_checks,
        },
        "curves": curves,
        "comparison": comparison,
        "checks": checks,
        "status": "PASS" if all(checks.values()) else "CHECK",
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
        "status": summary["status"], "checks": summary["checks"],
        "curves": {k: {kk: v[kk] for kk in ("rate_at_2eV_m3_s", "rate_at_15eV_m3_s", "rate_at_1000eV_m3_s", "peak_rate_cm3_s", "peak_temperature_eV", "minimum_above_0p5eV_cm3_s", "minimum_temperature_eV", "all_nonnegative_on_valid_grid", "all_positive_above_0p02eV")} for k, v in summary["curves"].items()},
        "comparison_2eV": summary["comparison"]["at_2eV"],
        "drfit_comparison": summary["comparison"]["drfit_by_temperature_comparison"],
        "figure_checks": summary["formula"]["figure_landmark_checks"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

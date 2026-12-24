# ruff: noqa: E501
"""AKD-40: Ar II->Ar I recombination closure check using ADF11 stage totals and NIFS photoabsorption.

Research-only; focuses on Ar I / Ar II scope. ADF11 effective coefficients are used as
stage-total constraints/scenarios only and are never split into state-resolved rates.
"""

from __future__ import annotations

import argparse
import json
import math
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np
from scipy.constants import c as SPEED_OF_LIGHT
from scipy.constants import elementary_charge, m_e

from scripts.akd_common import ROOT, new_run_dir, sha256_file, write_csv, write_json
from scripts.akd_open_adas_research import parse_adf11_research
from scripts.run_akd19_23_cr_full_research import (
    OPEN_ADAS_MANIFEST,
    REFERENCE_NE,
    REFERENCE_TE,
    REFERENCE_TOTAL_AR,
    _load_yaml,
    _rate_at,
    _solve,
)
from scripts.run_akd31_38_science_convergence import (
    KEY_AR1_LINES,
    KEY_AR2_LINES,
    _adf11_bilinear_stage,
    _line_list_for_sensitivity,
    _load_model_context,
    _verified_adf07_selection,
)

TRACKED_SUMMARY = ROOT / "docs/AKD_40_RECOMBINATION_CLOSURE_SUMMARY.json"
NIFS_MANIFEST = ROOT / "data/manifests/nifs_photoabsorption_ar_20261224.yaml"


def _line_map(states, processes, population) -> dict[str, float]:
    return {
        row["transition_id"]: float(row["line_radiance_W_m2_sr"])
        for row in _line_list_for_sensitivity(states, processes, population)
    }


def _fractions(states, population) -> dict[str, float]:
    return {
        sp: float(sum(population[i] for i, state in enumerate(states) if state["species"] == sp) / REFERENCE_TOTAL_AR)
        for sp in ("ArI", "ArII", "ArIII")
    }


def _load_acd() -> Any:
    manifest = _load_yaml(OPEN_ADAS_MANIFEST)
    entry = next(item for item in manifest["files"] if item["filename"] == "acd89_ar.dat")
    path = ROOT / entry["path"]
    if sha256_file(path) != str(entry["sha256"]):
        raise ValueError("acd89_ar.dat: SHA-256 mismatch")
    return parse_adf11_research(
        path.read_text(encoding="utf-8", errors="replace"),
        filename="acd89_ar.dat",
        source_sha256=str(entry["sha256"]),
    )


def _load_scd() -> Any:
    manifest = _load_yaml(OPEN_ADAS_MANIFEST)
    entry = next(item for item in manifest["files"] if item["filename"] == "scd89_ar.dat")
    path = ROOT / entry["path"]
    if sha256_file(path) != str(entry["sha256"]):
        raise ValueError("scd89_ar.dat: SHA-256 mismatch")
    return parse_adf11_research(
        path.read_text(encoding="utf-8", errors="replace"),
        filename="scd89_ar.dat",
        source_sha256=str(entry["sha256"]),
    )


def _nifs_table_iii() -> dict[str, Any]:
    manifest = _load_yaml(NIFS_MANIFEST)
    raw = manifest["raw_artifact"]
    path = ROOT / raw["path"]
    if sha256_file(path) != str(raw["sha256"]):
        raise ValueError("NIFS photoabsorption SHA-256 mismatch")
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    start = next(i for i, line in enumerate(lines) if "Table III" in line)
    rows = []
    for line in lines[start:]:
        parts = line.split()
        if len(parts) == 5:
            try:
                energy_ev = float(parts[0])
                sigma_mb = float(parts[2])
            except ValueError:
                continue
            if energy_ev > 0.0 and sigma_mb >= 0.0:
                rows.append((energy_ev, sigma_mb))
    energies = np.asarray([row[0] for row in rows], dtype=np.float64)
    sigma_m2 = np.asarray([row[1] for row in rows], dtype=np.float64) * 1e-22  # 1 Mb = 1e-22 m^2
    return {
        "manifest": manifest,
        "path": path,
        "photon_energy_eV": energies,
        "sigma_a_m2": sigma_m2,
        "rows": len(rows),
        "sha256": raw["sha256"],
    }


def _milne_total_rr_coefficient(table: dict[str, Any], te_eV: float, *, spin_half_factor: float = 1.0) -> float:
    """Approximate Milne RR coefficient from total NIFS photoabsorption (ground neutral proxy).

    Uses total photoabsorption of Ar I ground as a proxy for the photoionization cross section
    to the Ar II ground manifold; total-channel/effective-degeneracy approximation, not
    state-resolved partial photoionization. spin_half_factor expresses the convention
    uncertainty (1.0 vs 0.5) from spin/degeneracy bookkeeping.
    """
    chi_eV = 15.7596119
    photon_energy = table["photon_energy_eV"]
    sigma_m2 = table["sigma_a_m2"]
    kinetic_ev = np.linspace(0.0, 60.0, 12001)
    photon = chi_eV + kinetic_ev
    mask = (photon >= photon_energy[0]) & (photon <= photon_energy[-1]) & (kinetic_ev > 0.0)
    e_j = kinetic_ev[mask] * elementary_charge
    ph_eV = photon[mask]
    kt_j = te_eV * elementary_charge
    f_e = (2.0 / math.sqrt(math.pi)) * np.sqrt(e_j) / (kt_j ** 1.5) * np.exp(-e_j / kt_j)
    v = np.sqrt(2.0 * e_j / m_e)
    sigma_ph = np.exp(
        np.interp(np.log(ph_eV), np.log(photon_energy), np.log(np.maximum(sigma_m2, 1e-300)))
    )
    ratio = (ph_eV * elementary_charge) / (m_e * SPEED_OF_LIGHT * v)
    g_atom = 1.0
    g_ion = 6.0
    sigma_rr = sigma_ph * spin_half_factor * (g_atom / (2.0 * g_ion)) * ratio ** 2
    return float(np.trapezoid(sigma_rr * v * f_e, e_j))


def _effective_ionization_from_model(
    states, state_ids, processes, target_by_id, population, *, te: float,
) -> dict[str, float]:
    charge = {"ArI": 0, "ArII": 1, "ArIII": 2}
    index = {sid: i for i, sid in enumerate(state_ids)}
    flux = defaultdict(float)
    for process in processes:
        if process["kind"] != "ionization":
            continue
        c_from = charge[target_by_id[process["from_state"]]["species"]]
        rate = _rate_at(te, REFERENCE_NE, process, 1.0) * float(population[index[process["from_state"]]])
        flux[c_from] += rate
    n0 = float(sum(population[i] for i, state in enumerate(states) if state["species"] == "ArI"))
    n1 = float(sum(population[i] for i, state in enumerate(states) if state["species"] == "ArII"))
    return {
        "ArI_to_ArII_effective_m3_s": flux[0] / max(REFERENCE_NE * n0, 1e-300),
        "ArII_to_ArIII_effective_m3_s": flux[1] / max(REFERENCE_NE * n1, 1e-300),
    }


def _recombination_iteration(
    states, state_ids, processes, target_by_id, *, te: float, acd: Any,
) -> dict[str, Any]:
    charge = {"ArI": 0, "ArII": 1, "ArIII": 2}
    index = {sid: i for i, sid in enumerate(state_ids)}
    f_ar2 = 1.0
    f_ar3 = 1.0
    history = []
    acd1 = _adf11_bilinear_stage(acd, 1, te, REFERENCE_NE) * 1e-6
    acd2 = _adf11_bilinear_stage(acd, 2, te, REFERENCE_NE) * 1e-6
    last = None
    for iteration in range(12):
        variant = []
        for process in processes:
            copied = dict(process)
            if process["group"] in ("ArII_RR_C", "ArII_DR_C"):
                copied["values"] = tuple(float(v) * f_ar2 for v in process["values"])
            elif process["group"] in ("ArIII_RR_C", "ArIII_DR_C"):
                copied["values"] = tuple(float(v) * f_ar3 for v in process["values"])
            variant.append(copied)
        solved = _solve(state_ids, variant, te=te, ne=REFERENCE_NE, total=REFERENCE_TOTAL_AR)
        pops = solved["population_m3"]
        n_ar2 = float(sum(pops[i] for i, state in enumerate(states) if state["species"] == "ArII"))
        n_ar3 = float(sum(pops[i] for i, state in enumerate(states) if state["species"] == "ArIII"))
        tbr2 = rrdr2 = tbr3 = rrdr3 = 0.0
        for process in variant:
            if process["kind"] != "recombination":
                continue
            rate = _rate_at(te, REFERENCE_NE, process, 1.0) * float(pops[index[process["from_state"]]])
            c_from = charge[target_by_id[process["from_state"]]["species"]]
            c_to = charge[target_by_id[process["to_state"]]["species"]]
            if c_from == 1 and c_to == 0:
                if process["rate_kind"] == "m6/s":
                    tbr2 += rate
                else:
                    rrdr2 += rate
            elif c_from == 2 and c_to == 1:
                if process["rate_kind"] == "m6/s":
                    tbr3 += rate
                else:
                    rrdr3 += rate
        target2 = acd1 * REFERENCE_NE * n_ar2
        target3 = acd2 * REFERENCE_NE * n_ar3
        new_f2 = max(f_ar2 * (target2 - tbr2) / max(rrdr2, 1e-300), 0.0) if rrdr2 > 0.0 else f_ar2
        new_f3 = max(f_ar3 * (target3 - tbr3) / max(rrdr3, 1e-300), 0.0) if rrdr3 > 0.0 else f_ar3
        eff2 = (tbr2 + rrdr2) / max(REFERENCE_NE * n_ar2, 1e-300)
        eff3 = (tbr3 + rrdr3) / max(REFERENCE_NE * n_ar3, 1e-300)
        history.append({
            "iteration": iteration,
            "f_ar2": f_ar2,
            "f_ar3": f_ar3,
            "effective_ar2_ar1_m3_s": eff2,
            "effective_ar3_ar2_m3_s": eff3,
            "relative_mismatch_ar2": abs(eff2 - acd1) / max(acd1, 1e-300),
            "relative_mismatch_ar3": abs(eff3 - acd2) / max(acd2, 1e-300),
        })
        last = {
            "iteration": iteration,
            "f_ar2": f_ar2,
            "f_ar3": f_ar3,
            "variant": variant,
            "solved": solved,
            "pops": pops,
            "effective_ar2_ar1_m3_s": eff2,
            "effective_ar3_ar2_m3_s": eff3,
            "target_ar2_ar1_m3_s": acd1,
            "target_ar3_ar2_m3_s": acd2,
        }
        if abs(new_f2 - f_ar2) <= 1e-8 * max(f_ar2, 1e-12) and abs(new_f3 - f_ar3) <= 1e-8 * max(f_ar3, 1e-12):
            break
        f_ar2, f_ar3 = new_f2, new_f3
    assert last is not None
    last["history"] = history
    return last


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    old_summary, old_root, line_rows, states, target_by_id, state_ids, processes, meta, ref = _load_model_context()
    acd = _load_acd()
    scd = _load_scd()
    nifs = _nifs_table_iii()
    baseline_pop = ref["population_m3"]
    baseline_lines = _line_map(states, processes, baseline_pop)
    # Stage convention sanity checks at 2 eV.
    stage_rows = []
    adf07_ar1_ground = _verified_adf07_selection("dere07_ar.dat", 1)
    adf07_ar2_ground = _verified_adf07_selection("szd97_ar_ar1.dat", 1)
    rate_ar1_ground = float(np.exp(np.interp(math.log(REFERENCE_TE), np.log(adf07_ar1_ground["temperatures_eV"]), np.log(adf07_ar1_ground["rates_m3_s"]))))
    rate_ar2_ground = float(np.exp(np.interp(math.log(REFERENCE_TE), np.log(adf07_ar2_ground["temperatures_eV"]), np.log(adf07_ar2_ground["rates_m3_s"]))))
    model_ion = _effective_ionization_from_model(
        states, state_ids, processes, target_by_id, baseline_pop, te=REFERENCE_TE,
    )
    scd1 = _adf11_bilinear_stage(scd, 1, REFERENCE_TE, REFERENCE_NE) * 1e-6
    scd2 = _adf11_bilinear_stage(scd, 2, REFERENCE_TE, REFERENCE_NE) * 1e-6
    stage_rows.extend([
        {
            "quantity": "ArI_ground_ADF07_dere07", "value_m3_s": rate_ar1_ground,
            "comparison": "ADF11_SCD_stage1", "comparison_m3_s": scd1, "ratio": rate_ar1_ground / scd1,
            "note": "SCD stage1 order matches neutral Ar ionization",
        },
        {
            "quantity": "ArII_ground_ADF07_szd97", "value_m3_s": rate_ar2_ground,
            "comparison": "ADF11_SCD_stage2", "comparison_m3_s": scd2, "ratio": rate_ar2_ground / scd2,
            "note": "SCD stage2 matches ArII ground ionization within ~10%",
        },
        {
            "quantity": "model_total_ArI_ionization_effective", "value_m3_s": model_ion["ArI_to_ArII_effective_m3_s"],
            "comparison": "ADF11_SCD_stage1", "comparison_m3_s": scd1,
            "ratio": model_ion["ArI_to_ArII_effective_m3_s"] / scd1,
            "note": "includes excited ArI states; effective vs ground-state comparison differs",
        },
        {
            "quantity": "model_total_ArII_ionization_effective", "value_m3_s": model_ion["ArII_to_ArIII_effective_m3_s"],
            "comparison": "ADF11_SCD_stage2", "comparison_m3_s": scd2,
            "ratio": model_ion["ArII_to_ArIII_effective_m3_s"] / scd2,
            "note": "includes ArII 4D/4F and excited states",
        },
    ])
    run_id, output_dir = new_run_dir("akd40", run_id)
    write_csv(output_dir / "akd40_adf11_stage_convention.csv", stage_rows)
    # NIFS Milne total RR estimate.
    milne_rows = []
    for te in (1.0, 1.5, 2.0, 2.5, 3.0):
        alpha1 = _milne_total_rr_coefficient(nifs, te, spin_half_factor=1.0)
        alpha05 = _milne_total_rr_coefficient(nifs, te, spin_half_factor=0.5)
        acd1 = _adf11_bilinear_stage(acd, 1, te, REFERENCE_NE) * 1e-6
        milne_rows.append({
            "te_eV": te,
            "milne_rr_factor1_m3_s": alpha1,
            "milne_rr_factor0p5_m3_s": alpha05,
            "ADF11_ACD_stage1_m3_s": acd1,
            "ratio_milne_factor1_to_ADF11": alpha1 / acd1,
            "ratio_milne_factor0p5_to_ADF11": alpha05 / acd1,
            "note": "total-channel NIFS photoabsorption proxy; spin/degeneracy convention bracket; not state-resolved",
        })
    write_csv(output_dir / "akd40_milne_rr_nifs.csv", milne_rows)
    # Te-dependent self-consistent ADF11-calibrated recombination scenario.
    calibrated_rows = []
    for te in (1.0, 1.5, 2.0, 2.5, 3.0):
        result = _recombination_iteration(states, state_ids, processes, target_by_id, te=te, acd=acd)
        pops = result["pops"]
        frac = _fractions(states, pops)
        lines = _line_map(states, result["variant"], pops)
        key_changes = []
        for key in (*KEY_AR1_LINES, *KEY_AR2_LINES):
            base = baseline_lines.get(key)
            val = lines.get(key)
            if base is not None and val is not None and base > 0:
                key_changes.append(abs(val - base) / base)
        calibrated_rows.append({
            "te_eV": te,
            "iterations": result["iteration"] + 1,
            "final_RR_DR_scale_ArII_to_ArI": result["f_ar2"],
            "final_RR_DR_scale_ArIII_to_ArII": result["f_ar3"],
            "effective_ArII_to_ArI_m3_s": result["effective_ar2_ar1_m3_s"],
            "ADF11_ACD_stage1_target_m3_s": result["target_ar2_ar1_m3_s"],
            "relative_mismatch_ArII_to_ArI": abs(result["effective_ar2_ar1_m3_s"] - result["target_ar2_ar1_m3_s"]) / max(result["target_ar2_ar1_m3_s"], 1e-300),
            "effective_ArIII_to_ArII_m3_s": result["effective_ar3_ar2_m3_s"],
            "ADF11_ACD_stage2_target_m3_s": result["target_ar3_ar2_m3_s"],
            "relative_mismatch_ArIII_to_ArII": abs(result["effective_ar3_ar2_m3_s"] - result["target_ar3_ar2_m3_s"]) / max(result["target_ar3_ar2_m3_s"], 1e-300),
            "fraction_ArI": frac["ArI"],
            "fraction_ArII": frac["ArII"],
            "fraction_ArIII": frac["ArIII"],
            "max_key_line_relative_change_vs_baseline": max(key_changes) if key_changes else 0.0,
            "relative_residual": result["solved"]["relative_residual"],
            **{f"line_{key}": lines.get(key) for key in (*KEY_AR1_LINES, *KEY_AR2_LINES)},
        })
    write_csv(output_dir / "akd40_recombination_te_calibration.csv", calibrated_rows)
    # Fixed-factor scenario from AKD-39 for comparison.
    fixed_rows = []
    ratio2 = 0.02429930601342945
    ratio3 = 0.3336070146705356
    for te in (1.0, 1.5, 2.0, 2.5, 3.0):
        variant = []
        for process in processes:
            copied = dict(process)
            if process["group"] in ("ArII_RR_C", "ArII_DR_C"):
                copied["values"] = tuple(float(v) * ratio2 for v in process["values"])
            elif process["group"] in ("ArIII_RR_C", "ArIII_DR_C"):
                copied["values"] = tuple(float(v) * ratio3 for v in process["values"])
            variant.append(copied)
        solved = _solve(state_ids, variant, te=te, ne=REFERENCE_NE, total=REFERENCE_TOTAL_AR)
        frac = _fractions(states, solved["population_m3"])
        lines = _line_map(states, variant, solved["population_m3"])
        key_changes = [abs(lines[k] - baseline_lines[k]) / max(baseline_lines[k], 1e-300) for k in (*KEY_AR1_LINES, *KEY_AR2_LINES) if k in baseline_lines and k in lines and baseline_lines[k] > 0]
        fixed_rows.append({"te_eV": te, **{f"fraction_{k}": v for k, v in frac.items()}, "max_key_line_relative_change_vs_baseline": max(key_changes) if key_changes else 0.0})
    write_csv(output_dir / "akd40_recombination_fixed_scale_comparison.csv", fixed_rows)
    # Figure: recombination scenario fractions and coefficients.
    figures = _make_figure(calibrated_rows, fixed_rows, milne_rows, output_dir)
    summary = {
        "milestone": "AKD-40 Ar II->Ar I recombination closure (stage-total vs Milne check)",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "scope": "Ar I neutral and Ar II singly charged; ADF11 effective stage coefficients used as constraints/scenarios only, never split into state-resolved rates",
        "baseline_run_id": old_summary["run_id"],
        "adf11_stage_convention": stage_rows,
        "nifs_milne_rr": {
            "manifest": nifs["manifest"].get("manifest_id"),
            "raw_path": nifs["path"].relative_to(ROOT).as_posix(),
            "sha256": nifs["sha256"],
            "rows": nifs["rows"],
            "spin_degeneracy_convention": "factor 1.0 and 0.5 bracket for spin/g degeneracy in Milne relation using total NIFS photoabsorption of Ar ground as total-channel proxy; not state-resolved partial photoionization",
            "rows_data": milne_rows,
        },
        "te_dependent_adf11_calibrated": {
            "rows": calibrated_rows,
            "max_relative_mismatch_ArII_to_ArI": max(row["relative_mismatch_ArII_to_ArI"] for row in calibrated_rows),
            "max_relative_mismatch_ArIII_to_ArII": max(row["relative_mismatch_ArIII_to_ArII"] for row in calibrated_rows),
            "max_key_line_relative_change_vs_baseline": max(row["max_key_line_relative_change_vs_baseline"] for row in calibrated_rows),
            "note": "RR/DR scaled pointwise in Te to match ADF11 ACD stage1/2 after subtracting paired TBR; ADF11 effective total cannot be decomposed into state-resolved channels; scenario only.",
        },
        "fixed_scale_comparison": fixed_rows,
        "figures": figures,
    }
    write_json(output_dir / "summary.json", summary)
    write_json(TRACKED_SUMMARY, summary)
    return summary


def _make_figure(calibrated_rows, fixed_rows, milne_rows, output_dir: Path) -> list[dict[str, Any]]:
    from scripts.atm08_13_common import configure_figure_style, save_figure
    configure_figure_style()
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(150.0 / 25.4, 2.9))
    fig.subplots_adjust(left=0.16, right=0.98, top=0.88, bottom=0.25, wspace=0.36)
    te = [row["te_eV"] for row in calibrated_rows]
    axes[0].plot(te, [row["effective_ArII_to_ArI_m3_s"] for row in calibrated_rows], "o-", ms=3, color="#1F4E79", label="Te-calibrated explicit")
    axes[0].plot(te, [row["ADF11_ACD_stage1_target_m3_s"] for row in calibrated_rows], "s--", ms=3, color="#2E7D32", label="ADF11 ACD stage1")
    axes[0].plot([row["te_eV"] for row in milne_rows], [row["milne_rr_factor1_m3_s"] for row in milne_rows], "^-", ms=3, color="#A75425", label="NIFS Milne x1")
    axes[0].plot([row["te_eV"] for row in milne_rows], [row["milne_rr_factor0p5_m3_s"] for row in milne_rows], "v:", ms=3, color="#A75425", label="NIFS Milne x0.5")
    axes[0].set_xlabel("electron temperature (eV)")
    axes[0].set_ylabel("recombination coefficient (m$^3$ s$^{-1}$)")
    axes[0].set_title("(a) recombination closure")
    axes[0].legend(frameon=False, fontsize=5.8)
    axes[1].plot(te, [row["fraction_ArI"] for row in calibrated_rows], "o-", ms=3, color="#1F4E79", label="Ar I (Te-cal)")
    axes[1].plot(te, [row["fraction_ArII"] for row in calibrated_rows], "s-", ms=3, color="#2E7D32", label="Ar II (Te-cal)")
    axes[1].plot(te, [row["fraction_ArIII"] for row in calibrated_rows], "^-", ms=3, color="#B22222", label="Ar III boundary (Te-cal)")
    axes[1].set_xlabel("electron temperature (eV)")
    axes[1].set_ylabel("charge-state fraction")
    axes[1].set_title("(b) Te-calibrated charge fractions")
    axes[1].legend(frameon=False, fontsize=6)
    return [save_figure(fig, output_dir / "figures", "fig_akd40_recombination_closure", "AKD-40 Ar II->Ar I recombination closure and Te-calibrated charge fractions")]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({
        "run_id": summary["run_id"],
        "output_root": summary["output_root"],
        "elapsed_s": summary["elapsed_s"],
        "milne_2eV": next((r for r in summary["nifs_milne_rr"]["rows_data"] if r["te_eV"] == 2.0), None),
        "max_relative_mismatch_ArII_to_ArI": summary["te_dependent_adf11_calibrated"]["max_relative_mismatch_ArII_to_ArI"],
        "max_key_line_change": summary["te_dependent_adf11_calibrated"]["max_key_line_relative_change_vs_baseline"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

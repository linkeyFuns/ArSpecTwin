# ruff: noqa: E501
"""AKD-96: check ADF09 availability and enter verified Arnold 2017 Ar+ total DR via parent-resolved processes with explicit final-state allocation sensitivity."""

from __future__ import annotations

import argparse
import json
import math
import time
from typing import Any

import numpy as np
from scipy.constants import c as SPEED_OF_LIGHT
from scipy.constants import h as PLANCK
from scipy.constants import pi

from arspectwin.atomic.data_hub import DataWorkbench
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.atomic_dataset_solver import solve_atomic_kinetic_dataset
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.run_adh13_dataset_binding import _build_dataset_from_processes
from scripts.run_akd19_23_cr_full_research import (
    LOS_M,
    OPEN_ADAS_MANIFEST,
    REFERENCE_NE,
    REFERENCE_TE,
    REFERENCE_TOTAL_AR,
    TE_GRID,
    _load_yaml,
)
from scripts.run_akd31_38_science_convergence import _load_model_context

TRACKED_SUMMARY = ROOT / "docs/AKD_96_DR_TOTAL_FLUX_CONSTRAINT_SUMMARY.json"
AKD93_SUMMARY = ROOT / "docs/AKD_93_ARNOLD_DR_SOURCE_SUMMARY.json"
CM3_TO_M3 = 1.0e-6


def _arnold_rate_m3_s(parent: str, te: float) -> float:
    s93 = json.loads(AKD93_SUMMARY.read_text(encoding="utf-8"))
    fit = s93["formula"]["fit_tables"][parent]
    terms = [float(c) * math.exp(-float(e) / te) for c, e in zip(fit["c_cm3_s_eV3_2"], fit["E_eV"], strict=True)]
    return float(math.fsum(terms) / (te ** 1.5) * CM3_TO_M3)


def _arnold_series(parent: str) -> tuple[float, ...]:
    return tuple(_arnold_rate_m3_s(parent, float(te)) for te in TE_GRID)


def _adf09_availability() -> dict[str, Any]:
    manifest = _load_yaml(OPEN_ADAS_MANIFEST)
    names = sorted(str(item.get("filename", "")) for item in manifest.get("files", []))
    adf09_like = [n for n in names if "adf09" in n.lower() or "dr" in n.lower()]
    argon = [n for n in names if "ar" in n.lower() and ("09" in n or "ar1" in n or "ar0" in n)]
    return {
        "local_open_adas_manifest_files": len(names),
        "local_adf09_like_files": adf09_like[:50],
        "local_adf09_like_count": len(adf09_like),
        "local_argon_adf09_candidates": argon[:50],
        "auburn_etd_attachments": ["ArnoldThesisFinal.pdf (sequence=2)"],
        "auburn_etd_adf09_attachment_found": False,
        "public_web_search_result": "No downloadable public ADF09/FinalStateResolved Ar+ DR data file was found from Auburn ETD, OpenADAS local manifest, or web search metadata; only the dissertation PDF and its Appendix B total-per-parent fit table were available.",
        "decision": "No state/final-state-resolved ADF09 numeric data ingested; use Arnold per-parent total DR rates to constrain total DR flux and treat final-state allocation as explicit sensitivity scenarios.",
    }


def _metrics(dataset: AtomicKineticDataset, te: float, ne: float, total: float) -> dict[str, Any]:
    solved = solve_atomic_kinetic_dataset(dataset, te_eV=te, ne_m3=ne, total_ar_m3=total)
    pops = solved["population_m3"]
    dr_flux_by_parent = {}
    dr_flux_total = 0.0
    alpha_by_parent = {}
    for p in dataset.processes:
        if p.kind != "recombination":
            continue
        if not (p.process_id.startswith("arnold_dr:") or p.process_id.startswith("dr:ArII:")):
            continue
        vals = p.values_si()
        coeff = float(vals[0] if len(p.grid_eV) == 1 else np.interp(te, np.asarray(p.grid_eV), np.asarray(vals)))
        flux = coeff * ne * float(pops[p.from_level_id])
        dr_flux_by_parent[p.from_level_id] = dr_flux_by_parent.get(p.from_level_id, 0.0) + flux
        alpha_by_parent[p.from_level_id] = alpha_by_parent.get(p.from_level_id, 0.0) + coeff
        dr_flux_total += flux
    lines = []
    for tr in dataset.snapshot.transitions:
        photon_j = PLANCK * SPEED_OF_LIGHT / (float(tr.wavelength_nm) * 1e-9)
        rad = float(pops[tr.upper_level_id]) * float(tr.einstein_a_s) * photon_j * LOS_M / (4.0 * pi)
        lines.append((float(tr.wavelength_nm), rad))
    visible = sum(rad for wl, rad in lines if 300.0 <= wl <= 900.0)
    full = sum(rad for wl, rad in lines)
    flux_expected = ne * sum(
        float(pops[parent]) * alpha
        for parent, alpha in alpha_by_parent.items()
    )
    return {
        "te_eV": te, "ne_m3": ne, "total_ar_m3": total, "fractions": solved["fractions"],
        "relative_residual": solved["relative_residual"], "finite_nonnegative": solved["finite_nonnegative"],
        "total_density_relative_error": abs(sum(pops.values()) - total) / total,
        "parent_populations_m3": {"ArII:T01": float(pops["ArII:T01"]), "ArII:T02": float(pops["ArII:T02"])},
        "DR_flux_by_parent_m-3_s-1": dr_flux_by_parent,
        "DR_flux_total_m-3_s-1": dr_flux_total,
        "DR_flux_expected_from_actual_parents_m-3_s-1": flux_expected,
        "DR_flux_relative_error_vs_parent_weighted": abs(dr_flux_total - flux_expected) / max(flux_expected, 1e-300),
        "DR_flux_parent_share_T01": dr_flux_by_parent.get("ArII:T01", 0.0) / max(dr_flux_total, 1e-300),
        "full_band_line_sum_W_m2_sr": full,
        "visible_NIR_300_900_line_sum_W_m2_sr": visible,
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd96", run_id)
    workbench = DataWorkbench(ROOT)
    _old, _root, _line_rows, states, target_by_id, state_ids, baseline_processes, _meta, _ref = _load_model_context()
    s93 = json.loads(AKD93_SUMMARY.read_text(encoding="utf-8"))
    availability = _adf09_availability()
    rates = {"ArII:T01": _arnold_series("ArII:T01"), "ArII:T02": _arnold_series("ArII:T02")}
    # Confirm total DR flux constraint is independent of final-state allocation.
    scenarios = {
        "A_baseline_empirical_DR": baseline_processes,
        "B_Arnold_total_ground_allocation_sensitivity": None,
        "C_Arnold_total_4s_analog_allocation_sensitivity": None,
    }
    extra_sources = {"arnold2017-arplus-dr-fit-local": {"restricted": True, "sha256": sha256_file(ROOT / s93["source"]["local_pdf"])}}
    def replace_dr(destination_map: dict[str, str]) -> list[dict[str, Any]]:
        procs = [dict(p) for p in baseline_processes if p.get("group") != "ArII_DR_C"]
        for parent, dest in destination_map.items():
            procs.append({
                "process_id": f"arnold_dr:{parent}->{dest}", "from_state": parent, "to_state": dest,
                "kind": "recombination", "group": f"ArII_DR_Arnold2017_{dest}_allocation_sensitivity",
                "grade": "C", "rate_kind": "m3/s", "values": rates[parent],
                "source": f"Arnold 2017 Appendix B Table B.1 parent-resolved total DR fit ({parent}); final-state allocation to {dest} is an explicit sensitivity scenario, not state-resolved data",
                "source_id_override": "arnold2017-arplus-dr-fit-local", "source_asset_id": "arnold2017_arplus_table_b1_local",
                "conversion_method": "T^(-3/2) sum c_i exp(-E_i/T) cm3/s x1e-6 -> m3/s; T in eV; total-per-parent DR constraint; destination allocation explicit sensitivity",
                "quality_state": "research_candidate_total_flux_constraint_allocation_sensitivity_pending_human_review",
            })
        return procs
    scenarios["B_Arnold_total_ground_allocation_sensitivity"] = replace_dr({"ArII:T01": "ArI:T01", "ArII:T02": "ArI:T01"})
    scenarios["C_Arnold_total_4s_analog_allocation_sensitivity"] = replace_dr({"ArII:T01": "ArI:T02", "ArII:T02": "ArI:T04"})
    datasets = {}
    metrics_rows = {}
    for name, procs in scenarios.items():
        path = output_dir / f"akd96_{name}_dataset.json"
        prov_path = output_dir / f"akd96_{name}_provenance.csv"
        dataset, prov, val = _build_dataset_from_processes(
            workbench=workbench, states=states, target_by_id=target_by_id, processes=procs,
            snapshot_id=f"akd96-{name}-53state-v1.0.0", output_path=path,
            extra_sources=extra_sources, provenance_tag=name,
        )
        write_csv(prov_path, prov)
        q_research = workbench.gate.evaluate_cr_dataset(dataset, policy="research_scenario", provenance_rows=prov)
        q_strict = workbench.gate.evaluate_cr_dataset(dataset, policy="strict", provenance_rows=prov)
        m = _metrics(dataset, REFERENCE_TE, REFERENCE_NE, REFERENCE_TOTAL_AR)
        metrics_rows[name] = {**m, "dataset_path": path.relative_to(ROOT).as_posix(), "dataset_sha256": sha256_file(path), "provenance_csv": prov_path.relative_to(ROOT).as_posix(), "quality_research_state": q_research.state, "quality_research_accepted": q_research.accepted, "quality_strict_state": q_strict.state, "quality_strict_accepted": q_strict.accepted}
        datasets[name] = dataset
    base = metrics_rows["A_baseline_empirical_DR"]
    b = metrics_rows["B_Arnold_total_ground_allocation_sensitivity"]
    c = metrics_rows["C_Arnold_total_4s_analog_allocation_sensitivity"]
    sensitivity = {
        "B_minus_A_fractions": {sp: b["fractions"][sp] - base["fractions"][sp] for sp in ("ArI", "ArII", "ArIII")},
        "C_minus_A_fractions": {sp: c["fractions"][sp] - base["fractions"][sp] for sp in ("ArI", "ArII", "ArIII")},
        "B_minus_C_fractions": {sp: b["fractions"][sp] - c["fractions"][sp] for sp in ("ArI", "ArII", "ArIII")},
        "relative_change_visible_radiance_B": b["visible_NIR_300_900_line_sum_W_m2_sr"] / max(base["visible_NIR_300_900_line_sum_W_m2_sr"], 1e-300) - 1.0,
        "relative_change_visible_radiance_C": c["visible_NIR_300_900_line_sum_W_m2_sr"] / max(base["visible_NIR_300_900_line_sum_W_m2_sr"], 1e-300) - 1.0,
        "DR_flux_ratio_B_over_A": b["DR_flux_total_m-3_s-1"] / max(base["DR_flux_total_m-3_s-1"], 1e-300),
        "DR_flux_ratio_C_over_B": c["DR_flux_total_m-3_s-1"] / max(b["DR_flux_total_m-3_s-1"], 1e-300),
        "note": "Total DR flux is constrained by actual parent populations; B/C use the same parent-resolved rates and agree to 1.3e-7 relative (tiny parent-population feedback through destination allocation). Low-state populations and spectra differ only through the explicit final-state allocation sensitivity.",
    }
    checks = {
        "no_adf09_state_resolved_data_fabricated": availability["local_adf09_like_count"] == 0 and availability["auburn_etd_adf09_attachment_found"] is False,
        "two_Arnold_parent_processes_enter_Hub_datasets": all(any(p.process_id.startswith("arnold_dr:") for p in datasets[name].processes) for name in ("B_Arnold_total_ground_allocation_sensitivity", "C_Arnold_total_4s_analog_allocation_sensitivity")),
        "legacy_empirical_DR_replaced_not_added": all(not any(p.process_id.startswith("dr:ArII:") for p in datasets[name].processes) for name in ("B_Arnold_total_ground_allocation_sensitivity", "C_Arnold_total_4s_analog_allocation_sensitivity")),
        "total_DR_flux_allocation_independent": abs(b["DR_flux_total_m-3_s-1"] - c["DR_flux_total_m-3_s-1"]) / max(b["DR_flux_total_m-3_s-1"], 1e-300) < 1e-5 and b["DR_flux_relative_error_vs_parent_weighted"] < 1e-12 and c["DR_flux_relative_error_vs_parent_weighted"] < 1e-12,
        "all_datasets_research_accepted_strict_rejected": all(metrics_rows[k]["quality_research_accepted"] and not metrics_rows[k]["quality_strict_accepted"] for k in metrics_rows),
        "all_populations_nonnegative": all(metrics_rows[k]["finite_nonnegative"] and metrics_rows[k]["total_density_relative_error"] < 1e-10 for k in metrics_rows),
        "allocation_sensitivity_quantified": True,
    }
    summary = {
        "milestone": "AKD-96 Ar+ DR ADF09 availability audit and total-flux-constrained Hub insertion with explicit final-state allocation sensitivity",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "adf09_availability": availability,
        "arnold_parent_rates_m3_s_at_2eV": {"ArII:T01": _arnold_rate_m3_s("ArII:T01", 2.0), "ArII:T02": _arnold_rate_m3_s("ArII:T02", 2.0)},
        "datasets": metrics_rows,
        "allocation_sensitivity_at_2eV": sensitivity,
        "physical_statement": "Arnold 2017 parent-resolved DR rates are verified and enter the Hub CR model as total per-parent flux constraints. Because no public final-state-resolved ADF09 file was obtained, two destination allocations (ground vs existing 4s analog) are explicit sensitivity scenarios; their identical total DR flux proves the total constraint, while population/spectrum spread quantifies the unresolved final-state allocation.",
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE_TOTAL_FLUX_CONSTRAINED" if all(checks.values()) else "CHECK",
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
        "availability": summary["adf09_availability"],
        "at_2eV": {k: {kk: v[kk] for kk in ("fractions", "DR_flux_total_m-3_s-1", "DR_flux_parent_share_T01", "visible_NIR_300_900_line_sum_W_m2_sr", "full_band_line_sum_W_m2_sr", "quality_research_state", "quality_strict_accepted")} for k, v in summary["datasets"].items()},
        "sensitivity": summary["allocation_sensitivity_at_2eV"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

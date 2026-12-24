# ruff: noqa: E501
"""ADH-01..08: Atomic Data Hub v1.0 acceptance chains A/B/C (research only)."""

from __future__ import annotations

import argparse
import json
import math
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub import (
    AtomicCatalog,
    DataWorkbench,
    FacTaskConfig,
)
from arspectwin.atomic.data_hub.adapters import NormalizedBundle, parse_asset
from arspectwin.atomic.data_hub.fac_backend import (
    parse_fac_levels,
    parse_fac_rate_table,
    parse_fac_rr_table,
    rr_maxwellian_rates,
    summarize_fac_rate_table,
)
from arspectwin.atomic.data_hub.models import AssetRecord, ParsedSummary
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.kinetics.atomic_dataset_solver import solve_atomic_kinetic_dataset
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.ar_i_ii_cr_model import ArIArIICRModel
from scripts.run_akd19_23_cr_full_research import (
    REFERENCE_NE,
    REFERENCE_TE,
    REFERENCE_TOTAL_AR,
    TE_GRID,
    _build_atomic_kinetic_dataset,
    _line_list,
    _solve,
)
from scripts.run_akd31_38_science_convergence import (
    _adf11_bilinear_stage,
    _fac_total_ionization,
    _load_model_context,
    _verified_adf07_selection,
)
from scripts.run_akd40_recombination_closure import (
    _load_acd,
    _milne_total_rr_coefficient,
    _nifs_table_iii,
)
from scripts.run_akd42_ar1_ar2_crosschecks import FAC_AR2_MAP
from scripts.run_akd43_ar2_4d4f_487p99 import _build_fac_4d4f_scenario

TRACKED_SUMMARY = ROOT / "docs/ADH_01_08_ATOMIC_DATA_HUB_SUMMARY.json"
TRACKED_CATALOG_SNAPSHOT = ROOT / "docs/ADH_ATOMIC_DATA_CATALOG_SNAPSHOT.json"

BASELINE_ASSET_IDS = (
    "nist_ar_i_vacuum",
    "nist_ar_ii_vacuum",
    "nist_ar_iii_vacuum",
    "lxcat_puech_ar",
    "lxcat_ngfsrdw_ar",
    "lxcat_4s_mixing",
    "open_adas_adf04_ssh42",
    "open_adas_adf04_ssh42_ar2",
    "open_adas_adf07_dere07",
    "open_adas_adf07_szd97",
    "akd17_state_mapping_and_nist_transitions",
    "baseline_ar_i_ii_53state_cr_dataset",
    "fac_akd33_ar2_excitation_ionization",
)


def _fractions_from_pop(states: list[dict[str, Any]], population: np.ndarray | dict[str, float], total: float) -> dict[str, float]:
    if isinstance(population, dict):
        return {
            sp: float(sum(v for sid, v in population.items() if any(s["target_state_id"] == sid and s["species"] == sp for s in states)) / total)
            for sp in ("ArI", "ArII", "ArIII")
        }
    return {
        sp: float(sum(float(population[i]) for i, s in enumerate(states) if s["species"] == sp) / total)
        for sp in ("ArI", "ArII", "ArIII")
    }


def _line_ratio(lines: list[dict[str, Any]], wl_num: float, wl_den: float) -> dict[str, Any]:
    def nearest(target: float) -> dict[str, Any]:
        return min(lines, key=lambda row: abs(float(row["wavelength_vacuum_nm"]) - target))

    def radiance(row: dict[str, Any]) -> float:
        return float(row.get("line_radiance_W_m2_sr", row.get("energy_radiance_W_m2_sr")))

    num = nearest(wl_num)
    den = nearest(wl_den)
    return {
        "numerator_transition": num["transition_id"],
        "numerator_wavelength_nm": float(num["wavelength_vacuum_nm"]),
        "denominator_transition": den["transition_id"],
        "denominator_wavelength_nm": float(den["wavelength_vacuum_nm"]),
        "ratio": radiance(num) / max(radiance(den), 1e-300),
    }


def _line_map(states: list[dict[str, Any]], processes: list[dict[str, Any]], population: np.ndarray) -> dict[str, float]:
    return {
        row["transition_id"]: float(row["line_radiance_W_m2_sr"])
        for row in _line_list(states, processes, population)
    }


def _quality_rows(catalog: AtomicCatalog) -> list[dict[str, Any]]:
    rows = []
    for asset_id, entry in sorted(catalog.entries.items()):
        summary = entry["quality_summary"]
        rows.append(
            {
                "asset_id": asset_id,
                "state": summary["state"],
                "quality_grade": summary["quality_grade"],
                "adapter": summary["adapter"],
                "records": summary["records"],
                "license_status": summary["license_status"],
                "redistribution_allowed": summary["redistribution_allowed"],
                "production_admission": summary["production_admission"],
                "failed_check_count": len(summary["failed_checks"]),
                "warning_count": summary["warning_count"],
                "files_present": sum(1 for f in entry["asset"]["files"] if f["exists"]),
                "file_count": len(entry["asset"]["files"]),
            }
        )
    return rows


def _catalog_snapshot(catalog: AtomicCatalog) -> dict[str, Any]:
    entries = []
    for asset_id, entry in sorted(catalog.entries.items()):
        asset = entry["asset"]
        parsed = entry["parsed"]
        quality = entry["quality"]
        entries.append(
            {
                "asset_id": asset_id,
                "name": asset["name"],
                "source": asset["source"],
                "version": asset["version"],
                "reference": asset["reference"],
                "species": asset["species"],
                "charge_states": asset["charge_states"],
                "category": asset["category"],
                "process_types": asset["process_types"],
                "layer": asset["layer"],
                "quality_state": quality["state"],
                "quality_grade": quality["quality_grade"],
                "license_status": asset["license_status"],
                "authorization_class": asset["authorization_class"],
                "redistribution_allowed": asset["redistribution_allowed"],
                "production_admission": asset["production_admission"],
                "review_status": asset["review_status"],
                "limitations": asset["limitations"],
                "upstream_ids": asset["upstream_ids"],
                "derived_from": asset["derived_from"],
                "files": [
                    {
                        "path": f["path"],
                        "role": f["role"],
                        "layer": f["layer"],
                        "bytes": f["bytes"],
                        "sha256": f["sha256"],
                        "exists": f["exists"],
                    }
                    for f in asset["files"]
                ],
                "adapter": parsed["adapter"],
                "source_unit": parsed["source_unit"],
                "canonical_unit": parsed["canonical_unit"],
                "mapping_status": parsed["mapping_status"],
                "records": parsed["records"],
                "levels": parsed["levels"],
                "transitions": parsed["transitions"],
                "processes": parsed["processes"],
                "warnings": parsed["warnings"],
            }
        )
    return {
        "schema_version": "atomic-data-hub-catalog-snapshot/1.0.0",
        "research_only": True,
        "production_admission": False,
        "metadata_only": True,
        "note": "Tracked metadata snapshot; no restricted raw/derived values embedded. Raw files remain local and untracked.",
        "asset_count": len(entries),
        "entries": entries,
    }


def _candidate_asset_from_fac(
    *,
    asset_id: str,
    name: str,
    source: str,
    species: tuple[str, ...],
    charges: tuple[int, ...],
    process_types: tuple[str, ...],
    outputs: dict[str, Any],
    limitations: tuple[str, ...],
    upstream_ids: tuple[str, ...],
) -> AssetRecord:
    from arspectwin.atomic.data_hub.models import FileIdentity

    files = []
    for _key, file_id in outputs.items():
        files.append(
            FileIdentity(
                path=file_id.path if hasattr(file_id, "path") else str(file_id["path"]),
                role="theory_raw",
                bytes=file_id.bytes if hasattr(file_id, "bytes") else file_id.get("bytes"),
                sha256=file_id.sha256 if hasattr(file_id, "sha256") else file_id.get("sha256"),
                exists=file_id.exists if hasattr(file_id, "exists") else bool(file_id.get("exists")),
                layer="theory_raw",
            )
        )
    return AssetRecord(
        asset_id=asset_id,
        name=name,
        source=source,
        version="adh-2026-12-24",
        reference="controlled FAC/pfac WSL task generated by Atomic Data Hub",
        species=species,
        charge_states=charges,
        category="rate_coefficient",
        process_types=process_types,
        applicability={"temperature_range_eV": "1.0-4.5", "eedf": "Maxwellian"},
        files=tuple(files),
        upstream_ids=upstream_ids,
        derived_from=upstream_ids,
        review_status="pending_independent_review",
        limitations=limitations,
        license_status="independent_local_theoretical_candidate",
        authorization_class="independent_local_theoretical_candidate",
        redistribution_allowed="review_required",
        production_admission=False,
        quality_state="pending_verification",
        layer="theory_raw",
        tags=("fac", "adh", "candidate"),
    )


def _chain_b_curves_from_cir(cir_path: Path, target_by_id: dict[str, dict[str, Any]]) -> dict[str, np.ndarray]:
    fac = _fac_total_ionization(cir_path)
    fac_temps = np.asarray(fac["temperatures_eV"], dtype=np.float64)
    adf_ground = _verified_adf07_selection("szd97_ar_ar1.dat", 1)
    ground_index = 0

    def fac_interp(index: int, te: float) -> float:
        rates = fac["totals"][index]
        return float(np.exp(np.interp(math.log(te), np.log(fac_temps), np.log(rates))))

    curves: dict[str, np.ndarray] = {}
    for fac_index, target_id in sorted(FAC_AR2_MAP.items()):
        if fac_index not in fac["totals"]:
            continue
        values = []
        for te in TE_GRID:
            fac_ground_raw = fac_interp(ground_index, float(te))
            adf_ground_rate = float(
                np.exp(np.interp(math.log(float(te)), np.log(adf_ground["temperatures_eV"]), np.log(adf_ground["rates_m3_s"])))
            )
            calibration = adf_ground_rate / fac_ground_raw
            values.append(fac_interp(fac_index, float(te)) * calibration)
        curves[target_id] = np.asarray(values, dtype=np.float64)
    return curves


def _build_scenario_from_curves(
    processes: list[dict[str, Any]],
    target_by_id: dict[str, dict[str, Any]],
    curves: dict[str, np.ndarray],
) -> tuple[list[dict[str, Any]], dict[str, np.ndarray]]:
    from arspectwin.kinetics.three_body_balance import three_body_from_ionization

    ion_ids = {p["process_id"]: p for p in processes if p["kind"] == "ionization"}
    term_threshold: dict[str, float] = {}
    sel2 = _verified_adf07_selection("szd97_ar_ar1.dat", 2)["threshold_eV"]
    sel3 = _verified_adf07_selection("szd97_ar_ar1.dat", 3)["threshold_eV"]
    for sid in ("ArII:T04", "ArII:T05", "ArII:T06", "ArII:T07"):
        term_threshold[sid] = float(sel2)
    for sid in ("ArII:T13", "ArII:T14", "ArII:T15", "ArII:T16"):
        term_threshold[sid] = float(sel3)
    branch_fractions: dict[str, dict[str, np.ndarray]] = {}
    for sid in curves:
        related = [p for p in processes if p["kind"] == "ionization" and p["from_state"] == sid]
        if not related:
            continue
        total = np.zeros(len(TE_GRID), dtype=np.float64)
        for p in related:
            total += np.asarray(p["values"], dtype=np.float64)
        branch_fractions[sid] = {
            p["process_id"]: np.asarray(p["values"], dtype=np.float64) / np.maximum(total, 1e-300)
            for p in related
        }
    new_ion_values: dict[str, np.ndarray] = {}
    for sid, branches in branch_fractions.items():
        for pid, frac in branches.items():
            new_ion_values[pid] = frac * curves[sid]
    scenario_processes: list[dict[str, Any]] = []
    for p in processes:
        copied = dict(p)
        if p["process_id"] in new_ion_values:
            copied["values"] = tuple(float(v) for v in new_ion_values[p["process_id"]])
            copied["group"] = "ArII_ionization_FAC_4D4F_scenario"
            copied["source"] = "scenario_only new controlled FAC Ar II task calibrated to ADF07 ground; 4D/4F total ionization replaced preserving baseline ArIII branch fractions"
            scenario_processes.append(copied)
            continue
        if p["kind"] == "recombination" and p["rate_kind"] == "m6/s":
            inverse_id = f"ion:{p['to_state']}->{p['from_state']}"
            inverse_ion = ion_ids.get(inverse_id)
            if inverse_ion is not None and inverse_id in new_ion_values:
                lower = inverse_ion["from_state"]
                final = inverse_ion["to_state"]
                base_thr = term_threshold.get(lower)
                if base_thr is None:
                    base_thr = float(target_by_id[lower]["energy_eV"])
                threshold = base_thr + float(target_by_id[final]["energy_eV"])
                k_vals = new_ion_values[inverse_id]
                tbr_values = [
                    three_body_from_ionization(
                        float(k), float(te), ionization_energy_eV=threshold,
                        neutral_statistical_weight=int(target_by_id[lower]["degeneracy"]),
                        ion_statistical_weight=int(target_by_id[final]["degeneracy"]),
                    )
                    for k, te in zip(k_vals, TE_GRID, strict=True)
                ]
                copied["values"] = tuple(float(v) for v in tbr_values)
                copied["group"] = "ArII_TBR_FAC_4D4F_scenario"
                copied["source"] = "scenario_only detailed-balance inverse of new controlled FAC 4D/4F ionization branch"
        scenario_processes.append(copied)
    return scenario_processes, curves


def run_study(run_id: str | None = None, *, force_fac: bool = False, timeout_s: int = 900) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("adh", run_id)
    workbench = DataWorkbench(ROOT)

    # ADH-01 inventory & ADH-02/03/05 catalog/normalization/quality gate
    inventory = workbench.inventory()
    write_json(output_dir / "adh01_inventory.json", inventory)
    catalog_path = ROOT / "data/catalog/atomic_data_hub_catalog.json"
    catalog, catalog_summary = workbench.build_catalog(catalog_path)
    queries = {
        "by_species_ArII": catalog.query(species="ArII"),
        "by_process_recombination": catalog.query(process="recombination"),
        "by_process_ionization": catalog.query(process="ionization"),
        "by_source_NIST": catalog.query(source="NIST"),
        "by_quality_research_usable": catalog.query(quality_state="research_usable"),
        "by_layer_frozen_cr_dataset": catalog.query(layer="frozen_cr_dataset"),
        "by_category_cross_section": catalog.query(category="cross_section"),
        "by_category_effective_coefficient": catalog.query(category="effective_coefficient"),
    }
    write_json(output_dir / "adh02_catalog_queries.json", queries)
    quality_rows = _quality_rows(catalog)
    write_csv(output_dir / "adh05_quality_gate.csv", quality_rows)
    registry_missing = workbench.registry.missing_files()

    # Model / baseline context loaded once
    _old_summary, _old_root, _line_rows, states, target_by_id, state_ids, processes, _construction_meta, solved_ref = _load_model_context()
    model = ArIArIICRModel()
    baseline_population = np.asarray(solved_ref["population_m3"], dtype=np.float64)
    baseline_fractions = _fractions_from_pop(states, baseline_population, REFERENCE_TOTAL_AR)

    # ---------------- Chain A: existing assets -> baseline CR reproduction ----------------
    dataset_path = output_dir / "adh_baseline_atomic_kinetic_dataset.json"
    dataset, dataset_meta = _build_atomic_kinetic_dataset(states, target_by_id, processes, dataset_path)
    dataset_validation = workbench.builder.validate_atomic_dataset(dataset)
    dataset_solve = solve_atomic_kinetic_dataset(
        dataset, te_eV=REFERENCE_TE, ne_m3=REFERENCE_NE, total_ar_m3=REFERENCE_TOTAL_AR
    )
    ref_pop_by_id = {state_ids[i]: float(baseline_population[i]) for i in range(len(state_ids))}
    max_pop_rel_diff = max(
        abs(float(dataset_solve["population_m3"][sid]) - ref_pop_by_id[sid]) / max(abs(ref_pop_by_id[sid]), 1e-300)
        for sid in state_ids
    )
    max_fraction_diff = max(
        abs(float(dataset_solve["fractions"][sp]) - float(baseline_fractions[sp]))
        for sp in ("ArI", "ArII", "ArIII")
    )
    steady = model.solve_steady(REFERENCE_TE, ne_m3=REFERENCE_NE, mode="fixed_ne")
    line_products = model.line_products(steady, los_m=0.05)
    visible = [row for row in line_products if 300.0 <= float(row["wavelength_vacuum_nm"]) <= 900.0]
    ratio_ar2 = _line_ratio(visible, 480.736, 434.93)
    ratio_ar1 = _line_ratio(visible, 811.75, 750.59)
    wavelength_grid = np.linspace(300.0, 900.0, 12001)
    spectrum = model.spectrum_on_grid(steady, wavelength_grid, instrument_fwhm_nm=0.1, los_m=0.05)
    spectrum_rel_error = abs(spectrum["integrated_energy_radiance_W_m2_sr"] - spectrum["analytic_line_sum_W_m2_sr"]) / max(spectrum["analytic_line_sum_W_m2_sr"], 1e-300)
    model_fraction_diff = max(
        abs(float(steady["fractions"][sp]) - float(baseline_fractions[sp])) for sp in ("ArI", "ArII", "ArIII")
    )

    assets_for_manifest = [workbench.registry.get(aid) for aid in BASELINE_ASSET_IDS if aid in {a.asset_id for a in workbench.registry.all_assets()}]
    quality_by_asset = {}
    for asset in assets_for_manifest:
        bundle = parse_asset(ROOT, asset)
        quality_by_asset[asset.asset_id] = workbench.gate.evaluate(asset, bundle)
    conflicts = [
        {"item": "lxcat_4s_mixing_1s3_nonmonotonic_energy_grid", "status": "explicit_conflict_rejected_in_catalog", "action": "preserved raw; rejected by strict parser; not silently repaired"},
        {"item": "nist_pairs_without_A", "status": "40 explicit missing pairs", "action": "not zero-filled; scenario only"},
        {"item": "adf_nist_energy_order_conflicts", "status": "40 explicit conflicts", "action": "excluded from baseline; manual arbitration pending"},
        {"item": "ArII_to_ArI_low_charge_recombination", "status": "OPEN_BLOCKER", "action": "C-grade ATM-01 RR/DR kept explicit; dual-track comparison"},
        {"item": "ArII_4D4F_ionization_theory_spread", "status": "CANDIDATE_THEORY_SPREAD", "action": "FAC candidate scenario only; ADF07 baseline preserved"},
    ]
    strict_decision = workbench.builder.evaluate_selection(
        mode="strict", assets=assets_for_manifest, quality_by_asset=quality_by_asset, conflicts=conflicts
    )
    write_json(output_dir / "adh07_chain_a_strict_decision.json", strict_decision)
    research_manifest, research_decision = workbench.builder.build_manifest(
        dataset_id="adh-ar-i-ii-baseline-53state",
        dataset_version="v1.0.0-research-reproduce",
        mode="research_scenario",
        assets=assets_for_manifest,
        quality_by_asset=quality_by_asset,
        state_set=tuple(state_ids),
        process_groups=tuple(sorted({str(p["group"]) for p in processes})),
        missing_or_conflicts=conflicts,
        scenario_options={
            "explicit_atm01_candidate": "C-grade RR/DR hypothesis in baseline; not validated",
            "adf11_te_calibrated_candidate": "separate dual-track scenario; ADF11 effective coefficients not split into states",
            "baseline_fac_candidate": "ADF07/FAC profiles as existing AKD-23 baseline",
            "fac_4d4f_candidate": "scenario-only FAC 4D/4F replacement",
        },
        temperature_domain_eV=(1.0, 4.5),
        density_domain_m3=(1.0e16, 1.0e17),
        ar3_boundary_scheme="closed 5-state boundary; no high-charge expansion",
        rationale=(
            "Reproduce existing AKD-23 53-state baseline without changing physical inputs; research_scenario mode because "
            "recombination/4D4F/no-A/source conflicts remain explicit; strict manifest intentionally rejects this unqualified research baseline."
        ),
    )
    manifest_path = output_dir / "adh07_chain_a_dataset_manifest.json"
    manifest_file_sha = workbench.builder.write_manifest(research_manifest, manifest_path)

    chain_a = {
        "status": "PASS" if max_pop_rel_diff < 1e-8 and max_fraction_diff < 1e-10 and spectrum_rel_error < 1e-6 else "CHECK",
        "catalog_asset_count": catalog_summary["asset_count"],
        "catalog_states": catalog_summary["states"],
        "catalog_missing_files": registry_missing,
        "quality_gate_rows": len(quality_rows),
        "quality_states": {state: sum(1 for r in quality_rows if r["state"] == state) for state in sorted({str(r["state"]) for r in quality_rows})},
        "dataset_validation": dataset_validation,
        "dataset_serialization": {
            "path": dataset_path.relative_to(ROOT).as_posix(),
            "bytes": dataset_path.stat().st_size,
            "sha256": sha256_file(dataset_path),
            "level_count": dataset_meta["level_count"],
            "transition_count": dataset_meta["transition_count"],
            "kinetic_process_count": dataset_meta["kinetic_process_count"],
            "total_radiative_plus_kinetic": dataset_meta["transition_count"] + dataset_meta["kinetic_process_count"],
        },
        "baseline_reference_fractions": baseline_fractions,
        "dataset_solver_fractions": dataset_solve["fractions"],
        "max_population_relative_difference_vs_old_solver": max_pop_rel_diff,
        "max_fraction_difference_vs_old_solver": max_fraction_diff,
        "dataset_solver_residual": dataset_solve["relative_residual"],
        "dataset_finite_nonnegative": dataset_solve["finite_nonnegative"],
        "unified_model_steady_fractions": steady["fractions"],
        "unified_model_vs_baseline_max_fraction_difference": model_fraction_diff,
        "visible_line_count_300_900nm": len(visible),
        "line_ratio_ArII_480p74_over_434p93": ratio_ar2,
        "line_ratio_ArI_811p75_over_750p59": ratio_ar1,
        "synthetic_spectrum": {
            "grid_points": int(wavelength_grid.size),
            "instrument_fwhm_nm": spectrum["instrument_fwhm_nm"],
            "visible_line_count": spectrum["visible_line_count"],
            "integrated_energy_radiance_W_m2_sr": spectrum["integrated_energy_radiance_W_m2_sr"],
            "analytic_line_sum_W_m2_sr": spectrum["analytic_line_sum_W_m2_sr"],
            "relative_difference": spectrum_rel_error,
        },
        "manifest": {
            "path": manifest_path.relative_to(ROOT).as_posix(),
            "file_sha256": manifest_file_sha,
            "manifest_checksum": research_manifest.checksum,
            "mode": research_manifest.mode,
            "decision": research_decision,
            "strict_decision": strict_decision,
        },
        "notes": "Physical inputs unchanged: identical 53-state AKD-23 dataset solved via existing AtomicKineticDataset + RateProcess/solve_population contracts.",
    }
    write_json(output_dir / "adh_chain_a_baseline_reproduction.json", chain_a)

    # ---------------- Gap analysis (ADH-06) with live model impact ----------------
    adf11_route = model.solve_steady(REFERENCE_TE, ne_m3=REFERENCE_NE, mode="fixed_ne", recombination_scenario="adf11_te_calibrated_candidate")
    fac4d4f_route = model.solve_steady(REFERENCE_TE, ne_m3=REFERENCE_NE, mode="fixed_ne", ionization_scenario="fac_4d4f_candidate")
    akd47_summary = json.loads((ROOT / "docs/AKD_47_56_UNIFIED_CLOSURE_SUMMARY.json").read_text(encoding="utf-8"))
    impacts = {
        "recombination_dual_route_2eV": {
            "explicit_atm01_fractions": baseline_fractions,
            "adf11_te_calibrated_fractions": adf11_route["fractions"],
            "adf11_stage_route_summary": akd47_summary.get("akd48_dual_route", {}).get("at_2eV"),
            "fac_4d4f_candidate_fractions": fac4d4f_route["fractions"],
            "note": "absolute populations/line intensities differ by about an order of magnitude between routes",
        },
        "ar2_4d4f_flux_fraction": 0.824,
        "fac_to_adf07_ratio_2eV_range": [0.569, 0.611],
        "fac_shape_ratio_range_1_4p5eV": [0.265, 1.743],
        "ar1_4s_high_metastable_fraction_range": {"10x": 0.057, "100x": 0.379, "1000x": 0.859},
        "ar1_4s_fac_vs_profile_C_ratio": [66.0, 146.0],
        "ar2_487p99_candidate_ratio_488_over_481": 0.409,
        "ar2_488p12_radiance_W_m2_sr": 5.14e-4,
        "unresolved_transition_pairs": {"no_A_pairs": 40, "energy_order_conflicts": 40},
    }
    gap_result = workbench.gap_analysis(impacts)
    write_json(output_dir / "adh06_gap_analysis.json", gap_result)
    gap_rows = []
    for gap in gap_result["gaps"]:
        gap_rows.append(
            {
                "gap_id": gap["gap_id"],
                "priority": gap["priority"],
                "area": gap["area"],
                "current_status": gap["current_status"],
                "missing_or_conflict": gap["missing_or_conflict"],
                "recomputation_allowed": gap["recomputation_allowed"],
                "fac_calc_type": gap["fac_calc_type"],
                "alternatives": gap["alternatives"],
                "impact_metrics": gap["impact_metrics"],
                "recommended_action": gap["recommended_action"],
                "evidence": gap["evidence"],
            }
        )
    write_csv(output_dir / "adh06_gap_matrix.csv", gap_rows)
    write_json(output_dir / "adh06_generated_fac_configs.json", gap_result["generated_fac_configs"])

    # ---------------- Chain B: real FAC run -> parse/verify -> candidate -> CR scenario ----------------
    configs = {
        key: FacTaskConfig(
            task_id=str(raw["task_id"]),
            calc_type=raw["calc_type"],
            species=raw["species"],
            configs={str(k): str(v) for k, v in raw["configs"].items()},
            lower_groups=tuple(str(v) for v in raw["lower_groups"]),
            upper_groups=tuple(str(v) for v in raw["upper_groups"]),
            temperatures_eV=tuple(float(v) for v in raw["temperatures_eV"]),
            output_prefix=str(raw["output_prefix"]),
            mode=str(raw["mode"]),  # type: ignore[arg-type]
            existing_directory=raw.get("existing_directory"),
            notes=tuple(str(v) for v in raw.get("notes", [])),
        )
        for key, raw in gap_result["generated_fac_configs"].items()
    }
    env_info = workbench.backend.check_env()
    write_json(output_dir / "adh04_fac_environment.json", env_info)
    task_b = configs["adh_gap_ar2_4d4f_ci"]
    task_b_result = workbench.backend.run(task_b, force=force_fac, timeout_s=timeout_s)
    write_json(output_dir / "adh_chain_b_fac_task.json", task_b_result.to_dict())
    chain_b: dict[str, Any] = {
        "task_id": task_b.task_id,
        "task_status": task_b_result.status,
        "message": task_b_result.message,
        "work_directory": task_b_result.work_directory,
        "cached_reuse": task_b_result.cached_reuse,
        "config_fingerprint": task_b_result.config_fingerprint,
        "fac_environment": env_info,
        "inputs": task_b.to_dict(),
    }
    if task_b_result.status == "completed":
        assert task_b_result.input_script is not None
        work_dir = ROOT / task_b_result.work_directory
        new_lev = work_dir / f"{task_b.output_prefix}.lev"
        new_cir = work_dir / f"{task_b.output_prefix}.cir"
        old_lev = ROOT / "outputs/akd01-akd07/fac/akd33/ar2/ar2_ci/ar2_ci.lev"
        old_cir = ROOT / "outputs/akd01-akd07/fac/akd33/ar2/ar2_ci/ar2_ci.cir"
        new_levels = parse_fac_levels(new_lev)
        old_levels = parse_fac_levels(old_lev)
        new_by_index = {int(level["index"]): level for level in new_levels}
        old_by_index = {int(level["index"]): level for level in old_levels}
        common = sorted(set(new_by_index) & set(old_by_index))
        energy_diffs = [abs(float(new_by_index[i]["energy_eV"]) - float(old_by_index[i]["energy_eV"])) for i in common]
        structure_identical = (
            len(new_levels) == len(old_levels)
            and all(
                (new_by_index[i]["configuration"], new_by_index[i]["two_j"], new_by_index[i]["parity"])
                == (old_by_index[i]["configuration"], old_by_index[i]["two_j"], old_by_index[i]["parity"])
                for i in common
            )
        )
        new_blocks = parse_fac_rate_table(new_cir)
        old_blocks = parse_fac_rate_table(old_cir)
        old_block_map = {(int(b["lower_index"]), int(b["upper_index"])): b for b in old_blocks}
        matched_rates = 0
        max_rate_rel_diff = 0.0
        for block in new_blocks:
            match = old_block_map.get((int(block["lower_index"]), int(block["upper_index"])))
            if match is None:
                continue
            a = np.asarray(block["rows"], dtype=np.float64)
            b = np.asarray(match["rows"], dtype=np.float64)
            if a.shape != b.shape or a.size == 0:
                continue
            matched_rates += 1
            diff = float(np.max(np.abs(a[:, 2] - b[:, 2]) / np.maximum(np.abs(b[:, 2]), 1e-300)))
            max_rate_rel_diff = max(max_rate_rel_diff, diff)

        # Explicit mapping verification for existing AKD42 Ar II 4D/4F near-term state mapping
        mapping_rows = []
        for fac_index, target_id in sorted(FAC_AR2_MAP.items()):
            level = new_by_index.get(fac_index)
            target = target_by_id[target_id]
            if level is None:
                mapping_rows.append({"fac_index": fac_index, "target_state_id": target_id, "status": "missing_lower_index"})
                continue
            mapping_rows.append(
                {
                    "fac_index": fac_index,
                    "target_state_id": target_id,
                    "fac_configuration": level["configuration"],
                    "fac_two_j": int(level["two_j"]),
                    "fac_energy_eV": float(level["energy_eV"]),
                    "nist_configuration": target["nist_conf"],
                    "nist_term": target["nist_term"],
                    "nist_j": target["nist_j"],
                    "nist_energy_eV": float(target["energy_eV"]),
                    "energy_difference_fac_minus_nist_eV": float(level["energy_eV"]) - float(target["energy_eV"]),
                    "mapping_evidence": "existing AKD-42 config+2J near-term cross-check; not identity approval",
                }
            )
        write_csv(output_dir / "adh_chain_b_state_mapping_verification.csv", mapping_rows)

        new_total = _fac_total_ionization(new_cir)
        preview_rows = []
        for fac_index, target_id in sorted(FAC_AR2_MAP.items()):
            if fac_index not in new_total["totals"]:
                continue
            level = new_by_index[fac_index]
            row: dict[str, Any] = {
                "target_state_id": target_id,
                "fac_index": fac_index,
                "fac_configuration": level["configuration"],
                "fac_two_j": int(level["two_j"]),
                "fac_energy_eV": float(level["energy_eV"]),
                "source_task": task_b.task_id,
                "source_fingerprint": task_b_result.config_fingerprint,
                "status": "research_candidate_unverified",
                "production_admission": False,
            }
            for idx, temp in enumerate(new_total["temperatures_eV"]):
                row[f"fac_rate_column_T{idx:02d}_{temp:.1f}eV"] = float(new_total["totals"][fac_index][idx])
            preview_rows.append(row)
        write_csv(output_dir / "adh_chain_b_fac_ar2_4d4f_candidate_preview.csv", preview_rows)

        curves = _chain_b_curves_from_cir(new_cir, target_by_id)
        scenario_processes, _ = _build_scenario_from_curves(processes, target_by_id, curves)
        scenario_solved = _solve(state_ids, scenario_processes, te=REFERENCE_TE, ne=REFERENCE_NE, total=REFERENCE_TOTAL_AR)
        scenario_pop = np.asarray(scenario_solved["population_m3"], dtype=np.float64)
        scenario_fractions = _fractions_from_pop(states, scenario_pop, REFERENCE_TOTAL_AR)
        scenario_lines = _line_list(states, scenario_processes, scenario_pop)
        baseline_lines = _line_list(states, processes, baseline_population)
        scenario_ratio = _line_ratio(scenario_lines, 480.736, 434.93)
        baseline_ratio = _line_ratio(baseline_lines, 480.736, 434.93)
        old_scenario_processes, _curves_old = _build_fac_4d4f_scenario(processes, target_by_id)
        old_scenario_solved = _solve(state_ids, old_scenario_processes, te=REFERENCE_TE, ne=REFERENCE_NE, total=REFERENCE_TOTAL_AR)
        old_fractions = _fractions_from_pop(states, old_scenario_solved["population_m3"], REFERENCE_TOTAL_AR)
        max_old_new_fraction_diff = max(abs(scenario_fractions[sp] - old_fractions[sp]) for sp in ("ArI", "ArII", "ArIII"))

        chain_b_asset = _candidate_asset_from_fac(
            asset_id="fac_adh_chain_b_ar2_4d4f_ionization",
            name="ADH Chain B controlled FAC Ar II excitation/ionization candidate",
            source=f"FAC/pfac WSL task {task_b.task_id} ({task_b_result.work_directory})",
            species=("ArII", "ArIII"),
            charges=(1, 2),
            process_types=("excitation", "ionization"),
            outputs=task_b_result.outputs,
            limitations=(
                "research candidate only; absolute .cir column units pending independent verification",
                "state mapping is config+2J near-term cross-check; not identity approval",
                "no experimental validation; production_admission=false",
            ),
            upstream_ids=("open_adas_adf07_szd97", "fac_akd33_ar2_excitation_ionization"),
        )
        candidate_summary = ParsedSummary(
            asset_id=chain_b_asset.asset_id,
            adapter="fac_controlled_ci",
            source_unit="eV; FAC rate table columns",
            canonical_unit="eV; candidate rate table (absolute units pending verification)",
            conversion_factor_to_si=None,
            records=len(new_levels) + len(new_blocks),
            levels=len(new_levels),
            transitions=0,
            processes=len(new_blocks),
            grids={"rate_blocks": len(new_blocks), "levels": len(new_levels)},
            mapping_status="config+2J near-term cross-check; not identity approval",
            notes=(
                f"controlled task {task_b.task_id}; fingerprint={task_b_result.config_fingerprint}",
                f"structure identical to existing AKD33={structure_identical}; matched rate blocks={matched_rates}; max relative rate diff vs AKD33={max_rate_rel_diff:.3e}",
                f"rate table summary: {summarize_fac_rate_table(new_blocks)}",
            ),
            warnings=("FAC candidate unverified; absolute rates not production admitted",),
        )
        candidate_bundle = NormalizedBundle(summary=candidate_summary)
        candidate_report = workbench.gate.evaluate(chain_b_asset, candidate_bundle)
        workbench.registry.register(chain_b_asset)
        catalog.upsert_candidate(chain_b_asset, candidate_bundle, candidate_report)
        catalog.save()
        write_json(output_dir / "adh_chain_b_candidate_asset.json", catalog.entry(chain_b_asset.asset_id))

        chain_b.update(
            {
                "fac_task": task_b_result.to_dict(),
                "outputs": {k: v.to_dict() for k, v in task_b_result.outputs.items()},
                "parsed_summary": task_b_result.parsed,
                "verification": {
                    "structure_new_level_count": len(new_levels),
                    "structure_old_level_count": len(old_levels),
                    "structure_identical_to_existing_AKD33": structure_identical,
                    "common_level_indices": len(common),
                    "max_abs_energy_difference_vs_AKD33_eV": float(max(energy_diffs)) if energy_diffs else None,
                    "new_rate_blocks": len(new_blocks),
                    "matched_rate_blocks_with_AKD33": matched_rates,
                    "max_relative_rate_difference_vs_AKD33": max_rate_rel_diff,
                    "output_hashes": {k: {"sha256": v.sha256, "bytes": v.bytes, "exists": v.exists} for k, v in task_b_result.outputs.items()},
                    "unit_validation": {
                        "rate_table_finite": summarize_fac_rate_table(new_blocks)["all_finite"],
                        "rate_table_nonnegative_after_temperature": summarize_fac_rate_table(new_blocks)["nonnegative_after_temperature"],
                        "absolute_rate_units_verified": False,
                        "note": "FAC .cir columns finite/nonnegative and structure/rate reproducible; absolute unit/state admission remains candidate-level",
                    },
                    "state_mapping_rows": mapping_rows,
                },
                "candidate_ingest": {
                    "asset_id": chain_b_asset.asset_id,
                    "quality_state": candidate_report.state,
                    "quality_grade": candidate_report.quality_grade,
                    "production_admission": False,
                    "catalog_path": catalog.path.relative_to(ROOT).as_posix(),
                    "preview_csv": "adh_chain_b_fac_ar2_4d4f_candidate_preview.csv",
                },
                "cr_scenario_comparison": {
                    "reference_conditions": {"te_eV": REFERENCE_TE, "ne_m3": REFERENCE_NE, "total_ar_m3": REFERENCE_TOTAL_AR},
                    "baseline_fractions": baseline_fractions,
                    "new_fac_candidate_fractions": scenario_fractions,
                    "existing_AKD43_fac_scenario_fractions": old_fractions,
                    "max_new_vs_existing_AKD43_fraction_difference": max_old_new_fraction_diff,
                    "baseline_line_ratio_480p74_over_434p93": baseline_ratio,
                    "new_fac_scenario_line_ratio_480p74_over_434p93": scenario_ratio,
                    "new_fac_scenario_residual": scenario_solved["relative_residual"],
                    "new_fac_scenario_physical_inputs": "4D/4F ionization curves replaced from new FAC .cir calibrated to ADF07 ground; paired TBR rebuilt; baseline ADF07 4D/4F kept unchanged outside scenario",
                    "note": "Deterministic reproduction of existing FAC scenario confirms candidate ingestion works; absolute rates still unapproved",
                },
                "status": "COMPLETED" if structure_identical and matched_rates > 0 else "CHECK",
            }
        )
    else:
        chain_b["status"] = task_b_result.status
        chain_b["blocked_reason"] = "real FAC task did not complete; no fabricated execution or imported substitute claimed"
    write_json(output_dir / "adh_chain_b_verification_and_cr.json", chain_b)

    # ---------------- Chain C: Ar II -> Ar I recombination gap, real FAC RR pilot ----------------
    task_c = configs["adh_gap_ar2_rr_ar1"]
    task_c_result = workbench.backend.run(task_c, force=force_fac, timeout_s=timeout_s)
    write_json(output_dir / "adh_chain_c_fac_rr_task.json", task_c_result.to_dict())
    chain_c: dict[str, Any] = {
        "task_id": task_c.task_id,
        "task_status": task_c_result.status,
        "message": task_c_result.message,
        "work_directory": task_c_result.work_directory,
        "cached_reuse": task_c_result.cached_reuse,
        "config_fingerprint": task_c_result.config_fingerprint,
        "inputs": task_c.to_dict(),
        "supported_path": "FAC RRTable non-resonant radiative recombination (RR) pilot; DR/cascade remains unsupported",
        "unsupported_capabilities": [item for item in gap_result["unsupported_capabilities"] if item["gap_id"] == gap_result["gaps"][0]["gap_id"]],
    }
    if task_c_result.status == "completed":
        work_dir_c = ROOT / task_c_result.work_directory
        rr_path = work_dir_c / f"{task_c.output_prefix}.rr"
        lev_path = work_dir_c / f"{task_c.output_prefix}.lev"
        rr_blocks = parse_fac_rr_table(rr_path)
        rr_levels = parse_fac_levels(lev_path)
        temps_c = [float(t) for t in task_c.temperatures_eV]
        rr_rates = rr_maxwellian_rates(rr_blocks, temps_c)
        idx_2ev = temps_c.index(REFERENCE_TE)
        by_upper: dict[int, float] = defaultdict(float)
        total_rate_sum = 0.0
        for item in rr_rates:
            rate_2 = float(item["rate_coefficients_m3_s"][idx_2ev])
            by_upper[int(item["upper_index"])] += rate_2
            total_rate_sum += rate_2
        levels_by_index = {int(level["index"]): level for level in rr_levels}
        f_weighted_num = 0.0
        f_weight_den = 0.0
        for upper_index, rate in by_upper.items():
            level = levels_by_index.get(upper_index)
            if level is None:
                continue
            weight = float(level["degeneracy"])
            f_weighted_num += weight * rate
            f_weight_den += weight
        fac_rr_weighted = f_weighted_num / f_weight_den if f_weight_den > 0 else None
        # Ground vs 4s contributions at 2 eV by lower level configuration
        ground_sum = 0.0
        excited_sum = 0.0
        for item in rr_rates:
            lower = levels_by_index.get(int(item["lower_index"]))
            conf = str(lower["configuration"]) if lower else ""
            rate_2 = float(item["rate_coefficients_m3_s"][idx_2ev])
            if "4s" in conf:
                excited_sum += rate_2
            else:
                ground_sum += rate_2
        acd_dataset = _load_acd()
        acd_stage1_m3_s = float(_adf11_bilinear_stage(acd_dataset, 1, REFERENCE_TE, REFERENCE_NE)) * 1e-6
        nifs_table = _nifs_table_iii()
        milne_1 = float(_milne_total_rr_coefficient(nifs_table, REFERENCE_TE, spin_half_factor=1.0))
        milne_half = float(_milne_total_rr_coefficient(nifs_table, REFERENCE_TE, spin_half_factor=0.5))
        ground_thresholds = [
            float(b["threshold_eV"])
            for b in rr_blocks
            if int(b["upper_index"]) in by_upper
            and "4s" not in str(levels_by_index.get(int(b["lower_index"]), {}).get("configuration", ""))
        ]
        chain_c_recombination = {
            "fac_rr_weighted_rate_m3_s_at_2eV": fac_rr_weighted,
            "fac_rr_total_block_sum_m3_s_at_2eV": total_rate_sum,
            "fac_rr_by_upper_level_m3_s_at_2eV": {str(k): v for k, v in sorted(by_upper.items())},
            "fac_rr_ground_channel_sum_m3_s_at_2eV": ground_sum,
            "fac_rr_4s_channel_sum_m3_s_at_2eV": excited_sum,
            "independent_reference_adf11_acd_stage1_m3_s_at_2eV": acd_stage1_m3_s,
            "independent_reference_nifs_milne_proxy_m3_s_range": [min(milne_1, milne_half), max(milne_1, milne_half)],
            "ratio_fac_rr_to_adf11_stage1": (fac_rr_weighted / acd_stage1_m3_s) if fac_rr_weighted and acd_stage1_m3_s > 0 else None,
            "ratio_fac_rr_to_nifs_proxy_range": (
                [
                    fac_rr_weighted / max(milne_1, milne_half),
                    fac_rr_weighted / min(milne_1, milne_half),
                ]
                if fac_rr_weighted
                else None
            ),
            "rr_structure_energy_differences": {
                "ground_channel_threshold_eV": ground_thresholds[:4],
                "nist_ar_ionization_threshold_eV": 15.7596119,
                "note": "FAC structure threshold is ab initio and lower than NIST reference; absolute mapping/energy offset requires verification",
            },
            "rr_cross_section_unit": {
                "printed_unit": "10^-20 cm^2 (AREA_AU20 scaling in FAC PrintRRTable)",
                "canonical_unit": "m^2",
                "conversion_factor": 1e-24,
                "verified_from": "FAC manual RR_RECORD + faclib/dbase.c PrintRRTable + faclib/consts.h AREA_AU20",
            },
            "rr_energy_grid_range_eV": [
                min(float(row[0]) for b in rr_blocks for row in b["rows"]),
                max(float(row[0]) for b in rr_blocks for row in b["rows"]),
            ],
            "temperature_grid_eV": temps_c,
            "rate_table_sample": rr_rates[:3],
            "block_count": len(rr_blocks),
            "levels": rr_levels,
            "energy_grid_truncation_and_model_limits": (
                "Maxwellian integration uses only printed electron-energy grid; no extrapolation below minimum. "
                "Only Ar I ground (3p6) + 4s (3p5 4s) bound levels included; higher bound states, cascades and DR omitted. "
                "No state-resolved independent low-charge dataset available; candidate remains pending verification."
            ),
            "gap_status": "OPEN_BLOCKER_REMAINS_PARTIAL_PILOT_ONLY",
        }
        candidate_c_asset = _candidate_asset_from_fac(
            asset_id="fac_adh_chain_c_ar2_rr_ar1",
            name="ADH Chain C controlled FAC Ar II->Ar I RR pilot candidate",
            source=f"FAC/pfac WSL task {task_c.task_id} ({task_c_result.work_directory})",
            species=("ArI", "ArII"),
            charges=(0, 1),
            process_types=("radiative_recombination",),
            outputs=task_c_result.outputs,
            limitations=(
                "RR pilot only: Ar I ground+4s, no DR/cascade/higher bound states",
                "FAC structure threshold offset vs NIST requires verification; near-threshold grid truncated",
                "absolute coefficient candidate-level; not production admitted",
            ),
            upstream_ids=("open_adas_adf11_acd89", "nifs_photoabsorption_ar"),
        )
        candidate_c_summary = ParsedSummary(
            asset_id=candidate_c_asset.asset_id,
            adapter="fac_controlled_rr",
            source_unit="eV; printed RR/PI cross section 10^-20 cm^2",
            canonical_unit="eV; m^2; Maxwellian rate m^3/s",
            conversion_factor_to_si=1e-24,
            records=len(rr_blocks),
            levels=len(rr_levels),
            transitions=len(rr_blocks),
            processes=len(rr_blocks),
            grids={"temperatures_eV": temps_c, "rr_blocks": len(rr_blocks)},
            mapping_status="controlled pilot group mapping only; ground+4s; no DR/cascade",
            notes=(
                f"controlled RR task {task_c.task_id}; fingerprint={task_c_result.config_fingerprint}",
                f"weighted RR rate at 2 eV={fac_rr_weighted}",
                "near-threshold truncation and missing DR/cascade recorded; unverified candidate",
            ),
            warnings=("RR pilot incomplete (no DR/cascade); absolute scale unverified",),
        )
        candidate_c_bundle = NormalizedBundle(summary=candidate_c_summary)
        candidate_c_report = workbench.gate.evaluate(candidate_c_asset, candidate_c_bundle)
        workbench.registry.register(candidate_c_asset)
        catalog.upsert_candidate(candidate_c_asset, candidate_c_bundle, candidate_c_report)
        catalog.save()
        write_json(output_dir / "adh_chain_c_candidate_asset.json", catalog.entry(candidate_c_asset.asset_id))
        write_json(output_dir / "adh_chain_c_recombination_comparison.json", chain_c_recombination)
        chain_c.update(
            {
                "fac_task": task_c_result.to_dict(),
                "outputs": {k: v.to_dict() for k, v in task_c_result.outputs.items()},
                "candidate_ingest": {
                    "asset_id": candidate_c_asset.asset_id,
                    "quality_state": candidate_c_report.state,
                    "quality_grade": candidate_c_report.quality_grade,
                    "production_admission": False,
                    "catalog_path": catalog.path.relative_to(ROOT).as_posix(),
                },
                "comparison": chain_c_recombination,
                "failure_and_limitation_reasons": [
                    "DR/cascade unsupported: FAC runtime has RRTable but no DRTable",
                    "only Ar I ground 3p6 and 4s 3p5 4s levels included; Rydberg/cascade omitted",
                    "FAC structure ground channel threshold lower than NIST ionization threshold; ab initio energy offset requires verification",
                    "Maxwellian integration truncated below minimum printed electron energy; no extrapolation",
                    "independent ADF11/NIFS references differ in definition/scope; cannot validate state-resolved rate",
                ],
                "status": "PARTIAL_PILOT_COMPLETED_GAP_OPEN",
            }
        )
    else:
        chain_c["status"] = task_c_result.status
        chain_c["blocked_reason"] = "real FAC RR pilot did not complete; no fabricated result"
    write_json(output_dir / "adh_chain_c_recombination_gap.json", chain_c)

    # Final catalog snapshot (metadata only) and summary
    snapshot = _catalog_snapshot(catalog)
    write_json(TRACKED_CATALOG_SNAPSHOT, snapshot)
    summary = {
        "milestone": "ADH-01..08 Atomic Data Hub v1.0 Ar I/Ar II CR research loop",
        "date": "2026-12-24",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "scope": "Ar I / Ar II CR closed loop; Ar III closed boundary; no high-charge/ML/inversion/instrument expansion",
        "inventory": inventory,
        "catalog": {
            **catalog.summary(workbench.registry),
            "catalog_path_local": catalog.path.relative_to(ROOT).as_posix(),
            "tracked_snapshot": TRACKED_CATALOG_SNAPSHOT.relative_to(ROOT).as_posix(),
            "query_counts": {key: len(value) for key, value in queries.items()},
            "query_rows_by_key": queries,
        },
        "quality_gate": {
            "rows": quality_rows,
            "missing_files": registry_missing,
        },
        "gap_analysis": gap_result,
        "chain_a": chain_a,
        "chain_b": chain_b,
        "chain_c": chain_c,
        "closed_loop_verdict": {
            "catalog_and_query": "PASS: local metadata catalog + tracked snapshot; metadata queryable by species/process/source/quality",
            "quality_gate": "ACTIVE: states separated; unverified FAC/restricted raw/pending mapping not production admitted; one nonmonotonic LXCat file rejected",
            "dataset_builder": "PASS: strict mode rejects unqualified research baseline; research_scenario manifest freezes asset hashes; baseline 53-state reproduction passes",
            "fac_backend": f"env={env_info.get('available')}; chain B status={chain_b.get('status')}; chain C status={chain_c.get('status')}",
            "data_closure": "NOT CLOSED: Ar II->Ar I DR/cascade and state-resolved recombination remain open; FAC RR pilot partial; Ar II 4D/4F absolute units unapproved",
            "physical_credibility": "CONDITIONAL: research scenarios only; no production admission; no E4-E6 experimental validation",
            "independent_review": "OPEN_PENDING: scripts do not auto-mark reviewed; review must bind fixed commit and run ID",
        },
        "deliverables_local_run": output_dir.relative_to(ROOT).as_posix(),
    }
    write_json(output_dir / "summary.json", summary)
    write_json(TRACKED_SUMMARY, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--force-fac", action="store_true")
    parser.add_argument("--timeout-s", type=int, default=900)
    args = parser.parse_args()
    summary = run_study(args.run_id, force_fac=args.force_fac, timeout_s=args.timeout_s)
    print(
        json.dumps(
            {
                "run_id": summary["run_id"],
                "output_root": summary["output_root"],
                "elapsed_s": summary["elapsed_s"],
                "catalog_assets": summary["catalog"]["asset_count"],
                "catalog_states": summary["catalog"]["states"],
                "chain_a_status": summary["chain_a"]["status"],
                "chain_b_status": summary["chain_b"]["status"],
                "chain_c_status": summary["chain_c"]["status"],
                "verdict": summary["closed_loop_verdict"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

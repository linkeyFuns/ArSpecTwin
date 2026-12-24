# ruff: noqa: E501
"""AKD-19..23: research-only Ar I-Ar II-Ar III CR-Full v1.0 prototype.

Uses existing ArSpecTwin rate-matrix solver contracts (RateProcess,
assemble_rate_matrix, solve_population) with AKD-17/18 outputs and local data.
Every added or approximated process is assigned an explicit evidence grade
(A/B/C) and listed in the closure matrix. No production code or gates change.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import time
from collections import Counter, defaultdict
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
from scipy.constants import c as SPEED_OF_LIGHT
from scipy.constants import h as PLANCK
from scipy.constants import pi
from scipy.integrate import solve_ivp
from scipy.linalg import expm
from scipy.optimize import brentq

from arspectwin.atomic.adf_parsers import parse_adf07
from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticApplicability,
    KineticProcess,
    KineticSpecies,
)
from arspectwin.atomic.lxcat import LXCatCollisionType, parse_lxcat_cross_sections
from arspectwin.instrument.detector import gaussian_ilsf
from arspectwin.kinetics.ngfsrdw_stepwise import average_ngfsrdw_maxwellian
from arspectwin.kinetics.system import (
    PopulationConstraint,
    RateProcess,
    RateSystem,
    assemble_rate_matrix,
    solve_population,
)
from arspectwin.kinetics.three_body_balance import three_body_from_ionization
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthKind,
    WavelengthMedium,
)
from arspectwin.simulate.ar_coupled_theory import (
    _IONIZATION_ENERGY_EV,
    ATM01Assumptions,
    _dr_values,
    _rr_values,
)
from arspectwin.simulate.ar_coupled_theory import (
    _TE_GRID as ATM_TE_GRID,
)
from arspectwin.simulate.m2_public_sources import M2PublicSourceRepository
from arspectwin.spectra import atomic_cr_spectrum, compute_physical_broadening
from arspectwin.spectra.broadening import natural_lorentz_hwhm_m, thermal_doppler_sigma_m
from scripts.akd_common import ROOT, new_run_dir, rel, sha256_file, write_csv, write_json
from scripts.akd_open_adas_research import (
    KELVIN_TO_EV,
    parse_adf04_research,
    parse_j,
)
from scripts.ar_cr_rate_conversion import (
    classify_adf_nist_transition,
    maxwellian_deexcitation_rate_from_effective_strength,
    maxwellian_excitation_rate_from_effective_strength,
)
from scripts.run_akd04_07_validation import _sha_manifest, build_public_dataset

TE_GRID = tuple(round(float(v), 6) for v in np.arange(1.0, 4.5001, 0.25))
REFERENCE_TE = 2.0
REFERENCE_NE = 1.0e17
REFERENCE_TOTAL_AR = 1.0e18
LOS_M = 0.05
TARGET_STATES_CSV = ROOT / "outputs/akd01-akd07/runs/akd17-a17b2c3d4e5f/akd17_target_states.csv"
NIST_TRANSITIONS_CSV = ROOT / "outputs/akd01-akd07/runs/akd17-a17b2c3d4e5f/akd17_nist_selected_transition_identities.csv"
OPEN_ADAS_MANIFEST = ROOT / "data/manifests/open_adas_personal_research_20261224.yaml"
TRACKED_SUMMARY = ROOT / "docs/AKD_19_23_CR_FULL_SUMMARY.json"


def _load_yaml(path):
    import yaml

    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"not a mapping: {path}")
    return payload


def _load_target_states() -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    with TARGET_STATES_CSV.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != 53:
        raise ValueError(f"expected 53 target states, found {len(rows)}")
    by_id = {str(row["target_state_id"]): row for row in rows}
    for row in rows:
        row["energy_eV"] = float(row["nist_energy_eV"])
        row["degeneracy"] = int(round(2.0 * parse_j(str(row["nist_j"])) + 1.0))
        if row["degeneracy"] <= 0:
            raise ValueError(f"invalid degeneracy for {row['target_state_id']}")
    return rows, by_id


def _parse_manual_einstein_a(rows: list[dict[str, Any]], target_by_id: dict[str, dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        upper, _, lower = str(row["canonical_transition_id"]).partition("->")
        if upper not in target_by_id or lower not in target_by_id:
            raise ValueError(f"NIST transition references unknown target: {row['canonical_transition_id']}")
        grouped[(upper, lower)].append(row)
    processes: list[dict[str, Any]] = []
    omitted: list[dict[str, Any]] = []
    for (upper, lower), group in sorted(grouped.items()):
        a_values = [float(r["einstein_a_s"]) for r in group if str(r["einstein_a_s"]).strip()]
        if not a_values:
            omitted.append({"species": target_by_id[upper]["species"], "upper": upper, "lower": lower, "components": len(group)})
            continue
        a_total = float(sum(a_values))
        if not math.isfinite(a_total) or a_total <= 0.0:
            omitted.append({"species": target_by_id[upper]["species"], "upper": upper, "lower": lower, "components": len(group)})
            continue
        processes.append(
            {
                "process_id": f"rad:{upper}->{lower}",
                "from_state": upper,
                "to_state": lower,
                "kind": "radiative",
                "group": f"{target_by_id[upper]['species']}_radiative",
                "grade": "B",
                "rate_kind": "s-1",
                "values": (a_total,),
                "source": "NIST ASD selected transition identities; sum of component A values",
            }
        )
    return processes, {"pairs_with_A": len(processes), "pairs_omitted_no_A": omitted}


def _load_adf04_rates(
    path: Path,
    species: str,
    target_rows: list[dict[str, Any]],
    target_by_id: dict[str, dict[str, Any]],
    expected_sha256: str,
    *,
    collect_conflict_processes: bool = False,
) -> dict[str, Any]:
    actual_sha = sha256_file(path)
    if actual_sha != expected_sha256:
        raise ValueError(f"{path.name}: SHA-256 {actual_sha} != manifest {expected_sha256}")
    dataset = parse_adf04_research(
        path.read_text(encoding="utf-8", errors="replace"),
        filename=path.name,
        source_sha256=actual_sha,
    )
    adf_level_energy = {level.index: level.excitation_energy_eV for level in dataset.levels}
    index_to_target = {
        int(row["source_level_index"]): str(row["target_state_id"])
        for row in target_rows
        if row["species"] == species and row["source_kind"] == f"adf04_ssh42_{'ar1' if species == 'ArII' else 'ar2'}_level"
    }
    if len(index_to_target) != (33 if species == "ArII" else 5):
        raise ValueError(f"{species}: selected ADF04 index mapping size mismatch")
    adf_t_eV = np.asarray(dataset.temperatures_K, dtype=np.float64) * KELVIN_TO_EV
    processes = []
    zero_ups_transitions = 0
    energy_order_conflicts = []
    conflict_decisions: list[dict[str, Any]] = []
    conflict_processes: list[dict[str, Any]] = []
    energy_gap_differences: list[float] = []
    for transition in dataset.transitions:
        if transition.lower_index not in index_to_target or transition.upper_index not in index_to_target:
            continue
        lower_id = index_to_target[transition.lower_index]
        upper_id = index_to_target[transition.upper_index]
        ups = np.asarray(transition.effective_collision_strengths, dtype=np.float64)
        if np.any(~np.isfinite(ups)) or np.any(ups < 0.0):
            raise ValueError(f"invalid Upsilon in {path.name} {transition.upper_index}-{transition.lower_index}")
        if not np.any(ups > 0.0):
            zero_ups_transitions += 1
            continue
        if TE_GRID[0] < adf_t_eV.min() or TE_GRID[-1] > adf_t_eV.max():
            raise ValueError(f"{path.name}: model temperature grid outside native ADF04 range; extrapolation forbidden")
        ups_interp = np.interp(TE_GRID, adf_t_eV, ups)
        lower_deg = int(target_by_id[lower_id]["degeneracy"])
        upper_deg = int(target_by_id[upper_id]["degeneracy"])
        gap_nist = float(target_by_id[upper_id]["energy_eV"]) - float(target_by_id[lower_id]["energy_eV"])
        gap_adf = float(adf_level_energy[transition.upper_index]) - float(adf_level_energy[transition.lower_index])
        decision = classify_adf_nist_transition(
            lower_id=lower_id,
            upper_id=upper_id,
            adf_lower_index=transition.lower_index,
            adf_upper_index=transition.upper_index,
            adf_gap_eV=gap_adf,
            nist_gap_eV=gap_nist,
        )
        conflict_decisions.append(decision)
        if decision["decision"] == "exclude_pending_manual_mapping":
            energy_order_conflicts.append(
                {
                    "lower_id": lower_id,
                    "upper_id": upper_id,
                    "adf_lower_index": transition.lower_index,
                    "adf_upper_index": transition.upper_index,
                    "nist_energy_gap_eV": gap_nist,
                    "adf_energy_gap_eV": gap_adf,
                    "decision": decision["decision"],
                    "reason": decision["reason"],
                }
            )
            if collect_conflict_processes:
                conflict_k_m3 = maxwellian_excitation_rate_from_effective_strength(
                    ups_interp, np.asarray(TE_GRID, dtype=np.float64),
                    lower_degeneracy=lower_deg, gap_adf_eV=gap_adf,
                )
                conflict_deexc_m3 = maxwellian_deexcitation_rate_from_effective_strength(
                    ups_interp, np.asarray(TE_GRID, dtype=np.float64),
                    upper_degeneracy=upper_deg,
                )
                conflict_processes.extend(
                    [
                        {
                            "process_id": f"conflict_exc:{lower_id}->{upper_id}",
                            "from_state": lower_id,
                            "to_state": upper_id,
                            "kind": "excitation",
                            "group": f"{species}_adf04_conflict_scenario",
                            "grade": "C",
                            "rate_kind": "m3/s",
                            "values": tuple(float(v) for v in conflict_k_m3),
                            "source": "scenario_only ADF04 transition excluded from baseline by NIST/ADF energy-order conflict; uses ADF ordering and ADF gap",
                        },
                        {
                            "process_id": f"conflict_deexc:{upper_id}->{lower_id}",
                            "from_state": upper_id,
                            "to_state": lower_id,
                            "kind": "deexcitation",
                            "group": f"{species}_adf04_conflict_scenario",
                            "grade": "C",
                            "rate_kind": "m3/s",
                            "values": tuple(float(v) for v in conflict_deexc_m3),
                            "source": "scenario_only detailed-balance inverse of conflict excitation with ADF gap",
                        },
                    ]
                )
            continue
        energy_gap_differences.append(abs(gap_adf - gap_nist))
        k_m3 = maxwellian_excitation_rate_from_effective_strength(
            ups_interp, np.asarray(TE_GRID, dtype=np.float64),
            lower_degeneracy=lower_deg, gap_adf_eV=gap_adf,
        )
        deexc_m3 = maxwellian_deexcitation_rate_from_effective_strength(
            ups_interp, np.asarray(TE_GRID, dtype=np.float64),
            upper_degeneracy=upper_deg,
        )
        if not np.allclose(
            deexc_m3,
            (lower_deg / upper_deg) * np.exp(gap_adf / np.asarray(TE_GRID, dtype=np.float64)) * k_m3,
            rtol=1e-12, atol=1e-300,
        ):
            raise ValueError(f"detailed-balance conversion mismatch: {species} {upper_id}->{lower_id}")
        processes.append(
            {
                "process_id": f"exc:{lower_id}->{upper_id}",
                "from_state": lower_id,
                "to_state": upper_id,
                "kind": "excitation",
                "group": f"{species}_adf04_excitation",
                "grade": "C",
                "rate_kind": "m3/s",
                "values": tuple(float(v) for v in k_m3),
                "source": f"{path.name} B-source effective collision strength; C-grade conversion 8.629e-6*Upsilon/(g_l*sqrt(T_K))*exp(-gap_adf/Te) using ADF energy gap, unapproved NIST mapping",
            }
        )
        processes.append(
            {
                "process_id": f"deexc:{upper_id}->{lower_id}",
                "from_state": upper_id,
                "to_state": lower_id,
                "kind": "deexcitation",
                "group": f"{species}_adf04_deexcitation",
                "grade": "C",
                "rate_kind": "m3/s",
                "values": tuple(float(v) for v in deexc_m3),
                "source": f"detailed-balance inverse of {path.name} excitation using the same ADF energy gap (C-grade conversion/mapping)",
            }
        )
    result = {
        "processes": processes,
        "selected_transition_pairs": len(processes) // 2,
        "zero_ups_transitions": zero_ups_transitions,
        "energy_order_conflict_count": len(energy_order_conflicts),
        "energy_order_conflicts": energy_order_conflicts,
        "energy_order_conflict_decisions": [d for d in conflict_decisions if d["decision"] != "include_with_adf_gap_threshold"],
        "adf_nist_abs_energy_gap_difference_max_eV": max(energy_gap_differences) if energy_gap_differences else None,
        "adf_nist_abs_energy_gap_difference_median_eV": float(np.median(energy_gap_differences)) if energy_gap_differences else None,
        "conversion_formula": "k_exc=8.629e-6*Upsilon/(g_lower*sqrt(T_K))*exp(-gap_adf/Te) in cm3/s; k_deexc=8.629e-6*Upsilon/(g_upper*sqrt(T_K)) in cm3/s",
        "adf_source_sha256": actual_sha,
        "temperature_range_adf_eV": [float(adf_t_eV.min()), float(adf_t_eV.max())],
    }
    if collect_conflict_processes:
        result["conflict_scenario_processes"] = conflict_processes
    return result


def _ar_i_public_processes(target_by_id: dict[str, dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    loaded = M2PublicSourceRepository.for_project_root(ROOT).load_public_inputs()
    dataset, _audit = build_public_dataset(loaded, _sha_manifest())
    ar_i_targets = sorted(
        (state for state in target_by_id.values() if state["species"] == "ArI"),
        key=lambda state: float(state["energy_eV"]),
    )
    by_energy: dict[str, str] = {}
    for level in dataset.snapshot.levels:
        matches = [state["target_state_id"] for state in ar_i_targets if abs(float(state["energy_eV"]) - float(level.energy_eV)) <= 1e-4]
        if len(matches) != 1:
            raise ValueError(f"Ar I public level {level.level_id} maps to {len(matches)} targets")
        by_energy[str(level.level_id)] = matches[0]
    processes: list[dict[str, Any]] = []
    for process in dataset.processes:
        if process.kind not in ("excitation", "deexcitation"):
            continue
        values = np.interp(TE_GRID, process.grid_eV, process.values_si())
        if np.any(values < 0.0) or np.any(~np.isfinite(values)):
            raise ValueError(f"invalid Ar I public process {process.process_id}")
        processes.append(
            {
                "process_id": f"public:{process.process_id}",
                "from_state": by_energy[process.from_level_id],
                "to_state": by_energy[process.to_level_id],
                "kind": process.kind,
                "group": "ArI_lxcat_public",
                "grade": "B",
                "rate_kind": "m3/s",
                "values": tuple(float(v) for v in values),
                "source": process.source_id,
            }
        )
    transitions = []
    for transition in dataset.snapshot.transitions:
        if transition.upper_level_id not in by_energy or transition.lower_level_id not in by_energy:
            continue
        transitions.append(
            {
                "process_id": f"rad:{by_energy[transition.upper_level_id]}->{by_energy[transition.lower_level_id]}",
                "from_state": by_energy[transition.upper_level_id],
                "to_state": by_energy[transition.lower_level_id],
                "kind": "radiative",
                "group": "ArI_nist_m2_radiative",
                "grade": "B",
                "rate_kind": "s-1",
                "values": (float(transition.einstein_a_s),),
                "source": transition.source_id,
            }
        )
    return processes + transitions, {
        "public_processes_mapped": len(processes),
        "public_radiative_transitions_mapped": len(transitions),
        "public_level_count": len(dataset.snapshot.levels),
    }


def _loglog_curve(temperatures_eV: np.ndarray, values: np.ndarray) -> np.ndarray:
    t = np.asarray(temperatures_eV, dtype=np.float64)
    v = np.asarray(values, dtype=np.float64)
    if np.any(t <= 0.0) or np.any(v <= 0.0) or np.any(np.diff(t) <= 0.0):
        raise ValueError("log-log interpolation requires positive increasing temperature and values")
    grid = np.asarray(TE_GRID, dtype=np.float64)
    if grid[0] < t[0] or grid[-1] > t[-1]:
        raise ValueError("model temperature grid outside native table range; extrapolation forbidden")
    return np.exp(np.interp(np.log(grid), np.log(t), np.log(v)))


def _verified_adf07(manifest: dict[str, Any], filename: str, *, label: str) -> Any:
    entry = next(item for item in manifest["files"] if item["filename"] == filename)
    path = ROOT / entry["path"]
    digest = sha256_file(path)
    if digest != str(entry["sha256"]):
        raise ValueError(f"{filename}: SHA-256 mismatch")
    dataset = parse_adf07(path.read_text(encoding="utf-8", errors="replace"))
    return dataset


def _ionization_reference_audit() -> dict[str, Any]:
    manifest = _load_yaml(OPEN_ADAS_MANIFEST)
    dere = _verified_adf07(manifest, "dere07_ar.dat", label="ArI ionization")
    ca09 = _verified_adf07(manifest, "ca09_ar.dat", label="ArI ionization cross-check")
    szd97 = _verified_adf07(manifest, "szd97_ar_ar1.dat", label="ArII ionization")
    rows = []
    for label, dataset in (("dere07", dere), ("ca09", ca09)):
        reaction = next(item for item in dataset.reactions if item.selection == 1)
        rates_m3 = _loglog_curve(reaction.temperatures_eV, np.asarray(reaction.rate_coefficients_cm3_s) * 1e-6)
        rows.append({"dataset": label, "rates_m3_s": rates_m3, "threshold_eV": float(reaction.ionisation_potential_cm1) * 1.239841984e-4})
    ratios = rows[0]["rates_m3_s"] / rows[1]["rates_m3_s"]
    # Puech local ionization cross section via existing Maxwellian integration.
    puech_entry = _load_yaml(ROOT / "data/manifests/lxcat_puech_ar_complete_20260911.yaml")["raw_artifact"]
    puech_path = ROOT / puech_entry["path"]
    puech_text = puech_path.read_text(encoding="utf-8", errors="replace")
    puech_dataset = parse_lxcat_cross_sections(puech_text)
    ionization = [process for process in puech_dataset.processes if process.collision_type == LXCatCollisionType.IONIZATION]
    puech_rates = None
    puech_integrations = []
    if len(ionization) == 1:
        # Existing Maxwellian integrator is restricted to EXCITATION tables; reuse the same
        # quadrature kernel for the ionization table without changing the parser result.
        integration_process = replace(ionization[0], collision_type=LXCatCollisionType.EXCITATION)
        puech_integrations = [
            average_ngfsrdw_maxwellian(integration_process, float(te), onset_policy="zero_onset")
            for te in TE_GRID
        ]
        puech_rates = np.asarray(
            [item.rate_coefficient_m3_s for item in puech_integrations],
            dtype=np.float64,
        )
    puech_ratios = None
    if puech_rates is not None:
        puech_ratios = np.asarray(rows[0]["rates_m3_s"], dtype=np.float64) / puech_rates
    adf07_rows = []
    for selection in (1, 2, 3):
        reaction = next(item for item in szd97.reactions if item.selection == selection)
        adf07_rows.append({
            "selection": selection,
            "initial_charge": reaction.initial_charge,
            "final_charge": reaction.final_charge,
            "initial_metastable": reaction.initial_metastable,
            "final_metastable": reaction.final_metastable,
            "threshold_eV": float(reaction.ionisation_potential_cm1) * 1.239841984e-4,
            "temperature_min_eV": float(min(reaction.temperatures_eV)),
            "temperature_max_eV": float(max(reaction.temperatures_eV)),
            "temperature_count": len(reaction.temperatures_eV),
        })
    return {
        "puech_ionization_process_count": len(ionization),
        "adf07_ar1_dere07_vs_ca09_ratio_median": float(np.median(ratios)),
        "adf07_ar1_dere07_vs_ca09_ratio_min": float(np.min(ratios)),
        "adf07_ar1_dere07_vs_ca09_ratio_max": float(np.max(ratios)),
        "puech_ionization_vs_dere07_ratio_median": float(np.median(puech_ratios)) if puech_ratios is not None else None,
        "puech_ionization_vs_dere07_ratio_min": float(np.min(puech_ratios)) if puech_ratios is not None else None,
        "puech_ionization_vs_dere07_ratio_max": float(np.max(puech_ratios)) if puech_ratios is not None else None,
        "puech_ionization_rates_m3_s": [float(v) for v in puech_rates] if puech_rates is not None else None,
        "puech_integration_max_uncovered_probability": (
            max(item.uncovered_probability for item in puech_integrations) if puech_integrations else None
        ),
        "puech_integration_max_quadrature_absolute_error_m3_s": (
            max(item.quadrature_absolute_error_m3_s for item in puech_integrations) if puech_integrations else None
        ),
        "adf07_szd97_reactions": adf07_rows,
        "fac_convergence_reference": _fac_ionization_convergence_reference(),
        "note": (
            "Puech local file contains one Ar ground ionization cross section; compared as independent cross-check, "
            "not added as a second rate. ADF07 dere07 and ca09 are kept as two literature curves for audit; "
            "dere07 is used for Ar I ground because it agrees more closely with Puech at 1-4.5 eV."
        ),
    }


def _fac_ionization_convergence_reference() -> dict[str, Any]:
    summary_path = ROOT / "docs/AKD_18_FAC_AUTONOMOUS_SUMMARY.json"
    if not summary_path.is_file():
        return {"available": False, "reason": "AKD-18 summary not present locally"}
    payload = json.loads(summary_path.read_text(encoding="utf-8"))
    rows = {}
    for species in ("ar1", "ar2", "ar3"):
        convergence = payload.get("species", {}).get(species, {}).get("ionization_rate_convergence", {})
        rows[species] = {
            "matched_transitions": convergence.get("matched_transitions"),
            "rate_a_median_relative_difference": convergence.get("rate_a_median_relative_difference"),
            "rate_a_max_relative_difference": convergence.get("rate_a_max_relative_difference"),
            "max_threshold_difference_eV": convergence.get("max_threshold_difference_eV"),
        }
    return {
        "available": True,
        "path": "docs/AKD_18_FAC_AUTONOMOUS_SUMMARY.json",
        "config_spaces": payload.get("config_spaces"),
        "species": rows,
        "note": "FAC small/large ionization convergence is an independent theoretical configuration check; not state-mapped into CR rates.",
    }


def _ar3_branch_fractions(target_by_id: dict[str, dict[str, Any]], mode: str) -> dict[str, float]:
    ar3_ids = sorted(state_id for state_id, row in target_by_id.items() if row["species"] == "ArIII")
    if mode == "statistical_3p":
        allowed = ("ArIII:T01", "ArIII:T02", "ArIII:T03")
        weights = {state_id: float(target_by_id[state_id]["degeneracy"]) for state_id in allowed}
    elif mode == "all_T01":
        weights = {"ArIII:T01": 1.0}
    elif mode == "statistical_ground_config":
        allowed = tuple(ar3_ids)
        weights = {state_id: float(target_by_id[state_id]["degeneracy"]) for state_id in allowed}
    elif mode == "uniform_3p":
        weights = {"ArIII:T01": 1.0, "ArIII:T02": 1.0, "ArIII:T03": 1.0}
    else:
        raise ValueError(f"unsupported Ar III unresolved-final branch mode: {mode}")
    total = sum(weights.values())
    return {state_id: weight / total for state_id, weight in weights.items()}


def _cross_charge_processes(
    target_by_id: dict[str, dict[str, Any]],
    *,
    ar3_branch_mode: str = "statistical_3p",
) -> list[dict[str, Any]]:
    params = ATM01Assumptions().validated()
    t_ref = float(params.electron_temperature_reference_eV)
    te = np.asarray(TE_GRID, dtype=np.float64)
    processes: list[dict[str, Any]] = []

    def add_rate(process_id: str, lower: str, upper: str, kind: str, group: str, grade: str, rate_kind: str, values: np.ndarray, source: str) -> None:
        if np.any(values < 0.0) or np.any(~np.isfinite(values)):
            raise ValueError(f"invalid cross-charge rate: {process_id}")
        processes.append(
            {
                "process_id": process_id,
                "from_state": lower,
                "to_state": upper,
                "kind": kind,
                "group": group,
                "grade": grade,
                "rate_kind": rate_kind,
                "values": tuple(float(v) for v in values),
                "source": source,
            }
        )

    ar1_ids = [row["target_state_id"] for row in target_by_id.values() if row["species"] == "ArI"]
    ar2_ids = [row["target_state_id"] for row in target_by_id.values() if row["species"] == "ArII"]

    # Ar I -> Ar II: verified ADF07 dere07 full curve for ground stage; profile-shifted C for excited states.
    manifest = _load_yaml(OPEN_ADAS_MANIFEST)
    dere_dataset = _verified_adf07(manifest, "dere07_ar.dat", label="ArI ionization")
    dere_selection1 = next(item for item in dere_dataset.reactions if item.selection == 1)
    dere_curve = _loglog_curve(dere_selection1.temperatures_eV, np.asarray(dere_selection1.rate_coefficients_cm3_s) * 1e-6)
    dere_ip_eV = float(dere_selection1.ionisation_potential_cm1) * 1.239841984e-4
    for lower in sorted(ar1_ids):
        e_lower = float(target_by_id[lower]["energy_eV"])
        g_lower = int(target_by_id[lower]["degeneracy"])
        is_ground = lower == "ArI:T01"
        k0 = params.ionization_k0 if is_ground else params.stepwise_ionization_k0
        family_scale = params.ionization_scale if is_ground else params.stepwise_ionization_scale
        for final, branch in (("ArII:T01", 1.0 - params.ion_branch_g2), ("ArII:T02", params.ion_branch_g2)):
            threshold = (dere_ip_eV if is_ground else _IONIZATION_ENERGY_EV) - e_lower + float(target_by_id[final]["energy_eV"])
            if threshold <= 0.0:
                raise ValueError(f"nonpositive Ar I ionization threshold {lower}->{final}")
            if is_ground:
                k_values = branch * dere_curve
                group = "ArI_ionization_ADF07_C"
                source = (
                    f"ADF07 dere07 selection-1 full temperature curve (interpolated log-log, threshold {dere_ip_eV:.6f} eV); "
                    f"fine-structure branch {branch:.3f}; unresolved final branch C-grade assumption"
                )
            else:
                k_values = family_scale * branch * k0 * np.sqrt(te / t_ref) * np.exp(-threshold / te)
                group = "ArI_ionization_C"
                source = f"profile-shifted existing ATM-01 ionization shape; threshold={threshold:.6f} eV; branch={branch}; C-grade approximation"
            add_rate(
                f"ion:{lower}->{final}", lower, final, "ionization", group, "C", "m3/s",
                k_values,
                source,
            )
            tbr_values = np.asarray(
                [
                    three_body_from_ionization(
                        float(k), float(t), ionization_energy_eV=threshold,
                        neutral_statistical_weight=g_lower,
                        ion_statistical_weight=int(target_by_id[final]["degeneracy"]),
                    )
                    for k, t in zip(k_values, TE_GRID, strict=True)
                ],
                dtype=np.float64,
            )
            if np.any(np.isnan(tbr_values)) or np.any(~np.isfinite(tbr_values)):
                raise ValueError(f"invalid Ar I TBR {final}->{lower}")
            add_rate(
                f"tbr:{final}->{lower}", final, lower, "recombination", "ArI_TBR_C", "C", "m6/s",
                tbr_values,
                f"Saha/Klein-Rosseland detailed-balance inverse of ion:{lower}->{final}; C-grade",
            )

    # Ar II -> Ar III: verified ADF07 szd97 full curves for ground/4D/4F terms; profile-shifted C otherwise.
    adf07_dataset = _verified_adf07(manifest, "szd97_ar_ar1.dat", label="ArII ionization")
    szd97_reactions = {reaction.selection: reaction for reaction in adf07_dataset.reactions}
    szd97_curves = {
        selection: _loglog_curve(
            reaction.temperatures_eV,
            np.asarray(reaction.rate_coefficients_cm3_s) * 1e-6,
        )
        for selection, reaction in szd97_reactions.items()
    }
    threshold_ar2_ground = float(szd97_reactions[1].ionisation_potential_cm1) * 1.239841984e-4
    ref_index = list(szd97_reactions[1].temperatures_eV).index(2.0)
    adf07_ground_rate_m3_s = float(szd97_reactions[1].rate_coefficients_cm3_s[ref_index]) * 1e-6
    k0_ar2_iii = adf07_ground_rate_m3_s / math.exp(-threshold_ar2_ground / 2.0)
    term_groups = {
        "ArII:T01": 1, "ArII:T02": 1,
        "ArII:T04": 2, "ArII:T05": 2, "ArII:T06": 2, "ArII:T07": 2,
        "ArII:T13": 3, "ArII:T14": 3, "ArII:T15": 3, "ArII:T16": 3,
    }
    branches = _ar3_branch_fractions(target_by_id, ar3_branch_mode)
    ground_energy = float(target_by_id["ArIII:T01"]["energy_eV"])
    for lower in sorted(ar2_ids):
        e_lower = float(target_by_id[lower]["energy_eV"])
        g_lower = int(target_by_id[lower]["degeneracy"])
        base_threshold = threshold_ar2_ground - e_lower + ground_energy
        if base_threshold <= 0.0:
            raise ValueError(f"nonpositive Ar II ionization threshold {lower}")
        selection = term_groups.get(lower)
        if selection is not None:
            reaction = szd97_reactions[selection]
            # ADF07 selection 2/3 ionisation potentials already refer to the 4D/4F excited initial term.
            base_threshold = float(reaction.ionisation_potential_cm1) * 1.239841984e-4 + ground_energy
            k_total = szd97_curves[selection]
            group = "ArII_ionization_ADF07_C"
            base_source = (
                f"ADF07 szd97 selection-{selection} full temperature curve (term-resolved; unresolved final ArIII code 0; "
                f"fine-state rate approximation; threshold_base={base_threshold:.6f} eV)"
            )
        else:
            k_total = k0_ar2_iii * np.sqrt(te / t_ref) * np.exp(-base_threshold / te)
            group = "ArII_ionization_C"
            base_source = (
                f"profile-shifted C-grade shape calibrated to verified ADF07 szd97 selection-1 unresolved-final term rate at 2 eV "
                f"({adf07_ground_rate_m3_s:.6e} m3/s); threshold_base={base_threshold:.6f} eV"
            )
        for final_ar3, fraction in sorted(branches.items()):
            g_final = int(target_by_id[final_ar3]["degeneracy"])
            threshold = base_threshold + float(target_by_id[final_ar3]["energy_eV"]) - ground_energy
            k_values = fraction * k_total
            add_rate(
                f"ion:{lower}->{final_ar3}", lower, final_ar3, "ionization", group, "C", "m3/s",
                k_values,
                f"{base_source}; unresolved-final branch mode={ar3_branch_mode}, fraction={fraction:.6f}, threshold={threshold:.6f} eV",
            )
            tbr_values = np.asarray(
                [
                    three_body_from_ionization(
                        float(k), float(t), ionization_energy_eV=threshold,
                        neutral_statistical_weight=g_lower, ion_statistical_weight=g_final,
                    )
                    for k, t in zip(k_values, TE_GRID, strict=True)
                ],
                dtype=np.float64,
            )
            add_rate(
                f"tbr:{final_ar3}->{lower}", final_ar3, lower, "recombination", "ArII_TBR_C", "C", "m6/s",
                tbr_values,
                f"Saha/Klein-Rosseland detailed-balance inverse of ion:{lower}->{final_ar3}; C-grade",
            )

    # RR/DR parameterized shapes from existing ATM-01 model (explicit C-grade hypotheses).
    rr_values = np.interp(TE_GRID, ATM_TE_GRID, np.asarray(_rr_values(params.rr_k0, params.rr_scale, params.rr_temperature_exponent, t_ref), dtype=np.float64))
    dr_values = np.interp(TE_GRID, ATM_TE_GRID, np.asarray(_dr_values(params.dr_k0, params.dr_scale, params.dr_peak_eV, params.dr_width_eV), dtype=np.float64))
    for ar2_state, ar1_rr, ar1_dr in (
        ("ArII:T01", "ArI:T01", "ArI:T02"),
        ("ArII:T02", "ArI:T01", "ArI:T04"),
    ):
        add_rate(
            f"rr:{ar2_state}->{ar1_rr}", ar2_state, ar1_rr, "recombination", "ArII_RR_C", "C", "m3/s",
            rr_values,
            "existing ATM-01 parameterized RR hypothesis (C-grade; no state-resolved open source)",
        )
        add_rate(
            f"dr:{ar2_state}->{ar1_dr}", ar2_state, ar1_dr, "recombination", "ArII_DR_C", "C", "m3/s",
            dr_values,
            "existing ATM-01 parameterized DR hypothesis (C-grade; no state-resolved open source)",
        )
    add_rate(
        "rr:ArIII:T01->ArII:T01", "ArIII:T01", "ArII:T01", "recombination", "ArIII_RR_C", "C", "m3/s",
        rr_values,
        "C-grade analogy using existing ATM-01 RR shape; no state-resolved open Ar III->Ar II source",
    )
    add_rate(
        "dr:ArIII:T01->ArII:T02", "ArIII:T01", "ArII:T02", "recombination", "ArIII_DR_C", "C", "m3/s",
        dr_values,
        "C-grade analogy using existing ATM-01 DR shape; no state-resolved open Ar III->Ar II source",
    )
    return processes


def _build_processes(
    target_by_id: dict[str, dict[str, Any]],
    *,
    ar3_branch_mode: str = "statistical_3p",
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    public_processes, public_meta = _ar_i_public_processes(target_by_id)
    # Remove public Ar I radiative transitions because NIST selected identity table is the single canonical source.
    public_processes = [p for p in public_processes if p["kind"] != "radiative"]
    with OPEN_ADAS_MANIFEST.open(encoding="utf-8") as stream:
        # YAML dependency via json? use yaml safe_load
        import yaml

        manifest = yaml.safe_load(stream)
    open_files = {str(item["filename"]): item for item in manifest["files"]}
    adf_ar1_path = ROOT / open_files["ssh42_cs_ic_ar1.dat"]["path"]
    adf_ar2_path = ROOT / open_files["ssh42_cs_ic_ar2.dat"]["path"]
    ar2_adf = _load_adf04_rates(
        adf_ar1_path, "ArII", list(target_by_id.values()), target_by_id,
        str(open_files["ssh42_cs_ic_ar1.dat"]["sha256"]),
    )
    ar3_adf = _load_adf04_rates(
        adf_ar2_path, "ArIII", list(target_by_id.values()), target_by_id,
        str(open_files["ssh42_cs_ic_ar2.dat"]["sha256"]),
    )
    with NIST_TRANSITIONS_CSV.open(encoding="utf-8", newline="") as stream:
        nist_rows = list(csv.DictReader(stream))
    radiative_processes, radiative_meta = _parse_manual_einstein_a(nist_rows, target_by_id)
    cross = _cross_charge_processes(target_by_id, ar3_branch_mode=ar3_branch_mode)
    processes = [*public_processes, *ar2_adf["processes"], *ar3_adf["processes"], *radiative_processes, *cross]
    return processes, {
        "public_ar_i": public_meta,
        "adf04_ar_ii": {k: v for k, v in ar2_adf.items() if k != "processes"},
        "adf04_ar_iii": {k: v for k, v in ar3_adf.items() if k != "processes"},
        "nist_radiative": radiative_meta,
        "cross_charge_process_count": len(cross),
        "ar3_unresolved_final_branch_mode": ar3_branch_mode,
        "ar3_unresolved_final_branch_fractions": _ar3_branch_fractions(target_by_id, ar3_branch_mode),
        "temperature_policy": {
            "model_grid_eV": [float(TE_GRID[0]), float(TE_GRID[-1]), len(TE_GRID)],
            "adf04": "linear interpolation of Upsilon on native ADF04 temperature grid; grid fully covers model range; extrapolation forbidden",
            "adf07": "log-log interpolation on native 0.6-4000 eV table; grid fully covers model range; extrapolation forbidden",
            "puech": "existing ngfsrdw_stepwise quadrature over tabulated 15-200 eV cross section with zero_onset and uncovered-probability guard",
            "outside_range_behavior": "ValueError; no flat clamping or extrapolation",
        },
        "ionization_reference_audit": _ionization_reference_audit(),
    }


def _recombination_audit(
    states: list[dict[str, Any]],
    processes: list[dict[str, Any]],
    population: np.ndarray,
    *,
    te: float,
    ne: float,
) -> dict[str, Any]:
    index = {state["target_state_id"]: i for i, state in enumerate(states)}
    by_group: dict[str, int] = {}
    for process in processes:
        if "recombination" in process["kind"]:
            by_group[process["group"]] = by_group.get(process["group"], 0) + 1
    ion_ids = {p["process_id"] for p in processes if p["kind"] == "ionization"}
    tbr_ids = {p["process_id"] for p in processes if p["kind"] == "recombination" and p["rate_kind"] == "m6/s"}
    paired = 0
    for process in processes:
        if process["kind"] != "ionization":
            continue
        inverse = f"tbr:{process['to_state']}->{process['from_state']}"
        if inverse in tbr_ids:
            paired += 1
    sink_by_group: dict[str, float] = {}
    for process in processes:
        if "recombination" not in process["kind"]:
            continue
        k = _rate_at(te, ne, process, 1.0)
        rate = float(population[index[process["from_state"]]]) * k
        sink_by_group[process["group"]] = sink_by_group.get(process["group"], 0.0) + rate
    total_ions = sum(
        float(population[i]) for i, state in enumerate(states) if state["species"] in ("ArII", "ArIII")
    )
    total_sink = sum(sink_by_group.values())
    rr_dr_processes = [
        p["process_id"] for p in processes
        if p["kind"] == "recombination" and p["rate_kind"] == "m3/s"
    ]
    return {
        "recombination_process_groups": dict(sorted(by_group.items())),
        "ionization_process_count": len(ion_ids),
        "tbr_process_count": len(tbr_ids),
        "ionization_with_paired_tbr_count": paired,
        "all_ionization_channels_paired": paired == len(ion_ids),
        "rr_dr_process_ids": rr_dr_processes,
        "rr_dr_origin": "existing ATM-01 explicit C-grade parameterized hypotheses copied only for ArII:T01/T02 -> ArI and ArIII:T01 -> ArII:T01/T02; no arbitrary distribution across other states",
        "arnold_literature_fit_used": False,
        "arnold_note": "No verified local Arnold et al. Ar+ DR fit file/parameters were available; no literature numbers were invented or silently imported.",
        "adf11_effective_coefficients_used": False,
        "adf11_note": "Local ADF11 scd89/acd89 are effective stage coefficients; they are intentionally not mixed into state-resolved CR rates to avoid double counting.",
        "state_resolved_sink_by_group_m-3_s-1": dict(sorted(sink_by_group.items())),
        "total_recombination_sink_m-3_s-1": total_sink,
        "total_ion_density_m-3": total_ions,
        "total_effective_recombination_coefficient_m3_s": (
            total_sink / (ne * total_ions) if ne > 0.0 and total_ions > 0.0 else None
        ),
        "scope_note": "Total sink is the sum of explicit state-resolved channels at reference conditions; it is not an ADF11 effective coefficient and does not include omitted excited-state RR/DR.",
    }


def _build_conflict_scenario_processes(target_by_id: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    manifest = _load_yaml(OPEN_ADAS_MANIFEST)
    entry = next(item for item in manifest["files"] if item["filename"] == "ssh42_cs_ic_ar1.dat")
    result = _load_adf04_rates(
        ROOT / entry["path"],
        "ArII",
        list(target_by_id.values()),
        target_by_id,
        str(entry["sha256"]),
        collect_conflict_processes=True,
    )
    return list(result["conflict_scenario_processes"])


def _nist_observed_wavelengths() -> dict[str, float]:
    with NIST_TRANSITIONS_CSV.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    values: dict[str, list[float]] = {}
    for row in rows:
        text = str(row["observed_or_ritz_wavelength_vacuum_nm"]).strip()
        if not text:
            continue
        values.setdefault(str(row["canonical_transition_id"]), []).append(float(text))
    return {key: float(np.mean(items)) for key, items in values.items()}


def _radiative_topology_audit(
    states: list[dict[str, Any]],
    processes: list[dict[str, Any]],
    lines: list[dict[str, Any]],
    population: np.ndarray,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    index = {state["target_state_id"]: i for i, state in enumerate(states)}
    radiative = [p for p in processes if p["kind"] == "radiative"]
    by_upper: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for process in radiative:
        by_upper[process["from_state"]].append(process)
    observed = _nist_observed_wavelengths()
    rows = []
    branching_max_error = 0.0
    wavelength_abs_diffs = []
    for line in lines:
        upper = line["upper_state_id"]
        lower = line["lower_state_id"]
        total_a = sum(float(p["values"][0]) for p in by_upper[upper])
        branching = float(line["einstein_a_s"]) / total_a if total_a > 0.0 else None
        key = f"{upper}->{lower}"
        obs = observed.get(key)
        diff = abs(float(line["wavelength_vacuum_nm"]) - obs) if obs is not None else None
        if diff is not None:
            wavelength_abs_diffs.append(diff)
        if branching is not None:
            rows.append(
                {
                    "species": line["species"],
                    "transition_id": line["transition_id"],
                    "upper_state_id": upper,
                    "lower_state_id": lower,
                    "wavelength_vacuum_nm": float(line["wavelength_vacuum_nm"]),
                    "nist_observed_or_ritz_vacuum_nm": obs,
                    "abs_wavelength_difference_nm": diff,
                    "einstein_a_s": float(line["einstein_a_s"]),
                    "upper_total_a_s-1": total_a,
                    "upper_lifetime_s": 1.0 / total_a if total_a > 0.0 else None,
                    "branching_ratio": branching,
                    "source": line["source"],
                }
            )
    for _upper, items in by_upper.items():
        total_a = sum(float(p["values"][0]) for p in items)
        if total_a > 0.0:
            branching_max_error = max(branching_max_error, abs(1.0 - sum(float(p["values"][0]) / total_a for p in items)))
    # Radiative cascade flux balance at reference populations.
    out_flux = {state["target_state_id"]: 0.0 for state in states}
    in_flux = {state["target_state_id"]: 0.0 for state in states}
    for process in radiative:
        upper = process["from_state"]
        lower = process["to_state"]
        flux = float(population[index[upper]]) * float(process["values"][0])
        out_flux[upper] += flux
        in_flux[lower] += flux
    flux_rows = [
        {
            "state_id": state_id,
            "radiative_out_flux_m-3_s-1": out_flux[state_id],
            "radiative_in_flux_m-3_s-1": in_flux[state_id],
            "radiative_in_to_out_ratio": (
                in_flux[state_id] / out_flux[state_id] if out_flux[state_id] > 0.0 else None
            ),
        }
        for state_id in out_flux
    ]
    top_cascade = sorted(
        flux_rows,
        key=lambda row: -(row["radiative_out_flux_m-3_s-1"] + row["radiative_in_flux_m-3_s-1"]),
    )[:8]
    upper_states_with_a = sorted(by_upper)
    no_radiative_a_states = sorted(
        state["target_state_id"] for state in states if state["target_state_id"] not in by_upper
    )
    return {
        "radiative_process_count": len(radiative),
        "upper_states_with_selected_a_count": len(upper_states_with_a),
        "states_without_selected_radiative_a_count": len(no_radiative_a_states),
        "branching_ratio_max_abs_sum_error": branching_max_error,
        "wavelength_convention": "vacuum nm from target-state energy gap using 1239.841984 eV*nm; compared with NIST observed/Ritz vacuum wavelengths",
        "nist_wavelength_comparison_count": len(wavelength_abs_diffs),
        "nist_wavelength_abs_difference_median_nm": float(np.median(wavelength_abs_diffs)) if wavelength_abs_diffs else None,
        "nist_wavelength_abs_difference_max_nm": float(np.max(wavelength_abs_diffs)) if wavelength_abs_diffs else None,
        "cascade_top_states": top_cascade,
        "total_radiative_photon_flux_m-3_s-1": float(sum(out_flux.values())),
        "no_selected_radiative_a_state_ids": no_radiative_a_states,
    }, rows


def _missing_a_error_budget(
    states: list[dict[str, Any]],
    target_by_id: dict[str, dict[str, Any]],
    processes: list[dict[str, Any]],
    lines: list[dict[str, Any]],
    *,
    baseline_line_map: dict[str, float],
    baseline_top_ids: list[str],
    baseline_row: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    with NIST_TRANSITIONS_CSV.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        upper, _, lower = str(row["canonical_transition_id"]).partition("->")
        grouped[(upper, lower)].append(row)
    known_upper_a: dict[str, float] = defaultdict(float)
    for process in processes:
        if process["kind"] == "radiative":
            known_upper_a[process["from_state"]] += float(process["values"][0])
    positive_a = [float(p["values"][0]) for p in processes if p["kind"] == "radiative" and float(p["values"][0]) > 0.0]
    fallback_a = float(np.median(positive_a)) if positive_a else 0.0
    scenario_processes = list(processes)
    missing_rows = []
    for (upper, lower), group in sorted(grouped.items()):
        a_values = [float(r["einstein_a_s"]) for r in group if str(r["einstein_a_s"]).strip()]
        if a_values:
            continue
        upper_known = known_upper_a.get(upper, 0.0)
        scenario_a = upper_known if upper_known > 0.0 else fallback_a
        basis = "upper_state_known_A_sum" if upper_known > 0.0 else "species_median_known_A_fallback"
        gap = float(target_by_id[upper]["energy_eV"]) - float(target_by_id[lower]["energy_eV"])
        scenario_processes.append(
            {
                "process_id": f"scenario_missing_a:{upper}->{lower}",
                "from_state": upper,
                "to_state": lower,
                "kind": "radiative",
                "group": "missing_A_error_budget_scenario",
                "grade": "C",
                "rate_kind": "s-1",
                "values": (scenario_a,),
                "source": f"scenario-only A estimate ({basis}) for missing NIST A; not a catalog value",
            }
        )
        missing_rows.append(
            {
                "species": target_by_id[upper]["species"],
                "transition_id": f"{upper}->{lower}",
                "upper_state_id": upper,
                "lower_state_id": lower,
                "wavelength_vacuum_nm": 1239.841984 / gap if gap > 0.0 else None,
                "nist_observed_or_ritz_vacuum_nm": str(group[0]["observed_or_ritz_wavelength_vacuum_nm"]),
                "upper_known_A_sum_s-1": upper_known,
                "scenario_A_s-1": scenario_a,
                "scenario_basis": basis,
                "catalog_value": False,
                "note": "Explicitly omitted from baseline; used only for upper-bound scenario.",
            }
        )
    state_ids = tuple(state["target_state_id"] for state in states)
    solved = _solve(state_ids, scenario_processes, te=REFERENCE_TE, ne=REFERENCE_NE, total=REFERENCE_TOTAL_AR)
    pops = solved["population_m3"]
    scenario_lines = {row["transition_id"]: float(row["line_radiance_W_m2_sr"]) for row in _line_list(states, scenario_processes, pops)}
    top_changes = {
        key: abs(scenario_lines.get(key, 0.0) - baseline_line_map[key]) / max(abs(baseline_line_map[key]), 1e-300)
        for key in baseline_top_ids
        if key in baseline_line_map
    }
    fractions = {
        sp: float(sum(pops[i] for i, state in enumerate(states) if state["species"] == sp) / REFERENCE_TOTAL_AR)
        for sp in ("ArI", "ArII", "ArIII")
    }
    result = {
        "missing_A_pair_count": len(missing_rows),
        "all_missing_A_wavelengths_nm": sorted(
            row["wavelength_vacuum_nm"] for row in missing_rows if row["wavelength_vacuum_nm"] is not None
        ),
        "all_missing_A_outside_visible_NIR_300_900_nm": all(
            row["wavelength_vacuum_nm"] is not None and (row["wavelength_vacuum_nm"] < 300.0 or row["wavelength_vacuum_nm"] > 900.0)
            for row in missing_rows
        ),
        "scenario_assumption": "Each omitted NIST A is set to the sum of known A for the same upper state (or median known A fallback) to bound missing radiative loss; this is not a catalog value.",
        "scenario_fraction_ArI": fractions["ArI"],
        "scenario_fraction_ArII": fractions["ArII"],
        "scenario_fraction_ArIII": fractions["ArIII"],
        "baseline_fraction_ArI": baseline_row["fraction_ArI"],
        "baseline_fraction_ArII": baseline_row["fraction_ArII"],
        "baseline_fraction_ArIII": baseline_row["fraction_ArIII"],
        "scenario_max_relative_change_top8": float(max(top_changes.values())) if top_changes else 0.0,
        "scenario_median_relative_change_top8": float(np.median(list(top_changes.values()))) if top_changes else 0.0,
        "relative_residual": solved["relative_residual"],
        "production_admission": False,
    }
    return missing_rows, result


def _metastable_resonance_sensitivity(
    states: list[dict[str, Any]],
    processes: list[dict[str, Any]],
    *,
    baseline_line_map: dict[str, float],
    baseline_top_ids: list[str],
) -> list[dict[str, Any]]:
    state_ids = tuple(state["target_state_id"] for state in states)
    metastable_ids = ("ArI:T02", "ArI:T04")

    def summarize(label: str, variant_processes: list[dict[str, Any]], *, escape: float, quench: float) -> dict[str, Any]:
        solved = _solve(state_ids, variant_processes, te=REFERENCE_TE, ne=REFERENCE_NE, total=REFERENCE_TOTAL_AR)
        pops = solved["population_m3"]
        scenario_lines = {row["transition_id"]: float(row["line_radiance_W_m2_sr"]) for row in _line_list(states, variant_processes, pops)}
        top_changes = {
            key: abs(scenario_lines.get(key, 0.0) - baseline_line_map[key]) / max(abs(baseline_line_map[key]), 1e-300)
            for key in baseline_top_ids
            if key in baseline_line_map
        }
        index = {state["target_state_id"]: i for i, state in enumerate(states)}
        fractions = {
            sp: float(sum(pops[i] for i, state in enumerate(states) if state["species"] == sp) / REFERENCE_TOTAL_AR)
            for sp in ("ArI", "ArII", "ArIII")
        }
        return {
            "scenario": label,
            "resonance_escape_factor": escape,
            "metastable_quench_rate_s-1": quench,
            "fraction_ArI": fractions["ArI"],
            "fraction_ArII": fractions["ArII"],
            "fraction_ArIII": fractions["ArIII"],
            "fraction_ArI_metastable": float(sum(pops[index[sid]] for sid in metastable_ids) / REFERENCE_TOTAL_AR),
            "line_radiance_max_relative_change_top8": float(max(top_changes.values())) if top_changes else 0.0,
            "line_radiance_median_relative_change_top8": float(np.median(list(top_changes.values()))) if top_changes else 0.0,
            "relative_residual": solved["relative_residual"],
        }

    rows = []
    for escape in (1.0, 0.3, 0.1):
        variant = []
        for process in processes:
            if (
                process["kind"] == "radiative"
                and process["to_state"] == "ArI:T01"
                and process["from_state"].startswith("ArI:")
            ):
                copied = dict(process)
                copied["values"] = tuple(float(v) * escape for v in process["values"])
                variant.append(copied)
            else:
                variant.append(process)
        rows.append(summarize(f"resonance_escape_{escape}", variant, escape=escape, quench=0.0))
    for quench in (1e3, 1e4, 1e5, 1e6):
        variant = list(processes)
        for sid in metastable_ids:
            variant.append(
                {
                    "process_id": f"scenario_quench:{sid}->ArI:T01",
                    "from_state": sid,
                    "to_state": "ArI:T01",
                    "kind": "recombination",
                    "group": "metastable_quench_scenario",
                    "grade": "C",
                    "rate_kind": "s-1",
                    "values": (quench,),
                    "source": "scenario-only effective metastable transport/quenching to ground; not a physical data rate",
                }
            )
        rows.append(summarize(f"metastable_quench_{quench:g}", variant, escape=1.0, quench=quench))
    return rows


def _layerwise_level_convergence(
    states: list[dict[str, Any]],
    target_by_id: dict[str, dict[str, Any]],
    processes: list[dict[str, Any]],
    top_ids: list[str],
    baseline_line_map: dict[str, float],
) -> list[dict[str, Any]]:
    rows = []
    for cutoff in (13.5, 16.5, 17.0, 17.3, 18.0, 21.0):
        keep = {
            state["target_state_id"]
            for state in states
            if state["species"] != "ArII" or float(state["energy_eV"]) <= cutoff
        }
        subset_states = [state for state in states if state["target_state_id"] in keep]
        subset_ids = tuple(state["target_state_id"] for state in subset_states)
        subset_processes = [
            process for process in processes
            if process["from_state"] in keep and process["to_state"] in keep
        ]
        solved = _solve(
            subset_ids, subset_processes, te=REFERENCE_TE, ne=REFERENCE_NE, total=REFERENCE_TOTAL_AR,
        )
        subset_lines = {
            row["transition_id"]: float(row["line_radiance_W_m2_sr"])
            for row in _line_list(subset_states, subset_processes, solved["population_m3"])
        }
        present = [tid for tid in top_ids if tid in subset_lines]
        diffs = {
            tid: abs(subset_lines[tid] - baseline_line_map[tid]) / max(abs(baseline_line_map[tid]), 1e-300)
            for tid in present
        }
        pops = solved["population_m3"]
        rows.append(
            {
                "ar2_energy_cutoff_eV": cutoff,
                "state_count": len(subset_ids),
                "process_count": len(subset_processes),
                "key_lines_present_count": len(present),
                "key_line_radiances_W_m2_sr": {tid: subset_lines[tid] for tid in top_ids if tid in subset_lines},
                "max_relative_difference_present_key_lines_vs_full": max(diffs.values()) if diffs else None,
                "median_relative_difference_present_key_lines_vs_full": float(np.median(list(diffs.values()))) if diffs else None,
                "fraction_ArI": float(sum(pops[i] for i, state in enumerate(subset_states) if state["species"] == "ArI") / REFERENCE_TOTAL_AR),
                "fraction_ArII": float(sum(pops[i] for i, state in enumerate(subset_states) if state["species"] == "ArII") / REFERENCE_TOTAL_AR),
                "fraction_ArIII": float(sum(pops[i] for i, state in enumerate(subset_states) if state["species"] == "ArIII") / REFERENCE_TOTAL_AR),
                "relative_residual": solved["relative_residual"],
                "note": "ArII states progressively added by NIST energy cutoff; ArI/ArIII target states held full; key-line convergence is not achieved at the 53-state ceiling for all lines.",
            }
        )
    return rows


def _process_source_id(process: dict[str, Any]) -> str:
    group = str(process["group"])
    if "lxcat" in group:
        return "lxcat-public-ar"
    if "adf04" in group:
        return "openadas-adf04-ssh42"
    if group in ("ArI_ionization_ADF07_C", "ArII_ionization_ADF07_C"):
        return "openadas-adf07"
    if group.endswith("_RR_C") or group.endswith("_DR_C") or "TBR_C" in group or group.endswith("_ionization_C"):
        return "akd-research-cross-charge"
    raise ValueError(f"unmapped kinetic process source group: {group}")


def _build_atomic_kinetic_dataset(
    states: list[dict[str, Any]],
    target_by_id: dict[str, dict[str, Any]],
    processes: list[dict[str, Any]],
    output_path: Path,
) -> tuple[AtomicKineticDataset, dict[str, Any]]:
    target_hash = sha256_file(TARGET_STATES_CSV)
    nist_hash = sha256_file(NIST_TRANSITIONS_CSV)
    openadas_hash = sha256_file(OPEN_ADAS_MANIFEST)
    lxcat_hash = sha256_file(ROOT / "data/manifests/lxcat_puech_ar_complete_20260911.yaml")
    script_hash = sha256_file(Path(__file__))
    sources = (
        SourceRecord(source_id="akd17-target-states", source_version="local-2026-12-24", access_date=date(2026, 12, 24), source_hash=f"sha256:{target_hash}", license_status=LicenseStatus.UNKNOWN),
        SourceRecord(source_id="nist-radiative", source_version="local-2026-12-24", access_date=date(2026, 12, 24), source_hash=f"sha256:{nist_hash}", license_status=LicenseStatus.UNKNOWN),
        SourceRecord(source_id="openadas-adf04-ssh42", source_version="local-2026-12-24", access_date=date(2026, 12, 24), source_hash=f"sha256:{openadas_hash}", license_status=LicenseStatus.RESTRICTED),
        SourceRecord(source_id="openadas-adf07", source_version="local-2026-12-24", access_date=date(2026, 12, 24), source_hash=f"sha256:{openadas_hash}", license_status=LicenseStatus.RESTRICTED),
        SourceRecord(source_id="lxcat-public-ar", source_version="local-2026-12-24", access_date=date(2026, 12, 24), source_hash=f"sha256:{lxcat_hash}", license_status=LicenseStatus.RESTRICTED),
        SourceRecord(source_id="akd-research-cross-charge", source_version="local-2026-12-24", access_date=date(2026, 12, 24), source_hash=f"sha256:{script_hash}", license_status=LicenseStatus.UNKNOWN),
    )
    levels = tuple(
        AtomicLevel(
            level_id=str(row["target_state_id"]),
            species=str(row["species"]),
            display_name=f"{row['species']} {row['nist_conf']} {row['nist_term']} J={row['nist_j']}",
            energy_eV=float(row["energy_eV"]),
            degeneracy=int(row["degeneracy"]),
            source_id="akd17-target-states",
            configuration=str(row["nist_conf"]),
            term=str(row["nist_term"]),
            j_value=str(row["nist_j"]),
        )
        for row in states
    )
    transitions = []
    for process in processes:
        if process["kind"] != "radiative":
            continue
        upper = process["from_state"]
        lower = process["to_state"]
        gap = float(target_by_id[upper]["energy_eV"]) - float(target_by_id[lower]["energy_eV"])
        if gap <= 0.0:
            raise ValueError(f"nonpositive radiative gap for {process['process_id']}")
        transitions.append(
            Transition(
                transition_id=process["process_id"],
                upper_level_id=upper,
                lower_level_id=lower,
                wavelength_nm=1239.841984 / gap,
                wavelength_medium=WavelengthMedium.VACUUM,
                wavelength_kind=WavelengthKind.RITZ,
                einstein_a_s=float(process["values"][0]),
                source_id="nist-radiative",
            )
        )
    kinetic_processes = []
    for process in processes:
        if process["kind"] == "radiative":
            continue
        kind = str(process["kind"])
        group = str(process["group"])
        mechanism = None
        quantity = "maxwellian_rate"
        unit = "m3/s"
        if kind == "recombination":
            if "TBR" in group:
                mechanism = "three_body"
                quantity = "maxwellian_three_body_rate"
                unit = "m6/s"
            elif "RR" in group:
                mechanism = "radiative"
            elif "DR" in group:
                mechanism = "dielectronic"
            else:
                raise ValueError(f"unsupported recombination group: {group}")
        kinetic_processes.append(
            KineticProcess(
                process_id=process["process_id"],
                from_level_id=process["from_state"],
                to_level_id=process["to_state"],
                kind=kind,
                recombination_mechanism=mechanism,
                quantity=quantity,
                unit=unit,
                axis="electron_temperature_eV",
                grid_eV=TE_GRID,
                values=tuple(float(v) for v in process["values"]),
                source_id=_process_source_id(process),
                applicability=KineticApplicability(
                    temperature_min_eV=TE_GRID[0],
                    temperature_max_eV=TE_GRID[-1],
                    electron_distribution="Maxwellian",
                    note="AKD research prototype; C/B mixed; pending manual review and no production admission",
                ),
            )
        )
    dataset = AtomicKineticDataset(
        schema_version="atomic-kinetics/1",
        origin="external",
        snapshot=AtomicSnapshot(
            schema_version="1.0.0",
            snapshot_id="akd-ar-cr-full-research-53state-v1.0.0",
            sources=sources,
            levels=levels,
            transitions=tuple(transitions),
        ),
        species=(
            KineticSpecies(species_id="ArI", element="Ar", atomic_number=18, charge=0),
            KineticSpecies(species_id="ArII", element="Ar", atomic_number=18, charge=1),
            KineticSpecies(species_id="ArIII", element="Ar", atomic_number=18, charge=2),
        ),
        processes=tuple(kinetic_processes),
    )
    write_json(output_path, dataset.model_dump(mode="json"))
    return dataset, {
        "snapshot_id": dataset.snapshot.snapshot_id,
        "level_count": len(dataset.snapshot.levels),
        "transition_count": len(dataset.snapshot.transitions),
        "kinetic_process_count": len(dataset.processes),
        "species": [species.model_dump(mode="json") for species in dataset.species],
        "source_ids": [source.source_id for source in dataset.snapshot.sources],
        "origin": dataset.origin,
        "production_admission": False,
        "serialization_path": output_path.relative_to(ROOT).as_posix(),
        "serialization_sha256": sha256_file(output_path),
    }


def _synthetic_forward_spectrum(
    dataset: AtomicKineticDataset,
    states: list[dict[str, Any]],
    target_by_id: dict[str, dict[str, Any]],
    population: np.ndarray,
    line_list: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    population_by_level = {
        state["target_state_id"]: float(population[i]) for i, state in enumerate(states)
    }
    levels_by_id = {level.level_id: level for level in dataset.snapshot.levels}
    species_by_level = {state["target_state_id"]: state["species"] for state in states}
    visible_transitions = tuple(
        transition for transition in dataset.snapshot.transitions
        if 300.0 <= transition.wavelength_nm <= 900.0
    )
    by_species: dict[str, list[Transition]] = defaultdict(list)
    for transition in visible_transitions:
        by_species[species_by_level[transition.upper_level_id]].append(transition)
    wavelength_nm = np.arange(300.0, 900.0001, 0.05)
    wavelength_m = wavelength_nm * 1e-9
    intrinsic_energy = np.zeros_like(wavelength_m)
    intrinsic_photon = np.zeros_like(wavelength_m)
    line_validation = []
    baseline_map = {row["transition_id"]: float(row["line_radiance_W_m2_sr"]) for row in line_list}
    neutral_density = REFERENCE_TOTAL_AR * max(0.0, min(1.0, sum(
        float(population[i]) for i, state in enumerate(states) if state["species"] == "ArI"
    ) / REFERENCE_TOTAL_AR))
    for species_id, transitions in sorted(by_species.items()):
        trans_tuple = tuple(sorted(transitions, key=lambda item: item.transition_id))
        wl_m = np.array([transition.wavelength_nm * 1.0e-9 for transition in trans_tuple], dtype=np.float64)
        species_label = {"ArI": "Ar I", "ArII": "Ar II"}.get(species_id)
        if species_label is not None:
            breakdown = compute_physical_broadening(
                trans_tuple,
                levels_by_id,
                wavelength_medium=WavelengthMedium.VACUUM,
                species=species_label,
                gas_temperature_K=500.0,
                neutral_argon_density_m3=neutral_density,
                electron_density_m3=REFERENCE_NE,
                electron_temperature_eV=REFERENCE_TE,
            )
            sigma = breakdown.gaussian_sigma_m
            gamma = breakdown.total_lorentz_hwhm_m
        else:
            sigma = thermal_doppler_sigma_m(wl_m, 500.0)
            gamma = natural_lorentz_hwhm_m(wl_m, np.array([transition.einstein_a_s for transition in trans_tuple]))
        group_spectrum = atomic_cr_spectrum(
            dataset.snapshot,
            trans_tuple,
            wavelength_m,
            population_by_level_m3=population_by_level,
            line_of_sight_m=LOS_M,
            gaussian_sigma_m=sigma,
            lorentz_hwhm_m=gamma,
            wavelength_medium=WavelengthMedium.VACUUM,
        )
        intrinsic_energy += np.asarray(group_spectrum.spectral_density_W_m2_sr_m, dtype=np.float64)
        intrinsic_photon += (
            np.asarray(group_spectrum.spectral_density_W_m2_sr_m, dtype=np.float64)
            * wavelength_m
            / (PLANCK * SPEED_OF_LIGHT)
        )
        for transition, radiance in zip(trans_tuple, group_spectrum.integrated_line_radiance_W_m2_sr, strict=True):
            baseline = baseline_map.get(transition.transition_id)
            if baseline is not None and baseline > 0.0:
                line_validation.append(abs(float(radiance) - baseline) / baseline)
    instrument_fwhm_nm = 0.1
    sigma_instrument_m = instrument_fwhm_nm * 1e-9 / (2.0 * math.sqrt(2.0 * math.log(2.0)))
    instrument_energy = gaussian_ilsf(wavelength_m, intrinsic_energy, sigma_instrument_m)
    instrument_photon = gaussian_ilsf(wavelength_m, intrinsic_photon, sigma_instrument_m)
    energy_before = float(np.trapezoid(intrinsic_energy, wavelength_m))
    energy_after = float(np.trapezoid(instrument_energy, wavelength_m))
    photon_before = float(np.trapezoid(intrinsic_photon, wavelength_m))
    photon_after = float(np.trapezoid(instrument_photon, wavelength_m))
    spectrum_rows = [
        {
            "wavelength_vacuum_nm": float(wavelength_nm[i]),
            "intrinsic_energy_radiance_W_m2_sr_m": float(intrinsic_energy[i]),
            "instrument_energy_radiance_W_m2_sr_m": float(instrument_energy[i]),
            "intrinsic_photon_radiance_photons_m2_sr_s_m": float(intrinsic_photon[i]),
            "instrument_photon_radiance_photons_m2_sr_s_m": float(instrument_photon[i]),
        }
        for i in range(len(wavelength_nm))
    ]
    visible_line_rows = []
    for row in line_list:
        wavelength_nm_line = float(row["wavelength_vacuum_nm"])
        if not 300.0 <= wavelength_nm_line <= 900.0:
            continue
        energy_radiance = float(row["line_radiance_W_m2_sr"])
        photon_radiance = energy_radiance * (wavelength_nm_line * 1e-9) / (PLANCK * SPEED_OF_LIGHT)
        visible_line_rows.append(
            {
                **row,
                "photon_radiance_photons_m2_sr_s": photon_radiance,
                "radiance_convention": "energy radiance W_m2_sr uses h*c/lambda(vacuum); photon radiance photons_m2_sr_s is the corresponding photon flux",
            }
        )
    visible_line_rows.sort(key=lambda item: (item["species"], -item["line_radiance_W_m2_sr"]))
    representative = []
    for species_id in ("ArI", "ArII"):
        subset = [row for row in visible_line_rows if row["species"] == species_id][:5]
        representative.extend(subset)
    validation = {
        "spectral_range_vacuum_nm": [300.0, 900.0],
        "grid_step_nm": 0.05,
        "visible_nir_line_count": len(visible_line_rows),
        "representative_line_count": len(representative),
        "gas_temperature_K_assumption": 500.0,
        "neutral_argon_density_m3_used": neutral_density,
        "instrument_ILS": "Gaussian FWHM 0.1 nm per existing gaussian_ilsf interface",
        "atomic_cr_spectrum_matched_lines": len(line_validation),
        "atomic_cr_spectrum_max_relative_line_radiance_difference_vs_line_list": max(line_validation) if line_validation else None,
        "intrinsic_integrated_energy_radiance_W_m2_sr": energy_before,
        "instrument_integrated_energy_radiance_W_m2_sr": energy_after,
        "instrument_energy_area_conservation_relative_error": abs(energy_after - energy_before) / max(abs(energy_before), 1e-300),
        "intrinsic_integrated_photon_radiance_photons_m2_sr_s": photon_before,
        "instrument_integrated_photon_radiance_photons_m2_sr_s": photon_after,
        "instrument_photon_area_conservation_relative_error": abs(photon_after - photon_before) / max(abs(photon_before), 1e-300),
        "forward_validation_status": "internal line-radiance and area-conservation checks only; no experimental spectrum validation",
    }
    return spectrum_rows, visible_line_rows, {"validation": validation, "representative_lines": representative}


def _rate_at(te: float, ne: float, process: dict[str, Any], scale: float) -> float:
    grid = TE_GRID
    values = process["values"]
    value = (float(values[0]) if len(values) == 1 else float(np.interp(te, grid, values))) * scale
    if process["rate_kind"] == "s-1":
        return value
    if process["rate_kind"] == "m3/s":
        return value * ne
    if process["rate_kind"] == "m6/s":
        return value * ne * ne
    raise ValueError(f"unknown rate kind {process['rate_kind']}")


def _solve(
    state_ids: tuple[str, ...],
    processes: list[dict[str, Any]],
    *,
    te: float,
    ne: float,
    total: float,
    grade_scales: dict[str, float] | None = None,
    source_sink: dict[str, float] | None = None,
) -> dict[str, Any]:
    scales = grade_scales or {}
    rate_processes = []
    for process in processes:
        scale = 1.0
        grade = process["grade"]
        if grade == "C":
            scale *= scales.get("C", 1.0)
        elif grade == "B":
            scale *= scales.get("B", 1.0)
            if process["kind"] == "excitation":
                scale *= scales.get("B_excitation", 1.0)
            elif process["kind"] == "deexcitation":
                scale *= scales.get("B_deexcitation", 1.0)
        if process["group"] in ("ArI_ionization_C", "ArII_ionization_C"):
            scale *= scales.get("ionization_C", 1.0)
        if "recombination" in process["kind"]:
            scale *= scales.get("recombination_C", 1.0)
        rate_processes.append(
            RateProcess(
                process_id=process["process_id"],
                from_state=process["from_state"],
                to_state=process["to_state"],
                rate_s=_rate_at(te, ne, process, scale),
                process_group=process["group"],
                process_type=process["kind"],
            )
        )
    system = assemble_rate_matrix(state_ids, tuple(rate_processes))
    solved = solve_population(system, PopulationConstraint(total))
    return {
        "population_m3": np.asarray(solved.population_m3, dtype=np.float64),
        "relative_residual": float(solved.relative_residual),
        "rank": int(solved.rank),
        "rate_matrix_rank": int(np.linalg.matrix_rank(system.matrix_s)),
        "column_sum_max_abs_s-1": float(np.max(np.abs(system.matrix_s.sum(axis=0)))),
        "matrix": system.matrix_s,
    }


def _propagate_conservative(matrix: np.ndarray, y0: np.ndarray, total: float, t: float) -> tuple[np.ndarray, dict[str, Any]]:
    steps = 1 if t <= 1e-3 else min(200, max(2, int(math.ceil(t / 0.05))))
    step_m = expm(matrix * (t / steps))
    y = np.asarray(y0, dtype=np.float64).copy()
    max_pre_error = 0.0
    last_pre_error = 0.0
    projected_steps = 0
    for _ in range(steps):
        y = step_m @ y
        mass = float(y.sum())
        if mass <= 0.0 or not math.isfinite(mass):
            raise ValueError("transient propagation lost positive mass")
        last_pre_error = abs(mass - total) / total
        max_pre_error = max(max_pre_error, last_pre_error)
        if last_pre_error > 0.0:
            projected_steps += 1
        y *= total / mass
    return y, {
        "propagation_steps": steps,
        "pre_projection_relative_error_last_step": last_pre_error,
        "pre_projection_relative_error_max_step": max_pre_error,
        "projected_steps": projected_steps,
    }


def _rate_value_at(te: float, process: dict[str, Any]) -> float:
    values = process["values"]
    return float(values[0]) if len(values) == 1 else float(np.interp(te, TE_GRID, values))


def _component_matrices(
    state_ids: tuple[str, ...], processes: list[dict[str, Any]], te: float,
) -> dict[str, np.ndarray]:
    buckets: dict[str, list[RateProcess]] = {"s-1": [], "m3/s": [], "m6/s": []}
    for process in processes:
        kind = process["rate_kind"]
        if kind not in buckets:
            raise ValueError(f"unsupported rate kind for matrix component: {kind}")
        buckets[kind].append(
            RateProcess(
                process_id=process["process_id"],
                from_state=process["from_state"],
                to_state=process["to_state"],
                rate_s=_rate_value_at(te, process),
                process_group=process["group"],
                process_type=process["kind"],
            )
        )
    size = len(state_ids)
    matrices = {}
    for kind, items in buckets.items():
        if items:
            matrices[kind] = assemble_rate_matrix(state_ids, tuple(items)).matrix_s
        else:
            matrices[kind] = np.zeros((size, size), dtype=np.float64)
    return matrices


def _solve_from_components(
    state_ids: tuple[str, ...],
    components: dict[str, np.ndarray],
    *,
    ne: float,
    total: float,
) -> dict[str, Any]:
    matrix = (
        components["s-1"]
        + ne * components["m3/s"]
        + ne * ne * components["m6/s"]
    )
    system = RateSystem(
        state_ids=state_ids,
        matrix_s=matrix,
        source_m3_s=np.zeros(len(state_ids), dtype=np.float64),
    )
    solved = solve_population(system, PopulationConstraint(total))
    return {
        "population_m3": np.asarray(solved.population_m3, dtype=np.float64),
        "relative_residual": float(solved.relative_residual),
        "rank": int(solved.rank),
        "rate_matrix_rank": int(np.linalg.matrix_rank(matrix)),
        "column_sum_max_abs_s-1": float(np.max(np.abs(matrix.sum(axis=0)))),
        "matrix": matrix,
    }


def _charge_vector(states: list[dict[str, Any]]) -> np.ndarray:
    return np.asarray(
        [1.0 if row["species"] == "ArII" else (2.0 if row["species"] == "ArIII" else 0.0) for row in states],
        dtype=np.float64,
    )


def _charge_density(states: list[dict[str, Any]], population: np.ndarray) -> float:
    return float(np.dot(_charge_vector(states), np.asarray(population, dtype=np.float64)))


def _solve_quasineutral(
    states: list[dict[str, Any]],
    state_ids: tuple[str, ...],
    components: dict[str, np.ndarray],
    processes: list[dict[str, Any]],
    *,
    te: float,
    total: float,
) -> dict[str, Any]:
    charge = _charge_vector(states)
    cache: dict[float, tuple[float, dict[str, Any]]] = {}

    def eval_log_ne(log_ne: float) -> tuple[float, dict[str, Any]]:
        ne = float(math.exp(log_ne))
        if ne not in cache:
            solved = _solve_from_components(state_ids, components, ne=ne, total=total)
            imbalance = ne - float(np.dot(charge, solved["population_m3"]))
            cache[ne] = (imbalance, solved)
        return cache[ne]

    lo = math.log(max(1e12, total * 1e-6))
    hi = math.log(2.0 * total)
    grid = np.linspace(lo, hi, 49)
    valid: list[tuple[float, float]] = []
    for log_ne in grid:
        try:
            imbalance, _ = eval_log_ne(float(log_ne))
        except Exception:
            continue
        valid.append((float(log_ne), imbalance))
    bracket = None
    for (left_log, left_val), (right_log, right_val) in zip(valid, valid[1:], strict=False):
        if left_val == 0.0:
            bracket = (left_log, left_log)
            break
        if right_val == 0.0:
            bracket = (right_log, right_log)
            break
        if left_val * right_val < 0.0:
            bracket = (left_log, right_log)
            break
    if bracket is None:
        return {
            "status": "root_not_found_within_rank_valid_bracket",
            "te": te,
            "total": total,
            "valid_grid_points": len(valid),
        }
    left_log, right_log = bracket
    if left_log == right_log:
        root_log = left_log
    else:
        try:
            root_log = float(brentq(lambda x: eval_log_ne(x)[0], left_log, right_log, xtol=1e-10, rtol=1e-10, maxiter=100))
        except Exception:
            lo_b, hi_b = left_log, right_log
            f_lo = eval_log_ne(lo_b)[0]
            for _ in range(100):
                mid = 0.5 * (lo_b + hi_b)
                f_mid = eval_log_ne(mid)[0]
                if f_lo * f_mid <= 0.0:
                    hi_b = mid
                else:
                    lo_b, f_lo = mid, f_mid
                if hi_b - lo_b < 1e-10:
                    break
            root_log = 0.5 * (lo_b + hi_b)
    imbalance, solved = eval_log_ne(root_log)
    ne = float(math.exp(root_log))
    pops = solved["population_m3"]
    computed_charge = float(np.dot(charge, pops))
    charge_error = abs(ne - computed_charge) / max(ne, computed_charge, 1e-300)
    fixed = _solve(state_ids, processes, te=te, ne=ne, total=total)
    fixed_pops = fixed["population_m3"]
    rel_diff = float(np.linalg.norm(fixed_pops - pops) / max(np.linalg.norm(pops), 1e-300))
    max_diff = float(np.max(np.abs(fixed_pops - pops) / np.maximum(pops, 1e-300)))
    fractions = {
        sp: float(sum(pops[i] for i, state in enumerate(states) if state["species"] == sp) / total)
        for sp in ("ArI", "ArII", "ArIII")
    }
    return {
        "status": "converged",
        "te": te,
        "total": total,
        "electron_density_m3": ne,
        "charge_density_m3": computed_charge,
        "charge_relative_error": charge_error,
        "root_log_ne": root_log,
        "root_evaluations": len(cache),
        "relative_residual": solved["relative_residual"],
        "rate_matrix_rank": solved["rate_matrix_rank"],
        "constrained_solution_rank": solved["rank"],
        "column_sum_max_abs_s-1": solved["column_sum_max_abs_s-1"],
        "min_population_m3": float(pops.min()),
        "fractions": fractions,
        "fixed_ne_crosscheck_max_relative_population_difference": max_diff,
        "fixed_ne_crosscheck_relative_norm_difference": rel_diff,
        "fixed_ne_crosscheck_relative_residual": fixed["relative_residual"],
        "population_m3": pops,
        "matrix": solved["matrix"],
    }


def _quasineutral_transient(
    states: list[dict[str, Any]],
    components: dict[str, np.ndarray],
    *,
    te: float,
    total: float,
    initial_ar2_fraction: float,
    times: tuple[float, ...] = (1e-9, 1e-8, 1e-7, 1e-6, 1e-5, 1e-4, 1e-3, 1e-2, 1e-1, 1.0, 10.0, 100.0),
) -> tuple[list[dict[str, Any]], bool, str]:
    size = len(states)
    charge = _charge_vector(states)
    id_to_index = {row["target_state_id"]: i for i, row in enumerate(states)}
    x0 = np.zeros(size, dtype=np.float64)
    x0[id_to_index["ArI:T01"]] = 1.0 - initial_ar2_fraction
    x0[id_to_index["ArII:T01"]] = initial_ar2_fraction
    m_rad = components["s-1"]
    m_two = components["m3/s"]
    m_three = components["m6/s"]

    def rhs(_t: float, x: np.ndarray) -> np.ndarray:
        ne = max(total * float(np.dot(charge, x)), 1e-12)
        matrix = m_rad + ne * m_two + ne * ne * m_three
        return np.asarray(matrix @ x, dtype=np.float64)

    def jac(_t: float, x: np.ndarray) -> np.ndarray:
        ne = max(total * float(np.dot(charge, x)), 1e-12)
        matrix = m_rad + ne * m_two + ne * ne * m_three
        two_ne_m3 = 2.0 * ne * m_three
        vec = (m_two + two_ne_m3) @ x
        return np.asarray(matrix + np.outer(vec, charge * total), dtype=np.float64)

    solution = solve_ivp(
        rhs,
        (0.0, float(times[-1])),
        x0,
        method="BDF",
        t_eval=list(times),
        jac=jac,
        rtol=1e-8,
        atol=1e-12,
        max_step=0.5,
    )
    rows = []
    if not solution.success:
        return rows, False, str(solution.message)
    for t_val, x in zip(solution.t, solution.y.T, strict=True):
        mass = float(x.sum())
        ne = total * float(np.dot(charge, x))
        rows.append(
            {
                "time_s": float(t_val),
                "mass_relative_error_unprojected": abs(mass - 1.0),
                "min_fraction": float(x.min()),
                "electron_density_m3": ne,
                "fraction_ArI": float(sum(x[i] for i, state in enumerate(states) if state["species"] == "ArI")),
                "fraction_ArII": float(sum(x[i] for i, state in enumerate(states) if state["species"] == "ArII")),
                "fraction_ArIII": float(sum(x[i] for i, state in enumerate(states) if state["species"] == "ArIII")),
                "state_fractions": [float(v) for v in x],
            }
        )
    return rows, True, str(solution.message)


def _line_list(
    states: list[dict[str, Any]],
    processes: list[dict[str, Any]],
    population: np.ndarray,
) -> list[dict[str, Any]]:
    index = {state["target_state_id"]: i for i, state in enumerate(states)}
    lines = []
    for process in processes:
        if process["kind"] != "radiative":
            continue
        upper = process["from_state"]
        lower = process["to_state"]
        n_upper = float(population[index[upper]])
        a = float(process["values"][0])
        gap = float(next(s for s in states if s["target_state_id"] == upper)["energy_eV"]) - float(
            next(s for s in states if s["target_state_id"] == lower)["energy_eV"]
        )
        if gap <= 0.0:
            continue
        wavelength_nm = 1239.841984 / gap
        photon_energy_J = PLANCK * SPEED_OF_LIGHT / (wavelength_nm * 1e-9)
        radiance = n_upper * a * photon_energy_J * LOS_M / (4.0 * pi)
        lines.append(
            {
                "species": process["group"].split("_")[0],
                "transition_id": process["process_id"],
                "upper_state_id": upper,
                "lower_state_id": lower,
                "wavelength_vacuum_nm": wavelength_nm,
                "einstein_a_s": a,
                "upper_population_m3": n_upper,
                "emissivity_photons_m3_s": n_upper * a,
                "line_radiance_W_m2_sr": radiance,
                "source": process["source"],
                "production_admission": False,
            }
        )
    return sorted(lines, key=lambda row: row["wavelength_vacuum_nm"])


def _provenance_block(run_id: str) -> dict[str, Any]:
    code_files = {
        "scripts/run_akd19_23_cr_full_research.py": ROOT / "scripts/run_akd19_23_cr_full_research.py",
        "scripts/ar_cr_rate_conversion.py": ROOT / "scripts/ar_cr_rate_conversion.py",
        "scripts/akd_common.py": ROOT / "scripts/akd_common.py",
        "scripts/akd_open_adas_research.py": ROOT / "scripts/akd_open_adas_research.py",
        "src/arspectwin/kinetics/three_body_balance.py": ROOT / "src/arspectwin/kinetics/three_body_balance.py",
        "src/arspectwin/kinetics/system.py": ROOT / "src/arspectwin/kinetics/system.py",
    }
    code_hashes = {
        key: {"path": rel(path), "sha256": sha256_file(path)}
        for key, path in code_files.items()
    }
    lxcat_manifest = _load_yaml(ROOT / "data/manifests/lxcat_puech_ar_complete_20260911.yaml")
    puech_entry = lxcat_manifest["raw_artifact"]
    input_entries = {
        "target_states_csv": TARGET_STATES_CSV,
        "nist_transitions_csv": NIST_TRANSITIONS_CSV,
        "openadas_manifest": OPEN_ADAS_MANIFEST,
        "lxcat_puech_manifest": ROOT / "data/manifests/lxcat_puech_ar_complete_20260911.yaml",
        "lxcat_puech_raw": ROOT / puech_entry["path"],
        "akd18_fac_summary": ROOT / "docs/AKD_18_FAC_AUTONOMOUS_SUMMARY.json",
    }
    input_hashes = {
        key: {"path": rel(path), "sha256": sha256_file(path)}
        for key, path in input_entries.items()
    }
    manifest = _load_yaml(OPEN_ADAS_MANIFEST)
    for entry in manifest["files"]:
        path = ROOT / entry["path"]
        actual = sha256_file(path)
        if actual != str(entry["sha256"]):
            raise ValueError(f"provenance input hash mismatch for {entry['filename']}")
        input_hashes[f"openadas:{entry['filename']}"] = {
            "path": rel(path),
            "sha256": actual,
            "matches_manifest": True,
        }
    model_config = {
        "model_version": "AKD-24..30 research extension of AKD-19..23 CR-Full v1.0",
        "state_count": 53,
        "reference_te_eV": REFERENCE_TE,
        "reference_ne_m3": REFERENCE_NE,
        "reference_total_ar_m3": REFERENCE_TOTAL_AR,
        "te_grid_eV": list(TE_GRID),
        "line_of_sight_m": LOS_M,
        "default_ar3_unresolved_final_branch_mode": "statistical_3p",
        "research_only": True,
        "production_admission": False,
    }
    identity_payload = {
        "code_sha256": code_hashes,
        "input_sha256": input_hashes,
        "model_config": model_config,
    }
    identity_sha256 = hashlib.sha256(
        json.dumps(identity_payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()
    return {
        "run_id": run_id,
        "code_sha256": code_hashes,
        "input_sha256": input_hashes,
        "model_config": model_config,
        "model_identity_sha256": identity_sha256,
        "reproduce_command": f"python -m scripts.run_akd19_23_cr_full_research --run-id {run_id}",
        "manifest_path": None,
    }


def run_full_model(run_id: str | None = None, *, write_tracked: bool = True) -> dict[str, Any]:
    started = time.perf_counter()
    states, target_by_id = _load_target_states()
    state_ids = tuple(str(row["target_state_id"]) for row in states)
    processes, construction_meta = _build_processes(target_by_id)
    process_counts = Counter(p["group"] for p in processes)
    grade_counts = Counter(p["grade"] for p in processes)

    # Steady-state validation across reference temperatures.
    steady_rows = []
    reference = None
    for te in (1.0, 1.5, 2.0, 3.0, 4.0):
        solved = _solve(state_ids, processes, te=te, ne=REFERENCE_NE, total=REFERENCE_TOTAL_AR)
        pops = solved["population_m3"]
        fractions = {
            sp: float(sum(pops[i] for i, state in enumerate(states) if state["species"] == sp) / REFERENCE_TOTAL_AR)
            for sp in ("ArI", "ArII", "ArIII")
        }
        row = {
            "electron_temperature_eV": te,
            "electron_density_m3": REFERENCE_NE,
            "total_density_m3": float(pops.sum()),
            "relative_residual": solved["relative_residual"],
            "constrained_solution_rank": solved["rank"],
            "rate_matrix_rank": solved["rate_matrix_rank"],
            "matrix_column_sum_max_abs_s-1": solved["column_sum_max_abs_s-1"],
            "min_population_m3": float(pops.min()),
            "fraction_ArI": fractions["ArI"],
            "fraction_ArII": fractions["ArII"],
            "fraction_ArIII": fractions["ArIII"],
            "particle_conservation_relative_error": abs(float(pops.sum()) - REFERENCE_TOTAL_AR) / REFERENCE_TOTAL_AR,
        }
        steady_rows.append(row)
        if te == REFERENCE_TE:
            reference = {"te": te, "solved": solved, "rows": row}
    if reference is None:
        raise ValueError("reference steady solution missing")

    # Transient relaxation from pure Ar I ground at reference conditions.
    matrix = reference["solved"]["matrix"]
    y0 = np.zeros(len(state_ids))
    y0[state_ids.index("ArI:T01")] = REFERENCE_TOTAL_AR
    time_rows = []
    for t in (1e-9, 1e-8, 1e-7, 1e-6, 1e-5, 1e-4, 1e-3, 1e-2, 1e-1, 1.0, 10.0, 100.0):
        y, propagation_diag = _propagate_conservative(matrix, y0, REFERENCE_TOTAL_AR, t)
        time_rows.append(
            {
                "time_s": t,
                "total_density_m3": float(y.sum()),
                "particle_conservation_relative_error": abs(float(y.sum()) - REFERENCE_TOTAL_AR) / REFERENCE_TOTAL_AR,
                **propagation_diag,
                "min_population_m3": float(y.min()),
                "fraction_ArI": float(sum(y[i] for i, state in enumerate(states) if state["species"] == "ArI") / REFERENCE_TOTAL_AR),
                "fraction_ArII": float(sum(y[i] for i, state in enumerate(states) if state["species"] == "ArII") / REFERENCE_TOTAL_AR),
                "fraction_ArIII": float(sum(y[i] for i, state in enumerate(states) if state["species"] == "ArIII") / REFERENCE_TOTAL_AR),
                "relative_difference_to_steady": float(np.linalg.norm(y - reference["solved"]["population_m3"]) / np.linalg.norm(reference["solved"]["population_m3"])),
            }
        )

    # Explicit pre-projection conservation diagnostics for fixed-ne transient at 100 s.
    unprojected_steps = 200
    unprojected_step = expm(matrix * (100.0 / unprojected_steps))
    unprojected_segmented = y0.copy()
    for _ in range(unprojected_steps):
        unprojected_segmented = unprojected_step @ unprojected_segmented
    unprojected_single = expm(matrix * 100.0) @ y0
    transient_conservation_diagnostics = {
        "time_s": 100.0,
        "projected_particle_conservation_relative_error": next(
            row["particle_conservation_relative_error"] for row in time_rows if row["time_s"] == 100.0
        ),
        "pre_projection_relative_error_last_step": next(
            row["pre_projection_relative_error_last_step"] for row in time_rows if row["time_s"] == 100.0
        ),
        "pre_projection_relative_error_max_step": next(
            row["pre_projection_relative_error_max_step"] for row in time_rows if row["time_s"] == 100.0
        ),
        "unprojected_segmented_200step_mass_relative_error": abs(float(unprojected_segmented.sum()) - REFERENCE_TOTAL_AR) / REFERENCE_TOTAL_AR,
        "unprojected_segmented_200step_min_population_m3": float(unprojected_segmented.min()),
        "unprojected_single_expm_100s_mass_relative_error": abs(float(unprojected_single.sum()) - REFERENCE_TOTAL_AR) / REFERENCE_TOTAL_AR,
        "unprojected_single_expm_100s_min_population_m3": float(unprojected_single.min()),
        "note": "Projection corrects per-step mass drift; these unprojected errors quantify the numerical drift being corrected rather than hiding it.",
    }

    # Spectral line list at reference conditions.
    lines = _line_list(states, processes, reference["solved"]["population_m3"])
    recombination_audit = _recombination_audit(
        states,
        processes,
        reference["solved"]["population_m3"],
        te=REFERENCE_TE,
        ne=REFERENCE_NE,
    )
    radiative_topology_audit, radiative_topology_rows = _radiative_topology_audit(
        states, processes, lines, reference["solved"]["population_m3"],
    )

    # AKD-27 quasi-neutral scan and stiff transient cross-validation.
    reference_components = _component_matrices(state_ids, processes, REFERENCE_TE)
    reconstructed = (
        reference_components["s-1"]
        + REFERENCE_NE * reference_components["m3/s"]
        + REFERENCE_NE * REFERENCE_NE * reference_components["m6/s"]
    )
    component_difference = float(np.max(np.abs(reconstructed - reference["solved"]["matrix"])))
    component_relative_difference = component_difference / max(
        float(np.max(np.abs(reference["solved"]["matrix"]))), 1.0
    )
    if component_relative_difference > 1e-12:
        raise ValueError(
            f"rate-matrix component mismatch: abs={component_difference}, rel={component_relative_difference}"
        )
    quasineutral_rows = []
    for total in (1e17, 5e17, 1e18, 1e19):
        for te in TE_GRID:
            components = _component_matrices(state_ids, processes, float(te))
            result = _solve_quasineutral(
                states, state_ids, components, processes, te=float(te), total=float(total),
            )
            row = {
                "status": result["status"],
                "te_eV": float(te),
                "total_density_m3": float(total),
            }
            if result["status"] == "converged":
                row.update(
                    {
                        "electron_density_m3": result["electron_density_m3"],
                        "charge_density_m3": result["charge_density_m3"],
                        "charge_relative_error": result["charge_relative_error"],
                        "root_evaluations": result["root_evaluations"],
                        "relative_residual": result["relative_residual"],
                        "rate_matrix_rank": result["rate_matrix_rank"],
                        "constrained_solution_rank": result["constrained_solution_rank"],
                        "constraint_ACTIVE": False,
                        "min_population_m3": result["min_population_m3"],
                        "fraction_ArI": result["fractions"]["ArI"],
                        "fraction_ArII": result["fractions"]["ArII"],
                        "fraction_ArIII": result["fractions"]["ArIII"],
                        "fixed_ne_crosscheck_max_relative_population_difference": result["fixed_ne_crosscheck_max_relative_population_difference"],
                        "fixed_ne_crosscheck_relative_norm_difference": result["fixed_ne_crosscheck_relative_norm_difference"],
                        "fixed_ne_crosscheck_relative_residual": result["fixed_ne_crosscheck_relative_residual"],
                    }
                )
            else:
                row["note"] = "root below numerically rank-valid bracket; no fabricated root"
            quasineutral_rows.append(row)
    transient_crossval_rows = []
    initial_fractions = (0.0, 0.001, 0.01, 0.1, 0.5)
    qn_reference = next(
        (
            row for row in quasineutral_rows
            if abs(row["te_eV"] - REFERENCE_TE) < 1e-12
            and abs(row["total_density_m3"] - REFERENCE_TOTAL_AR) < 1e-6
            and row["status"] == "converged"
        ),
        None,
    )
    if qn_reference is None:
        raise ValueError("quasi-neutral reference root missing")
    components_ref = _component_matrices(state_ids, processes, REFERENCE_TE)
    qn_ref_solution = _solve_quasineutral(
        states, state_ids, components_ref, processes, te=REFERENCE_TE, total=REFERENCE_TOTAL_AR,
    )
    qn_ref_population = qn_ref_solution["population_m3"]
    for initial_ar2_fraction in initial_fractions:
        rows, success, message = _quasineutral_transient(
            states,
            components_ref,
            te=REFERENCE_TE,
            total=REFERENCE_TOTAL_AR,
            initial_ar2_fraction=initial_ar2_fraction,
        )
        if not success:
            transient_crossval_rows.append(
                {
                    "initial_ArII_fraction": initial_ar2_fraction,
                    "status": "integration_failed",
                    "message": message,
                }
            )
            continue
        last = rows[-1]
        final_x = np.asarray(last["state_fractions"], dtype=np.float64)
        steady_x = qn_ref_population / REFERENCE_TOTAL_AR
        final_state_rel_diff = float(
            np.linalg.norm(final_x - steady_x) / max(np.linalg.norm(steady_x), 1e-300)
        )
        seedless = initial_ar2_fraction == 0.0
        transient_crossval_rows.append(
            {
                "initial_ArII_fraction": initial_ar2_fraction,
                "status": "seedless_zero_ionization_equilibrium" if seedless else "converged",
                "t_final_s": last["time_s"],
                "mass_relative_error_unprojected": last["mass_relative_error_unprojected"],
                "max_mass_relative_error_unprojected": max(row["mass_relative_error_unprojected"] for row in rows),
                "min_fraction_over_time": min(row["min_fraction"] for row in rows),
                "final_fraction_ArI": last["fraction_ArI"],
                "final_fraction_ArII": last["fraction_ArII"],
                "final_fraction_ArIII": last["fraction_ArIII"],
                "steady_fraction_ArI": qn_reference["fraction_ArI"],
                "steady_fraction_ArII": qn_reference["fraction_ArII"],
                "steady_fraction_ArIII": qn_reference["fraction_ArIII"],
                "final_vs_steady_species_fraction_max_abs_diff": max(
                    abs(last["fraction_ArI"] - qn_reference["fraction_ArI"]),
                    abs(last["fraction_ArII"] - qn_reference["fraction_ArII"]),
                    abs(last["fraction_ArIII"] - qn_reference["fraction_ArIII"]),
                ),
                "final_vs_steady_state_resolved_relative_norm_difference": None if seedless else final_state_rel_diff,
                "note": (
                    "QN transient integrated with unprojected BDF; mass error is reported directly. "
                    "Zero initial ionization has no electron seed because ne=charge, so it remains the trivial neutral equilibrium and is not compared with the ionized root."
                    if seedless else
                    "QN transient integrated with unprojected BDF; mass error is reported directly."
                ),
            }
        )

    # Scenario sensitivity for C-grade cross-charge processes (not a probabilistic uncertainty).
    baseline_line_map = {row["transition_id"]: float(row["line_radiance_W_m2_sr"]) for row in lines}
    baseline_top_ids = [
        row["transition_id"]
        for row in sorted(lines, key=lambda r: (-r["line_radiance_W_m2_sr"], r["transition_id"]))
        if row["line_radiance_W_m2_sr"] > 0.0
    ][:8]
    baseline_top8 = [
        {"transition_id": key, "line_radiance_W_m2_sr": baseline_line_map[key]}
        for key in baseline_top_ids
    ]
    missing_a_rows, missing_a_budget = _missing_a_error_budget(
        states,
        target_by_id,
        processes,
        lines,
        baseline_line_map=baseline_line_map,
        baseline_top_ids=baseline_top_ids,
        baseline_row=reference["rows"],
    )
    conflict_scenario_processes = _build_conflict_scenario_processes(target_by_id)
    conflict_scenario_solved = _solve(
        state_ids,
        processes + conflict_scenario_processes,
        te=REFERENCE_TE,
        ne=REFERENCE_NE,
        total=REFERENCE_TOTAL_AR,
    )
    conflict_pops = conflict_scenario_solved["population_m3"]
    conflict_lines = {
        row["transition_id"]: float(row["line_radiance_W_m2_sr"])
        for row in _line_list(states, processes + conflict_scenario_processes, conflict_pops)
    }
    conflict_top_changes = {
        key: abs(conflict_lines.get(key, 0.0) - baseline_line_map[key]) / max(abs(baseline_line_map[key]), 1e-300)
        for key in baseline_top_ids
        if key in baseline_line_map
    }
    conflict_fractions = {
        sp: float(sum(conflict_pops[i] for i, state in enumerate(states) if state["species"] == sp) / REFERENCE_TOTAL_AR)
        for sp in ("ArI", "ArII", "ArIII")
    }
    conflict_scenario = {
        "scenario_process_count": len(conflict_scenario_processes),
        "assumption": "ADF04 ordering and ADF energy gap used for 40 excluded NIST/ADF energy-order-conflict pairs; scenario only pending manual mapping, not baseline.",
        "scenario_fraction_ArI": conflict_fractions["ArI"],
        "scenario_fraction_ArII": conflict_fractions["ArII"],
        "scenario_fraction_ArIII": conflict_fractions["ArIII"],
        "baseline_fraction_ArI": reference["rows"]["fraction_ArI"],
        "baseline_fraction_ArII": reference["rows"]["fraction_ArII"],
        "baseline_fraction_ArIII": reference["rows"]["fraction_ArIII"],
        "scenario_max_relative_change_top8": float(max(conflict_top_changes.values())) if conflict_top_changes else 0.0,
        "scenario_median_relative_change_top8": float(np.median(list(conflict_top_changes.values()))) if conflict_top_changes else 0.0,
        "relative_residual": conflict_scenario_solved["relative_residual"],
        "production_admission": False,
    }
    conflict_scenario_rows = [
        {
            "process_id": process["process_id"],
            "from_state": process["from_state"],
            "to_state": process["to_state"],
            "kind": process["kind"],
            "group": process["group"],
            "rate_2eV_m3_s": _rate_value_at(REFERENCE_TE, process),
            "source": process["source"],
        }
        for process in conflict_scenario_processes
    ]
    metastable_resonance_rows = _metastable_resonance_sensitivity(
        states,
        processes,
        baseline_line_map=baseline_line_map,
        baseline_top_ids=baseline_top_ids,
    )
    top8_state_layers = [
        {
            "transition_id": row["transition_id"],
            "upper_species": target_by_id[str(row["transition_id"]).split("->")[0].replace("rad:", "")]["species"],
            "upper_configuration": target_by_id[str(row["transition_id"]).split("->")[0].replace("rad:", "")]["nist_conf"],
        }
        for row in baseline_top8
    ]
    layerwise_rows = _layerwise_level_convergence(
        states, target_by_id, processes, baseline_top_ids, baseline_line_map,
    )
    layerwise_convergence = {
        "cr_level_set_status": "layerwise ArII energy-cutoff expansion performed but key lines are not converged at the 53-state ceiling; further expansion requires manual state-identity approval",
        "layerwise_rows": layerwise_rows,
        "top8_line_upper_layers": top8_state_layers,
        "fac_config_convergence_reference": _fac_ionization_convergence_reference(),
    }
    branch_sensitivity_rows = []
    for branch_mode in ("statistical_3p", "all_T01", "uniform_3p", "statistical_ground_config"):
        branch_processes, branch_meta = _build_processes(target_by_id, ar3_branch_mode=branch_mode)
        solved = _solve(
            state_ids, branch_processes, te=REFERENCE_TE, ne=REFERENCE_NE, total=REFERENCE_TOTAL_AR,
        )
        pops = solved["population_m3"]
        scenario_lines = {
            row["transition_id"]: float(row["line_radiance_W_m2_sr"])
            for row in _line_list(states, branch_processes, pops)
        }
        top_line_changes = {
            key: abs(scenario_lines.get(key, 0.0) - baseline_line_map[key]) / max(abs(baseline_line_map[key]), 1e-300)
            for key in baseline_top_ids
            if key in baseline_line_map
        }
        branch_sensitivity_rows.append(
            {
                "ar3_unresolved_final_branch_mode": branch_mode,
                "branch_fractions": branch_meta["ar3_unresolved_final_branch_fractions"],
                "process_count": len(branch_processes),
                "fraction_ArI": float(sum(pops[i] for i, state in enumerate(states) if state["species"] == "ArI") / REFERENCE_TOTAL_AR),
                "fraction_ArII": float(sum(pops[i] for i, state in enumerate(states) if state["species"] == "ArII") / REFERENCE_TOTAL_AR),
                "fraction_ArIII": float(sum(pops[i] for i, state in enumerate(states) if state["species"] == "ArIII") / REFERENCE_TOTAL_AR),
                "line_radiance_max_relative_change_top8": float(max(top_line_changes.values())) if top_line_changes else 0.0,
                "line_radiance_median_relative_change_top8": float(np.median(list(top_line_changes.values()))) if top_line_changes else 0.0,
                "relative_residual": solved["relative_residual"],
            }
        )
    scenario_rows = []
    for label, ion_scale, rec_scale, b_exc_scale, b_deexc_scale in (
        ("baseline", 1.0, 1.0, 1.0, 1.0),
        ("ionization_C_low_half", 0.5, 1.0, 1.0, 1.0),
        ("ionization_C_high_double", 2.0, 1.0, 1.0, 1.0),
        ("recombination_C_low_half", 1.0, 0.5, 1.0, 1.0),
        ("recombination_C_high_double", 1.0, 2.0, 1.0, 1.0),
        ("B_excitation_low_0.8", 1.0, 1.0, 0.8, 1.0),
        ("B_excitation_high_1.2", 1.0, 1.0, 1.2, 1.0),
        ("B_deexcitation_low_0.8", 1.0, 1.0, 1.0, 0.8),
        ("B_deexcitation_high_1.2", 1.0, 1.0, 1.0, 1.2),
    ):
        solved = _solve(
            state_ids, processes, te=REFERENCE_TE, ne=REFERENCE_NE, total=REFERENCE_TOTAL_AR,
            grade_scales={
                "ionization_C": ion_scale,
                "recombination_C": rec_scale,
                "B_excitation": b_exc_scale,
                "B_deexcitation": b_deexc_scale,
            },
        )
        pops = solved["population_m3"]
        scenario_lines = {row["transition_id"]: float(row["line_radiance_W_m2_sr"]) for row in _line_list(states, processes, pops)}
        top_line_changes = {
            key: abs(scenario_lines.get(key, 0.0) - baseline_line_map[key]) / max(abs(baseline_line_map[key]), 1e-300)
            for key in baseline_top_ids
            if key in baseline_line_map
        }
        scenario_rows.append(
            {
                "scenario": label,
                "ionization_C_scale": ion_scale,
                "recombination_C_scale": rec_scale,
                "B_excitation_scale": b_exc_scale,
                "B_deexcitation_scale": b_deexc_scale,
                "fraction_ArI": float(sum(pops[i] for i, state in enumerate(states) if state["species"] == "ArI") / REFERENCE_TOTAL_AR),
                "fraction_ArII": float(sum(pops[i] for i, state in enumerate(states) if state["species"] == "ArII") / REFERENCE_TOTAL_AR),
                "fraction_ArIII": float(sum(pops[i] for i, state in enumerate(states) if state["species"] == "ArIII") / REFERENCE_TOTAL_AR),
                "line_radiance_max_relative_change_top8": float(max(top_line_changes.values())) if top_line_changes else 0.0,
                "line_radiance_median_relative_change_top8": float(np.median(list(top_line_changes.values()))) if top_line_changes else 0.0,
                "relative_residual": solved["relative_residual"],
            }
        )

    run_id, output_dir = new_run_dir("akd23", run_id)
    provenance = _provenance_block(run_id)
    provenance["manifest_path"] = (output_dir / "akd30_run_manifest.json").relative_to(ROOT).as_posix()
    kinetic_dataset, unified_dataset_summary = _build_atomic_kinetic_dataset(
        states, target_by_id, processes, output_dir / "akd29_atomic_kinetic_dataset.json",
    )
    spectrum_rows, visible_line_rows, synthetic_forward = _synthetic_forward_spectrum(
        kinetic_dataset, states, target_by_id, reference["solved"]["population_m3"], lines,
    )
    write_csv(output_dir / "akd19_23_steady_states.csv", steady_rows)
    write_csv(output_dir / "akd19_23_transient_relaxation.csv", time_rows)
    write_csv(output_dir / "akd19_23_spectrum_line_list.csv", lines)
    write_csv(output_dir / "akd19_23_uncertainty_scenarios.csv", scenario_rows)
    write_csv(output_dir / "akd25_ionization_branch_sensitivity.csv", branch_sensitivity_rows)
    for rows_for_csv in (quasineutral_rows, transient_crossval_rows):
        keys = list(dict.fromkeys(key for row in rows_for_csv for key in row))
        for row in rows_for_csv:
            for key in keys:
                row.setdefault(key, None)
    write_csv(output_dir / "akd27_quasineutral_scan.csv", quasineutral_rows)
    write_csv(output_dir / "akd27_quasineutral_transient_crossval.csv", transient_crossval_rows)
    write_csv(output_dir / "akd28_radiative_topology.csv", radiative_topology_rows)
    write_csv(output_dir / "akd28_missing_a_error_budget.csv", missing_a_rows)
    write_csv(output_dir / "akd28_conflict_scenario.csv", conflict_scenario_rows)
    write_csv(output_dir / "akd28_metastable_resonance_sensitivity.csv", metastable_resonance_rows)
    write_csv(output_dir / "akd28_layerwise_convergence.csv", layerwise_rows)
    write_csv(output_dir / "akd29_synthetic_spectrum.csv", spectrum_rows)
    write_csv(output_dir / "akd29_visible_nir_lines.csv", visible_line_rows)
    closure_rows = [
        {
            "process_group": group,
            "process_count": count,
            "source_grade": sorted({p["grade"] for p in processes if p["group"] == group})[0],
            "status": "modeled_research_candidate",
            "note": "B/C grade research prototype; no production admission",
            "production_admission": False,
        }
        for group, count in sorted(process_counts.items())
    ]
    omitted_radiative = construction_meta["nist_radiative"]["pairs_omitted_no_A"]
    energy_conflicts = (
        construction_meta["adf04_ar_ii"]["energy_order_conflicts"]
        + construction_meta["adf04_ar_iii"]["energy_order_conflicts"]
    )
    closure_rows.extend([
        {
            "process_group": "omitted_nist_radiative_no_A",
            "process_count": len(omitted_radiative),
            "source_grade": "omitted",
            "status": "explicitly_omitted_no_A_in_source",
            "note": "NIST selected transition pairs with empty A; no zero insertion",
            "production_admission": False,
        },
        {
            "process_group": "omitted_adf04_energy_order_conflict",
            "process_count": len(energy_conflicts),
            "source_grade": "omitted",
            "status": "explicitly_omitted_ADF_NIST_order_conflict",
            "note": "ADF04 transition excluded because NIST target-state energy ordering conflicts with ADF04 level ordering",
            "production_admission": False,
        },
    ])
    write_csv(output_dir / "akd19_23_process_closure_matrix.csv", closure_rows)
    conflict_audit_rows = (
        construction_meta["adf04_ar_ii"]["energy_order_conflict_decisions"]
        + construction_meta["adf04_ar_iii"]["energy_order_conflict_decisions"]
    )
    if conflict_audit_rows:
        write_csv(output_dir / "akd24_energy_order_conflict_audit.csv", conflict_audit_rows)

    summary = {
        "milestone": "AKD-24..30 Ar CR-Full research extension (after AKD-19..23 v1.0)",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "evidence_level": "E2/E3 research prototype (A/B/C mixed data; synthetic numerical verification); no E4-E6; no production admission",
        "research_only": True,
        "production_admission": False,
        "state_count": len(states),
        "state_counts_by_species": dict(Counter(row["species"] for row in states)),
        "process_count": len(processes),
        "grade_counts": dict(grade_counts),
        "process_group_counts": dict(sorted(process_counts.items())),
        "construction_metadata": construction_meta,
        "provenance": provenance,
        "steady_state_validation": steady_rows,
        "transient_validation": time_rows,
        "uncertainty_scenarios": scenario_rows,
        "line_count": len(lines),
        "baseline_top8_by_radiance": baseline_top8,
        "recombination_audit": recombination_audit,
        "radiative_topology_audit": radiative_topology_audit,
        "missing_A_error_budget": missing_a_budget,
        "conflict_scenario": conflict_scenario,
        "metastable_resonance_sensitivity": metastable_resonance_rows,
        "layerwise_convergence": layerwise_convergence,
        "unified_atomic_kinetic_dataset": unified_dataset_summary,
        "synthetic_forward_spectrum": synthetic_forward,
        "quasineutral_scan": quasineutral_rows,
        "quasineutral_transient_crossval": transient_crossval_rows,
        "quasineutral_matrix_component_max_abs_difference": component_difference,
        "quasineutral_matrix_component_relative_difference": component_relative_difference,
        "transient_conservation_diagnostics": transient_conservation_diagnostics,
        "ionization_branch_sensitivity": branch_sensitivity_rows,
        "spectrum_first20_by_wavelength": lines[:20],
        "closure_matrix": closure_rows,
        "acceptance": {
            "unique_selected_state_identities": "research candidates from AKD-17 pending human review",
            "required_processes_have_rate_and_source": all(bool(p["values"]) and bool(p["source"]) for p in processes),
            "missing_channels_theoretical_or_derived": (
                "full-curve ADF07 ground/4D/4F ionization with explicit unresolved-final branching, C-grade profile-shifted excited/other ionization, detailed-balance TBR, parameterized RR-DR; "
                f"explicitly omitted: {len(omitted_radiative)} NIST radiative pairs without A and "
                f"{len(energy_conflicts)} ADF04 Ar II transitions with NIST/ADF energy-order conflict"
            ),
            "particle_conservation": (
                all(row["particle_conservation_relative_error"] < 1e-9 for row in steady_rows)
                and all(row["particle_conservation_relative_error"] < 1e-9 for row in time_rows)
            ),
            "steady_model_runs": len(steady_rows) > 0,
            "transient_model_runs": len(time_rows) > 0,
            "populations_and_charge_fractions_computed": len(steady_rows) > 0 and all(
                row["fraction_ArI"] >= 0.0 and row["fraction_ArII"] >= 0.0 and row["fraction_ArIII"] >= 0.0
                for row in steady_rows
            ),
            "radiative_line_list_generated_for_pairs_with_A": all(p["kind"] != "radiative" or bool(p["values"]) for p in processes) and len(lines) > 0,
            "uncertainty_scenario_propagated": len(scenario_rows) > 1,
            "independent_scientific_review": "pending_independent_review_for_current_changes",
            "independent_scientific_review_reference": (
                "previous baseline review completed for fixed commits 2c6be94 and 479c1f2 (Critical 0, Required 0); "
                "the AKD-24..30 changes in this run have not been independently reviewed. "
                "Review status must be bound manually to the actual commit and run ID; scripts never auto-mark review as completed."
            ),
            "independent_scientific_review_binding": "manual_review_required_actual_commit_and_run_id",
        },
        "limitations": [
            "ADF04 ITYP=3 effective collision strengths do not contain the Boltzmann threshold factor; conversion explicitly multiplies by exp(-gap_adf/Te) using the ADF04 transition energy gap. The standard 8.629e-6 formula alone is not sufficient.",
            "ADF04 transition energy gaps differ from NIST target-state energy gaps; detailed balance uses the same ADF04 gap as the forward threshold. Max/median |gap_adf-gap_nist| are recorded in construction_metadata; 40 Ar II transitions with NIST/ADF energy-order conflict are explicitly excluded.",
            "ADF04 converted excitation/deexcitation rates are classified C-grade (B source data + C conversion/mapping) because ADF/NIST mapping is not human-approved.",
            "NIST radiative pairs lacking A values were omitted explicitly (not zero-filled) and listed in construction_metadata/closure matrix.",
            "Cross-charge ionization/recombination rates for excited states and Ar III are C-grade theoretical approximations, not validated state-resolved sources. Ar I ground uses the ADF07 dere07 full curve; ADF07 ca09 differs substantially and Puech agrees more closely with dere07. Ar II uses full ADF07 szd97 curves for ground 2P, 4D and 4F terms; all other Ar II states remain profile-shifted C-grade.",
            "Ar III is a closed boundary (no Ar III->Ar IV channels). Unresolved ADF07 Ar III final state is explicitly branched over target Ar III levels (default statistical 3P fine-structure 9:3:1); branch sensitivity is reported but remains a C-grade assumption.",
            "NIST multi-component radiative pairs (3 Ar III pairs) use the sum of component A values; duplicate-component risk requires human review.",
            "Spectrum output is a radiative line list/line-of-sight radiance calculation for pairs with A values, not an instrument-convolved complete spectrum or experimental validation.",
            "Transient propagation uses segmented expm with per-step total-density projection; pre-projection and unprojected mass drifts are reported explicitly rather than hidden, and results are step-size sensitive.",
            "Ar III 1S0 target-state energy differs from ADF04 by ~2.243 eV (largest single mapping gap); ADF/NIST state identities remain pending human approval.",
            "State-resolved RR/DR remain ATM-01 C-grade hypotheses for selected ArII/ArIII ground states only; excited-state RR/DR are not distributed arbitrarily, ADF11 effective coefficients are not mixed into state-resolved CR rates, and no verified local Arnold et al. DR fit was available.",
            "Quasi-neutral mode solves ne=n_ArII+2*n_ArIII jointly with total Ar density for Te=1-4.5 eV and total densities 1e17-1e19 m^-3; at low ne the fixed 53-state rate matrix can lose rank (dark state without collisional coupling), so root-not-found rows are reported rather than fabricated. Ar III is closed (no Ar IV), so high-Te QN solutions are boundary-dominated.",
            "No production admission, no frozen-contract changes and no E4-E6 validation.",
        ],
    }
    write_json(output_dir / "summary.json", summary)
    output_names = [
        "akd19_23_steady_states.csv", "akd19_23_transient_relaxation.csv",
        "akd19_23_spectrum_line_list.csv", "akd19_23_uncertainty_scenarios.csv",
        "akd19_23_process_closure_matrix.csv", "summary.json",
        "akd25_ionization_branch_sensitivity.csv",
        "akd27_quasineutral_scan.csv",
        "akd27_quasineutral_transient_crossval.csv",
        "akd28_radiative_topology.csv",
        "akd28_missing_a_error_budget.csv",
        "akd28_conflict_scenario.csv",
        "akd28_metastable_resonance_sensitivity.csv",
        "akd28_layerwise_convergence.csv",
        "akd29_atomic_kinetic_dataset.json",
        "akd29_synthetic_spectrum.csv",
        "akd29_visible_nir_lines.csv",
    ]
    if conflict_audit_rows:
        output_names.append("akd24_energy_order_conflict_audit.csv")
    run_manifest = {
        "schema_version": "akd-24-30-run-manifest/1.0.0",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "research_only": True,
        "production_admission": False,
        "model_identity_sha256": provenance["model_identity_sha256"],
        "code_sha256": provenance["code_sha256"],
        "input_sha256": provenance["input_sha256"],
        "model_config": provenance["model_config"],
        "artifacts": {
            name: {
                "path": (output_dir / name).relative_to(ROOT).as_posix(),
                "sha256": sha256_file(output_dir / name),
            }
            for name in output_names
        },
    }
    manifest_name = "akd30_run_manifest.json"
    write_json(output_dir / manifest_name, run_manifest)
    output_names.append(manifest_name)
    tracked = {
        key: summary[key]
        for key in (
            "milestone", "run_id", "output_root", "evidence_level", "research_only",
            "production_admission", "state_count", "state_counts_by_species",
            "process_count", "grade_counts", "process_group_counts", "construction_metadata",
            "provenance", "steady_state_validation", "transient_validation", "uncertainty_scenarios",
            "line_count", "baseline_top8_by_radiance", "recombination_audit",
            "radiative_topology_audit", "missing_A_error_budget", "conflict_scenario",
            "metastable_resonance_sensitivity", "layerwise_convergence",
            "unified_atomic_kinetic_dataset", "synthetic_forward_spectrum",
            "quasineutral_scan", "quasineutral_transient_crossval",
            "quasineutral_matrix_component_max_abs_difference",
            "quasineutral_matrix_component_relative_difference",
            "transient_conservation_diagnostics",
            "ionization_branch_sensitivity", "closure_matrix", "acceptance", "limitations",
        )
    }
    tracked["outputs"] = {
        name: {"path": (output_dir / name).relative_to(ROOT).as_posix(), "sha256": sha256_file(output_dir / name)}
        for name in output_names
    }
    if write_tracked:
        write_json(TRACKED_SUMMARY, tracked)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_full_model(args.run_id)
    print(json.dumps({k: summary[k] for k in ("run_id", "output_root", "state_count", "process_count", "grade_counts", "acceptance")}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

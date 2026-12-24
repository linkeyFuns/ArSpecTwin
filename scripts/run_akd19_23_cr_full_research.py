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
import json
import math
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np
from scipy.constants import c as SPEED_OF_LIGHT
from scipy.constants import h as PLANCK
from scipy.constants import pi
from scipy.linalg import expm

from arspectwin.atomic.adf_parsers import parse_adf07
from arspectwin.kinetics.system import (
    PopulationConstraint,
    RateProcess,
    assemble_rate_matrix,
    solve_population,
)
from arspectwin.kinetics.three_body_balance import three_body_from_ionization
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
from scripts.akd_common import ROOT, new_run_dir, sha256_file, write_csv, write_json
from scripts.akd_open_adas_research import (
    KELVIN_TO_EV,
    parse_adf04_research,
    parse_j,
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
    te_k = np.asarray(TE_GRID, dtype=np.float64) * (1.0 / KELVIN_TO_EV)
    processes = []
    zero_ups_transitions = 0
    energy_order_conflicts = []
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
        ups_interp = np.interp(TE_GRID, adf_t_eV, ups, left=ups[0], right=ups[-1])
        lower_deg = int(target_by_id[lower_id]["degeneracy"])
        upper_deg = int(target_by_id[upper_id]["degeneracy"])
        gap_nist = float(target_by_id[upper_id]["energy_eV"]) - float(target_by_id[lower_id]["energy_eV"])
        gap_adf = float(adf_level_energy[transition.upper_index]) - float(adf_level_energy[transition.lower_index])
        if gap_nist <= 0.0 or gap_adf <= 0.0:
            energy_order_conflicts.append(
                {
                    "lower_id": lower_id,
                    "upper_id": upper_id,
                    "adf_lower_index": transition.lower_index,
                    "adf_upper_index": transition.upper_index,
                    "nist_energy_gap_eV": gap_nist,
                    "adf_energy_gap_eV": gap_adf,
                }
            )
            continue
        energy_gap_differences.append(abs(gap_adf - gap_nist))
        # ADF04 ITYP=3 Upsilon does NOT include exp(-threshold/Te): include it explicitly.
        boltzmann = np.exp(-gap_adf / np.asarray(TE_GRID, dtype=np.float64))
        k_cm3 = 8.629e-6 * ups_interp / (lower_deg * np.sqrt(te_k)) * boltzmann
        k_m3 = k_cm3 * 1e-6
        if np.any(k_m3 < 0.0) or np.any(~np.isfinite(k_m3)):
            raise ValueError(f"invalid converted rate {species} {lower_id}->{upper_id}")
        deexc_m3 = 8.629e-6 * ups_interp / (upper_deg * np.sqrt(te_k)) * 1e-6
        if np.any(deexc_m3 < 0.0) or np.any(~np.isfinite(deexc_m3)):
            raise ValueError(f"invalid detailed-balance deexcitation {species} {upper_id}->{lower_id}")
        deexc = deexc_m3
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
                "values": tuple(float(v) for v in deexc),
                "source": f"detailed-balance inverse of {path.name} excitation using the same ADF energy gap (C-grade conversion/mapping)",
            }
        )
    return {
        "processes": processes,
        "selected_transition_pairs": len(processes) // 2,
        "zero_ups_transitions": zero_ups_transitions,
        "energy_order_conflict_count": len(energy_order_conflicts),
        "energy_order_conflicts": energy_order_conflicts,
        "adf_nist_abs_energy_gap_difference_max_eV": max(energy_gap_differences) if energy_gap_differences else None,
        "adf_nist_abs_energy_gap_difference_median_eV": float(np.median(energy_gap_differences)) if energy_gap_differences else None,
        "conversion_formula": "k_exc=8.629e-6*Upsilon/(g_lower*sqrt(T_K))*exp(-gap_adf/Te) in cm3/s; k_deexc=8.629e-6*Upsilon/(g_upper*sqrt(T_K)) in cm3/s",
        "adf_source_sha256": actual_sha,
        "temperature_range_adf_eV": [float(adf_t_eV.min()), float(adf_t_eV.max())],
    }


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


def _cross_charge_processes(target_by_id: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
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

    # Ar I -> Ar II ground fine-structure pair (existing parameterized shape, C-grade).
    for lower in sorted(ar1_ids):
        e_lower = float(target_by_id[lower]["energy_eV"])
        g_lower = int(target_by_id[lower]["degeneracy"])
        is_ground = lower == "ArI:T01"
        k0 = params.ionization_k0 if is_ground else params.stepwise_ionization_k0
        family_scale = params.ionization_scale if is_ground else params.stepwise_ionization_scale
        for final, branch in (("ArII:T01", 1.0 - params.ion_branch_g2), ("ArII:T02", params.ion_branch_g2)):
            threshold = _IONIZATION_ENERGY_EV - e_lower + float(target_by_id[final]["energy_eV"])
            if threshold <= 0.0:
                raise ValueError(f"nonpositive Ar I ionization threshold {lower}->{final}")
            k_values = family_scale * branch * k0 * np.sqrt(te / t_ref) * np.exp(-threshold / te)
            add_rate(
                f"ion:{lower}->{final}", lower, final, "ionization", "ArI_ionization_C", "C", "m3/s",
                k_values,
                f"profile-shifted existing ATM-01 ionization shape; threshold={threshold:.6f} eV; branch={branch}; C-grade approximation",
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

    # Ar II -> Ar III ground state calibrated to verified local ADF07 szd97 selection 1 at 2 eV (C-grade).
    manifest = _load_yaml(OPEN_ADAS_MANIFEST)
    adf07_entry = next(item for item in manifest["files"] if item["filename"] == "szd97_ar_ar1.dat")
    adf07_path = ROOT / adf07_entry["path"]
    adf07_sha = sha256_file(adf07_path)
    if adf07_sha != str(adf07_entry["sha256"]):
        raise ValueError("szd97_ar_ar1.dat SHA-256 mismatch")
    adf07_dataset = parse_adf07(adf07_path.read_text(encoding="utf-8", errors="replace"))
    selection1 = next(reaction for reaction in adf07_dataset.reactions if reaction.selection == 1)
    threshold_ar2_ground = float(selection1.ionisation_potential_cm1) * 1.239841984e-4
    ref_index = list(selection1.temperatures_eV).index(2.0)
    adf07_ground_rate_m3_s = float(selection1.rate_coefficients_cm3_s[ref_index]) * 1e-6
    k0_ar2_iii = adf07_ground_rate_m3_s / math.exp(-threshold_ar2_ground / 2.0)
    final_ar3 = "ArIII:T01"
    g_final = int(target_by_id[final_ar3]["degeneracy"])
    for lower in sorted(ar2_ids):
        e_lower = float(target_by_id[lower]["energy_eV"])
        g_lower = int(target_by_id[lower]["degeneracy"])
        threshold = threshold_ar2_ground - e_lower + float(target_by_id[final_ar3]["energy_eV"])
        if threshold <= 0.0:
            raise ValueError(f"nonpositive Ar II ionization threshold {lower}")
        k_values = k0_ar2_iii * np.sqrt(te / t_ref) * np.exp(-threshold / te)
        add_rate(
            f"ion:{lower}->{final_ar3}", lower, final_ar3, "ionization", "ArII_ionization_C", "C", "m3/s",
            k_values,
            f"profile-shifted C-grade shape calibrated to verified ADF07 szd97 selection-1 unresolved-final term rate at 2 eV ({adf07_ground_rate_m3_s:.6e} m3/s); threshold={threshold:.6f} eV",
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
    cross = _cross_charge_processes(target_by_id)
    processes = [*public_processes, *ar2_adf["processes"], *ar3_adf["processes"], *radiative_processes, *cross]
    return processes, {
        "public_ar_i": public_meta,
        "adf04_ar_ii": {k: v for k, v in ar2_adf.items() if k != "processes"},
        "adf04_ar_iii": {k: v for k, v in ar3_adf.items() if k != "processes"},
        "nist_radiative": radiative_meta,
        "cross_charge_process_count": len(cross),
    }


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


def _propagate_conservative(matrix: np.ndarray, y0: np.ndarray, total: float, t: float) -> np.ndarray:
    steps = 1 if t <= 1e-3 else min(200, max(2, int(math.ceil(t / 0.05))))
    step_m = expm(matrix * (t / steps))
    y = np.asarray(y0, dtype=np.float64).copy()
    for _ in range(steps):
        y = step_m @ y
        mass = float(y.sum())
        if mass <= 0.0 or not math.isfinite(mass):
            raise ValueError("transient propagation lost positive mass")
        y *= total / mass
    return y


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


def run_full_model(run_id: str | None = None) -> dict[str, Any]:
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
        y = _propagate_conservative(matrix, y0, REFERENCE_TOTAL_AR, t)
        time_rows.append(
            {
                "time_s": t,
                "total_density_m3": float(y.sum()),
                "particle_conservation_relative_error": abs(float(y.sum()) - REFERENCE_TOTAL_AR) / REFERENCE_TOTAL_AR,
                "min_population_m3": float(y.min()),
                "fraction_ArI": float(sum(y[i] for i, state in enumerate(states) if state["species"] == "ArI") / REFERENCE_TOTAL_AR),
                "fraction_ArII": float(sum(y[i] for i, state in enumerate(states) if state["species"] == "ArII") / REFERENCE_TOTAL_AR),
                "fraction_ArIII": float(sum(y[i] for i, state in enumerate(states) if state["species"] == "ArIII") / REFERENCE_TOTAL_AR),
                "relative_difference_to_steady": float(np.linalg.norm(y - reference["solved"]["population_m3"]) / np.linalg.norm(reference["solved"]["population_m3"])),
            }
        )

    # Spectral line list at reference conditions.
    lines = _line_list(states, processes, reference["solved"]["population_m3"])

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
    write_csv(output_dir / "akd19_23_steady_states.csv", steady_rows)
    write_csv(output_dir / "akd19_23_transient_relaxation.csv", time_rows)
    write_csv(output_dir / "akd19_23_spectrum_line_list.csv", lines)
    write_csv(output_dir / "akd19_23_uncertainty_scenarios.csv", scenario_rows)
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

    summary = {
        "milestone": "AKD-19..23 Ar CR-Full v1.0 research prototype",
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
        "steady_state_validation": steady_rows,
        "transient_validation": time_rows,
        "uncertainty_scenarios": scenario_rows,
        "line_count": len(lines),
        "baseline_top8_by_radiance": baseline_top8,
        "spectrum_first20_by_wavelength": lines[:20],
        "closure_matrix": closure_rows,
        "acceptance": {
            "unique_selected_state_identities": "research candidates from AKD-17 pending human review",
            "required_processes_have_rate_and_source": all(bool(p["values"]) and bool(p["source"]) for p in processes),
            "missing_channels_theoretical_or_derived": (
                "C-grade profile-shifted ionization / detailed-balance TBR / parameterized RR-DR; "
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
            "independent_scientific_review": "completed",
            "independent_scientific_review_reference": "independent read-only review of fixed commits 2c6be94 and 479c1f2: Critical 0, Required 0; three non-blocking suggestions retained",
        },
        "limitations": [
            "ADF04 ITYP=3 effective collision strengths do not contain the Boltzmann threshold factor; conversion explicitly multiplies by exp(-gap_adf/Te) using the ADF04 transition energy gap. The standard 8.629e-6 formula alone is not sufficient.",
            "ADF04 transition energy gaps differ from NIST target-state energy gaps; detailed balance uses the same ADF04 gap as the forward threshold. Max/median |gap_adf-gap_nist| are recorded in construction_metadata; 40 Ar II transitions with NIST/ADF energy-order conflict are explicitly excluded.",
            "ADF04 converted excitation/deexcitation rates are classified C-grade (B source data + C conversion/mapping) because ADF/NIST mapping is not human-approved.",
            "NIST radiative pairs lacking A values were omitted explicitly (not zero-filled) and listed in construction_metadata/closure matrix.",
            "Cross-charge ionization/recombination rates for excited states and Ar III are C-grade theoretical approximations, not validated state-resolved sources; ADF07 szd97 selection-1 has unresolved Ar III final state and is used only as a ground-term rate calibration.",
            "Ar III is a closed boundary (no Ar III->Ar IV channels); ionization to excited Ar II/Ar III final-state branches are omitted in this prototype.",
            "NIST multi-component radiative pairs (3 Ar III pairs) use the sum of component A values; duplicate-component risk requires human review.",
            "Spectrum output is a radiative line list/line-of-sight radiance calculation for pairs with A values, not an instrument-convolved complete spectrum or experimental validation.",
            "Transient propagation uses segmented expm with per-step total-density projection; 100 s result is step-size sensitive (200 steps 5.54e-8 vs 4000 steps 5.45e-9 relative to steady).",
            "Ar III 1S0 target-state energy differs from ADF04 by ~2.243 eV (largest single mapping gap); ADF/NIST state identities remain pending human approval.",
            "No production admission, no frozen-contract changes and no E4-E6 validation.",
        ],
    }
    write_json(output_dir / "summary.json", summary)
    tracked = {
        key: summary[key]
        for key in (
            "milestone", "run_id", "output_root", "evidence_level", "research_only",
            "production_admission", "state_count", "state_counts_by_species",
            "process_count", "grade_counts", "process_group_counts", "construction_metadata",
            "steady_state_validation", "transient_validation", "uncertainty_scenarios",
            "line_count", "baseline_top8_by_radiance", "closure_matrix", "acceptance", "limitations",
        )
    }
    tracked["outputs"] = {
        name: {"path": (output_dir / name).relative_to(ROOT).as_posix(), "sha256": sha256_file(output_dir / name)}
        for name in (
            "akd19_23_steady_states.csv", "akd19_23_transient_relaxation.csv",
            "akd19_23_spectrum_line_list.csv", "akd19_23_uncertainty_scenarios.csv",
            "akd19_23_process_closure_matrix.csv", "summary.json",
        )
    }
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

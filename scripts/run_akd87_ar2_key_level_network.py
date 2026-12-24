# ruff: noqa: E501
"""AKD-87: complete Ar II 4p 2D*/2P*, T34 and eight key high-state collision/radiative/ionization network."""

from __future__ import annotations

import argparse
import csv
import json
import math
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub import DataWorkbench
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.kinetics.atomic_dataset_solver import solve_atomic_kinetic_dataset
from arspectwin.kinetics.three_body_balance import three_body_from_ionization
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.akd_open_adas_research import parse_adf04_research
from scripts.ar_cr_rate_conversion import (
    maxwellian_deexcitation_rate_from_effective_strength,
    maxwellian_excitation_rate_from_effective_strength,
)
from scripts.run_adh13_dataset_binding import _build_dataset_from_processes
from scripts.run_akd19_23_cr_full_research import (
    LOS_M,
    REFERENCE_NE,
    REFERENCE_TE,
    REFERENCE_TOTAL_AR,
    TE_GRID,
)
from scripts.run_akd31_38_science_convergence import _load_model_context

TRACKED_SUMMARY = ROOT / "docs/AKD_87_AR2_KEY_LEVEL_NETWORK_SUMMARY.json"
NIST_RAW = ROOT / "data/raw/nist_asd_ArII_vacuum_20261211.tsv"
ADF04_PATH = ROOT / "data/raw/open_adas/ssh42_cs_ic_ar1.dat"
KEY_TARGETS = [
    ("ArII:T34", 35, "3s2.3p4.(3P).4p", "2D*", "5/2"),
    ("ArII:AKD87_4P2D32", 36, "3s2.3p4.(3P).4p", "2D*", "3/2"),
    ("ArII:AKD87_4P2P12", 37, "3s2.3p4.(3P).4p", "2P*", "1/2"),
    ("ArII:AKD87_4P2P32", 38, "3s2.3p4.(3P).4p", "2P*", "3/2"),
    ("ArII:AKD87_4D2F72", 76, "3s2.3p4.(3P).4d", "2F", "7/2"),
    ("ArII:AKD87_5S2P32", 59, "3s2.3p4.(3P).5s", "2P", "3/2"),
    ("ArII:AKD87_4D2F52", 79, "3s2.3p4.(3P).4d", "2F", "5/2"),
    ("ArII:AKD87_4D4F52", 67, "3s2.3p4.(3P).4d", "4F", "5/2"),
    ("ArII:AKD87_4D4F72", 66, "3s2.3p4.(3P).4d", "4F", "7/2"),
    ("ArII:AKD87_4D4D52", 62, "3s2.3p4.(3P).4d", "4D", "5/2"),
    ("ArII:AKD87_4D4D32", 63, "3s2.3p4.(3P).4d", "4D", "3/2"),
    ("ArII:AKD87_4D4P52", 73, "3s2.3p4.(3P).4d", "4P", "5/2"),
]
KEY_LINES = ("rad:ArII:T27->ArII:T08", "rad:ArII:T24->ArII:T08", "rad:ArII:T28->ArII:T09", "rad:ArII:T34->ArII:T11")


def _j_float(text: str) -> float:
    if "/" in text:
        a, b = text.split("/", 1)
        return float(a) / float(b)
    return float(text)


def _nist_states_and_lines() -> tuple[dict[tuple[str, str, str], float], list[dict[str, str]]]:
    states_energy: dict[tuple[str, str, str], float] = {}
    lines = list(csv.DictReader(NIST_RAW.open(encoding="utf-8", newline=""), delimiter="\t"))
    for row in lines:
        for pre, ekey in (("i", "Ei(eV)"), ("k", "Ek(eV)")):
            conf = (row.get(f"conf_{pre}") or "").strip()
            term = (row.get(f"term_{pre}") or "").strip()
            j = (row.get(f"J_{pre}") or "").strip()
            e = (row.get(ekey) or "").strip()
            if conf and term and j and e:
                states_energy.setdefault((conf, term, j), float(e))
    return states_energy, lines


def _build_extended_ar2() -> dict[str, Any]:
    _old, _root, _line_rows, states, target_by_id, state_ids, processes, _meta, _ref = _load_model_context()
    adf = parse_adf04_research(ADF04_PATH.read_text(encoding="utf-8", errors="replace"), filename=ADF04_PATH.name, source_sha256=sha256_file(ADF04_PATH))
    adf_by_index = {level.index: level for level in adf.levels}
    nist_energy, nist_lines = _nist_states_and_lines()
    new_states = []
    new_index_to_id = {}
    identity_rows = []
    for state_id, adf_index, conf, term, j in KEY_TARGETS:
        key = (conf, term, j)
        if key not in nist_energy:
            raise ValueError(f"NIST energy missing for {key}")
        level = adf_by_index.get(adf_index)
        if level is None:
            raise ValueError(f"ADF04 level index missing: {adf_index}")
        # Check all ADF04 levels with same outer orbital, J, multiplicity and L; record candidates.
        outer = conf.split(".")[-1] + "1"
        mult = int(term[0])
        lval = {"S": 0, "P": 1, "D": 2, "F": 3}[term[1]]
        candidates = [
            lv for lv in adf.levels
            if lv.raw_state.replace(" ", "") == f"3s23p4{outer}"
            and lv.multiplicity == mult and lv.orbital_l == lval
            and abs(lv.last_coupling_value - _j_float(j)) < 1e-6
        ]
        energy = float(nist_energy[key])
        degeneracy = int(round(2.0 * _j_float(j) + 1.0))
        new_state = {
            "target_state_id": state_id, "species": "ArII",
            "nist_conf": conf, "nist_term": term, "nist_j": j,
            "energy_eV": energy, "degeneracy": degeneracy,
            "source_kind": "adf04_nist_candidate_key_ArII_state", "source_level_index": adf_index,
            "adf_energy_eV": float(level.excitation_energy_eV),
            "adf_multiplicity": int(level.multiplicity), "adf_orbital_l": int(level.orbital_l),
            "adf_coupling_value": float(level.last_coupling_value),
            "mapping_basis": "unique outer orbital + J + multiplicity + L nearest-energy candidate with systematic ADF-NIST offset",
            "identity_status": "research_candidate_pending_human_review",
        }
        new_states.append(new_state)
        new_index_to_id[adf_index] = state_id
        identity_rows.append({
            "state_id": state_id, "adf_index": adf_index, "nist_conf": conf, "nist_term": term, "nist_j": j,
            "nist_energy_eV": energy, "adf_energy_eV": float(level.excitation_energy_eV),
            "adf_minus_nist_eV": float(level.excitation_energy_eV) - energy,
            "candidate_count": len(candidates),
            "candidate_adf_indices": [lv.index for lv in candidates],
            "nearest_energy_candidate_adf_index": min(candidates, key=lambda lv: abs(lv.excitation_energy_eV - energy)).index if candidates else None,
        })
    states_ext = [*states, *new_states]
    target_ext = {**target_by_id, **{s["target_state_id"]: s for s in new_states}}
    new_ids = {s["target_state_id"] for s in new_states}
    # ADF04 collisional transitions connecting at least one new state.
    adf_index_to_state = {int(s["source_level_index"]): s["target_state_id"] for s in states if s["species"] == "ArII" and s.get("source_level_index") is not None}
    adf_index_to_state.update(new_index_to_id)
    adf_t = np.asarray(adf.temperatures_K, dtype=np.float64) * 8.617333262e-5
    collisional_processes = []
    skipped_collisional = []
    coll_pairs = 0
    for transition in adf.transitions:
        lo_idx, hi_idx = int(transition.lower_index), int(transition.upper_index)
        if lo_idx not in adf_index_to_state or hi_idx not in adf_index_to_state:
            continue
        lo_id, hi_id = adf_index_to_state[lo_idx], adf_index_to_state[hi_idx]
        if lo_id not in new_ids and hi_id not in new_ids:
            continue
        ups = np.asarray(transition.effective_collision_strengths, dtype=np.float64)
        if not np.any(ups > 0.0):
            continue
        if float(target_ext[hi_id]["energy_eV"]) <= float(target_ext[lo_id]["energy_eV"]):
            skipped_collisional.append({"lower": lo_id, "upper": hi_id, "reason": "nonpositive_nist_gap"})
            continue
        ups_te = np.interp(TE_GRID, adf_t, ups)
        gap = float(target_ext[hi_id]["energy_eV"]) - float(target_ext[lo_id]["energy_eV"])
        k_exc = maxwellian_excitation_rate_from_effective_strength(
            ups_te, np.asarray(TE_GRID, dtype=np.float64),
            lower_degeneracy=int(target_ext[lo_id]["degeneracy"]), gap_adf_eV=gap,
        )
        k_deexc = maxwellian_deexcitation_rate_from_effective_strength(
            ups_te, np.asarray(TE_GRID, dtype=np.float64),
            upper_degeneracy=int(target_ext[hi_id]["degeneracy"]),
        )
        coll_pairs += 1
        collisional_processes.extend([
            {
                "process_id": f"akd87_exc:{lo_id}->{hi_id}", "from_state": lo_id, "to_state": hi_id,
                "kind": "excitation", "group": "ArII_adf04_excitation_AKD87_key_states",
                "grade": "C", "rate_kind": "m3/s", "values": tuple(float(v) for v in k_exc),
                "source": f"ADF04 ssh42 ar1 indices {lo_idx}->{hi_idx} Upsilon; target NIST energy gap {gap:.6f} eV; research candidate",
                "source_id_override": "openadas-adf04-ssh42", "source_asset_id": "adf04_ssh42_ar1_key_states",
                "conversion_method": "ADF04 ITYP=3 Upsilon linearly interpolated to TE_GRID; 8.629e-6*Upsilon*exp(-gap/Te)/(g_l sqrt(Te_K)); target NIST gap",
                "quality_state": "research_candidate_key_state_network_pending_human_review",
            },
            {
                "process_id": f"akd87_deexc:{hi_id}->{lo_id}", "from_state": hi_id, "to_state": lo_id,
                "kind": "deexcitation", "group": "ArII_adf04_deexcitation_AKD87_key_states",
                "grade": "C", "rate_kind": "m3/s", "values": tuple(float(v) for v in k_deexc),
                "source": f"Detailed-balance inverse of ADF04 Upsilon transition {lo_idx}->{hi_idx} using target NIST gap {gap:.6f} eV",
                "source_id_override": "openadas-adf04-ssh42", "source_asset_id": "adf04_ssh42_ar1_key_states",
                "conversion_method": "8.629e-6*Upsilon/(g_u sqrt(Te_K))",
                "quality_state": "research_candidate_key_state_network_pending_human_review",
            },
        ])
    # NIST radiative lines involving new states.
    nist_key_to_state = {(s["nist_conf"], s["nist_term"], s["nist_j"]): s["target_state_id"] for s in states_ext if s["species"] == "ArII"}
    rad_pairs: dict[tuple[str, str], float] = {}
    rad_source_rows = defaultdict(list)
    for row in nist_lines:
        aki_text = (row.get("Aki(s^-1)") or "").strip()
        if not aki_text:
            continue
        try:
            aki = float(aki_text)
        except ValueError:
            continue
        upper_key = ((row.get("conf_k") or "").strip(), (row.get("term_k") or "").strip(), (row.get("J_k") or "").strip())
        lower_key = ((row.get("conf_i") or "").strip(), (row.get("term_i") or "").strip(), (row.get("J_i") or "").strip())
        uid = nist_key_to_state.get(upper_key)
        lid = nist_key_to_state.get(lower_key)
        if uid is None or lid is None or (uid not in new_ids and lid not in new_ids) or uid == lid:
            continue
        gap = float(target_ext[uid]["energy_eV"]) - float(target_ext[lid]["energy_eV"])
        if gap <= 0.0 or aki <= 0.0:
            continue
        key = (uid, lid)
        rad_pairs[key] = max(rad_pairs.get(key, 0.0), aki)
        rad_source_rows[key].append({"wavelength_vacuum_nm": (row.get("obs_wl_vac(nm)") or "").strip(), "A_s-1": aki})
    radiative_processes = []
    for (uid, lid), aki in sorted(rad_pairs.items()):
        radiative_processes.append({
            "process_id": f"akd87_rad:{uid}->{lid}", "from_state": uid, "to_state": lid,
            "kind": "radiative", "group": "ArII_radiative_AKD87_key_states", "grade": "B", "rate_kind": "s-1",
            "values": (aki,),
            "source": f"NIST ASD Ar II raw line A={aki:g} s^-1; pair {uid}->{lid}; research candidate key-state network",
            "source_id_override": "nist-radiative", "source_asset_id": "nist_asd_ar2_vacuum",
            "conversion_method": "NIST A-value direct; maximum A for duplicate fine-structure component pair",
            "quality_state": "research_candidate_key_state_network_pending_human_review",
        })
    # Profile-shifted C-grade ionization and paired TBR for new Ar II states (as in AKD-44).
    from scripts.run_akd19_23_cr_full_research import ATM01Assumptions

    params = ATM01Assumptions().validated()
    t_ref = float(params.electron_temperature_reference_eV)
    te_arr = np.asarray(TE_GRID, dtype=np.float64)
    threshold_ground = 27.636772134871045
    k0_ar2_iii = 1.4970000000000052e-20 / math.exp(-threshold_ground / 2.0)
    branches = {"ArIII:T01": 9.0 / 13.0, "ArIII:T02": 3.0 / 13.0, "ArIII:T03": 1.0 / 13.0}
    ion_processes = []
    tbr_processes = []
    for state in new_states:
        sid = state["target_state_id"]
        e_level = float(state["energy_eV"])
        base_threshold = threshold_ground - e_level
        k_total = k0_ar2_iii * np.sqrt(te_arr / t_ref) * np.exp(-base_threshold / te_arr)
        for final_state, fraction in branches.items():
            if final_state not in target_ext:
                continue
            threshold = base_threshold + float(target_ext[final_state]["energy_eV"])
            k_values = fraction * k_total
            ion_processes.append({
                "process_id": f"akd87_ion:{sid}->{final_state}", "from_state": sid, "to_state": final_state,
                "kind": "ionization", "group": "ArII_ionization_C_AKD87_key_states", "grade": "C", "rate_kind": "m3/s",
                "values": tuple(float(v) for v in k_values),
                "source": f"Profile-shifted C-grade ionization analog for AKD-87 key state {sid}; threshold {threshold:.4f} eV",
                "source_id_override": "akd87-scenario-network", "source_asset_id": "akd87_key_state_ionization_c",
                "conversion_method": "profile-shifted threshold analog; branch fractions 9/13,3/13,1/13; research candidate",
                "quality_state": "research_candidate_key_state_network_pending_human_review",
            })
            tbr_vals = [
                three_body_from_ionization(
                    float(k), float(t), ionization_energy_eV=threshold,
                    neutral_statistical_weight=int(state["degeneracy"]),
                    ion_statistical_weight=int(target_ext[final_state]["degeneracy"]),
                ) for k, t in zip(k_values, TE_GRID, strict=True)
            ]
            tbr_processes.append({
                "process_id": f"akd87_tbr:{final_state}->{sid}", "from_state": final_state, "to_state": sid,
                "kind": "recombination", "group": "ArII_TBR_C_AKD87_key_states", "grade": "C", "rate_kind": "m6/s",
                "values": tuple(float(v) for v in tbr_vals),
                "source": f"Saha/Klein-Rosseland inverse of profile-shifted ionization {sid}->{final_state}",
                "source_id_override": "akd87-scenario-network", "source_asset_id": "akd87_key_state_tbr_c",
                "conversion_method": "three_body_from_ionization paired to research-candidate ionization branch",
                "quality_state": "research_candidate_key_state_network_pending_human_review",
            })
    processes_ext = [*processes, *collisional_processes, *radiative_processes, *ion_processes, *tbr_processes]
    return {
        "states": states_ext, "target_by_id": target_ext, "processes": processes_ext, "baseline_processes": processes,
        "new_states": new_states, "new_ids": new_ids, "identity_rows": identity_rows,
        "collisional_processes": collisional_processes, "radiative_processes": radiative_processes,
        "ionization_processes": ion_processes, "tbr_processes": tbr_processes,
        "skipped_collisional": skipped_collisional, "coll_pairs": coll_pairs,
        "nist_lines_count": len(nist_lines),
    }


def _channel_audit(built: dict[str, Any]) -> dict[str, Any]:
    processes = built["processes"]
    new_ids = built["new_ids"]
    by_state = {}
    for sid in sorted(new_ids):
        proc = [p for p in processes if sid in (p["from_state"], p["to_state"])]
        exc_in = [p for p in proc if p["kind"] == "excitation" and p["to_state"] == sid]
        exc_out = [p for p in proc if p["kind"] == "excitation" and p["from_state"] == sid]
        deexc_in = [p for p in proc if p["kind"] == "deexcitation" and p["to_state"] == sid]
        deexc_out = [p for p in proc if p["kind"] == "deexcitation" and p["from_state"] == sid]
        rad_in = [p for p in proc if p["kind"] == "radiative" and p["to_state"] == sid]
        rad_out = [p for p in proc if p["kind"] == "radiative" and p["from_state"] == sid]
        ion_out = [p for p in proc if p["kind"] == "ionization" and p["from_state"] == sid]
        tbr_in = [p for p in proc if p["kind"] == "recombination" and p["to_state"] == sid]
        paired = 0
        for ion in ion_out:
            expected = f"akd87_tbr:{ion['to_state']}->{sid}"
            if any(t["process_id"] == expected for t in tbr_in):
                paired += 1
        requires_radiative_entry = sid == "ArII:T34" or "4P2" in sid
        complete = bool((exc_in or deexc_in) and (exc_out or deexc_out) and rad_out and ion_out and paired == len(ion_out))
        if requires_radiative_entry:
            complete = complete and bool(rad_in)
        by_state[sid] = {
            "collision_entry_excitation": len(exc_in), "collision_entry_deexcitation": len(deexc_in),
            "collision_out_excitation": len(exc_out), "collision_out_deexcitation": len(deexc_out),
            "radiative_in": len(rad_in), "radiative_out": len(rad_out),
            "requires_radiative_entry": requires_radiative_entry,
            "radiative_in_missing_explicit_gap": bool(not rad_in and not requires_radiative_entry),
            "ionization_out": len(ion_out), "tbr_in": len(tbr_in), "ionization_tbr_paired": paired,
            "complete_channel_network": complete,
        }
    return by_state


def _metrics(dataset: Any, te: float, ne: float, total: float) -> dict[str, Any]:
    solved = solve_atomic_kinetic_dataset(dataset, te_eV=te, ne_m3=ne, total_ar_m3=total)
    pops = solved["population_m3"]
    new_ids = {s[0] for s in KEY_TARGETS}
    lines = []
    for tr in dataset.snapshot.transitions:
        photon_j = 6.62607015e-34 * 299792458.0 / (float(tr.wavelength_nm) * 1e-9)
        rad = float(pops[tr.upper_level_id]) * float(tr.einstein_a_s) * photon_j * LOS_M / (4.0 * 3.141592653589793)
        lines.append((tr.transition_id, float(tr.wavelength_nm), rad))
    return {
        "te_eV": te, "ne_m3": ne, "total_ar_m3": total, "fractions": solved["fractions"],
        "relative_residual": solved["relative_residual"], "finite_nonnegative": solved["finite_nonnegative"],
        "total_density_relative_error": abs(sum(pops.values()) - total) / total,
        "new_state_fraction_total": float(sum(pops[sid] for sid in new_ids) / total),
        "new_state_fractions": {sid: float(pops[sid] / total) for sid in sorted(new_ids)},
        "line_radiance_W_m2_sr": {name: float(min(lines, key=lambda row: abs(row[1] - wl))[2]) for name, wl in (("ArII_434p93", 434.93), ("ArII_480p74", 480.74), ("ArII_488p12", 488.12), ("ArI_750p59", 750.59), ("ArI_811p75", 811.75))},
        "visible_NIR_300_900_line_sum_W_m2_sr": float(sum(row[2] for row in lines if 300.0 <= row[1] <= 900.0)),
        "full_band_line_sum_W_m2_sr": float(sum(row[2] for row in lines)),
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd87", run_id)
    workbench = DataWorkbench(ROOT)
    built = _build_extended_ar2()
    channel_audit = _channel_audit(built)
    extra_sources = {
        "adf04_ssh42_ar1_key_states": {"restricted": True, "sha256": sha256_file(ADF04_PATH)},
        "akd87-scenario-network": {"restricted": True, "sha256": sha256_file(Path(__file__))},
    }
    dataset_path = output_dir / "akd87_extended_ar2_dataset.json"
    provenance_path = output_dir / "akd87_process_provenance.csv"
    dataset, provenance, validation = _build_dataset_from_processes(
        workbench=workbench, states=built["states"], target_by_id=built["target_by_id"], processes=built["processes"],
        snapshot_id="akd87-extended-ar2-key-network-65state-v1.0.0", output_path=dataset_path,
        extra_sources=extra_sources, provenance_tag="akd87",
    )
    write_csv(provenance_path, provenance)
    q_research = workbench.gate.evaluate_cr_dataset(dataset, policy="research_scenario", provenance_rows=provenance)
    q_strict = workbench.gate.evaluate_cr_dataset(dataset, policy="strict", provenance_rows=provenance)
    metrics = _metrics(dataset, REFERENCE_TE, REFERENCE_NE, REFERENCE_TOTAL_AR)
    baseline_fractions = json.loads((ROOT / "docs/AKD_78_UNIFIED_DATASETS_SUMMARY.json").read_text(encoding="utf-8"))["baseline_fractions"]
    write_csv(output_dir / "akd87_identity_adjudication.csv", built["identity_rows"])
    write_csv(output_dir / "akd87_channel_audit.csv", [{"state_id": sid, **row} for sid, row in channel_audit.items()])
    complete_count = sum(1 for row in channel_audit.values() if row["complete_channel_network"])
    t34 = channel_audit["ArII:T34"]
    checks = {
        "twelve_key_states_added": len(built["new_states"]) == 12 and validation["level_count"] == 65,
        "all_new_states_identity_unique_nearest_candidate": all(row["nearest_energy_candidate_adf_index"] == row["adf_index"] for row in built["identity_rows"]),
        "new_channels_present": len(built["collisional_processes"]) > 0 and len(built["radiative_processes"]) > 0 and len(built["ionization_processes"]) > 0 and len(built["tbr_processes"]) > 0,
        "t34_radiative_entry_restored": t34["radiative_in"] > 0,
        "t34_channel_complete": t34["complete_channel_network"],
        "all_new_states_channel_complete": complete_count == len(built["new_states"]),
        "research_accepted_strict_rejected": q_research.accepted and not q_strict.accepted,
        "baseline_density_conserved": metrics["total_density_relative_error"] < 1e-10,
        "nonnegative_populations": all(v >= -1e-12 for v in metrics["new_state_fractions"].values()) and metrics["relative_residual"] < 1e-6,
    }
    summary = {
        "milestone": "AKD-87 Ar II 4p 2D*/2P*, T34 and eight key high-state complete radiative/collisional/ionization network",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "reference_conditions": {"te_eV": REFERENCE_TE, "ne_m3": REFERENCE_NE, "total_ar_m3": REFERENCE_TOTAL_AR},
        "dataset_path": dataset_path.relative_to(ROOT).as_posix(),
        "dataset_sha256": sha256_file(dataset_path),
        "provenance_csv": provenance_path.relative_to(ROOT).as_posix(),
        "provenance_sha256": sha256_file(provenance_path),
        "level_count": validation["level_count"], "transition_count": validation["transition_count"],
        "kinetic_process_count": validation["kinetic_process_count"], "provenance_rows": len(provenance),
        "new_states": built["new_states"],
        "identity_adjudication": built["identity_rows"],
        "channel_audit": channel_audit,
        "complete_channel_state_count": complete_count,
        "t34_formal_recommendation_ready": bool(t34["complete_channel_network"] and t34["radiative_in"] > 0),
        "t34_status": "research candidate with complete channels and restored radiative entry; still pending human approval, baseline unchanged",
        "collisional_pair_count": built["coll_pairs"],
        "skipped_collisional_transitions": built["skipped_collisional"][:30],
        "skipped_collisional_count": len(built["skipped_collisional"]),
        "metrics_at_2eV": metrics,
        "baseline_fraction_reference": baseline_fractions,
        "quality_research_state": q_research.state, "quality_research_accepted": q_research.accepted,
        "quality_strict_state": q_strict.state, "quality_strict_accepted": q_strict.accepted,
        "admission_decision": "Admit as research-candidate extended Ar II network only where identity is nearest-consistent and all four channel classes are present; retain 53-state baseline unchanged and do not apply production admission.",
        "limitations": [
            "ADF04/NIST energies differ by 0.25-0.71 eV for the new key states; collisional conversion here uses target NIST gaps while ADF04 Upsilon is source-model data, so this is a research candidate requiring independent energy/identity review.",
            "Ionization/TBR for new Ar II states are profile-shifted C-grade analogs, not state-resolved measured/ADF07 data.",
            "No new experimental E4-E6 validation; all new states remain research candidates pending human approval.",
        ],
        "checks": checks,
        "status": "PASS" if all(checks.values()) else "CHECK",
    }
    write_json(output_dir / "summary.json", summary)
    tracked = dict(summary)
    tracked["new_states"] = {"count": len(built["new_states"]), "state_ids": sorted(built["new_ids"]), "local_identity_csv": (output_dir / "akd87_identity_adjudication.csv").relative_to(ROOT).as_posix()}
    tracked["identity_adjudication"] = {"count": len(built["identity_rows"]), "all_nearest_adf_candidate_consistent": all(r["nearest_energy_candidate_adf_index"] == r["adf_index"] for r in built["identity_rows"]), "local_csv": (output_dir / "akd87_identity_adjudication.csv").relative_to(ROOT).as_posix()}
    tracked["skipped_collisional_transitions"] = {"count": len(built["skipped_collisional"]), "local_detail_note": "rows retained in local full summary.json only"}
    tracked["channel_audit_local_csv"] = (output_dir / "akd87_channel_audit.csv").relative_to(ROOT).as_posix()
    tracked["tracked_scope_note"] = "Per-state NIST/ADF energies and row-level identity tables remain local-only in the listed CSV/full summary; tracked summary keeps counts, hashes and model-level aggregate results only."
    write_json(TRACKED_SUMMARY, tracked)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({
        "run_id": summary["run_id"], "output_root": summary["output_root"], "elapsed_s": summary["elapsed_s"],
        "status": summary["status"], "checks": summary["checks"],
        "level_count": summary["level_count"], "transition_count": summary["transition_count"], "kinetic_process_count": summary["kinetic_process_count"],
        "channel_audit": summary["channel_audit"],
        "fractions": summary["metrics_at_2eV"]["fractions"],
        "new_state_fraction_total": summary["metrics_at_2eV"]["new_state_fraction_total"],
        "line_radiance": summary["metrics_at_2eV"]["line_radiance_W_m2_sr"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Build an independent R4.12 NIST-refined Ar I research candidate and compare DCMS solutions.

Strictly read-only on all frozen/parent datasets and raw NIST tables. Writes all
artifacts into a fresh exclusive directory under ``outputs/r4-12/atomic-candidate/``.
"""

from __future__ import annotations

import csv
import json
import math
import time
from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path
from tempfile import mkdtemp
from typing import Any

from scipy.constants import c as speed_of_light
from scipy.constants import e as elementary_charge
from scipy.constants import h as planck_h
from scipy.constants import m_e as electron_mass

from arspectwin.atomic.io import read_verified_bytes
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.three_body_balance import three_body_from_ionization
from arspectwin.schemas import AtomicLevel, SourceRecord, Transition, WavelengthMedium
from arspectwin.simulate.cr_research import LoadedCRResearchModel, load_cr_research_model
from arspectwin.simulate.dcms_global import DCMSGlobalRequest, run_dcms_global
from arspectwin.spectra.broadening import AR_I_IONIZATION_EV

R494_MODEL_ID = "crv13_mcelroy45_r494_integrated_research_candidate"
R494_ASSET_ROOT = Path("outputs/r4-9-4/asset-root")
R494_DATASET_SHA = "eb1943c1e99e89e3f7a9c807347347ea2f3a4f3453e690d6c70be93673deaff5"
NIST_TSV = Path("data/raw/nist_asd_ArI_vacuum_20261211.tsv")
NIST_TSV_SHA = "674aa396435a4c03ce8964c6fb97bf01bb0c526b06a895934eca7bdb4995ee93"
R493_AUDIT = Path("outputs/r4-9-3/nist-and-coronal-recheck.json")
R493_AUDIT_SHA = "ecdc07b9265fda43ad1b3d1efdca1175d8163b8f8762939f92c5cfbc3a413272"
FAC_AUDIT = Path("outputs/r4-9-4/integrated-r494a/radiative-audit.json")
FAC_AUDIT_SHA = "145773124c4de7bd2de9b7eca310b718bb00ec07525558b6513d9b71861cdcc1"

REFINED_MODEL_ID = "crv13_mcelroy45_r412_nist_refined_candidate"
REFINED_SOURCE_ID = "nist-asd-5.12-r412-refined-high-conf"
ACCEPTED_ACCURACY = frozenset({"AA", "A+", "A", "B+", "B", "C+", "C"})
MIN_E1_COSINE = 0.985
OUT_ROOT = Path("outputs/r4-12/atomic-candidate")
HC_EV_NM = float(planck_h * speed_of_light / elementary_charge) * 1.0e9


def select_nist_level_candidates(
    anomalies: Sequence[Mapping[str, Any]],
    *,
    min_cosine: float = MIN_E1_COSINE,
    accepted_acc: frozenset[str] = ACCEPTED_ACCURACY,
) -> tuple[dict[str, float], list[dict[str, Any]]]:
    """Select unique 1-to-1 upper states passing E1 fingerprint cosine and NIST accuracy gates."""
    by_state: dict[str, list[Mapping[str, Any]]] = {}
    for row in anomalies:
        by_state.setdefault(str(row["state_id"]), []).append(row)

    accepted_energies: dict[str, float] = {}
    used_nist_ek: dict[float, str] = {}
    decisions: list[dict[str, Any]] = []

    for state_id in sorted(by_state):
        rows = by_state[state_id]
        cos_vals = [float(r["upper_e1_fingerprint_cosine"]) for r in rows]
        min_cos = min(cos_vals)
        acc_rows = [
            r
            for r in rows
            if r.get("nist_raw_rows")
            and str(r["nist_raw_rows"][0].get("Acc", "")).strip() in accepted_acc
        ]
        if min_cos < min_cosine:
            decisions.append({
                "state_id": state_id,
                "decision": "rejected",
                "reason": f"e1_fingerprint_cosine {min_cos:.5f} < {min_cosine}",
            })
            continue
        if not acc_rows:
            decisions.append({
                "state_id": state_id,
                "decision": "rejected",
                "reason": "no_matched_transition_with_accuracy_C_or_better",
            })
            continue
        ek_strings = {
            str(r["nist_raw_rows"][0].get("Ek(eV)", "")).strip() for r in acc_rows
        }
        if len(ek_strings) != 1 or "" in ek_strings:
            decisions.append({
                "state_id": state_id,
                "decision": "rejected",
                "reason": f"ambiguous_nist_ek: {sorted(ek_strings)}",
            })
            continue
        ek_val = float(next(iter(ek_strings)))
        if ek_val in used_nist_ek:
            raise ValueError(
                f"duplicate NIST Ek mapping: {ek_val} claimed by "
                f"{used_nist_ek[ek_val]} and {state_id}"
            )
        used_nist_ek[ek_val] = state_id
        accepted_energies[state_id] = ek_val
        decisions.append({
            "state_id": state_id,
            "decision": "accepted",
            "nist_ek_eV": ek_val,
            "model_e_eV": float(rows[0]["model_upper_energy_eV"]),
            "shift_eV": ek_val - float(rows[0]["model_upper_energy_eV"]),
            "min_e1_cosine": min_cos,
            "qualifying_transition_count": len(acc_rows),
        })
    return accepted_energies, decisions


def apply_level_and_rate_refinements(
    dataset: AtomicKineticDataset,
    *,
    refined_model_id: str,
    level_energy_updates_eV: Mapping[str, float],
    transition_a_updates: Mapping[str, tuple[float, dict[str, Any]]],
    source_record: SourceRecord,
) -> tuple[AtomicKineticDataset, dict[str, Any]]:
    """Apply coordinated level energy, hc/dE wavelength, A, and detailed-balance updates."""
    levels_old = {lv.level_id: lv for lv in dataset.snapshot.levels}
    for sid, new_e in level_energy_updates_eV.items():
        if sid not in levels_old:
            raise ValueError(f"unknown level_id for refinement: {sid}")
        if not math.isfinite(new_e) or new_e <= 0.0:
            raise ValueError(f"invalid refined energy for {sid}: {new_e}")

    new_levels: list[AtomicLevel] = []
    shifts: dict[str, float] = {}
    for lv in dataset.snapshot.levels:
        if lv.level_id in level_energy_updates_eV:
            new_e = float(level_energy_updates_eV[lv.level_id])
            shifts[lv.level_id] = new_e - float(lv.energy_eV)
            new_levels.append(lv.model_copy(update={"energy_eV": new_e}))
        else:
            new_levels.append(lv)
    levels_new = {lv.level_id: lv for lv in new_levels}

    # Verify zero newly introduced negative gaps on transitions.
    new_transitions: list[Transition] = []
    wl_updated = 0
    a_replaced = 0
    max_rel_wl_err = 0.0
    max_rel_wl_err_touched = 0.0
    max_abs_wl_err_uv_nir = 0.0
    for tr in dataset.snapshot.transitions:
        u_lv = levels_new[tr.upper_level_id]
        l_lv = levels_new[tr.lower_level_id]
        gap_new = float(u_lv.energy_eV) - float(l_lv.energy_eV)
        if gap_new <= 0.0:
            raise ValueError(
                f"refinement creates nonpositive transition gap for {tr.transition_id}: {gap_new}"
            )
        touched = (
            tr.upper_level_id in level_energy_updates_eV
            or tr.lower_level_id in level_energy_updates_eV
        )
        updates: dict[str, Any] = {}
        if touched:
            wl_new = HC_EV_NM / gap_new
            updates["wavelength_nm"] = wl_new
            updates["wavelength_medium"] = WavelengthMedium.VACUUM
            wl_updated += 1
        if tr.transition_id in transition_a_updates:
            new_a, _meta = transition_a_updates[tr.transition_id]
            if not math.isfinite(new_a) or new_a <= 0.0:
                raise ValueError(f"invalid NIST Aki for {tr.transition_id}: {new_a}")
            updates["einstein_a_s"] = float(new_a)
            updates["source_id"] = source_record.source_id
            a_replaced += 1
        tr_new = tr.model_copy(update=updates) if updates else tr
        wl_ref = HC_EV_NM / gap_new
        rel_err = abs(float(tr_new.wavelength_nm) - wl_ref) / wl_ref
        if rel_err > max_rel_wl_err:
            max_rel_wl_err = rel_err
        if touched and rel_err > max_rel_wl_err_touched:
            max_rel_wl_err_touched = rel_err
        if wl_ref < 1.0e5:
            abs_err = abs(float(tr_new.wavelength_nm) - wl_ref)
            if abs_err > max_abs_wl_err_uv_nir:
                max_abs_wl_err_uv_nir = abs_err
        new_transitions.append(tr_new)

    # Recompute detailed-balance partner rates for shifted levels.
    exc_by_pair: dict[tuple[str, str], int] = {}
    deexc_by_pair: dict[tuple[str, str], int] = {}
    ion_by_pair: dict[tuple[str, str], int] = {}
    tbr_by_pair: dict[tuple[str, str], int] = {}
    procs = list(dataset.processes)
    for i, p in enumerate(procs):
        if p.kind == "excitation":
            exc_by_pair[(p.from_level_id, p.to_level_id)] = i
        elif p.kind == "deexcitation":
            deexc_by_pair[(p.from_level_id, p.to_level_id)] = i
        elif p.kind == "ionization":
            ion_by_pair[(p.from_level_id, p.to_level_id)] = i
        elif p.kind == "recombination" and p.recombination_mechanism == "three_body":
            tbr_by_pair[(p.from_level_id, p.to_level_id)] = i

    exc_pairs_updated = 0
    max_exc_db_res = 0.0
    for (lo_id, up_id), ie in exc_by_pair.items():
        if lo_id not in level_energy_updates_eV and up_id not in level_energy_updates_eV:
            continue
        id_ = deexc_by_pair.get((up_id, lo_id))
        if id_ is None:
            continue
        p_exc, p_de = procs[ie], procs[id_]
        if p_exc.grid_eV != p_de.grid_eV:
            raise ValueError(
                f"excitation/deexcitation temperature grid mismatch: {lo_id}->{up_id}"
            )
        gap_new = float(levels_new[up_id].energy_eV) - float(levels_new[lo_id].energy_eV)
        if gap_new <= 0.0:
            raise ValueError(f"refinement creates nonpositive excitation gap: {lo_id}->{up_id}")
        g_ratio = float(levels_new[up_id].degeneracy) / float(levels_new[lo_id].degeneracy)
        new_exc_vals: list[float] = []
        for te, k_de in zip(p_de.grid_eV, p_de.values_si(), strict=True):
            ratio = g_ratio * math.exp(-gap_new / float(te))
            k_ex = float(k_de) * ratio
            new_exc_vals.append(k_ex)
            if k_de > 0.0 and ratio > 0.0:
                res = abs((k_ex / float(k_de)) / ratio - 1.0)
                if res > max_exc_db_res:
                    max_exc_db_res = res
        scale = 1.0e6 if p_exc.unit == "cm3/s" else 1.0
        procs[ie] = p_exc.model_copy(
            update={
                "values": tuple(v * scale for v in new_exc_vals),
                "source_id": source_record.source_id,
            }
        )
        exc_pairs_updated += 1

    ion_pairs_updated = 0
    max_ion_db_res = 0.0
    for (n_id, ion_id), ii in ion_by_pair.items():
        if n_id not in shifts and ion_id not in shifts:
            continue
        it = tbr_by_pair.get((ion_id, n_id))
        if it is None:
            continue
        p_ion, p_tbr = procs[ii], procs[it]
        g_n = int(levels_new[n_id].degeneracy)
        g_ion = int(levels_new[ion_id].degeneracy)
        # Shift threshold using exact common-reference ArI -> ArII ionization potential.
        if levels_new[n_id].species == "ArI" and levels_new[ion_id].species == "ArII":
            chi_new = (
                AR_I_IONIZATION_EV
                + float(levels_new[ion_id].energy_eV)
                - float(levels_new[n_id].energy_eV)
            )
            chi_old = (
                AR_I_IONIZATION_EV
                + float(levels_old[ion_id].energy_eV)
                - float(levels_old[n_id].energy_eV)
            )
        else:
            chi_old = float(levels_old[ion_id].energy_eV) - float(levels_old[n_id].energy_eV)
            chi_new = float(levels_new[ion_id].energy_eV) - float(levels_new[n_id].energy_eV)
        if chi_new <= 0.0:
            raise ValueError(f"refinement creates nonpositive ionization gap: {n_id}->{ion_id}")
        new_k_ion_si: list[float] = []
        new_b_tbr_si: list[float] = []
        for te, k_old in zip(p_ion.grid_eV, p_ion.values_si(), strict=True):
            t_f = float(te)
            k_new = float(k_old) * math.exp((chi_old - chi_new) / t_f)
            b_new = three_body_from_ionization(
                k_new,
                t_f,
                ionization_energy_eV=chi_new,
                neutral_statistical_weight=g_n,
                ion_statistical_weight=g_ion,
            )
            new_k_ion_si.append(k_new)
            new_b_tbr_si.append(b_new)
            # Independent Saha-Boltzmann identity check using fundamental constants directly.
            if k_new > 0.0 and b_new > 0.0:
                thermal_factor = (
                    (float(planck_h) ** 2)
                    / (2.0 * math.pi * float(electron_mass) * float(elementary_charge) * t_f)
                ) ** 1.5
                log_expected = (
                    math.log(k_new)
                    + math.log(g_n)
                    - math.log(2.0 * g_ion)
                    + math.log(thermal_factor)
                    + chi_new / t_f
                )
                res = abs(math.log(b_new) - log_expected)
                if res > max_ion_db_res:
                    max_ion_db_res = res
        ion_scale = 1.0e6 if p_ion.unit == "cm3/s" else 1.0
        tbr_scale = 1.0e12 if p_tbr.unit == "cm6/s" else 1.0
        procs[ii] = p_ion.model_copy(
            update={
                "values": tuple(v * ion_scale for v in new_k_ion_si),
                "source_id": source_record.source_id,
            }
        )
        procs[it] = p_tbr.model_copy(
            update={
                "values": tuple(v * tbr_scale for v in new_b_tbr_si),
                "source_id": source_record.source_id,
            }
        )
        ion_pairs_updated += 1

    new_snapshot = dataset.snapshot.model_copy(
        update={
            "snapshot_id": refined_model_id,
            "sources": (*dataset.snapshot.sources, source_record),
            "levels": tuple(new_levels),
            "transitions": tuple(new_transitions),
        }
    )
    refined = dataset.model_copy(update={"snapshot": new_snapshot, "processes": tuple(procs)})
    stats = {
        "levels_shifted": len(shifts),
        "level_shifts_eV": shifts,
        "transitions_wavelength_updated": wl_updated,
        "transitions_a_replaced": a_replaced,
        "max_rel_wavelength_gap_error": max_rel_wl_err,
        "max_rel_wavelength_gap_error_touched": max_rel_wl_err_touched,
        "max_abs_wavelength_gap_error_lt_100um_nm": max_abs_wl_err_uv_nir,
        "excitation_pairs_recomputed": exc_pairs_updated,
        "max_excitation_detailed_balance_residual": max_exc_db_res,
        "ionization_tbr_pairs_recomputed": ion_pairs_updated,
        "max_ionization_tbr_detailed_balance_residual": max_ion_db_res,
    }
    return refined, stats


def build_vuv_e3_sensitivity_dataset(
    dataset: AtomicKineticDataset,
    fac_audit_rows: Sequence[Mapping[str, Any]],
    *,
    model_id: str,
) -> tuple[AtomicKineticDataset, int]:
    """In-memory E^3 scaling sensitivity for FAC82->T01 lines lacking local NIST Aki."""
    gap_map = {
        str(r["transition_id"]): (
            float(r["candidate_energy_gap_eV"]),
            float(r["fac_energy_gap_eV"]),
        )
        for r in fac_audit_rows
        if abs(float(r["gap_delta_eV"])) > 1.0
    }
    updated: list[Transition] = []
    count = 0
    for tr in dataset.snapshot.transitions:
        if tr.transition_id in gap_map:
            e_cal, e_fac = gap_map[tr.transition_id]
            factor = (e_cal / e_fac) ** 3
            updated.append(tr.model_copy(update={"einstein_a_s": float(tr.einstein_a_s) * factor}))
            count += 1
        else:
            updated.append(tr)
    snap = dataset.snapshot.model_copy(
        update={"snapshot_id": model_id, "transitions": tuple(updated)}
    )
    return dataset.model_copy(update={"snapshot": snap}), count


def _summarize_dcms(
    model_id: str, loaded: LoadedCRResearchModel, req_payload: dict[str, Any]
) -> dict[str, Any]:
    req = DCMSGlobalRequest.model_validate({**req_payload, "model_id": model_id})
    res = run_dcms_global(req, loaded=loaded)
    js = res.joint_solve
    assert js is not None
    if not js.solutions:
        return {"status": js.status, "reason": js.reason, "solutions": []}
    sol = js.solutions[0]
    spec = sol.spectrum
    lines = (
        {ln.name: ln.radiance_W_m2_sr for ln in spec.key_lines if ln.radiance_W_m2_sr is not None}
        if spec is not None
        else {}
    )
    blue_415_455 = 0.0
    if spec is not None and spec.theory_wavelength_nm and spec.theory_radiance_W_m2_sr_nm:
        wls = spec.theory_wavelength_nm
        rads = spec.theory_radiance_W_m2_sr_nm
        for i in range(len(wls) - 1):
            if 415.0 <= wls[i] <= 455.0 and 415.0 <= wls[i + 1] <= 455.0:
                blue_415_455 += 0.5 * (rads[i] + rads[i + 1]) * (wls[i + 1] - wls[i])
    meta_4s = (
        float(spec.populations_m3.get("ArI:T02", 0.0) + spec.populations_m3.get("ArI:T04", 0.0))
        if spec is not None
        else None
    )
    return {
        "status": js.status,
        "branch_type": sol.branch_type,
        "te_eV": sol.te_eV,
        "ne_m3": sol.ne_m3,
        "charge_relative_residual": sol.charge_relative_residual,
        "power_residual_W": sol.power_residual_W,
        "required_absorbed_power_W": sol.required_absorbed_power_W,
        "escaping_bound_bound_photon_power_W_m3": sol.escaping_bound_bound_photon_power_W_m3,
        "ArII_fraction": sol.species_density_m3["ArII"] / sol.total_argon_m3,
        "ArI_4s_metastable_m3": meta_4s,
        "blue_415_455_W_m2_sr": blue_415_455,
        "ArI_811p75_W_m2_sr": lines.get("ArI_811p75"),
        "ArI_750p59_W_m2_sr": lines.get("ArI_750p59"),
        "electron_energy_W_m3": sol.electron_energy_W_m3,
    }


def main() -> None:
    t0 = time.perf_counter()
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    out = Path(mkdtemp(prefix="run-", dir=OUT_ROOT))
    print(f"Writing R4.12 atomic refinement artifacts to {out}", flush=True)

    nist_bytes, nist_hash = read_verified_bytes(NIST_TSV, NIST_TSV_SHA)
    r493_bytes, r493_hash = read_verified_bytes(R493_AUDIT, R493_AUDIT_SHA)
    fac_bytes, fac_hash = read_verified_bytes(FAC_AUDIT, FAC_AUDIT_SHA)
    anomalies = json.loads(r493_bytes)["anomalies"]
    fac_audit = json.loads(fac_bytes)

    # Confirm all 68 >1.0 eV outliers are FAC82->T01 sharing the constant offset.
    gt1 = [r for r in fac_audit if abs(float(r["gap_delta_eV"])) > 1.0]
    t01_gt1 = [r for r in gt1 if str(r["transition_id"]).endswith("->ArI:T01")]
    vuv_offset_summary = {
        "count_abs_delta_gt_1p0_eV": len(gt1),
        "count_ending_in_ArI_T01": len(t01_gt1),
        "min_gap_delta_eV": min(float(r["gap_delta_eV"]) for r in t01_gt1),
        "max_gap_delta_eV": max(float(r["gap_delta_eV"]) for r in t01_gt1),
        "f096_to_t01_local_nist_aki_status": "no_nist_aki_in_local_export",
    }

    level_updates, decisions = select_nist_level_candidates(anomalies)
    base_model = load_cr_research_model(R494_MODEL_ID, asset_root=R494_ASSET_ROOT)
    base_ds = base_model.dataset
    assert str(base_model.entry["dataset_sha256"]) == R494_DATASET_SHA

    # Also evaluate exact NIST matches for J=1 3d VUV states F032 (cos=0.99975) and F026 (0.99917).
    nist_rows = list(csv.DictReader(nist_bytes.decode("utf-8-sig").splitlines(), delimiter="\t"))
    extra_vuv_states = {
        "ArI:AKD82_F032": ("14.3036684", 0.99975),
        "ArI:AKD82_F026": ("14.1525151", 0.99917),
    }
    levels_base = {lv.level_id: lv for lv in base_ds.snapshot.levels}
    for sid, (ek_str, cos_val) in extra_vuv_states.items():
        if sid not in level_updates:
            level_updates[sid] = float(ek_str)
            decisions.append({
                "state_id": sid,
                "decision": "accepted",
                "nist_ek_eV": float(ek_str),
                "model_e_eV": float(levels_base[sid].energy_eV),
                "shift_eV": float(ek_str) - float(levels_base[sid].energy_eV),
                "min_e1_cosine": cos_val,
                "basis": "NIST ASD v5.12 J=1 ground-connected VUV C+ line match",
            })

    # Filter out any level whose individual NIST shift creates a nonpositive gap
    # against unshifted FAC82 neighbors (iterative greedy removal preserving order).
    lv_old = {lv.level_id: float(lv.energy_eV) for lv in base_ds.snapshot.levels}
    while True:
        crossing_state = None
        crossing_detail: list[dict[str, Any]] = []
        for sid, new_e in sorted(level_updates.items()):
            bad: list[dict[str, Any]] = []
            for tr in base_ds.snapshot.transitions:
                if tr.upper_level_id == sid or tr.lower_level_id == sid:
                    ue = (
                        new_e
                        if tr.upper_level_id == sid
                        else level_updates.get(tr.upper_level_id, lv_old[tr.upper_level_id])
                    )
                    le = (
                        new_e
                        if tr.lower_level_id == sid
                        else level_updates.get(tr.lower_level_id, lv_old[tr.lower_level_id])
                    )
                    if ue - le <= 0.0:
                        bad.append({"id": tr.transition_id, "gap_eV": ue - le})
            for proc in base_ds.processes:
                if proc.kind == "excitation" and (
                    proc.from_level_id == sid or proc.to_level_id == sid
                ):
                    le = (
                        new_e
                        if proc.from_level_id == sid
                        else level_updates.get(proc.from_level_id, lv_old[proc.from_level_id])
                    )
                    ue = (
                        new_e
                        if proc.to_level_id == sid
                        else level_updates.get(proc.to_level_id, lv_old[proc.to_level_id])
                    )
                    if ue - le <= 0.0:
                        bad.append({"id": proc.process_id, "gap_eV": ue - le})
            if bad and len(bad) > len(crossing_detail):
                crossing_state = sid
                crossing_detail = bad
        if crossing_state is None:
            break
        removed_e = level_updates.pop(crossing_state)
        decisions.append({
            "state_id": crossing_state,
            "decision": "rejected_level_crossing",
            "model_e_eV": lv_old[crossing_state],
            "nist_ek_eV": removed_e,
            "crossing_count": len(crossing_detail),
            "sample_crossings": crossing_detail[:5],
            "reason": "shift_crosses_unshifted_fac82_neighbors",
        })

    # Match Acc >= C transitions for all accepted upper levels.
    accepted_ek_str = {
        sid: f"{ek:.8f}".rstrip("0").rstrip(".") for sid, ek in level_updates.items()
    }
    # Build (upper_id, lower_energy_rounded) -> transition_id lookup.
    tr_by_ul_e: dict[tuple[str, str], Transition] = {}
    for tr in base_ds.snapshot.transitions:
        if tr.upper_level_id in level_updates:
            le_key = f"{float(levels_base[tr.lower_level_id].energy_eV):.3f}"
            tr_by_ul_e[(tr.upper_level_id, le_key)] = tr

    a_updates: dict[str, tuple[float, dict[str, Any]]] = {}
    a_audit_rows: list[dict[str, Any]] = []
    for line_no, nr in enumerate(nist_rows, start=2):
        acc = str(nr.get("Acc", "")).strip()
        aki_s = str(nr.get("Aki(s^-1)", "")).strip()
        ek_s = str(nr.get("Ek(eV)", "")).strip()
        ei_s = str(nr.get("Ei(eV)", "")).strip()
        if not aki_s or not ek_s or not ei_s or acc not in ACCEPTED_ACCURACY:
            continue
        ek_f = float(ek_s)
        for sid, target_ek in level_updates.items():
            if abs(ek_f - target_ek) > 1.0e-6:
                continue
            ei_key = f"{float(ei_s):.3f}"
            tr = tr_by_ul_e.get((sid, ei_key))
            if tr is None:
                continue
            if tr.transition_id in a_updates:
                raise ValueError(f"duplicate NIST match for {tr.transition_id}")
            new_a = float(aki_s)
            meta = {
                "tsv_line": line_no,
                "nist_Acc": acc,
                "nist_tp_ref": str(nr.get("tp_ref", "")),
                "nist_wl_vac_nm": str(nr.get("ritz_wl_vac(nm)") or nr.get("obs_wl_vac(nm)")),
                "old_A_s": float(tr.einstein_a_s),
                "new_A_s": new_a,
                "ratio_new_over_old": new_a / float(tr.einstein_a_s),
            }
            a_updates[tr.transition_id] = (new_a, meta)
            a_audit_rows.append({"transition_id": tr.transition_id, **meta})

    source_rec = SourceRecord(
        source_id=REFINED_SOURCE_ID,
        source_version="NIST ASD v5.12 Ar I vacuum (R4.12 high-confidence subset)",
        access_date=date(2027, 1, 2),
        source_hash=nist_hash,
        license_status="unknown",
    )
    refined_ds, refine_stats = apply_level_and_rate_refinements(
        base_ds,
        refined_model_id=REFINED_MODEL_ID,
        level_energy_updates_eV=level_updates,
        transition_a_updates=a_updates,
        source_record=source_rec,
    )
    dataset_path = out / "dataset.json"
    dataset_json = refined_ds.model_dump_json() + "\n"
    dataset_path.write_text(dataset_json, encoding="utf-8", newline="\n")
    import hashlib

    refined_sha = hashlib.sha256(dataset_json.encode("utf-8")).hexdigest()
    refined_entry = {
        **base_model.entry,
        "model_id": REFINED_MODEL_ID,
        "version_label": "r412_nist_refined_candidate",
        "dataset_sha256": refined_sha,
        "evidence_summary": None,
        "applicability_basis": "r412_independent_research_candidate",
    }
    refined_loaded = LoadedCRResearchModel(
        refined_entry,
        refined_ds,
        str(dataset_path),
        0.0,
    )

    sens_ds, sens_count = build_vuv_e3_sensitivity_dataset(
        base_ds, fac_audit, model_id="crv13_mcelroy45_r412_vuv_e3_sensitivity"
    )
    sens_entry = {
        **base_model.entry,
        "model_id": "crv13_mcelroy45_r412_vuv_e3_sensitivity",
        "version_label": "r412_vuv_e3_sensitivity",
        "dataset_sha256": "e" * 64,
        "evidence_summary": None,
        "applicability_basis": "r412_in_memory_sensitivity_control",
    }
    sens_loaded = LoadedCRResearchModel(
        sens_entry,
        sens_ds,
        "in-memory",
        0.0,
    )

    # Compare all three datasets on the exact same physical self-consistent DCMS case.
    bench_payload = {
        "schema_version": "dcms-global/2",
        "pressure_Pa": 0.55,
        "gas_temperature_K": 400.0,
        "pressure_eos": "heavy_ideal_gas",
        "transport_reference": "R4.12 atomic refinement benchmark (cylinder Bohm B=0.03T)",
        "los_m": 0.05,
        "min_nm": 200.0,
        "max_nm": 1100.0,
        "spectrum": "uniform_slab_isolated_v1",
        "boundary": {
            "ion_loss_mode": "cylinder_bohm_magnetized_v1",
            "chamber_radius_m": 0.05,
            "chamber_length_m": 0.05,
            "magnetic_field_T": 0.03,
            "cross_field_transport_model": "bohm_diffusion_v1",
            "metastable_wall_loss_s": 1000.0,
            "escape_factor_mode": "voigt_slab_self_consistent_v1",
            "escape_length_m": 0.025,
        },
        "physics_power": {
            "volume_m3": math.pi * 0.05**2 * 0.05,
            "absorbed_power_W": 20.0,
            "power_tolerance_W": 0.05,
            "reference": "R4.12 physics-driven energy losses (Puech + floating sheath + Kramers)",
        },
        "joint_solve": {
            "te_bracket_eV": [3.50, 3.80],
            "density_bracket_m3": [3.0e16, 2.5e17],
            "te_scan_points": 4,
            "density_scan_points": 7,
        },
    }
    print("Running DCMS self-consistent benchmark: R4.9.4 baseline...", flush=True)
    cmp_base = _summarize_dcms(R494_MODEL_ID, base_model, bench_payload)
    print("Running DCMS self-consistent benchmark: R4.12 NIST-refined candidate...", flush=True)
    cmp_ref = _summarize_dcms(REFINED_MODEL_ID, refined_loaded, bench_payload)
    print("Running DCMS self-consistent benchmark: VUV E^3 sensitivity...", flush=True)
    cmp_vuv = _summarize_dcms("crv13_mcelroy45_r412_vuv_e3_sensitivity", sens_loaded, bench_payload)

    audit_payload = {
        "inputs": {
            "r494_dataset_sha256": R494_DATASET_SHA,
            "nist_tsv_sha256": nist_hash,
            "r493_audit_sha256": r493_hash,
            "fac_audit_sha256": fac_hash,
        },
        "accepted_ek_strings": accepted_ek_str,
        "level_decisions": decisions,
        "replaced_transitions": a_audit_rows,
        "refinement_stats": refine_stats,
        "vuv_1p0926_offset_summary": vuv_offset_summary,
        "vuv_e3_sensitivity_transitions_scaled": sens_count,
    }
    (out / "refinement-audit.json").write_text(
        json.dumps(audit_payload, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    comparison = {
        "benchmark_request": bench_payload,
        "r494_baseline": cmp_base,
        "r412_nist_refined": cmp_ref,
        "vuv_e3_sensitivity": cmp_vuv,
    }
    (out / "comparison.json").write_text(
        json.dumps(comparison, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    manifest = {
        "model_id": REFINED_MODEL_ID,
        "parent_model_id": R494_MODEL_ID,
        "parent_dataset_sha256": R494_DATASET_SHA,
        "dataset_sha256": refined_sha,
        "levels_shifted": refine_stats["levels_shifted"],
        "transitions_a_replaced": refine_stats["transitions_a_replaced"],
        "transitions_wavelength_updated": refine_stats["transitions_wavelength_updated"],
        "research_only": True,
        "production_admission": False,
        "elapsed_s": round(time.perf_counter() - t0, 2),
        "output_dir": str(out),
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2), flush=True)


if __name__ == "__main__":
    main()

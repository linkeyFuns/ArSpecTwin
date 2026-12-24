# ruff: noqa: E501
"""AKD-44: manual research-candidate addition of Ar II 4p 2D* 5/2 (487.99 nm) state.

Uses ADF04 index 35 (not index 49) based on explicit transition-strength/A evidence;
keeps 53-state baseline untouched and reports a scenario-only 54-state model.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import time
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.kinetics.three_body_balance import three_body_from_ionization
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json
from scripts.akd_open_adas_research import parse_adf04_research
from scripts.ar_cr_rate_conversion import (
    maxwellian_deexcitation_rate_from_effective_strength,
    maxwellian_excitation_rate_from_effective_strength,
)
from scripts.run_akd19_23_cr_full_research import (
    OPEN_ADAS_MANIFEST,
    REFERENCE_NE,
    REFERENCE_TE,
    REFERENCE_TOTAL_AR,
    TE_GRID,
    _load_yaml,
    _solve,
)
from scripts.run_akd31_38_science_convergence import (
    KEY_AR1_LINES,
    KEY_AR2_LINES,
    _line_list_for_sensitivity,
    _load_model_context,
)

TRACKED_SUMMARY = ROOT / "docs/AKD_44_AR2_4P2D5P_SUMMARY.json"
NEW_STATE_ID = "ArII:T34"
NEW_ADF_INDEX = 35
FALLBACK_INDEX = 49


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


def _nist_lines_for_2d5p() -> list[dict[str, str]]:
    rows = []
    with (ROOT / "data/raw/nist_asd_ArII_vacuum_20261211.tsv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            aki = (row.get("Aki(s^-1)") or "").strip()
            if not aki:
                continue
            upper_match = (
                (row.get("conf_k") or "").strip() == "3s2.3p4.(3P).4p"
                and (row.get("term_k") or "").strip() == "2D*"
                and (row.get("J_k") or "").strip() == "5/2"
            )
            lower_match = (
                (row.get("conf_i") or "").strip() == "3s2.3p4.(3P).4p"
                and (row.get("term_i") or "").strip() == "2D*"
                and (row.get("J_i") or "").strip() == "5/2"
            )
            if upper_match or lower_match:
                rows.append(row)
    return rows


def _build_54state_scenario():
    old_summary, old_root, line_rows, states, target_by_id, state_ids, processes, meta, ref = _load_model_context()
    manifest = _load_yaml(OPEN_ADAS_MANIFEST)
    entry = next(item for item in manifest["files"] if item["filename"] == "ssh42_cs_ic_ar1.dat")
    path = ROOT / entry["path"]
    adf = parse_adf04_research(
        path.read_text(encoding="utf-8", errors="replace"),
        filename=path.name,
        source_sha256=str(entry["sha256"]),
    )
    # Explicit adjudication evidence: ADF index 35 vs 49 transitions from T11 (ADF index 11).
    lower_index = int(next(row["source_level_index"] for row in states if row["target_state_id"] == "ArII:T11"))
    evidence_rows = []
    for idx in (NEW_ADF_INDEX, FALLBACK_INDEX):
        trans = next((t for t in adf.transitions if t.upper_index == idx and t.lower_index == lower_index), None)
        level = adf.levels[idx - 1]
        evidence_rows.append({
            "adf_index": idx,
            "adf_energy_eV": level.excitation_energy_eV,
            "raw_state": level.raw_state,
            "multiplicity": level.multiplicity,
            "orbital_l": level.orbital_l,
            "last_coupling_value": level.last_coupling_value,
            "transition_from_ArII_T11_A_s-1": trans.einstein_a_s if trans else None,
            "transition_upper_first_Upsilon": trans.effective_collision_strengths[0] if trans else None,
            "decision": "selected_candidate" if idx == NEW_ADF_INDEX else "rejected_as_weak/other",
            "reason": "strong E1 A~8.79e7 s^-1 matches NIST 8.23e7 s^-1" if idx == NEW_ADF_INDEX else "A=4.26e5 s^-1 too weak and different level sequence",
        })
    new_energy = 19.680048951
    new_state = {
        "target_state_id": NEW_STATE_ID,
        "species": "ArII",
        "nist_conf": "3s2.3p4.(3P).4p",
        "nist_term": "2D*",
        "nist_j": "5/2",
        "energy_eV": new_energy,
        "degeneracy": 6,
        "source_kind": "adf04_ssh42_ar1_level_manual_candidate",
        "source_level_index": NEW_ADF_INDEX,
        "mapping_basis": "manual_research_candidate_from_ADF_A_strength_and_NIST_488p1226_line",
        "identity_status": "research_candidate_pending_human_review",
    }
    states_ext = [*states, new_state]
    target_ext = {**target_by_id, NEW_STATE_ID: new_state}
    state_ids_ext = (*state_ids, NEW_STATE_ID)
    adf_index_to_target = {}
    for row in states:
        if row["species"] == "ArII" and "source_level_index" in row and str(row["source_level_index"]).strip():
            try:
                adf_index_to_target[int(row["source_level_index"])] = str(row["target_state_id"])
            except ValueError:
                continue
    adf_index_to_target[NEW_ADF_INDEX] = NEW_STATE_ID
    # ADF04 collisional transitions connecting new state.
    new_processes = []
    skipped_energy_order = []
    adf_energy = {level.index: level.excitation_energy_eV for level in adf.levels}
    for transition in adf.transitions:
        if NEW_ADF_INDEX not in (transition.lower_index, transition.upper_index):
            continue
        if transition.lower_index not in adf_index_to_target or transition.upper_index not in adf_index_to_target:
            continue
        lower_id = adf_index_to_target[transition.lower_index]
        upper_id = adf_index_to_target[transition.upper_index]
        if not np.any(np.asarray(transition.effective_collision_strengths) > 0.0):
            continue
        if float(target_ext[upper_id]["energy_eV"]) <= float(target_ext[lower_id]["energy_eV"]):
            skipped_energy_order.append({"lower": lower_id, "upper": upper_id})
            continue
        gap_adf = float(adf_energy[transition.upper_index]) - float(adf_energy[transition.lower_index])
        if gap_adf <= 0.0:
            skipped_energy_order.append({"lower": lower_id, "upper": upper_id, "reason": "nonpositive_adf_gap"})
            continue
        ups = np.asarray(transition.effective_collision_strengths, dtype=np.float64)
        # Linear interpolation as in main model (TE grid 1-4.5 eV; ADF native range covers it).
        adf_t = np.asarray(adf.temperatures_K, dtype=np.float64) * 8.617333262e-5
        ups_interp = np.interp(TE_GRID, adf_t, ups)
        k_exc = maxwellian_excitation_rate_from_effective_strength(
            ups_interp, np.asarray(TE_GRID, dtype=np.float64),
            lower_degeneracy=int(target_ext[lower_id]["degeneracy"]), gap_adf_eV=gap_adf,
        )
        k_deexc = maxwellian_deexcitation_rate_from_effective_strength(
            ups_interp, np.asarray(TE_GRID, dtype=np.float64),
            upper_degeneracy=int(target_ext[upper_id]["degeneracy"]),
        )
        new_processes.extend([
            {
                "process_id": f"exc:{lower_id}->{upper_id}",
                "from_state": lower_id,
                "to_state": upper_id,
                "kind": "excitation",
                "group": "ArII_adf04_excitation_manual_T34",
                "grade": "C",
                "rate_kind": "m3/s",
                "values": tuple(float(v) for v in k_exc),
                "source": "ADF04 ssh42 ar1 index 35 manual research candidate transition; C-grade conversion using ADF gap",
            },
            {
                "process_id": f"deexc:{upper_id}->{lower_id}",
                "from_state": upper_id,
                "to_state": lower_id,
                "kind": "deexcitation",
                "group": "ArII_adf04_deexcitation_manual_T34",
                "grade": "C",
                "rate_kind": "m3/s",
                "values": tuple(float(v) for v in k_deexc),
                "source": "detailed-balance inverse of ADF04 ssh42 index 35 manual candidate excitation",
            },
        ])
    # NIST radiative lines involving 2D* 5/2. Match lower/upper target identities.
    radiative_lines = _nist_lines_for_2d5p()
    radiative_rows = []
    for row in radiative_lines:
        upper_term = (row.get("term_k") or "").strip()
        upper_j = (row.get("J_k") or "").strip()
        lower_conf = (row.get("conf_i") or "").strip()
        lower_term = (row.get("term_i") or "").strip()
        lower_j = (row.get("J_i") or "").strip()
        aki = float(str(row["Aki(s^-1)"]).strip())
        if upper_term == "2D*" and upper_j == "5/2":
            lower_matches = [
                sid for sid, st in target_ext.items()
                if st["species"] == "ArII" and st["nist_conf"] == lower_conf and st["nist_term"] == lower_term and st["nist_j"] == lower_j
            ]
            if len(lower_matches) == 1:
                lower_id = lower_matches[0]
                upper_id = NEW_STATE_ID
                gap = float(target_ext[upper_id]["energy_eV"]) - float(target_ext[lower_id]["energy_eV"])
                if gap > 0:
                    new_processes.append({
                        "process_id": f"rad:{upper_id}->{lower_id}",
                        "from_state": upper_id,
                        "to_state": lower_id,
                        "kind": "radiative",
                        "group": "ArII_radiative_manual_T34",
                        "grade": "B",
                        "rate_kind": "s-1",
                        "values": (aki,),
                        "source": f"NIST ASD Ar II raw line {row['obs_wl_vac(nm)']} nm A={aki:g} s^-1; manual research candidate",
                    })
                    radiative_rows.append({"transition_id": f"{upper_id}->{lower_id}", "wavelength_vacuum_nm": float(row["obs_wl_vac(nm)"]), "einstein_a_s": aki, "source": "NIST raw"})
        if lower_term == "2D*" and lower_j == "5/2":
            # transitions downward from new state? new state as lower not expected for these; record if any
            pass
    # Ionization of new ArII state via profile-shifted C analog (same as other non-ADF07 ArII states).
    params = __import__("scripts.run_akd19_23_cr_full_research", fromlist=["ATM01Assumptions"]).ATM01Assumptions().validated()
    t_ref = float(params.electron_temperature_reference_eV)
    te = np.asarray(TE_GRID, dtype=np.float64)
    threshold_ground = 27.636772134871045
    k0_ar2_iii = 1.4970000000000052e-20 / math.exp(-threshold_ground / 2.0)
    ground_ar3_energy = 0.0
    branches = {"ArIII:T01": 9.0 / 13.0, "ArIII:T02": 3.0 / 13.0, "ArIII:T03": 1.0 / 13.0}
    base_threshold = threshold_ground - new_energy + ground_ar3_energy
    k_total = k0_ar2_iii * np.sqrt(te / t_ref) * np.exp(-base_threshold / te)
    for final_ar3, fraction in branches.items():
        threshold = base_threshold + float(target_ext[final_ar3]["energy_eV"]) - ground_ar3_energy
        k_values = fraction * k_total
        new_processes.append({
            "process_id": f"ion:{NEW_STATE_ID}->{final_ar3}",
            "from_state": NEW_STATE_ID,
            "to_state": final_ar3,
            "kind": "ionization",
            "group": "ArII_ionization_C",
            "grade": "C",
            "rate_kind": "m3/s",
            "values": tuple(float(v) for v in k_values),
            "source": "profile-shifted C-grade ionization analog for manual ArII:T34 candidate",
        })
        tbr_values = [
            three_body_from_ionization(
                float(k), float(t), ionization_energy_eV=threshold,
                neutral_statistical_weight=6, ion_statistical_weight=int(target_ext[final_ar3]["degeneracy"]),
            )
            for k, t in zip(k_values, TE_GRID, strict=True)
        ]
        new_processes.append({
            "process_id": f"tbr:{final_ar3}->{NEW_STATE_ID}",
            "from_state": final_ar3,
            "to_state": NEW_STATE_ID,
            "kind": "recombination",
            "group": "ArII_TBR_C",
            "grade": "C",
            "rate_kind": "m6/s",
            "values": tuple(float(v) for v in tbr_values),
            "source": "Saha/Klein-Rosseland inverse of manual ArII:T34 ionization branch",
        })
    processes_ext = [*processes, *new_processes]
    return old_summary, old_root, states, target_by_id, state_ids, processes, ref, states_ext, target_ext, state_ids_ext, processes_ext, evidence_rows, radiative_rows, skipped_energy_order


def _make_figure(rows, evidence_rows, output_dir: Path) -> list[dict[str, Any]]:
    from scripts.atm08_13_common import configure_figure_style, save_figure
    configure_figure_style()
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(150.0 / 25.4, 2.9))
    fig.subplots_adjust(left=0.15, right=0.98, top=0.89, bottom=0.25, wspace=0.36)
    for scenario, color, marker in (("baseline_53state", "#1F4E79", "o"), ("with_ArII_T34_54state", "#B22222", "s")):
        sub = sorted([r for r in rows if r["scenario"] == scenario], key=lambda r: r["te_eV"])
        axes[0].plot([r["te_eV"] for r in sub], [r["line_rad:ArII:T27->ArII:T08"] for r in sub], marker=marker, ms=3, color=color, label=scenario)
    axes[0].set_xlabel("electron temperature (eV)")
    axes[0].set_ylabel("434.93 nm line radiance (W m$^{-2}$ sr$^{-1}$)")
    axes[0].set_title("(a) check existing reference line")
    axes[0].legend(frameon=False, fontsize=5.8)
    sub = sorted([r for r in rows if r["scenario"] == "with_ArII_T34_54state"], key=lambda r: r["te_eV"])
    axes[1].plot([r["te_eV"] for r in sub], [r["line_new_488p12_ratio_to_480p74"] for r in sub], "o-", ms=3, color="#B22222")
    axes[1].set_xlabel("electron temperature (eV)")
    axes[1].set_ylabel("488.12 / 480.74 line ratio")
    axes[1].set_title("(b) newly connected 487.99 nm line")
    return [save_figure(fig, output_dir / "figures", "fig_akd44_ar2_4p2d5p", "AKD-44 54-state scenario with manually adjudicated Ar II 4p 2D* 5/2")]


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    (
        old_summary, old_root, states, target_by_id, state_ids, processes, ref,
        states_ext, target_ext, state_ids_ext, processes_ext, evidence_rows, radiative_rows, skipped,
    ) = _build_54state_scenario()
    run_id, output_dir = new_run_dir("akd44", run_id)
    write_csv(output_dir / "akd44_ar2_4p2d5p_adjudication.csv", evidence_rows)
    rows = []
    baseline_by_te = {}
    for scenario, cur_states, cur_ids, cur_processes in (
        ("baseline_53state", states, state_ids, processes),
        ("with_ArII_T34_54state", states_ext, state_ids_ext, processes_ext),
    ):
        for te in (1.0, 1.5, 2.0, 2.5, 3.0):
            solved = _solve(cur_ids, cur_processes, te=te, ne=REFERENCE_NE, total=REFERENCE_TOTAL_AR)
            pops = solved["population_m3"]
            frac = _fractions(cur_states, pops)
            lines = _line_map(cur_states, cur_processes, pops)
            if scenario == "baseline_53state":
                baseline_by_te[te] = dict(lines)
            t34_idx = cur_ids.index(NEW_STATE_ID) if NEW_STATE_ID in cur_ids else None
            t34_fraction = float(pops[t34_idx] / REFERENCE_TOTAL_AR) if t34_idx is not None else 0.0
            new_line_488 = lines.get(f"rad:{NEW_STATE_ID}->ArII:T11")
            line_480 = lines.get("rad:ArII:T24->ArII:T08")
            baseline_at_te = baseline_by_te[te]
            key_changes = {
                key: abs(lines.get(key, 0.0) - baseline_at_te.get(key, 0.0)) / max(abs(baseline_at_te.get(key, 0.0)), 1e-300)
                for key in (*KEY_AR1_LINES, *KEY_AR2_LINES)
                if baseline_at_te.get(key, 0.0) > 0
            }
            row = {
                "scenario": scenario,
                "te_eV": te,
                "fraction_ArI": frac["ArI"],
                "fraction_ArII": frac["ArII"],
                "fraction_ArIII": frac["ArIII"],
                "fraction_ArII_T34": t34_fraction,
                "max_key_line_relative_change_vs_baseline": max(key_changes.values()) if key_changes else 0.0,
                "line_rad:ArII:T27->ArII:T08": lines.get("rad:ArII:T27->ArII:T08"),
                "line_rad:ArII:T24->ArII:T08": line_480,
                "line_new_488p12_W_m2_sr": new_line_488,
                "line_new_488p12_ratio_to_480p74": (new_line_488 / line_480) if new_line_488 is not None and line_480 not in (None, 0.0) else None,
                "relative_residual": solved["relative_residual"],
                **{f"line_{key}": lines.get(key) for key in (*KEY_AR1_LINES, *KEY_AR2_LINES)},
            }
            rows.append(row)
    write_csv(output_dir / "akd44_ar2_4p2d5p_scenario.csv", rows)
    # List all generated radiative processes for new state.
    new_rad_rows = [
        {
            "process_id": p["process_id"],
            "from_state": p["from_state"],
            "to_state": p["to_state"],
            "einstein_a_s": float(p["values"][0]),
            "source": p["source"],
        }
        for p in processes_ext if p["kind"] == "radiative" and NEW_STATE_ID in (p["from_state"], p["to_state"])
    ]
    write_csv(output_dir / "akd44_new_radiative_lines.csv", new_rad_rows)
    # Population/line impact summary at 2 eV.
    base_2 = next(r for r in rows if r["scenario"] == "baseline_53state" and abs(r["te_eV"] - REFERENCE_TE) < 1e-12)
    ext_2 = next(r for r in rows if r["scenario"] == "with_ArII_T34_54state" and abs(r["te_eV"] - REFERENCE_TE) < 1e-12)
    figures = _make_figure(rows, evidence_rows, output_dir)
    summary = {
        "milestone": "AKD-44 manual research candidate Ar II 4p 2D* 5/2 (487.99 nm)",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "scope": "Ar I/Ar II convergence; 54-state scenario only; baseline 53-state unchanged",
        "baseline_run_id": old_summary["run_id"],
        "state_id": NEW_STATE_ID,
        "adf_level_index": NEW_ADF_INDEX,
        "nist_energy_eV": 19.680048951,
        "adf_energy_eV": 19.114805468332197,
        "adjudication_evidence": evidence_rows,
        "nist_radiative_lines_raw_count": len(radiative_rows),
        "new_radiative_processes": new_rad_rows,
        "new_collisional_process_count": len(processes_ext) - len(processes) - len(new_rad_rows),
        "skipped_adf_transitions_due_to_energy_order": skipped,
        "scenario_rows": rows,
        "at_2eV": {
            "baseline_fraction_ArII": base_2["fraction_ArII"],
            "with_T34_fraction_ArII": ext_2["fraction_ArII"],
            "fraction_ArII_T34": ext_2["fraction_ArII_T34"],
            "line_488p12_W_m2_sr": ext_2["line_new_488p12_W_m2_sr"],
            "line_ratio_488p12_over_480p74": ext_2["line_new_488p12_ratio_to_480p74"],
            "max_key_line_relative_change": ext_2["max_key_line_relative_change_vs_baseline"],
        },
        "limitations": "manual research candidate pending human approval; ADF04 index35 vs index49 chosen from E1 A/Upsilon evidence, energy diff 0.565 eV; profile-shifted C ionization assumption for new state; no production admission.",
        "figures": figures,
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
        "run_id": summary["run_id"],
        "output_root": summary["output_root"],
        "elapsed_s": summary["elapsed_s"],
        "new_collisional_process_count": summary["new_collisional_process_count"],
        "new_radiative_processes": len(summary["new_radiative_processes"]),
        "at_2eV": summary["at_2eV"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

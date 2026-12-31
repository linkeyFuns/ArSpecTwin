"""R4.9.2 WP2: E1-verified Puech 3d/5s/5p audit, 4s/4p->AKD82 calibration, and ADF15 isolation.

Audits local LXCat Puech ground->3d/5s/5p cross sections (reusing the shared
``maxwellian_rate_from_cross_section`` helper) against R4.7 energy-calibrated
FAC DW rates and NIST ASD E1 branching fingerprints. Also performs a read-only
audit of frozen ``5p->4s`` A-values labeled ``nist-radiative``, evaluates
counterfactuals C0..C4 (+ C4_plus_tierB) with ADF15 coronal+cascade isolation,
and builds the independent research candidate
``crv13_mcelroy45_r492_physics_candidate`` (Tier-A uniquely mapped Puech only,
zero lumped-pair heuristics, zero tuning to ADF15).
"""

from __future__ import annotations

import argparse
import csv
import io
import json
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.adf_parsers import fixed_configuration_parity
from arspectwin.atomic.data_hub.cross_section_rates import maxwellian_rate_from_cross_section
from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels, parse_fac_rate_table
from arspectwin.atomic.data_hub.records import CrossSectionData
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.io import read_verified_bytes
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.atomic_dataset_solver import (
    require_solution_acceptance,
    solve_atomic_kinetic_dataset,
)
from arspectwin.schemas import SourceRecord, Transition
from scripts.ar_cr_rate_conversion import detailed_balance_deexcitation_rate
from scripts.r42_external_verification import _interp_grid
from scripts.r44_adf15_comparison import parse_excitation_tables
from scripts.r46_convergence_reassessment import (
    CONDITIONS as STD_CONDITIONS,
)
from scripts.r46_convergence_reassessment import (
    evaluate_dataset,
    write_exclusive_payload,
)
from scripts.r46_keyline_excitation_audit import KEY_TRANSITIONS
from scripts.r47_ce_excitation_calibration import (
    FAC_INDEX_TO_LOW_STATE,
    TE_GRID,
    fac_high_state_id,
    fac_level_values,
)
from scripts.r47_cross_charge_closure import cosine_similarity
from scripts.r492_rydberg_truncation_repair import EXPECTED_R491_SHA256, EXPECTED_V3_SHA256

EXPECTED_PUECH_SHA256 = "8d46eb21c505edba1c30010cd5bfe99f8d456b94f589d57d59effd9b38bec918"
EXPECTED_R47_CE_LEV_SHA256 = "6ac12367f39e91d4eec44b63781640edd14bd1158a80391ea12c2a1d99376866"
EXPECTED_R47_CE_CER_SHA256 = "32644ae7758131d344e517eff57d9f9a7fd4cd797ba317c9446146a5881be642"
EXPECTED_NIST_SHA256 = "674aa396435a4c03ce8964c6fb97bf01bb0c526b06a895934eca7bdb4995ee93"
EXPECTED_ADF15_SHA256 = "c793412b749cd77714a455057bb731137bdc588050e341ad76f17dcd7a642389"

PUECH_SOURCE_ID = "r492-lxcat-puech-3d5s5p-unique"
R47_LOW_SOURCE_ID = "r492-fac-1.1.5-4s4p-to-akd82-calibrated"
CANDIDATE_MODEL_ID = "crv13_mcelroy45_r492_physics_candidate"
ACCESS_DATE = date(2026, 12, 31)
ADF15_CONDITIONS = ((1.0, 1e16), (1.0, 1e18), (1.5, 1e17))
ADF15_SELECTORS = {"ArI_750p59": 1, "ArI_811p75": 11}
TOTAL_AR_M3 = 1.0e18
GROUND = "ArI:T01"
MIN_E1_COSINE = 0.70

# Exact Puech 1-based excitation index -> (tier, config, 2J, NIST energy eV, Racah label)
PUECH_SPEC: dict[int, tuple[str, str, int, list[tuple[str, int, float, str]]]] = {
    15: ("tier_a", "3p5.3d1", 0, [("3p5.3d1", 0, 13.84504, "3d[1/2]0")]),
    16: ("tier_a", "3p5.3d1", 2, [("3p5.3d1", 2, 13.86367, "3d[1/2]1")]),
    17: ("tier_a", "3p5.3d1", 4, [("3p5.3d1", 4, 13.90345, "3d[3/2]2")]),
    18: ("tier_a", "3p5.3d1", 8, [("3p5.3d1", 8, 13.97924, "3d[7/2]4")]),
    19: ("tier_a", "3p5.3d1", 6, [("3p5.3d1", 6, 14.01274, "3d[7/2]3")]),
    20: (
        "tier_b_lumped",
        "mixed_3d_5s",
        4,
        [("3p5.3d1", 4, 14.06303, "3d[5/2]2"), ("3p5.5s1", 4, 14.06830, "5s[3/2]2")],
    ),
    21: ("tier_a", "3p5.5s1", 2, [("3p5.5s1", 2, 14.08997, "5s[3/2]1")]),
    22: ("tier_a", "3p5.3d1", 2, [("3p5.3d1", 2, 14.15252, "3d[3/2]1")]),
    23: ("tier_a", "3p5.3d1", 4, [("3p5.3d1", 4, 14.21367, "3d'[5/2]2")]),
    24: (
        "tier_b_lumped",
        "3p5.3d1",
        -1,
        [("3p5.3d1", 4, 14.23402, "3d'[3/2]2"), ("3p5.3d1", 6, 14.23611, "3d'[5/2]3")],
    ),
    25: ("tier_a", "3p5.5s1", 2, [("3p5.5s1", 2, 14.25509, "5s'[1/2]1")]),
    26: ("tier_a", "3p5.3d1", 2, [("3p5.3d1", 2, 14.30367, "3d'[3/2]1")]),
    27: ("tier_a", "3p5.5p1", 2, [("3p5.5p1", 2, 14.46400, "5p[1/2]1")]),
    28: ("tier_a", "3p5.5p1", 6, [("3p5.5p1", 6, 14.49905, "5p[5/2]3")]),
    29: ("tier_a", "3p5.5p1", 4, [("3p5.5p1", 4, 14.50607, "5p[5/2]2")]),
    30: ("tier_a", "3p5.5p1", 2, [("3p5.5p1", 2, 14.52491, "5p[3/2]1")]),
    31: ("tier_a", "3p5.5p1", 4, [("3p5.5p1", 4, 14.52891, "5p[3/2]2")]),
    32: ("tier_a", "3p5.5p1", 0, [("3p5.5p1", 0, 14.57595, "5p[1/2]0")]),
    33: ("tier_a", "3p5.5p1", 2, [("3p5.5p1", 2, 14.68065, "5p'[3/2]1")]),
    34: ("tier_a", "3p5.5p1", 2, [("3p5.5p1", 2, 14.68712, "5p'[1/2]1")]),
    35: ("tier_a", "3p5.5p1", 4, [("3p5.5p1", 4, 14.68829, "5p'[3/2]2")]),
    36: ("tier_a", "3p5.5p1", 0, [("3p5.5p1", 0, 14.73812, "5p'[1/2]0")]),
}


def parse_puech_excitations(path: Path) -> list[dict[str, Any]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    entries: list[dict[str, Any]] = []
    i = 0
    while i < len(lines):
        if lines[i].strip() == "EXCITATION":
            target = lines[i + 1].strip()
            threshold = float(lines[i + 2].strip().split()[0])
            j = i + 3
            while j < len(lines) and not lines[j].startswith("-----"):
                j += 1
            j += 1
            energies: list[float] = []
            sigmas: list[float] = []
            while j < len(lines) and not lines[j].startswith("-----"):
                stripped = lines[j].strip()
                if stripped:
                    parts = stripped.split()
                    if len(parts) >= 2:
                        e_val, s_val = float(parts[0]), float(parts[1])
                        if e_val < 0.0 or s_val < 0.0:
                            raise ValueError(f"negative Puech datum in {target}: {e_val}, {s_val}")
                        energies.append(e_val)
                        sigmas.append(s_val)
                j += 1
            if len(energies) < 2 or any(
                energies[k] >= energies[k + 1] for k in range(len(energies) - 1)
            ):
                raise ValueError(f"non-monotonic Puech energy grid in {target}")
            idx = len(entries) + 1
            cs = CrossSectionData(
                source_id="lxcat-puech-local",
                process_id=f"puech_exc:{idx}",
                species="ArI",
                charge=0,
                process="excitation",
                target=target,
                threshold_eV=threshold,
                energy_grid_eV=tuple(energies),
                cross_section_m2=tuple(sigmas),
                source_unit="eV; m^2",
                canonical_unit="eV; m^2",
                conversion_factor_to_si=1.0,
                mapping_status="audit_pending_e1_match",
            )
            rates = tuple(maxwellian_rate_from_cross_section(cs, te) for te in TE_GRID)
            entries.append({
                "puech_index": idx,
                "target": target,
                "threshold_eV": threshold,
                "n_points": len(energies),
                "e_range_eV": [energies[0], energies[-1]],
                "rates_m3_s": rates,
            })
            i = j + 1
        else:
            i += 1
    if len(entries) != 40:
        raise ValueError(f"expected 40 Puech excitation tables, got {len(entries)}")
    return entries


def parse_nist_lower_branches(
    nist_text: str, dataset: AtomicKineticDataset,
) -> tuple[dict, dict]:
    """Map NIST upper level (cfg, 2J, E_eV) -> {model_lower_state_id: A_s^-1}."""
    low_levels = [
        lv for lv in dataset.snapshot.levels
        if lv.level_id.startswith("ArI:T")
    ]

    def match_low(ei: float, ji: str) -> str | None:
        two_j = int(round(2.0 * float(ji)))
        hits = [
            lv.level_id for lv in low_levels
            if lv.degeneracy == two_j + 1 and abs(lv.energy_eV - ei) < 0.02
        ]
        return hits[0] if len(hits) == 1 else None

    branches: dict[tuple[str, int, float], dict[str, float]] = defaultdict(dict)
    references: dict[tuple[str, int, float], dict[str, list[dict]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for lineno, row in enumerate(csv.DictReader(io.StringIO(nist_text), delimiter="\t"), 2):
        cfk = row["conf_k"].strip('" ')
        a_str, ek_str, ei_str, jk_str, ji_str = (
            row[field].strip('" ') for field in ("Aki(s^-1)", "Ek(eV)", "Ei(eV)", "J_k", "J_i")
        )
        if not (a_str and ek_str and ei_str and jk_str and ji_str):
            continue
        tag = cfk.rsplit(".", 1)[-1]
        if tag not in ("3d", "5s", "5p"):
            continue
        lower_id = match_low(float(ei_str), ji_str)
        if lower_id is None:
            continue
        key = (f"3p5.{tag}1", int(round(2.0 * float(jk_str))), round(float(ek_str), 5))
        branches[key][lower_id] = branches[key].get(lower_id, 0.0) + float(a_str)
        references[key][lower_id].append({
            "tsv_line": lineno,
            **{field: row[field].strip('" ') for field in (
                "conf_i", "term_i", "J_i", "Ei(eV)", "conf_k", "term_k", "J_k", "Ek(eV)",
                "obs_wl_vac(nm)", "ritz_wl_vac(nm)", "unc_ritz_wl", "Aki(s^-1)", "Acc", "Type",
                "tp_ref", "line_ref",
            )},
        })
    return branches, references


def match_akd82_by_e1_fingerprint(
    dataset: AtomicKineticDataset,
    nist_branches: dict[tuple[str, int, float], dict[str, float]],
) -> tuple[dict[tuple[str, int, float], dict[str, Any]], list[dict[str, Any]]]:
    """Match NIST (cfg, 2J, E) targets to unique ArI:AKD82_Fxxx states via E1 cosine."""
    levels = {lv.level_id: lv for lv in dataset.snapshot.levels}
    model_br: dict[str, dict[str, float]] = defaultdict(dict)
    for tr in dataset.snapshot.transitions:
        if tr.upper_level_id.startswith("ArI:AKD82_F") and tr.lower_level_id.startswith("ArI:T"):
            model_br[tr.upper_level_id][tr.lower_level_id] = (
                model_br[tr.upper_level_id].get(tr.lower_level_id, 0.0) + float(tr.einstein_a_s)
            )
    targets = [
        spec for spec_entry in PUECH_SPEC.values() for spec in spec_entry[3]
    ]
    matches: dict[tuple[str, int, float], dict[str, Any]] = {}
    audit_rows: list[dict[str, Any]] = []
    # Collect pairwise cosine matrix per (cfg, 2J) group and solve maximum-weight bijection.
    by_group: dict[tuple[str, int], list[tuple[str, int, float, str]]] = defaultdict(list)
    for cfg, two_j, e_nist, label in targets:
        by_group[(cfg, two_j)].append((cfg, two_j, e_nist, label))

    from itertools import permutations

    for (cfg, two_j), group_targets in sorted(by_group.items()):
        cands = sorted(
            [
                lv.level_id for lv in dataset.snapshot.levels
                if lv.level_id.startswith("ArI:AKD82_F")
                and lv.configuration == cfg
                and lv.degeneracy == two_j + 1
            ],
            key=lambda sid: levels[sid].energy_eV,
        )
        # Look up exact NIST branch dict within 0.002 eV
        nist_vecs: list[dict[str, float]] = []
        for _, _, e_nist, _ in group_targets:
            found = [
                vec for (c, j, e), vec in nist_branches.items()
                if c == cfg and j == two_j and abs(e - e_nist) < 0.002
            ]
            nist_vecs.append(found[0] if found else {})
        if len(cands) == 1 and len(group_targets) == 1:
            sid = cands[0]
            cos = cosine_similarity(nist_vecs[0], model_br[sid]) if nist_vecs[0] else None
            key = (cfg, two_j, group_targets[0][2])
            matches[key] = {
                "state_id": sid, "label": group_targets[0][3],
                "nist_energy_eV": group_targets[0][2], "model_energy_eV": levels[sid].energy_eV,
                "e1_cosine_vs_nist": cos, "match_method": "unique_cfg_2J",
                "nist_has_branches": bool(nist_vecs[0]),
            }
            audit_rows.append(matches[key])
            continue
        # Optimal assignment maximizing sum of E1 cosines (with tie-break on energy proximity)
        best_score = -1.0e9
        best_assign: tuple[str, ...] | None = None
        for perm in permutations(cands, len(group_targets)):
            score = 0.0
            for t_idx, sid in enumerate(perm):
                vec = nist_vecs[t_idx]
                cos = cosine_similarity(vec, model_br[sid]) if vec else 0.0
                e_pen = 1.0e-3 * abs(levels[sid].energy_eV - group_targets[t_idx][2])
                score += cos - e_pen
            if score > best_score:
                best_score = score
                best_assign = perm
        assert best_assign is not None
        for t_idx, sid in enumerate(best_assign):
            cfg_t, tj_t, e_nist, label = group_targets[t_idx]
            vec = nist_vecs[t_idx]
            cos = cosine_similarity(vec, model_br[sid]) if vec else None
            # Also report alternative candidates' cosines for full transparency
            alts = {
                alt: round(cosine_similarity(vec, model_br[alt]), 4) if vec else None
                for alt in cands
            }
            key = (cfg_t, tj_t, e_nist)
            matches[key] = {
                "state_id": sid, "label": label,
                "nist_energy_eV": e_nist, "model_energy_eV": levels[sid].energy_eV,
                "e1_cosine_vs_nist": cos, "candidate_cosines": alts,
                "match_method": "optimal_e1_bijection",
                "nist_has_branches": bool(vec),
            }
            audit_rows.append(matches[key])
    # Assert no two NIST targets mapped to the same AKD82 state
    assigned = [row["state_id"] for row in matches.values()]
    if len(assigned) != len(set(assigned)):
        raise ValueError(f"duplicate AKD82 state assignment: {assigned}")
    return matches, audit_rows


def audit_frozen_5p_3d_transitions(
    dataset: AtomicKineticDataset,
    matches: dict[tuple[str, int, float], dict[str, Any]],
    nist_branches: dict[tuple[str, int, float], dict[str, float]],
    references: dict,
) -> list[dict[str, Any]]:
    """Record raw branch provenance and screen the historical A-value deviations."""
    model_levels = {lv.level_id: lv for lv in dataset.snapshot.levels}
    model_branches: dict[str, list[Transition]] = defaultdict(list)
    for line in dataset.snapshot.transitions:
        model_branches[line.upper_level_id].append(line)
    rows: list[dict[str, Any]] = []
    for (cfg, two_j, e_nist), info in sorted(matches.items()):
        sid = info["state_id"]
        found = [
            (c, j, e) for c, j, e in nist_branches
            if c == cfg and j == two_j and abs(e - e_nist) < 0.002
        ]
        if not found:
            continue
        nvec = nist_branches[found[0]]
        total_a = sum(tr.einstein_a_s for tr in model_branches[sid])
        for tr in model_branches[sid]:
            if tr.lower_level_id not in nvec:
                continue
            nist_a = nvec[tr.lower_level_id]
            ratio = tr.einstein_a_s / nist_a if nist_a > 0 else None
            if ratio is not None and (ratio > 2.0 or ratio < 0.5):
                ref = [r for key in found for r in references[key].get(tr.lower_level_id, ())]
                lo = model_levels[tr.lower_level_id]
                cosine = info["e1_cosine_vs_nist"]
                reasons = []
                if tr.source_id != "nist-radiative":
                    reasons.append("different_model_source")
                elif tr.transition_id.startswith("fac82_rad:"):
                    # The legacy dataset exporter assigned this label to every radiative row.
                    reasons.append("fac_rate_exported_under_nist_label")
                if cosine is None or cosine < MIN_E1_COSINE:
                    reasons.append("low_upper_level_fingerprint_confidence")
                if len(found) != 1 or len(ref) != 1:
                    reasons.append("nonunique_nist_branch")
                if any(
                    fixed_configuration_parity(r["conf_i"])
                    != fixed_configuration_parity(lo.configuration)
                    or fixed_configuration_parity(r["conf_k"])
                    != fixed_configuration_parity(model_levels[sid].configuration)
                    for r in ref
                ):
                    reasons.append("parity_mismatch")
                rows.append({
                    "state_id": sid, "label": info["label"],
                    "transition_id": tr.transition_id,
                    "lower_state_id": tr.lower_level_id,
                    "wavelength_nm_model": tr.wavelength_nm,
                    "model_upper_energy_eV": model_levels[sid].energy_eV,
                    "model_lower_energy_eV": lo.energy_eV,
                    "model_source_id": tr.source_id,
                    "model_A_s-1": tr.einstein_a_s,
                    "nist_A_s-1": nist_a,
                    "ratio_model_over_nist": ratio,
                    "upper_e1_fingerprint_cosine": cosine,
                    "model_branch_fraction": tr.einstein_a_s / total_a,
                    "nist_matched_branch_fraction": nist_a / sum(nvec.values()),
                    "nist_branch_fraction_scope": "mapped low-level branches with A values",
                    "nist_raw_rows": ref,
                    "needs_source_review": reasons,
                    "status": "unresolved" if reasons else "flagged_for_review",
                })
    rows.sort(key=lambda row: -abs(np.log(row["ratio_model_over_nist"]))
              if row["ratio_model_over_nist"] else float("-inf"))
    return rows


def load_r47_low_to_akd82_rates(
    ce_lev_path: Path, ce_cer_path: Path, dataset: AtomicKineticDataset,
) -> tuple[dict[tuple[str, str], tuple[float, ...]], dict[str, Any]]:
    if sha256_file(ce_lev_path) != EXPECTED_R47_CE_LEV_SHA256:
        raise ValueError("R4.7 ce.lev SHA-256 mismatch")
    if sha256_file(ce_cer_path) != EXPECTED_R47_CE_CER_SHA256:
        raise ValueError("R4.7 ce.cer SHA-256 mismatch")
    levs = {item["index"]: item for item in parse_fac_levels(ce_lev_path)}
    levels = {lv.level_id: lv for lv in dataset.snapshot.levels}
    blocks = parse_fac_rate_table(ce_cer_path)
    rates: dict[tuple[str, str], tuple[float, ...]] = {}
    max_thr_err = 0.0
    for block in blocks:
        lo_idx = int(block["lower_index"])
        hi_idx = int(block["upper_index"])
        if lo_idx == 0 or hi_idx < 15:
            continue
        lo_id = FAC_INDEX_TO_LOW_STATE[lo_idx]
        hi_id = fac_high_state_id(hi_idx)
        expected_gap = levels[hi_id].energy_eV - levels[lo_id].energy_eV
        thr_err = abs(float(block["threshold_eV"]) - expected_gap)
        max_thr_err = max(max_thr_err, thr_err)
        if thr_err > 1.0e-4:
            raise ValueError(f"R4.7 4s/4p->AKD82 threshold mismatch {lo_id}->{hi_id}: {thr_err}")
        val_map = fac_level_values(block)
        rates[(lo_id, hi_id)] = tuple(val_map[t] for t in TE_GRID)
    if len(rates) != 14 * 86:
        raise ValueError(f"expected 1204 4s/4p->AKD82 blocks, got {len(rates)}")
    return rates, {
        "block_count": len(rates),
        "max_threshold_error_eV": max_thr_err,
        "ce_lev_sha256": sha256_file(ce_lev_path),
        "ce_cer_sha256": sha256_file(ce_cer_path),
        "fac_low_level_count": len([k for k in levs if k <= 14]),
    }


def apply_rate_overrides(
    base: AtomicKineticDataset,
    exc_overrides: dict[tuple[str, str], tuple[float, ...]],
    *,
    snapshot_id: str,
    override_source_id: dict[tuple[str, str], str],
    extra_sources: tuple[SourceRecord, ...] = (),
) -> tuple[AtomicKineticDataset, float]:
    """Replace excitation + detailed-balance deexcitation using exact dataset energy gaps."""
    levels = {lv.level_id: lv for lv in base.snapshot.levels}
    te_arr = np.asarray(TE_GRID, dtype=np.float64)
    deexc_overrides: dict[tuple[str, str], tuple[float, ...]] = {}
    max_db_err = 0.0
    for (lo_id, hi_id), k_exc in exc_overrides.items():
        gap = levels[hi_id].energy_eV - levels[lo_id].energy_eV
        g_lo, g_hi = levels[lo_id].degeneracy, levels[hi_id].degeneracy
        k_deexc = detailed_balance_deexcitation_rate(
            np.asarray(k_exc, dtype=np.float64), te_arr,
            gap_eV=gap, lower_degeneracy=g_lo, upper_degeneracy=g_hi,
        )
        ref = (g_lo / g_hi) * np.exp(gap / te_arr) * np.asarray(k_exc, dtype=np.float64)
        mask = ref > 0.0
        if np.any(mask):
            max_db_err = max(max_db_err, float(np.max(np.abs(k_deexc[mask] / ref[mask] - 1.0))))
        deexc_overrides[(hi_id, lo_id)] = tuple(float(v) for v in k_deexc)
    if max_db_err > 1.0e-9:
        raise ValueError(f"detailed balance error exceeded 1e-9: {max_db_err}")
    replaced_exc: set[tuple[str, str]] = set()
    replaced_deexc: set[tuple[str, str]] = set()
    new_procs = []
    for proc in base.processes:
        pair = (proc.from_level_id, proc.to_level_id)
        if proc.kind == "excitation" and pair in exc_overrides:
            replaced_exc.add(pair)
            new_procs.append(proc.model_copy(update={
                "values": tuple(float(v) for v in exc_overrides[pair]),
                "source_id": override_source_id[pair],
            }))
        elif proc.kind == "deexcitation" and pair in deexc_overrides:
            replaced_deexc.add(pair)
            fwd = (proc.to_level_id, proc.from_level_id)
            new_procs.append(proc.model_copy(update={
                "values": deexc_overrides[pair],
                "source_id": override_source_id[fwd],
            }))
        else:
            new_procs.append(proc)
    missing_exc = set(exc_overrides) - replaced_exc
    missing_deexc = set(deexc_overrides) - replaced_deexc
    if missing_exc or missing_deexc:
        raise ValueError(
            f"override pairs missing in dataset: exc={len(missing_exc)}, deexc={len(missing_deexc)}"
        )
    sources = list(base.snapshot.sources)
    existing_src_ids = {s.source_id for s in sources}
    for s in extra_sources:
        if s.source_id not in existing_src_ids:
            sources.append(s)
            existing_src_ids.add(s.source_id)
    updated = base.model_copy(update={
        "snapshot": base.snapshot.model_copy(update={
            "snapshot_id": snapshot_id, "sources": tuple(sources),
        }),
        "processes": tuple(new_procs),
    })
    return updated, max_db_err


def coronal_line_coefficients(
    dataset: AtomicKineticDataset, te_eV: float,
) -> dict[str, dict[str, float]]:
    """Photon yield per electron and neutral ground atom (m³/s) in the coronal limit."""
    levels = {lv.level_id: lv for lv in dataset.snapshot.levels if lv.species == "ArI"}
    direct: dict[str, float] = defaultdict(float)
    for proc in dataset.processes:
        if proc.from_level_id == GROUND and proc.kind == "excitation":
            direct[proc.to_level_id] += proc.values[proc.grid_eV.index(te_eV)]

    branches: dict[str, list[Transition]] = defaultdict(list)
    for line in dataset.snapshot.transitions:
        up, low = line.upper_level_id, line.lower_level_id
        if up in levels and low in levels and line.einstein_a_s > 0.0:
            if levels[up].energy_eV <= levels[low].energy_eV:
                raise ValueError(f"non-downward coronal radiative branch: {line.transition_id}")
            branches[up].append(line)
    incoming = direct.copy()
    photons = {}
    for upper in sorted(branches, key=lambda sid: -levels[sid].energy_eV):
        total_a = sum(line.einstein_a_s for line in branches[upper])
        for line in branches[upper]:
            fraction = line.einstein_a_s / total_a
            coefficient = incoming[upper] * fraction
            incoming[line.lower_level_id] += coefficient
            photons[line.transition_id] = {
                "effective_coeff_m3_s": coefficient,
                "direct_photon_coeff_m3_s": direct[upper] * fraction,
                "branching_fraction": fraction,
            }
    return photons


def eval_adf15_panel(
    dataset: AtomicKineticDataset,
    adf15_blocks: dict[int, tuple],
    *,
    coronal_ground_only: bool = False,
) -> list[dict[str, Any]]:
    transitions = {t.transition_id: t for t in dataset.snapshot.transitions}
    coronal = {}
    rows = []
    for te, ne in ADF15_CONDITIONS:
        if coronal_ground_only:
            if te not in coronal:
                coronal[te] = coronal_line_coefficients(dataset, te)
        else:
            solved = solve_atomic_kinetic_dataset(
                dataset, te_eV=te, ne_m3=ne, total_ar_m3=TOTAL_AR_M3,
            )
            require_solution_acceptance(solved["solution_acceptance"], mode="fixed_ne")
            pops = solved["population_m3"]
            fr = solved["fractions"]
        lines = {}
        for key, (tid, _) in KEY_TRANSITIONS.items():
            if coronal_ground_only:
                line = coronal[te][tid].copy()
            else:
                tr = transitions[tid]
                photons = float(pops[tr.upper_level_id]) * tr.einstein_a_s
                line = {
                    "photons_m-3_s-1": photons,
                    "effective_coeff_m3_s": photons / (ne * TOTAL_AR_M3 * fr["ArI"]),
                }
            pec = float(_interp_grid(*adf15_blocks[ADF15_SELECTORS[key]], te, ne))
            lines[key] = line | {
                "adf15_excit_pec_m3_s": pec,
                "ratio_over_adf15": line["effective_coeff_m3_s"] / pec,
            }
        rows.append({
            "te_eV": te, "ne_m3": ne,
            "fractions": None if coronal_ground_only else {
                k: float(fr[k]) for k in ("ArI", "ArII", "ArIII")
            },
            "lines": lines,
        })
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--r491-dataset", type=Path,
        default=Path("outputs/r4-9-1/qualified/crv13_mcelroy45_r491_ar1_ar2_candidate/dataset.json"),
    )
    parser.add_argument(
        "--rydberg-v3-dataset", type=Path,
        default=Path("outputs/r4-9-2/variants/r492_v3_rydberg_full/dataset.json"),
    )
    parser.add_argument(
        "--puech", type=Path, default=Path("data/raw/lxcat_puech_ar_complete_20260911.txt"),
    )
    parser.add_argument(
        "--nist", type=Path, default=Path("data/raw/nist_asd_ArI_vacuum_20261211.tsv"),
    )
    parser.add_argument(
        "--r47-ce-dir", type=Path, default=Path("outputs/r4-7/fac-ce-calibrated"),
    )
    parser.add_argument(
        "--adf15", type=Path, default=Path("outputs/r4-4/open-adas-personal/transport_llu_ar0.dat"),
    )
    parser.add_argument("--candidate-root", type=Path, default=Path("outputs/r4-9-2/candidate"))
    parser.add_argument("--out", type=Path, default=Path("outputs/r4-9-3/keyline-puech-audit.json"))
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(f"refusing to overwrite output: {args.out}")
    if sha256_file(args.puech) != EXPECTED_PUECH_SHA256:
        raise ValueError("Puech raw file SHA-256 mismatch")
    r491 = AtomicKineticDataset.model_validate_json(
        read_verified_bytes(args.r491_dataset, EXPECTED_R491_SHA256)[0]
    )
    v3 = AtomicKineticDataset.model_validate_json(
        read_verified_bytes(args.rydberg_v3_dataset, EXPECTED_V3_SHA256)[0]
    )
    v3_sha = EXPECTED_V3_SHA256
    nist_text = read_verified_bytes(args.nist, EXPECTED_NIST_SHA256)[0].decode("utf-8")
    adf15_text = read_verified_bytes(args.adf15, EXPECTED_ADF15_SHA256)[0].decode("ascii")
    levels = {lv.level_id: lv for lv in r491.snapshot.levels}

    puech_entries = parse_puech_excitations(args.puech)
    nist_branches, nist_references = parse_nist_lower_branches(nist_text, r491)
    matches, match_audit = match_akd82_by_e1_fingerprint(r491, nist_branches)
    frozen_5p_3d_audit = audit_frozen_5p_3d_transitions(
        r491, matches, nist_branches, nist_references,
    )

    # Separate Tier-A uniquely mapped vs Tier-B lumped vs excluded low-cosine
    r491_gnd = {
        p.to_level_id: p.values for p in r491.processes
        if p.from_level_id == "ArI:T01" and p.kind == "excitation"
    }
    tier_a_exc: dict[tuple[str, str], tuple[float, ...]] = {}
    tier_b_exc: dict[tuple[str, str], tuple[float, ...]] = {}
    comparison_table: list[dict[str, Any]] = []
    excluded_tier_a: list[dict[str, Any]] = []
    for puech_idx, (tier, _cfg, _two_j, spec_targets) in sorted(PUECH_SPEC.items()):
        entry = puech_entries[puech_idx - 1]
        rates = entry["rates_m3_s"]
        if tier == "tier_a":
            cfg_t, tj_t, e_nist, label = spec_targets[0]
            info = matches[(cfg_t, tj_t, e_nist)]
            sid = info["state_id"]
            cos = info["e1_cosine_vs_nist"]
            fac_rate = r491_gnd[sid]
            row = {
                "puech_index": puech_idx, "tier": tier, "puech_target": entry["target"],
                "state_id": sid, "label": label, "e1_cosine_vs_nist": cos,
                "puech_1eV": rates[0], "fac_cal_1eV": fac_rate[0],
                "fac_over_puech_1eV": fac_rate[0] / rates[0] if rates[0] > 0 else None,
                "puech_1p5eV": rates[2], "fac_cal_1p5eV": fac_rate[2],
                "fac_over_puech_1p5eV": fac_rate[2] / rates[2] if rates[2] > 0 else None,
                "puech_4p5eV": rates[-1], "fac_cal_4p5eV": fac_rate[-1],
                "fac_over_puech_4p5eV": fac_rate[-1] / rates[-1] if rates[-1] > 0 else None,
            }
            if cos is not None and cos < MIN_E1_COSINE:
                row["status"] = "excluded_low_e1_cosine"
                excluded_tier_a.append(row)
            else:
                row["status"] = "admitted_tier_a_unique"
                tier_a_exc[("ArI:T01", sid)] = rates
            comparison_table.append(row)
        else:
            # Tier-B lumped: split by statistical weight g_i / sum(g) for diagnostic only
            sids = [matches[(c, j, e)]["state_id"] for c, j, e, _ in spec_targets]
            gs = [levels[sid].degeneracy for sid in sids]
            g_tot = sum(gs)
            for sid, g_i in zip(sids, gs, strict=True):
                split = tuple(r * (g_i / g_tot) for r in rates)
                tier_b_exc[("ArI:T01", sid)] = split
                comparison_table.append({
                    "puech_index": puech_idx, "tier": "tier_b_lumped_g_split",
                    "puech_target": entry["target"], "state_id": sid,
                    "weight_fraction": g_i / g_tot,
                    "puech_1eV_split": split[0], "fac_cal_1eV": r491_gnd[sid][0],
                    "fac_over_puech_1eV": r491_gnd[sid][0] / split[0] if split[0] > 0 else None,
                    "status": "diagnostic_only_lumped_split",
                })

    r47_low_exc, r47_low_meta = load_r47_low_to_akd82_rates(
        args.r47_ce_dir / "ce.lev", args.r47_ce_dir / "ce.cer", r491,
    )
    puech_src = SourceRecord(
        source_id=PUECH_SOURCE_ID,
        source_version="LXCat Puech Ar 3d/5s/5p uniquely E1-matched ground excitation",
        access_date=ACCESS_DATE,
        source_hash=f"sha256:{EXPECTED_PUECH_SHA256}",
        license_status="unknown",
    )
    r47_low_src = SourceRecord(
        source_id=R47_LOW_SOURCE_ID,
        source_version="FAC 1.1.5 R4.7 energy-calibrated 4s/4p -> AKD82 excitation",
        access_date=ACCESS_DATE,
        source_hash=f"sha256:{EXPECTED_R47_CE_CER_SHA256}",
        license_status="unknown",
    )
    src_map_c1 = {pair: R47_LOW_SOURCE_ID for pair in r47_low_exc}
    src_map_c2 = {pair: PUECH_SOURCE_ID for pair in tier_a_exc}
    src_map_c3 = {pair: PUECH_SOURCE_ID for pair in (tier_a_exc | tier_b_exc)}

    c1, db_c1 = apply_rate_overrides(
        r491, r47_low_exc, snapshot_id="r492_c1_low_to_akd82",
        override_source_id=src_map_c1, extra_sources=(r47_low_src,),
    )
    c2, db_c2 = apply_rate_overrides(
        r491, tier_a_exc, snapshot_id="r492_c2_puech_tier_a",
        override_source_id=src_map_c2, extra_sources=(puech_src,),
    )
    c3, db_c3 = apply_rate_overrides(
        r491, tier_a_exc | tier_b_exc, snapshot_id="r492_c3_puech_tier_ab",
        override_source_id=src_map_c3, extra_sources=(puech_src,),
    )
    c4, db_c4 = apply_rate_overrides(
        v3, r47_low_exc | tier_a_exc, snapshot_id=CANDIDATE_MODEL_ID,
        override_source_id=src_map_c1 | src_map_c2,
        extra_sources=(r47_low_src, puech_src),
    )
    c4_b, db_c4b = apply_rate_overrides(
        v3, r47_low_exc | tier_a_exc | tier_b_exc, snapshot_id="r492_c4_plus_tier_b",
        override_source_id=src_map_c1 | src_map_c3,
        extra_sources=(r47_low_src, puech_src),
    )

    # Save primary combined research candidate exclusively
    cand_dir = args.candidate_root / CANDIDATE_MODEL_ID
    cand_dir.mkdir(parents=True, exist_ok=True)
    cand_path = cand_dir / "dataset.json"
    write_exclusive_payload(cand_path, c4.model_dump_json() + "\n")
    cand_sha = sha256_file(cand_path)
    manifest = {
        "model_id": CANDIDATE_MODEL_ID,
        "parent_rydberg_v3_sha256": v3_sha,
        "parent_r491_sha256": EXPECTED_R491_SHA256,
        "dataset_sha256": cand_sha,
        "level_count": len(c4.snapshot.levels),
        "process_count": len(c4.processes),
        "transition_count": len(c4.snapshot.transitions),
        "puech_tier_a_channels_replaced": len(tier_a_exc),
        "puech_tier_a_excluded_low_cosine": [r["state_id"] for r in excluded_tier_a],
        "puech_tier_b_lumped_included": False,
        "r47_low_to_akd82_channels_replaced": len(r47_low_exc),
        "max_detailed_balance_relative_error": db_c4,
        "nist_radiative_transitions_modified": False,
        "source_hashes": {
            "puech_raw": EXPECTED_PUECH_SHA256,
            "nist_raw": EXPECTED_NIST_SHA256,
            "r47_ce_lev": EXPECTED_R47_CE_LEV_SHA256,
            "r47_ce_cer": EXPECTED_R47_CE_CER_SHA256,
            "adf15": EXPECTED_ADF15_SHA256,
        },
        "research_only": True,
        "production_admission": False,
        "tuned_to_adf15": False,
    }
    write_exclusive_payload(cand_dir / "manifest.json", json.dumps(manifest, indent=2) + "\n")

    adf15_blocks = parse_excitation_tables(adf15_text)
    models = {
        "C0_r491": r491,
        "C1_low_to_akd82": c1,
        "C2_puech_tier_a": c2,
        "C3_puech_tier_ab_diag": c3,
        "C4_combined_physics": c4,
        "C4_plus_tier_b_diag": c4_b,
    }
    adf15_full = {}
    std_eval = {}
    for name, ds in models.items():
        print(f"evaluate {name}", flush=True)
        adf15_full[name] = eval_adf15_panel(ds, adf15_blocks, coronal_ground_only=False)
        std_eval[name] = [
            {k: v for k, v in evaluate_dataset(ds, cond).items() if k != "_band_values"}
            for cond in STD_CONDITIONS
        ]
    adf15_coronal = {
        name: eval_adf15_panel(models[name], adf15_blocks, coronal_ground_only=True)
        for name in ("C0_r491", "C2_puech_tier_a", "C4_combined_physics")
    }
    # Convert the Puech direct T15 excitation rate to a line photon coefficient.
    puech_t15_idx = 14  # 2p1: 4p'(1/2)0 -> entry index 13
    puech_t15_rates = puech_entries[puech_t15_idx - 1]["rates_m3_s"]
    puech_t15_direct_vs_adf15 = []
    for (te, ne), row in zip(ADF15_CONDITIONS, adf15_coronal["C4_combined_physics"], strict=True):
        t_idx = TE_GRID.index(te)
        line = row["lines"]["ArI_750p59"]
        pec = line["adf15_excit_pec_m3_s"]
        branching = line["branching_fraction"]
        direct_photon = puech_t15_rates[t_idx] * branching
        puech_t15_direct_vs_adf15.append({
            "te_eV": te, "ne_m3": ne,
            "puech_direct_T15_m3_s": puech_t15_rates[t_idx],
            "branching_fraction": branching,
            "puech_direct_750p59_photon_coeff_m3_s": direct_photon,
            "adf15_750p59_pec_m3_s": pec,
            "ratio_direct_over_adf15": direct_photon / pec,
        })

    payload = {
        "schema_version": "r4.9.3-keyline-puech-audit/1",
        "research_only": True,
        "production_admission": False,
        "tuned_to_adf15": False,
        "candidate_manifest": manifest,
        "detailed_balance_max_rel_error": {
            "C1": db_c1, "C2": db_c2, "C3": db_c3, "C4": db_c4, "C4_plus_tier_b": db_c4b,
        },
        "r47_low_to_akd82_meta": r47_low_meta,
        "e1_fingerprint_matching": match_audit,
        "puech_vs_fac_comparison": comparison_table,
        "frozen_5p_3d_nist_radiative_audit": frozen_5p_3d_audit,
        "nist_label_provenance": {
            "fac82_transitions_labeled_nist": sum(
                tr.source_id == "nist-radiative" and tr.transition_id.startswith("fac82_rad:")
                for tr in r491.snapshot.transitions
            ),
            "review_scope": "transitions with a Puech-target upper level and a NIST low branch",
        },
        "puech_t15_direct_vs_adf15": puech_t15_direct_vs_adf15,
        "adf15_full_cr": adf15_full,
        "coronal_ground_only_definition": (
            "Unit ground-state electron-impact excitation sources with downward spontaneous "
            "radiative branching only. Photon coefficients are per electron and Ar I ground "
            "atom. Radiatively terminal states stop the cascade."
        ),
        "adf15_coronal_ground_plus_cascade": adf15_coronal,
        "standard_6_conditions": std_eval,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, indent=2, allow_nan=False)
    summary = {
        name: {
            f"{r['te_eV']:.1f}/{r['ne_m3']:.0e}": {
                k: round(r["lines"][k]["ratio_over_adf15"], 3) for k in ADF15_SELECTORS
            }
            for r in rows
        }
        for name, rows in adf15_full.items()
    }
    print(json.dumps({
        "tier_a_admitted": len(tier_a_exc),
        "tier_a_excluded": [r["state_id"] for r in excluded_tier_a],
        "frozen_5p_3d_anomalies": len(frozen_5p_3d_audit),
        "adf15_full_ratios": summary,
        "adf15_coronal_ratios": {
            name: {
                f"{r['te_eV']:.1f}/{r['ne_m3']:.0e}": {
                    k: round(r["lines"][k]["ratio_over_adf15"], 3) for k in ADF15_SELECTORS
                }
                for r in rows
            }
            for name, rows in adf15_coronal.items()
        },
        "candidate_sha256": cand_sha,
    }, indent=2))


if __name__ == "__main__":
    main()

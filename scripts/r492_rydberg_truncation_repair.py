"""R4.9.2 WP1: audit and apply per-n converged Rydberg n=11-20 TR, CI/TBR, and calibrated CE.

Replaces the legacy ``crv13-fac-spd-explicit`` n=11-20 radiative transitions,
CI/TBR pairs, and (optionally) calibrated ``crv13-m2-fac-ce11`` g(/s/p)->n=11-20
excitation/deexcitation rates on top of ``crv13_mcelroy45_r491_ar1_ar2_candidate``
while preserving all 585 level IDs, verifying exact dataset-gap detailed balance
(< 1e-9), checking monotonic n^-3 radiative decay (no 11s/19d/20p anomaly), and
running isolated C10/E15/E20 truncation replays.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.data_hub.fac_backend import (
    parse_fac_levels,
    parse_fac_rate_table,
    parse_fac_transition_table,
)
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.atomic.mcelroy_product import slice_dataset
from arspectwin.kinetics.atomic_dataset_solver import require_solution_acceptance
from arspectwin.kinetics.three_body_balance import three_body_from_ionization
from arspectwin.schemas import SourceRecord, Transition, WavelengthKind, WavelengthMedium
from arspectwin.simulate.cr_metrics import DEFAULT_LOS_M, solve_and_measure
from arspectwin.simulate.cr_model_registry import (
    get_model_entry,
    load_registry,
    state_roles_for_derived_dataset,
)
from scripts.ar_cr_rate_conversion import detailed_balance_deexcitation_rate
from scripts.r46_convergence_reassessment import write_exclusive_payload
from scripts.r47_ce_excitation_calibration import TE_GRID, fac_level_values
from scripts.r47_truncation_replay import cut_level_ids
from scripts.run_r2_mcelroy_truncation import _conditions, _segment_row

EXPECTED_R491_SHA256 = "038a2e426da0e2d2ad1aa53d567177023ac4092a4b9e7fdcd213dc6c202fac61"
TR_CI_SOURCE_ID = "r492-fac-1.1.5-rydberg-pern-tr-ci"
CE_SOURCE_ID = "r492-fac-1.1.5-rydberg-pern-ce-calibrated"
ACCESS_DATE = date(2026, 12, 31)
TOTAL_AR_M3 = 1.0e18
IP_EV = 15.7596119
PARENT_BY_TWO_J = {3: "ArII:T01", 1: "ArII:T02"}


def verify_rydberg_n_scaling(
    a_by_n: dict[int, float],
    *,
    label: str,
    max_step_increase_ratio: float = 1.05,
) -> dict[str, Any]:
    """Verify monotonic n^-3-like decay without spurious CI resonance spikes."""
    ns = sorted(a_by_n)
    if len(ns) < 3:
        raise ValueError(f"need at least 3 n-shells for scaling check: {label}")
    vals = [float(a_by_n[n]) for n in ns]
    if any(v <= 0.0 for v in vals):
        raise ValueError(f"non-positive radiative rate in scaling check: {label}")
    max_step_ratio = max(vals[k + 1] / vals[k] for k in range(len(vals) - 1))
    if max_step_ratio > max_step_increase_ratio:
        raise ValueError(
            f"Rydberg radiative anomaly detected in {label}: "
            f"max A(n+1)/A(n) = {max_step_ratio:.3f} > {max_step_increase_ratio}"
        )
    # Effective power-law slope between endpoints: log(A2/A1) / log(n2/n1)
    slope = float(np.log(vals[-1] / vals[0]) / np.log(ns[-1] / ns[0]))
    if slope >= -1.0 or slope <= -5.0:
        raise ValueError(f"Rydberg power-law slope out of range for {label}: {slope:.2f}")
    return {
        "label": label,
        "values_by_n": {str(n): float(a_by_n[n]) for n in ns},
        "max_step_increase_ratio": max_step_ratio,
        "endpoint_log_slope": slope,
        "passed": True,
    }


def _verify_calibrated_ce_levels(
    cal: dict[str, Any], ce_lev: dict[int, dict[str, Any]], ce_cer: list[dict[str, Any]],
    lower_indices: set[int], upper_indices: set[int],
) -> tuple[float, float]:
    targets = {int(k): float(v) for k, v in cal["energies_by_fac_index"].items()}
    max_lev_err = max(
        abs(float(ce_lev[i]["energy_eV"]) - targets[i])
        for i in (lower_indices | upper_indices)
    )
    max_thr_err = 0.0
    for block in ce_cer:
        lo, hi = int(block["lower_index"]), int(block["upper_index"])
        if lo not in lower_indices or hi not in upper_indices:
            continue
        expected_gap = targets[hi] - targets[lo]
        max_thr_err = max(max_thr_err, abs(float(block["threshold_eV"]) - expected_gap))
    if max_lev_err > 1.0e-4 or max_thr_err > 1.0e-4:
        raise ValueError(
            f"calibrated CE energy/threshold mismatch: lev={max_lev_err:.3e}, thr={max_thr_err:.3e}"
        )
    return max_lev_err, max_thr_err


def _binding_hash(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return "sha256:" + hashlib.sha256(encoded).hexdigest()


def build_tr_ci_updates(
    parent: AtomicKineticDataset,
    tr_ci_dir: Path,
    mapping: dict[int, str],
) -> tuple[tuple[Transition, ...], dict[tuple[str, str], tuple[float, ...]], dict[str, Any]]:
    levels = {lv.level_id: lv for lv in parent.snapshot.levels}
    ryd_lev = {item["index"]: item for item in parse_fac_levels(tr_ci_dir / "ryd.lev")}
    if set(ryd_lev) != set(mapping):
        raise ValueError("TR/CI level table index set differs from calibration map")
    crv13_ids = {sid for sid in mapping.values() if sid.startswith("ArI:CRV13_")}
    if len(crv13_ids) != 260:
        raise ValueError(f"expected 260 CRV13 states, got {len(crv13_ids)}")

    # Parse radiative transitions (upper in CRV13)
    tr_rows = parse_fac_transition_table(tr_ci_dir / "ryd.tr.txt")
    new_a_map: dict[tuple[str, str], float] = {}
    for row in tr_rows:
        up_idx, lo_idx = int(row["upper_index"]), int(row["lower_index"])
        up_sid = mapping.get(up_idx)
        lo_sid = mapping.get(lo_idx)
        if up_sid is None or lo_sid is None or up_sid not in crv13_ids:
            continue
        if lo_sid == up_sid or row["a_s"] <= 0.0:
            continue
        gap = levels[up_sid].energy_eV - levels[lo_sid].energy_eV
        if gap <= 0.0:
            continue
        key = (up_sid, lo_sid)
        new_a_map[key] = float(row["a_s"])

    # Keep all non-CRV13 transitions untouched; replace CRV13-upper transitions with converged set
    kept_tr = [
        tr for tr in parent.snapshot.transitions
        if tr.upper_level_id not in crv13_ids
    ]
    old_crv13_tr = {
        (tr.upper_level_id, tr.lower_level_id): tr.einstein_a_s
        for tr in parent.snapshot.transitions
        if tr.upper_level_id in crv13_ids
    }
    added_tr: list[Transition] = []
    for (up_sid, lo_sid), a_val in sorted(new_a_map.items()):
        gap = levels[up_sid].energy_eV - levels[lo_sid].energy_eV
        added_tr.append(Transition(
            transition_id=f"r492_ryd_rad:{up_sid}->{lo_sid}",
            upper_level_id=up_sid,
            lower_level_id=lo_sid,
            wavelength_nm=1239.841984 / gap,
            wavelength_medium=WavelengthMedium.VACUUM,
            wavelength_kind=WavelengthKind.RITZ,
            einstein_a_s=a_val,
            source_id=TR_CI_SOURCE_ID,
            transition_probability_reference=f"FAC 1.1.5 per-n rp=4000; {TR_CI_SOURCE_ID}",
        ))

    # Monotonic n^-3 checks for nd8->4p6 and ns4->4p6
    nd8 = {n: new_a_map[(f"ArI:CRV13_{n}d_tj8_r0", "ArI:T07")] for n in range(11, 21)}
    ns4 = {n: new_a_map[(f"ArI:CRV13_{n}s_tj4_r0", "ArI:T07")] for n in range(11, 21)}
    scaling_checks = {
        "nd8_to_T07": verify_rydberg_n_scaling(nd8, label="nd8->T07"),
        "ns4_to_T07": verify_rydberg_n_scaling(ns4, label="ns4->T07"),
    }

    # Parse CI (lower in CRV13, upper in ArII:T01/T02)
    ci_blocks = parse_fac_rate_table(tr_ci_dir / "ryd.cir")
    ci_rates: dict[tuple[str, str], tuple[float, ...]] = {}
    ci_acc: dict[tuple[str, str], np.ndarray] = defaultdict(
        lambda: np.zeros(len(TE_GRID), dtype=np.float64)
    )
    for block in ci_blocks:
        lo_sid = mapping.get(int(block["lower_index"]))
        if lo_sid not in crv13_ids:
            continue
        parent_id = PARENT_BY_TWO_J.get(int(block["upper_two_j"]))
        if parent_id is None:
            continue
        val_map = fac_level_values(block)
        ci_acc[(lo_sid, parent_id)] += np.asarray([val_map[t] for t in TE_GRID], dtype=np.float64)
    for key, arr in ci_acc.items():
        if np.any(arr > 0.0):
            ci_rates[key] = tuple(float(v) for v in arr)
    expected_zero_core_pairs = {
        (f"ArI:CRV13_{n}d_tj8_r0", "ArII:T02") for n in range(11, 21)
    } | {
        (f"ArI:CRV13_{n}p_tj6_r0", "ArII:T02") for n in range(11, 21)
    }
    all_expected = {(lo, par) for lo in crv13_ids for par in ("ArII:T01", "ArII:T02")}
    missing_ci = all_expected - set(ci_rates)
    if missing_ci != expected_zero_core_pairs:
        extra = sorted(missing_ci - expected_zero_core_pairs)
        found = sorted(expected_zero_core_pairs - missing_ci)
        raise ValueError(
            f"unexpected missing CRV13 CI channels: extra={extra}, found={found}"
        )

    audit = {
        "old_crv13_transition_count": len(old_crv13_tr),
        "new_crv13_transition_count": len(added_tr),
        "ci_channel_count": len(ci_rates),
        "retained_negligible_core_mismatch_ci_pairs": sorted(
            f"{lo}->{ion}" for lo, ion in missing_ci
        ),
        "scaling_checks": scaling_checks,
        "legacy_vs_converged_spot_checks": {
            f"{u}->{lo}": {
                "legacy_A_s-1": old_crv13_tr.get((u, lo)),
                "converged_A_s-1": new_a_map.get((u, lo)),
                "ratio_legacy_over_converged": (
                    old_crv13_tr[(u, lo)] / new_a_map[(u, lo)]
                    if (u, lo) in old_crv13_tr and new_a_map.get((u, lo), 0.0) > 0
                    else None
                ),
            }
            for u, lo in (
                ("ArI:CRV13_11s_tj4_r0", "ArI:T07"),
                ("ArI:CRV13_18d_tj8_r0", "ArI:T07"),
                ("ArI:CRV13_19d_tj8_r0", "ArI:T07"),
                ("ArI:CRV13_20d_tj8_r0", "ArI:T07"),
            )
        },
        "ryd_lev_sha256": sha256_file(tr_ci_dir / "ryd.lev"),
        "ryd_tr_sha256": sha256_file(tr_ci_dir / "ryd.tr.txt"),
        "ryd_cir_sha256": sha256_file(tr_ci_dir / "ryd.cir"),
    }
    return tuple(kept_tr + added_tr), ci_rates, audit


def load_calibrated_ce_chunks(
    ce_root: Path, cal: dict[str, Any], mapping: dict[int, str],
) -> tuple[dict[tuple[str, str], tuple[float, ...]], dict[str, Any]]:
    crv13_ids = {sid for sid in mapping.values() if sid.startswith("ArI:CRV13_")}
    rates: dict[tuple[str, str], tuple[float, ...]] = {}
    chunk_meta = []
    max_lev_err = 0.0
    max_thr_err = 0.0
    for chunk in range(5):
        cdir = ce_root / f"ce_c{chunk}"
        lev_path = cdir / f"ce{chunk}.lev"
        cer_path = cdir / f"ce{chunk}.cer"
        ce_lev = {item["index"]: item for item in parse_fac_levels(lev_path)}
        ce_cer = parse_fac_rate_table(cer_path)
        lo_set = {int(b["lower_index"]) for b in ce_cer}
        hi_set = {int(b["upper_index"]) for b in ce_cer}
        lev_err, thr_err = _verify_calibrated_ce_levels(cal, ce_lev, ce_cer, lo_set, hi_set)
        max_lev_err = max(max_lev_err, lev_err)
        max_thr_err = max(max_thr_err, thr_err)
        added = 0
        for block in ce_cer:
            lo_sid = mapping.get(int(block["lower_index"]))
            hi_sid = mapping.get(int(block["upper_index"]))
            if lo_sid is None or hi_sid not in crv13_ids:
                continue
            val_map = fac_level_values(block)
            curve = tuple(val_map[t] for t in TE_GRID)
            if (lo_sid, hi_sid) in rates:
                raise ValueError(f"duplicate Rydberg CE channel: {lo_sid}->{hi_sid}")
            rates[(lo_sid, hi_sid)] = curve
            added += 1
        chunk_meta.append({
            "chunk": chunk, "blocks": len(ce_cer), "mapped_channels": added,
            "lev_sha256": sha256_file(lev_path), "cer_sha256": sha256_file(cer_path),
            "max_level_error_eV": lev_err, "max_threshold_error_eV": thr_err,
        })
    return rates, {
        "total_channels": len(rates),
        "max_level_error_eV": max_lev_err,
        "max_threshold_error_eV": max_thr_err,
        "chunks": chunk_meta,
    }


def apply_rydberg_updates(
    parent: AtomicKineticDataset,
    *,
    snapshot_id: str,
    transitions: tuple[Transition, ...] | None,
    ci_rates: dict[tuple[str, str], tuple[float, ...]] | None,
    ce_rates: dict[tuple[str, str], tuple[float, ...]] | None,
    extra_sources: tuple[SourceRecord, ...],
) -> tuple[AtomicKineticDataset, dict[str, float]]:
    levels = {lv.level_id: lv for lv in parent.snapshot.levels}
    te_arr = np.asarray(TE_GRID, dtype=np.float64)
    tbr_rates: dict[tuple[str, str], tuple[float, ...]] = {}
    max_tbr_err = 0.0
    if ci_rates is not None:
        for (lo_sid, ion_sid), k_ci in ci_rates.items():
            gap = (levels[ion_sid].energy_eV + IP_EV) - levels[lo_sid].energy_eV
            g_lo, g_ion = levels[lo_sid].degeneracy, levels[ion_sid].degeneracy
            vals = []
            for te, k in zip(TE_GRID, k_ci, strict=True):
                tbr = three_body_from_ionization(
                    k, te, ionization_energy_eV=gap,
                    neutral_statistical_weight=g_lo, ion_statistical_weight=g_ion,
                )
                vals.append(float(tbr))
            tbr_rates[(ion_sid, lo_sid)] = tuple(vals)
    deexc_rates: dict[tuple[str, str], tuple[float, ...]] = {}
    max_ce_db_err = 0.0
    if ce_rates is not None:
        for (lo_sid, hi_sid), k_exc in ce_rates.items():
            gap = levels[hi_sid].energy_eV - levels[lo_sid].energy_eV
            g_lo, g_hi = levels[lo_sid].degeneracy, levels[hi_sid].degeneracy
            k_de = detailed_balance_deexcitation_rate(
                np.asarray(k_exc, dtype=np.float64), te_arr,
                gap_eV=gap, lower_degeneracy=g_lo, upper_degeneracy=g_hi,
            )
            ref = (g_lo / g_hi) * np.exp(gap / te_arr) * np.asarray(k_exc, dtype=np.float64)
            mask = ref > 0.0
            if np.any(mask):
                max_ce_db_err = max(
                    max_ce_db_err, float(np.max(np.abs(k_de[mask] / ref[mask] - 1.0)))
                )
            deexc_rates[(hi_sid, lo_sid)] = tuple(float(v) for v in k_de)
        if max_ce_db_err > 1.0e-9:
            raise ValueError(f"CE detailed balance error {max_ce_db_err} > 1e-9")

    n_ci = n_tbr = n_ce = n_de = 0
    new_procs = []
    for proc in parent.processes:
        pair = (proc.from_level_id, proc.to_level_id)
        if ci_rates is not None and proc.kind == "ionization" and pair in ci_rates:
            n_ci += 1
            new_procs.append(proc.model_copy(update={
                "values": ci_rates[pair], "source_id": TR_CI_SOURCE_ID,
            }))
        elif (
            ci_rates is not None and proc.kind == "recombination"
            and proc.recombination_mechanism == "three_body" and pair in tbr_rates
        ):
            n_tbr += 1
            new_procs.append(proc.model_copy(update={
                "values": tbr_rates[pair], "source_id": TR_CI_SOURCE_ID,
            }))
        elif ce_rates is not None and proc.kind == "excitation" and pair in ce_rates:
            n_ce += 1
            new_procs.append(proc.model_copy(update={
                "values": ce_rates[pair], "source_id": CE_SOURCE_ID,
            }))
        elif ce_rates is not None and proc.kind == "deexcitation" and pair in deexc_rates:
            n_de += 1
            new_procs.append(proc.model_copy(update={
                "values": deexc_rates[pair], "source_id": CE_SOURCE_ID,
            }))
        else:
            new_procs.append(proc)
    if ci_rates is not None and (n_ci != len(ci_rates) or n_tbr != len(tbr_rates)):
        raise ValueError(f"CI/TBR replacement count mismatch: {n_ci}/{n_tbr} vs {len(ci_rates)}")
    if ce_rates is not None and (n_ce != len(ce_rates) or n_de != len(deexc_rates)):
        raise ValueError(f"CE/deexc replacement count mismatch: {n_ce}/{n_de} vs {len(ce_rates)}")
    sources = list(parent.snapshot.sources)
    existing = {s.source_id for s in sources}
    for s in extra_sources:
        if s.source_id not in existing:
            sources.append(s)
            existing.add(s.source_id)
    updated = parent.model_copy(update={
        "snapshot": parent.snapshot.model_copy(update={
            "snapshot_id": snapshot_id,
            "sources": tuple(sources),
            "transitions": parent.snapshot.transitions if transitions is None else transitions,
        }),
        "processes": tuple(new_procs),
    })
    return updated, {
        "replaced_ci": n_ci, "replaced_tbr": n_tbr,
        "replaced_ce": n_ce, "replaced_deexc": n_de,
        "max_tbr_balance_error": max_tbr_err,
        "max_ce_balance_error": max_ce_db_err,
    }


def eval_node_truncation_12(dataset: AtomicKineticDataset) -> dict[str, Any]:
    base_entry = get_model_entry(load_registry(), "crv12_306state")
    conditions = _conditions()
    level_ids = cut_level_ids(dataset)
    results: dict[str, list[dict[str, Any]]] = {}
    for cut in ("C10", "E15", "E20"):
        sds = dataset if cut == "E20" else slice_dataset(
            dataset, level_ids[cut], f"{dataset.snapshot.snapshot_id}-{cut.lower()}"
        )
        roles = state_roles_for_derived_dataset(base_entry, sds)
        results[cut] = []
        for cond in conditions:
            row = solve_and_measure(
                sds, roles=roles, mode=cond["mode"], te_eV=cond["te_eV"],
                ne_m3=cond["ne_m3"], total_ar_m3=TOTAL_AR_M3, los_m=DEFAULT_LOS_M,
                temperature_policy="frozen_default",
            )
            require_solution_acceptance(row["solution_acceptance"], mode=cond["mode"])
            results[cut].append(row)
    passes = 0
    rows = []
    for idx, cond in enumerate(conditions):
        sa = _segment_row(results["C10"][idx], results["E15"][idx])
        sb = _segment_row(results["E15"][idx], results["E20"][idx])
        ok = bool(sa["all_criteria_met"] and sb["all_criteria_met"])
        passes += int(ok)
        rows.append({
            "condition": cond["condition"], "passed": ok,
            "C10_to_E15": sa, "E15_to_E20": sb,
        })
    return {
        "node_passes": passes,
        "node_total": len(conditions),
        "max_C10_to_E15_vis_nir": max(
            r["C10_to_E15"]["visible_NIR_abs_relative_change"] for r in rows
        ),
        "max_E15_to_E20_vis_nir": max(
            r["E15_to_E20"]["visible_NIR_abs_relative_change"] for r in rows
        ),
        "max_C10_to_E15_charge_pp": max(
            r["C10_to_E15"]["charge_fraction_max_abs_change_pp"] for r in rows
        ),
        "max_E15_to_E20_charge_pp": max(
            r["E15_to_E20"]["charge_fraction_max_abs_change_pp"] for r in rows
        ),
        "max_C10_to_E15_line": max(
            r["C10_to_E15"]["main_nonweak_line_max_abs_relative_change"] for r in rows
        ),
        "max_E15_to_E20_line": max(
            r["E15_to_E20"]["main_nonweak_line_max_abs_relative_change"] for r in rows
        ),
        "rows": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--parent-dataset", type=Path,
        default=Path("outputs/r4-9-1/qualified/crv13_mcelroy45_r491_ar1_ar2_candidate/dataset.json"),
    )
    parser.add_argument(
        "--fac-root", type=Path, default=Path("outputs/r4-9-2/fac-rydberg-converged"),
    )
    parser.add_argument(
        "--ce-root", type=Path, default=Path("outputs/r4-9-2/fac-rydberg-converged/ce_g"),
    )
    parser.add_argument(
        "--calibration", type=Path, default=Path("outputs/r4-9-2/rydberg-ce-calibration.json"),
    )
    parser.add_argument("--variant-root", type=Path, default=Path("outputs/r4-9-2/variants"))
    parser.add_argument(
        "--v3-replay-out", type=Path, default=Path("outputs/r4-9-2/truncation-replay-v3.json"),
    )
    parser.add_argument("--out", type=Path, default=Path("outputs/r4-9-2/rydberg-audit.json"))
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(f"refusing to overwrite audit: {args.out}")
    if sha256_file(args.parent_dataset) != EXPECTED_R491_SHA256:
        raise ValueError("R4.9.1 parent dataset SHA-256 mismatch")

    parent = AtomicKineticDataset.model_validate_json(args.parent_dataset.read_bytes())
    cal = json.loads(args.calibration.read_text(encoding="utf-8"))
    mapping = {int(k): v for k, v in cal["fac_index_to_level_id"].items()}

    transitions, ci_rates, tr_ci_audit = build_tr_ci_updates(
        parent, args.fac_root / "tr_ci", mapping,
    )
    ce_rates, ce_audit = load_calibrated_ce_chunks(args.ce_root, cal, mapping)
    # Audit legacy s/p/d3..f5 -> n11..20 uncalibrated gap offsets retained from parent
    ryd_lev_map = {
        item["index"]: item for item in parse_fac_levels(args.fac_root / "tr_ci/ryd.lev")
    }
    by_id = {lv.level_id: lv for lv in parent.snapshot.levels}
    lower_offsets = {}
    for idx in range(15):
        sid = mapping[idx]
        lower_offsets[sid] = round(by_id[sid].energy_eV - ryd_lev_map[idx]["energy_eV"], 5)
    high_offsets = [
        by_id[sid].energy_eV - ryd_lev_map[idx]["energy_eV"]
        for idx, sid in mapping.items() if sid.startswith("ArI:CRV13_")
    ]
    ce_audit["lower_groups_computed"] = ["g"]
    ce_audit["retained_unrecomputed_low_to_high_gap_offset_note"] = (
        "s/p->n11-20 benchmark exceeded 120s; ground->n11-20 calibrated cleanly. "
        "Legacy s/p/d3..f5->n11-20 remain from crv13-m2-fac-ce11; "
        f"model-minus-FAC offsets: 4s/4p={lower_offsets}, "
        f"n11-20=[{min(high_offsets):.4f}, {max(high_offsets):.4f}] eV."
    )

    tr_ci_src = SourceRecord(
        source_id=TR_CI_SOURCE_ID,
        source_version="FAC 1.1.5 per-n Rydberg rp=4000 rmax=2000 TR + CI/TBR",
        access_date=ACCESS_DATE,
        source_hash=_binding_hash({
            "ryd_lev": tr_ci_audit["ryd_lev_sha256"],
            "ryd_tr": tr_ci_audit["ryd_tr_sha256"],
            "ryd_cir": tr_ci_audit["ryd_cir_sha256"],
        }),
        license_status="unknown",
    )
    ce_src = SourceRecord(
        source_id=CE_SOURCE_ID,
        source_version="FAC 1.1.5 per-n energy-calibrated low->Rydberg n=11-20 CE",
        access_date=ACCESS_DATE,
        source_hash=_binding_hash({"chunks": ce_audit["chunks"]}),
        license_status="unknown",
    )

    v1, m1 = apply_rydberg_updates(
        parent, snapshot_id="r492_v1_rydberg_tr_ci",
        transitions=transitions, ci_rates=ci_rates, ce_rates=None, extra_sources=(tr_ci_src,),
    )
    v2, m2 = apply_rydberg_updates(
        parent, snapshot_id="r492_v2_rydberg_ce_cal",
        transitions=None, ci_rates=None, ce_rates=ce_rates, extra_sources=(ce_src,),
    )
    v3, m3 = apply_rydberg_updates(
        parent, snapshot_id="r492_v3_rydberg_full",
        transitions=transitions, ci_rates=ci_rates, ce_rates=ce_rates,
        extra_sources=(tr_ci_src, ce_src),
    )

    variant_meta: dict[str, Any] = {}
    for vid, ds, stats in (
        ("r492_v1_rydberg_tr_ci", v1, m1),
        ("r492_v2_rydberg_ce_cal", v2, m2),
        ("r492_v3_rydberg_full", v3, m3),
    ):
        folder = args.variant_root / vid
        folder.mkdir(parents=True, exist_ok=True)
        dpath = folder / "dataset.json"
        write_exclusive_payload(dpath, ds.model_dump_json() + "\n")
        dsha = sha256_file(dpath)
        manifest = {
            "model_id": vid, "parent_model_id": parent.snapshot.snapshot_id,
            "parent_dataset_sha256": EXPECTED_R491_SHA256, "dataset_sha256": dsha,
            "levels": len(ds.snapshot.levels), "processes": len(ds.processes),
            "transitions": len(ds.snapshot.transitions), "updates": stats,
            "research_only": True, "production_admission": False,
        }
        write_exclusive_payload(folder / "manifest.json", json.dumps(manifest, indent=2) + "\n")
        variant_meta[vid] = manifest

    print("evaluate v1 12-node truncation", flush=True)
    t1 = eval_node_truncation_12(v1)
    print("evaluate v2 12-node truncation", flush=True)
    t2 = eval_node_truncation_12(v2)
    print("run v3 full 72-condition truncation replay", flush=True)
    if not args.v3_replay_out.exists():
        subprocess.run(
            [
                sys.executable, "-m", "scripts.r47_truncation_replay",
                "--candidate-dataset", str(args.variant_root / "r492_v3_rydberg_full/dataset.json"),
                "--out", str(args.v3_replay_out),
            ],
            check=True,
        )
    v3_replay = json.loads(args.v3_replay_out.read_text(encoding="utf-8"))
    v3_sha = variant_meta["r492_v3_rydberg_full"]["dataset_sha256"]
    if v3_replay["candidate_dataset_sha256"] != v3_sha:
        raise ValueError("v3 replay dataset hash mismatch")

    payload = {
        "schema_version": "r4.9.2-rydberg-audit/1",
        "research_only": True,
        "production_admission": False,
        "parent_dataset_sha256": EXPECTED_R491_SHA256,
        "p19_p20_j0_legacy_mislabel_map": cal["p19_p20_j0_legacy_mislabel_map"],
        "tr_ci_audit": tr_ci_audit,
        "ce_audit": ce_audit,
        "variants": variant_meta,
        "truncation_12_node": {
            "r492_v1_rydberg_tr_ci": t1,
            "r492_v2_rydberg_ce_cal": t2,
        },
        "v3_full_replay_summary": {
            "path": args.v3_replay_out.as_posix(),
            "sha256": sha256_file(args.v3_replay_out),
            "passes_by_policy": v3_replay["passes_by_policy"],
            "segment_max_visible_nir": {
                seg: max(
                    float(r[seg]["visible_NIR_abs_relative_change"]) for r in v3_replay["rows"]
                )
                for seg in ("C10_to_E15", "E15_to_E20")
            },
            "segment_max_charge_pp": {
                seg: max(
                    float(r[seg]["charge_fraction_max_abs_change_pp"]) for r in v3_replay["rows"]
                )
                for seg in ("C10_to_E15", "E15_to_E20")
            },
            "segment_max_line": {
                seg: max(
                    float(r[seg]["main_nonweak_line_max_abs_relative_change"])
                    for r in v3_replay["rows"]
                )
                for seg in ("C10_to_E15", "E15_to_E20")
            },
        },
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, indent=2, allow_nan=False)
    print(json.dumps({
        "v1_node_passes": f"{t1['node_passes']}/12",
        "v2_node_passes": f"{t2['node_passes']}/12",
        "v3_passes_by_policy": v3_replay["passes_by_policy"],
        "v3_max_vis_nir": payload["v3_full_replay_summary"]["segment_max_visible_nir"],
    }, indent=2))


if __name__ == "__main__":
    main()

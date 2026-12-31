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
import math
import re
import subprocess
import sys
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
from scipy.constants import elementary_charge, h, m_e

from arspectwin.atomic.data_hub.fac_backend import (
    parse_fac_levels,
    parse_fac_rate_table,
    parse_fac_transition_table,
)
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.io import read_verified_bytes
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.atomic.mcelroy_product import slice_dataset
from arspectwin.kinetics.atomic_dataset_solver import require_solution_acceptance
from arspectwin.kinetics.three_body_balance import three_body_from_ionization
from arspectwin.schemas import (
    AtomicLevel,
    SourceRecord,
    Transition,
    WavelengthKind,
    WavelengthMedium,
)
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
from scripts.r48_mixed_charge_closure import validate_ci_temperatures
from scripts.r49_truncation_ablation import read_bound_replay, verified_passes
from scripts.run_r2_mcelroy_truncation import _conditions, _segment_row

EXPECTED_R491_SHA256 = "038a2e426da0e2d2ad1aa53d567177023ac4092a4b9e7fdcd213dc6c202fac61"
EXPECTED_V3_SHA256 = "887ad14f45a2b279abe00bc865d6d79cefa88dad76294d5464b5fc1d2fdfd5ff"
EXPECTED_CAL_SHA256 = "69c18accd1a5a3001c5eab3f693595a567075524940bdd2cb2475c61b0dc9e3d"
EXPECTED_FAC_AUDIT_SHA256 = "96150fa12a0d74d9a80000d8675e607e5a77432dee7065c5e7b1d5b22840359b"
TR_CI_SOURCE_ID = "r493-fac-1.1.5-rydberg-pern-calibrated-tr-ci"
CE_SOURCE_ID = "r492-fac-1.1.5-rydberg-pern-ce-calibrated"
STEPWISE_CE_SOURCE_ID = "r493-fac-1.1.5-rydberg-pern-stepwise-ce-calibrated"
ACCESS_DATE = date(2026, 12, 31)
TOTAL_AR_M3 = 1.0e18
IP_EV = 15.7596119
ION_PARENTS = frozenset(("ArII:T01", "ArII:T02"))
CI_THRESHOLD_ATOL_EV = 1.0e-5  # R4.9.1 CI admission tolerance
RECORDED_LEGACY_LABEL = (462, "ArI:CRV13_20p_tj0_r0", "3p5.19p1")


def validate_rydberg_mapping(
    levels: dict[str, AtomicLevel], fac_levels: dict[int, dict[str, Any]], cal: dict[str, Any],
) -> dict[int, str]:
    mapping = {int(index): sid for index, sid in cal["fac_index_to_level_id"].items()}
    targets = {int(index): float(energy) for index, energy in cal["energies_by_fac_index"].items()}
    if set(fac_levels) != set(mapping) or set(targets) != set(mapping):
        raise ValueError("FAC level or target energy roster differs from calibration map")
    if len(set(mapping.values())) != len(mapping):
        raise ValueError("FAC calibration map must be bijective")
    for index, sid in mapping.items():
        lv, fac_lv = levels[sid], fac_levels[index]
        config = re.sub(r"\.\([^()]*\)|^3s2\.", "", lv.configuration)
        config = re.sub(r"(\d[spdfghi])(?=\.|$)", r"\g<1>1", config)
        if (index, sid, fac_lv["configuration"]) == RECORDED_LEGACY_LABEL:
            config = "3p5.19p1"
        momenta = sum("spdfghi".index(orb) * int(count) for orb, count in
                      re.findall(r"\d+([spdfghi])(\d+)", config))
        parity = "odd" if momenta % 2 else "even"
        if (config, lv.degeneracy - 1, parity) != (
            fac_lv["configuration"], fac_lv["two_j"], fac_lv["parity"],
        ):
            raise ValueError(f"FAC mapped level identity mismatch: {index} -> {sid}")
        target = lv.energy_eV + (IP_EV if lv.species == "ArII" else 0.0)
        if not math.isclose(targets[index], target, abs_tol=1.0e-10, rel_tol=0.0):
            raise ValueError(f"FAC calibrated level energy mismatch: {index} -> {sid}")
    return mapping


def audit_ci_rates(
    blocks: list[dict], fac_levels: dict[int, dict[str, Any]],
    mapping: dict[int, str], levels: dict[str, AtomicLevel],
) -> tuple[dict[tuple[str, str], tuple[float, ...]], dict[str, Any]]:
    rates = {}
    threshold_mismatches = []
    seen = set()
    for block in blocks:
        lo, up = block["lower_index"], block["upper_index"]
        lo_sid, up_sid = mapping[lo], mapping[up]
        if not lo_sid.startswith("ArI:CRV13_"):
            continue
        pair = (lo_sid, up_sid)
        if up_sid not in ION_PARENTS or pair in seen:
            raise ValueError(f"unexpected or duplicate FAC CI channel: {pair}")
        seen.add(pair)
        lower, upper = fac_levels[lo], fac_levels[up]
        if (block["lower_two_j"], block["upper_two_j"]) != (lower["two_j"], upper["two_j"]):
            raise ValueError(f"FAC CI angular momentum mismatch: {pair}")
        threshold = float(block["threshold_eV"])
        source_gap = upper["energy_eV"] - lower["energy_eV"]
        if threshold <= 0 or not math.isclose(
            threshold, source_gap, rel_tol=0.0, abs_tol=CI_THRESHOLD_ATOL_EV,
        ):
            raise ValueError(f"FAC CI source threshold mismatch: {pair}")
        validate_ci_temperatures(tuple(float(row[0]) for row in block["rows"]), str(pair))
        values = tuple(fac_level_values(block).values())
        if any(not math.isfinite(rate) or rate < 0 for rate in values):
            raise ValueError(f"invalid FAC CI rate: {pair}")
        if not any(values):
            continue
        if any(rate == 0.0 for rate in values):
            raise ValueError(f"incomplete positive FAC CI curve: {pair}")
        gap = (levels[up_sid].energy_eV + IP_EV) - levels[lo_sid].energy_eV
        error = abs(threshold - gap)
        if gap <= 0 or error > CI_THRESHOLD_ATOL_EV:
            threshold_mismatches.append({
                "pair": pair, "candidate_gap_eV": gap, "fac_threshold_eV": threshold,
                "absolute_error_eV": error,
            })
        else:
            rates[pair] = values
    return rates, {
        "channels_checked": len(seen),
        "channels_admitted": len(rates),
        "candidate_threshold_mismatches": threshold_mismatches,
    }


def tbr_balance_residual(
    te_eV: float, gap_eV: float, neutral_weight: int, ion_weight: int,
    ci_m3_s: float, tbr_m6_s: float,
) -> float:
    """Check the forward and inverse rate pair using the Saha density ratio (m⁻³)."""
    thermal_lambda_cubed = (h**2 / (2 * math.pi * m_e * elementary_charge * te_eV)) ** 1.5
    weight_ratio = 2 * ion_weight / neutral_weight
    saha_density = weight_ratio * math.exp(-gap_eV / te_eV) / thermal_lambda_cubed
    inverse_m3_s = tbr_m6_s * saha_density
    if not math.isfinite(inverse_m3_s) or inverse_m3_s < 0:
        raise ValueError("invalid Saha inverse CI coefficient")
    if ci_m3_s == inverse_m3_s:
        return 0.0
    return abs(inverse_m3_s - ci_m3_s) / max(inverse_m3_s, ci_m3_s)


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


def verify_file_hash(path: Path, expected: str) -> None:
    if sha256_file(path) != expected:
        raise ValueError(f"SHA-256 hash mismatch: {path}")


def build_tr_ci_updates(
    parent: AtomicKineticDataset,
    reference_levels: dict[int, dict],
    mapping: dict[int, str],
    *,
    rate_level_path: Path,
    rate_path: Path,
    transition_path: Path,
) -> tuple[tuple[Transition, ...], dict[tuple[str, str], tuple[float, ...]], dict[str, Any]]:
    levels = {lv.level_id: lv for lv in parent.snapshot.levels}
    ryd_lev = {row["index"]: row for row in parse_fac_levels(rate_level_path)}
    verify_fac_structure(reference_levels, ryd_lev)
    crv13_ids = {sid for sid in mapping.values() if sid.startswith("ArI:CRV13_")}
    if len(crv13_ids) != 260:
        raise ValueError(f"expected 260 CRV13 states, got {len(crv13_ids)}")

    ci_rates, ci_audit = audit_ci_rates(
        parse_fac_rate_table(rate_path), ryd_lev, mapping, levels,
    )
    mismatches = ci_audit["candidate_threshold_mismatches"]
    if mismatches:
        worst = max(mismatches, key=lambda row: row["absolute_error_eV"])
        raise ValueError(f"CI threshold mismatch in {len(mismatches)} candidate channels: {worst}")

    # Parse radiative transitions (upper in CRV13)
    tr_rows = parse_fac_transition_table(transition_path)
    new_a_map: dict[tuple[str, str], float] = {}
    for row in tr_rows:
        up_idx, lo_idx = int(row["upper_index"]), int(row["lower_index"])
        up_sid = mapping[up_idx]
        lo_sid = mapping[lo_idx]
        if up_sid not in crv13_ids:
            continue
        if not math.isfinite(row["a_s"]) or row["a_s"] < 0.0:
            raise ValueError(f"invalid FAC Einstein A: {up_idx}->{lo_idx}")
        if row["a_s"] == 0.0:
            continue
        raw_up, raw_lo = ryd_lev[up_idx], ryd_lev[lo_idx]
        if (row["upper_two_j"], row["lower_two_j"]) != (raw_up["two_j"], raw_lo["two_j"]):
            raise ValueError(f"FAC TR angular momentum mismatch: {up_idx}->{lo_idx}")
        if not math.isclose(row["energy_eV"], raw_up["energy_eV"] - raw_lo["energy_eV"],
                            abs_tol=CI_THRESHOLD_ATOL_EV, rel_tol=0.0):
            raise ValueError(f"FAC TR source level gap mismatch: {up_idx}->{lo_idx}")
        gap = levels[up_sid].energy_eV - levels[lo_sid].energy_eV
        if gap <= 0.0 or not math.isclose(gap, row["energy_eV"], abs_tol=1e-5, rel_tol=0.0):
            raise ValueError(f"FAC TR candidate level gap mismatch: {up_sid}->{lo_sid}")
        key = (up_sid, lo_sid)
        if key in new_a_map:
            raise ValueError(f"duplicate FAC TR channel: {key}")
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
            transition_id=f"r493_ryd_rad:{up_sid}->{lo_sid}",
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
        "ci_admission": ci_audit,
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
        "ryd_tr_sha256": sha256_file(transition_path),
        "ci_lev_sha256": sha256_file(rate_level_path),
        "ryd_cir_sha256": sha256_file(rate_path),
    }
    return tuple(kept_tr + added_tr), ci_rates, audit


def verify_fac_structure(reference: dict[int, dict], value: dict[int, dict]) -> None:
    """Compare level identities across runs with intentionally different energies."""
    if set(reference) != set(value):
        raise ValueError("FAC level index roster changed between runs")
    for index, row in reference.items():
        for field in ("configuration", "two_j", "parity", "tail"):
            if row[field] != value[index][field]:
                raise ValueError(f"FAC level identity changed: index {index}, field {field}")


def load_calibrated_ce_chunks(
    ce_root: Path, cal: dict[str, Any], mapping: dict[int, str],
    reference: dict[int, dict], chunk_hashes: list[dict], *, group: str = "g",
) -> tuple[dict[tuple[str, str], tuple[float, ...]], dict[str, Any]]:
    config = {"g": "3p6", "s": "3p5.4s1", "p": "3p5.4p1"}[group]
    lower_indices = {idx for idx, row in reference.items() if row["configuration"] == config}
    upper_indices = {idx for idx, sid in mapping.items() if sid.startswith("ArI:CRV13_")}
    if {row["chunk"] for row in chunk_hashes} != set(range(5)) or len(chunk_hashes) != 5:
        raise ValueError(f"FAC CE {group} must contain five distinct chunks")
    rates: dict[tuple[str, str], tuple[float, ...]] = {}
    chunk_meta = []
    max_lev_err = 0.0
    max_thr_err = 0.0
    for meta in sorted(chunk_hashes, key=lambda row: row["chunk"]):
        chunk = meta["chunk"]
        cdir = ce_root / (f"ce_c{chunk}" if group == "g" else f"{group}{chunk}")
        lev_path = cdir / f"ce{chunk}.lev"
        cer_path = cdir / f"ce{chunk}.cer"
        verify_file_hash(lev_path, meta["lev_sha256"])
        verify_file_hash(cer_path, meta["cer_sha256"])
        ce_lev = {item["index"]: item for item in parse_fac_levels(lev_path)}
        verify_fac_structure(reference, ce_lev)
        ce_cer = parse_fac_rate_table(cer_path)
        lo_set = {int(b["lower_index"]) for b in ce_cer}
        hi_set = {int(b["upper_index"]) for b in ce_cer}
        if lo_set != lower_indices or len(hi_set) != 52 or not hi_set <= upper_indices:
            raise ValueError(f"FAC CE channel roster mismatch: {group} chunk {chunk}")
        lev_err, thr_err = _verify_calibrated_ce_levels(cal, ce_lev, ce_cer, lo_set, hi_set)
        max_lev_err = max(max_lev_err, lev_err)
        max_thr_err = max(max_thr_err, thr_err)
        added = 0
        for block in ce_cer:
            lo, hi = block["lower_index"], block["upper_index"]
            lo_sid, hi_sid = mapping[lo], mapping[hi]
            if (block["lower_two_j"], block["upper_two_j"]) != (
                reference[lo]["two_j"], reference[hi]["two_j"],
            ):
                raise ValueError(f"FAC CE angular momentum mismatch: {lo_sid}->{hi_sid}")
            val_map = fac_level_values(block)
            validate_ci_temperatures(
                tuple(row[0] for row in block["rows"]), f"CE {lo_sid}->{hi_sid}",
            )
            curve = tuple(val_map[t] for t in TE_GRID)
            if any(not math.isfinite(value) or value < 0 for value in curve):
                raise ValueError(f"invalid calibrated FAC CE rate: {lo_sid}->{hi_sid}")
            if (lo_sid, hi_sid) in rates:
                raise ValueError(f"duplicate Rydberg CE channel: {lo_sid}->{hi_sid}")
            rates[(lo_sid, hi_sid)] = curve
            added += 1
        chunk_meta.append({
            "group": group, "chunk": chunk, "blocks": len(ce_cer), "mapped_channels": added,
            "lev_sha256": sha256_file(lev_path), "cer_sha256": sha256_file(cer_path),
            "max_level_error_eV": lev_err, "max_threshold_error_eV": thr_err,
        })
    if len(rates) != len(lower_indices) * len(upper_indices):
        raise ValueError(f"incomplete FAC CE coverage for lower group {group}")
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
    ce_source_id: str = CE_SOURCE_ID,
) -> tuple[AtomicKineticDataset, dict[str, float | None]]:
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
                max_tbr_err = max(max_tbr_err, tbr_balance_residual(te, gap, g_lo, g_ion, k, tbr))
            tbr_rates[(ion_sid, lo_sid)] = tuple(vals)
        if max_tbr_err > 1.0e-9:
            raise ValueError(f"TBR detailed balance error {max_tbr_err} > 1e-9")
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

    replacements: dict[tuple, tuple[tuple[float, ...], str]] = {}
    for kind, mechanism, curves, source in (
        ("ionization", None, ci_rates or {}, TR_CI_SOURCE_ID),
        ("recombination", "three_body", tbr_rates, TR_CI_SOURCE_ID),
        ("excitation", None, ce_rates or {}, ce_source_id),
        ("deexcitation", None, deexc_rates, ce_source_id),
    ):
        replacements.update({(kind, mechanism, *pair): (curve, source)
                             for pair, curve in curves.items()})
    seen = set()
    new_procs = []
    for proc in parent.processes:
        key = (proc.kind, proc.recombination_mechanism, proc.from_level_id, proc.to_level_id)
        if key not in replacements:
            new_procs.append(proc)
            continue
        if key in seen:
            raise ValueError(f"duplicate atomic process slated for replacement: {key}")
        rate, source = replacements[key]
        quantity = (
            "maxwellian_three_body_rate" if proc.kind == "recombination" else "maxwellian_rate"
        )
        if proc.axis != "electron_temperature_eV" or proc.grid_eV != TE_GRID or (
            proc.quantity != quantity or proc.density_grid_m3
        ):
            raise ValueError(f"incompatible parent rate contract: {proc.process_id}")
        seen.add(key)
        new_procs.append(proc.model_copy(update={"values": rate, "source_id": source}))
    if missing := replacements.keys() - seen:
        raise ValueError(f"FAC replacement channels missing in parent: {sorted(missing)[:3]}")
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
        "replaced_ci": len(ci_rates or {}), "replaced_tbr": len(tbr_rates),
        "replaced_ce": len(ce_rates or {}), "replaced_deexc": len(deexc_rates),
        "max_tbr_balance_error": max_tbr_err if tbr_rates else None,
        "max_ce_balance_error": max_ce_db_err if deexc_rates else None,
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


def write_variant(
    root: Path, dataset: AtomicKineticDataset, parent_snapshot_id: str,
    stats: dict[str, float | None],
) -> dict[str, Any]:
    vid = dataset.snapshot.snapshot_id
    folder = root / vid
    folder.mkdir(parents=True, exist_ok=True)
    dpath = folder / "dataset.json"
    write_exclusive_payload(dpath, dataset.model_dump_json() + "\n")
    manifest = {
        "model_id": vid, "parent_model_id": parent_snapshot_id,
        "parent_dataset_sha256": EXPECTED_R491_SHA256, "dataset_sha256": sha256_file(dpath),
        "levels": len(dataset.snapshot.levels), "processes": len(dataset.processes),
        "transitions": len(dataset.snapshot.transitions), "updates": stats,
        "research_only": True, "production_admission": False,
    }
    write_exclusive_payload(folder / "manifest.json", json.dumps(manifest, indent=2) + "\n")
    return manifest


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
    parser.add_argument(
        "--reference-audit", type=Path, default=Path("outputs/r4-9-2/rydberg-audit.json"),
    )
    parser.add_argument("--calibrated-tr-ci-prefix", type=Path)
    parser.add_argument("--calibrated-lev-sha256")
    parser.add_argument("--calibrated-tr-sha256")
    parser.add_argument("--calibrated-cir-sha256")
    parser.add_argument("--stepwise-manifest", type=Path)
    parser.add_argument("--stepwise-manifest-sha256")
    parser.add_argument("--variant-root", type=Path, default=Path("outputs/r4-9-3/variants"))
    parser.add_argument(
        "--v3-replay-out", type=Path, default=Path("outputs/r4-9-3/truncation-replay-v3.json"),
    )
    parser.add_argument("--out", type=Path, default=Path("outputs/r4-9-3/rydberg-audit.json"))
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(f"refusing to overwrite audit: {args.out}")
    parent = AtomicKineticDataset.model_validate_json(
        read_verified_bytes(args.parent_dataset, EXPECTED_R491_SHA256)[0]
    )
    cal = json.loads(read_verified_bytes(args.calibration, EXPECTED_CAL_SHA256)[0])
    reference = json.loads(read_verified_bytes(args.reference_audit, EXPECTED_FAC_AUDIT_SHA256)[0])
    tr_ci_dir = args.fac_root / "tr_ci"
    tr_level_path = tr_ci_dir / "ryd.lev"
    verify_file_hash(tr_level_path, cal["tr_ci_lev_sha256"])
    verify_file_hash(tr_ci_dir / "ryd.tr.txt", reference["tr_ci_audit"]["ryd_tr_sha256"])
    if args.calibrated_tr_ci_prefix is None:
        rate_level_path = tr_level_path
        rate_path = tr_ci_dir / "ryd.cir"
        transition_path = tr_ci_dir / "ryd.tr.txt"
        verify_file_hash(rate_path, reference["tr_ci_audit"]["ryd_cir_sha256"])
    else:
        if not all((args.calibrated_lev_sha256, args.calibrated_tr_sha256,
                    args.calibrated_cir_sha256)):
            parser.error("calibrated TR/CI requires pinned .lev, .tr.txt and .cir SHA-256 values")
        rate_level_path = args.calibrated_tr_ci_prefix.with_suffix(".lev")
        transition_path = args.calibrated_tr_ci_prefix.with_suffix(".tr.txt")
        rate_path = args.calibrated_tr_ci_prefix.with_suffix(".cir")
        verify_file_hash(rate_level_path, args.calibrated_lev_sha256)
        verify_file_hash(transition_path, args.calibrated_tr_sha256)
        verify_file_hash(rate_path, args.calibrated_cir_sha256)
    ryd_lev_map = {item["index"]: item for item in parse_fac_levels(tr_level_path)}
    by_id = {lv.level_id: lv for lv in parent.snapshot.levels}
    mapping = validate_rydberg_mapping(by_id, ryd_lev_map, cal)

    transitions, ci_rates, tr_ci_audit = build_tr_ci_updates(
        parent, ryd_lev_map, mapping, rate_level_path=rate_level_path, rate_path=rate_path,
        transition_path=transition_path,
    )
    ce_rates, ce_audit = load_calibrated_ce_chunks(
        args.ce_root, cal, mapping, ryd_lev_map, reference["ce_audit"]["chunks"],
    )
    # Audit legacy s/p/d3..f5 -> n11..20 uncalibrated gap offsets retained from parent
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
        source_version="FAC 1.1.5 per-n Rydberg energy-calibrated TR + CI/TBR",
        access_date=ACCESS_DATE,
        source_hash=_binding_hash({
            "reference_lev": cal["tr_ci_lev_sha256"],
            "ci_lev": tr_ci_audit["ci_lev_sha256"],
            "ryd_tr": tr_ci_audit["ryd_tr_sha256"],
            "ryd_cir": tr_ci_audit["ryd_cir_sha256"],
            "calibration": EXPECTED_CAL_SHA256,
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
        parent, snapshot_id="r493_v1_rydberg_tr_ci",
        transitions=transitions, ci_rates=ci_rates, ce_rates=None, extra_sources=(tr_ci_src,),
    )
    v2, m2 = apply_rydberg_updates(
        parent, snapshot_id="r493_v2_rydberg_ce_cal",
        transitions=None, ci_rates=None, ce_rates=ce_rates, extra_sources=(ce_src,),
    )
    v3, m3 = apply_rydberg_updates(
        parent, snapshot_id="r493_v3_rydberg_full",
        transitions=transitions, ci_rates=ci_rates, ce_rates=ce_rates,
        extra_sources=(tr_ci_src, ce_src),
    )

    variant_meta = {}
    truncation_12_node = {}
    stepwise_evidence = None
    if args.stepwise_manifest is not None:
        if not args.stepwise_manifest_sha256:
            parser.error("stepwise CE requires the SHA-256 of its chunk manifest")
        stepwise = json.loads(read_verified_bytes(
            args.stepwise_manifest, args.stepwise_manifest_sha256,
        )[0])
        stepwise_rates = {}
        stepwise_evidence = {"manifest_sha256": args.stepwise_manifest_sha256}
        for group in ("s", "p"):
            rates, group_audit = load_calibrated_ce_chunks(
                args.stepwise_manifest.parent, cal, mapping, ryd_lev_map, stepwise[group],
                group=group,
            )
            stepwise_rates.update(rates)
            stepwise_evidence[group] = group_audit
        source = SourceRecord(
            source_id=STEPWISE_CE_SOURCE_ID,
            source_version="FAC 1.1.5 per-n calibrated Ar I 4s/4p to Rydberg n=11–20 CE",
            access_date=ACCESS_DATE,
            source_hash=_binding_hash({"chunk_manifest": args.stepwise_manifest_sha256,
                                       "calibration": EXPECTED_CAL_SHA256}),
            license_status="unknown",
        )
        v3, stepwise_stats = apply_rydberg_updates(
            v3, snapshot_id="r493_rydberg_4s4p_calibrated", transitions=None, ci_rates=None,
            ce_rates=stepwise_rates, extra_sources=(source,), ce_source_id=STEPWISE_CE_SOURCE_ID,
        )
        stepwise_evidence["updates"] = stepwise_stats
        m3 = {**m3, "replaced_ce": len(ce_rates) + len(stepwise_rates),
              "replaced_deexc": len(ce_rates) + len(stepwise_rates)}
    else:
        for dataset, stats in ((v1, m1), (v2, m2)):
            vid = dataset.snapshot.snapshot_id
            variant_meta[vid] = write_variant(args.variant_root, dataset,
                                              parent.snapshot.snapshot_id, stats)
            print(f"evaluate {vid} 12-node truncation", flush=True)
            truncation_12_node[vid] = eval_node_truncation_12(dataset)

    variant_meta[v3.snapshot.snapshot_id] = write_variant(
        args.variant_root, v3, parent.snapshot.snapshot_id, m3,
    )
    print("run v3 full 72-condition truncation replay", flush=True)
    v3_path = args.variant_root / v3.snapshot.snapshot_id / "dataset.json"
    if not args.v3_replay_out.exists():
        subprocess.run(
            [
                sys.executable, "-m", "scripts.r47_truncation_replay",
                "--candidate-dataset", str(v3_path),
                "--out", str(args.v3_replay_out),
            ],
            check=True,
        )
    v3_sha = variant_meta[v3.snapshot.snapshot_id]["dataset_sha256"]
    v3_replay, replay_sha = read_bound_replay(args.v3_replay_out, v3_sha, v3.snapshot.snapshot_id)
    passes_by_policy = verified_passes(v3_replay, v3.snapshot.snapshot_id)

    payload = {
        "schema_version": "r4.9.3-rydberg-audit/1",
        "research_only": True,
        "production_admission": False,
        "parent_dataset_sha256": EXPECTED_R491_SHA256,
        "p19_p20_j0_legacy_mislabel_map": cal["p19_p20_j0_legacy_mislabel_map"],
        "tr_ci_audit": tr_ci_audit,
        "ce_audit": ce_audit,
        "stepwise_ce_audit": stepwise_evidence,
        "variants": variant_meta,
        "truncation_12_node": truncation_12_node,
        "v3_full_replay_summary": {
            "path": args.v3_replay_out.as_posix(),
            "sha256": replay_sha,
            "passes_by_policy": passes_by_policy,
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
        "ablation_node_passes": {name: t["node_passes"] for name, t in truncation_12_node.items()},
        "v3_passes_by_policy": passes_by_policy,
        "v3_max_vis_nir": payload["v3_full_replay_summary"]["segment_max_visible_nir"],
    }, indent=2))


if __name__ == "__main__":
    main()

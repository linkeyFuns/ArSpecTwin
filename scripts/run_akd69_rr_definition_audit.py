# ruff: noqa: E501
"""AKD-69: verify FAC RR definitions, units, channels, zero/threshold integration and Milne relation."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import time
from pathlib import Path
from typing import Any

import numpy as np
from scipy.constants import alpha as FINE_STRUCTURE_ALPHA
from scipy.constants import e as ELEMENTARY_CHARGE_C
from scipy.constants import m_e as ELECTRON_MASS_KG
from scipy.constants import pi

from arspectwin.atomic.data_hub.cross_section_rates import maxwellian_rate_from_cross_section
from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels
from scripts.akd_common import ROOT, new_run_dir, write_csv, write_json

TRACKED_SUMMARY = ROOT / "docs/AKD_69_RR_DEFINITION_INTEGRATION_SUMMARY.json"
TEMPS = (1.0, 1.25, 1.5, 1.75, 2.0, 2.25, 2.5, 2.75, 3.0, 3.5, 4.0, 4.5)
AREA_TO_M2 = 1.0e-24  # printed RR/PI cross sections are 10^-20 cm^2


def _rr_files() -> tuple[Path, Path]:
    matches = sorted((ROOT / "outputs/adh01-08/fac").glob("akd57_rr_tier8_10sp9d_*/akd57_tier8_10sp9d.rr"))
    if not matches:
        raise FileNotFoundError("AKD-67 tier8 RR raw output not found")
    rr_path = matches[-1]
    return rr_path, rr_path.with_suffix(".lev")


def _parse_rr(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    blocks: list[dict[str, Any]] = []
    idx = 0
    while idx < len(lines):
        stripped = lines[idx].strip()
        if stripped.startswith("NELE") and "=" in stripped:
            nele = int(stripped.split("=", 1)[1])
            idx += 1
            ntrans = None
            while idx < len(lines):
                cur = lines[idx].strip()
                if cur.startswith("NTRANS") and "=" in cur:
                    ntrans = int(cur.split("=", 1)[1])
                    idx += 1
                    break
                idx += 1
            for _ in range(ntrans or 0):
                while idx < len(lines):
                    parts = lines[idx].strip().split()
                    if len(parts) == 6 and parts[0].isdigit() and parts[2].isdigit():
                        break
                    if lines[idx].strip().startswith("NELE"):
                        break
                    idx += 1
                if idx >= len(lines):
                    break
                parts = lines[idx].split()
                lower = int(parts[0])
                lower_j = int(parts[1])
                upper = int(parts[2])
                upper_j = int(parts[3])
                threshold = float(parts[4])
                idx += 1
                fit = lines[idx].split() if idx < len(lines) else []
                if len(fit) == 4:
                    try:
                        [float(x) for x in fit]
                        idx += 1
                    except ValueError:
                        pass
                rows = []
                while idx < len(lines):
                    row = lines[idx].strip().split()
                    if len(row) == 4:
                        try:
                            rows.append([float(x) for x in row])
                            idx += 1
                            continue
                        except ValueError:
                            pass
                    break
                blocks.append({
                    "nele": nele, "lower_index": lower, "lower_two_j": lower_j,
                    "upper_index": upper, "upper_two_j": upper_j, "threshold_eV": threshold,
                    "rows": rows,
                })
        else:
            idx += 1
    return {}, blocks


def _robust_maxwell(
    energy_eV: np.ndarray, sigma_m2: np.ndarray, temp_eV: float, *,
    threshold_eV: float = 0.0, cap_eV: float = 1000.0, points_per_segment: int = 1200,
) -> float:
    """Independent Maxwell integration: zeros stay zero; log-log only on positive segments; no extrapolation."""
    e = np.asarray(energy_eV, dtype=np.float64)
    s = np.asarray(sigma_m2, dtype=np.float64)
    order = np.argsort(e)
    e = e[order]
    s = s[order]
    valid = (e >= threshold_eV) & (e > 0.0) & (e <= cap_eV)
    total = 0.0
    for i in range(len(e) - 1):
        e0, e1 = e[i], e[i + 1]
        s0, s1 = s[i], s[i + 1]
        if not (valid[i] and valid[i + 1] and s0 > 0.0 and s1 > 0.0 and e1 > e0):
            continue
        grid = np.geomspace(e0, e1, points_per_segment)
        sigma = np.exp(np.interp(np.log(grid), [math.log(e0), math.log(e1)], [math.log(s0), math.log(s1)]))
        e_j = grid * ELEMENTARY_CHARGE_C
        kt_j = temp_eV * ELEMENTARY_CHARGE_C
        v = np.sqrt(2.0 * e_j / ELECTRON_MASS_KG)
        f_e = (2.0 / math.sqrt(pi)) * np.sqrt(e_j) / (kt_j ** 1.5) * np.exp(-e_j / kt_j)
        total += float(np.trapezoid(sigma * v * f_e, e_j))
    return total


def _analytic_constant_threshold(sigma0_m2: float, threshold_eV: float, temp_eV: float) -> float:
    kt_j = temp_eV * ELEMENTARY_CHARGE_C
    eth_j = threshold_eV * ELEMENTARY_CHARGE_C
    thermal_v = math.sqrt(8.0 * kt_j / (pi * ELECTRON_MASS_KG))
    return float(sigma0_m2 * thermal_v * (1.0 + eth_j / kt_j) * math.exp(-eth_j / kt_j))


def _milne_ratio(threshold_eV: float, electron_eV: float, g_lower: int, g_upper: int) -> float:
    # FAC printed columns: sigma_PI / sigma_RR = (g_f/g_b) * [2 ee (1+0.5 alpha^2 ee)] / (alpha eph)^2 in atomic units.
    hartree_ev = 27.211386018
    ee = electron_eV / hartree_ev
    eph = ee + threshold_eV / hartree_ev
    if ee <= 0.0 or eph <= 0.0:
        return float("nan")
    return float((g_upper / g_lower) * (2.0 * ee * (1.0 + 0.5 * FINE_STRUCTURE_ALPHA ** 2 * ee)) / (FINE_STRUCTURE_ALPHA * eph) ** 2)


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd69", run_id)
    rr_path, lev_path = _rr_files()
    levels = parse_fac_levels(lev_path)
    level_by_idx = {int(level["index"]): level for level in levels}
    _header, blocks = _parse_rr(rr_path)
    # Identify electron-count blocks from .lev text.
    nele_by_idx: dict[int, int] = {}
    nele: int | None = None
    for line in lev_path.read_text(encoding="utf-8", errors="replace").splitlines():
        st = line.strip()
        if st.startswith("NELE") and "=" in st:
            nele = int(st.split("=", 1)[1])
            continue
        parts = st.split()
        if nele is not None and len(parts) >= 7 and parts[0].isdigit() and parts[1] == "-1":
            nele_by_idx[int(parts[0])] = nele
    upper_indices = {idx for idx, level in level_by_idx.items() if str(level["configuration"]).replace(".", "") == "3p5"}
    upper_threshold_ev = min(float(level_by_idx[idx]["energy_eV"]) for idx in upper_indices)
    bound_indices = {idx for idx in level_by_idx if idx not in upper_indices}
    autoionizing_lower = [idx for idx in bound_indices if float(level_by_idx[idx]["energy_eV"]) >= upper_threshold_ev]
    structure_checks = {
        "level_count": len(levels),
        "upper_indices": sorted(upper_indices),
        "upper_electron_counts": sorted({nele_by_idx.get(idx) for idx in upper_indices}),
        "bound_electron_counts": sorted({nele_by_idx.get(idx) for idx in bound_indices}),
        "upper_configuration": "3p5",
        "bound_lowest_upper_threshold_eV": upper_threshold_ev,
        "autoionizing_or_nonbound_lower_indices": autoionizing_lower,
        "all_lower_states_bound_below_lowest_target_threshold": not autoionizing_lower,
        "degeneracy_check_all_2j_plus_1": all(int(level["degeneracy"]) == int(level["two_j"]) + 1 for level in levels),
        "parity_values": sorted({str(level["parity"]) for level in levels}),
    }
    channel_rows = []
    milne_rows = []
    duplicate_keys = set()
    duplicate_count = 0
    structure_problems = []
    for block in blocks:
        lower = int(block["lower_index"])
        upper = int(block["upper_index"])
        if lower not in level_by_idx or upper not in level_by_idx:
            structure_problems.append(f"unknown level index in block {lower}->{upper}")
            continue
        if upper not in upper_indices or lower not in bound_indices:
            structure_problems.append(f"wrong electron/config identity in block {lower}->{upper}")
        key = (lower, upper)
        if key in duplicate_keys:
            duplicate_count += 1
        duplicate_keys.add(key)
        rows = np.asarray(block["rows"], dtype=np.float64)
        if rows.size == 0:
            structure_problems.append(f"empty block {lower}->{upper}")
            continue
        e_ev = rows[:, 0]
        sigma_rr_m2 = rows[:, 1] * AREA_TO_M2
        sigma_pi_m2 = rows[:, 2] * AREA_TO_M2
        thr = float(block["threshold_eV"])
        g_lower = int(level_by_idx[lower]["two_j"]) + 1
        g_upper = int(level_by_idx[upper]["two_j"]) + 1
        # Milne ratio residual at selected positive-energy rows.
        for target_e in (0.01, 0.1, 1.0, 2.0, 10.0, 50.0):
            if target_e < float(e_ev.min()) or target_e > float(e_ev.max()):
                continue
            idx = int(np.argmin(np.abs(e_ev - target_e)))
            rr_val = float(sigma_rr_m2[idx])
            pi_val = float(sigma_pi_m2[idx])
            expected = _milne_ratio(thr, float(e_ev[idx]), g_lower, g_upper)
            if rr_val > 0.0 and pi_val > 0.0 and math.isfinite(expected):
                observed = pi_val / rr_val
                milne_rows.append({
                    "lower_index": lower, "upper_index": upper, "electron_energy_eV": float(e_ev[idx]),
                    "threshold_eV": thr, "g_lower": g_lower, "g_upper": g_upper,
                    "observed_pi_over_rr": observed, "expected_milne_pi_over_rr": expected,
                    "relative_residual": abs(observed - expected) / expected,
                })
        shared_rates = []
        robust_rates = []
        for temp in TEMPS:
            shared = maxwellian_rate_from_cross_section(
                type("CS", (), {"energy_grid_eV": tuple(e_ev), "cross_section_m2": tuple(sigma_rr_m2)})(), temp
            )
            robust = _robust_maxwell(e_ev, sigma_rr_m2, temp, threshold_eV=0.0, cap_eV=1000.0)
            shared_rates.append(shared)
            robust_rates.append(robust)
        channel_rows.append({
            "lower_index": lower,
            "lower_configuration": str(level_by_idx[lower]["configuration"]).replace(".", ""),
            "lower_two_j": int(level_by_idx[lower]["two_j"]),
            "lower_energy_eV": float(level_by_idx[lower]["energy_eV"]),
            "lower_electron_count": nele_by_idx.get(lower),
            "upper_index": upper,
            "upper_two_j": int(level_by_idx[upper]["two_j"]),
            "upper_energy_eV": float(level_by_idx[upper]["energy_eV"]),
            "upper_electron_count": nele_by_idx.get(upper),
            "threshold_eV": thr,
            "energy_points": len(e_ev),
            "energy_min_eV": float(e_ev.min()),
            "energy_max_eV": float(e_ev.max()),
            "rr_zero_point_count": int(np.sum(sigma_rr_m2 <= 0.0)),
            "pi_zero_point_count": int(np.sum(sigma_pi_m2 <= 0.0)),
            "rr_positive_at_first_energy": bool(sigma_rr_m2[0] > 0.0),
            "max_energy_reaches_200eV": bool(e_ev.max() >= 199.999),
            **{f"rr_rate_T{t:g}_m3_s": rate for t, rate in zip(TEMPS, robust_rates, strict=False)},
            **{f"shared_rate_T{t:g}_m3_s": rate for t, rate in zip(TEMPS, shared_rates, strict=False)},
            "max_relative_difference_shared_vs_robust": max(abs(a - b) / max(abs(b), 1e-300) for a, b in zip(shared_rates, robust_rates, strict=False)),
        })
    write_csv(output_dir / "akd69_unweighted_rr_channels.csv", channel_rows)
    # Analytical/zero-gap integration benchmark.
    analytic_tests = []
    for e0, sigma0, temp in ((1.0, 1e-20, 2.0), (10.0, 2e-20, 1.5), (15.0, 5e-21, 4.5)):
        grid = np.concatenate(([0.0, 0.2, 0.5, 0.9], np.geomspace(e0, 100.0, 35)))
        grid = np.sort(np.unique(grid))
        sigma = np.where(grid >= e0, sigma0, 0.0)
        robust = _robust_maxwell(grid, sigma, temp, threshold_eV=e0, cap_eV=1000.0)
        analytic = _analytic_constant_threshold(sigma0, e0, temp)
        # shared integrator on a zero-containing grid bridges only positive points; compare separately.
        shared = maxwellian_rate_from_cross_section(type("CS", (), {"energy_grid_eV": tuple(grid), "cross_section_m2": tuple(sigma)})(), temp)
        analytic_tests.append({
            "threshold_eV": e0, "sigma0_m2": sigma0, "temperature_eV": temp,
            "analytic_rate_m3_s": analytic, "robust_rate_m3_s": robust,
            "robust_relative_error_vs_analytic": abs(robust - analytic) / analytic,
            "shared_rate_m3_s": shared, "shared_relative_error_vs_analytic": abs(shared - analytic) / analytic,
        })
    # Explicit internal zero-gap test: shared log-log interpolation bridges across a zero point; robust does not.
    gap_grid = np.asarray([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 10.0])
    gap_sigma = np.asarray([1e-20, 1e-20, 0.0, 1e-20, 1e-20, 1e-20, 1e-20])
    gap_robust = _robust_maxwell(gap_grid, gap_sigma, 2.0, threshold_eV=0.0)
    gap_shared = maxwellian_rate_from_cross_section(type("CS", (), {"energy_grid_eV": tuple(gap_grid), "cross_section_m2": tuple(gap_sigma)})(), 2.0)
    # cap sensitivity at 2 eV on tier8 total
    cap_rows = []
    for cap in (100.0, 200.0, 500.0, 1000.0):
        total_cap = 0.0
        for block in blocks:
            if int(block["upper_index"]) not in upper_indices or int(block["lower_index"]) not in bound_indices:
                continue
            rows = np.asarray(block["rows"], dtype=np.float64)
            total_cap += _robust_maxwell(rows[:, 0], rows[:, 1] * AREA_TO_M2, 2.0, cap_eV=cap)
        cap_rows.append({"cap_eV": cap, "total_rate_at_2eV_m3_s": total_cap})
    milne_residuals = [row["relative_residual"] for row in milne_rows]
    shared_vs_robust = [row["max_relative_difference_shared_vs_robust"] for row in channel_rows]
    summary = {
        "milestone": "AKD-69 FAC RR physical definition, units, channel and integration verification",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "raw_rr": {
            "path": rr_path.relative_to(ROOT).as_posix(),
            "sha256": __import__("scripts.akd_common", fromlist=["sha256_file"]).sha256_file(rr_path),
            "lev_path": lev_path.relative_to(ROOT).as_posix(),
            "lev_sha256": __import__("scripts.akd_common", fromlist=["sha256_file"]).sha256_file(lev_path),
        },
        "column_definition": {
            "column_1": "electron kinetic energy above threshold in eV (printed eu*HARTREE_EV)",
            "column_2": "radiative recombination cross section in printed 10^-20 cm^2; convert to m^2 by 1e-24",
            "column_3": "photoionization cross section in printed 10^-20 cm^2; convert to m^2 by 1e-24",
            "column_4": "weighted oscillator strength (dimensionless printed FAC strength)",
            "verified_from": "FAC 1.1.5 faclib/dbase.c PrintRRTable + manual; Milne relation residual median below.",
        },
        "structure_checks": structure_checks,
        "channel_count": len(channel_rows),
        "duplicate_channel_count": duplicate_count,
        "structure_problems": structure_problems,
        "milne_relation": {
            "checked_rows": len(milne_rows),
            "median_relative_residual": statistics.median(milne_residuals) if milne_residuals else None,
            "max_relative_residual": max(milne_residuals) if milne_residuals else None,
            "rows_local_csv": None,
        },
        "integration_verification": {
            "shared_integrator": "positive-only log-log dense 20000-point quadrature from first positive point to min(Emax,1000 eV)",
            "robust_integrator": "independent segment-wise log-log integration over positive intervals only, zero below threshold/zero points, cap sensitivity explicit, no extrapolation beyond grid",
            "channel_shared_vs_robust_max_relative_difference": max(shared_vs_robust) if shared_vs_robust else None,
            "analytic_benchmarks": analytic_tests,
            "zero_gap_test": {
                "robust_rate": gap_robust, "shared_rate": gap_shared,
                "note": "shared positive-only interpolation bridges an explicit internal zero gap; robust segment integration does not; all production RR channels were checked for zero holes below.",
            },
            "high_energy_cap_sensitivity_tier8": cap_rows,
            "rr_zero_point_count_total": sum(row["rr_zero_point_count"] for row in channel_rows),
        },
        "channel_rows_local_csv": (output_dir / "akd69_unweighted_rr_channels.csv").relative_to(ROOT).as_posix(),
        "status": "PASS" if not autoionizing_lower and not structure_problems and duplicate_count == 0 and milne_residuals and max(milne_residuals) < 0.05 else "CHECK",
        "notes": "All RR cross sections are per-block unweighted, state-to-state rates; degeneracy weighting is not applied to individual channel rates.",
    }
    if milne_rows:
        write_csv(output_dir / "akd69_milne_check.csv", milne_rows)
        summary["milne_relation"]["rows_local_csv"] = (output_dir / "akd69_milne_check.csv").relative_to(ROOT).as_posix()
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
        "status": summary["status"], "channel_count": summary["channel_count"],
        "structure_checks": summary["structure_checks"], "milne": summary["milne_relation"],
        "integration": {k: v for k, v in summary["integration_verification"].items() if k not in ("analytic_benchmarks", "high_energy_cap_sensitivity_tier8", "zero_gap_test")},
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

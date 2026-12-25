# ruff: noqa: E501
"""CR v1.3 M3-01 independent audit of ionization and paired three-body recombination.

Checks FAC CI rate units by independent Maxwellian integration of the FAC CI fit/table,
per-state thresholds before/after NIST alignment, the two Ar II parent channels, the
detailed-balance TBR pairing with its ne^2 density factor, and absence of duplicate or
zero-threshold patched channels.
"""

from __future__ import annotations

import argparse
import json
import math
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np
from scipy.constants import elementary_charge, m_e, physical_constants
from scipy.constants import h as h_planck
from scipy.integrate import quad

from arspectwin.atomic.data_hub.fac_backend import parse_fac_levels, parse_fac_rate_table
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.rate_evaluation import evaluate_kinetic_process
from arspectwin.simulate.cr_model_registry import ROOT
from scripts.akd_common import new_run_dir, write_json

TRACKED = ROOT / "docs/CRV13_M3_IONIZATION_TBR_AUDIT_SUMMARY.json"
ASSEMBLY = ROOT / "docs/CRV13_SPD_ASSEMBLY_SUMMARY.json"
NIST_IP_EV = 15.7596119
T_CE = (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5)
BOHR_RADIUS_M = physical_constants["Bohr radius"][0]
HARTREE_J = physical_constants["Hartree energy"][0]


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _norm(conf: str) -> str:
    return str(conf).replace(".", "").replace(" ", "")


def _state_two_j(level: Any) -> int:
    if getattr(level, "j_value", None) is not None:
        try:
            return int(round(2.0 * float(level.j_value)))
        except (TypeError, ValueError):
            pass
    return int(level.degeneracy) - 1


def _fac_block_thresholds(fac_dir: Path) -> dict[tuple[int, int], float]:
    return {
        (int(b["lower_index"]), int(b["upper_index"])): float(b["threshold_eV"])
        for b in parse_fac_rate_table(fac_dir / "spd.cir")
    }


def _parse_ci_text(path: Path) -> dict[tuple[int, int], dict[str, Any]]:
    """Parse FAC CI verbose text blocks: header, 4 fit params and 6 (E, Omega, sigma) rows."""
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    out: dict[tuple[int, int], dict[str, Any]] = {}
    index = 0
    while index < len(lines):
        parts = lines[index].split()
        if len(parts) == 6 and parts[0].isdigit() and parts[2].isdigit():
            try:
                lower, upper = int(parts[0]), int(parts[2])
                threshold = float(parts[4])
            except ValueError:
                index += 1
                continue
            params: list[float] = []
            rows: list[tuple[float, float, float]] = []
            cursor = index + 1
            while cursor < len(lines) and len(rows) < 6:
                fields = lines[cursor].split()
                if len(fields) == 4 and not params:
                    try:
                        params = [float(x) for x in fields]
                    except ValueError:
                        break
                elif len(fields) == 3:
                    try:
                        rows.append((float(fields[0]), float(fields[1]), float(fields[2])))
                    except ValueError:
                        break
                else:
                    break
                cursor += 1
            out[(lower, upper)] = {"threshold_eV": threshold, "params": params, "rows": rows}
            index = cursor
            continue
        index += 1
    return out


def _omega_from_fit(energy_eV: float, threshold_eV: float, params: list[float]) -> float:
    if energy_eV <= threshold_eV or threshold_eV <= 0:
        return 0.0
    x = energy_eV / threshold_eV
    y = 1.0 - 1.0 / x
    value = params[0] * math.log(x) + params[1] * y * y + params[2] * y / x + params[3] * y / (x * x)
    return max(value, 0.0)


def _maxwell_rate_from_fit(temperature_eV: float, threshold_eV: float, params: list[float], statistical_weight: int) -> float:
    """Independent numerical integration k(Te) = integral sigma(E) v(E) f_Maxwell(E) dE."""
    kt_j = temperature_eV * elementary_charge

    def sigma_m2(energy_eV: float) -> float:
        omega = _omega_from_fit(energy_eV, threshold_eV, params)
        k0_squared = 2.0 * energy_eV * elementary_charge / HARTREE_J
        return omega / (k0_squared * statistical_weight) * BOHR_RADIUS_M**2

    def integrand(energy_eV: float) -> float:
        energy_j = energy_eV * elementary_charge
        velocity = math.sqrt(2.0 * energy_j / m_e)
        maxwell = 2.0 / math.sqrt(math.pi) * kt_j ** -1.5 * math.sqrt(energy_j) * math.exp(-energy_j / kt_j)
        return sigma_m2(energy_eV) * velocity * maxwell * elementary_charge

    upper = max(threshold_eV + 60.0 * temperature_eV, 50.0)
    value, _err = quad(integrand, threshold_eV, upper, limit=200)
    return float(value)


def _maxwell_rate_from_rows(temperature_eV: float, threshold_eV: float, rows: list[tuple[float, float, float]], statistical_weight: int) -> float:
    """Independent trapezoidal integration of the printed (E, Omega) cross-section table."""
    if not rows:
        return 0.0
    energies = np.asarray([r[0] for r in rows], dtype=np.float64)
    omegas = np.asarray([r[1] for r in rows], dtype=np.float64)
    kt_j = temperature_eV * elementary_charge
    order = np.argsort(energies)
    energies, omegas = energies[order], omegas[order]

    def sigma_m2(energy_eV: float) -> float:
        omega = float(np.interp(energy_eV, energies, omegas))
        k0_squared = 2.0 * energy_eV * elementary_charge / HARTREE_J
        return max(omega, 0.0) / (k0_squared * statistical_weight) * BOHR_RADIUS_M**2

    def integrand(energy_eV: float) -> float:
        energy_j = energy_eV * elementary_charge
        velocity = math.sqrt(2.0 * energy_j / m_e)
        maxwell = 2.0 / math.sqrt(math.pi) * kt_j ** -1.5 * math.sqrt(energy_j) * math.exp(-energy_j / kt_j)
        return sigma_m2(energy_eV) * velocity * maxwell * elementary_charge

    upper = max(float(energies[-1]), threshold_eV + 60.0 * temperature_eV)
    value, _err = quad(integrand, threshold_eV, upper, limit=200)
    return float(value)


def _independent_three_body_rate(ionization_m3_s: float, temperature_eV: float, threshold_eV: float, neutral_weight: int, ion_weight: int) -> float:
    """Detailed-balance beta = k * g_n/(2 g_ion) * (h^2/(2*pi*m_e*kB*T))^(3/2) * exp(chi/kB*T), coded locally."""
    if ionization_m3_s <= 0.0:
        return 0.0
    kt_joule = temperature_eV * elementary_charge
    thermal_de_broglie_cubed = (h_planck * h_planck / (2.0 * math.pi * m_e * kt_joule)) ** 1.5
    weight_factor = neutral_weight / (2.0 * ion_weight)
    return float(ionization_m3_s * weight_factor * thermal_de_broglie_cubed * math.exp(threshold_eV / temperature_eV))


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("crv13_m3_ion_tbr", run_id)
    assembly = _load(ASSEMBLY)
    fac_dir = ROOT / assembly["fac_inputs"]["fac_dir"]
    e20 = AtomicKineticDataset.model_validate_json((ROOT / assembly["models"]["E20_explicit_n11_20"]["dataset_path"]).read_text(encoding="utf-8"))
    levels = {lv.level_id: lv for lv in e20.snapshot.levels}
    fast_levels = parse_fac_levels(fac_dir / "spd.lev")
    fac_thresholds = _fac_block_thresholds(fac_dir)
    ci_text = _parse_ci_text(fac_dir / "spd.ci.txt")
    ci_procs = [p for p in e20.processes if p.process_id.startswith("crv13_fac_ion:")]
    tbr_procs = [p for p in e20.processes if p.process_id.startswith("crv13_fac_tbr:")]
    parent_deg = {"ArII:T01": int(levels["ArII:T01"].degeneracy), "ArII:T02": int(levels["ArII:T02"].degeneracy)}
    # --- Channel pairing / duplicate checks ---
    ci_by_state: dict[str, dict[str, Any]] = defaultdict(dict)
    for proc in ci_procs:
        ci_by_state[proc.from_level_id][proc.to_level_id] = proc
    tbr_by_state: dict[str, dict[str, Any]] = defaultdict(dict)
    for proc in tbr_procs:
        tbr_by_state[proc.to_level_id][proc.from_level_id] = proc
    new_states = sorted({p.from_level_id for p in ci_procs})
    pairing_complete = all(
        set(ci_by_state[s]) == {"ArII:T01", "ArII:T02"} and set(tbr_by_state[s]) == {"ArII:T01", "ArII:T02"}
        for s in new_states
    )
    duplicate_ci_endpoints = len(ci_procs) - len({(p.from_level_id, p.to_level_id) for p in ci_procs})
    duplicate_tbr_endpoints = len(tbr_procs) - len({(p.from_level_id, p.to_level_id) for p in tbr_procs})
    # --- Units, density power and detailed-balance checks ---
    unit_counts: Counter[str] = Counter()
    density_power_counts: Counter[int] = Counter()
    for proc in ci_procs + tbr_procs:
        evaluation = evaluate_kinetic_process(proc, 1.5)
        unit_counts[evaluation.canonical_unit] += 1
        density_power_counts[evaluation.density_power] += 1
    # --- Threshold audit ---
    min_threshold = math.inf
    clamped_thresholds = 0
    threshold_rows: list[dict[str, Any]] = []
    max_threshold_mismatch = 0.0
    threshold_by_state: dict[str, dict[str, float]] = {}
    for state_id in new_states:
        state = levels[state_id]
        source_fac_index = None
        # locate FAC index by config/2J/energy-rank using same deterministic rule as assembly
        conf = _norm(state.configuration)
        two_j = _state_two_j(state)
        candidates = [
            lv for lv in fast_levels
            if _norm(lv["configuration"]) == conf and int(lv["two_j"]) == two_j
        ]
        candidates.sort(key=lambda lv: float(lv["energy_eV"]))
        rank = int(state.level_id.rsplit("_r", 1)[1])
        if rank < len(candidates):
            source_fac_index = int(candidates[rank]["index"])
        for target_id in ("ArII:T01", "ArII:T02"):
            raw = NIST_IP_EV + float(levels[target_id].energy_eV) - float(state.energy_eV)
            clamped = 0.0 if raw <= 0 else raw
            if raw <= 0:
                clamped_thresholds += 1
            min_threshold = min(min_threshold, clamped)
            threshold_by_state.setdefault(state_id, {})[target_id] = clamped
            mismatch = None
            if source_fac_index is not None:
                fac_thr = fac_thresholds.get((source_fac_index, 505 if target_id == "ArII:T01" else 506))
                if fac_thr is not None:
                    fac_target_offset = 0.0 if target_id == "ArII:T01" else (14.8531653 - 14.6710745)
                    expected = fac_thr + (float(levels[target_id].energy_eV) - fac_target_offset)
                    mismatch = abs(clamped - expected)
                    max_threshold_mismatch = max(max_threshold_mismatch, mismatch)
            threshold_rows.append({
                "state_id": state_id, "target": target_id, "raw_threshold_eV": raw,
                "threshold_used_eV": clamped, "fac_threshold_mismatch_eV": mismatch,
            })
    # --- TBR detailed balance recomputation ---
    tbr_max_rel_error = 0.0
    tbr_rows = 0
    for state_id in new_states:
        neutral_deg = int(levels[state_id].degeneracy)
        for target_id, proc in tbr_by_state[state_id].items():
            threshold = threshold_by_state[state_id][target_id]
            ionization_proc = ci_by_state[state_id][target_id]
            stored = [float(v) for v in proc.values]
            grid = [float(t) for t in proc.grid_eV]
            expected = [
                _independent_three_body_rate(
                    float(k), float(t), threshold, neutral_deg, parent_deg[target_id]
                )
                for k, t in zip((float(v) for v in ionization_proc.values), grid, strict=True)
            ]
            for s_val, e_val in zip(stored, expected, strict=True):
                if e_val > 0:
                    tbr_max_rel_error = max(tbr_max_rel_error, abs(s_val - e_val) / e_val)
            tbr_rows += 1
    # --- Representative independent integration cross-check ---
    def representative_state_ids() -> list[str]:
        wanted = [("3p5.11s1", 4, 0), ("3p5.15d1", 8, 0), ("3p5.19p1", 2, 1), ("3p5.20d1", 6, 2)]
        chosen: list[str] = []
        for conf, two_j, rank in wanted:
            sid = f"ArI:CRV13_{conf.split('.')[1][:-1]}_tj{two_j}_r{rank}"
            if sid in levels:
                chosen.append(sid)
        return chosen
    integration_rows = []
    for state_id in representative_state_ids():
        state = levels[state_id]
        conf = _norm(state.configuration)
        two_j = _state_two_j(state)
        candidates = sorted(
            [lv for lv in fast_levels if _norm(lv["configuration"]) == conf and int(lv["two_j"]) == two_j],
            key=lambda lv: float(lv["energy_eV"]),
        )
        rank = int(state.level_id.rsplit("_r", 1)[1])
        fac_index = int(candidates[rank]["index"])
        fac_state_energy = float(candidates[rank]["energy_eV"])
        for target_id, target_fac_index in (("ArII:T01", 505), ("ArII:T02", 506)):
            block = ci_text.get((fac_index, target_fac_index))
            if block is None or not block["params"]:
                continue
            threshold_fac = block["threshold_eV"]
            # TBR / process values
            proc = ci_by_state[state_id][target_id]
            model_values = [float(v) for v in proc.values]
            fac_printed = next(
                (b for b in parse_fac_rate_table(fac_dir / "spd.cir") if int(b["lower_index"]) == fac_index and int(b["upper_index"]) == target_fac_index),
                None,
            )
            if fac_printed is None:
                continue
            rows = fac_printed["rows"]
            printed = [[float(r[0]), float(r[2]) * 1e-16] for r in rows]
            fit_rates = [_maxwell_rate_from_fit(t, threshold_fac, block["params"], int(levels[state_id].degeneracy)) for t in T_CE]
            row_rates = [_maxwell_rate_from_rows(t, threshold_fac, block["rows"], int(levels[state_id].degeneracy)) for t in T_CE]
            ratios_fit = [fit / p[1] for fit, p in zip(fit_rates, printed, strict=True) if p[1] > 0]
            ratios_rows = [row / p[1] for row, p in zip(row_rates, printed, strict=True) if p[1] > 0]
            integration_rows.append({
                "state_id": state_id, "target": target_id, "fac_lower_index": fac_index, "fac_upper_index": target_fac_index,
                "fac_state_energy_eV": fac_state_energy, "nist_aligned_energy_eV": float(state.energy_eV),
                "fac_block_threshold_eV": threshold_fac, "model_threshold_eV": threshold_by_state[state_id][target_id],
                "temperature_grid_eV": list(T_CE),
                "printed_fac_rate_m3_s": [p[1] for p in printed],
                "independent_fit_integral_m3_s": fit_rates,
                "independent_row_integral_m3_s": row_rates,
                "fit_over_printed_mean": float(np.mean(ratios_fit)) if ratios_fit else None,
                "fit_over_printed_min": float(np.min(ratios_fit)) if ratios_fit else None,
                "fit_over_printed_max": float(np.max(ratios_fit)) if ratios_fit else None,
                "rows_over_printed_mean": float(np.mean(ratios_rows)) if ratios_rows else None,
                "model_rate_at_grid_m3_s": model_values,
            })
    # --- Model-level consistency: model rates equal printed FAC rates interpolated on TE grid ---
    printed_by_pair = {
        (int(b["lower_index"]), int(b["upper_index"])): np.asarray([float(r[2]) for r in b["rows"]], dtype=np.float64) * 1e-16
        for b in parse_fac_rate_table(fac_dir / "spd.cir")
    }
    model_vs_printed_max_rel = 0.0
    for state_id in representative_state_ids():
        state = levels[state_id]
        conf = _norm(state.configuration)
        two_j = _state_two_j(state)
        rank = int(state.level_id.rsplit("_r", 1)[1])
        candidates = sorted(
            [lv for lv in fast_levels if _norm(lv["configuration"]) == conf and int(lv["two_j"]) == two_j],
            key=lambda lv: float(lv["energy_eV"]),
        )
        fac_index = int(candidates[rank]["index"])
        for target_id, target_fac_index in (("ArII:T01", 505), ("ArII:T02", 506)):
            proc = ci_by_state[state_id][target_id]
            vals = np.asarray(proc.values, dtype=np.float64)
            grid = np.asarray(proc.grid_eV, dtype=np.float64)
            printed = printed_by_pair[(fac_index, target_fac_index)]
            # model grid is the common TE_GRID (1.0..4.5 step 0.25); compare at the FAC printed temperatures
            model_at_printed = np.interp(np.asarray(T_CE), grid, vals)
            rel = np.abs(model_at_printed - printed) / np.maximum(printed, 1e-300)
            model_vs_printed_max_rel = max(model_vs_printed_max_rel, float(np.max(rel)))
    checks = {
        "ci_tbr_pairs_complete_two_parents": len(new_states) == 260 and len(ci_procs) == 520 and len(tbr_procs) == 520 and pairing_complete,
        "no_duplicate_ci_or_tbr_endpoints": duplicate_ci_endpoints == 0 and duplicate_tbr_endpoints == 0,
        "units_m3_s_and_m6_s_with_ne2_power": unit_counts == {"m3/s": 520, "m6/s": 520} and density_power_counts == {1: 520, 2: 520},
        "all_thresholds_strictly_positive": clamped_thresholds == 0 and min_threshold > 0.0,
        "thresholds_consistent_with_fac_and_nist": max_threshold_mismatch < 0.01,
        "tbr_detailed_balance_reproduces_stored_values": tbr_rows == 520 and tbr_max_rel_error < 1e-10,
        "independent_integration_rows_present": len(integration_rows) >= 4,
        "independent_integration_agrees_with_printed_rates_within_20pct": all(
            0.8 <= float(row["fit_over_printed_mean"]) <= 1.2 and 0.8 <= float(row["rows_over_printed_mean"]) <= 1.2
            and (row["fit_over_printed_min"] is None or 0.7 <= float(row["fit_over_printed_min"]) <= 1.3)
            for row in integration_rows
        ),
        "model_ci_rates_reproduce_printed_fac_table": model_vs_printed_max_rel < 5e-3,
    }
    summary = {
        "milestone": "CR v1.3 M3-01 independent ionization and paired three-body recombination audit",
        "date": "2026-12-25", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "new_explicit_states_checked": len(new_states),
        "ci_process_count": len(ci_procs), "tbr_process_count": len(tbr_procs),
        "ar2_parent_channels": {"ArII:T01": {"two_j": 3, "degeneracy": 4, "fac_index": 505}, "ArII:T02": {"two_j": 1, "degeneracy": 2, "fac_index": 506, "nist_energy_eV": float(levels["ArII:T02"].energy_eV), "fac_splitting_eV": 14.8531653 - 14.6710745}},
        "unit_counts": dict(unit_counts), "density_power_counts": {str(k): int(v) for k, v in density_power_counts.items()},
        "threshold_audit": {
            "min_threshold_eV": min_threshold, "clamped_threshold_count": clamped_thresholds,
            "max_abs_mismatch_vs_fac_block_minus_nist_shift_eV": max_threshold_mismatch,
            "nist_ip_eV": NIST_IP_EV, "fac_ar2_ground_energy_eV": 14.6710745, "nist_alignment_shift_eV": NIST_IP_EV - 14.6710745,
            "rows_sample": threshold_rows[:12],
        },
        "tbr_detailed_balance": {
            "rows": tbr_rows, "max_relative_error": tbr_max_rel_error, "density_power": 2,
            "implementation": "independent local implementation of the detailed-balance formula in the audit script; does not import the production three_body_from_ionization routine",
        },
        "independent_integration_crosscheck": integration_rows,
        "model_ci_vs_printed_fac_max_relative_difference": model_vs_printed_max_rel,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "Excitation-ionization to excited Ar II levels is not included in the FAC CI target set (only the two Ar II 3p5 parent levels).",
            "Independent integration validates the FAC fit-based rate normalization and unit conversion; it is not an independent atomic-physics cross section source.",
            "Only representative states are integrated independently; all 520 channels are checked for pairing, units, thresholds and an independent re-implementation of the detailed-balance formula.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    write_json(TRACKED, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    s = run_study(args.run_id)
    print(json.dumps({
        "run_id": s["run_id"], "status": s["status"], "checks": s["checks"],
        "threshold": {k: v for k, v in s["threshold_audit"].items() if k != "rows_sample"},
        "tbr": s["tbr_detailed_balance"], "units": s["unit_counts"],
        "integration": [{k: r[k] for k in ("state_id", "target", "fit_over_printed_mean", "rows_over_printed_mean", "fac_block_threshold_eV", "model_threshold_eV")} for r in s["independent_integration_crosscheck"]],
        "model_vs_printed": s["model_ci_vs_printed_fac_max_relative_difference"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

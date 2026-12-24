# ruff: noqa: E501
"""AKD-60: Ar I ground-state ionization source arbitration from raw cross sections to unified Maxwell rates."""

from __future__ import annotations

import argparse
import json
import math
import shlex
import subprocess
import time
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
from scipy.constants import e as ELEMENTARY_CHARGE_C
from scipy.constants import m_e as ELECTRON_MASS_KG
from scipy.constants import pi

from arspectwin.atomic.adf_parsers import parse_adf07
from arspectwin.atomic.data_hub import DataWorkbench
from arspectwin.atomic.data_hub.adapters import parse_asset
from arspectwin.atomic.data_hub.cross_section_rates import maxwellian_rate_from_cross_section
from arspectwin.atomic.lxcat import LXCatCollisionType, parse_lxcat_cross_sections
from scripts.akd_common import ROOT, new_run_dir, sha256_file, write_csv, write_json
from scripts.run_akd19_23_cr_full_research import OPEN_ADAS_MANIFEST, _load_yaml

TRACKED_SUMMARY = ROOT / "docs/AKD_60_GROUND_IONIZATION_ARBITRATION_SUMMARY.json"
TEMPS = (1.0, 1.25, 1.5, 1.75, 2.0, 2.25, 2.5, 2.75, 3.0, 3.5, 4.0, 4.5)
RAW_ENERGIES_EV = (16.0, 18.0, 20.0, 25.0, 30.0, 50.0, 100.0)
NIST_AR1_IP_EV = 15.7596119
FAC_PRINTED_AREA_TO_M2 = 1.0e-24
FAC_DIRS = {
    "fac_ar1_small": ROOT / "outputs/akd01-akd07/fac/akd18/ar1_small/ar1_small",
    "fac_ar1_large": ROOT / "outputs/akd01-akd07/fac/akd18/ar1_large/ar1_large",
}


def _is_number(text: str) -> bool:
    try:
        float(text)
        return True
    except ValueError:
        return False


def _to_wsl(path: Path) -> str:
    completed = subprocess.run(["wsl", "-e", "wslpath", "-a", "-u", str(path)], capture_output=True, text=True, timeout=30, check=True)
    return completed.stdout.strip()


def _print_fac_ci_table(prefix: Path, output_dir: Path, name: str) -> dict[str, Any]:
    ci_b = prefix.with_suffix(".ci.b")
    lev_b = prefix.with_suffix(".lev.b")
    if not ci_b.is_file() or not lev_b.is_file():
        return {"available": False, "reason": f"missing FAC files for {name}"}
    out_path = output_dir / f"{name}_ci.txt"
    script_path = output_dir / f"{name}_print.py"
    script_text = (
        "from pfac import fac\n"
        "fac.SetAtom('Ar')\n"
        f"fac.MemENTable({str(_to_wsl(lev_b))!r})\n"
        f"fac.PrintTable({str(_to_wsl(ci_b))!r}, {str(_to_wsl(out_path))!r}, 1)\n"
        "print('AKD60_FAC_PRINT_OK')\n"
    )
    script_path.write_text(script_text, encoding="utf-8", newline="\n")
    command = (
        "PYTHONPATH=$HOME/akd-fac/fac/build/lib.linux-x86_64-cpython-312 "
        f"timeout 120 $HOME/akd-fac/env/bin/python {shlex.quote(_to_wsl(script_path))}"
    )
    completed = subprocess.run(["wsl", "-e", "bash", "-lc", command], capture_output=True, text=True, timeout=150, check=False)
    log_path = output_dir / f"{name}_print.log"
    log_path.write_text(completed.stdout + completed.stderr, encoding="utf-8", newline="\n")
    return {
        "available": completed.returncode == 0 and out_path.is_file(),
        "returncode": completed.returncode,
        "ci_b_path": ci_b.relative_to(ROOT).as_posix(),
        "ci_b_sha256": sha256_file(ci_b),
        "lev_b_path": lev_b.relative_to(ROOT).as_posix(),
        "lev_b_sha256": sha256_file(lev_b),
        "printed_table_local": out_path.relative_to(ROOT).as_posix(),
    }


def _parse_fac_ci_ground_ionization(path: Path) -> list[dict[str, Any]]:
    transitions: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.split()
        if len(parts) == 6 and parts[0].isdigit() and parts[2].isdigit() and _is_number(parts[4]):
            current = {
                "lower_index": int(parts[0]),
                "upper_index": int(parts[2]),
                "threshold_eV": float(parts[4]),
                "rows": [],
            }
            transitions.append(current)
        elif current is not None and len(parts) == 3 and all(_is_number(item) for item in parts):
            current["rows"].append((float(parts[0]), float(parts[2])))
    result = []
    for item in transitions:
        if item["lower_index"] != 0 or item["threshold_eV"] <= 14.0 or not item["rows"]:
            continue
        thresh = float(item["threshold_eV"])
        excess = np.asarray([row[0] for row in item["rows"]], dtype=np.float64)
        xs = np.asarray([row[1] * FAC_PRINTED_AREA_TO_M2 for row in item["rows"]], dtype=np.float64)
        order = np.argsort(thresh + excess)
        grid_total = (thresh + excess)[order]
        xs = xs[order]
        positive = xs > 0.0
        if not np.any(positive):
            continue
        result.append({
            "lower_index": item["lower_index"],
            "upper_index": item["upper_index"],
            "threshold_eV": thresh,
            "energy_grid_eV": grid_total,
            "cross_section_m2": xs,
            "excess_grid_eV": excess[order],
        })
    return result


def _fac_rate_and_branches(transitions: list[dict[str, Any]], temps: tuple[float, ...]) -> dict[str, Any]:
    per_branch = []
    for tr in transitions:
        cs = SimpleNamespace(energy_grid_eV=tuple(tr["energy_grid_eV"]), cross_section_m2=tuple(tr["cross_section_m2"]))
        series = [maxwellian_rate_from_cross_section(cs, temp) for temp in temps]
        per_branch.append({"upper_index": tr["upper_index"], "threshold_eV": tr["threshold_eV"], "rates": series})
    total = [float(sum(branch["rates"][i] for branch in per_branch)) for i in range(len(temps))]
    return {"per_branch": per_branch, "total": total}


def _fac_xs_at(transitions: list[dict[str, Any]], energy_ev: float) -> float:
    total = 0.0
    for tr in transitions:
        grid = np.asarray(tr["energy_grid_eV"], dtype=np.float64)
        xs = np.asarray(tr["cross_section_m2"], dtype=np.float64)
        mask = (grid > 0.0) & (xs > 0.0)
        if not np.any(mask) or energy_ev <= float(grid[mask].min()) or energy_ev > float(grid.max()):
            continue
        total += float(np.exp(np.interp(np.log(energy_ev), np.log(grid[mask]), np.log(xs[mask]))))
    return total


def _xs_at(cross_section: Any, energy_ev: float) -> float:
    grid = np.asarray(cross_section.energy_grid_eV, dtype=np.float64)
    xs = np.asarray(cross_section.cross_section_m2, dtype=np.float64)
    mask = (grid > 0.0) & (xs > 0.0)
    if not np.any(mask) or energy_ev < float(grid[mask].min()) or energy_ev > float(grid[mask].max()):
        return 0.0
    if energy_ev == float(grid[mask].min()):
        return float(xs[mask][0])
    return float(np.exp(np.interp(np.log(energy_ev), np.log(grid[mask]), np.log(xs[mask]))))


def _native_linear_rate(cross_section: Any, temp_ev: float) -> float:
    grid = np.asarray(cross_section.energy_grid_eV, dtype=np.float64)
    xs = np.asarray(cross_section.cross_section_m2, dtype=np.float64)
    mask = (grid > 0.0) & (xs > 0.0)
    if not np.any(mask) or len(grid) < 2:
        return 0.0
    e_j = grid * ELEMENTARY_CHARGE_C
    velocity = np.sqrt(2.0 * e_j / ELECTRON_MASS_KG)
    kt_j = temp_ev * ELEMENTARY_CHARGE_C
    f_e = (2.0 / math.sqrt(pi)) * np.sqrt(np.maximum(e_j, 0.0)) / (kt_j ** 1.5) * np.exp(-e_j / kt_j)
    return float(np.trapezoid(xs * velocity * f_e, e_j))


def _clip_cross_section(cross_section: Any, cap_ev: float) -> Any:
    grid = np.asarray(cross_section.energy_grid_eV, dtype=np.float64)
    xs = np.asarray(cross_section.cross_section_m2, dtype=np.float64)
    keep = grid <= cap_ev
    return replace(cross_section, energy_grid_eV=tuple(float(v) for v in grid[keep]), cross_section_m2=tuple(float(v) for v in xs[keep]))


def _adf07_curve(filename: str) -> dict[str, Any] | None:
    manifest = _load_yaml(OPEN_ADAS_MANIFEST)
    try:
        entry = next(item for item in manifest["files"] if item["filename"] == filename)
    except StopIteration:
        return None
    path = ROOT / entry["path"]
    actual = sha256_file(path)
    if actual != str(entry["sha256"]):
        raise ValueError(f"{filename}: SHA-256 mismatch")
    dataset = parse_adf07(path.read_text(encoding="utf-8", errors="replace"))
    reaction = next((r for r in dataset.reactions if r.selection == 1), None)
    if reaction is None:
        return None
    temps = np.asarray(reaction.temperatures_eV, dtype=np.float64)
    rates_cm3 = np.asarray(reaction.rate_coefficients_cm3_s, dtype=np.float64) * 1e-6
    rates = [float(np.exp(np.interp(math.log(te), np.log(temps), np.log(rates_cm3)))) for te in TEMPS]
    return {
        "filename": filename,
        "path": entry["path"],
        "sha256": actual,
        "threshold_eV": float(reaction.ionisation_potential_cm1) * 1.239841984e-4,
        "temperature_range_eV": [float(temps.min()), float(temps.max())],
        "rates_m3_s": rates,
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd60", run_id)
    workbench = DataWorkbench(ROOT)
    aladdin_bundle = parse_asset(ROOT, workbench.registry.get("nifs_aladdin_ar_ionization"))
    ieej_bundle = parse_asset(ROOT, workbench.registry.get("nifs_ieej_ar_cross_sections"))
    aladdin_cs = next(cs for cs in aladdin_bundle.cross_sections if "Ar+00" in cs.process_id)
    ieej_cs = next(cs for cs in ieej_bundle.cross_sections if ":ionization:" in cs.process_id)
    puech_manifest = _load_yaml(ROOT / "data/manifests/lxcat_puech_ar_complete_20260911.yaml")
    puech_raw = puech_manifest["raw_artifact"]
    puech_path = ROOT / puech_raw["path"]
    puech_actual_sha = sha256_file(puech_path)
    if puech_actual_sha != str(puech_raw["sha256"]):
        raise ValueError("Puech raw SHA-256 mismatch")
    puech_dataset = parse_lxcat_cross_sections(puech_path.read_text(encoding="utf-8", errors="replace"))
    puech_process = next(p for p in puech_dataset.processes if p.collision_type == LXCatCollisionType.IONIZATION)
    puech_cs = type(aladdin_cs)(
        source_id="lxcat-puech-ar-local",
        process_id="puech:Ar:ground_ionization",
        species="ArI",
        charge=0,
        process="ionization",
        target="Ar ground state; unresolved total ionization",
        threshold_eV=float(puech_process.threshold_eV),
        energy_grid_eV=tuple(float(v) for v in puech_process.energy_eV),
        cross_section_m2=tuple(float(v) for v in puech_process.cross_section_m2),
        source_unit="eV; m2",
        canonical_unit="eV; m2",
        conversion_factor_to_si=1.0,
        mapping_status="local LXCat Puech raw table verified by manifest SHA-256; research-only, no redistribution",
    )
    fac_info: dict[str, Any] = {}
    fac_data: dict[str, list[dict[str, Any]]] = {}
    for name, prefix in FAC_DIRS.items():
        info = _print_fac_ci_table(prefix, output_dir, name)
        fac_info[name] = info
        if info.get("available"):
            fac_data[name] = _parse_fac_ci_ground_ionization(output_dir / f"{name}_ci.txt")
    sources = {
        "nifs_aladdin_ar1": {"threshold_eV": float(aladdin_cs.threshold_eV), "cross_section": aladdin_cs},
        "nifs_ieej_ar1": {"threshold_eV": float(ieej_cs.threshold_eV), "cross_section": ieej_cs},
        "lxcat_puech_ar1": {"threshold_eV": float(puech_cs.threshold_eV), "cross_section": puech_cs},
    }
    fac_rates = {name: _fac_rate_and_branches(transitions, TEMPS) for name, transitions in fac_data.items()}
    # Raw cross-section comparison table at common incident electron energies.
    raw_rows = []
    for energy in RAW_ENERGIES_EV:
        row: dict[str, Any] = {"electron_energy_eV": energy}
        for label, item in sources.items():
            row[f"{label}_xs_m2"] = _xs_at(item["cross_section"], energy)
        for name, transitions in fac_data.items():
            row[f"{name}_xs_m2"] = _fac_xs_at(transitions, energy)
        aladdin_val = row.get("nifs_aladdin_ar1_xs_m2", 0.0)
        for key in list(row):
            if key.endswith("_xs_m2") and key != "nifs_aladdin_ar1_xs_m2" and aladdin_val > 0.0:
                row[key.replace("_xs_m2", "_ratio_to_aladdin")] = row[key] / aladdin_val
        raw_rows.append(row)
    write_csv(output_dir / "akd60_raw_cross_section_comparison_local.csv", raw_rows)
    # Unified-method Maxwell rates (shared log-log dense quadrature on each source's native grid).
    unified: dict[str, list[float]] = {}
    for label, item in sources.items():
        unified[label] = [maxwellian_rate_from_cross_section(item["cross_section"], temp) for temp in TEMPS]
    for name, transitions in fac_data.items():
        unified[name] = fac_rates[name]["total"]
    adf07 = {}
    for label, filename in (("adf07_dere07", "dere07_ar.dat"), ("adf07_ca09", "ca09_ar.dat")):
        curve = _adf07_curve(filename)
        if curve is not None:
            adf07[label] = curve
    for label, curve in adf07.items():
        unified[label] = curve["rates_m3_s"]
    # Diagnostic variants: 100 eV common truncation, native-grid linear quadrature, FAC threshold shift, IEEJ shape scaling.
    truncated: dict[str, list[float]] = {}
    for label, item in sources.items():
        clipped = _clip_cross_section(item["cross_section"], 100.0)
        truncated[label] = [maxwellian_rate_from_cross_section(clipped, temp) for temp in TEMPS]
    native_linear: dict[str, list[float]] = {}
    for label, item in sources.items():
        native_linear[label] = [_native_linear_rate(item["cross_section"], temp) for temp in TEMPS]
    fac_threshold_shift: dict[str, Any] = {}
    for name, transitions in fac_data.items():
        shifted_rates = []
        for tr in transitions:
            delta = NIST_AR1_IP_EV - float(tr["threshold_eV"])
            shifted_cs = SimpleNamespace(
                energy_grid_eV=tuple(tr["energy_grid_eV"] + delta),
                cross_section_m2=tuple(tr["cross_section_m2"]),
            )
            shifted_rates.append(maxwellian_rate_from_cross_section(shifted_cs, 2.0))
        orig_2 = fac_rates[name]["total"][TEMPS.index(2.0)]
        new_2 = float(sum(shifted_rates))
        fac_threshold_shift[name] = {
            "original_thresholds_eV": sorted({float(tr["threshold_eV"]) for tr in transitions}),
            "nist_threshold_eV": NIST_AR1_IP_EV,
            "shift_eV": [NIST_AR1_IP_EV - float(tr["threshold_eV"]) for tr in transitions],
            "original_rate_2eV_m3_s": orig_2,
            "threshold_shifted_rate_2eV_m3_s": new_2,
            "relative_change_2eV": new_2 / max(orig_2, 1e-300) - 1.0,
            "note": "diagnostic rigid shift of excess-energy cross-section grid to NIST threshold; not replacement data",
        }
    # IEEJ scaled at 30 eV to ALADDIN raw cross section: shape-only diagnostic.
    aladdin_30 = _xs_at(aladdin_cs, 30.0)
    ieej_30 = _xs_at(ieej_cs, 30.0)
    ieej_scale = aladdin_30 / max(ieej_30, 1e-300)
    scaled_ieej = replace(ieej_cs, cross_section_m2=tuple(float(v) * ieej_scale for v in ieej_cs.cross_section_m2))
    ieej_scaled_rates = [maxwellian_rate_from_cross_section(scaled_ieej, temp) for temp in TEMPS]
    # Build rate rows and ratios to ADF07 dere07.
    rate_rows = []
    for i, temp in enumerate(TEMPS):
        base = unified.get("adf07_dere07", [None] * len(TEMPS))[i]
        row = {"te_eV": temp}
        for label, series in unified.items():
            row[f"{label}_rate_m3_s"] = series[i]
            row[f"{label}_ratio_to_adf07_dere07"] = (series[i] / base) if base else None
        row["fac_ar1_small_threshold_shifted_ratio"] = (
            fac_threshold_shift.get("fac_ar1_small", {}).get("threshold_shifted_rate_2eV_m3_s") / fac_rates["fac_ar1_small"]["total"][i]
            if "fac_ar1_small" in fac_rates and i == TEMPS.index(2.0)
            else None
        )
        row["ieej_shape_scaled_ratio_to_aladdin"] = ieej_scaled_rates[i] / max(unified["nifs_aladdin_ar1"][i], 1e-300)
        for label in sources:
            row[f"{label}_native_linear_ratio_to_unified"] = native_linear[label][i] / max(unified[label][i], 1e-300)
            row[f"{label}_100eV_truncation_ratio"] = truncated.get(label, [None] * len(TEMPS))[i] / max(unified[label][i], 1e-300) if label in truncated else None
        rate_rows.append(row)
    write_csv(output_dir / "akd60_unified_rates_and_diagnostics.csv", rate_rows)
    at2 = next(row for row in rate_rows if row["te_eV"] == 2.0)
    fac_branches_2 = {
        name: {
            "total_rate_2eV_m3_s": fac_rates[name]["total"][TEMPS.index(2.0)],
            "branches": [
                {
                    "upper_index": b["upper_index"],
                    "threshold_eV": b["threshold_eV"],
                    "rate_2eV_m3_s": b["rates"][TEMPS.index(2.0)],
                    "fraction": b["rates"][TEMPS.index(2.0)] / max(fac_rates[name]["total"][TEMPS.index(2.0)], 1e-300),
                }
                for b in fac_rates[name]["per_branch"]
            ],
        }
        for name in fac_rates
    }
    # Raw cross-section ratio ranges over 16-100 eV for available sources
    ratio_ranges: dict[str, list[float]] = {}
    for label in ["nifs_ieej_ar1", "lxcat_puech_ar1", "fac_ar1_small", "fac_ar1_large"]:
        values = [row[f"{label}_ratio_to_aladdin"] for row in raw_rows if row.get(f"{label}_ratio_to_aladdin") is not None]
        if values:
            ratio_ranges[label] = [min(values), max(values)]
    summary = {
        "milestone": "AKD-60 Ar I ground ionization source arbitration from raw cross sections to unified Maxwell rates",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "temperatures_eV": list(TEMPS),
        "thresholds_eV": {
            "nist_ar1_reference": NIST_AR1_IP_EV,
            "nifs_aladdin_ar1": float(aladdin_cs.threshold_eV),
            "nifs_ieej_ar1": float(ieej_cs.threshold_eV),
            "lxcat_puech_ar1": float(puech_cs.threshold_eV),
            "adf07_dere07": adf07.get("adf07_dere07", {}).get("threshold_eV"),
            "adf07_ca09": adf07.get("adf07_ca09", {}).get("threshold_eV"),
            "fac_ar1_small": sorted({float(tr["threshold_eV"]) for tr in fac_data.get("fac_ar1_small", [])}),
            "fac_ar1_large": sorted({float(tr["threshold_eV"]) for tr in fac_data.get("fac_ar1_large", [])}),
            "note": "All cross-section curves are evaluated on incident electron kinetic energy; FAC CI excess energies are shifted by each transition threshold before integration.",
        },
        "source_units_and_normalization": {
            "nifs_aladdin_ar1": {"raw_unit": "eV; cm^2 converted to m^2 by 1e-4", "channel": "Ar+00 ground total ionization evaluated cross section"},
            "nifs_ieej_ar1": {"raw_unit": "eV; 10^-16 cm^2 converted to m^2 by 1e-20", "channel": "Ar I ionization group"},
            "lxcat_puech_ar1": {"raw_unit": "eV; m^2 (LXCat format)", "channel": "one unresolved Ar ground total ionization process; local restricted raw data, no redistribution"},
            "fac_ar1_small_large": {"raw_unit": "PrintCITable column 3 in 10^-20 cm^2 (AREA_AU20) converted to m^2 by 1e-24", "channel": "sum of ground to AR II 3p5 fine-structure transitions; small/large configuration spaces"},
            "adf07": {"raw_unit": "ADF07 rate coefficient in cm^3/s converted to m^3/s by 1e-6", "channel": "selection 1 ground ionization rate fit; not a raw cross section"},
        },
        "raw_cross_section_comparison": {
            "energies_eV": list(RAW_ENERGIES_EV),
            "ratio_to_aladdin_ranges": ratio_ranges,
            "local_csv": (output_dir / "akd60_raw_cross_section_comparison_local.csv").relative_to(ROOT).as_posix(),
            "note": "Local CSV retains raw-derived comparison values including restricted Puech data; only aggregate ratios are summarized here.",
        },
        "fac_print_provenance": fac_info,
        "unified_rate_rows": rate_rows,
        "at_2eV": at2,
        "fac_branch_fractions_at_2eV": fac_branches_2,
        "diagnostics": {
            "fac_threshold_shift_to_nist": fac_threshold_shift,
            "ieej_shape_scaling": {
                "scale_factor_at_30eV_to_match_aladdin": ieej_scale,
                "aladdin_xs_30eV_m2": aladdin_30,
                "ieej_xs_30eV_m2": ieej_30,
                "scaled_ieej_2eV_rate_m3_s": ieej_scaled_rates[TEMPS.index(2.0)],
                "scaled_ieej_to_aladdin_rate_ratio_2eV": ieej_scaled_rates[TEMPS.index(2.0)] / max(unified["nifs_aladdin_ar1"][TEMPS.index(2.0)], 1e-300),
                "note": "Normalizes raw scale at 30 eV to expose residual near-threshold shape difference; diagnostic only.",
            },
            "integration_scheme": {
                "shared_method": "log-log dense 20000-point quadrature from first positive cross section to min(Emax,1000 eV)",
                "native_linear_ratio_to_unified_at_2eV": {label: native_linear[label][TEMPS.index(2.0)] / max(unified[label][TEMPS.index(2.0)], 1e-300) for label in sources},
                "truncation_100eV_ratio_at_2eV": {label: truncated[label][TEMPS.index(2.0)] / max(unified[label][TEMPS.index(2.0)], 1e-300) for label in sources},
                "note": "Scheme/truncation diagnostics only; no source-specific integration was used for the unified comparison.",
            },
        },
        "arbitration_findings": {
            "adf07_dere07_vs_ca09_at_2eV": {
                "dere07_rate_m3_s": unified.get("adf07_dere07", [None] * len(TEMPS))[TEMPS.index(2.0)],
                "ca09_rate_m3_s": unified.get("adf07_ca09", [None] * len(TEMPS))[TEMPS.index(2.0)],
                "ratio_ca09_over_dere07": (unified["adf07_ca09"][TEMPS.index(2.0)] / max(unified["adf07_dere07"][TEMPS.index(2.0)], 1e-300)) if "adf07_ca09" in unified else None,
            },
            "aladdin_vs_ieej": "Both are ground-state total ionization cross sections with nearly identical thresholds (~15.75-15.80 eV); the ~2x rate difference comes primarily from raw cross-section magnitude/shape near threshold, not unit conversion or integration quadrature (threshold/native-linear/truncation diagnostics quantify these separately).",
            "aladdin_ieej_vs_adf07": "ADF07 is a Maxwellian rate fit, not a tabulated cross section; the 2-4x discrepancy at 2 eV is a source-model difference (raw evaluated/grouped cross section vs ADF07 fit) and cannot be removed by re-integrating ADF07 without inventing a cross section.",
            "fac_vs_experiment": "FAC thresholds are lower than NIST by roughly 1 eV and its absolute cross-section model differs; shifting FAC excess-energy grids to the NIST threshold changes the 2 eV rate as reported, so threshold offset is one explicit contribution while raw shape/scale remains theory-model dependent.",
            "source_retention": "No source is deleted because of a final rate mismatch; all sources remain explicit research candidates/scenarios with provenance, thresholds and raw units recorded.",
        },
        "status": "COMPLETED",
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
        "thresholds": summary["thresholds_eV"],
        "raw_ratio_ranges": summary["raw_cross_section_comparison"]["ratio_to_aladdin_ranges"],
        "at_2eV": {k: v for k, v in summary["at_2eV"].items() if k == "te_eV" or "rate_m3_s" in k or "ratio_to_adf07" in k},
        "fac_branches": summary["fac_branch_fractions_at_2eV"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

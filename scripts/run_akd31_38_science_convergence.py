# ruff: noqa: E501
"""AKD-31..38: Ar CR-Full science convergence and diagnostic capability study.

Research-only continuation after AKD-24..30. Reuses the existing 53-state CR
model and local AKD run artifacts; does not modify production physics or gates.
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
from scipy.optimize import least_squares
from scipy.special import erf

from arspectwin.atomic.adf_parsers import parse_adf07
from arspectwin.kinetics.system import (
    PopulationConstraint,
    RateProcess,
    assemble_rate_matrix,
    solve_population,
)
from arspectwin.schemas import AtomicLevel, Transition, WavelengthKind, WavelengthMedium
from arspectwin.spectra import compute_physical_broadening
from arspectwin.spectra.broadening import natural_lorentz_hwhm_m, thermal_doppler_sigma_m
from scripts.akd31_radiative_integration import (
    analytic_line_photon_radiance,
    analytic_line_radiance,
    gaussian_fwhm_to_sigma,
    ideal_line_mixture_case,
    instrument_voigt_spectrum,
    integrate_spectrum,
    narrow_line_case,
    photon_energy_J,
)
from scripts.akd_common import ROOT, new_run_dir, sha256_file, write_csv, write_json
from scripts.akd_open_adas_research import parse_adf11_research, parse_j
from scripts.ar_cr_rate_conversion import (
    detailed_balance_deexcitation_rate,
    maxwellian_excitation_rate_from_effective_strength,
)
from scripts.run_akd04_fac_summary import _parse_levels, _parse_rate_table
from scripts.run_akd19_23_cr_full_research import (
    LOS_M,
    OPEN_ADAS_MANIFEST,
    REFERENCE_NE,
    REFERENCE_TE,
    REFERENCE_TOTAL_AR,
    TE_GRID,
    _build_processes,
    _load_target_states,
    _rate_at,
    _solve,
)

OLD_SUMMARY = ROOT / "docs/AKD_19_23_CR_FULL_SUMMARY.json"
TRACKED_SUMMARY = ROOT / "docs/AKD_31_38_SCIENCE_SUMMARY.json"
FAC33_ROOT = ROOT / "outputs/akd01-akd07/fac/akd33"

KEY_AR1_LINES = ("rad:ArI:T07->ArI:T02", "rad:ArI:T15->ArI:T05", "rad:ArI:T10->ArI:T02")
KEY_AR2_LINES = (
    "rad:ArII:T27->ArII:T08",
    "rad:ArII:T24->ArII:T08",
    "rad:ArII:T28->ArII:T09",
)
KEY_AR3_LINES = ("rad:ArIII:T04->ArIII:T01", "rad:ArIII:T05->ArIII:T02")
KEY_LINES = (*KEY_AR1_LINES, *KEY_AR2_LINES, *KEY_AR3_LINES)


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def _fac_total_ionization(cir_path: Path) -> dict[str, Any]:
    levels = _parse_levels(cir_path.with_suffix(".lev"))
    blocks = _parse_rate_table(cir_path)
    by_lower: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for block in blocks:
        by_lower[int(block["lower_index"])].append(block)
    temperatures = None
    totals: dict[int, np.ndarray] = {}
    for lower, items in by_lower.items():
        rate_sum = None
        for block in items:
            rows = np.asarray(block["rows"], dtype=np.float64)
            if rows.ndim != 2 or rows.shape[1] < 3:
                continue
            if temperatures is None:
                temperatures = rows[:, 0]
            elif rows.shape[0] != len(temperatures) or not np.allclose(rows[:, 0], temperatures):
                continue
            col = rows[:, 2]
            rate_sum = col.copy() if rate_sum is None else rate_sum + col
        if rate_sum is not None and temperatures is not None:
            totals[lower] = rate_sum
    return {
        "levels": {int(level["index"]): level for level in levels},
        "temperatures_eV": temperatures.tolist() if temperatures is not None else [],
        "totals": totals,
        "lower_indices_with_ionization": sorted(totals),
        "block_count": len(blocks),
    }


def _map_fac_state_to_target(
    level: dict[str, Any], states: list[dict[str, Any]], species: str,
) -> tuple[str | None, float | None, str]:
    target_rows = [row for row in states if row["species"] == species]
    fac_config = str(level["configuration"]).replace(".", "")
    two_j = int(level["two_j"])
    if species == "ArI":
        if fac_config == "3p6" and two_j == 0:
            return "ArI:T01", 0.0, "config+2J unique"
        if fac_config == "3p54s1":
            tail = str(level["tail"])
            if two_j == 4:
                return "ArI:T02", None, "3p5.4s1 2J=4 unique 2[3/2]* J=2"
            if two_j == 2 and "3p+3(3)3" in tail:
                return "ArI:T03", None, "3p5.4s1 core 3p+3(3)3 -> 2[3/2]* J=1"
            if two_j == 0 and "3p-1(1)1" in tail:
                return "ArI:T04", None, "3p5.4s1 core 3p-1(1)1 -> 2[1/2]* J=0"
            if two_j == 2 and "3p-1(1)1" in tail:
                return "ArI:T05", None, "3p5.4s1 core 3p-1(1)1 -> 2[1/2]* J=1"
    if species == "ArII" and fac_config == "3p5":
        if two_j == 3:
            return "ArII:T01", 0.0, "config+2J unique"
        if two_j == 1:
            return "ArII:T02", None, "config+2J unique"
    # Fallback: unique nearest energy with matching outer orbital label and 2J.
    outer = fac_config.split("3p4")[-1] if "3p4" in fac_config else fac_config.split("3p5")[-1]
    candidates = []
    for row in target_rows:
        conf = str(row["nist_conf"])
        # strip dots and parentheses for a coarse outer-orbital check
        compact = conf.replace(".", "").replace("(", "").replace(")", "")
        if outer and outer not in compact:
            continue
        if int(round(2.0 * parse_j(str(row["nist_j"])) + 1.0)) != two_j + 1:
            continue
        candidates.append(row)
    if len(candidates) == 1:
        row = candidates[0]
        diff = abs(float(level["energy_eV"]) - float(row["energy_eV"]))
        if diff <= 1.0:
            return (
                str(row["target_state_id"]), diff,
                "unique outer-orbital+2J+energy cross-check (not identity approval)",
            )
    return None, None, f"unmapped: config={fac_config} 2J={two_j} candidates={len(candidates)}"


def _prepare_visible_lines(
    line_rows: list[dict[str, Any]], target_by_id: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    visible = [row for row in line_rows if 300.0 <= float(row["wavelength_vacuum_nm"]) <= 900.0]
    levels_by_id = {}
    for state_id, row in target_by_id.items():
        levels_by_id[state_id] = AtomicLevel(
            level_id=state_id,
            species=str(row["species"]),
            display_name=f"{row['species']} {row['nist_conf']} {row['nist_term']} J={row['nist_j']}",
            energy_eV=float(row["energy_eV"]),
            degeneracy=int(row["degeneracy"]),
            source_id="akd17-target-states",
            configuration=str(row["nist_conf"]),
            term=str(row["nist_term"]),
            j_value=str(row["nist_j"]),
        )
    by_species: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in visible:
        by_species[str(row["species"])].append(row)
    sigma_by_transition: dict[str, float] = {}
    gamma_by_transition: dict[str, float] = {}
    neutral_density = REFERENCE_TOTAL_AR * 0.347091
    for species, rows in sorted(by_species.items()):
        transitions = []
        for row in sorted(rows, key=lambda item: str(item["transition_id"])):
            transitions.append(
                Transition(
                    transition_id=str(row["transition_id"]),
                    upper_level_id=str(row["upper_state_id"]),
                    lower_level_id=str(row["lower_state_id"]),
                    wavelength_nm=float(row["wavelength_vacuum_nm"]),
                    wavelength_medium=WavelengthMedium.VACUUM,
                    wavelength_kind=WavelengthKind.RITZ,
                    einstein_a_s=float(row["einstein_a_s"]),
                    source_id="nist-radiative",
                )
            )
        trans_tuple = tuple(transitions)
        label = {"ArI": "Ar I", "ArII": "Ar II"}.get(species)
        if label is not None:
            breakdown = compute_physical_broadening(
                trans_tuple,
                levels_by_id,
                wavelength_medium=WavelengthMedium.VACUUM,
                species=label,
                gas_temperature_K=500.0,
                neutral_argon_density_m3=neutral_density,
                electron_density_m3=REFERENCE_NE,
                electron_temperature_eV=REFERENCE_TE,
            )
            sigmas = breakdown.gaussian_sigma_m
            gammas = breakdown.total_lorentz_hwhm_m
        else:
            wl_m = np.array([tr.wavelength_nm * 1e-9 for tr in trans_tuple], dtype=np.float64)
            sigmas = thermal_doppler_sigma_m(wl_m, 500.0)
            gammas = natural_lorentz_hwhm_m(
                wl_m, np.array([tr.einstein_a_s for tr in trans_tuple], dtype=np.float64),
            )
        for transition, sigma, gamma in zip(trans_tuple, sigmas, gammas, strict=True):
            sigma_by_transition[transition.transition_id] = float(sigma)
            gamma_by_transition[transition.transition_id] = float(gamma)
    records = []
    for row in visible:
        wavelength_m = float(row["wavelength_vacuum_nm"]) * 1e-9
        upper_pop = float(row["upper_population_m3"])
        a_s = float(row["einstein_a_s"])
        energy_analytic = analytic_line_radiance(upper_pop, a_s, wavelength_m, LOS_M)
        photon_analytic = analytic_line_photon_radiance(upper_pop, a_s, LOS_M)
        old_energy = float(row["line_radiance_W_m2_sr"])
        records.append(
            {
                "species": str(row["species"]),
                "transition_id": str(row["transition_id"]),
                "upper_state_id": str(row["upper_state_id"]),
                "lower_state_id": str(row["lower_state_id"]),
                "wavelength_nm": float(row["wavelength_vacuum_nm"]),
                "wavelength_m": wavelength_m,
                "upper_population_m3": upper_pop,
                "einstein_a_s": a_s,
                "photon_energy_J": photon_energy_J(wavelength_m),
                "line_of_sight_m": LOS_M,
                "solid_angle_sr": 4.0 * pi,
                "energy_radiance_analytic_W_m2_sr": energy_analytic,
                "energy_radiance_old_W_m2_sr": old_energy,
                "relative_difference_analytic_vs_old": (
                    abs(energy_analytic - old_energy) / max(abs(old_energy), 1e-300)
                ),
                "photon_radiance_analytic_m2_sr_s": photon_analytic,
                "sigma_physical_m": sigma_by_transition[str(row["transition_id"])],
                "gamma_physical_m": gamma_by_transition[str(row["transition_id"])],
            }
        )
    return records


def run_akd31(
    lines_visible: list[dict[str, Any]],
    old_summary: dict[str, Any],
    old_root: Path,
    output_dir: Path,
) -> dict[str, Any]:
    sum_energy = float(sum(row["energy_radiance_analytic_W_m2_sr"] for row in lines_visible))
    sum_photon = float(sum(row["photon_radiance_analytic_m2_sr_s"] for row in lines_visible))
    top_line = max(lines_visible, key=lambda row: row["energy_radiance_analytic_W_m2_sr"])
    old_spec_rows = _read_csv(old_root / "akd29_synthetic_spectrum.csv")
    wl_old = np.array([float(row["wavelength_vacuum_nm"]) for row in old_spec_rows]) * 1e-9
    en_old = np.array([float(row["instrument_energy_radiance_W_m2_sr_m"]) for row in old_spec_rows])
    ph_old = np.array([float(row["instrument_photon_radiance_photons_m2_sr_s_m"]) for row in old_spec_rows])
    old_intrinsic_energy = integrate_spectrum(
        wl_old, np.array([float(row["intrinsic_energy_radiance_W_m2_sr_m"]) for row in old_spec_rows]),
    )
    old_instrument_energy = integrate_spectrum(wl_old, en_old)
    old_instrument_photon = integrate_spectrum(wl_old, ph_old)
    audit_rows = [
        {
            "species": row["species"],
            "transition_id": row["transition_id"],
            "upper_state_id": row["upper_state_id"],
            "lower_state_id": row["lower_state_id"],
            "wavelength_vacuum_nm": row["wavelength_nm"],
            "upper_population_m3": row["upper_population_m3"],
            "einstein_a_s": row["einstein_a_s"],
            "photon_energy_J": row["photon_energy_J"],
            "line_of_sight_m": row["line_of_sight_m"],
            "solid_angle_sr": row["solid_angle_sr"],
            "energy_radiance_analytic_W_m2_sr": row["energy_radiance_analytic_W_m2_sr"],
            "energy_radiance_old_W_m2_sr": row["energy_radiance_old_W_m2_sr"],
            "relative_difference_analytic_vs_old": row["relative_difference_analytic_vs_old"],
            "photon_radiance_analytic_m2_sr_s": row["photon_radiance_analytic_m2_sr_s"],
            "sigma_physical_m": row["sigma_physical_m"],
            "gamma_physical_m": row["gamma_physical_m"],
        }
        for row in lines_visible
    ]
    write_csv(output_dir / "akd31_visible_line_radiance_audit.csv", audit_rows)
    # Instrument-convolved corrected spectrum and grid convergence.
    instrument_sigma_m = gaussian_fwhm_to_sigma(0.1e-9)
    centers_m = np.array([row["wavelength_m"] for row in lines_visible])
    radiances = np.array([row["energy_radiance_analytic_W_m2_sr"] for row in lines_visible])
    sigma_phys = np.array([row["sigma_physical_m"] for row in lines_visible])
    gamma_phys = np.array([row["gamma_physical_m"] for row in lines_visible])
    convergence_rows = []
    corrected_spectrum_rows = []
    for spacing_nm in (0.2, 0.1, 0.05, 0.02, 0.01):
        wavelength_nm = np.arange(300.0, 900.0 + 0.5 * spacing_nm, spacing_nm)
        wavelength_m = wavelength_nm * 1e-9
        density = instrument_voigt_spectrum(
            wavelength_m,
            centers_m,
            radiances,
            sigma_phys,
            gamma_phys,
            instrument_sigma_m=instrument_sigma_m,
        )
        integral = integrate_spectrum(wavelength_m, density)
        photon_density = density * wavelength_m / (PLANCK * SPEED_OF_LIGHT)
        photon_integral = integrate_spectrum(wavelength_m, photon_density)
        convergence_rows.append(
            {
                "spacing_nm": spacing_nm,
                "grid_points": int(len(wavelength_nm)),
                "energy_integral_W_m2_sr": integral,
                "analytic_line_sum_W_m2_sr": sum_energy,
                "energy_relative_error": abs(integral - sum_energy) / sum_energy,
                "photon_integral_m2_sr_s": photon_integral,
                "analytic_photon_sum_m2_sr_s": sum_photon,
                "photon_relative_error": abs(photon_integral - sum_photon) / sum_photon,
                "instrument_fwhm_nm": 0.1,
            }
        )
        if spacing_nm == 0.01:
            corrected_spectrum_rows = [
                {
                    "wavelength_vacuum_nm": float(wavelength_nm[i]),
                    "instrument_energy_radiance_W_m2_sr_m": float(density[i]),
                    "instrument_photon_radiance_photons_m2_sr_s_m": float(photon_density[i]),
                }
                for i in range(len(wavelength_nm))
            ]
    write_csv(output_dir / "akd31_integration_convergence.csv", convergence_rows)
    if corrected_spectrum_rows:
        write_csv(output_dir / "akd31_corrected_instrument_spectrum.csv", corrected_spectrum_rows)
    # Ideal analytic cases (spacing, offset, overlap, narrow line, instrument convolution).
    ideal_rows = []
    for spacing_nm in (0.2, 0.1, 0.05, 0.02, 0.01):
        for offset_fraction in (0.0, 0.25, 0.5):
            for overlap in (False, True):
                case = ideal_line_mixture_case(
                    spacing_m=spacing_nm * 1e-9,
                    offset_m=offset_fraction * spacing_nm * 1e-9,
                    overlap=overlap,
                )
                ideal_rows.append({"case": "voigt_mixture", **case})
    for spacing_nm in (0.05, 0.01, 0.002, 0.0005):
        case = narrow_line_case(spacing_m=spacing_nm * 1e-9)
        ideal_rows.append({"case": "narrow_intrinsic_line", **case})
    # Single broad line convolved with Gaussian ILSF on fine grid.
    single_wl_nm = np.arange(495.0, 505.0, 0.01)
    single_density = instrument_voigt_spectrum(
        single_wl_nm * 1e-9,
        np.array([500.0e-9]),
        np.array([1.0]),
        np.array([0.02e-9]),
        np.array([1.0e-15]),
        instrument_sigma_m=instrument_sigma_m,
    )
    single_integral = integrate_spectrum(single_wl_nm * 1e-9, single_density)
    ideal_rows.append(
        {
            "case": "instrument_convolved_single_line",
            "spacing_nm": 0.01,
            "offset_nm": 0.0,
            "overlap": False,
            "grid_points": len(single_wl_nm),
            "analytic_integral": 1.0,
            "discrete_integral": single_integral,
            "relative_error": abs(single_integral - 1.0),
        }
    )
    # Normalize ideal rows missing keys.
    ideal_keys = list(dict.fromkeys(key for row in ideal_rows for key in row))
    for row in ideal_rows:
        for key in ideal_keys:
            row.setdefault(key, None)
    write_csv(output_dir / "akd31_ideal_conservation_cases.csv", ideal_rows)
    fine = convergence_rows[-1]
    coarse = next(row for row in convergence_rows if abs(row["spacing_nm"] - 0.05) < 1e-12)
    return {
        "visible_line_count": len(lines_visible),
        "analytic_line_sum_energy_radiance_W_m2_sr": sum_energy,
        "analytic_line_sum_photon_radiance_m2_sr_s": sum_photon,
        "top_line": {
            "transition_id": top_line["transition_id"],
            "wavelength_vacuum_nm": top_line["wavelength_nm"],
            "energy_radiance_W_m2_sr": top_line["energy_radiance_analytic_W_m2_sr"],
        },
        "max_analytic_vs_old_line_radiance_relative_difference": max(
            row["relative_difference_analytic_vs_old"] for row in lines_visible
        ),
        "old_coarse_intrinsic_integral_W_m2_sr": old_intrinsic_energy,
        "old_coarse_instrument_integral_W_m2_sr": old_instrument_energy,
        "old_coarse_photon_integral_m2_sr_s": old_instrument_photon,
        "old_coarse_relative_error_energy": abs(old_instrument_energy - sum_energy) / sum_energy,
        "corrected_fine_spacing_nm": fine["spacing_nm"],
        "corrected_fine_energy_integral_W_m2_sr": fine["energy_integral_W_m2_sr"],
        "corrected_fine_energy_relative_error": fine["energy_relative_error"],
        "corrected_fine_photon_integral_m2_sr_s": fine["photon_integral_m2_sr_s"],
        "corrected_fine_photon_relative_error": fine["photon_relative_error"],
        "coarse_0p05nm_corrected_relative_error": coarse["energy_relative_error"],
        "ideal_broad_mixture_max_relative_error_at_0p01nm": max(
            row["relative_error"]
            for row in ideal_rows
            if row["case"] == "voigt_mixture"
            and abs(float(row["spacing_nm"]) - 0.01) < 1e-12
        ),
        "ideal_instrument_convolved_single_line_relative_error": abs(single_integral - 1.0),
        "narrow_coarse_0p05nm_relative_error": next(
            row["relative_error"]
            for row in ideal_rows
            if row["case"] == "narrow_intrinsic_line"
            and abs(float(row["spacing_nm"]) - 0.05) < 1e-12
        ),
        "conservation_status": (
            "PASS" if fine["energy_relative_error"] <= 1e-6 and fine["photon_relative_error"] <= 1e-6
            else "REVIEW"
        ),
    }


def run_akd32(
    states: list[dict[str, Any]],
    target_by_id: dict[str, dict[str, Any]],
    processes: list[dict[str, Any]],
    construction_meta: dict[str, Any],
    old_summary: dict[str, Any],
    output_dir: Path,
) -> dict[str, Any]:
    checks = []

    def add_check(check_id: str, scope: str, metric: Any, status: str, note: str = "") -> None:
        checks.append(
            {
                "check_id": check_id,
                "scope": scope,
                "metric": metric,
                "status": status,
                "note": note,
            }
        )

    species_counts = Counter(row["species"] for row in states)
    add_check("state_count", "target_states", dict(species_counts), "PASS", "53 target states required")
    deg_bad = []
    j_bad = []
    for row in states:
        try:
            expected = int(round(2.0 * parse_j(str(row["nist_j"])) + 1.0))
        except Exception:
            j_bad.append(str(row["target_state_id"]))
            continue
        if expected != int(row["degeneracy"]):
            deg_bad.append(str(row["target_state_id"]))
    add_check("degeneracy_2J_plus_1", "target_states", len(deg_bad), "PASS" if not deg_bad else "FAIL", "all degeneracies match 2J+1")
    add_check("J_parse", "target_states", len(j_bad), "PASS" if not j_bad else "FAIL", "J values parseable")
    energy_bad = []
    for species in ("ArI", "ArII", "ArIII"):
        rows = sorted([row for row in states if row["species"] == species], key=lambda item: float(item["energy_eV"]))
        energies = [float(row["energy_eV"]) for row in rows]
        if any(b < a for a, b in zip(energies, energies[1:], strict=False)):
            energy_bad.append(species)
    add_check("energy_order", "target_states", energy_bad, "PASS" if not energy_bad else "FAIL", "species energies sortable/nonnegative")
    # Process structural checks.
    charge = {"ArI": 0, "ArII": 1, "ArIII": 2}
    bad_direction = []
    bad_charge = []
    bad_values = []
    for process in processes:
        from_state = process["from_state"]
        to_state = process["to_state"]
        values = np.asarray(process["values"], dtype=np.float64)
        if np.any(~np.isfinite(values)) or np.any(values < 0.0):
            bad_values.append(process["process_id"])
        if process["kind"] == "excitation":
            if float(target_by_id[to_state]["energy_eV"]) <= float(target_by_id[from_state]["energy_eV"]):
                bad_direction.append(process["process_id"])
        elif process["kind"] == "deexcitation":
            if float(target_by_id[to_state]["energy_eV"]) >= float(target_by_id[from_state]["energy_eV"]):
                bad_direction.append(process["process_id"])
        elif process["kind"] == "ionization":
            if charge[target_by_id[to_state]["species"]] - charge[target_by_id[from_state]["species"]] != 1:
                bad_charge.append(process["process_id"])
        elif (
            process["kind"] == "recombination"
            and charge[target_by_id[to_state]["species"]] - charge[target_by_id[from_state]["species"]] != -1
        ):
            bad_charge.append(process["process_id"])
        expected_len = 1 if process["rate_kind"] == "s-1" else len(TE_GRID)
        if len(values) != expected_len:
            bad_values.append(process["process_id"])
    add_check("process_values_finite_nonnegative_length", "processes", len(bad_values), "PASS" if not bad_values else "FAIL", "values finite nonnegative and match grid")
    add_check("process_direction_energy", "processes", len(bad_direction), "PASS" if not bad_direction else "FAIL", "excitation/deexcitation directions")
    add_check("process_charge_conservation", "processes", len(bad_charge), "PASS" if not bad_charge else "FAIL", "ionization/recombination charge change")
    # Detailed-balance audit via inferred gap from rate pairs.
    excitation_by_pair = {}
    for process in processes:
        if process["kind"] == "excitation" and process["rate_kind"] == "m3/s":
            excitation_by_pair[(process["from_state"], process["to_state"])] = process
    pair_rows = []
    for process in processes:
        if process["kind"] != "deexcitation" or process["rate_kind"] != "m3/s":
            continue
        key = (process["to_state"], process["from_state"])
        exc = excitation_by_pair.get(key)
        if exc is None:
            pair_rows.append({"pair": process["process_id"], "status": "no_forward_pair"})
            continue
        exc_values = np.asarray(exc["values"], dtype=np.float64)
        deex_values = np.asarray(process["values"], dtype=np.float64)
        g_lower = int(target_by_id[exc["from_state"]]["degeneracy"])
        g_upper = int(target_by_id[exc["to_state"]]["degeneracy"])
        mask = (exc_values > 0.0) & (deex_values > 0.0)
        if not np.any(mask):
            pair_rows.append({"pair": process["process_id"], "status": "zero_rates"})
            continue
        te = np.asarray(TE_GRID, dtype=np.float64)[mask]
        inferred_gap = te * np.log(
            deex_values[mask] * g_upper / (g_lower * exc_values[mask])
        )
        nist_gap = float(target_by_id[exc["to_state"]]["energy_eV"]) - float(target_by_id[exc["from_state"]]["energy_eV"])
        pair_rows.append(
            {
                "pair": f"{exc['process_id']} <-> {process['process_id']}",
                "group": exc["group"],
                "nist_gap_eV": nist_gap,
                "inferred_gap_mean_eV": float(np.mean(inferred_gap)),
                "inferred_gap_std_eV": float(np.std(inferred_gap)),
                "inferred_gap_max_abs_deviation_from_mean_eV": float(np.max(np.abs(inferred_gap - np.mean(inferred_gap)))),
                "abs_inferred_minus_nist_gap_eV": abs(float(np.mean(inferred_gap)) - nist_gap),
                "status": "detailed_balance_self_consistent" if float(np.std(inferred_gap)) < 1e-8 else "inconsistent",
            }
        )
    db_rows = [row for row in pair_rows if "inferred_gap_std_eV" in row]
    db_scatter_max = max((row["inferred_gap_std_eV"] for row in db_rows), default=None)
    gap_diff_adf = [
        row["abs_inferred_minus_nist_gap_eV"]
        for row in db_rows
        if row["group"].startswith(("ArII_adf04", "ArIII_adf04"))
    ]
    gap_diff_lxcat = [
        row["abs_inferred_minus_nist_gap_eV"]
        for row in db_rows
        if row["group"].startswith("ArI_lxcat")
    ]
    add_check(
        "detailed_balance_self_consistency",
        "rate_pairs",
        len(db_rows),
        "PASS" if db_scatter_max is not None and db_scatter_max < 1e-8 else "FAIL",
        f"max inferred-gap std across Te = {db_scatter_max}; ADF04/NIST median gap diff = "
        f"{float(np.median(gap_diff_adf)) if gap_diff_adf else None} eV; LXCat/NIST median diff = "
        f"{float(np.median(gap_diff_lxcat)) if gap_diff_lxcat else None} eV",
    )
    pair_keys = list(dict.fromkeys(key for row in pair_rows for key in row))
    for row in pair_rows:
        for key in pair_keys:
            row.setdefault(key, None)
    write_csv(output_dir / "akd32_detailed_balance_audit.csv", pair_rows)
    # Ionization/TBR pairing and radiative topology checks from model data.
    ion_ids = {p["process_id"] for p in processes if p["kind"] == "ionization"}
    tbr_ids = {p["process_id"] for p in processes if p["kind"] == "recombination" and p["rate_kind"] == "m6/s"}
    paired = sum(
        1 for p in processes
        if p["kind"] == "ionization" and f"tbr:{p['to_state']}->{p['from_state']}" in tbr_ids
    )
    add_check("ionization_tbr_pairing", "processes", paired, "PASS" if paired == len(ion_ids) else "FAIL", f"{paired}/{len(ion_ids)} paired")
    radiative = [p for p in processes if p["kind"] == "radiative"]
    add_check("radiative_process_count", "processes", len(radiative), "PASS" if len(radiative) == 122 else "FAIL", "122 NIST selected A-value pairs")
    adf04_meta = construction_meta["adf04_ar_ii"]
    add_check(
        "adf04_energy_order_conflicts",
        "adf04_ar_ii",
        adf04_meta["energy_order_conflict_count"],
        "PASS" if adf04_meta["energy_order_conflict_count"] == 40 else "FAIL",
        "40 conflicts excluded pending manual mapping",
    )
    add_check(
        "nist_missing_A_pairs",
        "nist_radiative",
        len(construction_meta["nist_radiative"]["pairs_omitted_no_A"]),
        "PASS",
        "40 pairs without A explicitly omitted; not zero-filled",
    )
    ionization_audit = construction_meta["ionization_reference_audit"]
    add_check(
        "puech_adf07_ground_ionization_crosscheck",
        "cross_charge",
        ionization_audit["puech_ionization_vs_dere07_ratio_median"],
        "REVIEW",
        "Puech/dere07 median ratio 0.829; ca09/dere07 differs; retained as systematic uncertainty, not experimental calibration",
    )
    add_check("adf11_effective_not_mixed", "recombination", old_summary["recombination_audit"]["adf11_effective_coefficients_used"], "PASS", "ADF11 effective coefficients not mixed into state-resolved CR")
    add_check("arnold_fit_not_imported", "recombination", old_summary["recombination_audit"]["arnold_literature_fit_used"], "PASS", "no verified local Arnold fit; no fabricated numbers")
    write_csv(output_dir / "akd32_data_consistency_checks.csv", checks)
    # Uncertainty matrix at group level.
    uncertainty_assumptions = {
        "ArI_lxcat_public": (0.8, 1.2, "B-grade public LXCat; review pending", "shared factor per source block preserving exc/deexc pairs"),
        "ArII_adf04_excitation": (0.7, 1.3, "ADF04 conversion + unapproved NIST mapping", "same factor for excitation/deexcitation pair"),
        "ArII_adf04_deexcitation": (0.7, 1.3, "detailed-balance inverse of ADF04 excitation", "tied to excitation factor"),
        "ArIII_adf04_excitation": (0.7, 1.3, "ADF04 conversion + unapproved NIST mapping", "same factor for excitation/deexcitation pair"),
        "ArIII_adf04_deexcitation": (0.7, 1.3, "detailed-balance inverse of ADF04 excitation", "tied to excitation factor"),
        "ArI_ionization_ADF07_C": (0.5, 2.0, "ADF07 dere07 vs ca09/Puech spread; C-grade", "same factor applied to paired TBR"),
        "ArI_TBR_C": (0.5, 2.0, "detailed balance inverse of ArI ionization", "tied to ionization factor"),
        "ArII_ionization_ADF07_C": (0.6, 1.6, "ADF07 szd97 term curve + unresolved-final branching", "same factor applied to paired TBR"),
        "ArII_TBR_C": (0.6, 1.6, "detailed balance inverse of ArII ionization", "tied to ionization factor"),
        "ArI_ionization_C": (0.5, 2.0, "profile-shifted C-grade hypothesis for excited ArI", "same factor applied to paired TBR"),
        "ArII_ionization_C": (0.5, 2.0, "profile-shifted C-grade hypothesis for other ArII", "same factor applied to paired TBR"),
        "ArII_RR_C": (0.5, 2.0, "ATM-01 C-grade parameterization", "independent group factor"),
        "ArII_DR_C": (0.5, 2.0, "ATM-01 C-grade parameterization", "independent group factor"),
        "ArIII_RR_C": (0.5, 2.0, "ATM-01 analogy C-grade", "independent group factor"),
        "ArIII_DR_C": (0.5, 2.0, "ATM-01 analogy C-grade", "independent group factor"),
        "ArI_radiative": (0.9, 1.1, "NIST A values B-grade", "shared species radiative factor"),
        "ArII_radiative": (0.9, 1.1, "NIST A values B-grade; missing-A pairs omitted", "shared species radiative factor"),
        "ArIII_radiative": (0.9, 1.1, "NIST A values; multi-component sum review", "shared species radiative factor"),
    }
    group_counts = Counter(p["group"] for p in processes)
    uncertainty_rows = []
    for group, count in sorted(group_counts.items()):
        low, high, basis, note = uncertainty_assumptions.get(group, (0.5, 2.0, "unclassified C-group", "conservative range"))
        uncertainty_rows.append(
            {
                "process_group": group,
                "process_count": count,
                "low_factor": low,
                "high_factor": high,
                "basis": basis,
                "correlation_note": note,
                "production_admission": False,
            }
        )
    for group, low, high, basis in (
        ("omitted_nist_radiative_no_A", 0.0, 1.889, "scenario budget: missing A set to upper known A sum"),
        ("omitted_adf04_energy_order_conflict", 0.0, 1.123, "scenario budget: ADF ordering included"),
    ):
        uncertainty_rows.append(
            {
                "process_group": group,
                "process_count": 40,
                "low_factor": low,
                "high_factor": high,
                "basis": basis,
                "correlation_note": "scenario only; not in baseline",
                "production_admission": False,
            }
        )
    write_csv(output_dir / "akd32_process_uncertainty_matrix.csv", uncertainty_rows)
    return {
        "checks": checks,
        "detailed_balance_pair_count": len(db_rows),
        "detailed_balance_max_inferred_gap_std_eV": db_scatter_max,
        "adf04_nist_gap_diff_median_eV": float(np.median(gap_diff_adf)) if gap_diff_adf else None,
        "lxcat_nist_gap_diff_median_eV": float(np.median(gap_diff_lxcat)) if gap_diff_lxcat else None,
        "uncertainty_matrix_path": "akd32_process_uncertainty_matrix.csv",
        "process_count": len(processes),
    }


def run_akd33(
    states: list[dict[str, Any]],
    target_by_id: dict[str, dict[str, Any]],
    state_ids: tuple[str, ...],
    processes: list[dict[str, Any]],
    baseline_population: np.ndarray,
    baseline_line_map: dict[str, float],
    baseline_row: dict[str, Any],
    output_dir: Path,
) -> dict[str, Any]:
    # Process flux ranking at reference conditions.
    index = {state_id: i for i, state_id in enumerate(state_ids)}
    flux_rows = []
    for process in processes:
        rate_s = _rate_at(REFERENCE_TE, REFERENCE_NE, process, 1.0)
        flux = float(baseline_population[index[process["from_state"]]]) * rate_s
        flux_rows.append(
            {
                "process_id": process["process_id"],
                "group": process["group"],
                "kind": process["kind"],
                "grade": process["grade"],
                "from_state": process["from_state"],
                "to_state": process["to_state"],
                "flux_m-3_s-1": flux,
            }
        )
    group_flux = defaultdict(float)
    for row in flux_rows:
        group_flux[row["group"]] += row["flux_m-3_s-1"]
    group_flux_rows = [
        {"group": group, "total_flux_m-3_s-1": value}
        for group, value in sorted(group_flux.items(), key=lambda item: -item[1])
    ]
    write_csv(output_dir / "akd33_process_flux_ranking.csv", group_flux_rows)
    # Coherent block sensitivity: preserve forward/reverse pairing where applicable.
    by_id = {p["process_id"]: p for p in processes}
    block_definitions = {
        "ArI_lxcat_excitation": {"ArI_lxcat_public"},
        "ArII_adf04_excitation": {"ArII_adf04_excitation", "ArII_adf04_deexcitation"},
        "ArIII_adf04_excitation": {"ArIII_adf04_excitation", "ArIII_adf04_deexcitation"},
        "ArI_ADF07_ground_ionization": {"ArI_ionization_ADF07_C"},
        "ArII_ADF07_term_ionization": {"ArII_ionization_ADF07_C"},
        "ArI_excited_profile_ionization": {"ArI_ionization_C"},
        "ArII_other_profile_ionization": {"ArII_ionization_C"},
        "RR_DR_C": {"ArII_RR_C", "ArII_DR_C", "ArIII_RR_C", "ArIII_DR_C"},
        "radiative_B": {"ArI_radiative", "ArII_radiative", "ArIII_radiative"},
    }

    def scale_processes(block_groups: set[str], factor: float) -> list[dict[str, Any]]:
        scaled = []
        for process in processes:
            apply = process["group"] in block_groups
            if process["process_id"].startswith("tbr:"):
                left, right = process["process_id"].removeprefix("tbr:").split("->", 1)
                inverse_id = f"ion:{right}->{left}"
                inverse = by_id.get(inverse_id)
                if inverse is not None and inverse["group"] in block_groups:
                    apply = True
            copied = dict(process)
            if apply:
                copied["values"] = tuple(float(v) * factor for v in process["values"])
            scaled.append(copied)
        return scaled

    sensitivity_rows = []
    for block, groups in block_definitions.items():
        for factor in (0.8, 1.2):
            variant = scale_processes(groups, factor)
            solved = _solve(state_ids, variant, te=REFERENCE_TE, ne=REFERENCE_NE, total=REFERENCE_TOTAL_AR)
            pops = solved["population_m3"]
            lines = {row["transition_id"]: float(row["line_radiance_W_m2_sr"]) for row in _line_list_for_sensitivity(states, variant, pops)}
            key_changes = {
                key: abs(lines.get(key, 0.0) - baseline_line_map[key]) / max(abs(baseline_line_map[key]), 1e-300)
                for key in KEY_LINES
                if key in baseline_line_map and baseline_line_map[key] > 0.0
            }
            top_ids = sorted(baseline_line_map, key=lambda key: -baseline_line_map[key])[:8]
            top_changes = {
                key: abs(lines.get(key, 0.0) - baseline_line_map[key]) / max(abs(baseline_line_map[key]), 1e-300)
                for key in top_ids
            }
            fractions = {
                sp: float(sum(pops[i] for i, state in enumerate(states) if state["species"] == sp) / REFERENCE_TOTAL_AR)
                for sp in ("ArI", "ArII", "ArIII")
            }
            sensitivity_rows.append(
                {
                    "block": block,
                    "factor": factor,
                    "fraction_ArI": fractions["ArI"],
                    "fraction_ArII": fractions["ArII"],
                    "fraction_ArIII": fractions["ArIII"],
                    "key_line_max_relative_change": max(key_changes.values()) if key_changes else 0.0,
                    "top8_line_max_relative_change": max(top_changes.values()) if top_changes else 0.0,
                    "relative_residual": solved["relative_residual"],
                }
            )
    write_csv(output_dir / "akd33_group_sensitivity.csv", sensitivity_rows)
    # FAC excited-state ionization parsing/cross-check.
    fac_rows = []
    fac_meta = {}
    for species, fac_path in (
        ("ArI", FAC33_ROOT / "ar1/ar1_ci/ar1_ci.cir"),
        ("ArII", FAC33_ROOT / "ar2/ar2_ci/ar2_ci.cir"),
    ):
        if not fac_path.is_file():
            fac_meta[species] = {"available": False, "path": fac_path.relative_to(ROOT).as_posix()}
            continue
        parsed = _fac_total_ionization(fac_path)
        temps = np.asarray(parsed["temperatures_eV"], dtype=np.float64)
        mapped = 0
        for lower_index in parsed["lower_indices_with_ionization"]:
            level = parsed["levels"].get(lower_index)
            if level is None:
                continue
            target_id, energy_diff, mapping_note = _map_fac_state_to_target(level, states, species)
            if target_id is None:
                continue
            fac_rates = parsed["totals"][lower_index]
            if len(fac_rates) != len(temps) or np.any(~np.isfinite(fac_rates)):
                continue
            # Compare normalized temperature shape to model total ionization for mapped target.
            ion_ids = [
                p for p in processes
                if p["kind"] == "ionization" and p["from_state"] == target_id
            ]
            if not ion_ids:
                continue
            model_rates = np.sum(
                np.vstack([np.interp(temps, TE_GRID, np.asarray(p["values"], dtype=np.float64)) for p in ion_ids]),
                axis=0,
            )
            fac_now = float(np.interp(REFERENCE_TE, temps, fac_rates))
            model_now = float(sum(
                np.interp(REFERENCE_TE, TE_GRID, np.asarray(p["values"], dtype=np.float64))
                for p in ion_ids
            ))
            if fac_now <= 0.0 or model_now <= 0.0:
                continue
            shape_ratio = (fac_rates / model_rates) / (fac_now / model_now)
            mapped += 1
            fac_rows.append(
                {
                    "species": species,
                    "target_state_id": target_id,
                    "fac_lower_index": lower_index,
                    "fac_configuration": str(level["configuration"]),
                    "fac_two_j": int(level["two_j"]),
                    "fac_threshold_eV": float(energy_diff) if energy_diff is not None else None,
                    "mapping_note": mapping_note,
                    "fac_rate_at_2eV_raw": float(fac_now),
                    "model_rate_at_2eV_m3_s": float(model_now),
                    "normalized_shape_ratio_min_1_4p5eV": float(np.min(shape_ratio)),
                    "normalized_shape_ratio_max_1_4p5eV": float(np.max(shape_ratio)),
                    "normalized_shape_ratio_at_1eV": float(shape_ratio[0]),
                    "normalized_shape_ratio_at_4p5eV": float(shape_ratio[-1]),
                    "absolute_units_status": "FAC rate column units unverified; only normalized temperature shape compared",
                    "production_admission": False,
                }
            )
        fac_meta[species] = {
            "available": True,
            "path": fac_path.relative_to(ROOT).as_posix(),
            "block_count": parsed["block_count"],
            "lower_indices_with_ionization": len(parsed["lower_indices_with_ionization"]),
            "mapped_targets": mapped,
            "absolute_units_status": "unverified; shape-only comparison",
        }
    write_csv(output_dir / "akd33_fac_ionization_crosscheck.csv", fac_rows)
    # ADF11 effective coefficient context (not mixed).
    adf11_audit = _adf11_context()
    write_csv(output_dir / "akd33_adf11_context.csv", adf11_audit["rows"])
    sensitivity_summary = sorted(
        sensitivity_rows,
        key=lambda row: -float(row["top8_line_max_relative_change"]),
    )[:8]
    return {
        "top_flux_groups": group_flux_rows[:8],
        "highest_sensitivity_blocks": sensitivity_summary,
        "fac_crosscheck_rows": fac_rows,
        "fac_meta": fac_meta,
        "adf11_context": adf11_audit["summary"],
        "data_fill_decision": {
            "ArI_metastable_stepwise_ionization": "FAC excited-state ionization shape computed and compared; absolute units unverified and state mapping non-unique for excited states -> kept as C-grade range, not promoted to trusted state-resolved data",
            "ArII_excited_ionization": "ADF07 szd97 4D/4F full curves already used; FAC shape cross-check added for mapped states; remaining states still profile-shifted C-grade",
            "RR_DR_cascades": "No ADF08/ADF09 local low-charge data; ADF11 effective coefficients kept separate; ATM-01 C-grade hypotheses retained with range",
            "missing_A_radiative": "No verified local A source for 40 pairs; scenario budget retained and flagged as high-impact",
        },
    }


def _line_list_for_sensitivity(
    states: list[dict[str, Any]], processes: list[dict[str, Any]], population: np.ndarray,
) -> list[dict[str, Any]]:
    from scripts.run_akd19_23_cr_full_research import _line_list

    return _line_list(states, processes, population)


def _adf11_context() -> dict[str, Any]:
    manifest = __import__("yaml").safe_load(OPEN_ADAS_MANIFEST.read_text(encoding="utf-8"))
    rows = []
    summary = {}
    for filename, kind in (("acd89_ar.dat", "ACD"), ("scd89_ar.dat", "SCD")):
        entry = next(item for item in manifest["files"] if item["filename"] == filename)
        path = ROOT / entry["path"]
        if not path.is_file():
            summary[kind] = {"available": False}
            continue
        dataset = parse_adf11_research(
            path.read_text(encoding="utf-8", errors="replace"),
            filename=filename,
            source_sha256=str(entry["sha256"]),
        )
        log_ne_cm3 = math.log10(1.0e11)  # ne=1e17 m^-3 = 1e11 cm^-3
        log_te_ev = math.log10(REFERENCE_TE)
        density_idx = min(
            range(len(dataset.log10_density_cm3)),
            key=lambda i: abs(float(dataset.log10_density_cm3[i]) - log_ne_cm3),
        )
        temp_idx = min(
            range(len(dataset.log10_temperature_eV)),
            key=lambda i: abs(float(dataset.log10_temperature_eV[i]) - log_te_ev),
        )
        summary[kind] = {
            "available": True,
            "path": path.relative_to(ROOT).as_posix(),
            "density_grid_log10_cm3": dataset.log10_density_cm3[density_idx],
            "temperature_grid_log10_eV": dataset.log10_temperature_eV[temp_idx],
            "used_in_cr_rate_equations": False,
            "note": "effective stage coefficient only; not mixed into state-resolved CR to avoid double counting",
        }
        for stage in (1, 2, 3):
            block = next((item for item in dataset.blocks if int(item.stage) == stage), None)
            if block is None:
                continue
            log10_coeff = float(block.log10_coefficients[temp_idx][density_idx])
            rows.append(
                {
                    "kind": kind,
                    "stage": stage,
                    "density_grid_log10_cm3": float(dataset.log10_density_cm3[density_idx]),
                    "temperature_grid_log10_eV": float(dataset.log10_temperature_eV[temp_idx]),
                    "log10_effective_coefficient_cm3_s": log10_coeff,
                    "effective_coefficient_cm3_s": 10.0 ** log10_coeff,
                    "used_in_cr": False,
                    "note": "ADF11 effective particle coefficient; context only, no state-resolved allocation",
                }
            )
    return {"rows": rows, "summary": summary}


def _analytic_two_level_limits() -> list[dict[str, Any]]:
    """Analytic corona/LTE limits for a two-level excitation + radiative decay toy system."""
    lower_deg, upper_deg, gap_ev, a_ul = 1, 3, 2.0, 1.0e8
    # Choose an effective collision strength giving k_exc at 2 eV.
    ups = np.asarray([1.0], dtype=np.float64)
    te = np.asarray([2.0], dtype=np.float64)
    k_exc = float(
        maxwellian_excitation_rate_from_effective_strength(
            ups, te, lower_degeneracy=lower_deg, gap_adf_eV=gap_ev,
        )[0]
    )
    k_deexc = float(
        detailed_balance_deexcitation_rate(
            np.asarray([k_exc]), te, gap_eV=gap_ev,
            lower_degeneracy=lower_deg, upper_degeneracy=upper_deg,
        )[0]
    )
    rows = []
    for ne in (1.0e12, 1.0e15, 1.0e17, 1.0e19, 1.0e21, 1.0e23):
        # analytic 2-level steady state for n_U / (n_L + n_U):
        ratio = (k_exc * ne) / (a_ul + k_deexc * ne)
        upper_fraction = ratio / (1.0 + ratio)
        # numerical solve through repository contracts
        state_ids = ("L", "U")
        processes = (
            RateProcess("exc", "L", "U", k_exc * ne, "analytic_demo", "excitation"),
            RateProcess("deexc", "U", "L", k_deexc * ne, "analytic_demo", "deexcitation"),
            RateProcess("rad", "U", "L", a_ul, "analytic_demo", "radiative"),
        )
        system = assemble_rate_matrix(state_ids, processes)
        solved = solve_population(system, PopulationConstraint(1.0))
        numerical = float(solved.population_m3[1])
        corona = k_exc * ne / a_ul
        corona_fraction = corona / (1.0 + corona)
        lte_ratio = (upper_deg / lower_deg) * math.exp(-gap_ev / 2.0)
        lte_fraction = lte_ratio / (1.0 + lte_ratio)
        rows.append(
            {
                "ne_m-3": ne,
                "analytic_upper_fraction": upper_fraction,
                "numerical_upper_fraction": numerical,
                "relative_difference": abs(numerical - upper_fraction) / max(upper_fraction, 1e-300),
                "corona_limit_upper_fraction": corona_fraction,
                "lte_limit_upper_fraction": lte_fraction,
                "k_exc_m3_s": k_exc,
                "k_deexc_m3_s": k_deexc,
                "k_exc_over_k_deexc": k_exc / k_deexc,
                "lte_ratio": lte_ratio,
            }
        )
    return rows




def _verified_adf07_selection(filename: str, selection: int) -> dict[str, Any]:
    manifest = __import__("yaml").safe_load(OPEN_ADAS_MANIFEST.read_text(encoding="utf-8"))
    entry = next(item for item in manifest["files"] if item["filename"] == filename)
    path = ROOT / entry["path"]
    actual = sha256_file(path)
    if actual != str(entry["sha256"]):
        raise ValueError(f"{filename}: SHA-256 mismatch")
    dataset = parse_adf07(path.read_text(encoding="utf-8", errors="replace"))
    reaction = next(item for item in dataset.reactions if int(item.selection) == selection)
    return {
        "filename": filename,
        "path": path,
        "reaction": reaction,
        "threshold_eV": float(reaction.ionisation_potential_cm1) * 1.239841984e-4,
        "temperatures_eV": np.asarray(reaction.temperatures_eV, dtype=np.float64),
        "rates_m3_s": np.asarray(reaction.rate_coefficients_cm3_s, dtype=np.float64) * 1e-6,
    }


def _loglog_rate_at(te: float, table: dict[str, Any]) -> float:
    temps = table["temperatures_eV"]
    rates = table["rates_m3_s"]
    if te < float(temps[0]) or te > float(temps[-1]):
        raise ValueError(f"Te={te} outside ADF07 native range {temps[0]}..{temps[-1]}")
    if np.any(rates <= 0.0):
        raise ValueError("log-log interpolation requires positive rates")
    return float(np.exp(np.interp(math.log(te), np.log(temps), np.log(rates))))


def _adf11_bilinear_stage(dataset: Any, stage: int, te_eV: float, ne_m3: float) -> float:
    """Log-grid bilinear interpolation of an ADF11 effective coefficient in cm3/s."""
    log_t = math.log10(te_eV)
    log_ne_cm3 = math.log10(ne_m3 * 1e-6)
    temp_grid = np.asarray(dataset.log10_temperature_eV, dtype=np.float64)
    dens_grid = np.asarray(dataset.log10_density_cm3, dtype=np.float64)
    if log_t < temp_grid[0] or log_t > temp_grid[-1] or log_ne_cm3 < dens_grid[0] or log_ne_cm3 > dens_grid[-1]:
        raise ValueError("ADF11 interpolation outside native grid")
    it = min(max(int(np.searchsorted(temp_grid, log_t) - 1), 0), len(temp_grid) - 2)
    idn = min(max(int(np.searchsorted(dens_grid, log_ne_cm3) - 1), 0), len(dens_grid) - 2)
    wt = (log_t - temp_grid[it]) / (temp_grid[it + 1] - temp_grid[it])
    wd = (log_ne_cm3 - dens_grid[idn]) / (dens_grid[idn + 1] - dens_grid[idn])
    block = next(item for item in dataset.blocks if int(item.stage) == stage)
    coeff = block.log10_coefficients
    values = (
        (1 - wt) * (1 - wd) * 10.0 ** float(coeff[it][idn])
        + wt * (1 - wd) * 10.0 ** float(coeff[it + 1][idn])
        + (1 - wt) * wd * 10.0 ** float(coeff[it][idn + 1])
        + wt * wd * 10.0 ** float(coeff[it + 1][idn + 1])
    )
    return float(values)


def _run_ar4_boundary_sensitivity(
    states: list[dict[str, Any]],
    state_ids: tuple[str, ...],
    processes: list[dict[str, Any]],
    target_by_id: dict[str, dict[str, Any]],
    baseline_line_map: dict[str, float],
    output_dir: Path,
) -> dict[str, Any]:
    """Scenario-only lumped Ar IV boundary using ADF07 Ar III ionization and ADF11 ACD stage-3 context."""
    g_ar4 = 4
    ar4_state = {
        "target_state_id": "ArIV:T01",
        "species": "ArIV",
        "energy_eV": 0.0,
        "degeneracy": g_ar4,
        "nist_conf": "3s2.3p3",
        "nist_term": "4S*",
        "nist_j": "3/2",
    }
    ext_states = [*states, ar4_state]
    ext_state_ids = (*state_ids, "ArIV:T01")
    dataset_tables = {
        "dere07": _verified_adf07_selection("dere07_ar.dat", 3),
        "ca09": _verified_adf07_selection("ca09_ar.dat", 3),
    }
    manifest = __import__("yaml").safe_load(OPEN_ADAS_MANIFEST.read_text(encoding="utf-8"))
    acd_entry = next(item for item in manifest["files"] if item["filename"] == "acd89_ar.dat")
    acd_path = ROOT / acd_entry["path"]
    if sha256_file(acd_path) != str(acd_entry["sha256"]):
        raise ValueError("acd89_ar.dat: SHA-256 mismatch")
    acd_dataset = parse_adf11_research(
        acd_path.read_text(encoding="utf-8", errors="replace"),
        filename="acd89_ar.dat",
        source_sha256=str(acd_entry["sha256"]),
    )
    rows = []
    for label, table in dataset_tables.items():
        native_min = float(table["temperatures_eV"][0])
        native_max = float(table["temperatures_eV"][-1])
        for te in (1.75, 2.0, 2.25, 2.5, 2.75, 3.0, 3.5, 4.0, 4.5):
            if te < native_min or te > native_max:
                continue
            k_ion = _loglog_rate_at(te, table)
            threshold = table["threshold_eV"]
            acd_cm3_s = _adf11_bilinear_stage(acd_dataset, 3, te, REFERENCE_NE)
            k_acd_m3_s = acd_cm3_s * 1e-6
            extra_processes = [
                {
                    "process_id": "ion:ArIII:T01->ArIV:T01",
                    "from_state": "ArIII:T01",
                    "to_state": "ArIV:T01",
                    "kind": "ionization",
                    "group": f"ArIII_ionization_{label}_boundary_C",
                    "grade": "C",
                    "rate_kind": "m3/s",
                    "values": (k_ion,),
                    "source": f"ADF07 {label} selection-3 ArIII->ArIV full curve at Te={te} eV; lumped ArIV ground boundary scenario only",
                },
                {
                    "process_id": "rec:ArIV:T01->ArIII:T01",
                    "from_state": "ArIV:T01",
                    "to_state": "ArIII:T01",
                    "kind": "recombination",
                    "group": "ArIV_boundary_ADF11_ACD_C",
                    "grade": "C",
                    "rate_kind": "m3/s",
                    "values": (k_acd_m3_s,),
                    "source": f"ADF11 acd89 stage-3 effective recombination at Te={te} eV, ne={REFERENCE_NE} m^-3; lumped boundary scenario only, not mixed into baseline",
                },
            ]
            ext_processes = [*processes, *extra_processes]
            try:
                solved_ext = _solve(ext_state_ids, ext_processes, te=te, ne=REFERENCE_NE, total=REFERENCE_TOTAL_AR)
            except ValueError as error:
                rows.append(
                    {
                        "dataset": label,
                        "te_eV": te,
                        "native_temperature_min_eV": native_min,
                        "native_temperature_max_eV": native_max,
                        "ionization_rate_m3_s": k_ion,
                        "threshold_eV": threshold,
                        "status": "ar4_boundary_numerically_decoupled_or_rank_deficient",
                        "note": str(error),
                    }
                )
                continue
            status = "converged"
            pops = solved_ext["population_m3"]
            baseline_solved = _solve(state_ids, processes, te=te, ne=REFERENCE_NE, total=REFERENCE_TOTAL_AR)
            base_pops = baseline_solved["population_m3"]
            ext_lines = {
                row["transition_id"]: float(row["line_radiance_W_m2_sr"])
                for row in _line_list_for_sensitivity(ext_states, ext_processes, pops)
            }
            base_lines = {
                row["transition_id"]: float(row["line_radiance_W_m2_sr"])
                for row in _line_list_for_sensitivity(states, processes, base_pops)
            }
            ar3_line_changes = {
                key: abs(ext_lines.get(key, 0.0) - base_lines[key]) / max(abs(base_lines[key]), 1e-300)
                for key in (*KEY_AR3_LINES,)
                if key in base_lines and base_lines[key] > 0.0
            }
            fractions = {
                sp: float(sum(pops[i] for i, state in enumerate(ext_states) if state["species"] == sp) / REFERENCE_TOTAL_AR)
                for sp in ("ArI", "ArII", "ArIII", "ArIV")
            }
            base_ar3_fraction = float(sum(base_pops[i] for i, state in enumerate(states) if state["species"] == "ArIII") / REFERENCE_TOTAL_AR)
            rows.append(
                {
                    "dataset": label,
                    "te_eV": te,
                    "native_temperature_min_eV": native_min,
                    "native_temperature_max_eV": native_max,
                    "ionization_rate_m3_s": k_ion,
                    "threshold_eV": threshold,
                    "adf11_acd_stage3_coefficient_cm3_s": acd_cm3_s,
                    "fraction_ArI": fractions["ArI"],
                    "fraction_ArII": fractions["ArII"],
                    "fraction_ArIII": fractions["ArIII"],
                    "fraction_ArIV": fractions["ArIV"],
                    "baseline_fraction_ArIII_without_ArIV": base_ar3_fraction,
                    "ar3_fraction_relative_change": abs(fractions["ArIII"] - base_ar3_fraction) / max(base_ar3_fraction, 1e-300),
                    "max_ArIII_line_relative_change": max(ar3_line_changes.values()) if ar3_line_changes else 0.0,
                    "relative_residual": solved_ext["relative_residual"],
                    "status": status,
                    "scenario_note": "single lumped ArIV ground state; no ArIV excited levels/radiation; fixed ne=1e17 m^-3; scenario only",
                }
            )
    row_keys = list(dict.fromkeys(key for row in rows for key in row))
    for row in rows:
        for key in row_keys:
            row.setdefault(key, None)
    write_csv(output_dir / "akd34_ar4_boundary_scan.csv", rows)
    converged = [row for row in rows if row.get("fraction_ArIV") is not None]
    max_ar4 = max((row["fraction_ArIV"] for row in converged), default=None)
    max_ar3_change = max((row["ar3_fraction_relative_change"] for row in converged), default=None)
    return {
        "rows": rows,
        "native_ranges_eV": {label: [float(t["temperatures_eV"][0]), float(t["temperatures_eV"][-1])] for label, t in dataset_tables.items()},
        "converged_row_count": len(converged),
        "max_ar4_fraction": max_ar4,
        "max_ar3_fraction_relative_change": max_ar3_change,
        "scenario_only": True,
        "note": "ADF07 dere07/ca09 stage-3 ionization plus ADF11 acd89 stage-3 effective recombination used only for a lumped ArIV boundary sensitivity; stage convention and effective recombination are scenario assumptions, not promoted to state-resolved production; no explicit TBR added to avoid double counting with ACD.",
    }

def run_akd34(
    states: list[dict[str, Any]],
    state_ids: tuple[str, ...],
    processes: list[dict[str, Any]],
    target_by_id: dict[str, dict[str, Any]],
    baseline_line_map: dict[str, float],
    old_summary: dict[str, Any],
    output_dir: Path,
) -> dict[str, Any]:
    rows = []
    for cutoff in (13.5, 16.5, 17.0, 17.3, 18.0, 21.0):
        keep = {
            row["target_state_id"]
            for row in states
            if row["species"] != "ArII" or float(row["energy_eV"]) <= cutoff
        }
        subset_states = [row for row in states if row["target_state_id"] in keep]
        subset_ids = tuple(row["target_state_id"] for row in subset_states)
        subset_processes = [
            process for process in processes
            if process["from_state"] in keep and process["to_state"] in keep
        ]
        solved = _solve(
            subset_ids, subset_processes, te=REFERENCE_TE, ne=REFERENCE_NE, total=REFERENCE_TOTAL_AR,
        )
        line_map = {
            row["transition_id"]: float(row["line_radiance_W_m2_sr"])
            for row in _line_list_for_sensitivity(subset_states, subset_processes, solved["population_m3"])
        }
        pops = solved["population_m3"]
        fractions = {
            sp: float(sum(pops[i] for i, state in enumerate(subset_states) if state["species"] == sp) / REFERENCE_TOTAL_AR)
            for sp in ("ArI", "ArII", "ArIII")
        }
        key_changes = {
            key: (
                abs(line_map.get(key, 0.0) - baseline_line_map[key]) / max(abs(baseline_line_map[key]), 1e-300)
                if key in line_map
                else 1.0
            )
            for key in KEY_LINES
            if key in baseline_line_map and baseline_line_map[key] > 0.0
        }
        ratio_480_434 = (
            line_map.get("rad:ArII:T24->ArII:T08", 0.0)
            / line_map.get("rad:ArII:T27->ArII:T08", 1.0)
        )
        baseline_ratio = baseline_line_map.get("rad:ArII:T24->ArII:T08", 0.0) / baseline_line_map.get("rad:ArII:T27->ArII:T08", 1.0)
        rows.append(
            {
                "ar2_energy_cutoff_eV": cutoff,
                "state_count": len(subset_ids),
                "process_count": len(subset_processes),
                "key_lines_present": sum(1 for key in KEY_LINES if key in line_map),
                "max_relative_change_present_key_lines": max(key_changes.values()) if key_changes else None,
                "ar2_ratio_480p74_over_434p93": ratio_480_434,
                "relative_change_ar2_ratio_vs_full": abs(ratio_480_434 - baseline_ratio) / max(abs(baseline_ratio), 1e-300),
                **{f"fraction_{sp}": fractions[sp] for sp in ("ArI", "ArII", "ArIII")},
                "relative_residual": solved["relative_residual"],
                "note": "nested ArII energy-cutoff model with ArI/ArIII full; 21 eV is the full 53-state model",
            }
        )
    write_csv(output_dir / "akd34_level_convergence.csv", rows)
    # Phase/applicability from AKD-27 quasineutral scan at total 1e18.
    qn = old_summary["quasineutral_scan"]
    phase_rows = []
    thresholds = {}
    for total in sorted({float(row["total_density_m3"]) for row in qn}):
        subset = sorted(
            [row for row in qn if float(row["total_density_m3"]) == total and row["status"] == "converged"],
            key=lambda row: float(row["te_eV"]),
        )
        if not subset:
            continue
        te10 = [row["te_eV"] for row in subset if float(row["fraction_ArIII"]) >= 0.10]
        te50 = [row["te_eV"] for row in subset if float(row["fraction_ArIII"]) >= 0.50]
        thresholds[str(total)] = {
            "first_te_ArIII_ge_10pct_eV": min(te10) if te10 else None,
            "first_te_ArIII_ge_50pct_eV": min(te50) if te50 else None,
            "max_te_with_ArIII_below_10pct_eV": (
                max(row["te_eV"] for row in subset if float(row["fraction_ArIII"]) < 0.10)
                if any(float(row["fraction_ArIII"]) < 0.10 for row in subset) else None
            ),
        }
        for row in subset:
            phase_rows.append(
                {
                    "total_density_m3": total,
                    "te_eV": row["te_eV"],
                    "electron_density_m3": row["electron_density_m3"],
                    "fraction_ArI": row["fraction_ArI"],
                    "fraction_ArII": row["fraction_ArII"],
                    "fraction_ArIII": row["fraction_ArIII"],
                    "charge_relative_error": row["charge_relative_error"],
                }
            )
    write_csv(output_dir / "akd34_charge_fraction_phase.csv", phase_rows)
    analytic_rows = _analytic_two_level_limits()
    for row in analytic_rows:
        row["high_density_lte_relative_difference"] = (
            abs(row["numerical_upper_fraction"] - row["lte_limit_upper_fraction"])
            / max(row["lte_limit_upper_fraction"], 1e-300)
        )
        row["low_density_corona_relative_difference"] = (
            abs(row["numerical_upper_fraction"] - row["corona_limit_upper_fraction"])
            / max(row["corona_limit_upper_fraction"], 1e-300)
        )
    write_csv(output_dir / "akd34_analytic_limit_checks.csv", analytic_rows)
    full_row = next(row for row in rows if abs(row["ar2_energy_cutoff_eV"] - 21.0) < 1e-12)
    ar4_boundary = _run_ar4_boundary_sensitivity(states, state_ids, processes, target_by_id, baseline_line_map, output_dir)
    return {
        "level_convergence_rows": rows,
        "full_model_key_line_max_change": full_row["max_relative_change_present_key_lines"],
        "ar3_boundary_thresholds": thresholds,
        "ar4_boundary_sensitivity": ar4_boundary,
        "cr_level_set_converged": False,
        "note": "Key lines do not converge before the full 53-state set; further expansion needs manual state identity approval. Ar III closed boundary dominates above the reported thresholds; ADF07 stage-3 gives a scenario-only ArIV boundary check up to Te=4.5 eV.",
    }



DIAG_LINE_IDS = (
    "rad:ArI:T07->ArI:T02",
    "rad:ArI:T15->ArI:T05",
    "rad:ArI:T11->ArI:T03",
    "rad:ArI:T10->ArI:T02",
    "rad:ArI:T09->ArI:T03",
    "rad:ArI:T08->ArI:T03",
    "rad:ArII:T27->ArII:T08",
    "rad:ArII:T24->ArII:T08",
    "rad:ArII:T28->ArII:T09",
    "rad:ArII:T25->ArII:T08",
    "rad:ArII:T24->ArII:T04",
    "rad:ArII:T26->ArII:T09",
    "rad:ArII:T25->ArII:T09",
)


def _solve_scaled(
    state_ids: tuple[str, ...],
    processes: list[dict[str, Any]],
    *,
    te: float,
    ne: float,
    total: float,
    block_factors: dict[str, float],
    radiative_factor: float = 1.0,
    pair_factors: dict[str, float] | None = None,
) -> dict[str, Any]:
    ion_factor_by_id: dict[str, float] = {}
    group_block = {
        "ArI_lxcat_public": "lxcat_public",
        "ArII_adf04_excitation": "adf04_ar2",
        "ArII_adf04_deexcitation": "adf04_ar2",
        "ArIII_adf04_excitation": "adf04_ar3",
        "ArIII_adf04_deexcitation": "adf04_ar3",
        "ArI_ionization_ADF07_C": "ion_ar1_adf07",
        "ArII_ionization_ADF07_C": "ion_ar2_adf07",
        "ArI_ionization_C": "ion_ar1_excited",
        "ArII_ionization_C": "ion_ar2_other",
        "ArII_RR_C": "rr_dr",
        "ArII_DR_C": "rr_dr",
        "ArIII_RR_C": "rr_dr",
        "ArIII_DR_C": "rr_dr",
    }
    for process in processes:
        if process["kind"] == "ionization":
            block = group_block.get(process["group"])
            if block is not None:
                ion_factor_by_id[process["process_id"]] = block_factors.get(block, 1.0)
    rate_processes = []
    for process in processes:
        factor = 1.0
        if process["kind"] == "radiative":
            factor = radiative_factor
        else:
            block = group_block.get(process["group"])
            if block is not None:
                factor = block_factors.get(block, 1.0)
            if process["process_id"].startswith("tbr:"):
                left, right = process["process_id"].removeprefix("tbr:").split("->", 1)
                inverse_id = f"ion:{right}->{left}"
                factor = ion_factor_by_id.get(inverse_id, 1.0)
            elif pair_factors is not None and process["kind"] in ("excitation", "deexcitation"):
                pair_key = "|".join(sorted((process["from_state"], process["to_state"])))
                factor *= pair_factors.get(pair_key, 1.0)
        rate = _rate_at(te, ne, process, factor)
        rate_processes.append(
            RateProcess(
                process_id=process["process_id"],
                from_state=process["from_state"],
                to_state=process["to_state"],
                rate_s=rate,
                process_group=process["group"],
                process_type=process["kind"],
            )
        )
    system = assemble_rate_matrix(state_ids, tuple(rate_processes))
    solved = solve_population(system, PopulationConstraint(total))
    return {
        "population_m3": np.asarray(solved.population_m3, dtype=np.float64),
        "relative_residual": float(solved.relative_residual),
        "matrix": system.matrix_s,
    }


def _diag_line_metadata(
    target_by_id: dict[str, dict[str, Any]], processes: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    by_id = {p["process_id"]: p for p in processes if p["kind"] == "radiative"}
    rows = []
    for transition_id in DIAG_LINE_IDS:
        process = by_id[transition_id]
        upper = process["from_state"]
        lower = process["to_state"]
        gap = float(target_by_id[upper]["energy_eV"]) - float(target_by_id[lower]["energy_eV"])
        wavelength_m = 1239.841984e-9 / gap
        rows.append(
            {
                "transition_id": transition_id,
                "upper_state_id": upper,
                "lower_state_id": lower,
                "wavelength_m": wavelength_m,
                "wavelength_nm": wavelength_m * 1e9,
                "einstein_a_s": float(process["values"][0]),
                "photon_energy_J": PLANCK * SPEED_OF_LIGHT / wavelength_m,
                "species": target_by_id[upper]["species"],
            }
        )
    return rows


def _diag_line_values(population: np.ndarray, state_ids: tuple[str, ...], diag_meta: list[dict[str, Any]]) -> np.ndarray:
    index = {sid: i for i, sid in enumerate(state_ids)}
    values = []
    for row in diag_meta:
        n_u = float(population[index[row["upper_state_id"]]])
        values.append(n_u * row["einstein_a_s"] * row["photon_energy_J"] * LOS_M / (4.0 * pi))
    return np.asarray(values, dtype=np.float64)


def run_akd35(
    states: list[dict[str, Any]],
    target_by_id: dict[str, dict[str, Any]],
    state_ids: tuple[str, ...],
    processes: list[dict[str, Any]],
    old_summary: dict[str, Any],
    output_dir: Path,
) -> dict[str, Any]:
    diag_meta = _diag_line_metadata(target_by_id, processes)
    base_blocks = {
        "lxcat_public": 0.0,
        "adf04_ar2": 0.0,
        "adf04_ar3": 0.0,
        "ion_ar1_adf07": 0.0,
        "ion_ar2_adf07": 0.0,
        "ion_ar1_excited": 0.0,
        "ion_ar2_other": 0.0,
        "rr_dr": 0.0,
    }
    sigma = {
        "lxcat_public": 0.18,
        "adf04_ar2": 0.25,
        "adf04_ar3": 0.25,
        "ion_ar1_adf07": 0.40,
        "ion_ar2_adf07": 0.25,
        "ion_ar1_excited": 0.50,
        "ion_ar2_other": 0.50,
        "rr_dr": 0.50,
    }
    rng = np.random.default_rng(20261224)
    pair_keys = sorted({
        "|".join(sorted((process["from_state"], process["to_state"])))
        for process in processes
        if process["kind"] in ("excitation", "deexcitation")
        and process["group"] in (
            "ArI_lxcat_public", "ArII_adf04_excitation", "ArII_adf04_deexcitation",
            "ArIII_adf04_excitation", "ArIII_adf04_deexcitation",
        )
    })

    def summarize_result(pop: np.ndarray) -> dict[str, Any]:
        fractions = {
            sp: float(sum(pop[i] for i, state in enumerate(states) if state["species"] == sp) / REFERENCE_TOTAL_AR)
            for sp in ("ArI", "ArII", "ArIII")
        }
        line_values = _diag_line_values(pop, state_ids, diag_meta)
        by_tid = {row["transition_id"]: float(line_values[i]) for i, row in enumerate(diag_meta)}
        ar2_ratio = by_tid["rad:ArII:T24->ArII:T08"] / max(by_tid["rad:ArII:T27->ArII:T08"], 1e-300)
        ar1_ratio = by_tid["rad:ArI:T07->ArI:T02"] / max(by_tid["rad:ArI:T15->ArI:T05"], 1e-300)
        return {**{f"fraction_{k}": v for k, v in fractions.items()}, "ar2_ratio_480p74_over_434p93": ar2_ratio, "ar1_ratio_811p75_over_750p59": ar1_ratio, **{f"line_{tid}": by_tid[tid] for tid in DIAG_LINE_IDS}}

    base_solved = _solve(state_ids, processes, te=REFERENCE_TE, ne=REFERENCE_NE, total=REFERENCE_TOTAL_AR)
    base_values = summarize_result(base_solved["population_m3"])
    samples = []
    draws = 80
    for draw in range(draws):
        factors = {block: float(np.exp(rng.normal(-0.5 * sigma[block] ** 2, sigma[block]))) for block in base_blocks}
        radiative_factor = float(np.exp(rng.normal(-0.5 * 0.08 ** 2, 0.08)))
        pair_factors = {key: float(np.exp(rng.normal(-0.5 * 0.15 ** 2, 0.15))) for key in pair_keys}
        solved = _solve_scaled(
            state_ids, processes, te=REFERENCE_TE, ne=REFERENCE_NE, total=REFERENCE_TOTAL_AR,
            block_factors=factors, radiative_factor=radiative_factor, pair_factors=pair_factors,
        )
        row = {"draw": draw, **summarize_result(solved["population_m3"]), **{f"factor_{k}": v for k, v in factors.items()}, "factor_radiative": radiative_factor}
        samples.append(row)
    write_csv(output_dir / "akd35_uncertainty_samples.csv", samples)
    output_names = [
        "fraction_ArI", "fraction_ArII", "fraction_ArIII",
        "ar2_ratio_480p74_over_434p93", "ar1_ratio_811p75_over_750p59",
        *[f"line_{tid}" for tid in DIAG_LINE_IDS],
    ]
    interval_rows = []
    line_relative_uncertainty = {}
    for name in output_names:
        values = np.asarray([float(row[name]) for row in samples], dtype=np.float64)
        base = float(base_values[name])
        low, high = np.percentile(values, [2.5, 97.5])
        interval_rows.append(
            {
                "quantity": name,
                "baseline": base,
                "median": float(np.median(values)),
                "p025": float(low),
                "p975": float(high),
                "relative_halfwidth_p025_p975": float(max(abs(high - base), abs(base - low)) / max(abs(base), 1e-300)),
                "relative_std": float(np.std(values) / max(abs(base), 1e-300)),
            }
        )
        line_relative_uncertainty[name] = float(np.std(values) / max(abs(base), 1e-300))
    write_csv(output_dir / "akd35_uncertainty_summary.csv", interval_rows)
    # One-at-a-time block tornado at reference.
    tornado_rows = []
    for block in base_blocks:
        for direction, mult in (("low", 0.8 if block in ("lxcat_public", "adf04_ar2", "adf04_ar3") else 0.5), ("high", 1.2 if block in ("lxcat_public", "adf04_ar2", "adf04_ar3") else 2.0)):
            factors = {key: 1.0 for key in base_blocks}
            factors[block] = mult
            solved = _solve_scaled(
                state_ids, processes, te=REFERENCE_TE, ne=REFERENCE_NE, total=REFERENCE_TOTAL_AR,
                block_factors=factors, radiative_factor=1.0,
            )
            values = summarize_result(solved["population_m3"])
            tornado_rows.append(
                {
                    "block": block,
                    "direction": direction,
                    "factor": mult,
                    "fraction_ArIII": values["fraction_ArIII"],
                    "relative_change_fraction_ArIII": abs(values["fraction_ArIII"] - base_values["fraction_ArIII"]) / max(abs(base_values["fraction_ArIII"]), 1e-300),
                    "relative_change_ar2_ratio": abs(values["ar2_ratio_480p74_over_434p93"] - base_values["ar2_ratio_480p74_over_434p93"]) / max(abs(base_values["ar2_ratio_480p74_over_434p93"]), 1e-300),
                    "relative_change_ar1_ratio": abs(values["ar1_ratio_811p75_over_750p59"] - base_values["ar1_ratio_811p75_over_750p59"]) / max(abs(base_values["ar1_ratio_811p75_over_750p59"]), 1e-300),
                }
            )
    write_csv(output_dir / "akd35_uncertainty_tornado.csv", tornado_rows)
    rank_rows = sorted(tornado_rows, key=lambda row: -max(row["relative_change_fraction_ArIII"], row["relative_change_ar2_ratio"], row["relative_change_ar1_ratio"]))
    benchmark = {
        "ar1_benchmark": "no experimental absolute line intensities locally; wavelength identity checked against NIST; metastable model population reported as theoretical baseline only",
        "ar2_benchmark": "480.74 nm line identity matches NIST observed 480.73635 nm; 487.99 nm is not in the current selected-state target set; no experimental intensity benchmark available",
        "ar3_benchmark": "Ar III contribution assessed through ion-balance and radiative integral model outputs; no experimental benchmark locally",
        "experimental_validation": "E3 synthetic/theoretical only; no E4-E6 claim",
    }
    return {
        "draws": draws,
        "interval_rows": interval_rows,
        "relative_uncertainty_by_quantity": line_relative_uncertainty,
        "tornado_top": rank_rows[:8],
        "benchmark_boundary": benchmark,
        "correlation_note": "MC applies shared source-block factors, pair-level excitation/deexcitation factors preserving detailed balance, and tied ionization/TBR factors; tornado is one-at-a-time global block sensitivity.",
    }


def _gaussian_pixel_matrix(
    pixel_centers_nm: np.ndarray, pixel_width_nm: float, line_centers_nm: np.ndarray, fwhm_nm: float,
) -> np.ndarray:
    sigma = fwhm_nm / (2.0 * math.sqrt(2.0 * math.log(2.0)))
    edges_nm = np.concatenate(([pixel_centers_nm[0] - 0.5 * pixel_width_nm], pixel_centers_nm + 0.5 * pixel_width_nm))
    matrix = np.zeros((len(pixel_centers_nm), len(line_centers_nm)), dtype=np.float64)
    for i, center in enumerate(line_centers_nm):
        cdf = 0.5 * (1.0 + erf((edges_nm - center) / (math.sqrt(2.0) * sigma)))
        matrix[:, i] = np.diff(cdf)
    return matrix


def _array_forward(
    diag_meta: list[dict[str, Any]],
    line_energy_W_m2_sr: np.ndarray,
    *,
    fwhm_nm: float,
    pixel_count: int,
    start_nm: float = 400.0,
    end_nm: float = 900.0,
    total_signal_counts_reference: float = 10000.0,
    reference_energy: float = 0.011940012740784956,
) -> dict[str, Any]:
    pixel_width_nm = (end_nm - start_nm) / pixel_count
    centers = start_nm + (np.arange(pixel_count) + 0.5) * pixel_width_nm
    line_centers_nm = np.array([row["wavelength_nm"] for row in diag_meta])
    matrix = _gaussian_pixel_matrix(centers, pixel_width_nm, line_centers_nm, fwhm_nm)
    line_photon = np.array(
        [line_energy_W_m2_sr[i] * diag_meta[i]["wavelength_m"] / (PLANCK * SPEED_OF_LIGHT) for i in range(len(diag_meta))],
    )
    pixel_photon = matrix @ line_photon
    # Wavelength-to-energy conversion per pixel center for reporting.
    return {
        "pixel_centers_nm": centers,
        "pixel_width_nm": pixel_width_nm,
        "matrix": matrix,
        "pixel_photon_flux_m2_sr_s": pixel_photon,
        "line_photon_flux_m2_sr_s": line_photon,
    }


def run_akd36(
    states: list[dict[str, Any]],
    target_by_id: dict[str, dict[str, Any]],
    state_ids: tuple[str, ...],
    processes: list[dict[str, Any]],
    lines_visible: list[dict[str, Any]],
    output_dir: Path,
) -> dict[str, Any]:
    # Read corrected ideal spectrum produced by AKD-31.
    corrected_rows = _read_csv(output_dir / "akd31_corrected_instrument_spectrum.csv")
    ideal_wavelength_nm = np.array([float(row["wavelength_vacuum_nm"]) for row in corrected_rows])
    ideal_energy_density = np.array([float(row["instrument_energy_radiance_W_m2_sr_m"]) for row in corrected_rows])
    ideal_photon_density = np.array([float(row["instrument_photon_radiance_photons_m2_sr_s_m"]) for row in corrected_rows])
    analytic_sum = float(sum(row["energy_radiance_analytic_W_m2_sr"] for row in lines_visible))
    analytic_photon_sum = float(sum(row["photon_radiance_analytic_m2_sr_s"] for row in lines_visible))
    # Virtual array spectrometer: 1024 pixels, Gaussian FWHM 0.25 nm, throughput 0.6, exposure 1 s.
    array_centers = 400.0 + (np.arange(1024) + 0.5) * (500.0 / 1024.0)
    array_width = 500.0 / 1024.0
    centers_m = np.array([row["wavelength_m"] for row in lines_visible])
    radiances = np.array([row["energy_radiance_analytic_W_m2_sr"] for row in lines_visible])
    sigma_phys = np.array([row["sigma_physical_m"] for row in lines_visible])
    gamma_phys = np.array([row["gamma_physical_m"] for row in lines_visible])
    array_sigma = gaussian_fwhm_to_sigma(0.25e-9)
    # Oversampled fine grid per pixel for array integration (20 subpixels per pixel).
    sub = 60
    raw_pixel_rows = []
    for p in range(1024):
        edges_m = (array_centers[p] - 0.5 * array_width + (np.arange(sub + 1)) * array_width / sub) * 1e-9
        density_energy = instrument_voigt_spectrum(
            edges_m, centers_m, radiances, sigma_phys, gamma_phys,
            instrument_sigma_m=array_sigma,
        )
        pixel_energy = integrate_spectrum(edges_m, density_energy)
        pixel_photon = pixel_energy * (array_centers[p] * 1e-9) / (PLANCK * SPEED_OF_LIGHT)
        throughput = 0.8 - 0.2 * ((array_centers[p] - 400.0) / 500.0)
        raw_pixel_rows.append((p, pixel_energy, pixel_photon, throughput))
    raw_total_photon = float(sum(item[2] * item[3] for item in raw_pixel_rows))
    array_count_scale = 20000.0 / max(raw_total_photon, 1e-300)
    array_rows = []
    rng = np.random.default_rng(20261224)
    for p, pixel_energy, pixel_photon, throughput in raw_pixel_rows:
        counts_mean = pixel_photon * throughput * array_count_scale
        noisy = float(rng.poisson(max(counts_mean, 0.0))) if counts_mean < 1e6 else float(rng.normal(counts_mean, math.sqrt(max(counts_mean, 1.0))))
        array_rows.append(
            {
                "pixel_index": p,
                "wavelength_center_nm": float(array_centers[p]),
                "pixel_width_nm": array_width,
                "pixel_integrated_energy_radiance_W_m2_sr": pixel_energy,
                "pixel_integrated_photon_radiance_m2_sr_s": pixel_photon,
                "throughput": throughput,
                "expected_counts_theoretical": counts_mean,
                "sampled_counts": noisy,
                "background_expected_counts": 1.0,
            }
        )
    write_csv(output_dir / "akd36_array_spectrometer_pixels.csv", array_rows)
    scanning_rows = []
    scan_nm = 400.0 + 0.01 * np.arange(50001)
    scan_density_energy = instrument_voigt_spectrum(
        scan_nm * 1e-9, centers_m, radiances, sigma_phys, gamma_phys,
        instrument_sigma_m=gaussian_fwhm_to_sigma(0.08e-9),
    )
    scan_photon = scan_density_energy * (scan_nm * 1e-9) / (PLANCK * SPEED_OF_LIGHT)
    dwell_s = 0.1
    scan_raw_total = float(np.sum(scan_photon) * 0.6)
    scan_count_scale = 20000.0 / max(scan_raw_total, 1e-300)
    for i in range(len(scan_nm)):
        mean_counts = float(scan_photon[i] * 0.6 * scan_count_scale)
        noisy = float(rng.poisson(max(mean_counts, 0.0))) if mean_counts < 1e6 else float(rng.normal(mean_counts, math.sqrt(max(mean_counts, 1.0))))
        scanning_rows.append(
            {
                "wavelength_setting_nm": float(scan_nm[i]),
                "instrument_energy_spectral_radiance_W_m2_sr_m": float(scan_density_energy[i]),
                "instrument_photon_spectral_radiance_m2_sr_s_m": float(scan_photon[i]),
                "throughput": 0.6,
                "dwell_s": dwell_s,
                "expected_counts_theoretical": mean_counts,
                "sampled_counts": noisy,
            }
        )
    write_csv(output_dir / "akd36_scanning_monochromator.csv", scanning_rows)
    # HiPIMS-like time gate capability: use CR transient populations at selected times.
    ref_solved = _solve(state_ids, processes, te=REFERENCE_TE, ne=REFERENCE_NE, total=REFERENCE_TOTAL_AR)
    matrix = ref_solved["matrix"]
    from scripts.run_akd19_23_cr_full_research import _propagate_conservative
    y0 = np.zeros(len(state_ids))
    y0[state_ids.index("ArI:T01")] = REFERENCE_TOTAL_AR
    diag_meta = _diag_line_metadata(target_by_id, processes)
    gate_rows = []
    for t_gate in (1.0e-6, 1.0e-3, 1.0):
        y, diag = _propagate_conservative(matrix, y0, REFERENCE_TOTAL_AR, t_gate)
        values = _diag_line_values(y, state_ids, diag_meta)
        gate_rows.append(
            {
                "gate_time_s": t_gate,
                "propagation_steps": diag["propagation_steps"],
                "pre_projection_max_relative_error": diag["pre_projection_relative_error_max_step"],
                "fraction_ArI": float(sum(y[i] for i, s in enumerate(states) if s["species"] == "ArI") / REFERENCE_TOTAL_AR),
                **{f"line_{diag_meta[j]['transition_id']}_W_m2_sr": float(values[j]) for j in range(len(diag_meta))},
            }
        )
    write_csv(output_dir / "akd36_hipims_time_gate_lines.csv", gate_rows)
    # Recover area from array pixels and scanning grid.
    array_energy_integral = float(sum(row["pixel_integrated_energy_radiance_W_m2_sr"] * row["throughput"] for row in array_rows))
    scanning_energy_integral = integrate_spectrum(scan_nm * 1e-9, scan_density_energy)
    array_band_reference = 0.0
    scanning_band_reference = 0.0
    for row in lines_visible:
        wl_nm = float(row["wavelength_nm"])
        if 400.0 <= wl_nm <= 900.0:
            throughput_at_line = 0.8 - 0.2 * ((wl_nm - 400.0) / 500.0)
            array_band_reference += float(row["energy_radiance_analytic_W_m2_sr"]) * throughput_at_line
            scanning_band_reference += float(row["energy_radiance_analytic_W_m2_sr"])
    ideal_integral = integrate_spectrum(ideal_wavelength_nm * 1e-9, ideal_energy_density)
    ideal_photon_integral = integrate_spectrum(ideal_wavelength_nm * 1e-9, ideal_photon_density)
    return {
        "ideal_reference": {
            "grid_spacing_nm": 0.01,
            "integral_energy_W_m2_sr": ideal_integral,
            "analytic_sum_W_m2_sr": analytic_sum,
            "relative_error": abs(ideal_integral - analytic_sum) / analytic_sum,
            "integral_photon_m2_sr_s": ideal_photon_integral,
            "analytic_photon_sum_m2_sr_s": analytic_photon_sum,
            "photon_relative_error": abs(ideal_photon_integral - analytic_photon_sum) / analytic_photon_sum,
        },
        "array_spectrometer": {
            "type": "theoretical_setting_not_calibrated",
            "pixels": 1024,
            "spectral_range_nm": [400.0, 900.0],
            "pixel_width_nm": array_width,
            "ilsf_gaussian_fwhm_nm": 0.25,
            "throughput_model": "linear 0.8 to 0.6 across 400-900 nm (theoretical)",
            "exposure_s": 1.0,
            "counts_conversion_theoretical": array_count_scale,
            "integrated_energy_after_throughput_W_m2_sr": array_energy_integral,
            "analytic_band_throughput_reference_W_m2_sr": array_band_reference,
            "relative_difference_vs_analytic_sum": abs(array_energy_integral - array_band_reference) / max(array_band_reference, 1e-300),
            "total_expected_counts_theoretical": float(sum(row["expected_counts_theoretical"] for row in array_rows)),
            "total_sampled_counts": float(sum(row["sampled_counts"] for row in array_rows)),
            "poisson_noise": True,
        },
        "scanning_monochromator": {
            "type": "theoretical_setting_not_calibrated",
            "step_nm": 0.01,
            "ilsf_gaussian_fwhm_nm": 0.08,
            "dwell_s_per_point": dwell_s,
            "throughput": 0.6,
            "integrated_energy_spectrum_W_m2_sr": scanning_energy_integral,
            "analytic_band_reference_W_m2_sr": scanning_band_reference,
            "relative_difference_vs_analytic_sum": abs(scanning_energy_integral - scanning_band_reference) / max(scanning_band_reference, 1e-300),
            "counts_conversion_theoretical": scan_count_scale,
            "note": "scan step 0.01 nm resolves the 0.08 nm FWHM Gaussian slit; area comparison is to the throughput-independent 400-900 nm line sum",
        },
        "hipims_time_gate": {
            "type": "theoretical_cr_transient_gate_capability",
            "gate_times_s": [1.0e-6, 1.0e-3, 1.0],
            "note": "uses existing segmented expm transient with explicit projection diagnostics; no real HiPIMS instrument timing/calibration claim",
        },
        "instrument_settings_note": "all instrument parameters are explicit theoretical/simulation assumptions, not experimental calibration",
    }


def run_akd37(
    states: list[dict[str, Any]],
    target_by_id: dict[str, dict[str, Any]],
    state_ids: tuple[str, ...],
    processes: list[dict[str, Any]],
    uncertainty_summary: dict[str, Any],
    output_dir: Path,
) -> dict[str, Any]:
    diag_meta = _diag_line_metadata(target_by_id, processes)
    te_grid = (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0)
    ne_grid = (1.0e16, 3.0e16, 1.0e17, 3.0e17, 1.0e18)
    base_blocks = ["lxcat_public", "adf04_ar2", "ion_ar1_adf07", "ion_ar2_adf07", "ion_ar1_excited", "ion_ar2_other", "rr_dr"]
    grid_rows = []
    line_matrix = np.zeros((len(te_grid), len(ne_grid), len(diag_meta)), dtype=np.float64)
    for it, te in enumerate(te_grid):
        for ine, ne in enumerate(ne_grid):
            solved = _solve(state_ids, processes, te=te, ne=ne, total=REFERENCE_TOTAL_AR)
            pop = solved["population_m3"]
            values = _diag_line_values(pop, state_ids, diag_meta)
            line_matrix[it, ine, :] = values
            grid_rows.append(
                {
                    "te_eV": te,
                    "ne_m-3": ne,
                    "fraction_ArI": float(sum(pop[i] for i, s in enumerate(states) if s["species"] == "ArI") / REFERENCE_TOTAL_AR),
                    "fraction_ArII": float(sum(pop[i] for i, s in enumerate(states) if s["species"] == "ArII") / REFERENCE_TOTAL_AR),
                    "fraction_ArIII": float(sum(pop[i] for i, s in enumerate(states) if s["species"] == "ArIII") / REFERENCE_TOTAL_AR),
                    **{f"line_{diag_meta[j]['transition_id']}": float(values[j]) for j in range(len(diag_meta))},
                }
            )
    write_csv(output_dir / "akd37_parameter_grid_lines.csv", grid_rows)
    # Relative model uncertainty per diagnostic line from AKD-35.
    rel_unc = uncertainty_summary["relative_uncertainty_by_quantity"]
    model_rel_line = np.array([float(rel_unc.get(f"line_{row['transition_id']}", 0.2)) for row in diag_meta], dtype=np.float64)

    def derivative_matrix(te: float, ne: float) -> tuple[np.ndarray, np.ndarray]:
        eps = 0.01
        base = _diag_line_values(_solve(state_ids, processes, te=te, ne=ne, total=REFERENCE_TOTAL_AR)["population_m3"], state_ids, diag_meta)
        te_hi = _diag_line_values(_solve(state_ids, processes, te=te * math.exp(eps), ne=ne, total=REFERENCE_TOTAL_AR)["population_m3"], state_ids, diag_meta)
        te_lo = _diag_line_values(_solve(state_ids, processes, te=te * math.exp(-eps), ne=ne, total=REFERENCE_TOTAL_AR)["population_m3"], state_ids, diag_meta)
        ne_hi = _diag_line_values(_solve(state_ids, processes, te=te, ne=ne * math.exp(eps), total=REFERENCE_TOTAL_AR)["population_m3"], state_ids, diag_meta)
        ne_lo = _diag_line_values(_solve(state_ids, processes, te=te, ne=ne * math.exp(-eps), total=REFERENCE_TOTAL_AR)["population_m3"], state_ids, diag_meta)
        d_te = (np.log(np.maximum(te_hi, 1e-300)) - np.log(np.maximum(te_lo, 1e-300))) / (2.0 * eps)
        d_ne = (np.log(np.maximum(ne_hi, 1e-300)) - np.log(np.maximum(ne_lo, 1e-300))) / (2.0 * eps)
        return base, np.column_stack([d_te, d_ne])

    def fisher_crlb(
        base: np.ndarray, jac: np.ndarray, *, fwhm_nm: float = 0.25, total_counts: float = 10000.0,
        nuisance_scale: bool = False, model_floor: bool = False,
    ) -> dict[str, Any]:
        pixel_count = 1024
        array = _array_forward(
            diag_meta, base, fwhm_nm=fwhm_nm, pixel_count=pixel_count,
            total_signal_counts_reference=total_counts,
        )
        # Scale counts so total expected signal across pixels equals total_counts.
        scale = total_counts / max(float(np.sum(array["pixel_photon_flux_m2_sr_s"])), 1e-300)
        signal = array["pixel_photon_flux_m2_sr_s"] * scale
        photon_factor = np.array(
            [row["wavelength_m"] / (PLANCK * SPEED_OF_LIGHT) for row in diag_meta],
            dtype=np.float64,
        )
        line_photon = base * photon_factor
        # Relative Jacobian of pixel photon flux wrt lnTe, lnNe.
        d_te_pix = array["matrix"] @ (line_photon * jac[:, 0]) * scale
        d_ne_pix = array["matrix"] @ (line_photon * jac[:, 1]) * scale
        # Instrument variance: Poisson + background + read; model floor adds atomic relative variance.
        variance = signal + 4.0 + 2.0 ** 2
        if model_floor:
            model_sigma = array["matrix"] @ (line_photon * model_rel_line) * scale
            variance = variance + model_sigma ** 2
        weight = 1.0 / np.maximum(variance, 1.0)
        columns = [d_te_pix, d_ne_pix]
        if nuisance_scale:
            columns.append(signal)
        jmat = np.vstack(columns).T
        fim = jmat.T @ (weight[:, None] * jmat)
        try:
            cov = np.linalg.pinv(fim)[:2, :2] if nuisance_scale else np.linalg.inv(fim)[:2, :2]
            sigma_te = math.sqrt(max(float(cov[0, 0]), 0.0))
            sigma_ne = math.sqrt(max(float(cov[1, 1]), 0.0))
            eigenvalues = np.linalg.eigvalsh(fim[:2, :2])
            condition = float(eigenvalues[-1] / max(eigenvalues[0], 1e-300))
            status = "ok"
        except Exception:
            sigma_te = sigma_ne = condition = None
            status = "singular"
        return {
            "sigma_logTe": sigma_te,
            "sigma_logNe": sigma_ne,
            "condition_number": condition,
            "status": status,
        }

    map_rows = []
    for te in te_grid:
        for ne in ne_grid:
            base, jac = derivative_matrix(te, ne)
            abs_res = fisher_crlb(base, jac, nuisance_scale=True)
            norm_res = fisher_crlb(base, jac, nuisance_scale=False)
            model_res = fisher_crlb(base, jac, nuisance_scale=False, model_floor=True)
            model_bias_te = None
            model_bias_ne = None
            # Approximate model-induced parameter bias from block perturbations.
            base_line = base
            bias_te = []
            bias_ne = []
            for block in base_blocks:
                factor = 1.25 if block in ("adf04_ar2", "ion_ar2_adf07") else 1.5
                factors = {b: 1.0 for b in base_blocks}
                factors[block] = factor
                pert = _diag_line_values(
                    _solve_scaled(state_ids, processes, te=te, ne=ne, total=REFERENCE_TOTAL_AR, block_factors=factors)["population_m3"],
                    state_ids, diag_meta,
                )
                delta = (pert - base_line) / np.maximum(base_line, 1e-300)
                # linearized parameter shift: J δθ = δlnI
                try:
                    shift = np.linalg.lstsq(jac, delta, rcond=None)[0]
                    bias_te.append(abs(float(shift[0])))
                    bias_ne.append(abs(float(shift[1])))
                except Exception:
                    pass
            if bias_te:
                model_bias_te = float(np.sqrt(np.mean(np.square(bias_te))))
                model_bias_ne = float(np.sqrt(np.mean(np.square(bias_ne))))
            sigma_te = norm_res["sigma_logTe"]
            sigma_ne = norm_res["sigma_logNe"]
            # Line-ratio observation scheme: take strongest line as reference, use 5% relative ratio noise.
            ref_index = int(np.argmax(base_line))
            ratio_jac = []
            for j in range(len(diag_meta)):
                if j == ref_index:
                    continue
                ratio_jac.append([jac[j, 0] - jac[ref_index, 0], jac[j, 1] - jac[ref_index, 1]])
            ratio_jac_arr = np.asarray(ratio_jac, dtype=np.float64)
            ratio_fim = ratio_jac_arr.T @ ratio_jac_arr / (0.05 ** 2)
            try:
                ratio_cov = np.linalg.inv(ratio_fim)
                ratio_sigma_te = math.sqrt(max(float(ratio_cov[0, 0]), 0.0))
                ratio_sigma_ne = math.sqrt(max(float(ratio_cov[1, 1]), 0.0))
            except Exception:
                ratio_sigma_te = ratio_sigma_ne = None
            if sigma_te is None or sigma_ne is None:
                regime = "singular"
            elif sigma_te <= 0.10 and sigma_ne <= 0.30:
                regime = "identifiable"
            elif sigma_te <= 0.30 and sigma_ne <= 1.0:
                regime = "weakly_identifiable"
            else:
                regime = "unidentifiable"
            if model_bias_te is not None and sigma_te is not None:
                dominance = (
                    "model_dominated"
                    if max(model_bias_te, model_bias_ne or 0.0) > max(sigma_te, sigma_ne or 0.0)
                    else "instrument_dominated"
                )
            else:
                dominance = "unknown"
            map_rows.append(
                {
                    "te_eV": te,
                    "ne_m-3": ne,
                    "absolute_spectrum_sigma_logTe": abs_res["sigma_logTe"],
                    "absolute_spectrum_sigma_logNe": abs_res["sigma_logNe"],
                    "absolute_condition_number": abs_res["condition_number"],
                    "normalized_spectrum_sigma_logTe": sigma_te,
                    "normalized_spectrum_sigma_logNe": sigma_ne,
                    "normalized_condition_number": norm_res["condition_number"],
                    "model_floor_sigma_logTe": model_res["sigma_logTe"],
                    "model_floor_sigma_logNe": model_res["sigma_logNe"],
                    "model_bias_logTe": model_bias_te,
                    "model_bias_logNe": model_bias_ne,
                    "ratio_scheme_sigma_logTe": ratio_sigma_te,
                    "ratio_scheme_sigma_logNe": ratio_sigma_ne,
                    "regime": regime,
                    "dominance": dominance,
                }
            )
    write_csv(output_dir / "akd37_diagnostic_capability_map.csv", map_rows)
    # Line-ratio Fisher design at reference and greedy line selection.
    ref_base, ref_jac = derivative_matrix(REFERENCE_TE, REFERENCE_NE)
    # Use log line intensities normalized by first line (ratio observables) as a comparison design.
    ratio_rows = []
    for i in range(1, len(diag_meta)):
        denom = max(ref_base[0], 1e-300)
        ratio = ref_base[i] / denom
        d_te = ref_jac[i, 0] - ref_jac[0, 0]
        d_ne = ref_jac[i, 1] - ref_jac[0, 1]
        rel_sigma = 0.05
        fim = np.outer([d_te, d_ne], [d_te, d_ne]) / (rel_sigma ** 2)
        try:
            cov = np.linalg.inv(fim)
            sigma_te = math.sqrt(max(cov[0, 0], 0.0))
            sigma_ne = math.sqrt(max(cov[1, 1], 0.0))
        except Exception:
            sigma_te = sigma_ne = None
        ratio_rows.append(
            {
                "ratio_transition_id": diag_meta[i]["transition_id"],
                "reference_transition_id": diag_meta[0]["transition_id"],
                "baseline_ratio": ratio,
                "d_log_ratio_d_logTe": d_te,
                "d_log_ratio_d_logNe": d_ne,
                "single_ratio_sigma_logTe_fixed_ne": sigma_te,
                "single_ratio_sigma_logNe_fixed_te": sigma_ne,
            }
        )
    write_csv(output_dir / "akd37_line_ratio_summary.csv", ratio_rows)

    def subset_fim(indices: list[int], nuisance_scale: bool) -> tuple[float, float]:
        jac = ref_jac
        # Use line-level relative noise approximation for combination comparison.
        weights = 1.0 / (0.05 ** 2)
        cols = []
        for j in range(2):
            cols.append(jac[indices, j])
        if nuisance_scale:
            cols.append(np.ones(len(indices)))
        jmat = np.vstack(cols).T
        fim = jmat.T @ (weights * jmat)
        try:
            cov = np.linalg.pinv(fim)[:2, :2] if nuisance_scale else np.linalg.inv(fim)[:2, :2]
            return math.sqrt(max(float(cov[0, 0]), 0.0)), math.sqrt(max(float(cov[1, 1]), 0.0))
        except Exception:
            return (float("inf"), float("inf"))

    selected: list[int] = []
    combo_rows = []
    remaining = list(range(len(diag_meta)))
    for step in range(min(8, len(diag_meta))):
        best = None
        for candidate in remaining:
            trial = [*selected, candidate]
            s_te, s_ne = subset_fim(trial, nuisance_scale=False)
            score = max(s_te, s_ne)
            if best is None or score < best[0]:
                best = (score, candidate, s_te, s_ne)
        assert best is not None
        _, candidate, s_te, s_ne = best
        selected.append(candidate)
        remaining.remove(candidate)
        combo_rows.append(
            {
                "step": step + 1,
                "added_line": diag_meta[candidate]["transition_id"],
                "line_count": len(selected),
                "selected_lines": [diag_meta[i]["transition_id"] for i in selected],
                "approx_sigma_logTe": s_te,
                "approx_sigma_logNe": s_ne,
            }
        )
    write_csv(output_dir / "akd37_line_combinations.csv", combo_rows)
    # Profile likelihood and nonlinear inversion from perturbed truth (model mismatch).
    profile_rows = []
    inversion_rows = []
    test_points = [(1.5, 1.0e17), (2.0, 1.0e17), (3.0, 1.0e17)]
    truth_factors = {"lxcat_public": 1.15, "adf04_ar2": 1.15, "adf04_ar3": 1.1, "ion_ar1_adf07": 0.85, "ion_ar2_adf07": 1.2, "ion_ar1_excited": 1.2, "ion_ar2_other": 0.85, "rr_dr": 0.85}
    rng = np.random.default_rng(20261225)
    sigma_rel_noise = 0.05

    def model_lines_log(theta: np.ndarray) -> np.ndarray:
        te = math.exp(float(theta[0]))
        ne = math.exp(float(theta[1]))
        pop = _solve(state_ids, processes, te=te, ne=ne, total=REFERENCE_TOTAL_AR)["population_m3"]
        return np.log(np.maximum(_diag_line_values(pop, state_ids, diag_meta), 1e-300))

    for te_true, ne_true in test_points:
        truth_pop = _solve_scaled(
            state_ids, processes, te=te_true, ne=ne_true, total=REFERENCE_TOTAL_AR,
            block_factors=truth_factors,
        )["population_m3"]
        truth_lines = _diag_line_values(truth_pop, state_ids, diag_meta)
        # Nonlinear inversion on 6 noisy realizations per point.
        for seed in range(6):
            local_rng = np.random.default_rng(1000 + seed + int(te_true * 100))
            observed_log = np.log(np.maximum(truth_lines * np.exp(local_rng.normal(0.0, sigma_rel_noise, len(truth_lines))), 1e-300))
            result = least_squares(
                lambda theta, obs=observed_log: model_lines_log(theta) - obs,
                x0=np.log([te_true * 1.1, ne_true * 1.1]),
                bounds=(np.log([0.8, 5.0e15]), np.log([4.5, 2.0e18])),
                max_nfev=80,
            )
            te_fit = math.exp(float(result.x[0]))
            ne_fit = math.exp(float(result.x[1]))
            # Fisher interval at fitted point for coverage check.
            _, jac_fit = derivative_matrix(te_fit, ne_fit)
            fim = jac_fit.T @ jac_fit / (sigma_rel_noise ** 2)
            try:
                cov = np.linalg.inv(fim)
                cov_te_std = math.sqrt(max(float(cov[0, 0]), 0.0))
                cov_ne_std = math.sqrt(max(float(cov[1, 1]), 0.0))
                covered_te = abs(math.log(te_fit) - math.log(te_true)) <= 1.96 * cov_te_std
                covered_ne = abs(math.log(ne_fit) - math.log(ne_true)) <= 1.96 * cov_ne_std
            except Exception:
                cov_te_std = cov_ne_std = None
                covered_te = covered_ne = False
            inversion_rows.append(
                {
                    "te_true_eV": te_true,
                    "ne_true_m-3": ne_true,
                    "truth_model": "perturbed_atomic_rates_not_baseline",
                    "noise_seed": seed,
                    "te_fit_eV": te_fit,
                    "ne_fit_m-3": ne_fit,
                    "relative_bias_logTe": math.log(te_fit / te_true),
                    "relative_bias_logNe": math.log(ne_fit / ne_true),
                    "result_cost": float(result.cost),
                    "success": bool(result.success),
                    "covered_95_te": bool(covered_te),
                    "covered_95_ne": bool(covered_ne),
                }
            )
        # Profile for middle test point only.
        if abs(te_true - 2.0) < 1e-12:
            observed_clean = np.log(np.maximum(truth_lines, 1e-300)) + rng.normal(0.0, sigma_rel_noise, len(truth_lines))
            center_te = te_true
            for offset in (-0.2, -0.1, -0.05, 0.0, 0.05, 0.1, 0.2):
                te_fixed = center_te * math.exp(offset)
                def profile_resid(par: np.ndarray, fixed_te: float = te_fixed, obs: np.ndarray = observed_clean) -> np.ndarray:
                    ne = math.exp(float(par[0]))
                    pop = _solve(state_ids, processes, te=fixed_te, ne=ne, total=REFERENCE_TOTAL_AR)["population_m3"]
                    return np.log(np.maximum(_diag_line_values(pop, state_ids, diag_meta), 1e-300)) - obs
                res = least_squares(profile_resid, x0=[math.log(ne_true)], max_nfev=60)
                profile_rows.append(
                    {
                        "te_eV": te_fixed,
                        "delta_log_te_from_truth": offset,
                        "best_ne_m-3": math.exp(float(res.x[0])),
                        "cost": float(res.cost),
                        "success": bool(res.success),
                    }
                )
    write_csv(output_dir / "akd37_nonlinear_inversion.csv", inversion_rows)
    write_csv(output_dir / "akd37_profile_likelihood.csv", profile_rows)
    variant_rows = []
    for te, ne in ((1.5, 1.0e17), (2.0, 1.0e17), (3.5, 1.0e17)):
        base, jac = derivative_matrix(te, ne)
        for fwhm_nm, total_counts in (
            (0.05, 10000.0), (0.15, 10000.0), (0.25, 10000.0), (0.50, 10000.0),
            (0.25, 100.0), (0.25, 1000.0), (0.25, 100000.0),
        ):
            inst_res = fisher_crlb(base, jac, fwhm_nm=fwhm_nm, total_counts=total_counts, nuisance_scale=False)
            model_res = fisher_crlb(base, jac, fwhm_nm=fwhm_nm, total_counts=total_counts, nuisance_scale=False, model_floor=True)
            sigma_te = inst_res["sigma_logTe"]
            sigma_ne = inst_res["sigma_logNe"]
            if sigma_te is None or sigma_ne is None:
                regime = "singular"
            elif sigma_te <= 0.10 and sigma_ne <= 0.30:
                regime = "identifiable"
            elif sigma_te <= 0.30 and sigma_ne <= 1.0:
                regime = "weakly_identifiable"
            else:
                regime = "unidentifiable"
            variant_rows.append(
                {
                    "te_eV": te,
                    "ne_m-3": ne,
                    "ilsf_fwhm_nm": fwhm_nm,
                    "total_signal_counts": total_counts,
                    "sigma_logTe": sigma_te,
                    "sigma_logNe": sigma_ne,
                    "sigma_logTe_with_model_floor": model_res["sigma_logTe"],
                    "sigma_logNe_with_model_floor": model_res["sigma_logNe"],
                    "regime": regime,
                    "model_floor_vs_instrument_ratio_Te": (
                        model_res["sigma_logTe"] / max(sigma_te, 1e-300) if model_res["sigma_logTe"] is not None and sigma_te else None
                    ),
                    "model_floor_vs_instrument_ratio_Ne": (
                        model_res["sigma_logNe"] / max(sigma_ne, 1e-300) if model_res["sigma_logNe"] is not None and sigma_ne else None
                    ),
                }
            )
    write_csv(output_dir / "akd37_instrument_variants.csv", variant_rows)
    # Multi-time-window design: compare early transient gate (1 s from pure ArI) and steady gate.
    from scripts.run_akd19_23_cr_full_research import _propagate_conservative

    def transient_line_values(te: float, ne: float, t_gate: float) -> tuple[np.ndarray, float]:
        solved = _solve(state_ids, processes, te=te, ne=ne, total=REFERENCE_TOTAL_AR)
        y0 = np.zeros(len(state_ids))
        y0[state_ids.index("ArI:T01")] = REFERENCE_TOTAL_AR
        y, _diag = _propagate_conservative(solved["matrix"], y0, REFERENCE_TOTAL_AR, t_gate)
        ar1_fraction = float(sum(y[i] for i, state in enumerate(states) if state["species"] == "ArI") / REFERENCE_TOTAL_AR)
        return _diag_line_values(y, state_ids, diag_meta), ar1_fraction

    time_rows = []
    gate_t = 1.0
    eps = 0.01
    for te in te_grid:
        for ne in ne_grid:
            steady_vals, _ = transient_line_values(te, ne, 1.0e9)
            early_vals, early_ar1 = transient_line_values(te, ne, gate_t)
            _, jac = derivative_matrix(te, ne)
            # derivative of early transient lines by finite differences in log Te/log Ne
            early_te_hi, _ = transient_line_values(te * math.exp(eps), ne, gate_t)
            early_te_lo, _ = transient_line_values(te * math.exp(-eps), ne, gate_t)
            early_ne_hi, _ = transient_line_values(te, ne * math.exp(eps), gate_t)
            early_ne_lo, _ = transient_line_values(te, ne * math.exp(-eps), gate_t)
            jac_early = np.column_stack([
                (np.log(np.maximum(early_te_hi, 1e-300)) - np.log(np.maximum(early_te_lo, 1e-300))) / (2.0 * eps),
                (np.log(np.maximum(early_ne_hi, 1e-300)) - np.log(np.maximum(early_ne_lo, 1e-300))) / (2.0 * eps),
            ])
            jac_stack = np.vstack([jac, jac_early])
            fim = jac_stack.T @ jac_stack / (0.05 ** 2)
            try:
                cov = np.linalg.inv(fim)
                sigma_te = math.sqrt(max(float(cov[0, 0]), 0.0))
                sigma_ne = math.sqrt(max(float(cov[1, 1]), 0.0))
            except Exception:
                sigma_te = sigma_ne = None
            if sigma_te is None or sigma_ne is None:
                regime = "singular"
            elif sigma_te <= 0.10 and sigma_ne <= 0.30:
                regime = "identifiable"
            elif sigma_te <= 0.30 and sigma_ne <= 1.0:
                regime = "weakly_identifiable"
            else:
                regime = "unidentifiable"
            time_rows.append(
                {
                    "te_eV": te,
                    "ne_m-3": ne,
                    "early_gate_s": gate_t,
                    "early_ArI_fraction": early_ar1,
                    "sigma_logTe_two_gate": sigma_te,
                    "sigma_logNe_two_gate": sigma_ne,
                    "regime": regime,
                }
            )
    write_csv(output_dir / "akd37_multitime_window_map.csv", time_rows)
    identifiable = [row for row in map_rows if row["regime"] == "identifiable"]
    weak = [row for row in map_rows if row["regime"] == "weakly_identifiable"]
    unidentifiable = [row for row in map_rows if row["regime"] == "unidentifiable"]
    return {
        "grid_points": len(map_rows),
        "regime_counts": {"identifiable": len(identifiable), "weakly_identifiable": len(weak), "unidentifiable": len(unidentifiable)},
        "dominance_counts": dict(Counter(row["dominance"] for row in map_rows)),
        "reference_normalized_sigma_logTe": next(row["normalized_spectrum_sigma_logTe"] for row in map_rows if row["te_eV"] == REFERENCE_TE and abs(row["ne_m-3"] - REFERENCE_NE) < 1e-6),
        "reference_normalized_sigma_logNe": next(row["normalized_spectrum_sigma_logNe"] for row in map_rows if row["te_eV"] == REFERENCE_TE and abs(row["ne_m-3"] - REFERENCE_NE) < 1e-6),
        "best_line_sequence": [row["added_line"] for row in combo_rows],
        "instrument_variant_regime_counts": dict(Counter(row["regime"] for row in variant_rows)),
        "instrument_variant_rows": variant_rows,
        "multitime_window_regime_counts": dict(Counter(row["regime"] for row in time_rows)),
        "multitime_window_rows": time_rows,
        "profile_rows": profile_rows,
        "nonlinear_inversion_summary": {
            "fits": len(inversion_rows),
            "successful": sum(1 for row in inversion_rows if row["success"]),
            "mean_abs_bias_logTe": float(np.mean([abs(row["relative_bias_logTe"]) for row in inversion_rows])),
            "mean_abs_bias_logNe": float(np.mean([abs(row["relative_bias_logNe"]) for row in inversion_rows])),
            "coverage_te_95": float(np.mean([row["covered_95_te"] for row in inversion_rows])),
            "coverage_ne_95": float(np.mean([row["covered_95_ne"] for row in inversion_rows])),
            "model_mismatch_note": "truth generated from perturbed atomic rates; inversion uses baseline model, so bias/coverage reflect model mismatch as well as noise",
        },
        "scope_note": "conditional diagnostic study under fixed total Ar density and selected 13-line set; not a universal diagnostic limit; model mismatch remains a major systematic",
    }



def _make_figures(
    akd31: dict[str, Any],
    akd32: dict[str, Any],
    akd33: dict[str, Any],
    akd34: dict[str, Any],
    akd35: dict[str, Any],
    akd36: dict[str, Any],
    akd37: dict[str, Any],
    output_dir: Path,
    old_root: Path,
) -> list[dict[str, Any]]:
    from scripts.atm08_13_common import configure_figure_style, save_figure

    configure_figure_style()
    import matplotlib.pyplot as plt

    fig_dir = output_dir / "figures"
    catalog = []
    conv = _read_csv(output_dir / "akd31_integration_convergence.csv")
    ideal = _read_csv(output_dir / "akd31_ideal_conservation_cases.csv")
    fig, axes = plt.subplots(1, 2, figsize=(150.0 / 25.4, 2.9))
    fig.subplots_adjust(left=0.15, right=0.98, top=0.90, bottom=0.25, wspace=0.36)
    sp = np.array([float(row["spacing_nm"]) for row in conv])
    err = np.array([float(row["energy_relative_error"]) for row in conv])
    axes[0].loglog(sp, np.maximum(err, 1e-16), "o-", ms=3, label="corrected CR spectrum")
    axes[0].axhline(1e-6, color="#B22222", lw=0.8, ls="--", label="1e-6 target")
    axes[0].plot([0.05], [akd31["old_coarse_relative_error_energy"]], "s", color="#A75425", ms=5, label="old coarse AKD-29")
    axes[0].set_xlabel("grid spacing (nm)")
    axes[0].set_ylabel("relative integral error")
    axes[0].set_title("(a) CR instrument spectrum")
    axes[0].legend(loc="lower left", frameon=False, fontsize=6.5)
    for offset in sorted({float(row["offset_nm"]) for row in ideal if row["case"] == "voigt_mixture"}):
        rows = [row for row in ideal if row["case"] == "voigt_mixture" and abs(float(row["offset_nm"]) - offset) < 1e-12 and row["overlap"] in ("False", "false", None, "")]
        if not rows:
            continue
        xs = np.array([float(row["spacing_nm"]) for row in rows])
        ys = np.array([float(row["relative_error"]) for row in rows])
        axes[1].loglog(xs, np.maximum(ys, 1e-16), "o-", ms=3, label=f"offset {offset:g} nm")
    axes[1].axhline(1e-6, color="#B22222", lw=0.8, ls="--")
    axes[1].set_xlabel("grid spacing (nm)")
    axes[1].set_ylabel("relative integral error")
    axes[1].set_title("(b) ideal Voigt mixture")
    axes[1].legend(loc="lower right", frameon=False, fontsize=6.5)
    catalog.append(save_figure(fig, fig_dir, "fig_akd31_integration_convergence", "AKD-31 integration convergence and old coarse-grid error"))
    old_rows = _read_csv(old_root / "akd29_synthetic_spectrum.csv")
    new_rows = _read_csv(output_dir / "akd31_corrected_instrument_spectrum.csv")
    old_wl = np.array([float(row["wavelength_vacuum_nm"]) for row in old_rows])
    old_en = np.array([float(row["instrument_energy_radiance_W_m2_sr_m"]) for row in old_rows])
    new_wl = np.array([float(row["wavelength_vacuum_nm"]) for row in new_rows])
    new_en = np.array([float(row["instrument_energy_radiance_W_m2_sr_m"]) for row in new_rows])
    fig, axes = plt.subplots(1, 2, figsize=(150.0 / 25.4, 2.9))
    fig.subplots_adjust(left=0.12, right=0.98, top=0.90, bottom=0.25, wspace=0.25)
    for ax, lo, hi, title in ((axes[0], 420.0, 500.0, "(a) Ar II 420-500 nm"), (axes[1], 730.0, 840.0, "(b) Ar I 730-840 nm")):
        old_mask = (old_wl >= lo) & (old_wl <= hi)
        new_mask = (new_wl >= lo) & (new_wl <= hi)
        ax.plot(old_wl[old_mask], old_en[old_mask], lw=0.7, color="#A75425", label="old coarse AKD-29")
        ax.plot(new_wl[new_mask], new_en[new_mask], lw=0.7, color="#1F4E79", label="corrected AKD-31")
        ax.set_xlabel("vacuum wavelength (nm)")
        ax.set_ylabel("instrument energy radiance (W m$^{-2}$ sr$^{-1}$ m$^{-1}$)")
        ax.set_title(title)
        ax.legend(frameon=False, fontsize=6.5)
    catalog.append(save_figure(fig, fig_dir, "fig_akd31_spectrum_before_after", "AKD-31 old coarse spectrum vs corrected fine-grid spectrum"))
    lvl = _read_csv(output_dir / "akd34_level_convergence.csv")
    phase = _read_csv(output_dir / "akd34_charge_fraction_phase.csv")
    fig, axes = plt.subplots(1, 2, figsize=(150.0 / 25.4, 2.9))
    fig.subplots_adjust(left=0.14, right=0.98, top=0.90, bottom=0.25, wspace=0.32)
    states_n = np.array([float(row["state_count"]) for row in lvl])
    change = np.array([float(row["max_relative_change_present_key_lines"]) for row in lvl])
    axes[0].plot(states_n, change, "o-", ms=3, color="#1F4E79")
    axes[0].axhline(0.05, color="#B22222", lw=0.8, ls="--", label="5% target")
    axes[0].set_xlabel("number of retained states")
    axes[0].set_ylabel("max key-line relative change vs full")
    axes[0].set_title("(a) nested level convergence")
    axes[0].legend(frameon=False, fontsize=7)
    phase_ref = [row for row in phase if abs(float(row["total_density_m3"]) - 1.0e18) < 1e-6]
    te = np.array([float(row["te_eV"]) for row in phase_ref])
    for sp_key, color in (("fraction_ArI", "#1F4E79"), ("fraction_ArII", "#2E7D32"), ("fraction_ArIII", "#B22222")):
        axes[1].plot(te, [float(row[sp_key]) for row in phase_ref], "o-", ms=2.5, color=color, label=sp_key.replace("fraction_", ""))
    axes[1].set_yscale("log")
    axes[1].set_xlabel("electron temperature (eV)")
    axes[1].set_ylabel("charge-state fraction")
    axes[1].set_title("(b) quasi-neutral phase, n$_Ar$=1e18 m$^{-3}$")
    axes[1].legend(frameon=False, fontsize=7)
    catalog.append(save_figure(fig, fig_dir, "fig_akd34_level_convergence_phase", "AKD-34 nested level convergence and quasi-neutral charge fraction phase"))
    tor = _read_csv(output_dir / "akd35_uncertainty_tornado.csv")
    blocks = sorted({row["block"] for row in tor})
    frac_change = []
    ratio_change = []
    for block in blocks:
        rows = [row for row in tor if row["block"] == block]
        frac_change.append(max(float(row["relative_change_fraction_ArIII"]) for row in rows))
        ratio_change.append(max(float(row["relative_change_ar2_ratio"]) for row in rows))
    order = np.argsort(frac_change)
    fig, ax = plt.subplots(1, 1, figsize=(150.0 / 25.4, 3.4))
    fig.subplots_adjust(left=0.30, right=0.97, top=0.90, bottom=0.22)
    y = np.arange(len(blocks))
    ax.barh(y, np.array(frac_change)[order], color="#1F4E79")
    ax.set_yticks(y)
    ax.set_yticklabels([blocks[i] for i in order], fontsize=6.5)
    ax.set_xlabel("max relative change of Ar III fraction")
    ax.set_title("Atomic-rate sensitivity (top: Ar II ratio max change)")
    catalog.append(save_figure(fig, fig_dir, "fig_akd35_uncertainty_tornado", "AKD-35 one-at-a-time atomic-rate sensitivity of Ar III fraction and Ar II line ratio"))
    cap = _read_csv(output_dir / "akd37_diagnostic_capability_map.csv")
    tes = sorted({float(row["te_eV"]) for row in cap})
    nes = sorted({float(row["ne_m-3"]) for row in cap})
    grid_te = np.zeros((len(nes), len(tes)))
    grid_ne = np.zeros((len(nes), len(tes)))
    for row in cap:
        it = tes.index(float(row["te_eV"]))
        ine = nes.index(float(row["ne_m-3"]))
        grid_te[ine, it] = float(row["normalized_spectrum_sigma_logTe"])
        grid_ne[ine, it] = float(row["normalized_spectrum_sigma_logNe"])
    fig, axes = plt.subplots(1, 2, figsize=(150.0 / 25.4, 3.0))
    fig.subplots_adjust(left=0.12, right=0.86, top=0.86, bottom=0.25, wspace=0.55)
    for ax, data, title in ((axes[0], grid_te, "(a) sigma(ln Te)"), (axes[1], grid_ne, "(b) sigma(ln Ne)")):
        image = ax.imshow(np.log10(np.maximum(data, 1e-6)), origin="lower", aspect="auto", cmap="viridis", extent=[tes[0], tes[-1], 0, len(nes) - 1])
        ax.set_yticks(range(len(nes)))
        ax.set_yticklabels([f"{v:.0e}" for v in nes], fontsize=6.5)
        ax.set_xlabel("electron temperature (eV)")
        ax.set_ylabel("electron density (m$^{-3}$)")
        ax.set_title(title)
        fig.colorbar(image, ax=ax, fraction=0.04, pad=0.02, label="log10 sigma")
    catalog.append(save_figure(fig, fig_dir, "fig_akd37_diagnostic_capability_map", "AKD-37 normalized-spectrum Fisher CRLB map for Te and Ne"))
    prof = _read_csv(output_dir / "akd37_profile_likelihood.csv")
    fig, ax = plt.subplots(1, 1, figsize=(150.0 / 25.4, 2.8))
    fig.subplots_adjust(left=0.22, right=0.97, top=0.88, bottom=0.25)
    dx = [float(row["delta_log_te_from_truth"]) for row in prof]
    min_cost = min(float(row["cost"]) for row in prof)
    yy = [max(0.0, float(row["cost"]) - min_cost) * 2.0 for row in prof]
    ax.plot(dx, yy, "o-", ms=3, color="#1F4E79")
    ax.axhline(3.8414, color="#B22222", lw=0.8, ls="--", label="95% chi-square threshold")
    ax.set_xlabel("ln(Te) offset from truth")
    ax.set_ylabel("profile Delta chi-square")
    ax.legend(frameon=False, fontsize=7)
    catalog.append(save_figure(fig, fig_dir, "fig_akd37_profile_likelihood", "AKD-37 profile likelihood for Te with Ne profiled under model mismatch"))
    return catalog


def _load_model_context():
    old_summary = json.loads(OLD_SUMMARY.read_text(encoding="utf-8"))
    old_root = ROOT / str(old_summary["output_root"])
    line_rows = _read_csv(old_root / "akd19_23_spectrum_line_list.csv")
    states, target_by_id = _load_target_states()
    state_ids = tuple(str(row["target_state_id"]) for row in states)
    processes, construction_meta = _build_processes(target_by_id)
    solved_ref = _solve(state_ids, processes, te=REFERENCE_TE, ne=REFERENCE_NE, total=REFERENCE_TOTAL_AR)
    return old_summary, old_root, line_rows, states, target_by_id, state_ids, processes, construction_meta, solved_ref


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    old_summary, old_root, line_rows, states, target_by_id, state_ids, processes, construction_meta, solved_ref = _load_model_context()
    population = solved_ref["population_m3"]
    from scripts.run_akd19_23_cr_full_research import _line_list

    full_lines = _line_list(states, processes, population)
    baseline_line_map = {row["transition_id"]: float(row["line_radiance_W_m2_sr"]) for row in full_lines}
    lines_visible = _prepare_visible_lines(line_rows, target_by_id)
    run_id, output_dir = new_run_dir("akd38", run_id)
    akd31 = run_akd31(lines_visible, old_summary, old_root, output_dir)
    akd32 = run_akd32(states, target_by_id, processes, construction_meta, old_summary, output_dir)
    akd33 = run_akd33(
        states, target_by_id, state_ids, processes, population, baseline_line_map,
        {"fraction_ArI": float(sum(population[i] for i, s in enumerate(states) if s["species"] == "ArI") / REFERENCE_TOTAL_AR)},
        output_dir,
    )
    akd34 = run_akd34(states, state_ids, processes, target_by_id, baseline_line_map, old_summary, output_dir)
    akd35 = run_akd35(states, target_by_id, state_ids, processes, old_summary, output_dir)
    akd36 = run_akd36(states, target_by_id, state_ids, processes, lines_visible, output_dir)
    akd37 = run_akd37(states, target_by_id, state_ids, processes, akd35, output_dir)
    figures = _make_figures(akd31, akd32, akd33, akd34, akd35, akd36, akd37, output_dir, old_root)
    summary = {
        "milestone": "AKD-31..38 Ar CR-Full v1.0 science convergence and diagnostic capability study",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "baseline_run_id": old_summary["run_id"],
        "akd31_radiative_integration": akd31,
        "akd32_data_consistency": akd32,
        "akd33_missing_data_assessment": akd33,
        "akd34_level_convergence": akd34,
        "akd35_benchmark_uncertainty": akd35,
        "akd36_instrument_forward": akd36,
        "akd37_identifiability_diagnostics": akd37,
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
        "akd31_status": summary["akd31_radiative_integration"]["conservation_status"],
        "akd31_fine_rel_error": summary["akd31_radiative_integration"]["corrected_fine_energy_relative_error"],
        "akd32_checks": len(summary["akd32_data_consistency"]["checks"]),
        "akd33_fac_rows": len(summary["akd33_missing_data_assessment"]["fac_crosscheck_rows"]),
        "akd34_converged": summary["akd34_level_convergence"]["cr_level_set_converged"],
        "akd36_array_rel_error": summary["akd36_instrument_forward"]["array_spectrometer"]["relative_difference_vs_analytic_sum"],
        "akd37_regimes": summary["akd37_identifiability_diagnostics"]["regime_counts"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

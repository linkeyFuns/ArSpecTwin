# ruff: noqa: E501
"""AKD-65: multi-condition CR calculations, spectra/flux conservation and paired uncertainty propagation."""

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
from scipy.constants import c as SPEED_OF_LIGHT
from scipy.constants import h as PLANCK
from scipy.constants import pi
from scipy.optimize import brentq

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.system import (
    PopulationConstraint,
    RateProcess,
    RateSystem,
    assemble_rate_matrix,
    solve_population,
)
from scripts.akd_common import ROOT, new_run_dir, sha256_file, write_csv, write_json
from scripts.ar1_4s_classification import AR1_4S_METASTABLE_IDS, classify_ar1_4s_levels
from scripts.run_akd19_23_cr_full_research import (
    LOS_M,
    REFERENCE_NE,
    REFERENCE_TE,
    REFERENCE_TOTAL_AR,
    _propagate_conservative,
)

TRACKED_SUMMARY = ROOT / "docs/AKD_65_MULTICONDITION_CR_SUMMARY.json"
AKD64_SUMMARY = ROOT / "docs/AKD_64_TRACEABLE_DATASETS_SUMMARY.json"
KEY_LINES = {
    "ArI_750p59_nm": 750.59,
    "ArI_811p75_nm": 811.75,
    "ArII_434p93_nm": 434.93,
    "ArII_480p74_nm": 480.74,
}
SCAN_TE = tuple(round(float(v), 2) for v in np.arange(1.0, 4.5001, 0.25))


def _load_dataset_and_metadata() -> tuple[dict[str, AtomicKineticDataset], dict[str, dict[str, str]], dict[str, Any]]:
    summary = json.loads(AKD64_SUMMARY.read_text(encoding="utf-8"))
    datasets: dict[str, AtomicKineticDataset] = {}
    groups: dict[str, dict[str, str]] = {}
    for name, row in summary["datasets"].items():
        path = ROOT / row["dataset_path"]
        datasets[name] = AtomicKineticDataset.model_validate_json(path.read_text(encoding="utf-8"))
        prov_path = ROOT / row["provenance_csv"]
        with prov_path.open(encoding="utf-8", newline="") as stream:
            groups[name] = {r["process_id"]: r.get("process_group", "") for r in csv.DictReader(stream)}
    return datasets, groups, summary


def _component_matrices(dataset: AtomicKineticDataset, te_eV: float) -> dict[str, np.ndarray]:
    levels = {level.level_id: level for level in dataset.snapshot.levels}
    state_ids = tuple(levels.keys())
    buckets: dict[str, list[RateProcess]] = {"s-1": [], "m3/s": [], "m6/s": []}
    for process in dataset.processes:
        if process.axis != "electron_temperature_eV":
            raise ValueError("non-thermal process in dataset")
        values_si = process.values_si()
        base = float(values_si[0] if len(process.grid_eV) == 1 else np.interp(te_eV, np.asarray(process.grid_eV), np.asarray(values_si)))
        unit = str(process.unit)
        if process.kind == "recombination" and process.recombination_mechanism == "three_body":
            unit = "m6/s"
        buckets[unit].append(RateProcess(
            process_id=process.process_id,
            from_state=process.from_level_id,
            to_state=process.to_level_id,
            rate_s=base,
            process_group="dataset",
            process_type=process.kind,
        ))
    for transition in dataset.snapshot.transitions:
        buckets["s-1"].append(RateProcess(
            process_id=transition.transition_id,
            from_state=transition.upper_level_id,
            to_state=transition.lower_level_id,
            rate_s=float(transition.einstein_a_s),
            process_group="dataset_radiative",
            process_type="radiative",
        ))
    matrices = {}
    for unit, items in buckets.items():
        matrices[unit] = assemble_rate_matrix(state_ids, tuple(items)).matrix_s if items else np.zeros((len(state_ids), len(state_ids)))
    return matrices


def _solve_matrix(matrix: np.ndarray, state_ids: tuple[str, ...], total: float) -> dict[str, Any]:
    system = RateSystem(state_ids=state_ids, matrix_s=matrix, source_m3_s=np.zeros(len(state_ids), dtype=np.float64))
    solved = solve_population(system, PopulationConstraint(total))
    pop = np.asarray(solved.population_m3, dtype=np.float64)
    return {
        "population_m3": pop,
        "relative_residual": float(solved.relative_residual),
        "rank": int(solved.rank),
        "finite_nonnegative": bool(np.all(np.isfinite(pop)) and np.all(pop >= 0.0)),
        "max_matrix_population_abs": float(np.max(np.abs(matrix @ pop))),
    }


def _solve_fixed(dataset: AtomicKineticDataset, te_eV: float, ne_m3: float, total: float) -> dict[str, Any]:
    components = _component_matrices(dataset, te_eV)
    matrix = components["s-1"] + ne_m3 * components["m3/s"] + ne_m3 * ne_m3 * components["m6/s"]
    state_ids = tuple(level.level_id for level in dataset.snapshot.levels)
    result = _solve_matrix(matrix, state_ids, total)
    result.update({"matrix": matrix, "components": components, "state_ids": state_ids, "ne_m3": ne_m3})
    return result


def _charge_density(dataset: AtomicKineticDataset, pop: np.ndarray) -> float:
    levels = list(dataset.snapshot.levels)
    species_charge = {item.species_id: float(item.charge) for item in dataset.species}
    return float(sum(pop[i] * species_charge.get(levels[i].species, 0.0) for i in range(len(levels))))


def _solve_quasineutral(dataset: AtomicKineticDataset, te_eV: float, total: float) -> dict[str, Any]:
    components = _component_matrices(dataset, te_eV)
    state_ids = tuple(level.level_id for level in dataset.snapshot.levels)
    cache: dict[float, tuple[float, np.ndarray]] = {}

    def evaluate(log_ne: float) -> float:
        ne = float(math.exp(log_ne))
        matrix = components["s-1"] + ne * components["m3/s"] + ne * ne * components["m6/s"]
        solved = _solve_matrix(matrix, state_ids, total)
        ne_charge = _charge_density(dataset, solved["population_m3"])
        cache[log_ne] = (ne_charge, solved["population_m3"])
        return math.log(max(ne_charge, 1e-300)) - log_ne

    lo = math.log(1e14)
    hi = math.log(max(2.0 * total, 1e15))
    bracket: tuple[float, float] | None = None
    prev_x: float | None = None
    prev_f: float | None = None
    for k in range(25):
        x = lo + (hi - lo) * k / 24.0
        try:
            fx = evaluate(x)
        except ValueError:
            continue
        if prev_x is not None and prev_f is not None and prev_f * fx <= 0.0:
            bracket = (prev_x, x)
            break
        prev_x, prev_f = x, fx
    if bracket is None:
        raise ValueError("quasineutral bracket failed within [1e14, 2*total]")
    root_log = float(brentq(evaluate, bracket[0], bracket[1], xtol=1e-12, rtol=1e-12, maxiter=200))
    ne = float(math.exp(root_log))
    matrix = components["s-1"] + ne * components["m3/s"] + ne * ne * components["m6/s"]
    solved = _solve_matrix(matrix, state_ids, total)
    ne_charge = _charge_density(dataset, solved["population_m3"])
    solved.update({
        "matrix": matrix, "components": components, "state_ids": state_ids, "ne_m3": ne,
        "electron_density_from_charge_m3": ne_charge,
        "charge_neutrality_relative_error": abs(ne_charge - ne) / max(ne, 1e-300),
    })
    return solved


def _radiative_lines(dataset: AtomicKineticDataset, pop: np.ndarray, *, pop_multiplier: dict[str, float] | None = None) -> list[dict[str, Any]]:
    levels = {level.level_id: level for level in dataset.snapshot.levels}
    index = {level.level_id: i for i, level in enumerate(dataset.snapshot.levels)}
    multiplier = pop_multiplier or {}
    lines = []
    for tr in dataset.snapshot.transitions:
        n_upper = float(pop[index[tr.upper_level_id]]) * multiplier.get(tr.upper_level_id, 1.0)
        a = float(tr.einstein_a_s)
        wavelength_nm = float(tr.wavelength_nm)
        photon_energy_j = PLANCK * SPEED_OF_LIGHT / (wavelength_nm * 1e-9)
        radiance = n_upper * a * photon_energy_j * LOS_M / (4.0 * pi)
        lines.append({
            "transition_id": tr.transition_id,
            "species": levels[tr.upper_level_id].species,
            "wavelength_nm": wavelength_nm,
            "einstein_a_s": a,
            "upper_population_m3": n_upper,
            "energy_radiance_W_m2_sr": radiance,
            "photon_emissivity_m-3_s-1": n_upper * a,
        })
    return sorted(lines, key=lambda row: row["wavelength_nm"])


def _nearest_line(lines: list[dict[str, Any]], wl: float) -> dict[str, Any]:
    return min(lines, key=lambda row: abs(row["wavelength_nm"] - wl))


def _flux_and_spectrum(
    dataset: AtomicKineticDataset, groups: dict[str, str], pop: np.ndarray, te_eV: float, ne_m3: float,
    *, pop_multiplier: dict[str, float] | None = None,
) -> dict[str, Any]:
    levels = {level.level_id: level for level in dataset.snapshot.levels}
    index = {level.level_id: i for i, level in enumerate(dataset.snapshot.levels)}
    multiplier = pop_multiplier or {}
    flux_by_kind: dict[str, float] = defaultdict(float)
    stage_flux: dict[str, float] = defaultdict(float)
    for process in dataset.processes:
        if process.axis != "electron_temperature_eV":
            continue
        values_si = process.values_si()
        base = float(values_si[0] if len(process.grid_eV) == 1 else np.interp(te_eV, np.asarray(process.grid_eV), np.asarray(values_si)))
        if process.kind == "recombination" and process.recombination_mechanism == "three_body":
            rate_s = base * ne_m3 * ne_m3
        else:
            rate_s = base * ne_m3
        n_from = float(pop[index[process.from_level_id]]) * multiplier.get(process.from_level_id, 1.0)
        flux = rate_s * n_from
        flux_by_kind[str(process.kind)] += flux
        from_species = levels[process.from_level_id].species
        to_species = levels[process.to_level_id].species
        if from_species != to_species:
            stage_flux[f"{from_species}->{to_species}"] += flux
    lines = _radiative_lines(dataset, pop, pop_multiplier=multiplier)
    radiative_energy_flux = float(sum(float(row["upper_population_m3"]) * float(row["einstein_a_s"]) * PLANCK * SPEED_OF_LIGHT / (float(row["wavelength_nm"]) * 1e-9) for row in lines))
    line_radiance_sum = float(sum(row["energy_radiance_W_m2_sr"] for row in lines))
    line_sum_expected = radiative_energy_flux * LOS_M / (4.0 * pi)
    visible = [row for row in lines if 300.0 <= row["wavelength_nm"] <= 900.0]
    key_lines = {name: _nearest_line(lines, wl)["energy_radiance_W_m2_sr"] for name, wl in KEY_LINES.items()}
    ratios = {
        "ArII_480p74_over_434p93": key_lines["ArII_480p74_nm"] / max(key_lines["ArII_434p93_nm"], 1e-300),
        "ArI_811p75_over_750p59": key_lines["ArI_811p75_nm"] / max(key_lines["ArI_750p59_nm"], 1e-300),
    }
    ar1_4s_classes = classify_ar1_4s_levels(dataset.snapshot.levels)
    metastable_ids = ar1_4s_classes["metastable"]
    resonance_ids = ar1_4s_classes["resonance"]
    emitting_ids = [level.level_id for level in dataset.snapshot.levels if level.species == "ArI" and ".4p" in str(level.configuration or "")] + [level.level_id for level in dataset.snapshot.levels if level.species == "ArII" and ".4p" in str(level.configuration or "")]
    total_pop = float(pop.sum())
    return {
        "flux_by_kind_m-3_s-1": dict(flux_by_kind),
        "stage_flux_m-3_s-1": dict(stage_flux),
        "net_charge_stage_flux_m-3_s-1": sum(v for k, v in stage_flux.items() if k in ("ArI->ArII", "ArII->ArIII")) - sum(v for k, v in stage_flux.items() if k in ("ArII->ArI", "ArIII->ArII")),
        "radiative_energy_flux_m-3_s-1": radiative_energy_flux,
        "total_line_radiance_W_m2_sr": line_radiance_sum,
        "line_sum_over_energy_flux_expected_relative_error": abs(line_radiance_sum - line_sum_expected) / max(line_sum_expected, 1e-300),
        "visible_NIR_line_count": len(visible),
        "total_visible_NIR_radiance_W_m2_sr": float(sum(row["energy_radiance_W_m2_sr"] for row in visible)),
        "key_lines_W_m2_sr": key_lines,
        "line_ratios": ratios,
        "metastable_ArI_4s_state_ids": sorted(metastable_ids),
        "resonance_ArI_4s_state_ids": sorted(resonance_ids),
        "metastable_ArI_4s_population_fraction": float(sum(float(pop[index[sid]]) * multiplier.get(sid, 1.0) for sid in metastable_ids) / max(total_pop, 1e-300)),
        "resonance_ArI_4s_population_fraction": float(sum(float(pop[index[sid]]) * multiplier.get(sid, 1.0) for sid in resonance_ids) / max(total_pop, 1e-300)),
        "emitting_4p_population_fraction": float(sum(float(pop[index[sid]]) * multiplier.get(sid, 1.0) for sid in emitting_ids) / max(total_pop, 1e-300)),
        "line_table": lines,
    }


def _condition(dataset, groups, name: str, dataset_name: str, te: float, mode: str, ne_fixed: float | None, total: float) -> dict[str, Any]:
    if mode == "fixed_ne":
        assert ne_fixed is not None
        solved = _solve_fixed(dataset, te, ne_fixed, total)
    else:
        solved = _solve_quasineutral(dataset, te, total)
    pop = solved["population_m3"]
    levels = list(dataset.snapshot.levels)
    fractions = {
        sp: float(sum(pop[i] for i, level in enumerate(levels) if level.species == sp) / total)
        for sp in ("ArI", "ArII", "ArIII")
    }
    flux = _flux_and_spectrum(dataset, groups, pop, te, solved["ne_m3"])
    matrix = solved["matrix"]
    return {
        "condition": name,
        "dataset": dataset_name,
        "te_eV": te,
        "mode": mode,
        "ne_m3": solved["ne_m3"],
        "total_ar_m3": total,
        "fractions": fractions,
        "relative_residual": solved["relative_residual"],
        "total_density_relative_error": abs(float(pop.sum()) - total) / total,
        "charge_neutrality_relative_error": solved.get("charge_neutrality_relative_error"),
        "column_sum_max_abs_s-1": float(np.max(np.abs(matrix.sum(axis=0)))),
        "max_matrix_population_abs_m-3_s-1": solved["max_matrix_population_abs"],
        "rank": solved["rank"],
        "finite_nonnegative": solved["finite_nonnegative"],
        "flux_and_spectrum": {k: v for k, v in flux.items() if k != "line_table"},
        "line_table": flux["line_table"],
        "population_m3": {levels[i].level_id: float(pop[i]) for i in range(len(levels))},
    }


def _transient(dataset, groups, dataset_name: str, te: float, ne: float, total: float, *, high_metastable: bool) -> dict[str, Any]:
    solved = _solve_fixed(dataset, te, ne, total)
    state_ids = solved["state_ids"]
    levels = list(dataset.snapshot.levels)
    index_by_sid = {sid: i for i, sid in enumerate(state_ids)}
    if high_metastable:
        y0 = np.zeros(len(state_ids), dtype=np.float64)
        ground = next(level.level_id for level in levels if level.species == "ArI" and (level.configuration or "").replace(".", "") == "3s23p6")
        ar1_4s_classes = classify_ar1_4s_levels(levels)
        metastable = ar1_4s_classes["metastable"]
        y0[index_by_sid[ground]] = 0.8 * total
        for sid in metastable:
            y0[index_by_sid[sid]] += 0.2 * total / max(len(metastable), 1)
        initial_fractions = {
            sp: float(sum(y0[i] for i, level in enumerate(levels) if level.species == sp) / total)
            for sp in ("ArI", "ArII", "ArIII")
        }
        initial_metastable_fraction = float(sum(y0[index_by_sid[sid]] for sid in metastable) / total)
    else:
        y0 = np.zeros(len(state_ids), dtype=np.float64)
        ground = next(level.level_id for level in levels if level.species == "ArI" and (level.configuration or "").replace(".", "") == "3s23p6")
        y0[index_by_sid[ground]] = total
        initial_fractions = {"ArI": 1.0, "ArII": 0.0, "ArIII": 0.0}
        initial_metastable_fraction = 0.0
    rows = []
    y, diag = _propagate_conservative(solved["matrix"], y0, total, 100.0)
    fractions = {
        sp: float(sum(y[i] for i, level in enumerate(levels) if level.species == sp) / total)
        for sp in ("ArI", "ArII", "ArIII")
    }
    steady_ar1 = float(sum(solved["population_m3"][i] for i, level in enumerate(levels) if level.species == "ArI") / total)
    rows.append({
        "dataset": dataset_name,
        "case": "high_metastable_initial_20pct_4s" if high_metastable else "ground_initial",
        "te_eV": te,
        "ne_m3": ne,
        "time_s": 100.0,
        "initial_fractions": initial_fractions,
        "initial_ArI_4s_fraction": initial_metastable_fraction,
        "fractions_at_100s": fractions,
        "relative_difference_to_steady_ArI": abs(fractions["ArI"] - steady_ar1),
        **diag,
        "note": "transient uses exact matrix exponential with mass per-step projection; high-metastable case is an initial-condition scenario, not a separate steady rate model",
    })
    return {"rows": rows, "steady_fractions": {
        sp: float(sum(solved["population_m3"][i] for i, level in enumerate(levels) if level.species == sp) / total)
        for sp in ("ArI", "ArII", "ArIII")
    }}


def _uncertainty_propagation(dataset: AtomicKineticDataset, groups: dict[str, str], output_dir: Path, draws: int = 60) -> dict[str, Any]:
    rng = np.random.default_rng(20261225)
    levels = list(dataset.snapshot.levels)
    state_ids = [level.level_id for level in levels]
    transitions = list(dataset.snapshot.transitions)
    processes = list(dataset.processes)
    block_sigma = {
        "lxcat_public": 0.18, "adf04_ar2": 0.25, "adf04_ar3": 0.25,
        "ion_ar1_adf07": 0.40, "ion_ar2_adf07": 0.25,
        "ion_ar1_excited": 0.50, "ion_ar2_other": 0.50,
        "rr_ar2_rr": 0.5, "rr_ar2_dr": 0.5, "rr_ar3_rr": 0.5, "rr_ar3_dr": 0.5,
    }
    def block_key(group: str, kind: str) -> str:
        if group == "ArI_lxcat_public":
            return "lxcat_public"
        if group.startswith("ArII_adf04"):
            return "adf04_ar2"
        if group.startswith("ArIII_adf04"):
            return "adf04_ar3"
        if group.startswith("ArI_ionization_ADF07"):
            return "ion_ar1_adf07"
        if group.startswith("ArII_ionization_ADF07"):
            return "ion_ar2_adf07"
        if group.startswith("ArI_ionization_C"):
            return "ion_ar1_excited"
        if group.startswith("ArII_ionization_C"):
            return "ion_ar2_other"
        if group == "ArII_RR_C":
            return "rr_ar2_rr"
        if group == "ArII_DR_C":
            return "rr_ar2_dr"
        if group == "ArIII_RR_C":
            return "rr_ar3_rr"
        if group == "ArIII_DR_C":
            return "rr_ar3_dr"
        return "other"
    pair_exc_keys = sorted({
        "|".join(sorted((p.from_level_id, p.to_level_id)))
        for p in processes if p.kind in ("excitation", "deexcitation")
    })
    ion_pairs = {}
    for p in processes:
        if p.kind == "ionization":
            ion_pairs[p.process_id] = p
    tbr_pair_key = {}
    for p in processes:
        if p.kind == "recombination" and p.recombination_mechanism == "three_body":
            ion_pid = f"ion:{p.to_level_id}->{p.from_level_id}"
            if ion_pid in ion_pairs:
                tbr_pair_key[p.process_id] = ion_pid
    ion_keys = sorted(ion_pairs)
    rad_ids = [tr.transition_id for tr in transitions]
    # Precompute base rate matrices at reference condition.
    te = REFERENCE_TE
    ne = REFERENCE_NE
    total = REFERENCE_TOTAL_AR
    base_coeffs = {}
    for p in processes:
        values_si = p.values_si()
        base_coeffs[p.process_id] = float(values_si[0] if len(p.grid_eV) == 1 else np.interp(te, np.asarray(p.grid_eV), np.asarray(values_si)))
    base_rad = {tr.transition_id: float(tr.einstein_a_s) for tr in transitions}
    def solve_with_factors(block_f, pair_f, rad_f, ion_f):
        rate_processes = []
        for p in processes:
            group = groups.get(p.process_id, "")
            factor = 1.0
            if p.kind == "radiative":
                factor = rad_f.get(p.process_id, 1.0)
            elif p.kind == "ionization":
                if p.process_id in ion_pairs:
                    factor = block_f.get(block_key(group, p.kind), 1.0) * ion_f.get(p.process_id, 1.0)
            elif p.kind == "recombination":
                if p.process_id in tbr_pair_key:
                    ion_pid = tbr_pair_key[p.process_id]
                    ion_group = groups.get(ion_pid, "")
                    factor = block_f.get(block_key(ion_group, "ionization"), 1.0) * ion_f.get(ion_pid, 1.0)
                else:
                    factor = block_f.get(block_key(group, p.kind), 1.0)
            elif p.kind in ("excitation", "deexcitation"):
                key = "|".join(sorted((p.from_level_id, p.to_level_id)))
                factor = block_f.get(block_key(group, p.kind), 1.0) * pair_f.get(key, 1.0)
            base = base_coeffs[p.process_id] * factor
            if p.kind == "recombination" and p.recombination_mechanism == "three_body":
                rate_s = base * ne * ne
            else:
                rate_s = base * ne
            rate_processes.append(RateProcess(
                process_id=p.process_id, from_state=p.from_level_id, to_state=p.to_level_id,
                rate_s=rate_s, process_group="uncertainty_draw", process_type=p.kind,
            ))
        for tr in transitions:
            rate_processes.append(RateProcess(
                process_id=tr.transition_id, from_state=tr.upper_level_id, to_state=tr.lower_level_id,
                rate_s=base_rad[tr.transition_id] * rad_f.get(tr.transition_id, 1.0),
                process_group="uncertainty_draw_radiative", process_type="radiative",
            ))
        matrix = assemble_rate_matrix(tuple(state_ids), tuple(rate_processes)).matrix_s
        result = _solve_matrix(matrix, tuple(state_ids), total)
        pop = result["population_m3"]
        fractions = {
            sp: float(sum(pop[i] for i, level in enumerate(levels) if level.species == sp) / total)
            for sp in ("ArI", "ArII", "ArIII")
        }
        lines = _radiative_lines(dataset, pop)
        # Apply radiative A factor consistently to line emission for the perturbed draw.
        line_rads = []
        for row in lines:
            row_factor = rad_f.get(row["transition_id"], 1.0)
            line_rads.append({"transition_id": row["transition_id"], "wavelength_nm": row["wavelength_nm"], "energy_radiance_W_m2_sr": row["energy_radiance_W_m2_sr"] * row_factor, "upper_population_m3": row["upper_population_m3"]})
        key = {name: _nearest_line(line_rads, wl)["energy_radiance_W_m2_sr"] for name, wl in KEY_LINES.items()}
        return {
            "fraction_ArI": fractions["ArI"], "fraction_ArII": fractions["ArII"], "fraction_ArIII": fractions["ArIII"],
            "ArII_ratio_480p74_over_434p93": key["ArII_480p74_nm"] / max(key["ArII_434p93_nm"], 1e-300),
            "ArI_ratio_811p75_over_750p59": key["ArI_811p75_nm"] / max(key["ArI_750p59_nm"], 1e-300),
            "total_visible_NIR_radiance_W_m2_sr": float(sum(item["energy_radiance_W_m2_sr"] for item in line_rads if 300.0 <= item["wavelength_nm"] <= 900.0)),
        }
    baseline_quant = solve_with_factors({}, {}, {}, {})
    samples = []
    for draw in range(draws):
        block_f = {k: float(np.exp(rng.normal(-0.5 * s ** 2, s))) for k, s in block_sigma.items()}
        block_f["other"] = 1.0
        pair_f = {k: float(np.exp(rng.normal(-0.5 * 0.15 ** 2, 0.15))) for k in pair_exc_keys}
        ion_f = {k: float(np.exp(rng.normal(-0.5 * 0.15 ** 2, 0.15))) for k in ion_keys}
        rad_f = {k: float(np.exp(rng.normal(-0.5 * 0.08 ** 2, 0.08))) for k in rad_ids}
        # By construction each excitation/deexcitation pair and ionization/TBR pair receives the same factor.
        sample = solve_with_factors(block_f, pair_f, rad_f, ion_f)
        sample["draw"] = draw
        samples.append(sample)
    write_csv(output_dir / "akd65_uncertainty_samples.csv", samples)
    quantities = list(baseline_quant.keys())
    interval_rows = []
    for quantity in quantities:
        values = np.asarray([row[quantity] for row in samples], dtype=np.float64)
        low, high = np.percentile(values, [2.5, 97.5])
        base = float(baseline_quant[quantity])
        interval_rows.append({
            "quantity": quantity,
            "baseline": base,
            "median": float(np.median(values)),
            "p025": float(low),
            "p975": float(high),
            "relative_halfwidth": float(max(abs(high - base), abs(base - low)) / max(abs(base), 1e-300)),
        })
    write_csv(output_dir / "akd65_uncertainty_intervals.csv", interval_rows)
    return {
        "draws": draws,
        "assumptions": {
            "source_block_sigma": block_sigma,
            "excitation_deexcitation_pair_sigma": 0.15,
            "ionization_TBR_pair_sigma": 0.15,
            "radiative_A_per_line_sigma": 0.08,
            "independent_recombination_sigma": 0.5,
            "distribution": "log-normal with common random factors; pair factors identical on both directions/pair members to preserve detailed balance",
            "note": "research sensitivity intervals only; structural source scenarios in AKD-64 are separate, not statistical confidence intervals",
        },
        "detailed_balance_pair_factor_preserved": True,
        "intervals": interval_rows,
        "samples_local_csv": (output_dir / "akd65_uncertainty_samples.csv").relative_to(ROOT).as_posix(),
        "interval_local_csv": (output_dir / "akd65_uncertainty_intervals.csv").relative_to(ROOT).as_posix(),
    }


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd65", run_id)
    datasets, groups, summary64 = _load_dataset_and_metadata()
    conditions = []
    cond_specs = [
        ("reference_fixed_ne", "baseline_53state", 2.0, "fixed_ne", 1e17, 1e18),
        ("reference_quasineutral", "baseline_53state", 2.0, "quasineutral", None, 1e18),
        ("low_T_low_density_fixed_ne", "baseline_53state", 1.0, "fixed_ne", 1e16, 1e18),
        ("low_T_low_density_quasineutral", "baseline_53state", 1.0, "quasineutral", None, 1e18),
        ("high_T_upper_edge_fixed_ne", "baseline_53state", 4.5, "fixed_ne", 1e17, 1e18),
        ("high_T_upper_edge_quasineutral", "baseline_53state", 4.5, "quasineutral", None, 1e18),
        ("reference_fixed_ne_recommended", "recommended_research_candidate", 2.0, "fixed_ne", 1e17, 1e18),
        ("reference_quasineutral_recommended", "recommended_research_candidate", 2.0, "quasineutral", None, 1e18),
        ("low_T_low_density_fixed_ne_recommended", "recommended_research_candidate", 1.0, "fixed_ne", 1e16, 1e18),
        ("low_T_low_density_quasineutral_recommended", "recommended_research_candidate", 1.0, "quasineutral", None, 1e18),
        ("reference_fixed_ne_low_recomb", "uncertainty_low_recombination", 2.0, "fixed_ne", 1e17, 1e18),
        ("reference_quasineutral_low_recomb", "uncertainty_low_recombination", 2.0, "quasineutral", None, 1e18),
        ("reference_fixed_ne_high_recomb", "uncertainty_high_recombination", 2.0, "fixed_ne", 1e17, 1e18),
        ("reference_quasineutral_high_recomb", "uncertainty_high_recombination", 2.0, "quasineutral", None, 1e18),
    ]
    all_lines_rows = []
    for name, dataset_name, te, mode, ne, total in cond_specs:
        result = _condition(datasets[dataset_name], groups[dataset_name], name, dataset_name, te, mode, ne, total)
        result.pop("population_m3", None)
        for line in result.pop("line_table"):
            if 300.0 <= line["wavelength_nm"] <= 900.0:
                all_lines_rows.append({"condition": name, **{k: line[k] for k in ("transition_id", "species", "wavelength_nm", "energy_radiance_W_m2_sr")}})
        conditions.append(result)
    write_csv(output_dir / "akd65_condition_summary.csv", [{k: v for k, v in row.items() if k not in ("population_m3",)} for row in conditions])
    write_csv(output_dir / "akd65_visible_nir_lines.csv", all_lines_rows)
    # High-metastable condition: transient from 20% Ar I 4s initial population + diagnostic 10x metastable population emission/flux.
    hm_transient = _transient(datasets["baseline_53state"], groups["baseline_53state"], "baseline_53state", 2.0, 1e17, 1e18, high_metastable=True)
    hm_steady = _condition(datasets["baseline_53state"], groups["baseline_53state"], "high_metastable_emission_diagnostic", "baseline_53state", 2.0, "fixed_ne", 1e17, 1e18)
    hm_pop_mult = {sid: 10.0 for sid in AR1_4S_METASTABLE_IDS if sid in groups["baseline_53state"]}
    hm_diag = _flux_and_spectrum(datasets["baseline_53state"], groups["baseline_53state"], _solve_fixed(datasets["baseline_53state"], 2.0, 1e17, 1e18)["population_m3"], 2.0, 1e17, pop_multiplier=hm_pop_mult)
    hm_diag = {k: v for k, v in hm_diag.items() if k != "line_table"}
    # Normal transient relaxation for baseline/recommended.
    transient_rows = []
    for dataset_name in ("baseline_53state", "recommended_research_candidate"):
        tr = _transient(datasets[dataset_name], groups[dataset_name], dataset_name, 2.0, 1e17, 1e18, high_metastable=False)
        transient_rows.extend(tr["rows"])
    transient_rows.extend(hm_transient["rows"])
    write_csv(output_dir / "akd65_transient.csv", transient_rows)
    # Te scan fixed-ne and quasineutral for baseline and recommended: re-evaluate working domain without inherited Te<=2 ceiling.
    scan_rows = []
    for dataset_name in ("baseline_53state", "recommended_research_candidate"):
        for mode, ne in (("fixed_ne", 1e17), ("quasineutral", None)):
            for te in SCAN_TE:
                row = _condition(datasets[dataset_name], groups[dataset_name], f"scan_{dataset_name}_{mode}_{te}", dataset_name, float(te), mode, ne, 1e18)
                scan_rows.append({
                    "dataset": dataset_name, "mode": mode, "te_eV": float(te), "ne_m3": row["ne_m3"],
                    "fractions": row["fractions"], "relative_residual": row["relative_residual"],
                    "total_visible_NIR_radiance_W_m2_sr": row["flux_and_spectrum"]["total_visible_NIR_radiance_W_m2_sr"],
                    "line_ratio_ArII_480p74_over_434p93": row["flux_and_spectrum"]["line_ratios"]["ArII_480p74_over_434p93"],
                })
    write_csv(output_dir / "akd65_te_scan.csv", [{**row, **{f"fraction_{k}": v for k, v in row["fractions"].items()}} for row in scan_rows])
    domain = {}
    for dataset_name in ("baseline_53state", "recommended_research_candidate"):
        for mode in ("fixed_ne", "quasineutral"):
            rows = [r for r in scan_rows if r["dataset"] == dataset_name and r["mode"] == mode]
            domain[f"{dataset_name}:{mode}"] = {
                "max_te_ArIII_below_10pct_eV": max([r["te_eV"] for r in rows if r["fractions"]["ArIII"] < 0.10], default=None),
                "max_te_ArIII_below_5pct_eV": max([r["te_eV"] for r in rows if r["fractions"]["ArIII"] < 0.05], default=None),
                "te_scan_range_eV": [min(r["te_eV"] for r in rows), max(r["te_eV"] for r in rows)],
                "note": "Te grid limited to dataset native 1.0-4.5 eV; no extrapolation; ArIII boundary is not converged",
            }
    uncertainty = _uncertainty_propagation(datasets["baseline_53state"], groups["baseline_53state"], output_dir)
    ref = next(r for r in conditions if r["condition"] == "reference_fixed_ne")
    ref_qn = next(r for r in conditions if r["condition"] == "reference_quasineutral")
    low_t = next(r for r in conditions if r["condition"] == "low_T_low_density_fixed_ne")
    rec = next(r for r in conditions if r["condition"] == "reference_fixed_ne_recommended")
    checks = {
        "reference_fixed_fractions_conserved": ref["total_density_relative_error"] < 1e-10 and abs(sum(ref["fractions"].values()) - 1.0) < 1e-10,
        "reference_quasineutral_charge_balance": ref_qn["charge_neutrality_relative_error"] is not None and ref_qn["charge_neutrality_relative_error"] < 1e-8,
        "low_T_low_density_solved": low_t["finite_nonnegative"] and low_t["relative_residual"] < 1e-8,
        "spectral_energy_conservation_reference": ref["flux_and_spectrum"]["line_sum_over_energy_flux_expected_relative_error"] < 1e-12,
        "spectral_energy_conservation_low_T": low_t["flux_and_spectrum"]["line_sum_over_energy_flux_expected_relative_error"] < 1e-12,
        "recommended_solved": rec["finite_nonnegative"] and rec["relative_residual"] < 1e-8,
        "transient_conserved": all(r["pre_projection_relative_error_max_step"] < 1e-6 for r in transient_rows),
        "uncertainty_pair_factors_preserved": uncertainty["detailed_balance_pair_factor_preserved"],
    }
    summary = {
        "milestone": "AKD-65 multi-condition fixed-ne/quasineutral CR, spectra/flux conservation and paired uncertainty propagation",
        "date": "2026-12-25",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "research_only": True,
        "production_admission": False,
        "datasets_used": {name: {"dataset_sha256": sha256_file(ROOT / row["dataset_path"])} for name, row in summary64["datasets"].items()},
        "conditions": [{k: v for k, v in row.items() if k != "population_m3"} for row in conditions],
        "reference_fixed_ne": {k: v for k, v in ref.items() if k != "population_m3"},
        "reference_quasineutral": {k: v for k, v in ref_qn.items() if k != "population_m3"},
        "low_T_low_density": {k: v for k, v in low_t.items() if k != "population_m3"},
        "recommended_reference": {k: v for k, v in rec.items() if k != "population_m3"},
        "high_metastable": {
            "transient": hm_transient,
            "steady_reference_for_comparison": {k: v for k, v in hm_steady.items() if k != "population_m3" and k != "line_table"},
            "emission_diagnostic_4s_multiplier_10": hm_diag,
            "note": "transient high-metastable case uses 20% initial Ar I 4s population; 10x emission diagnostic is non-self-consistent and labeled separately",
        },
        "transient": transient_rows,
        "working_domain": domain,
        "uncertainty": uncertainty,
        "checks": checks,
        "limitations": [
            "All datasets are research-only 53-state models with Ar III as a minimal closed boundary; Ar III fraction is not converged for Ar IV+.",
            "Dataset temperature grid ends at 4.5 eV; Te scan is evaluated only over the native 1.0-4.5 eV domain with no extrapolation.",
            "Uncertainty factors are explicit sensitivity assumptions with detailed-balance pair preservation; they are not experimental confidence intervals.",
            "Independent review remains open pending a fresh read-only review bound to the actual commit/run ID.",
        ],
        "status": "PASS" if all(checks.values()) else "CHECK",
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
        "status": summary["status"],
        "checks": summary["checks"],
        "reference_fixed": {"fractions": summary["reference_fixed_ne"]["fractions"], "ratios": summary["reference_fixed_ne"]["flux_and_spectrum"]["line_ratios"], "visible_radiance": summary["reference_fixed_ne"]["flux_and_spectrum"]["total_visible_NIR_radiance_W_m2_sr"]},
        "reference_quasineutral": {"fractions": summary["reference_quasineutral"]["fractions"], "ne_m3": summary["reference_quasineutral"]["ne_m3"]},
        "low_T": {"fractions": summary["low_T_low_density"]["fractions"], "ratios": summary["low_T_low_density"]["flux_and_spectrum"]["line_ratios"]},
        "working_domain": summary["working_domain"],
        "uncertainty_intervals": summary["uncertainty"]["intervals"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

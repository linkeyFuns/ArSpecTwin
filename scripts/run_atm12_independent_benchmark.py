# ruff: noqa: E501
"""ATM-12: independent scientific benchmark and public-reference verification.

Research-only audit of locally retained NIST ASD and LXCat-derived public inputs,
single-process Maxwellian rate comparisons, and an independent M2 15-state
population/spectrum comparison. No production code or data contracts are changed.
"""

from __future__ import annotations

import argparse
import json
import math
import time
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.io import file_sha256, parse_yaml_mapping
from arspectwin.atomic.nist import inspect_nist_asd_tsv
from arspectwin.kinetics.ngfsrdw_stepwise import average_ngfsrdw_maxwellian
from arspectwin.kinetics.temperature_rate_bundle import average_maxwellian_ground_rates
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.m2_forward import M2SourceInput, calculate_m2_source
from scripts.atm08_13_common import (
    REFERENCE_LOS,
    REFERENCE_NE,
    REFERENCE_TE,
    REFERENCE_TOTAL_AR,
    ROOT,
    aligned_dataset,
    configure_figure_style,
    line_table_for,
    m2_repository,
    model_identity,
    new_run_dir,
    save_figure,
    steady_for,
    write_csv,
    write_json,
)

NIST_MANIFESTS = {
    "ArI": ROOT / "data/manifests/ar_i_nist_asd_5.12_full_vacuum_20261211.yaml",
    "ArII": ROOT / "data/manifests/ar_ii_nist_asd_5.12_full_vacuum_20261211.yaml",
}
LXCAT_MANIFESTS = {
    "puech": ROOT / "data/manifests/lxcat_puech_ar_complete_20260911.yaml",
    "ngfsrdw": ROOT / "data/manifests/ar_i_ngfsrdw_stage157_v0.2.0.yaml",
    "mixing": ROOT / "data/manifests/ar_i_4s_mixing_stage158_v0.2.0.yaml",
}
LINE_MATCH_TOL_NM = 0.05
LEVEL_MATCH_TOL_EV = 0.02
RATE_TE_GRID = (2.0, 3.0, 4.0)


def _load_yaml(path: Path) -> dict[str, Any]:
    payload = parse_yaml_mapping(path.read_bytes(), path.name)
    if not isinstance(payload, dict):
        raise ValueError(f"manifest is not a mapping: {path}")
    return payload


def _sha_ok(path: Path, expected: str) -> tuple[bool, str]:
    actual_raw = file_sha256(path).removeprefix("sha256:")
    expected_clean = expected.removeprefix("sha256:")
    return actual_raw.lower() == expected_clean.lower(), actual_raw


def _nearest_by(sorted_values: np.ndarray, target: float) -> tuple[int, float]:
    index = int(np.searchsorted(sorted_values, target))
    candidates = []
    if index < len(sorted_values):
        candidates.append(index)
    if index > 0:
        candidates.append(index - 1)
    best = min(candidates, key=lambda i: abs(float(sorted_values[i]) - target))
    return best, abs(float(sorted_values[best]) - target)


def _nearest_record(records: list[dict[str, Any]], key: str, target: float) -> tuple[dict[str, Any] | None, float]:
    if not records:
        return None, float("inf")
    ordered = sorted(records, key=lambda row: float(row[key]))
    values = np.asarray([float(row[key]) for row in ordered], dtype=np.float64)
    index, diff = _nearest_by(values, target)
    return ordered[index], diff


def _interp_process_rate(process: Any, temperature_eV: float) -> float:
    axis = np.asarray(process.grid_eV, dtype=np.float64)
    values = np.asarray(process.values, dtype=np.float64)
    if temperature_eV < float(axis[0]) or temperature_eV > float(axis[-1]):
        raise ValueError(f"temperature {temperature_eV} outside process grid {axis[0]}..{axis[-1]}")
    return float(np.interp(float(temperature_eV), axis, values))


def _aligned_rate_process(dataset: Any, lower: str, upper: str) -> Any | None:
    for process in dataset.processes:
        if process.process_id.startswith("exc:") and process.from_level_id == lower and process.to_level_id == upper:
            return process
    return None


def _aligned_level_by_energy(dataset: Any, energy_eV: float, species_prefix: str) -> Any | None:
    candidates = [level for level in dataset.snapshot.levels if level.level_id.startswith(species_prefix)]
    if not candidates:
        return None
    best = min(candidates, key=lambda level: abs(level.energy_eV - energy_eV))
    if abs(best.energy_eV - energy_eV) > 1e-4:
        return None
    return best


def audit_sources(output_dir: Path) -> dict[str, Any]:
    source_rows = []
    nist_details: dict[str, Any] = {}
    for species, manifest_path in NIST_MANIFESTS.items():
        manifest = _load_yaml(manifest_path)
        raw_path = ROOT / str(manifest["raw_artifact"]["path"])
        expected_hash = str(manifest["raw_artifact"]["sha256"])
        ok, actual_hash = _sha_ok(raw_path, expected_hash)
        snapshot, coverage = inspect_nist_asd_tsv(
            raw_path,
            access_date=date.fromisoformat(str(manifest["source"]["access_date"])),
            source_version=str(manifest["source"]["database_version"]),
            expected_sha256=expected_hash,
            species=str(manifest["source"]["species"]),
        )
        nist_details[species] = {
            "manifest": manifest_path.relative_to(ROOT).as_posix(),
            "raw_path": raw_path.relative_to(ROOT).as_posix(),
            "hash_ok": ok, "actual_sha256": actual_hash,
            "review_status": manifest.get("review_status"),
            "rights_status": manifest.get("source", {}).get("rights_status"),
            "source_rows": len(coverage),
            "complete_transitions": len(snapshot.transitions) if snapshot is not None else 0,
            "snapshot_levels": len(snapshot.levels) if snapshot is not None else 0,
            "snapshot_transitions": len(snapshot.transitions) if snapshot is not None else 0,
            "snapshot": snapshot,
        }
        source_rows.append({
            "source": f"NIST ASD 5.12 {species}", "manifest": manifest_path.relative_to(ROOT).as_posix(),
            "raw_path": raw_path.relative_to(ROOT).as_posix(), "hash_ok": ok,
            "review_status": manifest.get("review_status"),
            "rights_status": manifest.get("source", {}).get("rights_status"),
            "details": f"rows={len(coverage)}, complete_transitions={len(snapshot.transitions) if snapshot else 0}",
        })
    for name, manifest_path in LXCAT_MANIFESTS.items():
        manifest = _load_yaml(manifest_path)
        if name == "puech":
            raw_path = ROOT / str(manifest["raw_artifact"]["path"])
            expected_hash = str(manifest["raw_artifact"]["sha256"])
            ok, actual_hash = _sha_ok(raw_path, expected_hash)
            source_rows.append({
                "source": "LXCat Puech Ar", "manifest": manifest_path.relative_to(ROOT).as_posix(),
                "raw_path": raw_path.relative_to(ROOT).as_posix(), "hash_ok": ok,
                "review_status": manifest.get("review_status"),
                "rights_status": f"redistribution_allowed={manifest.get('rights', {}).get('redistribution_allowed')}",
                "details": f"total_processes={manifest.get('parsed_counts', {}).get('total_processes')}",
            })
        else:
            files = manifest.get("files", [])
            hash_ok = True
            file_count = 0
            for record in files:
                raw_path = ROOT / str(record["path"])
                ok, _ = _sha_ok(raw_path, str(record["sha256"]))
                hash_ok = hash_ok and ok
                file_count += 1
            source_rows.append({
                "source": f"LXCat {name}", "manifest": manifest_path.relative_to(ROOT).as_posix(),
                "raw_path": f"{file_count} listed raw files", "hash_ok": hash_ok,
                "review_status": manifest.get("review_status", manifest.get("human_review_granted")),
                "rights_status": f"redistribution_allowed={manifest.get('redistribution_allowed')}",
                "details": f"files={file_count}",
            })
    write_csv(output_dir / "atm12_source_audit.csv", source_rows)
    compact = {}
    for key, value in nist_details.items():
        compact[key] = {k: v for k, v in value.items() if k != "snapshot"}
    return {"nist": nist_details, "compact": compact, "source_rows": source_rows}


def audit_nist_line_matches(nist_details: dict[str, Any], output_dir: Path) -> dict[str, Any]:
    dataset = aligned_dataset()
    rows = []
    for transition in dataset.snapshot.transitions:
        transition_species = transition.transition_id.split(":", 1)[0]
        species = "ArI" if transition_species == "ArI" else "ArII"
        snapshot = nist_details[species]["snapshot"]
        nist_transitions = [
            {"wavelength_nm": item.wavelength_nm, "transition_id": item.transition_id}
            for item in snapshot.transitions
        ] if snapshot is not None else []
        nearest, diff = _nearest_record(nist_transitions, "wavelength_nm", float(transition.wavelength_nm))
        rows.append({
            "model_transition_id": transition.transition_id,
            "species": transition_species,
            "model_wavelength_nm": float(transition.wavelength_nm),
            "nist_transition_id": None if nearest is None else nearest["transition_id"],
            "nist_wavelength_nm": None if nearest is None else float(nearest["wavelength_nm"]),
            "abs_wavelength_diff_nm": diff,
            "matched_within_tolerance": diff <= LINE_MATCH_TOL_NM,
        })
    write_csv(output_dir / "atm12_nist_line_match.csv", rows)
    level_rows = []
    for level in dataset.snapshot.levels:
        species = "ArI" if level.species == "ArI" else "ArII"
        snapshot = nist_details[species]["snapshot"]
        nist_levels = [{"energy_eV": item.energy_eV, "level_id": item.level_id} for item in snapshot.levels] if snapshot is not None else []
        nearest, diff = _nearest_record(nist_levels, "energy_eV", float(level.energy_eV))
        level_rows.append({
            "model_level_id": level.level_id, "species": level.species,
            "model_energy_eV": float(level.energy_eV),
            "nist_level_id": None if nearest is None else nearest["level_id"],
            "nist_energy_eV": None if nearest is None else float(nearest["energy_eV"]),
            "abs_energy_diff_eV": diff,
            "matched_within_tolerance": diff <= LEVEL_MATCH_TOL_EV,
        })
    write_csv(output_dir / "atm12_nist_level_match.csv", level_rows)
    return {
        "line_rows": rows, "level_rows": level_rows,
        "summary": {
            "ar_i_lines_matched": sum(1 for r in rows if r["species"] == "ArI" and r["matched_within_tolerance"]),
            "ar_i_lines_total": sum(1 for r in rows if r["species"] == "ArI"),
            "ar_ii_lines_matched": sum(1 for r in rows if r["species"] == "ArII" and r["matched_within_tolerance"]),
            "ar_ii_lines_total": sum(1 for r in rows if r["species"] == "ArII"),
            "ar_i_levels_matched": sum(1 for r in level_rows if r["species"] == "ArI" and r["matched_within_tolerance"]),
            "ar_i_levels_total": sum(1 for r in level_rows if r["species"] == "ArI"),
            "ar_ii_levels_matched": sum(1 for r in level_rows if r["species"] == "ArII" and r["matched_within_tolerance"]),
            "ar_ii_levels_total": sum(1 for r in level_rows if r["species"] == "ArII"),
        },
    }


def compare_single_process_rates(output_dir: Path, nist_details: dict[str, Any]) -> dict[str, Any]:
    dataset = aligned_dataset()
    repo = m2_repository()
    loaded = repo.load_public_inputs()
    atomic = loaded.atomic_loaded.snapshot
    m2_levels = {level.level_id: level for level in atomic.levels}
    puech_rows = []
    for te in RATE_TE_GRID:
        public_rates = average_maxwellian_ground_rates(loaded.ground_mapped, atomic, te)
        for rate in public_rates:
            level = m2_levels[rate.upper_level_id]
            aligned_level = _aligned_level_by_energy(dataset, level.energy_eV, "ArI:")
            if aligned_level is None:
                continue
            process = _aligned_rate_process(dataset, "ArI:g", aligned_level.level_id)
            if process is None:
                continue
            aligned_rate = _interp_process_rate(process, te)
            public_rate = float(rate.excitation_m3_s)
            puech_rows.append({
                "temperature_eV": te,
                "aligned_upper_level_id": aligned_level.level_id,
                "m2_upper_level_id": level.level_id,
                "m2_process_id": rate.process_id,
                "aligned_rate_m3_s": aligned_rate,
                "puech_rate_m3_s": public_rate,
                "ratio_puech_over_aligned": public_rate / aligned_rate,
                "log10_ratio": math.log10(public_rate / aligned_rate),
            })
    ng_rows = []
    for family, mapped_list in (("stepwise", loaded.stepwise_mapped), ("mixing", loaded.mixing_mapped)):
        for te in (2.0, 3.0):
            for mapped in mapped_list:
                lower_m2 = m2_levels[mapped.lower_level_id]
                upper_m2 = m2_levels[mapped.upper_level_id]
                lower_aligned = _aligned_level_by_energy(dataset, lower_m2.energy_eV, "ArI:")
                upper_aligned = _aligned_level_by_energy(dataset, upper_m2.energy_eV, "ArI:")
                if lower_aligned is None or upper_aligned is None:
                    continue
                process = _aligned_rate_process(dataset, lower_aligned.level_id, upper_aligned.level_id)
                if process is None:
                    continue
                try:
                    public = average_ngfsrdw_maxwellian(mapped.process, te, onset_policy="zero_onset")
                    public_rate = float(public.rate_coefficient_m3_s)
                    aligned_rate = _interp_process_rate(process, te)
                    ng_rows.append({
                        "family": family, "temperature_eV": te,
                        "lower_aligned_id": lower_aligned.level_id,
                        "upper_aligned_id": upper_aligned.level_id,
                        "m2_process_id": mapped.process.process_id,
                        "aligned_rate_m3_s": aligned_rate,
                        "ngfsrdw_rate_m3_s": public_rate,
                        "ratio_ngfsrdw_over_aligned": public_rate / aligned_rate,
                        "log10_ratio": math.log10(public_rate / aligned_rate),
                    })
                except Exception as exc:
                    ng_rows.append({
                        "family": family, "temperature_eV": te,
                        "lower_aligned_id": lower_aligned.level_id,
                        "upper_aligned_id": upper_aligned.level_id,
                        "m2_process_id": mapped.process.process_id,
                        "aligned_rate_m3_s": None, "ngfsrdw_rate_m3_s": None,
                        "ratio_ngfsrdw_over_aligned": None, "log10_ratio": None,
                        "failure_reason": f"{type(exc).__name__}: {exc}",
                    })
    write_csv(output_dir / "atm12_puech_ground_rate_comparison.csv", puech_rows)
    write_csv(output_dir / "atm12_ngfsrdw_rate_comparison.csv", ng_rows)
    p_logs = np.asarray([row["log10_ratio"] for row in puech_rows if row["log10_ratio"] is not None])
    n_logs = np.asarray([row["log10_ratio"] for row in ng_rows if row["log10_ratio"] is not None])
    return {
        "puech_rows": puech_rows, "ngfsrdw_rows": ng_rows,
        "summary": {
            "puech_count": len(puech_rows),
            "puech_ratio_min": float(np.min(10.0 ** p_logs)) if p_logs.size else None,
            "puech_ratio_median": float(np.median(10.0 ** p_logs)) if p_logs.size else None,
            "puech_ratio_max": float(np.max(10.0 ** p_logs)) if p_logs.size else None,
            "puech_within_factor_2_fraction": float(np.mean(np.abs(p_logs) <= math.log10(2.0))) if p_logs.size else None,
            "puech_within_factor_10_fraction": float(np.mean(np.abs(p_logs) <= 1.0)) if p_logs.size else None,
            "ngfsrdw_count": sum(1 for r in ng_rows if r["log10_ratio"] is not None),
            "ngfsrdw_failure_count": sum(1 for r in ng_rows if r["log10_ratio"] is None),
            "ngfsrdw_ratio_min": float(np.min(10.0 ** n_logs)) if n_logs.size else None,
            "ngfsrdw_ratio_median": float(np.median(10.0 ** n_logs)) if n_logs.size else None,
            "ngfsrdw_ratio_max": float(np.max(10.0 ** n_logs)) if n_logs.size else None,
        },
        "sources_verified": True,
    }


def compare_independent_m2_model(output_dir: Path) -> dict[str, Any]:
    repo = m2_repository()
    loaded = repo.load_public_inputs()
    source_input = M2SourceInput(
        atomic=loaded.atomic_loaded.snapshot,
        resonance=loaded.resonance,
        resonance_1s4_id=loaded.resonance_1s4_id,
        resonance_1s2_id=loaded.resonance_1s2_id,
        ground_mapped=loaded.ground_mapped,
        stepwise_mapped=loaded.stepwise_mapped,
        mixing_mapped=loaded.mixing_mapped,
        electron_temperature_eV=REFERENCE_TE,
        electron_density_m3=REFERENCE_NE,
        neutral_argon_density_m3=REFERENCE_TOTAL_AR,
        line_of_sight_m=REFERENCE_LOS,
        beta_1s4=0.01,
        beta_1s2=0.1,
        onset_policy="zero_onset",
        wavelength_medium=WavelengthMedium.AIR,
        source_bounds_m=(650.0e-9, 950.0e-9),
        sampling_fwhm_m=0.1e-9,
        intrinsic_gaussian_sigma_pm=20.0,
        source_grid_points=2001,
    )
    result = calculate_m2_source(source_input)
    dataset = aligned_dataset()
    steady = steady_for(REFERENCE_TE, REFERENCE_NE, REFERENCE_TOTAL_AR)
    aligned_pop = {state_id: float(value) for state_id, value in zip(steady.state_ids, steady.population_m3, strict=True)}
    m2_levels = list(loaded.atomic_loaded.snapshot.levels)
    m2_pop_by_id = {
        state_id: float(value)
        for state_id, value in zip(result.population.level_ids, result.population.values, strict=True)
    }
    population_rows = []
    for level in m2_levels:
        aligned_level = _aligned_level_by_energy(dataset, level.energy_eV, "ArI:")
        if aligned_level is None:
            continue
        aligned_fraction = aligned_pop[aligned_level.level_id] / REFERENCE_TOTAL_AR
        m2_fraction = float(m2_pop_by_id[level.level_id]) / REFERENCE_TOTAL_AR
        population_rows.append({
            "aligned_level_id": aligned_level.level_id,
            "m2_level_id": level.level_id,
            "energy_eV": float(level.energy_eV),
            "aligned_population_fraction": aligned_fraction,
            "m2_population_fraction": m2_fraction,
            "ratio_m2_over_aligned": m2_fraction / aligned_fraction if aligned_fraction > 0 else None,
        })
    line_lookup = line_table_for(REFERENCE_TE, REFERENCE_NE)
    aligned_lines = {row["transition_id"]: row for row in line_lookup if row["species"] == "ArI"}
    aligned_by_m2_id: dict[str, str] = {}
    for transition in dataset.snapshot.transitions:
        reference = transition.line_reference or ""
        if "m2_snapshot_id=" in reference:
            m2_id = reference.split("m2_snapshot_id=", 1)[1].split(";", 1)[0].strip()
            if transition.transition_id in aligned_lines:
                aligned_by_m2_id[m2_id] = transition.transition_id
    m2_transition_lookup = {
        item.transition_id: item for item in loaded.atomic_loaded.snapshot.transitions
    }
    m2_radiances = np.asarray(result.intrinsic.integrated_line_radiance_W_m2_sr, dtype=np.float64)
    line_rows = []
    seen_aligned: set[str] = set()
    for idx, transition_id in enumerate(result.intrinsic.transition_ids):
        if idx >= len(m2_radiances):
            break
        m2_transition = m2_transition_lookup[transition_id]
        aligned_transition_id = aligned_by_m2_id.get(transition_id)
        if aligned_transition_id is None or aligned_transition_id in seen_aligned:
            nearest, diff = _nearest_record(
                [{"transition_id": tid, "wavelength_nm": row["wavelength_nm"]} for tid, row in aligned_lines.items() if tid not in seen_aligned],
                "wavelength_nm", float(m2_transition.wavelength_nm),
            )
            if nearest is None:
                continue
            aligned_transition_id = nearest["transition_id"]
        seen_aligned.add(aligned_transition_id)
        aligned_row = aligned_lines[aligned_transition_id]
        aligned_radiance = float(aligned_row["integrated_line_radiance_W_m2_sr"])
        m2_radiance = float(m2_radiances[idx])
        line_rows.append({
            "aligned_transition_id": aligned_transition_id,
            "m2_transition_id": transition_id,
            "aligned_wavelength_nm": float(aligned_row["wavelength_nm"]),
            "m2_wavelength_nm": float(m2_transition.wavelength_nm),
            "aligned_radiance_W_m2_sr": aligned_radiance,
            "m2_radiance_W_m2_sr": m2_radiance,
            "ratio_m2_over_aligned": m2_radiance / aligned_radiance if aligned_radiance > 0 else None,
            "log10_ratio": math.log10(m2_radiance / aligned_radiance) if aligned_radiance > 0 and m2_radiance > 0 else None,
        })
    write_csv(output_dir / "atm12_m2_population_comparison.csv", population_rows)
    write_csv(output_dir / "atm12_m2_line_comparison.csv", line_rows)
    aligned_array = np.asarray([row["aligned_radiance_W_m2_sr"] for row in line_rows], dtype=np.float64)
    m2_array = np.asarray([row["m2_radiance_W_m2_sr"] for row in line_rows], dtype=np.float64)
    valid = (aligned_array > 0) & (m2_array > 0)
    if np.sum(valid) >= 3:
        log_corr = float(np.corrcoef(np.log10(aligned_array[valid]), np.log10(m2_array[valid]))[0, 1])
    else:
        log_corr = None
    ratios = np.asarray([row["ratio_m2_over_aligned"] for row in line_rows if row["ratio_m2_over_aligned"] is not None])
    return {
        "population_rows": population_rows, "line_rows": line_rows,
        "summary": {
            "m2_solution_rank": int(result.solution.rank),
            "m2_relative_residual": float(result.solution.relative_residual),
            "m2_condition_number": float(result.solution.condition_number),
            "population_rows": len(population_rows),
            "line_rows": len(line_rows),
            "log_line_radiance_correlation": log_corr,
            "line_ratio_min": float(np.min(ratios)) if ratios.size else None,
            "line_ratio_median": float(np.median(ratios)) if ratios.size else None,
            "line_ratio_max": float(np.max(ratios)) if ratios.size else None,
        },
    }


def _build_figures(output_dir: Path, nist_matches: dict[str, Any], rate_data: dict[str, Any], m2_data: dict[str, Any]) -> list[dict[str, Any]]:
    import matplotlib.pyplot as plt

    configure_figure_style()
    figures = []
    # Figure 12.1: NIST wavelength and level residuals
    fig, axes = plt.subplots(1, 2, figsize=(150.0 / 25.4, 2.9))
    fig.subplots_adjust(left=0.15, right=0.97, top=0.93, bottom=0.38, wspace=0.38)
    for species, marker, color in (("ArI", "o", "#1F4E79"), ("ArII", "s", "#A75425")):
        subset = [r for r in nist_matches["line_rows"] if r["species"] == species]
        axes[0].scatter(
            [r["model_wavelength_nm"] for r in subset],
            [max(r["abs_wavelength_diff_nm"], 1e-8) for r in subset],
            s=10, marker=marker, color=color, label=species,
        )
    axes[0].set_yscale("log")
    axes[0].set_xlabel("model vacuum wavelength (nm)")
    axes[0].set_ylabel("nearest NIST line |Δλ| (nm)")
    axes[0].legend(frameon=False, fontsize=6)
    for species, marker, color in (("ArI", "o", "#1F4E79"), ("ArII", "s", "#A75425")):
        subset = [r for r in nist_matches["level_rows"] if r["species"] == species]
        axes[1].scatter(
            [r["model_energy_eV"] for r in subset],
            [max(r["abs_energy_diff_eV"], 1e-8) for r in subset],
            s=10, marker=marker, color=color, label=species,
        )
    axes[1].set_yscale("log")
    axes[1].set_xlabel("model level energy (eV)")
    axes[1].set_ylabel("nearest NIST level |ΔE| (eV)")
    axes[1].legend(frameon=False, fontsize=6)
    figures.append(save_figure(fig, output_dir, "fig12_nist_residuals", "Figure 12.1. Nearest-neighbor wavelength and level-energy residuals between aligned model data and locally retained NIST ASD vacuum exports."))
    # Figure 12.2: Puech/aligned ground-rate ratios
    fig, ax = plt.subplots(figsize=(150.0 / 25.4, 2.85))
    fig.subplots_adjust(left=0.16, right=0.97, top=0.95, bottom=0.38)
    levels = sorted({row["aligned_upper_level_id"] for row in rate_data["puech_rows"]})
    x = np.arange(len(levels))
    width = 0.25
    for i, te in enumerate(RATE_TE_GRID):
        values = []
        for level_id in levels:
            matches = [r for r in rate_data["puech_rows"] if r["aligned_upper_level_id"] == level_id and r["temperature_eV"] == te]
            values.append(matches[0]["log10_ratio"] if matches else np.nan)
        ax.bar(x + (i - 1) * width, values, width=width, label=f"{te:.0f} eV")
    ax.axhline(0.0, color="black", linewidth=0.6)
    ax.axhline(1.0, color="gray", linewidth=0.4, linestyle="--")
    ax.axhline(-1.0, color="gray", linewidth=0.4, linestyle="--")
    ax.set_xticks(x)
    ax.set_xticklabels([label.replace("ArI:", "") for label in levels], fontsize=5, rotation=90)
    ax.set_ylabel(r"$\log_{10}$ (Puech / aligned rate)")
    ax.legend(frameon=False, fontsize=6, loc="upper right")
    figures.append(save_figure(fig, output_dir, "fig12_puech_ground_rates", "Figure 12.2. Single-process Maxwellian ground-excitation rate ratios between local LXCat Puech data and aligned parameterized hypothesis rates."))
    # Figure 12.3: NGFSRDW/aligned stepwise and mixing rates
    fig, ax = plt.subplots(figsize=(150.0 / 25.4, 2.85))
    fig.subplots_adjust(left=0.16, right=0.97, top=0.95, bottom=0.35)
    for family, marker, color, offset in (("stepwise", "o", "#1F4E79", -0.12), ("mixing", "s", "#A75425", 0.12)):
        rows = [r for r in rate_data["ngfsrdw_rows"] if r["family"] == family and r["log10_ratio"] is not None]
        xs = [r["temperature_eV"] + offset for r in rows]
        ys = [r["log10_ratio"] for r in rows]
        ax.scatter(xs, ys, s=12, marker=marker, color=color, label=family, alpha=0.8)
    ax.axhline(0.0, color="black", linewidth=0.6)
    ax.set_xticks([2.0, 3.0])
    ax.set_xlabel("electron temperature (eV)")
    ax.set_ylabel(r"$\log_{10}$ (NGFSRDW / aligned rate)")
    ax.legend(frameon=False, fontsize=7)
    figures.append(save_figure(fig, output_dir, "fig12_ngfsrdw_rates", "Figure 12.3. Single-process stepwise/mixing excitation rate ratios between local LXCat NGFSRDW data and aligned parameterized hypothesis rates."))
    # Figure 12.4: M2 vs aligned line radiance
    fig, ax = plt.subplots(figsize=(150.0 / 25.4, 2.85))
    fig.subplots_adjust(left=0.17, right=0.97, top=0.95, bottom=0.35)
    xs = [row["aligned_radiance_W_m2_sr"] for row in m2_data["line_rows"]]
    ys = [row["m2_radiance_W_m2_sr"] for row in m2_data["line_rows"]]
    ax.loglog(xs, ys, "o", markersize=3, color="#1F4E79")
    positive = [x for x in xs if x > 0]
    if positive:
        lo, hi = min(positive), max(positive)
        ax.loglog([lo, hi], [lo, hi], "--", color="gray", linewidth=0.7, label="parity")
    ax.set_xlabel(r"aligned line radiance (W m$^{-2}$ sr$^{-1}$)")
    ax.set_ylabel(r"M2 line radiance (W m$^{-2}$ sr$^{-1}$)")
    ax.legend(frameon=False, fontsize=7)
    figures.append(save_figure(fig, output_dir, "fig12_m2_comparison", "Figure 12.4. Independent M2 15-state public-data model versus aligned model line radiances at the reference condition."))
    return figures


def run_audit(run_id: str | None = None) -> dict[str, Any]:
    run_id, output_dir = new_run_dir("atm12", run_id)
    started = time.perf_counter()
    sources = audit_sources(output_dir)
    nist_matches = audit_nist_line_matches(sources["nist"], output_dir)
    rate_data = compare_single_process_rates(output_dir, sources["nist"])
    m2_data = compare_independent_m2_model(output_dir)
    figures = _build_figures(output_dir, nist_matches, rate_data, m2_data)
    elapsed = time.perf_counter() - started
    summary = {
        "milestone": "ATM-12", "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": elapsed,
        "model_identity_sha256": model_identity(),
        "evidence_level": {"source_verification": "E1/E2", "single_process_numeric": "E2", "independent_model_comparison": "E2/E3", "experimental_validation": "E5 unavailable locally"},
        "production_modified": False,
        "sources": sources["compact"],
        "source_rows": [{k: v for k, v in row.items() if k != "details"} for row in sources["source_rows"]],
        "nist_match_summary": nist_matches["summary"],
        "single_process_summary": rate_data["summary"],
        "m2_comparison_summary": m2_data["summary"],
        "figures": figures,
        "limitations": [
            "NIST ASD manifests are machine_parsed_pending_human_review and raw files are not tracked in release.",
            "LXCat Puech/NGFSRDW local exports have redistribution_allowed=false and require reference/citation; no raw data are redistributed here.",
            "Aligned Ar II levels/rates and rates are parameterized theoretical hypotheses, not measured argon data; wavelength agreement to NIST lines does not validate kinetics.",
            "No licensed public experimental OES spectrum was available locally for E5/E6 validation; no experimental values or uncertainties are fabricated.",
        ],
    }
    write_json(output_dir / "summary.json", summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_audit(args.run_id)
    print(json.dumps({
        "milestone": summary["milestone"], "run_id": summary["run_id"],
        "elapsed_s": summary["elapsed_s"],
        "nist": summary["nist_match_summary"],
        "rates": summary["single_process_summary"],
        "m2": summary["m2_comparison_summary"],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
